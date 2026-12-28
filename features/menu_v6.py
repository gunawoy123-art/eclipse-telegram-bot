# -*- coding: utf-8 -*-
"""ECLIPSE — Menu V6 (ROOT + semua panel).

Modul ini hanya mengurus teks, keyboard, dan routing callback/menu.
Semua eksekusi fitur ada di features/menu_toolz.py.
"""
import os
import re
import time
import html

import store
import security
from features.tgapi import tg
from features import menu_toolz as toolz

OWNER_USERNAME = (os.getenv("OWNER_USERNAME") or "Gurih_e").lstrip("@")
BOOT_TS = time.time()
try:
    store.set_setting("boot_ts_v6", int(BOOT_TS))
except Exception:
    pass

_LAT = {"ts": 0.0, "ms": None}


def e(s):
    return html.escape(str(s or ""), quote=False)


def btn(text, data):
    return {"text": text, "callback_data": data}


def kb(rows):
    return {"inline_keyboard": rows}


# ------------------------------------------------------------ statistik ----
def latency_ms():
    if time.time() - _LAT["ts"] < 20 and _LAT["ms"] is not None:
        return _LAT["ms"]
    t = time.time()
    try:
        r = tg.api("getMe")
    except Exception:
        r = None
    ms = int((time.time() - t) * 1000) if r else None
    _LAT["ts"] = time.time()
    _LAT["ms"] = ms
    return ms


def uptime_str():
    s = int(max(0, time.time() - BOOT_TS))
    d, s = divmod(s, 86400)
    h, s = divmod(s, 3600)
    m, s = divmod(s, 60)
    if d:
        return "%dd %dh %dm" % (d, h, m)
    if h:
        return "%dh %dm" % (h, m)
    return "%dm %ds" % (m, s)


def user_count():
    r = store.query("SELECT COUNT(*) AS n FROM users", fetch="one") or {}
    return int(r.get("n") or 0)


def user_status(uid):
    if security.is_admin(uid):
        return "Admin"
    if store.is_premium(uid):
        return "Raja"
    return "Gratis"


def _user_label(uid):
    u = store.get_user(uid) or {}
    uname = (u.get("username") or "").strip()
    if uname:
        return "@" + uname
    return u.get("first_name") or ("User %s" % uid)


# --------------------------------------------------------------- menu ------
MENUS = {}


def M(key, title, rows, parent="root"):
    MENUS[key] = {"title": title, "rows": rows, "parent": parent}


# ROOT
M("main", "🏠 <b>MAIN</b>\n<i>Pilih salah satu:</i>", [
    [("🎯 Ringkasan", "act:main:sum")],
    [("🚀 Quick actions", "act:main:quick")],
    [("📰 Info", "act:main:info"), ("🏆 Leaderboard", "act:main:board")],
])

# TOOLS
M("tools", "🛠 <b>TOOLS</b>\n<i>Pilih kategori alat:</i>", [
    [("🔍 Search", "m:tools:search"), ("📥 Download", "m:tools:download")],
    [("📊 Analisis", "m:tools:analisis"), ("🔄 Convert", "m:tools:convert")],
    [("🖼 Image", "m:tools:image"), ("📝 Text", "m:tools:text")],
    [("🔐 Crypto", "m:tools:crypto"), ("🌐 Network", "m:tools:network")],
    [("👀 Informasi Game", "m:tools:game"), ("💻 Dev", "m:tools:dev")],
])

M("tools:search", "🔍 <b>SEARCH</b>\n<i>Pilih mesin pencari:</i>", [
    [("Google", "act:search:google"), ("Bing", "act:search:bing")],
    [("DuckDuckGo", "act:search:ddg"), ("YouTube", "act:search:yt")],
    [("Wikipedia", "act:search:wiki"), ("GitHub", "act:search:gh")],
    [("Stack Overflow", "act:search:so"), ("Image search", "act:search:img")],
], parent="tools")

M("tools:download", "📥 <b>DOWNLOAD</b>\n<i>Pilih platform:</i>", [
    [("TikTok (no watermark)", "act:dl:tiktok")],
    [("Instagram (photo / reel / story)", "act:dl:instagram")],
    [("YouTube (video / audio / sub)", "act:dl:youtube")],
    [("Twitter / X", "act:dl:twitter"), ("Facebook", "act:dl:facebook")],
    [("Spotify (track / playlist)", "act:dl:spotify"), ("SoundCloud", "act:dl:soundcloud")],
    [("Pixiv", "act:dl:pixiv"), ("Reddit", "act:dl:reddit")],
    [("Pinterest", "act:dl:pinterest")],
    [("🔎 auto-detect", "act:dl:auto")],
], parent="tools")

