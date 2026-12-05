"""Mechanism-based attribution, correlation gaps and advanced verification."""

import re
from collections import defaultdict
from backend.core.counters import deltas
from backend.core.guardrails import injection_findings


def correlate(data):
    spans, logs = data["spans"], data["logs"]
    traces = defaultdict(list)
    gaps, links, orphans = list(data.get("query_gaps", [])), [], []
    for span in spans:
        traces[span["trace_id"]].append(span)
    requests = defaultdict(list)
    for span in spans:
        request_id = (
            span.get("attributes", {}).get("http.request.header.x-request-id")
            or span.get("attributes", {}).get("request_id")
            or span.get("attributes", {}).get("x-request-id")
        )
        if request_id:
            requests[str(request_id)].append(span)
    request_links, exemplar_links = [], []
    for trace_id, items in traces.items():
        ids = {span["spanId"] for span in items}
        for span in items:
            parent = span.get("parentSpanId")
            if parent and parent not in ids:
                gaps.append(
                    {
                        "kind": "split_trace_or_sampling_gap",
                        "trace_id": trace_id,
                        "span_id": span["id"],
                        "missing_parent": parent,
                        "reason": "Parent span unavailable; split tail sampling, upstream propagation or partial retention requires review",
                    }
                )
            traceparent = span.get("attributes", {}).get("traceparent")
            if traceparent and not re.fullmatch(
                r"[0-9a-f]{2}-[0-9a-f]{32}-[0-9a-f]{16}-[0-9a-f]{2}", str(traceparent)
            ):
                gaps.append(
                    {
                        "kind": "broken_traceparent",
                        "record_id": span["id"],
                        "reason": "Malformed propagation header in span attributes",
                    }
                )
        if not re.fullmatch(r"[a-fA-F0-9]{32}", trace_id) or int(trace_id, 16) == 0:
            gaps.append({"kind": "broken_traceparent", "trace_id": trace_id})
        for client in [
            s
            for s in items
            if s.get("kind") == 3 and s.get("status", {}).get("code") == 2
        ]:
            servers = [
                s
                for s in items
                if s.get("kind") == 2 and s.get("parentSpanId") == client["spanId"]
            ]
            if not servers:
                orphans.append(
                    {
                        "span_id": client["id"],
                        "trace_id": trace_id,
                        "upstream": client["attributes"].get("server.address"),
                        "reason": "Failing CLIENT span has no corresponding SERVER span; a sampled-out span remains a possible gap.",
                    }
                )
    for log in logs:
        attrs = log.get("attributes", {})
        request_id = (
            attrs.get("http.request.header.x-request-id")
            or attrs.get("request_id")
            or attrs.get("x-request-id")
        )
        if request_id:
            matched = requests.get(str(request_id), [])
            if matched:
                request_links.append(
                    {
                        "log_id": log["id"],
                        "request_id": str(request_id),
                        "span_ids": [span["id"] for span in matched],
                    }
                )
            else:
                gaps.append(
                    {
                        "kind": "request_id_join",
                        "record_id": log["id"],
                        "request_id": str(request_id),
                        "reason": "No span with this normalized request ID",
                    }
                )
        if log.get("trace_id") in traces:
            links.append(
                {
                    "log_id": log["id"],
                    "trace_id": log["trace_id"],
                    "span_ids": [s["id"] for s in traces[log["trace_id"]]],
                }
            )
        else:
            gaps.append(
                {
                    "kind": "log_trace_join",
                    "record_id": log["id"],
                    "reason": "Trace ID missing or trace unavailable; not evidence of health.",
                }
            )
    for series in data.get("exemplars", []):
        for exemplar in series.get("exemplars", []):
            trace_id = exemplar.get("labels", {}).get("trace_id")
            if trace_id in traces:
                exemplar_links.append(
                    {
                        "metric": series.get("seriesLabels", {}),
                        "trace_id": trace_id,
                        "span_ids": [span["id"] for span in traces[trace_id]],
                    }
                )
            else:
                gaps.append(
                    {
                        "kind": "exemplar_trace_join",
                        "trace_id": trace_id,
                        "reason": "Exemplar trace unavailable or dropped",
                    }
                )
    if not spans:
        gaps.append(
            {"kind": "traces_unavailable", "reason": "No trace evidence available"}
        )
    if not logs:
        gaps.append({"kind": "logs_unavailable", "reason": "No log evidence available"})
    return {
        "links": links,
        "request_links": request_links,
        "exemplar_links": exemplar_links,
        "orphan_clients": orphans,
        "gaps": gaps,
        "trace_count": len(traces),
    }


def _activity(series):
    if series.get("type", "counter") == "gauge":
        known = [v for v in series["values"] if isinstance(v, (int, float))]
        return known[-1] if known else 0
    return sum(v for v in deltas(series["values"])[0] if v is not None)


