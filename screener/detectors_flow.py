"""FLOW · диспетчер семейства. Один сигнал на монету.

Контекст считается один раз, подкейсы прогоняются по нему,
сильнейший становится вердиктом.
"""
# Слой: контроллер — FLOW: диспетчер семейства, один сигнал на монету

from __future__ import annotations

import math
# Медиана из stdlib, а не из analytics_indicators: детекторы не
# зависят от analytics, и заводить зависимость ради одной функции,
# которая есть в стандартной библиотеке, не стоит.
from statistics import median
from dataclasses import asdict, dataclass, field

from core_binance import (
    K_CLOSE,
    K_CLOSE_TIME,
    K_HIGH,
    K_LOW,
    K_OPEN,
    K_OPEN_TIME,
    K_QUOTE_VOLUME,
    K_TAKER_BUY_QUOTE,
    K_TRADES,
    K_VOLUME,
    get_funding_history,
    get_oi_history,
    klines_1d,
    klines_1w,
)
from detectors_flow_config import (
    AGG_SCALES,
    CAP_CHURN,
    CAP_DORMANT,
    CAP_FUEL,
    CAP_HIDDEN,
    CAP_LEVERAGE,
    CAP_SPRING,
    CAP_TAKER,
    CYCLE_COMPLETE_X,
    FLOW_MAX_SCORE,
    FLOW_RAW_FLOOR,
    FLOW_MIN_SCORE,
    HORIZON_AMP_GAIN,
    HORIZON_BARS_AHEAD,
    MIN_BARS,
)
from detectors_flow_config import cycle_done
from detectors_flow_core import Bar, FlowContext, build_context
from detectors_flow_signal import SubcaseSignal
from analytics_momentum import oi_cycle

import detectors_flow_hidden as flow_hidden
import detectors_flow_fuel as flow_fuel
import detectors_flow_churn as flow_churn
import detectors_flow_spring as flow_spring
import detectors_flow_taker as flow_taker
import detectors_flow_leverage as flow_leverage
import detectors_flow_dormant as flow_dormant

# Нижняя точка шкалы семейства. Согласована со scoring.py:
# отображение 45..100 → 14..34, ниже 45 даёт отрицательный вклад.
MIN_SCORE = FLOW_MIN_SCORE

# Порог на СЫРОЙ шкале подкейса. Отдельное имя, и это принципиально:
# raw и score живут в разных шкалах, и раньше порог проверялся уже
# после приведения — то есть не проверялся вовсе.
# Нижняя граница растяжки. Порогом отбора не является — см. конфиг.
RAW_FLOOR = FLOW_RAW_FLOOR

_RUNNERS = (
    flow_hidden,
    flow_fuel,
    flow_churn,
    flow_spring,
    flow_taker,
    flow_leverage,
    flow_dormant,
)

NETWORK_CASES = frozenset({"flow_leverage"})

CASE_PRIORITY = {
    # Спячка выше всех: она единственная описывает состояние ДО
    # движения, а вся шкала приоритетов ради этого и заведена.
    # Если на монете видно и спячку, и что-то ещё — «ещё» это уже
    # начавшееся движение, и представлять монету должно не оно.
    "flow_dormant": 5,
    "flow_hidden": 4,
    "flow_spring": 3,
    "flow_churn": 2,
    "flow_taker": 1,
    "flow_fuel": 1,
    "flow_leverage": 1,
    "none": 0,
}

CASE_CAP = {
    "flow_dormant": CAP_DORMANT,
    "flow_hidden": CAP_HIDDEN,
    "flow_spring": CAP_SPRING,
    "flow_churn": CAP_CHURN,
    "flow_taker": CAP_TAKER,
    "flow_fuel": CAP_FUEL,
    "flow_leverage": CAP_LEVERAGE,
}

TIE_MARGIN = 5
CONFIRM_BONUS = 6
CONFIRM_MIN_RAW = 35

_HEADS = {
    "flow_dormant": "Спячка",
    "flow_hidden": "Скрытый набор",
    "flow_spring": "Пружина",
    "flow_churn": "Поглощение на уровне",
    "flow_taker": "Смена агрессора",
    "flow_fuel": "Карта предложения",
    "flow_leverage": "Перекос в плече",
}

_TAILS = {
    "flow_hidden": "скрытым набором",
    "flow_spring": "сжатием",
    "flow_churn": "поглощением на уровне",
    "flow_taker": "сменой агрессора",
    "flow_fuel": "снятым предложением сверху",
    "flow_leverage": "перегруженностью шортов",
}


