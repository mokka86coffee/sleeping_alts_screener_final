"""Список монет FLOW в файл output/flow_watch.json.

Пишет боевая сборка страниц (render_page, persist=True): монеты списка
FLOW с ключом подкейса и границами суточного коридора (low/high).
Старая ветка collect_flat_watch (output/flat_watch.json для удалённого
bubble_bot.py) удалена 03.12 — файл никто не читал.
"""
# Слой: контроллер — список монет FLOW с коридором в output/flow_watch.json

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
import project_paths

try:
    from core_config import BASE_DIR
    from core_http import log
except ImportError:
    BASE_DIR = project_paths.ROOT
    def log(msg: str) -> None:
        print(msg)

FLOW_WATCH_PATH = BASE_DIR / "output" / "flow_watch.json"


def _corridor(c) -> tuple[float, float] | None:
    """Границы коридора из суточных крайних, если они есть в raw."""
    raw = getattr(c, "raw", {}) or {}
    hi, lo = raw.get("high_24h"), raw.get("low_24h")
    try:
        hi, lo = float(hi), float(lo)
    except (TypeError, ValueError):
        return None
    if hi > lo > 0:
        return lo, hi
    return None


def collect_flow_watch(candidates: list, persist: bool = False) -> str:
    """Мост v2 «FLOW-полигон» ([stated] 24.08: «прогонять наш список
    flow и понимать, как лучше выстраивать ТВХ»). Боту уходят ТОЛЬКО
    монеты списка FLOW — те же, что на ленте стратегии, — вместе с
    коротким ключом подкейса (hidden/spring/churn/fuel/dormant/
    taker/leverage). Бот гоняет по ним три этапа (тех → ход →
    закрытие) на 5m и журналирует события ведения; разрез статистики
    по кейсам потом скажет, на каких фигурах какая механика работает."""
    from analytics_flow import case_key, case_of

    picked: list[dict] = []
    for c in candidates:
        sym = getattr(c, "symbol", "").upper()
        if not sym or not getattr(c, "flow", None):
            continue
        raw = getattr(c, "raw", {}) or {}
        try:
            price = float(raw.get("price") or 0)
        except (TypeError, ValueError):
            continue
        if price <= 0:
            continue
        corr = _corridor(c)
        if corr is None:
            try:
                atr = float(raw.get("atr_pct") or 0)
            except (TypeError, ValueError):
                atr = 0.0
            span = price * max(atr, 1.0) / 100.0
            corr = (price - span, price + span)
        low, high = corr
        picked.append({
            "sym": sym,
            "case": case_key(case_of(c)) or "flow",
            "price": price,
            "low": low,
            "high": high,
        })

    doc = {"coins": picked,
           "_meta": {"count": len(picked),
                     "src": "flow",
                     "at": datetime.now(timezone.utc)
                     .isoformat(timespec="seconds")}}
    if persist:
        FLOW_WATCH_PATH.write_text(
            json.dumps(doc, ensure_ascii=False, indent=1),
            encoding="utf-8")
    cases: dict[str, int] = {}
    for p in picked:
        cases[p["case"]] = cases.get(p["case"], 0) + 1
    по_кейсам = ", ".join(f"{k} {v}" for k, v in sorted(cases.items()))
    return (f"{FLOW_WATCH_PATH.name}: {len(picked)} монет FLOW"
            + (f" ({по_кейсам})" if по_кейсам else ""))
