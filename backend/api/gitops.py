from typing import Literal
from fastapi import APIRouter, Request
from pydantic import Field
from backend.api.agents import Decision

router = APIRouter(prefix="/gitops", tags=["Git-native remediation"])


@router.get("/config")
def config(request: Request):
    policy = request.app.state.incidents.policy.gitops
    return {
        "mode": policy["mode"],
        "enabled": policy["mode"] != "disabled",
        "effects": "simulated cluster",
    }


@router.get("/incidents/{incident_id}/sagas")
def list_sagas(incident_id: str, request: Request):
    return {"sagas": request.app.state.git_sagas.list(incident_id)}


class GitRequest(Decision):
    action_id: str = Field(min_length=1)
    idempotency_key: str = Field(min_length=1, max_length=256)
    fields: list[str] | None = None
    dry_run: bool = False


class GitStage(Decision):
    stage: Literal["approve", "ci", "sync", "verify", "compensate"]


@router.post("/incidents/{incident_id}/prepare")
def prepare(incident_id: str, body: GitRequest, request: Request):
    return request.app.state.git_sagas.start(
        incident_id,
        body.action_id,
        body.idempotency_key,
        body.actor,
        body.role,
        body.note,
        body.fields,
        body.dry_run,
    )


@router.get("/sagas/{saga_id}")
def saga(saga_id: str, request: Request):
    return request.app.state.git_sagas.get(saga_id)


@router.post("/sagas/{saga_id}/reconcile")
def reconcile(saga_id: str, body: Decision, request: Request):
    return request.app.state.git_sagas.reconcile(
        saga_id, body.actor, body.role, body.note
    )


@router.post("/sagas/{saga_id}/advance")
def advance(saga_id: str, body: GitStage, request: Request):
    return request.app.state.git_sagas.advance(
        saga_id, body.stage, body.actor, body.role, body.note
    )
