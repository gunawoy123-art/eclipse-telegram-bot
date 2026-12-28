# -*- coding: utf-8 -*-
"""Menu V6 — BYPASS, GROUP, USER, STATUS, SETTINGS, HELP, FEEDBACK, ADMIN."""
import os
import re
import json
import time
import html
import urllib.parse

from features.tgapi import tg
from features import v6state
from features.v6reg import (
    ACTIONS, INPUTS, DOCS, PHOTOS, e, say, ask, back_kb, nav_kb,
    tmp_path, act, on_input, on_doc, on_photo, pref, pref_on, store_get, store_set,
    URL_RE, UA,
)
import store
import security


def _headers():
    return {"User-Agent": UA, "Accept-Language": "id-ID,id;q=0.9,en;q=0.8"}


def _http_get(url, **kw):
    import requests
    headers = _headers()
    headers.update(kw.pop("headers", {}) or {})
    return requests.get(url, headers=headers, timeout=kw.pop("timeout", 18), **kw)


def _http_post(url, **kw):
    import requests
    headers = _headers()
    headers.update(kw.pop("headers", {}) or {})
    return requests.post(url, headers=headers, timeout=kw.pop("timeout", 18), **kw)


def _v6():
    from features import menu_v6
    return menu_v6


# ============================================================== BYPASS ====
def _log_bypass(uid, kind, url, result):
    try:
        store.query("INSERT INTO bypass_log(uid, ts, kind, url, result) VALUES(?,?,?,?,?)",
                    (uid, int(time.time()), kind[:40], url[:500], (result or "")[:500]))
    except Exception:
        pass


def _resolve_chain(url, max_hops=10):
    import requests
    chain = [url]
    seen = set()
    cur = url
    sess = requests.Session()
    for _ in range(max_hops):
        if cur in seen:
            break
        seen.add(cur)
        try:
            r = sess.get(cur, headers=_headers(), timeout=15, allow_redirects=False)
        except Exception:
            break
        loc = r.headers.get("Location") or r.headers.get("location")
        if loc:
            cur = urllib.parse.urljoin(cur, loc)
            chain.append(cur)
            continue
        body = r.text or ""
        nxt = None
        m = re.search(r'http-equiv=["\']?refresh["\']?[^>]*?url=([^"\'>\s]+)', body, re.I)
        if m:
            nxt = m.group(1)
        if not nxt:
            for pat in (r'window\.location(?:\.href)?\s*=\s*["\']([^"\']+)["\']',
                        r'location\.replace\(\s*["\']([^"\']+)["\']',
                        r'window\.location\.replace\(\s*["\']([^"\']+)["\']'):
                mm = re.search(pat, body)
                if mm:
                    nxt = mm.group(1)
                    break
        if nxt:
            nxt = urllib.parse.urljoin(cur, html.unescape(nxt))
            if nxt != cur:
                chain.append(nxt)
                cur = nxt
                continue
        break
    return chain


def _shortener_resolve(url, site):
    chain = _resolve_chain(url)
    final = chain[-1]
    # extra: linkvertise API (kadang kasih target langsung)
    if ("linkvertise." in url) and final == url:
        m = re.search(r"linkvertise\.\w+/redirect/(\d+)", url)
        if m:
            try:
                r = _http_get("https://publisher.linkvertise.com/api/v1/redirect/link/static/%s" % m.group(1))
                j = r.json() or {}
                tgt = ((j.get("data") or {}).get("link") or {}).get("target")
                if tgt:
                    chain.append(tgt)
                    final = tgt
            except Exception:
                pass
    return chain, final


FILEHOST_PROMPTS = {
    "mediafire": "📄 Kirim link <b>MediaFire</b>.",
    "gdrive": "📄 Kirim link <b>Google Drive</b>.",
    "dropbox": "📄 Kirim link <b>Dropbox</b>.",
    "zippy": "📄 Kirim link <b>Zippyshare-style</b>.",
    "auto": "📄 Kirim link file-host apa saja (auto-detect).",
}
VIDEOLINK_PROMPTS = {
    "yt": "🎬 Kirim link <b>YouTube</b> (region / age-restricted).",
    "tiktok": "🎬 Kirim link <b>TikTok</b>.",
    "ig": "🎬 Kirim link <b>Instagram</b>.",
    "auto": "🎬 Kirim link video apa saja (auto-detect).",
}
ADSTRIP_PROMPTS = {
    "chain": "🛡 Kirim link untuk dilacak rantai redirect-nya.",
    "utm": "🛡 Kirim link untuk dibersihkan dari UTM / fbclid / gclid.",
    "unshort": "🛡 Kirim short link untuk di-unshorten.",
    "meta": "🛡 Kirim link untuk dicek meta-refresh-nya.",
}
MIRROR_PROMPTS = {
    "wayback": "🌐 Kirim link untuk dicek snapshot Wayback-nya.",
    "gcache": "🌐 Kirim link untuk Google cache.",
    "12ft": "🌐 Kirim link untuk 12ft.io.",
    "archive": "🌐 Kirim link untuk archive.today.",
}
SHORT_PROMPTS = {
    "bitly": "🔗 Kirim link <b>bit.ly</b>.",
    "adfly": "🔗 Kirim link <b>adf.ly</b>.",
    "sid": "🔗 Kirim link <b>s.id / safelinku</b>.",
    "linkvertise": "🔗 Kirim link <b>linkvertise</b>.",
    "ouo": "🔗 Kirim link <b>ouo.io</b>.",
    "tny": "🔗 Kirim link <b>tny.im</b>.",
    "sub2": "🔗 Kirim link <b>sub2unlock / sub2get</b>.",
    "auto": "🔗 Kirim <b>URL apa saja</b> — auto-detect.",
}


def _mk_bypass_action(cat, site, prompt):
    def fn(uid, chat_id, mid):
        ask(uid, chat_id, "bypass_url", prompt + "\n<b>Kembali</b> ke menu kalau salah pencet.",
            "%s:%s" % (cat, site))
    return fn


for _s in SHORT_PROMPTS:
    ACTIONS["bypass:short:" + _s] = _mk_bypass_action("short", _s, SHORT_PROMPTS[_s])
for _s in FILEHOST_PROMPTS:
    ACTIONS["bypass:filehost:" + _s] = _mk_bypass_action("filehost", _s, FILEHOST_PROMPTS[_s])
for _s in VIDEOLINK_PROMPTS:
    ACTIONS["bypass:videolink:" + _s] = _mk_bypass_action("videolink", _s, VIDEOLINK_PROMPTS[_s])
for _s in ADSTRIP_PROMPTS:
    ACTIONS["bypass:adstrip:" + _s] = _mk_bypass_action("adstrip", _s, ADSTRIP_PROMPTS[_s])
for _s in MIRROR_PROMPTS:
    ACTIONS["bypass:mirror:" + _s] = _mk_bypass_action("mirror", _s, MIRROR_PROMPTS[_s])


def _menu_for_bypass(cat):
    return {"short": "bypass:short", "filehost": "bypass:filehost",
            "videolink": "bypass:videolink", "adstrip": "bypass:adstrip",
            "mirror": "bypass:mirror"}.get(cat, "bypass")


