# screener/sources/ — сбор данных из сети

Модули, которые ходят во внешние источники (Binance, CryptoQuant, CoinGecko/DefiLlama, Hyperliquid, Coinglass) и
кладут срез в файл; анализ читает файл, а не сеть. Правило: один источник — один сборщик, режим «показать» без
записи и `--write`. Анализ только по Binance; Coinglass выключен флагом (COINGLASS_ENABLED не задан → False),
его сборщики остались соседями.

| модуль | что делает | кто зовёт | пишет (output/) |
|---|---|---|---|
| `binance_fetch` | срез по монетам с Binance — замена coinglass_fetch; штамп свежести = ворота публикации | run (своим потоком, каждый прогон) | binance_fetch.json, coinglass_fetch.json (то же имя, что читают все) |
| `binance_crowd` | расстановка толпы с Binance | run (медленный поток) | coinglass_crowd.json, binance_crowd.json |
| `cryptoquant_fetch` | деривативы CryptoQuant v2 всего журнала | screener/jobs/cq_scheduler (подпроцессом) | cq_v2/<монета>.json, cq_v2/_summary.json |
| `live_day` | живой день: один модуль на всех | near_move, reputation_cq | — |
| `external_data`, `sources_external` | CoinGecko + DefiLlama для фундаментального контекста | liq_log, near_move / analytics_candidate | coins_list.json, protocols_list.json (кэш) |
| `sources_hyperliquid` | позиции отслеживаемых китов Hyperliquid (на удаление потом) | run, analytics_hyperliquid | hl_state.json |
| `reservoir_fetch` | резервуар стейблкоинов (на удаление потом) | run (медленный поток) | reservoir.json (корень) |
| `coinglass_fetch` | сборщик Coinglass (выключен флагом) | run при COINGLASS_ENABLED | coinglass_fetch.json |
| `crowd_coinglass`, `etf_coinglass`, `balances_coinglass`, `netflow_coinglass`, `unlocks_coinglass`, `whales_coinglass` | срезы Coinglass: толпа, ETF, балансы, приток, разлоки, киты (выключены или на удаление потом) | run (медленный поток), render_page | coinglass_crowd/etf/balances/netflow/unlocks.json, whales.json |
| `sources_coinglass` | старый сбор Coinglass, никто не зовёт | — | coinglass.json |

## Запуск руками (из корня проекта)

```
.venv/bin/python screener/sources/binance_fetch.py ENA ONE        # показать по названным, без записи
.venv/bin/python screener/sources/binance_fetch.py --write        # записать срез
.venv/bin/python screener/sources/binance_crowd.py --write
.venv/bin/python screener/sources/cryptoquant_fetch.py --only ena,btr --days 3
```
