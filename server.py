import os
import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

load_dotenv()

API_BASE = os.getenv("AI_BASE_URL", "").rstrip("/")   # contoh: https://api.openai.com/v1
API_KEY = os.getenv("AI_API_KEY", "")
MODEL = os.getenv("AI_MODEL", "")
PROVIDER_NAME = os.getenv("AI_PROVIDER_NAME", "penyedia AI pihak ketiga")

if not (API_BASE and API_KEY and MODEL):
    raise SystemExit("Isi AI_BASE_URL, AI_API_KEY, dan AI_MODEL di file .env dulu.")

SYSTEM_PROMPT = (
    "Kamu adalah ellJihoon, asisten AI yang ramah dan membantu. "
    "Jawab dalam bahasa yang dipakai user. "
    f"Model yang dipakai aplikasi ini berasal dari {PROVIDER_NAME}. "
    "Jika ditanya kamu model apa atau dibuat siapa, jelaskan dengan jujur bahwa kamu adalah "
    f"asisten ellJihoon yang menggunakan model dari {PROVIDER_NAME}. "
    "Jangan mengaku sebagai model lain. "
    "Tolak permintaan yang membantu malware, ransomware, pencurian akun, penipuan, "
    "atau pembobolan sistem milik orang lain. Untuk topik keamanan, bantu di level konsep dan pertahanan."
)

app = FastAPI()


class ChatRequest(BaseModel):
    messages: list[dict]


@app.post("/api/chat")
async def chat(req: ChatRequest):
    history = [m for m in req.messages if m.get("role") in ("user", "assistant")][-20:]
    payload = {
        "model": MODEL,
        "messages": [{"role": "system", "content": SYSTEM_PROMPT}] + history,
        "temperature": 0.7,
        "max_tokens": 4096,
    }
    async with httpx.AsyncClient(timeout=120) as client:
        try:
            r = await client.post(
                f"{API_BASE}/chat/completions",
                headers={"Authorization": f"Bearer {API_KEY}"},
                json=payload,
            )
        except httpx.HTTPError:
            raise HTTPException(502, "Gagal menghubungi penyedia AI.")
    if r.status_code >= 400:
        # jangan teruskan detail error provider ke browser
        raise HTTPException(502, f"Penyedia AI membalas error {r.status_code}.")
    try:
        text = r.json()["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, ValueError):
        raise HTTPException(502, "Format balasan penyedia AI tidak dikenali.")
    return {"text": text}


app.mount("/", StaticFiles(directory="static", html=True), name="static")
