"""FastAPI application: serves R1 (SLO) and R2 (attribution) over HTTP.

Routes only orchestrate: they load adapters, call core functions and serialize.
No domain logic lives here. Error bodies follow problem/docs/API.md and
problem/examples/api/error-body.json.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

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

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURE_DIR = REPO_ROOT / "problem/fixtures/corrected"
CONFIG_PATH = REPO_ROOT / "config/slo.yaml"
ATTRIBUTION_PATH = REPO_ROOT / "config/attribution.yaml"
SERVICE = "payments-api"

app = FastAPI(title="CHA-BAGAN OPS AI", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(HTTPException)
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


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/scenarios")
def scenarios():
    repo = _repo()
    ids = repo.list_scenarios()
    out = []
    for sid in ids:
        fixture = repo.load(sid)
        out.append(serialize_scenario(fixture))
    return {"scenarios": out}


@app.get("/scenarios/{scenario_id}/slo")
def scenario_slo(scenario_id: str):
    repo = _repo()
    fixture = _scenario_or_404(repo, scenario_id)
    config = load_slo_config(CONFIG_PATH)
    service = config.services[SERVICE]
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


@app.get("/scenarios/{scenario_id}/attribution")
def scenario_attribution(scenario_id: str):
    repo = _repo()
    fixture = _scenario_or_404(repo, scenario_id)
    attribution_config = load_attribution_config(ATTRIBUTION_PATH)
    result = attribute(fixture, attribution_config)
    return serialize_attribution(fixture, result)


@app.get("/config/slo")
def slo_config():
    return serialize_slo_config(load_slo_config(CONFIG_PATH))


# Additive R3/R4 endpoints; the persistent command service replaces this cache
# in the next checkpoint without changing the public contract.
from backend.adapters.recovery_loader import load_recovery_config
from backend.adapters.scenario_analysis import analyze, propose
from backend.core.planning import public_incident

RECOVERY_PATH = REPO_ROOT / 'config/agent.yaml'
_preview_incidents = {}


@app.get('/scenarios/{scenario_id}/impact')
def scenario_impact(scenario_id: str):
    fixture = _scenario_or_404(_repo(), scenario_id)
    return analyze(fixture, load_slo_config(CONFIG_PATH), load_attribution_config(ATTRIBUTION_PATH), load_recovery_config(RECOVERY_PATH))[2]


@app.get('/scenarios/{scenario_id}/incident')
def scenario_incident(scenario_id: str):
    fixture = _scenario_or_404(_repo(), scenario_id)
    if fixture.scenario not in _preview_incidents:
        _preview_incidents[fixture.scenario] = propose(fixture, load_slo_config(CONFIG_PATH), load_attribution_config(ATTRIBUTION_PATH), load_recovery_config(RECOVERY_PATH))
    return public_incident(_preview_incidents[fixture.scenario])