M("tools:analisis", "📊 <b>ANALISIS</b>\n<i>Pilih jenis pemeriksaan:</i>", [
    [("🔎 Pengecekan (file / zip / sh / apk)", "act:anal:check")],
    [("🚦 Tingkat bahaya", "act:anal:level")],
    [("🔦 Cari isi file", "act:anal:find")],
], parent="tools")

M("tools:convert", "🔄 <b>CONVERT</b>\n<i>Pilih konversi:</i>", [
    [("Video → MP3", "act:conv:v2mp3"), ("Video → GIF", "act:conv:v2gif")],
    [("Image → PDF", "act:conv:img2pdf"), ("PDF → Image", "act:conv:pdf2img")],
    [("HEIC → JPG", "act:conv:heic2jpg"), ("DOCX → PDF", "act:conv:docx2pdf")],
    [("🎵 Audio convert", "act:conv:audio")],
], parent="tools")

M("tools:image", "🖼 <b>IMAGE</b>\n<i>Pilih aksi gambar:</i>", [
    [("Resize", "act:img:resize"), ("Compress", "act:img:compress")],
    [("Crop", "act:img:crop"), ("Watermark", "act:img:watermark")],
    [("OCR", "act:img:ocr"), ("Reverse image search", "act:img:reverse")],
    [("Rotate", "act:img:rotate"), ("Filter", "act:img:filter")],
], parent="tools")

M("tools:text", "📝 <b>TEXT</b>\n<i>Pilih alat teks:</i>", [
    [("OCR dari PDF", "act:text:pdfocr")],
    [("Translate", "act:text:translate"), ("Summarize", "act:text:summarize")],
    [("Base64 encode/decode", "act:text:b64"), ("Hash (MD5 / SHA1 / SHA256)", "act:text:hash")],
    [("Regex test", "act:text:regex"), ("JSON format", "act:text:json")],
    [("Diff", "act:text:diff")],
], parent="tools")

M("tools:crypto", "🔐 <b>CRYPTO</b>\n<i>Pilih alat crypto:</i>", [
    [("MD5 / SHA", "act:crypto:hash"), ("AES enc/dec", "act:crypto:aes")],
    [("Base64 / Base32", "act:crypto:b64"), ("JWT decode", "act:crypto:jwt")],
    [("URL enc/dec", "act:crypto:url")],
], parent="tools")

M("tools:network", "🌐 <b>NETWORK</b>\n<i>Pilih alat jaringan:</i>", [
    [("DNS lookup", "act:net:dns"), ("WHOIS", "act:net:whois")],
    [("IP info", "act:net:ip"), ("Port check", "act:net:port")],
    [("Ping", "act:net:ping"), ("Traceroute", "act:net:trace")],
    [("SSL check", "act:net:ssl")],
], parent="tools")

M("tools:game", "👀 <b>INFORMASI GAME</b>\n<i>Pilih game:</i>", [
    [("Mobile Legends", "act:game:ml")],
    [("Free Fire", "act:game:ff")],
    [("Blood Strike", "act:game:bs")],
], parent="tools")

M("tools:dev", "💻 <b>DEV</b>\n<i>Pilih alat developer:</i>", [
    [("JSON", "act:dev:json"), ("YAML", "act:dev:yaml")],
    [("XML", "act:dev:xml"), ("SQL format", "act:dev:sql")],
    [("Regex", "act:dev:regex"), ("UUID", "act:dev:uuid")],
    [("Timestamp", "act:dev:ts")],
], parent="tools")

# BYPASS
M("bypass", "🔓 <b>BYPASS</b>\n<i>Pilih kategori bypass:</i>", [
    [("🔗 Shortener", "m:bypass:short"), ("📄 File-host", "m:bypass:filehost")],
    [("🎬 Video-link", "m:bypass:videolink"), ("🛡 Ad-strip", "m:bypass:adstrip")],
    [("🌐 Mirror / proxy", "m:bypass:mirror")],
])

M("bypass:short", "🔗 <b>SHORTENER BYPASS</b>\n<i>Pilih jenis link:</i>", [
    [("bit.ly", "act:bypass:short:bitly"), ("adf.ly", "act:bypass:short:adfly")],
    [("s.id / safelinku", "act:bypass:short:sid"), ("linkvertise", "act:bypass:short:linkvertise")],
    [("ouo.io", "act:bypass:short:ouo"), ("tny.im", "act:bypass:short:tny")],
    [("sub2unlock / sub2get", "act:bypass:short:sub2")],
    [("🔎 auto-detect (paste URL apa saja)", "act:bypass:short:auto")],
], parent="bypass")

