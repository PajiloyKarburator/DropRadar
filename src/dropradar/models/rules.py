"""Правила-эталон: несколько порогов, которые придумал бы аналитик без машинного обучения."""

from __future__ import annotations

import numpy as np
import pandas as pd

from dropradar.models.base import RiskModel

# (признак, условие, порог, описание)
RULES = [
    ("p2p_transit", ">", 0.9, "почти всё полученное переведено дальше"),
    ("hold_median_min", "<", 60, "деньги держатся на счёте меньше часа"),
    ("max_new_in_24h", ">=", 5, "за сутки 5+ переводов от незнакомых"),
    ("out_within_1h", ">", 0.7, "больше 70 % денег выведено в течение часа"),
]


class RulesModel(RiskModel):
    """Риск = доля сработавших правил. Обучения нет."""

    name = "rules"
    title = "Правила-эталон"

    def fit(self, X, y):
        return self

    def _hits(self, X: pd.DataFrame) -> pd.DataFrame:
        hits = {}
        for f, op, thr, _ in RULES:
            v = X[f]
            hits[f] = (v > thr) if op == ">" else (v < thr) if op == "<" else (v >= thr)
        return pd.DataFrame(hits).fillna(False).astype(float)

    def predict_risk(self, X):
        h = self._hits(X)
        # небольшой «тай-брейк», чтобы ранжирование внутри одинакового числа правил было осмысленным
        tie = X["p2p_transit"].fillna(0).clip(0, 1) * 0.01
        return np.clip(h.mean(axis=1).to_numpy() * 0.99 + tie.to_numpy(), 0, 1)

    def explain(self, X):
        h = self._hits(X) / len(RULES)
        out = pd.DataFrame(0.0, index=X.index, columns=X.columns)
        out[h.columns] = h
        return out
