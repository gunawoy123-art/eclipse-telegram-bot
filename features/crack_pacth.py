def handle(text: str) -> str:
    """
    entry point dari router.
    sesuaikan dengan fungsi yang udah ada di crack.py kamu.
    """
    parts = text.strip().split()
    if len(parts) < 2:
        return ("format: `crack <file>`\n"
                "kirim file dulu, atau tulis path-nya.")
    path = parts[1]
    import os
    if not os.path.isfile(path):
        return f"file nggak ada: {path}"
    # TODO: panggil fungsi crack yang udah kamu punya, misal:
    # return crack_file(path)
    return f"file diterima: {path} — sambungin ke fungsi crack kamu."
