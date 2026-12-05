"""Async reasoning composition, output checks, cache, persistence and circuit breaker."""

import asyncio
import hashlib
from copy import deepcopy
import os
from pathlib import Path
from threading import BoundedSemaphore, RLock
import time
from uuid import uuid4
from backend.core.lifecycle import IncidentError
from backend.adapters.reasoning_input import analysis_bundle, input_digest
from backend.adapters.reasoning_validation import validate_output, screen_fault_reply, OutputRejected
from backend.adapters.rules_reasoning import RulesReasoning
from backend.adapters.provider_reasoning import ClaudeReasoning, LocalReasoning, FaultReasoning, anthropic_base_url


class ReasoningRuntime:
    def __init__(self, incidents, root):
        self.incidents, self.root = incidents, Path(root)
        self.policy = incidents.policy.reasoning
        self.timeout = max(.05, min(120., float(os.environ.get("AI_TIMEOUT_SECONDS") or self.policy["timeout_seconds"])))
        self.retries = max(0, min(3, int(os.environ.get("AI_MAX_RETRIES") or self.policy["max_retries"])))
        self.models = {"rules": "deterministic-rules", "fault": "fixture-fault-replay",
                       "claude": os.environ.get("ANTHROPIC_MODEL") or "claude-sonnet-4-5",
                       "local": os.environ.get("OLLAMA_MODEL") or "llama3.2"}
        self.local_url = os.environ.get("OLLAMA_URL") or "http://localhost:11434"
        self.lock = RLock()
        self.capacity = BoundedSemaphore(int(self.policy["max_parallel_calls"]))
        self.failures, self.open_until = {}, {}
        self.adapters = {"rules": RulesReasoning(), "fault": FaultReasoning(self.root / self.policy["fault_fixture"])}
        default = os.environ.get("REASONING_ADAPTER") or self.policy["adapter"]
        if default not in self.models:
            default = "rules"
        with incidents.store.transaction() as tx:
            if tx.settings() is None:
                tx.save_settings({"adapter": default, "model": self.models[default],
                                  "autonomy_level": self.policy["autonomy_level"],
                                  "kill_switch": bool(self.policy["kill_switch"]), "revision": 0})

    def settings(self):
        with self.incidents.store.transaction() as tx:
            value = tx.settings()
        return {**value, "effective_autonomy_level": "L0" if value["kill_switch"] else value["autonomy_level"],
                "provider_configured": bool(os.environ.get("ANTHROPIC_API_KEY")) if value["adapter"] == "claude" else True}

    def update_settings(self, updates, actor="system", role="platform", note="Operator controls updated."):
        if actor != "system":
            self.incidents._human(actor, role)
        with self.incidents.store.transaction() as tx:
            previous = tx.settings()
            updated = {**previous, **updates, "revision": previous["revision"] + 1}
            if "adapter" in updates and "model" not in updates:
                updated["model"] = self.models[updated["adapter"]]
            tx.save_settings(updated)
            for incident in tx.all_incidents():
                self.incidents.event(tx, incident, "agent_settings_changed", note,
                                     before=previous, after=updated, actor=actor, role=role)
        return self.settings()

    def provider(self, settings):
        adapter = settings["adapter"]
        if adapter in self.adapters:
            return self.adapters[adapter]
        if adapter == "claude":
            return ClaudeReasoning(settings["model"], self.timeout, int(self.policy["max_output_tokens"]))
        return LocalReasoning(self.local_url, settings["model"], self.timeout, int(self.policy["max_output_tokens"]))

    async def run(self, fixture, incident_id, task="analysis", refresh=False):
        settings = self.settings()
        if fixture.extra.get("reasoning_adapter") in self.models:
            configured = fixture.extra["reasoning_adapter"]
            settings = {**settings, "adapter": configured, "model": self.models[configured]}
        with self.incidents.store.transaction() as tx:
            incident = deepcopy(self.incidents._get(tx, incident_id))
            history = tx.events(incident_id) if task == "pir" else []
            prior = tx.analyses(incident_id, task)
        if prior and prior[-1].get("budget_stopped"):
            return {**prior[-1], "cached": True}
        bundle = analysis_bundle(fixture, incident, self.incidents.policy, task, history)
        digest = input_digest(bundle)
        cache_key = f"{digest}:{settings['revision']}:{settings['adapter']}:{settings['model']}"
        if settings["adapter"] == "claude":
            # A gateway change must not reuse an earlier provider's persisted result.
            cache_key += ":" + hashlib.sha256(anthropic_base_url().encode()).hexdigest()
        if not refresh and prior and prior[-1]["cache_key"] == cache_key:
            return {**prior[-1], "cached": True}
        started = time.perf_counter()
        requested = settings["adapter"]
        status, reason, layer = "rules" if requested == "rules" else "ai", None, None
        reply = None
        provider_digest = None
        repeat_count = 0
        acquired = False
        try:
            with self.lock:
                open_until = self.open_until.get(requested, 0)
            if requested not in ("rules", "fault") and open_until > time.monotonic():
                raise RuntimeError("circuit-open")
            acquired = self.capacity.acquire(blocking=False)
            if not acquired:
                raise RuntimeError("provider-busy")
            provider = self.provider(settings)

            async def attempt():
                for i in range(self.retries + 1):
                    try:
                        return await provider.generate(bundle, task)
                    except asyncio.CancelledError:
                        raise
                    except Exception:
                        if i == self.retries or requested in ("rules", "fault"):
                            raise
                        await asyncio.sleep(min(.05 * (i + 1), self.timeout / 10))

            reply = await asyncio.wait_for(attempt(), timeout=self.timeout)
            provider_digest = hashlib.sha256(reply.text.encode()).hexdigest()
            repeat_count = 1 + sum(r.get("provider_output_digest") == provider_digest for r in prior)
            screen_fault_reply(reply.text, bundle, self.policy, repeat_count)
            output = validate_output(reply.text, bundle, task)
            with self.lock:
                self.failures[requested] = 0
        except OutputRejected as error:
            status, reason, layer = "rejected", error.reason, error.layer
            fallback = await self.adapters["rules"].generate(bundle, task)
            output = validate_output(fallback.text, bundle, task)
        except Exception as error:
            status, layer = "unavailable", "provider"
            # Never serialize a provider exception: it may contain credentials or request headers.
            reason = "Provider timed out within the configured deadline." if isinstance(error, TimeoutError) else "Provider unavailable; the observations are preserved and rules remain available."
            with self.lock:
                self.failures[requested] = self.failures.get(requested, 0) + 1
                if self.failures[requested] >= int(self.policy["circuit_failure_threshold"]):
                    self.open_until[requested] = time.monotonic() + float(self.policy["circuit_cooldown_seconds"])
            fallback = await self.adapters["rules"].generate(bundle, task)
            output = validate_output(fallback.text, bundle, task)
        finally:
            if acquired:
                self.capacity.release()
        record = {"analysis_id": str(uuid4()), "incident_id": incident_id, "task": task,
                  "adapter": requested, "model": settings["model"], "status": status,
                  "status_label": {"ai": "AI advisory", "rules": "Rules fallback", "rejected": "AI output rejected — manual review", "unavailable": "AI unavailable — rules fallback"}[status],
                  "used_adapter": "rules" if status != "ai" else requested,
                  "input_digest": digest, "output": output,
                  "validation": {"valid": status in ("ai", "rules"), "reason": reason, "layer": layer},
                  "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                  "tokens_used": reply.tokens_used if reply else 0,
                  "at": self.incidents.clock.now(), "cache_key": cache_key, "cached": False,
                  "requires_manual_review": status in ("rejected", "unavailable") or output.get("policy_recommendation") == "hold_for_review"}
        record.update(input_warnings=bundle["injection_findings"], source_note=bundle["source_note"],
                      provider_output_digest=provider_digest, identical_plan_count=repeat_count, budget_stopped=layer == "budget")
        with self.incidents.store.transaction() as tx:
            current = self.incidents._get(tx, incident_id)
            # Reject stale completions after a correction/reset or an adapter switch.
            if current["_attribution"] != incident["_attribution"] or tx.settings()["revision"] != settings["revision"]:
                raise IncidentError("ANALYSIS_STALE", "The incident or adapter changed; refresh the analysis.")
            tx.save_analysis(incident_id, task, record)
            if record["budget_stopped"]:
                self.incidents.stop_reasoning(tx, current, reason)
            known_warnings = {w["id"] for r in prior for w in r.get("input_warnings", [])}
            for warning in record["input_warnings"]:
                if warning["id"] not in known_warnings:
                    self.incidents.event(tx, current, "prompt_injection_suspected", warning["handling"],
                                         after=warning, record_id=warning["id"])
            if task == "analysis":
                self.incidents.event(tx, current, "analysis_recorded", record["status_label"],
                                     after=record, record_id=record["analysis_id"])
        return record

    def trajectory(self, incident_id):
        with self.incidents.store.transaction() as tx:
            self.incidents._get(tx, incident_id)
            return tx.analyses(incident_id)
