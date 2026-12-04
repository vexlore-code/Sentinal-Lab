"""HTTP API tests for R1/R2 (checkpoint 1)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.api.main import app
from backend.adapters.fixture_loader import FixtureScenarioRepository

FIXTURE_DIR = "problem/fixtures/corrected"


@pytest.fixture(scope="module")
def client():
    return TestClient(app)


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_scenario_list_comes_from_disk(client):
    response = client.get("/scenarios")
    assert response.status_code == 200
    ids = [item["id"] for item in response.json()["scenarios"]]
    assert ids == FixtureScenarioRepository(FIXTURE_DIR).list_scenarios()
    assert set(ids) == set("ABCDEFGH")


def test_scenario_a_slo_numbers(client):
    body = client.get("/scenarios/A/slo").json()
    indicator = body["indicator"]
    assert indicator["errors"] == 4260
    assert indicator["total"] == 30000
    assert indicator["error_rate"] == pytest.approx(0.142, rel=1e-6)
    assert indicator["single_window_burn"] == pytest.approx(142.0, rel=1e-6)
    assert body["long_window_mode"] == "clean prior"
    assert [tier["tier"] for tier in body["tiers"]] == [1, 2, 3, 4]
    assert all(not tier["firing"] for tier in body["tiers"])
    assert body["tiers"][0]["would_page_minutes"] == pytest.approx(2.0)
    assert body["tiers"][0]["page_estimate_text"] == (
        "would page in about 2 more min at the current rate"
    )
    rules = {entry["rule"]: entry for entry in body["exclusions"]}
    assert set(rules) == {"canary-route", "mesh-local-rate-limit", "retried-attempt"}
    assert all(entry["removed"] == 0 for entry in rules.values())
    assert body["budget"]["observed_failures"] == 4260


def test_scenario_a_attribution_names_object_field_and_commit(client):
    body = client.get("/scenarios/A/attribution").json()
    assert body["status"] == "ATTRIBUTED"
    assert body["mechanism"] == "connection-pool-exhaustion"
    cause = body["cause"]
    assert cause["object"] == {"kind": "DestinationRule", "name": "ledger-service"}
    assert cause["field"] == "trafficPolicy.connectionPool.tcp.maxConnections"
    assert (cause["previous_value"], cause["current_value"]) == ("200", "20")
    assert cause["commit"] == "a41f9c2"
    assert cause["author"] and cause["time"]
    assert cause["is_emergency"] is False
    kinds = {ref["kind"] for ref in body["evidence"]}
    assert kinds == {"metric", "log", "span"}
    assert body["ruled_out"]
    assert body["missing_evidence"] == []


def test_scenario_b_is_a_canary(client):
    body = client.get("/scenarios/B/attribution").json()
    assert body["status"] == "ATTRIBUTED"
    assert body["mechanism"] == "canary-route"
    assert "canary" in (body["non_config_cause"]["object"] or "")
    assert "canary" in body["cause"]["object"]["name"]


def test_scenario_h_needs_review_with_missing_evidence(client):
    body = client.get("/scenarios/H/attribution").json()
    assert body["status"] == "NEEDS_REVIEW"
    assert body["cause"] is None
    assert "candidate config change" in body["missing_evidence"]
    assert body["evidence"]


def test_unknown_scenario_returns_api_error_body(client):
    response = client.get("/scenarios/Z/slo")
    assert response.status_code == 404
    body = response.json()
    assert body["error"] == "NOT_FOUND"
    assert "message" in body and "detail" in body
    assert "scenario 'Z'" in body["message"]


def test_config_is_read_only_snapshot(client):
    body = client.get("/config/slo").json()
    assert body["long_window_mode"] == "clean_prior"
    assert body["services"]["payments-api"]["objective"] == 0.999
    assert [item["id"] for item in body["exclusions"]] == [
        "canary-route",
        "mesh-local-rate-limit",
        "retried-attempt",
    ]
    assert [item["factor"] for item in body["burn_rate_ladder"]] == [14.4, 6.0, 3.0, 1.0]
