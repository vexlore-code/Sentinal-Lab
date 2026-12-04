"""NotificationPort adapter subscribed to Domain Events."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


class InMemoryNotificationAdapter:
    adapter_name = "in_memory_notifier"

    def __init__(self) -> None:
        self._items: list[dict[str, Any]] = []

    def notify(self, channel: str, title: str, payload: dict[str, Any]) -> dict[str, Any]:
        rec = {
            "channel": channel,
            "title": title,
            "payload": payload,
            "sent_at": datetime.now(timezone.utc).isoformat(),
        }
        self._items.append(rec)
        return rec

    def list_notifications(self) -> list[dict[str, Any]]:
        return list(self._items)