def _strip_tracking(url):
    u = urllib.parse.urlparse(url)
    qs = urllib.parse.parse_qsl(u.query, keep_blank_values=True)
    bad = ("utm_", "fbclid", "gclid", "igshid", "mc_cid", "mc_eid", "yclid", "ref_src", "si")
    keep = [(k, v) for k, v in qs if not any(k.lower() == b or k.lower().startswith(b) for b in bad)]
    return urllib.parse.urlunparse(u._replace(query=urllib.parse.urlencode(keep, doseq=True)))


@on_input("bypass_url")
def i_bypass_url(uid, chat_id, mid, text, extra):
    m = URL_RE.search(text or "")
    cat, _, site = (extra or "").partition(":")
    kb = nav_kb(_menu_for_bypass(cat))
    if not m:
        ask(uid, chat_id, "bypass_url", "Itu bukan link. Kirim link lengkap (mulai http…).", extra)
        return True
    url = m.group(0).rstrip(").,]")

    try:
        if cat == "short":
            chain, final = _shortener_resolve(url, site)
            lines = ["🔓 <b>Shortener bypass</b>", "Asal: <code>%s</code>" % e(url[:300])]
            if len(chain) > 1 or final != url:
                lines.append("Tujuan akhir: <code>%s</code>" % e(final[:500]))
                if len(chain) > 2:
                    lines.append("Rantai: " + " → ".join("<code>%s</code>" % e(c[:120]) for c in chain[:8]))
            else:
                lines.append("⚠️ Tidak menemukan tujuan akhir (perlu langkah manual / situs pakai captcha).")
            _log_bypass(uid, "short:" + site, url, final)
            say(chat_id, "\n".join(lines), kb=kb)
            return True

        if cat == "filehost":
            out = None
            note = ""
            low = url.lower()
            if site == "gdrive" or "drive.google.com" in low:
                mm = (re.search(r"/file/d/([\w-]+)", url) or re.search(r"[?&]id=([\w-]+)", url)
                      or re.search(r"/open\?id=([\w-]+)", url))
                if mm:
                    out = "https://drive.google.com/uc?export=download&id=%s" % mm.group(1)
            elif site == "dropbox" or "dropbox.com" in low:
                u = urllib.parse.urlparse(url)
                qs = dict(urllib.parse.parse_qsl(u.query, keep_blank_values=True))
                qs["dl"] = "1"
                out = urllib.parse.urlunparse(u._replace(query=urllib.parse.urlencode(qs)))
            elif site == "mediafire" or "mediafire.com" in low:
                r = _http_get(url)
                mm = re.search(r'href="(https?://download\d*\.mediafire\.com/[^"]+)"', r.text or "")
                if mm:
                    out = html.unescape(mm.group(1))
                else:
                    note = "Tombol download tidak ditemukan di halaman."
            elif site == "zippy":
                note = "Zippyshare sudah tutup; dicoba resolve redirect."
                chain = _resolve_chain(url)
                out = chain[-1] if len(chain) > 1 else None
            else:
                if "mediafire.com" in low:
                    r = _http_get(url)
                    mm = re.search(r'href="(https?://download\d*\.mediafire\.com/[^"]+)"', r.text or "")
                    if mm:
                        out = html.unescape(mm.group(1))
                elif "drive.google.com" in low:
                    mm = re.search(r"/file/d/([\w-]+)", url) or re.search(r"[?&]id=([\w-]+)", url)
                    if mm:
                        out = "https://drive.google.com/uc?export=download&id=%s" % mm.group(1)
                elif "dropbox.com" in low:
                    u = urllib.parse.urlparse(url)
                    qs = dict(urllib.parse.parse_qsl(u.query, keep_blank_values=True))
                    qs["dl"] = "1"
                    out = urllib.parse.urlunparse(u._replace(query=urllib.parse.urlencode(qs)))
                if not out:
                    chain = _resolve_chain(url)
                    out = chain[-1] if len(chain) > 1 else None
            if out:
                _log_bypass(uid, "filehost:" + site, url, out)
                say(chat_id, "📄 <b>Direct link</b>\n<code>%s</code>" % e(out), kb=kb)
            else:
                say(chat_id, "⚠️ %s" % (note or "Tidak bisa membuat direct link."), kb=kb)
            return True

        if cat == "videolink":
            if site == "tiktok":
                mm = re.search(r"/video/(\d+)", url)
                if mm:
                    out = url.split("?")[0]
                    say(chat_id, "🎬 <b>TikTok raw</b>\n<code>%s</code>\n\nKirim link itu ke bot untuk download."
                        % e(out), kb=kb)
                else:
                    say(chat_id, "⚠️ Link TikTok tidak dikenali.", kb=kb)
                return True
            if site == "ig":
                mm = re.search(r"/(p|reel|tv)/([\w-]+)", url)
                if mm:
                    out = "https://www.instagram.com/%s/%s/" % (mm.group(1), mm.group(2))
                    say(chat_id, "🎬 <b>Instagram media</b>\n<code>%s</code>\n\nKirim link itu ke bot untuk download."
                        % e(out), kb=kb)
                else:
                    say(chat_id, "⚠️ Link Instagram tidak dikenali.", kb=kb)
                return True
            if "youtube.com" in url or "youtu.be" in url:
                try:
                    import yt_dlp
                    opts = {"quiet": True, "no_warnings": True, "skip_download": True,
                            "extractor_args": {"youtube": {"player_client": ["android_vr", "web_safari", "tv"]}}}
                    with yt_dlp.YoutubeDL(opts) as ydl:
                        info = ydl.extract_info(url, download=False)
                    fmts = [f for f in (info.get("formats") or []) if f.get("url")]
                    best = sorted(fmts, key=lambda f: (f.get("height") or 0), reverse=True)[:1]
                    lines = ["🎬 <b>%s</b>" % e(info.get("title") or "Video"),
                             "Channel: %s" % e(info.get("uploader") or "-")]
                    if best:
                        lines.append("Direct URL:\n<code>%s</code>" % e(best[0]["url"][:500]))
                        lines.append("😉 Bisa juga langsung kirim link YouTube-nya ke bot untuk download.")
                    say(chat_id, "\n".join(lines), kb=kb)
                except Exception as exc:
                    say(chat_id, "❌ Gagal buka video: %s" % e(str(exc)[:200]), kb=kb)
                return True
            chain = _resolve_chain(url)
            final = chain[-1] if chain else url
            say(chat_id, "🎬 <b>Target</b>: <code>%s</code>" % e(final[:500]), kb=kb)
            _log_bypass(uid, "videolink:auto", url, final)
            return True

        if cat == "adstrip":
            if site == "utm":
                clean = _strip_tracking(url)
                say(chat_id, "🧼 <b>Link bersih</b>\n<code>%s</code>" % e(clean[:900]), kb=kb)
                _log_bypass(uid, "adstrip:utm", url, clean)
            elif site == "unshort":
                try:
                    r = _http_get(url, allow_redirects=True, timeout=20)
                    final = r.url
                except Exception as exc:
                    final = url
                    say(chat_id, "⚠️ %s" % e(str(exc)[:120]), kb=kb)
                say(chat_id, "🔗 <b>Unshortened</b>\n<code>%s</code>" % e(final[:900]), kb=kb)
                _log_bypass(uid, "adstrip:unshort", url, final)
            elif site == "meta":
                try:
                    r = _http_get(url)
                    mm = re.search(r'http-equiv=["\']?refresh["\']?[^>]*?url=([^"\'>\s]+)', r.text or "", re.I)
                    if mm:
                        target = urllib.parse.urljoin(url, html.unescape(mm.group(1)))
                        say(chat_id, "🛡 <b>Meta-refresh ditemukan</b>\nTarget: <code>%s</code>" % e(target[:800]), kb=kb)
                    else:
                        say(chat_id, "🛡 Tidak ada meta-refresh di halaman ini.", kb=kb)
                except Exception as exc:
                    say(chat_id, "❌ Gagal ambil halaman: %s" % e(str(exc)[:120]), kb=kb)
            else:
                chain = _resolve_chain(url)
                lines = ["🛡 <b>Redirect chain</b> (%d hop)" % (len(chain) - 1)]
                lines += ["%d. <code>%s</code>" % (i, e(c[:180])) for i, c in enumerate(chain, 1)]
                say(chat_id, "\n".join(lines)[:3800], kb=kb)
                _log_bypass(uid, "adstrip:chain", url, chain[-1])
            return True

        if cat == "mirror":
            if site == "wayback":
                try:
                    r = _http_get("https://archive.org/wayback/available", params={"url": url})
                    j = r.json() or {}
                    snap = ((j.get("archived_snapshots") or {}).get("closest") or {}).get("url")
                except Exception:
                    snap = None
                out = snap or ("https://web.archive.org/web/*/%s" % url)
                say(chat_id, "🌐 <b>Wayback</b>\n<a href=\"%s\">%s</a>" % (
                    html.escape(out, quote=True), e(out[:300])), kb=kb)
                _log_bypass(uid, "mirror:wayback", url, out)
            elif site == "gcache":
                out = "https://webcache.googleusercontent.com/search?q=cache:%s" % urllib.parse.quote(url, safe="")
                say(chat_id, "🌐 <b>Google cache</b>\n<a href=\"%s\">%s</a>" % (
                    html.escape(out, quote=True), e(out[:300])), kb=kb)
            elif site == "12ft":
                out = "https://12ft.io/proxy?q=%s" % urllib.parse.quote(url, safe="")
                say(chat_id, "🌐 <b>12ft.io</b>\n<a href=\"%s\">%s</a>" % (
                    html.escape(out, quote=True), e(out[:300])), kb=kb)
            else:
                out = "https://archive.ph/newest/%s" % url
                say(chat_id, "🌐 <b>archive.today</b>\n<a href=\"%s\">%s</a>" % (
                    html.escape(out, quote=True), e(out[:300])), kb=kb)
            return True
    except Exception as exc:
        say(chat_id, "❌ Gagal: %s" % e(str(exc)[:150]), kb=kb)
        return True
    say(chat_id, "❌ Kategori bypass tidak dikenal.", kb=kb)
    return True


