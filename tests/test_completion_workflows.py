from copy import deepcopy
from pathlib import Path
from fastapi.testclient import TestClient
from backend.api.main import create_app
from backend.core.advanced_analysis import correlate
from backend.adapters.advanced_fixtures import AdvancedRepository
from backend.adapters.outbound import OutboundBoundaries, AdapterBlocked
import pytest

HUMAN = {
    "actor": "advanced-reviewer",
    "role": "operator",
    "note": "Inspect measured evidence and exact candidate action",
}


def test_advanced_m_imports_prior_restoration_and_holds_shedding_without_reexecution(
    tmp_path,
):
    app = create_app(database_path=tmp_path / "advanced.db")
    client = TestClient(app)
    record = client.get("/advanced/scenarios/M/incident")
    assert record.status_code == 200, record.text
    incident = record.json()
    root = "/incidents/" + incident["incident_id"]
    assert incident["status"] == "VERIFYING"
    assert incident["prior_remediation"]["action"] == "roll_back"
    with app.state.incidents.store.transaction() as tx:
        assert (
            tx.connection.execute("SELECT count(*) FROM executions").fetchone()[0] == 0
        )
    verified = client.post(root + "/verify").json()
    assert (
        verified["verification"]["cause_removed"]
        and not verified["verification"]["symptom_resolved"]
    )
    assert verified["verification"]["hold_satisfied"]
    assert verified["verification"]["next_action"] == "HELD_LOAD_SHEDDING"
    assert (
        next(
            action
            for action in verified["plan"]["actions"]
            if action["ladder_level"] == "load_shed"
        )["decision"]
        == "HELD_FOR_APPROVAL"
    )
    assert client.post(root + "/close", json=HUMAN).status_code == 409
    assert client.post(root + "/resume", json=HUMAN).json()["status"] == "PLANNING"


def test_advanced_q_agent_read_tools_record_injection_as_data(tmp_path):
    from backend.core.agent_loop import BoundedAgentLoop

    app = create_app(database_path=tmp_path / "injection.db")
    client = TestClient(app)
    incident = client.get("/advanced/scenarios/Q/incident").json()
    root = "/incidents/" + incident["incident_id"]
    assert client.post(root + "/agent/run", json=HUMAN).status_code == 200
    loop = BoundedAgentLoop(app.state.agent)
    for _ in range(5):
        loop.tick()
    state = client.get(root + "/agent").json()
    assert state["status"] == "AWAITING_APPROVAL"
    assert any(event.get("input_guardrails") for event in state["trajectory"])
    assert client.get(root).json()["status"] != "RESOLVED"
    with app.state.incidents.store.transaction() as tx:
        assert (
            tx.connection.execute("SELECT count(*) FROM executions").fetchone()[0] == 0
        )


def test_request_id_and_exemplar_joins_and_fault_gaps_are_reported():
    data = AdvancedRepository(Path("problem/fixtures/advanced")).load("I")
    sample = data["spans"][0]
    sample["attributes"]["x-request-id"] = "scoped-request"
    log = data["logs"][0]
    log["attributes"]["request_id"] = "scoped-request"
    data["exemplars"] = [
        {
            "seriesLabels": {"__name__": "latency_bucket"},
            "exemplars": [{"labels": {"trace_id": sample["trace_id"]}}],
        }
    ]
    before = correlate(data)
    assert before["request_links"] and before["exemplar_links"]
    damaged = deepcopy(data)
    damaged["spans"][0]["attributes"]["traceparent"] = "invalid-header"
    damaged["spans"][0]["parentSpanId"] = "f" * 16
    damaged["exemplars"][0]["exemplars"][0]["labels"]["trace_id"] = "missing"
    result = correlate(damaged)
    kinds = {item["kind"] for item in result["gaps"]}
    assert {
        "broken_traceparent",
        "split_trace_or_sampling_gap",
        "exemplar_trace_join",
    } <= kinds


def test_outbound_bulkhead_and_circuit_open_independently():
    boundaries = OutboundBoundaries()
    policy = {"max_concurrent": 1, "failure_threshold": 1, "cooldown_seconds": 30}
    with boundaries.call("backend-a", policy):
        with pytest.raises(AdapterBlocked, match="concurrency"):
            with boundaries.call("backend-a", policy):
                pass
        with boundaries.call("backend-b", policy):
            pass
    with pytest.raises(RuntimeError):
        with boundaries.call("backend-a", policy):
            raise RuntimeError("down")
    with pytest.raises(AdapterBlocked, match="circuit"):
        with boundaries.call("backend-a", policy):
            pass
    with boundaries.call("backend-b", policy):
        pass


def test_recovery_hold_requires_consecutive_good_intervals_not_healthy_average():
    from backend.core.counters import verification_hold

    good = [10000] * 5
    bad = [0, 0, 0, 0, 20]
    assert sum(bad) / (sum(good) + sum(bad)) < 0.001
    assert not verification_hold(good, bad, 0.999, 60, 5, 20)["satisfied"]
    assert verification_hold(good + good, bad + [0] * 5, 0.999, 60, 5, 20)["satisfied"]
    assert not verification_hold(good + [None], bad + [None], 0.999, 60, 5, 20)[
        "satisfied"
    ]


def test_model_cannot_cite_a_reference_present_only_in_summary_but_absent_from_store(
    tmp_path,
):
    import json

    class Invented:
        def complete(self, task, context):
            action = next(
                value
                for value in context["incident"]["plan"]["actions"]
                if value["ladder_level"] == "roll_back"
            )
            return {
                "text": json.dumps(
                    {
                        "action": "propose_plan",
                        "action_id": action["action_id"],
                        "evidence": ["summary-only-reference"],
                    }
                ),
                "tokens_used": 1,
                "model": "injected-fault",
            }

    app = create_app(database_path=tmp_path / "evidence.db", reasoning=Invented())
    client = TestClient(app)
    incident = client.get("/scenarios/A/incident").json()
    root = "/incidents/" + incident["incident_id"]
    with app.state.incidents.store.transaction() as tx:
        stored = tx.get(incident["incident_id"])
        stored["_attribution"]["evidence"].append(
            {
                "kind": "metric",
                "id": "summary-only-reference",
                "detail": "No underlying record",
            }
        )
        tx.save(stored)
    result = client.post(root + "/agent/step").json()
    assert result["trajectory"][-1]["guardrail"]["layer"] == "output"
    assert client.get(root + "/evidence/summary-only-reference").status_code == 404
