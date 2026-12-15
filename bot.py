#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Telegram media downloader bot (yt-dlp) + ECLIPSE tool router
- support ratusan situs (YouTube, TikTok, IG, FB, X, Threads, dll)
- pilih resolusi, MP3 192k, subtitle, playlist
- antrean + worker terbatas, aman untuk RAM kecil
- router: cheat / build / re / crack
"""
import os
import re
import sys
import time
import json
import uuid
import shutil
import queue
import threading
import traceback
import subprocess
import urllib.parse

# --- vendor fallback ---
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

# ---------------------------------------------------------------- config ----
DL_DIR = os.path.join(BASE, "downloads")
os.makedirs(DL_DIR, exist_ok=True)

MAX_UPLOAD = 49 * 1024 * 1024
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
API = "https://api.telegram.org/bot%s" % TOKEN

session = requests.Session()
session.headers.update({"User-Agent": "zaka-dl-bot/2.0"})

# ------------------------------------------------------------- telegram -----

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


def edit(chat_id, message_id, text, kb=None):
    p = {"chat_id": chat_id, "message_id": message_id, "text": text,
         "parse_mode": "HTML", "disable_web_page_preview": "true"}
    if kb:
        p["reply_markup"] = json.dumps(kb)
    return api("editMessageText", **p)


def answer_cb(cb_id, text="", alert=False):
    api("answerCallbackQuery", callback_query_id=cb_id, text=text[:190],
        show_alert="true" if alert else "false")


def log(msg):
    sys.stdout.write("%s %s\n" % (time.strftime("%H:%M:%S"), msg))
    sys.stdout.flush()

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

# ----------------------------------------------------------- keyboards -----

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
            lines.append("⚠️ Di atas limit kirim bot (50MB) — pilih MP3, "
                         "atau aku kirim sebagai dokumen kalau masih muat.")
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
            note = " • lewat 50MB? pilih resolusi lebih kecil atau MP3"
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
  
