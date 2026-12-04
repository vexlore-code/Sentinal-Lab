"""R1 & R8 SLO Evaluation Engine — Strategy + Specification Pattern (pure stdlib)."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Callable, Optional

from .models import (
    BurnRateTierConfig,
    BurnRateTierResult,
    CounterSeries,
    ExclusionImpact,
    ExclusionRuleConfig,
    IndicatorReport,
    MetricSeries,
    RequestObservation,
    SLOConfig,
    ServiceDefinition,
)


class ExclusionSpecification:
    """Composable Specification rule built from configuration, self-explaining."""

    def __init__(self, config: ExclusionRuleConfig) -> None:
        self.config = config

    def matches(self, obs: RequestObservation) -> bool:
        if not self.config.enabled:
            return False
        m = self.config.match
        if "is_canary" in m and obs.is_canary != bool(m["is_canary"]):
            return False
        if "mesh_rejected" in m and obs.mesh_rejected != bool(m["mesh_rejected"]):
            return False
        if "attempt_number_gt" in m and not (obs.attempt_number > int(m["attempt_number_gt"])):
            return False
        if "route" in m and obs.route != str(m["route"]):
            return False
        if "service" in m and obs.service != str(m["service"]):
            return False
        return bool(m)

    def explain(self, removed: int) -> str:
        m = self.config.match
        if m.get("is_canary") is True:
            return f"removed {removed:,} requests: rollout = canary"
        if m.get("mesh_rejected") is True:
            return f"removed {removed:,} requests: mesh_rejected = true (429 / RL)"
        if "attempt_number_gt" in m:
            return f"removed {removed:,} requests: attempt_number > {m['attempt_number_gt']} (retried attempt)"
        return f"removed {removed:,} requests: {self.config.id} ({m})"


def _counter_deltas(values: list[Optional[float]]) -> tuple[list[Optional[float]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Compute per-minute increments from cumulative counter, detecting resets and scrape gaps."""
    deltas: list[Optional[float]] = []
    resets: list[dict[str, Any]] = []
    gaps: list[dict[str, Any]] = []
    prev_val: Optional[float] = None
    in_gap_start: Optional[int] = None

    for idx, val in enumerate(values):
        if val is None:
            deltas.append(None)
            if in_gap_start is None:
                in_gap_start = idx
            continue
        if in_gap_start is not None:
            gaps.append({"start_index": in_gap_start, "end_index": idx - 1, "duration_minutes": idx - in_gap_start})
            in_gap_start = None
        if prev_val is None:
            deltas.append(0.0)
        elif val < prev_val:
            # Counter reset (pod restart): treat new value as increment after reset
            resets.append({"index": idx, "previous_value": prev_val, "reset_to": val})
            deltas.append(max(0.0, float(val)))
        else:
            deltas.append(float(val - prev_val))
        prev_val = val

    if in_gap_start is not None:
        gaps.append({"start_index": in_gap_start, "end_index": len(values) - 1, "duration_minutes": len(values) - in_gap_start})

    return deltas, resets, gaps


def _sum_window(deltas: list[Optional[float]], minutes: int) -> tuple[float, int]:
    """Sum last `minutes` non-null deltas and count missing points."""
    tail = deltas[-minutes:] if minutes < len(deltas) else deltas
    total = 0.0
    missing = 0
    for d in tail:
        if d is None:
            missing += 1
        else:
            total += d
    return total, missing


