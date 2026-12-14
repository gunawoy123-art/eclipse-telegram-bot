# -*- coding: utf-8 -*-
"""Menu, perintah, dan routing fitur bot."""
import os
import re
import time
import html

import store
import security
from features import ai, tools, getkey, internet, game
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
        [_btn("📄 Analisis file", "a|fileinfo"), _btn("📥 Info link", "m|dl")],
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
        [_btn("🔑 Ambil Key", "a|getkey")],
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


def kb_rows(rows):
    """Bangun keyboard inline dari data rows modul getkey."""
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


def kb_getkey():
    return _kb([
        [{"text": "🔑 Buka Halaman Getkey", "url": getkey.url()}],
        [_btn("📋 Tempel Key", "a|keyin")],
        [_btn("👑 Status key", "a|keystatus"), _btn("⬅️ Menu", "m|home")],
    ])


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
    "👑 <b>Owner:</b> @%s\n"
    "⚙️ <b>Version:</b> V5 (V3 Menu)\n"
    "🟢 <b>Status:</b> Online\n\n"
    "🛠️ <b>Mode:</b> Multi-function\n\n"
    "<b>✨ Pilih kategori menu di bawah:</b>"
) % OWNER_USERNAME

HELP_TEXT = (
    "<b>📚 ECLIPSE — PUSAT BANTUAN</b>\n\n"
    "<b>Menu & akun</b>\n"
    "/start atau /menu — tampilkan menu utama\n"
    "/profile — profil dan statistik akun\n"
    "/leaderboard — papan peringkat\n"
    "/getkey — halaman pengambilan key premium\n"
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
    return ("⚙️ Fitur AI belum aktif.\n\n"
            "Pemilik bot perlu mengisi API key dulu di file <code>ai_key.txt</code> "
            "(atau env <code>AI_API_KEY</code>), lalu bot dijalankan ulang.\n\n"
            "Contoh isi ai_key.txt:\n"
            "<pre>AI_API_KEY=sk-xxxx\nAI_BASE_URL=https://api.openai.com/v1\n"
            "AI_MODEL=gpt-4o-mini\nIMAGE_MODEL=gpt-image-1</pre>")


# ---------------------------------------------------------------- action ----
def run_action(uid, chat_id, action, extra, mid=None, text=""):
    """Jalankan aksi yang tidak butuh input tambahan."""
    if action == "profile":
        u = store.get_user(uid) or {}
        prem = "🛡️ Admin" if security.is_admin(uid) else ("👑 Premium" if store.is_premium(uid) else "Gratis")
        until = store.premium_until(uid)
        if until > time.time():
            prem += " (s/d %s)" % getkey.pretty_until(until)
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
               "• Blacklist: %d user\n• Verifikasi user baru: ON\n"
               "• Log aktivitas: ON") % s["banned"]
        tg.say(chat_id, txt, kb=_back())
        return True

    if action == "adm_keys":
        if not security.is_admin(uid):
            tg.say(chat_id, "Khusus admin.", kb=_back())
            return True
        st = getkey.admin_stats()
        rows = store.key_list(10)
        out = ["🔑 <b>Kelola Key</b>\n\n"
               "Total key: %d\nSudah dipakai: %d\nPremium aktif: %d\n\n"
               "Link getkey: %s\nVPLink: %s\nGerbang: %s\nJeda: %d detik\n"
               "Durasi per key: %d jam\nVerifikasi API: %s\n\n"
               "<b>Perintah:</b>\n"
               "/setgetkey &lt;url&gt; — ganti link getkey\n"
               "/setvplink &lt;url&gt; — ganti shortlink gerbang (/setvplink off)\n"
               "/gate on|off — aktif/nonaktifkan captcha+vplink\n"
               "/setwait &lt;detik&gt; — jeda minimum setelah captcha\n"
               "/setkeydur &lt;jam&gt; — durasi premium per key\n"
               "/keyapi &lt;url&gt; — endpoint verifikasi ({key}), /keyapi off\n"
               "/keygen &lt;jumlah&gt; — buat key batch (buat stok)\n"
               "/keylist — 10 key terakhir\n"
               "/keydel &lt;key&gt; — hapus key"
               % (st["total"], st["used"], st["active"], tg.e(getkey.url()),
                  tg.e(getkey.vplink() or "belum diset"),
                  "AKTIF" if getkey.gate_on() else "nonaktif", getkey.wait_seconds(),
                  getkey.hours(), tg.e(getkey.verify_api() or "belum diset"))]
        if rows:
            out.append("\n<b>Terakhir:</b>")
            for r in rows[:10]:
                stat = "✅ dipakai" if r.get("used_by") else "○ belum"
                out.append("<code>%s</code> · %s" % (tg.e(r["key"]), stat))
        tg.say(chat_id, "\n".join(out)[:3900], kb=_back())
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
        tg.edit(chat_id, nid, "❌ Gagal membuat gambar: <code>%s</code>" % tg.e(str(err)[:200]),
                kb=_back())
        return True
    tg.photo(chat_id, path, caption="🎨 <b>%s</b>\n<i>%s</i>" % (
        kind.capitalize(), tg.e(prompt[:200])))
    tg.edit(chat_id, nid, "✅ Gambar selesai.", kb=_back())
    store.add_history(uid, "image:" + kind, prompt, "[gambar]")
    store.log_event(uid, "image", kind)
    return True


