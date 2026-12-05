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
from dotenv import load_dotenv

from backend.adapters.attribution_loader import load_attribution_config, stored_attribution
from backend.adapters.config_loader import load_slo_config
from backend.adapters.fixture_loader import FixtureScenarioRepository
from backend.adapters.telemetry import (
    tracer,
    metrics_output,
    INCIDENT_COUNT,
    ACTION_COUNT,
    BURN_RATE,
    BUDGET_REMAINING,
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
if (REPO_ROOT / ".env").is_file():
    load_dotenv(REPO_ROOT / ".env", override=False)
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
    import yaml
    from backend.adapters.demo_scenarios import DemoFixtureRepository
    config = yaml.safe_load((REPO_ROOT / "config/agent.yaml").read_text())
    return DemoFixtureRepository(FIXTURE_DIR, REPO_ROOT, config.get("demo", {}))


def _scenario_or_404(repo: FixtureScenarioRepository, scenario_id: str):
    sid = scenario_id.upper()
    if sid not in repo.list_scenarios(include_extensions=True):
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
def prometheus_metrics():
    body, content_type = metrics_output()
    return Response(content=body, media_type=content_type)


@router.get("/evidence/rules")
def evidence_rules():
    """14D: Rules of Evidence — structured labels for all test claims."""
    import yaml as _yaml
    with open(EVIDENCE_PATH) as f:
        return _yaml.safe_load(f)


@router.get("/scenarios")
def scenarios(include_extensions: bool = False):
    repo = _repo()
    ids = repo.list_scenarios(include_extensions=include_extensions)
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
    result = attribute(fixture, attribution_config)
    with request.app.state.incidents.store.transaction() as tx:
        saved = tx.find_scenario(fixture.scenario)
        if saved and saved.get("_operator_attribution"):
            result = stored_attribution(saved["_attribution"])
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
    return request.app.state.incidents.execute(
        incident_id, action_id, body.idempotency_key
    )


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
    state = request.app.state
    incident = state.incidents.get(incident_id)
    fixture = state.fixture_repository.load(incident["scenario"])
    result = await state.reasoning.run(fixture, incident_id, task="pir")
    return {
        "incident_id": incident_id,
        "post_incident_review": result["output"]["review"],
        "generated_by": result["model"] if result["status"] == "ai" else "rules-based-fallback",
        "degraded": result["status"] != "ai",
        "degraded_reason": (
            None if result["status"] == "ai"
            else result["validation"]["reason"] or "Rules adapter selected."
        ),
        "tokens_used": result["tokens_used"],
        "analysis": result,
    }


@router.get("/platform/status")
def platform_status(request: Request):
    """14B: Live observability — platform's own metrics."""
    import sqlite3 as _sqlite3
    import os as _os
    from pathlib import Path as _Path

    service = request.app.state.incidents
    store = service.store

    # Read all incidents and actions directly from SQLite for aggregate metrics
    conn = _sqlite3.connect(store.path, timeout=10)
    conn.row_factory = _sqlite3.Row
    try:
        incidents_rows = conn.execute("SELECT data FROM incidents").fetchall()
        actions_rows = conn.execute("SELECT data FROM actions").fetchall()
        executions_count = conn.execute("SELECT COUNT(*) FROM executions").fetchone()[0]
        history_count = conn.execute("SELECT COUNT(*) FROM history").fetchone()[0]
    finally:
        conn.close()

    import json as _json

    incidents = [_json.loads(r["data"]) for r in incidents_rows]
    actions = [_json.loads(r["data"]) for r in actions_rows]

    # Incident status counts
    status_counts: dict = {}
    for inc in incidents:
        s = inc.get("status", "UNKNOWN")
        status_counts[s] = status_counts.get(s, 0) + 1

    # Action outcome counts
    action_success = sum(1 for a in actions if a.get("executed"))
    action_failed = sum(1 for a in actions if a.get("status") == "FAILED")
    action_pending = sum(
        1 for a in actions
        if not a.get("executed") and a.get("decision") in ("ALLOWED", "HELD_FOR_APPROVAL")
    )

    total_incidents = len(incidents)
    closed = status_counts.get("RESOLVED", 0)
    open_count = total_incidents - closed

    # Burn rate summary across all scenarios (best-effort: read from last SLO evaluation)
    slo_config = load_slo_config(CONFIG_PATH)
    repo = _repo()
    burn_summaries = []
    for sid in repo.list_scenarios():
        try:
            fixture = repo.load(sid)
            from backend.core.sli import evaluate_service
            from datetime import datetime as _dt

            observed_services = {row.service for row in fixture.observations}
            svc = next(
                (s for name, s in slo_config.services.items() if name in observed_services and s.edge_path),
                None,
            )
            if svc is None:
                continue
            start, end = fixture.window_start, fixture.window_end
            obs_seconds = (_dt.fromisoformat(end) - _dt.fromisoformat(start)).total_seconds()
            ev = evaluate_service(
                svc,
                fixture.observations,
                requests_per_second=fixture.requests_per_second,
                observed_seconds=obs_seconds,
                context=fixture.context,
                config_revisions=fixture.config_revisions,
            )
            top_tier = next((t for t in ev.tiers if t.firing), None)
            burn_summaries.append(
                {
                    "scenario": sid,
                    "burn_rate": round(ev.single_window_burn, 4),
                    "budget_remaining_fraction": round(ev.budget.remaining_fraction, 4),
                    "budget_remaining": ev.budget.remaining,
                    "alert_tier": top_tier.tier if top_tier else None,
                    "alert_action": top_tier.action if top_tier else None,
                }
            )
        except Exception:
            pass

    # 14B alert definitions (3 required)
    alerts = [
        {
            "name": "BudgetExhausted",
            "condition": "budget_remaining_fraction <= 0.0",
            "severity": "critical",
            "description": "Error budget fully consumed — SLO breached.",
        },
        {
            "name": "FastBurn",
            "condition": "burn_rate >= 14.4",
            "severity": "page",
            "description": "Fast-burn tier firing: consuming 1-hour budget in 5 minutes.",
        },
        {
            "name": "SlowBurn",
            "condition": "burn_rate >= 1.0",
            "severity": "ticket",
            "description": "Slow-burn tier firing: budget draining faster than replenishment.",
        },
    ]

    api_key_configured = bool(_os.environ.get("ANTHROPIC_API_KEY"))

    # Export live values to Prometheus gauges/counters
    for status, count in status_counts.items():
        INCIDENT_COUNT.labels(status=status).set(count)
    for outcome_key, outcome_label in (
        ("succeeded", "succeeded"),
        ("failed", "failed"),
        ("pending", "pending"),
    ):
        ACTION_COUNT.labels(outcome=outcome_label).inc(0)  # counters are cumulative; set via gauge alternative
    for summary in burn_summaries:
        BURN_RATE.labels(scenario=summary["scenario"]).set(summary["burn_rate"])
        BUDGET_REMAINING.labels(scenario=summary["scenario"]).set(
            summary["budget_remaining_fraction"]
        )

    return {
        "platform": "cha-bagan-ops-ai",
        "api_key_configured": api_key_configured,
        "ai_mode": "live" if api_key_configured else "degraded-rules-fallback",
        "incidents": {
            "total": total_incidents,
            "open": open_count,
            "closed": closed,
            "by_status": status_counts,
        },
        "actions": {
            "total": len(actions),
            "succeeded": action_success,
            "failed": action_failed,
            "pending": action_pending,
        },
        "audit": {
            "history_events": history_count,
            "idempotent_executions": executions_count,
        },
        "slo_burn_rates": burn_summaries,
        "alert_definitions": alerts,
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
    for sid in repo.list_scenarios(include_extensions=True):
        fixture = repo.load(sid)
        evaluation, attribution, impact = analyze(
            fixture, slo_policy, attribution_policy, service.policy
        )
        analyses.append((fixture, evaluation, attribution, impact))
    result = service.reset(analyses)
    base_ids = set(repo.list_scenarios())
    pairs = list(zip(result["scenarios"], result["incident_ids"]))
    result["all_scenarios"] = result["scenarios"]
    result["extended_scenarios"] = [sid for sid, _ in pairs if sid not in base_ids]
    result["extended_incident_ids"] = [identity for sid, identity in pairs if sid not in base_ids]
    result["scenarios"] = [sid for sid, _ in pairs if sid in base_ids]
    result["incident_ids"] = [identity for sid, identity in pairs if sid in base_ids]
    return result


def create_app(database_path=None, clock=None, recovery_path=None):
    import time as _time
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
        with tracer.start_as_current_span(f"{method} {path_str}") as span:
            span.set_attribute("http.method", method)
            span.set_attribute("http.url", str(request.url))
            t0 = _time.perf_counter()
            response = await call_next(request)
            duration = _time.perf_counter() - t0
            status = str(response.status_code)
            span.set_attribute("http.status_code", response.status_code)
            REQUEST_COUNT.labels(method=method, path=path_str, status=status).inc()
            REQUEST_LATENCY.labels(method=method, path=path_str).observe(duration)
        return response

    application.add_exception_handler(HTTPException, http_exception_handler)
    application.add_exception_handler(IncidentError, incident_error_handler)
    application.add_exception_handler(RequestValidationError, validation_error_handler)
    application.state.incidents = IncidentService(
        SQLiteStore(path), policy, clock or SystemClock(), SimulatedCluster()
    )
    from backend.adapters.reasoning_runtime import ReasoningRuntime
    from backend.api.reasoning import router as reasoning_router
    from backend.api.git_remediation import router as git_remediation_router
    from backend.adapters.dry_run_git_remediation import DryRunGitRemediation
    application.state.repo_root = REPO_ROOT
    application.state.fixture_repository = _repo()
    application.state.reasoning = ReasoningRuntime(application.state.incidents, REPO_ROOT)
    application.state.git_remediation = DryRunGitRemediation.from_config(recovery_path or RECOVERY_PATH)
    application.include_router(router)
    application.include_router(reasoning_router)
    application.include_router(git_remediation_router)
    return application


app = create_app()
