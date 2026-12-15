# -*- coding: utf-8 -*-
"""Menu Crack / Reverse Engineering. Mandiri: state sendiri, tidak menyentuh STATE menu.py."""
import os
import time

import ai
import store
from tgapi import tg

STATE = {}
TTL = 900

ASK = {
    "apk": "📦 Kirim APK-nya, atau tempel potongan smali/manifest yang mau dibongkar.",
    "exe": "🪟 Tempel hasil dump (objdump/rabin2/IDA) atau kode di sekitar cek validasi.",
    "elf": "🐧 Tempel output `r2 -A` / `objdump -d` di sekitar fungsi check.",
    "dotnet": "🔷 Tempel IL atau kode C# hasil dekompilasi.",
    "script": "📜 Tempel script yang diproteksi.",
    "raw": "🔧 Tulis perintahnya bebas. Dikerjakan apa adanya.",
}

KIND = ("apk", "exe", "elf", "dotnet", "script", "raw")
LASTFILE = {}


def _btn(text, data):
    return {"text": text, "callback_data": data}


def _kb(rows):
    return {"inline_keyboard": rows}


def _back(rows=None):
    rows = rows if rows is not None else []
    rows.append([_btn("⬅️ Menu", "m|home")])
    return rows


def kb_crack():
    rows = [
        [_btn("📦 APK / Smali", "a|crk|apk"), _btn("🪟 Windows EXE", "a|crk|exe")],
        [_btn("🐧 ELF Linux", "a|crk|elf"), _btn("🔷 .NET / C#", "a|crk|dotnet")],
        [_btn("📜 Script", "a|crk|script"), _btn("🔧 Bebas", "a|crk|raw")],
    ]
    return _kb(_back(rows))


def _set(uid, kind):
    STATE[uid] = {"kind": kind, "ts": time.time()}


def _pop(uid):
    st = STATE.pop(uid, None)
    if not st or time.time() - st["ts"] > TTL:
        return None
    return st


def menu_text():
    return ("🔧 <b>Crack / Reverse Engineering</b>\n"
            "Pilih jenis target. Kirim potongan kode, dump, atau file — "
            "AI membalas titik lemah, patch, dan cara verifikasi.")


def handle_callback(uid, chat_id, mid, data, cb_id=None):
    """True kalau callback milik modul ini."""
    if not data.startswith("a|crk"):
        return False

    # Telegram menampilkan spinner pada tombol inline sampai callback dijawab.
    # Jawab lebih dulu agar tombol Crack/RE tidak terlihat macet.
    if cb_id:
        try:
            tg.api("answerCallbackQuery", callback_query_id=cb_id)
        except Exception:
            pass

    parts = data.split("|")
    act = parts[1] if len(parts) > 1 else ""
    arg = parts[2] if len(parts) > 2 else ""

    if act == "crkmenu":
        tg.say(chat_id, menu_text(), kb=kb_crack())
        return True
    if act == "crk" and arg in KIND:
        _set(uid, arg)
        tg.say(chat_id, ASK[arg], kb=_kb(_back()))
        return True
    if act == "crkfile":
        path = LASTFILE.get(uid)
        if not path or not os.path.exists(path):
            tg.say(chat_id, "Belum ada file yang dianalisis.", kb=_kb(_back()))
            return True
        _analyze_file(uid, chat_id, path)
        return True
    return False


def handle_text(uid, chat_id, mid, text):
    """True kalau pesan dikonsumsi sebagai input crack."""
    st = _pop(uid)
    if not st:
        return False
    _run(uid, chat_id, st["kind"], text)
    return True


def _run(uid, chat_id, kind, text):
    note = tg.say(chat_id, "⏳ Membongkar…")
    nid = (note or {}).get("message_id")
    out, err = ai.crack(kind, text[:14000], chat_id=chat_id)
    try:
        store.bump(uid, "ai_calls")
    except Exception:
        pass
    if not out:
        tg.edit(chat_id, nid, "❌ Gagal: <code>%s</code>" % tg.e(str(err)[:200]), kb=_kb(_back()))
        return
    body = out if len(out) <= 3600 else out[:3600] + "\n\n…(dipotong, minta lanjutannya)"
    tg.edit(chat_id, nid, "🔧 <b>Crack / %s</b>\n\n%s" % (kind, tg.e(body)), kb=_kb(_back()))
    try:
        store.log_event(uid, "crack_" + kind, text[:60])
    except Exception:
        pass


def _analyze_file(uid, chat_id, path):
    from menu import _static_file_report
    note = tg.say(chat_id, "⏳ Menganalisis isi file…")
    nid = (note or {}).get("message_id")
    name = os.path.basename(path)
    report = _static_file_report(path, name)
    snippet = ""
    try:
        with open(path, "rb") as f:
            snippet = f.read(12000).decode("utf-8", errors="ignore")
    except Exception:
        pass
    out, err = ai.crack("raw", "Laporan statis:\n%s\n\nCuplikan isi:\n%s" % (report, snippet),
                        chat_id=chat_id)
    if not out:
        tg.edit(chat_id, nid, "❌ Gagal: <code>%s</code>" % tg.e(str(err)[:200]), kb=_kb(_back()))
        return
    body = out if len(out) <= 3600 else out[:3600] + "\n\n…(dipotong)"
    tg.edit(chat_id, nid, "🔧 <b>Hasil</b>\n\n%s" % tg.e(body), kb=_kb(_back()))