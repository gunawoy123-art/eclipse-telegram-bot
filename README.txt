BOT SERBA-BISA TELEGRAM (downloader + tools + AI + kreatif)
===========================================================

>>> KALAU API_ID/API_HASH SUDAH DIISI TAPI VIDEO MASIH DIPOTONG,
    BACA: DIAGNOSA-API-ID.md  (kirim /diag ke bot, penyebabnya langsung kelihatan)
    Ringkas: penyebab paling umum = build masih Nixpacks (bukan Dockerfile),
    atau ada 2 instance bot jalan dengan token yang sama.

FITUR BARU (v2)
- Menu tombol lengkap: Tools, Kreatif, AI Tools, Premium, Downloader, Keamanan
- Tools: generator password, QR code, shortlink, kalkulator, konversi teks
  (base64/hex/url/biner/statistik), pencarian info, analisis file txt/pdf/docx
- AI: terjemah, ringkas, coding, artikel, brainstorm, pecah soal, analisis gambar
  (jalan otomatis lewat mode gratis; isi API key sendiri buat tanpa batas)
- Kreatif: AI image, logo, anime, poster, thumbnail (mode gratis otomatis),
  hapus background (butuh key remove.bg)
- Premium: riwayat percakapan, jawaban lebih panjang, prioritas
- Keamanan: captcha user baru nonaktif, anti-spam, anti-flood, rate limit,
  blacklist, admin whitelist, log aktivitas
- Admin: /admin /users /log /ban /unban /premium /bc
- AI & gambar jalan TANPA API key (mode gratis, ada jeda antre). Isi ai_key.txt
  kalau mau tanpa batas.
- AI & gambar jalan TANPA API key (mode gratis, ada jeda antre). Isi ai_key.txt
  kalau mau tanpa batas.

Panduan lengkap fitur baru: BACA-FITUR.txt

- Ratusan situs lewat yt-dlp: YouTube, TikTok, Instagram, Facebook, X/Twitter,
  Threads, Reddit, Vimeo, Dailymotion, Twitch, SoundCloud, Telegram, dll.
- LINK FILE LANGSUNG (CDN/hosting): .mp4 .mkv .webm .mov .mp3 .m4a .wav ...
  Termasuk link yang diproteksi Referer / hotlink (tanpa Referer -> 403).
  Bot otomatis mengirim Referer yang benar + cookie kalau ada cookies.txt.
- Pilih resolusi 144p - 4K, atau ambil MP3 192 kbps.
- Subtitle (tempel ke mp4), playlist (maks 10 video sekali kirim).
- Antrean + worker terbatas, aman untuk RAM kecil (2 worker default).
- Kalau Telegram menolak video, otomatis dikirim sebagai dokumen.
- Unduhan terputus -> lanjut sendiri (resume) sampai 4 kali coba.
- Video TIDAK PERNAH dipecah. Image Docker ikut menyalakan server Bot API
  lokal (mode --local), jadi satu video sampai 2000 MB terkirim utuh.
  Syarat: isi API_ID & API_HASH dari my.telegram.org.
  Detail: baca TANPA-PECAH.md

ISI PAKET
- bot.py             kode utama
- requirements.txt   dependensi python
- .env.example       contoh isi token
- cookies.txt.example contoh cookie (opsional, buat situs yang butuh login)

CARA JALAN
1) Pasang dependensi + ffmpeg
     pip3 install -r requirements.txt
     sudo apt install -y ffmpeg        # wajib buat gabung video+audio & MP3

2) Isi token dari @BotFather (/newbot)
     export BOT_TOKEN=123456:ABC-DEF...
   atau buat file .env berisi:  BOT_TOKEN=123456:ABC-DEF...
   atau file token.txt berisi tokennya saja.

3) Jalankan
     python3 bot.py

4) Buka bot di Telegram -> /start -> kirim link.

PERINTAH
  /start /help     bantuan
  /mp3 <link>      langsung ambil audio MP3
  /id              lihat chat_id

CATATAN
- ffmpeg tidak ada? Bot tetap jalan, tapi hanya format yang sudah ada audionya,
  dan MP3 tidak bisa dikonversi.
- File >50MB tidak bisa dikirim lewat Bot API resmi. Pilih resolusi lebih kecil
  atau ambil MP3.
- Situs yang minta login: taruh cookies.txt (format Netscape, hasil ekspor
  ekstensi "Get cookies.txt") di folder yang sama dengan bot.py.
- Update yt-dlp kalau ada situs yang tiba-tiba error:
     pip3 install -U yt-dlp


INTEGRASI MANOLO AI
-------------------
Manolo dipakai sebagai library di belakang ECLIPSE. Bot Telegram, token,
menu, downloader, tombol, admin, dan fitur lama tetap memakai ECLIPSE.
Jangan jalankan proses polling Manolo terpisah dengan token ECLIPSE yang sama.

Railway Variables yang diperlukan:
- BOT_TOKEN (atau TELEGRAM_BOT_TOKEN) = token bot ECLIPSE yang sudah ada
- GOOGLE_API_KEY atau GEMINI_API_KEY = API key Gemini milik pemilik bot
- MANOLO_AI=1 untuk mengaktifkan Manolo; set 0 untuk kembali ke AI lama

Dependensi manolo-bot dipasang otomatis dari requirements.txt. Integrasi
memerlukan Python 3.12 atau lebih baru. Bila Manolo gagal dimuat, jalur AI
lama ECLIPSE tetap menjadi fallback.
