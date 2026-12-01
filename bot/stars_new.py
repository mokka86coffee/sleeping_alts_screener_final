#!/usr/bin/env python3
"""ЗВЁЗДЫ «НОВЫЕ» (06.10.2026, владелец после RLC: «запиши это как главный признак для звёзд», «пусть все они будут в новых, все остальное
убери с экрана», «и звезды также должны приходить с причиной»).

Два признака, монета с любым из них — звезда «новые» (счёт на 456 монетах за пять недель — claude/research/movers_sign.md):
  1. ГЛАВНЫЙ: за окно STARS_NEW_FUEL_H часов интерес в МОНЕТАХ вырос от STARS_NEW_FUEL_OI_MIN % (с 10.10 01:54 UTC — 10 %) при цене не ниже начала окна.
     Условие по фандингу выключено (STARS_NEW_FUEL_FUND_ON); если фандинг всё окно в минусе — признак называется «шорты — топливо», иначе «интерес растёт».
  2. СКАЧОК ИНТЕРЕСА: интерес в монетах к тому, что был 5 дней назад, — от STARS_NEW_OI5D_X раз.
Источник — пульс скринера (pulse.json: неделя, шаг — прогон; старше — pulse_archive/). Интерес в монетах = oi_usd / price. Время — UTC (секунды эпохи).
Экран (render_intro.collect_items) и Телеграм (send_brief_telegram._new_soon) берут список отсюда; выключатель — STARS_NEW_ONLY в core_config.
    .venv/bin/python bot/stars_new.py   # список сейчас, с причинами (из корня; прокладки в корне нет — с ней importlib.reload в render_intro не перезагружал бы тело)
"""
# Слой: бот — звёзды «новые»
from __future__ import annotations

import gzip
import json
import time
from datetime import datetime, timezone
from pathlib import Path
import project_paths

try:
    from core_config import BASE_DIR
except ImportError:
    BASE_DIR = project_paths.ROOT

STARS_OFF = True            # 10.10 UTC, владелец: «убери звезды вообще свои» — звёзды «новые» не собираются: collect() даёт пустой список,
                            # экран «новые», Телеграм и кристаллы сайта пусты. За сутки 10.10 по признаку было 19 звёзд, медиана −2 %, до ×2 ни одной.
                            # False — вернуть как было. Прежние звёзды («скоро / могут») этим не возвращаются (STARS_NEW_ONLY в core_config).
STARS_QUEUE_TOP = True      # 12.10 02:40 UTC, владелец (по экрану «новые 0», после того как в Телеграм оставлено только «3 подряд в топе»): «тут тоже сделай
                            # то же самое» — звёзды экрана «новые» = монеты очереди, три прогона подряд в первых трёх местах (те же, что уходят в
                            # Телеграм: fast_state.queue_star_tg). False — экран снова пустой (мои признаки выключены выше).
QTOP, QRUNS = 3, 3          # те же мерки, что у кристаллов страницы бота (fast_state.Q_TOP, Q_RUNS): первые 3 места, 3 прогона подряд
# ВТОРАЯ КАТЕГОРИЯ «НА НЕДЕЛЕ» (12.10 03:40 UTC, владелец по W и MAGIC: «монета была в топе вчера, а пошла сегодня», «давай 2-ю категорию сделаем — монеты,
# которые были в первых от 5 раз подряд за неделю»). «В первых» читаю как первое место в очереди — так было у обоих его примеров (W «1 (8)», MAGIC); за неделю
# таких монет 10, а с серией от 5 в первых трёх местах — 28. Поменять чтение — WEEK_PLACE = 3.
WEEK_DAYS, WEEK_RUNS, WEEK_PLACE = 7, 5, 1
# Телеграм по монетам «на неделе» (12.10 03:50 UTC, владелец: «в тг присылаем их, если цена держится или растёт в течение часа или снова в первые вернулась,
# даже 1 раз»; «держится — значит не отдала ход больше 30%»; «или вернулась снова к −30% от вершины или больше»).
WEEK_GIVEBACK_PCT = 30      # «держится»: от вершины отдано не больше стольких процентов хода (ход — от цены, с которой монета стала первой, до вершины после этого)
WEEK_HOLD_MIN = 60          # столько минут подряд цена должна быть не ниже этого уровня
FRESH_S = 3 * 3600          # показание старше — монета из пульса выпала, не судим
JUMP_ALONE = False          # 07.10 владелец по LYN на экране (−30 % за сутки, «раздача после пика», а стоит звездой за один скачок интереса): «снова шансы 20 из 100»,
                            # «как казино»; до этого: «идем в точность и в уменьшение количества». Один скачок интереса звездой не делает — звезда только с главным
                            # признаком (шорты — топливо: интерес в монетах растёт, фандинг в минусе, цена не падает). Скачок остаётся пометкой у такой звезды.
                            # Счёт: в списке 06.10 07:15 UTC +10 % за день дали 4 из 9 монет с главным признаком и 0 из 3 с одним скачком; за пять недель скачок
                            # при стоящей цене — ×2 в 3 случаях из 76. True — вернуть, как было 06.10 (любой из двух признаков)
