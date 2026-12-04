"""Exclusion rules from configuration, applied to observations.

Supported match keys: attribute equality, or ``<attribute>_gt|_gte|_lt|_lte``.
Rules run in the configured order, each on the rows left by the previous rule,
so the per-rule counts never double-count a request.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Mapping, Sequence

from backend.core.config import ExclusionRule
from backend.core.models import RequestObservation

_OPERATORS = {
    "gt": lambda a, b: a > b,
    "gte": lambda a, b: a >= b,
    "lt": lambda a, b: a < b,
    "lte": lambda a, b: a <= b,
}


@dataclass(frozen=True)
class ExclusionCount:
    rule_id: str
    removed: int


def matches(row: RequestObservation, match: Mapping[str, Any]) -> bool:
    for key, expected in match.items():
        attribute, _, op = key.rpartition("_")
        if op in _OPERATORS and attribute and hasattr(row, attribute):
            actual = getattr(row, attribute)
        else:
            attribute, op = key, "eq"
            if not hasattr(row, attribute):
                return False
            actual = getattr(row, attribute)
        if actual is None:
            return False
        if op == "eq":
            if actual != expected:
                return False
        elif not _OPERATORS[op](actual, expected):
            return False
    return True


def split_excluded(
    rows: Iterable[RequestObservation], rules: Sequence[ExclusionRule]
) -> tuple[list[RequestObservation], list[ExclusionCount]]:
    """Return (kept rows, count removed per enabled rule)."""
    kept = list(rows)
    counts: list[ExclusionCount] = []
    for rule in rules:
        if not rule.enabled:
            continue
        remaining: list[RequestObservation] = []
        removed = 0
        for row in kept:
            if matches(row, rule.match):
                removed += 1
            else:
                remaining.append(row)
        counts.append(ExclusionCount(rule_id=rule.id, removed=removed))
        kept = remaining
    return kept, counts
