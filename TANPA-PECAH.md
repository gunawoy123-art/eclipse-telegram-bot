# Video Keluar UTUH — Tidak Dipecah Lagi

**Keluhan:** "Downloader videonya masih pecah pecah 10 dan harus tidak pecah."
**Status:** sudah diperbaiki. Mulai versi ini bot **tidak pernah lagi memotong video**.

---

## 1. Kenapa dulu pecah jadi 10 bagian

Bukan bug di kode download-nya. Ini batas keras Telegram:

| Jalur | Batas satu file |
|---|---|
| `api.telegram.org` (Bot API resmi) | **50 MB** |
| Server Bot API lokal (`telegram-bot-api --local`) | **2000 MB** |

Video 700 MB tidak mungkin dikirim lewat jalur resmi — server Telegram menolaknya
(`400 Request Entity Too Large`). Jadi kode lama "menyelamatkan" dengan memotong
video jadi beberapa bagian supaya bisa lewat. Hasilnya: 10 potongan file.

**Satu-satunya cara video besar keluar utuh adalah menaikkan batasnya**, yaitu
menjalankan server Bot API lokal. Itu yang sekarang dipasang di dalam image.

---

## 2. Apa yang diubah

### a. Pemecahan dimatikan total
`AUTO_SPLIT` sekarang default **0**. Jalur `split_media()` / `upload_parts()`
tidak pernah dipanggil lagi kecuali kamu sendiri yang menyalakannya.

### b. Server Bot API lokal ikut jalan otomatis
`Dockerfile` sekarang dua tahap:
1. kompilasi `telegram-bot-api` dari sumber (sekali saat build),
2. menyalin biner-nya ke image bot.

`entrypoint.sh` menyalakan server itu di `127.0.0.1:8081` (mode `--local`),
lalu menjalankan bot dengan `TELEGRAM_API_BASE` menunjuk ke sana.
Hasilnya: **batas kirim 2000 MB per file**.

### c. Kalau file masih di atas 2000 MB
`fit_single()` memperkecil videonya jadi **satu file** (bitrate diturunkan,
resolusi tetap) — tetap utuh, tidak dipotong-potong.

### d. Kalau server lokal belum aktif (API_ID/API_HASH kosong)
Bot **tidak** memecah file. Bot mengirim pesan jelas + tombol pilihan
(MP3 / 480p / 360p / dokumen) dan panduan mengisi `API_ID` & `API_HASH`.
Tidak ada lagi kejadian "dapat 10 potongan tanpa penjelasan".

### e. Ikut dibenerin
- `getFile` di mode `--local` mengembalikan **path absolut di disk**, bukan URL.
  Semua pembacaan file dari Telegram sekarang mendeteksi itu (kalau tidak,
  di mode lokal semua unduhan file dari Telegram akan gagal).
- URL file tidak lagi di-hardcode ke `api.telegram.org` — ikut server yang dipakai.
- `features/tgapi.py`: ditambah `fetch_file()` dan `e()` yang dipanggil
  `menu.py` tapi belum ada (sebelumnya analisis dokumen/gambar diam-diam gagal).
- Unggahan > 150 MB menampilkan status "Mengunggah … (satu file utuh)".

---

## 3. Cara pakai (Railway / Render / VPS)

### Railway
1. Push folder ini ke repo (Dockerfile ikut).
2. Service → **Settings → Build → Builder = Dockerfile** (jangan Nixpacks;
   Nixpacks tidak bisa ikut menyalakan server Bot API lokal).
3. **Variables**:

   | Nama | Isi |
   |---|---|
   | `BOT_TOKEN` | token dari @BotFather |
   | `API_ID` | dari my.telegram.org → *API development tools* |
   | `API_HASH` | dari halaman yang sama |
   | `OWNER_ID` | ID Telegram kamu |

   `API_ID` & `API_HASH` gratis, cuma perlu login my.telegram.org.
4. Deploy. Di log akan muncul:
   ```
   [entrypoint] server lokal SIAP — upload sampai 2000 MB per file (tanpa pecah)
   mode TANPA PECAH aktif | Bot API lokal http://127.0.0.1:8081 | batas kirim 2000.0 MB satu file
   ```

### VPS / Docker biasa
```bash
docker build -t eclipse-bot .
docker run -d --restart=always \
  -e BOT_TOKEN=xxxxx -e API_ID=123456 -e API_HASH=abc123 \
  -e OWNER_ID=123456789 \
  -v eclipse-data:/data \
  eclipse-bot
```
Volume `/data` **penting**: folder kerja server Bot API (sesi + cache file)
harus tetap ada saat container restart.

### Tanpa Docker (VPS manual)
```bash
# 1. server Bot API lokal
git clone --recursive https://github.com/tdlib/telegram-bot-api.git
cd telegram-bot-api && mkdir build && cd build
cmake -DCMAKE_BUILD_TYPE=Release .. && cmake --build . --target install -j4

telegram-bot-api --api-id=123456 --api-hash=abc123 --local \
  --http-port=8081 --dir=/data/botapi &

# 2. bot
export TELEGRAM_API_BASE=http://127.0.0.1:8081
export BOT_TOKEN=xxxxx
python3 bot.py
```

---

## 4. Yang berubah di environment

| Variable | Default baru | Arti |
|---|---|---|
| `AUTO_SPLIT` | `0` | **0 = video tidak pernah dipecah** |
| `UPLOAD_LIMIT_MB` | otomatis (2000 lokal / 49 resmi) | jangan diisi kalau ragu |
| `API_ID`, `API_HASH` | kosong | isi supaya mode tanpa pecah nyala |
| `BOTAPI_PORT` | `8081` | port server lokal di dalam container |

---

## 5. Sudah dites apa

Dijalankan di sandbox (bukan di server kamu):

```
[1] file muat limit        -> 1 file utuh                          OK
[2] kebesaran + server lokal -> diperkecil, terkirim 1 file, pecah=0 OK
[3] kebesaran tanpa server -> tidak dipecah, keluar panduan API_ID   OK
```
Video uji 6 detik: setelah diperkecil hasilnya **1 file, durasi tetap 6,01 detik**
(tidak terpotong), ukuran di bawah batas.

**Belum dites:** upload sungguhan ke Telegram dari server kamu (sandbox tidak
punya token asli). Setelah deploy, kirim satu video > 100 MB dan lihat log —
harus muncul satu pesan video, bukan `Bagian 1/10`.

---

## 6. Kalau masih pecah

Berarti yang jalan masih versi lama / builder-nya Nixpacks. Cek log boot:
- Ada `mode TANPA PECAH aktif` → sudah versi baru.
- Tidak ada → image lama. Ganti Builder ke Dockerfile lalu redeploy.
- Kalau `API_ID`/`API_HASH` belum diisi, log akan bilang
  `API_ID/API_HASH belum diisi` — isi dulu, jangan kirim video besar.
