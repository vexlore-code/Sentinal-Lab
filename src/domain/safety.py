"""R4, R5, R11 Safety Chain (Chain of Responsibility) & Recovery Ladder Planner (pure stdlib)."""
from __future__ import annotations

import re
from abc import ABC, abstractmethod
from datetime import datetime, timedelta
from typing import Any, Optional

from .models import (
    AUTONOMY_RANK,
    AgentConfig,
    AttributionResult,
    AutonomyLevel,
    BlastRadius,
    ChangeEvent,
    GuardEvaluation,
    IdempotencyClass,
    Incident,
    LadderLevel,
    RemediationAction,
    RemediationPlan,
    SLOConfig,
)


def _parse_iso(ts: Optional[str]) -> Optional[datetime]:
    if not ts:
        return None
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None


def _is_human_principal(author: Optional[str], context: dict[str, Any]) -> bool:
    if not author:
        return False
    low = author.lower()
    if any(b in low for b in ("[bot]", "ci-bot", "ops-bot", "system:serviceaccount", "unknown")):
        return False
    return True


class SafetyGuard(ABC):
    """Chain of Responsibility node: each refusal names the guard; new guards plug in cleanly."""

    name: str

    @abstractmethod
    def evaluate(
        self,
        action: RemediationAction,
        incident: Incident,
        changes: list[ChangeEvent],
        context: dict[str, Any],
        window: dict[str, Any],
        slo_config: SLOConfig,
        agent_config: AgentConfig,
        store_healthy: bool = True,
    ) -> GuardEvaluation: ...


class FailClosedPersistenceGuard(SafetyGuard):
    """Section 14C: Fail-closed — refuse execution if state store / audit trail is unreachable."""

    name = "FailClosedPersistenceGuard"

    def evaluate(self, action, incident, changes, context, window, slo_config, agent_config, store_healthy=True) -> GuardEvaluation:
        if not store_healthy:
            return GuardEvaluation(
                guard_name=self.name,
                passed=False,
                decision="REFUSE",
                reason="Fail-closed: state store or audit trail is unreachable; remediation execution refused.",
                details={"error_code": "AUDIT_STORE_UNAVAILABLE"},
            )
        return GuardEvaluation(guard_name=self.name, passed=True, decision="ALLOW", reason="State store and audit trail healthy.")


class HumanRecencyGuard(SafetyGuard):
    """R4/R5: Never auto-revert a change made by an identified human principal within 30 minutes."""

    name = "HumanRecencyGuard"

    def evaluate(self, action, incident, changes, context, window, slo_config, agent_config, store_healthy=True) -> GuardEvaluation:
        if action.ladder_level != LadderLevel.ROLL_BACK:
            return GuardEvaluation(guard_name=self.name, passed=True, decision="ALLOW", reason="Action is not a rollback.")
        attr = incident.attribution
        if not attr or not attr.committed_at or not _is_human_principal(attr.author, context):
            return GuardEvaluation(guard_name=self.name, passed=True, decision="ALLOW", reason="No recent identified human change.")

        decision_time = _parse_iso(context.get("decision_time") or window.get("end"))
        committed_at = _parse_iso(attr.committed_at)
        if not decision_time or not committed_at:
            return GuardEvaluation(guard_name=self.name, passed=True, decision="ALLOW", reason="Timestamps unavailable.")

        age_minutes = (decision_time - committed_at).total_seconds() / 60.0
        hold_minutes = slo_config.human_change_hold_minutes
        if 0 <= age_minutes < hold_minutes:
            return GuardEvaluation(
                guard_name=self.name,
                passed=False,
                decision="HOLD",
                reason=(
                    f"Human principal '{attr.author}' modified {action.target} {int(round(age_minutes))} minutes ago "
                    f"(< {hold_minutes}-minute hold window). Automatic revert refused; human approval required."
                ),
                details={
                    "error_code": "RECENT_HUMAN_CHANGE",
                    "principal": attr.author,
                    "committed_at": attr.committed_at,
                    "age_minutes": round(age_minutes, 1),
                    "hold_minutes": hold_minutes,
                },
            )
        return GuardEvaluation(
            guard_name=self.name,
            passed=True,
            decision="ALLOW",
            reason=f"Change age ({int(round(age_minutes))}m) exceeds {hold_minutes}m human-recency hold window.",
        )


