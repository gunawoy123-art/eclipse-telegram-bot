# -*- coding: utf-8 -*-
"""Sistem Get Key + gerbang keamanan.

Alur resmi (berurutan, tidak bisa dilompati):
    1. CAPTCHA   -> user jawab soal matematika sederhana (bukti bukan bot)
    2. VPLINK    -> user wajib buka shortlink, tunggu beberapa detik, lalu konfirmasi
    3. KEY       -> baru halaman getkey kebuka, user tempel key, akun jadi Premium

Setting (tabel settings):
    getkey_url    link halaman getkey (default https://aincradmod.com/getkey)
    getkey_vplink link shortlink gerbang (wajib dibuka sebelum key)
    getkey_gate   "1" = gerbang aktif, "0" = mati
    getkey_tunggu detik minimum setelah captcha sebelum boleh lanjut (default 5)
    getkey_hours  durasi premium per key (default 24 jam)
    getkey_api    opsional: endpoint verifikasi key, pakai {key} sebagai placeholder
"""
import html
import random
import re
import time

import store
import security

try:
    import requests
except Exception:       # pragma: no cover
    requests = None

DEFAULT_URL = "https://aincradmod.com/getkey"
KEY_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._\-]{5,63}$")

_FAIL = {}          # uid -> [jumlah gagal, ts mulai]
_FAIL_MAX = 8
_FAIL_WINDOW = 600

GATE_TTL = 6 * 3600     # sesi gerbang berlaku 6 jam
CAP_TTL = 900           # captcha kedaluwarsa 15 menit


def esc(s):
    return html.escape(str(s or ""), quote=False)


# ------------------------------------------------------------------ config --
def url():
    return (store.get_setting("getkey_url", DEFAULT_URL) or DEFAULT_URL).strip()


def set_url(u):
    store.set_setting("getkey_url", u.strip())


def vplink():
    return (store.get_setting("getkey_vplink", "") or "").strip()


def set_vplink(u):
    store.set_setting("getkey_vplink", (u or "").strip())


def gate_on():
    return (store.get_setting("getkey_gate", "1") or "1").strip() != "0"


def set_gate(on):
    store.set_setting("getkey_gate", "1" if on else "0")


def wait_seconds():
    try:
        return max(0, min(120, int(store.get_setting("getkey_tunggu", "5"))))
    except Exception:
        return 5


def set_wait(n):
    store.set_setting("getkey_tunggu", max(0, min(120, int(n))))


def hours():
    try:
        h = int(float(store.get_setting("getkey_hours", "24")))
    except Exception:
        h = 24
    return max(1, min(h, 24 * 365))


def set_hours(h):
    store.set_setting("getkey_hours", max(1, int(h)))


def verify_api():
    return (store.get_setting("getkey_api", "") or "").strip()


def set_verify_api(u):
    store.set_setting("getkey_api", u.strip())


# ------------------------------------------------------------------ helper --
def normalize(raw):
    k = re.sub(r"\s+", "", (raw or "").strip())
    k = k.strip("`'\"<>[]()")
    return k


def pretty_until(ts):
    """Waktu dalam WIB (UTC+7), biar gampang dibaca user Indonesia."""
    return time.strftime("%d %b %Y %H:%M", time.gmtime(int(ts) + 7 * 3600)) + " WIB"


def _fail_count(uid):
    row = _FAIL.get(uid)
    if not row:
        return 0
    cnt, start = row
    if time.time() - start > _FAIL_WINDOW:
        _FAIL.pop(uid, None)
        return 0
    return cnt


def _add_fail(uid):
    cnt = _fail_count(uid)
    start = _FAIL.get(uid, [0, time.time()])[1] if uid in _FAIL else time.time()
    _FAIL[uid] = [cnt + 1, start]


def _remote_ok(key):
    """True/False kalau endpoint verifikasi diset, None kalau tidak ada."""
    api = verify_api()
    if not api or requests is None:
        return None
    target = api.replace("{key}", key)
    try:
        r = requests.get(target, timeout=12,
                         headers={"User-Agent": "Mozilla/5.0 (compatible; ECLIPSE-bot/1.0)"})
        body = (r.text or "").strip()
        if r.status_code != 200:
            return False
        low = body.lower()
        if '"valid":true' in low or '"valid": true' in low or '"status":"ok"' in low:
            return True
        if low in ("true", "ok", "valid", "1"):
            return True
        if '"valid":false' in low or low in ("false", "0", "invalid"):
            return False
        return False
    except Exception:
        return None      # jaringan bermasalah -> jangan blokir user


