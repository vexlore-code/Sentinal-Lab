"""UTC wall clock for audit records; fixture decision time is separate."""

from datetime import datetime, timezone


class SystemClock:
    def now(self):
        return datetime.now(timezone.utc).isoformat()
