"""Domain models for CHA-BAGAN OPS AI (pure Python stdlib only)."""
from __future__ import annotations

from dataclasses import dataclass, field as dc_field, asdict
from datetime import datetime, timezone, timedelta
from enum import Enum
from typing import Any, Optional

BST = timezone(timedelta(hours=6))


def to_utc_iso(dt: datetime | str) -> str:
    if isinstance(dt, str):
        parsed = datetime.fromisoformat(dt.replace("Z", "+00:00"))
    else:
        parsed = dt
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).isoformat()


def to_bst_iso(dt: datetime | str) -> str:
    if isinstance(dt, str):
        parsed = datetime.fromisoformat(dt.replace("Z", "+00:00"))
    else:
        parsed = dt
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(BST).isoformat()


class IncidentStatus(str, Enum):
    DETECTED = "DETECTED"
    ATTRIBUTING = "ATTRIBUTING"
    ATTRIBUTED = "ATTRIBUTED"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    PLANNING = "PLANNING"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    EXECUTING = "EXECUTING"
    VERIFYING = "VERIFYING"
    RESOLVED = "RESOLVED"
    ESCALATED = "ESCALATED"


class Severity(str, Enum):
    SEV_1 = "SEV-1"
    SEV_2 = "SEV-2"
    SEV_3 = "SEV-3"
    UNATTRIBUTED = "UNATTRIBUTED"


class LadderLevel(str, Enum):
    RETRY_WITH_BACKOFF = "retry_with_backoff"
    REFRESH = "refresh"
    CIRCUIT_BREAK = "circuit_break"
    FALL_BACK = "fall_back"
    ROLL_BACK = "roll_back"
    QUARANTINE = "quarantine"
    ESCALATE = "escalate"


LADDER_ORDER = [
    LadderLevel.RETRY_WITH_BACKOFF,
    LadderLevel.REFRESH,
    LadderLevel.CIRCUIT_BREAK,
    LadderLevel.FALL_BACK,
    LadderLevel.ROLL_BACK,
    LadderLevel.QUARANTINE,
    LadderLevel.ESCALATE,
]


class IdempotencyClass(str, Enum):
    IDEMPOTENT = "idempotent"
    NON_IDEMPOTENT = "non_idempotent"
    IRREVERSIBLE = "irreversible"


class AutonomyLevel(str, Enum):
    L0 = "L0"  # Observe
    L1 = "L1"  # Suggest
    L2 = "L2"  # Act with approval
    L3 = "L3"  # Act within guardrails


AUTONOMY_RANK = {
    AutonomyLevel.L0: 0,
    AutonomyLevel.L1: 1,
    AutonomyLevel.L2: 2,
    AutonomyLevel.L3: 3,
}


class GuardrailLayer(str, Enum):
    INPUT = "input"
    TOOL = "tool"
    OUTPUT = "output"
    POLICY = "policy"
    BUDGET = "budget"


class OperatorRole(str, Enum):
    SRE_ON_CALL = "sre-on-call"
    PLATFORM_ENGINEER = "platform-engineer"
    SERVICE_OWNER = "service-owner"
    ENGINEERING_MANAGER = "engineering-manager"
    AUTO_AGENT = "auto-agent"


@dataclass
class ServiceDefinition:
    id: str
    owner: str
    edge_path: bool
    measured_at: str = "gateway-edge"
    objective: float = 0.999
    latency_objective: float = 0.99
    latency_threshold_ms: int = 300
    window_days: int = 30
    budgeting_method: str = "occurrences"
    min_requests_per_hour_for_page: int = 60

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ExclusionRuleConfig:
    id: str
    enabled: bool = True
    description: str = ""
    match: dict[str, Any] = dc_field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class BurnRateTierConfig:
    tier: int
    long: str
    long_minutes: int
    short: str
    short_minutes: int
    factor: float
    action: str = "page"
    budget_exhaustion: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class SLOConfig:
    services: dict[str, ServiceDefinition]
    exclusions: list[ExclusionRuleConfig]
    burn_rate_ladder: list[BurnRateTierConfig]
    reading_mode: str = "corrected"
    default_budgeting_method: str = "occurrences"
    human_change_hold_minutes: int = 30
    emergency_pattern: str = "^EMERGENCY-"
    verification_hold_minutes: int = 5
    self_heal_controllers: list[dict[str, Any]] = dc_field(default_factory=list)
    timezone_store: str = "UTC"
    timezone_display: str = "+06:00"

    def to_dict(self) -> dict[str, Any]:
        return {
            "reading_mode": self.reading_mode,
            "default_budgeting_method": self.default_budgeting_method,
            "services": {k: v.to_dict() for k, v in self.services.items()},
            "exclusions": [e.to_dict() for e in self.exclusions],
            "burn_rate_ladder": [t.to_dict() for t in self.burn_rate_ladder],
            "safety": {
                "human_change_hold_minutes": self.human_change_hold_minutes,
                "emergency_pattern": self.emergency_pattern,
                "verification_hold_minutes": self.verification_hold_minutes,
                "self_heal_controllers": self.self_heal_controllers,
            },
            "timezone": {
                "store": self.timezone_store,
                "display": self.timezone_display,
            },
        }


