"""Config adapter: reads config/attribution.yaml into core dataclasses."""

from __future__ import annotations

from pathlib import Path

import yaml

from backend.core.attribution import AttributionConfig, Attribution, Candidate, EvidenceRef, RuledOut


def stored_attribution(raw):
    return Attribution(**{
        **raw,
        "candidates": tuple(Candidate(**value) for value in raw["candidates"]),
        "evidence": tuple(EvidenceRef(**value) for value in raw["evidence"]),
        "ruled_out": tuple(RuledOut(**value) for value in raw["ruled_out"]),
    })

DEFAULT_ATTRIBUTION_PATH = Path("config/attribution.yaml")


def load_attribution_config(path: str | Path = DEFAULT_ATTRIBUTION_PATH) -> AttributionConfig:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    return AttributionConfig.from_mapping(data or {})