M("bypass:filehost", "📄 <b>FILE-HOST</b>\n<i>Pilih host:</i>", [
    [("MediaFire direct link", "act:bypass:filehost:mediafire")],
    [("Google Drive (view → direct)", "act:bypass:filehost:gdrive")],
    [("Dropbox direct", "act:bypass:filehost:dropbox")],
    [("Zippyshare-style", "act:bypass:filehost:zippy")],
    [("🔎 auto-detect", "act:bypass:filehost:auto")],
], parent="bypass")

M("bypass:videolink", "🎬 <b>VIDEO-LINK</b>\n<i>Pilih jenis link:</i>", [
    [("YouTube region / age bypass", "act:bypass:videolink:yt")],
    [("TikTok signed → raw", "act:bypass:videolink:tiktok")],
    [("Instagram media extract", "act:bypass:videolink:ig")],
    [("🔎 auto-detect", "act:bypass:videolink:auto")],
], parent="bypass")

M("bypass:adstrip", "🛡 <b>AD-STRIP</b>\n<i>Pilih aksi:</i>", [
    [("Redirect chain resolver", "act:bypass:adstrip:chain")],
    [("Remove UTM / fbclid / gclid", "act:bypass:adstrip:utm")],
    [("Unshorten only (no fetch)", "act:bypass:adstrip:unshort")],
    [("Strip meta-refresh", "act:bypass:adstrip:meta")],
], parent="bypass")

M("bypass:mirror", "🌐 <b>MIRROR / PROXY</b>\n<i>Pilih layanan:</i>", [
    [("Wayback snapshot", "act:bypass:mirror:wayback")],
    [("Google cache", "act:bypass:mirror:gcache")],
    [("12ft.io (paywall)", "act:bypass:mirror:12ft")],
    [("archive.today", "act:bypass:mirror:archive")],
], parent="bypass")

# GROUP
M("group", "👥 <b>GROUP</b>\n<i>Pilih pengaturan grup:</i>", [
    [("🎯 Pilih grup", "act:group:pick")],
    [("👋 Welcome", "m:group:welcome"), ("📜 Rules", "m:group:rules")],
    [("🛡 Anti", "m:group:anti"), ("🔨 Moderasi", "act:group:mod:menu")],
    [("🏷 Tags", "m:group:tags"), ("⚙️ Custom cmd", "m:group:custom")],
    [("📊 Stat grup", "m:group:stats")],
])

M("group:welcome", "👋 <b>WELCOME</b>\n<i>Atur pesan sambutan:</i>", [
    [("✏️ Set welcome", "act:group:welcome:set"), ("✏️ Set leave", "act:group:welcome:leave")],
    [("📋 Template", "act:group:welcome:template"), ("🧪 Test", "act:group:welcome:test")],
], parent="group")

M("group:rules", "📜 <b>RULES</b>\n<i>Atur aturan grup:</i>", [
    [("✏️ Set rules", "act:group:rules:set"), ("👀 Lihat rules", "act:group:rules:view")],
], parent="group")

M("group:anti", "🛡 <b>ANTI</b>\n<i>Tekan untuk on/off:</i>", [
    [("Anti-link", "act:group:anti:antilink"), ("Anti-spam", "act:group:anti:antispam")],
    [("Anti-flood", "act:group:anti:antiflood"), ("Anti-forward", "act:group:anti:antiforward")],
    [("Anti-bot", "act:group:anti:antibot"), ("Anti-media", "act:group:anti:antimedia")],
], parent="group")

M("group:mod", "🔨 <b>MODERASI</b>\n<i>Pilih aksi moderasi:</i>", [
    [("Kick", "act:group:mod:kick"), ("Ban", "act:group:mod:ban")],
    [("Mute", "act:group:mod:mute"), ("Warn", "act:group:mod:warn")],
    [("Pin", "act:group:mod:pin"), ("Unpin", "act:group:mod:unpin")],
], parent="group")

M("group:tags", "🏷 <b>TAGS</b>\n<i>Perintah tag di grup:</i>", [
    [("/tag", "act:group:tags:tag"), ("/all", "act:group:tags:all")],
    [("taglist", "act:group:tags:list")],
], parent="group")

