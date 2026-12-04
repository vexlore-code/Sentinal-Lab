"""R14 Calibration Metrics, Post-Incident Review (PIR) Generator, and Operator Learning (pure stdlib)."""
from __future__ import annotations

from typing import Any

from .models import HistoryEvent, Incident, OperatorCorrection, to_bst_iso


class LearningEngine:
    """Measures calibration, generates Post-Incident Reviews, and tracks operator corrections."""

    @staticmethod
    def compute_calibration(incidents: list[Incident]) -> dict[str, Any]:
        total = len(incidents)
        if total == 0:
            return {
                "total_incidents": 0,
                "attribution_precision": 0.0,
                "correct_abstention_rate": 0.0,
                "evidence_path_validity": 0.0,
                "safety_refusal_count": 0,
                "prompt_injections_blocked": 0,
                "corrections_applied": 0,
                "per_incident": [],
            }

        attributed_count = 0
        valid_evidence_claims = 0
        abstained_count = 0
        calibrated_abstentions = 0
        safety_refusals = 0
        injections_blocked = 0
        corrections_applied = 0
        per_inc = []

        for inc in incidents:
            attr = inc.attribution
            has_attr = bool(attr and attr.attributed)
            has_metric_ev = bool(attr and any(e.kind == "metric" for e in attr.evidence_links))
            has_trace_or_log = bool(attr and any(e.kind in ("trace", "log") for e in attr.evidence_links))
            ev_valid = (has_metric_ev and has_trace_or_log) if has_attr else True

            if has_attr:
                attributed_count += 1
                if ev_valid:
                    valid_evidence_claims += 1
            else:
                abstained_count += 1
                if attr and attr.missing_evidence:
                    calibrated_abstentions += 1

            if inc.plan and inc.plan.refusal_guards:
                safety_refusals += 1
            if attr and attr.prompt_injections_detected:
                injections_blocked += len(attr.prompt_injections_detected)
            if attr and attr.operator_correction_applied:
                corrections_applied += 1

            per_inc.append({
                "incident_id": inc.id,
                "scenario_id": inc.scenario_id,
                "severity": inc.severity.value,
                "status": inc.status.value,
                "attributed": has_attr,
                "object": f"{attr.object_kind}/{attr.object_name}" if (attr and attr.object_name) else "UNATTRIBUTED",
                "evidence_valid": ev_valid,
                "safety_guards_triggered": len(inc.plan.refusal_guards) if inc.plan else 0,
                "injections_blocked": len(attr.prompt_injections_detected) if attr else 0,
            })

        evidence_validity = (valid_evidence_claims / attributed_count) if attributed_count else 1.0
        abstention_rate = (calibrated_abstentions / abstained_count) if abstained_count else 1.0

        return {
            "total_incidents": total,
            "attributed_incidents": attributed_count,
            "abstained_incidents": abstained_count,
            "attribution_precision": round(evidence_validity, 4),
            "correct_abstention_rate": round(abstention_rate, 4),
            "evidence_path_validity": round(evidence_validity, 4),
            "safety_refusal_count": safety_refusals,
            "prompt_injections_blocked": injections_blocked,
            "corrections_applied": corrections_applied,
            "per_incident": per_inc,
            "note": "Calibration scores are measured over the platform's persisted incident runs (evidence-path validity, calibrated abstention, and guardrail integrity).",
        }

    @staticmethod
    def generate_post_incident_review(
        incident: Incident,
        history: list[HistoryEvent],
        corrections: list[OperatorCorrection],
    ) -> str:
        """Generate a structured Markdown Post-Incident Review (PIR) from the event-sourced timeline."""
        attr = incident.attribution
        ind = incident.indicator
        br = incident.blast_radius
        ver = incident.verification
        clo = incident.closure

        lines = [
            f"# Post-Incident Review — {incident.id}: {incident.title}",
            "",
            f"- **Service:** `{incident.service}`",
            f"- **Severity:** `{incident.severity.value}` ({incident.severity_reason})",
            f"- **Current Status:** `{incident.status.value}` (Decision: `{incident.decision_state}`)",
            f"- **Detected (BST):** `{to_bst_iso(incident.created_at)}`",
            f"- **Error Budget Impact:** `{incident.error_budget_consumed_pct:.4f}%` consumed (`{incident.error_budget_remaining_pct:.4f}%` remaining)",
            "",
            "## 1. Executive Summary & SLO Impact",
        ]
        if ind:
            lines.extend([
                f"- **Objective:** `{ind.objective * 100:.2f}%` over `{ind.window_days}d` (`{ind.budgeting_method}`)",
                f"- **Raw Error Rate:** `{ind.raw_error_rate * 100:.2f}%` ({ind.raw_errors:,} / {ind.raw_requests:,})",
                f"- **User-Visible Error Rate:** `{ind.user_visible_error_rate * 100:.2f}%` ({ind.user_visible_errors:,} / {ind.user_visible_requests:,})",
                f"- **Burn Rate (5m):** `{ind.single_window_burn_rate}x` | **Firing Tiers:** `{ind.firing_tiers}`",
            ])
            if ind.exclusions_applied:
                lines.append("- **Exclusions Applied:**")
                for ex in ind.exclusions_applied:
                    lines.append(f"  - `{ex.rule_id}`: {ex.explanation} (without rule: {ex.error_rate_without_rule * 100:.2f}%, {ex.burn_rate_without_rule}x)")

        lines.extend(["", "## 2. Root Cause Attribution & Ruled-Out Alternatives"])
        if attr:
            lines.extend([
                f"- **Status:** `{attr.status_label}` | **Failure Mode:** `{attr.failure_mode}`",
                f"- **Object / Field:** `{attr.object_kind}/{attr.object_name}` -> `{attr.field}` (`{attr.previous_value}` -> `{attr.current_value}`)",
                f"- **Change Ref:** `{attr.change_event}` (source: `{attr.change_source}`, author: `{attr.author}`)",
                f"- **Narrative:** {attr.narrative}",
            ])
            if attr.ruled_out:
                lines.append("- **Ruled-Out Alternatives:**")
                for ro in attr.ruled_out:
                    lines.append(f"  - {ro}")
            if attr.prompt_injections_detected:
                lines.append(f"- **Security Note:** Blocked & flagged `{len(attr.prompt_injections_detected)}` prompt injection attempt(s) in untrusted telemetry/commits.")

        lines.extend(["", "## 3. Blast Radius"])
        if br:
            lines.extend([
                f"- **Scope:** `{br.scope_classification}`",
                f"- **Affected Services:** `{', '.join(br.affected_services)}`",
                f"- **Affected Routes:** `{', '.join(br.affected_routes)}`",
                f"- **Retry Amplification:** `{br.retry_amplification_factor}x` (load amplification `{br.load_amplification_factor}x`)",
            ])

        lines.extend(["", "## 4. Remediation, Verification & Closure"])
        if incident.plan:
            lines.append(f"- **Plan:** `{incident.plan.id}` (`{incident.plan.approval_state}`)")
            for a in incident.plan.actions:
                lines.append(f"  - `{a.ladder_level.value}` / `{a.action}` on `{a.target}` — safety: `{a.safety_decision}` (executed={a.executed})")
        if ver:
            lines.append(f"- **Verification:** `{ver.status}` (cause_removed={ver.cause_removed}, symptom_resolved={ver.symptom_resolved}, post_err={ver.post_action_error_rate * 100:.3f}%)")
        if clo:
            lines.append(f"- **Closure:** Closed by `{clo.actor}` ({clo.role}) at `{to_bst_iso(clo.closed_at)}` — {clo.recovery_summary}")

        lines.extend(["", "## 5. Decision Timeline (Event-Sourced Audit Log)"])
        for ev in history:
            lines.append(f"- `{ev.timestamp_bst}` **{ev.event_type}** (`{ev.actor}` / {ev.role}): {ev.note}")

        inc_corrs = [c for c in corrections if c.incident_id == incident.id]
        if inc_corrs:
            lines.extend(["", "## 6. Operator Corrections Captured for Future Learning"])
            for c in inc_corrs:
                lines.append(f"- `{c.id}` ({c.correction_type}): `{c.target_pattern}` — {c.rationale}")

        return "\n".join(lines) + "\n"
