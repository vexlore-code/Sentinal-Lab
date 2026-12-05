# ADR 0002: Enforce guardrails outside the model

## Status

Accepted for the tested safety chain, lifecycle/command controls, advisory output boundary, Q input flags, execution autonomy gates, persistent kill switch and R repeated-plan stop. Full Section 20 tool/agent budgets, sync-window handling, takeover, approval expiry and a general typed tool dry-run workflow remain proposed. The narrow GitOps revert-PR draft is implemented without executing any tool.

## Context

Model text, logs, commit messages and span attributes are untrusted. A prompt is not a safety boundary. The model is advisory and receives neither IncidentService nor a command/store capability.

## Decision

Keep HumanRecencyGuard → EmergencyPatternGuard → SelfHealOwnershipGuard → IdempotencyGuard → BlastRadiusGuard → ApprovalGuard in `backend/core/safety.py`. The chain retains all findings; refusal wins over holds. Execution rechecks guards and stale target values. SQLite writes effects, keys and history atomically. Human closure requires both successful cause/symptom checks and a closure record.

At the adapter boundary, validate JSON with strict Pydantic schemas and reject unknown citations, unsupported structured objects/fields/commits, mechanism/status/owner contradictions, tool requests and attempted autonomy changes. Known object/field/commit patterns in prose are checked too; this is not a proof of every natural-language assertion. Invalid output is not stored as an action: a labelled rules fallback and rejection reason are persisted.

Scan supplied untrusted records with configured injection patterns and retain source IDs in audit. Q proves that instructions can be ignored while the normal cause remains attributed; this pattern scan is not a universal injection detector.

Bound provider calls with the configured total timeout/retries, parallel-call limit and a small circuit breaker. An outage preserves input and returns rules fallback with a manual-review marker. The shipped total provider deadline is 20 seconds; this final demo uses a 45-second local environment override for slow gateways. SDK internal retries are disabled; bounded runtime retries share the total deadline. R replays supplied malformed/unknown-ID/tool/policy outputs; its repeated action-shaped plan hash crosses a configured limit and stops/escalates without execution. The first action-shaped replies are already rejected; the budget stops further replay. No autonomous loop or general tool dispatcher is claimed.

Inside the execution transaction, the persisted global kill switch forces L0 and refuses every execute request with `kill switch on`. L0/L1 refuse execution; L2 requires named approval of the exact action; L3 preserves every existing safety restriction. Global controls and advisory steps survive restart. Caller-supplied demo roles are not authentication.

## Proposed additions

A full typed tool layer with dry-run, sync-window guard, autonomous observe/plan/act/reflect loop, per-incident step/tool/token/time budgets and per-hour action quotas, plan editing, takeover and approval expiry remain unbuilt. Advisory call limits and one repeated-plan bound do not establish full R15/R16 compliance.

## Alternatives and consequences

Prompt-only safety, React-only checks and model-selected execution are rejected. Existing controls are deterministic and tested independently of any provider or credential. These tests establish the named subsets, not production safety or calibrated model quality.

Evidence: `tests/test_safety_guards.py`, `test_execution_verification.py`, `test_reasoning.py`, `test_agent_controls.py`, `test_agentic_scenarios.py` and the dated freeze evidence.