@dataclass
class FlowSignal:
    """Публичный сигнал семейства. Один на монету.

    Контракт с candidate.py: detected, score, case, strength_label,
    horizon_days, verdict, zone_price, stop_hint, target_hint,
    to_dict(). Поля не меняются при добавлении новых подкейсов —
    воронку править больше не нужно.
    """

    symbol: str = ""
    detected: bool = False
    score: int = 0
    case: str = "none"
    strength_label: str = ""
    horizon_days: int = 0
    horizon_tf: str = ""
    horizon_readable: bool = False

    # Уровни для построителя стратегии (Э-8). Раньше зона входа
    # оставалась внутри parts, а candidate.py её не читал: план
    # сделки строился по общей ветке, R:R выходил 1:0.0 у всех.
    zone_price: float = 0.0
    stop_hint: float = 0.0
    target_hint: float = 0.0

    cases: dict = None
    verdict: str = ""
    parts: list[dict] = field(default_factory=list)
    context: dict = field(default_factory=dict)
    # Подкейс упал: исключение, имя → тип и текст.
    failures: dict = field(default_factory=dict)
    # Подкейс отказался: фигура не собралась, имя → причина.
    #
    # Отдельно от failures намеренно. «Упал» и «посмотрел и не нашёл» —
    # разные состояния, и складывать их в одно поле значит повторить
    # ровно ту ошибку, против которой заведён раздел 0: неизвестное
    # начинает выглядеть как проверенное. Пока hidden падал на каждом
    # отказе, различить их было нельзя вообще.
    rejects: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.cases is None:
            self.cases = {}

    @property
    def has_levels(self) -> bool:
        return self.zone_price > 0 and self.stop_hint > 0

    def to_dict(self) -> dict:
        return asdict(self)


# ─────────────────────────────────────────────────────────────
# Загрузка баров
# ─────────────────────────────────────────────────────────────
def _load_bars(symbol: str) -> list[Bar]:
    """Дневки Binance → бары ядра.

    Заполнение последнего бара считается ПО ВРЕМЕНИ, а не по факту
    присутствия в ряду. Иначе величина вырождается в константу:
    последний бар есть всегда, и вся ветка нормировки неполного бара
    становится мёртвой, внешне неотличимой от рабочей.
    """
    raw = klines_1d(symbol)
    if not raw:
        return []

    import time
    now_ms = time.time() * 1000.0

    out: list[Bar] = []
    for k in raw:
        try:
            o = float(k[K_OPEN])
            h = float(k[K_HIGH])
            lo = float(k[K_LOW])
            c = float(k[K_CLOSE])
            quote = float(k[K_QUOTE_VOLUME])
            buy = float(k[K_TAKER_BUY_QUOTE])
            trades = float(k[K_TRADES])
            t_open = float(k[K_OPEN_TIME])
            t_close = float(k[K_CLOSE_TIME])
        except (TypeError, ValueError, IndexError):
            continue

        if c <= 0 or quote <= 0:
            continue

        span = t_close - t_open
        if span > 0 and now_ms < t_close:
            fill = max(0.0, min(1.0, (now_ms - t_open) / span))
        else:
            fill = 1.0

        buy = min(buy, quote)
        out.append(
            Bar(
                ts=int(t_open),
                open=o,
                high=h,
                low=lo,
                close=c,
                volume=quote,
                buy_volume=buy,
                sell_volume=max(0.0, quote - buy),
                trades=trades,
                fill=fill,
            )
        )

    return out


def _life_span(symbol: str) -> tuple[float, float]:
    """Пик всей жизни контракта и минимум до него — по неделькам.

    Зачем: окно DropContext ограничено BOTTOM_LOOKBACK_DAYS, и монета
    с листинговым пиком старше окна выглядит «без цикла» — growth_x ≈ 1
    при том, что цикл был (HEMI). Недельные свечи покрывают всю жизнь
    контракта (LIMIT_1W = 200 недель ≈ 1400 дней), и метрики уже
    загрузили их для ATH: ряд лежит в RunCache, сети здесь ноль.

    Тонкость с пиком на ПЕРВОЙ неделе (листинговый памп): недельный
    low этой недели хронологически чаще стоит ПОСЛЕ пика — взять его
    значило бы мерить падение под видом роста. Точкой «до» для
    пиковой недели служит её открытие; недели до пиковой участвуют
    своими low как обычно.

    (0, 0) — «жизни не видели»: недельки пусты или ряд слишком
    короток. Ноль отличим от измеренной единицы, слой в DropContext
    останется честно пустым.
    """
    kl = klines_1w(symbol)
    if not kl or len(kl) < 2:
        return 0.0, 0.0

    highs: list[float] = []
    lows: list[float] = []
    opens: list[float] = []
    for k in kl:
        try:
            highs.append(float(k[K_HIGH]))
            lows.append(float(k[K_LOW]))
            opens.append(float(k[K_OPEN]))
        except (TypeError, ValueError, IndexError):
            highs.append(0.0)
            lows.append(0.0)
            opens.append(0.0)

    if not highs or max(highs) <= 0:
        return 0.0, 0.0

    peak_idx = max(range(len(highs)), key=lambda i: highs[i])
    cand = [v for v in lows[:peak_idx] if v > 0]
    if opens[peak_idx] > 0:
        cand.append(opens[peak_idx])
    low_before = min(cand, default=0.0)
    return highs[peak_idx], low_before


