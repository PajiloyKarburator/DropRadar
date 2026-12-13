"""Мошеннические схемы: веер на вход, веер на выход, цепочка, многоуровневая сеть,
спящий счёт и маскировка. Каждая схема получает свой network_id."""

from __future__ import annotations

import numpy as np

from dropradar.generator.core import DAY, HOUR, MINUTE, World, _normal_life, _round_amount

PATTERN_TITLES = {
    "fan_in": "Веер на вход",
    "fan_out": "Веер на выход",
    "chain": "Цепочка",
    "multilevel": "Многоуровневая сеть",
    "dormant": "Спящий счёт",
    "camouflage": "Маскировка",
}

PATTERN_DESCRIPTIONS = {
    "fan_in": "Много пострадавших переводят деньги одному дропу, он почти сразу отправляет их дальше.",
    "fan_out": "Дроп получает крупную сумму и за минуты раскидывает её по множеству счетов.",
    "chain": "Деньги проходят через 3–6 счетов подряд с задержкой в несколько минут.",
    "multilevel": "Дропы первого уровня собирают деньги жертв и передают дропам второго уровня, те выводят.",
    "dormant": "Счёт долго молчал, а потом внезапно начал пропускать через себя чужие деньги.",
    "camouflage": "Дроп живёт обычной жизнью (зарплата, покупки) и между делом пропускает чужие деньги.",
}


