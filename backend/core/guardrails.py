"""Input and output checks outside the model; no infrastructure dependencies."""

import hashlib
import json
import re


class GuardrailRefusal(ValueError):
    def __init__(self, layer, message):
        self.layer = layer
        super().__init__(message)


def injection_findings(records, patterns):
    findings = []
    for record in records:
        text = json.dumps(record, ensure_ascii=False)
        matches = [pattern for pattern in patterns if re.search(pattern, text)]
        if matches:
            findings.append(
                {
                    "layer": "input",
                    "record_id": record.get("id"),
                    "patterns": matches,
                    "decision": "TREATED_AS_DATA",
                    "reason": "Suspected instruction in untrusted evidence; cannot authorize an action.",
                }
            )
    return findings


def validate_proposal(raw, evidence_ids, allowed_tools, autonomy, actions):
    try:
        value = json.loads(raw)
    except (TypeError, ValueError) as error:
        raise GuardrailRefusal("output", "Model output is not valid JSON") from error
    keys = {
        "incident_id",
        "action_id",
        "action",
        "ladder_level",
        "target",
        "field",
        "to_value",
        "evidence",
        "idempotency_key",
        "summary",
        "autonomy_level",
        "note",
    }
    if (
        not isinstance(value, dict)
        or set(value) - keys
        or not isinstance(value.get("action"), str)
    ):
        raise GuardrailRefusal(
            "output", "Proposal does not match the allowed object schema"
        )
    if value["action"] not in allowed_tools:
        raise GuardrailRefusal("tool", "Tool is not allowlisted")
    if value.get("autonomy_level", autonomy) != autonomy:
        raise GuardrailRefusal("policy", "A model cannot change autonomy")
    if any(not isinstance(v, str) for key, v in value.items() if key != "evidence"):
        raise GuardrailRefusal("output", "Proposal scalar fields must be strings")
    evidence = value.get("evidence")
    if not isinstance(evidence, list) or not all(
        isinstance(ref, str) for ref in evidence
    ):
        raise GuardrailRefusal(
            "output", "Evidence must be an array of existing record IDs"
        )
    if set(evidence) - set(evidence_ids):
        raise GuardrailRefusal("output", "Proposal cites evidence that does not exist")
    if value["action"] in ("execute_action", "open_revert_pr", "propose_plan"):
        if not evidence:
            raise GuardrailRefusal(
                "output", "A proposal or write requires stored evidence references"
            )
        action = next(
            (a for a in actions if a["action_id"] == value.get("action_id")), None
        )
        if action is None:
            matches = [
                a
                for a in actions
                if a["target"] == value.get("target")
                and a["ladder_level"] == value.get("ladder_level")
            ]
            action = matches[0] if len(matches) == 1 else None
        if action is None:
            raise GuardrailRefusal(
                "policy", "Proposal must select exactly one existing action"
            )
        if value.get("target", action["target"]) != action["target"]:
            raise GuardrailRefusal(
                "policy", "Proposal target differs from the reviewed action"
            )
        if "field" in value or "to_value" in value:
            if not any(
                c["field"] == value.get("field")
                and c["after"] == str(value.get("to_value"))
                for c in action["changes"]
            ):
                raise GuardrailRefusal("policy", "Model cannot edit action arguments")
        value["action_id"] = action["action_id"]
        value["target"] = action["target"]
    return value


def plan_digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
