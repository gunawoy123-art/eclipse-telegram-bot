import html
import os
import re
import time
from html import escape

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Message
from telegram.constants import ParseMode
from telegram.error import BadRequest, TelegramError

import config
import registry
import utils
from core import STARTED, db

_TAG = re.compile(r"<[^>]+>")


def visible_len(text: str) -> int:
    return len(html.unescape(_TAG.sub("", text)))


def paginate(header: str, lines: list, limit: int = None) -> list:
    """Bagi baris menjadi halaman yang tiap captionnya muat di batas Telegram."""
    limit = limit or config.CAPTION_LIMIT
    pages, cur = [], []
    for line in lines:
        body = "\n".join(cur + [line])
        if cur and visible_len(f"{header}\n<blockquote>{body}</blockquote>") + 12 > limit:
            pages.append(cur)
            cur = [line]
        else:
            cur.append(line)
    if cur:
        pages.append(cur)
    total = len(pages)
    return [
        f"{header}" + (f" <i>({i + 1}/{total})</i>" if total > 1 else "")
        + f"\n<blockquote>{chr(10).join(p)}</blockquote>"
        for i, p in enumerate(pages)
    ] or [header]


def feature_line(f: registry.Feature) -> str:
    usage = f" {escape(f.usage)}" if f.usage else ""
    mark = "🎟" if f.cost else "▫️"
    return f"{mark} <code>/{f.name}{usage}</code> — {escape(f.desc)}"


def category_pages(key: str) -> list:
    emoji, label = next((e, l) for k, e, l in registry.CATEGORIES if k == key)
    header = f"<b>{emoji} {label} Menu</b>  <i>(🎟 = pakai 1 limit)</i>"
    return paginate(header, [feature_line(f) for f in registry.by_category(key)])


def home_caption(tg_user, row, ms: float, bot_name: str) -> str:
    is_owner = tg_user.id in config.OWNER_IDS
    status = "Owner" if is_owner else ("Premium" if row["premium"] else "Free User")
    limit = "∞" if (row["premium"] or is_owner) else str(row["limit_left"])
    uname = f"@{tg_user.username}" if tg_user.username else tg_user.full_name
    owner = f"@{config.OWNER_USERNAME}" if config.OWNER_USERNAME else "-"
    greet = utils.greeting(utils.now_local().hour)
    text = (
        f"<blockquote><i>{escape(bot_name)}</i>\n"
        f"<code>Hai, {greet}!\n\nI can help you with various tasks.</code></blockquote>\n\n"
        f"<blockquote>乂 <code>Owner:</code> {escape(owner)}</blockquote>\n"
        f"<b>👥 Pengguna:</b> {utils.fmt_int(db.count_users())}\n"
        f"<b>⚒ Total Fitur:</b> {registry.total_features()}\n"
        f"<b>💨 Latensi:</b> <code>{ms:.0f} ms</code>\n"
        f"<b>🏃 Uptime:</b> <code>{utils.format_uptime(time.time() - STARTED)}</code>\n\n"
        f"<blockquote>乂 <code>YOUR INFO</code></blockquote>\n"
        f"<b>👤 Name:</b> {escape(uname)}\n"
        f"<b>🎗 Limit:</b> {limit}\n"
        f"<b>🥤 EXP:</b> {utils.fmt_int(row['exp'])}\n"
        f"<b>🌟 Status:</b> <code>{status}</code>"
    )
    if config.OWNER_USERNAME:
        text += f"\n\n<blockquote><b>Developed by</b> {escape(owner)}</blockquote>"
    return text


def _btn(text: str, style: str = None, **kw) -> InlineKeyboardButton:
    if style and config.BUTTON_STYLES:
        return InlineKeyboardButton(text, api_kwargs={"style": style}, **kw)
    return InlineKeyboardButton(text, **kw)


