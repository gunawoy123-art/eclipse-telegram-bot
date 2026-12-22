"""
router.py — urutan:
  1) cheat / aimbot / wallhack     -> cheat.handle()
  2) crack / bajak / lisensi       -> crack.handle()
  3) build (wajib ada jenis proyek) -> build.build_app()
  4) re (disasm/strings/dll)       -> re.re_cmd()
  5) agent kalimat bebas (fuzzy + memory)
  6) None -> lanjut AI chat
"""
import re

from features import cheat, build, re as re_tool, agent

try:
    from features import crack
except ImportError:
    crack = None

CHEAT_RE = re.compile(
    r"\b(cheat|cheats|hack|aimbot|wallhack|speed ?hack|mod menu|esp|inject)\b",
    re.I,
)

CRACK_RE = re.compile(
    r"\b(crack|bajak|membajak|bypass|keygen|lisensi|license|serial|aktivasi|patch|unlock)\b",
    re.I,
)

BUILD_RE = re.compile(
    r"\b(bikin|buat|buatkan|bikinin|scaffold|create|generate)\b"
    r".*\b(bot|telegram|discord|website|web|landing|html|site|situs|"
    r"flask|api|webapp|backend|app|aplikasi|program)\b",
    re.I,
)

RE_PREFIX = ("re ", "reverse ", "disasm ", "strings ", "readelf ", "objdump ")


def _is_command(text: str) -> bool:
    t = (text or "").strip()
    return t.startswith("/") or t.startswith(".")


def dispatch(text: str, uid=None):
    if not text or not text.strip():
        return None
    if _is_command(text):
        return None

    # 1) cheat
    if CHEAT_RE.search(text):
        try:
            return cheat.handle(text)
        except Exception as e:
            return {"text": f"cheat error: {e}"}

    # 2) crack
    if CRACK_RE.search(text):
        try:
            if crack and hasattr(crack, "handle"):
                return crack.handle(text)
            return {"text": "crack.py belum terpasang / belum punya `handle`."}
        except Exception as e:
            return {"text": f"crack error: {e}"}

    # 3) build — wajib ada kata jenis proyek (bot/website/flask/dll)
    if BUILD_RE.search(text):
        # pastikan format buat build_app: "bikin <jenis> <nama>"
        low = text.lower()
        name_m = re.search(r"\b(?:nama(?:nya)?|bernama|named)\s+([\w\-]+)", text, re.I)
        name = name_m.group(1) if name_m else "project"
        if re.search(r"\b(bot|telegram)\b", low):
            kind = "bot"
        elif re.search(r"\bdiscord\b", low):
            kind = "discord"
        elif re.search(r"\b(flask|api|webapp|backend)\b", low):
            kind = "flask"
        elif re.search(r"\b(website|web|landing|html|site|situs)\b", low):
            kind = "website"
        else:
            return {"text": ("aku bisa scaffold: telegram bot, discord bot, "
                             "website, atau flask app.\ncontoh: `bikin website landingpage`")}
        return build.build_app("bikin %s %s" % (kind, name))

    # 4) re
    if text.strip().lower().startswith(RE_PREFIX):
        return re_tool.re_cmd(text)

    # 5) agent fuzzy
    try:
        res = agent.run(text, uid=uid)
        if res:
            return res
    except Exception:
        pass

    return None