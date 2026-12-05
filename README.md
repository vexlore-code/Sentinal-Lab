# Sentinal-Lab — CHA-BAGAN OPS AI

## What this is

CHA-BAGAN OPS AI is an incident commander for Kolapata Pay's service mesh. This repository implements the R1–R6 workflow end to end with corrected fixture data, a React interface, and persistent SQLite records. Recovery and post-action verification use a simulated cluster. Advisory Reasoning adapters, human corrections, original evidence dialogs, agent controls and opt-in Q/R demonstrations are implemented. Full R7–R17 remain incomplete. A live MiraiAPI advisory and PIR passed validation, with earlier timeout/rejection fallbacks also measured; see [integration results](docs/evidence/2026-12-05-mirai/results.md), [scope](docs/scope.md) and [evidence](docs/evidence.md).

## Quick start

The final verification machine is **macOS 15.6 (arm64), Python 3.14.2, Node.js 24.11.1, npm 11.6.2**. Python 3.11 is the project's stated baseline; these results use 3.14.2. Earlier Ubuntu measurements are historical. Vite's installed engine requirement is Node `^20.19.0 || >=22.12.0`. Install Git, Python with `venv` and `pip`, Node/npm, and curl for the smoke test.

No cloud, no Docker, and no real cluster are required for the local R1–R6 demo.

From a checkout of this repository, open two terminals at the repository root.

**Terminal 1 — API:**

```bash
python3 --version
node -v
# Create only when missing; preserve the existing environment.
test -d .venv || python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
# Preserve an existing .env; the template contains no credential.
test -f .env || cp .env.example .env
python -m uvicorn backend.api.main:app --host 127.0.0.1 --port 8000
```

The backend loads `.env` at startup without overriding exported process variables. Add a hosted credential only to the ignored `.env`, never to source or Git. Python requirements are unpinned; the current TestClient uses the installed HTTP client dependency. The earlier [dependency inventory](docs/evidence/2026-12-05/python-dependencies.txt) is historical. On the final Mac, `pip check` passed; the existing environment, backend health, Vite and build were verified. Dependencies were not freshly reinstalled during the freeze check.

**Terminal 2 — interface:**

