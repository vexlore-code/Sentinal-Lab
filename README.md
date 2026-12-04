# Sentinal-Lab — CHA-BAGAN OPS AI

## What this is

CHA-BAGAN OPS AI is an incident commander for Kolapata Pay's service mesh. This repository implements the R1–R6 workflow end to end with corrected fixture data, a React interface, and persistent SQLite records. Recovery and post-action verification use a simulated cluster. Advanced requirements R7–R17 are incomplete, and the current application does not demonstrate a working LLM contribution; see [scope](docs/scope.md) and [evidence](docs/evidence.md).

## Quick start

The documentation run used **Ubuntu 26.04.1 LTS, Python 3.14.4, Node.js 24.23.0, and npm 11.21.3**. Python 3.11 is the project's stated baseline, but this run used 3.14.4. Vite's installed engine requirement is Node `^20.19.0 || >=22.12.0`. Install Git, Python with `venv` and `pip`, Node/npm, and curl for the smoke test.

No cloud, no Docker, and no real cluster are required for the local R1–R6 demo.

From a checkout of this repository, open two terminals at the repository root.

**Terminal 1 — API:**

```bash
python --version
node -v
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt httpx
python -m uvicorn backend.api.main:app --reload --port 8000
```

`httpx` is required by FastAPI's TestClient but is missing from `requirements.txt`. Python requirements are unpinned. The [recorded dependency versions](docs/evidence/2026-12-05/python-dependencies.txt) describe the environment actually tested.

**Terminal 2 — interface:**

```bash
cd frontend
npm ci
npm run dev
```

Open **<http://localhost:5173/?scenario=A>**. The health check is <http://localhost:8000/health>; interactive API documentation is <http://localhost:8000/docs>.

The browser calls `/api/*`. Vite proxies to `http://localhost:8000` and removes `/api`. A production web server must provide that routing; Vite's development proxy is not included in `frontend/dist/`.

The optional `bash run.sh` launcher stops processes on ports 8000, 8001, 8002, and 5173. Its dependency list omits telemetry packages, so install the full requirements first. It uses nginx with two API instances if nginx is installed, otherwise one API instance. That configuration alone does not establish R17 failover compliance.

## Configuration

| File | Keys and behavior |
| --- | --- |
| [`config/slo.yaml`](config/slo.yaml) | `services.<name>.objective`, `window_days`, `edge_path`, `measured_at`, `budgeting_method`; `exclusions[].id/enabled/match`; `burn_rate_ladder[].tier/long/short/factor/action`; `long_window_mode`. SLO analysis reads the file on each request. |
| [`config/attribution.yaml`](config/attribution.yaml) | `failure_modes`, `mechanisms`, and `fallback_metrics` map response evidence to mechanisms, fields, and candidate revisions. Read during analysis. |
| [`config/agent.yaml`](config/agent.yaml) | `storage.sqlite_path`; `impact` metric names and severity threshold; `recovery_ladder` rank, reversibility, idempotency and approval fields; `safety` hold, emergency pattern, suspicious history, scope limits and `approval_roles`; `verification` attempt limit, stable baseline, and mechanism-validity rules. Loaded at API startup. |
| [`config/evidence.yaml`](config/evidence.yaml) | `environment`, `workload`, and `test_results` are served by `GET /evidence/rules`. These are historical claims, not fresh measurements. Use [docs/evidence.md](docs/evidence.md) for this run. |
| [`.env.example`](.env.example) | Empty placeholders for the two application-read environment variables: `ANTHROPIC_API_KEY` and `ANTHROPIC_MODEL`. The API does not automatically load dotenv files. |

The `safety` and `timezone` blocks in `slo.yaml` are not parsed by `SLOConfig`. Current guard policy comes from `agent.yaml`, and controller/human context comes from fixtures. The UI displays audit time in `Asia/Dhaka`. Setting `budgeting_method: timeslices` changes a label, but the budget calculation still uses the occurrence formula; full R8 timeslice evaluation is not implemented.

### Change the objective live

For a demo, change `services.payments-api.objective` in `config/slo.yaml` from `0.999` to `0.99`. Request the SLO again and refresh the dashboard:

```bash
curl http://localhost:8000/scenarios/A/slo
```

