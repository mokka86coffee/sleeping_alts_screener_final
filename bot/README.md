# bot/ — быстрый бот без самого цикла

Всё, что нужно быстрому боту `fast_tier.py --loop` (цикл 3 мин, в корне) кроме него самого: каркас бумажных книг,
фон, пузыри, сборка данных живой страницы, разборы, Телеграм-скрины. Правило: модуль живёт здесь, если его зовёт
fast_tier (импортом или подпроцессом по пути `bot/x.py`) или то, что fast_tier запускает.

В корне остаются (не переносить):
- `fast_tier.py` — тесты (claude/research/bot_test.sh, replay_*, test_*.py) подменяют его атрибуты и читают исходник по пути;
- `bingx_trader.py` — зеркало на BingX; заморозка входов после правки смотрит mtime `fast_tier.py`, `core_config.py`,
  `bingx_trader.py` в корне (bingx_trader.py:506–511). Папка bot/bingx/ была пустой и удалена 01.12;
  `bot/bingx` в project_paths.DIRS оставлен (несуществующую папку site и проверки пропускают), убирать — отдельной правкой с layout_check;
- `core_config.py` — fast_tier переписывает его текст (fast_tier.py:1143, `BASE_DIR / "core_config.py"`).

| модуль | что делает | кто зовёт | пишет (output/) |
|---|---|---|---|
| `paper_book_base` | общий каркас бумажных книг: позиция на монету, вход по закрытому бару, выход | fast_tier, book_fon | — |
| `book_fon` | фон для книг: вход только при фоне, где правило работало | fast_tier | — |
| `bubbles` | пузыри рыночных заявок для бота | fast_tier, spike_collector | — |
| `fast_state` | данные живой страницы: круги, книги, BingX, звёзды; собирает book.html; запускает fast_px | fast_tier (подпроцесс `bot/fast_state.py`, ~40 с) | fast_state.json, board_*.json, book.html (через render_book) |
| `stars_new` | звёзды «новые»: интерес растёт, фандинг в минусе, цена держит | fast_state, render_intro | — |
| `surge_journal` | журнал всплесков | fast_state (каждые 3 мин, update()) | claude/research/surges/ (journal.jsonl, state.json, liq_days.json) |
| `market_bubbles` | пузыри рыночных заявок по получасовкам | fast_state, stars_new | — |
| `own_mm` | монеты со своим ММ — бот в них не входит | fast_tier (подпроцесс `bot/own_mm.py`) | own_mm.json |
| `fast_review` | разбор выхода быстрых сделок, в Телеграм | fast_tier (подпроцесс `bot/fast_review.py --write`) | fast_reviews.json(l) |
| `cg_shot` | скрин Coinglass в Телеграм на входе и выходе | fast_tier (подпроцесс `bot/cg_shot.py SYM --caption …`); импорт — fast_state, send_brief_telegram | cg_shots/, tg_queue.jsonl |
| `lab_pick_top` | лаборатория вершин «подхват без нового максимума» | render_coin, send_brief_telegram | — |
| `bubble_bot` | пузырь-бот «FLOW-полигон», никто не запускает (на удаление потом) | — | bubble_*.json(l) |
| `spike_report` | разбор журнала всплесков spike_collector, никто не зовёт (на удаление потом) | — | spike_report.md |

Телеграм остаётся: сейчас ничего не уходит (401), владелец сменил ключ бота; новый токен — в config/telegram_config.json (вне git).

## Запуск руками (из корня проекта)

```
.venv/bin/python bot/fast_state.py                     # собрать output/fast_state.json
.venv/bin/python bot/fast_review.py --summary          # счёт по журналу разборов
.venv/bin/python bot/stars_new.py                      # звёзды «новые» сейчас, с причинами
.venv/bin/python bot/own_mm.py
.venv/bin/python bot/cg_shot.py PENGUUSDT --no-send    # только снимок → output/cg_shots/
.venv/bin/python bot/surge_journal.py --report
```

После любой правки кода бота — `zsh claude/research/bot_test.sh`.