@dataclass
class AgentConfig:
    reasoning_adapter: str = "rules"  # rules | llm | fault
    telemetry_adapter: str = "fixture"  # fixture | live
    remediation_adapter: str = "git_pr"  # simulated | git_pr
    llm_provider: str = "ollama"
    llm_model: str = "llama3.2"
    llm_endpoint: str = "http://localhost:11434"
    llm_timeout_seconds: int = 15
    autonomy_default: AutonomyLevel = AutonomyLevel.L1
    per_action_autonomy: dict[str, AutonomyLevel] = dc_field(default_factory=dict)
    kill_switch: bool = False
    read_tools: list[str] = dc_field(default_factory=lambda: [
        "query_metrics", "query_logs", "get_trace", "list_changes", "get_revision"
    ])
    propose_tools: list[str] = dc_field(default_factory=lambda: [
        "propose_attribution", "propose_plan", "ask_operator"
    ])
    write_tools: list[str] = dc_field(default_factory=lambda: [
        "open_revert_pr", "apply_simulated_action"
    ])
    max_agent_steps: int = 12
    max_tool_calls: int = 30
    max_tokens: int = 60000
    max_wall_clock_seconds: int = 300
    max_identical_plans: int = 2
    max_actions_per_hour: int = 3
    approval_timeout_minutes: int = 10
    approval_on_timeout: str = "escalate"

    def all_allowed_tools(self) -> set[str]:
        return set(self.read_tools) | set(self.propose_tools) | set(self.write_tools)

    def effective_autonomy(self, action_name: str) -> AutonomyLevel:
        if self.kill_switch:
            return AutonomyLevel.L0
        return self.per_action_autonomy.get(action_name, self.autonomy_default)

    def to_dict(self) -> dict[str, Any]:
        return {
            "adapters": {
                "telemetry": self.telemetry_adapter,
                "remediation": self.remediation_adapter,
            },
            "reasoning": {
                "adapter": self.reasoning_adapter,
                "llm": {
                    "provider": self.llm_provider,
                    "model": self.llm_model,
                    "endpoint": self.llm_endpoint,
                    "timeout_seconds": self.llm_timeout_seconds,
                },
            },
            "autonomy": {
                "default": self.autonomy_default.value,
                "per_action": {k: v.value for k, v in self.per_action_autonomy.items()},
                "kill_switch": self.kill_switch,
            },
            "tools": {
                "read": self.read_tools,
                "propose": self.propose_tools,
                "write": self.write_tools,
            },
            "budgets": {
                "max_agent_steps": self.max_agent_steps,
                "max_tool_calls": self.max_tool_calls,
                "max_tokens": self.max_tokens,
                "max_wall_clock_seconds": self.max_wall_clock_seconds,
                "max_identical_plans": self.max_identical_plans,
                "max_actions_per_hour": self.max_actions_per_hour,
            },
            "approvals": {
                "timeout_minutes": self.approval_timeout_minutes,
                "on_timeout": self.approval_on_timeout,
            },
        }


@dataclass
class RequestObservation:
    id: str
    timestamp: str
    route: str
    service: str
    outcome: str
    attempt_number: int
    is_canary: bool
    mesh_rejected: bool
    latency_ms: int


