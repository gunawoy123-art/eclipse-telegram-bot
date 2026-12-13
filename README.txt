BOT SERBA-BISA TELEGRAM (downloader + tools + AI + kreatif)
===========================================================

FITUR BARU (v2)
- Menu tombol lengkap: Tools, Kreatif, AI Tools, Premium, Downloader, Keamanan
- Tools: generator password, QR code, shortlink, kalkulator, konversi teks
  (base64/hex/url/biner/statistik), pencarian info, analisis file txt/pdf/docx
- AI: terjemah, ringkas, coding, artikel, brainstorm, pecah soal, analisis gambar
  (jalan otomatis lewat mode gratis; isi API key sendiri buat tanpa batas)
- Kreatif: AI image, logo, anime, poster, thumbnail (mode gratis otomatis),
  hapus background (butuh key remove.bg)
- Premium: riwayat percakapan, jawaban lebih panjang, prioritas
- Keamanan: verifikasi user baru, anti-spam, anti-flood, rate limit,
  blacklist, admin whitelist, log aktivitas
- Admin: /admin /users /log /ban /unban /premium /bc
- Get Key: /getkey (captcha -> vplink -> key), /key KODE, /keygen, /keylist,
  /setgetkey, /setvplink, /gate on|off, /setwait, /setkeydur, /keyapi
- AI & gambar jalan TANPA API key (mode gratis, ada jeda antre). Isi ai_key.txt
  kalau mau tanpa batas.
- Get Key: /getkey (captcha -> vplink -> key), /key KODE, /keygen, /keylist,
  /setgetkey, /setvplink, /gate on|off, /setwait, /setkeydur, /keyapi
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
- Batas kirim Bot API resmi ~50MB per file.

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