No backend restart or fixture re-ingest is required for this endpoint. Scenario A retains **4,260 errors / 30,000 requests** and a **14.2% error rate**. The allowed error rate rises from 0.1% to 1%; single-window burn falls from **142× to 14.2×**. The allowed 30-day budget rises from **259,200 to 2,592,000 failures**, and its consumed fraction falls tenfold. Burn-rate tiers and page estimates recompute from the same observations. This was measured with a temporary YAML copy without modifying repository configuration.

Restore `0.999` after the demonstration. Existing incidents retain stored indicator and plan snapshots; changing the objective does not rewrite those records. Restart after changing `agent.yaml`. Reset demo data if new plans are needed and the previous history can be discarded.

## Demo roles and data

The on-call engineer investigates evidence and chooses a recovery action. The approver supplies **Your name**, **Role**, and **Short reason** in the approval dialog. Valid role labels are `operator`, `oncall`, `incident_commander`, `human`, and `admin`. The approval record stores actor, role, note, and UTC time; audit events also retain the decision and before/after state. Human closure requires another reason. These are caller-supplied demo identities, not authenticated accounts, and no separate-person approval rule is enforced.

The default database is **`backend/data/demo.db`**, configured by `storage.sqlite_path`. Incidents, actions, execution keys, simulated values, closure budget, and audit history survive refresh and backend restart. An incident is created on its first `GET /scenarios/{id}/incident` request.

Select **Reset demo** in the sidebar and confirm to clear and reseed the demo store. The API equivalent is:

```bash
curl -X POST http://localhost:8000/demo/reset
```

Reset deliberately deletes demo history and execution keys. It is not a normal recovery step. The [Bangla demo script](docs/demo-script.bn.md) begins with reset and uses **ladder rank 5, Roll back**, for A.

## How it works

**R1 — Observe.** The fixture adapter loads requests, metrics, logs, spans, revisions, and context. Configured exclusions remove canary requests, mesh-rejected requests, and retry attempts from the indicator. Each exclusion shows its removed count and the indicator without it. Both windows must exceed a tier's factor. With a five-minute fixture, the default `clean_prior` assumes earlier traffic was clean; A's one-hour burn is about 11.83×, so tier 1 is not yet firing. The estimated additional delay is two minutes, conditional on the rate continuing. See [ADR 0004](docs/adr/0004-long-window-assumption.md).

**R2 — Attribute.** Rules classify response flags and supporting evidence, select a mechanism, rank matching object/field revisions, and cite metric, log, and span IDs. Caller CLIENT spans and missing callee SERVER spans help rule out an upstream-application explanation. Reporter-aware classification is incomplete for the advanced cases. An incident passes through `DETECTED → ATTRIBUTING → ATTRIBUTED`; unsupported attribution uses `NEEDS_REVIEW` rather than inventing a cause.

**R3 — Impact.** Measured edge routes determine affected journeys and severity. Internal failed attempts are separated from user-visible failures. Retry amplification is derived from the supplied total/retry counters. Canary and rate-limited requests remain visible in separate health/shed reports even though the SLI excludes them. One crashed pod produces a replica-scoped SEV-2 incident.

**R4 — Plan and protect.** `PLANNING` builds the configured ladder: retry, refresh, circuit break, fall back, roll back, quarantine, escalate. Separate guard classes assess human recency, emergency changes, self-heal ownership, idempotency, blast radius, and approval. Results are `ALLOWED`, `HELD_FOR_APPROVAL`, or `REFUSED`. Human approval can move `AWAITING_APPROVAL → EXECUTING`; rejecting a pending action routes to `NEEDS_REVIEW`. A refused controller-owned rollback remains refused. See [ADRs 0001](docs/adr/0001-gitops-ownership.md) and [0002](docs/adr/0002-guardrails-outside-model.md).

**R5 — Execute.** `RecoveryCommand` checks preconditions and calls the simulated remediation adapter inside a SQLite transaction/savepoint. A completed command records its execution key and audit event, then enters `VERIFYING`. Repeating the same key returns `replayed` without another effect. Reusing the key for a different action produces HTTP 409. Simulated target changes prevent stale overwrites; adapter failures roll back the effect and preserve a refusal event.

**R6 — Verify and close.** Verification reads simulated post-action state and records `cause_removed` and `symptom_resolved` separately. Success leaves the incident in `VERIFYING` until a human closes it as `RESOLVED`. Failed verification reaches `ESCALATED` at the default one-attempt limit. Scenario H imports a previous failed rollback and verifies it once without re-executing it. Closure records consumed budget using user-visible failures; history and budget persist across restart.

