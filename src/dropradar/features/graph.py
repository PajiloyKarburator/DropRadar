"""Графовые признаки: степени, PageRank, кластеризация, подозрительные соседи,
участие во «временных цепочках», сообщества Louvain."""

from __future__ import annotations

import networkx as nx
import numpy as np
import pandas as pd

HOUR = 3600


def rule_flags(beh: pd.DataFrame) -> pd.Series:
    """Простейший поведенческий флаг (без меток!) — используется для признаков соседей и сообществ."""
    return (
        (beh["p2p_transit"].fillna(0) > 0.7)
        & (beh["hold_median_min"].fillna(1e9) < 60)
        & (beh["in_uniq"].fillna(0) >= 3)
    )


def p2p_edges(ev: pd.DataFrame) -> pd.DataFrame:
    """Агрегированные рёбра «кто кому переводил» между людьми (без магазинов и работодателей)."""
    out = ev[~ev["is_in"]]
    out = out[out["cp_kind"].astype(str).isin(["client", "external"])]
    if "account_kind" in ev:
        out = out[out["account_kind"].astype(str).isin(["client", "external"])]
    e = out.groupby(["account", "cp"], sort=False).agg(weight=("amount", "sum"), count=("amount", "size"))
    return e.reset_index().rename(columns={"account": "src", "cp": "dst"})


def graph_features(ev: pd.DataFrame, beh: pd.DataFrame, heavy: bool = True, seed: int = 42) -> pd.DataFrame:
    """Графовые признаки для всех счетов из beh.index."""
    edges = p2p_edges(ev)
    G = nx.DiGraph()
    G.add_nodes_from(beh.index)
    G.add_weighted_edges_from(edges[["src", "dst", "weight"]].itertuples(index=False, name=None))
    U = G.to_undirected()

    out = pd.DataFrame(index=beh.index)
    out["g_in_deg"] = pd.Series(dict(G.in_degree()))
    out["g_out_deg"] = pd.Series(dict(G.out_degree()))
    pr = nx.pagerank(G, alpha=0.85, weight="weight", max_iter=100, tol=1e-6)
    out["g_pagerank"] = pd.Series(pr) * len(G)  # нормировка: 1 — «средний» узел

    flags = rule_flags(beh).reindex(G.nodes, fill_value=False)
    flag_d = flags.to_dict()
    nb_cnt, nb_share = {}, {}
    for n in beh.index:
        nbrs = list(U.neighbors(n)) if n in U else []
        k = sum(flag_d.get(x, False) for x in nbrs)
        nb_cnt[n] = k
        nb_share[n] = k / len(nbrs) if nbrs else 0.0
    out["g_susp_nbrs"] = pd.Series(nb_cnt)
    out["g_susp_nbr_share"] = pd.Series(nb_share)

    # Временные цепочки: входящие от тех, кто сам только что получил деньги (≤1 ч), и наоборот
    lag = ev[["tx_id", "_out_lag", "_in_wait", "is_in", "account"]]
    out_lag = lag.loc[~lag["is_in"], ["tx_id", "_out_lag"]].set_index("tx_id")["_out_lag"]
    in_wait = lag.loc[lag["is_in"], ["tx_id", "_in_wait"]].set_index("tx_id")["_in_wait"]
    ins = lag.loc[lag["is_in"], ["tx_id", "account"]]
    ins = ins.assign(fwd=(ins["tx_id"].map(out_lag) <= HOUR).to_numpy())
    out["g_chain_in"] = ins.groupby("account")["fwd"].sum()
    outs = lag.loc[~lag["is_in"], ["tx_id", "account"]]
    outs = outs.assign(fwd=(outs["tx_id"].map(in_wait) <= HOUR).to_numpy())
    out["g_chain_out"] = outs.groupby("account")["fwd"].sum()

    if heavy:
        cl = nx.clustering(U)
        out["g_clustering"] = pd.Series(cl)
        comms = nx.community.louvain_communities(U, seed=seed, resolution=1.0)
        cid = {n: i for i, c in enumerate(comms) for n in c}
        comm = pd.Series(cid).reindex(beh.index)
        sizes = comm.map(comm.value_counts())
        out["g_comm_size"] = sizes
        susp_by_comm = flags.reindex(beh.index).groupby(comm).mean()
        out["g_comm_susp_share"] = comm.map(susp_by_comm)
        out["community"] = comm
    else:
        out["g_clustering"] = np.nan
        out["g_comm_size"] = np.nan
        out["g_comm_susp_share"] = np.nan
        out["community"] = -1
    return out.fillna({"g_in_deg": 0, "g_out_deg": 0, "g_chain_in": 0, "g_chain_out": 0})
