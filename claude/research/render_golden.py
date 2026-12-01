"""СТЕНД СВЕРКИ СТРАНИЦ (01.12, шаг 1 claude/research/MVC_PLAN.md).

Собирает все страницы из одного замороженного снимка данных и сравнивает две сборки («до» и «после» шага выноса
логики) ПОБАЙТНО. Код страниц не меняет; в корень проекта и в output/ не пишет; сеть закрыта.

    .venv/bin/python claude/research/render_golden.py --capture <cap>
    .venv/bin/python claude/research/render_golden.py --render <cap> --out <outA> [--code-rev <коммит>]
    .venv/bin/python claude/research/render_golden.py --compare <outA> <outB>
    .venv/bin/python claude/research/render_golden.py --shots <outA> --capture-dir <cap>

Вход прогона кладёт run.py под RENDER_GOLDEN_DUMP=1: output/render_golden_input.pkl ((candidates, snapshot) до
build_pages) и output/render_golden_klines.pkl (кэш запросов прогона после сборки страниц).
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
SITE_DIR = Path(__file__).resolve().parent / "render_golden_site"

# Папки кода (02.12, Ш1а) — читаются из project_paths.DIRS САМОГО проверяемого кода (рабочее дерево или --code-rev),
# без копии списка: новая папка в DIRS сразу видна стенду. Их .py и .py корня кладутся поверх клона данных;
# .py из снимка данных удаляются. Нет project_paths.py (код до 01.12) — папок нет, только корень.
def _code_dirs(code_root: Path) -> list[str]:
    import ast
    project_paths_file = code_root / "project_paths.py"
    if not project_paths_file.exists():
        return []
    for module_node in ast.parse(project_paths_file.read_text(encoding="utf-8")).body:
        if isinstance(module_node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == "DIRS"
                                                       for target in module_node.targets):
            return list(ast.literal_eval(module_node.value))
    raise SystemExit(f"в {project_paths_file} нет DIRS = [...] — стенд не знает папок кода")

NO_INPUT_MESSAGE = "нет входа: перезапустите run.py с RENDER_GOLDEN_DUMP=1"
INPUT_PICKLE_NAME = "render_golden_input.pkl"
NETWORK_PICKLE_NAME = "render_golden_klines.pkl"

# ─────────────────────────────────────────────────────────────
# Захват: клон APFS всего проекта
# ─────────────────────────────────────────────────────────────
# Не клонируются: история, окружение, архив модулей.
CAPTURE_EXCLUDED_TOP = {".git", ".venv", "archive", "__pycache__", ".DS_Store"}
# Ключи бирж и рассылок: сборки их не читают, в песочнице их нет.
SECRET_RELATIVE_PATHS = ["bingx_config.json", "cryptoquant_config.json", "config/telegram_config.json",
                         "config/email_config.json", "config/telegram_subscribers.json"]
# Журналы крупнее TAIL_BYTES — хвостом TAIL_BYTES от начала строки (queue_log 1.3 ГБ, liq_log, depth_events,
# bingx_orders). Хвост снимается один раз в захвате — «до» и «после» читают один и тот же файл.
TAIL_BYTES = 200_000_000


def _cut_to_tail(file_path: Path, tail_bytes: int) -> None:
    with open(file_path, "rb") as source_file:
        source_file.seek(file_path.stat().st_size - tail_bytes)
        tail_data = source_file.read()
    file_path.unlink()
    file_path.write_bytes(tail_data[tail_data.index(b"\n") + 1:])


def _remove_code(tree_root: Path) -> None:
    for code_file_path in list(tree_root.glob("*.py")) + [code_path for code_dir in _code_dirs(tree_root)
                                                           for code_path in (tree_root / code_dir).glob("*.py")]:
        code_file_path.unlink()
    for pycache_dir in list(tree_root.rglob("__pycache__")):
        shutil.rmtree(pycache_dir)


def _flow_coins(data_dir: Path) -> list[str]:
    """Три монеты для рисунков потока: первые и очередь near_move по порядку, у которых есть архив cq_v2/<монета>.json."""
    near_move = json.loads((data_dir / "output" / "near_move.json").read_text(encoding="utf-8"))
    queue_symbols = list(near_move.get("first") or []) + [
        queue_item if isinstance(queue_item, str) else queue_item.get("sym") for queue_item in near_move.get("queue") or []]
    flow_coins = []
    for queue_symbol in queue_symbols:
        flow_coin = str(queue_symbol).upper().removesuffix("USDT").lower()
        if flow_coin not in flow_coins and (data_dir / "cq_v2" / f"{flow_coin}.json").exists():
            flow_coins.append(flow_coin)
    return flow_coins[:3]


def capture(capture_dir: Path) -> None:
    import pickle

    data_dir = capture_dir / "data"
    if capture_dir.exists():
        raise SystemExit(f"захват уже есть: {capture_dir} — возьмите новую папку")
    data_dir.mkdir(parents=True)
    for top_entry in sorted(REAL_ROOT.iterdir()):
        if top_entry.name not in CAPTURE_EXCLUDED_TOP:
            subprocess.run(["cp", "-cpR", str(top_entry), str(data_dir / top_entry.name)], check=True)
    for secret_relative_path in SECRET_RELATIVE_PATHS:
        (data_dir / secret_relative_path).unlink(missing_ok=True)
    _remove_code(data_dir)
    tailed_files = {}
    for data_file_path in sorted((data_dir / "output").iterdir()):
        if data_file_path.suffix in (".jsonl", ".log") and data_file_path.stat().st_size > TAIL_BYTES:
            full_size = data_file_path.stat().st_size
            _cut_to_tail(data_file_path, TAIL_BYTES)
            tailed_files[f"output/{data_file_path.name}"] = {"size": full_size, "tail_bytes": data_file_path.stat().st_size}

    frozen_iso = json.loads((data_dir / "output" / "latest.json").read_text(encoding="utf-8"))["timestamp"]
    for pickle_name in (INPUT_PICKLE_NAME, NETWORK_PICKLE_NAME):
        if (data_dir / "output" / pickle_name).exists():
            shutil.move(data_dir / "output" / pickle_name, capture_dir / pickle_name)
    if (capture_dir / INPUT_PICKLE_NAME).exists():
        with open(capture_dir / INPUT_PICKLE_NAME, "rb") as input_pickle_file:
            frozen_iso = pickle.load(input_pickle_file)[1].timestamp

    manifest = {"frozen_at": frozen_iso, "input_pickle": (capture_dir / INPUT_PICKLE_NAME).exists(),
                "network_pickle": (capture_dir / NETWORK_PICKLE_NAME).exists(),
                "flow_coins": _flow_coins(data_dir), "tailed": tailed_files}
    (capture_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"захват: {data_dir}")
    print(f"  время сборки (заморожено): {frozen_iso}")
    print(f"  поток: {', '.join(manifest['flow_coins'])}")
    for tailed_name, tailed_info in tailed_files.items():
        print(f"  хвост {tailed_name}: {tailed_info['tail_bytes']} из {tailed_info['size']} байт")
    if not manifest["input_pickle"]:
        print(f"  {NO_INPUT_MESSAGE} (соберутся только intro, accuracy, journal, book, flow)")
    elif not manifest["network_pickle"]:
        print(f"  нет записи сети ({NETWORK_PICKLE_NAME}): любой запрос сборки — провал стенда")


# ─────────────────────────────────────────────────────────────
# Сборка: родитель
# ─────────────────────────────────────────────────────────────
def _code_source(out_dir: Path, code_revision: str | None) -> Path:
    if code_revision is None:
        return REAL_ROOT
    code_source_dir = out_dir / "code_src"
    code_source_dir.mkdir()
    git_archive = subprocess.run(["git", "-C", str(REAL_ROOT), "archive", code_revision], check=True, capture_output=True)
    subprocess.run(["tar", "-x", "-C", str(code_source_dir)], input=git_archive.stdout, check=True)
    return code_source_dir


def _copy_code(code_source_dir: Path, sandbox_root: Path, code_dirs: list[str]) -> set[str]:
    code_relative_paths = set()
    code_source_paths = list(code_source_dir.glob("*.py"))
    for code_dir in code_dirs:
        code_source_paths += list((code_source_dir / code_dir).glob("*.py"))
    for code_source_path in code_source_paths:
        code_relative_path = code_source_path.relative_to(code_source_dir).as_posix()
        (sandbox_root / code_relative_path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(code_source_path, sandbox_root / code_relative_path)
        code_relative_paths.add(code_relative_path)
    return code_relative_paths


def _collect_writes(capture_data_dir: Path, sandbox_root: Path, code_relative_paths: set[str], writes_dir: Path) -> list[str]:
    """Итог записей сборки по содержимому: новые и изменённые файлы песочницы против снимка.

    Файл, к которому только дописали в конец (журналы .jsonl), кладётся дописанным куском — <имя>.appended.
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
        target_path = writes_dir / sandbox_relative_path
        if captured_file_path.exists():
            captured_bytes = captured_file_path.read_bytes()
            if captured_bytes == sandbox_bytes:
                continue
            if sandbox_bytes.startswith(captured_bytes):
                target_path = writes_dir / (sandbox_relative_path + ".appended")
                sandbox_bytes = sandbox_bytes[len(captured_bytes):]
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


