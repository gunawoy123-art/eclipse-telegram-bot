# -*- coding: utf-8 -*-
"""Alat bantu: password, QR, shortlink, kalkulator, konversi teks, pencarian, analisis file."""
import os
import re
import ast
import math
import time
import base64
import string
import random
import urllib.parse

import requests

TMP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tmp")
os.makedirs(TMP, exist_ok=True)

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36")


# ------------------------------------------------------------- password -----
def password(length=16, mode="campur"):
    if mode == "angka":
        pool = string.digits
    elif mode == "huruf":
        pool = string.ascii_letters
    elif mode == "mudah":
        pool = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKMNPQRSTUVWXYZ23456789"
    else:
        pool = string.ascii_letters + string.digits + "!@#$%^&*()-_=+[]{}?."
    length = max(4, min(64, int(length)))
    return "".join(random.SystemRandom().choice(pool) for _ in range(length))


def password_strength(pw):
    score = 0
    if len(pw) >= 8:
        score += 1
    if len(pw) >= 12:
        score += 1
    if re.search(r"[a-z]", pw):
        score += 1
    if re.search(r"[A-Z]", pw):
        score += 1
    if re.search(r"\d", pw):
        score += 1
    if re.search(r"[^A-Za-z0-9]", pw):
        score += 1
    label = {0: "sangat lemah", 1: "lemah", 2: "lemah", 3: "sedang",
             4: "kuat", 5: "sangat kuat", 6: "super kuat"}.get(score, "kuat")
    return label, score


# ------------------------------------------------------------------ QR ------
def qr(text, box=10):
    import qrcode
    q = qrcode.QRCode(version=None, box_size=box, border=3,
                      error_correction=qrcode.constants.ERROR_CORRECT_M)
    q.add_data(text[:1200])
    q.make(fit=True)
    img = q.make_image(fill_color="black", back_color="white")
    path = os.path.join(TMP, "qr_%d.png" % int(time.time() * 1000))
    img.save(path)
    return path


# ------------------------------------------------------------ shortlink -----
def shorten(url):
    """Coba beberapa layanan gratis, return (short, layanan) atau (None, error)."""
    u = url.strip()
    if not u.startswith("http"):
        u = "https://" + u
    services = [
        ("is.gd", "https://is.gd/create.php", {"format": "simple", "url": u}),
        ("v.gd", "https://v.gd/create.php", {"format": "simple", "url": u}),
        ("tinyurl", "https://tinyurl.com/api-create.php", {"url": u}),
    ]
    errs = []
    for name, api, params in services:
        try:
            r = requests.get(api, params=params, timeout=15, headers={"User-Agent": UA})
            t = (r.text or "").strip()
            if r.status_code == 200 and t.startswith("http") and len(t) < 200:
                return t, name
            errs.append("%s: %s" % (name, t[:60]))
        except Exception as e:
            errs.append("%s: %s" % (name, str(e)[:50]))
    return None, "; ".join(errs)[:160]


# ----------------------------------------------------------- kalkulator -----
_ALLOWED = {k: v for k, v in vars(math).items() if not k.startswith("_")}
_ALLOWED.update({"abs": abs, "round": round, "min": min, "max": max, "sum": sum,
                 "int": int, "float": float, "pow": pow})


def calc(expr):
    """Evaluasi ekspresi matematika dengan aman (tanpa eval bebas)."""
    e = (expr or "").strip().replace("×", "*").replace("÷", "/").replace("^", "**")
    e = e.replace(",", ".") if re.match(r"^[\d\s.,+\-*/()%^]+$", e) else e
    if len(e) > 200:
        return None, "ekspresi kepanjangan"
    try:
        tree = ast.parse(e, mode="eval")
    except Exception:
        return None, "format tidak valid"

    def ev(node):
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.BinOp):
            a, b = ev(node.left), ev(node.right)
            op = node.op
            if isinstance(op, ast.Add):
                return a + b
            if isinstance(op, ast.Sub):
                return a - b
            if isinstance(op, ast.Mult):
                return a * b
            if isinstance(op, ast.Div):
                return a / b
            if isinstance(op, ast.FloorDiv):
                return a // b
            if isinstance(op, ast.Mod):
                return a % b
            if isinstance(op, ast.Pow):
                if abs(b) > 200:
                    raise ValueError("pangkat kebesaran")
                return a ** b
            raise ValueError("operator tidak didukung")
        if isinstance(node, ast.UnaryOp):
            v = ev(node.operand)
            if isinstance(node.op, ast.USub):
                return -v
            if isinstance(node.op, ast.UAdd):
                return v
            raise ValueError("operator tidak didukung")
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            fn = _ALLOWED.get(node.func.id)
            if not fn or not callable(fn):
                raise ValueError("fungsi tidak dikenal")
            return fn(*[ev(a) for a in node.args])
        if isinstance(node, ast.Name) and node.id in ("pi", "e", "tau"):
            return _ALLOWED[node.id]
        raise ValueError("bagian tidak didukung")

    try:
        v = ev(tree)
    except ZeroDivisionError:
        return None, "tidak bisa dibagi nol"
    except Exception as ex:
        return None, str(ex)[:80]
    if isinstance(v, float):
        if v != v or v in (float("inf"), float("-inf")):
            return None, "hasil tidak valid"
        if abs(v) < 1e15 and v == int(v):
            v = int(v)
        else:
            v = round(v, 10)
    return v, None