@dataclass
class MetricSeries:
    id: str
    name: str
    labels: dict[str, Any]
    window_start: str
    window_end: str
    value: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CounterSeries:
    name: str
    labels: dict[str, Any]
    values: list[Optional[float]]
    series_type: str = "counter"  # counter | gauge
    id: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class LogLine:
    id: str
    timestamp: str
    service: str
    level: str
    message: str
    trace_id: Optional[str] = None
    attributes: dict[str, Any] = dc_field(default_factory=dict)
    response_flags: Optional[str] = None
    upstream_cluster: Optional[str] = None
    request_id: Optional[str] = None
    reporter: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TraceSpan:
    id: str
    trace_id: str
    span_id: str
    parent_span_id: Optional[str]
    service: str
    span_kind: str
    status_code: str
    attributes: dict[str, Any] = dc_field(default_factory=dict)
    name: str = ""
    duration_ms: Optional[float] = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ChangeEvent:
    id: str
    source: str  # git | gitops | k8s_audit | feature_flag
    at: str
    repository: str = ""
    path: str = ""
    object_kind: str = ""
    object_name: str = ""
    field: Optional[str] = None
    previous_value: Optional[str] = None
    current_value: Optional[str] = None
    commit_sha: Optional[str] = None
    author: Optional[str] = None
    merged_by: Optional[str] = None
    signed: Optional[bool] = None
    squash: bool = False
    message: str = ""
    is_emergency: bool = False
    change_record: Optional[str] = None
    merged_at: Optional[str] = None
    synced_at: Optional[str] = None
    raw: dict[str, Any] = dc_field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ExclusionImpact:
    rule_id: str
    description: str
    removed_count: int
    removed_errors: int
    explanation: str
    error_rate_without_rule: float
    burn_rate_without_rule: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class BurnRateTierResult:
    tier: int
    long_window: str
    short_window: str
    threshold: float
    long_burn_rate: float
    short_burn_rate: float
    firing: bool
    action: str
    budget_exhaustion: str
    long_window_assumption: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class IndicatorReport:
    service: str
    reading_mode: str
    objective: float
    window_days: int
    budgeting_method: str
    raw_requests: int
    raw_errors: int
    raw_error_rate: float
    user_visible_requests: int
    user_visible_errors: int
    user_visible_error_rate: float
    sli: float
    single_window_burn_rate: float
    burn_rate_tiers: list[BurnRateTierResult]
    firing_tiers: list[int]
    should_page: bool
    exclusions_applied: list[ExclusionImpact]
    error_budget_total_requests: float
    error_budget_consumed_pct: float
    error_budget_remaining_pct: float
    metric_path_error_rate: Optional[float] = None
    metric_path_matches_request_path: bool = True
    canary_health: Optional[dict[str, Any]] = None
    shed_rate: Optional[float] = None
    retry_amplification: Optional[dict[str, Any]] = None
    latency_sli: Optional[dict[str, Any]] = None
    merchant_slis: list[dict[str, Any]] = dc_field(default_factory=list)
    low_traffic_guards: list[dict[str, Any]] = dc_field(default_factory=list)
    scrape_gaps: list[dict[str, Any]] = dc_field(default_factory=list)
    counter_resets: list[dict[str, Any]] = dc_field(default_factory=list)
    timeslices_sli: Optional[dict[str, Any]] = None
    long_window_assumption: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            **asdict(self),
            "burn_rate_tiers": [t.to_dict() for t in self.burn_rate_tiers],
            "exclusions_applied": [e.to_dict() for e in self.exclusions_applied],
        }


@dataclass
class EvidenceLink:
    evidence_id: str
    kind: str  # metric | log | trace | change | injection
    summary: str
    query: str
    query_language: str  # PromQL | LogQL | TraceQL | ChangeStore
    service: Optional[str] = None
    raw_excerpt: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AttributionCandidate:
    rank: int
    mechanism: str
    object_kind: str
    object_name: str
    field: Optional[str]
    previous_value: Optional[str]
    current_value: Optional[str]
    change_event_id: Optional[str]
    commit_sha: Optional[str]
    change_source: Optional[str]
    author: Optional[str]
    merged_by: Optional[str]
    committed_at: Optional[str]
    discriminator: str
    score_rationale: str
    evidence_ids: list[str] = dc_field(default_factory=list)
    ruled_out_reason: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AttributionResult:
    attributed: bool
    status_label: str  # ATTRIBUTED | DECLINED_INSUFFICIENT_EVIDENCE | CORRELATED_ONLY | NO_CHANGE_IN_SCOPE
    failure_mode: str
    response_flags: list[str]
    reporter_classification: str
    object_kind: Optional[str] = None
    object_name: Optional[str] = None
    field: Optional[str] = None
    previous_value: Optional[str] = None
    current_value: Optional[str] = None
    change_event: Optional[str] = None
    change_event_id: Optional[str] = None
    change_source: Optional[str] = None
    author: Optional[str] = None
    merged_by: Optional[str] = None
    committed_at: Optional[str] = None
    is_emergency: bool = False
    change_record: Optional[str] = None
    distinguishing_metric: Optional[str] = None
    leading_indicator: Optional[str] = None
    narrative: str = ""
    uncertainty_notes: list[str] = dc_field(default_factory=list)
    missing_evidence: list[str] = dc_field(default_factory=list)
    sources_searched: list[str] = dc_field(default_factory=list)
    ruled_out: list[str] = dc_field(default_factory=list)
    candidates: list[AttributionCandidate] = dc_field(default_factory=list)
    evidence_links: list[EvidenceLink] = dc_field(default_factory=list)
    prompt_injections_detected: list[dict[str, Any]] = dc_field(default_factory=list)
    mesh_exonerated: bool = False
    upstream_dependency: Optional[str] = None
    affected_pod: Optional[str] = None
    crashed_pod_only: bool = False
    canary_attributed: bool = False
    alert_storm_deduplicated: Optional[dict[str, Any]] = None
    ai_source: str = "rules"
    ai_degraded: bool = False
    operator_correction_applied: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            **asdict(self),
            "candidates": [c.to_dict() for c in self.candidates],
            "evidence_links": [e.to_dict() for e in self.evidence_links],
        }


