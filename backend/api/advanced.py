"""Additive advanced endpoints; baseline A-H contracts remain unchanged."""

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse
from backend.adapters.advanced_fixtures import FixtureTelemetry

router = APIRouter(prefix="/advanced", tags=["Advanced telemetry and SLO"])


def load(request, scenario_id):
    try:
        return request.app.state.advanced.repository.load(scenario_id)
    except KeyError:
        raise HTTPException(
            404,
            {
                "error": "NOT_FOUND",
                "message": "Unknown advanced scenario",
                "detail": scenario_id,
            },
        )


def analysis(request, scenario_id, method=None, end=None):
    try:
        return request.app.state.advanced.evaluate(scenario_id, method, end)
    except KeyError:
        raise HTTPException(
            404,
            {
                "error": "NOT_FOUND",
                "message": "Unknown advanced scenario",
                "detail": scenario_id,
            },
        )
    except ValueError as error:
        raise HTTPException(
            422, {"error": "INVALID_INPUT", "message": str(error), "detail": ""}
        )


@router.get("/scenarios")
def scenarios(request: Request):
    return {"scenarios": request.app.state.advanced.repository.list()}


@router.get("/scenarios/{scenario_id}/analysis")
def scenario_analysis(scenario_id: str, request: Request):
    return analysis(request, scenario_id)


@router.get("/scenarios/{scenario_id}/incident")
def incident(scenario_id: str, request: Request):
    from backend.adapters.advanced_incidents import prepare

    load(request, scenario_id)
    service = request.app.state.incidents
    fixture, evaluation, cause, impact, result = prepare(
        request.app.state.advanced, scenario_id, service.policy, service.corrections()
    )
    record = service.get_or_create(fixture, evaluation, cause, impact)
    policy, _ = request.app.state.advanced.policies()
    route = impact["affected"][0] if impact["affected"] else None
    return service.mark_advanced(
        record["incident_id"],
        {
            "source": result["source"],
            "read_only": result.get("read_only", False),
            "requires_counter_verification": True,
            "metastable": result["verification"]["cause_removed"]
            and not result["verification"]["symptom_resolved"],
            "shedding_target": (
                route["service"] + ":" + route["route"] if route else None
            ),
            "shedding_description": policy["recovery"]["shedding_description"],
        },
    )


@router.get("/scenarios/{scenario_id}/slo")
def slo(
    scenario_id: str,
    request: Request,
    method: str | None = Query(None, pattern="^(occurrences|timeslices)$"),
    end: int | None = Query(None, ge=2),
):
    return analysis(request, scenario_id, method, end)["slo"]


@router.get("/scenarios/{scenario_id}/attribution")
def attribution(scenario_id: str, request: Request):
    return analysis(request, scenario_id)["attribution"]


@router.get("/scenarios/{scenario_id}/metrics")
def metrics(scenario_id: str, request: Request, name: str | None = None):
    return {
        "source": "fixture",
        "series": FixtureTelemetry(load(request, scenario_id)).query_metrics(name),
    }


@router.get("/scenarios/{scenario_id}/logs")
def logs(
    scenario_id: str,
    request: Request,
    service: str | None = None,
    trace_id: str | None = None,
    limit: int = Query(100, ge=1, le=1000),
):
    return {
        "source": "fixture",
        "logs": FixtureTelemetry(load(request, scenario_id)).query_logs(
            service, trace_id, limit
        ),
    }


@router.get("/scenarios/{scenario_id}/traces/{trace_id}")
def trace(scenario_id: str, trace_id: str, request: Request):
    return {
        "source": "fixture",
        "spans": FixtureTelemetry(load(request, scenario_id)).get_trace(trace_id),
    }


@router.get("/scenarios/{scenario_id}/changes")
def changes(scenario_id: str, request: Request):
    return {
        "source": "fixture",
        "changes": FixtureTelemetry(load(request, scenario_id)).list_changes(),
    }


@router.get("/scenarios/{scenario_id}/export")
def export_rules(scenario_id: str, request: Request):
    import json
    import yaml

    data = load(request, scenario_id)
    policy, service = request.app.state.advanced.policies()
    cfg = policy["availability"]
    metric = cfg["metric"]
    scope = f'scenario_id={json.dumps(data["scenario"])}'
    exclusions = ",".join(f'{name}=""' for name in cfg["exclude_dimensions"])
    labels = f'{scope},destination_service={json.dumps(cfg["service"])},reporter={json.dumps(cfg["edge_reporter"])}'
    if exclusions:
        labels += "," + exclusions
    failures = "|".join(cfg["failure_codes"])
    rules = []

    def counts(window):
        edge_good = f'(sum(increase({metric}{{{labels},response_code!~"{failures}"}}[{window}])) or vector(0))'
        bad = f'(sum(increase({metric}{{{labels},response_code=~"{failures}"}}[{window}])) or vector(0))'
        if cfg["include_caller_failures"]:
            reporters = "|".join(cfg["caller_reporters"])
            caller = f'{scope},source_workload={json.dumps(cfg["service"])},reporter=~"{reporters}",response_code=~"{failures}"'
            bad = f"({bad} + (sum(increase({metric}{{{caller}}}[{window}])) or vector(0)))"
        return bad, f"({edge_good} + {bad})"

    def rate(window):
        bad, total = counts(window)
        return f"({bad} / clamp_min({total}, 1e-12)) / {1-service.objective:.12g}"

    for tier in service.ladder:
        _, short_total = counts(tier.short_window)
        _, long_total = counts(tier.long_window)
        rules.append(
            {
                "alert": f"SLOBurnTier{tier.tier}",
                "expr": f"({rate(tier.long_window)} >= {tier.factor}) and ({rate(tier.short_window)} >= {tier.factor}) and ({short_total} >= {policy['low_traffic']['minimum_requests']}) and ({long_total} >= {policy['low_traffic']['minimum_requests']})",
                "labels": {"service": service.service, "severity": tier.action},
                "annotations": {
                    "summary": "Occurrence-based projected logical failures. Prometheus extrapolates gaps; compare evaluator data_quality before acting. Not a timeslice or gap-completeness export."
                },
            }
        )
    rules.append(
        {
            "alert": "SLOTelemetryMissing",
            "expr": f"absent_over_time({metric}{{{labels}}}[{service.ladder[0].short_window}])",
            "labels": {"severity": "warning"},
        }
    )
    return PlainTextResponse(
        yaml.safe_dump({"groups": [{"name": "cha-bagan-slo", "rules": rules}]}),
        media_type="application/yaml",
    )
