# Completion evidence — 5 December 2026

These are local functional measurements of the working tree, not hidden acceptance scores or a production SLA. Cluster effects remain simulated. Collector/backends, isolated Git commits, API/worker processes and the selected local model are real. Earlier [baseline](../2026-12-05/) and [first implementation](../2026-12-05-implementation/README.md) evidence is preserved.

[environment.json](environment.json) records the final source/fixture hashes, base commit, branch and installed versions. Changes remain uncommitted; the base commit alone does not identify the tested tree. The fault artifacts were collected during this implementation pass; the final complete suite and browser run cover the resulting source. [Python](python-dependencies.txt) and [frontend](frontend-dependencies.txt) inventories preserve dependency versions.

| Check | Retained result | Meaning and limit |
| --- | --- | --- |
| [Backend suite](pytest.txt) | **183 passed, 10 skipped** | Skips reflect missing expected attribution in supplied baseline cases. Deprecation warnings remain; no advanced pass is inferred from a skip. |
| [Frontend lint](frontend-lint.txt) / [build](frontend-build.txt) | Both passed; lint clean | Existing warnings removed. Build is Vite production output, not a hosting deployment. |
| [Python lint](python-lint.txt), [ShellCheck](shellcheck.txt), [pip check](pip-check.txt) | Passed | Ruff checks F rules; ShellCheck successful output is empty. This is not a full security audit. |
| [Browser](browser.json) | Passed; zero page errors | Isolated local G Git recovery/closure, historical gap/latency, M persistent symptoms, platform state, readonly stale refresh and successful retry. |
| [Independent discovery](independent-discovery.json) | 20 metric series, 4 logs, 44 spans in 18 queries; **zero fixture trace seeds** | Real PromQL/LogQL/TraceQL/exemplar query paths. No positive exemplar delivery assertion; absent joins remain gaps. |
| [Collector outage](collector-outage.json) | 90.008 seconds down; read-only fallback; live queries recovered | Accepted replay stayed suppressed and four scenario logs remained four. Isolated ledger; no demo reset. |
| [Signal faults](signal-faults.json) | Healthy root dropped at one real sampler; error child retained at the other | Missing parent/orphan CLIENT and malformed traceparent recorded. Expected exemplar was deliberately omitted, not lost in a measured exporter pipeline. |
| [API/worker failure](failover.json) | One API SIGKILL → 20/20 HTTP200; worker effect-before-ack crash → one effect | Real temporary processes/database/nginx. No multi-host or restart-supervisor claim. |
| [Model endpoint failure](model-endpoint-chaos.json) | Failed agent held, separate incident executed once, readiness200 during model wait | SIGKILL of a **synthetic compatible endpoint**, not the installed model process. |
| [Actual local model API](local-model-api.json) | Real review and stored-evidence/schema-validated L1 proposal; **zero effects** | Installed `swift-local:latest`; temporary configured policy. No accuracy/latency benchmark across cases. |
| [Platform signals](platform-live.json) | API/reasoning trace found in Tempo, application metrics in Prometheus, promtool accepted exported rules | Actual application pipeline. Request/self-SLO statistics remain per instance. |
| [Audit logs](audit-log-delivery.json) | Temporary incident → durable notification outbox → worker → SDK/Collector → Loki query | Logical local delivery deduplicated; external log transport remains best effort. |
| [Full runtime](runtime.json) | Dashboard/proxy/ready/APIs/Git config/advanced analysis HTTP200 | Full local profile, two API replicas and worker; ignored local Git target, installed model and telemetry stack. |

Browser captures: [Git recovery](git-recovery-ui.png), [advanced recovery](advanced-recovery-ui.png), [platform health](platform-ui.png). The [architecture diagram](../../architecture/project-architecture.svg) maps current implemented relationships.

## Reproduce

From the repository root:

```bash
OTEL_TRACES_EXPORTER=none .venv/bin/python -m pytest -q -ra
npm --prefix frontend run lint
npm --prefix frontend run build
.venv/bin/python -m pip check
(cd frontend && npx playwright install chromium)
npm --prefix frontend run test:e2e
# Requires the project's local telemetry containers:
.venv/bin/python scripts/verify_local_integrations.py discovery
.venv/bin/python scripts/verify_local_integrations.py failover
.venv/bin/python scripts/verify_local_integrations.py model-failure
.venv/bin/python scripts/verify_local_integrations.py signal-faults
.venv/bin/python scripts/verify_local_integrations.py audit-logs
# Deliberately stops ONLY this project's Collector for 90 seconds:
.venv/bin/python scripts/verify_local_integrations.py collector-outage
# Uses an already installed model; replace the name for another machine:
OTEL_TRACES_EXPORTER=none .venv/bin/python scripts/verify_model_api.py --model swift-local:latest
```

Browser/failure/model checks use disposable application databases and targets. `signal-faults` starts/stops the optional second Collector. The unrelated supplied reference stack and `problem/` are unchanged. No real remote GitHub PR, merge, Argo CD write or cluster mutation was performed. Local CI/controller checks are simulated. Production change-feed producers, organiser-truth calibration, positive exemplar-delivery fault matrix and sustained load/SLA testing remain outside this measurement. Supplied J/K cannot prove their prose's complete causal claim; N includes one histogram route.

`test_event_rebuild.py` checks projection/trajectory/outbox/effect/notification reconstruction and aborted-mutation exclusion. `test_agent_loop.py` checks background progression, exact approval, one effect, reflection, kill and human closure. `test_git_saga.py` covers field preservation, concurrency, compensation, independent verification and lost-ack reconciliation. `test_completion_workflows.py` checks advanced M/Q, stored-reference rejection, correlation faults, bulkhead/circuit isolation and consecutive recovery holds. `test_platform_status.py` includes an isolated HTTP receiver proving startup and protobuf audit-log delivery with the pinned SDK.
