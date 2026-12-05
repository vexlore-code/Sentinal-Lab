"""R9 Correlation & Anti-Corruption Layer (pure Python stdlib)."""
from __future__ import annotations

import json
import re
from typing import Any

from .models import ChangeEvent, CounterSeries, EvidenceLink, LogLine, MetricSeries, TraceSpan


class TelemetryAntiCorruptionLayer:
    """Translates legacy/vendor telemetry formats & mixed OTel semconv at the boundary."""

    @staticmethod
    def normalize_span_attributes(attrs: dict[str, Any]) -> dict[str, Any]:
        out = dict(attrs)
        # Normalize legacy Envoy/OTel http.status_code -> stable http.response.status_code
        if "http.status_code" in out and "http.response.status_code" not in out:
            out["http.response.status_code"] = out["http.status_code"]
            out["_normalized_from"] = "http.status_code"
        # Normalize service label casing mismatches (e.g. Service_Name -> service.name)
        for k in list(out.keys()):
            if k.lower() in ("service_name", "service.name") and k != "service.name":
                out["service.name"] = out[k]
                out["_normalized_service_key"] = k
        return out

    @staticmethod
    def normalize_log(log: LogLine) -> dict[str, Any]:
        parsed: dict[str, Any] = {}
        msg = log.message
        if msg.strip().startswith("{"):
            try:
                parsed = json.loads(msg)
            except json.JSONDecodeError:
                parsed = {"raw_text": msg}
        else:
            parsed = {"raw_text": msg}

        # Normalize mixed label casing in log attributes
        attrs = dict(log.attributes)
        label_mismatch = False
        for k in list(attrs.keys()):
            if k == "Service_Name":
                attrs["service.name"] = attrs[k]
                label_mismatch = True

        # Infer response_flags if absent
        flags = log.response_flags or attrs.get("response_flags")
        lower_msg = msg.lower()
        if not flags:
            if "reset reason: overflow" in lower_msg or "overflow" in lower_msg:
                flags = "UO"
            elif "no healthy upstream" in lower_msg:
                flags = "UH"
            elif "local_rate_limited" in lower_msg or "rate_limited" in lower_msg:
                flags = "RL"
            elif "retry exhausted" in lower_msg:
                flags = "URX"
            elif "connection termination" in lower_msg or "crashloopbackoff" in lower_msg:
                flags = "UC"
            elif "deadline" in lower_msg or "timeout" in lower_msg:
                flags = "UT"
            else:
                flags = "-"

        return {
            "id": log.id,
            "timestamp": log.timestamp,
            "service": log.service,
            "level": log.level,
            "trace_id": log.trace_id,
            "request_id": log.request_id,
            "reporter": log.reporter,
            "response_flags": flags,
            "parsed": parsed,
            "attributes": attrs,
            "label_mismatch_normalized": label_mismatch,
            "raw_message": msg,
        }


