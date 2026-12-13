"""Загрузка датасета IBM Transactions for Anti Money Laundering (Kaggle) и приведение к единой схеме.

Файлы (например, HI-Small_Trans.csv и HI-Small_Patterns.txt) скачиваются вручную в data/raw/:
https://www.kaggle.com/datasets/ealtman2019/ibm-transactions-for-anti-money-laundering-aml
"""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pandas as pd

from dropradar.schema import ACCOUNT_COLUMNS, TX_COLUMNS

# Приблизительные курсы к доллару США — нужны только чтобы суммы были сопоставимы
USD_RATES = {
    "US Dollar": 1.0, "Euro": 1.08, "UK Pound": 1.27, "Swiss Franc": 1.12, "Canadian Dollar": 0.74,
    "Australian Dollar": 0.66, "Yuan": 0.14, "Yen": 0.0068, "Rupee": 0.012, "Ruble": 0.011,
    "Shekel": 0.27, "Mexican Peso": 0.058, "Brazil Real": 0.2, "Saudi Riyal": 0.27, "Bitcoin": 30000.0,
}

IBM_COLUMNS = ["Timestamp", "From Bank", "Account", "To Bank", "Account.1", "Amount Received",
               "Receiving Currency", "Amount Paid", "Payment Currency", "Payment Format", "Is Laundering"]


def parse_patterns(path: str | Path) -> pd.DataFrame:
    """Файл *_Patterns.txt: блоки «BEGIN LAUNDERING ATTEMPT - <ТИП> … END». Возвращает
    (from_account, to_account, timestamp, network_id, pattern) для каждой операции схемы."""
    rows, net, pattern = [], 0, ""
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line.startswith("BEGIN LAUNDERING ATTEMPT"):
                net += 1
                m = re.search(r"-\s*([A-Z\-]+)", line)
                pattern = m.group(1).lower() if m else "unknown"
            elif line.startswith("END") or not line:
                continue
            else:
                p = line.split(",")
                if len(p) >= 5:
                    rows.append((f"{p[1]}_{p[2]}", f"{p[3]}_{p[4]}", p[0], net, pattern))
    df = pd.DataFrame(rows, columns=["from_account", "to_account", "timestamp", "network_id", "pattern"])
    df["timestamp"] = pd.to_datetime(df["timestamp"], format="%Y/%m/%d %H:%M")
    return df


def trim_tail(tx: pd.DataFrame, min_share: float = 0.2, verbose: bool = True) -> pd.DataFrame:
    """Отрезает «хвост» датасета, где остались только операции отмывания.

    В IBM AML обычные переводы заканчиваются примерно через 10 дней, а цепочки отмывания
    тянутся ещё около недели. Если оставить хвост, в проверочный период попадут одни дропы,
    и метрики потеряют смысл (точность 100 % при пустом множестве честных клиентов).
    Оставляем дни, где обычных переводов не меньше min_share от медианного дня.
    """
    legit = tx.loc[tx["is_laundering"] == 0, "timestamp"]
    if legit.empty:
        return tx
    per_day = legit.dt.floor("D").value_counts().sort_index()
    good = per_day[per_day >= per_day.median() * min_share]
    last_day = good.index.max()
    t_cut = last_day + pd.Timedelta(days=1)  # оставляем последний «живой» день целиком
    out = tx[tx["timestamp"] < t_cut]
    if verbose and len(out) < len(tx):
        dropped = tx[tx["timestamp"] >= t_cut]
        print(f"Отрезан хвост с {t_cut:%Y-%m-%d}: {len(dropped):,} переводов, "
              f"из них отмывание {int(dropped['is_laundering'].sum()):,}")
    return out.reset_index(drop=True)


def load_ibm(csv_path: str | Path, patterns_path: str | Path | None = None, max_rows: int | None = None,
             verbose: bool = True) -> tuple[pd.DataFrame, pd.DataFrame]:
    """CSV IBM AML → (транзакции, счета) в единой схеме."""
    raw = pd.read_csv(csv_path, nrows=max_rows, dtype={"From Bank": str, "To Bank": str,
                                                       "Account": str, "Account.1": str})
    raw.columns = IBM_COLUMNS[: len(raw.columns)]
    tx = pd.DataFrame({
        "tx_id": np.arange(1, len(raw) + 1),
        "timestamp": pd.to_datetime(raw["Timestamp"], format="%Y/%m/%d %H:%M"),
        "from_account": raw["From Bank"] + "_" + raw["Account"],
        "to_account": raw["To Bank"] + "_" + raw["Account.1"],
        "amount": raw["Amount Paid"] * raw["Payment Currency"].map(USD_RATES).fillna(1.0),
        "currency": "USD",
        "channel": raw["Payment Format"],
        "from_bank": raw["From Bank"],
        "to_bank": raw["To Bank"],
        "is_laundering": raw["Is Laundering"].astype(int),
        "pattern": "",
    })
    tx = tx.sort_values("timestamp", kind="stable").reset_index(drop=True)
    tx = trim_tail(tx, verbose=verbose)

    lau = tx[tx["is_laundering"] == 1]
    bad = pd.unique(np.concatenate([lau["from_account"].to_numpy(), lau["to_account"].to_numpy()]))
    ids = pd.unique(np.concatenate([tx["from_account"].to_numpy(), tx["to_account"].to_numpy()]))
    acc = pd.DataFrame({"account_id": ids})
    acc["kind"] = "client"
    acc["name"] = acc["account_id"]
    acc["bank"] = acc["account_id"].str.split("_").str[0]
    acc["opened"] = pd.NaT
    acc["segment"] = "unknown"
    acc["is_drop"] = acc["account_id"].isin(set(bad))
    acc["network_id"] = -1
    acc["role"] = ""

    if patterns_path and Path(patterns_path).exists():
        pat = parse_patterns(patterns_path)
        # Номер сети счёта — первая схема, в которой он участвовал
        first = pd.concat([pat[["from_account", "network_id", "pattern"]].rename(columns={"from_account": "a"}),
                           pat[["to_account", "network_id", "pattern"]].rename(columns={"to_account": "a"})])
        first = first.drop_duplicates("a")
        m = acc["account_id"].map(first.set_index("a")["network_id"])
        acc["network_id"] = m.fillna(-1).astype(int)
        key = pat.set_index(["from_account", "to_account", "timestamp"])["pattern"]
        key = key[~key.index.duplicated()]
        idx = pd.MultiIndex.from_frame(tx[["from_account", "to_account", "timestamp"]])
        tx["pattern"] = key.reindex(idx).fillna("").to_numpy()
    if verbose:
        print(f"IBM AML: {len(tx):,} переводов, {len(acc):,} счетов, "
              f"доля отмывания {tx['is_laundering'].mean():.4%}, счетов-участников {int(acc['is_drop'].sum()):,}")
    return tx[TX_COLUMNS], acc[ACCOUNT_COLUMNS]
