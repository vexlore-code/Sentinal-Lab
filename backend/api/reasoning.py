"""Additive advisory analysis and adapter-settings endpoints."""

from typing import Literal
from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field
from backend.adapters.config_loader import load_slo_config
from backend.adapters.attribution_loader import load_attribution_config
from backend.adapters.scenario_analysis import analyze
from backend.core.lifecycle import IncidentError

router = APIRouter()


class SettingsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    adapter: Literal["rules", "claude", "local", "fault"] | None = None
    model: str | None = Field(default=None, min_length=1, max_length=120)
    autonomy_level: Literal["L0", "L1", "L2", "L3"] | None = None
    kill_switch: bool | None = None


@router.get("/agent/settings")
def get_settings(request: Request):
    return request.app.state.reasoning.settings()


@router.post("/agent/settings")
def update_settings(body: SettingsUpdate, request: Request):
    return request.app.state.reasoning.update_settings(body.model_dump(exclude_none=True))


@router.get("/scenarios/{scenario_id}/analysis")
async def get_analysis(scenario_id: str, request: Request, refresh: bool = False):
    state = request.app.state
    repo = state.fixture_repository
    sid = scenario_id.upper()
    if sid not in repo.list_scenarios():
        raise IncidentError("NOT_FOUND", f"Scenario '{scenario_id}' was not found.", 404)
    fixture = repo.load(sid)
    evaluation, attribution, impact = analyze(
        fixture, load_slo_config(state.repo_root / "config/slo.yaml"),
        load_attribution_config(state.repo_root / "config/attribution.yaml"), state.incidents.policy)
    incident = state.incidents.get_or_create(fixture, evaluation, attribution, impact)
    return await state.reasoning.run(fixture, incident["incident_id"], refresh=refresh)


@router.get("/incidents/{incident_id}/trajectory")
def trajectory(incident_id: str, request: Request):
    return {"incident_id": incident_id, "steps": request.app.state.reasoning.trajectory(incident_id)}
