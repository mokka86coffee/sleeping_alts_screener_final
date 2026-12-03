"""СТОРОЖ ПРОЦЕССОВ (29.09, владелец: «добавь в прогон, чтобы он проверял такие вещи и убивал лишние процессы, а нужные запускал, если их нет»).
ЕДИНЫЙ ЗАПУСК (04.12, владелец: «перенеси все запуски со всеми проверками на повторный запуск, ожидание, поднятие упавших в один run.py…
и добавь флаг, чтобы он убил все теневые скрипты»). Вся таблица «что должно жить» — здесь, в SERVICES; run.py только зовёт:

  .venv/bin/python run.py --loop     # 1) гасит прежние копии прогона, 2) по порядку поднимает то, чего нет, и ждёт ответа портов:
                                     #    страницы 8799 → сайт бота 8765 → поток ликвидаций → быстрый бот, 3) дальше раз в минуту сторож:
                                     #    нет процесса — запуск, копий больше одной — лишние гасятся, порт молчит три проверки — перезапуск
  .venv/bin/python run.py --stop     # гасит ВСЁ, что запускает прогон (сам прогон, бота, оба сервера, поток, их подпроцессы)
  .venv/bin/python watchdog.py       # показать, что запущено и что сделал бы сторож (ничего не трогает)

Считаются только настоящие python-процессы (обёртки zsh -c и grep не в счёт). Гасится только то, у чего рабочая папка — этот проект
(копии из рабочих деревьев и чужих папок не трогаются). Процессы живут отдельно от прогона: Ctrl+C в прогоне их не гасит — для этого --stop.
Ничего не запускается и не гасится сторожем, пока стоит WATCHDOG_ENABLED = False (core_config); --stop работает всегда.
"""
# Слой: вход — сторож процессов: единый запуск, поднимает упавшие, гасит лишние, останавливает всё
from __future__ import annotations

import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
PAGES_PORT = 8799          # страницы прогона (intro.html, coin.html …) — python -m http.server из корня, только с этого компьютера
PORT_WAIT_S = 20           # сколько ждать ответа порта после запуска
PORT_STRIKES = 3           # процесс есть, порт молчит столько проверок подряд — перезапуск
STOP_WAIT_S = 8            # сколько ждать после SIGTERM до SIGKILL


def _flag(name: str | None, default: bool = True) -> bool:
    if not name:
        return True
    try:
        import core_config
        return bool(getattr(core_config, name, default))
    except ImportError:
        return default


def _fast_port() -> int:
    try:
        from core_config import FAST_SERVER_PORT
        return int(FAST_SERVER_PORT)
    except ImportError:
        return 8765


# ПОРЯДОК СПИСКА = ПОРЯДОК ЗАПУСКА. имя → команда (после python), лог в output/, признаки в командной строке (все должны быть),
# порт (ждать ответа; None — не сервер), флаг core_config (False — не запускать и не гасить)
SERVICES = [
    {"name": "страницы 8799", "cmd": ["-m", "http.server", str(PAGES_PORT), "--bind", "127.0.0.1"], "log": "pages_server.log",
     "match": ["http.server", str(PAGES_PORT)], "port": PAGES_PORT, "flag": None},
    {"name": "fast_server.py", "cmd": ["fast_server.py"], "log": "fast_server.log",
     "match": ["fast_server.py"], "port": _fast_port(), "flag": "FAST_PAGE_ENABLED"},
    {"name": "liq_stream.py", "cmd": ["liq_stream.py"], "log": "liq_stream.log",
     "match": ["liq_stream.py"], "port": None, "flag": "LIQ_STREAM_ENABLED"},
    {"name": "fast_tier.py", "cmd": ["fast_tier.py", "--loop"], "log": "fast_tier.log",
     "match": ["fast_tier.py", "--loop"], "port": None, "flag": "PAPER_FAST3_ENABLED"},
    {"name": "spike_collector.py", "cmd": ["spike_collector.py", "--loop"], "log": "spike_collector.log",   # 29.09 сборщик всплесков (только журнал)
     "match": ["spike_collector.py", "--loop"], "port": None, "flag": "SPIKE_COLLECTOR_ENABLED"},  # 30.09 владелец: отключён
]
RUN_MATCH = ["run.py", "--loop"]
# Короткие подпроцессы прогона и бота, которые живут сами по себе (start_new_session) — их гасит только --stop
SHADOW = [["bot/fast_state.py"], ["fast_px.py"], ["screener/jobs/depth_tick.py"], ["screener/jobs/cq_scheduler.py"],
          ["bot/own_mm.py"], ["bot/fast_review.py"], ["bot/cg_shot.py"]]
