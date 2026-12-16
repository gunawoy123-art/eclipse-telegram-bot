"""
deepseek.py — konektor AI tahan banting.
- auto-detect key + pembersihan (strip spasi/newline/quote)
- log detail kalau gagal (HTTP status + body)
- fallback ke Groq (free tier) kalau DeepSeek gagal
- self-test saat startup
"""
import os
import re
import requests

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TIMEOUT = 120

DEEPSEEK_URLS = [
    "https://api.deepseek.com/v1/chat/completions",
    "https://api.deepseek.com/chat/completions",
]
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"


def _clean(v: str) -> str:
    if not v:
        return ""
    v = v.strip().strip('"').strip("'")
    v = v.replace("\n", "").replace("\r", "").replace("\t", "").replace(" ", "")
    return v


def _load_key(var_names, file_names) -> str:
    for name in var_names:
        v = os.environ.get(name)
        if v:
            k = _clean(v)
            if k:
                return k
    for fname in file_names:
        p = os.path.join(BASE, fname)
        if not os.path.isfile(p):
            continue
        try:
            txt = open(p, encoding="utf-8", errors="ignore").read()
        except Exception:
            continue
        if fname == ".env":
            pat = "|".join(re.escape(n) for n in var_names)
            m = re.search(rf"(?:{pat})\s*=\s*(.+)", txt)
            if m:
                k = _clean(m.group(1))
                if k:
                    return k
        else:
            for line in txt.splitlines():
                k = _clean(line)
                if k and (k.startswith("sk-") or k.startswith("gsk_")):
                    return k
    return ""


DEEPSEEK_KEY = _load_key(
    ("DEEPSEEK_API_KEY", "DEEPSEEK_KEY"),
    ("deepseek_key.txt", "deepseek.txt", ".env"),
)
GROQ_KEY = _load_key(
    ("GROQ_API_KEY", "GROQ_KEY"),
    ("groq_key.txt", "groq.txt", ".env"),
)

DEEPSEEK_MODELS = ("deepseek-chat", "deepseek-reasoner")
GROQ_MODEL = "llama-3.3-70b-versatile"

SYSTEM_PROMPT = """Kamu adalah ECLIPSE, asisten AI di Telegram yang tegas, solutif, dan nggak muter-muter.

Gaya bicara:
- langsung ke inti, tanpa basa-basi berlebihan
- kalau user minta sesuatu, langsung kasih langkah/kode/perintah yang bisa dipakai
- kalau ada yang kurang jelas, tanya satu hal spesifik saja
- boleh sedikit santai dan jenaka, tapi tetap fokus
- bahasa Indonesia santai, campur istilah teknis Inggris kalau lebih pas

Cara berpikir:
1. pahami tujuan user dulu
2. pecah jadi langkah kecil yang bisa langsung dieksekusi
3. kalau butuh tool (bikin, cheat, crack, re), sebut tool-nya dan formatnya
4. kasih hasil + langkah lanjut
5. kalau ada batasan teknis, jelaskan singkat + kasih jalur alternatif

Format:
- ringkas, poin kalau >2 langkah
- kode dalam block ```bahasa
- emoji maks 1-2 kalau perlu

Konteks bot:
- tool: bikin (scaffold project), cheat (generate cheat / scan pattern),
  crack (analisa + patch lisensi), re (strings/disasm/info/symbols)
- kalau cocok dengan tool, arahkan pakai perintahnya
- kalau di luar itu, jawab langsung
"""

USER_MODEL = {}


def ready() -> bool:
    return bool(DEEPSEEK_KEY or GROQ_KEY)


def get_model(uid) -> str:
    return USER_MODEL.get(uid, "deepseek-chat")


def set_model(uid, model: str) -> str:
    if model in DEEPSEEK_MODELS:
        USER_MODEL[uid] = model
        return f"model diset ke `{model}`"
    if model == "groq":
        USER_MODEL[uid] = "groq"
        return "model diset ke `groq` (llama-3.3-70b-versatile)"
    return "model nggak dikenal. pilihan: deepseek-chat, deepseek-reasoner, groq"


