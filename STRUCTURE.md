# Структура проекта — где что лежит и почему (01.12)

Подробности по каждой папке — в её README.md. Карта связей модулей (кто кого импортирует и запускает) — MODULES.md,
собирается автоматически: `.venv/bin/python claude/research/module_map.py`.

## Где остановились (01.12)

- Рефакторинг этапов 1–4 сделан, все шаги — локальные коммиты поверх метки `pre-refactor-2811`:
  1. неиспользуемое перенесено в archive/ (ничего не удалено);
  2. модули разнесены по папкам core/, screener/, screener/jobs/, screener/sources/, bot/, render/;
  3. run.py, cq_scheduler, fast_tier запускают тела по путям в папках; project_paths.pth в .venv;
  4. прокладки в корне убраны, `project_paths.shim` удалён; в шапках перенесённых файлов — команды `.venv/bin/python <папка>/x.py`.
  5. последние модули из корня разложены: ручные инструменты — в tools/ (в DIRS), send_brief_email — в core/, forecast_diff — в screener/ (оба удалены 03.12).
- Не начато: дубли, лишние зависимости и связи; удаление старых страниц и модулей (список ниже) — отдельной задачей.
- **Push в run.py включён снова** (01.12, коммит af22ce91b4); раньше был выключен на время рефакторинга. Было: раскомментировать
  блок и перезапустить run.py.
- Откат: `git reset --hard pre-refactor-2811` (снесёт и незакоммиченные данные) или `git revert` коммитов по одному.
- Открытое, не чинилось: на демо-счёте BingX 0,05 VST — зеркало с 20.11 не входит («нет маржи»); с 04.12 сервер 8799
  поднимает и сторожит прогон, второй запуск run.py --loop гасит прежний (watchdog.takeover).
- Телеграм остаётся (core/send_brief_telegram, bot/cg_shot, отправки из fast_state, fast_review, run). Сейчас ничего не
  уходит (401): владелец сменил ключ бота. Новый токен кладётся в config/telegram_config.json.
