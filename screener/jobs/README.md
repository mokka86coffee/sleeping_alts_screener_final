# screener/jobs/ — шаги прогона отдельным процессом

Шаги медленного бота, которые run.py запускает подпроцессом по пути `screener/jobs/x.py` (кроме forecast_log,
reputation_cq и pump_pot — их импортируют). Правило: шаг пишет свой файл в output/ или cq_v2/, падение шага не роняет
прогон (уходит в реестр сбоев), у каждого есть ручной запуск «печать без записи».

## Порядок за один прогон (run.py, run_once)

1. `near_move.py --write` → `analytics_bottom.py --fix-near-move --write` (правит только что записанный near_move.json)
2. ждёт свой поток среза (screener/sources/binance_fetch), затем импортом: `reputation_cq.build` → `forecast_log.record/score`
3. `liq_log.py --trim` (раз в сутки), затем веером разом: `liq_log.py --write` (если LIQ_LOG_ENABLED), `oi_types.py --write`, `btc_pulse.py --write`
4. `intraday_archive.py --write` → `backfill_intraday.py`
5. `lab_scan.py --days 30 --write` — раз в сутки, первый прогон после LAB_SCAN_HOUR UTC
6. `depth_fetch.py --write`
7. (проверка, что жив fast_tier.py --loop) → `junction_log.py --write`
8. `archive_intraday.py --write` — раз в сутки
9. `intraday_archive.py --fill` → `intraday_archive.py --health`
10. `market_bg.py --write` (внутри импортирует `pump_pot`) → `entries_score.py --days 14 --write`
11. медленный поток, отчёт его не ждёт: `backfill_gaps.py --from … --to …` (только после простоя);
    `cq_scheduler.py --once` (отдельный процесс, замок cq_v2/_fetch.lock); если output/schedule.json старше 20 ч —
    `backfill_binance.py`, затем `alts_schedule.py --sync --regime --json`
12. дальше страницы (render/) и коммит

Отдельно от прогона: `depth_tick.py --write` — нить в `run.py --loop`, раз в 3 минуты.

## Модули

| модуль | что делает | кто зовёт | пишет (output/, если не сказано иное) |
|---|---|---|---|
| `near_move` | «близкие к ходу»: фильтр по дневкам cq_v2, очередь | run; импорт — lab_junctions | near_move.json, queue_state.json, queue_log.jsonl |
| `analytics_bottom` | пузырь у дна, «вынос доски» / «рука вернулась» в near_move | run | near_move.json (правка) |
| `reputation_cq` | репутация усилий по архиву CryptoQuant | run (импорт), analytics_stars, backfill_gaps | reputation.json |
| `forecast_log` | журнал прогнозов и их счёт | run (импорт) | forecasts.jsonl (читает plots_live.json от render_page) |
| `liq_log` | карта уровней ликвидаций, строка на монету | run | liq_log.jsonl |
| `oi_types` | прирост плеча по типу | run | oi_types.json |
| `btc_pulse` | срез биткоина | run | btc_pulse.json, btc_premium.jsonl, строка в liq_log.jsonl |
| `intraday_archive` | строка на закрытую свечу по монете; долив и проверка | run; импорт — backfill_gaps | cq_v2/intraday/*.jsonl, archive_health.json |
| `backfill_intraday` | дозабор истории новой монете | run | cq_v2/intraday/*.jsonl |
| `lab_scan` | перебор окон по 30 дням | run | windows.json |
| `depth_fetch` | стакан по первым, звёздам и книге | run; импорт — depth_tick | depth.json, book.json |
| `depth_tick` | плиты стакана раз в 3 мин, тревоги в Телеграм | нить run.py --loop | depth_tick.json, depth_events.jsonl, depth_mcap.json, alerts_sent.json |
| `junction_log` | журнал стыков и режима лидеров (ни один бот не читает) | run | junction_log.jsonl, junction_state.json |
| `archive_intraday` | раз в сутки закрытые дни intraday и depth в gz | run | cq_v2/archive/<ГГГГ-ММ>/<день>.jsonl.gz |
| `market_bg` | фон рынка: строка на прогон | run; импорт — render_intro | market_bg.jsonl, btc_clock.json, market_cap.jsonl |
| `pump_pot` | котёл больших ростов | импорт — market_bg, fast_state | pump_pot.json, pump_pot.jsonl |
| `entries_score` | журнал заходов: первые и очередь | run | entries_score.json |
| `backfill_gaps` | дозабор пропущенных свечей после простоя | run (медленный поток) | liq_log.jsonl, forecasts.jsonl, gaps.jsonl |
| `cq_scheduler` | обход CryptoQuant (зовёт screener/sources/cryptoquant_fetch) | run (медленный поток) | cq_v2/<монета>.json, cq_v2/_fetch.log |
| `backfill_binance` | часовые свечи Binance за полгода (на удаление потом) | run, раз в сутки | hourly/ |
| `alts_schedule` | расписание микрокапов (на удаление потом) | run, раз в сутки | schedule.json |

## Запуск руками (из корня проекта)

Без `--write` шаги только печатают:

```
.venv/bin/python screener/jobs/near_move.py --only 4,arb,bless
.venv/bin/python screener/jobs/market_bg.py
.venv/bin/python screener/jobs/depth_fetch.py --only ARK
.venv/bin/python screener/jobs/intraday_archive.py --only 4
.venv/bin/python screener/jobs/pump_pot.py --history
.venv/bin/python screener/jobs/entries_score.py --days 7
.venv/bin/python screener/jobs/backfill_gaps.py --dry
```

С `--write` — то же, что делает прогон (см. порядок выше).
