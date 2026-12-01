"""СВЕРКА РАСКЛАДКИ МОДУЛЕЙ (01.12, рефакторинг этап 2).

Назначение: сверка раскладки после каждого шага этапа 2: каждое живое имя модуля находится ровно в одном месте и там,
где ожидается; без импорта модулей и без сети.

Что считается нормой: одно тело (в корне или в одной из папок project_paths.DIRS). Два тела под одним именем — ошибка.
Прокладка в корне (файл с `project_paths.shim(`) — ошибка: прокладки убраны 01.12 (этап 4), shim из project_paths удалён.

find_spec ищет имя при корне первым в sys.path: найден должен быть единственный файл этого имени.

Перенесённые файлы с `Path(__file__)`, `os.path.dirname(__file__)`, `parents[` печатаются предупреждением: в них
надо проверить корень данных. Это не ошибка.

Файл project_paths.pth (ставит `python project_paths.py`) должен лежать в purelib текущего интерпретатора и содержать
ровно корень и папки DIRS по порядку. site кладёт эти строки в конец sys.path, корень раньше папок: из чужой папки имя
находится в корне, а если в корне файла нет — в папке.

Имена модулей проекта не должны совпадать со стандартной библиотекой и с пакетами site-packages: папки из .pth стоят
после них в sys.path, и чужой модуль закрыл бы свой.

Пути запуска должны указывать на существующий файл (02.12, Ш1ж — во ВСЕХ файлах кода корня и папок DIRS):
строкой `"core/…py"`, `"screener/…py"`, `"bot/…py"`, `"render/…py"`, `"tools/…py"`; сборкой пути
`BASE_DIR / "render" / "x.py"` (и ROOT / …); в watchdog.py — корневые `"x.py"`.

ПРАВИЛО СЛОЁВ ПО ПАПКАМ (02.12, Ш1ж): ранг папки core 0 → screener (с jobs и sources) 1 → render и bot 2 → tools 3;
корневые входы — любой импорт. Модуль не импортирует модуль из папки старшего ранга (core не знает экраны, скринер не знает
бота и рендер). ХРАПОВИК: нарушения на день заведения — в LAYER_KNOWN (файл, импортируемое имя); список может только
уменьшаться: новое нарушение — ошибка, исчезнувшее — напоминание вычеркнуть.

Код выхода: 0 — чисто, 1 — есть ошибки.
"""
from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
import sysconfig
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import project_paths  # noqa: E402

SHIM_MARK = "project_paths.shim("
LAUNCH_PATH_PATTERN = re.compile(r"[\"']((?:core|screener|bot|render|tools)/[\w/]+\.py)[\"']")
# BASE_DIR / "render" / "render_journal.py" — сегменты в кавычках через «/» после имени корня
JOINED_PATH_PATTERN = re.compile(r"\b(?:BASE_DIR|ROOT)\s*((?:/\s*[\"'][\w.]+[\"']\s*)+)")
JOINED_SEGMENT_PATTERN = re.compile(r"[\"']([\w.]+)[\"']")
ROOT_SCRIPT_PATTERN = re.compile(r"[\"'](\w+\.py)[\"']")
LAYER_RANKS = {"core": 0, "screener": 1, "screener/jobs": 1, "screener/sources": 1, "render": 2, "bot": 2,
               "bot/bingx": 2, "tools": 3}
DATA_ROOT_PATTERN = re.compile(r"Path\(__file__\)|os\.path\.dirname\(__file__\)|parents\[")

# Нарушения слоёв на 02.12 (храповик: может только уменьшаться).
LAYER_KNOWN: set[tuple[str, str]] = {
    ("core/core_binance.py", "analytics_indicators"),
    ("core/send_brief_email.py", "forecast_diff"),
    ("core/send_brief_telegram.py", "cg_shot"),
    ("core/send_brief_telegram.py", "lab_pick_top"),
}


