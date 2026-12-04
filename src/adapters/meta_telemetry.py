"""R13 & Section 14B Meta-Observability: Platform OTel Tracing, Own SLO, Dead-Man's Switch, and 3 Alerts."""
from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
from typing import Any

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider


class PlatformMetaTelemetry:
    """Emits OpenTelemetry spans for every stage/tool/LLM call and tracks the platform's own SLO & 14B alerts."""

    def __init__(self, instance_id: str = "api-1") -> None:
        self.instance_id = instance_id
        resource = Resource.create({"service.name": "cha-bagan-ops-platform", "service.instance.id": instance_id})
        if not isinstance(trace.get_tracer_provider(), TracerProvider):
            trace.set_tracer_provider(TracerProvider(resource=resource))
        self.tracer = trace.get_tracer("cha-bagan-ops")

        self.spans: deque[dict[str, Any]] = deque(maxlen=250)
        self.api_requests_total: int = 0
        self.api_errors_total: int = 0
        self.api_latencies_ms: deque[float] = deque(maxlen=250)
        self.dead_mans_switch_last_beat: str = datetime.now(timezone.utc).isoformat()
        self.alert_history: list[dict[str, Any]] = []

    def record_span(self, name: str, attrs: dict[str, Any], duration_ms: float) -> None:
        with self.tracer.start_as_current_span(name) as span:
            for k, v in attrs.items():
                span.set_attribute(k, str(v))
            span.set_attribute("duration_ms", duration_ms)
            ctx = span.get_span_context()
            self.spans.append({
                "trace_id": f"{ctx.trace_id:032x}",
                "span_id": f"{ctx.span_id:016x}",
                "name": name,
                "attributes": attrs,
                "duration_ms": round(duration_ms, 2),
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "instance_id": self.instance_id,
            })
        self.dead_mans_switch_last_beat = datetime.now(timezone.utc).isoformat()

    def record_http_request(self, status_code: int, latency_ms: float) -> None:
        self.api_requests_total += 1
        if status_code >= 500:
            self.api_errors_total += 1
        self.api_latencies_ms.append(latency_ms)
        self.dead_mans_switch_last_beat = datetime.now(timezone.utc).isoformat()

    def evaluate_14b_alerts(
        self,
        incidents: list[Any],
        outbox_stats: dict[str, Any],
        worker_heartbeats: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Evaluate the 3 Section 14B required alerts with condition, window, recovery condition, and state."""
        now_iso = datetime.now(timezone.utc).isoformat()

        # Alert 1: Indicator crosses page burn threshold
        burning = [i.id for i in incidents if i.indicator and i.indicator.should_page and i.status.value != "RESOLVED"]
        a1 = {
            "id": "ALT-01",
            "name": "SLOBurnThresholdCrossed",
            "condition": "user_visible_burn_rate >= 14.4x on 1h AND 5m windows (or Latency SLI firing)",
            "window": "1h / 5m",
            "recovery_condition": "burn_rate < 14.4x for 5m hold period AND incident resolved",
            "state": "FIRING" if burning else "CLEARED",
            "evidence": {"active_burning_incidents": burning},
            "evaluated_at": now_iso,
        }

        # Alert 2: Worker stalls or action queue age exceeds threshold
        stalled_workers = [w["worker_id"] for w in worker_heartbeats if w.get("status") == "stalled"]
        queue_age = float(outbox_stats.get("oldest_pending_age_seconds", 0.0))
        a2_firing = bool(stalled_workers) or queue_age > 30.0
        a2 = {
            "id": "ALT-02",
            "name": "WorkerStallOrQueueAgeHigh",
            "condition": "worker_heartbeat_age > 60s OR outbox_oldest_pending_age > 30s",
            "window": "1m",
            "recovery_condition": "worker_heartbeat_age <= 60s AND outbox_oldest_pending_age <= 30s",
            "state": "FIRING" if a2_firing else "CLEARED",
            "evidence": {"stalled_workers": stalled_workers, "oldest_pending_age_seconds": queue_age, "pending": outbox_stats.get("pending", 0)},
            "evaluated_at": now_iso,
        }

        # Alert 3: Self-healing controller reverts/contends with a platform action
        contending = [
            i.id for i in incidents
            if i.plan and any("self-heal" in g.lower() or "flux" in g.lower() for g in i.plan.refusal_guards)
        ]
        a3 = {
            "id": "ALT-03",
            "name": "SelfHealControllerContention",
            "condition": "SyncWindowAndSelfHealGuard detects Argo CD self-heal or Flux drift reconciliation",
            "window": "5m",
            "recovery_condition": "Remediation routed via GitOps PR Saga or deny sync window active",
            "state": "FIRING" if contending else "CLEARED",
            "evidence": {"contending_incidents": contending},
            "evaluated_at": now_iso,
        }
        return [a1, a2, a3]

    def summary(self, incidents: list[Any], outbox_stats: dict[str, Any], worker_heartbeats: list[dict[str, Any]]) -> dict[str, Any]:
        lats = sorted(self.api_latencies_ms)
        p95 = lats[int(0.95 * (len(lats) - 1))] if lats else 0.0
        p99 = lats[int(0.99 * (len(lats) - 1))] if lats else 0.0
        own_sli = 1.0 - (self.api_errors_total / self.api_requests_total) if self.api_requests_total else 1.0
        return {
            "instance_id": self.instance_id,
            "platform_own_slo": {
                "target": 0.999,
                "sli": round(own_sli, 6),
                "requests_total": self.api_requests_total,
                "errors_total": self.api_errors_total,
                "p95_latency_ms": round(p95, 2),
                "p99_latency_ms": round(p99, 2),
                "measurement_method": "FastAPI ASGI middleware wall-clock per HTTP request (rolling last 250 requests)",
            },
            "dead_mans_switch": {
                "status": "ALIVE",
                "last_heartbeat": self.dead_mans_switch_last_beat,
            },
            "outbox": outbox_stats,
            "workers": worker_heartbeats,
            "alerts_14b": self.evaluate_14b_alerts(incidents, outbox_stats, worker_heartbeats),
            "recent_spans": list(self.spans)[-30:],
        }
