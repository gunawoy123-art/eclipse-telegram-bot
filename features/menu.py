# -*- coding: utf-8 -*-
"""Menu, perintah, dan routing fitur bot."""
from features import crack
import os
import re
import time
import html
import hashlib
import zipfile
import ast
import operator

import store
import security
from features import ai, tools, internet, game
from features.tgapi import tg

URL_RE = re.compile(r"https?://[^\s<>\"']+", re.I)

STATE = {}          # uid -> {"action": str, "ts": float, "extra": any}
STATE_TTL = 600     # detik

HOOKS = {"probe": None, "me": ""}


# ------------------------------------------------------------------ util ----
def _set_state(uid, action, extra=None):
    STATE[uid] = {"action": action, "ts": time.time(), "extra": extra}


def _pop_state(uid):
    st = STATE.pop(uid, None)
    if not st:
        return None
    if time.time() - st["ts"] > STATE_TTL:
        return None
    return st


def _cut(text, n=3800):
    t = text or ""
    if len(t) <= n:
        return t
    return t[:n] + "\n\n…(dipotong, minta lanjutannya kalau perlu)"


def _btn(text, data):
    return {"text": text, "callback_data": data}


def _kb(rows):
    return {"inline_keyboard": rows}


def _edit_or_send(chat_id, message_id, text, kb=None):
    """Edit pesan teks; jika pesan asal berupa video/media, kirim pesan baru."""
    if message_id:
        result = tg.edit(chat_id, message_id, text, kb=kb)
        if result:
            return result
    return tg.say(chat_id, text, kb=kb)


def _back(row=None):
    r = list(row or [])
    r.append(_btn("⬅️ Menu", "m|home"))
    return _kb([r])


def _ai_limits(uid):
    return 2400 if (store.is_premium(uid) or security.is_admin(uid)) else 1000


# ------------------------------------------------------------- keyboards ----
def kb_home(uid):
    # Tata letak kategori V3, callback diarahkan ke fitur V5 yang sudah ada.
    rows = [
        [_btn("🔧 Crack/RE", "a|crkmenu"), _btn("🎨 Kreatif", "m|creative")],
        [_btn("🤖 AI", "m|ai"), _btn("📥 Downloader", "m|dl")],
        [_btn("🌐 Internet", "m|internet"), _btn("🎮 Game", "m|game")],
        [_btn("🛠️ Tools", "m|tools"), _btn("🎨 Kreatif", "m|creative")],
        [_btn("💬 Groups", "m|sec"), _btn("👤 User", "m|user")],
        [_btn("⚡ Main", "m|homeinfo"), _btn("👑 Owner", "m|owner")],
        [{"text": "🌍 Join Group", "url": os.getenv("JOIN_URL", "https://t.me/")},
         {"text": "💌 Owner", "url": os.getenv("OWNER_URL", "https://t.me/Silence_mex")}],
        [_btn("☕ Donate", "m|donate")],
    ]
    return _kb(rows)


def kb_tools():
    return _kb([
        [_btn("🔑 Password", "m|tools|pw"), _btn("📱 QR Code", "m|tools|qr")],
        [_btn("🔗 Shortlink", "a|short"), _btn("🧮 Kalkulator", "a|calc")],
        [_btn("🔤 Konversi teks", "m|tools|conv"), _btn("🔎 Cari info", "a|search")],
        [_btn("📄 Analisis file", "a|fileinfo"), _btn("📦 APK Analyzer", "a|apk")],
        [_btn("📥 Info link", "m|dl")],
        [_btn("⬅️ Menu", "m|home")],
    ])


def kb_internet():
    return _kb([
        [_btn("🔎 Cari Wikipedia", "a|inetsearch"), _btn("📖 Definisi kata", "a|define")],
        [_btn("🌍 Cek IP publik", "a|ip")],
        [_btn("⬅️ Menu", "m|home")],
    ])


def kb_game():
    return _kb([
        [_btn("🎲 Lempar dadu", "a|dice"), _btn("🪙 Lempar koin", "a|coin")],
        [_btn("🧠 Tebak angka 1–20", "a|guess")],
        [_btn("⬅️ Menu", "m|home")],
    ])


def kb_pw():
    return _kb([
        [_btn("12 karakter", "a|pass|12"), _btn("16 karakter", "a|pass|16")],
        [_btn("24 karakter", "a|pass|24"), _btn("32 karakter", "a|pass|32")],
        [_btn("🔢 Angka saja", "a|passn|16"), _btn("🔤 Huruf saja", "a|passw|16")],
        [_btn("⬅️ Tools", "m|tools")],
    ])


def kb_conv():
    return _kb([
        [_btn("HURUF BESAR", "a|conv|upper"), _btn("huruf kecil", "a|conv|lower")],
        [_btn("Huruf Kapital", "a|conv|title"), _btn("Balik teks", "a|conv|reverse")],
        [_btn("Base64 encode", "a|conv|b64e"), _btn("Base64 decode", "a|conv|b64d")],
        [_btn("Hex encode", "a|conv|hexe"), _btn("Hex decode", "a|conv|hexd")],
        [_btn("URL encode", "a|conv|urle"), _btn("URL decode", "a|conv|urld")],
        [_btn("Biner", "a|conv|bine"), _btn("Statistik teks", "a|conv|count")],
        [_btn("⬅️ Tools", "m|tools")],
    ])


def kb_ai():
    return _kb([
        [_btn("🌐 Terjemah", "a|tr"), _btn("📝 Ringkas", "a|sum")],
        [_btn("💻 Coding", "a|code"), _btn("📰 Artikel", "a|art")],
        [_btn("💡 Brainstorm", "a|brain"), _btn("🧩 Pecah soal", "a|solve")],
        [_btn("🖼️ Analisis gambar", "a|vision")],
        [_btn("⬅️ Menu", "m|home")],
    ])


def kb_creative():
    return _kb([
        [_btn("🎨 AI Image", "a|img|imagine"), _btn("🏷️ Logo", "a|img|logo")],
        [_btn("🌸 Anime", "a|img|anime"), _btn("📰 Poster", "a|img|poster")],
        [_btn("🎬 Thumbnail", "a|img|thumbnail"), _btn("✂️ Hapus BG", "a|bg")],
        [_btn("⬅️ Menu", "m|home")],
    ])


def kb_prem():
    uid_row = []
    rows = [
        [_btn("📜 Riwayat", "a|hist"), _btn("👤 Profil", "a|profile")],
        [_btn("🏆 Leaderboard", "a|board"), _btn("👑 Status premium", "a|prem")],
        [_btn("⬅️ Menu", "m|home")],
    ]
    return _kb(rows)


def kb_sec(uid):
    rows = [
        [_btn("🛡️ Status proteksi", "a|secstatus")],
        [_btn("👤 Profil", "a|profile"), _btn("⬅️ Menu", "m|home")],
    ]
    if security.is_admin(uid):
        rows.insert(0, [_btn("🛡️ Panel Admin", "m|adm")])
    return _kb(rows)


def kb_adm():
    return _kb([
        [_btn("📊 Statistik", "a|adm|stats"), _btn("📋 Log", "a|adm|log")],
        [_btn("🚫 Daftar blacklist", "a|adm|bl")],
        [_btn("🔑 Kelola Key", "a|adm|keys")],
        [_btn("⬅️ Menu", "m|home")],
    ])


def _is_owner(uid):
    # ID tetap sebagai pengaman; username saja mudah berubah/ditiru.
    return int(uid) == int(getattr(security, "OWNER_ADMIN_ID", 7948727312))


