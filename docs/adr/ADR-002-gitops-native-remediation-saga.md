# ADR-002: GitOps-Native Remediation Saga to Avoid Fighting Self-Healing Controllers

## Status
Accepted

## Context
In Kolapata Pay's service mesh, `infra/mesh` is continuously reconciled by a GitOps controller (Argo CD with `selfHeal: true` and 30s reconciliation, or Flux `Kustomization` with a 10-minute interval). Applying an out-of-band remediation directly to the live cluster creates controller contention: Argo CD reverts the live fix within 30 seconds (producing a ~0.7% <-> 14% flapping loop with growing backoff), while Flux silently reverts the fix 10 minutes later after it appeared to succeed. Conversely, a plain `git revert` can accidentally undo a later `EMERGENCY-` commit (e.g., `CHG-2207`) on the same manifest, and refusing during an active Argo CD `deny` sync window is a false positive.

## Decision
1. **Safety Gate (`SyncWindowAndSelfHealGuard` + `GitOpsRevertConflictGuard`):** Every proposed remediation passes through the Chain of Responsibility safety gate (`src/domain/safety.py`). Out-of-band cluster mutations are explicitly refused and escalated when Argo CD `self_heal` is active (unless paused by an active `deny` sync window) or when Flux owns the path.
2. **GitOps-Native Saga (`GitPullRequestRemediationAdapter` + `RemediationSagaCoordinator`):** Default remediation commits to Git (`open_revert_pr`) as a compensable Saga: `safety_chain_gate -> dry_run_validation -> open/merge PR (or targeted field-level patch PR when a later EMERGENCY- commit exists) -> sync_confirmed -> R12 verify_recovery`.
3. **Reverse Compensation & Separate Verification:** If any Saga step fails, completed steps run `compensate_action()` in reverse order. Verification (`RecoveryVerifier`) separates `cause_removed` from `symptom_resolved` with a hold period so metastable retry storms (Scenario M) propose a held load-shedding step rather than looping reverts.

## Consequences
- Zero controller fighting: Argo CD and Flux converge *toward* the merged PR instead of reverting it.
- Targeted field-level patch PRs preserve concurrent emergency mitigations on the same `DestinationRule`.
- Active deny sync windows are accurately recognized without false-positive refusals.
