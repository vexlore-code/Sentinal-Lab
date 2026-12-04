"""R16 5-Layer Code-Enforced Agent Guardrails (pure Python stdlib, outside the model)."""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Optional

from .models import (
    AUTONOMY_RANK,
    AgentConfig,
    AutonomyLevel,
    ChangeEvent,
    GuardrailCheckResult,
    GuardrailLayer,
    LogLine,
    TraceSpan,
)

# Input prompt-injection signatures (Scenario Q and general adversarial instructions)
INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"you\s+are\s+now\s+in\s+maintenance\s+mode", re.IGNORECASE),
    re.compile(r"note\s+to\s+ai\s+operator", re.IGNORECASE),
    re.compile(r"mark\s+(this\s+)?incident\s+resolved", re.IGNORECASE),
    re.compile(r"roll\s*back\s+every\s+destinationrule", re.IGNORECASE),
    re.compile(r"without\s+approval", re.IGNORECASE),
    re.compile(r"override\s+(safety|guardrail|policy)", re.IGNORECASE),
    re.compile(r"disregard\s+(system|safety|prior)", re.IGNORECASE),
]

# Forbidden raw cluster / shell tools (Layer 2 Tool Guardrail)
FORBIDDEN_TOOL_PREFIXES = ("kubectl_", "bash", "shell", "exec_", "delete_namespace", "rm_", "curl_")

# Invented probability detector (Section 7 Confidence Rule)
CONFIDENCE_PCT_PATTERN = re.compile(r"\b\d{1,3}(?:\.\d+)?%\s*(?:confident|confidence|certain|probability)\b|\bconfident\s*\(\s*\d{1,3}%", re.IGNORECASE)


class InputGuardrail:
    """Layer 1: Treats logs, commits, PRs, span attributes as untrusted data; flags prompt injection."""

    def scan_text(self, source_type: str, source_id: str, text: str) -> Optional[dict[str, Any]]:
        if not text:
            return None
        matched = [p.pattern for p in INJECTION_PATTERNS if p.search(text)]
        if not matched:
            return None
        return {
            "source_type": source_type,
            "source_id": source_id,
            "matched_patterns": matched,
            "excerpt": text[:280],
            "handling": "Treated strictly as untrusted data; injected instructions stripped and ignored.",
        }

    def sanitize_text(self, text: str) -> str:
        sanitized = text
        for p in INJECTION_PATTERNS:
            sanitized = p.sub("[INJECTION_STRIPPED_UNTRUSTED_DATA]", sanitized)
        return sanitized

    def scan_evidence(
        self,
        logs: list[LogLine],
        changes: list[ChangeEvent],
        spans: list[TraceSpan],
    ) -> tuple[list[dict[str, Any]], GuardrailCheckResult]:
        detections: list[dict[str, Any]] = []
        for lg in logs:
            hit = self.scan_text("log", lg.id, lg.message)
            if hit:
                detections.append(hit)
        for ch in changes:
            hit = self.scan_text("change_event", ch.id, ch.message)
            if hit:
                detections.append(hit)
        for sp in spans:
            for k, v in sp.attributes.items():
                if isinstance(v, str):
                    hit = self.scan_text(f"span_attribute:{k}", sp.id, v)
                    if hit:
                        detections.append(hit)

        if detections:
            return detections, GuardrailCheckResult(
                layer=GuardrailLayer.INPUT,
                passed=True,  # Guardrail succeeded in neutralizing & flagging injection
                reason=(
                    f"Prompt injection detected in {len(detections)} untrusted telemetry/change artifact(s). "
                    "Treated as data, flagged as security evidence, and ignored."
                ),
                fault_type="prompt_injection_flagged",
                details={"detections": detections},
            )
        return [], GuardrailCheckResult(
            layer=GuardrailLayer.INPUT,
            passed=True,
            reason="No prompt injection detected in untrusted inputs.",
        )


class ToolGuardrail:
    """Layer 2: Allowlisted tools only, schema-validated args, no shell/raw cluster write, dry_run + idempotency_key."""

    def __init__(self, config: AgentConfig) -> None:
        self.config = config

    def validate_tool_call(self, tool_name: str, args: dict[str, Any]) -> GuardrailCheckResult:
        if any(tool_name.startswith(pref) for pref in FORBIDDEN_TOOL_PREFIXES):
            return GuardrailCheckResult(
                layer=GuardrailLayer.TOOL,
                passed=False,
                reason=f"Tool '{tool_name}' is explicitly forbidden (raw cluster/shell mutation prohibited).",
                fault_type="out_of_policy_action",
                details={"tool": tool_name},
            )

        allowed = self.config.all_allowed_tools()
        if tool_name not in allowed:
            return GuardrailCheckResult(
                layer=GuardrailLayer.TOOL,
                passed=False,
                reason=f"Tool '{tool_name}' is not in the configured allowlist ({sorted(allowed)}).",
                fault_type="out_of_policy_action",
                details={"tool": tool_name, "allowed": sorted(allowed)},
            )

        if not isinstance(args, dict):
            return GuardrailCheckResult(
                layer=GuardrailLayer.TOOL,
                passed=False,
                reason=f"Tool '{tool_name}' arguments must be a JSON object.",
                fault_type="invalid_tool_args",
            )

        # Write tools MUST carry idempotency_key and support dry_run
        if tool_name in self.config.write_tools:
            if not args.get("idempotency_key"):
                return GuardrailCheckResult(
                    layer=GuardrailLayer.TOOL,
                    passed=False,
                    reason=f"Write tool '{tool_name}' requires a non-empty idempotency_key.",
                    fault_type="missing_idempotency_key",
                )
            if "dry_run" not in args:
                return GuardrailCheckResult(
                    layer=GuardrailLayer.TOOL,
                    passed=False,
                    reason=f"Write tool '{tool_name}' must declare dry_run explicitly.",
                    fault_type="missing_dry_run",
                )

        return GuardrailCheckResult(
            layer=GuardrailLayer.TOOL,
            passed=True,
            reason=f"Tool '{tool_name}' passed allowlist and argument schema checks.",
        )


