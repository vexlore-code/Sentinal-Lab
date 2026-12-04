"""Config adapter: reads config/slo.yaml into core dataclasses."""

from __future__ import annotations

from pathlib import Path

import yaml

from backend.core.config import SLOConfig

DEFAULT_CONFIG_PATH = Path("config/slo.yaml")


def load_slo_config(path: str | Path = DEFAULT_CONFIG_PATH) -> SLOConfig:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    return SLOConfig.from_mapping(data or {})
