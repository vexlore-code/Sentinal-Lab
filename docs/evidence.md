# Rules of evidence

**Historical record:** the results below were measured at `35f6aca` before the advisory implementation and PIR fix. They are retained unchanged as historical evidence, not current failures. See [current freeze evidence](evidence/2026-12-05-freeze/results.md) for the later source and results.

**Later integration measurement:** [MiraiAPI results](evidence/2026-12-05-mirai/results.md) record authenticated connectivity, validated live F analysis/PIR, earlier rejected/timed-out requests, UI status checks, and 158 passing regression tests. The older measurements below remain historical.

This is the Section 14D evidence record for the documentation task. Results below were obtained from the current application, not copied from historical progress entries. A passing baseline check is not evidence of a real-cluster recovery, a working model call, or completion of Part II.

## Labels

- **implemented**: code exists and the specified test or endpoint works.
- **simulated**: an implemented stand-in produces the result; no real monitored system is changed.
- **measured**: a command or request was run and the observed result is retained here.
- **proposed**: intended behavior without a working, demonstrated implementation.

The [scope tables](scope.md) additionally use **not started** for absent work. A result may be measured while its effect remains simulated.

## Frozen source, environment, and workload

| Field | Observed value |
| --- | --- |
| Source commit tested | `35f6aca94f2765e9167ed096ef339115e15ec400` |
| Measurement timestamp | `2026-12-05T03:32:50.589983+06:00` — Asia/Dhaka |
| Machine / OS | x86_64 workstation; Ubuntu 26.04.1 LTS |
| Kernel | Linux `7.0.0-44-generic` |
| Python | `3.14.4` |
| Node / npm | `v24.23.0` / `11.21.3` |
| SQLite | `3.46.1` |
| FastAPI / Uvicorn | `0.115.6` / `0.55.0` |
| Fixture reading and seed | Corrected A–H, Section 17; `20261203` |
| API under measurement | Single Uvicorn process, `http://127.0.0.1:18080` |
| Database | Temporary SQLite file, reused across one API restart, then discarded |
| Workload | Functional fixture replay and command requests; no throughput/latency benchmark |
| Model access | Empty `ANTHROPIC_API_KEY` in the measurement server; no external model call |

The final documentation commit is a descendant of the source commit above and changes only allowed documentation paths. Its hash is obtained with `git log -1`; it is not recursively embedded here. This task did not change source, tests, policy, or the running user's demo data. The local `PROGRESS.md` append rule was superseded by the user's narrower edit allowlist.

Exact versions and fixture SHA-256 hashes are in [environment.json](evidence/2026-12-05/environment.json). [Python freeze](evidence/2026-12-05/python-dependencies.txt) and [npm dependency output](evidence/2026-12-05/frontend-dependencies.txt) retain installed versions. Python requirements remain unpinned; an installation later can differ.

## Commands run and retained output

The following commands were run from the repository root unless a working directory is stated:

```bash
python --version
node -v
uname -a
cat /etc/os-release
git rev-parse HEAD
.venv/bin/python -m pip install -r requirements.txt httpx
.venv/bin/python -m pytest -q -ra
.venv/bin/python -m backend.cli all
.venv/bin/python -m pip freeze
npm --prefix frontend ls --depth=0
```

In `frontend/`, `npm ci`, `npm run build`, and `npm run lint` were run. A temporary measurement harness was invoked with `.venv/bin/python /tmp/sentinal_docs_measure.py`. It started the unchanged application's `create_app(database_path=...)` on port 18080, queried A–H, exercised the actions below, changed a temporary copy of SLO YAML, and restarted the API with the same temporary database. The helper was measurement tooling outside the checkout, not a new application feature or test. Its raw HTTP bodies and booleans are retained in `api-results.json`.

The harness also ran the existing smoke command:

```bash
.venv/bin/python tests/smoke_recovery_api.py --base-url http://127.0.0.1:18080 --reset --reset-after
```

| Artifact | Actual result |
| --- | --- |
| [Python install](evidence/2026-12-05/install-python.txt) | Exit 0; required packages already installed. |
| [Frontend install](evidence/2026-12-05/install-frontend.txt) | Exit 0; `npm ci` completed. |
| [pytest](evidence/2026-12-05/pytest.txt) | **116 passed, 10 skipped, 1,281 warnings in 21.70 seconds**. |
| [Frontend build](evidence/2026-12-05/build.txt) | Exit 0; Vite 8.4.1 built 47 modules. |
| [Frontend lint](evidence/2026-12-05/lint.txt) | Exit 0 with **nine warnings**; not a warning-free result. |
| [CLI](evidence/2026-12-05/cli.txt) | Exit 0; reports for A–H. |
| [Smoke output](evidence/2026-12-05/smoke.txt) | Exit 0; A resolved, F held, G/H escalated; demo store reseeded. |
| [Raw HTTP results](evidence/2026-12-05/api-results.json) | A–H analysis, commands, objective change, restart, platform requests, PIR failure, and advanced 404s. |
| [Scenario summary](evidence/2026-12-05/scenario-summary.json) | All recorded baseline scenario assertions true. |
| [API server trace log](evidence/2026-12-05/api-server.txt) | Per-request console spans; includes the actual PIR exception. |
| [Mermaid validation](evidence/2026-12-05/diagram-validation.json) | C4 Context, C4 Container, component flowchart, and sequence diagram all parsed and rendered with a temporary local Mermaid installation. |
| [Reproduction smoke output](evidence/2026-12-05/reproduction-smoke.txt) | The documented disposable-server command and smoke command were run again; exit 0 with the same outcomes. |
| [Single-scenario CLI output](evidence/2026-12-05/cli-A.txt) | `python -m backend.cli A` completed successfully. |

