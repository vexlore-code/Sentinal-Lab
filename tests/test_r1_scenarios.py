"""R1 acceptance: compare every scenario's indicator and burn rate with the
Section 13 / Section 17 corrected values in tests/acceptance/cases-part1.json.

Only values are compared. Record IDs belong to the fixtures and the judges can
rename them.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from backend.adapters.config_loader import load_slo_config
from backend.adapters.fixture_loader import FixtureScenarioRepository
from backend.core.sli import evaluate_service

REPO_ROOT = Path(__file__).resolve().parents[1]
CASES_PATH = REPO_ROOT / "problem/tests/acceptance/cases-part1.json"
FIXTURE_DIR = REPO_ROOT / "problem/fixtures/corrected"
CONFIG_PATH = REPO_ROOT / "config/slo.yaml"

CASES = json.loads(CASES_PATH.read_text(encoding="utf-8"))
CASES_BY_ID = {case["id"]: case for case in CASES["cases"]}
SCENARIO_IDS = list(CASES_BY_ID)


@pytest.fixture(scope="module")
def config():
    return load_slo_config(CONFIG_PATH)


@pytest.fixture(scope="module")
def repo():
    return FixtureScenarioRepository(FIXTURE_DIR)


def _evaluate(config, repo, scenario_id):
    fixture = repo.load(scenario_id)
    service = config.services["payments-api"]
    seconds = _window_seconds(fixture)
    return fixture, evaluate_service(
        service,
        fixture.observations,
        requests_per_second=fixture.requests_per_second,
        observed_seconds=seconds,
    )


def _window_seconds(fixture) -> float:
    from datetime import datetime

    start = datetime.fromisoformat(fixture.window_start)
    end = datetime.fromisoformat(fixture.window_end)
    return (end - start).total_seconds()


def _expected_corrected(case: dict) -> dict:
    """Section 17 reading. A block present under 'corrected' replaces the part-1
    block wholesale; keys it does not restate are superseded, not inherited."""
    merged = {
        "requests": case.get("requests"),
        "excluded": dict(case.get("excluded") or {}),
        "user_visible": dict(case.get("user_visible") or {}),
    }
    for key in ("excluded", "user_visible"):
        if key in (case.get("corrected") or {}):
            merged[key] = dict(case["corrected"][key])
    return merged


@pytest.mark.parametrize("scenario_id", SCENARIO_IDS)
def test_raw_request_count(config, repo, scenario_id):
    case = CASES_BY_ID[scenario_id]
    fixture, _ = _evaluate(config, repo, scenario_id)
    if case.get("requests") is not None:
        assert len(fixture.observations) == case["requests"]


@pytest.mark.parametrize("scenario_id", SCENARIO_IDS)
def test_exclusion_counts(config, repo, scenario_id):
    case = CASES_BY_ID[scenario_id]
    expected = _expected_corrected(case)["excluded"]
    _, result = _evaluate(config, repo, scenario_id)
    for rule_id, count in expected.items():
        assert result.sli.excluded_count(rule_id) == count, (
            f"{scenario_id}: rule {rule_id}"
        )


@pytest.mark.parametrize("scenario_id", SCENARIO_IDS)
def test_user_visible_totals_and_error_rate(config, repo, scenario_id):
    case = CASES_BY_ID[scenario_id]
    expected = _expected_corrected(case)["user_visible"]
    _, result = _evaluate(config, repo, scenario_id)
    if "errors" in expected:
        assert result.sli.errors == expected["errors"]
    if "total" in expected:
        assert result.sli.total == expected["total"]
    if "error_rate" in expected:
        assert result.sli.error_rate == pytest.approx(expected["error_rate"], rel=0.01)
    assert 0.0 <= result.sli.error_rate <= 1.0


@pytest.mark.parametrize("scenario_id", SCENARIO_IDS)
def test_single_window_burn_rate(config, repo, scenario_id):
    case = CASES_BY_ID[scenario_id]
    expected = _expected_corrected(case)["user_visible"].get("burn_rate")
    if expected is None:
        pytest.skip(f"{scenario_id} has no corrected burn rate")
    _, result = _evaluate(config, repo, scenario_id)
    assert result.single_window_burn == pytest.approx(expected, rel=0.02)


def test_scenario_a_one_hour_burn_uses_clean_prior(config, repo):
    """Section 17 item 5: 5-minute fixture, 1h burn = 142 * 5/60 = 11.8x."""
    _, result = _evaluate(config, repo, "A")
    tier1 = result.tiers[0]
    assert tier1.long_window == "1h"
    assert tier1.long_burn == pytest.approx(11.83, rel=0.01)
    assert tier1.short_burn == pytest.approx(142.0, rel=0.01)
    assert tier1.firing is False
    assert "clean prior" in result.long_window_assumption


def test_scenario_a_fires_every_tier_when_prior_is_not_clean(config, repo):
    fixture = repo.load("A")
    service = config.services["payments-api"]
    result = evaluate_service(
        service,
        fixture.observations,
        requests_per_second=fixture.requests_per_second,
        observed_seconds=_window_seconds(fixture),
        clean_prior=False,
    )
    assert all(tier.firing for tier in result.tiers)


def test_scenario_b_without_canary_rule(config, repo):
    """R1 requires the indicator recomputed without each exclusion."""
    _, result = _evaluate(config, repo, "B")
    impact = result.sli.without_rule["canary-route"]
    assert impact.total == 30000
    assert impact.errors == 4260
    assert impact.error_rate == pytest.approx(0.142, rel=0.01)


def test_scenario_c_reports_each_rule_separately(config, repo):
    _, result = _evaluate(config, repo, "C")
    assert result.sli.excluded_count("mesh-local-rate-limit") == 9000
    assert result.sli.excluded_count("canary-route") == 0
    assert result.sli.without_rule["mesh-local-rate-limit"].errors == 9105


def test_error_budget_charged_on_user_visible_failures(config, repo):
    """Scenario D: budget on 1200 user-visible failures, not 3600 attempts."""
    _, result = _evaluate(config, repo, "D")
    budget = result.budget
    assert budget.observed_failures == 1200
    assert budget.allowed_failures == pytest.approx(0.001 * 100 * 30 * 86400)
    assert budget.consumed_fraction == pytest.approx(1200 / budget.allowed_failures)


def test_ladder_tiers_come_from_config(config):
    assert [t.tier for t in config.ladder] == [1, 2, 3, 4]
    assert [t.factor for t in config.ladder] == [14.4, 6.0, 3.0, 1.0]
    assert [(t.long_window, t.short_window) for t in config.ladder] == [
        ("1h", "5m"),
        ("6h", "30m"),
        ("1d", "2h"),
        ("3d", "6h"),
    ]


def test_changing_objective_recomputes_from_same_data(config, repo):
    """R1: 99.9% -> 99% moves burn rate without re-ingesting telemetry."""
    fixture = repo.load("A")
    from backend.core.config import ServiceSLO

    strict = config.services["payments-api"]
    relaxed = ServiceSLO(
        service=strict.service,
        objective=0.99,
        window_days=strict.window_days,
        budgeting_method=strict.budgeting_method,
        exclusions=strict.exclusions,
        ladder=strict.ladder,
    )
    args = dict(
        requests_per_second=fixture.requests_per_second,
        observed_seconds=_window_seconds(fixture),
    )
    strict_result = evaluate_service(strict, fixture.observations, **args)
    relaxed_result = evaluate_service(relaxed, fixture.observations, **args)
    assert strict_result.sli.errors == relaxed_result.sli.errors
    assert relaxed_result.single_window_burn == pytest.approx(14.2, rel=0.02)
    # 14.2x single-window; the 1h burn under the clean-prior assumption is
    # 14.2 * 5/60 = 1.18x, so tier 1 still does not fire.
    assert relaxed_result.tiers[0].long_burn == pytest.approx(1.18, rel=0.02)
    assert relaxed_result.tiers[0].firing is False
    relaxed_no_prior = evaluate_service(
        relaxed, fixture.observations, **args, clean_prior=False
    )
    assert relaxed_no_prior.tiers[0].long_burn == pytest.approx(14.2, rel=0.02)
    assert relaxed_no_prior.tiers[1].firing is True  # tier 2 threshold is 6x