# --------------------------------------------------------- konversi teks ----
def text_op(text, op):
    t = text
    if op == "upper":
        return t.upper(), "HURUF BESAR"
    if op == "lower":
        return t.lower(), "huruf kecil"
    if op == "title":
        return t.title(), "Huruf Kapital Tiap Kata"
    if op == "reverse":
        return t[::-1], "dibalik"
    if op == "b64e":
        return base64.b64encode(t.encode()).decode(), "Base64 encode"
    if op == "b64d":
        try:
            return base64.b64decode(t + "=" * (-len(t) % 4)).decode("utf-8", "replace"), "Base64 decode"
        except Exception as e:
            return None, "bukan Base64 valid (%s)" % str(e)[:50]
    if op == "hexe":
        return t.encode().hex(), "Hex encode"
    if op == "hexd":
        try:
            return bytes.fromhex(re.sub(r"[^0-9a-fA-F]", "", t)).decode("utf-8", "replace"), "Hex decode"
        except Exception as e:
            return None, "bukan Hex valid (%s)" % str(e)[:50]
    if op == "urle":
        return urllib.parse.quote(t, safe=""), "URL encode"
    if op == "urld":
        return urllib.parse.unquote(t), "URL decode"
    if op == "bine":
        return " ".join(format(ord(c), "08b") for c in t), "Biner"
    if op == "bind":
        try:
            bits = re.sub(r"[^01]", "", t)
            return "".join(chr(int(bits[i:i + 8], 2)) for i in range(0, len(bits) - 7, 8)), "Biner → teks"
        except Exception:
            return None, "bukan biner valid"
    if op == "count":
        words = len(re.findall(r"\S+", t))
        return ("Karakter: %d\nTanpa spasi: %d\nKata: %d\nBaris: %d"
                % (len(t), len(re.sub(r"\s", "", t)), words, t.count("\n") + 1)), "Statistik teks"
    return None, "operasi tidak dikenal: %s" % op


# ----------------------------------------------------------- pencarian ------
def _bing(q):
    r = requests.get("https://www.bing.com/search", params={"q": q, "count": 10, "setlang": "id"},
                     headers={"User-Agent": UA, "Accept-Language": "id-ID,id;q=0.9,en;q=0.8"},
                     timeout=15)
    out = []
    for m in re.finditer(r'<li class="b_algo".*?</li>', r.text or "", re.S):
        block = m.group(0)
        t = re.search(r"<h2[^>]*>\s*<a[^>]*href=\"([^\"]+)\"[^>]*>(.*?)</a>", block, re.S)
        if not t:
            continue
        link, title = t.group(1), re.sub(r"<[^>]+>", "", t.group(2))
        sn = re.search(r'<p[^>]*>(.*?)</p>', block, re.S)
        snippet = re.sub(r"<[^>]+>", "", sn.group(1)) if sn else ""
        out.append({"title": title.strip(), "link": link, "snippet": snippet.strip()})
    return out


def _wikipedia(q):
    out = []
    for lang in ("id", "en"):
        try:
            r = requests.get("https://%s.wikipedia.org/w/api.php" % lang,
                             params={"action": "query", "list": "search", "srsearch": q,
                                     "format": "json", "srlimit": 4},
                             headers={"User-Agent": UA}, timeout=15)
            data = r.json()
            for it in (data.get("query", {}) or {}).get("search", []) or []:
                out.append({
                    "title": it["title"],
                    "link": "https://%s.wikipedia.org/wiki/%s" % (
                        lang, urllib.parse.quote(it["title"].replace(" ", "_"))),
                    "snippet": re.sub(r"<[^>]+>", "", it.get("snippet", ""))[:220],
                })
        except Exception:
            pass
    return out


