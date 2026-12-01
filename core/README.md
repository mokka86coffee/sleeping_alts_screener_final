# core/ — общее для всех

Модули без своей логики рынка, которые нужны и медленному боту (run.py), и быстрому (fast_tier.py), и страницам:
сеть, время, модели, замки, хранение. Правило: если модуль импортируют из двух и более частей проекта и он не считает
сигналы — он здесь. Пороги (core_config.py) остаются в корне: fast_tier переписывает его текст по пути.

| модуль | что делает | кто зовёт | пишет |
|---|---|---|---|
| `core_http` | HTTP-слой: одна сессия, токен-бакет по весам Binance, ретраи, кэш ответов | почти все, кто ходит в сеть: run, fast_tier, fast_state, fast_px, liq_stream, core_binance, bubbles, sources/*, jobs/* | — |
| `core_binance` | публичный API Binance: тикеры, свечи, фандинг, OI, спот | run, analytics_*, detectors_*, jobs (backfill_*, btc_pulse, depth_*), binance_fetch | — |
| `core_models` | модели данных: кандидат, воронка, снимок прогона | run, analytics_*, render_* (дашборд, орбита, карточки) | — |
| `core_time` | время проекта — только UTC | render_intro, render_coin, render_journal, cg_shot, forecast_log, depth_tick, send_brief_telegram и др. | — |
| `core_tail` | хвост большого журнала без чтения целиком | near_move, analytics_profile, render_intro, render_coin | — |
| `core_lock` | замок файла (перезапись forecasts.jsonl) | forecast_log, backfill_gaps, junction_log | — |
| `candle_gate` | граница получасовой свечи и ожидание её закрытия у Binance | run, binance_fetch, coinglass_fetch, btc_pulse, intraday_archive, liq_log, oi_types | — |
| `config` | ключи из config/config.json, config/cryptoquant_config.json | run, coinglass_fetch, cryptoquant_fetch, cq_scheduler, whales_coinglass | — |
| `sources_storage` | снимки прогонов: история и последний срез, атомарная запись | run, liq_stream, analytics_leaders, analytics_pulse, analytics_vortex, depth_tick, render_intro | output/latest.json, output/runs/ |
| `send_brief_email` | письмо-рапорт прогона на почту (почта не работала никогда — на удаление потом) | run (send_after_run) | — ; настройка — output/email_config.json |
| `send_brief_telegram` | сводка прогона и сообщения в Телеграм (общая отправка) | run, fast_state, fast_review, cg_shot, depth_tick | tg_soon.json, config/telegram_subscribers.json; ключи — config/telegram_config.json |

Телеграм остаётся (send_brief_telegram, bot/cg_shot, отправки из fast_state, fast_review, run). Сейчас ничего не
уходит (ответ 401): владелец сменил ключ бота. Чтобы заработало, новый токен кладётся в config/telegram_config.json.
Ключи config/*.json живут только на диске: в git их нет и класть не надо.

## Запуск

Сами по себе не запускаются, кроме проверки Телеграма и почты:

```
.venv/bin/python core/send_brief_telegram.py --dry     # печать без отправки
.venv/bin/python core/send_brief_email.py --dry        # печать письма без отправки
```