D = 86400


def _cfg() -> tuple[float, float, set]:
    try:
        from core_config import STARS_NEW_FUEL_H as h, STARS_NEW_OI5D_X as x, STARS_NEW_SKIP as sk
    except ImportError:
        h, x, sk = 8, 1.16, []
    return float(h), float(x), {str(s).upper() for s in sk}


def _fuel_min() -> tuple[float, float, bool]:
    """10.10 владелец: порог роста интереса за окно (%), порог фандинга (%, по модулю) и нужен ли фандинг вообще (с 10.10 01:54 UTC — нет)"""
    try:
        from core_config import STARS_NEW_FUEL_OI_MIN as a, STARS_NEW_FUEL_FUND_MIN as b, STARS_NEW_FUEL_FUND_ON as c
    except ImportError:
        a, b, c = 10.0, 0.03, False
    return float(a), float(b), bool(c)


def _rows(rs: list) -> list[tuple]:
    """(время, интерес в монетах, цена, фандинг) — только показания с интересом и ценой"""
    return [(float(r["t"]), float(r["oi_usd"]) / float(r["price"]), float(r["price"]), r.get("funding"))
            for r in rs if r.get("oi_usd") and r.get("price") and r.get("t")]


def _archive(t_from: float, t_to: float) -> dict:
    """показания из архива пульса за дни, покрывающие [t_from, t_to] (UTC-сутки в имени файла)"""
    out: dict = {}
    d = int(t_from // D) * D
    while d <= t_to:
        f = BASE_DIR / "pulse_archive" / (datetime.fromtimestamp(d, timezone.utc).strftime("%Y-%m-%d") + ".jsonl.gz")
        d += D
        if not f.exists():
            continue
        try:
            with gzip.open(f, "rt", encoding="utf-8") as fh:
                for ln in fh:
                    try:
                        r = json.loads(ln)
                    except ValueError:
                        continue
                    if r.get("oi_usd") and r.get("price") and t_from <= float(r.get("t") or 0) <= t_to:
                        out.setdefault(r["sym"], []).append((float(r["t"]), float(r["oi_usd"]) / float(r["price"]), float(r["price"]), r.get("funding")))
        except OSError:
            continue
    return out


def queue_top(now: float | None = None) -> list[dict]:
    """звёзды очереди: монеты, которые QRUNS последних прогонов подряд стоят в первых QTOP местах (output/queue_log.jsonl); первая в очереди — первой.
    Журнал старше FRESH_S — пусто. Формат записи — как у collect()."""
    now = time.time() if now is None else now
    p = BASE_DIR / "output" / "queue_log.jsonl"
    try:
        with p.open("rb") as f:
            f.seek(0, 2); n = f.tell(); f.seek(max(0, n - 3_000_000))   # прогон — около 300 КБ строк, берём с запасом
            tail = f.read().decode("utf-8", "ignore").splitlines()[1:]
    except OSError:
        return []
    by: dict = {}
    for ln in tail:
        if '"place": null' in ln or '"place"' not in ln:
            continue
        try:
            r = json.loads(ln)
        except ValueError:
            continue
        if r.get("sym") and r.get("place") is not None and r.get("at"):
            by.setdefault(r["at"], {})[r["sym"]] = r
    runs = sorted(by)[-QRUNS:]
    if len(runs) < QRUNS:
        return []
    t_last = datetime.strptime(runs[-1], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()
    if now - t_last > FRESH_S:
        return []
    out = []
    for sym, cur in by[runs[-1]].items():
        places = [int(by[a][sym]["place"]) if sym in by[a] else None for a in runs]
        if not all(pl is not None and pl <= QTOP for pl in places):
            continue
        name = sym.replace("USDT", "")
        path = " → ".join(str(pl) for pl in places)
        chg = cur.get("px_chg_pct"); v2c = cur.get("vol_to_cap")
        g = [f"места: {path}"]
        if chg is not None:
            g.append(f"ход с начала суток UTC {float(chg):+.1f}%")
        if isinstance(v2c, (int, float)):
            g.append(f"оборот к капитализации {float(v2c) * 100:.0f}%")
        head = "три прогона подряд в топе очереди"
        out.append({"n": name, "sym": sym, "g": 0, "sub": " ‖ ".join([head] + g), "why": head + " · " + " · ".join(g), "run": None, "dd": None,
                    "fuel": False, "jump": False, "rel": -float(sum(places)), "t": t_last, "bright": 1.0})   # 12.10 владелец: «звёзды все должны гореть» — полная яркость у каждой
    out.sort(key=lambda x: -x["rel"])
    return out


def queue_week(now: float | None = None) -> list[dict]:
    """монеты «на неделе»: за WEEK_DAYS суток была серия от WEEK_RUNS прогонов подряд на месте не ниже WEEK_PLACE (output/queue_log.jsonl), свежая серия первой.
    У каждой: n — прогонов в последней такой серии, t_from / t_to — её начало и конец (unix UTC), day — день (дни) серии, first_now — стоит ли в первых сейчас,
    left_at — прогон, на котором последний раз ушла из первых (unix; None — ещё там), px_left — цена на последнем прогоне в первых, back_from — начало
    последнего захода в первые уже ПОСЛЕ серии (unix; None — не возвращалась), place_now / px_now / chg / v2c — из последнего прогона (если монета в очереди)."""
    now = time.time() if now is None else now
    lo = datetime.fromtimestamp(now - WEEK_DAYS * 86400, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    marks = tuple(f'"place": {k},' for k in range(1, WEEK_PLACE + 1))
    runs: list = []; first: dict = {}; cur_at = None; cur_lines: list = []
    try:
        with (BASE_DIR / "output" / "queue_log.jsonl").open(encoding="utf-8") as f:
            for ln in f:
                i = ln.find('"at": "')
                if i < 0:
                    continue
                at = ln[i + 7:i + 27]
                if at < lo:
                    continue
                if at != cur_at:
                    cur_at, cur_lines = at, []
                cur_lines.append(ln)
                if '"sym": "_BG"' in ln:
                    runs.append(at)
                elif any(m in ln for m in marks):
                    try:
                        r = json.loads(ln)
                    except ValueError:
                        continue
                    if r.get("sym") and r.get("place") is not None and int(r["place"]) <= WEEK_PLACE:
                        first.setdefault(r["sym"], {})[at] = r.get("px")
    except OSError:
        return []
    runs = sorted(set(runs))
    if not runs:
        return []
    ts = {a: datetime.strptime(a, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp() for a in runs}
    last: dict = {}
    for ln in cur_lines if cur_at == runs[-1] else []:
        try:
            r = json.loads(ln)
        except ValueError:
            continue
        if r.get("sym") and r.get("sym") != "_BG":
            last[r["sym"]] = r
    out = []
    for sym, hit in first.items():
        groups = []; g = None
        for k, a in enumerate(runs):
            if a in hit:
                g = [k, k] if g is None else [g[0], k]
            elif g is not None:
                groups.append(g); g = None
        if g is not None:
            groups.append(g)
        big = [x for x in groups if x[1] - x[0] + 1 >= WEEK_RUNS]
        if not big:
            continue
        b, gl = big[-1], groups[-1]
        d0, d1 = datetime.fromtimestamp(ts[runs[b[0]]], timezone.utc), datetime.fromtimestamp(ts[runs[b[1]]], timezone.utc)
        day = f"{d0:%d.%m}" if d0.date() == d1.date() else f"{d0:%d.%m}–{d1:%d.%m}"
        cur = last.get(sym) or {}
        out.append({"sym": sym, "name": sym.replace("USDT", ""), "n": b[1] - b[0] + 1, "t_from": ts[runs[b[0]]], "t_to": ts[runs[b[1]]], "day": day,
                    "hours": f"{d0:%H:%M}–{d1:%H:%M}", "first_now": gl[1] == len(runs) - 1,
                    "left_at": ts[runs[gl[1] + 1]] if gl[1] < len(runs) - 1 else None, "px_left": hit.get(runs[gl[1]]), "px_from": hit.get(runs[b[0]]),
                    "back_from": ts[runs[gl[0]]] if gl[0] > b[1] else None,
                    "place_now": cur.get("place"), "px_now": cur.get("px"), "chg": cur.get("px_chg_pct"), "v2c": cur.get("vol_to_cap")})
    out.sort(key=lambda x: -x["t_to"])
    return out


def _week_items(now: float | None, skip: set) -> list[dict]:
    """монеты «на неделе» в формате звёзд экрана; группа 1 с подписью «на неделе», если загруженный экран её умеет (render_intro.WEEK_GROUP), иначе — в общей"""
    import sys
    g = 1 if getattr(sys.modules.get("render_intro"), "WEEK_GROUP", False) else 0
    out = []
    for w in queue_week(now):
        if w["sym"] in skip:
            continue
        where = ("сейчас первая" if w["first_now"] else f"сейчас место {w['place_now']}" if w.get("place_now") else "сейчас вне очереди")
        head = "на неделе"
        grp = [f"была первой {w['n']} прогонов подряд {w['day']} ({w['hours']} UTC)", where]
        if w.get("chg") is not None:
            grp.append(f"ход с начала суток UTC {float(w['chg']):+.1f}%")
        out.append({"n": w["name"], "sym": w["sym"], "g": g, "sub": " ‖ ".join([head] + grp), "why": head + " · " + " · ".join(grp), "run": None, "dd": None,
                    "fuel": False, "jump": False, "rel": w["t_to"] / 1e6, "t": w["t_to"], "bright": 1.0})
    return out


def _with_bubbles(items: list[dict], now: float | None) -> list[dict]:
    """12.10 владелец: пузыри рыночных заявок «на наших звёздах»; «дат не надо никаких и не надо последний — были белые или нет» — в подписи звезды
    только число белых пузырей (рыночные продажи под свечой) на получасовках за неделю, если они были"""
    try:
        import market_bubbles as mb
    except ImportError:
        return items
    for it in items:
        try:
            n = mb.white_count(it["sym"], now)
        except Exception:  # noqa: BLE001
            n = 0
        if n:
            it["sub"] = it["sub"] + f" ‖ белых пузырей за неделю: {n}"
            it["why"] = it["why"] + f" · белых пузырей за неделю: {n}"
    return items


def collect(now: float | None = None) -> list[dict]:
    """звёзды «новые», ярчайшая первой; у каждой — sub (группы через « ‖ », как у прежних звёзд) и why (полный довод)"""
    if STARS_QUEUE_TOP:
        top = queue_top(now)
        return _with_bubbles(top + _week_items(now, {x["sym"] for x in top}), now)   # 12.10: первая категория — три прогона подряд в топе, вторая — «на неделе»
    if STARS_OFF:
        return []
    now = time.time() if now is None else now
    H, X, skip = _cfg()
    try:
        pulse = json.loads((BASE_DIR / "pulse.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    arch = None
    out = []
    for sym, rs in pulse.items():
        if sym == "_meta" or sym.replace("USDT", "").upper() in skip:
            continue
        r = _rows(rs)
        if len(r) < 3 or now - r[-1][0] > FRESH_S:
            continue
        t, oi, px, fu = r[-1]
        oi_min7 = min(x[1] for x in r)
        px_min7 = min(x[2] for x in r)
        # 1. шорты — топливо
        w = [x for x in r if x[0] >= t - H * 3600]
        _oi_min, _fu_min, _fu_on = _fuel_min()
        neg = len(w) >= 3 and all(x[3] is not None and x[3] < 0 for x in w)                       # фандинг всё окно в минусе — тогда это «шорты — топливо»
        fuel = (len(w) >= 3 and t - w[0][0] >= 0.75 * H * 3600 and oi > w[0][1] and px >= w[0][2]
                and (oi / w[0][1] - 1) * 100 >= _oi_min                                          # 10.10 владелец «да»: рост интереса за окно от 10 %
                and (not _fu_on or (neg and fu is not None and fu <= -_fu_min)))                 #   без условия по фандингу (STARS_NEW_FUEL_FUND_ON)
        # 2. скачок интереса за 5 дней: показание из окна [t−6 дн, t−5 дн+3 ч] — из пульса, иначе из архива
        old = [x for x in r if t - 6 * D <= x[0] <= t - 5 * D + 3 * 3600]
        if not old:
            if arch is None:
                arch = _archive(now - 6 * D - FRESH_S, now - 5 * D + 3 * 3600)
            old = sorted(x for x in arch.get(sym, []) if t - 6 * D <= x[0] <= t - 5 * D + 3 * 3600)
        oi5 = oi / old[-1][1] if old and old[-1][1] else None
        px5 = px / old[-1][2] if old and old[-1][2] else None
        jump = oi5 is not None and oi5 >= X
        if not (fuel or (jump and JUMP_ALONE)):
            continue
        name = sym.replace("USDT", "")
        head = " · ".join(n for n, ok in (("шорты — топливо" if neg else "интерес растёт", fuel), ("скачок интереса", jump)) if ok)
        g_oi = [f"×{oi / oi_min7:.1f} к минимуму недели"]
        if len(w) >= 2 and w[0][1]:
            g_oi.append(f"за {H:.0f} ч {(oi / w[0][1] - 1) * 100:+.0f}%")
        if oi5 is not None:
            g_oi.append(f"за 5 дн ×{oi5:.2f}")
        g_fu = [f"{fu:+.3f}%" if fu is not None else "—"]
        if fuel and neg:
            g_fu.append(f"в минусе все {H:.0f} ч")
        g_px = []
        if len(w) >= 2 and w[0][2]:
            g_px.append(f"за {H:.0f} ч {(px / w[0][2] - 1) * 100:+.0f}%")
        if px5 is not None:
            g_px.append(f"за 5 дн ×{px5:.2f}")
        g_px.append(f"от минимума недели ×{px / px_min7:.2f}")
        sub = " ‖ ".join([head, "интерес: " + " · ".join(g_oi), "фандинг: " + " · ".join(g_fu), "цена: " + " · ".join(g_px)])
        why = []
        if fuel and neg:
            why.append(f"шорты — топливо: за {H:.0f} ч интерес в монетах вырос на {(oi / w[0][1] - 1) * 100:+.0f}%, фандинг всё это время в минусе, цена не упала — новые позиции это шорты, их выкупают")
        elif fuel:
            why.append(f"интерес растёт: за {H:.0f} ч интерес в монетах вырос на {(oi / w[0][1] - 1) * 100:+.0f}% при цене не ниже начала окна (10.10: без условия по фандингу)")
        if jump:
            why.append(f"скачок интереса: в монетах ×{oi5:.2f} за 5 дней при цене ×{px5:.2f} (в счёте 06.10 такие дали ×2 в 15 случаях из 227 против 29 из 2040)")
        why.append(f"интерес ×{oi / oi_min7:.1f} к минимуму недели · фандинг {fu:+.3f}%" if fu is not None else f"интерес ×{oi / oi_min7:.1f} к минимуму недели")
        grow = (oi / w[0][1] - 1) * 100 if (len(w) >= 2 and w[0][1]) else 0.0
        out.append({"n": name, "sym": sym, "g": 0, "sub": sub, "why": " · ".join(why), "run": None, "dd": None, "fuel": fuel, "jump": jump,
                    "rel": grow if fuel else (oi5 or 0.0), "t": t})
    # порядок: главный признак (шорты — топливо) первым — с обоими признаками выше, внутри по росту интереса за окно; дальше одни скачки — по размеру скачка.
    # На экран идут первые MAX_NAMES; яркость — по месту, от 1.0 к 0.45.
    out.sort(key=lambda it: (not it["fuel"], not it["jump"] if it["fuel"] else False, -it["rel"]))
    for i, it in enumerate(out):
        it["bright"] = 1.0 if len(out) < 2 else max(0.45, 1.0 - 0.55 * i / 11)
    return out


if __name__ == "__main__":
    for it in collect():
        print(it["n"]); [print("   " + p) for p in it["sub"].split(" ‖ ")]
