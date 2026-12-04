"""Standalone Outbox Worker (R17 / Section 14A): runs separately from API instances, resumes queued work without duplication."""
from __future__ import annotations

import argparse
import os
import signal
import time
from typing import Any

from src.adapters.notification import InMemoryNotificationAdapter
from src.adapters.storage import SQLiteEventAuditStore


class OutboxWorker:
    """Polls transactional outbox in shared SQLite store and processes queued dispatches idempotently."""

    def __init__(self, store: SQLiteEventAuditStore, worker_id: str = "worker-1") -> None:
        self.store = store
        self.worker_id = worker_id
        self.notifier = InMemoryNotificationAdapter()
        self.processed_ids: list[str] = []
        self._running = False

    def run_once(self) -> list[dict[str, Any]]:
        self.store.record_worker_heartbeat(self.worker_id, status="healthy")
        claimed = self.store.claim_pending_outbox(self.worker_id, limit=10)
        results = []
        for item in claimed:
            try:
                note_res = self.notifier.notify(
                    channel="outbox-dispatch",
                    title=f"{item['topic']} ({item['entity_id']})",
                    payload=item["payload"],
                )
                self.store.mark_outbox_done(item["id"], {"dispatched": True, "worker": self.worker_id, "notification": note_res})
                self.processed_ids.append(item["id"])
                results.append({"id": item["id"], "status": "DONE"})
            except Exception as exc:
                self.store.mark_outbox_failed(item["id"], str(exc))
                results.append({"id": item["id"], "status": "RETRY", "error": str(exc)})
        return results

    def run_forever(self, poll_interval: float = 1.0) -> None:
        self._running = True

        def _stop(_sig, _frame):
            self._running = False

        signal.signal(signal.SIGINT, _stop)
        signal.signal(signal.SIGTERM, _stop)
        while self._running:
            self.run_once()
            time.sleep(poll_interval)


def main() -> None:
    ap = argparse.ArgumentParser(description="CHA-BAGAN OPS AI standalone outbox worker")
    ap.add_argument("--db", default=os.getenv("DB_PATH", "data/cha_bagan_ops.db"))
    ap.add_argument("--worker-id", default=os.getenv("WORKER_ID", "worker-1"))
    ap.add_argument("--interval", type=float, default=1.0)
    ap.add_argument("--once", action="store_true")
    args = ap.parse_args()

    store = SQLiteEventAuditStore(args.db)
    worker = OutboxWorker(store, worker_id=args.worker_id)
    if args.once:
        res = worker.run_once()
        print(f"[{args.worker_id}] processed {len(res)} outbox item(s)")
    else:
        print(f"[{args.worker_id}] started polling {args.db} every {args.interval}s")
        worker.run_forever(args.interval)


if __name__ == "__main__":
    main()
