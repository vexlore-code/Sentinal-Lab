# ADR 0001: Avoid fighting the GitOps controller

## Status

Accepted for refusal, escalation and a dry-run revert PR draft. Opening a real Git revert PR and the R11 Saga remain proposed.

## Context

Scenario G describes a self-healing controller that reconciles the same object the platform might edit. Git retains the bad value. Section 17 corrects the resulting flap to approximately **0.7% ↔ 14%**, with increasing self-heal backoff. These are supplied scenario observations, not a live controller experiment performed by this project.

An out-of-band patch could briefly improve symptoms and then be overwritten. Repeating the patch would put two controllers in contention and hide the desired-state problem.

## Decision

`SelfHealOwnershipGuard` checks the attributed revision's repository/path against fixture controller ownership and `self_heal`. Matching ownership yields `REFUSED`. A path must match the owned path or a child path; a similar prefix is insufficient.

The safety chain retains the controller evidence. The incident becomes `ESCALATED`, and the response recommends a Git revert PR. Approval does not bypass a refused action: both approval and execution of G's rollback return HTTP 409.

The implemented `GitRemediation` port and `DryRunGitRemediation` adapter build a fixture-supported draft: repository, file, configured target branch `main`, unified diff restoring the attributed commit's fields (including its same-object/file sibling), title, evidence/incident references and required approval context. `GET /incidents/{id}/revert-pr-draft` is available only for ownership-refused rollback escalation; it records `revert_pr_drafted`. Remediation shows **Draft Git revert PR**, labelled **Dry run — not opened**. The adapter never runs Git, pushes, calls GitHub or patches the cluster. The manifest is a projection of fixture field deltas, not a complete checked-out file; a maintainer must review context and later changes.

Real PR opening, CI, conflict reconciliation, controller sync confirmation, compensation and recovery verification remain proposed. The separate Git-history adapter still only reads commits touching `config/`.

## Alternatives considered

- **Patch the cluster and keep retrying.** Rejected because self-heal would restore Git's value and reproduce the flap.
- **Disable the GitOps controller.** Rejected because it expands authority and changes the system's ownership boundary. No such action is implemented.
- **Treat an operator's approval as an override.** Rejected because approval cannot change who owns desired state.

## Consequences

The platform stops an unsafe rollback instead of claiming recovery. A human can inspect the draft, but must perform and approve actual desired-state changes outside the current application. R11 remains incomplete until PR creation, compensation, conflict handling, sync-window handling, and sync verification exist.

Evidence: [`backend/core/safety.py`](../../backend/core/safety.py), [`backend/core/incidents.py`](../../backend/core/incidents.py), and [`test_self_heal_refusal_cannot_be_approved`](../../tests/test_execution_verification.py). The documentation run observed G's escalation and both HTTP 409 responses in [raw API results](../evidence/2026-12-05/api-results.json).

Draft implementation evidence: `backend/core/ports/git_remediation.py`, `backend/adapters/dry_run_git_remediation.py`, `frontend/src/components/RevertPrDraft.jsx`, and eight no-network cases in `tests/test_git_revert_draft.py`.
