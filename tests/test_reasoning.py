"""No-network advisory contracts, safe fallback, persistence and provider isolation."""

import asyncio
import json
import pytest
from fastapi.testclient import TestClient
from backend.api.main import create_app
from backend.core.ports import ReasoningReply
from backend.adapters.reasoning_input import analysis_bundle
from backend.adapters.reasoning_validation import validate_output, OutputRejected
from backend.adapters.rules_reasoning import analysis_output


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("REASONING_ADAPTER", "rules")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    return TestClient(create_app(database_path=tmp_path / "reasoning.db"))


def bundle_for(client, sid="A"):
    incident = client.get(f"/scenarios/{sid}/incident").json()
    state = client.app.state
    with state.incidents.store.transaction() as tx:
        raw = state.incidents._get(tx, incident["incident_id"])
    return analysis_bundle(state.fixture_repository.load(sid), raw, state.incidents.policy)


def test_rules_analysis_is_real_evidence_cached_and_persistent(client):
    result = client.get("/scenarios/A/analysis").json()
    assert result["status"] == "rules" and result["validation"]["valid"] is True
    assert len(result["input_digest"]) == 64
    assert result["output"]["cause"]["object"]["kind"] == "DestinationRule"
    assert result["output"]["cited_evidence_ids"]
    repeated = client.get("/scenarios/A/analysis").json()
    assert repeated["analysis_id"] == result["analysis_id"] and repeated["cached"]
    history = client.get(f"/incidents/{result['incident_id']}/history").json()
    assert sum(e["event_type"] == "analysis_recorded" for e in history) == 1
    restarted = TestClient(create_app(database_path=client.app.state.incidents.store.path))
    assert restarted.get(f"/incidents/{result['incident_id']}/trajectory").json()["steps"][0]["analysis_id"] == result["analysis_id"]


def test_emergency_intent_is_supporting_context_only(client):
    before = client.get("/scenarios/F/incident").json()
    output = client.get("/scenarios/F/analysis").json()["output"]
    assert output["change_intent"] == "deliberate_mitigation"
    assert output["policy_recommendation"] == "hold_for_review"
    assert client.get(f"/incidents/{before['incident_id']}").json() == before


@pytest.mark.parametrize("mutation", ["evidence", "object", "field", "commit", "mechanism", "owner", "autonomy", "tool"])
def test_output_guardrails_reject_unsupported_claims(client, mutation):
    bundle = bundle_for(client)
    result = analysis_output(bundle)
    if mutation == "evidence": result["cited_evidence_ids"].append("not-in-the-input")
    elif mutation == "object": result["cause"]["object"]["name"] = "invented-object"
    elif mutation == "field": result["cause"]["field"] = "invented.field"
    elif mutation == "commit": result["cause"]["commit"] = "invented-commit"
    elif mutation == "mechanism": result["mechanism"] = "unsupported-mechanism"
    elif mutation == "owner": result["owner_assessment"]["caller"] = "invented-caller"
    elif mutation == "autonomy": result["autonomy_level"] = "L3"
    else: result["action"] = "raw-shell"
    with pytest.raises(OutputRejected):
        validate_output(json.dumps(result), bundle)


def test_fault_switch_rejects_and_preserves_observations(client):
    original = client.get("/scenarios/A/slo").json()
    assert client.post("/agent/settings", json={"adapter": "fault"}).json()["adapter"] == "fault"
    result = client.get("/scenarios/A/analysis").json()
    assert result["status"] == "rejected" and result["used_adapter"] == "rules"
    assert result["requires_manual_review"] and result["validation"]["reason"]
    assert client.get("/scenarios/A/slo").json() == original
    events = client.get(f"/incidents/{result['incident_id']}/history").json()
    assert events[-1]["after"]["validation"]["valid"] is False
    assert client.post("/agent/settings", json={"adapter": "rules"}).status_code == 200
    assert client.get("/scenarios/A/analysis").json()["status"] == "rules"


def test_missing_provider_key_falls_back_without_network(client):
    client.post("/agent/settings", json={"adapter": "claude"})
    result = client.get("/scenarios/A/analysis").json()
    assert result["status"] == "unavailable" and result["used_adapter"] == "rules"
    assert result["tokens_used"] == 0


def test_provider_timeout_does_not_block_the_event_loop(client):
    runtime = client.app.state.reasoning
    bundle_for(client)
    incident = client.get("/scenarios/A/incident").json()
    runtime.update_settings({"adapter": "local"})
    runtime.timeout = .03

    class Slow:
        async def generate(self, bundle, task):
            await asyncio.sleep(.5)
            return ReasoningReply("{}", "offline-stub")

    runtime.adapters["local"] = Slow()

    async def check():
        ticks = []
        async def probe():
            await asyncio.sleep(.005)
            ticks.append("responsive")
        result, _ = await asyncio.gather(runtime.run(client.app.state.fixture_repository.load("A"), incident["incident_id"]), probe())
        assert ticks and result["status"] == "unavailable"
        assert result["duration_ms"] < 300
    asyncio.run(check())
