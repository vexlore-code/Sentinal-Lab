"""Recovery policy parsed from data; no infrastructure dependencies."""

from dataclasses import dataclass, field
from typing import Any, Mapping


@dataclass(frozen=True)
class RecoveryConfig:
    storage: Mapping[str, Any]
    impact: Mapping[str, Any]
    ladder: tuple[Mapping[str, Any], ...]
    safety: Mapping[str, Any]
    verification: Mapping[str, Any]
    reasoning: Mapping[str, Any] = field(default_factory=dict)
    agent: Mapping[str, Any] = field(default_factory=dict)
    worker: Mapping[str, Any] = field(default_factory=dict)
    gitops: Mapping[str, Any] = field(default_factory=dict)

    @classmethod
    def from_mapping(cls, raw):
        verification = {"max_verification_attempts": 1, **raw.get("verification", {})}
        ladder = tuple(sorted(raw["recovery_ladder"], key=lambda item: item["rank"]))
        if len({item["level"] for item in ladder}) != len(ladder):
            raise ValueError("Recovery ladder levels must be unique")
        if int(verification["max_verification_attempts"]) < 1:
            raise ValueError("Verification attempt limit must be positive")
        baseline = float(verification["stable_baseline_error_rate"])
        if not 0 <= baseline <= 1:
            raise ValueError("Simulated baseline must be a probability")
        return cls(
            raw["storage"],
            raw["impact"],
            ladder,
            raw["safety"],
            verification,
            raw.get("reasoning", {}),
            raw.get("agent", {}),
            raw.get("worker", {}),
            raw.get("gitops", {}),
        )
