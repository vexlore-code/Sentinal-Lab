"""Human-controlled, persistent bounded steps. Models never write incident state."""

from datetime import datetime, timedelta

from backend.core.guardrails import (
    GuardrailRefusal,
    injection_findings,
    plan_digest,
    validate_proposal,
)
from backend.core.lifecycle import IncidentError
from backend.ports.agent_tools import AgentReadTools


def authorize_agent_write(tx, incident, action, policy, now, key=None):
    if incident.get("_advanced", {}).get("read_only"):
        raise IncidentError(
            "TELEMETRY_DEGRADED", "Read-only fallback cannot authorize a write"
        )
    state = tx.get_agent(incident["incident_id"])
    if (
        tx.setting("kill_switch", False)
        or not state
        or state["autonomy"] in ("L0", "L1")
        or state["status"] in ("STOPPED", "ESCALATED")
    ):
        raise IncidentError(
            "AGENT_STOPPED", "Agent writes are disabled by human control"
        )
    approved = state.get("write_approval")
    exact = approved and approved["action_digest"] == plan_digest(
        {
            "action_id": action["action_id"],
            "target": action["target"],
            "changes": action["changes"],
        }
    )
    if (
        exact
        and (
            datetime.fromisoformat(now) - datetime.fromisoformat(approved["at"])
        ).total_seconds()
        > policy["approval_timeout_seconds"]
    ):
        exact = False
    if state["autonomy"] == "L2" and not action.get("approval") and not exact:
        raise IncidentError(
            "APPROVAL_REQUIRED", "L2 requires named human approval of this action"
        )
    if (
        state["autonomy"] == "L3"
        and (not action["reversible"] or action["idempotency_class"] != "idempotent")
        and not action.get("approval")
    ):
        raise IncidentError("APPROVAL_REQUIRED", "This action cannot run autonomously")
    if (
        action.get("approval")
        and (
            datetime.fromisoformat(now)
            - datetime.fromisoformat(action["approval"]["at"])
        ).total_seconds()
        > policy["approval_timeout_seconds"]
    ):
        raise IncidentError(
            "APPROVAL_EXPIRED", "Human approval expired; request another review"
        )
    since = (datetime.fromisoformat(now) - timedelta(hours=1)).isoformat()
    if tx.action_count_since(since, key) >= policy["max_actions_per_hour"]:
        raise IncidentError("ACTION_BUDGET", "Hourly action limit reached")