class SchemeBuilder:
    """Добавляет мошеннические схемы в мир генератора."""

    def __init__(self, w: World, ctx: dict):
        self.w = w
        self.rng = w.rng
        self.ctx = ctx
        self.used: set[str] = set()

    # ---------------------------------------------------------------- участники
    def _free_client(self, plain_only: bool = True) -> str:
        """Существующий клиент, ещё не задействованный в схемах."""
        clients = self.ctx["clients"]
        for _ in range(1000):
            c = clients[self.rng.integers(len(clients))]
            acc = self.w.accounts[c]
            if c in self.used or acc["is_drop"]:
                continue
            if plain_only and acc["segment"] != "normal":
                continue
            self.used.add(c)
            return c
        raise RuntimeError("Не осталось свободных клиентов для схемы")

    def recruit(self, t0: float, net: int, role: str, fresh: bool | None = None) -> str:
        """Дроп: либо свежий счёт, открытый незадолго до схемы, либо существующий клиент."""
        if fresh is None:
            fresh = self.rng.random() < 0.35
        if fresh:
            opened = t0 - self.rng.uniform(2, 30) * DAY
            c = self.w.new_client(opened)
            self.ctx["clients"].append(c)
            self.used.add(c)
            # Немного «обычных» операций, чтобы счёт не был совсем пустым
            _normal_life(self.w, c, self.ctx, max(0.0, opened), self.w.t_end, intensity=0.25)
        else:
            c = self._free_client()
        acc = self.w.accounts[c]
        acc.update(is_drop=True, network_id=net, role=role, segment="drop")
        return c

    def victim(self) -> str:
        """Пострадавший: клиент нашего банка или счёт в другом банке."""
        if self.rng.random() < 0.5:
            clients = self.ctx["clients"]
            for _ in range(100):
                c = clients[self.rng.integers(len(clients))]
                if not self.w.accounts[c]["is_drop"]:
                    return c
        return self.w.new_external("Счёт в другом банке")

    def cashout(self, net: int, k: int) -> list[str]:
        """Счета вывода (обнал) в других банках."""
        out = []
        for _ in range(k):
            e = self.w.new_external("Счёт для вывода в другом банке")
            self.w.accounts[e].update(network_id=net, role="вывод")
            out.append(e)
        return out

    def _victim_amount(self, scale: float = 1.0) -> float:
        # Суммы пострадавших пересекаются с обычными переводами между людьми: по одной сумме
        # дропа не отличить, решают скорость транзита и структура связей
        return _round_amount(self.rng, float(self.rng.lognormal(np.log(4500 * scale), 0.9)), 0.6)

    def _tx(self, t, src, dst, amt, pattern):
        self.w.add_tx(t, src, dst, amt, "p2p", 1, pattern)

    # -------------------------------------------------------------- приёмы
    def _collect_and_forward(self, drop: str, n_victims: int, t0: float, span: float, dsts: list[str],
                             delay: tuple[float, float], share: tuple[float, float], pattern: str,
                             batch: tuple[int, int] = (2, 5), amount_scale: float = 1.0) -> float:
        """Жертвы переводят дропу, он пачками пересылает дальше. Возвращает время последнего вывода."""
        rng = self.rng
        times = np.sort(t0 + rng.uniform(0, span, size=n_victims))
        acc, cnt, last = 0.0, 0, t0
        k = rng.integers(*batch)
        for i, t in enumerate(times):
            amt = self._victim_amount(amount_scale)
            self._tx(t, self.victim(), drop, amt, pattern)
            acc += amt
            cnt += 1
            if cnt >= k or i == n_victims - 1:
                tout = t + rng.uniform(*delay)
                self._tx(tout, drop, dsts[rng.integers(len(dsts))], acc * rng.uniform(*share), pattern)
                last = max(last, tout)
                acc, cnt, k = 0.0, 0, rng.integers(*batch)
        return last

    # -------------------------------------------------------------- схемы
    def fan_in(self, t0: float, net: int, n_victims: int | None = None) -> None:
        rng = self.rng
        drop = self.recruit(t0, net, "сборщик")
        span = rng.uniform(1, 3) * HOUR if rng.random() < 0.7 else rng.uniform(6, 20) * HOUR
        if n_victims is None:
            n_victims = int(rng.integers(3, 41))
        self._collect_and_forward(drop, n_victims, t0, span,
                                  self.cashout(net, int(rng.integers(1, 4))),
                                  (2 * MINUTE, rng.uniform(20, 240) * MINUTE), (0.85, 0.98), "fan_in")

    def fan_out(self, t0: float, net: int) -> None:
        rng = self.rng
        drop = self.recruit(t0, net, "распределитель")
        outs = self.cashout(net, int(rng.integers(5, 16)))
        t = t0
        for _ in range(rng.integers(1, 4)):
            amt = _round_amount(rng, float(rng.uniform(60_000, 400_000)), 0.8)
            self._tx(t, self.victim(), drop, amt, "fan_out")
            parts = rng.dirichlet(np.ones(len(outs))) * amt * rng.uniform(0.93, 0.98)
            tt = t + rng.uniform(3, 10) * MINUTE
            for dst, part in zip(outs, parts, strict=False):
                self._tx(tt, drop, dst, part, "fan_out")
                tt += rng.uniform(1, 6) * MINUTE
            t += rng.uniform(2, 10) * HOUR

    def chain(self, t0: float, net: int) -> None:
        rng = self.rng
        n = int(rng.integers(3, 7))
        drops = [self.recruit(t0, net, "звено цепочки") for _ in range(n)]
        final = self.cashout(net, 1)[0]
        for _ in range(rng.integers(1, 4)):  # несколько «прогонов» по одной цепочке
            amt, t = 0.0, t0
            for _ in range(rng.integers(1, 6)):
                a = self._victim_amount(2.0)
                self._tx(t, self.victim(), drops[0], a, "chain")
                amt += a
                t += rng.uniform(2, 20) * MINUTE
            for i in range(n):
                t += rng.uniform(5, 40) * MINUTE
                amt *= rng.uniform(0.95, 0.99)
                self._tx(t, drops[i], drops[i + 1] if i + 1 < n else final, amt, "chain")
            t0 += rng.uniform(4, 30) * HOUR

    def multilevel(self, t0: float, net: int) -> None:
        rng = self.rng
        l2 = [self.recruit(t0, net, "дроп 2-го уровня") for _ in range(rng.integers(1, 3))]
        l1 = [self.recruit(t0, net, "дроп 1-го уровня") for _ in range(rng.integers(3, 7))]
        outs = self.cashout(net, int(rng.integers(1, 4)))
        incoming: dict[str, list[tuple[float, float]]] = {d: [] for d in l2}
        for d in l1:
            start = t0 + rng.uniform(0, 3) * HOUR
            times = np.sort(start + rng.uniform(0, rng.uniform(1, 4) * HOUR, size=rng.integers(5, 16)))
            acc = 0.0
            for i, t in enumerate(times):
                a = self._victim_amount()
                self._tx(t, self.victim(), d, a, "multilevel")
                acc += a
                if (i + 1) % 3 == 0 or i == len(times) - 1:
                    tout = t + rng.uniform(10, 30) * MINUTE
                    tgt = l2[rng.integers(len(l2))]
                    sent = acc * rng.uniform(0.92, 0.98)
                    self._tx(tout, d, tgt, sent, "multilevel")
                    incoming[tgt].append((tout, sent))
                    acc = 0.0
        for d, items in incoming.items():
            items.sort()
            acc = 0.0
            for i, (t, a) in enumerate(items):
                acc += a
                if (i + 1) % 3 == 0 or i == len(items) - 1:
                    self._tx(t + rng.uniform(15, 60) * MINUTE, d, outs[rng.integers(len(outs))],
                             acc * rng.uniform(0.95, 0.99), "multilevel")
                    acc = 0.0

    def dormant(self, t0: float, net: int) -> None:
        rng = self.rng
        drop = self.recruit(t0, net, "спящий счёт", fresh=False)
        # Счёт «замолкает» за 35–60 дней до всплеска и после него обычной жизни нет
        self.w.removals.append((drop, t0 - rng.uniform(35, 60) * DAY, self.w.t_end + 1))
        self._collect_and_forward(drop, int(rng.integers(6, 35)), t0, rng.uniform(2, 12) * HOUR,
                                  self.cashout(net, int(rng.integers(1, 3))),
                                  (3 * MINUTE, rng.uniform(25, 180) * MINUTE), (0.9, 0.98), "dormant")

    def camouflage(self, t0: float, net: int, episodes: int | None = None) -> None:
        """Замаскированный дроп: обычная жизнь и между делом 1–3 эпизода приёма чужих денег
        с выводом через несколько часов. Самая трудная для поиска схема."""
        rng = self.rng
        drop = self.recruit(t0, net, "замаскированный дроп", fresh=False)
        outs = self.cashout(net, int(rng.integers(1, 3)))
        if episodes is None:
            episodes = int(rng.integers(1, 4))
        t = t0
        for _ in range(episodes):
            self._collect_and_forward(drop, int(rng.integers(4, 14)), t, rng.uniform(6, 30) * HOUR, outs,
                                      (20 * MINUTE, 180 * MINUTE), (0.7, 0.92), "camouflage", batch=(1, 4),
                                      amount_scale=0.7)
            # Между делом — обычные покупки, чтобы выглядеть как все
            for _ in range(rng.integers(2, 6)):
                m = self.ctx["merchants"][rng.integers(len(self.ctx["merchants"]))]
                self.w.add_tx(t + rng.uniform(0, 30) * HOUR, drop, m, float(rng.lognormal(np.log(900), 0.6)), "card")
            t += rng.uniform(1.5, 3) * DAY

    def run(self, pattern: str, t0: float, net: int | None = None) -> int:
        """Добавляет схему, возвращает её network_id."""
        if net is None:
            net = self.w.next_network
        self.w.next_network = max(self.w.next_network, net + 1)
        getattr(self, pattern)(t0, net)
        return net


def add_schemes(w: World, ctx: dict) -> None:
    """Добавляет схемы, пока доля дропов не достигнет drop_share."""
    rng, p = w.rng, w.p
    pats = list(p.patterns)
    probs = np.array([p.patterns[k] for k in pats], dtype=float)
    probs /= probs.sum()
    target = int(p.drop_share * p.n_clients)
    sb = SchemeBuilder(w, ctx)
    n_drops = 0
    while n_drops < target:
        pattern = pats[rng.choice(len(pats), p=probs)]
        # У «спящего» счёта молчание должно уместиться в данные
        lo = 40 if pattern == "dormant" and p.days > 45 else 1
        t0 = rng.uniform(lo, p.days - 2) * DAY
        sb.run(pattern, t0)
        n_drops = sum(1 for a in w.accounts.values() if a["is_drop"])
