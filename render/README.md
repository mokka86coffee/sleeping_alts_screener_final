# render/ — сборка HTML-страниц

Модули, которые превращают готовые файлы данных в страницы. Сами ничего не считают по рынку и в сеть не ходят
(кроме озвучки). Правило: модуль собирает HTML или его часть — он здесь. Страницы пишутся в корень проекта
(REPORT_PATH = index.html и соседи), сервер 8799 отдаёт их из корня.

## Живые страницы

| модуль | что делает | кто зовёт | пишет |
|---|---|---|---|
| `render_intro` | очередь, первый экран | run (render_report, импорт) | intro.html |
| `render_accuracy` | журнал точности: дни → часы → монеты | run (render_report, импорт) | accuracy.html (`--write` руками пишет рядом с REPORT_PATH) |
| `render_book` (+`render_book_assets`: шрифты и фон) | экран книги бота | bot/fast_state, каждые 3 мин | book.html |
| `render_journal` | журнал прогнозов | run, подпроцессом после остальных страниц | journal.html |
| `make_flow` | экран-поток монеты; рисунки output/flow/<монета>.svg и одна страница flow.html?coin= | run, подпроцессом по пути `render/make_flow.py` (module_map этот запуск не видит) | output/flow/*.svg, flow.html |

## Старые страницы (на удаление потом, сейчас работают)

`render_page.build_pages` (зовёт run) собирает dashboard.html, brief.html, podium.html, coin.html, index.html и попутно
output/plots_live.json — его читает forecast_log. Под ним: `render_dashboard`, `render_orbit`, `render_coin`,
`render_brief`, `render_podium`, `render_scheme`, `render_shell`, `render_css`, `render_voice`, `render_blocks`,
`render_card`, `render_cardscene`, `render_common`, `render_flow_report`, `render_svg`, `render_table`, `render_theme`.
Ловушка: без build_pages render_report возвращает False — intro и accuracy не соберутся.

## Запуск руками (из корня проекта)

```
.venv/bin/python render/render_accuracy.py             # печать сводки
.venv/bin/python render/render_journal.py --out X      # журнал в свой путь
```
