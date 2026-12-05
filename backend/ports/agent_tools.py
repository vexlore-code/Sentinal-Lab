"""Read tools expose bounded, incident-scoped snapshots to the coordinator."""

from typing import Protocol


class AgentReadTools(Protocol):
    def read(self, tool: str, scenario: str) -> dict: ...