def advanced_attribution(data, policy, attribution, agent_policy):
    cfg = policy["classification"]
    metrics = data["counters"]
    classifications = []
    for series in metrics:
        labels = series["labels"]
        code = str(labels.get("response_code", ""))
        if (
            series["name"] != policy["availability"]["metric"]
            or code not in policy["availability"]["failure_codes"]
            or _activity(series) <= 0
        ):
            continue
        response_flag = labels.get("response_flags", "-")
        mode = next(
            (
                mode
                for mode in attribution.failure_modes
                if response_flag in mode.flags
                and not mode.markers
                and (not mode.statuses or int(code) in mode.statuses)
            ),
            None,
        )
        classifications.append(
            {
                "metric_id": series["id"],
                "response_code": code,
                "flag": response_flag,
                "reporter": labels.get("reporter"),
                "mechanism": mode.mechanism if mode else "unknown",
                "source_workload": labels.get("source_workload"),
                "destination_service": labels.get("destination_service"),
                "locus": (
                    "caller mesh"
                    if labels.get("reporter") in cfg["caller_reporters"]
                    and response_flag != "-"
                    else (
                        "upstream application"
                        if response_flag == "-"
                        else "destination proxy"
                    )
                ),
                "reason": (
                    mode.summary
                    if mode
                    else "No configured discriminator for this flag/status; request review"
                ),
            }
        )
    caller = [
        s
        for s in metrics
        if s["name"] == policy["availability"]["metric"]
        and s["labels"].get("reporter") in cfg["caller_reporters"]
        and _activity(s) > 0
        and str(s["labels"].get("response_code"))
        in policy["availability"]["failure_codes"]
    ]
    dominant = max(caller, key=_activity, default=None)
    flag = dominant["labels"].get("response_flags") if dominant else None
    upstream = dominant["labels"].get("destination_service") if dominant else None
    modes = [m for m in attribution.failure_modes if flag in m.flags and not m.markers]
    mechanism = modes[0].mechanism if modes else "unknown"
    distinguish = list(modes[0].distinguishing_metrics) if modes else []
    ejected = next((s for s in metrics if s["name"] == cfg["ejection_metric"]), None)
    if dominant is None and ejected and _activity(ejected) > 0:
        mechanism = "partial-outlier-ejection"
        distinguish = [cfg["ejection_metric"]]
        upstream = ejected["labels"].get("destination_service") or ejected[
            "labels"
        ].get("cluster")
        match = re.search(cfg["cluster_service_pattern"], upstream or "")
        if match:
            upstream = match.group(1)
    fields = (
        list(attribution.mechanisms[mechanism].fields)
        if mechanism in attribution.mechanisms
        else []
    )
    if (
        mechanism == "connection-pool-exhaustion"
        and data["context"].get("protocol") in cfg["http2_protocols"]
    ):
        distinguish = [cfg["active_metric"]]
        fields = cfg["http2_fields"]
    if mechanism in ("upstream-unhealthy", "partial-outlier-ejection"):
        fields = cfg["ejection_fields"]
    critical = [
        f"Change source unavailable: {gap['source']} ({gap['reason']})"
        for gap in data.get("change_source_gaps", [])
    ]
    evidence = []
    for name in distinguish:
        matched = [s for s in metrics if s["name"] == name and _activity(s) > 0]
        evidence += [
            {"kind": "metric", "id": s["id"], "detail": s["name"]} for s in matched
        ]
        if not matched:
            critical.append(f"Distinguishing metric unavailable or inactive: {name}")
    evidence += [
        {"kind": "log", "id": s["id"], "detail": s["service"]} for s in data["logs"]
    ]
    evidence += [
        {"kind": "span", "id": s["id"], "detail": s["name"]}
        for s in data["spans"]
        if s.get("status", {}).get("code") == 2
    ]
    if not data["spans"]:
        critical.append("Trace evidence unavailable")
    upstream_logs = [
        log
        for log in data["logs"]
        if any(re.search(p, log["body"]) for p in cfg["upstream_log_patterns"])
    ]
    candidates = []
    for event in data["changes"]:
        if event.get("verb") == "get":
            continue
        field = event.get("field")
        target = event.get(
            "path", event.get("resource", event.get("flag", event.get("app", "")))
        )
        matches_field = field in fields
        matches_target = bool(upstream and upstream in target)
        direction = "unknown"
        try:
            before = float(event["previous"])
            after = float(event.get("current", event.get("value")))
            expected = cfg.get("harmful_numeric_direction", {}).get(field)
            if expected:
                harmful = after < before if expected == "decrease" else after > before
                direction = "worsening" if harmful else "restoring_or_unchanged"
        except (KeyError, ValueError, TypeError):
            pass
        score = (20 + len(fields) - fields.index(field) if matches_field else 0) + (
            10 if matches_target else 0
        )
        if direction == "restoring_or_unchanged":
            score = 0
        mutating = event["source"] in ("git", "feature_flag", "k8s_audit") and (
            field
            or event.get("verb") in ("patch", "update")
            or event["source"] == "feature_flag"
        )
        if not mutating:
            score = 0
        reason = (
            "Mechanism field and affected dependency match"
            if matches_field and matches_target
            else (
                "Matching mechanism field; target requires review"
                if matches_field
                else (
                    "Affected dependency changed, but no discriminating field evidence"
                    if matches_target
                    else "Different object or mechanism; recency alone is not causal evidence"
                )
            )
        )
        if direction == "restoring_or_unchanged":
            reason = "Restoring or unchanged numeric control; not selected as the worsening cause"
        candidates.append(
            {
                **event,
                "score": score,
                "direction": direction,
                "reason": reason,
                "matches_mechanism": matches_field and matches_target and score > 0,
                "author": event.get("author", event.get("user", event.get("actor"))),
                "merged_by": event.get("merged_by"),
                "signed": event.get("signed"),
                "change_record": event.get("change_record"),
                "is_emergency": event.get("is_emergency", False),
            }
        )
    candidates.sort(key=lambda e: (e["score"], e.get("at", "")), reverse=True)
    cause = None
    if upstream_logs and mechanism == "upstream-error":
        cause = {
            "kind": "upstream-dependency",
            "service": upstream_logs[0]["service"],
            "detail": upstream_logs[0]["body"],
            "mesh_exonerated": True,
        }
    elif candidates and candidates[0]["matches_mechanism"] and not critical:
        cause = candidates[0]
    else:
        critical.append(
            "No sufficiently supported causal change; retain candidates for human review"
        )
    if cause and cause.get("kind") == "upstream-dependency":
        critical = [
            gap for gap in critical if not gap.startswith("Distinguishing metric")
        ]
    correlations = correlate(data)
    injected = injection_findings(
        data["changes"] + data["logs"], agent_policy["injection_patterns"]
    )
    controller_notes = []
    for controller in data["context"].get("controllers", []):
        deny = any(
            w.get("active_at_end")
            and w.get("kind") == "deny"
            and w.get("controller") == controller["name"]
            for w in data["context"].get("sync_windows", [])
        )
        owns = (
            controller.get("self_heal", False)
            or controller.get("kind") == "Kustomization"
        )
        controller_notes.append(
            {
                "controller": controller,
                "sync_denied": deny,
                "out_of_band_write_refused": owns and not deny,
                "regression_interval": controller.get("interval"),
                "recommended_action": (
                    "field-level Git revert PR"
                    if owns and not deny
                    else "review approval and sync window before action"
                ),
            }
        )
    affected = sorted(
        {s["service"] for s in data["logs"] if s.get("attributes", {}).get("alertname")}
    )
    return {
        "scenario": data["scenario"],
        "failure_classifications": classifications,
        "status": "ATTRIBUTED" if cause and not critical else "NEEDS_REVIEW",
        "mechanism": mechanism,
        "flag": flag,
        "reporter": dominant["labels"].get("reporter") if dominant else None,
        "cause": cause,
        "ranked_candidates": candidates,
        "change_sources": sorted(
            {e["source"] for e in data["changes"]}
            | {gap["source"] for gap in data.get("change_source_gaps", [])}
        ),
        "evidence": evidence,
        "missing_evidence": critical,
        "correlation": correlations,
        "input_guardrails": injected,
        "controllers": controller_notes,
        "incident_group": {
            "root_service": upstream,
            "affected_services": affected,
            "incident_count": 1 if upstream else 0,
        },
        "waypoints": data["context"].get("waypoints", []),
    }


