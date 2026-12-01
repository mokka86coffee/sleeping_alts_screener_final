"""Сводка прогона в Телеграм — брат send_brief_email, доставка другая.

Текст НЕ собирается заново: берутся те же load_report_data и
build_letter из send_brief_email (один источник правды — собранный
brief.html), меняется только транспорт: Telegram Bot API sendMessage.

Настройка один раз:
  1. В Телеграме написать @BotFather команду /newbot, назвать бота —
     он выдаст токен вида 123456:ABC-DEF...
  2. Написать СВОЕМУ новому боту любое сообщение (иначе он не может
     писать первым).
  3. Узнать свой chat_id: написать @userinfobot, он ответит числом.
  4. Вписать токен и chat_id в output/telegram_config.json (шаблон
     создастся при первом запуске; файл в output — в паблик не
     попадает, как и почтовый конфиг).

Проверка:  .venv/bin/python core/send_brief_telegram.py --dry   (печать без отправки)
Живьём:    .venv/bin/python core/send_brief_telegram.py
Любой файл: .venv/bin/python core/send_brief_telegram.py --file output/bubble_report.txt
            (так удобно слать сводку пузырь-бота)

В прогоне зовётся из run.py после письма; сбой Телеграма прогон не
роняет — как и у почты.
"""
# Слой: вид — сводка прогона в Телеграм (смешано: служебное — отправка в Телеграм)

from __future__ import annotations

import json
import sys
import time
import urllib.request
from datetime import datetime
from core_time import msg_now
from pathlib import Path

import project_paths

try:
    from core_config import BASE_DIR
    from core_http import log
except ImportError:
    BASE_DIR = project_paths.ROOT
    def log(msg: str) -> None:
        print(msg)

CONFIG_PATH = BASE_DIR / "config" / "telegram_config.json"

CONFIG_TEMPLATE = {
    "bot_token": "",
    "chat_id": "",
    "enabled": True,
    "_note": ("Токен — от @BotFather (/newbot). chat_id — спросить у "
              "@userinfobot. Своему боту сначала написать любое "
              "сообщение, иначе Телеграм не даст ему писать вам. "
              "enabled: false выключает отправку без удаления файла."),
}

# Телеграм режет сообщения длиннее 4096 символов — режем сами по
# границам строк с запасом.
CHUNK_LIMIT = 3900


def load_config() -> dict | None:
    if not CONFIG_PATH.exists():
        CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        CONFIG_PATH.write_text(
            json.dumps(CONFIG_TEMPLATE, ensure_ascii=False, indent=2),
            encoding="utf-8")
        log(f"  телеграм: создан шаблон {CONFIG_PATH.name} — "
            f"впишите bot_token и chat_id")
        return None
    try:
        cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        log(f"  телеграм: конфиг не читается ({e}) — пропуск")
        return None
    if not cfg.get("enabled", True):
        log("  телеграм: enabled=false в конфиге — пропуск")
        return None
    if not (cfg.get("bot_token") and cfg.get("chat_id")):
        log("  телеграм: bot_token/chat_id не заполнены — пропуск")
        return None
    return cfg


def split_chunks(text: str, limit: int = CHUNK_LIMIT) -> list[str]:
    """Режет длинный текст на сообщения по границам строк."""
    if len(text) <= limit:
        return [text]
    chunks: list[str] = []
    buf: list[str] = []
    size = 0
    for line in text.splitlines():
        add = len(line) + 1
        if size + add > limit and buf:
            chunks.append("\n".join(buf))
            buf, size = [], 0
        # сверхдлинная одиночная строка — режется жёстко
        while len(line) > limit:
            chunks.append(line[:limit])
            line = line[limit:]
            add = len(line) + 1
        buf.append(line)
        size += add
    if buf:
        chunks.append("\n".join(buf))
    return chunks


SUBS = BASE_DIR / "config" / "telegram_subscribers.json"