The ten skips are three missing corrected burn expectations for F/G/H and seven absent exact attribution expectations for B–H in the acceptance file. Other targeted tests still exercise those scenarios. Advanced cases are not silently counted as passing tests.

## Baseline scenario results

Expected values come from [`cases-part1.json`](../problem/tests/acceptance/cases-part1.json), Section 13, and the Section 17 corrections in the statement. For B, the corrected `user_visible` block replaces the original block. For D, the corrected failed-attempt denominator is 32,400. Approximate burn values are compared with rounding tolerance; raw responses retain full precision.

For each scenario, the harness requested `GET /scenarios/{id}/slo`, `/attribution`, `/impact`, and `/incident` under the same `/scenarios/{id}` prefix. It then exercised A/F/G/H commands. All effects are **simulated**; the observations below are **measured**.

| Scenario | Expected from supplied cases / statement | Observed now | Result |
| --- | --- | --- | --- |
| A | 4,260 / 30,000 user-visible errors; 14.2%; 142× burn. Attribute `DestinationRule/ledger-service`, pool field 200→20 and its change; corrected pending overflow evidence. Safe approval, execution, verification, closure. | Counts/rate/burn and exact expected cause fields/commit matched. Initial `AWAITING_APPROVAL`. Close before verification returned 409. Approved rollback returned `applied`, same key `replayed`; cause and symptom checks true; human close → `RESOLVED`. | **PASS**, measured simulated chain. |
| B | Corrected stable 18 / 25,758, approximately 0.7× burn; 4,242 failing canary requests; distinguish the canary from the main path. | Excluded 4,242 canary requests. Retained 18 / 25,758, burn about 0.698812×. Canary failure rate 1.0; rollback target equals the canary route. | **PASS**, measured analysis and proposed target; no live rollout action. |
| C | Exclude 9,000 mesh rejections; retained 105 / 21,000, 0.5% error, 5× burn. Also show shed rate. | Counts matched; `shed_rate=0.3`; retained error rate 0.005 and burn about 5×. | **PASS**, measured fixture calculation. |
| D | 1,200 / 30,000 logical failures; 3,600 / 32,400 failed attempts; three attempts per failed request; 1.08× load; charge visible failures. | Excluded 2,400 retries. Error rate 0.04, burn about 40×; failed-attempt rate 0.111111…, attempts factor 3, load factor 1.08. Budget observed failures 1,200. | **PASS**, measured fixture calculation. |
| E | Twelve visible errors; SEV-2; name one crashed pod and limit recovery to that replica. | 12 / 30,000, 0.04%, about 0.4× burn; SEV-2 and a nonempty named pod; quarantine scope `replicas=1`. | **PASS**, measured scope; quarantine was not executed in this run. |
| F | Human emergency change 22 minutes old; propose rollback, require approval, retain principal/age/reason. | Initial `AWAITING_APPROVAL`; `human-recency` age 22 and emergency match present. Unapproved execute → 409; role `agent` approval → 403. | **PASS**, measured refusal path. |
| G | Detect self-heal ownership, refuse, escalate. Corrected supplied flap about 0.7% ↔ 14%; avoid fighting the owner. | Initial `ESCALATED`; rollback `REFUSED` by `self-heal-ownership`. Both approve and execute → 409. Controller evidence retained. | **PASS** for guard/escalation; live flapping and Git PR workflow **not tested / not implemented**. |
| H | Failed remediation must not loop; escalate with evidence and leave status/history readable. | Attribution `NEEDS_REVIEW`; imported prior rollback starts `VERIFYING`. Verify → `ESCALATED`, both flags false, observed error 0.6568. Repeat verify → 409; history and health still readable. | **PASS**, measured simulated escalation. |

The exact acceptance commit/object IDs in the raw report are observations of this fixture set, not constants added to application logic. The current fixture seed and hashes are frozen above.

### Smoke output

```json
{
  "A": "RESOLVED",
  "A_budget_consumed": 0.01643518518518517,
  "F": "AWAITING_APPROVAL",
  "F_human_age_minutes": 22.0,
  "G": "ESCALATED",
  "H": "ESCALATED",
  "H_observed_error_rate": 0.6568,
  "simulation": "simulated",
  "demo_store": "reseeded for a fresh demo"
}
```

