"""Configuration loader for slo.yaml and agent.yaml."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from src.domain.models import (
    AgentConfig,
    AutonomyLevel,
    BurnRateTierConfig,
    ExclusionRuleConfig,
    SLOConfig,
    ServiceDefinition,
)


def load_slo_config(path: Path) -> SLOConfig:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    services: dict[str, ServiceDefinition] = {}
    for sid, cfg in (data.get("services") or {}).items():
        services[sid] = ServiceDefinition(
            id=sid,
            owner=cfg.get("owner", "TEAM-PLATFORM"),
            edge_path=bool(cfg.get("edge_path", False)),
            measured_at=cfg.get("measured_at", "gateway-edge" if cfg.get("edge_path") else "internal"),
            objective=float(cfg.get("objective", 0.999)),
            latency_objective=float(cfg.get("latency_objective", 0.99)),
            latency_threshold_ms=int(cfg.get("latency_threshold_ms", 300)),
            window_days=int(cfg.get("window_days", 30)),
            budgeting_method=cfg.get("budgeting_method", data.get("default_budgeting_method", "occurrences")),
            min_requests_per_hour_for_page=int(cfg.get("min_requests_per_hour_for_page", 60)),
        )

    exclusions = [
        ExclusionRuleConfig(
            id=e["id"],
            enabled=bool(e.get("enabled", True)),
            description=e.get("description", ""),
            match=dict(e.get("match") or {}),
        )
        for e in (data.get("exclusions") or [])
    ]

    ladder = [
        BurnRateTierConfig(
            tier=int(t["tier"]),
            long=str(t["long"]),
            long_minutes=int(t.get("long_minutes", 60)),
            short=str(t["short"]),
            short_minutes=int(t.get("short_minutes", 5)),
            factor=float(t["factor"]),
            action=str(t.get("action", "page")),
            budget_exhaustion=str(t.get("budget_exhaustion", "")),
        )
        for t in (data.get("burn_rate_ladder") or [])
    ]

    safety = data.get("safety") or {}
    tz = data.get("timezone") or {}
    return SLOConfig(
        services=services,
        exclusions=exclusions,
        burn_rate_ladder=ladder,
        reading_mode=str(data.get("reading_mode", "corrected")),
        default_budgeting_method=str(data.get("default_budgeting_method", "occurrences")),
        human_change_hold_minutes=int(safety.get("human_change_hold_minutes", 30)),
        emergency_pattern=str(safety.get("emergency_pattern", "^EMERGENCY-")),
        verification_hold_minutes=int(safety.get("verification_hold_minutes", 5)),
        self_heal_controllers=list(safety.get("self_heal_controllers") or []),
        timezone_store=str(tz.get("store", "UTC")),
        timezone_display=str(tz.get("display", "+06:00")),
    )


def load_agent_config(path: Path) -> AgentConfig:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    adapters = data.get("adapters") or {}
    reasoning = data.get("reasoning") or {}
    llm = reasoning.get("llm") or {}
    autonomy = data.get("autonomy") or {}
    tools = data.get("tools") or {}
    budgets = data.get("budgets") or {}
    approvals = data.get("approvals") or {}

    per_action = {
        k: AutonomyLevel(str(v))
        for k, v in (autonomy.get("per_action") or {}).items()
    }
    return AgentConfig(
        reasoning_adapter=str(reasoning.get("adapter", "rules")),
        telemetry_adapter=str(adapters.get("telemetry", "fixture")),
        remediation_adapter=str(adapters.get("remediation", "git_pr")),
        llm_provider=str(llm.get("provider", "ollama")),
        llm_model=str(llm.get("model", "llama3.2")),
        llm_endpoint=str(llm.get("endpoint", "http://localhost:11434")),
        llm_timeout_seconds=int(llm.get("timeout_seconds", 15)),
        autonomy_default=AutonomyLevel(str(autonomy.get("default", "L1"))),
        per_action_autonomy=per_action,
        kill_switch=bool(autonomy.get("kill_switch", False)),
        read_tools=list(tools.get("read") or ["query_metrics", "query_logs", "get_trace", "list_changes", "get_revision"]),
        propose_tools=list(tools.get("propose") or ["propose_attribution", "propose_plan", "ask_operator"]),
        write_tools=list(tools.get("write") or ["open_revert_pr", "apply_simulated_action"]),
        max_agent_steps=int(budgets.get("max_agent_steps", 12)),
        max_tool_calls=int(budgets.get("max_tool_calls", 30)),
        max_tokens=int(budgets.get("max_tokens", 60000)),
        max_wall_clock_seconds=int(budgets.get("max_wall_clock_seconds", 300)),
        max_identical_plans=int(budgets.get("max_identical_plans", 2)),
        max_actions_per_hour=int(budgets.get("max_actions_per_hour", 3)),
        approval_timeout_minutes=int(approvals.get("timeout_minutes", 10)),
        approval_on_timeout=str(approvals.get("on_timeout", "escalate")),
    )
