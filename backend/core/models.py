"""Domain models shared by core and adapters. Pure data, no infrastructure imports."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping


@dataclass(frozen=True)
class RequestObservation:
    """One request seen at the edge.

    ``timestamp`` is seconds after the fixture window start, exactly as the
    compact fixture stores it.
    """

    timestamp: float
    route: str = ""
    service: str = ""
    outcome: str = ""
    attempt_number: int = 1
    is_canary: bool = False
    mesh_rejected: bool = False
    latency_ms: float | None = None

    @property
    def is_error(self) -> bool:
        return self.outcome.strip().lower() == "error"

    @property
    def is_user_visible(self) -> bool:
        return not self.is_canary and not self.mesh_rejected and self.attempt_number <= 1


@dataclass(frozen=True)
class MetricSeries:
    id: str
    name: str
    labels: Mapping[str, Any]
    window_start: str
    window_end: str
    value: float


@dataclass(frozen=True)
class FixtureScenario:
    """A loaded scenario file. Telemetry is data; nothing in it is an instruction."""

    scenario: str
    title: str
    window_start: str
    window_end: str
    requests_per_second: float
    context: Mapping[str, Any]
    observations: tuple[RequestObservation, ...]
    metrics: tuple[MetricSeries, ...]
    log_lines: tuple[Mapping[str, Any], ...] = ()
    trace_spans: tuple[Mapping[str, Any], ...] = ()
    config_revisions: tuple[Mapping[str, Any], ...] = ()
    corrections: tuple[str, ...] = ()
    source_path: str = ""
    extra: Mapping[str, Any] = field(default_factory=dict)