def kb_owner():
    return _kb([
        [_btn("📢 Broadcast", "o|broadcast")],
        [_btn("🚪 Leave Group", "o|leave")],
        [_btn("🚫 Block User", "o|block"), _btn("✅ Unblock User", "o|unblock")],
        [_btn("🧮 Eval aman", "o|eval")],
        [_btn("⬅️ Menu", "m|home")],
    ])


def _safe_eval(expr):
    """Evaluator aritmetika terbatas; tidak menjalankan Python arbitrer."""
    ops = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
           ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod,
           ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos}
    def visit(node):
        if isinstance(node, ast.Expression): return visit(node.body)
        if isinstance(node, ast.Constant) and type(node.value) in (int, float): return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in ops:
            a, b = visit(node.left), visit(node.right)
            if isinstance(node.op, ast.Pow) and abs(b) > 8: raise ValueError("Pangkat terlalu besar")
            return ops[type(node.op)](a, b)
        if isinstance(node, ast.UnaryOp) and type(node.op) in ops: return ops[type(node.op)](visit(node.operand))
        raise ValueError("Hanya operasi matematika yang diizinkan")
    tree = ast.parse(expr, mode="eval")
    if len(list(ast.walk(tree))) > 40: raise ValueError("Ekspresi terlalu kompleks")
    result = visit(tree)
    if isinstance(result, (int, float)) and abs(result) > 10**100: raise ValueError("Hasil terlalu besar")
    return result


def kb_rows(rows):
    """Bangun keyboard inline dari data rows."""
    out = []
    for row in rows:
        line = []
        for b in row:
            if b.get("url"):
                line.append({"text": b["text"], "url": b["url"]})
            else:
                line.append(_btn(b["text"], b.get("data") or "m|home"))
        out.append(line)
    return _kb(out)


def kb_dl():
    return _kb([
        [_btn("🎬 Video", "a|dl|video"), _btn("🎵 MP3", "a|dl|audio")],
        [_btn("ℹ️ Cara pakai", "a|dl|help")],
        [_btn("⬅️ Menu", "m|home")],
    ])


# ---------------------------------------------------------------- teks -----
OWNER_USERNAME = os.getenv("OWNER_USERNAME", "Silence_mex").lstrip("@")
MENU_VIDEO = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "menu_video.mp4")

HOME = (
    "🌘 <b>E C L I P S E — MULTI FUNCTION BOT</b>\n"
    "<i>Lebih dari sekadar bot, Eclipse hadir untukmu!</i>\n\n"
    "<blockquote>👑 <b>Owner:</b> @%s</blockquote>\n"
    "<blockquote>⚙️ <b>Version:</b> V5 (V3 Menu)</blockquote>\n"
    "<blockquote>🟢 <b>Status:</b> Online</blockquote>\n\n"
    "<blockquote>🛠️ <b>Mode:</b> Multi-function</blockquote>\n\n"
    "<blockquote><b>✨ Pilih kategori menu di bawah:</b></blockquote>"
) % OWNER_USERNAME

HELP_TEXT = (
    "<b>📚 ECLIPSE — PUSAT BANTUAN</b>\n\n"
    "<b>Menu & akun</b>\n"
    "/start atau /menu — tampilkan menu utama\n"
    "/profile — profil dan statistik akun\n"
    "/leaderboard — papan peringkat\n"
    "/internet — pencarian Wikipedia, kamus, dan IP publik\n"
    "/game — mini-game dadu, koin, dan tebak angka\n"
    "/tools — kumpulan alat utilitas\n\n"
    "<b>AI & kreatif</b>\n"
    "/imagine &lt;prompt&gt; — buat gambar AI\n"
    "/code &lt;teks&gt; — bantuan coding\n"
    "/translate &lt;teks&gt; — terjemahkan teks\n"
    "/summarize &lt;teks&gt; — ringkas teks\n"
    "/analyze — analisis file yang dikirim\n"
    "/search &lt;kata&gt; — cari informasi\n\n"
    "<b>Downloader</b>\n"
    "Kirim tautan media yang didukung, lalu pilih format pada tombol yang muncul.\n\n"
    "Gunakan tombol kategori untuk melihat fitur lain. Fitur AI memerlukan konfigurasi API key oleh pemilik bot."
)



def _ai_off_text():
    return ("⚙️ Layanan AI belum siap.\n\n"
            "Pemilik bot perlu mengisi variabel Railway berikut:\n"
            "<pre>GEMINI_API_KEY=key_gemini_milik_sendiri\n"
            "GEMINI_MODEL=gemini-2.5-flash\n"
            "POLLINATIONS_TOKEN=secret_key_pollinations</pre>\n"
            "Chat memakai Gemini; gambar memakai Flux. API key dibuat dari akun pemilik bot.")


# ---------------------------------------------------------------- action ----
def run_action(uid, chat_id, action, extra, mid=None, text=""):
    """Jalankan aksi yang tidak butuh input tambahan."""
    if action == "profile":
        u = store.get_user(uid) or {}
        prem = "🛡️ Admin" if security.is_admin(uid) else ("👑 Premium" if store.is_premium(uid) else "Gratis")
        until = store.premium_until(uid)
        if until > time.time():
            prem += " (aktif)"
        txt = ("👤 <b>Profil</b>\n\n"
               "Nama: %s\nID: <code>%d</code>\nStatus: %s\n"
               "Pesan: %d\nFitur AI dipakai: %d\nUnduhan: %d\n"
               "Bergabung: %s") % (
            tg.e(u.get("first_name") or "-"), uid, prem,
            u.get("msgs") or 0, u.get("ai_calls") or 0, u.get("downloads") or 0,
            time.strftime("%d %b %Y", time.localtime(u.get("joined") or time.time())))
        tg.say(chat_id, txt, kb=_back())
        return True

    if action == "board":
        rows = store.leaderboard(10)
        if not rows:
            tg.say(chat_id, "🏆 Belum ada data peringkat.", kb=_back())
            return True
        med = ["🥇", "🥈", "🥉"] + ["%d." % i for i in range(4, 11)]
        lines = ["🏆 <b>Leaderboard</b>\n"]
        for i, r in enumerate(rows):
            name = r.get("first_name") or r.get("username") or ("user%d" % r["uid"])
            tag = " 👑" if r.get("premium") else ""
            lines.append("%s %s%s — %d poin" % (med[i], tg.e(name[:20]), tag, r.get("score") or 0))
        lines.append("\nPoin = pesan + AI×2 + unduhan×3")
        tg.say(chat_id, "\n".join(lines), kb=_back())
        return True

    if action == "hist":
        if not store.is_premium(uid) and not security.is_admin(uid):
            tg.say(chat_id, "📜 Riwayat percakapan khusus member 👑 Premium.\n\n"
                            "Minta admin mengaktifkan premium untuk akunmu.", kb=_back())
            return True
        rows = store.get_history(uid, 8)
        if not rows:
            tg.say(chat_id, "📜 Riwayatmu masih kosong.", kb=_back())
            return True
        out = ["📜 <b>Riwayat terakhir</b>\n"]
        for r in rows:
            out.append("▪️ <b>%s</b> · %s\n<i>%s</i>\n→ %s\n" % (
                r["kind"], time.strftime("%d/%m %H:%M", time.localtime(r["ts"])),
                tg.e((r["q"] or "")[:90]), tg.e((r["a"] or "")[:160])))
        tg.say(chat_id, "\n".join(out)[:3900], kb=_back())
        return True

    if action == "prem":
        on = store.is_premium(uid) or security.is_admin(uid)
        txt = ("👑 <b>Status Premium</b>\n\nKamu: %s\n\n"
               "<b>Fitur premium:</b>\n"
               "• Riwayat percakapan\n"
               "• Jawaban lebih panjang &amp; detail\n"
               "• Prioritas antrean AI\n"
               "• Persona AI custom\n\n"
               "Aktivasi: tekan 🔑 Ambil Key di bawah, ambil key di situs, "
               "lalu tempel key-nya di sini.\n\n"
               "Atau minta admin mengaktifkan: <code>%d</code>"
               % ("AKTIF 👑" if on else "belum aktif", uid))
        tg.say(chat_id, txt, kb=_back())
        return True

    if action == "secstatus":
        s = store.stats()
        txt = ("🛡️ <b>Proteksi aktif</b>\n\n"
               "• Anti-spam: ON\n• Anti-flood: ON\n• Rate limit: ON\n"
               "• Blacklist: %d user\n• Verifikasi user baru: OFF\n"
               "• Log aktivitas: ON") % s["banned"]
        tg.say(chat_id, txt, kb=_back())
        return True

    if action in ("adm_stats", "adm_log", "adm_bl"):
        if not security.is_admin(uid):
            tg.say(chat_id, "Khusus admin.", kb=_back())
            return True
        if action == "adm_stats":
            s = store.stats()
            tg.say(chat_id, ("📊 <b>Statistik</b>\n\nTotal user: %d\nPremium: %d\n"
                             "Diblokir: %d\nAktif 24 jam: %d\nRiwayat tersimpan: %d"
                             % (s["users"], s["premium"], s["banned"], s["active24"], s["history"])),
                   kb=_back())
        elif action == "adm_log":
            rows = store.recent_activity(12)
            if not rows:
                tg.say(chat_id, "Belum ada log.", kb=_back())
                return True
            out = ["📋 <b>Log terakhir</b>\n"]
            for r in rows:
                name = r.get("first_name") or r.get("uid")
                out.append("%s · %s · %s %s" % (
                    time.strftime("%d/%m %H:%M", time.localtime(r["ts"])),
                    tg.e(str(name)[:16]), tg.e(r["kind"]), tg.e((r["detail"] or "")[:40])))
            tg.say(chat_id, "\n".join(out)[:3900], kb=_back())
        else:
            rows = store.blacklist_all()
            if not rows:
                tg.say(chat_id, "Blacklist kosong.", kb=_back())
                return True
            out = ["🚫 <b>Blacklist</b>\n"]
            for r in rows[:20]:
                out.append("<code>%d</code> · %s" % (r["uid"], tg.e((r["reason"] or "")[:40])))
            tg.say(chat_id, "\n".join(out), kb=_back())
        return True

    return False


