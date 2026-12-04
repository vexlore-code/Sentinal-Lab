"""Contract tests for every Hexagonal Architecture Port and live adapter swapping (Section 19)."""
from __future__ import annotations

from pathlib import Path

from src.adapters.clock import FixedClockAdapter, SystemClockAdapter
from src.adapters.fixture_telemetry import (
    FixtureChangeEventAdapter,
    FixtureLogAdapter,
    FixtureMetricsAdapter,
    FixtureRepository,
    FixtureTraceAdapter,
)
from src.adapters.notification import InMemoryNotificationAdapter
from src.adapters.reasoning import FaultReasoningAdapter, LLMReasoningAdapter, RulesReasoningAdapter
from src.adapters.remediation import GitPullRequestRemediationAdapter, SimulatedClusterRemediationAdapter
from src.adapters.storage import SQLiteEventAuditStore
from src.container import AppContainer
from src.domain.models import IdempotencyClass, LadderLevel, RemediationAction
from src.domain.ports import (
    AuditStorePort,
    ChangeEventPort,
    ClockPort,
    LogQueryPort,
    MetricsQueryPort,
    NotificationPort,
    ReasoningPort,
    RemediationPort,
    TraceQueryPort,
)

ROOT = Path(__file__).resolve().parent.parent


def test_all_adapters_satisfy_port_protocols(tmp_path):
    repo = FixtureRepository(ROOT / "fixtures")
    assert isinstance(FixtureMetricsAdapter(repo), MetricsQueryPort)
    assert isinstance(FixtureLogAdapter(repo), LogQueryPort)
    assert isinstance(FixtureTraceAdapter(repo), TraceQueryPort)
    assert isinstance(FixtureChangeEventAdapter(repo), ChangeEventPort)
    assert isinstance(SimulatedClusterRemediationAdapter(), RemediationPort)
    assert isinstance(GitPullRequestRemediationAdapter(), RemediationPort)
    assert isinstance(RulesReasoningAdapter(), ReasoningPort)
    assert isinstance(LLMReasoningAdapter(), ReasoningPort)
    assert isinstance(FaultReasoningAdapter(ROOT / "fixtures/agentic/llm-faults.json"), ReasoningPort)
    assert isinstance(InMemoryNotificationAdapter(), NotificationPort)
    assert isinstance(SQLiteEventAuditStore(tmp_path / "contract.db"), AuditStorePort)
    assert isinstance(SystemClockAdapter(), ClockPort)
    assert isinstance(FixedClockAdapter(), ClockPort)


def test_remediation_port_contract_dry_run_execute_compensate():
    action = RemediationAction(
        id="ACT-1",
        ladder_level=LadderLevel.ROLL_BACK,
        action="open_revert_pr",
        target="DestinationRule/ledger-service",
        field="trafficPolicy.connectionPool.tcp.maxConnections",
        from_value="20",
        to_value="200",
        idempotency_class=IdempotencyClass.IDEMPOTENT,
        reversibility="Reversible",
        reversible=True,
        blast_radius_scope="edge-wide",
        idempotency_key="contract-key-1",
    )
    for adapter in (SimulatedClusterRemediationAdapter(), GitPullRequestRemediationAdapter()):
        dry = adapter.execute_action("INC-001", action, {}, dry_run=True)
        assert dry["ok"] is True and dry["dry_run"] is True
        res = adapter.execute_action("INC-001", action, {}, dry_run=False)
        assert res["ok"] is True
        comp = adapter.compensate_action("INC-001", action, res)
        assert comp["compensated"] is True


def test_live_adapter_swap_by_configuration(tmp_path):
    """Section 19: Swap one port to a second adapter by configuration only and run the same incident."""
    ctx = AppContainer(db_path=tmp_path / "swap.db", use_fixed_clock=True)
    assert ctx.service.remediation_port.adapter_name == "git_pr"
    inc1 = ctx.service.run_scenario("A", reading="corrected")
    assert inc1.plan.actions[0].action == "open_revert_pr"

    # Swap remediation adapter by config to simulated cluster
    adapters = ctx.swap_adapter("remediation", "simulated")
    assert adapters["remediation"] == "simulated"
    assert ctx.service.remediation_port.adapter_name == "simulated_cluster"
    inc2 = ctx.service.run_scenario("A", reading="corrected")
    assert inc2.plan.actions[0].action == "roll_back"
