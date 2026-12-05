"""Real PromQL/LogQL/Tempo queries with per-analysis request limits and failover."""

from datetime import datetime
import json
import math
import re
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from backend.adapters.advanced_fixtures import identity, normalize_otlp
from backend.adapters.telemetry import tracer
from backend.adapters.outbound import outbound


class TelemetryUnavailable(RuntimeError):
    pass


class LiveTelemetry:
    def __init__(self, data, policy, opener=urlopen):
        self.data, self.policy, self.opener = data, policy, opener
        self.calls = 0
        self.links = []

    def get(self, base, path, params=None, optional=False):
        if self.calls >= self.policy["telemetry"]["max_query_calls"]:
            raise TelemetryUnavailable("Telemetry query budget exhausted")
        self.calls += 1
        url = base.rstrip("/") + path + ("?" + urlencode(params) if params else "")
        self.links.append(url)
        try:
            with outbound.call(
                "query:" + base, self.policy["live"]["outbound"]
            ), tracer.start_as_current_span("telemetry.query") as span:
                span.set_attribute("telemetry.path", path)
                try:
                    with self.opener(
                        Request(url, headers={"Accept": "application/json"}),
                        timeout=self.policy["live"]["timeout_seconds"],
                    ) as response:
                        return json.loads(response.read() or b"{}")
                except HTTPError as error:
                    if optional and error.code == 404:
                        return {}
                    raise
        except HTTPError as error:
            if optional and error.code == 404:
                return {}
            raise TelemetryUnavailable(f"Telemetry HTTP {error.code}") from error
        except Exception as error:
            raise TelemetryUnavailable(
                f"Telemetry unavailable ({type(error).__name__})"
            ) from error

    def collector_ready(self):
        return self.get(self.policy["live"]["collector_health_url"], "/")

    def query_metrics(self, name=None, labels=None):
        if name is not None and not re.fullmatch(r"[a-zA-Z_:][a-zA-Z0-9_:]*", name):
            raise ValueError("Invalid metric name")
        match = {**(labels or {}), "scenario_id": self.data["scenario"]}
        if name:
            match["__name__"] = name
        for key in match:
            if not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]*", key):
                raise ValueError("Invalid label name")
        selector = (
            "{"
            + ",".join(
                f"{key}={json.dumps(str(value))}" for key, value in match.items()
            )
            + "}"
        )
        window = self.data["window"]
        start = datetime.fromisoformat(window["start"]).timestamp()
        end = datetime.fromisoformat(window["end"]).timestamp() - window["step_seconds"]
        result = self.get(
            self.policy["live"]["prometheus_url"],
            "/api/v1/query_range",
            {
                "query": f"last_over_time({selector}[{window['step_seconds']}s])",
                "start": start,
                "end": end,
                "step": window["step_seconds"],
            },
        )
        if result.get("status") != "success":
            raise TelemetryUnavailable("Prometheus rejected query")
        output = []
        types = {
            item["name"]: item.get("type", "counter") for item in self.data["counters"]
        }
        for row in result.get("data", {}).get("result", [])[
            : self.policy["telemetry"]["max_result_series"]
        ]:
            attrs = dict(row["metric"])
            metric = attrs.pop("__name__", name)
            attrs.pop("scenario_id", None)
            values = [None] * window["points"]
            for at, value in row.get("values", []):
                index = round((float(at) - start) / window["step_seconds"])
                number = float(value)
                if 0 <= index < len(values) and math.isfinite(number):
                    values[index] = number
            output.append(
                {
                    "id": identity({"name": metric, "labels": attrs}),
                    "name": metric,
                    "labels": attrs,
                    "values": values,
                    "type": types.get(metric, "counter"),
                }
            )
        return output

    def query_logs(self, service=None, trace_id=None, limit=100):
        selector = (
            "{service_name=" + json.dumps(service) + "}"
            if service
            else '{service_name=~".+"}'
        )
        query = selector + " | scenario_id=" + json.dumps(self.data["scenario"])
        if trace_id:
            query += " | trace_id=" + json.dumps(trace_id)
        window = self.data["window"]
        start = int(datetime.fromisoformat(window["start"]).timestamp()) * 1_000_000_000
        end = int(datetime.fromisoformat(window["end"]).timestamp()) * 1_000_000_000
        result = self.get(
            self.policy["live"]["loki_url"],
            "/loki/api/v1/query_range",
            {
                "query": query,
                "start": start,
                "end": end,
                "limit": min(max(1, limit), 1000),
                "direction": "forward",
            },
        )
        if result.get("status") != "success":
            raise TelemetryUnavailable("Loki rejected query")
        output = []
        for stream in result.get("data", {}).get("result", []):
            for value in stream.get("values", []):
                metadata = {**stream["stream"], **(value[2] if len(value) > 2 else {})}
                item = {
                    "service": stream["stream"].get("service_name"),
                    "at": value[0],
                    "body": value[1],
                    "trace_id": metadata.get("trace_id"),
                    "attributes": metadata,
                    "severity": metadata.get("severity_text"),
                }
                output.append({"id": identity(item), **item})
        return output

    def get_trace(self, trace_id):
        if not re.fullmatch(r"[a-fA-F0-9]{32}", trace_id):
            raise ValueError("Invalid trace ID")
        result = self.get(
            self.policy["live"]["tempo_url"], "/api/traces/" + trace_id, optional=True
        )
        spans, _ = normalize_otlp(
            {
                "traces": {
                    "resourceSpans": result.get(
                        "batches", result.get("resourceSpans", [])
                    )
                }
            }
        )
        return spans

    def search_traces(self, limit=12):
        window = self.data["window"]
        result = self.get(
            self.policy["live"]["tempo_url"],
            "/api/search",
            {
                "q": "{ resource.scenario.id = "
                + json.dumps(self.data["scenario"])
                + " }",
                "start": int(datetime.fromisoformat(window["start"]).timestamp()),
                # Historical OTLP may still live in a newly ingested block. Include
                # ingest time in discovery, then validate actual span times below.
                "end": max(
                    int(datetime.fromisoformat(window["end"]).timestamp()),
                    int(time.time()) + 1,
                ),
                "limit": min(limit, self.policy["telemetry"]["max_traces"]),
            },
        )
        ids = [row["traceID"] for row in result.get("traces", [])]
        # Tempo's recent-ingester search is selected by omitting time bounds.
        # Historical replay can live in a recent block whose metadata uses
        # ingest time. Query both paths, then filter retrieved span timestamps.
        if len(ids) < limit:
            recent = self.get(
                self.policy["live"]["tempo_url"],
                "/api/search",
                {
                    "q": "{ resource.scenario.id = "
                    + json.dumps(self.data["scenario"])
                    + " }",
                    "limit": min(limit, self.policy["telemetry"]["max_traces"]),
                },
            )
            ids.extend(row["traceID"] for row in recent.get("traces", []))
        return list(
            dict.fromkeys(
                value.zfill(32) if re.fullmatch(r"[a-fA-F0-9]{1,32}", value) else value
                for value in ids
            )
        )[:limit]

    def query_exemplars(self):
        result = self.get(
            self.policy["live"]["prometheus_url"],
            "/api/v1/query_exemplars",
            {
                "query": "{scenario_id=" + json.dumps(self.data["scenario"]) + "}",
                "start": datetime.fromisoformat(
                    self.data["window"]["start"]
                ).timestamp(),
                "end": datetime.fromisoformat(self.data["window"]["end"]).timestamp(),
            },
        )
        if result.get("status") != "success":
            raise TelemetryUnavailable("Prometheus rejected exemplar query")
        return result.get("data", [])


