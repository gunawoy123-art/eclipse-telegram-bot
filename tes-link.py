"""Tes cepat di server, tanpa lewat Telegram.

Pakai:
    python3 tes-link.py "https://situs/index.m3u8"

Kalau berhasil, keluar JSON berisi duration / width / height —
dan file MP4-nya ikut disimpan supaya bisa diputar manual.
"""

import sys
import shutil
import video_fix as v

if len(sys.argv) < 2:
    print('Pakai: python3 tes-link.py "<link m3u8 / video>"')
    raise SystemExit(1)

url = sys.argv[1]
try:
    info = v.build(url)
except Exception as e:
    print("GAGAL:", e)
    raise SystemExit(2)

sisa = shutil.move(info.path, "hasil-tes.mp4")
print("OK -> %s" % sisa)
print("durasi : %.1f detik" % info.duration)
print("ukuran : %.2f MB" % (info.size / 1048576.0))
print("resolusi: %dx%d" % (info.width, info.height))
