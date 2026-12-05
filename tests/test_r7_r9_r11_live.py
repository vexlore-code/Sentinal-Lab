"""End-to-end integration tests for upgraded R7 (OTel Pipeline + 3 Faults), R9 (Live PromQL/LogQL/TraceQL), and R11 (Real GitOps Git Repo Saga)."""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import yaml
from fastapi.testclient import TestClient

from src.adapters.live_telemetry import (
    LokiLogAdapter,
    OTelPipelineHealthInspector,
    PrometheusMetricsAdapter,
    TempoTraceAdapter,
)
from src.adapters.remediation import GitPullRequestRemediationAdapter
from src.api.app import create_app
from src.container import AppContainer
from src.domain.models import IdempotencyClass, LadderLevel, RemediationAction
from src.domain.saga import RemediationSagaCoordinator


class _LiveTelemetryMockServer:
    """Real local HTTP server speaking Prometheus, Loki, Tempo, and OTel Collector wire protocols."""

    def __init__(self, exemplar_count: int = 0, split_trace: bool = False) -> None:
        self.exemplar_count = exemplar_count
        self.split_trace = split_trace
        parent = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, _fmt, *_args):
                pass

            def _send_json(self, code: int, payload: dict) -> None:
                body = json.dumps(payload).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self) -> None:  # noqa: N802
                if self.path.startswith("/-/ready") or self.path.startswith("/ready") or self.path.startswith("/metrics"):
                    body = b"ok"
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return

                if self.path.startswith("/api/v1/query_range"):
                    # Includes an intentional 180s scrape gap between t=1060 and t=1240 (step=60s -> 2 None slots)
                    self._send_json(
                        200,
                        {
                            "status": "success",
                            "data": {
                                "resultType": "matrix",
                                "result": [
                                    {
                                        "metric": {
                                            "__name__": "istio_requests_total",
                                            "reporter": "source",
                                            "source_workload": "payments-api",
                                            "destination_service": "ledger-service",
                                            "response_code": "503",
                                            "response_flags": "UO",
                                        },
                                        "values": [
                                            [1000, "100"],
                                            [1060, "150"],
                                            [1240, "280"],
                                            [1300, "340"],
                                        ],
                                    }
                                ],
                            },
                        },
                    )
                    return

                if self.path.startswith("/api/v1/query_exemplars"):
                    exemplars = (
                        [{"seriesLabels": {"service": "payments-api"}, "exemplars": [{"labels": {"trace_id": "tr-1"}, "value": "0.42", "timestamp": 1000}]}]
                        if parent.exemplar_count > 0
                        else []
                    )
                    self._send_json(200, {"status": "success", "data": exemplars})
                    return

                if self.path.startswith("/api/v1/query"):
                    self._send_json(
                        200,
                        {
                            "status": "success",
                            "data": {
                                "resultType": "vector",
                                "result": [
                                    {
                                        "metric": {"__name__": "istio_requests_total", "response_code": "503", "response_flags": "UO"},
                                        "value": [1300, "340"],
                                    }
                                ],
                            },
                        },
                    )
                    return

                if self.path.startswith("/loki/api/v1/query_range"):
                    self._send_json(
                        200,
                        {
                            "status": "success",
                            "data": {
                                "result": [
                                    {
                                        "stream": {"Service_Name": "payments-api", "level": "warn"},
                                        "values": [
                                            [
                                                "1733191500000000000",
                                                json.dumps({
                                                    "msg": "upstream connect error: overflow",
                                                    "trace_id": "tr-live-1",
                                                    "response_flags": "UO",
                                                    "upstream_cluster": "outbound|8080||ledger-service",
                                                    "reporter": "source",
                                                }),
                                            ]
                                        ],
                                    }
                                ]
                            },
                        },
                    )
                    return

                if self.path.startswith("/api/search"):
                    self._send_json(
                        200,
                        {
                            "traces": [
                                {
                                    "traceID": "tr-live-1",
                                    "rootServiceName": "payments-api",
                                    "rootTraceName": "POST /v1/payments/charge",
                                    "durationMs": 48,
                                }
                            ]
                        },
                    )
                    return

                if self.path.startswith("/api/traces/tr-live-1"):
                    spans = (
                        [
                            {
                                "traceId": "tr-live-1",
                                "spanId": "sp-child-only",
                                "parentSpanId": "sp-missing-root",
                                "name": "POST ledger-service",
                                "kind": 3,
                                "startTimeUnixNano": "1000000000",
                                "endTimeUnixNano": "1045000000",
                                "status": {"code": 2},
                                "attributes": [{"key": "http.status_code", "value": {"intValue": 503}}],
                            }
                        ]
                        if parent.split_trace
                        else [
                            {
                                "traceId": "tr-live-1",
                                "spanId": "sp-root",
                                "parentSpanId": "",
                                "name": "POST /v1/payments/charge",
                                "kind": 2,
                                "startTimeUnixNano": "1000000000",
                                "endTimeUnixNano": "1050000000",
                                "status": {"code": 2},
                                "attributes": [{"key": "http.response.status_code", "value": {"intValue": 503}}],
                            },
                            {
                                "traceId": "tr-live-1",
                                "spanId": "sp-client",
                                "parentSpanId": "sp-root",
                                "name": "POST ledger-service",
                                "kind": 3,
                                "startTimeUnixNano": "1005000000",
                                "endTimeUnixNano": "1045000000",
                                "status": {"code": 2},
                                "attributes": [{"key": "http.status_code", "value": {"intValue": 503}}],
                            },
                        ]
                    )
                    self._send_json(
                        200,
                        {
                            "batches": [
                                {
                                    "resource": {"attributes": [{"key": "service.name", "value": {"stringValue": "payments-api"}}]},
                                    "scopeSpans": [{"spans": spans}],
                                }
                            ]
                        },
                    )
                    return

                self._send_json(404, {"error": "not found"})

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.base_url = f"http://127.0.0.1:{self._server.server_port}"
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    def __enter__(self) -> "_LiveTelemetryMockServer":
        self._thread.start()
        return self

    def __exit__(self, *_args) -> None:
        self._server.shutdown()
        self._server.server_close()


