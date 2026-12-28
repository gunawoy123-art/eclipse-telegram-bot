# ============================================================================
# ECLIPSE BOT — image dengan server Bot API LOKAL
#
# Kenapa ada server Bot API lokal di dalam image ini?
#   api.telegram.org menolak file di atas 50 MB (400 Request Entity Too Large).
#   Itu sebabnya video besar dulu harus dipecah jadi banyak bagian.
#   Server lokal (telegram-bot-api --local) menaikkan batas itu ke 2000 MB
#   untuk SATU file → video keluar utuh, tidak dipecah lagi.
#
# Yang perlu diisi di Railway/Render (Variables):
#   BOT_TOKEN   = token dari @BotFather
#   API_ID      = dari my.telegram.org → API development tools
#   API_HASH    = dari my.telegram.org → API development tools
#   OWNER_ID    = ID Telegram kamu
# Kalau API_ID/API_HASH belum diisi, bot tetap jalan tapi upload dibatasi 50 MB.
# ============================================================================

# ---------- tahap 1: kompilasi telegram-bot-api (sekali, saat build) --------
FROM debian:bookworm-slim AS botapi

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
        git cmake g++ gperf make zlib1g-dev libssl-dev ca-certificates \
 && rm -rf /var/lib/apt/lists/*

RUN git clone --depth 1 --recursive --shallow-submodules \
        https://github.com/tdlib/telegram-bot-api.git /src

RUN cd /src \
 && mkdir -p build \
 && cd build \
 && cmake -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=/usr/local .. \
 && cmake --build . --target install -j4

# ---------- tahap 2: aplikasi bot ------------------------------------------
FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DEBIAN_FRONTEND=noninteractive \
    BOTAPI_PORT=8081 \
    BOTAPI_DIR=/data/botapi

# ffmpeg: konversi MP3, perkecil video biar muat satu file, deteksi durasi.
# ca-certificates: request HTTPS ke Telegram.
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
        ffmpeg ca-certificates bash procps \
        tesseract-ocr tesseract-ocr-ind whois iputils-ping traceroute \
 && rm -rf /var/lib/apt/lists/*

# biner server Bot API lokal (hasil kompilasi tahap 1)
COPY --from=botapi /usr/local/bin/telegram-bot-api /usr/local/bin/telegram-bot-api

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN chmod +x /app/entrypoint.sh && mkdir -p /data/botapi

EXPOSE 8080 8081

# entrypoint: nyalakan server Bot API lokal (kalau API_ID & API_HASH ada),
# lalu jalankan bot. Kalau tidak ada, langsung jalankan bot seperti biasa.
CMD ["/app/entrypoint.sh"]