- Ключи config/*.json и bingx_config.json живут только на диске: в git их нет и класть не надо.
- Команда агентов: .claude/agents/ (architect → executor → reviewer → tester).
- **ДИЗАЙНЫ НУЖНЫ ВЛАДЕЛЬЦУ (28.11)** — ни одну страницу и ни один черновик дизайна не удалять; «на удаление потом» ниже —
  только про код. Черновики: archive/html/root/ и archive/html/fast_site/. Живые дизайны — galaxy, lake, orbit, intro,
  accuracy, book, coin и др.

## Нельзя сломать

По важности (владелец 01.12: «важнее этой карточки ничего на сайте нет, кроме быстрого бота»):
1. Открытие и закрытие сделок быстрым ботом (fast_tier, bot/paper_book_base, bingx_trader).
2. Карточка монеты coin.html (render_coin) — весь функционал медленного бота; собирается цепочкой render_page.build_pages
   (build_slices → orbit_market → build_stars), поэтому эта цепочка тоже живая, хоть дашборд и не нужен.
3. Книга book.html, орбита fast_site/index.html (8765), очередь intro.html, журнал accuracy.html.

## Архитектура — цель (владелец 01.12)

```
МОДЕЛЬ (одно место для всех сырых данных)      →   КОНТРОЛЛЕР (analytics)            →   ВИД (render)
Binance: свечи всех ТФ, OI, фандинг, тейкер,        вортекс, клингер, пузыри, сила,       только html/css/svg и
стакан, спот; ликвидации (WS); Coinglass;          стадия, вердикт, очередь, лидеры,     сериализация готовых
CryptoQuant; файлы cq_v2/, output/, pulse.json…    сессии, «первые», свежесть…           данных; JS — только показ
```
- Вся информация из Binance, Coinglass и файлов лежит в ОДНОМ месте — слое модели. Оттуда она попадает в analytics, из analytics — во view.
- Пример владельца: если звезде на орбите нужны 4ч свечи для вортекса или 30м для клингера, орбита их не получает и не пересчитывает
  (не собирает 30м из часовых, не считает индикатор) — она получает готовое поле из analytics, а analytics берёт свечи из модели.
- Render не импортирует логику из других render; никто не импортирует логику из render. Сейчас это НЕ так — план выноса:
  claude/research/MVC_PLAN.md. Проект слоя модели — в работе (architect-data).
- Где проходит граница контроллер/вид: расчёты предметной области (индикаторы, стадии, вердикты, очередь, сессии) — контроллер;
  подсчёты, нужные только для рисования (контур, геометрия, раскладка, анимация) — остаются во виде, в JS.
- Нужны данные, которых нет (условно 3ч свечи) — сначала дописать модель, потом расписать в контроллере, в какую область это ложится,
  и только потом показывать.
- В проекте не остаётся файлов «просто лежат»: каждый файл — в модели, контроллере или виде, либо удаляется
  (по одному файлу, с проверкой стендом). Это касается и служебных: watchdog, project_paths, spike_collector.
- Этот файл обновляется после каждого шага: где что лежит и как работает.

## Две части

**Быстрый бот** — `fast_tier.py --loop`, цикл 3 мин. Книги «всплеск/вынос», «очередь», «пробуждение», зеркало на BingX.
**Медленный бот** — `run.py --loop`, по закрытию получасовок. Анализ всех монет, очередь, фон рынка, страницы intro и accuracy.
Быстрый бот питается тем, что посчитал медленный (pulse.json, leaders.json, queue_log, cq_v2/intraday, btc_clock, pump_pot).

## Корень — что тут лежит и почему

**Входы, которые запускают процессы и сторож** (их ищут по имени файла `pgrep -f`, watchdog, Popen с cwd=корень):

| файл | что | кто запускает |
|---|---|---|
| `run.py` | медленный бот, прогон по закрытию получасовки | руками: `.venv/bin/python run.py --loop` |
| `fast_tier.py` | быстрый бот, цикл 3 мин | run.py, watchdog |
| `fast_server.py` | сервер живой страницы бота, порт 8765, сокет | fast_tier, watchdog |
| `fast_px.py` | цена избранных раз в 3 мин в fast_state.json | bot/fast_state |
| `liq_stream.py` | поток ликвидаций Binance → cq_v2/liq/<дата>.jsonl, output/liq_sides.json | run.py, watchdog |
| `watchdog.py` | сторож: нет копии — запускает, лишние — гасит (liq_stream, fast_tier --loop, fast_server, spike_collector) | нить в run.py --loop, раз в минуту |
| `spike_collector.py` | сборщик всплесков (выключен: SPIKE_COLLECTOR_ENABLED = False) | watchdog |

**Остаются в корне не потому, что входы:**
- `core_config.py` — все пороги; fast_tier переписывает его текст по пути `BASE_DIR / "core_config.py"` (fast_tier.py:1143);
- `bingx_trader.py` — зеркало на BingX; заморозка входов после правки смотрит mtime fast_tier.py, core_config.py,
  bingx_trader.py в корне (bingx_trader.py:506–511);
- `fast_tier.py` — тесты (bot_test.sh, replay_*, test_*.py) подменяют его атрибуты и читают исходник.

**Как модули находят друг друга.** Имена модулей плоские (`import core_http`), папок-пакетов нет.
`project_paths.py` кладёт папки из `DIRS` в sys.path сразу за корнем; его импортируют core_config, run.py, fast_px.
Для запуска из любой папки и по пути к файлу в папке в .venv лежит `project_paths.pth` (корень + папки DIRS).
После пересоздания .venv поставить заново:

```
.venv/bin/python project_paths.py
```

`bot/bingx` остаётся в DIRS, хотя папки нет (пустая, удалена 01.12): несуществующий путь site и проверки пропускают.

Итого .py в корне — только эти: run, fast_tier, fast_server, fast_px, liq_stream, watchdog, spike_collector,
bingx_trader, core_config, project_paths. Ручные инструменты — в tools/, модули run.py — в core/ и screener/.

Данные в корне: страницы *.html, ручные JSON (unlocks.json, events.json, watch.json, reservoir.json …), заметки *.md.

## Дерево папок

```
core/               общее: сеть, Binance API, модели, UTC, замки, хранение снимков, Телеграм, почта
screener/           анализ монет внутри прогона: analytics_*, detectors_*, lab_junctions
screener/jobs/      шаги прогона отдельным процессом: near_move, market_bg, intraday_archive, depth_* …
screener/sources/   сбор данных из сети: binance_fetch, binance_crowd, cryptoquant_fetch, *_coinglass (выключены)
bot/                быстрый бот без цикла: книги, фон, пузыри, fast_state, разборы, own_mm, cg_shot
render/             сборка HTML: intro, accuracy, book, journal, flow и старые страницы
fast_site/          статические страницы бота на 8765: index.html (орбита), galaxy.html (главная `/`), lake.html
config/             ключи и настройки (вне git): config.json, telegram_config.json, favorites.json …
output/             всё, что пишут боты: журналы, состояния, логи *.log, runs/, flow/*.svg
cq_v2/              архив рынка: intraday/*.jsonl (главный вход бота), liq/, archive/ (gz), дневки CryptoQuant
hourly/, cache/     часовые свечи Binance и кэш ответов
tools/              ручные инструменты: никто не импортирует и не запускает (fill_unlocks, fundamental_revenue)
claude/research/    проверки (layout_check, test_*, bot_test.sh, replay_*), mm_flush, исследования и их данные
archive/            неиспользуемое: старый код, черновики дизайнов, исследования без ссылок
history/            данные исследований сентября (hist 5м+фандинг, hist3m 3м+OI, tick 3м+дельта) — живой код не читает, хранится
docs/               документы: FILES.md (опись модулей с 25.08), CONTEXT, PROJECT, SOURCES, долги, «Документация по новому дизайну» (FLOW)
```

## Слои файлов (Ш2, 02.12)

В каждом .py корня и папок DIRS сразу после docstring — строка `# Слой: <слой> — <что за файл>`; смешанный файл помечен
`(смешано: …)` — что в нём из чужого слоя. Слои: модель (получение и хранение данных), контроллер (расчёты), вид (HTML/SVG),
вход (запускаемые процессы корня), бот (bot/*), служебное (настройки, пути, утилиты, tools/*). Всего 145 файлов (после удалений 03.12):
контроллер 64, модель 31, вид 24, бот 11, вход 8, служебное 7.

- корень — вход 8, служебное 2
- `core/` — модель 6, служебное 3, вид 1
- `screener/` — контроллер 54
- `screener/jobs/` — контроллер 10, модель 9
- `screener/sources/` — модель 16
- `bot/` — бот 11
- `render/` — вид 23
- `tools/` — служебное 2

Смешанные (кандидаты на вынос; в скобках — чужой слой внутри):
- `bingx_trader.py` — вход (модель — запросы к API BingX)
- `fast_px.py` — вход (модель — цены Binance)
- `fast_tier.py` — вход (модель — запросы Binance; контроллер — правила входа; бот — книги)
- `liq_stream.py` — вход (модель — запись cq_v2/liq и liq_sides.json)
- `run.py` — вход (модель — тикеры Binance; служебное — отправка в Телеграм)
- `spike_collector.py` — вход (модель — запросы Binance и журнал всплесков)
- `core/core_http.py` — модель (служебное — log для всех модулей)
- `core/send_brief_telegram.py` — вид (служебное — отправка в Телеграм)
- `screener/analytics_leaders.py` — контроллер (модель — тикеры и первая свеча Binance)
- `screener/analytics_vortex.py` — контроллер (модель — read_symbol тянет свечи Binance; вид — HTML-отчёт)
- `screener/jobs/btc_pulse.py` — контроллер (модель — запросы Binance и Coinbase)
- `screener/jobs/depth_fetch.py` — модель (контроллер — поиск толстых заявок)
- `screener/jobs/depth_tick.py` — модель (контроллер — поиск плит)
- `screener/jobs/market_bg.py` — контроллер (модель — CoinGecko, сканер TradingView, тикеры Binance)
- `bot/bubble_bot.py` — бот (модель — запросы Binance)
- `bot/bubbles.py` — бот (модель — интерес и свечи Binance)
- `bot/cg_shot.py` — бот (модель — Coinglass; служебное — отправка в Телеграм)
- `bot/fast_review.py` — бот (модель — свечи и интерес Binance)
- `bot/fast_state.py` — бот (модель — свечи, спот и интерес Binance)
- `bot/surge_journal.py` — бот (модель — свечи и цены BingX)
- `render/render_accuracy.py` — вид (контроллер — build_data, части журнала, сессии)
- `render/render_book.py` — вид (контроллер — счёт книги по fast_state)
- `render/render_coin.py` — вид (модель — свечи Binance; контроллер — журнал, история, книга, запись verdict_log)
- `render/render_common.py` — вид (контроллер — _num/_get/_pick)
- `render/render_dashboard.py` — вид (контроллер — build_slices)
- `render/render_flow_report.py` — вид (контроллер — _background)
- `render/render_intro.py` — вид (контроллер — данные очереди, запись stars.json)
- `render/render_orbit.py` — вид (модель — BTC через core_binance; контроллер — orbit_market)
- `render/render_page.py` — вид (контроллер — build_pages собирает данные)
- `render/render_podium.py` — вид (контроллер — чтение и разбор whales, btc_pulse, near_move)
- `render/render_scheme.py` — вид (контроллер — чтение и разбор whales, btc_pulse, near_move)

## Поток данных

```
Binance REST ─┬─ run.py: анализ монет (screener: analytics_candidate + detectors_*)
              │     → pulse.json, output/leaders.json, output/pump_leaders.json, output/runs/
              ├─ sources/binance_fetch → output/binance_fetch.json, coinglass_fetch.json (штамп свежести, ворота публикации)
              ├─ jobs/near_move → output/near_move.json, queue_state.json, queue_log.jsonl
              ├─ jobs/intraday_archive, backfill_* → cq_v2/intraday/*.jsonl   ← ГЛАВНЫЙ ВХОД БОТА
              ├─ jobs/market_bg (+pump_pot) → output/market_bg.jsonl, btc_clock.json, market_cap.jsonl, pump_pot.json
              ├─ jobs/depth_fetch → output/depth.json (стакан в book.html)
              ├─ jobs/liq_log, oi_types, btc_pulse, entries_score, reputation_cq, forecast_log → output/*
              └─ sources/binance_crowd → output/coinglass_crowd.json
CryptoQuant ── jobs/cq_scheduler → sources/cryptoquant_fetch → cq_v2/<монета>.json → reputation_cq
Binance WS ─── liq_stream → cq_v2/liq/<дата>.jsonl, output/liq_sides.json

fast_tier ← cq_v2/intraday, cq_v2/liq, pulse.json, output/{leaders, pump_pot, btc_clock, queue_log, fast_pause, own_mm}.json
   → output/paper_fast3|paper_queue|paper_wake (.json/.jsonl), board_now.json
   → bingx_trader → BingX → output/bingx_state.json, bingx_orders.jsonl
   → bot/own_mm (+ claude/research/mm_flush.py) → output/own_mm.json
   → bot/fast_review, bot/cg_shot (Телеграм)
   → bot/fast_state → output/fast_state.json → render/render_book → book.html
                                              → fast_server :8765 (ws) → fast_site/index.html (орбита)
   fast_px правит цены в fast_state.json

run.py → render_intro → intro.html    run.py → render_accuracy → accuracy.html    run.py → make_flow → flow.html
run.py → render_page → dashboard/brief/podium/coin/index.html (попутно output/plots_live.json — его читает forecast_log!)
watchdog (из run.py) держит liq_stream, fast_tier, fast_server
```

Порядок шагов прогона — screener/jobs/README.md.

## Как запустить всё с нуля

```
.venv/bin/python project_paths.py                    # только после пересоздания .venv
.venv/bin/python run.py --loop                        # ЕДИНЫЙ ЗАПУСК (04.12): гасит прежние копии прогона, по порядку
                                                      # поднимает и ждёт: страницы 8799 → сайт бота 8765 → liq_stream →
                                                      # fast_tier --loop; дальше сторож раз в минуту (нет — запуск, лишние —
                                                      # гасит, порт молчит 3 проверки — перезапуск), depth_tick (нить), прогоны
.venv/bin/python run.py --stop                        # погасить ВСЁ, что запускает прогон (прогон, бот, оба сервера, поток,
                                                      # подпроцессы); посторонние python в папке только показывает
.venv/bin/python watchdog.py                          # что запущено (ничего не трогает)
```

Таблица служб и порядок — watchdog.py (SERVICES). Ctrl+C в прогоне остальное не гасит — для этого --stop.
НЕ УДАЛЯТЬ И НЕ ПЕРЕНОСИТЬ (владелец): claude/research/rules.md (правила бота R1–R88), claude/research/fast_bot_strategies.md,
hickery-dickery-clock.html, archive/html/* (дизайны).

fast_px запускает fast_state; spike_collector выключен. Перед kill — смотреть PID: 8765 — fast_server владельца.

## Как проверить после правки

```
.venv/bin/python claude/research/layout_check.py      # каждое имя модуля в одном месте, .pth, пути запуска во всём коде,
                                                      # правило слоёв по папкам (храповик LAYER_KNOWN); 0 — чисто
.venv/bin/python claude/research/config_names_check.py # каждое имя из core_config существует (храповик KNOWN_MISSING:
                                                      # 20 имён на 02.12 едут на умолчании); 0 — новых нет
.venv/bin/python claude/research/render_golden.py ... # стенд страниц: папки кода из project_paths.DIRS проверяемого кода; сборку ведёт сам run.render_report
.venv/bin/python claude/research/render_golden_js.py --run <сборка> --capture-dir <cap>   # JS: ошибки скриптов всех страниц + карточка по всем монетам (хэш содержимого) + орбита; --compare <A> <B> сверяет errors.txt и coin_all.json
.venv/bin/python claude/research/test_time_utc.py     # время только UTC во всём рабочем коде
.venv/bin/python claude/research/module_map.py        # пересобрать MODULES.md после переноса
zsh claude/research/bot_test.sh                       # после любой правки кода бота (ходит в сеть, ~15 мин)
.venv/bin/python claude/research/bot_golden.py ...    # бот «до/после»: --capture <cap> (сеть только здесь) → --run <cap> --out <A>
                                                      # [--code-rev <коммит>] → --compare <A> <B>; побайтно, без сети и без записи в output/
.venv/bin/python claude/research/jobs_golden.py ...   # шаги прогона «до/после» (near_move, market_bg и др. — входы бота): те же три команды,
                                                      # файлы каждого шага в <A>/result/<шаг>/; захват ходит в сеть и идёт долго
```

Процессы: run.py --loop (один), fast_tier --loop, liq_stream, fast_server, fast_px, http.server 8799.
Страницы 200: 8765 `/`, `/index.html`, `/state.json`; 8799 `/intro.html`, `/accuracy.html`, `/book.html`.
Должны обновляться:
- раз в 3 мин (бот): output/paper_fast3.json(l), paper_queue.json, board_now.json, fast_state.json, fast_tier.log, book.html
- поток: cq_v2/liq/<сегодня>.jsonl, output/liq_sides.json
- раз в 30 мин (прогон): pulse.json, intro.html, accuracy.html, cq_v2/intraday/btc.jsonl, output/leaders.json, pump_leaders.json,
  near_move.json, queue_log.jsonl, queue_state.json, reputation.json, forecasts.jsonl, market_bg.jsonl, btc_clock.json,
  pump_pot.json, entries_score.json, depth.json

## Страницы

| страница | что | кто собирает | где открыть |
|---|---|---|---|
| intro.html | очередь, первый экран | run → render/render_intro | 8799 |
| accuracy.html | журнал точности | run → render/render_accuracy | 8799 |
| book.html | книга бота | fast_tier → bot/fast_state → render/render_book, каждые 3 мин | 8799 |
| fast_site/index.html | орбита бота, данные по сокету из output/fast_state.json | статичная; данные — fast_server | 8765 `/index.html` (`/` отдаёт galaxy.html) |
| flow.html?coin=<монета> | экран-поток монеты; рисунки output/flow/<монета>.svg | run → render/make_flow | 8799 |
| coin.html (+ #SYM) | ГЛАВНАЯ карточка монеты: весь функционал медленного бота; открывается из орбиты intro по клику на звезду | run → render/render_page → render_coin | 8799 |
| hickery-dickery-clock.html | страница владельца «Clock» (добавлена им 03.12, написана вручную): часы и цены монет прямо из браузера (Binance, Bybit); боты и рендер её не собирают и не читают | никто — статичный файл, НЕ удалять и не переносить | 8799, GitHub Pages `/hickery-dickery-clock` |
| dashboard/brief/podium/index/journal.html | старые страницы (на удаление потом) | run → render/render_page, render_journal | 8799 |

### История экранов (со слов владельца 01.12, сверено с кодом)

1. **Дашборд** — `dashboard.html` (render_dashboard): первый основной экран. Внутри: список всей выборки (render_table),
   карточка монеты окном (render_card), сверху позже — орбита (render_orbit, «верхний экран дашборда»).
2. **Зал** — `podium.html` (render_podium): стена лидеров для быстрого отслеживания. Из него: карточка-пейзаж монеты
   (render_cardscene, собирается в браузере, отдельного html нет), AI-поток (make_flow → `flow.html?coin=`), дашборд.
3. **Сводка** — `brief.html` (render_scheme): кристалл с очередью-сообщениями, слева часы торговли «до роста / слив»
   (output/schedule.json), справа киты Hyperliquid через Coinglass (output/whales.json — стоит с 29.09, 401),
   снизу лента новостей. Владелец давно не трогал.
4. **Свет / орбита очереди** — `intro.html` (render_intro), стартовый экран оболочки `index.html` (render_shell):
   звёзды — монеты, которые скоро пойдут; планета «точность» → журнал `accuracy.html` (фон доски, BTC, медиана — для калибровки);
   «книга» → `book.html` быстрого бота. Слева внизу — остатки ранних стратегий быстрого бота.
5. **Быстрый бот** — отдельная страница только в домашней сети: орбита `fast_site/index.html` на 8765 по сокету,
   потом галактика (`/`) и озеро. С медленным ботом связаны видом и общими данными; бот — раз в 3 мин, прогон — раз в 30 мин.
   В коде бота сейчас три книги: «всплеск/вынос», «пробуждение», «очередь» (fast_tier: step, wake_step, queue_step).

## На удаление потом (сейчас НЕ трогать — они работают)

**coin.html (render_coin) — НЕ на удаление (владелец 01.12):** главная карточка монеты, в ней собран весь функционал медленного бота
со всеми данными; открывается из орбиты intro.html по клику на звезду (render_intro.py:2310 → coin.html#SYM). Центр выноса логики в analytics.
Страницы и генераторы: dashboard/brief/podium/index/journal.html, galaxy, lake, render_page (кроме сборки coin.html) и всё под ним.
analytics только для страниц: analytics_stars, flatwatch, portfolio, actionlog, decisions, action, calendar, coinglass, demand,
exit, flow, hyperliquid, link, permission, reservoir, rr, size, squeeze.
Письма: send_brief_email, forecast_diff — удалены 03.12. Coinglass (выключен флагом): *_coinglass, sources_coinglass.
Прочее: sources_hyperliquid, reservoir_fetch, alts_schedule, backfill_binance, (junction_log и lab_scan удалены 03.12),
spike_collector, spike_report, bubble_bot.
Ловушки при удалении: render_report без build_pages выходит с False (intro/accuracy не соберутся); plots_live.json замёрзнет
и перекроет прогнозы (forecast_log.live_map); fast_server `/` отдаёт galaxy.

## Замечено попутно (не чинилось)

- cq_v2/<монета>.json не обновляются с 16.11 — reputation_cq считает по старым дневкам CQ.
- output/queue_log.jsonl 1.3 ГБ (28.10 было 683 МБ), forecasts.jsonl 44 МБ читается целиком каждый прогон.
- bot/book_fon.py:39 импортирует paper_sight, которого нет — ветка мёртвая.
- intro.html ссылается на marks.html, которого нет.
- render_accuracy.py --write теперь пишет в корень (REPORT_PATH.parent), туда же, куда run; старая запись «пишет в
  output/accuracy.html» устарела.
- module_map не видит запуски через `str(base / "render" / "make_flow.py")` и `.../cq_scheduler.py`: в MODULES.md
  make_flow и cq_scheduler числятся «никто не запускает», хотя их запускает run.py.