def _merge_audit(out_dir: Path) -> dict:
    merged_audit = {"reads": set(), "missing": set(), "writes": set(), "outside_reads": set(), "blocked": [], "network_misses": []}
    for audit_file_path in sorted((out_dir / "audit").glob("*.json")):
        process_audit = json.loads(audit_file_path.read_text(encoding="utf-8"))
        for audit_key, audit_value in process_audit.items():
            if isinstance(merged_audit[audit_key], set):
                merged_audit[audit_key] |= set(audit_value)
            else:
                merged_audit[audit_key] += audit_value
    shutil.rmtree(out_dir / "audit")
    return merged_audit


def render(capture_dir: Path, out_dir: Path, code_revision: str | None) -> int:
    capture_dir = capture_dir.resolve()
    out_dir = out_dir.resolve()
    if out_dir.exists():
        raise SystemExit(f"папка сборки уже есть: {out_dir} — возьмите новую")
    out_dir.mkdir(parents=True)
    sandbox_root = out_dir / "root"
    # Свежий клон снимка на КАЖДУЮ сборку: запись песочницы (verdict_log, stars.json, flow_watch) снимок не меняет.
    subprocess.run(["cp", "-cpR", str(capture_dir / "data"), str(sandbox_root)], check=True)
    code_source_dir = _code_source(out_dir, code_revision)
    code_dirs = _code_dirs(code_source_dir)
    code_relative_paths = _copy_code(code_source_dir, sandbox_root, code_dirs)
    manifest = json.loads((capture_dir / "manifest.json").read_text(encoding="utf-8"))
    from datetime import datetime
    frozen_timestamp = datetime.fromisoformat(manifest["frozen_at"].replace("Z", "+00:00")).timestamp()
    # PYTHONHASHSEED=0 — порядок множеств строк одинаков; TZ=UTC — местное время не зависит от машины;
    # PYTHONPATH → render_golden_site/sitecustomize.py: заморозка, сеть, подпроцессы, аудит в КАЖДОМ процессе сборки.
    child_env = dict(os.environ, PYTHONHASHSEED="0", TZ="UTC", PYTHONDONTWRITEBYTECODE="1", PYTHONUNBUFFERED="1",
                     PYTHONPATH=str(SITE_DIR), GOLDEN_OUT_DIR=str(out_dir), GOLDEN_REAL_ROOT=str(REAL_ROOT),
                     GOLDEN_SANDBOX_ROOT=str(sandbox_root), GOLDEN_CODE_DIRS=",".join(code_dirs),
                     GOLDEN_FROZEN_AT=repr(frozen_timestamp))
    child_env.pop("RENDER_GOLDEN_DUMP", None)
    child_process = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--_child", str(capture_dir), str(out_dir)],
                                   cwd=sandbox_root, env=child_env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    # Лог сборки — часть сверки: пути песочницы и папки сборки заменены метками, остальное как есть.
    build_log = child_process.stdout.replace(str(sandbox_root), "<ROOT>").replace(str(out_dir), "<OUT>")
    (out_dir / "log.txt").write_text(build_log, encoding="utf-8")
    print(build_log, end="")

    merged_audit = _merge_audit(out_dir)
    (out_dir / "written_files.txt").write_text("\n".join(sorted(merged_audit["writes"])) + "\n", encoding="utf-8")
    (out_dir / "reads.txt").write_text("\n".join(sorted(merged_audit["reads"])) + "\n", encoding="utf-8")
    (out_dir / "missing.txt").write_text("\n".join(sorted(merged_audit["missing"])) + "\n", encoding="utf-8")
    (out_dir / "network_misses.txt").write_text("".join(network_miss + "\n" for network_miss in merged_audit["network_misses"]),
                                                encoding="utf-8")
    problems = []
    capture_gap_paths = sorted(missing_path for missing_path in merged_audit["missing"]
                               if not missing_path.endswith(".py") and (REAL_ROOT / missing_path).exists())
    for problem_name, problem_items in (("capture_gaps", capture_gap_paths),
                                        ("outside_reads", sorted(merged_audit["outside_reads"])),
                                        ("blocked", merged_audit["blocked"]),
                                        ("network_misses", merged_audit["network_misses"])):
        if problem_items:
            (out_dir / f"{problem_name}.txt").write_text("\n".join(problem_items) + "\n", encoding="utf-8")
            problems.append(f"{problem_name}: {len(problem_items)} → {out_dir / (problem_name + '.txt')}")

    written_relative_paths = _collect_writes(capture_dir / "data", sandbox_root, code_relative_paths, out_dir / "writes")
    print(f"записано в этой сборке (аудит): {len(merged_audit['writes'])} → {out_dir / 'written_files.txt'}")
    print(f"изменилось против снимка: {len(written_relative_paths)} → {out_dir / 'writes'}")
    for written_relative_path in written_relative_paths:
        print(f"  {written_relative_path}")
    for problem in problems:
        print(f"ПРОВАЛ СТЕНДА — {problem}")
    return 1 if problems or child_process.returncode else 0


