"""ОКРУЖЕНИЕ СБОРКИ СТЕНДА СВЕРКИ (01.12, claude/research/render_golden.py).

Грузится при старте КАЖДОГО процесса Python сборки (стенд кладёт эту папку в PYTHONPATH): и сборки страниц,
и подпроцессов, которые зовёт сборка (render_journal.py, make_flow.py, книга). Работает только при GOLDEN_OUT_DIR
в окружении. Делает до импорта модулей проекта:
- sys.path: только песочница (cwd) и её папки кода, настоящий корень и его папки убраны (пакеты .venv остаются);
- время заморожено на GOLDEN_FROZEN_AT (секунды UTC): time.time/time_ns/gmtime/localtime/ctime/strftime, sleep — no-op,
  datetime.now/utcnow/today, date.today; set_frozen() двигает его внутри процесса;
- random.seed(0);
- сеть: сокет закрыт; каждая попытка — в журнал network_misses (стенд считает её провалом);
- подпроцессы: Python-скрипт песочницы запускается по-настоящему, всё прочее (say, afconvert, git) — no-op;
- аудит файлов: запись вне песочницы и папки сборки — PermissionError; все записи, чтения, отсутствующие пути
  и чтения настоящего корня — в <GOLDEN_OUT_DIR>/audit/<pid>.json при выходе процесса.
"""
from __future__ import annotations

import os

GOLDEN_OUT_DIR = os.environ.get("GOLDEN_OUT_DIR")

