import sqlite3
import pytest
from fastapi.testclient import TestClient
from backend.api.main import create_app
from backend.core.lifecycle import IncidentError, transition


@pytest.fixture
def app(tmp_path):
    return create_app(database_path=tmp_path / "incidents.db")


def test_get_is_persistent_and_history_is_not_duplicated(app, tmp_path):
    client = TestClient(app)
    first = client.get("/scenarios/A/incident").json()
    second = client.get("/scenarios/A/incident").json()
    assert first == second
    path = f"/incidents/{first['incident_id']}/history"
    history = client.get(path).json()
    restarted = TestClient(create_app(database_path=tmp_path / "incidents.db"))
    assert restarted.get("/scenarios/A/incident").json() == first
    assert restarted.get(path).json() == history
    kinds = [e["event_type"] for e in history]
    assert kinds.count("incident_detected") == 1
    assert {
        "indicator_computed",
        "cause_attributed",
        "severity_changed",
        "plan_proposed",
        "approval_requested",
    } <= set(kinds)
    required = {
        "event_type",
        "at",
        "actor",
        "role",
        "record_id",
        "note",
        "before",
        "after",
    }
    assert all(
        required == set(event) and event["at"].endswith("+00:00") for event in history
    )
    with sqlite3.connect(app.state.incidents.store.path) as db:
        assert db.execute("SELECT count(*) FROM actions").fetchone()[0] == len(
            first["plan"]["actions"]
        )


def test_invalid_transition_is_refused_and_persisted(app):
    service = app.state.incidents
    client = TestClient(app)
    body = client.get("/scenarios/A/incident").json()
    with pytest.raises(IncidentError, match="Cannot move"):
        service.change_state(body["incident_id"], "RESOLVED")
    assert (
        client.get(f"/incidents/{body['incident_id']}").json()["status"]
        == "AWAITING_APPROVAL"
    )
    history = service.history(body["incident_id"])
    assert history[-1]["event_type"] == "transition_refused"
    assert history[-1]["after"]["code"] == "INVALID_TRANSITION"


def test_state_cannot_resolve_without_verification_and_closure():
    record = {"status": "VERIFYING", "verification": None}
    with pytest.raises(IncidentError):
        transition(record, "RESOLVED")
    record["verification"] = {"cause_removed": True, "symptom_resolved": True}
    with pytest.raises(IncidentError):
        transition(record, "RESOLVED")
    record["closure"] = {"actor": "reviewer"}
    transition(record, "RESOLVED")
    assert record["status"] == "RESOLVED"


def test_unknown_incident_and_history_404(app):
    client = TestClient(app)
    for path in ("/incidents/unknown", "/incidents/unknown/history"):
        response = client.get(path)
        assert response.status_code == 404 and response.json()["error"] == "NOT_FOUND"
