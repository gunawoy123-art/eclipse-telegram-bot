ECLIPSE V5 — PERBAIKAN VIDEO MENU

Penyebab yang ditemukan:
- bot.py sebelumnya memakai `import menu`.
- Import tersebut dapat mengambil `menu.py` lama di root repository, bukan `features/menu.py` yang mengirim video.

Perbaikan:
- bot.py sekarang memakai `from features import menu` agar modul menu yang benar dipakai.
- Saat startup, bot mencatat lokasi modul menu dan status keberadaan menu_video.mp4.
- Pengiriman video mencatat hasil atau alasan kegagalan Telegram API.
- menu_video.mp4 disertakan di root dan berformat MP4, ukuran sekitar 1.2 MB.

Struktur repository:
- bot.py
- menu_video.mp4
- requirements.txt
- features/ (semua file Python di dalamnya)

Pemasangan:
1. Ekstrak ZIP.
2. Unggah ISI ZIP ke root repository GitHub, bukan folder ZIP-nya.
3. Timpa file lama. Hapus `menu.py` lama di root jika ada; menu sekarang diambil dari `features/menu.py`.
4. Pastikan hanya satu instance bot menggunakan token yang sama.
5. Redeploy Railway.
6. Kirim /start. Jika video masih gagal, periksa log startup `menu aktif: ...` dan log `[menu-video]` untuk melihat alasan Telegram API.

Jangan unggah token bot atau file rahasia ke GitHub. Simpan token di Variables Railway.