The [architecture document](docs/architecture.md) contains C4 context/container views, the actual port/adapter inventory, and A's request sequence. Existing [SVG](docs/architecture/project-architecture.svg) and [editable Excalidraw](docs/architecture/project-architecture.excalidraw) diagrams are visual aids, not evidence of recovery.

## Scenarios A–H

| Scenario | What happens and what the platform does |
| --- | --- |
| A | Pool and pending limits collapse; attribute the configuration change, hold rollback for approval, execute once, verify, and require human closure. |
| B | Canary fails while stable traffic stays within objective; exclude canary from the SLI, show its 100% failure rate, and target the canary route. |
| C | Mesh sheds 9,000 of 30,000 requests; report a 30% shed rate separately from the retained 105 / 21,000 indicator. |
| D | Retries amplify failure; show 1,200 / 30,000 user-visible failures, three attempts per failed request, and 1.08× load amplification. |
| E | One pod crashes; name that pod, assign SEV-2, and limit quarantine to one replica. |
| F | A human made an emergency change 22 minutes ago; retain both guard findings and refuse rollback execution without approval. |
| G | A self-healing controller owns the target; refuse out-of-band rollback, escalate, and recommend a Git revert PR. No PR is opened. |
| H | A prior rollback restored an invalid value; preserve uncertain attribution, verify once, and escalate with the evidence bundle. |

## AI approach

The incident core is deterministic by design today. No working LLM adapter is wired into attribution, planning, execution, or verification. A **`Reasoning` port and Claude, Ollama, rules, and fault adapters are proposed; the port itself is not yet defined**. See [ADR 0005](docs/adr/0005-rules-first-llm-second.md).

The API contains an optional Claude PIR call and a rules-based fallback. However, `POST /incidents/{id}/post-incident-review` returns **HTTP 500** because it expects a history object while the service returns a list. That error occurs before the model call or fallback. No successful LLM invocation was measured. Configuring a key alone does not resolve it, and the statement's substantive AI contribution is still a gap.

The code reads `ANTHROPIC_API_KEY` and optional `ANTHROPIC_MODEL` from process environment variables. An unset model uses the code default `claude-sonnet-4-5`; an empty exported model is not the same as unset. No model availability or live API result is claimed.

## Testing

From the repository root:

```bash
.venv/bin/python -m pytest -q -ra
.venv/bin/python -m backend.cli A
.venv/bin/python -m backend.cli all
npm --prefix frontend run lint
npm --prefix frontend run build
```

The current run produced **116 passed, 10 skipped, 1,281 deprecation warnings**. Skips cover expected values absent from acceptance data, not completed advanced tests. Frontend build passed; lint completed with nine existing warnings. Full results and dependency versions are in [Rules of evidence](docs/evidence.md).

With a backend running, the smoke script performs a reset, tests A/F/G/H, and resets again:

```bash
.venv/bin/python tests/smoke_recovery_api.py --base-url http://localhost:8000 --reset --reset-after
```

Use only a demo store you intend to clear. The recorded run used port **18080** and a temporary database. It observed A `RESOLVED`, F `AWAITING_APPROVAL`, and G/H `ESCALATED`. A's stored budget and same-key replay also survived an actual API process restart.

## API entry points

| Purpose | Routes |
| --- | --- |
| Discovery | `GET /health`, `/scenarios`, `/config/slo` |
| Analysis | `GET /scenarios/{id}/slo`, `GET /scenarios/{id}/attribution`, `GET /scenarios/{id}/impact`, `GET /scenarios/{id}/incident` |
| Incident records | `GET /incidents/{id}`, `/incidents/{id}/history` |
| Human decisions | `POST /incidents/{id}/actions/{action_id}/approve` or `/reject` with `{actor, role, note}` |
| Execution | `POST /incidents/{id}/actions/{action_id}/execute` with `{idempotency_key}` |
| Verification and closure | `POST /incidents/{id}/verify`; `POST /incidents/{id}/close` with `{actor, role, note}` |
| Reset | `POST /demo/reset` |
| Platform | `GET /platform/status`, `/metrics`, `/evidence/rules`, `/gitops/changes?limit=20` |
| PIR, currently failing | `POST /incidents/{id}/post-incident-review` |