def do_ai(uid, chat_id, kind, text):
    if not ai.ready():
        tg.say(chat_id, _ai_off_text(), kb=_back())
        return True
    tokens = _ai_limits(uid)
    note = tg.say(chat_id, "⏳ Memproses…")
    nid = (note or {}).get("message_id")
    fn = {
        "tr": lambda: ai.translate(text),
        "sum": lambda: ai.summarize(text),
        "code": lambda: ai.code(text),
        "art": lambda: ai.article(text),
        "brain": lambda: ai.brainstorm(text),
        "solve": lambda: ai.solve(text),
    }.get(kind)
    if not fn:
        return False
    out, err = fn()
    store.bump(uid, "ai_calls")
    if not out:
        if err == "no_key":
            tg.edit(chat_id, nid, _ai_off_text(), kb=_back())
        else:
            tg.edit(chat_id, nid, "❌ AI gagal menjawab: <code>%s</code>" % tg.e(str(err)[:200]),
                    kb=_back())
        return True
    # potong per bagian agar aman di Telegram
    label = {"tr": "🌐 Terjemahan", "sum": "📝 Ringkasan", "code": "💻 Coding",
             "art": "📰 Artikel", "brain": "💡 Ide", "solve": "🧩 Penyelesaian"}[kind]
    body = _cut(out, tokens * 2)
    tg.edit(chat_id, nid, "%s\n\n%s" % (label, tg.e(body)), kb=_back())
    store.add_history(uid, label, text[:400], body[:800])
    store.log_event(uid, "ai_" + kind, text[:60])
    return True


# ------------------------------------------------------------ perintah ------
def handle_command(uid, chat_id, mid, text):
    low = text.lower()
    cmd, _, rest = low.partition(" ")
    rest_orig = text[len(cmd):].strip()

    if cmd in ("/menu", "/start"):
        if rest_orig.strip().lower() in ("getkey", "key"):
            kind, txt, rows = getkey.screen(uid)
            tg.say(chat_id, txt, kb=kb_rows(rows), reply_to=mid)
            return True
        if os.path.isfile(MENU_VIDEO):
            if not tg.video(chat_id, MENU_VIDEO, caption=HOME, kb=kb_home(uid), reply_to=mid):
                tg.say(chat_id, HOME, kb=kb_home(uid), reply_to=mid)
        else:
            tg.say(chat_id, HOME, kb=kb_home(uid), reply_to=mid)
        return True
    if cmd == "/help":
        tg.say(chat_id, HELP_TEXT, kb=kb_home(uid), reply_to=mid)
        return True
    if cmd in ("/getkey", "/ambilkey", "/key"):
        if cmd == "/key" and rest_orig:
            ok, msg = getkey.redeem(uid, rest_orig)
            if ok:
                tg.say(chat_id, msg, kb=_back(), reply_to=mid)
            else:
                kind, txt, rows = getkey.screen(uid)
                tg.say(chat_id, msg + "\n\n" + txt, kb=kb_rows(rows), reply_to=mid)
            return True
        kind, txt, rows = getkey.screen(uid)
        tg.say(chat_id, txt, kb=kb_rows(rows), reply_to=mid)
        return True
    if cmd in ("/setgetkey", "/setvplink", "/gate", "/setkeydur", "/setwait",
               "/keyapi", "/keygen", "/keylist", "/keydel"):
        return admin_key_command(uid, chat_id, mid, cmd, rest_orig)
    if cmd == "/tools":
        tg.say(chat_id, "🛠️ <b>Tools</b>\nPilih alatnya:", kb=kb_tools(), reply_to=mid)
        return True
    if cmd == "/internet":
        tg.say(chat_id, "🌐 <b>Internet</b>\nPilih layanan:", kb=kb_internet(), reply_to=mid)
        return True
    if cmd == "/game":
        tg.say(chat_id, "🎮 <b>Game</b>\nPilih permainan:", kb=kb_game(), reply_to=mid)
        return True
    if cmd == "/creative":
        tg.say(chat_id, "🖼️ <b>Kreatif</b>\nPilih:", kb=kb_creative(), reply_to=mid)
        return True
    if cmd == "/ai":
        tg.say(chat_id, "🧠 <b>AI Tools</b>\nPilih tugasnya:", kb=kb_ai(), reply_to=mid)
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


