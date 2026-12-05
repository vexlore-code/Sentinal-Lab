"""Compose existing R1/R2 adapters for incident commands without duplicating arithmetic."""

from datetime import datetime
from backend.core.attribution import attribute
from backend.core.sli import evaluate_service
from backend.core.impact import assess_impact, edge_services
from backend.core.planning import build_incident
from backend.adapters.telemetry import tracer


def stage(name, function, *args, **kwargs):
    with tracer.start_as_current_span(name):
        return function(*args, **kwargs)


def analyze(fixture, slo_config, attribution_config, recovery_config, corrections=()):
    observed = {row.service for row in fixture.observations}
    service = next(
        (
            s
            for name, s in slo_config.services.items()
            if name in observed and s.edge_path
        ),
        None,
    )
    if service is None:
        raise ValueError("No configured edge service matches the observed requests")
    seconds = (
        datetime.fromisoformat(fixture.window_end)
        - datetime.fromisoformat(fixture.window_start)
    ).total_seconds()
    evaluation = stage(
        "observe.slo",
        evaluate_service,
        service,
        [
            row
            for row in fixture.observations
            if row.service == service.service
            and row.service in edge_services(fixture.context)
        ],
        requests_per_second=fixture.requests_per_second,
        observed_seconds=seconds,
        context=fixture.context,
        config_revisions=fixture.config_revisions,
    )
    from backend.core.learning import apply_corrections

    attribution = apply_corrections(
        stage("attribute.cause", attribute, fixture, attribution_config), corrections
    )
    impact = stage(
        "decide.impact",
        assess_impact,
        fixture,
        evaluation,
        service,
        attribution,
        recovery_config,
    )
    return evaluation, attribution, impact


def propose(fixture, slo_config, attribution_config, recovery_config):
    evaluation, attribution, impact = analyze(
        fixture, slo_config, attribution_config, recovery_config
    )
    return build_incident(fixture, evaluation, attribution, impact, recovery_config)