# ------------------------------------------------------------------- gate ---
def gate_stage(uid):
    """none / captcha / vplink / key"""
    if not gate_on():
        return "key"
    st = store.gate_get(uid)
    if not st:
        return "none"
    stage = (st.get("stage") or "none").lower()
    until = int(st.get("until") or 0)
    if stage == "key":
        return "key" if until > int(time.time()) else "none"
    if stage == "captcha":
        if int(time.time()) - int(st.get("at") or 0) > CAP_TTL:
            store.gate_clear(uid)
            return "none"
        return "captcha"
    if stage == "vplink":
        if int(time.time()) - int(st.get("at") or 0) > CAP_TTL:
            store.gate_clear(uid)
            return "none"
        return "vplink"
    return "none"


def gate_passed(uid):
    return gate_stage(uid) == "key"


def start_captcha(uid):
    """Buat soal captcha baru. Return (teks, rows_tombol)."""
    a, b = random.randint(2, 9), random.randint(2, 9)
    ans = a + b
    opts = [ans]
    while len(opts) < 3:
        c = ans + random.choice([-3, -2, -1, 1, 2, 3, 4])
        if c > 0 and c not in opts:
            opts.append(c)
    random.shuffle(opts)
    store.gate_set(uid, "captcha", str(ans), 0)
    text = ("🔐 <b>Verifikasi Keamanan</b>\n\n"
            "Sebelum bisa ambil key, buktikan dulu kamu bukan bot.\n\n"
            "Berapa hasil dari <b>%d + %d</b> ?\n\n"
            "Pilih jawaban yang benar di bawah 👇") % (a, b)
    rows = [[{"text": " %d " % o, "data": "g|cap|%d" % o} for o in opts]]
    rows.append([{"text": "⬅️ Menu", "data": "m|home"}])
    return text, rows


def answer_captcha(uid, value):
    """Hasil: ok / wrong / expired"""
    st = store.gate_get(uid)
    if not st or (st.get("stage") or "") != "captcha":
        return "expired"
    if int(time.time()) - int(st.get("at") or 0) > CAP_TTL:
        store.gate_clear(uid)
        return "expired"
    try:
        benar = int(value) == int(st.get("answer") or -1)
    except Exception:
        benar = False
    if not benar:
        # soal baru supaya tidak bisa brute force pilihan yang sama
        return "wrong"
    if vplink():
        store.gate_set(uid, "vplink", "", 0)
    else:
        store.gate_set(uid, "key", "", int(time.time()) + GATE_TTL)
    store.log_event(uid, "gate_captcha", "ok")
    return "ok"


def confirm_vplink(uid):
    """Hasil: ok / wait / expired"""
    st = store.gate_get(uid)
    if not st or (st.get("stage") or "") != "vplink":
        return "expired"
    left = wait_seconds() - (int(time.time()) - int(st.get("at") or 0))
    if left > 0:
        return "wait"
    store.gate_set(uid, "key", "", int(time.time()) + GATE_TTL)
    store.log_event(uid, "gate_vplink", "ok")
    return "ok"


def gate_reset(uid):
    store.gate_clear(uid)


# ------------------------------------------------------------- layar gate ---
def _rows_key():
    return [
        [{"text": "🔑 Buka Halaman Getkey", "url": url()}],
        [{"text": "📋 Tempel Key", "data": "a|keyin"}],
        [{"text": "👑 Status key", "data": "a|keystatus"}, {"text": "⬅️ Menu", "data": "m|home"}],
    ]


def _rows_vplink():
    rows = []
    vp = vplink()
    if vp:
        rows.append([{"text": "🔗 Buka VPLink", "url": vp}])
    rows.append([{"text": "✅ Sudah selesai, lanjut", "data": "g|vpok"}])
    rows.append([{"text": "⬅️ Menu", "data": "m|home"}])
    return rows


def vplink_text():
    vp = vplink()
    return ("🔗 <b>Langkah 2 dari 3 — Buka VPLink</b>\n\n"
            "1. Tekan tombol <b>Buka VPLink</b> di bawah\n"
            "2. Selesaikan halamannya sampai muncul tombol <i>Lanjut / Continue / Skip</i>\n"
            "3. Balik ke sini, tekan <b>✅ Sudah selesai, lanjut</b>\n\n"
            "Tunggu minimal <b>%d detik</b> setelah captcha sebelum bisa lanjut.\n\n"
            "Link: %s") % (wait_seconds(), esc(vp or "-"))