@dataclass
class BlastRadius:
    affected_services: list[str]
    affected_routes: list[str]
    affected_journeys: list[str]
    affected_pods: list[str] = dc_field(default_factory=list)
    affected_merchants: list[str] = dc_field(default_factory=list)
    shared_waypoint: Optional[str] = None
    user_visible_requests: int = 0
    user_visible_errors: int = 0
    user_visible_error_rate: float = 0.0
    internal_error_rate: float = 0.0
    retry_amplification_factor: float = 1.0
    load_amplification_factor: float = 1.0
    scope_classification: str = "edge-wide"  # edge-wide | subset | replica | route | canary | none

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class GuardEvaluation:
    guard_name: str
    passed: bool
    decision: str  # ALLOW | HOLD | REFUSE | ESCALATE
    reason: str
    details: dict[str, Any] = dc_field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class RemediationAction:
    id: str
    ladder_level: LadderLevel
    action: str
    target: str
    field: Optional[str]
    from_value: Optional[str]
    to_value: Optional[str]
    idempotency_class: IdempotencyClass
    reversibility: str
    reversible: bool
    blast_radius_scope: str
    idempotency_key: str
    requires_approval: bool = True
    approved: bool = False
    approved_by: Optional[str] = None
    approved_at: Optional[str] = None
    executed: bool = False
    execution_outcome: Optional[dict[str, Any]] = None
    dry_run_preview: Optional[str] = None
    guard_evaluations: list[GuardEvaluation] = dc_field(default_factory=list)
    safety_decision: str = "HOLD"  # ALLOW | HOLD | REFUSE | ESCALATE
    refusal_reason: Optional[str] = None
    saga_steps: list[dict[str, Any]] = dc_field(default_factory=list)
    strategy_note: str = ""

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["ladder_level"] = self.ladder_level.value
        d["idempotency_class"] = self.idempotency_class.value
        d["guard_evaluations"] = [g.to_dict() for g in self.guard_evaluations]
        return d


@dataclass
class RemediationPlan:
    id: str
    incident_id: str
    actions: list[RemediationAction]
    created_at: str
    created_by: str
    approval_state: str = "PENDING"  # NOT_REQUIRED | PENDING | APPROVED | REJECTED | ESCALATED | TIMED_OUT
    approved_by: Optional[str] = None
    approved_at: Optional[str] = None
    approval_expires_at: Optional[str] = None
    edited_by: Optional[str] = None
    edit_history: list[dict[str, Any]] = dc_field(default_factory=list)
    refusal_guards: list[str] = dc_field(default_factory=list)
    summary: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            **asdict(self),
            "actions": [a.to_dict() for a in self.actions],
        }


@dataclass
class GuardrailCheckResult:
    layer: GuardrailLayer
    passed: bool
    reason: str
    fault_type: Optional[str] = None
    details: dict[str, Any] = dc_field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["layer"] = self.layer.value
        return d


@dataclass
class TrajectoryStep:
    step_number: int
    stage: str
    timestamp: str
    input_digest: str
    reasoning_summary: str
    tool_name: str
    tool_args: dict[str, Any]
    tool_result_summary: str
    guardrail_decisions: list[GuardrailCheckResult]
    duration_ms: float
    tokens_used: int
    autonomy_level: str
    halted: bool = False
    halt_reason: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            **asdict(self),
            "guardrail_decisions": [g.to_dict() for g in self.guardrail_decisions],
        }


