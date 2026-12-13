"""Поиск дропперских сетей: подозрительные счета объединяются в связные группы по переводам
между ними; к группе добавляются источники денег (вероятные пострадавшие) и счета вывода."""

from __future__ import annotations

import networkx as nx
import numpy as np
import pandas as pd

from dropradar.generator.schemes import PATTERN_TITLES


def _guess_pattern(members: list[str], inner: pd.DataFrame, n_sources: int, n_sinks: int,
                   X: pd.DataFrame | None) -> str:
    """Тип схемы по структуре сети (без меток генератора)."""
    k = len(members)
    if k == 1:
        m = members[0]
        if X is not None and m in X.index and X.at[m, "max_gap_days"] >= 20:
            return "dormant"
        if n_sinks >= 4 and n_sinks > n_sources:
            return "fan_out"
        return "fan_in"
    G = nx.DiGraph()
    G.add_nodes_from(members)
    G.add_edges_from(inner[["from_account", "to_account"]].itertuples(index=False, name=None))
    in_deg = dict(G.in_degree())
    out_deg = dict(G.out_degree())
    if all(in_deg[m] <= 1 and out_deg[m] <= 1 for m in members):
        return "chain"
    if any(in_deg[m] >= 2 for m in members):
        return "multilevel"
    return "chain"


TRANSIT_WINDOW = pd.Timedelta(hours=6)


def _transit_only(touching: pd.DataFrame, susp: set) -> pd.DataFrame:
    """Оставляет «транзитные» переводы участников: входящий, за которым в течение 6 ч последовал
    исходящий, и исходящий, которому предшествовал входящий. Так в сеть не попадают друзья,
    родные и собственные счета участников, с которыми были обычные переводы."""
    t = touching.reset_index(drop=True)
    inner = t["from_account"].isin(susp) & t["to_account"].isin(susp)
    ins = t.loc[t["to_account"].isin(susp), ["timestamp", "to_account"]].rename(columns={"to_account": "acc"})
    outs = t.loc[t["from_account"].isin(susp), ["timestamp", "from_account"]].rename(columns={"from_account": "acc"})
    ins = ins.assign(row=ins.index).sort_values("timestamp")
    outs = outs.assign(row=outs.index).sort_values("timestamp")
    o_t = outs[["timestamp", "acc"]].assign(t_out=outs["timestamp"])
    i_t = ins[["timestamp", "acc"]].assign(t_in=ins["timestamp"])
    fwd = pd.merge_asof(ins, o_t, on="timestamp", by="acc", direction="forward", tolerance=TRANSIT_WINDOW,
                        allow_exact_matches=True)
    back = pd.merge_asof(outs, i_t, on="timestamp", by="acc", direction="backward", tolerance=TRANSIT_WINDOW,
                         allow_exact_matches=True)
    keep = set(fwd.loc[fwd["t_out"].notna(), "row"]) | set(back.loc[back["t_in"].notna(), "row"])
    mask = inner | t.index.isin(list(keep))
    return t[mask]


def find_networks(tx: pd.DataFrame, risk: pd.Series, threshold: float, kinds: pd.Series,
                  X: pd.DataFrame | None = None) -> list[dict]:
    """Сети в окне транзакций tx.

    risk — риск 0..1 по клиентам; threshold — порог подозрительности (0..1).
    """
    susp = set(risk.index[risk >= threshold])
    if not susp:
        return []
    p2p_kinds = {"client", "external"}
    fk = tx["from_account"].map(kinds).fillna("external")
    tk = tx["to_account"].map(kinds).fillna("external")
    p2p = tx[fk.isin(p2p_kinds) & tk.isin(p2p_kinds)]
    f_in = p2p["from_account"].isin(susp)
    t_in = p2p["to_account"].isin(susp)
    inner_all = p2p[f_in & t_in]
    G = nx.Graph()
    G.add_nodes_from(susp)
    G.add_edges_from(inner_all[["from_account", "to_account"]].itertuples(index=False, name=None))

    touching = _transit_only(p2p[f_in | t_in], susp)
    nets = []
    for comp in nx.connected_components(G):
        members = sorted(comp, key=lambda a: -risk.get(a, 0))
        mset = set(members)
        inflow = touching[touching["to_account"].isin(mset) & ~touching["from_account"].isin(mset)]
        outflow = touching[touching["from_account"].isin(mset) & ~touching["to_account"].isin(mset)]
        inner = inner_all[inner_all["from_account"].isin(mset)]
        # Источники и получатели: только «быстрые» и разовые связи, чтобы не тащить друзей и семью
        sources = inflow.groupby("from_account")["amount"].agg(["sum", "count"])
        sinks = outflow.groupby("to_account")["amount"].agg(["sum", "count"])
        flows = pd.concat([inflow, inner, outflow])
        t_min, t_max = flows["timestamp"].min(), flows["timestamp"].max()
        nets.append(dict(
            flows=flows.sort_values("timestamp"),
            members=members,
            sources=sources.index.tolist(),
            sinks=sinks.index.tolist(),
            n_members=len(members),
            n_sources=int(len(sources)),
            n_sinks=int(len(sinks)),
            amount_in=float(inflow["amount"].sum()),
            amount_out=float(outflow["amount"].sum()),
            max_risk=float(risk.reindex(members).max()),
            mean_risk=float(risk.reindex(members).mean()),
            t_min=t_min, t_max=t_max,
            pattern=_guess_pattern(members, inner, len(sources), len(sinks), X),
        ))
    nets.sort(key=lambda n: (-n["n_members"], -n["amount_in"]))
    for i, n in enumerate(nets, start=1):
        n["id"] = i
        n["pattern_title"] = PATTERN_TITLES.get(n["pattern"], n["pattern"])
    return nets


def best_example(nets: list[dict]) -> dict | None:
    """Самая наглядная сеть для кнопки «Показать пример»: несколько уверенно подозрительных
    участников и много источников денег."""
    if not nets:
        return None
    scores = [
        (n["max_risk"] >= 0.8) * 100 + min(n["n_members"], 6) * 10 + min(n["n_sources"], 40) + np.log1p(n["amount_in"])
        for n in nets
    ]
    return nets[int(np.argmax(scores))]
