#!/usr/bin/env bash
# ============================================================================
# Jalankan server Bot API LOKAL (biar video besar terkirim UTUH), lalu bot.
#
# Tanpa API_ID & API_HASH  → bot langsung jalan pakai api.telegram.org
#                            (upload maks 50 MB, video besar belum bisa utuh).
# Dengan API_ID & API_HASH → server lokal nyala di 127.0.0.1:BOTAPI_PORT,
#                            batas upload jadi 2000 MB per file.
# ============================================================================
set -uo pipefail

API_ID_STR="${API_ID:-${TELEGRAM_API_ID:-}}"
API_HASH_STR="${API_HASH:-${TELEGRAM_API_HASH:-}}"
BOTAPI_PORT="${BOTAPI_PORT:-8081}"
BOTAPI_DIR="${BOTAPI_DIR:-/data/botapi}"
BOTAPI_LOG="${BOTAPI_LOG:-/tmp/telegram-bot-api.log}"

if [ -n "${API_ID_STR}" ] && [ -n "${API_HASH_STR}" ]; then
    mkdir -p "${BOTAPI_DIR}" /tmp/botapi-tmp 2>/dev/null || true

    echo "[entrypoint] menyalakan server Bot API lokal di 127.0.0.1:${BOTAPI_PORT}" >&2
    telegram-bot-api \
        --api-id="${API_ID_STR}" \
        --api-hash="${API_HASH_STR}" \
        --local \
        --http-port="${BOTAPI_PORT}" \
        --dir="${BOTAPI_DIR}" \
        --temp-dir=/tmp/botapi-tmp \
        --log="${BOTAPI_LOG}" \
        >/dev/null 2>&1 &
    BOTAPI_PID=$!

    # tunggu server siap (maks 60 detik)
    READY=0
    for _ in $(seq 1 60); do
        if ! kill -0 "${BOTAPI_PID}" 2>/dev/null; then
            echo "[entrypoint] server Bot API lokal berhenti sendiri — cek API_ID/API_HASH" >&2
            tail -n 20 "${BOTAPI_LOG}" 2>/dev/null >&2 || true
            break
        fi
        if python3 -c "import socket,sys; s=socket.socket(); s.settimeout(1); sys.exit(0 if s.connect_ex(('127.0.0.1', int(sys.argv[1])))==0 else 1)" "${BOTAPI_PORT}" 2>/dev/null; then
            READY=1
            break
        fi
        sleep 1
    done

    if [ "${READY}" = "1" ]; then
        export TELEGRAM_API_BASE="http://127.0.0.1:${BOTAPI_PORT}"
        export TG_API_BASE="http://127.0.0.1:${BOTAPI_PORT}"
        export UPLOAD_LIMIT_MB="${UPLOAD_LIMIT_MB:-2000}"
        echo "[entrypoint] server lokal SIAP — upload sampai 2000 MB per file (tanpa pecah)" >&2
        # matikan server lokal kalau bot berhenti
        trap 'kill "${BOTAPI_PID}" 2>/dev/null || true' EXIT TERM INT
    else
        echo "[entrypoint] server lokal tidak siap — lanjut pakai api.telegram.org (maks 50 MB)" >&2
        kill "${BOTAPI_PID}" 2>/dev/null || true
    fi
else
    echo "[entrypoint] API_ID/API_HASH belum diisi — pakai api.telegram.org (maks 50 MB/file)" >&2
fi

exec python3 bot.py
