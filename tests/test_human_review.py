from dataclasses import replace
import pytest
from fastapi.testclient import TestClient
from backend.api.main import create_app

HUMAN = {"actor": "reviewer", "role": "operator", "note": "Reviewed the actual evidence and intent."}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("REASONING_ADAPTER", "rules")
    return TestClient(create_app(database_path=tmp_path / "review.db"))


def test_analysis_accept_and_correction_are_audited_and_reused(client):
    record = client.get("/scenarios/A/analysis").json()
    root = f"/incidents/{record['incident_id']}"
    assert client.post(root + "/analysis/accept", json=HUMAN).status_code == 200
    corrected = client.post(root + "/analysis/correct", json={**HUMAN, "change_intent": "deliberate_mitigation"})
    assert corrected.status_code == 200
    assert corrected.json()["analysis_review"]["actor"] == HUMAN["actor"]
    again = client.get("/scenarios/A/analysis").json()
    assert again["output"]["change_intent"] == "deliberate_mitigation"
    assert again["input_digest"] != record["input_digest"]
    history = client.get(root + "/history").json()
    change = next(e for e in history if e["event_type"] == "analysis_corrected")
    assert change["before"]["change_intent"] == "unclear"
    assert change["after"]["change_intent"] == "deliberate_mitigation"


def test_corrected_needs_review_continues_with_original_gaps_preserved(client, monkeypatch):
    repo = client.app.state.fixture_repository
    original = repo.load
    monkeypatch.setattr(type(repo), "load", lambda self, sid: replace(original(sid), trace_spans=()) if sid == "A" else original(sid))
    incident = client.get("/scenarios/A/incident").json()
    assert incident["status"] == "NEEDS_REVIEW"
    attribution = client.get("/scenarios/A/attribution").json()
    candidate = attribution["ranked_candidates"][0]
    root = f"/incidents/{incident['incident_id']}"
    response = client.post(root + "/attribution/correct", json={**HUMAN, "candidate_change_id": candidate["change_id"]})
    assert response.status_code == 200
    assert response.json()["status"] == "AWAITING_APPROVAL"
    assert all(not a["approved_by"] for a in response.json()["plan"]["actions"])
    after = client.get("/scenarios/A/attribution").json()
    assert after["status"] == "ATTRIBUTED" and after["missing_evidence"]
    event = next(e for e in client.get(root + "/history").json() if e["event_type"] == "attribution_corrected")
    assert event["before"]["status"] == "NEEDS_REVIEW"
    assert event["after"]["actor"] == HUMAN["actor"]


def test_attribution_confirmation_and_unknown_target_refusal(client):
    incident = client.get("/scenarios/A/incident").json()
    root = f"/incidents/{incident['incident_id']}"
    assert client.post(root + "/attribution/confirm", json=HUMAN).status_code == 200
    rejected = client.post(root + "/attribution/correct", json={**HUMAN, "object_kind": "Invented", "object_name": "unknown", "field": "missing"})
    assert rejected.status_code == 404
    assert client.get(root).json()["attribution_review"]["decision"] == "confirmed"


def test_nonhuman_cannot_review(client):
    record = client.get("/scenarios/A/analysis").json()
    root = f"/incidents/{record['incident_id']}"
    assert client.post(root + "/analysis/accept", json={**HUMAN, "role": "agent"}).status_code == 403
    assert client.post(root + "/attribution/confirm", json={**HUMAN, "role": "agent"}).status_code == 403
