"""Причины решения модели простыми словами: SHAP-вклады → 3–5 главных признаков → шаблонные фразы."""

from __future__ import annotations

import math

import pandas as pd


def fmt_money(x: float) -> str:
    """1 234 567 → «1,2 млн ₽»."""
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "—"
    if abs(x) >= 1e6:
        return f"{x / 1e6:.1f} млн ₽".replace(".", ",")
    if abs(x) >= 1e4:
        return f"{x / 1e3:.0f} тыс. ₽"
    return f"{x:,.0f} ₽".replace(",", " ")


def fmt_duration(minutes: float) -> str:
    """Минуты → «7 минут», «3 часа», «2 дня»."""
    if minutes is None or math.isnan(minutes):
        return "—"
    if minutes < 1:
        return "меньше минуты"
    if minutes < 60:
        m = round(minutes)
        return f"{m} {plural(m, 'минуту', 'минуты', 'минут')}"
    if minutes < 48 * 60:
        h = round(minutes / 60)
        return f"{h} {plural(h, 'час', 'часа', 'часов')}"
    d = round(minutes / 1440)
    return f"{d} {plural(d, 'день', 'дня', 'дней')}"


def plural(n: float, one: str, few: str, many: str) -> str:
    n = abs(int(n))
    if n % 10 == 1 and n % 100 != 11:
        return one
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return few
    return many


def n_dir(n: float, one_adj: str, many_adj: str, many: str | None = None, few_adj: str | None = None) -> str:
    """«1 входящего перевода», «5 входящих переводов» (родительный падеж после «до»)."""
    n = int(round(n))
    if many is None:  # после «до»: всегда родительный падеж
        adj = one_adj if n % 10 == 1 and n % 100 != 11 else many_adj
        return f"{n} {adj} {plural(n, 'перевода', 'переводов', 'переводов')}"
    adj = one_adj if plural(n, 1, 2, 3) == 1 else (few_adj or many_adj)
    return f"{n} {adj} {plural(n, 'перевод', 'перевода', 'переводов')}"


def n_ops(n: float) -> str:
    n = int(round(n or 0))
    return f"{n} {plural(n, 'операция', 'операции', 'операций')}"


def pct(x: float) -> str:
    return f"{round(100 * x)} %"


def n_tx(n: float) -> str:
    n = int(round(n))
    return f"{n} {plural(n, 'перевод', 'перевода', 'переводов')}"


