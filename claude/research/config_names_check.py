"""ПРОВЕРКА ИМЁН core_config (02.12, рефакторинг Ш1в).

Назначение: каждое имя, которое код берёт из core_config, в core_config есть. Без импорта модулей и без сети — только AST.

Зачем: в fast_tier, render_intro и др. импорт настроек обёрнут в try/except с умолчанием. Пропавшее (переименованное,
удалённое) имя не роняет ничего — код молча едет на умолчании, и число на экране или в правиле бота меняется незаметно.

Что считается: `from core_config import X` (и `X as Y`) и `core_config.X` при `import core_config` — в файлах корня и папок
project_paths.DIRS. Имена core_config — всё, что присвоено, объявлено (def/class) или импортировано на любом уровне модуля
вне функций (включая ветки if/try).

Код выхода: 0 — новых пропавших нет, 1 — есть новые пропавшие (печатаются файл:строка имя). Известные — KNOWN_MISSING.
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import project_paths  # noqa: E402

CONFIG_MODULE = "core_config"
# ХРАПОВИК (02.12): пропавшие имена на день заведения проверки — код по ним едет на умолчании. Список может только
# уменьшаться: новое пропавшее имя — ошибка; имя из списка нашлось (добавили в core_config или убрали обращение) —
# напоминание вычеркнуть. Вносить имя в core_config — по «да» владельца (это число в карточке или правиле).
KNOWN_MISSING = {
    ("bot/lab_pick_top.py", "PICK_DELTA_NORM_X"),
    ("render/render_book.py", "PAPER_CROWD_HOLD"),
    ("render/render_book.py", "PAPER_CROWD_STOP"),
    ("render/render_book.py", "PAPER_FAST_OI_BARS"),
    ("render/render_coin.py", "FAST_BUBBLE_AFTER"),
    ("render/render_intro.py", "LEADER_STARS_MEDIAN_MIN"),
    ("render/render_intro.py", "LEADER_STARS_MIN_UP"),
    ("run.py", "COINGLASS_ENABLED"),
    ("screener/analytics_profile.py", "PROFILE_MAX_DAYS"),
    ("screener/analytics_profile.py", "PROFILE_RETIRE_DD"),
    ("screener/analytics_profile.py", "PROFILE_RETIRE_OI_RUNS"),
    ("screener/analytics_profile.py", "PROFILE_RUN_MIN"),
    ("screener/analytics_profile.py", "PROFILE_STAR_MARKS"),
    ("screener/analytics_profile.py", "PROFILE_TAIL_H"),
    ("screener/jobs/backfill_intraday.py", "BACKFILL_BARS"),
    ("screener/jobs/backfill_intraday.py", "BACKFILL_MIN_BARS"),
    ("screener/jobs/btc_pulse.py", "COINGLASS_ENABLED"),
    ("screener/jobs/market_bg.py", "BG_WINDOW_H"),
    ("screener/sources/binance_fetch.py", "BINANCE_FETCH_MAX_COINS"),
    ("screener/sources/binance_fetch.py", "BINANCE_FETCH_THREADS"),
}


def _bound_names(statement_nodes: list[ast.stmt]) -> set[str]:
    """Имена уровня модуля: присваивания, def/class, импорты; заходит в if/try/with/for, не заходит в функции и классы."""
    bound_names: set[str] = set()
    for statement_node in statement_nodes:
        if isinstance(statement_node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            bound_names.add(statement_node.name)
            continue
        if isinstance(statement_node, (ast.Import, ast.ImportFrom)):
            for alias_node in statement_node.names:
                bound_names.add((alias_node.asname or alias_node.name).split(".")[0])
            continue
        target_nodes = []
        if isinstance(statement_node, ast.Assign):
            target_nodes = statement_node.targets
        elif isinstance(statement_node, (ast.AnnAssign, ast.AugAssign)):
            target_nodes = [statement_node.target]
        elif isinstance(statement_node, (ast.For, ast.AsyncFor)):
            target_nodes = [statement_node.target]
        for target_node in target_nodes:
            for name_node in ast.walk(target_node):
                if isinstance(name_node, ast.Name):
                    bound_names.add(name_node.id)
        for child_block_name in ("body", "orelse", "finalbody"):
            bound_names |= _bound_names(getattr(statement_node, child_block_name, []) or [])
        for handler_node in getattr(statement_node, "handlers", []) or []:
            bound_names |= _bound_names(handler_node.body)
    return bound_names


def config_names() -> set[str]:
    config_path = ROOT / "core" / f"{CONFIG_MODULE}.py"
    if not config_path.exists():
        config_path = ROOT / f"{CONFIG_MODULE}.py"
    return _bound_names(ast.parse(config_path.read_text(encoding="utf-8")).body)


def code_files() -> list[Path]:
    code_paths = sorted(ROOT.glob("*.py"))
    for module_dir in project_paths.DIRS:
        code_paths += sorted((ROOT / module_dir).glob("*.py"))
    return code_paths


def used_names(code_path: Path) -> list[tuple[int, str]]:
    syntax_tree = ast.parse(code_path.read_text(encoding="utf-8"))
    used: list[tuple[int, str]] = []
    module_aliases: set[str] = set()
    for tree_node in ast.walk(syntax_tree):
        if isinstance(tree_node, ast.ImportFrom) and tree_node.module == CONFIG_MODULE and tree_node.level == 0:
            used += [(tree_node.lineno, alias_node.name) for alias_node in tree_node.names if alias_node.name != "*"]
        elif isinstance(tree_node, ast.Import):
            module_aliases |= {alias_node.asname or alias_node.name for alias_node in tree_node.names
                               if alias_node.name == CONFIG_MODULE}
    if module_aliases:
        for tree_node in ast.walk(syntax_tree):
            if isinstance(tree_node, ast.Attribute) and isinstance(tree_node.value, ast.Name) \
                    and tree_node.value.id in module_aliases and isinstance(tree_node.ctx, ast.Load):
                used.append((tree_node.lineno, tree_node.attr))
    return used


def main() -> int:
    existing_names = config_names()
    new_missing_lines: list[str] = []
    seen_known: set[tuple[str, str]] = set()
    checked_count = 0
    for code_path in code_files():
        if code_path.stem == CONFIG_MODULE:
            continue
        relative_path = code_path.relative_to(ROOT).as_posix()
        for line_number, used_name in used_names(code_path):
            checked_count += 1
            if used_name in existing_names:
                continue
            if (relative_path, used_name) in KNOWN_MISSING:
                seen_known.add((relative_path, used_name))
            else:
                new_missing_lines.append(f"{relative_path}:{line_number} {used_name}")
    for missing_line in new_missing_lines:
        print(f"✗ нет в core_config (новое): {missing_line}")
    for gone_file, gone_name in sorted(KNOWN_MISSING - seen_known):
        print(f"→ вычеркнуть из KNOWN_MISSING: {gone_file} {gone_name}")
    print(f"имён core_config: {len(existing_names)}; обращений: {checked_count}; известных пропавших: {len(seen_known)}; "
          f"новых: {len(new_missing_lines)}")
    return 1 if new_missing_lines else 0


if __name__ == "__main__":
    sys.exit(main())
