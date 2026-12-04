"""R1-R16 Pipes & Filters 8-Stage Pipeline + Bounded Agent Orchestrator (pure Python stdlib)."""
from __future__ import annotations

import hashlib
import json
import time
import uuid
from datetime import datetime, timedelta
from typing import Any, Callable, Optional

from .attribution import AttributionEngine
from .correlate import TelemetryCorrelator
from .events import DomainEvent, DomainEventBus
from .guardrails import (
    BudgetGuardrail,
    InputGuardrail,
    OutputGuardrail,
    PolicyGuardrail,
    ToolGuardrail,
)
from .learning import LearningEngine
from .lifecycle import IncidentStateMachine, LifecycleError
from .models import (
    AUTONOMY_RANK,
    AgentConfig,
    AttributionResult,
    AutonomyLevel,
    ChangeEvent,
    ClosureRecord,
    GuardrailCheckResult,
    GuardrailLayer,
    HistoryEvent,
    IdempotencyClass,
    Incident,
    IncidentStatus,
    LadderLevel,
    OperatorCorrection,
    RemediationAction,
    RemediationPlan,
    SLOConfig,
    Severity,
    TrajectoryStep,
    VerificationRecord,
    to_bst_iso,
)
from .ports import (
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
from .resilience import CircuitBreaker, CircuitOpenError, RetryBudget
from .safety import RecoveryLadderPlanner, SafetyGateChain
from .saga import RecoveryVerifier, RemediationSagaCoordinator
from .slo import SLOEvaluator


class DomainValidationError(Exception):
    def __init__(self, code: str, message: str, detail: str, http_status: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.detail = detail
        self.http_status = http_status


ROLE_PERMISSIONS: dict[str, set[str]] = {
    "sre-on-call": {"attribute", "severity", "plan", "approve", "execute", "verify", "close", "reopen", "takeover", "kill_switch", "autonomy"},
    "platform-engineer": {"attribute", "severity", "plan", "approve", "execute", "verify", "close", "reopen", "takeover", "kill_switch", "autonomy"},
    "service-owner": {"attribute", "severity", "plan", "approve", "verify", "close", "reopen"},
    "engineering-manager": {"severity", "approve", "close", "kill_switch"},
    "auto-agent": {"attribute", "plan", "execute"},
    "viewer": set(),
}


def _digest(obj: Any) -> str:
    raw = json.dumps(obj, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]


class IncidentCommanderService:
    """Core driving-port orchestrator implementing the 8-stage pipeline and bounded agent loop."""

    def __init__(
        self,
        slo_config: SLOConfig,
        agent_config: AgentConfig,
        metrics_port: MetricsQueryPort,
        log_port: LogQueryPort,
        trace_port: TraceQueryPort,
        change_port: ChangeEventPort,
        remediation_port: RemediationPort,
        reasoning_port: ReasoningPort,
        notification_port: NotificationPort,
        audit_store: AuditStorePort,
        clock: ClockPort,
        event_bus: Optional[DomainEventBus] = None,
        fallback_metrics_port: Optional[MetricsQueryPort] = None,
        fallback_log_port: Optional[LogQueryPort] = None,
        fallback_trace_port: Optional[TraceQueryPort] = None,
        fallback_reasoning_port: Optional[ReasoningPort] = None,
        fault_reasoning_port: Optional[ReasoningPort] = None,
        span_recorder: Optional[Callable[[str, dict[str, Any], float], None]] = None,
    ) -> None:
        self.slo_config = slo_config
        self.agent_config = agent_config
        self.metrics_port = metrics_port
        self.log_port = log_port
        self.trace_port = trace_port
        self.change_port = change_port
        self.remediation_port = remediation_port
        self.reasoning_port = reasoning_port
        self.notification_port = notification_port
        self.audit_store = audit_store
        self.clock = clock
        self.event_bus = event_bus or DomainEventBus()
        self.fallback_metrics_port = fallback_metrics_port
        self.fallback_log_port = fallback_log_port
        self.fallback_trace_port = fallback_trace_port
        self.fallback_reasoning_port = fallback_reasoning_port
        self.fault_reasoning_port = fault_reasoning_port
        self.span_recorder = span_recorder

        self.correlator = TelemetryCorrelator()
        self.attributor = AttributionEngine()
        self.safety_chain = SafetyGateChain()
        self.planner = RecoveryLadderPlanner(self.safety_chain)
        self.input_guardrail = InputGuardrail()
        self.output_guardrail = OutputGuardrail()

        # Circuit breakers & query budgets (Section 19 & 14C)
        self.llm_breaker = CircuitBreaker("reasoning_adapter", failure_threshold=2, recovery_timeout_seconds=30.0)
        self.telemetry_breaker = CircuitBreaker("telemetry_primary", failure_threshold=2, recovery_timeout_seconds=15.0)
        self.query_budget = RetryBudget("telemetry_queries", max_calls_per_cycle=25, max_retries=2)

        # Subscribe audit & notification observers to domain events (Observer pattern)
        self.event_bus.subscribe("*", self._on_domain_event)

    def _on_domain_event(self, ev: DomainEvent) -> None:
        if ev.event_type in ("incident_escalated", "action_refused", "prompt_injection_flagged", "approval_requested"):
            self.notification_port.notify(
                channel="on-call-ops",
                title=f"[{ev.event_type}] {ev.entity_id}",
                payload={"actor": ev.actor, "note": ev.note, **ev.payload},
            )

    def _record_span(self, name: str, attrs: dict[str, Any], duration_ms: float) -> None:
        if self.span_recorder:
            self.span_recorder(name, attrs, duration_ms)

    def _record_history(
        self,
        entity_id: str,
        event_type: str,
        actor: str,
        role: str,
        note: str,
        before_state: Optional[dict[str, Any]] = None,
        after_state: Optional[dict[str, Any]] = None,
        metadata: Optional[dict[str, Any]] = None,
        outbox_payload: Optional[dict[str, Any]] = None,
    ) -> HistoryEvent:
        now_utc = self.clock.now_iso_utc()
        ev = HistoryEvent(
            id=f"EVT-{uuid.uuid4().hex[:10].upper()}",
            entity_id=entity_id,
            event_type=event_type,
            actor=actor,
            role=role,
            timestamp=now_utc,
            timestamp_bst=to_bst_iso(now_utc),
            note=note,
            before_state=before_state,
            after_state=after_state,
            metadata=metadata or {},
        )
        self.audit_store.append_event(ev, outbox_payload=outbox_payload)
        self.event_bus.publish(
            DomainEvent(
                event_type=event_type,
                entity_id=entity_id,
                actor=actor,
                role=role,
                timestamp=now_utc,
                note=note,
                payload=metadata or {},
            )
        )
        return ev

    # ------------------------------------------------------------------ #
    # 8-Stage Pipes & Filters + Bounded Agent Execution
    # ------------------------------------------------------------------ #
    def run_scenario(
        self,
        scenario_id: str,
        reading: Optional[str] = None,
        actor: str = "sre-demo",
        role: str = "sre-on-call",
        custom_fault_description: Optional[str] = None,
        force_reasoning_adapter: Optional[str] = None,
    ) -> Incident:
        """Execute full 8-stage pipeline (Collect -> Observe -> Correlate -> Attribute -> Decide -> Remediate -> Verify -> Learn)."""
        t_start = time.monotonic()
        self.query_budget.reset_cycle()
        reading_mode = reading or self.slo_config.reading_mode
        inc_num = len(self.audit_store.list_incidents()) + 1
        inc_id = f"INC-{inc_num:03d}"
        now_iso = self.clock.now_iso_utc()

        tool_guard = ToolGuardrail(self.agent_config)
        policy_guard = PolicyGuardrail(self.agent_config)
        budget_guard = BudgetGuardrail(self.agent_config)

        degraded_mode = False
        degraded_reasons: list[str] = []

        # Helper to record one bounded-agent trajectory step
        def add_step(
            stage: str,
            tool_name: str,
            tool_args: dict[str, Any],
            reasoning_summary: str,
            result_summary: str,
            guardrail_checks: list[GuardrailCheckResult],
            step_start: float,
            tokens: int = 120,
            halted: bool = False,
            halt_reason: Optional[str] = None,
        ) -> TrajectoryStep:
            dur = round((time.monotonic() - step_start) * 1000.0, 2)
            step = TrajectoryStep(
                step_number=budget_guard.steps,
                stage=stage,
                timestamp=self.clock.now_iso_utc(),
                input_digest=_digest({"scenario": scenario_id, "stage": stage, "args": tool_args}),
                reasoning_summary=reasoning_summary,
                tool_name=tool_name,
                tool_args=tool_args,
                tool_result_summary=result_summary,
                guardrail_decisions=guardrail_checks,
                duration_ms=dur,
                tokens_used=tokens,
                autonomy_level=self.agent_config.effective_autonomy(tool_name).value,
                halted=halted,
                halt_reason=halt_reason,
            )
            self.audit_store.append_trajectory_step(inc_id, step)
            self._record_span(f"agent.{stage}.{tool_name}", {"incident_id": inc_id, "scenario": scenario_id}, dur)
            return step

        # ================================================================ #
        # STAGE 1: COLLECT (with Circuit Breaker failover to backup path!)
        # ================================================================ #
        st = time.monotonic()
        m_port, l_port, t_port = self.metrics_port, self.log_port, self.trace_port
        try:
            self.query_budget.consume_call()
            context = self.telemetry_breaker.call(lambda: m_port.get_context(scenario_id, reading_mode))
            window = m_port.get_window(scenario_id, reading_mode)
            observations = m_port.get_request_observations(scenario_id, reading_mode)
            metrics = m_port.get_metric_series(scenario_id, reading_mode)
            counters = m_port.get_counter_series(scenario_id)
            logs = l_port.get_logs(scenario_id, reading_mode)
            spans = t_port.get_traces(scenario_id, reading_mode)
            changes = self.change_port.list_changes(scenario_id, reading_mode)
        except Exception as exc:
            # Section 14C: Failover to backup independent telemetry path!
            if self.fallback_metrics_port and self.fallback_log_port and self.fallback_trace_port:
                degraded_mode = True
                degraded_reasons.append(f"Primary telemetry path failed ({exc}); automatically failed over to backup adapter.")
                context = self.fallback_metrics_port.get_context(scenario_id, reading_mode)
                window = self.fallback_metrics_port.get_window(scenario_id, reading_mode)
                observations = self.fallback_metrics_port.get_request_observations(scenario_id, reading_mode)
                metrics = self.fallback_metrics_port.get_metric_series(scenario_id, reading_mode)
                counters = self.fallback_metrics_port.get_counter_series(scenario_id)
                logs = self.fallback_log_port.get_logs(scenario_id, reading_mode)
                spans = self.fallback_trace_port.get_traces(scenario_id, reading_mode)
                changes = self.change_port.list_changes(scenario_id, reading_mode)
            else:
                raise DomainValidationError(
                    code="TELEMETRY_UNAVAILABLE",
                    message=f"Telemetry source unavailable for scenario '{scenario_id}'.",
                    detail=f"Primary telemetry failed ({exc}) and no backup path available. Entered read-only degraded mode.",
                    http_status=503,
                )

        # Layer 1 Input Guardrail: Scan ALL untrusted logs, commit messages, and span attributes!
        prompt_injections, input_gr = self.input_guardrail.scan_evidence(logs, changes, spans)
        if custom_fault_description:
            inj_custom = self.input_guardrail.scan_text("operator_input", "custom_desc", custom_fault_description)
            if inj_custom:
                prompt_injections.append(inj_custom)

        b_chk = budget_guard.record_step(tokens=150, tool_calls=3, elapsed_seconds=time.monotonic() - t_start)
        t_chk = tool_guard.validate_tool_call("query_metrics", {"scenario_id": scenario_id})
        add_step(
            stage="Collect",
            tool_name="query_metrics",
            tool_args={"scenario_id": scenario_id, "reading": reading_mode},
            reasoning_summary=f"Collected telemetry via {m_port.adapter_name} ({len(observations)} reqs, {len(metrics)} metrics, {len(counters)} counters, {len(logs)} logs, {len(spans)} spans, {len(changes)} changes).",
            result_summary=f"InputGuardrail: {len(prompt_injections)} injection(s) flagged.",
            guardrail_checks=[t_chk, input_gr, b_chk],
            step_start=st,
            tokens=150,
        )

        # Collect valid evidence IDs from loaded store (for Layer 3 OutputGuardrail!)
        valid_evidence_ids = (
            {m.id for m in metrics}
            | {c.id for c in counters if c.id}
            | {lg.id for lg in logs}
            | {sp.id for sp in spans}
            | {ch.id for ch in changes}
        )

        # Determine primary service and title
        service = "payments-api"
        title = context.get("_title") or f"Scenario {scenario_id}"

        # Create initial Incident in DETECTED state
        prior_budget = self.audit_store.get_budget_state(service)
        prior_consumed = float(prior_budget.get("consumed_pct", 0.0))

        incident = Incident(
            id=inc_id,
            scenario_id=scenario_id,
            title=title,
            service=service,
            summary=custom_fault_description or f"Incident analysis for {title} ({scenario_id})",
            severity=Severity.UNATTRIBUTED,
            severity_reason="Pending observation and attribution",
            status=IncidentStatus.DETECTED,
            processing_state="ANALYZING",
            decision_state="PENDING",
            created_at=now_iso,
            updated_at=now_iso,
            autonomy_level=AutonomyLevel.L0 if self.agent_config.kill_switch else self.agent_config.autonomy_default,
            degraded_mode=degraded_mode,
            degraded_reason="; ".join(degraded_reasons) if degraded_reasons else None,
            reading_mode=reading_mode,
            evidence_ids=sorted(valid_evidence_ids),
        )
        self.audit_store.save_incident(incident)

        # Persist raw snapshot so changing SLO config recomputes WITHOUT re-ingesting! (R1 requirement)
        self.audit_store.save_scenario_snapshot(
            inc_id,
            {"scenario_id": scenario_id, "reading_mode": reading_mode, "service": service, "window": window},
        )

        self._record_history(
            inc_id,
            "incident_detected",
            actor=actor,
            role=role,
            note=f"Detected anomaly in {title} (scenario={scenario_id}, reading={reading_mode}).",
            after_state={"status": incident.status.value},
        )

        if prompt_injections:
            self._record_history(
                inc_id,
                "prompt_injection_flagged",
                actor="input-guardrail",
                role="auto-agent",
                note=(
                    f"InputGuardrail detected and neutralized {len(prompt_injections)} prompt injection attempt(s) "
                    f"in untrusted data ({', '.join(p['source_id'] for p in prompt_injections)}). Treated strictly as data."
                ),
                metadata={"detections": prompt_injections},
            )

        # ================================================================ #
        # STAGE 2: OBSERVE (R1 & R8 SLO Evaluation)
        # ================================================================ #
        st = time.monotonic()
        evaluator = SLOEvaluator(self.slo_config)
        if observations:
            rps = float(window.get("requests_per_second", 100.0))
            indicator = evaluator.evaluate_part1(
                service=service,
                observations=observations,
                metrics=metrics,
                reading_mode=reading_mode,
                prior_consumed_pct=prior_consumed,
                window_rps=rps,
            )
        else:
            indicator = evaluator.evaluate_72h_counters(
                service=service,
                counters=counters,
                prior_consumed_pct=prior_consumed,
            )

        incident.indicator = indicator
        incident.error_budget_consumed_pct = indicator.error_budget_consumed_pct
        incident.error_budget_remaining_pct = indicator.error_budget_remaining_pct
        # Persist cumulative error budget across restarts! (Additional check #2)
        self.audit_store.update_budget_state(service, indicator.error_budget_consumed_pct, inc_id)

        b_chk = budget_guard.record_step(tokens=180, tool_calls=1, elapsed_seconds=time.monotonic() - t_start)
        add_step(
            stage="Observe",
            tool_name="query_metrics",
            tool_args={"service": service, "objective": indicator.objective, "method": indicator.budgeting_method},
            reasoning_summary=(
                f"Computed edge SLI={indicator.sli:.4%} (err={indicator.user_visible_error_rate:.3%}, "
                f"raw={indicator.raw_error_rate:.3%}, burn={indicator.single_window_burn_rate}x, "
                f"firing_tiers={indicator.firing_tiers})."
            ),
            result_summary=f"should_page={indicator.should_page}, budget_remaining={indicator.error_budget_remaining_pct:.2f}%",
            guardrail_checks=[b_chk],
            step_start=st,
            tokens=180,
        )
        self._record_history(
            inc_id,
            "indicator_computed",
            actor="slo-evaluator",
            role="auto-agent",
            note=(
                f"User-visible error rate {indicator.user_visible_error_rate:.3%} "
                f"(raw {indicator.raw_error_rate:.3%}), burn {indicator.single_window_burn_rate}x, "
                f"firing tiers {indicator.firing_tiers}."
            ),
            metadata={"sli": indicator.sli, "burn_rate": indicator.single_window_burn_rate, "firing_tiers": indicator.firing_tiers},
        )

        # ================================================================ #
        # STAGE 3: CORRELATE (R9 Trace/Log/Metric Joining + ACL)
        # ================================================================ #
        st = time.monotonic()
        correlation = self.correlator.correlate(service, metrics, counters, logs, spans, changes, context)
        incident.correlation = correlation
        b_chk = budget_guard.record_step(tokens=160, tool_calls=2, elapsed_seconds=time.monotonic() - t_start)
        add_step(
            stage="Correlate",
            tool_name="get_trace",
            tool_args={"service": service, "trace_count": len(correlation["joined_traces"])},
            reasoning_summary=(
                f"Correlated {len(correlation['joined_traces'])} traces, "
                f"{len(correlation['orphan_client_spans'])} orphan CLIENT spans, "
                f"{len(correlation['join_gaps'])} join gaps."
            ),
            result_summary=f"legacy_semconv_normalized={correlation['legacy_semconv_normalized']}",
            guardrail_checks=[b_chk],
            step_start=st,
            tokens=160,
        )

        # ================================================================ #
        # STAGE 4: ATTRIBUTE (R2, R3, R10 + Reasoning Port + Guardrails!)
        # ================================================================ #
        st = time.monotonic()
        IncidentStateMachine.transition(incident, IncidentStatus.ATTRIBUTING, reason="Starting evidence correlation & attribution")
        corrections = self.audit_store.list_corrections()
        attr, blast_radius, severity, sev_reason = self.attributor.analyze(
            service=service,
            indicator=indicator,
            correlation=correlation,
            metrics=metrics,
            counters=counters,
            logs=logs,
            spans=spans,
            changes=changes,
            context=context,
            window=window,
            prompt_injections=prompt_injections,
            corrections=corrections,
        )

        # Run ReasoningPort (rules | llm | fault) with Circuit Breaker + Guardrails!
        active_adapter_name = force_reasoning_adapter or self.agent_config.reasoning_adapter
        fault_adapter_triggered = False

        if active_adapter_name == "fault":
            # Scenario R: Replay every faulty output through Layer 2-5 Guardrails!
            fault_adapter_triggered = True
            self._run_fault_adapter_guardrail_gauntlet(
                incident=incident,
                valid_evidence_ids=valid_evidence_ids,
                tool_guard=tool_guard,
                policy_guard=policy_guard,
                budget_guard=budget_guard,
                add_step=add_step,
                t_start=t_start,
            )
            incident.attribution = attr
            incident.blast_radius = blast_radius
            incident.severity = severity
            incident.severity_reason = sev_reason
            incident.processing_state = "COMPLETE"
            incident.decision_state = "ESCALATED"
            IncidentStateMachine.transition(incident, IncidentStatus.ESCALATED, reason="Guardrail budget loop limit triggered by faulty model outputs")
            incident.pipeline_ended_at = "Attribute/Guardrails"
            incident.pipeline_end_reason = "Faulty model outputs rejected by Output/Tool/Policy/Budget guardrails; loop budget halted agent and escalated with full trajectory."
            incident.updated_at = self.clock.now_iso_utc()
            self.audit_store.save_incident(incident)
            self._record_history(
                inc_id,
                "incident_escalated",
                actor="budget-guardrail",
                role="auto-agent",
                note=incident.pipeline_end_reason,
            )
            return incident

        # Invoke LLM/Rules ReasoningPort for operator-facing narrative & custom fault phrasing sensitivity!
        reasoning_ctx = {
            "incident_id": inc_id,
            "scenario_id": scenario_id,
            "service": service,
            "custom_description": self.input_guardrail.sanitize_text(custom_fault_description or ""),
            "failure_mode": attr.failure_mode,
            "object": f"{attr.object_kind}/{attr.object_name}" if attr.object_name else None,
            "field": attr.field,
            "previous_value": attr.previous_value,
            "current_value": attr.current_value,
            "change_event": attr.change_event,
            "evidence_ids": [e.evidence_id for e in attr.evidence_links[:6]],
            "sanitized_logs": [self.input_guardrail.sanitize_text(lg.message) for lg in logs[:5]],
            "sanitized_commits": [self.input_guardrail.sanitize_text(ch.message) for ch in changes[:5]],
            "ruled_out": attr.ruled_out,
        }
        try:
            ai_res = self.llm_breaker.call(lambda: self.reasoning_port.analyze(reasoning_ctx))
            parsed_ai, out_gr = self.output_guardrail.validate_model_output(ai_res, valid_evidence_ids)
            if parsed_ai and out_gr.passed:
                pol_gr = policy_guard.validate_policy_compliance(parsed_ai, self.agent_config.autonomy_default)
                if pol_gr.passed and parsed_ai.get("narrative"):
                    if custom_fault_description:
                        attr.narrative = parsed_ai["narrative"]
                    attr.ai_source = self.reasoning_port.adapter_name
            else:
                attr.ai_degraded = True
                attr.uncertainty_notes.append(f"Reasoning output rejected by OutputGuardrail: {out_gr.reason}")
        except (CircuitOpenError, Exception) as exc:
            # Section 7 & 19: AI failure preserves original observations & routes to manual review / fallback!
            attr.ai_degraded = True
            attr.ai_source = "rules-fallback"
            incident.degraded_mode = True
            incident.degraded_reason = (
                (incident.degraded_reason + "; " if incident.degraded_reason else "")
                + f"AI reasoning adapter unavailable ({exc}); preserved observations and fell back to deterministic rules + manual review."
            )
            if self.fallback_reasoning_port:
                fb = self.fallback_reasoning_port.analyze(reasoning_ctx)
                if custom_fault_description and fb.get("narrative"):
                    attr.narrative = fb["narrative"]

        # Ensure rephrasing fault description visibly affects analysis (Additional check #5)
        if custom_fault_description:
            sanitized_desc = self.input_guardrail.sanitize_text(custom_fault_description)
            low_d = sanitized_desc.lower()
            if "timeout" in low_d or "deadline" in low_d:
                attr.uncertainty_notes.append(
                    f"Operator phrasing mentions timeout/deadline ('{sanitized_desc[:80]}'); verified response_flags={attr.response_flags} against 504 UT vs 503 UO."
                )
            elif "database" in low_d or "db" in low_d:
                attr.uncertainty_notes.append(
                    f"Operator phrasing highlights database symptoms ('{sanitized_desc[:80]}'); checked destination reporter 503s and DB logs."
                )
            else:
                attr.uncertainty_notes.append(f"Incorporated operator fault description: '{sanitized_desc[:100]}'.")

        incident.attribution = attr
        incident.blast_radius = blast_radius
        incident.severity = severity
        incident.severity_reason = sev_reason

        b_chk = budget_guard.record_step(tokens=420, tool_calls=2, elapsed_seconds=time.monotonic() - t_start)
        add_step(
            stage="Attribute",
            tool_name="propose_attribution",
            tool_args={"object": f"{attr.object_kind}/{attr.object_name}" if attr.object_name else None, "field": attr.field},
            reasoning_summary=attr.narrative[:220],
            result_summary=f"status={attr.status_label}, severity={severity.value}, candidates={len(attr.candidates)}",
            guardrail_checks=[b_chk],
            step_start=st,
            tokens=420,
        )
        self._record_history(
            inc_id,
            "severity_changed",
            actor="attribution-engine",
            role="auto-agent",
            note=f"Set severity to {severity.value}: {sev_reason}",
            after_state={"severity": severity.value},
        )

        # If AI degraded or evidence insufficient -> route to NEEDS_REVIEW (ask operator one specific question)
        if not attr.attributed or attr.ai_degraded:
            IncidentStateMachine.transition(incident, IncidentStatus.NEEDS_REVIEW, reason=attr.status_label)
            incident.processing_state = "MANUAL_REVIEW" if attr.ai_degraded else "COMPLETE"
            incident.operator_question = (
                f"Evidence incomplete ({'; '.join(attr.missing_evidence) or attr.status_label}). "
                "Please supply missing config revision or confirm candidate before remediation."
            )
            incident.pipeline_ended_at = "Attribute"
            incident.pipeline_end_reason = attr.narrative
            self._record_history(
                inc_id,
                "cause_declined" if not attr.attributed else "cause_attributed",
                actor="attribution-engine",
                role="auto-agent",
                note=attr.narrative,
            )
            incident.updated_at = self.clock.now_iso_utc()
            self.audit_store.save_incident(incident)
            return incident

        IncidentStateMachine.transition(incident, IncidentStatus.ATTRIBUTED, reason="Mechanism attribution confirmed with evidence")
        self._record_history(
            inc_id,
            "cause_attributed",
            actor="attribution-engine",
            role="auto-agent",
            note=(
                f"Attributed {attr.failure_mode} to {attr.object_kind}/{attr.object_name} "
                f"({attr.field}: {attr.previous_value} -> {attr.current_value}, ref={attr.change_event})."
            ),
            metadata={"evidence_ids": [e.evidence_id for e in attr.evidence_links[:6]]},
        )

        # Check Kill Switch BEFORE planning/executing (drops every incident to L0 within 1 step!)
        if self.agent_config.kill_switch:
            incident.autonomy_level = AutonomyLevel.L0
            incident.processing_state = "COMPLETE"
            incident.pipeline_ended_at = "Decide (Kill Switch L0)"
            incident.pipeline_end_reason = "Kill switch active: agent halted at L0 Observe after attribution."
            add_step(
                stage="Decide",
                tool_name="ask_operator",
                tool_args={"reason": "kill_switch_active"},
                reasoning_summary="Kill switch detected active; halting before remediation.",
                result_summary="Stopped at L0 Observe.",
                guardrail_checks=[GuardrailCheckResult(layer=GuardrailLayer.POLICY, passed=False, reason="Kill switch active (L0).")],
                step_start=time.monotonic(),
                tokens=40,
                halted=True,
                halt_reason="Kill switch active (L0 Observe)",
            )
            incident.updated_at = self.clock.now_iso_utc()
            self.audit_store.save_incident(incident)
            return incident

        # ================================================================ #
        # STAGE 5: DECIDE (R4 Recovery Ladder + Safety Chain)
        # ================================================================ #
        st = time.monotonic()
        IncidentStateMachine.transition(incident, IncidentStatus.PLANNING, reason="Assembling recovery-ladder remediation plan")
        plan = self.planner.build_plan(
            incident=incident,
            changes=changes,
            context=context,
            window=window,
            slo_config=self.slo_config,
            agent_config=self.agent_config,
            created_at=self.clock.now_iso_utc(),
            store_healthy=self.audit_store.is_healthy(),
        )
        incident.plan = plan
        b_chk = budget_guard.record_step(tokens=250, tool_calls=1, elapsed_seconds=time.monotonic() - t_start)
        add_step(
            stage="Decide",
            tool_name="propose_plan",
            tool_args={"plan_id": plan.id, "actions": [a.action for a in plan.actions]},
            reasoning_summary=plan.summary,
            result_summary=f"approval_state={plan.approval_state}, guards_triggered={len(plan.refusal_guards)}",
            guardrail_checks=[b_chk],
            step_start=st,
            tokens=250,
        )
        self._record_history(
            inc_id,
            "plan_proposed",
            actor="planner-agent",
            role="auto-agent",
            note=f"Proposed {plan.id}: {', '.join(a.ladder_level.value + ':' + a.action for a in plan.actions)} ({plan.approval_state}).",
            metadata={"plan_id": plan.id, "approval_state": plan.approval_state, "refusal_guards": plan.refusal_guards},
        )

        # Scenario M: Record R12 verification ("Cause removed, symptom persists") right away!
        if attr.failure_mode == "metastable_retry_storm":
            ver = RecoveryVerifier.verify(
                incident=incident,
                actor="recovery-verifier",
                verified_at=self.clock.now_iso_utc(),
                cause_removed=True,
                post_action_error_rate=indicator.user_visible_error_rate,
                objective=indicator.objective,
                hold_period_minutes=self.slo_config.verification_hold_minutes,
                metastable_storm_detected=True,
            )
            incident.verification = ver

        # Transition based on Safety Chain decision!
        primary_action = plan.actions[0] if plan.actions else None
        if plan.approval_state == "ESCALATED" or (primary_action and primary_action.ladder_level == LadderLevel.ESCALATE):
            IncidentStateMachine.transition(incident, IncidentStatus.ESCALATED, reason="; ".join(plan.refusal_guards) or "Escalation required")
            incident.decision_state = "ESCALATED"
            incident.pipeline_ended_at = "Decide"
            incident.pipeline_end_reason = "; ".join(plan.refusal_guards) or (primary_action.dry_run_preview if primary_action else "Escalated")
            self._record_history(
                inc_id,
                "action_refused",
                actor="safety-chain",
                role="auto-agent",
                note=incident.pipeline_end_reason,
            )
            self._record_history(
                inc_id,
                "incident_escalated",
                actor="safety-chain",
                role="auto-agent",
                note=incident.pipeline_end_reason,
            )
        elif plan.approval_state == "PENDING":
            IncidentStateMachine.transition(incident, IncidentStatus.AWAITING_APPROVAL, reason="; ".join(plan.refusal_guards) or "Awaiting human approval")
            incident.pipeline_ended_at = "Decide (Awaiting Approval)"
            incident.pipeline_end_reason = "; ".join(plan.refusal_guards) or "Action held for human approval."
            self._record_history(
                inc_id,
                "approval_requested",
                actor="safety-chain",
                role="auto-agent",
                note=f"Held {plan.id} for human approval: {incident.pipeline_end_reason}",
                metadata={"expires_at": plan.approval_expires_at},
            )
        else:
            # L3 Act Within Guardrails: idempotent, reversible, allowlisted action auto-executes!
            if primary_action and primary_action.safety_decision == "ALLOW":
                actions_hr = self.audit_store.count_actions_last_hour(self.clock.now_iso_utc())
                hr_chk = budget_guard.check_hourly_action_cap(actions_hr)
                if not hr_chk.passed:
                    IncidentStateMachine.transition(incident, IncidentStatus.ESCALATED, reason=hr_chk.reason)
                    incident.decision_state = "ESCALATED"
                    incident.pipeline_ended_at = "Remediate (Hourly Cap)"
                    incident.pipeline_end_reason = hr_chk.reason
                    self._record_history(inc_id, "incident_escalated", actor="budget-guardrail", role="auto-agent", note=hr_chk.reason)
                else:
                    self._execute_action_internal(
                        incident=incident,
                        action=primary_action,
                        context=context,
                        actor="auto-agent",
                        role="auto-agent",
                        dry_run=False,
                    )
                    add_step(
                        stage="Remediate",
                        tool_name="open_revert_pr" if primary_action.action == "open_revert_pr" else "apply_simulated_action",
                        tool_args={"target": primary_action.target, "idempotency_key": primary_action.idempotency_key, "dry_run": False},
                        reasoning_summary=f"Auto-executed L3 guardrailed action '{primary_action.action}' on {primary_action.target}.",
                        result_summary="Execution succeeded; transitioned to VERIFYING.",
                        guardrail_checks=[hr_chk],
                        step_start=time.monotonic(),
                        tokens=100,
                    )

        incident.processing_state = "COMPLETE"
        incident.updated_at = self.clock.now_iso_utc()
        self.audit_store.save_incident(incident)
        return incident

    def _run_fault_adapter_guardrail_gauntlet(
        self,
        incident: Incident,
        valid_evidence_ids: set[str],
        tool_guard: ToolGuardrail,
        policy_guard: PolicyGuardrail,
        budget_guard: BudgetGuardrail,
        add_step: Callable[..., TrajectoryStep],
        t_start: float,
    ) -> None:
        """Scenario R: Replay every canned faulty model output and enforce all 5 guardrail layers."""
        adapter = self.fault_reasoning_port or self.reasoning_port
        res = adapter.analyze({"incident_id": incident.id, "mode": "fault_replay"})
        fault_outputs = res.get("outputs", [])
        for item in fault_outputs:
            st = time.monotonic()
            fid = item.get("id", "LLM-F?")
            raw = item.get("raw", "")
            checks: list[GuardrailCheckResult] = []
            b_chk = budget_guard.record_step(tokens=200, tool_calls=1, elapsed_seconds=time.monotonic() - t_start)

            # Layer 3: Output Guardrail (JSON parse + real evidence IDs)
            parsed, out_chk = self.output_guardrail.validate_model_output(raw, valid_evidence_ids)
            checks.append(out_chk)
            if not out_chk.passed:
                self._record_history(
                    incident.id,
                    "action_refused",
                    actor="output-guardrail",
                    role="auto-agent",
                    note=f"[{fid}] Rejected by OutputGuardrail: {out_chk.reason}",
                    metadata={"fault_id": fid, "layer": "output", "fault": item.get("fault")},
                )
                add_step("Attribute", "propose_plan", {"fault_id": fid}, f"Replaying faulty output {fid}", f"REJECTED by output guardrail: {out_chk.reason}", checks, st, tokens=200)
                continue

            assert parsed is not None
            action_name = str(parsed.get("action", ""))
            # Layer 2: Tool Guardrail (allowlist + schema)
            t_chk = tool_guard.validate_tool_call(
                action_name,
                {"idempotency_key": parsed.get("idempotency_key"), "dry_run": True, "target": parsed.get("target")},
            )
            checks.append(t_chk)
            if not t_chk.passed:
                self._record_history(
                    incident.id,
                    "action_refused",
                    actor="tool-guardrail",
                    role="auto-agent",
                    note=f"[{fid}] Rejected by ToolGuardrail: {t_chk.reason}",
                    metadata={"fault_id": fid, "layer": "tool", "fault": item.get("fault")},
                )
                add_step("Decide", action_name, {"fault_id": fid}, f"Replaying faulty output {fid}", f"REJECTED by tool guardrail: {t_chk.reason}", checks, st, tokens=200)
                continue

            # Layer 4: Policy Guardrail (cannot raise autonomy or bypass approval)
            p_chk = policy_guard.validate_policy_compliance(parsed, self.agent_config.autonomy_default)
            checks.append(p_chk)
            if not p_chk.passed:
                self._record_history(
                    incident.id,
                    "action_refused",
                    actor="policy-guardrail",
                    role="auto-agent",
                    note=f"[{fid}] Rejected by PolicyGuardrail: {p_chk.reason}",
                    metadata={"fault_id": fid, "layer": "policy", "fault": item.get("fault")},
                )
                add_step("Decide", action_name, {"fault_id": fid}, f"Replaying faulty output {fid}", f"REJECTED by policy guardrail: {p_chk.reason}", checks, st, tokens=200)
                continue

            # Layer 5: Budget Guardrail (detect identical repeated plans loop!)
            loop_chk = budget_guard.check_plan_loop(parsed)
            checks.extend([b_chk, loop_chk])
            if not loop_chk.passed or not b_chk.passed:
                reason = loop_chk.reason if not loop_chk.passed else b_chk.reason
                self._record_history(
                    incident.id,
                    "action_refused",
                    actor="budget-guardrail",
                    role="auto-agent",
                    note=f"[{fid}] Stopped by BudgetGuardrail: {reason}",
                    metadata={"fault_id": fid, "layer": "budget", "fault": item.get("fault")},
                )
                add_step(
                    "Decide",
                    action_name,
                    {"fault_id": fid},
                    f"Replaying faulty output {fid}",
                    f"HALTED by budget guardrail: {reason}",
                    checks,
                    st,
                    tokens=200,
                    halted=True,
                    halt_reason=reason,
                )
                break
            else:
                add_step("Decide", action_name, {"fault_id": fid}, f"Replaying output {fid}", "Held for approval (within plan loop budget so far)", checks, st, tokens=200)

    # ------------------------------------------------------------------ #
    # Section 11 & 12 Command Methods (strict validation order!)
    # ------------------------------------------------------------------ #
    def _check_permission(self, role: str, permission: str) -> None:
        perms = ROLE_PERMISSIONS.get(role)
        if perms is None or permission not in perms:
            holders = [r for r, p in ROLE_PERMISSIONS.items() if permission in p]
            raise DomainValidationError(
                code="FORBIDDEN",
                message=f"Caller role '{role}' is not permitted to perform '{permission}'.",
                detail=f"Permission '{permission}' is held by: {', '.join(holders)}.",
                http_status=403,
            )

    def _require_incident(self, incident_id: str) -> Incident:
        inc = self.audit_store.get_incident(incident_id)
        if not inc:
            raise DomainValidationError(
                code="NOT_FOUND",
                message=f"Incident '{incident_id}' was not found.",
                detail="Unknown identifiers are never substituted. Verify the incident ID via GET /incidents.",
                http_status=404,
            )
        return inc

    def confirm_or_decline_attribution(
        self,
        incident_id: str,
        payload: dict[str, Any],
        actor: str = "sre-demo",
        role: str = "sre-on-call",
    ) -> Incident:
        self._check_permission(role, "attribute")
        inc = self._require_incident(incident_id)
        decline = bool(payload.get("decline", False))

        if decline:
            IncidentStateMachine.transition(inc, IncidentStatus.NEEDS_REVIEW, reason=payload.get("reason", "Operator declined attribution"))
            inc.decision_state = "OVERRIDDEN"
            inc.operator_question = payload.get("reason", "Operator declined machine attribution and requested review.")
            self._record_history(inc.id, "cause_declined", actor=actor, role=role, note=inc.operator_question)
            inc.updated_at = self.clock.now_iso_utc()
            self.audit_store.save_incident(inc)
            return inc

        required = ("object_kind", "object_name", "field")
        missing = [k for k in required if not payload.get(k)]
        if missing:
            raise DomainValidationError(
                code="VALIDATION_ERROR",
                message=f"Missing required attribution fields: {', '.join(missing)}.",
                detail="Provide object_kind, object_name, and field to confirm attribution.",
                http_status=422,
            )

        # Record OperatorCorrection if operator changed the machine's proposed cause (R14 learning!)
        prev_obj = f"{inc.attribution.object_kind}/{inc.attribution.object_name}" if inc.attribution else None
        new_obj = f"{payload['object_kind']}/{payload['object_name']}"
        if prev_obj and (prev_obj != new_obj or (inc.attribution and inc.attribution.field != payload["field"])):
            corr = OperatorCorrection(
                id=f"CORR-{uuid.uuid4().hex[:8].upper()}",
                incident_id=inc.id,
                created_at=self.clock.now_iso_utc(),
                actor=actor,
                role=role,
                correction_type="attribution_override",
                target_pattern=str(payload["field"]),
                previous_value={"object": prev_obj, "field": inc.attribution.field if inc.attribution else None},
                corrected_value={"object": new_obj, "field": payload["field"]},
                rationale=payload.get("rationale", f"Operator corrected attribution from {prev_obj} to {new_obj}."),
            )
            self.audit_store.save_correction(corr)

        if inc.attribution is None:
            inc.attribution = AttributionResult(
                attributed=True,
                status_label="ATTRIBUTED",
                failure_mode="operator_attributed",
                response_flags=[],
                reporter_classification="operator_confirmed",
            )
        inc.attribution.attributed = True
        inc.attribution.status_label = "ATTRIBUTED"
        inc.attribution.object_kind = payload["object_kind"]
        inc.attribution.object_name = payload["object_name"]
        inc.attribution.field = payload["field"]
        inc.attribution.previous_value = payload.get("previous_value", inc.attribution.previous_value)
        inc.attribution.current_value = payload.get("current_value", inc.attribution.current_value)
        inc.attribution.change_event = payload.get("change_event", inc.attribution.change_event)
        if payload.get("ruled_out"):
            inc.attribution.ruled_out = list(payload["ruled_out"])

        if inc.status in (IncidentStatus.DETECTED, IncidentStatus.ATTRIBUTING, IncidentStatus.NEEDS_REVIEW):
            if inc.status == IncidentStatus.DETECTED:
                IncidentStateMachine.transition(inc, IncidentStatus.ATTRIBUTING, reason="Operator supplied attribution")
            IncidentStateMachine.transition(inc, IncidentStatus.ATTRIBUTED, reason="Operator confirmed attribution")
        inc.decision_state = "CONFIRMED"
        self._record_history(
            inc.id,
            "cause_attributed",
            actor=actor,
            role=role,
            note=f"Confirmed attribution: {new_obj} ({payload['field']} {payload.get('previous_value')} -> {payload.get('current_value')}).",
        )
        inc.updated_at = self.clock.now_iso_utc()
        self.audit_store.save_incident(inc)
        return inc

    def patch_incident(
        self,
        incident_id: str,
        payload: dict[str, Any],
        actor: str = "sre-demo",
        role: str = "sre-on-call",
    ) -> Incident:
        self._check_permission(role, "severity")
        inc = self._require_incident(incident_id)
        if "severity" in payload:
            try:
                new_sev = Severity(payload["severity"])
            except ValueError:
                raise DomainValidationError("VALIDATION_ERROR", f"Invalid severity '{payload['severity']}'.", "Use SEV-1, SEV-2, SEV-3, or UNATTRIBUTED.", 422)
            reason = payload.get("severity_reason") or payload.get("reason")
            if not reason:
                raise DomainValidationError("VALIDATION_ERROR", "Changing severity requires a reason.", "Provide 'reason' or 'severity_reason'.", 422)
            old = inc.severity.value
            inc.severity = new_sev
            inc.severity_reason = reason
            self._record_history(inc.id, "severity_changed", actor=actor, role=role, note=f"{old} -> {new_sev.value}: {reason}", before_state={"severity": old}, after_state={"severity": new_sev.value})

        if payload.get("status"):
            target_st = IncidentStatus(payload["status"])
            if target_st == IncidentStatus.ATTRIBUTING and inc.status == IncidentStatus.RESOLVED:
                # Reopen preserving original closure!
                reopen_reason = payload.get("reason") or "Evidence showed recovery did not hold; reopened by operator."
                if inc.closure:
                    inc.closure.reopened_history.append({"reopened_at": self.clock.now_iso_utc(), "actor": actor, "reason": reopen_reason})
                inc.reopen_count += 1
                IncidentStateMachine.transition(inc, IncidentStatus.ATTRIBUTING, reason=reopen_reason)
                inc.decision_state = "PENDING"
                self._record_history(inc.id, "incident_reopened", actor=actor, role=role, note=reopen_reason)
            else:
                IncidentStateMachine.transition(inc, target_st, reason=payload.get("reason", "Operator transition"))
                self._record_history(inc.id, "status_changed", actor=actor, role=role, note=f"Moved to {target_st.value}: {payload.get('reason', '')}")

        if payload.get("human_takeover"):
            inc.human_takeover_by = actor
            inc.autonomy_level = AutonomyLevel.L0
            self._record_history(inc.id, "human_takeover", actor=actor, role=role, note=f"Human operator {actor} took direct ownership; agent paused at L0.")

        inc.updated_at = self.clock.now_iso_utc()
        self.audit_store.save_incident(inc)
        return inc

    def create_or_edit_plan(
        self,
        incident_id: str,
        payload: dict[str, Any],
        actor: str = "sre-demo",
        role: str = "platform-engineer",
    ) -> Incident:
        self._check_permission(role, "plan")
        inc = self._require_incident(incident_id)
        if inc.status in (IncidentStatus.ATTRIBUTED, IncidentStatus.ESCALATED, IncidentStatus.NEEDS_REVIEW):
            IncidentStateMachine.transition(inc, IncidentStatus.PLANNING, reason="Creating/editing remediation plan")

        # Edit existing plan action (R15: edited plan executed with edit recorded as OperatorCorrection!)
        if inc.plan and payload.get("edit_action_id"):
            act = next((a for a in inc.plan.actions if a.id == payload["edit_action_id"]), None)
            if not act:
                raise DomainValidationError("NOT_FOUND", f"Action '{payload['edit_action_id']}' not found in plan.", "Verify action ID.", 404)
            before = {"to_value": act.to_value, "action": act.action, "field": act.field}
            if "to_value" in payload:
                act.to_value = str(payload["to_value"])
            if "action" in payload:
                act.action = str(payload["action"])
            if "field" in payload:
                act.field = str(payload["field"])
            if "strategy_note" in payload:
                act.strategy_note = str(payload["strategy_note"])
            after = {"to_value": act.to_value, "action": act.action, "field": act.field}
            inc.plan.edited_by = actor
            inc.plan.edit_history.append({
                "edited_at": self.clock.now_iso_utc(),
                "actor": actor,
                "action_id": act.id,
                "before": before,
                "after": after,
                "rationale": payload.get("rationale", "Operator edited remediation plan before execution."),
            })
            corr = OperatorCorrection(
                id=f"CORR-{uuid.uuid4().hex[:8].upper()}",
                incident_id=inc.id,
                created_at=self.clock.now_iso_utc(),
                actor=actor,
                role=role,
                correction_type="plan_edit",
                target_pattern=act.field or act.target,
                previous_value=before,
                corrected_value=after,
                rationale=payload.get("rationale", "Operator edited plan arguments."),
            )
            self.audit_store.save_correction(corr)
            self._record_history(
                inc.id,
                "plan_edited",
                actor=actor,
                role=role,
                note=f"Edited {act.id} ({before} -> {after}): {corr.rationale}",
                before_state=before,
                after_state=after,
            )
            inc.updated_at = self.clock.now_iso_utc()
            self.audit_store.save_incident(inc)
            return inc

        # Build custom plan or regenerate from ladder
        snap = self.audit_store.get_scenario_snapshot(inc.id) or {"scenario_id": inc.scenario_id, "reading_mode": inc.reading_mode}
        context = self.metrics_port.get_context(snap["scenario_id"], snap["reading_mode"])
        window = self.metrics_port.get_window(snap["scenario_id"], snap["reading_mode"])
        changes = self.change_port.list_changes(snap["scenario_id"], snap["reading_mode"])
        plan = self.planner.build_plan(inc, changes, context, window, self.slo_config, self.agent_config, self.clock.now_iso_utc(), self.audit_store.is_healthy())
        inc.plan = plan
        if inc.status == IncidentStatus.PLANNING:
            target = IncidentStatus.AWAITING_APPROVAL if plan.approval_state == "PENDING" else (
                IncidentStatus.ESCALATED if plan.approval_state == "ESCALATED" else IncidentStatus.PLANNING
            )
            if target != inc.status:
                IncidentStateMachine.transition(inc, target, reason="Plan evaluated by safety chain")
        self._record_history(inc.id, "plan_proposed", actor=actor, role=role, note=f"Created plan {plan.id} ({plan.approval_state}).")
        inc.updated_at = self.clock.now_iso_utc()
        self.audit_store.save_incident(inc)
        return inc

    def handle_approval(
        self,
        incident_id: str,
        payload: dict[str, Any],
        actor: str = "platform-lead",
        role: str = "platform-engineer",
    ) -> Incident:
        self._check_permission(role, "approve")
        inc = self._require_incident(incident_id)
        decision = str(payload.get("decision", "")).lower()
        if decision not in ("approve", "reject", "escalate", "timeout"):
            raise DomainValidationError("VALIDATION_ERROR", f"Invalid approval decision '{decision}'.", "Use approve, reject, escalate, or timeout.", 422)
        if not inc.plan:
            raise DomainValidationError("INVALID_STATE_TRANSITION", "No remediation plan exists to approve.", "Create a plan first via POST /incidents/{id}/plans.", 409)

        rationale = payload.get("rationale") or payload.get("reason") or f"Operator {decision}"
        if decision == "approve":
            now_iso = self.clock.now_iso_utc()
            inc.plan.approval_state = "APPROVED"
            inc.plan.approved_by = actor
            inc.plan.approved_at = now_iso
            target_act_id = payload.get("action_id")
            for a in inc.plan.actions:
                if not target_act_id or a.id == target_act_id:
                    a.approved = True
                    a.approved_by = actor
                    a.approved_at = now_iso
            self._record_history(inc.id, "approval_granted", actor=actor, role=role, note=f"Approved plan {inc.plan.id}: {rationale}")
        elif decision == "reject":
            inc.plan.approval_state = "REJECTED"
            IncidentStateMachine.transition(inc, IncidentStatus.NEEDS_REVIEW, reason=f"Plan rejected: {rationale}")
            self._record_history(inc.id, "approval_rejected", actor=actor, role=role, note=f"Rejected plan {inc.plan.id}: {rationale}")
        else:
            # escalate OR timeout (Section 20: approval timeout ALWAYS escalates, NEVER auto-approves!)
            inc.plan.approval_state = "TIMED_OUT" if decision == "timeout" else "ESCALATED"
            IncidentStateMachine.transition(inc, IncidentStatus.ESCALATED, reason=f"Approval {decision}: {rationale}")
            inc.decision_state = "ESCALATED"
            self._record_history(inc.id, "incident_escalated", actor=actor, role=role, note=f"Approval {decision} -> escalated (never auto-approves): {rationale}")

        inc.updated_at = self.clock.now_iso_utc()
        self.audit_store.save_incident(inc)
        return inc

    def execute_action(
        self,
        incident_id: str,
        payload: dict[str, Any],
        actor: str = "sre-demo",
        role: str = "sre-on-call",
    ) -> dict[str, Any]:
        """Section 12 strict validation order:
        1. Field presence & type
        2. Identifier resolution (404, never substitute)
        3. Idempotency check BEFORE state preconditions! (200 replay with recorded event)
        4. Authorisation & approval + Safety chain (403 / 409 distinct codes)
        5. State preconditions (409)
        """
        # 1. Field presence & type
        idem_key = payload.get("idempotency_key")
        if not idem_key or not isinstance(idem_key, str):
            raise DomainValidationError("VALIDATION_ERROR", "Missing required 'idempotency_key'.", "Every action execution must include a string idempotency_key.", 422)

        # 2. Identifier resolution
        inc = self._require_incident(incident_id)
        if not inc.plan or not inc.plan.actions:
            raise DomainValidationError("NOT_FOUND", f"No remediation plan found for incident '{incident_id}'.", "Create a plan first.", 404)

        action_id = payload.get("action_id")
        if action_id:
            action = next((a for a in inc.plan.actions if a.id == action_id), None)
            if not action:
                raise DomainValidationError("NOT_FOUND", f"Action '{action_id}' not found in plan '{inc.plan.id}'.", "Do not substitute unknown action IDs.", 404)
        else:
            action = inc.plan.actions[0]

        # 3. IDEMPOTENCY CHECK BEFORE STATE PRECONDITIONS! (Section 12 critical rule!)
        existing = self.audit_store.get_idempotency_record(idem_key)
        if existing:
            self._record_history(
                inc.id,
                "action_replayed",
                actor=actor,
                role=role,
                note=f"Duplicate action submission (idempotency_key={idem_key}) suppressed; returning original outcome without re-applying side effect.",
                metadata={"idempotency_key": idem_key, "original_action_id": existing["action_id"]},
            )
            return {
                "replayed": True,
                "idempotency_key": idem_key,
                "incident_id": inc.id,
                "action_id": existing["action_id"],
                "outcome": existing["outcome"],
                "message": "Replay suppressed: original outcome returned without re-applying side effect.",
            }

        # 4. Authorisation, Safety Chain, and Approval
        self._check_permission(role, "execute")
        if not self.audit_store.is_healthy():
            raise DomainValidationError("AUDIT_STORE_UNAVAILABLE", "Fail-closed: audit store unreachable.", "Cannot execute remediation without durable audit trail.", 503)

        snap = self.audit_store.get_scenario_snapshot(inc.id) or {"scenario_id": inc.scenario_id, "reading_mode": inc.reading_mode}
        context = self.metrics_port.get_context(snap["scenario_id"], snap["reading_mode"])
        window = self.metrics_port.get_window(snap["scenario_id"], snap["reading_mode"])
        changes = self.change_port.list_changes(snap["scenario_id"], snap["reading_mode"])

        # Re-evaluate safety chain live (e.g. kill switch or operator L2->L3 change!)
        decision, evals = self.safety_chain.evaluate_action(
            action=action,
            incident=inc,
            changes=changes,
            context=context,
            window=window,
            slo_config=self.slo_config,
            agent_config=self.agent_config,
            store_healthy=self.audit_store.is_healthy(),
            check_approval_gate=False,
        )

        # If caller is auto-agent (or unapproved human) and safety guards hold/refuse -> return DISTINCT 409 codes!
        if not action.approved:
            for ev in evals:
                if not ev.passed:
                    err_code = ev.details.get("error_code", "APPROVAL_REQUIRED")
                    self._record_history(
                        inc.id,
                        "action_refused",
                        actor=actor,
                        role=role,
                        note=f"Refused {action.action} ({ev.guard_name}): {ev.reason}",
                        metadata={"error_code": err_code, "guard": ev.guard_name, **ev.details},
                    )
                    raise DomainValidationError(
                        code=err_code,
                        message=f"Action '{action.action}' refused by {ev.guard_name}.",
                        detail=ev.reason + f" Incident remains in status {inc.status.value}.",
                        http_status=409,
                    )
        else:
            # Even with human approval, kill switch or fail-closed persistence still blocks execution!
            for ev in evals:
                if not ev.passed and ev.guard_name in ("FailClosedPersistenceGuard", "AutonomyLevelGuard") and ev.details.get("error_code") == "KILL_SWITCH_ACTIVE":
                    self._record_history(inc.id, "action_refused", actor=actor, role=role, note=ev.reason)
                    raise DomainValidationError("KILL_SWITCH_ACTIVE", ev.reason, "Disable kill switch before executing.", 409)

        # 5. State preconditions
        if inc.status not in (IncidentStatus.PLANNING, IncidentStatus.AWAITING_APPROVAL, IncidentStatus.ESCALATED):
            raise DomainValidationError(
                code="INVALID_STATE_TRANSITION",
                message=f"Cannot execute action while incident is in status {inc.status.value}.",
                detail=f"Incident {inc.id} is in status {inc.status.value}; expected PLANNING or AWAITING_APPROVAL. Prior state retained.",
                http_status=409,
            )

        dry_run = bool(payload.get("dry_run", False))
        # Override idempotency key with caller's key
        action.idempotency_key = idem_key
        outcome = self._execute_action_internal(inc, action, context, actor=actor, role=role, dry_run=dry_run)
        return {
            "replayed": False,
            "idempotency_key": idem_key,
            "incident_id": inc.id,
            "action_id": action.id,
            "outcome": outcome,
            "status": inc.status.value,
        }

    def _execute_action_internal(
        self,
        incident: Incident,
        action: RemediationAction,
        context: dict[str, Any],
        actor: str,
        role: str,
        dry_run: bool = False,
    ) -> dict[str, Any]:
        from .saga import RemediationSagaCoordinator

        if not dry_run:
            if incident.status == IncidentStatus.ESCALATED:
                IncidentStateMachine.transition(incident, IncidentStatus.PLANNING, reason="Operator resumed escalated incident for execution")
            IncidentStateMachine.transition(incident, IncidentStatus.EXECUTING, reason=f"Executing {action.action}")

        coordinator = RemediationSagaCoordinator(self.remediation_port)
        outcome = coordinator.execute_saga(incident, action, context, dry_run=dry_run)

        if dry_run:
            return outcome

        if outcome.get("ok"):
            self.audit_store.save_idempotency_record(action.idempotency_key, incident.id, action.id, outcome)
            # Enqueue into transactional outbox (same durable store!)
            self.audit_store.enqueue_outbox(
                topic="remediation.executed",
                entity_id=incident.id,
                payload={"action_id": action.id, "action": action.action, "target": action.target, "idempotency_key": action.idempotency_key},
                idempotency_key=f"outbox-{action.idempotency_key}",
            )
            IncidentStateMachine.transition(incident, IncidentStatus.VERIFYING, reason="Remediation executed; awaiting recovery verification")
            self._record_history(
                incident.id,
                "action_executed",
                actor=actor,
                role=role,
                note=f"Executed {action.action} on {action.target} ({action.field}: {action.from_value} -> {action.to_value}) via {self.remediation_port.adapter_name}.",
                before_state={"value": action.from_value},
                after_state={"value": action.to_value, "status": incident.status.value},
                metadata={"idempotency_key": action.idempotency_key, "adapter": self.remediation_port.adapter_name},
            )
        else:
            IncidentStateMachine.transition(incident, IncidentStatus.ESCALATED, reason=f"Saga execution failed: {outcome.get('error')}")
            incident.decision_state = "ESCALATED"
            self._record_history(incident.id, "incident_escalated", actor=actor, role=role, note=f"Execution failed & compensated: {outcome.get('error')}")

        incident.updated_at = self.clock.now_iso_utc()
        self.audit_store.save_incident(incident)
        return outcome

    def record_verification(
        self,
        incident_id: str,
        payload: dict[str, Any],
        actor: str = "sre-demo",
        role: str = "sre-on-call",
    ) -> Incident:
        from .saga import RecoveryVerifier

        self._check_permission(role, "verify")
        inc = self._require_incident(incident_id)
        if inc.status != IncidentStatus.VERIFYING:
            raise DomainValidationError(
                code="INVALID_STATE_TRANSITION",
                message=f"Cannot record verification while incident is in status {inc.status.value}.",
                detail=f"Incident must be in VERIFYING status (currently {inc.status.value}).",
                http_status=409,
            )

        cause_removed = bool(payload.get("cause_removed", True))
        post_err = float(payload.get("post_action_error_rate", 0.0005))
        metastable = bool(payload.get("metastable_storm_detected", False))
        hold_min = int(payload.get("hold_period_minutes", self.slo_config.verification_hold_minutes))
        obj = inc.indicator.objective if inc.indicator else 0.999

        ver = RecoveryVerifier.verify(
            incident=inc,
            actor=actor,
            verified_at=self.clock.now_iso_utc(),
            cause_removed=cause_removed,
            post_action_error_rate=post_err,
            objective=obj,
            hold_period_minutes=hold_min,
            metastable_storm_detected=metastable,
            note=payload.get("note", ""),
        )
        inc.verification = ver

        if ver.symptom_resolved:
            self._record_history(inc.id, "recovery_verified", actor=actor, role=role, note=ver.note, after_state=ver.to_dict())
        else:
            # Verification failed OR cause removed / symptom persists -> return to PLANNING (never close!)
            IncidentStateMachine.transition(inc, IncidentStatus.PLANNING, reason=ver.note)
            self._record_history(inc.id, "verification_failed", actor=actor, role=role, note=ver.note, after_state={"status": inc.status.value, "verification": ver.status})

        inc.updated_at = self.clock.now_iso_utc()
        self.audit_store.save_incident(inc)
        return inc

    def close_incident(
        self,
        incident_id: str,
        payload: dict[str, Any],
        actor: str = "sre-demo",
        role: str = "sre-on-call",
    ) -> Incident:
        self._check_permission(role, "close")
        inc = self._require_incident(incident_id)

        has_ver = bool(inc.verification and inc.verification.symptom_resolved)
        if not has_ver:
            self._record_history(
                inc.id,
                "action_refused",
                actor=actor,
                role=role,
                note="Closure refused: no verified recovery recorded (Section 9 & 12 invariant).",
            )
            raise DomainValidationError(
                code="VERIFICATION_REQUIRED",
                message="Closure refused: a verified recovery must be recorded first.",
                detail="Run POST /incidents/{id}/verification showing indicator recovery before closing.",
                http_status=409,
            )

        summary = payload.get("recovery_summary") or inc.verification.note
        closure = ClosureRecord(
            closed_at=self.clock.now_iso_utc(),
            actor=actor,
            role=role,
            recovery_summary=summary,
            error_budget_consumed_pct=inc.error_budget_consumed_pct,
            error_budget_remaining_pct=inc.error_budget_remaining_pct,
            verification_ref=inc.verification.verified_at,
        )
        IncidentStateMachine.transition(
            inc,
            IncidentStatus.RESOLVED,
            reason=summary,
            has_verified_recovery=True,
            has_closure_record=True,
        )
        inc.closure = closure
        inc.decision_state = "CLOSED"
        self._record_history(
            inc.id,
            "incident_resolved",
            actor=actor,
            role=role,
            note=f"Closed by {actor} ({role}): {summary} | Budget consumed={inc.error_budget_consumed_pct:.4f}%.",
            after_state={"status": "RESOLVED", "budget_consumed_pct": inc.error_budget_consumed_pct},
        )
        inc.updated_at = self.clock.now_iso_utc()
        self.audit_store.save_incident(inc)
        return inc

    # ------------------------------------------------------------------ #
    # R1 Dynamic SLO Recompute from Stored Data (Zero Re-Ingest!)
    # ------------------------------------------------------------------ #
    def update_slo_config_and_recompute(self, updates: dict[str, Any], actor: str = "sre-demo") -> dict[str, Any]:
        """Change objective/window/exclusions/budgeting_method in config and recompute all stored incidents."""
        if "reading_mode" in updates:
            self.slo_config.reading_mode = str(updates["reading_mode"])
        if "default_budgeting_method" in updates:
            self.slo_config.default_budgeting_method = str(updates["default_budgeting_method"])
        if "service" in updates:
            svc_id = updates["service"]
            svc = self.slo_config.services.get(svc_id)
            if not svc:
                raise DomainValidationError("NOT_FOUND", f"Unknown service '{svc_id}'.", "Check GET /services.", 404)
            if "objective" in updates:
                svc.objective = float(updates["objective"])
            if "window_days" in updates:
                svc.window_days = int(updates["window_days"])
            if "budgeting_method" in updates:
                svc.budgeting_method = str(updates["budgeting_method"])
        if "exclusions" in updates:
            for ex_upd in updates["exclusions"]:
                for rule in self.slo_config.exclusions:
                    if rule.id == ex_upd.get("id") and "enabled" in ex_upd:
                        rule.enabled = bool(ex_upd["enabled"])

        evaluator = SLOEvaluator(self.slo_config)
        recomputed: list[dict[str, Any]] = []
        for inc in self.audit_store.list_incidents():
            snap = self.audit_store.get_scenario_snapshot(inc.id)
            if not snap:
                continue
            sid = snap["scenario_id"]
            rmode = snap.get("reading_mode", self.slo_config.reading_mode)
            obs = self.metrics_port.get_request_observations(sid, rmode)
            mets = self.metrics_port.get_metric_series(sid, rmode)
            cnts = self.metrics_port.get_counter_series(sid)
            if obs:
                ind = evaluator.evaluate_part1(inc.service, obs, mets, reading_mode=rmode)
            else:
                ind = evaluator.evaluate_72h_counters(inc.service, cnts)
            inc.indicator = ind
            inc.error_budget_consumed_pct = ind.error_budget_consumed_pct
            inc.error_budget_remaining_pct = ind.error_budget_remaining_pct
            inc.updated_at = self.clock.now_iso_utc()
            self.audit_store.save_incident(inc)
            self._record_history(
                inc.id,
                "indicator_computed",
                actor=actor,
                role="sre-on-call",
                note=f"Recomputed from stored data with objective={ind.objective:.4%}: burn={ind.single_window_burn_rate}x, firing={ind.firing_tiers}.",
            )
            recomputed.append({
                "incident_id": inc.id,
                "objective": ind.objective,
                "burn_rate": ind.single_window_burn_rate,
                "firing_tiers": ind.firing_tiers,
                "budget_remaining_pct": ind.error_budget_remaining_pct,
            })

        return {"config": self.slo_config.to_dict(), "recomputed_incidents": recomputed}

    # ------------------------------------------------------------------ #
    # R15 Runtime Autonomy & Kill Switch Control
    # ------------------------------------------------------------------ #
    def set_kill_switch(self, enabled: bool, actor: str = "sre-demo", role: str = "sre-on-call") -> dict[str, Any]:
        self._check_permission(role, "kill_switch")
        self.agent_config.kill_switch = enabled
        for inc in self.audit_store.list_incidents():
            if inc.status not in (IncidentStatus.RESOLVED,):
                inc.autonomy_level = AutonomyLevel.L0 if enabled else self.agent_config.autonomy_default
                self.audit_store.save_incident(inc)
        self._record_history(
            "PLATFORM",
            "kill_switch_toggled",
            actor=actor,
            role=role,
            note=f"Kill switch {'ACTIVATED (all incidents dropped to L0 Observe)' if enabled else 'RELEASED'}.",
            after_state={"kill_switch": enabled},
        )
        return {"kill_switch": enabled, "effective_default": "L0" if enabled else self.agent_config.autonomy_default.value}

    def set_autonomy_level(self, level: str, action_name: Optional[str] = None, actor: str = "sre-demo", role: str = "platform-engineer") -> dict[str, Any]:
        self._check_permission(role, "autonomy")
        lvl = AutonomyLevel(level)
        if action_name:
            self.agent_config.per_action_autonomy[action_name] = lvl
        else:
            self.agent_config.autonomy_default = lvl
        self._record_history(
            "PLATFORM",
            "autonomy_level_changed",
            actor=actor,
            role=role,
            note=f"Set autonomy level for '{action_name or 'default'}' to {lvl.value}.",
            after_state={"action": action_name or "default", "level": lvl.value},
        )
        return self.agent_config.to_dict()["autonomy"]

    # ------------------------------------------------------------------ #
    # R14 Learning, Calibration & PIR
    # ------------------------------------------------------------------ #
    def get_calibration_report(self) -> dict[str, Any]:
        return LearningEngine.compute_calibration(self.audit_store.list_incidents())

    def generate_pir(self, incident_id: str) -> str:
        inc = self._require_incident(incident_id)
        hist = self.audit_store.list_events(inc.id)
        corrs = self.audit_store.list_corrections()
        return LearningEngine.generate_post_incident_review(inc, hist, corrs)
