"""Генератор синтетических транзакций с заложенными схемами отмывания."""

from __future__ import annotations

import time

import pandas as pd

from dropradar.generator.core import DAY, GenParams, World, build_population
from dropradar.generator.schemes import PATTERN_DESCRIPTIONS, PATTERN_TITLES, add_schemes


def params_from_config(cfg: dict) -> GenParams:
    g = dict(cfg["generator"])
    return GenParams(**g)


def generate(params: GenParams, verbose: bool = True) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Генерирует (транзакции, счета)."""
    t = time.time()
    w = World(params)
    ctx = build_population(w)
    add_schemes(w, ctx)
    tx, acc = w.to_frames()
    if verbose:
        print(f"Сгенерировано: {len(tx):,} переводов, {len(acc):,} счетов, "
              f"дропов {int(acc.is_drop.sum())}, сетей {acc.loc[acc.is_drop, 'network_id'].nunique()} "
              f"за {time.time() - t:.1f} с")
    return tx, acc


__all__ = ["DAY", "GenParams", "generate", "params_from_config", "PATTERN_TITLES", "PATTERN_DESCRIPTIONS"]
