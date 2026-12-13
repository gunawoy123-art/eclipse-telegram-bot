"""Pengolah gambar (Pillow). Semua fungsi menerima/mengembalikan bytes."""
import io
import re

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

RES = Image.Resampling.LANCZOS


def _font(size: int):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Pillow lama tanpa parameter size
        return ImageFont.load_default()


def _save(img, fmt: str, **kw) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format=fmt, **kw)
    return buf.getvalue()


def load_image(data: bytes):
    img = Image.open(io.BytesIO(data))
    img.load()
    return ImageOps.exif_transpose(img)


def wrap_text(draw, text: str, font, max_w: float) -> list:
    lines = []
    for para in text.split("\n"):
        cur = ""
        for word in para.split(" "):
            trial = f"{cur} {word}".strip()
            if draw.textlength(trial, font=font) <= max_w:
                cur = trial
                continue
            if cur:
                lines.append(cur)
                cur = ""
            while len(word) > 1 and draw.textlength(word, font=font) > max_w:
                k = len(word)
                while k > 1 and draw.textlength(word[:k], font=font) > max_w:
                    k -= 1
                lines.append(word[:k])
                word = word[k:]
            cur = word
        lines.append(cur)
    return lines


def text_to_image(text: str, side: int = 512) -> bytes:
    """Teks putih bergaris hitam di kanvas transparan (PNG RGBA)."""
    text = text.strip()[:120]
    if not text:
        raise ValueError("Teks kosong")
    img = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    box = side - 40
    fs = 150
    while True:
        font = _font(fs)
        lh = int(fs * 1.25)
        lines = wrap_text(d, text, font, box)
        if len(lines) * lh <= box or fs <= 14:
            break
        fs -= 6
    y0 = (side - len(lines) * lh) / 2
    for i, line in enumerate(lines):
        w = d.textlength(line, font=font)
        d.text(((side - w) / 2, y0 + i * lh), line, font=font, fill=(255, 255, 255, 255),
               stroke_width=max(2, fs // 14), stroke_fill=(0, 0, 0, 255))
    return _save(img, "PNG")


def to_webp_sticker(data: bytes) -> bytes:
    img = load_image(data).convert("RGBA")
    w, h = img.size
    scale = 512 / max(w, h)
    img = img.resize((max(1, round(w * scale)), max(1, round(h * scale))), RES)
    for q in (95, 85, 75, 60, 45):
        out = _save(img, "WEBP", quality=q, method=4)
        if len(out) <= 500 * 1024:
            return out
    raise ValueError("Gambar terlalu kompleks untuk dijadikan stiker")


def webp_to_png(data: bytes) -> bytes:
    return _save(load_image(data).convert("RGBA"), "PNG")


def meme(data: bytes, top: str, bottom: str) -> bytes:
    img = load_image(data).convert("RGB")
    if img.width > 1024:
        img = img.resize((1024, round(img.height * 1024 / img.width)), RES)
    d = ImageDraw.Draw(img)
    fs = max(18, img.width // 11)
    font = _font(fs)
    lh = int(fs * 1.2)
    stroke = max(2, fs // 12)

    def draw_block(text, from_top):
        lines = wrap_text(d, text.upper(), font, img.width - 30)
        y = 10 if from_top else img.height - len(lines) * lh - 10
        for i, line in enumerate(lines):
            w = d.textlength(line, font=font)
            d.text(((img.width - w) / 2, y + i * lh), line, font=font, fill="white",
                   stroke_width=stroke, stroke_fill="black")

    if top.strip():
        draw_block(top.strip(), True)
    if bottom.strip():
        draw_block(bottom.strip(), False)
    return _save(img, "JPEG", quality=90)


FILTERS = ("gray", "blur", "invert", "mirror", "flip", "sepia", "sharpen", "bw")


def apply_filter(data: bytes, name: str) -> bytes:
    name = name.lower()
    if name not in FILTERS:
        raise ValueError("Filter: " + ", ".join(FILTERS))
    img = load_image(data).convert("RGB")
    img.thumbnail((2048, 2048), RES)
    if name == "gray":
        out = ImageOps.grayscale(img)
    elif name == "blur":
        out = img.filter(ImageFilter.GaussianBlur(6))
    elif name == "invert":
        out = ImageOps.invert(img)
    elif name == "mirror":
        out = ImageOps.mirror(img)
    elif name == "flip":
        out = ImageOps.flip(img)
    elif name == "sepia":
        out = ImageOps.colorize(ImageOps.grayscale(img), black="#2b1a0a", white="#f5deb3")
    elif name == "sharpen":
        out = img.filter(ImageFilter.SHARPEN).filter(ImageFilter.SHARPEN)
    else:  # bw
        out = ImageOps.grayscale(img).point(lambda p: 255 if p > 128 else 0)
    return _save(out.convert("RGB"), "JPEG", quality=90)


_HEX = re.compile(r"^#?([0-9a-fA-F]{6})$")


def color_swatch(hex_code: str) -> bytes:
    m = _HEX.match(hex_code.strip())
    if not m:
        raise ValueError("Format warna: #RRGGBB")
    h = m.group(1)
    rgb = tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    img = Image.new("RGB", (400, 240), rgb)
    d = ImageDraw.Draw(img)
    lum = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]
    label = f"#{h.upper()}"
    font = _font(40)
    w = d.textlength(label, font=font)
    d.text(((400 - w) / 2, 100), label, font=font, fill="black" if lum > 140 else "white")
    return _save(img, "PNG")


def make_qr(text: str) -> bytes:
    import qrcode  # impor lambat: hanya dibutuhkan fitur qr

    text = text.strip()
    if not text or len(text) > 1000:
        raise ValueError("Teks kosong atau lebih dari 1000 karakter")
    img = qrcode.make(text)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()
