#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Telegram media downloader bot (yt-dlp)
- support ratusan situs (YouTube, TikTok, IG, FB, X, Threads, dll)
- pilih resolusi, MP3 192k, subtitle, playlist
- antrean + worker terbatas, aman untuk RAM kecil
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

# --- vendor fallback (kalau dependency di-bundle di folder vendor/) ---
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

# ---------------------------------------------------------------- config ----
DL_DIR = os.path.join(BASE, "downloads")
os.makedirs(DL_DIR, exist_ok=True)

MAX_UPLOAD = 49 * 1024 * 1024      # limit Bot API resmi ~50MB
WORKERS = 2                        # unduhan paralel
MAX_PENDING_PER_USER = 3           # antrean per orang
INFO_TTL = 1800                    # cache info link 30 menit
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0 Safari/537.36"

HEIGHTS = [(2160, "4K"), (1440, "2K"), (1080, "1080p"), (720, "720p"),
           (480, "480p"), (360, "360p"), (240, "240p"), (144, "144p")]

def find_ffmpeg():
    """ffmpeg sistem -> fallback ke binary bawaan paket imageio-ffmpeg."""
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
session.headers.update({"User-Agent": "ECLIPSE-BOT/5.0"})

# ------------------------------------------------------------- telegram -----

def api(method, timeout=90, **params):
    """POST ke Bot API dengan retry sederhana."""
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
    p = {"chat_id": chat_id, "text": text,
         "disable_web_page_preview": "true"}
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
# Banyak link file langsung (.mp4/.mp3 dari CDN) tidak bisa dibaca yt-dlp:
# - bukan situs yang didukung
# - diproteksi Referer / hotlink (tanpa header Referer -> 403)
# Jadi ada jalur unduh sendiri: requests + Referer + cookie.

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
    """Ambil cookie dari cookies.txt (format Netscape) yang cocok dengan host."""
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
    """Cek link file langsung. Return dict(ctype,size,final) atau None."""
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
    """Info palsu (format sama seperti hasil yt-dlp) untuk link file langsung."""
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
    """Ambil metadata tanpa download."""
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
        # siapa tahu ini link file langsung yang ekstensinya tidak kelihatan
        if not looks_direct(url):
            meta = direct_head(url)
            if meta:
                return direct_info(url, meta)
        raise


def pick_video_fmt(height):
    """Format string: pakai merge kalau ffmpeg ada, kalau tidak pakai progressive."""
    if HAS_FFMPEG:
        if height:
            return ("bv*[height<=%d][ext=mp4]+ba[ext=m4a]/bv*[height<=%d]+ba/"
                    "b[height<=%d][ext=mp4]/b[height<=%d]/b" % (height, height, height, height))
        return "bv*[ext=mp4]+ba[ext=m4a]/bv*+ba/b"
    # tanpa ffmpeg -> hanya format yang sudah ada audio di dalamnya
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
        o["playlistend"] = 10          # batasi 10 item biar nggak ngabisin kuota/CPU

    if mode == "audio":
        o["format"] = "bestaudio[ext=m4a]/bestaudio/best"
        if HAS_FFMPEG:
            o["postprocessors"] = [{
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "192",
            }]
        else:
            o["format"] = "bestaudio[ext=m4a]/bestaudio/best"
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
    """Ambil subtitle (best-effort) lalu tempel ke mp4. Gagal = lanjut tanpa subtitle."""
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
    # perkiraan ukuran terbaik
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

