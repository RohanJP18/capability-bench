from pathlib import Path

import yaml

from .schemas import ExperimentConfig


def load_config(path: Path) -> ExperimentConfig:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("Expected a YAML mapping")
    for key in ("cycles", "anchor", "scenarios"):
        if isinstance(raw.get(key), list):
            raw[key] = tuple(raw[key])
    return ExperimentConfig.model_validate(raw)
