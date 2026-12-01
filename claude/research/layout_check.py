"""СВЕРКА РАСКЛАДКИ МОДУЛЕЙ (01.12, рефакторинг этап 2).

Назначение: сверка раскладки после каждого шага этапа 2: каждое живое имя модуля находится ровно в одном месте и там,
где ожидается; без импорта модулей и без сети.

Что считается нормой: одно тело (в корне или в одной из папок project_paths.DIRS) либо прокладка в корне
(`project_paths.shim(`) плюс тело в папке, на которое она указывает. Два тела под одним именем — ошибка.

find_spec ищет имя при корне первым в sys.path: найден должен быть файл в корне (тело или прокладка), а если в корне
файла нет — файл в папке.

Перенесённые файлы с `Path(__file__)`, `os.path.dirname(__file__)`, `parents[` печатаются предупреждением: в них
надо проверить корень данных. Это не ошибка.

Файл project_paths.pth (ставит `python project_paths.py`) должен лежать в purelib текущего интерпретатора и содержать
ровно корень и папки DIRS по порядку. site кладёт эти строки в конец sys.path, корень раньше папок: из чужой папки имя
находится в корне (прокладка или тело), а если в корне файла нет — в папке.

Имена модулей проекта не должны совпадать со стандартной библиотекой и с пакетами site-packages: папки из .pth стоят
после них в sys.path, и чужой модуль закрыл бы свой.

Пути запуска строкой `"core/…py"`, `"screener/…py"`, `"bot/…py"`, `"render/…py"` в run.py, fast_tier.py, bot/fast_state.py,
screener/jobs/cq_scheduler.py должны указывать на существующий файл.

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
SHIM_REL_PATTERN = re.compile(r"project_paths\.shim\(\s*__name__\s*,\s*[\"']([^\"']+)[\"']")
LAUNCH_PATH_PATTERN = re.compile(r"[\"']((?:core|screener|bot|render)/[\w/]+\.py)[\"']")
LAUNCH_SOURCE_FILES = ["run.py", "fast_tier.py", "bot/fast_state.py", "screener/jobs/cq_scheduler.py"]
DATA_ROOT_PATTERN = re.compile(r"Path\(__file__\)|os\.path\.dirname\(__file__\)|parents\[")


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
    root_module_file = ROOT / "near_move.py"
    expected_origin_file = root_module_file if root_module_file.exists() else ROOT / "screener" / "jobs" / "near_move.py"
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


def check_launch_paths(layout_errors: list[str]) -> int:
    launch_path_count = 0
    for launch_source_file in LAUNCH_SOURCE_FILES:
        launch_source_text = (ROOT / launch_source_file).read_text(encoding="utf-8")
        for line_number, line_text in enumerate(launch_source_text.split("\n"), 1):
            for launch_path_match in LAUNCH_PATH_PATTERN.finditer(line_text):
                launch_path_count += 1
                if not (ROOT / launch_path_match.group(1)).is_file():
                    layout_errors.append(f"{launch_source_file}:{line_number}: запуск {launch_path_match.group(1)} — файла нет")
    return launch_path_count


def main() -> int:
    layout_errors: list[str] = []
    data_root_warnings: list[str] = []
    module_files_by_name = collect_module_files()
    moved_module_count = 0
    shim_count = 0

    for module_name, module_files in sorted(module_files_by_name.items()):
        root_module_file = ROOT / f"{module_name}.py"
        root_file_present = root_module_file in module_files
        dir_module_files = [module_file for module_file in module_files if module_file.parent != ROOT]
        moved_module_count += len(dir_module_files)

        root_is_shim = root_file_present and SHIM_MARK in root_module_file.read_text(encoding="utf-8")
        if root_is_shim:
            shim_count += 1
            shim_rel_match = SHIM_REL_PATTERN.search(root_module_file.read_text(encoding="utf-8"))
            if shim_rel_match is None:
                layout_errors.append(f"{module_name}: прокладка без пути (не разобран аргумент shim)")
            else:
                shim_target_file = ROOT / shim_rel_match.group(1)
                if shim_target_file not in dir_module_files:
                    layout_errors.append(f"{module_name}: прокладка указывает на {shim_rel_match.group(1)}, "
                                         f"тела там нет среди папок")
            if len(dir_module_files) != 1:
                layout_errors.append(f"{module_name}: прокладка в корне, тел в папках {len(dir_module_files)}: "
                                     + ", ".join(str(module_file.relative_to(ROOT)) for module_file in dir_module_files))
        else:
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

    for data_root_warning in data_root_warnings:
        print("ПРОВЕРИТЬ КОРЕНЬ ДАННЫХ:", data_root_warning)
    if layout_errors:
        for layout_error in layout_errors:
            print("ОШИБКА РАСКЛАДКИ:", layout_error)
        print(f"раскладка: СБОЙ ({len(layout_errors)} ошибок)")
        return 1
    print(f"раскладка: ок ({len(module_files_by_name)} модулей, в папках {moved_module_count}, прокладок {shim_count}, путей запуска {launch_path_count})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
