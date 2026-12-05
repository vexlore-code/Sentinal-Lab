"""FastAPI composition root and additive R1-R6 incident API.

Routes only orchestrate: they load adapters, call core functions and serialize.
No domain logic lives here. Error bodies follow problem/docs/API.md and
problem/examples/api/error-body.json.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ConfigDict, Field

from backend.adapters.attribution_loader import load_attribution_config
from backend.adapters.config_loader import load_slo_config
from backend.adapters.fixture_loader import FixtureScenarioRepository
from backend.adapters.telemetry import (
    tracer,
    metrics_output,
    ACTION_COUNT,
    REQUEST_COUNT,
    REQUEST_LATENCY,
)
from backend.api.serialize import (
    serialize_attribution,
    serialize_scenario,
    serialize_slo,
    serialize_slo_config,
)
from backend.core.attribution import attribute
from backend.core.sli import evaluate_service
from backend.adapters.recovery_loader import load_recovery_config
from backend.adapters.scenario_analysis import analyze
from backend.core.incidents import IncidentService
from backend.core.lifecycle import IncidentError
from backend.adapters.clock import SystemClock
from backend.adapters.sqlite_store import SQLiteStore
from backend.adapters.simulated_cluster import SimulatedCluster

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURE_DIR = REPO_ROOT / "problem/fixtures/corrected"
CONFIG_PATH = REPO_ROOT / "config/slo.yaml"
ATTRIBUTION_PATH = REPO_ROOT / "config/attribution.yaml"
EVIDENCE_PATH = REPO_ROOT / "config/evidence.yaml"

router = APIRouter()


async def http_exception_handler(_request: Request, exc: HTTPException) -> JSONResponse:
    detail = exc.detail
    if not (isinstance(detail, dict) and "error" in detail):
        detail = {"error": "HTTP_ERROR", "message": str(detail), "detail": ""}
    return JSONResponse(status_code=exc.status_code, content=detail)


def _repo() -> FixtureScenarioRepository:
    return FixtureScenarioRepository(FIXTURE_DIR)


def _scenario_or_404(repo: FixtureScenarioRepository, scenario_id: str):
    sid = scenario_id.upper()
    if sid not in repo.list_scenarios():
        raise HTTPException(
            status_code=404,
            detail={
                "error": "NOT_FOUND",
                "message": f"scenario '{scenario_id}' was not found",
                "detail": f"available scenarios: {', '.join(repo.list_scenarios())}",
            },
        )
    return repo.load(sid)


@router.get("/health")
def health():
    return {"status": "ok"}


@router.get("/metrics")
def prometheus_metrics(request: Request):
    request.app.state.platform.snapshot()
    body, content_type = metrics_output()
    return Response(content=body, media_type=content_type)


@router.get("/evidence/rules")
def evidence_rules():
    """14D: Rules of Evidence — structured labels for all test claims."""
    import yaml as _yaml

    with open(EVIDENCE_PATH) as f:
        return _yaml.safe_load(f)


@router.get("/scenarios")
def scenarios():
    repo = _repo()
    ids = repo.list_scenarios()
    out = []
    for sid in ids:
        fixture = repo.load(sid)
        out.append(serialize_scenario(fixture))
    return {"scenarios": out}


@router.get("/scenarios/{scenario_id}/slo")
def scenario_slo(scenario_id: str):
    repo = _repo()
    fixture = _scenario_or_404(repo, scenario_id)
    config = load_slo_config(CONFIG_PATH)
    observed_services = {row.service for row in fixture.observations}
    service = next(
        s
        for name, s in config.services.items()
        if name in observed_services and s.edge_path
    )
    start = fixture.window_start
    end = fixture.window_end
    observed_seconds = (
        datetime.fromisoformat(end) - datetime.fromisoformat(start)
    ).total_seconds()
    evaluation = evaluate_service(
        service,
        fixture.observations,
        requests_per_second=fixture.requests_per_second,
        observed_seconds=observed_seconds,
        context=fixture.context,
        config_revisions=fixture.config_revisions,
    )
    return serialize_slo(fixture, evaluation)


@router.get("/scenarios/{scenario_id}/attribution")
def scenario_attribution(scenario_id: str, request: Request):
    repo = _repo()
    fixture = _scenario_or_404(repo, scenario_id)
    attribution_config = load_attribution_config(ATTRIBUTION_PATH)
    from backend.core.learning import apply_corrections

    result = apply_corrections(
        attribute(fixture, attribution_config),
        request.app.state.incidents.corrections(),
    )
    return serialize_attribution(fixture, result)


@router.get("/config/slo")
def slo_config():
    return serialize_slo_config(load_slo_config(CONFIG_PATH))


RECOVERY_PATH = REPO_ROOT / "config/agent.yaml"


@router.get("/scenarios/{scenario_id}/impact")
def scenario_impact(scenario_id: str, request: Request):
    fixture = _scenario_or_404(_repo(), scenario_id)
    return analyze(
        fixture,
        load_slo_config(CONFIG_PATH),
        load_attribution_config(ATTRIBUTION_PATH),
        request.app.state.incidents.policy,
        request.app.state.incidents.corrections(),
    )[2]


@router.get("/scenarios/{scenario_id}/incident")
def scenario_incident(scenario_id: str, request: Request):
    fixture = _scenario_or_404(_repo(), scenario_id)
    service = request.app.state.incidents
    evaluation, attribution, impact = analyze(
        fixture,
        load_slo_config(CONFIG_PATH),
        load_attribution_config(ATTRIBUTION_PATH),
        service.policy,
        service.corrections(),
    )
    return service.get_or_create(fixture, evaluation, attribution, impact)


@router.get("/incidents/{incident_id}")
def get_incident(incident_id: str, request: Request):
    return request.app.state.incidents.get(incident_id)


@router.get("/incidents/{incident_id}/history")
@router.get("/history/{incident_id}")
def incident_history(incident_id: str, request: Request):
    return request.app.state.incidents.history(incident_id)


async def incident_error_handler(_request: Request, error: IncidentError):
    body = {
        "error": error.code,
        "message": error.message,
        "detail": "The requested operation was not applied; inspect incident history.",
    }
    if error.code == "CLOSE_REFUSED":
        body["error"] = {"code": error.code, "message": error.message}
    return JSONResponse(status_code=error.status, content=body)


class HumanDecision(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    actor: str = Field(min_length=1, max_length=200, strict=True)
    role: str = Field(min_length=1, max_length=100, strict=True)
    note: str = Field(min_length=1, max_length=4000, strict=True)


class ExecuteRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    idempotency_key: str = Field(min_length=1, max_length=256, strict=True)


@router.post("/incidents/{incident_id}/actions/{action_id}/approve")
def approve_action(
    incident_id: str, action_id: str, body: HumanDecision, request: Request
):
    return request.app.state.incidents.approve(
        incident_id, action_id, body.actor, body.role, body.note
    )


@router.post("/incidents/{incident_id}/actions/{action_id}/reject")
def reject_action(
    incident_id: str, action_id: str, body: HumanDecision, request: Request
):
    return request.app.state.incidents.reject(
        incident_id, action_id, body.actor, body.role, body.note
    )


@router.post("/incidents/{incident_id}/actions/{action_id}/execute")
def execute_action(
    incident_id: str, action_id: str, body: ExecuteRequest, request: Request
):
    result = request.app.state.incidents.execute(
        incident_id, action_id, body.idempotency_key
    )
    ACTION_COUNT.labels(outcome=result["result"]).inc()
    return result


@router.post("/incidents/{incident_id}/verify")
@router.post("/incidents/{incident_id}/verification")
def verify_incident(incident_id: str, request: Request):
    return request.app.state.incidents.verify(incident_id)


@router.post("/incidents/{incident_id}/close")
@router.post("/incidents/{incident_id}/closure")
def close_incident(incident_id: str, body: HumanDecision, request: Request):
    return request.app.state.incidents.close(
        incident_id, body.actor, body.role, body.note
    )


async def validation_error_handler(_request: Request, error: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content={
            "error": "INVALID_INPUT",
            "message": "Request validation failed.",
            "detail": "; ".join(
                f"{'.'.join(str(p) for p in item['loc'])}: {item['msg']}"
                for item in error.errors()
            ),
        },
    )


@router.post("/incidents/{incident_id}/post-incident-review")
async def post_incident_review(incident_id: str, request: Request):
    from starlette.concurrency import run_in_threadpool

    context = request.app.state.incidents.review_context(incident_id)
    with tracer.start_as_current_span("learn.post_incident_review"):
        result = await run_in_threadpool(
            request.app.state.reasoning.complete, "review", context
        )
    rules = result["model"] == "rules"
    return {
        "incident_id": incident_id,
        "post_incident_review": result["text"],
        "generated_by": "rules-based-fallback" if rules else result["model"],
        "degraded": rules or result.get("degraded", False),
        "degraded_reason": result.get(
            "degraded_reason",
            "Deterministic rules adapter configured" if rules else None,
        ),
        "tokens_used": result["tokens_used"],
        "duration_ms": result.get("duration_ms", 0),
    }


@router.get("/platform/status")
def platform_status(request: Request):
    import os

    return {
        **request.app.state.platform.snapshot(),
        "api_key_configured": bool(os.environ.get("ANTHROPIC_API_KEY")),
        "ai_mode": type(request.app.state.reasoning).__name__,
    }


@router.get("/gitops/changes")
def gitops_changes(limit: int = 20):
    """GitOps integration: config/ git history as desired-state change events."""
    from backend.adapters.gitops_adapter import config_change_events

    return {"changes": config_change_events(limit=limit)}


@router.post("/demo/reset")
def reset_demo(request: Request):
    repo = _repo()
    service = request.app.state.incidents
    slo_policy, attribution_policy = (
        load_slo_config(CONFIG_PATH),
        load_attribution_config(ATTRIBUTION_PATH),
    )
    analyses = []
    for sid in repo.list_scenarios():
        fixture = repo.load(sid)
        evaluation, attribution, impact = analyze(
            fixture, slo_policy, attribution_policy, service.policy
        )
        analyses.append((fixture, evaluation, attribution, impact))
    return service.reset(analyses)


def create_app(
    database_path=None,
    clock=None,
    recovery_path=None,
    reasoning=None,
    advanced_path=None,
):
    import time as _time
    import os

    recovery_path = (
        recovery_path or os.environ.get("SENTINAL_RECOVERY_CONFIG") or RECOVERY_PATH
    )
    advanced_path = advanced_path or os.environ.get("SENTINAL_ADVANCED_CONFIG")
    if advanced_path:
        advanced_path = Path(advanced_path)

    policy = load_recovery_config(recovery_path or RECOVERY_PATH)
    path = database_path or policy.storage["sqlite_path"]
    if not Path(path).is_absolute():
        path = REPO_ROOT / path
    application = FastAPI(title="CHA-BAGAN OPS AI", version="0.2.0")
    application.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.middleware("http")
    async def _telemetry_middleware(request: Request, call_next):
        path_str = request.url.path
        method = request.method
        from opentelemetry.propagate import extract

        with tracer.start_as_current_span(
            f"{method} {path_str}", context=extract(request.headers)
        ) as span:
            span.set_attribute("http.method", method)
            span.set_attribute("http.url", str(request.url))
            t0 = _time.perf_counter()
            status = "500"
            try:
                response = await call_next(request)
                status = str(response.status_code)
                return response
            finally:
                duration = _time.perf_counter() - t0
                route = request.scope.get("route")
                label = getattr(route, "path", "unmatched")
                span.set_attribute("http.status_code", int(status))
                span.set_attribute("http.route", label)
                REQUEST_COUNT.labels(method=method, path=label, status=status).inc()
                REQUEST_LATENCY.labels(method=method, path=label).observe(duration)
                request.app.state.platform.record(int(status), duration)

    application.add_exception_handler(HTTPException, http_exception_handler)
    application.add_exception_handler(IncidentError, incident_error_handler)
    application.add_exception_handler(RequestValidationError, validation_error_handler)
    application.state.incidents = IncidentService(
        SQLiteStore(path),
        policy,
        clock or SystemClock(),
        SimulatedCluster(),
    )
    from backend.adapters.observed_incidents import ObservedIncidentCommands

    application.state.incidents = ObservedIncidentCommands(application.state.incidents)
    from backend.adapters.platform_status import PlatformStatus
    import yaml

    settings = yaml.safe_load(Path(recovery_path or RECOVERY_PATH).read_text())
    application.state.platform = PlatformStatus(
        application.state.incidents, REPO_ROOT, settings["self_observability"]
    )
    from backend.adapters.reasoning import build_reasoning

    application.state.reasoning = reasoning or build_reasoning(
        policy.reasoning, REPO_ROOT
    )
    from backend.core.agent import AgentService
    from backend.adapters.agent_tools import FixtureAgentTools
    from backend.api.agents import router as agents_router

    application.state.agent = AgentService(
        application.state.incidents,
        application.state.reasoning,
        FixtureAgentTools(_repo(), policy.agent["max_tool_records"]),
    )
    application.include_router(agents_router)
    from backend.core.git_saga import GitSagaService
    from backend.adapters.git_remediation import GitPullRequestAdapter
    from backend.api.gitops import router as gitops_router

    from backend.adapters.observed_incidents import ObservedGitSaga

    application.state.git_sagas = ObservedGitSaga(
        GitSagaService(
            application.state.incidents, GitPullRequestAdapter(policy.gitops, REPO_ROOT)
        )
    )
    application.include_router(gitops_router)
    from backend.adapters.advanced_analysis import AdvancedAnalysis
    from backend.api.advanced import router as advanced_router

    application.state.advanced = AdvancedAnalysis(
        REPO_ROOT, advanced_path, application.state.incidents.store
    )
    application.state.agent.tools = FixtureAgentTools(
        _repo(),
        policy.agent["max_tool_records"],
        application.state.advanced,
        policy.agent["max_tool_points"],
    )
    from backend.adapters.advanced_incidents import ObservationAwareRemediation

    application.state.incidents.remediation = ObservationAwareRemediation(
        application.state.incidents.remediation, application.state.advanced
    )
    application.include_router(advanced_router)
    from backend.api.telemetry import router as telemetry_router

    application.include_router(telemetry_router)
    application.include_router(router)
    return application


app = create_app()