JOBS = {}            # jid -> job dict
PENDING = {}         # jid -> job (menunggu user pilih format)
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
    """GET link file langsung, coba beberapa variasi Referer (hotlink protection)."""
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
    raise RuntimeError("server file menolak (%s)" % (str(last)[:80] if last else "?" ))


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
    """Unduh link file langsung (mp4/mp3 dari CDN). Return (path, size)."""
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
            if size > MAX_UPLOAD:
                txt = ("⚠️ <b>%s</b>\nUkurannya %s — di atas limit kirim bot (50MB).\n\n"
                       "Coba: pilih resolusi lebih kecil, atau ambil MP3-nya." %
                       (esc(job["title"][:120]), human(size)))
                edit(job["chat_id"], job["message_id"], txt,
                     {"inline_keyboard": [[{"text": "🎵 Ambil MP3",
                                            "callback_data": "d|%s|a|0" % jid}]]})
            else:
                ok = upload(job, path, size, mode)
                if not ok:
                    job["stage"] = "error"
                    edit(job["chat_id"], job["message_id"],
                         "❌ Gagal mengirim file. Coba lagi sebentar, atau pilih format lain.")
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


def upload(job, path, size, mode):
    chat_id = job["chat_id"]
    cap = (job["title"] or os.path.basename(path))[:900]
    fname = os.path.basename(path)
    ext = os.path.splitext(path)[1].lower()
    send_action(chat_id, "upload_video" if mode != "audio" else "upload_audio")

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
    if mode == "audio":
        tries.append(("sendAudio", "audio", mime,
                      {"title": cap[:60], "performer": "ECLIPSE"}))
    else:
        tries.append(("sendVideo", "video", mime, None))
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
            if "too large" in last_desc.lower():
                edit(chat_id, job["message_id"],
                     "⚠️ File %s terlalu besar buat dikirim bot (limit 50MB). "
                     "Pilih resolusi lebih kecil atau MP3." % human(size))
                return False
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

# ------------------------------------------------------------- progress -----

def progress_loop():
    while True:
        time.sleep(9)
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

# ------------------------------------------------------------- handlers -----

WELCOME = (
    "👋 <b>Halo!</b> Kirim link video, aku ambil videonya.\n\n"
    "<b>Bisa dari:</b> YouTube, TikTok, Instagram, Facebook, X/Twitter, "
    "Threads, Reddit, Vimeo, Dailymotion, Twitch, SoundCloud, Telegram, "
    "dan ratusan situs lain.\n"
    "<b>Link file langsung</b> (.mp4/.mkv/.mp3 dari CDN/hosting) juga bisa — "
    "termasuk yang diproteksi Referer.\n\n"
    "<b>Perintah:</b>\n"
    "/mp3 &lt;link&gt; — ambil audio MP3\n"
    "/help — bantuan\n\n"
    "Setelah link dikirim, kamu bisa pilih resolusi (144p–4K), MP3 192k, "
    "subtitle, atau download playlist."
)



# ----------------------- safe static file analysis -----------------------
ANALYSIS_MAX_BYTES = 15 * 1024 * 1024
ANALYSIS_EXTS = {".apk", ".apks", ".xapk", ".zip", ".jar", ".dex", ".so",
                 ".py", ".js", ".json", ".txt", ".xml", ".html", ".pdf",
                 ".docx", ".class", ".bin"}


def _tg_download_file(file_id, destination):
    """Download user-supplied Telegram file with a strict size cap; never execute it."""
    meta = api("getFile", file_id=file_id)
    if not meta:
        raise RuntimeError("Telegram tidak dapat memberikan metadata file.")
    size = int(meta.get("file_size") or 0)
    if size <= 0 or size > ANALYSIS_MAX_BYTES:
        raise RuntimeError("Ukuran file harus 1 byte–15 MB untuk pemeriksaan aman.")
    rel = meta.get("file_path") or ""
    if not rel or ".." in rel.split("/"):
        raise RuntimeError("Path file Telegram tidak valid.")
    url = "https://api.telegram.org/file/bot%s/%s" % (TOKEN, rel)
    total = 0
    with session.get(url, stream=True, timeout=45) as response:
        response.raise_for_status()
        with open(destination, "wb") as f:
            for chunk in response.iter_content(64 * 1024):
                if not chunk:
                    continue
                total += len(chunk)
                if total > ANALYSIS_MAX_BYTES:
                    raise RuntimeError("File melewati batas 15 MB.")
                f.write(chunk)
    if total != size:
        raise RuntimeError("Unduhan file tidak lengkap.")
    return total


