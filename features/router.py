"""
router.py — arahin pesan user ke tool yang tepat.
keyword ketat: harus di AWAL pesan, biar chat biasa nggak kena.
hasil bisa str atau dict {text, file}.
"""
from features import cheat, build, re

try:
    from features import crack
except ImportError:
    crack = None

INTENTS = [
    ("cheat", (
        "cheat ", "aimbot ", "wallhack ", "speed hack ",
        "memory scan ", "pattern scan ",
    )),
    ("build", (
        "bikin ", "buat ", "scaffold ",
    )),
    ("re", (
        "re ", "reverse ", "disasm ", "strings ", "readelf ", "objdump ",
    )),
    ("crack", (
        "crack ", "bajak ", "keygen ", "patch ",
        "license ", "lisensi ", "bypass license ",
    )),
]


def _match(text: str, prefixes: tuple) -> bool:
    t = text.strip().lower()
    return t.startswith(prefixes)


def dispatch(text: str):
    if not text or not text.strip():
        return None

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

    return None
