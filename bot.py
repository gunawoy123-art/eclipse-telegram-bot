import asyncio
import logging
import os
import re
import tempfile
from pathlib import Path
from urllib.parse import urlparse

import yt_dlp
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application, CallbackQueryHandler, CommandHandler,
    ContextTypes, MessageHandler, filters
)

TOKEN = os.getenv("BOT_TOKEN")
MAX_FILE_BYTES = 45 * 1024 * 1024
ALLOWED_HOSTS = {
    "youtube.com", "www.youtube.com", "youtu.be", "m.youtube.com",
    "tiktok.com", "www.tiktok.com", "vm.tiktok.com",
    "instagram.com", "www.instagram.com",
    "facebook.com", "www.facebook.com", "fb.watch", "m.facebook.com",
}
URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    level=logging.INFO,
)
log = logging.getLogger("eclipse-bot")


def main_menu():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("Downloader", callback_data="menu_download"),
         InlineKeyboardButton("Bantuan", callback_data="menu_help")],
        [InlineKeyboardButton("Tentang bot", callback_data="menu_about")],
    ])


def download_menu(url):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("Video", callback_data=f"get:video:{url}")],
        [InlineKeyboardButton("Audio", callback_data=f"get:audio:{url}")],
        [InlineKeyboardButton("Batal", callback_data="cancel")],
    ])


def valid_url(url):
    try:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        return parsed.scheme in ("http", "https") and host in ALLOWED_HOSTS
    except Exception:
        return False


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "ECLIPSE DOWNLOADER\n\nKirim tautan publik dari TikTok, YouTube, "
        "Instagram, atau Facebook untuk memulai.",
        reply_markup=main_menu(),
    )


async def menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Menu utama:", reply_markup=main_menu())


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text or ""
    match = URL_RE.search(text)
    if not match:
        await update.message.reply_text(
            "Kirim tautan publik dari platform yang didukung.",
            reply_markup=main_menu(),
        )
        return

    url = match.group(0).rstrip(".,!?) ]}")
    if not valid_url(url):
        await update.message.reply_text("Tautan tidak didukung atau formatnya tidak valid.")
        return

    await update.message.reply_text(
        "Pilih format unduhan:",
        reply_markup=download_menu(url),
    )


def run_download(url, mode, folder):
    output = str(Path(folder) / "%(title).80s.%(ext)s")
    if mode == "audio":
        opts = {
            "format": "bestaudio/best",
            "outtmpl": output,
            "noplaylist": True,
            "quiet": True,
            "no_warnings": True,
            "max_filesize": MAX_FILE_BYTES,
        }
    else:
        opts = {
            "format": "best[height<=720][ext=mp4]/best[height<=720]/best",
            "outtmpl": output,
            "noplaylist": True,
            "quiet": True,
            "no_warnings": True,
            "max_filesize": MAX_FILE_BYTES,
            "merge_output_format": "mp4",
        }

    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)
        filename = Path(ydl.prepare_filename(info))
        if not filename.exists():
            candidates = list(Path(folder).glob("*"))
            if not candidates:
                raise RuntimeError("File hasil unduhan tidak ditemukan.")
            filename = candidates[0]
        return filename, info.get("title", "Unduhan")


async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data or ""

    if data == "menu_download":
        await query.edit_message_text(
            "Kirim tautan publik TikTok, YouTube, Instagram, atau Facebook."
        )
        return
    if data == "menu_help":
        await query.edit_message_text(
            "Cara pakai:\n1. Kirim tautan publik.\n2. Pilih Video atau Audio.\n"
            "3. Tunggu proses selesai.\n\nHanya unduh konten yang kamu miliki "
            "atau yang memang diizinkan untuk diunduh.",
            reply_markup=main_menu(),
        )
        return
    if data == "menu_about":
        await query.edit_message_text(
            "ECLIPSE Downloader\nBot unduhan untuk tautan publik dari platform yang didukung.",
            reply_markup=main_menu(),
        )
        return
    if data == "cancel":
        await query.edit_message_text("Unduhan dibatalkan.", reply_markup=main_menu())
        return
    if not data.startswith("get:"):
        return

    try:
        _, mode, url = data.split(":", 2)
    except ValueError:
        await query.edit_message_text("Permintaan tidak valid.")
        return

    if mode not in ("video", "audio") or not valid_url(url):
        await query.edit_message_text("Tautan atau format tidak valid.")
        return

    await query.edit_message_text("Sedang memproses tautan. Mohon tunggu...")
    temp_dir = tempfile.mkdtemp(prefix="eclipse_")
    try:
        path, title = await asyncio.to_thread(run_download, url, mode, temp_dir)
        if not path.exists() or path.stat().st_size > MAX_FILE_BYTES:
            raise RuntimeError("Ukuran file melebihi batas Telegram bot (45 MB).")

        caption = f"{title[:900]}\nDikirim oleh ECLIPSE"
        with path.open("rb") as file_obj:
            if mode == "audio":
                await context.bot.send_audio(
                    chat_id=query.message.chat_id,
                    audio=file_obj,
                    caption=caption,
                    title=title[:64],
                )
            else:
                await context.bot.send_video(
                    chat_id=query.message.chat_id,
                    video=file_obj,
                    caption=caption,
                    supports_streaming=True,
                )
        await query.message.reply_text("Selesai.", reply_markup=main_menu())
    except Exception as exc:
        log.exception("Download gagal")
        message = str(exc)
        if len(message) > 500:
            message = message[:500]
        await query.message.reply_text(
            f"Download gagal: {message}\n\nCoba tautan lain atau kualitas lebih rendah.",
            reply_markup=main_menu(),
        )
    finally:
        for item in Path(temp_dir).glob("*"):
            try:
                item.unlink()
            except OSError:
                pass
        try:
            Path(temp_dir).rmdir()
        except OSError:
            pass


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE):
    log.exception("Unhandled bot error", exc_info=context.error)


def main():
    if not TOKEN:
        raise RuntimeError("Environment variable BOT_TOKEN belum diatur.")

    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("menu", menu))
    app.add_handler(CallbackQueryHandler(handle_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    app.add_error_handler(error_handler)
    log.info("ECLIPSE bot started.")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
