# Architecture

This document describes source commit `35f6aca94f2765e9167ed096ef339115e15ec400`, measured on 5 December 2026. Documentation commits do not change the application. Solid relationships below describe implemented paths. Anything marked **planned** or **optional** is not a measured live integration.

## C4 context: people and external systems

```mermaid
C4Context
    title Sentinal-Lab - system context
    Person(oncall, "On-call engineer", "Investigates Kolapata Pay service-mesh incidents")
    Person(approver, "Human approver", "Reviews actions and records closure; demo role labels")
    System(app, "CHA-BAGAN OPS AI", "R1-R6 fixture analysis and simulated recovery with persistent history")
    System_Ext(pack, "Organisers' problem pack", "Corrected requests, metrics, logs, spans, configuration revisions, and context")
    System_Ext(git, "Local Git history", "Commits touching config/; read-only change events")
    System_Ext(monitor, "Prometheus and Grafana - optional", "Provisioning supplied; running stack not measured")
    System_Ext(model, "Claude / Ollama - planned reasoning", "Reasoning port absent; current Claude PIR route blocked before model invocation")
    Rel(oncall, app, "Inspects evidence and requests operations", "Browser / HTTP")
    Rel(approver, app, "Approves, rejects, and closes", "Browser / HTTP")
    Rel(app, pack, "Reads corrected scenarios A-H", "Local JSON")
    Rel(app, git, "Reads config change history", "git log")
    Rel(monitor, app, "Optional metrics scraping", "HTTP /metrics")
```

The two people may be the same demo operator. There is no identity provider or enforced separation of duties. Kolapata Pay's live mesh is represented by supplied data, not connected as a production system. The planned model node has no active relationship because no successful call is demonstrated.

## C4 containers: runtime and storage

```mermaid
C4Container
    title Sentinal-Lab - container view
    Person(operator, "Operator", "Caller-supplied demo identity")
    Container_Boundary(project, "Sentinal-Lab local checkout") {
        Container(ui, "React dashboard", "React, JavaScript, Tailwind", "Browser UI; local theme and session execution keys")
        Container(vite, "Vite development server", "Node.js, port 5173", "Serves frontend; proxies /api and strips prefix")
        Container(api, "FastAPI API", "Python, Uvicorn", "Routes, validation, analysis composition, in-process domain core and adapters")
        Container(cli, "CLI", "python -m backend.cli", "Calls SLI and attribution modules without HTTP")
        ContainerDb(db, "Demo store", "SQLite file", "Incidents, actions, history, execution keys, simulated cluster values")
        ContainerDb(fixtures, "Corrected fixture files", "Local JSON", "problem/fixtures/corrected; A-H")
        ContainerDb(config, "Policy and evidence files", "Local YAML", "slo.yaml, attribution.yaml, agent.yaml, evidence.yaml")
        Container(console, "Trace output", "Process stdout", "Manual per-request OpenTelemetry spans")
    }
    Container_Ext(prom, "Prometheus - optional", "Separate local service", "Supplied scrape config; not started by this task")
    Container_Ext(grafana, "Grafana - optional", "Separate local service", "Supplied datasource and dashboard")
    Rel(operator, ui, "Investigates and records human decisions")
    Rel(ui, vite, "Requests JSON", "HTTP /api/*")
    Rel(vite, api, "Forwards requests without /api", "HTTP localhost:8000")
    Rel(api, db, "Reads and writes transactionally", "sqlite3")
    Rel(api, fixtures, "Loads scenario data")
    Rel(api, config, "Loads analysis/recovery policy and evidence claims")
    Rel(cli, fixtures, "Loads scenario data")
    Rel(cli, config, "Loads SLO and attribution policy")
    Rel(api, console, "Exports request spans")
    Rel(prom, api, "Optional 5-second scrape", "HTTP /metrics")
    Rel(grafana, prom, "Optional dashboard queries", "HTTP")
```

`core`, ports, and adapters are Python modules inside the API process, not independently deployed containers. The SQLite file defaults to `backend/data/demo.db`. The simulated cluster uses a table in that same database, not a separate cluster service.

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
    FUTURE["PLANNED: Reasoning port + Claude, Ollama, rules and fault adapters"]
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
    FUTURE -.->|future validated candidate input; not wired| R2
```

Arrows express calls or collaboration, not imports into the core. The core receives loaded fixtures/configuration and collaborator objects. It does not import fixture/YAML/SQLite adapters. Protocols are structural contracts; several collaborators are accepted without explicit type annotations.

### Protocols actually defined

| Port | Declared in | Actual implementation |
| --- | --- | --- |
| `FixtureRepository` | `backend/ports/fixtures.py` | `FixtureScenarioRepository` in `fixture_loader.py` |
| `AuditStore` | `backend/ports/incident.py` | `SQLiteStore` in `sqlite_store.py` |
| `IncidentUnitOfWork` | `backend/ports/incident.py` | `SQLiteTransaction`, including savepoints, execution keys, audit, and simulated field operations |
| `Remediation` | `backend/ports/incident.py` | `SimulatedCluster` in `simulated_cluster.py` |
| `Clock` | `backend/ports/incident.py` | `SystemClock` in `clock.py` |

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

The required Section 19 ports `MetricsQuery`, `LogQuery`, `TraceQuery`, `ChangeEvent`, `Reasoning`, `Notification`, and `IncidentCommand` are not declared. There is no live telemetry query adapter, model/fault adapter, Git PR adapter, or configuration-only adapter swap. Existing history is not a complete event-sourcing rebuild or agent trajectory system. See [ADR 0003](adr/0003-hexagonal-architecture.md).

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

- The PIR route directly imports the Anthropic SDK. It is not behind a reasoning adapter and currently fails on the history format before a model call or fallback.
- Prometheus HTTP metrics are process-local. Incident/SLO gauges refresh during `/platform/status`. Action outcome counters remain zero. No complete per-stage trace, self-SLO, or dead-man's switch is implemented.
- Grafana and Prometheus provisioning files exist; an external running stack and its failover were not measured.
- Frontend requests use fetch and explicit reloads, not an event bus or streaming worker updates.

See [scope](scope.md), [evidence](evidence.md), and the [five ADRs](adr/0001-gitops-ownership.md). Existing [SVG](architecture/project-architecture.svg), [PNG](architecture/project-architecture.png), and [Excalidraw](architecture/project-architecture.excalidraw) assets remain available; the Mermaid views and inventory above provide the more precise implementation boundary.
