import asyncio
import logging
import os
import re
import shutil
import tempfile
from pathlib import Path
from urllib.parse import urlparse

import yt_dlp
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.ext import (
    Application, CallbackQueryHandler, CommandHandler, ContextTypes,
    MessageHandler, filters,
)

TOKEN = os.getenv("BOT_TOKEN")
OWNER_USERNAME = os.getenv("OWNER_USERNAME", "RayhanXD").lstrip("@")
JOIN_URL = os.getenv("JOIN_URL", "https://t.me/")
OWNER_URL = os.getenv("OWNER_URL", f"https://t.me/{OWNER_USERNAME}")
# Telegram numeric user IDs allowed to use internal admin-only menus.
ADMIN_IDS = {7948727312}
ADMIN_IDS.update(
    int(value.strip()) for value in os.getenv("ADMIN_IDS", "").split(",")
    if value.strip().isdigit()
)
MENU_VIDEO = Path(__file__).with_name("menu_video.mp4")
MAX_DOWNLOAD_MB = int(os.getenv("MAX_DOWNLOAD_MB", "1500"))
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "49"))
MAX_DOWNLOAD_BYTES = MAX_DOWNLOAD_MB * 1024 * 1024
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024
# Common public platforms supported by yt-dlp. Support can vary by URL,
# region, login requirements, and changes made by each platform.
SUPPORTED_DOMAINS = {
    "youtube.com", "youtu.be", "tiktok.com", "instagram.com",
    "facebook.com", "fb.watch", "twitter.com", "x.com", "redd.it",
    "reddit.com", "pinterest.com", "pin.it", "threads.net",
    "snapchat.com", "soundcloud.com", "vimeo.com", "dailymotion.com",
    "twitch.tv", "bilibili.com", "b23.tv", "likee.video", "kwai.com",
    "streamable.com", "tumblr.com", "flickr.com", "mixcloud.com",
    "bandcamp.com", "rumble.com", "odysee.com", "9gag.com",
    "imgur.com", "loom.com", "ted.com", "archive.org",
}
URL_RE = re.compile(r"https?://\S+", re.I)

logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    level=logging.INFO,
)
log = logging.getLogger("eclipse")

CATEGORIES = {
    "AI": ("🤖 AI", "Fitur AI akan ditampilkan di sini."),
    "Downloader": ("📥 Downloader", "Kirim tautan publik YouTube, TikTok, Instagram, atau Facebook untuk mengunduh media."),
    "Fun": ("😁 Fun", "Menu hiburan."),
    "Game": ("🎮 Game", "Menu permainan."),
    "Groups": ("💬 Groups", "Fitur grup."),
    "Internet": ("🌐 Internet", "Menu utilitas internet."),
    "Main": ("⚡ Main", "Menu utama dan utilitas."),
    "Maker": ("🖊️ Maker", "Menu pembuat konten."),
    "Owner": ("👑 Owner", "Menu khusus owner."),
    "Sticker": ("🖼️ Sticker", "Menu stiker."),
    "Tools": ("🛠️ Tools", "Menu alat bantu."),
    "User": ("👤 User", "Informasi dan pengaturan pengguna."),
}

def main_keyboard():
    rows = []
    keys = list(CATEGORIES.keys())
    for i in range(0, len(keys), 2):
        row = []
        for key in keys[i:i+2]:
            row.append(InlineKeyboardButton(CATEGORIES[key][0], callback_data=f"cat:{key}"))
        rows.append(row)
    rows += [
        [InlineKeyboardButton("🌍 Join Group", url=JOIN_URL),
         InlineKeyboardButton("💌 Owner", url=OWNER_URL)],
        [InlineKeyboardButton("☕ Donate", callback_data="donate")],
    ]
    return InlineKeyboardMarkup(rows)