def admin_key_command(uid, chat_id, mid, cmd, rest):
    if not security.is_admin(uid):
        tg.say(chat_id, "Khusus admin.", reply_to=mid)
        return True
    val = (rest or "").strip()
    if cmd == "/setgetkey":
        if not val.startswith("http"):
            tg.say(chat_id, "Pakai: <code>/setgetkey https://aincradmod.com/getkey</code>",
                   reply_to=mid)
            return True
        getkey.set_url(val)
        tg.say(chat_id, "✅ Link getkey diganti:\n%s" % tg.e(getkey.url()), reply_to=mid)
        return True
    if cmd == "/setkeydur":
        if not val.isdigit():
            tg.say(chat_id, "Pakai: <code>/setkeydur 24</code> (jam)", reply_to=mid)
            return True
        getkey.set_hours(int(val))
        tg.say(chat_id, "✅ Satu key sekarang = %d jam premium." % getkey.hours(), reply_to=mid)
        return True
    if cmd == "/setvplink":
        if val.lower() in ("off", "hapus", "0", "-"):
            getkey.set_vplink("")
            tg.say(chat_id, "✅ VPLink dimatikan. Alur jadi: captcha → key.", reply_to=mid)
            return True
        if not val.startswith("http"):
            tg.say(chat_id, "Pakai: <code>/setvplink https://shortlink-kamu.com/abc</code>\n"
                            "Atau <code>/setvplink off</code>.", reply_to=mid)
            return True
        getkey.set_vplink(val)
        tg.say(chat_id, "✅ VPLink gerbang diset:\n%s" % tg.e(getkey.vplink()), reply_to=mid)
        return True
    if cmd == "/gate":
        if val.lower() in ("on", "1", "aktif"):
            getkey.set_gate(True)
            tg.say(chat_id, "✅ Gerbang keamanan AKTIF — alur: captcha → vplink → key.",
                   reply_to=mid)
        elif val.lower() in ("off", "0", "mati"):
            getkey.set_gate(False)
            tg.say(chat_id, "✅ Gerbang keamanan NONAKTIF — user langsung bisa tempel key.",
                   reply_to=mid)
        else:
            tg.say(chat_id, "Pakai: <code>/gate on</code> atau <code>/gate off</code>",
                   reply_to=mid)
        return True
    if cmd == "/setwait":
        if not val.isdigit():
            tg.say(chat_id, "Pakai: <code>/setwait 5</code> (detik minimum sebelum lanjut)",
                   reply_to=mid)
            return True
        getkey.set_wait(int(val))
        tg.say(chat_id, "✅ Jeda minimum setelah captcha: %d detik." % getkey.wait_seconds(),
               reply_to=mid)
        return True
    if cmd == "/keyapi":
        if val.lower() in ("off", "hapus", "0", "-"):
            getkey.set_verify_api("")
            tg.say(chat_id, "✅ Verifikasi API dimatikan (key valid format langsung diterima).",
                   reply_to=mid)
            return True
        if not val.startswith("http"):
            tg.say(chat_id, "Pakai: <code>/keyapi https://situs.com/api/verify?key={key}</code>\n"
                            "Atau <code>/keyapi off</code>.", reply_to=mid)
            return True
        getkey.set_verify_api(val)
        tg.say(chat_id, "✅ Verifikasi key lewat API diset:\n<code>%s</code>"
               % tg.e(getkey.verify_api()), reply_to=mid)
        return True
    if cmd == "/keygen":
        n = int(val) if val.isdigit() else 10
        keys = getkey.gen_keys(n)
        tg.say(chat_id, "🔑 <b>%d key baru</b>\n\n%s\n\nTempel daftar ini ke stok getkey kamu."
               % (len(keys), tg.e("\n".join(keys))), reply_to=mid)
        return True
    if cmd == "/keylist":
        rows = store.key_list(15)
        if not rows:
            tg.say(chat_id, "Belum ada key.", reply_to=mid)
            return True
        out = ["🔑 <b>Key terakhir</b>\n"]
        for r in rows:
            stat = "dipakai %s" % r["used_by"] if r.get("used_by") else "belum"
            out.append("<code>%s</code> · %s" % (tg.e(r["key"]), stat))
        tg.say(chat_id, "\n".join(out), reply_to=mid)
        return True
    if cmd == "/keydel":
        if not val:
            tg.say(chat_id, "Pakai: <code>/keydel KODE-KEY</code>", reply_to=mid)
            return True
        store.key_del(getkey.normalize(val))
        tg.say(chat_id, "🗑 Key dihapus.", reply_to=mid)
        return True
    return True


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
        tg.edit(chat_id, nid, "❌ Tidak ada hasil untuk: <i>%s</i>\n<code>%s</code>"
                % (tg.e(q[:100]), tg.e(str(src)[:120])), kb=_back())
        return True
    out = ["🔎 <b>Hasil: %s</b>  <i>(%s)</i>\n" % (tg.e(q[:80]), tg.e(src))]
    for i, r in enumerate(res[:6], 1):
        out.append("%d. <a href=\"%s\">%s</a>\n%s\n" % (
            i, html.escape(r["link"], quote=True), tg.e(r["title"][:90]),
            tg.e((r["snippet"] or "")[:180])))
    tg.edit(chat_id, nid, "\n".join(out)[:3900], kb=_back())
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

    if act == "key":
        ok, msg = getkey.redeem(uid, text)
        tg.say(chat_id, msg, kb=kb_getkey() if ok else _back())
        return True
    extra = st.get("extra")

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
    """Return True kalau sudah ditangani di sini."""
    if text.startswith("/"):
        if handle_command(uid, chat_id, mid, text):
            return True
        return False        # /mp3, /audio diteruskan ke handler downloader

    st = STATE.get(uid)
    if st and time.time() - st["ts"] <= STATE_TTL:
        STATE.pop(uid, None)
        if handle_state(uid, chat_id, mid, st, text):
            return True
    elif st:
        STATE.pop(uid, None)

    if URL_RE.search(text):
        return False        # biar handler downloader yang urus

    cand = getkey.normalize(text)
    if (len(cand) >= 8 and getkey.KEY_RE.match(cand)
            and ("-" in cand or "_" in cand or len(cand) >= 16)):
        ok, msg = getkey.redeem(uid, cand)
        tg.say(chat_id, msg, kb=kb_getkey() if ok else _back(), reply_to=mid)
        return True

    tg.say(chat_id, "Itu bukan link. Kirim link video untuk diunduh, atau pilih menu di bawah 👇",
           kb=kb_home(uid), reply_to=mid)
    return True


