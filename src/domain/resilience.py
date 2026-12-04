"""Resilience Patterns: Circuit Breaker, Bulkhead, Retry Budget (Section 19, pure stdlib)."""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable, Generic, TypeVar

T = TypeVar("T")


class CircuitOpenError(Exception):
    """Raised when an outbound adapter's circuit breaker is open."""


class BulkheadRejectedError(Exception):
    """Raised when concurrent outbound calls exceed bulkhead capacity."""


class RetryBudgetExhaustedError(Exception):
    """Raised when outbound query/retry budget is exhausted (bounded amplification, 14C)."""


@dataclass
class CircuitBreakerState:
    name: str
    state: str  # CLOSED | OPEN | HALF_OPEN
    failure_count: int
    failure_threshold: int
    opened_at: float
    recovery_timeout_seconds: float


class CircuitBreaker:
    """Protects every outbound adapter so an LLM or telemetry outage falls back cleanly."""

    def __init__(self, name: str, failure_threshold: int = 3, recovery_timeout_seconds: float = 30.0) -> None:
        self.name = name
        self.failure_threshold = failure_threshold
        self.recovery_timeout_seconds = recovery_timeout_seconds
        self._state = "CLOSED"
        self._failures = 0
        self._opened_at = 0.0

    def status(self) -> CircuitBreakerState:
        return CircuitBreakerState(
            name=self.name,
            state=self._state,
            failure_count=self._failures,
            failure_threshold=self.failure_threshold,
            opened_at=self._opened_at,
            recovery_timeout_seconds=self.recovery_timeout_seconds,
        )

    def call(self, fn: Callable[[], T]) -> T:
        now = time.monotonic()
        if self._state == "OPEN":
            if (now - self._opened_at) >= self.recovery_timeout_seconds:
                self._state = "HALF_OPEN"
            else:
                raise CircuitOpenError(f"Circuit breaker '{self.name}' is OPEN.")
        try:
            res = fn()
            self._failures = 0
            self._state = "CLOSED"
            return res
        except Exception:
            self._failures += 1
            if self._failures >= self.failure_threshold:
                self._state = "OPEN"
                self._opened_at = now
            raise

    def trip(self) -> None:
        self._failures = self.failure_threshold
        self._state = "OPEN"
        self._opened_at = time.monotonic()

    def reset(self) -> None:
        self._failures = 0
        self._state = "CLOSED"
        self._opened_at = 0.0


class Bulkhead:
    """Caps concurrent in-flight operations per adapter."""

    def __init__(self, name: str, max_concurrent: int = 4) -> None:
        self.name = name
        self.max_concurrent = max_concurrent
        self._in_flight = 0

    def acquire(self) -> None:
        if self._in_flight >= self.max_concurrent:
            raise BulkheadRejectedError(f"Bulkhead '{self.name}' full ({self._in_flight}/{self.max_concurrent}).")
        self._in_flight += 1

    def release(self) -> None:
        self._in_flight = max(0, self._in_flight - 1)


class RetryBudget:
    """Bounds telemetry polling and retry amplification against monitored services (Section 14C)."""

    def __init__(self, name: str, max_calls_per_cycle: int = 20, max_retries: int = 2) -> None:
        self.name = name
        self.max_calls_per_cycle = max_calls_per_cycle
        self.max_retries = max_retries
        self.calls_used = 0
        self.retries_used = 0

    def consume_call(self) -> None:
        if self.calls_used >= self.max_calls_per_cycle:
            raise RetryBudgetExhaustedError(
                f"Query budget exhausted for '{self.name}' ({self.calls_used}/{self.max_calls_per_cycle})."
            )
        self.calls_used += 1

    def consume_retry(self) -> bool:
        if self.retries_used >= self.max_retries:
            return False
        self.retries_used += 1
        return True

    def reset_cycle(self) -> None:
        self.calls_used = 0
        self.retries_used = 0
