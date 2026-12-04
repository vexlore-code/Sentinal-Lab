# ADR 0003: Keep the domain independent of infrastructure

## Status

Accepted for the implemented boundary. Completing every Section 19 port and adapter is Proposed.

## Context

The same incident rules need to run through HTTP requests, CLI reports, and tests. Mixing SLO arithmetic or safety policy with FastAPI, SQLite, or an LLM SDK would make those paths difficult to verify independently. Section 19 requires a hexagonal architecture and a test enforcing the dependency boundary.

## Decision

Keep SLO/exclusion arithmetic, attribution, impact, planning, guards, lifecycle, commands, and `IncidentService` in `backend/core/`. Infrastructure lives outside that directory. `backend/api/main.py` is the FastAPI composition root; `backend/cli.py` is another entry point. `scenario_analysis.py` composes loaded data and calls core functions.

The actual protocols are:

| Protocol | Location | Current implementation |
| --- | --- | --- |
| `FixtureRepository` | `backend/ports/fixtures.py` | `FixtureScenarioRepository` |
| `AuditStore` | `backend/ports/incident.py` | `SQLiteStore` |
| `IncidentUnitOfWork` | `backend/ports/incident.py` | `SQLiteTransaction` |
| `Remediation` | `backend/ports/incident.py` | `SimulatedCluster` |
| `Clock` | `backend/ports/incident.py` | `SystemClock` |

These are structural Python protocols, not framework containers or separate services. The existing core often accepts collaborators without explicit protocol annotations.

Other adapter modules present are `config_loader`, `attribution_loader`, `recovery_loader`, `scenario_analysis`, `gitops_adapter`, and `telemetry`. Config loaders parse YAML into core data structures. The Git-history function and telemetry module have no corresponding declared `ChangeEvent` or telemetry query protocol. The PIR SDK call currently lives directly in the API route, not behind a `Reasoning` adapter.

`MetricsQuery`, `LogQuery`, `TraceQuery`, `ChangeEvent`, `Reasoning`, `Notification`, and a declared `IncidentCommand` port are missing. Live telemetry, model, fault-replay, notification, and Git PR adapters are not implemented. Adapter selection by configuration is not established.

## Alternatives considered

- **Put everything in FastAPI routes.** Rejected for domain logic: it would couple arithmetic and lifecycle to HTTP. Some platform/PIR orchestration remains in the route module and needs future extraction.
- **Use SQLite objects as domain models.** Rejected: core behavior should be testable without a database driver.
- **Describe the complete Section 19 design as implemented.** Rejected: the actual inventory is smaller than the required architecture.

## Consequences

Core behavior is exercised independently, and an AST test rejects selected framework/adapter/API imports from core files. That test is useful but not a complete dependency checker or contract suite for every required port. SQLite transactions and HTTP serialization remain outside core, while future adapters can be added behind explicit boundaries.

Evidence: [`backend/ports/`](../../backend/ports), [`backend/adapters/`](../../backend/adapters), and [`test_backend_architecture.py`](../../tests/test_backend_architecture.py). See the [architecture inventory](../architecture.md) for file-by-file mapping.
