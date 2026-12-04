"""Observer / Domain Events Bus (Section 19) — Pure Python stdlib."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass
class DomainEvent:
    event_type: str
    entity_id: str
    actor: str
    role: str
    timestamp: str
    note: str
    payload: dict[str, Any] = field(default_factory=dict)


Subscriber = Callable[[DomainEvent], None]


class DomainEventBus:
    """In-process publish/subscribe bus so stages never call UI or notifiers directly."""

    def __init__(self) -> None:
        self._subscribers: dict[str, list[Subscriber]] = {}
        self._wildcard_subscribers: list[Subscriber] = []

    def subscribe(self, event_type: str, callback: Subscriber) -> None:
        if event_type == "*":
            self._wildcard_subscribers.append(callback)
        else:
            self._subscribers.setdefault(event_type, []).append(callback)

    def publish(self, event: DomainEvent) -> None:
        for cb in list(self._wildcard_subscribers):
            cb(event)
        for cb in list(self._subscribers.get(event.event_type, [])):
            cb(event)
