"""
ai.py — shim untuk menu.py.
semua panggilan (ask/image/translate/...) diteruskan ke ai_chain (BG ROOT).
fungsi yang belum didefinisikan otomatis fallback ke ask().
"""
from features import ai_chain as _c  # noqa: F401

ready = _c.ready
ask = _c.ask
chat = _c.chat
get_model = _c.get_model
set_model = _c.set_model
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
    """fallback: ai.foo(...) apapun -> ask()."""
    def _fallback(*args, **kwargs):
        text = " ".join(str(a) for a in args if isinstance(a, str)).strip()
        if not text:
            return "⚠️ fungsi tidak dikenal."
        return _c.ask(text, uid=kwargs.get("uid"))
    return _fallback