"""Правило выхода (Р-11, уточнённое Р-17). Говорит «пора смотреть».

Самая дорогая дыра проекта: правила выхода не было. BLESS сходила
×2.4 от входа и вернулась на 36% ниже — весь разрыв между
механическим портфелем и портфелем по правилам сидел здесь.

Стоп и выход — РАЗНЫЕ защиты (Р-17). build_stop держит уровень в
коридоре 2–14% и защищает от УДАРА. В фигуре, где монета ходит вдвое
и медленно возвращается, стоп на 14% срабатывает на обычном дыхании,
а просадка на 36% не срабатывает никогда: цена пришла туда постепенно,
ни разу не дав дневного хода до уровня. Выход защищает от
ИСТОЩЕНИЯ — и одно не заменяет другое ни в какую сторону.

Три половины, и по отдельности они не работают.

1. КАЛЕНДАРНАЯ — дедлайн. Крупный инсайдерский транш есть окончание
   любого роста, и рынок отрабатывает дату ЗА НЕСКОЛЬКО ДНЕЙ ДО
   (показала LAB). Расширена 22.08: не только разлоки монеты, но и
   макродаты частокола (Р-7) — Джексон-Хоул и ФРС двигают весь рынок
   с непредсказуемым знаком, и календарь из одних разлоков слеп
   наполовину.
2. ПОТОКОВАЯ — открытый интерес против цены. Рост OI при стоящей или
   падающей цене ПОСЛЕ хода означает, что толпу завели и идёт
   раздача. Проверено на ESPORTS и ONG, подтверждено формой BLESS.
   Читается из пульса: он пишет цену и oi_usd по всей выборке каждый
   прогон.
3. СДЕЛОЧНАЯ — крупная продажа на свежих барах при монете выше входа.
   Поле bigSells/bigMarks уже считается интрадей-слоем.

Почему вместе. Календарь без потока выгонит из живого движения раньше
времени. Поток без календаря продержит до самой даты, когда выходить
уже поздно. Сделочная половина одна ничего не значит: крупная продажа
на монете НИЖЕ входа — это чужой убыток, а не раздача нашей прибыли.

Чего пункт НЕ делает и делать не будет: не выходит автоматически и не
предсказывает вершину. Он говорит «пора смотреть» и называет причину;
решение остаётся за человеком — ровно как со входом.
"""
# Слой: контроллер — правило выхода (Р-11, Р-17)

from __future__ import annotations

import json
import os
from datetime import datetime, timezone

from analytics_pulse import PULSE_PATH

# Календарная половина: за сколько дней до даты история теряет смысл.
# Тот же горизонт, что у календаря частокола (Р-7) и связки (Р-12) —
# один на весь проект, чтобы не объяснять разницу при расхождении.
EXIT_DEADLINE_DAYS = 5

# Потоковая половина. Раздача = OI прибавил при цене, которая стоит
# или падает. Пороги прикидочные (Р-9 заменит процентилями), но
# асимметричные намеренно: рост OI должен быть ЗАМЕТНЫМ, а движение
# цены — всего лишь невыразительным. Раздача не требует падения; ей
# достаточно, чтобы цена перестала расти, пока плечо прибывает.
EXIT_OI_UP_PCT = 8.0
EXIT_PX_FLAT_PCT = 1.0
EXIT_FLOW_HOURS = 24

# ЗАСТРЯВШЕЕ ПЛЕЧО. Два условия сразу: интерес держится кратно выше
# тихой базы окна И цена уже далеко откатила от пика этого же окна.
# Порознь каждое ничего не значит: высокий OI на растущей цене — это
# просто набор, а откат при ушедшем плече — обычное остывание.
STUCK_OI_X = 2.5             # во сколько раз OI выше тихой базы
STUCK_PX_BACK_PCT = 35.0     # насколько цена отошла от пика окна

# Сделочная половина: сколько крупных продаж на свежем хвосте считать
# сигналом. Двойка, а не единица: одна крупная продажа бывает у любой
# монеты в любой день, две подряд — уже поведение.
EXIT_BIG_SELLS = 2