# ─────────────────────────────────────────────────────────────
# Сборка: ребёнок (cwd = песочница, sitecustomize уже заморозил время и закрыл сеть)
# ─────────────────────────────────────────────────────────────
# Вторая сборка в том же процессе — на час позже, на тех же данных: ловит кэши модулей (KLINES_CACHE, _BG_CACHE
# render_accuracy), которые переживают сборку.
BUILD_ROUNDS = ((1, 0), (2, 3600))


def _child(capture_dir: Path, out_dir: Path) -> int:
    import pickle
    import traceback

    import sitecustomize

    sandbox_root = Path.cwd()
    manifest = json.loads((capture_dir / "manifest.json").read_text(encoding="utf-8"))
    frozen_timestamp = float(os.environ["GOLDEN_FROZEN_AT"])

    import project_paths  # noqa: F401
    from core_binance import KLINES_CACHE
    network_pickle_path = capture_dir / NETWORK_PICKLE_NAME
    if network_pickle_path.exists():
        with open(network_pickle_path, "rb") as network_pickle_file:
            KLINES_CACHE._data.update(pickle.load(network_pickle_file))
    from core_config import REPORT_PATH
    from core_http import log
    from sources_storage import write_atomic

    part_results = {}

    def run_part(part_name, part_function):
        try:
            part_function()
            part_results[part_name] = "ok"
        except Exception as part_error:  # noqa: BLE001 — сбой части пишется в parts.json и сверяется как результат
            part_results[part_name] = f"{type(part_error).__name__}: {part_error}"
            print(f"[стенд] {part_name}: {traceback.format_exc()}")

    input_pickle_path = capture_dir / INPUT_PICKLE_NAME
    if not input_pickle_path.exists():
        print(NO_INPUT_MESSAGE)

    def run_sandbox_script(script_arguments):
        script_process = subprocess.run([sys.executable] + script_arguments, capture_output=True, text=True)
        print(f"[стенд] {' '.join(script_arguments[:3])} → код {script_process.returncode}")
        print(script_process.stdout + script_process.stderr, end="")
        if script_process.returncode != 0:
            raise RuntimeError(f"код возврата {script_process.returncode}")

    for round_number, round_offset_seconds in BUILD_ROUNDS:
        sitecustomize.set_frozen(frozen_timestamp + round_offset_seconds)
        print(f"[стенд] сборка {round_number}: время +{round_offset_seconds} с")
        round_pages_dir = out_dir / "pages" / f"round{round_number}"
        round_pages_dir.mkdir(parents=True)
        pages = {}

        # Как run.render_report: build_pages → интро → точность → запись документов → журнал подпроцессом.
        if input_pickle_path.exists():
            def build_main_pages():
                from render_page import build_pages
                with open(input_pickle_path, "rb") as input_pickle_file:
                    input_candidates, input_snapshot = pickle.load(input_pickle_file)
                pages.update(build_pages(input_candidates, input_snapshot))
            run_part(f"r{round_number}.build_pages", build_main_pages)
        else:
            part_results[f"r{round_number}.build_pages"] = NO_INPUT_MESSAGE

        def build_intro():
            from render_intro import render_intro
            pages["intro.html"] = render_intro()

        def build_accuracy():
            from render_accuracy import render_accuracy
            pages["accuracy.html"] = render_accuracy()

        run_part(f"r{round_number}.intro", build_intro)
        run_part(f"r{round_number}.accuracy", build_accuracy)
        for page_name, page_html in pages.items():
            write_atomic(REPORT_PATH if page_name == "index.html" else REPORT_PATH.parent / page_name, page_html)

        def build_journal():
            # Как run.py: render/render_journal.py --out <каталог отчёта>/journal.html подпроцессом.
            run_sandbox_script([str(sandbox_root / "render" / "render_journal.py"), "--out", str(REPORT_PATH.parent / "journal.html")])
            log("→ Журнал прогнозов: собран")

        def build_book():
            # Как fast_state: отдельный процесс, render_book.render_book() → book.html через .tmp и replace.
            run_sandbox_script(["-c", "import project_paths, render_book\n"
                                      "from core_config import BASE_DIR\n"
                                      "book_path = BASE_DIR / 'book.html'; tmp_path = book_path.with_suffix('.tmp')\n"
                                      "tmp_path.write_text(render_book.render_book(), encoding='utf-8'); tmp_path.replace(book_path)"])

        run_part(f"r{round_number}.journal", build_journal)
        run_part(f"r{round_number}.book", build_book)

        # Поток — как run.py: make_flow.py --coin <монета> --archive cq_v2 --svg-out output/flow/<монета>.svg;
        # первая монета ещё и страницей flow.html.
        for flow_coin_index, flow_coin in enumerate(manifest["flow_coins"]):
            flow_arguments = [str(sandbox_root / "render" / "make_flow.py"), "--coin", flow_coin,
                              "--archive", str(sandbox_root / "cq_v2"),
                              "--svg-out", str(sandbox_root / "output" / "flow" / f"{flow_coin}.svg")]
            if flow_coin_index == 0:
                flow_arguments += ["--page-out", str(sandbox_root / "flow.html")]
            run_part(f"r{round_number}.flow_{flow_coin}", lambda flow_arguments=flow_arguments: run_sandbox_script(flow_arguments))

        for page_name in sorted(set(pages) | {"journal.html", "book.html", "flow.html"}):
            page_path = REPORT_PATH if page_name == "index.html" else REPORT_PATH.parent / page_name
            shutil.copy2(page_path, round_pages_dir / page_name)

    (out_dir / "parts.json").write_text(json.dumps(part_results, ensure_ascii=False, indent=1), encoding="utf-8")
    print("[стенд] части:")
    for part_name, part_result in part_results.items():
        print(f"  {part_name}: {part_result}")
    return 0 if all(part_result in ("ok", NO_INPUT_MESSAGE) for part_result in part_results.values()) else 1


