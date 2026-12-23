"""
video_fix.py - pipeline video anti "0:00 / 0 durasi".

Dipakai bot Telegram (aiogram / telethon / pyrogram / python-telegram-bot).
Inti: JANGAN pernah kirim video tanpa cek hasilnya dulu.
  1. download  ->  2. validasi (ada stream video & durasi > 0)  ->  3. remux ke MP4 faststart
  ->  4. hitung duration/width/height + thumbnail  ->  5. baru kirim dengan metadata itu.

Semua langkah gagal = lempar CleanError, jadi bot bilang gagal (jujur), bukan "berhasil" padahal kosong.
"""

import os
import re
import json
import base64
import random
import shutil
import string
import subprocess
import tempfile
import unicodedata
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, asdict
from typing import Optional

YTDLP = shutil.which("yt-dlp") or "yt-dlp"
FFMPEG = shutil.which("ffmpeg") or "ffmpeg"
FFPROBE = shutil.which("ffprobe") or "ffprobe"

MIN_DURATION = 0.5          # detik; di bawah ini dianggap rusak/kosong
MIN_SIZE = 20 * 1024        # 20 KB; di bawah ini pasti bukan video beneran
UA = ("Mozilla/5.0 (Linux; Android 13; SM-G991B) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36")


class CleanError(Exception):
    """Error yang aman ditampilkan ke user (alasan singkat, tanpa stack trace)."""


@dataclass
class VideoInfo:
    path: str
    duration: int          # detik, dibulatkan, DIJAMIN >= 1
    width: int
    height: int
    size: int
    title: str
    thumb: Optional[str] = None

    def telegram(self):
        """kwargs buat sendVideo / reply_video / send_video."""
        kw = dict(
            duration=self.duration,
            width=self.width,
            height=self.height,
            supports_streaming=True,
            filename=os.path.basename(self.path),
            thumb=self.thumb,
            caption=None,
        )
        return kw


def _run(cmd, timeout=1800):
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")


def probe(path: str) -> Optional[dict]:
    if not path or not os.path.isfile(path):
        return None
    rc, out, _ = _run([FFPROBE, "-v", "error", "-print_format", "json",
                       "-show_format", "-show_streams", path], timeout=120)
    if rc != 0 or not out.strip():
        return None
    try:
        data = json.loads(out)
    except Exception:
        return None
    streams = data.get("streams") or []
    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    if not v:
        return None
    dur = 0.0
    for src in (data.get("format", {}).get("duration"), v.get("duration")):
        try:
            d = float(src)
            if d == d and d > 0:      # bukan NaN
                dur = max(dur, d)
                break
        except (TypeError, ValueError):
            pass
    if dur <= 0:
        # durasi tidak ada di container (kasus klasik TS mentah / concat tanpa remux)
        rc, out, _ = _run([FFPROBE, "-v", "error", "-count_packets", "-select_streams", "v:0",
                           "-show_entries", "stream=nb_read_packets,r_frame_rate,duration",
                           "-of", "json", path], timeout=300)
        try:
            s = json.loads(out)["streams"][0]
            fps_num, fps_den = (s.get("r_frame_rate") or "0/1").split("/")
            fps = float(fps_num) / float(fps_den or 1)
            nb = int(s.get("nb_read_packets") or 0)
            if fps > 0 and nb > 0:
                dur = nb / fps
        except Exception:
            pass
    size = os.path.getsize(path)
    return {
        "duration": dur,
        "width": int(v.get("width") or 0),
        "height": int(v.get("height") or 0),
        "vcodec": v.get("codec_name"),
        "acodec": next((s.get("codec_name") for s in streams if s.get("codec_type") == "audio"), None),
        "size": size,
        "format": data.get("format", {}).get("format_name"),
    }


def is_valid(path: str) -> bool:
    info = probe(path)
    return bool(info and info["duration"] >= MIN_DURATION and info["size"] >= MIN_SIZE
                and info["width"] > 0 and info["height"] > 0)


