# features/ai.py
"""Shim AI untuk menu.py.

Semua fungsi diambil dari features.ai_chain dengan fallback aman
supaya import bot tidak pernah gagal karena atribut hilang.
"""
import urllib.parse
from features import ai_chain as _c


def _fallback_ask(*args, **kwargs):
    uid = kwargs.get("uid")
    text = ""
    for a in args:
        if isinstance(a, str) and a.strip():
            text = a.strip()
            break
    if not text:
        return "⚠️ tidak ada teks untuk diproses."
    return _c.ask(text, uid=uid)


ready = getattr(_c, "ready", lambda: False)
ask = getattr(_c, "ask", _fallback_ask)
chat = getattr(_c, "chat", lambda messages, **kw: _c.ask(str(messages), uid=kw.get("uid")))
test_connection = getattr(_c, "test_connection", lambda: False)
handle_model_command = getattr(_c, "handle_model_command", lambda text, uid=None: None)


def image(prompt: str) -> str:
    fn = getattr(_c, "image", None)
    if callable(fn):
        try:
            return fn(prompt)
        except Exception:
            pass
    q = urllib.parse.quote((prompt or "").strip())
    return f"https://image.pollinations.ai/prompt/{q}?width=1024&height=1024&nologo=true"


def build_prompt(text: str, uid=None) -> str:
    fn = getattr(_c, "build_prompt", None)
    if callable(fn):
        return fn(text, uid=uid)
    return _c.ask("Susun prompt lengkap untuk:\n\n" + (text or ""), uid=uid)


def translate(text: str, target: str = "id", uid=None) -> str:
    fn = getattr(_c, "translate", None)
    if callable(fn):
        return fn(text, target=target, uid=uid)
    return _c.ask(f"Terjemahkan ke {target}:\n\n" + (text or ""), uid=uid)


def summarize(text: str, uid=None) -> str:
    fn = getattr(_c, "summarize", None)
    if callable(fn):
        return fn(text, uid=uid)
    return _c.ask("Ringkas teks berikut:\n\n" + (text or ""), uid=uid)


def code(text: str, uid=None) -> str:
    fn = getattr(_c, "code", None)
    if callable(fn):
        return fn(text, uid=uid)
    return _c.ask("Tulis kode lengkap untuk:\n\n" + (text or ""), uid=uid)


def article(text: str, uid=None) -> str:
    fn = getattr(_c, "article", None)
    if callable(fn):
        return fn(text, uid=uid)
    return _c.ask("Tulis artikel utuh untuk topik:\n\n" + (text or ""), uid=uid)


def brainstorm(text: str, uid=None) -> str:
    fn = getattr(_c, "brainstorm", None)
    if callable(fn):
        return fn(text, uid=uid)
    return _c.ask("Beri ide untuk:\n\n" + (text or ""), uid=uid)


def solve(text: str, uid=None) -> str:
    fn = getattr(_c, "solve", None)
    if callable(fn):
        return fn(text, uid=uid)
    return _c.ask("Selesaikan masalah berikut:\n\n" + (text or ""), uid=uid)


def clear(uid=None) -> str:
    fn = getattr(_c, "clear", None)
    if callable(fn):
        return fn(uid=uid)
    return "🧹 Riwayat dibersihkan."