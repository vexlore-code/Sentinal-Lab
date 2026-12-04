"""SLO configuration (R1): objectives, windows, exclusions and the burn-rate ladder.

Everything here comes from config/slo.yaml. Nothing in this module hard-codes a
threshold, an objective or a rule.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping


@dataclass(frozen=True)
class ExclusionRule:
    id: str
    enabled: bool = True
    match: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class BurnTier:
    tier: int
    long_window: str
    short_window: str
    factor: float
    action: str = "page"


@dataclass(frozen=True)
class ServiceSLO:
    service: str
    objective: float
    window_days: float
    budgeting_method: str = "occurrences"
    edge_path: bool = True
    measured_at: str = ""
    exclusions: tuple[ExclusionRule, ...] = ()
    ladder: tuple[BurnTier, ...] = ()
    long_window_mode: str = "clean_prior"


LONG_WINDOW_MODES = ("clean_prior", "observed_only")


@dataclass(frozen=True)
class SLOConfig:
    services: Mapping[str, ServiceSLO]
    exclusions: tuple[ExclusionRule, ...] = ()
    ladder: tuple[BurnTier, ...] = ()
    long_window_mode: str = "clean_prior"

    @classmethod
    def from_mapping(cls, data: Mapping[str, Any]) -> "SLOConfig":
        exclusions = _parse_exclusions(data.get("exclusions", []))
        ladder = _parse_ladder(data.get("burn_rate_ladder", []))
        mode = str(data.get("long_window_mode", "clean_prior"))
        if mode not in LONG_WINDOW_MODES:
            raise ValueError(
                f"long_window_mode must be one of {LONG_WINDOW_MODES}, got {mode!r}"
            )
        services: dict[str, ServiceSLO] = {}
        for name, raw in (data.get("services") or {}).items():
            services[name] = ServiceSLO(
                service=name,
                objective=float(raw.get("objective", 1.0)),
                window_days=float(raw.get("window_days", 30)),
                budgeting_method=str(raw.get("budgeting_method", "occurrences")),
                edge_path=bool(raw.get("edge_path", True)),
                measured_at=str(raw.get("measured_at", "")),
                exclusions=_parse_exclusions(raw.get("exclusions", [])) or exclusions,
                ladder=_parse_ladder(raw.get("burn_rate_ladder", [])) or ladder,
                long_window_mode=str(raw.get("long_window_mode", mode)),
            )
        if not services:
            raise ValueError("config has no services")
        return cls(
            services=services,
            exclusions=exclusions,
            ladder=ladder,
            long_window_mode=mode,
        )


def _parse_exclusions(raw_items: Any) -> tuple[ExclusionRule, ...]:
    rules = []
    for item in raw_items or []:
        rules.append(
            ExclusionRule(
                id=str(item["id"]),
                enabled=bool(item.get("enabled", True)),
                match=dict(item.get("match") or {}),
            )
        )
    return tuple(rules)


def _parse_ladder(raw_items: Any) -> tuple[BurnTier, ...]:
    tiers = []
    for item in raw_items or []:
        tiers.append(
            BurnTier(
                tier=int(item["tier"]),
                long_window=str(item["long"]),
                short_window=str(item["short"]),
                factor=float(item["factor"]),
                action=str(item.get("action", "page")),
            )
        )
    return tuple(tiers)