_strikes: dict[str, int] = {}


def _secs(t: str) -> int:
    """etime macOS: [[дн-]чч:]мм:сс → секунды"""
    d, _, r = t.rpartition("-")
    a = [int(x) for x in r.split(":")]
    while len(a) < 3:
        a.insert(0, 0)
    return int(d or 0) * 86400 + a[0] * 3600 + a[1] * 60 + a[2]


def _ps() -> list[tuple[int, int, int, list[str]]]:
    """[(pid, ppid, возраст в секундах, слова команды)] всех настоящих python-процессов"""
    out = subprocess.run(["ps", "-eo", "pid=,ppid=,etime=,command="], capture_output=True, text=True).stdout
    res = []
    for ln in out.splitlines():
        p = ln.split(None, 3)
        if len(p) < 4:
            continue
        toks = p[3].split()
        if "python" not in toks[0].lower():
            continue
        try:
            res.append((int(p[0]), int(p[1]), _secs(p[2]), toks))
        except ValueError:
            continue
    return res


def _is(toks: list[str], match: list[str]) -> bool:
    """команда запущена этим скриптом: имя скрипта — среди первых слов после python, остальные признаки — где угодно"""
    head = [os.path.basename(t) for t in toks[1:4]]
    return os.path.basename(match[0]) in head and all(m in toks for m in match[1:])


def procs(match: list[str] | str, arg: str | None = None, table=None, strict: bool = False) -> list[tuple[int, int, int]]:
    """[(pid, ppid, возраст в секундах)] процессов с такими признаками (кроме себя)"""
    if isinstance(match, str):
        match = [match] + ([arg] if arg else [])
    me = os.getpid()
    found = [(pid, ppid, age) for pid, ppid, age, toks in (table if table is not None else _ps()) if pid != me and _is(toks, match)]
    mine = set(_ours([x[0] for x in found], strict=strict))                                 # копии из рабочих деревьев и чужих папок — не наши
    return [x for x in found if x[0] in mine]


def _cwds(pids: list[int]) -> dict[int, str]:
    """pid → рабочая папка (lsof); чего не узнали — того нет в ответе"""
    if not pids:
        return {}
    try:
        out = subprocess.run(["lsof", "-a", "-d", "cwd", "-Fpn", "-p", ",".join(str(p) for p in pids)], capture_output=True, text=True, timeout=15).stdout
    except (OSError, subprocess.TimeoutExpired):
        return {}
    res, cur = {}, None
    for ln in out.splitlines():
        if ln.startswith("p"):
            cur = int(ln[1:])
        elif ln.startswith("n") and cur is not None:
            res[cur] = ln[1:]
    return res


def _ours(pids: list[int], strict: bool = False) -> list[int]:
    """только процессы, чья рабочая папка — этот проект. lsof не ответил вовсе: сторожу (strict=False) — считать все своими, как было
    до 04.12 (иначе он решит, что ничего не запущено, и наплодит копий); гашению (strict=True) — ошибка, вслепую не гасим"""
    if not pids:
        return []
    cw = _cwds(pids)
    if not cw:
        if strict:
            raise RuntimeError("lsof не вернул рабочие папки процессов — не могу отличить свои процессы от чужих")
        return list(pids)
    base = os.path.realpath(BASE_DIR)
    return [p for p in pids if p in cw and os.path.realpath(cw[p]) == base]


