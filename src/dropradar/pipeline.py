"""Сквозные сценарии: сборка демо-набора и модели, оценка на IBM AML."""

from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from dropradar.config import load_config, path
from dropradar.features import FEATURES, make_snapshot, time_split
from dropradar.generator import generate, params_from_config
from dropradar.models import RulesModel, make_model
from dropradar.models.metrics import eval_frame, plain_words, summary, threshold_curve


def _jsonable(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, pd.Timestamp):
        return o.isoformat()
    raise TypeError(type(o))


def train_and_evaluate(tx: pd.DataFrame, acc: pd.DataFrame, cfg: dict, dataset: str,
                       verbose: bool = True) -> tuple[object, dict, pd.DataFrame]:
    """Разбиение по времени → обучение на раннем срезе → проверка на позднем.

    Возвращает (модель, отчёт, таблица оценок проверочного среза).
    """
    t0 = time.time()
    sp = time_split(tx, cfg["split"]["train_fraction"])
    heavy = cfg["graph"]["heavy_features"]
    hmax = cfg["graph"]["heavy_max_nodes"]
    if verbose:
        print("Срез для обучения:")
    tr = make_snapshot(tx, acc, **sp["train"], heavy=heavy, heavy_max_nodes=hmax, verbose=verbose)
    if verbose:
        print("Срез для проверки:")
    te = make_snapshot(tx, acc, **sp["test"], heavy=heavy, heavy_max_nodes=hmax, verbose=verbose)

    # Проверка здравого смысла: в обоих срезах должны быть и дропы, и обычные клиенты
    for name, snap in (("обучения", tr), ("проверки", te)):
        pos, n = int(snap.y.sum()), len(snap.y)
        if pos == 0 or pos == n:
            raise ValueError(f"В срезе {name} {pos} дропов из {n} счетов: метрики на таком срезе "
                             "бессмысленны. Проверьте даты в данных и параметр split.train_fraction.")

    model = make_model(cfg).fit(tr.X, tr.y)
    rules = RulesModel()
    risk = model.predict_risk(te.X)
    rrisk = rules.predict_risk(te.X)
    y, net = te.y.to_numpy(), te.network.to_numpy()
    thr = cfg["risk"]["default_threshold"] / 100
    s_model = summary(risk, y, net, thr)
    s_rules = summary(rrisk, y, net, 0.5)
    report = dict(
        dataset=dataset,
        model=model.name, model_title=model.title,
        train=dict(start=tr.t_start, end=tr.t_end, accounts=len(tr.X), positives=int(tr.y.sum())),
        test=dict(start=te.t_start, label_start=te.t_label, end=te.t_end, accounts=len(te.X),
                  positives=int(te.y.sum())),
        split=dict(lookback_days=sp["test"]["lookback_days"], label_days=sp["test"]["label_days"]),
        model_metrics=s_model, rules_metrics=s_rules,
        plain=plain_words(s_model),
        curve=threshold_curve(risk, y, net),
        rules_curve=threshold_curve(rrisk, y, net),
        seconds=round(time.time() - t0, 1),
    )
    if hasattr(model, "importance"):
        imp = model.importance()
        report["importance"] = [dict(feature=f, gain=float(v)) for f, v in imp.head(15).items()]
    if verbose:
        print(f"[{dataset}] PR-AUC: модель {s_model['pr_auc']:.3f}, правила {s_rules['pr_auc']:.3f}")
        for line in report["plain"]:
            print("  " + line)
    return model, report, eval_frame(te, risk, rrisk)


def build_demo(verbose: bool = True) -> dict:
    """Генерирует демо-набор, обучает модель и сохраняет всё, что нужно приложению."""
    cfg = load_config()
    demo, models_dir, reports = path("demo_dir"), path("models_dir"), path("reports_dir")
    for d in (demo, models_dir, reports):
        d.mkdir(parents=True, exist_ok=True)
    tx, acc = generate(params_from_config(cfg), verbose=verbose)
    tx.to_parquet(demo / "transactions.parquet", index=False)
    acc.to_parquet(demo / "accounts.parquet", index=False)

    model, report, ev = train_and_evaluate(tx, acc, cfg, "demo", verbose)
    model.save(models_dir / "model.pkl")
    ev.to_parquet(models_dir / "eval_demo.parquet", index=False)
    meta = dict(model=model.name, features=FEATURES, split=report["split"],
                trained_at=pd.Timestamp.now().isoformat(timespec="seconds"))
    (models_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2, default=_jsonable),
                                          encoding="utf-8")
    (reports / "metrics_demo.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2, default=_jsonable), encoding="utf-8")
    if verbose:
        print(f"Сохранено: {demo}, {models_dir / 'model.pkl'}, {reports / 'metrics_demo.json'}")
    return report


def evaluate_ibm(csv_path: str | Path, patterns_path: str | Path | None = None, max_rows: int | None = None,
                 verbose: bool = True) -> dict:
    """Метрики на IBM AML: загрузка, приведение к схеме, та же процедура, что и для демо."""
    from dropradar.ingest.ibm_aml import load_ibm

    cfg = load_config()
    tx, acc = load_ibm(csv_path, patterns_path, max_rows=max_rows, verbose=verbose)
    processed = path("processed_dir")
    processed.mkdir(parents=True, exist_ok=True)
    tx.to_parquet(processed / "ibm_transactions.parquet", index=False)
    model, report, ev = train_and_evaluate(tx, acc, cfg, f"IBM AML ({Path(csv_path).stem})", verbose)
    reports = path("reports_dir")
    reports.mkdir(parents=True, exist_ok=True)
    (reports / "metrics_ibm.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2, default=_jsonable), encoding="utf-8")
    ev.to_parquet(processed / "eval_ibm.parquet", index=False)
    return report