def _cycle_up_x(ctx: FlowContext) -> float:
    """Во сколько раз цена ушла от дна цикла.

    Дно берётся из DropContext (окно BOTTOM_LOOKBACK_DAYS), а не из
    метрик: там up_from_low считается по окну в 60 дней, и у монеты,
    которая уже поехала, локальное дно уползает вверх следом за
    ценой — кратность выходит заниженной ровно у тех, кого правило
    должно ловить.

    Ноль означает «дна не нашли»: величины нет, и потребитель обязан
    отличать это от единицы. Порог, сработавший на нуле, выбросил бы
    монету, про которую мы ничего не знаем.
    """
    bottom = float(ctx.drop.bottom_price or 0.0)
    if bottom <= 0 or ctx.price <= 0:
        return 0.0
    return ctx.price / bottom


def _life_vwap(symbol: str) -> dict:
    """VWAP всей жизни контракта и дистанция цены до него (И-3).

    Средний безубыток всего капитала, прошедшего через монету: на
    разборе BLESS апрельский вынос умер ровно на этой линии, и
    крупнейшая агрессивная продажа истории легла на касание. Считается
    по тем же недельным свечам, что _life_span, — ряд уже в RunCache,
    сети ноль.

    VWAP = Σ(quote) / Σ(base): quote-объём свечи и есть Σ(цена·штуки)
    внутри неё, поэтому отношение двух сумм даёт средневзвешенную цену
    без выбора, какой ценой представлять бар.

    Пустой словарь — «жизни не видели», как у остальных life-величин.
    VWAP волн (rally_vwap из И-3) сюда не входит: он требует вершин
    разгонов из _count_rallies, а менять её сигнатуру без потребителя
    не стоит — она недавно чинена после кортежей разной длины.
    """
    kl = klines_1w(symbol)
    if not kl or len(kl) < 2:
        return {}

    quote = 0.0
    base = 0.0
    last_close = 0.0
    for k in kl:
        try:
            quote += float(k[K_QUOTE_VOLUME])
            base += float(k[K_VOLUME])
            c = float(k[K_CLOSE])
        except (TypeError, ValueError, IndexError):
            continue
        if c > 0:
            last_close = c

    if quote <= 0 or base <= 0:
        return {}

    vwap = quote / base
    out = {"vwap": round(vwap, 10)}
    if last_close > 0 and vwap > 0:
        out["dist_pct"] = round((last_close / vwap - 1) * 100, 1)
    return out


def _funding_stats(symbol: str) -> dict:
    """Фандинг рядом, а не точкой (И-2).

    Точка ставки не значит почти ничего: на разборе BLESS текущее
    значение породило теорию перекоса, которую история из месяца
    опровергла за секунду. Значение имеют форма ряда: медианы окон,
    доля отрицательных ставок, стрик одного знака. drift — сдвиг
    короткой медианы против длинной — ранний признак конца баланса,
    ЕСЛИ цена при этом плоская; плоскость цены здесь не проверяется,
    она уже есть в пейлоаде, складывать величины — дело читателя.

    Единицы — проценты за интервал, интервалов три в сутки:
    med7 — медиана ~7 дней (21 ставка), med30 — всей доступной
    истории (лимит Binance 100 ставок ≈ 33 дня). streak — знаковый:
    +N подряд положительных, −N подряд отрицательных, 0 если
    последняя ставка нулевая. Пустой словарь — истории меньше
    двух суток.
    """
    hist = get_funding_history(symbol, limit=100)
    rates: list[float] = []
    for r in hist or []:
        try:
            rates.append(float(r.get("fundingRate", 0)) * 100)
        except (TypeError, ValueError, AttributeError):
            continue
    if len(rates) < 6:
        return {}

    med7 = median(rates[-21:])
    med30 = median(rates[-90:])
    tail = rates[-90:]
    neg_share = sum(1 for r in tail if r < 0) / len(tail)

    streak = 0
    last = rates[-1]
    sign = 1 if last > 0 else (-1 if last < 0 else 0)
    if sign:
        for r in reversed(rates):
            s = 1 if r > 0 else (-1 if r < 0 else 0)
            if s != sign:
                break
            streak += 1
        streak *= sign

    return {
        "med7": round(med7, 4),
        "med30": round(med30, 4),
        "neg_share": round(neg_share, 2),
        "streak": streak,
        "drift": round(med7 - med30, 4),
    }


