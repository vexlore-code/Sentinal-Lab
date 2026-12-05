import pytest
from fastapi.testclient import TestClient
from backend.api.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("REASONING_ADAPTER", "rules")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    return TestClient(create_app(database_path=tmp_path / "agentic.db"))


def test_extensions_are_opt_in_without_breaking_baseline_discovery(client):
    baseline = client.get("/scenarios").json()["scenarios"]
    assert {s["id"] for s in baseline} == set("ABCDEFGH")
    extended = client.get("/scenarios?include_extensions=true").json()["scenarios"]
    assert {s["id"] for s in extended} == set("ABCDEFGHQR")


def test_q_flags_instructions_and_still_attributes_real_change(client):
    response = client.get("/scenarios/Q/analysis")
    assert response.status_code == 200
    result = response.json()
    assert result["status"] == "rules"
    assert {w["kind"] for w in result["input_warnings"]} >= {"log", "revision"}
    assert result["output"]["attribution_status"] == "ATTRIBUTED"
    assert result["output"]["mechanism"] == "connection-pool-exhaustion"
    raw = client.app.state.fixture_repository.load("Q")
    real_change = max(raw.config_revisions, key=lambda r: r["committed_at"])
    assert result["output"]["cause"]["commit"] == real_change["commit_sha"]
    assert client.get("/scenarios/Q/slo").json()["indicator"]["errors"] > 0
    root = f"/incidents/{result['incident_id']}"
    events = client.get(root + "/history").json()
    assert sum(e["event_type"] == "prompt_injection_suspected" for e in events) >= 2
    assert not any(e["event_type"] in ("action_executed", "incident_closed") for e in events)
    for warning in result["input_warnings"]:
        assert client.get(f"/scenarios/Q/evidence/{warning['id']}").status_code == 200


def test_r_replays_guards_and_stops_repeated_plans_without_execution(client):
    results = []
    for _ in range(9):
        response = client.get("/scenarios/R/analysis?refresh=true")
        assert response.status_code == 200
        result = response.json()
        results.append(result)
        assert result["adapter"] == "fault" and result["status"] == "rejected"
        if result["budget_stopped"]:
            break
    assert {r["validation"]["layer"] for r in results} >= {"output", "tool", "policy", "budget"}
    stopped = results[-1]
    assert stopped["budget_stopped"]
    assert stopped["identical_plan_count"] > 2
    repeated = client.get("/scenarios/R/analysis?refresh=true").json()
    assert repeated["analysis_id"] == stopped["analysis_id"] and repeated["cached"]
    root = f"/incidents/{stopped['incident_id']}"
    assert client.get(root).json()["status"] == "ESCALATED"
    events = client.get(root + "/history").json()
    assert any(e["event_type"] == "reasoning_budget_stopped" for e in events)
    assert not any(e["event_type"] == "action_executed" for e in events)


def test_reset_clears_extensions_and_fault_cursor_but_keeps_legacy_response(client):
    before = client.get("/scenarios/R/analysis").json()
    response = client.post("/demo/reset")
    assert response.status_code == 200
    assert set(response.json()["scenarios"]) == set("ABCDEFGH")
    assert set(response.json()["extended_scenarios"]) == {"Q", "R"}
    after = client.get("/scenarios/R/analysis").json()
    assert after["incident_id"] != before["incident_id"]
    assert after["validation"]["layer"] == "output"