def handle_callback(uid, chat_id, mid, data, cb_id):
    """Return True kalau callback ditangani modul ini."""
    if data.startswith("ver|"):
        if data == "ver|ok":
            security.verify(uid)
            tg.api("answerCallbackQuery", callback_query_id=cb_id, text="✅ Terverifikasi")
            tg.say(chat_id, "✅ Terverifikasi! Selamat datang.\n\n" + HOME, kb=kb_home(uid))
        return True

    if data.startswith("g|"):
        gp = data.split("|")
        step = gp[1] if len(gp) > 1 else ""
        if step == "cap":
            res = getkey.answer_captcha(uid, gp[2] if len(gp) > 2 else "")
            if res == "ok":
                tg.api("answerCallbackQuery", callback_query_id=cb_id,
                       text="✅ Benar, lanjut ke langkah berikutnya")
                kind, txt, rows = getkey.screen(uid)
                tg.edit(chat_id, mid, txt, kb=kb_rows(rows))
            elif res == "wrong":
                tg.api("answerCallbackQuery", callback_query_id=cb_id,
                       text="❌ Salah, coba lagi", show_alert=True)
            else:
                tg.api("answerCallbackQuery", callback_query_id=cb_id,
                       text="⌛ Sesi habis, soal baru dibuat", show_alert=True)
                kind, txt, rows = getkey.screen(uid)
                tg.edit(chat_id, mid, txt, kb=kb_rows(rows))
            return True
        if step == "vpok":
            res = getkey.confirm_vplink(uid)
            if res == "ok":
                tg.api("answerCallbackQuery", callback_query_id=cb_id, text="✅ Lanjut")
                kind, txt, rows = getkey.screen(uid)
                tg.edit(chat_id, mid, txt, kb=kb_rows(rows))
            elif res == "wait":
                st = store.gate_get(uid) or {}
                left = getkey.wait_seconds() - (int(time.time()) - int(st.get("at") or 0))
                tg.api("answerCallbackQuery", callback_query_id=cb_id,
                       text="Tunggu %d detik lagi ya (buka dulu vplink-nya)" % max(1, left),
                       show_alert=True)
            else:
                tg.api("answerCallbackQuery", callback_query_id=cb_id,
                       text="⌛ Sesi habis, mulai ulang", show_alert=True)
                kind, txt, rows = getkey.screen(uid)
                tg.edit(chat_id, mid, txt, kb=kb_rows(rows))
            return True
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
            tg.edit(chat_id, mid, HOME, kb=kb_home(uid))
        elif sec == "homeinfo":
            tg.edit(chat_id, mid, HOME, kb=kb_home(uid))
        elif sec == "user":
            run_action(uid, chat_id, "profile", None, mid=mid)
        elif sec == "owner":
            if security.is_admin(uid):
                tg.edit(chat_id, mid, "👑 <b>Owner Panel</b>", kb=kb_adm())
            else:
                tg.edit(chat_id, mid, "👑 <b>Informasi Owner</b>\nHubungi @%s untuk bantuan." % OWNER_USERNAME, kb=_back())
        elif sec == "donate":
            tg.edit(chat_id, mid, "☕ Terima kasih atas dukunganmu untuk ECLIPSE!", kb=_back())
        elif sec == "internet":
            tg.edit(chat_id, mid, "🌐 <b>Internet</b>\nPilih layanan internet:", kb=kb_internet())
        elif sec == "game":
            tg.edit(chat_id, mid, "🎮 <b>Game</b>\nPilih permainan:", kb=kb_game())
        elif sec == "tools":
            if sub == "pw":
                tg.edit(chat_id, mid, "🔑 <b>Generator password</b>\nPilih panjangnya:",
                        kb=kb_pw())
            elif sub == "qr":
                _set_state(uid, "qr")
                tg.edit(chat_id, mid, ASK["qr"], kb=_back())
            elif sub == "conv":
                tg.edit(chat_id, mid, "🔤 <b>Konversi teks</b>\nPilih jenis konversinya:",
                        kb=kb_conv())
            else:
                tg.edit(chat_id, mid, "🛠️ <b>Tools</b>\nPilih alatnya:", kb=kb_tools())
        elif sec == "ai":
            tg.edit(chat_id, mid, "🧠 <b>AI Tools</b>\nPilih tugasnya:", kb=kb_ai())
        elif sec == "creative":
            tg.edit(chat_id, mid, "🖼️ <b>Kreatif</b>\nPilih jenis gambarnya:", kb=kb_creative())
        elif sec == "prem":
            tg.edit(chat_id, mid, "👑 <b>Premium</b>", kb=kb_prem())
        elif sec == "sec":
            tg.edit(chat_id, mid, "🔐 <b>Keamanan</b>", kb=kb_sec(uid))
        elif sec == "adm":
            if not security.is_admin(uid):
                tg.edit(chat_id, mid, "Khusus admin.", kb=_back())
            else:
                tg.edit(chat_id, mid, "🛡️ <b>Panel Admin</b>", kb=kb_adm())
        elif sec == "dl":
            tg.edit(chat_id, mid,
                    "📥 <b>Downloader</b>\n\nKirim link video (YouTube, TikTok, IG, FB, X, "
                    "atau link file .mp4/.mp3 langsung). Bot akan kasih pilihan resolusi/MP3.",
                    kb=kb_dl())
        return True

    # aksi
    act = parts[1] if len(parts) > 1 else ""
    val = parts[2] if len(parts) > 2 else ""

    if act in ("getkey", "keyin", "keystatus"):
        if act == "getkey":
            kind, txt, rows = getkey.screen(uid)
            tg.edit(chat_id, mid, txt, kb=kb_rows(rows))
        elif act == "keyin":
            if not getkey.gate_passed(uid) and not security.is_admin(uid):
                kind, txt, rows = getkey.screen(uid)
                tg.edit(chat_id, mid, "🔐 Selesaikan dulu langkahnya ya.\n\n" + txt,
                        kb=kb_rows(rows))
                return True
            _set_state(uid, "key")
            tg.say(chat_id, "🔑 Tempel key kamu di sini ya.\n"
                            "Contoh: <code>ECL-XXXX-XXXX-XXXX</code>", kb=kb_getkey())
        else:
            tg.say(chat_id, getkey.status_text(uid),
                   kb=kb_getkey() if getkey.gate_passed(uid) else _back())
        return True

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
        tg.edit(chat_id, nid, "❌ %s" % tg.e(err or "gagal unduh"), kb=_back())
        return True
    rep = tools.file_report(path, name)
    if rep["empty"]:
        tg.edit(chat_id, nid, "❌ Isi file tidak bisa dibaca (mungkin hasil scan/gambar).",
                kb=_back())
        return True
    body = ("📄 <b>%s</b>\n\nJenis: %s\nUkuran: %.1f KB\nBaris: %d · Kata: %d · Karakter: %d\n\n"
            "<b>Isi (awal):</b>\n<pre>%s</pre>") % (
        tg.e(name[:60]), tg.e(rep["kind"]), rep["size"] / 1024.0,
        rep["lines"], rep["words"], rep["chars"], tg.e(rep["head"][:2400]))
    tg.edit(chat_id, nid, body[:3900], kb=_back())
    store.log_event(uid, "file", name[:50])
    if ai.ready():
        note2 = tg.say(chat_id, "📝 Membuat ringkasan AI…")
        nid2 = (note2 or {}).get("message_id")
        out, e2 = ai.summarize(rep["head"] + ("\n...\n" + rep["tail"] if rep["tail"] else ""))
        if out:
            tg.edit(chat_id, nid2, "📝 <b>Ringkasan</b>\n\n%s" % tg.e(_cut(out, 3500)), kb=_back())
        else:
            tg.edit(chat_id, nid2, "⚠️ Ringkasan AI gagal: <code>%s</code>" % tg.e(str(e2)[:120]))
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
            tg.edit(chat_id, nid, "❌ %s" % tg.e(err or "gagal unduh"))
            return True
        out, err2 = ai.remove_bg(path)
        if not out:
            tg.edit(chat_id, nid, "❌ Gagal: <code>%s</code>" % tg.e(str(err2)[:150]), kb=_back())
            return True
        tg.document(chat_id, out, "✂️ Background dihapus (PNG transparan)")
        tg.edit(chat_id, nid, "✅ Selesai.", kb=_back())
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
            tg.edit(chat_id, nid, "❌ %s" % tg.e(err or "gagal unduh"))
            return True
        out, err2 = ai.vision(path)
        if not out:
            tg.edit(chat_id, nid, "❌ AI gagal: <code>%s</code>" % tg.e(str(err2)[:150]),
                    kb=_back())
            return True
        tg.edit(chat_id, nid, "🖼️ <b>Analisis gambar</b>\n\n%s" % tg.e(_cut(out, 3500)),
                kb=_back())
        store.bump(uid, "ai_calls")
        store.log_event(uid, "vision", "")
        return True


def start_text(uid):
    return ("👋 <b>Halo!</b> Aku bot serba-bisa: unduh video, tools, AI, dan gambar.\n\n"
            "Tekan tombol di bawah untuk mulai.")
