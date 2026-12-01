"""СТЕНД СВЕРКИ СТРАНИЦ (01.12, шаг 1 claude/research/MVC_PLAN.md).

Собирает все страницы из замороженного входа и сравнивает две сборки («до» и «после» шага выноса логики).
Код страниц не меняет; в корень проекта и в output/ не пишет; сеть закрыта.

    .venv/bin/python claude/research/render_golden.py --capture <dir>
    .venv/bin/python claude/research/render_golden.py --render <dir> --out <outA>
    .venv/bin/python claude/research/render_golden.py --compare <outA> <outB>
    .venv/bin/python claude/research/render_golden.py --shots <outA>

Вход (candidates, snapshot) кладёт run.py под RENDER_GOLDEN_DUMP=1 в output/render_golden_input.pkl.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

REAL_ROOT = Path(__file__).resolve().parents[2]

# Папки кода — те же, что кладёт в sys.path project_paths.DIRS. Стенд копирует их .py вместе с .py корня
# в песочницу каждой сборки: так project_paths.ROOT, core_config.BASE_DIR и относительные пути от cwd
# указывают на копию данных, и ни один модуль не видит настоящий корень.
CODE_DIRS = ["core", "screener", "screener/jobs", "screener/sources", "bot", "bot/bingx", "render", "tools"]

NO_INPUT_MESSAGE = "нет входа: перезапустите run.py с RENDER_GOLDEN_DUMP=1"
INPUT_PICKLE_NAME = "render_golden_input.pkl"

# ─────────────────────────────────────────────────────────────
# Захват
# ─────────────────────────────────────────────────────────────
# Файлы корня, которые сборки не читают и которые стенд не копирует: ключи бирж и рассылок.
SECRET_FILE_NAMES = {"bingx_config.json", "cryptoquant_config.json", "telegram_config.json", "email_config.json",
                     "telegram_subscribers.json"}
DATA_SUFFIXES = {".json", ".jsonl", ".md", ".txt", ".csv", ".log"}
CONFIG_FILE_NAMES = ["config.json", "favorites.json"]

# Файл output/ крупнее порога: .jsonl/.log — хвост TAIL_BYTES с начала строки; .json — целиком, только если
# его читает сборка (иначе пропуск — стенд сам покажет, если пропущенный файл понадобился, см. capture_gaps).
BIG_FILE_BYTES = 30_000_000
TAIL_BYTES = 200_000_000
BIG_JSON_READ_BY_RENDER = {"entries_score.json"}

# Папки данных целиком: рисунки потока (render_podium перебирает output/flow/*.svg), архив пульса (stars_new).
WHOLE_DATA_DIRS = ["output/flow", "pulse_archive", "fast_site"]


def _copy_tail(source_path: Path, target_path: Path, tail_bytes: int) -> None:
    with open(source_path, "rb") as source_file:
        source_file.seek(max(0, source_path.stat().st_size - tail_bytes))
        tail_data = source_file.read()
    if source_path.stat().st_size > tail_bytes:
        tail_data = tail_data[tail_data.index(b"\n") + 1:]
    target_path.write_bytes(tail_data)


def _queue_tail_symbols(queue_log_copy_path: Path) -> set[str]:
    queue_symbols = set()
    with open(queue_log_copy_path, encoding="utf-8") as queue_log_file:
        for queue_log_line in queue_log_file:
            queue_row = json.loads(queue_log_line)
            queue_symbol = str(queue_row.get("sym") or "")
            if queue_symbol and not queue_symbol.startswith("_"):
                queue_symbols.add(queue_symbol)
    return queue_symbols


def _json_keys(json_path: Path) -> set[str]:
    if not json_path.exists():
        return set()
    json_value = json.loads(json_path.read_text(encoding="utf-8"))
    return {str(json_key) for json_key in json_value} if isinstance(json_value, dict) else set()


def _coin_base(symbol: str) -> str:
    symbol_upper = symbol.upper()
    return (symbol_upper[:-4] if symbol_upper.endswith("USDT") else symbol_upper).lower()


def _input_coins(data_dir: Path, input_candidates: list | None) -> list[str]:
    """Монеты входа: кандидаты прогона, хвост очереди, лидеры, памп-лидеры, near_move, книга, недельная очередь."""
    input_symbols = {"BTCUSDT", "ETHUSDT"}
    if input_candidates is not None:
        input_symbols |= {candidate.symbol for candidate in input_candidates}
    input_symbols |= _queue_tail_symbols(data_dir / "output" / "queue_log.jsonl")
    for keyed_file_name in ("leaders.json", "pump_leaders.json", "book.json"):
        input_symbols |= {json_key for json_key in _json_keys(data_dir / "output" / keyed_file_name)
                          if not json_key.startswith("_")}
    near_move = json.loads((data_dir / "output" / "near_move.json").read_text(encoding="utf-8"))
    input_symbols |= {str(first_symbol) for first_symbol in near_move.get("first") or []}
    input_symbols |= {str(queue_item if isinstance(queue_item, str) else queue_item.get("sym"))
                      for queue_item in near_move.get("queue") or []}
    input_symbols |= {str(coin_key) for coin_key in (near_move.get("coins") or {})}
    queue_week_path = data_dir / "output" / "queue_week_tg.json"
    if queue_week_path.exists():
        input_symbols |= set((json.loads(queue_week_path.read_text(encoding="utf-8")).get("coins") or {}))
    return sorted({_coin_base(input_symbol) for input_symbol in input_symbols if input_symbol and input_symbol != "None"})


def _net_stub(data_dir: Path) -> dict:
    """Ответы сети для сборки — из последних строк уже записанных журналов, не из живого запроса.

    get_btc_context: цена и изменения биткоина из последней строки output/market_bg.jsonl (срез «btc»);
    ряда для спарклайна в журнале нет — поля spark нет, как при пустом ответе биржи.
    get_btc_dominance: доля BTC из последней строки output/market_cap.jsonl (dom.btc).
    """
    with open(data_dir / "output" / "market_bg.jsonl", encoding="utf-8") as market_bg_file:
        market_bg_last = json.loads(market_bg_file.readlines()[-1])
    with open(data_dir / "output" / "market_cap.jsonl", encoding="utf-8") as market_cap_file:
        market_cap_last = json.loads(market_cap_file.readlines()[-1])
    btc_slice = market_bg_last["btc"]
    return {"get_btc_context": {"price": btc_slice["px"], "ch_24h": btc_slice["day_pct"], "ch_7d": btc_slice["week_pct"]},
            "get_btc_dominance": market_cap_last["dom"]["btc"],
            "_from": {"market_bg.at": market_bg_last["at"], "market_cap.at": market_cap_last["at"]}}


def capture(capture_dir: Path) -> None:
    import pickle

    data_dir = capture_dir / "data"
    if data_dir.exists():
        raise SystemExit(f"захват уже есть: {data_dir} — возьмите новую папку")
    (data_dir / "output").mkdir(parents=True)
    (data_dir / "config").mkdir()
    (data_dir / "cq_v2" / "intraday").mkdir(parents=True)
    tailed_files = {}

    for root_file_path in sorted(REAL_ROOT.iterdir()):
        if root_file_path.is_file() and root_file_path.suffix in DATA_SUFFIXES and root_file_path.name not in SECRET_FILE_NAMES:
            shutil.copy2(root_file_path, data_dir / root_file_path.name)
    for config_file_name in CONFIG_FILE_NAMES:
        shutil.copy2(REAL_ROOT / "config" / config_file_name, data_dir / "config" / config_file_name)

    skipped_big_files = []
    for output_file_path in sorted((REAL_ROOT / "output").iterdir()):
        if not output_file_path.is_file() or output_file_path.suffix not in DATA_SUFFIXES:
            continue
        output_file_size = output_file_path.stat().st_size
        target_path = data_dir / "output" / output_file_path.name
        if output_file_size <= BIG_FILE_BYTES:
            shutil.copy2(output_file_path, target_path)
        elif output_file_path.suffix in (".jsonl", ".log"):
            _copy_tail(output_file_path, target_path, TAIL_BYTES)
            tailed_files[f"output/{output_file_path.name}"] = {"size": output_file_size, "tail_bytes": target_path.stat().st_size}
        elif output_file_path.name in BIG_JSON_READ_BY_RENDER:
            shutil.copy2(output_file_path, target_path)
        else:
            skipped_big_files.append(f"output/{output_file_path.name}")

    for whole_data_dir in WHOLE_DATA_DIRS:
        shutil.copytree(REAL_ROOT / whole_data_dir, data_dir / whole_data_dir,
                        ignore=shutil.ignore_patterns("*.html", "__pycache__"))

    input_pickle_path = REAL_ROOT / "output" / INPUT_PICKLE_NAME
    input_candidates = None
    frozen_iso = json.loads((REAL_ROOT / "output" / "latest.json").read_text(encoding="utf-8"))["timestamp"]
    if input_pickle_path.exists():
        shutil.copy2(input_pickle_path, capture_dir / INPUT_PICKLE_NAME)
        with open(capture_dir / INPUT_PICKLE_NAME, "rb") as input_pickle_file:
            input_candidates, input_snapshot = pickle.load(input_pickle_file)
        frozen_iso = input_snapshot.timestamp

    input_coins = _input_coins(data_dir, input_candidates)
    for input_coin in input_coins:
        for coin_source_path, coin_target_path in (
                (REAL_ROOT / "cq_v2" / f"{input_coin}.json", data_dir / "cq_v2" / f"{input_coin}.json"),
                (REAL_ROOT / "cq_v2" / "intraday" / f"{input_coin}.jsonl", data_dir / "cq_v2" / "intraday" / f"{input_coin}.jsonl")):
            if coin_source_path.exists():
                shutil.copy2(coin_source_path, coin_target_path)
    shutil.copy2(REAL_ROOT / "cq_v2" / "_summary.json", data_dir / "cq_v2" / "_summary.json")

    # Рисунки потока: три монеты входа с архивом cq_v2/<монета>.json, по алфавиту — один и тот же выбор для «до» и «после».
    flow_coins = [input_coin for input_coin in input_coins if (data_dir / "cq_v2" / f"{input_coin}.json").exists()][:3]

    (capture_dir / "net.json").write_text(json.dumps(_net_stub(data_dir), ensure_ascii=False, indent=1), encoding="utf-8")
    manifest = {"frozen_at": frozen_iso, "input_pickle": input_pickle_path.exists(), "flow_coins": flow_coins,
                "input_coins": input_coins, "tailed": tailed_files, "skipped_big": skipped_big_files}
    (capture_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"захват: {data_dir}")
    print(f"  время сборки (заморожено): {frozen_iso}")
    print(f"  монет входа: {len(input_coins)}; поток: {', '.join(flow_coins)}")
    print(f"  хвосты: {', '.join(tailed_files)}")
    print(f"  крупные .json не скопированы: {', '.join(skipped_big_files)}")
    if not manifest["input_pickle"]:
        print(f"  {NO_INPUT_MESSAGE} (соберутся только intro, accuracy, journal, book, flow)")


# ─────────────────────────────────────────────────────────────
# Сборка: родитель готовит песочницу и запускает ребёнка
# ─────────────────────────────────────────────────────────────
def _copy_code(sandbox_root: Path) -> set[str]:
    code_relative_paths = set()
    code_source_paths = [code_path for code_path in REAL_ROOT.glob("*.py")]
    for code_dir in CODE_DIRS:
        code_source_paths += list((REAL_ROOT / code_dir).glob("*.py"))
    for code_source_path in code_source_paths:
        code_relative_path = code_source_path.relative_to(REAL_ROOT)
        (sandbox_root / code_relative_path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(code_source_path, sandbox_root / code_relative_path)
        code_relative_paths.add(code_relative_path.as_posix())
    return code_relative_paths


def _collect_writes(capture_data_dir: Path, sandbox_root: Path, code_relative_paths: set[str], writes_dir: Path) -> list[str]:
    """Что сборка записала: новые и изменённые файлы песочницы против захвата.

    Файл, к которому только дописали в конец (журналы .jsonl), кладётся одним дописанным куском — <имя>.appended.
    Удалённые файлы — списком в writes/_deleted.txt.
    """
    written_relative_paths = []
    sandbox_relative_paths = set()
    for sandbox_file_path in sorted(sandbox_root.rglob("*")):
        if not sandbox_file_path.is_file():
            continue
        sandbox_relative_path = sandbox_file_path.relative_to(sandbox_root).as_posix()
        sandbox_relative_paths.add(sandbox_relative_path)
        if sandbox_relative_path in code_relative_paths:
            continue
        captured_file_path = capture_data_dir / sandbox_relative_path
        sandbox_bytes = sandbox_file_path.read_bytes()
        if captured_file_path.exists():
            captured_bytes = captured_file_path.read_bytes()
            if captured_bytes == sandbox_bytes:
                continue
            if sandbox_bytes.startswith(captured_bytes):
                target_path = writes_dir / (sandbox_relative_path + ".appended")
                sandbox_bytes = sandbox_bytes[len(captured_bytes):]
            else:
                target_path = writes_dir / sandbox_relative_path
        else:
            target_path = writes_dir / sandbox_relative_path
        target_path.parent.mkdir(parents=True, exist_ok=True)
        target_path.write_bytes(sandbox_bytes)
        written_relative_paths.append(target_path.relative_to(writes_dir).as_posix())
    deleted_relative_paths = sorted(captured_path.relative_to(capture_data_dir).as_posix()
                                    for captured_path in capture_data_dir.rglob("*")
                                    if captured_path.is_file()
                                    and captured_path.relative_to(capture_data_dir).as_posix() not in sandbox_relative_paths)
    if deleted_relative_paths:
        writes_dir.mkdir(parents=True, exist_ok=True)
        (writes_dir / "_deleted.txt").write_text("\n".join(deleted_relative_paths) + "\n", encoding="utf-8")
    return written_relative_paths


def render(capture_dir: Path, out_dir: Path) -> int:
    capture_dir = capture_dir.resolve()
    out_dir = out_dir.resolve()
    if out_dir.exists():
        raise SystemExit(f"папка сборки уже есть: {out_dir} — возьмите новую")
    sandbox_root = out_dir / "root"
    # Копия данных клоном APFS (cp -c): мгновенно и без общей памяти с захватом — запись в песочнице
    # (дописывание журнала, перезапись stars.json) захват не меняет, а второй прогон начинает с того же.
    out_dir.mkdir(parents=True)
    subprocess.run(["cp", "-cR", str(capture_dir / "data"), str(sandbox_root)], check=True)
    code_relative_paths = _copy_code(sandbox_root)
    # Ребёнок: PYTHONHASHSEED=0 — порядок множеств строк одинаков между прогонами; TZ=UTC — местное время
    # (datetime.now() без пояса, time.localtime) не зависит от машины; байткод не пишется в песочницу.
    child_env = dict(os.environ, PYTHONHASHSEED="0", TZ="UTC", PYTHONDONTWRITEBYTECODE="1")
    child_process = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--_child",
                                    str(capture_dir), str(out_dir)],
                                   cwd=sandbox_root, env=child_env)
    written_relative_paths = _collect_writes(capture_dir / "data", sandbox_root, code_relative_paths, out_dir / "writes")
    shutil.rmtree(sandbox_root)
    print(f"записи сборки: {len(written_relative_paths)} → {out_dir / 'writes'}")
    for written_relative_path in written_relative_paths:
        print(f"  {written_relative_path}")
    capture_gaps_path = out_dir / "capture_gaps.txt"
    if capture_gaps_path.exists():
        print(f"ВНИМАНИЕ: сборка искала файлы, которых нет в захвате, а в проекте они есть — {capture_gaps_path}")
    return child_process.returncode


# ─────────────────────────────────────────────────────────────
# Сборка: ребёнок (cwd = песочница)
# ─────────────────────────────────────────────────────────────
def _child(capture_dir: Path, out_dir: Path) -> int:
    import builtins
    import datetime as datetime_module
    import pickle
    import random
    import runpy
    import socket
    import time
    import traceback

    sandbox_root = Path.cwd().resolve()
    sandbox_root_text = str(sandbox_root) + os.sep
    out_dir_text = str(out_dir) + os.sep
    real_root_text = str(REAL_ROOT) + os.sep
    manifest = json.loads((capture_dir / "manifest.json").read_text(encoding="utf-8"))
    net_stub = json.loads((capture_dir / "net.json").read_text(encoding="utf-8"))
    frozen_timestamp = datetime_module.datetime.fromisoformat(manifest["frozen_at"].replace("Z", "+00:00")).timestamp()

    # ── sys.path: только песочница. Настоящий корень и его папки (project_paths.pth в venv, папка стенда)
    # убираются, чтобы ни один модуль не импортировался из рабочего дерева. Пакеты venv (.venv внутри корня) остаются.
    venv_root_text = str(REAL_ROOT / ".venv") + os.sep
    sys.path[:] = [sys_path_entry for sys_path_entry in sys.path
                   if not (os.path.realpath(sys_path_entry or os.getcwd()) + os.sep).startswith(real_root_text)
                   or (os.path.realpath(sys_path_entry) + os.sep).startswith(venv_root_text)]
    sys.path[0:0] = [str(sandbox_root)] + [str(sandbox_root / code_dir) for code_dir in CODE_DIRS]
    sys.dont_write_bytecode = True

    # ── Время заморожено на моменте снимка (snapshot.timestamp; без входа — timestamp output/latest.json).
    # Подмена до импорта модулей проекта: `from time import time` и `from datetime import datetime` берут подменённое.
    real_gmtime, real_localtime, real_strftime, real_ctime = time.gmtime, time.localtime, time.strftime, time.ctime
    time.time = lambda: frozen_timestamp
    time.time_ns = lambda: int(frozen_timestamp * 1_000_000_000)
    time.gmtime = lambda seconds=None: real_gmtime(frozen_timestamp if seconds is None else seconds)
    time.localtime = lambda seconds=None: real_localtime(frozen_timestamp if seconds is None else seconds)
    time.ctime = lambda seconds=None: real_ctime(frozen_timestamp if seconds is None else seconds)
    time.strftime = lambda time_format, time_tuple=None: real_strftime(
        time_format, real_localtime(frozen_timestamp) if time_tuple is None else time_tuple)
    real_datetime_class, real_date_class = datetime_module.datetime, datetime_module.date

    class FrozenDateTime(real_datetime_class):
        @classmethod
        def now(cls, tz=None):
            return cls.fromtimestamp(frozen_timestamp, tz)

        @classmethod
        def utcnow(cls):
            return cls.fromtimestamp(frozen_timestamp, datetime_module.timezone.utc).replace(tzinfo=None)

        @classmethod
        def today(cls):
            return cls.fromtimestamp(frozen_timestamp)

    class FrozenDate(real_date_class):
        @classmethod
        def today(cls):
            return cls.fromtimestamp(frozen_timestamp)

    datetime_module.datetime = FrozenDateTime
    datetime_module.date = FrozenDate

    random.seed(0)

    # ── Сеть закрыта на уровне сокета: любой запрос мимо подмен ниже падает, а не уходит наружу.
    def refuse_network(*_arguments, **_keyword_arguments):
        raise OSError("стенд: сеть запрещена")

    socket.socket.connect = refuse_network
    socket.socket.connect_ex = refuse_network
    socket.create_connection = refuse_network
    socket.getaddrinfo = refuse_network

    # ── Подпроцессы (say, afconvert, git) — ничего не запускается, код возврата 0, вывода нет.
    def no_op_run(process_arguments, *_arguments, **keyword_arguments):
        empty_output = "" if keyword_arguments.get("text") or keyword_arguments.get("encoding") else b""
        return subprocess.CompletedProcess(process_arguments, 0, empty_output, empty_output)

    def refuse_popen(*_arguments, **_keyword_arguments):
        raise OSError("стенд: подпроцессы запрещены")

    subprocess.run = no_op_run
    subprocess.call = lambda *_arguments, **_keyword_arguments: 0
    subprocess.check_call = lambda *_arguments, **_keyword_arguments: 0
    subprocess.check_output = lambda *_arguments, **keyword_arguments: (
        "" if keyword_arguments.get("text") or keyword_arguments.get("encoding") else b"")
    subprocess.Popen = refuse_popen
    os.system = lambda _command: 0

    # ── Аудит файлов. Запись вне песочницы и папки сборки — PermissionError (в журнал blocked_writes);
    # чтения песочницы — в reads.txt; чтение настоящего корня — в outside_reads.txt (утечка мимо песочницы);
    # открытия и проверки отсутствующих путей песочницы — в missing.txt (по нему родитель ищет дыры захвата).
    audit_state = {"active": True}
    sandbox_reads, outside_reads, missing_paths, blocked_writes = set(), set(), set(), []
    write_open_flags = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC

    def absolute_path_text(path_value) -> str | None:
        if isinstance(path_value, int):
            return None
        if isinstance(path_value, bytes):
            path_value = path_value.decode(errors="replace")
        return os.path.abspath(os.fspath(path_value))

    def write_allowed(path_text: str) -> bool:
        return path_text.startswith(sandbox_root_text) or path_text.startswith(out_dir_text)

    def audit_hook(event_name, event_arguments):
        if not audit_state["active"]:
            return
        if event_name == "open":
            path_text = absolute_path_text(event_arguments[0])
            if path_text is None:
                return
            open_mode, open_flags = event_arguments[1], event_arguments[2]
            is_write = (any(mode_char in open_mode for mode_char in "wax+") if isinstance(open_mode, str)
                        else bool((open_flags or 0) & write_open_flags))
            if is_write:
                if not write_allowed(path_text):
                    blocked_writes.append(path_text)
                    raise PermissionError(f"стенд: запись вне песочницы запрещена: {path_text}")
                return
            if path_text.startswith(sandbox_root_text):
                relative_path_text = path_text[len(sandbox_root_text):]
                if os.path.exists(path_text):
                    sandbox_reads.add(relative_path_text)
                elif "__pycache__" not in relative_path_text:
                    missing_paths.add(relative_path_text)
            elif path_text.startswith(real_root_text) and not path_text.startswith(venv_root_text):
                outside_reads.add(path_text)
        elif event_name in ("os.rename", "os.remove", "os.rmdir", "os.mkdir", "os.truncate", "os.link", "os.symlink"):
            for path_value in event_arguments[:2]:
                if isinstance(path_value, (str, bytes, os.PathLike)):
                    path_text = absolute_path_text(path_value)
                    if not write_allowed(path_text):
                        blocked_writes.append(path_text)
                        raise PermissionError(f"стенд: {event_name} вне песочницы запрещён: {path_text}")

    sys.addaudithook(audit_hook)

    real_stat = os.stat

    def recording_stat(path_value, *arguments, **keyword_arguments):
        try:
            return real_stat(path_value, *arguments, **keyword_arguments)
        except FileNotFoundError:
            path_text = absolute_path_text(path_value)
            if audit_state["active"] and path_text is not None and path_text.startswith(sandbox_root_text) \
                    and "__pycache__" not in path_text:
                missing_paths.add(path_text[len(sandbox_root_text):])
            raise

    os.stat = recording_stat

    # ── Подмены сети в модулях проекта: get_json → None (как сбой запроса, без ретраев и пауз),
    # get_klines → исключение (карточка берёт архив), get_btc_* → значения захвата (net.json).
    import project_paths  # noqa: F401
    import core_http
    import core_binance

    def stub_get_json(*_arguments, **_keyword_arguments):
        return None

    def stub_get_klines(*_arguments, **_keyword_arguments):
        raise ConnectionError("стенд: свечей с биржи нет")

    def stub_get_btc_context():
        return dict(net_stub["get_btc_context"])

    def stub_get_btc_dominance():
        return net_stub["get_btc_dominance"]

    network_stubs = {"get_json": stub_get_json, "get_klines": stub_get_klines,
                     "get_btc_context": stub_get_btc_context, "get_btc_dominance": stub_get_btc_dominance}
    real_network_functions = {id(core_http.get_json): stub_get_json, id(core_binance.get_klines): stub_get_klines,
                              id(core_binance.get_btc_context): stub_get_btc_context,
                              id(core_binance.get_btc_dominance): stub_get_btc_dominance}
    core_http.get_json = stub_get_json
    for stub_name in ("get_json", "get_klines", "get_btc_context", "get_btc_dominance"):
        setattr(core_binance, stub_name, network_stubs[stub_name])

    # Модули, которые взяли эти функции через `from … import` при своём импорте: импортировать всё, что зовут
    # сборки, и заменить в их пространствах имён оригиналы на подмены (ленивые импорты внутри функций берут
    # уже подменённый атрибут core_binance).
    for render_module_name in ("render_page", "render_intro", "render_accuracy", "render_book", "fast_state",
                               "render_orbit", "render_dashboard", "render_coin", "lab_junctions", "lab_pick_top"):
        __import__(render_module_name)
    for loaded_module in list(sys.modules.values()):
        loaded_module_file = getattr(loaded_module, "__file__", None) or ""
        if not loaded_module_file.startswith(sandbox_root_text):
            continue
        for attribute_name, attribute_value in list(vars(loaded_module).items()):
            if id(attribute_value) in real_network_functions:
                setattr(loaded_module, attribute_name, real_network_functions[id(attribute_value)])

    pages_dir = out_dir / "pages"
    pages_dir.mkdir(parents=True)
    part_results = {}

    def run_part(part_name, part_function):
        try:
            part_function()
            part_results[part_name] = "ok"
        except BaseException as part_error:  # noqa: BLE001 — сбой части пишется в parts.json и сверяется как результат
            part_results[part_name] = f"{type(part_error).__name__}: {part_error}"
            (out_dir / "errors").mkdir(exist_ok=True)
            (out_dir / "errors" / f"{part_name}.txt").write_text(traceback.format_exc(), encoding="utf-8")

    def write_page(page_name, page_html):
        (pages_dir / page_name).write_text(page_html, encoding="utf-8")

    input_pickle_path = capture_dir / INPUT_PICKLE_NAME
    if input_pickle_path.exists():
        def build_main_pages():
            from render_page import build_pages
            with open(input_pickle_path, "rb") as input_pickle_file:
                input_candidates, input_snapshot = pickle.load(input_pickle_file)
            for page_name, page_html in build_pages(input_candidates, input_snapshot).items():
                write_page(page_name, page_html)
        run_part("build_pages", build_main_pages)
    else:
        part_results["build_pages"] = NO_INPUT_MESSAGE
        print(NO_INPUT_MESSAGE, file=sys.stderr)

    def build_intro():
        from render_intro import render_intro
        write_page("intro.html", render_intro())

    def build_accuracy():
        from render_accuracy import render_accuracy
        write_page("accuracy.html", render_accuracy())

    def run_script(script_relative_path, script_arguments):
        saved_argv = sys.argv
        sys.argv = [str(sandbox_root / script_relative_path)] + script_arguments
        try:
            runpy.run_path(str(sandbox_root / script_relative_path), run_name="__main__")
        except SystemExit as script_exit:
            if script_exit.code not in (None, 0):
                raise
        finally:
            sys.argv = saved_argv

    def build_journal():
        # Как run.render_report: render/render_journal.py --out <каталог отчёта>/journal.html
        run_script("render/render_journal.py", ["--out", str(sandbox_root / "journal.html")])
        write_page("journal.html", (sandbox_root / "journal.html").read_text(encoding="utf-8"))

    def build_book():
        # Как fast_state: render_book.render_book() → book.html
        import render_book
        write_page("book.html", render_book.render_book())

    run_part("intro", build_intro)
    run_part("accuracy", build_accuracy)
    run_part("journal", build_journal)
    run_part("book", build_book)

    # Поток: как run.py — make_flow.py --coin <монета> --archive cq_v2 --svg-out output/flow/<монета>.svg;
    # первая монета ещё и страницей flow.html.
    for flow_coin_index, flow_coin in enumerate(manifest["flow_coins"]):
        flow_arguments = ["--coin", flow_coin, "--archive", str(sandbox_root / "cq_v2"),
                          "--svg-out", str(sandbox_root / "output" / "flow" / f"{flow_coin}.svg")]
        if flow_coin_index == 0:
            flow_arguments += ["--page-out", str(sandbox_root / "flow.html")]

        def build_flow(flow_arguments=flow_arguments, flow_coin_index=flow_coin_index):
            run_script("render/make_flow.py", flow_arguments)
            if flow_coin_index == 0:
                write_page("flow.html", (sandbox_root / "flow.html").read_text(encoding="utf-8"))
        run_part(f"flow_{flow_coin}", build_flow)

    audit_state["active"] = False
    (out_dir / "parts.json").write_text(json.dumps(part_results, ensure_ascii=False, indent=1), encoding="utf-8")
    (out_dir / "reads.txt").write_text("\n".join(sorted(sandbox_reads)) + "\n", encoding="utf-8")
    (out_dir / "missing.txt").write_text("\n".join(sorted(missing_paths)) + "\n", encoding="utf-8")
    capture_gap_paths = sorted(missing_path for missing_path in missing_paths
                               if not missing_path.startswith(("__pycache__", "render/", "core/", "screener/", "bot/", "tools/"))
                               and (REAL_ROOT / missing_path).exists())
    if capture_gap_paths:
        (out_dir / "capture_gaps.txt").write_text("\n".join(capture_gap_paths) + "\n", encoding="utf-8")
    if outside_reads:
        (out_dir / "outside_reads.txt").write_text("\n".join(sorted(outside_reads)) + "\n", encoding="utf-8")
    if blocked_writes:
        (out_dir / "blocked_writes.txt").write_text("\n".join(blocked_writes) + "\n", encoding="utf-8")
    for part_name, part_result in part_results.items():
        print(f"  {part_name}: {part_result}")
    return 0 if all(part_result in ("ok", NO_INPUT_MESSAGE) for part_result in part_results.values()) else 1


# ─────────────────────────────────────────────────────────────
# Сравнение
# ─────────────────────────────────────────────────────────────
# Поля времени, которые сравнение не смотрит (по плану: ts, at, sources.*). Время в стенде заморожено,
# поэтому маска нужна только для полей, которые пишутся не от часов процесса.
MASKED_TIME_KEYS = {"ts", "at"}
MASKED_SUBTREE_KEYS = {"sources"}
MASK_VALUE = "<маска времени>"

JSON_SCRIPT_PATTERN = re.compile(r'<script\b[^>]*type="application/json"[^>]*>(.*?)</script>', re.S)
# JSON в присваиваниях внутри <script>: const D=… (accuracy), const BOOK=… (book), window.__DATA… нет.
JSON_ASSIGNMENT_PATTERN = re.compile(r"\bconst (D|BOOK)=(?=[\[{])")
MAX_REPORTED_DIFFERENCES = 10


def _mask_time(json_value):
    if isinstance(json_value, dict):
        return {json_key: (MASK_VALUE if json_key in MASKED_TIME_KEYS or json_key in MASKED_SUBTREE_KEYS
                           else _mask_time(json_item)) for json_key, json_item in json_value.items()}
    if isinstance(json_value, list):
        return [_mask_time(json_item) for json_item in json_value]
    return json_value


def _split_html(html_text: str) -> tuple[str, list]:
    """HTML → (текст с метками на месте JSON-блоков, список разобранных JSON-блоков)."""
    json_blocks = []
    json_spans = []
    for json_script_match in JSON_SCRIPT_PATTERN.finditer(html_text):
        json_spans.append((json_script_match.start(1), json_script_match.end(1)))
    json_decoder = json.JSONDecoder()
    for json_assignment_match in JSON_ASSIGNMENT_PATTERN.finditer(html_text):
        _json_value, json_end = json_decoder.raw_decode(html_text, json_assignment_match.end())
        json_spans.append((json_assignment_match.end(), json_end))
    html_parts = []
    last_end = 0
    for json_start, json_end in sorted(json_spans):
        html_parts.append(html_text[last_end:json_start])
        html_parts.append(f"@@JSON{len(json_blocks)}@@")
        json_blocks.append(json.loads(html_text[json_start:json_end]))
        last_end = json_end
    html_parts.append(html_text[last_end:])
    return "".join(html_parts), json_blocks


def _first_object_difference(left_value, right_value, object_path: str) -> str | None:
    if type(left_value) is not type(right_value):
        return f"{object_path}: тип {type(left_value).__name__} ≠ {type(right_value).__name__}"
    if isinstance(left_value, dict):
        if list(left_value) != list(right_value):
            only_left = [json_key for json_key in left_value if json_key not in right_value]
            only_right = [json_key for json_key in right_value if json_key not in left_value]
            return (f"{object_path}: ключи различаются (только в A: {only_left[:10]}, только в B: {only_right[:10]}"
                    + (", порядок ключей" if not only_left and not only_right else "") + ")")
        for json_key in left_value:
            key_difference = _first_object_difference(left_value[json_key], right_value[json_key], f"{object_path}.{json_key}")
            if key_difference:
                return key_difference
        return None
    if isinstance(left_value, list):
        if len(left_value) != len(right_value):
            return f"{object_path}: длина {len(left_value)} ≠ {len(right_value)}"
        for item_index, (left_item, right_item) in enumerate(zip(left_value, right_value)):
            item_difference = _first_object_difference(left_item, right_item, f"{object_path}[{item_index}]")
            if item_difference:
                return item_difference
        return None
    if left_value != right_value:
        return f"{object_path}: {json.dumps(left_value, ensure_ascii=False)[:200]} ≠ {json.dumps(right_value, ensure_ascii=False)[:200]}"
    return None


def _text_difference(left_text: str, right_text: str) -> str | None:
    if left_text == right_text:
        return None
    difference_position = next((char_index for char_index, (left_char, right_char) in enumerate(zip(left_text, right_text))
                                if left_char != right_char), min(len(left_text), len(right_text)))
    fragment_start = max(0, difference_position - 200)
    return (f"символ {difference_position} (длина {len(left_text)} / {len(right_text)})\n"
            f"    A: …{left_text[fragment_start:difference_position + 200]!r}…\n"
            f"    B: …{right_text[fragment_start:difference_position + 200]!r}…")


def _compare_file(left_path: Path, right_path: Path) -> list[str]:
    if left_path.suffix == ".html" or left_path.name.endswith(".html.appended"):
        left_text, right_text = left_path.read_text(encoding="utf-8"), right_path.read_text(encoding="utf-8")
        left_html, left_blocks = _split_html(left_text)
        right_html, right_blocks = _split_html(right_text)
        file_differences = []
        html_difference = _text_difference(left_html, right_html)
        if html_difference:
            file_differences.append(f"HTML вне JSON: {html_difference}")
        if len(left_blocks) != len(right_blocks):
            file_differences.append(f"JSON-блоков {len(left_blocks)} ≠ {len(right_blocks)}")
        for block_index, (left_block, right_block) in enumerate(zip(left_blocks, right_blocks)):
            block_difference = _first_object_difference(_mask_time(left_block), _mask_time(right_block), f"JSON{block_index}")
            if block_difference:
                file_differences.append(block_difference)
        return file_differences
    if left_path.suffix == ".json":
        object_difference = _first_object_difference(_mask_time(json.loads(left_path.read_text(encoding="utf-8"))),
                                                     _mask_time(json.loads(right_path.read_text(encoding="utf-8"))), "$")
        return [object_difference] if object_difference else []
    if left_path.suffix == ".jsonl" or left_path.name.endswith(".jsonl.appended"):
        left_lines = left_path.read_text(encoding="utf-8").splitlines()
        right_lines = right_path.read_text(encoding="utf-8").splitlines()
        if len(left_lines) != len(right_lines):
            return [f"строк {len(left_lines)} ≠ {len(right_lines)}"]
        for line_index, (left_line, right_line) in enumerate(zip(left_lines, right_lines)):
            line_difference = _first_object_difference(_mask_time(json.loads(left_line)), _mask_time(json.loads(right_line)),
                                                        f"строка {line_index + 1}")
            if line_difference:
                return [line_difference]
        return []
    left_bytes, right_bytes = left_path.read_bytes(), right_path.read_bytes()
    if left_bytes == right_bytes:
        return []
    return [_text_difference(left_bytes.decode(errors="replace"), right_bytes.decode(errors="replace"))]


def compare(left_out_dir: Path, right_out_dir: Path) -> int:
    compared_relative_paths = set()
    for compared_subdir in ("pages", "writes"):
        for out_dir in (left_out_dir, right_out_dir):
            compared_relative_paths |= {compared_path.relative_to(out_dir).as_posix()
                                        for compared_path in (out_dir / compared_subdir).rglob("*") if compared_path.is_file()}
    compared_relative_paths.add("parts.json")
    differences = []
    for compared_relative_path in sorted(compared_relative_paths):
        left_path, right_path = left_out_dir / compared_relative_path, right_out_dir / compared_relative_path
        if not left_path.exists() or not right_path.exists():
            differences.append(f"{compared_relative_path}: есть только в {'B' if not left_path.exists() else 'A'}")
            continue
        differences += [f"{compared_relative_path}: {file_difference}" for file_difference in _compare_file(left_path, right_path)]
    if not differences:
        print(f"совпадает ({len(compared_relative_paths)} файлов)")
        return 0
    print(f"РАСХОЖДЕНИЙ: {len(differences)}")
    for difference in differences[:MAX_REPORTED_DIFFERENCES]:
        print(f"- {difference}")
    return 1


# ─────────────────────────────────────────────────────────────
# Скриншоты
# ─────────────────────────────────────────────────────────────
CHROME_PATH = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


def _coin_shot_symbols(coin_page_path: Path, capture_dir: Path) -> list[tuple[str, str]]:
    """Монеты для coin.html#<ТИКЕР>: первая очереди, одна из недельной очереди, одна без данных (нет истории и быстрого слоя)."""
    _coin_html, coin_blocks = _split_html(coin_page_path.read_text(encoding="utf-8"))
    coin_data = coin_blocks[0]
    star_tickers = [str(coin_star.get("t") or "").upper() for coin_star in coin_data["stars"]]
    shot_symbols = []
    queue_first_ticker = next((_coin_base(first_symbol).upper() for first_symbol in coin_data.get("firsts") or []
                               if _coin_base(first_symbol).upper() in star_tickers), star_tickers[0])
    shot_symbols.append(("first", queue_first_ticker))
    queue_week_path = capture_dir / "data" / "output" / "queue_week_tg.json"
    week_tickers = [_coin_base(week_symbol).upper() for week_symbol in
                    (json.loads(queue_week_path.read_text(encoding="utf-8")).get("coins") or {})] if queue_week_path.exists() else []
    week_ticker = next((week_ticker for week_ticker in week_tickers if week_ticker in star_tickers), None)
    if week_ticker:
        shot_symbols.append(("week", week_ticker))
    no_data_ticker = next((star_ticker for star_ticker in star_tickers
                           if not (coin_data.get("hist") or {}).get(star_ticker)
                           and not (coin_data.get("fast") or {}).get(star_ticker + "USDT")), None)
    if no_data_ticker:
        shot_symbols.append(("nodata", no_data_ticker))
    return shot_symbols


