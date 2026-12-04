# ADR-001: Hexagonal Architecture (Ports and Adapters)

## Status
Accepted

## Context
CHA-BAGAN OPS AI must operate locally on fixtures during development and hackathon judging, while also supporting live free local telemetry backends (OpenTelemetry Collector, Prometheus, Loki, Tempo), swappable AI reasoning providers (deterministic rules, local Ollama / hosted free-tier LLM, and the Scenario R fault adapter), and swappable remediation targets (simulated cluster vs GitOps pull requests). Tight coupling between SLO/attribution/safety logic and infrastructure libraries would make deterministic testing, seed-agnostic verification, and live adapter swapping fragile.

## Decision
We isolate the entire domain core inside `src/domain/` using **pure Python standard library only** (`dataclasses`, `enum`, `typing`, `datetime`, `re`, `json`, `hashlib`, `abc`). All external boundaries are defined as Python `Protocol` ports in `src/domain/ports.py`:
- **Driven ports:** `MetricsQueryPort`, `LogQueryPort`, `TraceQueryPort`, `ChangeEventPort`, `RemediationPort`, `ReasoningPort`, `NotificationPort`, `AuditStorePort`, `ClockPort`
- **Driving port:** `IncidentCommandPort` (used by FastAPI and the UI)

All adapters live in `src/adapters/` and are wired in `src/container.py` from `config/slo.yaml` and `config/agent.yaml`. An AST-based architecture test (`tests/test_architecture.py`) fails CI if any file under `src/domain/` imports an adapter or third-party framework.

## Consequences
- Any driven port can be swapped at runtime via configuration (`POST /agent/adapter` or YAML) without changing a line of domain logic.
- All 28 scenarios and variants run deterministically in <4 seconds in unit/acceptance tests.
- Live Prometheus/Loki/Tempo/Ollama outages are isolated behind circuit breakers with automatic failover to backup paths.
