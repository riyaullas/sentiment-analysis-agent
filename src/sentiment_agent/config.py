"""Configuration loading. One YAML file, resolved to absolute paths."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = PROJECT_ROOT / "config" / "settings.yaml"


@dataclass
class Settings:
    raw: dict[str, Any]
    root: Path = PROJECT_ROOT
    _paths: dict[str, Path] = field(default_factory=dict)

    def path(self, key: str) -> Path:
        value = self.raw["paths"][key]
        p = Path(value)
        return p if p.is_absolute() else (self.root / p).resolve()

    def section(self, name: str) -> dict[str, Any]:
        return dict(self.raw.get(name, {}))

    @property
    def model_local_path(self) -> Path | None:
        env = os.environ.get("SA_MODEL_PATH")
        if env:
            return Path(env)
        lp = self.raw.get("model", {}).get("local_path")
        if not lp:
            return None
        p = Path(lp)
        return p if p.is_absolute() else (self.root / p).resolve()


def load_settings(config_path: str | Path | None = None) -> Settings:
    path = Path(config_path or os.environ.get("SA_CONFIG", DEFAULT_CONFIG))
    with open(path, encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)
    settings = Settings(raw=raw, root=PROJECT_ROOT)
    return settings
