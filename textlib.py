"""Fungsi murni (tanpa Telegram) untuk fitur Tools dan Fun."""
import ast
import hashlib
import math
import operator as op
import secrets
import string

_BIN = {
    ast.Add: op.add, ast.Sub: op.sub, ast.Mult: op.mul, ast.Div: op.truediv,
    ast.FloorDiv: op.floordiv, ast.Mod: op.mod, ast.Pow: op.pow,
}
_UN = {ast.UAdd: op.pos, ast.USub: op.neg}
_FUNCS = {
    "sqrt": math.sqrt, "sin": math.sin, "cos": math.cos, "tan": math.tan,
    "log": math.log, "log10": math.log10, "abs": abs, "floor": math.floor, "ceil": math.ceil,
}
_CONSTS = {"pi": math.pi, "e": math.e}


def _eval(node, depth=0):
    if depth > 40:
        raise ValueError("Ekspresi terlalu dalam")
    if isinstance(node, ast.Expression):
        return _eval(node.body, depth + 1)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _BIN:
        left = _eval(node.left, depth + 1)
        right = _eval(node.right, depth + 1)
        if isinstance(node.op, ast.Pow) and (abs(right) > 100 or abs(left) > 1e9):
            raise ValueError("Pangkat terlalu besar")
        return _BIN[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UN:
        return _UN[type(node.op)](_eval(node.operand, depth + 1))
    if isinstance(node, ast.Name) and node.id in _CONSTS:
        return _CONSTS[node.id]
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id in _FUNCS and not node.keywords and len(node.args) == 1):
        return _FUNCS[node.func.id](_eval(node.args[0], depth + 1))
    raise ValueError("Ekspresi tidak didukung")


def safe_calc(expr: str) -> str:
    expr = expr.strip()
    if not expr or len(expr) > 120:
        raise ValueError("Ekspresi kosong atau terlalu panjang (maks 120 karakter)")
    expr = expr.replace("^", "**").replace("×", "*").replace("÷", "/")
    try:
        value = _eval(ast.parse(expr, mode="eval"))
    except (SyntaxError, TypeError):
        raise ValueError("Ekspresi tidak valid")
    except ZeroDivisionError:
        raise ValueError("Tidak bisa dibagi nol")
    except (OverflowError, MemoryError):
        raise ValueError("Hasil terlalu besar")
    except ValueError as e:
        raise ValueError(str(e) or "Nilai di luar domain fungsi")
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            raise ValueError("Hasil tidak terdefinisi")
        if value.is_integer() and abs(value) < 1e15:
            return str(int(value))
        return f"{value:.10g}"
    return str(value)


MORSE = {
    "A": ".-", "B": "-...", "C": "-.-.", "D": "-..", "E": ".", "F": "..-.", "G": "--.", "H": "....",
    "I": "..", "J": ".---", "K": "-.-", "L": ".-..", "M": "--", "N": "-.", "O": "---", "P": ".--.",
    "Q": "--.-", "R": ".-.", "S": "...", "T": "-", "U": "..-", "V": "...-", "W": ".--", "X": "-..-",
    "Y": "-.--", "Z": "--..", "0": "-----", "1": ".----", "2": "..---", "3": "...--", "4": "....-",
    "5": ".....", "6": "-....", "7": "--...", "8": "---..", "9": "----.", ".": ".-.-.-", ",": "--..--",
    "?": "..--..", "!": "-.-.--", "/": "-..-.", "-": "-....-",
}
_MORSE_REV = {v: k for k, v in MORSE.items()}


def to_morse(text: str) -> str:
    words = []
    for word in text.upper().split():
        words.append(" ".join(MORSE.get(ch, "?") for ch in word))
    return " / ".join(words)


def from_morse(code: str) -> str:
    words = []
    for word in code.strip().split("/"):
        words.append("".join(_MORSE_REV.get(sym, "?") for sym in word.split()))
    return " ".join(words)


def generate_password(length: int = 16) -> str:
    if not 8 <= length <= 64:
        raise ValueError("Panjang harus 8 sampai 64")
    sets = [string.ascii_lowercase, string.ascii_uppercase, string.digits, "!@#$%^&*()-_=+"]
    chars = [secrets.choice(s) for s in sets]
    pool = "".join(sets)
    chars += [secrets.choice(pool) for _ in range(length - len(chars))]
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)


HASHES = ("md5", "sha1", "sha256", "sha512")


def hash_text(algo: str, text: str) -> str:
    algo = algo.lower()
    if algo not in HASHES:
        raise ValueError("Algoritma: " + ", ".join(HASHES))
    return hashlib.new(algo, text.encode("utf-8")).hexdigest()


_UNITS = {
    "panjang": {"m": 1, "km": 1000, "cm": 0.01, "mm": 0.001, "mi": 1609.344, "ft": 0.3048, "in": 0.0254, "yd": 0.9144},
    "massa": {"kg": 1, "g": 0.001, "mg": 1e-6, "lb": 0.45359237, "oz": 0.028349523125, "ton": 1000},
    "data": {"b": 1, "kb": 1024, "mb": 1024 ** 2, "gb": 1024 ** 3, "tb": 1024 ** 4},
    "waktu": {"ms": 0.001, "s": 1, "min": 60, "jam": 3600, "hari": 86400},
}
_TEMPS = {"c", "f", "k"}


def convert(value: float, src: str, dst: str) -> float:
    src, dst = src.lower(), dst.lower()
    if src in _TEMPS and dst in _TEMPS:
        kelvin = {"c": value + 273.15, "f": (value - 32) * 5 / 9 + 273.15, "k": value}[src]
        if kelvin < 0:
            raise ValueError("Suhu di bawah nol mutlak")
        return {"c": kelvin - 273.15, "f": (kelvin - 273.15) * 9 / 5 + 32, "k": kelvin}[dst]
    for table in _UNITS.values():
        if src in table and dst in table:
            return value * table[src] / table[dst]
    raise ValueError("Satuan tidak dikenali atau tidak sejenis")


def ship_percent(a: str, b: str) -> int:
    names = sorted([a.strip().lower(), b.strip().lower()])
    digest = hashlib.sha256("|".join(names).encode("utf-8")).digest()
    return int.from_bytes(digest[:4], "big") % 101
