"""Page estimate and rollout visibility (erratum 9) against the corrected fixtures."""

from __future__ import annotations

from datetime import datetime

import pytest

from backend.adapters.config_loader import load_slo_config
from backend.adapters.fixture_loader import FixtureScenarioRepository
from backend.core.sli import evaluate_service, page_estimate

FIXTURE_DIR = "problem/fixtures/corrected"
CONFIG_PATH = "config/slo.yaml"


@pytest.fixture(scope="module")
def config():
    return load_slo_config(CONFIG_PATH)


@pytest.fixture(scope="module")
def repo():
    return FixtureScenarioRepository(FIXTURE_DIR)


def _evaluate(config, repo, scenario_id):
    fixture = repo.load(scenario_id)
    seconds = (
        datetime.fromisoformat(fixture.window_end)
        - datetime.fromisoformat(fixture.window_start)
    ).total_seconds()
    return evaluate_service(
        config.services["payments-api"],
        fixture.observations,
        requests_per_second=fixture.requests_per_second,
        observed_seconds=seconds,
        context=fixture.context,
        config_revisions=fixture.config_revisions,
    )


def test_page_estimate_formula():
    # B=142, threshold 14.4, 1h window, 5 min observed -> 14.4*60/142 - 5 = 1.08 -> 2
    minutes, text = page_estimate(142, 142, 14.4, 60, 5)
    assert minutes == 2
    assert text == "would page in about 2 more min at the current rate"

    # Already past the bad-minute total -> firing.
    minutes, text = page_estimate(142, 142, 14.4, 60, 100)
    assert minutes == 0
    assert "already" in text

    # Rate below the tier threshold -> never pages at this rate.
    minutes, text = page_estimate(1.9, 1.9, 3, 1440, 5)
    assert minutes is None
    assert text == "will not page at the current rate"

    # Short window below threshold -> the tier cannot page even if the rate could.
    minutes, text = page_estimate(142, 10, 14.4, 60, 5)
    assert minutes is None


def test_scenario_a_page_estimates(config, repo):
    result = _evaluate(config, repo, "A")
    estimates = {t.tier: t.would_page_minutes for t in result.tiers}
    assert estimates == {1: 2, 2: 11, 3: 26, 4: 26}
    for tier in result.tiers:
        assert tier.page_estimate_text.startswith("would page in about")


def test_scenario_b_canary_health(config, repo):
    result = _evaluate(config, repo, "B")
    canary = result.canary
    assert canary is not None
    assert canary.canary_requests == 4242
    assert canary.canary_failures == 4242
    assert canary.canary_failure_rate == pytest.approx(1.0)
    assert canary.stable_requests == 25758
    assert canary.stable_failures == 18
    assert canary.stable_failure_rate < 0.01
    assert canary.version == "v42"
    assert canary.summary == (
        "Canary v42 is failing; the stable route is healthy. "
        "Recommend halting the rollout."
    )
    assert result.shed is None


def test_scenario_c_shed_rate(config, repo):
    result = _evaluate(config, repo, "C")
    shed = result.shed
    assert shed is not None
    assert shed.shed_requests == 9000
    assert shed.total_requests == 30000
    assert shed.shed_rate == pytest.approx(0.30)
    assert shed.user_visible_error_rate == pytest.approx(105 / 21000)
    assert result.canary is None


@pytest.mark.parametrize("scenario_id", ["E", "H"])
def test_no_rollout_metrics_without_canary_or_shedding(config, repo, scenario_id):
    result = _evaluate(config, repo, scenario_id)
    assert result.canary is None
    assert result.shed is None