# ─────────────────────────────────────────────────────────────
# Сравнение: всё побайтно; JSON-блоки разбираются только чтобы назвать место расхождения
# ─────────────────────────────────────────────────────────────
JSON_SCRIPT_PATTERN = re.compile(r'<script\b[^>]*type="application/json"[^>]*>(.*?)</script>', re.S)
# JSON в присваиваниях внутри <script>: const D=… (render_accuracy), const BOOK=… (render_book).
JSON_ASSIGNMENT_PATTERN = re.compile(r"\bconst (D|BOOK)=(?=[\[{])")
COMPARED_FILES = ("parts.json", "log.txt", "written_files.txt", "network_misses.txt")
MAX_REPORTED_DIFFERENCES = 10


def _split_html(html_text: str) -> tuple[str, list]:
    """HTML → (текст с метками на месте JSON-блоков, список разобранных JSON-блоков)."""
    json_spans = [(json_script_match.start(1), json_script_match.end(1))
                  for json_script_match in JSON_SCRIPT_PATTERN.finditer(html_text)]
    json_decoder = json.JSONDecoder()
    for json_assignment_match in JSON_ASSIGNMENT_PATTERN.finditer(html_text):
        _json_value, json_end = json_decoder.raw_decode(html_text, json_assignment_match.end())
        json_spans.append((json_assignment_match.end(), json_end))
    html_parts, json_blocks, last_end = [], [], 0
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
    if json.dumps(left_value, ensure_ascii=False) != json.dumps(right_value, ensure_ascii=False):
        return f"{object_path}: {json.dumps(left_value, ensure_ascii=False)[:200]} ≠ {json.dumps(right_value, ensure_ascii=False)[:200]}"
    return None


