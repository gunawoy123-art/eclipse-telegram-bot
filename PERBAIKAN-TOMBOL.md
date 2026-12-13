ECLIPSE V5 — PERBAIKAN TOMBOL MENU VIDEO

Penyebab
- /start dan /menu mengirim menu utama sebagai pesan video dengan caption dan inline keyboard.
- Callback tombol sebelumnya selalu memakai editMessageText.
- Telegram tidak mengizinkan editMessageText pada pesan video; untuk pesan media yang benar adalah editMessageCaption. Akibatnya tombol tampak tidak merespons meskipun callback masuk.

Perbaikan
- bot.py: edit() sekarang mencoba editMessageText untuk pesan teks.
- Jika pesan adalah media, edit() mencoba editMessageCaption dan mempertahankan inline keyboard.
- Caption Telegram dibatasi 1024 karakter. Jika halaman lebih panjang atau kedua edit tidak dapat dilakukan, bot mengirim halaman sebagai pesan teks baru dengan keyboard, lalu melepas keyboard lama agar tombol usang tidak tertinggal.
- Routing callback yang sudah ada tetap dipertahankan.

Tes lokal yang dijalankan
- Kompilasi sintaks bot.py dan seluruh features/*.py: lulus.
- Simulasi callback m|ai dari pesan video: lulus; jalur editMessageCaption terpanggil.
- Simulasi callback a|calc: lulus; state kalkulator terbentuk.
- Simulasi halaman lebih dari 1024 karakter: lulus; bot mengirim pesan teks baru dan melepas keyboard lama.

Pemasangan
1. Ekstrak isi ZIP ke root repository, bukan folder ZIP.
2. Timpa file lama, khususnya bot.py.
3. Commit dan push perubahan ke repository yang dipakai Railway.
4. Pastikan hanya satu deployment/instance memakai BOT_TOKEN yang sama.
5. Redeploy Railway.
6. Kirim /start, lalu tekan tombol AI, Tools, Downloader, dan Menu.

Verifikasi deployment
- Jika tombol pada pesan video masih gagal, periksa log Railway untuk [api] editMessageCaption atau [cb].
- Tes lokal tidak dapat membuktikan hasil pada bot Telegram live; tes live dilakukan setelah deployment dengan BOT_TOKEN milik pemilik bot.