def screen(uid):
    """Return (kind, teks, rows) sesuai tahap user sekarang."""
    stage = gate_stage(uid)
    if stage == "key":
        return "key", panel_text(), _rows_key()
    if stage == "vplink":
        return "vplink", vplink_text(), _rows_vplink()
    # none / captcha -> selalu bikin soal baru
    text, rows = start_captcha(uid)
    return "captcha", text, rows


# ------------------------------------------------------------------ redeem --
def redeem(uid, raw_key):
    """Return (ok: bool, pesan_html: str)."""
    if not gate_passed(uid) and not security.is_admin(uid):
        stage = gate_stage(uid)
        if stage == "vplink":
            return False, ("🔗 Selesaikan dulu langkah vplink ya.\n\n"
                           "Ketik /getkey untuk lanjut.")
        return False, ("🔐 Verifikasi dulu sebelum pakai key.\n\n"
                       "Ketik /getkey — alurnya: <b>captcha → vplink → key</b>.")

    key = normalize(raw_key)
    if not key:
        return False, "Kirim key-nya ya. Contoh: <code>/key ABCD-1234</code>"
    if not KEY_RE.match(key):
        return False, "Format key nggak valid. Salin ulang persis dari halaman getkey."
    if _fail_count(uid) >= _FAIL_MAX:
        return False, "⏳ Terlalu banyak percobaan key. Coba lagi 10 menit lagi ya."

    used = store.key_get(key)
    if used and used.get("used_by") and int(used["used_by"]) != int(uid):
        return False, "❌ Key ini sudah dipakai akun lain. Ambil key baru di halaman getkey."
    if used and used.get("used_by") and int(used["used_by"]) == int(uid):
        return False, "Key ini sudah kamu pakai. Ambil key baru kalau mau nambah masa aktif."

    ok = _remote_ok(key)
    if ok is False:
        _add_fail(uid)
        return False, "❌ Key tidak dikenali situs getkey. Pastikan kamu menyalin key yang benar."

    now = int(time.time())
    add = hours() * 3600
    current = store.premium_until(uid)
    until = max(now, current) + add
    store.grant_key(uid, key, until)
    store.log_event(uid, "getkey", key[:40])
    _FAIL.pop(uid, None)

    return True, (
        "✅ <b>Key aktif!</b>\n\n"
        "Key: <code>%s</code>\n"
        "Status: 👑 <b>Premium</b>\n"
        "Aktif sampai: <b>%s</b> (%d jam)\n\n"
        "Fitur premium langsung kebuka: riwayat percakapan, jawaban AI lebih panjang, "
        "dan prioritas antrean.\n"
        "Mau nambah masa aktif? Ambil key baru, tinggal tempel lagi — waktunya otomatis ditambah."
    ) % (key, pretty_until(until), hours())


def status_text(uid):
    until = store.premium_until(uid)
    now = int(time.time())
    if until > now:
        left = until - now
        jam = left // 3600
        menit = (left % 3600) // 60
        return ("👑 <b>Status key kamu</b>\n\nAktif sampai <b>%s</b>\n"
                "Sisa: %d jam %d menit" % (pretty_until(until), jam, menit))
    return ("👑 <b>Status key kamu</b>\n\nBelum ada key aktif.\n"
            "Tekan tombol di bawah untuk ambil key.")


def panel_text():
    lines = ["🔑 <b>Ambil Key Premium</b>", ""]
    if gate_on():
        lines.append("Alurnya <b>3 langkah</b>, harus berurutan:")
        lines.append("1️⃣ <b>Verifikasi keamanan</b> (captcha)")
        lines.append("2️⃣ <b>Buka VPLink</b>" + ("" if vplink() else " — belum diset admin"))
        lines.append("3️⃣ <b>Ambil &amp; tempel key</b>")
        lines.append("")
    else:
        lines.append("Gerbang keamanan: <b>nonaktif</b>")
        lines.append("")
    lines.append("Satu key = Premium <b>%d jam</b> 👑" % hours())
    lines.append("Link getkey: %s" % esc(url()))
    return "\n".join(lines)


# ------------------------------------------------------------------- admin --
def gen_keys(n=1):
    import secrets
    import string
    alphabet = string.ascii_uppercase.replace("O", "").replace("I", "") + "23456789"
    out = []
    for _ in range(max(1, min(int(n), 200))):
        while True:
            chunk = lambda: "".join(secrets.choice(alphabet) for _ in range(4))
            k = "ECL-%s-%s-%s" % (chunk(), chunk(), chunk())
            if not store.key_get(k):
                store.key_add(k)
                out.append(k)
                break
    return out


def admin_stats():
    return store.key_stats()
