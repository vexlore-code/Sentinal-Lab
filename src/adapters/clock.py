"""ClockPort adapters: SystemClock and deterministic FixedClock."""
from __future__ import annotations

from datetime import datetime, timezone


class SystemClockAdapter:
    def now_utc(self) -> datetime:
        return datetime.now(timezone.utc)

    def now_iso_utc(self) -> str:
        return self.now_utc().isoformat()


class FixedClockAdapter:
    def __init__(self, fixed_iso: str = "2026-12-03T02:05:00+06:00") -> None:
        self._dt = datetime.fromisoformat(fixed_iso.replace("Z", "+00:00")).astimezone(timezone.utc)

    def now_utc(self) -> datetime:
        return self._dt

    def now_iso_utc(self) -> str:
        return self._dt.isoformat()

    def advance_seconds(self, seconds: float) -> None:
        from datetime import timedelta
        self._dt = self._dt + timedelta(seconds=seconds)