if GOLDEN_OUT_DIR:
    import atexit
    import datetime as datetime_module
    import json
    import random
    import socket
    import subprocess
    import sys
    import time

    REAL_ROOT_TEXT = os.environ["GOLDEN_REAL_ROOT"].rstrip(os.sep) + os.sep
    VENV_ROOT_TEXT = REAL_ROOT_TEXT + ".venv" + os.sep
    # Сам стенд (render_golden.py, эта папка) читается из настоящего корня — это не утечка данных.
    STAND_PATH_PREFIX = REAL_ROOT_TEXT + os.path.join("claude", "research", "render_golden")
    SANDBOX_ROOT_TEXT = os.environ["GOLDEN_SANDBOX_ROOT"].rstrip(os.sep) + os.sep
    OUT_DIR_TEXT = GOLDEN_OUT_DIR.rstrip(os.sep) + os.sep
    CODE_DIRS = os.environ["GOLDEN_CODE_DIRS"].split(",")

    # ── sys.path
    sys.path[:] = [sys_path_entry for sys_path_entry in sys.path
                   if not (os.path.realpath(sys_path_entry or os.getcwd()) + os.sep).startswith(REAL_ROOT_TEXT)
                   or (os.path.realpath(sys_path_entry) + os.sep).startswith(VENV_ROOT_TEXT)]
    sys.path[0:0] = [SANDBOX_ROOT_TEXT.rstrip(os.sep)] + [SANDBOX_ROOT_TEXT + code_dir for code_dir in CODE_DIRS]
    sys.dont_write_bytecode = True

    # ── время
    frozen_clock = {"timestamp": float(os.environ["GOLDEN_FROZEN_AT"])}

    def set_frozen(frozen_timestamp: float) -> None:
        frozen_clock["timestamp"] = float(frozen_timestamp)
        os.environ["GOLDEN_FROZEN_AT"] = repr(float(frozen_timestamp))

    real_gmtime, real_localtime, real_strftime, real_ctime = time.gmtime, time.localtime, time.strftime, time.ctime
    time.time = lambda: frozen_clock["timestamp"]
    time.time_ns = lambda: int(frozen_clock["timestamp"] * 1_000_000_000)
    time.gmtime = lambda seconds=None: real_gmtime(frozen_clock["timestamp"] if seconds is None else seconds)
    time.localtime = lambda seconds=None: real_localtime(frozen_clock["timestamp"] if seconds is None else seconds)
    time.ctime = lambda seconds=None: real_ctime(frozen_clock["timestamp"] if seconds is None else seconds)
    time.strftime = lambda time_format, time_tuple=None: real_strftime(
        time_format, real_localtime(frozen_clock["timestamp"]) if time_tuple is None else time_tuple)
    # Паузы (ретраи core_http после отказа сети) не ждут: время стоит, ожидание ничего не изменит.
    time.sleep = lambda _seconds: None

    class FrozenDateTime(datetime_module.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls.fromtimestamp(frozen_clock["timestamp"], tz)

        @classmethod
        def utcnow(cls):
            return cls.fromtimestamp(frozen_clock["timestamp"], datetime_module.timezone.utc).replace(tzinfo=None)

        @classmethod
        def today(cls):
            return cls.fromtimestamp(frozen_clock["timestamp"])

    class FrozenDate(datetime_module.date):
        @classmethod
        def today(cls):
            return cls.fromtimestamp(frozen_clock["timestamp"])

    datetime_module.datetime = FrozenDateTime
    datetime_module.date = FrozenDate

    random.seed(0)

    # ── журнал процесса
    audit_journal = {"reads": set(), "missing": set(), "writes": set(), "outside_reads": set(),
                     "blocked": [], "network_misses": []}
    audit_state = {"active": True}

    def record_network_miss(miss_description: str) -> None:
        audit_journal["network_misses"].append(miss_description)

    # ── сеть
    def refuse_network(*network_arguments, **_keyword_arguments):
        record_network_miss(f"socket {network_arguments[1:2]!r}")
        raise OSError("стенд: сеть запрещена")

    socket.socket.connect = refuse_network
    socket.socket.connect_ex = refuse_network
    socket.create_connection = refuse_network
    socket.getaddrinfo = refuse_network

    # ── подпроцессы
    real_subprocess_run = subprocess.run

    def is_sandbox_python(process_arguments) -> bool:
        return (isinstance(process_arguments, (list, tuple)) and len(process_arguments) >= 2
                and str(process_arguments[0]) == sys.executable
                and (str(process_arguments[1]) == "-c"
                     or os.path.abspath(str(process_arguments[1])).startswith(SANDBOX_ROOT_TEXT)))

    def golden_subprocess_run(process_arguments, *run_arguments, **run_keyword_arguments):
        if is_sandbox_python(process_arguments):
            return real_subprocess_run(process_arguments, *run_arguments, **run_keyword_arguments)
        empty_output = "" if run_keyword_arguments.get("text") or run_keyword_arguments.get("encoding") else b""
        return subprocess.CompletedProcess(process_arguments, 0, empty_output, empty_output)

    subprocess.run = golden_subprocess_run
    os.system = lambda _command: 0

    # ── аудит файлов
    WRITE_OPEN_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC

    def absolute_path_text(path_value):
        if isinstance(path_value, int):
            return None
        if isinstance(path_value, bytes):
            path_value = path_value.decode(errors="replace")
        return os.path.abspath(os.fspath(path_value))

    def check_write(path_text: str, event_name: str) -> None:
        if not (path_text.startswith(SANDBOX_ROOT_TEXT) or path_text.startswith(OUT_DIR_TEXT)):
            audit_journal["blocked"].append(f"{event_name} {path_text}")
            raise PermissionError(f"стенд: {event_name} вне песочницы запрещён: {path_text}")
        if path_text.startswith(SANDBOX_ROOT_TEXT) and "__pycache__" not in path_text:
            audit_journal["writes"].add(path_text[len(SANDBOX_ROOT_TEXT):])

    def audit_hook(event_name, event_arguments):
        if not audit_state["active"]:
            return
        if event_name == "open":
            path_text = absolute_path_text(event_arguments[0])
            if path_text is None:
                return
            open_mode, open_flags = event_arguments[1], event_arguments[2]
            is_write = (any(mode_char in open_mode for mode_char in "wax+") if isinstance(open_mode, str)
                        else bool((open_flags or 0) & WRITE_OPEN_FLAGS))
            if is_write:
                check_write(path_text, "open")
                return
            if path_text.startswith(SANDBOX_ROOT_TEXT):
                relative_path_text = path_text[len(SANDBOX_ROOT_TEXT):]
                if os.path.exists(path_text):
                    audit_journal["reads"].add(relative_path_text)
                elif "__pycache__" not in relative_path_text:
                    audit_journal["missing"].add(relative_path_text)
            elif path_text.startswith(REAL_ROOT_TEXT) and not path_text.startswith((VENV_ROOT_TEXT, STAND_PATH_PREFIX)):
                audit_journal["outside_reads"].add(path_text)
        elif event_name in ("os.rename", "os.link", "os.symlink"):
            for path_value in event_arguments[:2]:
                check_write(absolute_path_text(path_value), event_name)
        elif event_name in ("os.remove", "os.rmdir", "os.mkdir", "os.truncate"):
            if isinstance(event_arguments[0], (str, bytes, os.PathLike)):
                check_write(absolute_path_text(event_arguments[0]), event_name)
        elif event_name == "subprocess.Popen":
            if not is_sandbox_python(event_arguments[1]):
                audit_journal["blocked"].append(f"subprocess {event_arguments[1]!r}")
                raise PermissionError(f"стенд: подпроцесс запрещён: {event_arguments[1]!r}")

    sys.addaudithook(audit_hook)

    real_stat = os.stat

    def recording_stat(path_value, *stat_arguments, **stat_keyword_arguments):
        try:
            return real_stat(path_value, *stat_arguments, **stat_keyword_arguments)
        except FileNotFoundError:
            path_text = absolute_path_text(path_value)
            if audit_state["active"] and path_text is not None and path_text.startswith(SANDBOX_ROOT_TEXT) \
                    and "__pycache__" not in path_text:
                audit_journal["missing"].add(path_text[len(SANDBOX_ROOT_TEXT):])
            raise

    os.stat = recording_stat

    def dump_audit_journal() -> None:
        audit_state["active"] = False
        audit_dir = os.path.join(GOLDEN_OUT_DIR, "audit")
        os.makedirs(audit_dir, exist_ok=True)
        with open(os.path.join(audit_dir, f"{os.getpid()}.json"), "w", encoding="utf-8") as audit_file:
            json.dump({journal_key: sorted(journal_value) if isinstance(journal_value, set) else journal_value
                       for journal_key, journal_value in audit_journal.items()}, audit_file, ensure_ascii=False, indent=1)

    atexit.register(dump_audit_journal)
