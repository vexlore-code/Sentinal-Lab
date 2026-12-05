# Implementation and operations

This guide describes the current working tree. [Scope](scope.md) distinguishes implementation, measurement, simulation and deployment boundaries; [architecture](architecture.md) maps the current runtime and source files.

## Runtime

```bash
bash run.sh --single
# Full profile requires Docker, nginx and an already installed model:
bash run.sh --full --model swift-local:latest
```

The launcher installs pinned direct Python requirements, starts Vite on 5173 and a separate worker, and uses nginx on 8000 with APIs on 8001/8002 when available. `--single` uses one API on 8000. `--full` also starts this project's telemetry stack, enables application OTLP export and creates/reuses an ignored isolated local Git desired-state demo. `--demo-gitops` and `--model NAME` can be used separately. The installed-model profile uses `reasoning.local_profile` timeout/output bounds (45 seconds / 600 output tokens in the verified configuration). No model download or remote Git push occurs during setup. Existing desired-state repositories are never reset. Ports must be free; cleanup stops only launcher children. There is no automatic restart supervisor.

The UI is `http://localhost:5173`; API docs are `http://localhost:8000/docs`. `/health` is liveness; `/ready` checks SQLite, fixtures and worker heartbeat. Vite proxies `/api` to port 8000, overridable with `SENTINAL_API_URL`. The API root is not the dashboard. `SENTINAL_RECOVERY_CONFIG` and `SENTINAL_ADVANCED_CONFIG` select alternate policy files. YAML selection and shared SQLite telemetry-source overrides are consistent across API replicas and worker. Demo roles are caller-supplied labels, not production authentication.

## Boundaries

`backend/core` imports no framework, database, HTTP/model/telemetry SDK or Git/process library. The AST test enforces this. Policy is configured in YAML.

| Port / boundary | Adapter |
| --- | --- |
| Reasoning | Rules, Claude, Ollama, raw fault replay; bounded concurrency/circuit wrapper. |
| MetricsQuery / LogQuery / TraceQuery | Fixture snapshots or scoped Prometheus/Loki/Tempo queries. |
| ChangeEvent | Fixture catalogue or four independent bounded local JSONL feeds. |
| AgentReadTools | Scoped baseline evidence or advanced configured telemetry/change sources, bounded records/points. |
| IncidentCommand / Remediation | Instrumented command service and simulated cluster; observation-aware advanced verification. |
| AuditStore / unit of work | SQLite projections, savepoints, row events, evidence, outbox, agent state and Saga reservations. |
| Notification | Durable local audit delivery records plus best-effort structured OTLP log export; no external user message. |
| Git remediation | Isolated local Git or explicitly configured GitHub/Argo CD adapter. |

## Transactional audit and rebuild

Projection INSERT/UPDATE/DELETE triggers append ordered committed row events in the same transaction/savepoint. An existing database receives a one-time snapshot migration. Rollbacks leave no stream event. This is a committed row-event log, not semantic event replay against external systems. Incident evidence records retain metric labels and bounded recent values plus logs/spans/change records. Model references must exist in this store, not merely appear in a summary.

```bash
.venv/bin/python -m backend.audit \
  --database-path backend/data/demo.db \
  --output /tmp/sentinal-rebuilt.db
```

The output must be a **new** file; source or existing destination cannot be overwritten. `--through SEQUENCE` reconstructs a historical prefix. The reducer recreates incident/evidence/action/history/execution/cluster/agent/trajectory/settings/correction/delivery/Saga/outbox/notification projections without executing commands or resending notifications. Worker heartbeats are ephemeral. Do not run the rebuilt copy alongside the original as an active dispatcher: external effect reconciliation remains an operational responsibility.

History writes enqueue stable-ID notifications atomically. The worker records local notification delivery and acknowledgement together. OTLP export is best effort and is not an exactly-once remote transport.

## Worker and bounded agent

Enqueue evaluates safety/state/idempotency and writes a durable job/history atomically. Dry-run uses the same guards without creating the job. Worker claims use leases; dispatch retries are bounded. Effects, execution key and history share a transaction/savepoint in the simulator. A crash after commit replays the execution record with one mutation. Arbitrary remote effects do not inherit SQLite's guarantee.

**Run bounded loop** persists observation → model planning → human approval → outbox dispatch → verification/reflection. Each tick performs one scoped operation. A single bounded background model thread leaves dispatcher/heartbeat processing available. RUNNING lease recovery increments control version so a late model response cannot overwrite a newer state. Read-tool fallback/gaps pause for review. Trajectory replay is read-only.

L0 reads; L1 proposes; L2 requires named exact-action approval; L3 still obeys reversible/idempotent action limits and policy approvals. Editing invalidates approval. Kill/takeover versions and budgets are rechecked before an effect and verification. Expiry never auto-approves; releasing kill does not auto-resume. Human confirmation is required for uncertain attribution, and only a human can close a verified incident. Defaults are 12 steps, 30 calls, 32,000 tokens, 600 seconds, 30-second step lease and 300-second approval expiry. These are policy, not performance claims.

## Advanced observation and verification

Reset-aware increments treat first/missing samples and gap-crossing intervals as unknown. Aggregate counters exclude route/pod subsets. Availability caller projection is labelled. Occurrences and timeslices have distinct denominators; low traffic/no data blocks paging. Histogram buckets must be consistent. Objective breach is distinct from AND-window burn paging. Historical sample-count views clip onset calculations so future caller failures do not leak into an earlier window. In the queueing fixture, sustained latency leads the first caller failure by ten minutes.

