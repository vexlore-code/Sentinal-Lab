"""Replay all three signals through a real Collector, with a persistent send ledger.

Accepted means Collector HTTP acceptance, not proof that every exporter committed.
Ambiguous timeouts are not automatically resent; logs are not inherently idempotent.
"""

from datetime import datetime, timezone
import hashlib
import json
from copy import deepcopy
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from backend.adapters.outbound import outbound, AdapterBlocked
from backend.adapters.telemetry import tracer


def metric_payloads(data, series_per_batch=2):
    start = (
        int(datetime.fromisoformat(data["window"]["start"]).timestamp()) * 1_000_000_000
    )
    step = int(data["window"]["step_seconds"]) * 1_000_000_000
    metrics = []
    for series in data["counters"]:
        labels = {**series["labels"], "scenario_id": data["scenario"]}
        attrs = [
            {"key": str(key), "value": {"stringValue": str(value)}}
            for key, value in labels.items()
        ]
        points = []
        began = start - step
        previous = None
        for index, value in enumerate(series["values"]):
            if value is None:
                continue
            if previous is not None and value < previous:
                began = start + index * step - 1
            points.append(
                {
                    "attributes": attrs,
                    "startTimeUnixNano": str(began),
                    "timeUnixNano": str(start + index * step),
                    "asDouble": float(value),
                }
            )
            previous = value
        metric = {"name": series["name"]}
        if series.get("type", "counter") == "gauge":
            metric["gauge"] = {"dataPoints": points}
        else:
            metric["sum"] = {
                "aggregationTemporality": 2,
                "isMonotonic": True,
                "dataPoints": points,
            }
        metrics.append(metric)
    for index in range(0, len(metrics), series_per_batch):
        yield {
            "resourceMetrics": [
                {
                    "resource": {
                        "attributes": [
                            {
                                "key": "service.name",
                                "value": {"stringValue": "sentinal-fixture-replay"},
                            }
                        ]
                    },
                    "scopeMetrics": [
                        {
                            "scope": {"name": "fixture-replay"},
                            "metrics": metrics[index : index + series_per_batch],
                        }
                    ],
                }
            ]
        }


class CollectorReplay:
    def __init__(self, store, config):
        self.store, self.config = store, config

    def replay(self, data, retry_metrics=False):
        with tracer.start_as_current_span("collect.replay"):
            return self._replay(data, retry_metrics)

    def _replay(self, data, retry_metrics=False):
        payloads = [("metrics", value) for value in metric_payloads(data)]
        signals = deepcopy(data["otlp"])
        for signal, key in [("traces", "resourceSpans"), ("logs", "resourceLogs")]:
            for resource in signals[signal].get(key, []):
                resource.setdefault("resource", {}).setdefault("attributes", []).append(
                    {"key": "scenario.id", "value": {"stringValue": data["scenario"]}}
                )
        payloads += [("traces", signals["traces"]), ("logs", signals["logs"])]
        results = []
        for signal, payload in payloads:
            body = json.dumps(payload, separators=(",", ":")).encode()
            key = hashlib.sha256(
                self.config["collector_url"].encode() + signal.encode() + body
            ).hexdigest()
            with self.store.transaction() as tx:
                row = tx.connection.execute(
                    "SELECT state FROM telemetry_deliveries WHERE delivery_key=?",
                    (key,),
                ).fetchone()
                retry = (
                    retry_metrics
                    and signal == "metrics"
                    and row
                    and row[0] == "ACCEPTED"
                )
                if (
                    row
                    and row[0] in ("ACCEPTED", "IN_FLIGHT", "UNCERTAIN", "PARTIAL")
                    and not retry
                ):
                    results.append(
                        {"signal": signal, "state": row[0], "replayed": True}
                    )
                    continue
                tx.connection.execute(
                    "INSERT INTO telemetry_deliveries VALUES(?,?,'IN_FLIGHT',NULL,?) ON CONFLICT(delivery_key) DO UPDATE SET state='IN_FLIGHT',error=NULL,updated_at=excluded.updated_at",
                    (key, signal, datetime.now(timezone.utc).isoformat()),
                )
            error = None
            try:
                req = Request(
                    self.config["collector_url"].rstrip("/") + "/v1/" + signal,
                    data=body,
                    headers={"Content-Type": "application/json"},
                )
                with outbound.call(
                    "collector:" + self.config["collector_url"], self.config["outbound"]
                ), urlopen(req, timeout=self.config["timeout_seconds"]) as response:
                    result = json.loads(response.read() or b"{}")
                partial = result.get("partialSuccess", {})
                state = (
                    "PARTIAL"
                    if any(
                        partial.get(name, 0)
                        for name in (
                            "rejectedDataPoints",
                            "rejectedSpans",
                            "rejectedLogRecords",
                        )
                    )
                    else "ACCEPTED"
                )
            except AdapterBlocked:
                state, error = "RETRYABLE", "Collector circuit or concurrency limit"
            except HTTPError as exc:
                state, error = "RETRYABLE", f"Collector HTTP {exc.code}"
            except URLError as exc:
                refused = getattr(exc.reason, "errno", None) in (111, 61)
                state, error = ("RETRYABLE" if refused else "UNCERTAIN"), type(
                    exc.reason
                ).__name__
            except TimeoutError:
                state, error = "UNCERTAIN", "Collector acknowledgement timeout"
            with self.store.transaction() as tx:
                tx.connection.execute(
                    "UPDATE telemetry_deliveries SET state=?,error=?,updated_at=? WHERE delivery_key=?",
                    (state, error, datetime.now(timezone.utc).isoformat(), key),
                )
            results.append(
                {"signal": signal, "state": state, "error": error, "replayed": False}
            )
            if state not in ("ACCEPTED",):
                break
        return {
            "scenario": data["scenario"],
            "source": "OTLP HTTP to configured Collector",
            "batches": results,
            "degraded": any(r["state"] != "ACCEPTED" for r in results),
            "delivery_scope": "Collector acceptance; exporter delivery must be verified by backend queries",
        }