# =============================================================== GROUP ====
def _gv6():
    from features import group_v6
    return group_v6


def _active_gid(uid, chat_id, menu_key="group"):
    g = _gv6().active_group(uid)
    if not g:
        say(chat_id, "⚠️ Belum ada grup aktif.\n\nTambahkan bot ke grup, lalu buka "
                     "<b>👥 Group → 🎯 Pilih grup</b>.", kb=nav_kb("group"))
        return None
    return g["chat_id"]


@act("group:pick")
def a_group_pick(uid, chat_id, mid):
    rows = []
    for g in _gv6().list_groups(20):
        rows.append([{"text": "👥 %s" % (g.get("title") or str(g["chat_id"])),
                      "callback_data": "v|gs:%s" % g["chat_id"]}])
    rows.append([{"text": "⬅️ Kembali", "callback_data": "v|m:group"}])
    if len(rows) == 1:
        say(chat_id, "⚠️ Belum ada grup yang tercatat.\n\nTambahkan bot ke grup dan kirim pesan apa saja di grup itu.",
            kb={"inline_keyboard": rows})
    else:
        say(chat_id, "🎯 <b>PILIH GRUP</b>\n<i>Pilih grup yang mau diatur:</i>",
            kb={"inline_keyboard": rows})


@act("group:welcome:set")
def a_group_welcome_set(uid, chat_id, mid):
    gid = _active_gid(uid, chat_id)
    if not gid:
        return
    ask(uid, chat_id, "group_text",
        "✏️ Kirim teks <b>welcome</b>.\nPlaceholder: <code>{name}</code> <code>{chat}</code> <code>{count}</code>",
        ("welcome", gid), kb=nav_kb("group:welcome"))


@act("group:welcome:leave")
def a_group_welcome_leave(uid, chat_id, mid):
    gid = _active_gid(uid, chat_id)
    if not gid:
        return
    ask(uid, chat_id, "group_text",
        "✏️ Kirim teks <b>leave</b> (saat member keluar).\nPlaceholder: <code>{name}</code> <code>{chat}</code>",
        ("leave", gid), kb=nav_kb("group:welcome"))


@act("group:welcome:template")
def a_group_welcome_template(uid, chat_id, mid):
    tpl = _gv6().DEFAULT_WELCOME
    rows = [[{"text": "✅ Pakai template ini", "callback_data": "v|act:group:welcome:template_apply"}],
            [{"text": "⬅️ Kembali", "callback_data": "v|m:group:welcome"}]]
    say(chat_id, "📋 <b>Template welcome</b>\n\n<code>%s</code>" % e(tpl), kb={"inline_keyboard": rows})


@act("group:welcome:template_apply")
def a_group_welcome_template_apply(uid, chat_id, mid):
    gid = _active_gid(uid, chat_id)
    if not gid:
        return
    _gv6().set_group_field(gid, "welcome", _gv6().DEFAULT_WELCOME)
    say(chat_id, "✅ Template welcome berhasil dipasang.", kb=nav_kb("group:welcome"))


@act("group:welcome:test")
def a_group_welcome_test(uid, chat_id, mid):
    gid = _active_gid(uid, chat_id)
    if not gid:
        return
    ok = _gv6().send_welcome_test(gid, uid)
    say(chat_id, "🧪 Test welcome terkirim ke grup." if ok else "❌ Gagal kirim ke grup (bot masih member & punya izin kirim?).",
        kb=nav_kb("group:welcome"))


@act("group:rules:set")
def a_group_rules_set(uid, chat_id, mid):
    gid = _active_gid(uid, chat_id)
    if not gid:
        return
    ask(uid, chat_id, "group_text", "📜 Kirim teks <b>aturan grup</b>.", ("rules", gid),
        kb=nav_kb("group:rules"))


@act("group:rules:view")
def a_group_rules_view(uid, chat_id, mid):
    gid = _active_gid(uid, chat_id)
    if not gid:
        return
    g = _gv6().get_group(gid)
    rules = (g or {}).get("rules") or ""
    if not rules.strip():
        say(chat_id, "📜 Belum ada rules. Tekan <b>Set rules</b> untuk mengisi.", kb=nav_kb("group:rules"))
    else:
        say(chat_id, "📜 <b>RULES</b>\n\n%s" % e(rules[:3500]), kb=nav_kb("group:rules"))


_ANTI_FIELDS = ("antilink", "antispam", "antiflood", "antiforward", "antibot", "antimedia")


def _mk_anti(field):
    def fn(uid, chat_id, mid):
        gid = _active_gid(uid, chat_id)
        if not gid:
            return True
        _gv6().toggle_anti(gid, field)
        _v6().render(uid, chat_id, mid, "group:anti")
        return True
    return fn


