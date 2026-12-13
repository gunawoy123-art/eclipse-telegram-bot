"""Anti-spam, anti-flood, rate limit (dalam memori)."""
import threading
import time
from collections import defaultdict, deque

from dbi import db

RATE_WINDOW = 60     # detik
RATE_MAX = 25        # maks pesan / menit / user
FLOOD_DUP = 4        # pesan identik beruntun
FLOOD_WINDOW = 12    # detik
MUTE_TIME = 45       # detik hukuman spam

_LOCK = threading.Lock()
_HITS = defaultdict(lambda: deque(maxlen=60))
_LAST = {}
_MUTE = {}


def check(uid: int, text: str = ""):
    """Return (ok, alasan). alasan: None / 'mute' / 'rate' / 'flood'."""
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
            db.log_event(uid, "rate_limit", ">%d pesan/menit" % RATE_MAX)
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
                    db.log_event(uid, "flood", text[:60])
                    return False, "flood"
            else:
                _LAST[uid] = (text, 1, now)
    return True, None


def mute_left(uid: int) -> int:
    return max(0, int(_MUTE.get(uid, 0) - time.time()))