def run_safe_file_analysis(path, original_name, size):
    """Metadata + hash + bounded archive listing + simple string indicators only."""
    ext = os.path.splitext(original_name.lower())[1]
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        head = f.read(16)
        f.seek(0)
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
        f.seek(0)
        sample = f.read(min(size, 2 * 1024 * 1024))
    kind = "Tidak dikenali"
    if head.startswith(b"PK\x03\x04"): kind = "ZIP/APK/JAR (arsip)"
    elif head.startswith(b"%PDF"): kind = "PDF"
    elif head.startswith(b"\x7fELF"): kind = "ELF binary"
    elif head[:4] in (b"dex\n",): kind = "Dalvik DEX"
    elif head.startswith(b"MZ"): kind = "Windows PE/DOS executable"
    elif head.startswith(b"\x89PNG"): kind = "PNG image"
    elif head.startswith(b"\xff\xd8\xff"): kind = "JPEG image"
    elif b"<manifest" in sample[:4096]: kind = "XML (kemungkinan manifest)"
    elif ext in {".py", ".js", ".json", ".txt", ".xml", ".html"}: kind = "Teks/kode"

    findings = []
    lower = sample.lower()
    checks = [
        (b"android.permission.request_install_packages", "string izin pemasangan paket Android"),
        (b"android.permission.read_sms", "string izin membaca SMS"),
        (b"android.permission.send_sms", "string izin mengirim SMS"),
        (b"android.permission.accessibility_service", "string layanan aksesibilitas"),
        (b"android.permission.system_alert_window", "string izin tampil di atas aplikasi lain"),
        (b"getruntime().exec", "pemanggilan proses sistem pada sampel teks"),
        (b"subprocess.popen", "pemanggilan subprocess pada sampel teks"),
        (b"eval(", "pemanggilan eval pada sampel teks"),
        (b"exec(", "pemanggilan exec pada sampel teks"),
        (b"http://", "URL HTTP tanpa enkripsi pada sampel"),
    ]
    for needle, label in checks:
        if needle in lower:
            findings.append(label)

    entries = []
    if kind == "ZIP/APK/JAR (arsip)":
        try:
            import zipfile
            with zipfile.ZipFile(path) as zf:
                infos = zf.infolist()
                if len(infos) > 5000:
                    findings.append("arsip memiliki lebih dari 5.000 entri; daftar dibatasi")
                for info in infos[:40]:
                    name = info.filename[:120]
                    entries.append("%s (%s)" % (name, human(info.file_size)))
                    if name.lower().endswith((".dex", ".so", ".exe", ".bat", ".sh")):
                        findings.append("arsip berisi komponen executable: " + name[:90])
                if any(i.filename == "AndroidManifest.xml" for i in infos):
                    findings.append("arsip memuat AndroidManifest.xml (kemungkinan APK)")
        except Exception:
            findings.append("arsip tidak dapat dibaca sebagai ZIP standar")

    lines = ["🔎 <b>Laporan Analisis File Aman</b>",
             "<b>Nama:</b> %s" % esc(original_name[:120]),
             "<b>Jenis terdeteksi:</b> %s" % esc(kind),
             "<b>Ukuran:</b> %s" % human(size),
             "<b>SHA-256:</b> <code>%s</code>" % digest.hexdigest(),
             "", "<b>Indikator yang ditemukan:</b>"]
    if findings:
        lines.extend("• " + esc(x) for x in findings[:12])
    else:
        lines.append("• Tidak ada indikator sederhana yang cocok pada sampel yang diperiksa.")
    if entries:
        lines.extend(["", "<b>Isi arsip (maks. 40 entri):</b>"])
        lines.extend("• <code>%s</code>" % esc(x) for x in entries[:40])
    lines.extend(["", "⚠️ Ini pemeriksaan statis terbatas, bukan vonis aman/berbahaya. File tidak dijalankan, tidak diubah, dan proteksi/lisensi tidak dibypass."])
    return "\n".join(lines)


