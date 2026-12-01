"""ПАПКИ МОДУЛЕЙ В sys.path (01.12, рефакторинг этап 2).

Рефакторинг: модули разнесены по папкам с плоскими именами; этот модуль кладёт папки в sys.path, чтобы `import core_http`
и т.п. работали как прежде; входы и прокладки остаются в корне.

Папки встают сразу за корнем проекта (не в начало sys.path): корень остаётся выше папок, поэтому прокладки в корне и сам
корень находятся как раньше. Повторный импорт ничего не добавляет.

shim(name, rel) — прокладка в корне на будущие шаги: под старым именем исполняет модуль, переехавший в папку.
"""
from __future__ import annotations

import importlib.util
import runpy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIRS = ["core", "screener", "screener/jobs", "screener/sources", "bot", "bot/bingx", "render"]


def _add_module_dirs() -> None:
    root_path_text = str(ROOT)
    for module_dir in DIRS:
        module_dir_path_text = str(ROOT / module_dir)
        if module_dir_path_text in sys.path:
            continue
        if root_path_text in sys.path:
            insert_position = sys.path.index(root_path_text) + 1
            while insert_position < len(sys.path) and sys.path[insert_position].startswith(root_path_text + "/") \
                    and Path(sys.path[insert_position]).relative_to(ROOT).as_posix() in DIRS:
                insert_position += 1
            sys.path.insert(insert_position, module_dir_path_text)
        else:
            sys.path.append(module_dir_path_text)


_add_module_dirs()


def shim(name: str, rel: str) -> None:
    module_path = ROOT / rel
    if name == "__main__":
        runpy.run_path(str(module_path), run_name="__main__")
        return
    module_spec = importlib.util.spec_from_file_location(name, module_path)
    module_object = importlib.util.module_from_spec(module_spec)
    sys.modules[name] = module_object
    module_spec.loader.exec_module(module_object)
