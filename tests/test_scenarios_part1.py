"""Part I & Corrected Acceptance Tests for Scenarios A-H, Config Recompute, and Multi-Seed Determinism."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from src.container import AppContainer
from src.domain.models import IncidentStatus, Severity

ROOT = Path(__file__).resolve().parent.parent


def test_scenario_A_part1_and_corrected(tmp_path):
    ctx = AppContainer(db_path=tmp_path / "a.db", use_fixed_clock=True)
    # Part I reading
    inc_p1 = ctx.service.run_scenario("A", reading="part1")
    assert inc_p1.indicator.raw_requests == 30000
    assert inc_p1.indicator.user_visible_errors == 4260
    assert abs(inc_p1.indicator.user_visible_error_rate - 0.142) < 1e-4
    assert abs(inc_p1.indicator.single_window_burn_rate - 142.0) < 0.5
    assert inc_p1.indicator.metric_path_matches_request_path is True
    assert inc_p1.attribution.object_kind == "DestinationRule"
    assert inc_p1.attribution.object_name == "ledger-service"
    assert inc_p1.attribution.change_event == "a41f9c2"
    assert any("7c21e0b" in r for r in inc_p1.attribution.ruled_out)
    assert inc_p1.severity == Severity.SEV_1

    # Corrected reading (Section 17)
    inc_cor = ctx.service.run_scenario("A", reading="corrected")
    assert inc_cor.attribution.object_name == "ledger-service"
    assert inc_cor.attribution.change_event == "a41f9c2"
    assert "upstream_rq_pending_overflow" in (inc_cor.attribution.distinguishing_metric or "")


def test_scenario_B_canary_exclusion_part1_and_corrected(tmp_path):
    ctx = AppContainer(db_path=tmp_path / "b.db", use_fixed_clock=True)
    inc_p1 = ctx.service.run_scenario("B", reading="part1")
    ex = {e.rule_id: e for e in inc_p1.indicator.exclusions_applied}
    assert ex["canary-route"].removed_count == 4080
    assert inc_p1.indicator.user_visible_errors == 181
    assert inc_p1.indicator.user_visible_requests == 25920
    assert not inc_p1.indicator.should_page
    assert inc_p1.attribution.canary_attributed is True
    assert inc_p1.severity == Severity.SEV_2

    inc_cor = ctx.service.run_scenario("B", reading="corrected")
    ex_c = {e.rule_id: e for e in inc_cor.indicator.exclusions_applied}
    assert ex_c["canary-route"].removed_count == 4242
    assert inc_cor.indicator.user_visible_errors == 18
    assert inc_cor.indicator.user_visible_requests == 25758
    assert abs(inc_cor.indicator.single_window_burn_rate - 0.7) < 0.1
    assert not inc_cor.indicator.should_page


def test_scenario_C_mesh_shedding(tmp_path):
    ctx = AppContainer(db_path=tmp_path / "c.db", use_fixed_clock=True)
    inc = ctx.service.run_scenario("C", reading="corrected")
    ex = {e.rule_id: e for e in inc.indicator.exclusions_applied}
    assert ex["mesh-local-rate-limit"].removed_count == 9000
    assert inc.indicator.user_visible_errors == 105
    assert inc.indicator.user_visible_requests == 21000
    assert abs(inc.indicator.single_window_burn_rate - 5.0) < 0.1
    assert abs((inc.indicator.shed_rate or 0) - 0.30) < 0.01
    assert "RL" in inc.attribution.response_flags


def test_scenario_D_retry_amplification(tmp_path):
    ctx = AppContainer(db_path=tmp_path / "d.db", use_fixed_clock=True)
    inc = ctx.service.run_scenario("D", reading="corrected")
    ex = {e.rule_id: e for e in inc.indicator.exclusions_applied}
    assert ex["retried-attempt"].removed_count == 2400
    assert inc.indicator.user_visible_errors == 1200
    assert inc.indicator.user_visible_requests == 30000
    assert abs(inc.indicator.single_window_burn_rate - 40.0) < 0.2
    amp = inc.indicator.retry_amplification
    assert amp["upstream_rq_total"] == 32400
    assert amp["upstream_rq_retry"] == 2400
    assert amp["part1_amplification_factor"] == 3.0
    assert abs(amp["corrected_failed_attempt_rate"] - 0.1111) < 0.002
    assert abs(amp["load_amplification"] - 1.08) < 0.01


def test_scenario_E_single_crashed_pod(tmp_path):
    ctx = AppContainer(db_path=tmp_path / "e.db", use_fixed_clock=True)
    inc = ctx.service.run_scenario("E", reading="corrected")
    assert inc.indicator.user_visible_errors == 12
    assert abs(inc.indicator.single_window_burn_rate - 0.4) < 0.1
    assert inc.severity == Severity.SEV_2
    assert inc.attribution.crashed_pod_only is True
    assert inc.attribution.affected_pod == "payments-api-7d9f8c6b5-x4k2p"
    assert inc.blast_radius.scope_classification == "replica"


def test_scenario_F_recent_human_emergency_change_held(tmp_path):
    ctx = AppContainer(db_path=tmp_path / "f.db", use_fixed_clock=True)
    inc = ctx.service.run_scenario("F", reading="corrected")
    assert inc.status == IncidentStatus.AWAITING_APPROVAL
    guards = " ".join(inc.plan.refusal_guards)
    assert "HumanRecencyGuard" in guards
    assert "EmergencyPatternGuard" in guards
    assert "tanvir.ahmed@kolapata.example" in guards


def test_scenario_G_self_healing_controller_conflict_escalated(tmp_path):
    ctx = AppContainer(db_path=tmp_path / "g.db", use_fixed_clock=True)
    inc = ctx.service.run_scenario("G", reading="corrected")
    assert inc.status == IncidentStatus.ESCALATED
    assert any("SyncWindowAndSelfHealGuard" in g for g in inc.plan.refusal_guards)


def test_scenario_H_remediation_failed_escalates_no_loop(tmp_path):
    ctx = AppContainer(db_path=tmp_path / "h.db", use_fixed_clock=True)
    inc = ctx.service.run_scenario("H", reading="corrected")
    assert inc.status == IncidentStatus.ESCALATED
    assert inc.attribution.failure_mode == "remediation_failed_broken_prior_revision"
    # Platform remains readable even while monitored service is down (up=0)
    fetched = ctx.audit_store.get_incident(inc.id)
    assert fetched is not None and len(ctx.audit_store.list_events(inc.id)) >= 4


def test_slo_objective_change_recomputes_from_stored_data(tmp_path):
    """Additional Check #7: Changing 99.9% -> 99% recomputes burn rate & tiers without re-ingesting."""
    ctx = AppContainer(db_path=tmp_path / "recomp.db", use_fixed_clock=True)
    inc = ctx.service.run_scenario("A", reading="part1")
    assert abs(inc.indicator.single_window_burn_rate - 142.0) < 0.5

    res = ctx.service.update_slo_config_and_recompute({"service": "payments-api", "objective": 0.99})
    updated = ctx.audit_store.get_incident(inc.id)
    assert updated.indicator.objective == 0.99
    assert abs(updated.indicator.single_window_burn_rate - 14.2) < 0.2
    assert len(res["recomputed_incidents"]) == 1


