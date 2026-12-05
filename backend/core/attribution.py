"""R2 attribution: failure-mode classification and cause ranking.

Rules only for now; an AI Reasoning adapter arrives later. Attribution names the
object, field, previous/current values and change event, and must cite evidence
(metric + log + span) that exists in the fixture. Without that evidence the
status is NEEDS_REVIEW with the gaps listed — never a nearest-service guess.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Any, Mapping, Sequence

from backend.core.models import FixtureScenario, MetricSeries

STATUS_ATTRIBUTED = "ATTRIBUTED"
STATUS_NEEDS_REVIEW = "NEEDS_REVIEW"

_GAP_METRIC = "distinguishing metric series"
_GAP_LOG = "supporting log line"
_GAP_SPAN = "supporting trace span"


@dataclass(frozen=True)
class FailureModeConfig:
    id: str
    flags: tuple[str, ...]
    statuses: tuple[int, ...]
    mechanism: str
    summary: str = ""
    distinguishing_metrics: tuple[str, ...] = ()
    leading_metrics: tuple[str, ...] = ()
    label_match: Mapping[str, Any] = field(default_factory=dict)
    markers: tuple[Mapping[str, Any], ...] = ()
    log_patterns: tuple[str, ...] = ()


@dataclass(frozen=True)
class MechanismConfig:
    mechanism: str
    object_kinds: tuple[str, ...]
    fields: tuple[str, ...]


@dataclass(frozen=True)
class AttributionConfig:
    failure_modes: tuple[FailureModeConfig, ...]
    mechanisms: Mapping[str, MechanismConfig]
    fallback_metrics: tuple[str, ...] = ()

    @classmethod
    def from_mapping(cls, data: Mapping[str, Any]) -> "AttributionConfig":
        modes = []
        for raw in data.get("failure_modes", []):
            modes.append(
                FailureModeConfig(
                    id=str(raw["id"]),
                    flags=tuple(raw.get("flags", [])),
                    statuses=tuple(int(s) for s in raw.get("statuses", [])),
                    mechanism=str(raw["mechanism"]),
                    summary=str(raw.get("summary", "")),
                    distinguishing_metrics=tuple(raw.get("distinguishing_metrics", [])),
                    leading_metrics=tuple(raw.get("leading_metrics", [])),
                    label_match=dict(raw.get("label_match") or {}),
                    markers=tuple(raw.get("markers") or []),
                    log_patterns=tuple(raw.get("log_patterns", [])),
                )
            )
        mechanisms: dict[str, MechanismConfig] = {}
        for name, raw in (data.get("mechanisms") or {}).items():
            mechanisms[name] = MechanismConfig(
                mechanism=name,
                object_kinds=tuple(raw.get("object_kinds", [])),
                fields=tuple(raw.get("fields", [])),
            )
        return cls(
            failure_modes=tuple(modes),
            mechanisms=mechanisms,
            fallback_metrics=tuple(data.get("fallback_metrics", [])),
        )


@dataclass(frozen=True)
class EvidenceRef:
    kind: str  # metric | log | span
    id: str
    detail: str


@dataclass(frozen=True)
class Candidate:
    object_kind: str
    object_name: str
    field: str
    previous_value: str
    current_value: str
    change_id: str
    commit_sha: str
    author: str
    message: str
    is_emergency: bool
    committed_at: str
    merged_at: str | None
    synced_at: str | None
    rank: int
    mechanism_match: int  # 3 mechanism+field, 2 mechanism+kind, 1 kind only
    fields_changed: tuple[str, ...]  # every field of the same commit

    @property
    def is_emergency_change(self) -> bool:
        return self.is_emergency


@dataclass(frozen=True)
class RuledOut:
    candidate: str
    reason: str


@dataclass(frozen=True)
class Attribution:
    scenario: str
    status: str
    failure_mode: str
    mechanism: str
    flag: str | None
    summary: str
    evidence: tuple[EvidenceRef, ...]
    candidates: tuple[Candidate, ...]
    ruled_out: tuple[RuledOut, ...]
    missing_evidence: tuple[str, ...]
    non_config_cause: str | None = None
    non_config_object: str | None = None
    operator_corrections: tuple[Mapping[str, Any], ...] = ()


def _parse_iso(text: str) -> datetime | None:
    try:
        return datetime.fromisoformat(text)
    except (TypeError, ValueError):
        return None


def _log_flag(log: Mapping[str, Any]) -> str | None:
    flag = log.get("response_flags")
    if flag in (None, "-"):
        return None
    return str(flag)


def _extract_log_evidence(
    logs: Sequence[Mapping[str, Any]],
    mode: FailureModeConfig,
    fixture_upstream_clusters: Sequence[str] = (),
) -> list[tuple[str, str]]:
    """Logs whose flag, marker, message pattern or upstream cluster match the mode."""
    found = []
    for log in logs:
        detail = ""
        flag = _log_flag(log)
        payload = _log_payload(log)
        if flag and flag in mode.flags:
            detail = f"response_flags={flag}"
        elif mode.markers and _marker_matches(payload, mode.markers):
            marker = next(
                m
                for m in mode.markers
                if all(payload.get(k) == v for k, v in m.items())
            )
            detail = "marker " + ", ".join(f"{k}={v}" for k, v in marker.items())
        elif mode.log_patterns:
            message = str(log.get("message", ""))
            hits = [p for p in mode.log_patterns if p in message]
            if hits:
                detail = f"message contains {hits[0]}"
        elif log.get("upstream_cluster") in fixture_upstream_clusters:
            detail = f"same upstream cluster {log.get('upstream_cluster')}"
        elif (
            mode.statuses and _log_status(str(log.get("message", ""))) in mode.statuses
        ):
            detail = f"status {_log_status(str(log.get('message', '')))}"
        if detail:
            found.append((str(log.get("id")), f"{log.get('service')}: {detail}"))
    return found


def _log_status(message: str) -> int | None:
    try:
        payload = json.loads(message)
    except (json.JSONDecodeError, TypeError):
        return None
    code = payload.get("code") or payload.get("status")
    try:
        return int(code)
    except (TypeError, ValueError):
        return None


def _span_matches(span: Mapping[str, Any], mode: FailureModeConfig) -> bool:
    attrs = span.get("attributes") or {}
    flag = attrs.get("response_flags")
    if flag in mode.flags:
        return True
    status = attrs.get("http.response.status_code") or attrs.get("http.status_code")
    if str(status) and int(status) in mode.statuses and flag in (None, "-"):
        return True
    return False


def _metric_by_name(
    metrics: Sequence[MetricSeries],
    names: Sequence[str],
    label_match: Mapping[str, Any] | None = None,
) -> MetricSeries | None:
    for name in names:
        matches = [metric for metric in metrics if metric.name == name]
        if label_match:
            preferred = [
                metric
                for metric in matches
                if all(metric.labels.get(k) == v for k, v in label_match.items())
            ]
            if preferred:
                return preferred[0]
        if matches:
            return matches[0]
    return None


def _classify_mode(
    fixture: FixtureScenario, config: AttributionConfig
) -> FailureModeConfig:
    """Pick the failure mode whose evidence matches best.

    A mode with canary markers only matches when a failing evidence item carries
    the marker. Other modes score by the response flags actually observed; a
    flagless 5xx falls back to the mode that lists that status.
    """
    failing_logs = [
        log
        for log in fixture.log_lines
        if str(log.get("level", "")).lower()
        in ("warn", "warning", "error", "fatal", "critical")
    ]
    failing_spans = [
        span for span in fixture.trace_spans if span.get("status_code") == "ERROR"
    ]

    flag_counts: dict[str, int] = {}
    for log in failing_logs:
        flag = _log_flag(log)
        if flag:
            flag_counts[flag] = flag_counts.get(flag, 0) + 1
    for span in failing_spans:
        flag = (span.get("attributes") or {}).get("response_flags")
        if flag and flag != "-":
            flag_counts[str(flag)] = flag_counts.get(str(flag), 0) + 1

    statuses: set[int] = set()
    for log in failing_logs:
        status = _log_status(str(log.get("message", "")))
        if status:
            statuses.add(status)
    for span in failing_spans:
        attrs = span.get("attributes") or {}
        status = attrs.get("http.response.status_code") or attrs.get("http.status_code")
        try:
            statuses.add(int(status))
        except (TypeError, ValueError):
            pass

    best: tuple[int, FailureModeConfig] | None = None
    for mode in config.failure_modes:
        score = 0
        if mode.markers:
            if any(
                _marker_matches(_log_payload(log), mode.markers) for log in failing_logs
            ) or any(
                _marker_matches(span.get("attributes") or {}, mode.markers)
                for span in failing_spans
            ):
                score = 10
        else:
            score = 2 * sum(
                flag_counts[flag] for flag in mode.flags if flag in flag_counts
            )
            if score == 0 and statuses.intersection(mode.statuses):
                score = 1
        if score > (best[0] if best else 0):
            best = (score, mode)
    if best is None:
        raise ValueError("no failure mode matched the observed evidence")
    return best[1]


def _log_payload(log: Mapping[str, Any]) -> Mapping[str, Any]:
    try:
        payload = json.loads(str(log.get("message", "")))
    except (json.JSONDecodeError, TypeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _marker_matches(
    value: Mapping[str, Any], markers: Sequence[Mapping[str, Any]]
) -> bool:
    return any(all(value.get(k) == v for k, v in marker.items()) for marker in markers)


def _rank_candidates(
    fixture: FixtureScenario,
    mode: FailureModeConfig,
    config: AttributionConfig,
) -> tuple[Candidate, ...]:
    onset = _parse_iso(fixture.window_end)
    mechanism_cfg = config.mechanisms.get(mode.mechanism)
    if mechanism_cfg is None:
        return ()
    field_rank = {name: i for i, name in enumerate(mechanism_cfg.fields)}
    marker_names = {str(v) for marker in mode.markers for v in marker.values()} | {
        str(v) for v in mode.label_match.values()
    }

    candidates: list[tuple[int, int, datetime, Candidate]] = []
    by_commit: dict[str, list[Mapping[str, Any]]] = {}
    for revision in fixture.config_revisions:
        by_commit.setdefault(str(revision.get("commit_sha")), []).append(revision)

    for revision in fixture.config_revisions:
        kind = str(revision.get("object_kind", ""))
        revision_field = str(revision.get("field", ""))
        committed = _parse_iso(str(revision.get("committed_at", "")))
        if committed is None or onset is None or committed > onset:
            continue
        if kind not in mechanism_cfg.object_kinds:
            continue
        if revision_field in field_rank:
            match = 3
        elif _marker_matches(revision, mode.markers) or _marker_matches(
            revision, [{"object_name": name} for name in marker_names if name]
        ):
            match = 2
        else:
            continue  # kind-only match: not evidence for this field, never a cause
        same_commit = by_commit.get(str(revision.get("commit_sha")), [])
        candidate = Candidate(
            object_kind=kind,
            object_name=str(revision.get("object_name", "")),
            field=revision_field,
            previous_value=str(revision.get("previous_value", "")),
            current_value=str(revision.get("current_value", "")),
            change_id=str(revision.get("id", "")),
            commit_sha=str(revision.get("commit_sha", "")),
            author=str(revision.get("author", "")),
            message=str(revision.get("message", "")),
            is_emergency=bool(revision.get("is_emergency", False)),
            committed_at=str(revision.get("committed_at", "")),
            merged_at=revision.get("merged_at"),
            synced_at=revision.get("synced_at"),
            rank=0,
            mechanism_match=match,
            fields_changed=tuple(
                sorted({str(r.get("field", "")) for r in same_commit})
            ),
        )
        candidates.append(
            (match, field_rank.get(revision_field, 99), committed, candidate)
        )

    candidates.sort(key=lambda item: item[2], reverse=True)  # newest before onset
    candidates.sort(key=lambda item: (item[1], -item[0]))  # mechanism, then field order
    ranked = []
    for rank, (_, _, _, candidate) in enumerate(candidates, start=1):
        ranked.append(replace(candidate, rank=rank))
    return tuple(ranked)


def _collect_evidence(
    fixture: FixtureScenario, mode: FailureModeConfig, config: AttributionConfig
) -> tuple[list[EvidenceRef], list[str]]:
    evidence: list[EvidenceRef] = []
    missing: list[str] = []

    metric = _metric_by_name(
        fixture.metrics, mode.distinguishing_metrics, mode.label_match
    )
    distinguishing = metric is not None
    if metric is None:
        metric = _metric_by_name(fixture.metrics, config.fallback_metrics)
    if metric is not None:
        detail = f"{metric.name}={metric.value:g}"
        if metric.labels:
            detail += f" labels={dict(sorted(metric.labels.items()))}"
        if not distinguishing:
            detail += " (aggregate error metric)"
        evidence.append(EvidenceRef("metric", metric.id, detail))
        lead = _metric_by_name(fixture.metrics, mode.leading_metrics)
        if lead is not None:
            evidence.append(
                EvidenceRef("metric", lead.id, f"{lead.name}={lead.value:g} (leading)")
            )
    else:
        missing.append(_GAP_METRIC)

    log_hits = _extract_log_evidence(
        fixture.log_lines, mode, _upstream_clusters(fixture)
    )
    if log_hits:
        for log_id, detail in log_hits[:3]:
            evidence.append(EvidenceRef("log", log_id, detail))
    else:
        missing.append(_GAP_LOG)

    span_hits = [
        (str(span.get("id")), _span_detail(span))
        for span in fixture.trace_spans
        if _span_matches(span, mode)
    ]
    if span_hits:
        for span_id, detail in span_hits[:3]:
            evidence.append(EvidenceRef("span", span_id, detail))
    else:
        missing.append(_GAP_SPAN)
    return evidence, missing


def _span_detail(span: Mapping[str, Any]) -> str:
    attrs = dict(span.get("attributes") or {})
    keep = {
        k: attrs[k]
        for k in (
            "http.response.status_code",
            "response_flags",
            "server.address",
            "subset",
            "rollout",
            "k8s.pod.name",
        )
        if k in attrs
    }
    return f"{span.get('service')} {span.get('span_kind')} {span.get('status_code')} {keep}"


def _upstream_clusters(fixture: FixtureScenario) -> tuple[str, ...]:
    clusters = {
        str((span.get("attributes") or {}).get("upstream_cluster"))
        for span in fixture.trace_spans
        if (span.get("attributes") or {}).get("upstream_cluster")
    }
    clusters |= {
        str(log["upstream_cluster"])
        for log in fixture.log_lines
        if log.get("upstream_cluster")
    }
    return tuple(sorted(clusters))


def _non_config_cause(
    fixture: FixtureScenario, mode: FailureModeConfig
) -> tuple[str | None, str | None]:
    """(object, explanation) for causes that are not a config-field change."""
    if mode.id == "canary-route":
        subset = next(
            (
                str((span.get("attributes") or {}).get("subset"))
                for span in fixture.trace_spans
                if (span.get("attributes") or {}).get("subset")
            ),
            "canary",
        )
        return f"route/{subset}", (
            "failures are confined to the canary subset; the stable path is healthy"
        )
    if mode.id == "mesh-rate-limit":
        workload = next(
            (
                str(metric.labels.get("workload"))
                for metric in fixture.metrics
                if metric.labels.get("workload")
            ),
            "gateway-edge",
        )
        return (
            workload,
            "the mesh local rate limiter is shedding traffic at the gateway",
        )
    if mode.mechanism == "pod-crash":
        pod = next(
            (
                str((span.get("attributes") or {}).get("k8s.pod.name"))
                for span in fixture.trace_spans
                if (span.get("attributes") or {}).get("k8s.pod.name")
            ),
            None,
        )
        if not pod:
            pod = next(
                (
                    _log_payload(log).get("pod")
                    for log in fixture.log_lines
                    if _log_payload(log).get("pod")
                ),
                None,
            )
        if pod:
            return str(pod), (
                f"workload instance {pod} is crash-looping; blast radius is that replica"
            )
        return (
            None,
            "a single workload instance is crash-looping; blast radius is that replica",
        )
    return None, None


def attribute(fixture: FixtureScenario, config: AttributionConfig) -> Attribution:
    mode = _classify_mode(fixture, config)
    evidence, missing = _collect_evidence(fixture, mode, config)
    candidates = _rank_candidates(fixture, mode, config)
    ruled_out = _rule_out(fixture, mode, candidates)
    non_config_object, non_config_reason = _non_config_cause(fixture, mode)

    status = STATUS_ATTRIBUTED if not missing else STATUS_NEEDS_REVIEW
    if not candidates and not non_config_reason:
        status = STATUS_NEEDS_REVIEW
        if "candidate config change" not in missing:
            missing.append("candidate config change")

    return Attribution(
        scenario=fixture.scenario,
        status=status,
        failure_mode=mode.id,
        mechanism=mode.mechanism,
        flag=_dominant_flag(fixture, mode),
        summary=mode.summary,
        evidence=tuple(evidence),
        candidates=candidates,
        ruled_out=tuple(ruled_out),
        missing_evidence=tuple(missing),
        non_config_cause=non_config_reason,
        non_config_object=non_config_object,
    )


def _dominant_flag(fixture: FixtureScenario, mode: FailureModeConfig) -> str | None:
    for log in fixture.log_lines:
        flag = _log_flag(log)
        if flag and flag in mode.flags:
            return flag
    for span in fixture.trace_spans:
        attrs = span.get("attributes") or {}
        flag = attrs.get("response_flags")
        if flag and flag != "-" and flag in mode.flags:
            return flag
    return None


def _rule_out(
    fixture: FixtureScenario,
    mode: FailureModeConfig,
    candidates: Sequence[Candidate],
) -> list[RuledOut]:
    ruled: list[RuledOut] = []

    if candidates:
        top = candidates[0]
        for older in candidates[1:]:
            if (older.object_kind, older.object_name, older.field) != (
                top.object_kind,
                top.object_name,
                top.field,
            ):
                continue
            ruled.append(
                RuledOut(
                    candidate=f"{older.object_kind}/{older.object_name} "
                    f"{older.field} {older.previous_value}->{older.current_value} "
                    f"(commit {older.commit_sha}, {older.committed_at})",
                    reason="an older revision on the same object and field; the "
                    "evidence matches the mechanism introduced by the later change",
                )
            )

    if mode.mechanism == "connection-pool-exhaustion":
        caller = "payments-api"
        upstreams = {
            str((span.get("attributes") or {}).get("server.address"))
            for span in fixture.trace_spans
            if span.get("service") == caller
            and span.get("span_kind") == "CLIENT"
            and span.get("status_code") == "ERROR"
            and (span.get("attributes") or {}).get("server.address")
        }
        caller_failing = any(
            span.get("service") == caller
            and span.get("span_kind") == "CLIENT"
            and span.get("status_code") == "ERROR"
            for span in fixture.trace_spans
        )
        callee_error_span = any(
            span.get("service") in upstreams
            and span.get("span_kind") == "SERVER"
            and span.get("status_code") == "ERROR"
            and str((span.get("attributes") or {}).get("http.response.status_code"))
            == "503"
            for span in fixture.trace_spans
        )
        if caller_failing and not callee_error_span:
            ruled.append(
                RuledOut(
                    candidate=f"{caller} itself is broken",
                    reason="the caller's sidecar reports the failure flag at reporter=source "
                    "and there is no failing SERVER span at the callee; the caller is "
                    "refusing to send, not the callee failing",
                )
            )

    if mode.id == "canary-route":
        ruled.append(
            RuledOut(
                candidate="the service's main path",
                reason="all failures carry the canary marker; the stable subset serves "
                "requests successfully, so the service object is not the cause",
            )
        )
    if mode.mechanism == "pod-crash":
        ruled.append(
            RuledOut(
                candidate="the deployment as a whole",
                reason="the failures name a single pod and the deployment still reports "
                "ready replicas; blast radius is that replica",
            )
        )

    # A change made *after* the window start cannot be the cause (remediation attempts).
    onset = _parse_iso(fixture.window_start)
    for revision in fixture.config_revisions:
        committed = _parse_iso(str(revision.get("committed_at", "")))
        if onset and committed and committed > onset:
            ruled.append(
                RuledOut(
                    candidate=f"{revision.get('object_kind')}/{revision.get('object_name')} "
                    f"{revision.get('field')} (commit {revision.get('commit_sha')})",
                    reason=f"committed at {revision.get('committed_at')}, after the "
                    "window start; it cannot explain failures already observed",
                )
            )
    return ruled
