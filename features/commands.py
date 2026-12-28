"""
commands.py — handler perintah tambahan + delegasi /start & /menu ke menu.py asli.
"""
import os
import glob
import sqlite3
import urllib.parse

from features.tgapi import tg
from features import extras
from features import deepseek as ds
from features import re as re_tool

COMMANDS = (
    "start", "menu", "imagine", "code", "translate", "summarize",
    "analyze", "search", "profile", "leaderboard", "help",
)

MENU_TEXT = (
    "📋 <b>MENU ECLIPSE</b>\n\n"
    "• /start — memulai\n"
    "• /menu — semua perintah\n"
    "• /imagine &lt;prompt&gt; — buat gambar\n"
    "• /code &lt;tugas&gt; — bantu coding\n"
    "• /translate &lt;teks&gt; — terjemah\n"
    "• /summarize &lt;teks&gt; — ringkas\n"
    "• /analyze &lt;file/teks&gt; — analisis file\n"
    "• /search &lt;query&gt; — cari info\n"
    "• /profile — profilmu\n"
    "• /leaderboard — peringkat\n"
    "• /help — bantuan\n\n"
    "<b>Tool bebas:</b>\n"
    "• <code>bikin website landingpage</code>\n"
    "• <code>cheat free fire</code>\n"
    "• <code>crack /path/file</code>\n"
    "• <code>re disasm /bin/ls</code>\n\n"
    "<b>Media:</b> kirim link video atau <code>/mp3 &lt;link&gt;</code>"
)


def _menu_keyboard():
    return {
        "inline_keyboard": [
            [{"text": "👤 Profile", "callback_data": "c:profile"},
             {"text": "🏆 Leaderboard", "callback_data": "c:leaderboard"}],
            [{"text": "🖼 Imagine", "callback_data": "c:imagine"},
             {"text": "💻 Code", "callback_data": "c:code"}],
            [{"text": "🌐 Translate", "callback_data": "c:translate"},
             {"text": "📝 Summarize", "callback_data": "c:summarize"}],
            [{"text": "🔍 Search", "callback_data": "c:search"},
             {"text": "🧪 Analyze", "callback_data": "c:analyze"}],
            [{"text": "❓ Help", "callback_data": "c:help"}],
        ]
    }


def _show_original_menu(uid, chat_id, mid, text) -> bool:
    """lempar /start & /menu ke menu.py asli; coba banyak nama fungsi."""
    errors = []
    try:
        import menu as _menu
        candidates = [
            ("handle_command", (uid, chat_id, mid, text)),
            ("handle_text", (uid, chat_id, mid, text)),
            ("show_main_menu", (uid, chat_id, mid)),
            ("start_menu", (uid, chat_id, mid)),
            ("main_menu", (uid, chat_id, mid)),
            ("handle_menu", (uid, chat_id, mid, text)),
            ("menu", (uid, chat_id, mid)),
        ]
        for fn_name, args in candidates:
            fn = getattr(_menu, fn_name, None)
            if callable(fn):
                try:
                    res = fn(*args)
                    if res is not False:
                        return True
                except Exception as e:
                    errors.append(f"{fn_name}: {e}")
    except Exception as e:
        errors.append(f"import menu: {e}")

    if errors:
        print("[commands] menu asli gagal:", " | ".join(errors), flush=True)

    # fallback menu sederhana; JANGAN biarkan jatuh ke AI
    tg.send(chat_id, MENU_TEXT, kb=_menu_keyboard(), reply_to=mid)
    return True


def _find_db():
    for p in ("data/bot.db", "bot.db", "store.db", "database.db", "data/store.db"):
        if os.path.isfile(p):
            return p
    hits = glob.glob("**/*.db", recursive=True)
    return hits[0] if hits else None


def _get_user_info(uid):
    db = _find_db()
    if not db:
        return {}
    try:
        con = sqlite3.connect(db, timeout=3)
        con.row_factory = sqlite3.Row
        cur = con.cursor()
        cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = [r[0] for r in cur.fetchall()]
        for t in ("users", "user", "profiles"):
            if t in tables:
                cur.execute(f"SELECT * FROM {t} LIMIT 1")
                cols = [d[0] for d in cur.description]
                id_col = next((c for c in cols if c in ("uid", "user_id", "id", "telegram_id")), None)
                if id_col:
                    cur.execute(f"SELECT * FROM {t} WHERE {id_col}=? LIMIT 1", (uid,))
                    row = cur.fetchone()
                    if row:
                        d = dict(row)
                        con.close()
                        return d
        con.close()
    except Exception:
        pass
    return {}


