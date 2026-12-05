"""Additive endpoint for an explicitly dry-run GitOps recovery proposal."""

from fastapi import APIRouter, Request

router = APIRouter()


@router.get("/incidents/{incident_id}/revert-pr-draft")
def revert_pr_draft(incident_id: str, request: Request):
    state = request.app.state
    incident = state.incidents.get(incident_id)
    fixture = state.fixture_repository.load(incident["scenario"])
    return state.incidents.revert_pr_draft(incident_id, fixture.config_revisions, state.git_remediation)