def safe_name(title: str, default: str = "video") -> str:
    title = unicodedata.normalize("NFKC", (title or "")).strip()
    title = re.sub(r"[\\/:*?\"<>|\r\n\t]+", " ", title)
    title = re.sub(r"\s+", " ", title).strip(" .")
    if not title or title.lower() in {"index", "playlist", "master", "video", "media"}:
        title = default
    return title[:80]


def remux(src: str, dst: str) -> bool:
    """MP4 dengan moov di depan + timestamp rapi. Durasi jadi kebaca Telegram."""
    base = [FFMPEG, "-y", "-hide_banner", "-loglevel", "error",
            "-fflags", "+genpts", "-i", src]
    is_ts = "mpegts" in ((probe(src) or {}).get("format") or "")
    tail = ["-map", "0:v:0?", "-map", "0:a:0?", "-c", "copy"]
    if is_ts:
        # AAC di .ts masih ADTS; tanpa bitstream filter ini MP4-nya error / tanpa durasi
        tail += ["-bsf:a", "aac_adtstoasc"]
    tail += ["-movflags", "+faststart", "-avoid_negative_ts", "make_zero"]
    rc, _, err = _run(base + tail + [dst], timeout=1800)
    if rc == 0 and is_valid(dst):
        return True
    # container aneh / codec tidak didukung mp4 -> transcode (jangan pernah kirim file mentah)
    tail = ["-map", "0:v:0?", "-map", "0:a:0?",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart"]
    rc, _, err = _run(base + tail + [dst], timeout=3600)
    return rc == 0 and is_valid(dst)


def make_thumb(video: str, out_png: str, at: float = 1.0) -> Optional[str]:
    rc, _, _ = _run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error",
                     "-ss", f"{max(at, 0):.2f}", "-i", video, "-frames:v", "1",
                     "-vf", "scale=320:-2", out_png], timeout=120)
    if rc == 0 and os.path.isfile(out_png) and os.path.getsize(out_png) > 0:
        return out_png
    return None


def _ytdlp(url: str, workdir: str) -> Optional[str]:
    out_tpl = os.path.join(workdir, "dl.%(ext)s")
    cmd = [YTDLP, "--no-playlist", "--no-warnings", "--no-progress",
           "--no-part", "--restrict-filenames",
           "--merge-output-format", "mp4",
           "-f", "bv*[ext=mp4]+ba[ext=m4a]/bv*+ba/b",
           "--remux-video", "mp4",
           "--socket-timeout", "20", "--retries", "5", "--fragment-retries", "20",
           "--concurrent-fragments", "8",
           "--user-agent", UA,
           "-o", out_tpl, url]
    _run(cmd, timeout=3600)
    cands = [os.path.join(workdir, f) for f in os.listdir(workdir) if f.startswith("dl.")]
    cands = [c for c in cands if os.path.getsize(c) > 0]
    if not cands:
        return None
    return max(cands, key=os.path.getsize)


