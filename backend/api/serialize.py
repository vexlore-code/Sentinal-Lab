"""Response shapes for the HTTP API. Pure mapping, no domain decisions."""

from __future__ import annotations

from typing import Any

from backend.core.attribution import Attribution
from backend.core.config import SLOConfig
from backend.core.models import FixtureScenario
from backend.core.sli import SLOEvaluation


def serialize_scenario(fixture: FixtureScenario) -> dict[str, Any]:
    return {
        "id": fixture.scenario,
        "title": fixture.title,
        "window": {"start": fixture.window_start, "end": fixture.window_end},
        "requests_per_second": fixture.requests_per_second,
    }


def serialize_slo(fixture: FixtureScenario, result: SLOEvaluation) -> dict[str, Any]:
    sli = result.sli
    return {
        "scenario": fixture.scenario,
        "title": fixture.title,
        "window": {"start": fixture.window_start, "end": fixture.window_end},
        "requests_per_second": fixture.requests_per_second,
        "long_window_mode": result.long_window_assumption.split(":")[0],
        "long_window_assumption": result.long_window_assumption,
        "exclusions": [
            {
                "rule": rule_id,
                "removed": sli.excluded_count(rule_id),
                "sli_without_rule": {
                    "errors": impact.errors,
                    "total": impact.total,
                    "error_rate": impact.error_rate,
                },
            }
            for rule_id, impact in sli.without_rule.items()
        ],
        "indicator": {
            "service": sli.service,
            "errors": sli.errors,
            "total": sli.total,
            "error_rate": sli.error_rate,
            "objective": result.objective,
            "allowed_error_rate": 1.0 - result.objective,
            "single_window_burn": result.single_window_burn,
        },
        "budget": {
            "window_days": result.budget.window_days,
            "allowed_failures": result.budget.allowed_failures,
            "observed_failures": result.budget.observed_failures,
            "consumed_fraction": result.budget.consumed_fraction,
            "remaining_fraction": result.budget.remaining_fraction,
            "remaining": result.budget.remaining,
            "detail": result.budget.detail,
        },
        "tiers": [
            {
                "tier": tier.tier,
                "long_window": tier.long_window,
                "short_window": tier.short_window,
                "factor": tier.factor,
                "action": tier.action,
                "long_burn": tier.long_burn,
                "short_burn": tier.short_burn,
                "firing": tier.firing,
                "blocked_by_long_window": tier.blocked_by_long_window,
                "would_page_minutes": tier.would_page_minutes,
                "page_estimate_text": tier.page_estimate_text,
            }
            for tier in result.tiers
        ],
        "canary": _serialize_canary(result.canary),
        "shed": _serialize_shed(result.shed),
    }


def _serialize_canary(canary) -> dict[str, Any] | None:
    if canary is None:
        return None
    return {
        "route": canary.route,
        "version": canary.version,
        "canary_requests": canary.canary_requests,
        "canary_failures": canary.canary_failures,
        "canary_failure_rate": canary.canary_failure_rate,
        "stable_requests": canary.stable_requests,
        "stable_failures": canary.stable_failures,
        "stable_failure_rate": canary.stable_failure_rate,
        "summary": canary.summary,
    }


def _serialize_shed(shed) -> dict[str, Any] | None:
    if shed is None:
        return None
    return {
        "shed_requests": shed.shed_requests,
        "total_requests": shed.total_requests,
        "shed_rate": shed.shed_rate,
        "user_visible_error_rate": shed.user_visible_error_rate,
    }


def _change_source(revision) -> str:
    value = lambda name: revision.get(name, "") if isinstance(revision, dict) else getattr(revision, name, "")
    explicit = str(value("source") or "").lower()
    if explicit:
        return {"feature_flag": "feature-flag", "k8s_audit": "kubernetes-api"}.get(explicit, explicit)
    repo = str(value("repository") or "").lower()
    path = str(value("path") or "").lower()
    if "feature" in repo or "flag" in repo:
        return "feature-flag"
    if "audit" in repo or "kubernetes" in repo:
        return "kubernetes-api"
    if "gitops" in repo or path.endswith(".yaml") or path.endswith(".yml"):
        return "gitops"
    return "git"


def _candidate_view(c) -> dict[str, Any]:
    return {
        "rank": c.rank,
        "object": {"kind": c.object_kind, "name": c.object_name},
        "field": c.field,
        "previous_value": c.previous_value,
        "current_value": c.current_value,
        "commit": c.commit_sha,
        "change_id": c.change_id,
        "author": c.author,
        "time": c.committed_at,
        "merged_at": c.merged_at,
        "synced_at": c.synced_at,
        "is_emergency": c.is_emergency,
        "message": c.message,
        "fields_changed": list(c.fields_changed),
        "mechanism_match": c.mechanism_match,
    }


def serialize_attribution(fixture: FixtureScenario, result: Attribution) -> dict[str, Any]:
    top = result.candidates[0] if result.candidates else None
    cause = None
    if top is not None:
        cause = _candidate_view(top)
    non_config = None
    if result.non_config_object or result.non_config_cause:
        non_config = {
            "object": result.non_config_object,
            "reason": result.non_config_cause,
        }
    revisions = list(fixture.config_revisions)
    change_sources = sorted({_change_source(r) for r in revisions}) if revisions else []
    ranked_candidates = [_candidate_view(c) for c in result.candidates]
    return {
        "scenario": fixture.scenario,
        "status": result.status,
        "failure_mode": result.failure_mode,
        "mechanism": result.mechanism,
        "flag": result.flag,
        "summary": result.summary,
        "cause": cause,
        "non_config_cause": non_config,
        "evidence": [
            {
                "kind": ref.kind,
                "id": ref.id,
                "detail": ref.detail,
                "evidence_quality": "measured" if ref.kind in ("observation", "metric") else "implemented",
            }
            for ref in result.evidence
        ],
        "ruled_out": [
            {"candidate": item.candidate, "reason": item.reason}
            for item in result.ruled_out
        ],
        "missing_evidence": list(result.missing_evidence),
        "change_sources": change_sources,
        "ranked_candidates": ranked_candidates,
    }


def serialize_slo_config(config: SLOConfig) -> dict[str, Any]:
    return {
        "long_window_mode": config.long_window_mode,
        "services": {
            name: {
                "objective": service.objective,
                "window_days": service.window_days,
                "budgeting_method": service.budgeting_method,
                "edge_path": service.edge_path,
                "measured_at": service.measured_at,
                "long_window_mode": service.long_window_mode,
            }
            for name, service in config.services.items()
        },
        "exclusions": [
            {"id": rule.id, "enabled": rule.enabled, "match": dict(rule.match)}
            for rule in config.exclusions
        ],
        "burn_rate_ladder": [
            {
                "tier": tier.tier,
                "long": tier.long_window,
                "short": tier.short_window,
                "factor": tier.factor,
                "action": tier.action,
            }
            for tier in config.ladder
        ],
    }
