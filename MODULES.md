# Карта модулей

Собрано автоматически по исходникам: `.venv/bin/python claude/research/module_map.py` (ничего не импортирует и не запускает). Перегенерировать после каждого переноса.

Обозначения: **берёт** — что модуль импортирует из модулей проекта (имена); **кому нужен** — кто импортирует его и что берёт; (поздно) — импорт внутри функции; **запускает** / **запускают** — подпроцессом по имени файла; **данные** — упомянутые файлы.

## Сводка

- модулей: 158; по папкам: bot 13, core 11, render 24, screener 56, screener/jobs 21, screener/sources 16, tools 8, корень 9
- никто не импортирует и не запускает (входы или кандидаты на проверку): analytics_listing, bubble_bot, bubbles_now, check_journal, coin_check, cq_scheduler, cryptoquant_fetch, fill_unlocks, fundamental_revenue, klinger_retro, lab_tops, liq_links, make_flow, sources_coinglass, spike_report

## корень

### bingx_trader
ТОРГОВЛЯ НА BINGX (30.09, владелец: «настрой торговлю в реале на BingX через субаккаунт»; «5 ордеров со стопами на 2 доллара на позицию»).

- берёт: `core_config` (поздно): BINGX_BOOKS, BINGX_FREEZE_AFTER_EDIT_MIN
- кому нужен: `fast_state` (cfg, request); `fast_tier` (on_events)
- запускает: `core_config`, `fast_tier`
- данные: bingx_config.json, bingx_orders.jsonl, bingx_state.json, paper_fast3.json, paper_queue.json, paper_wake.json

### core_config
Единая точка конфигурации проекта.

- кому нужен: `analytics_actionlog` (BASE_DIR); `analytics_bottom` (BASE_DIR, BOARD_END_MIN_COINS, BOARD_END_SHARE, BOTTOM_APPROACH_PCT, BOTTOM_BUBBLE_FRESH_4H, BOTTOM_BUBBLE_OI_PCT, BOTTOM_BUBBLE_SIGMA, BOTTOM_CHASE_PCT …); `analytics_buzz` (MEME_TICKER_HINTS, OBV_ACCUMULATION, RVOL_COOL, RVOL_HOT, RVOL_WARM, SECTOR_MAP, VIRAL_SECTOR_KEYWORDS); `analytics_calendar` (BASE_DIR); `analytics_candidate` (BUCKET_SCOUT); `analytics_coinglass` (BASE_DIR); `analytics_decisions` (BASE_DIR); `analytics_demand` (BASE_DIR); `analytics_flatwatch` (BASE_DIR); `analytics_leaders` (ANOMALY_PATH, ANOMALY_RATIO_MIN, LEADERS_ARCHIVE_PATH, LEADERS_MAX_AGE_DAYS, LEADERS_PATH, MIN_QUOTE_VOLUME_24H, PUMP_DONE_DROP, PUMP_DONE_H …); `analytics_metrics` (ANOMALY_WINDOW, FROZEN_MAX_CHANGE_PCT, FROZEN_TAIL_MIN, FROZEN_TAIL_PCT, LEADERS_PATH, MIN_BAR_FILL, MIN_HISTORY_DAYS, VOL_MEDIAN_WINDOW); `analytics_profile` (BASE_DIR, PROFILE_BOTTOM_DAYS, PROFILE_FUND_MIN, PROFILE_LEAD_PCT, PROFILE_LIQ_RATIO, PROFILE_LOW_WINDOW_D, PROFILE_MAX_DAYS, PROFILE_MAX_LEADERS …); `analytics_regime` (REGIME_BRANCH_BARS, REGIME_CURVE_BARS, REGIME_FLOW_BARS, REGIME_HURST_BARS, REGIME_PE_BARS); `analytics_reservoir` (BASE_DIR); `analytics_rr` (MIN_RR_TRADABLE); `analytics_scoring` (BUCKET_GOOD, BUCKET_SCOUT, BUCKET_STRONG, OBV_STRONG, RVOL_HOT, SURGE_STRONG); `analytics_stars` (LEADERS_PATH); `analytics_strategy` (MIN_RR_TRADABLE); `analytics_veto` (VETO_BLOCKING_SEVERITY, VETO_FUNDING_ABS, VETO_MAX_ATR_PCT, VETO_MIN_OI_USD, VETO_MIN_SPOT_RATIO); `analytics_vortex` (BASE_DIR, OUTPUT_DIR, VORTEX_DAY_BARS, VORTEX_DIV_EPS, VORTEX_DIV_MIN_GAP, VORTEX_DIV_WINDOW, VORTEX_ENTRY_BARS, VORTEX_ENTRY_GAP …); `archive_intraday` (ARCHIVE_KEEP_DAYS, BASE_DIR); `backfill_gaps` (BASE_DIR); `backfill_intraday` (BACKFILL_BARS, BACKFILL_MIN_BARS, BASE_DIR); `binance_crowd` (BASE_DIR, BINANCE_FAPI); `binance_fetch` (BASE_DIR, BINANCE_FETCH_MAX_COINS, BINANCE_FETCH_THREADS); `bingx_trader` (BINGX_BOOKS, BINGX_FREEZE_AFTER_EDIT_MIN); `btc_pulse` (BASE_DIR, COINGLASS_ENABLED); `bubbles` (FAST_BUBBLE_OI_PCT, FAST_BUBBLE_SIGMA); `bubbles_now` (BASE_DIR); `cg_shot` (BASE_DIR, CG_SHOTS_KEEP); `check_journal` (BASE_DIR); `coinglass_fetch` (BASE_DIR, CG_HEADROOM, CG_RPM); `core_binance` (BINANCE_FAPI, BINANCE_SPOT); `core_http` (HTTP_BACKOFF_BASE, HTTP_RETRIES, MAX_WORKERS, REQUEST_TIMEOUT, USER_AGENT, WEIGHT_CAPACITY, WEIGHT_PENALTY_SEC, WEIGHT_REFILL_PER_SEC …); `core_models` (MIN_RR_TRADABLE); `depth_fetch` (BASE_DIR, DEPTH_LIMIT, DEPTH_MAX_COINS, DEPTH_MID_PCT, DEPTH_MIN_WALL_USD, DEPTH_NEAR_PCT, DEPTH_RANGE_PCT, DEPTH_RISING_PCT …); `depth_tick` (BASE_DIR, BINANCE_FAPI, BINANCE_SPOT, DEPTH_LIMIT, DEPTH_SPOT, DEPTH_TICK_MIN_SNAPS, DEPTH_TICK_REMOVED_MIN_MIN, WEIGHT_SOFT_LIMIT); `fast_review` (BASE_DIR, FAST3_TG_REVIEW); `fast_server` (BASE_DIR, FAST_SERVER_PORT); `fast_state` (BASE_DIR, FAST3_FLIP_OI1H, FAST3_SES_EXIT_H, FAST3_SES_LATE_SKIP_MIN, FAST3_SES_WAIT_MIN, FAST3_SKIP_DAYS, FAST3_SPIKE_MINQ, FAST3_SPIKE_PCT …); `fast_tier` (BASE_DIR, FAST3_ADD_MAX_MOVE, FAST3_ALL_COINS, FAST3_BOARD_DEEP, FAST3_BOARD_FLAT, FAST3_B_SKIP, FAST3_CG_SHOTS, FAST3_CLIMAX_BAR …); `intraday_archive` (ARCHIVE_FILL_BACK_BARS, ARCHIVE_HEALTH_HOURS, ARCHIVE_MIN_COVER_PCT, BASE_DIR, BINANCE_FAPI); `junction_log` (BASE_DIR, JUNCTION_KLINES, JUNCTION_RECENT_BARS); `lab_junctions` (BASE_DIR, JUNCTION_ANSWER_BARS, JUNCTION_HIT_PCT, JUNCTION_KL_GAP, JUNCTION_LEAD_MIN, JUNCTION_LEAD_TOP, JUNCTION_NEAR_MIN, JUNCTION_PAIR …); `lab_pick_top` (PICK_DELTA_NORM_X); `lab_scan` (BASE_DIR); `lab_tops` (BASE_DIR, BINANCE_FAPI, PUMP_JUMP_PCT); `liq_stream` (BASE_DIR, LIQ_FLUSH_SEC, LIQ_KEEP_DAYS, LIQ_SOURCES); `live_day` (BASE_DIR); `market_bg` (BASE_DIR, BG_WINDOW_H, LEADER_FLOW_BOARD_UP_PCT, LEADER_FLOW_HOURS, PUMP_LEADERS_PATH); `market_bubbles` (BASE_DIR); `near_move` (BASE_DIR, FAST_AGAINST_BLOCKS_INFLOW, MANY_LEADERS_LIFT_BEFORE_H, MANY_LEADERS_MIN_VOL, MANY_LEADERS_N, MANY_LEADERS_PCT, OI_DRY_PCT, OI_DRY_PENALTY …); `oi_types` (BASE_DIR); `own_mm` (BASE_DIR, OWN_MM_MANUAL); `paper_book_base` (BASE_DIR); `pump_pot` (BASE_DIR); `render_accuracy` (FIRST_HOLD_PLACE, FIRST_HOLD_RUNS); `render_blocks` (MAX_SYMBOLS, MIN_QUOTE_VOLUME_24H, MIN_RR_TRADABLE, VETO_FUNDING_ABS, VETO_MAX_ATR_PCT, VETO_MIN_OI_USD); `render_book` (BASE_DIR, BOOK_DAYS, BOOK_DEPOSIT, FAST3_SIZE, FIRST3_BE, FIRST3_PAUSE_H, FIRST3_SIZE, FIRST3_STREAK …); `render_coin` (COIN_KL_UP_BARS, COIN_MOMENT_POST_MIN, COIN_MOMENT_PRE_MIN, COIN_VX_WIN_BARS, FAST_BUBBLE_AFTER, FAST_BUBBLE_OI_PCT, FAST_BUBBLE_SIGMA, FAST_END_OI_PCT …); `render_dashboard` (ANOMALY_PATH, LEADERS_PATH); `render_intro` (BASE_DIR, FIRST_HOLD_PLACE, FIRST_HOLD_RUNS, LEADER_STARS_MEDIAN_MIN, LEADER_STARS_MIN_UP, PUMP_LEADERS_PATH, SIGHT_BOARD_GATE, SIGHT_LEADER_BREAK_H …); `render_orbit` (ANOMALY_PATH, LEADERS_MAX_AGE_DAYS, LEADERS_PATH, ORBIT_BG_SRC); `render_page` (REPORT_PATH); `reputation_cq` (BASE_DIR); `reservoir_fetch` (BASE_DIR); `run` (BASE_DIR, COINGLASS_ENABLED, COMMIT_MSG, EXCLUDE_TOKENS, FAST_PAUSE_MAX_SEC, FAST_PAUSE_RESUME_SEC, GIT_ADD_ALL_CHANGED, GIT_TIMEOUT_SEC …); `send_brief_email` (BASE_DIR, REPORT_PATH); `send_brief_telegram` (BASE_DIR, STARS_NEW_FUEL_H, STARS_NEW_ONLY); `sources_coinglass` (BASE_DIR); `sources_external` (BASE_DIR); `sources_hyperliquid` (BASE_DIR); `sources_storage` (LATEST_JSON, OUTPUT_DIR, RUNS_DIR, RUNS_KEEP); `spike_collector` (SPIKE_LOG_PCT, SPIKE_LOG_X); `stars_new` (BASE_DIR, STARS_NEW_FUEL_FUND_MIN, STARS_NEW_FUEL_FUND_ON, STARS_NEW_FUEL_H, STARS_NEW_FUEL_OI_MIN, STARS_NEW_OI5D_X, STARS_NEW_SKIP); `watchdog` (SPIKE_COLLECTOR_ENABLED)
- запускают: `bingx_trader`
- данные: anomaly_volume.json, index.html, latest.json, leaders.json, leaders_archive.json, pump_leaders.json, watch.json

