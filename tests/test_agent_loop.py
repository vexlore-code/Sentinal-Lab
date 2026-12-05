from fastapi.testclient import TestClient
from backend.api.main import create_app
from backend.core.agent_loop import BoundedAgentLoop
from backend.worker import Worker

HUMAN = {
    "actor": "loop-reviewer",
    "role": "operator",
    "note": "Run bounded simulator workflow with exact approval",
}


def test_loop_observes_waits_executes_once_reflects_and_leaves_human_closure(tmp_path):
    app = create_app(database_path=tmp_path / "loop.db")
    client = TestClient(app)
    incident = client.get("/scenarios/A/incident").json()
    root = "/incidents/" + incident["incident_id"]
    client.post(root + "/agent/control", json={**HUMAN, "autonomy": "L2"})
    response = client.post(root + "/agent/run", json=HUMAN)
    assert response.status_code == 200, response.text
    loop = BoundedAgentLoop(app.state.agent)
    worker = Worker(app.state.incidents, "loop-worker", 1, loop)
    for _ in range(8):
        worker.once()
    state = client.get(root + "/agent").json()
    assert state["status"] == "AWAITING_APPROVAL"
    assert [
        event["tool"]
        for event in state["trajectory"]
        if event["event"] == "tool_result"
    ][:4] == app.state.incidents.policy.agent["loop_read_tools"]
    action_id = state["proposal"]["action_id"]
    assert (
        client.post(root + "/actions/" + action_id + "/approve", json=HUMAN).status_code
        == 200
    )
    assert client.post(root + "/agent/approve", json=HUMAN).status_code == 200
    for _ in range(6):
        worker.once()
    state = client.get(root + "/agent").json()
    assert state["status"] == "AWAITING_CLOSURE" and not state["loop_enabled"]
    assert client.get(root).json()["verification"]["symptom_resolved"]
    assert client.get(root).json()["status"] == "VERIFYING"
    with app.state.incidents.store.transaction() as tx:
        assert (
            tx.connection.execute("SELECT count(*) FROM executions").fetchone()[0] == 1
        )
    assert client.post(root + "/close", json=HUMAN).json()["status"] == "RESOLVED"
    replay = client.get(root + "/agent/replay?through=2").json()
    assert len(replay["steps"]) == 2 and replay["effects_replayed"] is False


def test_kill_halts_enabled_loop_before_any_action(tmp_path):
    app = create_app(database_path=tmp_path / "kill.db")
    client = TestClient(app)
    incident = client.get("/scenarios/A/incident").json()
    root = "/incidents/" + incident["incident_id"]
    client.post(root + "/agent/run", json=HUMAN)
    client.post("/agent/kill-switch", json={**HUMAN, "enabled": True})
    assert BoundedAgentLoop(app.state.agent).tick() is None
    with app.state.incidents.store.transaction() as tx:
        assert tx.connection.execute("SELECT count(*) FROM outbox").fetchone()[0] == 0
