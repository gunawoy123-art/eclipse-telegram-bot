# -*- coding: utf-8 -*-
"""Menu V6 — implementasi fitur: MAIN, TOOLS (search/analisis/convert/image/text/crypto/network/game/dev).

Bypass / Group / User / Settings / Help / Feedback / Admin ada di menu_toolz2.
"""
import os
import re
import io
import json
import time
import uuid
import base64
import socket
import ssl
import shutil
import hashlib
import difflib
import zipfile
import subprocess
import urllib.parse
import html

from features.tgapi import tg
from features import v6state
from features.v6reg import (
    ACTIONS, INPUTS, DOCS, PHOTOS, e, say, ask, back_kb, nav_kb,
    tmp_path, act, on_input, on_doc, on_photo, fetch_doc, pref, store_get, store_set,
    URL_RE, UA, TMP,
)


# ============================================================== helper =====
def _headers():
    return {"User-Agent": UA, "Accept-Language": "id-ID,id;q=0.9,en;q=0.8"}


def _http_get(url, **kw):
    import requests
    headers = _headers()
    headers.update(kw.pop("headers", {}) or {})
    return requests.get(url, headers=headers, timeout=kw.pop("timeout", 18), **kw)


def _http_post(url, **kw):
    import requests
    headers = _headers()
    headers.update(kw.pop("headers", {}) or {})
    return requests.post(url, headers=headers, timeout=kw.pop("timeout", 18), **kw)


def _v6():
    from features import menu_v6
    return menu_v6


def _bot_username():
    try:
        me = tg.api("getMe")
        if me and me.get("username"):
            return me["username"]
    except Exception:
        pass
    return ""


# ================================================================ MAIN =====
@act("main:sum")
def a_main_sum(uid, chat_id, mid):
    st = __import__("store").stats()
    v6 = _v6()
    lat = v6.latency_ms()
    say(chat_id, (
        "🎯 <b>RINGKASAN BOT</b>\n\n"
        "👥 Total pengguna: <b>%d</b>\n"
        "🟢 Aktif 24 jam: <b>%d</b>\n"
        "👑 Premium: <b>%d</b>\n"
        "🚫 Banned: <b>%d</b>\n"
        "⚒️ Total fitur: <b>%d</b>\n"
        "💨 Latensi: <b>%s</b>\n"
        "🏃 Uptime: <b>%s</b>"
    ) % (st["users"], st["active24"], st["premium"], st["banned"],
         v6.FEATURE_TOTAL, ("%d ms" % lat) if lat is not None else "-", v6.uptime_str()),
        kb=nav_kb("main"))


@act("main:quick")
def a_main_quick(uid, chat_id, mid):
    rows = [
        [{"text": "📥 Download", "callback_data": "v|m:tools:download"},
         {"text": "🔓 Bypass", "callback_data": "v|m:bypass"}],
        [{"text": "🛠 Tools", "callback_data": "v|m:tools"},
         {"text": "👤 Profil", "callback_data": "v|m:user:profile"}],
        [{"text": "📮 Feedback", "callback_data": "v|act:feedback"}],
        [{"text": "⬅️ Kembali", "callback_data": "v|m:main"}],
    ]
    say(chat_id, "🚀 <b>QUICK ACTIONS</b>\n<i>Pilih yang mau dibuka:</i>",
        kb={"inline_keyboard": rows})


@act("main:info")
def a_main_info(uid, chat_id, mid):
    v6 = _v6()
    say(chat_id, (
        "📰 <b>INFO ECLIPSE</b>\n\n"
        "ECLIPSE adalah bot multi-fungsi: downloader, tools, bypass, group manager, dan AI.\n\n"
        "👑 Owner: @%s\n"
        "⚒️ Total fitur: <b>%d</b>\n"
        "📦 Versi menu: <b>V6</b>\n"
        "🌐 Command: /start /menu /main /tools /bypass /group /user /status /settings /help /feedback /admin"
    ) % (e(v6.OWNER_USERNAME), v6.FEATURE_TOTAL), kb=nav_kb("main"))


@act("main:board")
def a_main_board(uid, chat_id, mid):
    import store
    rows = store.leaderboard(10)
    if not rows:
        say(chat_id, "🏆 Belum ada data leaderboard.", kb=nav_kb("main"))
        return
    lines = ["🏆 <b>LEADERBOARD</b>\n"]
    for i, r in enumerate(rows, 1):
        who = ("@" + r["username"]) if r.get("username") else (r.get("first_name") or str(r["uid"]))
        lines.append("%d. %s — <b>%d</b> poin" % (i, e(who), r.get("score") or 0))
    say(chat_id, "\n".join(lines), kb=nav_kb("main"))


# ============================================================== SEARCH =====
def _fmt_results(title, items):
    lines = ["🔎 <b>%s</b>\n" % e(title)]
    for i, it in enumerate(items, 1):
        lines.append("%d. <a href=\"%s\">%s</a>" % (
            i, html.escape(it.get("link") or "", quote=True), e((it.get("title") or "")[:110])))
        if it.get("snippet"):
            lines.append("   %s" % e(it["snippet"][:200]))
    return "\n".join(lines)[:3900]


def _search_google(q):
    out = []
    try:
        r = _http_get("https://www.google.com/search", params={"q": q, "hl": "id", "num": 8})
        text = r.text or ""
        for m in re.finditer(r'<a href="/url\?q=(https?://[^&"]+)[^"]*"[^>]*>(.*?)</a>', text, re.S):
            link = urllib.parse.unquote(m.group(1))
            title = re.sub(r"<[^>]+>", "", m.group(2)).strip()
            if link and title and "google." not in link:
                out.append({"title": title, "link": link, "snippet": ""})
        if not out:
            for m in re.finditer(r'<a[^>]+href="(https?://[^"]+)"[^>]*>[^<]{0,200}<br[^>]*><h3[^>]*>(.*?)</h3>', text, re.S):
                out.append({"title": re.sub(r"<[^>]+>", "", m.group(2)).strip(),
                            "link": m.group(1), "snippet": ""})
    except Exception:
        pass
    return out[:8]


def _search_ddg(q):
    out = []
    try:
        r = _http_post("https://html.duckduckgo.com/html/", data={"q": q})
        for m in re.finditer(r'class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', r.text or "", re.S):
            link = html.unescape(m.group(1))
            if "uddg=" in link:
                qs = urllib.parse.parse_qs(urllib.parse.urlparse(link).query)
                link = (qs.get("uddg") or [link])[0]
            out.append({"title": re.sub(r"<[^>]+>", "", m.group(2)).strip(),
                        "link": link, "snippet": ""})
            if len(out) >= 8:
                break
    except Exception:
        pass
    return out


