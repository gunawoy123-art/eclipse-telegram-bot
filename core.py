import io
import logging
import time

from telegram import InputFile, Update
from telegram.constants import ChatMemberStatus, ParseMode
from telegram.error import TelegramError

import config
import registry
import utils
from db import DB

log = logging.getLogger("bot")

db = DB(config.DB_PATH)
STARTED = time.time()


async def is_admin(bot, chat_id: int, user_id: int) -> bool:
    member = await bot.get_chat_member(chat_id, user_id)
    return member.status in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER)


class Ctx:
    def __init__(self, update: Update, context, row, feat):
        self.update = update
        self.context = context
        self.row = row
        self.feat = feat
        self.args = list(context.args or [])

    @property
    def msg(self):
        return self.update.effective_message

    @property
    def user(self):
        return self.update.effective_user

    @property
    def chat(self):
        return self.update.effective_chat

    @property
    def bot(self):
        return self.context.bot

    @property
    def is_owner(self) -> bool:
        return self.user.id in config.OWNER_IDS

    @property
    def in_group(self) -> bool:
        return self.chat.type in ("group", "supergroup")

    @property
    def replied(self):
        return self.msg.reply_to_message

    @property
    def text(self) -> str:
        return " ".join(self.args).strip()

    def text_or_reply(self) -> str:
        """Teks dari argumen; jika kosong, ambil dari pesan yang di-reply."""
        if self.text:
            return self.text
        rep = self.replied
        if rep is not None:
            return (rep.text or rep.caption or "").strip()
        return ""

    async def reply(self, text: str, html: bool = False, **kw):
        last = None
        for chunk in utils.split_message(text):
            last = await self.msg.reply_text(chunk, parse_mode=ParseMode.HTML if html else None, **kw)
        return last

    async def usage(self) -> bool:
        f = self.feat
        await self.reply(f"Cara pakai:\n/{f.name} {f.usage}".rstrip())
        return False

    async def reply_photo(self, data: bytes, caption: str = None, filename: str = "image.png"):
        return await self.msg.reply_photo(photo=InputFile(io.BytesIO(data), filename=filename), caption=caption)

    async def reply_document(self, data: bytes, filename: str, caption: str = None):
        return await self.msg.reply_document(document=InputFile(io.BytesIO(data), filename=filename), caption=caption)

    async def media_bytes(self, allow_sticker: bool = False):
        """Unduh gambar dari pesan yang di-reply. None jika tidak ada gambar yang cocok."""
        rep = self.replied
        if rep is None:
            return None
        obj = None
        if rep.photo:
            obj = rep.photo[-1]
        elif rep.document and (rep.document.mime_type or "").startswith("image/"):
            obj = rep.document
        elif allow_sticker and rep.sticker and not rep.sticker.is_animated and not rep.sticker.is_video:
            obj = rep.sticker
        if obj is None:
            return None
        if (obj.file_size or 0) > config.MAX_MEDIA_BYTES:
            raise ValueError("Gambar terlalu besar (maks 10 MB)")
        tg_file = await obj.get_file()
        return bytes(await tg_file.download_as_bytearray())


def make_callback(feat: registry.Feature):
    async def _cb(update: Update, context) -> None:
        msg, user, chat = update.effective_message, update.effective_user, update.effective_chat
        if msg is None or user is None or chat is None or user.is_bot:
            return
        row = db.touch_user(user.id, user.username or "", user.full_name)
        if row["banned"] and user.id not in config.OWNER_IDS:
            return
        c = Ctx(update, context, row, feat)
        if feat.owner_only and not c.is_owner:
            await c.reply("⛔ Perintah ini khusus owner bot.")
            return
        if feat.group_only and not c.in_group:
            await c.reply("⛔ Perintah ini hanya bisa dipakai di grup.")
            return
        if feat.admin_only and not c.is_owner:
            try:
                ok = await is_admin(context.bot, chat.id, user.id)
            except TelegramError:
                ok = False
            if not ok:
                await c.reply("⛔ Perintah ini khusus admin grup.")
                return
        charged = False
        if feat.cost and not row["premium"] and not c.is_owner:
            if not db.use_limit(user.id, feat.cost):
                await c.reply("🎟 Limit harian kamu habis.\nKlaim /daily, tukar EXP dengan /buylimit, atau tunggu reset besok.")
                return
            charged = True
        try:
            result = await feat.handler(c)
        except Exception:
            log.exception("Perintah /%s gagal", feat.name)
            if charged:
                db.refund_limit(user.id, feat.cost)
            await c.reply("⚠️ Terjadi kesalahan saat menjalankan perintah. Coba lagi nanti.")
            return
        if result is False:
            if charged:
                db.refund_limit(user.id, feat.cost)
            return
        db.add_exp(user.id, 5 if feat.cost else 1)

    return _cb
