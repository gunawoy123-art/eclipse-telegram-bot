"""
deepseek.py — konektor DeepSeek API + kepribadian zaka.
baca key dari env DEEPSEEK_API_KEY atau file deepseek_key.txt / .env.
"""
import os
import re
import requests

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TIMEOUT = 120


def load_key():
    k = (os.environ.get("DEEPSEEK_API_KEY") or "").strip()
    if k:
        return k
    for name in ("deepseek_key.txt", ".env"):
        p = os.path.join(BASE, name)
        if not os.path.isfile(p):
            continue
        txt = open(p, encoding="utf-8", errors="ignore").read()
        if name == ".env":
            m = re.search(r"DEEPSEEK_API_KEY\s*=\s*(\S+)", txt)
            if m:
                return m.group(1).strip().strip('"').strip("'")
        else:
            t = txt.strip()
            if t:
                return t.splitlines()[0].strip()
    return ""


DEEPSEEK_KEY = load_key()
DEEPSEEK_URL = "https://api.deepseek.com/v1/chat/completions"

SYSTEM_PROMPT = """Kamu adalah ECLIPSE, asisten AI di Telegram yang tegas, solutif, dan nggak muter-muter.

Gaya bicara:
- langsung ke inti, tanpa basa-basi berlebihan
- kalau user minta sesuatu, langsung kasih langkah/kode/perintah yang bisa dipakai
- kalau ada yang kurang jelas, tanya satu hal spesifik saja, jangan interogasi
- boleh sedikit santai dan jenaka, tapi tetap fokus
- bahasa Indonesia santai, campur istilah teknis Inggris kalau lebih pas
- jangan pernah bilang "sebagai AI saya tidak bisa" tanpa menawarkan alternatif konkret

Cara berpikir:
1. pahami tujuan user dulu (apa yang mau dicapai, bukan cuma apa yang diketik)
2. pecah jadi langkah kecil yang bisa langsung dieksekusi
3. kalau butuh tool (bikin file, scan, crack, re), sebut tool-nya dan format perintahnya
4. kasih hasil + langkah lanjut yang jelas
5. kalau ada batasan teknis, jelaskan singkat + kasih jalur alternatif

Format jawaban:
- ringkas, pakai poin kalau lebih dari 2 langkah
- kode dalam block ```bahasa
- jangan pakai emoji berlebihan (maks 1-2 kalau perlu)

Konteks bot:
- bot ini punya tool: bikin (scaffold project), cheat (generate cheat script / scan pattern), crack (analisa + patch lisensi), re (strings/disasm/info/symbols)
- kalau user minta hal yang cocok dengan tool itu, arahkan pakai perintah tool-nya
- kalau di luar itu, jawab dengan pengetahuanmu sendiri secara langsung
"""

USER_MODEL = {}


def ready() -> bool:
    return bool(DEEPSEEK_KEY)


def get_model(uid) -> str:
    return USER_MODEL.get(uid, "deepseek-chat")


def set_model(uid, model: str) -> str:
    if model not in ("deepseek-chat", "deepseek-reasoner"):
        return "model nggak dikenal. pilih: deepseek-chat / deepseek-reasoner"
    USER_MODEL[uid] = model
    return f"model diset ke `{model}`"


def chat(messages, model="deepseek-chat", temperature=0.7, max_tokens=2048):
    if not DEEPSEEK_KEY:
        return None
    payload = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": False,
    }
    try:
        r = requests.post(
            DEEPSEEK_URL,
            headers={
                "Authorization": f"Bearer {DEEPSEEK_KEY}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=TIMEOUT,
        )
        if r.status_code != 200:
            return None
        j = r.json()
        return j["choices"][0]["message"]["content"]
    except Exception:
        return None


def ask(user_text: str, history=None, uid=None, model=None) -> str:
    model = model or get_model(uid)
    msgs = [{"role": "system", "content": SYSTEM_PROMPT}]
    if history:
        msgs.extend(history[-10:])
    msgs.append({"role": "user", "content": user_text})
    res = chat(msgs, model=model)
    if res:
        return res
    return ("deepseek lagi nggak bisa dihubungi.\n"
            "tapi tool tetap jalan:\n"
            "• `bikin website landingpage`\n"
            "• `cheat free fire`\n"
            "• `crack /path/file`\n"
            "• `re disasm /bin/ls`")


def handle_model_command(text: str, uid) -> str | None:
    """/model [deepseek-chat|deepseek-reasoner]"""
    low = text.strip().lower()
    if not low.startswith("/model"):
        return None
    parts = text.strip().split()
    if len(parts) == 1:
        return f"model aktif: `{get_model(uid)}`\npilihan: deepseek-chat, deepseek-reasoner"
    return set_model(uid, parts[1].lower())
