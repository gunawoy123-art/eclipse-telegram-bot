# -*- coding: utf-8 -*-
"""Registry + helper bersama untuk menu V6 (dipakai menu_toolz & menu_toolz2)."""
import os
import re
import html
import uuid

from features.tgapi import tg
from features import v6state

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = os.path.join(BASE, "tmp_v6")
try:
    os.makedirs(TMP, exist_ok=True)
except Exception:
    pass

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/125.0 Safari/537.36")
URL_RE = re.compile(r"https?://[^\s<>\"']+", re.I)

ACTIONS = {}   # kode aksi -> fn(uid, chat_id, mid)
INPUTS = {}    # jenis state -> fn(uid, chat_id, mid, text, extra)
DOCS = {}      # jenis state -> fn(uid, chat_id, mid, doc, extra)
PHOTOS = {}    # jenis state -> fn(uid, chat_id, mid, path, extra)


def e(s):
    return html.escape(str(s or ""), quote=False)


def say(chat_id, text, kb=None, reply_to=None):
    return tg.say(chat_id, str(text or "")[:4000], kb=kb, reply_to=reply_to)


def back_kb():
    return {"inline_keyboard": [[{"text": "⬅️ Kembali", "callback_data": "v|home"}]]}


def nav_kb(menu_key):
    return {"inline_keyboard": [[{"text": "⬅️ Kembali", "callback_data": "v|m:" + menu_key}]]}


def ask(uid, chat_id, kind, prompt, extra=None, kb=None):
    v6state.set_state(uid, kind, extra)
    return tg.say(chat_id, prompt, kb=kb or back_kb())


def tmp_path(name):
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", name or "file")
    return os.path.join(TMP, "%s_%s" % (uuid.uuid4().hex[:8], safe))


def act(name):
    def deco(fn):
        ACTIONS[name] = fn
        return fn
    return deco


def on_input(kind):
    def deco(fn):
        INPUTS[kind] = fn
        return fn
    return deco


def on_doc(kind):
    def deco(fn):
        DOCS[kind] = fn
        return fn
    return deco


def on_photo(kind):
    def deco(fn):
        PHOTOS[kind] = fn
        return fn
    return deco


def fetch_doc(doc, timeout=30):
    """Unduh dokumen/ foto dari Telegram → (path, name, err)."""
    name = doc.get("file_name") or "file"
    size = doc.get("file_size") or 0
    if size and size > 20 * 1024 * 1024:
        return None, name, "File kebesaran (maks 20 MB)."
    path, err = tg.fetch_file(doc.get("file_id"), timeout)
    if not path:
        return None, name, err or "Gagal mengunduh file."
    return path, name, ""


def pref(uid, k, default=""):
    try:
        return store_get("u:%s:%s" % (uid, k), default)
    except Exception:
        return default


def store_get(k, default=None):
    import store
    return store.get_setting(k, default)


def store_set(k, v):
    import store
    store.set_setting(k, v)


def pref_on(uid, k, default="1"):
    v = pref(uid, k, default)
    return str(v).lower() in ("1", "on", "true", "yes", "id", "mp4")