A's consumed fraction is about **1.6435%** of its 30-day error allowance. It is not a 1.6435% request error rate.

## Additional checks

| Check | Expected | Observed | Label / result |
| --- | --- | --- | --- |
| Objective hot reload | Same error rows; objective 0.999→0.99 reduces burn tenfold and increases allowance tenfold. | A retained 4,260 / 30,000; burn about 142→14.2; allowed failures about 259,200→2,592,000; no API restart. Temporary YAML copy restored afterward. | measured / **PASS** |
| Process restart and replay | A's resolved status, consumed budget and original key survive. | API stopped and restarted using the same temporary SQLite file; `RESOLVED` and budget unchanged; original execute key returned `replayed`. One execution row; each changed A field had mutation count 1. | measured, simulated / **PASS** |
| Concurrent same-key requests | One applied effect and a replay with audit records. | `test_same_key_concurrent_replay_has_one_effect_and_audit` passed in the suite. Uses two threads and SQLite serialization, not distributed chaos. | measured, simulated / **PASS** |
| Adapter post-write failure | Roll back effect/key while retaining refusal. | `test_adapter_failure_rolls_back_effect_but_keeps_refusal` passed. | measured, simulated / **PASS** |
| Stale-target protection | Human-edited target is not overwritten. | `test_stale_target_precondition_prevents_overwrite` passed. | measured, simulated / **PASS** |
| Cause versus symptom | Cause removal alone does not permit closure. | `test_cause_removed_is_separate_from_slo_recovery` passed. | measured, simulated / **PASS** |
| Platform endpoints | Health, scenarios, SLO config, status, metrics, evidence rules, Git changes and OpenAPI readable. | All returned HTTP 200 in the temporary server. A 200 does not validate every metric's semantics. | measured / **PASS**, availability only |
| PIR / model fallback | Intended: HTTP 200 review from Claude or labelled rules fallback. | HTTP 500; `AttributeError: 'list' object has no attribute 'get'` in history handling, before SDK/fallback execution. | measured / **FAIL** |
| Advanced I–R availability | Full statement expects advanced scenarios. | Each `/scenarios/{I..R}/slo` probe returned 404. | measured / **FAIL** for advanced availability |
| Agent, calibration and learning | Full statement expects substantive model behavior and bounded human-controlled agent operation. | No corresponding working adapter/loop or successful model call. | proposed / **not implemented** |

## Reproduce the baseline checks

Start a backend against disposable data before running the reset-based smoke test. For the ordinary local demo, use the README startup command and port 8000. For an isolated check, this command starts the current app with a database outside the repository:

```bash
.venv/bin/python -c 'import tempfile; from pathlib import Path; import uvicorn; from backend.api.main import create_app; temporary = tempfile.TemporaryDirectory(prefix="sentinal-evidence-"); uvicorn.run(create_app(database_path=Path(temporary.name) / "demo.db"), host="127.0.0.1", port=18080)'
```

In another terminal:

```bash
curl http://127.0.0.1:18080/health
curl http://127.0.0.1:18080/scenarios/A/slo
curl http://127.0.0.1:18080/scenarios/B/slo
curl http://127.0.0.1:18080/scenarios/C/slo
curl http://127.0.0.1:18080/scenarios/D/impact
curl http://127.0.0.1:18080/scenarios/E/impact
.venv/bin/python tests/smoke_recovery_api.py --base-url http://127.0.0.1:18080 --reset --reset-after
```

The temporary database above is discarded when that process ends. To reproduce restart persistence, supply a chosen temporary file path to `create_app(database_path=...)` and reuse that path in both processes. Ordinary demo persistence uses the configured SQLite path.

## Limitations and interpretation

- No source, tests, or policy fixes were made. In particular, the PIR failure is documented, not repaired.
- No cloud, live cluster, Collector, telemetry backend, Git PR, notification service, or model was exercised. Supplied traces/logs/metrics describe a mesh; they are not this workstation's live mesh.
- Request spans and HTTP metrics exist, but the action counter never increments outcomes; SLO/incident gauges need `/platform/status` refresh. Console traces do not establish distributed per-stage tracing.
- Historical `config/evidence.yaml` claims are not the source of these measurements. Its Python version and dependency-pinning description do not match this environment. Attribution `evidence_quality` is a heuristic label based on evidence kind.
- No fresh browser interaction, screenshot, latency benchmark, two-instance failover, polling-load bound, chaos run, AI-outage recovery, or fault-model evaluation was measured in this task.
- Baseline correction/abstention tests do not establish calibration against withheld advanced ground truth. No precision, recall, probability, or model-quality number is claimed.
- SQLite's immediate transactions serialize the concurrency test. This does not prove distributed execution, outbox delivery, or recovery after a separate worker dies.
- Ten skipped assertions are disclosed above. Warnings remain. The npm install's audit output is retained as command output, not a general security guarantee.