def download_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🎯 Auto Detect", callback_data="dl:auto")],
        [InlineKeyboardButton("🎬 Video", callback_data="dl:video"),
         InlineKeyboardButton("🎵 Audio", callback_data="dl:audio")],
        [InlineKeyboardButton("📁 Document", callback_data="dl:document")],
        [InlineKeyboardButton("⬅️ Menu", callback_data="back")],
    ])

def menu_caption():
    return (
        "<b>🌘 E C L I P S E — MULTI FUNCTION BOT</b>\n"
        "<i>Lebih dari sekadar bot, Eclipse hadir untukmu!</i>\n\n"
        f"👑 <b>Owner:</b> @{OWNER_USERNAME}\n"
        "⚙️ <b>Version:</b> v3.0.0\n"
        "🟢 <b>Status:</b> Online\n\n"
        "👥 <b>Pengguna:</b> —\n"
        "🛠️ <b>Total Fitur:</b> 12 kategori\n"
        "⚡ <b>Mode:</b> Multi-function\n\n"
        "<b>✨ Pilih kategori menu di bawah:</b>"
    )

async def send_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.pop("pending_url", None)
    caption = menu_caption()
    if MENU_VIDEO.is_file():
        with MENU_VIDEO.open("rb") as f:
            await update.effective_message.reply_video(
                video=f, caption=caption, parse_mode=ParseMode.HTML,
                reply_markup=main_keyboard(),
            )
    else:
        await update.effective_message.reply_text(
            caption, parse_mode=ParseMode.HTML, reply_markup=main_keyboard()
        )

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await send_menu(update, context)

async def menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await send_menu(update, context)

async def admin_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not user or user.id not in ADMIN_IDS:
        await update.effective_message.reply_text("⛔ Perintah ini khusus admin ECLIPSE.")
        return
    await update.effective_message.reply_text(
        f"👑 Admin ECLIPSE terverifikasi\n"
        f"Nama: {user.full_name}\nID: {user.id}\nStatus: Admin"
    )

def valid_url(url):
    try:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower().rstrip(".")
        if parsed.scheme not in ("http", "https") or not host:
            return False
        # Accept the listed domains and their subdomains, e.g. m.youtube.com.
        return any(host == domain or host.endswith("." + domain)
                   for domain in SUPPORTED_DOMAINS)
    except Exception:
        return False

async def receive_link(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.effective_message.text or ""
    match = URL_RE.search(text)
    if not match:
        await update.effective_message.reply_text(
            "Kirim tautan publik dari platform yang didukung, misalnya YouTube, TikTok, Instagram, Facebook, X, Reddit, Pinterest, Vimeo, Twitch, dan lainnya."
        )
        return
    url = match.group(0).rstrip(".,!?) ]}")
    if not valid_url(url):
        await update.effective_message.reply_text("Tautan tidak didukung.")
        return
    context.user_data["pending_url"] = url
    await update.effective_message.reply_text(
        "🔗 Tautan diterima. Pilih format unduhan:",
        reply_markup=download_keyboard(),
    )

def download_media(url, mode, folder):
    opts = {
        "outtmpl": str(Path(folder) / "%(title).90s.%(ext)s"),
        "noplaylist": True, "quiet": True, "no_warnings": True,
        "max_filesize": MAX_DOWNLOAD_BYTES,
        "retries": 3, "extractor_retries": 3, "fragment_retries": 3,
        "socket_timeout": 30, "retries": 3,
    }
    if mode == "audio":
        opts["format"] = "bestaudio/best"
    else:
        opts["format"] = "best[height<=1080][ext=mp4]/best[height<=1080]/best"
        opts["merge_output_format"] = "mp4"
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)
        path = Path(ydl.prepare_filename(info))
        if not path.exists():
            candidates = list(Path(folder).glob("*"))
            if not candidates:
                raise RuntimeError("File hasil unduhan tidak ditemukan.")
            path = candidates[0]
        return path, info

