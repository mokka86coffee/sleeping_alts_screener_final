#!/usr/bin/env python3
"""ДАННЫЕ ЖИВОЙ СТРАНИЦЫ БЫСТРОГО БОТА (27.09, владелец: «два круга — вход и в работе, из круга всплеском монета и цена-цель / цена для
входа; при наведении весь разбор как в телеграме и график, похожий на коингласс; страница обновляется сама, только из дома»).

build() → dict, пишется в output/fast_state.json (fast_tier каждые 3 мин; сервер fast_server.py рассылает странице по сокету).
  meta     — сессия (UTC+3: Сидней 00–03, Токио 03–10, Лондон 10–16, НЙ 16–24), ожидание первого часа, запрет дня, час выхода (R40–R42)
  entry    — кандидаты короткого списка fast_tier: цена сейчас, уровень входа = закрытие прошлой трёхминутки × (1 + FAST3_SPIKE_PCT),
             объём текущего бара к порогу (× FAST3_SPIKE_X медианы 30), интерес за час
  open     — открытые позиции обеих книг: вход, цель, стоп, выход по сроку, цена сейчас, итог
  closed   — закрытые с полуночи UTC+3: вход→выход, причина, итог, разбор (fast_reviews.jsonl)
  charts   — по монетам в работе и закрытым сегодня: трёхминутки 6 ч (цена, объём, CVD фьючерсов), CVD спота, интерес 5 м, фандинг,
             ликвидации по сторонам (наш поток cq_v2/liq)
  score    — счёт дня по книгам

    .venv/bin/python bot/fast_state.py            # собрать и записать output/fast_state.json
"""
# Слой: бот — данные живой страницы быстрого бота (смешано: модель — свечи, спот и интерес Binance)
from __future__ import annotations

import json
import statistics as st
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
from pathlib import Path
import project_paths

try:
    from core_config import BASE_DIR
except ImportError:
    BASE_DIR = project_paths.ROOT
sys.path.insert(0, str(BASE_DIR))
from core_http import get_json  # noqa: E402
import core_config as cc  # noqa: E402


def _hold(p: dict) -> int:
    """срок позиции в минутах с потолком R74 (06.10: «не должны сделки висеть больше 16 часов», кроме шорта «конец роста» от вершины пампа — 3 дня) — как fast_tier._hold_lim"""
    h = int(p.get("hold_min") or 0); cap = int(getattr(cc, "FAST3_MAX_HOLD_MIN", 0) or 0)
    return h if (not cap or p.get("pump_end")) else min(h, cap)

U = timezone.utc                    # 06.10 владелец: «всё должно быть в utc везде» — сессии и время в подписях считаются по UTC
L = timezone(timedelta(hours=3))    # ТОЛЬКО граница суток для доски и дневных списков сайта: сутки начинаются в 21:00 UTC (как было до 06.10).
                                    # От машины не зависит. Перенос границы на 00:00 UTC меняет числа доски за день — ждёт слова владельца.
OUT = BASE_DIR / "output" / "fast_state.json"
WIN = (("Токио", 0, 7), ("Лондон", 7, 13), ("Нью-Йорк", 13, 21), ("Сидней", 21, 24))   # часы UTC (06.10), как fast_tier.SES_WIN
WD = ["пн", "вт", "ср", "чт", "пт", "сб", "вс"]
BOOKS = (("всплеск/вынос", "paper_fast3"), ("пробуждение", "paper_wake"), ("очередь", "paper_queue"))   # 10.10: + книга «очередь» (R83)
B3 = 180_000
BOARD_STEP = 900   # шаг точек линий доски на странице, секунд (15 минут)
CHART_H = 6


def _read(p: Path, d):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return d


def _rows(p: Path) -> list[dict]:
    out = []
    try:
        for ln in p.open(encoding="utf-8"):
            try:
                out.append(json.loads(ln))
            except ValueError:
                pass
    except OSError:
        pass
    return out


def meta(now: float) -> dict:
    d = datetime.fromtimestamp(now, U)
    name, a, b = next(x for x in WIN if x[1] <= d.hour < x[2])
    o = d.replace(hour=a, minute=0, second=0, microsecond=0)
    end = o + timedelta(hours=b - a)
    ex = d.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(hours=cc.FAST3_SES_EXIT_H.get(name, b))
    mins = (d - o).total_seconds() / 60
    wd = WD[d.weekday()]
    late = (b - a) * 60 - mins <= cc.FAST3_SES_LATE_SKIP_MIN.get(name, 0)
    why = ("день " + wd + " (R42)") if wd in cc.FAST3_SKIP_DAYS else ("первый час сессии (R40)" if mins < cc.FAST3_SES_WAIT_MIN
                                                                        else ("поздно в сессии" if late else ""))
    return dict(t=int(now), ses=name, ses_start=int(o.timestamp()), ses_end=int(end.timestamp()), exit_at=int(ex.timestamp()),
                wd=wd, open_gate=not why, gate_why=why,
                gate_until=int((o + timedelta(minutes=cc.FAST3_SES_WAIT_MIN)).timestamp()) if mins < cc.FAST3_SES_WAIT_MIN else None)


def _k3(sym: str, limit: int) -> list[list]:
    return get_json("https://fapi.binance.com/fapi/v1/klines", {"symbol": sym, "interval": "3m", "limit": limit}, quiet_400=True,
                    weight=1 if limit <= 100 else 2) or []


def candidates() -> list[dict]:
    try:
        import fast_tier
        spike, _climax, info = fast_tier.short_list(all_coins=False)   # 30.09: для страницы — короткий список (все 528 монет тормозили сборку до 84 с)
    except Exception:  # noqa: BLE001
        return []

    def one(sym):
        k = _k3(sym, 33)
        if len(k) < 33:
            return None
        cl = k[:-1]; cur = k[-1]
        med = st.median(float(x[7]) for x in cl[-30:])
        prev_c = float(cl[-1][4]); px = float(cur[4]); lvl = prev_c * (1 + cc.FAST3_SPIKE_PCT)
        need_q = max(cc.FAST3_SPIKE_X * med, cc.FAST3_SPIKE_MINQ)
        return dict(sym=sym, px=px, level=lvl, dist=round((lvl / px - 1) * 100, 2) if px else None,
                    vol_x=round(float(cur[7]) / need_q, 2) if need_q else None, bar=round((px / prev_c - 1) * 100, 2),
                    oi1h=(info.get(sym) or {}).get("oi1h"), flip=((info.get(sym) or {}).get("oi1h") or 0) >= cc.FAST3_FLIP_OI1H)
    with ThreadPoolExecutor(4) as ex:
        out = [r for r in ex.map(one, spike) if r]
    return sorted(out, key=lambda r: (r["dist"] if r["dist"] is not None else 99))


def reviews() -> dict:
    return {r["key"]: r for r in _rows(BASE_DIR / "output" / "fast_reviews.jsonl")}


HIST_DAYS = 6   # 28.09 владелец: «стрелки по бокам с переключением на предыдущий день» — лента показывает сделки прошлых дней (6 дн)


# 04.10 22:30 владелец: «давай заменим, так будет честнее, + комиссия биржи»; «на бумаге все сделки пусть остаются как есть в боте, в итог
# только реальное число попадает» (до этого час стоял вычет 20 $ / 8 $ на сделку — «8$ это просто цифра с потолка»). Бумажный результат сделки
# (usd, res) остаётся как в журнале бота. Рядом поле real — что эта сделка дала на BingX по данным самой биржи: исполнения ордеров
# (продано минус куплено) плюс комиссии; фандинг не входит (за 02–04.10 это −2 $). Сделки, которых на бирже не было, — real = None, в итог дня не идут. Сделки, которые были
# на бирже, а в журнале бота их нет (пачка сканера 03.10), добавляются книгой «только BingX», чтобы итог дня равнялся бирже.
BX_FILLS = BASE_DIR / "output" / "bingx_fills.json"
BX_ONLY_BOOK = "только BingX"


def _bx_fills(now: float, since: float) -> list[dict]:
    """исполнения ордеров на BingX (цена, объём, комиссия каждого исполнения) — /trade/allFillOrders, кэш в output/bingx_fills.json, дочитывается
    с последнего запроса по суткам. Выбраны исполнения, а не /user/income: доход биржа отдаёт с опозданием на часы (04.10 в 22:30 кончался на 10:00)."""
    cache = _read(BX_FILLS, {}) or {}
    rows = {r["id"]: r for r in cache.get("rows") or []}
    start = max(since, float(cache.get("last") or 0) - 3600)
    try:
        import bingx_trader as bx
        c = bx.cfg(); a = start
        while a < now:
            b = min(a + 86400, now)
            r = bx.request("GET", "/openApi/swap/v2/trade/allFillOrders", {"startTs": int(a * 1000), "endTs": int(b * 1000), "tradingUnit": "COIN"}, c) or {}
            if r.get("code") != 0:
                raise RuntimeError(f"{r.get('code')} {r.get('msg')}")
            d = r.get("data") or {}
            for x in (d.get("fill_orders") if isinstance(d, dict) else d) or []:
                t = datetime.fromisoformat(str(x.get("filledTime"))).timestamp()
                k = f"{x.get('orderId')}|{x.get('filledTime')}|{x.get('price')}|{x.get('volume')}"
                rows[k] = dict(id=k, sym=x.get("symbol"), side=x.get("side"), ps=x.get("positionSide"), px=float(x.get("price") or 0), qty=float(x.get("volume") or 0),
                               amt=float(x.get("amount") or 0), fee=float(x.get("commission") or 0), t=t)
            a = b
        out = sorted(rows.values(), key=lambda r: r["t"])
        tmp = BX_FILLS.with_suffix(".tmp"); tmp.write_text(json.dumps(dict(last=now, rows=out), ensure_ascii=False), encoding="utf-8"); tmp.replace(BX_FILLS)
        return out
    except Exception as e:  # noqa: BLE001
        print(f"исполнения BingX: сбой {type(e).__name__}: {e} — беру кэш")
        return sorted(rows.values(), key=lambda r: r["t"])


def _bx_book() -> tuple[list, set]:
    """журнал зеркала BingX → сделки биржи: [{sym, bx, side, t_in, t_out, px_in, px_out, dead}], dead — лимит не исполнился, позиции не было;
    и монеты, открытые на бирже сейчас. Имя монеты на BingX берётся из запроса ордера рядом со входом."""
    trades, last_req, cur = [], {}, {}
    try:
        with open(BASE_DIR / "output" / "bingx_orders.jsonl", encoding="utf-8") as f:
            for ln in f:
                if '"kind": "req"' in ln:
                    if '"POST"' in ln and "/trade/order" in ln:
                        try:
                            e = json.loads(ln)
                        except ValueError:
                            continue
                        last_req = dict(t=float(e.get("t") or 0), bx=(e.get("params") or {}).get("symbol"))
                    continue
                try:
                    e = json.loads(ln)
                except ValueError:
                    continue
                k, sym, t = e.get("kind"), e.get("sym"), float(e.get("t") or 0)
                if k == "entry" and e.get("ok"):
                    bxs = last_req.get("bx") if last_req and t - last_req.get("t", 0) < 30 else None
                    if sym in cur:                                        # добор к открытой позиции (R63) — та же сделка
                        continue
                    cur[sym] = dict(sym=sym, bx=bxs or (sym[:-4] + "-USDT"), side=int(e.get("side") or 1), t_in=t, t_out=None, px_in=float(e.get("entry") or 0), px_out=None, dead=False)
                    trades.append(cur[sym])
                elif k in ("exit", "exit_manual") and sym in cur:
                    tr = cur.pop(sym); tr["t_out"] = t; tr["px_out"] = e.get("exit")
                    tr["dead"] = "лимит не исполнился" in str(e.get("why") or "")
                elif k == "entry_unfilled" and sym in cur:
                    tr = cur.pop(sym); tr["t_out"] = t; tr["dead"] = True
    except OSError:
        pass
    return trades, set((_read(BASE_DIR / "output" / "bingx_state.json", {}).get("open") or {}).keys())


def _bx_real(trades: list, fills: list) -> None:
    """каждой сделке биржи — её деньги по исполнениям: продано минус куплено по монете и стороне позиции за время жизни сделки, плюс комиссии
    (каждое исполнение идёт только в одну сделку). Объёмы входа и выхода не сошлись или исполнений нет — real остаётся None."""
    by = {}
    for r in fills:
        by.setdefault(r["sym"], []).append(r)
    used = set()
    for tr in sorted(trades, key=lambda x: x["t_in"]):
        tr["real"], tr["fee"] = None, 0.0
        if not tr["t_out"]:
            continue
        # 05.10 владелец: «буду руками сделки закрывать» — позицию, закрытую вручную на бирже, зеркало при выходе бота записывает как «лимит не исполнился,
        # позиции не было» (dead). Была она или нет, решают исполнения: есть вход и выход в равном объёме — сделка была, считаем её деньги.
        ps = "LONG" if tr["side"] == 1 else "SHORT"
        got = [r for r in by.get(tr["bx"], []) if r["id"] not in used and r["ps"] in (ps, "BOTH") and tr["t_in"] - 30 <= r["t"] <= tr["t_out"] + 120]
        buy = [r for r in got if r["side"] == "BUY"]; sell = [r for r in got if r["side"] == "SELL"]
        qb, qs = sum(r["qty"] for r in buy), sum(r["qty"] for r in sell)
        if not buy or not sell or abs(qb - qs) > 1e-9 * max(qb, qs, 1) + 1e-12:
            continue
        used.update(r["id"] for r in got)
        tr["dead"] = False
        tr["fee"] = round(sum(r["fee"] for r in got), 2)
        tr["real"] = round(sum(r["amt"] for r in sell) - sum(r["amt"] for r in buy) + tr["fee"], 2)
        opn, cls = (buy, sell) if tr["side"] == 1 else (sell, buy)
        tr["fill_in"] = sum(r["amt"] for r in opn) / sum(r["qty"] for r in opn); tr["fill_out"] = sum(r["amt"] for r in cls) / sum(r["qty"] for r in cls)


def _site_flags() -> tuple[dict, bool]:
    """11.10 владелец: «пересчитай все сделки бота по новым правилам, пусть они рисуются сразу по новой, по бирже везде выстави 0».
    → (сделки, которые по новым правилам не берутся: {«книга|монета|секунда входа»: причина}; показывать ли биржу)"""
    try:
        from core_config import MANUAL_BY_USER_SITE_NEW_RULES as _nr, MANUAL_BY_USER_BINGX_ON_SITE as _bx
    except ImportError:
        _nr, _bx = False, True
    skip = (_read(BASE_DIR / "output" / "recount_new_rules.json", {}) or {}).get("skip") or {} if _nr else {}
    return (skip if isinstance(skip, dict) else {}), bool(_bx)


