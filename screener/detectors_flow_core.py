"""FLOW · ядро семейства: бары, события, зоны, поток, вортекс, контекст.

Внесённые правки:
  Э-1  rel_volume — норма обязана покрывать свой срез целиком, сверху потолок
  Э-2  вортекс — fallback берёт ближайший к коридору масштаб, иначе молчит
  Э-6  trusted_zones_below — обращение к своему полю, а не к DropContext
  Э-7  снят дубль импорта, отбор зон вынесен в общие функции
  2.1  _atr_share считается на каждом событии, а не один раз на ряд
  2.2  головной бар агрегата помечается коротким, а не неполным
  2.3  robust_sigma получила пол по медиане
  2.4  homogeneity считается по вкладам в сторону итогового сдвига
"""
# Слой: контроллер — FLOW: ядро семейства (бары, события, зоны, поток, вортекс)

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Sequence

from detectors_flow_config import (
    AGG_SCALES,
    BOTTOM_LOOKBACK_DAYS,
    BOTTOM_MIN_BARS_AFTER,
    DEFAULT_HORIZON_BARS,
    DELTA_COLLAPSE_SLOPE,
    DELTA_WINDOW,
    DROP_DISTRUST_PCT,
    DROP_FRESH_BARS,
    HOLD_TOL_PCT,
    RALLY_MIN_PCT,
    RALLY_RETRACE_MIN,
    EVENT_NORM_WINDOW,
    IMMATURE_BODY_MAX,
    IMMATURE_MIN_TIER,
    MIN_BARS,
    MIN_SIGMA_RATIO,
    PARTIAL_BAR_MIN_FILL,
    PARTIAL_BAR_NORMALIZE,
    PLATEAU_FULL_BARS,
    PLATEAU_MAX_RANGE,
    PLATEAU_MIN_BARS,
    PLATEAU_MULT_FULL,
    PLATEAU_MULT_NONE,
    PLATEAU_MULT_NONE_SOFT,
    REL_VOLUME_MAX,
    REL_VOLUME_MIN_NORM_COVER,
    REL_VOLUME_NORM_SPAN,
    REL_VOLUME_WINDOW,
    RESPONSE_BARS,
    RESPONSE_FLAT_ATR,
    TIER_1_SIGMA,
    TIER_2_SIGMA,
    TIER_3_SIGMA,
    VORTEX_FALLBACK_TOLERANCE,
    VORTEX_MAX_EXTREMA,
    VORTEX_MIN_EXTREMA,
    VORTEX_MULT_MAX,
    VORTEX_MULT_MIN,
    VORTEX_PERIOD,
    ZONE_BREAK_BARS,
    ZONE_BREAK_DEEP_PCT,
    ZONE_CONFIRM_SCALES,
    ZONE_DEAD_AFTER_BREAK,
    ZONE_MATCH_PCT,
    ZONE_MAX_AGE_UNTESTED,
    ZONE_MIN_EVENTS,
    ZONE_NEAR_PCT,
    ZONE_SINGLE_SCALE_WEIGHT,
    ZONE_TEST_HOLD_PCT,
    ZONE_TEST_TOUCH_PCT,
)


# ─────────────────────────────────────────────────────────────
# Устойчивая статистика
# ─────────────────────────────────────────────────────────────
def _median(values: Sequence[float]) -> float:
    """Медиана без numpy: копия, сортировка, середина."""
    data = sorted(v for v in values if v is not None and not math.isnan(v))
    n = len(data)
    if n == 0:
        return 0.0
    mid = n // 2
    if n % 2:
        return float(data[mid])
    return (float(data[mid - 1]) + float(data[mid])) / 2.0


def robust_sigma(values: Sequence[float]) -> float:
    """MAD-оценка разброса с полом по медиане (правка 2.3).

    На плотных участках MAD вырождается почти в ноль, и любое
    отклонение делением даёт десятки-сотни сигм. Поэтому снизу
    ставим MIN_SIGMA_RATIO от медианы модулей — ниже этого порога
    сигма не опускается.
    """
    data = [abs(float(v)) for v in values if v is not None and not math.isnan(v)]
    if len(data) < 3:
        return 0.0
    med = _median(data)
    mad = _median([abs(v - med) for v in data])
    sigma = 1.4826 * mad
    floor = MIN_SIGMA_RATIO * med
    return max(sigma, floor)


def _clip(value: float, low: float, high: float) -> float:
    return low if value < low else (high if value > high else value)


# ─────────────────────────────────────────────────────────────
# Бар и его производные
# ─────────────────────────────────────────────────────────────
@dataclass
class Bar:
    ts: int
    open: float
    high: float
    low: float
    close: float
    volume: float
    # Тейкерный поток по сторонам. Приходит из свечи напрямую
    # (K_TAKER_BUY_QUOTE), а не восстанавливается по знаку закрытия:
    # это факт, а не приближение.
    buy_volume: float = 0.0
    sell_volume: float = 0.0
    # Число сделок в баре (K_TRADES свечи).
    #
    # Нужно ровно для одной величины — среднего размера сделки,
    # volume / trades. Она отвечает на вопрос, который иначе не
    # задать по дневкам: объём пришёл немногими крупными заявками
    # или толпой мелких. Первое — след крупного участника, наш
    # аналог «пузырей» рыночных индикаторов.
    #
    # Ноль означает «не измерено» и обрабатывается как отсутствие,
    # а не как «сделок не было»: старые дампы поля не содержат.
    trades: float = 0.0
    # доля фактически набранного времени бара: 1.0 — полный,
    # меньше — головной бар агрегата либо обрезанный край ряда
    fill: float = 1.0
    # бар склеен из нескольких младших (см. aggregate)
    aggregated: bool = False

    @property
    def range(self) -> float:
        return max(0.0, self.high - self.low)

    @property
    def body(self) -> float:
        return abs(self.close - self.open)

    @property
    def body_share(self) -> float:
        rng = self.range
        return 0.0 if rng <= 0 else self.body / rng

    @property
    def delta(self) -> float:
        """Разница тейкерных покупок и продаж.

        Если сторон нет (агрегат собран без них) — приближаем объёмом
        со знаком направления, как раньше.
        """
        if self.buy_volume > 0 or self.sell_volume > 0:
            return self.buy_volume - self.sell_volume
        return self.volume * self.direction * self.body_share

    @property
    def direction(self) -> int:
        if self.close > self.open:
            return 1
        if self.close < self.open:
            return -1
        return 0

    @property
    def is_partial(self) -> bool:
        """Бар не добрал времени настолько, что метрики шумят."""
        return self.fill < PARTIAL_BAR_MIN_FILL

    @property
    def is_short(self) -> bool:
        """Правка 2.2: головной бар агрегата — короткий, но не битый.

        Незакрытый head честно отражает всё, что уже случилось внутри
        периода; его нельзя выбрасывать как неполный, иначе последнее
        и самое свежее событие ряда всегда теряется. Отличаем его
        отдельным флагом и лишь нормируем объём.
        """
        return self.aggregated and self.fill < 1.0

    def norm_volume(self) -> float:
        """Объём, приведённый к полному бару."""
        if not PARTIAL_BAR_NORMALIZE or self.fill <= 0:
            return self.volume
        if self.fill >= 1.0:
            return self.volume
        return self.volume / self.fill

    @property
    def quote(self) -> float:
        """Оборот бара в котируемой валюте.

        Имя, под которым бар читают подкейсы. volume в ядре уже
        приходит из K_QUOTE_VOLUME, поэтому это синоним, а не
        пересчёт: два имени для одной величины держатся ради
        совместимости и снимаются одним проходом позже.
        """
        return self.volume

    @property
    def buy_quote(self) -> float:
        """Тейкерные покупки в котируемой валюте.

        Имя, под которым сторону читает taker. Синоним buy_volume:
        объёмы в ядре и так приходят в quote.
        """
        return self.buy_volume

    @property
    def buy_share(self) -> float:
        """Доля тейкерных покупок в обороте бара, 0..1.

        Считается по сторонам, а не по знаку закрытия. Нет сторон
        (агрегат без них) — нейтральные 0.5, а не ноль: ноль
        означал бы «продавали всё», и это неправда.
        """
        total = self.buy_volume + self.sell_volume
        if total <= 0:
            return 0.5
        return _clip(self.buy_volume / total, 0.0, 1.0)


def atr(bars: Sequence[Bar], window: int) -> float:
    """Средний истинный диапазон по последним window барам."""
    if len(bars) < 2:
        return 0.0
    trs: list[float] = []
    tail = bars[-window:] if window < len(bars) else bars
    prev_close = tail[0].close
    for bar in tail[1:]:
        tr = max(
            bar.high - bar.low,
            abs(bar.high - prev_close),
            abs(bar.low - prev_close),
        )
        trs.append(tr)
        prev_close = bar.close
    if not trs:
        return 0.0
    return sum(trs) / len(trs)