def handle_crack_request(msg, chat_id, uid, mid):
    """Run when user replies 'crack' to a document: safe static inspection only."""
    reply = msg.get("reply_to_message") or {}
    doc = reply.get("document")
    if not doc:
        send(chat_id, "Balas file yang kamu kirim dengan teks <code>crack</code>. Bot hanya melakukan analisis statis aman.", reply_to=mid)
        return True
    name = str(doc.get("file_name") or "uploaded_file")
    ext = os.path.splitext(name.lower())[1]
    if ext not in ANALYSIS_EXTS:
        send(chat_id, "Jenis file belum didukung untuk pemeriksaan aman: <code>%s</code>" % esc(ext or "tanpa ekstensi"), reply_to=mid)
        return True
    note = send(chat_id, "🔎 File diterima. Menjalankan pemeriksaan statis aman…", reply_to=mid)
    path = os.path.join(DL_DIR, "analysis_%s_%s" % (uid, uuid.uuid4().hex[:8]))
    try:
        size = _tg_download_file(doc.get("file_id"), path)
        report = run_safe_file_analysis(path, name, size)
        send(chat_id, report, reply_to=mid)
    except Exception as e:
        send(chat_id, "❌ Analisis gagal: %s" % esc(str(e)[:180]), reply_to=mid)
    finally:
        try:
            if os.path.exists(path): os.remove(path)
        except Exception: pass
    return True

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

    # anti-spam / anti-flood / rate limit
    ok, why = security.check(uid, text)
    if not ok:
        if why == "mute":
            left = security.mute_left(uid)
            if left:
                send(chat_id, "⏳ Sabar ya, %d detik lagi." % left)
        else:
            send(chat_id, "⚠️ Terlalu banyak pesan sekaligus. Tunggu sebentar ya.")
        return

    # verifikasi user baru
    if security.need_captcha(uid):
        send(chat_id, "🔐 <b>Verifikasi dulu ya</b>\n\nTekan tombol di bawah untuk mulai.",
             kb={"inline_keyboard": [[{"text": "✅ Saya bukan robot", "callback_data": "ver|ok"}]]},
             reply_to=mid)
        return

    # Reply to an uploaded file with the exact word "crack" to request safe analysis.
    if text.lower() == "crack":
        handle_crack_request(msg, chat_id, uid, mid)
        return

    if msg.get("document"):
        try:
            menu.handle_document(uid, chat_id, mid, msg["document"])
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

    try:
        if menu.handle_text(uid, chat_id, mid, text):
            return
    except Exception:
        log("[menu] %s" % traceback.format_exc()[:400])

    low = text.lower()
    audio_first = low.startswith("/mp3") or low.startswith("/audio")
    m = URL_RE.search(text)
    if not m:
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
                Q.put((job["id"], "audio", 0, False))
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


def main():
    if not TOKEN:
        log("FATAL: BOT_TOKEN kosong (set env BOT_TOKEN atau token.txt)")
        sys.exit(2)
    log("boot | ffmpeg=%s | yt-dlp=%s" % (FFMPEG or "TIDAK ADA", yt_dlp.version.__version__))
    me = api("getMe")
    if not me:
        log("FATAL: token tidak valid / tidak bisa konek ke Telegram")
        sys.exit(3)
    log("start as @%s | ffmpeg=%s" % (me.get("username"), HAS_FFMPEG))

    # --- fitur baru: data, keamanan, jembatan ke Bot API ---
    store.init()
    security.load_admins()
    tg.api = api
    tg.send = send
    tg.edit = edit
    tg.esc = esc
    tg.session = session
    tg.set_base(API)
    ftools.cleanup()
    log("fitur aktif | admin=%s | ai=%s" % (
        ",".join(str(x) for x in sorted(security.ADMINS)) or "-",
        "on" if __import__("features.ai", fromlist=["x"]).ready() else "belum ada key"))

    cleanup_old_dirs()
    for _ in range(WORKERS):
        threading.Thread(target=worker, daemon=True).start()
    threading.Thread(target=progress_loop, daemon=True).start()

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