def port_alive(port: int, timeout: float = 2.0) -> bool:
    s = socket.socket()
    s.settimeout(timeout)
    try:
        return s.connect_ex(("127.0.0.1", port)) == 0
    finally:
        s.close()


def _start(svc: dict) -> None:
    (BASE_DIR / "output").mkdir(exist_ok=True)
    fh = open(BASE_DIR / "output" / svc["log"], "a", encoding="utf-8")
    subprocess.Popen([sys.executable] + svc["cmd"], cwd=BASE_DIR, stdout=fh, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)


def _kill(pids: list[int], say) -> list[int]:
    """SIGTERM → ждать → SIGKILL оставшимся; → кто не умер"""
    for pid in pids:
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass
    end = time.time() + STOP_WAIT_S
    left = list(pids)
    while left and time.time() < end:
        time.sleep(0.3)
        alive = {x[0] for x in _ps()}
        left = [p for p in left if p in alive]
    for pid in left:
        say(f"pid {pid} не вышел за {STOP_WAIT_S} с — SIGKILL")
        try:
            os.kill(pid, signal.SIGKILL)
        except OSError:
            pass
    if left:
        time.sleep(0.5)
        alive = {x[0] for x in _ps()}
        left = [p for p in left if p in alive]
    return left


def _extras(svc: dict, table, act: bool, said: list[str]) -> None:
    pr = procs(svc["match"], table=table)
    if len(pr) < 2:
        return
    keep = min(pr, key=lambda x: x[2])                                                     # остаётся самая новая (свежий код)
    for pid, _ppid, age in pr:
        if pid == keep[0]:
            continue
        said.append(f"{svc['name']}: лишняя копия pid {pid} (возраст {age // 3600} ч) — " + ("гашу" if act else "погасил бы") + f"; остаётся {keep[0]}")
        if act:
            try:
                os.kill(pid, signal.SIGTERM)
            except OSError as e:
                said.append(f"  не вышло: {e}")


def check(act: bool = True, keep_child_of: int | None = None, log=print) -> list[str]:
    """Раз в минуту из прогона. → список сказанного/сделанного; act=False — ничего не трогать"""
    said: list[str] = []
    table = _ps()
    for svc in SERVICES:
        if not _flag(svc["flag"]):
            continue
        name = svc["name"]
        pr = procs(svc["match"], table=table)
        if not pr:
            _strikes.pop(name, None)
            said.append(f"{name}: нет — " + ("запуск" if act else "запустил бы"))
            if act:
                _start(svc)
            continue
        _extras(svc, table, act, said)
        if svc["port"]:                                                                    # процесс есть, а порт молчит — завис: после трёх проверок подряд гасим, следующая проверка поднимет
            if port_alive(svc["port"]):
                _strikes.pop(name, None)
            else:
                _strikes[name] = _strikes.get(name, 0) + 1
                said.append(f"{name}: порт {svc['port']} не отвечает ({_strikes[name]} из {PORT_STRIKES})")
                if _strikes[name] >= PORT_STRIKES:
                    _strikes.pop(name, None)
                    said.append(f"{name}: " + ("гашу зависший, поднимется следующей проверкой" if act else "погасил бы зависший"))
                    if act:
                        for pid, _ppid, _age in pr:
                            try:
                                os.kill(pid, signal.SIGKILL)
                            except OSError:
                                pass
    me_runs = procs(RUN_MATCH, table=table)
    if me_runs and act:
        said.append(f"run.py --loop: ещё копии ({', '.join(str(x[0]) for x in me_runs)}) — их гасит новый запуск прогона или run.py --stop")
    for s in said:
        log(f"→ Сторож: {s}")
    return said


def ensure(name: str, log=print) -> bool:
    """Одна служба: нет процесса — запустить. → True, если запускали"""
    svc = next(s for s in SERVICES if s["name"] == name)
    if not _flag(svc["flag"]) or procs(svc["match"]):
        return False
    _start(svc)
    log(f"→ Запуск: {name} запущен (лог output/{svc['log']})")
    return True