# Кэш разобранного пульса для _pulse_flow: тот же json.load, но один
# раз на состояние файла. Ключ — (путь, mtime_ns, размер); пульс
# переписывается каждый прогон, смена ключа заставляет перечитать.
#
# Отдаётся сама разобранная структура, без копии: _pulse_flow её
# только читает.
_pulse_file_cache_key: tuple[str, int, int] | None = None
_pulse_file_cache_parsed = None


def _pulse_file_parsed():
    """Разобранный pulse.json целиком, как его отдаёт json.load."""
    global _pulse_file_cache_key, _pulse_file_cache_parsed
    pulse_file_stat = os.stat(PULSE_PATH)
    cache_key = (str(PULSE_PATH), pulse_file_stat.st_mtime_ns, pulse_file_stat.st_size)
    if cache_key == _pulse_file_cache_key:
        return _pulse_file_cache_parsed
    with open(PULSE_PATH, encoding="utf-8") as f:
        pulse_file_parsed = json.load(f)
    _pulse_file_cache_key = cache_key
    _pulse_file_cache_parsed = pulse_file_parsed
    return pulse_file_parsed


def _pulse_flow(symbol: str, hours: int = EXIT_FLOW_HOURS) -> dict | None:
    """Ход цены и OI по монете за последние часы. None — нет ряда."""
    try:
        rows = (_pulse_file_parsed() or {}).get(symbol) or []
    except (OSError, ValueError):
        return None
    if len(rows) < 3:
        return None
    now_t = float(rows[-1].get("t") or 0)
    cut = now_t - hours * 3600
    window = [r for r in rows if float(r.get("t") or 0) >= cut]
    if len(window) < 2:
        return None
    first, last = window[0], window[-1]
    try:
        p0, p1 = float(first["price"]), float(last["price"])
        o0, o1 = float(first["oi_usd"]), float(last["oi_usd"])
    except (KeyError, TypeError, ValueError):
        return None
    if p0 <= 0 or o0 <= 0:
        return None
    # ЗАСТРЯВШЕЕ ПЛЕЧО (правка 23.08, случай ONG).
    # Суточная дельта отвечает «уходит ли плечо СЕЙЧАС» — и на этот
    # вопрос честно отвечает «уходит», когда OI откатывает от пика.
    # Но вопрос выхода другой: ОСТАЛОСЬ ли плечо после того, как ход
    # закончился. У ONG открытый интерес вырос с базы в пять раз до и
    # во время пампа, цена вернулась почти на старт — а OI остался
    # впятеро выше базы. Это не опустошение, это завершённая раздача:
    # толпа сидит в лонгах, и правило по суточной дельте её не видит.
    # Поэтому меряем УРОВЕНЬ против базы окна, а не изменение.
    oi_all = [float(r["oi_usd"]) for r in rows
              if r.get("oi_usd") and float(r.get("oi_usd") or 0) > 0]
    px_all = [float(r["price"]) for r in rows
              if r.get("price") and float(r.get("price") or 0) > 0]
    over_base = px_over_base = off_peak = None
    if len(oi_all) >= 4 and len(px_all) >= 4:
        # База — самая тихая четверть окна, а не первая точка: одна
        # точка может попасть в чей-то всплеск и увести всю меру.
        base_oi = sorted(oi_all)[max(0, len(oi_all) // 4 - 1)]
        base_px = sorted(px_all)[max(0, len(px_all) // 4 - 1)]
        if base_oi > 0:
            over_base = o1 / base_oi
        if base_px > 0:
            px_over_base = p1 / base_px
        peak_px = max(px_all)
        if peak_px > 0:
            off_peak = (1.0 - p1 / peak_px) * 100.0


    return {"px": (p1 / p0 - 1) * 100.0, "oi": (o1 / o0 - 1) * 100.0,
            "oiOverBase": over_base, "pxOverBase": px_over_base,
            "pxOffPeak": off_peak}


def exit_watch(star: dict, calendar_items: list[dict] | None = None) -> dict:
    """Сигнал «пора смотреть» по трём половинам.

    star — словарь звезды (в нём уже лежат unlockDays, chg, bigSells).
    calendar_items — items из составляющей calendar разрешения (Р-7);
    макродаты общие для всей выборки и приходят снаружи, а не читаются
    здесь заново.

    Возвращает {"watch": bool, "why": [...], "deadlineDays": int|None}.
    Пустой список причин — не «всё хорошо», а «поводов смотреть нет
    СЕЙЧАС»: правило не выносит вердикта о позиции.
    """
    why: list[str] = []
    deadline: int | None = None

    # Половины 1 и 3 имеют смысл только на монете ВЫШЕ входа: мы
    # защищаем прибыль от истощения, а не убыток от углубления — тем
    # занят стоп (Р-17).
    try:
        above = float(star.get("chg") or 0.0) > 0
    except (TypeError, ValueError):
        above = False

    # ── 1. Календарь монеты ──
    days = star.get("unlockDays")
    if days is not None:
        try:
            d = int(days)
        except (TypeError, ValueError):
            d = -1
        if 0 <= d <= EXIT_DEADLINE_DAYS:
            deadline = d
            when = ("сегодня" if d == 0 else
                    "завтра" if d == 1 else f"через {d} дн")
            why.append(f"транш {when} — дедлайн истории")

    # ── 1б. Календарь рынка (Р-7) ──
    # ТОЛЬКО риск-даты. Раньше сюда же проходили пункты kind="unlock",
    # а они в частоколе всегда про КОНКРЕТНУЮ монету: из-за этого на
    # карточке SKR висело «ENA — транш 2.71% обращения через 3 дн —
    # рынок качнёт», и та же чужая строка стояла у всей выборки разом
    # (разбор 31.08). Свой транш монеты разобран половиной 1 выше;
    # чужой мелкий не торопит никого, а место в самой срочной строке
    # занимает. Рыночный ФОН разлоков — это отдельный пункт частокола
    # с kind="macro", он сюда и не относился.
    for it in (calendar_items or []):
        if it.get("kind") == "risk" and not it.get("running"):
            d = int(it.get("days") or 0)
            if d <= EXIT_DEADLINE_DAYS:
                deadline = d if deadline is None else min(deadline, d)
                why.append(f"{it.get('title')} через {d} дн — рынок качнёт")
                break            # одного макро-повода достаточно

    # ── 2. Поток: OI против цены ──
    flow = _pulse_flow(str(star.get("t") or "") + "USDT")
    if flow and above:
        if flow["oi"] >= EXIT_OI_UP_PCT and flow["px"] <= EXIT_PX_FLAT_PCT:
            why.append(f"OI +{flow['oi']:.0f}% при цене {flow['px']:+.0f}% "
                       "— толпу завели, идёт раздача")

    # ── 2б. Застрявшее плечо: ход кончился, а позиции остались ──
    # Работает и НИЖЕ входа — в отличие от прочих половин. Причина:
    # здесь речь не о защите прибыли, а о том, что сверху висит толпа
    # в убытке, и каждый отскок будет ею продан. Это не истощение
    # позиции, это состояние рынка в монете.
    if flow and flow.get("oiOverBase") and flow.get("pxOffPeak") is not None:
        if (flow["oiOverBase"] >= STUCK_OI_X
                and flow["pxOffPeak"] >= STUCK_PX_BACK_PCT):
            why.append(
                f"плечо застряло: OI ×{flow['oiOverBase']:.1f} к базе, "
                f"а цена уже {flow['pxOffPeak']:.0f}% от пика — "
                "раздача состоялась, сверху толпа в убытке")

    # ── 3. Крупные продажи выше входа ──
    try:
        sells = int(star.get("bigSells") or 0)
        buys = int(star.get("bigBuys") or 0)
    except (TypeError, ValueError):
        sells = buys = 0
    if above and sells >= EXIT_BIG_SELLS and sells > buys:
        why.append(f"крупных продаж {sells} против {buys} покупок")

    return {"watch": bool(why), "why": why, "deadlineDays": deadline}
