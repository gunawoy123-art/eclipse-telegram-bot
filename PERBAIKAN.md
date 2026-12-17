# PERBAIKAN ECLIPSE BOT — ringkasan lengkap

Repo: gunawoy123-art/eclipse-telegram-bot
Tanggal bedah: 17 Des 2026

---

## 1. MASALAH UTAMA: "FATAL: token tidak valid / tidak bisa konek ke Telegram"

Pesan itu dulu keluar untuk **4 sebab berbeda**, jadi kamu nggak pernah tahu mana
yang benar. Sekarang bot menulis alasan aslinya, contoh:

```
boot | token=123456…fake (45 char) | ffmpeg=/usr/bin/ffmpeg | ai=on
[api] getMe -> HTTP 401 / 401 / Unauthorized | {"ok":false,...}
FATAL: getMe gagal — HTTP 401 / code 401 / Unauthorized
Artinya: token DITOLAK Telegram (dicabut/di-revoke atau salah ketik).
```

Baca tabel ini sesuai kode yang muncul di log:

| Yang muncul di log | Artinya | Yang harus dilakukan |
|---|---|---|
| `BOT_TOKEN kosong` | Reward/Railway Variables belum diisi | Isi `BOT_TOKEN` di tab Variables, lalu Redeploy |
| `HTTP 401 / Unauthorized` | Token dicabut atau salah ketik | @BotFather → /mybots → API Token → Revoke → salin yang baru |
| `404 / Not Found` | Ada karakter kepotong/kelebihan, atau `TELEGRAM_API_BASE` salah | Hapus `TELEGRAM_API_BASE` (kosongkan) lalu redeploy |
| `409 / Conflict` | Ada 2 service jalan dengan token sama | Matikan salah satu service (mis. Worker + Web Service sekaligus) |
| `Tidak bisa konek` / DNS | Server hosting nggak bisa keluar ke api.telegram.org | Cek region/jaringan hosting |

**Cara paling cepat memastikan token valid** (tanpa membocorkan token):

```
python3 cek-token.py
```

Skrip ini menunjukkan panjang token, sidik jari (`123456…abcd`), ID bot, format
layak/tidak, lalu hasil `getMe` mentah: HTTP status + error_code + description.
Kalau hasilnya `TOKEN VALID ✅`, masalahnya bukan token — berarti hosting/jaringan.

**Jebakan paling sering** (dan paling sering bikin orang gila):
1. Token ke-paste dengan spasi atau baris baru di belakang → sekarang sudah
   dibersihkan otomatis (`strip`, buang BOM, buang prefix `bot`).
2. Token dari bot **lain** (punya dua bot, ketuker).
3. Token sudah di-**revoke** di BotFather → mati semua walau teksnya kelihatan benar.
4. Di Railway, `BOT_TOKEN` ditaruh di service yang salah.

---

## 2. ARSITEKTUR PROYEK (peta cepat)

| Bagian | Isi |
|---|---|
| `bot.py` (54KB) | inti: long-polling `getUpdates`, antrean 2 worker, downloader yt-dlp + fallback CDN langsung, upload, split file, inline keyboard, router menu |
| `features/tgapi.py` | wrapper HTTP ke Bot API (post, upload, edit, callback) |
| `features/router.py` | dispatcher teks → menu / AI / tools / agent |
| `features/deepseek.py`, `features/ai.py` | rantai AI (DeepSeek → Groq → Pollinations), Gemini untuk gambar |
| `features/tools.py`, `cheat.py`, `crack.py`, `build.py`, `re.py`, `game.py` | tool: cheat/trainer, crack, scaffold project, disasm, game |
| `features/menu.py`, `commands.py`, `extras.py`, `agent.py` | menu, perintah, web search / RAG / runner kode, agent |
| `menu_video.mp4` | video pembuka menu |

Kekuatan: alurnya sudah jalan, antrean per-chat ada, progress bar bisa diedit,
yt-dlp dipakai dengan benar, ada jalur cadangan unduhan langsung.

---

## 3. DAFTAR BUG YANG DIPERBAIKI

### A. Jalur unduh & kirim (yang kamu minta: anti limit)

1. **`direct_download` bikin file rusak saat retry** — file dibuka mode `ab`
   tanpa cek posisi, jadi setiap retry menempelkan byte dari awal lagi. Hasilnya
   video "berhasil" tapi tidak bisa diputar. Sekarang: resume dengan header
   `Range` sesuai ukuran file sementara, kalau ukuran akhir tidak sama dengan
   total → buang dan unduh ulang dari 0, lalu `os.replace` atomik.
2. **Retry tanpa batas & tanpa jeda** — sekarang maksimal 3 kali, jeda 2 detik,
   dan setiap kegagalan dicatat ke `LAST_API_ERROR`.
3. **File 50MB+ langsung ditolak** — sekarang otomatis dipecah:
   - video/audio: `ffmpeg -c copy` per `segment_time` (cepat, tanpa turun kualitas),
     tiap bagian tetap bisa diputar sendiri, caption `Bagian 1/3`;
   - kalau keyframe jarang sehingga potongan masih kebesaran → otomatis
     encode ulang **sekali** dengan bitrate dihitung dari durasi, jadi tiap
     bagian pasti di bawah limit;
   - zip/rar/apk (bukan media) → dipecah per byte (`split_bytes`), dikirim
     sebagai dokumen + instruksi cara menyatukan lagi.
