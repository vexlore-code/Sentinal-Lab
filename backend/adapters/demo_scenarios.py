"""Opt-in Q/R fixtures. Advanced snapshot conversion is explicitly not R8 ingestion."""

from dataclasses import replace
from datetime import datetime, timedelta
import hashlib
import json
from pathlib import Path
from backend.adapters.fixture_loader import FixtureScenarioRepository
from backend.core.models import FixtureScenario, MetricSeries, RequestObservation


def attrs(items):
    return {item["key"]: next(iter(item.get("value", {}).values()), None) for item in items}


def record_id(record):
    return hashlib.sha256(json.dumps(record, sort_keys=True).encode()).hexdigest()[:20]


def counter_delta(series, points):
    values = series["values"][-(points + 1):]
    return sum(max(float(b) - float(a), 0) if float(b) >= float(a) else float(b)
               for a, b in zip(values, values[1:]) if a is not None and b is not None)


class DemoFixtureRepository(FixtureScenarioRepository):
    def __init__(self, fixture_dir, root, config):
        super().__init__(fixture_dir)
        self.root, self.config = Path(root), config
        self.extensions = config.get("scenario_extensions", {})

    def list_scenarios(self, include_extensions=False):
        base = super().list_scenarios()
        return base + [name for name in self.extensions if name not in base] if include_extensions else base

    def load(self, scenario):
        extension = self.extensions.get(scenario)
        if not extension:
            return super().load(scenario)
        if extension["kind"] == "fault_replay":
            base = super().load(extension["base_scenario"])
            return replace(base, scenario=scenario, title=extension["title"],
                           extra={**base.extra, "reasoning_adapter": "fault", "fault_suite": True,
                                  "reading": f"Fault replay on {base.scenario} baseline telemetry; no model or new incident measurements."})
        return self._advanced_snapshot(scenario, extension)

    def _advanced_snapshot(self, scenario, extension):
        path = self.root / extension["source"]
        raw = json.loads(path.read_text())
        spans, logs = [], []
        for resource in raw["otlp"]["traces"].get("resourceSpans", []):
            service = attrs(resource.get("resource", {}).get("attributes", []))["service.name"]
            for scope in resource.get("scopeSpans", []):
                for span in scope.get("spans", []):
                    data = attrs(span.get("attributes", []))
                    if "http.status_code" in data:
                        data.setdefault("http.response.status_code", data["http.status_code"])
                    spans.append({"id": span["spanId"], "trace_id": span["traceId"], "span_id": span["spanId"],
                                  "parent_span_id": span.get("parentSpanId", ""), "service": service,
                                  "span_kind": {2: "SERVER", 3: "CLIENT"}.get(span.get("kind"), "INTERNAL"),
                                  "status_code": "ERROR" if span.get("status", {}).get("code") == 2 else "OK",
                                  "attributes": data, "original_record": span})
        for resource in raw["otlp"]["logs"].get("resourceLogs", []):
            service = attrs(resource.get("resource", {}).get("attributes", []))["service.name"]
            for scope in resource.get("scopeLogs", []):
                for log in scope.get("logRecords", []):
                    logs.append({"id": record_id(log), "timestamp": log.get("timeUnixNano"), "service": service,
                                 "level": log.get("severityText", "INFO"), "message": log.get("body", {}).get("stringValue", ""),
                                 "trace_id": log.get("traceId"), "attributes": attrs(log.get("attributes", [])), "original_record": log})
        failing = next(s for s in spans if s["span_kind"] == "CLIENT" and s["status_code"] == "ERROR")
        caller = failing["service"]
        destinations = sorted({s["attributes"]["server.address"] for s in spans if s["span_kind"] == "CLIENT" and s["attributes"].get("server.address")})
        route = next((s["attributes"]["http.route"] for s in spans if s["attributes"].get("http.route")), "")
        seconds = int(self.config["snapshot_seconds"])
        points = max(1, seconds // int(raw["window"]["step_seconds"]))
        end = datetime.fromisoformat(raw["window"]["end"])
        start = end - timedelta(seconds=seconds)
        metrics = tuple(MetricSeries(record_id({"name": c["name"], "labels": c["labels"]}), c["name"], c["labels"], start.isoformat(), end.isoformat(),
                                    float(c["values"][-1] or 0) if c.get("type") == "gauge" else counter_delta(c, points)) for c in raw["counters"])
        observations = []
        # The supplied advanced format has edge successes and source-side upstream failures.
        # Do not also count the corresponding destination-side dependency series.
        for c in raw["counters"]:
            labels = c["labels"]
            if c["name"] != self.config["request_counter"]:
                continue
            code = int(labels.get("response_code", 0))
            selected = ((labels.get("reporter") == "destination" and labels.get("destination_service") == caller and code < 500)
                        or (labels.get("reporter") == "source" and labels.get("source_workload") == caller and code >= 500))
            if selected:
                count = int(counter_delta(c, points))
                observations.extend(RequestObservation(i * seconds / max(count, 1), route, caller, "error" if code >= 500 else "success", 1, False, False)
                                    for i in range(count))
        revisions = []
        kinds = self.config["resource_kinds"]
        for event in raw["change_events"]:
            if not all(key in event for key in ("field", "previous", "current", "path")):
                continue
            parts = Path(event["path"])
            kind = kinds.get(parts.parts[0])
            if not kind:
                continue
            revisions.append({"id": record_id(event), "source": event["source"], "object_kind": kind,
                              "object_name": parts.stem, "field": event["field"], "previous_value": str(event["previous"]),
                              "current_value": str(event["current"]), "commit_sha": event.get("sha", ""),
                              "author": event.get("author", ""), "merged_by": event.get("merged_by"),
                              "committed_at": event["at"], "merged_at": event["at"], "synced_at": event["at"],
                              "message": event.get("message", ""), "is_emergency": bool(event.get("is_emergency")),
                              "repository": event.get("repo", ""), "path": event["path"], "original_record": event})
        context = {**raw["context"], "edge_path": [caller, *destinations],
                   "human_principals": sorted({r["author"] for r in revisions}),
                   "decision_time": end.isoformat()}
        return FixtureScenario(scenario=scenario, title=raw["title"], window_start=start.isoformat(), window_end=end.isoformat(),
                               requests_per_second=len(observations) / seconds, context=context, observations=tuple(observations),
                               metrics=metrics, log_lines=tuple(logs), trace_spans=tuple(spans), config_revisions=tuple(revisions),
                               corrections=(), source_path=str(path), extra={"reading": "Derived final-five-minute counter snapshot from supplied advanced OTLP/counters; not the R8 72-hour evaluator.",
                                                                         "change_events": raw["change_events"]})
