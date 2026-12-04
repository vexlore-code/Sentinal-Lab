from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import sqlite3
import pytest
from fastapi.testclient import TestClient
from backend.api.main import create_app
from backend.adapters.simulated_cluster import SimulatedCluster

HUMAN = {
    "actor": "demo-operator",
    "role": "operator",
    "note": "Reviewed evidence and approved this bounded action.",
}


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(database_path=tmp_path / "execution.db"))


def incident_action(client, sid="A", level="roll_back"):
    record = client.get(f"/scenarios/{sid}/incident").json()
    action = next(a for a in record["plan"]["actions"] if a["ladder_level"] == level)
    return (
        record,
        action,
        f"/incidents/{record['incident_id']}/actions/{action['action_id']}",
    )


def test_a_approve_execute_verify_close_and_persistence(client):
    record, action, path = incident_action(client)
    incident_path = f"/incidents/{record['incident_id']}"
    refused = client.post(incident_path + "/close", json=HUMAN)
    assert (
        refused.status_code == 409
        and refused.json()["error"]["code"] == "CLOSE_REFUSED"
    )
    assert (
        client.post(path + "/execute", json={"idempotency_key": "early"}).status_code
        == 409
    )
    approval = client.post(path + "/approve", json=HUMAN)
    assert approval.status_code == 200 and approval.json()["status"] == "EXECUTING"
    executed = client.post(path + "/execute", json={"idempotency_key": "recover-a"})
    assert executed.status_code == 200 and executed.json()["result"] == "applied"
    assert executed.json()["incident"]["status"] == "VERIFYING"
    assert client.post(incident_path + "/close", json=HUMAN).status_code == 409
    verified = client.post(incident_path + "/verify").json()
    assert verified["verification"]["cause_removed"] is True
    assert verified["verification"]["symptom_resolved"] is True
    assert (
        verified["verification"]["observed_error_rate"]
        <= verified["verification"]["target_error_rate"]
    )
    assert verified["status"] == "VERIFYING" and verified["allowed_actions"] == [
        "close"
    ]
    closed = client.post(incident_path + "/close", json=HUMAN).json()
    assert closed["status"] == "RESOLVED" and closed[
        "budget_consumed"
    ] == pytest.approx(4260 / 259200)
    assert closed["budget_consumed_failures"] == 4260
    assert closed["allowed_actions"] == []
    restarted = TestClient(
        create_app(database_path=client.app.state.incidents.store.path)
    )
    assert restarted.get(incident_path).json() == closed
    history = restarted.get(incident_path + "/history").json()
    kinds = [e["event_type"] for e in history]
    assert {
        "action_approved",
        "action_executed",
        "verification_recorded",
        "incident_closed",
        "transition_refused",
    } <= set(kinds)
    assert history[-1]["actor"] == HUMAN["actor"]


def test_same_key_concurrent_replay_has_one_effect_and_audit(client):
    record, action, path = incident_action(client)
    client.post(path + "/approve", json=HUMAN)
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(
            pool.map(
                lambda _: client.post(
                    path + "/execute", json={"idempotency_key": "same-key"}
                ),
                range(2),
            )
        )
    assert sorted(r.json()["result"] for r in responses) == ["applied", "replayed"]
    with sqlite3.connect(client.app.state.incidents.store.path) as db:
        effects = db.execute(
            "SELECT mutations FROM simulated_cluster WHERE incident_id=?",
            (record["incident_id"],),
        ).fetchall()
        assert effects and all(row[0] == 1 for row in effects)
        assert db.execute("SELECT count(*) FROM executions").fetchone()[0] == 1
    kinds = [
        e["event_type"]
        for e in client.get(f"/incidents/{record['incident_id']}/history").json()
    ]
    assert kinds.count("action_executed") == kinds.count("action_replayed") == 1
    fresh = TestClient(create_app(database_path=client.app.state.incidents.store.path))
    assert (
        fresh.post(path + "/execute", json={"idempotency_key": "same-key"}).json()[
            "result"
        ]
        == "replayed"
    )
    assert (
        fresh.post(
            path + "/execute", json={"idempotency_key": "different-key"}
        ).status_code
        == 409
    )


def test_recent_emergency_never_auto_reverted(client):
    record, action, path = incident_action(client, "F")
    assert (
        client.post(path + "/execute", json={"idempotency_key": "unsafe-f"}).status_code
        == 409
    )
    unchanged = client.get(f"/incidents/{record['incident_id']}").json()
    assert not any(a["executed"] for a in unchanged["plan"]["actions"])
    refusal = client.get(f"/incidents/{record['incident_id']}/history").json()[-1]
    assert {"human-recency", "emergency-pattern"} <= {
        evidence["guard"] for evidence in refusal["after"]["evidence"]
    }
    assert (
        client.post(path + "/approve", json={**HUMAN, "role": "agent"}).status_code
        == 403
    )
    # Explicit human approval can authorize a held change; automatic execution cannot.
    assert client.post(path + "/approve", json=HUMAN).status_code == 200
    assert (
        client.post(path + "/execute", json={"idempotency_key": "human-f"}).status_code
        == 200
    )


def test_self_heal_refusal_cannot_be_approved(client):
    record, action, path = incident_action(client, "G")
    assert client.post(path + "/approve", json=HUMAN).status_code == 409
    assert (
        client.post(path + "/execute", json={"idempotency_key": "unsafe-g"}).status_code
        == 409
    )
    assert (
        client.get(f"/incidents/{record['incident_id']}").json()["status"]
        == "ESCALATED"
    )


