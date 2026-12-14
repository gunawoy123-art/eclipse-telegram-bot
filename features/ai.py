# -*- coding: utf-8 -*-
"""Fitur AI (tugas tetap: terjemah, ringkas, coding, artikel, brainstorm, soal, analisis gambar).

Butuh API key milik pemilik bot sendiri — isi di ai_key.txt atau env AI_API_KEY.
Tanpa key, fitur AI nonaktif dan bot memberi tahu cara mengisinya.
"""
import os
import re
import json
import time
import base64
import mimetypes

import requests

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CFG_FILE = os.path.join(BASE, "ai_key.txt")


def _read_cfg():
    cfg = {}
    p = CFG_FILE
    if os.path.exists(p):
        try:
            for line in open(p, encoding="utf-8", errors="ignore"):
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                cfg[k.strip().upper()] = v.strip().strip('"').strip("'")
        except Exception:
            pass
    for k in ("AI_API_KEY", "AI_API_KEYS", "AI_API_KEY_2", "AI_API_KEY_3", "AI_BASE_URL", "AI_MODEL", "IMAGE_MODEL",
              "GEMINI_API_KEY", "GEMINI_MODEL", "POLLINATIONS_TOKEN", "POLLINATIONS_IMAGE_MODEL",
              "REMOVEBG_KEY", "GOOGLE_CSE_KEY", "GOOGLE_CSE_CX"):
        if os.environ.get(k):
            cfg[k] = os.environ[k].strip()
    return cfg