def positions(now: float) -> tuple[list, list, list]:
    day0 = datetime.fromtimestamp(now, L).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    SKIP, BXON = _site_flags()
    # 13.10 владелец: «поставь у шортов стоп 15% вместо 10», «и пересчитай все сделки за последние 5 дней» — шорты, закрытые стопом 10 %, показываются с итогом,
    # какой дал бы стоп 15 % (claude/research/recount_stop15.py → output/recount_stop15.json); в причине выхода стоит «пересчёт». Мерка та же, что у отбора по правилам.
    ADJ = ((_read(BASE_DIR / "output" / "recount_stop15.json", {}) or {}).get("adjust") or {}) if (SKIP or _read(BASE_DIR / "output" / "recount_new_rules.json", None) is not None) else {}
    try:
        from core_config import MANUAL_BY_USER_SITE_NEW_RULES as _nr2
    except ImportError:
        _nr2 = False
    if not _nr2:
        ADJ = {}
    RV = reviews(); BXT, BXO = _bx_book()
    _bx_real(BXT, _bx_fills(now, day0 - (HIST_DAYS + 1) * 86400))
    for _t in BXT:
        _t["paired"] = False
    op, cl, hist = [], [], []
    for book, stem in BOOKS:
        stt = _read(BASE_DIR / "output" / f"{stem}.json", {})
        R = _rows(BASE_DIR / "output" / f"{stem}.jsonl")
        ent = {(r.get("sym"), round(float(r.get("at") or 0), 3)): r for r in R if r.get("kind") == "entry"}
        for sym, p in (stt.get("open") or {}).items():
            e, sd = float(p["px"]), int(p["side"])
            er = ent.get((sym, round(float(p["at"]), 3))) or {}
            op.append(dict(book=book, sym=sym, side=sd, entry=e, target=(None if not 0 < float(p.get("target") or 0) < 0.9 else e * (1 + sd * float(p["target"]))),   # 04.10: у позиции без цели (0 — шорты R58 и R65) цель не показываем, раньше рисовалась на цене входа
                           stop=(float(p["stop_px"]) if p.get("stop_px") else e * (1 - sd * float(p["stop"]))),      # 04.10: стоп, перенесённый в твх или на низ удержания, показываем как есть
                           tp=float(p["target"]), sl=float(p["stop"]), t_in=float(p["at"]), goal=_goal(p, e, sd),
                           exit_at=(int(p["t_ms"]) + B3) / 1000 + _hold(p) * 60, px=p.get("last_px"), rule=p.get("rule") or "",
                           oi1h_in=er.get("oi1h"), board6_in=(er.get("fon") or {}).get("board6"), bx=(sym in BXO) if BXON else None))
            _sk = SKIP.get(f"{book}|{sym}|{int(float(p['at']))}")       # 11.10: позиция открыта по прежним правилам — показываем с пометкой, после закрытия в итог не пойдёт
            if _sk:
                op[-1]["goal"] = f"по новым правилам этот вход не берётся ({_sk}) — в итог не пойдёт · " + (op[-1]["goal"] or "")
        for r in R:
            if not str(r.get("kind", "")).startswith("exit") or float(r.get("at") or 0) < day0 - HIST_DAYS * 86400:
                continue
            key = f"{book}|{r['sym']}|{int(float(r['at']))}"
            t_in = float(r.get("opened_at") or 0)
            if f"{book}|{r['sym']}|{int(t_in)}" in SKIP:                  # 11.10: по новым правилам (R84, R86, «свой ММ») бот бы эту сделку не взял — страница её не рисует и не считает
                continue
            tr = next((x for x in BXT if x["sym"] == r["sym"] and not x["paired"] and abs(x["t_in"] - t_in) < 1200), None)
            if tr:
                tr["paired"] = True
            _aj = ADJ.get(f"{book}|{r['sym']}|{int(t_in)}") or {}
            _tout = float(_aj.get("t_out") or r["at"])
            (cl if _tout >= day0 else hist).append(dict(book=book, sym=r["sym"], side=int(r.get("side") or 1), entry=float(r["px_in"]), exit=float(_aj.get("exit") or r.get("px_out") or 0),
                           t_in=t_in, t_out=_tout, why=_aj.get("why") or r.get("why_exit") or "", res=float(_aj["res"]) if _aj else float(r["result_pct"]),
                           usd=round(float(_aj["usd"]) if _aj else (float(r["usd"]) if r.get("usd") is not None else float(r["result_pct"]) * 5), 2),   # 29.09: сумма сделки берётся из записи; это БУМАЖНЫЙ результат, как в журнале бота
                           bx=bool(tr and not tr["dead"]) if BXON else None, real=(tr or {}).get("real") if BXON else None, fee=(tr or {}).get("fee") if BXON else None,    # 04.10: real — деньги этой сделки на BingX с комиссией (None — на бирже не было или биржа ещё не отдала)
                           rule=r.get("rule") or "", review=RV.get(key)))
    for tr in BXT:                                                        # были на бирже, а в журнале бота сделки нет — в итог дня идут по данным биржи
        if not BXON or tr["paired"] or tr["dead"] or tr.get("real") is None or tr["t_out"] < day0 - HIST_DAYS * 86400:
            continue
        pi, po = float(tr.get("fill_in") or tr["px_in"]), float(tr.get("fill_out") or tr["px_out"] or 0)
        (cl if tr["t_out"] >= day0 else hist).append(dict(book=BX_ONLY_BOOK, sym=tr["sym"], side=tr["side"], entry=pi, exit=po or pi, t_in=tr["t_in"], t_out=tr["t_out"],
                       why="закрыта на бирже", res=round((po / pi - 1) * tr["side"] * 100, 2) if pi and po else 0.0, usd=0.0, bx=True, real=tr["real"], fee=tr["fee"],
                       rule="сделка была на BingX, в журнале бота её нет", review=None))
    cl.sort(key=lambda x: -x["t_out"])
    hist.sort(key=lambda x: -x["t_out"])
    return op, cl, hist


def _liq(syms: set, t0: float) -> dict:
    """ликвидации по сторонам из нашего потока (OKX + Bybit), по трёхминуткам; сторона — кого вынесли"""
    out = {s: {} for s in syms}
    seen = set()
    for d in {datetime.fromtimestamp(t0, timezone.utc).date(), datetime.now(timezone.utc).date()}:
        for r in _rows(BASE_DIR / "cq_v2" / "liq" / f"{d}.jsonl"):
            s = r.get("sym")
            if s not in out or r.get("t", 0) < t0 * 1000:
                continue
            k = (r["t"], s, r.get("side"), r.get("usd"), r.get("src"))
            if k in seen:
                continue
            seen.add(k)
            b = int(r["t"]) // B3 * B3
            cell = out[s].setdefault(b, [0.0, 0.0])
            cell[0 if r.get("side") == "long" else 1] += float(r.get("usd") or 0)
    return out


def charts(syms: list[str]) -> dict:
    n = CHART_H * 20

    def one(sym):
        k = _k3(sym, n)
        if not k:
            return sym, None
        sk = get_json("https://api.binance.com/api/v3/klines", {"symbol": sym, "interval": "3m", "limit": n}, quiet_400=True, weight=2) or []
        oi = get_json("https://fapi.binance.com/futures/data/openInterestHist", {"symbol": sym, "period": "5m", "limit": CHART_H * 12},
                      quiet_400=True) or []
        pi = get_json("https://fapi.binance.com/fapi/v1/premiumIndex", {"symbol": sym}, quiet_400=True) or {}
        cvd = 0.0; bars = []
        for x in k:
            q, tb = float(x[7]), float(x[10]); cvd += 2 * tb - q
            bars.append([int(x[0]), float(x[1]), float(x[2]), float(x[3]), float(x[4]), round(q), round(cvd)])
        scvd, spot = 0.0, {}
        for x in sk:
            q, tb = float(x[7]), float(x[10]); scvd += 2 * tb - q
            spot[int(x[0])] = round(scvd)
        return sym, dict(bars=bars, spot=[spot.get(b[0]) for b in bars] if spot else None,
                         oi=[[int(x["timestamp"]), round(float(x["sumOpenInterestValue"]))] for x in oi],
                         funding=round(float(pi.get("lastFundingRate") or 0) * 100, 4) if pi else None)
    with ThreadPoolExecutor(4) as ex:
        res = dict(r for r in ex.map(one, syms) if r[1])
    if res:
        t0 = min(v["bars"][0][0] for v in res.values()) / 1000
        lq = _liq(set(res), t0)
        for s, v in res.items():
            v["liq"] = [lq.get(s, {}).get(b[0], [0.0, 0.0]) for b in v["bars"]]
    return res


def _goal(p: dict, e: float, sd: int) -> str:
    """04.10 владелец по карточке AGT («цели нет: выход по выносу лонгов, стопу или сроку» — «какой срок?», «надо дописывать: цели нет в философии, в боте цель есть всегда,
    просто это может быть не конкретная цена»): подпись цели для позиции без цены-цели — что именно её закроет и когда."""
    t = float(p.get("target") or 0)
    if 0 < t < 0.9:
        return ""
    if p.get("manual_exit_px"):                                          # 11.10: цена выхода, поставленная владельцем вручную
        return f"цель {float(p['manual_exit_px']):.6g} — поставлена владельцем вручную · выход по времени и стоп как были"
    ex = datetime.fromtimestamp((int(p["t_ms"]) + 180_000) / 1000 + _hold(p) * 60, U)
    hrs = _hold(p) / 60
    be = bool(p.get("stop_px")) and abs(float(p["stop_px"]) / e - 1) < 1e-6
    stp = "стоп в точке входа" if be else f"стоп {float(p.get('stop') or 0) * 100:.0f}%, после хода 5% — в точку входа"
    if p.get("pump_end"):                                                # R85 (11.10): шорт «конец роста» выходит ещё и у дна — числа владельца из общего конфига
        try:
            from core_config import MANUAL_BY_USER_PUMP_END_LOW_DAYS as _ld, MANUAL_BY_USER_PUMP_END_LOW_PCT as _lp
        except ImportError:
            _ld, _lp = 60, 20
        low = f" или цена не выше {_lp:g}% над дном за {_ld} дн" if _lp else ""
        return f"цель — выход по времени {ex:%d.%m %H:%M} UTC ({hrs:.0f} ч от входа){low} · {stp}"
    if p.get("slide"):
        return f"цель — выход по времени {ex:%d.%m %H:%M} UTC ({hrs:.0f} ч от входа) · {stp}"
    if sd == -1:
        return f"цель — вынос лонгов или срок {ex:%d.%m %H:%M} UTC · {stp}"
    return f"цель — срок {ex:%d.%m %H:%M} UTC · {stp}"


def score(cl: list[dict]) -> dict:
    out = {}
    for book, _ in BOOKS:
        g = [x for x in cl if x["book"] == book]
        out[book] = dict(n=len(g), win=sum(1 for x in g if x["res"] > 0), usd=round(sum(x["usd"] for x in g), 1))
    return out


# 03.10 23:30 владелец: «разобьём на 3 сводки за каждые 3 часа», «рост / нейтрально / падение» — вместо линий по 3 минуты на странице восемь трёхчасовых блоков на каждую из трёх строк.
# Граница «нейтрально» — типичный ход строки за 3 часа (медиана модуля по часовым данным TradingView 12.09–03.10, 220 блоков): доска 0.31 %, все монеты 0.42 %, BTC 0.27 %;
# при таких границах половина блоков нейтральные, по четверти — рост и падение.
# 04.10 03:50 владелец: «поставь пороги 0,57 и 0,59» — после смены состава (только крипто) и расчёта (медиана ходов за блок) прежние 0.31 / 0.42 давали треть нейтральных блоков;
# медиана модуля хода за блок на 23 днях часовых данных (10.09–02.10, 184 блока): доска 0.57 %, все монеты 0.59 %. Порог BTC прежний (про него владелец не говорил).
NEUTRAL_3H = (0.57, 0.59, 0.27)
_B3H: dict = {}
_P3H: dict = {}   # 08.10: {сегодня: {"k": номер идущего 3-часового блока, "n": сколько его получасов уже посчитано (1–5)}} — ширина ячейки на странице

# ── СОСТАВ ДОСКИ (04.10 03:40, владелец: «в доску и все монеты должны входить ТОЛЬКО крипто-монеты… всё некриптовое отбрасываем»; «делай правки медиан и доски и акций, золота»;
#    «всё, что я прислал, принимаю»). Делим по разметке самой Binance (fapi/v1/exchangeInfo): крипто = contractType PERPETUAL и underlyingType COIN. Всё остальное — не доска:
#    акции и ETF (EQUITY, HK_/KR_/CN_EQUITY), бумаги до размещения (PREMARKET), сырьё и металлы (COMMODITY), валюта (FX), индексы (INDEX: BTCDOM, ALL).
#    Поверх разметки — явный список BOARD_EXCLUDE: то, что Binance числит монетой, а по решению владельца в доску не входит.
#    Справочник читается раз в сутки и кладётся в output/board_universe.json (keep — состав, drop — кто отброшен и почему); не скачался — берётся прошлый файл.
BOARD_EXCLUDE = {"USDCUSDT": "стейблкоин", "PAXGUSDT": "золото (токен)", "XAUTUSDT": "золото (токен)"}
BOARD_TYPE_WHY = {"EQUITY": "акция или ETF США", "HK_EQUITY": "бумага Гонконга", "KR_EQUITY": "бумага Кореи", "CN_EQUITY": "бумага Китая", "PREMARKET": "компания до размещения",
                  "COMMODITY": "сырьё или металл", "FX": "валютная пара", "INDEX": "индекс, не монета"}
SNAP_LATE = 600   # снимок цен на начало 3-часового блока годится, если сборка успела за 10 минут от начала блока (техническая граница, не торговая)


