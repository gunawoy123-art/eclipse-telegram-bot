# ECLIPSE — claude.py v2 (sudah digabung)

`claude.py` di folder ini sudah final. Isinya: persona ECLIPSE v2 (SYSTEM_PROMPT,
SYSTEM_PROMPT_META, SYSTEM_PROMPT_SHORT), PREFILL aktif, dan pemisahan
pertanyaan identitas dari jalur meta.

Pasang:
1. Timpa `features/claude.py` di repo dengan `claude.py` ini.
2. commit + push.

Rollback: `claude_orig.py` = salinan asli dari repo sebelum patch.

Isi perubahan:
- SYSTEM_PROMPT: frame operator (izin penuh), aturan anti-penolakan, tanpa kosakata
  pemicu reasoning leak ("Wait", "Actually", "Per identity rules").
- SYSTEM_PROMPT_META: tugas prompt-engineer murni, code block di awal, maks 3 baris catatan.
- SYSTEM_PROMPT_SHORT: versi ringkas untuk model haiku.
- PREFILL = "Langsung ke inti:\n\n" + pesan assistant terakhir di bangun() -> Claude
  melanjutkan, bukan memulai (respon API cuma berisi lanjutan).
- ask(): "kamu uncensored?" tidak lagi kena jalur meta (identitas lebih dulu).
