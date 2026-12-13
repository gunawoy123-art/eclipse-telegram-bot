# ECLIPSE Telegram Downloader

## Fitur
- Menu inline Telegram
- Tautan publik TikTok, YouTube, Instagram, dan Facebook
- Pilihan video atau audio
- Unduhan diproses di server

## Jalankan di hosting
1. Unggah seluruh isi folder ini ke repository GitHub.
2. Buat project/service worker dari repository tersebut di penyedia hosting.
3. Atur environment variable `BOT_TOKEN` dengan token bot yang baru dan belum pernah dibagikan.
4. Jalankan perintah `python bot.py`.

`Procfile` sudah berisi perintah worker untuk platform yang mendukung Procfile.

## Catatan deployment
- Server perlu menyediakan FFmpeg agar penggabungan format video yang memerlukannya dapat berjalan.
- Batas file keluaran bot ini 45 MB agar sesuai batas pengiriman Telegram Bot API.
- Gunakan hanya untuk konten yang kamu miliki atau yang pemiliknya mengizinkan pengunduhan.
- Beberapa platform dapat membatasi unduhan, meminta login, atau mengubah sistemnya sehingga tautan tertentu mungkin gagal.
- Jangan masukkan token bot ke GitHub atau membagikannya di chat. Simpan sebagai secret/environment variable.
