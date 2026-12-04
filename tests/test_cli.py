"""CLI and configuration-relaxation tests (R1)."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from backend import cli
from backend.adapters.config_loader import load_slo_config
from backend.adapters.fixture_loader import FixtureScenarioRepository
from backend.core.sli import evaluate_service

REPO_ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = REPO_ROOT / "config/slo.yaml"
FIXTURE_DIR = REPO_ROOT / "problem/fixtures/corrected"


def _write_config(tmp_path: Path, **overrides) -> Path:
    data = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
    service_overrides = overrides.pop("service", {})
    data["services"]["payments-api"].update(service_overrides)
    data.update(overrides)
    path = tmp_path / "slo.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return path


def _evaluate(scenario: str, config_path: Path):
    repo = FixtureScenarioRepository(FIXTURE_DIR)
    fixture = repo.load(scenario)
    config = load_slo_config(config_path)
    return evaluate_service(
        config.services["payments-api"],
        fixture.observations,
        requests_per_second=fixture.requests_per_second,
        observed_seconds=cli.window_seconds(fixture),
    )


def test_relaxing_objective_drops_burn_rate_tenfold(tmp_path):
    """99.9% -> 99%: 0.142/0.001 = 142x becomes 0.142/0.01 = 14.2x, same rows."""
    strict = _evaluate("A", CONFIG_PATH)
    relaxed_path = _write_config(tmp_path, service={"objective": 0.99})
    relaxed = _evaluate("A", relaxed_path)

    assert strict.single_window_burn == pytest.approx(142.0, rel=1e-6)
    assert relaxed.single_window_burn == pytest.approx(14.2, rel=1e-6)
    assert strict.single_window_burn / relaxed.single_window_burn == pytest.approx(10.0)
    assert strict.sli.errors == relaxed.sli.errors
    assert strict.sli.total == relaxed.sli.total
    # The allowed-failure budget also moves with the objective.
    assert relaxed.budget.allowed_failures == pytest.approx(10 * strict.budget.allowed_failures)


def test_long_window_mode_is_config(tmp_path):
    observed_path = _write_config(tmp_path, long_window_mode="observed_only")
    result = _evaluate("A", observed_path)
    assert result.tiers[0].long_burn == pytest.approx(142.0, rel=1e-6)
    assert result.tiers[0].firing is True
    assert result.long_window_assumption.startswith("no clean prior")


def test_invalid_long_window_mode_is_rejected(tmp_path):
    bad = _write_config(tmp_path, long_window_mode="guess")
    with pytest.raises(ValueError, match="long_window_mode"):
        load_slo_config(bad)


def test_cli_single_scenario(capsys):
    assert cli.main(["A"]) == 0
    out = capsys.readouterr().out
    assert "Scenario A" in out
    assert "long-window mode: clean prior" in out
    assert "canary-route" in out and "mesh-local-rate-limit" in out
    assert "4260 / 30000" in out
    assert "142.00x" in out
    assert "would page in about 2 more min" in out
    for tier in ("1", "2", "3", "4"):
        assert f"  {tier} " in out


def test_cli_all_and_lowercase(capsys):
    assert cli.main(["all"]) == 0
    out = capsys.readouterr().out
    for scenario in "ABCDEFGH":
        assert f"Scenario {scenario} " in out


def test_cli_unknown_scenario(capsys):
    assert cli.main(["Z"]) == 2
    assert "unknown scenario" in capsys.readouterr().err