def _get_leaderboard(limit=10):
    db = _find_db()
    if not db:
        return []
    try:
        con = sqlite3.connect(db, timeout=3)
        con.row_factory = sqlite3.Row
        cur = con.cursor()
        cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = [r[0] for r in cur.fetchall()]
        for t in ("users", "user", "profiles", "activity"):
            if t in tables:
                cur.execute(f"PRAGMA table_info({t})")
                cols = [r[1] for r in cur.fetchall()]
                sort_col = next(
                    (c for c in ("downloads", "count", "score", "credits", "messages", "total")
                     if c in cols), None)
                name_col = next(
                    (c for c in ("username", "first_name", "name", "uid", "user_id", "id")
                     if c in cols), None)
                if name_col:
                    q = f"SELECT {name_col} AS who" + (f", {sort_col} AS val" if sort_col else "") + f" FROM {t}"
                    if sort_col:
                        q += f" ORDER BY {sort_col} DESC"
                    q += f" LIMIT {limit}"
                    cur.execute(q)
                    rows = [dict(r) for r in cur.fetchall()]
                    con.close()
                    return rows
        con.close()
    except Exception:
        pass
    return []


def _send_image(chat_id, prompt, reply_to=None):
    if not prompt.strip():
        tg.send(chat_id, "format: `/imagine <prompt>`\ncontoh: `/imagine kucing astronot 3d`",
                reply_to=reply_to)
        return
    q = urllib.parse.quote(prompt.strip())
    url = f"https://image.pollinations.ai/prompt/{q}?width=1024&height=1024&nologo=true"
    caption = f"🖼 <b>{prompt.strip()[:200]}</b>"
    if tg.session and tg.base:
        try:
            data = {"chat_id": chat_id, "photo": url, "caption": caption, "parse_mode": "HTML"}
            if reply_to:
                data["reply_to_message_id"] = reply_to
            tg.session.post(f"{tg.base}/sendPhoto", data=data, timeout=120)
            return
        except Exception as e:
            tg.send(chat_id, f"gagal kirim gambar: {e}", reply_to=reply_to)
            return
    tg.send(chat_id, url, reply_to=reply_to)


def _ai_or_msg(uid, chat_id, mid, prompt):
    ans = ds.ask(prompt, uid=uid)
    tg.send(chat_id, ans or "gagal memproses.", reply_to=mid)


def parse_command(text: str):
    t = (text or "").strip()
    if not t or t[0] not in ("/", "."):
        return None, None
    parts = t[1:].split(maxsplit=1)
    if not parts:
        return None, None
    cmd = parts[0].lower().split("@")[0]
    arg = parts[1].strip() if len(parts) > 1 else ""
    if cmd not in COMMANDS:
        return None, None
    return cmd, arg


