import io
import json
from pathlib import Path
import yaml
import pytest

from backend.adapters.advanced_fixtures import AdvancedRepository, normalize_otlp
from backend.adapters.live_telemetry import (
    LiveTelemetry,
    TelemetryUnavailable,
    load_live,
)
from backend.adapters.otlp_replay import CollectorReplay, metric_payloads
from backend.adapters.sqlite_store import SQLiteStore


def policy():
    return yaml.safe_load(Path("config/advanced.yaml").read_text())


def test_live_query_budget_and_label_escaping_cannot_be_bypassed():
    cfg = policy()
    cfg["telemetry"]["max_query_calls"] = 1
    calls = []

    def open_(req, timeout):
        calls.append(req.full_url)
        return io.BytesIO(
            json.dumps({"status": "success", "data": {"result": []}}).encode()
        )

    data = {
        "scenario": "sample",
        "window": {
            "start": "2026-01-01T00:00:00+00:00",
            "end": "2026-01-01T00:02:00+00:00",
            "step_seconds": 60,
            "points": 2,
        },
        "counters": [],
    }
    live = LiveTelemetry(data, cfg, opener=open_)
    assert live.query_metrics("safe_metric", {"label": 'x"} or up'}) == []
    assert len(calls) == 1 and "%5C%22" in calls[0]
    with pytest.raises(TelemetryUnavailable, match="budget"):
        live.query_metrics("safe_metric")
    with pytest.raises(ValueError):
        live.query_metrics("up} or process_cpu_seconds_total")


def test_otlp_normalizes_base64_ids_enum_names_and_legacy_status():
    payload = {
        "traces": {
            "resourceSpans": [
                {
                    "resource": {"attributes": []},
                    "scopeSpans": [
                        {
                            "spans": [
                                {
                                    "traceId": "AAAAAAAAAAAAAAAAAAAAAQ==",
                                    "spanId": "AAAAAAAAAAE=",
                                    "kind": "SPAN_KIND_CLIENT",
                                    "status": {"code": "STATUS_CODE_ERROR"},
                                    "attributes": [
                                        {
                                            "key": "http.status_code",
                                            "value": {"intValue": "503"},
                                        }
                                    ],
                                }
                            ]
                        }
                    ],
                }
            ]
        }
    }
    spans, _ = normalize_otlp(payload)
    assert spans[0]["trace_id"] == "0" * 31 + "1"
    assert spans[0]["id"] == "0" * 15 + "1" and spans[0]["kind"] == 3
    assert spans[0]["status"]["code"] == 2
    assert spans[0]["attributes"]["http.response.status_code"] == "503"


def test_collector_outage_preserves_fixture_input_and_marks_read_only(monkeypatch):
    original = AdvancedRepository(Path("problem/fixtures/advanced")).load("I")

    def fail(*args, **kwargs):
        raise TelemetryUnavailable("Collector down")

    monkeypatch.setattr(LiveTelemetry, "collector_ready", fail)
    returned, status = load_live(original, policy())
    assert returned is original
    assert (
        status["degraded"]
        and status["read_only"]
        and status["source"] == "fixture fallback"
    )


def test_replay_ledger_survives_restart_and_suppresses_duplicate_log_posts(
    tmp_path, monkeypatch
):
    data = {
        "scenario": "sample",
        "window": {"start": "2026-01-01T00:00:00+00:00", "step_seconds": 60},
        "counters": [
            {
                "name": "requests_total",
                "labels": {},
                "values": [10, None, 20],
                "type": "counter",
            }
        ],
        "otlp": {"traces": {"resourceSpans": []}, "logs": {"resourceLogs": []}},
    }
    calls = []

    def send(req, timeout):
        calls.append(req.full_url)
        return io.BytesIO(b"{}")

    monkeypatch.setattr("backend.adapters.otlp_replay.urlopen", send)
    database = tmp_path / "delivery.db"
    first = CollectorReplay(SQLiteStore(database), policy()["live"]).replay(data)
    second = CollectorReplay(SQLiteStore(database), policy()["live"]).replay(data)
    assert not first["degraded"] and not second["degraded"]
    assert len(calls) == 3 and all(b["replayed"] for b in second["batches"])
    points = list(metric_payloads(data))[0]["resourceMetrics"][0]["scopeMetrics"][0][
        "metrics"
    ][0]["sum"]["dataPoints"]
    assert len(points) == 2  # A missing scrape was not turned into a zero sample.
