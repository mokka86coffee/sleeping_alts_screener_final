# screener/ — анализ монет медленного бота

Всё, что run.py считает по каждой монете внутри прогона (импортом, без своего процесса): метрики, детекторы, скоринг,
вето, торговый план, журналы лидеров и пульса. Правило: модуль считает признак монеты или рынка и сам в сеть почти
не ходит (сеть — в sources/). Шаги прогона, которые живут отдельным подпроцессом, — в jobs/; сбор данных — в sources/.

Цепочка прогона: run → `analytics_candidate.build_candidate` → метрики (`analytics_metrics` ← indicators, intraday,
klinger, levels, liqmap, unlocks, leaders) → детекторы (`detectors_*`) → `analytics_scoring` → `analytics_veto` →
`analytics_strategy`. После анализа run пишет `analytics_leaders` (журнал лидеров) и `analytics_pulse` (пульс).

## Живое ядро прогона

| модуль | что делает | кто зовёт | пишет |
|---|---|---|---|
| `analytics_candidate` | сборка кандидата: метрики, детекторы, скоринг, вето, стратегия | run | — |
| `analytics_metrics` | метрики монеты: сырые числа и подписи | analytics_candidate, analytics_veto, analytics_flow, страницы | — |
| `analytics_indicators` | технические индикаторы, чистые функции | analytics_metrics, analytics_intraday, analytics_momentum, core_binance, detectors_squeeze, detectors_taiko | — |
| `analytics_intraday` | что с монетой прямо сейчас (внутри дня) | analytics_metrics | — |
| `analytics_klinger` | Клингер (KVO) по свечам | analytics_metrics, tools/klinger_retro | — |
| `analytics_levels` | уровни: сопротивления, поддержки, границы диапазона | analytics_metrics, analytics_strategy | — |
| `analytics_liqmap` | модельная карта ликвидаций по свечам | analytics_metrics, liq_log, btc_pulse, reputation_cq | — |
| `analytics_momentum` | момент-величины FLOW | detectors_flow, analytics_stars, render_orbit, render_flow_report | — |
| `analytics_buzz` | внимание рынка, детектор вирусного разгона | analytics_candidate | — |
| `analytics_scoring` | скоринг монеты по именованным слагаемым | analytics_candidate | — |
| `analytics_veto` | вето: почему монета не идёт в работу | analytics_candidate | — |
| `analytics_strategy` | торговый план: вход, стоп, цели | analytics_candidate | — |
| `analytics_unlocks` | разлоки из ручного unlocks.json | analytics_metrics, analytics_stars | output/unlocks_seen.json |
| `analytics_leaders` | журнал лидеров FLOW и аномальных объёмов | run, analytics_metrics, binance_fetch, страницы | output/leaders.json, leaders_archive.json, anomaly_volume.json, pump_leaders.json |
| `analytics_pulse` | пульс монет: неделя + архив 30 дней | run, analytics_exit/momentum/permission/squeeze/stars | pulse.json |
| `analytics_manual` (+`analytics_manual_fields`) | ручные дела со сроками (`run.py --done КЛЮЧ`) | run | manual_state.json |
| `analytics_vortex` | быстрый вихрь на получасовках | analytics_pulse, near_move | — |
| `analytics_profile` | профиль лидера для звёзд | render_intro | — |
| `analytics_regime` | меры режима по получасовкам | render_book, junction_log | — |
| `forecast_diff` | что изменилось в прогнозах за последний прогон: появился / сменился / осечка / снят | run | output/forecast_changes.json |
| `lab_junctions` | стыки сессий у лидеров | render_book, analytics_profile, junction_log | — |
| `detectors_dexe`, `detectors_taiko`, `detectors_squeeze`, `detectors_volume_surge` | отдельные детекторы | analytics_candidate | — |
| `detectors_flow` + `detectors_flow_*` | семейство FLOW: диспетчер, ядро, контракт, пороги и подкейсы (churn, dormant, fuel, hidden, leverage, spring, taker) | analytics_candidate (через detectors_flow) | — |

## Только для старых страниц (на удаление потом, сейчас работают)

Нужны лишь render_page/render_orbit/render_dashboard (dashboard, podium, brief, coin, index):
`analytics_stars`, `analytics_flatwatch` (пишет output/flat_watch.json), `analytics_portfolio`, `analytics_actionlog`
(actions_log.jsonl), `analytics_decisions`, `analytics_action`, `analytics_calendar`, `analytics_coinglass`,
`analytics_demand`, `analytics_exit`, `analytics_flow`, `analytics_hyperliquid`, `analytics_link`, `analytics_permission`,
`analytics_reservoir`, `analytics_rr`, `analytics_size`, `analytics_squeeze`.
Никто не зовёт: `analytics_listing`.

## Запуск

Импортируются из run.py. Руками запускается только лаборатория стыков:

```
.venv/bin/python screener/lab_junctions.py --only BR      # одна монета
.venv/bin/python screener/lab_junctions.py --days 4       # все монеты сводки за 4 дня
```
