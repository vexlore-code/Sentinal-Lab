# ADR-004: Event Sourcing, CQRS Projections, and Transactional Outbox on SQLite WAL

## Status
Accepted

## Context
The platform must never lose an incident decision, error budget update, or queued remediation across restarts, worker crashes, or multi-instance API failovers (Section 14A, R17). Replaying an idempotent action on API instance 2 after API instance 1 dies mid-incident must return the original outcome without executing the side effect twice. Decision history and agent trajectories must be auditable and replayable.

## Decision
We implement `SQLiteEventAuditStore` (`src/adapters/storage.py`) in WAL mode with busy timeouts so multiple API instances and the standalone Outbox Worker (`src/worker/runner.py`) share durable state safely:
- **Append-Only Event Stream (`events`):** Every meaningful decision (`incident_detected`, `indicator_computed`, `cause_attributed`, `plan_proposed`, `action_executed`, `action_replayed`, `action_refused`, `recovery_verified`, `incident_resolved`, `incident_escalated`) is appended with UTC and BST timestamps. `replay_incident_from_events()` reconstructs incident state purely from events.
- **CQRS Projections (`incidents_projection`, `trajectories`, `slo_budget_state`):** Fast read models for UI/API queries.
- **Transactional Outbox (`outbox`):** Written inside the same `BEGIN IMMEDIATE` transaction as event persistence; claimed atomically by the separate `OutboxWorker` process.
- **Idempotency Store (`idempotency_keys`):** Checked *before* state preconditions (Section 12), ensuring legitimate retries return HTTP 200 even after an incident transitions to `VERIFYING` or `RESOLVED`.

## Consequences
- Zero external database broker required (runs free on any laptop), yet supports true multi-instance HA behind nginx (`stack/lb/nginx.conf`).
- Killing the worker stops outbox draining without affecting API availability; restarting the worker resumes pending dispatches with zero loss or duplication.
