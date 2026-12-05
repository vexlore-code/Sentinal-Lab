from copy import deepcopy
from dataclasses import replace
import pytest
from backend.adapters.fixture_loader import FixtureScenarioRepository
from backend.adapters.config_loader import load_slo_config
from backend.adapters.attribution_loader import load_attribution_config
from backend.adapters.recovery_loader import load_recovery_config
from backend.adapters.scenario_analysis import propose, analyze
from backend.core.safety import (
    SafetyContext,
    SafetyChain,
    HumanRecencyGuard,
    EmergencyPatternGuard,
    SelfHealOwnershipGuard,
    IdempotencyGuard,
    BlastRadiusGuard,
    ApprovalGuard,
    SyncWindowGuard,
    AutonomyGuard,
)
from backend.core.recovery_config import RecoveryConfig


def context(sid="A"):
    fixture = FixtureScenarioRepository().load(sid)
    policy = load_recovery_config()
    incident = propose(fixture, load_slo_config(), load_attribution_config(), policy)
    action = deepcopy(
        next(a for a in incident["plan"]["actions"] if a["ladder_level"] == "roll_back")
    )
    return SafetyContext(
        action,
        dict(fixture.context),
        incident["_revision"],
        policy,
        fixture.context.get("decision_time", fixture.window_end),
    )


def test_guard_order_and_each_separate_guard():
    assert [type(g) for g in SafetyChain().guards] == [
        HumanRecencyGuard,
        EmergencyPatternGuard,
        SelfHealOwnershipGuard,
        SyncWindowGuard,
        IdempotencyGuard,
        BlastRadiusGuard,
        AutonomyGuard,
        ApprovalGuard,
    ]
    assert HumanRecencyGuard().check(context("A")) is None
    assert HumanRecencyGuard().check(context("F"))["age_minutes"] == 22
    assert EmergencyPatternGuard().check(context("F"))["match"] == "EMERGENCY-"
    assert (
        SelfHealOwnershipGuard().check(context("G"))["controller"]["name"] == "argocd"
    )
    assert ApprovalGuard().check(context())["decision"] == "HELD_FOR_APPROVAL"
    ctx = context()
    ctx.action["idempotency_class"] = "non-idempotent"
    assert IdempotencyGuard().check(ctx)["decision"] == "HELD_FOR_APPROVAL"
    ctx.action["idempotency_class"] = "unclassified"
    assert IdempotencyGuard().check(ctx)["decision"] == "REFUSED"
    ctx.action["blast_radius_detail"]["replicas"] = (
        ctx.policy.safety["max_quarantined_replicas"] + 1
    )
    assert BlastRadiusGuard().check(ctx)["decision"] == "REFUSED"


def test_context_pattern_is_used_and_controller_path_boundaries_hold():
    ctx = context()
    ctx.context["declared_emergency_pattern"] = "^CUSTOM-"
    ctx.revision = {**ctx.revision, "message": "CUSTOM-hold: retain the mitigation"}
    assert EmergencyPatternGuard().check(ctx)["pattern"] == "^CUSTOM-"
    ctx.context["declared_emergency_pattern"] = "["
    assert EmergencyPatternGuard().check(ctx)["decision"] == "REFUSED"
    ctx = context("G")
    ctx.revision = {**ctx.revision, "repository": "infra/mesh-other"}
    assert SelfHealOwnershipGuard().check(ctx) is None


def test_zero_previous_or_bug_history_is_flagged():
    fixture = FixtureScenarioRepository().load("A")
    revisions = tuple({**r, "previous_value": "0.0"} for r in fixture.config_revisions)
    record = propose(
        replace(fixture, config_revisions=revisions),
        load_slo_config(),
        load_attribution_config(),
        load_recovery_config(),
    )
    action = next(
        a for a in record["plan"]["actions"] if a["ladder_level"] == "roll_back"
    )
    assert action["suspicious_rollback"] and action["decision"] == "REFUSED"
    old = fixture.config_revisions[0]
    record = propose(
        replace(
            fixture,
            config_revisions=(
                {**old, "message": "previous revision contains a templating bug"},
                *fixture.config_revisions[1:],
            ),
        ),
        load_slo_config(),
        load_attribution_config(),
        load_recovery_config(),
    )
    assert next(
        a for a in record["plan"]["actions"] if a["ladder_level"] == "roll_back"
    )["suspicious_rollback"]


def test_off_path_data_and_unrelated_retry_counters_do_not_widen_impact():
    fixture = FixtureScenarioRepository().load("D")
    fake = replace(
        fixture.observations[0], service="unrelated-service", outcome="error"
    )
    metric = replace(
        fixture.metrics[0], labels={"workload": fake.service}, value=1000000
    )
    fixture = replace(
        fixture,
        observations=fixture.observations + (fake,),
        metrics=fixture.metrics + (metric,),
    )
    evaluation, _, impact = analyze(
        fixture, load_slo_config(), load_attribution_config(), load_recovery_config()
    )
    assert evaluation.sli.errors == 1200
    assert evaluation.budget.observed_failures == 1200
    assert impact["user_visible_error_rate"] == pytest.approx(0.04)
    assert impact["amplification"]["counters"]["upstream_rq_total"] == 32400


def test_verification_attempt_default_is_one():
    import yaml
    from pathlib import Path

    raw = yaml.safe_load(Path("config/agent.yaml").read_text())
    raw["verification"].pop("max_verification_attempts")
    assert (
        RecoveryConfig.from_mapping(raw).verification["max_verification_attempts"] == 1
    )


def test_sync_window_suppresses_owner_conflict_but_holds_git_sync_and_autonomy_is_separate():
    ctx = context("G")
    ctx.context["sync_windows"] = [
        {"controller": "argocd", "kind": "deny", "active_at_end": True}
    ]
    assert SelfHealOwnershipGuard().check(ctx) is None
    ctx.action["execution_mode"] = "git"
    assert SyncWindowGuard().check(ctx)["guard"] == "sync-window"
    ctx.action["approved_by"] = "human"
    assert SyncWindowGuard().check(ctx)["decision"] == "HELD_FOR_APPROVAL"
    ctx.action["agent_autonomy"] = "L0"
    assert AutonomyGuard().check(ctx)["decision"] == "REFUSED"