```bash
cd frontend
npm ci
npm run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

Open **<http://localhost:5173/?scenario=A>**. The health check is <http://localhost:8000/health>; interactive API documentation is <http://localhost:8000/docs>.

The browser calls `/api/*`. Vite proxies to `http://localhost:8000` and removes `/api`. A production web server must provide that routing; Vite's development proxy is not included in `frontend/dist/`.

The optional `bash run.sh` launcher stops processes on ports 8000, 8001, 8002, and 5173. It now installs `requirements.txt`, but its broad port-killing and global nginx-stop behavior remains. **Do not use this launcher for the demo; use the two terminals above.** It uses nginx with two API instances if nginx is installed, otherwise one API instance. That configuration alone does not establish R17 failover compliance.

## Configuration

| File | Keys and behavior |
| --- | --- |
| [`config/slo.yaml`](config/slo.yaml) | `services.<name>.objective`, `window_days`, `edge_path`, `measured_at`, `budgeting_method`; `exclusions[].id/enabled/match`; `burn_rate_ladder[].tier/long/short/factor/action`; `long_window_mode`. SLO analysis reads the file on each request. |
| [`config/attribution.yaml`](config/attribution.yaml) | `failure_modes`, `mechanisms`, and `fallback_metrics` map response evidence to mechanisms, fields, and candidate revisions. Read during analysis. |
| [`config/agent.yaml`](config/agent.yaml) | `storage.sqlite_path`; `impact` metric names and severity threshold; `recovery_ladder` rank, reversibility, idempotency and approval fields; `safety` hold, emergency pattern, suspicious history, scope limits and `approval_roles`; `verification` attempt limit, stable baseline, and mechanism-validity rules. Loaded at API startup. |
| [`config/evidence.yaml`](config/evidence.yaml) | `environment`, `workload`, and `test_results` are served by `GET /evidence/rules`. These are historical claims, not fresh measurements. Use [docs/evidence.md](docs/evidence.md) for this run. |
| [`.env.example`](.env.example) | Safe defaults for `ANTHROPIC_API_KEY`, optional `ANTHROPIC_BASE_URL`, `ANTHROPIC_MODEL`, `REASONING_ADAPTER`, `OLLAMA_URL`, `OLLAMA_MODEL`, `AI_TIMEOUT_SECONDS`, `AI_MAX_RETRIES`. Startup loads `.env` with python-dotenv; no real key is committed. |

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

Reset deliberately deletes demo history, execution keys, cached AI analysis/PIR results and incident review records. Global adapter/autonomy/kill-switch settings survive Reset. It is not a normal recovery step. The [Bangla demo script](docs/demo-script.bn.md) begins with reset and uses **ladder rank 5, Roll back**, for A.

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
| G | A self-healing controller owns the target; refuse out-of-band rollback, escalate, and show **Draft Git revert PR**. The dry-run dialog restores the attributed commit's known fields, includes approvals/evidence, and records history. Target `main`; no PR is opened or Git/GitHub operation performed. |
| H | A prior rollback restored an invalid value; preserve uncertain attribution, verify once, and escalate with the evidence bundle. |

## AI approach

The pure `Reasoning` interface is in `backend/core/ports/reasoning.py`. Adapters are deterministic rules, hosted Claude, local Ollama and supplied fault replay. `ReasoningRuntime` runs provider calls asynchronously (Ollama HTTP runs in a thread), enforces a total timeout/retry limit and a small circuit breaker, validates output, then persists analysis metadata and audit events. It does not expose an execution tool to a model.

Input includes the rule attribution and candidates, quoted configuration diffs/messages/authors/timestamps, cited original metrics/logs/spans, impact, severity and any operator intent correction. Inputs are size-limited; untrusted instructions are flagged and quoted as data. Output contains a 3–5 sentence narrative, change intent/reason, log interpretation, owner assessment, unknowns, one operator question and evidence IDs. Structured cause/owner claims must agree with the rules; unsupported IDs, fields, objects, commits, tool requests and autonomy changes are rejected. Natural-language correctness is not independently calibrated.

Rules and the existing safety chain decide whether any action may run. AI is advisory; approval, ownership, replay checks and human closure cannot be weakened by a model. An observed offline limitation is that the fault adapter supplies malformed or unsafe output: it is rejected, audited and replaced with a rules explanation. Repeated action-shaped plans exceed the configured budget and stop/escalate the replay. MiraiAPI returned validated live analysis and PIR for scenario F on 5 December; earlier requests timed out or failed output validation. This is a measured integration result, not broad quality/calibration evidence; see [all recorded outcomes](docs/evidence/2026-12-05-mirai/results.md).

### Environment and live adapter switch

Copy `.env.example` to `.env` only if the latter does not exist. Enter a Claude key in the ignored `ANTHROPIC_API_KEY` field, or use an already running Ollama server. Restart the API after editing environment values. Never paste the credential into a URL, command history, screenshot or committed file.

| Variable | Default / purpose |
| --- | --- |
| `ANTHROPIC_API_KEY` | Empty; optional hosted credential. Rules work without it. |
| `ANTHROPIC_BASE_URL` | Optional; empty/unset uses `https://api.anthropic.com`. MiraiAPI: `https://api.miraiapi.com`. The SDK supplies Messages authentication/version headers and `/v1/messages`. |
| `ANTHROPIC_MODEL` | `claude-sonnet-4-5` |
| `REASONING_ADAPTER` | `rules`; `claude`, `local`, `fault` also supported |
| `OLLAMA_URL` | `http://localhost:11434` |
| `OLLAMA_MODEL` | `llama3.2`; must already be installed locally |
| `AI_TIMEOUT_SECONDS` | Shipped default `20`; **recommended `45` for slow gateways**. The final local demo uses `45`; total deadline includes runtime retries. Restart backend after editing only this value locally. |
| `AI_MAX_RETRIES` | `1`; additional attempts inside that deadline |

Open **Agent activity**, enter your name/role, choose the adapter/model and press **Apply settings**. This swaps the Reasoning adapter without restarting. Settings persist in SQLite and take precedence over startup defaults once saved. The API equivalent is `POST /agent/settings` with an adapter; `GET /agent/settings` returns public configuration only. Q uses the selected adapter; R always uses the configured fault replay.

For MiraiAPI, keep the credential in the ignored `.env` and set `ANTHROPIC_BASE_URL=https://api.miraiapi.com`, `ANTHROPIC_MODEL=claude-sonnet-5`, and `REASONING_ADAPTER=claude`. Restart the backend, then select Claude / `claude-sonnet-5` in Agent activity: saved SQLite settings are not overwritten by environment defaults. Analysis and PIR share this adapter and gateway; remediation execution/planning policy remains deterministic and guarded. Provider failure or invalid output retains the existing labelled rules fallback. Changing the configured gateway invalidates Claude's cached provider result.

Dashboard **AI analysis** shows AI/Rules fallback/Rejected/Unavailable, the explanation, unknowns and source-record links. **Accept/Correct analysis** records intent and a rationale; **Confirm/Correct attribution** selects an evidenced candidate and rebuilds the plan with fresh action IDs and approval. Unknown targets and post-execution attribution edits are refused. There is no production identity provider.

**L0/L1** refuse execution, **L2** requires named approval for every action, **L3** permits existing safe actions while preserving every safety guard. Default L3 preserves the original manually triggered baseline demo; there is no autonomous write loop. The global kill switch forces effective L0 and records refused execute calls. The trajectory contains stored advisory steps, not a full autonomous agent trace. Reset preserves these global controls. For the live AI demo choose Claude / `claude-sonnet-5`, L3 and kill switch off; for a fully offline baseline choose Rules/L3.

Post-incident reviews use the same adapters and validation with real attribution/impact/history. A button appears on resolved/escalated incidents. PIR artifacts are persisted separately; for compatibility a PIR request does not append to the original incident-history endpoint. History included in a provider request is bounded.

### Q and R

The browser requests `/scenarios?include_extensions=true`, adding Q and R. Legacy `/scenarios` still returns A–H. Q uses a labelled final-five-minute snapshot derived from the supplied advanced counters and original OTLP records; this is **not** full R7/R8 ingestion. Injected log/revision text is retained and flagged while normal attribution remains. R uses the supplied fault outputs on baseline telemetry; no real model or cluster write occurs. Use **Run analysis** to advance the bounded replay; after its repeated-plan budget stops, further requests return the stopped result until a fresh demo incident is seeded.

## Testing

From the repository root:

```bash
.venv/bin/python -m pytest -q -ra
.venv/bin/python -m backend.cli A
.venv/bin/python -m backend.cli all
npm --prefix frontend run lint
npm --prefix frontend run build
```

Some older tests read the default demo SQLite database. Run tests with a fresh awaiting-approval A and without concurrent browser Approve/Execute work; an approved/closed demo state can invalidate their assumptions. The final suite was rerun after Reset and passed without code/test changes.

The final pre-freeze application verification at `5bf3bf6` passed **168 tests, 10 skipped, one dependency deprecation warning**; frontend build passed. See the final dated run in [evidence](docs/evidence.md). Earlier runs below are historical.

The MiraiAPI integration regression run produced **158 passed, 10 skipped, one dependency deprecation warning**. Skips cover expected values absent from acceptance data, not completed advanced tests. Frontend build passed. The earlier freeze run had 153 passing tests and lint completed with nine existing warnings. Historical and current results are separated in [Rules of evidence](docs/evidence.md), [freeze evidence](docs/evidence/2026-12-05-freeze/results.md), and [integration results](docs/evidence/2026-12-05-mirai/results.md).

The later pre-push review fixed PIR fallback metadata, evidence-row prop naming, and the budget-stop effect dependencies. Its final regression run passed **160 tests, with 10 skipped and one dependency warning**; build passed and lint completed with five remaining warnings. Dashboard, evidence dialogs/explorer and Remediation were checked in the browser for A/F without JavaScript errors.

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
| Advisory analysis | `GET /scenarios/{id}/analysis` (`?refresh=true` for a new step) |
| Live settings | `GET`, `POST /agent/settings` |
| Human analysis review | `POST /incidents/{id}/analysis/accept`, `/analysis/correct` |
| Human attribution review | `POST /incidents/{id}/attribution/confirm`, `/attribution/correct` |
| Original evidence | `GET /scenarios/{id}/evidence/{evidence_id}` |
| Advisory trajectory | `GET /incidents/{id}/trajectory` |
| PIR | `POST /incidents/{id}/post-incident-review` |
| Dry-run Git PR draft | `GET /incidents/{id}/revert-pr-draft`; ownership escalation only, otherwise 404 |

Obtain incident/action IDs from responses. Aliases are `/history/{incident_id}`, `/incidents/{id}/verification`, and `/incidents/{id}/closure`. The last two are POST routes. See the existing [recovery contract](backend/api/RECOVERY_API.md) for field details; use the measured evidence here where older documentation claims conflict.

## External dependencies

Python requirements are **FastAPI, Uvicorn, PyYAML, Pydantic, Anthropic, pytest, python-dotenv, prometheus-client, opentelemetry-api, opentelemetry-sdk, and opentelemetry-instrumentation-fastapi**. SQLite comes from Python's standard library. Test dependencies are provided by the installed dependency set. The instrumentation package is installed, but the application uses manual request middleware rather than automatically instrumenting every domain stage.

Frontend runtime dependencies are **React and React DOM**. Development dependencies are **Vite, @vitejs/plugin-react, Tailwind CSS, @tailwindcss/vite, oxlint, @types/react, and @types/react-dom**. npm installs the versions recorded in `frontend/package-lock.json`; Python requirements do not pin versions.

nginx, Prometheus, Grafana, and a reachable Claude API are optional for the current demo. Prometheus/Grafana provisioning exists, but no running external monitoring stack was measured. HTTP spans export to the console. `/platform/status` refreshes incident/SLO gauges; scraping `/metrics` alone does not. The action counter is not incremented for outcomes, and registries are per process. `/gitops/changes` reads Git history, not a live GitOps controller.

## Attribution

- AI coding assistance: **Claude Code and Codex**. This credits development assistance, not an application LLM capability.
- The organisers supplied the problem statement, fixtures, starter material, and acceptance cases in `problem/`. This build uses the corrected Section 17 reading and fixture seed **20261203**.
- Open-source libraries are listed above and in the dependency manifests. Installed versions are recorded with the evidence.
- Burn-rate alerting follows the multi-window, multi-burn-rate method described in Google's [SRE Workbook, “Alerting on SLOs”](https://sre.google/workbook/alerting-on-slos/). The statement supplies the particular four tiers and treats all four as paging decisions.

## Known limitations

- All cluster writes and post-action observations are simulated. The configured stable error baseline is not a fresh production measurement.
- A fixture-derived Git revert PR draft is implemented for ownership escalation. No real PR is opened; full file context, Git Saga, CI/conflict handling and controller sync verification are absent.
- The core has several ports, including Reasoning and GitRemediation, and a dependency-boundary test, but Section 19's complete port set, live adapters, transactional outbox, and event-stream rebuild are absent.
- R7–R17 are incomplete. The [scope tables](docs/scope.md) show the specific gaps, including unimplemented I–P, partial Q/R demonstrations and R17 worker/readiness/failover requirements.
- MiraiAPI analysis was live-verified for A/F/Q; F PIR was verified earlier. Local Ollama is code present, not live-verified. Successful samples do not establish provider reliability or calibrated quality. Full autonomous planning, takeover, approval expiry and complete agent budgets remain absent.
- The recovery UI presents **Retry with backoff** first because the whole ladder is displayed. It is not evidence that retry fixes A; select **rank 5 Roll back** for that demo. A low-tier simulated write does not imply successful verification.
- Stored incidents do not automatically recompute when SLO policy changes. Read-only analysis and stored incident views can show different snapshots until a fresh demo is seeded.
- Approval roles are labels supplied by callers; there is no production authentication or two-person separation.
- Historical `config/evidence.yaml` and progress-log claims include features not proven by this run. Attribution `evidence_quality` is inferred from evidence kind, not independently established provenance.
- Python dependencies are unpinned. The launcher still has unsafe-for-demo process management. Existing lint/deprecation warnings remain. External-stack failover remains unmeasured; see the dated freeze evidence for local browser verification.

## Documentation

- [C4 architecture, port inventory, and scenario A sequence](docs/architecture.md)
- [R1–R17 and A–R scope tables](docs/scope.md)
- [Rules of evidence and raw results](docs/evidence.md)
- [Five-minute Bangla demo script](docs/demo-script.bn.md)
- ADRs: [0001 GitOps ownership](docs/adr/0001-gitops-ownership.md), [0002 guardrails](docs/adr/0002-guardrails-outside-model.md), [0003 hexagonal architecture](docs/adr/0003-hexagonal-architecture.md), [0004 long-window assumption](docs/adr/0004-long-window-assumption.md), [0005 rules and LLMs](docs/adr/0005-rules-first-llm-second.md)
- Reference pack: [fixture format](problem/docs/FIXTURE_FORMAT.md), [API](problem/docs/API.md), [submission notes](problem/docs/SUBMISSION.md)

## Prepare the final demo

Use the manual two-terminal startup above; **do not use run.sh**. Keep the ignored local `AI_TIMEOUT_SECONDS=45` setting and restart the backend before preparing. In Agent activity confirm Claude, `claude-sonnet-5`, L3 and kill switch OFF. The saved SQLite settings take precedence over environment defaults.

If a fresh demo is needed, Reset **before** the presentation. Reset deletes history and cached AI results. Then open **A, F and Q once each**, wait for the AI analysis to finish, and check the badge and validation in Agent activity. A call may take up to the configured deadline; **AI advisory** is a validated provider result, whereas rejected/unavailable output is a labelled rules fallback. A cached fallback may require **Run analysis** to retry. Preserve whichever result actually occurred; do not relabel fallback as AI.

Show A: rank 5 Roll back → named Approve → Execute → Submit again with same key → Verify → human Close. Show F's held emergency action. Show G: Remediation → **Draft Git revert PR** → **Dry run — not opened**, repository/path/main branch, both restored fields and approval context. Show Q's injection notice, then R's supplied fault replay and Agent activity controls if time allows.

Do not press Reset in front of judges unless needed. Do not edit code or `.env` after **09:30 Asia/Dhaka**. See the [three-minute English presentation](docs/presentation-en.md) and [Bangla demo script](docs/demo-script.bn.md).