def _ffmpeg_direct(url: str, workdir: str, referer: str = "") -> Optional[str]:
    out = os.path.join(workdir, "direct.mp4")
    hdrs = f"User-Agent: {UA}\r\n"
    if referer:
        hdrs += f"Referer: {referer}\r\n"
    cmd = [FFMPEG, "-y", "-hide_banner", "-loglevel", "error",
           "-user_agent", UA]
    if referer:
        cmd += ["-referer", referer]
    cmd += ["-allowed_extensions", "ALL",
            "-protocol_whitelist", "file,http,https,tcp,tls,crypto,pipe,httpproxy",
            "-i", url,
            "-map", "0:v:0?", "-map", "0:a:0?",
            "-c", "copy", "-bsf:a", "aac_adtstoasc",
            "-movflags", "+faststart", "-fflags", "+genpts", out]
    rc, _, _ = _run(cmd, timeout=5400)
    if rc == 0 and os.path.isfile(out) and is_valid(out):
        return out
    # codec/container aneh -> encode ulang, jangan menyerah di copy
    cmd2 = [FFMPEG, "-y", "-hide_banner", "-loglevel", "error",
            "-user_agent", UA]
    if referer:
        cmd2 += ["-referer", referer]
    cmd2 += ["-allowed_extensions", "ALL",
             "-protocol_whitelist", "file,http,https,tcp,tls,crypto,pipe,httpproxy",
             "-i", url, "-map", "0:v:0?", "-map", "0:a:0?",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", out]
    rc, _, _ = _run(cmd2, timeout=9000)
    if rc == 0 and os.path.isfile(out) and is_valid(out):
        return out
    return None



# ---------------------------------------------------------------------------
# HLS "slideshow": playlist yang isinya GAMBAR, bukan potongan video.
#
# Kasus nyata: index.m3u8 berisi img0.jpeg..img61.jpeg, masing-masing dengan
# #EXTINF 8-17 detik. ffmpeg bisa baca durasi totalnya, tapi tidak tahu ukuran
# gambarnya ("unspecified size"), jadi penulisan MP4 gagal -> hasil 0 detik.
# Solusi: unduh gambarnya, susun ulang pakai concat demuxer + durasi tiap
# gambar, encode jadi MP4 H.264 yang durasinya kebaca Telegram.
# ---------------------------------------------------------------------------

IMAGE_MAGIC = ((b"\xff\xd8\xff", ".jpg"), (b"\x89PNG\r\n\x1a\n", ".png"),
               (b"GIF8", ".gif"), (b"BM", ".bmp"))


def _headers(referer="", extra=None):
    h = {"User-Agent": UA, "Accept": "*/*"}
    if referer:
        h["Referer"] = referer
    if extra:
        h.update(extra)
    return h


def _http_get(url, referer="", timeout=60, extra=None):
    req = urllib.request.Request(url, headers=_headers(referer, extra))
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


KNOWN_PLATFORMS = ("youtube.com", "youtu.be", "instagram.com", "tiktok.com",
                   "facebook.com", "fb.watch", "twitter.com", "x.com", "vimeo.com",
                   "dailymotion.com", "twitch.tv", "bilibili.com", "douyin.com",
                   "spotify.com", "soundcloud.com")


def is_playlist_url(url):
    """True kalau URL ini kemungkinan playlist HLS (murah, tanpa unduh isi)."""
    low = (url or "").lower()
    if ".m3u8" in low or "m3u8" in low:
        return True
    if not low.startswith("http"):
        return False
    # platform besar: hampir pasti bukan HLS langsung, jangan buang waktu HEAD
    if any(d in low for d in KNOWN_PLATFORMS):
        return False
    try:
        req = urllib.request.Request(url, headers=_headers(), method="HEAD")
        with urllib.request.urlopen(req, timeout=10) as r:
            ct = (r.headers.get("Content-Type") or "").lower()
        return "mpegurl" in ct or "m3u8" in ct
    except Exception:
        return False


def _resolve_seg(base_url, seg):
    """Resolve nama segmen relatif. Mendukung proxy ?upstream=<playlist>."""
    if not seg:
        return seg
    u = urllib.parse.urlsplit(base_url)
    qs = urllib.parse.parse_qs(u.query)
    up = (qs.get("upstream") or [None])[0]
    if up:
        qs["upstream"] = [urllib.parse.urljoin(up, seg)]
        return urllib.parse.urlunsplit((u.scheme, u.netloc, u.path,
                                        urllib.parse.urlencode(qs, doseq=True), ""))
    return urllib.parse.urljoin(base_url, seg)


def parse_playlist(text, base_url):
    """-> (segmen [(url, durasi)], audio_url, varian [url])"""
    segs, variants = [], []
    dur = None
    audio = None
    want_variant = False
    for raw_line in text.splitlines():
        ln = raw_line.strip()
        if not ln:
            continue
        low = ln.lower()
        if low.startswith("#ext-x-media:"):
            if "type=audio" in low:
                m = re.search(r'uri\s*=\s*"([^"]+)"', ln, re.I)
                if m:
                    audio = _resolve_seg(base_url, m.group(1))
        elif low.startswith("#ext-x-stream-inf"):
            want_variant = True
        elif low.startswith("#extinf:"):
            try:
                dur = float(low.split(":", 1)[1].split(",")[0])
            except (ValueError, IndexError):
                dur = None
        elif low.startswith("#"):
            continue
        elif want_variant:
            variants.append(_resolve_seg(base_url, ln))
            want_variant = False
        else:
            segs.append((_resolve_seg(base_url, ln),
                         dur if (dur and dur > 0) else 4.0))
            dur = None
    return segs, audio, variants


def _sniff_kind(url, referer=""):
    """Lihat 64 byte pertama segmen -> ekstensi gambar, atau None kalau video."""
    try:
        head = _http_get(url, referer, timeout=30, extra={"Range": "bytes=0-127"})[:128]
    except Exception:
        return None
    for magic, ext in IMAGE_MAGIC:
        if head.startswith(magic):
            return ext
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return ".webp"
    return None


def _grab_segment(url, path, referer):
    for attempt in range(3):
        try:
            data = _http_get(url, referer, timeout=120)
            if data:
                with open(path, "wb") as f:
                    f.write(data)
                if os.path.getsize(path) > 0:
                    return True
        except Exception:
            pass
        time.sleep(1 + attempt * 2)
    return False


def _image_size(path):
    rc, out, _ = _run([FFPROBE, "-v", "error", "-select_streams", "v:0",
                       "-show_entries", "stream=width,height", "-of", "json", path], timeout=60)
    try:
        s = json.loads(out)["streams"][0]
        return int(s["width"]), int(s["height"])
    except Exception:
        return 0, 0


def build_slideshow(url, workdir=None, referer="", max_segments=6000, on_progress=None):
    """HLS berisi gambar -> MP4. Return path, atau None kalau bukan kasus ini."""
    if not is_playlist_url(url):
        return None
    try:
        text = _http_get(url, referer, timeout=60).decode("utf-8", "replace")
    except Exception as e:
        log_line = "[slideshow] playlist gagal diambil: %s" % str(e)[:120]
        print(log_line, file=sys.stderr)
        return None
    if "#EXTM3U" not in text.upper():
        return None

    segs, audio, variants = parse_playlist(text, url)
    if not segs and variants:
        return build_slideshow(variants[-1], workdir, referer, max_segments, on_progress)
    if not segs:
        return None
    ext = _sniff_kind(segs[0][0], referer)
    if not ext:
        return None                       # segmen video biasa -> jalur lama

    if len(segs) > max_segments:
        segs = segs[:max_segments]

    tmp = workdir is None
    root = workdir or tempfile.mkdtemp(prefix="vslide-")
    frames = os.path.join(root, "frames")
    os.makedirs(frames, exist_ok=True)

    def job(i, u):
        path = os.path.join(frames, "f%05d%s" % (i, ext))
        return (u, path, referer), path

    ok, total = [], len(segs)
    with ThreadPoolExecutor(max_workers=6) as pool:
        futs = {}
        for i, (u, _d) in enumerate(segs):
            args, path = job(i, u)
            futs[pool.submit(_grab_segment, *args)] = (i, path)
        done = 0
        for fut in as_completed(futs):
            i, path = futs[fut]
            done += 1
            try:
                if fut.result() and os.path.getsize(path) > 0:
                    ok.append((i, path))
            except Exception:
                pass
            if on_progress:
                try:
                    on_progress(done, total)
                except Exception:
                    pass

    if len(ok) < max(1, int(total * 0.5)):
        print("[slideshow] segmen gagal diunduh: %d/%d" % (total - len(ok), total), file=sys.stderr)
        return None
    ok.sort(key=lambda x: x[0])

    # semua gambar disamakan ukurannya biar concat tidak pecah
    w, h = _image_size(ok[0][1])
    if w <= 0 or h <= 0:
        return None
    w, h = (w // 2) * 2, (h // 2) * 2

    listfile = os.path.join(root, "slide.ffconcat")
    with open(listfile, "w", encoding="utf-8") as f:
        f.write("ffconcat version 1.0\n")
        for idx, (i, path) in enumerate(ok):
            dur = segs[i][1]
            f.write("file '%s'\n" % path.replace("'", "'\\''"))
            f.write("duration %.6f\n" % dur)
        f.write("file '%s'\n" % ok[-1][1].replace("'", "'\\''"))

    audio_path = None
    if audio:
        audio_path = os.path.join(root, "audio.m4a")
        rc, _, _ = _run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error",
                         "-user_agent", UA,
                         "-protocol_whitelist",
                         "file,http,https,tcp,tls,crypto,pipe,httpproxy",
                         "-i", audio, "-vn", "-c:a", "aac", "-b:a", "128k", audio_path],
                        timeout=3600)
        if rc != 0 or not os.path.isfile(audio_path) or os.path.getsize(audio_path) == 0:
            audio_path = None

    out = os.path.join(root, "slideshow.mp4")
    vf = ("scale=%d:%d:force_original_aspect_ratio=decrease,"
          "pad=%d:%d:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p" % (w, h, w, h))
    base = [FFMPEG, "-y", "-hide_banner", "-loglevel", "error",
            "-f", "concat", "-safe", "0", "-i", listfile]
    if audio_path:
        base += ["-i", audio_path]
    tail = ["-map", "0:v:0"] + (["-map", "1:a:0"] if audio_path else [])
    tail += ["-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
             "-pix_fmt", "yuv420p", "-g", "50"]
    if audio_path:
        tail += ["-c:a", "aac", "-b:a", "128k", "-shortest"]
    tail += ["-movflags", "+faststart", out]

    for fps_flag in (["-fps_mode", "cfr", "-r", "25"], ["-vsync", "cfr", "-r", "25"]):
        cmd = base[:] + fps_flag + tail
        rc, _, err = _run(cmd, timeout=7200)
        if rc == 0 and is_valid(out):
            return out
        print("[slideshow] encode gagal (%s): %s" % (fps_flag[0], err.strip()[:200]),
              file=sys.stderr)

    if tmp and not is_valid(out):
        shutil.rmtree(root, ignore_errors=True)
    return None


