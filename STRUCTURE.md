# Структура проекта (28.11, рефакторинг)

## ГДЕ ОСТАНОВИЛИСЬ (28.11, 15:45 UTC) — рефакторинг на паузе по слову владельца

- Сделан только этап 1: неиспользуемое перенесено в archive/ (ничего не удалено), 11 локальных коммитов поверх метки
  `pre-refactor-2811`. После него оба бота и все страницы работали (прогон 15:40 UTC прошёл до конца).
- Этапы 2 (разнести по папкам) и 3 (архитектура, дубли, связи) — не начаты.
- **Push в run.py выключен** (run.py:869–875, закомментировано). Вернуть: раскомментировать блок и перезапустить run.py.
- Откатить весь этап 1: `git reset --hard pre-refactor-2811` (осторожно: снесёт и незакоммиченные данные) или
  `git revert` коммитов «refactor: archive/…» по одному.
- Открытое, не чинилось: на демо-счёте BingX 0,05 VST — зеркало с 20.11 не входит («нет маржи»); сервер 8799 ручной
  (`python3 -m http.server 8799 --bind 127.0.0.1` из корня), после перезагрузки сам не поднимется; в run.py нет замка
  от второго запуска; конфиги config/email_config.json и telegram_config.json стоят в индексе git как удалённые.
- Команда агентов: .claude/agents/ (architect → executor → reviewer → tester).
- **ДИЗАЙНЫ НУЖНЫ ВЛАДЕЛЬЦУ (28.11)** — ни одну страницу и ни один черновик дизайна не удалять, «на удаление потом»
  ниже — только про код, не про дизайны. Черновики лежат целыми: archive/html/root/ (bg_H, brief_eclipse, coin_proto,
  proto_card, proto_hall_marks…) и archive/html/fast_site/ (chipmunk, deep_galaxy, deep_iceberg, deep_roots,
  design_original, machine, flow, proto, hint_capsule_demo). Живые дизайны — galaxy, lake, orbit, intro, accuracy, book, coin и др.

Точка отката: git-метка `pre-refactor-2811`. На время рефакторинга push в run.py выключен (коммиты локальные).

Порядок работ (владелец 28.11):
1. аккуратно почистить неиспользуемое (то, до чего код не дотягивается) → archive/;
2. структурировать и разнести по папкам;
3. грамотная архитектура: дубли, лишние зависимости и связи.
После всех трёх этапов не ломается НИЧЕГО — все страницы и шаги работают как сейчас.
Удаление ненужных модулей и страниц — поочерёдно и сильно потом, отдельной задачей (список — в конце файла).

Нельзя сломать: открытие и закрытие сделок быстрым ботом (fast_tier, paper_book_base, bingx_trader),
книга book.html, орбита fast_site/index.html (8765), очередь intro.html, журнал accuracy.html.

---

## План этапа 2 (01.12)

Механика: плоские имена модулей + project_paths.py в корне кладёт папки core/ screener/ screener/jobs/ screener/sources/
bot/ bot/bingx/ render/ в sys.path (подключён из core_config, run.py, fast_px). Скрипты, которые запускают по имени
(`[sys.executable, "near_move.py"]`, watchdog, pgrep), получают прокладку в корне: `project_paths.shim(__name__, "путь")`.
Корень данных — ROOT/BASE_DIR, все `Path(__file__).parent` в переносимом файле заменяются в том же коммите.
НЕ переносятся на этапе 2: core_config.py (fast_tier переписывает его текст), fast_tier.py (тесты подменяют его атрибуты
и читают исходник), bingx_trader.py (смотрит mtime файлов в корне), mm_flush.py. Имя core_paths не заводить (render_accuracy).
Опасность — тихие сбои: в fast_tier 95 веток `except ImportError: умолчание`, bingx_trader.py:518 без BINGX_BOOKS шлёт все книги.

Шаги (каждый — коммит, между прогонами run.py :05/:35, шаги бота — после цикла):
1 каркас (папки, project_paths, 3 строки импорта) → перезапуск всех долгих процессов
2 сверка find_spec + научить test_time_utc искать по папкам → bot_test
3 render/ страничные (на удаление потом)   4 core/ без бота   5 core_binance   6 core_http (+bot_test, перезапуск fast_tier)
7 detectors_*   8 analytics_* + lab_junctions   9 screener/sources   10 screener/jobs пачками   11 render/ живые
12 bot/ без торговли   13 paper_book_base, book_fon, bubbles (+bot_test)   14 тесты в bot/tests (по желанию)
bot_test.sh ходит в сеть (~15 мин, кэша нет) — только после шагов 1, 2, 6, 13, 14.

