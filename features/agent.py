"""
agent.py — intent classifier lokal + fuzzy + sinonim + memory.
jalan tanpa API. LLM cuma dipakai kalau dia sendiri yang butuh.
"""
import re
import os
import json
import difflib
import time

from features import cheat, build, re as re_tool

try:
    from features import crack
except ImportError:
    crack = None

# ---------------------------------------------------------------- memory ----

MEM_DIR = "out"
MEM_FILE = os.path.join(MEM_DIR, "agent_memory.json")
MEM_MAX = 200


def _load_mem():
    try:
        with open(MEM_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _save_mem(mem):
    try:
        os.makedirs(MEM_DIR, exist_ok=True)
        with open(MEM_FILE, "w", encoding="utf-8") as f:
            json.dump(mem, f, ensure_ascii=False)
    except Exception:
        pass


def remember(uid, role, text):
    """simpan 1 turn percakapan per user (ringkas)."""
    if not uid:
        return
    mem = _load_mem()
    key = str(uid)
    arr = mem.get(key, [])
    arr.append({"r": role, "t": str(text)[:300], "ts": int(time.time())})
    mem[key] = arr[-MEM_MAX:]
    _save_mem(mem)


def recall(uid, n=6):
    """ambil n turn terakhir user."""
    if not uid:
        return []
    mem = _load_mem()
    return mem.get(str(uid), [])[-n:]


def memory_text(uid, n=6):
    turns = recall(uid, n)
    if not turns:
        return ""
    lines = []
    for t in turns:
        who = "user" if t.get("r") == "u" else "bot"
        lines.append(f"{who}: {t.get('t')}")
    return "\n".join(lines)


# --------------------------------------------------------------- sinonim ----

SYN = {
    "bikin":    r"(bikin|buat|buatkan|bikinin|ciptain|create|generate|scaffold|susun|rakit|bikinlah|tolong bikin|tolong buat|mau bikin|pengen bikin|ingin bikin)",
    "bot":      r"(bot|chatbot|telegram bot|tg bot|discord bot|bot telegram|bot discord)",
    "website":  r"(website|web|landing ?page|landing|html|site|situs|halaman web|webpage)",
    "flask":    r"(flask|api|webapp|web app|backend|server web|rest api)",
    "aplikasi": r"(aplikasi|app|program|software|tools|tool)",
    "crack":    r"(crack|cracking|bajak|membajak|bypass|lewati|unlock|buka kunci|patch|patching|keygen|lisensi|license|serial|aktivasi|register)",
    "cheat":    r"(cheat|cheats|hack|hacking|aimbot|wallhack|speed ?hack|auto headshot|auto aim|esp|mod menu|trainer|inject)",
    "game":     r"(game|free ?fire|ff|pubg|mobile legends|mlbb|ml|valorant|gta|minecraft|roblox|dll|android|apk)",
    "scan":     r"(scan|scanning|search|cari|carikan|nemuin|temukan|find|detect|cek)",
    "pattern":  r"(pattern|pola|signature|sig|byte|bytes|offset|memory|memori)",
    "strings":  r"(strings|string|teks|text dalam file|baca teks)",
    "disasm":   r"(disasm|disassemble|disassembly|objdump|bongkar|reverse|reverse engineering|re|analisa biner|analisa binary)",
    "info":     r"(info|informasi|header|cek file|cek binary|identifikasi|file type|jenis file)",
    "symbols":  r"(symbol|symbols|simbol|export|import|fungsi|function list)",
    "tolong":   r"(tolong|please|pls|plz|dong|ya|kak|bang|bro|min|bantu|bantuin|help|bisa|bisakah|mau|pengen|ingin)",
}

# --------------------------------------------------------------- intents ----

INTENTS = [
    ("build_bot",   rf"\b{SYN['bikin']}\b.*\b{SYN['bot']}\b"),
    ("build_web",   rf"\b{SYN['bikin']}\b.*\b{SYN['website']}\b"),
    ("build_flask", rf"\b{SYN['bikin']}\b.*\b{SYN['flask']}\b"),
    ("build_app",   rf"\b{SYN['bikin']}\b.*\b{SYN['aplikasi']}\b"),

    ("cheat_scan",  rf"\b{SYN['scan']}\b.*\b{SYN['pattern']}\b"),
    ("cheat_train", rf"\b{SYN['bikin']}\b.*\b{SYN['cheat']}\b"),
    ("cheat_free",  rf"\b{SYN['cheat']}\b.*\b{SYN['game']}\b"),

    ("re_strings",  rf"\b{SYN['strings']}\b"),
    ("re_disasm",   rf"\b{SYN['disasm']}\b"),
    ("re_info",     rf"\b{SYN['info']}\b.*\b(binary|elf|exe|apk|file)\b"),
    ("re_symbols",  rf"\b{SYN['symbols']}\b"),

    ("crack",       rf"\b{SYN['crack']}\b"),
]

# kata kunci buat fuzzy — kalau regex gagal, cocokin ke ini
KEYWORDS = {
    "build_bot":   ["bikin bot", "buat bot", "bikin telegram bot", "bikin discord bot", "buatkan bot", "scaffold bot"],
    "build_web":   ["bikin website", "buat website", "bikin landing page", "buat landing page", "bikin html", "buatkan web"],
    "build_flask": ["bikin flask", "buat flask", "bikin api", "buat api", "bikin webapp"],
    "build_app":   ["bikin aplikasi", "buat aplikasi", "bikin app", "buat program"],
    "cheat_scan":  ["scan pattern", "cari pattern", "scan memory", "cari offset", "scan file"],
    "cheat_train": ["bikin trainer", "buat trainer", "bikin cheat", "buat script cheat", "generate trainer"],
    "cheat_free":  ["cheat game", "cheat free fire", "hack game", "cheat pubg", "cheat mobile legends"],
    "re_strings":  ["re strings", "lihat strings", "baca strings", "string file"],
    "re_disasm":   ["disasm file", "disassemble", "objdump", "reverse binary", "bongkar binary"],
    "re_info":     ["info file", "cek binary", "info elf", "header file"],
    "re_symbols":  ["lihat symbols", "cek symbols", "export symbol", "import symbol"],
    "crack":       ["crack file", "bajak aplikasi", "bypass lisensi", "hilangin lisensi", "unlock license", "patch license", "keygen"],
}

# normalisasi slang/typo umum
TYPO_MAP = {
    "bkn": "bikin", "bikn": "bikin", "buatkn": "buatkan", "bikinin": "bikinin",
    "crak": "crack", "crackk": "crack", "lisensy": "lisensi", "licence": "lisensi",
    "wbsite": "website", "websit": "website", "landingpage": "landing page",
    "cheat": "cheat", "chit": "cheat", "gme": "game",
    "tolong": "tolong", "tlg": "tolong", "plis": "tolong", "pls": "tolong",
    "strngs": "strings", "disas": "disasm", "disasm": "disasm",
}


def _normalize(text: str) -> str:
    t = text.strip().lower()
    words = re.findall(r"[a-zA-Z0-9_\-]+|\S", t)
    out = []
    for w in words:
        out.append(TYPO_MAP.get(w, w))
    return " ".join(out)


def _classify_regex(t: str):
    for name, pat in INTENTS:
        if re.search(pat, t, re.I):
            return name
    return None


def _classify_fuzzy(t: str):
    """cocokin ke KEYWORDS pakai SequenceMatcher — tahan typo & kalimat beda."""
    if len(t) < 4:
        return None
    best_name, best_score = None, 0.0
    for name, phrases in KEYWORDS.items():
        for p in phrases:
            score = difflib.SequenceMatcher(None, t, p).ratio()
            # bonus kalau salah satu kata kunci muncul literal
            if p.split()[0] in t:
                score += 0.15
            if score > best_score:
                best_score, best_name = score, name
    if best_score >= 0.62:
        return best_name
    return None


def _classify(t: str):
    n = _normalize(t)
    hit = _classify_regex(n)
    if hit:
        return hit
    return _classify_fuzzy(n)


# --------------------------------------------------------------- extract ----

def _extract_name(text: str) -> str:
    m = re.search(r"\b(?:nama(?:nya)?|dengan nama|bernama|named|called)\s+([\w\-]+)", text, re.I)
    if m:
        return m.group(1)
    words = re.findall(r"[a-zA-Z][\w\-]+", text)
    skip = {"tolong", "bikin", "buat", "buatkan", "bikinin", "ciptain", "create",
            "generate", "scaffold", "dong", "ya", "kak", "bang", "bro", "min",
            "aku", "saya", "mau", "pengen", "ingin", "bisa", "bisakah", "bantu",
            "bantuin", "bot", "website", "web", "landing", "page", "html", "site",
            "situs", "app", "aplikasi", "program", "flask", "api", "webapp",
            "telegram", "discord", "tg", "landingpage", "halaman", "webpage",
            "backend", "server", "rest", "software", "tools", "tool"}
    for w in reversed(words):
        if w.lower() not in skip and len(w) > 1:
            return w.lower()
    return "project"


def _extract_path(text: str) -> str:
    m = re.search(r"(/[\w./\-]+)", text)
    return m.group(1) if m else ""


def _extract_pattern(text: str) -> str:
    m = re.search(r"((?:[0-9a-fA-F]{2}|\?\?)(?:\s+(?:[0-9a-fA-F]{2}|\?\?)){2,})", text)
    return m.group(1) if m else ""


def _extract_offset(text: str) -> str:
    m = re.search(r"\b(0x[0-9a-fA-F]+)\b", text)
    return m.group(1) if m else "0x0"


# ---------------------------------------------------------------- runner ----

HELP_TEXT = (
    "aku bisa bantu ini:\n"
    "• <b>bikin</b> — bot telegram, discord, website, flask app\n"
    "• <b>crack</b> — analisa lisensi (.sh/.elf/.apk/.exe)\n"
    "• <b>cheat</b> — scan pattern, generate trainer\n"
    "• <b>re</b> — strings, disasm, info, symbols binary\n\n"
    "ngomong aja bebas, contoh:\n"
    "• \"tolong bikin website landing page buat portfolio\"\n"
    "• \"crack file /path/app.sh dong\"\n"
    "• \"cari pattern 48 8B 05 ?? ?? di /bin/ls\"\n"
    "• \"disasm /bin/ls\""
)


def run(text: str, uid=None):
    """
    classify kalimat bebas -> panggil tool -> return str/dict.
    return None kalau bukan urusan tool (biar LLM yang jawab).
    """
    if not text or not text.strip():
        return None

    intent = _classify(text)
    if not intent:
        return None

    if uid:
        remember(uid, "u", text)

    res = None

    if intent == "build_bot":
        res = build.build_app(f"bikin bot {_extract_name(text)}")
    elif intent == "build_web":
        res = build.build_app(f"bikin website {_extract_name(text)}")
    elif intent == "build_flask":
        res = build.build_app(f"bikin flask {_extract_name(text)}")
    elif intent == "build_app":
        res = {"text": ("aku bisa scaffold: telegram bot, discord bot, "
                        "website, atau flask app.\ncontoh:\n"
                        "• `bikin website landingpage`\n"
                        "• `bikin bot mybot`\n"
                        "• `bikin flask api`")}

    elif intent == "cheat_scan":
        path = _extract_path(text)
        pat = _extract_pattern(text)
        if not path or not pat:
            res = ("kasih path file + pattern hex-nya.\n"
                   "contoh: `cheat scan /path/file 48 8B 05 ?? ?? ?? ?? 48 85 C0`")
        else:
            res = cheat.cheat_scan(f"cheat scan {path} {pat}")

    elif intent == "cheat_train":
        path = _extract_path(text)
        pat = _extract_pattern(text)
        off = _extract_offset(text)
        if not path or not pat:
            res = ("butuh path file + pattern + offset.\n"
                   "contoh: `cheat trainer /bin/ls 7f 45 4c 46 0x100`")
        else:
            res = cheat.cheat_scan(f"cheat trainer {path} {pat} {off}")

    elif intent == "cheat_free":
        res = ("untuk cheat game (free fire, pubg, dll) aku nggak bisa langsung "
               "inject ke game-nya — game jalan di perangkat lain dan butuh "
               "root/adb/frida.\n\n"
               "yang bisa aku bantu:\n"
               "• scan pattern di file .so / binary (`cheat scan <file> <pattern>`)\n"
               "• generate trainer script (`cheat trainer ...`)\n"
               "• jelasin offset / cara memory-nya kerja\n\n"
               "kirim file `.so` atau binary-nya ke sini dulu.")

    elif intent == "re_strings":
        path = _extract_path(text)
        res = re_tool.re_cmd(f"re strings {path}") if path else \
            "kasih path file-nya. contoh: `re strings /bin/ls`"
    elif intent == "re_disasm":
        path = _extract_path(text)
        res = re_tool.re_cmd(f"re disasm {path}") if path else \
            "kasih path file-nya. contoh: `re disasm /bin/ls`"
    elif intent == "re_info":
        path = _extract_path(text)
        res = re_tool.re_cmd(f"re info {path}") if path else \
            "kasih path file-nya. contoh: `re info /bin/ls`"
    elif intent == "re_symbols":
        path = _extract_path(text)
        res = re_tool.re_cmd(f"re symbols {path}") if path else \
            "kasih path file-nya. contoh: `re symbols /bin/ls`"

    elif intent == "crack":
        if crack and hasattr(crack, "handle"):
            res = crack.handle(text)
        else:
            res = ("aku bisa analisa lisensi di file (.sh/.elf/.apk/.exe) — "
                   "kirim file-nya dulu atau tulis path-nya: `crack /path/file`")

    if res and uid:
        txt = res.get("text") if isinstance(res, dict) else res
        remember(uid, "b", txt)

    return res