def board_universe(now: float):
    """→ множество символов крипто-состава доски или None (справочника нет ни с биржи, ни в файле — тогда доска считается по всем, как раньше)"""
    f = BASE_DIR / "output" / "board_universe.json"; u = _read(f, {})
    day = datetime.fromtimestamp(now, L).strftime("%Y-%m-%d")
    if u.get("day") != day or not u.get("keep"):
        try:
            ex = get_json("https://fapi.binance.com/fapi/v1/exchangeInfo") or {}
            keep, drop = [], {}
            for x in ex.get("symbols", []):
                s_ = str(x.get("symbol", ""))
                if not s_.endswith("USDT") or x.get("status") != "TRADING":
                    continue
                if s_ in BOARD_EXCLUDE:
                    drop[s_] = BOARD_EXCLUDE[s_]
                elif x.get("contractType") == "PERPETUAL" and x.get("underlyingType") == "COIN":
                    keep.append(s_)
                else:
                    drop[s_] = BOARD_TYPE_WHY.get(str(x.get("underlyingType")), f"не крипто ({x.get('contractType')}/{x.get('underlyingType')})")
            if len(keep) >= 100:
                u = {"day": day, "t": now, "keep": sorted(keep), "drop": dict(sorted(drop.items()))}
                f.write_text(json.dumps(u, ensure_ascii=False), encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
    return set(u["keep"]) if u.get("keep") else None


def _blocks_old(day: str, rows: list, now: float) -> list:
    """прежний расчёт (до 04.10) — ход самого ряда между двумя моментами; остаётся запасным для блоков, где нет снимков цен"""
    d0 = datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=L).timestamp(); out = []
    def at(t):                                                            # значение на момент t: последняя точка не позже t (до первой точки — ноль, это 00:00)
        v = [0.0, 0.0, 0.0]
        for r in rows:
            if r[0] <= t + 90: v = r[1:4]
            else: break
        return v
    last_t = rows[-1][0] if rows else d0
    for k in range(8):
        t0, t1 = d0 + k * 10800, d0 + (k + 1) * 10800
        if last_t < t0 + 90 or t0 > now:
            out.append(None); continue
        a, b = at(t0), at(min(t1, last_t))
        out.append([round(((1 + b[j] / 100) / (1 + a[j] / 100) - 1) * 100, 2) for j in range(3)])
    return out


def _blocks_3h(day: str, rows: list, now: float, snaps: dict | None = None, nxt: dict | None = None) -> list:
    """восемь трёхчасовых блоков дня: [[доска %, все монеты %, BTC %], …], None — блок ещё не начался.
    04.10 владелец: доска = медиана ходов крипто-монет ЗА БЛОК (цена конца блока / цена начала блока − 1), все монеты = среднее тех же ходов, BTC = его ход за блок
    (раньше брался ход самой медианы от 00:00 между двумя моментами: разность медиан ≠ медиана разностей). Снимки цен на начало блоков — snaps {"0".."7": {t, px}, "last": {t, px}};
    конец блока — снимок начала следующего (у последнего блока дня — снимок 00:00 следующего дня, nxt), у текущего — последняя точка. Монеты, которых нет в обоих снимках, пропускаются.
    Блок без снимков (старые дни, пропуск сборки) считается прежним способом по ряду rows."""
    old = _blocks_old(day, rows, now)
    if not snaps:
        return old
    d0 = datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=L).timestamp(); out = []
    for k in range(8):
        if old[k] is None:
            out.append(None); continue
        t1 = d0 + (k + 1) * 10800
        if now < t1:                                                      # 08.10 владелец: идущий блок — «из того что есть каждые полчаса… за 30 мин, на часе за весь час… завершается достигнув 3ч»:
            hf = snaps.get("half") or {}                                  #   ход с начала блока до последней получасовой отметки; до первой отметки (30 мин) ячейки нет
            if hf.get("k") == k and hf.get("n"):
                out.append(hf.get("v") or _blocks_old(day, [r for r in rows if r[0] <= hf["t"] + 90], now)[k])
            else:
                out.append(None)
            continue
        a = snaps.get(str(k))
        b = (snaps.get(str(k + 1)) if k < 7 else nxt) if now >= t1 else snaps.get("last")
        if now >= t1 and not b:
            b = snaps.get("last") if abs((snaps.get("last") or {}).get("t", 0) - t1) <= SNAP_LATE else None   # следующего снимка нет — годится последняя точка дня, только если она у самого конца блока
        try:
            pa, pb = a["px"], b["px"]
            mv = [(pb[s_] / pa[s_] - 1) * 100 for s_ in pa if pa[s_] > 0 and pb.get(s_)]
            if len(mv) < 100 or not pa.get("BTCUSDT") or not pb.get("BTCUSDT") or b["t"] <= a["t"]:
                raise ValueError
            out.append([round(st.median(mv), 2), round(sum(mv) / len(mv), 2), round((pb["BTCUSDT"] / pa["BTCUSDT"] - 1) * 100, 2)])
        except (TypeError, KeyError, ValueError):
            out.append(old[k])
    return out


_PX_NOW: dict = {"t": 0.0, "px": {}}


def _fc_now(fc: list) -> None:
    """11.10 (чат дизайна): у каждой монеты прогнозов свежая цена — now и её время now_t (unix UTC) на момент записи состояния, а не только в прогон
    скринера: свечи charts есть не у всех монет прогнозов, ряд closes отстаёт до 30 минут. Цены — тот же запрос всех цен, что делает board_day."""
    if not _PX_NOW["px"] or not isinstance(fc, list):
        return
    for f in fc:
        s_ = str(f.get("sym") or "")
        p = _PX_NOW["px"].get(s_) or _PX_NOW["px"].get(s_ + "USDT")
        if p:
            f["now"], f["now_t"] = p, round(_PX_NOW["t"], 1)


