"""
ai.py — shim untuk menu.py.
semua panggilan diteruskan ke ai_chain (Claude stealth + BG uncensored fallback).
"""
from features import ai_chain as _c  # noqa: F401

ready = _c.ready
ask = _c.ask
chat = _c.chat
handle_model_command = _c.handle_model_command
image = _c.image
build_prompt = _c.build_prompt
translate = _c.translate
summarize = _c.summarize
code = _c.code
article = _c.article
brainstorm = _c.brainstorm
solve = _c.solve
clear = _c.clear


def __getattr__(name):
    def _fallback(*args, **kwargs):
        text = " ".join(str(a) for a in args if isinstance(a, str)).strip()
        if not text:
            return "⚠️ fungsi tidak dikenal."
        return _c.ask(text, uid=kwargs.get("uid"))
    return _fallback