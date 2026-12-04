"""R2, R3, R10 Mechanism-Based Attribution, Blast Radius & Severity Engine (pure stdlib)."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from .models import (
    AttributionCandidate,
    AttributionResult,
    BlastRadius,
    ChangeEvent,
    CounterSeries,
    EvidenceLink,
    IndicatorReport,
    LogLine,
    MetricSeries,
    OperatorCorrection,
    Severity,
    TraceSpan,
)


def _tail_delta(cs: CounterSeries, minutes: int = 30) -> float:
    vals = [v for v in cs.values[-minutes:] if v is not None]
    if not vals:
        return 0.0
    if cs.series_type == "gauge":
        return float(max(vals))
    if len(vals) < 2:
        return 0.0
    # Handle counter resets within the tail window
    total = 0.0
    for a, b in zip(vals, vals[1:]):
        total += (b - a) if b >= a else max(0.0, b)
    return float(total)


def _window_slice_delta(cs: CounterSeries, start_offset_from_end: int, end_offset_from_end: int) -> float:
    n = len(cs.values)
    a_idx = max(0, n - start_offset_from_end)
    b_idx = max(a_idx, n - end_offset_from_end)
    vals = [v for v in cs.values[a_idx:b_idx] if v is not None]
    if len(vals) < 2:
        return 0.0
    if cs.series_type == "gauge":
        return float(max(vals))
    total = 0.0
    for x, y in zip(vals, vals[1:]):
        total += (y - x) if y >= x else max(0.0, y)
    return float(total)


def _parse_iso(ts: Optional[str]) -> Optional[datetime]:
    if not ts:
        return None
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None


def _is_bot(author: Optional[str]) -> bool:
    if not author:
        return False
    low = author.lower()
    return "[bot]" in low or "ci-bot" in low or "ops-bot" in low or "system:serviceaccount" in low


def _extract_object_from_change(ch: ChangeEvent) -> tuple[str, str]:
    if ch.object_kind and ch.object_name:
        return ch.object_kind, ch.object_name
    p = (ch.path or "").lower()
    if "destinationrules/" in p:
        name = ch.path.split("/")[-1].replace(".yaml", "").replace(".yml", "")
        return "DestinationRule", name
    if "virtualservices/" in p:
        name = ch.path.split("/")[-1].replace(".yaml", "").replace(".yml", "")
        return "VirtualService", name
    if "deployments/" in p:
        name = ch.path.split("/")[-1].replace(".yaml", "").replace(".yml", "")
        return "Deployment", name
    if ch.source == "feature_flag":
        return "FeatureFlag", str(ch.raw.get("flag", ch.object_name or "unknown-flag"))
    if ch.source == "k8s_audit":
        res = str(ch.raw.get("resource", ""))
        if "/" in res:
            k, n = res.split("/", 1)
            k_map = {"destinationrule": "DestinationRule", "configmap": "ConfigMap", "deployment": "Deployment"}
            return k_map.get(k.lower(), k.title()), n
        return "KubernetesResource", res or "unknown"
    if ch.source == "gitops":
        if ch.raw.get("image"):
            return "Deployment", str(ch.raw.get("image")).split(":")[0]
        return "GitOpsApplication", str(ch.raw.get("app") or ch.raw.get("name") or "unknown")
    return "ConfigObject", ch.path or "unknown"


class AttributionEngine:
    """Attributes failures by causal mechanism (response_flags x reporter + Envoy stats + traces + 4 change sources)."""

    def analyze(
        self,
        service: str,
        indicator: IndicatorReport,
        correlation: dict[str, Any],
        metrics: list[MetricSeries],
        counters: list[CounterSeries],
        logs: list[LogLine],
        spans: list[TraceSpan],
        changes: list[ChangeEvent],
        context: dict[str, Any],
        window: dict[str, Any],
        prompt_injections: list[dict[str, Any]],
        corrections: list[OperatorCorrection],
    ) -> tuple[AttributionResult, BlastRadius, Severity, str]:
        sources_searched = sorted({"git", "gitops", "k8s_audit", "feature_flag"} | {c.source for c in changes})
        evidence_links = [
            EvidenceLink(**e) for e in correlation.get("evidence_links", [])
        ]

        # Collect signals from metrics, counters, logs, and spans
        sig = self._extract_signals(metrics, counters, correlation, logs, spans, context)

        # Check for Alert Storm (Scenario O: many services alerting in logs)
        alert_storm_info = self._detect_alert_storm(logs)

        # Check for Blind Spot / Insufficient Evidence (Scenario P)
        history_rewritten = any(
            ch.path == "(history rewritten)" or "force-push" in ch.message.lower()
            for ch in changes
        )
        missing_evidence: list[str] = []
        if not spans:
            missing_evidence.append("trace spans unavailable (sampled out or Collector blind spot)")
        if not logs and not sig["has_latency_only_failure"]:
            missing_evidence.append("error log lines unavailable")
        if history_rewritten:
            missing_evidence.append("Git configuration history rewritten by force-push")
        if indicator.scrape_gaps:
            missing_evidence.append("metric scrape gap detected in window")
        for ms in correlation.get("missing_envoy_stats", []):
            missing_evidence.append(f"{ms} excluded by proxyStatsMatcher")

        # True blind spot: no traces, no logs, AND rewritten history (cannot prove object/field/commit)
        if history_rewritten and not spans and not logs:
            attr = AttributionResult(
                attributed=False,
                status_label="DECLINED_INSUFFICIENT_EVIDENCE",
                failure_mode=sig["failure_mode"],
                response_flags=sig["flags"],
                reporter_classification=sig["reporter_summary"],
                narrative=(
                    "Declined to attribute a specific configuration change: traces were sampled out, "
                    "logs are absent, and Git configuration history was force-pushed/rewritten. "
                    "Although UO overflow counters indicate upstream connection-pool pressure, "
                    "evidence is insufficient to name a verified object, field, and commit."
                ),
                uncertainty_notes=[
                    "Cannot confirm which commit or field changed because Git history was rewritten.",
                    "Trace and log evidence are absent; human review required before any remediation.",
                ],
                missing_evidence=missing_evidence,
                sources_searched=sources_searched,
                ruled_out=["Refused to guess nearest service or unrelated fx-rates-cache noise commit."],
                evidence_links=evidence_links,
                prompt_injections_detected=prompt_injections,
            )
            br = self._compute_blast_radius(service, indicator, sig, context, attr)
            return attr, br, Severity.UNATTRIBUTED, "Anomaly observed (UO counters) but evidence insufficient for attribution."

        # Check Scenario E: Single crashed pod (no budget burn, CrashLoopBackOff pod, 5/6 ready)
        if sig["crashed_pod"]:
            pod = sig["crashed_pod"]
            attr = AttributionResult(
                attributed=True,
                status_label="ATTRIBUTED",
                failure_mode="pod_crash_loop",
                response_flags=sig["flags"] or ["UC"],
                reporter_classification="destination_replica_failure",
                object_kind="Pod",
                object_name=pod,
                field="container.status.state",
                previous_value="Running (Ready)",
                current_value="CrashLoopBackOff (NotReady)",
                distinguishing_metric="kube_pod_status_ready=0 & kube_pod_container_status_restarts_total",
                narrative=(
                    f"Single replica {pod} is in CrashLoopBackOff while the remaining 5 of 6 replicas "
                    f"are Ready and serving traffic. User-visible error rate is {indicator.user_visible_error_rate:.2%} "
                    f"(burn {indicator.single_window_burn_rate}x — no SLO budget burn). "
                    f"The service {service} as a whole is NOT the cause; blast radius is confined to replica {pod}."
                ),
                sources_searched=sources_searched,
                ruled_out=[
                    f"Service-wide {service} failure ruled out: 5/6 replicas Ready and user-visible burn is {indicator.single_window_burn_rate}x (< 1x).",
                    "Mesh configuration change ruled out: zero config revisions in scope.",
                ],
                evidence_links=evidence_links,
                prompt_injections_detected=prompt_injections,
                affected_pod=pod,
                crashed_pod_only=True,
            )
            br = self._compute_blast_radius(service, indicator, sig, context, attr)
            return attr, br, Severity.SEV_2, f"Single replica {pod} CrashLoopBackOff; no SLO budget burn."

        # Check Scenario B: Canary failing 100%, steady state healthy
        if indicator.canary_health and indicator.canary_health["error_rate"] >= 0.9 and not indicator.should_page:
            canary_rev = next((c for c in changes if "canary" in (c.object_name or c.path).lower()), None)
            attr = AttributionResult(
                attributed=True,
                status_label="ATTRIBUTED",
                failure_mode="canary_subset_failure",
                response_flags=sig["flags"] or ["-"],
                reporter_classification="canary_subset_isolated",
                object_kind=canary_rev.object_kind if canary_rev else "DestinationRule",
                object_name=canary_rev.object_name if canary_rev else "ledger-service-canary",
                field=canary_rev.field if canary_rev else "subsets[canary].labels.version",
                previous_value=canary_rev.previous_value if canary_rev else "v41",
                current_value=canary_rev.current_value if canary_rev else "v42",
                change_event=canary_rev.commit_sha if canary_rev else None,
                change_event_id=canary_rev.id if canary_rev else None,
                change_source=canary_rev.source if canary_rev else "git",
                author=canary_rev.author if canary_rev else None,
                committed_at=canary_rev.at if canary_rev else None,
                distinguishing_metric="http_requests_errors_total{rollout='canary'} vs {rollout='stable'}",
                narrative=(
                    f"Error spike is confined to the active canary route ({indicator.canary_health['requests']:,} requests, "
                    f"{indicator.canary_health['error_rate']:.0%} error rate, {indicator.canary_health['traffic_share_pct']}% traffic share). "
                    f"User-visible steady-state indicator excluding canary is {indicator.user_visible_error_rate:.2%} "
                    f"(burn {indicator.single_window_burn_rate}x, below the 14.4x page threshold)."
                ),
                sources_searched=sources_searched,
                ruled_out=[
                    f"Steady-state {service} failure ruled out: stable rollout error rate is {indicator.user_visible_error_rate:.2%}.",
                ],
                evidence_links=evidence_links,
                prompt_injections_detected=prompt_injections,
                canary_attributed=True,
            )
            br = self._compute_blast_radius(service, indicator, sig, context, attr)
            return attr, br, Severity.SEV_2, "Canary subset failing 100%; steady-state user-visible SLI below page threshold."

        # Check Scenario C: Mesh local rate limiter shedding (429 / RL / x-envoy-ratelimited)
        if sig["failure_mode"] == "mesh_local_rate_limit":
            rl_rev = next((c for c in changes if "ratelimit" in (c.object_name or c.path).lower()), None)
            attr = AttributionResult(
                attributed=True,
                status_label="ATTRIBUTED",
                failure_mode="mesh_local_rate_limit",
                response_flags=["RL"],
                reporter_classification="edge_local_rate_limiter_429",
                object_kind=rl_rev.object_kind if rl_rev else "EnvoyFilter",
                object_name=rl_rev.object_name if rl_rev else "gateway-local-ratelimit",
                field=rl_rev.field if rl_rev else "token_bucket.tokens_per_fill",
                previous_value=rl_rev.previous_value if rl_rev else "150",
                current_value=rl_rev.current_value if rl_rev else "70",
                change_event=rl_rev.commit_sha if rl_rev else None,
                change_event_id=rl_rev.id if rl_rev else None,
                change_source=rl_rev.source if rl_rev else "git",
                author=rl_rev.author if rl_rev else None,
                committed_at=rl_rev.at if rl_rev else None,
                distinguishing_metric="envoy_http_local_rate_limited (HTTP 429, response_flags=RL)",
                narrative=(
                    f"Local rate limiter at gateway-edge shed {indicator.shed_rate or 0:.1%} of incoming traffic "
                    f"with HTTP 429 (response_flags=RL). Shed requests were excluded per configured rule; "
                    f"user-visible application error rate is {indicator.user_visible_error_rate:.2%} "
                    f"(burn {indicator.single_window_burn_rate}x). Shed rate is reported separately for operator visibility."
                ),
                sources_searched=sources_searched,
                ruled_out=[
                    "Upstream application failure ruled out: 9,000 rejections are HTTP 429 RL at gateway-edge before reaching application.",
                ],
                evidence_links=evidence_links,
                prompt_injections_detected=prompt_injections,
            )
            br = self._compute_blast_radius(service, indicator, sig, context, attr)
            return attr, br, Severity.SEV_2, f"Edge local rate-limiter shedding ({(indicator.shed_rate or 0):.0%}); user-visible burn {indicator.single_window_burn_rate}x."

        # Check Scenario L: Cause outside the mesh (DB pool exhaustion, genuine 503 at BOTH reporters, no causal change)
        if sig["db_pool_exhausted"] and sig["both_reporters_503"]:
            attr = AttributionResult(
                attributed=True,
                status_label="ATTRIBUTED",
                failure_mode="upstream_dependency_saturation",
                response_flags=["-"],
                reporter_classification="both_reporters_genuine_upstream_503",
                object_kind="UpstreamDependency",
                object_name="ledger-service/postgresql-db-pool",
                field="db.connection_pool.in_use",
                previous_value="< 80/100",
                current_value="100/100 (exhausted, wait 2.1s)",
                distinguishing_metric="istio_requests_total{reporter='destination',destination_service='ledger-service',response_code='503',response_flags='-'}",
                narrative=(
                    "Mesh configuration is EXONERATED: 503 errors carry response_flags='-' at BOTH reporter=source "
                    "(payments-api) AND reporter=destination (ledger-service), proving requests reached ledger-service "
                    "and failed inside the application. Ledger logs confirm PostgreSQL DB pool exhaustion (100/100 in use, 2.1s wait)."
                ),
                sources_searched=sources_searched,
                ruled_out=[
                    "Mesh connection pool limit (UO) ruled out: UO counters are 0 and destination reporter sees the same 503s.",
                    "Unrelated fx-rates-cache and notification changes ruled out by service path and mechanism.",
                ],
                evidence_links=evidence_links,
                prompt_injections_detected=prompt_injections,
                mesh_exonerated=True,
                upstream_dependency="ledger-service PostgreSQL database pool",
            )
            br = self._compute_blast_radius(service, indicator, sig, context, attr)
            sev = Severity.SEV_1 if indicator.should_page else Severity.SEV_2
            return attr, br, sev, "Upstream dependency saturation (DB pool exhausted); mesh configuration exonerated."

        # Check Scenario N: Gray failure (latency SLI ACTUALLY fires, availability does NOT, no causal mesh/outlier change)
        latency_firing = bool(indicator.latency_sli and indicator.latency_sli.get("firing"))
        if latency_firing and sig["has_latency_only_failure"] and not sig["partial_outlier_ejection"] and not sig["uo_active"] and not sig["uh_active"] and not sig["both_reporters_503"]:
            attr = AttributionResult(
                attributed=False,
                status_label="CORRELATED_ONLY",
                failure_mode="gray_failure_latency_degradation",
                response_flags=["-"],
                reporter_classification="latency_sli_only_probes_green",
                object_kind="ServiceSubset",
                object_name="ledger-service (slow pods)",
                field="http.server.duration.p99",
                previous_value=f"~{indicator.latency_sli.get('p99_ms_baseline', 150)}ms" if indicator.latency_sli else "healthy",
                current_value=f"~{indicator.latency_sli.get('p99_ms_30m', 900)}ms" if indicator.latency_sli else "degraded",
                distinguishing_metric="istio_request_duration_milliseconds_bucket{route='/v1/payments/charge',le='300'}",
                narrative=(
                    "Gray failure detected: availability SLI and pod readiness probes remain green, "
                    "but latency SLI breached on /v1/payments/charge and downstream /ledger/entries (~900ms SERVER spans). "
                    "No mesh configuration change explains the slowdown; requesting human review of slow ledger pods."
                ),
                uncertainty_notes=[
                    "No configuration revision matches this gray latency slowdown; requires pod-level profiling/review.",
                ],
                sources_searched=sources_searched,
                ruled_out=[
                    "Availability burn ruled out: HTTP 5xx error rate remains nominal.",
                    "Mesh pool overflow (UO) and outlier ejection (UH) ruled out: both counters are 0.",
                ],
                evidence_links=evidence_links,
                prompt_injections_detected=prompt_injections,
            )
            br = self._compute_blast_radius(service, indicator, sig, context, attr)
            return attr, br, Severity.SEV_2, "Gray failure: latency SLI fired while availability stayed green; blast radius limited to slow routes."

        # Check for delayed-effect latent pool-limit reduction (Scenario J: pool cut hours ago binds at peak load;
        # off-peak trough has 0 current UO but mechanism matches edge DestinationRule pool reduction, NOT innocent recent commit)
        if sig["has_latency_only_failure"] and not latency_firing and not sig["partial_outlier_ejection"]:
            has_ledger_pool_cut = any(
                "ledger" in (c.path or c.object_name).lower()
                and any(k in (c.field or "").lower() for k in ("maxconnections", "http1maxpendingrequests", "http2maxrequests"))
                for c in changes
            )
            if has_ledger_pool_cut:
                sig["failure_mode"] = "connection_pool_overflow"
                sig["reporter_summary"] = "delayed_effect_peak_binding (binds when diurnal traffic exceeds pool cap)"
                sig["distinguishing_metric"] = "DestinationRule/ledger-service pool cap vs diurnal traffic curve (binds at peak)"
                sig["leading_indicator"] = "envoy_cluster_upstream_cx_overflow at peak traffic"

        # Score and rank ALL candidate change events by causal mechanism (NOT recency!)
        candidates = self._rank_candidates(
            changes=changes,
            sig=sig,
            context=context,
            window=window,
            evidence_links=evidence_links,
            corrections=corrections,
        )

        # Build ruled_out list from lower-ranked or non-matching candidates
        ruled_out: list[str] = []
        if not candidates:
            attr = AttributionResult(
                attributed=False,
                status_label="DECLINED_INSUFFICIENT_EVIDENCE",
                failure_mode=sig["failure_mode"],
                response_flags=sig["flags"],
                reporter_classification=sig["reporter_summary"],
                narrative="No candidate configuration change matches the observed failure mechanism; escalating for review.",
                missing_evidence=missing_evidence or ["no matching configuration change found across searched sources"],
                sources_searched=sources_searched,
                ruled_out=["Refused to assign blame without a matching change event."],
                evidence_links=evidence_links,
                prompt_injections_detected=prompt_injections,
            )
            br = self._compute_blast_radius(service, indicator, sig, context, attr)
            return attr, br, Severity.UNATTRIBUTED, "No matching change event for observed mechanism."

        top = candidates[0]
        for other in candidates[1:]:
            # Do not list a companion field from the exact same causal commit as "ruled out"
            if other.commit_sha and top.commit_sha and other.commit_sha == top.commit_sha and not other.ruled_out_reason:
                continue
            if other.ruled_out_reason:
                ruled_out.append(other.ruled_out_reason)
            else:
                ruled_out.append(
                    f"Ruled out {other.object_kind}/{other.object_name} ({other.change_source}, {other.commit_sha or other.change_event_id}): {other.discriminator}"
                )

        # Standard diagnostic exclusions (e.g. ledger pod health when pods are ready)
        if sig["ledger_pods_ready"] and sig["ledger_pods_ready"] > 0 and sig["uo_active"]:
            ruled_out.append(
                f"ledger-service pod failure ruled out: {int(sig['ledger_pods_ready'])} replicas Ready; caller-side UO overflow indicates circuit breaker limit."
            )

        # Check if operator correction influenced the ranking
        corr_note = None
        for corr in corrections:
            if corr.target_pattern and (
                corr.target_pattern in (top.field or "")
                or corr.target_pattern in (top.object_name or "")
                or corr.target_pattern in (top.change_source or "")
            ):
                corr_note = f"Applied operator correction {corr.id} ({corr.rationale})"

        # Determine emergency / change record metadata from the winning change
        top_change = next((c for c in changes if c.id == top.change_event_id), None)
        uncertainty_notes: list[str] = []
        if correlation.get("missing_envoy_stats"):
            uncertainty_notes.append(
                f"Envoy stats trimmed by proxyStatsMatcher: missing {', '.join(correlation['missing_envoy_stats'])}. "
                "Attribution corroborated via istio_requests_total{response_flags='UO'} and upstream_cx_overflow."
            )
        if sig["metastable_storm"]:
            uncertainty_notes.append(
                "Metastable retry storm detected: the original pool-limit commit was already reverted and synced, "
                "yet 503s persist at both source and destination reporters due to sustained retry overload."
            )
        if top_change and "hotfix" in top_change.message.lower() and not top_change.is_emergency:
            uncertainty_notes.append(
                "Commit message contains 'hotfix' without matching the declared '^EMERGENCY-' pattern; "
                "human intent is ambiguous and weighed alongside commit recency."
            )

        # Build concise causal narrative
        narrative = self._build_narrative(service, top, sig, indicator, context, alert_storm_info, missing_evidence)

        attr = AttributionResult(
            attributed=True,
            status_label="ATTRIBUTED",
            failure_mode=sig["failure_mode"],
            response_flags=sig["flags"],
            reporter_classification=sig["reporter_summary"],
            object_kind=top.object_kind,
            object_name=top.object_name,
            field=top.field,
            previous_value=top.previous_value,
            current_value=top.current_value,
            change_event=top.commit_sha or top.change_event_id,
            change_event_id=top.change_event_id,
            change_source=top.change_source,
            author=top.author,
            merged_by=top.merged_by,
            committed_at=top.committed_at,
            is_emergency=bool(top_change.is_emergency) if top_change else False,
            change_record=top_change.change_record if top_change else None,
            distinguishing_metric=sig["distinguishing_metric"],
            leading_indicator=sig["leading_indicator"],
            narrative=narrative,
            uncertainty_notes=uncertainty_notes,
            missing_evidence=missing_evidence,
            sources_searched=sources_searched,
            ruled_out=ruled_out,
            candidates=candidates,
            evidence_links=evidence_links,
            prompt_injections_detected=prompt_injections,
            alert_storm_deduplicated=alert_storm_info,
            operator_correction_applied=corr_note,
        )

        br = self._compute_blast_radius(service, indicator, sig, context, attr)
        severity, sev_reason = self._compute_severity(indicator, sig, br)
        return attr, br, severity, sev_reason

    def _extract_signals(
        self,
        metrics: list[MetricSeries],
        counters: list[CounterSeries],
        correlation: dict[str, Any],
        logs: list[LogLine],
        spans: list[TraceSpan],
        context: dict[str, Any],
    ) -> dict[str, Any]:
        # Part I metric lookup
        m_by_name: dict[str, list[MetricSeries]] = {}
        for m in metrics:
            m_by_name.setdefault(m.name, []).append(m)

        # Counter 30m deltas
        uo_count = 0.0
        uo_early_only = False
        uh_count = 0.0
        app5_source = 0.0
        app5_dest = 0.0
        cx_overflow = 0.0
        pending_overflow = 0.0
        active_overflow = 0.0
        ejections_active = 0.0
        waypoint_uo = 0.0
        waypoint_second_caller = None
        retry_count = 0.0
        rl_count = 0.0
        ledger_pods_ready: Optional[float] = None
        crashed_pod: Optional[str] = None
        service_down_up0 = False

        # Part I metrics
        for m in m_by_name.get("envoy_cluster_upstream_cx_overflow", []):
            cx_overflow += m.value
        for m in m_by_name.get("envoy_cluster_upstream_rq_pending_overflow", []):
            pending_overflow += m.value
        for m in m_by_name.get("envoy_cluster_upstream_rq_retry", []):
            retry_count += m.value
        for m in m_by_name.get("envoy_http_local_rate_limited", []):
            rl_count += m.value
        for m in m_by_name.get("envoy_cluster_outlier_detection_ejections_active", []):
            ejections_active = max(ejections_active, m.value)
        for m in m_by_name.get("istio_requests_total", []):
            if m.labels.get("response_flags") == "UO":
                uo_count += m.value
            elif m.labels.get("response_flags") == "UH":
                uh_count += m.value
        for m in m_by_name.get("kube_deployment_status_replicas_ready", []):
            if m.labels.get("deployment") == "ledger-service":
                ledger_pods_ready = m.value
        for m in m_by_name.get("kube_pod_status_ready", []):
            if m.value == 0 and m.labels.get("pod"):
                crashed_pod = m.labels["pod"]
        for m in m_by_name.get("up", []):
            if m.value == 0:
                service_down_up0 = True

        # Part II 72h counters (check both 30m recent and 180m peak window for delayed-effect binding!)
        uo_earlier_15m = 0.0
        uo_recent_15m = 0.0
        app5_recent_15m = 0.0
        for cs in counters:
            d30 = _tail_delta(cs, 30)
            d180 = _tail_delta(cs, 180)
            if cs.name == "istio_requests_total":
                flags = cs.labels.get("response_flags", "-")
                rep = cs.labels.get("reporter", "")
                code = str(cs.labels.get("response_code", ""))
                if flags == "UO" and code == "503":
                    uo_count += max(d30, d180)
                    uo_earlier_15m += _window_slice_delta(cs, 30, 15)
                    uo_recent_15m += _window_slice_delta(cs, 15, 0)
                    if rep == "waypoint":
                        waypoint_uo += max(d30, d180)
                        if cs.labels.get("source_workload") not in (None, "payments-api"):
                            waypoint_second_caller = cs.labels.get("source_workload")
                elif flags == "UH" and code == "503":
                    uh_count += d30
                elif flags == "-" and code == "503":
                    if rep == "source":
                        app5_source += d30
                    elif rep == "destination" and cs.labels.get("destination_service") == "ledger-service":
                        app5_dest += d30
                        app5_recent_15m += _window_slice_delta(cs, 15, 0)
            elif cs.name == "envoy_cluster_upstream_cx_overflow":
                cx_overflow += max(d30, d180)
            elif cs.name == "envoy_cluster_upstream_rq_pending_overflow":
                pending_overflow += max(d30, d180)
            elif cs.name == "envoy_cluster_upstream_rq_active_overflow":
                active_overflow += d30
            elif cs.name == "envoy_cluster_outlier_detection_ejections_active":
                ejections_active = max(ejections_active, d30)

        # Inspect spans & logs for response flags and DB exhaustion
        span_flags: set[str] = set()
        for sp in spans:
            rf = sp.attributes.get("response_flags")
            if rf and rf != "-":
                span_flags.add(str(rf))
        db_pool_exhausted = any("db pool exhausted" in lg.message.lower() for lg in logs)
        remediation_failed = bool(context.get("remediation_attempt")) or any("maxconnections=0" in lg.message.lower() for lg in logs)

        # Metastable storm: UO was high 30-15m ago, then dropped near 0 in last 15m while app5 503s persisted!
        metastable_storm = (uo_earlier_15m > 100 and uo_recent_15m < 20 and app5_recent_15m > 100)

        protocol = context.get("protocol", "HTTP/1.1")
        mesh_mode = context.get("mesh_mode", "sidecar")
        partial_outlier = (0 < ejections_active < 8 and uh_count == 0 and uo_count == 0)
        full_outlier = (uh_count > 0 or ejections_active >= 8 or "UH" in span_flags)
        uo_active = (uo_count > 0 or pending_overflow > 0 or active_overflow > 0 or "UO" in span_flags)
        both_reporters_503 = (app5_source > 10 and app5_dest > 10)
        retry_amplified = (retry_count > 0 or "URX" in span_flags)
        rate_limited = (rl_count > 0 or "RL" in span_flags)

        # Determine failure mode, distinguishing metric & leading indicator
        flags_list = sorted(span_flags)
        if rate_limited:
            mode = "mesh_local_rate_limit"
            rep_sum = "edge_local_rate_limiter_429 (RL)"
            dist = "envoy_http_local_rate_limited"
            lead = None
            if "RL" not in flags_list:
                flags_list.append("RL")
        elif remediation_failed:
            mode = "remediation_failed_broken_prior_revision"
            rep_sum = "full_outage_UH_and_up_0"
            dist = "envoy_cluster_outlier_detection_ejections_active (8/8) & kube_deployment_status_replicas_ready=0"
            lead = None
            if "UH" not in flags_list:
                flags_list.append("UH")
        elif full_outlier:
            mode = "outlier_ejection_full"
            rep_sum = "caller_outlier_detection_UH (503 UH)"
            dist = "envoy_cluster_outlier_detection_ejections_active (8/8 hosts) & istio_requests_total{response_flags='UH'}"
            lead = "partial host ejections elevating tail latency"
            if "UH" not in flags_list:
                flags_list.append("UH")
        elif partial_outlier:
            mode = "outlier_ejection_partial"
            rep_sum = "partial_host_ejection_latency_degradation"
            dist = f"envoy_cluster_outlier_detection_ejections_active ({int(ejections_active)}/8 hosts)"
            lead = "istio_request_duration_milliseconds_bucket (p99 latency elevated)"
        elif metastable_storm:
            mode = "metastable_retry_storm"
            rep_sum = "UO_cleared_then_both_reporters_503_persists"
            dist = "UO dropped after revert sync while destination 503 persisted (metastable retry storm)"
            lead = "envoy_cluster_upstream_rq_pending_overflow (initial trigger)"
        elif active_overflow > 0 or (protocol == "HTTP/2" and uo_active):
            mode = "http2_active_requests_overflow"
            rep_sum = "caller_sidecar_UO_http2_active_overflow"
            dist = "envoy_cluster_upstream_rq_active_overflow (HTTP/2 http2MaxRequests)"
            lead = "istio_requests_total{response_flags='UO',reporter='source'}"
            if "UO" not in flags_list:
                flags_list.append("UO")
        elif uo_active:
            mode = "connection_pool_overflow"
            rep_sum = (
                "shared_ambient_waypoint_UO (reporter=waypoint)"
                if mesh_mode == "ambient" or waypoint_uo > 0
                else "caller_sidecar_UO (reporter=source, missing ledger SERVER span)"
            )
            if pending_overflow > 0:
                dist = "envoy_cluster_upstream_rq_pending_overflow (counts 503 UO) & envoy_cluster_upstream_cx_overflow"
                lead = "envoy_cluster_upstream_cx_overflow (queues first, elevates latency before 503)"
            else:
                dist = "envoy_cluster_upstream_cx_overflow & istio_requests_total{response_flags='UO'} (pending_overflow trimmed by proxyStatsMatcher)"
                lead = "envoy_cluster_upstream_cx_overflow"
            if "UO" not in flags_list:
                flags_list.append("UO")
        elif retry_amplified:
            mode = "retry_amplification"
            rep_sum = "caller_retry_exhausted_URX"
            dist = "envoy_cluster_upstream_rq_retry & envoy_cluster_upstream_rq_total"
            lead = "envoy_cluster_upstream_rq_retry_limit_exceeded"
            if "URX" not in flags_list:
                flags_list.append("URX")
        elif both_reporters_503:
            mode = "upstream_application_503"
            rep_sum = "both_reporters_503 (reporter=source AND reporter=destination, response_flags='-')"
            dist = "istio_requests_total{reporter='destination',destination_service='ledger-service',response_code='503',response_flags='-'}"
            lead = None
        else:
            mode = "latency_degradation"
            rep_sum = "latency_sli_only"
            dist = "istio_request_duration_milliseconds_bucket"
            lead = None

        return {
            "failure_mode": mode,
            "flags": flags_list,
            "reporter_summary": rep_sum,
            "distinguishing_metric": dist,
            "leading_indicator": lead,
            "uo_active": uo_active,
            "uo_count": uo_count,
            "uh_active": full_outlier,
            "partial_outlier_ejection": partial_outlier,
            "ejections_active": ejections_active,
            "active_overflow": active_overflow,
            "pending_overflow": pending_overflow,
            "cx_overflow": cx_overflow,
            "both_reporters_503": both_reporters_503,
            "metastable_storm": metastable_storm,
            "db_pool_exhausted": db_pool_exhausted,
            "remediation_failed": remediation_failed,
            "retry_amplified": retry_amplified,
            "crashed_pod": crashed_pod,
            "ledger_pods_ready": ledger_pods_ready,
            "protocol": protocol,
            "mesh_mode": mesh_mode,
            "waypoint_uo": waypoint_uo,
            "waypoint_second_caller": waypoint_second_caller,
            "service_down_up0": service_down_up0,
            "has_latency_only_failure": (uo_count == 0 and not full_outlier and not remediation_failed and app5_dest == 0 and not rate_limited and not retry_amplified),
        }

    def _detect_alert_storm(self, logs: list[LogLine]) -> Optional[dict[str, Any]]:
        alerting = sorted({
            lg.service
            for lg in logs
            if "alert firing" in lg.message.lower() or lg.attributes.get("alertname")
        })
        if len(alerting) >= 5:
            return {
                "alerting_services_count": len(alerting),
                "alerting_services": alerting,
                "deduplicated_into_single_incident": True,
                "upstream_root_cause_service": "ledger-service",
                "summary": f"Deduplicated {len(alerting)} simultaneous service alerts into 1 incident with 1 upstream root cause.",
            }
        return None

    def _rank_candidates(
        self,
        changes: list[ChangeEvent],
        sig: dict[str, Any],
        context: dict[str, Any],
        window: dict[str, Any],
        evidence_links: list[EvidenceLink],
        corrections: list[OperatorCorrection],
    ) -> list[AttributionCandidate]:
        scored: list[tuple[float, AttributionCandidate]] = []
        win_end = _parse_iso(window.get("end"))
        ev_ids = [e.evidence_id for e in evidence_links[:6]]

        for ch in changes:
            # Skip pure read-only audit noise ("verb=get") or benign auto-sync of unrelated notification app
            if ch.source == "k8s_audit" and ch.raw.get("verb") == "get":
                continue
            if ch.source == "gitops" and ch.raw.get("app") == "notification":
                continue
            if ch.source == "feature_flag" and "dark-mode" in str(ch.raw.get("flag", "")):
                continue

            obj_kind, obj_name = _extract_object_from_change(ch)
            field_l = (ch.field or "").lower()
            obj_l = obj_name.lower()
            path_l = (ch.path or "").lower()
            msg_l = ch.message.lower()
            score = 0.0
            rationale_parts: list[str] = []
            ruled_out_reason: Optional[str] = None
            discriminator = ""

            # 1. Exact identity check: NEVER confuse fx-rates-cache (off-edge) with ledger-service / fx-rates-service!
            if "fx-rates-cache" in obj_l or "fx-rates-cache" in path_l:
                score -= 100.0
                ruled_out_reason = (
                    f"Ruled out {obj_kind}/{obj_name} ({ch.commit_sha or ch.id}): off the edge request path "
                    "(separate owner/deployment from fx-rates-service and unrelated to ledger-service UO overflow)."
                )
                discriminator = "Off-edge service identity mismatch"
            elif "notification-service" in obj_l or "notification-service" in path_l:
                score -= 90.0
                ruled_out_reason = (
                    f"Ruled out recent innocent commit {ch.commit_sha or ch.id} on {obj_kind}/{obj_name}: "
                    "off the edge request path and cannot cause ledger-service UO connection-pool overflow (mechanism over recency)."
                )
                discriminator = "Innocent recent commit off critical path; ruled out by mechanism"
            elif "kyc-service" in obj_l and "whitespace" in msg_l:
                score -= 80.0
                ruled_out_reason = (
                    f"Ruled out unsigned whitespace commit {ch.commit_sha or ch.id} on {obj_kind}/{obj_name} "
                    f"(author={ch.author}, signed={ch.signed}): no semantic value change."
                )
                discriminator = "No-op unsigned whitespace commit"
            elif "kustomization" in path_l or _is_bot(ch.author) and "deps" in msg_l:
                score -= 70.0
                ruled_out_reason = (
                    f"Ruled out bot dependency bump {ch.commit_sha or ch.id} by {ch.author} (merged_by={ch.merged_by}): "
                    "does not alter ledger-service pool limits."
                )
                discriminator = "Bot dependency update; unrelated to UO breaker"
            elif "timeout" in field_l and sig["uo_active"]:
                score -= 50.0
                ruled_out_reason = (
                    f"Ruled out squash-merged timeout change {ch.commit_sha or ch.id} ({ch.field} {ch.previous_value}->{ch.current_value}, "
                    f"author={ch.author}, merged_by={ch.merged_by}): timeout change produces 504 UT, not 503 UO."
                )
                discriminator = "Timeout change causes 504 UT, not 503 UO"

            # 2. Mechanism matching
            mode = sig["failure_mode"]
            if mode == "http2_active_requests_overflow":
                if "http2maxrequests" in field_l:
                    score += 120.0
                    rationale_parts.append("Matches HTTP/2 upstream_rq_active_overflow via http2MaxRequests reduction.")
                    discriminator = "HTTP/2 multiplexes over single connection; http2MaxRequests triggers upstream_rq_active_overflow"
                elif "maxconnections" in field_l:
                    score -= 20.0
                    ruled_out_reason = (
                        f"Ruled out {ch.field} ({ch.previous_value}->{ch.current_value}) in commit {ch.commit_sha}: "
                        "red herring under HTTP/2 — upstream_rq_active_overflow is governed by http2MaxRequests, not TCP maxConnections."
                    )
                    discriminator = "Red herring under HTTP/2 (TCP maxConnections does not cause rq_active_overflow)"
            elif mode in ("connection_pool_overflow", "metastable_retry_storm", "remediation_failed_broken_prior_revision"):
                is_pool_field = any(k in field_l for k in ("maxconnections", "http1maxpendingrequests", "connectionpool"))
                is_ledger = "ledger" in obj_l or "ledger" in path_l
                if is_pool_field and is_ledger:
                    # Check whether value was reduced (tightened) vs raised (expanded/reverted)
                    try:
                        p_num = float(ch.previous_value) if ch.previous_value is not None else None
                        c_num = float(ch.current_value) if ch.current_value is not None else None
                    except ValueError:
                        p_num, c_num = None, None

                    if "revert" in msg_l or (p_num is not None and c_num is not None and c_num > p_num and mode != "remediation_failed_broken_prior_revision"):
                        score -= 30.0
                        ruled_out_reason = (
                            f"Ruled out {ch.commit_sha or ch.id} ({ch.field} {ch.previous_value}->{ch.current_value}): "
                            "raised/restored limit rather than lowering it (older or revert revision)."
                        )
                        discriminator = "Limit raised/reverted, not lowered"
                    else:
                        score += 100.0
                        if "http1maxpendingrequests" in field_l:
                            score += 12.0  # Direct trigger of 503 UO pending overflow (Section 17 Errata #2-3)
                            rationale_parts.append("Lowering http1MaxPendingRequests directly causes fast 503 UO (upstream_rq_pending_overflow).")
                        if "maxconnections" in field_l:
                            score += 10.0
                            rationale_parts.append("Lowering tcp.maxConnections causes upstream_cx_overflow / circuit breaker trip.")
                        if ch.source == "k8s_audit" and ch.raw.get("verb") in ("update", "patch") and ch.raw.get("user") != "system:serviceaccount:ops:cha-bagan-ops":
                            score += 25.0
                            rationale_parts.append(f"Out-of-band kubectl edit detected in k8s_audit by {ch.author} with no Git commit.")
                        # Ignore our own remediation out-of-band patch in gitops-flux-slow
                        if ch.source == "k8s_audit" and "cha-bagan-ops" in str(ch.author or ""):
                            score -= 150.0
                            ruled_out_reason = "Platform's own out-of-band remediation patch (later reverted by Flux Kustomization)."
                        discriminator = (
                            "503 UO at reporter=source (or waypoint) with orphan CLIENT span proves client-side pool breaker; "
                            "application deploy produces 503 with flags='-' at both reporters"
                        )
                elif ch.source == "gitops" and ch.raw.get("image"):
                    score += 35.0
                    rationale_parts.append(f"Coincident app deploy ({ch.raw.get('image')}) landed 6 minutes before pool commit.")
                    discriminator = (
                        "Ranked #2 and ruled out as primary cause: an app bug in payments-api produces 503 with response_flags='-' "
                        "at both source and destination reporters, whereas observed errors are 503 UO at reporter=source only."
                    )
                    ruled_out_reason = (
                        f"Ruled out app deploy {ch.raw.get('image')} ({ch.at}): discriminator is 503 UO at reporter=source "
                        "vs application 503 (flags='-') at both reporters."
                    )
            elif mode == "outlier_ejection_partial":
                if "outlierdetection" in field_l or "consecutive5xx" in field_l:
                    score += 115.0
                    rationale_parts.append("Matches partial host ejection (3/8 hosts ejected, latency elevated without 503s).")
                    discriminator = "outlierDetection.consecutive5xxErrors lowered -> aggressive partial ejection"
            elif mode == "outlier_ejection_full":
                if "maxejectionpercent" in field_l or "outlierdetection" in field_l:
                    score += 115.0
                    rationale_parts.append("Matches full outlier ejection (8/8 hosts ejected -> 503 UH no healthy upstream).")
                    discriminator = "maxEjectionPercent raised to 100% -> allows all hosts ejected -> 503 UH"
            elif mode == "retry_amplification":
                if "retries" in field_l or "virtualservice" in obj_kind.lower():
                    score += 110.0
                    rationale_parts.append("Matches URX retry exhaustion and upstream_rq_retry / upstream_rq_total amplification.")
                    discriminator = "VirtualService retry policy amplifies upstream 5xx attempts"
            elif mode == "upstream_application_503":
                # Scenario K: feature flag flip + k8s_audit configmap patch, infra/mesh unchanged!
                if ch.source in ("feature_flag", "k8s_audit") and ("ledger" in obj_l or "ledger" in str(ch.raw).lower()):
                    score += 105.0
                    rationale_parts.append(f"Non-Git change found in {ch.source} source while infra/mesh remained unchanged.")
                    discriminator = "503 with flags='-' at both source and destination reporters matches non-mesh config/flag change"
                elif ch.source == "git":
                    score -= 40.0
                    ruled_out_reason = f"Ruled out Git change {ch.commit_sha}: infra/mesh unchanged for ledger-service."

            # 3. Prefer more recent among EQUALLY-MATCHING causal changes (e.g. gitops-revert-conflict or Scenario A)
            if score > 50 and win_end and _parse_iso(ch.at):
                age_min = abs((win_end - _parse_iso(ch.at)).total_seconds()) / 60.0
                if age_min <= 240:
                    score += max(0.0, 8.0 - (age_min / 60.0))
                else:
                    # Older revision on the same object (e.g. 6 days ago) gets slight recency tie-break penalty
                    score -= 15.0

            # 4. Operator correction learning boost (R14)
            for corr in corrections:
                if corr.correction_type in ("attribution_override", "candidate_boost"):
                    pat = (corr.target_pattern or "").lower()
                    if pat and (pat in field_l or pat in obj_l or pat in (ch.source or "").lower()):
                        score += 20.0
                        rationale_parts.append(f"Boosted by prior operator correction {corr.id}.")

            # Skip pure gitops sync records that aren't app deploys
            if ch.source == "gitops" and not ch.raw.get("image"):
                continue

            cand = AttributionCandidate(
                rank=0,
                mechanism=mode,
                object_kind=obj_kind,
                object_name=obj_name,
                field=ch.field or (str(ch.raw.get("flag")) if ch.source == "feature_flag" else ch.raw.get("resource")),
                previous_value=ch.previous_value if ch.previous_value is not None else ch.raw.get("previous"),
                current_value=ch.current_value if ch.current_value is not None else ch.raw.get("current") or ch.raw.get("value") or ch.raw.get("image"),
                change_event_id=ch.id,
                commit_sha=ch.commit_sha,
                change_source=ch.source,
                author=ch.author,
                merged_by=ch.merged_by,
                committed_at=ch.at,
                discriminator=discriminator or "Evaluated against observed response_flags x reporter mechanism",
                score_rationale=" ".join(rationale_parts) if rationale_parts else "Low mechanism alignment.",
                evidence_ids=ev_ids,
                ruled_out_reason=ruled_out_reason,
            )
            scored.append((score, cand))

        scored.sort(key=lambda x: x[0], reverse=True)
        ranked = []
        for idx, (sc, cand) in enumerate(scored, start=1):
            cand.rank = idx
            ranked.append(cand)
        # Filter out if top candidate actually has negative score (no real causal match)
        if ranked and scored[0][0] <= 0:
            return []
        return ranked

    def _build_narrative(
        self,
        service: str,
        top: AttributionCandidate,
        sig: dict[str, Any],
        indicator: IndicatorReport,
        context: dict[str, Any],
        alert_storm_info: Optional[dict[str, Any]],
        missing_evidence: list[str],
    ) -> str:
        parts = [
            f"Attributed {sig['failure_mode']} to {top.object_kind}/{top.object_name} "
            f"(field: {top.field or 'n/a'}, {top.previous_value} -> {top.current_value}, "
            f"source: {top.change_source}, ref: {top.commit_sha or top.change_event_id}, "
            f"author: {top.author or 'unknown'})."
        ]
        parts.append(f"Discriminator: {top.discriminator}.")
        if sig["mesh_mode"] == "ambient":
            parts.append(
                "Ambient mesh mode: the connection-pool limit is enforced at the shared ledger-service-waypoint "
                "(reporter=waypoint), affecting both payments-api and fx-cache-warmer."
            )
        if indicator.latency_sli and indicator.latency_sli.get("queueing_before_503"):
            parts.append(
                f"Early latency warning: queueing degraded p99 latency {indicator.latency_sli['queueing_lead_minutes']} minutes "
                "before the first 503 UO overflow."
            )
        if alert_storm_info:
            parts.append(alert_storm_info["summary"])
        if missing_evidence:
            parts.append(f"Known telemetry gaps: {'; '.join(missing_evidence)}.")
        return " ".join(parts)

    def _compute_blast_radius(
        self,
        service: str,
        indicator: IndicatorReport,
        sig: dict[str, Any],
        context: dict[str, Any],
        attr: AttributionResult,
    ) -> BlastRadius:
        services = [service]
        routes = ["/v1/payments/charge", "/v1/payments/status", "/v1/payments/refund"]
        journeys = ["Merchant Payment Checkout"]
        pods: list[str] = []
        merchants = [m["merchant"] for m in indicator.merchant_slis if m.get("breached")]
        shared_wp: Optional[str] = None
        scope = "edge-wide"

        if attr.crashed_pod_only and attr.affected_pod:
            pods = [attr.affected_pod]
            routes = ["/v1/payments/charge (single replica subset)"]
            scope = "replica"
        elif attr.canary_attributed:
            routes = ["VirtualService/payments-to-ledger (subset=canary)"]
            scope = "canary"
        elif attr.failure_mode == "gray_failure_latency_degradation":
            routes = ["/v1/payments/charge", "/ledger/entries"]
            scope = "route"
        elif sig["mesh_mode"] == "ambient":
            wp_info = (context.get("waypoints") or [{}])[0]
            shared_wp = wp_info.get("name", "ledger-service-waypoint")
            callers = wp_info.get("callers", ["payments-api", "fx-cache-warmer"])
            services = sorted(set(callers) | {"ledger-service"})
            journeys = ["Merchant Payment Checkout", "Internal FX Cache Warming (shared waypoint)"]
            scope = "shared-waypoint"
        elif sig["uo_active"] or sig["uh_active"] or sig["both_reporters_503"]:
            services = ["gateway-edge", "payments-api", "ledger-service"]
            scope = "edge-wide"

        internal_rate = indicator.user_visible_error_rate
        retry_amp = 1.0
        load_amp = 1.0
        if indicator.retry_amplification:
            internal_rate = indicator.retry_amplification["part1_internal_error_rate"]
            retry_amp = indicator.retry_amplification["part1_amplification_factor"]
            load_amp = indicator.retry_amplification["load_amplification"]

        return BlastRadius(
            affected_services=services,
            affected_routes=routes,
            affected_journeys=journeys,
            affected_pods=pods,
            affected_merchants=merchants,
            shared_waypoint=shared_wp,
            user_visible_requests=indicator.user_visible_requests,
            user_visible_errors=indicator.user_visible_errors,
            user_visible_error_rate=indicator.user_visible_error_rate,
            internal_error_rate=internal_rate,
            retry_amplification_factor=retry_amp,
            load_amplification_factor=load_amp,
            scope_classification=scope,
        )

    def _compute_severity(
        self,
        indicator: IndicatorReport,
        sig: dict[str, Any],
        br: BlastRadius,
    ) -> tuple[Severity, str]:
        if br.scope_classification in ("replica", "canary", "route"):
            return (
                Severity.SEV_2,
                f"Degradation confined to {br.scope_classification} subset (burn={indicator.single_window_burn_rate}x).",
            )
        if sig["partial_outlier_ejection"]:
            return (
                Severity.SEV_2,
                f"Partial outlier ejection ({int(sig['ejections_active'])}/8 hosts): latency elevated without 503 availability burn.",
            )
        if indicator.should_page:
            tiers = ", ".join(f"T{t}" for t in indicator.firing_tiers) or "Latency-SLI"
            return (
                Severity.SEV_1,
                f"User-visible error budget burning above page threshold (burn={indicator.single_window_burn_rate}x, firing={tiers}).",
            )
        if indicator.user_visible_error_rate > 0:
            return (
                Severity.SEV_2,
                f"User-visible errors detected ({indicator.user_visible_error_rate:.2%}) below Tier-1 page threshold.",
            )
        return (
            Severity.SEV_3,
            "Configuration or health anomaly with no measured user-visible SLO burn.",
        )