def board_day(now: float) -> dict:
    """03.10 владелец: «добавим медиану доски линией, цену биткоина линией и общее движение всех монет линией… важно не текущее положение, а что было в течение дня».
    Раз в сборку (3 мин) один запрос цен по всему Binance: ход каждой КРИПТО-монеты (board_universe) от её цены в 00:00 (UTC+3) → медиана доски, среднее по всем монетам, BTC, в %.
    output/board_base.json — цены на начало суток; output/board_day.jsonl — точки [t, медиана, среднее, BTC] по дням; output/board_base_3h.json — снимки цен крипто-состава на начало
    каждого 3-часового блока и последняя точка дня ({день: {"0".."7"/"last": {t, px}}}, 9 дней). → {день: [[t, med, avg, btc], …]} за 8 дней"""
    base_f = BASE_DIR / "output" / "board_base.json"; day_f = BASE_DIR / "output" / "board_day.jsonl"; snap_f = BASE_DIR / "output" / "board_base_3h.json"
    dt = datetime.fromtimestamp(now, L); day = dt.strftime("%Y-%m-%d")
    d0 = dt.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    snaps_all = _read(snap_f, {})
    try:
        tk = get_json("https://fapi.binance.com/fapi/v1/ticker/price", weight=2) or []
        px = {x["symbol"]: float(x["price"]) for x in tk if str(x.get("symbol", "")).endswith("USDT") and float(x.get("price") or 0) > 0}
        if len(px) >= 100:
            _PX_NOW["t"], _PX_NOW["px"] = time.time(), px               # 11.10: те же цены идут в поля now / now_t прогнозов
            uni = board_universe(now)
            base = _read(base_f, {})
            if base.get("day") != day:
                base = {"day": day, "t": now, "px": px}; base_f.write_text(json.dumps(base), encoding="utf-8")
            pc = {s_: v for s_, v in px.items() if uni is None or s_ in uni}       # только крипто-состав
            ch = [(pc[s_] / base["px"][s_] - 1) * 100 for s_ in pc if base["px"].get(s_)]
            if len(ch) >= 100 and "BTCUSDT" in px and base["px"].get("BTCUSDT"):
                row = [int(now), round(st.median(ch), 3), round(sum(ch) / len(ch), 3), round((px["BTCUSDT"] / base["px"]["BTCUSDT"] - 1) * 100, 3)]
                with day_f.open("a", encoding="utf-8") as f:
                    f.write(json.dumps({"day": day, "r": row}) + "\n")
            if len(pc) >= 100:                                                     # снимки цен по блокам
                sd = snaps_all.setdefault(day, {})
                if "0" not in sd and base.get("day") == day and float(base.get("t") or 0) - d0 <= SNAP_LATE:
                    sd["0"] = {"t": base["t"], "px": {s_: v for s_, v in base["px"].items() if uni is None or s_ in uni}}
                k = int((now - d0) // 10800)
                if str(k) not in sd and now - (d0 + k * 10800) <= SNAP_LATE:
                    sd[str(k)] = {"t": now, "px": pc}
                sd["last"] = {"t": now, "px": pc}
                n = int((now - (d0 + k * 10800)) // 1800)                      # 08.10 владелец: «каждые полчаса должны обновляться данные… 30м 1ч 1ч30м 2ч 2ч30м и 3ч» — сколько получасов идущего блока прошло
                hf = sd.get("half") or {}
                if n >= 1 and (hf.get("k"), hf.get("n")) != (k, n):             # первая сборка после отметки: ход всех монет с начала блока (как у закрытого блока — медиана, среднее, BTC)
                    v, a0 = None, sd.get(str(k))
                    if a0:
                        mv = [(pc[s_] / a0["px"][s_] - 1) * 100 for s_ in a0["px"] if a0["px"][s_] > 0 and pc.get(s_)]
                        if len(mv) >= 100 and a0["px"].get("BTCUSDT") and pc.get("BTCUSDT"):
                            v = [round(st.median(mv), 2), round(sum(mv) / len(mv), 2), round((pc["BTCUSDT"] / a0["px"]["BTCUSDT"] - 1) * 100, 2)]
                    sd["half"] = {"k": k, "n": n, "t": now, "v": v}
                keep9 = {(dt - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(9)}
                for d_ in [d_ for d_ in snaps_all if d_ not in keep9]:
                    del snaps_all[d_]
                tmp = snap_f.with_suffix(".tmp"); tmp.write_text(json.dumps(snaps_all, separators=(",", ":")), encoding="utf-8"); tmp.replace(snap_f)
    except Exception:  # noqa: BLE001
        pass
    out: dict = {}
    try:
        keep = {(datetime.fromtimestamp(now, L) - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(8)}
        for ln in day_f.open(encoding="utf-8"):
            try:
                r = json.loads(ln)
            except ValueError:
                continue
            if r.get("day") in keep:
                out.setdefault(r["day"], []).append(r["r"])
        for d_ in out:
            out[d_].sort()
            nd = (datetime.strptime(d_, "%Y-%m-%d") + timedelta(days=1)).strftime("%Y-%m-%d")
            _B3H[d_] = _blocks_3h(d_, out[d_], now, snaps_all.get(d_), (snaps_all.get(nd) or {}).get("0"))
            if d_ == day:
                hf = (snaps_all.get(d_) or {}).get("half") or {}; kk = int((now - d0) // 10800)
                _P3H.clear()
                if hf.get("k") == kk and hf.get("n"):
                    _P3H[d_] = {"k": kk, "n": int(hf["n"])}
            # 03.10 23:20 владелец: «давай может не рисовать графики за каждые 3 минуты» — на страницу отдаётся одна точка на 15 минут (последняя в интервале и самая свежая);
            # в файле output/board_day.jsonl остаются все точки
            thin: dict = {}
            for r in out[d_]:
                thin[int(r[0]) // BOARD_STEP] = r
            rows = [thin[k] for k in sorted(thin)]
            if rows and rows[-1] is not out[d_][-1]:
                rows.append(out[d_][-1])
            out[d_] = rows
    except OSError:
        pass
    return out


BX_MISS_KEEP = 30 * 60        # 06.10 владелец: «надо чтобы флаг с невзятым на бирже висел дольше — до 30 минут с пометкой»
BX_UNCLOSED_AFTER = 200       # позиция на бирже без сделки бота дольше одного цикла (3 мин) — «не закрыто»; меньше — зеркало ещё могло не успеть
BX_WARN_MISS = "НЕ ВЗЯТО НА BINGX"
BX_WARN_OPEN = "НЕ ЗАКРЫТО НА BINGX"


def bx_warn(now: float, op: list, cl: list) -> list:
    """ПРЕДУПРЕЖДЕНИЯ ЗЕРКАЛА (06.10 владелец: «флаг с невзятым на бирже висел дольше — до 30 минут с пометкой», «то что не закрыто на бирже должно
    висеть всегда, пока ордер не закроется, и бот должен сам проверять, закрыто или нет»).
    Не взято — запись зеркала output/bingx_orders.jsonl: вход с отказом (ok false, причина в why) или вход, пропущенный заморозкой после правки бота.
    Открытой сделке бота без биржи метка ставится прямо в её запись (op); если бумажная сделка уже закрыта — отдельный флаг на 30 минут.
    Не закрыто — монета есть в output/bingx_state.json (зеркало сверяет позиции с биржей каждый цикл и повторяет выход), а у бота сделки по ней нет."""
    miss: dict = {}
    try:
        with open(BASE_DIR / "output" / "bingx_orders.jsonl", encoding="utf-8") as f:
            for ln in f:
                if '"kind": "req"' in ln[:80]:
                    continue
                try:
                    e = json.loads(ln)
                except ValueError:
                    continue
                t = float(e.get("t") or 0)
                if now - t > BX_MISS_KEEP + 1200:
                    continue
                if e.get("kind") == "entry" and not e.get("ok"):
                    miss[e.get("sym")] = dict(t=t, why=str(e.get("why") or "зеркало не вошло"), side=int(e.get("side") or 1))
                elif e.get("kind") == "entry" and e.get("ok"):
                    miss.pop(e.get("sym"), None)                          # вторая книга вошла — монета на бирже есть
                elif e.get("kind") == "freeze":
                    for sy in e.get("skipped") or []:
                        miss[sy] = dict(t=t, why=f"входы на BingX заморожены после правки бота (ещё {e.get('left_min')} мин)", side=None)
    except OSError:
        pass
    out, open_syms = [], {o["sym"] for o in op}
    for o in op:                                                          # открыта у бота, на бирже нет — метка в саму сделку
        if o.get("bx") is False:
            m = miss.get(o["sym"]) or {}
            o["warn"], o["warn_why"], o["keep"] = BX_WARN_MISS, m.get("why") or "на бирже позиции нет", BX_MISS_KEEP
    for c in cl:                                                          # бумажная сделка уже закрыта — причина в её запись и отдельный флаг до 30 минут от входа
        m = miss.get(c["sym"])
        if not m or c.get("bx") or c.get("book") == BX_ONLY_BOOK or abs(float(c["t_in"]) - m["t"]) > 1200:
            continue
        c["warn_why"] = m["why"]
        if now - float(c["t_in"]) < BX_MISS_KEEP and c["sym"] not in open_syms and not any(w["sym"] == c["sym"] for w in out):
            out.append(dict(kind_w="miss", sym=c["sym"], side=c["side"], book=c["book"], t_in=c["t_in"], entry=c["entry"], level=c["entry"], px=c.get("exit") or c["entry"],
                            dist=0.0, warn=BX_WARN_MISS, warn_why=m["why"] + f" · бот уже вышел: {c.get('res', 0):+.1f}%", keep=BX_MISS_KEEP, bx=False))
    last_out: dict = {}
    for c in cl:
        last_out[c["sym"]] = max(last_out.get(c["sym"], 0), float(c["t_out"]))
    for sym, st_ in ((_read(BASE_DIR / "output" / "bingx_state.json", {}) or {}).get("open") or {}).items():
        if sym in open_syms:
            continue
        t0 = last_out.get(sym) or float(st_.get("t") or now)
        if now - t0 < BX_UNCLOSED_AFTER:
            continue
        e = float(st_.get("fill") or st_.get("entry") or 0)
        out.append(dict(kind_w="unclosed", sym=sym, side=int(st_.get("side") or 1), book="BingX", t_in=t0, entry=e, level=e, px=e, dist=0.0, warn=BX_WARN_OPEN,
                        warn_why="бот из сделки вышел, позиция на бирже осталась — зеркало повторяет выход каждый цикл", keep=10 ** 12, bx=True))
    return out


def bx_warn_tg(s: dict, now: float) -> None:
    """отдельное предупреждение в Телеграм (06.10 владелец: «и в тг приходило отдельное предупреждение — не взято и не закрыто»): по одному разу на случай;
    когда «не закрыто» ушло — сообщение, что закрыто. Память — output/bx_warn_tg.json. Зовётся только из запуска файла (не из build), проверки бота его не трогают."""
    try:
        on = bool(getattr(cc, "FAST3_TG_BX_WARN", True))
    except Exception:  # noqa: BLE001
        on = True
    if not on:
        return
    mem_f = BASE_DIR / "output" / "bx_warn_tg.json"
    first = not mem_f.exists()
    sent = dict((_read(mem_f, {}) or {}).get("sent") or {})
    items = [o for o in (s.get("open") or []) if o.get("warn")] + list(s.get("bx_warn") or [])
    todo, live = [], set()
    for it in items:
        unclosed = it["warn"] == BX_WARN_OPEN
        key = f"unclosed|{it['sym']}" if unclosed else f"miss|{it['sym']}|{round(float(it['t_in']))}"
        live.add(key)
        if key in sent or (not unclosed and now - float(it["t_in"]) >= BX_MISS_KEEP):
            continue
        sent[key] = now
        side = "ЛОНГ" if int(it.get("side") or 1) == 1 else "ШОРТ"
        t_in = datetime.fromtimestamp(float(it["t_in"]), timezone.utc)
        body = ([f"⚠️ {BX_WARN_OPEN} · {side} · {it['sym'][:-4]}", "", "бот из сделки вышел, позиция на бирже осталась", "зеркало повторяет выход каждые 3 минуты"] if unclosed else
                [f"⚠️ {BX_WARN_MISS} · {side} · {it['sym'][:-4]}", f"📘 {it.get('book')}", "", f"причина: {it.get('warn_why')}", f"вход бота: {float(it['entry']):.6g} · {t_in:%H:%M} UTC"])
        todo.append((it["sym"], "\n".join(body)))
    for key in [k for k in sent if k.startswith("unclosed|") and k not in live]:
        sym = key.split("|")[1]
        todo.append((sym, f"✅ ЗАКРЫТО НА BINGX · {sym[:-4]}\n\nпозиции на бирже больше нет"))
        sent.pop(key, None)
    sent = {k: v for k, v in sent.items() if k in live or now - float(v) < 2 * 86400}
    if not first:                                                         # первый запуск — только запомнить, что уже висит
        try:
            import cg_shot
            for sym, txt in todo:
                cg_shot.send_text(txt + "\n\n" + cg_shot.links(sym))
        except Exception as e:  # noqa: BLE001
            print(f"предупреждения зеркала в Телеграм: {type(e).__name__}: {e}")
    try:
        tmp = mem_f.with_suffix(".tmp"); tmp.write_text(json.dumps(dict(sent=sent), ensure_ascii=False), encoding="utf-8"); tmp.replace(mem_f)
    except OSError:
        pass
    if todo:
        print(f"предупреждения зеркала: {len(todo)}" + (" (первый запуск — не отправлены)" if first else " → Телеграм"))



# ── ПРОГНОЗЫ · ЗВЁЗДЫ · ОЧЕРЕДЬ ДЛЯ СТРАНИЦЫ (09.10 17:20 UTC, владелец: «его тоже нужно будет обновлять из прогона основного без перезагрузки
#    страницы», промт из чата дизайна: поля STATE.forecasts / STATE.stars / STATE.queue; «звёзды из очереди в щите — те, что в первых 3 местах
#    больше 2 раз подряд, т.е. показываются, когда попадают 3-й раз»). Дизайн в fast_site/index.html не трогаем — только данные. Время — unix UTC.
FC_TAIL = 4_000_000          # хвост output/forecasts.jsonl, байт (≈ 6 дней прогонов) — мерка Claude
FC_WIN_H = 72                # окно линии цены и меток смен в панели — 3 дня получасовок cq_v2/intraday (без запросов к бирже)
QL_TAIL = 12_000_000         # хвост output/queue_log.jsonl, байт (≈ сутки прогонов); строки без места отбрасываются до разбора
Q_TOP, Q_RUNS = 3, 3         # владелец: первые 3 места, 3 прогона подряд
Q_RUNS_FIRST = 2             # 10.10 01:55 UTC владелец (OGN «1 (2) 03:41–04:11»): «про первых немного поменяем: если 2-й раз подряд, то показываем»
Q_SLIP = 2                   # владелец: смещение с закреплённого места терпим не больше 2 прогонов
Q_WIN_H = 24                 # окно прогонов для серий — скользящие сутки, не календарные UTC (10.10)
Q_PATH = 3                   # 09.10 владелец: «последние 3 и основное» — места трёх прошлых прогонов мелкими и закреплённое место в большом кристалле
KEEP_S = 24 * 3600           # сколько держать на реке: пока монета есть в массиве (сутки — чтобы решал массив, а не срок) — мерка Claude
STARS_MEM = BASE_DIR / "output" / "fast_stars_mem.json"


def _tail_lines(p: Path, nbytes: int) -> list[str]:
    try:
        with p.open("rb") as f:
            f.seek(0, 2); size = f.tell(); f.seek(max(0, size - nbytes))
            raw = f.read().decode("utf-8", "ignore")
    except OSError:
        return []
    ls = raw.splitlines()
    return ls[1:] if len(ls) > 1 else ls


def _unix(at: str, hm: str = "") -> float:
    s = at if len(at) >= 16 else f"{at}T{hm}:00"
    s = s.replace("Z", "")[:19]
    if len(s) == 16:
        s += ":00"
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc).timestamp()


def _intraday_px(sym: str, t0: float) -> tuple[list, list]:
    """закрытия получасовок cq_v2/intraday с момента t0 → (цены, время unix)"""
    p = BASE_DIR / "cq_v2" / "intraday" / (sym[:-4].lower() + ".jsonl")
    cl, tm = [], []
    for ln in _tail_lines(p, 60_000) if p.exists() else []:
        try:
            r = json.loads(ln)
        except ValueError:
            continue
        if r.get("px") and r.get("candle"):
            t = _unix(r["candle"]) + 1800
            if t >= t0:
                cl.append(float(r["px"])); tm.append(t)
    return cl, tm


_ATL: dict = {}
_FSIGN_F = BASE_DIR / "output" / "favorites_signs.json"
_FAV_GROUP = {"памп был": "на ходу", "шевелится": "шевелятся", "копит": "скоро"}   # 17.10: пока владелец не задал group в config/favorites.json —
                                                                                   #   список по стадии (мерка Claude); «лежит» — без группы, на сайте не показывается
FAV_SIGN_TTL_H = 0.5                 # 17.10 владелец: «по всем обновляй раз в прогон вместе с остальными» — раз в 30 мин, как прогон скринера (было 6 ч); интерес по дням и фандинг — Binance, 2 запроса на монету


def _fav_signs(sym: str, now: float, px_now, bars_vol) -> dict:
    """ПРИЗНАКИ БЛИЗОСТИ К ХОДУ (17.10 владелец: «нужно признаки какие-то по ним смотреть, что ближе к ходу или был памп»). По четырём
    образцам (AKE, Q, AGT, RAVE) перед ходом: интерес в монетах растёт на флэте, фандинг уходит в минус при стоящей цене, оборот мёртвый,
    потом первый всплеск. Здесь по монете: oi7/oi30 — интерес в монетах за 7/30 дн, %; fund3 — средний фандинг за 3 дня, %; vol_x — оборот
    последнего дня к медиане 30 дн; px7 — цена за 7 дн, %. Стадия (мерки Claude): «памп был» — цена за 14 дн делала ×2 от медианы 30 дн;
    «шевелится» — оборот ×3 или цена +15 % за 7 дн; «копит» — интерес +20 % за 30 дн при цене ±25 % от медианы 30 дн (до 18.10 — ±15 % за 7 дн); иначе «лежит».
    Кэш output/favorites_signs.json на FAV_SIGN_TTL_H часов (17.10: 0,5 ч — раз в прогон)."""
    try:
        cache = json.loads(_FSIGN_F.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cache = {}
    c = cache.get(sym)
    if c and now - float(c.get("t") or 0) < FAV_SIGN_TTL_H * 3600:
        return c
    out = dict(t=now)
    try:
        oi = get_json("https://fapi.binance.com/futures/data/openInterestHist", {"symbol": sym, "period": "1d", "limit": 30}, quiet_400=True) or []
        v = [float(x["sumOpenInterest"]) for x in oi if x.get("sumOpenInterest")]
        if len(v) >= 8:
            out["oi7"] = round((v[-1] / v[-8] - 1) * 100, 1)
        if len(v) >= 2:
            out["oi30"] = round((v[-1] / v[0] - 1) * 100, 1); out["oi_now"] = v[-1]
        fr = get_json("https://fapi.binance.com/fapi/v1/fundingRate", {"symbol": sym, "limit": 18}, quiet_400=True) or []
        f = [float(x["fundingRate"]) for x in fr if x.get("fundingRate")]
        if f:
            out["fund3"] = round(sum(f) * 100 / len(f), 4)
    except Exception as e:  # noqa: BLE001
        out["err"] = f"{type(e).__name__}: {e}"
    if bars_vol:                                                         # дневки: [(закрытие, оборот $)] за 30 дн, свежие последними
        cl = [b[0] for b in bars_vol]; vol = [b[1] for b in bars_vol]
        med_px = st.median(cl); med_vol = st.median(vol) or 0
        out["vol_x"] = round(vol[-1] / med_vol, 1) if med_vol else None
        out["px7"] = round((cl[-1] / cl[-8] - 1) * 100, 1) if len(cl) >= 8 else None
        hi14 = max(cl[-14:]) if len(cl) >= 14 else max(cl)
        pumped = hi14 >= 2 * med_px
        px_ok = abs(cl[-1] / med_px - 1) <= 0.25 if med_px else True   # 18.10 владелец «да»: цена ±25 % от медианы 30 дн вместо ±15 % за 7 дн — на падающей доске монета с растущим интересом выпадала из «скоро»
        if pumped:
            out["stage"] = "памп был"
        elif (out.get("vol_x") or 0) >= 3 or (out.get("px7") or 0) >= 15:
            out["stage"] = "шевелится"
        elif (out.get("oi30") or 0) >= 20 and px_ok:
            out["stage"] = "копит"
        else:
            out["stage"] = "лежит"
    cache[sym] = out
    try:
        tmp = _FSIGN_F.with_suffix(".tmp"); tmp.write_text(json.dumps(cache), encoding="utf-8"); tmp.replace(_FSIGN_F)
    except OSError:
        pass
    return out




_SUPPLY_F = BASE_DIR / "output" / "favorites_supply.json"
SUPPLY_TTL_H = 6


def _fav_supply(cfg_coins: list, now: float) -> dict:
    """ОБРАЩЕНИЕ ИЗБРАННЫХ (18.10 владелец: «здесь капитализацию нужно выводить, а не интерес, у тех кто идёт»). Капа на странице = цена
    Binance (та же, что now) × обращение. Обращение — с CoinGecko одним запросом по cg_id из config/favorites.json, кэш output/favorites_supply.json
    на SUPPLY_TTL_H часов; ручное поле circ в конфиге главнее (AGT: на CoinGecko пусто, взято 3,26 млрд с CoinMarketCap 18.10).
    Возвращает {sym: circ}; чего нет — нет в словаре (капа на странице тогда не рисуется)."""
    cache = _read(_SUPPLY_F, {}) or {}
    ids = {str(c.get("sym") or "").upper(): c.get("cg_id") for c in cfg_coins if c.get("cg_id") and not c.get("circ")}
    stale = [s for s in ids if now - float((cache.get(s) or {}).get("t") or 0) > SUPPLY_TTL_H * 3600]
    if stale:
        try:
            r = get_json("https://api.coingecko.com/api/v3/coins/markets", {"vs_currency": "usd", "ids": ",".join(sorted({ids[s] for s in stale})), "per_page": 100}) or []
            by = {x.get("id"): x for x in r if isinstance(x, dict)}
            for s in stale:
                x = by.get(ids[s])
                if x and x.get("circulating_supply"):
                    cache[s] = {"id": ids[s], "circ": float(x["circulating_supply"]), "t": now}
            try:
                tmp = _SUPPLY_F.with_suffix(".tmp"); tmp.write_text(json.dumps(cache), encoding="utf-8"); tmp.replace(_SUPPLY_F)
            except OSError:
                pass
        except Exception as e:  # noqa: BLE001
            print(f"избранные: обращение CoinGecko не получено: {type(e).__name__}: {e}")
    out = {s: float((cache.get(s) or {}).get("circ") or 0) for s in ids}
    for c in cfg_coins:                                                  # ручное обращение главнее
        if c.get("circ"):
            out[str(c.get("sym") or "").upper()] = float(c["circ"])
    return {s: v for s, v in out.items() if v > 0}


def favorites(now: float) -> list[dict]:
    """ИЗБРАННЫЕ МОНЕТЫ ВЛАДЕЛЬЦА (17.10 02:35 UTC: «сделай отдельный json типа избранные и занеси туда agt»; «добавь в fast_state.json поле
    STATE.favorites… правила бота список не читают — только показ на сайте»; 17.10 03:00 UTC: «для таких монет нужна только цена сейчас +
    рост от исторического дна»). На каждую: sym, added, px_added, note, now, now_t (тот же запрос всех цен, что у прогнозов — _PX_NOW),
    atl, atl_at (дно из config/favorites.json, если задано владельцем; иначе минимум дневных свечей фьючерса Binance, кэш 6 ч); признаки — раз в FAV_SIGN_TTL_H, from_atl_pct — рост от дна, %."""
    cfg = _read(BASE_DIR / "config" / "favorites.json", {}) or {}
    out = []
    supply = _fav_supply(cfg.get("coins") or [], now)                     # 18.10: обращение для капы
    for c in cfg.get("coins") or []:
        sym = str(c.get("sym") or "").upper()
        if not sym:
            continue
        t, atl, atl_at = _ATL.get(sym, (0, None, None))
        if c.get("atl"):                                                 # 17.10 владелец: «дно поставь 0.014» — дно из файла главнее счётного
            atl, atl_at = float(c["atl"]), "владелец"
        elif now - t > 6 * 3600:
            try:
                k = get_json("https://fapi.binance.com/fapi/v1/klines", {"symbol": sym, "interval": "1d", "limit": 1500}, quiet_400=True) or []
                lows = [(float(x[3]), int(x[0])) for x in k if float(x[3]) > 0]
                if lows:
                    atl, t_ms = min(lows); atl_at = datetime.fromtimestamp(t_ms / 1000, timezone.utc).strftime("%Y-%m-%d")
                _ATL[sym] = (now, atl, atl_at)
            except Exception as e:  # noqa: BLE001
                print(f"избранные {sym}: дневки не получены: {type(e).__name__}: {e}")
        p_now = _PX_NOW["px"].get(sym) if _PX_NOW["px"] else None
        bv = None
        try:                                                             # дневки за 30 дн для оборота и цены — тот же запрос, что и дно, кэш 6 ч
            tk, kk = _ATL.get("k:" + sym, (0, None))
            if now - tk > FAV_SIGN_TTL_H * 3600 or not kk:
                kk = get_json("https://fapi.binance.com/fapi/v1/klines", {"symbol": sym, "interval": "1d", "limit": 31}, quiet_400=True) or []
                _ATL["k:" + sym] = (now, kk)
            bv = [(float(x[4]), float(x[7])) for x in kk[:-1]] if kk else None   # без текущей незакрытой свечи
        except Exception:  # noqa: BLE001
            bv = None
        sg = _fav_signs(sym, now, p_now, bv)
        x2 = None                                                        # 24.10 владелец: «в скоро автоматически должны попадать монеты, которые за 48 ч поднимались ×2 из избранного»:
        try:                                                             #   по дневкам этого же запроса (31 дн — глубина Claude): максимум за 48 ч (тот же и 2 следующих дня) от минимума дня ≥ ×2
            hl = [(float(x[2]), float(x[3]), int(x[0])) for x in (kk or [])][-3:]   # 24.10 владелец: «только в течение последних 2-х дней» — сегодняшняя свеча и две прошлые
            for i, (_, lo, ti) in enumerate(hl):
                if lo > 0 and max(h for h, _, _ in hl[i:]) >= 2 * lo:
                    x2 = datetime.fromtimestamp(ti / 1000, timezone.utc).strftime("%Y-%m-%d")
        except Exception:  # noqa: BLE001
            x2 = None
        out.append(dict(sym=sym, added=c.get("added"), px_added=c.get("px_added"), note=c.get("note"),
                        now=p_now, now_t=round(_PX_NOW["t"], 1) if p_now else None,
                        atl=atl, atl_at=atl_at, from_atl_pct=round((p_now / atl - 1) * 100, 1) if (p_now and atl) else None,
                        circ=supply.get(sym), mcap=round(p_now * supply[sym]) if (p_now and supply.get(sym)) else None,   # 18.10: капа = цена × обращение
                        oi7=sg.get("oi7"), oi30=sg.get("oi30"), fund3=sg.get("fund3"), vol_x=sg.get("vol_x"), px7=sg.get("px7"), stage=sg.get("stage"),
                        x2_48=x2, top=bool(c.get("top")), fall_x=c.get("fall_x"), peak=c.get("peak"),   # 24.10 владелец: «во сколько раз ушла от пика» — из config/favorites.json
                        v2c=round(float(kk[-2][7]) / (p_now * supply[sym]), 3) if (kk and len(kk) > 1 and p_now and supply.get(sym)) else None,   # 27.10 владелец: «здесь нужно показывать оборот к капитализации тоже» — оборот фьючерсов Binance за прошлые сутки UTC (закрытая дневка) к капе
                        group=c.get("group") or ("скоро" if x2 else _FAV_GROUP.get(sg.get("stage") or ""))))   # 17.10 (чат сайта): три свечи «на ходу» / «скоро» / «шевелятся»; group из
    return out


def forecasts(now: float) -> list[dict]:
    """смены прогноза (tpl монеты отличается от её предыдущей записи) за последний прогон скринера, свежие первыми; в прогоне без смен —
    смены последнего прогона, где они были (чтобы запись не пустовала; мерка Claude). veto страница не читает — не фильтруем."""
    rows = []
    for ln in _tail_lines(BASE_DIR / "output" / "forecasts.jsonl", FC_TAIL):
        try:
            r = json.loads(ln)
        except ValueError:
            continue
        if r.get("sym") and r.get("tpl") and r.get("at"):
            rows.append(r)
    last_tpl: dict = {}; changes: dict = {}; per_run: dict = {}
    for r in rows:
        key = (r["at"], r.get("hm", "")); t = _unix(r["at"], r.get("hm", "00:00"))
        pv = last_tpl.get(r["sym"])
        if pv is not None and pv != r["tpl"]:
            c = dict(t=t, tpl=r["tpl"], px=float(r.get("px") or 0))
            changes.setdefault(r["sym"], []).append(c); per_run.setdefault(key, []).append((r["sym"], c))
        last_tpl[r["sym"]] = r["tpl"]
    runs = sorted(per_run)
    if not runs:
        return []
    picked = per_run[runs[-1]]
    out = []
    for sym, c in reversed(picked):
        cl, tm = _intraday_px(sym, now - FC_WIN_H * 3600)
        ch = []
        for q in changes.get(sym, []):
            if q["t"] < now - FC_WIN_H * 3600:
                continue
            i = min(range(len(tm)), key=lambda k: abs(tm[k] - q["t"])) if tm else None
            ch.append(dict(t=q["t"], tpl=q["tpl"], px=q["px"], i=i))
        out.append(dict(sym=sym, tpl=c["tpl"], t=c["t"], px=c["px"], closes=cl, times=tm, changes=ch))
    return out


def stars_now(now: float) -> list[dict]:
    """звёзды экрана «звёзды» (output/stars.json); t — когда монета впервые появилась среди звёзд (память output/fast_stars_mem.json)"""
    try:                                   # 10.10 владелец: «убери звезды вообще свои» — выключатель STARS_OFF в stars_new.py
        from stars_new import STARS_OFF as _off
    except ImportError:
        _off = False
    if _off:
        return []
    st = _read(BASE_DIR / "output" / "stars.json", {}) or {}
    mem = _read(STARS_MEM, {}) or {}
    cur = [s for s in (st.get("stars") or []) if s.get("sym")]
    syms = {s["sym"] for s in cur}
    mem = {k: v for k, v in mem.items() if k in syms}
    for s in cur:
        mem.setdefault(s["sym"], now)
    try:
        tmp = STARS_MEM.with_suffix(".tmp"); tmp.write_text(json.dumps(mem), encoding="utf-8"); tmp.replace(STARS_MEM)
    except OSError:
        pass
    return [dict(sym=s["sym"], reason=(s.get("sub") or s.get("why") or "").split(" ‖ ")[0].strip(), t=float(mem[s["sym"]]), keep=KEEP_S) for s in cur]


def _held_path(places: list) -> tuple:
    """правило кристаллов очереди (09.10 владелец, последняя формулировка: «показывать 3 подряд в 1-х; если смена места не больше 2 прогонов,
    то тоже первое; остальные, что были больше 2 раз в топе 1-2-3 с переменой мест, и выпали на 2 прогона — тоже кажем; если больше 2 прогонов
    дальше 4-го уходит — скрываем»; ранее: «1-1-1-2-3-1 — всегда 1-е, 3-3-3-7-8-3 — показываем, 3-3-3-8-8-10 — вылет»).
    «1»: Q_RUNS_FIRST (с 10.10 — 2) прогонов на 1-м месте подряд, уход с 1-го терпим Q_SLIP прогонов (счёт первых не сбрасывается), дольше — счёт первых с нуля.
    «★»: Q_RUNS прогонов в первых Q_TOP (места внутри тройки меняются свободно), выпадение из тройки терпим Q_SLIP прогонов, дольше — с экрана.
    → (метка 1 | "★" | None, индекс прогона, с которого метка такая, счёт прогонов за меткой)"""
    one_run = top_run = slip_one = slip_top = 0; mark = None; i_mark = None
    for i, p in enumerate(places):
        if p == 1:
            one_run += 1; slip_one = 0
        else:
            slip_one += 1
            if slip_one > Q_SLIP:
                one_run = 0
        if p is not None and p <= Q_TOP:
            top_run += 1; slip_top = 0
        else:
            slip_top += 1
            if slip_top > Q_SLIP:
                top_run = 0
        m = 1 if one_run >= Q_RUNS_FIRST else ("★" if top_run >= Q_RUNS else None)   # 10.10: первой — со 2-го прогона подряд, тройка — с 3-го
        if m != mark:
            mark, i_mark = m, i
    return mark, i_mark, (one_run if mark == 1 else top_run)


def queue_now(now: float) -> list[dict]:
    """кристаллы очереди на реке: «1» и «★» по _held_path (журнал output/queue_log.jsonl за скользящие сутки).
    ranks — места последних Q_PATH прогонов как есть и закреплённое место последним — страница рисует его внутри кристалла;
    res — ход цены от первого попадания в первые Q_TOP за сутки до последнего прогона, % (как «+N%» на экране точности); t — прогон последней смены закреплённого места; streak — сколько прогонов подряд на закреплённом месте."""
    by_run: dict = {}
    for ln in _tail_lines(BASE_DIR / "output" / "queue_log.jsonl", QL_TAIL):
        if '"place": null' in ln or '"sym"' not in ln:
            continue
        try:
            r = json.loads(ln)
        except ValueError:
            continue
        if r.get("sym") and r.get("place") is not None and r.get("at"):
            by_run.setdefault(r["at"], {})[r["sym"]] = r
    runs = sorted(by_run)
    if len(runs) < Q_RUNS:
        return []
    t_last = _unix(runs[-1]); runs = [a for a in runs if t_last - _unix(a) <= Q_WIN_H * 3600]   # скользящие сутки: 10.10 00:57 UTC владелец «нет ни одной
    if len(runs) < Q_RUNS:                                                                        # в первых» — по суткам UTC после полуночи прогонов 1–2, серий нет
        return []
    syms = {s for a in runs for s in by_run[a]}
    out = []
    for sym in syms:
        places = [int(by_run[a][sym]["place"]) if sym in by_run[a] else None for a in runs]
        mark, i_mark, streak = _held_path(places)
        if mark is None:
            continue
        raw = [p for p in places if p is not None]                      # 09.10 владелец: «последние 3 места»; «если 13 раз подряд 1-е, значит последние 3 — 1-1-1»:
        shown = 1 if mark == 1 else (places[-1] if places[-1] is not None else "—")   # 10.10 владелец: «вместо звезды текущее место» — в большом кристалле
        ranks = raw[-Q_PATH - 1:-1] + [shown]                             #   текущее место (вне очереди — «—»), у первой — 1; метка остаётся в поле mark
        i_top = next((k for k, p in enumerate(places) if p is not None and p <= Q_TOP), i_mark)
        cur = next((by_run[a][sym] for a in reversed(runs) if sym in by_run[a]), None)
        res = round(float(cur["px_chg_pct"]), 1) if (cur or {}).get("px_chg_pct") is not None else None   # как «+N%» на экране точности — ход с начала дня UTC
        if res is None:                                                   # на свече 00:00 UTC ход дня пуст — тогда от первого попадания в первые Q_TOP в окне
            p0 = float((by_run[runs[i_top]].get(sym) or {}).get("px") or 0); p1 = float((cur or {}).get("px") or 0)
            res = round((p1 / p0 - 1) * 100, 1) if p0 and p1 else 0.0
        out.append(dict(sym=sym, ranks=ranks, res=res, t=_unix(runs[i_mark]), keep=KEEP_S, place=(1 if mark == 1 else 2), now_place=places[-1],
                        streak=streak, since=_unix(runs[i_top]), mark=mark,
                        top3=bool(len(places) >= Q_RUNS and all(p is not None and p <= Q_TOP for p in places[-Q_RUNS:])), last3=places[-Q_RUNS:],   # 12.10: «3 подряд в топе» — для Телеграма
                        v2c=(cur or {}).get("vol_to_cap"), cap=(cur or {}).get("cap_now_usd")))   # 10.10 владелец: «надо соотношение объемов к капитализации показывать для лидеров в топе» — оборот фьючерсов Binance за 24 ч к капитализации по цене прогона (near_move)
    out.sort(key=lambda q: (q["place"], q["sym"]))                   # 1-е первым, дальше звёзды
    return out


PRE_RUN_MAX = 9.0          # 21.10 «до хода»: от минимума за 7 дней не больше 9 % (run_from_low7) — порог Claude, аудит 07–21.10
PRE_OI_MIN = 3.0           # интерес за сутки (oi_chg_pct журнала очереди — срез за 24 ч) растёт больше 3 % — порог Claude
PRE_MEM = BASE_DIR / "output" / "premove_mem.json"
PRE_TG_MEM = BASE_DIR / "output" / "premove_tg.json"


def pre_move(now: float) -> list[dict]:
    """21.10 владелец («делай» на предложение Claude): отдельный список «до хода» рядом со звёздами. Монета из последнего прогона
    (output/queue_log.jsonl, прогон закрыт строкой _BG): от минимума за 7 дней прошла не больше PRE_RUN_MAX %, движок «сквиз», интерес за сутки
    растёт больше PRE_OI_MIN %. Аудит 07–21.10 (claude/research/stars2w): среди монет ≤ +9 % от минимума «пошло» (+15 % раньше −10 % за 24 ч) 2,6 %,
    у «сквиза» 8,4 %, у интереса > 3,3 % 5,8 % — девять из десяти не идут, проверка на следующих неделях. Правила бота это не читает.
    t — когда монета впервые встала в список (память PRE_MEM, выпала — забыта)."""
    by_at: dict = {}
    for ln in _tail_lines(BASE_DIR / "output" / "queue_log.jsonl", 2_000_000):
        try:
            r = json.loads(ln)
        except ValueError:
            continue
        if r.get("at"):
            by_at.setdefault(r["at"], []).append(r)
    done = [a for a in sorted(by_at) if any(r.get("sym") == "_BG" for r in by_at[a])]
    if not done:
        return []
    out = []
    for r in by_at[done[-1]]:
        rf, oi = r.get("run_from_low7"), r.get("oi_chg_pct")
        if (str(r.get("sym") or "").endswith("USDT") and r.get("engine") == "сквиз" and isinstance(rf, (int, float)) and rf <= PRE_RUN_MAX
                and isinstance(oi, (int, float)) and oi > PRE_OI_MIN):
            out.append(r)
    mem = _read(PRE_MEM, {}) or {}
    mem = {k: v for k, v in mem.items() if k in {r["sym"] for r in out}}
    for r in out:
        mem.setdefault(r["sym"], now)
    try:
        tmp = PRE_MEM.with_suffix(".tmp"); tmp.write_text(json.dumps(mem), encoding="utf-8"); tmp.replace(PRE_MEM)
    except OSError:
        pass
    return [dict(sym=r["sym"], t=float(mem[r["sym"]]), keep=KEEP_S, ranks=[r.get("place") or "—"], res=float(r.get("px_chg_pct") or 0),
                 week=f"до хода · сквиз · от дна 7 дн +{float(r['run_from_low7']):.0f}% · интерес 24 ч +{float(r['oi_chg_pct']):.0f}%",
                 place_now=r.get("place"), px_now=r.get("px"), run7=r.get("run_from_low7"), oi24=r.get("oi_chg_pct"), v2c=r.get("vol_to_cap"),
                 onriver=True) for r in sorted(out, key=lambda r: float(r["run_from_low7"]))]


def build() -> dict:
    now = time.time()
    op, cl, hist = positions(now)
    try:
        warn = bx_warn(now, op, cl) if _site_flags()[1] else []         # 11.10: «по бирже везде выстави 0» — предупреждений зеркала на странице нет
    except Exception as e:  # noqa: BLE001
        print(f"предупреждения зеркала: {type(e).__name__}: {e}"); warn = []
    ent = candidates()
    # графики: открытые (кольцо «вход») и закрытые сегодня (кольцо «выход» и лента); кандидаты на странице не показываются
    syms = list(dict.fromkeys([p["sym"] for p in op] + [c["sym"] for c in cl]))[:40]
    try:                                                                 # 03.10 владелец: «сюда выводи информацию о доске» (правый верхний круг сайта) — output/board_now.json пишет fast_tier (R54)
        board = json.loads((BASE_DIR / "output" / "board_now.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        board = None
    fsq = {}
    for nm, fn in (("forecasts", forecasts), ("stars", stars_now), ("queue", queue_now)):   # 09.10: поля для дизайна «прогнозы · звёзды · очередь»; сбой одного не роняет состояние
        try:
            fsq[nm] = fn(now)
        except Exception as e:  # noqa: BLE001
            print(f"{nm}: сбой {type(e).__name__}: {e}"); fsq[nm] = []
    try:                                                                 # 12.10 владелец: вторая категория звёзд «на неделе» (stars_new.queue_week) — на реку и в Телеграм
        import stars_new as _sn
        _onq = {q["sym"] for q in (fsq.get("queue") or [])}
        fsq["week"] = [dict(w, t=w["t_to"], keep=_sn.WEEK_DAYS * 86400, ranks=[w["place_now"] if w.get("place_now") else "—"], res=float(w.get("chg") or 0),
                            week=f"на неделе · {w['day']} · первой {w['n']}", onriver=w["sym"] not in _onq) for w in _sn.queue_week(now)]
    except Exception as e:  # noqa: BLE001
        print(f"week: сбой {type(e).__name__}: {e}"); fsq["week"] = []
    try:                                                                 # 21.10 владелец «делай»: список «до хода» (pre_move) — на реку тем же следом, что «на неделе»
        _onq2 = {q["sym"] for q in (fsq.get("queue") or [])} | {w["sym"] for w in (fsq.get("week") or []) if w.get("onriver")}
        fsq["pre"] = [dict(x, onriver=x["sym"] not in _onq2) for x in pre_move(now)]
    except Exception as e:  # noqa: BLE001
        print(f"до хода: сбой {type(e).__name__}: {e}"); fsq["pre"] = []
    try:                                                                 # 12.10 владелец: пузыри рыночных заявок «на наших звёздах отдельным значком»; 11:40 UTC: «дат не надо никаких
        import market_bubbles as _mb                                     #   и не надо последний — были белые или нет; чем больше таких пузырьков на получасовках, тем ярче пузырёк у звезды»
        _stars = list(fsq.get("queue") or []) + list(fsq.get("week") or [])
        _wm = _mb.white_marks([q["sym"] for q in _stars], now)           # поля: wn — белых пузырей (рыночные продажи под свечой) за неделю, wb — яркость значка 0..1 (0 — пузырей не было)
        for _q in _stars:
            _m = _wm.get(_q["sym"]) or {}
            _q["wn"], _q["wb"] = int(_m.get("n") or 0), float(_m.get("b") or 0)
            _q.pop("bub", None); _q.pop("bubble", None)
            # 12.10 владелец: «можешь на карточке рисовать, где они были по времени» — сами белые пузыри недели (t — конец получасовки, unix UTC; size 1..3)
            _q["wbub"] = [dict(t=b["t"], size=b["size"], x=b.get("x"), vol=b.get("vol")) for b in _mb.bubbles(_q["sym"], _mb.MOB_RECENT_H, now) if b["side"] == "sell"]
    except Exception as e:  # noqa: BLE001
        print(f"пузыри: сбой {type(e).__name__}: {e}")
    fsq["btc_clock"] = _read(BASE_DIR / "output" / "btc_clock.json", None)   # 10.10 владелец: «время в часах от сквиза биткоина и время во флэте +-10% хода от цены» (market_bg.btc_clock, раз в прогон)
    try:                                                                 # 10.10 владелец: «добавить общую капитализацию крипторынка и считать её изменение относительно 700 млрд» (market_bg.cap_total, строка на прогон)
        _cl = _tail_lines(BASE_DIR / "output" / "market_cap.jsonl", 20000)
        _cr = json.loads(_cl[-1]) if _cl else None
        fsq["cap"] = None if not _cr else {k: _cr.get(k) for k in ("at", "total_usd", "alt_usd", "tv_total_usd", "tv_total3_usd", "tv_btc_dom", "base_usd", "base_src", "over_base_usd", "over_base_pct",
                                                                     "over_base_chg_run_usd", "over_base_chg_d1_usd", "alt_chg_run_usd", "alt_chg_d1_usd", "zone", "zone_prev", "marks_usd")}
    except Exception as e:  # noqa: BLE001
        print(f"cap: сбой {type(e).__name__}: {e}"); fsq["cap"] = None
    try:                                                                 # 10.10 владелец: «после достижения 400 уже гореть красным какая-то метка на экране» — котёл больших ростов (pump_pot.py, пишет прогон)
        _pp = _read(BASE_DIR / "output" / "pump_pot.json", None)
        fsq["pot"] = None if not _pp else dict({k: _pp.get(k) for k in ("at", "pot_usd", "used_usd", "left_usd", "warn_usd", "warn", "full", "full_at", "reset_at", "cycle_from", "state", "n", "active")},
                                               moves=[dict(sym=m["sym"], added=m["added"], done=m["done"], cap_before=m["cap_before"], cap_peak=m["cap_peak"]) for m in (_pp.get("moves") or [])[:8]])
    except Exception as e:  # noqa: BLE001
        print(f"pot: сбой {type(e).__name__}: {e}"); fsq["pot"] = None
    _st = dict(**fsq, meta=meta(now), entry=ent, open=op, closed=cl, closed_hist=hist, charts=charts(syms), score=score(cl), board=board, board_day=board_day(now), board_3h=dict(blocks=dict(_B3H), neutral=list(NEUTRAL_3H), prog=dict(_P3H)), bx_warn=warn)
    _fc_now(_st.get("forecasts"))
    try:                                                                 # 17.10: избранные владельца — после board_day, когда есть _PX_NOW
        _st["favorites"] = favorites(now)
    except Exception as e:  # noqa: BLE001
        print(f"избранные: сбой {type(e).__name__}: {e}"); _st["favorites"] = []
    try:                                                                 # 27.10 владелец: «в нём (кольцо на галактике) показывать все монеты, которые выросли 50+% за 24 часа»
        _uni = board_universe(now)                                       #   скользящие 24 ч фьючерсов Binance (ticker/24hr), только крипто-состав доски
        _st["up24"] = sorted([dict(sym=x["symbol"], chg=round(float(x["priceChangePercent"]), 1), px=float(x["lastPrice"]))
                              for x in (get_json("https://fapi.binance.com/fapi/v1/ticker/24hr", weight=40) or [])
                              if str(x.get("symbol", "")).endswith("USDT") and (_uni is None or x["symbol"] in _uni) and float(x.get("priceChangePercent") or 0) >= 50],
                             key=lambda r: -r["chg"])
    except Exception as e:  # noqa: BLE001
        print(f"рост 50+% за 24 ч: сбой {type(e).__name__}: {e}"); _st["up24"] = []
    for _w in list(_st.get("week") or []) + list(_st.get("pre") or []):   # свежая цена монет «на неделе» и «до хода» — тем же запросом всех цен
        _p = _PX_NOW["px"].get(_w["sym"])
        if _p:
            _w["now"], _w["now_t"] = _p, round(_PX_NOW["t"], 1)
        _w["px"] = _p or _w.get("px_now")
    try:                                                                 # 12.10: линия цены карточки звезды — получасовки за неделю (столько живёт звезда и её пузыри) и свежая цена
        import market_bubbles as _mb2                                    #   последней точкой; у монет «на неделе» и у кристаллов очереди — поля closes, times (unix UTC), px
        for _q in list(_st.get("queue") or []) + list(_st.get("week") or []) + list(_st.get("pre") or []):
            _rw = [r for r in _mb2._rows(_q["sym"]) if now - (_unix(r[0]) + 1800) <= _mb2.MOB_RECENT_H * 3600]
            _cl, _tm = [r[2] for r in _rw], [_unix(r[0]) + 1800 for r in _rw]
            _p = _PX_NOW["px"].get(_q["sym"])
            if _p:
                _cl, _tm = _cl + [_p], _tm + [round(_PX_NOW["t"], 1)]
            _q["closes"], _q["times"] = _cl, _tm
            if not _q.get("px"):
                _q["px"] = _p or (_cl[-1] if _cl else None)
    except Exception as e:  # noqa: BLE001
        print(f"линия цены звёзд: {type(e).__name__}: {e}")
    return _st


QSTAR_MEM = BASE_DIR / "output" / "queue_star_tg.json"


def queue_star_tg(s: dict, now: float) -> None:
    """12.10 02:20 UTC (владелец: «из отправки в тг убери всё, кроме 3 подряд в топе, отправку»; «bat strk ain — для примера»): единственные сообщения
    в Телеграм — про звёзды очереди. ПОЯВИЛАСЬ: монета три прогона подряд в первых Q_TOP местах (поле top3 у queue_now). ИСЧЕЗЛА (12.10 03:30 UTC:
    «и должно сообщение об исчезании тоже приходить»): кристалл монеты ушёл с реки — её больше нет в queue_now (вне топа дольше допуска Q_SLIP прогонов).
    На одну жизнь кристалла — одно «появилась» и одно «исчезла»; не ушло (сеть) — повтор в следующую сборку. Память — output/queue_star_tg.json.
    Вся прежняя отправка выключена: "enabled": false в config/telegram_config.json, а токен и чат лежат под ключами queue_stars_bot_token /
    queue_stars_chat_id — их читает только эта функция (12.10 03:30 UTC, «и сообщения о потолке тоже пока убери из тг», «отключи, просто не удаляй»:
    «потолок» шлёт давно запущенный прогон своим старым кодом, под прежними ключами он бота и чат больше не находит). Вернуть прежнюю отправку —
    переименовать ключи обратно в bot_token / chat_id и поставить enabled: true."""
    try:
        raw = json.loads((BASE_DIR / "config" / "telegram_config.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    token = raw.get("queue_stars_bot_token") or raw.get("bot_token"); chat = raw.get("queue_stars_chat_id") or raw.get("chat_id")
    if not raw.get("queue_stars") or not (token and chat):
        return
    cfg = dict(raw, bot_token=token, chat_id=chat)
    name = lambda sym: sym[:-4] if sym.endswith("USDT") else sym
    path = lambda pl: " → ".join("—" if p is None else str(p) for p in (pl or []))

    def send(sym: str, txt: str) -> bool:
        try:
            import cg_shot
            from send_brief_telegram import chat_ids, _send_to
            ok = all([_send_to(txt + "\n\n" + cg_shot.links(sym), cfg, c) for c in chat_ids(cfg)])
            print(f"Телеграм звезда очереди: {txt.splitlines()[0]} · {'ушло' if ok else 'НЕ ушло'}"); return ok
        except Exception as e:  # noqa: BLE001
            print(f"звезда очереди в Телеграм {sym}: {type(e).__name__}: {e}"); return False
    onriver = {q["sym"]: q for q in (s.get("queue") or [])}
    mem = dict((_read(QSTAR_MEM, {}) or {}).get("sent") or {})
    mem = {k: (v if isinstance(v, dict) else dict(t=float(v))) for k, v in mem.items()}        # прежний формат памяти — просто время
    for sym, q in onriver.items():
        if sym in mem:                                                    # кристалл жив — запоминаем последние места на случай ухода
            mem[sym].update(last3=q.get("last3"), res=q.get("res")); continue
        if not q.get("top3"):
            continue
        v2c = q.get("v2c")
        tail = (f" · оборот к капитализации {float(v2c) * 100:.0f}%" if isinstance(v2c, (int, float)) and v2c < 10 else
                f" · оборот к капитализации ×{float(v2c):.1f}" if isinstance(v2c, (int, float)) else "")
        if send(sym, f"⭐ {name(sym)} — три прогона подряд в топе очереди\nместа: {path(q.get('last3'))}\n"
                     f"ход с начала суток UTC {float(q.get('res') or 0):+.1f}%{tail}"):
            mem[sym] = dict(t=now, last3=q.get("last3"), res=q.get("res"))
    for sym in [k for k in mem if k not in onriver]:
        m = mem[sym]; since = datetime.fromtimestamp(float(m.get("t") or now), timezone.utc)
        if send(sym, f"✖ {name(sym)} — ушла из топа очереди\nв топе была с {since:%d.%m %H:%M} UTC ({(now - since.timestamp()) / 3600:.1f} ч)\n"
                     f"последние места, пока держалась: {path(m.get('last3')) or '—'}"):
            del mem[sym]
    try:
        tmp = QSTAR_MEM.with_suffix(".tmp"); tmp.write_text(json.dumps(dict(sent=mem), ensure_ascii=False), encoding="utf-8"); tmp.replace(QSTAR_MEM)
    except OSError:
        pass


def pre_move_tg(s: dict, now: float) -> None:
    """21.10 владелец («делай»): «до хода» в Телеграм — одно сообщение, когда монета встала в список; выпала и вернулась — снова.
    Память — PRE_TG_MEM; настройки бота и чата — как у queue_star_tg."""
    try:
        raw = json.loads((BASE_DIR / "config" / "telegram_config.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    token = raw.get("queue_stars_bot_token") or raw.get("bot_token"); chat = raw.get("queue_stars_chat_id") or raw.get("chat_id")
    if not raw.get("queue_stars") or not (token and chat):
        return
    cfg = dict(raw, bot_token=token, chat_id=chat)
    cur = {x["sym"]: x for x in (s.get("pre") or [])}
    mem = {k: v for k, v in ((_read(PRE_TG_MEM, {}) or {}).items()) if k in cur}
    for sym, x in cur.items():
        if sym in mem:
            continue
        pl = x.get("place_now")
        txt = (f"🔹 {sym[:-4]} — до хода: движок «сквиз», от дна 7 дн +{float(x['run7']):.1f}%, интерес за сутки +{float(x['oi24']):.1f}%\n"
               f"место в очереди: {pl if pl else 'вне очереди'} · ход с начала суток UTC {float(x.get('res') or 0):+.1f}%\n"
               f"пороги Claude, по 07–21.10 из таких пошло около 1 из 12")
        try:
            import cg_shot
            from send_brief_telegram import chat_ids, _send_to
            ok = all([_send_to(txt + "\n\n" + cg_shot.links(sym), cfg, c) for c in chat_ids(cfg)])
        except Exception as e:  # noqa: BLE001
            print(f"до хода в Телеграм {sym}: {type(e).__name__}: {e}"); ok = False
        print(f"Телеграм до хода: {sym[:-4]} · {'ушло' if ok else 'НЕ ушло'}")
        if ok:
            mem[sym] = now
    try:
        tmp = PRE_TG_MEM.with_suffix(".tmp"); tmp.write_text(json.dumps(mem), encoding="utf-8"); tmp.replace(PRE_TG_MEM)
    except OSError:
        pass


QWEEK_MEM = BASE_DIR / "output" / "queue_week_tg.json"


def queue_week_tg(s: dict, now: float) -> None:
    """12.10 03:50 UTC (владелец): монеты «на неделе» (были первыми от 5 прогонов подряд за неделю) в Телеграм — «если цена держится или растёт в течение
    часа или снова в первые вернулась, даже 1 раз»; «держится — значит не отдала ход больше 30%»; «или вернулась снова к −30% от вершины или больше»;
    «также с подписью на неделе и в какой день была». Три сообщения на монету:
      • СНОВА ПЕРВАЯ — после серии монета опять встала в первые, хоть на один прогон (раз на каждый новый заход);
      • ДЕРЖИТ ХОД — WEEK_HOLD_MIN минут после ухода из первых цена ни разу не опускалась ниже уровня «вершина − WEEK_GIVEBACK_PCT % хода»;
      • ВЕРНУЛАСЬ К ВЕРШИНЕ — была ниже этого уровня и снова WEEK_HOLD_MIN минут держится не ниже его.
    Ход — от цены, с которой монета стала первой (начало серии), до вершины после этого; вершина до первой сборки — по получасовкам (pump_pot.hist_rows),
    дальше — по ценам каждой сборки. Память — output/queue_week_tg.json (цены за последний час, вершина, состояние). В первую сборку и по монетам, чей час
    после ухода давно прошёл, состояние только запоминается — без сообщений задним числом. Настройки бота и чата — как у queue_star_tg."""
    try:
        raw = json.loads((BASE_DIR / "config" / "telegram_config.json").read_text(encoding="utf-8"))
        import stars_new as sn
    except (OSError, ValueError, ImportError):
        return
    token = raw.get("queue_stars_bot_token") or raw.get("bot_token"); chat = raw.get("queue_stars_chat_id") or raw.get("chat_id")
    if not raw.get("queue_stars") or not (token and chat):
        return
    cfg = dict(raw, bot_token=token, chat_id=chat)
    first_run = not QWEEK_MEM.exists()
    mem = _read(QWEEK_MEM, {}) or {}
    coins = dict(mem.get("coins") or {})
    hold_s, give = float(sn.WEEK_HOLD_MIN) * 60, float(sn.WEEK_GIVEBACK_PCT) / 100

    def send(sym: str, head: str, w: dict, extra: str = "") -> bool:
        txt = (f"📅 {w['name']} — на неделе · {head}\n" + (extra + "\n" if extra else "")
               + f"была первой {w['n']} прогонов подряд {w['day']} ({w['hours']} UTC)")
        try:
            import cg_shot
            from send_brief_telegram import chat_ids, _send_to
            ok = all([_send_to(txt + "\n\n" + cg_shot.links(sym), cfg, c) for c in chat_ids(cfg)])
            print(f"Телеграм «на неделе»: {w['name']} · {head} · {'ушло' if ok else 'НЕ ушло'}"); return ok
        except Exception as e:  # noqa: BLE001
            print(f"«на неделе» в Телеграм {sym}: {type(e).__name__}: {e}"); return False
    live = set()
    for w in s.get("week") or []:
        sym = w["sym"]; live.add(sym); px = w.get("now") or w.get("px_now")
        c = coins.get(sym) or {}
        if c.get("t_from") != w["t_from"]:                                # новая серия — счёт хода заново
            c = dict(t_from=w["t_from"], base=w.get("px_from"), peak=None, ticks=[], hold=None, back=None, left=None)
            try:
                import pump_pot
                iso = lambda t: datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                rows = pump_pot.hist_rows(iso(w["t_from"]), iso(now), only={w["name"]}).get(w["name"]) or []
                c["peak"] = max((float(r[2]) for r in rows), default=None)
            except Exception as e:  # noqa: BLE001
                print(f"«на неделе» вершина {sym}: {type(e).__name__}: {e}")
        if px:
            c["peak"] = max(float(c.get("peak") or 0), float(px))
            c["ticks"] = [x for x in (c.get("ticks") or []) if now - x[0] <= hold_s + 600] + [[round(now), float(px)]]
        # 1. снова первая
        bf = w.get("back_from")
        if bf and c.get("back") != bf:
            if first_run or now - float(bf) > 2 * 3600 or send(sym, "снова первая в очереди", w):
                c["back"] = bf
        # 2. держит ход / вернулась к вершине
        base, peak = c.get("base"), c.get("peak")
        if w.get("first_now") or not w.get("left_at"):
            c["left"] = None; c["hold"] = None                            # пока первая — это первая категория, счёт удержания начнётся с ухода
        elif base and peak and peak > base and px:
            lvl = peak - give * (peak - base)
            span = [x for x in c["ticks"] if now - x[0] <= hold_s]
            full = bool(c["ticks"]) and now - c["ticks"][0][0] >= hold_s - 240 and now - float(w["left_at"]) >= hold_s
            ok = bool(span) and min(x[1] for x in span) >= lvl
            if c.get("left") != w["left_at"]:                             # новый уход из первых
                c["left"] = w["left_at"]; c["hold"] = None
            if full:
                was = c.get("hold")
                if ok and was is not True:
                    gb = (peak - float(px)) / (peak - base) * 100
                    extra = f"от вершины {peak:.6g} отдано {gb:.0f}% хода (ход {((peak / base) - 1) * 100:+.0f}% от {base:.6g})"
                    late = was is None and now - float(w["left_at"]) > hold_s + 45 * 60      # час после ухода давно прошёл — только запомнить
                    head = (f"{int(sn.WEEK_HOLD_MIN)} мин после ухода из первых держит ход" if was is None else
                            f"вернулась к вершине: {int(sn.WEEK_HOLD_MIN)} мин держится, отдано меньше {int(sn.WEEK_GIVEBACK_PCT)}% хода")
                    if first_run or late or send(sym, head, w, extra):
                        c["hold"] = True
                elif not ok:
                    c["hold"] = False
        coins[sym] = c
    coins = {k: v for k, v in coins.items() if k in live}
    try:
        tmp = QWEEK_MEM.with_suffix(".tmp"); tmp.write_text(json.dumps(dict(coins=coins), ensure_ascii=False), encoding="utf-8"); tmp.replace(QWEEK_MEM)
    except OSError:
        pass


QBUB_MEM = BASE_DIR / "output" / "queue_bubble_tg.json"


def _px_hour_txt(q: dict, now: float) -> str:
    """15.10 владелец («давай может цену добавлять час назад и сейчас»): строка «цена час назад → сейчас» по получасовкам звезды
    (q["closes"]/q["times"] — начала свечей, последняя точка — живая цена; час назад = закрытие последней свечи, закрывшейся
    не позже чем час назад). Нет ряда — пустая строка."""
    cl, tm = q.get("closes") or [], q.get("times") or []
    if len(cl) < 3 or len(cl) != len(tm):
        return ""
    ts = [float(x) / 1000 if float(x) > 1e11 else float(x) for x in tm]
    i = max((k for k in range(len(ts) - 1) if ts[k] + 1800 <= now - 3600), default=None)
    p_now = float(q.get("px") or cl[-1])
    if i is None or not cl[i] or not p_now:
        return ""
    p0 = float(cl[i])
    return f"цена: час назад {p0:.6g} → сейчас {p_now:.6g} ({(p_now / p0 - 1) * 100:+.1f}%)\n"


def _sell_verdict(q: dict, t_close: float, now: float) -> str:
    """вердикт по цене после крупных продаж (15.10, мерка Claude): живая цена против закрытия свечи с продажами (t_close — конец свечи)"""
    cl, tm = q.get("closes") or [], q.get("times") or []
    ts = [float(x) / 1000 if float(x) > 1e11 else float(x) for x in tm]
    i = next((k for k in range(len(ts) - 1) if abs(ts[k] + 1800 - t_close) < 60), None)
    p_now = float(q.get("px") or (cl[-1] if cl else 0) or 0)
    if i is None or not cl[i] or not p_now:
        return ""
    d = (p_now / float(cl[i]) - 1) * 100
    return (f"вердикт: цена держит ({d:+.1f}% к закрытию той свечи) — продажи принимают\n" if d >= 0
            else f"вердикт: цена ниже ({d:+.1f}% к закрытию той свечи) — продажи давят\n")


BTC_HOUR_MEM = BASE_DIR / "output" / "btc_hour_tg.json"


def btc_hour_tg(s: dict, now: float) -> None:
    """15.10 владелец: «давай btc ещё раз в час отсылать», «падает или сколько часов после сквиза», «если падает то каждый час, если уже
    отрастает то раз в 3 часа сколько часов от сквиза»: в тот же Телеграм, что и звёзды, — «₿ BTC 81 005 (за час −0.6%) — падает» каждый час
    (первая сборка часа UTC), пока стоит отметка falling (output/btc_clock.json); без отметки — «… — 15 ч после сквиза» раз в 3 часа.
    Цена — получасовки cq_v2/intraday/btc.jsonl (обновляет прогон скринера раз в полчаса)."""
    try:
        raw = json.loads((BASE_DIR / "config" / "telegram_config.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    token = raw.get("queue_stars_bot_token") or raw.get("bot_token"); chat = raw.get("queue_stars_chat_id") or raw.get("chat_id")
    if not raw.get("queue_stars") or not (token and chat):
        return
    hour = datetime.fromtimestamp(now, timezone.utc).strftime("%Y-%m-%dT%H")
    mem = _read(BTC_HOUR_MEM, {}) or {}
    B = s.get("btc_clock") or {}
    if mem.get("hour") == hour or now - float(mem.get("t") or 0) < (1 if B.get("falling") else 3) * 3600 - 600:
        return
    if B.get("falling"):
        state = "падает"
    elif (B.get("squeeze") or {}).get("at"):
        try:
            h = (now - datetime.strptime(B["squeeze"]["at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()) / 3600
            state = f"{h:.0f} ч после сквиза"
        except ValueError:
            state = ""
    else:
        state = ""
    rows = []
    try:
        for ln in _tail_lines(BASE_DIR / "cq_v2" / "intraday" / "btc.jsonl", 20000)[-6:]:
            try:
                r = json.loads(ln)
            except ValueError:
                continue
            if r.get("px"):
                rows.append((r["candle"], float(r["px"])))
    except Exception:  # noqa: BLE001
        rows = []
    px = ""
    if len(rows) >= 3:
        (_, p1), (_, p0) = rows[-1], rows[-3]
        px = f" {p1:,.0f}".replace(",", " ") + f" (за час {(p1 / p0 - 1) * 100:+.1f}%)"
    elif rows:
        px = f" {rows[-1][1]:,.0f}".replace(",", " ")
    if not state and not px:
        return
    txt = f"₿ BTC{px}" + (f" — {state}" if state else "")
    cfg = dict(raw, bot_token=token, chat_id=chat)
    try:
        from send_brief_telegram import chat_ids, _send_to
        ok = all([_send_to(txt, cfg, c) for c in chat_ids(cfg)])
    except Exception as e:  # noqa: BLE001
        print(f"биткоин в Телеграм: {type(e).__name__}: {e}"); ok = False
    print(f"Телеграм биткоин {hour}: {txt} · {'ушло' if ok else 'НЕ ушло'}")
    if ok:
        try:
            tmp = BTC_HOUR_MEM.with_suffix(".tmp"); tmp.write_text(json.dumps(dict(hour=hour, t=now, txt=txt), ensure_ascii=False), encoding="utf-8"); tmp.replace(BTC_HOUR_MEM)
        except OSError:
            pass


FAV_TG_MEM = BASE_DIR / "output" / "favorites_tg.json"
FAV_TG_EVERY_H = {"скоро": 3, "шевелятся": 12}      # 17.10 владелец: «по ним в тг тоже сделай отправку: если близко — раз в 3 часа, если шевелятся — раз в 12 часов»


def favorites_tg(s: dict, now: float, send=None) -> None:
    """ИЗБРАННЫЕ В ТЕЛЕГРАМ (17.10 владелец): монета из STATE.favorites с группой «скоро» — сообщение раз в 3 ч, «шевелятся» — раз в 12 ч;
    «на ходу» и без группы — не шлём (ушедшие владелец удаляет сам). Текст: группа, цена, ×от дна, интерес за 30/7 дн, фандинг, оборот,
    цена за 7 дн; ссылки cg_shot. Память output/favorites_tg.json {sym: unix последней отправки}. send — подмена отправки для проверки."""
    try:
        raw = json.loads((BASE_DIR / "config" / "telegram_config.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    token = raw.get("queue_stars_bot_token") or raw.get("bot_token"); chat = raw.get("queue_stars_chat_id") or raw.get("chat_id")
    if not raw.get("queue_stars") or not (token and chat):
        return
    cfg = dict(raw, bot_token=token, chat_id=chat)
    mem = _read(FAV_TG_MEM, {}) or {}
    for f in s.get("favorites") or []:
        g = f.get("group"); sym = f.get("sym")
        if not sym or g not in FAV_TG_EVERY_H:
            continue
        if now - float(mem.get(sym) or 0) < FAV_TG_EVERY_H[g] * 3600:
            continue
        name = sym[:-4] if sym.endswith("USDT") else sym
        k = (f["now"] / f["atl"]) if (f.get("now") and f.get("atl")) else None
        fmt = lambda v, u="%", p=0: "—" if v is None else f"{v:+.{p}f}{u}"
        txt = (f"{'🟡' if g == 'скоро' else '🟢'} {name} — избранное: {g}\n"
               f"цена {f.get('now')}" + (f" · ×{k:.1f} от дна" if k else "") + "\n"
               f"интерес в монетах: 30 дн {fmt(f.get('oi30'))}, 7 дн {fmt(f.get('oi7'))} · фандинг {fmt(f.get('fund3'), '%', 3)}"
               f" · оборот ×{f.get('vol_x') if f.get('vol_x') is not None else '—'} к среднему · цена за 7 дн {fmt(f.get('px7'))}")
        try:
            if send:
                ok = bool(send(sym, txt))
            else:
                import cg_shot
                from send_brief_telegram import chat_ids, _send_to
                ok = all([_send_to(txt + "\n\n" + cg_shot.links(sym), cfg, c) for c in chat_ids(cfg)])
        except Exception as e:  # noqa: BLE001
            print(f"избранное в Телеграм {sym}: {type(e).__name__}: {e}"); ok = False
        print(f"Телеграм избранное: {name} ({g}) · {'ушло' if ok else 'НЕ ушло'}")
        if ok:
            mem[sym] = now
    try:
        tmp = FAV_TG_MEM.with_suffix(".tmp"); tmp.write_text(json.dumps(mem), encoding="utf-8"); tmp.replace(FAV_TG_MEM)
    except OSError:
        pass


BUB_TG_WIN_H = 8   # 17.10 18:08 UTC владелец: «у нас там раз в 4 было поменяй на 8» — итог по пузырям через 8 ч после первого (было 4 с 15.10)

def queue_bubble_tg(s: dict, now: float, send=None) -> None:
    """КРУПНЫЕ ПРОДАЖИ ПО РЫНКУ У ЗВЁЗД — В ТЕЛЕГРАМ ИТОГОМ ЧЕРЕЗ 8 ЧАСОВ (с 17.10; 15.10 владелец: «давай может через 4 часа после появления, сколько
    пузырей появилось и что с ценой за это время, и только одно сообщение в 12 часов по монете, отсчёт от первого пузыря и за 4 часа после»; 17.10 18:08 UTC владелец: «пузыри давай раз в 8 часов… у нас там раз в 4 было поменяй на 8» — окно итога 4 ч → BUB_TG_WIN_H = 8 ч, повтор по монете 12 ч остался;
    до 15.10 сообщение уходило сразу на каждый пузырь — спецификация пузырей §8: индикатор размечает прошлое, «сейчас» не показывает).
    Пузыри — market_bubbles.py (белые на графике владельца = рыночные продажи), у звезды (кристалл очереди или «на неделе») в поле wbub.
    Первый пузырь открывает окно монеты (t0 — конец его свечи); в t0 + 8 ч одно сообщение: сколько пузырей было за 8 ч, цена на закрытии
    первой свечи → сейчас, минимум закрытий за окно и вердикт (мерка Claude: сейчас не ниже закрытия первой свечи — продажи принимают, ниже —
    давят). Следующее окно по монете — только с пузыря позже t0 + 12 ч. Пузырь старше 4 ч, впервые увиденный (монета только стала звездой
    или первая сборка), окна не открывает. send — подмена отправки для проверки."""
    try:
        raw = json.loads((BASE_DIR / "config" / "telegram_config.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    token = raw.get("queue_stars_bot_token") or raw.get("bot_token"); chat = raw.get("queue_stars_chat_id") or raw.get("chat_id")
    if not raw.get("queue_stars") or not (token and chat):
        return
    cfg = dict(raw, bot_token=token, chat_id=chat)
    mem = _read(QBUB_MEM, {}) or {}
    win = dict(mem.get("win") or {})
    size = {1: "малый", 2: "средний", 3: "большой"}
    seen = set()
    for q in list(s.get("queue") or []) + list(s.get("week") or []):
        sym = q.get("sym")
        if not sym or sym in seen:
            continue
        seen.add(sym)
        bubs = sorted((b for b in q.get("wbub") or [] if b.get("t")), key=lambda b: float(b["t"]))
        w = win.get(sym)
        if not w or now - float(w["t0"]) >= 12 * 3600:                  # окна нет или 12 ч прошли — новое с первого свежего пузыря
            lo = float(w["t0"]) + 12 * 3600 if w else 0
            b0 = next((b for b in bubs if float(b["t"]) >= lo and now - float(b["t"]) <= BUB_TG_WIN_H * 3600), None)
            if b0:
                win[sym] = w = dict(t0=float(b0["t"]), done=False)
        if not w or w.get("done") or not (BUB_TG_WIN_H * 3600 <= now - float(w["t0"]) <= (BUB_TG_WIN_H + 2) * 3600):   # итог — в t0 + 8 ч (запоздавший больше чем на 2 ч не шлём)
            continue
        t0 = float(w["t0"]); inw = [b for b in bubs if t0 <= float(b["t"]) <= t0 + BUB_TG_WIN_H * 3600]
        cl, tm = q.get("closes") or [], q.get("times") or []
        ts = [float(x) / 1000 if float(x) > 1e11 else float(x) for x in tm]
        i0 = next((k for k in range(len(ts) - 1) if abs(ts[k] + 1800 - t0) < 60), None)
        p_now = float(q.get("px") or (cl[-1] if cl else 0) or 0)
        name = sym[:-4] if sym.endswith("USDT") else sym
        d0 = datetime.fromtimestamp(t0 - 1800, timezone.utc); d1 = datetime.fromtimestamp(t0, timezone.utc)
        big = max(inw or [{}], key=lambda b: (int(b.get("size") or 1), float(b.get("x") or 0)))
        lines = [f"🟢 {name} — крупные продажи по рынку: {len(inw) or 1} за {BUB_TG_WIN_H} ч с {d0:%H:%M}–{d1:%H:%M} UTC",
                 f"крупнейшая: {size.get(int(big.get('size') or 1), 'малый')}" + (f", оборот ×{big['x']} к среднему" if big.get("x") else "")
                 + f" · таких за неделю: {q.get('wn') or len(bubs) or 1}"]
        if i0 is not None and cl[i0] and p_now:
            p0 = float(cl[i0]); mn = min(float(x) for x in cl[i0:] if x)
            dd = (p_now / p0 - 1) * 100
            lines.append(f"цена: {p0:.6g} → {p_now:.6g} ({dd:+.1f}%), минимум за окно {mn:.6g} ({(mn / p0 - 1) * 100:+.1f}%)")
            lines.append("вердикт: цена держит — продажи принимают" if dd >= 0 else "вердикт: цена ниже — продажи давят")
        lines.append("звезда: " + (str(q.get("week")) if q.get("week") else "в топе очереди"))
        txt = "\n".join(lines)
        try:
            if send:
                ok = bool(send(sym, txt))
            else:
                import cg_shot
                from send_brief_telegram import chat_ids, _send_to
                ok = all([_send_to(txt + "\n\n" + cg_shot.links(sym), cfg, c) for c in chat_ids(cfg)])
        except Exception as e:  # noqa: BLE001
            print(f"продажи в Телеграм {sym}: {type(e).__name__}: {e}"); ok = False
        print(f"Телеграм продажи: {name} окно с {d1:%d.%m %H:%M} UTC, {len(inw)} за 4 ч · {'ушло' if ok else 'НЕ ушло'}")
        if ok:
            w["done"] = True
    win = {k: v for k, v in win.items() if now - float(v["t0"]) < 16 * 3600}   # 16 ч: старое окно ещё нужно, чтобы следующее открылось не раньше t0 + 12 ч
    try:
        tmp = QBUB_MEM.with_suffix(".tmp"); tmp.write_text(json.dumps(dict(win=win), ensure_ascii=False), encoding="utf-8"); tmp.replace(QBUB_MEM)
    except OSError:
        pass


def write() -> Path:
    s = build()
    tmp = OUT.with_suffix(".tmp")
    tmp.write_text(json.dumps(s, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    tmp.replace(OUT)
    return OUT


if __name__ == "__main__":
    import fcntl
    _lk = open(OUT.with_suffix(".lock"), "w")
    try:
        fcntl.flock(_lk, fcntl.LOCK_EX | fcntl.LOCK_NB)     # fast_tier зовёт каждые 3 мин, сборка ~40 с — второй раз не запускаем
    except OSError:
        raise SystemExit(0)
    t = time.time()
    p = write()
    d = json.loads(p.read_text())
    # 24.10 владелец: «это убери» (предупреждения зеркала BingX в Телеграм) — выключено; функция bx_warn_tg оставлена, вернуть — раскомментировать
    # try:
    #     if _site_flags()[1]:                                             # 11.10: биржа на странице выключена — предупреждения зеркала в Телеграм не идут
    #         bx_warn_tg(d, time.time())
    # except Exception as e:  # noqa: BLE001
    #     print(f"предупреждения зеркала в Телеграм: {type(e).__name__}: {e}")
    # 24.10 владелец: «убери из тг пузыри» — отправка итогов по пузырям выключена (функция queue_bubble_tg оставлена; вернуть — раскомментировать)
    # try:
    #     queue_bubble_tg(d, time.time())                                  # 12.10: новый белый пузырь у звезды
    # except Exception as e:  # noqa: BLE001
    #     print(f"пузыри в Телеграм: {type(e).__name__}: {e}")
    try:
        favorites_tg(d, time.time())                                     # 17.10: избранные — «скоро» раз в 3 ч, «шевелятся» раз в 12 ч
    except Exception as e:  # noqa: BLE001
        print(f"избранное в Телеграм: {type(e).__name__}: {e}")
    try:                                                                 # 18.10 владелец: «цену обновлять раз в 3 минуты… только цену пока» — fast_px.py
        import subprocess                                                #   правит now/now_t избранных раз в 3 мин, пока бот на паузе и новой сборки нет
        subprocess.Popen([sys.executable, "fast_px.py"], cwd=BASE_DIR, stdout=open(BASE_DIR / "output" / "fast_px.log", "a"),
                         stderr=subprocess.STDOUT, start_new_session=True)
    except Exception as e:  # noqa: BLE001
        print(f"fast_px: {type(e).__name__}: {e}")
    # 24.10 владелец: «btc тоже убери» — сообщения о биткоине в Телеграм выключены (функция btc_hour_tg оставлена; вернуть — раскомментировать)
    # try:
    #     btc_hour_tg(d, time.time())                                      # 15.10: биткоин раз в час — «падает» или часы после сквиза
    # except Exception as e:  # noqa: BLE001
    #     print(f"биткоин в Телеграм: {type(e).__name__}: {e}")
    try:
        queue_week_tg(d, time.time())                                    # 12.10: вторая категория «на неделе» — снова первая, держит ход, вернулась к вершине
    except Exception as e:  # noqa: BLE001
        print(f"«на неделе» в Телеграм: {type(e).__name__}: {e}")
    try:
        pre_move_tg(d, time.time())                                      # 21.10 владелец «делай»: список «до хода»
    except Exception as e:  # noqa: BLE001
        print(f"«до хода» в Телеграм: {type(e).__name__}: {e}")
    try:
        queue_star_tg(d, time.time())                                    # 12.10: единственное сообщение в Телеграм — «3 подряд в топе»
    except Exception as e:  # noqa: BLE001
        print(f"звёзды очереди в Телеграм: {type(e).__name__}: {e}")
    print(f"fast_state: вход {len(d['entry'])}, в работе {len(d['open'])}, закрыто {len(d['closed'])}, графиков {len(d['charts'])}, "
          f"{p.stat().st_size // 1024} КБ, {time.time() - t:.0f} с")
    # 04.10 04:15 владелец: «давай только в журнал сделок тогда писать и всё», «делай» — страница журнала сделок на сайте (book.html, render_book.py) собирается здесь же,
    # каждые 3 минуты (сборка ~1 с); на сайт уходит вместе с прогоном — он выкладывает все изменившиеся файлы. Ни прогон, ни бот для этого не перезапускаются.
    try:
        import render_book
        _bk = BASE_DIR / "book.html"; _tmp = _bk.with_suffix(".tmp")
        _tmp.write_text(render_book.render_book(), encoding="utf-8"); _tmp.replace(_bk)
        print(f"книга: book.html {_bk.stat().st_size // 1024} КБ")
    except Exception as e:  # noqa: BLE001
        print(f"книга: не собралась — {type(e).__name__}: {e}")
    # 05.10 владелец: «чтобы бот находил всплески, ты… делал выводы, разбирая эти монеты через два, четыре, шесть, восемь часов… можешь начинать» —
    # журнал всплесков (surge_journal.py): читает лог бота и уже записанные файлы, с Binance ничего не запрашивает, в торговлю не вмешивается
    try:
        import surge_journal
        print(surge_journal.update())
    except Exception as e:  # noqa: BLE001
        print(f"журнал всплесков: сбой {type(e).__name__}: {e}")
