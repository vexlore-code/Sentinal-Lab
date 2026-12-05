"""Explicit local integration checks; all application databases/processes are disposable.

Run from the repo root: PYTHONPATH=. .venv/bin/python scripts/verify_local_integrations.py failover
Collector outage deliberately stops ONLY sentinal-observability's Collector.
"""

from pathlib import Path
import argparse
import os
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def failover(output):
    import json, os, socket, sqlite3, subprocess, tempfile, time
    from pathlib import Path
    import httpx

    root = Path.cwd()
    python = str(root / ".venv/bin/python")
    out = output / "failover.json"
    result = {
        "test": "real two-process nginx failover and separate-worker crash/restart"
    }
    children = []
    with tempfile.TemporaryDirectory(prefix="sentinal-ha-") as tmp:
        base = Path(tmp)
        db = base / "demo.db"
        env = {**os.environ, "OTEL_TRACES_EXPORTER": "none"}

        def start(args, name):
            handle = (base / name).open("w")
            process = subprocess.Popen(
                args, cwd=root, env=env, stdout=handle, stderr=subprocess.STDOUT
            )
            children.append((process, handle))
            return process

        def wait(url, status=200):
            for _ in range(100):
                try:
                    response = httpx.get(url, timeout=1)
                    if response.status_code == status:
                        return response
                except httpx.HTTPError:
                    pass
                time.sleep(0.1)
            raise AssertionError("startup failed: " + url)

        try:
            for port in [19000, 19001, 19002]:
                with socket.socket() as sock:
                    sock.bind(("127.0.0.1", port))

            def api(port):
                return start(
                    [
                        python,
                        "-c",
                        f"import uvicorn; from backend.api.main import create_app; uvicorn.run(create_app(database_path={str(db)!r}), host='127.0.0.1', port={port})",
                    ],
                    f"api{port}.log",
                )

            a, b = api(19001), api(19002)
            wait("http://127.0.0.1:19001/health")
            wait("http://127.0.0.1:19002/health")
            conf = (
                (root / "nginx/nginx.conf")
                .read_text()
                .replace(":8001", ":19001")
                .replace(":8002", ":19002")
                .replace("listen 8000", "listen 19000")
            )
            (base / "nginx.conf").write_text(conf)
            start(
                [
                    "nginx",
                    "-p",
                    str(base) + "/",
                    "-c",
                    str(base / "nginx.conf"),
                    "-g",
                    "daemon off;",
                ],
                "nginx.log",
            )
            wait("http://127.0.0.1:19000/health")
            http = httpx.Client(base_url="http://127.0.0.1:19000", timeout=10)
            for _ in range(6):
                assert http.get("/health").status_code == 200
            result["both_api_pids"] = [a.pid, b.pid]
            incident = http.get("/scenarios/A/incident").json()
            iid = incident["incident_id"]
            prefix = "/incidents/" + iid
            action = next(
                v
                for v in incident["plan"]["actions"]
                if v["ladder_level"] == "roll_back"
            )
            path = prefix + "/actions/" + action["action_id"]
            assert (
                http.post(
                    path + "/approve",
                    json={
                        "actor": "ha-check",
                        "role": "operator",
                        "note": "Explicit local simulator fault-injection test",
                    },
                ).status_code
                == 200
            )
            queued = http.post(
                path + "/enqueue", json={"idempotency_key": "ha-crash-key"}
            ).json()
            crash_code = f"from backend.api.main import create_app; from backend.worker import Worker; import os; app=create_app(database_path={str(db)!r}); w=Worker(app.state.incidents,'crashing-worker',0); j=w.claim(); assert j; r=app.state.incidents.execute(j['incident_id'],j['action_id'],j['key']); assert r['result']=='applied'; os._exit(99)"
            crash = start([python, "-c", crash_code], "crashed-worker.log")
            assert crash.wait(15) == 99
            a.kill()
            a.wait(10)
            statuses = [http.get("/health").status_code for _ in range(20)]
            assert statuses == [200] * 20, statuses
            result["after_api_sigkill"] = {
                "killed_pid": a.pid,
                "surviving_pid": b.pid,
                "health_statuses": statuses,
            }
            start(
                [python, "-m", "backend.worker", "--database-path", str(db)],
                "worker.log",
            )
            for _ in range(100):
                job = http.get("/jobs/" + queued["job_id"]).json()
                if job["state"] == "DONE":
                    break
                time.sleep(0.1)
            assert job["state"] == "DONE" and job["result"]["result"] == "replayed", job
            assert http.get("/ready").status_code == 200
            replay = http.post(
                path + "/execute", json={"idempotency_key": "ha-crash-key"}
            )
            assert (
                replay.status_code == 200 and replay.json()["result"] == "replayed"
            ), replay.text
            with sqlite3.connect(db) as conn:
                executions = conn.execute("select count(*) from executions").fetchone()[
                    0
                ]
                mutations = [
                    row[0]
                    for row in conn.execute("select mutations from simulated_cluster")
                ]
            assert executions == 1 and all(value == 1 for value in mutations)
            result.update(
                job=job,
                executions=executions,
                mutations=mutations,
                readiness=200,
                passed=True,
            )
            out.write_text(json.dumps(result, indent=2))
            print(
                "PASS: killed API, 20/20 HTTP200; crashed worker replay; one committed effect"
            )
        finally:
            for process, handle in reversed(children):
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(10)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
                handle.close()