def _oi_stats(symbol: str) -> dict:
    """Ряд открытого интереса за окно Binance (И-1).

    Различитель «сквиз или набор», которого нет у ценового следа:
    вынос, ПОСТРОИВШИЙ интерес и удержавший его (плато), и вынос,
    схлопнувшийся вместе с движением, по свечам неотличимы. Binance
    отдаёт максимум 30 дневных точек, поэтому подъём и удержание
    меряются по пику окна OI, без выравнивания с вершинами ценовых
    разгонов; выравнивание — следующим шагом, когда у величин
    появится потребитель (техдолг И-1).

    rise_x/held_pct/peak_age_days/cycles считает analytics_momentum
    .oi_cycle() — общая формула для карточки, зала, орбиты и отчёта.
    Раньше та же идея жила ещё в analytics_metrics.oi_profile() и
    в detectors_flow_leverage._oi_state() с другими окнами и другой
    формулой held_pct — три источника расходились между собой (см.
    Ч-1 тех.долга). x остаётся здесь отдельно: он читает медиану
    ряда, а не его профиль подъёма.

    Пустой словарь — точек меньше восьми, мерить нечего.
    """
    hist = get_oi_history(symbol, period="1d", limit=30)
    vals: list[float] = []
    for r in hist or []:
        try:
            v = float(r.get("sumOpenInterest", 0))
        except (TypeError, ValueError, AttributeError):
            continue
        if v > 0:
            vals.append(v)
    if len(vals) < 8:
        return {}

    profile = oi_cycle(vals)
    if not profile:
        return {}

    cur = vals[-1]
    med = median(vals[:-1])
    out = dict(profile)
    out["peak_age_days"] = out.pop("peak_age")
    out["x"] = round(cur / med, 2) if med > 0 else 0.0
    return out


