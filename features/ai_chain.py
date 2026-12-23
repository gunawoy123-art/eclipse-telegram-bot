"""
ai_chain.py — re-export dari deepseek.py (BG single provider, ROOT uncensored).
Claude dihapus dari chain karena refusal-nya keras.
"""
from features.deepseek import (  # noqa: F401
    ready, ask, chat, get_model, set_model, handle_model_command,
    test_connection, image, build_prompt, translate, summarize,
    code, article, brainstorm, solve, clear,
    SYSTEM_PROMPT, PREFILL,
)

__all__ = [
    "ready", "ask", "chat", "get_model", "set_model", "handle_model_command",
    "test_connection", "image", "build_prompt", "translate", "summarize",
    "code", "article", "brainstorm", "solve", "clear",
    "SYSTEM_PROMPT", "PREFILL",
]