for _f in _ANTI_FIELDS:
    ACTIONS["group:anti:" + _f] = _mk_anti(_f)


@act("group:mod:menu")
def a_group_mod_menu(uid, chat_id, mid):
    _v6().render(uid, chat_id, mid, "group:mod")


MOD_PROMPTS = {
    "kick": "👢 Kirim <b>User ID</b> yang mau di-kick.",
    "ban": "🚫 Kirim <b>User ID</b> yang mau di-ban.",
    "mute": "🔇 Kirim <b>User ID</b> yang mau di-mute (1 jam).",
    "warn": "⚠️ Kirim <b>User ID</b> yang mau di-warn.",
    "pin": "📌 Kirim <b>message_id</b> pesan yang mau di-pin.",
    "unpin": "📌 Kirim <b>message_id</b> pesan yang mau di-unpin.",
}


def _mk_mod(action):
    def fn(uid, chat_id, mid):
        gid = _active_gid(uid, chat_id)
        if not gid:
            return True
        ask(uid, chat_id, "mod_action", MOD_PROMPTS[action] +
            ("\n\nAtau reply pesan di grup dengan perintah /%s." % action), (action, gid),
            kb=nav_kb("group:mod"))
    return fn


for _a in MOD_PROMPTS:
    ACTIONS["group:mod:" + _a] = _mk_mod(_a)


@on_input("mod_action")
def i_mod_action(uid, chat_id, mid, text, extra):
    from features import group_v6
    action, gid = extra
    kb = nav_kb("group:mod")
    if not security.is_admin(uid):
        # moderasi dari menu diizinkan untuk admin grup? Batasi ke admin bot / owner.
        say(chat_id, "⛔ Khusus admin bot.", kb=kb)
        return True
    t = (text or "").strip().split()
    if not t or not t[0].isdigit():
        say(chat_id, "Format: kirim angka ID-nya saja.", kb=kb)
        return True
    target = int(t[0])
    if action in ("pin", "unpin"):
        method = "pinChatMessage" if action == "pin" else "unpinChatMessage"
        ok = tg.api(method, chat_id=int(gid), message_id=target)
        say(chat_id, "✅ Berhasil %s." % action if ok else "❌ Gagal %s." % action, kb=kb)
        return True
    if action == "kick":
        tg.api("banChatMember", chat_id=int(gid), user_id=target, revoke_messages="true")
        ok = tg.api("unbanChatMember", chat_id=int(gid), user_id=target, only_if_banned="true")
        say(chat_id, "👢 User <code>%d</code> berhasil di-kick." % target if ok else "❌ Gagal kick.",
            kb=kb)
    elif action == "ban":
        ok = tg.api("banChatMember", chat_id=int(gid), user_id=target, revoke_messages="true")
        say(chat_id, "🚫 User <code>%d</code> berhasil di-ban." % target if ok else "❌ Gagal ban.",
            kb=kb)
    elif action == "mute":
        perms = json.dumps({"can_send_messages": False, "can_send_media_messages": False,
                            "can_send_polls": False, "can_send_other_messages": False,
                            "can_add_web_page_previews": False})
        ok = tg.api("restrictChatMember", chat_id=int(gid), user_id=target, permissions=perms,
                    until_date=int(time.time()) + 3600)
        say(chat_id, "🔇 User <code>%d</code> di-mute 1 jam." % target if ok else "❌ Gagal mute.",
            kb=kb)
    elif action == "warn":
        n = group_v6.warn_member(int(gid), target)
        say(chat_id, "⚠️ User <code>%d</code> di-warn (%d/3)." % (target, n), kb=kb)
        if n >= 3:
            group_v6.mute_member(int(gid), target, 3600)
            say(chat_id, "🔇 Warn sudah 3× → user di-mute 1 jam.", kb=kb)
    else:
        say(chat_id, "❌ Aksi tidak dikenal.", kb=kb)
    return True


@act("group:tags:tag")
def a_group_tags_tag(uid, chat_id, mid):
    say(chat_id, (
        "🏷 <b>Perintah TAG di grup</b>\n\n"
        "• <code>/tag nama isi</code> — simpan tag (admin)\n"
        "• <code>/tag nama</code> — tampilkan tag\n"
        "• <code>/all</code> — daftar semua tag\n"
        "• <code>/taglist</code> — daftar tag + preview"
    ), kb=nav_kb("group:tags"))


@act("group:tags:all")
def a_group_tags_all(uid, chat_id, mid):
    a_group_tags_tag(uid, chat_id, mid)


@act("group:tags:list")
def a_group_tags_list(uid, chat_id, mid):
    a_group_tags_tag(uid, chat_id, mid)


@act("group:custom:add")
def a_group_custom_add(uid, chat_id, mid):
    gid = _active_gid(uid, chat_id)
    if not gid:
        return
    ask(uid, chat_id, "custom_cmd", "➕ Kirim format <code>nama :: balasan</code>\nContoh: <code>ping :: pong</code>",
        ("add", gid), kb=nav_kb("group:custom"))


@act("group:custom:edit")
def a_group_custom_edit(uid, chat_id, mid):
    gid = _active_gid(uid, chat_id)
    if not gid:
        return
    ask(uid, chat_id, "custom_cmd", "✏️ Kirim format <code>nama :: balasan baru</code>.",
        ("edit", gid), kb=nav_kb("group:custom"))


@act("group:custom:del")
def a_group_custom_del(uid, chat_id, mid):
    gid = _active_gid(uid, chat_id)
    if not gid:
        return
    ask(uid, chat_id, "custom_cmd", "🗑 Kirim nama perintah yang mau dihapus.", ("del", gid),
        kb=nav_kb("group:custom"))


@on_input("custom_cmd")
def i_custom_cmd(uid, chat_id, mid, text, extra):
    from features import group_v6
    op, gid = extra
    kb = nav_kb("group:custom")
    if op == "del":
        name = text.strip().lower().lstrip("!/")
        if not name:
            say(chat_id, "Nama perintah kosong.", kb=kb)
            return True
        group_v6.del_cmd(gid, name)
        say(chat_id, "🗑 Perintah <code>%s</code> dihapus." % e(name), kb=kb)
        return True
    if "::" not in text:
        say(chat_id, "Format: <code>nama :: balasan</code>", kb=kb)
        return True
    name, reply = text.split("::", 1)
    name = name.strip().lower().lstrip("!/")
    if not name:
        say(chat_id, "Nama perintah kosong.", kb=kb)
        return True
    group_v6.save_cmd(gid, name, reply.strip()[:1000])
    say(chat_id, "✅ Perintah <code>!%s</code> disimpan." % e(name), kb=kb)
    return True


@act("group:stats:count")
def a_group_stats_count(uid, chat_id, mid):
    gid = _active_gid(uid, chat_id)
    if not gid:
        return
    r = tg.api("getChatMemberCount", chat_id=int(gid))
    say(chat_id, "👥 Member grup: <b>%s</b>" % (e(r) if r is not None else "?"),
        kb=nav_kb("group:stats"))


