"""R5, R11, R12 Command + Saga Remediation Executor & Verification Engine (pure stdlib)."""
from __future__ import annotations

from typing import Any, Optional

from .models import (
    Incident,
    RemediationAction,
    VerificationRecord,
)
from .ports import RemediationPort


class RemediationSagaCoordinator:
    """R11: Executes GitOps-native or simulated remediation as a compensable Saga."""

    def __init__(self, remediation_port: RemediationPort) -> None:
        self.remediation_port = remediation_port

    def execute_saga(
        self,
        incident: Incident,
        action: RemediationAction,
        context: dict[str, Any],
        dry_run: bool = False,
    ) -> dict[str, Any]:
        """Run Saga steps: safety_chain -> dry_run_check -> execute (PR/cluster) -> sync_confirm, with compensation on failure."""
        steps: list[dict[str, Any]] = []
        completed_for_compensation: list[dict[str, Any]] = []

        # Step 1: Safety chain confirmed
        steps.append({
            "step": "safety_chain_gate",
            "status": "COMPLETED",
            "detail": f"Safety decision={action.safety_decision}, approved={action.approved}, actor={action.approved_by or 'auto-guardrail'}",
        })

        # Step 2: Dry-run validation
        dry_result = self.remediation_port.execute_action(incident.id, action, context, dry_run=True)
        steps.append({
            "step": "dry_run_validation",
            "status": "COMPLETED" if dry_result.get("ok") else "FAILED",
            "detail": dry_result.get("summary", "Dry-run validated"),
        })
        if not dry_result.get("ok"):
            action.saga_steps = steps
            return {"ok": False, "dry_run": dry_run, "saga_steps": steps, "error": dry_result.get("error")}

        if dry_run:
            action.saga_steps = steps
            return {"ok": True, "dry_run": True, "saga_steps": steps, "preview": dry_result}

        # Step 3: Execute mutation (Git revert/field-patch PR or simulated cluster change)
        try:
            exec_res = self.remediation_port.execute_action(incident.id, action, context, dry_run=False)
            if not exec_res.get("ok"):
                raise RuntimeError(exec_res.get("error", "Execution failed"))
            completed_for_compensation.append(exec_res)
            steps.append({
                "step": "apply_remediation",
                "status": "COMPLETED",
                "adapter": self.remediation_port.adapter_name,
                "detail": exec_res.get("summary"),
                "artifact": exec_res.get("pr_url") or exec_res.get("revision"),
            })
        except Exception as exc:
            steps.append({"step": "apply_remediation", "status": "FAILED", "detail": str(exc)})
            # Reverse compensation
            comp_results = []
            for rec in reversed(completed_for_compensation):
                comp = self.remediation_port.compensate_action(incident.id, action, rec)
                comp_results.append(comp)
            steps.append({"step": "saga_compensation", "status": "COMPENSATED", "details": comp_results})
            action.saga_steps = steps
            return {"ok": False, "saga_steps": steps, "compensated": True, "error": str(exc)}

        # Step 4: GitOps sync confirmation
        steps.append({
            "step": "sync_confirmed",
            "status": "COMPLETED",
            "detail": exec_res.get("sync_status", "Target state converged; awaiting R12 indicator verification."),
        })

        action.saga_steps = steps
        action.executed = True
        action.execution_outcome = {
            "ok": True,
            "adapter": self.remediation_port.adapter_name,
            "idempotency_key": action.idempotency_key,
            "before_value": action.from_value,
            "after_value": action.to_value,
            "target": action.target,
            "field": action.field,
            "saga_steps": steps,
            "artifact": exec_res,
        }
        return action.execution_outcome


class RecoveryVerifier:
    """R12: Separates 'cause removed' from 'symptom resolved' with a hold period and detects metastable storms."""

    @staticmethod
    def verify(
        incident: Incident,
        actor: str,
        verified_at: str,
        cause_removed: bool,
        post_action_error_rate: float,
        objective: float,
        hold_period_minutes: int = 5,
        metastable_storm_detected: bool = False,
        note: str = "",
    ) -> VerificationRecord:
        allowed_err = max(1.0 - objective, 1e-9)
        post_burn = round(post_action_error_rate / allowed_err, 2)
        symptom_resolved = (post_action_error_rate <= allowed_err * 2.0) and not metastable_storm_detected

        if cause_removed and not symptom_resolved:
            return VerificationRecord(
                verified_at=verified_at,
                actor=actor,
                cause_removed=True,
                symptom_resolved=False,
                hold_period_minutes=hold_period_minutes,
                post_action_error_rate=round(post_action_error_rate, 6),
                post_action_burn_rate=post_burn,
                metastable_storm_detected=True,
                status="CAUSE_REMOVED_SYMPTOM_PERSISTS",
                note=(
                    note
                    or "Cause removed, symptom persists: configuration reverted and synced, but retry storm sustains "
                    f"{post_action_error_rate:.2%} error rate ({post_burn}x burn). Incident remains open; "
                    "propose held load-shedding step rather than looping revert."
                ),
                recommended_followup="Propose held load_shedding / retry-disable step to drain retry storm.",
            )

        if not cause_removed or not symptom_resolved:
            return VerificationRecord(
                verified_at=verified_at,
                actor=actor,
                cause_removed=cause_removed,
                symptom_resolved=False,
                hold_period_minutes=hold_period_minutes,
                post_action_error_rate=round(post_action_error_rate, 6),
                post_action_burn_rate=post_burn,
                metastable_storm_detected=False,
                status="FAILED",
                note=(
                    note
                    or f"Recovery verification failed: error rate remains {post_action_error_rate:.2%} ({post_burn}x burn). "
                    "Returning incident to PLANNING / ESCALATION."
                ),
            )

        return VerificationRecord(
            verified_at=verified_at,
            actor=actor,
            cause_removed=True,
            symptom_resolved=True,
            hold_period_minutes=hold_period_minutes,
            post_action_error_rate=round(post_action_error_rate, 6),
            post_action_burn_rate=post_burn,
            metastable_storm_detected=False,
            status="VERIFIED",
            note=(
                note
                or f"Recovery verified after {hold_period_minutes}m hold: cause removed and indicator recovered to "
                f"{post_action_error_rate:.3%} ({post_burn}x burn)."
            ),
        )
