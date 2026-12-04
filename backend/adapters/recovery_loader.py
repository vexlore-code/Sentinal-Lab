"""YAML policy adapter."""

from pathlib import Path
import yaml
from backend.core.recovery_config import RecoveryConfig


def load_recovery_config(path="config/agent.yaml"):
    return RecoveryConfig.from_mapping(yaml.safe_load(Path(path).read_text()))
