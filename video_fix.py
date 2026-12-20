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
import shutil
import subprocess
import tempfile
import unicodedata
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
            "-protocol_whitelist", "file,http,https,tcp,tls,crypto,pipe",
            "-i", url,
            "-map", "0:v:0?", "-map", "0:a:0?",
            "-c", "copy", "-bsf:a", "aac_adtstoasc",
            "-movflags", "+faststart", "-fflags", "+genpts", out]
    rc, _, _ = _run(cmd, timeout=5400)
    if rc == 0 and os.path.isfile(out) and is_valid(out):
        return out
    return None


def build(url: str, workdir: Optional[str] = None, title: str = "",
          referer: str = "") -> VideoInfo:
    """url -> VideoInfo siap dikirim. Lempar CleanError kalau memang tidak ada isinya."""
    tmp = False
    if workdir is None:
        workdir = tempfile.mkdtemp(prefix="vfix-")
        tmp = True
    os.makedirs(workdir, exist_ok=True)

    raw = _ytdlp(url, workdir) or _ffmpeg_direct(url, workdir, referer)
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
