"""Advisory reasoning never receives a command or a state-store capability."""

from dataclasses import dataclass
from typing import Mapping, Any, Protocol


@dataclass(frozen=True)
class ReasoningReply:
    text: str
    model: str
    tokens_used: int = 0


class Reasoning(Protocol):
    async def generate(self, bundle: Mapping[str, Any], task: str) -> ReasoningReply: ...