def discovery(output):
    from copy import deepcopy
    import hashlib, json, tempfile, time, uuid
    from backend.adapters.advanced_analysis import AdvancedAnalysis
    from backend.adapters.advanced_fixtures import normalize_otlp
    from backend.adapters.live_telemetry import LiveTelemetry, load_live
    from backend.adapters.otlp_replay import CollectorReplay
    from backend.adapters.sqlite_store import SQLiteStore
    from backend.core.advanced_analysis import correlate
    from backend.core.counters import advanced_slo

    engine = AdvancedAnalysis(Path.cwd())
    policy, service = engine.policies()
    data = deepcopy(engine.repository.load("I"))
    salt = uuid.uuid4().hex
    data["scenario"] = "discovery-" + salt[:12]

    def renamed(value):
        if isinstance(value, dict):
            return {
                key: (
                    hashlib.sha256((salt + item).encode()).hexdigest()[
                        : 32 if key == "traceId" else 16
                    ]
                    if key in ("traceId", "spanId", "parentSpanId")
                    and isinstance(item, str)
                    and item
                    else renamed(item)
                )
                for key, item in value.items()
            }
        if isinstance(value, list):
            return [renamed(item) for item in value]
        return value

    data["otlp"] = renamed(data["otlp"])
    data["spans"], data["logs"] = normalize_otlp(data["otlp"])
    with tempfile.TemporaryDirectory(prefix="sentinal-discovery-") as temp:
        delivery = CollectorReplay(
            SQLiteStore(Path(temp) / "delivery.db"), policy["live"]
        ).replay(data)
        assert not delivery["degraded"], delivery
        # Delete every fixture trace ID before retrieval. Only backend query results seed reads.
        data["spans"] = []
        found = []
        for _ in range(40):
            found = LiveTelemetry(data, policy).search_traces()
            if found:
                break
            time.sleep(1)
        assert found, "No independent TraceQL discovery result"
        for _ in range(30):
            live, status = load_live(data, policy)
            if not status["degraded"] and live["spans"] and live["logs"]:
                break
            time.sleep(1)
        assert not status["degraded"], status
        assert live["spans"] and live["logs"], status
        original = advanced_slo(data, service, policy)["availability"]["recent"]
        actual = advanced_slo(live, service, policy)["availability"]["recent"]
        assert original == actual, (original, actual)
        joins = correlate(live)
        assert joins["links"]
        record = {
            "passed": True,
            "scenario": data["scenario"],
            "fixture_trace_seeds": 0,
            "traceql_discovered_ids": found,
            **status,
            "metric_series": len(live["counters"]),
            "logs": len(live["logs"]),
            "spans": len(live["spans"]),
            "availability_recent": actual,
            "correlation": joins,
            "delivery": delivery,
        }
        (output / "independent-discovery.json").write_text(json.dumps(record, indent=2))
        print(
            "PASS: real TraceQL discovery with ZERO fixture trace seeds; logs and counters queried",
            flush=True,
        )


