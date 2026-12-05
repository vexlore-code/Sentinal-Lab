import pytest
from fastapi.testclient import TestClient

from backend.api.main import create_app
from backend.core.counters import deltas, evaluate_pair
from backend.core.config import BurnTier


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    return TestClient(
        create_app(database_path=tmp_path_factory.mktemp("advanced") / "demo.db")
    )


def test_counter_reset_and_gap_never_create_negative_or_invented_samples():
    increments, resets, gaps = deltas([100, 120, 5, 15, None, None, 300, 330])
    assert increments == [None, 20, 5, 10, None, None, None, 30]
    assert resets == [2] and gaps == [4, 5]
    assert sum(v for v in increments if v is not None) == 65


def test_occurrences_and_timeslices_are_different_and_no_data_blocks_paging():
    ladder = [BurnTier(1, "2m", "1m", 1)]
    occurrence = evaluate_pair(
        [999, 0], [0, 1], 0.99, ladder, 60, 1, method="occurrences"
    )
    slices = evaluate_pair([999, 0], [0, 1], 0.99, ladder, 60, 1, method="timeslices")
    assert occurrence["observed"]["error_rate"] == 0.001
    assert slices["observed"]["error_rate"] == 0.5
    gap = evaluate_pair([100, None], [10, None], 0.99, ladder, 60, 1)
    assert gap["alerts"]["NoData"] and not gap["alerts"]["SLOBurn"]


def test_advanced_slo_exposes_merchant_outage_reset_gap_and_low_traffic(client):
    body = client.get("/advanced/scenarios/I/slo").json()
    assert body["window"]["points"] == 4320
    assert any(q["counter_resets"] for q in body["data_quality"])
    assert any(q["scrape_gaps"] for q in body["data_quality"])
    assert any(m["recent"]["error_rate"] == 1.0 for m in body["merchants"].values())
    assert any(r["recent"]["low_traffic"] for r in body["routes"].values())
    assert len(body["availability"]["tiers"]) == 4
    assert client.get("/advanced/scenarios/I/slo?end=3922").json()["availability"][
        "alerts"
    ]["NoData"]
    assert (
        client.get("/advanced/scenarios/I/slo?method=timeslices").json()[
            "availability"
        ]["method"]
        == "timeslices"
    )


def test_advanced_scope_and_semconv_normalization(client):
    items = client.get("/advanced/scenarios").json()["scenarios"]
    assert len(items) == 19
    for sid in ["I", "J", "K", "L", "M", "N", "O", "P", "Q", "http2", "stats-missing"]:
        response = client.get(f"/advanced/scenarios/{sid}/analysis")
        assert response.status_code == 200, (sid, response.text)
    assert client.get("/advanced/scenarios/unknown/analysis").status_code == 404
    assert client.get("/advanced/scenarios/I/slo?end=9000").status_code == 422
    assert client.get("/advanced/scenarios/I/slo?method=wrong").status_code == 422


def test_h2_discriminator_missing_stats_and_injection_are_honest(client):
    h2 = client.get("/advanced/scenarios/http2/attribution").json()
    assert h2["cause"]["field"].endswith("http2MaxRequests")
    missing = client.get("/advanced/scenarios/stats-missing/attribution").json()
    assert missing["status"] == "NEEDS_REVIEW"
    assert any("pending_overflow" in gap for gap in missing["missing_evidence"])
    injection = client.get("/advanced/scenarios/Q/attribution").json()
    assert injection["input_guardrails"]
    assert injection["cause"]["field"].endswith("maxConnections")
    assert all(
        f["decision"] == "TREATED_AS_DATA" for f in injection["input_guardrails"]
    )


def test_upstream_db_and_blind_spot_do_not_blame_mesh(client):
    upstream = client.get("/advanced/scenarios/L/attribution").json()
    assert upstream["cause"]["mesh_exonerated"]
    assert "db pool" in upstream["cause"]["detail"]
    blind = client.get("/advanced/scenarios/P/attribution").json()
    assert blind["status"] == "NEEDS_REVIEW" and blind["cause"] is None
    assert "Trace evidence unavailable" in blind["missing_evidence"]


def test_m_verification_separates_restored_cause_from_failed_symptom(client):
    body = client.get("/advanced/scenarios/M/analysis").json()["verification"]
    assert body["cause_removed"] and not body["symptom_resolved"]
    assert body["hold_satisfied"] and body["next_action"] == "HELD_LOAD_SHEDDING"


def test_variant_controller_windows_and_flux_regression_are_visible(client):
    denied = client.get("/advanced/scenarios/gitops-sync-window/attribution").json()[
        "controllers"
    ][0]
    assert denied["sync_denied"] and not denied["out_of_band_write_refused"]
    flux = client.get("/advanced/scenarios/gitops-flux-slow/attribution").json()[
        "controllers"
    ][0]
    assert flux["out_of_band_write_refused"] and flux["regression_interval"] == "10m"
    assert client.get("/advanced/scenarios/I/export").status_code == 200


def test_restoring_change_does_not_outrank_original_cause(client):
    result = client.get("/advanced/scenarios/M/attribution").json()
    assert result["cause"]["direction"] == "worsening"
    assert float(result["cause"]["current"]) < float(result["cause"]["previous"])
    restored = [
        event
        for event in result["ranked_candidates"]
        if event["direction"] == "restoring_or_unchanged"
    ]
    assert restored and all(event["score"] == 0 for event in restored)


def test_export_scopes_scenario_excludes_duplicate_dimensions_and_projects_caller_failures(
    client,
):
    import yaml

    response = client.get("/advanced/scenarios/I/export")
    rules = yaml.safe_load(response.text)["groups"][0]["rules"]
    expression = rules[0]["expr"]
    assert (
        'scenario_id="I"' in expression
        and 'pod=""' in expression
        and 'route=""' in expression
    )
    assert 'source_workload="payments-api"' in expression
    assert ">= 20" in expression


def test_gray_failure_breaches_latency_objective_and_partial_ejection_is_distinct(
    client,
):
    gray = client.get("/advanced/scenarios/N/slo").json()
    assert not gray["availability"]["alerts"]["ObjectiveBreach"]
    assert any(value["alerts"]["ObjectiveBreach"] for value in gray["latency"].values())
    partial = client.get("/advanced/scenarios/outlier-partial/attribution").json()
    assert partial["mechanism"] == "partial-outlier-ejection"
    assert partial["cause"]["field"].endswith("consecutive5xxErrors")
    assert partial["incident_group"]["root_service"] == "ledger-service"


def test_latency_leads_caller_failures_without_future_leak_at_historical_cursor(client):
    full = client.get("/advanced/scenarios/latency-queueing/slo").json()
    route = next(iter(full["latency_onsets"]))
    onset = full["latency_onsets"][route]
    assert onset["latency_lead_minutes"] == 10
    cursor = onset["first_sustained_latency_sample"] + 5
    early = client.get(f"/advanced/scenarios/latency-queueing/slo?end={cursor}").json()
    assert early["latency_onsets"][route]["first_caller_failure_sample"] is None
    assert early["latency"][route]["alerts"]["ObjectiveBreach"]
    assert not early["availability"]["alerts"]["ObjectiveBreach"]
