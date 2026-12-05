# Architecture

This document describes functional source commit `5bf3bf67aff5a7c7ce3558e628c6aca13882209f`, 5 December 2026. The old `35f6aca` measurements are historical; current evidence is in `docs/evidence/2026-12-05-freeze/`. Documentation commits do not change the application. Solid relationships below describe implemented paths. **Planned** means unbuilt/unwired. Optional providers are separately labelled live-verified or code present/not live-verified; optional alone does not imply verification.

## C4 context: people and external systems

```mermaid
C4Context
    title Sentinal-Lab - current system context
    Person(oncall, "On-call engineer", "Investigates and approves bounded recovery")
    System(app, "CHA-BAGAN OPS AI", "Corrected fixtures, advisory AI, simulated recovery and dry-run Git PR drafts")
    System_Ext(pack, "Problem pack", "Corrected A-H; Q derived snapshot; R supplied fault replay")
    System_Ext(git, "Local Git history", "Read-only config change history")
    System_Ext(model, "Anthropic-compatible provider", "MiraiAPI live-verified for A/F/Q; requested claude-sonnet-5")
    System_Ext(ollama, "Local Ollama - not live-verified", "Adapter code present; no successful local inference measured")
    System_Ext(monitor, "Prometheus / Grafana - optional", "Provisioning exists; external running stack not measured")
    System_Ext(github, "Live Git PR service - planned", "No real PR opening, CI or controller-sync integration")
    Rel(oncall, app, "Inspects evidence; approves, executes, verifies and closes", "Browser")
    Rel(app, pack, "Reads supplied evidence", "Local JSON")
    Rel(app, git, "Reads config history", "git log; separate from draft adapter")
    Rel(app, model, "Bounded advisory Messages requests; validated output or fallback", "HTTPS")
    Rel(app, ollama, "Optional configured adapter; not live-verified", "HTTP")
    Rel(monitor, app, "Optional scraping", "HTTP /metrics")
```

The demo operator supplies the approver identity too. There is no identity provider or enforced separation of duties. Kolapata Pay's live mesh is represented by supplied data, not connected as a production system. The final browser run live-verified MiraiAPI analysis for A/F/Q; the earlier F PIR also passed. Availability/quality is not guaranteed by these samples. Ollama remains code present, not live-verified. The model has no remediation capability.

## C4 containers: runtime and storage

