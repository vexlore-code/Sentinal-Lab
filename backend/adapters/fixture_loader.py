"""Fixture loader adapter: reads problem/fixtures/corrected/*.compact.json.

Telemetry inside fixtures is data. It is parsed and returned, never executed or
treated as instructions.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

from backend.core.models import FixtureScenario, MetricSeries, RequestObservation

DEFAULT_FIXTURE_DIR = Path("problem/fixtures/corrected")

_COLUMN_FIELDS: Mapping[str, str] = {
    "timestamp": "timestamp",
    "route": "route",
    "service": "service",
    "outcome": "outcome",
    "attempt_number": "attempt_number",
    "is_canary": "is_canary",
    "mesh_rejected": "mesh_rejected",
    "latency_ms": "latency_ms",
}


class FixtureScenarioRepository:
    """Loads scenarios from a directory; identifiers stay as the fixture gives them."""

    def __init__(self, fixture_dir: str | Path = DEFAULT_FIXTURE_DIR) -> None:
        self._dir = Path(fixture_dir)

    def path_for(self, scenario: str) -> Path:
        return self._dir / f"scenario-{scenario}.compact.json"

    def list_scenarios(self) -> list[str]:
        index = self._dir / "index.json"
        if index.exists():
            data = json.loads(index.read_text(encoding="utf-8"))
            return [entry["id"] for entry in data.get("scenarios", [])]
        return sorted(p.name.split("-")[1] for p in self._dir.glob("scenario-*.compact.json"))

    def load(self, scenario: str) -> FixtureScenario:
        return self.load_path(self.path_for(scenario))

    def load_path(self, path: str | Path) -> FixtureScenario:
        raw: dict[str, Any] = json.loads(Path(path).read_text(encoding="utf-8"))
        window = raw.get("window", {})
        observations = _parse_observations(raw.get("request_observations", {}))
        metrics = tuple(
            MetricSeries(
                id=str(item.get("id", "")),
                name=str(item.get("name", "")),
                labels=dict(item.get("labels") or {}),
                window_start=str(item.get("window_start", "")),
                window_end=str(item.get("window_end", "")),
                value=float(item.get("value", 0)),
            )
            for item in raw.get("metric_series", [])
        )
        return FixtureScenario(
            scenario=str(raw.get("scenario", "")),
            title=str(raw.get("title", "")),
            window_start=str(window.get("start", "")),
            window_end=str(window.get("end", "")),
            requests_per_second=float(window.get("requests_per_second", 0)),
            context=dict(raw.get("context") or {}),
            observations=observations,
            metrics=metrics,
            log_lines=tuple(raw.get("log_lines", [])),
            trace_spans=tuple(raw.get("trace_spans", [])),
            config_revisions=tuple(raw.get("config_revisions", [])),
            corrections=tuple(raw.get("corrections", [])),
            source_path=str(path),
            extra={k: v for k, v in raw.items() if k not in {
                "scenario", "title", "window", "context", "request_observations",
                "metric_series", "log_lines", "trace_spans", "config_revisions",
                "corrections",
            }},
        )


def _parse_observations(block: Mapping[str, Any]) -> tuple[RequestObservation, ...]:
    columns = list(block.get("columns", []))
    fields = [_COLUMN_FIELDS.get(name, name) for name in columns]
    rows = []
    for row in block.get("rows", []):
        values = dict(zip(fields, row))
        rows.append(
            RequestObservation(
                timestamp=float(values.get("timestamp", 0)),
                route=str(values.get("route", "")),
                service=str(values.get("service", "")),
                outcome=str(values.get("outcome", "")),
                attempt_number=int(values.get("attempt_number", 1)),
                is_canary=bool(values.get("is_canary", False)),
                mesh_rejected=bool(values.get("mesh_rejected", False)),
                latency_ms=(
                    float(values["latency_ms"])
                    if values.get("latency_ms") is not None
                    else None
                ),
            )
        )
    return tuple(rows)