# признак → (группа, понятное название, функция текста(значение, строка признаков))
TEMPLATES: dict[str, tuple[str, str, callable]] = {
    "out_within_10m": ("fast", "Вывод за 10 минут", lambda v, r: f"{pct(v)} поступивших денег ушло дальше в течение 10 минут"),
    "out_within_1h": ("fast", "Вывод за час", lambda v, r: f"{pct(v)} поступивших денег ушло дальше в течение часа"),
    "out_within_24h": ("fast", "Вывод за сутки", lambda v, r: f"{pct(v)} поступивших денег ушло дальше в течение суток"),
    "hold_median_min": ("hold", "Время удержания денег", lambda v, r: f"Деньги лежат на счёте обычно {fmt_duration(v)} до перевода дальше"),
    "hold_min_min": ("hold", "Минимальное время удержания", lambda v, r: "Самый быстрый вывод — меньше чем через минуту после поступления" if v < 1 else f"Самый быстрый вывод — через {fmt_duration(v)} после поступления"),
    "new_in_share": ("strangers", "Доля незнакомых отправителей", lambda v, r: f"{pct(v)} входящих переводов — от людей, с которыми раньше не было операций"),
    "max_new_in_1h": ("burst", "Всплеск переводов от незнакомых", lambda v, r: f"За один час получил {n_tx(v)} от незнакомых лиц"),
    "max_new_in_24h": ("burst", "Всплеск переводов от незнакомых", lambda v, r: f"За сутки получил {n_tx(v)} от незнакомых лиц"),
    "max_new_in_7d": ("burst", "Переводы от незнакомых за неделю", lambda v, r: f"За неделю получил {n_tx(v)} от незнакомых лиц"),
    "max_in_1h": ("burst", "Входящие за час", lambda v, r: f"До {n_dir(v, 'входящего', 'входящих')} за один час"),
    "max_in_24h": ("burst", "Входящие за сутки", lambda v, r: f"До {n_dir(v, 'входящего', 'входящих')} за сутки"),
    "max_in_7d": ("burst", "Входящие за неделю", lambda v, r: f"До {n_dir(v, 'входящего', 'входящих')} за неделю"),
    "max_out_1h": ("burst_out", "Исходящие за час", lambda v, r: f"До {n_dir(v, 'исходящего', 'исходящих')} за один час"),
    "max_out_24h": ("burst_out", "Исходящие за сутки", lambda v, r: f"До {n_dir(v, 'исходящего', 'исходящих')} за сутки"),
    "max_out_7d": ("burst_out", "Исходящие за неделю", lambda v, r: f"До {n_dir(v, 'исходящего', 'исходящих')} за неделю"),
    "in_uniq": ("senders", "Число отправителей", lambda v, r: f"Деньги приходили от {int(v)} разных отправителей"),
    "out_uniq": ("receivers", "Число получателей", lambda v, r: f"Деньги уходили {int(v)} разным получателям"),
    "g_in_deg": ("senders", "Число отправителей-людей", lambda v, r: f"Переводы от {int(v)} разных людей"),
    "g_out_deg": ("receivers", "Число получателей-людей", lambda v, r: f"Переводы {int(v)} разным людям"),
    "transit_ratio": ("transit", "Транзитность", lambda v, r: f"Отправлено дальше {pct(min(v, 1))} от всех поступлений"),
    "p2p_transit": ("transit", "Транзитность переводов", lambda v, r: f"Из денег, полученных от людей, {pct(min(v, 1))} переведено другим людям"),
    "p2p_in_share": ("salary", "Доля переводов от людей", lambda v, r: f"{pct(v)} поступлений — переводы от частных лиц, а не зарплата"),
    "merchant_out_share": ("shops", "Покупки в магазинах", lambda v, r: f"Покупки и платежи — {pct(v)} исходящих операций" if v >= 0.3 else f"Почти не тратит деньги в магазинах: лишь {pct(v)} операций"),
    "salary_in_share": ("salary", "Зарплата и пенсия", lambda v, r: "Получает регулярные выплаты от работодателя или фонда" if v > 0 else "Нет регулярных поступлений вроде зарплаты или пенсии"),
    "max_gap_days": ("dormant", "Простой счёта", lambda v, r: f"Счёт молчал {int(v)} {plural(v, 'день', 'дня', 'дней')}, затем {n_ops(r.get('after_gap_7d', 0))} за неделю"),
    "after_gap_7d": ("dormant", "Активность после простоя", lambda v, r: f"После самого долгого простоя — {n_ops(v)} за неделю"),
    "account_age_days": ("young", "Возраст счёта", lambda v, r: f"Счёт открыт {fmt_duration(v * 1440)} назад"),
    "life_days": ("young", "Период активности", lambda v, r: f"Операции идут только последние {fmt_duration(v * 1440)}"),
    "active_days": ("young", "Дни с операциями", lambda v, r: f"Дней с операциями — всего {int(v)}"),
    "night_share": ("night", "Ночная активность", lambda v, r: f"{pct(v)} операций — ночью"),
    "weekend_share": ("night", "Активность в выходные", lambda v, r: f"{pct(v)} операций — в выходные"),
    "round_in_share": ("round", "Круглые суммы", lambda v, r: f"{pct(v)} входящих — круглые суммы"),
    "in_cnt": ("volume", "Число входящих", lambda v, r: f"Всего {n_dir(v, 'входящий', 'входящих', 'входящих', few_adj='входящих')}"),
    "out_cnt": ("volume", "Число исходящих", lambda v, r: f"Всего {n_dir(v, 'исходящий', 'исходящих', 'исходящих', few_adj='исходящих')}"),
    "in_sum": ("volume", "Сумма поступлений", lambda v, r: f"Поступило {fmt_money(v)}"),
    "out_sum": ("volume", "Сумма списаний", lambda v, r: f"Списано {fmt_money(v)}"),
    "in_avg": ("avg", "Средний входящий перевод", lambda v, r: f"Средний входящий перевод — {fmt_money(v)}"),
    "out_avg": ("avg", "Средний исходящий перевод", lambda v, r: f"Средний исходящий перевод — {fmt_money(v)}"),
    "new_out_share": ("strangers_out", "Новые получатели", lambda v, r: f"{pct(v)} исходящих — новым получателям"),
    "g_chain_in": ("chain", "Участие в цепочках", lambda v, r: f"{n_tx(v)} от счетов, которые сами получили эти деньги меньше часа назад"),
    "g_chain_out": ("chain", "Участие в цепочках", lambda v, r: f"{int(v)} {plural(v, 'раз', 'раза', 'раз')} отправлял деньги тем, кто в течение часа переслал их дальше"),
    "g_susp_nbrs": ("nbrs", "Подозрительные соседи", lambda v, r: f"Связан переводами с {int(v)} подозрительными счетами"),
    "g_susp_nbr_share": ("nbrs", "Доля подозрительных соседей", lambda v, r: f"{pct(v)} контрагентов сами выглядят подозрительно"),
    "g_clustering": ("cluster", "Знакомы ли контрагенты", lambda v, r: "Контрагенты не связаны между собой — у обычных людей знакомые знакомы" if v < 0.05 else f"Контрагенты часто знакомы между собой (связность {pct(v)})"),
    "g_comm_size": ("comm", "Размер окружения", lambda v, r: f"Входит в группу из {int(v)} связанных счетов"),
    "g_comm_susp_share": ("comm", "Подозрительность окружения", lambda v, r: f"В его группе связанных счетов {pct(v)} подозрительных"),
    "g_pagerank": ("pagerank", "Значимость в сети переводов", lambda v, r: f"Через счёт проходит в {v:.1f} раза больше денежного потока, чем через средний".replace(".", ",", 1)),
}


