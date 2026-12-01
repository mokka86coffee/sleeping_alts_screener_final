#!/usr/bin/env python3
"""КАРТА МОДУЛЕЙ (01.12, владелец: «нужно сначала составить структуру, чтобы понимать, в каком модуле что используется»).

Только чтение исходников (ast), ничего не импортирует и не запускает, в сеть не ходит.
Для каждого живого модуля (корень + папки из project_paths.DIRS, без archive/ и claude/):
  - что это (первая строка шапки);
  - какие модули проекта он импортирует и какие имена из них берёт;
  - кто импортирует его и что именно берут;
  - какие скрипты проекта он запускает подпроцессом (строка "x.py");
  - какие файлы данных упоминает (output/…, *.json, *.jsonl, *.html).
Прокладки в корне (project_paths.shim) сводятся к телу.

    .venv/bin/python claude/research/module_map.py          → пишет MODULES.md в корень
"""
from __future__ import annotations

import ast
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import project_paths  # noqa: E402

DATA_RE = re.compile(r"(output/[\w./-]+|[\w./-]+\.(?:jsonl|json|html|md))$")


def files() -> dict[str, Path]:
    found: dict[str, Path] = {}
    shims: dict[str, str] = {}
    for p in sorted(ROOT.glob("*.py")):
        txt = p.read_text(encoding="utf-8", errors="replace")
        m = re.search(r'project_paths\.shim\(\s*__name__\s*,\s*["\']([^"\']+)["\']', txt)
        if m:
            shims[p.stem] = m.group(1)
        else:
            found[p.stem] = p
    for d in project_paths.DIRS:
        for p in sorted((ROOT / d).glob("*.py")):
            if p.stem != "__init__":
                found.setdefault(p.stem, p)
    for name, rel in shims.items():
        if (ROOT / rel).exists():
            found[name] = ROOT / rel
    found.pop("project_paths", None)
    return found


def first_line(tree: ast.Module) -> str:
    doc = ast.get_docstring(tree) or ""
    for line in doc.splitlines():
        line = line.strip()
        if line:
            return line[:160]
    return "—"


def analyse(name: str, path: Path, names: set[str]):
    src = path.read_text(encoding="utf-8", errors="replace")
    try:
        tree = ast.parse(src)
    except SyntaxError as e:
        return {"doc": f"НЕ РАЗБИРАЕТСЯ: {e}", "imports": {}, "runs": set(), "data": set(), "lazy": set()}
    imports: dict[str, set[str]] = defaultdict(set)
    alias: dict[str, str] = {}
    lazy: set[str] = set()
    parent: dict[int, ast.AST] = {}
    for node in ast.walk(tree):
        for ch in ast.iter_child_nodes(node):
            parent[id(ch)] = node

    def in_func(node: ast.AST) -> bool:
        while id(node) in parent:
            node = parent[id(node)]
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                return True
        return False
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                mod = a.name.split(".")[0]
                if mod in names and mod != name:
                    imports[mod]
                    alias[a.asname or mod] = mod
                    if in_func(node):
                        lazy.add(mod)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            mod = node.module.split(".")[0]
            if mod in names and mod != name:
                for a in node.names:
                    imports[mod].add(a.name)
                if in_func(node):
                    lazy.add(mod)
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in alias:
            imports[alias[node.value.id]].add(node.attr)
    runs, data = set(), set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            s = node.value.strip()
            if s.endswith(".py") and Path(s).stem in names and Path(s).stem != name:
                par = parent.get(id(node))
                if isinstance(par, (ast.List, ast.Tuple, ast.Call)):
                    runs.add(Path(s).stem)
            elif DATA_RE.search(s) and len(s) < 120 and " " not in s:
                data.add(s)
    return {"doc": first_line(tree), "imports": imports, "runs": runs, "data": data, "lazy": lazy}


def group(path: Path) -> str:
    rel = path.relative_to(ROOT).parent.as_posix()
    return "корень" if rel == "." else rel


def main() -> int:
    mods = files()
    names = set(mods)
    info = {n: analyse(n, p, names) for n, p in mods.items()}
    used_by: dict[str, dict[str, set[str]]] = defaultdict(dict)
    run_by: dict[str, set[str]] = defaultdict(set)
    for n, i in info.items():
        for m, what in i["imports"].items():
            used_by[m][n] = what
        for r in i["runs"]:
            run_by[r].add(n)

    by_group: dict[str, list[str]] = defaultdict(list)
    for n, p in mods.items():
        by_group[group(p)].append(n)

    out = ["# Карта модулей", "",
           "Собрано автоматически по исходникам: `.venv/bin/python claude/research/module_map.py` "
           "(ничего не импортирует и не запускает). Перегенерировать после каждого переноса.", "",
           "Обозначения: **берёт** — что модуль импортирует из модулей проекта (имена); "
           "**кому нужен** — кто импортирует его и что берёт; (поздно) — импорт внутри функции; "
           "**запускает** / **запускают** — подпроцессом по имени файла; **данные** — упомянутые файлы.", ""]
    orphans = [n for n in names if not used_by.get(n) and not run_by.get(n)]
    out += ["## Сводка", "",
            f"- модулей: {len(names)}; по папкам: " + ", ".join(f"{g} {len(v)}" for g, v in sorted(by_group.items())),
            "- никто не импортирует и не запускает (входы или кандидаты на проверку): "
            + ", ".join(sorted(orphans)), ""]
    for g in sorted(by_group, key=lambda x: (x != "корень", x)):
        out += [f"## {g}", ""]
        for n in sorted(by_group[g]):
            i = info[n]
            out.append(f"### {n}")
            out.append(f"{i['doc']}")
            out.append("")
            if i["imports"]:
                parts = []
                for m in sorted(i["imports"]):
                    w = sorted(i["imports"][m])
                    tag = " (поздно)" if m in i["lazy"] else ""
                    parts.append(f"`{m}`{tag}" + (f": {', '.join(w[:12])}{' …' if len(w) > 12 else ''}" if w else ""))
                out.append("- берёт: " + "; ".join(parts))
            if used_by.get(n):
                parts = []
                for m in sorted(used_by[n]):
                    w = sorted(used_by[n][m])
                    parts.append(f"`{m}`" + (f" ({', '.join(w[:8])}{' …' if len(w) > 8 else ''})" if w else ""))
                out.append("- кому нужен: " + "; ".join(parts))
            if i["runs"]:
                out.append("- запускает: " + ", ".join(f"`{r}`" for r in sorted(i["runs"])))
            if run_by.get(n):
                out.append("- запускают: " + ", ".join(f"`{r}`" for r in sorted(run_by[n])))
            if i["data"]:
                d = sorted(i["data"])
                out.append("- данные: " + ", ".join(d[:15]) + (" …" if len(d) > 15 else ""))
            out.append("")
    (ROOT / "MODULES.md").write_text("\n".join(out), encoding="utf-8")
    print(f"MODULES.md: {len(names)} модулей, без связей {len(orphans)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
