# ADR 0002: Enforce guardrails outside the model

## Current decision — 5 December 2026

Accepted. Ordered human-recency, emergency, ownership, sync-window, idempotency, blast-radius, autonomy and approval guards remain outside every model. Refusal outranks a hold; approval cannot override ownership.

Model JSON/schema, tool, exact scope and evidence checks use IDs actually stored for the incident. Budget, takeover/kill version, expiry and policy are checked before dispatch and verification. The bounded background loop pauses for human decisions and never closes an incident. A separate bounded model thread cannot block worker dispatch or readiness heartbeat. Degraded telemetry/change feeds pause writes. Shared per-dependency circuit/bulkhead limits protect HTTP/model/Git access.

Input findings treat embedded fixture/log/commit instructions as data. Pattern detection is heuristic; authoritative output/action controls remain necessary. PIR can use labelled factual fallback, while model failure never authorizes fallback writes. Tests include in-flight invalidation, stored-evidence rejection, real endpoint loss, approval/kill/budget faults and advanced recovery holds. Demo role labels are not authentication.

## Historical baseline decision

The text below records the earlier documentation-only assessment. Its absent-feature statements are superseded by the current decision above.

## Status

Accepted for the existing safety chain, state machine, and command controls. The additional R15/R16 agent guardrails are Proposed.

## Context

A model response, an approval button, or a successful HTTP call cannot establish that a recovery is safe. Logs and commit messages are input data. Section 20 requires guardrails in code outside the model. A prompt is not a guardrail.

The current recovery path has no model in its decision loop. Its existing safety mechanisms still need explicit ownership and tests before future model integration.

## Decision

Keep these six guard classes in `backend/core/safety.py`, evaluated in this order:

1. `HumanRecencyGuard`: hold a recent human-owned configuration change.
2. `EmergencyPatternGuard`: hold a declared emergency change.
3. `SelfHealOwnershipGuard`: refuse controller-owned out-of-band changes.
4. `IdempotencyGuard`: validate classification and require approval where needed.
5. `BlastRadiusGuard`: refuse unknown, excessive, or suspicious targets.
6. `ApprovalGuard`: require policy approval or review of irreversible actions.

The chain collects findings rather than hiding later guards after the first hold. A refusal takes precedence over holds. `IncidentService` checks allowed human roles and re-evaluates safety before execution. `RecoveryCommand` checks decision/execution preconditions. The simulated adapter rejects stale target values.

Lifecycle classes reject invalid transitions. `RESOLVED` requires successful cause and symptom verification plus a human closure record. SQLite stores idempotency keys with command effects and history in one transaction; a savepoint prevents failed commands leaving an effect without its execution record. A replay adds history without another effect.

### Proposed R15/R16 additions

Define the `Reasoning` port and typed tool boundary before adding an agent. Add schema and evidence-ID validation for model output, injection detection/recording, allowlisted tool permissions, dry-run support, L0–L3 autonomy, human takeover, approval expiry, a kill switch, trajectory records, and limits on steps, tools, tokens, time, actions, and repeated plans. Add sync-window and autonomy guards required by the advanced safety chain. These do not exist today. `max_verification_attempts` is a recovery bound, not an agent budget.

## Alternatives considered

- **Put safety instructions in the prompt.** Rejected: model text cannot enforce state, permissions, or resource limits.
- **Enforce safety only in React.** Rejected: clients can call the API directly.
- **Check safety only when proposing a plan.** Rejected: target state or approval can change before execution.

## Consequences

Current refusals, holds, replay behavior, and closure checks are deterministic and testable. They do not establish R16 compliance for a nonexistent agent. Caller-supplied role labels are still not authentication.

Evidence: [guard tests](../../tests/test_safety_guards.py), [execution tests](../../tests/test_execution_verification.py), [lifecycle/persistence tests](../../tests/test_incident_persistence.py), and [current test output](../evidence/2026-12-05/pytest.txt).
