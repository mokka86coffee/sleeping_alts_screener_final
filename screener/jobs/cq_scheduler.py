#!/usr/bin/env python3
"""Суточный планировщик дозабора CryptoQuant (30.08.2026).

Крутится вечным процессом: раз в сутки, в 01:10 UTC (дневка CQ к
этому часу закрыта), запускает cryptoquant_fetch.py --update и
дописывает свежие дни поверх архива. При старте сразу проверяет
свежесть архива и дотягивает, если тот старше двадцати часов.
Неудача — три ретрая через полчаса, лог в <out>/_fetch.log,
процесс не умирает никогда.

Запуск фоном:
    export CQ_TOKEN="..."
    nohup .venv/bin/python screener/jobs/cq_scheduler.py \
        --journal /путь/leaders.json --out /путь/cq_v2 >/dev/null 2>&1 &

Либо из своего планировщика: from cq_scheduler import ensure_fresh
и звать ensure_fresh(journal, out) раз в час — сама решит, пора ли.
"""
# Слой: модель — суточный планировщик дозабора CryptoQuant
import argparse
import datetime as dt
import json
import os
import subprocess
import sys
import time
from pathlib import Path
import project_paths

FETCH = project_paths.ROOT / "screener" / "sources" / "cryptoquant_fetch.py"
RUN_AT_UTC = (1, 10)          # час, минута
# 05.09: суточный обход по КАЛЕНДАРЮ (ветка «отставание» ниже — нет
# последнего закрытого дня → тянуть), а не по возрасту. Возрастной порог
# оставлен только как страховка на случай битой сводки: 30 ч при
# нормальной работе не наступают, отставание ловится с 01:00 UTC раньше.
# Было 20 ч — и обход срабатывал днём, когда новой дневки быть не могло
# (04.09 14:53 UTC), а утренняя дневка при этом ждала следующего цикла.
STALE_HOURS = 30
LAG_MIN_HOURS = 3             # реже проверять «источник ещё не выложил день»
MAX_NEW = 8                   # новичков за один прицельный добор
RETRIES, RETRY_SLEEP = 2, 60    # 10.10 02:40 UTC (владелец: «каждые 30 мин должно ходить»): было 3 × 1800 с — при недоступном кванте
                                #   поток прогона висел на повторах до 20 мин каждый прогон, прогоны шли раз в 40–50 мин


def log(out: Path, msg: str) -> None:
    line = f"{dt.datetime.now(dt.timezone.utc):%Y-%m-%d %H:%M:%S} {msg}"
    print(line, flush=True)
    out.mkdir(exist_ok=True)
    with open(out / "_fetch.log", "a") as f:
        f.write(line + "\n")


def archive_age_hours(out: Path) -> float:
    """Возраст ПОЛНОГО обхода журнала.

    Поле full_at пишет только полный прогон сборщика; прицельный
    добор одной монеты его не трогает — иначе новичок омолаживал бы
    весь архив и отменял суточный обход. Поля нет (сводка старая) —
    падаем на mtime файла, как было.
    """
    p = out / "_summary.json"
    if not p.exists():
        return 1e9
    try:
        at = (json.loads(p.read_text()) or {}).get("full_at")
        if at:
            t = dt.datetime.strptime(at, "%Y-%m-%dT%H:%M:%SZ")
            t = t.replace(tzinfo=dt.timezone.utc)
            return (dt.datetime.now(dt.timezone.utc)
                    - t).total_seconds() / 3600
    except Exception:
        pass
    return (time.time() - p.stat().st_mtime) / 3600


def journal_bases(journal: str) -> set:
    """Тикеры журнала теми же правилами, что у сборщика."""
    try:
        raw = json.loads(Path(journal).read_text())
    except Exception:
        return set()
    return {k[:-4].lower() for k in raw
            if k != "_meta" and k.endswith("USDT")}


def archive_bases(out: Path) -> set:
    """Монеты, у которых файл в архиве уже есть."""
    if not out.exists():
        return set()
    return {p.stem for p in out.glob("*.json")
            if not p.name.startswith(("_", "."))}


def run_fetch(journal: str, out: Path) -> bool:
    cmd = [sys.executable, str(FETCH), "--update",
           "--journal", journal, "--out", str(out)]
    for i in range(1, RETRIES + 1):
        log(out, f"дозабор, попытка {i}: {' '.join(cmd[1:])}")
        r = subprocess.run(cmd, capture_output=True, text=True)
        tail = (r.stdout or r.stderr).strip().splitlines()[-1:] or ["?"]
        log(out, f"код {r.returncode} · {tail[0]}")
        if r.returncode == 0:
            return True
        time.sleep(RETRY_SLEEP)
    return False


def run_fetch_only(bases: list, out: Path) -> bool:
    """Прицельный добор списка монет. Ретраев нет: новичок не должен
    держать часовой прогон полчаса — не вышло, возьмём следующим."""
    cmd = [sys.executable, str(FETCH), "--update",
           "--only", ",".join(bases), "--out", str(out)]
    log(out, f"добор новичков: {', '.join(bases)}")
    r = subprocess.run(cmd, capture_output=True, text=True)
    tail = (r.stdout or r.stderr).strip().splitlines()[-1:] or ["?"]
    log(out, f"код {r.returncode} · {tail[0]}")
    return r.returncode == 0


def archive_data_day(out: Path) -> str:
    """Дата самой свежей ТОЧКИ архива после полного обхода."""
    p = out / "_summary.json"
    if not p.exists():
        return ""
    try:
        return str((json.loads(p.read_text()) or {}).get("full_data_at") or "")
    except Exception:
        return ""