# ---------------------------------------------------------------------------
# RESOLVER HALAMAN -> FILE MEDIA
#
# Banyak situs tidak membagikan link .m3u8/.mp4. Yang dibagikan URL halaman
# (contoh: https://www.indoav.com/video/<judul>). Pemutar di halaman itu
# memanggil API internal, dan jawabannya DIENKRIPSI (base64 dibalik + RC4)
# supaya tidak bisa diambil sembarangan. Fungsi di bawah membongkar jalur
# itu dan mengembalikan URL media aslinya. Algoritma + kuncinya diambil dari
# script pemutar publik situs itu sendiri (bukan dari server kita).
# ---------------------------------------------------------------------------

_RC4_KEY = "AD()*@Eak2930:F><AFZxmvnyucnf03-=+!@%(^_#%&)$*(%akhad"
_MEDIA_EXT = re.compile(r"\.(mp4|mkv|webm|mov|ts|m3u8)(\?|$|&)", re.I)


def _rc4_str(data, key):
    """RC4 (sama persis dengan yang dipakai pemutar situsnya)."""
    s = list(range(256))
    j = 0
    for i in range(256):
        j = (j + s[i] + ord(key[i % len(key)])) % 256
        s[i], s[j] = s[j], s[i]
    i = j = 0
    out = []
    for ch in data:
        i = (i + 1) % 256
        j = (j + s[i]) % 256
        s[i], s[j] = s[j], s[i]
        out.append(chr(ord(ch) ^ s[(s[i] + s[j]) % 256]))
    return "".join(out)


