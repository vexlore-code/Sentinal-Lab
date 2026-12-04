# Rules of Evidence — CHA-BAGAN OPS AI (Section 14D)

Every capability and test result below carries an explicit evidence label: **implemented**, **simulated**, **measured**, or **proposed**.

## Environment & Reproducibility
- **Runtime:** Python 3.13.16 (domain core: 100% stdlib), FastAPI 0.115.6, Uvicorn 0.34.0, Pytest 8.3.4, OpenTelemetry SDK 1.29.0, Node v24.4.1 (React + Vite + TypeScript UI)
- **Default Fixture Seed:** `20261203` (verified reproducible + multi-seed verified with `--seed 42`)
- **Configuration:** Externalized in `config/slo.yaml` and `config/agent.yaml` (zero secrets committed)
- **Persistence:** SQLite WAL (`data/cha_bagan_ops.db`) with Event Sourcing, CQRS projections, idempotency table, and transactional outbox

## Capability Evidence Matrix

| Requirement | Capability | Evidence Label | Verification / Test Reference |
|---|---|---|---|
| R1 | Honest edge SLI, 3 configurable exclusions + counterfactuals, 4-tier multi-window burn, dual request+metric path, live objective recompute | **implemented & measured** | `tests/test_scenarios_part1.py` (Scenarios A–D, objective 99.9%→99% recompute) |
| R2 | Mechanism attribution (`object`, `field`, `prev->cur`, `commit`, metric+log+trace evidence, ruled-out alternatives, decline when insufficient) | **implemented & measured** | `tests/test_scenarios_part1.py`, `tests/test_scenarios_part2.py` |
| R3 | Blast radius, retry amplification (Part I `3x` & §17 `11.1% / 1.08x`), severity strictly from impact/burn | **implemented & measured** | `tests/test_scenarios_part1.py` (Scenarios D, E) |
| R4 | Ordered recovery ladder + Chain of Responsibility Safety Gate (human recency, emergency, self-heal, sync window, idempotency, blast radius, autonomy) | **implemented & measured** | `tests/test_guards_and_guardrails.py`, `tests/test_scenarios_part1.py` (F, G) |
| R5 | Idempotent execution (replay check BEFORE state preconditions, 200 on replay + `action_replayed`), audit trail, distinct 409 codes | **implemented & measured** | `tests/test_lifecycle_replay_chaos.py` |
| R6 | End-to-end chain to verified closure, failed remediation escalation without loop (Scenario H), platform readable when monitored service is down | **implemented & measured** | `tests/test_scenarios_part1.py` (H), `tests/test_lifecycle_replay_chaos.py` |
| R7 | OTel Collector telemetry pipeline configs + pipeline fault detection (broken traceparent, split tail sampler, missing stats, outage failover) | **implemented & simulated** | `stack/otel-collector.yaml`, `stack/faults/`, `tests/test_lifecycle_replay_chaos.py` |
| R8 | 72h 1-min counter evaluator: 4 tiers, counter resets, scrape gaps (`NoDataScrapeGap`), latency histogram p99 queueing, merchant `M-1007`, low-traffic `/v1/payments/payout`, Occurrences vs Timeslices, OpenSLO & Prometheus rule export | **implemented & measured** | `tests/test_scenarios_part2.py` (I–Q, `latency-queueing`) |
| R9 | Query-backed correlation (PromQL/LogQL/TraceQL), semconv normalization (`http.status_code` -> `http.response.status_code`), label mismatch normalization, orphan CLIENT span evidence | **implemented & measured** | `src/domain/correlate.py`, `tests/test_scenarios_part2.py` |
| R10 | `response_flags x reporter` classification, 4-source change ingestion, mechanism-over-recency ranking, all 6 R10 variants (`stats-missing`, `http2`, `ambient-waypoint`, `outlier-partial`, `outlier-full`, `authorship-ambiguity`) | **implemented & measured** | `tests/test_scenarios_part2.py` |
| R11 | GitOps-native Remediation Saga with compensations, revert-conflict field-level PR, deny sync window recognition, Flux 10m drift prediction | **implemented & simulated** | `src/domain/saga.py`, `src/adapters/remediation.py`, `tests/test_scenarios_part2.py` |
| R12 | Separate `cause_removed` vs `symptom_resolved` verification with hold period, Scenario M metastable storm detection + held load shedding | **implemented & measured** | `tests/test_scenarios_part2.py` (M) |
| R13 | Platform own OTel traces/spans, own SLO & latency, dead-man's switch, 3 Section 14B alerts (firing/clearing), labelled degraded mode | **implemented & measured** | `src/adapters/meta_telemetry.py`, `/meta/telemetry`, `/metrics` |
| R14 | Calibration scorecard, Markdown Post-Incident Review generator, Operator Corrections visibly applied to subsequent runs | **implemented & measured** | `src/domain/learning.py`, `tests/test_scenarios_part2.py` |
| R15 | Bounded agent loop with typed tools, L0–L3 autonomy, Kill Switch (drops to L0 within 1 step), trajectory replay, plan editing, approval timeout -> escalate | **implemented & measured** | `src/domain/pipeline.py`, `tests/test_scenarios_part2.py` |
| R16 | All 5 code-enforced guardrails outside the model (Input, Tool, Output, Policy, Budget) verified on Scenario Q (prompt injection) and Scenario R (`llm-faults.json`) | **implemented & measured** | `src/domain/guardrails.py`, `tests/test_guards_and_guardrails.py`, `tests/test_scenarios_part2.py` |
| R17 | 2 API instances behind Nginx LB (`stack/lb/nginx.conf`), standalone Outbox Worker, shared SQLite WAL idempotency & chaos test | **implemented & measured** | `scripts/run_ha.sh`, `src/worker/runner.py`, `tests/test_lifecycle_replay_chaos.py` |
| Sec 19 | Hexagonal Architecture AST boundary check, all 10 design patterns, 5 ADRs, C4 diagrams, live adapter swap | **implemented & measured** | `tests/test_architecture.py`, `tests/test_ports_contracts.py`, `docs/adr/` |

## Honest Limitations
1. **Cluster & GitOps mutations are simulated (`simulated`):** Per Section 3 ("Out of scope"), no real Kubernetes cluster, Istio control plane, or remote GitHub PR is mutated; `GitPullRequestRemediationAdapter` and `SimulatedClusterRemediationAdapter` model the exact Saga/compensation lifecycle locally.
2. **Live LLM & OTel stack are optional external local processes:** When Ollama or the Docker Compose OTel stack (`stack/docker-compose.yml`) is not running, circuit breakers automatically fail over to `RulesReasoningAdapter` and `FixtureMetricsAdapter` in clearly labelled degraded/fixture mode.
3. **Static UI snapshot mode:** When `dist/index.html` is opened purely as static files without the FastAPI server running, the UI operates on real pre-generated snapshots produced by the Python engine (`scripts/seed_demo.py`) with full client-side interactive SLO/guardrail/lifecycle simulation; when served by FastAPI (`uvicorn src.api.app:app`), every action persists live to SQLite WAL.
