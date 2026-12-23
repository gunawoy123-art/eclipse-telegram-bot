"""
ai.py — shim ke deepseek + utilitas gambar, vision, hapus background.
"""
import os
import base64
import random
import tempfile
import urllib.parse
import requests

from features import deepseek as ds

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/125.0 Safari/537.36")

CSE_KEY = (os.environ.get("CSE_KEY") or os.environ.get("GOOGLE_CSE_KEY") or "").strip()
CSE_CX = (os.environ.get("CSE_CX") or os.environ.get("GOOGLE_CSE_CX") or "").strip()
REMOVEBG_KEY = (os.environ.get("REMOVEBG_KEY") or "").strip()

IMAGE_BASE = (os.environ.get("IMAGE_URL") or "https://image.pollinations.ai/prompt").strip()


def ready() -> bool:
    return ds.ready()


def ask(text: str, history=None, uid=None, model=None) -> str:
    return ds.ask(text, history=history, uid=uid, model=model)


def chat(messages, model="deepseek-chat", **kw):
    return ds.chat(messages, model=model, **kw)


def handle(uid, chat_id, mid, text) -> bool:
    if not ds.ready():
        return False
    try:
        from features.tgapi import tg
        hist = []
        try:
            from features import agent as _agent
            turns = _agent.recall(uid, 8)
            hist = [{"role": "user" if t.get("r") == "u" else "assistant",
                     "content": t.get("t", "")} for t in turns]
        except Exception:
            pass
        ans = ds.ask(text, history=hist, uid=uid)
        if not ans:
            return False
        tg.send(chat_id, ans, reply_to=mid)
        try:
            from features import agent as _agent
            _agent.remember(uid, "u", text)
            _agent.remember(uid, "b", ans[:300])
        except Exception:
            pass
        return True
    except Exception:
        return False


def reply(text: str, uid=None) -> str:
    return ds.ask(text, uid=uid)


# ---------------------------------------------------------------- tugas -----
def _simple(inst, text):
    out = ds.ask(inst + "\n\n" + text)
    if not out or out.startswith(("⚠️", "❌")):
        return None, out or "kosong"
    return out, None


def translate(text, chat_id=None, **kw):
    return _simple("Terjemahkan. Ikuti bahasa target di teks; kalau tidak ada, ke Indonesia. Kirim hasilnya saja.", text)


def summarize(text, chat_id=None, **kw):
    return _simple("Ringkas. Angka, nama, dan istilah dipertahankan persis.", text)


def article(text, chat_id=None, **kw):
    return _simple("Tulis artikel lengkap soal ini.", text)


def brainstorm(text, chat_id=None, **kw):
    return _simple("Kasih daftar ide, minimal 15, urut dari paling praktis.", text)


def solve(text, chat_id=None, **kw):
    return _simple("Pecah soal ini jadi langkah, lalu selesaikan sampai hasil akhir.", text)


# --------------------------------------------------------------- gambar -----
GAYA = {
    "imagine": "foto sinematik, detail tinggi, pencahayaan natural, komposisi rapi",
    "logo": "logo vektor minimalis, latar polos, satu simbol kuat",
    "anime": "gaya anime modern, garis tegas, warna cerah",
    "poster": "poster desain grafis, komposisi tegas, ruang teks kosong",
    "thumbnail": "thumbnail video, kontras tinggi, subjek dominan, ruang teks",
}


def build_prompt(kind, prompt):
    g = GAYA.get(kind, "")
    return ("%s, %s" % (prompt.strip(), g)).strip(", ")


def image(prompt, width=1024, height=1024):
    q = urllib.parse.quote((prompt or "")[:800], safe="")
    if not q:
        return None, "prompt kosong"
    seed = random.randint(1, 999999)
    url = "%s/%s?width=%d&height=%d&nologo=true&seed=%d" % (IMAGE_BASE, q, width, height, seed)
    try:
        r = requests.get(url, timeout=150, headers={"User-Agent": UA})
    except Exception as e:
        return None, str(e)[:150]
    if r.status_code != 200 or not r.content:
        return None, "HTTP %s" % r.status_code
    p = os.path.join(tempfile.gettempdir(), "eclipse-%d.jpg" % seed)
    try:
        with open(p, "wb") as f:
            f.write(r.content)
    except Exception as e:
        return None, str(e)[:150]
    return p, None


def vision(path):
    try:
        with open(path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode()
    except Exception as e:
        return None, str(e)[:150]
    ext = (os.path.splitext(path)[1].lower().lstrip(".") or "jpeg")
    if ext == "jpg":
        ext = "jpeg"
    msgs = [
        {"role": "system", "content": "Jelaskan isi gambar apa adanya. Kalau ada teks, tulis persis. Tanpa pembuka."},
        {"role": "user", "content": [
            {"type": "text", "text": "jelaskan gambar ini"},
            {"type": "image_url", "image_url": {"url": "data:image/%s;base64,%s" % (ext, b64)}},
        ]},
    ]
    out = ds.chat(msgs)
    if not out:
        return None, "vision gagal"
    return out, None


def remove_bg(path):
    if not REMOVEBG_KEY:
        return None, "REMOVEBG_KEY kosong"
    try:
        with open(path, "rb") as fh:
            r = requests.post(
                "https://api.remove.bg/v1.0/removebg",
                files={"image_file": fh},
                data={"size": "auto"},
                headers={"X-Api-Key": REMOVEBG_KEY, "User-Agent": UA},
                timeout=150,
            )
    except Exception as e:
        return None, str(e)[:150]
    if r.status_code != 200:
        return None, "HTTP %s" % r.status_code
    p = os.path.join(tempfile.gettempdir(), "eclipse-nobg-%d.png" % random.randint(1, 999999))
    try:
        with open(p, "wb") as f:
            f.write(r.content)
    except Exception as e:
        return None, str(e)[:150]
    return p, None