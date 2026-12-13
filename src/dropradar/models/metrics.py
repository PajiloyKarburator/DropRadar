"""Метрики качества: PR-AUC, точность и полнота при пороге и при фиксированном числе алертов,
доля пойманных сетей. Плюс понятные банкиру формулировки."""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score


def threshold_curve(risk: np.ndarray, y: np.ndarray, network: np.ndarray, steps: int = 101) -> list[dict]:
    """Метрики при каждом пороге 0..100."""
    nets = network[network >= 0]
    total_nets = len(np.unique(nets))
    out = []
    for thr in np.linspace(0, 1, steps):
        flag = risk >= thr
        tp = int((flag & (y == 1)).sum())
        fp = int((flag & (y == 0)).sum())
        caught = len(np.unique(network[flag & (network >= 0)]))
        out.append(dict(
            threshold=round(float(thr) * 100),
            alerts=int(flag.sum()), tp=tp, fp=fp, fn=int(((~flag) & (y == 1)).sum()),
            precision=tp / max(1, tp + fp), recall=tp / max(1, int(y.sum())),
            networks_caught=caught, networks_total=total_nets,
        ))
    return out


def at_k(risk: np.ndarray, y: np.ndarray, k: int) -> dict:
    order = np.argsort(-risk)[:k]
    tp = int(y[order].sum())
    return dict(k=k, precision=tp / max(1, min(k, len(y))), recall=tp / max(1, int(y.sum())))


def summary(risk: np.ndarray, y: np.ndarray, network: np.ndarray, threshold: float = 0.5,
            ks: tuple[int, ...] = (50, 100)) -> dict:
    """Сводка метрик для отчёта."""
    flag = risk >= threshold
    tp = int((flag & (y == 1)).sum())
    nets = network[network >= 0]
    res = dict(
        n=int(len(y)), positives=int(y.sum()),
        pr_auc=float(average_precision_score(y, risk)) if y.sum() else None,
        roc_auc=float(roc_auc_score(y, risk)) if 0 < y.sum() < len(y) else None,
        threshold=threshold,
        precision=tp / max(1, int(flag.sum())), recall=tp / max(1, int(y.sum())),
        alerts=int(flag.sum()),
        networks_total=int(len(np.unique(nets))),
        networks_caught=int(len(np.unique(network[flag & (network >= 0)]))),
        at_k=[at_k(risk, y, k) for k in ks],
    )
    return res


def plain_words(s: dict) -> list[str]:
    """Перевод метрик на язык банкира."""
    out = []
    if s["alerts"]:
        out.append(f"Из 100 проверок примерно {round(100 * s['precision'])} попадают в настоящих дропов.")
    out.append(f"Найдено {round(100 * s['recall'])} % дропов.")
    if s["networks_total"]:
        out.append(f"Хотя бы один участник обнаружен в {round(100 * s['networks_caught'] / s['networks_total'])} % "
                   f"дропперских сетей ({s['networks_caught']} из {s['networks_total']}).")
    return out


def eval_frame(snap, risk: np.ndarray, rules_risk: np.ndarray) -> pd.DataFrame:
    return pd.DataFrame(dict(account_id=snap.X.index, risk=risk, rules_risk=rules_risk,
                             y=snap.y.to_numpy(), network=snap.network.to_numpy()))
