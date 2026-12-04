"""R1 CLI: python -m backend.cli <A..H>|all

Prints the indicator, the exclusions and their impact, the error budget, the
single-window burn rate and every ladder tier for the configured service.
"""

from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path
from typing import Sequence

from backend.adapters.attribution_loader import load_attribution_config
from backend.adapters.config_loader import load_slo_config
from backend.adapters.fixture_loader import FixtureScenarioRepository
from backend.core.attribution import Attribution, attribute
from backend.core.config import SLOConfig
from backend.core.models import FixtureScenario
from backend.core.sli import SLOEvaluation, evaluate_service

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURE_DIR = REPO_ROOT / "problem/fixtures/corrected"
CONFIG_PATH = REPO_ROOT / "config/slo.yaml"
ATTRIBUTION_PATH = REPO_ROOT / "config/attribution.yaml"
SERVICE = "payments-api"


def window_seconds(fixture: FixtureScenario) -> float:
    start = datetime.fromisoformat(fixture.window_start)
    end = datetime.fromisoformat(fixture.window_end)
    return (end - start).total_seconds()


def evaluate(config: SLOConfig, fixture: FixtureScenario) -> SLOEvaluation:
    return evaluate_service(
        config.services[SERVICE],
        fixture.observations,
        requests_per_second=fixture.requests_per_second,
        observed_seconds=window_seconds(fixture),
    )


def render(fixture: FixtureScenario, result: SLOEvaluation) -> str:
    lines: list[str] = []
    mode = result.long_window_assumption.split(":")[0]
    lines.append(f"Scenario {fixture.scenario} — {fixture.title}")
    lines.append(
        f"window {fixture.window_start} .. {fixture.window_end} "
        f"({window_seconds(fixture) / 60:.0f}m), {fixture.requests_per_second:g} req/s"
    )
    lines.append(f"long-window mode: {mode}")
    lines.append(f"  {result.long_window_assumption}")
    lines.append("")

    lines.append("Exclusions (applied in config order)")
    lines.append(f"  {'rule':<24}{'removed':>9}   SLI without this rule")
    if not result.sli.without_rule:
        lines.append("  (none configured)")
    for rule_id, impact in result.sli.without_rule.items():
        lines.append(
            f"  {rule_id:<24}{result.sli.excluded_count(rule_id):>9}   "
            f"{impact.errors} / {impact.total} errors "
            f"({impact.error_rate:.4%})"
        )
    lines.append("")

    s = result.sli
    allowed = 1.0 - result.objective
    lines.append("Indicator (user-visible, all exclusions applied)")
    lines.append(f"  errors / total : {s.errors} / {s.total}")
    lines.append(f"  error rate     : {s.error_rate:.4%}")
    lines.append(f"  objective      : {result.objective:.4%} (allowed {allowed:.4%})")
    lines.append(f"  single-window burn: {result.single_window_burn:.2f}x")
    b = result.budget
    lines.append(
        f"  error budget   : {b.observed_failures:g} of {b.allowed_failures:,.0f} "
        f"allowed failures over {b.window_days:g}d "
        f"({b.consumed_fraction:.2%} consumed, {b.remaining_fraction:.2%} remaining)"
    )
    lines.append("")

    lines.append("Burn-rate ladder (a tier fires only when long AND short burn)")
    lines.append(
        f"  {'tier':<5}{'long':<6}{'short':<7}{'factor':>7}"
        f"{'long burn':>11}{'short burn':>12}   firing  note"
    )
    for t in result.tiers:
        note = ""
        if t.blocked_by_long_window and t.would_page_minutes is not None:
            note = (
                f"would page in about {t.would_page_minutes:.0f} min "
                "if the current rate continues"
            )
        elif t.firing:
            note = t.action
        lines.append(
            f"  {t.tier:<5}{t.long_window:<6}{t.short_window:<7}{t.factor:>6.1f}x"
            f"{t.long_burn:>10.2f}x{t.short_burn:>11.2f}x   "
            f"{'yes' if t.firing else 'no':<7}{note}"
        )
    return "\n".join(lines)


def render_attribution(attribution: Attribution) -> str:
    a = attribution
    lines = ["", "Attribution (R2)"]
    lines.append(f"  status       : {a.status}")
    flag = f" [{a.flag}]" if a.flag else ""
    lines.append(f"  failure mode : {a.failure_mode}{flag} — {a.summary}")

    if a.non_config_object:
        lines.append(f"  cause        : {a.non_config_object}")
        lines.append(f"                 {a.non_config_cause}")
    if a.candidates:
        top = a.candidates[0]
        lines.append(f"  cause        : {top.object_kind}/{top.object_name}")
        lines.append(
            f"    field      : {top.field}  {top.previous_value} -> {top.current_value}"
        )
        lines.append(
            f"    change     : {top.commit_sha} ({top.change_id}) by {top.author}"
            f" at {top.committed_at}"
        )
        if top.merged_at or top.synced_at:
            lines.append(
                f"    merged/synced: {top.merged_at or '-'} / {top.synced_at or '-'}"
            )
        if top.is_emergency:
            lines.append("    emergency  : yes (human-owned change)")
        lines.append(f"    message    : {top.message}")
        siblings = [f for f in top.fields_changed if f != top.field]
        if siblings:
            lines.append("    same commit also changed:")
            for field in siblings:
                lines.append(f"      {field}")
    if not a.candidates and not a.non_config_object:
        lines.append("  cause        : none supported by the evidence")

    lines.append("  evidence:")
    for ref in a.evidence:
        lines.append(f"    {ref.kind:<7}{ref.id:<10}{ref.detail}")
    if a.missing_evidence:
        lines.append("  missing evidence:")
        for gap in a.missing_evidence:
            lines.append(f"    - {gap}")
    if a.ruled_out:
        lines.append("  ruled out:")
        for item in a.ruled_out:
            lines.append(f"    - {item.candidate}")
            lines.append(f"      {item.reason}")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 1:
        print("usage: python -m backend.cli <SCENARIO|all>", file=sys.stderr)
        return 2
    config = load_slo_config(CONFIG_PATH)
    attribution_config = load_attribution_config(ATTRIBUTION_PATH)
    repo = FixtureScenarioRepository(FIXTURE_DIR)
    scenarios = repo.list_scenarios() if args[0].lower() == "all" else [args[0].upper()]
    missing = [s for s in scenarios if not repo.path_for(s).exists()]
    if missing:
        print(f"unknown scenario(s): {', '.join(missing)}", file=sys.stderr)
        available = ", ".join(repo.list_scenarios())
        print(f"available: {available}, or 'all'", file=sys.stderr)
        return 2
    blocks = []
    for scenario in scenarios:
        fixture = repo.load(scenario)
        evaluation = evaluate(config, fixture)
        attribution = attribute(fixture, attribution_config)
        blocks.append(render(fixture, evaluation) + "\n" + render_attribution(attribution))
    print("\n\n".join(blocks))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
