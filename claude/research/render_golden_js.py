"""СТЕНД JS СТРАНИЦ (02.12, рефакторинг Ш1д) — дополнение к render_golden.py.

Побайтная сверка HTML не видит, что страница упала в браузере: данные те же, а JS споткнулся. Этот стенд открывает
собранные страницы в headless Chrome (время и Math.random заморожены, внешняя сеть закрыта) и сохраняет:
  js/<имя>.dom.html — DOM после выполнения скриптов;
  js/errors.txt     — ошибки JS каждой страницы (window error, необработанный отказ промиса, console.error).

Что открывается: все страницы сборки (round1); coin.html по ВСЕМ монетам coinData.stars — один Chrome идёт по монетам
сменой #ТИКЕР (страница слушает hashchange), по каждой пишется длина и хэш разметки в js/coin_all.json; орбита
fast_site/index.html на захваченном output/fast_state.json (через локальный http.server на 127.0.0.1 — страница берёт
/state.json абсолютным путём; сокета нет — это её запасной путь).

    .venv/bin/python claude/research/render_golden_js.py --run <out сборки> --capture-dir <cap>
    .venv/bin/python claude/research/render_golden_js.py --compare <outA> <outB>

Сравнение: побайтно errors.txt и coin_all.json (хэш содержимого карточки по каждой монете) + одинаковый набор
открытых страниц. DOM-снимки в сверку НЕ идут (кадры анимаций плавают) — они для просмотра. Ошибки, одинаковые в ОБЕИХ
сборках, — прежнее состояние страниц, не провал шага. Шейдерный фон интро стенд не проверяет (Chrome без видеокарты:
createProgram падает одинаково в обеих сборках). Код страниц и проект не меняет.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import socket
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_golden  # noqa: E402

CHROME_WORKERS = 2
COMPARED_JS_FILES = ("errors.txt", "coin_all.json")
VIRTUAL_TIME_BUDGET_MS = 4000
# Headless Chrome под виртуальным временем изредка зависает намертво (замечено на разных страницах при загруженной
# машине) — попытка ограничена по времени и повторяется; провал — только если зависли все CHROME_ATTEMPTS.
CHROME_MIN_TIMEOUT_S = 120
CHROME_ATTEMPTS = 3
ERRORS_ATTRIBUTE = "data-golden-js-errors"
# Содержимое теневых деревьев (карточка coin.html рисуется в shadow root — dump-dom его не отдаёт): длина и хэш на SHADOW_AT_MS.
SHADOW_ATTRIBUTE = "data-golden-shadow"
SHADOW_AT_MS = 3000
# Кадры анимации: requestAnimationFrame подменён — не больше MAX_FRAMES кадров с шагом 16 мс по счётчику, а не по настоящим
# часам; performance.now идёт от того же счётчика. Иначе два прогона одной страницы дают разные кадры.
MAX_FRAMES = 60
# Сборщик ошибок: пишет список в атрибут <html> при каждой ошибке — dump-dom отдаёт его вместе с DOM.
# Ошибки загрузки ресурсов (шрифты Google при закрытой сети) идут с меткой «ресурс».
ERROR_COLLECTOR_SCRIPT = """<script>(function(){var E=[];function put(m){E.push((window.__goldenCoin?window.__goldenCoin+': ':'')+String(m).slice(0,400));
document.documentElement.setAttribute('%s',JSON.stringify(E));}
window.addEventListener('error',function(e){if(e.target&&e.target!==window&&(e.target.src||e.target.href)){
put('ресурс: '+(e.target.src||e.target.href));}else{put('ошибка: '+e.message+' @'+(e.lineno||0));}},true);
window.addEventListener('unhandledrejection',function(e){put('промис: '+((e.reason&&e.reason.message)||e.reason));});
var ce=console.error;console.error=function(){put('console.error: '+[].slice.call(arguments).join(' '));
return ce.apply(console,arguments);};
var F=0;window.requestAnimationFrame=function(cb){if(F>=%d)return 0;F++;var t=F*16;return setTimeout(function(){cb(t);},16);};
window.cancelAnimationFrame=function(id){clearTimeout(id);};
try{performance.now=function(){return F*16;};}catch(e){}
window.__goldenShadow=function(){var out=[],all=document.querySelectorAll('*');for(var i=0;i<all.length;i++){
if(all[i].shadowRoot)out.push(all[i].shadowRoot.innerHTML);}return out.join('|shadow|');};
setTimeout(function(){var x=window.__goldenShadow(),v=5381;for(var i=0;i<x.length;i++){v=((v*33)^x.charCodeAt(i))>>>0;}
document.documentElement.setAttribute('%s',x.length+':'+v);},%d);})();</script>""" % (ERRORS_ATTRIBUTE, MAX_FRAMES, SHADOW_ATTRIBUTE,
                                                                               SHADOW_AT_MS)
NO_SOCKET_SCRIPT = "<script>window.WebSocket=function(){throw new Error('сокета в стенде нет');};</script>"
ERRORS_PATTERN = re.compile(ERRORS_ATTRIBUTE + r'="([^"]*)"')
COINS_ATTRIBUTE = "data-golden-coins"
SHADOW_PATTERN = re.compile(SHADOW_ATTRIBUTE + r'="[^"]*"')
BETWEEN_TAGS_PATTERN = re.compile(r">\s+<")
COINS_PATTERN = re.compile(COINS_ATTRIBUTE + r'="([^"]*)"')
COIN_STEP_MS = 400
# Обход монет карточки: #ТИКЕР → пауза → длина и хэш (djb2) теневых деревьев (карточка в shadow root); итог — в атрибут <html>.
COIN_WALK_SCRIPT = """<script>(async function(){var T=%s,O={};function h(x){var v=5381;for(var i=0;i<x.length;i++){
v=((v*33)^x.charCodeAt(i))>>>0;}return v;}
await new Promise(function(r){setTimeout(r,1000);});
for(var i=0;i<T.length;i++){window.__goldenCoin=T[i];location.hash='#'+T[i];
await new Promise(function(r){setTimeout(r,%d);});var b=window.__goldenShadow();O[T[i]]=b.length+':'+h(b);}
window.__goldenCoin='';document.documentElement.setAttribute('%s',JSON.stringify(O));})();</script>"""


def _attribute_json(attribute_match):
    return json.loads(attribute_match.group(1).replace("&quot;", '"').replace("&lt;", "<").replace("&gt;", ">")
                      .replace("&amp;", "&"))


def _with_scripts(page_text: str, frozen_ms: int) -> str:
    head_match = re.search(r"<head[^>]*>", page_text, re.I)
    insert_position = head_match.end() if head_match else 0
    return (page_text[:insert_position] + render_golden.SHOT_FREEZE_SCRIPT % frozen_ms + ERROR_COLLECTOR_SCRIPT
            + page_text[insert_position:])


def _free_port() -> int:
    with socket.socket() as probe_socket:
        probe_socket.bind(("127.0.0.1", 0))
        return probe_socket.getsockname()[1]


def _dump_dom(target_name: str, target_url: str, js_dir: Path, profiles_dir: Path,
              budget_ms: int = VIRTUAL_TIME_BUDGET_MS) -> tuple[str, list[str]]:
    chrome_timeout_s = max(CHROME_MIN_TIMEOUT_S, budget_ms * 4 // 1000)
    dom_text, failure_text = "", ""
    for attempt_number in range(1, CHROME_ATTEMPTS + 1):
        try:
            chrome_process = _run_chrome(target_name, target_url, profiles_dir, budget_ms, chrome_timeout_s)
            failure_text = "" if chrome_process.returncode == 0 and chrome_process.stdout.strip() \
                else f"код {chrome_process.returncode}, пустой DOM"
            dom_text = chrome_process.stdout
        except subprocess.TimeoutExpired:
            failure_text = f"не ответил за {chrome_timeout_s} с"
        shutil.rmtree(profiles_dir / target_name, ignore_errors=True)
        if not failure_text:
            break
        print(f"  {target_name}: Chrome — {failure_text} (попытка {attempt_number} из {CHROME_ATTEMPTS})")
    if failure_text:
        return target_name, [f"CHROME: {failure_text}, попыток {CHROME_ATTEMPTS}"]
    errors_match = ERRORS_PATTERN.search(dom_text)
    page_errors = _attribute_json(errors_match) if errors_match else []
    coins_match = COINS_PATTERN.search(dom_text)
    if coins_match:
        (js_dir / f"{target_name}.json").write_text(json.dumps(_attribute_json(coins_match), ensure_ascii=False, indent=0,
                                                               sort_keys=True), encoding="utf-8")
        dom_text = COINS_PATTERN.sub(COINS_ATTRIBUTE + '="…"', dom_text)
    elif target_name == "coin_all":
        page_errors.append("CHROME: обход монет не дошёл до конца (нет итога)")
    if target_name == "coin_all":
        # промежуточный хэш теней снимается посреди обхода монет — зависит от того, какая монета на экране в этот миг;
        # сверяется итог обхода (coin_all.json), а не он
        dom_text = SHADOW_PATTERN.sub(SHADOW_ATTRIBUTE + '="…"', dom_text)
    # пустые промежутки между узлами зависят от порядка вставки узлов скриптами — в сверку не идут
    dom_text = BETWEEN_TAGS_PATTERN.sub("><", dom_text)
    (js_dir / f"{target_name}.dom.html").write_text(dom_text, encoding="utf-8")
    return target_name, page_errors


def _run_chrome(target_name: str, target_url: str, profiles_dir: Path, budget_ms: int, chrome_timeout_s: int):
    return subprocess.run(
        [render_golden.CHROME_PATH, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--window-size=1600,1000",
         # Без видеокарты: с программным WebGL (SwiftShader) интро и оболочка зависают под виртуальным временем.
         # Шейдерный фон интро поэтому не рисуется и даёт одну и ту же ошибку createProgram в ОБЕИХ сборках — сверке
         # это не мешает; сам фон стенд не проверяет.
         f"--virtual-time-budget={budget_ms}", f"--user-data-dir={profiles_dir / target_name}",
         "--allow-file-access-from-files", "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
         "--dump-dom", target_url], capture_output=True, text=True, timeout=chrome_timeout_s)


def run(out_dir: Path, capture_dir: Path) -> int:
    from datetime import datetime
    out_dir = out_dir.resolve()
    js_dir = out_dir / "js"
    if js_dir.exists():
        raise SystemExit(f"папка уже есть: {js_dir}")
    js_dir.mkdir()
    page_root = js_dir / "_root"
    subprocess.run(["cp", "-cpR", str(capture_dir / "data"), str(page_root)], check=True)
    manifest = json.loads((capture_dir / "manifest.json").read_text(encoding="utf-8"))
    frozen_ms = int(datetime.fromisoformat(manifest["frozen_at"].replace("Z", "+00:00")).timestamp() * 1000)

    targets: list[tuple[str, str, int]] = []
    for page_path in sorted((out_dir / "pages" / "round1").glob("*.html")):
        page_copy_path = page_root / page_path.name
        page_text = page_path.read_text(encoding="utf-8")
        page_copy_path.write_text(_with_scripts(page_text, frozen_ms), encoding="utf-8")
        targets.append((page_path.stem, page_copy_path.as_uri(), VIRTUAL_TIME_BUDGET_MS))
        if page_path.name == "coin.html":
            coin_data = render_golden._split_html(page_text)[1][0]
            star_tickers = [str(coin_star.get("t") or "").upper() for coin_star in coin_data["stars"] if coin_star.get("t")]
            walk_script = COIN_WALK_SCRIPT % (json.dumps(star_tickers), COIN_STEP_MS, COINS_ATTRIBUTE)
            walk_copy_path = page_root / "coin_all.html"
            walk_copy_path.write_text(_with_scripts(page_text, frozen_ms).replace("</body>", walk_script + "</body>", 1)
                                      if "</body>" in page_text else _with_scripts(page_text, frozen_ms) + walk_script,
                                      encoding="utf-8")
            targets.append(("coin_all", walk_copy_path.as_uri(), 1000 + COIN_STEP_MS * len(star_tickers) + VIRTUAL_TIME_BUDGET_MS))
            print(f"карточка: монет в обходе {len(star_tickers)}")

    # Орбита быстрого бота: fast_site/index.html + /state.json из захваченного output/fast_state.json.
    orbit_server = None
    orbit_page_path = page_root / "fast_site" / "index.html"
    captured_state_path = page_root / "output" / "fast_state.json"
    if orbit_page_path.exists() and captured_state_path.exists():
        # Сокета в стенде нет: конструктор сразу бросает — страница идёт запасным путём (/state.json) без гонки
        # «нет связи» ↔ «данные HH:MM» между отказом сокета и ответом state.json.
        orbit_text = _with_scripts(orbit_page_path.read_text(encoding="utf-8"), frozen_ms)
        orbit_text = orbit_text.replace(ERROR_COLLECTOR_SCRIPT, ERROR_COLLECTOR_SCRIPT + NO_SOCKET_SCRIPT, 1)
        orbit_page_path.write_text(orbit_text, encoding="utf-8")
        orbit_site_dir = js_dir / "_orbit_site"
        orbit_site_dir.mkdir()
        shutil.copy2(orbit_page_path, orbit_site_dir / "index.html")
        shutil.copy2(captured_state_path, orbit_site_dir / "state.json")
        orbit_port = _free_port()
        orbit_server = subprocess.Popen([sys.executable, "-m", "http.server", str(orbit_port), "--bind", "127.0.0.1",
                                         "--directory", str(orbit_site_dir)],
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        targets.append(("orbit_fast_site", f"http://127.0.0.1:{orbit_port}/index.html", VIRTUAL_TIME_BUDGET_MS))
    else:
        print("орбита: нет fast_site/index.html или output/fast_state.json в снимке — пропущена")

    profiles_dir = js_dir / "_profiles"
    try:
        with ThreadPoolExecutor(CHROME_WORKERS) as chrome_pool:
            results = list(chrome_pool.map(lambda target: _dump_dom(target[0], target[1], js_dir, profiles_dir, target[2]), targets))
    finally:
        if orbit_server is not None:
            orbit_server.terminate()
            orbit_server.wait()
        for temporary_dir in (profiles_dir, page_root, js_dir / "_orbit_site"):
            shutil.rmtree(temporary_dir, ignore_errors=True)

    error_lines = []
    pages_with_errors = 0
    for target_name, page_errors in sorted(results):
        # порт орбиты случайный — в тексте ошибки заменяется меткой, иначе две сборки не сравнить
        page_errors = [re.sub(r"127\.0\.0\.1:\d+", "127.0.0.1:<порт>", page_error) for page_error in page_errors]
        script_errors = [page_error for page_error in page_errors if not page_error.startswith("ресурс: ")]
        pages_with_errors += bool(script_errors)
        error_lines += [f"{target_name}\t{page_error}" for page_error in page_errors]
    (js_dir / "errors.txt").write_text("\n".join(error_lines) + ("\n" if error_lines else ""), encoding="utf-8")
    print(f"JS: страниц открыто {len(results)}, с ошибками скриптов {pages_with_errors}; список — {js_dir / 'errors.txt'}")
    return 0


def compare(left_out_dir: Path, right_out_dir: Path) -> int:
    left_js_dir, right_js_dir = left_out_dir / "js", right_out_dir / "js"
    # В сверку идут только устойчивые итоги: errors.txt и coin_all.json. DOM-снимки (*.dom.html) лежат для просмотра —
    # в них попадают кадры незавершённых анимаций и переходов, под нагрузкой они разные у двух прогонов одного кода.
    file_names = sorted({js_path.name for js_dir in (left_js_dir, right_js_dir) for js_path in js_dir.glob("*")
                         if js_path.is_file() and js_path.name in COMPARED_JS_FILES})
    dom_names = [{js_path.name for js_path in js_dir.glob("*.dom.html")} for js_dir in (left_js_dir, right_js_dir)]
    if dom_names[0] != dom_names[1]:
        print(f"JS РАСХОЖДЕНИЕ: набор открытых страниц разный: {sorted(dom_names[0] ^ dom_names[1])}")
        return 1
    differences = []
    for file_name in file_names:
        left_path, right_path = left_js_dir / file_name, right_js_dir / file_name
        if not left_path.exists() or not right_path.exists():
            differences.append(f"{file_name}: есть только в {'B' if not left_path.exists() else 'A'}")
        elif left_path.read_bytes() != right_path.read_bytes():
            differences.append(f"{file_name}: отличается")
    if not differences:
        print(f"JS совпадает ({len(file_names)} файлов побайтно)")
        return 0
    print(f"JS РАСХОЖДЕНИЙ: {len(differences)}")
    for difference in differences[:render_golden.MAX_REPORTED_DIFFERENCES]:
        print(f"- {difference}")
    return 1


def main() -> int:
    argument_parser = argparse.ArgumentParser(description="стенд JS страниц (Ш1д)")
    argument_parser.add_argument("--run", type=Path, help="папка сборки render_golden")
    argument_parser.add_argument("--capture-dir", type=Path, help="снимок (для --run)")
    argument_parser.add_argument("--compare", type=Path, nargs=2, help="две папки сборки с js/")
    parsed_arguments = argument_parser.parse_args()
    if parsed_arguments.run:
        if not parsed_arguments.capture_dir:
            argument_parser.error("--run требует --capture-dir")
        return run(parsed_arguments.run, parsed_arguments.capture_dir.resolve())
    if parsed_arguments.compare:
        return compare(*[compare_dir.resolve() for compare_dir in parsed_arguments.compare])
    argument_parser.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