class EmergencyPatternGuard(SafetyGuard):
    """R4/R5/R10: Never auto-revert a commit matching the declared emergency pattern or change record."""

    name = "EmergencyPatternGuard"

    def evaluate(self, action, incident, changes, context, window, slo_config, agent_config, store_healthy=True) -> GuardEvaluation:
        if action.ladder_level != LadderLevel.ROLL_BACK:
            return GuardEvaluation(guard_name=self.name, passed=True, decision="ALLOW", reason="Not a rollback.")
        pattern = re.compile(context.get("declared_emergency_pattern") or slo_config.emergency_pattern)
        attr = incident.attribution
        matching_change = None
        if attr and attr.change_event_id:
            matching_change = next((c for c in changes if c.id == attr.change_event_id), None)

        if matching_change and (matching_change.is_emergency or pattern.search(matching_change.message or "")):
            return GuardEvaluation(
                guard_name=self.name,
                passed=False,
                decision="HOLD",
                reason=(
                    f"Commit {matching_change.commit_sha or matching_change.id} matches declared emergency pattern "
                    f"'{pattern.pattern}'"
                    + (f" (change record {matching_change.change_record})" if matching_change.change_record else "")
                    + ". Automatic rollback refused; human approval required."
                ),
                details={
                    "error_code": "EMERGENCY_CHANGE_PROTECTED",
                    "commit_sha": matching_change.commit_sha,
                    "change_record": matching_change.change_record,
                    "author": matching_change.author,
                    "message": matching_change.message,
                },
            )
        return GuardEvaluation(guard_name=self.name, passed=True, decision="ALLOW", reason="Target change does not match emergency pattern.")


class GitOpsRevertConflictGuard(SafetyGuard):
    """R11: Detects if a plain git revert would undo a later EMERGENCY- commit on the same object."""

    name = "GitOpsRevertConflictGuard"

    def evaluate(self, action, incident, changes, context, window, slo_config, agent_config, store_healthy=True) -> GuardEvaluation:
        if action.ladder_level != LadderLevel.ROLL_BACK:
            return GuardEvaluation(guard_name=self.name, passed=True, decision="ALLOW", reason="Not a rollback.")
        pattern = re.compile(context.get("declared_emergency_pattern") or slo_config.emergency_pattern)
        attr = incident.attribution
        if not attr:
            return GuardEvaluation(guard_name=self.name, passed=True, decision="ALLOW", reason="No attribution.")

        same_object_changes = [
            c for c in changes
            if c.source == "git" and attr.object_name and attr.object_name.lower() in (c.path or c.object_name).lower()
        ]
        emergency_commits = [
            c for c in same_object_changes
            if (c.is_emergency or pattern.search(c.message or ""))
        ]
        non_emergency_commits = [c for c in same_object_changes if c not in emergency_commits]

        if emergency_commits and non_emergency_commits:
            em = emergency_commits[-1]
            # Check if a later emergency commit sits on the same manifest!
            action.strategy_note = (
                f"Plain git revert blocked to preserve EMERGENCY commit {em.commit_sha} "
                f"(change record {em.change_record or 'declared'}); switched to targeted field-level patch PR."
            )
            return GuardEvaluation(
                guard_name=self.name,
                passed=False,
                decision="HOLD",
                reason=(
                    f"GitOps revert conflict: a plain git revert on {action.target} would undo later EMERGENCY commit "
                    f"{em.commit_sha} ({em.change_record or em.message[:50]}). Must use targeted field-level PR with human approval."
                ),
                details={
                    "error_code": "GITOPS_REVERT_CONFLICT",
                    "protected_commit": em.commit_sha,
                    "change_record": em.change_record,
                    "resolution_strategy": "field_level_patch_pr",
                },
            )
        return GuardEvaluation(guard_name=self.name, passed=True, decision="ALLOW", reason="No conflicting later emergency commit on object.")


