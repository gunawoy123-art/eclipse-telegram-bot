#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ECLIPSE Telegram bot
- auto-install Deno untuk yt-dlp YouTube JS challenge
- AI lewat features/ai_chain.py (claude -> deepseek/BG -> paksa), anti-penolakan
"""
import os
import re
import sys
import time
import json
import uuid
import shutil
import queue
import hashlib
import threading
import traceback
import subprocess
import urllib.parse
import zipfile
import io

BASE = os.path.dirname(os.path.abspath(__file__))
_vendor = os.path.join(BASE, "vendor")
if os.path.isdir(_vendor) and _vendor not in sys.path:
    sys.path.insert(0, _vendor)

import requests  # noqa: E402
import yt_dlp  # noqa: E402
import video_fix as vfix  # noqa: E402

for _p in (BASE, os.path.join(BASE, "features")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import store  # noqa: E402
import security  # noqa: E402
import menu  # noqa: E402
import tools as ftools  # noqa: E402
from features.tgapi import tg  # noqa: E402
from features.router import dispatch as route_dispatch  # noqa: E402
from features import ai_chain as ds  # noqa: E402  # >>> CLAUDE (dulu: deepseek)
from features import extras  # noqa: E402
from features import commands  # noqa: E402

# ---------------------------------------------------------------- config ----
DL_DIR = os.path.join(BASE, "downloads")
os.makedirs(DL_DIR, exist_ok=True)

WORKERS = 2
MAX_PENDING_PER_USER = 3
PENDING_TTL = 120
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


def find_js_runtime():
    for name in ("deno", "node", "bun"):
        p = shutil.which(name)
        if p:
            return name, p
    for p in (os.path.join(BASE, "deno"),
              os.path.expanduser("~/.deno/bin/deno"),
              "/root/.deno/bin/deno",
              "/usr/local/bin/deno",
              "/usr/bin/deno"):
        if os.path.isfile(p) and os.access(p, os.X_OK):
            return "deno", p
    return None, None


def ensure_deno():
    """kalau deno nggak ada, download otomatis ke /app/deno."""
    global JS_RUNTIME, JS_RUNTIME_PATH, HAS_JS
    if HAS_JS and JS_RUNTIME_PATH:
        return
    deno_bin = os.path.join(BASE, "deno")
    if os.path.isfile(deno_bin) and os.access(deno_bin, os.X_OK):
        JS_RUNTIME, JS_RUNTIME_PATH, HAS_JS = "deno", deno_bin, True
        os.environ["PATH"] = BASE + os.pathsep + os.environ.get("PATH", "")
        return
    url = "https://github.com/denoland/deno/releases/latest/download/deno-x86_64-unknown-linux-gnu.zip"
    try:
        print("[deno] downloading...", flush=True)
        r = requests.get(url, timeout=120)
        if r.status_code == 200:
            with zipfile.ZipFile(io.BytesIO(r.content)) as z:
                z.extract("deno", BASE)
            os.chmod(deno_bin, 0o755)
            JS_RUNTIME, JS_RUNTIME_PATH, HAS_JS = "deno", deno_bin, True
            os.environ["PATH"] = BASE + os.pathsep + os.environ.get("PATH", "")
            print("[deno] installed: %s" % deno_bin, flush=True)
        else:
            print("[deno] download failed HTTP %s" % r.status_code, flush=True)
    except Exception as e:
        print("[deno] error: %s" % e, flush=True)


FFMPEG = find_ffmpeg()
HAS_FFMPEG = bool(FFMPEG)
JS_RUNTIME, JS_RUNTIME_PATH = find_js_runtime()
HAS_JS = bool(JS_RUNTIME)
ensure_deno()

COOKIES = os.path.join(BASE, "cookies.txt")
if not os.path.exists(COOKIES):
    COOKIES = None

if JS_RUNTIME_PATH:
    _bin_dir = os.path.dirname(JS_RUNTIME_PATH)
    if _bin_dir not in os.environ.get("PATH", ""):
        os.environ["PATH"] = _bin_dir + os.pathsep + os.environ.get("PATH", "")


def load_token():
    tok = (os.environ.get("BOT_TOKEN") or os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()
    if tok:
        return tok
    for name in ("token.txt", ".env"):
        p = os.path.join(BASE, name)
        if os.path.exists(p):
            txt = open(p, encoding="utf-8", errors="ignore").read()
            if name == ".env":
                m = re.search(r"(?:BOT_TOKEN|TELEGRAM_BOT_TOKEN)\s*=\s*(\S+)", txt)
                if m:
                    return m.group(1).strip().strip('"').strip("'")
            else:
                t = txt.strip()
                if t:
                    return t.splitlines()[0].strip()
    return ""


TOKEN = load_token()

def _env(*names):
    for _n in names:
        _v = (os.environ.get(_n) or "").strip()
        if _v:
            return _v
    return ""


API_ID = _env("API_ID", "TELEGRAM_API_ID")
API_HASH = _env("API_HASH", "TELEGRAM_API_HASH")
BOTAPI_PORT = int(_env("BOTAPI_PORT") or 8081)
BOTAPI_DIR = _env("BOTAPI_DIR") or "/data/botapi"

# Nama env-nya dulu cuma satu (TG_API_BASE), sementara entrypoint mengekspor
# TELEGRAM_API_BASE → di Railway nilainya tidak pernah kebaca, jadi bot terus
# mengira masih di api.telegram.org (batas 50 MB) dan video dipotong 45 MB.
_api_base = _env("TG_API_BASE", "TELEGRAM_API_BASE", "BOTAPI_BASE").rstrip("/")
USE_LOCAL_API = bool(_api_base)


def _port_open(port, host="127.0.0.1", timeout=1.0):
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


if (not _api_base) and API_ID and API_HASH and _port_open(BOTAPI_PORT):
    _api_base = "http://127.0.0.1:%d" % BOTAPI_PORT
    USE_LOCAL_API = True


def _make_api(base):
    base = (base or "").strip().rstrip("/")
    if base.endswith("/bot"):
        return "%s%s" % (base, TOKEN)
    return "%s/bot%s" % (base, TOKEN)


API = (_make_api(_api_base) if USE_LOCAL_API
       else "https://api.telegram.org/bot%s" % TOKEN)

MAX_UPLOAD = 5 * 1024 * 1024 * 1024
# Batas aman satu file. Kalau pakai server Bot API lokal → 1900 MB sebuah file.
# Kalau masih server cloud → 48 MB (di bawah 50 MB).
TG_PART_SIZE = (1900 if USE_LOCAL_API else 48) * 1024 * 1024

session = requests.Session()
session.headers.update({"User-Agent": "eclipse-bot/3.7"})


def upload_limit():
    """Batas ukuran SATU file yang bisa dikirim sekarang (byte)."""
    if USE_LOCAL_API:
        try:
            mb = float(_env("UPLOAD_LIMIT_MB") or 2000)
        except Exception:
            mb = 2000.0
        mb = max(60.0, min(mb, 2000.0))
        return int(mb * 1024 * 1024) - (8 * 1024 * 1024)
    return 48 * 1024 * 1024


def file_url_base():
    if USE_LOCAL_API:
        return API.replace("/bot", "/file/bot", 1)
    return "https://api.telegram.org/file/bot%s" % TOKEN


# ---------------------------------------------------------------------------
# Server Bot API lokal: dinyalakan dari dalam bot sendiri (tidak bergantung
# pada entrypoint / start command Railway). Ini satu-satunya cara kirim video
# besar sebagai SATU file utuh.
# ---------------------------------------------------------------------------
_BOTAPI_PROC = None


def _adopt_local(base):
    global _api_base, USE_LOCAL_API, API, TG_PART_SIZE
    base = base.rstrip("/")
    if _api_base == base and USE_LOCAL_API:
        return True
    _api_base = base
    USE_LOCAL_API = True
    API = _make_api(base)
    TG_PART_SIZE = upload_limit()
    try:
        tg.set_base(API)
    except Exception:
        pass
    log("[botapi] pakai server lokal %s | batas satu file %s" % (base, human(upload_limit())))
    return True


def ensure_local_api(wait=True):
    """Pastikan server Bot API lokal hidup. Return True kalau siap dipakai."""
    global _BOTAPI_PROC
    base = "http://127.0.0.1:%d" % BOTAPI_PORT
    if _port_open(BOTAPI_PORT):
        return _adopt_local(base)
    binp = shutil.which("telegram-bot-api") or ""
    if not binp:
        for cand in ("/usr/local/bin/telegram-bot-api", "/usr/bin/telegram-bot-api",
                     os.path.join(BASE, "telegram-bot-api")):
            if os.path.exists(cand) and os.access(cand, os.X_OK):
                binp = cand
                break
    if not binp or not API_ID or not API_HASH:
        log("[botapi] biner/API_ID/API_HASH tidak lengkap → tetap batas %s" % human(upload_limit()))
        return False
    try:
        os.makedirs(BOTAPI_DIR, exist_ok=True)
    except Exception:
        pass
    try:
        _BOTAPI_PROC = subprocess.Popen(
            [binp, "--api-id=%s" % API_ID, "--api-hash=%s" % API_HASH,
             "--local", "--http-port=%d" % BOTAPI_PORT,
             "--dir=%s" % BOTAPI_DIR, "--temp-dir=/tmp/botapi-tmp",
             "--log=/tmp/telegram-bot-api.log"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True)
    except Exception as e:
        log("[botapi] gagal start: %s" % str(e)[:160])
        return False
    if not wait:
        return False
    for _ in range(45):
        if _port_open(BOTAPI_PORT):
            return _adopt_local(base)
        if _BOTAPI_PROC.poll() is not None:
            log("[botapi] server lokal mati saat start — cek API_ID/API_HASH")
            try:
                tail = open("/tmp/telegram-bot-api.log", encoding="utf-8",
                            errors="ignore").read()[-600:]
                log("[botapi] log: %s" % tail.replace("\n", " | "))
            except Exception:
                pass
            return False
        time.sleep(1)
    return False


def _watch_local_api():
    while True:
        time.sleep(40)
        try:
            if _port_open(BOTAPI_PORT):
                if not USE_LOCAL_API:
                    _adopt_local("http://127.0.0.1:%d" % BOTAPI_PORT)
            elif API_ID and API_HASH:
                log("[botapi] server lokal mati — dihidupkan ulang")
                ensure_local_api(wait=False)
        except Exception:
            pass


def _ffprobe_bin():
    p = shutil.which("ffprobe")
    if p:
        return p
    if FFMPEG:
        cand = os.path.join(os.path.dirname(FFMPEG), "ffprobe")
        if os.path.exists(cand):
            return cand
    return None


def _duration(path):
    pb = _ffprobe_bin()
    if not pb:
        return 0.0
    try:
        out = subprocess.run(
            [pb, "-v", "error", "-show_entries", "format=duration",
             "-of", "default=nw=1:nk=1", path],
            capture_output=True, text=True, timeout=120).stdout.strip()
        return float(out or 0)
    except Exception:
        return 0.0


def fit_single_file(path, limit=None, mode="video"):
    """Perkecil video jadi SATU file di bawah batas kirim. TIDAK PERNAH memecah.

    Dipakai kalau tidak ada server Bot API lokal (batas 50 MB), atau file masih
    lebih besar dari 2 GB. Kualitas diturunkan bertahap (720p → 480p → 360p)
    sampai muat, tapi tetap satu file dan tetap bisa diputar sebagai video.
    """
    limit = int(limit or upload_limit())
    size = os.path.getsize(path)
    if size <= limit or not HAS_FFMPEG or mode in ("doc",):
        return path, size
    dur = _duration(path)
    if dur <= 1.0:
        return path, size
    h = hashlib.md5((path + str(time.time())).encode()).hexdigest()[:8]
    out = os.path.join(os.path.dirname(path), "utuh_%s.mp4" % h)
    for height, audio_k in ((720, 96), (480, 64), (360, 48), (240, 32)):
        target_bytes = int(limit * 0.90)
        total_kbps = (target_bytes * 8.0 / dur) / 1000.0
        v_kbps = int(total_kbps - audio_k - 8)
        if v_kbps < 80:
            continue
        v_kbps = min(v_kbps, 8000)
        cmd = [FFMPEG, "-y", "-loglevel", "error", "-i", path,
               "-vf", "scale=-2:'min(%d,ih)'" % height,
               "-c:v", "libx264", "-preset", "veryfast",
               "-b:v", "%dk" % v_kbps,
               "-maxrate", "%dk" % int(v_kbps * 1.25),
               "-bufsize", "%dk" % int(v_kbps * 2.5),
               "-profile:v", "main", "-pix_fmt", "yuv420p",
               "-c:a", "aac", "-b:a", "%dk" % audio_k, "-ac", "2",
               "-movflags", "+faststart", out]
        try:
            r = subprocess.run(cmd, timeout=7200)
        except Exception as e:
            log("[fit] ffmpeg error: %s" % str(e)[:120])
            return path, size
        if r.returncode == 0 and os.path.exists(out):
            ns = os.path.getsize(out)
            if 0 < ns <= limit:
                try:
                    os.remove(path)
                except Exception:
                    pass
                log("[fit] %s → %s (%dp) satu file utuh" % (
                    human(size), human(ns), height))
                return out, ns
        log("[fit] %dp masih %s, turun resolusi" % (
            height, human(os.path.getsize(out)) if os.path.exists(out) else "gagal"))
    return path, os.path.getsize(path)


def api(method, timeout=90, **params):
    for attempt in range(4):
        try:
            r = session.post("%s/%s" % (API, method), data=params, timeout=timeout)
            try:
                j = r.json()
            except Exception:
                time.sleep(2)
                continue
            if j.get("ok"):
                return j.get("result")
            desc = str(j.get("description", ""))
            if j.get("error_code") == 429 or "Too Many Requests" in desc:
                wait = int(j.get("parameters", {}).get("retry_after", 3))
                time.sleep(min(wait, 30))
                continue
            log("[api] %s -> %s" % (method, desc))
            return None
        except Exception as e:
            log("[api] %s error: %s" % (method, e))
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


# >>> CLAUDE: jawaban AI bisa >4096 char (max_tokens 8192). Tanpa ini
# sendMessage menolak dan jawaban panjang hilang.
def send_long(chat_id, text, reply_to=None, limit=3900):
    t = text or ""
    if len(t) <= limit:
        return send(chat_id, t, reply_to=reply_to)
    blok, buf = [], ""
    for par in t.split("\n\n"):
        while len(par) > limit:
            if buf:
                blok.append(buf)
                buf = ""
            blok.append(par[:limit])
            par = par[limit:]
        if len(buf) + len(par) + 2 > limit:
            if buf:
                blok.append(buf)
            buf = par
        else:
            buf = (buf + "\n\n" + par) if buf else par
    if buf:
        blok.append(buf)
    first = None
    for i, b in enumerate(blok):
        first = send(chat_id, b, reply_to=reply_to if i == 0 else None) or first
    return first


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
            return session.post("%s/sendDocument" % API, data=d, timeout=3600,
                                files={"document": (os.path.basename(path), fh,
                                                    "application/octet-stream")})
    except Exception as e:
        log("[send_doc] %s" % str(e)[:200])
        return None


def answer_cb(cb_id, text="", alert=False):
    api("answerCallbackQuery", callback_query_id=cb_id, text=text[:190],
        show_alert="true" if alert else "false")


def log(msg):
    sys.stdout.write("%s %s\n" % (time.strftime("%H:%M:%S"), msg))
    sys.stdout.flush()


def register_commands():
    cmds = [
        {"command": "start",    "description": "mulai"},
        {"command": "menu",     "description": "buka menu utama"},
        {"command": "main",     "description": "panel main"},
        {"command": "tools",    "description": "alat"},
        {"command": "bypass",   "description": "bypass link"},
        {"command": "group",    "description": "panel grup"},
        {"command": "user",     "description": "panel user"},
        {"command": "status",   "description": "status bot"},
        {"command": "settings", "description": "pengaturan"},
        {"command": "help",     "description": "bantuan"},
        {"command": "feedback", "description": "kirim saran"},
        {"command": "admin",    "description": "panel admin (khusus admin)"},
    ]
    res = api("setMyCommands", commands=json.dumps(cmds))
    log("[commands] register -> %s" % ("ok" if res else "gagal"))
    try:
        api("setChatMenuButton", menu_button=json.dumps({"type": "commands"}))
    except Exception:
        pass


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
    if HAS_JS and JS_RUNTIME_PATH:
        try:
            o["js_runtimes"] = {"deno": {"path": JS_RUNTIME_PATH}}
        except Exception:
            pass
    o["extractor_args"] = {
        "youtube": {
            "player_client": ["tv", "ios", "web_safari", "default"],
            "player_skip": ["configs"],
        }
    }
    return o


def probe(url):
    # link halaman (mis. indoav.com/video/...) -> URL media aslinya dulu
    try:
        url = vfix.resolve_page(url) or url
    except Exception as e:
        log("[resolve] %s" % str(e)[:140])
    if looks_direct(url):
        meta = direct_head(url)
        if meta:
            return direct_info(url, meta)
    o = base_opts(DL_DIR)
    o.update({"skip_download": True, "noplaylist": False, "extract_flat": "in_playlist"})
    try:
        with yt_dlp.YoutubeDL(o) as ydl:
            return ydl.extract_info(url, download=False)
    except Exception as e:
        if "requested format is not available" in str(e).lower():
            o["format"] = None
            try:
                with yt_dlp.YoutubeDL(o) as ydl:
                    return ydl.extract_info(url, download=False)
            except Exception:
                pass
        if not looks_direct(url):
            meta = direct_head(url)
            if meta:
                return direct_info(url, meta)
        raise


def pick_video_fmt(height):
    if HAS_FFMPEG:
        if height:
            return ("bv*[height<=%d][ext=mp4]+ba[ext=m4a]/"
                    "bv*[height<=%d]+ba/b[height<=%d]/bv*+ba/b/best" % (height, height, height))
        return "bv*[ext=mp4]+ba[ext=m4a]/bv*+ba/b[ext=mp4]/b/best"
    if height:
        return "b[height<=%d][ext=mp4]/b[height<=%d]/b/best" % (height, height)
    return "b[ext=mp4]/b/best"


MODE_ALIAS = {"a": "audio", "s": "sub", "v": "video"}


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
        o["format"] = "bestaudio[ext=m4a]/bestaudio/best/b"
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


def normalize_media(path, job=None):
    """Pastikan file yang mau dikirim BENAR-BENAR video berdurasi.

    Kenapa perlu: yt-dlp untuk HLS (.m3u8) menyambung potongan .ts mentah dan
    cuma mengganti namanya jadi .mp4. Container-nya tetap MPEG-TS, dan Telegram
    tidak bisa baca durasi MPEG-TS -> tampil 0:00 walau file 90 MB.
    Jadi di sini di-remux ke MP4 asli (moov di depan), lalu dicek durasinya.
    """
    if not path or not os.path.exists(path):
        raise RuntimeError("file hasil unduhan tidak ditemukan")
    size = os.path.getsize(path)
    if size <= 0:
        raise RuntimeError("file hasil unduhan kosong (0 byte)")

    ext = os.path.splitext(path)[1].lower()
    info = vfix.probe(path)
    fmt = ((info or {}).get("format") or "").lower()
    dur = (info or {}).get("duration") or 0.0

    # container yang bikin Telegram buta durasi
    bad_container = any(k in fmt for k in ("mpegts", "flv", "matroska", "webm"))
    need = bad_container or info is None or dur < vfix.MIN_DURATION or ext not in (
        ".mp4", ".m4v", ".mov")

    if not need:
        log("[norm] %s sudah MP4 valid (%.1fs)" % (os.path.basename(path), dur))
        return path, size

    if job is not None:
        job["stage"] = "processing"
    log("[norm] %s: format=%s dur=%.2f -> remux MP4" % (
        os.path.basename(path), fmt or "?", dur))

    h = hashlib.md5((path + str(time.time())).encode()).hexdigest()[:8]
    out = os.path.join(os.path.dirname(path), "fix_%s.mp4" % h)
    if not vfix.remux(path, out):
        raise RuntimeError("video tidak bisa dinormalisasi (tetap 0 durasi)")

    new_size = os.path.getsize(out)
    chk = vfix.probe(out) or {}
    if (chk.get("duration") or 0) < vfix.MIN_DURATION:
        raise RuntimeError("video tetap 0 durasi setelah remux")
    try:
        os.remove(path)
    except OSError:
        pass
    log("[norm] OK -> %s (%.1fs, %s)" % (
        os.path.basename(out), chk.get("duration") or 0, human(new_size)))
    return out, new_size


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
            lines.append("⚠️ Di atas 5GB — nggak bisa diunduh.")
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
            lines.append("📦 maks ±%s" % human(best))
    except Exception:
        pass
    if not HAS_FFMPEG:
        lines.append("<i>mode gabung video+audio tidak aktif di server ini</i>")
    lines.append("\nPilih format di bawah 👇")
    return "\n".join(lines)


JOBS = {}
PENDING = {}
ACTIVE_PER_USER = {}
MUTE_NOTICE = {}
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


def cleanup_stale_pending():
    now = time.time()
    for jid, job in list(PENDING.items()):
        if now - job.get("created", 0) > PENDING_TTL:
            PENDING.pop(jid, None)
            JOBS.pop(jid, None)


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
    total = int(meta.get("filesize") or 0)
    got = 0
    job["stage"] = "downloading"
    job["got"] = 0

    with open(dst, "wb") as f:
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
            if not total or got >= total:
                break

    size = os.path.getsize(dst)
    if size == 0:
        raise RuntimeError("file kosong / tidak ada isi")
    if total and size + 4096 < total:
        raise RuntimeError("unduhan tidak lengkap (%s / %s)" % (human(size), human(total)))
    if mode == "audio":
        job["stage"] = "processing"
        return _to_mp3(dst, jobdir)
    return dst, size


def split_file(path, part_size=TG_PART_SIZE):
    """DINONAKTIFKAN. Video/file tidak pernah dipecah lagi.

    Dulu fungsi ini yang bikin video keluar jadi 10 bagian .part00/.part01.
    Sekarang file selalu dikirim satu file utuh: kalau tidak ada server Bot API
    lokal, videonya diperkecil (fit_single_file) sampai muat — bukan dipotong.
    """
    raise RuntimeError("pemecahan file sudah dimatikan (kirim satu file utuh)")


def _ytdlp_download_with_fallback(jobdir, job, mode, height, playlist_all):
    opts = build_dl_opts(job, mode, height, playlist_all)
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            return ydl.extract_info(job["url"], download=True)
    except Exception as e:
        msg = str(e).lower()
        if ("requested format is not available" in msg
                or "needs to be reloaded" in msg
                or "not available" in msg):
            for fmt in ("best/b", "worst/b", "bestaudio/best/b"):
                try:
                    opts2 = build_dl_opts(job, mode, 0, playlist_all)
                    opts2["format"] = fmt if mode != "audio" else "bestaudio/best/b"
                    log("[yt-dlp] fallback format -> %s" % opts2["format"])
                    with yt_dlp.YoutubeDL(opts2) as ydl:
                        return ydl.extract_info(job["url"], download=True)
                except Exception as e2:
                    log("[yt-dlp] fallback %s gagal: %s" % (fmt, str(e2)[:120]))
                    continue
        raise


def worker():
    while True:
        jid, mode, height, playlist_all = Q.get()
        mode = MODE_ALIAS.get(mode, mode)
        job = JOBS.get(jid)
        if not job:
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
                # Link yang dikirim user kadang URL HALAMAN, bukan file media
                # (contoh: indoav.com/video/<judul>). Cari dulu URL aslinya.
                try:
                    media = vfix.resolve_page(job["url"])
                except Exception as e:
                    media = None
                    log("[resolve] %s" % str(e)[:140])
                if media and media != job["url"]:
                    log("[resolve] %s" % media[:120])
                    job["url"] = media
                # HLS yang isinya gambar (bukan potongan video): yt-dlp/ffmpeg biasa
                # cuma menghasilkan file 0 detik. Jalur khusus ini menyusun ulang
                # gambarnya jadi MP4 yang durasinya kebaca Telegram.
                slide = None
                if mode in ("video", "sub"):
                    try:
                        def _prog(done, total):
                            job["stage"] = "downloading"
                            job["pct"] = (done * 100.0 / total) if total else 0.0
                        slide = vfix.build_slideshow(job["url"], jobdir, on_progress=_prog)
                    except Exception as e:
                        log("[slideshow] %s" % str(e)[:160])
                if slide and os.path.getsize(slide) > 0:
                    base = re.sub(r"[^0-9A-Za-z._-]+", "_", (job.get("title") or ""))[:60]
                    if not base or base.lower() in ("index", "playlist", "master",
                                                    "video", "media", "slideshow"):
                        base = "video"
                    dst = os.path.join(jobdir, base + ".mp4")
                    try:
                        os.replace(slide, dst)
                        slide = dst
                    except OSError:
                        pass
                    path, size = slide, os.path.getsize(slide)
                    job["title"] = base
                    job["slideshow"] = True
                    job["pct"] = 100.0
                    log("[slideshow] siap: %s (%.1fs)" % (
                        os.path.basename(slide),
                        ((vfix.probe(slide) or {}).get("duration") or 0)))
                else:
                    info = _ytdlp_download_with_fallback(jobdir, job, mode, height, playlist_all)
                    job["title"] = (info or {}).get("title") or job.get("title") or "file"
                    found = newest_file(jobdir, mode)
                    if not found:
                        raise RuntimeError("file hasil unduhan tidak ditemukan")
                    path, size = found
            # anti "0:00" — jangan pernah kirim container mentah
            if mode in ("video", "sub"):
                path, size = normalize_media(path, job)
            if mode == "sub":
                path = try_embed_subs(job, path)
                try:
                    size = os.path.getsize(path)
                except OSError:
                    pass

            limit = upload_limit()
            if size > MAX_UPLOAD:
                edit(job["chat_id"], job["message_id"],
                     "⚠️ File %s melebihi batas 5GB. Pilih resolusi lebih kecil." % human(size))
            else:
                deliver(job, path, size, mode)
        except Exception as e:
            msg = str(e)
            log("[job %s] error: %s" % (jid, msg[:300]))
            short = re.sub(r"\s+", " ", msg)[:180]
            m = re.search(r"(Video unavailable|Private video|HTTP Error 4\d\d|"
                          r"Unsupported URL|Sign in to confirm|not available|"
                          r"page needs to be reloaded)", msg, re.I)
            friendly = ("❌ Gagal: %s" % esc(m.group(1)) if m else
                        "❌ Gagal mengunduh.\n<code>%s</code>" % esc(short))
            edit(job["chat_id"], job["message_id"], friendly)
        finally:
            with LOCK:
                ACTIVE_PER_USER[job["chat_id"]] = max(0, ACTIVE_PER_USER.get(job["chat_id"], 1) - 1)
            _cleanup(jobdir, jid)
            Q.task_done()


def deliver(job, path, size, mode):
    """Kirim hasil unduhan sebagai SATU file utuh. Tidak pernah memecah."""
    limit = upload_limit()
    title_now = esc((job.get("title") or "file")[:100])
    if size > limit and mode != "doc":
        try:
            edit(job["chat_id"], job["message_id"],
                 "🎛 <b>%s</b>\n📦 %s — di atas batas %s.\n"
                 "Aku kecilin dulu biar tetap <b>satu file utuh</b> "
                 "(tidak dipecah jadi beberapa bagian)…"
                 % (title_now, human(size), human(limit)))
        except Exception:
            pass
        path, size = fit_single_file(path, limit, mode)
    ok = upload(job, path, size, mode)
    if ok == "TOOLARGE":
        try:
            edit(job["chat_id"], job["message_id"],
                 "🎛 Masih sedikit di atas batas — aku kecilin sekali lagi, "
                 "tetap satu file…")
        except Exception:
            pass
        if mode != "doc":
            path, size = fit_single_file(path, int(limit * 0.70), mode)
        ok = upload(job, path, size, mode)
    if ok == "TOOLARGE":
        # pilihan terakhir: kirim utuh sebagai dokumen (tetap SATU file)
        ok = upload(job, path, size, "doc")
    if ok is True:
        job["stage"] = "done"
        try:
            edit(job["chat_id"], job["message_id"],
                 "✅ <b>%s</b>\n📦 %s — terkirim satu file utuh." %
                 (title_now, human(size)))
        except Exception:
            pass
    else:
        job["stage"] = "error"
        edit(job["chat_id"], job["message_id"],
             "❌ Gagal mengirim file (%s). Bukan dipecah — coba lagi, "
             "atau pilih format 360p/MP3." % human(size))



def _video_meta(path):
    """duration/width/height untuk sendVideo.

    Tanpa parameter ini Telegram menghitung sendiri; kalau gagal, yang tampil 0:00.
    Dengan ini durasi tetap benar walau Telegram malas baca container-nya.
    """
    try:
        info = vfix.probe(path) or {}
        d = int(round(info.get("duration") or 0))
        w = int(info.get("width") or 0)
        h = int(info.get("height") or 0)
        if d < 1 or w <= 0 or h <= 0:
            return None
        log("[upload] meta %dx%d %ds (%s)" % (w, h, d, info.get("format")))
        return {"duration": str(d), "width": str(w), "height": str(h)}
    except Exception as e:
        log("[upload] meta gagal: %s" % str(e)[:120])
        return None


def upload(job, path, size, mode):
    chat_id = job["chat_id"]
    cap = (job["title"] or os.path.basename(path))[:900]
    if job.get("slideshow"):
        cap += "\n\nℹ️ Sumber aslinya berupa gambar berurutan (bukan video utuh), jadi aku susun ulang jadi video supaya durasinya kebaca normal."
    fname = os.path.basename(path)
    ext = os.path.splitext(path)[1].lower()
    send_action(chat_id, "upload_video" if mode not in ("audio", "doc") else (
        "upload_audio" if mode == "audio" else "upload_document"))

    thumb_path = None
    if mode not in ("audio", "doc"):
        try:
            thumb_path = vfix.make_thumb(path, os.path.join(
                os.path.dirname(path), "thumb.jpg"))
        except Exception:
            thumb_path = None

    def post(method, field, mime, extra=None):
        d = {"chat_id": chat_id, "caption": cap}
        if mode not in ("audio", "doc"):
            d["supports_streaming"] = "true"
        if extra:
            d.update(extra)
        files = {field: (fname, open(path, "rb"), mime)}
        th = None
        if thumb_path and os.path.exists(thumb_path):
            th = open(thumb_path, "rb")
            files["thumb"] = ("thumb.jpg", th, "image/jpeg")
        try:
            return session.post("%s/%s" % (API, method), timeout=3600,
                                data=d, files=files)
        finally:
            for fh in files.values():
                try:
                    fh[1].close()
                except Exception:
                    pass

    if mode == "audio":
        mime = {".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".opus": "audio/opus",
                ".ogg": "audio/ogg", ".webm": "audio/webm",
                ".aac": "audio/aac", ".wav": "audio/wav"}.get(ext, "audio/mpeg")
    elif mode == "doc":
        mime = "application/octet-stream"
    else:
        mime = {"mp4": "video/mp4", "m4v": "video/mp4", "mkv": "video/x-matroska",
                "webm": "video/webm", "mov": "video/quicktime",
                "ts": "video/mp2t", "flv": "video/x-flv"}.get(
                    ext.lstrip("."), "video/mp4")

    tries = []
    if mode == "doc":
        tries = [("sendDocument", "document", "application/octet-stream", None)]
    elif mode == "audio":
        tries.append(("sendAudio", "audio", mime,
                      {"title": cap[:60], "performer": "ECLIPSE"}))
    else:
        tries.append(("sendVideo", "video", mime, _video_meta(path) or None))
    tries.append(("sendDocument", "document", "application/octet-stream", None))

    last_desc = ""
    for method, field, mt, extra in tries:
        try:
            r = post(method, field, mt, extra)
            j = {}
            try:
                j = r.json()
            except Exception:
                pass
            if j.get("ok"):
                return True
            last_desc = str(j.get("description", ""))[:200]
            log("[upload] %s gagal: %s" % (method, last_desc))
            if "too large" in last_desc.lower() or "entity too large" in last_desc.lower():
                log("[upload] %s melebihi batas API (%s) — minta worker kecilkan" % (method, human(size)))
                return "TOOLARGE"
        except Exception as e:
            last_desc = str(e)[:200]
            log("[upload] %s exc: %s" % (method, last_desc))
    log("[upload] semua cara gagal: %s" % last_desc)
    return False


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
    JOBS.pop(jid, None)
    PENDING.pop(jid, None)


def progress_loop():
    while True:
        time.sleep(9)
        cleanup_stale_pending()
        now = time.time()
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
        last = MUTE_NOTICE.get(uid, 0)
        now = time.time()
        if why == "mute":
            left = security.mute_left(uid)
            if left and now - last > 15:
                MUTE_NOTICE[uid] = now
                send(chat_id, "⏳ Sabar ya, %d detik lagi." % left)
        elif now - last > 15:
            MUTE_NOTICE[uid] = now
            send(chat_id, "⚠️ Terlalu banyak pesan sekaligus. Tunggu sebentar ya.")
        return

    chat_type = (chat.get("type") or "").lower()
    if chat_type in ("group", "supergroup"):
        try:
            from features import group_v6
            if group_v6.handle_group_message(msg, chat, uid, chat_id, mid, text):
                return
        except Exception:
            log("[group] %s" % traceback.format_exc()[:300])

    if msg.get("document"):
        doc = msg["document"]
        cap = (msg.get("caption") or "").strip()
        if cap.lower().startswith("/doc add"):
            try:
                file_id = doc.get("file_id")
                fpath = api("getFile", file_id=file_id)
                if fpath and fpath.get("file_path"):
                    url = "%s/%s" % (file_url_base(), fpath["file_path"])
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

    if msg.get("video"):
        try:
            if menu.handle_video(uid, chat_id, mid, msg["video"]):
                return
        except Exception:
            log("[video] %s" % traceback.format_exc()[:300])

    if not text:
        return

    try:
        if commands.handle(uid, chat_id, mid, text):
            return
    except Exception:
        log("[commands] %s" % traceback.format_exc()[:300])

    mres = ds.handle_model_command(text, uid)
    if mres:
        send(chat_id, mres, reply_to=mid)
        return

    if text.startswith("/doc"):
        res = extras.handle_doc_command(text, uid=uid)
        if res:
            send(chat_id, res, reply_to=mid)
            return

    if text.startswith("/run "):
        res = extras.handle_code_command(text)
        if res:
            send(chat_id, res, reply_to=mid)
            return

    if text.lower().startswith("/search "):
        q = text[8:].strip()
        res = extras.web_search(q)
        send(chat_id, res, reply_to=mid)
        return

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

    try:
        if menu.handle_text(uid, chat_id, mid, text):
            return
    except Exception:
        log("[menu] %s" % traceback.format_exc()[:400])

    low = text.lower()
    audio_first = low.startswith("/mp3") or low.startswith("/audio")
    m = URL_RE.search(text)

    if not m:
        # >>> CLAUDE: ai_chain sudah menangani fallback claude -> deepseek -> paksa,
        # jadi tidak ada lagi fallback manual di sini. send_long dipakai karena
        # max_tokens 8192 bisa melewati batas 4096 karakter Telegram.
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
                    send_long(chat_id, answer, reply_to=mid)
                    try:
                        from features import agent as _agent
                        _agent.remember(uid, "u", text)
                        _agent.remember(uid, "b", answer[:300])
                    except Exception:
                        pass
                    return
            except Exception:
                log("[ai] %s" % traceback.format_exc()[:300])

        send(chat_id, "Kirim link video ya, atau buka /menu untuk fitur lain.", reply_to=mid)
        return

    url = m.group(0).rstrip(").,]")

    with LOCK:
        cleanup_stale_pending()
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
                Q.put((job["id"], "audio", 0, False))
                return
            edit(chat_id, note_id, info_text(job), menu_keyboard(job))
        except Exception as e:
            # Halaman yang sumbernya playlist tanpa metadata format (mis. indoav):
            # tetap lanjut unduh lewat jalur slideshow/HLS, jangan langsung nyerah.
            media = None
            try:
                media = vfix.resolve_page(url)
            except Exception:
                media = None
            if media:
                job["url"] = media
                job["info"] = {"id": "media", "title": "", "ext": "mp4"}
                if ACTIVE_PER_USER.get(chat_id, 0) >= 1:
                    edit(chat_id, note_id, "⏳ Antrean: <b>video</b>")
                else:
                    ACTIVE_PER_USER[chat_id] = ACTIVE_PER_USER.get(chat_id, 0) + 1
                    edit(chat_id, note_id, "⬇️ Mengunduh video…")
                Q.put((job["id"], "video", 0, False))
                return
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
    label = "MP3 192k" if mode == "a" else (
        ("%dp" % height) if height else ("Video" if mode == "v" else "Video + subtitle"))
    note = ("⏳ <b>%s</b>\nAntrean: %s" % (esc((job.get("title") or "video")[:90]), label))
    if playlist_all:
        note += " · playlist (maks 10)"
    edit(chat_id, mid, note)
    try:
        Q.put((jid, mode, height, playlist_all), timeout=5)
    except Exception:
        with LOCK:
            ACTIVE_PER_USER[chat_id] = max(0, ACTIVE_PER_USER.get(chat_id, 1) - 1)
        edit(chat_id, mid, "❌ Antrean server penuh. Coba lagi sebentar.")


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


def main():
    if not TOKEN:
        log("FATAL: BOT_TOKEN kosong")
        sys.exit(2)
    if not USE_LOCAL_API:
        ensure_local_api()
    if API_ID and API_HASH:
        threading.Thread(target=_watch_local_api, daemon=True).start()
    log("boot | api=%s | batas_satu_file=%s | pecah=%s | ffmpeg=%s | js=%s | yt-dlp=%s | ai=%s" % (
        API if USE_LOCAL_API else "cloud (api.telegram.org)",
        human(upload_limit()),
        "MATI (selalu satu file)",
        FFMPEG or "TIDAK ADA",
        JS_RUNTIME or "TIDAK ADA",
        yt_dlp.version.__version__,
        "on" if ds.ready() else "OFF"))
    me = api("getMe")
    if not me:
        log("FATAL: token tidak valid / tidak bisa konek ke Telegram")
        sys.exit(3)
    log("start as @%s | ffmpeg=%s | js=%s" % (me.get("username"), HAS_FFMPEG, JS_RUNTIME or "-"))
    try:
        owner = getattr(security, "OWNER_ADMIN_ID", 0)
        if owner:
            send(owner,
                 "🚀 <b>Bot online</b>\n"
                 "Mode: <b>%s</b>\n"
                 "Batas satu file: <b>%s</b>\n"
                 "Pemecahan file: <b>MATI</b> (video selalu 1 file utuh)\n"
                 "API_ID: %s · API_HASH: %s" % (
                     "server lokal" if USE_LOCAL_API else "api.telegram.org (50 MB)",
                     human(upload_limit()),
                     "ada" if API_ID else "KOSONG",
                     "ada" if API_HASH else "KOSONG"))
    except Exception as e:
        log("[boot-msg] gagal: %s" % str(e)[:120])

    register_commands()
    api("deleteWebhook", drop_pending_updates="true")

    store.init()
    security.load_admins()
    tg.api = api
    tg.send = send
    tg.edit = edit
    tg.esc = esc
    tg.session = session
    tg.set_base(API)
    ftools.cleanup()
    log("fitur aktif | admin=%s | ai=%s | router=on | extras=on | max_upload=%s" % (
        ",".join(str(x) for x in sorted(security.ADMINS)) or "-",
        "on" if ds.ready() else "OFF", human(MAX_UPLOAD)))

    try:
        ds.test_connection()
    except Exception:
        log("[ai-test] %s" % traceback.format_exc()[:200])

    cleanup_old_dirs()
    for _ in range(WORKERS):
        threading.Thread(target=worker, daemon=True).start()
    threading.Thread(target=progress_loop, daemon=True).start()

    offset = 0
    save_offset(offset)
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
                log("[poll] %s" % str(j.get("description"))[:160])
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