# --------------------------------------------------------------- gambar -----
def do_image(uid, chat_id, kind, prompt):
    if not ai.ready():
        tg.say(chat_id, _ai_off_text(), kb=_back())
        return True
    store.bump(uid, "ai_calls")
    note = tg.say(chat_id, "🎨 Membuat gambar… (±10-30 detik)")
    nid = (note or {}).get("message_id")
    path, err = ai.image(ai.build_prompt(kind, prompt))
    if not path:
        _edit_or_send(chat_id, nid, "❌ Gagal membuat gambar: <code>%s</code>" % tg.e(str(err)[:200]),
                kb=_back())
        return True
    tg.photo(chat_id, path, caption="🎨 <b>%s</b>\n<i>%s</i>" % (
        kind.capitalize(), tg.e(prompt[:200])))
    _edit_or_send(chat_id, nid, "✅ Gambar selesai.", kb=_back())
    store.add_history(uid, "image:" + kind, prompt, "[gambar]")
    store.log_event(uid, "image", kind)
    return True


def do_general_chat(uid, chat_id, text):
    """Chat bebas: pesan teks biasa di chat pribadi diteruskan ke Gemini/AI fallback."""
    if not ai.ready():
        tg.say(chat_id, _ai_off_text(), kb=_back())
        return True
    note = tg.say(chat_id, "⏳ Gemini sedang menyiapkan jawaban…")
    nid = (note or {}).get("message_id")
    system = ("Kamu adalah asisten AI ECLIPSE yang responsif, patuh pada instruksi, dan praktis. "
              "Utamakan menyelesaikan permintaan pengguna secara langsung. Ikuti format, bahasa, "
              "gaya, batas panjang, dan langkah yang diminta. Jangan mengubah maksud permintaan. "
              "Jangan memberi ceramah, peringatan berulang, atau menyarankan alternatif yang tidak "
              "diminta. Jangan menambahkan bagian 'opsi yang aman' atau saran tambahan jika tidak "
              "diperlukan. Jika ada detail yang benar-benar menghalangi penyelesaian, tanyakan satu "
              "hal paling penting; jika tidak, gunakan asumsi wajar dan lanjutkan. Jika tidak tahu, "
              "katakan singkat dan jangan mengarang. Untuk aplikasi milik pengguna atau yang diizinkan, "
              "bantu migrasi API key: mengganti key bawaan dengan key milik pemilik, memindahkan "
              "secret ke backend/proxy, membuat konfigurasi key sendiri, atau menghapus kebutuhan "
              "key hanya jika layanan memang mendukung akses tanpa autentikasi. Jangan menaruh "
              "secret di APK publik; API pihak ketiga yang mewajibkan autentikasi tetap membutuhkan "
              "kredensial sah. Jangan membantu mencuri key atau melewati lisensi/aktivasi aplikasi "
              "pihak lain. Tetap patuhi batas keselamatan dan hukum; bila suatu bagian tidak dapat "
              "dipenuhi, jelaskan singkat lalu bantu bagian lain yang diperbolehkan tanpa menggurui.")
    out, err = ai.chat(system, text, max_tokens=_ai_limits(uid), temperature=0.7, chat_id=chat_id)
    store.bump(uid, "ai_calls")
    if not out:
        _edit_or_send(chat_id, nid, "❌ Gemini/AI gagal: <code>%s</code>" % tg.e(str(err or "Tidak ada respons")[:220]), kb=_back())
        return True
    body = _cut(out, _ai_limits(uid) * 2)
    _edit_or_send(chat_id, nid, "🤖 <b>ECLIPSE AI</b>\n\n%s" % tg.e(body), kb=_back())
    store.add_history(uid, "chat", text[:400], body[:800])
    store.log_event(uid, "ai_chat", text[:60])
    return True


def do_ai(uid, chat_id, kind, text):
    if not ai.ready():
        tg.say(chat_id, _ai_off_text(), kb=_back())
        return True
    tokens = _ai_limits(uid)
    note = tg.say(chat_id, "⏳ Memproses…")
    nid = (note or {}).get("message_id")
    fn = {
        "tr": lambda: ai.translate(text, chat_id=chat_id),
        "sum": lambda: ai.summarize(text, chat_id=chat_id),
        "code": lambda: ai.code(text, chat_id=chat_id),
        "art": lambda: ai.article(text, chat_id=chat_id),
        "brain": lambda: ai.brainstorm(text, chat_id=chat_id),
        "solve": lambda: ai.solve(text, chat_id=chat_id),
    }.get(kind)
    if not fn:
        return False
    out, err = fn()
    store.bump(uid, "ai_calls")
    if not out:
        if err == "no_key":
            _edit_or_send(chat_id, nid, _ai_off_text(), kb=_back())
        else:
            _edit_or_send(chat_id, nid, "❌ AI gagal menjawab: <code>%s</code>" % tg.e(str(err)[:200]),
                    kb=_back())
        return True
    # potong per bagian agar aman di Telegram
    label = {"tr": "🌐 Terjemahan", "sum": "📝 Ringkasan", "code": "💻 Coding",
             "art": "📰 Artikel", "brain": "💡 Ide", "solve": "🧩 Penyelesaian"}[kind]
    body = _cut(out, tokens * 2)
    _edit_or_send(chat_id, nid, "%s\n\n%s" % (label, tg.e(body)), kb=_back())
    store.add_history(uid, label, text[:400], body[:800])
    store.log_event(uid, "ai_" + kind, text[:60])
    return True


