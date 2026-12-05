"""Persistent observe → model plan → outbox action → verify/reflect coordinator.

Each tick does at most one bounded operation. Human holds pause the loop; only
the separate worker dispatches effects. Closure always remains a human command.
"""

from datetime import datetime, timedelta
from time import monotonic

from backend.core.guardrails import plan_digest, injection_findings
from backend.core.lifecycle import IncidentError


class BoundedAgentLoop:
    def __init__(self, agent):
        self.agent = agent
        self.store, self.clock, self.policy = agent.store, agent.clock, agent.policy

    def start(self, incident_id, actor, role, note):
        self.agent.incidents._human(actor, role)
        with self.store.transaction() as tx:
            incident = self.agent.incidents._get(tx, incident_id)
            state = tx.get_agent(incident_id) or self.agent.initial()
            if (
                tx.setting("kill_switch", False)
                or state["status"] in ("STOPPED", "ESCALATED")
                or incident["status"] in ("RESOLVED", "ESCALATED")
            ):
                raise IncidentError(
                    "AGENT_STOPPED",
                    "Human review is required before starting this loop",
                )
            if state.get("loop_enabled"):
                raise IncidentError(
                    "AGENT_ALREADY_RUNNING", "This bounded loop is already enabled"
                )
            state.update(
                loop_enabled=True,
                loop_phase="observe",
                loop_read_index=0,
                loop_lease_until=None,
            )
            tx.save_agent(incident_id, state)
            tx.append_trajectory(
                incident_id,
                {
                    "at": self.clock.now(),
                    "event": "loop_started",
                    "actor": actor,
                    "role": role,
                    "note": note,
                },
            )
        return self.agent.get(incident_id)

    def tick(self):
        now = datetime.fromisoformat(self.clock.now())
        selected = None
        with self.store.transaction() as tx:
            if tx.setting("kill_switch", False):
                return None
            for incident_id, state in tx.agents():
                if not state.get("loop_enabled") or state["status"] in (
                    "STOPPED",
                    "ESCALATED",
                    "NEEDS_REVIEW",
                ):
                    continue
                if (
                    state.get("loop_lease_until")
                    and datetime.fromisoformat(state["loop_lease_until"]) > now
                ):
                    continue
                if state["status"] == "RUNNING":
                    if (
                        state.get("lease_until")
                        and datetime.fromisoformat(state["lease_until"]) > now
                    ):
                        continue
                    state.update(
                        status="IDLE", version=state["version"] + 1, lease_until=None
                    )
                    tx.append_trajectory(
                        incident_id,
                        {
                            "at": self.clock.now(),
                            "event": "expired_step_recovered",
                            "reason": "Previous worker step lease expired; stale model output cannot execute",
                        },
                    )
                selected = incident_id
                state["loop_lease_until"] = (
                    now + timedelta(seconds=self.policy["step_lease_seconds"])
                ).isoformat()
                tx.save_agent(incident_id, state)
                break
        if selected is None:
            return None
        try:
            self.advance(selected)
        except IncidentError as error:
            with self.store.transaction() as tx:
                state = tx.get_agent(selected)
                if state is None:
                    return None
                if not tx.setting("kill_switch", False) and state["status"] not in (
                    "STOPPED",
                    "ESCALATED",
                ):
                    state.update(
                        status="NEEDS_REVIEW",
                        loop_enabled=False,
                        review_question=self.policy["review_question"],
                    )
                    tx.save_agent(selected, state)
                tx.append_trajectory(
                    selected,
                    {
                        "at": self.clock.now(),
                        "event": "tool_failed",
                        "guardrail": {"layer": "tool", "reason": error.message},
                    },
                )
        finally:
            with self.store.transaction() as tx:
                state = tx.get_agent(selected)
                if state is not None:
                    state["loop_lease_until"] = None
                    tx.save_agent(selected, state)
        return self.agent.get(selected)

    def record_tool(self, incident_id, tool, arguments, function):
        with self.store.transaction() as tx:
            state = tx.get_agent(incident_id)
            reason = self.agent._budget_reason(
                state, datetime.fromisoformat(self.clock.now())
            )
            if tx.setting("kill_switch", False) or state["status"] == "STOPPED":
                raise IncidentError("AGENT_STOPPED", "Human control stopped the loop")
            if reason:
                state.update(status="ESCALATED", loop_enabled=False)
                tx.save_agent(incident_id, state)
            else:
                state["steps"] += 1
                state["tool_calls"] += 1
                state["started_at"] = state["started_at"] or self.clock.now()
                tx.save_agent(incident_id, state)
        if reason:
            self.agent.incidents.escalate(incident_id, reason)
            raise IncidentError("AGENT_BUDGET", reason)
        started = monotonic()
        try:
            result = function()
        except IncidentError:
            raise
        except Exception as error:
            raise IncidentError(
                "TOOL_UNAVAILABLE",
                f"Scoped tool failed ({type(error).__name__}); restore evidence and review",
                503,
            ) from error
        with self.store.transaction() as tx:
            tx.append_trajectory(
                incident_id,
                {
                    "at": self.clock.now(),
                    "event": "tool_result",
                    "input_digest": plan_digest(arguments),
                    "reasoning_summary": "Observe and reflect using a scoped tool; no model authorization",
                    "tool": tool,
                    "arguments": arguments,
                    "result": result,
                    "guardrail": None,
                    "duration_ms": round((monotonic() - started) * 1000, 2),
                    "tokens": 0,
                    "input_guardrails": injection_findings(
                        [{"id": incident_id, "data": result}],
                        self.policy["injection_patterns"],
                    ),
                },
            )
        return result

    def update(self, incident_id, **changes):
        with self.store.transaction() as tx:
            state = tx.get_agent(incident_id)
            if not tx.setting("kill_switch", False) and state["status"] != "STOPPED":
                state.update(changes)
                tx.save_agent(incident_id, state)

    def advance(self, incident_id):
        state = self.agent.get(incident_id)
        phase = state.get("loop_phase", "observe")
        incident = self.agent.incidents.get(incident_id)
        if phase == "observe":
            tools = self.policy["loop_read_tools"]
            index = state.get("loop_read_index", 0)
            tool = tools[index]
            result = self.record_tool(
                incident_id,
                tool,
                {"scenario": incident["scenario"]},
                lambda: self.agent.tools.read(tool, incident["scenario"]),
            )
            if result.get("degraded"):
                self.update(
                    incident_id,
                    status="NEEDS_REVIEW",
                    loop_enabled=False,
                    review_question="Live telemetry is unavailable. Restore the configured backend and review fresh evidence before continuing.",
                )
                return
            if index + 1 == len(tools):
                self.update(
                    incident_id,
                    loop_phase="plan" if state["autonomy"] != "L0" else "done",
                    loop_enabled=state["autonomy"] != "L0",
                )
            else:
                self.update(incident_id, loop_read_index=index + 1)
        elif phase == "plan":
            if state["status"] == "AWAITING_APPROVAL":
                action_id = (state.get("proposal") or {}).get("action_id")
                approved = next(
                    (
                        action
                        for action in incident["plan"]["actions"]
                        if action["action_id"] == action_id and action.get("approval")
                    ),
                    None,
                )
                if state["autonomy"] in ("L2", "L3") and approved:
                    self.update(incident_id, status="IDLE", approval_requested_at=None)
                    return
                self.expire_approval(incident_id, state)
                return
            result = self.agent.step(incident_id)
            jobs = [
                entry.get("result", {})
                for entry in result["trajectory"]
                if entry.get("tool") == "execute_action"
                and entry.get("event") == "tool_result"
            ]
            if jobs:
                self.update(
                    incident_id, loop_phase="wait_job", loop_job=jobs[-1]["job_id"]
                )
            elif result["status"] == "NEEDS_REVIEW":
                self.update(
                    incident_id,
                    loop_enabled=False,
                    review_question=self.policy["review_question"],
                )
        elif phase == "wait_job":
            with self.store.transaction() as tx:
                job = tx.job(state["loop_job"])
            if job and job["state"] == "DONE":
                self.update(incident_id, loop_phase="reflect")
            elif not job or job["state"] in ("REFUSED", "FAILED"):
                raise IncidentError(
                    "ACTION_FAILED", job.get("error") if job else "Dispatch job missing"
                )
        elif phase == "reflect":
            result = self.record_tool(
                incident_id,
                "verify_recovery",
                {"incident_id": incident_id},
                lambda: self.agent.incidents.verify(incident_id, agent=True),
            )
            healthy = result.get("verification", {}).get(
                "cause_removed"
            ) and result.get("verification", {}).get("symptom_resolved")
            self.update(
                incident_id,
                loop_enabled=False,
                loop_phase="done",
                status="AWAITING_CLOSURE" if healthy else "ESCALATED",
            )

    def expire_approval(self, incident_id, state):
        at = state.get("approval_requested_at")
        if (
            at
            and (
                datetime.fromisoformat(self.clock.now()) - datetime.fromisoformat(at)
            ).total_seconds()
            > self.policy["approval_timeout_seconds"]
        ):
            self.agent.step(
                incident_id
            )  # Shared budget guard records escalation; never auto-approve.