def _unpause(log) -> None:
    """прогон погашен посреди прохода по Binance — снять его паузу с быстрого бота (иначе бот стоит до 25 минут)"""
    f = BASE_DIR / "output" / "fast_pause.json"
    try:
        import json
        d = json.loads(f.read_text(encoding="utf-8"))
        if d.get("why") == "прогон по Binance" and float(d.get("until") or 0) > time.time():
            f.write_text(json.dumps({"until": time.time(), "why": "прогон остановлен"}, ensure_ascii=False), encoding="utf-8")
            log("пауза быстрого бота от погашенного прогона снята")
    except (OSError, ValueError):
        pass


def _detached(table) -> set[int]:
    """службы и короткие подпроцессы, живущие отдельно от прогона, — при смене прогона их не трогаем"""
    res: set[int] = set()
    for m in [s["match"] for s in SERVICES] + SHADOW:
        res |= {pid for pid, _pp, _a, toks in table if _is(toks, m)}
    return res


def takeover(log=print) -> None:
    """ПОВТОРНЫЙ ЗАПУСК: прежние копии run.py --loop из этой папки гасятся со своими шагами-подпроцессами — прогон один, с новым кодом.
    Быстрый бот, серверы и поток НЕ трогаются (они живут отдельно, сделки бота не рвём). Два запуска в одну секунду: гаснет старший."""
    table = _ps()
    me = os.getpid()
    my_age = next((age for pid, _pp, age, _t in table if pid == me), 0)
    keep = _ancestors()
    old = [pid for pid, _pp, age in procs(RUN_MATCH, table=table, strict=True)
           if pid not in keep and (age > my_age or (age == my_age and pid < me))]
    if not old:
        return
    kids = [k for k in _descendants(old, table, stop_at=_detached(table)) if k not in keep]
    log(f"→ Запуск: прежний прогон pid {', '.join(str(p) for p in old)}" + (f" и его шаги ({len(kids)})" if kids else "") + " — гашу, остаётся этот")
    left = _kill(old + kids, lambda s: log(f"→ Запуск: {s}"))
    _unpause(lambda s: log(f"→ Запуск: {s}"))
    if left:
        log(f"→ Запуск: не удалось погасить {left} — погаси вручную (kill -9)")


def startup(log=print) -> None:
    """ЗАПУСК ПО ПОРЯДКУ С ОЖИДАНИЕМ: по списку SERVICES — нет процесса: запуск; у серверов ждём ответа порта; лишние копии гасятся"""
    for svc in SERVICES:
        if not _flag(svc["flag"]):
            log(f"→ Запуск: {svc['name']} — выключен флагом {svc['flag']}, не трогаю")
            continue
        name = svc["name"]
        said: list[str] = []
        _extras(svc, _ps(), True, said)
        for s in said:
            log(f"→ Запуск: {s}")
        pr = procs(svc["match"])
        if pr:
            how = f"уже работает (pid {min(pr, key=lambda x: x[2])[0]})"
        else:
            _start(svc)
            how = f"запущен (лог output/{svc['log']})"
        if svc["port"]:
            end = time.time() + PORT_WAIT_S
            ok = port_alive(svc["port"], 1.0)
            while not ok and time.time() < end:
                time.sleep(0.5)
                ok = port_alive(svc["port"], 1.0)
            how += f", порт {svc['port']} " + ("отвечает" if ok else f"НЕ ответил за {PORT_WAIT_S} с — сторож перезапустит")
        else:
            time.sleep(1.0)
            if not procs(svc["match"]):
                how += " — и сразу вышел, смотри лог; сторож поднимет снова"
        log(f"→ Запуск: {name} — {how}")


def _ancestors(table=None) -> set[int]:
    """я и мои родители (любые, не только python) — их не гасим никогда"""
    out = subprocess.run(["ps", "-eo", "pid=,ppid="], capture_output=True, text=True).stdout
    par = {}
    for ln in out.splitlines():
        p = ln.split()
        if len(p) == 2:
            par[int(p[0])] = int(p[1])
    res, cur = set(), os.getpid()
    while cur and cur not in res:
        res.add(cur)
        cur = par.get(cur, 0)
    return res