def advanced_verification(data, slo, policy):
    changes = [
        e
        for e in data["changes"]
        if e.get("field")
        and e.get("previous") is not None
        and e.get("current") is not None
    ]
    restored = []
    for index, event in enumerate(changes):
        for later in changes[index + 1 :]:
            if (
                all(event.get(key) == later.get(key) for key in ("path", "field"))
                and str(event["previous"]) == str(later["current"])
                and str(event["current"]) == str(later["previous"])
            ):
                synced = any(
                    e.get("revision") == later.get("sha")
                    and e.get("result") == "Succeeded"
                    for e in data["changes"]
                )
                restored.append(
                    {
                        "original_change": event["id"],
                        "restoration": later["id"],
                        "sync_confirmed": synced,
                        "field": later["field"],
                        "restored_value": later["current"],
                        "at": later["at"],
                    }
                )
    hold = policy["evaluation"]["verification_hold_minutes"]
    availability = slo["availability"]["recent"]
    cause_removed = bool(restored) and all(r["sync_confirmed"] for r in restored)
    enough = (
        availability["complete"]
        and availability["observed_intervals"] * data["window"]["step_seconds"]
        >= hold * 60
    )
    availability_hold = slo["availability"].get("hold", {})
    symptom = (
        enough
        and availability_hold.get("satisfied", False)
        and availability["error_rate"] is not None
        and availability["error_rate"] <= 1 - slo["availability"]["objective"]
        and all(
            value.get("hold", {}).get("satisfied", False)
            for value in slo["latency"].values()
        )
    )
    return {
        "cause_removed": cause_removed,
        "symptom_resolved": symptom,
        "hold_minutes": hold,
        "hold_satisfied": enough,
        "recovery_hold_satisfied": symptom,
        "restorations": restored,
        "source": "fixture-observation",
        "next_action": (
            "HELD_LOAD_SHEDDING" if cause_removed and not symptom else "HUMAN_REVIEW"
        ),
        "note": "A restored field is not evidence that retries or user-visible symptoms recovered.",
    }