# ------------------------------------------------------------ perintah ------
def handle_command(uid, chat_id, mid, text):
    low = text.lower()
    cmd, _, rest = low.partition(" ")
    rest_orig = text[len(cmd):].strip()

    if cmd in ("/menu", "/start"):
        if os.path.isfile(MENU_VIDEO):
            if not tg.video(chat_id, MENU_VIDEO, caption=HOME, kb=kb_home(uid), reply_to=mid):
                tg.say(chat_id, HOME, kb=kb_home(uid), reply_to=mid)
        else:
            tg.say(chat_id, HOME, kb=kb_home(uid), reply_to=mid)
        return True
    if cmd == "/help":
        tg.say(chat_id, HELP_TEXT, kb=kb_home(uid), reply_to=mid)
        return True
    if cmd == "/tools":
        tg.say(chat_id, "<blockquote>🛠️ <b>Tools</b></blockquote>\nPilih alatnya:", kb=kb_tools(), reply_to=mid)
        return True
    if cmd == "/internet":
        tg.say(chat_id, "<blockquote>🌐 <b>Internet</b></blockquote>\nPilih layanan:", kb=kb_internet(), reply_to=mid)
        return True
    if cmd == "/game":
        tg.say(chat_id, "<blockquote>🎮 <b>Game</b></blockquote>\nPilih permainan:", kb=kb_game(), reply_to=mid)
        return True
    if cmd == "/creative":
        tg.say(chat_id, "<blockquote>🖼️ <b>Kreatif</b></blockquote>\nPilih:", kb=kb_creative(), reply_to=mid)
        return True
    if cmd == "/ai":
        tg.say(chat_id, "<blockquote>🧠 <b>AI Tools</b></blockquote>\nPilih tugasnya:", kb=kb_ai(), reply_to=mid)
        return True
    if cmd == "/profile":
        return run_action(uid, chat_id, "profile", None, mid)
    if cmd == "/leaderboard":
        return run_action(uid, chat_id, "board", None, mid)
    if cmd == "/id":
        tg.say(chat_id, "chat_id: <code>%s</code>" % chat_id, reply_to=mid)
        return True

    if cmd == "/imagine":
        if not rest_orig:
            _set_state(uid, "img", "imagine")
            tg.say(chat_id, "🎨 Kirim deskripsi gambarnya.", kb=_back(), reply_to=mid)
            return True
        return do_image(uid, chat_id, "imagine", rest_orig)
    if cmd == "/code":
        if not rest_orig:
            _set_state(uid, "ai", "code")
            tg.say(chat_id, "💻 Apa yang mau dibuat/diperbaiki?", kb=_back(), reply_to=mid)
            return True
        return do_ai(uid, chat_id, "code", rest_orig)
    if cmd == "/translate":
        if not rest_orig:
            _set_state(uid, "ai", "tr")
            tg.say(chat_id, "🌐 Kirim teks yang mau diterjemahkan.", kb=_back(), reply_to=mid)
            return True
        return do_ai(uid, chat_id, "tr", rest_orig)
    if cmd == "/summarize":
        if not rest_orig:
            _set_state(uid, "ai", "sum")
            tg.say(chat_id, "📝 Kirim teks yang mau diringkas (atau kirim file).", kb=_back(),
                   reply_to=mid)
            return True
        return do_ai(uid, chat_id, "sum", rest_orig)
    if cmd == "/analyze":
        _set_state(uid, "file", None)
        tg.say(chat_id, "📄 Kirim file .txt / .pdf / .docx yang mau dianalisis.", kb=_back(),
               reply_to=mid)
        return True
    if cmd == "/search":
        if not rest_orig:
            _set_state(uid, "search", None)
            tg.say(chat_id, "🔎 Mau cari apa?", kb=_back(), reply_to=mid)
            return True
        return do_search(uid, chat_id, rest_orig)
    if cmd == "/mp3" or cmd == "/audio":
        return False        # biarkan handler downloader lama
    if cmd in ("/ban", "/unban", "/premium", "/users", "/log", "/bc"):
        return admin_command(uid, chat_id, mid, cmd, rest_orig, text)
    if cmd == "/owner":
        if not _is_owner(uid):
            tg.say(chat_id, "Khusus owner @%s." % OWNER_USERNAME, reply_to=mid)
        else:
            tg.say(chat_id, "👑 <b>ECLIPSE Owner Panel</b>", kb=kb_owner(), reply_to=mid)
        return True
    if cmd == "/broadcast":
        if not _is_owner(uid):
            tg.say(chat_id, "Khusus owner.", reply_to=mid); return True
        if not rest_orig:
            _set_state(uid, "owner_broadcast")
            tg.say(chat_id, "📢 Kirim teks broadcast. Pesan akan dikirim ke pengguna yang pernah membuka bot.", kb=kb_owner(), reply_to=mid)
        else:
            _owner_broadcast(chat_id, rest_orig, mid)
        return True
    if cmd == "/blockuser" or cmd == "/unblockuser":
        if not _is_owner(uid): tg.say(chat_id, "Khusus owner.", reply_to=mid); return True
        if not rest_orig.isdigit(): tg.say(chat_id, "Format: /%s USER_ID" % cmd[1:], reply_to=mid); return True
        target=int(rest_orig)
        (store.ban if cmd == "/blockuser" else store.unban)(target, "owner") if cmd == "/blockuser" else store.unban(target)
        tg.say(chat_id, "✅ User %s: <code>%d</code>" % ("diblokir" if cmd == "/blockuser" else "dibuka blokirnya", target), reply_to=mid)
        return True
    if cmd == "/leavegroup":
        if not _is_owner(uid): tg.say(chat_id, "Khusus owner.", reply_to=mid); return True
        if not rest_orig.lstrip("-").isdigit(): tg.say(chat_id, "Format: /leavegroup CHAT_ID", reply_to=mid); return True
        ok=tg.api("leaveChat", chat_id=int(rest_orig))
        tg.say(chat_id, "🚪 Perintah leave group %s." % ("berhasil" if ok else "gagal; periksa CHAT_ID dan status bot"), reply_to=mid)
        return True
    if cmd == "/eval":
        if not _is_owner(uid): tg.say(chat_id, "Khusus owner.", reply_to=mid); return True
        try: result=_safe_eval(rest_orig)
        except Exception as e: result="Error: %s" % str(e)[:150]
        tg.say(chat_id, "🧮 <b>Eval aman</b>\n<code>%s</code>" % tg.e(str(result)[:500]), reply_to=mid)
        return True
    if cmd == "/admin":
        if not security.is_admin(uid):
            if security.claim_admin(uid):
                tg.say(chat_id, "👑 Kamu sekarang <b>admin</b> bot ini (pendaftaran admin pertama).\n\n"
                                "Panel admin:", kb=kb_adm(), reply_to=mid)
            else:
                tg.say(chat_id, "Khusus admin.", reply_to=mid)
            return True
        tg.say(chat_id, "🛡️ <b>Panel Admin</b>", kb=kb_adm(), reply_to=mid)
        return True
    return False



