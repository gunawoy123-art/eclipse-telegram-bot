# ECLIPSE Telegram Bot V3 - Reviewed

## Status
- Python syntax checked.
- Menu video and inline navigation supported.
- Downloader uses yt-dlp for public URLs on supported extractors.
- Admin ID `7948727312` is included in the internal admin allowlist.

## Important limitations
- A platform being listed does not guarantee every URL works. Extractor support changes; private, login-only, paid, DRM-protected, age-restricted, or region-restricted media may fail.
- AI, Fun, Game, Groups, Internet, Main, Maker, Sticker, Tools, and User are menu placeholders unless separately implemented. Do not advertise them as working features yet.
- Standard Telegram Bot API upload is capped by the configured `MAX_UPLOAD_MB` default (49 MB). Increasing the variable alone does not bypass Telegram's API limit.
- Downloads are limited by `MAX_DOWNLOAD_MB` (default 1500 MB), available Railway disk, memory, timeout, and platform constraints.

## Railway
Set `BOT_TOKEN` in Railway Variables. Optional variables: `ADMIN_IDS`, `OWNER_USERNAME`, `OWNER_URL`, `JOIN_URL`, `MAX_DOWNLOAD_MB`, `MAX_UPLOAD_MB`.
Start command is supplied by Procfile: `worker: python bot.py`.

## Install
Upload `bot.py`, `requirements.txt`, `Procfile`, `README.md`, and `menu_video.mp4` to the GitHub repository root, then redeploy Railway.
