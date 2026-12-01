#!/usr/bin/env python3
"""СТЕНД СВЕРКИ БОТА «ДО/ПОСЛЕ» (02.12, пункт Ш1г claude/research/REFACTOR_PLAN.md).

Доказывает, что быстрый бот (fast_tier.py) на одних и тех же сохранённых данных принимает те же решения:
replay_day.py гоняется настоящим кодом бота дважды (код «до» и код «после»), результаты сравниваются ПОБАЙТНО.

    .venv/bin/python claude/research/bot_golden.py --capture <cap> [--hours N]
    .venv/bin/python claude/research/bot_golden.py --run <cap> --out <outA> [--code-rev <коммит>]
    .venv/bin/python claude/research/bot_golden.py --compare <outA> <outB>

Захват (сеть — только здесь, только Binance): клон данных с диска, k3.pkl через replay_fetch.py и запись всех ответов
Binance, которые replay_day запрашивает за пересчёт (network.pkl). Прогон захвата лежит в <cap>/record_run — его тоже
можно сравнивать с любым --run.

Прогон: песочница = клон данных захвата + код (рабочее дерево или --code-rev через git archive). Сети нет: запрос,
которого нет в записи, не уходит в сеть, а попадает в network_misses.txt. Время заморожено на моменте захвата (UTC).
В корень проекта, в output/ и в книги бота не пишется ничего: запись вне папки прогона — PermissionError.
BingX закрыт дважды: replay_day ставит ft._bingx = lambda ev: [], а стенд не пускает в сеть ни один адрес, кроме Binance.
Подпроцессы (Телеграм, снимки, сервер страницы) в песочнице запрещены.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

REAL_ROOT = Path(__file__).resolve().parents[2]
STAND_FILE = Path(__file__).resolve()

# ─────────────────────────────────────────────────────────────
# Захват: что клонируется с диска
# ─────────────────────────────────────────────────────────────
# Списки собраны чтением replay_day.py, fast_tier.py, paper_book_base.py, book_fon.py и сверены аудитом чтений прогона
# (capture_gaps.txt: путь, которого нет в песочнице, но есть в настоящем корне).

# Папки целиком (клон APFS, `cp -c`).
CAPTURED_DIRS = ["cq_v2", "config"]

# Из output/ — только файлы верхнего уровня: подпапки (cg_profile, cg_shots, runs, flow) бот в пересчёте не читает.
CAPTURED_FILES_DIR = "output"

# Из корня — только *.json (pulse.json, watch.json и т.п.).
CAPTURED_ROOT_PATTERN = "*.json"

# Ключи бирж и рассылок, данные BingX: в песочнице их нет.
SECRET_RELATIVE_PATHS = ["bingx_config.json", "cryptoquant_config.json", "config/telegram_config.json",
                         "config/email_config.json", "config/telegram_subscribers.json", "output/email_config.json",
                         "output/bingx_state.json", "output/bingx_orders.jsonl"]

# Выключатели правил — те же, что bot_test.sh ставит для повтора суток: с ними в пересчёте есть входы, которые можно сверять.
REPLAY_SWITCHES = {"FAST_SHORT_LOW_OFF": "1", "FAST_BTC_SQ_OFF": "1", "FAST_POT_OFF": "1"}

# Сеть: единственные адреса, куда стенд пускает запрос при захвате.
ALLOWED_HOST_SUFFIX = "binance.com"

NETWORK_RECORD_NAME = "network.pkl"
K3_PICKLE_NAME = "k3.pkl"
MAX_REPORTED_DIFFERENCES = 20
MAX_REPORTED_LINE_LENGTH = 300


# ─────────────────────────────────────────────────────────────
# Окружение дочернего процесса (зовётся из sitecustomize.py, который стенд кладёт в <out>/site)
# ─────────────────────────────────────────────────────────────
# Режимы BOT_GOLDEN_MODE:
#   fetch  — replay_fetch.py: время настоящее, сеть открыта только на Binance, ответы не записываются;
#   record — replay_day.py при захвате: время заморожено, ответы Binance пишутся в network.pkl;
#   replay — replay_day.py в --run: время заморожено, сеть закрыта, ответы только из network.pkl.
def install_child_environment() -> None:
    import atexit
    import datetime as datetime_module
    import pickle
    import random
    import socket
    import threading
    import time
    import zlib
    from urllib.parse import urlsplit

    import requests

    golden_mode = os.environ["BOT_GOLDEN_MODE"]
    real_root_text = os.environ["BOT_GOLDEN_REAL_ROOT"].rstrip(os.sep) + os.sep
    venv_root_text = real_root_text + ".venv" + os.sep
    sandbox_root_text = os.environ["BOT_GOLDEN_SANDBOX_ROOT"].rstrip(os.sep) + os.sep
    out_dir_text = os.environ["BOT_GOLDEN_OUT_DIR"].rstrip(os.sep) + os.sep
    code_dirs = [code_dir for code_dir in os.environ["BOT_GOLDEN_CODE_DIRS"].split(",") if code_dir]
    network_record_path = os.environ["BOT_GOLDEN_NETWORK_RECORD"]

    # ── sys.path: только песочница и её папки кода; настоящий корень (project_paths.pth) убран, пакеты .venv остаются.
    sys.path[:] = [sys_path_entry for sys_path_entry in sys.path
                   if not (os.path.realpath(sys_path_entry or os.getcwd()) + os.sep).startswith(real_root_text)
                   or (os.path.realpath(sys_path_entry) + os.sep).startswith(venv_root_text)]
    sys.path[0:0] = [sandbox_root_text.rstrip(os.sep)] + [sandbox_root_text + code_dir for code_dir in code_dirs]
    sys.dont_write_bytecode = True

    # ── время (UTC): заморожено на моменте захвата во всех режимах, кроме fetch.
    if golden_mode != "fetch":
        frozen_timestamp = float(os.environ["BOT_GOLDEN_FROZEN_AT"])
        real_gmtime, real_localtime, real_strftime, real_ctime = time.gmtime, time.localtime, time.strftime, time.ctime
        time.time = lambda: frozen_timestamp
        time.time_ns = lambda: int(frozen_timestamp * 1_000_000_000)
        time.gmtime = lambda seconds=None: real_gmtime(frozen_timestamp if seconds is None else seconds)
        time.localtime = lambda seconds=None: real_localtime(frozen_timestamp if seconds is None else seconds)
        time.ctime = lambda seconds=None: real_ctime(frozen_timestamp if seconds is None else seconds)
        time.strftime = lambda time_format, time_tuple=None: real_strftime(
            time_format, real_localtime(frozen_timestamp) if time_tuple is None else time_tuple)

        class FrozenDateTime(datetime_module.datetime):
            @classmethod
            def now(cls, tz=None):
                return cls.fromtimestamp(frozen_timestamp, tz)

            @classmethod
            def utcnow(cls):
                return cls.fromtimestamp(frozen_timestamp, datetime_module.timezone.utc).replace(tzinfo=None)

            @classmethod
            def today(cls):
                return cls.fromtimestamp(frozen_timestamp)

        class FrozenDate(datetime_module.date):
            @classmethod
            def today(cls):
                return cls.fromtimestamp(frozen_timestamp)

        datetime_module.datetime = FrozenDateTime
        datetime_module.date = FrozenDate
        random.seed(0)

    # ── паузы в replay: сети нет, ждать нечего. Пауза не спит, а сдвигает монотонные часы — ограничитель весов core_http
    # (токен-бакет на time.monotonic) считает, что время прошло, и не крутится вхолостую.
    if golden_mode == "replay":
        real_monotonic = time.monotonic
        virtual_sleep = {"seconds": 0.0}

        def virtual_sleep_function(sleep_seconds):
            virtual_sleep["seconds"] += float(sleep_seconds)

        time.sleep = virtual_sleep_function
        time.monotonic = lambda: real_monotonic() + virtual_sleep["seconds"]

    # ── журналы процесса
    audit_journal = {"reads": set(), "missing": set(), "writes": set(), "outside_reads": set(),
                     "blocked": [], "network_misses": {}}
    audit_state = {"active": True}
    journal_lock = threading.Lock()

    def record_network_miss(miss_description: str) -> None:
        with journal_lock:
            audit_journal["network_misses"][miss_description] = audit_journal["network_misses"].get(miss_description, 0) + 1

    # ── сеть, нижний уровень: сокет открыт только потоку, который сейчас делает разрешённый запрос к Binance.
    network_permission = threading.local()
    real_socket_connect = socket.socket.connect
    real_create_connection = socket.create_connection
    real_getaddrinfo = socket.getaddrinfo

    def guarded_socket_connect(socket_object, socket_address):
        if getattr(network_permission, "allowed", False):
            return real_socket_connect(socket_object, socket_address)
        record_network_miss(f"socket connect {socket_address!r}")
        raise OSError("стенд бота: сеть запрещена")

    def guarded_create_connection(socket_address, *connection_arguments, **connection_keyword_arguments):
        if getattr(network_permission, "allowed", False):
            return real_create_connection(socket_address, *connection_arguments, **connection_keyword_arguments)
        record_network_miss(f"socket create_connection {socket_address!r}")
        raise OSError("стенд бота: сеть запрещена")

    def guarded_getaddrinfo(host_name, *address_arguments, **address_keyword_arguments):
        if getattr(network_permission, "allowed", False):
            return real_getaddrinfo(host_name, *address_arguments, **address_keyword_arguments)
        record_network_miss(f"socket getaddrinfo {host_name!r}")
        raise OSError("стенд бота: сеть запрещена")

    socket.socket.connect = guarded_socket_connect
    socket.socket.connect_ex = guarded_socket_connect
    socket.create_connection = guarded_create_connection
    socket.getaddrinfo = guarded_getaddrinfo

    # ── сеть, верхний уровень: все запросы проекта идут через requests (core_http.get_json).
    # Ключ записи — метод, адрес и параметры запроса. Первый ответ на ключ — единственный: повторный запрос того же
    # ключа и при захвате получает записанный ответ, поэтому прогон захвата и прогон по записи видят одно и то же.
    network_record = {}
    if golden_mode in ("record", "replay") and os.path.exists(network_record_path):
        with open(network_record_path, "rb") as network_record_file:
            network_record = pickle.load(network_record_file)
    network_record_lock = threading.Lock()
    request_key_locks = {}
    real_session_request = requests.Session.request

    def request_key_of(request_method, request_url, request_params) -> str:
        if request_params is None:
            normalized_params = []
        elif isinstance(request_params, dict):
            normalized_params = sorted([str(param_name), str(param_value)] for param_name, param_value in request_params.items())
        else:
            normalized_params = [str(request_params)]
        return json.dumps([str(request_method).upper(), request_url, normalized_params], ensure_ascii=False)

    def recorded_response(request_url, recorded_status_code, recorded_compressed_content):
        response = requests.Response()
        response.status_code = recorded_status_code
        response._content = zlib.decompress(recorded_compressed_content)
        response.url = request_url
        response.encoding = "utf-8"
        response.headers["Content-Type"] = "application/json"
        return response

    def real_request_with_network(session, request_method, request_url, request_params, request_keyword_arguments):
        network_permission.allowed = True
        try:
            return real_session_request(session, request_method, request_url, params=request_params, **request_keyword_arguments)
        finally:
            network_permission.allowed = False

    def golden_session_request(session, request_method, request_url, params=None, **request_keyword_arguments):
        request_key = request_key_of(request_method, request_url, params)
        host_name = urlsplit(request_url).hostname or ""
        is_recordable = (str(request_method).upper() == "GET" and not request_keyword_arguments.get("data")
                         and not request_keyword_arguments.get("json")
                         and (host_name == ALLOWED_HOST_SUFFIX or host_name.endswith("." + ALLOWED_HOST_SUFFIX)))
        if not is_recordable:
            record_network_miss(f"не Binance GET: {request_key}")
            raise requests.exceptions.ConnectionError("стенд бота: запрос не к Binance запрещён")
        if golden_mode == "fetch":
            return real_request_with_network(session, request_method, request_url, params, request_keyword_arguments)
        if golden_mode == "replay":
            if request_key not in network_record:
                record_network_miss(f"нет в записи: {request_key}")
                raise requests.exceptions.ConnectionError("стенд бота: запроса нет в записи сети")
            return recorded_response(request_url, *network_record[request_key])
        with network_record_lock:
            request_key_lock = request_key_locks.setdefault(request_key, threading.Lock())
        with request_key_lock:
            if request_key not in network_record:
                real_response = real_request_with_network(session, request_method, request_url, params, request_keyword_arguments)
                network_record[request_key] = (real_response.status_code, zlib.compress(real_response.content, 6))
                # Заголовки веса Binance нужны ограничителю core_http при захвате: настоящий ответ отдаётся как есть.
                return real_response
            return recorded_response(request_url, *network_record[request_key])

    requests.Session.request = golden_session_request

    # ── аудит файлов и подпроцессов
    write_open_flags = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC

    def absolute_path_text(path_value):
        if isinstance(path_value, int):
            return None
        if isinstance(path_value, bytes):
            path_value = path_value.decode(errors="replace")
        return os.path.abspath(os.fspath(path_value))

    def check_write(path_text: str, event_name: str) -> None:
        if not path_text.startswith(out_dir_text):
            audit_journal["blocked"].append(f"{event_name} {path_text}")
            raise PermissionError(f"стенд бота: {event_name} вне папки прогона запрещён: {path_text}")
        if path_text.startswith(sandbox_root_text) and "__pycache__" not in path_text:
            audit_journal["writes"].add(path_text[len(sandbox_root_text):])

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
                check_write(path_text, "open")
                return
            if path_text.startswith(sandbox_root_text):
                relative_path_text = path_text[len(sandbox_root_text):]
                if os.path.exists(path_text):
                    audit_journal["reads"].add(relative_path_text)
                elif "__pycache__" not in relative_path_text:
                    audit_journal["missing"].add(relative_path_text)
            elif path_text.startswith(real_root_text) and not path_text.startswith(venv_root_text) \
                    and path_text != str(STAND_FILE):
                audit_journal["outside_reads"].add(path_text)
        elif event_name in ("os.rename", "os.link"):
            for path_value in event_arguments[:2]:
                check_write(absolute_path_text(path_value), event_name)
        elif event_name == "os.symlink":
            # Ссылка пишется только по второму пути; первый (куда она ведёт) не меняется.
            check_write(absolute_path_text(event_arguments[1]), event_name)
        elif event_name in ("os.remove", "os.rmdir", "os.mkdir", "os.truncate"):
            if isinstance(event_arguments[0], (str, bytes, os.PathLike)):
                check_write(absolute_path_text(event_arguments[0]), event_name)
        elif event_name in ("subprocess.Popen", "os.system", "os.exec", "os.posix_spawn", "os.fork"):
            audit_journal["blocked"].append(f"{event_name} {event_arguments[:2]!r}")
            raise PermissionError(f"стенд бота: подпроцесс запрещён: {event_arguments[:2]!r}")

    sys.addaudithook(audit_hook)

    real_stat = os.stat

    def recording_stat(path_value, *stat_arguments, **stat_keyword_arguments):
        try:
            return real_stat(path_value, *stat_arguments, **stat_keyword_arguments)
        except FileNotFoundError:
            path_text = absolute_path_text(path_value)
            if audit_state["active"] and path_text is not None and path_text.startswith(sandbox_root_text) \
                    and "__pycache__" not in path_text:
                audit_journal["missing"].add(path_text[len(sandbox_root_text):])
            raise

    os.stat = recording_stat

    def dump_journals() -> None:
        audit_state["active"] = False
        if golden_mode == "record":
            with open(network_record_path, "wb") as network_record_file:
                pickle.dump(network_record, network_record_file, protocol=pickle.HIGHEST_PROTOCOL)
        journal_lines = {
            "reads": sorted(audit_journal["reads"]), "missing": sorted(audit_journal["missing"]),
            "written_files": sorted(audit_journal["writes"]), "outside_reads": sorted(audit_journal["outside_reads"]),
            "blocked": audit_journal["blocked"],
            "network_misses": [f"{miss_description}  ×{miss_count}"
                               for miss_description, miss_count in sorted(audit_journal["network_misses"].items())]}
        for journal_name, journal_name_lines in journal_lines.items():
            with open(os.path.join(out_dir_text, f"{journal_name}.txt"), "w", encoding="utf-8") as journal_file:
                journal_file.write("".join(journal_line + "\n" for journal_line in journal_name_lines))

    atexit.register(dump_journals)


SITECUSTOMIZE_TEXT = """import importlib.util
bot_golden_spec = importlib.util.spec_from_file_location("bot_golden_stand", {stand_file!r})
bot_golden_stand = importlib.util.module_from_spec(bot_golden_spec)
bot_golden_spec.loader.exec_module(bot_golden_stand)
bot_golden_stand.install_child_environment()
"""


# ─────────────────────────────────────────────────────────────
# Песочница и запуск дочернего процесса
# ─────────────────────────────────────────────────────────────
def _build_sandbox(capture_dir: Path, out_dir: Path, code_revision: str | None) -> tuple[Path, list[str]]:
    sys.path.insert(0, str(STAND_FILE.parent))
    import render_golden

    if out_dir.exists():
        raise SystemExit(f"папка прогона уже есть: {out_dir} — возьмите новую")
    out_dir.mkdir(parents=True)
    sandbox_root = out_dir / "root"
    # Свежий клон снимка на КАЖДЫЙ прогон: запись песочницы снимок не меняет.
    subprocess.run(["cp", "-cpR", str(capture_dir / "data"), str(sandbox_root)], check=True)
    code_source_dir = render_golden._code_source(out_dir, code_revision)
    code_dirs = render_golden._code_dirs(code_source_dir)
    render_golden._copy_code(code_source_dir, sandbox_root, code_dirs)
    # Сам пересчёт (replay_day.py, replay_fetch.py) — тоже из проверяемого кода: он подменяет имена fast_tier и едет вместе с ним.
    (sandbox_root / "claude" / "research").mkdir(parents=True)
    for replay_script_name in ("replay_day.py", "replay_fetch.py"):
        subprocess.run(["cp", "-p", str(code_source_dir / "claude" / "research" / replay_script_name),
                        str(sandbox_root / "claude" / "research" / replay_script_name)], check=True)
    (out_dir / "site").mkdir()
    (out_dir / "site" / "sitecustomize.py").write_text(SITECUSTOMIZE_TEXT.format(stand_file=str(STAND_FILE)), encoding="utf-8")
    return sandbox_root, code_dirs


def _run_child(golden_mode: str, capture_dir: Path, out_dir: Path, sandbox_root: Path, code_dirs: list[str],
               script_arguments: list[str], manifest: dict) -> subprocess.CompletedProcess:
    # PYTHONHASHSEED=0 — порядок множеств строк одинаков; TZ=UTC — местное время не зависит от машины;
    # PYTHONPATH → <out>/site/sitecustomize.py: заморозка времени, сеть, аудит файлов.
    child_env = {env_name: env_value for env_name, env_value in os.environ.items()
                 if not env_name.startswith(("REPLAY_", "FAST_", "BOT_GOLDEN_", "RENDER_GOLDEN_"))}
    child_env.update(REPLAY_SWITCHES)
    child_env.update(PYTHONHASHSEED="0", TZ="UTC", PYTHONDONTWRITEBYTECODE="1", PYTHONUNBUFFERED="1",
                     PYTHONPATH=str(out_dir / "site"), BOT_GOLDEN_MODE=golden_mode, BOT_GOLDEN_REAL_ROOT=str(REAL_ROOT),
                     BOT_GOLDEN_SANDBOX_ROOT=str(sandbox_root), BOT_GOLDEN_OUT_DIR=str(out_dir),
                     BOT_GOLDEN_CODE_DIRS=",".join(code_dirs),
                     BOT_GOLDEN_NETWORK_RECORD=str(capture_dir / NETWORK_RECORD_NAME))
    if golden_mode != "fetch":
        child_env["BOT_GOLDEN_FROZEN_AT"] = repr(manifest["frozen_at"])
        if manifest["replay_hours"] is not None:
            child_env["REPLAY_HOURS"] = repr(manifest["replay_hours"])
    child_process = subprocess.run([sys.executable] + script_arguments, cwd=sandbox_root, env=child_env,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    # Вывод — часть сверки: пути песочницы и папки прогона заменены метками, остальное как есть.
    child_output = child_process.stdout.replace(str(sandbox_root), "<ROOT>").replace(str(out_dir), "<OUT>")
    (out_dir / "stdout.txt").write_text(child_output, encoding="utf-8")
    return child_process


def _replay(golden_mode: str, capture_dir: Path, out_dir: Path, code_revision: str | None) -> int:
    manifest = json.loads((capture_dir / "manifest.json").read_text(encoding="utf-8"))
    sandbox_root, code_dirs = _build_sandbox(capture_dir, out_dir, code_revision)
    child_process = _run_child(golden_mode, capture_dir, out_dir, sandbox_root, code_dirs,
                               [str(sandbox_root / "claude" / "research" / "replay_day.py"),
                                str(capture_dir / K3_PICKLE_NAME), str(out_dir / "result")], manifest)
    child_output = (out_dir / "stdout.txt").read_text(encoding="utf-8")
    print(child_output, end="")

    # Файлы, которые бот записал в песочницу мимо папки пересчёта, — тоже результат: копия в <out>/writes.
    written_relative_paths = (out_dir / "written_files.txt").read_text(encoding="utf-8").split("\n")[:-1]
    for written_relative_path in written_relative_paths:
        if (sandbox_root / written_relative_path).is_file():
            (out_dir / "writes" / written_relative_path).parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(["cp", "-c", str(sandbox_root / written_relative_path),
                            str(out_dir / "writes" / written_relative_path)], check=True)

    # Пробел захвата: путь, которого не оказалось в песочнице, а в настоящем корне он есть (кроме кода, ключей и .venv).
    missing_relative_paths = (out_dir / "missing.txt").read_text(encoding="utf-8").split("\n")[:-1]
    capture_gap_paths = [missing_path for missing_path in missing_relative_paths
                         if not missing_path.endswith(".py") and missing_path not in SECRET_RELATIVE_PATHS
                         and not missing_path.startswith(".venv/")
                         and (REAL_ROOT / missing_path).exists()]
    (out_dir / "capture_gaps.txt").write_text("".join(gap_path + "\n" for gap_path in capture_gap_paths), encoding="utf-8")

    problems = []
    if child_process.returncode:
        problems.append(f"replay_day завершился с кодом {child_process.returncode}")
    if "СБОЙ" in child_output or "Traceback" in child_output:
        problems.append("в выводе replay_day есть СБОЙ/Traceback")
    for journal_name in ("network_misses", "blocked", "outside_reads", "capture_gaps"):
        journal_line_count = len((out_dir / f"{journal_name}.txt").read_text(encoding="utf-8").split("\n")) - 1
        print(f"{journal_name}: {journal_line_count} → {out_dir / (journal_name + '.txt')}")
    print(f"результат: {out_dir / 'result'} · записано в песочницу мимо результата: {len(written_relative_paths)}")
    for problem in problems:
        print(f"ПРОВАЛ — {problem}")
    return 1 if problems else 0


# ─────────────────────────────────────────────────────────────
# Захват
# ─────────────────────────────────────────────────────────────
def capture(capture_dir: Path, replay_hours: float | None) -> int:
    import pickle

    if capture_dir.exists():
        raise SystemExit(f"захват уже есть: {capture_dir} — возьмите новую папку")
    data_dir = capture_dir / "data"
    (data_dir / CAPTURED_FILES_DIR).mkdir(parents=True)
    for captured_dir in CAPTURED_DIRS:
        subprocess.run(["cp", "-cpR", str(REAL_ROOT / captured_dir), str(data_dir / captured_dir)], check=True)
    captured_file_paths = [file_path for file_path in sorted((REAL_ROOT / CAPTURED_FILES_DIR).iterdir()) if file_path.is_file()]
    captured_file_paths += sorted(REAL_ROOT.glob(CAPTURED_ROOT_PATTERN))
    for captured_file_path in captured_file_paths:
        captured_relative_path = captured_file_path.relative_to(REAL_ROOT).as_posix()
        if captured_relative_path not in SECRET_RELATIVE_PATHS and not captured_file_path.name.endswith(".py"):
            subprocess.run(["cp", "-cp", str(captured_file_path), str(data_dir / captured_relative_path)], check=True)
    for secret_relative_path in SECRET_RELATIVE_PATHS:
        (data_dir / secret_relative_path).unlink(missing_ok=True)
    print(f"захват данных: {data_dir} ({sum(1 for data_path in data_dir.rglob('*') if data_path.is_file())} файлов)", flush=True)

    # Свечи 3 мин: replay_fetch.py кодом рабочего дерева в своей песочнице (сеть — только Binance).
    fetch_out_dir = capture_dir / "fetch_run"
    fetch_sandbox_root, fetch_code_dirs = _build_sandbox(capture_dir, fetch_out_dir, None)
    fetch_process = _run_child("fetch", capture_dir, fetch_out_dir, fetch_sandbox_root, fetch_code_dirs,
                               [str(fetch_sandbox_root / "claude" / "research" / "replay_fetch.py"),
                                str(fetch_out_dir / K3_PICKLE_NAME)], {})
    print((fetch_out_dir / "stdout.txt").read_text(encoding="utf-8"), end="", flush=True)
    if fetch_process.returncode:
        raise SystemExit(f"replay_fetch завершился с кодом {fetch_process.returncode}")
    (fetch_out_dir / K3_PICKLE_NAME).rename(capture_dir / K3_PICKLE_NAME)
    with open(capture_dir / K3_PICKLE_NAME, "rb") as k3_pickle_file:
        frozen_timestamp = pickle.load(k3_pickle_file)["at"]

    # Время всех прогонов заморожено на моменте, когда свечи скачаны.
    manifest = {"frozen_at": frozen_timestamp, "replay_hours": replay_hours, "switches": REPLAY_SWITCHES,
                "secrets_excluded": SECRET_RELATIVE_PATHS}
    (capture_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    from datetime import datetime, timezone
    print(f"время прогонов (заморожено, UTC): {datetime.fromtimestamp(frozen_timestamp, timezone.utc):%Y-%m-%d %H:%M:%S}", flush=True)

    # Запись сети: один пересчёт с настоящими запросами к Binance; его результат — <cap>/record_run.
    return _replay("record", capture_dir, capture_dir / "record_run", None)


# ─────────────────────────────────────────────────────────────
# Сверка
# ─────────────────────────────────────────────────────────────
COMPARED_TOP_FILES = ["stdout.txt", "network_misses.txt", "blocked.txt"]
COMPARED_SUBDIRS = ["result", "writes"]


def _compared_relative_paths(out_dir: Path) -> set[str]:
    compared_relative_paths = {top_file for top_file in COMPARED_TOP_FILES if (out_dir / top_file).exists()}
    for compared_subdir in COMPARED_SUBDIRS:
        # os.walk не заходит в ссылки на папки: result/cq_v2 (ссылка replay_day на данные песочницы) не сверяется.
        for walk_dir, _walk_subdirs, walk_file_names in os.walk(out_dir / compared_subdir):
            for walk_file_name in walk_file_names:
                compared_relative_paths.add((Path(walk_dir) / walk_file_name).relative_to(out_dir).as_posix())
    return compared_relative_paths


def _describe_difference(left_bytes: bytes, right_bytes: bytes) -> str:
    left_lines, right_lines = left_bytes.split(b"\n"), right_bytes.split(b"\n")
    for line_index in range(max(len(left_lines), len(right_lines))):
        left_line = left_lines[line_index] if line_index < len(left_lines) else None
        right_line = right_lines[line_index] if line_index < len(right_lines) else None
        if left_line != right_line:
            def shown(line_bytes):
                return "<нет строки>" if line_bytes is None else line_bytes[:MAX_REPORTED_LINE_LENGTH].decode("utf-8", errors="replace")
            return (f"строка {line_index + 1} (строк {len(left_lines)} и {len(right_lines)})\n"
                    f"    A: {shown(left_line)}\n    B: {shown(right_line)}")
    return "различие вне строк"


def compare(left_out_dir: Path, right_out_dir: Path) -> int:
    compared_relative_paths = _compared_relative_paths(left_out_dir) | _compared_relative_paths(right_out_dir)
    differences = []
    for compared_relative_path in sorted(compared_relative_paths):
        left_path, right_path = left_out_dir / compared_relative_path, right_out_dir / compared_relative_path
        if not left_path.exists() or not right_path.exists():
            differences.append(f"{compared_relative_path}: есть только в {'B' if not left_path.exists() else 'A'}")
            continue
        left_bytes, right_bytes = left_path.read_bytes(), right_path.read_bytes()
        if left_bytes != right_bytes:
            differences.append(f"{compared_relative_path}: {_describe_difference(left_bytes, right_bytes)}")
    if not differences:
        print(f"совпадает ({len(compared_relative_paths)} файлов)")
        return 0
    print(f"РАСХОЖДЕНИЙ: {len(differences)} из {len(compared_relative_paths)} файлов")
    for difference in differences[:MAX_REPORTED_DIFFERENCES]:
        print(f"- {difference}")
    return 1


def main() -> int:
    argument_parser = argparse.ArgumentParser(description="стенд сверки бота «до/после» (REFACTOR_PLAN, Ш1г)")
    argument_parser.add_argument("--capture", type=Path, help="снять данные, свечи и запись сети в новую папку")
    argument_parser.add_argument("--hours", type=float, help="для --capture: пересчитывать последние N часов, а не сутки с полуночи UTC")
    argument_parser.add_argument("--run", type=Path, help="папка захвата для прогона")
    argument_parser.add_argument("--out", type=Path, help="папка результата прогона (новая)")
    argument_parser.add_argument("--code-rev", help="код из коммита (git archive), по умолчанию — рабочее дерево")
    argument_parser.add_argument("--compare", type=Path, nargs=2, help="две папки прогона")
    parsed_arguments = argument_parser.parse_args()
    if parsed_arguments.capture:
        return capture(parsed_arguments.capture.resolve(), parsed_arguments.hours)
    if parsed_arguments.run:
        if not parsed_arguments.out:
            argument_parser.error("--run требует --out")
        return _replay("replay", parsed_arguments.run.resolve(), parsed_arguments.out.resolve(), parsed_arguments.code_rev)
    if parsed_arguments.compare:
        return compare(*[compare_dir.resolve() for compare_dir in parsed_arguments.compare])
    argument_parser.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