def _descendants(pids: list[int], table, stop_at: set[int] | None = None) -> list[int]:
    kids: dict[int, list[int]] = {}
    for pid, ppid, _a, _t in table:
        kids.setdefault(ppid, []).append(pid)
    res, todo = [], list(pids)
    while todo:
        for k in kids.get(todo.pop(), []):
            if k not in res and k not in pids and not (stop_at and k in stop_at):
                res.append(k)
                todo.append(k)
    return res


def stop_all(log=print, act: bool = True) -> int:
    """run.py --stop: погасить всё, что запускает прогон. Порядок: сначала прогон (иначе его сторож поднимет остальное заново), потом быстрый
    бот (он сам поднимает свой сервер и сборку страницы), потом серверы, поток и короткие подпроцессы. → сколько осталось живых"""
    keep = _ancestors()
    total, alive_left, would = 0, [], set()
    try:
        _ours([os.getpid()], strict=True)
    except RuntimeError as e:
        log(f"→ Стоп: {e}. Ничего не погашено.")
        return 1

    def _round(title: str, matches: list[list[str]], with_kids: bool = True) -> None:
        nonlocal total
        table = _ps()
        pids: list[int] = []
        for m in matches:
            pids += [x[0] for x in procs(m, table=table, strict=True)]
        pids = [p for p in sorted(set(pids)) if p not in keep]
        if not pids:
            log(f"→ Стоп: {title} — не запущено")
            return
        kids = [k for k in (_descendants(pids, table) if with_kids else []) if k not in keep]
        if not act:
            would.update(pids + kids)
            log(f"→ Стоп: {title} — погасил бы pid {', '.join(str(p) for p in pids)}" + (f" и подпроцессы ({len(kids)})" if kids else ""))
            return
        log(f"→ Стоп: {title} — гашу pid {', '.join(str(p) for p in pids)}" + (f" и подпроцессы ({len(kids)})" if kids else ""))
        total += len(pids) + len(kids)
        alive_left.extend(_kill(pids + kids, lambda s: log(f"→ Стоп: {s}")))

    _round("прогон run.py", [["run.py"]])
    if act:
        _unpause(lambda s: log(f"→ Стоп: {s}"))
    _round("быстрый бот fast_tier.py", [["fast_tier.py"]])
    for svc in SERVICES:
        if svc["name"] != "fast_tier.py":
            _round(svc["name"], [svc["match"] if svc["port"] else svc["match"][:1]])
    _round("подпроцессы (сборка страницы бота, цены, плиты, обход)", SHADOW)

    # что ещё из python живёт в папке проекта — показать, не трогая (чужие превью, стенды, ручные запуски)
    table = _ps()
    rest = [p for p in _ours([x[0] for x in table], strict=True) if p not in keep and p not in would]
    for pid, _ppid, age, toks in table:
        if pid in rest:
            log(f"→ Стоп: остался pid {pid} (возраст {age // 60} мин): {' '.join(toks[1:6])} — не из списка прогона, не трогаю")
    if not act:
        log(f"→ Стоп: погасил бы {len(would)}; посторонних в папке: {len(rest)}")
        return 0
    log(f"→ Стоп: погашено {total - len(alive_left)}" + (f", НЕ вышли: {alive_left}" if alive_left else "") + f"; посторонних в папке: {len(rest)}")
    return len(alive_left)


if __name__ == "__main__":
    for _s in SERVICES:
        print(_s["name"], procs(_s["match"]), ("порт отвечает" if port_alive(_s["port"]) else "порт молчит") if _s["port"] else "",
              "" if _flag(_s["flag"]) else "(выключен флагом)")
    print("run.py --loop:", procs(RUN_MATCH))
    for _m in SHADOW:
        print(_m[0], procs(_m))
    print(check(act=False, log=lambda s: None) or "всё на месте")
    print("что сделал бы run.py --stop:")
    stop_all(act=False)