M("group:custom", "⚙️ <b>CUSTOM CMD</b>\n<i>Perintah custom grup:</i>", [
    [("➕ add", "act:group:custom:add"), ("✏️ edit", "act:group:custom:edit")],
    [("🗑 delete", "act:group:custom:del")],
], parent="group")

M("group:stats", "📊 <b>STAT GRUP</b>\n<i>Statistik grup:</i>", [
    [("👥 Member count", "act:group:stats:count"), ("🏆 Top active", "act:group:stats:top")],
    [("🆕 Recent join", "act:group:stats:join")],
], parent="group")

# USER
M("user", "👤 <b>USER</b>\n<i>Pilih menu user:</i>", [
    [("👤 Profil", "m:user:profile"), ("💎 Tier", "m:user:tier")],
    [("📊 Quota", "m:user:quota"), ("🤝 Referral", "m:user:referral")],
    [("📜 Riwayat", "m:user:riwayat"), ("🔗 Afiliasi", "m:user:afiliasi")],
    [("🎯 Preferensi", "m:user:preferensi")],
])

M("user:profile", "👤 <b>PROFIL</b>\n<i>Kelola profil kamu:</i>", [
    [("👁 Lihat profil", "act:user:profile:view"), ("✏️ Edit nama", "act:user:profile:name")],
    [("✏️ Edit bio", "act:user:profile:bio")],
], parent="user")

M("user:tier", "💎 <b>TIER</b>\n<i>Status & benefit:</i>", [
    [("📊 Status tier", "act:user:tier:status"), ("⬆️ Upgrade", "act:user:tier:upgrade")],
    [("🎁 Benefit", "act:user:tier:benefit")],
], parent="user")

M("user:quota", "📊 <b>QUOTA</b>\n<i>Kuota pemakaian:</i>", [
    [("📈 Sisa hari ini", "act:user:quota:left"), ("🔄 Reset", "act:user:quota:reset")],
], parent="user")

M("user:referral", "🤝 <b>REFERRAL</b>\n<i>Undang teman:</i>", [
    [("🔗 Link", "act:user:referral:link"), ("👥 Jumlah", "act:user:referral:count")],
    [("🎁 Bonus", "act:user:referral:bonus")],
], parent="user")

M("user:riwayat", "📜 <b>RIWAYAT</b>\n<i>Aktivitas kamu:</i>", [
    [("🕘 Last activity", "act:user:hist:last"), ("📈 Usage", "act:user:hist:usage")],
], parent="user")

M("user:afiliasi", "🔗 <b>AFILIASI</b>\n<i>Info afiliasi:</i>", [
    [("🏷 Kode", "act:user:aff:code"), ("💰 Komisi", "act:user:aff:commission")],
], parent="user")

M("user:preferensi", "🎯 <b>PREFERENSI</b>\n<i>Pengaturan pribadi:</i>", [
    [("🌐 Bahasa", "act:user:pref:lang"), ("🔔 Notif", "act:user:pref:notif")],
    [("📄 Format", "act:user:pref:format")],
], parent="user")

# STATUS
M("status", "📊 <b>STATUS</b>\n<i>Status bot saat ini:</i>", [
    [("⏱ Uptime / Latensi", "act:status:bot")],
    [("👥 User aktif", "admin:act:status:active")],
])

# SETTINGS
M("settings", "⚙️ <b>SETTINGS</b>\n<i>Pengaturan bot:</i>", [
    [("🌐 Bahasa (ID / EN)", "act:settings:lang")],
    [("🔔 Notifikasi (on / off)", "act:settings:notif")],
    [("📥 Format download (mp4 / mp3)", "act:settings:format")],
    [("🖼 Kualitas default (360 / 720 / 1080 / 4K)", "act:settings:quality")],
    [("🧹 Hapus riwayat", "act:settings:clearhist")],
    [("🔐 Privasi mode (hapus file setelah kirim)", "act:settings:privacy")],
])

# HELP
M("help", "❓ <b>HELP</b>\n<i>Pusat bantuan:</i>", [
    [("📖 Cara pakai", "act:help:usage")],
    [("🔓 Cara bypass link", "act:help:bypass")],
    [("🐛 Laporkan bug", "act:help:bug"), ("💬 Kontak admin", "act:help:contact")],
    [("📜 Changelog", "act:help:changelog")],
])