Reporter × flag/locus classifications retain active errors. Attribution uses distinguishing metrics, field direction and source evidence; restoring changes do not become worsening causes. JSONL feeds are configured under `changes.files`; each source independently reports missing/malformed/over-budget data. Operator corrections only reorder evidenced matching candidates. J/K lack sufficient supplied evidence; N supplies only one latency route.

Advanced incidents share baseline recovery commands. M imports recorded restore/sync without another execution, then independently sees persistent symptoms. Route-scoped shedding is an explicit held action. Recovery requires both cause removal and consecutive complete healthy intervals with traffic and latency objectives satisfied. A successful simulated action cannot replace the configured observation provider's burning counters.

Occurrence Prometheus exports are validated by promtool, but Prometheus extrapolation and evaluator gap handling differ. They are not full OpenSLO/timeslice/gap-equivalent exports.

## Real telemetry

```bash
docker compose -f ops/telemetry/compose.yaml up -d
.venv/bin/python -m backend.telemetry_replay I
```

Own stack: OTLP14318, Collector health11333, Prometheus19090, Loki13100, Tempo13200. The supplied reference stack is separate. Loki indexes `scenario.id` to prevent cross-scenario same-timestamp log suppression and queries late historical ingester data. Tempo supports the supplied historical replay window. Error spans are retained; ordinary traces are sampled at 100% for repeatable joins. Storage is container-local, not durable production storage; old fixture timestamps eventually expire.

Live analysis independently queries metrics/logs/exemplars and TraceQL; it does not seed trace IDs from fixture spans. Trace discovery queries recent ingesters and bounded historical data, then filters actual span timestamps. A 20-query budget and result limits report truncation. IDs, status attributes and OTLP representations are normalized. Trace/log/request/exemplar joins retain missing parent, orphan CLIENT, malformed traceparent and absent-signal gaps.

Collector/backend errors produce explicit degraded read-only fixture fallback; writes recheck observation readiness. Delivery ledgers suppress already accepted batches across restarts for the same ledger/endpoint. Uncertain log acknowledgements require investigation. Acceptance is not exporter delivery; backend reads establish delivery. `--retry-metrics` only resends accepted timestamp-identical metrics, never accepted logs/traces.

Application OTLP export is automatic in `--full`, or set `OTEL_EXPORTER_OTLP_ENDPOINT=http://127.0.0.1:14318` before API/worker startup. HTTP/stage/worker/tool/model/Git spans and structured audit logs leave the core. Durable outcome gauges refresh on scrape. Request rate/p95/self-SLO are per instance, not a load benchmark; shared outcome gauges must not be summed across replicas.

## Git-native recovery

Git defaults to disabled. Local setup clones a separate desired-state repository into an ignored workspace; exact before-values/path/kind/name allowlists protect sibling fields. The source checkout stays unchanged. Workflow: prepare diff → human approval → CI → confirmed controller sync → independent recovery verification → human closure. Local CI/sync and cluster effects are explicitly simulated; the Git commit is real. Sync uses a stable Saga key and does not imply symptom recovery. Deny sync windows hold dispatch.

Compensation only restores matching current simulated fields once, preserving newer changes. GitHub creates a draft PR from the current remote base and checks configured owner/repository. Merged compensation creates a separate inverse draft PR for review/CI/sync rather than silently undoing a merged change. GitHub/Argo CD were not run against a real external target.

Each phase reserves a unique operation and compare-on-save prevents stale acknowledgements. Failed/uncertain acknowledged phases can be explicitly reconciled: inspect an existing prepared commit/PR, recheck CI/sync, or reuse persisted verification. Reconciliation does not create a second prepare action. An actively unacknowledged phase stays held. The UI exposes diff, approvals, stages, compensation and reconciliation; the model cannot open an external PR directly.

## Reproduce checks

```bash
OTEL_TRACES_EXPORTER=none .venv/bin/python -m pytest -q -ra
npm --prefix frontend run lint
npm --prefix frontend run build
.venv/bin/python -m pip check
# Optional actual installed-model proof in a temporary database:
OTEL_TRACES_EXPORTER=none .venv/bin/python scripts/verify_model_api.py --model swift-local:latest
# Install test browser once, then use isolated databases/Git/processes:
(cd frontend && npx playwright install chromium)
npm --prefix frontend run test:e2e
# Own local telemetry stack must be available:
.venv/bin/python scripts/verify_local_integrations.py discovery
.venv/bin/python scripts/verify_local_integrations.py failover
.venv/bin/python scripts/verify_local_integrations.py model-failure
.venv/bin/python scripts/verify_local_integrations.py signal-faults
.venv/bin/python scripts/verify_local_integrations.py audit-logs
# Explicit fault check stops only this project's Collector for 90 seconds:
.venv/bin/python scripts/verify_local_integrations.py collector-outage
```

Tests retain raw [completion evidence](evidence/2026-12-05-completion/README.md). Model-failure testing SIGKILLs a synthetic local Ollama-compatible endpoint, not the workstation's actual model. Actual Swift model review/proposal is measured separately. No hidden ground-truth evaluation, production controller mutation or sustained SLA benchmark is claimed.
