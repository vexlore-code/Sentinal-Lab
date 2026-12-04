from dataclasses import replace
import pytest
from fastapi.testclient import TestClient
from backend.api.main import app
from backend.adapters.fixture_loader import FixtureScenarioRepository
from backend.adapters.config_loader import load_slo_config
from backend.adapters.attribution_loader import load_attribution_config
from backend.adapters.recovery_loader import load_recovery_config
from backend.adapters.scenario_analysis import analyze, propose


@pytest.fixture
def client():
    return TestClient(app)


def rollback(body):
    return next(a for a in body["plan"]["actions"] if a["ladder_level"] == "roll_back")


def test_retry_amplification_and_budget(client):
    impact = client.get("/scenarios/D/impact").json()
    assert impact["internal_error_rate"] == pytest.approx(3600 / 32400)
    assert impact["user_visible_error_rate"] == pytest.approx(0.04)
    amp = impact["amplification"]
    assert amp["failed_attempt_rate"] == pytest.approx(1 / 9)
    assert amp["attempts_per_failed_request"] == 3
    assert amp["load_amplification"] == pytest.approx(1.08)
    assert amp["counters"] == {"upstream_rq_total": 32400, "upstream_rq_retry": 2400}
    assert client.get("/scenarios/D/slo").json()["budget"]["observed_failures"] == 1200


def test_scope_and_named_pod(client):
    impact = client.get("/scenarios/E/impact").json()
    assert impact["severity"]["level"] == "SEV-2"
    fixture = FixtureScenarioRepository().load("E")
    assert impact["named_component"] in next(iter(fixture.context["pods"].values()))
    incident = client.get("/scenarios/E/incident").json()
    action = next(
        a for a in incident["plan"]["actions"] if a["ladder_level"] == "quarantine"
    )
    assert action["target"] == f"Pod/{impact['named_component']}"
    assert action["blast_radius_detail"]["replicas"] == 1


def test_a_plan_is_ordered_and_held(client):
    body = client.get("/scenarios/A/incident").json()
    assert rollback(body)["decision"] == "HELD_FOR_APPROVAL"
    assert body["severity"]["level"] == "SEV-1"
    assert body["severity"]["burn_rate"] > body["severity"]["page_threshold"]
    assert [a["ladder_rank"] for a in body["plan"]["actions"]] == list(range(1, 8))
    assert body["plan"]["actions"][0]["ladder_level"] == "retry_with_backoff"
    for action in body["plan"]["actions"]:
        assert action["reversibility_note"] and action["blast_radius"]


def test_f_retains_both_guard_findings(client):
    action = rollback(client.get("/scenarios/F/incident").json())
    assert action["decision"] == "HELD_FOR_APPROVAL"
    findings = {f["guard"]: f for f in action["evidence"]}
    assert findings["human-recency"]["age_minutes"] == 22
    fixture = FixtureScenarioRepository().load("F")
    assert findings["human-recency"]["author"] in fixture.context["human_principals"]
    assert findings["emergency-pattern"]["match"] == "EMERGENCY-"
    assert "EMERGENCY-" in findings["emergency-pattern"]["message"]


def test_g_refuses_owned_target(client):
    body = client.get("/scenarios/G/incident").json()
    action = rollback(body)
    assert action["decision"] == "REFUSED"
    assert action["guard"] == "self-heal-ownership"
    assert "argocd" in action["reason"] and "Git revert PR" in action["reason"]
    assert body["status"] == "ESCALATED"


def test_canary_target_comes_from_context(client):
    fixture = FixtureScenarioRepository().load("B")
    action = rollback(client.get("/scenarios/B/incident").json())
    assert action["target"] == fixture.context["active_canary_routes"][0]["route"]


def test_no_namespace_widening_or_identifier_constants():
    fixture = FixtureScenarioRepository().load("A")
    fake = replace(
        fixture.observations[0], service="off-path-duplicate", outcome="error"
    )
    fixture = replace(fixture, observations=fixture.observations + (fake,))
    slo, attr, impact = analyze(
        fixture, load_slo_config(), load_attribution_config(), load_recovery_config()
    )
    assert all(x["service"] != fake.service for x in impact["affected"])
    assert impact["internal_error_rate"] == pytest.approx(0.142)
    # Renaming evidence identifiers must not affect targets or safety.
    revisions = tuple(
        {**r, "id": "new-" + r["id"], "commit_sha": "new-" + r["commit_sha"]}
        for r in fixture.config_revisions
    )
    incident = propose(
        replace(fixture, config_revisions=revisions),
        load_slo_config(),
        load_attribution_config(),
        load_recovery_config(),
    )
    assert rollback(incident)["decision"] == "HELD_FOR_APPROVAL"
    assert all(
        c["target"] == rollback(incident)["target"]
        for c in rollback(incident)["changes"]
    )


def test_new_gets_preserve_unknown_id_errors(client):
    for suffix in ("impact", "incident"):
        response = client.get(f"/scenarios/UNKNOWN/{suffix}")
        assert response.status_code == 404 and response.json()["error"] == "NOT_FOUND"