def home_keyboard() -> InlineKeyboardMarkup:
    rows = []
    cats = registry.CATEGORIES
    for i in range(0, len(cats), 2):
        style = "primary" if (i // 2) % 2 == 0 else "success"
        rows.append([_btn(f"{e} {l}", style, callback_data=f"cat:{k}:0") for k, e, l in cats[i:i + 2]])
    group = (InlineKeyboardButton("Join Group🌍", url=config.GROUP_URL) if config.GROUP_URL
             else InlineKeyboardButton("Join Group🌍", callback_data="info:group"))
    owner = (InlineKeyboardButton("Owner💌", url=f"https://t.me/{config.OWNER_USERNAME}") if config.OWNER_USERNAME
             else InlineKeyboardButton("Owner💌", callback_data="info:owner"))
    donate = (InlineKeyboardButton("Donate🍩", url=config.DONATE_URL) if config.DONATE_URL
              else InlineKeyboardButton("Donate🍩", callback_data="info:donate"))
    rows.append([group, owner])
    rows.append([donate])
    return InlineKeyboardMarkup(rows)


def category_keyboard(key: str, page: int, total: int) -> InlineKeyboardMarkup:
    rows = []
    if total > 1:
        rows.append([
            InlineKeyboardButton("◀️", callback_data=f"cat:{key}:{(page - 1) % total}"),
            InlineKeyboardButton(f"{page + 1}/{total}", callback_data="noop"),
            InlineKeyboardButton("▶️", callback_data=f"cat:{key}:{(page + 1) % total}"),
        ])
    rows.append([InlineKeyboardButton("🔙 Menu Utama", callback_data="home")])
    return InlineKeyboardMarkup(rows)


async def _latency(bot) -> float:
    t0 = time.perf_counter()
    await bot.get_me()
    return (time.perf_counter() - t0) * 1000


async def send_home(c) -> None:
    """Kirim menu utama: video banner + caption + tombol (teks biasa jika banner tidak ada)."""
    ms = await _latency(c.bot)
    caption = home_caption(c.user, c.row, ms, c.bot.first_name)
    kb = home_keyboard()
    path = config.BANNER_PATH
    if not os.path.exists(path):
        await c.msg.reply_text(caption, parse_mode=ParseMode.HTML, reply_markup=kb)
        return
    st = os.stat(path)
    key = f"banner:{c.bot.id}:{st.st_size}:{int(st.st_mtime)}"
    file_id = db.kv_get(key)
    common = dict(caption=caption, parse_mode=ParseMode.HTML, reply_markup=kb, supports_streaming=True)
    if file_id:
        try:
            await c.msg.reply_video(video=file_id, **common)
            return
        except TelegramError:
            pass  # file_id kedaluwarsa: unggah ulang
    with open(path, "rb") as fh:
        sent = await c.msg.reply_video(video=fh, read_timeout=120, write_timeout=120, **common)
    if sent.video:
        db.kv_set(key, sent.video.file_id)


async def _edit(q, text: str, kb) -> None:
    m = q.message
    try:
        if m.video or m.photo or m.animation or m.caption is not None:
            await q.edit_message_caption(caption=text, parse_mode=ParseMode.HTML, reply_markup=kb)
        else:
            await q.edit_message_text(text, parse_mode=ParseMode.HTML, reply_markup=kb)
    except BadRequest as e:
        if "not modified" not in str(e).lower():
            raise


INFO_ALERTS = {
    "group": "Tautan grup belum diatur oleh owner.",
    "owner": "Username owner belum diatur.",
    "donate": "Tautan donasi belum diatur oleh owner.",
}


async def on_callback(update, context) -> None:
    q = update.callback_query
    data = q.data or ""
    user = q.from_user
    row = db.touch_user(user.id, user.username or "", user.full_name)
    if row["banned"] and user.id not in config.OWNER_IDS:
        await q.answer()
        return
    if data == "noop":
        await q.answer()
        return
    if data.startswith("info:"):
        await q.answer(INFO_ALERTS.get(data[5:], "Tidak tersedia."), show_alert=True)
        return
    if not isinstance(q.message, Message):
        await q.answer("Menu sudah kedaluwarsa. Kirim /menu lagi.", show_alert=True)
        return
    if data == "home":
        await q.answer()
        ms = await _latency(context.bot)
        await _edit(q, home_caption(user, row, ms, context.bot.first_name), home_keyboard())
        return
    if data.startswith("cat:"):
        parts = data.split(":")
        if len(parts) != 3 or parts[1] not in registry.CATEGORY_KEYS or not parts[2].isdigit():
            await q.answer("Tombol tidak valid.", show_alert=True)
            return
        pages = category_pages(parts[1])
        page = min(int(parts[2]), len(pages) - 1)
        await q.answer()
        await _edit(q, pages[page], category_keyboard(parts[1], page, len(pages)))
        return
    await q.answer("Tombol tidak dikenal.", show_alert=True)
