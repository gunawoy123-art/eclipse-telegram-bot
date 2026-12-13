import os
import sqlite3
import threading
import time

import config
import utils


class DB:
    def __init__(self, path: str):
        folder = os.path.dirname(path)
        if folder:
            os.makedirs(folder, exist_ok=True)
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.lock = threading.Lock()
        with self.lock:
            self.conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS users(
                    id INTEGER PRIMARY KEY,
                    username TEXT NOT NULL DEFAULT '',
                    name TEXT NOT NULL DEFAULT '',
                    limit_left INTEGER NOT NULL,
                    exp INTEGER NOT NULL,
                    premium INTEGER NOT NULL DEFAULT 0,
                    banned INTEGER NOT NULL DEFAULT 0,
                    joined REAL NOT NULL,
                    last_reset TEXT NOT NULL DEFAULT '',
                    last_daily TEXT NOT NULL DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS chats(
                    id INTEGER PRIMARY KEY,
                    title TEXT NOT NULL DEFAULT '',
                    welcome INTEGER NOT NULL DEFAULT 0,
                    antilink INTEGER NOT NULL DEFAULT 0,
                    rules TEXT NOT NULL DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS kv(k TEXT PRIMARY KEY, v TEXT NOT NULL);
                """
            )
            self.conn.commit()

    def _exec(self, sql, params=()):
        with self.lock:
            cur = self.conn.execute(sql, params)
            self.conn.commit()
            return cur

    def _one(self, sql, params=()):
        with self.lock:
            return self.conn.execute(sql, params).fetchone()

    def _all(self, sql, params=()):
        with self.lock:
            return self.conn.execute(sql, params).fetchall()

    # ---- users ----
    def get_user(self, uid: int):
        return self._one("SELECT * FROM users WHERE id=?", (uid,))

    def touch_user(self, uid: int, username: str, name: str):
        today = utils.today_str()
        row = self.get_user(uid)
        if row is None:
            self._exec(
                "INSERT INTO users(id,username,name,limit_left,exp,joined,last_reset) VALUES(?,?,?,?,?,?,?)",
                (uid, username, name, config.FREE_LIMIT, config.START_EXP, time.time(), today),
            )
        else:
            if row["username"] != username or row["name"] != name:
                self._exec("UPDATE users SET username=?, name=? WHERE id=?", (username, name, uid))
            if row["last_reset"] != today:
                self._exec(
                    "UPDATE users SET limit_left=MAX(limit_left, ?), last_reset=? WHERE id=?",
                    (config.FREE_LIMIT, today, uid),
                )
        return self.get_user(uid)

    def use_limit(self, uid: int, n: int = 1) -> bool:
        with self.lock:
            cur = self.conn.execute(
                "UPDATE users SET limit_left=limit_left-? WHERE id=? AND limit_left>=?", (n, uid, n)
            )
            self.conn.commit()
            return cur.rowcount == 1

    def refund_limit(self, uid: int, n: int = 1) -> None:
        self._exec("UPDATE users SET limit_left=limit_left+? WHERE id=?", (n, uid))

    def add_limit(self, uid: int, n: int) -> bool:
        return self._exec("UPDATE users SET limit_left=MAX(0, limit_left+?) WHERE id=?", (n, uid)).rowcount == 1

    def add_exp(self, uid: int, n: int) -> None:
        self._exec("UPDATE users SET exp=MAX(0, exp+?) WHERE id=?", (n, uid))

    def spend_exp(self, uid: int, n: int) -> bool:
        return self._exec("UPDATE users SET exp=exp-? WHERE id=? AND exp>=?", (n, uid, n)).rowcount == 1

    def set_flag(self, uid: int, flag: str, value: bool) -> bool:
        if flag not in ("premium", "banned"):
            raise ValueError(flag)
        return self._exec(f"UPDATE users SET {flag}=? WHERE id=?", (int(value), uid)).rowcount == 1

    def claim_daily(self, uid: int) -> bool:
        today = utils.today_str()
        cur = self._exec(
            "UPDATE users SET last_daily=?, limit_left=limit_left+?, exp=exp+? WHERE id=? AND last_daily<>?",
            (today, config.DAILY_LIMIT_BONUS, config.DAILY_EXP_BONUS, uid, today),
        )
        return cur.rowcount == 1

    def count_users(self) -> int:
        return self._one("SELECT COUNT(*) AS n FROM users")["n"]

    def all_user_ids(self) -> list:
        return [r["id"] for r in self._all("SELECT id FROM users WHERE banned=0")]

    def top_exp(self, n: int = 10):
        return self._all("SELECT * FROM users ORDER BY exp DESC LIMIT ?", (n,))

    def latest_users(self, n: int = 15):
        return self._all("SELECT * FROM users ORDER BY joined DESC LIMIT ?", (n,))

    # ---- chats ----
    def get_chat(self, chat_id: int, title: str = ""):
        row = self._one("SELECT * FROM chats WHERE id=?", (chat_id,))
        if row is None:
            self._exec("INSERT INTO chats(id,title) VALUES(?,?)", (chat_id, title))
            row = self._one("SELECT * FROM chats WHERE id=?", (chat_id,))
        return row

    def set_chat(self, chat_id: int, **fields) -> None:
        allowed = {"title", "welcome", "antilink", "rules"}
        if not fields or not set(fields) <= allowed:
            raise ValueError("kolom tidak valid")
        self.get_chat(chat_id)
        sets = ", ".join(f"{k}=?" for k in fields)
        self._exec(f"UPDATE chats SET {sets} WHERE id=?", (*fields.values(), chat_id))

    def count_chats(self) -> int:
        return self._one("SELECT COUNT(*) AS n FROM chats")["n"]

    # ---- kv ----
    def kv_get(self, key: str):
        row = self._one("SELECT v FROM kv WHERE k=?", (key,))
        return row["v"] if row else None

    def kv_set(self, key: str, value: str) -> None:
        self._exec("INSERT INTO kv(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (key, value))

    def backup_to(self, path: str) -> None:
        dst = sqlite3.connect(path)
        try:
            with self.lock:
                self.conn.backup(dst)
        finally:
            dst.close()