async def edit_menu_message(query, text, reply_markup=None):
    """Edit either a video-menu caption or a normal text message safely."""
    message = query.message
    if message and (message.video or message.animation or message.photo):
        return await query.edit_message_caption(
            caption=text, parse_mode=ParseMode.HTML, reply_markup=reply_markup
        )
    return await query.edit_message_text(
        text, parse_mode=ParseMode.HTML, reply_markup=reply_markup
    )


async def callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data or ""

    if data == "back":
        context.user_data.pop("pending_url", None)
        await edit_menu_message(query, menu_caption(), reply_markup=main_keyboard())
        return

    if data.startswith("cat:"):
        key = data.split(":", 1)[1]
        title, description = CATEGORIES.get(key, ("Menu", ""))
        if key == "Owner" and (not query.from_user or query.from_user.id not in ADMIN_IDS):
            await query.answer("⛔ Menu Owner khusus admin.", show_alert=True)
            return
        if key == "Downloader":
            await edit_menu_message(
                query,
                f"<b>{title}</b>\n\n{description}\n\nKirim tautan untuk mulai.",
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton("⬅️ Menu", callback_data="back")
                ]]),
            )
        else:
            await edit_menu_message(
                query,
                f"<b>{title}</b>\n\n{description}\n\n<i>Subfitur kategori ini belum tersedia.</i>",
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton("⬅️ Menu", callback_data="back")
                ]]),
            )
        return

    if data == "donate":
        await edit_menu_message(
            query,
            "Terima kasih atas dukungannya untuk ECLIPSE! 💜",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("⬅️ Menu", callback_data="back")
            ]]),
        )
        return

    if data.startswith("dl:"):
        mode = data.split(":", 1)[1]
        url = context.user_data.get("pending_url")
        if mode not in {"auto", "video", "audio", "document"} or not url or not valid_url(url):
            await query.edit_message_text("Tautan tidak ditemukan. Kirim ulang tautannya.")
            return

        await query.edit_message_text("⏳ Sedang mengunduh media...")
        folder = tempfile.mkdtemp(prefix="eclipse_")
        try:
            actual_mode = "audio" if mode == "audio" else "video"
            path, info = await asyncio.to_thread(download_media, url, actual_mode, folder)
            size = path.stat().st_size
            if size > MAX_DOWNLOAD_BYTES:
                raise RuntimeError(f"Melebihi batas unduhan {MAX_DOWNLOAD_MB} MB.")
            if size > MAX_UPLOAD_BYTES:
                raise RuntimeError(
                    f"Ukuran file {size / 1048576:.1f} MB, melewati batas upload "
                    f"{MAX_UPLOAD_MB} MB. Upload besar memerlukan Local Bot API Server."
                )
            caption = f"{(info.get('title') or 'Media')[:800]}\nECLIPSE v3.0.0"
            with path.open("rb") as media:
                if mode == "audio":
                    await context.bot.send_audio(
                        query.message.chat_id, audio=media, caption=caption
                    )
                elif mode == "document":
                    await context.bot.send_document(
                        query.message.chat_id, document=media, caption=caption
                    )
                else:
                    await context.bot.send_video(
                        query.message.chat_id, video=media, caption=caption,
                        supports_streaming=True,
                    )
            await query.message.reply_text("✅ Selesai.", reply_markup=main_keyboard())
        except Exception as exc:
            log.exception("Download/send failed")
            await query.message.reply_text(
                f"❌ Gagal: {str(exc)[:600]}", reply_markup=main_keyboard()
            )
        finally:
            shutil.rmtree(folder, ignore_errors=True)
            context.user_data.pop("pending_url", None)

async def on_error(update, context):
    log.exception("Bot error", exc_info=context.error)

def main():
    if not TOKEN:
        raise RuntimeError("BOT_TOKEN belum diatur pada Railway Variables.")
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("menu", menu))
    app.add_handler(CommandHandler("admin", admin_status))
    app.add_handler(CallbackQueryHandler(callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, receive_link))
    app.add_error_handler(on_error)
    log.info("ECLIPSE V3 started")
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
