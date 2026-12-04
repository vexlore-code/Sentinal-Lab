"""Fixture Telemetry Adapters (MetricsQuery, LogQuery, TraceQuery, ChangeEvent) — supports any seed/directory."""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Optional

from src.domain.models import (
    ChangeEvent,
    CounterSeries,
    LogLine,
    MetricSeries,
    RequestObservation,
    TraceSpan,
)


class FixtureRepository:
    """Loads Part I (A-H), Corrected (A-H), Advanced (I-Q), and Variants from a fixtures directory."""

    def __init__(self, fixtures_dir: Path) -> None:
        self.fixtures_dir = Path(fixtures_dir)
        self._cache: dict[tuple[str, str], dict[str, Any]] = {}

    def list_scenarios(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        p1_idx = self.fixtures_dir / "index.json"
        if p1_idx.exists():
            d = json.loads(p1_idx.read_text(encoding="utf-8"))
            for s in d.get("scenarios", []):
                out.append({
                    "id": s["id"],
                    "title": s["title"],
                    "part": "part1",
                    "supports_corrected": True,
                    "requirements": s.get("requirements", []),
                    "decisions": s.get("decisions", []),
                    "counts": s.get("counts", {}),
                })
        adv_idx = self.fixtures_dir / "advanced" / "index.json"
        if adv_idx.exists():
            d = json.loads(adv_idx.read_text(encoding="utf-8"))
            for s in d.get("scenarios", []):
                out.append({
                    "id": s["id"],
                    "title": s["title"],
                    "part": "part2",
                    "supports_corrected": False,
                    "requirements": ["R7", "R8", "R9", "R10", "R11", "R12", "R15", "R16"],
                    "counts": s.get("counts", {}),
                })
            for v in d.get("variants", []):
                out.append({
                    "id": v["id"],
                    "title": v["title"],
                    "part": "variant",
                    "requirement": v.get("requirement"),
                    "supports_corrected": False,
                    "counts": v.get("counts", {}),
                })
        # Scenario R (agentic fault adapter)
        out.append({
            "id": "R",
            "title": "Faulty model outputs (guardrail gauntlet)",
            "part": "agentic",
            "requirement": "R16",
            "supports_corrected": False,
            "counts": {"fault_outputs": 9},
        })
        return out

    def load_raw(self, scenario_id: str, reading: str = "corrected") -> dict[str, Any]:
        # Scenario R uses Scenario A telemetry + fault reasoning adapter
        effective_id = "A" if scenario_id == "R" else scenario_id
        key = (effective_id, reading)
        if key in self._cache:
            return self._cache[key]

        candidates: list[Path] = []
        if len(effective_id) == 1 and effective_id.upper() in "ABCDEFGH":
            sid = effective_id.upper()
            if reading == "corrected":
                candidates.append(self.fixtures_dir / "corrected" / f"scenario-{sid}.compact.json")
            candidates.append(self.fixtures_dir / f"scenario-{sid}.compact.json")
        elif len(effective_id) == 1 and effective_id.upper() in "IJKLMNOPQ":
            sid = effective_id.upper()
            candidates.append(self.fixtures_dir / "advanced" / f"scenario-{sid}.json")
        else:
            candidates.append(self.fixtures_dir / "advanced" / "variants" / f"{effective_id}.json")
            candidates.append(self.fixtures_dir / "advanced" / f"scenario-{effective_id}.json")

        for path in candidates:
            if path.exists():
                doc = json.loads(path.read_text(encoding="utf-8"))
                self._cache[key] = doc
                return doc

        raise FileNotFoundError(f"Unknown scenario or variant '{scenario_id}' in {self.fixtures_dir}")


def _otlp_attr_val(val_obj: dict[str, Any]) -> Any:
    if "stringValue" in val_obj:
        return val_obj["stringValue"]
    if "intValue" in val_obj:
        try:
            return int(val_obj["intValue"])
        except ValueError:
            return val_obj["intValue"]
    if "doubleValue" in val_obj:
        return float(val_obj["doubleValue"])
    if "boolValue" in val_obj:
        return bool(val_obj["boolValue"])
    return str(val_obj)


class FixtureMetricsAdapter:
    adapter_name = "fixture_metrics"

    def __init__(self, repo: FixtureRepository) -> None:
        self.repo = repo
        self._healthy = True

    def set_healthy(self, healthy: bool) -> None:
        self._healthy = healthy

    def is_healthy(self) -> bool:
        return self._healthy

    def _require_healthy(self) -> None:
        if not self._healthy:
            raise ConnectionError("FixtureMetricsAdapter simulated outage")

    def get_context(self, scenario_id: str, reading: str = "corrected") -> dict[str, Any]:
        self._require_healthy()
        doc = self.repo.load_raw(scenario_id, reading)
        ctx = dict(doc.get("context") or {})
        ctx["_title"] = doc.get("title", f"Scenario {scenario_id}")
        ctx["_reading"] = doc.get("reading", reading)
        if doc.get("errata"):
            ctx["_errata"] = doc["errata"]
        if doc.get("corrections"):
            ctx["_corrections"] = doc["corrections"]
        return ctx

    def get_window(self, scenario_id: str, reading: str = "corrected") -> dict[str, Any]:
        self._require_healthy()
        doc = self.repo.load_raw(scenario_id, reading)
        return dict(doc.get("window") or {})

    def get_request_observations(self, scenario_id: str, reading: str = "corrected") -> list[RequestObservation]:
        self._require_healthy()
        doc = self.repo.load_raw(scenario_id, reading)
        ro = doc.get("request_observations")
        if not ro:
            return []
        start_dt = datetime.fromisoformat(doc["window"]["start"])
        cols = ro["columns"]
        rows = ro["rows"]
        # Fast positional lookup matching COLUMNS
        idx = {c: i for i, c in enumerate(cols)}
        out: list[RequestObservation] = []
        ts_cache: dict[int, str] = {}
        for n, r in enumerate(rows, start=1):
            off = r[idx["timestamp"]]
            ts = ts_cache.get(off)
            if ts is None:
                ts = (start_dt + timedelta(seconds=off)).isoformat()
                ts_cache[off] = ts
            out.append(
                RequestObservation(
                    id=f"REQ-{n:05d}",
                    timestamp=ts,
                    route=r[idx["route"]],
                    service=r[idx["service"]],
                    outcome=r[idx["outcome"]],
                    attempt_number=int(r[idx["attempt_number"]]),
                    is_canary=bool(r[idx["is_canary"]]),
                    mesh_rejected=bool(r[idx["mesh_rejected"]]),
                    latency_ms=int(r[idx["latency_ms"]]),
                )
            )
        return out

    def get_metric_series(self, scenario_id: str, reading: str = "corrected") -> list[MetricSeries]:
        self._require_healthy()
        doc = self.repo.load_raw(scenario_id, reading)
        return [
            MetricSeries(
                id=m["id"],
                name=m["name"],
                labels=dict(m.get("labels") or {}),
                window_start=m["window_start"],
                window_end=m["window_end"],
                value=float(m["value"]),
            )
            for m in doc.get("metric_series", [])
        ]

    def get_counter_series(self, scenario_id: str) -> list[CounterSeries]:
        self._require_healthy()
        doc = self.repo.load_raw(scenario_id, "corrected")
        out: list[CounterSeries] = []
        for idx, c in enumerate(doc.get("counters", []), start=1):
            out.append(
                CounterSeries(
                    id=f"CNT-{idx:02d}",
                    name=c["name"],
                    labels=dict(c.get("labels") or {}),
                    values=list(c.get("values") or []),
                    series_type=c.get("type", "counter"),
                )
            )
        return out

    def query_promql(self, query: str, scenario_id: str) -> dict[str, Any]:
        self._require_healthy()
        metrics = self.get_metric_series(scenario_id)
        counters = self.get_counter_series(scenario_id)
        q_low = query.lower()
        matched_m = [m.to_dict() for m in metrics if m.name.lower() in q_low]
        matched_c = [
            {"id": c.id, "name": c.name, "labels": c.labels, "type": c.series_type, "tail_5": c.values[-5:]}
            for c in counters
            if c.name.lower() in q_low
        ]
        return {"query": query, "adapter": self.adapter_name, "metrics": matched_m, "counters": matched_c}


class FixtureLogAdapter:
    adapter_name = "fixture_logs"

    def __init__(self, repo: FixtureRepository) -> None:
        self.repo = repo
        self._healthy = True

    def is_healthy(self) -> bool:
        return self._healthy

    def get_logs(self, scenario_id: str, reading: str = "corrected") -> list[LogLine]:
        if not self._healthy:
            raise ConnectionError("FixtureLogAdapter simulated outage")
        doc = self.repo.load_raw(scenario_id, reading)
        out: list[LogLine] = []
        for lg in doc.get("log_lines", []):
            out.append(
                LogLine(
                    id=lg["id"],
                    timestamp=lg["timestamp"],
                    service=lg["service"],
                    level=lg["level"],
                    message=lg["message"],
                    trace_id=lg.get("trace_id"),
                    response_flags=lg.get("response_flags"),
                    upstream_cluster=lg.get("upstream_cluster"),
                    request_id=lg.get("request_id"),
                    reporter=lg.get("reporter"),
                )
            )
        # OTLP logs (Part II)
        otlp_logs = (doc.get("otlp") or {}).get("logs") or {}
        seq = len(out)
        for rl in otlp_logs.get("resourceLogs", []):
            res_attrs = {a["key"]: _otlp_attr_val(a["value"]) for a in rl.get("resource", {}).get("attributes", [])}
            svc = res_attrs.get("service.name", "unknown")
            for sl in rl.get("scopeLogs", []):
                for rec in sl.get("logRecords", []):
                    seq += 1
                    attrs = {a["key"]: _otlp_attr_val(a["value"]) for a in rec.get("attributes", [])}
                    t_ns = int(rec.get("timeUnixNano", "0") or "0")
                    ts_iso = datetime.fromtimestamp(t_ns / 1e9).isoformat() if t_ns else ""
                    body = rec.get("body", {}).get("stringValue", "")
                    out.append(
                        LogLine(
                            id=f"OTLP-LOG-{seq:03d}",
                            timestamp=ts_iso,
                            service=svc,
                            level=rec.get("severityText", "INFO").lower(),
                            message=body,
                            trace_id=rec.get("traceId"),
                            attributes=attrs,
                        )
                    )
        return out

    def query_logql(self, query: str, scenario_id: str) -> list[LogLine]:
        logs = self.get_logs(scenario_id)
        q = query.lower()
        return [lg for lg in logs if lg.service.lower() in q or (lg.trace_id and lg.trace_id.lower() in q)] or logs[:5]


class FixtureTraceAdapter:
    adapter_name = "fixture_traces"

    def __init__(self, repo: FixtureRepository) -> None:
        self.repo = repo
        self._healthy = True

    def is_healthy(self) -> bool:
        return self._healthy

    def get_traces(self, scenario_id: str, reading: str = "corrected") -> list[TraceSpan]:
        if not self._healthy:
            raise ConnectionError("FixtureTraceAdapter simulated outage")
        doc = self.repo.load_raw(scenario_id, reading)
        out: list[TraceSpan] = []
        for sp in doc.get("trace_spans", []):
            out.append(
                TraceSpan(
                    id=sp["id"],
                    trace_id=sp["trace_id"],
                    span_id=sp["span_id"],
                    parent_span_id=sp.get("parent_span_id"),
                    service=sp["service"],
                    span_kind=sp["span_kind"],
                    status_code=sp["status_code"],
                    attributes=dict(sp.get("attributes") or {}),
                )
            )
        # OTLP spans (Part II)
        otlp_tr = (doc.get("otlp") or {}).get("traces") or {}
        kind_map = {1: "INTERNAL", 2: "SERVER", 3: "CLIENT", 4: "PRODUCER", 5: "CONSUMER"}
        seq = len(out)
        for rs in otlp_tr.get("resourceSpans", []):
            res_attrs = {a["key"]: _otlp_attr_val(a["value"]) for a in rs.get("resource", {}).get("attributes", [])}
            svc = res_attrs.get("service.name", "unknown")
            for ss in rs.get("scopeSpans", []):
                for sp in ss.get("spans", []):
                    seq += 1
                    attrs = {a["key"]: _otlp_attr_val(a["value"]) for a in sp.get("attributes", [])}
                    start_ns = int(sp.get("startTimeUnixNano", "0") or "0")
                    end_ns = int(sp.get("endTimeUnixNano", "0") or "0")
                    dur_ms = round((end_ns - start_ns) / 1e6, 2) if end_ns > start_ns else 0.0
                    st_code = "ERROR" if (sp.get("status") or {}).get("code") == 2 else "OK"
                    out.append(
                        TraceSpan(
                            id=f"OTLP-SPN-{seq:03d}",
                            trace_id=sp["traceId"],
                            span_id=sp["spanId"],
                            parent_span_id=sp.get("parentSpanId") or None,
                            service=svc,
                            span_kind=kind_map.get(sp.get("kind", 2), "SERVER"),
                            status_code=st_code,
                            attributes=attrs,
                            name=sp.get("name", ""),
                            duration_ms=dur_ms,
                        )
                    )
        return out

    def query_traceql(self, query: str, scenario_id: str) -> list[TraceSpan]:
        spans = self.get_traces(scenario_id)
        if "error" in query.lower():
            return [s for s in spans if s.status_code == "ERROR"]
        return spans[:10]


class FixtureChangeEventAdapter:
    adapter_name = "fixture_changes"

    def __init__(self, repo: FixtureRepository) -> None:
        self.repo = repo

    def sources_available(self) -> list[str]:
        return ["git", "gitops", "k8s_audit", "feature_flag"]

    def list_changes(self, scenario_id: str, reading: str = "corrected", source: Optional[str] = None) -> list[ChangeEvent]:
        doc = self.repo.load_raw(scenario_id, reading)
        out: list[ChangeEvent] = []
        # Part I config_revisions
        for rev in doc.get("config_revisions", []):
            out.append(
                ChangeEvent(
                    id=rev["id"],
                    source="git",
                    at=rev["committed_at"],
                    repository=rev.get("repository", "infra/mesh"),
                    path=rev.get("path", ""),
                    object_kind=rev.get("object_kind", ""),
                    object_name=rev.get("object_name", ""),
                    field=rev.get("field"),
                    previous_value=rev.get("previous_value"),
                    current_value=rev.get("current_value"),
                    commit_sha=rev.get("commit_sha"),
                    author=rev.get("author"),
                    merged_by=rev.get("merged_by") or rev.get("author"),
                    signed=rev.get("signed", True),
                    message=rev.get("message", ""),
                    is_emergency=bool(rev.get("is_emergency", False)),
                    change_record=rev.get("change_record"),
                    merged_at=rev.get("merged_at"),
                    synced_at=rev.get("synced_at"),
                    raw=dict(rev),
                )
            )
        # Part II four-source change_events
        for idx, ch in enumerate(doc.get("change_events", []), start=1):
            src = ch.get("source", "git")
            cid = ch.get("id") or f"CHG-{src.upper()[:3]}-{idx:03d}"
            out.append(
                ChangeEvent(
                    id=cid,
                    source=src,
                    at=ch.get("at", ""),
                    repository=ch.get("repo", "infra/mesh" if src == "git" else ""),
                    path=ch.get("path", ch.get("resource", "")),
                    object_kind=ch.get("object_kind", ""),
                    object_name=ch.get("object_name", ch.get("flag", "")),
                    field=ch.get("field"),
                    previous_value=ch.get("previous"),
                    current_value=ch.get("current") or ch.get("value"),
                    commit_sha=ch.get("sha") or ch.get("revision"),
                    author=ch.get("author") or ch.get("user") or ch.get("actor"),
                    merged_by=ch.get("merged_by"),
                    signed=ch.get("signed"),
                    squash=bool(ch.get("squash", False)),
                    message=ch.get("message") or ch.get("note") or ch.get("event") or "",
                    is_emergency=bool(ch.get("is_emergency", False)),
                    change_record=ch.get("change_record"),
                    raw=dict(ch),
                )
            )
        if source:
            out = [c for c in out if c.source == source]
        return out

    def get_revision(self, scenario_id: str, commit_or_id: str, reading: str = "corrected") -> Optional[ChangeEvent]:
        for ch in self.list_changes(scenario_id, reading):
            if ch.id == commit_or_id or ch.commit_sha == commit_or_id:
                return ch
        return None
