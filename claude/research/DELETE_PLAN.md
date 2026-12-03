# Удаление мусора — по одному файлу (01.12)

Правило владельца: удалять по ОДНОМУ файлу, после каждого — полная проверка. Дизайны (archive/html/*) не трогать.
После каждого шага: layout_check → test_time_utc → render_golden (все страницы побайтно, coin.html первой) → module_map.
«+bot» — ещё bot_test.sh; правка core_config.py/fast_tier.py/bingx_trader.py замораживает входы BingX на 60 мин (bingx_trader.py:511).
Порядок правки: сначала убрать вызов (run.py и т.п.), потом git rm — иначе layout_check (пути запуска) упадёт. Номера строк снимать grep'ом.

## Очередь (от безопасного к рискованному)
1. screener/analytics_listing.py — никто не импортирует.
2–7. tools/bubbles_now, lab_tops, liq_links, coin_check, klinger_retro, check_journal — по одному; затем убрать "tools" и "bot/bingx" из DIRS, переставить .pth.
8. render/render_brief.py + импорт render_page.py:40.
9. render_page.build_page (:224–248).
10. Разовые скрипты claude/research (перед каждым grep по SCHEDULE.md и bot_test.sh): cg_review, cg_sheets, coin_watch, flush_bin_test,
    flush_cond_test, leader_break, mm_absorb, mm_absorb_alert, my_book, pump_ends, reentry_watch, sell_spike_alert, trade_facts, tv_collect,
    tv_footprint, tv_shot, utc_equiv, spikes/cg_signals, spikes/coll_cg.
11. bot/bubble_bot.py.   12. СДЕЛАНО 03.12: ветка analytics_flatwatch.collect_flat_watch.
13. bot/spike_report.py.  14. spike_collector.py + watchdog.py (строка сторожа) + core_config SPIKE_* (+bot).
15. СДЕЛАНО 03.12: screener/jobs/lab_scan.py + run.py (шаг «Перебор окон», LAB_SCAN_HOUR) + core_config:550 (+bot).
16. ЖДЁТ «да» (журнал читает ручной lab_junctions.py --journal; готовый коммит cd4147ee10 в ветке worktree-agent-aa1102e77deec46c3): screener/jobs/junction_log.py + run.py + core_config:693–694 (+bot); lab_junctions и analytics_regime ОСТАЮТСЯ (книга).
17. СДЕЛАНО 03.12: screener/forecast_diff.py, затем core/send_brief_email.py (почта не работала никогда) + вызовы в run.py.
18. depth_tick.py:47 (paper_first3 — файла нет) (+bot).   19. bot/book_fon.py:39 (paper_sight — модуля нет) (+bot).
20. СДЕЛАНО 03.12 (ветки по stem; ветки по book/rule оставлены, комментарий в шаблоне про paper_end — отдельным шагом): ветки render_book paper_end/crowd/fast/bottom/first3 (в BOOKS только paper_fast3 и paper_wake) (+bot).
21. файлы данных, которые никто не читает, по одному (список в отчёте architect 01.12: корневые json/zip/csv, output/lab_*, spike_*, windows,
    junction_*, flat_watch, forecast_changes/score, arkham_*, verdicts.json и др.). fast_tier_utc3_до_0610.log НЕ трогать (читает surge_journal).
22. мёртвые константы core_config (68 шт., SIGHT_*, FIRST3_END_*, END_*, SECOND_*, FOLLOW_*, WATCH_*, SIDE_*, …) (+bot).

## Спросить владельца (не удалять без ответа)
- COINGLASS — НЕ УБИРАТЬ НИ В КОЕМ СЛУЧАЕ (владелец 01.12). Не трогать: шаг «Киты» (401 с 29.09), etf/netflow/crowd_coinglass, sources_coinglass, unlocks/balances for_screens и analytics_coinglass
  (старые файлы 24.09/29.08 попадают в данные карточки — удаление меняет coin.html). Было слово 24.09 «coinglass-файлы не трогай».
- CRYPTOQUANT — НЕ УБИРАТЬ (владелец 01.12: «аналогично» Coinglass — подписка не оплачена, вернётся). cq_scheduler, cryptoquant_fetch, cq_v2/<монета>.json — в рабочем виде.
- tools/fill_unlocks, tools/fundamental_revenue — ручной ввод unlocks.json и fundamental_revenue.json (живые входы).
- Скрипты под расписания в claude/research (tick, next, hourly_runners, hourly_review, fast_days, stars_journal, watch_review,
  session_first_hours) и test_btc_fall.py (нет в bot_test.sh).
- render_intro.py:369–863 старая ветка collect_items (при STARS_NEW_ONLY=True мёртвая) + analytics_profile; verdict_log.jsonl (140 МБ) и verdicts.json
  в render_coin.py:708–729 (журнал вердиктов, читал только check_journal).
- cq_v2/hist, hist3m, tick → перенесены в history/ (01.12, владелец: «пусть лежат»).
- Корневые .md (CONTEXT, PROJECT, LIQ_TECHDOLG, PROMPT_DAILY_NEWS, SOURCES, TARIFFS_EXIT, techdebt-coinglass, ДОЛГ_ЖУРНАЛ, 00-HANDOFF-context).

## Найдено попутно
- external_data.py и sources_external.py — почти одинаковые, используются оба → слить в модели, не удалять.
- В M/V/C служебные: core_config, run.py, fast_tier.py, bingx_trader.py, fast_server.py — остаются в корне (запуск по имени, тесты, mtime);
  watchdog → core/; fast_px, liq_stream → model/ (правка строк запуска); project_paths — инфраструктура импорта.