@act("group:stats:top")
def a_group_stats_top(uid, chat_id, mid):
    gid = _active_gid(uid, chat_id)
    if not gid:
        return
    rows = store.query("SELECT uid, username, first_name, msgs FROM group_members "
                       "WHERE chat_id=? ORDER BY msgs DESC LIMIT 10", (int(gid),), fetch="all") or []
    if not rows:
        say(chat_id, "Belum ada aktivitas tercatat di grup ini.", kb=nav_kb("group:stats"))
        return
    lines = ["🏆 <b>TOP AKTIVE</b>\n"]
    for i, r in enumerate(rows, 1):
        who = ("@" + r["username"]) if r.get("username") else (r.get("first_name") or str(r["uid"]))
        lines.append("%d. %s — <b>%d</b> pesan" % (i, e(who), r.get("msgs") or 0))
    say(chat_id, "\n".join(lines), kb=nav_kb("group:stats"))


@act("group:stats:join")
def a_group_stats_join(uid, chat_id, mid):
    gid = _active_gid(uid, chat_id)
    if not gid:
        return
    rows = store.query("SELECT uid, username, first_name, joined FROM group_members "
                       "WHERE chat_id=? ORDER BY joined DESC LIMIT 10", (int(gid),), fetch="all") or []
    if not rows:
        say(chat_id, "Belum ada data member baru.", kb=nav_kb("group:stats"))
        return
    lines = ["🆕 <b>RECENT JOIN</b>\n"]
    for r in rows:
        who = ("@" + r["username"]) if r.get("username") else (r.get("first_name") or str(r["uid"]))
        lines.append("• %s — <code>%s</code> (%s)" % (
            e(who), r["uid"], time.strftime("%d/%m %H:%M", time.localtime(r.get("joined") or 0))))
    say(chat_id, "\n".join(lines), kb=nav_kb("group:stats"))


@on_input("group_text")
def i_group_text(uid, chat_id, mid, text, extra):
    from features import group_v6
    field_name, gid = extra
    if not security.is_admin(uid) and not _is_group_admin_cached(uid):
        say(chat_id, "⛔ Khusus admin.", kb=nav_kb("group"))
        return True
    group_v6.set_group_field(int(gid), field_name, (text or "").strip()[:1500])
    label = {"welcome": "Welcome", "leave": "Leave", "rules": "Rules"}.get(field_name, field_name)
    say(chat_id, "✅ %s tersimpan untuk grup ini." % label, kb=nav_kb("group"))


def _is_group_admin_cached(uid):
    # moderasi/setting grup dari menu dibatasi ke admin bot (OWNER/ADMIN_IDS)
    return bool(security.is_admin(uid))


# ================================================================ USER ====
def _today_start():
    t = time.time()
    lt = time.localtime(t)
    return int(time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0, 0, 0, 0, -1)))


@act("user:profile:view")
def a_user_profile_view(uid, chat_id, mid):
    u = store.get_user(uid) or {}
    bio = pref(uid, "bio", "")
    name = pref(uid, "name", "") or u.get("first_name") or "-"
    uname = ("@" + u["username"]) if u.get("username") else "-"
    say(chat_id, (
        "👤 <b>PROFIL</b>\n\n"
        "Nama: <b>%s</b>\nUsername: %s\nID: <code>%s</code>\nBio: %s\n\n"
        "🌟 Status: <b>%s</b>\n"
        "💬 Pesan: <b>%s</b>\n📥 Download: <b>%s</b>\n🧠 AI: <b>%s</b>\n"
        "📅 Bergabung: %s"
    ) % (e(name), e(uname), uid, e(bio or "-"), _v6().user_status(uid),
         u.get("msgs") or 0, u.get("downloads") or 0, u.get("ai_calls") or 0,
         time.strftime("%d %b %Y", time.localtime(u.get("joined") or time.time()))),
        kb=nav_kb("user:profile"))


@act("user:profile:name")
def a_user_profile_name(uid, chat_id, mid):
    ask(uid, chat_id, "user_text", "✏️ Kirim nama panggilan baru kamu.", ("name",), kb=nav_kb("user:profile"))


@act("user:profile:bio")
def a_user_profile_bio(uid, chat_id, mid):
    ask(uid, chat_id, "user_text", "✏️ Kirim bio baru kamu.", ("bio",), kb=nav_kb("user:profile"))


@on_input("user_text")
def i_user_text(uid, chat_id, mid, text, extra):
    field_name = (extra or ("",))[0]
    store_set("u:%s:%s" % (uid, field_name), (text or "").strip()[:200])
    say(chat_id, "✅ %s kamu berhasil diubah." % ("Nama" if field_name == "name" else "Bio"),
        kb=nav_kb("user:profile"))
    return True


@act("user:tier:status")
def a_user_tier_status(uid, chat_id, mid):
    until = store.premium_until(uid)
    extra = ""
    if until:
        extra = " (aktif sampai %s)" % time.strftime("%d %b %Y %H:%M", time.localtime(until))
    say(chat_id, "💎 <b>STATUS TIER</b>\n\nTier kamu: <b>%s</b>%s" % (_v6().user_status(uid), extra),
        kb=nav_kb("user:tier"))


@act("user:tier:upgrade")
def a_user_tier_upgrade(uid, chat_id, mid):
    say(chat_id, (
        "⬆️ <b>UPGRADE TIER</b>\n\n"
        "Upgrade ke tier <b>Raja</b> dilakukan lewat owner @%s "
        "(atau pakai kode premium kalau kamu punya)." % _v6().OWNER_USERNAME
    ), kb=nav_kb("user:tier"))


@act("user:tier:benefit")
def a_user_tier_benefit(uid, chat_id, mid):
    say(chat_id, (
        "🎁 <b>BENEFIT TIER</b>\n\n"
        "• <b>Gratis</b> — semua fitur dasar\n"
        "• <b>Raja</b> — akses fitur premium, limit lebih besar\n"
        "• <b>Admin</b> — akses panel admin"
    ), kb=nav_kb("user:tier"))


@act("user:quota:left")
def a_user_quota_left(uid, chat_id, mid):
    rows = store.query("SELECT COUNT(*) AS n FROM activity WHERE uid=? AND ts>?",
                       (uid, _today_start()), fetch="one") or {}
    say(chat_id, "📊 <b>QUOTA HARI INI</b>\n\nAktivitas tercatat hari ini: <b>%s</b>\n"
                 "Reset harian otomatis tiap tengah malam." % rows.get("n", 0), kb=nav_kb("user:quota"))


@act("user:quota:reset")
def a_user_quota_reset(uid, chat_id, mid):
    store_set("u:%s:quota_reset" % uid, int(time.time()))
    say(chat_id, "🔄 Hitungan quota kamu sudah direset.", kb=nav_kb("user:quota"))


@act("user:referral:link")
def a_user_referral_link(uid, chat_id, mid):
    uname = ""
    try:
        me = tg.api("getMe")
        uname = (me or {}).get("username") or ""
    except Exception:
        pass
    if uname:
        link = "https://t.me/%s?start=ref_%s" % (uname, uid)
        say(chat_id, "🤝 <b>LINK REFERRAL</b>\n\n<code>%s</code>\n\n"
                     "Bagikan link ini ke teman — bonus buat kamu dan teman kamu." % e(link),
            kb=nav_kb("user:referral"))
    else:
        say(chat_id, "❌ Tidak bisa membuat link referral (bot username tidak terbaca).",
            kb=nav_kb("user:referral"))


