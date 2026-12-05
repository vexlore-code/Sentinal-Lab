"""Human controls and durable command dispatch, separate from model output."""

import time
from typing import Literal
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

router = APIRouter(tags=["Agent and worker"])


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    actor: str = Field(min_length=1, max_length=200, strict=True)
    role: str = Field(min_length=1, max_length=100, strict=True)
    note: str = Field(min_length=1, max_length=4000, strict=True)


class Control(Decision):
    autonomy: Literal["L0", "L1", "L2", "L3"]
    takeover: bool = False


class Kill(Decision):
    enabled: bool


class Queue(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    idempotency_key: str = Field(min_length=1, max_length=256, strict=True)
    dry_run: bool = False


class AttributionReview(Decision):
    change_id: str | None = None
    confirm_abstention: bool = False


class PlanEdit(Decision):
    after_values: dict[str, str]


@router.post("/incidents/{incident_id}/resume")
def resume_incident(incident_id: str, body: Decision, request: Request):
    return request.app.state.incidents.resume(
        incident_id, body.actor, body.role, body.note
    )


@router.get("/ready")
def ready(request: Request):
    from fastapi.responses import JSONResponse

    service = request.app.state.incidents
    dependencies = service.store.health(
        time.time(), service.policy.worker["heartbeat_stale_seconds"]
    )
    dependencies["fixtures"] = request.app.state.advanced.repository.root.exists()
    good = (
        dependencies["database"]
        and dependencies["fixtures"]
        and (
            dependencies["worker"]
            or not service.policy.worker["required_for_readiness"]
        )
    )
    return JSONResponse(
        {"status": "ready" if good else "degraded", "dependencies": dependencies},
        status_code=200 if good else 503,
    )


@router.get("/incidents/{incident_id}/agent")
def get_agent(incident_id: str, request: Request):
    return request.app.state.agent.get(incident_id)


@router.get("/incidents/{incident_id}/evidence/{record_id}")
def evidence_record(incident_id: str, record_id: str, request: Request):
    with request.app.state.incidents.store.transaction() as tx:
        request.app.state.incidents._get(tx, incident_id)
        record = tx.evidence(incident_id, record_id)
    if record is None:
        raise HTTPException(404, "Unknown stored evidence ID")
    return record


@router.post("/incidents/{incident_id}/agent/step")
def step(incident_id: str, request: Request):
    return request.app.state.agent.step(incident_id)


@router.post("/incidents/{incident_id}/agent/run")
def run_loop(incident_id: str, body: Decision, request: Request):
    from backend.core.agent_loop import BoundedAgentLoop

    return BoundedAgentLoop(request.app.state.agent).start(
        incident_id, body.actor, body.role, body.note
    )


@router.get("/incidents/{incident_id}/agent/replay")
def replay_trajectory(incident_id: str, request: Request, through: int | None = None):
    state = request.app.state.agent.get(incident_id)
    entries = state["trajectory"][:through]
    return {
        "incident_id": incident_id,
        "steps": entries,
        "read_only": True,
        "effects_replayed": False,
    }


@router.post("/incidents/{incident_id}/agent/control")
def control(incident_id: str, body: Control, request: Request):
    return request.app.state.agent.control(
        incident_id, body.autonomy, body.actor, body.role, body.note, body.takeover
    )


@router.post("/agent/kill-switch")
def kill(body: Kill, request: Request):
    return request.app.state.agent.kill(body.enabled, body.actor, body.role, body.note)


@router.post("/incidents/{incident_id}/agent/approve")
def approve_proposal(incident_id: str, body: Decision, request: Request):
    return request.app.state.agent.approve_proposal(
        incident_id, body.actor, body.role, body.note
    )


@router.post("/incidents/{incident_id}/actions/{action_id}/enqueue")
def enqueue(incident_id: str, action_id: str, body: Queue, request: Request):
    return request.app.state.incidents.enqueue(
        incident_id, action_id, body.idempotency_key, dry_run=body.dry_run
    )


@router.get("/jobs/{job_id}")
def job(job_id: str, request: Request):
    with request.app.state.incidents.store.transaction() as tx:
        result = tx.job(job_id)
    if result is None:
        raise HTTPException(404, "Unknown dispatch job")
    return result


@router.post("/incidents/{incident_id}/attribution/review")
def review_attribution(incident_id: str, body: AttributionReview, request: Request):
    return request.app.state.incidents.correct_attribution(
        incident_id,
        body.change_id,
        body.confirm_abstention,
        body.actor,
        body.role,
        body.note,
    )


@router.post("/incidents/{incident_id}/actions/{action_id}/edit")
def edit_plan(incident_id: str, action_id: str, body: PlanEdit, request: Request):
    return request.app.state.incidents.edit_action(
        incident_id, action_id, body.after_values, body.actor, body.role, body.note
    )


@router.get("/learning/calibration")
def learning(request: Request):
    from backend.core.learning import calibration

    return calibration(request.app.state.incidents.corrections())
