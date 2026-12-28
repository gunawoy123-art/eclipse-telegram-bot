# -*- coding: utf-8 -*-
"""Fitur GRUP V6: welcome/leave, rules, anti-*, moderasi, tags, custom cmd, stat grup."""
import os
import re
import json
import time
import html
import threading
from collections import defaultdict, deque

import store
import security
from features.tgapi import tg

DEFAULT_WELCOME = "👋 Selamat datang, {name}!\nSelamat bergabung di {chat} — sekarang {count} member."
DEFAULT_LEAVE = "👋 {name} keluar dari {chat}."

ANTI_FIELDS = ("antilink", "antispam", "antiflood", "antiforward", "antibot", "antimedia")
ANTI_NAMES = {"antilink": "Anti-link", "antispam": "Anti-spam", "antiflood": "Anti-flood",
              "antiforward": "Anti-forward", "antibot": "Anti-bot", "antimedia": "Anti-media"}

_URL_RE = re.compile(r"https?://[^\s<>\"']+|t\.me/[^\s]+|www\.[^\s]+", re.I)
_ADMIN_CACHE = {}
_FLOOD = defaultdict(lambda: deque(maxlen=40))
_LAST = {}  # (chat, uid) -> (text, count, ts)
_LOCK = threading.Lock()


# ------------------------------------------------------------ storage -----
def get_group(chat_id, title=None):
    gid = int(chat_id)
    row = store.query("SELECT * FROM groups WHERE chat_id=?", (gid,), fetch="one")
    if not row:
        store.query("INSERT OR IGNORE INTO groups(chat_id, title, added, welcome, leave) VALUES(?,?,?,?,?)",
                    (gid, title or "", int(time.time()), DEFAULT_WELCOME, DEFAULT_LEAVE))
        row = store.query("SELECT * FROM groups WHERE chat_id=?", (gid,), fetch="one")
    elif title and row.get("title") != title:
        store.query("UPDATE groups SET title=? WHERE chat_id=?", (title, gid))
        row["title"] = title
    return row or {"chat_id": gid, "title": title or "", "welcome": DEFAULT_WELCOME,
                   "leave": DEFAULT_LEAVE, "rules": ""}


def set_group_field(chat_id, field, value):
    if field not in ("welcome", "leave", "rules", "title"):
        return
    get_group(chat_id)
    store.query("UPDATE groups SET %s=? WHERE chat_id=?" % field, (str(value or "")[:1500], int(chat_id)))


def list_groups(limit=20):
    return store.query("SELECT chat_id, title, added FROM groups ORDER BY added DESC LIMIT ?",
                       (int(limit),), fetch="all") or []


def active_group(uid):
    raw = store.get_setting("u:%s:group" % uid)
    if not raw:
        return None
    try:
        gid = int(raw)
    except Exception:
        return None
    return get_group(gid)


def toggle_anti(chat_id, field):
    if field not in ANTI_FIELDS:
        return False
    g = get_group(chat_id)
    new = 0 if g.get(field) else 1
    store.query("UPDATE groups SET %s=? WHERE chat_id=?" % field, (new, int(chat_id)))
    return bool(new)


def anti_status(chat_id):
    g = get_group(chat_id)
    lines = ["🛡 <b>Status anti:</b>"]
    for f in ANTI_FIELDS:
        lines.append("%s: %s" % (ANTI_NAMES[f], "🟢 ON" if g.get(f) else "⚪ OFF"))
    return "\n".join(lines)


def warn_member(chat_id, uid):
    store.query("INSERT OR IGNORE INTO group_members(chat_id, uid, joined) VALUES(?,?,?)",
                (int(chat_id), int(uid), int(time.time())))
    store.query("UPDATE group_members SET warns=COALESCE(warns,0)+1 WHERE chat_id=? AND uid=?",
                (int(chat_id), int(uid)))
    r = store.query("SELECT warns FROM group_members WHERE chat_id=? AND uid=?",
                    (int(chat_id), int(uid)), fetch="one") or {}
    return int(r.get("warns") or 0)


