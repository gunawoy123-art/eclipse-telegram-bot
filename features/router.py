"""
router.py — urutan:
  1) cheat / aimbot / wallhack     -> cheat.handle()
  2) crack / bajak / lisensi       -> crack.handle()
  3) prefix ketat (bikin/re)
  4) agent kalimat bebas (fuzzy + memory)
  5) None -> lanjut DeepSeek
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

INTENTS = [
    ("build", ("bikin ", "buat ", "scaffold ")),
    ("re",    ("re ", "reverse ", "disasm ", "strings ", "readelf ", "objdump ")),
]


def _match(text, prefixes):
    return text.strip().lower().startswith(prefixes)


def dispatch(text: str, uid=None):
    if not text or not text.strip():
        return None

    if CHEAT_RE.search(text):
        try:
            return cheat.handle(text)
        except Exception as e:
            return {"text": f"cheat error: {e}"}

    if CRACK_RE.search(text):
        try:
            if crack and hasattr(crack, "handle"):
                return crack.handle(text)
            return {"text": "crack.py belum terpasang / belum punya `handle`."}
        except Exception as e:
            return {"text": f"crack error: {e}"}

    for name, prefixes in INTENTS:
        if not _match(text, prefixes):
            continue
        if name == "build":
            return build.build_app(text)
        if name == "re":
            return re_tool.re_cmd(text)

    try:
        res = agent.run(text, uid=uid)
        if res:
            return res
    except Exception:
        pass

    return None
