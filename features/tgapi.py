"""
tgapi.py — jembatan tipis ke Bot API untuk modul features.
kompatibel dengan bot.py: tg.api, tg.send, tg.edit, tg.esc, tg.session, tg.set_base.
"""


class _TG:
    def __init__(self):
        self.api = None
        self.send = None
        self.edit = None
        self.esc = None
        self.session = None
        self.base = ""

    def set_base(self, base: str):
        self.base = base or ""

    def get(self, method, timeout=60, **params):
        if not self.session or not self.base:
            return None
        try:
            r = self.session.get("%s/%s" % (self.base, method), params=params, timeout=timeout)
            j = r.json()
            return j.get("result") if j.get("ok") else None
        except Exception:
            return None

    def post(self, method, timeout=90, **params):
        if not self.session or not self.base:
            return None
        try:
            r = self.session.post("%s/%s" % (self.base, method), data=params, timeout=timeout)
            j = r.json()
            return j.get("result") if j.get("ok") else None
        except Exception:
            return None

    def document(self, chat_id, path, caption="", reply_to=None):
        import os
        if not self.session or not self.base or not os.path.isfile(path):
            return None
        d = {"chat_id": chat_id, "caption": (caption or "")[:900]}
        if reply_to:
            d["reply_to_message_id"] = reply_to
            d["allow_sending_without_reply"] = "true"
        try:
            with open(path, "rb") as fh:
                r = self.session.post(
                    "%s/sendDocument" % self.base, data=d, timeout=120,
                    files={"document": (os.path.basename(path), fh,
                                        "application/octet-stream")})
            j = r.json()
            return j.get("result") if j.get("ok") else None
        except Exception:
            return None

    def answer_cb(self, cb_id, text="", alert=False):
        return self.post("answerCallbackQuery", callback_query_id=cb_id,
                         text=(text or "")[:190],
                         show_alert="true" if alert else "false")


tg = _TG()
