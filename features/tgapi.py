"""
tgapi.py — jembatan Bot API untuk features/menu.py dkk.
lengkap dengan video, photo, animation, audio, document, say, delete, edit_caption.
"""
import os
import json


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

    def post_file(self, method, files, data, timeout=120):
        if not self.session or not self.base:
            return None
        try:
            r = self.session.post("%s/%s" % (self.base, method), data=data, files=files, timeout=timeout)
            j = r.json()
            if not j.get("ok"):
                print(f"[tgapi.post_file] {method} -> {str(j.get('description'))[:150]}", flush=True)
                return None
            return j.get("result")
        except Exception as e:
            print(f"[tgapi.post_file] {method}: {e}", flush=True)
            return None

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

        base_data = {
            "chat_id": chat_id,
            "caption": (caption or "")[:1000],
            "parse_mode": "HTML",
            "supports_streaming": "true",
        }
        base_data = self._clean_reply(base_data, reply_to)
        k = self._kb_json(kb)
        if k:
            base_data["reply_markup"] = k

        # kalau file lokal -> upload multipart
        if isinstance(video, str) and os.path.isfile(video):
            try:
                with open(video, "rb") as fh:
                    return self.post_file(
                        "sendVideo",
                        files={"video": (os.path.basename(video), fh, "video/mp4")},
                        data=base_data,
                    )
            except Exception as e:
                print(f"[tgapi.video] upload error: {e}", flush=True)
                return None

        # kalau file_id / URL -> kirim string biasa
        base_data["video"] = video
        return self.post("sendVideo", **base_data)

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

        base_data = {
            "chat_id": chat_id,
            "caption": (caption or "")[:1000],
            "parse_mode": "HTML",
        }
        base_data = self._clean_reply(base_data, reply_to)
        k = self._kb_json(kb)
        if k:
            base_data["reply_markup"] = k

        if isinstance(photo, str) and os.path.isfile(photo):
            try:
                with open(photo, "rb") as fh:
                    return self.post_file(
                        "sendPhoto",
                        files={"photo": (os.path.basename(photo), fh, "image/jpeg")},
                        data=base_data,
                    )
            except Exception as e:
                print(f"[tgapi.photo] upload error: {e}", flush=True)
                return None

        base_data["photo"] = photo
        return self.post("sendPhoto", **base_data)

    def animation(self, *args, **kwargs):
        chat_id = kwargs.get("chat_id") or (args[0] if len(args) > 0 else None)
        anim = kwargs.get("animation") or (args[1] if len(args) > 1 else None)
        caption = kwargs.get("caption", "")
        kb = kwargs.get("kb") or kwargs.get("keyboard")
        base_data = {"chat_id": chat_id, "caption": caption, "parse_mode": "HTML"}
        base_data = self._clean_reply(base_data, kwargs.get("reply_to") or kwargs.get("mid"))
        k = self._kb_json(kb)
        if k:
            base_data["reply_markup"] = k

        if isinstance(anim, str) and os.path.isfile(anim):
            with open(anim, "rb") as fh:
                return self.post_file(
                    "sendAnimation",
                    files={"animation": (os.path.basename(anim), fh, "video/mp4")},
                    data=base_data,
                )

        base_data["animation"] = anim
        return self.post("sendAnimation", **base_data)

    def audio(self, *args, **kwargs):
        chat_id = kwargs.get("chat_id") or (args[0] if len(args) > 0 else None)
        audio = kwargs.get("audio") or (args[1] if len(args) > 1 else None)
        caption = kwargs.get("caption", "")
        base_data = {"chat_id": chat_id, "caption": caption, "parse_mode": "HTML"}
        base_data = self._clean_reply(base_data, kwargs.get("reply_to") or kwargs.get("mid"))

        if isinstance(audio, str) and os.path.isfile(audio):
            with open(audio, "rb") as fh:
                return self.post_file(
                    "sendAudio",
                    files={"audio": (os.path.basename(audio), fh, "audio/mpeg")},
                    data=base_data,
                )

        base_data["audio"] = audio
        return self.post("sendAudio", **base_data)

    def document(self, chat_id, path, caption="", reply_to=None, **kw):
        if not chat_id or not path:
            return None
        base_data = {"chat_id": chat_id, "caption": (caption or "")[:900], "parse_mode": "HTML"}
        base_data = self._clean_reply(base_data, reply_to or kw.get("mid"))
        k = self._kb_json(kw.get("kb") or kw.get("keyboard"))
        if k:
            base_data["reply_markup"] = k

        if isinstance(path, str) and os.path.isfile(path):
            try:
                with open(path, "rb") as fh:
                    return self.post_file(
                        "sendDocument",
                        files={"document": (os.path.basename(path), fh, "application/octet-stream")},
                        data=base_data,
                    )
            except Exception as e:
                print(f"[tgapi.document] upload error: {e}", flush=True)
                return None

        base_data["document"] = path
        return self.post("sendDocument", **base_data)

    # ---------------- unduh file dari Telegram ----------------

    def e(self, s):
        """Escape HTML — dipakai menu.py (tg.e)."""
        from html import escape
        return escape(str(s or ""), quote=False)

    def file_url(self, file_path: str) -> str:
        """URL unduh file. Dihitung dari base, jadi ikut server Bot API lokal."""
        root, _, tok = (self.base or "").rpartition("/bot")
        if not root:
            root, tok = "https://api.telegram.org", ""
        return "%s/file/bot%s/%s" % (root, tok, (file_path or "").lstrip("/"))

    def fetch_file(self, file_id, timeout=20):
        """Unduh file yang dikirim user → (path, error).

        Mendukung Bot API lokal mode --local: di mode itu getFile
        mengembalikan path absolut di disk, jadi file disalin langsung
        (tidak lewat HTTP yang memang tidak melayani file besar).
        """
        import os
        import uuid
        import shutil
        import tempfile
        try:
            info = self.post("getFile", file_id=file_id, timeout=int(timeout))
        except Exception as exc:
            return None, "gagal minta lokasi file: %s" % str(exc)[:120]
        fp = (info or {}).get("file_path")
        if not fp:
            return None, "file tidak ditemukan di server Telegram"
        dest_dir = os.environ.get("TG_FILE_DIR") or os.path.join(
            tempfile.gettempdir(), "eclipse-files")
        try:
            os.makedirs(dest_dir, exist_ok=True)
        except OSError:
            pass
        dest = os.path.join(dest_dir, "%s_%s" % (
            uuid.uuid4().hex[:8], os.path.basename(fp) or "file"))
        try:
            if os.path.isabs(fp) and os.path.exists(fp):
                shutil.copyfile(fp, dest)
                return dest, ""
            r = self.session.get(self.file_url(fp), timeout=max(60, int(timeout) * 10),
                                 stream=True)
            if r.status_code != 200:
                return None, "HTTP %s saat mengunduh" % r.status_code
            with open(dest, "wb") as fh:
                for chunk in r.iter_content(256 * 1024):
                    if chunk:
                        fh.write(chunk)
            return dest, ""
        except Exception as exc:
            return None, str(exc)[:150]

    # ---------------- say / edit / delete / callback ----------------

    def say(self, chat_id, text, kb=None, reply_to=None):
        """alias supaya menu.py yang panggil tg.say tidak error."""
        p = {"chat_id": chat_id, "text": text, "parse_mode": "HTML", "disable_web_page_preview": "true"}
        p = self._clean_reply(p, reply_to)
        k = self._kb_json(kb)
        if k:
            p["reply_markup"] = k
        return self.post("sendMessage", **p)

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

    def answer_callback(self, cb_id, text="", alert=False):
        return self.answer_cb(cb_id, text=text, alert=alert)

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        print(f"[tgapi] method tidak dikenal dipanggil: {name}", flush=True)

        def _noop(*args, **kwargs):
            return None

        return _noop


tg = _TG()