def test_r9_live_prometheus_counter_series_loki_and_tempo():
    """R9: Live Prometheus get_counter_series() parses range matrices + scrape gaps; Loki & Tempo parse structured spans/logs."""
    with _LiveTelemetryMockServer(exemplar_count=1, split_trace=False) as srv:
        prom = PrometheusMetricsAdapter(base_url=srv.base_url, step_seconds=60)
        loki = LokiLogAdapter(base_url=srv.base_url)
        tempo = TempoTraceAdapter(base_url=srv.base_url)

        assert prom.is_healthy()
        series = prom.get_counter_series("I", start=1000, end=1300, step_seconds=60)
        assert len(series) >= 1
        # Verify scrape gap preservation: [100, 150, None, None, 280, 340]
        vals = series[0].values
        assert vals[0] == 100.0
        assert vals[1] == 150.0
        assert None in vals
        assert vals[-1] == 340.0

        logs = loki.get_logs("I")
        assert len(logs) == 1
        assert logs[0].trace_id == "tr-live-1"
        assert logs[0].response_flags == "UO"
        assert logs[0].upstream_cluster == "outbound|8080||ledger-service"

        spans = tempo.get_traces("I")
        assert len(spans) == 2
        assert {sp.span_kind for sp in spans} == {"SERVER", "CLIENT"}
        assert any(sp.parent_span_id == "sp-root" for sp in spans)


def test_r7_otel_pipeline_config_and_three_fault_detectors():
    """R7: Validates stack/otel-collector.yaml and detects split tail sampler, dropped exemplars, and outage catch-up dedup."""
    root = Path(__file__).resolve().parent.parent
    with _LiveTelemetryMockServer(exemplar_count=0, split_trace=True) as srv:
        prom = PrometheusMetricsAdapter(base_url=srv.base_url)
        loki = LokiLogAdapter(base_url=srv.base_url)
        tempo = TempoTraceAdapter(base_url=srv.base_url)
        inspector = OTelPipelineHealthInspector(
            root_dir=root,
            prometheus=prom,
            loki=loki,
            tempo=tempo,
            collector_metrics_url=f"{srv.base_url}/metrics",
        )

        diag = inspector.full_diagnostics()
        assert diag["collector_config"]["valid"] is True
        assert diag["mode"] == "live_otel_stack"
        assert diag["faults"]["fault_1_split_tail_sampler"]["detected"] is True
        assert diag["faults"]["fault_2_dropped_exemplars"]["fault_detected"] is True

        # Fault 3: Deduplicated catch-up after collector outage
        batch = [
            {"id": "ev-1", "trace_id": "t1", "span_id": "s1"},
            {"id": "ev-2", "trace_id": "t1", "span_id": "s2"},
        ]
        first = inspector.deduplicate_catchup_events(batch)
        replay = inspector.deduplicate_catchup_events(batch)
        assert first["accepted_count"] == 2
        assert replay["accepted_count"] == 0
        assert replay["duplicates_suppressed"] == 2