# ADMIN
M("admin", "👑 <b>ADMIN PANEL</b>\n<i>Khusus admin:</i>", [
    [("👥 User list", "act:admin:users"), ("📊 Stats", "act:admin:stats")],
    [("🚫 Ban / unban", "act:admin:ban"), ("📊 Bergabung", "act:admin:joined")],
    [("📢 Broadcast (teks / media)", "act:admin:broadcast")],
    [("🔧 Maintenance mode", "act:admin:maint")],
    [("🔑 Manage API key bypass", "act:admin:keys")],
    [("📋 Log bypass (last 100)", "act:admin:log")],
    [("💾 Backup / restore DB", "act:admin:backup")],
    [("🧪 Test semua endpoint", "act:admin:test")],
])


def feature_total():
    seen = set()
    for m in MENUS.values():
        for row in m["rows"]:
            for _label, target in row:
                if target.startswith("act:") or target.startswith("admin:act:"):
                    seen.add(target)
    return len(seen)


FEATURE_TOTAL = feature_total()


# ------------------------------------------------------------ home text ----
def home_text(uid):
    u = store.get_user(uid) or {}
    uname = (u.get("username") or "").strip()
    name = ("@" + uname) if uname else (u.get("first_name") or str(uid))
    lat = latency_ms()
    return (
        "🐶 <b>More than just a bot, ECLIPSE is here for you!.</b>\n\n"
        "🐶 <b>Owner:</b> @%s\n"
        "👥 <b>Pengguna:</b> %s\n"
        "⚒️ <b>Total Fitur:</b> %d\n"
        "💨 <b>Latensi:</b> %s\n"
        "🏃 <b>Uptime:</b> %s\n\n"
        "🐶 <b>YOUR INFO</b>\n"
        "👤 <b>Name:</b> %s\n"
        "🌟 <b>Status:</b> %s\n\n"
        "<i>Developed by @%s</i>"
    ) % (
        e(OWNER_USERNAME),
        "{:,}".format(user_count()).replace(",", "."),
        FEATURE_TOTAL,
        ("%d ms" % lat) if lat is not None else "-",
        uptime_str(),
        e(name),
        user_status(uid),
        e(OWNER_USERNAME),
    )


def root_kb(uid):
    rows = [
        [btn("🏠 Main", "v|m:main"), btn("🛠 Tools", "v|m:tools")],
        [btn("🔓 Bypass", "v|m:bypass"), btn("👥 Group", "v|m:group")],
        [btn("👤 User", "v|m:user"), btn("📊 Status", "v|m:status")],
        [btn("⚙️ Settings", "v|m:settings"), btn("❓ Help", "v|m:help")],
        [btn("📮 Feedback", "v|act:feedback")],
    ]
    if security.is_admin(uid):
        rows.append([btn("👑 Admin", "v|m:admin")])
    return kb(rows)


# ------------------------------------------------------------- rendering ---
def title_for(uid, key):
    m = MENUS.get(key)
    if not m:
        return "Menu tidak ditemukan."
    title = m["title"]
    if key == "group" or key.startswith("group:"):
        try:
            from features import group_v6
            g = group_v6.active_group(uid)
            if g:
                title += "\n\n🎯 Grup aktif: <b>%s</b>" % e(g.get("title") or g.get("chat_id"))
            else:
                title += "\n\n⚠️ Belum ada grup aktif — tekan <b>🎯 Pilih grup</b>."
            if key == "group:anti" and g:
                title += "\n" + group_v6.anti_status(g["chat_id"])
        except Exception:
            pass
    if key == "settings" or key.startswith("user:preferensi"):
        title += "\n\n" + _pref_status(uid)
    if key == "admin":
        title += "\n\n👤 Admin: %s" % e(_user_label(uid))
    return title


def _pref(uid, k, default=""):
    try:
        return store.get_setting("u:%s:%s" % (uid, k), default)
    except Exception:
        return default


def _pref_on(uid, k, default="1"):
    v = _pref(uid, k, default)
    return str(v).lower() in ("1", "on", "true", "yes", "id", "mp4")


def _pref_status(uid):
    lang = _pref(uid, "lang", "id")
    notif = "ON" if _pref_on(uid, "notif") else "OFF"
    fmt = _pref(uid, "format", "mp4")
    q = _pref(uid, "quality", "720")
    priv = "ON" if _pref(uid, "privacy") else "OFF"
    return ("🌐 Bahasa: <b>%s</b>\n🔔 Notif: <b>%s</b>\n📥 Format: <b>%s</b>\n"
            "🖼 Kualitas: <b>%s</b>\n🔐 Privasi: <b>%s</b>") % (
        "ID" if lang == "id" else "EN", notif, fmt, q, priv)