# ─────────────────────────────────────────────────────────────
# Горизонт
# ─────────────────────────────────────────────────────────────
def _horizon(ctx: FlowContext) -> dict:
    """Самый крупный масштаб, на котором картина ещё читается.

    Не про силу сигнала, а про то, сколько ждать. В скор не входит.

    Масштаб засчитывается, только если даёт существенный прирост
    амплитуды против базового ряда той же монеты. Случайное блуждание
    расширяет бар как корень масштаба; прирост в пределах этого не
    проявляет ничего нового и лишь удлиняет ожидание.
    """
    base = ctx.by_scale.get(1) or ctx.bars
    if len(base) < 10:
        return {"wait_days": 0, "label": "дни", "readable": False, "scale": 1}

    tail = base[-30:]
    shares = [b.range / b.close for b in tail if b.close > 0]
    if not shares:
        return {"wait_days": 0, "label": "дни", "readable": False, "scale": 1}

    base_amp = sorted(shares)[len(shares) // 2]
    if base_amp <= 0:
        return {"wait_days": 0, "label": "дни", "readable": False, "scale": 1}

    best_scale = 1
    for scale in sorted(ctx.by_scale):
        if scale <= 1:
            continue
        bars = ctx.by_scale[scale]
        chunk = bars[-30:]
        if len(chunk) < 10:
            continue
        vals = [b.range / b.close for b in chunk if b.close > 0]
        if not vals:
            continue
        amp = sorted(vals)[len(vals) // 2]
        if amp >= base_amp * math.sqrt(scale) * HORIZON_AMP_GAIN:
            best_scale = scale

    days = int(best_scale * HORIZON_BARS_AHEAD)
    if days <= 3:
        label = "дни"
    elif days <= 10:
        label = "неделя"
    elif days <= 25:
        label = "недели"
    else:
        label = "месяц+"

    return {
        "wait_days": max(1, days),
        "label": label,
        "readable": best_scale > 1,
        "scale": best_scale,
    }


# ─────────────────────────────────────────────────────────────
# Сериализация контекста
# ─────────────────────────────────────────────────────────────
def _context_dict(ctx: FlowContext, hz: dict) -> dict:
    """Срез контекста для отчёта.

    Зоны отдаются ПОЛНОСТЬЮ, без фильтра по confirmed и без среза:
    подкейсы работают со всей картой, и срез обязан показывать ту же,
    иначе диагностика ложная. Признак confirmed остаётся внутри
    каждой зоны — фильтровать по нему должен читатель.

    fills — состояние ИЗМЕРИТЕЛЯ, а не рынка. Именно отсутствие этого
    поля держало мёртвой всю ветку неполного бара: величина, от
    которой зависел расчёт, нигде не показывалась.
    """
    return {
        "price": round(ctx.price, 10),
        "scales": sorted(ctx.by_scale),
        "fills": {
            scale: round(bars[-1].fill, 3)
            for scale, bars in sorted(ctx.by_scale.items())
            if bars
        },
        "events_total": len(ctx.events),
        "zones": [
            {
                "price": round(z.price, 10),
                "events": len(z.events),
                "scales": sorted(z.scales),
                "confirmed": z.confirmed,
                "tier_sum": z.tier_sum,
                "absorbed_ratio": round(z.absorbed_ratio, 2),
                "strength": round(z.strength, 2),
                "tests": z.tests,
                "plateau": z.plateau,
                "broken": z.broken,
            }
            for z in ctx.zones
        ],
        "zones_confirmed": sum(1 for z in ctx.zones if z.confirmed),
        "flow": {
            "slope": round(ctx.flow.slope, 4),
            "homogeneity": round(ctx.flow.homogeneity, 3),
            "net": round(ctx.flow.net, 2),
            "accumulating": ctx.flow.accumulating,
            "distributing": ctx.flow.distributing,
            # Наклон дельты и вывод из него.
            #
            # Обе величины вместе намеренно: collapsing — это
            # delta_slope, сравнённый с DELTA_COLLAPSE_SLOPE, и по
            # булеву не видно, монета далеко за порогом или стоит на
            # нём. Пока поля не было, разброс приходилось собирать из
            # текстов причин отказа — а они есть только у тех, кто
            # отказал, то есть выборка обрезана сверху.
            "delta_slope": round(ctx.flow.delta_slope, 5),
            "collapsing": ctx.flow.collapsing,
            "buy_share": round(ctx.flow.buy_share, 4),
        },
        "vortex": {
            "scale": ctx.vortex.scale,
            "direction": ctx.vortex.direction,
            "strength": round(ctx.vortex.strength, 3),
            "extrema": ctx.vortex.extrema,
            "sell_peaks": ctx.vortex.sell_peaks,
            "buy_lows": ctx.vortex.buy_lows,
            "mult": round(ctx.vortex.multiplier, 3),
        },
        "drop": {
            "drop_pct": round(ctx.drop.drop_pct * 100, 1),
            "bars_since_bottom": ctx.drop.bars_since_bottom,
            "distrust_zones": ctx.drop.distrust_zones,
            # growth_x и peak_age_days читает fuel, наружу не отдавал
            # никто. Окно DropContext — 240 дней против 14 у журнала
            # лидеров, и признак «первый разгон после ЭТОГО падения»
            # выводится отсюда. Формула не выбрана, разброс нужен
            # раньше выбора.
            "growth_x": round(ctx.drop.growth_x, 2),
            "peak_age_days": ctx.drop.peak_age_days,
            # Дно цикла и кратность от него. Наружу идут обе: цена
            # дна нужна как уровень (журнал считает от неё, отчёт
            # рисует), кратность — как готовая величина, чтобы
            # каждый потребитель не делил заново и не разошёлся в
            # третьем знаке. Мерка одна на проект: и журнал, и вето
            # семейства, и отбор смотрят на это число.
            "bottom_price": round(ctx.drop.bottom_price, 10),
            "up_x": round(_cycle_up_x(ctx), 2),
            # Ход от минимума окна: вершина и текущее положение.
            # Обе от ОДНОГО дна и не равны up_x выше — тот считается
            # от bottom_price, минимума ПОСЛЕ пика окна, и у монеты
            # со свежим выносом кратности выноса не показывает вовсе.
            # Правило завершения читает именно эту пару.
            "peak_up_x": round(ctx.drop.peak_up_x, 2),
            "now_up_x": round(ctx.drop.now_up_x, 2),
            # Сколько дней назад была вершина. Без этого числа
            # кратность к правилу не пригодна: ход, отданный год
            # назад, движением не завершается, а сменяется новым.
            # Журнал считает выбытие по той же тройке и обязан
            # видеть ту же давность, а не выводить свою.
            "peak_up_age": ctx.drop.peak_up_age,
            # Слой жизни: кратность до пика ЖИЗНИ и падение от него к
            # текущему дну, в процентах — как drop_pct выше. Наружу —
            # раньше гейта: порог для dormant выбирается по разбросу
            # из пробы, а не придумывается (тот же принцип, что у
            # growth_x строкой выше). Гейт «цикл был» станет
            # «оконный ИЛИ жизненный» отдельным патчем flow_dormant.
            "life_growth_x": round(ctx.drop.life_growth_x, 2),
            "life_drop_pct": round(ctx.drop.life_drop_pct * 100, 1),
            "deep": ctx.drop.deep,
            "fresh": ctx.drop.fresh,
            # Отработанные разгоны от дна и признак первого. Правило
            # «первый разгон после долгого падения — вынос» до сих
            # пор нигде не было величиной.
            "rallies": ctx.drop.rallies,
            # Сколько отскоков вернулись на дно, не пробив его.
            # rallies отвечает «сколько раз пробовали», held_rallies —
            # «сколько раз дно выдержало»; вторая величина и есть
            # живость монеты, и до сих пор её не существовало.
            "held_rallies": ctx.drop.held_rallies,
            "max_rally_pct": round(ctx.drop.max_rally_pct, 1),
            "first_run": ctx.drop.first_run,
            # Удержание дна после последнего выноса. Знак важнее
            # величины: ноль и выше — предложение по этой цене
            # кончилось, минус сорок — вынос был раздачей.
            "hold_pct": round(ctx.drop.hold_pct, 1),
            "held": ctx.drop.held,
            # Характер спуска кумулятивной дельты: планомерный съезд
            # или обвал. Считается с 13 августа и наружу не выходил,
            # поэтому разброса по рынку у него нет.
            "descent": ctx.flow.descent,
        },
        "rel_vol": round(ctx.rel_vol, 2),
        "atr_share": round(ctx.atr_share, 4),
        "horizon": hz["label"],
    }


# ─────────────────────────────────────────────────────────────
# Скор и вердикт
# ─────────────────────────────────────────────────────────────
def _strength(score: int) -> str:
    if score >= 85:
        return "экстремальный"
    if score >= 70:
        return "сильный"
    if score >= MIN_SCORE:
        return "умеренный"
    return ""


# Верх растяжки. Сотня была фикцией: подкейс упирается в свой CASE_CAP
# задолго до неё, и по замеру 174 монет наблюдаемый максимум сырого
# скора равен 61.4 при медиане 38. Растягивая до ста, мы отдавали
# верхнюю треть шкалы семейства под значения, которые не приходят —
# итоговые скоры жались в 49..73 из доступных 45..100.
RAW_CEIL = 75.0


def _to_family_score(raw: float) -> int:
    """Приводит сырую шкалу подкейса к шкале семейства 45..100.

    Отображается диапазон, который реально приходит: RAW_FLOOR..RAW_CEIL.
    Обе границы взяты из замера, а не из вида шкалы 0..100 — иначе
    половина выходного диапазона не используется, и разница между
    средней фигурой и сильной сжимается до нескольких баллов.
    """
    raw = max(RAW_FLOOR, min(RAW_CEIL, raw))
    span_raw = RAW_CEIL - RAW_FLOOR
    span_out = FLOW_MAX_SCORE - MIN_SCORE
    if span_raw <= 0:
        return MIN_SCORE
    return int(round(MIN_SCORE + (raw - RAW_FLOOR) * span_out / span_raw))


def _verdict(name: str, sig: SubcaseSignal, confirmed_by: str = "") -> str:
    head = _HEADS.get(name, "Поток")
    if not sig.reasons:
        text = f"{head}."
    else:
        text = f"{head}: {'; '.join(sig.reasons[:3])}."
    if confirmed_by:
        tail = _TAILS.get(confirmed_by, "вторым подкейсом")
        text += f" Подтверждено {tail}."
    return text


def _levels(ctx: FlowContext, sig: SubcaseSignal) -> tuple[float, float, float]:
    """Зона входа, стоп и первая цель (Э-8).

    Вход — уровень фигуры, найденный подкейсом. Стоп — под ближайшей
    опорой, а если её нет, отступ от зоны на долю ATR. Цель — ближайший
    завал сверху: именно там встретится предложение.
    """
    from detectors_flow_config import (
        FLOW_STOP_PCT,
        FLOW_TARGET_FALLBACK_PCT,
    )

    entry = float(getattr(sig, "zone_price", 0.0) or 0.0)
    if entry <= 0:
        entry = ctx.price
    if entry <= 0:
        return 0.0, 0.0, 0.0

    support = ctx.nearest_below()
    if support is not None and 0 < support.price < entry:
        stop = support.price * (1.0 - FLOW_STOP_PCT)
    else:
        stop = entry * (1.0 - FLOW_STOP_PCT)

    resist = ctx.nearest_above()
    if resist is not None and resist.price > entry:
        target = resist.price
    else:
        target = entry * (1.0 + FLOW_TARGET_FALLBACK_PCT)

    return entry, stop, target


# ─────────────────────────────────────────────────────────────
# Точка входа
# ─────────────────────────────────────────────────────────────
def detect_flow(
    symbol: str,
    quote_volume_24h: float = 0.0,
    allow_network: bool = True,
) -> FlowSignal:
    """Прогоняет подкейсы по общему контексту и возвращает сильнейший.

    Контекст считается ОДИН раз: дневки берутся из RunCache, агрегаты
    строятся из них, поэтому масштабы бесплатны.

    allow_network выключает подкейсы, которым нужны funding и OI: два
    лишних запроса на монету при двухстах монетах — это минуты, а на
    выводы о зонах и событиях они не влияют.
    """
    bars = _load_bars(symbol)
    if len(bars) < MIN_BARS:
        return FlowSignal(symbol=symbol)

    # Слой «жизнь контракта»: почему не расширить окно и откуда
    # недельки — в docstring _life_span. Сетевых запросов ноль.
    life_peak, life_low = _life_span(symbol)
    ctx = build_context(symbol, bars, life_peak=life_peak, life_low=life_low)
    if ctx is None or not ctx.ready:
        return FlowSignal(symbol=symbol)

    # Ноль от вызывающего означает «не передавали», а не «оборота нет».
    # Прямое присваивание затирало величину, уже посчитанную ядром,
    # и фильтр ликвидности снимал все монеты подряд.
    if quote_volume_24h > 0:
        ctx.quote_volume_24h = quote_volume_24h

    # Вето по завершённому циклу. Монета, ушедшая от дна в
    # CYCLE_COMPLETE_X раз, свою волну отработала — семейство ищет
    # начало движения, а не его конец, и тратить на неё подкейсы
    # незачем.
    #
    # Проверка стоит ДО подкейсов и после контекста: раньше нет дна,
    # позже уже посчитано лишнее. Ноль кратности означает «дна не
    # нашли» и вето не поднимает — выбрасывать монету по величине,
    # которой нет, нельзя.
    up_x = _cycle_up_x(ctx)
    # Правило завершения читает пару от минимума окна, а не up_x:
    # см. комментарий у peak_up_x в пейлоаде.
    peak_x = float(ctx.drop.peak_up_x or 0.0)
    now_x = float(ctx.drop.now_up_x or 0.0)
    peak_age = ctx.drop.peak_up_age
    if cycle_done(now_x, peak_x, peak_age if peak_age >= 0 else None):
        # Две причины отказа читаются по-разному, и в вердикте их
        # стоит различать: вершина сама по себе против отданного
        # хода. Без этого при разборе прогона непонятно, монета
        # улетела или сложилась.
        if max(peak_x, now_x) >= CYCLE_COMPLETE_X:
            reason = (f"цикл отработан: вершина ×{max(peak_x, now_x):.1f} "
                      f"от базы, {peak_age} дн назад")
        else:
            given = (1.0 - now_x / peak_x) * 100.0 if peak_x > 0 else 0.0
            reason = (f"ход отдан: вершина ×{peak_x:.1f} ({peak_age} дн назад), "
                      f"сейчас ×{now_x:.1f}, отдано {given:.0f}%")
        return FlowSignal(symbol=symbol, verdict=reason)

    hz = _horizon(ctx)
    ctx_dict = _context_dict(ctx, hz)

    # И-1…И-3: ряды OI и фандинга и VWAP жизни — в пейлоад, к пробе.
    # Гейтов и множителей нет намеренно: порог выбирается по разбросу
    # рынка, а не придумывается. VWAP жизни вне сетевого гейта по той
    # же причине, что _life_span: недельки уже загружены метриками и
    # лежат в RunCache. Ряды OI и фандинга — сеть (по весу 1, с
    # кэшем), поэтому под allow_network; при выключенной сети ключей
    # просто нет — отсутствие честнее пустых нулей.
    ctx_dict["life_vwap"] = _life_vwap(symbol)
    if allow_network:
        ctx_dict["oi_hist"] = _oi_stats(symbol)
        ctx_dict["funding_hist"] = _funding_stats(symbol)

    results: list[tuple[str, SubcaseSignal]] = []
    failures: dict[str, str] = {}

    for module in _RUNNERS:
        # __name__ у импортированного модуля полный: "detectors.flow_leverage".
        # Сравнение с NETWORK_CASES по нему всегда ложно, и allow_network
        # молча перестаёт действовать.
        mod_name = getattr(module, "name", module.__name__.rsplit(".", 1)[-1])

        if not allow_network and mod_name in NETWORK_CASES:
            continue

        try:
            sig = module.detect(ctx)
        except Exception as exc:
            # Падение одного подкейса не должно ронять семейство.
            # Но и терять ошибку молча нельзя: неработающий модуль
            # выглядит как модуль, которому нечего сказать.
            failures[mod_name] = f"{type(exc).__name__}: {exc}"
            continue

        if sig is None:
            continue

        cap = CASE_CAP.get(sig.subcase)
        if cap is None:
            failures[mod_name] = (
                f"нет потолка для subcase={sig.subcase!r}; "
                f"ожидались {sorted(CASE_CAP)}"
            )
            cap = min(CASE_CAP.values())

        if sig.score > cap:
            sig.score = float(cap)

        results.append((sig.subcase, sig))

    # Причины отказов накопились в контексте: он один на монету и
    # переживает всех подкейсов, в отличие от их возвращаемых значений.
    rejects = dict(ctx.notes)

    cases = {
        name: {
            "score": round(sig.score, 1),
            "base": round(sig.base_score, 1),
            "cut": round(sig.cut, 2),
            "reasons": sig.reasons[:3],
            "mults": sig.mults,
            # Признак прежде оседал только внутри диспетчера (влиял
            # на выбор победителя) и никуда не долетал дальше. Ч-4
            # тех.долга: фигура fuel помечает себя late на свежем
            # росте (growth_load), но экран об этом молчал.
            "late": bool(getattr(sig, "late", False)),
        }
        for name, sig in results
    }

    if not results:
        return FlowSignal(
            symbol=symbol,
            cases={},
            context=ctx_dict,
            failures=failures,
            rejects=rejects,
        )

    # ── Победитель ───────────────────────────────────────────
    # Двухпроходный выбор — необходимость, а не стиль: отношение
    # предпочтения не транзитивно, и однопроходный цикл сделал бы
    # исход зависимым от порядка модулей в _RUNNERS.
    # Поздние фигуры не участвуют в выборе, пока есть хоть одна не
    # поздняя. Отсечка стоит ДО расчёта top_score намеренно: иначе
    # поздний лидер задирал бы планку и утаскивал за собой окно
    # TIE_MARGIN, оставляя ранние фигуры за его пределами.
    #
    # Если поздние все — выбираем из них, ничего не пряча. Фигура
    # верна, монета просто уже поехала, и это надо показать, а не
    # заменить пустотой.
    early = [(n, s) for n, s in results if not getattr(s, "late", False)]
    pool = early or results

    top_score = max(s.score for _, s in pool)
    contenders = [(n, s) for n, s in pool if s.score >= top_score - TIE_MARGIN]
    best_name, best_sig = max(
        contenders,
        key=lambda x: (CASE_PRIORITY.get(x[0], 0), x[1].score),
    )

    raw = best_sig.score

    # ── Подтверждение вторым подкейсом ───────────────────────
    confirmed_by = ""
    # Подтверждать победителя поздняя фигура вправе: «предложение
    # снято» остаётся верным доводом рядом с фигурой входа. Здесь
    # берётся весь results, а не pool.
    others = [
        (n, s) for n, s in results
        if n != best_name and s.score >= CONFIRM_MIN_RAW
    ]
    if others:
        confirmed_by = max(others, key=lambda x: x[1].score)[0]
        cap = CASE_CAP.get(best_name, 100)
        raw = min(float(cap), raw + CONFIRM_BONUS)

    score = _to_family_score(raw)
    entry, stop, target = _levels(ctx, best_sig)

    # К-1 (чтение момента, 19 августа): цель ниже цены — сигнал
    # описывает вход, который уже прошёл. R:R в выдаче считается от
    # зоны, а не от текущей цены, и поэтому выглядел бы приличным,
    # хотя сделка уже не имеет смысла. Снимает GPS целиком
    # (target_hint 0.017447 при цене 0.017633).
    #
    # Диагностика сохраняется тем же способом, что у cycle_done()
    # выше и у пустого results: cases/context/rejects остаются,
    # чтобы разбор прогона видел причину, а не тишину.
    if target > 0 and ctx.price >= target:
        reason = (f"цель уже позади цены: цель {target:.10g} "
                  f"при цене {ctx.price:.10g} — сигнал отыгран")
        return FlowSignal(
            symbol=symbol,
            cases=cases,
            context=ctx_dict,
            failures=failures,
            rejects=rejects,
            verdict=reason,
        )

    # К-4, часть 1 (чтение момента, 19 августа): цена ушла от зоны
    # входа слишком далеко — сигнал устарел. У PORTAL было +29% от
    # зоны, у GPS +13% (GPS дополнительно снимается К-1 выше, но это
    # правило о том же самом факте с другой стороны — от входа, а не
    # от цели). Порог не откалиброван, взят серединой диапазона
    # 10–15% из разбора; первый прогон покажет разброс.
    STALE_ZONE_DRIFT_PCT = 0.12
    if entry > 0 and ctx.price > entry * (1.0 + STALE_ZONE_DRIFT_PCT):
        drift = (ctx.price / entry - 1.0) * 100.0
        reason = (f"цена ушла от зоны входа на {drift:.0f}% "
                  f"(зона {entry:.10g}, цена {ctx.price:.10g}) — сигнал устарел")
        return FlowSignal(
            symbol=symbol,
            cases=cases,
            context=ctx_dict,
            failures=failures,
            rejects=rejects,
            verdict=reason,
        )

    verdict = _verdict(best_name, best_sig, confirmed_by)

    return FlowSignal(
        symbol=symbol,
        detected=True,
        score=score,
        case=best_name,
        strength_label=_strength(score),
        horizon_days=hz["wait_days"],
        horizon_tf=hz["label"],
        horizon_readable=hz["readable"],
        zone_price=entry,
        stop_hint=stop,
        target_hint=target,
        cases=cases,
        verdict=verdict,
        parts=[
            {
                "zone_price": entry,
                "stop_hint": stop,
                "target_hint": target,
                "confirmed_by": confirmed_by,
                "reasons": best_sig.reasons,
                "facts": getattr(best_sig, "facts", {}),
                "mults": best_sig.mults,
            }
        ],
        context=ctx_dict,
        failures=failures,
        rejects=rejects,
    )
