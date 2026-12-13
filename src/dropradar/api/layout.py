"""Раскладка карты связей на сервере.

Раньше точки раскладывались прямо в браузере (ForceAtlas2), и на слабых компьютерах страница
подвисала на несколько секунд. Теперь координаты считаются здесь один раз (меньше секунды
на ~10 000 точек) и приходят в браузер готовыми.
"""

from __future__ import annotations

import random

import numpy as np

# Радиус «облака» в условных единицах; новые точки ставятся рядом с соседями на 2 % от него
RADIUS = 1000.0
# Во сколько раз переводы внутри сетей притягивают сильнее обычных
STRONG_WEIGHT = 12.0


def compute_layout(ids: list[str], pairs: list[tuple[str, str]], seed: int = 42,
                   strong: set[tuple[str, str]] | None = None) -> dict[str, tuple[float, float]]:
    """Координаты точек методом Фрюхтермана — Рейнгольда (igraph, сеточная оптимизация).

    strong — рёбра, которые должны притягивать сильнее (переводы внутри дропперских сетей):
    так каждая сеть собирается в компактную группу, а не растягивается через всё облако.
    Возвращает пустой словарь, если igraph не установлен: тогда браузер разложит граф сам.
    """
    try:
        import igraph as ig
    except ImportError:
        return {}
    if not ids:
        return {}
    idx = {a: i for i, a in enumerate(ids)}
    strong = strong or set()
    edges, weights = [], []
    for s, t in pairs:
        if s in idx and t in idx and s != t:
            edges.append((idx[s], idx[t]))
            weights.append(STRONG_WEIGHT if (s, t) in strong else 1.0)
    g = ig.Graph(n=len(ids), edges=edges)
    g.es["weight"] = weights
    g = g.as_undirected(combine_edges="max").simplify(combine_edges="max")
    ig.set_random_number_generator(random.Random(seed))  # одинаковая картинка при каждом запуске
    xy = np.array(g.layout_fruchterman_reingold(weights="weight", grid=True, niter=800).coords, dtype=float)
    ig.set_random_number_generator(random)

    # Центрируем и масштабируем; одиночные «улетевшие» точки возвращаем к краю облака
    xy -= np.median(xy, axis=0)
    r = np.hypot(xy[:, 0], xy[:, 1])
    r98 = float(np.percentile(r, 98)) or 1.0
    xy *= RADIUS / r98
    r = np.hypot(xy[:, 0], xy[:, 1])
    far = r > RADIUS * 1.15
    if far.any():
        xy[far] *= (RADIUS * 1.15 / r[far])[:, None]
    return {a: (round(float(x), 1), round(float(y), 1)) for a, (x, y) in zip(ids, xy, strict=True)}


def place_new(new_ids: list[str], pairs: list[tuple[str, str]], pos: dict[str, tuple[float, float]],
              seed: int = 0) -> None:
    """Ставит новые точки (после добавления схемы) рядом с уже размещёнными соседями."""
    rng = np.random.default_rng(seed)
    nbrs: dict[str, list[str]] = {}
    for s, t in pairs:
        nbrs.setdefault(s, []).append(t)
        nbrs.setdefault(t, []).append(s)
    todo = list(new_ids)
    for _ in range(4):  # цепочки новых точек: каждый проход опирается на уже поставленные
        rest = []
        for a in todo:
            anchor = next((m for m in nbrs.get(a, []) if m in pos), None)
            if anchor is None:
                rest.append(a)
                continue
            ax, ay = pos[anchor]
            pos[a] = (round(ax + rng.normal(0, RADIUS * 0.02), 1), round(ay + rng.normal(0, RADIUS * 0.02), 1))
        todo = rest
        if not todo:
            break
    for a in todo:
        ang, rad = rng.uniform(0, 2 * np.pi), RADIUS * np.sqrt(rng.uniform())
        pos[a] = (round(rad * np.cos(ang), 1), round(rad * np.sin(ang), 1))