def _owner_broadcast(chat_id, body, reply_to=None):
    """Broadcast bertahap ke user yang pernah membuka bot; tidak ke grup."""
    rows = store.all_user_ids(10000)
    sent = failed = 0
    for row in rows:
        target = int(row["uid"])
        if store.is_banned(target):
            continue
        if tg.say(target, "📢 <b>Pesan Owner ECLIPSE</b>\n\n" + tg.e(body)):
            sent += 1
        else:
            failed += 1
        time.sleep(0.06)
    tg.say(chat_id, "📢 Broadcast selesai.\nTerkirim: <b>%d</b>\nGagal: <b>%d</b>" % (sent, failed), reply_to=reply_to, kb=kb_owner())


def admin_command(uid, chat_id, mid, cmd, rest, text):
    if not security.is_admin(uid):
        tg.say(chat_id, "Khusus admin.", reply_to=mid)
        return True
    parts = rest.split()
    if cmd in ("/ban", "/unban") and parts and parts[0].lstrip("-").isdigit():
        target = int(parts[0])
        if cmd == "/ban":
            reason = " ".join(parts[1:]) or "manual"
            store.ban(target, reason)
            tg.say(chat_id, "🚫 <code>%d</code> diblokir." % target, reply_to=mid)
            store.log_event(uid, "ban", str(target))
        else:
            store.unban(target)
            tg.say(chat_id, "✅ <code>%d</code> dibuka blokirnya." % target, reply_to=mid)
            store.log_event(uid, "unban", str(target))
        return True
    if cmd == "/premium" and len(parts) >= 1 and parts[0].lstrip("-").isdigit():
        target = int(parts[0])
        on = not (len(parts) > 1 and parts[1].lower() in ("off", "0", "no"))
        store.set_premium(target, on)
        tg.say(chat_id, "👑 Premium <code>%d</code>: %s" % (target, "ON" if on else "OFF"),
               reply_to=mid)
        return True
    if cmd == "/users":
        rows = store.all_users(15)
        out = ["👥 <b>User teraktif</b>\n"]
        for r in rows:
            out.append("<code>%d</code> %s — %d pesan" % (
                r["uid"], tg.e((r.get("first_name") or "")[:18]), r.get("msgs") or 0))
        tg.say(chat_id, "\n".join(out) or "kosong", reply_to=mid)
        return True
    if cmd == "/log":
        return run_action(uid, chat_id, "adm_log", None, mid)
    if cmd == "/bc":
        body = text.split(" ", 1)[1] if " " in text else ""
        if not body:
            tg.say(chat_id, "Format: /bc pesan", reply_to=mid)
            return True
        rows = store.all_users(500)
        ok = 0
        for r in rows:
            if tg.say(r["uid"], "📢 " + tg.e(body)):
                ok += 1
                time.sleep(0.05)
        tg.say(chat_id, "Terkirim ke %d user." % ok, reply_to=mid)
        return True
    tg.say(chat_id, "Format: /ban ID · /unban ID · /premium ID on|off · /users · /log · /bc teks",
           reply_to=mid)
    return True


def do_search(uid, chat_id, q):
    note = tg.say(chat_id, "🔎 Mencari…")
    nid = (note or {}).get("message_id")
    res, src = tools.search(q, ai.CSE_KEY, ai.CSE_CX)
    if not res:
        _edit_or_send(chat_id, nid, "❌ Tidak ada hasil untuk: <i>%s</i>\n<code>%s</code>"
                % (tg.e(q[:100]), tg.e(str(src)[:120])), kb=_back())
        return True
    out = ["🔎 <b>Hasil: %s</b>  <i>(%s)</i>\n" % (tg.e(q[:80]), tg.e(src))]
    for i, r in enumerate(res[:6], 1):
        out.append("%d. <a href=\"%s\">%s</a>\n%s\n" % (
            i, html.escape(r["link"], quote=True), tg.e(r["title"][:90]),
            tg.e((r["snippet"] or "")[:180])))
    _edit_or_send(chat_id, nid, "\n".join(out)[:3900], kb=_back())
    store.log_event(uid, "search", q[:60])
    return True


# ---------------------------------------------------------- state input -----
def _ask(chat_id, text, kb=None):
    tg.say(chat_id, text, kb=kb or _back())


ASK = {
    "qr": "📱 Kirim teks/link yang mau dijadikan QR Code.",
    "short": "🔗 Kirim link yang mau dipendekkan.",
    "calc": "🧮 Kirim ekspresinya, contoh: <code>(1250*3)+15%2</code> atau <code>sqrt(144)*2</code>",
    "search": "🔎 Mau cari apa?",
    "tr": "🌐 Kirim teks yang mau diterjemahkan (bisa tambah target bahasa, mis. <code>ke Inggris: ...</code>).",
    "sum": "📝 Kirim teks yang mau diringkas.",
    "code": "💻 Jelaskan yang mau dibuat/diperbaiki.",
    "art": "📰 Kirim topik artikelnya.",
    "brain": "💡 Kirim topik brainstorming-nya.",
    "solve": "🧩 Kirim soalnya.",
    "file": "📄 Kirim file .txt / .pdf / .docx.",
    "img": "🎨 Kirim deskripsi gambarnya.",
    "bg": "✂️ Kirim fotonya (sebagai foto/dokumen).",
    "vision": "🖼️ Kirim gambarnya.",
    "conv": "🔤 Kirim teksnya.",
}