def _text_difference(left_text: str, right_text: str) -> str:
    difference_position = next((char_index for char_index, (left_char, right_char) in enumerate(zip(left_text, right_text))
                                if left_char != right_char), min(len(left_text), len(right_text)))
    fragment_start = max(0, difference_position - 200)
    return (f"символ {difference_position} (длина {len(left_text)} / {len(right_text)})\n"
            f"    A: …{left_text[fragment_start:difference_position + 200]!r}…\n"
            f"    B: …{right_text[fragment_start:difference_position + 200]!r}…")


def _describe_difference(left_path: Path, right_path: Path) -> str:
    """Файлы уже разошлись побайтно — где именно: путь в JSON-блоке или фрагмент текста ±200 символов."""
    left_text = left_path.read_bytes().decode(errors="replace")
    right_text = right_path.read_bytes().decode(errors="replace")
    if left_path.suffix == ".html":
        left_html, left_blocks = _split_html(left_text)
        right_html, right_blocks = _split_html(right_text)
        if left_html != right_html:
            return f"HTML вне JSON: {_text_difference(left_html, right_html)}"
        if len(left_blocks) != len(right_blocks):
            return f"JSON-блоков {len(left_blocks)} ≠ {len(right_blocks)}"
        for block_index, (left_block, right_block) in enumerate(zip(left_blocks, right_blocks)):
            block_difference = _first_object_difference(left_block, right_block, f"JSON{block_index}")
            if block_difference:
                return block_difference
    if left_path.suffix == ".json":
        object_difference = _first_object_difference(json.loads(left_text), json.loads(right_text), "$")
        if object_difference:
            return object_difference
    return _text_difference(left_text, right_text)