def handle(uid, chat_id, mid, text) -> bool:
    cmd, arg = parse_command(text)
    if not cmd:
        return False

    if cmd == "start":
        try:
            import menu as _menu
            if _menu.handle_command(uid, chat_id, mid, text):
                return True
        except Exception:
            pass
        return _show_original_menu(uid, chat_id, mid, "/start")

    if cmd in ("menu", "help", "profile", "leaderboard"):
        return _show_original_menu(uid, chat_id, mid, "/" + cmd)

    if cmd == "help":
        tg.send(chat_id,
                "❓ <b>Bantuan ECLIPSE</b>\n\n"
                "• /start — mulai (menu utama)\n"
                "• /menu — menu lengkap\n"
                "• /imagine &lt;prompt&gt; — buat gambar AI\n"
                "• /code &lt;tugas&gt; — bantu coding\n"
                "• /translate &lt;teks&gt; — terjemah\n"
                "• /summarize &lt;teks&gt; — ringkas\n"
                "• /analyze &lt;path/teks&gt; — analisis\n"
                "• /search &lt;query&gt; — cari info web\n"
                "• /profile — profilmu\n"
                "• /leaderboard — peringkat\n\n"
                "Tool ekstra: <code>bikin ...</code>, <code>cheat ...</code>, "
                "<code>crack ...</code>, <code>re ...</code>",
                reply_to=mid)
        return True

    if cmd == "profile":
        u = _get_user_info(uid)
        lines = [
            "👤 <b>PROFIL</b>",
            f"• ID: <code>{uid}</code>",
            f"• Nama: {u.get('first_name') or '-'}",
            (f"• Username: @{u.get('username')}" if u.get("username") else "• Username: -"),
            f"• Model AI: <code>{ds.get_model(uid)}</code>",
        ]
        for k in ("downloads", "credits", "score", "messages", "total"):
            if k in u:
                lines.append(f"• {k}: <b>{u[k]}</b>")
        tg.send(chat_id, "\n".join(lines), reply_to=mid)
        return True

    if cmd == "leaderboard":
        rows = _get_leaderboard(10)
        if not rows:
            tg.send(chat_id, "🏆 belum ada data peringkat.", reply_to=mid)
            return True
        lines = ["🏆 <b>LEADERBOARD</b>"]
        for i, r in enumerate(rows, 1):
            who = r.get("who") or "-"
            val = r.get("val")
            lines.append(f"{i}. {who}" + (f" — {val}" if val is not None else ""))
        tg.send(chat_id, "\n".join(lines), reply_to=mid)
        return True

    if cmd == "search":
        if not arg:
            tg.send(chat_id, "format: `/search <query>`", reply_to=mid)
        else:
            tg.send(chat_id, extras.web_search(arg), reply_to=mid)
        return True

    if cmd == "imagine":
        _send_image(chat_id, arg, reply_to=mid)
        return True

    if cmd == "code":
        if not arg:
            tg.send(chat_id, "format: `/code <tugas>`\ncontoh: `/code buat script python download video`",
                    reply_to=mid)
        else:
            _ai_or_msg(uid, chat_id, mid, f"Tulis kode lengkap dan ringkas untuk: {arg}")
        return True

    if cmd == "translate":
        if not arg:
            tg.send(chat_id, "format: `/translate [kode_bahasa] <teks>`\ncontoh: `/translate en aku suka kopi`",
                    reply_to=mid)
        else:
            _ai_or_msg(uid, chat_id, mid, f"Terjemahkan dengan akurat (jika ada kode bahasa di awal, ikuti): {arg}")
        return True

    if cmd == "summarize":
        if not arg:
            tg.send(chat_id, "format: `/summarize <teks>`", reply_to=mid)
        else:
            _ai_or_msg(uid, chat_id, mid, f"Ringkas teks berikut jadi poin-poin penting:\n\n{arg}")
        return True

    if cmd == "analyze":
        if not arg:
            tg.send(chat_id, "format: `/analyze <path_file atau teks>`", reply_to=mid)
            return True
        if os.path.isfile(arg):
            info = re_tool.re_cmd(f"re info {arg}")
            strings = re_tool.re_cmd(f"re strings {arg}")
            tg.send(chat_id, f"🧪 <b>Analisa file:</b> <code>{arg}</code>\n\n{info[:1500]}\n\n{strings[:1500]}",
                    reply_to=mid)
        else:
            _ai_or_msg(uid, chat_id, mid, f"Analisis teks/konsep berikut secara ringkas dan jelas:\n\n{arg}")
        return True

    return False


def handle_callback(uid, chat_id, mid, data, cb_id=None) -> bool:
    if not data.startswith("c:"):
        return False
    cmd = data[2:].lower()
    if cb_id and hasattr(tg, "answer_cb"):
        tg.answer_cb(cb_id)
    if cmd in ("help", "profile", "leaderboard"):
        return handle(uid, chat_id, mid, f"/{cmd}")
    hint = {
        "imagine": "kirim `/imagine <prompt>`",
        "code": "kirim `/code <tugas>`",
        "translate": "kirim `/translate <teks>`",
        "summarize": "kirim `/summarize <teks>`",
        "search": "kirim `/search <query>`",
        "analyze": "kirim `/analyze <path/teks>`",
    }.get(cmd)
    if hint:
        tg.send(chat_id, f"pakai perintah: {hint}")
        return True
    return False
