"""LightGBM на поведенческих и графовых признаках. Объяснения — SHAP-значения,
которые LightGBM считает сам (TreeSHAP, pred_contrib=True), без отдельной библиотеки shap."""

from __future__ import annotations

import lightgbm as lgb
import numpy as np
import pandas as pd

from dropradar.models.base import RiskModel


class LGBMModel(RiskModel):
    name = "lgbm"
    title = "Градиентный бустинг (LightGBM)"

    def __init__(self, **params):
        defaults = dict(n_estimators=300, learning_rate=0.05, num_leaves=15, min_child_samples=10,
                        subsample=0.8, subsample_freq=1, colsample_bytree=0.8, reg_lambda=1.0)
        defaults.update(params)
        self.params = defaults
        self.model: lgb.LGBMClassifier | None = None
        self.features: list[str] = []

    def fit(self, X, y):
        self.features = list(X.columns)
        # Без перевзвешивания классов: так риск ближе к настоящей вероятности
        self.model = lgb.LGBMClassifier(objective="binary", random_state=42, verbose=-1, **self.params)
        self.model.fit(X[self.features], y)
        return self

    def predict_risk(self, X):
        return self.model.predict_proba(X[self.features])[:, 1]

    def explain(self, X):
        contrib = self.model.predict(X[self.features], pred_contrib=True)
        return pd.DataFrame(np.asarray(contrib)[:, :-1], index=X.index, columns=self.features)

    def importance(self) -> pd.Series:
        imp = self.model.booster_.feature_importance(importance_type="gain")
        return pd.Series(imp, index=self.features).sort_values(ascending=False)
