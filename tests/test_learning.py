from fastapi.testclient import TestClient
from backend.api.main import create_app

HUMAN = {
    "actor": "reviewer",
    "role": "operator",
    "note": "Reviewed the field-level causal evidence.",
}


def test_operator_correction_changes_later_evidenced_ranking_and_persists(tmp_path):
    path = tmp_path / "learning.db"
    client = TestClient(create_app(database_path=path))
    initial = client.get("/scenarios/A/attribution").json()
    selected = next(
        c
        for c in initial["ranked_candidates"]
        if c["field"].endswith("http1MaxPendingRequests")
    )
    incident = client.get("/scenarios/A/incident").json()
    response = client.post(
        f"/incidents/{incident['incident_id']}/attribution/review",
        json={**HUMAN, "change_id": selected["change_id"]},
    )
    assert response.status_code == 200, response.text
    later = client.get("/scenarios/A/attribution").json()
    assert later["cause"]["field"] == selected["field"]
    assert later["operator_corrections"][0]["actor"] == HUMAN["actor"]
    restarted = TestClient(create_app(database_path=path))
    assert (
        restarted.get("/scenarios/A/attribution").json()["cause"]["field"]
        == selected["field"]
    )
    calibration = restarted.get("/learning/calibration").json()
    assert calibration["reviews"] == 1 and calibration["attribution_precision"] == 0
    assert calibration["correct_abstention_rate"] is None


def test_human_edited_plan_requires_new_approval_and_records_actual_values(tmp_path):
    client = TestClient(create_app(database_path=tmp_path / "edit.db"))
    incident = client.get("/scenarios/A/incident").json()
    action = next(
        a for a in incident["plan"]["actions"] if a["ladder_level"] == "roll_back"
    )
    root = f"/incidents/{incident['incident_id']}"
    path = root + f"/actions/{action['action_id']}"
    field = action["changes"][0]["field"]
    edit = client.post(path + "/edit", json={**HUMAN, "after_values": {field: "250"}})
    assert edit.status_code == 200, edit.text
    assert (
        client.post(
            path + "/execute", json={"idempotency_key": "not-approved"}
        ).status_code
        == 409
    )
    assert client.post(path + "/approve", json=HUMAN).status_code == 200
    executed = client.post(path + "/execute", json={"idempotency_key": "edited"})
    assert executed.status_code == 200
    history = client.get(root + "/history").json()
    assert any(
        e["event_type"] == "plan_edited" and e["actor"] == HUMAN["actor"]
        for e in history
    )
    action_after = next(
        a
        for a in executed.json()["incident"]["plan"]["actions"]
        if a["action_id"] == action["action_id"]
    )
    assert (
        next(c for c in action_after["execution"]["changes"] if c["field"] == field)[
            "after"
        ]
        == "250"
    )


def test_missing_candidate_and_scope_widening_cannot_be_recorded_as_correction(
    tmp_path,
):
    client = TestClient(create_app(database_path=tmp_path / "invalid.db"))
    incident = client.get("/scenarios/A/incident").json()
    root = f"/incidents/{incident['incident_id']}"
    assert (
        client.post(
            root + "/attribution/review", json={**HUMAN, "change_id": "invented"}
        ).status_code
        == 404
    )
    action = next(
        a for a in incident["plan"]["actions"] if a["ladder_level"] == "roll_back"
    )
    assert (
        client.post(
            root + f"/actions/{action['action_id']}/edit",
            json={**HUMAN, "after_values": {"namespace": "all"}},
        ).status_code
        == 409
    )
    assert client.get("/learning/calibration").json()["reviews"] == 0