def handle_state(uid, chat_id, mid, st, text):
    act = st["action"]

    extra = st.get("extra")
    if act.startswith("owner_"):
        if not _is_owner(uid):
            tg.say(chat_id, "Khusus owner.", reply_to=mid); return True
        if act == "owner_broadcast":
            _owner_broadcast(chat_id, text, mid); return True
        if act in ("owner_block", "owner_unblock"):
            if not text.strip().lstrip("-").isdigit():
                tg.say(chat_id, "Masukkan Telegram User ID berupa angka.", kb=kb_owner(), reply_to=mid); return True
            target=int(text.strip())
            if act == "owner_block": store.ban(target, "owner")
            else: store.unban(target)
            tg.say(chat_id, "✅ User <code>%d</code> %s." % (target, "diblokir" if act == "owner_block" else "dibuka blokirnya"), kb=kb_owner(), reply_to=mid); return True
        if act == "owner_leave":
            if not text.strip().lstrip("-").isdigit():
                tg.say(chat_id, "Masukkan CHAT_ID grup berupa angka negatif.", kb=kb_owner(), reply_to=mid); return True
            ok=tg.api("leaveChat", chat_id=int(text.strip()))
            tg.say(chat_id, "🚪 %s." % ("Bot berhasil keluar dari grup" if ok else "Gagal keluar; periksa CHAT_ID"), kb=kb_owner(), reply_to=mid); return True
        if act == "owner_eval":
            try: result=_safe_eval(text)
            except Exception as e: result="Error: %s" % str(e)[:150]
            tg.say(chat_id, "🧮 <b>Eval aman</b>\n<code>%s</code>" % tg.e(str(result)[:500]), kb=kb_owner(), reply_to=mid); return True

    if act == "qr":
        path = tools.qr(text)
        tg.photo(chat_id, path, caption="📱 QR Code\n<code>%s</code>" % tg.e(text[:200]))
        store.log_event(uid, "qr", text[:50])
        return True
    if act == "short":
        m = URL_RE.search(text)
        if not m:
            _ask(chat_id, "Itu bukan link. Kirim link lengkap ya (http…).")
            _set_state(uid, "short")
            return True
        short, who = tools.shorten(m.group(0))
        if not short:
            tg.say(chat_id, "❌ Gagal memendekkan link: <code>%s</code>" % tg.e(str(who)[:150]),
                   kb=_back())
        else:
            tg.say(chat_id, "🔗 <b>Link pendek</b> (%s):\n<code>%s</code>\n\nAsal: %s"
                   % (tg.e(who), tg.e(short), tg.e(m.group(0)[:200])), kb=_back())
            store.log_event(uid, "shortlink", short)
        return True
    if act == "calc":
        val, err = tools.calc(text)
        if val is None:
            tg.say(chat_id, "❌ %s\nContoh: <code>(250*4)+10</code>" % tg.e(err), kb=_back())
        else:
            tg.say(chat_id, "🧮 <code>%s</code> = <b>%s</b>" % (tg.e(text[:120]), tg.e(val)),
                   kb=_back())
        return True
    if act == "search":
        return do_search(uid, chat_id, text)
    if head == "o":
        if not _is_owner(uid):
            tg.api("answerCallbackQuery", callback_query_id=cb_id, text="Khusus owner", show_alert="true")
            return True
        if act == "broadcast": _set_state(uid, "owner_broadcast"); prompt="📢 Kirim pesan broadcast sekarang."
        elif act == "leave": _set_state(uid, "owner_leave"); prompt="🚪 Kirim CHAT_ID grup yang ingin ditinggalkan (biasanya diawali -100)."
        elif act == "block": _set_state(uid, "owner_block"); prompt="🚫 Kirim Telegram User ID yang ingin diblokir."
        elif act == "unblock": _set_state(uid, "owner_unblock"); prompt="✅ Kirim Telegram User ID yang ingin dibuka blokirnya."
        elif act == "eval": _set_state(uid, "owner_eval"); prompt="🧮 Eval aman hanya menerima ekspresi matematika, contoh <code>(12+8)*3</code>. Tidak menjalankan kode Python arbitrer."
        else: return True
        tg.say(chat_id, prompt, kb=kb_owner())
        return True

    if act == "inetsearch":
        try:
            results = internet.search(text, 5)
            if not results:
                tg.say(chat_id, "Tidak ada hasil yang cocok.", kb=kb_internet())
            else:
                lines = ["🌐 <b>Hasil pencarian Wikipedia</b>\n"]
                for i, item in enumerate(results, 1):
                    lines.append("%d. <b>%s</b>\n%s\n%s" % (i, tg.e(item["title"]), tg.e(item["snippet"][:260]), tg.e(item["url"])))
                tg.say(chat_id, "\n\n".join(lines)[:3900], kb=kb_internet())
        except Exception as e:
            tg.say(chat_id, "❌ Pencarian gagal: %s" % tg.e(str(e)[:150]), kb=kb_internet())
        return True
    if act == "define":
        try:
            defs = internet.define(text)
            if not defs:
                tg.say(chat_id, "Kata tidak ditemukan.", kb=kb_internet())
            else:
                lines = ["📖 <b>Definisi: %s</b>\n" % tg.e(text)]
                lines += ["• <i>%s</i>: %s" % (tg.e(pos), tg.e(desc)) for pos, desc in defs]
                tg.say(chat_id, "\n".join(lines), kb=kb_internet())
        except Exception as e:
            tg.say(chat_id, "❌ Kamus gagal diakses: %s" % tg.e(str(e)[:150]), kb=kb_internet())
        return True
    if act == "guess":
        result = game.guess_result(extra, text)
        if result == "invalid":
            tg.say(chat_id, "Kirim angka 1 sampai 20.", kb=kb_game())
            _set_state(uid, "guess", extra)
        elif result == "range":
            tg.say(chat_id, "Angkanya harus 1 sampai 20.", kb=kb_game())
            _set_state(uid, "guess", extra)
        elif result == "win":
            tg.say(chat_id, "🎉 Benar! Angkanya %s. Main lagi?" % tg.e(text), kb=kb_game())
        else:
            tg.say(chat_id, "Belum tepat! Coba angka yang lebih %s." % ("besar" if result == "higher" else "kecil"), kb=kb_game())
            _set_state(uid, "guess", extra)
        return True
    if act == "ai":
        return do_ai(uid, chat_id, extra, text)
    if act == "img":
        return do_image(uid, chat_id, extra or "imagine", text)
    if act == "file":
        tg.say(chat_id, "📄 Kirim file-nya sebagai dokumen ya (.txt/.pdf/.docx).", kb=_back())
        return True
    if act == "vision":
        tg.say(chat_id, "🖼️ Kirim gambarnya sebagai foto.", kb=_back())
        return True
    if act == "bg":
        tg.say(chat_id, "✂️ Kirim fotonya sebagai foto/dokumen.", kb=_back())
        return True
    if act == "conv":
        out, label = tools.text_op(text, extra)
        if out is None:
            tg.say(chat_id, "❌ %s" % tg.e(label), kb=_back())
        else:
            tg.say(chat_id, "🔤 <b>%s</b>\n<pre>%s</pre>" % (label, tg.e(out[:3500])), kb=_back())
        return True
    return False


# ------------------------------------------------------------- entry points -
def handle_text(uid, chat_id, mid, text):
    if crack.handle_text(uid, chat_id, mid, text):
        return True
    """Return True kalau sudah ditangani di sini."""
    if text.startswith("/"):
        if handle_command(uid, chat_id, mid, text):
            return True
        return False        # /mp3, /audio diteruskan ke handler downloader        # /mp3, /audio diteruskan ke handler downloader

    st = STATE.get(uid)
    if st and time.time() - st["ts"] <= STATE_TTL:
        STATE.pop(uid, None)
        if handle_state(uid, chat_id, mid, st, text):
            return True
    elif st:
        STATE.pop(uid, None)

    if URL_RE.search(text):
        return False        # link tetap diteruskan ke handler downloader

    # Chat bebas AI hanya di chat pribadi; grup tidak dibanjiri balasan otomatis.
    # Perintah yang tidak dikenal tetap memberi petunjuk, bukan dikirim ke Gemini.
    if text.startswith("/"):
        tg.say(chat_id, "Perintah tidak dikenal. Ketik /menu untuk melihat fitur.",
               kb=kb_home(uid), reply_to=mid)
        return True
    return do_general_chat(uid, chat_id, text)


