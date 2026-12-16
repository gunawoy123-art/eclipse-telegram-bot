"""
agent.py — memory (ingetan per user) + intent classifier fuzzy.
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
    if not uid:
        return
    mem = _load_mem()
    key = str(uid)
    arr = mem.get(key, [])
    arr.append({"r": role, "t": str(text)[:300], "ts": int(time.time())})
    mem[key] = arr[-MEM_MAX:]
    _save_mem(mem)


def recall(uid, n=6):
    if not uid:
        return []
    mem = _load_mem()
    return mem.get(str(uid), [])[-n:]


KEYWORDS = {
    "build_bot":   ["bikin bot", "buat bot", "bikin telegram bot", "bikin discord bot"],
    "build_web":   ["bikin website", "buat website", "bikin landing page", "buat landing page"],
    "build_flask": ["bikin flask", "buat flask", "bikin api", "buat api"],
    "cheat_scan":  ["scan pattern", "cari pattern", "scan memory", "cari offset"],
    "cheat_train": ["bikin trainer", "buat trainer", "bikin cheat", "generate trainer"],
    "cheat_free":  ["cheat game", "cheat free fire", "hack game", "cheat pubg"],
    "re_strings":  ["re strings", "lihat strings", "baca strings"],
    "re_disasm":   ["disasm file", "disassemble", "objdump", "reverse binary"],
    "re_info":     ["info file", "cek binary", "info elf"],
    "crack":       ["crack file", "bajak aplikasi", "bypass lisensi", "unlock license"],
}


def _classify_fuzzy(t: str):
    if len(t) < 4:
        return None
    best_name, best_score = None, 0.0
    for name, phrases in KEYWORDS.items():
        for p in phrases:
            score = difflib.SequenceMatcher(None, t, p).ratio()
            if p.split()[0] in t:
                score += 0.15
            if score > best_score:
                best_score, best_name = score, name
    return best_name if best_score >= 0.62 else None


def _extract_name(text: str) -> str:
    m = re.search(r"\b(?:nama(?:nya)?|dengan nama|bernama)\s+([\w\-]+)", text, re.I)
    if m:
        return m.group(1)
    words = re.findall(r"[a-zA-Z][\w\-]+", text)
    skip = {"tolong", "bikin", "buat", "buatkan", "dong", "ya", "aku", "saya",
            "mau", "ingin", "bot", "website", "web", "app", "aplikasi", "flask",
            "telegram", "discord", "landing", "page", "html", "program"}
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


def run(text: str, uid=None):
    if not text or not text.strip():
        return None
    low = text.lower()
    intent = _classify_fuzzy(low)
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
    elif intent == "cheat_scan":
        path, pat = _extract_path(text), _extract_pattern(text)
        res = cheat.cheat_scan(f"cheat scan {path} {pat}") if path and pat else \
            "butuh path + pattern. contoh: `cheat scan /bin/ls 7f 45 4c 46`"
    elif intent == "cheat_train":
        path, pat, off = _extract_path(text), _extract_pattern(text), _extract_offset(text)
        res = cheat.cheat_scan(f"cheat trainer {path} {pat} {off}") if path and pat else \
            "butuh path + pattern + offset. contoh: `cheat trainer /bin/ls 7f 45 4c 46 0x100`"
    elif intent == "cheat_free":
        res = cheat.cheat_generate(text)
    elif intent == "re_strings":
        path = _extract_path(text)
        res = re_tool.re_cmd(f"re strings {path}") if path else "kasih path file"
    elif intent == "re_disasm":
        path = _extract_path(text)
        res = re_tool.re_cmd(f"re disasm {path}") if path else "kasih path file"
    elif intent == "re_info":
        path = _extract_path(text)
        res = re_tool.re_cmd(f"re info {path}") if path else "kasih path file"
    elif intent == "crack":
        if crack and hasattr(crack, "handle"):
            res = crack.handle(text)
        else:
            res = "kirim file atau tulis path: `crack /path/file`"
    return res
