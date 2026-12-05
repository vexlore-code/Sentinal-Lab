# Current architecture

The full local runtime separates API replicas, worker dispatch, bounded reasoning, observations and human authority. Cluster effects are simulated. Collector, Prometheus, Loki, Tempo, local Git commits and configured model calls are real. [Scope](scope.md) and [completion evidence](evidence/2026-12-05-completion/README.md) state the measured boundaries.

![Current project architecture](architecture/project-architecture.svg)

The [PNG](architecture/project-architecture.png) and [editable Excalidraw](architecture/project-architecture.excalidraw) come from `python docs/architecture/render_architecture.py`. They describe implemented calls, not deployment proof.

## C4 context

```mermaid
C4Context
    title Sentinal-Lab - incident commander context
    Person(operator, "On-call operator", "Inspects, corrects and approves exact actions")
    Person(commander, "Incident commander", "Takes over, stops automation and closes verified incidents")
    System(app, "CHA-BAGAN OPS AI", "SLO, attribution, guarded recovery, audit and bounded agent")
    System_Ext(signals, "Local observability stack", "Collector, Prometheus, Loki and Tempo")
    System_Ext(inputs, "Observed inputs", "Corrected/advanced fixtures and four local change feeds")
    System_Ext(model, "Reasoning provider", "Configured Claude or Ollama; rules/fault alternatives")
    System_Ext(git, "Desired-state repository", "Isolated local Git demo or configured GitHub/Argo CD")
    Rel(operator, app, "Investigates and records human decisions", "Browser / HTTP")
    Rel(commander, app, "Controls autonomy and closure", "Browser / HTTP")
    Rel(app, inputs, "Reads measurements and untrusted change evidence")
    Rel(app, signals, "Replays OTLP, emits platform signals and queries evidence")
    Rel(app, model, "Requests bounded proposals and reviews")
    Rel(app, git, "Prepares reviewed field-level changes and checks sync")
```

Demo identities are caller-supplied role labels. No production identity provider is claimed. Fixture text, model responses, PR text, logs and span attributes cannot authorize a write.

## C4 container view

```mermaid
C4Container
    title Sentinal-Lab - local runtime containers
    Person(operator, "Operator", "Browser and recorded demo identity")
    Container_Boundary(runtime, "Sentinal-Lab") {
        Container(ui, "React / Vite", "Node, port 5173", "UI, source selection, Git/agent checkpoints; /api proxy")
        Container(lb, "nginx", "Port 8000", "Passive upstream failure detection and retry")
        Container(api1, "API replica 1", "FastAPI, port 8001", "Validation, composition and commands")
        Container(api2, "API replica 2", "FastAPI, port 8002", "Same shared command/query store")
        Container(worker, "Worker", "Separate Python process", "Leased jobs, notifications, independent bounded agent thread")
        ContainerDb(db, "Shared SQLite", "Local file", "Projections, raw evidence, event stream, keys, outboxes and trajectories")
        Container(policy, "Policy and inputs", "YAML / JSON / JSONL", "Objectives, rules, budgets, telemetry, four change sources")
    }
    Container_Ext(collector, "OpenTelemetry Collector", "OTLP HTTP 14318", "Receivers, normalization, sampling and exporters")
    Container_Ext(prom, "Prometheus", "Port 19090", "Counters and exemplar queries")
    Container_Ext(loki, "Loki", "Port 13100", "Scenario-scoped logs and structured metadata")
    Container_Ext(tempo, "Tempo", "Port 13200", "TraceQL discovery and trace retrieval")
    Container_Ext(model, "Model", "Claude / Ollama", "Bounded SDK/HTTP adapter")
    Container_Ext(git, "Git / controller", "Local demo or configured external services", "Human-reviewed Saga")
    Rel(operator, ui, "Uses")
    Rel(ui, lb, "Forwards /api after stripping prefix", "HTTP")
    Rel(lb, api1, "Balances", "HTTP")
    Rel(lb, api2, "Balances", "HTTP")
    Rel(api1, db, "Reads / commits")
    Rel(api2, db, "Reads / commits")
    Rel(worker, db, "Claims / applies / acknowledges")
    Rel(api1, policy, "Loads configured adapters and rules")
    Rel(worker, policy, "Uses same recovery/observation policy")
    Rel(worker, model, "Requests bounded proposals")
    Rel(api1, model, "Requests manual proposals / PIR")
    Rel(api1, git, "Runs human-reviewed Git phases")
    Rel(api1, collector, "Emits signals / OTLP replay")
    Rel(worker, collector, "Emits tool/model/stage traces and audit logs")
    Rel(collector, prom, "Exports metrics")
    Rel(collector, loki, "Exports logs")
    Rel(collector, tempo, "Exports traces")
    Rel(api1, prom, "Queries scoped counters / exemplars")
    Rel(api1, loki, "Queries LogQL")
    Rel(api1, tempo, "Discovers and retrieves traces")
```