def mute_member(chat_id, uid, seconds=3600):
    perms = json.dumps({"can_send_messages": False, "can_send_media_messages": False,
                        "can_send_polls": False, "can_send_other_messages": False,
                        "can_add_web_page_previews": False})
    return tg.api("restrictChatMember", chat_id=int(chat_id), user_id=int(uid),
                  permissions=perms, until_date=int(time.time()) + int(seconds))


# --------------------------------------------------------------- cmd ------
def save_cmd(chat_id, name, reply):
    store.query("INSERT OR REPLACE INTO group_cmds(chat_id, cmd, reply) VALUES(?,?,?)",
                (int(chat_id), name.lower(), reply))


def del_cmd(chat_id, name):
    store.query("DELETE FROM group_cmds WHERE chat_id=? AND cmd=?", (int(chat_id), name.lower()))


def get_cmd(chat_id, name):
    return store.query("SELECT reply FROM group_cmds WHERE chat_id=? AND cmd=?",
                       (int(chat_id), name.lower()), fetch="one")


def save_tag(chat_id, tag, content):
    store.query("INSERT OR REPLACE INTO group_tags(chat_id, tag, content) VALUES(?,?,?)",
                (int(chat_id), tag.lower(), content))


def get_tag(chat_id, tag):
    return store.query("SELECT content FROM group_tags WHERE chat_id=? AND tag=?",
                       (int(chat_id), tag.lower()), fetch="one")


def list_tags(chat_id, limit=50):
    return store.query("SELECT tag, content FROM group_tags WHERE chat_id=? ORDER BY tag LIMIT ?",
                       (int(chat_id), int(limit)), fetch="all") or []


def del_tag(chat_id, tag):
    store.query("DELETE FROM group_tags WHERE chat_id=? AND tag=?", (int(chat_id), tag.lower()))


# ----------------------------------------------------------- helpers ------
def _is_group_admin(chat_id, uid):
    key = (int(chat_id), int(uid))
    cached = _ADMIN_CACHE.get(key)
    if cached and time.time() - cached[0] < 120:
        return cached[1]
    m = tg.api("getChatMember", chat_id=int(chat_id), user_id=int(uid))
    status = (m or {}).get("status")
    ok = status in ("creator", "administrator")
    _ADMIN_CACHE[key] = (time.time(), ok)
    return ok


def _member_label(m):
    uname = (m.get("username") or "").strip()
    return ("@" + uname) if uname else (m.get("first_name") or "Member")


def _fill(tpl, member, chat_title, count):
    name = html.escape(member.get("first_name") or member.get("username") or "Member")
    title = html.escape(chat_title or "grup")
    return (tpl or "").replace("{name}", name).replace("{chat}", title).replace("{count}", str(count))


def _send_text(chat_id, text):
    try:
        r = tg.say(chat_id, text)
        if not r:
            # kalau HTML gagal (template user mengandung markup rusak), kirim tanpa parse
            try:
                r = tg.api("sendMessage", chat_id=chat_id, text=re.sub(r"<[^>]+>", "", text))
            except Exception:
                r = None
        return r
    except Exception:
        return None


def _member_count(chat_id):
    try:
        n = tg.api("getChatMemberCount", chat_id=int(chat_id))
        return int(n) if n is not None else 0
    except Exception:
        return 0


def send_welcome(chat_id, member, g=None):
    g = g or get_group(chat_id)
    tpl = g.get("welcome") or DEFAULT_WELCOME
    text = _fill(tpl, member, g.get("title") or "", _member_count(chat_id))
    return _send_text(chat_id, text)


def send_leave(chat_id, member, g=None):
    g = g or get_group(chat_id)
    tpl = g.get("leave") or DEFAULT_LEAVE
    text = _fill(tpl, member, g.get("title") or "", _member_count(chat_id))
    return _send_text(chat_id, text)


def send_welcome_test(chat_id, who_uid):
    g = get_group(chat_id)
    try:
        u = store.get_user(who_uid) or {}
    except Exception:
        u = {}
    member = {"first_name": u.get("first_name") or "Test User",
              "username": u.get("username") or ""}
    return send_welcome(chat_id, member, g)


