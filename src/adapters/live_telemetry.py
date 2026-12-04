"""Live Free Local Telemetry Stack Adapters (Prometheus, Loki, Tempo) — swappable by config (Section 19)."""
from __future__ import annotations

from typing import Any, Optional

import httpx

from src.domain.models import CounterSeries, LogLine, MetricSeries, RequestObservation, TraceSpan


class PrometheusMetricsAdapter:
    """Live MetricsQueryPort adapter querying local Prometheus HTTP API (http://localhost:9090)."""

    adapter_name = "live_prometheus"

    def __init__(self, base_url: str = "http://localhost:9090", timeout: float = 3.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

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

    def get_context(self, scenario_id: str, reading: str = "corrected") -> dict[str, Any]:
        if not self.is_healthy():
            raise ConnectionError(f"Prometheus unreachable at {self.base_url}")
        return {"_title": f"Live Prometheus ({scenario_id})", "mesh_mode": "sidecar", "protocol": "HTTP/1.1"}

    def get_window(self, scenario_id: str, reading: str = "corrected") -> dict[str, Any]:
        if not self.is_healthy():
            raise ConnectionError(f"Prometheus unreachable at {self.base_url}")
        return {"step_seconds": 60}

    def get_request_observations(self, scenario_id: str, reading: str = "corrected") -> list[RequestObservation]:
        return []

    def get_metric_series(self, scenario_id: str, reading: str = "corrected") -> list[MetricSeries]:
        res = self.query_promql('istio_requests_total', scenario_id)
        out: list[MetricSeries] = []
        for idx, item in enumerate(res.get("data", {}).get("data", {}).get("result", []), start=1):
            metric = item.get("metric", {})
            val = float(item.get("value", [0, 0])[1])
            out.append(MetricSeries(id=f"PROM-{idx:03d}", name=metric.get("__name__", "istio_requests_total"), labels=metric, window_start="", window_end="", value=val))
        return out

    def get_counter_series(self, scenario_id: str) -> list[CounterSeries]:
        return []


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
        r = httpx.get(f"{self.base_url}/loki/api/v1/query_range", params={"query": query, "limit": 50}, timeout=self.timeout)
        r.raise_for_status()
        streams = r.json().get("data", {}).get("result", [])
        out: list[LogLine] = []
        seq = 0
        for st in streams:
            lbl = st.get("stream", {})
            svc = lbl.get("service_name", lbl.get("service", "unknown"))
            for ts_ns, line in st.get("values", []):
                seq += 1
                out.append(LogLine(id=f"LOKI-{seq:03d}", timestamp=str(ts_ns), service=svc, level="info", message=line, attributes=lbl))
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

    def query_traceql(self, query: str, scenario_id: str = "") -> list[TraceSpan]:
        r = httpx.get(f"{self.base_url}/api/search", params={"q": query, "limit": 20}, timeout=self.timeout)
        r.raise_for_status()
        traces = r.json().get("traces", [])
        out: list[TraceSpan] = []
        for idx, t in enumerate(traces, start=1):
            out.append(
                TraceSpan(
                    id=f"TEMPO-{idx:03d}",
                    trace_id=t.get("traceID", ""),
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
