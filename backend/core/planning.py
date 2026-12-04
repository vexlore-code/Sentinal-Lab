"""R4: evidence-derived targets and ordered, classified recovery commands."""

from dataclasses import asdict
import math
import re
from uuid import uuid4
from backend.core.safety import SafetyChain, SafetyContext


def object_target(revision):
    return f"{revision['object_kind']}/{revision['object_name']}"


def plan_recovery(fixture, attribution, impact, policy):
    candidate = attribution.candidates[0] if attribution.candidates else None
    revision = next(
        (
            dict(r)
            for r in fixture.config_revisions
            if candidate and r.get("id") == candidate.change_id
        ),
        None,
    )
    attempt = fixture.context.get("remediation_attempt")
    # Prior remediation is evidence of an attempted fix, never proof of a cause.
    if revision is None and attempt:
        matches = [
            r
            for r in fixture.config_revisions
            if object_target(r) == attempt.get("target")
        ]
        revision = (
            dict(max(matches, key=lambda r: r["committed_at"])) if matches else None
        )
    changes = []
    if revision:
        changes = [
            {
                "target": object_target(r),
                "field": r["field"],
                "before": str(r["current_value"]),
                "after": str(r["previous_value"]),
            }
            for r in fixture.config_revisions
            if r.get("commit_sha") == revision.get("commit_sha")
            and object_target(r) == object_target(revision)
        ]
    pod = impact["named_component"]
    routes = fixture.context.get("active_canary_routes", [])
    canary_route = (
        str(routes[0]["route"])
        if routes and attribution.mechanism == "canary-route"
        else None
    )
    target = canary_route or (
        f"Pod/{pod}" if pod else object_target(revision) if revision else None
    )
    if not target:
        affected = impact["affected"]
        target = f"{affected[0]['service']}{affected[0]['route']}" if affected else None
    scope = "replica" if pod else "route" if canary_route else "object"
    radius = f"one replica: {pod}" if pod else f"one {scope}: {target}"
    validity = policy.verification["mechanisms"].get(attribution.mechanism, {})
    invalid_previous = False
    if validity.get("numeric"):
        for change in changes:
            try:
                invalid_previous |= not math.isfinite(float(change["after"])) or float(
                    change["after"]
                ) < float(validity["minimum"])
            except (TypeError, ValueError):
                invalid_previous = True
    suspicious_history = [revision] if revision else []
    if revision:
        suspicious_history += [
            r
            for r in fixture.config_revisions
            if object_target(r) == object_target(revision)
            and str(r.get("current_value")) == str(revision["previous_value"])
        ]
    suspicious = invalid_previous or any(
        re.search(policy.safety["suspicious_history_pattern"], r.get("message", ""))
        for r in suspicious_history
    )
    if attempt and re.search(
        policy.safety["suspicious_history_pattern"], attempt.get("note", "")
    ):
        suspicious = True
    actions = []
    for rule in policy.ladder:
        level = rule["level"]
        action = {
            "action_id": str(uuid4()),
            "ladder_level": level,
            "ladder_rank": rule["rank"],
            "description": rule["description"],
            "target": target,
            "idempotency_class": rule["idempotency_class"],
            "reversible": bool(rule["reversible"]),
            "reversibility_note": rule["reversibility_note"],
            "blast_radius": radius,
            "blast_radius_detail": {
                "scope": scope,
                "service_count": 1 if target else 0,
                "replicas": 1 if pod else 0,
                "targets": [target] if target else [],
            },
            "modifies_config": bool(rule["modifies_config"]),
            "requires_approval": bool(rule["requires_approval"]),
            "changes": changes if level == "roll_back" else [],
            "suspicious_rollback": suspicious if level == "roll_back" else False,
            "approved_by": None,
            "executed": False,
        }
        if level == "roll_back" and not changes:
            action["unavailable_reason"] = (
                "No evidenced configuration revision is available for rollback."
            )
        if level == "quarantine" and not pod:
            action["unavailable_reason"] = (
                "No individual failing replica has been identified; a broad quarantine is not justified."
            )
        if level == "escalate":
            action["target"] = fixture.scenario
            action["blast_radius"] = (
                "No cluster mutation; hand over the evidence bundle to a human."
            )
            action["blast_radius_detail"] = {
                "scope": "incident",
                "service_count": 0,
                "replicas": 0,
                "targets": [],
            }
        action["recommended"] = bool(
            (level == "roll_back" and changes and not pod)
            or (level == "quarantine" and pod)
        )
        action["cause_note"] = (
            "Will not fix the cause: this action does not restore the evidenced configuration values."
            if changes and level in ("retry_with_backoff", "refresh", "circuit_break", "fall_back")
            else "Directly addresses the named failing replica; recovery must still be verified."
            if action["recommended"] and pod
            else "Restores the evidenced fields; safety guards and approval still apply."
            if action["recommended"] else None
        )
        action.update(
            SafetyChain().assess(
                SafetyContext(
                    action,
                    dict(fixture.context),
                    revision,
                    policy,
                    fixture.context.get("decision_time", fixture.window_end),
                )
            )
        )
        if action["decision"] == "REFUSED":
            action["recommended"] = False
        actions.append(action)
    return {"actions": actions}, revision


def build_incident(fixture, evaluation, attribution, impact, policy):
    plan, revision = plan_recovery(fixture, attribution, impact, policy)
    blocked_owner = any(a["guard"] == "self-heal-ownership" for a in plan["actions"])
    status = (
        "ESCALATED"
        if blocked_owner
        else "NEEDS_REVIEW"
        if attribution.status == "NEEDS_REVIEW"
        else "AWAITING_APPROVAL"
        if any(a["decision"] == "HELD_FOR_APPROVAL" for a in plan["actions"])
        else "PLANNING"
    )
    incident = {
        "incident_id": str(uuid4()),
        "scenario": fixture.scenario,
        "status": status,
        "severity": impact["severity"],
        "plan": plan,
        "verification": None,
        "budget_consumed": None,
        "allowed_actions": [],
        "simulation": "simulated",
        "_context": dict(fixture.context),
        "_revision": revision,
        "_attribution": asdict(attribution),
        "_impact": impact,
        "_indicator": {
            "error_rate": evaluation.sli.error_rate,
            "errors": evaluation.sli.errors,
            "total": evaluation.sli.total,
            "target_error_rate": 1 - evaluation.objective,
        },
        "_budget_fraction": evaluation.budget.consumed_fraction,
        "_verification_attempts": 0,
        "_baseline": policy.verification["stable_baseline_error_rate"],
        "_decision_time": fixture.context.get("decision_time", fixture.window_end),
    }
    return incident


def allowed_actions(incident):
    state, actions = incident["status"], incident["plan"]["actions"]
    allowed = []
    if state in ("AWAITING_APPROVAL", "PLANNING", "EXECUTING"):
        if state != "EXECUTING" and any(
            a["decision"] == "HELD_FOR_APPROVAL" and not a.get("rejected")
            for a in actions
        ):
            allowed += ["approve", "reject"]
        if any(
            a["decision"] == "ALLOWED" and not a["executed"] and not a.get("rejected")
            for a in actions
        ):
            allowed += ["execute"]
    if state == "VERIFYING":
        if incident.get("verification") is None:
            allowed += ["verify"]
        elif (
            incident["verification"]["symptom_resolved"]
            and incident["verification"]["cause_removed"]
        ):
            allowed += ["close"]
    return allowed


def public_incident(incident):
    return {
        **{k: v for k, v in incident.items() if not k.startswith("_")},
        "allowed_actions": allowed_actions(incident),
    }