def test_r11_real_gitops_repo_commit_merge_and_revert_compensation(tmp_path: Path):
    """R11: GitPullRequestRemediationAdapter executes real git branch, YAML patch, commit, merge, and git revert compensation."""
    repo_dir = tmp_path / "gitops-repo"
    adapter = GitPullRequestRemediationAdapter(repo_dir=repo_dir)
    action = RemediationAction(
        id="ACT-GIT-1",
        ladder_level=LadderLevel.ROLL_BACK.value,
        action="open_revert_pr",
        target="DestinationRule/ledger-service",
        field="trafficPolicy.connectionPool.http.http1MaxPendingRequests",
        from_value="10",
        to_value="1024",
        idempotency_class=IdempotencyClass.IDEMPOTENT.value,
        reversibility="reversible",
        blast_radius_scope="edge-wide",
        reversible=True,
        idempotency_key="idem-real-git-1",
        strategy_note="Targeted field-level patch PR preserving EMERGENCY- commits.",
        approved=True,
        approved_by="farhana.sre",
    )

    # 1. Dry-run produces real unified YAML diff without changing git HEAD
    dry = adapter.execute_action("INC-GIT-1", action, {}, dry_run=True)
    assert dry["ok"] is True
    assert "http1MaxPendingRequests: 10" in dry["diff"]
    assert "http1MaxPendingRequests: 1024" in dry["diff"]
    assert "--- a/infra/mesh/destinationrule-ledger-service.yaml" in dry["diff"]

    # 2. Live execution creates real branch, commits, merges, and updates YAML on disk
    res = adapter.execute_action("INC-GIT-1", action, {}, dry_run=False)
    assert res["ok"] is True
    assert res["real_git"] is True
    assert res["commit_sha"]
    assert res["merge_sha"]

    manifest = repo_dir / "infra" / "mesh" / "destinationrule-ledger-service.yaml"
    doc_after = yaml.safe_load(manifest.read_text(encoding="utf-8"))
    assert doc_after["spec"]["trafficPolicy"]["connectionPool"]["http"]["http1MaxPendingRequests"] == 1024

    # 3. Reverse compensation performs real `git revert` and restores 10 on disk
    comp = adapter.compensate_action("INC-GIT-1", action, res)
    assert comp["compensated"] is True
    assert comp["real_git"] is True
    assert comp["compensating_commit_sha"]

    doc_reverted = yaml.safe_load(manifest.read_text(encoding="utf-8"))
    assert doc_reverted["spec"]["trafficPolicy"]["connectionPool"]["http"]["http1MaxPendingRequests"] == 10

    log_rows = adapter.git_log_summary(limit=10)
    assert len(log_rows) >= 3


def test_r7_and_r11_api_endpoints(tmp_path: Path):
    """API exposes /telemetry/pipeline/diagnostics and /gitops/prs cleanly."""
    container = AppContainer(db_path=tmp_path / "test.db")
    container.git_pr_remediation = GitPullRequestRemediationAdapter(repo_dir=tmp_path / "gitops")
    app = create_app(container)
    client = TestClient(app)

    r_diag = client.get("/telemetry/pipeline/diagnostics")
    assert r_diag.status_code == 200
    d = r_diag.json()
    assert d["collector_config"]["valid"] is True
    assert "fault_1_split_tail_sampler" in d["faults"]

    r_prs = client.get("/gitops/prs")
    assert r_prs.status_code == 200
    assert len(r_prs.json()["git_log"]) >= 1


def test_in_memory_sqlite_audit_store_works_reliably():
    """SQLiteEventAuditStore(':memory:') persists schema and projections across calls via shared-cache URI."""
    container = AppContainer(db_path=":memory:", use_fixed_clock=True)
    inc = container.service.run_scenario("A", reading="corrected")
    assert inc.id == "INC-001"
    loaded = container.audit_store.get_incident(inc.id)
    assert loaded is not None and loaded.scenario_id == "A"


def test_scenario_J_and_N_rich_promql_evidence_links():
    """Scenario J (delayed peak binding) and Scenario N (latency gray failure) emit PromQL metric evidence links."""
    container = AppContainer(db_path=":memory:", use_fixed_clock=True)
    inc_j = container.service.run_scenario("J", reading="corrected")
    inc_n = container.service.run_scenario("N", reading="corrected")
    assert inc_j.attribution is not None
    assert len(inc_j.attribution.evidence_links) >= 3
    assert any(ev.query_language == "PromQL" for ev in inc_j.attribution.evidence_links)
    assert inc_n.attribution is not None
    assert len(inc_n.attribution.evidence_links) >= 3
    assert any("duration_milliseconds_bucket" in ev.query for ev in inc_n.attribution.evidence_links)