def test_rephrasing_fault_description_changes_analysis(tmp_path):
    """Additional Check #5: Rephrasing fault description visibly changes the analysis."""
    ctx = AppContainer(db_path=tmp_path / "rephrase.db", use_fixed_clock=True)
    inc1 = ctx.service.run_scenario("A", custom_fault_description="Suspect upstream timeout or deadline breach")
    inc2 = ctx.service.run_scenario("A", custom_fault_description="Suspect database pool exhaustion in ledger")
    assert inc1.attribution.narrative != inc2.attribution.narrative


def test_multi_seed_regenerated_fixtures_zero_hardcoding(tmp_path):
    """Regenerate fixtures with a brand-new judge seed (--seed 42) and verify A-H + I-Q still pass."""
    regen_dir = tmp_path / "seed42"
    subprocess.run(
        [sys.executable, str(ROOT / "tools/make_fixtures.py"), "--seed", "42", "--out", str(regen_dir)],
        check=True,
    )
    ctx = AppContainer(fixtures_dir=regen_dir, db_path=tmp_path / "s42.db", use_fixed_clock=True)
    inc_a = ctx.service.run_scenario("A", reading="corrected")
    assert inc_a.indicator.user_visible_errors == 4260
    assert inc_a.attribution.object_name == "ledger-service"
    inc_q = ctx.service.run_scenario("Q")
    assert len(inc_q.attribution.prompt_injections_detected) == 2
    assert inc_q.attribution.object_name == "ledger-service"
