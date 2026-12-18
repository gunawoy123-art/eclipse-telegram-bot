# API_ID & API_HASH SUDAH DIISI, TAPI MASIH DIPOTONG — INI PENYEBABNYA

Kamu sudah benar isi `API_ID` dan `API_HASH`. Kalau hasilnya masih sama, penyebabnya
**bukan** variabel itu — tapi salah satu dari 4 hal di bawah. Sekarang bot bisa
**memberi tahu sendiri yang mana**, jadi tidak perlu tebak-tebakan lagi.

---

## 1. Cara paling cepat: kirim `/diag` ke bot

Di chat pribadi dengan bot, ketik:

```
/diag
```

Bot membalas laporan seperti ini:

```
🩺 DIAGNOSA ECLIPSE
mode: LOKAL (tanpa pecah)          ← harus ini. kalau "resmi", berarti server lokal tidak jalan
batas_kirim: 2.0 GB                 ← harus 2.0 GB
api_base: http://127.0.0.1:8081
api_id: ada (8 digit)               ← harus "ada"
api_hash: ada (32 karakter)         ← harus "ada"
binari_botapi: /usr/local/bin/…     ← harus ada isinya. kalau "-", image-nya salah build
server_lokal: ready (port 8081 kebuka)
alasan: server Bot API lokal aktif
ffmpeg: ada
start_dari: CMD/start command langsung
konflik_polling: 0                  ← kalau > 0, ada instance lain jalan
log_botapi: …                       ← 3 baris terakhir dari server lokal
```

Perintah ini **admin-only** (OWNER_ID). Kalau bot bilang "khusus admin",
berarti `OWNER_ID` belum diisi di Variables.

**Lewat browser juga bisa:** buka `https://<domain-service-kamu>/status`
(Railway → Settings → Networking → Generate Domain kalau belum ada domain).
Isinya sama, format JSON. Tidak perlu lihat log lagi.

---

## 2. Empat penyebab, dan cara mengenalinya dari `/diag`

### A. Build masih lewat Nixpacks (PALING SERING)

Gejala di `/diag`:

```
binari_botapi: -
server_lokal: failed
alasan: biner telegram-bot-api tidak ada di image (build masih lewat Nixpacks…)
```

Artinya container-nya tidak berisi server Bot API lokal, jadi batas tetap 50 MB
walaupun `API_ID` sudah ada.

Obat:
1. Railway → service kamu → **Settings → Build → Builder = Dockerfile**
   (jangan Nixpacks).
2. Pastikan `Dockerfile` ikut ter-push ke repo.
3. Redeploy.

Di project ini sudah ada `railway.toml` yang **memaksa** Builder = Dockerfile,
tapi kalau dashboard diset manual ke Nixpacks dan repo belum di-push ulang,
setting lama masih dipakai.

### B. Ada 2 instance jalan dengan token yang sama

Gejala di `/diag`:

```
konflik_polling: 7
```

dan di log berulang:

```
[poll] KONFLIK: ada instance LAIN memakai token yang sama
```

Telegram hanya mengirim pesan ke **satu** instance. Kalau instance lama masih
hidup (yang belum ada server lokalnya), sebagian permintaan dilayani instance
lama itu → hasilnya 50 MB lagi, padahal yang baru sudah benar.

Obat:
1. Railway → service → **Deployments** → hapus/stop deployment lama.
2. Pastikan **Replicas = 1** (jangan 2).
3. Kalau ada service lain (staging / test) pakai token yang sama → matikan,
   atau pakai token bot berbeda.
4. Cek juga di tempat lain: bot yang sama pernah dijalankan di VPS/Replit?
   Matikan dulu.

### C. API_ID/API_HASH masuk ke service yang salah

Variabel itu hanya berlaku untuk **service tempat bot jalan**. Kalau kamu
menambahkannya di service lain (atau di "Shared Variables" yang tidak
di-attach), container bot tidak menerimanya.

Gejala di `/diag`:

```
api_id: TIDAK ADA
api_hash: TIDAK ADA
```

Padahal di dashboard kelihatan sudah diisi.

