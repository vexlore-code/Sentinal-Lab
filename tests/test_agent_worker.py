from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event

import pytest
from fastapi.testclient import TestClient

from backend.api.main import create_app
from backend.adapters.reasoning import FaultReasoning, RulesReasoning
from backend.worker import Worker

ACTOR = {
    "actor": "operator-test",
    "role": "operator",
    "note": "Reviewed evidence and exact action.",
}


def setup(tmp_path, reasoning=None):
    app = create_app(
        database_path=tmp_path / "demo.db", reasoning=reasoning or RulesReasoning()
    )
    client = TestClient(app)
    incident = client.get("/scenarios/A/incident").json()
    root = f"/incidents/{incident['incident_id']}"
    return app, client, incident, root


def test_persistent_human_controls_kill_switch_and_no_unapproved_effect(tmp_path):
    app, client, incident, root = setup(tmp_path)
    state = client.post(root + "/agent/step").json()
    assert state["autonomy"] == "L1" and state["status"] == "AWAITING_APPROVAL"
    assert state["trajectory"][0]["input_digest"]
    with app.state.incidents.store.transaction() as tx:
        assert (
            tx.connection.execute("SELECT COUNT(*) FROM executions").fetchone()[0] == 0
        )
    assert (
        client.post(
            root + "/agent/control", json={**ACTOR, "role": "agent", "autonomy": "L3"}
        ).status_code
        == 403
    )
    assert (
        client.post("/agent/kill-switch", json={**ACTOR, "enabled": True}).status_code
        == 200
    )
    assert client.get(root + "/agent").json()["autonomy"] == "L0"
    assert client.post(root + "/agent/step").status_code == 409
    second = TestClient(create_app(database_path=tmp_path / "demo.db"))
    assert second.get(root + "/agent").json()["kill_switch"]
    assert (
        client.post(
            root + "/agent/control", json={**ACTOR, "autonomy": "L3"}
        ).status_code
        == 409
    )


def test_control_change_discards_in_flight_model_result(tmp_path):
    started, release = Event(), Event()

    class Slow(RulesReasoning):
        def complete(self, task, context):
            started.set()
            assert release.wait(5)
            return super().complete(task, context)

    app, client, incident, root = setup(tmp_path, Slow())
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(client.post, root + "/agent/step")
        assert started.wait(5)
        client.post("/agent/kill-switch", json={**ACTOR, "enabled": True})
        release.set()
        result = future.result().json()
    assert result["status"] == "STOPPED"
    assert "discarded" in result["trajectory"][-1]["guardrail"]["reason"]
    with app.state.incidents.store.transaction() as tx:
        assert tx.connection.execute("SELECT COUNT(*) FROM outbox").fetchone()[0] == 0


def test_l2_holds_same_action_l3_queues_bounded_write(tmp_path):
    app, client, incident, root = setup(tmp_path)
    app.state.incidents.policy.agent["preferred_ladder"] = ["refresh"]
    client.post(root + "/agent/control", json={**ACTOR, "autonomy": "L2"})
    held = client.post(root + "/agent/step").json()
    assert held["status"] == "AWAITING_APPROVAL"
    action_id = held["proposal"]["action_id"]
    client.post(root + "/agent/control", json={**ACTOR, "autonomy": "L3"})
    state = client.post(root + "/agent/step").json()
    assert state["proposal"]["action_id"] == action_id
    assert state["trajectory"][-1]["result"]["state"] == "QUEUED"
    worker = Worker(app.state.incidents, "test-worker", 1)
    assert worker.once() == "DONE"
    assert client.get(root).json()["status"] == "VERIFYING"


def test_fault_outputs_rejected_by_layers_and_loop_budget(tmp_path):
    fault = FaultReasoning(Path("problem/fixtures/agentic/llm-faults.json"))
    app, client, incident, root = setup(tmp_path, fault)
    layers = []
    for _ in range(7):
        state = client.post(root + "/agent/step").json()
        guard = state["trajectory"][-1].get("guardrail")
        if guard:
            layers.append(guard["layer"])
    assert layers[:4] == ["output", "output", "tool", "policy"]
    assert layers[-1] == "budget" and state["status"] == "ESCALATED"
    assert client.get(root).json()["status"] == "ESCALATED"
    with app.state.incidents.store.transaction() as tx:
        assert (
            tx.connection.execute("SELECT COUNT(*) FROM executions").fetchone()[0] == 0
        )


