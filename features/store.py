# -*- coding: utf-8 -*-
"""Penyimpanan data bot (SQLite): user, aktivitas, riwayat, blacklist, setting."""
import os
import time
import sqlite3
import threading

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE, "data")
try:
    os.makedirs(DATA_DIR, exist_ok=True)
except Exception:
    pass

DB = os.path.join(DATA_DIR, "bot.db")
_LOCK = threading.RLock()


def _conn():
    c = sqlite3.connect(DB, timeout=15)
    c.row_factory = sqlite3.Row
    try:
        c.execute("PRAGMA journal_mode=WAL")
    except Exception:
        pass
    return c


SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
    uid        INTEGER PRIMARY KEY,
    username   TEXT    DEFAULT '',
    first_name TEXT    DEFAULT '',
    joined     INTEGER DEFAULT 0,
    last_seen  INTEGER DEFAULT 0,
    msgs       INTEGER DEFAULT 0,
    verified   INTEGER DEFAULT 0,
    banned     INTEGER DEFAULT 0,
    premium    INTEGER DEFAULT 0,
    ai_calls   INTEGER DEFAULT 0,
    downloads  INTEGER DEFAULT 0,
    personality TEXT   DEFAULT ''
);
CREATE TABLE IF NOT EXISTS activity(
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    uid    INTEGER,
    ts     INTEGER,
    kind   TEXT,
    detail TEXT
);
CREATE TABLE IF NOT EXISTS history(
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    uid     INTEGER,
    ts      INTEGER,
    kind    TEXT,
    q       TEXT,
    a       TEXT
);
CREATE TABLE IF NOT EXISTS blacklist(
    uid    INTEGER PRIMARY KEY,
    ts     INTEGER,
    reason TEXT
);
CREATE TABLE IF NOT EXISTS settings(
    k TEXT PRIMARY KEY,
    v TEXT
);
CREATE TABLE IF NOT EXISTS gkeys(
    key     TEXT PRIMARY KEY,
    created INTEGER DEFAULT 0,
    uid     INTEGER DEFAULT 0,
    used_by INTEGER DEFAULT 0,
    used_at INTEGER DEFAULT 0,
    src     TEXT    DEFAULT 'web'
);
CREATE TABLE IF NOT EXISTS gate(
    uid    INTEGER PRIMARY KEY,
    stage  TEXT    DEFAULT 'none',
    answer TEXT    DEFAULT '',
    at     INTEGER DEFAULT 0,
    until  INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS feedback(
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    uid      INTEGER,
    username TEXT DEFAULT '',
    text     TEXT,
    ts       INTEGER
);
CREATE TABLE IF NOT EXISTS groups(
    chat_id     INTEGER PRIMARY KEY,
    title       TEXT DEFAULT '',
    welcome     TEXT DEFAULT '',
    leave       TEXT DEFAULT '',
    rules       TEXT DEFAULT '',
    antilink    INTEGER DEFAULT 0,
    antispam    INTEGER DEFAULT 0,
    antiflood   INTEGER DEFAULT 0,
    antiforward INTEGER DEFAULT 0,
    antibot     INTEGER DEFAULT 0,
    antimedia   INTEGER DEFAULT 0,
    added       INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS group_members(
    chat_id    INTEGER,
    uid        INTEGER,
    username   TEXT DEFAULT '',
    first_name TEXT DEFAULT '',
    joined     INTEGER DEFAULT 0,
    warns      INTEGER DEFAULT 0,
    msgs       INTEGER DEFAULT 0,
    PRIMARY KEY(chat_id, uid)
);
CREATE TABLE IF NOT EXISTS group_cmds(
    chat_id INTEGER,
    cmd     TEXT,
    reply   TEXT,
    PRIMARY KEY(chat_id, cmd)
);
CREATE TABLE IF NOT EXISTS group_tags(
    chat_id INTEGER,
    tag     TEXT,
    content TEXT,
    PRIMARY KEY(chat_id, tag)
);
CREATE TABLE IF NOT EXISTS bypass_keys(
    key     TEXT PRIMARY KEY,
    created INTEGER DEFAULT 0,
    note    TEXT DEFAULT '',
    active  INTEGER DEFAULT 1
);
CREATE TABLE IF NOT EXISTS bypass_log(
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    uid    INTEGER,
    ts     INTEGER,
    kind   TEXT,
    url    TEXT,
    result TEXT
);
CREATE TABLE IF NOT EXISTS referrals(
    uid     INTEGER PRIMARY KEY,
    ref_uid INTEGER,
    ts      INTEGER
);
CREATE INDEX IF NOT EXISTS idx_hist_uid ON history(uid, ts);
CREATE INDEX IF NOT EXISTS idx_act_uid  ON activity(uid, ts);
"""


def init():
    with _LOCK:
        c = _conn()
        try:
            c.executescript(SCHEMA)
            try:
                c.execute("ALTER TABLE users ADD COLUMN premium_until INTEGER DEFAULT 0")
            except Exception:
                pass    # kolom sudah ada
            c.commit()
        finally:
            c.close()


def _exec(sql, args=(), fetch=None):
    with _LOCK:
        c = _conn()
        try:
            cur = c.execute(sql, args)
            if fetch == "one":
                r = cur.fetchone()
                c.commit()
                return dict(r) if r else None
            if fetch == "all":
                r = cur.fetchall()
                c.commit()
                return [dict(x) for x in r]
            c.commit()
            return cur.lastrowid
        finally:
            c.close()


# ------------------------------------------------------------------ users ---
def query(sql, args=(), fetch=None):
    """Helper SQL publik untuk modul lain (menu V6 / grup)."""
    try:
        return _exec(sql, args, fetch=fetch)
    except Exception:
        return None if fetch != "all" else []


def touch_user(uid, username="", first_name=""):
    now = int(time.time())
    row = get_user(uid)
    if not row:
        _exec("INSERT INTO users(uid, username, first_name, joined, last_seen, msgs) "
              "VALUES(?,?,?,?,?,1)", (uid, username or "", first_name or "", now, now))
        return get_user(uid)
    _exec("UPDATE users SET last_seen=?, msgs=msgs+1, username=?, first_name=? WHERE uid=?",
          (now, username or row.get("username") or "", first_name or row.get("first_name") or "", uid))
    return get_user(uid)


def get_user(uid):
    return _exec("SELECT * FROM users WHERE uid=?", (uid,), fetch="one")


def set_field(uid, field, value):
    if field not in ("verified", "banned", "premium", "personality", "ai_calls", "downloads", "msgs"):
        return
    _exec("INSERT OR IGNORE INTO users(uid, joined) VALUES(?,?)", (uid, int(time.time())))
    _exec("UPDATE users SET %s=? WHERE uid=?" % field, (value, uid))


def bump(uid, field, n=1):
    if field not in ("ai_calls", "downloads", "msgs"):
        return
    _exec("UPDATE users SET %s=%s+? WHERE uid=?" % (field, field), (n, uid))


def is_premium(uid):
    u = get_user(uid) or {}
    until = premium_until(uid)
    if until:
        return until > int(time.time())
    return bool(u.get("premium"))


def premium_until(uid):
    row = _exec("SELECT premium_until FROM users WHERE uid=?", (uid,), fetch="one")
    try:
        return int((row or {}).get("premium_until") or 0)
    except Exception:
        return 0


def grant_key(uid, key, until_ts):
    """Simpan key yang dipakai + kasih masa premium sampai until_ts."""
    now = int(time.time())
    _exec("INSERT OR IGNORE INTO users(uid, joined) VALUES(?,?)", (uid, now))
    _exec("INSERT INTO gkeys(key, created, uid, used_by, used_at, src) "
          "VALUES(?,?,?,?,?,'web') ON CONFLICT(key) DO UPDATE SET "
          "used_by=excluded.used_by, used_at=excluded.used_at",
          (key, now, uid, uid, now))
    _exec("UPDATE users SET premium=1, premium_until=? WHERE uid=?", (int(until_ts), uid))


def key_get(key):
    return _exec("SELECT * FROM gkeys WHERE key=?", (key,), fetch="one")


def key_add(key, src="admin"):
    _exec("INSERT OR IGNORE INTO gkeys(key, created, src) VALUES(?,?,?)",
          (key, int(time.time()), src))


def key_list(limit=20):
    return _exec("SELECT * FROM gkeys ORDER BY created DESC LIMIT ?", (limit,), fetch="all")


def key_del(key):
    _exec("DELETE FROM gkeys WHERE key=?", (key,))


def key_stats():
    total = _exec("SELECT COUNT(*) n FROM gkeys", fetch="one") or {"n": 0}
    used = _exec("SELECT COUNT(*) n FROM gkeys WHERE used_by>0", fetch="one") or {"n": 0}
    prem = _exec("SELECT COUNT(*) n FROM users WHERE premium_until>?",
                 (int(time.time()),), fetch="one") or {"n": 0}
    return {"total": total["n"], "used": used["n"], "active": prem["n"]}


def set_premium(uid, on=True):
    set_field(uid, "premium", 1 if on else 0)
    try:
        _exec("UPDATE users SET premium_until=0 WHERE uid=?", (uid,))
    except Exception:
        pass


def all_users(limit=20):
    return _exec("SELECT uid, username, first_name, msgs, ai_calls, downloads "
                 "FROM users ORDER BY (msgs+ai_calls*2+downloads*3) DESC LIMIT ?",
                 (limit,), fetch="all")


def leaderboard(limit=10):
    return _exec(
        "SELECT uid, first_name, username, msgs, ai_calls, downloads, premium, "
        "(msgs + ai_calls*2 + downloads*3) AS score FROM users "
        "WHERE banned=0 ORDER BY score DESC LIMIT ?", (limit,), fetch="all")


# --------------------------------------------------------------- activity ---
def log_event(uid, kind, detail=""):
    _exec("INSERT INTO activity(uid, ts, kind, detail) VALUES(?,?,?,?)",
          (uid, int(time.time()), str(kind)[:40], str(detail)[:300]))


def recent_activity(limit=15):
    return _exec("SELECT a.uid, a.ts, a.kind, a.detail, u.first_name, u.username "
                 "FROM activity a LEFT JOIN users u ON u.uid=a.uid "
                 "ORDER BY a.id DESC LIMIT ?", (limit,), fetch="all")


# ---------------------------------------------------------------- history ---
def add_history(uid, kind, q, a):
    _exec("INSERT INTO history(uid, ts, kind, q, a) VALUES(?,?,?,?,?)",
          (uid, int(time.time()), str(kind)[:20], str(q)[:2000], str(a)[:4000]))
    # simpan maksimal 50 per user
    _exec("DELETE FROM history WHERE uid=? AND id NOT IN "
          "(SELECT id FROM history WHERE uid=? ORDER BY id DESC LIMIT 50)", (uid, uid))


def get_history(uid, limit=10):
    return _exec("SELECT ts, kind, q, a FROM history WHERE uid=? ORDER BY id DESC LIMIT ?",
                 (uid, limit), fetch="all")


def clear_history(uid):
    _exec("DELETE FROM history WHERE uid=?", (uid,))


# -------------------------------------------------------------- blacklist ---
def ban(uid, reason=""):
    _exec("INSERT OR REPLACE INTO blacklist(uid, ts, reason) VALUES(?,?,?)",
          (uid, int(time.time()), reason[:200]))
    _exec("INSERT OR IGNORE INTO users(uid, joined) VALUES(?,?)", (uid, int(time.time())))
    set_field(uid, "banned", 1)


def unban(uid):
    _exec("DELETE FROM blacklist WHERE uid=?", (uid,))
    _exec("UPDATE users SET banned=0 WHERE uid=?", (uid,))


def is_banned(uid):
    u = get_user(uid) or {}
    return bool(u.get("banned"))


def blacklist_all():
    return _exec("SELECT uid, ts, reason FROM blacklist ORDER BY ts DESC LIMIT 50", fetch="all")


# --------------------------------------------------------------- settings ---
def set_setting(k, v):
    _exec("INSERT OR REPLACE INTO settings(k, v) VALUES(?,?)", (k, str(v)))

def get_setting(k, default=None):
    r = _exec("SELECT v FROM settings WHERE k=?", (k,), fetch="one")
    return r["v"] if r else default


# ------------------------------------------------------------------- gate ---
def gate_get(uid):
    return _exec("SELECT * FROM gate WHERE uid=?", (uid,), fetch="one")


def gate_set(uid, stage, answer="", until=0):
    now = int(time.time())
    _exec("INSERT OR REPLACE INTO gate(uid, stage, answer, at, until) VALUES(?,?,?,?,?)",
          (uid, stage, str(answer or ""), now, int(until or 0)))
    return gate_get(uid)


def gate_clear(uid):
    _exec("DELETE FROM gate WHERE uid=?", (uid,))


def stats():
    users = _exec("SELECT COUNT(*) n FROM users", fetch="one") or {"n": 0}
    banned = _exec("SELECT COUNT(*) n FROM blacklist", fetch="one") or {"n": 0}
    today = int(time.time()) - 86400
    act = _exec("SELECT COUNT(*) n FROM activity WHERE ts>?", (today,), fetch="one") or {"n": 0}
    prem = _exec("SELECT COUNT(*) n FROM users WHERE premium=1", fetch="one") or {"n": 0}
    hist = _exec("SELECT COUNT(*) n FROM history", fetch="one") or {"n": 0}
    return {"users": users["n"], "banned": banned["n"], "active24": act["n"],
            "premium": prem["n"], "history": hist["n"]}


def all_user_ids(limit=10000):
    """ID seluruh user yang pernah berinteraksi, dibatasi untuk broadcast."""
    return _exec("SELECT uid FROM users ORDER BY joined ASC LIMIT ?", (max(1, min(int(limit), 20000)),), fetch="all")
