"""
router.py — arahin pesan user ke tool yang tepat.
urutan: prefix ketat -> agent kalimat bebas (dengan memory) -> None.
"""
from features import cheat, build, re, agent

try:
    from features import crack
except ImportError:
    crack = None

INTENTS = [
    ("cheat", ("cheat ", "aimbot ", "wallhack ", "speed hack ",
               "memory scan ", "pattern scan ")),
    ("build", ("bikin ", "buat ", "scaffold ")),
    ("re",    ("re ", "reverse ", "disasm ", "strings ", "readelf ", "objdump ")),
    ("crack", ("crack ", "bajak ", "keygen ", "patch ",
               "license ", "lisensi ", "bypass license ")),
]


def _match(text, prefixes):
    return text.strip().lower().startswith(prefixes)


def dispatch(text: str, uid=None):
    if not text or not text.strip():
        return None

    # 1) prefix ketat
    for name, prefixes in INTENTS:
        if not _match(text, prefixes):
            continue
        if name == "cheat":
            return cheat.cheat_scan(text)
        if name == "build":
            return build.build_app(text)
        if name == "re":
            return re.re_cmd(text)
        if name == "crack":
            if crack and hasattr(crack, "handle"):
                return crack.handle(text)
            return {"text": "crack.py belum punya fungsi `handle` — sesuaikan router."}

    # 2) agent — kalimat bebas + memory
    try:
        res = agent.run(text, uid=uid)
        if res:
            return res
    except Exception:
        pass

    # 3) bukan urusan tool — biar Gemini/ai chain yang jawab
    return None