def feature_title(f: str) -> str:
    return TEMPLATES.get(f, ("", f, None))[1]


def reference_ranges(X: pd.DataFrame, low: float = 0.1, high: float = 0.9) -> dict[str, tuple[float, float]]:
    """Обычный диапазон каждого признака по всем проверенным счетам (10-й и 90-й перцентили)."""
    q = X.quantile([low, high])
    return {f: (float(q.at[low, f]), float(q.at[high, f])) for f in X.columns}


# Признаки, которые становятся понятной причиной только начиная с определённого значения
MIN_TO_SHOW = {"max_gap_days": 14, "after_gap_7d": 5, "g_chain_in": 2, "g_chain_out": 2,
               "max_new_in_1h": 3, "max_new_in_24h": 4, "max_new_in_7d": 5}


# Признаки, фразы которых звучат как обвинение: в списке «в пользу клиента» они только путают
# (например, «Отправлено дальше 100 % поступлений»), поэтому там их не показываем
NOT_COUNTER = {
    "transit_ratio", "p2p_transit", "out_within_10m", "out_within_1h", "out_within_24h",
    "new_in_share", "new_out_share", "max_new_in_1h", "max_new_in_24h", "max_new_in_7d",
    "g_chain_in", "g_chain_out", "g_susp_nbrs", "g_susp_nbr_share", "g_comm_susp_share",
    "round_in_share", "night_share", "weekend_share", "in_sum", "out_sum", "in_avg", "out_avg", "g_pagerank",
    "in_uniq", "out_uniq", "g_in_deg", "g_out_deg", "in_cnt", "out_cnt", "after_gap_7d",
    "max_in_1h", "max_in_24h", "max_in_7d", "max_out_1h", "max_out_24h", "max_out_7d",
}


def is_unusual(f: str, val: float, ref: dict | None) -> bool:
    """Значение выходит за обычный для клиентов банка диапазон.

    Причина «за подозрительность» показывается, только если значение действительно необычное:
    иначе в карточку попадали бы фразы вроде «Средний перевод — 8 793 ₽», которые человеку
    ничего не объясняют, хотя модель и учла этот признак.
    """
    if f in MIN_TO_SHOW and val < MIN_TO_SHOW[f]:
        return False
    if not ref or f not in ref:
        return True
    lo, hi = ref[f]
    if math.isnan(lo) or math.isnan(hi) or lo == hi:
        return val != lo
    return val < lo or val > hi


def reasons(row: pd.Series, contrib: pd.Series, k: int = 5, positive: bool = True,
            ref: dict | None = None) -> list[dict]:
    """Главные причины: признаки с наибольшим вкладом (одна фраза на группу признаков).

    ref — обычные диапазоны признаков (см. reference_ranges); для причин подозрительности
    отбрасываются признаки со значениями в пределах нормы.
    """
    c = contrib.sort_values(ascending=not positive)
    out, groups = [], set()
    for f, v in c.items():
        if (positive and v <= 0.05) or (not positive and v >= -0.05):
            break
        if f not in TEMPLATES or (not positive and f in NOT_COUNTER):
            continue
        group, title, fn = TEMPLATES[f]
        if group in groups:
            continue
        val = row.get(f)
        if val is None or (isinstance(val, float) and math.isnan(val)):
            continue
        if positive and not is_unusual(f, float(val), ref):
            continue
        groups.add(group)
        out.append(dict(feature=f, title=title, text=fn(float(val), row), weight=round(float(v), 3)))
        if len(out) >= k:
            break
    return out


def headline(row: pd.Series) -> str | None:
    """Короткая «главная фраза» для карточки, например:
    «Получил 47 переводов от незнакомых лиц за сутки, 95 % вывел в течение 10 минут»."""
    parts = []
    for f, when in [("max_new_in_1h", "за час"), ("max_new_in_24h", "за сутки"), ("max_new_in_7d", "за неделю")]:
        v = row.get(f, 0) or 0
        if v >= 5:
            parts.append(f"Получил {n_tx(v)} от незнакомых лиц {when}")
            break
    for f, when in [("out_within_10m", "10 минут"), ("out_within_1h", "часа")]:
        v = row.get(f, 0) or 0
        if v >= 0.5:
            parts.append(f"{pct(v)} поступлений вывел в течение {when}")
            break
    if not parts:
        return None
    s = ", ".join(parts)
    return s[0].upper() + s[1:]
