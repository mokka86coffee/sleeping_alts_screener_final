"""СТОРОЖ ПРАВИЛА «ВСЁ ПО UTC» (16.09 владелец: «все прогоны и всё вообще по UTC, локальное только на экране»; 06.10: «все настройки в utc должны
быть всегда», «никакой привязки к машине быть не должно во времени», «эта хрень где-то всплывёт с разницей в 3 часа — это конец сделки как минимум»).
Проверяет: 1) часы бота — UTC; 2) в рабочих файлах нет обращений к местным часам машины и нет своих поясов, кроме перечисленных ниже с причиной;
3) ключевые часы настроек стоят в UTC. Любое новое место ломает проверку — его надо либо перевести на UTC, либо вписать сюда с причиной."""
import re, sys
from pathlib import Path
from datetime import timezone
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import project_paths
import core_config as cc
import fast_tier as ft
import surge_journal as sj
ok = True
def bad(msg):
    global ok
    ok = False; print("СБОЙ ВРЕМЯ:", msg)
if ft.L != timezone.utc: bad("часы бота fast_tier.L не UTC")
if sj.L != timezone.utc: bad("журнал всплесков surge_journal.L не UTC")
if ft.SES_WIN != (("Токио", 0, 7), ("Лондон", 7, 13), ("Нью-Йорк", 13, 21), ("Сидней", 21, 24)): bad("сессии бота не в UTC-часах")
if cc.FAST3_SES_EXIT_H != {"Сидней": 31, "Токио": 7, "Лондон": 13, "Нью-Йорк": 21}: bad("часы выхода сессий не в UTC")
if cc.FAST3_NO_ENTRY_HOURS != [(6, 8), (12, 14)]: bad("часы без входов не в UTC (должно быть 6–8 и 12–14)")
if tuple(cc.FAST3_LONDON_HOURS) != (8, 12): bad("часы Лондона не в UTC (должно быть 8–12)")
# файл модуля по имени «x.py» (01.12, этап 2): прокладка в корне → её тело в папке; нет в корне → ищем в папках project_paths.DIRS
SHIM_REL = re.compile(r"project_paths\.shim\(\s*__name__\s*,\s*[\"\']([^\"\']+)[\"\']")
def module_file(file_name):
    root_module_file = ROOT / file_name
    if root_module_file.exists():
        shim_rel_match = SHIM_REL.search(root_module_file.read_text(encoding="utf-8"))
        return ROOT / shim_rel_match.group(1) if shim_rel_match else root_module_file
    for module_dir in project_paths.DIRS:
        if (ROOT / module_dir / file_name).exists(): return ROOT / module_dir / file_name
    return None
# корни рабочего кода и всё, что они подключают или запускают
roots = ["run.py", "fast_tier.py", "fast_state.py", "fast_server.py", "liq_stream.py", "bingx_trader.py", "render_book.py", "surge_journal.py"]
seen, todo = set(), [r for r in roots if module_file(r)]
while todo:
    f = todo.pop()
    if f in seen: continue
    seen.add(f); src = module_file(f).read_text(encoding="utf-8")
    for m in re.finditer(r"^\s*(?:from\s+([A-Za-z_][\w\.]*)\s+import|import\s+([A-Za-z_][\w\.]*(?:\s*,\s*[A-Za-z_][\w\.]*)*))", src, re.M):
        for n in ([m.group(1)] if m.group(1) else [x.strip() for x in m.group(2).split(",")]):
            p = n.split(".")[0] + ".py"
            if module_file(p): todo.append(p)
    for m in re.finditer(r"[\"\']([\w/]+\.py)[\"\']", src):  # и пути со слешем ("screener/jobs/x.py") — по имени файла
        launched_file_name = m.group(1).rsplit("/", 1)[-1]
        if module_file(launched_file_name): todo.append(launched_file_name)
LOCAL = {"datetime.now() без пояса": r"datetime\.now\(\s*\)", "time.localtime": r"time\.localtime\(", "time.strftime без gmtime": r"time\.strftime\((?![^\n]*gmtime)",
         "date.today()/datetime.today()": r"(?:date|datetime)\.today\(", "time.mktime": r"time\.mktime\(", ".astimezone() без пояса": r"\.astimezone\(\s*\)",
         "fromtimestamp без пояса": r"fromtimestamp\(\s*[\w\.\[\]\"\' /*+-]+\)"}
OFFSET = r"timezone\(\s*timedelta\("
ALLOW = {  # файл: причина, по которой здесь разрешён свой пояс (не от машины)
    "core_time.py": "MSG_TZ — подписи сообщений в поясе владельца",
    "fast_state.py": "L — граница суток доски и дневных списков сайта (21:00 UTC), ждёт решения владельца",
    "render_book.py": "BOT_TZ — граница суток в книге (экран), ждёт решения владельца",
}
SKIP = (  # проверенные строки, где шаблон срабатывает ложно
    ("analytics_leaders.py", "Момент прогона, не отдельный datetime.now()"),      # слова в описании функции, не вызов
    ("cryptoquant_fetch.py", 'merged["full_at"] = time.strftime('),               # gmtime стоит строкой ниже
)
for f in sorted(seen):
    for i, line in enumerate(module_file(f).read_text(encoding="utf-8").split("\n"), 1):
        code = line.split("#")[0]
        if any(f == sf and ss in line for sf, ss in SKIP): continue
        for nm, pat in LOCAL.items():
            if re.search(pat, code): bad(f"{f}:{i} — {nm}: {line.strip()[:110]}")
        if re.search(OFFSET, code) and f not in ALLOW: bad(f"{f}:{i} — свой часовой пояс вместо UTC: {line.strip()[:110]}")
print(f"ВРЕМЯ: ок — часы бота и настройки в UTC, в {len(seen)} рабочих файлах нет местных часов машины" if ok else "ВРЕМЯ: СБОЙ")
