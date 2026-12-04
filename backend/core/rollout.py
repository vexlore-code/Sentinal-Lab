"""Canary and mesh rate-limit visibility (statement Section 17 erratum 9).

Canary and rate-limited requests stay out of the user-visible SLI, but erratum 9
treats them as real user failures, so the console must also report them. Every
number here is derived from the fixture's request observations: nothing is
assumed about which scenario is which.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Mapping, Sequence

from backend.core.models import RequestObservation


@dataclass(frozen=True)
class CanaryHealth:
    route: str
    version: str
    canary_requests: int
    canary_failures: int
    stable_requests: int
    stable_failures: int

    @property
    def canary_failure_rate(self) -> float:
        return self.canary_failures / self.canary_requests if self.canary_requests else 0.0

    @property
    def stable_failure_rate(self) -> float:
        return self.stable_failures / self.stable_requests if self.stable_requests else 0.0

    @property
    def stable_healthy(self) -> bool:
        return self.stable_failure_rate < self.canary_failure_rate

    @property
    def summary(self) -> str:
        if self.canary_failures and self.stable_healthy:
            return (
                f"Canary {self.version} is failing; the stable route is healthy. "
                "Recommend halting the rollout."
            )
        if self.canary_failures:
            return (
                f"Canary {self.version} is failing and the stable route is failing too; "
                "halt the rollout and investigate the shared dependency."
            )
        return f"Canary {self.version} is serving without failures."


@dataclass(frozen=True)
class ShedRate:
    shed_requests: int
    total_requests: int
    user_visible_errors: int
    user_visible_total: int

    @property
    def shed_rate(self) -> float:
        return self.shed_requests / self.total_requests if self.total_requests else 0.0

    @property
    def user_visible_error_rate(self) -> float:
        return (
            self.user_visible_errors / self.user_visible_total
            if self.user_visible_total
            else 0.0
        )


def _canary_route(context: Mapping[str, Any], rows: Sequence[RequestObservation]) -> str:
    routes = context.get("active_canary_routes") or []
    if routes and isinstance(routes[0], Mapping) and routes[0].get("route"):
        return str(routes[0]["route"])
    seen = [row.route for row in rows if row.is_canary and row.route]
    return seen[0] if seen else ""


def _canary_version(revisions: Iterable[Mapping[str, Any]]) -> str:
    for revision in revisions:
        name = str(revision.get("object_name", ""))
        field = str(revision.get("field", ""))
        if "canary" in name.lower() or "canary" in field.lower():
            return str(revision.get("current_value", ""))
    return ""


def canary_health(
    rows: Sequence[RequestObservation],
    context: Mapping[str, Any],
    revisions: Iterable[Mapping[str, Any]] = (),
) -> CanaryHealth | None:
    """Canary vs stable health, or ``None`` when the fixture has no canary traffic."""
    canary = [row for row in rows if row.is_canary]
    if not canary:
        return None
    stable = [row for row in rows if not row.is_canary]
    return CanaryHealth(
        route=_canary_route(context, rows),
        version=_canary_version(revisions),
        canary_requests=len(canary),
        canary_failures=sum(1 for row in canary if row.is_error),
        stable_requests=len(stable),
        stable_failures=sum(1 for row in stable if row.is_error),
    )


def shed_rate(rows: Sequence[RequestObservation], user_visible: Any) -> ShedRate | None:
    """Requests refused by the mesh rate limit, or ``None`` when there are none."""
    shed = sum(1 for row in rows if row.mesh_rejected)
    if not shed:
        return None
    return ShedRate(
        shed_requests=shed,
        total_requests=len(rows),
        user_visible_errors=user_visible.errors,
        user_visible_total=user_visible.total,
    )