def compare(left_out_dir: Path, right_out_dir: Path) -> int:
    compared_relative_paths = set(COMPARED_FILES)
    for compared_subdir in ("pages", "writes"):
        for out_dir in (left_out_dir, right_out_dir):
            compared_relative_paths |= {compared_path.relative_to(out_dir).as_posix()
                                        for compared_path in (out_dir / compared_subdir).rglob("*") if compared_path.is_file()}
    differences = []
    for out_label, out_dir in (("A", left_out_dir), ("B", right_out_dir)):
        if (out_dir / "network_misses.txt").read_text(encoding="utf-8").strip():
            differences.append(f"{out_label}: запросы мимо записи сети — {out_dir / 'network_misses.txt'}")
    for compared_relative_path in sorted(compared_relative_paths):
        left_path, right_path = left_out_dir / compared_relative_path, right_out_dir / compared_relative_path
        if not left_path.exists() or not right_path.exists():
            differences.append(f"{compared_relative_path}: есть только в {'B' if not left_path.exists() else 'A'}")
        elif left_path.read_bytes() != right_path.read_bytes():
            differences.append(f"{compared_relative_path}: {_describe_difference(left_path, right_path)}")
    if not differences:
        print(f"совпадает ({len(compared_relative_paths)} файлов побайтно)")
        return 0
    print(f"РАСХОЖДЕНИЙ: {len(differences)}")
    for difference in differences[:MAX_REPORTED_DIFFERENCES]:
        print(f"- {difference}")
    return 1


