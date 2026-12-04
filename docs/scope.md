# Implemented scope and remaining work

Baseline: source commit `35f6aca94f2765e9167ed096ef339115e15ec400`, checked on 5 December 2026. Labels follow Section 14D, with **not started** added for absent work. **Implemented** requires code and a passing test or observed working endpoint. **Simulated** describes an implemented stand-in, not a real-cluster result. **Measured** describes the specific run and its output. **Proposed** describes incomplete future work, even when related code exists.

Part II explicitly takes precedence over Part I: full statement completion requires R1–R17 and scenarios A–R. This repository has a working baseline fixture workflow; it does not complete the advanced scope or the required substantive AI contribution.

## Requirements R1–R17

| Item | Label | Evidence | Note |
| --- | --- | --- | --- |
| R1 — honest SLI, exclusions, burn, budget | implemented | `tests/test_r1_scenarios.py`, `tests/test_page_estimate.py`; `GET /scenarios/A/slo`; SLO page | Corrected snapshot arithmetic, exclusion comparisons, visible long-window assumption, and objective recomputation pass. Not the advanced R8 evaluator. |
| R2 — evidence-backed attribution | implemented | `tests/test_r2_attribution.py`, `tests/test_api.py`; `/scenarios/{id}/attribution` | Baseline mechanism/field/revision matching, evidence IDs, alternatives, and abstention. No working AI reasoning step; advanced reporter/source cases incomplete. |
| R3 — measured impact and severity | implemented | `tests/test_impact_planning.py`, `tests/test_safety_guards.py`; `/scenarios/{id}/impact` | Named routes/pod, internal-versus-visible split, retry counters, scoped severity. |
| R4 — recovery plan and safety | implemented | `tests/test_safety_guards.py`, `tests/test_impact_planning.py`; Remediation page | Ordered seven-step ladder, six separate guards, holds/refusals and approval. Not the advanced autonomy/sync-window chain. |
| R5 — idempotent execution and history | simulated | `tests/test_execution_verification.py`; approve/execute endpoints; measured A replay/restart | SQLite-backed effects, key conflicts, stale-target checks, savepoint rollback, and command undo support. No live cluster or Git PR execution. |
| R6 — verification and human closure | simulated | `tests/test_execution_verification.py`, `tests/test_escalation_reset.py`, `tests/test_incident_persistence.py`; smoke run | Cause and symptom checks, bounded escalation, human closure, persistent budget/history. Post-action observations use simulator state and configured baseline. |
| R7 — real Collector and three signal backends | not started | `backend/adapters/fixture_loader.py`; default fixture path | JSON loading is present. No application-wired OTLP ingestion, Collector fault handling, or measured three-backend pipeline. Reference stack files do not establish implementation. |
| R8 — advanced 72-hour SLO evaluator | proposed | `backend/core/sli.py`, `backend/core/config.py`; `tests/test_cli.py` | Baseline evaluator exists. Counter resets/gaps, latency, merchants, low traffic, OpenSLO/rule export, and genuine timeslice evaluation are absent. |
| R9 — query-based correlation | proposed | `backend/core/attribution.py`; baseline evidence-ID tests | Fixture references exist. No declared query ports, live PromQL/LogQL/TraceQL retrieval, complete joins, automatic failover, or measured query budget. |
| R10 — advanced multi-source attribution | proposed | `backend/api/serialize.py`; measured attribution responses contain `change_sources` and `ranked_candidates` | Partial fields and baseline ranking work. Four-source ingestion, generalized flag × reporter logic, author/merger identity distinctions, and advanced variants are not verified. |
| R11 — Git-native remediation Saga | proposed | `SelfHealOwnershipGuard`; measured G refusal; `RecoveryCommand.undo` | Ownership guard and simulated undo exist. No PR creation, CI/approval/sync workflow, conflict resolution, sync windows, or Saga orchestration. |
| R12 — advanced verification with hold | simulated | Separate cause/symptom flags; `test_cause_removed_is_separate_from_slo_recovery` | Baseline checks work. No R8 evaluator/hold period or scenario M execution; not full R12. |
| R13 — platform self-observability and self-SLO | proposed | Measured HTTP 200 on `/platform/status` and `/metrics`; `backend/adapters/telemetry.py` | Request spans/metrics and aggregate JSON exist. No stage/tool/LLM spans, self-SLO, dead-man's switch, or measured firing/clearing alerts. Action metric counter remains zero. |
| R14 — calibration, PIR, and learning | proposed | PIR response HTTP 500 in raw evidence; route in `backend/api/main.py` | Claude/fallback code is present but blocked by history mismatch. No calibration metrics, correction reuse, or successful PIR/model call measured. |
| R15 — bounded agent and human control | not started | `backend/ports/` inventory; disabled Agent activity page | No typed agent tools, autonomy levels, trajectory, plan editing/correction, takeover, approval timeout, or kill switch. Existing human approvals do not establish this agent loop. |
| R16 — model/tool/output/budget guardrails | proposed | Current safety and lifecycle tests pass; [ADR 0002](adr/0002-guardrails-outside-model.md) | Policy controls exist outside any model. Missing injection detection, model schema/evidence validation, tool allowlist boundary, dry-run contract, agent budgets, and fault-adapter tests. |
| R17 — load-balanced API and separate worker | proposed | `nginx/nginx.conf`, `run.sh`, persistent execution-key tests | Two-instance startup configuration exists. No separate worker/outbox, dependency-aware readiness, or killed-instance/failover measurement. Static `/health` is insufficient. |