## Две части

**Быстрый бот** — `fast_tier.py --loop`, цикл 3 мин. Книги «всплеск/вынос», «очередь», «пробуждение», зеркало на BingX.
**Медленный бот** — `run.py --loop`, по закрытию получасовок. Анализ всех монет, очередь, фон рынка, страницы intro и accuracy.
Быстрый бот питается тем, что посчитал медленный (pulse.json, leaders.json, queue_log, cq_v2/intraday, btc_clock, pump_pot).

## Поток данных

```
Binance REST ─┬─ run.py: анализ монет (analytics_candidate + detectors_*)
              │     → pulse.json, output/leaders.json, output/pump_leaders.json, output/runs/
              ├─ binance_fetch → output/binance_fetch.json, coinglass_fetch.json (штамп свежести, ворота публикации)
              ├─ near_move → output/near_move.json, queue_state.json, queue_log.jsonl (1.3 ГБ)
              ├─ intraday_archive / backfill_* → cq_v2/intraday/*.jsonl   ← ГЛАВНЫЙ ВХОД БОТА
              ├─ market_bg (+pump_pot) → output/market_bg.jsonl, btc_clock.json, market_cap.jsonl, pump_pot.json
              ├─ depth_fetch → output/depth.json (стакан в book.html)
              ├─ liq_log, oi_types, btc_pulse, entries_score, reputation_cq, forecast_log → output/*
              └─ binance_crowd → output/coinglass_crowd.json
CryptoQuant ── cq_scheduler → cryptoquant_fetch → cq_v2/<монета>.json → reputation_cq
Binance WS ─── liq_stream → cq_v2/liq/<дата>.jsonl, output/liq_sides.json

fast_tier ← cq_v2/intraday, cq_v2/liq, pulse.json, output/{leaders, pump_pot, btc_clock, queue_log, fast_pause, own_mm}.json
   → output/paper_fast3|paper_queue|paper_wake (.json/.jsonl), board_now.json
   → bingx_trader → BingX → output/bingx_state.json, bingx_orders.jsonl
   → own_mm (+ claude/research/mm_flush.py) → output/own_mm.json
   → fast_review, cg_shot (Телеграм)
   → fast_state → output/fast_state.json → render_book → book.html
                                          → fast_server :8765 (ws) → fast_site/index.html (орбита)
   fast_px правит цены в fast_state.json

run.py → render_intro → intro.html    run.py → render_accuracy → accuracy.html
run.py → render_page → dashboard/brief/podium/coin/index.html (попутно output/plots_live.json — его читает forecast_log!)
watchdog (из run.py) держит liq_stream, fast_tier, fast_server
```

## Живые модули и куда они лягут (этап 2)

**Корень — входы** (по ним запускают и ищет сторож, остаются прокладками):
run.py, fast_tier.py, fast_server.py, fast_px.py, liq_stream.py, watchdog.py, bingx_trader.py

