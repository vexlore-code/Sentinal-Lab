"""Durable human-reviewed Git preparation, CI, sync and compensation phases."""

from copy import deepcopy
from uuid import uuid4
from backend.core.lifecycle import IncidentError


class GitSagaService:
    def __init__(self, incidents, adapter):
        self.incidents, self.adapter = incidents, adapter
        self.store, self.clock = incidents.store, incidents.clock

    def get(self, saga_id):
        with self.store.transaction() as tx:
            saga = tx.git_saga(saga_id)
        if saga is None:
            raise IncidentError("NOT_FOUND", "Git recovery saga not found", 404)
        return saga

    def list(self, incident_id):
        with self.store.transaction() as tx:
            self.incidents._get(tx, incident_id)
            return tx.git_sagas(incident_id)

    def save(
        self, saga, actor, role, note, expected_phase=None, expected_operation=None
    ):
        with self.store.transaction() as tx:
            current = tx.git_saga(saga["saga_id"])
            if (expected_phase and current["phase"] != expected_phase) or (
                expected_operation
                and (current.get("operation") or {}).get("id") != expected_operation
            ):
                raise IncidentError(
                    "SAGA_STALE",
                    "Another reviewed operation changed this Saga; stale results were discarded",
                )
            tx.save_git_saga(saga["saga_id"], saga["incident_id"], saga)
            incident = self.incidents._get(tx, saga["incident_id"])
            self.incidents.event(
                tx,
                incident,
                "git_saga_phase",
                note,
                actor=actor,
                role=role,
                after={
                    "saga_id": saga["saga_id"],
                    "phase": saga["phase"],
                    "simulation": saga["simulation"],
                },
            )

    def start(
        self, incident_id, action_id, key, actor, role, note, fields=None, dry_run=False
    ):
        self.incidents._human(actor, role)
        if self.incidents.policy.gitops["mode"] == "disabled":
            raise IncidentError(
                "GITOPS_NOT_CONFIGURED",
                "Configure the GitOps repository and mode; no PR was opened",
                503,
            )
        with self.store.transaction() as tx:
            incident = self.incidents._get(tx, incident_id)
            if incident["_attribution"]["status"] != "ATTRIBUTED":
                raise IncidentError(
                    "GIT_PLAN_REFUSED",
                    "Confirm an evidenced attribution before Git remediation",
                )
            existing = tx.setting("git-request:" + key)
            if existing:
                saga = tx.git_saga(existing)
                if saga["incident_id"] != incident_id or saga["action_id"] != action_id:
                    raise IncidentError(
                        "IDEMPOTENCY_CONFLICT",
                        "Git request key belongs to another action",
                    )
                return saga
            action = self.incidents._action(incident, action_id)
            if action["ladder_level"] != "roll_back" or not action["changes"]:
                raise IncidentError(
                    "GIT_PLAN_REFUSED", "An evidenced rollback is required"
                )
            if (
                action["decision"] == "REFUSED"
                and action["guard"] != "self-heal-ownership"
            ):
                raise IncidentError("GIT_PLAN_REFUSED", action["reason"])
            if incident["status"] in ("RESOLVED", "VERIFYING"):
                raise IncidentError(
                    "GIT_PLAN_REFUSED",
                    "Review the current recovery before proposing another change",
                )
            changes = deepcopy(action["changes"])
            if fields is not None:
                available = {c["field"] for c in changes}
                if not fields or set(fields) - available:
                    raise IncidentError(
                        "GIT_PLAN_REFUSED", "Only evidenced fields may be selected"
                    )
                changes = [c for c in changes if c["field"] in fields]
            if dry_run:
                return {
                    "dry_run": True,
                    "phase": "DRY_RUN",
                    "target": action["target"],
                    "changes": changes,
                    "path": incident["_revision"]["path"],
                    "effects": False,
                }
            saga = {
                "saga_id": str(uuid4()),
                "incident_id": incident_id,
                "action_id": action_id,
                "target": action["target"],
                "changes": changes,
                "path": incident["_revision"]["path"],
                "phase": "PREPARING",
                "simulation": self.incidents.policy.gitops["mode"] == "local",
                "actor": actor,
                "note": note,
                "at": self.clock.now(),
                "prepared": None,
                "proofs": [],
            }
            tx.set_setting("git-request:" + key, saga["saga_id"])
            tx.save_git_saga(saga["saga_id"], incident_id, saga)
        try:
            saga["prepared"] = self.adapter.create(saga)
            saga["phase"] = "PR_PREPARED"
        except Exception as error:
            saga["phase"] = "FAILED"
            saga["error"] = (
                error.code if isinstance(error, IncidentError) else type(error).__name__
            )
        self.save(saga, actor, role, note, expected_phase="PREPARING")
        return saga

    def advance(self, saga_id, stage, actor, role, note):
        self.incidents._human(actor, role)
        with self.store.transaction() as tx:
            saga = tx.git_saga(saga_id)
            if saga is None:
                raise IncidentError("NOT_FOUND", "Git recovery saga not found", 404)
            if saga.get("operation"):
                raise IncidentError(
                    "SAGA_BUSY",
                    "A phase is in progress or its remote outcome needs human reconciliation",
                )
            valid = (
                stage == "approve"
                and saga["phase"] == "PR_PREPARED"
                or stage == "ci"
                and saga["phase"] in ("APPROVED", "CI_PENDING")
                or stage == "sync"
                and saga["phase"] in ("CI_PASSED", "WAITING_FOR_SYNC")
                or stage == "verify"
                and saga["phase"] == "SYNC_CONFIRMED"
                or stage == "compensate"
                and saga["prepared"]
                and saga["phase"] not in ("COMPENSATED", "FAILED")
            )
            if not valid:
                raise IncidentError(
                    "INVALID_TRANSITION", "Git phase preconditions not satisfied"
                )
            saga["operation"] = {
                "stage": stage,
                "at": self.clock.now(),
                "actor": actor,
                "id": str(uuid4()),
            }
            tx.save_git_saga(saga_id, saga["incident_id"], saga)
        reservation = saga["operation"]["id"]
        try:
            return self._advance(saga, stage, actor, role, note)
        except Exception as error:
            if isinstance(error, IncidentError) and error.code == "SAGA_STALE":
                raise
            # Retain reservation: an unacknowledged remote write must not be retried blindly.
            saga.update(
                phase="HUMAN_REVIEW",
                error=(
                    error.code
                    if isinstance(error, IncidentError)
                    else type(error).__name__
                ),
            )
            saga.setdefault(
                "operation",
                {
                    "id": reservation,
                    "stage": stage,
                    "at": self.clock.now(),
                    "actor": actor,
                },
            )
            self.save(
                saga,
                actor,
                role,
                "Phase outcome uncertain; reconcile the remote system before another write",
                expected_operation=reservation,
            )
            return saga

    def _advance(self, saga, stage, actor, role, note):
        reservation = saga["operation"]["id"]
        if stage == "approve" and saga["phase"] == "PR_PREPARED":
            saga.update(
                phase="APPROVED",
                approval={
                    "actor": actor,
                    "role": role,
                    "note": note,
                    "at": self.clock.now(),
                },
            )
        elif stage == "ci" and saga["phase"] in ("APPROVED", "CI_PENDING"):
            proof = self.adapter.ci(saga["prepared"])
            saga["proofs"].append(proof)
            if proof["passed"]:
                saga["phase"] = "CI_PASSED"
            elif proof.get("waiting"):
                saga["phase"] = "CI_PENDING"
            else:
                compensation = self.adapter.compensate(saga["prepared"])
                saga["proofs"].append(compensation)
                saga["phase"] = (
                    "COMPENSATED" if compensation["compensated"] else "HUMAN_REVIEW"
                )
        elif stage == "sync" and saga["phase"] in ("CI_PASSED", "WAITING_FOR_SYNC"):
            with self.store.transaction() as tx:
                incident = self.incidents._get(tx, saga["incident_id"])
                denied = any(
                    window.get("kind") == "deny" and window.get("active_at_end")
                    for window in incident["_context"].get("sync_windows", [])
                )
            if denied:
                saga["proofs"].append(
                    {
                        "synced": False,
                        "source": "sync-window guard",
                        "reason": "Controller deny window is active",
                    }
                )
                saga["phase"] = "WAITING_FOR_SYNC"
                saga.pop("operation", None)
                self.save(saga, actor, role, note, expected_operation=reservation)
                return saga
            proof = self.adapter.sync(saga["prepared"])
            saga["proofs"].append(proof)
            saga["phase"] = "SYNC_CONFIRMED" if proof["synced"] else "WAITING_FOR_SYNC"
            if proof["synced"]:
                self.incidents.accept_git_sync(
                    saga["incident_id"],
                    saga["action_id"],
                    saga["saga_id"],
                    saga["changes"],
                    proof,
                    saga["approval"],
                )
        elif stage == "verify" and saga["phase"] == "SYNC_CONFIRMED":
            incident = self.incidents.verify(saga["incident_id"])
            proof = incident["verification"]
            saga["proofs"].append(
                {"source": "independent recovery verification", **proof}
            )
            saga["phase"] = (
                "RECOVERY_VERIFIED"
                if proof["cause_removed"] and proof["symptom_resolved"]
                else "HELD_LOAD_SHEDDING" if proof["cause_removed"] else "HUMAN_REVIEW"
            )
        elif (
            stage == "compensate"
            and saga["prepared"]
            and saga["phase"] not in ("COMPENSATED", "FAILED")
        ):
            proof = self.adapter.compensate(saga["prepared"])
            saga["proofs"].append(proof)
            if proof["compensated"] and saga["simulation"]:
                self.incidents.compensate_git_sync(
                    saga["incident_id"], saga["saga_id"], actor, role, note
                )
            saga["phase"] = "COMPENSATED" if proof["compensated"] else "HUMAN_REVIEW"
        else:
            raise IncidentError(
                "INVALID_TRANSITION", "Git phase preconditions not satisfied"
            )
        saga.pop("operation", None)
        self.save(saga, actor, role, note, expected_operation=reservation)
        return saga

    def reconcile(self, saga_id, actor, role, note):
        self.incidents._human(actor, role)
        saga = self.get(saga_id)
        previous_phase = saga["phase"]
        stage = (saga.get("operation") or {}).get("stage")
        if saga.get("operation") and not saga.get("error"):
            raise IncidentError(
                "SAGA_BUSY",
                "Wait for the active operation; an unacknowledged write is not retried",
            )
        if saga["phase"] not in ("HUMAN_REVIEW", "FAILED", "PREPARING"):
            raise IncidentError(
                "INVALID_TRANSITION",
                "Only a failed or uncertain phase needs reconciliation",
            )
        if stage == "ci" and saga.get("approval"):
            proof = self.adapter.ci(saga["prepared"])
            saga["proofs"].append(proof)
            saga["phase"] = "CI_PASSED" if proof["passed"] else "CI_PENDING"
        elif stage == "sync" and saga.get("approval"):
            proof = self.adapter.sync(saga["prepared"])
            saga["proofs"].append(proof)
            if proof["synced"]:
                self.incidents.accept_git_sync(
                    saga["incident_id"],
                    saga["action_id"],
                    saga["saga_id"],
                    saga["changes"],
                    proof,
                    saga["approval"],
                )
                saga["phase"] = "SYNC_CONFIRMED"
            else:
                saga["phase"] = "WAITING_FOR_SYNC"
        elif stage == "verify":
            incident = self.incidents.get(saga["incident_id"])
            proof = incident.get("verification")
            saga["phase"] = (
                "RECOVERY_VERIFIED"
                if proof and proof["cause_removed"] and proof["symptom_resolved"]
                else "HELD_LOAD_SHEDDING" if proof else "SYNC_CONFIRMED"
            )
        elif not saga.get("prepared"):
            prepared = self.adapter.inspect(saga)
            if not prepared:
                raise IncidentError(
                    "GIT_RECONCILIATION_REQUIRED",
                    "No complete reviewed artifact found; inspect the remote target before a new request",
                )
            saga.update(prepared=prepared, phase="PR_PREPARED")
        else:
            raise IncidentError(
                "GIT_RECONCILIATION_REQUIRED",
                "Inspect the recorded compensation proof and remote draft before further writes",
            )
        saga.pop("operation", None)
        saga.pop("error", None)
        self.save(saga, actor, role, note, expected_phase=previous_phase)
        return saga
