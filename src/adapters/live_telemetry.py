"""Live Free Local Telemetry Stack Adapters (Prometheus, Loki, Tempo, OTel Collector) — R7 & R9 (Section 19)."""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Optional

import httpx
import yaml

from src.domain.models import CounterSeries, LogLine, MetricSeries, RequestObservation, TraceSpan

DEFAULT_COUNTER_QUERIES: tuple[tuple[str, str], ...] = (
    ("istio_requests_total", "counter"),
    ("envoy_cluster_upstream_rq_pending_overflow", "counter"),
    ("envoy_cluster_upstream_cx_overflow", "counter"),
    ("envoy_cluster_upstream_rq_active_overflow", "counter"),
    ("istio_request_duration_milliseconds_bucket", "counter"),
    ("kube_deployment_status_replicas_ready", "gauge"),
    ("envoy_cluster_outlier_detection_ejections_active", "gauge"),
)


class PrometheusMetricsAdapter:
    """Live MetricsQueryPort adapter querying local Prometheus HTTP API (http://localhost:9090)."""

    adapter_name = "live_prometheus"

    def __init__(
        self,
        base_url: str = "http://localhost:9090",
        timeout: float = 3.0,
        window_seconds: int = 72 * 3600,
        step_seconds: int = 60,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.window_seconds = window_seconds
        self.step_seconds = step_seconds

    def is_healthy(self) -> bool:
        try:
            r = httpx.get(f"{self.base_url}/-/ready", timeout=self.timeout)
            return r.status_code == 200
        except Exception:
            return False

    def query_promql(self, query: str, scenario_id: str = "") -> dict[str, Any]:
        r = httpx.get(f"{self.base_url}/api/v1/query", params={"query": query}, timeout=self.timeout)
        r.raise_for_status()
        return {"query": query, "adapter": self.adapter_name, "data": r.json()}

    def query_promql_range(
        self,
        query: str,
        start: Optional[float] = None,
        end: Optional[float] = None,
        step_seconds: Optional[int] = None,
    ) -> dict[str, Any]:
        step = step_seconds or self.step_seconds
        end_ts = end if end is not None else time.time()
        start_ts = start if start is not None else (end_ts - self.window_seconds)
        r = httpx.get(
            f"{self.base_url}/api/v1/query_range",
            params={"query": query, "start": f"{start_ts:.0f}", "end": f"{end_ts:.0f}", "step": f"{step}s"},
            timeout=self.timeout,
        )
        r.raise_for_status()
        return {"query": query, "adapter": self.adapter_name, "step_seconds": step, "data": r.json()}

    def check_exemplars_enabled(
        self,
        query: str = "istio_request_duration_milliseconds_bucket",
        start: Optional[float] = None,
        end: Optional[float] = None,
    ) -> dict[str, Any]:
        """R7 Fault 2 detector: probes /api/v1/query_exemplars to detect dropped exemplars."""
        end_ts = end if end is not None else time.time()
        start_ts = start if start is not None else (end_ts - 3600)
        try:
            r = httpx.get(
                f"{self.base_url}/api/v1/query_exemplars",
                params={"query": query, "start": f"{start_ts:.0f}", "end": f"{end_ts:.0f}"},
                timeout=self.timeout,
            )
            if r.status_code == 422 or r.status_code == 400:
                return {
                    "exemplars_available": False,
                    "fault_detected": True,
                    "reason": "Prometheus rejected exemplar query (exemplar storage disabled).",
                }
            r.raise_for_status()
            payload = r.json()
            series = payload.get("data", []) if isinstance(payload, dict) else []
            count = sum(len(item.get("exemplars", [])) for item in series if isinstance(item, dict))
            return {
                "exemplars_available": count > 0,
                "exemplar_count": count,
                "fault_detected": count == 0,
                "reason": (
                    f"{count} exemplars present"
                    if count > 0
                    else "Zero exemplars returned — Prometheus may be running without --enable-feature=exemplar-storage (R7 Fault 2)."
                ),
            }
        except Exception as exc:
            return {"exemplars_available": False, "fault_detected": True, "reason": str(exc)}

    def get_context(self, scenario_id: str, reading: str = "corrected") -> dict[str, Any]:
        if not self.is_healthy():
            raise ConnectionError(f"Prometheus unreachable at {self.base_url}")
        return {
            "_title": f"Live Prometheus ({scenario_id})",
            "mesh_mode": "sidecar",
            "protocol": "HTTP/1.1",
            "live_stack": True,
        }

    def get_window(self, scenario_id: str, reading: str = "corrected") -> dict[str, Any]:
        if not self.is_healthy():
            raise ConnectionError(f"Prometheus unreachable at {self.base_url}")
        return {"step_seconds": self.step_seconds, "window_seconds": self.window_seconds}

    def get_request_observations(self, scenario_id: str, reading: str = "corrected") -> list[RequestObservation]:
        return []

    def get_metric_series(self, scenario_id: str, reading: str = "corrected") -> list[MetricSeries]:
        out: list[MetricSeries] = []
        seq = 0
        for metric_name, _ in DEFAULT_COUNTER_QUERIES[:4]:
            try:
                res = self.query_promql(metric_name, scenario_id)
            except Exception:
                continue
            for item in res.get("data", {}).get("data", {}).get("result", []):
                seq += 1
                metric = dict(item.get("metric", {}))
                val = float(item.get("value", [0, 0])[1])
                out.append(
                    MetricSeries(
                        id=f"PROM-{seq:03d}",
                        name=metric.get("__name__", metric_name),
                        labels=metric,
                        window_start="",
                        window_end="",
                        value=val,
                    )
                )
        return out

    def get_counter_series(
        self,
        scenario_id: str,
        start: Optional[float] = None,
        end: Optional[float] = None,
        step_seconds: Optional[int] = None,
    ) -> list[CounterSeries]:
        """R8/R9 live Prometheus range query -> CounterSeries with explicit None gaps on scrape skips."""
        step = step_seconds or self.step_seconds
        out: list[CounterSeries] = []
        seq = 0
        for metric_name, series_type in DEFAULT_COUNTER_QUERIES:
            try:
                res = self.query_promql_range(metric_name, start=start, end=end, step_seconds=step)
            except Exception:
                continue
            results = res.get("data", {}).get("data", {}).get("result", [])
            for item in results:
                seq += 1
                metric = dict(item.get("metric", {}))
                raw_pairs = item.get("values", [])
                values: list[Optional[float]] = []
                prev_ts: Optional[float] = None
                for pair in raw_pairs:
                    if not isinstance(pair, (list, tuple)) or len(pair) < 2:
                        continue
                    ts = float(pair[0])
                    val_str = str(pair[1])
                    # Insert explicit None markers for scrape gaps (> 1.5 * step)
                    if prev_ts is not None and (ts - prev_ts) > (step * 1.5):
                        missed = max(1, int(round((ts - prev_ts) / step)) - 1)
                        values.extend([None] * missed)
                    if val_str.lower() in ("nan", "null", "none"):
                        values.append(None)
                    else:
                        values.append(float(val_str))
                    prev_ts = ts
                out.append(
                    CounterSeries(
                        id=f"PROM-CTR-{seq:03d}",
                        name=metric.get("__name__", metric_name),
                        labels=metric,
                        values=values,
                        series_type=series_type,
                    )
                )
        return out


class LokiLogAdapter:
    """Live LogQueryPort adapter querying local Loki LogQL API (http://localhost:3100)."""

    adapter_name = "live_loki"

    def __init__(self, base_url: str = "http://localhost:3100", timeout: float = 3.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def is_healthy(self) -> bool:
        try:
            r = httpx.get(f"{self.base_url}/ready", timeout=self.timeout)
            return r.status_code == 200
        except Exception:
            return False

    def get_logs(self, scenario_id: str, reading: str = "corrected") -> list[LogLine]:
        return self.query_logql('{service_name=~".+"}', scenario_id)

    def query_logql(self, query: str, scenario_id: str = "") -> list[LogLine]:
        r = httpx.get(f"{self.base_url}/loki/api/v1/query_range", params={"query": query, "limit": 100}, timeout=self.timeout)
        r.raise_for_status()
        streams = r.json().get("data", {}).get("result", [])
        out: list[LogLine] = []
        seq = 0
        for st in streams:
            lbl = dict(st.get("stream", {}))
            svc = lbl.get("service_name") or lbl.get("service.name") or lbl.get("Service_Name") or lbl.get("service") or "unknown"
            for ts_ns, line in st.get("values", []):
                seq += 1
                parsed: dict[str, Any] = {}
                if isinstance(line, str) and line.lstrip().startswith("{"):
                    try:
                        parsed = json.loads(line)
                    except Exception:
                        parsed = {}
                trace_id = parsed.get("trace_id") or lbl.get("trace_id") or lbl.get("traceID")
                response_flags = parsed.get("response_flags") or lbl.get("response_flags")
                upstream_cluster = parsed.get("upstream_cluster") or lbl.get("upstream_cluster")
                request_id = parsed.get("request_id") or lbl.get("request_id")
                reporter = parsed.get("reporter") or lbl.get("reporter")
                level = str(parsed.get("level") or lbl.get("level") or lbl.get("detected_level") or "info").lower()
                attrs = {**lbl, **{k: v for k, v in parsed.items() if k not in ("msg", "message")}}
                out.append(
                    LogLine(
                        id=f"LOKI-{seq:03d}",
                        timestamp=str(ts_ns),
                        service=str(parsed.get("service") or svc),
                        level=level,
                        message=str(line),
                        trace_id=str(trace_id) if trace_id else None,
                        attributes=attrs,
                        response_flags=str(response_flags) if response_flags else None,
                        upstream_cluster=str(upstream_cluster) if upstream_cluster else None,
                        request_id=str(request_id) if request_id else None,
                        reporter=str(reporter) if reporter else None,
                    )
                )
        return out


class TempoTraceAdapter:
    """Live TraceQueryPort adapter querying local Tempo TraceQL API (http://localhost:3200)."""

    adapter_name = "live_tempo"

    def __init__(self, base_url: str = "http://localhost:3200", timeout: float = 3.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def is_healthy(self) -> bool:
        try:
            r = httpx.get(f"{self.base_url}/ready", timeout=self.timeout)
            return r.status_code == 200
        except Exception:
            return False

    def get_traces(self, scenario_id: str, reading: str = "corrected") -> list[TraceSpan]:
        return self.query_traceql("{status=error}", scenario_id)

    def _parse_otlp_trace_detail(self, trace_id: str, payload: dict[str, Any], seq_start: int) -> list[TraceSpan]:
        spans_out: list[TraceSpan] = []
        seq = seq_start
        batches = payload.get("batches", []) if isinstance(payload, dict) else []
        kind_map = {1: "INTERNAL", 2: "SERVER", 3: "CLIENT", 4: "PRODUCER", 5: "CONSUMER"}
        for batch in batches:
            res_attrs = {
                a.get("key"): next(iter(a.get("value", {}).values()), None)
                for a in batch.get("resource", {}).get("attributes", [])
                if isinstance(a, dict)
            }
            svc = str(res_attrs.get("service.name") or res_attrs.get("Service_Name") or "unknown")
            for scope_span in batch.get("scopeSpans", []):
                for sp in scope_span.get("spans", []):
                    seq += 1
                    attrs = {
                        a.get("key"): next(iter(a.get("value", {}).values()), None)
                        for a in sp.get("attributes", [])
                        if isinstance(a, dict)
                    }
                    raw_kind = sp.get("kind", 2)
                    span_kind = kind_map.get(raw_kind, str(raw_kind).replace("SPAN_KIND_", "")) if isinstance(raw_kind, int) else str(raw_kind).replace("SPAN_KIND_", "")
                    status_obj = sp.get("status", {})
                    raw_code = status_obj.get("code", "UNSET")
                    status_code = "ERROR" if raw_code in (2, "STATUS_CODE_ERROR", "ERROR") else "OK"
                    start_ns = int(sp.get("startTimeUnixNano", 0) or 0)
                    end_ns = int(sp.get("endTimeUnixNano", 0) or 0)
                    dur_ms = round((end_ns - start_ns) / 1e6, 2) if end_ns >= start_ns and start_ns > 0 else 0.0
                    parent = sp.get("parentSpanId") or None
                    spans_out.append(
                        TraceSpan(
                            id=f"TEMPO-{seq:03d}",
                            trace_id=sp.get("traceId") or trace_id,
                            span_id=str(sp.get("spanId") or f"sp-{seq}"),
                            parent_span_id=str(parent) if parent else None,
                            service=svc,
                            span_kind=span_kind.upper(),
                            status_code=status_code,
                            attributes={**res_attrs, **attrs},
                            name=str(sp.get("name") or ""),
                            duration_ms=dur_ms,
                        )
                    )
        return spans_out

    def query_traceql(self, query: str, scenario_id: str = "") -> list[TraceSpan]:
        r = httpx.get(f"{self.base_url}/api/search", params={"q": query, "limit": 25}, timeout=self.timeout)
        r.raise_for_status()
        traces = r.json().get("traces", [])
        out: list[TraceSpan] = []
        seen_span_keys: set[tuple[str, str]] = set()
        for idx, t in enumerate(traces, start=1):
            tid = str(t.get("traceID", ""))
            detailed: list[TraceSpan] = []
            if tid:
                try:
                    dr = httpx.get(f"{self.base_url}/api/traces/{tid}", timeout=self.timeout)
                    if dr.status_code == 200:
                        detailed = self._parse_otlp_trace_detail(tid, dr.json(), len(out))
                except Exception:
                    detailed = []
            if detailed:
                for sp in detailed:
                    key = (sp.trace_id, sp.span_id)
                    if key not in seen_span_keys:
                        seen_span_keys.add(key)
                        out.append(sp)
            else:
                key = (tid, f"root-{idx}")
                if key not in seen_span_keys:
                    seen_span_keys.add(key)
                    out.append(
                        TraceSpan(
                            id=f"TEMPO-{len(out) + 1:03d}",
                            trace_id=tid,
                            span_id=f"root-{idx}",
                            parent_span_id=None,
                            service=t.get("rootServiceName", "unknown"),
                            span_kind="SERVER",
                            status_code="ERROR",
                            name=t.get("rootTraceName", ""),
                            duration_ms=float(t.get("durationMs", 0)),
                        )
                    )
        return out


class OTelPipelineHealthInspector:
    """R7 Pipeline Validator & Live Fault Detector (Collector config + 3 backends + 3 Section 18 faults)."""

    def __init__(
        self,
        root_dir: Path,
        prometheus: PrometheusMetricsAdapter,
        loki: LokiLogAdapter,
        tempo: TempoTraceAdapter,
        collector_metrics_url: str = "http://localhost:8889/metrics",
        collector_secondary_url: str = "http://localhost:14318",
        timeout: float = 1.5,
    ) -> None:
        self.root_dir = Path(root_dir)
        self.prometheus = prometheus
        self.loki = loki
        self.tempo = tempo
        self.collector_metrics_url = collector_metrics_url
        self.collector_secondary_url = collector_secondary_url
        self.timeout = timeout
        self._dedup_seen_ids: set[str] = set()

    def validate_collector_config(self) -> dict[str, Any]:
        cfg_path = self.root_dir / "stack" / "otel-collector.yaml"
        if not cfg_path.exists():
            return {"valid": False, "path": str(cfg_path), "missing": ["otel-collector.yaml"]}
        data = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
        receivers = data.get("receivers", {})
        processors = data.get("processors", {})
        exporters = data.get("exporters", {})
        pipelines = data.get("service", {}).get("pipelines", {})

        checks = {
            "otlp_receiver": "otlp" in receivers,
            "memory_limiter": "memory_limiter" in processors,
            "batch_processor": "batch" in processors,
            "resource_processor": "resource" in processors,
            "semconv_transform_acl": "transform" in processors,
            "tail_sampling": "tail_sampling" in processors,
            "tempo_exporter": any("tempo" in k for k in exporters),
            "loki_exporter": any("loki" in k for k in exporters),
            "prometheus_exporter": "prometheus" in exporters,
            "all_three_pipelines": all(p in pipelines for p in ("traces", "logs", "metrics")),
        }
        missing = [k for k, ok in checks.items() if not ok]
        return {
            "valid": len(missing) == 0,
            "path": str(cfg_path.relative_to(self.root_dir)),
            "checks": checks,
            "missing": missing,
        }

    def probe_collector(self) -> bool:
        try:
            r = httpx.get(self.collector_metrics_url, timeout=self.timeout)
            return r.status_code == 200
        except Exception:
            return False

    def detect_split_tail_sampler(self, spans: list[TraceSpan]) -> dict[str, Any]:
        """R7 Fault 1: detects split tail-sampling (missing root spans or orphan children across replicas)."""
        by_trace: dict[str, list[TraceSpan]] = {}
        for sp in spans:
            by_trace.setdefault(sp.trace_id, []).append(sp)
        partial_traces: list[str] = []
        for tid, sp_list in by_trace.items():
            span_ids = {s.span_id for s in sp_list}
            has_root = any(not s.parent_span_id for s in sp_list)
            dangling_parent = any(s.parent_span_id and s.parent_span_id not in span_ids for s in sp_list)
            if (not has_root) or dangling_parent:
                partial_traces.append(tid)
        return {
            "fault": "split_tail_sampler",
            "detected": len(partial_traces) > 0,
            "partial_trace_ids": partial_traces,
            "summary": (
                f"Split tail-sampling detected on {len(partial_traces)} trace(s): spans missing parent/root across collector replicas."
                if partial_traces
                else "All inspected traces have coherent root-to-child span trees."
            ),
        }

    def deduplicate_catchup_events(self, events: list[dict[str, Any]]) -> dict[str, Any]:
        """R7 Fault 3: guarantees collector-outage catch-up does not double-count replayed spans/logs."""
        accepted: list[dict[str, Any]] = []
        suppressed = 0
        for ev in events:
            key = str(ev.get("id") or f"{ev.get('trace_id', '')}:{ev.get('span_id', '')}:{ev.get('timestamp', '')}")
            if key in self._dedup_seen_ids:
                suppressed += 1
                continue
            self._dedup_seen_ids.add(key)
            accepted.append(ev)
        return {"accepted_count": len(accepted), "duplicates_suppressed": suppressed, "accepted": accepted}

    def full_diagnostics(self) -> dict[str, Any]:
        config_check = self.validate_collector_config()
        collector_up = self.probe_collector()
        prom_up = self.prometheus.is_healthy()
        loki_up = self.loki.is_healthy()
        tempo_up = self.tempo.is_healthy()

        exemplar_check = (
            self.prometheus.check_exemplars_enabled()
            if prom_up
            else {"exemplars_available": False, "fault_detected": False, "reason": "Prometheus offline (using fixture fallback)."}
        )

        split_sampler_check: dict[str, Any] = {
            "fault": "split_tail_sampler",
            "detected": False,
            "partial_trace_ids": [],
            "summary": "Tempo offline (using fixture fallback).",
        }
        if tempo_up:
            try:
                live_spans = self.tempo.get_traces("live")
                split_sampler_check = self.detect_split_tail_sampler(live_spans)
            except Exception as exc:
                split_sampler_check["summary"] = f"Tempo trace probe error: {exc}"

        degraded_mode = not (collector_up and prom_up and loki_up and tempo_up)
        return {
            "collector_config": config_check,
            "backends": {
                "otel_collector": "healthy" if collector_up else "offline_fallback",
                "prometheus": "healthy" if prom_up else "offline_fallback",
                "loki": "healthy" if loki_up else "offline_fallback",
                "tempo": "healthy" if tempo_up else "offline_fallback",
            },
            "mode": "live_otel_stack" if not degraded_mode else "degraded_fixture_fallback",
            "degraded_mode": degraded_mode,
            "faults": {
                "fault_1_split_tail_sampler": split_sampler_check,
                "fault_2_dropped_exemplars": exemplar_check,
                "fault_3_collector_outage": {
                    "detected": not collector_up,
                    "degraded_fallback_active": degraded_mode,
                    "catchup_deduplication_enabled": True,
                },
            },
        }
