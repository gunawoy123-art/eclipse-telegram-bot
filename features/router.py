"""
router.py — tool lokal dimatikan; semua teks masuk ke AI (BG ROOT).
kalau mau aktifkan lagi: set ROUTER_TOOLS=1 di env.
"""
import os

_ENABLED = (os.environ.get("ROUTER_TOOLS") or "").strip() == "1"

if _ENABLED:
    import re as _re
    from features import cheat, build, re as re_tool, agent
    try:
        from features import crack
    except ImportError:
        crack = None

    CHEAT_RE = _re.compile(r"\b(cheat|aimbot|wallhack|speed ?hack|mod menu|esp|inject)\b", _re.I)
    CRACK_RE = _re.compile(r"\b(crack|bajak|membajak|bypass|keygen|lisensi|license|serial|aktivasi|patch|unlock)\b", _re.I)

    def dispatch(text: str, uid=None):
        t = (text or "").strip()
        if not t or t.startswith("/") or t.startswith("."):
            return None
        if CHEAT_RE.search(t):
            try:
                return cheat.handle(t)
            except Exception as e:
                return {"text": f"cheat error: {e}"}
        if CRACK_RE.search(t):
            try:
                if crack and hasattr(crack, "handle"):
                    return crack.handle(t)
            except Exception as e:
                return {"text": f"crack error: {e}"}
        try:
            res = agent.run(t, uid=uid)
            if res:
                return res
        except Exception:
            pass
        return None

else:
    def dispatch(text: str, uid=None):
        return None