4. **MP3 gagal dipotong** — `-c copy` ke muxer segment butuh `-segment_format mp3`.
   Sebelum ini file audio besar gagal diam-diam lalu dianggap error.
5. **Mode dokumen** (`d|jid|d|0`) sekarang benar-benar mengirim file apa adanya
   tanpa dipaksa jadi video/audio.
6. **Tombol mati setelah kirim gagal** — dulu folder job langsung dihapus, tombol
   MP3 / 480p / 360p / Dokumen jadi 404. Sekarang sesi disimpan 30 menit
   (`JOB_TTL`) dan dibersihkan oleh reaper.
7. **Batas ukuran kacau** — `UPLOAD_LIMIT_MB=2000` dulu diterima apa adanya
   padahal Bot API resmi tetap menolak di 50MB, jadi bot sudah "berhasil"
   lalu Telegram menolak. Sekarang otomatis dijepit: 50MB untuk API resmi,
   sampai 2000MB hanya kalau `TELEGRAM_API_BASE` (Bot API lokal) diisi.
8. **Retry 429 / rate limit upload** — menghormati `retry_after` + jeda 1.2 detik
   antar bagian, dan mendeteksi `Request Entity Too Large` (413) lalu
   memecah ulang dengan potongan 20% lebih kecil.
9. **Counter kuota user bocor** — job yang sudah dibuang reaper membuat
   `ACTIVE_PER_USER[chat_id]` tidak pernah turun, user jadi "sedang sibuk"
   selamanya. Sekarang chat_id ikut di item antrean dan counter dilepas
   walau job hilang.

### B. Keamanan (ini yang paling serius)

10. **`/run <kode python>` dijalankan sebagai siapa saja** — bot publik = siapa pun
    bisa menjalankan kode Python di server kamu (baca token, hapus file, pasang
    backdoor). Sekarang: hanya admin, harus `RUN_ALLOW=1`, environment
    dibersihkan (tanpa `BOT_TOKEN`), timeout 60 detik.
11. **`features/re.py` bisa membaca file apa saja di server** (`re disasm /etc/passwd`).
    Sekarang dibatasi ke `RE_SAMPLES_DIR` (default `./samples`).
12. **`features/build.py` path traversal** — nama proyek `../../x` bisa menulis
    file di luar folder proyek. Sekarang nama disanitasi.
13. **`features/cheat.py` scan file** — sekarang maksimal 64MB dan menolak
    file rahasia bot (`token.txt`, `.env`, `*.session`, `data/`, dll).
14. **`features/security.py` admin ID ditulis mati** (`7948737312`) — kalau itu
    bukan ID kamu, orang lain bisa jadi admin. Sekarang dari env `OWNER_ID`
    / `ADMIN_IDS`.
15. **`data/bot.db` ikut ter-commit** ke GitHub (data user). Sudah di-`.gitignore`.
    Jalankan sekali: `git rm --cached data/bot.db`.

### C. Operasional / deploy

16. **`ffmpeg` tidak ada di image deploy** → fitur MP3 & potong video mati.
    Sudah ada `Dockerfile` + `nixpacks.toml` yang memasang ffmpeg.
17. **Railway "Web Service" butuh port** — sekarang bot bisa membuka HTTP
    health check di `$PORT` (default 8080) tanpa mengganggu polling.
18. **Pesan FATAL tidak informatif** → sekarang ada log `boot |` (token tersamar,
    versi ffmpeg, yt-dlp, status AI) + `[api] getMe` mentah + saran perbaikan.
19. **`requirements.txt` memasang `manolo-bot` yang tidak dipakai** — paket itu
    tidak di-import di kode mana pun, tapi menarik `langchain`, `transformers`,
    `langgraph`, `aiogram` (ratusan MB) dan wajib Python >=3.12. Di Railway ini
    sering bikin build timeout / kehabisan memori, dan kalau gagal bot nggak
    pernah sempat jalan. Sudah dihapus dari requirements.

---

## 4. CARA DEPLOY

### Railway (paling cepat)

1. Upload/push folder ini.
2. **Variables** → tambah:
   ```
   BOT_TOKEN=token_dari_botfather
   OWNER_ID=id_telegram_kamu
   ```
   (opsional: `GEMINI_API_KEY`, `ADMIN_IDS`)
3. Pastikan cuma **satu** service yang jalan dengan token itu.
4. Kalau bot crash, lihat Deploy Logs — baris pertama sudah memberitahu
   penyebab persisnya.

### VPS / lokal

```bash
sudo apt install -y ffmpeg python3-pip
pip install -r requirements.txt
cp .env.example .env      # isi BOT_TOKEN
python3 cek-token.py      # pastikan token valid dulu
python3 bot.py
```

### Mau 2GB tanpa dipecah?

Bot API resmi tetap 50MB. Kalau kamu mau kirim file sampai 2GB utuh,
jalankan server Bot API lokal (telegram-bot-api) lalu set:

```
TELEGRAM_API_BASE=http://127.0.0.1:8081
UPLOAD_LIMIT_MB=2000
```

Tanpa itu, pemecahan otomatis tetap dipakai (dan itu sudah aman).

---

## 5. YANG BELUM DISENTUH

- Formatting/estetika menu (kamu bilang fokus analisis + perbaikan dulu).
- Rantai AI (DeepSeek → Groq → Pollinations): jalan, tapi belum ada
  pembatasan biaya/kuota per user.
- `menu_video.mp4` (1.2MB) masih di repo — kalau mau repo ringan, pindahkan
  ke CDN dan ganti path-nya.
