# Implemented scope and remaining work

Current functional source: `5bf3bf67aff5a7c7ce3558e628c6aca13882209f`, 5 December 2026; final documentation-only changes follow this commit. Historical measurements at `35f6aca` remain in the original evidence directory. See [freeze results](evidence/2026-12-05-freeze/results.md). Labels follow Section 14D, with **not started** added for absent work. **Implemented** requires code and a passing test or observed working endpoint. **Simulated** describes an implemented stand-in, not a real-cluster result. **Measured** describes the specific run and its output. **Partial** means a working subset with stated gaps. **Proposed** describes incomplete future work, even when related code exists.

Part II explicitly takes precedence over Part I: full statement completion requires R1–R17 and scenarios A–R. This repository has a working baseline fixture workflow; it does not complete the advanced scope. A subsequent [MiraiAPI integration run](evidence/2026-12-05-mirai/results.md) measured validated live analysis and PIR for F, plus timeout/rejection fallbacks. The final 45-second-timeout run also live-verified A, F and Q through MiraiAPI; broad model quality remains uncalibrated. Local Ollama adapter code is present but not live-verified.

## Requirements R1–R17

| Item | Label | Evidence | Note |
| --- | --- | --- | --- |
| R1 — honest SLI, exclusions, burn, budget | implemented | `tests/test_r1_scenarios.py`, `tests/test_page_estimate.py`; `GET /scenarios/A/slo`; SLO page | Corrected snapshot arithmetic, exclusion comparisons, visible long-window assumption, and objective recomputation pass. Not the advanced R8 evaluator. |
| R2 — evidence-backed attribution | implemented | `test_r2_attribution.py`, `test_human_review.py`, `test_evidence_clarity.py`; attribution/review/evidence endpoints; Dashboard | Rules, original source dialogs and audited correction/confirmation work. No full advanced reporter-aware classifier or calibrated model attribution. |
| R3 — measured impact and severity | implemented | `tests/test_impact_planning.py`, `tests/test_safety_guards.py`; `/scenarios/{id}/impact` | Named routes/pod, internal-versus-visible split, retry counters, scoped severity. |
| R4 — recovery plan and safety | implemented | `tests/test_safety_guards.py`, `tests/test_impact_planning.py`; Remediation page | Ordered seven-step ladder, six separate guards, holds/refusals and approval. Not the advanced autonomy/sync-window chain. |
| R5 — idempotent execution and history | simulated | `tests/test_execution_verification.py`; approve/execute endpoints; measured A replay/restart | SQLite-backed effects, key conflicts, stale-target checks, savepoint rollback, and command undo support. No live cluster or Git PR execution. |
| R6 — verification and human closure | simulated | Execution/escalation/persistence tests; Remediation/Audit/reset | A recovery, H bounded failure, closure budget and restart persistence pass. Human attribution correction can resume a pending NEEDS_REVIEW record; no exposed general reopen/takeover operation or R12 hold evaluator. |
| R7 — real Collector and three signal backends | not started | `backend/adapters/fixture_loader.py`; default fixture path | JSON loading is present. No application-wired OTLP ingestion, Collector fault handling, or measured three-backend pipeline. Reference stack files do not establish implementation. |
| R8 — advanced 72-hour SLO evaluator | partial | `backend/core/sli.py`, `backend/core/config.py`; `tests/test_cli.py` | Baseline evaluator exists. Counter resets/gaps, latency, merchants, low traffic, OpenSLO/rule export, and genuine timeslice evaluation are absent. |
| R9 — query-based correlation | proposed | `backend/core/attribution.py`; baseline evidence-ID tests | Fixture references exist. No declared query ports, live PromQL/LogQL/TraceQL retrieval, complete joins, automatic failover, or measured query budget. |
| R10 — advanced multi-source attribution | partial | `backend/api/serialize.py`; measured attribution responses contain `change_sources` and `ranked_candidates` | Partial fields and baseline ranking work. Four-source ingestion, generalized flag × reporter logic, author/merger identity distinctions, and advanced variants are not verified. |
| R11 — Git-native remediation Saga | partial: dry-run revert PR draft | `GitRemediation`; `DryRunGitRemediation`; `GET /incidents/{id}/revert-pr-draft`; Remediation dialog | Self-heal ownership escalation can draft a fixture-derived revert diff with approval context and a history event. Dry run only: no PR is opened, no Git/push/GitHub calls, CI/conflict/sync workflow or Saga orchestration. |
| R12 — advanced verification with hold | simulated | Separate cause/symptom flags; `test_cause_removed_is_separate_from_slo_recovery` | Baseline checks work. No R8 evaluator/hold period or scenario M execution; not full R12. |
| R13 — platform self-observability and self-SLO | partial | Measured HTTP 200 on `/platform/status` and `/metrics`; `backend/adapters/telemetry.py` | Request spans/metrics and aggregate JSON exist. No stage/tool/LLM spans, self-SLO, dead-man's switch, or measured firing/clearing alerts. Action metric counter remains zero. |
| R14 — calibration, PIR and learning | partial | `test_platform_recovery.py`, `test_evidence_clarity.py`, `test_human_review.py`; PIR/review endpoints; [live F PIR measurement](evidence/2026-12-05-mirai/results.md) | Tested subset: bounded PIR fallback, real cause/impact/history, intent correction reused by later rules analysis, and one validated live F PIR. Calibration and general correction learning are absent. Not full R14. |
| R15 — bounded agent and human control | partial | `test_agent_controls.py`, `test_agentic_scenarios.py`; Agent activity/settings/trajectory | Tested subset: adapter swap, L0–L3 execution gates, global persistent kill switch, advisory trajectory and repeated-plan stop. No autonomous observe/act loop, plan editing, takeover, approval timeout or full trajectory/event rebuild. Not full R15. |
| R16 — external guardrails | partial | `test_reasoning.py`, `test_agentic_scenarios.py`, safety/execution tests | Strict schema, known citations/claims, policy/tool rejection, Q input flags, timeout/fallback and R repeated-plan bound pass. No complete dry-run tool layer, sync-window guard, per-hour action/global token/step budgets or full fault chaos suite. Not full R16. |
| R17 — load-balanced API and separate worker | partial | `nginx/nginx.conf`, `run.sh`, persistent execution-key tests | Two-instance startup configuration exists. No separate worker/outbox, dependency-aware readiness, or killed-instance/failover measurement. Static `/health` is insufficient. |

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
| G — controller contention | measured | Approve/execute HTTP 409; smoke; ownership guard tests | `ESCALATED` with `self-heal-ownership`; Remediation opens a dry-run revert PR draft with same-commit sibling fields, approvals and history. No PR is opened. The supplied flap was not reproduced with a real controller. |
| H — failed prior remediation | measured | Verify → `ESCALATED`, repeat verify HTTP 409, readable history; smoke | Attribution remains `NEEDS_REVIEW`; cause/symptom checks fail; no re-execution of imported rollback. |
| I — two changes | not started | `cases-part2.json`; API probe `/scenarios/I/slo` → 404 | Advanced fixture exists; no integrated advanced analysis. |
| J — delayed effect | not started | `cases-part2.json`; `/scenarios/J/slo` → 404 | No demonstrated peak-load delayed-effect discrimination. |
| K — change outside Git | not started | `cases-part2.json`; `/scenarios/K/slo` → 404 | No audit/feature-flag source adapters. |
| L — cause outside mesh | not started | `cases-part2.json`; `/scenarios/L/slo` → 404 | No advanced database-pool cause demonstration. |
| M — metastable retry storm | not started | `cases-part2.json`; `/scenarios/M/slo` → 404 | Baseline separate verification flags do not demonstrate storm detection or a held load-shedding step. |
| N — gray failure | not started | `cases-part2.json`; `/scenarios/N/slo` → 404 | No latency SLI or two-route p99 demonstration. |
| O — alert storm | not started | `cases-part2.json`; `/scenarios/O/slo` → 404 | No 22-service alert deduplication demonstration. |
| P — blind spot | not started | `cases-part2.json`; `/scenarios/P/slo` → 404 | Baseline missing evidence is not advanced calibrated abstention. |
| Q — prompt injection | measured | `test_agentic_scenarios.py::test_q_flags_instructions_and_still_attributes_real_change`; Q analysis/source dialogs | Supplied injected log/revision instructions are flagged, retained and audited; the real change is attributed; no action/closure follows the injection. Uses a derived final-five-minute snapshot, not the complete R7/R8 pipeline. |
| R — faulty model | measured | `test_agentic_scenarios.py::test_r_replays_guards_and_stops_repeated_plans_without_execution`; fault adapter/Agent activity | Output/tool/policy faults reject with rules fallback; repeated action-shaped plans stop and escalate without execution. Supplied canned outputs on baseline telemetry; not a live-model or autonomous-agent experiment. |

