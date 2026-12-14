# -*- coding: utf-8 -*-
"""Mini-game sederhana yang berjalan tanpa API key."""
import random

def coin(): return random.choice(("🪙 Kepala", "🪙 Ekor"))
def guess_start(): return random.randint(1, 20)
def guess_result(secret, value):
    try: n=int(value)
    except (TypeError, ValueError): return "invalid"
    if not 1 <= n <= 20: return "range"
    if n == int(secret): return "win"
    return "higher" if n < int(secret) else "lower"
