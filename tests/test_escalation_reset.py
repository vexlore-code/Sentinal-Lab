from concurrent.futures import ThreadPoolExecutor
import pytest
from fastapi.testclient import TestClient
from backend.api.main import create_app


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(database_path=tmp_path / "demo.db"))


def test_h_prior_broken_rollback_escalates_once_with_bundle(client):
    body = client.get("/scenarios/H/incident").json()
    assert body["status"] == "VERIFYING" and body["allowed_actions"] == ["verify"]
    assert body["prior_remediation"]["applied_value"] == "0"
    rollback = next(
        a for a in body["plan"]["actions"] if a["ladder_level"] == "roll_back"
    )
    assert rollback["suspicious_rollback"] and rollback["decision"] == "REFUSED"
    root = f"/incidents/{body['incident_id']}"
    result = client.post(root + "/verify")
    assert result.status_code == 200
    escalated = result.json()
    assert escalated["status"] == "ESCALATED" and escalated["allowed_actions"] == []
    assert escalated["verification"]["cause_removed"] is False
    assert escalated["verification"]["symptom_resolved"] is False
    assert escalated["verification"]["observed_error_rate"] == pytest.approx(
        19704 / 30000
    )
    assert "0" in escalated["verification"]["note"]
    assert escalated["evidence_bundle"]["attribution"]["status"] == "NEEDS_REVIEW"
    assert escalated["evidence_bundle"]["attribution"]["evidence"]
    assert client.post(root + "/verify").status_code == 409
    events = client.get(root + "/history").json()
    assert sum(e["event_type"] == "verification_recorded" for e in events) == 1
    assert sum(e["event_type"] == "incident_escalated" for e in events) == 1
    assert any(e["event_type"] == "cause_declined" for e in events)
    assert client.get("/health").json()["status"] == "ok"
    assert client.get("/scenarios/H/attribution").json()["cause"] is None
    restarted = TestClient(
        create_app(database_path=client.app.state.incidents.store.path)
    )
    assert restarted.get(root).json() == escalated
    assert restarted.get(root + "/history").json() == events


def test_demo_reset_wipes_and_reseeds_all_scenarios(client):
    old = client.get("/scenarios/A/incident").json()
    old_history = client.get(f"/incidents/{old['incident_id']}/history").json()
    response = client.post("/demo/reset")
    assert response.status_code == 200 and response.json()["status"] == "reset"
    assert set(response.json()["scenarios"]) == set("ABCDEFGH")
    assert len(set(response.json()["incident_ids"])) == 8
    assert old["incident_id"] not in response.json()["incident_ids"]
    assert client.get(f"/incidents/{old['incident_id']}/history").status_code == 404
    fresh = client.get("/scenarios/A/incident").json()
    history = client.get(f"/incidents/{fresh['incident_id']}/history").json()
    assert len(history) == len(old_history)
    assert sum(e["event_type"] == "incident_detected" for e in history) == 1
    assert client.get("/scenarios/H/incident").json()["status"] == "VERIFYING"
    assert client.get("/scenarios/G/incident").json()["status"] == "ESCALATED"


def test_concurrent_first_read_creates_only_one_incident(client):
    with ThreadPoolExecutor(max_workers=3) as pool:
        records = list(
            pool.map(lambda _: client.get("/scenarios/A/incident").json(), range(3))
        )
    assert len({record["incident_id"] for record in records}) == 1
    history = client.get(f"/incidents/{records[0]['incident_id']}/history").json()
    assert sum(e["event_type"] == "incident_detected" for e in history) == 1