# ─────────────────────────────────────────────────────────────
# Скриншоты (вспомогательная проверка; решает побайтная сверка)
# ─────────────────────────────────────────────────────────────
CHROME_PATH = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

# Первый скрипт страницы: Date на замороженном моменте сборки, Math.random с затравкой — частицы и «сейчас»
# одинаковы между снимками. Вставляется только в копии shots/_pages/, страницы сборки не трогает.
SHOT_FREEZE_SCRIPT = """<script>(function(){var T=%d,R=Date;function D(){if(!(this instanceof D))return new R(T).toString();
return arguments.length?new (Function.prototype.bind.apply(R,[null].concat([].slice.call(arguments))))():new R(T);}
D.prototype=R.prototype;D.now=function(){return T;};D.UTC=R.UTC;D.parse=R.parse;window.Date=D;
var s=1;Math.random=function(){s=(s*16807)%%2147483647;return (s-1)/2147483646;};})();</script>"""


def _coin_shot_tickers(coin_page_path: Path, capture_dir: Path) -> list[tuple[str, str]]:
    """coin.html#<ТИКЕР>: первая очереди, одна из недельной очереди, одна без данных (нет истории и быстрого слоя)."""
    coin_data = _split_html(coin_page_path.read_text(encoding="utf-8"))[1][0]
    star_tickers = [str(coin_star.get("t") or "").upper() for coin_star in coin_data["stars"]]
    shot_tickers = [("first", next((first_symbol.removesuffix("USDT") for first_symbol in coin_data.get("firsts") or []
                                    if first_symbol.removesuffix("USDT") in star_tickers), star_tickers[0]))]
    queue_week_path = capture_dir / "data" / "output" / "queue_week_tg.json"
    week_symbols = list((json.loads(queue_week_path.read_text(encoding="utf-8")).get("coins") or {})) if queue_week_path.exists() else []
    week_ticker = next((week_symbol.removesuffix("USDT") for week_symbol in week_symbols
                        if week_symbol.removesuffix("USDT") in star_tickers), None)
    if week_ticker:
        shot_tickers.append(("week", week_ticker))
    no_data_ticker = next((star_ticker for star_ticker in star_tickers
                           if not (coin_data.get("hist") or {}).get(star_ticker)
                           and not (coin_data.get("fast") or {}).get(star_ticker + "USDT")), None)
    if no_data_ticker:
        shot_tickers.append(("nodata", no_data_ticker))
    return shot_tickers


