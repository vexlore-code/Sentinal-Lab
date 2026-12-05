from fastapi.testclient import TestClient
from backend.api.main import create_app
from backend.worker import Worker


def test_metrics_refresh_without_status_and_count_real_executed_actions(tmp_path):
    app = create_app(database_path=tmp_path / "metrics.db")
    client = TestClient(app)
    incident = client.get("/scenarios/A/incident").json()
    action = next(
        a for a in incident["plan"]["actions"] if a["ladder_level"] == "roll_back"
    )
    root = f"/incidents/{incident['incident_id']}"
    path = root + f"/actions/{action['action_id']}"
    client.post(
        path + "/approve",
        json={"actor": "human", "role": "operator", "note": "Reviewed"},
    )
    client.post(path + "/execute", json={"idempotency_key": "metric-key"})
    output = client.get("/metrics").text
    assert 'cha_bagan_actions_current{outcome="succeeded"} 1.0' in output
    assert 'cha_bagan_slo_burn_rate{scenario="A"}' in output
    status = client.get("/platform/status").json()
    assert status["actions"]["succeeded"] == 1
    client.post(root + "/verify")
    client.post(
        root + "/close", json={"actor": "human", "role": "operator", "note": "Verified"}
    )
    assert client.get("/platform/status").json()["incidents"]["closed"] == 1


def test_self_alerts_fire_clear_and_detect_worker_heartbeat(tmp_path):
    app = create_app(database_path=tmp_path / "alerts.db")
    monitor = app.state.platform
    monitor.record(500, 0.1, now=0)
    fired = monitor.snapshot(now=1)
    assert all(a["active"] for a in fired["alert_definitions"])
    Worker(app.state.incidents, "test-worker", 1).once()
    monitor.record(200, 0.1, now=400)
    cleared = monitor.snapshot(now=401)
    assert not any(a["active"] for a in cleared["alert_definitions"])


def test_otlp_enabled_startup_exports_audit_log_with_installed_sdk():
    import os
    import subprocess
    import sys
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from opentelemetry.proto.collector.logs.v1.logs_service_pb2 import (
        ExportLogsServiceRequest,
    )

    delivered = []

    class Receiver(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            if self.path == "/v1/logs":
                delivered.append(ExportLogsServiceRequest.FromString(body))
            self.send_response(200)
            self.end_headers()

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Receiver)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                "from backend.adapters import telemetry; "
                "from backend.adapters.notifications import StructuredLogNotification; "
                "StructuredLogNotification().notify({'event_id': 'export-proof'})",
            ],
            env={
                **os.environ,
                "OTEL_EXPORTER_OTLP_ENDPOINT": f"http://127.0.0.1:{server.server_port}",
            },
            capture_output=True,
            text=True,
            timeout=20,
        )
        assert result.returncode == 0, result.stderr
        assert delivered, "Process exited without exporting the queued audit record"
        records = [
            record
            for payload in delivered
            for resource in payload.resource_logs
            for scope in resource.scope_logs
            for record in scope.log_records
        ]
        assert len(records) == 1 and "export-proof" in records[0].body.string_value
        assert records[0].time_unix_nano > 0
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