class AgentService:
    def __init__(self, incidents, reasoning, tools: AgentReadTools | None = None):
        self.incidents, self.reasoning = incidents, reasoning
        self.tools = tools
        self.store, self.clock, self.policy = (
            incidents.store,
            incidents.clock,
            incidents.policy.agent,
        )

    def initial(self):
        return {
            "autonomy": self.policy["default_autonomy"],
            "status": "IDLE",
            "steps": 0,
            "tool_calls": 0,
            "tokens": 0,
            "started_at": None,
            "version": 0,
            "plans": {},
            "proposal": None,
            "lease_until": None,
            "approval_requested_at": None,
        }

    def get(self, incident_id):
        with self.store.transaction() as tx:
            self.incidents._get(tx, incident_id)
            state = tx.get_agent(incident_id) or self.initial()
            if tx.setting("kill_switch", False):
                state.update(autonomy="L0", status="STOPPED")
            return {
                **state,
                "incident_id": incident_id,
                "kill_switch": tx.setting("kill_switch", False),
                "trajectory": tx.trajectory(incident_id),
                "limits": dict(self.policy),
            }

    def control(self, incident_id, autonomy, actor, role, note, takeover=False):
        self.incidents._human(actor, role)
        if autonomy not in ("L0", "L1", "L2", "L3") or not note.strip():
            raise IncidentError(
                "INVALID_INPUT", "Choose L0-L3 and supply a reason", 422
            )
        with self.store.transaction() as tx:
            incident = self.incidents._get(tx, incident_id)
            state = tx.get_agent(incident_id) or self.initial()
            if tx.setting("kill_switch", False) and autonomy != "L0":
                raise IncidentError(
                    "KILL_SWITCH",
                    "Release the global kill switch before raising autonomy",
                )
            state.update(
                autonomy="L0" if takeover else autonomy,
                status="STOPPED" if takeover else "IDLE",
                version=state["version"] + 1,
                lease_until=None,
            )
            state.pop("write_approval", None)
            tx.save_agent(incident_id, state)
            event = {
                "at": self.clock.now(),
                "event": "human_takeover" if takeover else "autonomy_changed",
                "actor": actor,
                "role": role,
                "note": note,
                "autonomy": state["autonomy"],
            }
            tx.append_trajectory(incident_id, event)
            self.incidents.event(
                tx,
                incident,
                event["event"],
                note,
                actor=actor,
                role=role,
                after={"autonomy": state["autonomy"]},
            )
        return self.get(incident_id)

    def kill(self, enabled, actor, role, note):
        self.incidents._human(actor, role)
        if not note.strip():
            raise IncidentError("INVALID_INPUT", "A reason is required", 422)
        with self.store.transaction() as tx:
            tx.set_setting("kill_switch", bool(enabled))
            if enabled:
                for incident_id, state in tx.agents():
                    state.update(
                        autonomy="L0",
                        status="STOPPED",
                        version=state["version"] + 1,
                        lease_until=None,
                    )
                    state.pop("write_approval", None)
                    tx.save_agent(incident_id, state)
                    tx.append_trajectory(
                        incident_id,
                        {
                            "at": self.clock.now(),
                            "event": "kill_switch",
                            "actor": actor,
                            "role": role,
                            "note": note,
                        },
                    )
                    self.incidents.event(
                        tx,
                        self.incidents._get(tx, incident_id),
                        "kill_switch",
                        note,
                        actor=actor,
                        role=role,
                        after={"autonomy": "L0"},
                    )
        return {"kill_switch": bool(enabled), "note": note}

    def _budget_reason(self, state, now):
        if state["steps"] >= self.policy["max_agent_steps"]:
            return "Maximum agent steps reached"
        if state["tool_calls"] >= self.policy["max_tool_calls"]:
            return "Maximum tool calls reached"
        if state["tokens"] >= self.policy["max_tokens"]:
            return "Maximum token budget reached"
        if (
            state["started_at"]
            and (now - datetime.fromisoformat(state["started_at"])).total_seconds()
            >= self.policy["max_seconds"]
        ):
            return "Maximum wall-clock budget reached"
        return None

    def approve_proposal(self, incident_id, actor, role, note):
        self.incidents._human(actor, role)
        with self.store.transaction() as tx:
            incident = self.incidents._get(tx, incident_id)
            state = tx.get_agent(incident_id)
            if (
                not state
                or not state.get("proposal")
                or state["autonomy"] != "L2"
                or tx.setting("kill_switch", False)
            ):
                raise IncidentError(
                    "APPROVAL_REFUSED", "An active L2 proposal is required"
                )
            action = self.incidents._action(
                incident, state["proposal"].get("action_id")
            )
            if action["decision"] != "ALLOWED" or action["executed"]:
                raise IncidentError(
                    "APPROVAL_REFUSED",
                    "Resolve the action's policy approval on Remediation first",
                )
            approved = {
                "actor": actor,
                "role": role,
                "note": note,
                "at": self.clock.now(),
                "action_digest": plan_digest(
                    {
                        "action_id": action["action_id"],
                        "target": action["target"],
                        "changes": action["changes"],
                    }
                ),
            }
            state.update(
                write_approval=approved, status="IDLE", approval_requested_at=None
            )
            tx.save_agent(incident_id, state)
            tx.append_trajectory(
                incident_id, {"event": "proposal_approved", **approved}
            )
            self.incidents.event(
                tx,
                incident,
                "agent_proposal_approved",
                note,
                actor=actor,
                role=role,
                record_id=action["action_id"],
                after=approved,
            )
        return self.get(incident_id)

    def step(self, incident_id):
        now = datetime.fromisoformat(self.clock.now())
        context = self.incidents.review_context(incident_id)
        with self.store.transaction() as tx:
            context["recent_tool_results"] = [
                event
                for event in tx.trajectory(incident_id)
                if event.get("event") == "tool_result"
            ][-3:]
            state = tx.get_agent(incident_id) or self.initial()
            if tx.setting("kill_switch", False) or state["status"] in (
                "STOPPED",
                "ESCALATED",
            ):
                raise IncidentError(
                    "AGENT_STOPPED", "Agent stopped; a human must review its controls"
                )
            if (
                state["status"] == "RUNNING"
                and state["lease_until"]
                and datetime.fromisoformat(state["lease_until"]) > now
            ):
                raise IncidentError("AGENT_BUSY", "A step is already running")
            reason = self._budget_reason(state, now)
            if (
                state["approval_requested_at"]
                and (
                    now - datetime.fromisoformat(state["approval_requested_at"])
                ).total_seconds()
                > self.policy["approval_timeout_seconds"]
            ):
                reason = "Approval request timed out; never auto-approved"
            if reason:
                state["status"] = "ESCALATED"
                tx.save_agent(incident_id, state)
                tx.append_trajectory(
                    incident_id,
                    {
                        "at": now.isoformat(),
                        "event": "guardrail_refused",
                        "layer": "budget",
                        "reason": reason,
                    },
                )
            else:
                state["steps"] += 1
                state["version"] += 1
                state["tool_calls"] += 1
                state["started_at"] = state["started_at"] or now.isoformat()
                state.update(
                    status="RUNNING",
                    lease_until=(
                        now + timedelta(seconds=self.policy["step_lease_seconds"])
                    ).isoformat(),
                )
                tx.save_agent(incident_id, state)
        if reason:
            self.incidents.escalate(incident_id, reason)
            return self.get(incident_id)
        version = state["version"]
        actions = context["incident"]["plan"]["actions"]
        choices = [
            a for a in actions if a["decision"] != "REFUSED" and not a["executed"]
        ]
        preferred = self.policy["preferred_ladder"]
        choices.sort(
            key=lambda a: (
                not bool(a.get("approval")),
                (
                    preferred.index(a["ladder_level"])
                    if a["ladder_level"] in preferred
                    else len(preferred)
                ),
            )
        )
        action = choices[0] if choices else None
        evidence_ids = {r["id"] for r in context["attribution"].get("evidence", [])}
        evidence_ids.update(
            c["change_id"] for c in context["attribution"].get("candidates", [])
        )
        with self.store.transaction() as tx:
            evidence_ids &= tx.evidence_ids(incident_id)
        tool = (
            "query_metrics"
            if state["autonomy"] == "L0"
            else "propose_plan" if action else "ask_review"
        )
        if (
            action
            and state["autonomy"] in ("L2", "L3")
            and action["decision"] == "ALLOWED"
            and (
                state["autonomy"] == "L3"
                or action.get("approval")
                or state.get("write_approval")
            )
        ):
            tool = "execute_action"
        if (
            state["autonomy"] != "L0"
            and context["attribution"]["status"] == "NEEDS_REVIEW"
        ):
            tool = "ask_review"
        proposal = {
            "action": tool,
            "evidence": sorted(evidence_ids),
            "summary": "Evidence-derived proposal; human policy remains authoritative.",
        }
        if tool == "ask_review":
            proposal["summary"] = self.policy["review_question"]
        if action:
            proposal.update(
                action_id=action["action_id"],
                target=action["target"],
                ladder_level=action["ladder_level"],
            )
        context["rules_proposal"] = proposal
        findings = injection_findings(
            [{"id": incident_id, "evidence": context["attribution"]}],
            self.policy["injection_patterns"],
        )
        try:
            result = self.reasoning.complete("propose", context)
        except Exception as error:
            result = {
                "text": "",
                "model": "unavailable",
                "tokens_used": 0,
                "degraded": True,
                "degraded_reason": type(error).__name__,
            }
        refused = None
        parsed = None
        try:
            if result.get("degraded"):
                raise GuardrailRefusal(
                    "reasoning",
                    result.get(
                        "degraded_reason", "Model unavailable; human review required"
                    ),
                )
            parsed = validate_proposal(
                result["text"],
                evidence_ids,
                self.policy["allowed_tools"],
                state["autonomy"],
                actions,
            )
            if parsed["action"] == "verify_recovery" and state["autonomy"] not in (
                "L2",
                "L3",
            ):
                raise GuardrailRefusal(
                    "policy", "Current autonomy cannot request verification"
                )
            if parsed.get("incident_id", incident_id) != incident_id:
                raise GuardrailRefusal("policy", "Proposal belongs to another incident")
        except GuardrailRefusal as error:
            refused = {"layer": error.layer, "reason": str(error)}
        escalate = None
        queue = False
        with self.store.transaction() as tx:
            current = tx.get_agent(incident_id)
            if current is None:
                raise IncidentError(
                    "NOT_FOUND",
                    "Incident was reset while reasoning was in progress",
                    404,
                )
            stopped = tx.setting("kill_switch", False) or current["version"] != version
            current["tokens"] += max(0, int(result.get("tokens_used", 0)))
            if stopped:
                refused = {
                    "layer": "policy",
                    "reason": "Human control changed while reasoning was running; result discarded",
                }
            else:
                budget = self._budget_reason(
                    {
                        **current,
                        "steps": current["steps"] - 1,
                        "tool_calls": current["tool_calls"] - 1,
                    },
                    datetime.fromisoformat(self.clock.now()),
                )
                if budget:
                    refused = {"layer": "budget", "reason": budget}
                if parsed:
                    digest = plan_digest(
                        {
                            k: v
                            for k, v in parsed.items()
                            if k
                            not in ("summary", "note", "idempotency_key", "incident_id")
                        }
                    )
                    current["plans"][digest] = current["plans"].get(digest, 0) + 1
                    if current["plans"][digest] > self.policy["max_identical_plans"]:
                        refused = {
                            "layer": "budget",
                            "reason": "Repeated identical plan limit reached",
                        }
                    current["proposal"] = parsed
                if refused:
                    current["status"] = (
                        "ESCALATED" if refused["layer"] == "budget" else "NEEDS_REVIEW"
                    )
                    if refused["layer"] == "budget":
                        escalate = refused["reason"]
                elif parsed["action"] in ("propose_plan", "open_revert_pr"):
                    current["status"] = "AWAITING_APPROVAL"
                    current["approval_requested_at"] = (
                        current["approval_requested_at"] or self.clock.now()
                    )
                else:
                    current["status"] = (
                        "IDLE" if parsed["action"] != "ask_review" else "NEEDS_REVIEW"
                    )
                    queue = parsed["action"] == "execute_action"
                current["lease_until"] = None
            trajectory = {
                "at": self.clock.now(),
                "event": "guardrail_refused" if refused else "step_completed",
                "input_digest": plan_digest(context),
                "reasoning_summary": (
                    parsed.get("summary", "") if parsed else "Invalid output"
                ),
                "tool": parsed.get("action") if parsed else None,
                "arguments": parsed,
                "guardrail": refused,
                "input_guardrails": findings,
                "model": result.get("model"),
                "duration_ms": result.get("duration_ms", 0),
                "tokens": result.get("tokens_used", 0),
            }
            tx.append_trajectory(incident_id, trajectory)
            tx.save_agent(incident_id, current)
        if escalate:
            self.incidents.escalate(incident_id, escalate)
        if queue and not refused:
            try:
                job = self.incidents.enqueue(
                    incident_id,
                    parsed["action_id"],
                    f"agent:{incident_id}:{state['steps']}:{version}",
                    agent=True,
                )
                with self.store.transaction() as tx:
                    tx.append_trajectory(
                        incident_id,
                        {
                            "at": self.clock.now(),
                            "event": "tool_result",
                            "tool": "execute_action",
                            "result": job,
                        },
                    )
            except IncidentError as error:
                with self.store.transaction() as tx:
                    latest = tx.get_agent(incident_id)
                    if latest["version"] == version and not tx.setting(
                        "kill_switch", False
                    ):
                        latest["status"] = "NEEDS_REVIEW"
                        tx.save_agent(incident_id, latest)
                    tx.append_trajectory(
                        incident_id,
                        {
                            "at": self.clock.now(),
                            "event": "guardrail_refused",
                            "layer": "policy",
                            "reason": error.message,
                        },
                    )
        if parsed and not refused and parsed["action"] == "verify_recovery":
            try:
                verification = self.incidents.verify(incident_id, agent=True)
                with self.store.transaction() as tx:
                    tx.append_trajectory(
                        incident_id,
                        {
                            "at": self.clock.now(),
                            "event": "tool_result",
                            "tool": "verify_recovery",
                            "result": verification,
                        },
                    )
            except IncidentError as error:
                with self.store.transaction() as tx:
                    tx.append_trajectory(
                        incident_id,
                        {
                            "at": self.clock.now(),
                            "event": "guardrail_refused",
                            "layer": "policy",
                            "reason": error.message,
                        },
                    )
        if (
            parsed
            and not refused
            and parsed["action"]
            in ("query_metrics", "query_logs", "get_trace", "list_changes")
        ):
            try:
                if self.tools is None:
                    raise ValueError("Read tools are not configured")
                tool_result = self.tools.read(
                    parsed["action"], context["incident"]["scenario"]
                )
            except Exception as error:
                tool_result = {"error": type(error).__name__, "degraded": True}
            with self.store.transaction() as tx:
                tx.append_trajectory(
                    incident_id,
                    {
                        "at": self.clock.now(),
                        "event": "tool_result",
                        "tool": parsed["action"],
                        "result": tool_result,
                    },
                )
        return self.get(incident_id)