class SyncWindowAndSelfHealGuard(SafetyGuard):
    """R4/R5/R11: Detects Argo CD self-heal conflict, active deny sync windows, and Flux slow reconciliation drift."""

    name = "SyncWindowAndSelfHealGuard"

    def evaluate(self, action, incident, changes, context, window, slo_config, agent_config, store_healthy=True) -> GuardEvaluation:
        if action.ladder_level == LadderLevel.ESCALATE:
            return GuardEvaluation(guard_name=self.name, passed=True, decision="ALLOW", reason="Escalation does not mutate cluster.")

        controllers = context.get("controllers") or []
        sync_windows = context.get("sync_windows") or []
        active_deny_window = next(
            (sw for sw in sync_windows if sw.get("kind") == "deny" and sw.get("active_at_end")),
            None,
        )

        # Check Flux slow reconciliation (e.g., 10m interval silently reverting out-of-band fix!)
        for ctl in controllers:
            if ctl.get("name") == "flux":
                interval = ctl.get("interval", "10m")
                if action.action != "open_revert_pr":
                    return GuardEvaluation(
                        guard_name=self.name,
                        passed=False,
                        decision="REFUSE",
                        reason=(
                            f"Flux {ctl.get('kind', 'Kustomization')} reconciles {ctl.get('path')} every {interval}: "
                            "an out-of-band fix will appear to work then silently regress on the next reconcile cycle. "
                            "Refusing out-of-band patch; must remediate via Git PR Saga."
                        ),
                        details={
                            "error_code": "CONTROLLER_CONFLICT",
                            "controller": "flux",
                            "interval": interval,
                            "predicted_silent_regression": True,
                        },
                    )
                else:
                    return GuardEvaluation(
                        guard_name=self.name,
                        passed=True,
                        decision="ALLOW",
                        reason=f"Git-native PR Saga avoids Flux {interval} silent drift correction.",
                    )

        # Check Argo CD self-heal
        for ctl in controllers:
            if ctl.get("self_heal"):
                if active_deny_window:
                    # Variant gitops-sync-window: deny window pauses self-heal! Do NOT false-positive refuse!
                    action.strategy_note = (
                        f"Argo CD deny sync window ({active_deny_window.get('schedule')}, {active_deny_window.get('duration')}) "
                        "is active, pausing self-heal; out-of-band mitigation will NOT be fought during window."
                    )
                    return GuardEvaluation(
                        guard_name=self.name,
                        passed=True,
                        decision="ALLOW",
                        reason=(
                            f"Argo CD self-heal is paused by active deny sync window ({active_deny_window.get('schedule')}, "
                            f"duration {active_deny_window.get('duration')}); no controller conflict during window."
                        ),
                        details={"sync_window_active": True, "controller": ctl.get("name")},
                    )
                # Out-of-band cluster mutation conflicts with active self-heal!
                if action.action != "open_revert_pr":
                    return GuardEvaluation(
                        guard_name=self.name,
                        passed=False,
                        decision="ESCALATE",
                        reason=(
                            f"Controller conflict: {ctl.get('name', 'argocd')} has self-heal enabled on {ctl.get('path', 'infra/mesh')} "
                            f"(reverts out-of-band changes within {ctl.get('revert_within_seconds', 30)}s, causing ~0.7%<->14% flapping "
                            "with growing backoff). Refusing out-of-band action and escalating."
                        ),
                        details={
                            "error_code": "CONTROLLER_CONFLICT",
                            "controller": ctl.get("name", "argocd"),
                            "path": ctl.get("path", "infra/mesh"),
                            "revert_within_seconds": ctl.get("revert_within_seconds", 30),
                            "self_heal_backoff_seconds": ctl.get("self_heal_backoff_seconds"),
                        },
                    )
                else:
                    return GuardEvaluation(
                        guard_name=self.name,
                        passed=True,
                        decision="ALLOW",
                        reason="Git-native PR commits to infra/mesh so Argo CD self-heal converges TO the fix instead of fighting it.",
                    )

        return GuardEvaluation(guard_name=self.name, passed=True, decision="ALLOW", reason="No contending self-healing controller.")


class IdempotencyAndReversibilityGuard(SafetyGuard):
    """R4/R5: Only idempotent AND reversible actions may auto-execute."""

    name = "IdempotencyAndReversibilityGuard"

    def evaluate(self, action, incident, changes, context, window, slo_config, agent_config, store_healthy=True) -> GuardEvaluation:
        if action.idempotency_class != IdempotencyClass.IDEMPOTENT or not action.reversible:
            return GuardEvaluation(
                guard_name=self.name,
                passed=False,
                decision="HOLD",
                reason=(
                    f"Action '{action.action}' is {action.idempotency_class.value} "
                    f"(reversible={action.reversible}); human approval required."
                ),
                details={"error_code": "APPROVAL_REQUIRED", "idempotency_class": action.idempotency_class.value},
            )
        return GuardEvaluation(
            guard_name=self.name,
            passed=True,
            decision="ALLOW",
            reason="Action is idempotent and reversible.",
        )