def _rev(s):
    return s[::-1]


def _b64e(s):
    return base64.b64encode(s.encode("latin-1")).decode()


def _b64d(s):
    return base64.b64decode(s).decode("latin-1")


def _post_form(url, body, referer="", timeout=40):
    extra = {"Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
             "X-REQUESTED-WITH": "official-app",
             "X-Requested-With": "official-app"}
    req = urllib.request.Request(url, data=body.encode(), headers=_headers(referer, extra),
                                 method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def _indoav_sig(code, mode="EM"):
    """Tanda tangan yang dipakai API pemutar (berlaku beberapa detik)."""
    t = time.localtime()
    stamp = (":.e:%d/%d/%d@%d:%d:%d"
             % (t.tm_mday, t.tm_mon, t.tm_year, t.tm_hour, t.tm_min, t.tm_sec))
    rnd = "".join(random.choice(string.ascii_letters + string.digits) for _ in range(10))
    inner = rnd + ":.a:" + _rev(code) + stamp + ":.s:" + mode
    s = _rev(_b64e(inner))
    s = _rc4_str(s, _RC4_KEY)
    return _rev(_b64e(s))


def _indoav_decode(text):
    return _rc4_str(_b64d(_rev(text.strip())), _RC4_KEY)


def _resolve_indoav(url):
    """indoav.com / indoav.app -> URL m3u8 asli. None kalau tidak ketemu."""
    parts = urllib.parse.urlsplit(url)
    path = parts.path or "/"
    code = ""
    m = re.search(r"/(?:d|e|v)/([A-Za-z0-9_-]{6,})", path)
    if m and "/video/" not in path:
        code = m.group(1)
    page = ""
    if not code or "/video/" in path:
        for _ in range(3):
            try:
                page = (_http_get(url, referer=parts.scheme + "://" + (parts.netloc or ""),
                                  timeout=40) or b"").decode("utf-8", "replace")
            except Exception:
                page = ""
            m = re.search(r'data-filecode="([A-Za-z0-9_-]+)"', page)
            if not m:
                m = re.search(r"/(?:d|e)/([A-Za-z0-9_-]{6,})", page)
            if m:
                code = m.group(1)
                break
            time.sleep(1.0)
    if not code:
        return None

    api = "https://www.indoav.com"
    ref = api + "/d/" + code
    # situs ini kadang menjawab dengan halaman iseng (anti-bot), jadi coba beberapa kali
    for ep, extra in (("/video/load/", ""),
                      ("/video/v/", "&origin=https%3A%2F%2Fwww.indoav.com")):
        for _ in range(4):
            sig = _indoav_sig(code)
            q = urllib.parse.quote(sig, safe="")
            try:
                txt = _post_form(api + ep + sig + "/", "video=" + q + extra, referer=ref)
            except Exception as e:
                print("[resolve] api %s: %s" % (ep, str(e)[:120]), file=sys.stderr)
                time.sleep(1.0)
                continue
            if len(txt.strip()) < 24 or txt.lstrip().startswith("<"):
                time.sleep(0.8)
                continue
            try:
                plain = _indoav_decode(txt)
            except Exception:
                time.sleep(0.8)
                continue
            m = re.search(r"https?://[^\s\"'<>]+\.(?:m3u8|mp4)[^\s\"'<>]*", plain)
            if m:
                return m.group(0)
            break       # jawaban sah tapi bukan media (/video/v/ = daftar iklan)
    return None


def _resolve_generic(url):
    """Halaman biasa: cari URL m3u8/mp4 di dalam HTML-nya."""
    try:
        html = (_http_get(url, referer=url, timeout=40) or b"").decode("utf-8", "replace")
    except Exception:
        return None
    if not html:
        return None
    html = html.replace("\\/", "/")
    for m in re.finditer(r"""https?://[^\s"'<>\\]+""", html):
        u = m.group(0).rstrip(",;)")
        if _MEDIA_EXT.search(u) and "m3u8" in u.lower():
            return u
    for m in re.finditer(r"""https?://[^\s"'<>\\]+""", html):
        u = m.group(0).rstrip(",;)")
        if _MEDIA_EXT.search(u):
            return u
    return None


def resolve_page(url, generic=False):
    """URL halaman -> URL media. None kalau bukan halaman yang dikenal."""
    try:
        host = (urllib.parse.urlsplit(url).hostname or "").lower()
    except Exception:
        return None
    if not host:
        return None
    if any(d in host for d in KNOWN_PLATFORMS):
        return None           # biar yt-dlp yang urus
    try:
        if "indoav" in host:
            return _resolve_indoav(url)
        if generic:
            return _resolve_generic(url)
    except Exception as e:
        print("[resolve] %s: %s" % (host, str(e)[:140]), file=sys.stderr)
    return None


def build(url: str, workdir: Optional[str] = None, title: str = "",
          referer: str = "") -> VideoInfo:
    """url -> VideoInfo siap dikirim. Lempar CleanError kalau memang tidak ada isinya."""
    tmp = False
    if workdir is None:
        workdir = tempfile.mkdtemp(prefix="vfix-")
        tmp = True
    os.makedirs(workdir, exist_ok=True)

    # link halaman (bukan file) -> cari dulu URL medianya
    target = url
    if not is_playlist_url(url) and not _MEDIA_EXT.search(urllib.parse.urlsplit(url).path or ""):
        target = resolve_page(url) or url

    raw = None
    if is_playlist_url(target):
        # HLS berisi gambar (slideshow) tidak akan pernah jadi MP4 lewat yt-dlp/ffmpeg biasa
        raw = build_slideshow(target, workdir, referer=referer)
    if not raw:
        raw = _ytdlp(target, workdir) or _ffmpeg_direct(target, workdir, referer)
    if not raw and target == url:
        # terakhir: pindai HTML halaman buat cari file media yang tidak kelihatan
        alt = resolve_page(url, generic=True)
        if alt:
            if is_playlist_url(alt):
                raw = build_slideshow(alt, workdir, referer=referer)
            if not raw:
                raw = _ytdlp(alt, workdir) or _ffmpeg_direct(alt, workdir, referer)
    if not raw:
        raise CleanError("Sumbernya tidak mengirim isi video (potongannya kosong/404/mati).")

    if not is_valid(raw):
        # boleh jadi cuma container dingin -> coba remux dulu sebelum menyerah
        fixed = os.path.join(workdir, "fixed.mp4")
        if not remux(raw, fixed):
            raise CleanError("Hasil unduhan tidak ada gambarnya (durasi 0), jadi tidak dikirim.")
        raw = fixed

    name = safe_name(title or os.path.splitext(os.path.basename(raw))[0])
    if name.startswith("dl") or name == "direct":
        name = "video"
    final = os.path.join(workdir, f"{name}.mp4")
    if os.path.abspath(final) != os.path.abspath(raw):
        ok = remux(raw, final)
        if not ok:               # jangan kirim versi mentah, mending gagal jujur
            raise CleanError("Video gagal dinormalisasi menjadi MP4 yang bisa diputar.")
    info = probe(final)
    if not info or info["duration"] < MIN_DURATION or info["width"] <= 0:
        raise CleanError("Durasi video tetap 0 setelah diproses, jadi tidak dikirim.")
    thumb = make_thumb(final, os.path.join(workdir, "thumb.jpg"))
    vi = VideoInfo(
        path=final,
        duration=max(1, int(round(info["duration"]))),
        width=info["width"],
        height=info["height"],
        size=info["size"],
        title=name,
        thumb=thumb,
    )
    if tmp:
        vi.path = final
    return vi


if __name__ == "__main__":
    import sys
    u = sys.argv[1]
    vi = build(u)
    print(json.dumps(asdict(vi), indent=2, ensure_ascii=False))
