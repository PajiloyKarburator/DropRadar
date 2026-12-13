"""Загрузка config.yaml и пути проекта."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


@lru_cache(maxsize=1)
def load_config() -> dict:
    """Читает config.yaml из корня репозитория."""
    with open(ROOT / "config.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def path(key: str) -> Path:
    """Абсолютный путь из секции paths конфига."""
    p = ROOT / load_config()["paths"][key]
    return p
