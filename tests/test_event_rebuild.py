import sqlite3
import pytest
from fastapi.testclient import TestClient
from backend.api.main import create_app
from backend.adapters.sqlite_store import SQLiteStore
from backend.worker import Worker

HUMAN = {
    "actor": "reviewer",
    "role": "operator",
    "note": "Review exact simulator command",
}


def test_event_stream_rebuilds_state_trajectory_outbox_effects_and_notifications(
    tmp_path,
):
    path = tmp_path / "original.db"
    app = create_app(database_path=path)
    client = TestClient(app)
    incident = client.get("/scenarios/A/incident").json()
    root = "/incidents/" + incident["incident_id"]
    client.post(root + "/agent/step")
    action = next(
        a for a in incident["plan"]["actions"] if a["ladder_level"] == "roll_back"
    )
    route = root + "/actions/" + action["action_id"]
    client.post(route + "/approve", json=HUMAN)
    job = client.post(
        route + "/enqueue", json={"idempotency_key": "rebuild-effect"}
    ).json()
    worker = Worker(app.state.incidents, "rebuild-worker", 1)
    assert worker.once() == "DONE"
    for _ in range(4):
        worker.once()
    expected = client.get(root).json()
    trajectory = client.get(root + "/agent").json()["trajectory"]
    store = app.state.incidents.store
    events = store.event_stream()
    assert {
        "incidents",
        "agent_runs",
        "agent_trajectory",
        "outbox",
        "executions",
        "notifications",
    } <= {e["table"] for e in events}
    report = store.rebuild(tmp_path / "restored.db")
    assert report["events"] == len(events)
    restarted = TestClient(create_app(database_path=tmp_path / "restored.db"))
    assert restarted.get(root).json() == expected
    assert restarted.get(root + "/agent").json()["trajectory"] == trajectory
    assert restarted.get("/jobs/" + job["job_id"]).json()["state"] == "DONE"
    assert (
        restarted.post(
            route + "/execute", json={"idempotency_key": "rebuild-effect"}
        ).json()["result"]
        == "replayed"
    )
    with sqlite3.connect(tmp_path / "restored.db") as conn:
        assert conn.execute("SELECT count(*) FROM executions").fetchone()[0] == 1
        assert conn.execute("SELECT count(*) FROM notifications").fetchone()[0] > 0
        assert all(
            row[0] == 1
            for row in conn.execute("SELECT mutations FROM simulated_cluster")
        )
    with pytest.raises(FileExistsError):
        store.rebuild(path)


def test_aborted_mutations_do_not_enter_event_stream_and_old_store_migrates_once(
    tmp_path,
):
    store = SQLiteStore(tmp_path / "events.db")
    start = len(store.event_stream())
    with pytest.raises(RuntimeError):
        with store.transaction() as tx:
            tx.set_setting("rolled-back", True)
            raise RuntimeError("abort")
    assert len(store.event_stream()) == start
    with store.transaction() as tx:
        tx.set_setting("persisted", True)
    count = len(store.event_stream())
    SQLiteStore(tmp_path / "events.db")
    assert len(store.event_stream()) == count
    store.rebuild(
        tmp_path / "early.db", through=store.event_stream()[-1]["sequence"] - 1
    )
    with SQLiteStore(tmp_path / "early.db").transaction() as tx:
        assert tx.setting("persisted") is None
