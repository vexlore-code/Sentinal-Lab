"""Application metrics derive durable outcomes from SQLite, not zero counters."""

from collections import Counter, deque
from contextlib import closing
import json
import threading
import time
import math
from datetime import datetime

from backend.adapters.telemetry import (
    INCIDENT_COUNT,
    ACTION_OUTCOMES,
    BURN_RATE,
    BUDGET_REMAINING,
)
from backend.adapters.config_loader import load_slo_config
from backend.adapters.fixture_loader import FixtureScenarioRepository
from backend.core.sli import evaluate_service


class PlatformStatus:
    def __init__(self, service, root, config):
        self.service, self.root, self.config = service, root, config
        self.requests = deque()
        self.lock = threading.Lock()
        self.cached_burns = []
        self.cache_at = 0.0

    def burns(self):
        if time.monotonic() - self.cache_at < self.config["metrics_refresh_seconds"]:
            return self.cached_burns
        config = load_slo_config(self.root / "config/slo.yaml")
        repo = FixtureScenarioRepository(self.root / "problem/fixtures/corrected")
        summaries = []
        for sid in repo.list_scenarios():
            fixture = repo.load(sid)
            observed = {r.service for r in fixture.observations}
            service = next(
                s
                for name, s in config.services.items()
                if name in observed and s.edge_path
            )
            seconds = (
                datetime.fromisoformat(fixture.window_end)
                - datetime.fromisoformat(fixture.window_start)
            ).total_seconds()
            result = evaluate_service(
                service,
                fixture.observations,
                fixture.requests_per_second,
                seconds,
                context=fixture.context,
                config_revisions=fixture.config_revisions,
            )
            tier = next((t for t in result.tiers if t.firing), None)
            summaries.append(
                {
                    "scenario": sid,
                    "burn_rate": result.single_window_burn,
                    "budget_remaining_fraction": result.budget.remaining_fraction,
                    "budget_remaining": result.budget.remaining,
                    "alert_tier": tier.tier if tier else None,
                    "alert_action": tier.action if tier else None,
                }
            )
            BURN_RATE.labels(scenario=sid).set(result.single_window_burn)
            BUDGET_REMAINING.labels(scenario=sid).set(result.budget.remaining_fraction)
        self.cached_burns = summaries
        self.cache_at = time.monotonic()
        return summaries

    def record(self, status, duration, now=None):
        now = time.monotonic() if now is None else now
        with self.lock:
            self.requests.append((now, int(status), duration))
            self._prune(now)

    def _prune(self, now):
        while (
            self.requests and self.requests[0][0] < now - self.config["window_seconds"]
        ):
            self.requests.popleft()

    def snapshot(self, now=None):
        with closing(self.service.store._connect()) as conn:
            incidents = [
                json.loads(row[0]) for row in conn.execute("SELECT data FROM incidents")
            ]
            actions = [
                json.loads(row[0]) for row in conn.execute("SELECT data FROM actions")
            ]
            events = [
                json.loads(row[0]) for row in conn.execute("SELECT data FROM history")
            ]
            executions = conn.execute("SELECT COUNT(*) FROM executions").fetchone()[0]
            queued = conn.execute(
                "SELECT created_at FROM outbox WHERE state IN ('QUEUED','CLAIMED')"
            ).fetchall()
            failed = conn.execute(
                "SELECT COUNT(*) FROM outbox WHERE state IN ('FAILED','REFUSED')"
            ).fetchone()[0]
            notifications = conn.execute(
                "SELECT COUNT(*) FROM notification_outbox WHERE state='QUEUED'"
            ).fetchone()[0]
            stream_events = conn.execute(
                "SELECT COUNT(*) FROM event_stream"
            ).fetchone()[0]
        states = Counter(i["status"] for i in incidents)
        outcomes = {
            "succeeded": sum(bool(a.get("executed")) for a in actions),
            "failed": sum(
                e.get("event_type") == "transition_refused"
                and e.get("after", {}).get("code") == "EXECUTION_FAILED"
                for e in events
            ),
            "pending": sum(
                not a.get("executed") and a.get("decision") != "REFUSED"
                for a in actions
            ),
        }
        INCIDENT_COUNT.clear()
        for status, count in states.items():
            INCIDENT_COUNT.labels(status=status).set(count)
        for outcome, count in outcomes.items():
            ACTION_OUTCOMES.labels(outcome=outcome).set(count)
        with self.lock:
            self._prune(time.monotonic() if now is None else now)
            samples = list(self.requests)
        bad = sum(s >= 500 for _, s, _ in samples)
        durations = sorted(duration for _, _, duration in samples)
        error_rate = bad / len(samples) if samples else None
        burn = (
            error_rate / (1 - self.config["objective"])
            if error_rate is not None
            else None
        )
        worker = self.service.store.health(
            time.time(), self.service.policy.worker["heartbeat_stale_seconds"]
        )
        alerts = [
            {
                "name": "BudgetExhausted",
                "condition": "error fraction exceeds the platform allowance",
                "active": burn is not None and burn >= 1,
                "severity": "critical",
            },
            {
                "name": "FastBurn",
                "condition": f"platform burn >= {self.config['fast_burn']}",
                "active": burn is not None and burn >= self.config["fast_burn"],
                "severity": "page",
            },
            {
                "name": "SlowBurn",
                "condition": f"platform burn >= {self.config['slow_burn']}",
                "active": burn is not None and burn >= self.config["slow_burn"],
                "severity": "ticket",
            },
            {
                "name": "DeadMan",
                "condition": "required worker heartbeat stale",
                "active": self.service.policy.worker["required_for_readiness"]
                and not worker["worker"],
                "severity": "critical",
            },
        ]
        return {
            "platform": "cha-bagan-ops-ai",
            "incidents": {
                "total": len(incidents),
                "open": sum(i["status"] != "RESOLVED" for i in incidents),
                "closed": states.get("RESOLVED", 0),
                "by_status": dict(states),
            },
            "actions": {"total": len(actions), **outcomes},
            "queue": {
                "depth": len(queued),
                "oldest_age_seconds": max(
                    (
                        max(0, time.time() - datetime.fromisoformat(row[0]).timestamp())
                        for row in queued
                    ),
                    default=0,
                ),
                "failed_or_refused": failed,
                "notifications_pending": notifications,
            },
            "audit": {
                "projection_events": stream_events,
                "history_events": len(events),
                "idempotent_executions": executions,
            },
            "self_slo": {
                "objective": self.config["objective"],
                "window_seconds": self.config["window_seconds"],
                "requests": len(samples),
                "errors": bad,
                "error_rate": error_rate,
                "burn_rate": burn,
                "budget_remaining_fraction": (
                    max(0, 1 - burn) if burn is not None else None
                ),
                "scope": "this API instance",
                "request_rate": len(samples) / self.config["window_seconds"],
                "latency_p95_seconds": (
                    durations[max(0, math.ceil(len(durations) * 0.95) - 1)]
                    if durations
                    else None
                ),
                "latency_method": "Nearest rank of middleware durations across observed routes; uncontrolled concurrency; operational window, not a load benchmark",
            },
            "alert_definitions": alerts,
            "dependencies": worker,
            "slo_burn_rates": self.burns(),
        }