def _google_cse(q, key, cx):
    r = requests.get("https://www.googleapis.com/customsearch/v1",
                     params={"q": q, "key": key, "cx": cx, "num": 8}, timeout=20)
    j = r.json()
    out = []
    for it in j.get("items", []) or []:
        out.append({"title": it.get("title", ""), "link": it.get("link", ""),
                    "snippet": it.get("snippet", "")})
    return out


def search(q, google_key="", google_cx=""):
    """Cari info. Prioritas: Google CSE (kalau ada key) → Bing → Wikipedia."""
    q = (q or "").strip()[:300]
    if not q:
        return [], "kata kunci kosong"
    errors = []
    if google_key and google_cx:
        try:
            res = _google_cse(q, google_key, google_cx)
            if res:
                return res, "Google (Custom Search)"
            errors.append("google: kosong")
        except Exception as e:
            errors.append("google: %s" % str(e)[:60])
    try:
        res = _bing(q)
        if res:
            return res[:8], "Bing"
        errors.append("bing: kosong")
    except Exception as e:
        errors.append("bing: %s" % str(e)[:60])
    try:
        res = _wikipedia(q)
        if res:
            return res[:6], "Wikipedia"
        errors.append("wiki: kosong")
    except Exception as e:
        errors.append("wiki: %s" % str(e)[:60])
    return [], "; ".join(errors)[:200]


# -------------------------------------------------------- analisis file -----
def extract_text(path, name=""):
    """Ambil teks dari txt/md/csv/pdf/docx. Return (teks, jenis)."""
    ext = os.path.splitext(name or path)[1].lower()
    if ext == ".pdf":
        try:
            from pypdf import PdfReader
            rd = PdfReader(path)
            pages = []
            for i, pg in enumerate(rd.pages[:40]):
                pages.append("--- halaman %d ---\n%s" % (i + 1, pg.extract_text() or ""))
            return "\n".join(pages), "PDF (%d halaman)" % len(rd.pages)
        except Exception as e:
            return "", "PDF error: %s" % str(e)[:80]
    if ext in (".docx", ".doc"):
        try:
            import docx
            d = docx.Document(path)
            txt = "\n".join(p.text for p in d.paragraphs)
            for tb in d.tables:
                for row in tb.rows:
                    txt += "\n" + " | ".join(c.text for c in row.cells)
            return txt, "DOCX"
        except Exception as e:
            return "", "DOCX error: %s" % str(e)[:80]
    # teks biasa
    raw = open(path, "rb").read()
    for enc in ("utf-8", "utf-16", "latin-1"):
        try:
            return raw.decode(enc), "teks (%s)" % enc
        except Exception:
            continue
    return raw.decode("utf-8", "replace"), "teks"


def file_report(path, name):
    txt, kind = extract_text(path, name)
    size = os.path.getsize(path)
    lines = txt.count("\n") + 1 if txt else 0
    words = len(re.findall(r"\S+", txt)) if txt else 0
    body = txt.strip()
    head = body[:2500]
    tail = body[-600:] if len(body) > 3100 else ""
    report = {
        "name": name, "kind": kind, "size": size, "lines": lines,
        "words": words, "chars": len(txt or ""),
        "head": head, "tail": tail, "empty": not bool(body),
    }
    return report


def summarize_local(txt, max_sent=6):
    """Ringkasan sederhana tanpa AI: ambil kalimat skor tertinggi."""
    sents = re.split(r"(?<=[.!?])\s+|\n{2,}", txt or "")
    sents = [s.strip() for s in sents if len(s.strip()) > 40]
    if not sents:
        return (txt or "")[:600]
    freq = {}
    for w in re.findall(r"\w{4,}", (txt or "").lower()):
        freq[w] = freq.get(w, 0) + 1
    def score(s):
        ws = re.findall(r"\w{4,}", s.lower())
        return sum(freq.get(w, 0) for w in ws) / (len(ws) ** 0.6 + 1)
    top = sorted(sents, key=score, reverse=True)[:max_sent]
    order = [s for s in sents if s in top]
    return " ".join(order)[:1500]


def cleanup(older_than=3600):
    """Hapus file sementara yang sudah lama."""
    try:
        now = time.time()
        for f in os.listdir(TMP):
            p = os.path.join(TMP, f)
            if os.path.isfile(p) and now - os.path.getmtime(p) > older_than:
                os.remove(p)
    except Exception:
        pass