def collector_outage(output):
    import json, subprocess, time, tempfile
    from backend.adapters.advanced_analysis import AdvancedAnalysis
    from backend.adapters.live_telemetry import load_live
    from backend.adapters.otlp_replay import CollectorReplay
    from backend.adapters.sqlite_store import SQLiteStore

    engine = AdvancedAnalysis(Path.cwd())
    policy, _ = engine.policies()
    data = engine.repository.load("I")
    command = ["docker", "compose", "-f", "ops/telemetry/compose.yaml"]
    before, status = load_live(data, policy)
    assert not status["degraded"], status
    with tempfile.TemporaryDirectory(prefix="sentinal-outage-") as temp:
        # This test does not submit old fixture logs again. Seed the ledger with
        # an empty signal payload to measure acceptance suppression independently.
        replay_data = {
            **data,
            "scenario": "outage-ledger",
            "counters": [],
            "otlp": {"traces": {"resourceSpans": []}, "logs": {"resourceLogs": []}},
        }
        store = SQLiteStore(Path(temp) / "ledger.db")
        accepted = CollectorReplay(store, policy["live"]).replay(replay_data)
        assert not accepted["degraded"]
        try:
            subprocess.run(command + ["stop", "collector"], check=True)
            started = time.monotonic()
            _, during = load_live(data, policy)
            assert during["degraded"] and during["read_only"]
            print(
                "Collector stopped: labelled read-only fallback confirmed; waiting 90 seconds",
                flush=True,
            )
            for _ in range(90):
                time.sleep(1)
            seconds = time.monotonic() - started
        finally:
            subprocess.run(command + ["start", "collector"], check=True)
        for _ in range(30):
            after, recovered = load_live(data, policy)
            if not recovered["degraded"]:
                break
            time.sleep(1)
        assert not recovered["degraded"], recovered
        suppressed = CollectorReplay(store, policy["live"]).replay(replay_data)
        assert all(batch["replayed"] for batch in suppressed["batches"])
        assert len(after["logs"]) == len(before["logs"])
        (output / "collector-outage.json").write_text(
            json.dumps(
                {
                    "passed": True,
                    "seconds": seconds,
                    "during": during,
                    "recovered": recovered,
                    "logs_before": len(before["logs"]),
                    "logs_after": len(after["logs"]),
                    "ledger_replay": suppressed,
                },
                indent=2,
            )
        )
        print(
            "PASS: 90-second Collector outage and recovery; no replayed log effect",
            flush=True,
        )