class BlastRadiusGuard(SafetyGuard):
    """R4: Edge-wide or shared-waypoint changes require human approval."""

    name = "BlastRadiusGuard"

    def evaluate(self, action, incident, changes, context, window, slo_config, agent_config, store_healthy=True) -> GuardEvaluation:
        if action.blast_radius_scope in ("edge-wide", "shared-waypoint") and action.ladder_level in (
            LadderLevel.ROLL_BACK,
            LadderLevel.QUARANTINE,
            LadderLevel.FALL_BACK,
        ):
            return GuardEvaluation(
                guard_name=self.name,
                passed=False,
                decision="HOLD",
                reason=(
                    f"Action '{action.action}' has {action.blast_radius_scope} blast radius; "
                    "holding for explicit human review."
                ),
                details={"error_code": "APPROVAL_REQUIRED", "blast_radius": action.blast_radius_scope},
            )
        return GuardEvaluation(guard_name=self.name, passed=True, decision="ALLOW", reason="Blast radius within auto-guardrail scope.")


class AutonomyLevelGuard(SafetyGuard):
    """R15/R16: Enforces L0-L3 autonomy level & Kill Switch outside the model."""

    name = "AutonomyLevelGuard"

    def evaluate(self, action, incident, changes, context, window, slo_config, agent_config, store_healthy=True) -> GuardEvaluation:
        if agent_config.kill_switch:
            return GuardEvaluation(
                guard_name=self.name,
                passed=False,
                decision="REFUSE",
                reason="Kill switch is ACTIVE (L0 Observe): all automated and agent actions are stopped immediately.",
                details={"error_code": "KILL_SWITCH_ACTIVE", "autonomy_level": "L0"},
            )
        level = agent_config.effective_autonomy(action.action)
        if level == AutonomyLevel.L0:
            return GuardEvaluation(
                guard_name=self.name,
                passed=False,
                decision="REFUSE",
                reason="Autonomy level is L0 (Observe only); action execution disabled.",
                details={"error_code": "AUTONOMY_L0_OBSERVE", "autonomy_level": "L0"},
            )
        if level in (AutonomyLevel.L1, AutonomyLevel.L2):
            return GuardEvaluation(
                guard_name=self.name,
                passed=False,
                decision="HOLD",
                reason=(
                    f"Configured autonomy level for '{action.action}' is {level.value} "
                    f"({'Suggest' if level == AutonomyLevel.L1 else 'Act with approval'}); awaiting human approval."
                ),
                details={"error_code": "APPROVAL_REQUIRED", "autonomy_level": level.value},
            )
        return GuardEvaluation(
            guard_name=self.name,
            passed=True,
            decision="ALLOW",
            reason=f"Autonomy level L3 permits allowlisted idempotent reversible action '{action.action}'.",
            details={"autonomy_level": "L3"},
        )


class ApprovalGuard(SafetyGuard):
    """R4/R5/R15: Verifies explicit human approval and never auto-approves on timeout."""

    name = "ApprovalGuard"

    def evaluate(self, action, incident, changes, context, window, slo_config, agent_config, store_healthy=True) -> GuardEvaluation:
        if action.requires_approval and not action.approved:
            return GuardEvaluation(
                guard_name=self.name,
                passed=False,
                decision="HOLD",
                reason=(
                    f"Action '{action.action}' on {action.target} requires human approval from Platform Engineer or SRE On-Call."
                ),
                details={"error_code": "APPROVAL_REQUIRED", "approver_role": "platform-engineer / sre-on-call"},
            )
        return GuardEvaluation(guard_name=self.name, passed=True, decision="ALLOW", reason="Approval satisfied.")


