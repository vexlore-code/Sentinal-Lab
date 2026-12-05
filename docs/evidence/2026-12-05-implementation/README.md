# Implementation evidence — 5 December 2026

These are functional measurements of the uncommitted implementation working tree, building on the [historical baseline run](../2026-12-05/). [environment.json](environment.json) identifies the base commit, local timestamp, installed versions and content hashes. A later commit hash must not be mistaken for the exact source tested here. Recovery effects remain simulated; telemetry backends and the local model calls below are real.

| Artifact | Observed result |
| --- | --- |
| [pytest.txt](pytest.txt) | **158 passed, 10 skipped**, 5,351 Python deprecation warnings; 33.03 seconds. Skips are missing baseline acceptance expectations, not advanced passes. |
| [build.txt](build.txt) | Production Vite build succeeds; 49 modules. |
| [lint.txt](lint.txt) | Frontend lint exits successfully with nine existing warnings. |
| [dependencies.txt](dependencies.txt) | `pip check`: no broken requirements. The installed OpenTelemetry instrumentation/exporter packages were aligned. |
| [advanced-summary.json](advanced-summary.json) | All 19 advanced/variant analyses run. Causal abstentions and symptom/hold results are retained; HTTP success is not counted as full acceptance correctness. |
| [live-comparison.json](live-comparison.json) | Scenario I actual backends return 20 metric series, four logs, 44 spans in 15 requests. Recent total 16,357 and failures 1,473 exactly match the fixture evaluator. |
| [collector-outage.json](collector-outage.json) | Collector stopped for at least 90 seconds. Query analysis returns labelled read-only fixture fallback, then returns live after restart. Accepted batches are suppressed and four-log count stays unchanged. |
| [failover.json](failover.json) | Two real API subprocesses and nginx on temporary ports. SIGKILL one API → 20/20 successful health requests. Separate worker exits after effect commit/before acknowledgement; replacement returns `replayed`, one execution record and one mutation per affected field. |
| [local-model-api.json](local-model-api.json) | Real local Ollama-compatible server generates a successful API review and schema/evidence-validated L1 proposal. No simulator effects are authorized. Temporary configuration names the already installed model; defaults are unchanged. |
| [platform-live.json](platform-live.json) | Actual HTTP/reasoning spans retrieved from Tempo using the incoming trace ID; application metric series present in Prometheus; exported occurrence rules pass Prometheus 3.2.1 promtool. |
| [browser.json](browser.json) | Playwright/Chromium opens Advanced I/M/Q and Agent activity with no page errors. Checks confirm M's held step and Q's injection findings. |
| [advanced-ui.png](advanced-ui.png), [agent-ui.png](agent-ui.png) | Browser captures of the two implemented views. Screenshots establish rendering only. |

## Commands and measurement conditions

From the repository root:

```bash
OTEL_TRACES_EXPORTER=none .venv/bin/python -m pytest -q -ra
npm --prefix frontend run lint
npm --prefix frontend run build
.venv/bin/python -m pip check
bash -n run.sh
```

Ruff F checks on changed/new Python files, ShellCheck on `run.sh`, and `git diff --check` also succeeded. New focused tests are `test_advanced`, `test_live_telemetry`, `test_agent_worker`, `test_git_saga`, `test_reasoning`, `test_learning` and `test_platform_status` under `tests/`.

The local telemetry measurement uses `docker compose -f ops/telemetry/compose.yaml`, project `sentinal-observability`, with Collector 0.123.0, Prometheus 3.2.1, Loki 3.4.2 and Tempo 2.7.1. It replays the supplied historical scenario I through OTLP HTTP and queries actual backends. The outage harness stops/restarts only this project's Collector. It uses a persistent temporary replay ledger, not a reset of the user's demo. Trace retrieval is seeded with fixture-known IDs; change events remain fixture-backed.

Failover uses temporary ports 19000/19001/19002, a temporary shared SQLite database, and child processes owned by the harness. The worker crash is deliberately after the persisted simulated effect and before job acknowledgement. These processes and their temporary database are cleaned up; unrelated development servers and the reference Docker stack are not touched.

The model measurement uses the already running local model `swift-local:latest`, with a temporary policy (45-second adapter timeout, 600 output tokens and a 120-second agent wall budget). It does not install a model or export a credential. A first unconstrained JSON proposal was refused by the output guard; constrained schema generation was then implemented and the retained final run succeeds. Safety is still enforced after generation. This is one functional integration example, not a causal-accuracy or performance benchmark.

Browser checks run against Vite on 5173 and the API on 8000. They use read-only navigation; no reset, approval, global kill or model-triggered cluster write is performed on the user's demo database. Human approval/edit/kill behavior is exercised with disposable databases in automated tests.

## Limits of these measurements

- No real mesh remediation, GitHub PR/merge or Argo CD sync/recovery was executed. Git Saga local Git operations are real; its CI/sync stand-ins are simulated.
- No sustained load, p95/p99 latency, availability SLA, split-sampler chaos matrix or organiser-ground-truth calibration is measured.
- The replay ledger proves accepted-payload suppression for a known endpoint/ledger. It does not prove exactly-once delivery after arbitrary ambiguous transport failures or ledger loss.
- J lacks observed overflow evidence, K lacks a discriminating causal field, and N supplies one histogram route. Those gaps remain explicit in [scope](../../scope.md).
- Full unattended agent operation, complete event-stream rebuild and independent TraceQL/exemplar discovery remain outside the measured implementation.
