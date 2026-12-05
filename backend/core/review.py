"""Build a factual review from a persisted incident and ordered audit events."""


def rules_review(context):
    incident, events = context["incident"], context["history"]
    attribution = context.get("attribution", {})
    indicator = context.get("indicator", {})
    actions = incident.get("plan", {}).get("actions", [])
    completed = [a for a in actions if a.get("executed")]
    timeline = (
        "\n".join(
            f"- {e.get('at', '')}: {e.get('event_type', '')} — {e.get('note', '')}"
            for e in events
        )
        or "- No events recorded."
    )
    verification = incident.get("verification") or {}
    return f"""## Post-Incident Review

### Summary
Incident {incident['incident_id']} / scenario {incident['scenario']} is {incident['status']}.
Recovery effects and post-action observations are simulated.

### Timeline
{timeline}

### Root cause and evidence
Attribution: {attribution.get('status', 'unknown')}.
Mechanism: {attribution.get('mechanism', 'not established')}.
{attribution.get('summary', 'Consult the attribution evidence before claiming a cause.')}

### Impact
User-visible failures: {indicator.get('errors', 'unknown')} / {indicator.get('total', 'unknown')}.
Observed error rate: {indicator.get('error_rate', 'unknown')}.
Consumed budget fraction at closure: {incident.get('budget_consumed')}.

### What went well
- {len(completed)} action(s) executed with persisted keys and audit history.
- Cause removal and symptom recovery are recorded separately.

### What needs review
- Cause removed: {verification.get('cause_removed', 'not verified')}.
- Symptom resolved: {verification.get('symptom_resolved', 'not verified')}.
- This rules-based review does not establish a new cause or production recovery.

### Action items
- [HIGH] On-call engineer: review unresolved evidence and verification findings.
- [MEDIUM] Service owner: document a runbook for the attributed mechanism.
- [LOW] Incident commander: review SLO policy and record follow-up ownership.
"""