class TelemetryCorrelator:
    """R9: Joins metrics, logs, and traces by trace_id, request_id, exemplars, and normalized labels."""

    def correlate(
        self,
        service: str,
        metrics: list[MetricSeries],
        counters: list[CounterSeries],
        logs: list[LogLine],
        spans: list[TraceSpan],
        changes: list[ChangeEvent],
        context: dict[str, Any],
    ) -> dict[str, Any]:
        acl = TelemetryAntiCorruptionLayer()
        norm_spans = []
        legacy_semconv_count = 0
        for sp in spans:
            na = acl.normalize_span_attributes(sp.attributes)
            if "_normalized_from" in na:
                legacy_semconv_count += 1
            norm_spans.append((sp, na))

        norm_logs = [acl.normalize_log(lg) for lg in logs]
        label_mismatches = [lg["id"] for lg in norm_logs if lg["label_mismatch_normalized"]]

        # Group spans by trace_id
        traces_by_id: dict[str, list[tuple[TraceSpan, dict[str, Any]]]] = {}
        for sp, na in norm_spans:
            traces_by_id.setdefault(sp.trace_id, []).append((sp, na))

        # Detect orphan CLIENT spans (missing downstream SERVER span = proxy rejected before upstream!)
        # AND broken traceparent propagation (CLIENT span missing parentSpanId when SERVER exists!)
        orphan_client_spans: list[dict[str, Any]] = []
        broken_propagation: list[dict[str, Any]] = []
        joined_traces: list[dict[str, Any]] = []
        logs_by_trace: dict[str, list[dict[str, Any]]] = {}
        unjoined_logs: list[str] = []

        for nl in norm_logs:
            if nl["trace_id"]:
                logs_by_trace.setdefault(nl["trace_id"], []).append(nl)
            else:
                unjoined_logs.append(nl["id"])

        for tid, sp_list in traces_by_id.items():
            span_ids = {sp.span_id for sp, _ in sp_list}
            client_spans = [(sp, na) for sp, na in sp_list if sp.span_kind == "CLIENT"]
            server_spans = [(sp, na) for sp, na in sp_list if sp.span_kind == "SERVER"]
            server_parents = {sp.parent_span_id for sp, _ in server_spans if sp.parent_span_id}

            for sp, na in client_spans:
                target = na.get("server.address", "")
                status = na.get("http.response.status_code")
                flags = na.get("response_flags", "-")
                # Broken traceparent: CLIENT span has empty parentSpanId even though a SERVER span exists in same trace
                if not sp.parent_span_id and any(s.service == sp.service for s, _ in server_spans):
                    broken_propagation.append({
                        "trace_id": tid,
                        "span_id": sp.id,
                        "service": sp.service,
                        "target": target,
                        "detail": "CLIENT span lost parentSpanId (broken traceparent propagation).",
                    })
                # Orphan CLIENT span: error on CLIENT span with NO child SERVER span on target upstream
                if sp.status_code == "ERROR" and sp.span_id not in server_parents:
                    orphan_client_spans.append({
                        "trace_id": tid,
                        "span_id": sp.id,
                        "caller": sp.service,
                        "target": target,
                        "status_code": status,
                        "response_flags": flags,
                        "evidence_meaning": (
                            f"Orphan CLIENT span on {sp.service}->{target} (flags={flags}, HTTP {status}) "
                            f"with no downstream SERVER span confirms caller proxy rejected request before {target} received it."
                        ),
                    })

            matched_logs = logs_by_trace.get(tid, [])
            joined_traces.append({
                "trace_id": tid,
                "span_count": len(sp_list),
                "log_count": len(matched_logs),
                "has_error": any(sp.status_code == "ERROR" for sp, _ in sp_list),
                "services": sorted({sp.service for sp, _ in sp_list}),
            })

        # Join gaps & missing telemetry signals (R7/R9/R10)
        join_gaps: list[dict[str, Any]] = []
        if not spans:
            join_gaps.append({
                "gap_type": "traces_sampled_out",
                "signal": "traces",
                "detail": "Zero trace spans available in window (traces sampled out or Collector outage).",
            })
        if not logs:
            join_gaps.append({
                "gap_type": "logs_unavailable",
                "signal": "logs",
                "detail": "No error logs available in window for correlation.",
            })
        if broken_propagation:
            join_gaps.append({
                "gap_type": "broken_traceparent",
                "signal": "traces",
                "count": len(broken_propagation),
                "detail": f"{len(broken_propagation)} CLIENT span(s) missing parentSpanId (broken W3C traceparent).",
            })
        if label_mismatches:
            join_gaps.append({
                "gap_type": "label_mismatch_normalized",
                "signal": "logs",
                "log_ids": label_mismatches,
                "detail": f"Normalized mixed label casing (Service_Name -> service.name) on {len(label_mismatches)} log(s).",
            })

        # Check proxyStatsMatcher for missing Envoy stats (stats-missing variant!)
        stats_matcher = context.get("proxy_stats_matcher", {})
        regex_text = " ".join(stats_matcher.get("inclusionRegexps", []))
        missing_stats: list[str] = []
        if stats_matcher:
            expected_stat_groups = [
                ("upstream_rq_pending", "envoy_cluster_upstream_rq_pending_overflow"),
                ("upstream_rq_active", "envoy_cluster_upstream_rq_active_overflow"),
                ("outlier_detection", "envoy_cluster_outlier_detection_ejections_active"),
            ]
            present_names = {c.name for c in counters} | {m.name for m in metrics}
            for key, full_name in expected_stat_groups:
                if key not in regex_text and full_name not in present_names:
                    missing_stats.append(full_name)
                    join_gaps.append({
                        "gap_type": "proxy_stats_trimmed",
                        "signal": "metrics",
                        "metric": full_name,
                        "detail": f"{full_name} is absent because proxyStatsMatcher only includes {stats_matcher.get('inclusionRegexps')}.",
                    })

        # Check rewritten git history (Scenario P)
        for ch in changes:
            if ch.path == "(history rewritten)" or "force-push" in ch.message.lower():
                join_gaps.append({
                    "gap_type": "git_history_rewritten",
                    "signal": "changes",
                    "detail": f"Configuration history unavailable: {ch.message}",
                })

        # Build concrete queryable EvidenceLinks (PromQL, LogQL, TraceQL)
        evidence_links: list[EvidenceLink] = []
        for m in metrics[:12]:
            lbl_str = ",".join(f'{k}="{v}"' for k, v in m.labels.items())
            evidence_links.append(
                EvidenceLink(
                    evidence_id=m.id,
                    kind="metric",
                    summary=f"{m.name}{{{lbl_str}}} = {m.value}",
                    query=f"{m.name}{{{lbl_str}}}",
                    query_language="PromQL",
                    service=m.labels.get("service") or m.labels.get("workload") or service,
                )
            )
        def _safe_delta(vals: list[Any], series_type: str) -> float:
            clean = [float(v) for v in vals if v is not None]
            if not clean:
                return 0.0
            if series_type != "counter":
                return max(clean)
            total = 0.0
            for prev_v, cur_v in zip(clean, clean[1:]):
                total += (cur_v - prev_v) if cur_v >= prev_v else cur_v
            return total

        for idx, c in enumerate(counters):
            is_envoy = c.name.startswith("envoy_")
            is_5xx = c.name == "istio_requests_total" and str(c.labels.get("response_code", "")).startswith("5")
            is_lat_hist = c.name == "istio_request_duration_milliseconds_bucket" and str(c.labels.get("le", "")) in ("300", "+Inf")
            if is_envoy or is_5xx or is_lat_hist:
                lbl_str = ",".join(f'{k}="{v}"' for k, v in c.labels.items())
                cid = c.id or f"CNT-{idx + 1:02d}"
                delta_30m = _safe_delta(c.values[-30:], c.series_type)
                delta_180m = _safe_delta(c.values[-180:], c.series_type)
                if delta_30m > 0:
                    evidence_links.append(
                        EvidenceLink(
                            evidence_id=cid,
                            kind="metric",
                            summary=f"{c.name}{{{lbl_str}}} (30m={delta_30m:.0f})",
                            query=f'increase({c.name}{{{lbl_str}}}[30m])' if c.series_type == "counter" else f'{c.name}{{{lbl_str}}}',
                            query_language="PromQL",
                            service=c.labels.get("destination_service") or c.labels.get("workload") or service,
                        )
                    )
                elif delta_180m > 0 and (is_envoy or is_5xx):
                    # Capture delayed peak-window evidence (e.g., Scenario J)
                    evidence_links.append(
                        EvidenceLink(
                            evidence_id=cid,
                            kind="metric",
                            summary=f"{c.name}{{{lbl_str}}} (peak 180m={delta_180m:.0f})",
                            query=f'increase({c.name}{{{lbl_str}}}[180m])' if c.series_type == "counter" else f'{c.name}{{{lbl_str}}}',
                            query_language="PromQL",
                            service=c.labels.get("destination_service") or c.labels.get("workload") or service,
                        )
                    )
        for nl in norm_logs[:12]:
            p = nl.get("parsed") or {}
            if isinstance(p, dict) and p.get("msg"):
                lib = p.get("lib") or nl["service"]
                extras = []
                if p.get("upstream"):
                    extras.append(f"upstream={p['upstream']}")
                if p.get("code"):
                    extras.append(f"code={p['code']}")
                if p.get("pod"):
                    extras.append(f"pod={p['pod']}")
                if p.get("reason"):
                    extras.append(f"reason={p['reason']}")
                extra_str = f" ({', '.join(extras)})" if extras else ""
                clean_summary = f"[{nl['service']}] flags={nl['response_flags']} · {lib}: {p['msg']}{extra_str}"
            else:
                clean_summary = f"[{nl['service']}] flags={nl['response_flags']} · {nl['raw_message'][:180]}"
            evidence_links.append(
                EvidenceLink(
                    evidence_id=nl["id"],
                    kind="log",
                    summary=clean_summary,
                    query=f'{{service_name="{nl["service"]}"}} |= "{nl["trace_id"] or nl["response_flags"]}"',
                    query_language="LogQL",
                    service=nl["service"],
                    raw_excerpt=nl["raw_message"][:320],
                )
            )
        for sp, na in norm_spans[:10]:
            if sp.status_code == "ERROR" or sp.service == "ledger-service":
                evidence_links.append(
                    EvidenceLink(
                        evidence_id=sp.id,
                        kind="trace",
                        summary=(
                            f"[{sp.service} {sp.span_kind}] status={na.get('http.response.status_code', sp.status_code)} "
                            f"flags={na.get('response_flags', '-')} target={na.get('server.address', '-')}"
                        ),
                        query=f'{{resource.service.name="{sp.service}" && trace:id="{sp.trace_id}"}}',
                        query_language="TraceQL",
                        service=sp.service,
                    )
                )

        return {
            "joined_traces": joined_traces[:12],
            "orphan_client_spans": orphan_client_spans,
            "broken_propagation": broken_propagation,
            "legacy_semconv_normalized": legacy_semconv_count,
            "label_mismatches_normalized": label_mismatches,
            "missing_envoy_stats": missing_stats,
            "unjoined_logs": unjoined_logs,
            "join_gaps": join_gaps,
            "evidence_links": [e.to_dict() for e in evidence_links],
            "normalized_logs": norm_logs,
            "normalized_spans": [{"span": sp.to_dict(), "attributes": na} for sp, na in norm_spans],
        }
