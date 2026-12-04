# C4 Architecture Diagrams — CHA-BAGAN OPS AI (Section 19)

## Level 1: System Context Diagram

```mermaid
flowchart LR
    SRE["SRE On-Call / Platform Engineer\nService Owner / Eng Manager"] -->|"Web UI & REST API\n(Approve, Edit, Kill Switch, Verify, Close)"| Platform["CHA-BAGAN OPS AI\nBounded Agentic Incident Commander"]
    Telemetry["Telemetry Stack / Fixtures\n(OTel Collector, Prometheus, Loki, Tempo)"] -->|"Metrics, Logs, Traces\n(PromQL, LogQL, TraceQL)"| Platform
    Changes["Change Sources\n(Git, GitOps, K8s Audit, Feature Flags)"] -->|"4-Source Change Stream"| Platform
    LLM["AI Reasoning Provider\n(Ollama / Free Tier / Rules / Fault)"] <-->|"Sanitized Data & Schema-Validated JSON\n(Behind 5 Guardrail Layers)"| Platform
    Platform -->|"GitOps Revert / Field-Patch PR\nor Simulated Action (Saga)"| GitOps["infra/mesh Git Repo & GitOps Controller\n(Argo CD / Flux)"]
    Platform -->|"Own OTel Spans, Metrics & 14B Alerts"| MetaObs["Meta-Observability\n(Self-SLO & Dead-Man's Switch)"]
```

## Level 2: Container Diagram (Hexagonal + HA Deployment)

```mermaid
flowchart TD
    Browser["Operator Dashboard\n(React + Vite + TypeScript\napp/dist/)"] -->|"HTTP :8080"| LB["Nginx Load Balancer\n(stack/lb/nginx.conf\nPassive Health Checks + Retry)"]
    LB -->|"Proxy :8001"| API1["Platform API Instance 1\n(FastAPI + Uvicorn\n/healthz /readyz /metrics)"]
    LB -->|"Proxy :8002"| API2["Platform API Instance 2\n(FastAPI + Uvicorn\n/healthz /readyz /metrics)"]

    subgraph Core["Hexagonal Domain Core (src/domain/ — Pure Python Stdlib Only)"]
        Pipeline["8-Stage Pipes & Filters\nCollect->Observe->Correlate->Attribute->Decide->Remediate->Verify->Learn"]
        SLO["SLO Engine (R1/R8)\nExclusions + 4-Tier Burn + 72h Counters"]
        Attr["Mechanism Attribution (R2/R3/R10)"]
        Safety["Chain of Responsibility Safety Gate (R4/R5/R11)"]
        Guard["5-Layer Code Guardrails (R16)"]
        State["Lifecycle State Machine (Sec 9)"]
        Saga["Remediation Saga & R12 Verifier"]
    end

    API1 --> Core
    API2 --> Core

    Core -->|"AuditStorePort\n(Event Sourcing + CQRS + Outbox)"| DB[("Shared SQLite WAL Store\ndata/cha_bagan_ops.db")]
    Worker["Standalone Outbox Worker\n(src/worker/runner.py)"] -->|"Atomic Claim & Heartbeat"| DB
    Core -->|"Metrics/Log/Trace Ports\n(Circuit Breaker + Failover)"| Adapters["Swappable Driven Adapters\n(Fixture / Live Prom+Loki+Tempo\nRules / LLM / Fault\nGitPR / Simulated)"]
```

## Hexagonal Port-to-Adapter Mapping

| Port (`src/domain/ports.py`) | Default Adapter | Swappable Second Adapter | Swap Mechanism |
|---|---|---|---|
| `MetricsQueryPort` | `FixtureMetricsAdapter` | `PrometheusMetricsAdapter` | `config/agent.yaml` / `POST /agent/adapter` |
| `LogQueryPort` | `FixtureLogAdapter` | `LokiLogAdapter` | `config/agent.yaml` / `POST /agent/adapter` |
| `TraceQueryPort` | `FixtureTraceAdapter` | `TempoTraceAdapter` | `config/agent.yaml` / `POST /agent/adapter` |
| `ChangeEventPort` | `FixtureChangeEventAdapter` | 4-source live stream | `config/agent.yaml` |
| `ReasoningPort` | `RulesReasoningAdapter` | `LLMReasoningAdapter` (Ollama/API) & `FaultReasoningAdapter` | `config/agent.yaml` / `POST /agent/adapter` |
| `RemediationPort` | `GitPullRequestRemediationAdapter` | `SimulatedClusterRemediationAdapter` | `config/agent.yaml` / `POST /agent/adapter` |
| `AuditStorePort` | `SQLiteEventAuditStore` (WAL) | Any SQL/event backend | Composition Root (`src/container.py`) |
| `NotificationPort` | `InMemoryNotificationAdapter` | Webhook/Slack adapter | EventBus subscriber |
| `ClockPort` | `SystemClockAdapter` | `FixedClockAdapter` | Composition Root |