Obtain incident/action IDs from responses. Aliases are `/history/{incident_id}`, `/incidents/{id}/verification`, and `/incidents/{id}/closure`. The last two are POST routes. See the existing [recovery contract](backend/api/RECOVERY_API.md) for field details; use the measured evidence here where older documentation claims conflict.

## External dependencies

Python requirements are **FastAPI, Uvicorn, PyYAML, Pydantic, Anthropic, pytest, prometheus-client, opentelemetry-api, opentelemetry-sdk, and opentelemetry-instrumentation-fastapi**. SQLite comes from Python's standard library. TestClient additionally needs `httpx`. The instrumentation package is installed, but the application uses manual request middleware rather than automatically instrumenting every domain stage.

Frontend runtime dependencies are **React and React DOM**. Development dependencies are **Vite, @vitejs/plugin-react, Tailwind CSS, @tailwindcss/vite, oxlint, @types/react, and @types/react-dom**. npm installs the versions recorded in `frontend/package-lock.json`; Python requirements do not pin versions.

nginx, Prometheus, Grafana, and a reachable Claude API are optional for the current demo. Prometheus/Grafana provisioning exists, but no running external monitoring stack was measured. HTTP spans export to the console. `/platform/status` refreshes incident/SLO gauges; scraping `/metrics` alone does not. The action counter is not incremented for outcomes, and registries are per process. `/gitops/changes` reads Git history, not a live GitOps controller.

## Attribution

- AI coding assistance: **Claude Code and Codex**. This credits development assistance, not an application LLM capability.
- The organisers supplied the problem statement, fixtures, starter material, and acceptance cases in `problem/`. This build uses the corrected Section 17 reading and fixture seed **20261203**.
- Open-source libraries are listed above and in the dependency manifests. Installed versions are recorded with the evidence.
- Burn-rate alerting follows the multi-window, multi-burn-rate method described in Google's [SRE Workbook, “Alerting on SLOs”](https://sre.google/workbook/alerting-on-slos/). The statement supplies the particular four tiers and treats all four as paging decisions.

## Known limitations

- All cluster writes and post-action observations are simulated. The configured stable error baseline is not a fresh production measurement.
- A Git revert PR is recommended, not opened. There is no Git remediation Saga or controller sync verification.
- The core has several ports and a dependency-boundary test, but Section 19's complete port set, live adapters, transactional outbox, and event-stream rebuild are absent.
- R7–R17 are incomplete. The [scope tables](docs/scope.md) show the specific gaps, including advanced scenarios I–R and R17 worker/readiness/failover requirements.
- No working LLM path, bounded agent, autonomy selector, kill switch, correction-learning loop, or prompt-injection/fault-adapter evaluation is demonstrated.
- The recovery UI presents **Retry with backoff** first because the whole ladder is displayed. It is not evidence that retry fixes A; select **rank 5 Roll back** for that demo. A low-tier simulated write does not imply successful verification.
- Stored incidents do not automatically recompute when SLO policy changes. Read-only analysis and stored incident views can show different snapshots until a fresh demo is seeded.
- Approval roles are labels supplied by callers; there is no production authentication or two-person separation.
- Historical `config/evidence.yaml` and progress-log claims include features not proven by this run. Attribution `evidence_quality` is inferred from evidence kind, not independently established provenance.
- Python dependencies are unpinned. The launcher omits telemetry dependencies. Existing lint/deprecation warnings remain. No fresh browser-interaction or external-stack failover test was performed for this documentation task.

## Documentation

- [C4 architecture, port inventory, and scenario A sequence](docs/architecture.md)
- [R1–R17 and A–R scope tables](docs/scope.md)
- [Rules of evidence and raw results](docs/evidence.md)
- [Five-minute Bangla demo script](docs/demo-script.bn.md)
- ADRs: [0001 GitOps ownership](docs/adr/0001-gitops-ownership.md), [0002 guardrails](docs/adr/0002-guardrails-outside-model.md), [0003 hexagonal architecture](docs/adr/0003-hexagonal-architecture.md), [0004 long-window assumption](docs/adr/0004-long-window-assumption.md), [0005 rules and LLMs](docs/adr/0005-rules-first-llm-second.md)
- Reference pack: [fixture format](problem/docs/FIXTURE_FORMAT.md), [API](problem/docs/API.md), [submission notes](problem/docs/SUBMISSION.md)
