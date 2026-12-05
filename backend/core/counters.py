"""R8 counter/rate evaluation. Missing intervals remain unknown, never healthy."""

import math
from collections import defaultdict
from backend.core.sli import parse_window


def deltas(values):
    increments, resets, gaps = [], [], []
    previous = None
    for index, current in enumerate(values):
        valid = (
            isinstance(current, (int, float))
            and not isinstance(current, bool)
            and math.isfinite(current)
            and current >= 0
        )
        if not valid or previous is None:
            increments.append(None)
            if not valid:
                gaps.append(index)
        elif current < previous:
            increments.append(current)
            resets.append(index)
        else:
            increments.append(current - previous)
        previous = current if valid else None
    return increments, resets, gaps


def counter_sum(series, points):
    if not series:
        return [None] * points
    values = [deltas(item["values"])[0] for item in series]
    return [
        sum(row) if all(v is not None for v in row) else None for row in zip(*values)
    ]


def evaluate_pair(
    good, bad, objective, ladder, step, minimum, end=None, method="occurrences"
):
    if not 0 < objective < 1:
        raise ValueError("Objective must be between zero and one")
    if method not in ("occurrences", "timeslices"):
        raise ValueError("Unsupported budgeting method")
    end = len(good) if end is None else end
    good, bad = good[:end], bad[:end]

    def window(seconds):
        count = max(1, math.ceil(seconds / step))
        rows = list(zip(good[-count:], bad[-count:]))
        known = [(g, b) for g, b in rows if g is not None and b is not None]
        total, errors = sum(g + b for g, b in known), sum(b for _, b in known)
        missing = len(rows) - len(known)
        bad_slices = sum((b / (g + b) > 1 - objective) for g, b in known if g + b > 0)
        eligible = sum(g + b > 0 for g, b in known)
        rate = (
            (errors / total if total else None)
            if method == "occurrences"
            else (bad_slices / eligible if eligible else None)
        )
        return {
            "total": total,
            "errors": errors,
            "error_rate": rate,
            "burn_rate": rate / (1 - objective) if rate is not None else None,
            "missing_intervals": missing,
            "observed_intervals": len(known),
            "required_intervals": count,
            "complete": len(rows) >= count and missing == 0,
            "low_traffic": total < minimum,
            "bad_slices": bad_slices,
            "eligible_slices": eligible,
        }

    tiers = []
    for tier in ladder:
        long = window(parse_window(tier.long_window))
        short = window(parse_window(tier.short_window))
        firing = (
            long["complete"]
            and short["complete"]
            and not long["low_traffic"]
            and not short["low_traffic"]
            and all(
                v["burn_rate"] is not None and v["burn_rate"] >= tier.factor
                for v in [long, short]
            )
        )
        tiers.append(
            {
                "tier": tier.tier,
                "factor": tier.factor,
                "long_window": tier.long_window,
                "short_window": tier.short_window,
                "long": long,
                "short": short,
                "firing": firing,
                "no_data": not long["complete"] or not short["complete"],
            }
        )
    observed = window(max(1, len(good)) * step)
    recent = window(parse_window(ladder[0].short_window))
    return {
        "objective": objective,
        "method": method,
        "observed": observed,
        "recent": recent,
        "tiers": tiers,
        "alerts": {
            "NoData": not recent["complete"],
            "LowTraffic": recent["low_traffic"],
            "SLOBurn": any(t["firing"] for t in tiers),
            "ObjectiveBreach": recent["complete"]
            and not recent["low_traffic"]
            and recent["error_rate"] is not None
            and recent["error_rate"] > 1 - objective,
        },
    }


