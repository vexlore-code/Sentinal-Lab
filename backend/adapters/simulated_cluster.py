"""R5/R6 simulated cluster. Its independent field store shares the audit transaction.

This is not a live Kubernetes/mesh adapter. Post-action observations are computed
from this store and configured mechanism validity, never from a successful HTTP call.
"""

import math
from backend.core.lifecycle import IncidentError


class SimulatedCluster:
    def seed(self, tx, incident):
        for action in incident["plan"]["actions"]:
            for change in action["changes"]:
                if (
                    tx.cluster_value(
                        incident["incident_id"], change["target"], change["field"]
                    )
                    is None
                ):
                    tx.set_cluster_value(
                        incident["incident_id"],
                        change["target"],
                        change["field"],
                        change["before"],
                    )

    def apply(self, tx, incident, action):
        changes = action["changes"]
        if action["ladder_level"] == "roll_back":
            for change in changes:
                actual = tx.cluster_value(
                    incident["incident_id"], change["target"], change["field"]
                )
                if actual != change["before"]:
                    raise IncidentError(
                        "TARGET_CHANGED",
                        f"{change['target']} {change['field']} changed since the proposal; refusing to overwrite it.",
                    )
        else:
            marker = (
                "quarantined"
                if action["ladder_level"] == "quarantine"
                else f"command:{action['ladder_level']}"
            )
            actual = tx.cluster_value(incident["incident_id"], action["target"], marker)
            changes = [
                {
                    "target": action["target"],
                    "field": marker,
                    "before": actual,
                    "after": True,
                }
            ]
        for change in changes:
            tx.set_cluster_value(
                incident["incident_id"],
                change["target"],
                change["field"],
                change["after"],
                mutate=True,
            )
        return {
            "simulation": "simulated",
            "action_id": action["action_id"],
            "changes": changes,
        }

    def undo(self, tx, incident, result):
        for change in reversed(result["changes"]):
            actual = tx.cluster_value(
                incident["incident_id"], change["target"], change["field"]
            )
            if actual != change["after"]:
                raise IncidentError(
                    "COMPENSATION_CONFLICT",
                    "A newer value prevents automatic compensation.",
                )
            tx.set_cluster_value(
                incident["incident_id"],
                change["target"],
                change["field"],
                change["before"],
                mutate=True,
            )
        return {"simulation": "simulated", "compensated": True}

    def observe(self, tx, incident, policy):
        action = next(
            (
                a
                for a in incident["plan"]["actions"]
                if a["action_id"] == incident["_last_action_id"]
            ),
            None,
        ) or incident.get("_prior_action")
        if not action:
            raise IncidentError(
                "VERIFICATION_REFUSED", "The completed command could not be found."
            )
        mechanism = incident["_attribution"]["mechanism"]
        validity = policy.verification["mechanisms"].get(mechanism)
        cause_removed = False
        if action["ladder_level"] == "roll_back" and action["changes"] and validity:
            valid = []
            for change in action["changes"]:
                value = tx.cluster_value(
                    incident["incident_id"], change["target"], change["field"]
                )
                matches = value == change["after"]
                if validity.get("numeric"):
                    try:
                        matches = (
                            matches
                            and math.isfinite(float(value))
                            and float(value) >= float(validity["minimum"])
                        )
                    except (ValueError, TypeError):
                        matches = False
                else:
                    matches = matches and value not in (None, "")
                valid.append(matches)
            cause_removed = all(valid) and not action.get("suspicious_rollback")
        elif (
            action["ladder_level"] == "quarantine"
            and incident["_impact"]["named_component"]
        ):
            cause_removed = (
                tx.cluster_value(
                    incident["incident_id"], action["target"], "quarantined"
                )
                is True
            )
        observed = (
            incident["_baseline"]
            if cause_removed
            else incident["_indicator"]["error_rate"]
        )
        target = incident["_indicator"]["target_error_rate"]
        symptom_resolved = observed is not None and observed <= target
        note = (
            "Simulated cluster: the attributed mechanism was removed and the indicator meets its target."
            if cause_removed and symptom_resolved
            else (
                "Simulated cluster: the cause was removed but the configured stable baseline still exceeds the SLO target."
                if cause_removed
                else "Simulated cluster: the applied action did not restore a valid value for the attributed mechanism; symptoms remain measured independently."
            )
        )
        if action.get("imported") and not cause_removed:
            note = f"Prior simulated rollback restored {action['changes'][0]['after']!r}; the previous revision is not a valid recovery. {incident['prior_remediation'].get('note', '')}"
        return {
            "cause_removed": cause_removed,
            "symptom_resolved": symptom_resolved,
            "observed_error_rate": observed,
            "target_error_rate": target,
            "note": note,
            "simulation": "simulated",
        }
