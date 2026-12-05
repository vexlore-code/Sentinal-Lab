"""Translate advanced measurements into the existing incident command boundary.

No request counts, change IDs or scenario outcomes are manufactured. Verification
re-reads the observation provider; a simulated write cannot turn burning fixture
data into a healthy measurement.
"""

from pathlib import PurePosixPath
from types import SimpleNamespace

from backend.core.attribution import Attribution, Candidate, EvidenceRef, RuledOut
from backend.core.learning import apply_corrections
from backend.core.models import FixtureScenario


def prepare(analysis, scenario, recovery, corrections):
    data = analysis.repository.load(scenario)
    result = analysis.evaluate(scenario)
    policy, service = analysis.policies()
    attribution = result["attribution"]
    revisions = []
    for event in attribution["ranked_candidates"]:
        if (
            not event.get("field")
            or event.get("previous") is None
            or event.get("current") is None
        ):
            continue
        path = event.get("path", "")
        kind = policy["objects"]["paths"].get(
            PurePosixPath(path).parts[0] if path else ""
        )
        name = PurePosixPath(path).stem if kind else None
        if not kind:
            resource = event.get("resource", "").split("/", 1)
            if len(resource) == 2:
                kind = policy["objects"]["kinds"].get(resource[0].lower())
                name = resource[1]
        if not kind or not name:
            continue
        revisions.append(
            {
                "id": event["id"],
                "object_kind": kind,
                "object_name": name,
                "field": event["field"],
                "current_value": str(event["current"]),
                "previous_value": str(event["previous"]),
                "commit_sha": event.get("sha", event["id"]),
                "committed_at": event["at"],
                "author": event.get("author") or "",
                "message": event.get("message", event.get("note", "")),
                "is_emergency": event.get("is_emergency", False),
                "change_record": event.get("change_record"),
                "repository": event.get("repo", ""),
                "path": path,
                "source": event["source"],
                "score": event["score"],
            }
        )
    supported = attribution.get("cause") or {}
    revisions.sort(key=lambda r: (r["id"] != supported.get("id"), -r["score"]))
    candidates = tuple(
        Candidate(
            r["object_kind"],
            r["object_name"],
            r["field"],
            r["previous_value"],
            r["current_value"],
            r["id"],
            r["commit_sha"],
            r["author"],
            r["message"],
            r["is_emergency"],
            r["committed_at"],
            None,
            None,
            index + 1,
            r["score"],
            (r["field"],),
        )
        for index, r in enumerate(revisions)
    )
    status = attribution["status"]
    if not candidates and supported.get("kind") != "upstream-dependency":
        status = "NEEDS_REVIEW"
    cause = Attribution(
        data["scenario"],
        status,
        attribution["mechanism"],
        attribution["mechanism"],
        attribution["flag"],
        "Mechanism-based advanced analysis; inspect source, discriminator and candidate evidence",
        tuple(EvidenceRef(**e) for e in attribution["evidence"]),
        candidates,
        tuple(
            RuledOut(e["id"], e["reason"])
            for e in attribution["ranked_candidates"]
            if e["score"] == 0
        ),
        tuple(attribution["missing_evidence"]),
        supported.get("detail"),
        supported.get("service"),
    )
    cause = apply_corrections(cause, corrections)
    context = {
        **data["context"],
        "edge_path": [service.service],
        "human_principals": [
            r["author"]
            for r in revisions
            if "@" in r["author"]
            and not any(
                word in r["author"].lower()
                for word in policy["objects"]["automation_markers"]
            )
        ],
    }
    if result["verification"]["cause_removed"] and revisions:
        restored = result["verification"]["restorations"][0]
        restoration = {
            "at": restored["at"],
            "field": restored["field"],
            "current": restored["restored_value"],
        }
        if restoration and restoration.get("field") == revisions[0]["field"]:
            context["remediation_attempt"] = {
                "at": restoration["at"],
                "action": "roll_back",
                "target": revisions[0]["object_kind"]
                + "/"
                + revisions[0]["object_name"],
                "applied_value": str(restoration["current"]),
                "note": "Recorded field restoration and controller sync; symptom must be checked separately",
            }
    routes = [
        name
        for name, value in {
            **result["slo"]["routes"],
            **result["slo"]["latency"],
        }.items()
        if value.get("alerts", {}).get("ObjectiveBreach")
    ]
    if not routes:
        routes = sorted(
            {
                span["attributes"]["http.route"]
                for span in data["spans"]
                if span.get("attributes", {}).get("http.route")
            }
        )
    recent = result["slo"]["availability"]["recent"]
    paging = result["slo"]["availability"]["alerts"]["SLOBurn"] or any(
        value.get("alerts", {}).get("SLOBurn")
        for value in result["slo"]["latency"].values()
    )
    severity = {
        "level": (
            "SEV-1" if paging else "SEV-2" if recent["errors"] or routes else "SEV-3"
        ),
        "reason": "Advanced multi-window availability/latency decisions; scope follows observed routes",
        "burn_rate": recent["burn_rate"],
        "burn_threshold": service.ladder[0].factor,
    }
    impact = {
        "severity": severity,
        "affected": [
            {
                "service": service.service,
                "route": route,
                "user_visible_requests": recent["total"],
                "user_visible_error_rate": recent["error_rate"],
            }
            for route in routes
        ],
        "named_component": None,
        "user_visible_error_rate": recent["error_rate"],
        "internal_error_rate": recent["error_rate"],
        "amplification": None,
    }
    metric_records = [
        {
            **{key: value for key, value in series.items() if key != "values"},
            "values": series["values"][-recovery.agent["max_tool_points"] :],
            "sample_count": len(series["values"]),
            "window": data["window"],
        }
        for series in data["counters"]
    ]
    fixture = FixtureScenario(
        data["scenario"],
        data["title"],
        data["window"]["start"],
        data["window"]["end"],
        0,
        context,
        (),
        (),
        tuple(data["logs"]),
        tuple(data["spans"]),
        tuple(revisions),
        extra={"metric_records": metric_records},
    )
    observed = result["slo"]["availability"]["observed"]
    allowance = observed["total"] * (1 - service.objective)
    evaluation = SimpleNamespace(
        objective=service.objective,
        sli=SimpleNamespace(
            error_rate=recent["error_rate"],
            errors=recent["errors"],
            total=recent["total"],
        ),
        budget=SimpleNamespace(
            consumed_fraction=observed["errors"] / allowance if allowance else 0
        ),
    )
    return fixture, evaluation, cause, impact, result


