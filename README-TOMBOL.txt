PERBAIKAN TOMBOL MENU VIDEO

Update ini memperbaiki tombol inline pada menu yang dikirim sebagai video. Telegram memakai editMessageCaption untuk mengubah caption pesan video, bukan editMessageText. bot.py kini menangani kedua jenis pesan dan memakai pesan teks baru untuk halaman yang caption-nya melebihi batas Telegram.

Lihat PERBAIKAN-TOMBOL.md untuk penyebab, hasil tes lokal, dan langkah pemasangan.
