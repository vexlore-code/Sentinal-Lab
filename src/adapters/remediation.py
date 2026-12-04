"""RemediationPort adapters: SimulatedCluster and GitPullRequest (GitOps Saga, Section 19)."""
from __future__ import annotations

import uuid
from typing import Any

from src.domain.models import RemediationAction


class SimulatedClusterRemediationAdapter:
    """Simulates cluster manifest updates with dry-run, state history, and compensation."""

    adapter_name = "simulated_cluster"

    def __init__(self) -> None:
        self.live_state: dict[str, dict[str, Any]] = {}
        self.applied_log: list[dict[str, Any]] = []
        self.fail_next: bool = False

    def execute_action(
        self,
        incident_id: str,
        action: RemediationAction,
        context: dict[str, Any],
        dry_run: bool = False,
    ) -> dict[str, Any]:
        if dry_run:
            return {
                "ok": True,
                "dry_run": True,
                "adapter": self.adapter_name,
                "summary": f"[DRY-RUN] Would update {action.target} ({action.field}: {action.from_value} -> {action.to_value}) in simulated cluster.",
            }

        if self.fail_next:
            self.fail_next = False
            return {"ok": False, "error": "Simulated cluster API rejection during apply."}

        key = f"{action.target}:{action.field}"
        prev = self.live_state.get(key, {"value": action.from_value})
        rev_id = f"SIM-REV-{uuid.uuid4().hex[:6].upper()}"
        rec = {
            "ok": True,
            "adapter": self.adapter_name,
            "revision": rev_id,
            "incident_id": incident_id,
            "target": action.target,
            "field": action.field,
            "previous": prev.get("value"),
            "current": action.to_value,
            "idempotency_key": action.idempotency_key,
            "summary": f"Applied {action.action} on {action.target} ({action.field}: {action.from_value} -> {action.to_value}).",
            "sync_status": "Live simulated cluster updated; monitoring recovery.",
        }
        self.live_state[key] = {"value": action.to_value, "revision": rev_id}
        self.applied_log.append(rec)
        return rec

    def compensate_action(
        self,
        incident_id: str,
        action: RemediationAction,
        execution_record: dict[str, Any],
    ) -> dict[str, Any]:
        key = f"{action.target}:{action.field}"
        self.live_state[key] = {"value": action.from_value, "compensated": True}
        return {
            "compensated": True,
            "adapter": self.adapter_name,
            "restored_value": action.from_value,
            "target": action.target,
        }


class GitPullRequestRemediationAdapter:
    """R11 GitOps-native Saga adapter: opens a revert or targeted field-level patch PR to infra/mesh."""

    adapter_name = "git_pr"

    def __init__(self) -> None:
        self.pull_requests: list[dict[str, Any]] = []
        self.fail_next: bool = False

    def execute_action(
        self,
        incident_id: str,
        action: RemediationAction,
        context: dict[str, Any],
        dry_run: bool = False,
    ) -> dict[str, Any]:
        is_field_patch = "field-level" in (action.strategy_note or "").lower()
        mode = "field_level_patch_pr" if is_field_patch else "git_revert_pr"
        pr_num = len(self.pull_requests) + 101
        branch = f"cha-bagan-ops/{incident_id.lower()}-{action.id.lower()}"

        if dry_run:
            return {
                "ok": True,
                "dry_run": True,
                "adapter": self.adapter_name,
                "mode": mode,
                "branch": branch,
                "summary": (
                    f"[DRY-RUN GitOps PR] Would open {mode} on repo infra/mesh (branch {branch}): "
                    f"{action.target} {action.field} {action.from_value} -> {action.to_value}."
                ),
            }

        if self.fail_next:
            self.fail_next = False
            return {"ok": False, "error": "Simulated Git PR CI check failure."}

        pr_record = {
            "ok": True,
            "adapter": self.adapter_name,
            "pr_number": pr_num,
            "pr_url": f"https://git.kolapata.example/infra/mesh/pull/{pr_num}",
            "branch": branch,
            "mode": mode,
            "incident_id": incident_id,
            "target": action.target,
            "field": action.field,
            "previous": action.from_value,
            "current": action.to_value,
            "idempotency_key": action.idempotency_key,
            "ci_status": "PASSED",
            "gitops_sync": "CONVERGED",
            "summary": (
                f"Opened & merged GitOps PR #{pr_num} ({mode}) on infra/mesh: "
                f"{action.target} ({action.field}: {action.from_value} -> {action.to_value})."
            ),
            "sync_status": f"GitOps controller synced PR #{pr_num} cleanly without self-heal contention.",
        }
        self.pull_requests.append(pr_record)
        return pr_record

    def compensate_action(
        self,
        incident_id: str,
        action: RemediationAction,
        execution_record: dict[str, Any],
    ) -> dict[str, Any]:
        pr_num = len(self.pull_requests) + 101
        comp = {
            "compensated": True,
            "adapter": self.adapter_name,
            "compensating_pr_number": pr_num,
            "reverted_pr": execution_record.get("pr_number"),
            "summary": f"Opened compensating PR #{pr_num} reverting PR #{execution_record.get('pr_number')}.",
        }
        self.pull_requests.append(comp)
        return comp
