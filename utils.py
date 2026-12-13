import ipaddress
import socket
from datetime import datetime
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

import config


def now_local() -> datetime:
    return datetime.now(ZoneInfo(config.TZ_NAME))


def today_str() -> str:
    return now_local().strftime("%Y-%m-%d")


def greeting(hour: int) -> str:
    if 4 <= hour < 11:
        return "Good Morning"
    if 11 <= hour < 15:
        return "Good Afternoon"
    if 15 <= hour < 18:
        return "Good Afternoon"
    if 18 <= hour < 22:
        return "Good Evening"
    return "Good Night"


def format_uptime(seconds: float) -> str:
    s = int(seconds)
    d, rem = divmod(s, 86400)
    h, rem = divmod(rem, 3600)
    m, sec = divmod(rem, 60)
    return f"{d:02d}H {h:02d}J {m:02d}M {sec:02d}D"


def fmt_int(n) -> str:
    return f"{int(n):,}".replace(",", ".")


def split_message(text: str, limit: int = 4000) -> list:
    if len(text) <= limit:
        return [text]
    parts, cur = [], ""
    for line in text.split("\n"):
        while len(line) > limit:
            if cur:
                parts.append(cur)
                cur = ""
            parts.append(line[:limit])
            line = line[limit:]
        if cur and len(cur) + len(line) + 1 > limit:
            parts.append(cur)
            cur = line
        else:
            cur = f"{cur}\n{line}" if cur else line
    if cur:
        parts.append(cur)
    return parts


def is_public_http_url(url: str) -> bool:
    """True hanya jika URL http(s) dan semua alamat IP-nya publik (blokir localhost/jaringan privat)."""
    try:
        p = urlparse(url)
        if p.scheme not in ("http", "https") or not p.hostname:
            return False
        port = p.port or (443 if p.scheme == "https" else 80)
        infos = socket.getaddrinfo(p.hostname, port, proto=socket.IPPROTO_TCP)
        return bool(infos) and all(ipaddress.ip_address(i[4][0]).is_global for i in infos)
    except (ValueError, OSError):
        return False
