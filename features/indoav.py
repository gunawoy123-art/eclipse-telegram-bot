#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
features/indoav.py — pembuka link IndoAV (indoav.com)

Situs ini tidak menyajikan HLS publik. Player-nya minta URL stream lewat
POST /video/load/<token>/ dengan payload terenkripsi:
    btoa(plain) -> balik urutan -> RC4(key) -> btoa -> balik urutan
Respons server memakai pola sama. yt-dlp tidak punya extractor untuk situs
ini, jadi URL-nya dibuka di sini dulu, lalu URL .mp4/.m3u8 hasilnya
diserahkan ke yt-dlp (supaya menu resolusi + remux MP4 tetap jalan).
"""

import base64
import json
import random
import re
import string
from datetime import datetime, timedelta, timezone

import requests

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/125.0 Safari/537.36")

WIB = timezone(timedelta(hours=7))
BASE = "https://www.indoav.com"

# kunci obfuscation milik player indoav (statis, dari file.DSYZpBu-.js)
_OBF = ("rqpSaEddZ156f342cjwOD8vc4/SYtI0ILIo5UUj45apkqA06FzRKvr92GErrdKGZozM"
        "V1L52EueOl7B7yO1efjk8uBhSzLOf")

_B64A = string.ascii_uppercase + string.ascii_lowercase + string.digits + "+/"
_RND = string.ascii_letters + string.digits

_URL_RE = re.compile(
    r"https?://(?:www\.)?indoav\.com/(?:video/(?:embed/)?|e/|d/)([A-Za-z0-9._-]+)",
    re.I)


class _Undef(object):
    __slots__ = ()

    def __repr__(self):
        return "undefined"


_UNDEF = _Undef()
_SECRET = None


# ------------------------------------------------------------------ kripto --
def _rc4(data, key):
    """RC4 yang meniru persis JS player (termasuk perilaku key kosong)."""
    S = list(range(256))
    nan = _UNDEF

    def get(i):
        return nan if i is None else S[i]

    def put(i, v):
        nonlocal nan
        if i is None:
            nan = v
        else:
            S[i] = v

    klen = len(key)
    r = 0
    for l in range(256):
        kc = ord(key[l % klen]) if klen else None
        r = None if (r is None or kc is None) else (r + S[l] + kc) % 256
        n = S[l]
        put(l, get(r))
        put(r, n)

    l = 0
    r = 0
    out = bytearray()
    for b in data:
        l = (l + 1) % 256
        ol = S[l]
        r = None if (r is None or ol is _UNDEF) else (r + ol) % 256
        n = ol
        put(l, get(r))
        put(r, n)
        x = S[l]
        y = get(r)
        idx = None if (x is _UNDEF or y is _UNDEF) else (x + y) % 256
        k = get(idx)
        out.append(b ^ (0 if k is _UNDEF else k))
    return bytes(out)


def _b64e(data):
    return base64.b64encode(data).decode("ascii")


def _b64d(text):
    """atob yang toleran: buang karakter di luar alfabet base64."""
    clean = "".join(c for c in text if c in _B64A)
    pad = (-len(clean)) % 4
    if pad:
        clean += "=" * pad
    return base64.b64decode(clean)


def _secret():
    global _SECRET
    if _SECRET is None:
        _SECRET = _b64d(_rc4(_b64d(_OBF), "")).decode("latin-1")
    return _SECRET


def _encrypt(plain):
    step = _b64e(plain.encode("utf-8"))[::-1]
    return _b64e(_rc4(step.encode("latin-1"), _secret()))[::-1]


def _decrypt(raw):
    step = raw.decode("latin-1")[::-1]
    return _rc4(_b64d(step), _secret()).decode("utf-8", "replace")


# ------------------------------------------------------------------ publik --
def is_indoav(url):
    return bool(_URL_RE.search(url or ""))


def resolve(url, timeout=25):
    """Kembalikan {'url','headers','title','duration','thumb'} atau raise."""
    m = _URL_RE.search(url or "")
    if not m:
        raise RuntimeError("bukan link IndoAV")
    slug = m.group(1)
    page = "%s/video/%s" % (BASE, slug)
    embed = "%s/video/embed/%s" % (BASE, slug)

    sess = requests.Session()
    sess.headers.update({
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
        "Accept-Language": "id,en;q=0.9",
    })

    html = ""
    try:
        r = sess.get(page, timeout=timeout)
        if r.status_code == 200:
            html = r.text
    except Exception:
        html = ""

    title = ""
    mt = (re.search(r'<meta[^>]+property="og:title"[^>]+content="([^"]*)"', html)
          or re.search(r"<title>(.*?)</title>", html, re.S))
    if mt:
        title = re.sub(r"\s+", " ", mt.group(1)).strip()
    title = re.sub(r"\s*\|\s*Indo AV\s*$", "", title) or slug.replace("-", " ")

    dur = 0
    md = re.search(r'video:duration"\s+content="(\d+)"', html)
    if md:
        dur = int(md.group(1))

    thumb = ""
    mi = re.search(r'<meta[^>]+property="og:image"[^>]+content="([^"]*)"', html)
    if mi:
        thumb = mi.group(1)

    last = ""
    for _ in range(3):
        now = datetime.now(tz=WIB)
        stamp = ":.e:%d/%d/%d@%d:%d:%d" % (
            now.day, now.month, now.year, now.hour, now.minute, now.second)
        plain = ("".join(random.choice(_RND) for _ in range(10))
                 + ":.a:" + slug[::-1] + stamp + ":.s:undefined")
        token = _encrypt(plain)

        try:
            r = sess.post(
                "%s/video/load/%s/" % (BASE, token),
                data={"video": token},
                headers={
                    "Content-Type": "application/x-www-form-urlencoded",
                    "X-REQUESTED-WITH": "official-app",
                    "Referer": embed,
                    "Origin": BASE,
                },
                timeout=timeout,
            )
        except Exception as e:
            last = str(e)[:120]
            continue

        if r.status_code != 200:
            last = "HTTP %s" % r.status_code
            continue

        txt = _decrypt(r.content or b"").strip()
        link = ""
        if txt.startswith("{"):
            try:
                j = json.loads(txt)
                u = j.get("u") or j.get("url") or j.get("d") or j.get("src")
                if isinstance(u, list):
                    u = u[0] if u else ""
                link = str(u or "")
            except Exception:
                link = ""
        if not link:
            mm = re.search(r'https?://[^\s"\'\\<>]+', txt)
            if mm:
                link = mm.group(0)
        link = link.replace("\\/", "/").strip()

        if link.startswith("http"):
            return {
                "url": link,
                "headers": {"Referer": embed, "Origin": BASE},
                "title": title,
                "duration": dur,
                "thumb": thumb,
            }
        last = (txt[:120] or "respons kosong")

    raise RuntimeError("gagal ambil link stream IndoAV (%s)" % (last or "?"))