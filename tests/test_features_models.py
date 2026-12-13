import numpy as np
import pandas as pd

from dropradar.explain.reasons import fmt_duration, fmt_money, headline, reasons
from dropradar.features import FEATURES, make_snapshot, time_split
from dropradar.models import LGBMModel, RulesModel
from dropradar.models.metrics import summary, threshold_curve
from dropradar.models.networks import find_networks


def test_snapshot_and_models(small_world):
    tx, acc = small_world
    sp = time_split(tx, 0.6)
    tr = make_snapshot(tx, acc, **sp["train"])
    te = make_snapshot(tx, acc, **sp["test"])
    assert list(tr.X.columns) == FEATURES
    assert tr.y.sum() > 0 and te.y.sum() > 0
    # признаки — только по окну до момента оценки
    assert te.t_start < te.t_label < te.t_end
    m = LGBMModel(n_estimators=50, min_child_samples=5).fit(tr.X, tr.y)
    risk = m.predict_risk(te.X)
    assert risk.shape == (len(te.X),) and (0 <= risk).all() and (risk <= 1).all()
    contrib = m.explain(te.X)
    assert contrib.shape == te.X.shape
    s = summary(risk, te.y.to_numpy(), te.network.to_numpy())
    assert s["pr_auc"] > 0.3
    curve = threshold_curve(risk, te.y.to_numpy(), te.network.to_numpy())
    assert len(curve) == 101 and curve[0]["recall"] == 1.0
    assert RulesModel().predict_risk(te.X).max() <= 1


def test_networks(small_world):
    tx, acc = small_world
    sp = time_split(tx, 0.6)
    te = make_snapshot(tx, acc, **sp["test"])
    # «идеальная модель»: риск = метка
    risk = pd.Series(te.y.astype(float).to_numpy(), index=te.X.index)
    nets = find_networks(tx, risk, 0.5, acc.set_index("account_id")["kind"], te.X)
    assert nets
    members = {m for n in nets for m in n["members"]}
    assert members == set(te.y.index[te.y == 1])
    assert all(n["n_sources"] > 0 for n in nets)


def test_reasons_text():
    row = pd.Series({"out_within_10m": 0.95, "max_new_in_24h": 47, "hold_median_min": 7.0})
    contrib = pd.Series({"out_within_10m": 2.0, "max_new_in_24h": 1.5, "hold_median_min": 1.0})
    r = reasons(row, contrib)
    assert r[0]["text"].startswith("95 %")
    assert "47 переводов" in r[1]["text"]
    assert headline(row) == "Получил 47 переводов от незнакомых лиц за сутки, 95 % поступлений вывел в течение 10 минут"
    assert fmt_duration(7) == "7 минут"
    assert fmt_money(1_234_567) == "1,2 млн ₽"
    assert np.isnan(float("nan"))
