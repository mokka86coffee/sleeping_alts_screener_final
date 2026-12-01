# tools/ — ручные инструменты

Скрипты, которые запускают руками: никто из кода их не импортирует и не запускает (ни run.py, ни fast_tier, ни
проверки). Правило: если скрипт нужен только человеку для разового счёта или сверки и не входит в прогон — он здесь.
Корень данных — `project_paths.ROOT` (или `core_config.BASE_DIR`); пути по умолчанию в argparse (`output/…`) —
от текущей папки, поэтому запускать из корня проекта.

| модуль | что делает | сеть | пишет |
|---|---|---|---|
| `check_journal` | считалка журнала очереди output/queue_log.jsonl: ход за N часов к доске, срезы по признакам внутри каждого фона | нет | — (печать) |
| `coin_check` | по монетам журнала всплесков и сделок бота — какие источники фона есть (поток ликвидаций, Coinglass, спот, история, пузырь) | нет (читает файлы; импортирует fast_tier) | output/coin_check.md |
| `fill_unlocks` | постоянные поля unlocks.json (доля обращения, FDV, ATH/ATL) с CoinGecko по журналу лидеров; события не трогает | да | unlocks.json (`--dry` — только печать) |
| `fundamental_revenue` | выручка протокола (DefiLlama) против биржевого оборота по монетам журнала лидеров | да | fundamental_revenue.json |
| `klinger_retro` | ретро Г-16: были ли вихрь, дельта и Клингер до хода монеты (дневки Binance) | да | — (печать) |
| `lab_tops` | вершины ходов: отделяют ли интерес, фандинг и топ-трейдеры вершину от продолжения (30 суток) | `--fetch` — да | cq_v2/hist/tops/<монета>.json (`--fetch`) |
| `liq_links` | ссылки на карты ликвидаций Coinglass по монетам журнала или по тикерам | нет | — (печать) |

Работает при импорте (весь счёт на уровне модуля): `coin_check` — его не импортировать, только запускать.

## Запуск

Из корня проекта:

```
.venv/bin/python tools/check_journal.py --hours 12 --days 7 --min 10
.venv/bin/python tools/coin_check.py                      # → output/coin_check.md
.venv/bin/python tools/fill_unlocks.py --dry              # показать, не записывая
.venv/bin/python tools/fundamental_revenue.py
.venv/bin/python tools/klinger_retro.py MYX PROM --days 150
.venv/bin/python tools/lab_tops.py --fetch                # скачать 30 суток в cq_v2/hist/tops/
.venv/bin/python tools/lab_tops.py                        # посчитать
.venv/bin/python tools/liq_links.py PROM BLESS
```