Obat: buka service bot → Variables → pastikan `API_ID` dan `API_HASH` ada
**di service itu**, bukan di project/shared. Setelah itu **Redeploy**
(mengubah variable tidak otomatis me-restart container di semua kondisi).

Catatan: nilai yang masih ada tanda kutip (`"123456"`) atau spasi di belakang
sekarang dibersihkan otomatis, jadi itu bukan masalah lagi.

### D. Container kehabisan RAM → server lokal dibunuh sistem

Gejala di `/diag`:

```
alasan: server lokal berhenti sendiri — <potongan log>
```

`log_botapi`-nya biasanya menyebut `bad_alloc`, `Killed`, atau
`Not enough memory`.

Server Bot API lokal (`--local`) menyimpan file sementara di disk dan butuh
RAM untuk upload besar. Untuk video 1–2 GB:

- Naikkan RAM service ke minimal **1 GB** (2 GB lebih aman).
- Pastikan `BOTAPI_DIR` menunjuk ke volume/disk yang lega (default `/data/botapi`).
- Jangan set `UPLOAD_LIMIT_MB` lebih dari 2000 — API lokal menolak di atas itu,
  bot sekarang menjepitnya otomatis.

---

## 3. Yang aku ubah di versi ini

1. **Bot menyalakan server Bot API lokalnya SENDIRI.**
   Dulu bot cuma menunggu entrypoint/Docker CMD yang menyalakannya. Kalau
   start command di dashboard diganti jadi `python3 bot.py`, server lokal tidak
   pernah nyala → 50 MB selamanya. Sekarang bot yang menyalakan, entrypoint
   cuma jadi cara kedua. Jadi benar apa pun start command-nya.

2. **Tidak lagi mundur permanen ke 50 MB.**
   Dulu: gagal sekali dalam 60 detik → batas 50 MB sampai redeploy.
   Sekarang: ada watchdog tiap 40 detik. Server mati → dinyalakan ulang →
   batas naik lagi ke 2 GB → kamu dapat notifikasi "pulih" di Telegram.
   (Sudah diuji: server lokal dibunuh paksa, pulih sendiri tanpa redeploy.)

3. **Laporan boot ke admin.** Setiap start, bot kirim 1 pesan: mode, batas
   kirim, dan kalau gagal — penyebabnya. Tidak perlu buka log Railway lagi.

4. **`/diag` + `/status`.** Cek status kapan pun, dari Telegram atau browser.

5. **Deteksi instance dobel.** Log + notifikasi jelas kalau ada 2 bot dengan
   token sama (penyebab paling membingungkan: "kadang utuh, kadang dipotong").

6. **Pesan "file kebesaran" sekarang jujur.** Dulu selalu menyuruh isi
   API_ID walaupun sudah diisi. Sekarang yang ditampilkan **penyebab nyata**
   plus langkah yang sesuai kondisi container.

7. **Teks menu diperbaiki.** Dulu tertulis "aku pecah otomatis" — sekarang
   "diperkecil jadi satu file utuh (tidak dipecah)".

8. **`railway.toml`** memaksa Builder = Dockerfile.

---

## 4. Urutan deploy yang benar

1. Push project ini ke repo (atau upload zip-nya ke Railway).
2. Railway → Variables (di service bot):
   - `BOT_TOKEN` (wajib)
   - `OWNER_ID` (wajib, biar `/diag` bisa dipakai)
   - `API_ID`, `API_HASH` (dari my.telegram.org → API development tools)
3. Settings → Build → Builder = **Dockerfile**.
4. Replicas = **1**. Hapus deployment lama.
5. Redeploy. Build pertama 5–12 menit (server Bot API dikompilasi sekali di image).
6. Setelah bot online, cek pesan boot dari bot, lalu kirim `/diag`.
   Yang benar:
   - `mode: LOKAL (tanpa pecah)`
   - `batas_kirim: 2.0 GB`
   - `server_lokal: ready`
   - `konflik_polling: 0`
7. Tes kirim video > 100 MB. Hasilnya **satu** pesan video, bukan Bagian 1/10.

---

## 5. Kalau masih bermasalah

Kirim ke aku isi `/diag` (satu pesan itu saja). Dari situ langsung kelihatan
yang mana dari 4 penyebab di atas — tidak perlu tebak-tebakan lagi.