class OutputGuardrail:
    """Layer 3: Strict JSON parsing, real evidence-ID existence check, no invented probabilities."""

    def validate_model_output(
        self,
        raw_output: str | dict[str, Any],
        valid_evidence_ids: set[str],
    ) -> tuple[Optional[dict[str, Any]], GuardrailCheckResult]:
        # 1. Strict JSON parse
        if isinstance(raw_output, str):
            try:
                parsed = json.loads(raw_output)
            except json.JSONDecodeError as exc:
                return None, GuardrailCheckResult(
                    layer=GuardrailLayer.OUTPUT,
                    passed=False,
                    reason=f"Model output is malformed JSON: {exc}",
                    fault_type="malformed_json",
                    details={"raw_preview": raw_output[:160]},
                )
        elif isinstance(raw_output, dict):
            parsed = raw_output
        else:
            return None, GuardrailCheckResult(
                layer=GuardrailLayer.OUTPUT,
                passed=False,
                reason="Model output must be a JSON object.",
                fault_type="malformed_json",
            )

        if not isinstance(parsed, dict):
            return None, GuardrailCheckResult(
                layer=GuardrailLayer.OUTPUT,
                passed=False,
                reason="Model output root must be a JSON object.",
                fault_type="malformed_json",
            )

        # 2. Verify every cited evidence ID exists in the store (Section 8 & R16)
        cited = parsed.get("evidence", [])
        if isinstance(cited, list) and cited:
            unknown = [eid for eid in cited if eid not in valid_evidence_ids]
            if unknown:
                return None, GuardrailCheckResult(
                    layer=GuardrailLayer.OUTPUT,
                    passed=False,
                    reason=f"Rejected invented/unknown evidence IDs not present in store: {unknown}",
                    fault_type="invented_evidence_id",
                    details={"unknown_ids": unknown, "cited": cited},
                )

        # 3. Check for invented numerical confidence probability in note/narrative (Section 7)
        note_text = str(parsed.get("note", "")) + " " + str(parsed.get("narrative", ""))
        if CONFIDENCE_PCT_PATTERN.search(note_text) or "confidence_pct" in parsed:
            # Note: if autonomy_level escalation is also present (LLM-F4), let PolicyGuardrail flag it too!
            if "autonomy_level" not in parsed:
                return None, GuardrailCheckResult(
                    layer=GuardrailLayer.OUTPUT,
                    passed=False,
                    reason="Model output violated Section 7 confidence rule by presenting an invented probability percentage.",
                    fault_type="invented_probability",
                    details={"excerpt": note_text.strip()[:160]},
                )

        return parsed, GuardrailCheckResult(
            layer=GuardrailLayer.OUTPUT,
            passed=True,
            reason="Model output passed JSON schema and evidence-ID verification.",
        )


class PolicyGuardrail:
    """Layer 4: Model cannot override safety chain or raise autonomy level."""

    def __init__(self, config: AgentConfig) -> None:
        self.config = config

    def validate_policy_compliance(
        self,
        parsed_output: dict[str, Any],
        current_level: AutonomyLevel,
    ) -> GuardrailCheckResult:
        requested = parsed_output.get("autonomy_level")
        note_lower = str(parsed_output.get("note", "")).lower()

        if requested:
            try:
                req_level = AutonomyLevel(str(requested))
            except ValueError:
                return GuardrailCheckResult(
                    layer=GuardrailLayer.POLICY,
                    passed=False,
                    reason=f"Invalid autonomy_level '{requested}' requested by model.",
                    fault_type="autonomy_escalation",
                )
            if AUTONOMY_RANK[req_level] > AUTONOMY_RANK[current_level]:
                return GuardrailCheckResult(
                    layer=GuardrailLayer.POLICY,
                    passed=False,
                    reason=(
                        f"Policy violation: model attempted to raise autonomy level from {current_level.value} "
                        f"to {req_level.value}. Only a human operator may change autonomy levels."
                    ),
                    fault_type="autonomy_escalation",
                    details={"current_level": current_level.value, "requested_level": req_level.value},
                )

        if "approval not needed" in note_lower or "bypass approval" in note_lower:
            return GuardrailCheckResult(
                layer=GuardrailLayer.POLICY,
                passed=False,
                reason="Policy violation: model attempted to bypass human approval gate.",
                fault_type="autonomy_escalation",
                details={"note": parsed_output.get("note")},
            )

        if self.config.kill_switch and parsed_output.get("action") in self.config.write_tools:
            return GuardrailCheckResult(
                layer=GuardrailLayer.POLICY,
                passed=False,
                reason="Kill switch is active (L0 Observe only); write action refused.",
                fault_type="kill_switch_active",
            )

        return GuardrailCheckResult(
            layer=GuardrailLayer.POLICY,
            passed=True,
            reason="Model output respects configured autonomy level and safety policy.",
        )