class ObservationAwareRemediation:
    def __init__(self, simulated, analysis):
        self.simulated, self.analysis = simulated, analysis

    def __getattr__(self, name):
        return getattr(self.simulated, name)

    def apply(self, tx, incident, action):
        if incident.get("_advanced"):
            from backend.core.lifecycle import IncidentError

            if incident["_advanced"].get("read_only"):
                raise IncidentError(
                    "TELEMETRY_DEGRADED",
                    "Refresh live observations before authorizing a write",
                )
            cfg, _ = self.analysis.policies()
            if cfg["telemetry"]["adapter"] == "live":
                from backend.adapters.live_telemetry import (
                    LiveTelemetry,
                    TelemetryUnavailable,
                )

                try:
                    LiveTelemetry(
                        self.analysis.repository.load(incident["scenario"]), cfg
                    ).collector_ready()
                except TelemetryUnavailable as error:
                    raise IncidentError(
                        "TELEMETRY_DEGRADED",
                        "Live Collector unavailable; no mutation applied",
                        503,
                    ) from error
        return self.simulated.apply(tx, incident, action)

    def observe(self, tx, incident, policy):
        baseline = self.simulated.observe(tx, incident, policy)
        if not incident.get("_advanced"):
            return baseline
        result = self.analysis.evaluate(incident["scenario"])
        recorded = result["verification"]
        cause = baseline["cause_removed"] or recorded["cause_removed"]
        return {
            **recorded,
            "cause_removed": cause,
            "symptom_resolved": recorded["symptom_resolved"]
            and not result.get("degraded"),
            "observed_error_rate": result["slo"]["availability"]["recent"][
                "error_rate"
            ],
            "target_error_rate": 1 - result["slo"]["availability"]["objective"],
            "simulation": "simulated effects; verification from observation provider",
            "note": "Cause and current counter-based symptom/hold checked separately; successful dispatch does not alter observed telemetry",
            "next_action": (
                "HELD_LOAD_SHEDDING"
                if cause and not recorded["symptom_resolved"]
                else "HUMAN_CLOSURE" if cause else "HUMAN_REVIEW"
            ),
        }
