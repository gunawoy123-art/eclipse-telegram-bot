# Perbaikan: video pecah jadi `index.mp4.part00 / part01` + terkirim sebagai FILE

## Penyebab sebenarnya (ketemu)

`entrypoint.sh` mengekspor nama variabel **`TELEGRAM_API_BASE`**,
sedangkan `bot.py` cuma membaca **`TG_API_BASE`**.

Akibatnya:

1. Server Bot API lokal nyala (API_ID & API_HASH kamu sudah benar), **tapi bot tidak tahu**.
2. `USE_LOCAL_API` tetap `False` → batas kirim dianggap **45 MB**.
3. Video 87,8 MB dianggap "kebesaran" → dipotong 2 bagian (45 MB + 42,8 MB)
   dan dikirim lewat `sendDocument` → makanya yang kamu terima **file .part00/.part01**, bukan video.

Jadi bukan API_ID-nya yang salah, bukan downloader-nya yang rusak —
cuma **nama variabel tidak nyambung**, satu baris.

## Yang diperbaiki

1. **Nama variabel disambung** — `bot.py` sekarang membaca
   `TG_API_BASE`, `TELEGRAM_API_BASE`, dan `BOTAPI_BASE`. `entrypoint.sh` mengekspor keduanya.
2. **Bot menyalakan sendiri server Bot API lokal** (tidak bergantung entrypoint/start command Railway),
   plus watchdog tiap 40 detik: server mati → hidup lagi otomatis.
   Kalau server di 127.0.0.1:8081 sudah hidup tapi env belum diisi, bot mendeteksi sendiri dan langsung memakainya.
3. **Pemecahan file DIHAPUS TOTAL.** `split_file()` sekarang langsung error kalau dipanggil —
   tidak ada lagi jalur yang menghasilkan `.part00/.part01`.
4. **Kalau masih kena batas → video diperkecil, bukan dipotong.**
   `fit_single_file()` menurunkan bitrate/resolusi bertahap (720p → 480p → 360p → 240p)
   sampai muat, hasilnya tetap **satu file .mp4 yang bisa diputar**.
   Jadi walau server lokal gagal nyala, kamu tetap dapat 1 video utuh (bukan 10 bagian).
5. **Video dikirim sebagai video** (`sendVideo` + `supports_streaming`), dokumen hanya dipakai
   sebagai pilihan terakhir kalau Telegram tetap menolak video.
6. **Pesan bot jujur** — kalau sedang memperkecil, dia bilang sedang memperkecil,
   bukan "terkirim 2 bagian". Kalau berhasil: "terkirim satu file utuh".
7. **Laporan boot ke admin**: setiap start, bot kirim 1 pesan berisi mode, batas satu file,
   status API_ID/API_HASH — jadi kelihatan langsung dia pakai server lokal atau masih cloud.

## Hasil tes di sini (bukan di Railway kamu)

| Uji | Masukan | Hasil |
|---|---|---|
| Mode cloud, video besar | 99 MB | 1 pesan video, **43,2 MB**, tanpa `.part` |
| Mode server lokal | 99 MB | 1 pesan video, **99 MB utuh, tanpa diperkecil** |
| API menolak "too large" | 99 MB | diperkecil sekali lagi → 1 file 30,2 MB, terkirim |

Durasi video tetap sama setelah diperkecil (12,00 detik → 12,00 detik), jadi tidak ada bagian yang hilang.

Yang **belum** dites: upload sungguhan ke Telegram pakai token kamu dari Railway
(di sini tidak ada token asli). Cocokkan lewat pesan boot yang dikirim bot setelah deploy.

## Cara pasang

1. Upload / push project ini (ganti `bot.py` dan `entrypoint.sh`).
2. Railway → **Settings → Build → Builder = Dockerfile** (jangan Nixpacks).
3. **Replicas = 1**, hapus deployment lama yang masih jalan (dua instance = pesan tabrakan).
4. Redeploy. Setelah online, bot kirim pesan boot ke kamu. Yang benar:

```
Mode: server lokal
Batas satu file: 1,9 GB
Pemecahan file: MATI (video selalu 1 file utuh)
API_ID: ada · API_HASH: ada
```

Kalau tulisan di pesan boot masih `api.telegram.org (50 MB)`, berarti binari
`telegram-bot-api` belum ikut ke-build (build masih lewat Nixpacks) —
kirim isi pesan boot itu, dari situ langsung kelihatan.

## Variabel yang dipakai

| Nama | Isi |
|---|---|
| `BOT_TOKEN` | token @BotFather |
| `API_ID` / `API_HASH` | my.telegram.org → API development tools |
| `OWNER_ID` | ID Telegram kamu (untuk pesan boot) |
| `BOTAPI_PORT` | opsional, default 8081 |
| `UPLOAD_LIMIT_MB` | opsional, default 2000 |

Kalau `API_ID`/`API_HASH` kosong: bot tetap jalan, batas 50 MB,
tapi video besar **diperkecil jadi satu file** — tetap tidak dipecah.
