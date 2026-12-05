# ADR 0001: Avoid fighting the GitOps controller

## Current decision — 5 December 2026

Accepted for controller refusal and human-reviewed Git-native recovery. Real isolated local commit → approval → simulated CI/sync → independent verification → human closure is measured, including browser checks. Sync changes matching simulated fields with a stable Saga key; it does not prove recovery. Deny windows hold execution.

Exact field preconditions preserve siblings. Local compensation restores only matching current values once. GitHub preparation uses the current remote base; merged compensation creates a separate inverse draft PR requiring review/CI/sync. Unique phase reservations prevent stale acknowledgements. Explicit reconciliation inspects existing prepare output and rechecks CI/sync without duplicating creation. Active unacknowledged work remains held.

`tests/test_git_saga.py` covers these behaviors, including lost prepare acknowledgement, uncertain CI, compensation and concurrency. GitHub/Argo CD code is tested locally/mocked but no real target PR/merge/controller write was performed. Configuration defaults to disabled; full local profile generates a separate ignored demo target.

## Historical baseline decision

The text below records the earlier documentation-only assessment. Its absent-feature statements are superseded by the current decision above.

## Status

Accepted for refusal and escalation. Opening a Git revert PR is Proposed.

## Context

Scenario G describes a self-healing controller that reconciles the same object the platform might edit. Git retains the bad value. Section 17 corrects the resulting flap to approximately **0.7% ↔ 14%**, with increasing self-heal backoff. These are supplied scenario observations, not a live controller experiment performed by this project.

An out-of-band patch could briefly improve symptoms and then be overwritten. Repeating the patch would put two controllers in contention and hide the desired-state problem.

## Decision

`SelfHealOwnershipGuard` checks the attributed revision's repository/path against fixture controller ownership and `self_heal`. Matching ownership yields `REFUSED`. A path must match the owned path or a child path; a similar prefix is insufficient.

The safety chain retains the controller evidence. The incident becomes `ESCALATED`, and the response recommends a Git revert PR. Approval does not bypass a refused action: both approval and execution of G's rollback return HTTP 409.

The proposed next step is a field-aware Git revert PR, human review/CI, controller sync confirmation, and recovery verification. No PR is currently opened. The repository's Git-history adapter only reads commits touching `config/`; it is not a remediation adapter.

## Alternatives considered

- **Patch the cluster and keep retrying.** Rejected because self-heal would restore Git's value and reproduce the flap.
- **Disable the GitOps controller.** Rejected because it expands authority and changes the system's ownership boundary. No such action is implemented.
- **Treat an operator's approval as an override.** Rejected because approval cannot change who owns desired state.

## Consequences

The platform stops an unsafe rollback instead of claiming recovery. A human must handle desired state outside the current application. R11 remains incomplete until PR creation, compensation, conflict handling, sync-window handling, and sync verification exist.

Evidence: [`backend/core/safety.py`](../../backend/core/safety.py), [`backend/core/incidents.py`](../../backend/core/incidents.py), and [`test_self_heal_refusal_cannot_be_approved`](../../tests/test_execution_verification.py). The documentation run observed G's escalation and both HTTP 409 responses in [raw API results](../evidence/2026-12-05/api-results.json).
