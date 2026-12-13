import os

from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))


def _ids(raw: str) -> set:
    out = set()
    for part in raw.replace(" ", "").split(","):
        if part.lstrip("-").isdigit():
            out.add(int(part))
    return out


BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip()
OWNER_IDS = _ids(os.environ.get("OWNER_IDS", ""))
OWNER_USERNAME = os.environ.get("OWNER_USERNAME", "").strip().lstrip("@")
GROUP_URL = os.environ.get("GROUP_URL", "").strip()
DONATE_URL = os.environ.get("DONATE_URL", "").strip()
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "").strip()
AI_MODEL = os.environ.get("AI_MODEL", "claude-sonnet-5-5").strip()
BUTTON_STYLES = os.environ.get("BUTTON_STYLES", "1") != "0"

_db = os.environ.get("DB_PATH", "data/bot.db")
DB_PATH = _db if os.path.isabs(_db) else os.path.join(BASE_DIR, _db)
BANNER_PATH = os.path.join(BASE_DIR, "assets", "banner.mp4")

TZ_NAME = "Asia/Jakarta"
FREE_LIMIT = 10
START_EXP = 1000
DAILY_LIMIT_BONUS = 5
DAILY_EXP_BONUS = 100
EXP_PER_LIMIT = 200
MAX_UPLOAD_BYTES = 50 * 1024 * 1024
MAX_MEDIA_BYTES = 10 * 1024 * 1024
CAPTION_LIMIT = 1000  # batas aman caption Telegram (1024)
