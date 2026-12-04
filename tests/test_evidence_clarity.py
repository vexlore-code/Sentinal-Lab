from dataclasses import asdict
import pytest
from fastapi.testclient import TestClient
from backend.api.main import create_app
from backend.api.serialize import _change_source
from backend.adapters.simulated_cluster import SimulatedCluster


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("REASONING_ADAPTER", "rules")
    return TestClient(create_app(database_path=tmp_path / "evidence.db"))


def test_original_evidence_returns_all_fields_without_substitution(client):
    fixture = client.app.state.fixture_repository.load("A")
    for kind, record in (("metric", asdict(fixture.metrics[0])), ("log", fixture.log_lines[0]), ("span", fixture.trace_spans[0])):
        response = client.get(f"/scenarios/A/evidence/{record['id']}")
        assert response.status_code == 200
        assert response.json()["record"] == record and response.json()["kind"] == kind
    assert client.get("/scenarios/A/evidence/unknown-record").status_code == 404
    assert client.get("/scenarios/unknown/evidence/unknown-record").status_code == 404


@pytest.mark.parametrize("revision,source", [
    ({"repository": "feature-flags"}, "feature-flag"),
    ({"repository": "kubernetes-audit"}, "kubernetes-api"),
    ({"repository": "infra/mesh", "path": "resource.yaml"}, "gitops"),
    ({"repository": "application"}, "git"),
    ({"source": "k8s_audit"}, "kubernetes-api"),
])
def test_dictionary_change_sources(revision, source):
    assert _change_source(revision) == source


def test_recommendations_explain_cause_without_weakening_guards(client):
    actions = client.get("/scenarios/A/incident").json()["plan"]["actions"]
    rollback = next(a for a in actions if a["ladder_level"] == "roll_back")
    retry = next(a for a in actions if a["ladder_level"] == "retry_with_backoff")
    assert rollback["recommended"] and rollback["decision"] == "HELD_FOR_APPROVAL"
    assert not retry["recommended"] and "Will not fix the cause" in retry["cause_note"]
    refused = client.get("/scenarios/G/incident").json()["plan"]["actions"]
    assert all(not a["recommended"] for a in refused if a["decision"] == "REFUSED")


def test_pir_uses_real_attribution_impact_and_failed_execution_events(client):
    class Failing(SimulatedCluster):
        def apply(self, *args):
            raise RuntimeError("test-only failure")
    state = client.app.state
    state.incidents.remediation = Failing()
    incident = client.get("/scenarios/A/incident").json()
    action = next(a for a in incident["plan"]["actions"] if a["ladder_level"] == "roll_back")
    root = f"/incidents/{incident['incident_id']}"
    decision = {"actor": "operator", "role": "operator", "note": "Reviewed evidence."}
    client.post(f"{root}/actions/{action['action_id']}/approve", json=decision)
    assert client.post(f"{root}/actions/{action['action_id']}/execute", json={"idempotency_key": "failure-review"}).status_code == 503
    response = client.post(root + "/post-incident-review")
    assert response.status_code == 200
    text = response.json()["post_incident_review"]
    assert "1 execution failure(s)" in text
    assert "connection-pool-exhaustion" in text and "4260 / 30000" in text
