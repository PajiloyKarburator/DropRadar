"""Модели риска и поиск сетей."""

from dropradar.models.base import RiskModel
from dropradar.models.lgbm import LGBMModel
from dropradar.models.rules import RulesModel


def make_model(cfg: dict) -> RiskModel:
    """Создаёт активную модель из config.yaml (model.active)."""
    name = cfg["model"]["active"]
    if name == "lgbm":
        return LGBMModel(**cfg["model"].get("lgbm", {}))
    if name == "rules":
        return RulesModel()
    raise ValueError(f"Неизвестная модель: {name}")


__all__ = ["RiskModel", "LGBMModel", "RulesModel", "make_model"]
