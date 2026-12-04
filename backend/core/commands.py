"""Recovery Command: explicit precondition, execute and compensating undo."""

from dataclasses import dataclass
from backend.core.lifecycle import IncidentError


@dataclass(frozen=True)
class RecoveryCommand:
    action: dict

    def precondition(self):
        if self.action["decision"] != "ALLOWED":
            raise IncidentError(
                "APPROVAL_REQUIRED"
                if self.action["decision"] == "HELD_FOR_APPROVAL"
                else "ACTION_REFUSED",
                self.action["reason"],
            )
        if self.action["executed"]:
            raise IncidentError(
                "ACTION_ALREADY_EXECUTED",
                "Use the original idempotency key to replay an executed action.",
            )

    def execute(self, remediation, tx, incident):
        self.precondition()
        return remediation.apply(tx, incident, self.action)

    def undo(self, remediation, tx, incident, result):
        if not self.action["reversible"]:
            raise IncidentError(
                "ACTION_IRREVERSIBLE", self.action["reversibility_note"]
            )
        return remediation.undo(tx, incident, result)
