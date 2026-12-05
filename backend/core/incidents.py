"""Driving incident commands, independent of FastAPI and SQLite."""

from copy import deepcopy
from dataclasses import asdict
from backend.core.lifecycle import IncidentError, transition
from backend.core.planning import build_incident, public_incident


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
                self.register_evidence(tx, incident, fixture)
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
        self.register_evidence(tx, incident, fixture)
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

    def register_evidence(self, tx, incident, fixture):
        groups = [
            ("metric", [asdict(metric) for metric in fixture.metrics]),
            ("log", fixture.log_lines),
            ("span", fixture.trace_spans),
            ("change", fixture.config_revisions),
            ("metric", fixture.extra.get("metric_records", [])),
        ]
        for kind, records in groups:
            for record in records:
                if record.get("id"):
                    tx.save_evidence(incident["incident_id"], kind, dict(record))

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

    def review_context(self, incident_id):
        with self.store.transaction() as tx:
            incident = self._get(tx, incident_id)
            return {
                "incident": public_incident(incident),
                "history": tx.events(incident_id),
                "attribution": deepcopy(incident["_attribution"]),
                "indicator": deepcopy(incident["_indicator"]),
                "impact": deepcopy(incident["_impact"]),
            }

    def mark_advanced(self, incident_id, metadata):
        def operation(tx, incident):
            if not incident.get("_advanced"):
                incident["_advanced"] = metadata
                incident["analysis_kind"] = "advanced"
                if metadata.get("metastable"):
                    from uuid import uuid4

                    template = next(
                        a
                        for a in incident["plan"]["actions"]
                        if a["ladder_level"] == "circuit_break"
                    )
                    held = deepcopy(template)
                    held.update(
                        action_id=str(uuid4()),
                        ladder_level="load_shed",
                        description=metadata["shedding_description"],
                        target=metadata.get("shedding_target"),
                        changes=[],
                        executed=False,
                        approved_by=None,
                        requires_approval=True,
                    )
                    held["blast_radius_detail"] = {
                        "scope": "route",
                        "service_count": 1,
                        "replicas": 0,
                        "targets": [held["target"]],
                    }
                    held["blast_radius"] = "one observed route: " + str(held["target"])
                    self._assess(incident, held)
                    incident["plan"]["actions"].append(held)
                self.event(
                    tx,
                    incident,
                    "advanced_observations_linked",
                    "Advanced counter-based verification is required",
                    after=metadata,
                )
            elif any(
                incident["_advanced"].get(key) != metadata.get(key)
                for key in ("source", "read_only")
            ):
                incident["_advanced"].update(
                    {key: metadata.get(key) for key in ("source", "read_only")}
                )
                self.event(
                    tx,
                    incident,
                    "telemetry_source_changed",
                    "Current advanced source/read-only state changed",
                    after=incident["_advanced"],
                )
            return public_incident(incident)

        return self.command(incident_id, operation)

    def resume(self, incident_id, actor, role, note):
        def operation(tx, incident):
            self._human(actor, role)
            transition(incident, "PLANNING")
            self.event(
                tx,
                incident,
                "human_resumed",
                note,
                actor=actor,
                role=role,
                after={"status": "PLANNING"},
            )
            return public_incident(incident)

        return self.command(incident_id, operation, actor, role)

    def corrections(self):
        with self.store.transaction() as tx:
            return tx.corrections()

    def correct_attribution(
        self, incident_id, change_id, confirm_abstention, actor, role, note
    ):
        from uuid import uuid4

        def operation(tx, incident):
            self._human(actor, role)
            if incident["status"] not in (
                "PLANNING",
                "AWAITING_APPROVAL",
                "NEEDS_REVIEW",
            ):
                raise IncidentError(
                    "CORRECTION_REFUSED", "Review attribution before executing a plan"
                )
            attribution = incident["_attribution"]
            candidates = attribution["candidates"]
            chosen = next((c for c in candidates if c["change_id"] == change_id), None)
            if confirm_abstention:
                if attribution["status"] != "NEEDS_REVIEW" or change_id is not None:
                    raise IncidentError(
                        "CORRECTION_REFUSED",
                        "Only an existing abstention can be confirmed without a candidate",
                    )
            elif chosen is None:
                raise IncidentError(
                    "NOT_FOUND", "Choose an existing candidate change", 404
                )
            original = candidates[0] if candidates else None
            correction = {
                "kind": "attribution",
                "actor": actor,
                "role": role,
                "note": note,
                "at": self.clock.now(),
                "mechanism": attribution["mechanism"],
                "originally_attributed": attribution["status"] == "ATTRIBUTED",
                "original_correct": bool(
                    chosen and original and original["change_id"] == chosen["change_id"]
                ),
                "confirmed_abstention": confirm_abstention,
                "evidence_valid": bool(attribution["evidence"])
                and all(
                    ref["id"] in tx.evidence_ids(incident_id)
                    for ref in attribution["evidence"]
                ),
            }
            if chosen:
                correction.update(
                    {
                        key: chosen[key]
                        for key in ("object_kind", "object_name", "field")
                    }
                )
                attribution["candidates"] = [chosen] + [
                    c for c in candidates if c["change_id"] != change_id
                ]
            tx.correction(str(uuid4()), correction)
            self.event(
                tx,
                incident,
                "attribution_reviewed",
                note,
                actor=actor,
                role=role,
                after=correction,
            )
            return public_incident(incident)

        return self.command(incident_id, operation, actor, role)

    def edit_action(self, incident_id, action_id, after_values, actor, role, note):
        import math
        from uuid import uuid4

        def operation(tx, incident):
            self._human(actor, role)
            action = self._action(incident, action_id)
            if (
                incident["status"] not in ("PLANNING", "AWAITING_APPROVAL")
                or action["executed"]
                or action["decision"] == "REFUSED"
            ):
                raise IncidentError(
                    "EDIT_REFUSED", "Only an unexecuted pending plan can be edited"
                )
            fields = {c["field"] for c in action["changes"]}
            if not after_values or set(after_values) - fields:
                raise IncidentError(
                    "EDIT_REFUSED",
                    "Edits must retain the evidenced target and existing fields",
                )
            validity = self.policy.verification["mechanisms"].get(
                incident["_attribution"]["mechanism"], {}
            )
            if validity.get("numeric"):
                try:
                    valid = all(
                        math.isfinite(float(v)) and float(v) >= validity["minimum"]
                        for v in after_values.values()
                    )
                except (ValueError, TypeError):
                    valid = False
                if not valid:
                    raise IncidentError(
                        "EDIT_REFUSED", "Edited values violate mechanism validity"
                    )
            before = deepcopy(action["changes"])
            for change in action["changes"]:
                if change["field"] in after_values:
                    change["after"] = str(after_values[change["field"]])
            action.update(approved_by=None, requires_approval=True)
            action.pop("approval", None)
            self._assess(incident, action)
            correction = {
                "kind": "plan",
                "actor": actor,
                "role": role,
                "note": note,
                "at": self.clock.now(),
                "action_id": action_id,
                "before": before,
                "after": deepcopy(action["changes"]),
            }
            tx.correction(str(uuid4()), correction)
            self.event(
                tx,
                incident,
                "plan_edited",
                note,
                before={"changes": before},
                after={"changes": action["changes"]},
                actor=actor,
                role=role,
                record_id=action_id,
            )
            return public_incident(incident)

        return self.command(incident_id, operation, actor, role, action_id)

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
            if (
                incident["status"] not in ("AWAITING_APPROVAL", "PLANNING")
                or action["decision"] != "HELD_FOR_APPROVAL"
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

    def execute(self, incident_id, action_id, key, agent=False):
        from backend.core.commands import RecoveryCommand

        def operation(tx, incident):
            action = self._action(incident, action_id)
            existing = tx.execution(key)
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
            if agent:
                from backend.core.agent import authorize_agent_write

                authorize_agent_write(
                    tx, incident, action, self.policy.agent, self.clock.now(), key
                )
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

    def enqueue(self, incident_id, action_id, key, agent=False, dry_run=False):
        from uuid import uuid4
        from backend.core.commands import RecoveryCommand

        def operation(tx, incident):
            existing = tx.outbox(key)
            if existing:
                if (
                    existing["incident_id"] != incident_id
                    or existing["action_id"] != action_id
                ):
                    raise IncidentError(
                        "IDEMPOTENCY_CONFLICT", "Key belongs to another command"
                    )
                return existing
            action = self._action(incident, action_id)
            if agent:
                from backend.core.agent import authorize_agent_write

                authorize_agent_write(
                    tx, incident, action, self.policy.agent, self.clock.now(), key
                )
            self._assess(incident, action)
            RecoveryCommand(action).precondition()
            if incident["status"] not in ("PLANNING", "AWAITING_APPROVAL", "EXECUTING"):
                raise IncidentError(
                    "INVALID_TRANSITION", "This incident cannot queue an action"
                )
            if dry_run:
                return {
                    "dry_run": True,
                    "action": deepcopy(action),
                    "simulation": "simulated",
                }
            job_id = str(uuid4())
            tx.enqueue(
                job_id, incident_id, action_id, key, {"agent": agent}, self.clock.now()
            )
            self.event(
                tx,
                incident,
                "action_queued",
                "Command stored transactionally for the separate worker.",
                record_id=action_id,
                after={"job_id": job_id, "idempotency_key": key},
            )
            return tx.outbox(key)

        return self.command(incident_id, operation, record_id=action_id)

    def accept_git_sync(
        self, incident_id, action_id, saga_id, changes, proof, approval
    ):
        from backend.core.commands import RecoveryCommand

        key = "git-sync:" + saga_id

        def operation(tx, incident):
            original = self._action(incident, action_id)
            if tx.execution(key):
                return public_incident(incident)
            if (
                not proof.get("synced")
                or not approval
                or incident["_attribution"]["status"] != "ATTRIBUTED"
            ):
                raise IncidentError(
                    "GIT_SYNC_REFUSED",
                    "Confirmed controller sync and human-reviewed attribution/approval are required",
                )
            action = deepcopy(original)
            available = {
                (change["target"], change["field"], change["before"], change["after"])
                for change in action["changes"]
            }
            if not changes or any(
                (change["target"], change["field"], change["before"], change["after"])
                not in available
                for change in changes
            ):
                raise IncidentError(
                    "GIT_SYNC_REFUSED",
                    "The plan changed after Git preparation; review exact fields again",
                )
            action.update(
                changes=changes,
                execution_mode="git",
                approved_by=approval["actor"],
                approval=approval,
            )
            self._assess(incident, action)
            RecoveryCommand(action).precondition()
            if incident["status"] == "ESCALATED":
                transition(incident, "PLANNING")
            if incident["status"] not in ("PLANNING", "AWAITING_APPROVAL", "EXECUTING"):
                raise IncidentError(
                    "INVALID_TRANSITION",
                    "Review current recovery before accepting another sync",
                )
            if incident["status"] != "EXECUTING":
                transition(incident, "EXECUTING")
            self.remediation.seed(tx, incident)
            # This records the configured simulator's observed synced field state.
            # A live GitOps proof never masquerades as a direct Kubernetes write.
            effect = self.remediation.apply(tx, incident, action)
            action.update(executed=True, execution=effect)
            original.update(action)
            incident["_last_action_id"] = action_id
            incident["verification"] = None
            transition(incident, "VERIFYING")
            tx.record_execution(key, incident_id, action_id, effect)
            self.event(
                tx,
                incident,
                "git_sync_observed",
                "Controller sync confirmed; independently verify symptom recovery",
                actor=approval["actor"],
                role=approval["role"],
                record_id=action_id,
                after={
                    "saga_id": saga_id,
                    "proof": proof,
                    "simulation": "simulated cluster projection",
                },
            )
            return public_incident(incident)

        return self.command(incident_id, operation, record_id=action_id)

    def compensate_git_sync(self, incident_id, saga_id, actor, role, note):
        def operation(tx, incident):
            self._human(actor, role)
            existing = tx.execution("git-sync:" + saga_id)
            if not existing:
                return public_incident(incident)
            if tx.setting("git-compensated:" + saga_id):
                return public_incident(incident)
            effect = existing["result"]
            self.remediation.undo(tx, incident, effect)
            tx.set_setting("git-compensated:" + saga_id, True)
            if incident["status"] == "VERIFYING":
                transition(incident, "ESCALATED")
            self.event(
                tx,
                incident,
                "git_sync_compensated",
                note,
                actor=actor,
                role=role,
                after={"saga_id": saga_id, "simulation": "simulated projection undo"},
            )
            return public_incident(incident)

        return self.command(incident_id, operation, actor, role)

    def escalate(self, incident_id, reason):
        def operation(tx, incident):
            if incident["status"] not in ("RESOLVED", "ESCALATED"):
                previous = incident["status"]
                transition(incident, "ESCALATED")
                incident["evidence_bundle"] = self.evidence_bundle(incident)
                self.event(
                    tx,
                    incident,
                    "incident_escalated",
                    reason,
                    before={"status": previous},
                    after={"status": "ESCALATED"},
                )
            return public_incident(incident)

        return self.command(incident_id, operation)

    def verify(self, incident_id, agent=False):
        def operation(tx, incident):
            if agent:
                control = tx.get_agent(incident_id)
                if (
                    tx.setting("kill_switch", False)
                    or not control
                    or control["autonomy"] in ("L0", "L1")
                    or control["status"] in ("STOPPED", "ESCALATED")
                ):
                    raise IncidentError(
                        "AGENT_STOPPED", "Human control prevents agent verification"
                    )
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
