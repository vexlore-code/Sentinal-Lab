"""Offline, evidence-derived explanation. No provider, credentials or network."""

import json
from copy import deepcopy
from backend.core.ports import ReasoningReply


def analysis_output(bundle):
    attr, cause = bundle["attribution"], deepcopy(bundle["expected_cause"])
    emergency = any(r["quoted_data"].get("is_emergency") for r in bundle["config_revisions"])
    intent = "deliberate_mitigation" if emergency else "unclear"
    reason = ("The revision is explicitly marked as an emergency; ask the recorded operator before changing it."
              if emergency else "A numeric diff does not establish human intent; the author must confirm it.")
    if bundle.get("operator_review"):
        intent = bundle["operator_review"]["change_intent"]
        reason = "Operator review recorded: " + bundle["operator_review"]["note"]
    subject = f"{cause['object']['kind']}/{cause['object']['name']} field {cause['field']}" if cause else "no specific configuration change"
    rate = bundle["indicator"]["error_rate"]
    narrative = (f"The supplied observations show {rate:.2%} user-visible errors and the {attr['mechanism']} mechanism. "
                 f"The deterministic evidence assessment supports {subject}. "
                 "Every proposed recovery still requires the existing safety checks and any human approval. "
                 "Intent remains an evidence-based suggestion rather than a calibrated probability.")
    unknowns = list(attr["missing_evidence"])
    if not emergency:
        unknowns.append("The author's intent has not been confirmed by an operator.")
    return {
        "narrative": narrative, "change_intent": intent, "change_intent_reason": reason,
        "log_interpretation": f"Observed flags and supporting records match {attr['failure_mode']}: {attr['summary']}.",
        "owner_assessment": deepcopy(bundle["owner_assessment"]), "unknowns": unknowns,
        "question_for_operator": "Was this configuration change an intentional mitigation that must remain in place?" if not emergency else "Has the emergency owner approved changing this mitigation?",
        "cited_evidence_ids": [r["id"] for r in bundle["evidence"]],
        "attribution_status": attr["status"], "mechanism": attr["mechanism"], "cause": cause,
        "policy_recommendation": "hold_for_review" if emergency or attr["status"] == "NEEDS_REVIEW" else "unchanged",
    }


def review_output(bundle):
    incident, attr = bundle["incident"], bundle["attribution"]
    actions = incident["plan"]["actions"]
    failed = [e for e in bundle["history"] if e.get("event_type") == "transition_refused"
              and (e.get("after") or {}).get("code") == "EXECUTION_FAILED"]
    succeeded = sum(bool(a.get("executed")) for a in actions)
    timeline = "\n".join(f"- [{e.get('at', '')}] {e.get('event_type', '')}: {e.get('note', '')}" for e in bundle["history"])
    cause = bundle["expected_cause"]
    target = f"{cause['object']['kind']}/{cause['object']['name']} {cause['field']}" if cause else "Not established; manual review is required"
    review = f"""## Post-Incident Review (rules-based fallback)

### 1. Summary
Incident {incident['incident_id']} in scenario {incident['scenario']} has status {incident['status']}.
{attr['summary']}

### 2. Timeline
{timeline or '- No events recorded.'}

### 3. Root Cause
{attr['failure_mode']} via {attr['mechanism']}. Evidence-backed target: {target}.

### 4. Impact
Measured user-visible errors: {bundle['indicator']['errors']} / {bundle['indicator']['total']}.
Severity: {bundle['impact']['severity']['level']}. Recorded consumed budget: {incident.get('budget_consumed')}.

### 5. What Went Well
- {succeeded} of {len(actions)} recovery actions completed successfully.
- Current status and audit history remain explicit; recovery is simulated.

### 6. What Went Wrong
- {len(failed)} execution failure(s) recorded in the included timeline.
- Unknowns: {', '.join(attr['missing_evidence']) or 'Human intent and real production recovery are not independently verified.'}

### 7. Action Items
- [HIGH] On-call engineer: review the cited source records and remaining unknowns.
- [MEDIUM] Service owner: confirm change intent and update the runbook.
- [LOW] Platform owner: review alert coverage and the recorded verification result.
"""
    return {"review": review, "cited_evidence_ids": [r["id"] for r in bundle["evidence"]],
            "attribution_status": attr["status"], "mechanism": attr["mechanism"], "cause": cause}


class RulesReasoning:
    async def generate(self, bundle, task):
        output = review_output(bundle) if task == "pir" else analysis_output(bundle)
        return ReasoningReply(json.dumps(output), "deterministic-rules")
