"""Platform endpoints must use the persisted R3-R6 incident/history schema."""

import json

import pytest
from fastapi.testclient import TestClient

from backend.api.main import create_app
from backend.adapters.rules_reasoning import review_output
from backend.core.ports import ReasoningReply


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(database_path=tmp_path / "platform.db"))


def resolve_a(client):
    incident = client.get("/scenarios/A/incident").json()
    action = next(a for a in incident["plan"]["actions"] if a["ladder_level"] == "roll_back")
    path = f"/incidents/{incident['incident_id']}"
    decision = {"actor": "test-operator", "role": "operator", "note": "Reviewed evidence."}
    assert client.post(f"{path}/actions/{action['action_id']}/approve", json=decision).status_code == 200
    assert client.post(
        f"{path}/actions/{action['action_id']}/execute", json={"idempotency_key": "platform-test"}
    ).status_code == 200
    assert client.post(path + "/verify").status_code == 200
    assert client.post(path + "/close", json=decision).json()["status"] == "RESOLVED"
    return path


def test_pir_without_key_uses_real_history_and_execution(client, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    path = resolve_a(client)
    before = client.get(path).json()
    history = client.get(path + "/history").json()
    response = client.post(path + "/post-incident-review")
    assert response.status_code == 200
    body = response.json()
    assert body["generated_by"] == "rules-based-fallback"
    assert body["degraded"] is True and body["tokens_used"] == 0
    review = body["post_incident_review"]
    assert before["incident_id"] in review
    for event in history:
        assert event["at"] in review
        assert event["event_type"] in review
    assert "1 of 7 recovery actions completed successfully" in review
    assert client.get(path).json() == before
    assert client.get(path + "/history").json() == history


def test_platform_counts_resolved_incident_and_executed_action(client):
    incident = client.get("/scenarios/A/incident").json()
    before = client.get("/platform/status").json()
    expected_pending = sum(
        a["decision"] in ("ALLOWED", "HELD_FOR_APPROVAL") for a in incident["plan"]["actions"]
    )
    assert before["actions"]["pending"] == expected_pending > 0
    resolve_a(client)
    after = client.get("/platform/status").json()
    assert after["incidents"] == {
        "total": 1, "open": 0, "closed": 1, "by_status": {"RESOLVED": 1}
    }
    assert after["actions"]["succeeded"] == 1
    assert after["actions"]["pending"] == expected_pending - 1


@pytest.mark.parametrize("adapter", ["rules", "claude"])
def test_pir_metadata_distinguishes_valid_ai_from_selected_rules(client, adapter):
    class ValidatedProvider:
        async def generate(self, bundle, task):
            return ReasoningReply(json.dumps(review_output(bundle)), "offline-stub", 12)

    client.app.state.reasoning.adapters["claude"] = ValidatedProvider()
    client.post("/agent/settings", json={"adapter": adapter})
    incident = client.get("/scenarios/A/incident").json()
    body = client.post(f"/incidents/{incident['incident_id']}/post-incident-review").json()
    if adapter == "claude":
        assert body["degraded"] is False
        assert body["degraded_reason"] is None
        assert body["generated_by"] == body["analysis"]["model"]
    else:
        assert body["degraded"] is True
        assert body["degraded_reason"] == "Rules adapter selected."
        assert body["generated_by"] == "rules-based-fallback"