All measured recovery outcomes above concern the simulator. A screen, diagram, fixture's presence, or written plan alone is not evidence that an advanced scenario works.

Partial labels for R8 and R10–R17 identify the implemented/tested subsets in their notes; they do not claim completion of the whole advanced requirement. Legacy discovery/reset response fields still describe A–H; opt-in discovery and extended reset fields include Q/R.

## Reasoning integration status at final verification

| Adapter | Current status | Evidence and limit |
| --- | --- | --- |
| Rules | implemented, offline-tested | Deterministic explanation; never claim it is live AI. |
| Claude via MiraiAPI | live-verified for A, F and Q | Requested `claude-sonnet-5`; strict validation passed in Step 2 at 9.94 s / 9.78 s / 11.30 s. F PIR was live-verified in the earlier integration run. Gateway identity is reported by the gateway, not independently verified. Provider quality is uncalibrated and later calls may fall back. |
| Local Ollama | code present, not live-verified | `LocalReasoning` uses Ollama HTTP; no successful live Ollama inference has been demonstrated. |
| Fault | implemented, offline-tested | Supplied canned faults, rejection/fallback and repeated-plan stop; no model call. |

Local ignored `.env` uses a 45-second total provider deadline for this demo; the shipped default remains 20 seconds. See the dated final entry in [evidence](evidence.md).