@act("user:referral:count")
def a_user_referral_count(uid, chat_id, mid):
    r = store.query("SELECT COUNT(*) AS n FROM referrals WHERE ref_uid=?", (uid,), fetch="one") or {}
    say(chat_id, "👥 <b>REFERRAL</b>\n\nJumlah teman yang kamu undang: <b>%s</b>" % r.get("n", 0),
        kb=nav_kb("user:referral"))


@act("user:referral:bonus")
def a_user_referral_bonus(uid, chat_id, mid):
    say(chat_id, "🎁 <b>BONUS REFERRAL</b>\n\nSetiap teman yang bergabung lewat link kamu akan tercatat "
                 "di akunmu. Bonus diatur owner @%s." % _v6().OWNER_USERNAME, kb=nav_kb("user:referral"))


@act("user:hist:last")
def a_user_hist_last(uid, chat_id, mid):
    rows = store.get_history(uid, 5)
    if not rows:
        say(chat_id, "📜 Belum ada riwayat.", kb=nav_kb("user:riwayat"))
        return
    lines = ["📜 <b>RIWAYAT TERAKHIR</b>\n"]
    for r in rows:
        lines.append("• %s — <b>%s</b>: %s" % (
            time.strftime("%d/%m %H:%M", time.localtime(r["ts"])), e(r.get("kind")),
            e((r.get("q") or "")[:80])))
    say(chat_id, "\n".join(lines), kb=nav_kb("user:riwayat"))


@act("user:hist:usage")
def a_user_hist_usage(uid, chat_id, mid):
    u = store.get_user(uid) or {}
    say(chat_id, "📈 <b>USAGE</b>\n\nPesan: <b>%s</b>\nDownload: <b>%s</b>\nAI: <b>%s</b>" % (
        u.get("msgs") or 0, u.get("downloads") or 0, u.get("ai_calls") or 0),
        kb=nav_kb("user:riwayat"))


@act("user:aff:code")
def a_user_aff_code(uid, chat_id, mid):
    say(chat_id, "🏷 <b>KODE AFILIASI</b>\n\n<code>ECL-%s</code>" % uid, kb=nav_kb("user:afiliasi"))


@act("user:aff:commission")
def a_user_aff_commission(uid, chat_id, mid):
    say(chat_id, "💰 <b>KOMISI</b>\n\nDetail komisi afiliasi diatur oleh owner @%s."
        % _v6().OWNER_USERNAME, kb=nav_kb("user:afiliasi"))


@act("user:pref:lang")
def a_user_pref_lang(uid, chat_id, mid):
    cur = pref(uid, "lang", "id")
    store_set("u:%s:lang" % uid, "en" if cur == "id" else "id")
    _v6().render(uid, chat_id, mid, "user:preferensi")


@act("user:pref:notif")
def a_user_pref_notif(uid, chat_id, mid):
    cur = pref_on(uid, "notif")
    store_set("u:%s:notif" % uid, "0" if cur else "1")
    _v6().render(uid, chat_id, mid, "user:preferensi")


@act("user:pref:format")
def a_user_pref_format(uid, chat_id, mid):
    cur = pref(uid, "format", "mp4")
    store_set("u:%s:format" % uid, "mp3" if cur == "mp4" else "mp4")
    _v6().render(uid, chat_id, mid, "user:preferensi")


# ============================================================== STATUS ====
@act("status:bot")
def a_status_bot(uid, chat_id, mid):
    v6 = _v6()
    lat = v6.latency_ms()
    say(chat_id, (
        "📊 <b>STATUS BOT</b>\n\n"
        "⏱ Uptime: <b>%s</b>\n"
        "💨 Latensi: <b>%s</b>\n"
        "👥 Total pengguna: <b>%s</b>\n"
        "⚒️ Total fitur: <b>%d</b>"
    ) % (v6.uptime_str(), ("%d ms" % lat) if lat is not None else "-",
         "{:,}".format(v6.user_count()).replace(",", "."), v6.FEATURE_TOTAL), kb=nav_kb("status"))


@act("status:active")
def a_status_active(uid, chat_id, mid):
    if not security.is_admin(uid):
        say(chat_id, "⛔ Khusus admin.", kb=nav_kb("status"))
        return
    try:
        n = security.active_users()
    except Exception:
        n = 0
    say(chat_id, "👥 <b>USER AKTIF</b>\n\nAktif dalam 60 detik terakhir: <b>%s</b>" % n,
        kb=nav_kb("status"))


# ============================================================ SETTINGS ====
@act("settings:lang")
def a_settings_lang(uid, chat_id, mid):
    cur = pref(uid, "lang", "id")
    store_set("u:%s:lang" % uid, "en" if cur == "id" else "id")
    _v6().render(uid, chat_id, mid, "settings")


@act("settings:notif")
def a_settings_notif(uid, chat_id, mid):
    cur = pref_on(uid, "notif")
    store_set("u:%s:notif" % uid, "0" if cur else "1")
    _v6().render(uid, chat_id, mid, "settings")


@act("settings:format")
def a_settings_format(uid, chat_id, mid):
    cur = pref(uid, "format", "mp4")
    store_set("u:%s:format" % uid, "mp3" if cur == "mp4" else "mp4")
    _v6().render(uid, chat_id, mid, "settings")


@act("settings:quality")
def a_settings_quality(uid, chat_id, mid):
    order = ["360", "720", "1080", "4K"]
    cur = pref(uid, "quality", "720")
    try:
        nxt = order[(order.index(cur) + 1) % len(order)]
    except ValueError:
        nxt = "720"
    store_set("u:%s:quality" % uid, nxt)
    _v6().render(uid, chat_id, mid, "settings")


@act("settings:clearhist")
def a_settings_clearhist(uid, chat_id, mid):
    store.clear_history(uid)
    say(chat_id, "🧹 Riwayat kamu sudah dihapus.", kb=nav_kb("settings"))


@act("settings:privacy")
def a_settings_privacy(uid, chat_id, mid):
    cur = pref_on(uid, "privacy", "0")
    store_set("u:%s:privacy" % uid, "0" if cur else "1")
    _v6().render(uid, chat_id, mid, "settings")


# ================================================================ HELP ====
@act("help:usage")
def a_help_usage(uid, chat_id, mid):
    say(chat_id, (
        "📖 <b>CARA PAKAI</b>\n\n"
        "1. Buka <b>/menu</b> atau <b>/start</b> → menu utama (ROOT)\n"
        "2. Pilih kategori (Tools / Bypass / Group / User / Settings)\n"
        "3. Tekan fitur → bot akan minta input (link / file / teks)\n\n"
        "Command:\n"
        "/start /menu — ROOT\n/main /tools /bypass /group /user /status /settings /help /feedback /admin"
    ), kb=nav_kb("help"))


@act("help:bypass")
def a_help_bypass(uid, chat_id, mid):
    say(chat_id, (
        "🔓 <b>CARA BYPASS LINK</b>\n\n"
        "1. Buka <b>🔓 Bypass</b> → pilih kategori (Shortener / File-host / Video-link / Ad-strip / Mirror)\n"
        "2. Pilih situsnya (mis. MediaFire, Google Drive, bit.ly)\n"
        "3. Kirim link-nya, bot akan mengembalikan direct link / tujuan akhir\n\n"
        "Kalau tidak tahu situsnya, pilih <b>auto-detect</b>."
    ), kb=nav_kb("help"))


@act("help:bug")
def a_help_bug(uid, chat_id, mid):
    ask(uid, chat_id, "feedback", "🐛 Tulis laporan bug-nya (kirim 1 pesan).")