```mermaid
C4Container
    title Containers and in-process ports/adapters - current implementation
    Person(operator, "Operator", "Caller-labelled demo identity; protected actions require approval")
    Container_Boundary(project, "Local project") {
        Container(ui, "React frontend", "JavaScript / Tailwind, browser", "Dashboard, Remediation, Audit, Agent activity and dry-run PR dialog")
        Container(vite, "Vite", "Node.js, port 5173", "Development frontend and /api proxy")
        Container(api, "FastAPI API", "Python / Uvicorn, 127.0.0.1:8000", "Routes compose pure domain, ports and adapters in one process")
        Container_Boundary(modules, "API process internals - Python modules, not independently deployed containers") {
            Container(core, "Domain core", "Pure Python", "SLI, attribution, impact, safety, lifecycle, command and draft eligibility")
            Container(reason, "Reasoning port", "Pure protocol", "Bounded advisory analysis and PIR")
            Container(rules, "RulesReasoning", "Offline adapter", "Deterministic explanation and fallback")
            Container(claude, "ClaudeReasoning", "Async Anthropic SDK adapter", "Optional ANTHROPIC_BASE_URL; MiraiAPI or official default")
            Container(local, "LocalReasoning", "Ollama HTTP adapter", "Code present, not live-verified")
            Container(fault, "FaultReasoning", "Fixture adapter", "Supplied unsafe/malformed outputs; no model request")
            Container(gitport, "GitRemediation port", "Pure protocol", "Draft-only recovery proposal")
            Container(draft, "DryRunGitRemediation", "Local adapter", "Fixture field diff, title/body/approvals; no Git, push or GitHub")
            Container(fixture, "FixtureRepository port / adapters", "FixtureScenarioRepository + DemoFixtureRepository", "Corrected A-H; Q snapshot and R fault overlay")
            Container(store, "AuditStore / IncidentUnitOfWork ports", "SQLiteStore / SQLiteTransaction adapters", "Atomic incidents, history, keys, analyses, settings and simulated values")
            Container(sim, "Remediation port", "SimulatedCluster adapter", "Apply / undo / observe using the SQLite transaction")
            Container(clock, "Clock port", "SystemClock adapter", "UTC audit time")
            Container(configload, "Configuration adapters", "YAML loaders + python-dotenv", "SLO, attribution, recovery/evidence config; backend-only ignored .env")
        }
        ContainerDb(db, "Demo store", "SQLite", "backend/data/demo.db")
        ContainerDb(files, "Fixtures and config", "JSON / YAML / ignored .env", "No credential is sent to the frontend or included in docs")
        Container(console, "Request telemetry", "Prometheus registry / OTel console", "Process-local request metrics and spans; partial R13")
    }
    Container_Ext(provider, "Anthropic-compatible gateway", "HTTPS Messages", "MiraiAPI A/F/Q live-verified; upstream identity not independently verified")
    Container_Ext(ollama, "Ollama", "Optional local HTTP server", "Not live-verified")
    Container_Ext(planned, "Planned components", "Not wired", "Collector, MetricsQuery/LogQuery/TraceQuery, separate worker/outbox and live Git PR adapter")
    Rel(operator, ui, "Uses")
    Rel(ui, vite, "Requests /api JSON")
    Rel(vite, api, "Strips /api", "HTTP")
    Rel(api, core, "Orchestrates")
    Rel(api, reason, "ReasoningRuntime: deadline, validation, fallback, persistence")
    Rel(reason, rules, "Selects")
    Rel(reason, claude, "Selects")
    Rel(reason, local, "Selects")
    Rel(reason, fault, "Selects")
    Rel(claude, provider, "Messages; default official URL if no base override", "HTTPS")
    Rel(local, ollama, "Optional /api/chat; not live-verified", "HTTP")
    Rel(core, gitport, "Drafts only for ownership-refused escalation")
    Rel(gitport, draft, "Builds local proposal")
    Rel(api, fixture, "Loads data")
    Rel(fixture, files, "Reads")
    Rel(api, configload, "Loads at startup / analysis")
    Rel(configload, files, "Reads; never exposes secrets")
    Rel(core, store, "Transactions and history")
    Rel(store, db, "sqlite3")
    Rel(core, sim, "Simulated recovery / verification")
    Rel(sim, store, "Uses same transaction")
    Rel(core, clock, "Reads time")
    Rel(api, console, "Exports request metrics and spans")
```

The nested port/adapter boxes are implementation details inside the API process, not separately deployed C4 containers or services. `core`, ports, and adapters are Python modules. The C4 view includes those names to expose the requested implementation boundary. The SQLite file defaults to `backend/data/demo.db`. The simulated cluster uses a table in that same database, not a separate cluster service.

Manual startup runs one Uvicorn instance on 8000. If nginx is installed, `run.sh` instead starts Uvicorn on 8001/8002 and `nginx/nginx.conf` forwards port 8000 to them. Both use the same database file. No separate worker, transactional outbox, dependency-aware readiness route, or measured mid-incident failover is present. `/health` returns a static status.

## In-process components and adapters

```mermaid
flowchart TB
    API["FastAPI routes and serialization"]
    CLI["CLI entry point"]
    SA["scenario_analysis.analyze"]
    subgraph CORE["Domain core - framework-independent Python"]
        R1["sli / exclusions / rollout: R1"]
        R2["attribution: R2"]
        R3["impact: R3"]
        IS["IncidentService: command orchestration"]
        PLAN["planning / safety: R4"]
        CMD["RecoveryCommand: R5"]
        STATE["lifecycle / verification / closure: R6"]
    end
    FIX["FixtureScenarioRepository"]
    YAML["config_loader / attribution_loader / recovery_loader"]
    SQLITE["SQLiteStore / SQLiteTransaction"]
    SIM["SimulatedCluster: apply, undo, observe"]
    CLOCK["SystemClock: UTC"]
    GIT["gitops_adapter.config_change_events"]
    TEL["telemetry: registry and console tracer"]
    REASON["Reasoning port: backend/core/ports/reasoning.py"]
    RUN["ReasoningRuntime: bounds, validation, persistence"]
    RAD["Rules / Claude SDK with optional MiraiAPI / local Ollama / fault adapters"]
    GPORT["GitRemediation pure port"]
    GDRAFT["DryRunGitRemediation: fixture-projected proposal; no GitHub call"]
    API --> SA
    API --> IS
    CLI --> R1
    CLI --> R2
    SA --> R1
    SA --> R2
    SA --> R3
    API --> FIX
    API --> YAML
    CLI --> FIX
    CLI --> YAML
    IS --> PLAN
    IS --> CMD
    IS --> STATE
    IS -->|AuditStore / IncidentUnitOfWork| SQLITE
    CMD -->|Remediation| SIM
    IS -->|observe for verification| SIM
    IS -->|Clock| CLOCK
    SIM -->|same transaction| SQLITE
    API --> GIT
    API --> TEL
    API --> RUN
    RUN --> REASON
    REASON --> RAD
    IS --> GPORT
    GPORT --> GDRAFT
    RUN --> SQLITE
    R2 -->|authoritative claims and cited records| RUN
```

