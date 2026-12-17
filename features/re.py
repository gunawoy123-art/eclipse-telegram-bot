"""
re.py — wrapper objdump/strings/readelf.
dua format:
  re disasm /file
  disasm /file
"""
import subprocess, shutil, os


def _run(cmd: list[str], timeout: int = 30) -> str:
    if not shutil.which(cmd[0]):
        return f"tool tidak terpasang: {cmd[0]}"
    try:
        r = subprocess.run(cmd, capture_output=True, text=True,
                           timeout=timeout, errors="replace")
        return (r.stdout or r.stderr or "")[:6000]
    except subprocess.TimeoutExpired:
        return f"timeout ({timeout}s)"
    except Exception as e:
        return f"error: {e}"


SAMPLES_DIR = os.environ.get("RE_SAMPLES_DIR", os.path.join(os.getcwd(), "samples"))


def _allowed(path: str) -> bool:
    """Cuma boleh baca file di folder samples/ (biar nggak bisa
    `strings /root/.env` atau baca token/DB lewat bot)."""
    try:
        real = os.path.realpath(path)
        base = os.path.realpath(SAMPLES_DIR)
        return real == base or real.startswith(base + os.sep)
    except Exception:
        return False


def _do(action: str, path: str) -> str:
    if not os.path.isfile(path):
        return f"file nggak ada: {path}"
    if not _allowed(path):
        return ("Path di luar folder `samples/`. Taruh file yang mau dianalisa "
                f"di `{SAMPLES_DIR}` lalu pakai nama filenya saja.")
    if action == "strings":
        return _run(["strings", "-n", "5", path])
    if action == "headers":
        return _run(["readelf", "-h", path])
    if action == "disasm":
        return _run(["objdump", "-d", path], timeout=60)
    if action == "symbols":
        return _run(["readelf", "-s", path])
    if action == "info":
        return _run(["file", path]) + "\n\n" + _run(["readelf", "-h", path])
    return f"aksi nggak dikenal: {action}"


def re_cmd(text: str) -> str:
    parts = text.strip().split()

    if len(parts) >= 3 and parts[0].lower() == "re":
        return _do(parts[1].lower(), parts[2])

    if len(parts) >= 2:
        action = parts[0].lower()
        path = parts[1]
        if action in ("disasm", "strings", "readelf", "objdump",
                      "symbols", "headers", "info"):
            if action in ("readelf", "objdump"):
                action = "headers" if action == "readelf" else "disasm"
            return _do(action, path)

    return ("format: `re <aksi> <file>` atau `<aksi> <file>`\n"
            "aksi: strings, headers, disasm, symbols, info")
