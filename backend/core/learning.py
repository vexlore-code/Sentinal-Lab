"""Reuse explicit operator field preferences only among evidenced candidates."""

from dataclasses import replace


def apply_corrections(attribution, corrections):
    candidates = list(attribution.candidates)
    applied = []
    for correction in corrections:
        if (
            correction.get("kind") != "attribution"
            or correction.get("confirmed_abstention")
            or correction.get("mechanism") != attribution.mechanism
        ):
            continue
        matches = [
            c
            for c in candidates
            if c.object_kind == correction["object_kind"]
            and c.object_name == correction["object_name"]
            and c.field == correction["field"]
        ]
        if not matches:
            continue
        chosen = max(matches, key=lambda c: c.committed_at)
        candidates = [chosen] + [c for c in candidates if c != chosen]
        applied.append(
            {
                "actor": correction["actor"],
                "at": correction["at"],
                "field": correction["field"],
                "note": correction["note"],
            }
        )
    return replace(
        attribution, candidates=tuple(candidates), operator_corrections=tuple(applied)
    )


def calibration(corrections):
    reviewed = [c for c in corrections if c.get("kind") == "attribution"]
    positive = [c for c in reviewed if c.get("originally_attributed")]
    abstained = [c for c in reviewed if not c.get("originally_attributed")]
    return {
        "source": "explicit human reviews; not organiser ground truth",
        "reviews": len(reviewed),
        "attributed_reviews": len(positive),
        "abstention_reviews": len(abstained),
        "attribution_precision": (
            sum(c["original_correct"] for c in positive) / len(positive)
            if positive
            else None
        ),
        "correct_abstention_rate": (
            sum(c["confirmed_abstention"] for c in abstained) / len(abstained)
            if abstained
            else None
        ),
        "evidence_path_validity": (
            sum(c["evidence_valid"] for c in reviewed) / len(reviewed)
            if reviewed
            else None
        ),
    }