Arrows express calls or collaboration, not imports into the core. The core receives loaded fixtures/configuration and collaborator objects. It does not import fixture/YAML/SQLite adapters. Protocols are structural contracts; several collaborators are accepted without explicit type annotations.

### Protocols actually defined

| Port | Declared in | Actual implementation |
| --- | --- | --- |
| `FixtureRepository` | `backend/ports/fixtures.py` | `FixtureScenarioRepository` in `fixture_loader.py`, wrapped by `DemoFixtureRepository` for opt-in Q/R |
| `AuditStore` | `backend/ports/incident.py` | `SQLiteStore` in `sqlite_store.py` |
| `IncidentUnitOfWork` | `backend/ports/incident.py` | `SQLiteTransaction`, including savepoints, execution keys, audit, and simulated field operations |
| `Remediation` | `backend/ports/incident.py` | `SimulatedCluster` in `simulated_cluster.py` |
| `Clock` | `backend/ports/incident.py` | `SystemClock` in `clock.py` |
| `Reasoning` | `backend/core/ports/reasoning.py` | RulesReasoning, ClaudeReasoning (SDK, optional MiraiAPI), LocalReasoning (not live-verified), FaultReasoning |
| `GitRemediation` | `backend/core/ports/git_remediation.py` | DryRunGitRemediation; local proposal only |

### Adapter modules actually present

| File under `backend/adapters/` | Responsibility |
| --- | --- |
| `fixture_loader.py` | Decode corrected fixture JSON into domain data. |
| `config_loader.py` | Parse SLO YAML into `SLOConfig`. |
| `attribution_loader.py` | Parse attribution YAML into `AttributionConfig`. |
| `recovery_loader.py` | Parse recovery YAML into `RecoveryConfig`. |
| `scenario_analysis.py` | Compose SLI, attribution, impact, and optional proposal functions. |
| `sqlite_store.py` | Persistent projections, append-only normal-operation history, transactions, execution keys, and simulated values. |
| `simulated_cluster.py` | Seed fields, check targets, apply/undo simulated changes, and derive simulated post-action observations. |
| `clock.py` | Supply current UTC timestamps for audit records. |
| `gitops_adapter.py` | Read configuration Git history; no PR creation or controller integration. |
| `telemetry.py` | Create Prometheus metrics and an OpenTelemetry console tracer. |
| `reasoning_input.py` | Size-bounded, quoted source bundle and input digest. |
| `reasoning_validation.py` | Strict schema, evidence, structured claims and policy/tool output checks. |
| `reasoning_runtime.py` | Async timeout/retries, parallel limit, circuit breaker, settings, cache, trajectory and fallback. |
| `rules_reasoning.py` | Offline explanation and PIR. |
| `provider_reasoning.py` | Claude SDK, optional base URL, local Ollama and supplied fault adapters. |
| `demo_scenarios.py` | Opt-in Q snapshot and R overlay; not a full telemetry ingester. |
| `dry_run_git_remediation.py` | Configured-branch, fixture-projected revert diff and PR metadata; never opens a PR. |

The required Section 19 ports `MetricsQuery`, `LogQuery`, `TraceQuery`, `ChangeEvent`, `Notification`, and `IncidentCommand` are not declared. The Reasoning adapter alone can be swapped live through persisted `/agent/settings`. Live telemetry query adapters and a real Git PR opener are absent. GitRemediation has a dry-run implementation, with target branch set in `agent.yaml`; it cannot be swapped to a live PR opener. Other ports cannot be swapped live by configuration. Existing history is not a complete event-sourcing rebuild or agent trajectory system. See [ADR 0003](adr/0003-hexagonal-architecture.md).

## Scenario A: one recovery interaction

The operator first obtains an incident and selects the `roll_back` action with ladder rank 5. IDs below are response-derived placeholders. All calls pass through the frontend client and Vite proxy in the browser flow.