def shots(out_dir: Path, capture_dir: Path | None) -> int:
    out_dir = out_dir.resolve()
    shots_dir = out_dir / "shots"
    shots_dir.mkdir(exist_ok=True)
    chrome_profile_dir = out_dir / "chrome_profile"
    shot_targets = [(page_path.stem, page_path.as_uri()) for page_path in sorted((out_dir / "pages").glob("*.html"))]
    coin_page_path = out_dir / "pages" / "coin.html"
    if coin_page_path.exists():
        if capture_dir is None:
            raise SystemExit("для coin.html#<ТИКЕР> нужен --capture-dir (недельная очередь берётся из захвата)")
        for shot_kind, shot_ticker in _coin_shot_symbols(coin_page_path, capture_dir):
            shot_targets.append((f"coin_{shot_kind}_{shot_ticker}", f"{coin_page_path.as_uri()}#{shot_ticker}"))
    for shot_name, shot_url in shot_targets:
        shot_path = shots_dir / f"{shot_name}.png"
        # --host-resolver-rules: ни одно имя не разрешается — шрифты и прочее из сети не грузятся, сеть закрыта.
        subprocess.run([CHROME_PATH, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--window-size=1600,1000",
                        "--virtual-time-budget=4000", f"--user-data-dir={chrome_profile_dir}",
                        "--host-resolver-rules=MAP * ~NOTFOUND", f"--screenshot={shot_path}", shot_url],
                       check=True, capture_output=True)
        print(f"  {shot_path}")
    shutil.rmtree(chrome_profile_dir)
    return 0


