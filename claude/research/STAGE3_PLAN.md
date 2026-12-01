# Этап 3 — архитектура без изменения поведения (план, 01.12)

Условие: ничего не ломается, правила и пороги не меняются. Главное — открытие/закрытие сделок fast_tier.

## Не трогаем на этом этапе
- **fast_tier.py** — не резать: тесты подменяют `ft.time/get_json/BASE_DIR/STATE/LOG/ses_gate…` (~30 имён), replay_day.py:118 подменяет пути;
  inspect.getsource читает тексты `step/wake_step/flush_entries` по якорям. Вынесенная функция тихо пойдёт в живую сеть и живой output/.
  Разрез — отдельным этапом после переделки тестов на явную подстановку.
- **core_config.py** — не резать: бот переписывает две строки регуляркой; 213 импортов под except → имя, ушедшее из модуля, тихо станет умолчанием.
- **bingx_trader.py** — подписанные POST, ретрай = дубль ордера.
- Свечи Binance и HTTP мимо core_http — не сливать: меняются данные (срез текущей свечи, кэш) и темп запросов.

## Шаги (каждый — коммит; после каждого layout_check, test_time_utc, module_map, для бота — bot_test.sh)
0. Метка `pre-stage3`, эталон bot_test (итоги, число входов/выходов).
1. claude/research/test_cc_names.py — сторож имён core_config (ast): сейчас 19 имён импортируются, но в core_config их нет → работают умолчания.
2. render/render_book.py:55–58 — разбить try: из-за отсутствующего PAPER_FAST_OI_BARS умолчание берёт и SPIKE_FUND_NEG (значение сейчас то же).
3. В архив: `FILESюmd`, `render_coinpy` (старые копии в корне).
4. core/core_io.py: read_json, read_jsonl (поток), read_jsonl_text (splitlines), write_json_atomic, write_text_atomic, fnum — без пользователей.
5. Псевдонимы чтения JSON в screener/jobs и lab_junctions (тела идентичны).
6. fnum: btc_pulse, liq_log, analytics_klinger/pulse/stars/liqmap.
7. render_accuracy + entries_score: общие _jsonl/_bars.
8. Бот, чтение: fast_state/_read,_rows; fast_review; surge_journal; paper_book_base (имена-псевдонимы сохранить).
9. Бот, атомарная запись (кроме fast_tier/bingx_trader) — побайтная сверка вывода.
10. fast_state: 6 блоков конфига Телеграма и 5 обёрток → _qs_cfg/_qs_send.
11. SESS_OPEN из near_move → core_time (lab_junctions перестанет тянуть 1600 строк near_move ради константы).
12. Цикл fast_state ↔ render_book (render_book грузит второй экземпляр fast_state) → bot/fast_bx.py.
13. core/paths.py — пути данных константами (pulse.json зашит в 17 файлах, cq_v2/intraday в 25…); кроме fast_tier/bingx_trader/fast_px.
14. run.py: хелпер _job для 18 блоков subprocess.run; alert_telegram → core как есть.
15. run_once (~900 строк) → функции-шаги в run.py.
16. fast_state: Телеграм → bot/fast_tg.py, доска → bot/fast_board.py.

## Найдено попутно (решения владельца)
- 19 имён из `from core_config import …` в core_config нет — работают умолчания (BACKFILL_*, BG_WINDOW_H, BINANCE_FETCH_*, COINGLASS_ENABLED,
  FAST_BUBBLE_AFTER, LEADER_STARS_*, PAPER_CROWD_*, PAPER_FAST_OI_BARS, PICK_DELTA_NORM_X, PROFILE_*). Добавлять ли их в конфиг — владелец.
- bot/surge_journal.py:125,237 ходит в BingX за данными — противоречит правилу «данные BingX не смотреть».
- bot/book_fon.py:39 импортирует несуществующий paper_sight.
- Скриншоты cg_shot не делаются: в .venv нет playwright.
- Киты (Coinglass) стоят с 29.09 (401), CryptoQuant с 16.11.