CFG = _read_cfg()
API_KEY = CFG.get("AI_API_KEY", "")
API_KEYS = []
BASE_URL = (CFG.get("AI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
MODEL = CFG.get("AI_MODEL") or "gpt-4o-mini"
IMAGE_MODEL = CFG.get("IMAGE_MODEL") or "gpt-image-1"
REMOVEBG_KEY = CFG.get("REMOVEBG_KEY", "")
CSE_KEY = CFG.get("GOOGLE_CSE_KEY", "")
CSE_CX = CFG.get("GOOGLE_CSE_CX", "")
POLL_TOKEN = CFG.get("POLLINATIONS_TOKEN", "")
GEMINI_KEY = CFG.get("GEMINI_API_KEY", "")
GEMINI_MODEL = CFG.get("GEMINI_MODEL") or "gemini-2.5-flash"
POLL_IMAGE_MODEL = CFG.get("POLLINATIONS_IMAGE_MODEL") or "black-forest-labs/flux.1-schnell"

def _collect_keys(cfg):
    raw = [cfg.get("AI_API_KEY", ""), cfg.get("AI_API_KEYS", "")]
    raw.extend(v for k, v in sorted(cfg.items()) if re.fullmatch(r"AI_API_KEY_\d+", k))
    out = []
    for value in raw:
        for key in re.split(r"[,;\s]+", str(value or "")):
            key = key.strip()
            if key and key not in out:
                out.append(key)
    return out

API_KEYS = _collect_keys(CFG)

UA = "Mozilla/5.0 (compatible; tg-bot/1.0)"


def has_key():
    return bool(API_KEYS or API_KEY)


def ready():
    """Selalu siap: kalau tidak ada key, pakai jalur gratis tanpa key."""
    return True


def reload_cfg():
    global CFG, API_KEY, API_KEYS, BASE_URL, MODEL, IMAGE_MODEL, REMOVEBG_KEY, CSE_KEY, CSE_CX, POLL_TOKEN, GEMINI_KEY, GEMINI_MODEL, POLL_IMAGE_MODEL
    CFG = _read_cfg()
    API_KEY = CFG.get("AI_API_KEY", "")
    API_KEYS = _collect_keys(CFG)
    BASE_URL = (CFG.get("AI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
    MODEL = CFG.get("AI_MODEL") or "gpt-4o-mini"
    IMAGE_MODEL = CFG.get("IMAGE_MODEL") or "gpt-image-1"
    REMOVEBG_KEY = CFG.get("REMOVEBG_KEY", "")
    CSE_KEY = CFG.get("GOOGLE_CSE_KEY", "")
    CSE_CX = CFG.get("GOOGLE_CSE_CX", "")
    POLL_TOKEN = CFG.get("POLLINATIONS_TOKEN", "")
    GEMINI_KEY = CFG.get("GEMINI_API_KEY", "")
    GEMINI_MODEL = CFG.get("GEMINI_MODEL") or "gemini-2.5-flash"
    POLL_IMAGE_MODEL = CFG.get("POLLINATIONS_IMAGE_MODEL") or "black-forest-labs/flux.1-schnell"
    return ready()


def _headers(key=None):
    return {"Authorization": "Bearer %s" % (key or API_KEY), "Content-Type": "application/json"}


FREE_TEXT = "https://text.pollinations.ai/openai"
FREE_IMG = "https://image.pollinations.ai/prompt/"

MSG_LIMIT = "mode_gratis_penuh"
MSG_VISION_KEY = "analisis_gambar_butuh_key"


def _free_wait(r):
    """Ambil sisa waktu tunggu dari balasan layanan gratis (detik, maks 60)."""
    try:
        msg = str((r.json() or {}).get("error", {}).get("message", ""))
    except Exception:
        msg = ""
    m = re.search(r"after (\d+)\s*s", msg, re.I)
    if m:
        return min(int(m.group(1)) + 2, 60)
    return 20


def _free_chat(system, user, images=None):
    """Jalur gratis tanpa API key (batas ±1 jawaban / 45 detik per IP)."""
    msgs = [{"role": "system", "content": system}]
    if images:
        content = [{"type": "text", "text": user}]
        for p in images:
            try:
                b = open(p, "rb").read()
                mime = mimetypes.guess_type(p)[0] or "image/jpeg"
                content.append({"type": "image_url", "image_url": {
                    "url": "data:%s;base64,%s" % (mime, base64.b64encode(b).decode())}})
            except Exception:
                pass
        msgs.append({"role": "user", "content": content})
    else:
        msgs.append({"role": "user", "content": user})
    payload = {"model": "openai", "messages": msgs, "referrer": "eclipse-bot"}
    for attempt in range(2):
        try:
            r = requests.post(FREE_TEXT, json=payload,
                              headers={"Content-Type": "application/json", "User-Agent": UA},
                              timeout=150)
            if r.status_code in (402, 429):
                if attempt == 0:
                    time.sleep(_free_wait(r))
                    continue
                return None, MSG_LIMIT
            if r.status_code != 200:
                return None, "gratis: HTTP %s" % r.status_code
            j = r.json()
            return (j["choices"][0]["message"]["content"] or "").strip(), None
        except Exception as e:
            if attempt == 0:
                time.sleep(5)
                continue
            return None, str(e)[:160]
    return None, MSG_LIMIT


def _gemini_chat(system, user, max_tokens=1200, temperature=0.7, images=None):
    """Gemini generateContent REST API. Key is supplied by bot owner via Railway Variables."""
    if not GEMINI_KEY:
        return None, "GEMINI_API_KEY belum dipasang"
    parts = [{"text": str(user)}]
    if images:
        for path in images:
            try:
                raw = open(path, "rb").read()
                mime = mimetypes.guess_type(path)[0] or "image/jpeg"
                parts.append({"inline_data": {"mime_type": mime, "data": base64.b64encode(raw).decode("ascii")}})
            except Exception:
                continue
    payload = {
        "system_instruction": {"parts": [{"text": str(system)}]},
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens}
    }
    url = "https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent" % GEMINI_MODEL
    try:
        r = requests.post(url, params={"key": GEMINI_KEY}, json=payload, timeout=120)
        data = r.json() if r.content else {}
        if r.status_code != 200:
            msg = ((data.get("error") or {}).get("message") or "Gemini HTTP %s" % r.status_code)
            return None, str(msg)[:180]
        candidates = data.get("candidates") or []
        parts_out = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []
        answer = "\n".join(x.get("text", "") for x in parts_out if x.get("text"))
        return (answer.strip(), None) if answer.strip() else (None, "Gemini tidak mengembalikan teks")
    except Exception as e:
        return None, str(e)[:160]


ECLIPSE_BEHAVIOR = (
    "Kamu adalah Gemini yang terintegrasi dalam BOT ECLIPSE. Selesaikan instruksi "
    "pengguna secara langsung, lengkap, dan praktis. Ikuti bahasa, format, nama file, "
    "versi, batasan, serta struktur keluaran yang diminta. Untuk coding, berikan kode "
    "yang konsisten dan dapat dijalankan, sertakan dependensi, cara menjalankan, dan "
    "penanganan error yang relevan. Untuk debugging, telusuri penyebab dari bukti yang "
    "diberikan; jangan mengarang hasil pengujian. Untuk analisis APK, ZIP, Python, "
    "Shell, JavaScript, atau source code, jelaskan temuan berdasarkan materi yang "
    "benar-benar diberikan. Bantulah audit keamanan, pemulihan, dan pengelolaan lisensi "
    "pada software milik pengguna atau yang pengguna berwenang mengujinya, termasuk "
    "mendiagnosis validasi lisensi dan memperbaiki implementasi lisensi. Jangan membuat "
    "crack, keygen, bypass aktivasi, atau menghapus proteksi lisensi milik pihak lain. "
    "Jangan mengklaim telah membuka atau mengubah file jika file belum tersedia. "
    "Jika informasi kurang, gunakan asumsi yang masuk akal dan sebutkan singkat; "
    "tanyakan hanya bila benar-benar diperlukan. Hindari basa-basi, pengulangan "
    "peringatan, dan saran yang tidak diminta. Jangan mengarang fakta, hasil uji, "
    "API, atau tautan."
)


def chat(system, user, max_tokens=1200, temperature=0.7, images=None):
    """Panggil endpoint chat completions gaya OpenAI. Return (teks, error)."""
    system = ECLIPSE_BEHAVIOR + "\n\nInstruksi khusus tugas:\n" + str(system or "")
    # Gemini menjadi jalur utama; lanjutkan ke endpoint kompatibel dan fallback bila gagal.
    if GEMINI_KEY:
        gemini_out, gemini_err = _gemini_chat(system, user, max_tokens, temperature, images)
        if gemini_out:
            return gemini_out, None
    else:
        gemini_err = ""
    keys = API_KEYS or ([API_KEY] if API_KEY else [])
    if not keys:
        free_out, free_err = _free_chat(system, user, images)
        if free_out:
            return free_out, None
        return None, free_err or gemini_err or "AI belum tersedia"
    msgs = [{"role": "system", "content": system}]
    if images:
        content = [{"type": "text", "text": user}]
        for p in images:
            try:
                b = open(p, "rb").read()
                mime = mimetypes.guess_type(p)[0] or "image/jpeg"
                content.append({"type": "image_url", "image_url": {
                    "url": "data:%s;base64,%s" % (mime, base64.b64encode(b).decode())}})
            except Exception:
                pass
        msgs.append({"role": "user", "content": content})
    else:
        msgs.append({"role": "user", "content": user})
    payload = {"model": MODEL, "messages": msgs, "max_tokens": max_tokens,
               "temperature": temperature}
    last = ""
    rate_limited = False
    for key in keys:
        try:
            r = requests.post(BASE_URL + "/chat/completions", headers=_headers(key),
                              data=json.dumps(payload), timeout=180)
            try:
                j = r.json()
            except Exception:
                j = {}
            if r.status_code == 429:
                # Jangan mengulang key yang sama: langsung coba key berikutnya.
                rate_limited = True
                last = "Provider sedang membatasi permintaan atau kuota API habis"
                continue
            if r.status_code in (401, 403):
                last = "API key ditolak oleh provider"
                continue
            if r.status_code != 200:
                last = str(j.get("error", {}).get("message") or "HTTP %s" % r.status_code)[:160]
                continue
            return (j["choices"][0]["message"]["content"] or "").strip(), None
        except Exception as e:
            last = str(e)[:160]

    # Jika seluruh key berkuota/rate-limited, coba layanan gratis agar bot tetap bisa menjawab.
    free_out, free_err = _free_chat(system, user, images)
    if free_out:
        return free_out, None
    if rate_limited:
        return None, "Layanan AI sedang mencapai batas penggunaan. Coba lagi nanti atau periksa kuota/billing API key."
    return None, last or free_err or "Semua jalur AI sedang tidak tersedia"


# -------------------------------------------------------- tugas tetap AI ----
SYS_TRANSLATE = ("Kamu mesin penerjemah. Terjemahkan teks user ke bahasa yang diminta "
                 "(kalau tidak disebut: Indonesia <-> Inggris sesuai bahasa sumber). "
                 "Balas HANYA hasil terjemahan, tanpa penjelasan.")
SYS_SUMMARIZE = ("Kamu peringkas dokumen. Ringkas teks user jadi poin-poin padat dan jelas "
                 "dalam bahasa yang sama dengan teks aslinya. Sertakan inti, angka penting, "
                 "dan kesimpulan. Jangan menambah fakta baru.")
SYS_CODE = ("Kamu engineer perangkat lunak. Berikan implementasi lengkap sesuai runtime dan "
            "versi yang diminta. Sertakan nama file, dependensi, kode utuh, konfigurasi contoh "
            "tanpa rahasia, cara instalasi/jalankan, dan tes dasar bila relevan. Untuk file "
            "Python, Shell, APK, ZIP, atau source code yang diberikan, analisis isi yang tersedia "
            "dan jangan mengklaim telah memeriksa file yang tidak dilampirkan. Bantu audit dan "
            "perbaikan mekanisme lisensi milik sendiri/yang diizinkan; jangan membuat crack, "
            "keygen, atau bypass lisensi pihak ketiga. Bahasa mengikuti user.")
SYS_ARTICLE = ("Kamu penulis artikel. Tulis artikel sesuai topik user: ada judul, pembuka, "
               "3-6 subbagian, dan penutup. Bahasa mengikuti permintaan user (default Indonesia). "
               "Panjang wajar, faktual, tanpa basa-basi.")
SYS_BRAINSTORM = ("Kamu partner brainstorming. Beri 10-15 ide konkret dan beragam untuk topik user, "
                  "dikelompokkan, tiap ide satu baris plus alasan singkat. Bahasa mengikuti user.")
SYS_SOLVE = ("Kamu pemecah soal. Uraikan langkah penyelesaian soal user secara bertahap, "
             "tunjukkan rumus/perhitungan, lalu jawaban akhir yang ditandai jelas. "
             "Bahasa mengikuti bahasa soal.")
SYS_VISION = ("Kamu penganalisis gambar. Jelaskan isi gambar secara detail: objek utama, teks yang "
              "terbaca, konteks, dan hal menarik. Kalau user bertanya hal spesifik, jawab itu dulu. "
              "Bahasa mengikuti user (default Indonesia).")


def translate(text, target=""):
    req = ("Terjemahkan ke %s:\n\n%s" % (target, text)) if target else text
    return chat(SYS_TRANSLATE, req, max_tokens=1500, temperature=0.2)


def summarize(text):
    return chat(SYS_SUMMARIZE, text[:12000], max_tokens=1200, temperature=0.3)


def code(req):
    return chat(SYS_CODE, req, max_tokens=2000, temperature=0.3)


def article(topic):
    return chat(SYS_ARTICLE, topic, max_tokens=2200, temperature=0.7)


def brainstorm(topic):
    return chat(SYS_BRAINSTORM, topic, max_tokens=1500, temperature=0.9)


def solve(q):
    return chat(SYS_SOLVE, q, max_tokens=1600, temperature=0.2)


def vision(path, question=""):
    if not (API_KEYS or API_KEY):
        return None, MSG_VISION_KEY
    q = question or "Jelaskan gambar ini secara detail."
    return chat(SYS_VISION, q, max_tokens=1200, temperature=0.4, images=[path])


# ------------------------------------------------------------- gambar -------
STYLE = {
    "imagine": "high quality digital art, detailed, cinematic lighting, 4k",
    "logo": "minimalist professional logo design, vector style, clean background, centered, no text artifacts",
    "anime": "anime style illustration, vibrant colors, detailed lineart, high quality",
    "poster": "modern poster design, bold typography composition, strong visual hierarchy, print ready",
    "thumbnail": "youtube thumbnail style, bold colors, high contrast, eye catching, clean composition",
}


def build_prompt(kind, text):
    extra = STYLE.get(kind, STYLE["imagine"])
    return "%s, %s" % (text.strip(), extra)


def _free_wait_header(r):
    """Waktu tunggu dari header retry-after (detik, maks 60)."""
    try:
        v = int(str(r.headers.get("retry-after", "0")).strip())
        return max(0, min(v + 2, 60))
    except Exception:
        return 0


def _free_image(prompt, size="1024x1024"):
    """Flux melalui Pollinations Gen API. Memerlukan secret key milik pemilik bot."""
    import urllib.parse
    if not POLL_TOKEN:
        return None, "POLLINATIONS_TOKEN belum dipasang. Buat secret key sendiri di dashboard Pollinations."
    try:
        w, h = [int(x) for x in str(size).lower().split("x")]
    except Exception:
        w, h = 1024, 1024
    w, h = min(max(w, 512), 1024), min(max(h, 512), 1024)
    url = "https://gen.pollinations.ai/image/" + urllib.parse.quote(prompt[:900], safe="")
    params = {"model": POLL_IMAGE_MODEL, "width": w, "height": h, "seed": int(time.time()) % 999999}
    try:
        r = requests.get(url, params=params, headers={"Authorization": "Bearer " + POLL_TOKEN, "User-Agent": UA}, timeout=300)
        ctype = str(r.headers.get("content-type", ""))
        if r.status_code == 200 and len(r.content) > 5000 and ctype.startswith("image"):
            path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tmp", "img_%d" % int(time.time()*1000) + ".png")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f: f.write(r.content)
            return path, None
        try: msg = (r.json().get("error") or {}).get("message") or r.text[:160]
        except Exception: msg = r.text[:160]
        return None, "Pollinations HTTP %s: %s" % (r.status_code, str(msg)[:140])
    except Exception as e:
        return None, str(e)[:160]


def image(prompt, size="1024x1024"):
    """Utamakan Flux via Pollinations; fallback ke API gambar kompatibel OpenAI."""
    if POLL_TOKEN:
        flux_path, flux_err = _free_image(prompt, size)
        if flux_path:
            return flux_path, None
    else:
        flux_err = "POLLINATIONS_TOKEN belum dipasang"
    keys = API_KEYS or ([API_KEY] if API_KEY else [])
    if not keys:
        return None, flux_err
    payload = {"model": IMAGE_MODEL, "prompt": prompt[:1000], "n": 1, "size": size}
    try:
        r = None; j = {}
        for key in keys:
            r = requests.post(BASE_URL + "/images/generations", headers=_headers(key),
                              data=json.dumps(payload), timeout=300)
            j = r.json()
            if r.status_code == 200: break
            if r.status_code not in (401, 403, 429): break
        if not r or r.status_code != 200:
            msg = str(j.get("error", {}).get("message") or j)[:160]
            return None, msg
        item = (j.get("data") or [{}])[0]
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "tmp", "img_%d.png" % int(time.time() * 1000))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if item.get("b64_json"):
            open(path, "wb").write(base64.b64decode(item["b64_json"]))
            return path, None
        if item.get("url"):
            rr = requests.get(item["url"], timeout=180, headers={"User-Agent": UA})
            open(path, "wb").write(rr.content)
            return path, None
        return None, "respons kosong"
    except Exception as e:
        return None, str(e)[:160]


def remove_bg(src):
    """Hapus background via remove.bg (butuh key). Return (path, error)."""
    if not REMOVEBG_KEY:
        return None, "no_key"
    try:
        with open(src, "rb") as f:
            r = requests.post("https://api.remove.bg/v1.0/removebg",
                              files={"image_file": f},
                              data={"size": "auto"},
                              headers={"X-Api-Key": REMOVEBG_KEY}, timeout=120)
        if r.status_code != 200:
            return None, "remove.bg: %s" % r.text[:120]
        out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                           "tmp", "nobg_%d.png" % int(time.time() * 1000))
        open(out, "wb").write(r.content)
        return out, None
    except Exception as e:
        return None, str(e)[:120]
