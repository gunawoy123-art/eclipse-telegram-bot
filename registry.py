from dataclasses import dataclass
from typing import Callable

# (kunci, emoji, label) sesuai urutan tombol di menu
CATEGORIES = [
    ("ai", "🤖", "Ai"),
    ("downloader", "📥", "Downloader"),
    ("fun", "😄", "Fun"),
    ("game", "🎮", "Game"),
    ("groups", "💬", "Groups"),
    ("internet", "🌐", "Internet"),
    ("main", "⚡", "Main"),
    ("maker", "🖌️", "Maker"),
    ("owner", "👑", "Owner"),
    ("sticker", "🖼️", "Sticker"),
    ("tools", "⚒️", "Tools"),
    ("user", "👤", "User"),
]
CATEGORY_KEYS = [c[0] for c in CATEGORIES]


@dataclass
class Feature:
    name: str
    category: str
    desc: str
    usage: str
    cost: int
    aliases: tuple
    group_only: bool
    owner_only: bool
    admin_only: bool
    handler: Callable


FEATURES: dict = {}


def feature(category, name, desc, usage="", cost=0, aliases=(), group_only=False,
            owner_only=False, admin_only=False):
    if category not in CATEGORY_KEYS:
        raise ValueError(f"kategori tidak dikenal: {category}")

    def deco(fn):
        taken = set(FEATURES) | {a for f in FEATURES.values() for a in f.aliases}
        for n in (name, *aliases):
            if n in taken or n != n.lower():
                raise ValueError(f"nama perintah bentrok atau tidak valid: {n}")
        FEATURES[name] = Feature(name, category, desc, usage, cost, tuple(aliases),
                                 group_only, owner_only, admin_only or False, fn)
        return fn

    return deco


def by_category(key: str) -> list:
    return sorted((f for f in FEATURES.values() if f.category == key), key=lambda f: f.name)


def total_features() -> int:
    return len(FEATURES)