def last_closed_utc_day(now: dt.datetime = None) -> str:
    """Последняя дневка, которая у источника точно закрыта.

    День закрывается в полночь UTC, публикация занимает ещё
    несколько минут — до 01:00 UTC считаем закрытым позавчерашний.
    """
    now = now or dt.datetime.now(dt.timezone.utc)
    back = 2 if now.hour < 1 else 1
    return (now - dt.timedelta(days=back)).date().isoformat()


def ensure_fresh(journal: str, out: Path) -> bool:
    """Дотянуть архив. Три независимые причины дозабора:

    СОСТАВ — в журнале есть монета, которой нет в архиве;
    ОТСТАВАНИЕ — в архиве нет последнего закрытого дня;
    ВОЗРАСТ — полному обходу больше STALE_HOURS.

    Состав проверяется первым и от возраста НЕ зависит. Новая монета
    журнала — единственный случай, когда данные нужны немедленно, а
    прежний сторож отдавал их последними: новичок приходит в лидеры
    между суточными обходами, архив при этом свеж, сторож отвечает
    «всё в порядке» — и дальше молчит вся цепочка. Нет
    cq_v2/<base>.json — нет репутации, нет сюжета в зале, нет
    flow_<base>.html, кнопка ai даёт 404. Так ZORA стала лидером и
    осталась без единой строки (30.08).

    ОТСТАВАНИЕ — второй живой случай (30.08): ручной прогон в 02:41
    по местному (UTC+3) опередил закрытие дневки на девятнадцать
    минут и принёс данные по 28-е вместо 29-го. Прогон отработал
    успешно, файл только что записан — по возрасту архив свежий, по
    содержимому отстал на сутки. Возраст файла и возраст ДАННЫХ —
    разные вещи, и сторож обязан смотреть на второе.
    Порог LAG_MIN_HOURS не даёт долбить источник каждый час, если
    он сам ещё не выложил день.
    """
    ok = True
    miss = sorted(journal_bases(journal) - archive_bases(out))
    if miss:
        batch, rest = miss[:MAX_NEW], miss[MAX_NEW:]
        log(out, f"нет в архиве: {len(miss)} ({', '.join(miss[:12])})"
            + (f"; беру {MAX_NEW}, остальных возьмёт следующий прогон"
               if rest else ""))
        ok = run_fetch_only(batch, out)

    age = archive_age_hours(out)
    have, want = archive_data_day(out), last_closed_utc_day()
    lag = bool(have and have < want and age >= LAG_MIN_HOURS)
    if age < STALE_HOURS and not lag:
        return ok
    log(out, f"данные по {have}, ждём {want} (возраст {age:.1f} ч)"
        if lag else
        f"полный обход старше {STALE_HOURS} ч (возраст {age:.1f} ч)")
    return run_fetch(journal, out) and ok


def seconds_to_next_run(now: dt.datetime) -> float:
    tgt = now.replace(hour=RUN_AT_UTC[0], minute=RUN_AT_UTC[1],
                      second=0, microsecond=0)
    if tgt <= now:
        tgt += dt.timedelta(days=1)
    return (tgt - now).total_seconds()


LOCK_MAX_H = 3                # замок старше — считаем брошенным (10.10)


def _lock(out: Path):
    """один обход кванта за раз: замок cq_v2/_fetch.lock с pid; живой чужой замок — не запускаемся (10.10)"""
    p = out / "_fetch.lock"
    try:
        if p.exists():
            pid = int((p.read_text() or "0").split()[0])
            age_h = (time.time() - p.stat().st_mtime) / 3600
            alive = False
            try:
                os.kill(pid, 0); alive = True
            except (OSError, ValueError):
                alive = False
            if alive and age_h < LOCK_MAX_H:
                return None
        p.write_text(f"{os.getpid()} {int(time.time())}")
        return p
    except OSError:
        return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--journal", required=True)
    ap.add_argument("--out", default="cq_v2")
    ap.add_argument("--once", action="store_true", help="10.10: один ensure_fresh и выход — так зовёт прогон run.py в отдельном процессе, не ожидая")
    a = ap.parse_args()
    out = Path(a.out)

    try:                                   # ключи из config.json,
        from config import load as _cfg   # export главнее файла
        _cfg()
    except Exception:
        pass
    if not os.environ.get("CQ_TOKEN", "").strip():
        print("нет CQ_TOKEN в окружении")
        return 1

    if a.once:                             # 10.10 (владелец «каждые 30 мин должно ходить»): прогон больше не ждёт квант —
        lk = _lock(out)                    #   обход идёт отдельным процессом, один за раз
        if lk is None:
            log(out, "обход уже идёт в другом процессе — пропуск"); return 0
        try:
            return 0 if ensure_fresh(a.journal, out) else 1
        finally:
            try:
                lk.unlink()
            except OSError:
                pass
    log(out, "планировщик поднят")
    ensure_fresh(a.journal, out)          # догнать при старте
    while True:
        pause = seconds_to_next_run(dt.datetime.now(dt.timezone.utc))
        log(out, f"сон до 01:10 UTC ({pause/3600:.1f} ч)")
        time.sleep(pause)
        try:
            run_fetch(a.journal, out)
        except Exception as e:            # что бы ни случилось — жить
            log(out, f"неожиданное: {e}")


if __name__ == "__main__":
    sys.exit(main())
