"""R4 safety Chain of Responsibility; all findings remain visible in order."""

from dataclasses import dataclass
from datetime import datetime
import re


@dataclass
class SafetyContext:
    action: dict
    context: dict
    revision: dict | None
    policy: object
    decision_time: str


def finding(guard, decision, reason, **evidence):
    return {"guard": guard, "decision": decision, "reason": reason, **evidence}


class HumanRecencyGuard:
    def check(self, ctx):
        rev = ctx.revision
        if not rev or not ctx.action["modifies_config"] or ctx.action["approved_by"]:
            return None
        if rev.get("author") not in ctx.context.get("human_principals", []):
            return None
        age = (
            datetime.fromisoformat(ctx.decision_time)
            - datetime.fromisoformat(rev["committed_at"])
        ).total_seconds() / 60
        if 0 <= age < ctx.policy.safety["human_change_hold_minutes"]:
            return finding(
                "human-recency",
                "HELD_FOR_APPROVAL",
                f"Human {rev['author']} changed this target {age:g} minutes ago; explicit human approval is required.",
                author=rev["author"],
                age_minutes=age,
                commit=rev["commit_sha"],
            )


class EmergencyPatternGuard:
    def check(self, ctx):
        rev = ctx.revision
        if not rev or not ctx.action["modifies_config"] or ctx.action["approved_by"]:
            return None
        pattern = ctx.context.get(
            "declared_emergency_pattern", ctx.policy.safety["emergency_pattern"]
        )
        try:
            matched = re.search(pattern, rev.get("message", ""))
        except re.error:
            return finding(
                "emergency-pattern",
                "REFUSED",
                "The declared emergency pattern is invalid; cannot safely classify this change.",
            )
        if matched or rev.get("is_emergency"):
            return finding(
                "emergency-pattern",
                "HELD_FOR_APPROVAL",
                "The declared emergency change must not be automatically reverted.",
                author=rev.get("author"),
                pattern=pattern,
                message=rev.get("message"),
                change_record=rev.get("change_record"),
                match=matched.group() if matched else None,
                commit=rev.get("commit_sha"),
            )


class SelfHealOwnershipGuard:
    def check(self, ctx):
        if not ctx.revision or not ctx.action["modifies_config"]:
            return None
        rev = ctx.revision
        full_path = (
            f"{rev.get('repository', '').strip('/')}/{rev.get('path', '').strip('/')}"
        )
        for controller in ctx.context.get("controllers", []):
            denied = any(
                window.get("active_at_end")
                and window.get("kind") == "deny"
                and window.get("controller") == controller.get("name")
                for window in ctx.context.get("sync_windows", [])
            )
            prefix = str(controller.get("path", "")).strip("/")
            if (
                (
                    controller.get("self_heal")
                    or controller.get("kind") == "Kustomization"
                )
                and not denied
                and ctx.action.get("execution_mode") != "git"
                and prefix
                and (full_path == prefix or full_path.startswith(prefix + "/"))
            ):
                return finding(
                    "self-heal-ownership",
                    "REFUSED",
                    f"Controller {controller.get('name')} owns {prefix} with self-heal enabled; an out-of-band write would be reverted. Escalate and recommend a Git revert PR.",
                    controller=dict(controller),
                    repository=rev.get("repository"),
                    path=rev.get("path"),
                )


class SyncWindowGuard:
    def check(self, ctx):
        if ctx.action.get("execution_mode") != "git":
            return None
        denied = [
            window
            for window in ctx.context.get("sync_windows", [])
            if window.get("kind") == "deny" and window.get("active_at_end")
        ]
        if denied:
            return finding(
                "sync-window",
                "HELD_FOR_APPROVAL",
                "A controller deny window prevents sync; wait for a new observed open window",
                windows=denied,
            )


class AutonomyGuard:
    def check(self, ctx):
        autonomy = ctx.action.get("agent_autonomy")
        if autonomy in ("L0", "L1"):
            return finding(
                "autonomy-level",
                "REFUSED",
                "Current agent autonomy permits no execution",
            )
        if (
            autonomy == "L2"
            and not ctx.action.get("agent_approval")
            and not ctx.action.get("approved_by")
        ):
            return finding(
                "autonomy-level",
                "HELD_FOR_APPROVAL",
                "L2 requires named exact-action approval",
            )


class IdempotencyGuard:
    def check(self, ctx):
        if ctx.action["idempotency_class"] not in (
            "idempotent",
            "non-idempotent",
            "irreversible",
        ):
            return finding(
                "idempotency",
                "REFUSED",
                "The action has no supported idempotency classification.",
            )
        if (
            ctx.action["idempotency_class"] != "idempotent"
            and not ctx.action["approved_by"]
        ):
            return finding(
                "idempotency",
                "HELD_FOR_APPROVAL",
                "A non-idempotent or irreversible operation requires human approval.",
            )


class BlastRadiusGuard:
    def check(self, ctx):
        action = ctx.action
        if not action["target"] or action.get("unavailable_reason"):
            return finding(
                "blast-radius",
                "REFUSED",
                action.get("unavailable_reason") or "No evidenced target is available.",
            )
        scope = action["blast_radius_detail"]
        if (
            scope["service_count"] > ctx.policy.safety["max_affected_services"]
            or scope["replicas"] > ctx.policy.safety["max_quarantined_replicas"]
        ):
            return finding(
                "blast-radius",
                "REFUSED",
                "The target exceeds the configured blast-radius limit.",
                scope=scope,
            )
        if action["ladder_level"] == "roll_back" and action.get("suspicious_rollback"):
            return finding(
                "blast-radius",
                "REFUSED",
                "The previous value is suspicious or a prior rollback is known to be broken; do not repeat it.",
                changes=action["changes"],
            )


class ApprovalGuard:
    def check(self, ctx):
        action = ctx.action
        if (action["requires_approval"] or not action["reversible"]) and not action[
            "approved_by"
        ]:
            return finding(
                "approval",
                "HELD_FOR_APPROVAL",
                "Human approval is required by the configured recovery policy.",
            )


class SafetyChain:
    def __init__(self, guards=None):
        self.guards = (
            guards
            if guards is not None
            else [
                HumanRecencyGuard(),
                EmergencyPatternGuard(),
                SelfHealOwnershipGuard(),
                SyncWindowGuard(),
                IdempotencyGuard(),
                BlastRadiusGuard(),
                AutonomyGuard(),
                ApprovalGuard(),
            ]
        )

    def assess(self, ctx):
        findings = [
            result for guard in self.guards if (result := guard.check(ctx)) is not None
        ]
        refused = next((f for f in findings if f["decision"] == "REFUSED"), None)
        chosen = refused or next(iter(findings), None)
        return {
            "decision": chosen["decision"] if chosen else "ALLOWED",
            "guard": chosen["guard"] if chosen else None,
            "reason": "; ".join(f"{f['guard']}: {f['reason']}" for f in findings)
            or "All safety guards passed.",
            "evidence": findings,
        }