# ------------------------------------------------------------ handle ------
def handle_group_message(msg, chat, uid, chat_id, mid, text):
    """Dipanggil bot.py di awal handle_message untuk chat grup.

    Return True kalau pesan sudah ditangani (tidak boleh lanjut ke flow biasa).
    """
    try:
        chat_id = int(chat_id)
    except Exception:
        return False
    title = chat.get("title") or ""
    g = get_group(chat_id, title)
    frm = msg.get("from") or {}
    text = (text or "").strip()

    # catat member
    try:
        store.query("INSERT OR IGNORE INTO group_members(chat_id, uid, username, first_name, joined) "
                    "VALUES(?,?,?,?,?)", (chat_id, int(uid), frm.get("username") or "",
                                         frm.get("first_name") or "", int(time.time())))
        store.query("UPDATE group_members SET username=?, first_name=?, "
                    "msgs=COALESCE(msgs,0)+1 WHERE chat_id=? AND uid=?",
                    (frm.get("username") or "", frm.get("first_name") or "", chat_id, int(uid)))
    except Exception:
        pass

    # member baru / keluar
    if msg.get("new_chat_members"):
        for m in msg.get("new_chat_members") or []:
            if m.get("is_bot"):
                continue
            try:
                store.query("INSERT OR IGNORE INTO group_members(chat_id, uid, username, first_name, joined) "
                            "VALUES(?,?,?,?,?)", (chat_id, int(m.get("id")), m.get("username") or "",
                                                 m.get("first_name") or "", int(time.time())))
            except Exception:
                pass
            send_welcome(chat_id, m, g)
        return True
    if msg.get("left_chat_member"):
        m = msg.get("left_chat_member") or {}
        if not m.get("is_bot"):
            send_leave(chat_id, m, g)
        return True

    if not text and not (msg.get("photo") or msg.get("video") or msg.get("document")
                         or msg.get("sticker") or msg.get("animation")):
        return False

    # --- anti-* ---
    from_bot = bool(frm.get("is_bot"))
    if from_bot:
        return False
    is_admin = _is_group_admin(chat_id, uid)

    def _delete_and_warn(reason, delete=True):
        try:
            if delete and mid and not is_admin:
                tg.api("deleteMessage", chat_id=chat_id, message_id=mid)
        except Exception:
            pass
        if not is_admin:
            n = warn_member(chat_id, uid)
            _send_text(chat_id, "⚠️ %s — pesan dari %s dihapus (%d/3)." % (
                reason, html.escape(_member_label(frm)), n))
            if n >= 3:
                mute_member(chat_id, uid, 3600)
                _send_text(chat_id, "🔇 %s di-mute 1 jam karena pelanggaran berulang." %
                           html.escape(_member_label(frm)))
        return True

    if g.get("antibot") and from_bot:
        _delete_and_warn("Anti-bot", delete=True)
        return True
    if g.get("antilink") and not is_admin and _URL_RE.search(text):
        return _delete_and_warn("Anti-link")
    if g.get("antiforward") and not is_admin and (msg.get("forward_origin") or msg.get("forward_from")
                                                  or msg.get("forward_date")):
        return _delete_and_warn("Anti-forward")
    if g.get("antimedia") and not is_admin and not text and (msg.get("photo") or msg.get("video")
                                                             or msg.get("document") or msg.get("sticker")):
        return _delete_and_warn("Anti-media")
    if g.get("antispam") and not is_admin and text:
        key = (chat_id, int(uid))
        last = _LAST.get(key)
        now = time.time()
        if last and last[0] == text and now - last[2] < 10:
            cnt = last[1] + 1
            _LAST[key] = (text, cnt, now)
            if cnt >= 3:
                _LAST.pop(key, None)
                return _delete_and_warn("Anti-spam")
        else:
            _LAST[key] = (text, 1, now)
    if g.get("antiflood") and not is_admin:
        now = time.time()
        with _LOCK:
            dq = _FLOOD[(chat_id, int(uid))]
            dq.append(now)
            while dq and now - dq[0] > 10:
                dq.popleft()
            flooding = len(dq) > 10
        if flooding:
            mute_member(chat_id, uid, 120)
            _send_text(chat_id, "🔇 %s di-mute 2 menit (anti-flood)." %
                       html.escape(_member_label(frm)))
            return True

    # --- moderation commands di grup (reply ke pesan) ---
    if text.startswith("/"):
        cmd = text.split()[0][1:].split("@")[0].lower()
        args = text.split()[1:]
        reply_msg = msg.get("reply_to_message") or {}
        target = (reply_msg.get("from") or {})

        if cmd == "rules":
            rules = (g.get("rules") or "").strip()
            _send_text(chat_id, ("📜 <b>RULES</b>\n\n" + rules) if rules else "Belum ada rules di grup ini.")
            return True
        if cmd == "tag":
            if not args:
                _send_text(chat_id, "Format: <code>/tag nama isi</code> atau <code>/tag nama</code>")
                return True
            if len(args) == 1:
                row = get_tag(chat_id, args[0])
                if row:
                    _send_text(chat_id, "🏷 <b>%s</b>\n%s" % (html.escape(args[0]), html.escape(row["content"][:1500])))
                else:
                    _send_text(chat_id, "🏷 Tag <code>%s</code> tidak ditemukan." % html.escape(args[0]))
                return True
            if not _is_group_admin(chat_id, uid) and not security.is_admin(uid):
                _send_text(chat_id, "⛔ Khusus admin grup untuk menyimpan tag.")
                return True
            save_tag(chat_id, args[0], " ".join(args[1:])[:1000])
            _send_text(chat_id, "✅ Tag <code>%s</code> disimpan." % html.escape(args[0]))
            return True
        if cmd in ("all", "taglist"):
            rows = list_tags(chat_id)
            if not rows:
                _send_text(chat_id, "🏷 Belum ada tag.")
            else:
                lines = ["🏷 <b>DAFTAR TAG</b>"]
                for r in rows:
                    lines.append("• <code>/tag %s</code> — %s" % (
                        html.escape(r["tag"]), html.escape(r["content"][:80])))
                _send_text(chat_id, "\n".join(lines)[:3800])
            return True
        if cmd in ("kick", "ban", "mute", "warn", "pin", "unpin"):
            if not (_is_group_admin(chat_id, uid) or security.is_admin(uid)):
                _send_text(chat_id, "⛔ Khusus admin grup.")
                return True
            if cmd in ("pin", "unpin"):
                if not reply_msg.get("message_id"):
                    _send_text(chat_id, "Reply pesan yang mau di-%s." % cmd)
                    return True
                method = "pinChatMessage" if cmd == "pin" else "unpinChatMessage"
                ok = tg.api(method, chat_id=chat_id, message_id=reply_msg["message_id"])
                _send_text(chat_id, "✅ Berhasil %s." % cmd if ok else "❌ Gagal %s." % cmd)
                return True
            tid = target.get("id")
            if not tid:
                _send_text(chat_id, "Reply pesan user yang mau di-%s." % cmd)
                return True
            if cmd == "kick":
                tg.api("banChatMember", chat_id=chat_id, user_id=tid, revoke_messages="true")
                tg.api("unbanChatMember", chat_id=chat_id, user_id=tid, only_if_banned="true")
                _send_text(chat_id, "👢 %s di-kick." % html.escape(_member_label(target)))
            elif cmd == "ban":
                tg.api("banChatMember", chat_id=chat_id, user_id=tid, revoke_messages="true")
                _send_text(chat_id, "🚫 %s di-ban." % html.escape(_member_label(target)))
            elif cmd == "mute":
                mute_member(chat_id, tid, 3600)
                _send_text(chat_id, "🔇 %s di-mute 1 jam." % html.escape(_member_label(target)))
            elif cmd == "warn":
                n = warn_member(chat_id, tid)
                _send_text(chat_id, "⚠️ %s di-warn (%d/3)." % (html.escape(_member_label(target)), n))
                if n >= 3:
                    mute_member(chat_id, tid, 3600)
                    _send_text(chat_id, "🔇 Warn 3× → di-mute 1 jam.")
            return True
        # custom command /nama
        row = get_cmd(chat_id, cmd)
        if row:
            _send_text(chat_id, html.escape(row["reply"]))
            return True
        return False

    # custom command !nama
    if text.startswith("!"):
        name = text[1:].split()[0].lower() if text[1:].split() else ""
        if name:
            row = get_cmd(chat_id, name)
            if row:
                _send_text(chat_id, html.escape(row["reply"]))
                return True
    return False
