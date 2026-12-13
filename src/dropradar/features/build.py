"""Сборка признаков «на момент времени» (срез): признаки считаются только по прошлому
относительно момента оценки, метки — по окну после начала периода меток."""

from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np
import pandas as pd

from dropradar.features.behavioral import DAY, behavioral_features, build_events, to_seconds
from dropradar.features.graph import graph_features

# Признаки, которые идут в модель
FEATURES = [
    "in_cnt", "out_cnt", "in_sum", "out_sum", "in_avg", "out_avg", "in_uniq", "out_uniq",
    "new_in_share", "new_out_share", "transit_ratio", "p2p_transit", "p2p_in_share",
    "merchant_out_share", "salary_in_share",
    "hold_median_min", "hold_min_min", "out_within_10m", "out_within_1h", "out_within_24h",
    "max_in_1h", "max_new_in_1h", "max_out_1h", "max_in_24h", "max_new_in_24h", "max_out_24h",
    "max_in_7d", "max_new_in_7d", "max_out_7d",
    "night_share", "weekend_share", "max_gap_days", "after_gap_7d", "active_days", "life_days",
    "round_in_share", "account_age_days",
    "g_in_deg", "g_out_deg", "g_pagerank", "g_susp_nbrs", "g_susp_nbr_share",
    "g_chain_in", "g_chain_out", "g_clustering", "g_comm_size", "g_comm_susp_share",
]


@dataclass
class Snapshot:
    """Срез: признаки по счетам, метки и вспомогательные данные."""

    X: pd.DataFrame          # признаки (index = account_id)
    y: pd.Series             # 1 — дроп, активный в окне меток
    network: pd.Series       # номер сети (-1, если нет)
    community: pd.Series     # сообщество Louvain
    t_start: pd.Timestamp
    t_label: pd.Timestamp
    t_end: pd.Timestamp


def make_snapshot(tx: pd.DataFrame, accounts: pd.DataFrame, t_end: pd.Timestamp, lookback_days: float,
                  label_days: float, heavy: bool | str = "auto", heavy_max_nodes: int = 200_000,
                  verbose: bool = False, exclude_known: bool = False) -> Snapshot:
    """Срез на момент t_end.

    Признаки — по переводам в (t_end - lookback, t_end]; оцениваются клиенты (kind == client),
    у которых были операции в окне меток (t_end - label_days, t_end].
    """
    t0 = time.time()
    t_end = pd.Timestamp(t_end)
    t_start = t_end - pd.Timedelta(days=lookback_days)
    t_label = t_end - pd.Timedelta(days=label_days)
    w = tx[(tx["timestamp"] > t_start) & (tx["timestamp"] <= t_end)]

    kinds = accounts.set_index("account_id")["kind"]
    ev = build_events(w, kinds)
    ev["account_kind"] = ev["account"].map(kinds).fillna("external")
    s_start, s_end = int(to_seconds(pd.Series([t_start]))[0]), int(to_seconds(pd.Series([t_end]))[0])
    beh = behavioral_features(ev, s_start, s_end)
    if verbose:
        print(f"  поведенческие признаки: {len(beh):,} счетов, {time.time() - t0:.1f} с")

    if heavy == "auto":
        heavy = beh.shape[0] <= heavy_max_nodes
    gf = graph_features(ev, beh, heavy=bool(heavy))
    if verbose:
        print(f"  графовые признаки: {time.time() - t0:.1f} с")
    X = beh.join(gf)

    acc = accounts.set_index("account_id")
    opened = pd.to_datetime(acc["opened"]).reindex(X.index)
    X["account_age_days"] = (t_end - opened).dt.total_seconds() / DAY

    # Популяция: клиенты нашего банка с операциями в окне меток
    active = pd.unique(np.concatenate([
        w.loc[w["timestamp"] > t_label, "from_account"].to_numpy(),
        w.loc[w["timestamp"] > t_label, "to_account"].to_numpy(),
    ]))
    clients = set(acc.index[acc["kind"] == "client"])
    active = set(active)
    pop = [a for a in X.index if a in clients and a in active]
    X = X.loc[pop]

    # Метки: дроп, участвовавший в отмывании в окне меток
    lw = w[(w["timestamp"] > t_label) & (w["is_laundering"] == 1)]
    involved = set(lw["from_account"]) | set(lw["to_account"])
    is_drop = acc["is_drop"].reindex(X.index).fillna(False).astype(bool)
    y = pd.Series([a in involved for a in X.index], index=X.index) & is_drop
    if exclude_known:
        # Дропы, «засветившиеся» до окна меток и не активные в нём, банку уже известны —
        # из оценки их убираем, иначе они выглядят как ложные тревоги
        before = w[(w["timestamp"] <= t_label) & (w["is_laundering"] == 1)]
        known = (set(before["from_account"]) | set(before["to_account"])) - involved
        keep = ~(X.index.isin(list(known)) & is_drop.to_numpy())
        X, y, is_drop = X[keep], y[keep], is_drop[keep]
    network = acc["network_id"].reindex(X.index).fillna(-1).astype(int).where(y, -1)
    community = X.pop("community")
    for f in FEATURES:
        if f not in X:
            X[f] = np.nan
    if verbose:
        print(f"  срез {t_start:%Y-%m-%d}…{t_end:%Y-%m-%d}: {len(X):,} счетов, дропов {int(y.sum())}, "
              f"{time.time() - t0:.1f} с")
    return Snapshot(X=X[FEATURES].astype(float), y=y.astype(int), network=network, community=community,
                    t_start=t_start, t_label=t_label, t_end=t_end)


def time_split(tx: pd.DataFrame, train_fraction: float) -> dict:
    """Параметры двух срезов: обучение (ранний период) и проверка (поздний)."""
    t_min, t_max = tx["timestamp"].min(), tx["timestamp"].max()
    span = (t_max - t_min).total_seconds() / DAY
    t1 = t_min + pd.Timedelta(days=span * train_fraction)
    lookback = span * train_fraction
    return dict(
        train=dict(t_end=t1, lookback_days=lookback + 1e-6, label_days=lookback + 1e-6),
        test=dict(t_end=t_max, lookback_days=lookback, label_days=span * (1 - train_fraction),
                  exclude_known=True),
    )