**core/** — общее: core_config (пороги), core_http, core_binance, core_models, core_lock, core_tail, core_time,
config (ключи), candle_gate, sources_storage, send_brief_telegram (→ core/telegram), paths (новый: корень данных)

**screener/** — анализ монет: analytics_candidate, analytics_metrics, analytics_indicators, analytics_intraday,
analytics_klinger, analytics_levels, analytics_liqmap, analytics_momentum, analytics_scoring, analytics_strategy,
analytics_veto, analytics_buzz, analytics_unlocks, analytics_leaders, analytics_manual(_fields), analytics_pulse,
analytics_vortex, analytics_profile, analytics_regime, lab_junctions, detectors_* (dexe, taiko, squeeze, volume_surge, flow, flow_*)

**screener/jobs/** — шаги-подпроцессы run: near_move, analytics_bottom, oi_types, btc_pulse, liq_log, intraday_archive,
backfill_intraday, backfill_gaps, archive_intraday, depth_fetch, depth_tick, market_bg, pump_pot, entries_score,
reputation_cq, forecast_log, cq_scheduler

**screener/sources/** — binance_fetch, binance_crowd, cryptoquant_fetch, external_data, sources_external, live_day, coinglass_fetch

**bot/** — fast_state, fast_review, paper_book_base, book_fon, bubbles, market_bubbles, stars_new, own_mm + mm_flush,
cg_shot, surge_journal, lab_pick_top;  bot/bingx/ — bingx_trader;  bot/tests/ — bot_test.sh, replay_*, test_*.py

**render/** — render_book, render_book_assets, render_intro, render_accuracy, render_journal
и (пока живые, на удаление потом) render_page, render_dashboard, render_orbit, render_coin, render_brief, render_podium,
render_scheme, render_shell, render_css, render_voice, render_blocks, render_card, render_cardscene, render_common,
render_flow_report, render_svg, render_table, render_theme, make_flow

**Ловушка переноса:** в 89 файлах корень данных = `Path(__file__).parent`. Перенесённый файл без core/paths молча пишет не туда.

## Проверка после каждого шага

Процессы: run.py --loop (один), fast_tier --loop, liq_stream, fast_server, fast_px, http.server 8799.
Страницы 200: 8765 `/`, `/index.html`, `/state.json`; 8799 `/intro.html`, `/accuracy.html`, `/book.html`.
Должны обновляться:
- раз в 3 мин (бот): output/paper_fast3.json(l), paper_queue.json, board_now.json, fast_state.json, fast_tier.log, book.html
- поток: cq_v2/liq/<сегодня>.jsonl, output/liq_sides.json
- раз в 30 мин (прогон): pulse.json, intro.html, accuracy.html, cq_v2/intraday/btc.jsonl, output/leaders.json, pump_leaders.json,
  near_move.json, queue_log.jsonl, queue_state.json, reputation.json, forecasts.jsonl, market_bg.jsonl, btc_clock.json,
  pump_pot.json, entries_score.json, depth.json
- bot_test.sh — после любой правки кода бота.

## Уже в archive/ (этап 1)

archive/py/{old_tests, patches, probes, copies, labs, replaced, unused} — 55 модулей без единой живой ссылки
archive/html/{root, fast_site} — 20 черновиков страниц
archive/old/{prev, helpers, path, backup_1108}
archive/research/ — 109 скриптов исследований без живых ссылок (данные и .md остались в claude/research/;
  после переноса эти скрипты ищут данные рядом с собой, т.е. в archive/research/ — для запуска их надо вернуть)
В claude/research/ остались 61 скрипт: боевое (bot_test.sh, replay_*, test_*, mm_flush, circ_table), писатели файлов для живого
  кода (recount_stop15, recount_new_rules, own_life, hist30) и скрипты, названные командами в SCHEDULE/HANDOFF/TASKS/памяти.
archive/old/_old_runs_20260916_1936UTC — его читали только скрипты, ушедшие в archive/research/

## На удаление потом (сейчас НЕ трогать — они работают)

Страницы и генераторы: dashboard/brief/podium/coin/index/journal/flow*.html, galaxy, lake, render_page и всё под ним, make_flow.
analytics только для страниц: analytics_stars, flatwatch, portfolio, actionlog, decisions, action, calendar, coinglass, demand,
exit, flow, hyperliquid, link, permission, reservoir, rr, size, squeeze.
Письма: send_brief_email, forecast_diff.  Coinglass (выключен флагом): *_coinglass, sources_coinglass.
Прочее: sources_hyperliquid, reservoir_fetch, alts_schedule, backfill_binance, junction_log, lab_scan, lab_tops, klinger_retro,
spike_collector, spike_report, bubble_bot.
Ловушки при удалении: render_report без build_pages выходит с False (intro/accuracy не соберутся); plots_live.json замёрзнет
и перекроет прогнозы (forecast_log.live_map); fast_server `/` отдаёт galaxy.

## Замечено попутно (не чинилось)

- cq_v2/<монета>.json не обновляются с 16.11 — reputation_cq считает по старым дневкам CQ.
- output/queue_log.jsonl 1.3 ГБ (28.10 было 683 МБ), forecasts.jsonl 44 МБ читается целиком каждый прогон.
- book_fon.py:39-44 импортирует paper_sight, которого нет — ветка мёртвая.
- intro.html ссылается на marks.html, которого нет.
- render_accuracy.py --write пишет в output/accuracy.html, не в корень; run зовёт его функцией — так и надо.
