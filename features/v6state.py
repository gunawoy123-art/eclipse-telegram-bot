# -*- coding: utf-8 -*-
"""State kecil untuk menu V6 (input yang sedang ditunggu bot)."""
import time

STATE = {}
TTL = 900


def set_state(uid, kind, extra=None):
    STATE[uid] = {"kind": kind, "extra": extra, "ts": time.time()}


def pop_state(uid):
    st = STATE.pop(uid, None)
    if not st:
        return None
    if time.time() - st.get("ts", 0) > TTL:
        return None
    return st


def peek(uid):
    st = STATE.get(uid)
    if not st:
        return None
    if time.time() - st.get("ts", 0) > TTL:
        STATE.pop(uid, None)
        return None
    return st


def clear(uid):
    STATE.pop(uid, None)