def shots(out_dir: Path, capture_dir: Path) -> int:
    from datetime import datetime
    out_dir = out_dir.resolve()
    shots_dir = out_dir / "shots"
    # Копии страниц со скриптом заморозки кладутся в клон снимка рядом с теми же файлами, что у живой страницы
    # (фон, fast_site); клон отдельный от песочницы сборки, чтобы не менять её содержимое после сверки записей.
    shot_root = shots_dir / "_root"
    shots_dir.mkdir()
    subprocess.run(["cp", "-cpR", str(capture_dir / "data"), str(shot_root)], check=True)
    manifest = json.loads((capture_dir / "manifest.json").read_text(encoding="utf-8"))
    frozen_ms = int(datetime.fromisoformat(manifest["frozen_at"].replace("Z", "+00:00")).timestamp() * 1000)
    freeze_script = SHOT_FREEZE_SCRIPT % frozen_ms
    shot_targets = []
    for page_path in sorted((out_dir / "pages" / "round1").glob("*.html")):
        shot_copy_path = shot_root / page_path.name
        page_text = page_path.read_text(encoding="utf-8")
        head_match = re.search(r"<head[^>]*>", page_text, re.I)
        insert_position = head_match.end() if head_match else 0
        shot_copy_path.write_text(page_text[:insert_position] + freeze_script + page_text[insert_position:], encoding="utf-8")
        shot_targets.append((page_path.stem, shot_copy_path.as_uri()))
        if page_path.name == "coin.html":
            for shot_kind, shot_ticker in _coin_shot_tickers(page_path, capture_dir):
                shot_targets.append((f"coin_{shot_kind}_{shot_ticker}", f"{shot_copy_path.as_uri()}#{shot_ticker}"))
    chrome_profile_dir = shots_dir / "_chrome_profile"
    for shot_name, shot_url in shot_targets:
        shot_path = shots_dir / f"{shot_name}.png"
        # --host-resolver-rules: ни одно внешнее имя не разрешается — сеть закрыта (шрифты Google не грузятся).
        # --allow-file-access-from-files: flow.html берёт output/flow/<монета>.svg запросом, по file:// без флага пусто.
        subprocess.run([CHROME_PATH, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--window-size=1600,1000",
                        "--virtual-time-budget=4000", f"--user-data-dir={chrome_profile_dir}", "--allow-file-access-from-files",
                        "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost", f"--screenshot={shot_path}", shot_url],
                       check=True, capture_output=True)
        print(f"  {shot_path}")
    shutil.rmtree(chrome_profile_dir)
    shutil.rmtree(shot_root)
    return 0


def main() -> int:
    if len(sys.argv) == 4 and sys.argv[1] == "--_child":
        return _child(Path(sys.argv[2]), Path(sys.argv[3]))
    argument_parser = argparse.ArgumentParser(description="стенд сверки страниц (MVC_PLAN, шаг 1)")
    argument_parser.add_argument("--capture", type=Path, help="снять снимок данных в новую папку")
    argument_parser.add_argument("--render", type=Path, help="папка снимка для сборки")
    argument_parser.add_argument("--out", type=Path, help="папка результата сборки (новая)")
    argument_parser.add_argument("--code-rev", help="код из коммита (git archive), по умолчанию — рабочее дерево")
    argument_parser.add_argument("--compare", type=Path, nargs=2, help="две папки сборки")
    argument_parser.add_argument("--shots", type=Path, help="папка сборки для скриншотов")
    argument_parser.add_argument("--capture-dir", type=Path, help="снимок (для --shots)")
    parsed_arguments = argument_parser.parse_args()
    if parsed_arguments.capture:
        capture(parsed_arguments.capture.resolve())
        return 0
    if parsed_arguments.render:
        if not parsed_arguments.out:
            argument_parser.error("--render требует --out")
        return render(parsed_arguments.render, parsed_arguments.out, parsed_arguments.code_rev)
    if parsed_arguments.compare:
        return compare(*[compare_dir.resolve() for compare_dir in parsed_arguments.compare])
    if parsed_arguments.shots:
        if not parsed_arguments.capture_dir:
            argument_parser.error("--shots требует --capture-dir")
        return shots(parsed_arguments.shots, parsed_arguments.capture_dir.resolve())
    argument_parser.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
