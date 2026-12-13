"""Поведенческие признаки счёта. Всё считается векторно, чтобы работать и на IBM AML (миллионы строк).

Основа — таблица «событий»: каждый перевод даёт событие «исходящий» у отправителя
и «входящий» у получателя.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

MIN = 60
HOUR = 3600
DAY = 86400


def to_seconds(ts: pd.Series) -> np.ndarray:
    """Метки времени в секунды Unix (независимо от единиц datetime64)."""
    arr = pd.to_datetime(ts).to_numpy()
    return arr.astype("datetime64[s]").astype(np.int64)


def build_events(tx: pd.DataFrame, kinds: pd.Series | None = None) -> pd.DataFrame:
    """Таблица событий, отсортированная по (счёт, время).

    Колонки: account, cp (контрагент), t (секунды), amount, is_in, tx_id, cp_kind, new_pair.
    """
    t = to_seconds(tx["timestamp"])
    n = len(tx)
    ev = pd.DataFrame({
        "account": np.concatenate([tx["from_account"].to_numpy(), tx["to_account"].to_numpy()]),
        "cp": np.concatenate([tx["to_account"].to_numpy(), tx["from_account"].to_numpy()]),
        "t": np.concatenate([t, t]),
        "amount": np.concatenate([tx["amount"].to_numpy(), tx["amount"].to_numpy()]).astype(float),
        "is_in": np.concatenate([np.zeros(n, bool), np.ones(n, bool)]),
        "tx_id": np.concatenate([tx["tx_id"].to_numpy(), tx["tx_id"].to_numpy()]),
    })
    ev = ev[ev["account"] != ev["cp"]]
    ev = ev.sort_values(["account", "t", "is_in"], ascending=[True, True, False], kind="mergesort")
    ev = ev.reset_index(drop=True)
    if kinds is not None:
        ev["cp_kind"] = ev["cp"].map(kinds).fillna("external").astype("category")
    else:
        ev["cp_kind"] = pd.Categorical(["external"] * len(ev))
    # Первый контакт пары (в любом направлении) в окне — «незнакомый» контрагент
    codes, _ = pd.factorize(np.concatenate([ev["account"].to_numpy(), ev["cp"].to_numpy()]))
    a, c = codes[: len(ev)].astype(np.int64), codes[len(ev):].astype(np.int64)
    pair = np.minimum(a, c) * (codes.max() + 1) + np.maximum(a, c)
    first_t = ev.groupby(pair)["t"].transform("min").to_numpy()
    ev["new_pair"] = ev["t"].to_numpy() == first_t
    ev["acc_code"] = pd.factorize(ev["account"])[0]
    return ev


def _window_max(acc_code: np.ndarray, t: np.ndarray, mask: np.ndarray, window: int) -> pd.Series:
    """Максимальное число событий (из mask) у счёта в любом скользящем окне длиной window секунд."""
    idx = np.flatnonzero(mask)
    if len(idx) == 0:
        return pd.Series(dtype=float)
    a, tt = acc_code[idx], t[idx]
    big = np.int64(tt.max() - tt.min() + 10 * window + 1)
    key = a.astype(np.int64) * big + (tt - tt.min())
    order = np.argsort(key, kind="mergesort")
    key = key[order]
    left = np.searchsorted(key, key - window + 1, side="left")
    cnt = np.arange(len(key)) - left + 1
    return pd.Series(cnt).groupby(a[order]).max()


def behavioral_features(ev: pd.DataFrame, t_start: int, t_end: int) -> pd.DataFrame:
    """Признаки по каждому счёту, у которого есть события в ev."""
    g_all = ev.groupby("acc_code", sort=True)
    accounts = g_all["account"].first()
    out = pd.DataFrame(index=accounts.index)
    is_in = ev["is_in"].to_numpy()
    amt = ev["amount"].to_numpy()
    t = ev["t"].to_numpy()
    code = ev["acc_code"].to_numpy()
    cp_kind = ev["cp_kind"].astype(str).to_numpy()
    p2p = np.isin(cp_kind, ["client", "external"])

    inc, outg = is_in, ~is_in
    out["in_cnt"] = pd.Series(inc.astype(int)).groupby(code).sum()
    out["out_cnt"] = pd.Series(outg.astype(int)).groupby(code).sum()
    out["in_sum"] = pd.Series(np.where(inc, amt, 0)).groupby(code).sum()
    out["out_sum"] = pd.Series(np.where(outg, amt, 0)).groupby(code).sum()
    out["in_avg"] = out["in_sum"] / out["in_cnt"].replace(0, np.nan)
    out["out_avg"] = out["out_sum"] / out["out_cnt"].replace(0, np.nan)
    out["in_uniq"] = ev["cp"].where(inc).groupby(code).nunique()
    out["out_uniq"] = ev["cp"].where(outg).groupby(code).nunique()

    new = ev["new_pair"].to_numpy()
    out["new_in_share"] = pd.Series(np.where(inc, new, np.nan)).groupby(code).mean()
    out["new_out_share"] = pd.Series(np.where(outg, new, np.nan)).groupby(code).mean()

    # Транзитность: сколько вышло относительно вошедшего (всего и только по переводам людям)
    out["transit_ratio"] = (out["out_sum"] / out["in_sum"].replace(0, np.nan)).clip(upper=3)
    p2p_in = pd.Series(np.where(inc & p2p, amt, 0)).groupby(code).sum()
    p2p_out = pd.Series(np.where(outg & p2p, amt, 0)).groupby(code).sum()
    out["p2p_transit"] = (p2p_out / p2p_in.replace(0, np.nan)).clip(upper=3)
    out["p2p_in_share"] = p2p_in / out["in_sum"].replace(0, np.nan)
    out["merchant_out_share"] = pd.Series(np.where(outg, cp_kind == "merchant", np.nan)).groupby(code).mean()
    out["salary_in_share"] = pd.Series(np.where(inc, cp_kind == "employer", np.nan)).groupby(code).mean()

    # Время удержания: для исходящего — сколько прошло с последнего входящего
    last_in_t = pd.Series(np.where(inc, t, np.nan)).groupby(code).ffill().to_numpy()
    lag = np.where(outg, t - last_in_t, np.nan)
    lag_s = pd.Series(lag)
    out["hold_median_min"] = lag_s.groupby(code).median() / MIN
    out["hold_min_min"] = lag_s.groupby(code).min() / MIN
    for name, w in [("10m", 10 * MIN), ("1h", HOUR), ("24h", DAY)]:
        fast_out = pd.Series(np.where(outg & (lag <= w), amt, 0)).groupby(code).sum()
        out[f"out_within_{name}"] = (fast_out / out["in_sum"].replace(0, np.nan)).clip(upper=1)
    # Для входящего — сколько прошло до ближайшего исходящего
    next_out_t = pd.Series(np.where(outg, t, np.nan)).groupby(code).bfill().to_numpy()
    in_wait = np.where(inc, next_out_t - t, np.nan)
    ev["_in_wait"] = in_wait
    ev["_out_lag"] = lag

    # Скользящие окна: максимум входящих (всего и от незнакомых) за 1 ч, 24 ч, 7 дней
    for name, w in [("1h", HOUR), ("24h", DAY), ("7d", 7 * DAY)]:
        out[f"max_in_{name}"] = _window_max(code, t, inc, w)
        out[f"max_new_in_{name}"] = _window_max(code, t, inc & new, w)
        out[f"max_out_{name}"] = _window_max(code, t, outg, w)

    # Ночная активность (00–06) и выходные
    sec_of_day = (t + 3 * HOUR) % DAY  # московское время
    dow = ((t + 3 * HOUR) // DAY + 3) % 7  # 1970-01-01 — четверг; 5,6 — сб, вс
    out["night_share"] = pd.Series(sec_of_day < 6 * HOUR).groupby(code).mean()
    out["weekend_share"] = pd.Series(dow >= 5).groupby(code).mean()

    # Пробуждение после простоя: самый длинный перерыв и активность в 7 дней после него
    first_t = pd.Series(t).groupby(code).transform("min").to_numpy()
    prev_t = pd.Series(t).groupby(code).shift(1).to_numpy()
    prev_t = np.where(np.isnan(prev_t), t_start, prev_t)  # перерыв от начала окна тоже считается
    gap = t - prev_t
    gap_s = pd.Series(gap)
    out["max_gap_days"] = gap_s.groupby(code).max() / DAY
    idx = gap_s.groupby(code).idxmax().to_numpy()
    wake_t = t[idx]
    wake_code = code[idx]
    key_big = np.int64(t.max() - t.min() + 20 * DAY)
    key = code.astype(np.int64) * key_big + (t - t.min())
    wk = wake_code.astype(np.int64) * key_big + (wake_t - t.min())
    after = np.searchsorted(key, wk + 7 * DAY, side="right") - np.searchsorted(key, wk, side="left")
    out["after_gap_7d"] = pd.Series(after, index=wake_code)
    out["active_days"] = pd.Series(t // DAY).groupby(code).nunique()
    out["life_days"] = (t_end - pd.Series(first_t).groupby(code).min()) / DAY

    # Доля «круглых» входящих сумм
    out["round_in_share"] = pd.Series(np.where(inc, (amt % 1000) == 0, np.nan)).groupby(code).mean()

    out = out.fillna({c: 0 for c in out.columns if c.startswith(("max_", "in_", "out_cnt", "out_sum"))})
    out.index = accounts.values
    out.index.name = "account_id"
    return out
