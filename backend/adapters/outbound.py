"""Shared per-dependency circuit breakers and bulkheads; no implicit write retry."""

from contextlib import contextmanager
from threading import Lock
from time import monotonic


class AdapterBlocked(RuntimeError):
    pass


class OutboundBoundaries:
    def __init__(self):
        self.lock = Lock()
        self.states = {}

    @contextmanager
    def call(self, key, config):
        with self.lock:
            state = self.states.setdefault(
                key, {"active": 0, "failures": 0, "until": 0}
            )
            if monotonic() < state["until"]:
                raise AdapterBlocked("Dependency circuit is open")
            if state["active"] >= config["max_concurrent"]:
                raise AdapterBlocked("Dependency concurrency limit reached")
            state["active"] += 1
        try:
            yield
        except Exception:
            with self.lock:
                state["failures"] += 1
                if state["failures"] >= config["failure_threshold"]:
                    state["until"] = monotonic() + config["cooldown_seconds"]
            raise
        else:
            with self.lock:
                state["failures"] = 0
                state["until"] = 0
        finally:
            with self.lock:
                state["active"] -= 1


outbound = OutboundBoundaries()
