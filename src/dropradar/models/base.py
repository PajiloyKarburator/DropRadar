"""Общий интерфейс моделей риска. Любая модель (правила, LightGBM, в будущем — графовая
нейросеть) реализует fit / predict_risk / explain, активная выбирается в config.yaml."""

from __future__ import annotations

import pickle
from abc import ABC, abstractmethod
from pathlib import Path

import numpy as np
import pandas as pd


class RiskModel(ABC):
    """Базовый класс модели риска."""

    name: str = "base"
    title: str = "Модель"

    @abstractmethod
    def fit(self, X: pd.DataFrame, y: pd.Series) -> RiskModel:
        """Обучение на признаках X и метках y (1 — дроп)."""

    @abstractmethod
    def predict_risk(self, X: pd.DataFrame) -> np.ndarray:
        """Риск от 0 до 1 для каждого счёта."""

    @abstractmethod
    def explain(self, X: pd.DataFrame) -> pd.DataFrame:
        """Вклад каждого признака в риск (та же форма, что X). Положительный — повышает риск."""

    def save(self, path: str | Path) -> None:
        with open(path, "wb") as f:
            pickle.dump(self, f)

    @staticmethod
    def load(path: str | Path) -> RiskModel:
        with open(path, "rb") as f:
            return pickle.load(f)