```mermaid
sequenceDiagram
    actor Human
    participant UI as React / Vite
    participant API as FastAPI
    participant Core as IncidentService
    participant Sim as SimulatedCluster
    participant DB as SQLite transaction
    Human->>UI: Select A and Roll back (rank 5)
    UI->>API: GET /scenarios/A/incident
    API->>Core: get_or_create with analysis
    Core->>DB: Persist incident, plan, seed values, history
    Core-->>UI: AWAITING_APPROVAL + response-derived IDs
    Human->>UI: Approve with name, role, reason
    UI->>API: POST actions/{action_id}/approve
    API->>Core: approve(actor, role, note)
    Core->>DB: Save approval + action_approved audit
    Core-->>UI: EXECUTING
    Human->>UI: Execute
    UI->>API: POST actions/{action_id}/execute + key
    API->>Core: Recheck guards, key, state, preconditions
    Core->>Sim: apply using the current transaction
    Sim->>DB: Validate before-values and write simulated values
    Core->>DB: Save execution key + action_executed + VERIFYING
    Core-->>UI: result=applied
    opt Same request key submitted again
        UI->>API: POST execute with original key
        API->>Core: Look up existing execution
        Core->>DB: Append action_replayed without a second effect
        Core-->>UI: result=replayed
    end
    Human->>UI: Verify recovery
    UI->>API: POST /incidents/{id}/verify
    API->>Core: verify
    Core->>Sim: observe(tx, incident, policy)
    Sim->>DB: Read simulated post-action fields
    Sim-->>Core: cause_removed=true, symptom_resolved=true
    Core->>DB: Record verification and remain VERIFYING
    Human->>UI: Close with name, role, reason
    UI->>API: POST /incidents/{id}/close
    API->>Core: Validate verification and human closure
    Core->>DB: Persist RESOLVED, consumed budget, closure history
    Core-->>UI: RESOLVED
```

Verification uses the configured simulated baseline and mechanism validity, not an independent production probe. A's consumed budget was `0.01643518518518517` of the 30-day allowance, or about 1.6435%, in the recorded run. Restarting the API retained it and allowed the original key to replay without a second effect.

## Optional paths and boundaries

- Analysis and PIR use the pure Reasoning port through provider adapters. Async deadlines, bounded retries, a circuit breaker, schema/claim validation and rules fallback are implemented. Analyses and input digests persist; no API key enters input/output or history. PIR artifacts are separate from legacy incident history.
- GitRemediation is a pure draft port. G ownership escalation can GET a fixture-projected proposal and append `revert_pr_drafted`. The dialog is labelled Dry run — not opened; no cluster action, Git process, push or GitHub request occurs. Full manifests/CI/conflicts/controller sync are not evaluated.
- Dashboard supports audited analysis/attribution review and original evidence dialogs. Agent activity exposes live adapter selection, execution autonomy gates, the persistent global kill switch and advisory trajectories. Q flags injection sources; R stops repeated action-shaped fault output. These are minimum controls, not a complete autonomous agent.
- Q converts only the final five minutes of supplied counters/OTLP to a labelled snapshot. R explicitly reuses baseline telemetry for the canned fault suite. Legacy discovery/reset response fields remain A-H; opt-in/extended fields expose Q/R.
- Prometheus HTTP metrics are process-local. Incident/SLO gauges refresh during `/platform/status`. Action outcome counters remain zero. No complete per-stage trace, self-SLO, or dead-man's switch is implemented.
- Grafana and Prometheus provisioning files exist; an external running stack and its failover were not measured.
- Frontend requests use fetch and explicit reloads, not an event bus or streaming worker updates. The advisory runner remains inside the API process; it is not the separate R17 worker.

See [scope](scope.md), [evidence](evidence.md), and the [five ADRs](adr/0001-gitops-ownership.md). Existing [SVG](architecture/project-architecture.svg), [PNG](architecture/project-architecture.png), and [Excalidraw](architecture/project-architecture.excalidraw) assets remain available; the regenerated assets summarize this same boundary; Mermaid and the inventory remain the detailed current specification. The offline render script reads no credentials.

New adapter modules: `reasoning_input` builds a size-bounded quoted bundle; `reasoning_validation` is the Pydantic/claim boundary; `reasoning_runtime` selects adapters, enforces deadlines/circuit limits and persists metadata; `rules_reasoning` and `provider_reasoning` implement the port; `demo_scenarios` normalizes opt-in Q/R. A model cannot access IncidentService or execute a command. The code checks structured claims and known references; free-text factual correctness is not fully provable by those checks.
