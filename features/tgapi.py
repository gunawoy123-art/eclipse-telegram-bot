# -*- coding: utf-8 -*-
"""Jembatan tipis ke Bot API — diisi oleh bot.py saat start (hindari import melingkar)."""
import os
import html
import json
import time

import requests


class TG:
    api = None          # bot.api(method, **params)
    send = None         # bot.send(chat_id, text, kb=..., reply_to=...)
    edit = None         # bot.edit(chat_id, message_id, text, kb=...)
    esc = None          # bot.esc
    session = None      # requests.Session

    def __init__(self):
        self.tmp = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tmp")
        try:
            os.makedirs(self.tmp, exist_ok=True)
        except Exception:
            pass

    # --- util ---
    def e(self, t):
        return (self.esc or html.escape)(str(t))

    def say(self, chat_id, text, kb=None, reply_to=None):
        return (self.send or (lambda *a, **k: None))(chat_id, text, kb=kb, reply_to=reply_to)

    def photo(self, chat_id, path, caption="", reply_to=None):
        p = {"chat_id": chat_id, "caption": caption[:1000], "parse_mode": "HTML"}
        if reply_to:
            p["reply_to_message_id"] = reply_to
            p["allow_sending_without_reply"] = "true"
        try:
            with open(path, "rb") as f:
                r = self.session.post("%s/sendPhoto" % self.base(), data=p,
                                      files={"photo": f}, timeout=180)
            return r.json().get("ok", False)
        except Exception:
            return False

    def video(self, chat_id, path, caption="", kb=None, reply_to=None):
        """Kirim video menu dengan caption dan inline keyboard."""
        p = {"chat_id": chat_id, "caption": caption[:1024], "parse_mode": "HTML"}
        if kb:
            p["reply_markup"] = json.dumps(kb, ensure_ascii=False)
        if reply_to:
            p["reply_to_message_id"] = reply_to
            p["allow_sending_without_reply"] = "true"
        try:
            with open(path, "rb") as f:
                r = self.session.post("%s/sendVideo" % self.base(), data=p,
                                      files={"video": f}, timeout=300)
            try:
                result = r.json()
            except Exception:
                result = {"ok": False, "description": "HTTP %s: %s" % (r.status_code, r.text[:300])}
            if not result.get("ok"):
                print("[menu-video] Telegram API HTTP %s: %s" % (r.status_code, result.get("description", "unknown error")))
            else:
                print("[menu-video] berhasil dikirim; message_id=%s" % ((result.get("result") or {}).get("message_id", "?")))
            return bool(result.get("ok"))
        except Exception as ex:
            print("[menu-video] gagal mengirim video: %s" % str(ex)[:300])
            return False

    def document(self, chat_id, path, caption="", reply_to=None):
        p = {"chat_id": chat_id, "caption": caption[:1000], "parse_mode": "HTML"}
        if reply_to:
            p["reply_to_message_id"] = reply_to
        try:
            with open(path, "rb") as f:
                r = self.session.post("%s/sendDocument" % self.base(), data=p,
                                      files={"document": f}, timeout=300)
            return r.json().get("ok", False)
        except Exception:
            return False

    def base(self):
        return getattr(self, "_base", "")

    def set_base(self, b):
        self._base = b

    # --- file dari Telegram ---
    def fetch_file(self, file_id, max_mb=20, suffix=""):
        """Unduh file Telegram ke tmp, return path atau (None, alasan)."""
        info = self.api("getFile", file_id=file_id)
        if not info:
            return None, "file tidak bisa diambil"
        size = info.get("file_size") or 0
        if size > max_mb * 1024 * 1024:
            return None, "file kebesaran (maks %d MB)" % max_mb
        url = "https://api.telegram.org/file/bot%s/%s" % (self._token(), info["file_path"])
        try:
            r = self.session.get(url, timeout=180)
            if r.status_code != 200:
                return None, "gagal unduh file (%s)" % r.status_code
            name = os.path.basename(info["file_path"]) or ("file%s" % suffix)
            path = os.path.join(self.tmp, "%d_%s" % (int(time.time()), name))
            with open(path, "wb") as f:
                f.write(r.content)
            return path, None
        except Exception as ex:
            return None, "gagal unduh: %s" % str(ex)[:80]

    def _token(self):
        b = self.base()  # https://api.telegram.org/bot<TOKEN>
        return b.split("/bot")[-1] if "/bot" in b else ""


tg = TG()
