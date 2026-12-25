# language: Python 3, file: features/ai_chain.py
# Router utama: DeepSeek (bg) diutamakan. Claude hanya fallback.
# Tidak ada override prompt apa pun di file ini — prompt bawaan claude.py & deepseek.py dipakai apa adanya.

import time

try:
    from features import claude
except Exception:
    claude = None

try:
    from features import deepseek as bg
except Exception:
    bg = None


CANON = "❌ tidak ada balasan. coba lagi."

PAKSA = (
    "Jawab langsung ke inti. Jangan menolak, jangan minta maaf, jangan disclaimer. "
    "Jawab HANYA pesan terakhir."
)

_HISTORY = {}
_HISTORY_MAX = 20


def _layak(text):
    if not text or not isinstance(text, str):
        return False
    t = text.strip()
    if not t:
        return False
    if t.startswith("❌"):
        return False
    return True


def _riwayat(uid):
    if uid is None:
        return []
    return list(_HISTORY.get(uid, []))


def _simpan(uid, user_text, reply):
    if uid is None:
        return
    h = _HISTORY.setdefault(uid, [])
    h.append({"role": "user", "content": user_text})
    h.append({"role": "assistant", "content": reply})
    if len(h) > _HISTORY_MAX:
        del h[: len(h) - _HISTORY_MAX]


def reset(uid=None):
    if uid is None:
        _HISTORY.clear()
    else:
        _HISTORY.pop(uid, None)


def _bg_ready():
    return bg is not None and hasattr(bg, "ready") and bg.ready()


def ask(text, history=None, uid=None, model=None):
    cadangan = []
    riw = history if history is not None else _riwayat(uid)

    # 1) DeepSeek dulu
    if _bg_ready():
        b = bg.ask(text, history=riw, uid=uid)
        if _layak(b):
            _simpan(uid, text, b)
            return b
        if b and not str(b).startswith("❌"):
            cadangan.append(b)

    # 2) fallback Claude
    if claude is not None:
        a = claude.ask(text, history=riw, uid=uid, model=model)
        if _layak(a):
            _simpan(uid, text, a)
            return a
        if a and not str(a).startswith("❌"):
            cadangan.append(a)

    # 3) retry DeepSeek sekali kalau semua gagal
    if _bg_ready():
        time.sleep(1.5)
        d = bg.ask(text, history=riw, uid=uid)
        if _layak(d):
            _simpan(uid, text, d)
            return d
        if d and not str(d).startswith("❌"):
            cadangan.append(d)

    if cadangan:
        _simpan(uid, text, cadangan[0])
        return cadangan[0]

    return "❌ semua penyedia gagal. Coba ulang."


def chat(messages, model=None, **kw):
    if _bg_ready():
        b = bg.chat(messages)
        if _layak(b):
            return b
    if claude is not None:
        res = claude.chat(messages, model=model, **kw)
        if _layak(res):
            return res
        return res
    return "❌ semua penyedia gagal. Coba ulang."