def model_failure(output):
    import json, subprocess, tempfile, time
    import yaml
    from fastapi.testclient import TestClient
    from backend.api.main import create_app
    from backend.core.agent_loop import BoundedAgentLoop
    from backend.worker import Worker

    root = Path.cwd()
    with tempfile.TemporaryDirectory(prefix="sentinal-model-chaos-") as temp:
        base = Path(temp)
        code = """import http.server,time
from pathlib import Path
base=Path(__import__('sys').argv[1])
class Handler(http.server.BaseHTTPRequestHandler):
 def do_POST(self):
  self.rfile.read(int(self.headers['Content-Length']))
  (base/'requested').write_text('request received')
  time.sleep(60)
 def log_message(self,*args): pass
server=http.server.HTTPServer(('127.0.0.1',0),Handler)
(base/'port').write_text(str(server.server_address[1]))
server.serve_forever()
"""
        endpoint = subprocess.Popen(
            [str(root / ".venv/bin/python"), "-c", code, str(base)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        worker = None
        try:
            for _ in range(100):
                if (base / "port").exists():
                    break
                time.sleep(0.02)
            policy = yaml.safe_load((root / "config/agent.yaml").read_text())
            policy["reasoning"].update(
                adapter="ollama",
                ollama_url="http://127.0.0.1:" + (base / "port").read_text(),
                timeout_seconds=10,
            )
            policy["agent"]["preferred_ladder"] = ["refresh"]
            cfg = base / "agent.yaml"
            cfg.write_text(yaml.safe_dump(policy))
            app = create_app(database_path=base / "chaos.db", recovery_path=cfg)
            client = TestClient(app)
            first = client.get("/scenarios/A/incident").json()
            prefix = "/incidents/" + first["incident_id"]
            identity = {
                "actor": "chaos-operator",
                "role": "operator",
                "note": "Controlled local LLM endpoint failure",
            }
            client.post(prefix + "/agent/control", json={**identity, "autonomy": "L3"})
            client.post(prefix + "/agent/run", json=identity)
            worker = Worker(
                app.state.incidents,
                "chaos-worker",
                1,
                BoundedAgentLoop(app.state.agent),
                background=True,
            )
            for _ in range(150):
                worker.once()
                if (base / "requested").exists():
                    break
                time.sleep(0.02)
            assert (base / "requested").exists(), "Model request was not started"
            second = client.get("/scenarios/B/incident").json()
            refresh = next(
                action
                for action in second["plan"]["actions"]
                if action["ladder_level"] == "refresh"
            )
            queued = client.post(
                "/incidents/"
                + second["incident_id"]
                + "/actions/"
                + refresh["action_id"]
                + "/enqueue",
                json={"idempotency_key": "independent-during-model-outage"},
            ).json()
            assert worker.once() == "DONE"
            assert client.get("/ready").status_code == 200
            endpoint.kill()
            endpoint.wait(5)
            for _ in range(100):
                if worker.future.done():
                    break
                time.sleep(0.02)
            worker.future.result(timeout=5)
            state = client.get(prefix + "/agent").json()
            assert state["status"] == "NEEDS_REVIEW", state
            assert any(
                event.get("guardrail", {}).get("layer") == "reasoning"
                for event in state["trajectory"]
                if isinstance(event.get("guardrail"), dict)
            )
            with app.state.incidents.store.transaction() as tx:
                first_effects = tx.connection.execute(
                    "SELECT count(*) FROM executions WHERE incident_id=?",
                    (first["incident_id"],),
                ).fetchone()[0]
                second_effects = tx.connection.execute(
                    "SELECT count(*) FROM executions WHERE incident_id=?",
                    (second["incident_id"],),
                ).fetchone()[0]
            assert first_effects == 0 and second_effects == 1
            record = {
                "passed": True,
                "fault": "Synthetic local Ollama-compatible HTTP endpoint SIGKILL during real HTTP request; not an actual model process",
                "readiness_while_blocked": 200,
                "stopped_incident_effects": first_effects,
                "independent_incident_effects": second_effects,
                "independent_job": client.get("/jobs/" + queued["job_id"]).json(),
                "agent": state,
            }
            (output / "model-endpoint-chaos.json").write_text(
                json.dumps(record, indent=2)
            )
            print(
                "PASS: killed model endpoint; agent held; independent action and heartbeat remain available",
                flush=True,
            )
        finally:
            if endpoint.poll() is None:
                endpoint.kill()
                endpoint.wait()
            if worker and worker.executor:
                worker.executor.shutdown(wait=True, cancel_futures=True)


def signal_faults(output):
    import json, subprocess, time, uuid
    import httpx
    from backend.adapters.advanced_analysis import AdvancedAnalysis
    from backend.adapters.live_telemetry import LiveTelemetry
    from backend.core.advanced_analysis import correlate
    from datetime import datetime, timezone, timedelta

    compose = [
        "docker",
        "compose",
        "-f",
        "ops/telemetry/compose.yaml",
        "-f",
        "ops/telemetry/chaos.compose.yaml",
    ]
    subprocess.run(compose + ["up", "-d", "--no-deps", "collector-split"], check=True)
    try:
        for _ in range(50):
            try:
                if (
                    httpx.post(
                        "http://127.0.0.1:14319/v1/traces", json={"resourceSpans": []}
                    ).status_code
                    == 200
                ):
                    break
            except httpx.HTTPError:
                pass
            time.sleep(0.1)
        trace_id = uuid.uuid4().hex
        root_id = uuid.uuid4().hex[:16]
        child_id = uuid.uuid4().hex[:16]
        name = "sampler-chaos-" + uuid.uuid4().hex[:12]
        now = datetime.now(timezone.utc)
        ns = int(now.timestamp() * 1e9)

        def payload(service, span):
            return {
                "resourceSpans": [
                    {
                        "resource": {
                            "attributes": [
                                {
                                    "key": "service.name",
                                    "value": {"stringValue": service},
                                },
                                {"key": "scenario.id", "value": {"stringValue": name}},
                            ]
                        },
                        "scopeSpans": [
                            {"scope": {"name": "sampler-chaos"}, "spans": [span]}
                        ],
                    }
                ]
            }

        root = {
            "traceId": trace_id,
            "spanId": root_id,
            "name": "root intentionally routed to separate zero-rate sampler",
            "kind": 2,
            "startTimeUnixNano": str(ns),
            "endTimeUnixNano": str(ns + 2000000),
            "status": {"code": 1},
        }
        child = {
            "traceId": trace_id,
            "spanId": child_id,
            "parentSpanId": root_id,
            "name": "failing client retained by error policy",
            "kind": 3,
            "startTimeUnixNano": str(ns + 1000),
            "endTimeUnixNano": str(ns + 1000000),
            "status": {"code": 2},
            "attributes": [
                {
                    "key": "traceparent",
                    "value": {"stringValue": "injected-broken-header"},
                },
                {"key": "server.address", "value": {"stringValue": "dependency"}},
            ],
        }
        assert (
            httpx.post(
                "http://127.0.0.1:14319/v1/traces", json=payload("split-root", root)
            ).status_code
            == 200
        )
        assert (
            httpx.post(
                "http://127.0.0.1:14318/v1/traces", json=payload("split-client", child)
            ).status_code
            == 200
        )
        policy, _ = AdvancedAnalysis(Path.cwd()).policies()
        data = {
            "scenario": name,
            "window": {
                "start": (now - timedelta(seconds=10)).isoformat(),
                "end": (now + timedelta(seconds=10)).isoformat(),
                "points": 20,
                "step_seconds": 1,
            },
            "counters": [],
        }
        provider = LiveTelemetry(data, policy)
        spans = []
        for _ in range(40):
            spans = LiveTelemetry(data, policy).get_trace(trace_id)
            if spans:
                break
            time.sleep(0.2)
        assert len(spans) == 1 and spans[0]["id"] == child_id
        exemplars = provider.query_exemplars()
        assert not exemplars
        result = correlate(
            {
                "spans": spans,
                "logs": [],
                "exemplars": exemplars,
                "query_gaps": [
                    {
                        "kind": "exemplars_unavailable",
                        "reason": "The fault input omits expected exemplars; the backend returned none",
                    }
                ],
            }
        )
        kinds = {gap["kind"] for gap in result["gaps"]}
        assert {
            "split_trace_or_sampling_gap",
            "broken_traceparent",
            "exemplars_unavailable",
        } <= kinds
        assert result["orphan_clients"]
        (output / "signal-faults.json").write_text(
            json.dumps(
                {
                    "passed": True,
                    "trace_id": trace_id,
                    "faults": {
                        "split_tail_sampler": "Root and child sent to two real tail samplers; healthy root dropped at zero sampling, error child retained",
                        "traceparent": "Malformed header injected as span evidence",
                        "exemplars": "Expected exemplar omitted in fault input; no positive exemplar-delivery assertion",
                    },
                    "spans": spans,
                    "correlation": result,
                },
                indent=2,
            )
        )
        print(
            "PASS: two real tail samplers, broken propagation evidence and unavailable exemplars reported as gaps",
            flush=True,
        )
    finally:
        subprocess.run(compose + ["stop", "collector-split"], check=True)


def audit_logs(output):
    import json
    import subprocess
    import tempfile
    import time
    import httpx

    with tempfile.TemporaryDirectory(prefix="sentinal-audit-log-") as temp:
        database = str(Path(temp) / "audit.db")
        code = f"""from backend.api.main import create_app
from fastapi.testclient import TestClient
from backend.worker import Worker
app = create_app(database_path={database!r})
incident = TestClient(app).get('/scenarios/A/incident').json()
Worker(app.state.incidents, 'audit-export-proof', 1).once()
print(incident['incident_id'])
"""
        run = subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True,
            text=True,
            timeout=25,
            env={**os.environ, "OTEL_EXPORTER_OTLP_ENDPOINT": "http://127.0.0.1:14318"},
        )
        assert run.returncode == 0, run.stderr
        incident_id = run.stdout.strip().splitlines()[-1]
        query = '{service_name="cha-bagan-ops-ai"} |= "' + incident_id + '"'
        streams = []
        for _ in range(40):
            response = httpx.get(
                "http://127.0.0.1:13100/loki/api/v1/query_range",
                params={
                    "query": query,
                    "start": str(time.time_ns() - 180_000_000_000),
                    "end": str(time.time_ns()),
                    "limit": 100,
                },
                timeout=5,
            )
            response.raise_for_status()
            streams = response.json()["data"]["result"]
            if streams:
                break
            time.sleep(0.3)
        assert streams, "Worker audit logs did not reach Loki"
        (output / "audit-log-delivery.json").write_text(
            json.dumps(
                {
                    "passed": True,
                    "source": "Temporary SQLite incident → notification outbox → separate worker → SDK OTLP logs → Collector → Loki",
                    "incident_id": incident_id,
                    "query": query,
                    "streams": streams,
                },
                indent=2,
            )
        )
        print(
            "PASS: durable worker audit notifications exported through Collector and queried from Loki",
            flush=True,
        )


def main():
    os.chdir(Path(__file__).resolve().parents[1])
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "check",
        choices=[
            "failover",
            "discovery",
            "collector-outage",
            "model-failure",
            "signal-faults",
            "audit-logs",
            "all",
        ],
    )
    parser.add_argument(
        "--output", type=Path, default=Path("docs/evidence/2026-12-05-completion")
    )
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    checks = {
        "failover": failover,
        "discovery": discovery,
        "collector-outage": collector_outage,
        "model-failure": model_failure,
        "signal-faults": signal_faults,
        "audit-logs": audit_logs,
    }
    for name, check in checks.items():
        if args.check in (name, "all"):
            check(args.output)


if __name__ == "__main__":
    main()
