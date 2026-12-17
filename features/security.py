# -*- coding: utf-8 -*-
"""Anti-spam, anti-flood, rate limit, verifikasi user baru."""
import os
import time
import threading
from collections import defaultdict, deque

import store

# --- batas (bisa diubah lewat /admin set) ---
RATE_WINDOW = 60          # detik
RATE_MAX = 25             # maks pesan / menit / user
FLOOD_DUP = 4             # pesan identik beruntun
FLOOD_WINDOW = 12         # dalam detik
MUTE_TIME = 45            # detik hukuman spam

_LOCK = threading.Lock()
_HITS = defaultdict(lambda: deque(maxlen=60))     # uid -> timestamps
_LAST = {}                                        # uid -> (text, count, ts)
_MUTE = {}                                        # uid -> sampai kapan
_CAPTCHA = {}                                     # uid -> ts

def _env_owner():
    raw = (os.environ.get("OWNER_ID") or os.environ.get("ADMIN_ID") or "").strip()
    if raw.lstrip("-").isdigit():
        return int(raw)
    return 7948727312          # default pemilik repo; ganti lewat env OWNER_ID


OWNER_ADMIN_ID = _env_owner()
ADMINS = {OWNER_ADMIN_ID}


def load_admins():
    """Admin dari env ADMIN_IDS (pisah koma) atau file admins.txt."""
    ADMINS.clear()
    ADMINS.add(OWNER_ADMIN_ID)
    raw = os.environ.get("ADMIN_IDS", "")
    p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "admins.txt")
    if os.path.exists(p):
        try:
            raw += "," + open(p, encoding="utf-8", errors="ignore").read().replace("\n", ",")
        except Exception:
            pass
    for part in raw.split(","):
        part = part.strip()
        if part.lstrip("-").isdigit():
            ADMINS.add(int(part))
    return ADMINS


def is_admin(uid):
    return uid in ADMINS


def claim_admin(uid):
    """Daftarkan admin pertama kalau belum ada admin sama sekali."""
    global ADMINS
    if ADMINS:
        return False
    p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "admins.txt")
    try:
        with open(p, "a", encoding="utf-8") as f:
            f.write("%d\n" % uid)
    except Exception:
        return False
    ADMINS.add(int(uid))
    store.log_event(uid, "admin_claim", "admin pertama")
    return True


# ------------------------------------------------------------- spam check ---
def check(uid, text=""):
    """Return (ok, reason). reason: None / 'mute' / 'rate' / 'flood'."""
    now = time.time()
    with _LOCK:
        until = _MUTE.get(uid)
        if until and until > now:
            return False, "mute"
        if until and until <= now:
            _MUTE.pop(uid, None)

        hits = _HITS[uid]
        while hits and now - hits[0] > RATE_WINDOW:
            hits.popleft()
        if len(hits) >= RATE_MAX:
            _MUTE[uid] = now + MUTE_TIME
            store.log_event(uid, "rate_limit", ">%d pesan/menit" % RATE_MAX)
            return False, "rate"
        hits.append(now)

        if text and len(text) > 2:
            last = _LAST.get(uid)
            if last and last[0] == text and now - last[2] < FLOOD_WINDOW:
                cnt = last[1] + 1
                _LAST[uid] = (text, cnt, now)
                if cnt >= FLOOD_DUP:
                    _MUTE[uid] = now + MUTE_TIME
                    _LAST.pop(uid, None)
                    store.log_event(uid, "flood", text[:60])
                    return False, "flood"
            else:
                _LAST[uid] = (text, 1, now)
    return True, None


def mute_left(uid):
    until = _MUTE.get(uid, 0)
    left = int(until - time.time())
    return max(0, left)


# --------------------------------------------------------------- captcha ---
def need_captcha(uid):
    u = store.get_user(uid) or {}
    return not bool(u.get("verified"))


def mark_captcha(uid):
    _CAPTCHA[uid] = int(time.time())


def verify(uid):
    _CAPTCHA.pop(uid, None)
    store.set_field(uid, "verified", 1)
    store.log_event(uid, "verified", "")


def active_users():
    with _LOCK:
        return len(_HITS)
