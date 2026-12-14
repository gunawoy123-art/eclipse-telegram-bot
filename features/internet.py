# -*- coding: utf-8 -*-
"""Fitur Internet: pencarian Wikipedia, definisi kata, dan pemeriksaan IP publik."""
import requests
UA = {"User-Agent": "ECLIPSEBot/5.1 (Telegram utility)"}

def search(query, limit=5):
    q = (query or "").strip()
    if not q: return []
    r = requests.get("https://id.wikipedia.org/w/api.php", params={
        "action":"query", "list":"search", "srsearch":q, "srlimit":limit,
        "format":"json", "utf8":1}, headers=UA, timeout=15)
    r.raise_for_status()
    items = r.json().get("query",{}).get("search",[])
    return [{"title":x.get("title",""), "snippet":x.get("snippet","").replace("<span class=\"searchmatch\">", "").replace("</span>", ""),
             "url":"https://id.wikipedia.org/wiki/"+str(x.get("title","")).replace(" ","_")} for x in items]

def define(word):
    w=(word or "").strip().lower()
    if not w: return None
    r=requests.get("https://api.dictionaryapi.dev/api/v2/entries/en/"+requests.utils.quote(w),headers=UA,timeout=15)
    if r.status_code == 404: return None
    r.raise_for_status(); data=r.json(); out=[]
    for entry in data[:2]:
        for meaning in entry.get("meanings",[])[:3]:
            for d in meaning.get("definitions",[])[:2]:
                out.append((meaning.get("partOfSpeech",""),d.get("definition","")))
    return out[:5]

def public_ip():
    r=requests.get("https://api.ipify.org?format=json",headers=UA,timeout=10); r.raise_for_status()
    return r.json().get("ip")
