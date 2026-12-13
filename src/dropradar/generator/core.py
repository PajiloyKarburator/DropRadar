"""Генератор синтетических переводов: обычные клиенты, «похожие на дропов» честные клиенты
и мошеннические схемы. Схема таблиц совпадает с IBM AML (см. dropradar.schema)."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from dropradar.generator import names
from dropradar.schema import ACCOUNT_COLUMNS, TX_COLUMNS

DAY = 86400
HOUR = 3600
MINUTE = 60
OUR_BANK = "DR-Банк"
OTHER_BANKS = [f"Банк-{i:02d}" for i in range(1, 16)]


@dataclass
class GenParams:
    """Параметры генерации (берутся из config.yaml, секция generator)."""

    seed: int = 42
    n_clients: int = 4000
    n_merchants: int = 120
    n_employers: int = 60
    start: str = "2026-09-01"
    days: int = 75
    drop_share: float = 0.03
    noise: float = 1.0
    patterns: dict = field(
        default_factory=lambda: {
            "fan_in": 0.25, "fan_out": 0.15, "chain": 0.15,
            "multilevel": 0.15, "dormant": 0.15, "camouflage": 0.15,
        }
    )


class World:
    """Состояние генератора: счета и накопленные транзакции.

    Время хранится в секундах от начала периода, в DataFrame переводится в конце.
    """

    def __init__(self, params: GenParams):
        self.p = params
        self.rng = np.random.default_rng(params.seed)
        self.t_end = params.days * DAY
        self.accounts: dict[str, dict] = {}
        self.tx: list[tuple] = []
        # (счёт, с, по): удалить обычные операции счёта в этом интервале (для «спящих» счетов)
        self.removals: list[tuple[str, float, float]] = []
        self.next_network = 1
        self._ext_counter = 0
        self._client_counter = 0

    # ------------------------------------------------------------------ счета
    def add_account(self, account_id: str, kind: str, name: str, bank: str, opened: float,
                    segment: str = "normal") -> str:
        self.accounts[account_id] = dict(
            account_id=account_id, kind=kind, name=name, bank=bank, opened=opened,
            segment=segment, is_drop=False, network_id=-1, role="",
        )
        return account_id

    def new_client(self, opened: float, segment: str = "normal") -> str:
        self._client_counter += 1
        aid = f"40817-{self._client_counter:06d}"
        return self.add_account(aid, "client", names.person_names(self.rng, 1)[0], OUR_BANK,
                                opened, segment)

    def new_external(self, name: str = "Счёт в другом банке") -> str:
        self._ext_counter += 1
        aid = f"EXT-{self._ext_counter:06d}"
        return self.add_account(aid, "external", name, str(self.rng.choice(OTHER_BANKS)),
                                -365 * DAY, "external")

    # ------------------------------------------------------------- транзакции
    def add_tx(self, t: float, src: str, dst: str, amount: float, channel: str = "p2p",
               laundering: int = 0, pattern: str = "") -> None:
        if t < 0 or t >= self.t_end or src == dst:
            return
        self.tx.append((float(t), src, dst, round(float(amount), 2), channel, laundering, pattern))

    # ----------------------------------------------------------------- вывод
    def to_frames(self) -> tuple[pd.DataFrame, pd.DataFrame]:
        start = pd.Timestamp(self.p.start)
        tx = pd.DataFrame(self.tx, columns=["t", "from_account", "to_account", "amount", "channel",
                                            "is_laundering", "pattern"])
        tx = apply_removals(tx, self.removals, time_col="t")
        tx = tx.sort_values("t", kind="stable").reset_index(drop=True)
        tx["timestamp"] = start + pd.to_timedelta(tx["t"].round(), unit="s")
        tx["tx_id"] = np.arange(1, len(tx) + 1)
        banks = {a: v["bank"] for a, v in self.accounts.items()}
        tx["from_bank"] = tx["from_account"].map(banks)
        tx["to_bank"] = tx["to_account"].map(banks)
        tx["currency"] = "RUB"
        tx = tx[TX_COLUMNS]

        acc = pd.DataFrame(list(self.accounts.values()))
        acc["opened"] = (start + pd.to_timedelta(acc["opened"].round(), unit="s")).dt.normalize()
        acc = acc[ACCOUNT_COLUMNS]
        return tx, acc


# ====================================================================== люди
def _daytime(rng: np.random.Generator, n: int) -> np.ndarray:
    """Время суток в секундах: днём и вечером чаще, ночью редко."""
    hours = rng.choice(24, size=n, p=_HOUR_P)
    return hours * HOUR + rng.uniform(0, HOUR, size=n)


_HOUR_W = np.array([0.3, 0.15, 0.1, 0.1, 0.1, 0.2, 0.6, 1.5, 2.5, 3, 3.2, 3.4, 4, 3.6, 3.4, 3.4,
                    3.6, 4.2, 4.6, 4.4, 3.8, 3, 2, 0.9])
_HOUR_P = _HOUR_W / _HOUR_W.sum()


def _round_amount(rng: np.random.Generator, x: float, p_round: float = 0.5) -> float:
    """Часть людей переводит «круглые» суммы."""
    if rng.random() < p_round:
        step = 1000 if x >= 3000 else 100
        return max(step, round(x / step) * step)
    return x


def build_population(w: World) -> dict:
    """Создаёт клиентов, организации, социальные круги и обычную активность."""
    rng, p = w.rng, w.p
    merchants = [w.add_account(f"MRC-{i:04d}", "merchant", n, OUR_BANK if i % 3 else "Банк-01", -3000 * DAY,
                               "merchant")
                 for i, n in enumerate(names.org_names(rng, names.MERCHANTS, p.n_merchants - len(names.UTILITIES)))]
    utilities = [w.add_account(f"UTL-{i:04d}", "merchant", n, "Банк-02", -3000 * DAY, "merchant")
                 for i, n in enumerate(names.UTILITIES)]
    employers = [w.add_account(f"EMP-{i:04d}", "employer", n, str(rng.choice(OTHER_BANKS)), -3000 * DAY,
                               "employer")
                 for i, n in enumerate(names.org_names(rng, names.EMPLOYERS, p.n_employers))]
    pension = w.add_account("EMP-SFR", "employer", "Социальный фонд", "Казначейство", -3000 * DAY, "employer")

    # Клиенты: дата открытия счёта — от 10 лет назад до начала периода
    clients = []
    for _ in range(p.n_clients):
        opened = -rng.uniform(30, 3650) * DAY
        clients.append(w.new_client(opened))

    # Сегменты честных клиентов, похожих на дропов (трудные примеры)
    n = len(clients)
    order = rng.permutation(n)
    k_seller = int(0.03 * p.noise * n)
    k_trader = int(0.015 * p.noise * n)
    k_treasurer = int(0.02 * p.noise * n)
    k_reseller = int(0.012 * p.noise * n)
    k_collector = int(0.015 * p.noise * n)
    k_newcomer = int(0.03 * p.noise * n)
    segs = {}
    for i in order[:k_seller]:
        segs[clients[i]] = "seller"
    for i in order[k_seller:k_seller + k_trader]:
        segs[clients[i]] = "trader"
    for i in order[k_seller + k_trader:k_seller + k_trader + k_treasurer]:
        segs[clients[i]] = "treasurer"
    base = k_seller + k_trader + k_treasurer
    for i in order[base:base + k_reseller]:
        segs[clients[i]] = "reseller"
    base += k_reseller
    for i in order[base:base + k_collector]:
        segs[clients[i]] = "collector"
    base += k_collector
    for i in order[base:base + k_newcomer]:
        segs[clients[i]] = "newcomer"
    for c, s in segs.items():
        w.accounts[c]["segment"] = s

    # Социальные круги 5–30 человек
    circles: list[list[str]] = []
    pool = list(rng.permutation(clients))
    while pool:
        size = int(min(len(pool), rng.integers(5, 31)))
        circles.append(pool[:size])
        pool = pool[size:]
    circle_of = {c: i for i, members in enumerate(circles) for c in members}

    # Общий пул «посторонних» людей из других банков (покупатели, разовые контрагенты)
    strangers = [w.new_external("Счёт в другом банке") for _ in range(600)]
    ctx = dict(strangers=strangers, clients=clients, merchants=merchants, utilities=utilities, employers=employers,
               pension=pension, circles=circles, circle_of=circle_of)
    for c in clients:
        _normal_life(w, c, ctx, t_from=0.0, t_to=w.t_end)
    for c, s in segs.items():
        {"seller": _seller, "trader": _trader, "treasurer": _treasurer, "reseller": _reseller,
         "collector": _collector, "newcomer": _newcomer}[s](w, c, ctx)
    return ctx


def _normal_life(w: World, c: str, ctx: dict, t_from: float, t_to: float, intensity: float = 1.0) -> None:
    """Обычная жизнь клиента: зарплата, покупки, ЖКХ, переводы друзьям, редкие переводы незнакомцам."""
    rng = w.rng
    days = (t_to - t_from) / DAY
    if days <= 0:
        return
    # Доход: зарплата (75 %), пенсия (15 %), без регулярного дохода (10 %)
    r = rng.random()
    monthly = float(rng.lognormal(np.log(65000), 0.45))
    income_total = 0.0
    if r < 0.9:
        src = ctx["employers"][rng.integers(len(ctx["employers"]))] if r < 0.75 else ctx["pension"]
        pays = [(5, 0.4), (20, 0.6)] if r < 0.75 else [(rng.integers(3, 25), 0.45)]
        for m in range(int(t_from // (30 * DAY)) - 1, int(t_to // (30 * DAY)) + 2):
            ms = m * 30 * DAY
            for day, share in pays:
                t = ms + (day - 1) * DAY + rng.uniform(8, 13) * HOUR
                if t_from <= t < t_to:
                    amt = monthly * share * rng.uniform(0.95, 1.05)
                    w.add_tx(t, src, c, amt, "salary")
                    income_total += amt
    # Покупки: число по Пуассону, суммы подгоняются под 60–100 % дохода
    n_buy = rng.poisson(0.7 * intensity * days)
    if n_buy:
        amounts = rng.lognormal(np.log(700), 0.9, size=n_buy)
        if income_total > 0:
            amounts *= income_total * rng.uniform(0.45, 0.8) / amounts.sum()
        t = t_from + rng.integers(0, int(days), size=n_buy) * DAY + _daytime(rng, n_buy)
        favs = rng.choice(len(ctx["merchants"]), size=rng.integers(3, 9), replace=False)
        for ti, a in zip(t, amounts, strict=False):
            m = ctx["merchants"][favs[rng.integers(len(favs))]] if rng.random() < 0.85 else \
                ctx["merchants"][rng.integers(len(ctx["merchants"]))]
            w.add_tx(ti, c, m, max(50, a), "card")
    # ЖКХ и связь раз в месяц
    for u in rng.choice(ctx["utilities"], size=rng.integers(1, 3), replace=False):
        amt = float(rng.uniform(600, 7000))
        for m in range(int(days // 30) + 1):
            t = t_from + m * 30 * DAY + rng.uniform(8, 16) * DAY
            w.add_tx(t, c, u, amt * rng.uniform(0.9, 1.1), "card")
    # Переводы внутри круга: 2–4 близких человека и остальные реже
    circle = ctx["circles"][ctx["circle_of"][c]] if c in ctx["circle_of"] else []
    others = [x for x in circle if x != c]
    if others:
        close = list(rng.choice(others, size=min(len(others), rng.integers(2, 5)), replace=False))
        n_p2p = rng.poisson(0.12 * intensity * days)
        for _ in range(n_p2p):
            dst = close[rng.integers(len(close))] if rng.random() < 0.8 else others[rng.integers(len(others))]
            t = t_from + rng.uniform(0, days) * DAY
            w.add_tx(t, c, dst, _round_amount(rng, float(rng.lognormal(np.log(2500), 0.9))), "p2p")
    # Свой счёт в другом банке (25 % клиентов): переводы раз в 2–4 недели
    if rng.random() < 0.25:
        own = w.new_external("Собственный счёт в другом банке")
        for t in np.arange(t_from + rng.uniform(0, 14) * DAY, t_to, rng.uniform(14, 28) * DAY):
            if rng.random() < 0.5:
                w.add_tx(t, c, own, _round_amount(rng, float(rng.lognormal(np.log(10000), 0.6)), 0.8), "p2p")
            else:
                w.add_tx(t, own, c, _round_amount(rng, float(rng.lognormal(np.log(10000), 0.6)), 0.8), "p2p")
    # Редкие переводы незнакомцам (продажа вещей, оплата услуг частнику)
    for _ in range(rng.poisson(0.01 * days)):
        t = t_from + rng.uniform(0, days) * DAY
        dst = ctx["clients"][rng.integers(len(ctx["clients"]))]
        w.add_tx(t, c, dst, _round_amount(rng, float(rng.lognormal(np.log(3000), 0.8))), "p2p")


def _seller(w: World, c: str, ctx: dict) -> None:
    """Продавец на сайте объявлений / самозанятый: много входящих от незнакомцев,
    вывод накопленного на свой счёт раз в 1–3 дня (у части продавцов — быстро)."""
    rng = w.rng
    own = w.new_external("Собственный счёт в другом банке")
    fast = rng.random() < 0.45
    t = rng.uniform(0, 3) * DAY
    acc = 0.0
    next_out = t + rng.uniform(1, 3) * DAY
    while t < w.t_end:
        t += rng.exponential(DAY / rng.uniform(1, 5))
        payer = ctx["clients"][rng.integers(len(ctx["clients"]))] if rng.random() < 0.5 else             ctx["strangers"][rng.integers(len(ctx["strangers"]))]
        amt = _round_amount(rng, float(rng.lognormal(np.log(3500), 0.9)), 0.6)
        w.add_tx(t, payer, c, amt, "p2p")
        acc += amt
        if fast and rng.random() < 0.5:
            w.add_tx(t + rng.uniform(20, 120) * MINUTE, c, own, acc * rng.uniform(0.7, 0.95), "p2p")
            acc = 0
        elif t > next_out:
            w.add_tx(t + rng.uniform(1, 10) * HOUR, c, own, acc * rng.uniform(0.6, 0.9), "p2p")
            acc = 0
            next_out = t + rng.uniform(1, 3) * DAY


def _trader(w: World, c: str, ctx: dict) -> None:
    """Перекладывает деньги между своими счетами (вклады, брокер): быстрый транзит,
    но всего 1–2 постоянных контрагента."""
    rng = w.rng
    a, b = w.new_external("Брокерский счёт"), w.new_external("Собственный счёт в другом банке")
    t = rng.uniform(0, 5) * DAY
    while t < w.t_end:
        amt = _round_amount(rng, float(rng.lognormal(np.log(40000), 0.8)), 0.8)
        src, dst = (a, b) if rng.random() < 0.5 else (b, a)
        w.add_tx(t, src, c, amt, "p2p")
        w.add_tx(t + rng.uniform(3, 60) * MINUTE, c, dst, amt * rng.uniform(0.95, 1.0), "p2p")
        t += rng.uniform(1, 6) * DAY


def _treasurer(w: World, c: str, ctx: dict) -> None:
    """«Казначей» компании друзей: собирает деньги с круга (подарок, поездка) и оплачивает."""
    rng = w.rng
    circle = [x for x in ctx["circles"][ctx["circle_of"][c]] if x != c]
    if len(circle) < 3:
        return
    for _ in range(rng.integers(1, 4)):
        t0 = rng.uniform(0, w.p.days - 3) * DAY
        payers = rng.choice(circle, size=min(len(circle), rng.integers(4, 12)), replace=False)
        total = 0.0
        for x in payers:
            amt = _round_amount(rng, float(rng.uniform(500, 3000)), 0.9)
            w.add_tx(t0 + rng.uniform(0, 30) * HOUR, x, c, amt, "p2p")
            total += amt
        dst = ctx["merchants"][rng.integers(len(ctx["merchants"]))]
        w.add_tx(t0 + rng.uniform(30, 60) * HOUR, c, dst, total * rng.uniform(0.9, 1.0), "card")


def apply_removals(tx: pd.DataFrame, removals: list[tuple], time_col: str = "t") -> pd.DataFrame:
    """Убирает обычные (не мошеннические) операции счёта в заданных интервалах."""
    if not removals:
        return tx
    drop = np.zeros(len(tx), dtype=bool)
    legit = tx["is_laundering"].to_numpy() == 0
    for acc, t_from, t_to in removals:
        t = tx[time_col]
        involved = (tx["from_account"] == acc) | (tx["to_account"] == acc)
        drop |= (involved & (t >= t_from) & (t < t_to)).to_numpy() & legit
    return tx.loc[~drop]


def _reseller(w: World, c: str, ctx: dict) -> None:
    """Организатор совместных покупок / перепродавец билетов: время от времени собирает деньги
    с десятков незнакомых людей и быстро переводит поставщику. Честный, но очень похож на дропа."""
    rng = w.rng
    supplier = w.new_external("Счёт поставщика в другом банке")
    for _ in range(rng.integers(1, 4)):
        t0 = rng.uniform(0, w.p.days - 2) * DAY
        n = int(rng.integers(5, 25))
        times = np.sort(t0 + rng.uniform(0, rng.uniform(2, 30) * HOUR, size=n))
        total = 0.0
        for t in times:
            payer = ctx["clients"][rng.integers(len(ctx["clients"]))] if rng.random() < 0.5 else                 ctx["strangers"][rng.integers(len(ctx["strangers"]))]
            amt = _round_amount(rng, float(rng.lognormal(np.log(4000), 0.6)), 0.5)
            w.add_tx(t, payer, c, amt, "p2p")
            total += amt
            if rng.random() < 0.25:
                w.add_tx(t + rng.uniform(10, 90) * MINUTE, c, supplier, total * rng.uniform(0.85, 1.0), "p2p")
                total = 0.0
        if total:
            w.add_tx(times[-1] + rng.uniform(10, 180) * MINUTE, c, supplier, total * rng.uniform(0.85, 1.0), "p2p")


def _collector(w: World, c: str, ctx: dict) -> None:
    """Сборщик взносов (председатель ТСЖ или гаражного кооператива, тренер детской секции):
    регулярно получает деньги от многих малознакомых людей за пару часов и почти сразу
    переводит их одним платежом организации в другом банке. Честный клиент, но по форме
    связей очень похож на дропа-сборщика."""
    rng = w.rng
    org = w.new_external("Счёт организации в другом банке")
    t0 = rng.uniform(0, 20) * DAY
    while t0 < w.t_end:
        n = int(rng.integers(4, 20))
        times = np.sort(t0 + rng.uniform(0, rng.uniform(1, 8) * HOUR, size=n))
        total = 0.0
        for t in times:
            payer = ctx["clients"][rng.integers(len(ctx["clients"]))] if rng.random() < 0.6 else \
                ctx["strangers"][rng.integers(len(ctx["strangers"]))]
            amt = _round_amount(rng, float(rng.lognormal(np.log(4000), 0.8)), 0.7)
            w.add_tx(t, payer, c, amt, "p2p")
            total += amt
        w.add_tx(times[-1] + rng.uniform(5, 90) * MINUTE, c, org, total * rng.uniform(0.9, 1.0), "p2p")
        t0 += rng.uniform(15, 40) * DAY


def _newcomer(w: World, c: str, ctx: dict) -> None:
    """Новый клиент: счёт открыт недавно (уже в течение периода), операций пока мало.
    По «молодости» счёта похож на свежего дропа, но живёт обычной жизнью."""
    rng = w.rng
    opened = rng.uniform(-20, w.p.days - 10) * DAY
    w.accounts[c]["opened"] = opened
    # Всё, что генератор успел создать до открытия счёта, убираем
    w.removals.append((c, -1e12, max(0.0, opened)))
