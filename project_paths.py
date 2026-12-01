"""ПАПКИ МОДУЛЕЙ В sys.path (01.12, рефакторинг этап 2).

Рефакторинг: модули разнесены по папкам с плоскими именами; этот модуль кладёт папки в sys.path, чтобы `import core_http`
и т.п. работали как прежде; входы и прокладки остаются в корне.

Папки встают сразу за корнем проекта (не в начало sys.path): корень остаётся выше папок, поэтому прокладки в корне и сам
корень находятся как раньше. Повторный импорт ничего не добавляет.

shim(name, rel) — прокладка в корне на будущие шаги: под старым именем исполняет модуль, переехавший в папку.
"""
from __future__ import annotations

import importlib.util
import os
import runpy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIRS = ["core", "screener", "screener/jobs", "screener/sources", "bot", "bot/bingx", "render"]


def _canonical_path_text(sys_path_entry: str) -> str:
    return os.path.realpath(sys_path_entry or os.getcwd())


def _add_module_dirs() -> None:
    root_path_text = str(ROOT)
    for module_dir in DIRS:
        module_dir_path_text = str(ROOT / module_dir)
        if any(_canonical_path_text(sys_path_entry) == module_dir_path_text for sys_path_entry in sys.path):
            continue
        root_entry_positions = [entry_position for entry_position, sys_path_entry in enumerate(sys.path)
                                if _canonical_path_text(sys_path_entry) == root_path_text]
        if root_entry_positions:
            insert_position = root_entry_positions[0] + 1
            while insert_position < len(sys.path) \
                    and _canonical_path_text(sys.path[insert_position]).startswith(root_path_text + "/") \
                    and Path(_canonical_path_text(sys.path[insert_position])).relative_to(ROOT).as_posix() in DIRS:
                insert_position += 1
            sys.path.insert(insert_position, module_dir_path_text)
        else:
            sys.path.append(module_dir_path_text)


_add_module_dirs()


def shim(name: str, rel: str) -> None:
    module_path = ROOT / rel
    if name != "__main__" and not module_path.exists():
        raise ImportError(f"project_paths.shim: нет файла {module_path}")
    if name == "__main__":
        runpy.run_path(str(module_path), run_name="__main__")
        return
    module_spec = importlib.util.spec_from_file_location(name, module_path)
    module_object = importlib.util.module_from_spec(module_spec)
    sys.modules[name] = module_object
    try:
        module_spec.loader.exec_module(module_object)
    except BaseException:
        if sys.modules.get(name) is module_object:
            del sys.modules[name]
        raise


# Установщик .pth: `.venv/bin/python project_paths.py` пишет project_paths.pth в purelib текущего интерпретатора.
# Строки файла — корень проекта, затем папки DIRS по порядку; site добавляет их в конец sys.path при старте,
# поэтому модули проекта находятся при запуске из любой папки и по пути к телу в папке.
def pth_lines() -> list[str]:
    return [str(ROOT)] + [str(ROOT / module_dir) for module_dir in DIRS]


if __name__ == "__main__":
    import sysconfig
    pth_file_path = Path(sysconfig.get_paths()["purelib"]) / "project_paths.pth"
    pth_file_path.write_text("\n".join(pth_lines()) + "\n", encoding="utf-8")
    print(pth_file_path)
