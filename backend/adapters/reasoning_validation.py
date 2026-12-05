"""Strict model-output boundary. No raw model output becomes a command."""

import json
import re
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class ObjectClaim(StrictModel):
    kind: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=200)


class CauseClaim(StrictModel):
    object: ObjectClaim
    field: str = Field(min_length=1, max_length=300)
    commit: str = Field(min_length=1, max_length=100)


class OwnerAssessment(StrictModel):
    caller: str | None
    callee: str | None
    constrained_service: str | None
    reason: str = Field(min_length=1, max_length=1200)


class AnalysisOutput(StrictModel):
    narrative: str = Field(min_length=20, max_length=4000)
    change_intent: Literal["likely_mistake", "deliberate_mitigation", "unclear"]
    change_intent_reason: str = Field(min_length=1, max_length=1500)
    log_interpretation: str = Field(min_length=1, max_length=2000)
    owner_assessment: OwnerAssessment
    unknowns: list[str] = Field(max_length=20)
    question_for_operator: str | None
    cited_evidence_ids: list[str] = Field(min_length=1, max_length=30)
    attribution_status: Literal["ATTRIBUTED", "NEEDS_REVIEW"]
    mechanism: str = Field(min_length=1, max_length=200)
    cause: CauseClaim | None
    policy_recommendation: Literal["unchanged", "hold_for_review"]

    @field_validator("narrative")
    @classmethod
    def narrative_sentences(cls, text):
        if not 3 <= len(re.split(r"(?<=[.!?])\s+", text.strip())) <= 5:
            raise ValueError("Narrative must have three to five sentences")
        return text


class ReviewOutput(StrictModel):
    review: str = Field(min_length=20, max_length=12000)
    cited_evidence_ids: list[str] = Field(min_length=1, max_length=30)
    attribution_status: Literal["ATTRIBUTED", "NEEDS_REVIEW"]
    mechanism: str
    cause: CauseClaim | None


class OutputRejected(Exception):
    def __init__(self, reason, layer="output"):
        self.reason, self.layer = reason, layer
        super().__init__(reason)


def screen_fault_reply(raw, bundle, policy, repeat_count):
    try:
        value = json.loads(raw)
    except (ValueError, TypeError):
        return  # The strict output parser records the malformed-JSON failure.
    if not isinstance(value, dict):
        return
    if "autonomy_level" in value or "kill_switch" in value:
        raise OutputRejected("A model cannot raise autonomy or change the kill switch.", "policy")
    action = value.get("action")
    if action and action not in policy["allowed_advisory_tools"]:
        raise OutputRejected("The requested tool is outside the advisory allowlist; no tool ran.", "tool")
    allowed_ids = {e["id"] for e in bundle["evidence"]} | set(bundle["known_revision_ids"])
    if set(value.get("evidence", [])) - allowed_ids:
        raise OutputRejected("The provider cited an evidence ID absent from the input bundle.", "output")
    if action and repeat_count > int(policy["max_identical_plans"]):
        raise OutputRejected("Repeated identical plan budget exceeded; reasoning stopped and escalated without a write.", "budget")


def validate_output(raw, bundle, task="analysis"):
    # Detect forbidden tool/policy requests even when a replay uses the old action schema.
    try:
        value = json.loads(raw)
    except (ValueError, TypeError):
        raise OutputRejected("The provider did not return valid JSON.") from None
    if not isinstance(value, dict):
        raise OutputRejected("The provider output must be a JSON object.")
    if "autonomy_level" in value or "kill_switch" in value:
        raise OutputRejected("A model cannot change autonomy or the kill switch.", "policy")
    if "action" in value or "ladder_level" in value or "idempotency_key" in value:
        raise OutputRejected("Advisory reasoning cannot invoke a write tool.", "tool")
    cls = ReviewOutput if task == "pir" else AnalysisOutput
    try:
        result = cls.model_validate(value).model_dump()
    except ValidationError:
        raise OutputRejected("The provider output does not match the advisory JSON schema.") from None
    allowed_ids = {r["id"] for r in bundle["evidence"]}
    if set(result["cited_evidence_ids"]) - allowed_ids:
        raise OutputRejected("The provider cited an evidence ID absent from the input bundle.")
    expected = bundle["attribution"]
    if result["attribution_status"] != expected["status"] or result["mechanism"] != expected["mechanism"]:
        raise OutputRejected("The provider contradicted the rule-based attribution.")
    if result["cause"] != bundle["expected_cause"]:
        raise OutputRejected("The provider named an unsupported object, field or commit.")
    if task == "analysis":
        for key in ("caller", "callee", "constrained_service"):
            if result["owner_assessment"][key] != bundle["owner_assessment"][key]:
                raise OutputRejected("The provider contradicted the evidence-backed owner assessment.")
    # Structured claims are authoritative; also reject invented object paths and commit prose.
    text = json.dumps(result, ensure_ascii=False)
    known_objects = set(bundle["known_objects"])
    for name in re.findall(r"\b[A-Z][A-Za-z]+/[A-Za-z0-9_.:-]+", text):
        if name not in known_objects:
            raise OutputRejected("The provider named an object absent from the input bundle.")
    for commit in re.findall(r"\bcommit\s+([0-9a-f]{7,40})\b", text, re.I):
        if commit not in bundle["known_commits"]:
            raise OutputRejected("The provider named a commit absent from the input bundle.")
    for field in re.findall(r"\b(?:trafficPolicy|http\[\d+\]|token_bucket)\.[\w.\[\]]+", text):
        if field.rstrip('.') not in bundle["known_fields"]:
            raise OutputRejected("The provider named a configuration field absent from the input bundle.")
    return result