def rel_volume(bars: Sequence[Bar], idx: int) -> float:
    """Объём бара против локальной нормы (правка Э-1).

    Норма берётся по окну REL_VOLUME_NORM_SPAN, заканчивающемуся
    на предыдущем баре. Если это окно покрывает свой срез хуже, чем
    REL_VOLUME_MIN_NORM_COVER (мало баров, много дыр), отношение
    объявляется неопределённым и возвращается 1.0 — нейтраль,
    а не случайно раздутое число. Сверху жёсткий потолок
    REL_VOLUME_MAX, чтобы один аукционный выброс не уводил тир.
    """
    if idx <= 0 or idx >= len(bars):
        return 1.0

    start = max(0, idx - REL_VOLUME_NORM_SPAN)
    window = bars[start:idx]
    if not window:
        return 1.0

    expected = min(REL_VOLUME_NORM_SPAN, idx)
    cover = sum(b.fill for b in window) / float(expected)
    if cover < REL_VOLUME_MIN_NORM_COVER:
        return 1.0

    norms = [b.norm_volume() for b in window if b.norm_volume() > 0]
    if len(norms) < max(3, REL_VOLUME_WINDOW // 2):
        return 1.0

    base = _median(norms)
    if base <= 0:
        return 1.0

    return _clip(bars[idx].norm_volume() / base, 0.0, REL_VOLUME_MAX)


def aggregate(bars: Sequence[Bar], scale: int) -> list[Bar]:
    """Склейка младших баров в масштаб scale.

    Хвост ряда почти никогда не делится нацело: последняя пачка
    короче scale. Она не отбрасывается — становится головным баром
    с fill = len(chunk) / scale и флагом aggregated (правка 2.2).
    """
    if scale <= 1:
        return list(bars)

    out: list[Bar] = []
    for start in range(0, len(bars), scale):
        chunk = bars[start:start + scale]
        if not chunk:
            continue
        filled = sum(b.fill for b in chunk)
        out.append(
            Bar(
                ts=chunk[0].ts,
                open=chunk[0].open,
                high=max(b.high for b in chunk),
                low=min(b.low for b in chunk),
                close=chunk[-1].close,
                volume=sum(b.volume for b in chunk),
                buy_volume=sum(b.buy_volume for b in chunk),
                sell_volume=sum(b.sell_volume for b in chunk),
                # Складывается, а не усредняется: и оборот, и число
                # сделок аддитивны, поэтому средний размер сделки у
                # склеенного бара считается верно сам собой.
                trades=sum(b.trades for b in chunk),
                fill=_clip(filled / float(scale), 0.0, 1.0),
                aggregated=True,
            )
        )
    return out

# ─────────────────────────────────────────────────────────────
# События
# ─────────────────────────────────────────────────────────────
@dataclass
class Event:
    """Аномалия объёма на конкретном баре."""
    idx: int
    ts: int
    price: float          # уровень, к которому событие привязано
    scale: int            # масштаб, на котором найдено
    tier: int             # 1..3 по силе относительно нормы
    rel_vol: float
    sigma: float          # отклонение в робастных сигмах
    absorbed: bool        # цена не ушла после аномального объёма
    direction: int        # знак бара события
    immature: bool        # окно отклика ещё не закрылось
    # Индекс ПОСЛЕДНЕГО базового бара события. idx считается в барах
    # своего масштаба, и на scale=10 бар №30 — это день №309, а не
    # №30. Зоны аннотируются по базовому ряду, поэтому им нужен
    # приведённый индекс, иначе уровень стартует на сотни баров
    # раньше, чем возник, и почти гарантированно ловит пробой.
    base_idx: int = 0

    @property
    def weight(self) -> float:
        """Вклад события в силу зоны.

        Тир задаёт базу, поглощение удваивает: аномальный объём без
        сдвига цены — прямое свидетельство работы лимитника, а не
        случайного всплеска. Незрелые события идут с половинным весом,
        потому что их отклик ещё не измерен до конца.
        """
        base = float(self.tier)
        if self.absorbed:
            base *= 2.0
        if self.immature:
            base *= 0.5
        return base


def _tier_of(sigma: float) -> int:
    if sigma >= TIER_3_SIGMA:
        return 3
    if sigma >= TIER_2_SIGMA:
        return 2
    if sigma >= TIER_1_SIGMA:
        return 1
    return 0


def _atr_share(bars: Sequence[Bar], idx: int, window: int = 14) -> float:
    """Нормальная амплитуда бара в долях цены НА МОМЕНТ события.

    Правка 2.1. Раньше величина считалась один раз для всего ряда, по
    последним барам, и применялась к событиям любой давности. Монета,
    год назад ходившая по пятнадцать процентов в день, а сейчас по два,
    получала absorbed = False почти на всей старой истории: отклик
    мерялся против нынешней тишины. Зеркально — разогнавшаяся монета
    объявляла поглощёнными все спокойные события прошлого.

    absorbed_ratio лежит в основе churn и hidden, поэтому искажение
    шло прямо в фигуру.
    """
    start = max(0, idx - window)
    chunk = bars[start:idx]
    if not chunk:
        return 0.0
    shares = [b.range / b.close for b in chunk if b.close > 0]
    if not shares:
        return 0.0
    return _median(shares)


def _response(bars: Sequence[Bar], idx: int) -> tuple[float, bool]:
    """Сдвиг цены за окно отклика и признак незрелости.

    Возвращает долю смещения от цены закрытия события и флаг того,
    что окно ещё не набралось целиком.
    """
    if idx >= len(bars):
        return 0.0, True
    base = bars[idx].close
    if base <= 0:
        return 0.0, True

    end = idx + RESPONSE_BARS
    immature = end >= len(bars)
    tail = bars[idx + 1:min(end, len(bars) - 1) + 1]
    if not tail:
        return 0.0, True

    extreme = max(abs(b.high - base) for b in tail)
    extreme = max(extreme, max(abs(b.low - base) for b in tail))
    return extreme / base, immature


def find_events(bars: Sequence[Bar], scale: int) -> list[Event]:
    """Аномалии объёма на одном масштабе.

    Событие — бар, чей приведённый объём отклоняется от локальной
    нормы не меньше чем на TIER_1_SIGMA. Поглощение определяется
    сравнением отклика цены с нормальной амплитудой того же периода.
    """
    events: list[Event] = []
    if len(bars) < EVENT_NORM_WINDOW + RESPONSE_BARS:
        return events

    for idx in range(EVENT_NORM_WINDOW, len(bars)):
        bar = bars[idx]
        if bar.is_partial and not bar.is_short:
            continue

        start = idx - EVENT_NORM_WINDOW
        window = [b.norm_volume() for b in bars[start:idx] if b.norm_volume() > 0]
        if len(window) < EVENT_NORM_WINDOW // 2:
            continue

        med = _median(window)
        sigma = robust_sigma(window)
        if sigma <= 0 or med <= 0:
            continue

        value = bar.norm_volume()
        z = (value - med) / sigma
        tier = _tier_of(z)
        if tier == 0:
            continue

        atr_norm = _atr_share(bars, idx)
        moved, immature = _response(bars, idx)

        # Поглощение: объём пришёл, цена не ушла дальше обычного
        # дневного размаха, помноженного на допуск.
        absorbed = atr_norm > 0 and moved <= atr_norm * RESPONSE_FLAT_ATR

        # Незрелые события учитываем только начиная с заданного тира
        # и только если тело бара само по себе узкое: иначе свежий
        # импульс попадёт в зону как поглощение.
        if immature:
            if tier < IMMATURE_MIN_TIER:
                continue
            if bar.body_share > IMMATURE_BODY_MAX:
                continue

        events.append(
            Event(
                idx=idx,
                ts=bar.ts,
                price=(bar.high + bar.low + bar.close) / 3.0,
                scale=scale,
                tier=tier,
                rel_vol=rel_volume(bars, idx),
                sigma=z,
                absorbed=absorbed,
                direction=bar.direction,
                immature=immature,
                base_idx=(idx + 1) * scale - 1,
            )
        )

    return events


# ─────────────────────────────────────────────────────────────
# Зоны
# ─────────────────────────────────────────────────────────────
@dataclass
class Zone:
    """Ценовой уровень, собранный из событий разных масштабов."""

    price: float
    events: list[Event] = field(default_factory=list)
    tests: int = 0
    broken: bool = False
    # Цена ушла от уровня в НЕсмертельную для него сторону и там
    # закрепилась. Для поддержки это уход вверх: предложение с уровня
    # снято, и это ровно тот материал, который ищет flow_fuel.
    # Отдельно от broken, потому что смысл противоположный.
    passed_through: bool = False
    plateau: int = 0          # длина плато у зоны, в барах
    last_touch_idx: int = -1
    # Давность последнего события зоны, в базовых барах.
    # Проставляется в _annotate_zone: там известна длина ряда.
    _freshness: int = 0
    # Давность последнего подхода цены к уровню, в базовых барах.
    # Большое значение означает «уровень давно не проверяли».
    _last_test_age: int = 10 ** 6

    # Сколько живых зон лежит ниже этой. Проставляется build_zones:
    # знание о соседях есть только там, где виден весь список.
    zones_below: int = 0

    @property
    def scales(self) -> set[int]:
        return {e.scale for e in self.events}

    @property
    def confirmed(self) -> bool:
        """Зону видит больше одного масштаба."""
        return len(self.scales) >= ZONE_CONFIRM_SCALES

    @property
    def tier_sum(self) -> int:
        return sum(e.tier for e in self.events)

    @property
    def absorbed_ratio(self) -> float:
        if not self.events:
            return 0.0
        return sum(1 for e in self.events if e.absorbed) / float(len(self.events))

    @property
    def strength(self) -> float:
        """Сила зоны с поправкой на подтверждение масштабами."""
        raw = sum(e.weight for e in self.events)
        if not self.confirmed:
            raw *= ZONE_SINGLE_SCALE_WEIGHT
        return raw

    @property
    def age(self) -> int:
        """Давность самого свежего события зоны, в барах базового ряда."""
        if not self.events:
            return 10**6
        return min(e.idx for e in self.events)

    def touches(self, price: float) -> bool:
        if self.price <= 0:
            return False
        return abs(price - self.price) / self.price <= ZONE_MATCH_PCT

    @property
    def last_idx(self) -> int:
        """Индекс самого свежего события зоны, в базовых барах."""
        if not self.events:
            return -1
        return max(e.base_idx for e in self.events)

    @property
    def plateau_bars(self) -> int:
        """Длина плато у зоны. Имя, под которым её читает fuel.

        Синоним поля plateau, а не отдельная величина: два имени
        для одного числа держатся до общего прохода по именам.
        """
        return self.plateau

    @property
    def freshness(self) -> int:
        """Сколько базовых баров назад зона подтверждалась.

        Считается снаружи неоткуда: длина ряда сюда не приходит.
        Заполняется в _annotate_zone, где ряд есть.
        """
        return self._freshness

    def absorbed_events(self, min_tier: int = 1) -> list[Event]:
            """Поглощённые события зоны не ниже заданного тира.

            Отдельный метод, а не фильтр в подкейсе: churn и hidden
            задавали его каждый по-своему и расходились в том, что
            считать поглощением.
            """
            return [
                e for e in self.events
                if e.absorbed and e.tier >= min_tier
            ]

    def plateau_mult(self, soft: bool = False) -> float:
        """Множитель за зрелость плато.

        Полное плато не штрафует, отсутствие — режет. soft для
        spring, где фигурой является само сжатие, а не плато.
        """
        if self.plateau <= 0:
            return PLATEAU_MULT_NONE_SOFT if soft else PLATEAU_MULT_NONE
        share = _clip(self.plateau / float(PLATEAU_FULL_BARS), 0.0, 1.0)
        floor = PLATEAU_MULT_NONE_SOFT if soft else PLATEAU_MULT_NONE
        return floor + (PLATEAU_MULT_FULL - floor) * share

    @property
    def last_test_age(self) -> int:
        """Сколько базовых баров назад цена подходила к уровню.

        Заполняется в _annotate_zone вместе с freshness: длина
        ряда известна только там.
        """
        return self._last_test_age


def _cluster(events: Sequence[Event]) -> list[Zone]:
    """Сборка событий в уровни по относительной близости цен."""
    if not events:
        return []

    ordered = sorted(events, key=lambda e: e.price)
    zones: list[Zone] = []
    bucket: list[Event] = [ordered[0]]

    for ev in ordered[1:]:
        anchor = _median([e.price for e in bucket])
        if anchor > 0 and abs(ev.price - anchor) / anchor <= ZONE_MATCH_PCT:
            bucket.append(ev)
        else:
            zones.append(Zone(price=_median([e.price for e in bucket]), events=bucket))
            bucket = [ev]

    zones.append(Zone(price=_median([e.price for e in bucket]), events=bucket))
    return [z for z in zones if len(z.events) >= ZONE_MIN_EVENTS]


def _annotate_zone(zone: Zone, bars: Sequence[Bar]) -> None:
    """Считает тесты уровня, пробой и длину плато.

    Тест — заход цены в окрестность зоны с последующим удержанием.
    Пробой — закрытие за уровнем на ZONE_BREAK_DEEP_PCT в течение
    ZONE_BREAK_BARS подряд: одиночная тень уровень не убивает.
    """
    if zone.price <= 0:
        return

    start = _clip(zone.age, 0, max(0, len(bars) - 1))
    start = int(start)
    below_run = 0
    above_run = 0
    plateau_run = 0
    best_plateau = 0
    inside = False

    # Роль уровня: где стояла цена, когда зона в последний раз
    # подтверждалась событием. Берётся один раз до цикла — внутри
    # него значение не меняется, а пересчёт на каждом баре сделал бы
    # роль плавающей и зависящей от текущего движения.
    #
    # Уровень без валидного бара считаем поддержкой: это осторожная
    # сторона, она сохраняет зону, а не удаляет её.
    is_support = True
    if 0 <= zone.last_idx < len(bars):
        anchor = bars[zone.last_idx].close
        if anchor > 0:
            is_support = anchor >= zone.price

    for idx in range(start, len(bars)):
        bar = bars[idx]
        if bar.close <= 0:
            continue

        dist = abs(bar.close - zone.price) / zone.price

        # Тест — это ПОДХОД, а не бар в окрестности. Без флага
        # непрерывное стояние на уровне давало десятки «тестов»:
        # величина мерила длительность, хотя означать должна была
        # число попыток. Длительность уже мерит plateau.
        near = dist <= ZONE_TEST_TOUCH_PCT
        if near:
            zone.last_touch_idx = idx
            if not inside:
                zone.tests += 1
                inside = True
        elif dist > ZONE_TEST_TOUCH_PCT * 2.0:
            # Выход считается состоявшимся только за двойным допуском:
            # иначе дрожание цены у самой границы плодит ложные
            # повторные подходы.
            inside = False

        # Плато шире теста: цена не подходит к уровню, а живёт вокруг.
        # Прежнее условие перемножало долю на процент и сводилось
        # к допуску теста — плато и тест мерили одно и то же.
        if dist <= ZONE_TEST_TOUCH_PCT * (1.0 + PLATEAU_MAX_RANGE):
            plateau_run += 1
            best_plateau = max(best_plateau, plateau_run)
        else:
            plateau_run = 0

        if bar.close < zone.price * (1.0 - ZONE_BREAK_DEEP_PCT):
            below_run += 1
            above_run = 0
        elif bar.close > zone.price * (1.0 + ZONE_BREAK_DEEP_PCT):
            above_run += 1
            below_run = 0
        else:
            below_run = 0
            above_run = 0

        # Пробой засчитывается только ПОСЛЕ последнего события зоны.
        # Уровень, размеченный на старой истории и подтверждённый
        # недавно, иначе умирает от движения, случившегося между
        # его собственными событиями.
        #
        # И только в СВОЮ сторону. Роль уровня задаётся тем, с какой
        # стороны стояла цена в момент его последнего события:
        # закрылась выше — это поддержка, и убить её может лишь
        # провал вниз; закрылась ниже — сопротивление, и его убивает
        # уход вверх. Прежнее max(below_run, above_run) убивало
        # уровень движением в любую сторону, из-за чего доживали
        # только зоны с событием у самого конца ряда — отсюда ноль
        # зон у половины выборки.
        if idx > zone.last_idx:
            fatal = below_run if is_support else above_run
            spared = above_run if is_support else below_run

            if ZONE_DEAD_AFTER_BREAK and fatal >= ZONE_BREAK_BARS:
                zone.broken = True
            elif spared >= ZONE_BREAK_BARS:
                zone.passed_through = True

    zone.plateau = best_plateau if best_plateau >= PLATEAU_MIN_BARS else 0
    # Давность: от последнего события зоны до конца ряда.
    zone._freshness = max(0, len(bars) - 1 - zone.last_idx)
    # Давность последнего подхода. Без касаний — «никогда».
    zone._last_test_age = (
        max(0, len(bars) - 1 - zone.last_touch_idx)
        if zone.last_touch_idx >= 0 else 10 ** 6
    )


def build_zones(all_events: Sequence[Event], bars: Sequence[Bar]) -> list[Zone]:
    """Полная карта уровней монеты.

    Нетронутые зоны стареют: если уровень ни разу не тестировался и
    старше ZONE_MAX_AGE_UNTESTED, он выбрасывается — рынок про него
    забыл. Протестированные живут, пока не пробиты.
    """
    zones = _cluster(all_events)
    total = len(bars)

    alive: list[Zone] = []
    for zone in zones:
        _annotate_zone(zone, bars)
        if zone.broken:
            continue
        # Возраст считается от ПОСЛЕДНЕГО события, а не от первого:
        # zone.age — точка рождения зоны, и по ней любой давно
        # заложенный, но недавно подтверждённый уровень выпадал.
        if zone.tests == 0 and (total - zone.last_idx) > ZONE_MAX_AGE_UNTESTED:
            continue
        alive.append(zone)

    # Соседи снизу. Считается ПОСЛЕ отсева мёртвых: живой уровень
    # ниже — реальная опора, пробитый опорой не является.
    by_price = sorted(alive, key=lambda z: z.price)
    for i, zone in enumerate(by_price):
        zone.zones_below = i

    alive.sort(key=lambda z: z.strength, reverse=True)
    return alive


# ─────────────────────────────────────────────────────────────
# Отбор зон (правка Э-7)
# ─────────────────────────────────────────────────────────────
# Пять подкейсов содержали почти идентичный фильтр «зоны рядом снизу»
# и различались только критерием выбора лучшей. Сам отбор вынесен
# сюда; критерий остаётся за подкейсом — он и должен быть разным.

def zones_below(zones: Sequence[Zone], price: float,
                near_pct: float = ZONE_NEAR_PCT) -> list[Zone]:
    """Живые уровни под ценой в пределах near_pct."""
    if price <= 0:
        return []
    return [
        z for z in zones
        if 0 < z.price <= price and (price - z.price) / price <= near_pct
    ]


def zones_above(zones: Sequence[Zone], price: float,
                near_pct: float = ZONE_NEAR_PCT) -> list[Zone]:
    """Живые уровни над ценой в пределах near_pct."""
    if price <= 0:
        return []
    return [
        z for z in zones
        if z.price > price and (z.price - price) / price <= near_pct
    ]


def plateau_share(zone: Zone) -> float:
    """Зрелость плато зоны, 0..1."""
    if zone.plateau <= 0:
        return 0.0
    return _clip(zone.plateau / float(PLATEAU_FULL_BARS), 0.0, 1.0)

# ─────────────────────────────────────────────────────────────
# Поток по сторонам
# ─────────────────────────────────────────────────────────────
def homogeneity(values: Sequence[float]) -> float:
    """Насколько равномерно распределён сдвиг по окну.

    1 — все бары вложились одинаково, 0 — весь сдвиг сделан одним
    баром. Скрытый набор по определению размазан; одиночный вброс
    скрытым не является.

    Правка 2.4. Ряд знакопеременный — дельта пересекает ноль
    постоянно. Прежняя версия выбрасывала отрицательные бары целиком
    и считала равномерность по оставшимся, то есть отвечала на вопрос
    «ровно ли распределены дни покупок», а не «размазан ли набор».
    Окно с двадцатью пятью днями покупок и окно с пятью днями покупок
    в потоке продаж давали одинаковую единицу.

    Считаем по вкладам В СТОРОНУ итогового сдвига. Бары против сдвига
    его уменьшают и учитываются в знаменателе — иначе раздача внутри
    окна проходит бесплатно.
    """
    data = [float(v) for v in values if v is not None and not math.isnan(v)]
    if len(data) < 2:
        return 0.0

    net = sum(data)
    if net == 0:
        return 0.0

    sign = 1.0 if net > 0 else -1.0
    aligned = [v * sign for v in data if v * sign > 0]
    if not aligned:
        return 0.0

    gross = sum(aligned)
    if gross <= 0:
        return 0.0

    # Доля сдвига, оставшаяся после встречных баров: чем больше внутри
    # окна раздавали, тем меньше веры набору.
    net_share = _clip(abs(net) / gross, 0.0, 1.0)

    # Равномерность самих вкладов: доля крупнейшего против идеальной.
    top = max(aligned)
    ideal = gross / float(len(data))
    evenness = _clip(ideal / top, 0.0, 1.0) if top > 0 else 0.0

    return _clip(net_share * evenness, 0.0, 1.0)


def delta_series(bars: Sequence[Bar]) -> list[float]:
    """Тейкерная дельта по барам окна.

    Берётся из свечи напрямую: Binance отдаёт объём тейкерных покупок
    отдельным полем, и это факт, а не догадка. OBV и подобные
    индикаторы пытаются приблизить ту же величину по знаку закрытия —
    приближение неверно на любом баре с длинными тенями._annotate_zone

    Приведение к полному бару обязательно: незакрытый край иначе
    занижает вклад ровно там, где он свежее всего.
    """
    out: list[float] = []
    for bar in bars:
        k = 1.0
        if PARTIAL_BAR_NORMALIZE and 0 < bar.fill < 1.0:
            k = 1.0 / bar.fill
        out.append(bar.delta * k)
    return out


def flow_slope(values: Sequence[float]) -> float:
    """Наклон накопленного ряда, нормированный на его же размах.

    Величина безразмерная и сравнимая между монетами: +1 — ряд рос
    линейно на всём окне, −1 — так же падал.
    """
    if len(values) < 3:
        return 0.0

    cum: list[float] = []
    acc = 0.0
    for v in values:
        acc += v
        cum.append(acc)

    n = len(cum)
    mean_x = (n - 1) / 2.0
    mean_y = sum(cum) / n

    num = sum((i - mean_x) * (cum[i] - mean_y) for i in range(n))
    den = sum((i - mean_x) ** 2 for i in range(n))
    if den <= 0:
        return 0.0

    slope = num / den
    span = max(cum) - min(cum)
    if span <= 0:
        return 0.0

    return _clip(slope * (n - 1) / span, -1.0, 1.0)

def _slope(values: Sequence[float]) -> float:
    """Наклон ряда за бар, в долях его СРЕДНЕГО уровня.

    Для цен: +0.01 означает рост на процент за бар. Нормировка на
    среднее, а не на размах, — иначе величина несравнима между
    монетами с разной волатильностью, а пороги вида
    HIDDEN_PRICE_SLOPE_MAX перестают что-либо значить.
    """
    n = len(values)
    if n < 3:
        return 0.0
    mean_x = (n - 1) / 2.0
    mean_y = sum(values) / n
    if mean_y == 0:
        return 0.0
    num = sum((i - mean_x) * (values[i] - mean_y) for i in range(n))
    den = sum((i - mean_x) ** 2 for i in range(n))
    if den <= 0:
        return 0.0
    return (num / den) / abs(mean_y)


def _slope_of_flow(cum: Sequence[float], avg_quote: float) -> float:
    """Наклон кумулятивной дельты в долях среднего оборота за бар.

    Общая единица для HIDDEN_DELTA_SLOPE_MIN и
    DELTA_COLLAPSE_SLOPE: «на сколько средних дневных оборотов
    смещается поток за один бар». Без единого знаменателя эти два
    порога живут в разных шкалах и сравнивать их нельзя.
    """
    n = len(cum)
    if n < 3 or avg_quote <= 0:
        return 0.0
    mean_x = (n - 1) / 2.0
    mean_y = sum(cum) / n
    num = sum((i - mean_x) * (cum[i] - mean_y) for i in range(n))
    den = sum((i - mean_x) ** 2 for i in range(n))
    if den <= 0:
        return 0.0
    return (num / den) / avg_quote


@dataclass
class FlowState:
    """Состояние потока за окно наблюдения."""

    slope: float          # −1..1, направление накопления
    homogeneity: float    # 0..1, размазанность вклада
    net: float            # суммарная дельта окна
    gross: float          # оборот дельты по модулю

    # Наклон в долях среднего оборота за бар. Отдельная величина:
    # slope нормирован на размах и годится для сравнения формы,
    # delta_slope — на оборот и сравним с порогами конфига.
    delta_slope: float = 0.0

    # Доля тейкерных покупок в обороте окна.
    buy_share: float = 0.5

    # Характер последнего спуска кумулятивной дельты: длина в барах,
    # монотонность, амплитуда на бар, глубина. См. descent().
    #
    # Хранится словарём, а не четырьмя полями: величины читаются
    # только вместе, и по отдельности каждая обманывает. Высокая
    # монотонность есть и у планомерного съезда, и у обвала —
    # различает их per_bar.
    #
    # Ни в один порог не входит. Сначала замер разброса по рынку,
    # потом решение, что с ним делать.
    descent: dict[str, float] = field(default_factory=dict)

    @property
    def accumulating(self) -> bool:
        return self.slope > 0 and self.net > 0

    @property
    def distributing(self) -> bool:
        return self.slope < 0 and self.net < 0

    @property
    def collapsing(self) -> bool:
        """Дельта валится вертикально: столкновение состоялось."""
        return self.delta_slope <= DELTA_COLLAPSE_SLOPE

def build_flow(bars: Sequence[Bar], window: int = DELTA_WINDOW) -> FlowState:
    tail = bars[-window:] if window < len(bars) else bars
    deltas = delta_series(tail)
    if not deltas:
        return FlowState(slope=0.0, homogeneity=0.0, net=0.0, gross=0.0)

    # Кумулятив и средний оборот — для наклона в единицах конфига.
    cum: list[float] = []
    acc = 0.0
    for d in deltas:
        acc += d
        cum.append(acc)
    avg_quote = sum(b.quote for b in tail) / len(tail) if tail else 0.0

    buy = sum(b.buy_volume for b in tail)
    sell = sum(b.sell_volume for b in tail)
    total = buy + sell

    return FlowState(
        slope=flow_slope(deltas),
        homogeneity=homogeneity(deltas),
        net=sum(deltas),
        gross=sum(abs(d) for d in deltas),
        delta_slope=_slope_of_flow(cum, avg_quote),
        buy_share=(buy / total) if total > 0 else 0.5,
        # По кумулятиву, а не по самим дельтам: спуск — это про
        # накопленный результат работы продавца, а ряд поинтервальных
        # дельт колеблется вокруг нуля, и «нисходящий участок» на нём
        # означает лишь несколько красных баров подряд.
        descent=descent(cum),
    )

# ─────────────────────────────────────────────────────────────
# Характер спуска
# ─────────────────────────────────────────────────────────────
# Три величины на один нисходящий участок ряда. Три, а не одна
# сводная: они отвечают на разные вопросы и складывать их в индекс
# значит потерять именно то, ради чего они считаются.
#
#   bars        — длина участка в барах
#   monotony    — доля баров, идущих вниз, внутри участка
#   per_bar     — размах, делённый на длину, в долях |максимума|
#
# Планомерное падение: длинное, монотонное, с малой амплитудой на
# бар. Обвал: короткое, с большой амплитудой на бар, монотонность
# при этом тоже высокая — поэтому одной монотонности мало, и
# per_bar обязателен.
#
# Участок берётся последний: от глобального максимума хвоста до
# последующего минимума. Не «весь ряд вниз» — на реальном ряде
# спуск почти всегда с зазубринами, и требование строгого убывания
# нашло бы участок в два бара.
def descent(values: Sequence[float], tail: int = 40) -> dict[str, float]:
    """Характер последнего нисходящего участка ряда.

    Пустой словарь нулей, если участка нет: ряд короткий, идёт вверх
    или стоит. Нули означают «не измерено», и потребитель обязан
    это различать — отсутствие спуска не то же самое, что спуск
    длиной ноль.
    """
    empty = {"bars": 0.0, "monotony": 0.0, "per_bar": 0.0, "depth": 0.0}
    src = list(values[-tail:]) if tail and len(values) > tail else list(values)
    if len(src) < 4:
        return empty

    # Последний максимум, а не первый: max() при равенстве отдаёт
    # первый индекс, и плато перед обвалом целиком засчитывалось в
    # спуск. Проверка на [100]*20 + [70, 45, 22] давала 22 бара при
    # монотонности 0.14 — то есть обвал читался как долгий и рваный
    # съезд, ровно наоборот. Спуск начинается там, где началось
    # падение, а не там, где в последний раз стояла вершина.
    hi_idx = max(range(len(src)), key=lambda i: (src[i], i))
    if hi_idx >= len(src) - 2:
        # Максимум на самом краю: спуск ещё не начался либо длиной
        # в один бар. Мерить нечего.
        return empty

    seg = src[hi_idx:]
    lo_rel = min(range(len(seg)), key=lambda i: seg[i])
    if lo_rel < 2:
        return empty
    seg = seg[: lo_rel + 1]

    span = seg[0] - seg[-1]
    if span <= 0:
        return empty

    down = sum(1 for i in range(1, len(seg)) if seg[i] < seg[i - 1])
    steps = len(seg) - 1

    # Нормировка на модуль вершины, а не на размах: делить размах на
    # самого себя бессмысленно, а величины рядов несопоставимы между
    # монетами без приведения к их собственному масштабу.
    base = abs(seg[0]) if abs(seg[0]) > 1e-12 else 1.0

    return {
        "bars": float(steps),
        "monotony": down / steps if steps else 0.0,
        "per_bar": (span / steps) / base if steps else 0.0,
        "depth": span / base,
    }


# ─────────────────────────────────────────────────────────────
# Вортекс
# ─────────────────────────────────────────────────────────────
@dataclass
class VortexState:
    """Форма кривых VI+ / VI− на выбранном масштабе."""

    scale: int = 0
    direction: str = "none"     # up | down | none
    strength: float = 0.0       # 0..1
    extrema: int = 0
    sell_peaks: int = 0
    buy_lows: int = 0

    @property
    def multiplier(self) -> float:
        """Множитель для подкейсов, ограниченный с обеих сторон.

        Асимметрии больше нет: усиление и ослабление ограничены
        симметричными константами конфига.
        """
        if self.direction == "up":
            return 1.0 + (VORTEX_MULT_MAX - 1.0) * self.strength
        if self.direction == "down":
            return 1.0 - (1.0 - VORTEX_MULT_MIN) * self.strength
        return 1.0

    @property
    def confidence(self) -> float:
        """Доверие к прочтению формы, 0..1.

        Отдельно от strength: сила говорит, насколько выражен
        перевес, доверие — насколько надёжен сам замер. Экстремумов
        внутри коридора — доверие полное; на границе — падает.
        """
        if self.direction == "none" or self.extrema <= 0:
            return 0.0
        if VORTEX_MIN_EXTREMA <= self.extrema <= VORTEX_MAX_EXTREMA:
            return 1.0
        if self.extrema < VORTEX_MIN_EXTREMA:
            dist = VORTEX_MIN_EXTREMA / float(self.extrema)
        else:
            dist = self.extrema / float(VORTEX_MAX_EXTREMA)
        return _clip(1.0 / dist, 0.0, 1.0)

    def mult(self, weight: float = 1.0) -> float:
        """Множитель с весом подкейса.

        weight задаёт, насколько сильно подкейс доверяет вортексу:
        hidden ставит выше, чем churn и spring. Доверие к самому
        замеру входит сомножителем — форма, прочитанная вне
        коридора, двигает скор слабее.
        """
        base = self.multiplier - 1.0
        return 1.0 + base * _clip(weight, 0.0, 2.0) * self.confidence


def _vortex_lines(bars: Sequence[Bar], period: int) -> tuple[list[float], list[float]]:
    """Классический Vortex: VI+ и VI− по period."""
    if len(bars) < period + 2:
        return [], []

    vm_plus: list[float] = []
    vm_minus: list[float] = []
    trs: list[float] = []

    for i in range(1, len(bars)):
        cur, prev = bars[i], bars[i - 1]
        vm_plus.append(abs(cur.high - prev.low))
        vm_minus.append(abs(cur.low - prev.high))
        trs.append(
            max(
                cur.high - cur.low,
                abs(cur.high - prev.close),
                abs(cur.low - prev.close),
            )
        )

    vi_plus: list[float] = []
    vi_minus: list[float] = []

    for i in range(period, len(trs) + 1):
        tr_sum = sum(trs[i - period:i])
        if tr_sum <= 0:
            continue
        vi_plus.append(sum(vm_plus[i - period:i]) / tr_sum)
        vi_minus.append(sum(vm_minus[i - period:i]) / tr_sum)

    return vi_plus, vi_minus


def _local_extrema(values: Sequence[float], mode: str) -> list[int]:
    """Индексы локальных пиков или впадин."""
    out: list[int] = []
    for i in range(1, len(values) - 1):
        left, mid, right = values[i - 1], values[i], values[i + 1]
        if mode == "peak" and mid > left and mid >= right:
            out.append(i)
        elif mode == "low" and mid < left and mid <= right:
            out.append(i)
    return out


def _read_vortex(bars: Sequence[Bar], scale: int) -> VortexState:
    """Читает форму кривых на одном масштабе.

    Смысл не в мгновенном спреде линий, а в поведении: каждый
    следующий пик VI− ниже предыдущего означает, что продавец
    слабеет; каждая следующая впадина VI+ выше предыдущей — что
    покупатель крепнет.
    """
    vi_plus, vi_minus = _vortex_lines(bars, VORTEX_PERIOD)
    if len(vi_plus) < 5 or len(vi_minus) < 5:
        return VortexState(scale=scale)

    sell_peaks = _local_extrema(vi_minus, "peak")
    buy_lows = _local_extrema(vi_plus, "low")

    state = VortexState(
        scale=scale,
        extrema=len(sell_peaks) + len(buy_lows),
        sell_peaks=len(sell_peaks),
        buy_lows=len(buy_lows),
    )

    votes = 0.0
    weight = 0.0

    if len(sell_peaks) >= 2:
        a, b = vi_minus[sell_peaks[-2]], vi_minus[sell_peaks[-1]]
        if a > 0:
            shift = (a - b) / a
            votes += _clip(shift, -1.0, 1.0)
            weight += 1.0

    if len(buy_lows) >= 2:
        a, b = vi_plus[buy_lows[-2]], vi_plus[buy_lows[-1]]
        if a > 0:
            shift = (b - a) / a
            votes += _clip(shift, -1.0, 1.0)
            weight += 1.0

    if weight <= 0:
        return state

    score = votes / weight
    if abs(score) < 0.05:
        return state

    state.direction = "up" if score > 0 else "down"
    state.strength = _clip(abs(score) * 2.0, 0.0, 1.0)
    return state


def build_vortex(by_scale: dict[int, list[Bar]]) -> VortexState:
    """Выбор масштаба для чтения формы (правка Э-2).

    Прежняя версия возвращала ПЕРВЫЙ непустой результат, если ни один
    масштаб не попал в коридор по числу экстремумов. Первым по порядку
    всегда шёл базовый — самый шумный. На нём находилось под сотню
    экстремумов, направление строилось на сравнении двух случайных
    зубцов, и множитель уходил в максимум на пустом месте.

    Теперь: сначала ищем масштаб внутри коридора. Если такого нет —
    берём БЛИЖАЙШИЙ к коридору, и только если он отклонился не больше
    чем в VORTEX_FALLBACK_TOLERANCE раз от границы. Иначе молчим:
    direction = none, множитель ровно 1.0.
    """
    best: VortexState | None = None
    best_dist = float("inf")

    for scale in sorted(by_scale):
        bars = by_scale[scale]
        if len(bars) < VORTEX_PERIOD * 2:
            continue

        state = _read_vortex(bars, scale)
        if state.extrema == 0:
            continue

        if VORTEX_MIN_EXTREMA <= state.extrema <= VORTEX_MAX_EXTREMA:
            return state

        if state.extrema < VORTEX_MIN_EXTREMA:
            dist = VORTEX_MIN_EXTREMA / float(max(1, state.extrema))
        else:
            dist = state.extrema / float(VORTEX_MAX_EXTREMA)

        if dist < best_dist:
            best, best_dist = state, dist

    if best is None or best_dist > VORTEX_FALLBACK_TOLERANCE:
        return VortexState()

    # Форма прочитана вне коридора — доверяем ей слабее.
    best.strength *= _clip(1.0 / best_dist, 0.0, 1.0)
    return best


# ─────────────────────────────────────────────────────────────
# Контекст падения
# ─────────────────────────────────────────────────────────────
@dataclass
class DropContext:
    """Что случилось с ценой до текущего момента."""

    peak_price: float = 0.0
    peak_idx: int = -1
    bottom_price: float = 0.0
    bottom_idx: int = -1
    drop_pct: float = 0.0
    # Давность пика в барах. Проставляется build_drop.
    _peak_age: int = 0

    # Во сколько раз цена выросла до пика от предшествующего
    # минимума. Нужна fuel: свежая кратность означает толпу,
    # застрявшую выше карты зон.
    growth_x: float = 1.0
    bars_since_bottom: int = 0

    # ── Ход от минимума окна ──
    # peak_up_x — до какой высоты цена уходила от минимума окна,
    # now_up_x — где она относительно того же минимума сейчас.
    #
    # Обе НЕ равны up_x из пейлоада: тот считается от bottom_price,
    # то есть от минимума после пика окна. У монеты со свежим
    # выносом это разные дна, и различие принципиально — от
    # bottom_price кратность выноса не видна вовсе.
    #
    # 0.0 означает «не мерили» и отличимо от единицы: порог,
    # сработавший на нуле, выбросил бы монету, про которую мы ничего
    # не знаем.
    peak_up_x: float = 0.0
    now_up_x: float = 0.0

    # Сколько баров назад была та вершина. База дневная — это дни.
    #
    # Без давности вершина к правилу завершения не пригодна: ход,
    # отданный год назад, движением не завершается, а сменяется
    # новым — монета за это время построила базу заново. По пробе
    # 16 августа пик окна старше шестидесяти дней у 45 монет из 61,
    # медиана 104 дня: без отсечки по сроку правило судило бы рынок
    # по позапрошлому циклу.
    #
    # −1 означает «не мерили» и отличимо от нуля: ноль — это вершина
    # сегодня, законное значение.
    peak_up_age: int = -1

    # ── Слой «жизнь контракта» ──
    # Кратность роста до пика ЖИЗНИ и падение от него к текущему дну.
    # Зачем отдельно: окно выше ограничено BOTTOM_LOOKBACK_DAYS, и у
    # монеты с листинговым пиком за окном growth_x ≈ 1 — «цикла не
    # было», хотя цикл был (HEMI). Расширять окно нельзя: оно общее
    # для всех подкейсов, а growth_x читает fuel в значении «СВЕЖАЯ
    # кратность = толпа застряла выше карты зон» — пик двухлетней
    # давности застрявшей толпы не означает. Жизнь — отдельный слой,
    # оконные величины он не трогает.
    # 0.0 означает «не мерили» (недельного ряда не было) и отличимо
    # от измеренной единицы.
    life_growth_x: float = 0.0
    life_drop_pct: float = 0.0

    # Сколько разгонов от дна монета уже отработала и какой был
    # крупнейшим.
    #
    # Разгон — подъём от дна выше RALLY_MIN_PCT с последующим
    # возвратом хотя бы наполовину. Требование возврата обязательно:
    # без него текущее незакрытое движение считалось бы отработанным
    # циклом, и признак «первый разгон» гас бы ровно тогда, когда он
    # нужен.
    rallies: int = 0

    # Сколько из них ВЕРНУЛИСЬ на дно, не пробив его глубже допуска.
    #
    # Отдельно от rallies, потому что отвечает на другой вопрос.
    # Отскок с возвратом на прежнее дно означает, что предложение по
    # этой цене снова разобрали: чем больше таких, тем живее монета.
    # Отскок, после которого цена ушла ниже, — раздача, и в этот счёт
    # он не входит, хотя отработанным разгоном остаётся.
    held_rallies: int = 0

    max_rally_pct: float = 0.0

    # Новое дно относительно старого, в процентах. Ноль и выше —
    # цена вернулась к прежнему дну и не пробила его.
    #
    # Знак здесь важнее величины: −2% и +2% это одно и то же
    # состояние, а −40% — уже другое. Поэтому величина отдаётся
    # как есть, а порог живёт в свойстве held.
    hold_pct: float = 0.0

    @property
    def peak_age_days(self) -> int:
        """Сколько баров назад стоял пик.

        Считается от конца ряда. Заполняется в build_drop:
        peak_idx живёт в координатах хвоста, и без длины хвоста
        величина не восстанавливается.
        """
        return self._peak_age

    @property
    def held(self) -> bool:
        """Дно удержано после последнего выноса.

        Вынос на большом объёме означает, что продавец вышел. Если
        цена вернулась к старому дну и не пробила его, предложение по
        этой цене кончилось. Если пробила — вынос был раздачей.

        Форма в обоих случаях одинакова: памп, слив, база. Различает
        их только это число, и до сих пор оно нигде не считалось.

        Допуск нужен: точное совпадение минимумов на дневках не
        встречается, а пробой на процент — это шум, а не смена
        состояния.
        """
        return self.rallies > 0 and self.hold_pct >= -HOLD_TOL_PCT

    @property
    def first_run(self) -> bool:
        """Текущее движение — первое после этого падения.

        Самое подтверждённое правило проекта: первый разгон после
        долгого падения — вынос, а не начало тренда (BICO, BMT, TUT,
        ACU). Правило до сих пор жило внутри flow_dormant побочным
        эффектом требования «отскок был и вернулся»; здесь оно
        становится величиной, которую видят все подкейсы.

        Ноль отработанных разгонов означает именно это: движения от
        дна ещё не было ни разу, значит идущее сейчас — первое.
        """
        return self.rallies == 0

    @property
    def deep(self) -> bool:
        return self.drop_pct >= DROP_DISTRUST_PCT

    @property
    def fresh(self) -> bool:
        """Дно поставлено недавно — уровни ещё не устоялись."""
        return 0 <= self.bars_since_bottom <= DROP_FRESH_BARS

    @property
    def distrust_zones(self) -> bool:
        """Глубокое и свежее падение обесценивает старые уровни.

        Прежняя карта строилась на объёмах, набранных по совсем другим
        ценам; после обвала на половину она описывает не сегодняшний
        рынок, а прошлый.
        """
        return self.deep and self.fresh


def build_drop(bars: Sequence[Bar],
               life_peak: float = 0.0, life_low: float = 0.0) -> DropContext:
    """Контекст падения по окну плюс слой «жизнь контракта».

    life_peak / life_low приходят из недельного ряда (_life_span в
    flow.py) и заполняют life_growth_x / life_drop_pct. Нули —
    честное «жизни не видели»: слой остаётся пустым, оконные
    величины считаются как раньше.
    """
    tail = bars[-BOTTOM_LOOKBACK_DAYS:] if len(bars) > BOTTOM_LOOKBACK_DAYS else bars
    if len(tail) < 5:
        return DropContext()

    peak_idx = max(range(len(tail)), key=lambda i: tail[i].high)
    peak = tail[peak_idx].high

    after = tail[peak_idx:]
    if not after:
        return DropContext()

    rel_bottom = min(range(len(after)), key=lambda i: after[i].low)
    bottom_idx = peak_idx + rel_bottom
    bottom = after[rel_bottom].low

    drop = (peak - bottom) / peak if peak > 0 else 0.0

    # Минимум ДО пика — точка отсчёта роста. Без неё growth_x
    # мерил бы падение, а не подъём.
    before = tail[:peak_idx + 1]
    low_before = min((b.low for b in before if b.low > 0), default=0.0)
    growth = (peak / low_before) if low_before > 0 else 1.0

    rs = _count_rallies(tail[bottom_idx:])

    # ── Ход от минимума окна ──
    # Пара для правила завершения цикла: до какой высоты монета
    # уходила от своей базы и где стоит сейчас. Обе от ОДНОГО дна —
    # минимума окна, а не от bottom_price: тот ищется после пика
    # окна, и у монеты со свежим выносом оказывается ВЫШЕ базы, с
    # которой вынос начинался.
    #
    # Максимум берётся после минимума, а не по всему окну: ход,
    # случившийся до базы, к этой базе отношения не имеет.
    #
    # Считается по high и low, а не по close: вынос, отыгранный
    # внутри бара, всё равно был — в нём торговали.
    lows_w = [(i, b.low) for i, b in enumerate(tail) if b.low > 0]
    peak_age = -1
    if lows_w:
        low_i, low_w = min(lows_w, key=lambda p: p[1])
        highs_after = [(i, b.high) for i, b in enumerate(tail[low_i:], low_i)
                       if b.high > 0]
        if highs_after:
            peak_i, peak_after = max(highs_after, key=lambda p: p[1])
            # Баров от вершины до правого края. База дневная, значит
            # это дни.
            peak_age = len(tail) - 1 - peak_i
        else:
            peak_after = 0.0
        last_close = tail[-1].close
        peak_up = peak_after / low_w if low_w > 0 and peak_after > 0 else 0.0
        now_up = last_close / low_w if low_w > 0 and last_close > 0 else 0.0
    else:
        peak_up = now_up = 0.0

    # Слой жизни. Падение меряется от пика жизни к ТЕКУЩЕМУ дну окна:
    # вопрос будущего гейта — «монета выросла и обвалилась», и дно у
    # него то же, у которого цена стоит сейчас.
    life_growth = (life_peak / life_low) if life_peak > 0 and life_low > 0 else 0.0
    life_drop = ((life_peak - bottom) / life_peak) if life_peak > 0 and bottom > 0 else 0.0

    return DropContext(
        peak_price=peak,
        peak_idx=peak_idx,
        peak_up_x=_clip(peak_up, 0.0, 10000.0),
        now_up_x=_clip(now_up, 0.0, 10000.0),
        peak_up_age=peak_age,
        bottom_price=bottom,
        bottom_idx=bottom_idx,
        drop_pct=_clip(drop, 0.0, 1.0),
        bars_since_bottom=len(tail) - 1 - bottom_idx,
        _peak_age=len(tail) - 1 - peak_idx,
        growth_x=_clip(growth, 1.0, 1000.0),
        rallies=rs.count,
        held_rallies=rs.held_count,
        max_rally_pct=rs.max_pct,
        hold_pct=rs.hold_pct,
        life_growth_x=_clip(life_growth, 0.0, 1000.0),
        life_drop_pct=_clip(life_drop, 0.0, 1.0),
    )


@dataclass
class RallyStats:
    """Итог обхода разгонов. Структура, а не кортеж, и это по делу.

    Прежняя редакция возвращала кортеж, и однажды из трёх точек
    выхода вернулись два значения вместо трёх — распаковка на
    стороне вызова падала только на монетах с короткой историей,
    то есть не сразу. Добавление поля в структуру такого класса
    ошибок не создаёт вовсе.
    """
    count: int = 0
    held_count: int = 0
    max_pct: float = 0.0
    hold_pct: float = 0.0


def _count_rallies(after: Sequence[Bar]) -> RallyStats:
    """Сколько ОТРАБОТАННЫХ разгонов было после дна и какой крупнейший.

    Отработанный — поднялся выше RALLY_MIN_PCT от опоры и вернул
    хотя бы RALLY_RETRACE_MIN пройденного. Возврат в определении
    обязателен: без него текущее незакрытое движение засчиталось бы
    как цикл, и признак «первый разгон» гас бы ровно в тот момент,
    когда он нужен.

    Явный автомат из двух состояний, а не бегущие максимум с
    минимумом. Первая редакция считала одним проходом и на одном
    отскоке давала два разгона, на двух — девять: после засчитанного
    цикла максимум сохранялся, опора продолжала сползать, и из хвоста
    того же падения собирался фантомный следующий цикл.

    В поиске опора едет вниз за ценой — это ещё формирование дна.
    В разгоне опора зафиксирована, и считается отданная доля хода.
    """
    if len(after) < 4:
        return RallyStats()

    lows = [b.low for b in after if b.low > 0]
    if not lows:
        return RallyStats()

    base = lows[0]
    top = base
    in_rally = False
    count, best = 0, 0.0
    # Опора ПЕРЕД последним засчитанным разгоном и дно ПОСЛЕ него.
    # Разница между ними и есть удержание: пробила цена прежнее дно
    # или встала на нём.
    hold_from, hold_to = 0.0, 0.0

    # По паре на каждый засчитанный разгон: опора до него и самый
    # низкий минимум после него.
    #
    # Второе число живое: пока идёт поиск следующего разгона, опора
    # едет вниз за ценой, и вместе с ней едет запись. Иначе разгон,
    # вернувшийся ровно на дно, а через неделю провалившийся, до
    # конца обхода считался бы удержавшим.
    spans: list[list[float]] = []

    for b in after:
        if b.low <= 0 or b.high <= 0:
            continue
        if not in_rally:
            if b.low < base:
                base = b.low
                # Опора уехала вниз — уезжает и минимум последнего
                # разгона: удержание меряется по факту, а не по
                # точке, где разгон закончился.
                if spans:
                    spans[-1][1] = base
            if base > 0 and (b.high - base) / base * 100.0 >= RALLY_MIN_PCT:
                in_rally = True
                top = b.high
            continue

        if b.high > top:
            top = b.high
        span = top - base
        if span <= 0:
            in_rally = False
            continue
        if (top - b.low) / span >= RALLY_RETRACE_MIN:
            count += 1
            best = max(best, span / base * 100.0)
            # Запоминаем обе точки до переноса опоры: hold_from — дно,
            # с которого разгон начался, hold_to — куда вернулись.
            hold_from, hold_to = base, b.low
            spans.append([base, b.low])
            base = b.low
            top = base
            in_rally = False

    # После последнего разгона цена могла уйти ниже точки возврата —
    # тогда удержания нет, и меряем по фактическому минимуму, а не по
    # тому, где разгон закончился.
    if hold_from > 0:
        tail_low = min((b.low for b in after if b.low > 0), default=hold_to)
        hold_to = min(hold_to, tail_low)
        hold = (hold_to - hold_from) / hold_from * 100.0
    else:
        hold = 0.0

    # Удержавшие считаются по тому же допуску, что и свойство held:
    # порог один на понятие, иначе «дно удержано» в двух местах
    # означало бы разное.
    held_count = sum(
        1 for lo, hi in spans
        if lo > 0 and (hi - lo) / lo * 100.0 >= -HOLD_TOL_PCT
    )

    return RallyStats(count=count, held_count=held_count,
                      max_pct=best, hold_pct=hold)


# ─────────────────────────────────────────────────────────────
# Контекст семейства
# ─────────────────────────────────────────────────────────────
@dataclass
class FlowContext:
    """Всё, что подкейсы читают вместо собственных расчётов.

    Считается один раз на монету. Подкейсы обязаны брать зоны и поток
    отсюда — пять локальных реализаций отбора уровней уже расходились
    между собой.
    """

    symbol: str
    price: float
    bars: list[Bar]
    by_scale: dict[int, list[Bar]]
    events: list[Event]
    zones: list[Zone]
    flow: FlowState
    vortex: VortexState
    drop: DropContext
    rel_vol: float
    atr_share: float
    # Оборот за сутки. Заполняется диспетчером после сборки —
    # ядру он не нужен, подкейсам про ликвидность нужен.
    quote_volume_24h: float = 0.0

    # Восстановление объёма после дна: текущая норма против той,
    # что была на дне. Больше единицы — интерес вернулся.
    volume_recovery: float = 0.0

    # Ожидание в барах базового ряда. Подкейсы кладут его в
    # SubcaseSignal, а не считают сами.
    horizon_bars: int = 5

    # Причины отказа подкейсов: имя подкейса → текст.
    #
    # Живёт в контексте, а не в подкейсе, потому что контекст один на
    # монету и переживает весь прогон семейства, а подкейс возвращает
    # None и вместе с ним теряет всё, что знал. Без этого молчащий
    # подкейс неотличим от подкейса, которому нечего сказать.
    notes: dict[str, str] = field(default_factory=dict)

    @property
    def base(self) -> list[Bar]:
        """Базовый ряд. Имя, под которым его читают подкейсы."""
        return self.by_scale.get(1) or self.bars

    def reject(self, subcase: str, reason: str) -> None:
        """Записывает причину отказа и возвращает None.

        Возврат именно None, а не объект с флагом: контракт подкейса —
        SubcaseSignal либо None, третьего состояния диспетчер не знает.
        Поэтому вызов стоит в форме `return ctx.reject(...)` — отказ и
        его причина фиксируются одним выражением, и забыть записать
        причину, оставив голый `return None`, физически труднее.

        Первая запись побеждает: подкейс выходит на первом же
        несовпадении, и именно оно — настоящая причина. Затирать её
        поздними проверками было бы враньём о порядке.
        """
        self.notes.setdefault(subcase, reason)
        return None

    @property
    def growth_x(self) -> float:
        """Кратность роста до пика. Имя, под которым читает fuel.

        Величина живёт в DropContext; здесь короткий доступ, чтобы
        подкейс не знал, из какого куска контекста она берётся.
        """
        return self.drop.growth_x

    @property
    def distrust_zones(self) -> int:
        """Сколько нижних уровней обязано провалиться до доверия.

        Число, а не флаг: подкейсы сравнивают его с числом зон
        под кандидатом. Ядро отдаёт булево «карта устарела» —
        здесь оно переводится в дозировку.
        """
        if not self.drop.distrust_zones:
            return 0
        # Глубже обвал — больше уровней должно быть проверено
        # заново. Шкала грубая намеренно: точности тут неоткуда
        # взяться, важен лишь порядок величины.
        if self.drop.drop_pct >= 0.75:
            return 2
        return 1

    # ── общие помощники ──────────────────────────────────────
    def zones_below(self, near_pct: float = ZONE_NEAR_PCT) -> list[Zone]:
        return zones_below(self.zones, self.price, near_pct)

    def zones_above(self, near_pct: float = ZONE_NEAR_PCT) -> list[Zone]:
        return zones_above(self.zones, self.price, near_pct)

    def trusted_zones_below(self, near_pct: float = ZONE_NEAR_PCT) -> list[Zone]:
        """Уровни снизу с поправкой на недоверие после обвала.

        Правка Э-6: раньше здесь стояло обращение к
        `self.drop.distrust_zones` при том, что поле лежит не в
        DropContext, а рядом. Метод не падал ровно потому, что был
        мёртвым — его не вызывал ни один подкейс. Первый же вызов
        уронил бы семейство.

        Теперь свойство честно живёт в DropContext, а при недоверии
        остаются только уровни, подтверждённые несколькими масштабами
        и хотя бы раз протестированные ценой.
        """
        below = self.zones_below(near_pct)
        if not self.drop.distrust_zones:
            return below
        return [z for z in below if z.confirmed and z.tests > 0]

    def pick_zone_below(self, key, near_pct: float = ZONE_NEAR_PCT,
                        trusted: bool = True) -> Zone | None:
        """Лучший уровень снизу по переданному критерию.

        Критерий остаётся за подкейсом: hidden смотрит на тесты и сумму
        тиров, spring — на число событий, churn — на массу и зрелость.
        Общим был только отбор кандидатов, и он дублировался в пяти
        модулях. Дублировался — значит расходился: правка в одном месте
        не доезжала до остальных.
        """
        pool = self.trusted_zones_below(near_pct) if trusted else self.zones_below(near_pct)
        if not pool:
            return None
        return max(pool, key=key)

    def pick_zone_above(self, key, near_pct: float = ZONE_NEAR_PCT) -> Zone | None:
        """Ближайший завал сверху по критерию подкейса."""
        pool = self.zones_above(near_pct)
        if not pool:
            return None
        return max(pool, key=key)

    def nearest_below(self, near_pct: float = ZONE_NEAR_PCT) -> Zone | None:
        """Ближайший уровень снизу — типовая опора для стопа."""
        pool = self.trusted_zones_below(near_pct)
        if not pool:
            return None
        return max(pool, key=lambda z: z.price)

    def nearest_above(self, near_pct: float = ZONE_NEAR_PCT) -> Zone | None:
        """Ближайший уровень сверху — типовая первая цель."""
        pool = self.zones_above(near_pct)
        if not pool:
            return None
        return min(pool, key=lambda z: z.price)

    @property
    def overhead_weight(self) -> float:
        """Суммарная масса предложения над ценой.

        Читается fuel: чем легче потолок, тем свободнее ход. Считается
        по всем живым зонам сверху, а не только по ближним, — дальний
        завал тоже ограничивает, просто позже.
        """
        return sum(z.strength for z in self.zones_above(near_pct=1.0))

    @property
    def support_weight(self) -> float:
        """Суммарная масса опоры под ценой."""
        return sum(z.strength for z in self.trusted_zones_below(near_pct=1.0))

    @property
    def ready(self) -> bool:
        """Контекст пригоден для суждения."""
        return bool(self.bars) and self.price > 0 and bool(self.by_scale)

def _volume_recovery(bars: Sequence[Bar], drop: DropContext) -> float:
    """Норма объёма сейчас против нормы на дне.

    Дно ставится на панике, и объём там завышен. Если после него
    прошло достаточно баров и текущая норма к той же величине
    вернулась — на монету снова смотрят. Ноль означает «замерить
    нечего»: дна нет либо после него слишком мало истории.
    """
    if drop.bottom_idx < 0:
        return 0.0
    tail = bars[-BOTTOM_LOOKBACK_DAYS:] if len(bars) > BOTTOM_LOOKBACK_DAYS else bars
    idx = drop.bottom_idx
    if idx >= len(tail) or (len(tail) - 1 - idx) < BOTTOM_MIN_BARS_AFTER:
        return 0.0

    at_bottom = [b.norm_volume() for b in tail[max(0, idx - 5):idx + 5] if b.norm_volume() > 0]
    now = [b.norm_volume() for b in tail[-REL_VOLUME_WINDOW:] if b.norm_volume() > 0]
    if len(at_bottom) < 3 or len(now) < 3:
        return 0.0

    base = _median(at_bottom)
    if base <= 0:
        return 0.0
    return _clip(_median(now) / base, 0.0, REL_VOLUME_MAX)


def build_context(symbol: str, raw_bars: Sequence[Bar],
                  life_peak: float = 0.0, life_low: float = 0.0) -> FlowContext | None:
    """Единая сборка контекста монеты.

    Порядок важен: сначала масштабы, затем события по каждому масштабу,
    затем карта уровней по всем событиям сразу. Зоны собираются из
    объединённого списка — в этом весь смысл многомасштабности:
    уровень, который видят и базовый ряд, и десятидневка, сильнее того,
    что заметен только на одном.
    """
    bars = list(raw_bars)
    if len(bars) < MIN_BARS:
        return None

    price = bars[-1].close
    if price <= 0:
        return None

    by_scale: dict[int, list[Bar]] = {}
    for scale in AGG_SCALES:
        agg = aggregate(bars, scale) if scale > 1 else bars
        if len(agg) >= EVENT_NORM_WINDOW + RESPONSE_BARS:
            by_scale[scale] = agg

    if not by_scale:
        return None

    all_events: list[Event] = []
    for scale, scaled in by_scale.items():
        all_events.extend(find_events(scaled, scale))

    zones = build_zones(all_events, bars)
    drop = build_drop(bars, life_peak=life_peak, life_low=life_low)

    return FlowContext(
        symbol=symbol,
        price=price,
        bars=bars,
        by_scale=by_scale,
        events=all_events,
        zones=zones,
        flow=build_flow(bars),
        vortex=build_vortex(by_scale),
        drop=drop,
        # Последний бар неполный (fill ~0.5), и сырой quote занижал
        # оборот вдвое — фильтр ликвидности резал по половине суток.
        quote_volume_24h=(bars[-1].norm_volume() if bars else 0.0),
        volume_recovery=_volume_recovery(bars, drop),
        horizon_bars=DEFAULT_HORIZON_BARS,
        rel_vol=rel_volume(bars, len(bars) - 1),
        atr_share=_atr_share(bars, len(bars)),
    )
