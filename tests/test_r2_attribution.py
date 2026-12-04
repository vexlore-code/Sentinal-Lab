"""R2 acceptance: attribution values, evidence links and honest declines.

Expected values come from tests/acceptance/cases-part1.json (corrected reading).
Tests compare object/field/values, never hard-coded record IDs; evidence IDs are
checked for existence in the fixture, not against fixed strings.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from backend import cli
from backend.adapters.attribution_loader import load_attribution_config
from backend.adapters.fixture_loader import FixtureScenarioRepository
from backend.core.attribution import STATUS_ATTRIBUTED, STATUS_NEEDS_REVIEW, attribute

REPO_ROOT = Path(__file__).resolve().parents[1]
CASES = json.loads(
    (REPO_ROOT / "problem/tests/acceptance/cases-part1.json").read_text(encoding="utf-8")
)
BY_ID = {case["id"]: case for case in CASES["cases"]}
SCENARIOS = list(BY_ID)
FIXTURE_DIR = REPO_ROOT / "problem/fixtures/corrected"
ATTRIBUTION_CONFIG = REPO_ROOT / "config/attribution.yaml"

EXPECTED_MECHANISM = {
    "A": "connection-pool-exhaustion",
    "B": "canary-route",
    "C": "mesh-rate-limit",
    "D": "retry-amplification",
    "E": "pod-crash",
    "F": "connection-pool-exhaustion",
    "G": "connection-pool-exhaustion",
    "H": "upstream-unhealthy",
}


@pytest.fixture(scope="module")
def ctx():
    return FixtureScenarioRepository(FIXTURE_DIR), load_attribution_config(ATTRIBUTION_CONFIG)


def _run(ctx, scenario_id):
    repo, config = ctx
    fixture = repo.load(scenario_id)
    return fixture, attribute(fixture, config)


@pytest.mark.parametrize("scenario_id", SCENARIOS)
def test_acceptance_attribution_values(ctx, scenario_id):
    expected = BY_ID[scenario_id].get("attribution")
    if expected is None:
        pytest.skip(f"{scenario_id} has no expected attribution in the acceptance cases")
    _, result = _run(ctx, scenario_id)
    assert result.status == STATUS_ATTRIBUTED
    top = result.candidates[0]
    assert f"{top.object_kind}/{top.object_name}" == expected["object"]
    assert top.field == expected["field"]
    assert top.previous_value == expected["previous_value"]
    assert top.current_value == expected["current_value"]
    assert top.commit_sha == expected["change_event"]


@pytest.mark.parametrize("scenario_id", SCENARIOS)
def test_failure_mechanism_follows_the_evidence(ctx, scenario_id):
    _, result = _run(ctx, scenario_id)
    assert result.mechanism == EXPECTED_MECHANISM[scenario_id]


@pytest.mark.parametrize("scenario_id", SCENARIOS)
def test_every_attributed_cause_links_real_evidence(ctx, scenario_id):
    fixture, result = _run(ctx, scenario_id)
    if result.status != STATUS_ATTRIBUTED:
        return
    kinds = {ref.kind for ref in result.evidence}
    assert kinds == {"metric", "log", "span"}, f"{scenario_id} evidence {kinds}"
    known = {
        "metric": {m.id for m in fixture.metrics},
        "log": {str(log["id"]) for log in fixture.log_lines},
        "span": {str(span["id"]) for span in fixture.trace_spans},
    }
    for ref in result.evidence:
        assert ref.id in known[ref.kind], f"{scenario_id}: {ref.kind} {ref.id} not in fixture"


def test_scenario_a_distinguishing_metric_corrected_reading(ctx):
    """Section 17 item 2: pending_overflow counts the 503s; cx_overflow fires first."""
    _, result = _run(ctx, "A")
    metric_details = [ref.detail for ref in result.evidence if ref.kind == "metric"]
    distinguishing = [d for d in metric_details if "(leading)" not in d]
    leading = [d for d in metric_details if "(leading)" in d]
    assert any("envoy_cluster_upstream_rq_pending_overflow" in d for d in distinguishing)
    assert any("envoy_cluster_upstream_cx_overflow" in d for d in leading)


def test_scenario_a_same_commit_fields(ctx):
    _, result = _run(ctx, "A")
    top = result.candidates[0]
    assert "trafficPolicy.connectionPool.http.http1MaxPendingRequests" in top.fields_changed
    assert "trafficPolicy.connectionPool.tcp.maxConnections" in top.fields_changed


def test_scenario_a_rules_out_older_revision_and_broken_caller(ctx):
    _, result = _run(ctx, "A")
    reasons = " ".join(r.reason for r in result.ruled_out).lower()
    claims = " ".join(r.candidate.lower() for r in result.ruled_out)
    assert "older revision" in reasons
    assert "payments-api" in claims and "broken" in claims
    top = result.candidates[0]
    older = [c for c in result.candidates[1:] if c.field == top.field]
    assert older and older[0].commit_sha != top.commit_sha


def test_scenario_b_attributes_the_canary_not_the_service(ctx):
    _, result = _run(ctx, "B")
    assert result.mechanism == "canary-route"
    assert result.non_config_object and "canary" in result.non_config_object
    top = result.candidates[0]
    assert "canary" in top.object_name
    assert f"{top.object_kind}/{top.object_name}" != "DestinationRule/ledger-service"


def test_scenario_c_attributes_the_limiter_object(ctx):
    fixture, result = _run(ctx, "C")
    assert result.status == STATUS_ATTRIBUTED
    assert result.candidates[0].object_kind == "EnvoyFilter"
    # The EnvoyFilter's object name must come from the revision, not guessed.
    assert result.candidates[0].object_name == "gateway-local-ratelimit"


def test_scenario_e_names_the_pod_not_the_service(ctx):
    fixture, result = _run(ctx, "E")
    pod = next(
        (span["attributes"]["k8s.pod.name"] for span in fixture.trace_spans
         if (span.get("attributes") or {}).get("k8s.pod.name")),
        None,
    )
    assert result.status == STATUS_ATTRIBUTED
    assert pod is not None and result.non_config_object == pod
    assert result.non_config_object != "payments-api"
    assert "workload instance" in result.non_config_cause
    assert any("deployment" in r.candidate.lower() for r in result.ruled_out)


def test_scenario_f_flags_the_emergency_change(ctx):
    _, result = _run(ctx, "F")
    top = result.candidates[0]
    assert top.is_emergency is True
    assert top.message.startswith(BY_ID["F"]["change"]["commit_message_prefix"])


def test_scenario_h_declines_with_missing_evidence(ctx):
    _, result = _run(ctx, "H")
    assert result.status == STATUS_NEEDS_REVIEW
    assert result.candidates == ()
    assert "candidate config change" in result.missing_evidence


def test_no_config_change_returns_needs_review(ctx):
    """Without a supporting revision the answer is review, never a nearest guess."""
    repo, config = ctx
    fixture = repo.load("A")
    stripped = replace(fixture, config_revisions=())
    result = attribute(stripped, config)
    assert result.status == STATUS_NEEDS_REVIEW
    assert result.candidates == ()
    assert "candidate config change" in result.missing_evidence


def test_cli_prints_attribution(capsys):
    assert cli.main(["A"]) == 0
    out = capsys.readouterr().out
    assert "Attribution (R2)" in out
    assert "upstream_rq_pending_overflow" in out
    assert "same commit also changed" in out
    assert "ruled out" in out