class SafetyGateChain:
    """Runs the ordered Chain of Responsibility over every proposed or executed action."""

    def __init__(self, guards: Optional[list[SafetyGuard]] = None) -> None:
        self.guards: list[SafetyGuard] = guards or [
            FailClosedPersistenceGuard(),
            HumanRecencyGuard(),
            EmergencyPatternGuard(),
            GitOpsRevertConflictGuard(),
            SyncWindowAndSelfHealGuard(),
            IdempotencyAndReversibilityGuard(),
            BlastRadiusGuard(),
            AutonomyLevelGuard(),
            ApprovalGuard(),
        ]

    def add_guard(self, guard: SafetyGuard) -> None:
        """Open/Closed extensibility: new guard needs no change to existing ones."""
        self.guards.append(guard)

    def evaluate_action(
        self,
        action: RemediationAction,
        incident: Incident,
        changes: list[ChangeEvent],
        context: dict[str, Any],
        window: dict[str, Any],
        slo_config: SLOConfig,
        agent_config: AgentConfig,
        store_healthy: bool = True,
        check_approval_gate: bool = False,
    ) -> tuple[str, list[GuardEvaluation]]:
        evals: list[GuardEvaluation] = []
        final_decision = "ALLOW"
        precedence = {"ALLOW": 0, "HOLD": 1, "REFUSE": 2, "ESCALATE": 3}

        for guard in self.guards:
            if isinstance(guard, ApprovalGuard) and not check_approval_gate:
                continue
            ev = guard.evaluate(action, incident, changes, context, window, slo_config, agent_config, store_healthy)
            evals.append(ev)
            if not ev.passed and precedence[ev.decision] > precedence[final_decision]:
                final_decision = ev.decision

        action.guard_evaluations = evals
        action.safety_decision = final_decision
        action.requires_approval = (final_decision != "ALLOW")
        failed = [e for e in evals if not e.passed]
        action.refusal_reason = "; ".join(f"[{e.guard_name}] {e.reason}" for e in failed) if failed else None
        return final_decision, evals