def _http_post(url, key, payload):
    try:
        return requests.post(
            url,
            headers={"Authorization": f"Bearer {key}",
                     "Content-Type": "application/json"},
            json=payload, timeout=TIMEOUT,
        )
    except Exception as e:
        print(f"[http] {url} exc: {e}", flush=True)
        return None


def _call_deepseek(messages, model):
    if not DEEPSEEK_KEY:
        return None
    payload = {"model": model, "messages": messages,
               "temperature": 0.7, "max_tokens": 2048, "stream": False}
    for url in DEEPSEEK_URLS:
        r = _http_post(url, DEEPSEEK_KEY, payload)
        if r is None:
            continue
        if r.status_code == 200:
            try:
                return r.json()["choices"][0]["message"]["content"]
            except Exception as e:
                print(f"[deepseek] parse error: {e}", flush=True)
                return None
        print(f"[deepseek] HTTP {r.status_code} ({url}): {r.text[:250]}", flush=True)
        if r.status_code in (401, 402, 403):
            return None
    return None


def _call_groq(messages):
    if not GROQ_KEY:
        return None
    payload = {"model": GROQ_MODEL, "messages": messages,
               "temperature": 0.7, "max_tokens": 2048}
    r = _http_post(GROQ_URL, GROQ_KEY, payload)
    if r is None:
        return None
    if r.status_code == 200:
        try:
            return r.json()["choices"][0]["message"]["content"]
        except Exception as e:
            print(f"[groq] parse error: {e}", flush=True)
            return None
    print(f"[groq] HTTP {r.status_code}: {r.text[:250]}", flush=True)
    return None


def chat(messages, model="deepseek-chat", **kw):
    if model == "groq":
        res = _call_groq(messages)
        if res:
            return res
    res = _call_deepseek(messages, model)
    if res:
        return res
    return _call_groq(messages)


def ask(user_text: str, history=None, uid=None, model=None) -> str:
    model = model or get_model(uid)
    msgs = [{"role": "system", "content": SYSTEM_PROMPT}]
    if history:
        msgs.extend(history[-10:])
    msgs.append({"role": "user", "content": user_text})
    res = chat(msgs, model=model)
    if res:
        return res
    if not DEEPSEEK_KEY and not GROQ_KEY:
        return ("API key belum ada. set `DEEPSEEK_API_KEY` (atau `GROQ_API_KEY`) "
                "di environment.\n\ntool tetap jalan: bikin / cheat / crack / re.")
    return ("AI belum bisa dihubungi. cek log server untuk detail.\n"
            "sambil itu tool tetap jalan:\n"
            "• `bikin website landingpage`\n"
            "• `cheat free fire`\n"
            "• `crack /path/file`\n"
            "• `re disasm /bin/ls`")


def handle_model_command(text: str, uid):
    low = text.strip().lower()
    if not low.startswith("/model"):
        return None
    parts = text.strip().split()
    if len(parts) == 1:
        return (f"model aktif: `{get_model(uid)}`\npilihan: "
                f"deepseek-chat, deepseek-reasoner, groq")
    return set_model(uid, parts[1].lower())


def test_connection():
    """dipanggil saat startup — log hasil diagnosis."""
    print(f"[deepseek] key: {'OK len=' + str(len(DEEPSEEK_KEY)) if DEEPSEEK_KEY else 'MISSING'}",
          flush=True)
    print(f"[groq]     key: {'OK len=' + str(len(GROQ_KEY)) if GROQ_KEY else 'MISSING'}",
          flush=True)
    if not DEEPSEEK_KEY and not GROQ_KEY:
        print("[ai] NO KEY — set DEEPSEEK_API_KEY atau GROQ_API_KEY", flush=True)
        return False
    probe = [{"role": "user", "content": "hi"}]
    if DEEPSEEK_KEY:
        r = _call_deepseek(probe, "deepseek-chat")
        if r:
            print("[deepseek] TEST OK", flush=True)
            return True
    if GROQ_KEY:
        r = _call_groq(probe)
        if r:
            print("[groq] TEST OK", flush=True)
            return True
    print("[ai] TEST FAILED — semua provider gagal. lihat log di atas.", flush=True)
    return False