Replica 2 uses the same adapters as replica 1; repeated relationships are omitted for readability. The worker's model thread cannot block the dispatcher heartbeat or independent action queue. `--single` is an explicit reduced development profile; `--full` requires nginx and starts two replicas plus the real signal stack and isolated local Git demo.

## Domain and port inventory

| Boundary | Actual implementation |
| --- | --- |
| MetricsQuery / LogQuery / TraceQuery | Fixture telemetry and live PromQL / LogQL / TraceQL adapters. Query/result limits, timeout, per-backend circuit/bulkhead, label escaping and explicit missing joins. |
| ChangeEvent | Four fixture sources or independently read local JSONL feeds; malformed/missing feeds remain visible. |
| Reasoning | Rules, Claude SDK, Ollama HTTP and raw supplied-fault adapters. Circuit/concurrency fallback wrapper outside core. |
| AgentReadTools | Incident-scoped baseline/advanced observations, bounded records/counter points and saved tool results. |
| AuditStore / UnitOfWork | SQLite transaction/savepoint, stored evidence, append-only projection event stream and deterministic rebuild. |
| Remediation | Simulated-cluster apply/undo/observe and field-level Git PR adapter; observation-aware verification for advanced incidents. |
| Clock | UTC clock for audit and budgets; fixture decision time remains separate from runtime time. |
| Notification | Durable local notification outbox and stable-ID inbox; best-effort OTel audit-log export. |
| IncidentCommand | IncidentService with state transitions; API and worker share the same execution boundary. |

Domain code imports no framework, database, HTTP, model SDK or telemetry client. `tests/test_backend_architecture.py` enforces the dependency boundary. Typed domain models/protocols carry inputs; schema/evidence/policy checks validate model-to-tool boundaries. Instrumentation wrappers remain in adapters.

## Commit, crash and replay

SQLite triggers record committed projection changes in the same transaction/savepoint as effects, keys, jobs, notifications and trajectories. Rolled-back changes produce no stream event. Existing records are imported once when the stream is first installed. Unchanged projection updates produce no extra row event.

`python -m backend.audit --database-path SOURCE --output NEW_DATABASE` reduces the stream into a new database. It refuses to overwrite an existing destination. Rebuild restores state and history; it does not replay external commands. Individual trajectory replay is read-only as well.

The worker claims a lease and dispatches the original key. If it dies after effect commit but before acknowledgement, its replacement returns the existing effect and completes the job. Policy refusals stop; transient errors use a configured attempt budget. Notification records are deduplicated by stable event ID. OTLP transport itself is not an exactly-once messaging service.

## Agent and Git workflow

The persistent agent loop reads scoped tools, requests a validated model proposal, pauses for human approval, dispatches through the outbox, waits for its result, and verifies/reflects. L0 reads; L1 suggests; L2 requires exact approval; L3 still obeys the configured safety chain. Kill/takeover invalidates in-flight results and is checked again before effect/verification. Human closure remains separate.

The safety chain is human-recency → emergency → ownership → sync window → idempotency → blast radius → autonomy → approval. Every finding names its guard. A deny window prevents sync without falsely claiming the owner will immediately fight an out-of-band change. Flux interval/regression evidence remains explicit.

The Git Saga prepares a scoped diff, records human approval, checks CI, confirms controller sync and independently verifies recovery. Local mode uses real isolated commits with simulated CI/sync/cluster projection. Unknown remote outcomes remain reserved; named human reconciliation rechecks existing artifacts/proofs instead of blindly creating another change. Stale phase results cannot overwrite a newer reviewed phase. A merged GitHub change gets a separate compensating draft PR, requiring review/CI/sync rather than an immediate hidden revert.

Five decisions are recorded in [ADRs 0001–0005](adr/0001-gitops-ownership.md). [Implementation](implementation.md) gives commands and [scope](scope.md) identifies data and deployment limits.
