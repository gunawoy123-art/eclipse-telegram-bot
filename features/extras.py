"""
extras.py — web search, RAG dokumen, code runner.
"""
import os
import re
import glob
import subprocess
import time
import urllib.parse

DOCS_DIR = "out/docs"
RUN_DIR = "out/run"
os.makedirs(DOCS_DIR, exist_ok=True)
os.makedirs(RUN_DIR, exist_ok=True)


# ------------------------------------------------------------ web search ----

def web_search(query: str, n: int = 5) -> str:
    if not query or not query.strip():
        return "query kosong."
    try:
        import requests
        r = requests.post(
            "https://html.duckduckgo.com/html/",
            data={"q": query},
            timeout=20,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        if r.status_code != 200:
            return f"search gagal (HTTP {r.status_code})"
        html = r.text
        items = re.findall(
            r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>',
            html, re.S)
        snippets = re.findall(
            r'<a[^>]+class="result__snippet"[^>]*>(.*?)</a>', html, re.S)
        if not items:
            return "nggak ada hasil."

        def clean(s):
            return re.sub(r"<[^>]+>", "", s).strip()

        lines = []
        for i, (href, title) in enumerate(items[:n]):
            if href.startswith("//duckduckgo.com/l/?uddg="):
                q = href.split("uddg=", 1)[1].split("&")[0]
                href = urllib.parse.unquote(q)
            title_c = clean(title)
            snip = clean(snippets[i]) if i < len(snippets) else ""
            lines.append(f"{i+1}. {title_c}\n   {href}\n   {snip[:160]}")
        return "\n\n".join(lines)
    except Exception as e:
        return f"search error: {e}"


# --------------------------------------------------------------- RAG doc ----

def list_docs():
    files = glob.glob(os.path.join(DOCS_DIR, "*"))
    return [os.path.basename(f) for f in files]


def save_doc(name: str, content: str) -> str:
    safe = re.sub(r"[^\w\-.]+", "_", name)[:60]
    path = os.path.join(DOCS_DIR, safe)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content or "")
    return path


def doc_search(query: str, top: int = 3) -> str:
    if not query or not query.strip():
        return "query kosong."
    q_words = [w for w in re.findall(r"\w+", query.lower()) if len(w) > 2]
    if not q_words:
        return "query terlalu pendek."

    results = []
    for fn in list_docs():
        p = os.path.join(DOCS_DIR, fn)
        try:
            txt = open(p, encoding="utf-8", errors="ignore").read()
        except Exception:
            continue
        low = txt.lower()
        score = sum(low.count(w) for w in q_words)
        if score == 0:
            continue
        idx = low.find(q_words[0])
        if idx < 0:
            idx = 0
        start = max(0, idx - 120)
        end = min(len(txt), idx + 280)
        snippet = txt[start:end].replace("\n", " ")
        results.append((score, fn, snippet))

    if not results:
        return "nggak ada dokumen yang cocok."
    results.sort(reverse=True)
    lines = []
    for sc, fn, snip in results[:top]:
        lines.append(f"[{fn}] (skor {sc})\n  {snip[:300]}")
    return "\n\n".join(lines)


def handle_doc_command(text: str, uid=None) -> str | None:
    low = text.strip()
    if not low.startswith("/doc"):
        return None
    parts = low.split(maxsplit=2)
    cmd = parts[1].lower() if len(parts) > 1 else ""

    if cmd == "cari" or cmd == "search":
        if len(parts) < 3:
            return "format: `/doc cari <query>`"
        return doc_search(parts[2])
    if cmd == "add" or cmd == "simpan":
        if len(parts) < 3:
            return "format: `/doc add <nama> | <isi teks>`\natau kirim file .txt dengan caption `/doc add <nama>`"
        payload = parts[2]
        if "|" in payload:
            name, content = payload.split("|", 1)
        else:
            name, content = payload[:40], payload
        p = save_doc(name.strip(), content.strip())
        return f"disimpan: `{p}`"
    if cmd == "" or cmd == "list":
        docs = list_docs()
        return "dokumen tersimpan:\n" + ("\n".join(f"• {d}" for d in docs) if docs else "(kosong)")
    return "command: `/doc add <nama> | <isi>`, `/doc cari <query>`, `/doc list`"


# ------------------------------------------------------------ code runner ---

RUN_TIMEOUT = 8


RUN_ALLOW = os.environ.get("RUN_ALLOW", "0").strip().lower() in ("1", "true", "yes")


def _safe_env():
    """Jangan wariskan env bot ke kode yang dijalankan user.
    Tanpa ini, `print(os.environ)` = token bot & API key bocor ke siapa pun."""
    keep = ("PATH", "LANG", "LC_ALL", "TZ", "HOME", "TMPDIR")
    return {k: os.environ[k] for k in keep if k in os.environ}


def run_python(code: str) -> str:
    if not code or not code.strip():
        return "kode kosong."
    if not RUN_ALLOW:
        return ("Fitur /run dimatikan demi keamanan server.\n"
                "Kalau kamu pemilik bot dan memang butuh, set env RUN_ALLOW=1.")
    ts = str(int(time.time()))
    path = os.path.join(RUN_DIR, f"snippet_{ts}.py")
    with open(path, "w", encoding="utf-8") as f:
        f.write(code)
    try:
        r = subprocess.run(
            ["python3", "-I", path],
            capture_output=True, text=True, timeout=RUN_TIMEOUT,
            cwd=RUN_DIR, env=_safe_env(),
        )
        out = (r.stdout or "")[:2500]
        err = (r.stderr or "")[:1000]
        res = ""
        if out:
            res += "```\n" + out + "\n```"
        if err:
            res += "\nstderr:\n```\n" + err + "\n```"
        return res or "(nggak ada output)"
    except subprocess.TimeoutExpired:
        return f"timeout ({RUN_TIMEOUT}s)"
    except Exception as e:
        return f"run error: {e}"
    finally:
        try:
            os.remove(path)
        except Exception:
            pass


def handle_code_command(text: str, uid=None):
    low = text.strip()
    if not low.startswith("/run "):
        return None
    if uid is not None:
        try:
            from features import security as _sec
            if not _sec.is_admin(uid):
                return "Perintah /run khusus admin."
        except Exception:
            pass
    code = low[5:].strip()
    if not code:
        return "format: `/run <kode python>`\ncontoh: `/run print(2+2)`"
    return run_python(code)
