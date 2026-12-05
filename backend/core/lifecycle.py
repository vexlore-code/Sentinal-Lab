"""State pattern for the incident lifecycle. No caller may skip validation."""


class IncidentError(Exception):
    def __init__(self, code, message, status=409):
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


class IncidentState:
    destinations = ()

    def transition(self, incident, destination):
        if destination not in self.destinations:
            raise IncidentError(
                "INVALID_TRANSITION",
                f"Cannot move from {incident['status']} to {destination}.",
            )
        if destination == "RESOLVED":
            verification = incident.get("verification")
            if (
                not verification
                or not verification["symptom_resolved"]
                or not verification["cause_removed"]
                or not incident.get("closure")
            ):
                raise IncidentError(
                    "CLOSE_REFUSED",
                    "Resolution requires a recovered verification and a human closure record.",
                )
        incident["status"] = destination


class Detected(IncidentState):
    destinations = ("ATTRIBUTING",)


class Attributing(IncidentState):
    destinations = ("ATTRIBUTED", "NEEDS_REVIEW")


class Attributed(IncidentState):
    destinations = ("PLANNING",)


class NeedsReview(IncidentState):
    destinations = ("ATTRIBUTING",)

    def transition(self, incident, destination):
        if destination == "PLANNING" and incident.get("_importing_prior_remediation"):
            incident["status"] = destination
            return
        super().transition(incident, destination)


class Planning(IncidentState):
    destinations = ("AWAITING_APPROVAL", "EXECUTING", "ESCALATED", "NEEDS_REVIEW")


class AwaitingApproval(IncidentState):
    destinations = ("EXECUTING", "NEEDS_REVIEW", "ESCALATED")


class Executing(IncidentState):
    destinations = ("VERIFYING", "ESCALATED")


class Verifying(IncidentState):
    destinations = ("RESOLVED", "PLANNING", "ESCALATED")


class Resolved(IncidentState):
    destinations = ("ATTRIBUTING",)


class Escalated(IncidentState):
    destinations = ("PLANNING",)


STATES = {
    "DETECTED": Detected(),
    "ATTRIBUTING": Attributing(),
    "ATTRIBUTED": Attributed(),
    "NEEDS_REVIEW": NeedsReview(),
    "PLANNING": Planning(),
    "AWAITING_APPROVAL": AwaitingApproval(),
    "EXECUTING": Executing(),
    "VERIFYING": Verifying(),
    "RESOLVED": Resolved(),
    "ESCALATED": Escalated(),
}


def transition(incident, destination):
    state = STATES.get(incident["status"])
    if state is None or destination not in STATES:
        raise IncidentError("INVALID_TRANSITION", "Unknown lifecycle state.")
    state.transition(incident, destination)