def poll_subscribers(cfg: dict) -> dict:
    """ПОДПИСКА ПО /start (27.09 владелец: «на любой телефон — просто старт нажал и читаешь, если рабочий аккаунт поменяют — ничего не
    мудрить»). Опрос getUpdates не чаще раза в 60 с, под замком (шлют несколько процессов): /start — чат в подписчики и ответ,
    /stop — вон. Файл config/telegram_subscribers.json: {"offset", "t", "chats": {id: {"name", "at"}}}."""
    import fcntl
    try:
        subs = json.loads(SUBS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        subs = {"offset": 0, "t": 0, "chats": {}}
    if time.time() - float(subs.get("t") or 0) < 60:
        return subs
    try:
        with open(SUBS.with_suffix(".lock"), "w") as lk:
            fcntl.flock(lk, fcntl.LOCK_EX)
            try:
                subs = json.loads(SUBS.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                subs = {"offset": 0, "t": 0, "chats": {}}
            if time.time() - float(subs.get("t") or 0) < 60:
                return subs
            base = f"https://api.telegram.org/bot{cfg['bot_token']}"
            url = f"{base}/getUpdates?timeout=0&offset={int(subs.get('offset') or 0)}"
            with urllib.request.urlopen(url, timeout=15) as r:
                ups = json.loads(r.read().decode("utf-8")).get("result") or []
            for u in ups:
                subs["offset"] = int(u["update_id"]) + 1
                m = u.get("message") or {}
                cid, txt = (m.get("chat") or {}).get("id"), str(m.get("text") or "").strip().lower()
                if not cid:
                    continue
                name = " ".join(x for x in ((m.get("from") or {}).get("first_name"), (m.get("from") or {}).get("username")) if x)
                reply = None
                if txt.startswith("/start"):
                    subs.setdefault("chats", {})[str(cid)] = {"name": name, "at": int(time.time())}
                    reply = "Подписка есть: сюда будут приходить все сообщения бота. /stop — отписаться."
                    log(f"  телеграм: подписчик {name} ({cid})")
                elif txt.startswith("/stop"):
                    subs.setdefault("chats", {}).pop(str(cid), None)
                    reply = "Отписано. /start — подписаться снова."
                if reply:
                    try:
                        urllib.request.urlopen(urllib.request.Request(f"{base}/sendMessage", data=json.dumps(
                            {"chat_id": cid, "text": reply}).encode(), headers={"Content-Type": "application/json"}), timeout=15).close()
                    except Exception:  # noqa: BLE001
                        pass
            subs["t"] = int(time.time())
            tmp = SUBS.with_suffix(".tmp")
            tmp.write_text(json.dumps(subs, ensure_ascii=False), encoding="utf-8")
            tmp.replace(SUBS)
    except Exception as e:  # noqa: BLE001
        log(f"  телеграм: подписчики не обновлены ({type(e).__name__}: {e})")
    return subs


def chat_ids(cfg: dict) -> list:
    """основной чат + chat_ids_read из конфига + все, кто нажал /start в боте"""
    subs = poll_subscribers(cfg)
    out = [cfg["chat_id"]]
    for c in list(cfg.get("chat_ids_read") or []) + list((subs.get("chats") or {}).keys()):
        if c and str(c) != str(cfg["chat_id"]) and str(c) not in map(str, out):
            out.append(c)
    return out


def send_telegram(text: str, cfg: dict) -> bool:
    """Шлёт текст (кусками при необходимости) в основной чат и в чаты для чтения. True — в основной всё ушло."""
    ok = _send_to(text, cfg, cfg["chat_id"])
    for c in chat_ids(cfg)[1:]:
        _send_to(text, cfg, c)
    return ok


def _send_to(text: str, cfg: dict, chat) -> bool:
    url = (f"https://api.telegram.org/bot{cfg['bot_token']}"
           f"/sendMessage")
    ok = True
    for i, chunk in enumerate(split_chunks(text)):
        payload = json.dumps({
            "chat_id": chat,
            "text": chunk,
            "disable_web_page_preview": True,
        }).encode("utf-8")
        req = urllib.request.Request(
            url, data=payload,
            headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            if not body.get("ok"):
                log(f"  телеграм: API ответил ошибкой: "
                    f"{body.get('description')}")
                ok = False
        except Exception as e:
            log(f"  телеграм: отправка не прошла "
                f"({type(e).__name__}: {e})")
            ok = False
        if i:
            time.sleep(0.3)
    return ok


def main(dry: bool = False, file_path: str | None = None) -> int:
    if file_path:
        try:
            text = Path(file_path).read_text(encoding="utf-8")
        except OSError as e:
            log(f"  телеграм: файл не читается ({e})")
            return 1
        subject = Path(file_path).name
    else:
        # КОРОТКОЕ СООБЩЕНИЕ ПРОГОНА (19.09, владелец: «убираем вообще всё, оставляем биткоин и информацию по звёздам —
        # только скоро и могут — и по своим монетам только цену и стыки»). Очередь, «у цели», «откатились», «конец
        # тренда» и прочие списки в телеграм больше не идут — они на страницах. Оповещения об ошибках — отдельно, как были.
        # 24.09, владелец: «убери все сообщения из телеграм — только снятие плит и звёзды, которые появляются
        # в „скоро“». Сводка прогона больше не шлётся: только новые «скоро», и только в тот прогон, когда появились.
        # Снятие плит идёт отдельной тревогой из run.py, ошибки — тоже там, они не трогаются.
        subject, text = _new_soon()
        if not text:
            log("  телеграм: новых звёзд в «скоро» нет — сообщения нет")
            return 0

    if dry:
        print(f"── {subject} ──\n{text}")
        n = len(split_chunks(text))
        print(f"\n[dry] сообщений ушло бы: {n}")
        return 0

    cfg = load_config()
    if cfg is None:
        return 0          # причина уже в логе (load_config)
    n = len(split_chunks(text))
    ok = send_telegram(text, cfg)
    log(f"  телеграм: {'ушло' if ok else 'НЕ ушло'} · кусков {n} · {len(text)} симв.")
    return 0 if ok else 1


def _pick_lines(sym_usdt: str) -> list[str]:
    """стыки за сутки словами и «что делать» — те же, что на карточке (lab_pick_top)"""
    try:
        from lab_pick_top import events, load, word, action
        ev = events(load(sym_usdt.replace("USDT", "")))[-4:]
    except Exception:  # noqa: BLE001
        return []
    if not ev:
        return []
    row = " · ".join(f"{e['sess']} {word(e['kind'])}" + (f" ×{e['dnorm']:.1f} нормы" if e["kind"] == "раздача" else "")
                     + (f" ({e['streak']}-я за сутки)" if e["kind"] == "раздача" and e["streak"] > 1 else "") for e in ev)
    last = ev[-1]
    act = action(last["kind"], float(last.get("run") or 0), int(last.get("streak") or 0))
    return ["  стыки: " + row] + (["  что делать: " + act] if act else [])


def _short_brief() -> tuple[str, str]:
    """заголовок и текст: биткоин · звёзды «скоро» и «могут» · свои монеты — цена и стыки"""
    now = msg_now()                                                # 06.10: пояс владельца, не машины
    subject = f"Скринер · {now:%d.%m %H:%M}"
    lines: list[str] = []
    # биткоин — как был, первой строкой
    try:
        _p = json.loads((BASE_DIR / "output" / "btc_pulse.json").read_text(encoding="utf-8"))
        if _p.get("read"):
            lines += ["БИТКОИН · " + _p["read"], ""]
    except (OSError, ValueError):
        pass
    # звёзды: только «скоро» (0) и «могут» (1), подпись группами — как во всплывашке
    try:
        _st = json.loads((BASE_DIR / "output" / "stars.json").read_text(encoding="utf-8")).get("stars") or []
    except (OSError, ValueError):
        _st = []
    for g, title in ((0, "СКОРО"), (1, "МОГУТ")):
        grp = [x for x in _st if x.get("g") == g]
        if not grp:
            continue
        lines.append(f"{title} — {len(grp)}")
        for x in grp:
            parts = [p.strip() for p in str(x.get("sub") or "").split(" ‖ ") if p.strip()]
            lines.append(f"· {x.get('name')} — " + (parts[0] if parts else ""))
            for p in parts[1:]:
                if not p.endswith(": —"):
                    lines.append("  " + p)
            lines += _pick_lines(str(x.get("sym") or ""))
        lines.append("")
    # свои монеты: цена, ход от входа, стыки — без простыни
    try:
        _w = json.loads((BASE_DIR / "watch.json").read_text(encoding="utf-8")).get("coins") or []
    except (OSError, ValueError):
        _w = []
    if _w:
        lines.append("СЛЕЖУ")
        for c in _w:
            sym = (c if isinstance(c, str) else c.get("sym") or "").upper().replace("USDT", "")
            entry = None if isinstance(c, str) else c.get("entry")
            px = None
            try:
                from lab_pick_top import load as _load
                rows = _load(sym)
                px = float(rows[-1]["px"]) if rows else None
            except Exception:  # noqa: BLE001
                px = None
            head = f"· {sym} " + (f"{px:.6g}" if px else "— цены нет")
            if px and entry:
                head += f" · от входа {(px / float(entry) - 1) * 100:+.1f}%"
            lines.append(head)
            lines += _pick_lines(sym + "USDT")
    return subject, "\n".join(lines).rstrip()


def _new_soon() -> tuple[str, str]:
    """звёзды, которые впервые появились в «скоро» с прошлого прогона; память — output/tg_soon.json"""
    now = msg_now()                                                # 06.10: пояс владельца, не машины
    try:
        _st = json.loads((BASE_DIR / "output" / "stars.json").read_text(encoding="utf-8")).get("stars") or []
    except (OSError, ValueError):
        return "", ""
    cur = {str(x.get("sym")): x for x in _st if x.get("g") == 0 and x.get("sym")}
    mem = BASE_DIR / "output" / "tg_soon.json"
    try:
        _m = json.loads(mem.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        _m = {}
    prev = set(_m.get("soon") or [])
    try:                                        # 06.10 владелец: «и звезды также должны приходить с причиной» — звёзды «новые» (stars_new.py)
        from core_config import STARS_NEW_ONLY as _new_only, STARS_NEW_FUEL_H as _h
    except ImportError:
        _new_only, _h = False, 8
    sent = {k: float(v) for k, v in (_m.get("sent") or {}).items()} if _new_only else {}
    ts = time.time()
    if _new_only:                               # та же звезда повторно — не чаще раза за окно признака: признак у границы мигает от прогона к прогону
        new = [cur[k] for k in cur if k not in prev and ts - sent.get(k, 0) >= float(_h) * 3600]
        for x in new:
            sent[str(x.get("sym"))] = ts
        sent = {k: v for k, v in sent.items() if ts - v < 7 * 86400}
    else:
        new = [cur[k] for k in cur if k not in prev]
    try:
        mem.write_text(json.dumps({"at": now.isoformat(timespec="seconds"), "soon": sorted(cur), "sent": sent}, ensure_ascii=False),
                       encoding="utf-8")
    except OSError:
        pass
    if not new:
        return "", ""
    lines = ["★ НОВЫЕ" if _new_only else "★ СКОРО"]
    for x in new:
        parts = [p.strip() for p in str(x.get("sub") or "").split(" ‖ ") if p.strip()]
        if _new_only and len(lines) > 1:
            lines.append("")
        lines.append(f"{x.get('name')} — " + (parts[0] if parts else ""))
        for p in parts[1:]:
            if not p.endswith(": —"):
                lines.append("  " + p)
        if _new_only:                           # ссылки, как у сигналов бота (06.10 владелец: «коингласс только ссылка и на трэйдингвью»)
            try:
                from cg_shot import links as _links
                lines += ["  " + ln for ln in _links(str(x.get("sym"))).split("\n")]
            except Exception:  # noqa: BLE001
                pass
    return f"{'Новые' if _new_only else 'Скоро'} · {now:%d.%m %H:%M}", "\n".join(lines)


def send_after_run() -> None:
    """Вызов из run.py: сбой Телеграма прогон не роняет."""
    try:
        main()
    except Exception as e:
        log(f"  телеграм: {type(e).__name__}: {e} — прогон продолжается")


if __name__ == "__main__":
    dry = "--dry" in sys.argv
    fp = None
    if "--file" in sys.argv:
        i = sys.argv.index("--file")
        fp = sys.argv[i + 1] if i + 1 < len(sys.argv) else None
        if not fp:
            print("после --file нужен путь к файлу")
            sys.exit(2)
    sys.exit(main(dry=dry, file_path=fp))