def test_reject_and_verify_before_execution_are_recorded(client):
    record, action, path = incident_action(client)
    root = f"/incidents/{record['incident_id']}"
    assert client.post(root + "/verify").status_code == 409
    rejected = client.post(
        path + "/reject", json={**HUMAN, "note": "Need further review."}
    )
    assert rejected.json()["status"] == "NEEDS_REVIEW"
    assert "action_rejected" in [
        e["event_type"] for e in client.get(root + "/history").json()
    ]


def test_low_tier_execution_does_not_fake_recovery(client):
    record, action, path = incident_action(client, level="refresh")
    assert action["decision"] == "ALLOWED"
    assert (
        client.post(
            path + "/execute", json={"idempotency_key": "refresh-only"}
        ).status_code
        == 200
    )
    body = client.post(f"/incidents/{record['incident_id']}/verify").json()
    assert body["verification"]["cause_removed"] is False
    assert body["verification"]["symptom_resolved"] is False
    assert body["verification"]["observed_error_rate"] == pytest.approx(0.142)
    assert (
        body["status"] == "ESCALATED"
        and body["evidence_bundle"]["attribution"]["evidence"]
    )


def test_failed_verification_can_return_to_planning_when_configured(client):
    service = client.app.state.incidents
    service.policy = replace(
        service.policy,
        verification={**service.policy.verification, "max_verification_attempts": 2},
    )
    record, action, path = incident_action(client, level="refresh")
    client.post(path + "/execute", json={"idempotency_key": "first-refresh"})
    assert (
        client.post(f"/incidents/{record['incident_id']}/verify").json()["status"]
        == "PLANNING"
    )
    rollback_action = next(
        a for a in record["plan"]["actions"] if a["ladder_level"] == "roll_back"
    )
    root = f"/incidents/{record['incident_id']}/actions/{rollback_action['action_id']}"
    assert client.post(root + "/approve", json=HUMAN).status_code == 200
    assert (
        client.post(
            root + "/execute", json={"idempotency_key": "second-action"}
        ).status_code
        == 200
    )
    assert client.post(f"/incidents/{record['incident_id']}/verify").json()[
        "verification"
    ]["symptom_resolved"]


def test_adapter_failure_rolls_back_effect_but_keeps_refusal(client):
    record, action, path = incident_action(client)
    client.post(path + "/approve", json=HUMAN)

    class FailingCluster(SimulatedCluster):
        def apply(self, tx, incident, action):
            super().apply(tx, incident, action)
            raise RuntimeError("injected after write")

    client.app.state.incidents.remediation = FailingCluster()
    response = client.post(
        path + "/execute", json={"idempotency_key": "crashed-adapter"}
    )
    assert response.status_code == 503
    stored = client.get(f"/incidents/{record['incident_id']}").json()
    assert stored["status"] == "EXECUTING"
    with sqlite3.connect(client.app.state.incidents.store.path) as db:
        assert db.execute("SELECT count(*) FROM executions").fetchone()[0] == 0
        assert all(
            n == 0 for (n,) in db.execute("SELECT mutations FROM simulated_cluster")
        )
    assert (
        client.get(f"/incidents/{record['incident_id']}/history").json()[-1][
            "event_type"
        ]
        == "transition_refused"
    )


def test_unknown_actions_and_invalid_body(client):
    record, action, path = incident_action(client)
    unknown = f"/incidents/{record['incident_id']}/actions/unknown"
    assert client.post(unknown + "/approve", json=HUMAN).status_code == 404
    assert (
        client.post(
            unknown + "/execute", json={"idempotency_key": "unused"}
        ).status_code
        == 404
    )
    assert (
        client.post(path + "/execute", json={"idempotency_key": " "}).status_code == 422
    )
    assert client.post(path + "/approve", json={**HUMAN, "role": ""}).status_code == 422


def test_same_key_cannot_authorize_another_action(client):
    record, action, path = incident_action(client, level="refresh")
    assert (
        client.post(
            path + "/execute", json={"idempotency_key": "bound-to-one-command"}
        ).status_code
        == 200
    )
    other = next(
        a
        for a in record["plan"]["actions"]
        if a["ladder_level"] == "retry_with_backoff"
    )
    response = client.post(
        f"/incidents/{record['incident_id']}/actions/{other['action_id']}/execute",
        json={"idempotency_key": "bound-to-one-command"},
    )
    assert (
        response.status_code == 409
        and response.json()["error"] == "IDEMPOTENCY_CONFLICT"
    )


def test_stale_target_precondition_prevents_overwrite(client):
    record, action, path = incident_action(client)
    client.post(path + "/approve", json=HUMAN)
    change = action["changes"][0]
    with client.app.state.incidents.store.transaction() as tx:
        tx.set_cluster_value(
            record["incident_id"],
            change["target"],
            change["field"],
            "human-edited",
            mutate=True,
        )
    response = client.post(path + "/execute", json={"idempotency_key": "stale-plan"})
    assert response.status_code == 409 and response.json()["error"] == "TARGET_CHANGED"
    with client.app.state.incidents.store.transaction() as tx:
        assert (
            tx.cluster_value(record["incident_id"], change["target"], change["field"])
            == "human-edited"
        )
        assert tx.execution("stale-plan") is None


def test_cause_removed_is_separate_from_slo_recovery(client):
    service = client.app.state.incidents
    service.policy = replace(
        service.policy,
        verification={
            **service.policy.verification,
            "stable_baseline_error_rate": 0.01,
        },
    )
    record, action, path = incident_action(client)
    client.post(path + "/approve", json=HUMAN)
    client.post(path + "/execute", json={"idempotency_key": "cause-only"})
    result = client.post(f"/incidents/{record['incident_id']}/verify").json()
    assert result["verification"]["cause_removed"] is True
    assert result["verification"]["symptom_resolved"] is False
    assert result["status"] == "ESCALATED"
    assert (
        client.post(f"/incidents/{record['incident_id']}/close", json=HUMAN).status_code
        == 409
    )