def load_live(data, policy):
    live = LiveTelemetry(data, policy)
    try:
        live.collector_ready()
        metrics = live.query_metrics()
        if not metrics:
            raise TelemetryUnavailable("No scenario metrics available in Prometheus")
        logs = live.query_logs()
        exemplars = live.query_exemplars()
        discovered = live.search_traces(policy["telemetry"]["max_traces"])
        trace_ids = sorted(
            set(discovered)
            | {log.get("trace_id") for log in logs if log.get("trace_id")}
            | {
                e.get("labels", {}).get("trace_id")
                for series in exemplars
                for e in series.get("exemplars", [])
                if e.get("labels", {}).get("trace_id")
            }
        )
        valid_ids = [
            value for value in trace_ids if re.fullmatch(r"[a-fA-F0-9]{32}", value)
        ]
        capacity = min(
            policy["telemetry"]["max_traces"],
            policy["telemetry"]["max_query_calls"] - live.calls,
        )
        spans = []
        for trace_id in valid_ids[:capacity]:
            spans.extend(live.get_trace(trace_id))
        start_ns = int(
            datetime.fromisoformat(data["window"]["start"]).timestamp() * 1e9
        )
        end_ns = int(datetime.fromisoformat(data["window"]["end"]).timestamp() * 1e9)
        spans = [
            span
            for span in spans
            if start_ns <= int(span.get("startTimeUnixNano", start_ns)) <= end_ns
        ]
        query_gaps = []
        if len(valid_ids) > capacity:
            query_gaps.append(
                {
                    "kind": "query_truncated",
                    "reason": "Trace query budget reached",
                    "omitted": len(valid_ids) - capacity,
                }
            )
        if policy.get("correlation", {}).get("expect_exemplars") and not exemplars:
            query_gaps.append(
                {
                    "kind": "exemplars_unavailable",
                    "reason": "No exemplars returned; metric-to-trace join unavailable, possibly dropped in the pipeline",
                }
            )
        return {
            **data,
            "counters": metrics,
            "logs": logs,
            "spans": spans,
            "exemplars": exemplars,
            "query_gaps": query_gaps,
        }, {
            "source": "live backends; fixture change-event catalogue",
            "degraded": False,
            "read_only": False,
            "query_calls": live.calls,
            "query_links": live.links,
        }
    except TelemetryUnavailable as error:
        return data, {
            "source": "fixture fallback",
            "degraded": True,
            "read_only": True,
            "degraded_reason": str(error),
            "query_calls": live.calls,
            "query_links": live.links,
        }
