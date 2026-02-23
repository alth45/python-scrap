# 🌸 Scraper Toko Bunga Jabodetabek

Scraper otomatis untuk mengumpulkan data toko bunga dari Google Maps.

## Data yang Dikumpulkan
- ✅ Nama Toko
- ✅ Alamat Lengkap
- ✅ No. Telepon
- ✅ Website
- ✅ Email (dari website toko)
- ✅ Rating & Jumlah Review
- ✅ Jam Buka
- ✅ URL Foto

## Cara Install & Jalankan

### 1. Pastikan Python sudah terinstall
```
python --version
```
Harus Python 3.8 ke atas. Download di: https://python.org

### 2. Install library
```
pip install -r requirements.txt
```

### 3. Install browser Playwright
```
playwright install chromium
```

### 4. Jalankan scraper
```
python scraper.py
```

### 5. Hasil tersimpan di:
- `toko_bunga.csv` → bisa dibuka di Excel
- `toko_bunga.json` → untuk kebutuhan API/database

---

## Konfigurasi (di dalam scraper.py)

| Setting | Default | Keterangan |
|---------|---------|------------|
| `MAX_PER_QUERY` | 50 | Maks toko per keyword pencarian |
| `MIN_DELAY` | 1.5 | Jeda minimum antar aksi (detik) |
| `MAX_DELAY` | 3.5 | Jeda maksimum antar aksi (detik) |
| `headless` | True | `False` = tampilkan browser |

## Tips
- Jangan set delay terlalu kecil agar tidak diblokir Google
- Kalau mau tambah kota, tambah di list `SEARCH_QUERIES`
- Script auto-save setiap selesai 1 query, aman kalau terputus di tengah jalan

## Perkiraan Waktu
- ~15 kota/query × ~50 toko = **750 toko**
- Estimasi waktu: **2-4 jam** tergantung koneksi internet