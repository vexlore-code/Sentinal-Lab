"""Whitelist-based advanced fixture repository and OTLP anti-corruption layer."""

import hashlib
import base64
import json
from pathlib import Path


def identity(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()[:24]


def attributes(items):
    result = {}
    for item in items:
        value = item.get("value", {})
        result[item["key"]] = next(iter(value.values()), None)
    if "http.status_code" in result:
        result.setdefault("http.response.status_code", result.pop("http.status_code"))
    return result


def normalize_otlp(otlp):
    spans, logs = [], []
    for resource in otlp.get("traces", {}).get("resourceSpans", []):
        service = attributes(resource.get("resource", {}).get("attributes", [])).get(
            "service.name"
        )
        for scope in resource.get("scopeSpans", []):
            for item in scope.get("spans", []):

                def hex_id(value, length):
                    if len(value) == length:
                        return value
                    try:
                        return base64.b64decode(value, validate=True).hex()
                    except ValueError:
                        return value

                trace_id = hex_id(item["traceId"], 32)
                span_id = hex_id(item["spanId"], 16)
                kind = {
                    "SPAN_KIND_SERVER": 2,
                    "SPAN_KIND_CLIENT": 3,
                    "SPAN_KIND_INTERNAL": 1,
                }.get(item.get("kind"), item.get("kind"))
                status = dict(item.get("status", {}))
                status["code"] = {
                    "STATUS_CODE_ERROR": 2,
                    "STATUS_CODE_OK": 1,
                    "STATUS_CODE_UNSET": 0,
                }.get(status.get("code"), status.get("code", 0))
                spans.append(
                    {
                        **item,
                        "id": span_id,
                        "spanId": span_id,
                        "service": service,
                        "kind": kind,
                        "status": status,
                        "parentSpanId": hex_id(item.get("parentSpanId", ""), 16),
                        "trace_id": trace_id,
                        "traceId": trace_id,
                        "attributes": attributes(item.get("attributes", [])),
                    }
                )
    for resource in otlp.get("logs", {}).get("resourceLogs", []):
        service = attributes(resource.get("resource", {}).get("attributes", [])).get(
            "service.name"
        )
        for scope in resource.get("scopeLogs", []):
            for item in scope.get("logRecords", []):
                logs.append(
                    {
                        "id": identity(item),
                        "service": service,
                        "trace_id": item.get("traceId"),
                        "at": item.get("timeUnixNano"),
                        "severity": item.get("severityText"),
                        "body": item.get("body", {}).get("stringValue", ""),
                        "attributes": attributes(item.get("attributes", [])),
                    }
                )
    return spans, logs


class AdvancedRepository:
    def __init__(self, root):
        self.root = Path(root)
        index = json.loads((self.root / "index.json").read_text())
        self.entries = {
            entry["id"]: entry for entry in index["scenarios"] + index["variants"]
        }

    def list(self):
        return [
            {"id": key, "title": entry["title"]} for key, entry in self.entries.items()
        ]

    def load(self, scenario_id):
        key = scenario_id if scenario_id in self.entries else scenario_id.upper()
        if key not in self.entries:
            raise KeyError(scenario_id)
        data = json.loads((self.root / self.entries[key]["file"]).read_text())
        spans, logs = normalize_otlp(data["otlp"])
        data["spans"], data["logs"] = spans, logs
        for metric in data["counters"]:
            metric["id"] = identity(
                {"name": metric["name"], "labels": metric["labels"]}
            )
        data["changes"] = [
            {**event, "id": identity(event)} for event in data["change_events"]
        ]
        return data


class FixtureTelemetry:
    def __init__(self, data):
        self.data, self.calls = data, 0

    def query_metrics(self, name=None, labels=None):
        self.calls += 1
        return [
            s
            for s in self.data["counters"]
            if (name is None or s["name"] == name)
            and all(s["labels"].get(k) == v for k, v in (labels or {}).items())
        ]

    def query_logs(self, service=None, trace_id=None, limit=100):
        self.calls += 1
        return [
            s
            for s in self.data["logs"]
            if (service is None or s["service"] == service)
            and (trace_id is None or s.get("trace_id") == trace_id)
        ][:limit]

    def get_trace(self, trace_id):
        self.calls += 1
        return [s for s in self.data["spans"] if s["trace_id"] == trace_id]

    def search_traces(self, limit=12):
        self.calls += 1
        return sorted({s["trace_id"] for s in self.data["spans"]})[:limit]

    def query_exemplars(self):
        self.calls += 1
        return self.data.get("exemplars", [])

    def list_changes(self, sources=None):
        self.calls += 1
        return [
            event
            for event in self.data["changes"]
            if sources is None or event["source"] in sources
        ]
