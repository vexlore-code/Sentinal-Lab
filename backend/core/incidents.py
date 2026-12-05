"""Driving incident commands, independent of FastAPI and SQLite."""

from copy import deepcopy
from dataclasses import asdict, replace
from backend.core.lifecycle import IncidentError, transition
from backend.core.planning import build_incident, public_incident
from backend.core.planning import plan_recovery
from backend.core.ports.git_remediation import GitRemediation


class IncidentService:
    def __init__(self, store, policy, clock, remediation=None):
        self.store, self.policy, self.clock, self.remediation = (
            store,
            policy,
            clock,
            remediation,
        )

    def event(
        self,
        tx,
        incident,
        kind,
        note,
        before=None,
        after=None,
        actor="system",
        role="platform",
        record_id=None,
    ):
        tx.append(
            incident["incident_id"],
            {
                "event_type": kind,
                "at": self.clock.now(),
                "actor": actor,
                "role": role,
                "record_id": record_id or incident["incident_id"],
                "note": note,
                "before": before,
                "after": after,
            },
        )

    def get_or_create(self, fixture, evaluation, attribution, impact):
        with self.store.transaction() as tx:
            incident = tx.find_scenario(fixture.scenario)
            if incident:
                if self.remediation:
                    self.remediation.seed(tx, incident)
                self.import_prior_remediation(tx, incident)
                tx.save(incident)
                return public_incident(incident)
            return self._create(tx, fixture, evaluation, attribution, impact)

    def _create(self, tx, fixture, evaluation, attribution, impact):
        incident = build_incident(fixture, evaluation, attribution, impact, self.policy)
        desired = incident["status"]
        incident["status"] = "DETECTED"
        tx.save(incident)
        self.event(
            tx,
            incident,
            "incident_detected",
            fixture.title,
            after={"status": "DETECTED"},
        )
        transition(incident, "ATTRIBUTING")
        self.event(
            tx,
            incident,
            "indicator_computed",
            "Computed from measured user-visible requests; exclusions applied.",
            before={"status": "DETECTED"},
            after={**incident["_indicator"], "status": "ATTRIBUTING"},
        )
        outcome = attribution.status
        transition(incident, outcome)
        self.event(
            tx,
            incident,
            "cause_attributed" if outcome == "ATTRIBUTED" else "cause_declined",
            attribution.summary,
            before={"status": "ATTRIBUTING"},
            after={"status": outcome, "evidence": incident["_attribution"]["evidence"]},
        )
        self.event(
            tx,
            incident,
            "severity_changed",
            impact["severity"]["reason"],
            after=impact["severity"],
        )
        if outcome == "ATTRIBUTED":
            transition(incident, "PLANNING")
        self.event(
            tx,
            incident,
            "plan_proposed",
            "Configured recovery ladder, least to most invasive.",
            after={
                "status": incident["status"],
                "actions": incident["plan"]["actions"],
            },
        )
        if desired == "ESCALATED":
            transition(incident, "ESCALATED")
            incident["evidence_bundle"] = self.evidence_bundle(incident)
            self.event(
                tx,
                incident,
                "incident_escalated",
                "A self-healing owner would overwrite the proposed fix; recommend a Git revert PR.",
                before={"status": "PLANNING"},
                after={
                    "status": "ESCALATED",
                    "evidence_bundle": incident["evidence_bundle"],
                },
            )
        elif desired == "AWAITING_APPROVAL":
            transition(incident, "AWAITING_APPROVAL")
            for action in incident["plan"]["actions"]:
                if action["decision"] == "HELD_FOR_APPROVAL":
                    self.event(
                        tx,
                        incident,
                        "approval_requested",
                        action["reason"],
                        after={
                            "status": incident["status"],
                            "evidence": action["evidence"],
                        },
                        record_id=action["action_id"],
                    )
        if self.remediation:
            self.remediation.seed(tx, incident)
        self.import_prior_remediation(tx, incident)
        tx.save(incident)
        return public_incident(incident)

    def evidence_bundle(self, incident):
        return {
            "attribution": incident["_attribution"],
            "impact": incident["_impact"],
            "plan": deepcopy(incident["plan"]),
            "verification": incident.get("verification"),
            "simulation": "simulated",
        }

    def _get(self, tx, incident_id):
        incident = tx.get(incident_id)
        if incident is None:
            raise IncidentError(
                "NOT_FOUND", f"Incident '{incident_id}' was not found.", 404
            )
        return incident

    def get(self, incident_id):
        with self.store.transaction() as tx:
            return public_incident(self._get(tx, incident_id))

    def history(self, incident_id):
        with self.store.transaction() as tx:
            self._get(tx, incident_id)
            return tx.events(incident_id)

    def revert_pr_draft(self, incident_id, revisions, git_remediation: GitRemediation):
        with self.store.transaction() as tx:
            incident = self._get(tx, incident_id)
            refused = any(
                action["ladder_level"] == "roll_back" and action["decision"] == "REFUSED"
                and any(f.get("guard") == "self-heal-ownership" and f.get("decision") == "REFUSED"
                        for f in action.get("evidence", []))
                for action in incident["plan"]["actions"]
            )
            if incident["status"] != "ESCALATED" or not refused:
                raise IncidentError("NOT_FOUND", "A Git revert draft does not apply to this incident.", 404)
            draft = git_remediation.draft_revert(incident, revisions, self.policy.safety["approval_roles"])
            if draft is None:
                raise IncidentError("NOT_FOUND", "No complete fixture-supported Git revert draft is available.", 404)
            self.event(tx, incident, "revert_pr_drafted", "Dry run — not opened. No Git or cluster change was made.", after=draft)
            return draft

    def command(
        self, incident_id, operation, actor="system", role="platform", record_id=None
    ):
        failure = None
        with self.store.transaction() as tx:
            before = self._get(tx, incident_id)
            incident = deepcopy(before)
            try:
                with tx.operation():
                    result = operation(tx, incident)
                    tx.save(incident)
            except IncidentError as error:
                failure = error
                refused_action = next(
                    (
                        a
                        for a in before["plan"]["actions"]
                        if a["action_id"] == record_id
                    ),
                    None,
                )
                refusal = {"status": before["status"], "code": error.code}
                if refused_action:
                    refusal.update(
                        guard=refused_action["guard"],
                        evidence=deepcopy(refused_action["evidence"]),
                        target=refused_action["target"],
                    )
                self.event(
                    tx,
                    before,
                    "transition_refused",
                    error.message,
                    before={"status": before["status"]},
                    after=refusal,
                    actor=actor,
                    role=role,
                    record_id=record_id,
                )
        if failure:
            raise failure
        return result

    def change_state(self, incident_id, destination):
        def operation(tx, incident):
            previous = incident["status"]
            transition(incident, destination)
            self.event(
                tx,
                incident,
                "state_changed",
                f"Moved to {destination}.",
                before={"status": previous},
                after={"status": destination},
            )
            return public_incident(incident)

        return self.command(incident_id, operation)

    def _action(self, incident, action_id):
        action = next(
            (a for a in incident["plan"]["actions"] if a["action_id"] == action_id),
            None,
        )
        if action is None:
            raise IncidentError(
                "NOT_FOUND",
                f"Action '{action_id}' was not found in this incident.",
                404,
            )
        return action

    def _human(self, actor, role):
        if not actor.strip() or role not in self.policy.safety["approval_roles"]:
            raise IncidentError(
                "FORBIDDEN", "An authorized human approval role is required.", 403
            )

    def review_analysis(self, incident_id, actor, role, note, intent=None, correct=False):
        def operation(tx, incident):
            self._human(actor, role)
            records = tx.analyses(incident_id)
            if not records:
                raise IncidentError("ANALYSIS_REQUIRED", "Generate an advisory analysis before reviewing it.")
            latest = records[-1]
            allowed = ("likely_mistake", "deliberate_mitigation", "unclear")
            if correct and intent not in allowed:
                raise IncidentError("INVALID_INPUT", "Choose a supported change intent.", 422)
            previous = deepcopy(incident.get("analysis_review")) or {"change_intent": latest["output"]["change_intent"]}
            record = {"analysis_id": latest["analysis_id"], "decision": "corrected" if correct else "accepted",
                      "change_intent": intent if correct else latest["output"]["change_intent"],
                      "actor": actor, "role": role, "note": note, "at": self.clock.now()}
            incident["analysis_review"] = record
            self.event(tx, incident, "analysis_corrected" if correct else "analysis_accepted", note,
                       before=previous, after=record, actor=actor, role=role, record_id=latest["analysis_id"])
            return public_incident(incident)
        return self.command(incident_id, operation, actor, role)

    def stop_reasoning(self, tx, incident, reason):
        incident["reasoning_stopped"] = {"reason": reason, "at": self.clock.now()}
        previous = incident["status"]
        if previous in ("PLANNING", "AWAITING_APPROVAL", "EXECUTING", "VERIFYING"):
            transition(incident, "ESCALATED")
            incident["evidence_bundle"] = self.evidence_bundle(incident)
        self.event(tx, incident, "reasoning_budget_stopped", reason,
                   before={"status": previous}, after={"status": incident["status"], "reasoning_stopped": incident["reasoning_stopped"]})
        tx.save(incident)

    def review_attribution(self, incident_id, actor, role, note, fixture, attribution, impact,
                           candidate_id=None, object_kind=None, object_name=None, field=None, correct=False):
        def operation(tx, incident):
            self._human(actor, role)
            if incident["status"] not in ("NEEDS_REVIEW", "PLANNING", "AWAITING_APPROVAL") or any(a["executed"] for a in incident["plan"]["actions"]):
                raise IncidentError("REVIEW_REFUSED", "Attribution can only be reviewed before execution; existing recovery history is preserved.")
            candidates = list(attribution.candidates)
            if candidate_id:
                matches = [c for c in candidates if c.change_id == candidate_id]
            elif object_kind or object_name or field:
                matches = [c for c in candidates if c.object_kind == object_kind and c.object_name == object_name and c.field == field]
            elif not correct and candidates:
                stored = incident["_attribution"]["candidates"]
                selected_id = stored[0]["change_id"] if stored else candidates[0].change_id
                matches = [c for c in candidates if c.change_id == selected_id]
            else:
                matches = []
            if not matches:
                raise IncidentError("UNKNOWN_CANDIDATE", "Choose an evidenced candidate or enter its exact known object and field; invented targets are refused.", 404)
            chosen = matches[0]
            updated = replace(attribution, status="ATTRIBUTED", candidates=tuple([chosen] + [c for c in candidates if c != chosen]))
            previous = {"status": incident["status"], "attribution": deepcopy(incident["_attribution"])}
            if incident["status"] in ("PLANNING", "AWAITING_APPROVAL"):
                transition(incident, "NEEDS_REVIEW")
            transition(incident, "ATTRIBUTING")
            transition(incident, "ATTRIBUTED")
            incident["_attribution"] = asdict(updated)
            incident["_operator_attribution"] = True
            incident["_impact"] = deepcopy(impact)
            incident["plan"], incident["_revision"] = plan_recovery(fixture, updated, impact, self.policy)
            transition(incident, "PLANNING")
            if any(a["guard"] == "self-heal-ownership" for a in incident["plan"]["actions"]):
                transition(incident, "ESCALATED")
                incident["evidence_bundle"] = self.evidence_bundle(incident)
            elif any(a["decision"] == "HELD_FOR_APPROVAL" for a in incident["plan"]["actions"]):
                transition(incident, "AWAITING_APPROVAL")
            review = {"decision": "corrected" if correct else "confirmed", "candidate_change_id": chosen.change_id,
                      "actor": actor, "role": role, "note": note, "at": self.clock.now()}
            incident["attribution_review"] = review
            self.event(tx, incident, "attribution_corrected" if correct else "attribution_confirmed", note,
                       before=previous, after={"status": incident["status"], "attribution": incident["_attribution"], **review},
                       actor=actor, role=role, record_id=chosen.change_id)
            self.event(tx, incident, "plan_proposed", "Replanned from the human-reviewed attribution; previous approval cannot authorize new arguments.",
                       after={"status": incident["status"]}, actor=actor, role=role)
            return public_incident(incident)
        return self.command(incident_id, operation, actor, role)

    def _assess(self, incident, action):
        from backend.core.safety import SafetyChain, SafetyContext

        action.update(
            SafetyChain().assess(
                SafetyContext(
                    action,
                    incident["_context"],
                    incident["_revision"],
                    self.policy,
                    incident["_decision_time"],
                )
            )
        )

    def approve(self, incident_id, action_id, actor, role, note):
        def operation(tx, incident):
            action = self._action(incident, action_id)
            self._human(actor, role)
            controls = tx.settings() or self.policy.reasoning
            autonomy_hold = controls.get("autonomy_level") == "L2" and action["decision"] == "ALLOWED" and not action.get("executed")
            if (
                incident["status"] not in ("AWAITING_APPROVAL", "PLANNING")
                or (action["decision"] != "HELD_FOR_APPROVAL" and not autonomy_hold)
                or action.get("rejected")
            ):
                raise IncidentError(
                    "APPROVAL_REFUSED",
                    "Only a held action in a pending plan can be approved; a safety refusal cannot be overridden.",
                )
            previous = {
                "decision": action["decision"],
                "evidence": deepcopy(action["evidence"]),
                "status": incident["status"],
            }
            action["approval_evidence"] = deepcopy(action["evidence"])
            action["approved_by"] = actor
            action["approval"] = {
                "actor": actor,
                "role": role,
                "note": note,
                "at": self.clock.now(),
            }
            self._assess(incident, action)
            if action["decision"] != "ALLOWED":
                raise IncidentError("ACTION_REFUSED", action["reason"])
            if incident["status"] == "PLANNING":
                transition(incident, "AWAITING_APPROVAL")
            transition(incident, "EXECUTING")
            self.event(
                tx,
                incident,
                "action_approved",
                note,
                before=previous,
                after={
                    "decision": action["decision"],
                    "status": incident["status"],
                    "approved_by": actor,
                },
                actor=actor,
                role=role,
                record_id=action_id,
            )
            return public_incident(incident)

        return self.command(incident_id, operation, actor, role, action_id)

    def reject(self, incident_id, action_id, actor, role, note):
        def operation(tx, incident):
            action = self._action(incident, action_id)
            self._human(actor, role)
            if (
                incident["status"] not in ("AWAITING_APPROVAL", "PLANNING")
                or action["executed"]
                or action["decision"] != "HELD_FOR_APPROVAL"
            ):
                raise IncidentError(
                    "REJECTION_REFUSED", "Only a pending held action can be rejected."
                )
            previous = {"status": incident["status"], "decision": action["decision"]}
            action.update(
                rejected=True, decision="REFUSED", guard="human-decision", reason=note
            )
            if incident["status"] == "PLANNING":
                transition(incident, "AWAITING_APPROVAL")
            transition(incident, "NEEDS_REVIEW")
            self.event(
                tx,
                incident,
                "action_rejected",
                note,
                before=previous,
                after={"status": incident["status"], "decision": "REFUSED"},
                actor=actor,
                role=role,
                record_id=action_id,
            )
            return public_incident(incident)

        return self.command(incident_id, operation, actor, role, action_id)

    def execute(self, incident_id, action_id, key):
        from backend.core.commands import RecoveryCommand

        def operation(tx, incident):
            action = self._action(incident, action_id)
            existing = tx.execution(key)
            controls = tx.settings() or self.policy.reasoning
            if controls.get("kill_switch"):
                raise IncidentError("KILL_SWITCH_ON", "kill switch on")
            if controls.get("autonomy_level", "L3") in ("L0", "L1"):
                raise IncidentError("AUTONOMY_REFUSED", "Observe/suggest mode does not permit execution; an operator must choose L2 or L3.")
            if controls.get("autonomy_level") == "L2" and not action.get("approved_by"):
                raise IncidentError("APPROVAL_REQUIRED", "L2 requires a named human to approve this exact action.")
            if existing:
                if (
                    existing["incident_id"] != incident_id
                    or existing["action_id"] != action_id
                ):
                    raise IncidentError(
                        "IDEMPOTENCY_CONFLICT",
                        "This idempotency key belongs to a different incident or action.",
                    )
                self.event(
                    tx,
                    incident,
                    "action_replayed",
                    "The existing effect was returned without applying it again.",
                    record_id=action_id,
                    after={"idempotency_key": key, "simulation": "simulated"},
                )
                return {"result": "replayed", "incident": public_incident(incident)}
            self._assess(incident, action)
            command = RecoveryCommand(action)
            command.precondition()
            if incident["status"] not in ("PLANNING", "AWAITING_APPROVAL", "EXECUTING"):
                raise IncidentError(
                    "INVALID_TRANSITION", f"Cannot execute from {incident['status']}."
                )
            previous = incident["status"]
            if previous == "AWAITING_APPROVAL" and action["decision"] == "ALLOWED":
                transition(incident, "EXECUTING")
            elif previous == "PLANNING":
                transition(incident, "EXECUTING")
            self.remediation.seed(tx, incident)
            if action["ladder_level"] == "escalate":
                result = {
                    "simulation": "simulated",
                    "action_id": action_id,
                    "changes": [],
                }
                transition(incident, "ESCALATED")
                incident["evidence_bundle"] = self.evidence_bundle(incident)
                self.event(
                    tx,
                    incident,
                    "incident_escalated",
                    action["description"],
                    after=incident["evidence_bundle"],
                )
            else:
                try:
                    result = command.execute(self.remediation, tx, incident)
                except IncidentError:
                    raise
                except Exception as error:
                    raise IncidentError(
                        "EXECUTION_FAILED",
                        f"Simulated adapter failed ({type(error).__name__}); no mutation was committed.",
                        503,
                    ) from error
                transition(incident, "VERIFYING")
            action["executed"] = True
            action["execution"] = result
            incident["_last_action_id"] = action_id
            incident["verification"] = None
            tx.record_execution(key, incident_id, action_id, result)
            approval = action.get("approval") or {
                "actor": "system",
                "role": "automation",
            }
            self.event(
                tx,
                incident,
                "action_executed",
                "Simulated command completed; recovery has not yet been assumed.",
                before={
                    "status": previous,
                    "values": [
                        {
                            "target": c["target"],
                            "field": c["field"],
                            "value": c["before"],
                        }
                        for c in result["changes"]
                    ],
                },
                after={"status": incident["status"], **result, "idempotency_key": key},
                actor=approval["actor"],
                role=approval["role"],
                record_id=action_id,
            )
            return {"result": "applied", "incident": public_incident(incident)}

        return self.command(incident_id, operation, record_id=action_id)

    def verify(self, incident_id):
        def operation(tx, incident):
            if (
                incident["status"] != "VERIFYING"
                or not incident.get("_last_action_id")
                or incident["verification"] is not None
            ):
                raise IncidentError(
                    "VERIFICATION_REFUSED",
                    "Verification requires a new completed execution in VERIFYING.",
                )
            verification = self.remediation.observe(tx, incident, self.policy)
            incident["_verification_attempts"] += 1
            incident["verification"] = verification
            self.event(
                tx,
                incident,
                "verification_recorded",
                verification["note"],
                after={**verification, "attempt": incident["_verification_attempts"]},
            )
            if not (verification["cause_removed"] and verification["symptom_resolved"]):
                if (
                    incident["_verification_attempts"]
                    >= self.policy.verification["max_verification_attempts"]
                ):
                    transition(incident, "ESCALATED")
                    incident["evidence_bundle"] = self.evidence_bundle(incident)
                    self.event(
                        tx,
                        incident,
                        "incident_escalated",
                        "Verification attempt limit reached; a human must review the failed recovery.",
                        before={"status": "VERIFYING"},
                        after={
                            "status": "ESCALATED",
                            "evidence_bundle": incident["evidence_bundle"],
                        },
                    )
                else:
                    transition(incident, "PLANNING")
                    self.event(
                        tx,
                        incident,
                        "plan_proposed",
                        verification["note"],
                        before={"status": "VERIFYING"},
                        after={"status": "PLANNING"},
                    )
            return public_incident(incident)

        return self.command(incident_id, operation)

    def close(self, incident_id, actor, role, note):
        def operation(tx, incident):
            self._human(actor, role)
            verification = incident.get("verification")
            if (
                incident["status"] != "VERIFYING"
                or not verification
                or not verification["cause_removed"]
                or not verification["symptom_resolved"]
            ):
                raise IncidentError(
                    "CLOSE_REFUSED",
                    "A completed, recovered verification is required before a human can close the incident.",
                )
            incident["closure"] = {
                "actor": actor,
                "role": role,
                "note": note,
                "at": self.clock.now(),
                "verification": deepcopy(verification),
            }
            incident["budget_consumed"] = incident["_budget_fraction"]
            incident["budget_consumed_failures"] = incident["_indicator"]["errors"]
            transition(incident, "RESOLVED")
            self.event(
                tx,
                incident,
                "incident_closed",
                note,
                before={"status": "VERIFYING", "budget_consumed": None},
                after={
                    "status": "RESOLVED",
                    "budget_consumed": incident["budget_consumed"],
                    "budget_consumed_failures": incident["budget_consumed_failures"],
                    "closure": incident["closure"],
                },
                actor=actor,
                role=role,
            )
            return public_incident(incident)

        return self.command(incident_id, operation, actor, role)

    def import_prior_remediation(self, tx, incident):
        attempt = incident["_context"].get("remediation_attempt")
        if (
            not attempt
            or incident.get("_prior_action")
            or incident["status"] in ("RESOLVED", "ESCALATED")
        ):
            return
        template = next(
            (
                a
                for a in incident["plan"]["actions"]
                if a["ladder_level"] == attempt.get("action")
            ),
            None,
        )
        revision = incident.get("_revision")
        if template is None or revision is None or attempt.get("applied_value") is None:
            return  # Insufficient historical evidence: retain NEEDS_REVIEW.
        from uuid import uuid4

        prior = deepcopy(template)
        prior.update(
            action_id=str(uuid4()),
            executed=True,
            imported=True,
            approved_by=None,
            description="Imported prior remediation evidence; this is not a newly authorized command.",
        )
        prior["changes"] = [
            {
                "target": attempt["target"],
                "field": revision["field"],
                "before": str(revision["current_value"]),
                "after": str(attempt["applied_value"]),
            }
        ]
        incident["_prior_action"] = prior
        incident["_last_action_id"] = prior["action_id"]
        incident["prior_remediation"] = {
            **attempt,
            "action_id": prior["action_id"],
            "simulation": "simulated",
        }
        if incident["status"] == "NEEDS_REVIEW":
            incident["_importing_prior_remediation"] = True
            transition(incident, "PLANNING")
            incident.pop("_importing_prior_remediation")
            self.event(
                tx,
                incident,
                "plan_proposed",
                "Review the evidenced earlier remediation; the cause remains unproven.",
                before={"status": "NEEDS_REVIEW"},
                after={
                    "status": "PLANNING",
                    "attribution_status": incident["_attribution"]["status"],
                },
            )
        transition(incident, "EXECUTING")
        for change in prior["changes"]:
            tx.set_cluster_value(
                incident["incident_id"],
                change["target"],
                change["field"],
                change["after"],
            )
        transition(incident, "VERIFYING")
        self.event(
            tx,
            incident,
            "action_executed",
            "Imported an earlier simulated attempt, without re-executing it or claiming a cause.",
            before={"status": "PLANNING"},
            after={
                "status": "VERIFYING",
                "source": deepcopy(attempt),
                "simulation": "simulated",
            },
            actor="fixture-replay",
            role="historical-import",
            record_id=prior["action_id"],
        )

    def reset(self, analyzed_scenarios):
        with self.store.transaction() as tx:
            tx.reset_demo()
            records = [self._create(tx, *analysis) for analysis in analyzed_scenarios]
            return {
                "status": "reset",
                "simulation": "simulated",
                "scenarios": [r["scenario"] for r in records],
                "incident_ids": [r["incident_id"] for r in records],
            }