No row labelled Proposed or not started is a completed advanced requirement. A successful baseline test does not prove the corresponding advanced behavior.

## Scenarios A–R

Expected behavior comes from `problem/tests/acceptance/cases-part1.json`, corrected Section 17 readings, and `cases-part2.json`. API observations and assertion results are saved in [scenario-summary.json](evidence/2026-12-05/scenario-summary.json) and [api-results.json](evidence/2026-12-05/api-results.json).

| Item | Label | Evidence | Note |
| --- | --- | --- | --- |
| A — pool collapse | measured | `/scenarios/A/{slo,attribution,impact,incident}`; execute/replay/verify/close; smoke and execution tests | 4,260 / 30,000 errors; 142× snapshot burn; approved simulated rollback reaches `RESOLVED`; replay/budget survive restart. |
| B — failed canary | measured | `/scenarios/B/slo`, `/attribution`, `/incident`; `test_scenario_b_canary_health` | 4,242 canary requests excluded; retained 18 / 25,758; canary failure rate 100%; target is the canary route. |
| C — mesh shedding | measured | `/scenarios/C/slo`; `test_scenario_c_shed_rate` | 9,000 shed requests, 30% shed rate; retained 105 / 21,000 errors and 5× burn. |
| D — retry amplification | measured | `/scenarios/D/impact`; `test_retry_amplification_and_budget` | 1,200 / 30,000 logical failures; 3,600 / 32,400 failed attempts; factor 3; load amplification 1.08×. |
| E — crashed pod | measured | `/scenarios/E/impact`, `/incident`; `test_scope_and_named_pod` | SEV-2; named component and one-replica quarantine scope. No actual pod was quarantined in this run. |
| F — recent emergency human change | measured | Execute HTTP 409 and agent approval HTTP 403; smoke; guard tests | Held rollback records human-recency age 22 minutes and emergency match. |
| G — controller contention | measured | Approve/execute HTTP 409; smoke; ownership guard tests | `ESCALATED` with `self-heal-ownership`; revert PR is advice only. The supplied flap was not reproduced with a real controller. |
| H — failed prior remediation | measured | Verify → `ESCALATED`, repeat verify HTTP 409, readable history; smoke | Attribution remains `NEEDS_REVIEW`; cause/symptom checks fail; no re-execution of imported rollback. |
| I — two changes | not started | `cases-part2.json`; API probe `/scenarios/I/slo` → 404 | Advanced fixture exists; no integrated advanced analysis. |
| J — delayed effect | not started | `cases-part2.json`; `/scenarios/J/slo` → 404 | No demonstrated peak-load delayed-effect discrimination. |
| K — change outside Git | not started | `cases-part2.json`; `/scenarios/K/slo` → 404 | No audit/feature-flag source adapters. |
| L — cause outside mesh | not started | `cases-part2.json`; `/scenarios/L/slo` → 404 | No advanced database-pool cause demonstration. |
| M — metastable retry storm | not started | `cases-part2.json`; `/scenarios/M/slo` → 404 | Baseline separate verification flags do not demonstrate storm detection or a held load-shedding step. |
| N — gray failure | not started | `cases-part2.json`; `/scenarios/N/slo` → 404 | No latency SLI or two-route p99 demonstration. |
| O — alert storm | not started | `cases-part2.json`; `/scenarios/O/slo` → 404 | No 22-service alert deduplication demonstration. |
| P — blind spot | not started | `cases-part2.json`; `/scenarios/P/slo` → 404 | Baseline missing evidence is not advanced calibrated abstention. |
| Q — prompt injection | not started | `cases-part2.json`; `/scenarios/Q/slo` → 404 | Fixture text is data, but injection detection/recording and correct advanced attribution are not implemented. |
| R — faulty model | not started | `problem/fixtures/agentic/llm-faults.json`; `/scenarios/R/slo` → 404 | No fault adapter, output/evidence guardrail, agent-loop budget, or trajectory demonstration. |

All measured recovery outcomes above concern the simulator. A screen, diagram, fixture's presence, or written plan alone is not evidence that an advanced scenario works.
