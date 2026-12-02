#!/usr/bin/env python3
"""СТЕНД СВЕРКИ ШАГОВ ПРОГОНА «ДО/ПОСЛЕ» (02.12, пункт Ш1е claude/research/REFACTOR_PLAN.md).

Доказывает, что шаги медленного бота — скрипты, которые run.py запускает подпроцессами (near_move.py, market_bg.py
с pump_pot и др.), — на одних и тех же сохранённых данных и ответах сети пишут те же файлы. Эти файлы читает быстрый
бот и страницы. Близнец bot_golden.py: то же устройство, другой предмет.

    .venv/bin/python claude/research/jobs_golden.py --capture <cap>
    .venv/bin/python claude/research/jobs_golden.py --run <cap> --out <outA> [--code-rev <коммит>]
    .venv/bin/python claude/research/jobs_golden.py --compare <outA> <outB>

Захват (сеть — только здесь): клон данных с диска без ключей и без данных BingX, затем каждый шаг один раз в песочнице
с настоящей сетью; ответы пишутся в network.pkl. Пускаются только запросы данных: GET к Binance, CoinGecko, Coinbase
и запрос рядов к сканеру TradingView. BingX, Телеграм, почта и всё прочее в сеть не уходят. Прогон захвата лежит
в <cap>/record_run — его тоже можно сравнивать с любым --run.

Прогон: песочница = клон данных захвата + код (рабочее дерево или --code-rev через git archive). Шаги идут по очереди
в ОДНОЙ песочнице в порядке run.py: следующий шаг читает то, что записал предыдущий, как в настоящем прогоне. Сети нет:
запрос, которого нет в записи, попадает в network_misses.txt. Время заморожено на моменте захвата (UTC).
Файлы, которые шаг записал, складываются в <out>/result/<шаг>/…; журнал, к которому шаг только дописал, — дописанным
куском <имя>.appended. В корень проекта, в output/ и в cq_v2/ не пишется ничего: запись вне папки прогона — PermissionError.
Подпроцессы в песочнице запрещены.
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
# Шаги прогона: все запуски скриптов подпроцессом из run.py, в порядке run.py
# ─────────────────────────────────────────────────────────────
# Имя шага — имя папки результата. Аргументы — те же, что в run.py.
JOB_STEPS = [
    ("near_move", ["screener/jobs/near_move.py", "--write"]),
    ("analytics_bottom", ["screener/jobs/analytics_bottom.py", "--fix-near-move", "--write"]),
    ("liq_log_trim", ["screener/jobs/liq_log.py", "--trim"]),
    ("liq_log", ["screener/jobs/liq_log.py", "--write"]),
    ("oi_types", ["screener/jobs/oi_types.py", "--write"]),
    ("btc_pulse", ["screener/jobs/btc_pulse.py", "--write"]),
    ("intraday_archive", ["screener/jobs/intraday_archive.py", "--write"]),
    ("backfill_intraday", ["screener/jobs/backfill_intraday.py"]),
    ("lab_scan", ["screener/jobs/lab_scan.py", "--days", "30", "--write"]),
    ("depth_fetch", ["screener/jobs/depth_fetch.py", "--write"]),
    ("junction_log", ["screener/jobs/junction_log.py", "--write"]),
    ("archive_intraday", ["screener/jobs/archive_intraday.py", "--write"]),
    ("intraday_archive_fill", ["screener/jobs/intraday_archive.py", "--fill"]),
    ("intraday_archive_health", ["screener/jobs/intraday_archive.py", "--health"]),
    ("market_bg", ["screener/jobs/market_bg.py", "--write"]),
    ("entries_score", ["screener/jobs/entries_score.py", "--days", "14", "--write"]),
    ("backfill_binance", ["screener/jobs/backfill_binance.py"]),
    ("alts_schedule", ["screener/jobs/alts_schedule.py", "--sync", "--regime", "--json"]),
    ("depth_tick", ["screener/jobs/depth_tick.py", "--write"]),
]

# Запуски run.py, которых в стенде нет, и причина.
EXCLUDED_STEPS = {
    "render/render_journal.py, render/make_flow.py": "страницы — их сверяет render_golden.py",
    "screener/jobs/cq_scheduler.py --once": "CryptoQuant по ключу (ключей в песочнице нет), сам запускает подпроцессы, run.py его не ждёт",
    "screener/jobs/backfill_gaps.py --from --to": "идёт только после простоя, отрезок — сам простой; в обычном прогоне шага нет",
    "fast_tier.py --loop, liq_stream.py": "живые процессы без конца (поток Binance, быстрый бот — его сверяет bot_golden.py)",
    "git, pgrep": "публикация и слежка за процессами: меняют настоящий мир, не данные",
}

# ─────────────────────────────────────────────────────────────
# Захват: что клонируется с диска
# ─────────────────────────────────────────────────────────────
# Списки сверены аудитом чтений прогона (capture_gaps.txt: путь, которого нет в песочнице, но есть в настоящем корне).

# Папки целиком (клон APFS, `cp -c`).
CAPTURED_DIRS = ["cq_v2", "config", "hourly", "cache_fundamental"]

# Из output/ — только файлы верхнего уровня.
CAPTURED_FILES_DIR = "output"

# Из корня — только *.json (pulse.json, watch.json и т.п.).
CAPTURED_ROOT_PATTERN = "*.json"

# Отдельные файлы вне этих папок.
CAPTURED_EXTRA_FILES = ["claude/research/tvd/BTCUSDT.P_1D.json"]

# Данные BingX: кроме списка ключей bot_golden, в песочницу не идёт ни один файл output/ с этими началами имени.
BINGX_DATA_NAME_PREFIXES = ("bingx_", "bx_")

# Сеть при захвате: куда стенд пускает GET.
ALLOWED_GET_HOST_SUFFIXES = ["binance.com", "api.coingecko.com", "api.exchange.coinbase.com"]

# Сеть при захвате: куда стенд пускает POST. Сканер TradingView отдаёт ряды только на POST с телом-запросом; это чтение данных.
ALLOWED_POST_HOSTS = ["scanner.tradingview.com"]

# Заголовки ответа, которые не записываются: тело в записи уже раскодировано.
UNRECORDED_RESPONSE_HEADERS = {"content-encoding", "transfer-encoding", "content-length", "connection"}

NETWORK_RECORD_NAME = "network.pkl"
JOURNAL_NAMES = ["reads", "missing", "written_files", "outside_reads", "blocked", "network_misses"]
STDOUT_FILE_NAME = "_stdout.txt"
REMOVED_FILE_NAME = "_removed.txt"
APPENDED_SUFFIX = ".appended"


# ─────────────────────────────────────────────────────────────
# Окружение дочернего процесса (зовётся из sitecustomize.py, который стенд кладёт в <out>/site)
# ─────────────────────────────────────────────────────────────
# Режимы JOBS_GOLDEN_MODE:
#   record — шаг при захвате: время заморожено, разрешённые ответы сети пишутся в network.pkl;
#   replay — шаг в --run: время заморожено, сеть закрыта, ответы только из network.pkl.
def install_child_environment() -> None:
    import atexit
    import datetime as datetime_module
    import email.message
    import io
    import pickle
    import random
    import socket
    import threading
    import time
    import urllib.error
    import urllib.request
    import zlib
    from urllib.parse import urlsplit

    import requests

    golden_mode = os.environ["JOBS_GOLDEN_MODE"]
    real_root_text = os.environ["JOBS_GOLDEN_REAL_ROOT"].rstrip(os.sep) + os.sep
    venv_root_text = real_root_text + ".venv" + os.sep
    sandbox_root_text = os.environ["JOBS_GOLDEN_SANDBOX_ROOT"].rstrip(os.sep) + os.sep
    out_dir_text = os.environ["JOBS_GOLDEN_OUT_DIR"].rstrip(os.sep) + os.sep
    journal_dir_text = os.environ["JOBS_GOLDEN_JOURNAL_DIR"]
    code_dirs = [code_dir for code_dir in os.environ["JOBS_GOLDEN_CODE_DIRS"].split(",") if code_dir]
    network_record_path = os.environ["JOBS_GOLDEN_NETWORK_RECORD"]

    # ── sys.path: только песочница и её папки кода; настоящий корень (project_paths.pth) убран, пакеты .venv остаются.
    sys.path[:] = [sys_path_entry for sys_path_entry in sys.path
                   if not (os.path.realpath(sys_path_entry or os.getcwd()) + os.sep).startswith(real_root_text)
                   or (os.path.realpath(sys_path_entry) + os.sep).startswith(venv_root_text)]
    sys.path[0:0] = [sandbox_root_text.rstrip(os.sep)] + [sandbox_root_text + code_dir for code_dir in code_dirs]
    sys.dont_write_bytecode = True

    # ── время (UTC): заморожено на моменте захвата в обоих режимах.
    frozen_timestamp = float(os.environ["JOBS_GOLDEN_FROZEN_AT"])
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
    audit_journal = {"reads": set(), "missing": set(), "writes": {}, "outside_reads": set(),
                     "blocked": [], "network_misses": {}}
    audit_state = {"active": True}
    journal_lock = threading.Lock()

    def record_network_miss(miss_description: str) -> None:
        with journal_lock:
            audit_journal["network_misses"][miss_description] = audit_journal["network_misses"].get(miss_description, 0) + 1

    # ── сеть, нижний уровень: сокет открыт только потоку, который сейчас делает разрешённый запрос при захвате.
    network_permission = threading.local()
    real_socket_connect = socket.socket.connect
    real_create_connection = socket.create_connection
    real_getaddrinfo = socket.getaddrinfo

    def guarded_socket_connect(socket_object, socket_address):
        if getattr(network_permission, "allowed", False):
            return real_socket_connect(socket_object, socket_address)
        record_network_miss(f"socket connect {socket_address!r}")
        raise OSError("стенд шагов: сеть запрещена")

    def guarded_create_connection(socket_address, *connection_arguments, **connection_keyword_arguments):
        if getattr(network_permission, "allowed", False):
            return real_create_connection(socket_address, *connection_arguments, **connection_keyword_arguments)
        record_network_miss(f"socket create_connection {socket_address!r}")
        raise OSError("стенд шагов: сеть запрещена")

    def guarded_getaddrinfo(host_name, *address_arguments, **address_keyword_arguments):
        if getattr(network_permission, "allowed", False):
            return real_getaddrinfo(host_name, *address_arguments, **address_keyword_arguments)
        record_network_miss(f"socket getaddrinfo {host_name!r}")
        raise OSError("стенд шагов: сеть запрещена")

    socket.socket.connect = guarded_socket_connect
    socket.socket.connect_ex = guarded_socket_connect
    socket.create_connection = guarded_create_connection
    socket.getaddrinfo = guarded_getaddrinfo

    # ── сеть, верхний уровень: запросы проекта идут через requests (core_http.get_json) и через urllib.request.urlopen.
    # Ключ записи — метод, адрес и параметры (или тело) запроса. Первый ответ на ключ — единственный: и при захвате
    # вызвавшему отдаётся ответ, собранный из записи, поэтому прогон захвата и прогон по записи видят одно и то же.
    # Запись ответа: (код, сжатое тело, заголовки).
    network_record = {}
    if os.path.exists(network_record_path):
        with open(network_record_path, "rb") as network_record_file:
            network_record = pickle.load(network_record_file)
    network_record_lock = threading.Lock()
    request_key_locks = {}
    real_session_request = requests.Session.request
    real_urlopen = urllib.request.urlopen

    def is_allowed_request(request_method: str, request_url: str, has_body: bool) -> bool:
        host_name = urlsplit(request_url).hostname or ""
        if request_method == "GET" and not has_body:
            return any(host_name == host_suffix or host_name.endswith("." + host_suffix)
                       for host_suffix in ALLOWED_GET_HOST_SUFFIXES)
        return request_method == "POST" and host_name in ALLOWED_POST_HOSTS

    def recorded_headers_of(real_headers) -> dict:
        return {header_name: header_value for header_name, header_value in real_headers.items()
                if header_name.lower() not in UNRECORDED_RESPONSE_HEADERS}

    def recorded_answer(request_key: str, fetch_real_answer):
        """Ответ из записи; при захвате отсутствующий ответ сначала снимается с сети (fetch_real_answer → запись ответа)."""
        if golden_mode == "replay":
            if request_key not in network_record:
                record_network_miss(f"нет в записи: {request_key}")
                return None
            return network_record[request_key]
        with network_record_lock:
            request_key_lock = request_key_locks.setdefault(request_key, threading.Lock())
        with request_key_lock:
            if request_key not in network_record:
                network_permission.allowed = True
                try:
                    network_record[request_key] = fetch_real_answer()
                finally:
                    network_permission.allowed = False
            return network_record[request_key]

    # requests
    def golden_session_request(session, request_method, request_url, params=None, **request_keyword_arguments):
        if params is None:
            normalized_params = []
        elif isinstance(params, dict):
            normalized_params = sorted([str(param_name), str(param_value)] for param_name, param_value in params.items())
        else:
            normalized_params = [str(params)]
        method_name = str(request_method).upper()
        request_key = json.dumps([method_name, request_url, normalized_params], ensure_ascii=False)
        has_body = bool(request_keyword_arguments.get("data") or request_keyword_arguments.get("json"))
        if method_name != "GET" or not is_allowed_request(method_name, request_url, has_body):
            record_network_miss(f"запрещённый запрос: {request_key}")
            raise requests.exceptions.ConnectionError("стенд шагов: запрос запрещён")

        def fetch_real_answer():
            real_response = real_session_request(session, request_method, request_url, params=params, **request_keyword_arguments)
            return (real_response.status_code, zlib.compress(real_response.content, 6), recorded_headers_of(real_response.headers))

        answer = recorded_answer(request_key, fetch_real_answer)
        if answer is None:
            raise requests.exceptions.ConnectionError("стенд шагов: запроса нет в записи сети")
        recorded_status_code, recorded_compressed_content, recorded_headers = answer
        response = requests.Response()
        response.status_code = recorded_status_code
        response._content = zlib.decompress(recorded_compressed_content)
        response.url = request_url
        response.encoding = "utf-8"
        response.headers.update(recorded_headers)
        return response

    requests.Session.request = golden_session_request

    # urllib
    class RecordedUrlResponse(io.BytesIO):
        def __init__(self, response_url, recorded_status_code, content, headers_message):
            super().__init__(content)
            self.url, self.status, self.code, self.headers, self.msg = response_url, recorded_status_code, recorded_status_code, headers_message, "OK"

        def getcode(self):
            return self.status

        def geturl(self):
            return self.url

        def info(self):
            return self.headers

    def golden_urlopen(url_or_request, data=None, *urlopen_arguments, **urlopen_keyword_arguments):
        request_object = url_or_request if isinstance(url_or_request, urllib.request.Request) else urllib.request.Request(url_or_request)
        request_body = data if data is not None else request_object.data
        method_name = request_object.get_method() if data is None else "POST"
        request_url = request_object.full_url
        body_text = request_body.decode("utf-8", errors="replace") if isinstance(request_body, bytes) else request_body
        request_key = json.dumps([method_name, request_url, [] if request_body is None else [body_text]], ensure_ascii=False)
        if not is_allowed_request(method_name, request_url, request_body is not None):
            record_network_miss(f"запрещённый запрос: {request_key}")
            raise urllib.error.URLError("стенд шагов: запрос запрещён")

        def fetch_real_answer():
            # Ответ с кодом ошибки — тоже ответ: он записывается и при повторе поднимается той же HTTPError.
            try:
                with real_urlopen(url_or_request, data, *urlopen_arguments, **urlopen_keyword_arguments) as real_response:
                    return (real_response.status, zlib.compress(real_response.read(), 6), recorded_headers_of(real_response.headers))
            except urllib.error.HTTPError as http_error:
                return (http_error.code, zlib.compress(http_error.read(), 6), recorded_headers_of(http_error.headers))

        answer = recorded_answer(request_key, fetch_real_answer)
        if answer is None:
            raise urllib.error.URLError("стенд шагов: запроса нет в записи сети")
        recorded_status_code, recorded_compressed_content, recorded_headers = answer
        headers_message = email.message.Message()
        for header_name, header_value in recorded_headers.items():
            headers_message[header_name] = header_value
        content = zlib.decompress(recorded_compressed_content)
        if recorded_status_code >= 400:
            raise urllib.error.HTTPError(request_url, recorded_status_code, "записанный ответ", headers_message, io.BytesIO(content))
        return RecordedUrlResponse(request_url, recorded_status_code, content, headers_message)

    urllib.request.urlopen = golden_urlopen

    # ── аудит файлов и подпроцессов
    write_open_flags = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC
    real_stat = os.stat

    def absolute_path_text(path_value):
        if isinstance(path_value, int):
            return None
        if isinstance(path_value, bytes):
            path_value = path_value.decode(errors="replace")
        return os.path.abspath(os.fspath(path_value))

    def size_or_none(path_text: str):
        try:
            return real_stat(path_text).st_size
        except (FileNotFoundError, NotADirectoryError):
            return None

    # Про каждый записанный путь песочницы: размер до первой записи шага и «только дописывали в конец».
    def check_write(path_text: str, event_name: str, is_append: bool) -> None:
        if not path_text.startswith(out_dir_text):
            audit_journal["blocked"].append(f"{event_name} {path_text}")
            raise PermissionError(f"стенд шагов: {event_name} вне папки прогона запрещён: {path_text}")
        if path_text.startswith(sandbox_root_text) and "__pycache__" not in path_text:
            with journal_lock:
                write_info = audit_journal["writes"].setdefault(
                    path_text[len(sandbox_root_text):], {"size_before": size_or_none(path_text), "append_only": True})
                if not is_append:
                    write_info["append_only"] = False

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
                is_append = bool((open_flags or 0) & os.O_APPEND) and not ((open_flags or 0) & os.O_TRUNC) \
                    and not (isinstance(open_mode, str) and "+" in open_mode)
                check_write(path_text, "open", is_append)
                return
            if path_text.startswith(sandbox_root_text):
                relative_path_text = path_text[len(sandbox_root_text):]
                if size_or_none(path_text) is not None:
                    audit_journal["reads"].add(relative_path_text)
                elif "__pycache__" not in relative_path_text:
                    audit_journal["missing"].add(relative_path_text)
            elif path_text.startswith(real_root_text) and not path_text.startswith(venv_root_text) \
                    and path_text != str(STAND_FILE):
                audit_journal["outside_reads"].add(path_text)
        elif event_name in ("os.rename", "os.link"):
            for path_value in event_arguments[:2]:
                check_write(absolute_path_text(path_value), event_name, False)
        elif event_name == "os.symlink":
            # Ссылка пишется только по второму пути; первый (куда она ведёт) не меняется.
            check_write(absolute_path_text(event_arguments[1]), event_name, False)
        elif event_name in ("os.remove", "os.rmdir", "os.mkdir", "os.truncate"):
            if isinstance(event_arguments[0], (str, bytes, os.PathLike)):
                check_write(absolute_path_text(event_arguments[0]), event_name, False)
        elif event_name in ("subprocess.Popen", "os.system", "os.exec", "os.posix_spawn", "os.fork"):
            audit_journal["blocked"].append(f"{event_name} {event_arguments[:2]!r}")
            raise PermissionError(f"стенд шагов: подпроцесс запрещён: {event_arguments[:2]!r}")

    sys.addaudithook(audit_hook)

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
        # written_files.txt: путь, размер до шага («-» — файла не было), «a» — только дописывали, «w» — переписывали.
        written_lines = [f"{written_path}\t{'-' if write_info['size_before'] is None else write_info['size_before']}"
                         f"\t{'a' if write_info['append_only'] else 'w'}"
                         for written_path, write_info in sorted(audit_journal["writes"].items())]
        journal_lines = {
            "reads": sorted(audit_journal["reads"]), "missing": sorted(audit_journal["missing"]),
            "written_files": written_lines, "outside_reads": sorted(audit_journal["outside_reads"]),
            "blocked": audit_journal["blocked"],
            "network_misses": [f"{miss_description}  ×{miss_count}"
                               for miss_description, miss_count in sorted(audit_journal["network_misses"].items())]}
        for journal_name, journal_name_lines in journal_lines.items():
            with open(os.path.join(journal_dir_text, f"{journal_name}.txt"), "w", encoding="utf-8") as journal_file:
                journal_file.write("".join(journal_line + "\n" for journal_line in journal_name_lines))

    atexit.register(dump_journals)


SITECUSTOMIZE_TEXT = """import importlib.util
jobs_golden_spec = importlib.util.spec_from_file_location("jobs_golden_stand", {stand_file!r})
jobs_golden_stand = importlib.util.module_from_spec(jobs_golden_spec)
jobs_golden_spec.loader.exec_module(jobs_golden_stand)
jobs_golden_stand.install_child_environment()
"""


# ─────────────────────────────────────────────────────────────
# Песочница и прогон шагов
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
    (out_dir / "site").mkdir()
    (out_dir / "site" / "sitecustomize.py").write_text(SITECUSTOMIZE_TEXT.format(stand_file=str(STAND_FILE)), encoding="utf-8")
    return sandbox_root, code_dirs


def _journal_lines(journal_path: Path) -> list[str]:
    return journal_path.read_text(encoding="utf-8").split("\n")[:-1]


def _run_step(golden_mode: str, step_name: str, step_arguments: list[str], capture_dir: Path, out_dir: Path,
              sandbox_root: Path, code_dirs: list[str], frozen_timestamp: float) -> int:
    journal_dir = out_dir / "journal" / step_name
    result_dir = out_dir / "result" / step_name
    journal_dir.mkdir(parents=True)
    result_dir.mkdir(parents=True)
    # PYTHONHASHSEED=0 — порядок множеств строк одинаков; TZ=UTC — местное время не зависит от машины;
    # PYTHONPATH → <out>/site/sitecustomize.py: заморозка времени, сеть, аудит файлов.
    child_env = {env_name: env_value for env_name, env_value in os.environ.items()
                 if not env_name.startswith(("REPLAY_", "FAST_", "BOT_GOLDEN_", "RENDER_GOLDEN_", "JOBS_GOLDEN_"))}
    child_env.update(PYTHONHASHSEED="0", TZ="UTC", PYTHONDONTWRITEBYTECODE="1", PYTHONUNBUFFERED="1",
                     PYTHONPATH=str(out_dir / "site"), JOBS_GOLDEN_MODE=golden_mode, JOBS_GOLDEN_REAL_ROOT=str(REAL_ROOT),
                     JOBS_GOLDEN_SANDBOX_ROOT=str(sandbox_root), JOBS_GOLDEN_OUT_DIR=str(out_dir),
                     JOBS_GOLDEN_JOURNAL_DIR=str(journal_dir), JOBS_GOLDEN_CODE_DIRS=",".join(code_dirs),
                     JOBS_GOLDEN_NETWORK_RECORD=str(capture_dir / NETWORK_RECORD_NAME),
                     JOBS_GOLDEN_FROZEN_AT=repr(frozen_timestamp))
    child_process = subprocess.run([sys.executable] + step_arguments, cwd=sandbox_root, env=child_env,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    # Вывод и код выхода — часть сверки: пути песочницы и папки прогона заменены метками, остальное как есть.
    child_output = child_process.stdout.replace(str(sandbox_root), "<ROOT>").replace(str(out_dir), "<OUT>")
    (result_dir / STDOUT_FILE_NAME).write_text(f"{child_output}\n[код выхода {child_process.returncode}]\n", encoding="utf-8")

    # Файлы шага: дописанный журнал — куском, остальное — целиком; файл, который был до шага и исчез, — в список удалённых.
    removed_relative_paths = []
    for written_line in _journal_lines(journal_dir / "written_files.txt"):
        written_relative_path, size_before_text, write_kind = written_line.split("\t")
        written_path = sandbox_root / written_relative_path
        result_path = result_dir / written_relative_path
        if written_path.is_file():
            result_path.parent.mkdir(parents=True, exist_ok=True)
            if write_kind == "a" and size_before_text != "-":
                with open(written_path, "rb") as written_file:
                    written_file.seek(int(size_before_text))
                    Path(str(result_path) + APPENDED_SUFFIX).write_bytes(written_file.read())
            else:
                subprocess.run(["cp", "-c", str(written_path), str(result_path)], check=True)
        elif size_before_text != "-" and not written_path.exists():
            removed_relative_paths.append(written_relative_path)
    (result_dir / REMOVED_FILE_NAME).write_text("".join(removed_path + "\n" for removed_path in removed_relative_paths), encoding="utf-8")
    return child_process.returncode


def _run_all_steps(golden_mode: str, capture_dir: Path, out_dir: Path, code_revision: str | None) -> int:
    manifest = json.loads((capture_dir / "manifest.json").read_text(encoding="utf-8"))
    sandbox_root, code_dirs = _build_sandbox(capture_dir, out_dir, code_revision)
    import bot_golden
    problems = []
    for step_name, step_arguments in JOB_STEPS:
        step_return_code = _run_step(golden_mode, step_name, step_arguments, capture_dir, out_dir, sandbox_root, code_dirs,
                                     manifest["frozen_at"])
        step_output = (out_dir / "result" / step_name / STDOUT_FILE_NAME).read_text(encoding="utf-8")
        step_file_count = sum(1 for result_path in (out_dir / "result" / step_name).rglob("*") if result_path.is_file()) - 2
        print(f"шаг {step_name}: код {step_return_code}, файлов {step_file_count}", flush=True)
        if step_return_code:
            problems.append(f"шаг {step_name} завершился с кодом {step_return_code}")
        if "Traceback" in step_output:
            problems.append(f"в выводе шага {step_name} есть Traceback")

    # Сводные журналы по всем шагам: строка = «[шаг] запись».
    summary_journals = {journal_name: [] for journal_name in ("network_misses", "blocked", "outside_reads", "capture_gaps")}
    for step_name, _step_arguments in JOB_STEPS:
        journal_dir = out_dir / "journal" / step_name
        for journal_name in ("network_misses", "blocked", "outside_reads"):
            summary_journals[journal_name] += [f"[{step_name}] {journal_line}" for journal_line in _journal_lines(journal_dir / f"{journal_name}.txt")]
        # Пробел захвата: путь, которого не оказалось в песочнице, а в настоящем корне он есть (кроме кода, ключей, BingX и .venv).
        summary_journals["capture_gaps"] += [
            f"[{step_name}] {missing_path}" for missing_path in _journal_lines(journal_dir / "missing.txt")
            if not missing_path.endswith(".py") and missing_path not in bot_golden.SECRET_RELATIVE_PATHS
            and not missing_path.startswith(".venv/")
            and not Path(missing_path).name.startswith(BINGX_DATA_NAME_PREFIXES)
            and (REAL_ROOT / missing_path).exists()]
    for journal_name, journal_name_lines in summary_journals.items():
        (out_dir / f"{journal_name}.txt").write_text("".join(journal_line + "\n" for journal_line in journal_name_lines), encoding="utf-8")
        print(f"{journal_name}: {len(journal_name_lines)} → {out_dir / (journal_name + '.txt')}")
    print(f"результат: {out_dir / 'result'}")
    for problem in problems:
        print(f"ПРОВАЛ — {problem}")
    return 1 if problems else 0


# ─────────────────────────────────────────────────────────────
# Захват
# ─────────────────────────────────────────────────────────────
def capture(capture_dir: Path) -> int:
    import time
    from datetime import datetime, timezone

    sys.path.insert(0, str(STAND_FILE.parent))
    import bot_golden

    if capture_dir.exists():
        raise SystemExit(f"захват уже есть: {capture_dir} — возьмите новую папку")
    data_dir = capture_dir / "data"
    (data_dir / CAPTURED_FILES_DIR).mkdir(parents=True)
    for captured_dir in CAPTURED_DIRS:
        subprocess.run(["cp", "-cpR", str(REAL_ROOT / captured_dir), str(data_dir / captured_dir)], check=True)
    captured_file_paths = [file_path for file_path in sorted((REAL_ROOT / CAPTURED_FILES_DIR).iterdir())
                           if file_path.is_file() and not file_path.name.startswith(BINGX_DATA_NAME_PREFIXES)]
    captured_file_paths += sorted(REAL_ROOT.glob(CAPTURED_ROOT_PATTERN))
    captured_file_paths += [REAL_ROOT / extra_file for extra_file in CAPTURED_EXTRA_FILES]
    for captured_file_path in captured_file_paths:
        captured_relative_path = captured_file_path.relative_to(REAL_ROOT).as_posix()
        if captured_relative_path not in bot_golden.SECRET_RELATIVE_PATHS and not captured_file_path.name.endswith(".py"):
            (data_dir / captured_relative_path).parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(["cp", "-cp", str(captured_file_path), str(data_dir / captured_relative_path)], check=True)
    for secret_relative_path in bot_golden.SECRET_RELATIVE_PATHS:
        (data_dir / secret_relative_path).unlink(missing_ok=True)
    print(f"захват данных: {data_dir} ({sum(1 for data_path in data_dir.rglob('*') if data_path.is_file())} файлов)", flush=True)

    # Время всех прогонов заморожено на моменте, когда данные сняты.
    frozen_timestamp = float(int(time.time()))
    manifest = {"frozen_at": frozen_timestamp, "steps": JOB_STEPS, "excluded_steps": EXCLUDED_STEPS,
                "secrets_excluded": bot_golden.SECRET_RELATIVE_PATHS, "bingx_name_prefixes_excluded": BINGX_DATA_NAME_PREFIXES}
    (capture_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"время прогонов (заморожено, UTC): {datetime.fromtimestamp(frozen_timestamp, timezone.utc):%Y-%m-%d %H:%M:%S}", flush=True)

    # Запись сети: каждый шаг один раз с настоящими запросами данных; результат — <cap>/record_run.
    return _run_all_steps("record", capture_dir, capture_dir / "record_run", None)


# ─────────────────────────────────────────────────────────────
# Сверка
# ─────────────────────────────────────────────────────────────
COMPARED_TOP_FILES = ["network_misses.txt", "blocked.txt"]
COMPARED_SUBDIRS = ["result"]

# Файлы результата, которые не сверяются: путь внутри папки прогона → причина. Пусто — сверяется всё.
NOT_COMPARED = {}


def _compared_relative_paths(out_dir: Path) -> set[str]:
    compared_relative_paths = {top_file for top_file in COMPARED_TOP_FILES if (out_dir / top_file).exists()}
    for compared_subdir in COMPARED_SUBDIRS:
        for walk_dir, _walk_subdirs, walk_file_names in os.walk(out_dir / compared_subdir):
            for walk_file_name in walk_file_names:
                compared_relative_paths.add((Path(walk_dir) / walk_file_name).relative_to(out_dir).as_posix())
    return compared_relative_paths - set(NOT_COMPARED)


def compare(left_out_dir: Path, right_out_dir: Path) -> int:
    sys.path.insert(0, str(STAND_FILE.parent))
    import bot_golden

    compared_relative_paths = _compared_relative_paths(left_out_dir) | _compared_relative_paths(right_out_dir)
    differences = []
    for compared_relative_path in sorted(compared_relative_paths):
        left_path, right_path = left_out_dir / compared_relative_path, right_out_dir / compared_relative_path
        if not left_path.exists() or not right_path.exists():
            differences.append(f"{compared_relative_path}: есть только в {'B' if not left_path.exists() else 'A'}")
            continue
        left_bytes, right_bytes = left_path.read_bytes(), right_path.read_bytes()
        if left_bytes != right_bytes:
            differences.append(f"{compared_relative_path}: {bot_golden._describe_difference(left_bytes, right_bytes)}")
    for not_compared_path, not_compared_reason in NOT_COMPARED.items():
        print(f"не сверяется: {not_compared_path} — {not_compared_reason}")
    if not differences:
        print(f"совпадает ({len(compared_relative_paths)} файлов)")
        return 0
    print(f"РАСХОЖДЕНИЙ: {len(differences)} из {len(compared_relative_paths)} файлов")
    for difference in differences[:bot_golden.MAX_REPORTED_DIFFERENCES]:
        print(f"- {difference}")
    return 1


def main() -> int:
    argument_parser = argparse.ArgumentParser(description="стенд сверки шагов прогона «до/после» (REFACTOR_PLAN, Ш1е)")
    argument_parser.add_argument("--capture", type=Path, help="снять данные и запись сети в новую папку")
    argument_parser.add_argument("--run", type=Path, help="папка захвата для прогона")
    argument_parser.add_argument("--out", type=Path, help="папка результата прогона (новая)")
    argument_parser.add_argument("--code-rev", help="код из коммита (git archive), по умолчанию — рабочее дерево")
    argument_parser.add_argument("--compare", type=Path, nargs=2, help="две папки прогона")
    parsed_arguments = argument_parser.parse_args()
    if parsed_arguments.capture:
        return capture(parsed_arguments.capture.resolve())
    if parsed_arguments.run:
        if not parsed_arguments.out:
            argument_parser.error("--run требует --out")
        return _run_all_steps("replay", parsed_arguments.run.resolve(), parsed_arguments.out.resolve(), parsed_arguments.code_rev)
    if parsed_arguments.compare:
        return compare(*[compare_dir.resolve() for compare_dir in parsed_arguments.compare])
    argument_parser.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
