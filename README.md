# Sentinal-Lab — CHA-BAGAN OPS AI

An incident commander for Kolapata Pay's service mesh: observe → attribute → assess impact → propose → approve → execute → verify → close. The React dashboard, deterministic analysis and bounded agent share persistent SQLite records. Cluster changes remain **simulated**. The optional local Collector pipeline uses **real Prometheus, Loki and Tempo**.

The local build includes the R1–R17 feature paths, bounded background operation and reproducible failure checks. Supplied-data gaps and external deployment requirements remain explicit. See [current scope](docs/scope.md), [implementation guide](docs/implementation.md) and [measured evidence](docs/evidence/2026-12-05-completion/README.md).

## Run locally

Python with venv/pip, Node/npm and Git are required. The measured environment uses Python 3.14 and Node 24; Python 3.11 remains the project baseline. Direct Python dependencies are pinned to the verified environment; transitive dependencies are recorded in the evidence snapshot. The local recovery demo needs no cloud credentials or Docker.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
npm --prefix frontend ci
bash run.sh
```

The launcher starts the separate worker, APIs on 8001/8002 with nginx on 8000 when installed, and Vite on 5173. It refuses occupied ports and cleans up only its own processes. `bash run.sh --single` uses one API on 8000 with the worker and UI. Stop your previous project servers before using the launcher.

For the full local profile, with Docker, nginx and an already installed Ollama model:

```bash
bash run.sh --full --model llama3.2
```

Replace `llama3.2` with the model installed on your server. The measured workstation uses `swift-local:latest`. The generated model profile takes its timeout/output bounds from `reasoning.local_profile`; nginx allows that bounded request to finish. `--full` starts this project's Collector/Prometheus/Loki/Tempo stack, two APIs, a separate worker, Vite and an isolated local Git demo, and enables application OTLP export. `--demo-gitops` enables just the Git demo; `--model` selects Ollama through an ignored generated policy. Existing desired-state demo repositories are reused, never reset. No model is downloaded automatically.

For separate terminals, run these commands from the repository root:

```bash
# Terminal 1
.venv/bin/python -m uvicorn backend.api.main:app --reload --port 8000
# Terminal 2
.venv/bin/python -m backend.worker
# Terminal 3
npm --prefix frontend run dev
```

Open **http://localhost:5173/?scenario=A**. API docs: http://localhost:8000/docs. `/health` is liveness; `/ready` checks SQLite, fixture access and the required worker heartbeat. The API root `/` is not the dashboard. Vite forwards `/api/*` to port 8000 and strips `/api`; configure equivalent routing when serving the production build.

If Vite reports `ECONNREFUSED 127.0.0.1:8000`, start the API and inspect its terminal for startup errors. An absent worker makes `/ready` return 503 even while the API can answer read requests.

## Use the dashboard

Select A–H in the top bar for the original recovery workflow. For A, inspect the evidence, open **Remediation**, approve **rank 5 Roll back**, execute, verify, and record human closure. Retry/refresh are displayed as lower ladder steps; they do not establish that A recovered.

**Agent activity** exposes L0–L3, **Run bounded loop**, individual steps, exact L2 proposal approval, takeover, kill switch, trajectory replay, editing, corrections and incident review. The separate worker observes, requests a model plan, pauses for approval, dispatches once and verifies/reflects. Its model thread cannot block dispatcher heartbeats. Closure stays a human action. L1 suggests; L2 requires exact approval; L3 still obeys safety and scope limits. Agent writes enter the durable outbox and require the separate worker. The existing Remediation Execute button also retains its direct simulated execution contract.

**Advanced telemetry** has its own selector for I–Q and ten variants. It shows 72-hour counter quality, availability, merchant failures, route latency, genuine timeslice evaluation, correlation gaps, candidates, controller context and recorded verification. Open **Recovery workspace** to create a persisted advanced incident, inspect stored evidence, confirm/decline attribution and use the same agent/Git/human checkpoints. Historical sample-count controls inspect gaps and latency before failures; attribution/recovery use the latest window. R is exercised through the fault reasoning adapter, not a telemetry scenario. **Platform health** shows queue depth/age, worker status, action outcomes, operational request rate/latency, self-SLO and alert state.

Human operations require `{actor, role, note}`. Role labels are configured under `safety.approval_roles`; these are demo identities, not authentication. The default database is `backend/data/demo.db`. Existing incident snapshots and history survive restart. Reset demo deletes incidents, history, execution keys and dispatch jobs; operator corrections and the global kill setting persist. Reset only a disposable demo store.

## Optional real telemetry pipeline

```bash
docker compose -f ops/telemetry/compose.yaml up -d
.venv/bin/python -m backend.telemetry_replay I
```

The stack is named `sentinal-observability`. Host ports are Collector OTLP 14318, Collector health 11333, Prometheus 19090, Loki 13100, and Tempo 13200. To scrape the host API from Docker, bind it to `0.0.0.0`; `run.sh` already does so. Configure `SENTINAL_API_TARGET` before Compose startup if the API is elsewhere. These stack ports intentionally differ from the supplied reference stack.

Select **Live backends** in Advanced telemetry (with name/reason), or set `telemetry.adapter: live` in `config/advanced.yaml`, then request `/advanced/scenarios/I/analysis`. It queries actual backends using scenario-scoped PromQL, LogQL, TraceQL discovery, trace retrieval and exemplars; change events use the configured fixture or four live local JSONL feeds. Shared UI adapter settings persist in SQLite across API instances; select **Use YAML configuration** to return control to the file. Backend/Collector failures return a labelled, read-only fixture fallback. The live evaluator reads this configuration on each request.

The replay ledger suppresses payloads already accepted by this Collector. An OTLP acknowledgement proves Collector acceptance only; backend queries prove exporter delivery. A timeout remains uncertain and is not blindly replayed. `--retry-metrics` resends only timestamp-identical accepted metric batches after repair; it never resends accepted logs/traces. This is not a general exactly-once log transport. Retention is sized for the supplied historical window; old fixtures eventually age out. Loki and Tempo use container-local storage, not durable production storage.

To send application HTTP, stage, worker, read-tool and reasoning spans to the same pipeline:

```bash
export OTEL_EXPORTER_OTLP_ENDPOINT=http://127.0.0.1:14318
# Restart API and worker after setting the variable.
```

Without an endpoint, spans go to the console. `OTEL_TRACES_EXPORTER=none` silences console spans. `/metrics` refreshes durable action/incident gauges itself. Self-SLO request samples are per API instance; shared action gauges must not be summed across replicas.

## Configuration and reasoning

| File | Purpose |
| --- | --- |
| `config/slo.yaml` | Objectives, exclusions, four burn tiers and baseline long-window assumption; read on analysis. |
| `config/attribution.yaml` | Failure flags, mechanism fields and discriminating metrics. |
| `config/advanced.yaml` | Counter selectors, merchant/latency objectives, quality guards, field direction and live backend/query limits. |
| `config/agent.yaml` | Recovery/safety, model selection, agent budgets, worker retry/readiness, self-SLO and GitOps settings; restart API/worker after editing. |
| `.env.example` | Empty credential placeholders and optional OTLP configuration; the application does not automatically load dotenv files. |
| `config/evidence.yaml` | Historical reference claims served by `/evidence/rules`; not a fresh test run. |

Reasoning implements the `Reasoning` port with `auto`, `rules`, `claude`, `ollama` and `fault` adapters. `auto` uses Claude only when `ANTHROPIC_API_KEY` is set, otherwise rules. `ANTHROPIC_MODEL` overrides the configured Claude model when nonempty. To use a local model, select `ollama` and set `reasoning.ollama_model` to a model installed on your server. The project does not download a model automatically.

Timeout/concurrency/circuit limits protect model access. PIR falls back to a factual rules review on failure. Agent model failures require review; they do not authorize fallback writes. JSON/evidence/tool validation, safety, autonomy, approval expiry and step/tool/token/time/action/repeated-plan budgets run outside the model. Local Ollama also receives a constrained JSON schema, while server-side checks remain authoritative. The worker advances **Run bounded loop** automatically through observation, proposal, queued execution and verification. Approval and review pauses never auto-approve. **Run one step** remains available for inspection. Default budgets are 12 steps, 32,000 tokens, 600 seconds, a 30-second step lease and a 300-second approval timeout; change policy before restart if needed.

Changing `payments-api.objective` from 0.999 to 0.99 recomputes read-only SLO results without re-ingestion. A retains 4,260 / 30,000 failures and its snapshot burn changes from 142× to 14.2×. Existing incidents retain their original indicator/plan snapshots. Baseline five-minute fixtures use the documented [clean-prior assumption](docs/adr/0004-long-window-assumption.md); advanced counters preserve resets and gaps instead of filling missing traffic with zero.

## Git-native remediation

GitOps defaults to **disabled**. Configure a separate target checkout and `gitops.mode: local` to prepare an isolated, field-level commit without modifying that source checkout. Local CI/sync proofs are explicitly simulated. The Saga persists preparation, human approval, CI, sync, independent recovery verification and compensation; stale field values are refused. Its UI shows exact diffs and supports dry-run through the API. Reconciliation recovers existing artifacts after lost acknowledgements; reserved/stale operations cannot overwrite newer phases.

GitHub draft-PR and Argo CD adapters exist, but no real PR/merge/controller recovery was exercised. They require an explicitly configured repository, `gh` access and controller credentials. Merged-change compensation creates a separate draft requiring human review, CI and sync. A sync proof alone cannot resolve an incident. Controller-owned out-of-band patches remain refused. See [implementation details and remaining work](docs/implementation.md).

## Test and inspect

```bash
OTEL_TRACES_EXPORTER=none .venv/bin/python -m pytest -q -ra
.venv/bin/python -m backend.cli all
npm --prefix frontend run lint
npm --prefix frontend run build
.venv/bin/python -m pip check
```

Final test totals and build outputs are retained in the completion evidence. Baseline acceptance-data omissions still account for ten skips; they are not advanced passes. Python deprecation warnings remain. Frontend lint is clean.

A destructive reset smoke test is available for a disposable store:

```bash
.venv/bin/python tests/smoke_recovery_api.py --base-url http://localhost:8000 --reset --reset-after
```

Additional reproducible checks:

```bash
# Install the browser once; all test application/Git/database processes are disposable.
(cd frontend && npx playwright install chromium)
.venv/bin/python scripts/verify_browser.py
.venv/bin/python scripts/verify_local_integrations.py failover
.venv/bin/python scripts/verify_local_integrations.py discovery
.venv/bin/python scripts/verify_local_integrations.py model-failure
.venv/bin/python scripts/verify_local_integrations.py signal-faults
# This deliberately stops/restarts only this project's Collector for 90 seconds:
.venv/bin/python scripts/verify_local_integrations.py collector-outage
# Rebuild state into a NEW file without rerunning effects:
.venv/bin/python -m backend.audit --database-path backend/data/demo.db --output /tmp/sentinal-restored.db
```

Actual integration measurements include a 90-second Collector outage/recovery, three-backend reads, API SIGKILL behind nginx, worker crash after commit/before acknowledgement, a real local-model review and validated proposal, and browser checks. These are functional measurements, not throughput or production availability benchmarks.

## API additions

Interactive `/docs` lists request schemas. Existing `/scenarios/{id}/{slo,attribution,impact,incident}` and incident approve/execute/verify/close routes remain available.

| Purpose | Routes |
| --- | --- |
| Advanced | `GET /advanced/scenarios`; `GET /advanced/scenarios/{id}/{analysis,slo,attribution,export}` |
| Telemetry | `GET /telemetry/status`; `POST /telemetry/replay/{id}`; scoped query routes in `/docs` |
| Agent | `GET /incidents/{id}/agent`; `POST /incidents/{id}/agent/{step,control,approve}`; `POST /agent/kill-switch` |
| Durable dispatch | `POST /incidents/{id}/actions/{action_id}/enqueue` with `{idempotency_key,dry_run}`; `GET /jobs/{job_id}` |
| Human feedback | `POST /incidents/{id}/attribution/review`; `POST /incidents/{id}/actions/{action_id}/edit`; `GET /learning/calibration` |
| Review and platform | `POST /incidents/{id}/post-incident-review`; `GET /platform/status`, `/metrics`, `/ready` |
| Git Saga | `POST /gitops/incidents/{id}/prepare`; `GET /gitops/sagas/{id}`; `POST /gitops/sagas/{id}/advance` |

## Remaining limits

- Cluster effects are simulated. Advanced verification rereads the configured observation provider and requires consecutive healthy intervals; a successful simulated write cannot turn burning fixture counters healthy. GitHub/Argo CD deployment needs a real target and credentials.
- Some fixtures cannot substantiate their prose acceptance expectation. J has no observed pool-overflow activity; K lists non-Git candidates but lacks a discriminating causal field; N supplies only one latency histogram route. The app reports uncertainty rather than inserting scenario answers.
- Latency objective breach and multi-window paging are separate. Prometheus rule export covers occurrence selectors, not full timeslice/gap-completeness semantics or OpenSLO.
- Trace retrieval uses bounded TraceQL discovery, log IDs and queried exemplars. Missing request/trace/exemplar joins remain explicit gaps. The live measurement removed all fixture trace seeds. Four local JSONL change feeds are supported; connecting them to production producer systems is deployment configuration.
- Correction metrics use explicit human reviews, not withheld organiser truth. The committed row-event stream rebuilds incident/effect/evidence/agent/outbox projections into a new store without replaying external effects.
- GitHub/Argo CD network deployment remains unmeasured. Compensation and uncertain-outcome recovery are implemented and tested locally; merged changes use separate compensating draft PRs.
- Demo role switching is implemented; production authentication, a distributed multi-host SQLite deployment and a performance SLA benchmark are outside this local build.

## Event history and live change feeds

Stored evidence records back every accepted model citation. SQLite records projection changes atomically with state, effects, outboxes and trajectories. `backend.audit` replays into a new database and refuses an existing destination. Ordinary reads do not generate duplicate unchanged-state events. Logical notification delivery is deduplicated by stable event ID; external OTLP logging remains best effort.

Set `changes.adapter: files` in `config/advanced.yaml` to watch the configured Git, GitOps, Kubernetes-audit and feature-flag JSONL files. Each line carries `source`, `at`, optional `scenario` and observed event fields. Files are bounded by bytes/records, independently reported and deduplicated; an unavailable/malformed source produces a review gap. Default paths are ignored runtime data under `backend/data/changefeeds/`.

## Attribution

- AI coding assistance: **Claude Code and Codex**. This credits development assistance, not an application LLM capability.
- The organisers supplied the problem statement, fixtures, starter material, and acceptance cases in `problem/`. This build uses the corrected Section 17 reading and fixture seed **20261203**.
- Open-source libraries are listed above and in the dependency manifests. Installed versions are recorded with the evidence.
- Burn-rate alerting follows the multi-window, multi-burn-rate method described in Google's [SRE Workbook, “Alerting on SLOs”](https://sre.google/workbook/alerting-on-slos/). The statement supplies the particular four tiers and treats all four as paging decisions.

## Documentation

- [Current R1–R17 and scenario scope](docs/scope.md)
- [Implementation and reproducible checks](docs/implementation.md)
- [Current completion evidence](docs/evidence/2026-12-05-completion/README.md)
- [Current C4/visual architecture](docs/architecture.md) and [historical baseline evidence](docs/evidence.md)
- [Bangla baseline demo](docs/demo-script.bn.md)
- Reference pack: [fixture format](problem/docs/FIXTURE_FORMAT.md), [API](problem/docs/API.md), [submission notes](problem/docs/SUBMISSION.md)
