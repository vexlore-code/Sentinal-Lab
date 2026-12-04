"""R1: service level indicator, exclusions, error budget, burn rate and ladder.

Burn rate = observed error rate / (1 - objective).

Long window assumption (statement Section 17 item 5): a 5-minute fixture has no
long window, so unless real history is supplied the prior part of each long
window is assumed clean (zero failures) at the observed traffic rate. That is
why scenario A shows a 142x single-window burn but only an 11.8x one-hour burn
(142 * 5/60), which stays below tier 1's 14.4x. Callers with real history pass
``clean_prior=False`` to use the observed rate for the whole long window.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any, Iterable, Mapping, Sequence

from backend.core.config import BurnTier, ServiceSLO
from backend.core.exclusions import ExclusionCount, split_excluded
from backend.core.models import RequestObservation
from backend.core.rollout import CanaryHealth, ShedRate, canary_health, shed_rate

_WINDOW_RE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*([smhdw])\s*$", re.IGNORECASE)
_UNIT_SECONDS = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}


def parse_window(spec: str) -> int:
    match = _WINDOW_RE.match(spec)
    if not match:
        raise ValueError(f"unsupported window spec: {spec!r}")
    value, unit = match.groups()
    return int(float(value) * _UNIT_SECONDS[unit.lower()])


def error_rate(errors: int, total: int) -> float:
    return errors / total if total else 0.0


def burn_rate(rate: float, objective: float) -> float:
    allowed = 1.0 - objective
    if allowed <= 0:
        return 0.0 if rate == 0 else float("inf")
    return rate / allowed


def page_estimate(
    current_burn: float,
    short_burn: float,
    threshold: float,
    long_window_minutes: float,
    observed_minutes: float,
) -> tuple[int | None, str]:
    """Minutes until the tier pages if the current burn rate continues.

    Bad minutes needed over the long window: ``threshold * long_window_minutes /
    current_burn``. The tier pages when that total is worse than the minutes
    already observed. A tier that pages only when the long AND short windows
    both burn is not expected to page at all when either the current rate or the
    short window is below threshold.
    """
    if current_burn <= 0 or current_burn < threshold or short_burn < threshold:
        return None, "will not page at the current rate"
    total_minutes = threshold * long_window_minutes / current_burn
    remaining = total_minutes - observed_minutes
    if remaining <= 0:
        return 0, "should already be firing"
    minutes = math.ceil(remaining)
    return minutes, f"would page in about {minutes} more min at the current rate"


@dataclass(frozen=True)
class RuleImpact:
    rule_id: str
    total: int
    errors: int
    error_rate: float


@dataclass(frozen=True)
class SLIResult:
    service: str
    total: int
    errors: int
    error_rate: float
    excluded: tuple[ExclusionCount, ...]
    without_rule: Mapping[str, RuleImpact]

    def excluded_count(self, rule_id: str) -> int:
        for count in self.excluded:
            if count.rule_id == rule_id:
                return count.removed
        return 0


@dataclass(frozen=True)
class ErrorBudget:
    objective: float
    window_days: float
    requests_per_second: float
    allowed_failures: float
    observed_failures: int
    consumed_fraction: float
    remaining: float
    remaining_fraction: float
    detail: str


@dataclass(frozen=True)
class TierEvaluation:
    tier: int
    long_window: str
    short_window: str
    factor: float
    action: str
    long_burn: float
    short_burn: float
    firing: bool
    long_window_seconds: int
    short_window_seconds: int
    blocked_by_long_window: bool = False
    would_page_minutes: float | None = None
    page_estimate_text: str = ""


@dataclass(frozen=True)
class SLOEvaluation:
    service: str
    objective: float
    sli: SLIResult
    single_window_burn: float
    budget: ErrorBudget
    tiers: tuple[TierEvaluation, ...]
    observed_seconds: float
    long_window_assumption: str
    canary: CanaryHealth | None = None
    shed: ShedRate | None = None


def compute_sli(service: ServiceSLO, rows: Iterable[RequestObservation]) -> SLIResult:
    rows = list(rows)
    kept, counts = split_excluded(rows, service.exclusions)
    errors = sum(1 for row in kept if row.is_error)

    without: dict[str, RuleImpact] = {}
    for rule in service.exclusions:
        others = tuple(r for r in service.exclusions if r.id != rule.id)
        alt_kept, _ = split_excluded(rows, others)
        alt_errors = sum(1 for row in alt_kept if row.is_error)
        without[rule.id] = RuleImpact(
            rule_id=rule.id,
            total=len(alt_kept),
            errors=alt_errors,
            error_rate=error_rate(alt_errors, len(alt_kept)),
        )

    return SLIResult(
        service=service.service,
        total=len(kept),
        errors=errors,
        error_rate=error_rate(errors, len(kept)),
        excluded=tuple(counts),
        without_rule=without,
    )


def compute_budget(
    objective: float,
    window_days: float,
    requests_per_second: float,
    observed_failures: int,
    method: str = "occurrences",
) -> ErrorBudget:
    allowed = (1.0 - objective) * requests_per_second * window_days * 86400
    consumed = observed_failures / allowed if allowed > 0 else float("inf")
    return ErrorBudget(
        objective=objective,
        window_days=window_days,
        requests_per_second=requests_per_second,
        allowed_failures=allowed,
        observed_failures=observed_failures,
        consumed_fraction=consumed,
        remaining=max(allowed - observed_failures, 0.0),
        remaining_fraction=max(1.0 - consumed, 0.0),
        detail=(
            f"{method}: allowed = (1-objective) x rps x window; "
            "budget is charged on user-visible failures only"
        ),
    )


def _rate_in_window(
    rows: Sequence[RequestObservation],
    window_seconds: int,
    observed_seconds: float,
    clean_prior: bool,
) -> float:
    """Error rate over a ladder window, given a shorter observation span."""
    if window_seconds <= observed_seconds or not clean_prior:
        return error_rate(
            sum(1 for row in rows if row.is_error), len(rows)
        )
    errors = sum(1 for row in rows if row.is_error)
    scaled_total = len(rows) * (window_seconds / observed_seconds)
    return error_rate(errors, int(scaled_total)) if scaled_total else 0.0


def evaluate_tiers(
    ladder: Sequence[BurnTier],
    rows: Sequence[RequestObservation],
    objective: float,
    observed_seconds: float,
    clean_prior: bool = True,
) -> tuple[TierEvaluation, ...]:
    observed_minutes = observed_seconds / 60.0
    raw_rate = _rate_in_window(
        rows, int(observed_seconds) or 1, observed_seconds, clean_prior
    )
    current_burn = burn_rate(raw_rate, objective)
    tiers = []
    for tier in ladder:
        long_s = parse_window(tier.long_window)
        short_s = parse_window(tier.short_window)
        long_br = burn_rate(
            _rate_in_window(rows, long_s, observed_seconds, clean_prior), objective
        )
        short_br = burn_rate(
            _rate_in_window(rows, short_s, observed_seconds, clean_prior), objective
        )
        firing = long_br >= tier.factor and short_br >= tier.factor
        blocked = not firing and short_br >= tier.factor and long_br < tier.factor
        minutes, text = page_estimate(
            current_burn,
            short_br,
            tier.factor,
            long_s / 60.0,
            observed_minutes,
        )
        tiers.append(
            TierEvaluation(
                tier=tier.tier,
                long_window=tier.long_window,
                short_window=tier.short_window,
                factor=tier.factor,
                action=tier.action,
                long_burn=long_br,
                short_burn=short_br,
                firing=firing,
                long_window_seconds=long_s,
                short_window_seconds=short_s,
                blocked_by_long_window=blocked,
                would_page_minutes=minutes,
                page_estimate_text=text,
            )
        )
    return tuple(tiers)


def evaluate_service(
    service: ServiceSLO,
    rows: Iterable[RequestObservation],
    requests_per_second: float,
    observed_seconds: float,
    clean_prior: bool | None = None,
    context: Mapping[str, Any] | None = None,
    config_revisions: Sequence[Mapping[str, Any]] = (),
) -> SLOEvaluation:
    rows = list(rows)
    if clean_prior is None:
        clean_prior = service.long_window_mode == "clean_prior"
    sli = compute_sli(service, rows)
    kept, _ = split_excluded(list(rows), service.exclusions)
    single = burn_rate(sli.error_rate, service.objective)
    budget = compute_budget(
        objective=service.objective,
        window_days=service.window_days,
        requests_per_second=requests_per_second,
        observed_failures=sli.errors,
        method=service.budgeting_method,
    )
    assumption = (
        "clean prior: the unobserved part of each long window is assumed to have "
        "zero failures at the observed traffic rate (statement Section 17 item 5)"
        if clean_prior
        else "no clean prior: the observed rate is taken as the whole window rate"
    )
    return SLOEvaluation(
        service=service.service,
        objective=service.objective,
        sli=sli,
        single_window_burn=single,
        budget=budget,
        tiers=evaluate_tiers(
            service.ladder, kept, service.objective, observed_seconds, clean_prior
        ),
        observed_seconds=observed_seconds,
        long_window_assumption=assumption,
        canary=canary_health(rows, context or {}, config_revisions),
        shed=shed_rate(rows, sli),
    )