def _search_yt(q):
    out = []
    try:
        import yt_dlp
        opts = {"quiet": True, "skip_download": True, "extract_flat": True,
                "noplaylist": True, "no_warnings": True}
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info("ytsearch5:%s" % q, download=False)
        for ent in (info or {}).get("entries") or []:
            vid = ent.get("id") or ""
            link = ent.get("webpage_url") or ("https://www.youtube.com/watch?v=%s" % vid)
            dur = ent.get("duration")
            snip = ("Durasi: %s · %s" % (
                "%02d:%02d" % (int(dur) // 60, int(dur) % 60) if dur else "-",
                ent.get("channel") or ent.get("uploader") or "-"))
            out.append({"title": ent.get("title") or vid, "link": link, "snippet": snip})
    except Exception:
        pass
    return out[:5]


def _search_gh(q):
    out = []
    try:
        r = _http_get("https://api.github.com/search/repositories",
                      params={"q": q, "per_page": 6},
                      headers={"Accept": "application/vnd.github+json"})
        for it in (r.json() or {}).get("items") or []:
            out.append({"title": "%s ★%s" % (it.get("full_name"), it.get("stargazers_count")),
                        "link": it.get("html_url"),
                        "snippet": (it.get("description") or "")[:180]})
    except Exception:
        pass
    return out[:6]


def _search_so(q):
    out = []
    try:
        r = _http_get("https://api.stackexchange.com/2.3/search/advanced",
                      params={"order": "desc", "sort": "relevance", "q": q,
                              "site": "stackoverflow", "pagesize": 6})
        for it in (r.json() or {}).get("items") or []:
            out.append({"title": "%s (score %s)" % (it.get("title"), it.get("score")),
                        "link": it.get("link"),
                        "snippet": "Jawaban: %s · Dijawab: %s" % (
                            it.get("answer_count"), it.get("is_answered"))})
    except Exception:
        pass
    return out[:6]


def _search_img(uid, chat_id, q):
    urls = []
    try:
        r = _http_get("https://www.bing.com/images/search", params={"q": q, "form": "HDRSC2"})
        for m in re.finditer(r'murl&quot;:&quot;(https?://[^&"]+?)&quot;', r.text or ""):
            u = html.unescape(m.group(1))
            if u not in urls:
                urls.append(u)
            if len(urls) >= 5:
                break
    except Exception:
        pass
    if not urls:
        say(chat_id, "❌ Tidak ada gambar ditemukan untuk: <i>%s</i>" % e(q[:100]), kb=nav_kb("tools:search"))
        return
    say(chat_id, "🖼 <b>Hasil gambar: %s</b>" % e(q[:80]), kb=nav_kb("tools:search"))
    for u in urls:
        tg.photo(chat_id, u)
    say(chat_id, "Selesai — %d gambar." % len(urls), kb=nav_kb("tools:search"))


SEARCH_PROMPT = {
    "google": "🔍 Kirim kata kunci untuk dicari di <b>Google</b>.",
    "bing": "🔍 Kirim kata kunci untuk dicari di <b>Bing</b>.",
    "ddg": "🔍 Kirim kata kunci untuk dicari di <b>DuckDuckGo</b>.",
    "yt": "▶️ Kirim kata kunci untuk dicari di <b>YouTube</b>.",
    "wiki": "📖 Kirim kata kunci untuk dicari di <b>Wikipedia</b>.",
    "gh": "🐙 Kirim kata kunci repository di <b>GitHub</b>.",
    "so": "📚 Kirim pertanyaan untuk dicari di <b>Stack Overflow</b>.",
    "img": "🖼 Kirim kata kunci untuk <b>Image search</b>.",
}


def _mk_search(engine):
    def fn(uid, chat_id, mid):
        ask(uid, chat_id, "search", SEARCH_PROMPT[engine], engine)
    return fn


for _k in SEARCH_PROMPT:
    ACTIONS["search:" + _k] = _mk_search(_k)


@on_input("search")
def i_search(uid, chat_id, mid, text, extra):
    q = (text or "").strip()[:200]
    if not q:
        say(chat_id, "Kata kuncinya kosong.", kb=nav_kb("tools:search"))
        return True
    kb = nav_kb("tools:search")
    if extra == "img":
        _search_img(uid, chat_id, q)
        return True
    title, items = "Hasil", []
    if extra == "google":
        items = _search_google(q)
        title = "Google · %s" % q[:60]
        if not items:
            from features import tools as ft
            items = ft._bing(q)[:8]
            title = "Bing (fallback) · %s" % q[:60]
    elif extra == "bing":
        from features import tools as ft
        items = ft._bing(q)[:8]
        title = "Bing · %s" % q[:60]
    elif extra == "ddg":
        items = _search_ddg(q)
        title = "DuckDuckGo · %s" % q[:60]
    elif extra == "yt":
        items = _search_yt(q)
        title = "YouTube · %s" % q[:60]
    elif extra == "wiki":
        from features import internet
        for it in internet.search(q, 5):
            items.append({"title": it.get("title"), "link": it.get("url"), "snippet": it.get("snippet")})
        title = "Wikipedia · %s" % q[:60]
    elif extra == "gh":
        items = _search_gh(q)
        title = "GitHub · %s" % q[:60]
    elif extra == "so":
        items = _search_so(q)
        title = "Stack Overflow · %s" % q[:60]
    if not items:
        say(chat_id, "❌ Tidak ada hasil untuk: <i>%s</i>" % e(q), kb=kb)
        return True
    say(chat_id, _fmt_results(title, items), kb=kb)
    return True


# ============================================================ DOWNLOAD ====
DL_PROMPTS = {
    "tiktok": "🎵 <b>TikTok</b> (no watermark)\nKirim link TikTok-nya.",
    "instagram": "📸 <b>Instagram</b> (photo / reel / story)\nKirim link-nya.",
    "youtube": "▶️ <b>YouTube</b> (video / audio / sub)\nKirim link YouTube-nya.",
    "twitter": "🐦 <b>Twitter / X</b>\nKirim link tweet/video-nya.",
    "facebook": "📘 <b>Facebook</b>\nKirim link video-nya.",
    "spotify": "🎧 <b>Spotify</b> (track / playlist)\nKirim link-nya.",
    "soundcloud": "☁️ <b>SoundCloud</b>\nKirim link-nya.",
    "pixiv": "🎨 <b>Pixiv</b>\nKirim link-nya.",
    "reddit": "👽 <b>Reddit</b>\nKirim link post-nya.",
    "pinterest": "📌 <b>Pinterest</b>\nKirim link-nya.",
    "auto": "🔎 <b>Auto-detect</b>\nKirim link apa saja — bot akan mendeteksi sumbernya.",
}


def _mk_dl(platform):
    def fn(uid, chat_id, mid):
        ask(uid, chat_id, "dl", DL_PROMPTS[platform], platform)
    return fn


for _k in DL_PROMPTS:
    ACTIONS["dl:" + _k] = _mk_dl(_k)


@on_input("dl")
def i_dl(uid, chat_id, mid, text, extra):
    if URL_RE.search(text or ""):
        v6state.clear(uid)
        return False  # lempar ke downloader bot.py
    ask(uid, chat_id, "dl", "Kirim link lengkap (mulai http…) ya.", extra)
    return True


# ============================================================ ANALISIS ====
@act("anal:check")
def a_anal_check(uid, chat_id, mid):
    ask(uid, chat_id, "anal_file",
        "🔎 Kirim file yang mau dicek (zip / sh / apk / exe / lainnya, maks 20 MB) sebagai dokumen.")


@act("anal:level")
def a_anal_level(uid, chat_id, mid):
    say(chat_id, (
        "🚦 <b>TINGKAT BAHAYA</b>\n\n"
        "🔴 <b>Malware</b> — ditemukan beberapa penanda berbahaya sekaligus "
        "(mis. perintah unduh + jalankan file, obfuscation, akses jaringan, akses sistem).\n"
        "🟠 <b>Virus / mencurigakan</b> — ada 1–2 penanda yang perlu dicek manual.\n"
        "🟢 <b>Aman</b> — tidak ditemukan penanda berbahaya.\n\n"
        "<i>Pengecekan ini statis (membaca isi file, tidak menjalankan file).</i>"
    ), kb=nav_kb("tools:analisis"))


@act("anal:find")
def a_anal_find(uid, chat_id, mid):
    last = _LAST_FILE.get(uid)
    if not last:
        say(chat_id, "🔎 Belum ada file yang dicek. Jalankan <b>Pengecekan</b> dulu.",
            kb=nav_kb("tools:analisis"))
        return
    ask(uid, chat_id, "find", "🔦 Kirim kata kunci yang mau dicari di dalam file <code>%s</code>."
        % e(last[1]), last[0])


_LAST_FILE = {}

_DANGER_MARKERS = [
    ("curl ", 1), ("wget ", 1), ("eval(", 1), ("base64 -d", 1), ("chmod +x", 1),
    ("nc -e", 2), ("/dev/tcp/", 2), ("bash -i", 2), ("powershell -enc", 2),
    ("os.system", 1), ("subprocess", 1), ("rm -rf", 1), ("dd if=", 1),
    ("xmrig", 3), ("stratum", 3), ("keylog", 2), ("ransom", 3),
    ("AndroidManifest.xml", 1), ("classes.dex", 1), ("\\x7fELF", 1),
    ("ncat", 1), ("socat", 2), ("crontab", 1), ("ssh-rsa", 1),
]


def _analyze_file(path, name):
    size = os.path.getsize(path)
    sha = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            sha.update(chunk)
    ext = os.path.splitext(name.lower())[1]
    lines = [
        "📊 <b>PENGECEKAN FILE</b>",
        "Nama: <code>%s</code>" % e(name[:100]),
        "Ukuran: %.2f MB" % (size / 1048576.0),
        "Ekstensi: <code>%s</code>" % e(ext or "-"),
        "SHA-256: <code>%s</code>" % sha.hexdigest(),
    ]
    blob = b""
    try:
        with open(path, "rb") as fh:
            blob = fh.read(400000)
    except Exception:
        pass
    hits = []
    text = blob.decode("latin-1", "ignore")
    for marker, weight in _DANGER_MARKERS:
        if marker.lower() in text.lower():
            hits.append((marker, weight))
    try:
        with open(path, "rb") as fh:
            head = fh.read(4)
        if head == b"\x7fELF":
            lines.append("Jenis: <b>ELF binary</b>")
        elif zipfile.is_zipfile(path):
            with zipfile.ZipFile(path) as zf:
                names = zf.namelist()
            lines.append("Arsip: <b>%d</b> entri (zip/apk)" % len(names))
            if "AndroidManifest.xml" in names:
                lines.append("Android: <b>APK</b>")
            for n in names[:15]:
                lines.append("• <code>%s</code>" % e(n[:90]))
    except Exception:
        pass
    score = sum(w for _, w in hits)
    if score >= 3:
        level = "🔴 Malware"
    elif score >= 1:
        level = "🟠 Virus / mencurigakan"
    else:
        level = "🟢 Aman"
    lines.insert(1, "Tingkat bahaya: <b>%s</b>" % level)
    if hits:
        lines.append("Penanda: " + ", ".join("<code>%s</code>" % e(m) for m, _ in hits[:12]))
    else:
        lines.append("Penanda berbahaya: <i>tidak ada</i>")
    return "\n".join(lines)[:3900], level


@on_doc("anal_file")
def d_anal_file(uid, chat_id, mid, doc, extra):
    path, name, err = fetch_doc(doc)
    if not path:
        say(chat_id, "❌ %s" % e(err), kb=nav_kb("tools:analisis"))
        return True
    _LAST_FILE[uid] = (path, name)
    out, _level = _analyze_file(path, name)
    say(chat_id, out, kb=nav_kb("tools:analisis"))
    import store
    store.log_event(uid, "anal_file", name[:50])
    return True


@on_input("find")
def i_find(uid, chat_id, mid, text, extra):
    path = extra
    q = (text or "").strip()
    if not q:
        say(chat_id, "Kata kuncinya kosong.", kb=nav_kb("tools:analisis"))
        return True
    found = []
    try:
        if zipfile.is_zipfile(path):
            with zipfile.ZipFile(path) as zf:
                for n in zf.namelist():
                    if q.lower() in n.lower():
                        found.append("entry: <code>%s</code>" % e(n[:120]))
        with open(path, "rb") as fh:
            data = fh.read(2 * 1024 * 1024)
        for i, line in enumerate(data.splitlines(), 1):
            try:
                ln = line.decode("utf-8", "ignore")
            except Exception:
                continue
            if q.lower() in ln.lower():
                found.append("baris %d: <code>%s</code>" % (i, e(ln.strip()[:160])))
            if len(found) >= 25:
                break
    except Exception as exc:
        say(chat_id, "❌ Gagal mencari: %s" % e(str(exc)[:150]), kb=nav_kb("tools:analisis"))
        return True
    if not found:
        say(chat_id, "🔦 Tidak ditemukan <code>%s</code> di file." % e(q[:80]),
            kb=nav_kb("tools:analisis"))
    else:
        say(chat_id, "🔦 <b>Hasil pencarian: %s</b>\n\n%s" % (e(q[:60]), "\n".join(found)[:3700]),
            kb=nav_kb("tools:analisis"))
    return True


# ============================================================= CONVERT ====
CONV_PROMPTS = {
    "v2mp3": "🎵 Kirim file <b>video</b> (sebagai dokumen) untuk diubah ke MP3.",
    "v2gif": "🎞 Kirim file <b>video</b> (sebagai dokumen) untuk diubah ke GIF.",
    "img2pdf": "🖼 Kirim file <b>gambar</b> (jpg/png) sebagai dokumen untuk diubah ke PDF.",
    "pdf2img": "📄 Kirim file <b>PDF</b> sebagai dokumen untuk diubah ke gambar.",
    "heic2jpg": "🖼 Kirim file <b>HEIC</b> sebagai dokumen untuk diubah ke JPG.",
    "docx2pdf": "📝 Kirim file <b>DOCX</b> sebagai dokumen untuk diubah ke PDF.",
    "audio": "🎧 Kirim file <b>audio</b> sebagai dokumen untuk dikonversi ke MP3.",
}


def _mk_conv(kind):
    def fn(uid, chat_id, mid):
        ask(uid, chat_id, "conv_doc", CONV_PROMPTS[kind], kind)
    return fn


for _k in CONV_PROMPTS:
    ACTIONS["conv:" + _k] = _mk_conv(_k)


def _ffmpeg():
    return os.getenv("FFMPEG_BIN") or shutil.which("ffmpeg")


def _run(cmd, timeout=180):
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
        return p.returncode, p.stdout.decode("utf-8", "ignore"), p.stderr.decode("utf-8", "ignore")
    except Exception as exc:
        return 1, "", str(exc)


def _txt_to_pdf(text, out_path):
    def esc(b):
        return b.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")

    lines = []
    for raw in (text or "").splitlines():
        while len(raw) > 90:
            lines.append(raw[:90])
            raw = raw[90:]
        lines.append(raw)
    if not lines:
        lines = [""]
    pages = [lines[i:i + 55] for i in range(0, len(lines), 55)]
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>"]
    kids = " ".join("%d 0 R" % (3 + i * 2) for i in range(len(pages)))
    objs.append(("<< /Type /Pages /Kids [%s] /Count %d >>" % (kids, len(pages))).encode())
    font_obj = 3 + len(pages) * 2
    for i, pg in enumerate(pages):
        page_num = 3 + i * 2
        cont_num = page_num + 1
        objs.append(("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
                     "/Resources << /Font << /F1 %d 0 R >> >> /Contents %d 0 R >>"
                     % (font_obj, cont_num)).encode())
        stream = b"BT /F1 11 Tf 40 800 Td 14 TL\n"
        for ln in pg:
            stream += b"(" + esc(ln.encode("latin-1", "replace")) + b") Tj T*\n"
        stream += b"ET"
        objs.append(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
    objs.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n" % (len(objs) + 1)
    out += b"0000000000 65535 f \n"
    for off in offsets:
        out += b"%010d 00000 n \n" % off
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
    with open(out_path, "wb") as fh:
        fh.write(bytes(out))


def _docx_text(path):
    try:
        with zipfile.ZipFile(path) as zf:
            xml = zf.read("word/document.xml").decode("utf-8", "ignore")
        xml = re.sub(r"</w:p>", "\n", xml)
        xml = re.sub(r"<[^>]+>", "", xml)
        import html as _html
        return _html.unescape(xml)
    except Exception:
        return ""


@on_doc("conv_doc")
def d_conv_doc(uid, chat_id, mid, doc, extra):
    path, name, err = fetch_doc(doc)
    if not path:
        say(chat_id, "❌ %s" % e(err), kb=nav_kb("tools:convert"))
        return True
    kb = nav_kb("tools:convert")
    note = tg.say(chat_id, "⚙️ Memproses <b>%s</b>…" % e(name[:60]))
    nid = (note or {}).get("message_id")

    def _edit(text, kb_=kb):
        if nid:
            try:
                tg.edit(chat_id, nid, text[:4000], kb=kb_)
                return
            except Exception:
                pass
        say(chat_id, text, kb=kb_)

    try:
        if extra == "v2mp3" or extra == "audio":
            ff = _ffmpeg()
            if not ff:
                _edit("❌ ffmpeg tidak tersedia di server."); return True
            out = tmp_path(os.path.splitext(name)[0] + ".mp3")
            rc, _o, err_txt = _run([ff, "-y", "-i", path, "-vn", "-b:a", "192k", out])
            if rc != 0 or not os.path.isfile(out):
                _edit("❌ Gagal convert: <code>%s</code>" % e(err_txt[-200:])); return True
            _edit("✅ Berhasil convert ke MP3.")
            tg.audio(chat_id, out, caption="🎵 <b>%s</b>" % e(os.path.basename(name)), kb=kb)
            return True
        if extra == "v2gif":
            ff = _ffmpeg()
            if not ff:
                _edit("❌ ffmpeg tidak tersedia di server."); return True
            out = tmp_path(os.path.splitext(name)[0] + ".gif")
            rc, _o, err_txt = _run([ff, "-y", "-i", path, "-vf",
                                    "fps=10,scale=480:-1:flags=lanczos", "-loop", "0", out])
            if rc != 0 or not os.path.isfile(out):
                _edit("❌ Gagal convert: <code>%s</code>" % e(err_txt[-200:])); return True
            _edit("✅ Berhasil convert ke GIF.")
            tg.animation(chat_id, out, caption="🎞 <b>%s</b>" % e(os.path.basename(name)), kb=kb)
            return True
        if extra == "img2pdf":
            from PIL import Image
            img = Image.open(path)
            if img.mode != "RGB":
                img = img.convert("RGB")
            out = tmp_path(os.path.splitext(name)[0] + ".pdf")
            img.save(out, "PDF")
            _edit("✅ Berhasil convert gambar ke PDF.")
            tg.document(chat_id, out, caption="🖼 → 📄", kb=kb)
            return True
        if extra == "pdf2img":
            try:
                import fitz
            except Exception:
                # fallback: coba pdftoppm
                if shutil.which("pdftoppm"):
                    base = tmp_path("page")
                    _run(["pdftoppm", "-png", "-r", "110", "-f", "1", "-l", "3", path, base])
                    files = sorted([os.path.join(TMP, f) for f in os.listdir(TMP) if f.startswith(os.path.basename(base))])
                    _edit("✅ Berhasil convert PDF ke gambar.")
                    for f in files[:3]:
                        tg.photo(chat_id, f, kb=kb)
                    return True
                _edit("❌ Modul PDF→image belum tersedia di server."); return True
            doc_pdf = fitz.open(path)
            n = min(3, doc_pdf.page_count)
            _edit("✅ Berhasil convert PDF (%d halaman pertama)." % n)
            for i in range(n):
                pix = doc_pdf[i].get_pixmap(dpi=110)
                fn = tmp_path("page_%d.png" % (i + 1))
                pix.save(fn)
                tg.photo(chat_id, fn, kb=kb)
            return True
        if extra == "heic2jpg":
            try:
                import pillow_heif
                pillow_heif.register_heif_opener()
            except Exception:
                pass
            from PIL import Image
            img = Image.open(path).convert("RGB")
            out = tmp_path(os.path.splitext(name)[0] + ".jpg")
            img.save(out, "JPEG", quality=90)
            _edit("✅ Berhasil convert HEIC ke JPG.")
            tg.photo(chat_id, out, kb=kb)
            return True
        if extra == "docx2pdf":
            txt = _docx_text(path)
            if not txt.strip():
                _edit("❌ Tidak bisa membaca isi DOCX."); return True
            out = tmp_path(os.path.splitext(name)[0] + ".pdf")
            _txt_to_pdf(txt, out)
            _edit("✅ Berhasil convert DOCX ke PDF (teks).")
            tg.document(chat_id, out, caption="📝 → 📄", kb=kb)
            return True
        if extra == "pdfocr":
            try:
                import fitz
                d = fitz.open(path)
                txt = "\n".join(d[i].get_text() for i in range(min(10, d.page_count)))
            except Exception:
                txt = ""
            if not txt.strip():
                _edit("❌ Tidak bisa membaca teks dari PDF ini."); return True
            _edit("✅ <b>Teks PDF</b>\n\n<pre>%s</pre>" % e(txt[:3500]))
            return True
    except Exception as exc:
        _edit("❌ Gagal convert: %s" % e(str(exc)[:150]))
        return True
    _edit("❌ Jenis konversi tidak dikenal.")
    return True


# =============================================================== IMAGE ====
IMG_PROMPTS = {
    "resize": "🖼 Kirim fotonya — nanti di-resize ke lebar maks 720px.",
    "compress": "🖼 Kirim fotonya — nanti dikompres (kualitas 45%).",
    "crop": "🖼 Kirim fotonya — nanti di-crop persegi (tengah).",
    "ocr": "🖼 Kirim fotonya — nanti dibaca teksnya (OCR).",
    "rotate": "🖼 Kirim fotonya — nanti diputar 90°.",
    "filter": "🖼 Kirim fotonya — nanti diberi filter grayscale.",
}


def _mk_img(kind):
    def fn(uid, chat_id, mid):
        ask(uid, chat_id, "photo_img", IMG_PROMPTS[kind], kind)
    return fn


for _k in IMG_PROMPTS:
    ACTIONS["img:" + _k] = _mk_img(_k)


@act("img:watermark")
def a_img_wm(uid, chat_id, mid):
    ask(uid, chat_id, "wm_text", "✍️ Kirim teks watermark-nya dulu.")


@act("img:reverse")
def a_img_reverse(uid, chat_id, mid):
    ask(uid, chat_id, "img_reverse",
        "🔍 Kirim <b>URL gambar</b> (link langsung ke gambar, bukan upload foto).")


@on_input("wm_text")
def i_wm_text(uid, chat_id, mid, text, extra):
    ask(uid, chat_id, "photo_img", "🖼 Sekarang kirim fotonya.", ("watermark", text[:60]))
    return True


@on_input("img_reverse")
def i_img_reverse(uid, chat_id, mid, text, extra):
    m = URL_RE.search(text or "")
    if not m:
        ask(uid, chat_id, "img_reverse", "Itu bukan URL. Kirim link gambar lengkap (http…).")
        return True
    u = urllib.parse.quote(m.group(0), safe="")
    kb = nav_kb("tools:image")
    say(chat_id, (
        "🔍 <b>Reverse image search</b>\n\n"
        "• <a href=\"https://lens.google.com/uploadbyurl?url=%s\">Google Lens</a>\n"
        "• <a href=\"https://yandex.com/images/search?rpt=imageview&url=%s\">Yandex</a>\n"
        "• <a href=\"https://tineye.com/search?url=%s\">TinEye</a>"
    ) % (u, u, u), kb=kb)
    return True


@on_photo("photo_img")
def p_photo_img(uid, chat_id, mid, path, extra):
    kb = nav_kb("tools:image")
    kind = extra[0] if isinstance(extra, tuple) and extra else extra
    arg = extra[1] if isinstance(extra, tuple) and len(extra) > 1 else ""
    try:
        from PIL import Image, ImageDraw
    except Exception:
        say(chat_id, "❌ Modul gambar belum tersedia di server.", kb=kb)
        return True
    try:
        img = Image.open(path)
        if kind == "resize":
            w, h = img.size
            if w > 720:
                img = img.resize((720, int(h * 720 / w)))
            out = tmp_path("resize.jpg")
            img.convert("RGB").save(out, "JPEG", quality=88)
            cap = "🖼 Resize → %dx%d" % img.size
        elif kind == "compress":
            out = tmp_path("compress.jpg")
            img.convert("RGB").save(out, "JPEG", quality=45, optimize=True)
            cap = "🖼 Compress (quality 45) · %.1f KB" % (os.path.getsize(out) / 1024.0)
        elif kind == "crop":
            w, h = img.size
            s = min(w, h)
            img = img.crop(((w - s) // 2, (h - s) // 2, (w - s) // 2 + s, (h - s) // 2 + s))
            out = tmp_path("crop.jpg")
            img.convert("RGB").save(out, "JPEG", quality=88)
            cap = "🖼 Crop 1:1 → %dx%d" % img.size
        elif kind == "rotate":
            img = img.rotate(-90, expand=True)
            out = tmp_path("rotate.jpg")
            img.convert("RGB").save(out, "JPEG", quality=88)
            cap = "🔁 Rotate 90°"
        elif kind == "filter":
            img = img.convert("L").convert("RGB")
            out = tmp_path("filter.jpg")
            img.save(out, "JPEG", quality=88)
            cap = "🎨 Filter: grayscale"
        elif kind == "watermark":
            img = img.convert("RGB")
            dr = ImageDraw.Draw(img)
            w, h = img.size
            dr.text((12, max(0, h - 30)), arg or "ECLIPSE", fill=(255, 255, 255))
            out = tmp_path("watermark.jpg")
            img.save(out, "JPEG", quality=88)
            cap = "💧 Watermark: %s" % e(arg or "ECLIPSE")
        elif kind == "ocr":
            exe = shutil.which("tesseract")
            if not exe:
                say(chat_id, "❌ OCR belum tersedia di server ini.", kb=kb)
                return True
            rc, out_txt, err_txt = _run([exe, path, "stdout", "-l", "ind+eng"], timeout=90)
            txt = (out_txt or "").strip() or "(kosong)"
            say(chat_id, "🔤 <b>OCR</b>\n\n<pre>%s</pre>" % e(txt[:3500]), kb=kb)
            return True
        else:
            say(chat_id, "❌ Aksi tidak dikenal.", kb=kb)
            return True
        tg.photo(chat_id, out, caption=cap, kb=kb)
    except Exception as exc:
        say(chat_id, "❌ Gagal proses gambar: %s" % e(str(exc)[:150]), kb=kb)
    return True


# ================================================================ TEXT ====
@act("text:pdfocr")
def a_text_pdfocr(uid, chat_id, mid):
    ask(uid, chat_id, "conv_doc", "📄 Kirim file PDF sebagai dokumen — nanti teksnya diekstrak.", "pdfocr")


@act("text:translate")
def a_text_translate(uid, chat_id, mid):
    ask(uid, chat_id, "ai_text", "🌐 Kirim teks yang mau diterjemahkan.", "translate")


@act("text:summarize")
def a_text_answer(uid, chat_id, mid):
    ask(uid, chat_id, "ai_text", "📝 Kirim teks yang mau diringkas.", "summarize")


@act("text:b64")
def a_text_b64(uid, chat_id, mid):
    ask(uid, chat_id, "textop", "🔤 Kirim teksnya — nanti ditampilkan Base64 encode + decode.", "b64")


@act("text:hash")
def a_text_hash(uid, chat_id, mid):
    ask(uid, chat_id, "textop", "🔑 Kirim teksnya — nanti dihitung MD5 / SHA1 / SHA256.", "hash")


@act("text:regex")
def a_text_regex(uid, chat_id, mid):
    ask(uid, chat_id, "textop",
        "🧪 Kirim dengan format:\n<code>pattern :: teks</code>\nContoh: <code>\\d+ :: harga 15000 dan 2000</code>",
        "regex")


@act("text:json")
def a_text_json(uid, chat_id, mid):
    ask(uid, chat_id, "textop", "🧩 Kirim JSON yang mau diformat / divalidasi.", "json")


@act("text:diff")
def a_text_diff(uid, chat_id, mid):
    ask(uid, chat_id, "diff1", "📋 Kirim <b>teks pertama</b>.")


@on_input("ai_text")
def i_ai_text(uid, chat_id, mid, text, extra):
    kb = nav_kb("tools:text")
    try:
        from features import ai
        if extra == "translate":
            out = ai.ask("Terjemahkan teks berikut ke bahasa yang paling wajar "
                         "(kalau bahasa Indonesia → inggris; kalau inggris → Indonesia). "
                         "Jawab hanya terjemahannya:\n\n" + text, uid=uid)
        else:
            out = ai.ask("Ringkas teks berikut jadi poin-poin penting:\n\n" + text, uid=uid)
    except Exception as exc:
        out = "❌ AI gagal: %s" % str(exc)[:150]
    say(chat_id, e((out or "-")[:3500]), kb=kb)
    return True


@on_input("diff1")
def i_diff1(uid, chat_id, mid, text, extra):
    ask(uid, chat_id, "diff2", "📋 Sekarang kirim <b>teks kedua</b>.", text)
    return True


@on_input("diff2")
def i_diff2(uid, chat_id, mid, text, extra):
    a = (extra or "").splitlines()
    b = (text or "").splitlines()
    d = "\n".join(difflib.unified_diff(a, b, fromfile="teks1", tofile="teks2", lineterm=""))
    if not d:
        say(chat_id, "✅ Tidak ada perbedaan.", kb=nav_kb("tools:text"))
    else:
        say(chat_id, "🧾 <b>Diff</b>\n<pre>%s</pre>" % e(d[:3600]), kb=nav_kb("tools:text"))
    return True


@on_input("textop")
def i_textop(uid, chat_id, mid, text, extra):
    kb = nav_kb("tools:text")
    try:
        if extra == "b64":
            raw = text.strip()
            lines = ["🔤 <b>Base64</b>"]
            try:
                lines.append("Encode: <code>%s</code>" % e(base64.b64encode(raw.encode()).decode()))
            except Exception:
                pass
            try:
                dec = base64.b64decode(raw + "=" * (-len(raw) % 4)).decode("utf-8")
                lines.append("Decode: <code>%s</code>" % e(dec[:1500]))
            except Exception:
                lines.append("Decode: <i>(input bukan Base64 valid)</i>")
            say(chat_id, "\n".join(lines), kb=kb)
        elif extra == "hash":
            b = text.encode("utf-8")
            say(chat_id, "🔑 <b>Hash</b>\n\nMD5: <code>%s</code>\nSHA1: <code>%s</code>\nSHA256: <code>%s</code>"
                % (hashlib.md5(b).hexdigest(), hashlib.sha1(b).hexdigest(), hashlib.sha256(b).hexdigest()),
                kb=kb)
        elif extra == "regex":
            if "::" not in text:
                say(chat_id, "Format salah. Pakai <code>pattern :: teks</code>.", kb=kb)
                return True
            pat, body = [x.strip() for x in text.split("::", 1)]
            try:
                matches = re.findall(pat, body)
            except Exception as exc:
                say(chat_id, "❌ Regex error: %s" % e(str(exc)[:150]), kb=kb)
                return True
            if not matches:
                say(chat_id, "🔍 Tidak ada match.", kb=kb)
            else:
                out = "\n".join("• <code>%s</code>" % e(str(m)[:200]) for m in matches[:30])
                say(chat_id, "✅ <b>%d match</b>\n%s" % (len(matches), out), kb=kb)
        elif extra == "json":
            try:
                obj = json.loads(text)
                pretty = json.dumps(obj, indent=2, ensure_ascii=False)
                say(chat_id, "✅ JSON valid\n<pre>%s</pre>" % e(pretty[:3400]), kb=kb)
            except Exception as exc:
                say(chat_id, "❌ JSON tidak valid: %s" % e(str(exc)[:200]), kb=kb)
    except Exception as exc:
        say(chat_id, "❌ Gagal: %s" % e(str(exc)[:150]), kb=kb)
    return True


# ============================================================== CRYPTO ====
@act("crypto:hash")
def a_crypto_hash(uid, chat_id, mid):
    ask(uid, chat_id, "textop", "🔑 Kirim teksnya untuk dihitung MD5 / SHA1 / SHA256.", "hash")


@act("crypto:aes")
def a_crypto_aes(uid, chat_id, mid):
    ask(uid, chat_id, "textop",
        "🔐 Kirim dengan format:\n"
        "<code>enc KEY teks</code> → encrypt\n"
        "<code>dec KEY base64</code> → decrypt", "aes")


@act("crypto:b64")
def a_crypto_b64(uid, chat_id, mid):
    ask(uid, chat_id, "textop",
        "🔤 Kirim dengan format:\n<code>enc teks</code> → Base64 + Base32\n"
        "<code>dec teks</code> → decode", "b64all")


@act("crypto:jwt")
def a_crypto_jwt(uid, chat_id, mid):
    ask(uid, chat_id, "textop", "🎫 Kirim JWT token-nya (xxx.yyy.zzz).", "jwt")


@act("crypto:url")
def a_crypto_url(uid, chat_id, mid):
    ask(uid, chat_id, "textop", "🔗 Kirim teks/URL-nya.", "url")


def _aes_enc(key, text):
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    from cryptography.hazmat.primitives import padding
    k = hashlib.sha256(key.encode()).digest()
    iv = os.urandom(16)
    padder = padding.PKCS7(128).padder()
    padded = padder.update(text.encode()) + padder.finalize()
    c = Cipher(algorithms.AES(k), modes.CBC(iv)).encryptor()
    ct = c.update(padded) + c.finalize()
    return base64.b64encode(iv + ct).decode()


def _aes_dec(key, token):
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    from cryptography.hazmat.primitives import padding
    raw = base64.b64decode(token)
    iv, ct = raw[:16], raw[16:]
    k = hashlib.sha256(key.encode()).digest()
    d = Cipher(algorithms.AES(k), modes.CBC(iv)).decryptor()
    pt = d.update(ct) + d.finalize()
    un = padding.PKCS7(128).unpadder()
    return (un.update(pt) + un.finalize()).decode("utf-8", "replace")


def _textop_extra(uid, chat_id, mid, text, extra, kb):
    """Handler lanjutan untuk aksi crypto dari kind 'textop'."""
    if extra == "aes":
        parts = text.strip().split(None, 2)
        if len(parts) < 3:
            say(chat_id, "Format: <code>enc KEY teks</code> atau <code>dec KEY base64</code>", kb=kb)
            return True
        mode, key, payload = parts[0].lower(), parts[1], parts[2]
        try:
            if mode == "enc":
                say(chat_id, "🔐 <b>AES encrypt</b>\n<code>%s</code>" % e(_aes_enc(key, payload)), kb=kb)
            else:
                say(chat_id, "🔓 <b>AES decrypt</b>\n<code>%s</code>" % e(_aes_dec(key, payload)), kb=kb)
        except Exception as exc:
            say(chat_id, "❌ AES gagal: %s" % e(str(exc)[:150]), kb=kb)
        return True
    if extra == "b64all":
        parts = text.strip().split(None, 1)
        mode = parts[0].lower() if len(parts) > 1 and parts[0].lower() in ("enc", "dec") else "enc"
        payload = parts[1] if len(parts) > 1 and mode in ("enc", "dec") else text.strip()
        try:
            if mode == "enc":
                say(chat_id, "🔤 <b>Encode</b>\nBase64: <code>%s</code>\nBase32: <code>%s</code>"
                    % (e(base64.b64encode(payload.encode()).decode()),
                       e(base64.b32encode(payload.encode()).decode())), kb=kb)
            else:
                dec = base64.b64decode(payload + "=" * (-len(payload) % 4)).decode("utf-8", "replace")
                say(chat_id, "🔤 <b>Decode</b>\n<code>%s</code>" % e(dec[:2000]), kb=kb)
        except Exception as exc:
            say(chat_id, "❌ Gagal decode: %s" % e(str(exc)[:150]), kb=kb)
        return True
    if extra == "jwt":
        tok = text.strip()
        bits = tok.split(".")
        if len(bits) < 2:
            say(chat_id, "❌ Bukan JWT valid.", kb=kb)
            return True
        out = []
        for label, b in (("Header", bits[0]), ("Payload", bits[1])):
            try:
                raw = base64.urlsafe_b64decode(b + "=" * (-len(b) % 4))
                out.append("<b>%s</b>\n<pre>%s</pre>" % (label, e(raw.decode("utf-8", "replace")[:1500])))
            except Exception:
                out.append("<b>%s</b>: (gagal decode)" % label)
        say(chat_id, "🎫 <b>JWT decode</b>\n\n" + "\n".join(out), kb=kb)
        return True
    if extra == "url":
        try:
            dec = urllib.parse.unquote(text)
            enc = urllib.parse.quote(text, safe="")
            say(chat_id, "🔗 <b>URL</b>\n\nDecode: <code>%s</code>\nEncode: <code>%s</code>"
                % (e(dec[:1200]), e(enc[:1200])), kb=kb)
        except Exception as exc:
            say(chat_id, "❌ Gagal: %s" % e(str(exc)[:120]), kb=kb)
        return True
    return False


# ============================================================= NETWORK ====
NET_PROMPTS = {
    "dns": "🌐 Kirim domain / hostname (contoh: example.com).",
    "whois": "🌐 Kirim domain untuk dicek WHOIS-nya.",
    "ip": "🌐 Kirim IP atau domain (kosongkan? kirim <code>me</code> untuk IP server).",
    "port": "🌐 Kirim <code>host port</code>, contoh <code>example.com 80</code>.",
    "ping": "🌐 Kirim host yang mau di-ping.",
    "trace": "🌐 Kirim host untuk traceroute.",
    "ssl": "🔐 Kirim domain untuk dicek sertifikat SSL-nya.",
}


def _mk_net(kind):
    def fn(uid, chat_id, mid):
        ask(uid, chat_id, "net", NET_PROMPTS[kind], kind)
    return fn


for _k in NET_PROMPTS:
    ACTIONS["net:" + _k] = _mk_net(_k)


@on_input("net")
def i_net(uid, chat_id, mid, text, extra):
    kb = nav_kb("tools:network")
    q = (text or "").strip()
    try:
        if extra == "dns":
            host = q.split()[0]
            try:
                name, aliases, ips = socket.gethostbyname_ex(host)
            except Exception:
                ips = sorted({r[4][0] for r in socket.getaddrinfo(host, None)})
                name = host
            say(chat_id, "🌐 <b>DNS lookup: %s</b>\n\nHost: <code>%s</code>\nIP: %s"
                % (e(host), e(name), ", ".join("<code>%s</code>" % e(i) for i in ips[:15])), kb=kb)
        elif extra == "whois":
            dom = q.split()[0]
            exe = shutil.which("whois")
            out = ""
            if exe:
                _rc, out, _err = _run([exe, dom], timeout=30)
            if not out.strip():
                r = _http_get("https://rdap.org/domain/%s" % urllib.parse.quote(dom))
                j = r.json() if r.status_code == 200 else {}
                lines = ["🌐 <b>WHOIS/RDAP: %s</b>" % e(dom)]
                if j.get("handle"):
                    lines.append("Handle: <code>%s</code>" % e(j["handle"]))
                for ev in j.get("events") or []:
                    lines.append("%s: <code>%s</code>" % (e(ev.get("eventAction")), e(ev.get("eventDate"))))
                for ns in j.get("nameservers") or []:
                    lines.append("NS: <code>%s</code>" % e(ns.get("ldhName")))
                out = "\n".join(lines)
            say(chat_id, out[:3700], kb=kb)
        elif extra == "ip":
            target = q if q and q.lower() != "me" else ""
            if not target:
                from features import internet
                ip = internet.public_ip()
                say(chat_id, "🌐 IP publik server bot: <code>%s</code>" % e(ip), kb=kb)
                return True
            r = _http_get("http://ip-api.com/json/%s" % urllib.parse.quote(target),
                          params={"fields": "status,message,country,regionName,city,isp,org,as,query,timezone,lat,lon"})
            j = r.json() or {}
            if j.get("status") != "success":
                say(chat_id, "❌ IP info gagal: %s" % e(j.get("message") or "tidak ditemukan"), kb=kb)
                return True
            say(chat_id, (
                "🌐 <b>IP info: %s</b>\n\n"
                "Negara: %s\nRegion: %s\nKota: %s\nISP: %s\nOrg: %s\nAS: %s\nZona: %s\nKoordinat: %s, %s"
            ) % (e(j.get("query")), e(j.get("country")), e(j.get("regionName")), e(j.get("city")),
                 e(j.get("isp")), e(j.get("org")), e(j.get("as")), e(j.get("timezone")),
                 e(j.get("lat")), e(j.get("lon"))), kb=kb)
        elif extra == "port":
            parts = q.split()
            if len(parts) < 2 or not parts[1].isdigit():
                say(chat_id, "Format: <code>host port</code>", kb=kb)
                return True
            host, port = parts[0], int(parts[1])
            t0 = time.time()
            try:
                s = socket.create_connection((host, port), timeout=6)
                s.close()
                say(chat_id, "✅ <b>Port terbuka</b>: <code>%s:%d</code> (%.0f ms)"
                    % (e(host), port, (time.time() - t0) * 1000), kb=kb)
            except Exception as exc:
                say(chat_id, "❌ <b>Port tertutup / gagal</b>: <code>%s:%d</code>\n%s"
                    % (e(host), port, e(str(exc)[:120])), kb=kb)
        elif extra == "ping":
            host = q.split()[0]
            exe = shutil.which("ping")
            if exe:
                _rc, out, _err = _run([exe, "-c", "4", host], timeout=25)
                say(chat_id, "📡 <b>Ping %s</b>\n<pre>%s</pre>" % (e(host), e((out or "-")[:2500])), kb=kb)
            else:
                ok, ms = False, 0
                t0 = time.time()
                try:
                    s = socket.create_connection((host, 80), timeout=5)
                    s.close()
                    ok, ms = True, (time.time() - t0) * 1000
                except Exception:
                    pass
                if ok:
                    say(chat_id, "✅ %s reachable (TCP 80, %.0f ms)" % (e(host), ms), kb=kb)
                else:
                    say(chat_id, "❌ %s tidak reachable" % e(host), kb=kb)
        elif extra == "trace":
            host = q.split()[0]
            exe = shutil.which("traceroute")
            if not exe:
                say(chat_id, "❌ traceroute tidak tersedia di server ini.", kb=kb)
                return True
            _rc, out, _err = _run([exe, "-m", "15", "-w", "2", host], timeout=60)
            say(chat_id, "🧭 <b>Traceroute %s</b>\n<pre>%s</pre>" % (e(host), e((out or "-")[:3000])), kb=kb)
        elif extra == "ssl":
            host = q.split()[0]
            ctx = ssl.create_default_context()
            with socket.create_connection((host, 443), timeout=8) as sock:
                with ctx.wrap_socket(sock, server_hostname=host) as ss:
                    cert = ss.getpeercert()
            not_after = cert.get("notAfter", "")
            issuer = dict(x[0] for x in cert.get("issuer", ())).get("organizationName", "-")
            days = ""
            try:
                from email.utils import parsedate_to_datetime
                exp = parsedate_to_datetime(not_after)
                days = " (%d hari lagi)" % ((exp - __import__("datetime").datetime.now(exp.tzinfo)).days)
            except Exception:
                pass
            say(chat_id, "🔐 <b>SSL: %s</b>\n\nSubject: %s\nIssuer: %s\nBerlaku sampai: <code>%s</code>%s"
                % (e(host), e(cert.get("subjectAltName", [("", "-")])[0][1] if cert.get("subjectAltName") else host),
                   e(issuer), e(not_after), e(days)), kb=kb)
    except Exception as exc:
        say(chat_id, "❌ Gagal: %s" % e(str(exc)[:150]), kb=kb)
    return True


# ================================================================ GAME ====
GAME_PROMPTS = {
    "ml": "🎮 <b>Mobile Legends</b>\nKirim <code>id zone</code>, contoh: <code>123456789 1234</code>",
    "ff": "🎮 <b>Free Fire</b>\nKirim User ID.",
    "bs": "🎮 <b>Blood Strike</b>\nKirim User ID.",
}


def _mk_game(kind):
    def fn(uid, chat_id, mid):
        ask(uid, chat_id, "game", GAME_PROMPTS[kind], kind)
    return fn


for _k in GAME_PROMPTS:
    ACTIONS["game:" + _k] = _mk_game(_k)


@on_input("game")
def i_game(uid, chat_id, mid, text, extra):
    kb = nav_kb("tools:game")
    parts = (text or "").split()
    if not parts:
        say(chat_id, "Masukkan ID-nya.", kb=kb)
        return True
    try:
        if extra == "ml":
            if len(parts) < 2 or not parts[0].isdigit() or not parts[1].isdigit():
                say(chat_id, "Format: <code>id zone</code>, contoh <code>123456789 1234</code>.", kb=kb)
                return True
            r = _http_get("https://api.isan.eu.org/nickname/ml",
                          params={"id": parts[0], "zone": parts[1]})
        else:
            if not parts[0].isdigit():
                say(chat_id, "User ID harus angka.", kb=kb)
                return True
            r = _http_get("https://api.isan.eu.org/nickname/%s" % extra, params={"id": parts[0]})
        try:
            j = r.json()
        except Exception:
            say(chat_id, "❌ API game sedang tidak merespons, coba lagi nanti.", kb=kb)
            return True
        if not j.get("success"):
            say(chat_id, "❌ Data tidak ditemukan: %s" % e(j.get("message") or "tidak ada"), kb=kb)
            return True
        lines = ["🎮 <b>Informasi Game</b>"]
        for k in ("game", "id", "nickname", "username", "name", "server", "zone", "region"):
            if j.get(k):
                lines.append("%s: <b>%s</b>" % (e(k.capitalize()), e(j[k])))
        say(chat_id, "\n".join(lines), kb=kb)
    except Exception as exc:
        say(chat_id, "❌ Gagal cek: %s" % e(str(exc)[:150]), kb=kb)
    return True


# ================================================================= DEV ====
@act("dev:uuid")
def a_dev_uuid(uid, chat_id, mid):
    say(chat_id, "🆔 <b>UUID v4</b>\n<code>%s</code>" % uuid.uuid4(), kb=nav_kb("tools:dev"))


DEV_PROMPTS = {
    "json": ("🧩 Kirim JSON untuk diformat / divalidasi.", "json"),
    "yaml": ("🧩 Kirim YAML atau JSON untuk dicek / dikonversi ke JSON.", "dev_yaml"),
    "xml": ("🧩 Kirim XML untuk diformat.", "dev_xml"),
    "sql": ("🧩 Kirim query SQL untuk dirapikan.", "dev_sql"),
    "regex": ("🧪 Kirim <code>pattern :: teks</code>.", "regex"),
    "ts": ("🕒 Kirim Unix timestamp (detik) atau tanggal <code>2026-01-31 20:00</code>.", "dev_ts"),
}


def _mk_dev(kind):
    def fn(uid, chat_id, mid):
        prompt, ex = DEV_PROMPTS[kind]
        ask(uid, chat_id, "textop", prompt, ex)
    return fn


for _k in DEV_PROMPTS:
    ACTIONS["dev:" + _k] = _mk_dev(_k)


@on_input("textop")
def i_textop_dev(uid, chat_id, mid, text, extra):
    """Tangkap aksi 'textop' yang bukan milik TEXT/CRYPTO standar."""
    kb = nav_kb("tools:dev")
    if extra == "dev_yaml":
        try:
            import yaml
            obj = yaml.safe_load(text)
            say(chat_id, "✅ YAML valid\n<pre>%s</pre>" % e(json.dumps(obj, indent=2, ensure_ascii=False)[:3400]), kb=kb)
        except Exception as exc:
            say(chat_id, "❌ YAML tidak valid: %s" % e(str(exc)[:200]), kb=kb)
        return True
    if extra == "dev_xml":
        try:
            import xml.dom.minidom as md
            dom = md.parseString(text.encode("utf-8", "ignore"))
            pretty = dom.toprettyxml(indent="  ")
            pretty = re.sub(r"\n\s*\n", "\n", pretty)
            say(chat_id, "✅ XML valid\n<pre>%s</pre>" % e(pretty[:3400]), kb=kb)
        except Exception as exc:
            say(chat_id, "❌ XML tidak valid: %s" % e(str(exc)[:200]), kb=kb)
        return True
    if extra == "dev_sql":
        kws = ("SELECT", "FROM", "WHERE", "AND", "OR", "JOIN", "LEFT JOIN", "INNER JOIN",
               "ON", "GROUP BY", "ORDER BY", "HAVING", "LIMIT", "INSERT INTO", "VALUES",
               "UPDATE", "SET", "DELETE FROM")
        q = text
        for kw in sorted(kws, key=len, reverse=True):
            q = re.sub(r"\b%s\b" % kw.replace(" ", r"\s+"), kw, q, flags=re.I)
        q = re.sub(r"\s*(GROUP BY|ORDER BY|HAVING|LIMIT)\b", r"\n\1", q)
        q = re.sub(r"\b(SELECT|FROM|WHERE|JOIN|LEFT JOIN|INNER JOIN|ON|INSERT INTO|VALUES|UPDATE|SET|DELETE FROM)\b",
                   r"\n\1", q)
        say(chat_id, "🗄 <b>SQL format</b>\n<pre>%s</pre>" % e(q.strip()[:3400]), kb=kb)
        return True
    if extra == "dev_ts":
        from datetime import datetime, timezone, timedelta
        import datetime as _dt
        wib = timezone(timedelta(hours=7))
        t = (text or "").strip()
        try:
            if t.lstrip("-").isdigit():
                ts = int(t)
                d_utc = datetime.fromtimestamp(ts, timezone.utc)
                d_wib = d_utc.astimezone(wib)
                say(chat_id, "🕒 <b>Timestamp</b>\nUnix: <code>%d</code>\nUTC+7 (WIB): <b>%s</b>\nUTC: <b>%s</b>"
                    % (ts, d_wib.strftime("%Y-%m-%d %H:%M:%S"),
                       d_utc.strftime("%Y-%m-%d %H:%M:%S")), kb=kb)
            else:
                d = _dt.datetime.strptime(t, "%Y-%m-%d %H:%M").replace(tzinfo=wib)
                say(chat_id, "🕒 <b>Timestamp</b>\nTanggal (WIB): <b>%s</b>\nUnix: <code>%d</code>"
                    % (d.strftime("%Y-%m-%d %H:%M:%S"), int(d.timestamp())), kb=kb)
        except Exception as exc:
            say(chat_id, "❌ Format salah: %s" % e(str(exc)[:150]), kb=kb)
        return True
    return False


@on_input("textop")
def i_textop_all(uid, chat_id, mid, text, extra):
    """Gabungkan semua aksi textop (dev + crypto + text)."""
    if extra in ("dev_yaml", "dev_xml", "dev_sql", "dev_ts"):
        return i_textop_dev(uid, chat_id, mid, text, extra)
    if extra in ("aes", "b64all", "jwt", "url"):
        ok = _textop_extra(uid, chat_id, mid, text, extra, nav_kb("tools:crypto"))
        if ok:
            return True
    return i_textop(uid, chat_id, mid, text, extra)


# ============================================================ DISPATCH ====
def handle_text_input(uid, chat_id, mid, text):
    st = v6state.peek(uid)
    if not st:
        return False
    fn = INPUTS.get(st["kind"])
    if not fn:
        return False
    v6state.pop_state(uid)
    try:
        res = fn(uid, chat_id, mid, text, st.get("extra"))
        return True if res is None else res
    except Exception as exc:
        say(chat_id, "❌ Gagal proses: %s" % e(str(exc)[:150]), kb=back_kb())
        return True


def handle_document(uid, chat_id, mid, doc):
    st = v6state.pop_state(uid)
    if not st:
        return False
    fn = DOCS.get(st["kind"])
    if not fn:
        return False
    try:
        return fn(uid, chat_id, mid, doc, st.get("extra"))
    except Exception as exc:
        say(chat_id, "❌ Gagal proses file: %s" % e(str(exc)[:150]), kb=back_kb())
        return True


def handle_video(uid, chat_id, mid, video):
    st = v6state.pop_state(uid)
    if not st:
        return False
    fn = DOCS.get(st["kind"])
    if not fn:
        return False
    doc = {
        "file_id": video.get("file_id"),
        "file_name": video.get("file_name") or "video.mp4",
        "file_size": video.get("file_size") or 0,
    }
    try:
        return fn(uid, chat_id, mid, doc, st.get("extra"))
    except Exception as exc:
        say(chat_id, "❌ Gagal proses video: %s" % e(str(exc)[:150]), kb=back_kb())
        return True


def handle_photo(uid, chat_id, mid, photos):
    st = v6state.pop_state(uid)
    if not st:
        return False
    fn = PHOTOS.get(st["kind"])
    if not fn:
        return False
    try:
        best = photos[-1]["file_id"]
        path, err = tg.fetch_file(best, 20)
        if not path:
            say(chat_id, "❌ %s" % e(err or "Gagal mengunduh foto."), kb=back_kb())
            return True
        return fn(uid, chat_id, mid, path, st.get("extra"))
    except Exception as exc:
        say(chat_id, "❌ Gagal proses foto: %s" % e(str(exc)[:150]), kb=back_kb())
        return True


def run_action(uid, chat_id, mid, action, prefill=""):
    if action == "feedback" and prefill:
        return _feedback_submit(uid, chat_id, prefill)
    fn = ACTIONS.get(action)
    if not fn:
        say(chat_id, "⚠️ Fitur ini belum tersedia.", kb=back_kb())
        return True
    try:
        return fn(uid, chat_id, mid) or True
    except Exception as exc:
        say(chat_id, "❌ Gagal: %s" % e(str(exc)[:150]), kb=back_kb())
        return True


def _feedback_submit(uid, chat_id, text):
    """Diisi oleh menu_toolz2 (avoid circular import)."""
    from features import menu_toolz2
    return menu_toolz2.feedback_submit(uid, chat_id, text)


def pick_group(uid, chat_id, mid, val):
    from features import group_v6
    from features import menu_v6
    try:
        gid = int(val)
    except Exception:
        say(chat_id, "Grup tidak valid.", kb=back_kb())
        return True
    store_set("u:%s:group" % uid, gid)
    group_v6.get_group(gid)
    menu_v6.render(uid, chat_id, mid, "group")
    return True


# Muat modul bagian kedua (bypass, group, user, settings, help, admin).
from features import menu_toolz2  # noqa: E402,F401