def menu_kb(uid, key):
    m = MENUS.get(key)
    if not m:
        return root_kb(uid)
    rows = []
    for row in m["rows"]:
        line = []
        for label, target in row:
            if target.startswith("url:"):
                line.append({"text": label, "url": target[4:]})
            elif target.startswith("admin:"):
                if security.is_admin(uid):
                    line.append(btn(label, "v|" + target[6:]))
            else:
                line.append(btn(label, "v|" + target))
        if line:
            rows.append(line)
    parent = m.get("parent") or "root"
    rows.append([btn("⬅️ Kembali", "v|home" if parent == "root" else "v|m:" + parent)])
    return kb(rows)


def _edit_or_say(chat_id, mid, text, keyboard=None):
    if mid:
        try:
            r = tg.edit(chat_id, mid, text, kb=keyboard)
            if r:
                return r
        except Exception:
            pass
    return tg.say(chat_id, text, kb=keyboard)


def render(uid, chat_id, mid, key):
    _edit_or_say(chat_id, mid, title_for(uid, key), menu_kb(uid, key))


SECTIONS_NEED_ADMIN = ("admin",)


# ------------------------------------------------------------- commands ----
def handle_command(uid, chat_id, mid, text):
    """Perintah baru: /main /tools /bypass /group /user /status /settings
    /feedback /admin. /start /menu /help ditangani menu.py (pakai home v6)."""
    low = (text or "").strip().lower()
    cmd, _, rest = low.partition(" ")
    rest_orig = (text or "").strip()[len(cmd):].strip()

    simple = {
        "/main": "main",
        "/tools": "tools",
        "/bypass": "bypass",
        "/group": "group",
        "/user": "user",
        "/status": "status",
        "/settings": "settings",
        "/help": "help",
    }
    if cmd in simple:
        key = simple[cmd]
        tg.say(chat_id, title_for(uid, key), kb=menu_kb(uid, key), reply_to=mid)
        return True
    if cmd == "/feedback":
        return toolz.run_action(uid, chat_id, mid, "feedback", prefill=rest_orig)
    if cmd == "/profile":
        tg.say(chat_id, "👤 <b>PROFIL</b>\n<i>Pilih menu:</i>",
               kb=menu_kb(uid, "user:profile"), reply_to=mid)
        return True
    if cmd == "/leaderboard":
        return toolz.run_action(uid, chat_id, mid, "main:board")
    if cmd == "/admin":
        if not security.is_admin(uid):
            tg.say(chat_id, "⛔ Khusus admin.", kb=root_kb(uid), reply_to=mid)
            return True
        tg.say(chat_id, title_for(uid, "admin"), kb=menu_kb(uid, "admin"), reply_to=mid)
        return True
    return False


def record_referral(uid, payload):
    """Simpan referral dari /start ref_<uid>."""
    m = re.match(r"(?:ref_)?(\d+)", (payload or "").strip())
    if not m:
        return
    ref = int(m.group(1))
    if ref == int(uid):
        return
    try:
        row = store.query("SELECT uid FROM referrals WHERE uid=?", (uid,), fetch="one")
        if not row:
            store.query("INSERT OR REPLACE INTO referrals(uid, ref_uid, ts) VALUES(?,?,?)",
                        (uid, ref, int(time.time())))
    except Exception:
        pass


# ------------------------------------------------------------ callbacks ----
def handle_callback(uid, chat_id, mid, data, cb_id):
    if not data.startswith("v|"):
        return False
    try:
        tg.api("answerCallbackQuery", callback_query_id=cb_id)
    except Exception:
        pass
    body = data[2:]
    if body == "home":
        _edit_or_say(chat_id, mid, home_text(uid), root_kb(uid))
        return True
    if body.startswith("m:"):
        key = body[2:]
        if key.startswith(SECTIONS_NEED_ADMIN) and not security.is_admin(uid):
            _edit_or_say(chat_id, mid, "⛔ Khusus admin.", root_kb(uid))
            return True
        render(uid, chat_id, mid, key)
        return True
    if body.startswith("act:"):
        return toolz.run_action(uid, chat_id, mid, body[4:])
    if body.startswith("gs:"):  # pilih grup (setelah tool menampilkan daftar)
        return toolz.pick_group(uid, chat_id, mid, body[3:])
    if body.startswith("gsel:"):
        return toolz.pick_group(uid, chat_id, mid, body[5:])
    return True
