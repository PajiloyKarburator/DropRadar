"""Состояние приложения: данные, модель, текущий анализ, сценарии «добавить сеть»."""

from __future__ import annotations

import json
import math
import threading
import time

import numpy as np
import pandas as pd

from dropradar.api.layout import compute_layout, place_new
from dropradar.config import load_config, path
from dropradar.explain.reasons import feature_title, headline, reasons, reference_ranges
from dropradar.features import make_snapshot
from dropradar.generator import PATTERN_DESCRIPTIONS, PATTERN_TITLES, params_from_config
from dropradar.generator.core import DAY, HOUR, World, apply_removals
from dropradar.generator.schemes import SchemeBuilder
from dropradar.models.base import RiskModel
from dropradar.models.networks import best_example, find_networks

P2P_KINDS = {"client", "external"}


def _f(x):
    """float без NaN (для JSON)."""
    if x is None:
        return None
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) or math.isinf(x) else x


class Engine:
    """Держит данные в памяти и отвечает на запросы API."""

    def __init__(self):
        self.cfg = load_config()
        self.lock = threading.RLock()
        demo, models_dir = path("demo_dir"), path("models_dir")
        self.base_tx = pd.read_parquet(demo / "transactions.parquet")
        self.base_acc = pd.read_parquet(demo / "accounts.parquet")
        self.model = RiskModel.load(models_dir / "model.pkl")
        self.meta = json.loads((models_dir / "meta.json").read_text(encoding="utf-8"))
        self.reports = {}
        for name in ("demo", "ibm"):
            f = path("reports_dir") / f"metrics_{name}.json"
            if f.exists():
                self.reports[name] = json.loads(f.read_text(encoding="utf-8"))
        self.version = 0
        self.injected: list[dict] = []
        self.reset()

    # ---------------------------------------------------------------- анализ
    def reset(self) -> None:
        with self.lock:
            self.tx = self.base_tx.copy()
            self.acc = self.base_acc.copy()
            self.injected = []
            self.pos: dict[str, tuple[float, float]] = {}  # координаты точек карты, считаются один раз
            self.analyze()

    def analyze(self) -> None:
        """Пересчёт признаков, риска, объяснений и сетей на текущих данных."""
        t0 = time.time()
        sp = self.meta["split"]
        self.t_end = self.tx["timestamp"].max()
        snap = make_snapshot(self.tx, self.acc, self.t_end, sp["lookback_days"], sp["label_days"],
                             heavy=self.cfg["graph"]["heavy_features"])
        self.snap = snap
        self.X = snap.X
        self.risk = pd.Series(self.model.predict_risk(self.X), index=self.X.index)
        self.contrib = self.model.explain(self.X)
        self.ref = reference_ranges(self.X)  # обычные диапазоны признаков для фильтра причин
        self.acc_idx = self.acc.set_index("account_id")
        self.kinds = self.acc_idx["kind"]
        self.window = self.tx[(self.tx["timestamp"] > snap.t_start) & (self.tx["timestamp"] <= snap.t_end)]
        self.threshold = self.cfg["risk"]["default_threshold"] / 100
        self.networks = find_networks(self.window, self.risk, self.threshold, self.kinds, self.X)
        self.net_of: dict[str, int] = {}
        self.net_role: dict[str, str] = {}
        for n in self.networks:
            for a in n["sources"]:
                self.net_of.setdefault(a, n["id"])
                self.net_role.setdefault(a, "source")
            for a in n["sinks"]:
                self.net_of.setdefault(a, n["id"])
                self.net_role.setdefault(a, "sink")
            for a in n["members"]:
                self.net_of[a] = n["id"]
                self.net_role[a] = "member"
        self._graph = None
        self.version += 1
        self.analyze_seconds = round(time.time() - t0, 1)

    # ----------------------------------------------------------------- уровни
    def level(self, r: float | None) -> str:
        if r is None:
            return "none"
        x = r * 100
        if x >= self.cfg["risk"]["red"]:
            return "red"
        if x >= self.cfg["risk"]["yellow"]:
            return "yellow"
        return "green"

    # ----------------------------------------------------------------- сводка
    def stats(self) -> dict:
        r = self.risk
        red, yellow = self.cfg["risk"]["red"] / 100, self.cfg["risk"]["yellow"] / 100
        demo = self.reports.get("demo", {})
        return dict(
            version=self.version,
            period_start=self.snap.t_start.isoformat(), period_end=self.snap.t_end.isoformat(),
            label_start=self.snap.t_label.isoformat(),
            transactions=int(len(self.window)),
            accounts_checked=int(len(r)),
            red=int((r >= red).sum()), yellow=int(((r >= yellow) & (r < red)).sum()),
            networks=len(self.networks),
            money_at_risk=float(sum(n["amount_in"] for n in self.networks)),
            threshold=round(self.threshold * 100),
            levels=dict(yellow=self.cfg["risk"]["yellow"], red=self.cfg["risk"]["red"]),
            model_title=self.model.title,
            pr_auc_demo=(demo.get("model_metrics") or {}).get("pr_auc"),
            pr_auc_ibm=((self.reports.get("ibm") or {}).get("model_metrics") or {}).get("pr_auc"),
            injected=len(self.injected),
            analyze_seconds=self.analyze_seconds,
        )

    # ------------------------------------------------------------------- граф
    def graph(self) -> dict:
        """Узлы и рёбра карты: переводы между людьми (без магазинов и работодателей).

        Чтобы карта не тормозила на слабых компьютерах, в неё попадает не всё:
        - счета других банков с единственной связью и вне сетей не показываются;
        - из обычных переводов остаются по 2 самых частых на каждый счёт (этого хватает,
          чтобы видеть «облако» связей), а все переводы подозрительных счетов и сетей — полностью.
        Координаты точек считаются на сервере (см. layout.py), браузеру не нужно раскладывать граф.
        """
        if self._graph is not None:
            return self._graph
        w = self.window
        fk = w["from_account"].map(self.kinds).fillna("external")
        tk = w["to_account"].map(self.kinds).fillna("external")
        p2p = w[fk.isin(P2P_KINDS) & tk.isin(P2P_KINDS)]
        e = p2p.groupby(["from_account", "to_account"], sort=False).agg(
            amount=("amount", "sum"), count=("amount", "size")).reset_index()
        e = e.rename(columns={"from_account": "s", "to_account": "t"})

        # Подозрительность ребра: оба конца в одной сети и хотя бы один — её участник
        ns = e["s"].map(self.net_of).fillna(0).astype(int)
        nt = e["t"].map(self.net_of).fillna(0).astype(int)
        member = e["s"].map(self.net_role).eq("member") | e["t"].map(self.net_role).eq("member")
        e["n"] = np.where((ns > 0) & (ns == nt) & member, ns, 0)

        # Лишние точки: счета других банков с одной связью, не входящие в сети
        deg = pd.concat([e["s"], e["t"]]).value_counts()
        ids_all = deg.index
        is_ext = ids_all.map(lambda a: self.kinds.get(a, "external") != "client")
        in_net = ids_all.map(lambda a: a in self.net_of)
        drop_ids = set(ids_all[is_ext & ~in_net & (deg.to_numpy() <= 1)])
        e = e[~e["s"].isin(drop_ids) & ~e["t"].isin(drop_ids)]

        # Прореживание обычных рёбер
        yellow = self.cfg["risk"]["yellow"] / 100
        risky = set(self.risk.index[self.risk >= yellow]) | set(self.net_of)
        rank_s = e.groupby("s")["count"].rank(ascending=False, method="first")
        rank_t = e.groupby("t")["count"].rank(ascending=False, method="first")
        keep = (e["n"] > 0) | e["s"].isin(risky) | e["t"].isin(risky) | (rank_s <= 2) | (rank_t <= 2)
        e = e[keep]

        ids = list(pd.unique(np.concatenate([e["s"].to_numpy(), e["t"].to_numpy()])))
        pairs = list(zip(e["s"], e["t"], strict=True))
        if not self.pos:
            strong = set(zip(e.loc[e["n"] > 0, "s"], e.loc[e["n"] > 0, "t"], strict=True))
            self.pos = compute_layout(ids, pairs, seed=self.cfg["generator"]["seed"], strong=strong)
        if self.pos:
            missing = [a for a in ids if a not in self.pos]
            if missing:
                place_new(missing, pairs, self.pos, seed=self.version)

        nodes = []
        names = self.acc_idx["name"]
        for a in ids:
            r = self.risk.get(a)
            node = dict(
                id=a, l=str(names.get(a, a)),
                k="c" if self.kinds.get(a) == "client" else "e",
                r=None if r is None else round(float(r) * 100, 1),
                n=self.net_of.get(a, 0),
                nr=self.net_role.get(a, ""),
            )
            if a in self.pos:
                node["x"], node["y"] = self.pos[a]
            nodes.append(node)
        edges = [dict(s=s, t=t, a=round(float(amt)), c=int(cnt), n=int(n))
                 for s, t, amt, cnt, n in e[["s", "t", "amount", "count", "n"]].itertuples(index=False)]
        self._graph = dict(version=self.version, nodes=nodes, edges=edges)
        return self._graph

    # ---------------------------------------------------------------- карточка
    def account(self, aid: str) -> dict | None:
        if aid not in self.acc_idx.index:
            return None
        info = self.acc_idx.loc[aid]
        w = self.window
        ops = w[(w["from_account"] == aid) | (w["to_account"] == aid)].sort_values("timestamp", ascending=False)
        cp = np.where(ops["from_account"] == aid, ops["to_account"], ops["from_account"])
        names = self.acc_idx["name"]
        operations = [
            dict(t=ts.isoformat(), dir="out" if f == aid else "in", cp=c, cp_name=str(names.get(c, c)),
                 cp_kind=str(self.kinds.get(c, "external")), amount=float(a),
                 cp_risk=_f(self.risk.get(c) * 100) if c in self.risk.index else None)
            for ts, f, c, a in zip(ops["timestamp"], ops["from_account"], cp, ops["amount"], strict=False)
        ][:300]
        # Соседи по графу: агрегаты по контрагентам
        nb = pd.DataFrame(dict(cp=cp, amount=ops["amount"].to_numpy(),
                               dir=np.where(ops["from_account"] == aid, "out", "in")))
        neighbors = []
        if len(nb):
            g = nb.groupby("cp").agg(n=("amount", "size"),
                                     sum_in=("amount", lambda s: s[nb.loc[s.index, "dir"] == "in"].sum()),
                                     sum_out=("amount", lambda s: s[nb.loc[s.index, "dir"] == "out"].sum()))
            g = g[g.index.map(lambda c: self.kinds.get(c, "external") in P2P_KINDS)]
            g = g.sort_values("n", ascending=False).head(30)
            for c, row in g.iterrows():
                r = self.risk.get(c)
                neighbors.append(dict(id=c, name=str(names.get(c, c)), kind=str(self.kinds.get(c, "external")),
                                      n=int(row["n"]), sum_in=float(row["sum_in"]), sum_out=float(row["sum_out"]),
                                      risk=None if r is None else round(float(r) * 100, 1)))
        res = dict(
            id=aid, name=str(info["name"]), kind=str(info["kind"]), bank=str(info["bank"]),
            opened=None if pd.isna(info["opened"]) else pd.Timestamp(info["opened"]).date().isoformat(),
            network=self.net_of.get(aid, 0), network_role=self.net_role.get(aid, ""),
            operations=operations, operations_total=int(len(ops)), neighbors=neighbors,
            # Истинная метка генератора: в реальном банке её нет, в демо показываем для проверки
            truth=dict(is_drop=bool(info["is_drop"]), role=str(info["role"]), segment=str(info["segment"])),
        )
        if aid in self.X.index:
            row = self.X.loc[aid]
            c = self.contrib.loc[aid]
            r = float(self.risk[aid])
            res.update(
                scored=True, risk=round(r * 100, 1), level=self.level(r),
                headline=headline(row) if r >= self.cfg["risk"]["yellow"] / 100 else None,
                reasons=reasons(row, c, k=5, positive=True, ref=self.ref),
                counter_reasons=reasons(row, c, k=3, positive=False),
                metrics=self._key_metrics(row),
            )
        else:
            res.update(scored=False, risk=None, level="none", headline=None, reasons=[], counter_reasons=[],
                       metrics=[])
        return res

    def _key_metrics(self, row: pd.Series) -> list[dict]:
        keys = ["in_cnt", "out_cnt", "in_sum", "out_sum", "in_uniq", "out_uniq", "hold_median_min",
                "out_within_10m", "out_within_1h", "new_in_share", "max_new_in_24h", "g_clustering"]
        return [dict(feature=k, title=feature_title(k), value=_f(row.get(k))) for k in keys]

    # ------------------------------------------------------------------- сети
    def networks_list(self) -> list[dict]:
        names = self.acc_idx["name"]
        out = []
        for n in self.networks:
            out.append(dict(
                id=n["id"], pattern=n["pattern"], pattern_title=n["pattern_title"],
                n_members=n["n_members"], n_sources=n["n_sources"], n_sinks=n["n_sinks"],
                amount_in=n["amount_in"], amount_out=n["amount_out"],
                max_risk=round(n["max_risk"] * 100, 1),
                t_min=n["t_min"].isoformat(), t_max=n["t_max"].isoformat(),
                members=[dict(id=m, name=str(names.get(m, m)), risk=round(float(self.risk[m]) * 100, 1))
                         for m in n["members"]],
            ))
        return out

    def network(self, nid: int) -> dict | None:
        n = next((x for x in self.networks if x["id"] == nid), None)
        if n is None:
            return None
        base = next(x for x in self.networks_list() if x["id"] == nid)
        members = set(n["members"])
        names = self.acc_idx["name"]
        flows = n["flows"]
        base["flows"] = [dict(t=ts.isoformat(), s=f, d=to, a=float(a), sn=str(names.get(f, f)), dn=str(names.get(to, to)))
                         for ts, f, to, a in flows[["timestamp", "from_account", "to_account", "amount"]]
                         .head(400).itertuples(index=False)]
        base["sources"] = n["sources"]
        base["sinks"] = n["sinks"]
        base["description"] = PATTERN_DESCRIPTIONS.get(n["pattern"], "")
        truth = self.acc_idx.loc[list(members), "is_drop"]
        base["truth_drops"] = int(truth.sum())
        return base

    def example(self) -> dict | None:
        n = best_example(self.networks)
        return None if n is None else self.network(n["id"])

    # ----------------------------------------------------------------- поиск
    def search(self, q: str, limit: int = 20) -> list[dict]:
        q = q.strip().lower()
        if not q:
            return []
        a = self.acc_idx
        a = a[a["kind"].isin(list(P2P_KINDS))]
        m = a.index.str.lower().str.contains(q, regex=False) | a["name"].str.lower().str.contains(q, regex=False)
        res = []
        for aid in a.index[m][:limit]:
            r = self.risk.get(aid)
            res.append(dict(id=aid, name=str(a.at[aid, "name"]), kind=str(a.at[aid, "kind"]),
                            risk=None if r is None else round(float(r) * 100, 1)))
        return res

    def top(self, limit: int = 30) -> list[dict]:
        names = self.acc_idx["name"]
        r = self.risk.sort_values(ascending=False).head(limit)
        return [dict(id=a, name=str(names.get(a, a)), risk=round(float(v) * 100, 1), network=self.net_of.get(a, 0),
                     headline=headline(self.X.loc[a])) for a, v in r.items()]

    # ---------------------------------------------------------------- метрики
    def metrics(self) -> dict:
        return dict(demo=self.reports.get("demo"), ibm=self.reports.get("ibm"))

    # --------------------------------------------------------------- сценарий
    def patterns(self) -> list[dict]:
        return [dict(id=k, title=PATTERN_TITLES[k], description=PATTERN_DESCRIPTIONS[k]) for k in PATTERN_TITLES]

    def inject(self, pattern: str) -> dict:
        """Добавляет новую мошенническую схему в конец периода и пересчитывает анализ."""
        if pattern not in PATTERN_TITLES:
            raise ValueError(f"Неизвестная схема: {pattern}")
        with self.lock:
            params = params_from_config(self.cfg)
            params.seed = int(time.time() * 1000) % 2**31
            start = pd.Timestamp(params.start)
            w = World(params)
            now_rel = (self.t_end - start).total_seconds()
            w.t_end = now_rel
            w.accounts = {r["account_id"]: dict(r) for r in self.acc.to_dict("records")}
            ids = self.acc["account_id"]
            w._client_counter = int(ids[ids.str.startswith("40817-")].str[6:].astype(int).max())
            w._ext_counter = int(ids[ids.str.startswith("EXT-")].str[4:].astype(int).max())
            for a in w.accounts.values():  # даты открытия → секунды от начала периода
                a["opened"] = (pd.Timestamp(a["opened"]) - start).total_seconds() if pd.notna(a["opened"]) else 0
            kinds = self.acc.set_index("account_id")["kind"]
            ctx = dict(
                clients=list(ids[kinds.to_numpy() == "client"]),
                merchants=list(ids[kinds.to_numpy() == "merchant"]),
                utilities=list(ids[ids.str.startswith("UTL-")]), employers=list(ids[kinds.to_numpy() == "employer"]),
                pension="EMP-SFR", circles=[], circle_of={},
                strangers=list(self.acc.loc[self.acc["name"] == "Счёт в другом банке", "account_id"].head(600)),
            )
            net = int(self.acc["network_id"].max()) + 1
            sb = SchemeBuilder(w, ctx)
            lead = {"camouflage": 6 * DAY, "chain": 26 * HOUR, "dormant": 14 * HOUR}.get(pattern, 8 * HOUR)
            if pattern == "camouflage":
                # Маскировку показываем за последнюю неделю: дроп успел провести 3 эпизода
                sb.w.next_network = max(sb.w.next_network, net + 1)
                sb.camouflage(now_rel - lead, net, episodes=3)
            elif pattern == "fan_in":
                # Для демонстрации — типичный сборщик с заметным числом пострадавших
                sb.w.next_network = max(sb.w.next_network, net + 1)
                sb.fan_in(now_rel - lead, net, n_victims=int(sb.rng.integers(12, 40)))
            else:
                sb.run(pattern, now_rel - lead, net)

            # Новые и изменённые счета
            acc = pd.DataFrame(list(w.accounts.values()))
            acc["opened"] = (start + pd.to_timedelta(acc["opened"].astype(float).round(), unit="s")).dt.normalize()
            acc = acc[self.acc.columns]
            new_tx = pd.DataFrame(w.tx, columns=["t", "from_account", "to_account", "amount", "channel",
                                                 "is_laundering", "pattern"])
            new_tx["timestamp"] = (start + pd.to_timedelta(new_tx["t"].round(), unit="s")).astype(
                self.tx["timestamp"].dtype)
            new_tx["tx_id"] = np.arange(int(self.tx["tx_id"].max()) + 1, int(self.tx["tx_id"].max()) + 1 + len(new_tx))
            banks = acc.set_index("account_id")["bank"]
            new_tx["from_bank"] = new_tx["from_account"].map(banks)
            new_tx["to_bank"] = new_tx["to_account"].map(banks)
            new_tx["currency"] = "RUB"
            tx = self.tx
            if w.removals:
                tx = tx.assign(t=(tx["timestamp"] - start).dt.total_seconds())
                tx = apply_removals(tx, w.removals, "t").drop(columns="t")
            self.tx = pd.concat([tx, new_tx[self.tx.columns]], ignore_index=True).sort_values(
                "timestamp", kind="stable").reset_index(drop=True)
            self.acc = acc.reset_index(drop=True)
            drops = list(acc.loc[(acc["network_id"] == net) & acc["is_drop"], "account_id"])
            self.analyze()

            found = sorted({self.net_of.get(d, 0) for d in drops} - {0})
            caught = [d for d in drops if d in self.risk.index and self.risk[d] >= self.threshold]
            item = dict(
                pattern=pattern, title=PATTERN_TITLES[pattern], description=PATTERN_DESCRIPTIONS[pattern],
                drops=[dict(id=d, risk=round(float(self.risk.get(d, 0)) * 100, 1)) for d in drops],
                caught=len(caught), total=len(drops), networks=found,
                transactions=int(len(new_tx)), version=self.version,
            )
            self.injected.append(item)
            return item