def handle_callback(uid, chat_id, mid, data, cb_id):
    """Return True kalau callback ditangani modul ini."""
    # Route modul Crack secara eksplisit dan pastikan callback Telegram dijawab
    # meskipun handler mengalami exception, agar tombol tidak terus loading.
    if data.startswith("a|crk"):
        try:
            if crack.handle_callback(uid, chat_id, mid, data, cb_id):
                return True
        except Exception as exc:
            try:
                tg.api("answerCallbackQuery", callback_query_id=cb_id,
                       text="Menu Crack gagal dibuka. Coba lagi.", show_alert="true")
            except Exception:
                pass
            try:
                tg.say(chat_id, "❌ Menu Crack mengalami error: <code>%s</code>" %
                       tg.e(str(exc)[:180]), kb=_back())
            except Exception:
                pass
            return True
    if not data.startswith(("m|", "a|")):
        return False

    parts = data.split("|")
    head = parts[0]
    tg.api("answerCallbackQuery", callback_query_id=cb_id)

    if head == "m":
        sec = parts[1] if len(parts) > 1 else "home"
        sub = parts[2] if len(parts) > 2 else ""
        if sec == "home":
            _edit_or_send(chat_id, mid, HOME, kb=kb_home(uid))
        elif sec == "homeinfo":
            _edit_or_send(chat_id, mid, HOME, kb=kb_home(uid))
        elif sec == "user":
            run_action(uid, chat_id, "profile", None, mid=mid)
        elif sec == "owner":
            if _is_owner(uid):
                _edit_or_send(chat_id, mid, "👑 <b>ECLIPSE Owner Panel</b>", kb=kb_owner())
            else:
                _edit_or_send(chat_id, mid, "👑 <b>Informasi Owner</b>\nHubungi @%s untuk bantuan." % OWNER_USERNAME, kb=_back())
        elif sec == "donate":
            _edit_or_send(chat_id, mid, "☕ Terima kasih atas dukunganmu untuk ECLIPSE!", kb=_back())
        elif sec == "internet":
            _edit_or_send(chat_id, mid, "🌐 <b>Internet</b>\nPilih layanan internet:", kb=kb_internet())
        elif sec == "game":
            _edit_or_send(chat_id, mid, "<blockquote>🎮 <b>Game</b></blockquote>\nPilih permainan:", kb=kb_game())
        elif sec == "tools":
            if sub == "pw":
                _edit_or_send(chat_id, mid, "🔑 <b>Generator password</b>\nPilih panjangnya:",
                        kb=kb_pw())
            elif sub == "qr":
                _set_state(uid, "qr")
                _edit_or_send(chat_id, mid, ASK["qr"], kb=_back())
            elif sub == "conv":
                _edit_or_send(chat_id, mid, "🔤 <b>Konversi teks</b>\nPilih jenis konversinya:",
                        kb=kb_conv())
            else:
                _edit_or_send(chat_id, mid, "<blockquote>🛠️ <b>Tools</b></blockquote>\nPilih alatnya:", kb=kb_tools())
        elif sec == "ai":
            _edit_or_send(chat_id, mid, "<blockquote>🧠 <b>AI Tools</b></blockquote>\nPilih tugasnya:", kb=kb_ai())
        elif sec == "creative":
            _edit_or_send(chat_id, mid, "🖼️ <b>Kreatif</b>\nPilih jenis gambarnya:", kb=kb_creative())
        elif sec == "prem":
            _edit_or_send(chat_id, mid, "👑 <b>Premium</b>", kb=kb_prem())
        elif sec == "sec":
            _edit_or_send(chat_id, mid, "🔐 <b>Keamanan</b>", kb=kb_sec(uid))
        elif sec == "adm":
            if not security.is_admin(uid):
                _edit_or_send(chat_id, mid, "Khusus admin.", kb=_back())
            else:
                _edit_or_send(chat_id, mid, "🛡️ <b>Panel Admin</b>", kb=kb_adm())
        elif sec == "dl":
            _edit_or_send(chat_id, mid,
                    "📥 <b>Downloader</b>\n\nKirim link video (YouTube, TikTok, IG, FB, X, "
                    "atau link file .mp4/.mp3 langsung). Bot akan kasih pilihan resolusi/MP3.",
                    kb=kb_dl())
        return True

    # aksi
    act = parts[1] if len(parts) > 1 else ""
    val = parts[2] if len(parts) > 2 else ""

    if act == "inetsearch":
        _set_state(uid, "inetsearch")
        tg.say(chat_id, "🔎 Kirim kata kunci yang ingin dicari di Wikipedia.", kb=_back())
        return True
    if act == "define":
        _set_state(uid, "define")
        tg.say(chat_id, "📖 Kirim satu kata bahasa Inggris yang ingin dicari artinya.", kb=_back())
        return True
    if act == "ip":
        try:
            ip = internet.public_ip()
            tg.say(chat_id, "🌍 IP publik koneksi server bot: <code>%s</code>" % tg.e(ip), kb=kb_internet())
        except Exception as e:
            tg.say(chat_id, "❌ Gagal memeriksa IP: %s" % tg.e(str(e)[:150]), kb=kb_internet())
        return True
    if act == "dice":
        result = tg.api("sendDice", chat_id=chat_id, emoji="🎲")
        if not result:
            tg.say(chat_id, "🎲 Lempar dadu belum tersedia saat ini.", kb=kb_game())
        return True
    if act == "coin":
        tg.say(chat_id, game.coin(), kb=kb_game())
        return True
    if act == "guess":
        _set_state(uid, "guess", game.guess_start())
        tg.say(chat_id, "🧠 Aku sudah memilih angka 1–20. Tebak angkanya dengan mengirim satu angka!", kb=kb_game())
        return True
    if act == "pass" or act == "passn" or act == "passw":
        n = int(val or 16)
        mode = {"pass": "campur", "passn": "angka", "passw": "huruf"}[act]
        pw = tools.password(n, mode)
        label, score = tools.password_strength(pw)
        tg.say(chat_id, "🔑 <b>Password %d karakter</b>\n<code>%s</code>\n\nKekuatan: %s (%d/6)"
               % (n, tg.e(pw), label, score), kb=_back())
        store.log_event(uid, "password", "%d" % n)
        return True
    if act == "short":
        _set_state(uid, "short")
        tg.say(chat_id, ASK["short"], kb=_back())
        return True
    if act == "calc":
        _set_state(uid, "calc")
        tg.say(chat_id, ASK["calc"], kb=_back())
        return True
    if act == "search":
        _set_state(uid, "search")
        tg.say(chat_id, ASK["search"], kb=_back())
        return True
    if act == "fileinfo":
        _set_state(uid, "file")
        tg.say(chat_id, ASK["file"], kb=_back())
        return True
    if act == "apk":
        _set_state(uid, "apk")
        tg.say(chat_id, "📦 <b>APK / File Analyzer</b>\nKirim APK, DEX, SO, SMALI, SH, ZIP, atau file teks untuk pemeriksaan statis.\n\nAnalisis hanya membaca struktur dan metadata; tidak menjalankan file atau melewati lisensi/proteksi.", kb=_back())
        return True
    if act == "conv":
        _set_state(uid, "conv", val)
        tg.say(chat_id, "🔤 Kirim teksnya untuk <b>%s</b>:" % tg.e(val), kb=_back())
        return True
    if act == "tr" or act == "sum" or act == "code" or act == "art" or act == "brain" or act == "solve":
        _set_state(uid, "ai", act)
        tg.say(chat_id, ASK[act], kb=_back())
        return True
    if act == "vision":
        _set_state(uid, "vision")
        tg.say(chat_id, ASK["vision"], kb=_back())
        return True
    if act == "bg":
        _set_state(uid, "bg")
        tg.say(chat_id, ASK["bg"], kb=_back())
        return True
    if act == "img":
        kind = val or "imagine"
        _set_state(uid, "img", kind)
        tg.say(chat_id, "🎨 Kirim deskripsi untuk <b>%s</b>:" % tg.e(kind), kb=_back())
        return True
    if act == "profile":
        return run_action(uid, chat_id, "profile", None, mid)
    if act == "board":
        return run_action(uid, chat_id, "board", None, mid)
    if act == "hist":
        return run_action(uid, chat_id, "hist", None, mid)
    if act == "prem":
        return run_action(uid, chat_id, "prem", None, mid)
    if act == "secstatus":
        return run_action(uid, chat_id, "secstatus", None, mid)
    if act == "adm":
        return run_action(uid, chat_id, "adm_" + val, None, mid)
    if act == "dl":
        if val == "help":
            tg.say(chat_id,
                   "📥 <b>Cara unduh</b>\n\n1. Salin link video dari aplikasinya\n"
                   "2. Tempel &amp; kirim ke bot ini\n3. Pilih resolusi / MP3\n\n"
                   "Batas file Telegram 49 MB per kiriman.", kb=kb_dl())
        else:
            tg.say(chat_id, "Tinggal kirim link-nya ya 👇", kb=kb_dl())
        return True
    return True


