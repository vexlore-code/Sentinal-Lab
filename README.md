# Sentinal-Lab — CHA-BAGAN Ops AI

An incident-commander dashboard that turns service telemetry into an evidence-backed recovery workflow. Built for the **CHA-BAGAN OPS AI** hackathon problem, it computes service-level indicators, attributes failures, estimates impact, and guides operators through approval, recovery, verification, and closure.

The application reads the supplied **corrected scenarios A–H**. Recovery commands run against a **simulated cluster**, with state and audit history persisted in SQLite. The main workflow runs locally without Kubernetes, Docker, or an AI API key.

## Contents

- [Features](#features)
- [Architecture](#architecture)
- [Local setup](#local-setup)
- [Demo walkthrough](#demo-walkthrough)
- [Scenarios](#scenarios)
- [Configuration](#configuration)
- [API reference](#api-reference)
- [Observability](#observability)
- [Tests and build](#tests-and-build)
- [Current limitations](#current-limitations)
- [Troubleshooting](#troubleshooting)
- [Project references](#project-references)

## Features

| Stage | Behavior |
| --- | --- |
| **Observe — R1** | Compute user-visible error rates, error budgets, and a four-tier burn-rate ladder. Show requests removed by each exclusion and the indicator without that rule. |
| **Attribute — R2** | Correlate metrics, logs, spans, and configuration changes. Rank candidate causes, name affected objects and fields, and expose missing evidence when attribution is uncertain. |
| **Assess impact — R3** | Separate internal failures from user-visible failures, identify affected routes and components, and calculate retry amplification and severity. |
| **Plan and protect — R4** | Present an ordered recovery ladder with targets, blast radius, reversibility, approval requirements, and safety findings. |
| **Execute — R5** | Apply approved commands to the simulated cluster. Persist idempotency keys so repeating a request does not repeat its effect, including after restart. |
| **Verify and close — R6** | Check cause removal and symptom recovery separately. Require human closure, retain consumed error budget, and escalate failed recovery at the configured attempt limit. |

The React interface includes **Dashboard**, **Incidents**, **Service map**, **SLO & error budgets**, **Evidence explorer**, **Remediation**, and **Audit history**. It supports scenario selection, light and dark themes, execution replay, and confirmed demo reset. Audit times display in Bangladesh time; stored UTC timestamps remain available in tooltips.

Additional backend endpoints expose platform status, Prometheus metrics, evidence claims, and configuration Git history. Post-incident review generation has a known issue described under [Current limitations](#current-limitations).

## Architecture

| Layer | Technology |
| --- | --- |
| Backend | Python, FastAPI, Pydantic, PyYAML |
| Domain | Framework-independent Python logic and ports |
| Persistence | SQLite transactions for incidents, actions, execution keys, simulated state, and audit events |
| Frontend | React 19, Vite 8, Tailwind CSS 4, JavaScript |
| Optional AI | Anthropic SDK for post-incident reviews |
| Observability | Prometheus client, OpenTelemetry console tracing, Grafana provisioning files |
| Optional load balancing | nginx in front of two Uvicorn instances |
| Validation | pytest, FastAPI TestClient, curl smoke script, Vite production build |

The backend follows a hexagonal architecture. The domain core depends on ports; adapters handle fixtures, storage, simulated remediation, configuration, and telemetry. FastAPI composes these pieces and exposes HTTP routes.

```text
Sentinal-Lab/
├── backend/
│   ├── core/                 # SLI, attribution, impact, planning, guards, lifecycle
│   ├── ports/                # Fixture, storage, clock, and remediation interfaces
│   ├── adapters/             # Loaders, SQLite, simulator, Git history, telemetry
│   ├── api/                  # FastAPI application, serialization, API contract
│   └── cli.py                # Terminal SLO and attribution reports
├── config/                   # SLO, attribution, recovery, and evidence policies
├── frontend/                 # React dashboard and Vite development proxy
├── tests/                    # Application tests and running-server smoke script
├── nginx/                    # Optional two-instance API load balancer
├── prometheus/               # Application scrape configuration
├── grafana/provisioning/     # Datasource, dashboard provider, and dashboard JSON
├── problem/                  # Supplied statement, fixtures, contracts, and tools
├── requirements.txt          # Python dependencies
├── run.sh                    # Convenience development launcher
└── PROGRESS.md               # Append-only development log in Bangla
```

The application loads `problem/fixtures/corrected/`. Advanced fixtures and the optional stack elsewhere in `problem/` are separate from the default workflow. Preserve the supplied problem pack when extending the application.

## Local setup

### Prerequisites

- Python **3.11 or newer**, with `venv` and `pip`.
- Node.js **20.19+ on the 20.x line, or 22.12+**, with npm, matching the frontend toolchain's engine requirements.
- Git for cloning and the configuration-history endpoint.
- `curl` for the optional running-server smoke test.

These commands use Bash on Linux or macOS. Run backend commands from the repository root.

### 1. Get the project

```bash
git clone https://github.com/vexlore-code/Sentinal-Lab.git
cd Sentinal-Lab
```

If you already have a checkout, use its root directory. To use the team's `Munna` branch:

```bash
git switch Munna
```

### 2. Install Python dependencies and start the API

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn backend.api.main:app --reload --port 8000
```

Leave this terminal running. The backend creates its database at `backend/data/demo.db` by default.

| Resource | Address |
| --- | --- |
| Health check | <http://localhost:8000/health> |
| Interactive API documentation | <http://localhost:8000/docs> |
| OpenAPI schema | <http://localhost:8000/openapi.json> |

### 3. Start the frontend in a second terminal

From the repository root:

```bash
cd frontend
npm ci
npm run dev
```

Open **<http://localhost:5173>**, or **<http://localhost:5173/?scenario=A>** to select A directly.

The frontend requests `/api/...`. Vite forwards requests to `http://localhost:8000`, removing `/api`. Direct backend requests use paths such as `/health`, without that prefix.

### Convenience launcher

After installing the full Python requirements and frontend dependencies above, start both services from the repository root:

```bash
bash run.sh
```

The launcher creates `.venv` if needed, installs a subset of Python dependencies, and installs frontend dependencies if `frontend/node_modules/` is absent. **Install `requirements.txt` first:** the script's dependency list omits the telemetry packages.

With nginx installed, it starts backends on **8001** and **8002**, with nginx on **8000**. Otherwise, it starts one backend on **8000**. The frontend runs on **5173**. It binds development servers to `0.0.0.0`, attempts to stop existing processes on these ports, and installs a Ctrl+C cleanup handler. Use the manual setup when you need control over existing services or nginx permissions.

## Demo walkthrough

1. Open **scenario A**, then **Remediation**. Inspect the attributed cause, rollback target, and safety evidence.
2. Find **Roll back** at ladder rank 5. Select **Approve**, provide your name, role `operator`, and a reason.
3. Select **Execute**. Use **Submit again with same key** to confirm that replay records another audit event without another simulated effect.
4. Select **Review verification**, then **Verify recovery**. Inspect **Cause removed** and **Symptom resolved** independently.
5. Select **Close incident**, enter a closure reason, and confirm. Status becomes `RESOLVED`; inspect consumed error budget and **Audit history**.
6. Try **F** for a recent emergency human change, **G** for self-healing controller ownership, and **H** for failed recovery escalation.

Use **Reset demo** in the sidebar for another run. Confirmation clears incidents, actions, execution keys, simulated state, and audit history, then reseeds the scenarios. The API equivalent is `POST /demo/reset`.

See the [frontend demo guide](frontend/RECOVERY_DEMO.md) for a longer walkthrough.

## Scenarios

| Scenario | Situation | What to inspect |
| --- | --- | --- |
| A | Connection pool collapsed | Pool limits, attributed configuration change, rollback, replay, verification, and closure. |
| B | Canary is failing | Canary exclusions, healthy stable traffic, and recovery scoped to the canary route. |
| C | Mesh is shedding | Mesh-local rate-limit exclusions and shed requests versus the user-visible indicator. |
| D | Retries amplified it | Logical requests versus attempts, failed-attempt rate, and load amplification. |
| E | One pod crashed | Named failing pod and quarantine scope limited to one replica. |
| F | A human just changed it | Human-recency and emergency-pattern guards; rollback requires human approval. |
| G | A self-healing controller fights back | Refused out-of-band rollback and escalation recommending a Git revert PR. |
| H | The remediation fails | Imported prior remediation, uncertain attribution, failed verification, and bounded escalation. |

Scenario H imports the previous rollback as history; loading the incident does not execute it again.

## Configuration

| File | Controls |
| --- | --- |
| [`config/slo.yaml`](config/slo.yaml) | Objective, budgeting method, SLO window, exclusions, long-window assumption, burn-rate ladder, controller ownership, and timezone. |
| [`config/attribution.yaml`](config/attribution.yaml) | Response flags, failure mechanisms, distinguishing metrics, and candidate control-plane fields. |
| [`config/agent.yaml`](config/agent.yaml) | SQLite path, recovery ladder, approval roles, human-change hold, blast-radius limits, and verification policy. |
| [`config/evidence.yaml`](config/evidence.yaml) | Evidence claims, labels, test steps, and recorded limitations exposed by `/evidence/rules`. |

The checked-in SLO objective is **99.9%** over **30 days**. Enabled exclusions cover canary traffic, mesh-local rejection, and retried attempts. A burn-rate tier fires only when both its long and short windows meet the configured factor.

The default `long_window_mode` is `clean_prior`: observations before the supplied snapshot are assumed clean. `observed_only` uses the observed snapshot for window estimates. These assumptions are exposed in results; the fixtures do not supply a continuous production history.

SLO and attribution configuration are read during analysis. Recovery policy is loaded at application startup; existing incidents retain stored plans. After changing recovery policy, restart the backend. Reset the demo only if you also want to discard stored incidents and generate fresh plans.

### Optional AI settings

Analysis and recovery use deterministic rules without LLM calls. The PIR route is intended to use Claude when these variables are exported before backend startup:

```bash
export ANTHROPIC_API_KEY='your-api-key'
export ANTHROPIC_MODEL='claude-sonnet-4-5'
```

`ANTHROPIC_MODEL` is optional; the value above is the code's default. The application reads process environment variables and does not automatically load `.env`. Keep keys out of committed files. The known PIR issue below currently prevents both AI generation and the fallback from running.

## API reference

All paths are relative to `http://localhost:8000`. See `/docs` for schemas.

### Analysis and platform

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/health` | Basic API health. |
| GET | `/scenarios` | Discover scenarios from fixtures. |
| GET | `/scenarios/{scenario_id}/slo` | Indicator, exclusions, budget, and burn-rate tiers. |
| GET | `/scenarios/{scenario_id}/attribution` | Cause, ranked candidates, evidence, change sources, and missing evidence. |
| GET | `/scenarios/{scenario_id}/impact` | Impact, severity, affected routes, and amplification. |
| GET | `/config/slo` | Current SLO configuration snapshot. |
| GET | `/platform/status` | Incident/action aggregates, audit counts, burn rates, and alert definitions. |
| GET | `/metrics` | Prometheus text exposition. |
| GET | `/evidence/rules` | Structured evidence claims. |
| GET | `/gitops/changes?limit=20` | Git-derived changes to `config/`. |

### Incident workflow

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/scenarios/{scenario_id}/incident` | Create an incident once or return its persisted snapshot. |
| GET | `/incidents/{incident_id}` | Read an existing incident. |
| GET | `/incidents/{incident_id}/history` | Read ordered audit events. |
| POST | `/incidents/{incident_id}/actions/{action_id}/approve` | Record human approval. |
| POST | `/incidents/{incident_id}/actions/{action_id}/reject` | Record human rejection. |
| POST | `/incidents/{incident_id}/actions/{action_id}/execute` | Apply or replay one simulated command. |
| POST | `/incidents/{incident_id}/verify` | Verify cause removal and symptom recovery. |
| POST | `/incidents/{incident_id}/close` | Record human closure after successful verification. |
| POST | `/incidents/{incident_id}/post-incident-review` | PIR generation; currently affected by the history-format issue. |
| POST | `/demo/reset` | Clear and reseed the demo store. |

Aliases: `GET /history/{incident_id}`, `POST /incidents/{incident_id}/verification`, and `POST /incidents/{incident_id}/closure`.

Approval, rejection, and closure accept:

```json
{
  "actor": "demo-oncall",
  "role": "operator",
  "note": "Reviewed the evidence, target, and recovery scope."
}
```

Execution accepts:

```json
{
  "idempotency_key": "a-unique-client-request-key"
}
```

Obtain incident and action IDs from responses. Reuse the same key when retrying the same execution request; using it for another action produces a conflict. Approval does not override a refused guard, and successful execution alone does not permit closure.

```bash
curl http://localhost:8000/health
curl http://localhost:8000/scenarios/A/slo
curl http://localhost:8000/scenarios/A/attribution
curl http://localhost:8000/scenarios/A/incident
```

See the [recovery API contract](backend/api/RECOVERY_API.md) for fields, errors, and replay behavior.

## Observability

- **Platform status:** `/platform/status` reads aggregates from SQLite and evaluates fixture-based SLO summaries.
- **Prometheus:** `/metrics` exposes HTTP request counts and latency, plus incident, action, burn-rate, and remaining-budget metric families. The supplied scrape configuration targets `localhost:8000` every five seconds.
- **OpenTelemetry:** Request spans record method, URL, and response status. Traces export to the backend console; no OTLP collector is configured.
- **Grafana:** Provisioning files define a Prometheus datasource and a dashboard for request rate, latency, incidents, burn rate, and budget.
- **Git history:** `/gitops/changes` reads commits touching `config/`. It does not operate a GitOps controller or write to a cluster.

If Prometheus is installed on the same host, run from the repository root:

```bash
prometheus --config.file=prometheus/prometheus.yml
```

Install or mount `grafana/provisioning/` into your Grafana provisioning directories. The datasource assumes Prometheus at `http://localhost:9090`; the dashboard provider expects dashboard files at `/etc/grafana/provisioning/dashboards`. Adjust these for your installation or container network. The launcher does not start Prometheus or Grafana.

Incident and SLO gauges refresh when `/platform/status` is requested; scraping `/metrics` alone does not refresh them. Metrics live in each backend process, so nginx alternates between separate registries. The action counter currently receives only zero increments and does not track execution outcomes; use `/platform/status` for action totals.

## Tests and build

### Backend tests

From the repository root:

```bash
source .venv/bin/activate
python -m pip install httpx
python -m pytest -q
```

`httpx` is needed by FastAPI's TestClient and is currently absent from `requirements.txt`.

Tests cover corrected scenario calculations, attribution, configuration changes, impact, safety, lifecycle transitions, persistence, replay, concurrent requests with the same key, verification, escalation, reset, CLI output, and domain dependency boundaries. Some acceptance checks skip scenarios without corresponding expected values in the supplied cases.

### CLI reports

```bash
python -m backend.cli A
python -m backend.cli all
```

Reports include exclusion effects, user-visible error rate, budget, burn-rate tiers, attribution, and evidence. The CLI does not need a running backend.

### Frontend checks

```bash
cd frontend
npm run lint
npm run build
```

The production build goes to `frontend/dist/`. A deployed frontend needs an HTTP server routing `/api` to the backend with the prefix removed; Vite's development proxy is not included in built assets.

### Running-server smoke test

With a backend running, execute from the repository root:

```bash
.venv/bin/python tests/smoke_recovery_api.py --reset --reset-after
```

The script clears the connected demo store, exercises A's recovery and replay, F's hold, G's refusal, and H's escalation, then leaves a freshly seeded store. Use `--base-url http://localhost:8000` to select the backend explicitly. Run only against demo data you intend to reset.

### Latest local verification

On **5 December 2026**, using Python **3.14.4** and Node.js **24.23.0**:

- Backend suite: **116 passed, 10 skipped**; dependency deprecation warnings remain.
- Frontend production build: passed.
- Frontend lint: completed successfully with existing React and unused-import warnings.
- Isolated API checks: health, platform status, metrics, evidence rules, and Git history returned HTTP 200; PIR generation returned HTTP 500 as documented below.

## Current limitations

- **Fixture-based analysis:** The default API exposes corrected A–H fixtures. Advanced scenarios I–Q are supplied but not connected to the default loader. Continuous production telemetry ingestion is outside this workflow.
- **Simulated recovery:** Execution and post-action verification use persisted simulated state. No live Kubernetes, Argo CD, or Flux remediation is performed.
- **Demo identities:** Approval and closure validate caller-supplied role labels against policy. Production authentication and authorization are not implemented.
- **PIR history mismatch:** The review route expects history as an object containing `events`, while the incident service returns a list. A local API check returned HTTP 500 before Claude or the rules-based fallback could run. This contract needs reconciliation before the feature is usable.
- **Agent activity:** The sidebar page is disabled. An autonomous LLM incident-control loop is not implemented.
- **Observability:** Traces use a console exporter, metrics are per process, and refresh/outcome limitations apply as described above. Platform alert definitions do not install Prometheus alert rules or notification delivery.
- **Evidence labels:** Attribution quality is inferred from evidence kind. Claims in `config/evidence.yaml` are recorded documentation, not newly executed checks on each request.
- **Dependencies:** Python requirements are unpinned; `run.sh` separately pins FastAPI and installs only part of the required dependencies.

## Troubleshooting

| Symptom | Check or fix |
| --- | --- |
| Dashboard shows “Not available” or backend offline | Check `/health`, port 8000, and backend logs. Run Vite from `frontend/` so its proxy is active. |
| Missing `prometheus_client` or `opentelemetry` | Activate `.venv` and install the full `requirements.txt`. |
| Tests report missing `httpx` | Run `python -m pip install httpx` in `.venv`. |
| Unsupported Node engine | Use a version satisfying the prerequisite above, then rerun `npm ci`. |
| Port 8000 or 5173 is occupied | Stop the intended old server, or choose another port and update the proxy accordingly. |
| Policy changes do not update stored plans | Restart for recovery-policy changes; reset demo data if fresh plans are required. |
| Execute or Close returns HTTP 409 | Inspect `allowed_actions`, safety findings, verification, and history for the required next step. |
| PIR returns HTTP 500 | See the known history-format issue; setting an API key does not resolve it. |
| `/gitops/changes` is empty | Confirm the checkout has history and commits touching `config/`. |
| nginx fails in `run.sh` | Check configuration, permissions, and port use, or start one backend manually. |

## Project references

- [Supplied problem pack](problem/README.md)
- [Fixture format](problem/docs/FIXTURE_FORMAT.md)
- [Problem API contract](problem/docs/API.md)
- [Submission requirements](problem/docs/SUBMISSION.md)
- [Recovery API contract](backend/api/RECOVERY_API.md)
- [Frontend recovery demo](frontend/RECOVERY_DEMO.md)
- [Development progress log](PROGRESS.md)

Keep domain logic in `backend/core/`, infrastructure behind ports and adapters, and objectives and safety policy in configuration. Treat fixture text and commit messages as data. Preserve `problem/`, and never commit API keys or local environment files.
