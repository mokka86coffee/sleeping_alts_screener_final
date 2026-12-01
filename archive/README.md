# archive/ — то, до чего живой код не дотягивается

Сюда перенесено (не удалено) всё, на что нет ни одной живой ссылки: ни импорта, ни запуска по имени, ни упоминания в
командах SCHEDULE/HANDOFF/TASKS. Правило: живой код из archive/ ничего не берёт; папки archive/ нет в project_paths.DIRS,
поэтому имена отсюда не импортируются. Вернуть файл — перенести обратно и прогнать layout_check.

| папка | что лежит |
|---|---|
| `py/old_tests` | старые тесты |
| `py/patches` | разовые правки данных |
| `py/probes` | пробы источников и API |
| `py/copies` | копии модулей |
| `py/labs` | лаборатории, которые никто не зовёт |
| `py/replaced` | модули, заменённые другими |
| `py/unused` | модули без единой ссылки |
| `html/root` | черновики страниц из корня (bg_H, brief_eclipse, coin_proto, proto_card, proto_hall_marks…) |
| `html/fast_site` | черновики дизайна бота (chipmunk, deep_galaxy, deep_iceberg, deep_roots, design_original, machine, flow, proto, hint_capsule_demo) |
| `old/prev`, `old/helpers`, `old/path`, `old/backup_1108` | старые версии, помощники, резервная копия 11.08 |
| `old/_old_runs_20260916_1936UTC` | старые снимки прогонов; читали только скрипты из research/ |
| `old/flow_pages` | старые страницы flow_<монета>.html (вне git) — заменены одной flow.html?coin= (01.12) |
| `research/` | ~100 скриптов исследований без живых ссылок; их данные и .md остались в claude/research/ |

Дизайны нужны владельцу: черновики страниц из html/ не удалять.

Скрипты research/ ищут данные рядом с собой: чтобы запустить, их надо вернуть в claude/research/.
