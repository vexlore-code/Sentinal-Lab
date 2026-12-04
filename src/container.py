"""Composition Root (Dependency Injection Container) — wires Hexagonal Ports & Adapters from config."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from src.adapters.clock import FixedClockAdapter, SystemClockAdapter
from src.adapters.config import load_agent_config, load_slo_config
from src.adapters.fixture_telemetry import (
    FixtureChangeEventAdapter,
    FixtureLogAdapter,
    FixtureMetricsAdapter,
    FixtureRepository,
    FixtureTraceAdapter,
)
from src.adapters.live_telemetry import (
    LokiLogAdapter,
    OTelPipelineHealthInspector,
    PrometheusMetricsAdapter,
    TempoTraceAdapter,
)
from src.adapters.meta_telemetry import PlatformMetaTelemetry
from src.adapters.notification import InMemoryNotificationAdapter
from src.adapters.reasoning import FaultReasoningAdapter, LLMReasoningAdapter, RulesReasoningAdapter
from src.adapters.remediation import GitPullRequestRemediationAdapter, SimulatedClusterRemediationAdapter
from src.adapters.storage import SQLiteEventAuditStore
from src.domain.events import DomainEventBus
from src.domain.pipeline import IncidentCommanderService

ROOT = Path(__file__).resolve().parent.parent


class AppContainer:
    """Holds all wired adapters and supports runtime adapter swapping by configuration (Section 19)."""

    def __init__(
        self,
        fixtures_dir: Optional[Path] = None,
        db_path: Optional[Path | str] = None,
        slo_config_path: Optional[Path] = None,
        agent_config_path: Optional[Path] = None,
        instance_id: Optional[str] = None,
        use_fixed_clock: bool = False,
    ) -> None:
        self.root = ROOT
        self.fixtures_dir = Path(fixtures_dir or os.getenv("FIXTURES_DIR", str(ROOT / "fixtures")))
        self.db_path = Path(db_path or os.getenv("DB_PATH", str(ROOT / "data" / "cha_bagan_ops.db")))
        self.instance_id = instance_id or os.getenv("INSTANCE_ID", "api-1")

        self.slo_config = load_slo_config(slo_config_path or (ROOT / "config" / "slo.yaml"))
        self.agent_config = load_agent_config(agent_config_path or (ROOT / "config" / "agent.yaml"))

        self.fixture_repo = FixtureRepository(self.fixtures_dir)
        self.fixture_metrics = FixtureMetricsAdapter(self.fixture_repo)
        self.fixture_logs = FixtureLogAdapter(self.fixture_repo)
        self.fixture_traces = FixtureTraceAdapter(self.fixture_repo)
        self.fixture_changes = FixtureChangeEventAdapter(self.fixture_repo)

        self.live_metrics = PrometheusMetricsAdapter(os.getenv("PROMETHEUS_URL", "http://localhost:9090"))
        self.live_logs = LokiLogAdapter(os.getenv("LOKI_URL", "http://localhost:3100"))
        self.live_traces = TempoTraceAdapter(os.getenv("TEMPO_URL", "http://localhost:3200"))
        self.otel_inspector = OTelPipelineHealthInspector(
            root_dir=ROOT,
            prometheus=self.live_metrics,
            loki=self.live_logs,
            tempo=self.live_traces,
            collector_metrics_url=os.getenv("OTEL_COLLECTOR_METRICS_URL", "http://localhost:8889/metrics"),
        )

        self.rules_reasoning = RulesReasoningAdapter()
        self.llm_reasoning = LLMReasoningAdapter(
            provider=self.agent_config.llm_provider,
            model=self.agent_config.llm_model,
            endpoint=self.agent_config.llm_endpoint,
            timeout_seconds=self.agent_config.llm_timeout_seconds,
        )
        self.fault_reasoning = FaultReasoningAdapter(self.fixtures_dir / "agentic" / "llm-faults.json")

        self.sim_remediation = SimulatedClusterRemediationAdapter()
        self.git_pr_remediation = GitPullRequestRemediationAdapter()

        self.audit_store = SQLiteEventAuditStore(self.db_path)
        self.notifier = InMemoryNotificationAdapter()
        self.clock = FixedClockAdapter() if use_fixed_clock else SystemClockAdapter()
        self.event_bus = DomainEventBus()
        self.meta = PlatformMetaTelemetry(instance_id=self.instance_id)

        self.service = self._build_service()

    def _select_reasoning(self):
        mode = self.agent_config.reasoning_adapter
        if mode == "llm":
            return self.llm_reasoning
        if mode == "fault":
            return self.fault_reasoning
        return self.rules_reasoning

    def _select_remediation(self):
        return self.sim_remediation if self.agent_config.remediation_adapter == "simulated" else self.git_pr_remediation

    def _build_service(self) -> IncidentCommanderService:
        use_live = self.agent_config.telemetry_adapter == "live"
        return IncidentCommanderService(
            slo_config=self.slo_config,
            agent_config=self.agent_config,
            metrics_port=self.live_metrics if use_live else self.fixture_metrics,
            log_port=self.live_logs if use_live else self.fixture_logs,
            trace_port=self.live_traces if use_live else self.fixture_traces,
            change_port=self.fixture_changes,
            remediation_port=self._select_remediation(),
            reasoning_port=self._select_reasoning(),
            notification_port=self.notifier,
            audit_store=self.audit_store,
            clock=self.clock,
            event_bus=self.event_bus,
            fallback_metrics_port=self.fixture_metrics,
            fallback_log_port=self.fixture_logs,
            fallback_trace_port=self.fixture_traces,
            fallback_reasoning_port=self.rules_reasoning,
            fault_reasoning_port=self.fault_reasoning,
            span_recorder=self.meta.record_span,
        )

    def swap_adapter(self, port: str, adapter: str) -> dict[str, str]:
        """Swap any driven port adapter live by configuration (Section 19 requirement)."""
        if port == "reasoning":
            if adapter not in ("rules", "llm", "fault"):
                raise ValueError("reasoning adapter must be rules | llm | fault")
            self.agent_config.reasoning_adapter = adapter
            self.service.reasoning_port = self._select_reasoning()
            self.service.llm_breaker.reset()
        elif port == "remediation":
            if adapter not in ("simulated", "git_pr"):
                raise ValueError("remediation adapter must be simulated | git_pr")
            self.agent_config.remediation_adapter = adapter
            self.service.remediation_port = self._select_remediation()
        elif port == "telemetry":
            if adapter not in ("fixture", "live"):
                raise ValueError("telemetry adapter must be fixture | live")
            self.agent_config.telemetry_adapter = adapter
            use_live = adapter == "live"
            self.service.metrics_port = self.live_metrics if use_live else self.fixture_metrics
            self.service.log_port = self.live_logs if use_live else self.fixture_logs
            self.service.trace_port = self.live_traces if use_live else self.fixture_traces
            self.service.telemetry_breaker.reset()
        else:
            raise ValueError(f"Unsupported port '{port}'. Use reasoning | remediation | telemetry.")
        return {
            "telemetry": self.agent_config.telemetry_adapter,
            "reasoning": self.agent_config.reasoning_adapter,
            "remediation": self.agent_config.remediation_adapter,
        }
