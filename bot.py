#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ECLIPSE Telegram bot
- media downloader (yt-dlp)
- tool router: cheat / crack / build / re
- AI: DeepSeek -> Groq -> Pollinations (gratis)
- extras: /search, /doc, /run
- commands: /start /menu /imagine /code /translate /summarize
           /analyze /search /profile /leaderboard /help
"""
import os
import re
import sys
import time
import json
import math
import uuid
import shutil
import queue
import threading
import traceback
import subprocess
import urllib.parse

BASE = os.path.dirname(os.path.abspath(__file__))
_vendor = os.path.join(BASE, "vendor")
if os.path.isdir(_vendor) and _vendor not in sys.path:
    sys.path.insert(0, _vendor)

import requests  # noqa: E402
import yt_dlp  # noqa: E402

for _p in (BASE, os.path.join(BASE, "features")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import store  # noqa: E402
import security  # noqa: E402
import menu  # noqa: E402
import tools as ftools  # noqa: E402
from features.tgapi import tg  # noqa: E402
from features.router import dispatch as route_dispatch  # noqa: E402
from features import deepseek as ds  # noqa: E402
from features import extras  # noqa: E402
from features import commands  # noqa: E402

# ---------------------------------------------------------------- config ----
DL_DIR = os.path.join(BASE, "downloads")
os.makedirs(DL_DIR, exist_ok=True)

MAX_UPLOAD = 49 * 1024 * 1024          # default bot resmi; bisa dinaikkan (lihat bawah)
MAX_PARTS = 60                         # maksimal potongan per file
SEND_DELAY = 1.2                       # jeda antar potongan (anti flood)
# MATI secara default: video SELALU dikirim utuh satu file, tidak pernah dipecah.
# Nyalakan (AUTO_SPLIT=1) hanya kalau kamu memang mau file dipecah jadi beberapa bagian.
AUTO_SPLIT = os.environ.get("AUTO_SPLIT", "0").strip().lower() in ("1", "true", "yes", "on")
WORKERS = 2
MAX_PENDING_PER_USER = 3
INFO_TTL = 1800
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0 Safari/537.36"

HEIGHTS = [(2160, "4K"), (1440, "2K"), (1080, "1080p"), (720, "720p"),
           (480, "480p"), (360, "360p"), (240, "240p"), (144, "144p")]


def find_ffmpeg():
    p = shutil.which("ffmpeg")
    if p:
        return p
    try:
        import imageio_ffmpeg
        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and os.path.exists(exe):
            return exe
    except Exception:
        pass
    return None


FFMPEG = find_ffmpeg()
HAS_FFMPEG = bool(FFMPEG)
COOKIES = os.path.join(BASE, "cookies.txt")
if not os.path.exists(COOKIES):
    COOKIES = None


TOKEN_RE = re.compile(r"^\d{5,}:[A-Za-z0-9_-]{30,}$")


def _clean_token(raw):
    """Buang spasi, kutip, 'bot' prefix, BOM, dan karakter tak terlihat."""
    t = str(raw or "").replace("\ufeff", "").strip().strip("\r\n")
    t = t.strip().strip('"').strip("'").strip()
    if t.lower().startswith("bot") and TOKEN_RE.match(t[3:]):
        t = t[3:]
    return "".join(ch for ch in t if ch.isprintable() and not ch.isspace())


def load_token():
    """Ambil token + alasan kalau gagal (biar log-nya jelas, bukan 'tidak valid')."""
    raw = (os.environ.get("BOT_TOKEN") or os.environ.get("TELEGRAM_BOT_TOKEN")
           or os.environ.get("TOKEN") or "")
    src = "env"
    if not str(raw).strip():
        src = "file"
        raw = ""
        for name in ("token.txt", ".env"):
            p = os.path.join(BASE, name)
            if not os.path.exists(p):
                continue
            try:
                txt = open(p, encoding="utf-8", errors="ignore").read()
            except Exception:
                continue
            if name == ".env":
                m = re.search(r"(?:BOT_TOKEN|TELEGRAM_BOT_TOKEN)\s*=\s*(.+)", txt)
                if m:
                    raw = m.group(1).split("#")[0]
                    src = ".env"
                    break
            else:
                t = txt.strip()
                if t:
                    raw = t.splitlines()[0]
                    src = "token.txt"
                    break

    tok = _clean_token(raw)
    if not tok:
        return "", "kosong (tidak ada BOT_TOKEN di env, token.txt, maupun .env)"
    if not TOKEN_RE.match(tok):
        hint = ""
        if tok.startswith("ISI_") or "TOKEN" in tok.upper():
            hint = " — isinya masih placeholder/contoh, bukan token asli"
        elif ":" not in tok:
            hint = " — tidak ada tanda ':' (format harus 123456789:AA...)"
        elif not tok.split(":", 1)[0].isdigit():
            hint = " — bagian sebelum ':' harus angka (ID bot)"
        return "", ("format salah%s. Ketemu %d karakter%s"
                    % (hint, len(tok), (" dari %s" % src) if src != "env" else ""))
    return tok, ""


TOKEN, TOKEN_ERROR = load_token()


def _env_int(name, default):
    try:
        return int(str(os.environ.get(name, "")).strip())
    except Exception:
        return default


_api_raw = (os.environ.get("TELEGRAM_API_BASE") or os.environ.get("BOT_API_BASE")
            or os.environ.get("TG_API_BASE") or "").strip()
API = "https://api.telegram.org/bot%s" % TOKEN
API_ROOT = "https://api.telegram.org"
if _api_raw:
    if "%s" in _api_raw:
        API = _api_raw.rstrip("/") % TOKEN
    else:
        _api_raw = _api_raw.rstrip("/")
        API = _api_raw + ("" if _api_raw.endswith(TOKEN) else "/bot" + TOKEN)
    API_ROOT = (API[:-len("/bot" + TOKEN)] if API.endswith("/bot" + TOKEN)
                else _api_raw)

# URL unduh file: <root>/file/bot<token>/<file_path>
# (di mode lokal, root-nya 127.0.0.1, bukan api.telegram.org)
FILE_API = "%s/file/bot%s" % (API_ROOT, TOKEN)

# Bot API lokal (telegram-bot-api --local) bisa kirim 2000MB dalam SATU file.
# Ini satu-satunya cara video besar terkirim utuh tanpa dipecah.
BOTAPI_DIR = (os.environ.get("BOTAPI_DIR") or "").strip() or os.path.join(BASE, "botapi")
LOCAL_API = bool(re.search(
    r"(127\.0\.0\.1|localhost|0\.0\.0\.0|\[::1\]|host\.docker\.internal"
    r"|10\.\d{1,3}\.\d{1,3}\.\d{1,3}"
    r"|192\.168\.\d{1,3}\.\d{1,3}"
    r"|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})", API))
_limit_mb = _env_int("UPLOAD_LIMIT_MB", 2000 if LOCAL_API else 49)
if not LOCAL_API and _limit_mb > 50:
    # Bot API resmi menolak file > 50MB (400 Request Entity Too Large).
    # Tanpa server Bot API lokal, angka besar cuma bikin upload gagal terus.
    _limit_mb = 50
MAX_UPLOAD = max(5, _limit_mb) * 1024 * 1024
# batas satu potongan (HANYA dipakai kalau AUTO_SPLIT=1 dinyalakan manual)
SINGLE_LIMIT = max(20, min(MAX_UPLOAD // (1024 * 1024) - 2, 1950)) * 1024 * 1024

# ------------------------------------------------------- server Bot API lokal --
# telegram-bot-api --local menaikkan batas kirim jadi 2000 MB dalam SATU file.
# Bot ini MENYALAKAN + MENGAWASI server itu SENDIRI (tidak lagi bergantung pada
# entrypoint.sh / CMD image), jadi tetap nyala walaupun Start Command di hosting
# diubah jadi "python3 bot.py".


def _clean_env(*names):
    for n in names:
        v = os.environ.get(n)
        if v is None:
            continue
        v = str(v).strip().strip('"').strip("'").strip()
        if v.lower() in ("", "none", "null", "-", "kosong", "false"):
            continue
        return v
    return ""


API_ID = _clean_env("API_ID", "TELEGRAM_API_ID", "TG_API_ID")
API_HASH_KEY = _clean_env("API_HASH", "TELEGRAM_API_HASH", "TG_API_HASH")
BOTAPI_PORT = _env_int("BOTAPI_PORT", 8081)
BOTAPI_DIR = (_clean_env("BOTAPI_DIR", "TELEGRAM_BOT_API_DIR")
              or os.path.join(BASE, "botapi"))
BOTAPI_TMP = _clean_env("BOTAPI_TMP") or "/tmp/botapi-tmp"
BOTAPI_LOG = _clean_env("BOTAPI_LOG") or "/tmp/telegram-bot-api.log"

BOTAPI_BIN = ""
for _cand in (_clean_env("BOTAPI_BIN"), "/usr/local/bin/telegram-bot-api",
              "/usr/bin/telegram-bot-api", "/app/telegram-bot-api"):
    if _cand and os.path.isfile(_cand) and os.access(_cand, os.X_OK):
        BOTAPI_BIN = _cand
        break
if not BOTAPI_BIN:
    BOTAPI_BIN = shutil.which("telegram-bot-api") or ""

BOTAPI = {
    "state": "idle",      # idle | ready | failed | off
    "proc": None,
    "reason": "",
    "mode": "resmi",
}
CONFLICT = {"n": 0, "last_notice": 0.0}
BOOT = {"entrypoint": _clean_env("ECLIPSE_ENTRYPOINT") or "-", "when": time.time()}


def _notice_once(key_flag, text, cooldown=1800):
    """Kirim peringatan ke admin, maksimal sekali per cooldown (biar tidak spam)."""
    now = time.time()
    if now - (CONFLICT.get(key_flag) or 0) < cooldown:
        return
    CONFLICT[key_flag] = now
    try:
        targets = sorted(security.ADMINS)
    except Exception:
        targets = []
    for a in targets[:2]:
        try:
            send(a, text)
        except Exception:
            pass

LAST_API_ERROR = {"status": 0, "code": 0, "desc": "", "body": ""}
LAST_UPLOAD_TOOBIG = {"hit": False}

session = requests.Session()
session.headers.update({"User-Agent": "eclipse-bot/3.0"})

# ------------------------------------------------------------- telegram -----


def api(method, timeout=90, **params):
    """Panggil Bot API. Kalau gagal, alasan aslinya dicatat di LAST_API_ERROR
    supaya log tidak cuma bilang 'token tidak valid' tanpa sebab."""
    for attempt in range(4):
        try:
            r = session.post("%s/%s" % (API, method), data=params, timeout=timeout)
            body = (r.text or "")[:400]
            try:
                j = r.json()
            except Exception:
                LAST_API_ERROR.update(status=r.status_code, code=0,
                                      desc="respons bukan JSON (bukan Telegram?)",
                                      body=body)
                log("[api] %s -> HTTP %s non-JSON: %s"
                    % (method, r.status_code, body[:200]))
                time.sleep(2)
                continue
            if j.get("ok"):
                return j.get("result")
            desc = str(j.get("description") or "")
            code = j.get("error_code") or 0
            LAST_API_ERROR.update(status=r.status_code, code=code, desc=desc, body=body)
            low = desc.lower()
            # "message is not modified" = kita kirim teks/ tombol yang sama persis.
            # Bukan error, cuma tidak ada perubahan → anggap sukses, jangan spam log.
            if code == 400 and "message is not modified" in low:
                return True
            if code == 429 or "Too Many Requests" in desc:
                wait = int((j.get("parameters") or {}).get("retry_after", 3) or 3)
                time.sleep(min(wait, 30))
                continue
            log("[api] %s -> HTTP %s / %s / %s | %s"
                % (method, r.status_code, code or "-", desc or "(tanpa keterangan)",
                   body[:200]))
            return None
        except requests.exceptions.RequestException as e:
            LAST_API_ERROR.update(status=0, code=0, desc=str(e)[:200], body="")
            log("[api] %s error jaringan: %s" % (method, str(e)[:200]))
            time.sleep(2 + attempt)
    return None


def send(chat_id, text, kb=None, reply_to=None, markdown=True):
    p = {"chat_id": chat_id, "text": text, "disable_web_page_preview": "true"}
    if markdown:
        p["parse_mode"] = "HTML"
    if reply_to:
        p["reply_to_message_id"] = reply_to
        p["allow_sending_without_reply"] = "true"
    if kb:
        p["reply_markup"] = json.dumps(kb)
    return api("sendMessage", **p)


def edit(chat_id, message_id, text, kb=None):
    p = {"chat_id": chat_id, "message_id": message_id, "text": text,
         "parse_mode": "HTML", "disable_web_page_preview": "true"}
    if kb:
        p["reply_markup"] = json.dumps(kb)
    return api("editMessageText", **p)


def send_doc(chat_id, path, caption="", reply_to=None):
    if not path or not os.path.isfile(path):
        return None
    d = {"chat_id": chat_id, "caption": (caption or "")[:900]}
    if reply_to:
        d["reply_to_message_id"] = reply_to
        d["allow_sending_without_reply"] = "true"
    try:
        with open(path, "rb") as fh:
            return session.post("%s/sendDocument" % API, data=d, timeout=120,
                                files={"document": (os.path.basename(path), fh,
                                                    "application/octet-stream")})
    except Exception as e:
        log("[send_doc] %s" % str(e)[:200])
        return None


def answer_cb(cb_id, text="", alert=False):
    api("answerCallbackQuery", callback_query_id=cb_id, text=text[:190],
        show_alert="true" if alert else "false")


def _port_open(port, host="127.0.0.1", timeout=1.5):
    import socket
    s = socket.socket()
    s.settimeout(timeout)
    try:
        return s.connect_ex((host, int(port))) == 0
    except Exception:
        return False
    finally:
        try:
            s.close()
        except Exception:
            pass


def _botapi_ping(port=None):
    """Server lokal benar-benar melayani token kita? (bukan cuma port kebuka)"""
    port = port or BOTAPI_PORT
    try:
        r = session.get("http://127.0.0.1:%d/bot%s/getMe" % (port, TOKEN), timeout=8)
        return r.status_code < 500
    except Exception:
        return False


def _botapi_log_tail(n=5):
    out = []
    for p in (BOTAPI_LOG, BOTAPI_LOG + ".out"):
        try:
            with open(p, "r", errors="ignore") as fh:
                lines = [l.strip() for l in fh.read().splitlines() if l.strip()]
            out = lines[-n:]
            if out:
                return out
        except Exception:
            continue
    return out


def _use_api_root(root):
    """Pindah server Bot API (resmi <-> lokal) saat bot sedang jalan."""
    global API, API_ROOT, FILE_API, LOCAL_API, MAX_UPLOAD, SINGLE_LIMIT
    root = (root or "").rstrip("/")
    API_ROOT = root
    API = "%s/bot%s" % (root, TOKEN)
    FILE_API = "%s/file/bot%s" % (root, TOKEN)
    LOCAL_API = bool(re.search(
        r"(127\.0\.0\.1|localhost|\[::1\]|0\.0\.0\.0"
        r"|10\.\d{1,3}\.\d{1,3}\.\d{1,3}"
        r"|192\.168\.\d{1,3}\.\d{1,3}"
        r"|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})", root))
    mb = _env_int("UPLOAD_LIMIT_MB", 2000 if LOCAL_API else 49)
    if not LOCAL_API and mb > 50:
        mb = 50
    MAX_UPLOAD = max(5, mb) * 1024 * 1024
    SINGLE_LIMIT = max(20, min(MAX_UPLOAD // (1024 * 1024) - 2, 1950)) * 1024 * 1024
    BOTAPI["mode"] = "lokal" if LOCAL_API else "resmi"
    try:
        tg.set_base(API)
    except Exception:
        pass
    return LOCAL_API


def _start_local_botapi(wait=90):
    """Nyalakan / pakai server Bot API lokal. Return (ok, keterangan)."""
    if LOCAL_API and _botapi_ping():
        BOTAPI.update(state="ready", reason="server lokal sudah melayani")
        return True, BOTAPI["reason"]

    if not API_ID or not API_HASH_KEY:
        BOTAPI.update(state="off", reason="API_ID/API_HASH tidak ada di container ini")
        return False, BOTAPI["reason"]

    if not str(API_ID).isdigit():
        BOTAPI.update(state="failed",
                      reason="API_ID bukan angka (isinya: %s…)" % str(API_ID)[:4])
        return False, BOTAPI["reason"]

    if not BOTAPI_BIN:
        BOTAPI.update(state="failed",
                      reason="biner telegram-bot-api tidak ada di image "
                             "(build masih lewat Nixpacks, bukan Dockerfile)")
        return False, BOTAPI["reason"]

    # sudah ada server lokal jalan di port itu (dari entrypoint) → pakai saja
    if _port_open(BOTAPI_PORT) and _botapi_ping():
        BOTAPI.update(state="ready", reason="pakai server lokal yang sudah jalan")
        _use_api_root("http://127.0.0.1:%d" % BOTAPI_PORT)
        return True, BOTAPI["reason"]

    for d in (BOTAPI_DIR, BOTAPI_TMP, os.path.dirname(BOTAPI_LOG) or "/tmp"):
        try:
            os.makedirs(d, exist_ok=True)
        except Exception:
            pass

    cmd = [BOTAPI_BIN,
           "--api-id=%s" % API_ID,
           "--api-hash=%s" % API_HASH_KEY,
           "--local",
           "--http-port=%d" % BOTAPI_PORT,
           "--dir=%s" % BOTAPI_DIR,
           "--temp-dir=%s" % BOTAPI_TMP,
           "--log=%s" % BOTAPI_LOG]
    log("[botapi] menyalakan server Bot API lokal di 127.0.0.1:%d" % BOTAPI_PORT)
    try:
        out = open(BOTAPI_LOG + ".out", "ab")
        proc = subprocess.Popen(cmd, stdout=out, stderr=out,
                                start_new_session=True, close_fds=True)
        BOTAPI["proc"] = proc
    except Exception as e:
        BOTAPI.update(state="failed", reason="gagal menjalankan %s: %s"
                      % (os.path.basename(BOTAPI_BIN), str(e)[:120]))
        return False, BOTAPI["reason"]

    deadline = time.time() + max(10, int(wait))
    while time.time() < deadline:
        if proc.poll() is not None:
            tail = " | ".join(_botapi_log_tail(4))[:400]
            BOTAPI.update(state="failed",
                          reason="server lokal berhenti sendiri — %s"
                                 % (tail or "tanpa pesan (API_ID/API_HASH salah?)"))
            return False, BOTAPI["reason"]
        if _port_open(BOTAPI_PORT) and _botapi_ping():
            BOTAPI.update(state="ready", reason="server lokal siap di port %d" % BOTAPI_PORT)
            _use_api_root("http://127.0.0.1:%d" % BOTAPI_PORT)
            return True, BOTAPI["reason"]
        time.sleep(1)

    BOTAPI.update(state="failed",
                  reason="server lokal belum merespons dalam %d detik" % int(wait))
    return False, BOTAPI["reason"]


def _limit_reason():
    """Alasan singkat kenapa batas kirim masih 50 MB (dipakai di pesan + /diag)."""
    if LOCAL_API:
        return "server Bot API lokal aktif"
    if not API_ID or not API_HASH_KEY:
        return "API_ID/API_HASH belum terlihat di container"
    if not BOTAPI_BIN:
        return "image tidak berisi telegram-bot-api (build masih Nixpacks)"
    if BOTAPI.get("reason"):
        return BOTAPI["reason"]
    return "server lokal belum siap"


def botapi_watchdog():
    """Kalau server lokal mati / telat siap, coba hidupkan lagi otomatis.

    Dulu: sekali gagal dalam 60 detik → selamanya balik ke 50 MB sampai redeploy.
    Sekarang: dicoba terus, dan begitu siap batas kirim langsung naik lagi.
    """
    misses = 0
    while True:
        time.sleep(40)
        try:
            if LOCAL_API:
                if _port_open(BOTAPI_PORT) and _botapi_ping():
                    misses = 0
                    continue
                misses += 1
                proc = BOTAPI.get("proc")
                dead = (proc is not None and proc.poll() is not None) or misses >= 5
                if not dead:
                    continue
                log("[botapi] server lokal hilang — kembali ke api.telegram.org sementara")
                _use_api_root("https://api.telegram.org")
                BOTAPI["state"] = "failed"
                ok, why = _start_local_botapi(wait=60)
                BOTAPI["state"] = "ready" if ok else "failed"
                BOTAPI["reason"] = why
                log("[botapi] %s | %s" % ("pulih" if ok else "masih gagal", why))
                if ok:
                    _notice_once("watchdog", "✅ Server Bot API lokal pulih — batas kirim "
                                 "kembali %s satu file." % human(MAX_UPLOAD))
                else:
                    _notice_once("watchdog_fail",
                                 "⚠️ Server Bot API lokal gagal nyala: %s\n"
                                 "Kirim /diag untuk detail." % why)
                misses = 0
            elif API_ID and API_HASH_KEY:
                ok, why = _start_local_botapi(wait=60)
                BOTAPI["state"] = "ready" if ok else "failed"
                BOTAPI["reason"] = why
                if ok:
                    log("[botapi] server lokal aktif belakangan | batas %s" % human(MAX_UPLOAD))
                    _notice_once("watchdog_up", "✅ Server Bot API lokal aktif — batas kirim "
                                 "sekarang %s satu file, video tidak dipecah lagi."
                                 % human(MAX_UPLOAD))
        except Exception:
            log("[botapi-watch] %s" % traceback.format_exc()[:200])


def diag_text(html_out=True):
    """Ringkasan kenapa begini-begitu. Dipakai /diag dan endpoint /status."""
    tail = _botapi_log_tail(3)
    rows = [
        ("mode", "LOKAL (tanpa pecah)" if LOCAL_API else "resmi (maks 50 MB)"),
        ("batas_kirim", human(MAX_UPLOAD)),
        ("api_base", API_ROOT),
        ("api_id", ("ada (%d digit)" % len(API_ID)) if API_ID else "TIDAK ADA"),
        ("api_hash", ("ada (%d karakter)" % len(API_HASH_KEY)) if API_HASH_KEY else "TIDAK ADA"),
        ("binari_botapi", BOTAPI_BIN or "TIDAK ADA di image"),
        ("server_lokal", "%s (port %d %s)" % (
            BOTAPI.get("state"), BOTAPI_PORT,
            "kebuka" if _port_open(BOTAPI_PORT) else "tertutup")),
        ("alasan", _limit_reason()),
        ("ffmpeg", "ada" if HAS_FFMPEG else "TIDAK ADA"),
        ("start_dari", "entrypoint.sh" if BOOT["entrypoint"] != "-" else "CMD/start command langsung"),
        ("konflik_polling", str(CONFLICT["n"])),
        ("uptime", hms(int(time.time() - BOOT["when"]))),
    ]
    if tail:
        rows.append(("log_botapi", " | ".join(tail)[:300]))
    if html_out:
        body = "\n".join("<b>%s:</b> <code>%s</code>" % (k, esc(v)) for k, v in rows)
        return "🩺 <b>DIAGNOSA ECLIPSE</b>\n" + body + (
            "\n\n<i>Kalau mode=resmi padahal API_ID/API_HASH sudah diisi: "
            "pastikan Builder = Dockerfile (bukan Nixpacks) dan cuma 1 instance "
            "jalan dengan token ini.</i>")
    return dict(rows)


def log(msg):
    sys.stdout.write("%s %s\n" % (time.strftime("%H:%M:%S"), msg))
    sys.stdout.flush()


def register_commands():
    cmds = [
        {"command": "start",       "description": "memulai"},
        {"command": "menu",        "description": "semua perintah"},
        {"command": "imagine",     "description": "buat gambar"},
        {"command": "code",        "description": "bantu coding"},
        {"command": "translate",   "description": "terjemah"},
        {"command": "summarize",   "description": "ringkas"},
        {"command": "analyze",     "description": "analisis file"},
        {"command": "search",      "description": "cari info"},
        {"command": "profile",     "description": "profilmu"},
        {"command": "leaderboard", "description": "peringkat"},
        {"command": "help",        "description": "bantuan"},
    ]
    res = api("setMyCommands", commands=json.dumps(cmds))
    log("[commands] register -> %s" % ("ok" if res else "gagal"))
    try:
        api("setChatMenuButton", menu_button=json.dumps({"type": "commands"}))
    except Exception:
        pass


# --------------------------------------------------------------- helpers ----


def human(n):
    if not n:
        return "?"
    n = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return "%.1f %s" % (n, unit)
        n /= 1024.0


def hms(sec):
    try:
        sec = int(sec or 0)
    except Exception:
        return "?"
    h, m, s = sec // 3600, (sec % 3600) // 60, sec % 60
    return ("%d:%02d:%02d" % (h, m, s)) if h else ("%d:%02d" % (m, s))


def bar(pct):
    pct = max(0.0, min(100.0, pct))
    filled = int(pct / 8)
    return "█" * filled + "░" * (12 - filled) + " %3.0f%%" % pct


def esc(t):
    return (str(t or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


URL_RE = re.compile(r"https?://[^\s<>\"']+", re.I)

# --------------------------------------------------- direct link (CDN) ------

MEDIA_EXT = (".mp4", ".mkv", ".webm", ".mov", ".m4v", ".avi", ".flv", ".ts",
             ".m2ts", ".wmv", ".3gp", ".mpg", ".mpeg")
AUDIO_EXT = (".mp3", ".m4a", ".aac", ".ogg", ".opus", ".wav", ".flac", ".wma")
ALL_EXT = MEDIA_EXT + AUDIO_EXT

CT_TYPE = {
    "video/mp4": ".mp4", "video/quicktime": ".mov", "video/webm": ".webm",
    "video/x-matroska": ".mkv", "video/x-flv": ".flv", "video/mp2t": ".ts",
    "audio/mpeg": ".mp3", "audio/mp4": ".m4a", "audio/aac": ".aac",
    "audio/ogg": ".ogg", "audio/opus": ".opus", "audio/wav": ".wav",
    "audio/x-wav": ".wav", "audio/flac": ".flac",
}


def origin_of(url):
    p = urllib.parse.urlparse(url)
    return "%s://%s/" % (p.scheme, p.netloc)


def dir_of(url):
    return url.rsplit("/", 1)[0] + "/"


def url_ext(url):
    return os.path.splitext(urllib.parse.urlparse(url).path)[1].lower()


def looks_direct(url):
    if url_ext(url) in ALL_EXT:
        return True
    low = url.lower()
    return ("/videoplayback?" in low or "mime=video%2f" in low or "mime=audio%2f" in low)


def name_from_url(url, ctype=""):
    base = os.path.basename(urllib.parse.unquote(urllib.parse.urlparse(url).path))
    base = re.sub(r"[^\w\-. ]+", "_", base).strip(" ._") or "media"
    base = re.sub(r"\s+", "_", base)
    ext = os.path.splitext(base)[1].lower()
    if ext not in ALL_EXT:
        guess = CT_TYPE.get((ctype or "").split(";")[0].strip().lower(), ".mp4")
        base = (base[:100] or "media") + guess
    return base[:140]


def cookies_for(url):
    if not COOKIES:
        return {}
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    jar = {}
    try:
        for line in open(COOKIES, encoding="utf-8", errors="ignore"):
            if line.startswith("#") or "\t" not in line:
                continue
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 7:
                continue
            dom, _flag, _path, _sec, _exp, name, val = parts[:7]
            d = dom.lstrip(".").lower()
            if d and (host == d or host.endswith("." + d)):
                jar[name] = val
    except Exception:
        pass
    return jar


def direct_head(url):
    tries = [
        {"Referer": origin_of(url), "Accept": "*/*"},
        {"Accept": "*/*"},
        {"Referer": dir_of(url), "Accept": "*/*"},
    ]
    for extra in tries:
        h = {"User-Agent": UA}
        h.update(extra)
        try:
            r = session.get(url, headers=h, stream=True, allow_redirects=True,
                            timeout=25, cookies=cookies_for(url) or None)
            ctype = (r.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            size = 0
            cr = r.headers.get("Content-Range") or ""
            if "/" in cr:
                try:
                    size = int(cr.rsplit("/", 1)[1])
                except Exception:
                    size = 0
            if not size:
                try:
                    size = int(r.headers.get("Content-Length") or 0)
                except Exception:
                    size = 0
            r.close()
            if r.status_code in (200, 206) and (
                    ctype.startswith("video/") or ctype.startswith("audio/")
                    or ctype in ("application/octet-stream", "binary/octet-stream")
                    or url_ext(url) in ALL_EXT):
                return {"ctype": ctype, "size": size, "final": r.url}
        except Exception as e:
            log("[direct-head] %s" % str(e)[:120])
    return None


def direct_info(url, meta):
    fname = name_from_url(url, meta.get("ctype", ""))
    title = os.path.splitext(fname)[0] or "media"
    return {
        "_type": "video", "_direct": True, "_filename": fname,
        "title": title, "ext": os.path.splitext(fname)[1].lstrip("."),
        "webpage_url": url, "original_url": url,
        "filesize": meta.get("size") or 0,
        "filesize_approx": meta.get("size") or 0,
        "duration": 0, "uploader": urllib.parse.urlparse(url).hostname,
        "formats": [],
    }

# ------------------------------------------------------------ ydl options ---


def base_opts(jobdir):
    o = {
        "outtmpl": os.path.join(jobdir, "%(title).80s.%(ext)s"),
        "restrictfilenames": True,
        "windowsfilenames": True,
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "noprogress": True,
        "retries": 5,
        "fragment_retries": 5,
        "socket_timeout": 30,
        "concurrent_fragment_downloads": 3,
        "http_headers": {"User-Agent": UA},
        "trim_file_name": 80,
        "ignoreerrors": False,
    }
    if COOKIES:
        o["cookiefile"] = COOKIES
    if HAS_FFMPEG:
        o["ffmpeg_location"] = FFMPEG
    return o


def probe(url):
    if looks_direct(url):
        meta = direct_head(url)
        if meta:
            return direct_info(url, meta)
    o = base_opts(DL_DIR)
    o.update({"skip_download": True, "noplaylist": False, "extract_flat": "in_playlist"})
    try:
        with yt_dlp.YoutubeDL(o) as ydl:
            return ydl.extract_info(url, download=False)
    except Exception:
        if not looks_direct(url):
            meta = direct_head(url)
            if meta:
                return direct_info(url, meta)
        raise


def pick_video_fmt(height):
    if HAS_FFMPEG:
        if height:
            return ("bv*[height<=%d][ext=mp4]+ba[ext=m4a]/bv*[height<=%d]+ba/"
                    "b[height<=%d][ext=mp4]/b[height<=%d]/b" % (height, height, height, height))
        return "bv*[ext=mp4]+ba[ext=m4a]/bv*+ba/b"
    if height:
        return "b[height<=%d][ext=mp4]/b[height<=%d]/b" % (height, height)
    return "b[ext=mp4]/b"


MODE_ALIAS = {"a": "audio", "s": "sub", "v": "video", "d": "doc"}


def build_dl_opts(job, mode, height, playlist_all):
    mode = MODE_ALIAS.get(mode, mode)
    jid = job["id"]
    jobdir = os.path.join(DL_DIR, jid)
    os.makedirs(jobdir, exist_ok=True)
    o = base_opts(jobdir)
    o["noplaylist"] = not playlist_all
    if playlist_all:
        o["playlistend"] = 10

    if mode == "audio":
        o["format"] = "bestaudio[ext=m4a]/bestaudio/best"
        if HAS_FFMPEG:
            o["postprocessors"] = [{
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "192",
            }]
    else:
        o["format"] = pick_video_fmt(height)
        o["merge_output_format"] = "mp4"

    def hook(d):
        if d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            got = d.get("downloaded_bytes") or 0
            job["pct"] = (got / total * 100.0) if total else 0.0
            job["stage"] = "downloading"
        elif d.get("status") == "finished":
            job["pct"] = 100.0
            job["stage"] = "processing"

    o["progress_hooks"] = [hook]
    return o


def try_embed_subs(job, video_path):
    if not HAS_FFMPEG:
        return video_path
    jobdir = os.path.dirname(video_path)
    try:
        o = base_opts(jobdir)
        o.update({"skip_download": True, "writesubtitles": True, "writeautomaticsub": True,
                  "subtitleslangs": ["id", "en", "en-orig"],
                  "subtitlesformat": "vtt/srt/best", "noplaylist": True})
        with yt_dlp.YoutubeDL(o) as ydl:
            ydl.extract_info(job["url"], download=True)
        sub = None
        for f in os.listdir(jobdir):
            if f.lower().endswith((".id.vtt", ".id.srt", ".en.vtt", ".en.srt")):
                sub = os.path.join(jobdir, f)
                break
        if not sub:
            job["sub_note"] = "subtitle tidak tersedia"
            return video_path
        out = os.path.join(jobdir, "withsubs.mp4")
        cmd = [FFMPEG, "-y", "-loglevel", "error",
               "-i", video_path, "-i", sub, "-c", "copy", "-c:s", "mov_text",
               "-metadata:s:s:0", "language=ind", out]
        if subprocess.run(cmd, timeout=300).returncode != 0 or not os.path.exists(out):
            job["sub_note"] = "subtitle gagal digabung"
            return video_path
        os.remove(video_path)
        return out
    except Exception as e:
        log("[subs] %s" % str(e)[:160])
        job["sub_note"] = "subtitle tidak tersedia"
        return video_path


def newest_file(jobdir, mode="video"):
    mode = MODE_ALIAS.get(mode, mode)
    pref = {"audio": (".mp3", ".m4a", ".opus", ".ogg", ".aac"),
            "video": (".mp4", ".mkv", ".webm", ".mov"),
            "sub": (".mp4", ".mkv", ".webm")}.get(mode, (".mp4", ".mp3", ".mkv", ".webm"))
    skip = (".part", ".ytdl", ".temp", ".json", ".description", ".vtt", ".srt", ".ass")
    best, best_score = None, (-1, -1)
    for root, _dirs, files in os.walk(jobdir):
        for f in files:
            low = f.lower()
            if low.endswith(skip):
                continue
            p = os.path.join(root, f)
            try:
                sz = os.path.getsize(p)
            except OSError:
                continue
            score = (1 if low.endswith(pref) else 0, sz)
            if score > best_score:
                best, best_score = (p, sz), score
    return best

# ----------------------------------------------------------- keyboards ------


def menu_keyboard(job):
    info = job["info"]
    if info.get("_direct"):
        kb = [[{"text": "⬇️ Download video", "callback_data": "d|%s|v|best" % job["id"]}]]
        if HAS_FFMPEG:
            kb.append([{"text": "🎵 MP3 (192 kbps)", "callback_data": "d|%s|a|0" % job["id"]}])
        return {"inline_keyboard": kb}
    kb = []
    is_pl = bool(info.get("_type") == "playlist" or info.get("entries"))
    heights = []
    try:
        if is_pl:
            ents = [e for e in (info.get("entries") or []) if e]
            fmts = (ents[0].get("formats") or []) if ents else []
        else:
            fmts = info.get("formats") or []
        for h in sorted({f.get("height") for f in fmts if f.get("height")}, reverse=True):
            if h >= 144:
                heights.append(h)
    except Exception:
        heights = []

    def label(h):
        for hh, nm in HEIGHTS:
            if hh == h:
                return nm
        return "%dp" % h

    row = []
    for h in heights[:8]:
        row.append({"text": label(h), "callback_data": "d|%s|v|%s" % (job["id"], h)})
        if len(row) == 4:
            kb.append(row)
            row = []
    if row:
        kb.append(row)

    if is_pl:
        n = len(info.get("entries") or [])
        kb.append([
            {"text": "📃 Semua (%d)" % min(n, 10), "callback_data": "d|%s|v|best|all" % job["id"]},
            {"text": "☝️ Video pertama", "callback_data": "d|%s|v|best|one" % job["id"]},
        ])
    else:
        kb.append([{"text": "🎬 Kualitas terbaik (otomatis)", "callback_data": "d|%s|v|best" % job["id"]}])

    audio_row = [{"text": "🎵 MP3 (192 kbps)", "callback_data": "d|%s|a|0" % job["id"]}]
    if (not is_pl) and (info.get("subtitles") or info.get("automatic_captions")) and HAS_FFMPEG:
        audio_row.append({"text": "💬 Video + Subtitle", "callback_data": "d|%s|s|best" % job["id"]})
    kb.append(audio_row)
    return {"inline_keyboard": kb}


def info_text(job):
    i = job["info"]
    if i.get("_direct"):
        size = i.get("filesize") or 0
        host = urllib.parse.urlparse(job["url"]).hostname or "-"
        lines = ["🎬 <b>%s</b>" % esc((i.get("title") or "video")[:120]),
                 "🌐 %s · link file langsung" % esc(host)]
        meta = []
        if size:
            meta.append("📦 %s" % human(size))
        meta.append("🎞 %s" % (i.get("ext") or "?").upper())
        lines.append("  ".join(meta))
        if size > MAX_UPLOAD:
            lines.append("📦 Di atas batas sekali-kirim (%s) — nanti aku kecilkan "
                         "jadi SATU file utuh (tidak dipecah), atau pilih MP3."
                         % human(MAX_UPLOAD))
        lines.append("\nPilih di bawah 👇")
        return "\n".join(lines)
    if i.get("_type") == "playlist" or i.get("entries"):
        ents = [e for e in (i.get("entries") or []) if e]
        title = i.get("title") or "Playlist"
        return ("📃 <b>%s</b>\n👤 %s\n🎞 %d video\n\nPilih format di bawah 👇"
                % (esc(title), esc(i.get("uploader") or i.get("channel") or "-"), len(ents)))
    lines = ["🎬 <b>%s</b>" % esc(i.get("title") or "Video")]
    up = i.get("uploader") or i.get("channel") or i.get("uploader_id")
    if up:
        lines.append("👤 %s" % esc(up))
    meta = []
    if i.get("duration"):
        meta.append("⏱ %s" % hms(i.get("duration")))
    if i.get("view_count"):
        meta.append("👀 %s" % "{:,}".format(i["view_count"]).replace(",", "."))
    if meta:
        lines.append("  ".join(meta))
    try:
        best = None
        for f in (i.get("formats") or []):
            if f.get("vcodec") in (None, "none"):
                continue
            sz = f.get("filesize") or f.get("filesize_approx")
            if sz and (best is None or sz > best):
                best = sz
        if best:
            note = " • otomatis dipecah jadi beberapa bagian"
            lines.append("📦 maks ±%s%s" % (human(best), note if best > MAX_UPLOAD else ""))
    except Exception:
        pass
    if not HAS_FFMPEG:
        lines.append("<i>mode gabung video+audio tidak aktif di server ini</i>")
    lines.append("\nPilih format di bawah 👇")
    return "\n".join(lines)

# --------------------------------------------------------------- worker -----

JOBS = {}
PENDING = {}
ACTIVE_PER_USER = {}
LOCK = threading.Lock()
Q = queue.Queue(maxsize=50)


def new_job(url, chat_id, user_id, message_id, info=None):
    jid = uuid.uuid4().hex[:10]
    job = {
        "id": jid, "url": url, "chat_id": chat_id, "user_id": user_id,
        "message_id": message_id, "info": info, "pct": 0.0,
        "stage": "queued", "created": time.time(), "title": "",
        "notified": set(),
    }
    JOBS[jid] = job
    return job


def _direct_get(url, range_from=0):
    variants = [{"Referer": origin_of(url)}, {"Referer": dir_of(url)}, {}]
    last = None
    for v in variants:
        h = {"User-Agent": UA, "Accept": "*/*", "Accept-Language": "id,en;q=0.9"}
        h.update(v)
        if range_from:
            h["Range"] = "bytes=%d-" % range_from
        try:
            r = session.get(url, headers=h, stream=True, timeout=(20, 90),
                            cookies=cookies_for(url) or None)
        except Exception as e:
            last = e
            continue
        if r.status_code in (200, 206):
            return r
        r.close()
        last = "HTTP %s" % r.status_code
    raise RuntimeError("server file menolak (%s)" % (str(last)[:80] if last else "?"))


def _to_mp3(src, jobdir):
    if not HAS_FFMPEG or os.path.splitext(src)[1].lower() == ".mp3":
        return src, os.path.getsize(src)
    out = os.path.splitext(src)[0] + ".mp3"
    cmd = [FFMPEG, "-y", "-loglevel", "error", "-i", src, "-vn",
           "-c:a", "libmp3lame", "-b:a", "192k", out]
    if subprocess.run(cmd, timeout=1800).returncode != 0 or not os.path.exists(out):
        raise RuntimeError("konversi ke MP3 gagal")
    try:
        os.remove(src)
    except OSError:
        pass
    return out, os.path.getsize(out)


def direct_download(job, mode):
    url = job["url"]
    jobdir = os.path.join(DL_DIR, job["id"])
    os.makedirs(jobdir, exist_ok=True)
    meta = job.get("info") or {}
    dst = os.path.join(jobdir, meta.get("_filename") or name_from_url(url))
    tmp = dst + ".part"
    total = int(meta.get("filesize") or 0)
    got = 0
    job["stage"] = "downloading"
    job["got"] = 0

    with open(tmp, "wb") as f:
        for attempt in range(4):
            if total and got >= total:
                break
            try:
                r = _direct_get(url, got)
            except Exception as e:
                if attempt >= 2:
                    raise
                log("[direct] ulang %d: %s" % (attempt + 1, str(e)[:120]))
                time.sleep(2 + attempt * 3)
                continue
            try:
                # Kalau server mengabaikan header Range dan mengirim file penuh
                # (HTTP 200) padahal kita sudah punya sebagian, sambungan lama
                # bikin file rusak/duplikat. Mulai ulang dari nol.
                if got and r.status_code == 200:
                    log("[direct] server tidak dukung resume — unduh ulang dari awal")
                    f.seek(0)
                    f.truncate(0)
                    got = 0
                    job["got"] = 0
                for chunk in r.iter_content(64 * 1024):
                    if not chunk:
                        continue
                    f.write(chunk)
                    got += len(chunk)
                    job["got"] = got
                    job["pct"] = (got * 100.0 / total) if total else 0.0
            except Exception as e:
                log("[direct] putus: %s" % str(e)[:120])
                time.sleep(2)
            finally:
                try:
                    r.close()
                except Exception:
                    pass
                f.flush()
            if not total or got >= total:
                break

    size = os.path.getsize(tmp)
    if size == 0:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise RuntimeError("file kosong / tidak ada isi")
    if total and size + 4096 < total:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise RuntimeError("unduhan tidak lengkap (%s / %s)" % (human(size), human(total)))
    os.replace(tmp, dst)
    if mode == "audio":
        job["stage"] = "processing"
        return _to_mp3(dst, jobdir)
    return dst, size


def worker():
    while True:
        item = Q.get()
        jid, mode, height, playlist_all = item[:4]
        q_chat = item[4] if len(item) > 4 else None
        mode = MODE_ALIAS.get(mode, mode)
        job = JOBS.get(jid)
        if not job:
            # sesi sudah dibuang reaper: jangan sampai kuota user nyangkut
            if q_chat is not None:
                with LOCK:
                    ACTIVE_PER_USER[q_chat] = max(0, ACTIVE_PER_USER.get(q_chat, 1) - 1)
            Q.task_done()
            continue
        jobdir = os.path.join(DL_DIR, jid)
        job["stage"] = "downloading"
        job["pct"] = 0.0
        try:
            if (job.get("info") or {}).get("_direct"):
                job["title"] = job.get("title") or job["info"].get("title") or "media"
                path, size = direct_download(job, mode)
            else:
                opts = build_dl_opts(job, mode, height, playlist_all)
                with yt_dlp.YoutubeDL(opts) as ydl:
                    info = ydl.extract_info(job["url"], download=True)
                job["title"] = (info or {}).get("title") or job.get("title") or "file"
                found = newest_file(jobdir, mode)
                if not found:
                    raise RuntimeError("file hasil unduhan tidak ditemukan")
                path, size = found
            if mode == "sub":
                path = try_embed_subs(job, path)
                try:
                    size = os.path.getsize(path)
                except OSError:
                    pass
            ok = deliver(job, path, size, mode, jid)
            if not ok:
                job["stage"] = "error"
            else:
                job["stage"] = "done"
                try:
                    edit(job["chat_id"], job["message_id"],
                         "✅ <b>%s</b>\n📦 %s — terkirim." %
                         (esc(job["title"][:120]), human(size)))
                except Exception:
                    pass
        except Exception as e:
            msg = str(e)
            log("[job %s] error: %s" % (jid, msg[:300]))
            short = re.sub(r"\s+", " ", msg)[:180]
            m = re.search(r"(Video unavailable|Private video|HTTP Error 4\d\d|"
                          r"Unsupported URL|Sign in to confirm|not available)", msg, re.I)
            friendly = ("❌ Gagal: %s" % esc(m.group(1)) if m else
                        "❌ Gagal mengunduh.\n<code>%s</code>" % esc(short))
            edit(job["chat_id"], job["message_id"], friendly)
        finally:
            with LOCK:
                ACTIVE_PER_USER[job["chat_id"]] = max(0, ACTIVE_PER_USER.get(job["chat_id"], 1) - 1)
            _cleanup(jobdir, jid)
            Q.task_done()


def media_duration(path):
    """Durasi media dalam detik (0 kalau tidak terbaca)."""
    exe = shutil.which("ffprobe")
    if exe:
        try:
            out = subprocess.run(
                [exe, "-v", "error", "-show_entries", "format=duration",
                 "-of", "default=nw=1:nk=1", path],
                capture_output=True, text=True, timeout=120).stdout.strip()
            if out:
                return float(out)
        except Exception:
            pass
    if FFMPEG:
        try:
            r = subprocess.run([FFMPEG, "-hide_banner", "-i", path],
                               capture_output=True, text=True, timeout=120)
            m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", r.stderr or "")
            if m:
                return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
        except Exception:
            pass
    return 0.0


def split_media(job, path, mode, part_bytes):
    """Pecah file besar jadi beberapa bagian yang masih di bawah limit Telegram.

    Video/audio dipotong pakai stream copy (-c copy) — tanpa encode ulang, jadi
    cepat, kualitas utuh, dan tiap potongan tetap bisa diputar sendiri.
    Format lain (zip/rar/bin) dipecah biner per ukuran.
    """
    jobdir = os.path.dirname(path)
    outdir = os.path.join(jobdir, "parts")
    shutil.rmtree(outdir, ignore_errors=True)
    os.makedirs(outdir, exist_ok=True)
    size = os.path.getsize(path)
    ext = os.path.splitext(path)[1].lower() or ".bin"
    is_av = ext in MEDIA_EXT or ext in AUDIO_EXT

    if HAS_FFMPEG and is_av:
        dur = media_duration(path)
        if dur > 0:
            base_parts = max(2, int(math.ceil(size / float(part_bytes))))
            for attempt in range(3):
                n = base_parts + attempt * 2
                seg = max(4, int(math.ceil(dur / n)))
                for f in os.listdir(outdir):
                    try:
                        os.remove(os.path.join(outdir, f))
                    except OSError:
                        pass
                pattern = os.path.join(outdir, "part_%03d" + ext)
                cmd = [FFMPEG, "-y", "-loglevel", "error", "-i", path]
                if mode == "audio":
                    cmd += ["-vn", "-c:a", "copy"]
                else:
                    cmd += ["-c", "copy"]
                cmd += ["-f", "segment", "-segment_time", str(seg),
                        "-reset_timestamps", "1"]
                if mode == "audio" and ext == ".mp3":
                    # tanpa ini, segment muxer bingung mau bungkus mp3 ke apa
                    cmd += ["-segment_format", "mp3"]
                if ext in (".mp4", ".m4v", ".mov"):
                    cmd += ["-segment_format_options", "movflags=+faststart"]
                cmd.append(pattern)
                try:
                    subprocess.run(cmd, timeout=3600, check=False)
                except Exception as e:
                    log("[split] ffmpeg gagal: %s" % str(e)[:150])
                parts = sorted(os.path.join(outdir, f) for f in os.listdir(outdir))
                if len(parts) < 2:
                    break
                try:
                    if max(os.path.getsize(p) for p in parts) <= part_bytes:
                        return parts
                except OSError:
                    return None
                base_parts = len(parts) + 2

    # upaya terakhir: encode ulang supaya tiap bagian benar-benar di bawah limit
    # (dipakai kalau keyframe videonya jarang, potong-copy jadi kebablasan ukuran)
    if HAS_FFMPEG and is_av and os.environ.get("SPLIT_REENCODE", "1").strip() != "0":
        dur = media_duration(path)
        if 0 < dur <= 8 * 3600:
            n = max(2, int(math.ceil(size / float(part_bytes))) + 1)
            seg = max(4, int(math.ceil(dur / n)))
            kbps = max(240, int(part_bytes * 8 / float(seg) / 1000 * 0.82))
            for f in os.listdir(outdir):
                try:
                    os.remove(os.path.join(outdir, f))
                except OSError:
                    pass
            if mode == "audio":
                pattern = os.path.join(outdir, "part_%03d.mp3")
                cmd = [FFMPEG, "-y", "-loglevel", "error", "-i", path, "-vn",
                       "-c:a", "libmp3lame", "-b:a", "%dk" % max(64, kbps),
                       "-f", "segment", "-segment_time", str(seg),
                       "-reset_timestamps", "1", pattern]
            else:
                pattern = os.path.join(outdir, "part_%03d.mp4")
                cmd = [FFMPEG, "-y", "-loglevel", "error", "-i", path,
                       "-c:v", "libx264", "-preset", "veryfast",
                       "-b:v", "%dk" % max(150, kbps - 128),
                       "-maxrate", "%dk" % max(180, kbps - 96),
                       "-bufsize", "%dk" % (max(180, kbps - 96) * 2),
                       "-force_key_frames", "expr:gte(t,n_forced*%d)" % seg,
                       "-sc_threshold", "0",
                       "-c:a", "aac", "-b:a", "128k",
                       "-f", "segment", "-segment_time", str(seg),
                       "-reset_timestamps", "1",
                       "-segment_format_options", "movflags=+faststart", pattern]
            try:
                subprocess.run(cmd, timeout=7200, check=False)
            except Exception as e:
                log("[split] re-encode gagal: %s" % str(e)[:150])
            parts = sorted(os.path.join(outdir, f) for f in os.listdir(outdir))
            try:
                if len(parts) > 1 and max(os.path.getsize(p) for p in parts) <= part_bytes:
                    return parts
            except OSError:
                pass

    # fallback: pecah biner
    base = re.sub(r"[^\w\-.]+", "_",
                  os.path.splitext(os.path.basename(path))[0])[:80] or "file"
    parts = []
    with open(path, "rb") as fh:
        idx = 1
        while True:
            chunk = fh.read(int(part_bytes))
            if not chunk:
                break
            p = os.path.join(outdir, "%s.part%02d%s" % (base, idx, ext))
            with open(p, "wb") as o:
                o.write(chunk)
            parts.append(p)
            idx += 1
            if idx > MAX_PARTS + 1:
                return None
    return parts if len(parts) > 1 else None


def upload(job, path, size, mode, caption=None):
    """Kirim satu file ke Telegram (retry 429 / fallback ke dokumen)."""
    chat_id = job["chat_id"]
    cap = (caption if caption is not None else
           (job["title"] or os.path.basename(path)))[:900]
    fname = os.path.basename(path)
    ext = os.path.splitext(path)[1].lower()
    send_action(chat_id, "upload_audio" if mode == "audio" else "upload_video")
    if size and size > 150 * 1024 * 1024:
        # unggahan besar butuh waktu — kasih tanda biar user tidak mengira macet
        try:
            edit(chat_id, job["message_id"],
                 "📤 Mengunggah <b>%s</b> (%s) — satu file utuh, mohon tunggu…"
                 % (esc(cap[:120]), human(size)))
        except Exception:
            pass

    def post(method, field, mime, extra=None):
        d = {"chat_id": chat_id, "caption": cap, "supports_streaming": "true"}
        if extra:
            d.update(extra)
        with open(path, "rb") as fh:
            return session.post("%s/%s" % (API, method), timeout=1800, data=d,
                                files={field: (fname, fh, mime)})

    if mode == "audio":
        mime = {".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".opus": "audio/opus",
                ".ogg": "audio/ogg", ".webm": "audio/webm",
                ".aac": "audio/aac", ".wav": "audio/wav"}.get(ext, "audio/mpeg")
    else:
        mime = {"mp4": "video/mp4", "m4v": "video/mp4", "mkv": "video/x-matroska",
                "webm": "video/webm", "mov": "video/quicktime",
                "ts": "video/mp2t", "flv": "video/x-flv"}.get(
                    ext.lstrip("."), "video/mp4")

    tries = []
    if mode == "doc":
        tries.append(("sendDocument", "document", "application/octet-stream", None))
    elif mode == "audio":
        tries.append(("sendAudio", "audio", mime,
                      {"title": cap[:60], "performer": "ECLIPSE"}))
        tries.append(("sendDocument", "document", "application/octet-stream", None))
    else:
        tries.append(("sendVideo", "video", mime, None))
        tries.append(("sendDocument", "document", "application/octet-stream", None))

    last_desc = ""
    for method, field, mt, extra in tries:
        for _ in range(5):
            try:
                r = post(method, field, mt, extra)
            except Exception as e:
                last_desc = str(e)[:200]
                log("[upload] %s exc: %s" % (method, last_desc))
                time.sleep(3)
                continue
            j = {}
            try:
                j = r.json()
            except Exception:
                pass
            if j.get("ok"):
                return True
            last_desc = str(j.get("description", ""))[:200]
            log("[upload] %s gagal: %s" % (method, last_desc))
            low = last_desc.lower()
            if (j.get("error_code") in (413, 400)
                    and ("too large" in low or "too big" in low
                         or "entity too large" in low)):
                # limit bot ini ternyata lebih kecil dari perkiraan
                LAST_UPLOAD_TOOBIG["hit"] = True
                break
            if j.get("error_code") == 429 or "too many requests" in last_desc.lower():
                wait = (j.get("parameters") or {}).get("retry_after", 5)
                try:
                    wait = int(wait)
                except Exception:
                    wait = 5
                time.sleep(min(max(wait, 1) + 1, 180))
                continue
            break
    log("[upload] semua cara gagal: %s" % last_desc)
    return False


def upload_parts(job, parts, mode, binary_split=False):
    """Kirim potongan satu per satu (berurutan, ada jeda biar tidak kena flood)."""
    chat_id = job["chat_id"]
    title = job["title"] or "file"
    total = len(parts)
    last_mid = job["message_id"]
    for idx, p in enumerate(parts, 1):
        try:
            size = os.path.getsize(p)
        except OSError:
            size = 0
        cap = "%s\n📦 Bagian %d/%d" % (title[:800], idx, total)
        ok = upload(job, p, size, mode, caption=cap)
        if not ok:
            edit(chat_id, job["message_id"],
                 "❌ Bagian %d/%d gagal terkirim. Coba pilih format lain." % (idx, total))
            return False
        if idx < total:
            time.sleep(SEND_DELAY)
    if binary_split:
        note = ("✅ Semua %d bagian terkirim.\n"
                "Ini potongan biner (bukan video terpisah). Gabung dengan:\n"
                "• Windows: buka bagian 01 pakai 7-Zip, Extract → hasil utuh\n"
                "• Linux/Mac: <code>cat namafile.part* > hasil</code>\n"
                "(semua bagian harus ada di folder yang sama)" % total)
    else:
        note = ("✅ Semua %d bagian terkirim.\nTiap bagian bisa diputar sendiri. "
                "Kalau mau digabung jadi satu:\n"
                "<code>ffmpeg -f concat -safe 0 -i list.txt -c copy hasil.mp4</code>\n"
                "(list.txt = daftar file bagian, urut 01,02,03…)" % total)
    try:
        session.post("%s/sendMessage" % API,
                     data={"chat_id": chat_id, "text": note, "parse_mode": "HTML",
                           "reply_to_message_id": last_mid}, timeout=30)
    except Exception:
        pass
    return True


def fit_single(job, path, mode):
    """Perkecil media jadi SATU file yang muat di limit — TIDAK dipecah.

    Dipakai kalau file lebih besar dari batas server Bot API (misal video 2,4 GB
    di server lokal yang batasnya 2000 MB). Hasilnya tetap satu file utuh,
    cuma bitrate-nya diturunkan supaya muat.
    """
    if not HAS_FFMPEG:
        return None
    ext = os.path.splitext(path)[1].lower()
    is_av = ext in MEDIA_EXT or ext in AUDIO_EXT
    if not is_av:
        return None
    dur = media_duration(path)
    if dur <= 0:
        return None
    # target total bitrate (kbps) biar hasil akhir ~90% dari batas
    total_kbps = (MAX_UPLOAD * 8.0 / dur / 1000.0) * 0.90
    outdir = os.path.dirname(path)
    if mode == "audio" or ext in AUDIO_EXT:
        abr = int(max(64, min(320, total_kbps)))
        out = os.path.join(outdir, "utuh_audio.mp3")
        cmd = [FFMPEG, "-y", "-loglevel", "error", "-i", path, "-vn",
               "-c:a", "libmp3lame", "-b:a", "%dk" % abr, out]
    else:
        vbr = int(max(200, total_kbps - 128))
        out = os.path.join(outdir, "utuh_video.mp4")
        cmd = [FFMPEG, "-y", "-loglevel", "error", "-i", path,
               "-c:v", "libx264", "-preset", "veryfast",
               "-b:v", "%dk" % vbr,
               "-maxrate", "%dk" % int(vbr * 1.25),
               "-bufsize", "%dk" % int(vbr * 2),
               "-c:a", "aac", "-b:a", "128k",
               "-movflags", "+faststart", out]
    log("[fit] perkecil %s → target %dkbps (1 file)" % (os.path.basename(path), total_kbps))
    try:
        subprocess.run(cmd, timeout=7200, check=False)
    except Exception as e:
        log("[fit] ffmpeg gagal: %s" % str(e)[:150])
        return None
    try:
        return out if os.path.getsize(out) > 0 else None
    except OSError:
        return None


def deliver(job, path, size, mode, jid=None):
    """Kirim hasil unduhan sebagai SATU file utuh — tidak pernah dipecah.

    Urutan:
      1. muat di limit  → kirim apa adanya (utuh).
      2. pakai server Bot API lokal (2000MB) → kalau masih kebesaran,
         perkecil jadi satu file lalu kirim utuh.
      3. tidak bisa     → jelaskan cara mengaktifkan mode tanpa batas + tombol pilihan.
    (Pemecahan lama hanya jalan kalau AUTO_SPLIT=1 dinyalakan manual.)
    """
    chat_id = job["chat_id"]
    mid = job["message_id"]
    title = job["title"] or "file"

    # 1) kirim utuh apa adanya
    if size <= MAX_UPLOAD:
        LAST_UPLOAD_TOOBIG["hit"] = False
        ok = upload(job, path, size, mode)
        if ok:
            return True
        if not LAST_UPLOAD_TOOBIG["hit"]:
            return False
        log("[upload] ditolak ukuran — coba perkecil jadi satu file")

    # 2) server Bot API lokal aktif → perkecil, tetap satu file
    if LOCAL_API:
        edit(chat_id, mid,
             "📦 <b>%s</b>\n%s — di atas batas %s.\n"
             "Aku perkecil jadi <b>satu file utuh</b> (tidak dipecah), tunggu ya…"
             % (esc(title[:120]), human(size), human(MAX_UPLOAD)))
        fitted = fit_single(job, path, mode)
        if fitted:
            try:
                fsize = os.path.getsize(fitted)
            except OSError:
                fsize = 0
            LAST_UPLOAD_TOOBIG["hit"] = False
            if fsize and upload(job, fitted, fsize, mode):
                return True
        log("[fit] gagal memperkecil %s" % os.path.basename(path))

    # 3) pemecahan HANYA kalau diminta manual (AUTO_SPLIT=1)
    if AUTO_SPLIT:
        limit = SINGLE_LIMIT
        for _attempt in range(3):
            need = int(math.ceil(size / float(limit)))
            if need > MAX_PARTS:
                break
            edit(chat_id, mid,
                 "📦 <b>%s</b>\n%s — di atas limit %s.\n"
                 "Aku pecah jadi ±%d bagian dan kirim satu-satu, tunggu ya…"
                 % (esc(title[:120]), human(size), human(MAX_UPLOAD), need))
            parts = split_media(job, path, mode, limit)
            if parts:
                binary = ".part" in os.path.basename(parts[0])
                part_mode = "doc" if binary else mode
                LAST_UPLOAD_TOOBIG["hit"] = False
                ok = upload_parts(job, parts, part_mode, binary_split=binary)
                if ok or not LAST_UPLOAD_TOOBIG["hit"]:
                    return ok
                log("[split] Telegram menolak ukuran bagian — kecilkan 20% lalu ulang")
            else:
                log("[split] gagal memecah %s" % os.path.basename(path))
                break
            limit = max(10 * 1024 * 1024, int(limit * 0.8))

    # 4) tidak bisa kirim utuh → jelaskan + tombol pilihan kualitas
    rows = []
    if HAS_FFMPEG:
        rows.append([{"text": "🎵 Ambil MP3", "callback_data": "d|%s|a|0" % (jid or job["id"])}])
    rows.append([{"text": "📉 Video 480p", "callback_data": "d|%s|v|480" % (jid or job["id"])},
                 {"text": "📉 Video 360p", "callback_data": "d|%s|v|360" % (jid or job["id"])}])
    rows.append([{"text": "📄 Kirim sebagai dokumen",
                  "callback_data": "d|%s|d|0" % (jid or job["id"])}])
    edit(chat_id, mid,
         "⚠️ <b>%s</b>\nUkuran %s, batas kirim sekarang <b>%s</b> "
         "(mode: %s).\n\n"
         "<b>Penyebab paling mungkin:</b> %s\n\n"
         "<b>Yang perlu dibenerin:</b>\n%s\n\n"
         "Sementara ini pilih salah satu 👇"
         % (esc(title[:120]), human(size), human(MAX_UPLOAD),
            "server Bot API lokal" if LOCAL_API else "server resmi Telegram",
            esc(_limit_reason()), _fix_steps()),
         {"inline_keyboard": rows})
    return False


def _fix_steps():
    """Langkah perbaikan yang DISESUAIKAN dengan kondisi nyata di container."""
    if not API_ID or not API_HASH_KEY:
        return ("1. my.telegram.org → <i>API development tools</i> → salin "
                "api_id &amp; api_hash\n"
                "2. Variables service INI → tambah <code>API_ID</code> + "
                "<code>API_HASH</code>\n"
                "3. Redeploy")
    if not BOTAPI_BIN:
        return ("1. Biner telegram-bot-api tidak ada di image → build masih lewat "
                "Nixpacks\n"
                "2. Settings → Build → Builder = <b>Dockerfile</b> (file Dockerfile "
                "sudah ada di project)\n"
                "3. Redeploy, lalu kirim /diag — harus muncul "
                "<code>binari_botapi: /usr/local/bin/…</code>")
    if BOTAPI.get("state") == "failed":
        return ("1. API_ID/API_HASH sudah terpasang, tapi server lokal gagal nyala\n"
                "2. Cek <code>/diag</code> baris <b>alasan</b> + <b>log_botapi</b> "
                "(biasanya API_ID/API_HASH salah, atau container kehabisan RAM)\n"
                "3. Pastikan hanya 1 instance jalan, lalu redeploy")
    return ("1. Kirim <code>/diag</code> — lihat baris <b>server_lokal</b>\n"
            "2. Kalau <i>tertutup</i>, tunggu ±1 menit (watchdog menyalakannya lagi)\n"
            "3. Masih gagal → redeploy dengan Builder = Dockerfile")


def send_action(chat_id, action):
    try:
        session.post("%s/sendChatAction" % API,
                     data={"chat_id": chat_id, "action": action}, timeout=15)
    except Exception:
        pass


def _cleanup(jobdir, jid):
    try:
        shutil.rmtree(jobdir, ignore_errors=True)
    except Exception:
        pass
    # job disimpan sebentar supaya tombol "resolusi kecil / MP3 / dokumen"
    # setelah gagal-kirim masih bisa dipakai (ID-nya tidak langsung mati).
    job = JOBS.get(jid)
    if job is not None:
        job["stage"] = "expired"
        job["_expire"] = time.time() + INFO_TTL
    PENDING.pop(jid, None)

# ------------------------------------------------------------- progress -----


def progress_loop():
    while True:
        time.sleep(9)
        now = time.time()
        for jid, job in list(JOBS.items()):
            if job.get("_expire") and now > job["_expire"]:
                JOBS.pop(jid, None)
        for job in list(JOBS.values()):
            try:
                if job["stage"] not in ("downloading", "processing"):
                    continue
                if now - job.get("last_edit", 0) < 8:
                    continue
                pct = job.get("pct", 0.0)
                if job["stage"] == "processing":
                    txt = "⚙️ <b>%s</b>\nMenggabung / convert audio…" % esc(job.get("title") or "…")
                else:
                    tail = ""
                    if job.get("got") and not job.get("pct"):
                        tail = " · %s terunduh" % human(job["got"])
                    txt = "⬇️ <b>%s</b>\n<code>%s</code>%s" % (
                        esc((job.get("title") or "mengunduh…")[:80]), bar(pct), tail)
                job["last_edit"] = now
                edit(job["chat_id"], job["message_id"], txt)
            except Exception:
                pass

# ------------------------------------------------------------- handlers -----

WELCOME = (
    "👋 <b>Halo!</b> Aku ECLIPSE.\n\n"
    "<b>Perintah:</b>\n"
    "• /start — mulai\n"
    "• /menu — semua perintah\n"
    "• /imagine &lt;prompt&gt; — buat gambar\n"
    "• /code &lt;tugas&gt; — bantu coding\n"
    "• /translate &lt;teks&gt; — terjemah\n"
    "• /summarize &lt;teks&gt; — ringkas\n"
    "• /analyze &lt;file/teks&gt; — analisis\n"
    "• /search &lt;query&gt; — cari info\n"
    "• /profile — profilmu\n"
    "• /leaderboard — peringkat\n"
    "• /help — bantuan\n\n"
    "<b>Tool bebas:</b>\n"
    "• <code>bikin website landingpage</code>\n"
    "• <code>cheat free fire</code>\n"
    "• <code>crack /path/file</code>\n"
    "• <code>re disasm /bin/ls</code>\n\n"
    "<b>Media:</b> kirim link video / <code>/mp3 &lt;link&gt;</code>"
)


def handle_message(msg):
    chat = msg.get("chat") or {}
    chat_id = chat.get("id")
    if not chat_id:
        return
    frm = msg.get("from") or {}
    uid = frm.get("id") or chat_id
    mid = msg.get("message_id")
    text = (msg.get("text") or msg.get("caption") or "").strip()

    if store.is_banned(uid):
        return

    store.touch_user(uid, frm.get("username") or "", frm.get("first_name") or "")

    ok, why = security.check(uid, text)
    if not ok:
        if why == "mute":
            left = security.mute_left(uid)
            if left:
                send(chat_id, "⏳ Sabar ya, %d detik lagi." % left)
        else:
            send(chat_id, "⚠️ Terlalu banyak pesan sekaligus. Tunggu sebentar ya.")
        return

    _cmd = (text.split()[0] if text else "").split("@")[0].lower()
    if _cmd in ("/diag", "/status", "/cek"):
        if uid not in security.ADMINS:
            send(chat_id, "Perintah ini khusus admin (OWNER_ID).")
            return
        send(chat_id, diag_text(), reply_to=mid)
        return

    if msg.get("document"):
        doc = msg["document"]
        cap = (msg.get("caption") or "").strip()
        if cap.lower().startswith("/doc add"):
            try:
                file_id = doc.get("file_id")
                fpath = api("getFile", file_id=file_id)
                if fpath and fpath.get("file_path"):
                    # mode Bot API lokal (--local) balikin path absolut di disk,
                    # bukan URL — jadi dibaca langsung, tidak lewat HTTP.
                    local_fp = fpath["file_path"]
                    if os.path.isabs(local_fp) and os.path.exists(local_fp):
                        with open(local_fp, "r", encoding="utf-8", errors="ignore") as fh:
                            raw_text = fh.read()
                        name = cap[8:].strip() or doc.get("file_name") or "doc.txt"
                        saved = extras.save_doc(name, raw_text)
                        send(chat_id, f"dokumen disimpan: `{saved}`", reply_to=mid)
                        return
                    url = "%s/%s" % (FILE_API, local_fp)
                    r = session.get(url, timeout=30)
                    name = cap[8:].strip() or doc.get("file_name") or "doc.txt"
                    saved = extras.save_doc(name, r.text)
                    send(chat_id, f"dokumen disimpan: `{saved}`", reply_to=mid)
                    return
            except Exception:
                log("[doc-add] %s" % traceback.format_exc()[:200])
        try:
            menu.handle_document(uid, chat_id, mid, doc)
        except Exception:
            log("[doc] %s" % traceback.format_exc()[:300])
        return

    if msg.get("photo"):
        try:
            menu.handle_photo(uid, chat_id, mid, msg["photo"])
        except Exception:
            log("[photo] %s" % traceback.format_exc()[:300])
        return

    if not text:
        return

    # --- perintah utama ---
    try:
        if commands.handle(uid, chat_id, mid, text):
            return
    except Exception:
        log("[commands] %s" % traceback.format_exc()[:300])

    # --- /model ---
    mres = ds.handle_model_command(text, uid)
    if mres:
        send(chat_id, mres, reply_to=mid)
        return

    # --- /doc /run /search ---
    if text.startswith("/doc"):
        res = extras.handle_doc_command(text, uid=uid)
        if res:
            send(chat_id, res, reply_to=mid)
            return

    if text.startswith("/run "):
        res = extras.handle_code_command(text, uid=uid)
        if res:
            send(chat_id, res, reply_to=mid)
            return

    if text.lower().startswith("/search "):
        q = text[8:].strip()
        res = extras.web_search(q)
        send(chat_id, res, reply_to=mid)
        return

    # --- ECLIPSE tool router ---
    try:
        routed = route_dispatch(text, uid=uid)
    except Exception:
        routed = None
        log("[router] %s" % traceback.format_exc()[:300])
    if routed:
        if isinstance(routed, dict):
            send(chat_id, routed.get("text") or "selesai.", reply_to=mid)
            fp = routed.get("file")
            if fp:
                try:
                    send_doc(chat_id, fp, os.path.basename(fp), reply_to=mid)
                except Exception:
                    log("[send_doc] %s" % traceback.format_exc()[:200])
        else:
            send(chat_id, routed, reply_to=mid)
        return

    # --- menu bawaan ---
    try:
        if menu.handle_text(uid, chat_id, mid, text):
            return
    except Exception:
        log("[menu] %s" % traceback.format_exc()[:400])

    # --- link / AI ---
    low = text.lower()
    audio_first = low.startswith("/mp3") or low.startswith("/audio")
    m = URL_RE.search(text)

    if not m:
        if ds.ready():
            try:
                hist = []
                try:
                    from features import agent as _agent
                    turns = _agent.recall(uid, 8)
                    hist = [{"role": "user" if t.get("r") == "u" else "assistant",
                             "content": t.get("t", "")} for t in turns]
                except Exception:
                    pass
                answer = ds.ask(text, history=hist, uid=uid)
                if answer:
                    send(chat_id, answer, reply_to=mid)
                    try:
                        from features import agent as _agent
                        _agent.remember(uid, "u", text)
                        _agent.remember(uid, "b", answer[:300])
                    except Exception:
                        pass
                    return
            except Exception:
                log("[deepseek] %s" % traceback.format_exc()[:300])

        send(chat_id, "Kirim link video ya, atau buka /menu untuk fitur lain.", reply_to=mid)
        return

    url = m.group(0).rstrip(").,]")

    with LOCK:
        pend = sum(1 for j in PENDING.values() if j["chat_id"] == chat_id)
        if pend >= MAX_PENDING_PER_USER:
            send(chat_id, "⏳ Antreanmu sudah penuh. Tunggu yang lain selesai dulu ya.", reply_to=mid)
            return

    note = send(chat_id, "🔍 Cek link dulu…", reply_to=mid)
    if not note:
        return
    note_id = note.get("message_id")
    store.bump(uid, "downloads")
    job = new_job(url, chat_id, uid, note_id)
    PENDING[job["id"]] = job

    def run_probe():
        try:
            info = probe(url)
            job["info"] = info
            job["title"] = info.get("title") or ""
            if audio_first:
                PENDING.pop(job["id"], None)
                if ACTIVE_PER_USER.get(chat_id, 0) >= 1:
                    edit(chat_id, note_id, "⏳ Antrean: <b>%s</b> (MP3)" % esc(job["title"][:90]))
                else:
                    ACTIVE_PER_USER[chat_id] = ACTIVE_PER_USER.get(chat_id, 0) + 1
                    edit(chat_id, note_id, "⬇️ <b>%s</b>\nMengunduh MP3…" % esc(job["title"][:90]))
                try:
                    Q.put((job["id"], "audio", 0, False, chat_id), timeout=5)
                except Exception:
                    with LOCK:
                        ACTIVE_PER_USER[chat_id] = max(0, ACTIVE_PER_USER.get(chat_id, 1) - 1)
                    edit(chat_id, note_id, "❌ Antrean server penuh. Coba lagi sebentar.")
                return
            edit(chat_id, note_id, info_text(job), menu_keyboard(job))
        except Exception as e:
            PENDING.pop(job["id"], None)
            JOBS.pop(job["id"], None)
            log("[probe] %s" % str(e)[:200])
            msg2 = re.sub(r"\s+", " ", str(e))[:160]
            edit(chat_id, note_id, "❌ Link tidak bisa dibaca.\n<code>%s</code>" % esc(msg2))

    threading.Thread(target=run_probe, daemon=True).start()


def handle_callback(cb):
    data = cb.get("data") or ""
    cb_id = cb.get("id")
    msg = cb.get("message") or {}
    chat_id = (msg.get("chat") or {}).get("id")
    mid = msg.get("message_id")
    uid = (cb.get("from") or {}).get("id")

    if uid and chat_id and data.startswith("c:"):
        try:
            if commands.handle_callback(uid, chat_id, mid, data, cb_id):
                return
        except Exception:
            log("[cmd-cb] %s" % traceback.format_exc()[:200])

    if uid and chat_id:
        try:
            if menu.handle_callback(uid, chat_id, mid, data, cb_id):
                return
        except Exception:
            log("[cb] %s" % traceback.format_exc()[:300])

    if not data.startswith("d|"):
        answer_cb(cb_id)
        return

    parts = data.split("|")
    if len(parts) < 4:
        answer_cb(cb_id)
        return

    jid, mode, val = parts[1], parts[2], parts[3]
    playlist_all = len(parts) > 4 and parts[4] == "all"
    job = JOBS.get(jid) or PENDING.get(jid)
    if not job:
        answer_cb(cb_id, "Sesi ini sudah kedaluwarsa — kirim link-nya lagi ya.", alert=True)
        return

    height = 0
    if mode == "v" and val not in ("best", ""):
        try:
            height = int(val)
        except Exception:
            height = 0

    with LOCK:
        if ACTIVE_PER_USER.get(chat_id, 0) >= 2:
            answer_cb(cb_id, "Masih ada unduhan jalan. Tunggu sebentar ya.", alert=True)
            return
        ACTIVE_PER_USER[chat_id] = ACTIVE_PER_USER.get(chat_id, 0) + 1
        PENDING.pop(jid, None)

    answer_cb(cb_id, "Oke, mulai…")
    if mode == "a":
        label = "MP3 192k"
    elif mode == "d":
        label = "Dokumen"
    else:
        label = ("%dp" % height) if height else ("Video" if mode == "v" else "Video + subtitle")
    note = ("⏳ <b>%s</b>\nAntrean: %s" % (esc((job.get("title") or "video")[:90]), label))
    if playlist_all:
        note += " · playlist (maks 10)"
    edit(chat_id, mid, note)
    try:
        Q.put((jid, mode, height, playlist_all, chat_id), timeout=5)
    except Exception:
        with LOCK:
            ACTIVE_PER_USER[chat_id] = max(0, ACTIVE_PER_USER.get(chat_id, 1) - 1)
        edit(chat_id, mid, "❌ Antrean server penuh. Coba lagi sebentar.")

# ---------------------------------------------------------------- main ------


def load_offset():
    p = os.path.join(BASE, "offset.txt")
    try:
        return int(open(p).read().strip())
    except Exception:
        return 0


def save_offset(v):
    try:
        with open(os.path.join(BASE, "offset.txt"), "w") as f:
            f.write(str(v))
    except Exception:
        pass


def cleanup_old_dirs():
    try:
        cutoff = time.time() - 3600
        for d in os.listdir(DL_DIR):
            p = os.path.join(DL_DIR, d)
            if os.path.isdir(p) and os.path.getmtime(p) < cutoff:
                shutil.rmtree(p, ignore_errors=True)
    except Exception:
        pass


def start_health_server():
    """Kalau di-deploy sebagai Web Service (Railway/Render/Koyeb), platform
    mengharuskan ada port yang listen. Tanpa ini service dianggap mati.
    Bonus: /status dan /diag menampilkan kondisi server Bot API lokal sebagai
    JSON — bisa dibuka dari browser, tidak perlu lihat log."""
    port = _env_int("PORT", 0)
    if not port:
        return
    try:
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        class _H(BaseHTTPRequestHandler):
            def do_GET(self):
                path = (self.path or "/").split("?")[0].rstrip("/") or "/"
                if path in ("/status", "/diag", "/health"):
                    try:
                        data = json.dumps(diag_text(html_out=False),
                                          ensure_ascii=False, indent=2).encode()
                        ctype = "application/json; charset=utf-8"
                    except Exception as e:
                        data = json.dumps({"error": str(e)[:200]}).encode()
                        ctype = "application/json"
                else:
                    data = (b"ECLIPSE bot alive\n"
                            b"cek status: /status\n")
                    ctype = "text/plain; charset=utf-8"
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *a):
                pass

        srv = ThreadingHTTPServer(("0.0.0.0", port), _H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        log("health server di port %d (status: /status)" % port)
    except Exception as e:
        log("[health] gagal buka port %d: %s" % (port, str(e)[:120]))


def jobs_reaper():
    """Buang sesi lama dari memori (dulu JOBS/PENDING tidak pernah dibersihkan)."""
    while True:
        time.sleep(120)
        try:
            now = time.time()
            with LOCK:
                for jid, job in list(JOBS.items()):
                    expire = job.get("_expire") or (job.get("created", now) + INFO_TTL)
                    if now > expire:
                        JOBS.pop(jid, None)
                for jid, job in list(PENDING.items()):
                    if now > job.get("created", now) + INFO_TTL:
                        PENDING.pop(jid, None)
                for cid, n in list(ACTIVE_PER_USER.items()):
                    if n <= 0:
                        ACTIVE_PER_USER.pop(cid, None)
            cleanup_old_dirs()
        except Exception:
            pass


def main():
    global API, API_ROOT, FILE_API, LOCAL_API, MAX_UPLOAD, SINGLE_LIMIT
    if TOKEN_ERROR:
        log("FATAL: BOT_TOKEN %s" % TOKEN_ERROR)
        log("Perbaiki: set environment variable BOT_TOKEN di dashboard hosting, "
            "isinya token dari @BotFather (contoh 123456789:AAH...). "
            "Kalau bot pernah di-revoke/regenerate, ambil token baru.")
        sys.exit(2)
    log("boot | token=%s…%s (%d char) | ffmpeg=%s | yt-dlp=%s | ai=%s"
        % (TOKEN[:6], TOKEN[-4:], len(TOKEN), FFMPEG or "TIDAK ADA",
           yt_dlp.version.__version__, "on" if ds.ready() else "OFF"))
    if not HAS_FFMPEG:
        log("[warn] ffmpeg tidak ketemu — MP3 & pemecahan video tidak jalan. "
            "Pakai Dockerfile yang sudah disertakan, atau pasang paket ffmpeg.")
    if not LOCAL_API and _env_int("UPLOAD_LIMIT_MB", 0) > 50:
        log("[warn] UPLOAD_LIMIT_MB > 50 tanpa Bot API lokal — diturunkan ke 50MB "
            "(batas keras Telegram). Pakai server Bot API lokal kalau mau 2GB.")

    start_health_server()

    # ---- server Bot API lokal: dinyalakan & diawasi DARI SINI --------------
    # Tidak lagi bergantung pada entrypoint.sh / CMD image. Jadi walaupun
    # Start Command di hosting diganti "python3 bot.py", mode tanpa-pecah
    # tetap nyala.
    log("[boot] start dari %s | API_ID %s | API_HASH %s | binari %s"
        % ("entrypoint.sh" if BOOT["entrypoint"] != "-" else "start command langsung",
           "ADA" if API_ID else "KOSONG", "ADA" if API_HASH_KEY else "KOSONG",
           BOTAPI_BIN or "TIDAK ADA"))
    if API_ID and API_HASH_KEY:
        ok, why = _start_local_botapi(wait=_env_int("BOTAPI_WAIT", 150))
        log("[botapi] %s | %s" % ("SIAP" if ok else "GAGAL", why))
        if not ok:
            log("[botapi] karena itu batas kirim sementara %s. Kirim /diag untuk detail."
                % human(50 * 1024 * 1024))
    else:
        log("[botapi] API_ID/API_HASH tidak terlihat — batas kirim %s. "
            "Isi keduanya di Variables (service yang SAMA), lalu redeploy."
            % human(49 * 1024 * 1024))

    if _api_raw and not LOCAL_API:
        # env TELEGRAM_API_BASE menunjuk lokal tapi server tidak siap → pakai resmi
        log("[botapi] base lokal tidak merespons — sementara pakai api.telegram.org")
        _use_api_root("https://api.telegram.org")

    if LOCAL_API:
        log("mode TANPA PECAH aktif | Bot API lokal %s | batas kirim %s satu file"
            % (API_ROOT, human(MAX_UPLOAD)))
    else:
        log("[info] Bot API resmi (batas %s/file) — penyebab: %s"
            % (human(MAX_UPLOAD), _limit_reason()))

    threading.Thread(target=botapi_watchdog, daemon=True).start()

    me = api("getMe")
    if not me:
        e = LAST_API_ERROR
        log("FATAL: getMe gagal — HTTP %s / code %s / %s"
            % (e["status"] or "-", e["code"] or "-", e["desc"] or "tanpa keterangan"))
        if e["code"] == 401 or "Unauthorized" in e["desc"]:
            log("Artinya: token DITOLAK Telegram (dicabut/di-revoke atau salah ketik). "
                "Buka @BotFather -> /mybots -> API Token -> Revoke lalu salin yang baru.")
        elif e["code"] == 404 or e["status"] == 404:
            log("Artinya: URL/token tidak dikenali. Biasanya token ada karakter "
                "kepotong, atau TELEGRAM_API_BASE diisi alamat yang salah.")
        elif e["status"] == 0:
            log("Artinya: tidak bisa menghubungi api.telegram.org dari server ini "
                "(jaringan/DNS/proxy hosting). Coba redeploy atau ganti region.")
        else:
            log("Artinya: respons aneh dari server. Jalankan `python3 cek-token.py` "
                "untuk lihat HTTP status + isi respons mentahnya.")
        sys.exit(3)
    log("start as @%s | ffmpeg=%s" % (me.get("username"), HAS_FFMPEG))

    # Laporan status sekali ke admin tiap boot — biar tidak perlu tebak-tebakan
    # lagi soal "API_ID sudah diisi tapi masih 50 MB".
    try:
        head = ("✅ <b>Boot OK</b> sebagai @%s\n"
                "Mode: <b>%s</b>\nBatas kirim: <b>%s</b>\n%s"
                % (me.get("username"), "TANPA PECAH (server lokal)" if LOCAL_API
                   else "resmi (maks 50 MB)", human(MAX_UPLOAD),
                   "" if LOCAL_API else "Penyebab: %s\n" % esc(_limit_reason())))
        for a in sorted(security.ADMINS)[:2]:
            send(a, head + "\nKirim /diag kapan pun untuk cek status lengkap.")
    except Exception:
        pass

    register_commands()

    if api("deleteWebhook", drop_pending_updates="false") is None:
        log("[startup] peringatan: deleteWebhook gagal; periksa webhook / konfigurasi Telegram")

    store.init()
    security.load_admins()
    tg.api = api
    tg.send = send
    tg.edit = edit
    tg.esc = esc
    tg.session = session
    tg.set_base(API)
    ftools.cleanup()
    log("fitur aktif | admin=%s | ai=%s | router=on | extras=on" % (
        ",".join(str(x) for x in sorted(security.ADMINS)) or "-",
        "on" if ds.ready() else "OFF"))

    try:
        ds.test_connection()
    except Exception:
        log("[ai-test] %s" % traceback.format_exc()[:200])

    cleanup_old_dirs()
    for _ in range(WORKERS):
        threading.Thread(target=worker, daemon=True).start()
    threading.Thread(target=progress_loop, daemon=True).start()
    threading.Thread(target=jobs_reaper, daemon=True).start()

    offset = load_offset()
    while True:
        try:
            r = session.get("%s/getUpdates" % API, timeout=70,
                            params={"timeout": 50, "offset": offset,
                                    "allowed_updates": json.dumps(
                                        ["message", "callback_query"])})
            try:
                j = r.json()
            except Exception:
                time.sleep(3)
                continue
            if not j.get("ok"):
                desc = str(j.get("description") or "")
                CONFLICT["n"] += 1
                if "Conflict" in desc or "terminated by other" in desc:
                    log("[poll] KONFLIK: ada instance LAIN memakai token yang sama "
                        "(update Telegram diperebutkan). Sisakan 1 service / 1 replica. "
                        "terjadi %d kali" % CONFLICT["n"])
                    _notice_once(
                        "notice",
                        "⚠️ <b>Ada 2 instance bot jalan dengan token yang sama.</b>\n"
                        "Telegram cuma mengirim update ke salah satu, jadi sebagian "
                        "permintaan dilayani instance LAMA (yang masih batas 50 MB).\n"
                        "→ Stop/hapus service atau deployment lama, sisakan satu yang "
                        "paling baru. Ini sebabnya hasilnya kadang beda-beda.")
                else:
                    log("[poll] %s" % desc[:160])
                time.sleep(5)
                continue
            for u in j.get("result", []):
                offset = u["update_id"] + 1
                save_offset(offset)
                try:
                    if "message" in u:
                        handle_message(u["message"])
                    elif "callback_query" in u:
                        handle_callback(u["callback_query"])
                except Exception:
                    log("[handle] %s" % traceback.format_exc()[:400])
        except requests.exceptions.ReadTimeout:
            continue
        except KeyboardInterrupt:
            break
        except Exception:
            log("[poll] %s" % str(traceback.format_exc())[:300])
            time.sleep(5)


if __name__ == "__main__":
    main()