def collect_module_files() -> dict[str, list[Path]]:
    module_files_by_name: dict[str, list[Path]] = {}
    for root_module_file in sorted(ROOT.glob("*.py")):
        module_files_by_name.setdefault(root_module_file.stem, []).append(root_module_file)
    for module_dir in project_paths.DIRS:
        for dir_module_file in sorted((ROOT / module_dir).glob("*.py")):
            module_files_by_name.setdefault(dir_module_file.stem, []).append(dir_module_file)
    return module_files_by_name


def check_pth_file(layout_errors: list[str]) -> None:
    pth_file_path = Path(sysconfig.get_paths()["purelib"]) / "project_paths.pth"
    if not pth_file_path.exists():
        layout_errors.append(f"нет {pth_file_path} (поставить: {sys.executable} project_paths.py)")
        return
    pth_file_lines = pth_file_path.read_text(encoding="utf-8").splitlines()
    if pth_file_lines != project_paths.pth_lines():
        layout_errors.append(f"{pth_file_path}: строки не совпадают с корнем и DIRS project_paths")


def check_find_from_outside(layout_errors: list[str]) -> None:
    probe_result = subprocess.run(
        [sys.executable, "-c", "import importlib.util;print(importlib.util.find_spec('near_move').origin)"],
        cwd="/tmp", capture_output=True, text=True)
    found_origin_text = probe_result.stdout.strip()
    expected_origin_file = ROOT / "screener" / "jobs" / "near_move.py"
    if probe_result.returncode != 0 or Path(found_origin_text).resolve() != expected_origin_file:
        layout_errors.append(f"near_move из /tmp: find_spec даёт {found_origin_text or probe_result.stderr.strip()[-200:]}, "
                             f"ожидается {expected_origin_file.relative_to(ROOT)}")


def site_packages_top_names() -> set[str]:
    top_names: set[str] = set()
    for site_entry in Path(sysconfig.get_paths()["purelib"]).iterdir():
        if site_entry.name.endswith((".dist-info", ".egg-info", ".pth")) or site_entry.name == "__pycache__":
            continue
        if site_entry.is_dir():
            top_names.add(site_entry.name)
        elif site_entry.suffix in (".py", ".so", ".pyd"):
            top_names.add(site_entry.name.split(".")[0])
    return top_names


def check_name_clashes(module_names: list[str], layout_errors: list[str]) -> None:
    site_top_names = site_packages_top_names()
    for module_name in module_names:
        if module_name in sys.stdlib_module_names:
            layout_errors.append(f"{module_name}: имя совпадает со стандартной библиотекой")
        if module_name in site_top_names:
            layout_errors.append(f"{module_name}: имя совпадает с пакетом site-packages")


def code_files() -> list[Path]:
    code_paths = sorted(ROOT.glob("*.py"))
    for module_dir in project_paths.DIRS:
        code_paths += sorted((ROOT / module_dir).glob("*.py"))
    return code_paths


def check_launch_paths(layout_errors: list[str]) -> int:
    launch_path_count = 0
    for code_path in code_files():
        relative_source = code_path.relative_to(ROOT).as_posix()
        for line_number, line_text in enumerate(code_path.read_text(encoding="utf-8").split("\n"), 1):
            launch_paths = [launch_match.group(1) for launch_match in LAUNCH_PATH_PATTERN.finditer(line_text)]
            for joined_match in JOINED_PATH_PATTERN.finditer(line_text):
                joined_segments = JOINED_SEGMENT_PATTERN.findall(joined_match.group(1))
                if len(joined_segments) > 1 and joined_segments[-1].endswith(".py"):
                    launch_paths.append("/".join(joined_segments))
            if relative_source == "watchdog.py":
                launch_paths += ROOT_SCRIPT_PATTERN.findall(line_text)
            for launch_path in launch_paths:
                launch_path_count += 1
                if not (ROOT / launch_path).is_file():
                    layout_errors.append(f"{relative_source}:{line_number}: запуск {launch_path} — файла нет")
    return launch_path_count


def _imported_names(code_path: Path) -> set[str]:
    import ast
    imported_names: set[str] = set()
    for tree_node in ast.walk(ast.parse(code_path.read_text(encoding="utf-8"))):
        if isinstance(tree_node, ast.Import):
            imported_names |= {alias_node.name.split(".")[0] for alias_node in tree_node.names}
        elif isinstance(tree_node, ast.ImportFrom) and tree_node.level == 0 and tree_node.module:
            imported_names.add(tree_node.module.split(".")[0])
    return imported_names