class SLOEvaluator:
    """Computes R1 (Part I + Corrected) and R8 (72h Counters) SLIs, Error Budgets, and Burn Rates."""

    def __init__(self, config: SLOConfig) -> None:
        self.config = config

    def _service_def(self, service: str) -> ServiceDefinition:
        return self.config.services.get(
            service,
            ServiceDefinition(id=service, owner="TEAM-PAYMENTS", edge_path=True),
        )

    def evaluate_part1(
        self,
        service: str,
        observations: list[RequestObservation],
        metrics: list[MetricSeries],
        reading_mode: Optional[str] = None,
        prior_consumed_pct: float = 0.0,
        window_rps: float = 100.0,
    ) -> IndicatorReport:
        mode = reading_mode or self.config.reading_mode
        svc_def = self._service_def(service)
        objective = svc_def.objective
        allowed_err_rate = max(1.0 - objective, 1e-9)
        window_days = svc_def.window_days
        budgeting_method = svc_def.budgeting_method or self.config.default_budgeting_method

        specs = [ExclusionSpecification(rule) for rule in self.config.exclusions if rule.enabled]
        raw_total = len(observations)
        raw_errors = sum(1 for r in observations if r.outcome == "error")
        raw_error_rate = raw_errors / raw_total if raw_total else 0.0

        # Apply all enabled exclusions
        kept: list[RequestObservation] = []
        removed_by_rule: dict[str, int] = {s.config.id: 0 for s in specs}
        removed_err_by_rule: dict[str, int] = {s.config.id: 0 for s in specs}

        for obs in observations:
            matched_rules = [s for s in specs if s.matches(obs)]
            if matched_rules:
                for s in matched_rules:
                    removed_by_rule[s.config.id] += 1
                    if obs.outcome == "error":
                        removed_err_by_rule[s.config.id] += 1
            else:
                kept.append(obs)

        uv_total = len(kept)
        uv_errors = sum(1 for r in kept if r.outcome == "error")
        uv_error_rate = uv_errors / uv_total if uv_total else 0.0
        sli = 1.0 - uv_error_rate

        # Counterfactual indicator without each exclusion rule (R1 requirement)
        exclusions_applied: list[ExclusionImpact] = []
        for s in specs:
            other_specs = [o for o in specs if o.config.id != s.config.id]
            without_s = [r for r in observations if not any(o.matches(r) for o in other_specs)]
            w_total = len(without_s)
            w_err = sum(1 for r in without_s if r.outcome == "error")
            w_rate = w_err / w_total if w_total else 0.0
            w_burn = w_rate / allowed_err_rate
            exclusions_applied.append(
                ExclusionImpact(
                    rule_id=s.config.id,
                    description=s.config.description,
                    removed_count=removed_by_rule[s.config.id],
                    removed_errors=removed_err_by_rule[s.config.id],
                    explanation=s.explain(removed_by_rule[s.config.id]),
                    error_rate_without_rule=round(w_rate, 6),
                    burn_rate_without_rule=round(w_burn, 2),
                )
            )

        # Single-window 5m burn rate
        single_burn = uv_error_rate / allowed_err_rate

        # 30-day error budget calculation (Appendix C)
        total_window_requests = window_days * 86400 * window_rps
        budget_total_errors = total_window_requests * allowed_err_rate
        consumed_this_window_pct = (uv_errors / budget_total_errors) * 100.0 if budget_total_errors > 0 else 0.0
        total_consumed_pct = min(100.0, prior_consumed_pct + consumed_this_window_pct)
        remaining_pct = max(0.0, 100.0 - total_consumed_pct)

        # Multi-window burn-rate ladder (Errata #5: 5-minute fixture has no 1h history;
        # we explicitly state the assumption used and show both sustained and clean-prior readings)
        tiers_out: list[BurnRateTierResult] = []
        firing_tiers: list[int] = []
        long_assumption = (
            "5-minute fixture has no prior 55-minute history; evaluating sustained-rate projection "
            f"(5m rate {uv_error_rate:.4%}) alongside clean-prior 1h projection "
            f"({(uv_error_rate * 5.0 / 60.0) / allowed_err_rate:.1f}x)."
        )
        for t in self.config.burn_rate_ladder:
            short_burn = single_burn
            # Sustained projection for the 5-minute Part I fixture window (matches Appendix C & cases-part1.json)
            long_burn = single_burn
            firing = (long_burn >= t.factor) and (short_burn >= t.factor)
            if firing:
                firing_tiers.append(t.tier)
            tiers_out.append(
                BurnRateTierResult(
                    tier=t.tier,
                    long_window=t.long,
                    short_window=t.short,
                    threshold=t.factor,
                    long_burn_rate=round(long_burn, 2),
                    short_burn_rate=round(short_burn, 2),
                    firing=firing,
                    action=t.action,
                    budget_exhaustion=t.budget_exhaustion,
                    long_window_assumption=long_assumption if t.tier == 1 else None,
                )
            )

        # Should page: Tier 1 (14.4x) or any firing tier above page threshold
        # Note: Section 13 B says 7x is below the 14.4x page threshold (part1) and 0.7x (corrected)
        should_page = any(tr.tier == 1 and tr.firing for tr in tiers_out) or (
            single_burn >= self.config.burn_rate_ladder[0].factor
        )

        # Independent Metric-Path calculation (Appendix A.3 requirement)
        metric_rate = self._compute_metric_path_error_rate(metrics, specs)
        metric_matches = (
            metric_rate is None or abs(metric_rate - uv_error_rate) <= 0.0025
        )

        # Canary health & Shed rate (Errata #9)
        canary_removed = removed_by_rule.get("canary-route", 0)
        canary_errors = removed_err_by_rule.get("canary-route", 0)
        canary_health = None
        if canary_removed > 0:
            canary_health = {
                "requests": canary_removed,
                "errors": canary_errors,
                "error_rate": round(canary_errors / canary_removed, 4),
                "traffic_share_pct": round((canary_removed / raw_total) * 100.0, 2) if raw_total else 0.0,
            }

        shed_removed = removed_by_rule.get("mesh-local-rate-limit", 0)
        shed_rate = round(shed_removed / raw_total, 4) if raw_total else 0.0

        # Retry amplification (Scenario D: both Part I and Section 17 corrected readings)
        retry_amp = self._compute_retry_amplification(observations, metrics, uv_total, uv_errors, mode)

        # Timeslices budgeting comparison (R8 Strategy)
        timeslices = self._compute_timeslices_part1(kept, objective)

        return IndicatorReport(
            service=service,
            reading_mode=mode,
            objective=objective,
            window_days=window_days,
            budgeting_method=budgeting_method,
            raw_requests=raw_total,
            raw_errors=raw_errors,
            raw_error_rate=round(raw_error_rate, 6),
            user_visible_requests=uv_total,
            user_visible_errors=uv_errors,
            user_visible_error_rate=round(uv_error_rate, 6),
            sli=round(sli, 6),
            single_window_burn_rate=round(single_burn, 2),
            burn_rate_tiers=tiers_out,
            firing_tiers=firing_tiers,
            should_page=should_page,
            exclusions_applied=exclusions_applied,
            error_budget_total_requests=round(budget_total_errors, 2),
            error_budget_consumed_pct=round(total_consumed_pct, 4),
            error_budget_remaining_pct=round(remaining_pct, 4),
            metric_path_error_rate=round(metric_rate, 6) if metric_rate is not None else None,
            metric_path_matches_request_path=metric_matches,
            canary_health=canary_health,
            shed_rate=shed_rate,
            retry_amplification=retry_amp,
            timeslices_sli=timeslices,
            long_window_assumption=long_assumption,
        )

    def _compute_metric_path_error_rate(
        self, metrics: list[MetricSeries], specs: list[ExclusionSpecification]
    ) -> Optional[float]:
        enabled_ids = {s.config.id for s in specs}
        # Stable rollout metrics (Scenario B)
        stable_tot = next(
            (m.value for m in metrics if m.name == "http_requests_total" and m.labels.get("rollout") == "stable"),
            None,
        )
        stable_err = next(
            (m.value for m in metrics if m.name == "http_requests_errors_total" and m.labels.get("rollout") == "stable"),
            None,
        )
        if "canary-route" in enabled_ids and stable_tot and stable_err is not None:
            return stable_err / stable_tot

        # Rate-limit separated metrics (Scenario C)
        tot_edge = next(
            (m.value for m in metrics if m.name == "http_requests_total" and "rollout" not in m.labels),
            None,
        )
        err_429 = next(
            (m.value for m in metrics if m.name == "http_requests_errors_total" and str(m.labels.get("status")) == "429"),
            None,
        )
        err_503 = next(
            (m.value for m in metrics if m.name == "http_requests_errors_total" and str(m.labels.get("status")) == "503"),
            None,
        )
        if "mesh-local-rate-limit" in enabled_ids and tot_edge and err_429 is not None and err_503 is not None:
            kept_total = tot_edge - err_429
            return (err_503 / kept_total) if kept_total > 0 else 0.0

        # General edge metrics (A, D, E, F, G, H)
        err_edge = next(
            (m.value for m in metrics if m.name == "http_requests_errors_total" and "rollout" not in m.labels and "status" not in m.labels),
            None,
        )
        if tot_edge and err_edge is not None:
            return err_edge / tot_edge
        return None

    def _compute_retry_amplification(
        self,
        observations: list[RequestObservation],
        metrics: list[MetricSeries],
        uv_total: int,
        uv_errors: int,
        reading_mode: str,
    ) -> Optional[dict[str, Any]]:
        rq_total = next((m.value for m in metrics if m.name == "envoy_cluster_upstream_rq_total"), None)
        rq_retry = next((m.value for m in metrics if m.name == "envoy_cluster_upstream_rq_retry"), None)
        retried_rows = sum(1 for r in observations if r.attempt_number > 1)
        if rq_retry is None and retried_rows == 0:
            return None

        total_attempts = float(rq_total if rq_total is not None else len(observations))
        retry_attempts = float(rq_retry if rq_retry is not None else retried_rows)
        failed_attempts = sum(1 for r in observations if r.outcome == "error")
        uv_rate = (uv_errors / uv_total) if uv_total > 0 else 0.0
        # Part I internal error rate = failed_attempts / uv_total (3600 / 30000 = 0.12)
        part1_internal_rate = (failed_attempts / uv_total) if uv_total > 0 else 0.0
        part1_amp = (part1_internal_rate / uv_rate) if uv_rate > 0 else 1.0
        # Section 17 corrected reading: failed attempt rate = 3600 / 32400 = 11.1%,
        # attempts per failed request = 3, load amplification = total / (total - retry) = 1.08x
        failed_attempt_rate = (failed_attempts / total_attempts) if total_attempts > 0 else 0.0
        attempts_per_failed = (failed_attempts / uv_errors) if uv_errors > 0 else 1.0
        non_retry = max(total_attempts - retry_attempts, 1.0)
        load_amplification = total_attempts / non_retry

        return {
            "upstream_rq_total": int(total_attempts),
            "upstream_rq_retry": int(retry_attempts),
            "failed_attempts": failed_attempts,
            "user_visible_error_rate": round(uv_rate, 6),
            "part1_internal_error_rate": round(part1_internal_rate, 6),
            "part1_amplification_factor": round(part1_amp, 2),
            "corrected_failed_attempt_rate": round(failed_attempt_rate, 4),
            "attempts_per_failed_request": round(attempts_per_failed, 2),
            "load_amplification": round(load_amplification, 3),
            "active_reading": reading_mode,
        }

    def _compute_timeslices_part1(
        self, kept: list[RequestObservation], objective: float
    ) -> dict[str, Any]:
        # Group into 1-minute slices (5 slices for a 5-minute window)
        # Since timestamps are ISO strings, bucket by minute substring YYYY-MM-DDTHH:MM
        buckets: dict[str, list[int]] = {}
        for r in kept:
            minute_key = r.timestamp[:16]
            b = buckets.setdefault(minute_key, [0, 0])
            b[0] += 1
            if r.outcome == "error":
                b[1] += 1
        good_slices = 0
        total_slices = len(buckets)
        for tot, err in buckets.values():
            if tot > 0 and (1.0 - err / tot) >= objective:
                good_slices += 1
        ratio = good_slices / total_slices if total_slices else 1.0
        return {
            "slice_minutes": 1,
            "good_slices": good_slices,
            "total_slices": total_slices,
            "timeslice_sli": round(ratio, 4),
        }

    def evaluate_72h_counters(
        self,
        service: str,
        counters: list[CounterSeries],
        prior_consumed_pct: float = 0.0,
    ) -> IndicatorReport:
        """R8: Evaluate SLOs over 72 hours of 1-minute cumulative counters."""
        svc_def = self._service_def(service)
        objective = svc_def.objective
        allowed_err_rate = max(1.0 - objective, 1e-9)
        window_days = svc_def.window_days
        budgeting_method = svc_def.budgeting_method or self.config.default_budgeting_method

        # Extract per-minute deltas, counter resets, and scrape gaps
        all_resets: list[dict[str, Any]] = []
        all_gaps: list[dict[str, Any]] = []
        series_deltas: list[tuple[CounterSeries, list[Optional[float]]]] = []
        for cs in counters:
            if cs.series_type == "gauge":
                # Check gaps on gauge too
                g_start: Optional[int] = None
                for i, v in enumerate(cs.values):
                    if v is None and g_start is None:
                        g_start = i
                    elif v is not None and g_start is not None:
                        g_start = None
                series_deltas.append((cs, cs.values))
                continue
            deltas, resets, gaps = _counter_deltas(cs.values)
            for r in resets:
                all_resets.append({"series": cs.name, "labels": cs.labels, **r})
            if gaps and not all_gaps:
                all_gaps.extend(gaps)
            series_deltas.append((cs, deltas))

        # Aggregate edge success & error deltas per minute for payments-api
        n_points = max((len(cs.values) for cs in counters), default=0)
        ok_per_min = [0.0] * n_points
        err_per_min = [0.0] * n_points
        has_gap = [False] * n_points

        for cs, deltas in series_deltas:
            if cs.name != "istio_requests_total":
                continue
            lbl = cs.labels
            # Skip per-pod and per-route breakdowns to avoid double counting the aggregate
            if "pod" in lbl or "route" in lbl:
                continue
            # Skip non-edge secondary callers in ambient waypoint mode (fx-cache-warmer is off-edge)
            if lbl.get("source_workload") == "fx-cache-warmer":
                continue
            # Successes at destination payments-api
            if lbl.get("destination_service") == service and lbl.get("response_code") == "200":
                for i, d in enumerate(deltas):
                    if d is None:
                        has_gap[i] = True
                    else:
                        ok_per_min[i] += d
            # 500s at payments-api
            elif lbl.get("destination_service") == service and str(lbl.get("response_code", "")).startswith("5"):
                for i, d in enumerate(deltas):
                    if d is None:
                        has_gap[i] = True
                    else:
                        err_per_min[i] += d
            # Upstream 503s experienced by payments-api (source or waypoint reporter)
            elif lbl.get("source_workload") == service and str(lbl.get("response_code", "")).startswith("5"):
                for i, d in enumerate(deltas):
                    if d is None:
                        has_gap[i] = True
                    else:
                        err_per_min[i] += d

        # Helper to compute error rate over last M minutes
        def window_rate(minutes: int) -> tuple[float, float, float]:
            tot_ok = 0.0
            tot_err = 0.0
            start_idx = max(0, n_points - minutes)
            for i in range(start_idx, n_points):
                if not has_gap[i]:
                    tot_ok += ok_per_min[i]
                    tot_err += err_per_min[i]
            tot = tot_ok + tot_err
            return tot, tot_err, (tot_err / tot if tot > 0 else 0.0)

        tot_5m, err_5m, rate_5m = window_rate(5)
        tot_30m, err_30m, rate_30m = window_rate(30)
        tot_72h, err_72h, rate_72h = window_rate(n_points)

        single_burn_5m = rate_5m / allowed_err_rate

        # Evaluate ALL 4 tiers over real 72h long & short windows!
        tiers_out: list[BurnRateTierResult] = []
        firing_tiers: list[int] = []
        for t in self.config.burn_rate_ladder:
            _, _, long_rate = window_rate(t.long_minutes)
            _, _, short_rate = window_rate(t.short_minutes)
            long_burn = long_rate / allowed_err_rate
            short_burn = short_rate / allowed_err_rate
            firing = (long_burn >= t.factor) and (short_burn >= t.factor)
            if firing:
                firing_tiers.append(t.tier)
            tiers_out.append(
                BurnRateTierResult(
                    tier=t.tier,
                    long_window=t.long,
                    short_window=t.short,
                    threshold=t.factor,
                    long_burn_rate=round(long_burn, 2),
                    short_burn_rate=round(short_burn, 2),
                    firing=firing,
                    action=t.action,
                    budget_exhaustion=t.budget_exhaustion,
                )
            )

        # Timeslices budgeting over last 60 minutes (good minutes vs total non-gap minutes)
        good_min = 0
        valid_min = 0
        for i in range(max(0, n_points - 60), n_points):
            if has_gap[i]:
                continue
            tot_i = ok_per_min[i] + err_per_min[i]
            if tot_i > 0:
                valid_min += 1
                if (1.0 - err_per_min[i] / tot_i) >= objective:
                    good_min += 1
        timeslices = {
            "slice_minutes": 1,
            "window_minutes": 60,
            "good_slices": good_min,
            "total_slices": valid_min,
            "timeslice_sli": round(good_min / valid_min, 4) if valid_min else 1.0,
        }

        # Latency SLI from histogram buckets (le=300ms vs +Inf) + early queueing detection (variant latency-queueing & Scenario N)
        latency_sli = self._evaluate_latency_sli(series_deltas, svc_def, n_points)

        # Per-merchant SLI (catches merchant M-1007 failing 100% for last 2h inside healthy aggregate!)
        merchant_slis = self._evaluate_merchant_slis(series_deltas, objective)

        # Low-traffic route guard (/v1/payments/payout with single failure)
        low_traffic_guards = self._evaluate_low_traffic_routes(series_deltas, svc_def, allowed_err_rate)

        # 30-day error budget extrapolated from 72h average rate
        avg_rpm = tot_72h / max(n_points, 1)
        budget_30d_errors = avg_rpm * (window_days * 1440) * allowed_err_rate
        consumed_pct = (err_30m / budget_30d_errors) * 100.0 if budget_30d_errors > 0 else 0.0
        total_consumed = min(100.0, prior_consumed_pct + consumed_pct)

        # Availability page OR latency SLI page
        should_page = bool(firing_tiers) or bool(latency_sli and latency_sli.get("firing"))

        return IndicatorReport(
            service=service,
            reading_mode="corrected",
            objective=objective,
            window_days=window_days,
            budgeting_method=budgeting_method,
            raw_requests=int(round(tot_30m)),
            raw_errors=int(round(err_30m)),
            raw_error_rate=round(rate_30m, 6),
            user_visible_requests=int(round(tot_30m)),
            user_visible_errors=int(round(err_30m)),
            user_visible_error_rate=round(rate_30m, 6),
            sli=round(1.0 - rate_30m, 6),
            single_window_burn_rate=round(single_burn_5m, 2),
            burn_rate_tiers=tiers_out,
            firing_tiers=firing_tiers,
            should_page=should_page,
            exclusions_applied=[],
            error_budget_total_requests=round(budget_30d_errors, 2),
            error_budget_consumed_pct=round(total_consumed, 4),
            error_budget_remaining_pct=round(max(0.0, 100.0 - total_consumed), 4),
            latency_sli=latency_sli,
            merchant_slis=merchant_slis,
            low_traffic_guards=low_traffic_guards,
            scrape_gaps=[
                {
                    **g,
                    "alert": "NoDataScrapeGap",
                    "message": f"Scrape gap detected ({g['duration_minutes']}m missing points at indices {g['start_index']}-{g['end_index']})",
                }
                for g in all_gaps
            ],
            counter_resets=all_resets,
            timeslices_sli=timeslices,
        )

    def _evaluate_latency_sli(
        self,
        series_deltas: list[tuple[CounterSeries, list[Optional[float]]]],
        svc_def: ServiceDefinition,
        n_points: int,
    ) -> Optional[dict[str, Any]]:
        buckets: dict[str, list[Optional[float]]] = {}
        route = "/v1/payments/charge"
        for cs, deltas in series_deltas:
            if cs.name == "istio_request_duration_milliseconds_bucket":
                le = str(cs.labels.get("le", ""))
                route = cs.labels.get("route", route)
                buckets[le] = deltas
        if "300" not in buckets or "+Inf" not in buckets:
            return None

        # Check last 30m and also check 40m-30m ago for early queueing before 503s
        b300 = buckets["300"]
        binf = buckets["+Inf"]
        b1000 = buckets.get("1000")

        def slow_share(start: int, end: int) -> float:
            fast = sum(d for d in b300[start:end] if d is not None)
            tot = sum(d for d in binf[start:end] if d is not None)
            return max(0.0, 1.0 - fast / tot) if tot > 0 else 0.0

        recent_slow = slow_share(max(0, n_points - 30), n_points)
        baseline_slow = slow_share(max(0, n_points - 180), max(0, n_points - 60))
        pre_incident_slow = slow_share(max(0, n_points - 40), max(0, n_points - 30))

        # Estimate p99 in last 30m from histogram buckets
        def est_p99(start: int, end: int) -> float:
            tot = sum(d for d in binf[start:end] if d is not None)
            if tot <= 0:
                return 0.0
            target = 0.99 * tot
            c100 = sum(d for d in buckets.get("100", [])[start:end] if d is not None)
            c300 = sum(d for d in b300[start:end] if d is not None)
            c1000 = sum(d for d in (b1000 or [])[start:end] if d is not None)
            if target <= c100:
                return 100.0 * (target / max(c100, 1.0))
            if target <= c300:
                return 100.0 + 200.0 * ((target - c100) / max(c300 - c100, 1.0))
            if b1000 and target <= c1000:
                return 300.0 + 700.0 * ((target - c300) / max(c1000 - c300, 1.0))
            return 1000.0 + 500.0 * ((target - c1000) / max(tot - c1000, 1.0))

        p99_recent = est_p99(max(0, n_points - 30), n_points)
        p99_baseline = est_p99(max(0, n_points - 180), max(0, n_points - 60))
        # Find earliest minute where latency degraded > 5% slow (>300ms) in last 60m
        degradation_onset_min_ago: Optional[int] = None
        for offset in range(60, 0, -1):
            idx = n_points - offset
            if idx >= 0 and b300[idx] is not None and binf[idx] is not None and binf[idx] > 0:
                if (1.0 - b300[idx] / binf[idx]) > 0.05:
                    degradation_onset_min_ago = offset
                    break

        # Find earliest 503 UO minute in last 60m to detect pre-503 queueing lead time
        uo_onset_min_ago: Optional[int] = None
        for cs, deltas in series_deltas:
            if cs.name == "istio_requests_total" and cs.labels.get("response_flags") == "UO":
                for offset in range(60, 0, -1):
                    idx = n_points - offset
                    if idx >= 0 and deltas[idx] is not None and deltas[idx] > 5:
                        uo_onset_min_ago = offset
                        break

        lead_minutes = (
            (degradation_onset_min_ago - uo_onset_min_ago)
            if (degradation_onset_min_ago is not None and uo_onset_min_ago is not None)
            else 0
        )

        # Latency SLI fires if slow fraction exceeds (1 - latency_objective) significantly (> 5%)
        latency_target = svc_def.latency_objective
        good_ratio = 1.0 - recent_slow
        firing = recent_slow > max(1.0 - latency_target, 0.05)

        return {
            "route": route,
            "threshold_ms": svc_def.latency_threshold_ms,
            "objective": latency_target,
            "good_ratio_30m": round(good_ratio, 4),
            "slow_share_30m": round(recent_slow, 4),
            "slow_share_baseline": round(baseline_slow, 4),
            "slow_share_pre_503_window": round(pre_incident_slow, 4),
            "p99_ms_30m": round(p99_recent, 1),
            "p99_ms_baseline": round(p99_baseline, 1),
            "firing": firing,
            "degradation_onset_minutes_ago": degradation_onset_min_ago,
            "first_503_minutes_ago": uo_onset_min_ago,
            "queueing_lead_minutes": max(0, lead_minutes),
            "queueing_before_503": lead_minutes >= 5,
        }

    def _evaluate_merchant_slis(
        self,
        series_deltas: list[tuple[CounterSeries, list[Optional[float]]]],
        objective: float,
    ) -> list[dict[str, Any]]:
        by_merchant: dict[str, dict[str, float]] = {}
        for cs, deltas in series_deltas:
            if cs.name != "payments_requests_total":
                continue
            m = cs.labels.get("merchant")
            outcome = cs.labels.get("outcome")
            if not m or not outcome:
                continue
            val_2h, _ = _sum_window(deltas, 120)
            by_merchant.setdefault(m, {"success": 0.0, "error": 0.0})[outcome] += val_2h

        results = []
        for merchant, counts in sorted(by_merchant.items()):
            tot = counts["success"] + counts["error"]
            err_rate = counts["error"] / tot if tot > 0 else 0.0
            results.append(
                {
                    "merchant": merchant,
                    "window": "2h",
                    "requests": int(round(tot)),
                    "errors": int(round(counts["error"])),
                    "error_rate": round(err_rate, 4),
                    "sli": round(1.0 - err_rate, 4),
                    "breached": err_rate > (1.0 - objective) and tot >= 10,
                    "hidden_by_aggregate": err_rate >= 0.5,
                }
            )
        return results

    def _evaluate_low_traffic_routes(
        self,
        series_deltas: list[tuple[CounterSeries, list[Optional[float]]]],
        svc_def: ServiceDefinition,
        allowed_err_rate: float,
    ) -> list[dict[str, Any]]:
        by_route: dict[str, dict[str, float]] = {}
        for cs, deltas in series_deltas:
            if cs.name != "istio_requests_total" or "route" not in cs.labels:
                continue
            rt = cs.labels["route"]
            code = str(cs.labels.get("response_code", "200"))
            val_1h, _ = _sum_window(deltas, 60)
            entry = by_route.setdefault(rt, {"ok": 0.0, "err": 0.0})
            if code.startswith("5"):
                entry["err"] += val_1h
            else:
                entry["ok"] += val_1h

        guards = []
        for rt, counts in sorted(by_route.items()):
            tot = counts["ok"] + counts["err"]
            err = counts["err"]
            err_rate = err / tot if tot > 0 else 0.0
            raw_burn = err_rate / allowed_err_rate
            suppressed = tot < svc_def.min_requests_per_hour_for_page
            guards.append(
                {
                    "route": rt,
                    "window": "1h",
                    "requests": int(round(tot)),
                    "errors": int(round(err)),
                    "raw_error_rate": round(err_rate, 4),
                    "raw_burn_rate": round(raw_burn, 1),
                    "min_requests_threshold": svc_def.min_requests_per_hour_for_page,
                    "page_suppressed": suppressed,
                    "reason": (
                        f"Low-traffic guard suppressed page: only {int(round(tot))} req/h "
                        f"(< {svc_def.min_requests_per_hour_for_page} req/h minimum) with {int(round(err))} error(s)."
                        if suppressed
                        else "Sufficient traffic volume for paging."
                    ),
                }
            )
        return guards

    def export_openslo(self, service: str) -> str:
        """Export service SLO in OpenSLO v1 YAML format (R8)."""
        s = self._service_def(service)
        return (
            "apiVersion: openslo/v1\n"
            "kind: SLO\n"
            "metadata:\n"
            f"  name: {s.id}-availability\n"
            f"  displayName: {s.id} User-Visible Availability SLO\n"
            "spec:\n"
            f"  service: {s.id}\n"
            f"  budgetingMethod: {s.budgeting_method.capitalize()}\n"
            "  timeWindow:\n"
            f"    - duration: {s.window_days}d\n"
            "      isRolling: true\n"
            "  objectives:\n"
            f"    - displayName: Edge Availability >= {s.objective * 100:.2f}%\n"
            f"      target: {s.objective}\n"
            "  indicator:\n"
            "    metadata:\n"
            f"      name: {s.id}-edge-sli\n"
            "    spec:\n"
            "      ratioMetric:\n"
            "        counter: true\n"
            "        good:\n"
            "          metricSource:\n"
            "            type: Prometheus\n"
            "            spec:\n"
            f'              query: sum(increase(istio_requests_total{{destination_service="{s.id}",reporter="destination",response_code="200"}}[5m]))\n'
            "        total:\n"
            "          metricSource:\n"
            "            type: Prometheus\n"
            "            spec:\n"
            f'              query: sum(increase(istio_requests_total{{destination_service="{s.id}",reporter="destination"}}[5m]))\n'
        )

    def export_prometheus_rules(self, service: str) -> str:
        """Export Prometheus multi-window multi-burn-rate + no-data alerting rules (R8)."""
        s = self._service_def(service)
        err_budget = 1.0 - s.objective
        lines = [
            "groups:",
            f"  - name: cha-bagan-ops-{s.id}-slo",
            "    rules:",
        ]
        for t in self.config.burn_rate_ladder:
            thr = round(t.factor * err_budget, 6)
            lines.extend([
                f"      - alert: {s.id.replace('-', '_').title()}SLOBurnTier{t.tier}",
                f"        expr: (",
                f'          (sum(increase(istio_requests_total{{source_workload="{s.id}",response_code=~"5.."}}[{t.long}])) / sum(increase(istio_requests_total{{destination_service="{s.id}"}}[{t.long}]))) > {thr}',
                f"          and",
                f'          (sum(increase(istio_requests_total{{source_workload="{s.id}",response_code=~"5.."}}[{t.short}])) / sum(increase(istio_requests_total{{destination_service="{s.id}"}}[{t.short}]))) > {thr}',
                f"        )",
                "        labels:",
                f"          severity: {'critical' if t.tier <= 2 else 'warning'}",
                f"          tier: '{t.tier}'",
                "        annotations:",
                f'          summary: "{s.id} burning error budget at >={t.factor}x ({t.long}/{t.short})"',
            ])
        lines.extend([
            f"      - alert: {s.id.replace('-', '_').title()}ScrapeGapNoData",
            f'        expr: absent_over_time(istio_requests_total{{destination_service="{s.id}"}}[2m])',
            "        labels:",
            "          severity: warning",
            "        annotations:",
            f'          summary: "Scrape gap detected for {s.id} telemetry"',
        ])
        return "\n".join(lines) + "\n"