def advanced_slo(data, service, policy, *, method=None, end=None):
    cfg = policy["availability"]
    points, step = data["window"]["points"], data["window"]["step_seconds"]
    series = data["counters"]
    metric = [
        s
        for s in series
        if s["name"] == cfg["metric"] and s.get("type", "counter") == "counter"
    ]
    edge = [
        s
        for s in metric
        if s["labels"].get("destination_service") == cfg["service"]
        and s["labels"].get("reporter") == cfg["edge_reporter"]
        and not any(d in s["labels"] for d in cfg["exclude_dimensions"])
    ]
    is_error = lambda s: str(s["labels"].get("response_code")) in cfg["failure_codes"]
    bad = [s for s in edge if is_error(s)]
    if cfg["include_caller_failures"]:
        bad += [
            s
            for s in metric
            if s["labels"].get("source_workload") == cfg["service"]
            and s["labels"].get("reporter") in cfg["caller_reporters"]
            and is_error(s)
        ]
    good = [s for s in edge if not is_error(s)]
    minimum = policy["low_traffic"]["minimum_requests"]

    def evaluate(good_series, bad_series, objective=service.objective):
        good_values = counter_sum(good_series, points)
        bad_values = counter_sum(bad_series, points)
        result = evaluate_pair(
            good_values,
            bad_values,
            objective,
            service.ladder,
            step,
            minimum,
            end,
            method or service.budgeting_method,
        )
        result["hold"] = verification_hold(
            good_values,
            bad_values,
            objective,
            step,
            policy["evaluation"]["verification_hold_minutes"],
            minimum,
            end,
        )
        return result

    availability = evaluate(good, bad)
    groups = defaultdict(list)
    for item in series:
        if item["name"] == policy["merchant"]["metric"]:
            groups[str(item["labels"].get(policy["merchant"]["dimension"]))].append(
                item
            )
    merchants = {
        name: evaluate(
            [
                s
                for s in items
                if s["labels"].get("outcome")
                not in policy["merchant"]["failure_outcomes"]
            ],
            [
                s
                for s in items
                if s["labels"].get("outcome") in policy["merchant"]["failure_outcomes"]
            ],
        )
        for name, items in groups.items()
    }
    routes = defaultdict(list)
    for item in metric:
        if (
            item["labels"].get("reporter") == cfg["edge_reporter"]
            and item["labels"].get("destination_service") == cfg["service"]
            and "route" in item["labels"]
            and "pod" not in item["labels"]
        ):
            routes[item["labels"]["route"]].append(item)
    route_results = {
        name: evaluate(
            [s for s in items if not is_error(s)], [s for s in items if is_error(s)]
        )
        for name, items in routes.items()
    }
    hist = defaultdict(dict)
    for item in series:
        if (
            item["name"] == policy["latency"]["metric"]
            and item["labels"].get("destination_service") == cfg["service"]
        ):
            hist[item["labels"].get("route", "all")][item["labels"]["le"]] = item
    latency = {}
    for route, buckets in hist.items():
        bound = buckets.get(str(policy["latency"]["threshold_ms"]))
        total = buckets.get("+Inf")
        if bound is None or total is None:
            latency[route] = {
                "status": "NO_DATA",
                "reason": "Required histogram bucket absent",
            }
            continue
        g, _, _ = deltas(bound["values"])
        t, _, _ = deltas(total["values"])
        inconsistent = [
            i
            for i, (gv, tv) in enumerate(zip(g, t))
            if gv is not None and tv is not None and gv > tv
        ]
        bad_values = [
            None if gv is None or tv is None or gv > tv else tv - gv
            for gv, tv in zip(g, t)
        ]
        good_values = [None if i in set(inconsistent) else v for i, v in enumerate(g)]
        latency[route] = {
            **evaluate_pair(
                good_values,
                bad_values,
                policy["latency"]["objective"],
                service.ladder,
                step,
                minimum,
                end,
                method or service.budgeting_method,
            ),
            "threshold_ms": policy["latency"]["threshold_ms"],
            "inconsistent_intervals": inconsistent,
            "hold": verification_hold(
                good_values,
                bad_values,
                policy["latency"]["objective"],
                step,
                policy["evaluation"]["verification_hold_minutes"],
                minimum,
                end,
            ),
        }
    caller_errors = [
        item
        for item in metric
        if item["labels"].get("reporter") in cfg["caller_reporters"] and is_error(item)
    ]
    error_deltas = counter_sum(caller_errors, points)[:end]
    first_failure = next(
        (i for i, value in enumerate(error_deltas) if value is not None and value > 0),
        None,
    )
    latency_onsets = {}
    for route, buckets in hist.items():
        bound = buckets.get(str(policy["latency"]["threshold_ms"]))
        total = buckets.get("+Inf")
        if not bound or not total:
            continue
        good_values = deltas(bound["values"])[0][:end]
        total_values = deltas(total["values"])[0][:end]
        streak = 0
        onset = None
        for index, (good_value, total_value) in enumerate(
            zip(good_values, total_values)
        ):
            valid = (
                good_value is not None
                and total_value is not None
                and total_value >= minimum
                and 0 <= good_value <= total_value
            )
            burning = (
                valid
                and ((total_value - good_value) / total_value)
                / (1 - policy["latency"]["objective"])
                >= policy["latency"]["onset_minimum_burn"]
            )
            streak = streak + 1 if burning else 0
            if streak >= policy["latency"]["onset_minimum_samples"]:
                onset = index - streak + 1
                break
        latency_onsets[route] = {
            "first_sustained_latency_sample": onset,
            "first_caller_failure_sample": first_failure,
            "latency_lead_minutes": (
                (first_failure - onset) * step / 60
                if onset is not None and first_failure is not None
                else None
            ),
            "status": "MEASURED" if onset is not None else "NOT_ESTABLISHED",
        }
    quality = []
    for item in series:
        if item.get("type", "counter") == "gauge":
            continue
        _, resets, gaps = deltas(item["values"])
        if resets or gaps:
            quality.append(
                {
                    "metric_id": item["id"],
                    "labels": item["labels"],
                    "counter_resets": resets,
                    "scrape_gaps": gaps,
                }
            )
    return {
        "scenario": data["scenario"],
        "window": data["window"],
        "availability": availability,
        "merchants": merchants,
        "routes": route_results,
        "latency": latency,
        "latency_onsets": latency_onsets,
        "data_quality": quality,
        "counter_semantics": "First sample and intervals touching gaps are unknown. Resets use the post-reset value. Subset/pod series are excluded from aggregate availability.",
        "availability_assumption": "Caller-side failure counters are projected onto the edge once; destination upstream counters are excluded to avoid double counting.",
    }


def verification_hold(good, bad, objective, step, minutes, minimum, end=None):
    count = math.ceil(minutes * 60 / step)
    rows = list(zip(good[:end], bad[:end]))[-count:]
    known = all(g is not None and b is not None for g, b in rows)
    complete = len(rows) == count and known
    traffic = sum(g + b for g, b in rows if g is not None and b is not None)
    healthy = (
        complete
        and traffic >= minimum
        and all(g + b > 0 and b / (g + b) <= 1 - objective for g, b in rows)
    )
    return {
        "minutes": minutes,
        "required_intervals": count,
        "complete": complete,
        "satisfied": healthy,
        "reason": (
            "Consecutive observed intervals meet the objective"
            if healthy
            else "Missing, low-traffic or burning interval prevents a recovery hold"
        ),
    }