def main() -> int:
    if len(sys.argv) == 4 and sys.argv[1] == "--_child":
        return _child(Path(sys.argv[2]), Path(sys.argv[3]))
    argument_parser = argparse.ArgumentParser(description="стенд сверки страниц (MVC_PLAN, шаг 1)")
    argument_parser.add_argument("--capture", type=Path, help="снять захват данных в папку")
    argument_parser.add_argument("--render", type=Path, help="папка захвата для сборки")
    argument_parser.add_argument("--out", type=Path, help="папка результата сборки (новая)")
    argument_parser.add_argument("--compare", type=Path, nargs=2, help="две папки сборки")
    argument_parser.add_argument("--shots", type=Path, help="папка сборки для скриншотов")
    argument_parser.add_argument("--capture-dir", type=Path, help="захват (для --shots: недельная очередь)")
    parsed_arguments = argument_parser.parse_args()
    if parsed_arguments.capture:
        capture(parsed_arguments.capture.resolve())
        return 0
    if parsed_arguments.render:
        if not parsed_arguments.out:
            argument_parser.error("--render требует --out")
        return render(parsed_arguments.render, parsed_arguments.out)
    if parsed_arguments.compare:
        return compare(*[compare_dir.resolve() for compare_dir in parsed_arguments.compare])
    if parsed_arguments.shots:
        return shots(parsed_arguments.shots, parsed_arguments.capture_dir.resolve() if parsed_arguments.capture_dir else None)
    argument_parser.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
