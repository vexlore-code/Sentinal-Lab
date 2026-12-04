"""State Pattern for Section 9 Incident Lifecycle — Invalid transitions impossible by construction."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .models import Incident, IncidentStatus


class LifecycleError(Exception):
    def __init__(self, code: str, message: str, detail: str, http_status: int = 409) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.detail = detail
        self.http_status = http_status


# Strict Section 9 state transition table
ALLOWED_TRANSITIONS: dict[IncidentStatus, set[IncidentStatus]] = {
    IncidentStatus.DETECTED: {
        IncidentStatus.ATTRIBUTING,
        IncidentStatus.NEEDS_REVIEW,
        IncidentStatus.ESCALATED,
    },
    IncidentStatus.ATTRIBUTING: {
        IncidentStatus.ATTRIBUTED,
        IncidentStatus.NEEDS_REVIEW,
        IncidentStatus.ESCALATED,
    },
    IncidentStatus.ATTRIBUTED: {
        IncidentStatus.PLANNING,
        IncidentStatus.NEEDS_REVIEW,
        IncidentStatus.ESCALATED,
    },
    IncidentStatus.NEEDS_REVIEW: {
        IncidentStatus.ATTRIBUTING,
        IncidentStatus.ATTRIBUTED,
        IncidentStatus.PLANNING,
        IncidentStatus.ESCALATED,
    },
    IncidentStatus.PLANNING: {
        IncidentStatus.AWAITING_APPROVAL,
        IncidentStatus.EXECUTING,
        IncidentStatus.ESCALATED,
        IncidentStatus.NEEDS_REVIEW,
    },
    IncidentStatus.AWAITING_APPROVAL: {
        IncidentStatus.EXECUTING,
        IncidentStatus.NEEDS_REVIEW,
        IncidentStatus.ESCALATED,
        IncidentStatus.PLANNING,
    },
    IncidentStatus.EXECUTING: {
        IncidentStatus.VERIFYING,
        IncidentStatus.ESCALATED,
    },
    IncidentStatus.VERIFYING: {
        IncidentStatus.RESOLVED,
        IncidentStatus.PLANNING,
        IncidentStatus.ESCALATED,
    },
    IncidentStatus.ESCALATED: {
        IncidentStatus.PLANNING,
        IncidentStatus.ATTRIBUTING,
        IncidentStatus.NEEDS_REVIEW,
    },
    IncidentStatus.RESOLVED: {
        # Reopening returns to ATTRIBUTING preserving original closure (Section 9)
        IncidentStatus.ATTRIBUTING,
    },
}


@dataclass
class TransitionResult:
    previous_status: IncidentStatus
    new_status: IncidentStatus
    reason: str


class IncidentStateMachine:
    """Enforces Section 9 lifecycle invariants."""

    @staticmethod
    def can_transition(current: IncidentStatus, target: IncidentStatus) -> bool:
        return target in ALLOWED_TRANSITIONS.get(current, set())

    @staticmethod
    def transition(
        incident: Incident,
        target: IncidentStatus,
        reason: str = "",
        has_verified_recovery: bool = False,
        has_closure_record: bool = False,
    ) -> TransitionResult:
        current = incident.status

        # Section 9 & 12: Closure requires verification first
        if target == IncidentStatus.RESOLVED:
            if current != IncidentStatus.VERIFYING:
                raise LifecycleError(
                    code="INVALID_STATE_TRANSITION",
                    message=f"Cannot close incident in status {current.value}.",
                    detail=(
                        f"Current status is {current.value}. An incident can only reach RESOLVED "
                        f"from VERIFYING after a verified recovery is recorded."
                    ),
                    http_status=409,
                )
            if not has_verified_recovery or not (incident.verification and incident.verification.symptom_resolved):
                raise LifecycleError(
                    code="VERIFICATION_REQUIRED",
                    message="Closure refused: no verified recovery is recorded.",
                    detail=(
                        "Record a verified recovery via POST /incidents/{id}/verification showing the "
                        "indicator recovered before closing the incident."
                    ),
                    http_status=409,
                )
            if not has_closure_record:
                raise LifecycleError(
                    code="CLOSURE_RECORD_REQUIRED",
                    message="Closure refused: closure record with recovery and budget consumed is required.",
                    detail="Submit closure details via POST /incidents/{id}/closure.",
                    http_status=409,
                )

        if target not in ALLOWED_TRANSITIONS.get(current, set()):
            allowed = sorted(s.value for s in ALLOWED_TRANSITIONS.get(current, set()))
            raise LifecycleError(
                code="INVALID_STATE_TRANSITION",
                message=f"Transition from {current.value} to {target.value} is not valid.",
                detail=(
                    f"Incident {incident.id} is currently in status {current.value}; "
                    f"allowed next states are: {', '.join(allowed)}. Prior state retained."
                ),
                http_status=409,
            )

        incident.status = target
        return TransitionResult(previous_status=current, new_status=target, reason=reason)
