# ellJihoon

Aplikasi chat AI. Frontend di `static/`, backend di `server.py`.

## Menjalankan
1. `cp .env.example .env` lalu isi key, base URL, dan nama model.
2. `pip install -r requirements.txt`
3. `uvicorn server:app --host 0.0.0.0 --port 8000`
4. Buka http://localhost:8000

API key hanya ada di `.env` di server. Tidak ada di browser.

## Catatan
- Logo, video, dan library di `static/assets/` masih punya asal yang sama dengan file asli. Ganti logo jika mau.
- Cek syarat penggunaan penyedia AI yang kamu pakai, termasuk soal rebranding dan penggunaan komersial.
