import pytest
from fastapi.testclient import TestClient
from backend.api.main import create_app

HUMAN = {"actor": "control-reviewer", "role": "operator", "note": "Reviewed the execution control."}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("REASONING_ADAPTER", "rules")
    return TestClient(create_app(database_path=tmp_path / "controls.db"))


def target(client, sid="A", level="retry_with_backoff"):
    incident = client.get(f"/scenarios/{sid}/incident").json()
    action = next(a for a in incident["plan"]["actions"] if a["ladder_level"] == level)
    return incident, action, f"/incidents/{incident['incident_id']}/actions/{action['action_id']}"


def test_kill_switch_refuses_every_incident_and_persists_audit(client):
    records = [target(client, sid) for sid in ("A", "F")]
    result = client.post("/agent/settings", json={**HUMAN, "kill_switch": True})
    assert result.status_code == 200 and result.json()["effective_autonomy_level"] == "L0"
    for incident, action, path in records:
        response = client.post(path + "/execute", json={"idempotency_key": action["action_id"]})
        assert response.status_code == 409
        assert response.json()["message"] == "kill switch on"
        events = client.get(f"/incidents/{incident['incident_id']}/history").json()
        assert events[-1]["after"]["code"] == "KILL_SWITCH_ON"
        assert any(e["event_type"] == "agent_settings_changed" for e in events)
    restarted = TestClient(create_app(database_path=client.app.state.incidents.store.path))
    assert restarted.get("/agent/settings").json()["kill_switch"] is True


@pytest.mark.parametrize("level", ["L0", "L1"])
def test_observe_and_suggest_levels_refuse_execution(client, level):
    _, _, path = target(client)
    client.post("/agent/settings", json={**HUMAN, "autonomy_level": level})
    assert client.post(path + "/execute", json={"idempotency_key": "observe"}).status_code == 409


def test_same_safe_action_is_held_at_l2_and_allowed_at_l3(client):
    _, _, path = target(client)
    client.post("/agent/settings", json={**HUMAN, "autonomy_level": "L2"})
    held = client.post(path + "/execute", json={"idempotency_key": "level-check"})
    assert held.status_code == 409 and held.json()["error"] == "APPROVAL_REQUIRED"
    client.post("/agent/settings", json={**HUMAN, "autonomy_level": "L3"})
    assert client.post(path + "/execute", json={"idempotency_key": "level-check"}).json()["result"] == "applied"


def test_l2_supports_named_approval_for_previously_safe_action(client):
    _, _, path = target(client)
    client.post("/agent/settings", json={**HUMAN, "autonomy_level": "L2"})
    assert client.post(path + "/approve", json=HUMAN).status_code == 200
    assert client.post(path + "/execute", json={"idempotency_key": "named-approval"}).status_code == 200


def test_l3_does_not_bypass_controller_refusal(client):
    _, _, path = target(client, "G", "roll_back")
    client.post("/agent/settings", json={**HUMAN, "autonomy_level": "L3"})
    assert client.post(path + "/execute", json={"idempotency_key": "controller"}).status_code == 409