### fast_px
ЦЕНА ИЗБРАННЫХ РАЗ В 3 МИНУТЫ, ПОКА НЕТ НОВОЙ ПОЛНОЙ СБОРКИ (18.10 01:10 UTC владелец: «давай тем что идут все таки цену

- берёт: `core_http`: get_json
- запускают: `fast_state`
- данные: fast_state.json, favorites.json

### fast_server
СЕРВЕР ЖИВОЙ СТРАНИЦЫ БЫСТРОГО БОТА (27.09, владелец: «отдельный сайт, обновление по сокету, сервер на моём компе, только из дома —

- берёт: `core_config`: BASE_DIR, FAST_SERVER_PORT
- запускают: `fast_tier`, `watchdog`
- данные: /coin.html, /galaxy.html, /index.html, /lake.html, /state.json, coin.html, fast_state.json, galaxy.html, index.html, lake.html

### fast_tier
ТРЁХМИНУТНАЯ СТУПЕНЬ (27.09, владелец: «зачем прогон для всех монет, если всплеск нужен только у тех, у кого был интерес за час —

- берёт: `bingx_trader` (поздно): on_events; `book_fon`: coin_fon, fon; `bubbles` (поздно): live; `core_config` (поздно): BASE_DIR, FAST3_ADD_MAX_MOVE, FAST3_ALL_COINS, FAST3_BOARD_DEEP, FAST3_BOARD_FLAT, FAST3_B_SKIP, FAST3_CG_SHOTS, FAST3_CLIMAX_BAR, FAST3_CLIMAX_HOLD_MIN, FAST3_CLIMAX_OI, FAST3_CLIMAX_RUN, FAST3_CLIMAX_SL …; `core_http`: get_json; `paper_book_base`: ARCH, rows_of
- кому нужен: `coin_check` (_liq_hourly); `fast_state` (short_list); `spike_collector` (SES_WIN, _liq_hourly, _spot_cvd7, crowd_of)
- запускает: `cg_shot`, `fast_review`, `fast_server`, `fast_state`, `own_mm`
- запускают: `bingx_trader`, `run`, `watchdog`
- данные: board_now.json, btc_clock.json, btc_fall.json, fast_entry_times.json, fast_pause.json, fast_state.json, fund7_cache.json, leaders.json, london_count.json, own_mm.json, paper_fast3.json, paper_fast3.jsonl, paper_queue.json, paper_queue.jsonl, paper_wake.json …

### liq_stream
ЖИВОЙ ПОТОК ЛИКВИДАЦИЙ (26.09, владелец: «да, подключай поток ликвидаций Binance»).

- берёт: `core_config`: BASE_DIR, LIQ_FLUSH_SEC, LIQ_KEEP_DAYS, LIQ_SOURCES; `core_http` (поздно): get_json; `sources_storage`: write_atomic
- запускают: `run`, `watchdog`
- данные: liq_sides.json

### run
Точка входа скринера.

- берёт: `analytics_candidate`: build_candidate; `analytics_leaders`: pump_leaders, tracked_symbols, update_leaders; `analytics_manual`: mark_done, report; `analytics_pulse`: record; `balances_coinglass` (поздно): auto_update; `binance_crowd` (поздно): auto_update; `binance_fetch` (поздно): collect; `candle_gate` (поздно): INTERVAL_S, boundary, target, wait_binance, wait_closed; `coinglass_fetch` (поздно): collect; `config` (поздно): load; `core_binance` (поздно): KLINES_CACHE, get_futures_tickers; `core_config` (поздно): BASE_DIR, COINGLASS_ENABLED, COMMIT_MSG, EXCLUDE_TOKENS, FAST_PAUSE_MAX_SEC, FAST_PAUSE_RESUME_SEC, GIT_ADD_ALL_CHANGED, GIT_TIMEOUT_SEC, LAB_SCAN_HOUR, LIQ_STREAM_ENABLED, LOOP_INTERVAL_SEC, MAX_SYMBOLS …; `core_http`: log; `core_models`: Candidate, FunnelStage, RunSnapshot; `crowd_coinglass` (поздно): auto_update; `etf_coinglass` (поздно): auto_update; `forecast_diff` (поздно): write; `forecast_log` (поздно): record, score; `netflow_coinglass` (поздно): auto_update; `render_accuracy` (поздно): render_accuracy; `render_intro` (поздно): render_intro; `render_page` (поздно): build_pages; `reputation_cq` (поздно): build; `reservoir_fetch` (поздно): auto_update; `send_brief_email` (поздно): send_after_run; `send_brief_telegram` (поздно): send_after_run; `sources_hyperliquid` (поздно): collect_hyperliquid; `sources_storage`: compare_with_previous, save_snapshot, write_atomic; `unlocks_coinglass` (поздно): auto_update; `watchdog` (поздно): check; `whales_coinglass` (поздно): collect
- запускает: `alts_schedule`, `analytics_bottom`, `archive_intraday`, `backfill_binance`, `backfill_gaps`, `backfill_intraday`, `btc_pulse`, `depth_fetch`, `depth_tick`, `entries_score`, `fast_tier`, `intraday_archive`, `junction_log`, `lab_scan`, `liq_log`, `liq_stream`, `market_bg`, `near_move`, `oi_types`, `render_journal`
- запускают: `watchdog`
- данные: _published.json, accuracy.html, alerts_sent.json, archive_state.json, book.json, coinglass_fetch.json, depth.json, fast_pause.json, fast_state.json, flow.html, galaxy_state.json, gaps.jsonl, index.html, intro.html, journal.html …

### spike_collector
СБОРЩИК ВСПЛЕСКОВ ОБЪЁМА (29.09, владелец: «у нас очень мало сделок для анализа, сделай такого же бота, который будет собирать всплески объёма

- берёт: `bubbles` (поздно): feats; `core_config`: SPIKE_LOG_PCT, SPIKE_LOG_X; `core_http`: get_json; `fast_tier` (поздно): SES_WIN, _liq_hourly, _spot_cvd7, crowd_of
- запускают: `watchdog`
- данные: spike_log.jsonl, spike_state.json

### watchdog
СТОРОЖ ПРОЦЕССОВ (29.09, владелец: «добавь в прогон, чтобы он проверял такие вещи и убивал лишние процессы, а нужные запускал, если их нет»).

- берёт: `core_config` (поздно): SPIKE_COLLECTOR_ENABLED
- кому нужен: `run` (check)
- запускает: `fast_server`, `fast_tier`, `liq_stream`, `run`, `spike_collector`

## bot

### book_fon
ФОН ДЛЯ КНИГ (27.09, владелец: «вход только при фоне, где правило работало»; поля — как в claude/research/trade_context.py).

- берёт: `paper_book_base` (поздно): ARCH, rows_of
- кому нужен: `fast_tier` (coin_fon, fon)

### bubble_bot
Пузырь-бот v2 «FLOW-полигон» — виртуальный полигон трёх этапов.

- данные: bubble_events.jsonl, bubble_manual.json, bubble_state.json, bubble_trades.jsonl, flow_watch.json

### bubbles
ПУЗЫРИ ДЛЯ БЫСТРОГО БОТА И СБОРЩИКА (30.09, владелец «заведи и проверь, что и где работает, а что нет по монетам»).

- берёт: `core_config`: FAST_BUBBLE_OI_PCT, FAST_BUBBLE_SIGMA; `core_http`: get_json
- кому нужен: `fast_tier` (live); `spike_collector` (feats)

### cg_shot
СКРИН COINGLASS В ТЕЛЕГРАМ НА ВХОДЕ И ВЫХОДЕ БЫСТРЫХ СДЕЛОК (27.09, владелец: «для быстрых сделок на открытии и на закрытии присылай

- берёт: `core_config` (поздно): BASE_DIR, CG_SHOTS_KEEP; `core_time`: msg_hm; `send_brief_telegram` (поздно): _send_to, chat_ids, load_config
- кому нужен: `fast_state` (links, send_text); `send_brief_telegram` (links)
- запускают: `fast_tier`
- данные: tg_queue.jsonl

### fast_review
РАЗБОР ВЫХОДА БЫСТРЫХ СДЕЛОК (27.09, владелец: «по быстрым в тг присылай выход — где позиция закрылась и итог, + разбор: можно было

- берёт: `core_config` (поздно): BASE_DIR, FAST3_TG_REVIEW; `core_http`: get_json; `send_brief_telegram` (поздно): load_config, send_telegram
- запускают: `fast_tier`
- данные: fast_reviews.json, fast_reviews.jsonl, own_mm.json, paper_fast3.jsonl, paper_wake.jsonl

### fast_state
ДАННЫЕ ЖИВОЙ СТРАНИЦЫ БЫСТРОГО БОТА (27.09, владелец: «два круга — вход и в работе, из круга всплеском монета и цена-цель / цена для

- берёт: `bingx_trader` (поздно): cfg, request; `cg_shot` (поздно): links, send_text; `core_config` (поздно): BASE_DIR, FAST3_FLIP_OI1H, FAST3_SES_EXIT_H, FAST3_SES_LATE_SKIP_MIN, FAST3_SES_WAIT_MIN, FAST3_SKIP_DAYS, FAST3_SPIKE_MINQ, FAST3_SPIKE_PCT, FAST3_SPIKE_X, MANUAL_BY_USER_BINGX_ON_SITE, MANUAL_BY_USER_PUMP_END_LOW_DAYS, MANUAL_BY_USER_PUMP_END_LOW_PCT …; `core_http`: get_json; `fast_tier` (поздно): short_list; `market_bubbles` (поздно): MOB_RECENT_H, _rows, bubbles, white_marks; `pump_pot` (поздно): hist_rows; `render_book`: render_book; `send_brief_telegram` (поздно): _send_to, chat_ids; `stars_new` (поздно): STARS_OFF, WEEK_DAYS, WEEK_GIVEBACK_PCT, WEEK_HOLD_MIN, queue_week; `surge_journal`: update
- кому нужен: `render_book` (BX_FILLS, _bx_book, _bx_real, _goal, _read)
- запускает: `fast_px`
- запускают: `fast_tier`
- данные: bingx_fills.json, bingx_orders.jsonl, bingx_state.json, board_base.json, board_base_3h.json, board_day.jsonl, board_now.json, board_universe.json, book.html, btc.jsonl, btc_clock.json, btc_hour_tg.json, bx_warn_tg.json, fast_reviews.jsonl, fast_stars_mem.json …

### lab_pick_top
ЛАБОРАТОРИЯ ВЕРШИН: «подхват без нового максимума» (19.09, случай LSK).

- берёт: `core_config`: PICK_DELTA_NORM_X
- кому нужен: `render_coin` (EXPLAIN, action, events, load, numbers, word); `send_brief_telegram` (action, events, load, word)

### market_bubbles
ПУЗЫРИ РЫНОЧНЫХ ЗАЯВОК ПО НАШИМ ПОЛУЧАСОВКАМ (12.10.2026, владелец по GTC: «как нам сделать такие пузыри у нас?», «ну так сделай так же»,

- берёт: `core_config`: BASE_DIR
- кому нужен: `fast_state` (MOB_RECENT_H, _rows, bubbles, white_marks); `stars_new` (white_count)

### own_mm
МОНЕТЫ СО СВОИМ ММ (27.09, владелец: «такое гавно выносить в отдельный список, чтобы бот в них не попадал и чтобы они не ломали

- берёт: `core_config`: BASE_DIR, OWN_MM_MANUAL
- запускают: `fast_tier`
- данные: own_life_stats.json, own_mm.json

### paper_book_base
ОБЩИЙ КАРКАС БУМАЖНЫХ КНИГ ПО ПОЛУЧАСОВКАМ (26.09): одна позиция на монету, вход по сигналу на последнем закрытом баре архива, выход — цель по

- берёт: `core_config`: BASE_DIR
- кому нужен: `book_fon` (ARCH, rows_of); `fast_tier` (ARCH, rows_of)
- данные: near_move.json

### spike_report
РАЗБОР ЖУРНАЛА ВСПЛЕСКОВ (29.09, spike_collector.py): исход за 1/2/4 ч по группам фона и по монетам. → output/spike_report.md

- данные: spike_log.jsonl, spike_report.md

### stars_new
ЗВЁЗДЫ «НОВЫЕ» (06.10.2026, владелец после RLC: «запиши это как главный признак для звёзд», «пусть все они будут в новых, все остальное

- берёт: `core_config` (поздно): BASE_DIR, STARS_NEW_FUEL_FUND_MIN, STARS_NEW_FUEL_FUND_ON, STARS_NEW_FUEL_H, STARS_NEW_FUEL_OI_MIN, STARS_NEW_OI5D_X, STARS_NEW_SKIP; `market_bubbles` (поздно): white_count
- кому нужен: `fast_state` (STARS_OFF, WEEK_DAYS, WEEK_GIVEBACK_PCT, WEEK_HOLD_MIN, queue_week); `render_intro` (collect)
- данные: pulse.json, queue_log.jsonl

### surge_journal
ЖУРНАЛ ВСПЛЕСКОВ (05.10 владелец: «чтобы бот находил всплески, ты читал графики… и делал выводы, разбирая эти монеты через два, четыре, шесть,

- кому нужен: `fast_state` (update)
- данные: depth_mcap.json, journal.jsonl, liq_days.json, pulse.json, queue_log.jsonl, state.json

## core

### candle_gate
Граница свечи и ожидание её закрытия — ОДИН модуль на все быстрые сборщики (05.09).

- кому нужен: `binance_fetch` (boundary, stamp, wait_closed); `btc_pulse` (boundary, stamp); `coinglass_fetch` (GateTimeout, boundary, missing_stamp, stamp, target, wait_closed, wait_coinglass); `intraday_archive` (boundary); `liq_log` (boundary, stamp); `oi_types` (boundary, stamp); `run` (INTERVAL_S, boundary, target, wait_binance, wait_closed)

### config
Конфиг ключей проекта (30.08.2026).

- кому нужен: `coinglass_fetch` (get); `cq_scheduler` (load); `cryptoquant_fetch` (load); `run` (load); `whales_coinglass` (load)
- данные: config.json, config/config.json, config/cryptoquant_config.json, cryptoquant_config.json

### core_binance
Доступ к публичному API Binance: тикеры, свечи, funding, OI, спот.

- берёт: `analytics_indicators` (поздно): bb_width_rank; `core_config`: BINANCE_FAPI, BINANCE_SPOT; `core_http`: RunCache, get_json
- кому нужен: `analytics_candidate` (drop_symbol_cache); `analytics_intraday` (K_CLOSE, K_HIGH, K_LOW, K_OPEN, K_QUOTE_VOLUME, K_TAKER_BUY_QUOTE, K_TRADES, K_VOLUME); `analytics_leaders` (get_first_kline_ms, get_futures_tickers); `analytics_metrics` (K_CLOSE, K_CLOSE_TIME, K_HIGH, K_LOW, K_OPEN_TIME, K_QUOTE_VOLUME, K_VOLUME, get_funding_rate …); `analytics_vortex` (K_CLOSE, K_HIGH, K_LOW, K_OPEN_TIME, klines_30m, series); `backfill_gaps` (get_klines); `backfill_intraday` (get_klines, get_oi_history); `binance_fetch` (closed_only, get_funding_rate, get_klines, get_oi_history, get_spot_klines); `btc_pulse` (get_oi_history, klines_1h, ohlcv); `depth_fetch`; `depth_tick` (get_futures_tickers, get_klines, get_open_interest); `detectors_dexe` (K_CLOSE, K_HIGH, K_LOW, K_QUOTE_VOLUME, klines_1h, series); `detectors_flow` (K_CLOSE, K_CLOSE_TIME, K_HIGH, K_LOW, K_OPEN, K_OPEN_TIME, K_QUOTE_VOLUME, K_TAKER_BUY_QUOTE …); `detectors_flow_leverage` (get_funding_history, get_oi_history); `detectors_squeeze` (K_CLOSE, K_QUOTE_VOLUME, get_funding_history, get_oi_history, get_spot_klines, klines_1d, series); `detectors_taiko` (K_CLOSE, K_HIGH, K_LOW, K_OPEN, K_QUOTE_VOLUME, klines_1d, klines_1w, klines_htf …); `detectors_volume_surge` (K_CLOSE, K_OPEN, K_QUOTE_VOLUME, klines_1d, series); `intraday_archive` (K_HIGH, K_LOW, K_OPEN, K_OPEN_TIME, get_klines, klines_30m_last); `lab_junctions` (get_klines); `lab_scan` (K_HIGH, K_LOW, K_OPEN_TIME, get_klines); `liq_log` (get_oi_history, klines_1h, ohlcv); `near_move` (get_klines); `oi_types` (get_oi_history, klines_1h, ohlcv); `render_coin` (K_HIGH, K_LOW, K_OPEN_TIME, get_klines); `render_dashboard` (get_btc_dominance); `render_orbit` (get_btc_context, get_btc_dominance); `run` (KLINES_CACHE, get_futures_tickers)

### core_http
HTTP-слой: единая сессия, токен-бакет по весам, ретраи, кэш ответов.

- берёт: `core_config`: HTTP_BACKOFF_BASE, HTTP_RETRIES, MAX_WORKERS, REQUEST_TIMEOUT, USER_AGENT, WEIGHT_CAPACITY, WEIGHT_PENALTY_SEC, WEIGHT_REFILL_PER_SEC, WEIGHT_SOFT_LIMIT
- кому нужен: `analytics_flatwatch` (log); `analytics_leaders` (log); `analytics_unlocks` (log); `backfill_intraday` (log); `binance_crowd` (get_json); `bubbles` (get_json); `coinglass_fetch` (log); `core_binance` (RunCache, get_json); `fast_px` (get_json); `fast_review` (get_json); `fast_state` (get_json); `fast_tier` (get_json); `intraday_archive` (get_json); `lab_tops` (get_json); `liq_stream` (get_json); `render_page` (log); `render_voice` (log); `run` (log); `send_brief_email` (log); `send_brief_telegram` (log); `sources_coinglass` (log); `sources_hyperliquid` (log); `spike_collector` (get_json)

### core_lock
ЗАМОК ФАЙЛА (16.09). Журнал прогнозов переписывает forecasts.jsonl целиком (перевод старых строк в UTC,

- кому нужен: `backfill_gaps` (locked); `forecast_log` (locked); `junction_log` (locked)

### core_models
Модели данных. Единственный источник правды о структуре кандидата.

- берёт: `core_config`: MIN_RR_TRADABLE
- кому нужен: `analytics_candidate` (Candidate); `analytics_flow` (Candidate); `analytics_leaders` (Candidate, RunSnapshot); `analytics_listing` (VetoReason); `analytics_metrics` (Candidate); `analytics_permission` (Candidate); `analytics_pulse` (Candidate); `analytics_scoring` (ScorePart); `analytics_stars` (Candidate); `analytics_strategy` (Levels, Strategy); `analytics_veto` (VetoReason); `render_blocks` (RunSnapshot); `render_card` (Candidate); `render_common` (Candidate); `render_dashboard` (Candidate, RunSnapshot); `render_flow_report` (Candidate); `render_orbit` (Candidate, RunSnapshot); `render_page` (Candidate, RunSnapshot); `render_table` (Candidate); `run` (Candidate, FunnelStage, RunSnapshot); `sources_storage` (RunSnapshot)

### core_tail
ХВОСТ БОЛЬШОГО ЖУРНАЛА БЕЗ ЧТЕНИЯ ЦЕЛИКОМ (28.10).

- кому нужен: `analytics_profile` (tail_lines); `near_move` (tail_lines); `render_coin` (tail_lines); `render_intro` (tail_lines)

### core_time
ВРЕМЯ ПРОЕКТА — ТОЛЬКО UTC (16.09, владелец: «никакой привязки ко времени машины и к константам: время

- кому нужен: `analytics_calendar` (utc_today); `analytics_manual` (utc_today); `analytics_reservoir` (utc_today); `analytics_unlocks` (utc_today); `cg_shot` (msg_hm); `depth_tick` (msg_hm); `forecast_log` (utc_hm, utc_today, utc_today_iso); `render_coin` (row_dt, row_ts); `render_intro` (row_dt); `render_journal` (row_dt); `reservoir_fetch` (utc_today); `send_brief_telegram` (msg_now)

### send_brief_email
Письмо-рапорт прогона: бриф и группы зала на почту.

- берёт: `core_config`: BASE_DIR, REPORT_PATH; `core_http`: log; `forecast_diff` (поздно): changes, text
- кому нужен: `run` (send_after_run)
- данные: brief.html, email_config.json, forecasts.jsonl, index.html, near_move.json, reputation.json

### send_brief_telegram
Сводка прогона в Телеграм — брат send_brief_email, доставка другая.

- берёт: `cg_shot` (поздно): links; `core_config` (поздно): BASE_DIR, STARS_NEW_FUEL_H, STARS_NEW_ONLY; `core_http`: log; `core_time`: msg_now; `lab_pick_top` (поздно): action, events, load, word
- кому нужен: `cg_shot` (_send_to, chat_ids, load_config); `depth_tick` (load_config, poll_subscribers, send_telegram); `fast_review` (load_config, send_telegram); `fast_state` (_send_to, chat_ids); `run` (send_after_run)
- данные: btc_pulse.json, stars.json, telegram_config.json, telegram_subscribers.json, tg_soon.json, watch.json

### sources_storage
Хранение снимков прогонов: история результатов и последний срез.

- берёт: `core_config`: LATEST_JSON, OUTPUT_DIR, RUNS_DIR, RUNS_KEEP; `core_models`: RunSnapshot
- кому нужен: `analytics_leaders` (ensure_dirs, write_atomic); `analytics_pulse` (ensure_dirs, write_atomic); `analytics_vortex` (write_atomic); `depth_tick` (write_atomic); `liq_stream` (write_atomic); `render_intro` (write_atomic); `run` (compare_with_previous, save_snapshot, write_atomic)

## render

### make_flow
Экран-поток v10 — три горизонта планами в глубину (перенос 01.09).

- данные: output/reputation.json, reputation.json

### render_accuracy
ЖУРНАЛ — accuracy.html (08.09): три части на одном экране.

- берёт: `core_config` (поздно): FIRST_HOLD_PLACE, FIRST_HOLD_RUNS
- кому нужен: `run` (render_accuracy)
- данные: accuracy.html, market_bg.jsonl, queue_log.jsonl, report.html

### render_blocks
Крупные блоки страницы: шапка, панель приборов, легенда, заголовки секций.

- берёт: `core_config`: MAX_SYMBOLS, MIN_QUOTE_VOLUME_24H, MIN_RR_TRADABLE, VETO_FUNDING_ABS, VETO_MAX_ATR_PCT, VETO_MIN_OI_USD; `core_models`: RunSnapshot; `render_theme`: big, esc
- кому нужен: `render_table` (render_caption)

### render_book
ЭКРАН КНИГИ БОТА (16.09, владелец: «это торговый бот, подумай как лучше, на реальных данных без

- берёт: `analytics_regime` (поздно): measures; `core_config`: BASE_DIR, BOOK_DAYS, BOOK_DEPOSIT, FAST3_SIZE, FIRST3_BE, FIRST3_PAUSE_H, FIRST3_SIZE, FIRST3_STREAK, FIRST3_TARGET, PAPER_CROWD_HOLD, PAPER_CROWD_STOP, PAPER_FAST_OI_BARS …; `fast_state` (поздно): BX_FILLS, _bx_book, _bx_real, _goal, _read; `lab_junctions` (поздно): BAR, klinger_lines, leverage, opens_around, sess_name, vortex_lines; `render_book_assets`: HUD_CSS
- кому нужен: `fast_state` (render_book)
- данные: book.html, depth.json, near_move.json

### render_book_assets
ШРИФТЫ И ФОН ЭКРАНА КНИГИ (16.09, из макета владельца bot_book_hud.html). Отдельным модулем, чтобы

- кому нужен: `render_book` (HUD_CSS)

### render_brief
Сводка утра — ЛИСТАЛКА.

- кому нужен: `render_page` (render_brief)
- данные: REGIME_GATE.md

### render_card
Карточка монеты. Вёрстка перенесена без изменений, добавлен блок вето.

- берёт: `analytics_rr`: build_rr, fmt_price; `core_models`: Candidate; `render_theme`: arc_dash, big, esc, metric_cls, metric_num, metric_val, ticker_font
- кому нужен: `render_dashboard` (render_card); `render_table` (tv_url)

### render_cardscene
Карточка монеты · пейзаж. Открывается поверх экрана лидеров.

- кому нужен: `render_podium` (render_cardscene)

### render_coin
Единый экран монеты · coin.html (03.09 ночь, концепт «восход»).

- берёт: `core_binance` (поздно): K_HIGH, K_LOW, K_OPEN_TIME, get_klines; `core_config` (поздно): COIN_KL_UP_BARS, COIN_MOMENT_POST_MIN, COIN_MOMENT_PRE_MIN, COIN_VX_WIN_BARS, FAST_BUBBLE_AFTER, FAST_BUBBLE_OI_PCT, FAST_BUBBLE_SIGMA, FAST_END_OI_PCT, FAST_EVENTS_DAYS, FAST_FORCE_EMA, FAST_KLINES_LIMIT, FAST_SIGMA_DAYS …; `core_tail`: tail_lines; `core_time`: row_dt, row_ts; `lab_pick_top` (поздно): EXPLAIN, action, events, load, numbers, word
- кому нужен: `render_page` (render_coin); `render_scheme` (source_stamps)
- данные: _summary.json, book.json, coinglass_crowd.json, coinglass_unlocks.json, depth.json, fast_series.json, flow_watch.json, forecasts.jsonl, leaders.json, liq_log.jsonl, near_move.json, oi_types.json, pulse.json, pump_leaders.json, queue_log.jsonl …

### render_common
Общее для render_dashboard.py и render_orbit.py · Ч-8 тех.долга.

- берёт: `core_models`: Candidate; `render_theme`: esc
- кому нужен: `render_dashboard` (FLOW_NODES, IMP_NOTE, RR_MIN, SURGE_NOTE, _get, _num, _pick, _tick); `render_orbit` (CASE_STRAT, IMP_NOTE, RR_MIN, SURGE_NOTE, _get, _num, _pick, _tick)

### render_css
Стили отчёта. Дашборд по макету SLEEPING ALTS.

- кому нужен: `render_page` (CSS)

### render_dashboard
Дашборд как единственный экран отчёта · вёрстка по макету SLEEPING ALTS.

- берёт: `analytics_flow`: case_counts, flow_candidates, flow_leader; `analytics_leaders`: read_store; `analytics_metrics`: LEAD_X1, LEAD_X2, LEAD_X3, max_vol_ratio; `core_binance`: get_btc_dominance; `core_config`: ANOMALY_PATH, LEADERS_PATH; `core_models`: Candidate, RunSnapshot; `render_card`: render_card; `render_common`: FLOW_NODES, IMP_NOTE, RR_MIN, SURGE_NOTE, _get, _num, _pick, _tick; `render_flow_report`: render_flow_report; `render_orbit`: render_orbit; `render_table`: render_slice_pane; `render_theme`: esc
- кому нужен: `render_page` (build_slices, render_dashboard_page)

### render_flow_report
Отчёт стратегии FLOW · карточки вместо горизонтальной таблицы.

- берёт: `analytics_flow`: CASE_RU, case_key, coin_window, flow_order_windowed; `analytics_metrics`: card_data, fmt_cap; `analytics_momentum`: oi_state; `core_models`: Candidate; `render_theme`: esc
- кому нужен: `render_dashboard` (render_flow_report)

### render_intro
Первый экран «поведение света» (05–06.09) — прототип владельца v2_povedenie-2.html:

- берёт: `analytics_profile` (поздно): PROFILE_RUN_MIN, stars; `core_config` (поздно): BASE_DIR, FIRST_HOLD_PLACE, FIRST_HOLD_RUNS, LEADER_STARS_MEDIAN_MIN, LEADER_STARS_MIN_UP, PUMP_LEADERS_PATH, SIGHT_BOARD_GATE, SIGHT_LEADER_BREAK_H, STARS_NEW_ONLY, STAR_DIM, STAR_FIRST_DAY, STAR_FIRST_STREAK …; `core_tail`: tail_lines; `core_time`: row_dt; `market_bg` (поздно): bg_note, last_row; `sources_storage` (поздно): write_atomic; `stars_new` (поздно): collect
- кому нужен: `run` (render_intro)
- данные: btc_pulse.json, entries_score.json, events.json, forecasts.jsonl, near_move.json, paper_fast3.json, paper_wake.json, pump_leaders.json, queue_log.jsonl, reputation.json, stars.json

### render_journal
Экран журнала прогнозов (01.09, переписан 03.09 в язык «восход»).

- берёт: `core_time`: row_dt
- запускают: `run`
- данные: output/forecasts.jsonl, output/journal.html

### render_orbit
Орбита · верхний экран дашборда.

- берёт: `analytics_flow`: CASE_RU, big_volume, case_key, case_of, flow_leader, flow_order; `analytics_leaders`: journal_summary, read_store; `analytics_metrics`: LEAD_X1, LEAD_X2, LEAD_X3, base_symbol, card_data, fmt_cap, leader_chart, market_breadth, max_vol_ratio, sample_medians, vol_chart, weekend_state; `analytics_momentum`: star_cycle, star_divergence, star_late, star_oi, star_pulse; `analytics_permission`: altseason_share, market_permission; `analytics_stars`: build_stars; `core_binance`: get_btc_context, get_btc_dominance; `core_config`: ANOMALY_PATH, LEADERS_MAX_AGE_DAYS, LEADERS_PATH, ORBIT_BG_SRC; `core_models`: Candidate, RunSnapshot; `render_common`: CASE_STRAT, IMP_NOTE, RR_MIN, SURGE_NOTE, _get, _num, _pick, _tick; `render_theme`: esc
- кому нужен: `render_dashboard` (render_orbit); `render_page` (orbit_market)

### render_page
Сборка документов отчёта.

- берёт: `analytics_flatwatch` (поздно): collect_flow_watch; `analytics_portfolio`: portfolios; `analytics_stars`: build_stars; `balances_coinglass` (поздно): for_screens; `coinglass_fetch` (поздно): for_screens; `core_config`: REPORT_PATH; `core_http`: log; `core_models`: Candidate, RunSnapshot; `render_brief`: render_brief; `render_coin`: render_coin; `render_css`: CSS; `render_dashboard`: build_slices, render_dashboard_page; `render_orbit`: orbit_market; `render_podium`: render_podium; `render_scheme`: render_scheme; `render_shell`: build_shell; `render_voice` (поздно): render_voice; `unlocks_coinglass` (поздно): for_screens
- кому нужен: `run` (build_pages)
- данные: brief.html, coin.html, dashboard.html, index.html, podium.html

### render_podium
Лидеры прогона · САМОСТОЯТЕЛЬНЫЙ ДОКУМЕНТ.

- берёт: `render_cardscene`: render_cardscene
- кому нужен: `render_page` (render_podium)

### render_scheme
Сводка утра — СХЕМА.

- берёт: `render_coin` (поздно): source_stamps
- кому нужен: `render_page` (render_scheme)
- данные: REGIME_GATE.md, btc_pulse.json, near_move.json, oi_types.json, schedule.json, whales.json

### render_shell
Оболочка отчёта · единственный документ, который никогда не уходит.

- кому нужен: `render_page` (build_shell)

### render_svg
Генераторы SVG: градиенты, стеклянные панели, дуги, спарклайны.

- берёт: `render_theme`: AMBER, AMBER_LIGHT, GREEN, RUST, STEEL
- кому нужен: `render_table` (tone_for_score)

### render_table
Таблица всей выборки: плотный терминальный обзор.

- берёт: `core_models`: Candidate; `render_blocks`: render_caption; `render_card`: tv_url; `render_svg`: tone_for_score; `render_theme`: GREEN, RUST, STEEL, esc
- кому нужен: `render_dashboard` (render_slice_pane)

### render_theme
Токены дизайна и утилиты форматирования для рендера.

- кому нужен: `render_blocks` (big, esc); `render_card` (arc_dash, big, esc, metric_cls, metric_num, metric_val, ticker_font); `render_common` (esc); `render_dashboard` (esc); `render_flow_report` (esc); `render_orbit` (esc); `render_svg` (AMBER, AMBER_LIGHT, GREEN, RUST, STEEL); `render_table` (GREEN, RUST, STEEL, esc)

### render_voice
Озвучка сводки: текст под голос и звуковой файл рядом с отчётом.

- берёт: `core_http`: log
- кому нужен: `render_page` (render_voice)

## screener

### analytics_action
Действие вместо вердикта (Р-27). Что делать с монетой сегодня.

- кому нужен: `analytics_stars` (decide)

### analytics_actionlog
Журнал предположений (Р-28). Что стратегия сказала — и когда.

- берёт: `core_config`: BASE_DIR
- кому нужен: `analytics_portfolio` (ACTIONS_LOG); `analytics_stars` (log_actions)
- данные: actions_log.jsonl

### analytics_buzz
Оценка внимания рынка и детектор вирусного разгона.

- берёт: `core_config`: MEME_TICKER_HINTS, OBV_ACCUMULATION, RVOL_COOL, RVOL_HOT, RVOL_WARM, SECTOR_MAP, VIRAL_SECTOR_KEYWORDS
- кому нужен: `analytics_candidate` (build_buzz, detect_viral, resolve_sector)

### analytics_calendar
Календарь событий рынка (Р-7). Частокол, который видно заранее.

- берёт: `core_config`: BASE_DIR; `core_time`: utc_today
- кому нужен: `analytics_permission` (calendar_state); `analytics_stars` (calendar_state)
- данные: events.json

### analytics_candidate
Сборка кандидата: связывает метрики, детекторы, скоринг, вето и стратегию.

- берёт: `analytics_buzz`: build_buzz, detect_viral, resolve_sector; `analytics_metrics`: build_metric_rows, collect_metrics, strip_series; `analytics_scoring`: classify_bucket, score_candidate; `analytics_strategy`: build_strategy; `analytics_veto`: evaluate_veto, is_blocking; `core_binance`: drop_symbol_cache; `core_config`: BUCKET_SCOUT; `core_models`: Candidate; `detectors_dexe`: DexeSignal, detect_dexe; `detectors_flow`: detect_flow; `detectors_squeeze`: detect_squeeze; `detectors_taiko`: TaikoSignal, detect_taiko; `detectors_volume_surge`: detect_volume_surge; `sources_external`: build_fundamental_take_live, get_fundamentals
- кому нужен: `run` (build_candidate)

### analytics_coinglass
Чтение среза Coinglass без сети: перекос ликвидаций по монете.

- берёт: `core_config`: BASE_DIR
- кому нужен: `analytics_stars` (liq_bias)
- данные: coinglass_state.json

### analytics_decisions
Журнал решений (Р-14). Записывать не только монеты, но и себя.

- берёт: `core_config`: BASE_DIR
- кому нужен: `analytics_portfolio` (DECISIONS_PATH)
- данные: decisions.json

### analytics_demand
Структурный спрос (Р-31). Обратная сторона разлоков.

- берёт: `core_config`: BASE_DIR
- кому нужен: `analytics_stars` (for_symbol, phrase)
- данные: demand.json

### analytics_exit
Правило выхода (Р-11, уточнённое Р-17). Говорит «пора смотреть».

- берёт: `analytics_pulse`: PULSE_PATH
- кому нужен: `analytics_stars` (exit_watch)

### analytics_flatwatch
Мост к пузырь-боту: список монет во флэте у дна.

- берёт: `analytics_flow` (поздно): case_key, case_of; `analytics_squeeze`: absorption_for, squeeze_for; `core_config`: BASE_DIR; `core_http`: log
- кому нужен: `render_page` (collect_flow_watch)
- данные: flat_watch.json, flow_watch.json

### analytics_flow
FLOW · отбор, порядок и ключи семейства для потребителей отчёта.

- берёт: `analytics_metrics`: base_symbol, card_data, fmt_cap; `core_models`: Candidate
- кому нужен: `analytics_flatwatch` (case_key, case_of); `analytics_stars` (CASE_RU, case_key, case_of, flow_leader, flow_order); `render_dashboard` (case_counts, flow_candidates, flow_leader); `render_flow_report` (CASE_RU, case_key, coin_window, flow_order_windowed); `render_orbit` (CASE_RU, big_volume, case_key, case_of, flow_leader, flow_order)

### analytics_hyperliquid
Перекос китов Hyperliquid по монете — чтение готового среза.

- берёт: `sources_hyperliquid`: STATE_PATH
- кому нужен: `analytics_stars` (whale_bias)

### analytics_indicators
Технические индикаторы. Чистые функции без сетевых вызовов.

- кому нужен: `analytics_intraday` (median, true_ranges, vortex_phase); `analytics_metrics` (atr_pct, bb_width_pct, bb_width_rank, drawdown_from_high, median, obv_slope_pct, pct_change, rvol …); `analytics_momentum` (obv_series); `core_binance` (bb_width_rank); `detectors_squeeze` (rsi_series); `detectors_taiko` (obv_series, rsi_series)

### analytics_intraday
Интрадей-слой: что происходит с монетой прямо сейчас.

- берёт: `analytics_indicators`: median, true_ranges, vortex_phase; `core_binance`: K_CLOSE, K_HIGH, K_LOW, K_OPEN, K_QUOTE_VOLUME, K_TAKER_BUY_QUOTE, K_TRADES, K_VOLUME
- кому нужен: `analytics_metrics` (big_trades, scan)

### analytics_klinger
Клингер (KVO) по свечам — Г-16, поле знания.

- кому нужен: `analytics_metrics` (klinger_state); `klinger_retro` (kvo_series)

### analytics_leaders
Отслеживание двух выборок: лидер прогона FLOW и аномальные объёмы.

- берёт: `analytics_manual_fields` (поздно): stats; `core_binance` (поздно): get_first_kline_ms, get_futures_tickers; `core_config`: ANOMALY_PATH, ANOMALY_RATIO_MIN, LEADERS_ARCHIVE_PATH, LEADERS_MAX_AGE_DAYS, LEADERS_PATH, MIN_QUOTE_VOLUME_24H, PUMP_DONE_DROP, PUMP_DONE_H, PUMP_JUMP_PCT, PUMP_LEADERS_PATH, PUMP_MIN_AGE_DAYS, PUMP_RETIRE_DROP …; `core_http`: log; `core_models`: Candidate, RunSnapshot; `detectors_flow_config`: CYCLE_COMPLETE_X, CYCLE_TREND_DONE_X, cycle_done; `sources_storage`: ensure_dirs, write_atomic
- кому нужен: `analytics_metrics` (tracked_symbols); `analytics_portfolio` (LEADERS_PATH, read_store); `analytics_stars` (journal_expectancy, read_store); `binance_fetch` (tracked_symbols); `coinglass_fetch` (tracked_symbols); `liq_links` (tracked_symbols); `render_dashboard` (read_store); `render_orbit` (journal_summary, read_store); `run` (pump_leaders, tracked_symbols, update_leaders); `sources_coinglass` (tracked_symbols)

### analytics_levels
Поиск структурных уровней: сопротивления, поддержки, границы диапазона.

- кому нужен: `analytics_metrics` (merge_liq, nearby_levels, with_reaction); `analytics_strategy` (build_stop, build_targets, clamp_stop)

### analytics_link
Связка разлока и открытого интереса (Р-12). Отметка, не вердикт.

- кому нужен: `analytics_stars` (unlock_leverage_link)

### analytics_liqmap
Модельная карта ликвидаций: кластеры плеча из одних свечей.

- кому нужен: `analytics_metrics` (fuel_to_cap, liq_zones, liq_zones_oi); `analytics_stars` (fuel_to_cap, stop_vs_zones); `btc_pulse` (liq_zones_oi); `liq_log` (fuel_to_cap, liq_zones, liq_zones_oi); `reputation_cq` (liq_zones)

### analytics_listing
Состояние листинга (Р-32). Что важнее разлока.

- берёт: `core_models` (поздно): VetoReason

### analytics_manual
Ручная работа: что и когда делать руками (Р-33).

- берёт: `core_time`: utc_today
- кому нужен: `run` (mark_done, report)
- данные: decisions.json, events.json, manual_state.json, predictions.json, reservoir.json, unlocks.json

### analytics_manual_fields
Поля журнала, которые код узнать не может.

- кому нужен: `analytics_leaders` (stats); `analytics_stars` (labels, missing)

### analytics_metrics
Сбор метрик по монете: сырые числа плюс форматированные значения.

- берёт: `analytics_indicators`: atr_pct, bb_width_pct, bb_width_rank, drawdown_from_high, median, obv_slope_pct, pct_change, rvol, stoch_rsi, volume_ratio, vortex_phase; `analytics_intraday`: big_trades, scan; `analytics_klinger`: klinger_state; `analytics_leaders` (поздно): tracked_symbols; `analytics_levels`: merge_liq, nearby_levels, with_reaction; `analytics_liqmap`: fuel_to_cap, liq_zones, liq_zones_oi; `analytics_unlocks`: for_symbol; `core_binance`: K_CLOSE, K_CLOSE_TIME, K_HIGH, K_LOW, K_OPEN_TIME, K_QUOTE_VOLUME, K_VOLUME, get_funding_rate, get_oi_history, get_open_interest, get_spot_ticker, klines_15m …; `core_config` (поздно): ANOMALY_WINDOW, FROZEN_MAX_CHANGE_PCT, FROZEN_TAIL_MIN, FROZEN_TAIL_PCT, LEADERS_PATH, MIN_BAR_FILL, MIN_HISTORY_DAYS, VOL_MEDIAN_WINDOW; `core_models`: Candidate
- кому нужен: `analytics_candidate` (build_metric_rows, collect_metrics, strip_series); `analytics_flow` (base_symbol, card_data, fmt_cap); `analytics_permission` (weekend_state); `analytics_stars` (LEAD_X1, base_symbol, card_data, fmt_cap, max_vol_ratio, relative_moves, sample_medians); `analytics_veto` (fmt_big); `render_dashboard` (LEAD_X1, LEAD_X2, LEAD_X3, max_vol_ratio); `render_flow_report` (card_data, fmt_cap); `render_orbit` (LEAD_X1, LEAD_X2, LEAD_X3, base_symbol, card_data, fmt_cap, leader_chart, market_breadth …)

### analytics_momentum
Момента-величины FLOW, общие для карточки, зала, орбиты и отчёта.

- берёт: `analytics_indicators`: obv_series; `analytics_pulse`: for_symbol
- кому нужен: `analytics_stars` (star_cycle, star_divergence, star_late, star_oi, star_pulse); `detectors_flow` (oi_cycle); `render_flow_report` (oi_state); `render_orbit` (star_cycle, star_divergence, star_late, star_oi, star_pulse)

### analytics_permission
Разрешение рынка (Р-1, минимальный состав) и индекс альтсезона (Р-19).

- берёт: `analytics_calendar`: calendar_state; `analytics_metrics`: weekend_state; `analytics_pulse`: PULSE_PATH; `analytics_reservoir`: reservoir_state; `core_models`: Candidate
- кому нужен: `render_orbit` (altseason_share, market_permission)

### analytics_portfolio
Два подхода к одним монетам: HOLD и трейдинг (Р-29).

- берёт: `analytics_actionlog`: ACTIONS_LOG; `analytics_decisions`: DECISIONS_PATH; `analytics_leaders`: LEADERS_PATH, read_store
- кому нужен: `analytics_stars` (closed_trade_symbols, open_trade_positions); `render_page` (portfolios)

### analytics_profile
ПРОФИЛЬ ЛИДЕРА (17.09, владелец: «показывай только такие звёзды, убираем очередь и прочее, снимаем ограничения

- берёт: `core_config` (поздно): BASE_DIR, PROFILE_BOTTOM_DAYS, PROFILE_FUND_MIN, PROFILE_LEAD_PCT, PROFILE_LIQ_RATIO, PROFILE_LOW_WINDOW_D, PROFILE_MAX_DAYS, PROFILE_MAX_LEADERS, PROFILE_MIN_MARKS, PROFILE_RETIRE_DD, PROFILE_RETIRE_OI_RUNS, PROFILE_ROOM_PCT …; `core_tail`: tail_lines; `lab_junctions` (поздно): archive_index
- кому нужен: `render_intro` (PROFILE_RUN_MIN, stars)
- данные: pump_leaders.json, queue_log.jsonl

### analytics_pulse
Пульс: показания монет — рабочее окно неделя + архив 30 дней.

- берёт: `analytics_vortex` (поздно): divergence; `core_models`: Candidate; `sources_storage`: ensure_dirs, write_atomic
- кому нужен: `analytics_exit` (PULSE_PATH); `analytics_momentum` (for_symbol); `analytics_permission` (PULSE_PATH); `analytics_squeeze` (PULSE_PATH); `analytics_stars` (for_symbol, vortex_state); `run` (record)
- данные: pulse.json

### analytics_regime
МЕРЫ РЕЖИМА ПО ПОЛУЧАСОВКАМ (16.09; владелец: «у тебя есть знания физики, математики — можно ли формулами

- берёт: `core_config`: REGIME_BRANCH_BARS, REGIME_CURVE_BARS, REGIME_FLOW_BARS, REGIME_HURST_BARS, REGIME_PE_BARS
- кому нужен: `junction_log` (REGIME_BRANCH_BARS, REGIME_HURST_BARS, measures); `render_book` (measures)

### analytics_reservoir
Гейт стейблкоинов (Р-20). Вышел ли капитал из обороны.

- берёт: `core_config`: BASE_DIR; `core_time`: utc_today
- кому нужен: `analytics_permission` (reservoir_state)
- данные: reservoir.json

### analytics_rr
Расчёт соотношения риска к прибыли.

- берёт: `core_config`: MIN_RR_TRADABLE
- кому нужен: `render_card` (build_rr, fmt_price)

### analytics_scoring
Скоринг монеты. Каждое слагаемое именовано и сохраняется отдельно,

- берёт: `core_config`: BUCKET_GOOD, BUCKET_SCOUT, BUCKET_STRONG, OBV_STRONG, RVOL_HOT, SURGE_STRONG; `core_models`: ScorePart
- кому нужен: `analytics_candidate` (classify_bucket, score_candidate)

### analytics_size
Размер позиции как правило, а не как привычка (Р-15, с Р-4).

- кому нужен: `analytics_stars` (entry_plan, position_size)

### analytics_squeeze
Пульс-детекторы топлива: заряд, разряд, перегрев, поглощение.

- берёт: `analytics_pulse`: PULSE_PATH
- кому нужен: `analytics_flatwatch` (absorption_for, squeeze_for); `analytics_stars` (absorption_for, effort_state, squeeze_for, thin_float, wyckoff_test_for)

### analytics_stars
Звёзды · данные для карты долгостроя. Один расчёт на два экрана.

- берёт: `analytics_action`: decide; `analytics_actionlog`: log_actions; `analytics_calendar`: calendar_state; `analytics_coinglass`: liq_bias; `analytics_demand`: for_symbol, phrase; `analytics_exit`: exit_watch; `analytics_flow`: CASE_RU, case_key, case_of, flow_leader, flow_order; `analytics_hyperliquid`: whale_bias; `analytics_leaders`: journal_expectancy, read_store; `analytics_link`: unlock_leverage_link; `analytics_liqmap`: fuel_to_cap, stop_vs_zones; `analytics_manual_fields` (поздно): labels, missing; `analytics_metrics`: LEAD_X1, base_symbol, card_data, fmt_cap, max_vol_ratio, relative_moves, sample_medians; `analytics_momentum`: star_cycle, star_divergence, star_late, star_oi, star_pulse; `analytics_portfolio`: closed_trade_symbols, open_trade_positions; `analytics_pulse`: for_symbol, vortex_state; `analytics_size`: entry_plan, position_size; `analytics_squeeze`: absorption_for, effort_state, squeeze_for, thin_float, wyckoff_test_for; `analytics_unlocks`: unlock_shifts; `core_config`: LEADERS_PATH; `core_models`: Candidate; `reputation_cq` (поздно): live_refresh
- кому нужен: `render_orbit` (build_stars); `render_page` (build_stars)
- данные: output/reputation.json, plots_live.json, reputation.json, unlocks.json

### analytics_strategy
Построение торгового плана: уровни входа, стопа и целей.

- берёт: `analytics_levels`: build_stop, build_targets, clamp_stop; `core_config`: MIN_RR_TRADABLE; `core_models`: Levels, Strategy
- кому нужен: `analytics_candidate` (build_strategy)

### analytics_unlocks
Разлоки токенов: ручные данные о том, когда в рынок придёт предложение.

- берёт: `core_http`: log; `core_time`: utc_today
- кому нужен: `analytics_metrics` (for_symbol); `analytics_stars` (unlock_shifts)
- данные: unlocks.json, unlocks_seen.json

### analytics_veto
Вето: причины, по которым монета не идёт в работу.

- берёт: `analytics_metrics`: fmt_big; `core_config`: VETO_BLOCKING_SEVERITY, VETO_FUNDING_ABS, VETO_MAX_ATR_PCT, VETO_MIN_OI_USD, VETO_MIN_SPOT_RATIO; `core_models`: VetoReason
- кому нужен: `analytics_candidate` (evaluate_veto, is_blocking)

### analytics_vortex
Быстрый вихрь на получасовках (11.09).

- берёт: `core_binance` (поздно): K_CLOSE, K_HIGH, K_LOW, K_OPEN_TIME, klines_30m, series; `core_config` (поздно): BASE_DIR, OUTPUT_DIR, VORTEX_DAY_BARS, VORTEX_DIV_EPS, VORTEX_DIV_MIN_GAP, VORTEX_DIV_WINDOW, VORTEX_ENTRY_BARS, VORTEX_ENTRY_GAP, VORTEX_EXTREME_PCT, VORTEX_HEDGE_MIN_BARS, VORTEX_HEDGE_NEAR_HIGH_PCT, VORTEX_HORIZONS …; `sources_storage` (поздно): write_atomic
- кому нужен: `analytics_pulse` (divergence); `near_move` (compact, read_symbol)
- данные: market_bg.jsonl

### detectors_dexe
DEXE Post-Pump Detector.

- берёт: `core_binance`: K_CLOSE, K_HIGH, K_LOW, K_QUOTE_VOLUME, klines_1h, series
- кому нужен: `analytics_candidate` (DexeSignal, detect_dexe)

### detectors_flow
FLOW · диспетчер семейства. Один сигнал на монету.

- берёт: `analytics_momentum`: oi_cycle; `core_binance`: K_CLOSE, K_CLOSE_TIME, K_HIGH, K_LOW, K_OPEN, K_OPEN_TIME, K_QUOTE_VOLUME, K_TAKER_BUY_QUOTE, K_TRADES, K_VOLUME, get_funding_history, get_oi_history …; `detectors_flow_churn`; `detectors_flow_config` (поздно): AGG_SCALES, CAP_CHURN, CAP_DORMANT, CAP_FUEL, CAP_HIDDEN, CAP_LEVERAGE, CAP_SPRING, CAP_TAKER, CYCLE_COMPLETE_X, FLOW_MAX_SCORE, FLOW_MIN_SCORE, FLOW_RAW_FLOOR …; `detectors_flow_core`: Bar, FlowContext, build_context; `detectors_flow_dormant`; `detectors_flow_fuel`; `detectors_flow_hidden`; `detectors_flow_leverage`; `detectors_flow_signal`: SubcaseSignal; `detectors_flow_spring`; `detectors_flow_taker`
- кому нужен: `analytics_candidate` (detect_flow)

### detectors_flow_churn
FLOW · подкейс churn — поглощение на уровне.

- берёт: `detectors_flow_config`: CHURN_DIST_PENALTY, CHURN_MIN_TIER, CHURN_NOISE_MIN_VOL, CHURN_TEST_WEIGHT, HOMOGENEITY_MIN, TIER_3_SIGMA, VORTEX_MULT_MAX, ZONE_SINGLE_SCALE_WEIGHT; `detectors_flow_core`: FlowContext, Zone; `detectors_flow_signal`: SubcaseSignal, veto_bullish
- кому нужен: `detectors_flow`

### detectors_flow_config
Пороги и параметры семейства FLOW.

- кому нужен: `analytics_leaders` (CYCLE_COMPLETE_X, CYCLE_TREND_DONE_X, cycle_done); `detectors_flow` (AGG_SCALES, CAP_CHURN, CAP_DORMANT, CAP_FUEL, CAP_HIDDEN, CAP_LEVERAGE, CAP_SPRING, CAP_TAKER …); `detectors_flow_churn` (CHURN_DIST_PENALTY, CHURN_MIN_TIER, CHURN_NOISE_MIN_VOL, CHURN_TEST_WEIGHT, HOMOGENEITY_MIN, TIER_3_SIGMA, VORTEX_MULT_MAX, ZONE_SINGLE_SCALE_WEIGHT); `detectors_flow_core` (AGG_SCALES, BOTTOM_LOOKBACK_DAYS, BOTTOM_MIN_BARS_AFTER, DEFAULT_HORIZON_BARS, DELTA_COLLAPSE_SLOPE, DELTA_WINDOW, DROP_DISTRUST_PCT, DROP_FRESH_BARS …); `detectors_flow_dormant` (DORMANT_BACK_MAX, DORMANT_BASE_MIN, DORMANT_BIG_NEAR_BARS, DORMANT_BIG_TRADE_X, DORMANT_BOUNCE_MAX, DORMANT_BOUNCE_MIN, DORMANT_DROP_MIN, DORMANT_GROWTH_MIN …); `detectors_flow_fuel` (FUEL_BREAKOUT_HOLD_BARS, FUEL_BREAKOUT_MARGIN, FUEL_CLEAR_SKY_WEIGHT, FUEL_MAX_DISTANCE, FUEL_MIN_CLEARED, GROWTH_LOAD_PEAK_DAYS, GROWTH_LOAD_X, ZONE_SINGLE_SCALE_WEIGHT); `detectors_flow_hidden` (HIDDEN_BUY_SHARE_MIN, HIDDEN_DELTA_SLOPE_MIN, HIDDEN_HOMOGENEITY_MIN, HIDDEN_HORIZON_BARS, HIDDEN_MIN_BARS, HIDDEN_MIN_QUOTE_24H, HIDDEN_MULT_NO_ZONE, HIDDEN_MULT_RECOVERY …); `detectors_flow_leverage` (LEV_BUY_BIAS, LEV_FUNDING_EXTREME_APR, LEV_FUNDING_HOT_APR, LEV_FUNDING_NEG_APR, LEV_FUNDING_PER_DAY, LEV_HISTORY_DAYS, LEV_MIN_OI_USD, LEV_NEG_SHARE_MIN …); `detectors_flow_spring` (HOMOGENEITY_MIN, PLATEAU_MAX_RANGE, SPRING_BUY_BIAS, SPRING_MIN_EVENTS, SPRING_QUIET_MAX, SPRING_SELL_BIAS, SPRING_SQUEEZE_MAX, VORTEX_MULT_MAX …); `detectors_flow_taker` (HOMOGENEITY_MIN, TAKER_BASE_WINDOW, TAKER_GAP, TAKER_LATE_WINDOW, TAKER_MIN_EVENTS, TAKER_MIN_QUOTE_VOL, TAKER_SHIFT_MIN, TAKER_STABILITY_MAX …)

### detectors_flow_core
FLOW · ядро семейства: бары, события, зоны, поток, вортекс, контекст.

- берёт: `detectors_flow_config`: AGG_SCALES, BOTTOM_LOOKBACK_DAYS, BOTTOM_MIN_BARS_AFTER, DEFAULT_HORIZON_BARS, DELTA_COLLAPSE_SLOPE, DELTA_WINDOW, DROP_DISTRUST_PCT, DROP_FRESH_BARS, EVENT_NORM_WINDOW, HOLD_TOL_PCT, IMMATURE_BODY_MAX, IMMATURE_MIN_TIER …
- кому нужен: `detectors_flow` (Bar, FlowContext, build_context); `detectors_flow_churn` (FlowContext, Zone); `detectors_flow_dormant` (FlowContext, _clip, _median); `detectors_flow_fuel` (FlowContext, Zone); `detectors_flow_hidden` (FlowContext, _clip, _slope); `detectors_flow_leverage` (FlowContext, Zone, _median, _slope); `detectors_flow_signal` (FlowContext); `detectors_flow_spring` (Bar, FlowContext, Zone); `detectors_flow_taker` (Bar, FlowContext, Zone, _median, _slope, delta_series, homogeneity)

### detectors_flow_dormant
Спячка · монета отспала своё и стоит.

- берёт: `detectors_flow_config`: DORMANT_BACK_MAX, DORMANT_BASE_MIN, DORMANT_BIG_NEAR_BARS, DORMANT_BIG_TRADE_X, DORMANT_BOUNCE_MAX, DORMANT_BOUNCE_MIN, DORMANT_DROP_MIN, DORMANT_GROWTH_MIN, DORMANT_INVALID_PCT, DORMANT_LIFE_DROP_MIN, DORMANT_LIFE_GROWTH_MIN, DORMANT_MIN_BARS …; `detectors_flow_core`: FlowContext, _clip, _median; `detectors_flow_signal`: SubcaseSignal, veto_bullish
- кому нужен: `detectors_flow`

### detectors_flow_fuel
FLOW · подкейс fuel — топливо сверху.

- берёт: `detectors_flow_config`: FUEL_BREAKOUT_HOLD_BARS, FUEL_BREAKOUT_MARGIN, FUEL_CLEAR_SKY_WEIGHT, FUEL_MAX_DISTANCE, FUEL_MIN_CLEARED, GROWTH_LOAD_PEAK_DAYS, GROWTH_LOAD_X, ZONE_SINGLE_SCALE_WEIGHT; `detectors_flow_core`: FlowContext, Zone; `detectors_flow_signal`: SubcaseSignal, veto_common
- кому нужен: `detectors_flow`

### detectors_flow_hidden
Скрытое накопление.

- берёт: `detectors_flow_config`: HIDDEN_BUY_SHARE_MIN, HIDDEN_DELTA_SLOPE_MIN, HIDDEN_HOMOGENEITY_MIN, HIDDEN_HORIZON_BARS, HIDDEN_MIN_BARS, HIDDEN_MIN_QUOTE_24H, HIDDEN_MULT_NO_ZONE, HIDDEN_MULT_RECOVERY, HIDDEN_MULT_ZONE, HIDDEN_PRICE_SLOPE_MAX, HIDDEN_SCORE_BASE, HIDDEN_VOLUME_RECOVERY_MIN …; `detectors_flow_core`: FlowContext, _clip, _slope; `detectors_flow_signal`: SubcaseSignal, veto_bullish
- кому нужен: `detectors_flow`

### detectors_flow_leverage
FLOW · подкейс leverage — перекос в плече.

- берёт: `core_binance`: get_funding_history, get_oi_history; `detectors_flow_config`: LEV_BUY_BIAS, LEV_FUNDING_EXTREME_APR, LEV_FUNDING_HOT_APR, LEV_FUNDING_NEG_APR, LEV_FUNDING_PER_DAY, LEV_HISTORY_DAYS, LEV_MIN_OI_USD, LEV_NEG_SHARE_MIN, LEV_OI_GROWTH_MIN, LEV_OI_WINDOW, LEV_PRICE_FLAT_PCT, LEV_REQUIRE_CORE …; `detectors_flow_core`: FlowContext, Zone, _median, _slope; `detectors_flow_signal`: SubcaseSignal, veto_bullish
- кому нужен: `detectors_flow`

### detectors_flow_signal
FLOW · контракт подкейса.

- берёт: `detectors_flow_core`: FlowContext
- кому нужен: `detectors_flow` (SubcaseSignal); `detectors_flow_churn` (SubcaseSignal, veto_bullish); `detectors_flow_dormant` (SubcaseSignal, veto_bullish); `detectors_flow_fuel` (SubcaseSignal, veto_common); `detectors_flow_hidden` (SubcaseSignal, veto_bullish); `detectors_flow_leverage` (SubcaseSignal, veto_bullish); `detectors_flow_spring` (SubcaseSignal, veto_bullish); `detectors_flow_taker` (SubcaseSignal, veto_bullish)

### detectors_flow_spring
FLOW · подкейс spring — пружина.

- берёт: `detectors_flow_config`: HOMOGENEITY_MIN, PLATEAU_MAX_RANGE, SPRING_BUY_BIAS, SPRING_MIN_EVENTS, SPRING_QUIET_MAX, SPRING_SELL_BIAS, SPRING_SQUEEZE_MAX, VORTEX_MULT_MAX, ZONE_NEAR_PCT, ZONE_SINGLE_SCALE_WEIGHT; `detectors_flow_core`: Bar, FlowContext, Zone; `detectors_flow_signal`: SubcaseSignal, veto_bullish
- кому нужен: `detectors_flow`

### detectors_flow_taker
FLOW · подкейс taker — смена стороны агрессора.

- берёт: `detectors_flow_config`: HOMOGENEITY_MIN, TAKER_BASE_WINDOW, TAKER_GAP, TAKER_LATE_WINDOW, TAKER_MIN_EVENTS, TAKER_MIN_QUOTE_VOL, TAKER_SHIFT_MIN, TAKER_STABILITY_MAX, TAKER_TREND_PENALTY, VORTEX_MULT_MAX; `detectors_flow_core`: Bar, FlowContext, Zone, _median, _slope, delta_series, homogeneity; `detectors_flow_signal`: SubcaseSignal, veto_bullish
- кому нужен: `detectors_flow`

### detectors_squeeze
Детектор manipulated squeeze — пампа на выжимании шортов.

- берёт: `analytics_indicators`: rsi_series; `core_binance`: K_CLOSE, K_QUOTE_VOLUME, get_funding_history, get_oi_history, get_spot_klines, klines_1d, series
- кому нужен: `analytics_candidate` (detect_squeeze)

### detectors_taiko
TAIKO Reversal Detector — старший таймфрейм.

- берёт: `analytics_indicators`: obv_series, rsi_series; `core_binance`: K_CLOSE, K_HIGH, K_LOW, K_OPEN, K_QUOTE_VOLUME, klines_1d, klines_1w, klines_htf, series
- кому нужен: `analytics_candidate` (TaikoSignal, detect_taiko)

### detectors_volume_surge
Volume Surge Detector — 1D.

- берёт: `core_binance`: K_CLOSE, K_OPEN, K_QUOTE_VOLUME, klines_1d, series
- кому нужен: `analytics_candidate` (detect_volume_surge)

### forecast_diff
Что изменилось в прогнозах за ПОСЛЕДНИЙ прогон (03.09, просьба владельца:

- кому нужен: `run` (write); `send_brief_email` (changes, text)
- данные: output/forecast_changes.json, output/forecasts.jsonl

### lab_junctions
ЛАБОРАТОРИЯ СТЫКОВ У ЛИДЕРОВ (16.09; владелец: «видно по индикаторам и переход между сессиями как основа и

- берёт: `core_binance` (поздно): get_klines; `core_config`: BASE_DIR, JUNCTION_ANSWER_BARS, JUNCTION_HIT_PCT, JUNCTION_KL_GAP, JUNCTION_LEAD_MIN, JUNCTION_LEAD_TOP, JUNCTION_NEAR_MIN, JUNCTION_PAIR, JUNCTION_TAIL_H, JUNCTION_VX_BARS, KLINGER_30M_EMA, VORTEX_N; `near_move`: SESS_OPEN
- кому нужен: `analytics_profile` (archive_index); `junction_log` (BAR, JUNCTION_ANSWER_BARS, JUNCTION_KL_GAP, JUNCTION_LEAD_MIN, JUNCTION_LEAD_TOP, JUNCTION_NEAR_MIN, JUNCTION_PAIR, JUNCTION_TAIL_H …); `render_book` (BAR, klinger_lines, leverage, opens_around, sess_name, vortex_lines)
- данные: junction_log.jsonl, near_move.json

## screener/jobs

### alts_schedule
СВОДКА МИКРОКАПОВ: когда все разом сливают и когда все разом растут.

- запускают: `run`
- данные: output/schedule.json

### analytics_bottom
ПУЗЫРЬ У ДНА (17.09, владелец: ENA — лонг от дна с белыми пузырями на 4ч, «хочется, чтобы такие вещи тоже

- берёт: `core_config` (поздно): BASE_DIR, BOARD_END_MIN_COINS, BOARD_END_SHARE, BOTTOM_APPROACH_PCT, BOTTOM_BUBBLE_FRESH_4H, BOTTOM_BUBBLE_OI_PCT, BOTTOM_BUBBLE_SIGMA, BOTTOM_CHASE_PCT, BOTTOM_END_FRESH_BARS, BOTTOM_KL30_BARS, BOTTOM_KL4H_BARS, BOTTOM_LOOKBACK_D …
- запускают: `run`
- данные: near_move.json, pump_leaders.json

### archive_intraday
АРХИВ ВНУТРИДНЕВНЫХ РЯДОВ (16.09, владелец: «давай intraday архивировать, а то квант только дневки

- берёт: `core_config`: ARCHIVE_KEEP_DAYS, BASE_DIR
- запускают: `run`

### backfill_binance
Часовые свечи с Binance Futures напрямую — без ключа, полгода.

- запускают: `run`

### backfill_gaps
Дозабор пропущенных свечей после простоя (05.09, владелец: «5–8 часов прогона

- берёт: `core_binance` (поздно): get_klines; `core_config`: BASE_DIR; `core_lock` (поздно): locked; `intraday_archive` (поздно): build_rows, write_rows; `liq_log` (поздно): AS_OF_MS, build; `reputation_cq` (поздно): AS_OF, AS_OF_PX, build
- запускают: `run`
- данные: forecasts.jsonl, gaps.jsonl, liq_log.jsonl

### backfill_intraday
ДОЗАБОР АРХИВА ДЛЯ НОВОЙ МОНЕТЫ (17.09, владелец: ONE шесть часов в первых и лидер, а в журнале её нет —

- берёт: `core_binance`: get_klines, get_oi_history; `core_config`: BACKFILL_BARS, BACKFILL_MIN_BARS, BASE_DIR; `core_http`: log
- запускают: `run`

### btc_pulse
Срез биткоина на каждый прогон (04.09) — output/btc_pulse.json + строка в liq_log.

- берёт: `analytics_liqmap`: liq_zones_oi; `candle_gate` (поздно): boundary, stamp; `coinglass_fetch` (поздно): _key, get, parse_liq_list; `core_binance` (поздно): get_oi_history, klines_1h, ohlcv; `core_config` (поздно): BASE_DIR, COINGLASS_ENABLED
- запускают: `run`
- данные: btc_premium.jsonl, btc_pulse.json, liq_log.jsonl

### cq_scheduler
Суточный планировщик дозабора CryptoQuant (30.08.2026).

- берёт: `config` (поздно): load
- данные: _summary.json

### depth_fetch
СТАКАН ПО ПЕРВЫМ (15.09, владелец: «по первым каждый прогон смотреть, где примерно висят толстые заявки —

- берёт: `core_binance` (поздно); `core_config`: BASE_DIR, DEPTH_LIMIT, DEPTH_MAX_COINS, DEPTH_MID_PCT, DEPTH_MIN_WALL_USD, DEPTH_NEAR_PCT, DEPTH_RANGE_PCT, DEPTH_RISING_PCT, DEPTH_SPOT, DEPTH_STEP_PCT, DEPTH_TOP_N, DEPTH_WALL_X
- кому нужен: `depth_tick` (fate, snapshot)
- запускают: `run`
- данные: book.json, depth.json, near_move.json, pump_leaders.json

### depth_tick
ПЛИТЫ СТАКАНА РАЗ В ТРИ МИНУТЫ (25.09, владелец: «нужны две вещи — сделки из новой стратегии и те монеты, что я

- берёт: `core_binance` (поздно): get_futures_tickers, get_klines, get_open_interest; `core_config`: BASE_DIR, BINANCE_FAPI, BINANCE_SPOT, DEPTH_LIMIT, DEPTH_SPOT, DEPTH_TICK_MIN_SNAPS, DEPTH_TICK_REMOVED_MIN_MIN, WEIGHT_SOFT_LIMIT; `core_time`: msg_hm; `depth_fetch`: fate, snapshot; `send_brief_telegram` (поздно): load_config, poll_subscribers, send_telegram; `sources_storage` (поздно): write_atomic
- запускают: `run`
- данные: alerts_sent.json, binance_ban.json, depth_events.jsonl, depth_mcap.json, depth_tick.json, paper_first3.json, watch.json

### entries_score
ЖУРНАЛ ЗАХОДОВ — считаем ТОЛЬКО первых и очередь (08.09).

- запускают: `run`
- данные: entries_score.json, market_bg.jsonl, queue_log.jsonl

### forecast_log
Журнал прогнозов (правка №3 списка 31.08, сделана 01.09).

- берёт: `core_lock`: locked; `core_time`: utc_hm, utc_today, utc_today_iso
- кому нужен: `run` (record, score)
- данные: REGIME_GATE.md, forecasts.jsonl, output/plots_live.json, output/pulse.json, plots_live.json, pulse.json

### intraday_archive
Внутридневной архив (05.09, владелец: «писать рядом с квантом данные внутри дня,

- берёт: `candle_gate` (поздно): boundary; `core_binance` (поздно): K_HIGH, K_LOW, K_OPEN, K_OPEN_TIME, get_klines, klines_30m_last; `core_config` (поздно): ARCHIVE_FILL_BACK_BARS, ARCHIVE_HEALTH_HOURS, ARCHIVE_MIN_COVER_PCT, BASE_DIR, BINANCE_FAPI; `core_http` (поздно): get_json
- кому нужен: `backfill_gaps` (build_rows, write_rows)
- запускают: `run`
- данные: archive_health.json, coinglass_fetch.json, leaders.json, liq_log.jsonl, near_move.json, oi_types.json, pulse.json, pump_leaders.json, reputation.json

### junction_log
ЖУРНАЛ СТЫКОВ И РЕЖИМА ЛИДЕРОВ (16.09; владелец: «внедряй всё сразу в журнал, пока как наблюдения, на ботов не

- берёт: `analytics_regime`: REGIME_BRANCH_BARS, REGIME_HURST_BARS, measures; `core_config`: BASE_DIR, JUNCTION_KLINES, JUNCTION_RECENT_BARS; `core_lock` (поздно): locked; `lab_junctions`: BAR, JUNCTION_ANSWER_BARS, JUNCTION_KL_GAP, JUNCTION_LEAD_MIN, JUNCTION_LEAD_TOP, JUNCTION_NEAR_MIN, JUNCTION_PAIR, JUNCTION_TAIL_H, JUNCTION_VX_BARS, _jl, _read, answer …
- запускают: `run`
- данные: junction_log.jsonl, junction_state.json, near_move.json

### lab_scan
ПЕРЕБОР ЗАКОНОМЕРНОСТЕЙ БЕЗ ПОДСКАЗКИ (16.09; владелец: «ты же сам всё это можешь увидеть, почему видишь только

- берёт: `core_binance` (поздно): K_HIGH, K_LOW, K_OPEN_TIME, get_klines; `core_config`: BASE_DIR
- запускают: `run`
- данные: near_move.json, windows.json

### liq_log
Лог сбора ликвидности — одна строка на монету за прогон (техдолг Л, §8, 04.09).

- берёт: `analytics_liqmap`: fuel_to_cap, liq_zones, liq_zones_oi; `candle_gate` (поздно): boundary, stamp; `core_binance` (поздно): get_oi_history, klines_1h, ohlcv; `external_data` (поздно): get_fundamentals
- кому нужен: `backfill_gaps` (AS_OF_MS, build)
- запускают: `run`
- данные: _summary.json, coinglass_crowd.json, liq_log.jsonl, liq_log_trim.json, pulse.json, reputation.json

### market_bg
ФОН РЫНКА — журнал признаков дня рядом с прогнозами (07.09, владелец: «нужно писать

- берёт: `core_config` (поздно): BASE_DIR, BG_WINDOW_H, LEADER_FLOW_BOARD_UP_PCT, LEADER_FLOW_HOURS, PUMP_LEADERS_PATH; `pump_pot` (поздно): build, hist_rows, line, write
- кому нужен: `render_intro` (bg_note, last_row)
- запускают: `run`
- данные: BTCUSDT.P_1D.json, btc.json, btc_clock.json, btc_pulse.json, coinglass_fetch.json, flow.json, market.json, market_bg.jsonl, market_cap.jsonl, market_now.json, near_move.json, pump_leaders.json

### near_move
БЛИЗКИЕ К ХОДУ (05.09) — фильтр по дневкам cq_v2, правило-кандидат из разбора

- берёт: `analytics_vortex` (поздно): compact, read_symbol; `core_binance` (поздно): get_klines; `core_config` (поздно): BASE_DIR, FAST_AGAINST_BLOCKS_INFLOW, MANY_LEADERS_LIFT_BEFORE_H, MANY_LEADERS_MIN_VOL, MANY_LEADERS_N, MANY_LEADERS_PCT, OI_DRY_PCT, OI_DRY_PENALTY, OI_INFLOW_BOOST, OI_INFLOW_BOOST_MAX, OI_INFLOW_DEMAND_BOOST, OI_INFLOW_PCT …; `core_tail`: tail_lines; `external_data` (поздно): get_fundamentals; `live_day` (поздно): live_rows, load_live
- кому нужен: `lab_junctions` (SESS_OPEN)
- запускают: `run`
- данные: circ_supply.json, coinglass_fetch.json, near_move.json, pulse.json, pump_leaders.json, queue_log.jsonl, queue_state.json, reputation.json

### oi_types
Прирост плеча ПО ТИПУ (05.09) — подсказал Leviathan: бар красится не

- берёт: `candle_gate` (поздно): boundary, stamp; `core_binance` (поздно): get_oi_history, klines_1h, ohlcv; `core_config`: BASE_DIR
- запускают: `run`
- данные: oi_types.json

### pump_pot
КОТЁЛ БОЛЬШИХ РОСТОВ (10.10 ~23:30 UTC, владелец: «нужно писать каждый большой рост и отнимать из 600 млн капитализации, условно раз в прогон

- берёт: `core_config` (поздно): BASE_DIR
- кому нужен: `fast_state` (hist_rows); `market_bg` (build, hist_rows, line, write)
- данные: circ_supply.json, pump_pot.json, pump_pot.jsonl

### reputation_cq
Репутация усилий по архиву CryptoQuant v2 (Р-2, 30.08.2026).

- берёт: `analytics_liqmap` (поздно): liq_zones; `core_config` (поздно): BASE_DIR; `live_day` (поздно): live_rows
- кому нужен: `analytics_stars` (live_refresh); `backfill_gaps` (AS_OF, AS_OF_PX, build); `run` (build)
- данные: coinglass_crowd.json, coinglass_fetch.json, live_day.json, output/reputation.json, pulse.json

## screener/sources

### balances_coinglass
Балансы бирж (Г-7): заводы и выводы монет журнала числом.

- берёт: `coinglass_fetch`: BASE_DIR, Denied, PAUSE_SEC, _base_coin, _body, _journal_coins, _key, get
- кому нужен: `render_page` (for_screens); `run` (auto_update)
- данные: coinglass_balances.json

### binance_crowd
Расстановка толпы с Binance — замена crowd_coinglass (24.09).

- берёт: `binance_fetch`: _base_coin, _journal_coins; `core_config`: BASE_DIR, BINANCE_FAPI; `core_http`: get_json
- кому нужен: `run` (auto_update)
- данные: binance_crowd.json, coinglass_crowd.json

### binance_fetch
Срез по монетам с Binance — замена coinglass_fetch (24.09, владелец: «нет денег больше на coinglass»).

- берёт: `analytics_leaders` (поздно): tracked_symbols; `candle_gate` (поздно): boundary, stamp, wait_closed; `core_binance`: closed_only, get_funding_rate, get_klines, get_oi_history, get_spot_klines; `core_config`: BASE_DIR, BINANCE_FETCH_MAX_COINS, BINANCE_FETCH_THREADS
- кому нужен: `binance_crowd` (_base_coin, _journal_coins); `run` (collect)
- данные: binance_fetch.json, coinglass_fetch.json, liq_sides.json

### coinglass_fetch
Сборщик Coinglass по журналу: одна команда — один срез.

- берёт: `analytics_leaders` (поздно): tracked_symbols; `candle_gate` (поздно): GateTimeout, boundary, missing_stamp, stamp, target, wait_closed, wait_coinglass; `config` (поздно): get; `core_config`: BASE_DIR, CG_HEADROOM, CG_RPM; `core_http`: log
- кому нужен: `balances_coinglass` (BASE_DIR, Denied, PAUSE_SEC, _base_coin, _body, _journal_coins, _key, get); `btc_pulse` (_key, get, parse_liq_list); `crowd_coinglass` (BASE_DIR, Denied, PAUSE_SEC, _base_coin, _body, _journal_coins, _key, get); `etf_coinglass` (BASE_DIR, Denied, PAUSE_SEC, _body, _key, get); `netflow_coinglass` (BASE_DIR, Denied, PAUSE_SEC, _body, _journal_coins, _key, get); `render_page` (for_screens); `run` (collect); `unlocks_coinglass` (BASE_DIR, Denied, PAUSE_SEC, _base_coin, _body, _journal_coins, _key, get)
- данные: book.json, coinglass_fetch.json, output/book.json, output/leaders_last.json, output/positions.json, output/reputation.json

### crowd_coinglass
Расстановка толпы (Г-4): кто в лонге — счета и позиции топов.

- берёт: `coinglass_fetch`: BASE_DIR, Denied, PAUSE_SEC, _base_coin, _body, _journal_coins, _key, get
- кому нужен: `run` (auto_update)
- данные: coinglass_crowd.json

### cryptoquant_fetch
Сборщик CryptoQuant v2 — деривативы всего журнала (30.08.2026).

- берёт: `config` (поздно): load
- данные: _summary.json, leaders.json

### etf_coinglass
Потоки фондов (Г-6): ETF BTC/ETH/SOL/XRP числом, без ручного поиска.

- берёт: `coinglass_fetch`: BASE_DIR, Denied, PAUSE_SEC, _body, _key, get
- кому нужен: `run` (auto_update)
- данные: coinglass_etf.json

### external_data
external_data.py — интеграция CoinGecko + DefiLlama для fundamental analysis.

- кому нужен: `liq_log` (get_fundamentals); `near_move` (get_fundamentals)
- данные: coins_list.json, protocols_list.json

### live_day
ЖИВОЙ ДЕНЬ — ОДИН МОДУЛЬ НА ВСЕХ (06.09, владелец: «а как ты это забываешь постоянно?

- берёт: `core_config`: BASE_DIR
- кому нужен: `near_move` (live_rows, load_live); `reputation_cq` (live_rows)
- данные: output/coinglass_fetch.json, pulse.json

### netflow_coinglass
Приток к капитализации (Г-3): спотовые деньги числом.

- берёт: `coinglass_fetch`: BASE_DIR, Denied, PAUSE_SEC, _body, _journal_coins, _key, get
- кому нужен: `run` (auto_update)
- данные: coinglass_netflow.json

### reservoir_fetch
Помощник резервуара (Р-20) на CoinMarketCap.

- берёт: `core_config`: BASE_DIR; `core_time`: utc_today
- кому нужен: `run` (auto_update)
- данные: reservoir.json

### sources_coinglass
Сбор Coinglass: что рынок ДЕЛАЕТ, а не что о нём думают.

- берёт: `analytics_leaders` (поздно): tracked_symbols; `core_config`: BASE_DIR; `core_http`: log
- данные: coinglass.json

### sources_external
Интеграция CoinGecko и DefiLlama для фундаментального контекста.

- берёт: `core_config`: BASE_DIR
- кому нужен: `analytics_candidate` (build_fundamental_take_live, get_fundamentals)
- данные: coins_list.json, protocols_list.json

### sources_hyperliquid
Hyperliquid: съём позиций отслеживаемых китов и контекста рынка.

- берёт: `core_config`: BASE_DIR; `core_http`: log
- кому нужен: `analytics_hyperliquid` (STATE_PATH); `run` (collect_hyperliquid)
- данные: hl_state.json, hl_whales.json

### unlocks_coinglass
Разлоки-автомат (Г-5): расписания Coinglass + сверка с unlocks.json.

- берёт: `coinglass_fetch`: BASE_DIR, Denied, PAUSE_SEC, _base_coin, _body, _journal_coins, _key, get
- кому нужен: `render_page` (for_screens); `run` (auto_update)
- данные: coinglass_unlocks.json, unlocks.json

### whales_coinglass
Киты Hyperliquid через Coinglass (31.08): сводки как в телеге.

- берёт: `config`: load
- кому нужен: `run` (collect)
- данные: reputation.json, whales.json

## tools

### bubbles_now
У кого сейчас есть пузыри рыночных заявок (бары за сутки с оборотом выше среднего на 2σ).

- берёт: `core_config`: BASE_DIR
- данные: coinglass_fetch.json

### check_journal
СЧИТАЛКА ЖУРНАЛА ОЧЕРЕДИ (15.09; правило владельца 11.09: журнал заходов смотреть ВКУПЕ С ФОНОМ, фон первым —

- берёт: `core_config`: BASE_DIR
- данные: paper_crowd.jsonl, paper_crowd_backfill.jsonl, paper_end.jsonl, paper_end_backfill.jsonl, paper_fast.jsonl, queue_log.jsonl, verdict_log.jsonl

### coin_check
ПРОВЕРКА ПО МОНЕТАМ: ЧТО ГДЕ РАБОТАЕТ (30.09, владелец: «проверь, что и где работает, а что нет по монетам»).

- берёт: `fast_tier`: _liq_hourly
- данные: _15.json, coin_check.md, spike_log.jsonl, trades.json

### fill_unlocks
Заполнение постоянных полей unlocks.json по журналу лидеров.

- данные: output/leaders.json, unlocks.json

### fundamental_revenue
Третий фильтр, замер по журналу: откуда в монете деньги.

- данные: fundamental_revenue.json, output/latest.json, output/leaders.json

### klinger_retro
Ретро Г-16: были ли вихрь+дельта+Клингер ДО хода. Руками, с сетью.

- берёт: `analytics_klinger`: kvo_series

### lab_tops
ВЕРШИНЫ ХОДОВ — ЕСТЬ ЛИ ПРИЗНАК В МОМЕНТ ВЕРШИНЫ (25.09, владелец после ARK 14.09 и PLAY 25.09: «меряй»).

- берёт: `core_config` (поздно): BASE_DIR, BINANCE_FAPI, PUMP_JUMP_PCT; `core_http` (поздно): get_json

### liq_links
Ссылки на карты ликвидаций Coinglass по монетам журнала.

- берёт: `analytics_leaders` (поздно): tracked_symbols