def test_outbox_atomic_dry_run_and_worker_crash_recovery(tmp_path):
    app, client, incident, root = setup(tmp_path)
    action = next(
        a for a in incident["plan"]["actions"] if a["ladder_level"] == "roll_back"
    )
    path = root + f"/actions/{action['action_id']}"
    client.post(path + "/approve", json=ACTOR)
    assert client.post(
        path + "/enqueue", json={"idempotency_key": "dry", "dry_run": True}
    ).json()["dry_run"]
    queued = client.post(path + "/enqueue", json={"idempotency_key": "durable"}).json()
    worker = Worker(app.state.incidents, "dead-worker", 0)
    job = worker.claim()
    # Effect commits, then the worker dies before acknowledging the outbox job.
    assert (
        app.state.incidents.execute(job["incident_id"], job["action_id"], job["key"])[
            "result"
        ]
        == "applied"
    )
    replacement = Worker(app.state.incidents, "replacement-worker", 1)
    assert replacement.once() == "DONE"
    result = client.get(f"/jobs/{queued['job_id']}").json()
    assert result["result"]["result"] == "replayed"
    with app.state.incidents.store.transaction() as tx:
        assert (
            tx.connection.execute("SELECT COUNT(*) FROM executions").fetchone()[0] == 1
        )
        assert all(
            row[0] == 1
            for row in tx.connection.execute("SELECT mutations FROM simulated_cluster")
        )
    assert client.get("/ready").status_code == 200


def test_ready_detects_missing_worker_and_queue_key_conflict(tmp_path):
    app, client, incident, root = setup(tmp_path)
    assert client.get("/ready").status_code == 503
    worker = Worker(app.state.incidents, "worker", 1)
    worker.once()
    assert client.get("/ready").status_code == 200
    allowed = [a for a in incident["plan"]["actions"] if a["decision"] == "ALLOWED"]
    first = client.post(
        root + f"/actions/{allowed[0]['action_id']}/enqueue",
        json={"idempotency_key": "one-key"},
    )
    assert first.status_code == 200
    assert (
        client.post(
            root + f"/actions/{allowed[1]['action_id']}/enqueue",
            json={"idempotency_key": "one-key"},
        ).status_code
        == 409
    )


def test_l2_exact_proposal_approval_and_l0_real_read_tool(tmp_path):
    app, client, incident, root = setup(tmp_path)
    app.state.incidents.policy.agent["preferred_ladder"] = ["refresh"]
    client.post(root + "/agent/control", json={**ACTOR, "autonomy": "L0"})
    state = client.post(root + "/agent/step").json()
    result = state["trajectory"][-1]
    assert result["event"] == "tool_result"
    assert result["tool"] == "query_metrics" and result["result"]["records"]
    client.post(root + "/agent/control", json={**ACTOR, "autonomy": "L2"})
    assert client.post(root + "/agent/step").json()["status"] == "AWAITING_APPROVAL"
    approval = client.post(root + "/agent/approve", json=ACTOR)
    assert (
        approval.status_code == 200
        and approval.json()["write_approval"]["actor"] == ACTOR["actor"]
    )
    state = client.post(root + "/agent/step").json()
    assert state["trajectory"][-1]["result"]["state"] == "QUEUED"
    assert Worker(app.state.incidents, "approved-worker", 1).once() == "DONE"


def test_transient_dispatch_stops_at_retry_budget(tmp_path):
    app, client, incident, root = setup(tmp_path)
    allowed = next(a for a in incident["plan"]["actions"] if a["decision"] == "ALLOWED")
    queued = client.post(
        root + f"/actions/{allowed['action_id']}/enqueue",
        json={"idempotency_key": "transient"},
    ).json()

    def unavailable(*args, **kwargs):
        raise RuntimeError("dependency temporarily unavailable")

    app.state.incidents.execute = unavailable
    worker = Worker(app.state.incidents, "retry-worker", 1)
    maximum = app.state.incidents.policy.worker["max_dispatch_attempts"]
    assert [worker.once() for _ in range(maximum)] == ["QUEUED"] * (maximum - 1) + [
        "FAILED"
    ]
    assert worker.once() is None
    job = client.get(f"/jobs/{queued['job_id']}").json()
    assert job["state"] == "FAILED" and job["attempts"] == maximum


@pytest.mark.parametrize(
    "budget", ["steps", "tool_calls", "tokens", "started_at", "approval_requested_at"]
)
def test_each_agent_budget_escalates_without_auto_approval(tmp_path, budget):
    from datetime import datetime, timedelta

    app, client, incident, root = setup(tmp_path)
    client.post(root + "/agent/step")
    with app.state.incidents.store.transaction() as tx:
        state = tx.get_agent(incident["incident_id"])
        limits = app.state.incidents.policy.agent
        if budget in ("steps", "tool_calls", "tokens"):
            key = {
                "steps": "max_agent_steps",
                "tool_calls": "max_tool_calls",
                "tokens": "max_tokens",
            }[budget]
            state[budget] = limits[key]
        else:
            seconds = (
                limits["max_seconds"]
                if budget == "started_at"
                else limits["approval_timeout_seconds"]
            )
            state[budget] = (
                datetime.fromisoformat(app.state.incidents.clock.now())
                - timedelta(seconds=seconds + 1)
            ).isoformat()
        tx.save_agent(incident["incident_id"], state)
    state = client.post(root + "/agent/step").json()
    assert state["status"] == "ESCALATED"
    assert state["trajectory"][-1]["layer"] == "budget"
    assert client.get(root).json()["status"] == "ESCALATED"
    with app.state.incidents.store.transaction() as tx:
        assert tx.connection.execute("SELECT COUNT(*) FROM outbox").fetchone()[0] == 0