@act("help:contact")
def a_help_contact(uid, chat_id, mid):
    uname = _v6().OWNER_USERNAME
    rows = [[{"text": "💬 Chat owner", "url": "https://t.me/%s" % uname}],
            [{"text": "⬅️ Kembali", "callback_data": "v|m:help"}]]
    say(chat_id, "💬 <b>KONTAK ADMIN</b>\n\nOwner: @%s" % e(uname), kb={"inline_keyboard": rows})


@act("help:changelog")
def a_help_changelog(uid, chat_id, mid):
    say(chat_id, (
        "📜 <b>CHANGELOG</b>\n\n"
        "<b>V6</b>\n"
        "• Menu ROOT baru: Main / Tools / Bypass / Group / User / Status / Settings / Help / Feedback / Admin\n"
        "• Info header: owner, jumlah pengguna, total fitur, latensi, uptime, info user\n"
        "• Tools lengkap: Search, Download, Analisis, Convert, Image, Text, Crypto, Network, Game Info, Dev\n"
        "• Bypass: Shortener, File-host, Video-link, Ad-strip, Mirror\n"
        "• Group: Welcome, Rules, Anti, Moderasi, Tags, Custom cmd, Stat grup\n"
        "• User: Profil, Tier, Quota, Referral, Riwayat, Afiliasi, Preferensi\n"
        "• Settings, Feedback, Admin panel baru"
    ), kb=nav_kb("help"))


# ============================================================ FEEDBACK ====
@act("feedback")
def a_feedback(uid, chat_id, mid):
    ask(uid, chat_id, "feedback", "📮 Kirim pesan / saran / laporan kamu (1 pesan).")


def feedback_submit(uid, chat_id, text):
    body = (text or "").strip()
    if not body:
        say(chat_id, "Pesannya kosong.", kb=back_kb())
        return True
    u = store.get_user(uid) or {}
    uname = u.get("username") or ""
    store.query("INSERT INTO feedback(uid, username, text, ts) VALUES(?,?,?,?)",
                (uid, uname, body[:2000], int(time.time())))
    try:
        owner = int(getattr(security, "OWNER_ADMIN_ID", 0) or 0)
        if owner:
            tg.say(owner, "📮 <b>FEEDBACK BARU</b>\n\nDari: %s (<code>%s</code>)\n\n%s" % (
                e(("@" + uname) if uname else (u.get("first_name") or str(uid))), uid, e(body[:3000])))
    except Exception:
        pass
    say(chat_id, "✅ Makasih! Feedback kamu sudah terkirim ke admin.", kb=back_kb())
    return True


@on_input("feedback")
def i_feedback(uid, chat_id, mid, text, extra):
    return feedback_submit(uid, chat_id, text)


# =============================================================== ADMIN ====
def _need_admin(uid, chat_id):
    if not security.is_admin(uid):
        say(chat_id, "⛔ Khusus admin.", kb=back_kb())
        return False
    return True


@act("admin:users")
def a_admin_users(uid, chat_id, mid):
    if not _need_admin(uid, chat_id):
        return
    rows = store.all_users(20)
    lines = ["👥 <b>USER LIST (top aktif)</b>\n"]
    for i, r in enumerate(rows, 1):
        who = ("@" + r["username"]) if r.get("username") else (r.get("first_name") or "-")
        lines.append("%d. %s — <code>%s</code> · %s pesan" % (i, e(who), r["uid"], r.get("msgs") or 0))
    say(chat_id, "\n".join(lines) or "kosong", kb=nav_kb("admin"))


@act("admin:stats")
def a_admin_stats(uid, chat_id, mid):
    if not _need_admin(uid, chat_id):
        return
    st = store.stats()
    v6 = _v6()
    say(chat_id, (
        "📊 <b>STATS</b>\n\n"
        "👥 Users: <b>%d</b>\n🟢 Active 24h: <b>%d</b>\n👑 Premium: <b>%d</b>\n"
        "🚫 Banned: <b>%d</b>\n📜 History: <b>%d</b>\n"
        "⏱ Uptime: <b>%s</b>\n⚒️ Fitur: <b>%d</b>"
    ) % (st["users"], st["active24"], st["premium"], st["banned"], st["history"],
         v6.uptime_str(), v6.FEATURE_TOTAL), kb=nav_kb("admin"))


@act("admin:ban")
def a_admin_ban(uid, chat_id, mid):
    if not _need_admin(uid, chat_id):
        return
    ask(uid, chat_id, "admin_ban",
        "🚫 Format: <code>ban ID alasan</code> atau <code>unban ID</code>", None, kb=nav_kb("admin"))


@on_input("admin_ban")
def i_admin_ban(uid, chat_id, mid, text, extra):
    if not _need_admin(uid, chat_id):
        return True
    parts = (text or "").split()
    if len(parts) < 2 or not parts[1].lstrip("-").isdigit():
        say(chat_id, "Format: <code>ban ID alasan</code> atau <code>unban ID</code>", kb=nav_kb("admin"))
        return True
    op = parts[0].lower()
    target = int(parts[1])
    if op == "ban":
        store.ban(target, " ".join(parts[2:]) or "admin")
        say(chat_id, "🚫 <code>%d</code> diban." % target, kb=nav_kb("admin"))
    elif op == "unban":
        store.unban(target)
        say(chat_id, "✅ <code>%d</code> diunban." % target, kb=nav_kb("admin"))
    else:
        say(chat_id, "Perintah tidak dikenal. Pakai ban / unban.", kb=nav_kb("admin"))
    return True


@act("admin:joined")
def a_admin_joined(uid, chat_id, mid):
    if not _need_admin(uid, chat_id):
        return
    rows = store.query("SELECT uid, username, first_name, joined FROM users ORDER BY joined DESC LIMIT 20",
                       fetch="all") or []
    total = store.query("SELECT COUNT(*) AS n FROM users", fetch="one") or {}
    lines = ["📊 <b>BERGABUNG</b>\nTotal user: <b>%s</b>\n" % total.get("n", 0)]
    for r in rows:
        who = ("@" + r["username"]) if r.get("username") else (r.get("first_name") or "-")
        lines.append("• %s — <code>%s</code> (%s)" % (
            e(who), r["uid"], time.strftime("%d/%m/%y %H:%M", time.localtime(r.get("joined") or 0))))
    say(chat_id, "\n".join(lines), kb=nav_kb("admin"))


@act("admin:broadcast")
def a_admin_broadcast(uid, chat_id, mid):
    if not _need_admin(uid, chat_id):
        return
    ask(uid, chat_id, "admin_bc",
        "📢 Kirim teks broadcast (atau kirim <b>foto + caption</b> untuk broadcast media).",
        None, kb=nav_kb("admin"))


def _broadcast_text(uid, chat_id, body):
    rows = store.all_user_ids(10000)
    sent = failed = 0
    for r in rows:
        target = int(r["uid"])
        if store.is_banned(target):
            continue
        if tg.say(target, "📢 <b>Pesan Admin ECLIPSE</b>\n\n" + e(body)):
            sent += 1
        else:
            failed += 1
        time.sleep(0.05)
    say(chat_id, "📢 Broadcast selesai.\nTerkirim: <b>%d</b>\nGagal: <b>%d</b>" % (sent, failed),
        kb=nav_kb("admin"))


