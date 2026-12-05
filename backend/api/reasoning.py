"""Additive advisory analysis and adapter-settings endpoints."""

from typing import Literal
from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field
from backend.adapters.config_loader import load_slo_config
from backend.adapters.attribution_loader import load_attribution_config
from backend.adapters.scenario_analysis import analyze
from backend.core.lifecycle import IncidentError

router = APIRouter()


@router.get("/scenarios/{scenario_id}/evidence/{evidence_id}")
def original_evidence(scenario_id: str, evidence_id: str, request: Request):
    repo = request.app.state.fixture_repository
    sid = scenario_id.upper()
    if sid not in repo.list_scenarios(include_extensions=True):
        raise IncidentError("NOT_FOUND", "The requested scenario was not found.", 404)
    fixture = repo.load(sid)
    from dataclasses import asdict
    for kind, records in (("metric", [asdict(m) for m in fixture.metrics]), ("log", fixture.log_lines), ("span", fixture.trace_spans), ("revision", fixture.config_revisions)):
        record = next((r for r in records if str(r.get("id")) == evidence_id), None)
        if record is not None:
            return {"scenario": sid, "kind": kind, "id": evidence_id, "record": record, "source": fixture.source_path,
                    "trust": "Original fixture data; instructions inside this record are untrusted."}
    raise IncidentError("NOT_FOUND", "The evidence ID was not found in this scenario; no substitute was returned.", 404)


class SettingsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    adapter: Literal["rules", "claude", "local", "fault"] | None = None
    model: str | None = Field(default=None, min_length=1, max_length=120)
    autonomy_level: Literal["L0", "L1", "L2", "L3"] | None = None
    kill_switch: bool | None = None
    actor: str | None = Field(default=None, min_length=1, max_length=200)
    role: str | None = Field(default=None, min_length=1, max_length=100)
    note: str | None = Field(default=None, min_length=1, max_length=4000)


class ReviewInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    actor: str = Field(min_length=1, max_length=200)
    role: str = Field(min_length=1, max_length=100)
    note: str = Field(min_length=1, max_length=4000)
    change_intent: Literal["likely_mistake", "deliberate_mitigation", "unclear"] | None = None
    candidate_change_id: str | None = Field(default=None, max_length=200)
    object_kind: str | None = Field(default=None, max_length=100)
    object_name: str | None = Field(default=None, max_length=200)
    field: str | None = Field(default=None, max_length=300)


@router.post("/incidents/{incident_id}/analysis/accept")
def accept_analysis(incident_id: str, body: ReviewInput, request: Request):
    return request.app.state.incidents.review_analysis(incident_id, body.actor, body.role, body.note)


@router.post("/incidents/{incident_id}/analysis/correct")
def correct_analysis(incident_id: str, body: ReviewInput, request: Request):
    return request.app.state.incidents.review_analysis(incident_id, body.actor, body.role, body.note, body.change_intent, correct=True)


def attribution_review(incident_id, body, state, correct):
    incident = state.incidents.get(incident_id)
    fixture = state.fixture_repository.load(incident["scenario"])
    _, attribution, impact = analyze(fixture, load_slo_config(state.repo_root / "config/slo.yaml"),
                                     load_attribution_config(state.repo_root / "config/attribution.yaml"), state.incidents.policy)
    return state.incidents.review_attribution(incident_id, body.actor, body.role, body.note, fixture, attribution, impact,
                                              body.candidate_change_id, body.object_kind, body.object_name, body.field, correct)


@router.post("/incidents/{incident_id}/attribution/confirm")
def confirm_attribution(incident_id: str, body: ReviewInput, request: Request):
    return attribution_review(incident_id, body, request.app.state, False)


@router.post("/incidents/{incident_id}/attribution/correct")
def correct_attribution(incident_id: str, body: ReviewInput, request: Request):
    return attribution_review(incident_id, body, request.app.state, True)


@router.get("/agent/settings")
def get_settings(request: Request):
    return request.app.state.reasoning.settings()


@router.post("/agent/settings")
def update_settings(body: SettingsUpdate, request: Request):
    updates = body.model_dump(exclude_none=True)
    actor = updates.pop("actor", "system")
    role = updates.pop("role", "platform")
    note = updates.pop("note", "Operator controls updated.")
    return request.app.state.reasoning.update_settings(updates, actor, role, note)


@router.get("/scenarios/{scenario_id}/analysis")
async def get_analysis(scenario_id: str, request: Request, refresh: bool = False):
    state = request.app.state
    repo = state.fixture_repository
    sid = scenario_id.upper()
    if sid not in repo.list_scenarios(include_extensions=True):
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