def layer_violations() -> set[tuple[str, str]]:
    module_dir_by_name = {}
    for code_path in code_files():
        module_dir = code_path.parent.relative_to(ROOT).as_posix()
        module_dir_by_name[code_path.stem] = None if module_dir == "." else module_dir
    violations: set[tuple[str, str]] = set()
    for code_path in code_files():
        importer_dir = code_path.parent.relative_to(ROOT).as_posix()
        if importer_dir == ".":
            continue
        for imported_name in _imported_names(code_path):
            imported_dir = module_dir_by_name.get(imported_name)
            if imported_dir is not None and LAYER_RANKS[imported_dir] > LAYER_RANKS[importer_dir]:
                violations.add((code_path.relative_to(ROOT).as_posix(), imported_name))
    return violations


def check_layers(layout_errors: list[str]) -> int:
    current_violations = layer_violations()
    for new_file, new_name in sorted(current_violations - LAYER_KNOWN):
        layout_errors.append(f"{new_file}: импорт {new_name} из папки старшего слоя (новое нарушение слоёв)")
    for gone_file, gone_name in sorted(LAYER_KNOWN - current_violations):
        print(f"→ вычеркнуть из LAYER_KNOWN: {gone_file} {gone_name}")
    return len(current_violations)


def main() -> int:
    layout_errors: list[str] = []
    data_root_warnings: list[str] = []
    module_files_by_name = collect_module_files()
    moved_module_count = 0

    for module_name, module_files in sorted(module_files_by_name.items()):
        root_module_file = ROOT / f"{module_name}.py"
        root_file_present = root_module_file in module_files
        dir_module_files = [module_file for module_file in module_files if module_file.parent != ROOT]
        moved_module_count += len(dir_module_files)

        if root_file_present and SHIM_MARK in root_module_file.read_text(encoding="utf-8"):
            layout_errors.append(f"{module_name}: прокладка в корне ({root_module_file.name}) — прокладки убраны, файл удалить")
        module_body_count = len(module_files)
        if module_body_count > 1:
            layout_errors.append(f"{module_name}: тел {module_body_count}: "
                                 + ", ".join(str(module_file.relative_to(ROOT)) for module_file in module_files))

        expected_origin_file = root_module_file if root_file_present else dir_module_files[0]
        module_spec = importlib.util.find_spec(module_name)
        found_origin_text = module_spec.origin if module_spec is not None else None
        if found_origin_text is None or Path(found_origin_text).resolve() != expected_origin_file:
            layout_errors.append(f"{module_name}: find_spec даёт {found_origin_text}, ожидается "
                                 f"{expected_origin_file.relative_to(ROOT)}")

        for dir_module_file in dir_module_files:
            for line_number, line_text in enumerate(dir_module_file.read_text(encoding="utf-8").split("\n"), 1):
                if DATA_ROOT_PATTERN.search(line_text):
                    data_root_warnings.append(f"{dir_module_file.relative_to(ROOT)}:{line_number}: {line_text.strip()[:110]}")

    check_pth_file(layout_errors)
    check_find_from_outside(layout_errors)
    check_name_clashes(sorted(module_files_by_name), layout_errors)
    launch_path_count = check_launch_paths(layout_errors)
    layer_violation_count = check_layers(layout_errors)

    for data_root_warning in data_root_warnings:
        print("ПРОВЕРИТЬ КОРЕНЬ ДАННЫХ:", data_root_warning)
    if layout_errors:
        for layout_error in layout_errors:
            print("ОШИБКА РАСКЛАДКИ:", layout_error)
        print(f"раскладка: СБОЙ ({len(layout_errors)} ошибок)")
        return 1
    print(f"раскладка: ок ({len(module_files_by_name)} модулей, в папках {moved_module_count}, путей запуска {launch_path_count}, известных нарушений слоёв {layer_violation_count})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