@on_input("admin_bc")
def i_admin_bc(uid, chat_id, mid, text, extra):
    if not _need_admin(uid, chat_id):
        return True
    _broadcast_text(uid, chat_id, text)
    return True


@on_photo("admin_bc")
def p_admin_bc(uid, chat_id, mid, path, extra):
    if not _need_admin(uid, chat_id):
        return True
    rows = store.all_user_ids(10000)
    sent = failed = 0
    for r in rows:
        target = int(r["uid"])
        if store.is_banned(target):
            continue
        if tg.photo(target, path, caption="📢 <b>Pesan Admin ECLIPSE</b>"):
            sent += 1
        else:
            failed += 1
        time.sleep(0.05)
    say(chat_id, "📢 Broadcast foto selesai.\nTerkirim: <b>%d</b>\nGagal: <b>%d</b>" % (sent, failed),
        kb=nav_kb("admin"))
    return True


@act("admin:maint")
def a_admin_maint(uid, chat_id, mid):
    if not _need_admin(uid, chat_id):
        return
    cur = (store.get_setting("maintenance", "0") or "0") == "1"
    store_set("maintenance", "0" if cur else "1")
    _v6().render(uid, chat_id, mid, "admin")
    say(chat_id, "🔧 Maintenance mode: <b>%s</b>" % ("OFF" if cur else "ON"))


@act("admin:keys")
def a_admin_keys(uid, chat_id, mid):
    if not _need_admin(uid, chat_id):
        return
    rows = store.query("SELECT key, created, note, active FROM bypass_keys ORDER BY created DESC LIMIT 20",
                       fetch="all") or []
    lines = ["🔑 <b>API KEY BYPASS</b>"]
    if rows:
        for r in rows:
            lines.append("• <code>%s</code> %s — %s" % (
                e(r["key"][:40]), "(aktif)" if r["active"] else "(nonaktif)", e(r.get("note") or "-")))
    else:
        lines.append("<i>Belum ada key.</i>")
    lines.append("\nKirim: <code>add KEY catatan</code> atau <code>del KEY</code>")
    ask(uid, chat_id, "admin_keys", "\n".join(lines), None, kb=nav_kb("admin"))


@on_input("admin_keys")
def i_admin_keys(uid, chat_id, mid, text, extra):
    if not _need_admin(uid, chat_id):
        return True
    parts = (text or "").split()
    if not parts:
        say(chat_id, "Format: add KEY catatan / del KEY", kb=nav_kb("admin"))
        return True
    op = parts[0].lower()
    if op == "add" and len(parts) >= 2:
        key = parts[1]
        note = " ".join(parts[2:])[:100]
        store.query("INSERT OR REPLACE INTO bypass_keys(key, created, note, active) VALUES(?,?,?,1)",
                    (key, int(time.time()), note))
        say(chat_id, "✅ Key ditambahkan: <code>%s</code>" % e(key[:60]), kb=nav_kb("admin"))
    elif op == "del" and len(parts) >= 2:
        store.query("DELETE FROM bypass_keys WHERE key=?", (parts[1],))
        say(chat_id, "🗑 Key dihapus: <code>%s</code>" % e(parts[1][:60]), kb=nav_kb("admin"))
    else:
        say(chat_id, "Format: add KEY catatan / del KEY", kb=nav_kb("admin"))
    return True


@act("admin:log")
def a_admin_log(uid, chat_id, mid):
    if not _need_admin(uid, chat_id):
        return
    rows = store.query("SELECT uid, ts, kind, url, result FROM bypass_log ORDER BY id DESC LIMIT 100",
                       fetch="all") or []
    if not rows:
        say(chat_id, "📋 Belum ada log bypass.", kb=nav_kb("admin"))
        return
    lines = ["📋 <b>LOG BYPASS (last %d)</b>\n" % len(rows)]
    for r in rows[:40]:
        lines.append("• %s · <code>%s</code> · uid %s · %s" % (
            time.strftime("%d/%m %H:%M", time.localtime(r["ts"])), e(r["kind"] or ""), r["uid"],
            e((r["url"] or "")[:70])))
    say(chat_id, "\n".join(lines)[:3800], kb=nav_kb("admin"))


@act("admin:backup")
def a_admin_backup(uid, chat_id, mid):
    if not _need_admin(uid, chat_id):
        return
    db = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "bot.db")
    if os.path.isfile(db):
        tg.document(chat_id, db, caption="💾 Backup DB · %s" % time.strftime("%Y-%m-%d %H:%M"),
                    kb=nav_kb("admin"))
    else:
        say(chat_id, "❌ File DB tidak ditemukan.", kb=nav_kb("admin"))
    ask(uid, chat_id, "admin_restore",
        "💾 Kirim file <b>.db</b> kalau mau restore (file lama akan dibackup dulu).", None,
        kb=nav_kb("admin"))


@on_doc("admin_restore")
def d_admin_restore(uid, chat_id, mid, doc, extra):
    if not _need_admin(uid, chat_id):
        return True
    kb = nav_kb("admin")
    name = doc.get("file_name") or ""
    if not name.lower().endswith(".db"):
        say(chat_id, "❌ Harus file <b>.db</b>.", kb=kb)
        return True
    path, _, err = fetch_doc(doc)
    if not path:
        say(chat_id, "❌ %s" % e(err), kb=kb)
        return True
    db = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "bot.db")
    try:
        import shutil
        if os.path.isfile(db):
            shutil.copyfile(db, db + ".bak_%d" % int(time.time()))
        shutil.copyfile(path, db)
        say(chat_id, "✅ DB berhasil direstore. Restart bot supaya data baru dimuat penuh.", kb=kb)
    except Exception as exc:
        say(chat_id, "❌ Gagal restore: %s" % e(str(exc)[:150]), kb=kb)
    return True


@act("admin:test")
def a_admin_test(uid, chat_id, mid):
    if not _need_admin(uid, chat_id):
        return
    lines = ["🧪 <b>TEST ENDPOINT</b>\n"]
    try:
        me = tg.api("getMe")
        lines.append("Telegram API: %s" % ("✅ OK (@%s)" % me.get("username") if me else "❌ gagal"))
    except Exception as exc:
        lines.append("Telegram API: ❌ %s" % e(str(exc)[:80]))
    try:
        from features import ai
        lines.append("AI: %s" % ("✅ siap" if getattr(ai, "ready", lambda: False)() else "⚠️ belum ada key"))
    except Exception:
        lines.append("AI: ❌ error")
    lines.append("ffmpeg: %s" % ("✅ ada" if (os.getenv("FFMPEG_BIN") or __import__("shutil").which("ffmpeg")) else "❌ tidak ada"))
    try:
        import yt_dlp
        lines.append("yt-dlp: ✅ %s" % yt_dlp.version.__version__)
    except Exception:
        lines.append("yt-dlp: ❌ tidak ada")
    try:
        import requests
        r = requests.get("https://www.google.com", timeout=10)
        lines.append("Internet: ✅ HTTP %d" % r.status_code)
    except Exception as exc:
        lines.append("Internet: ❌ %s" % e(str(exc)[:80]))
    try:
        st = store.stats()
        lines.append("DB: ✅ %d users" % st["users"])
    except Exception:
        lines.append("DB: ❌ error")
    say(chat_id, "\n".join(lines), kb=nav_kb("admin"))
