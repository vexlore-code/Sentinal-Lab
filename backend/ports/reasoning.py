"""Model boundary. SDKs and HTTP clients belong in adapters, never core."""

from typing import Any, Mapping, Protocol


class Reasoning(Protocol):
    def complete(self, task: str, context: Mapping[str, Any]) -> dict: ...
