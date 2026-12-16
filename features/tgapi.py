"""
tgapi.py — jembatan Bot API untuk features/menu.py dkk.
lengkap dengan video, photo, animation, audio, document, delete, edit_caption.
"""
import os
import json
import traceback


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
        except Exception as e:
            print(f"[tgapi.get] {method}: {e}", flush=True)
            return None

    def post(self, method, timeout=90, **params):
        if not self.session or not self.base:
            return None
        try:
            r = self.session.post("%s/%s" % (self.base, method), data=params, timeout=timeout)
            j = r.json()
            if not j.get("ok"):
                print(f"[tgapi.post] {method} -> {str(j.get('description'))[:150]}", flush=True)
                return None
            return j.get("result")
        except Exception as e:
            print(f"[tgapi.post] {method}: {e}", flush=True)
            return None

    def _kb_json(self, kb):
        if not kb:
            return None
        if isinstance(kb, str):
            return kb
        return json.dumps(kb)

    def _clean_reply(self, p, reply_to=None, mid=None):
        rid = reply_to or mid
        if rid:
            p["reply_to_message_id"] = rid
            p["allow_sending_without_reply"] = "true"
        return p

    # ---------------- media senders ----------------

    def video(self, *args, **kwargs):
        chat_id = kwargs.get("chat_id") or (args[0] if len(args) > 0 else None)
        video = (kwargs.get("video") or kwargs.get("file_id") or kwargs.get("url")
                 or kwargs.get("path") or (args[1] if len(args) > 1 else None))
        caption = kwargs.get("caption", "")
        kb = kwargs.get("kb") or kwargs.get("keyboard") or kwargs.get("reply_markup")
        reply_to = kwargs.get("reply_to") or kwargs.get("mid")

        if len(args) > 2:
            if isinstance(args[2], dict):
                kb = kb or args[2]
            elif isinstance(args[2], str) and not caption:
                caption = args[2]
        if len(args) > 3 and isinstance(args[3], (dict, str)):
            kb = kb or args[3]

        p = {
            "chat_id": chat_id,
            "video": video,
            "caption": (caption or "")[:1000],
            "parse_mode": "HTML",
            "supports_streaming": "true",
        }
        p = self._clean_reply(p, reply_to)
        k = self._kb_json(kb)
        if k:
            p["reply_markup"] = k
        return self.post("sendVideo", **p)

    def photo(self, *args, **kwargs):
        chat_id = kwargs.get("chat_id") or (args[0] if len(args) > 0 else None)
        photo = (kwargs.get("photo") or kwargs.get("file_id") or kwargs.get("url")
                 or kwargs.get("path") or (args[1] if len(args) > 1 else None))
        caption = kwargs.get("caption", "")
        kb = kwargs.get("kb") or kwargs.get("keyboard") or kwargs.get("reply_markup")
        reply_to = kwargs.get("reply_to") or kwargs.get("mid")

        if len(args) > 2:
            if isinstance(args[2], dict):
                kb = kb or args[2]
            elif isinstance(args[2], str) and not caption:
                caption = args[2]
        if len(args) > 3 and isinstance(args[3], (dict, str)):
            kb = kb or args[3]

        p = {
            "chat_id": chat_id,
            "photo": photo,
            "caption": (caption or "")[:1000],
            "parse_mode": "HTML",
        }
        p = self._clean_reply(p, reply_to)
        k = self._kb_json(kb)
        if k:
            p["reply_markup"] = k
        return self.post("sendPhoto", **p)

    def animation(self, *args, **kwargs):
        chat_id = kwargs.get("chat_id") or (args[0] if len(args) > 0 else None)
        anim = kwargs.get("animation") or (args[1] if len(args) > 1 else None)
        caption = kwargs.get("caption", "")
        kb = kwargs.get("kb") or kwargs.get("keyboard")
        p = {"chat_id": chat_id, "animation": anim, "caption": caption, "parse_mode": "HTML"}
        p = self._clean_reply(p, kwargs.get("reply_to") or kwargs.get("mid"))
        k = self._kb_json(kb)
        if k:
            p["reply_markup"] = k
        return self.post("sendAnimation", **p)

    def audio(self, *args, **kwargs):
        chat_id = kwargs.get("chat_id") or (args[0] if len(args) > 0 else None)
        audio = kwargs.get("audio") or (args[1] if len(args) > 1 else None)
        caption = kwargs.get("caption", "")
        p = {"chat_id": chat_id, "audio": audio, "caption": caption, "parse_mode": "HTML"}
        p = self._clean_reply(p, kwargs.get("reply_to") or kwargs.get("mid"))
        return self.post("sendAudio", **p)

    def document(self, chat_id, path, caption="", reply_to=None, **kw):
        if not chat_id or not path:
            return None
        d = {"chat_id": chat_id, "caption": (caption or "")[:900], "parse_mode": "HTML"}
        d = self._clean_reply(d, reply_to or kw.get("mid"))
        k = self._kb_json(kw.get("kb") or kw.get("keyboard"))
        if k:
            d["reply_markup"] = k

        # kalau file beneran ada di disk -> upload multipart
        if isinstance(path, str) and os.path.isfile(path):
            try:
                with open(path, "rb") as fh:
                    r = self.session.post(
                        "%s/sendDocument" % self.base, data=d, timeout=120,
                        files={"document": (os.path.basename(path), fh,
                                            "application/octet-stream")},
                    )
                j = r.json()
                return j.get("result") if j.get("ok") else None
            except Exception as e:
                print(f"[tgapi.document] upload: {e}", flush=True)
                return None

        # kalau cuma file_id / url -> kirim langsung
        d["document"] = path
        return self.post("sendDocument", **d)

    # ---------------- edit / delete / callback ----------------

    def edit_caption(self, chat_id, message_id, caption, kb=None):
        p = {
            "chat_id": chat_id,
            "message_id": message_id,
            "caption": (caption or "")[:1000],
            "parse_mode": "HTML",
        }
        k = self._kb_json(kb)
        if k:
            p["reply_markup"] = k
        return self.post("editMessageCaption", **p)

    def delete(self, chat_id, message_id):
        return self.post("deleteMessage", chat_id=chat_id, message_id=message_id)

    def answer_cb(self, cb_id, text="", alert=False):
        return self.post("answerCallbackQuery", callback_query_id=cb_id,
                         text=(text or "")[:190],
                         show_alert="true" if alert else "false")

    # alias umum kalau menu.py pakai nama lain
    def answer_callback(self, cb_id, text="", alert=False):
        return self.answer_cb(cb_id, text=text, alert=alert)

    def send_video(self, *a, **kw):
        return self.video(*a, **kw)

    def send_photo(self, *a, **kw):
        return self.photo(*a, **kw)

    def send_document(self, *a, **kw):
        return self.document(*a, **kw)

    def __getattr__(self, name):
        # pengaman kalau menu.py manggil method lain yang belum didefinisikan
        if name.startswith("__"):
            raise AttributeError(name)
        print(f"[tgapi] method tidak dikenal dipanggil: {name}", flush=True)

        def _noop(*args, **kwargs):
            return None

        return _noop


tg = _TG()
