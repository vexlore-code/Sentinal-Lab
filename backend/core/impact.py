"""R3: scope measured edge journeys, separate retries and determine severity."""

from collections import defaultdict
from backend.core.exclusions import split_excluded


def edge_services(context):
    def flatten(values):
        for item in values:
            if isinstance(item, (list, tuple)):
                yield from flatten(item)
            elif isinstance(item, str):
                yield item

    return set(flatten(context.get("edge_path", [])))


def assess_impact(fixture, evaluation, service, attribution, policy):
    path = edge_services(fixture.context)
    raw = [row for row in fixture.observations if row.service in path]
    kept, _ = split_excluded(raw, service.exclusions)
    groups = defaultdict(list)
    for row in kept:
        groups[(row.service, row.route)].append(row)
    affected = [
        {
            "service": name,
            "route": route,
            "user_visible_requests": len(rows),
            "user_visible_error_rate": sum(row.is_error for row in rows) / len(rows),
        }
        for (name, route), rows in sorted(groups.items())
        if any(row.is_error for row in rows)
    ]
    failures = sum(row.is_error for row in raw)
    internal = failures / len(raw) if raw else 0.0
    counters = {
        name: sum(
            m.value
            for m in fixture.metrics
            if m.name == metric
            and m.labels.get("workload", service.service) == service.service
        )
        for name, metric in [
            ("upstream_rq_total", policy.impact["retry_total_metric"]),
            ("upstream_rq_retry", policy.impact["retry_metric"]),
        ]
    }
    amplification = None
    if (
        counters["upstream_rq_retry"] > 0
        and counters["upstream_rq_total"] > counters["upstream_rq_retry"]
    ):
        total, retry = counters["upstream_rq_total"], counters["upstream_rq_retry"]
        amplification = {
            "failed_attempt_rate": failures / total,
            "attempts_per_failed_request": failures / evaluation.sli.errors
            if evaluation.sli.errors
            else None,
            "load_amplification": total / (total - retry),
            "counters": counters,
        }
    tier = next(
        t for t in service.ladder if t.tier == policy.impact["page_threshold_tier"]
    )
    burn = evaluation.single_window_burn
    named = (
        attribution.non_config_object if attribution.mechanism == "pod-crash" else None
    )
    if attribution.mechanism in policy.impact["subset_mechanisms"]:
        level, reason = (
            "SEV-2",
            f"Degradation is confined to {named or attribution.non_config_object or 'the attributed subset'}.",
        )
    elif burn >= tier.factor and evaluation.sli.errors:
        level, reason = (
            "SEV-1",
            f"User-visible burn {burn:g}x crosses the configured page threshold {tier.factor:g}x.",
        )
    elif evaluation.sli.errors:
        level, reason = (
            "SEV-2",
            "Measured degradation is below the configured paging burn threshold.",
        )
    else:
        level, reason = (
            "SEV-3",
            "No measured user-visible failures in the configured edge path.",
        )
    return {
        "affected": affected,
        "internal_error_rate": internal,
        "user_visible_error_rate": evaluation.sli.error_rate,
        "amplification": amplification,
        "severity": {
            "level": level,
            "reason": reason,
            "burn_rate": burn,
            "page_threshold": tier.factor,
        },
        "named_component": named,
    }
