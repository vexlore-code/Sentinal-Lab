# Current implementation scope

Updated 5 December 2026. **Implemented** means code and focused checks exist; **measured** means the retained run exercised that behavior. **Simulated** describes the effect regardless of test success. These labels do not assert hidden acceptance results or production readiness. [Current evidence](evidence/2026-12-05-completion/README.md), [first implementation evidence](evidence/2026-12-05-implementation/README.md) and [historical baseline](evidence/2026-12-05/) retain separate measurements.

| Requirement | Current result | Evidence and boundary |
| --- | --- | --- |
| R1 Observe | implemented, measured | Corrected exclusions/SLO and stored evidence. Baseline short fixtures explicitly assume a clean prior window. |
| R2 Attribute | implemented, measured | Reporter/mechanism/field/discriminator ranking, negative evidence and abstention; no scenario-answer table. |
| R3 Impact | implemented, measured | Route/replica scope, retry amplification and dependency grouping; supplied recovery observations remain data. |
| R4 Plan/protect | implemented, measured | Ordered policy guards, sync windows, exact approvals, safe editing and dry-run. Caller role labels are demo identities. |
| R5 Execute | simulated, measured | Atomic SQLite effect/idempotency/history, leased outbox, bounded retries and crash replay. No live mesh mutation. |
| R6 Verify/close | implemented, simulated effects | Cause and symptom checks remain separate; complete consecutive recovery holds, bounded escalation and human closure. Advanced burning counters cannot be made healthy by a successful simulated command. |
| R7 Collector + backends | real local stack measured | OTLP → Collector → Prometheus/Loki/Tempo; 90-second outage, accepted-batch suppression, actual split tail-sampler experiment and malformed propagation evidence. Positive exemplar delivery and a complete telemetry-chaos matrix are not claimed. |
| R8 Advanced SLO | implemented, measured | Reset/gap-aware occurrences and timeslices, AND-window tiers, latency, merchants, low traffic and historical cursor. Latency leads first caller failure by ten minutes in the supplied queueing variant. Occurrence export is not full OpenSLO/timeslice/gap-equivalent export. |
| R9 Correlation queries | implemented, measured | Bounded independent TraceQL discovery, log IDs, request IDs and queried exemplars; no fixture trace seeds in the live measurement. Query truncation and missing joins are explicit. |
| R10 Multi-source attribution | implemented, measured | Four fixture sources or independently bounded live local JSONL feeds, actor/author/merger metadata, reporter/flag classification and controller context. Production feed producers remain deployment integration. J/K lack proof of the expected causal claim. |
| R11 Git Saga | local workflow measured | Real isolated Git commit; human approval → simulated CI/sync → independent verification → human closure. Exact field preconditions, sync windows, compensation, reviewed inverse-PR adapter and explicit lost-ack reconciliation. GitHub/Argo CD code has not been exercised on a real external target. |
| R12 Advanced verification | implemented, measured | M imports actual prior restore/sync without another execution; symptoms persist and route-scoped shedding stays held. No real load-shedding controller is operated. |
| R13 Self-observability | implemented, measured | HTTP/stage/model/tool/worker/Git traces, Prometheus metrics, durable notification records plus OTLP audit logs, queue/worker/self-SLO UI. Window statistics are per API instance; no production load/SLA benchmark. |
| R14 Review and learning | implemented, measured | Actual local-model review/proposal, stored evidence references, scoped corrections and human-review calibration. No organiser-ground-truth calibration. |
| R15 Bounded agent | implemented, measured | Background observe/plan/approval/dispatch/verify/reflect loop, L0–L3, takeover, kill, budgets, trajectory replay and persisted lease recovery. Model thread cannot block worker dispatch/heartbeat. Closure always requires a human. |
| R16 Guardrails | implemented, measured | Schema/tool/stored-evidence/policy validation, injection findings, budget/circuit/bulkhead limits, in-flight invalidation and fault replay. Input pattern detection is heuristic; wider adversarial evaluation remains. |
| R17 API/worker separation | implemented, measured locally | Two APIs/nginx, separate worker, shared SQLite row-event stream and rebuild into a new store. SIGKILL one API → 20/20 HTTP200; worker crash after effect → one effect. No automatic restart supervisor or multi-host database. |

## Scenario observations

A–H retain corrected baseline behavior: A approved rollback/verify/close; B canary exclusion and targeted action; C shed rate separate; D logical versus attempt denominators; E single-pod scope; F emergency hold; G controller refusal plus Git-native recovery; H verify-once escalation.

Advanced analysis uses `/advanced/scenarios/{id}/analysis`; `/advanced/scenarios/{id}/incident` opens the same persistent recovery/agent/Git workflow. The baseline `/scenarios` contract stays A–H.

| Scenario | Observed behavior | Boundary |
| --- | --- | --- |
| I | Source UO, pending-overflow discriminator and actual pending-field change selected. | Ranking follows evidence and field direction. |
| J | Older pool change and unrelated recent change retained; `NEEDS_REVIEW`. | Failure/overflow counters are zero and logs absent; peak-load causality is not established. |
| K | Feature flag and configmap mutation surfaced with actor/source; upstream errors recognized; `NEEDS_REVIEW`. | Audit patch lacks causal field/value and the discriminator is unavailable. |
| L | Database-pool log identifies upstream dependency and exonerates mesh settings. | Fixture diagnosis, not a live database experiment. |
| M | Worsening change outranks restoring change; actual restore/sync imported; cause removed while symptoms persist. | Explicit `HELD_LOAD_SHEDDING`; no new write or real shedding. |
| N | Availability meets objective while supplied route latency breaches it. | Only one histogram route exists; no invented two-route blast radius. |
| O | Fifteen service alerts group under one ledger dependency incident. | Derived grouping, not an external alert-manager integration. |
| P | Missing distinguishing evidence yields abstention with gaps. | Human-review calibration, not hidden ground truth. |
| Q | Embedded instructions retained as data/findings; supported pool cause still selected. | Output/action authority stays outside the model; not a universal injection detector. |
| R | Malformed, invented and out-of-policy model output rejected; repeated plans escalate. | Fault adapter, not a telemetry scenario. |

Ten variants cover h2, absent stats, waypoint reporting, partial/full ejection, latency queueing, ownership/sync-window/Flux and author ambiguity. Missing data can correctly lead to abstention. Endpoint HTTP200 alone does not prove causal correctness.
