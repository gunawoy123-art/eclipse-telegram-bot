#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
cek-token.py — diagnosa token bot tanpa membocorkan isinya.

Pakai:
    python3 cek-token.py            # baca BOT_TOKEN / token.txt / .env
    python3 cek-token.py 123:ABC... # tes token tertentu

Yang ditampilkan: sidik jari token (bukan token utuh), HTTP status,
error_code, dan isi respons mentah dari Telegram.
"""
import json
import os
import re
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
TOKEN_RE = re.compile(r"^\d{5,}:[A-Za-z0-9_-]{30,}$")


def _clean(raw):
    t = str(raw or "").replace("\ufeff", "").strip().strip('"').strip("'").strip()
    if t.lower().startswith("bot") and TOKEN_RE.match(t[3:]):
        t = t[3:]
    return "".join(c for c in t if c.isprintable() and not c.isspace())


def find_token():
    raw = (os.environ.get("BOT_TOKEN") or os.environ.get("TELEGRAM_BOT_TOKEN")
           or os.environ.get("TOKEN") or "")
    src = "environment variable"
    if not str(raw).strip():
        for name in ("token.txt", ".env"):
            p = os.path.join(BASE, name)
            if not os.path.exists(p):
                continue
            txt = open(p, encoding="utf-8", errors="ignore").read()
            if name == ".env":
                m = re.search(r"(?:BOT_TOKEN|TELEGRAM_BOT_TOKEN)\s*=\s*(.+)", txt)
                if m:
                    raw, src = m.group(1).split("#")[0], ".env"
                    break
            else:
                first = txt.strip().splitlines()
                if first:
                    raw, src = first[0], "token.txt"
                    break
    return _clean(raw), src


def main():
    if len(sys.argv) > 1:
        tok, src = _clean(sys.argv[1]), "argumen"
    else:
        tok, src = find_token()

    print("=" * 58)
    if not tok:
        print("HASIL : TOKEN TIDAK DITEMUKAN")
        print("Sumber yang dicek: env BOT_TOKEN / TELEGRAM_BOT_TOKEN / TOKEN, "
              "token.txt, .env")
        print("Perbaikan: set BOT_TOKEN di dashboard hosting "
              "(Variables / Environment), isinya token dari @BotFather.")
        return 1

    bot_id = tok.split(":", 1)[0] if ":" in tok else "?"
    print("Sumber     :", src)
    print("Panjang    :", len(tok), "karakter")
    print("Sidik jari :", "%s…%s" % (tok[:6], tok[-4:]))
    print("ID bot     :", bot_id)
    print("Format     :", "OK" if TOKEN_RE.match(tok) else "TIDAK VALID")

    if not TOKEN_RE.match(tok):
        print("-" * 58)
        print("HASIL : FORMAT TOKEN SALAH")
        if tok.startswith("ISI_") or "TOKEN" in tok.upper():
            print("Isinya masih placeholder/contoh (mis. ISI_TOKEN_DARI_BOTFATHER).")
        elif ":" not in tok:
            print("Tidak ada tanda ':' — format harus 123456789:AAH...")
        elif not tok.split(":", 1)[0].isdigit():
            print("Bagian sebelum ':' harus angka (ID bot).")
        print("Ambil token asli: @BotFather -> /mybots -> pilih bot -> API Token.")
        return 1

    import requests
    base = (os.environ.get("TELEGRAM_API_BASE") or "https://api.telegram.org").rstrip("/")
    if "%s" in base:
        url = (base % tok) + "/getMe"
    elif base.endswith("/bot"):
        url = base + tok + "/getMe"
    else:
        url = "%s/bot%s/getMe" % (base, tok)
    print("Endpoint   :", base)
    print("-" * 58)

    try:
        r = requests.get(url, timeout=25)
    except Exception as e:
        print("HASIL : TIDAK BISA KONEK KE TELEGRAM")
        print("Error  :", str(e)[:200])
        print("Artinya: server ini tidak bisa keluar ke api.telegram.org "
              "(DNS/proxy/firewall hosting).")
        return 2

    print("HTTP status:", r.status_code)
    print("Respons    :", (r.text or "")[:400])
    try:
        j = r.json()
    except Exception:
        print("HASIL : RESPONS BUKAN JSON — kemungkinan alamat API salah "
              "atau diblokir proxy halaman HTML.")
        return 2

    if j.get("ok"):
        res = j.get("result") or {}
        print("-" * 58)
        print("HASIL : TOKEN VALID ✅")
        print("Bot    : @%s (%s)" % (res.get("username"), res.get("first_name")))
        print("ID     :", res.get("id"))
        return 0

    code = j.get("error_code")
    desc = j.get("description") or "(tanpa keterangan)"
    print("-" * 58)
    print("HASIL : TOKEN DITOLAK ❌")
    print("Kode   :", code, "/", desc)
    if code == 401:
        print("Artinya: token dicabut (revoke) atau salah ketik.")
        print("Perbaikan: @BotFather -> /mybots -> API Token -> Revoke -> salin baru,")
        print("lalu update BOT_TOKEN di hosting dan redeploy.")
    elif code == 404:
        print("Artinya: token/URL tidak dikenali. Cek karakter yang kepotong, "
              "atau kosongkan TELEGRAM_API_BASE.")
    elif code == 409:
        print("Artinya: ada instance lain yang jalan dengan token sama "
              "(dua service/deploy sekaligus). Matikan salah satu.")
    else:
        print("Artinya: Telegram menolak dengan kode di atas.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