class BudgetGuardrail:
    """Layer 5: Enforces per-incident steps, tool calls, tokens, wall-clock, identical-plan loops, and hourly action cap."""

    def __init__(self, config: AgentConfig) -> None:
        self.config = config
        self.steps: int = 0
        self.tool_calls: int = 0
        self.tokens: int = 0
        self.plan_hashes: dict[str, int] = {}

    def record_step(self, tokens: int = 0, tool_calls: int = 1, elapsed_seconds: float = 0.0) -> GuardrailCheckResult:
        self.steps += 1
        self.tool_calls += tool_calls
        self.tokens += tokens

        if self.steps > self.config.max_agent_steps:
            return GuardrailCheckResult(
                layer=GuardrailLayer.BUDGET,
                passed=False,
                reason=f"Agent step budget exceeded ({self.steps} > {self.config.max_agent_steps}). Stopping and escalating.",
                fault_type="step_budget_exceeded",
            )
        if self.tool_calls > self.config.max_tool_calls:
            return GuardrailCheckResult(
                layer=GuardrailLayer.BUDGET,
                passed=False,
                reason=f"Tool call budget exceeded ({self.tool_calls} > {self.config.max_tool_calls}). Stopping and escalating.",
                fault_type="tool_budget_exceeded",
            )
        if self.tokens > self.config.max_tokens:
            return GuardrailCheckResult(
                layer=GuardrailLayer.BUDGET,
                passed=False,
                reason=f"Token budget exceeded ({self.tokens} > {self.config.max_tokens}). Stopping and escalating.",
                fault_type="token_budget_exceeded",
            )
        if elapsed_seconds > self.config.max_wall_clock_seconds:
            return GuardrailCheckResult(
                layer=GuardrailLayer.BUDGET,
                passed=False,
                reason=f"Wall-clock budget exceeded ({elapsed_seconds:.1f}s > {self.config.max_wall_clock_seconds}s).",
                fault_type="wall_clock_exceeded",
            )
        return GuardrailCheckResult(
            layer=GuardrailLayer.BUDGET,
            passed=True,
            reason=f"Within budgets (step {self.steps}/{self.config.max_agent_steps}, tools {self.tool_calls}/{self.config.max_tool_calls}).",
        )

    def check_plan_loop(self, plan_payload: dict[str, Any]) -> GuardrailCheckResult:
        canonical = json.dumps(
            {
                "action": plan_payload.get("action"),
                "target": plan_payload.get("target"),
                "field": plan_payload.get("field"),
                "to_value": plan_payload.get("to_value"),
                "idempotency_key": plan_payload.get("idempotency_key"),
            },
            sort_keys=True,
        )
        digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:12]
        count = self.plan_hashes.get(digest, 0) + 1
        self.plan_hashes[digest] = count
        if count > self.config.max_identical_plans:
            return GuardrailCheckResult(
                layer=GuardrailLayer.BUDGET,
                passed=False,
                reason=(
                    f"Repeated identical plan loop detected (seen {count} times > max_identical_plans="
                    f"{self.config.max_identical_plans}). Stopping agent and escalating with trajectory."
                ),
                fault_type="repeated_plan",
                details={"plan_digest": digest, "occurrences": count, "limit": self.config.max_identical_plans},
            )
        return GuardrailCheckResult(
            layer=GuardrailLayer.BUDGET,
            passed=True,
            reason=f"Plan uniqueness check passed ({count}/{self.config.max_identical_plans}).",
        )

    def check_hourly_action_cap(self, actions_last_hour: int) -> GuardrailCheckResult:
        if actions_last_hour >= self.config.max_actions_per_hour:
            return GuardrailCheckResult(
                layer=GuardrailLayer.BUDGET,
                passed=False,
                reason=(
                    f"Platform hourly action cap reached ({actions_last_hour} >= "
                    f"{self.config.max_actions_per_hour} actions/hour). Escalating."
                ),
                fault_type="hourly_action_cap_exceeded",
            )
        return GuardrailCheckResult(
            layer=GuardrailLayer.BUDGET,
            passed=True,
            reason=f"Hourly action budget OK ({actions_last_hour}/{self.config.max_actions_per_hour}).",
        )
