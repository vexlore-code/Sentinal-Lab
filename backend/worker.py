"""Separate durable dispatcher. Leased jobs replay their original execution key.

Run: .venv/bin/python -m backend.worker
Crash recovery: an expired claim is retried, even if the effect already committed.
The domain's persisted idempotency key suppresses that second effect.
"""

import argparse
import os
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import signal
import socket
import time
from uuid import uuid4

from backend.adapters.clock import SystemClock
from backend.adapters.recovery_loader import load_recovery_config
from backend.adapters.simulated_cluster import SimulatedCluster
from backend.adapters.sqlite_store import SQLiteStore
from backend.adapters.telemetry import tracer
from backend.core.incidents import IncidentService
from backend.core.lifecycle import IncidentError
from backend.adapters.observed_incidents import ObservedIncidentCommands

ROOT = Path(__file__).resolve().parents[1]


class Worker:
    def __init__(self, service, worker_id, lease_seconds, agent=None, background=False):
        self.agent = agent
        self.executor = (
            ThreadPoolExecutor(
                max_workers=service.policy.worker["agent_concurrency"],
                thread_name_prefix="bounded-agent",
            )
            if background and agent
            else None
        )
        self.future = None
        self.service, self.worker_id, self.lease_seconds = (
            service,
            worker_id,
            lease_seconds,
        )

    def claim(self):
        now = time.time()
        with self.service.store.transaction() as tx:
            tx.connection.execute(
                "INSERT INTO worker_heartbeats VALUES(?,?) ON CONFLICT(worker_id) DO UPDATE SET seen_at=excluded.seen_at",
                (self.worker_id, now),
            )
            row = tx.connection.execute(
                "SELECT job_id,incident_id,action_id,idempotency_key,payload,attempts FROM outbox WHERE state='QUEUED' OR (state='CLAIMED' AND lease_until<?) ORDER BY rowid LIMIT 1",
                (now,),
            ).fetchone()
            if row is None:
                return None
            lease = now + self.lease_seconds
            tx.connection.execute(
                "UPDATE outbox SET state='CLAIMED',lease_until=?,attempts=attempts+1 WHERE job_id=?",
                (lease, row[0]),
            )
            return {
                "job_id": row[0],
                "incident_id": row[1],
                "action_id": row[2],
                "key": row[3],
                "payload": json.loads(row[4]),
                "lease": lease,
                "attempts": row[5] + 1,
            }

    def process(self, job):
        try:
            with tracer.start_as_current_span("worker.execute"):
                result = self.service.execute(
                    job["incident_id"],
                    job["action_id"],
                    job["key"],
                    agent=job["payload"].get("agent", False),
                )
            state, error = "DONE", None
        except IncidentError as exc:
            if exc.status >= 500:
                state, error = "QUEUED", exc.code
            else:
                state, error = "REFUSED", exc.code
            result = None
        except Exception as exc:
            state, error, result = "QUEUED", type(exc).__name__, None
        if (
            state == "QUEUED"
            and job["attempts"] >= self.service.policy.worker["max_dispatch_attempts"]
        ):
            state = "FAILED"
        with self.service.store.transaction() as tx:
            # An expired claimant cannot overwrite a newer worker's completion.
            tx.connection.execute(
                "UPDATE outbox SET state=?,result=?,error=?,lease_until=0 WHERE job_id=? AND state='CLAIMED' AND lease_until=?",
                (
                    state,
                    json.dumps(result) if result else None,
                    error,
                    job["job_id"],
                    job["lease"],
                ),
            )
        return state

    def once(self):
        job = self.claim()
        result = self.process(job) if job else None
        self.notifications()
        if self.agent:
            if not self.executor:
                self.agent.tick()
            elif self.future is None or self.future.done():
                if self.future is not None:
                    try:
                        self.future.result()
                    except Exception:
                        import logging

                        logging.getLogger(__name__).exception(
                            "Agent tick failed; dispatcher and heartbeat remain available"
                        )
                self.future = self.executor.submit(self.agent.tick)
        return result

    def notifications(self):
        from backend.adapters.notifications import StructuredLogNotification

        with self.service.store.transaction() as tx:
            rows = tx.connection.execute(
                "SELECT event_id,payload FROM notification_outbox WHERE state='QUEUED' ORDER BY event_id LIMIT ?",
                (self.service.policy.worker["notifications_per_poll"],),
            ).fetchall()
            for event_id, payload in rows:
                inserted = tx.connection.execute(
                    "INSERT OR IGNORE INTO notifications VALUES(?,?)",
                    (event_id, payload),
                ).rowcount
                if inserted:
                    with tracer.start_as_current_span("worker.notify"):
                        StructuredLogNotification().notify(
                            {"event_id": event_id, **json.loads(payload)}
                        )
                tx.connection.execute(
                    "UPDATE notification_outbox SET state='DELIVERED', attempts=attempts+1 WHERE event_id=?",
                    (event_id,),
                )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-path")
    parser.add_argument(
        "--recovery-config", default=os.environ.get("SENTINAL_RECOVERY_CONFIG")
    )
    parser.add_argument(
        "--advanced-config", default=os.environ.get("SENTINAL_ADVANCED_CONFIG")
    )
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    policy = load_recovery_config(args.recovery_config or ROOT / "config/agent.yaml")
    path = Path(args.database_path or policy.storage["sqlite_path"])
    if not path.is_absolute():
        path = ROOT / path
    service = IncidentService(
        SQLiteStore(path), policy, SystemClock(), SimulatedCluster()
    )
    service = ObservedIncidentCommands(service)
    from backend.core.agent import AgentService
    from backend.core.agent_loop import BoundedAgentLoop
    from backend.adapters.reasoning import build_reasoning
    from backend.adapters.agent_tools import FixtureAgentTools
    from backend.adapters.fixture_loader import FixtureScenarioRepository
    from backend.adapters.advanced_analysis import AdvancedAnalysis
    from backend.adapters.advanced_incidents import ObservationAwareRemediation

    analysis = AdvancedAnalysis(
        ROOT,
        Path(args.advanced_config) if args.advanced_config else None,
        service.store,
    )
    service.remediation = ObservationAwareRemediation(service.remediation, analysis)
    agent = BoundedAgentLoop(
        AgentService(
            service,
            build_reasoning(policy.reasoning, ROOT),
            FixtureAgentTools(
                FixtureScenarioRepository(),
                policy.agent["max_tool_records"],
                analysis,
                policy.agent["max_tool_points"],
            ),
        )
    )
    worker = Worker(
        service,
        f"{socket.gethostname()}:{uuid4()}",
        policy.worker["lease_seconds"],
        agent,
        background=True,
    )
    stop = False

    def shutdown(*_):
        nonlocal stop
        stop = True

    signal.signal(signal.SIGTERM, shutdown)
    signal.signal(signal.SIGINT, shutdown)
    while not stop:
        worker.once()
        if args.once:
            break
        time.sleep(policy.worker["poll_seconds"])
    if worker.executor:
        worker.executor.shutdown(wait=True, cancel_futures=True)


if __name__ == "__main__":
    main()