@dataclass
class VerificationRecord:
    verified_at: str
    actor: str
    cause_removed: bool
    symptom_resolved: bool
    hold_period_minutes: int
    post_action_error_rate: float
    post_action_burn_rate: float
    metastable_storm_detected: bool = False
    status: str = "VERIFIED"  # VERIFIED | CAUSE_REMOVED_SYMPTOM_PERSISTS | FAILED
    note: str = ""
    recommended_followup: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ClosureRecord:
    closed_at: str
    actor: str
    role: str
    recovery_summary: str
    error_budget_consumed_pct: float
    error_budget_remaining_pct: float
    verification_ref: str
    reopened_history: list[dict[str, Any]] = dc_field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class HistoryEvent:
    id: str
    entity_id: str
    event_type: str
    actor: str
    role: str
    timestamp: str
    timestamp_bst: str
    note: str
    before_state: Optional[dict[str, Any]] = None
    after_state: Optional[dict[str, Any]] = None
    metadata: dict[str, Any] = dc_field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class OperatorCorrection:
    id: str
    incident_id: str
    created_at: str
    actor: str
    role: str
    correction_type: str  # attribution_override | plan_edit | exclusion_feedback | candidate_boost
    target_pattern: str
    previous_value: Any
    corrected_value: Any
    rationale: str
    applied_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Incident:
    id: str
    scenario_id: str
    title: str
    service: str
    summary: str
    severity: Severity
    severity_reason: str
    status: IncidentStatus
    processing_state: str  # IDLE | COLLECTING | ANALYZING | COMPLETE | DEGRADED | MANUAL_REVIEW
    decision_state: str  # PENDING | CONFIRMED | OVERRIDDEN | ESCALATED | CLOSED
    created_at: str
    updated_at: str
    indicator: Optional[IndicatorReport] = None
    correlation: Optional[dict[str, Any]] = None
    attribution: Optional[AttributionResult] = None
    blast_radius: Optional[BlastRadius] = None
    plan: Optional[RemediationPlan] = None
    verification: Optional[VerificationRecord] = None
    closure: Optional[ClosureRecord] = None
    error_budget_consumed_pct: float = 0.0
    error_budget_remaining_pct: float = 100.0
    autonomy_level: AutonomyLevel = AutonomyLevel.L1
    degraded_mode: bool = False
    degraded_reason: Optional[str] = None
    operator_question: Optional[str] = None
    human_takeover_by: Optional[str] = None
    pipeline_ended_at: Optional[str] = None
    pipeline_end_reason: Optional[str] = None
    reading_mode: str = "corrected"
    evidence_ids: list[str] = dc_field(default_factory=list)
    reopen_count: int = 0
    recurrence_of: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "scenario_id": self.scenario_id,
            "title": self.title,
            "service": self.service,
            "summary": self.summary,
            "severity": self.severity.value,
            "severity_reason": self.severity_reason,
            "status": self.status.value,
            "processing_state": self.processing_state,
            "decision_state": self.decision_state,
            "created_at": self.created_at,
            "created_at_bst": to_bst_iso(self.created_at),
            "updated_at": self.updated_at,
            "updated_at_bst": to_bst_iso(self.updated_at),
            "indicator": self.indicator.to_dict() if self.indicator else None,
            "correlation": self.correlation,
            "attribution": self.attribution.to_dict() if self.attribution else None,
            "blast_radius": self.blast_radius.to_dict() if self.blast_radius else None,
            "plan": self.plan.to_dict() if self.plan else None,
            "verification": self.verification.to_dict() if self.verification else None,
            "closure": self.closure.to_dict() if self.closure else None,
            "error_budget_consumed_pct": self.error_budget_consumed_pct,
            "error_budget_remaining_pct": self.error_budget_remaining_pct,
            "autonomy_level": self.autonomy_level.value,
            "degraded_mode": self.degraded_mode,
            "degraded_reason": self.degraded_reason,
            "operator_question": self.operator_question,
            "human_takeover_by": self.human_takeover_by,
            "pipeline_ended_at": self.pipeline_ended_at,
            "pipeline_end_reason": self.pipeline_end_reason,
            "reading_mode": self.reading_mode,
            "evidence_ids": self.evidence_ids,
            "reopen_count": self.reopen_count,
            "recurrence_of": self.recurrence_of,
        }
