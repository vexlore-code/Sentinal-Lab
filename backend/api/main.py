"""FastAPI composition root and additive R1-R6 incident API.

Routes only orchestrate: they load adapters, call core functions and serialize.
No domain logic lives here. Error bodies follow problem/docs/API.md and
problem/examples/api/error-body.json.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ConfigDict, Field

from backend.adapters.attribution_loader import load_attribution_config
from backend.adapters.config_loader import load_slo_config
from backend.adapters.fixture_loader import FixtureScenarioRepository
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
def scenario_attribution(scenario_id: str):
    repo = _repo()
    fixture = _scenario_or_404(repo, scenario_id)
    attribution_config = load_attribution_config(ATTRIBUTION_PATH)
    result = attribute(fixture, attribution_config)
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
    import os
    import anthropic

    service = request.app.state.incidents
    incident = service.get(incident_id)
    history = service.history(incident_id)

    history_text = "\n".join(
        f"[{e.get('timestamp', '')}] {e.get('event', '')} — {e.get('note', '') or e.get('reason', '')}"
        for e in (history.get("events") or [])
    )

    prompt = f"""You are writing a post-incident review (PIR) for an SRE team.

Incident ID: {incident.get("id", incident_id)}
Scenario: {incident.get("scenario", "unknown")}
Status: {incident.get("status", "unknown")}
Failure mode: {incident.get("failure_mode", "unknown")}
Mechanism: {incident.get("mechanism", "unknown")}
Summary: {incident.get("summary", "")}

Timeline of events:
{history_text or "(no events recorded)"}

Write a structured PIR with these sections:
1. Summary (2-3 sentences)
2. Timeline (key events in order)
3. Root Cause
4. Impact
5. What Went Well
6. What Went Wrong
7. Action Items (at least 3, with owner and priority)

Be specific, concise, and actionable."""

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise HTTPException(
            status_code=503,
            detail={"error": "NO_API_KEY", "message": "ANTHROPIC_API_KEY not set", "detail": ""},
        )

    client = anthropic.Anthropic(api_key=api_key)
    model = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-4-5")
    message = client.messages.create(
        model=model,
        max_tokens=1500,
        messages=[{"role": "user", "content": prompt}],
    )
    pir_text = message.content[0].text if message.content else ""

    return {
        "incident_id": incident_id,
        "post_incident_review": pir_text,
        "generated_by": model,
        "tokens_used": message.usage.input_tokens + message.usage.output_tokens,
    }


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


def create_app(database_path=None, clock=None, recovery_path=None):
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
    application.add_exception_handler(HTTPException, http_exception_handler)
    application.add_exception_handler(IncidentError, incident_error_handler)
    application.add_exception_handler(RequestValidationError, validation_error_handler)
    application.state.incidents = IncidentService(
        SQLiteStore(path), policy, clock or SystemClock(), SimulatedCluster()
    )
    application.include_router(router)
    return application


app = create_app()
