# Вынос логики из render в analytics (MVC) — план, 01.12

Правило владельца: модель — данные Binance (screener/sources, cq_v2, output/*.json); контроллер — analytics (screener/*, core/);
вид — render/* (шаблоны, CSS, SVG, сериализация готового payload). Render не импортирует логику из других render; никто не
импортирует логику из render. Общий вид (render_theme: esc, цвета, tv_url, tone_for_score) — допустим.
«Ничего потерять нельзя»: шаги 1–14 НЕ меняют ни одного байта данных на страницах и в output/. Шаг за шагом.

Порядок каждого шага: executor → page-tester (стенд, побайтно + скриншоты) → mvc-reviewer (дифф против этого плана) →
живой прогон (страницы обновились, бот прошёл цикл). Главная карточка — coin.html (render_coin), её трогаем особенно аккуратно.

**coin.html — эталон (владелец 01.12: «её взять за основу, всё вынести в аналитику из всех рендеров и по ней сверяться»).**
В карточке собран весь функционал медленного бота. После КАЖДОГО шага page-tester сверяет coin.html первым:
payload coinData целиком (все монеты) побайтно/как объект + скриншоты карточки для нескольких монет (coin.html#<SYM> — первые
очереди, одна из «на неделе», одна без данных) до/после. Любое отличие в карточке — шаг не принят.

## Стенд сверки (шаг 1)
`claude/research/render_golden.py`: собирает ВСЕ страницы в одном процессе из замороженного входа и сравнивает с эталоном.
- вход: pickle `(candidates, snapshot)` — выгрузка в run.py перед build_pages под переменной окружения (без неё поведение то же)
  + копия нужных файлов output/ и cq_v2/ в scratch-папку;
- `random.seed(0)`; сеть подменена записанными ответами (get_btc_context, get_btc_dominance; get_klines — падает → берётся архив);
  `say` — no-op; все записи (write_text, open на запись, write_atomic) уводятся в scratch и тоже сравниваются;
- HTML вне JSON-блоков — побайтно; JSON-блоки (ob-data, obpData, obfData, coinData, introData) — как объекты, с маской полей
  времени (ts, at, sources.*, verdict_log.at);
- скриншоты headless Chrome каждой страницы → claude/research/page_baseline/.

## Шаги без изменения результата
1. Стенд + эталон (см. выше).
2. Мёртвое: импорты render_orbit.py:26–28, :44; тела после return render_intro.py:245–272 и :315–330 (НЕ 275/335: там except, return out и _QH/_QS/_QT — удаление роняет intro); импорт render_brief render_page.py:40 и build_page :224 (нигде не вызываются); LEAD_HOT_X/LEAD_MAX
   (render_dashboard.py:762/765, после grep). Старая ветка collect_items/paper_first3 — только после «да» владельца.
3. Общий вид в render_theme: tv_url (render_card), tone_for_score (render_svg), render_caption (render_blocks), _tick (render_common).
4. source_stamps + _parse_ts (render_coin:261) → screener/analytics_coin.py; render_scheme:123 и render_coin берут оттуда.
5. render_common: _num/_get/_pick и подписи RR_MIN/SURGE_NOTE/IMP_NOTE → screener/analytics_slices.py; FLOW_NODES → render_dashboard;
   CASE_STRAT → CASE_STAGE (analytics_flow) + цвета (render_theme); market["strat"] — тот же словарь (порядок ключей!).
6. build_slices, _actionable, _tradable (render_dashboard:46–282) → analytics_slices; HOURLY_RVOL=3.0 одной константой.
7. analytics_leaders.ranked_leaders() — одно ранжирование leaders.json/anomaly_volume.json; random.shuffle пока оставить.
8. orbit_market, _orbit_dormant, _round_dom, числа _orbit_nodes (render_orbit) → screener/analytics_market.py (сеть — туда же).
9. screener/analytics_screens.build_view_data(candidates, snapshot, persist) ← тело render_page.build_pages:157–204 и _attach_coinglass;
   порядок «рынок → звёзды → портфели → Coinglass → flatwatch» тот же; run зовёт контроллер, потом build_pages(data);
   render_report по-прежнему False при сбое.
10. render_coin: _fast_events (как есть, с get_klines), _journal, _history, _book, _bubble_oi, _pulse_series, _liq_history,
    стыки (lab_pick_top), фонды, запись verdict_log/verdicts → analytics_coin; render_coin получает готовый payload.
11. render_scheme/render_podium: чтение REGIME_GATE.md, whales/schedule/btc_pulse/oi_types/near_move, скан output/flow → контроллер.
12. render_intro: функции данных, keep_first, «доска давит» → screener/analytics_intro.py; запись stars.json → bot/stars_new.write_stars();
    WEEK_GROUP → константа (бот перестаёт читать sys.modules["render_intro"]).
13. render_accuracy: build_data, _part1..3, _bg_at, SESSIONS → screener/analytics_accuracy.py.
14. render_book: цикл с fast_state → bot/fast_bx.py (_bx_book, _bx_real, _goal); book_data и счёт → контроллер. Высокий риск:
    book.html из «нельзя сломать», после шага bot_test.sh.

## Меняют результат — только по «да» владельца, по одному
15. random.shuffle лидеров → детерминированный порядок (_shuffle_key).
16. Одна доминация BTC на страницу (сейчас два запроса: render_dashboard:372 и render_orbit:338).
17. JS → Python: tradeGroupOf (4 копии: podium:1761, coin:3113, scheme:1103, brief:867); подмена вердикта в JS render_coin:2466–2479
    (verdict_log пишет вердикт ДО подмены — журнал и экран расходятся); «деньги» render_coin:1560; recoveredPct/TIER_MOVE_PCT podium;
    stageOf/GROW/MOVING scheme+brief; FUEL_SANE cardscene; moveState coin; rate orbit; сессии в JS.
18. Объединение копий (меняет числа): сессии (9 копий) → core_time; «первые/3 подряд» (7 определений) → screener/analytics_queue.py;
    пузыри/вортекс/клингер (4–5 реализаций) → одна функция; подписи порогов ≠ сами пороги (RR_MIN "2" vs 1.8; SURGE "≥4×" vs 3.0;
    IMP "≥2.2×" vs 3.0); лидер FLOW в analytics_leaders:1084 мимо analytics_flow.flow_leader; render_flow_report._background мимо flow_config.
19. Не трогать без владельца: BOT_TZ UTC+3 в render_book:113; режим рынка только на сводке; чтение всего queue_log (1.3 ГБ) в render_accuracy.

## coin.html по блокам (разбор 01.12) — где считается сейчас
Python в render_coin: source_stamps, _fast_events (+сеть get_klines), _history (cq_v2, стоит с 16.11), _pulse_series, _liq_history,
_bubble_oi, _journal, _book, стыки (bot/lab_pick_top), фонды; запись verdict_log/verdicts. Python в analytics_stars/action: вердикт s.act,
уровни/стоп, rallies, oiState, liqFuel.
JS в шаблоне (переносить шагами 17–18, с «да»): подмена вердикта (держать/снять часть/хедж) и списки за/против (:1597–1720, :2466–2479);
patterns() плечо/поглощение/шорты-топливо/объём (:1510–1540); «деньги», набор/раздача (:1556–1571); стакан (:1580); trendBase (:1441);
clockState/vessel (:1873); подхват стыка по сессиям и sessOf (:2684–2770, 4-я реализация подхвата); moveState (:2138); горячий разлок
(:1785); свежесть badge (:1487); grpOf (:3113).
Карточка знает только монеты из leaders.json (STARS); звёзды intro — из stars_new. Проверено на живых файлах 01.12: все 9 звёзд есть
в leaders.json (293 монеты) — сейчас пустых карточек нет, но пересечение кодом не гарантировано.

## Найдено (для владельца)
- Цепочка «FLOW → лидеры → очередь» в коде порвана: near_move не берёт FLOW и leaders.json; очередь живёт на лидерах по пампу
  (pump_leaders.json) и на cq_v2/<монета>.json, которые не обновляются с 16.11.
- render сам ходит в сеть (render_orbit, render_dashboard, render_coin) и пишет файлы, которые читает бот и Телеграм
  (stars.json — render_intro; verdicts — render_coin).
- dashboard.html на каждой сборке разный: random.shuffle без затравки, а функция детерминированного порядка не вызывается.

## Команда агентов и перекрёстная проверка (владелец 01.12: «чтобы друг друга проверяли»)
Архитекторы: architect (раскладка модулей и план), architect-data (данные: кто пишет/читает, единственные источники истины),
architect-skeptic (оппонент: перепроверяет «проверено», ищет скрытые связи и более безопасный путь). План принимается, когда
skeptic говорит «годен» или его правки внесены.
Каждый шаг: executor → параллельно tester-logic (функции старое==новое на одних входах) и page-tester (страницы побайтно +
скриншоты, coin.html первой) → параллельно три ревьюера: mvc-reviewer (слои), reviewer-behavior (AST-сравнение тел, вызовы,
побочные эффекты), reviewer-bot-safety (путь к сделкам, нужен ли bot_test.sh) → перезапуск → tester-live (процессы, логи,
свежесть, 200, скриншоты coin.html на живом сервере). Шаг принят, только если ВСЕ сказали «принят/то же/не задет».
Разногласие тестировщиков или ревьюеров — разбирает планировщик, при сомнении шаг откатывается.

## Правки оппонента (architect-skeptic, 01.12) — приняты
- Стенд: клон дерева (cp -cpR) вместо подмены записи; заморозка времени вместо маски; страницы побайтно целиком (JSON как текст,
  порядок ключей важен); сеть только из дампа KLINES_CACHE после build_pages, промах = провал; сверка лога и «файл записан в этом
  прогоне»; две сборки в одном процессе (+1 ч); PYTHONHASHSEED=0; book.html и journal.html в стенде; render_intro под своим именем.
- Шаг 9: порядок «рынок → звёзды → портфели → Coinglass → озвучка (render_voice остаётся в render) → flatwatch»; контроллер
  зовётся ВНУТРИ render_report (под `if not args.no_html`), выгрузка для стенда — до контроллера.
- Шаг 12: write_stars звать как `stars_new.write_stars()` (reload); claude/research/tick.py:77 зовёт render_intro._board_state_notes.
- Шаг 14: в bot/fast_bx забрать и `_hold`, `U` (fast_state.py:349–), иначе цикл вернётся; bot_test.sh обязателен.
- Исправлено «найдено»: output/verdicts.json никто не читает; verdict_log.jsonl — только tools/check_journal.py; stars.json — Телеграм
  и fast_state (выключен STARS_OFF). Доминация BTC — один запрос на весь процесс (RunCache), проблема не в двух запросах, а в том, что
  KLINES_CACHE в run.py не очищается: доминация с первого прогона, при сбое первого запроса — None до перезапуска (шаг 16 переформулировать).

## СЛОЙ МОДЕЛИ (architect-data, 01.12) — сведено с шагами выноса
Папка `model/` (в DIRS, плоские имена): model_binance (bars(sym, tf, n, market, closed, start/end, ttl), oi, funding_now/hist, crowd,
tickers24, prices, exchange_info, first_bar_ms, depth, taker(bars)); model_archive (intraday, intraday_syms, daily_cq, liq_stream, hist30,
hourly); model_files (pulse, leaders, pump_leaders, near_move, queue_log_tail, liq_log, oi_types, depth, schedule, whales, unlocks,
regime_gate, market_bg_last, btc_clock — каждый отдаёт (данные, mtime): свежесть в одном месте); model_ext (CoinGecko, TradingView,
Coinbase, DefiLlama). core_http остаётся транспортом в core/. Правило layout_check: get_json/urlopen/чтение cq_v2 и output — только в model/.

Общий порядок (каждый шаг — стенд + перекрёстная проверка):
M0 = шаг 1: стенд с записью/воспроизведением свечей (сейчас get_klines в стенде падает — ветка свечей карточки не проверялась).
M1 (до шага 4): создать model/ — core_binance переносом + прокладка в core, model_archive, model_files; потребители не меняются; bot_test.sh.
Шаги 2–3 (мёртвое, общий вид).
M2 вместе с 4/8/10: функция уезжает из render в analytics и сразу зовёт model.* с прежними параметрами.
M3: читатели архива в screener/jobs → model.intraday.   M4: обходы лимитера (depth_fetch, market_bg, btc_pulse) — адаптеры с теми же таймаутами.
Шаги 5–14 MVC.   M5 вместе с 18: индикаторы — по одному модулю (analytics_vortex.lines, analytics_klinger.tv/classic, analytics_bubbles).
M6 — только по «да»: кэш до закрытия свечи, одна свеча 30m на прогон, общий лимит, цена BTC в архиве, отказ от данных BingX в surge_journal.
M7 — бот последним, после каждого файла bot_test.sh.

Найдено (данные):
- ПОЙМАНО ВЖИВУЮ: KLINES_CACHE (core/core_binance.py:23) в run.py --loop не очищается между прогонами → у BTC в binance_fetch.json последний
  бар отстаёт (16:00 при 16:30–17:00 у остальных); в cq_v2/intraday/btc.jsonl 01.12 05:00–13:30 подряд missing fut_bar. Под угрозой ряды
  карточки для монет вне кандидатов и доминация/контекст BTC. Исправление меняет числа → решение владельца.
- Свеча 30m берётся ~12 путями; 4h — три разных ряда (фьючерс, сумма архива, спот); закрытость свечи — 5 разных правил.
- Клингер — две разные формулы под одним именем (TV-упрощённый в render_coin/lab_junctions/analytics_bottom и классический в analytics_klinger).
- «Пузыри» — три разных понятия; в bot/bubbles.py белый = покупки, вопреки слову владельца 15.10 (белый = продажи).
- Стакан: depth_fetch пробует несуществующие функции core_binance и всегда идёт своим urlopen мимо лимитера.
- Застывшие: cq_v2/*.json 16.11 (CQ токен мёртв), hourly/ 28.09 (btc ≈ 02.09; из них schedule.json), hist30 02.10, whales 29.09,
  unlocks 25.09, REGIME_GATE.md 30.08.
- bot/surge_journal.py:237,:294 берёт свечи и цену BingX — против правила «данные BingX не смотреть».
