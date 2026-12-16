"""
ai.py — shim ke DeepSeek. Gemini dihapus.
semua fungsi lama (ready/ask/handle/reply/chat) diteruskan ke deepseek.py.
"""
from features import deepseek as ds


def ready() -> bool:
    return ds.ready()


def ask(text: str, history=None, uid=None, model=None) -> str:
    return ds.ask(text, history=history, uid=uid, model=model)


def chat(messages, model="deepseek-chat", **kw):
    return ds.chat(messages, model=model, **kw)


def handle(uid, chat_id, mid, text) -> bool:
    if not ds.ready():
        return False
    try:
        from features.tgapi import tg
        hist = []
        try:
            from features import agent as _agent
            turns = _agent.recall(uid, 8)
            hist = [{"role": "user" if t.get("r") == "u" else "assistant",
                     "content": t.get("t", "")} for t in turns]
        except Exception:
            pass
        ans = ds.ask(text, history=hist, uid=uid)
        if not ans:
            return False
        tg.send(chat_id, ans, reply_to=mid)
        try:
            from features import agent as _agent
            _agent.remember(uid, "u", text)
            _agent.remember(uid, "b", ans[:300])
        except Exception:
            pass
        return True
    except Exception:
        return False


def reply(text: str, uid=None) -> str:
    return ds.ask(text, uid=uid)