def _static_file_report(path, name):
    """Analisis statis aman: hash, ukuran, tipe, dan daftar struktur arsip APK/ZIP."""
    size = os.path.getsize(path)
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    ext = os.path.splitext(name.lower())[1]
    lines = ["📦 <b>Static File Analysis</b>", "Nama: <code>%s</code>" % tg.e(name[:100]),
             "Ukuran: %.2f MB" % (size / 1048576.0), "SHA-256: <code>%s</code>" % digest.hexdigest(),
             "Ekstensi: <code>%s</code>" % tg.e(ext or "tanpa ekstensi")]
    if ext in (".apk", ".zip", ".jar") or zipfile.is_zipfile(path):
        try:
            with zipfile.ZipFile(path) as zf:
                names = zf.namelist()
                lines += ["Entri arsip: %d" % len(names),
                          "AndroidManifest.xml: %s" % ("ada" if "AndroidManifest.xml" in names else "tidak ada"),
                          "classes.dex: %s" % ("ada" if any(n.startswith("classes") and n.endswith(".dex") for n in names) else "tidak ada"),
                          "Native libraries: %d" % sum(1 for n in names if n.startswith("lib/") and n.endswith(".so")),
                          "Contoh isi arsip:"]
                lines.extend("• <code>%s</code>" % tg.e(n[:120]) for n in names[:25])
        except Exception as exc:
            lines.append("Arsip tidak dapat dibaca: %s" % tg.e(str(exc)[:120]))
    elif ext in (".sh", ".smali", ".txt", ".py", ".js", ".json", ".xml", ".java"):
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                sample = fh.read(6000)
            lines += ["Baris sampel: %d" % len(sample.splitlines()), "Cuplikan:", "<pre>%s</pre>" % tg.e(sample[:1800])]
        except Exception:
            lines.append("Konten teks tidak dapat dibaca.")
    else:
        lines.append("File biner: konten tidak dieksekusi. Pemeriksaan dibatasi pada metadata dan hash.")
    lines.append("\nCatatan: ini bukan pemindaian malware dan tidak membuka atau mengubah proteksi/lisensi aplikasi.")
    return "\n".join(lines)[:3900]


# ----------------------------------------------------- dokumen & gambar -----
def handle_document(uid, chat_id, mid, doc):
    name = doc.get("file_name") or "file"
    size = doc.get("file_size") or 0
    if not ai.ready() and not _is_text_doc(name):
        pass
    if size > 20 * 1024 * 1024:
        tg.say(chat_id, "❌ File kebesaran (maks 20 MB).", kb=_back())
        return True
    note = tg.say(chat_id, "📄 Mengunduh &amp; membaca <b>%s</b>…" % tg.e(name[:60]))
    nid = (note or {}).get("message_id")
    path, err = tg.fetch_file(doc.get("file_id"), 20)
    if not path:
        _edit_or_send(chat_id, nid, "❌ %s" % tg.e(err or "gagal unduh"), kb=_back())
        return True
    st = STATE.get(uid)
    analyzer_mode = bool(st and st.get("action") == "apk" and time.time() - st["ts"] <= STATE_TTL)
    if analyzer_mode:
        crack.LASTFILE[uid] = path
        _edit_or_send(chat_id, nid, _static_file_report(path, name),
                      kb=_kb([[_btn("🧠 Lanjut analisis + patch (AI)", "a|crkfile")], [_btn("⬅️ Menu", "m|home")]]))
        STATE.pop(uid, None)
        _edit_or_send(chat_id, nid, _static_file_report(path, name), kb=_back())
        store.log_event(uid, "static_file_analysis", name[:50])
        return True
    rep = tools.file_report(path, name)
    if rep["empty"]:
        _edit_or_send(chat_id, nid, "❌ Isi file tidak bisa dibaca (mungkin hasil scan/gambar).",
                kb=_back())
        return True
    body = ("📄 <b>%s</b>\n\nJenis: %s\nUkuran: %.1f KB\nBaris: %d · Kata: %d · Karakter: %d\n\n"
            "<b>Isi (awal):</b>\n<pre>%s</pre>") % (
        tg.e(name[:60]), tg.e(rep["kind"]), rep["size"] / 1024.0,
        rep["lines"], rep["words"], rep["chars"], tg.e(rep["head"][:2400]))
    _edit_or_send(chat_id, nid, body[:3900], kb=_back())
    store.log_event(uid, "file", name[:50])
    if ai.ready():
        note2 = tg.say(chat_id, "📝 Membuat ringkasan AI…")
        nid2 = (note2 or {}).get("message_id")
        out, e2 = ai.summarize(rep["head"] + ("\n...\n" + rep["tail"] if rep["tail"] else ""))
        if out:
            _edit_or_send(chat_id, nid2, "📝 <b>Ringkasan</b>\n\n%s" % tg.e(_cut(out, 3500)), kb=_back())
        else:
            _edit_or_send(chat_id, nid2, "⚠️ Ringkasan AI gagal: <code>%s</code>" % tg.e(str(e2)[:120]))
    return True


def _is_text_doc(name):
    return os.path.splitext(name)[1].lower() in (".txt", ".md", ".csv", ".pdf", ".docx", ".doc")


def handle_photo(uid, chat_id, mid, photos):
    st = STATE.get(uid)
    action = st["action"] if st and time.time() - st["ts"] <= STATE_TTL else None
    if st:
        STATE.pop(uid, None)

    if action == "bg":
        if not ai.REMOVEBG_KEY:
            tg.say(chat_id, "✂️ Fitur hapus background belum aktif.\n\n"
                            "Pemilik bot perlu mengisi <code>REMOVEBG_KEY</code> di "
                            "<code>ai_key.txt</code> (daftar gratis di remove.bg).", kb=_back())
            return True
        best = photos[-1]["file_id"]
        note = tg.say(chat_id, "✂️ Memproses…")
        nid = (note or {}).get("message_id")
        path, err = tg.fetch_file(best, 15)
        if not path:
            _edit_or_send(chat_id, nid, "❌ %s" % tg.e(err or "gagal unduh"))
            return True
        out, err2 = ai.remove_bg(path)
        if not out:
            _edit_or_send(chat_id, nid, "❌ Gagal: <code>%s</code>" % tg.e(str(err2)[:150]), kb=_back())
            return True
        tg.document(chat_id, out, "✂️ Background dihapus (PNG transparan)")
        _edit_or_send(chat_id, nid, "✅ Selesai.", kb=_back())
        return True

    if action == "vision" or True:
        # analisis gambar selalu tersedia lewat kirim foto
        if not ai.ready():
            tg.say(chat_id, _ai_off_text(), kb=_back())
            return True
        best = photos[-1]["file_id"]
        note = tg.say(chat_id, "🖼️ Menganalisis gambar…")
        nid = (note or {}).get("message_id")
        path, err = tg.fetch_file(best, 15)
        if not path:
            _edit_or_send(chat_id, nid, "❌ %s" % tg.e(err or "gagal unduh"))
            return True
        out, err2 = ai.vision(path)
        if not out:
            _edit_or_send(chat_id, nid, "❌ AI gagal: <code>%s</code>" % tg.e(str(err2)[:150]),
                    kb=_back())
            return True
        _edit_or_send(chat_id, nid, "🖼️ <b>Analisis gambar</b>\n\n%s" % tg.e(_cut(out, 3500)),
                kb=_back())
        store.bump(uid, "ai_calls")
        store.log_event(uid, "vision", "")
        return True


def start_text(uid):
    return ("👋 <b>Halo!</b> Aku bot serba-bisa: unduh video, tools, AI, dan gambar.\n\n"
            "Tekan tombol di bawah untuk mulai.")