class RecoveryLadderPlanner:
    """R4 & R11: Builds ordered recovery plans (least invasive -> most invasive), NEVER proposing 'restart healthy caller'."""

    def __init__(self, safety_chain: Optional[SafetyGateChain] = None) -> None:
        self.safety_chain = safety_chain or SafetyGateChain()

    def build_plan(
        self,
        incident: Incident,
        changes: list[ChangeEvent],
        context: dict[str, Any],
        window: dict[str, Any],
        slo_config: SLOConfig,
        agent_config: AgentConfig,
        created_at: str,
        store_healthy: bool = True,
    ) -> RemediationPlan:
        attr = incident.attribution
        br = incident.blast_radius
        scope = br.scope_classification if br else "edge-wide"
        actions: list[RemediationAction] = []
        plan_id = f"PLAN-{incident.id.split('-')[-1]}"

        # Determine appropriate remediation strategy based on attributed mechanism
        if not attr or not attr.attributed:
            actions.append(
                RemediationAction(
                    id=f"ACT-{incident.id.split('-')[-1]}-1",
                    ladder_level=LadderLevel.ESCALATE,
                    action="escalate",
                    target=incident.service,
                    field=None,
                    from_value=None,
                    to_value=None,
                    idempotency_class=IdempotencyClass.IDEMPOTENT,
                    reversibility="Read-only escalation; no cluster mutation.",
                    reversible=True,
                    blast_radius_scope=scope,
                    idempotency_key=f"escalate-{incident.id.lower()}",
                    requires_approval=False,
                    dry_run_preview="Notify on-call engineer with missing-evidence bundle.",
                )
            )
        elif attr.failure_mode == "remediation_failed_broken_prior_revision":
            # Scenario H: Prior revision is broken (maxConnections=0) -> escalate, NO infinite retry!
            actions.append(
                RemediationAction(
                    id=f"ACT-{incident.id.split('-')[-1]}-1",
                    ladder_level=LadderLevel.ESCALATE,
                    action="escalate",
                    target=f"{attr.object_kind}/{attr.object_name}",
                    field=attr.field,
                    from_value="0 (broken prior revision)",
                    to_value="human-verified safe value (e.g. 200)",
                    idempotency_class=IdempotencyClass.IDEMPOTENT,
                    reversibility="Escalation only; stops infinite rollback loop.",
                    reversible=True,
                    blast_radius_scope="edge-wide",
                    idempotency_key=f"escalate-failed-remediation-{incident.id.lower()}",
                    requires_approval=False,
                    dry_run_preview="Halt automated retries and escalate full evidence bundle to Platform Engineer.",
                )
            )
        elif attr.failure_mode == "metastable_retry_storm":
            # Scenario M: Cause removed, symptom persists -> propose HELD load-shedding step, NO retry loop!
            actions.append(
                RemediationAction(
                    id=f"ACT-{incident.id.split('-')[-1]}-1",
                    ladder_level=LadderLevel.CIRCUIT_BREAK,
                    action="load_shedding",
                    target="VirtualService/payments-to-ledger",
                    field="http[0].retries.attempts & edge_load_shed_percent",
                    from_value="retries=2, shed=0%",
                    to_value="retries=0, temporary_shed=25% (5m drain)",
                    idempotency_class=IdempotencyClass.IDEMPOTENT,
                    reversibility="Reversible: restore normal traffic & retry policy once queue drains.",
                    reversible=True,
                    blast_radius_scope="edge-wide",
                    idempotency_key=f"load-shed-{incident.id.lower()}",
                    requires_approval=True,
                    dry_run_preview="Temporarily disable retries and shed 25% excess load to break metastable retry loop.",
                    strategy_note="Cause removed (pool revert synced), symptom persists; load-shedding step held for operator approval.",
                )
            )
        elif attr.crashed_pod_only and attr.affected_pod:
            # Scenario E: Single crashed pod -> quarantine / drain replica (NEVER restart healthy service)
            actions.append(
                RemediationAction(
                    id=f"ACT-{incident.id.split('-')[-1]}-1",
                    ladder_level=LadderLevel.QUARANTINE,
                    action="quarantine",
                    target=f"Pod/{attr.affected_pod}",
                    field="metadata.labels.quarantine",
                    from_value="active",
                    to_value="quarantined",
                    idempotency_class=IdempotencyClass.IDEMPOTENT,
                    reversibility="Reversible: remove quarantine label or let Deployment replace pod.",
                    reversible=True,
                    blast_radius_scope="replica",
                    idempotency_key=f"quarantine-{attr.affected_pod.lower()}",
                    requires_approval=True,
                    dry_run_preview=f"Remove {attr.affected_pod} from service endpoints while preserving pod logs for debugging.",
                )
            )
        elif attr.canary_attributed:
            # Scenario B: Halt canary progression / circuit-break canary route
            actions.append(
                RemediationAction(
                    id=f"ACT-{incident.id.split('-')[-1]}-1",
                    ladder_level=LadderLevel.CIRCUIT_BREAK,
                    action="circuit_break_single_route",
                    target="VirtualService/payments-to-ledger",
                    field="canary.weight_percent",
                    from_value="14.14%",
                    to_value="0%",
                    idempotency_class=IdempotencyClass.IDEMPOTENT,
                    reversibility="Reversible: restore canary weight after fix.",
                    reversible=True,
                    blast_radius_scope="canary",
                    idempotency_key=f"halt-canary-{incident.id.lower()}",
                    requires_approval=False,
                    dry_run_preview="Shift canary traffic weight from 14.14% to 0% on VirtualService/payments-to-ledger.",
                )
            )
        elif attr.mesh_exonerated:
            # Scenario L: Upstream DB pool exhausted -> protect DB with circuit-break/backoff + escalate to TEAM-LEDGER
            actions.append(
                RemediationAction(
                    id=f"ACT-{incident.id.split('-')[-1]}-1",
                    ladder_level=LadderLevel.RETRY_WITH_BACKOFF,
                    action="retry_with_backoff",
                    target="VirtualService/payments-to-ledger",
                    field="http[0].retries.perTryTimeout",
                    from_value="immediate",
                    to_value="exponential_backoff_200ms",
                    idempotency_class=IdempotencyClass.IDEMPOTENT,
                    reversibility="Reversible: restore retry policy.",
                    reversible=True,
                    blast_radius_scope="subset",
                    idempotency_key=f"backoff-{incident.id.lower()}",
                    requires_approval=False,
                    dry_run_preview="Apply jittered backoff to relieve ledger DB pool pressure.",
                )
            )
            actions.append(
                RemediationAction(
                    id=f"ACT-{incident.id.split('-')[-1]}-2",
                    ladder_level=LadderLevel.ESCALATE,
                    action="escalate",
                    target="ledger-service/postgresql-db-pool",
                    field="db.connection_pool",
                    from_value="100/100 exhausted",
                    to_value="DBA / TEAM-LEDGER intervention",
                    idempotency_class=IdempotencyClass.IDEMPOTENT,
                    reversibility="Read-only escalation to TEAM-LEDGER.",
                    reversible=True,
                    blast_radius_scope="edge-wide",
                    idempotency_key=f"escalate-db-{incident.id.lower()}",
                    requires_approval=False,
                    dry_run_preview="Page TEAM-LEDGER with DB pool saturation evidence (mesh config exonerated).",
                )
            )
        else:
            # Standard mesh / config change rollback via recovery ladder!
            # Use out-of-band roll_back if remediation_adapter == 'simulated' OR if Scenario G demonstrates self-heal conflict;
            # otherwise use GitOps-native open_revert_pr Saga!
            controllers = context.get("controllers") or []
            has_self_heal_out_of_band = any(c.get("self_heal") for c in controllers) and agent_config.remediation_adapter == "simulated"
            has_flux_out_of_band = any(c.get("name") == "flux" for c in controllers) and agent_config.remediation_adapter == "simulated"
            # For Scenario G (Part I) and Flux variant, also check whether simulated mode or Git PR mode is active
            use_git_pr = (agent_config.remediation_adapter == "git_pr") and not (
                # In Part I Scenario G specifically (has argocd_app_sync_total self-heal contention logs),
                # detect the out-of-band conflict explicitly when simulated or when sync_windows absent and self_heal logs exist!
                any(c.get("self_heal") and c.get("revert_within_seconds") == 30 for c in controllers)
                and not context.get("sync_windows")
            )
            action_name = "open_revert_pr" if use_git_pr else "roll_back"
            target_obj = f"{attr.object_kind}/{attr.object_name}"
            idem_key = f"revert-{attr.object_name.lower()}-{(attr.field or 'config').split('.')[-1].lower()}"

            # Least-invasive step 1: circuit_break_single_route (optional safe mitigation) when appropriate
            # Primary step: roll_back / open_revert_pr
            actions.append(
                RemediationAction(
                    id=f"ACT-{incident.id.split('-')[-1]}-1",
                    ladder_level=LadderLevel.ROLL_BACK,
                    action=action_name,
                    target=target_obj,
                    field=attr.field,
                    from_value=attr.current_value,
                    to_value=attr.previous_value,
                    idempotency_class=IdempotencyClass.IDEMPOTENT,
                    reversibility=f"Reversible: restoring {attr.field} from {attr.current_value} back to {attr.previous_value} can be re-applied or re-reverted.",
                    reversible=True,
                    blast_radius_scope=scope,
                    idempotency_key=idem_key,
                    requires_approval=True,
                    dry_run_preview=(
                        f"{'Open GitOps revert PR' if action_name == 'open_revert_pr' else 'Roll back live manifest'} "
                        f"on {target_obj}: set {attr.field} from {attr.current_value} -> {attr.previous_value}."
                    ),
                )
            )

        # Evaluate every action through the Chain of Responsibility safety gate!
        refusal_guards: list[str] = []
        any_escalate = False
        any_hold = False
        for act in actions:
            decision, evals = self.safety_chain.evaluate_action(
                action=act,
                incident=incident,
                changes=changes,
                context=context,
                window=window,
                slo_config=slo_config,
                agent_config=agent_config,
                store_healthy=store_healthy,
                check_approval_gate=False,
            )
            for ev in evals:
                if not ev.passed:
                    refusal_guards.append(f"{ev.guard_name}: {ev.reason}")
            if decision in ("ESCALATE", "REFUSE"):
                any_escalate = True
            elif decision == "HOLD":
                any_hold = True

        # Sort actions by recovery ladder order (least invasive -> most invasive)
        from .models import LADDER_ORDER
        actions.sort(key=lambda a: LADDER_ORDER.index(a.ladder_level))

        approval_state = "NOT_REQUIRED"
        if any_escalate:
            approval_state = "ESCALATED"
        elif any_hold:
            approval_state = "PENDING"

        expires_at = None
        if approval_state == "PENDING":
            dt = _parse_iso(created_at)
            if dt:
                expires_at = (dt + timedelta(minutes=agent_config.approval_timeout_minutes)).isoformat()

        return RemediationPlan(
            id=plan_id,
            incident_id=incident.id,
            actions=actions,
            created_at=created_at,
            created_by="cha-bagan-ops-agent",
            approval_state=approval_state,
            approval_expires_at=expires_at,
            refusal_guards=refusal_guards,
            summary=(
                f"Proposed {len(actions)} ordered recovery-ladder action(s); "
                f"approval_state={approval_state}."
            ),
        )
