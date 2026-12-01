# Wilkerstat Autonomous Georeferencing Tool

[![Release](https://img.shields.io/badge/Release-v1.2.0-brightgreen.svg)](#)
[![Python](https://img.shields.io/badge/Python-3.9%2B-blue.svg)](#)
[![Format](https://img.shields.io/badge/GIS-Worldfile%20(.jgw%2F.pgw%2F.tfw)-orange.svg)](#)
[![License](https://img.shields.io/badge/License-GPL%20v3-lightgrey.svg)](#)

Alat Python untuk **memberi koordinat otomatis (georeferensi) pada peta scan Wilkerstat BPS**. Hasilnya berupa *worldfile* (`.jgw` / `.pgw` / `.tfw`) yang langsung terbaca QGIS/ArcGIS: peta scan tinggal di-drag ke QGIS dan sudah berada di lokasi yang benar, tanpa titik kontrol manual.

---

## Daftar Isi
1. [Pilih metode yang mana?](#1-pilih-metode-yang-mana)
2. [Persiapan (sekali saja)](#2-persiapan-sekali-saja)
3. [Metode 1 — Peta parsial / zoom-in (`register_partial.py`)](#3-metode-1--peta-parsial--zoom-in-register_partialpy)
4. [Metode 2 — Peta utuh (`main.py`)](#4-metode-2--peta-utuh-mainpy)
5. [Membaca hasil dan status](#5-membaca-hasil-dan-status)
6. [Memakai hasil di QGIS](#6-memakai-hasil-di-qgis)
7. [Masalah umum](#7-masalah-umum)
8. [Batasan](#8-batasan)
9. [Struktur proyek](#9-struktur-proyek)

---

## 1. Pilih metode yang mana?

Ada **dua metode**. Pilih berdasarkan jenis peta Anda.

| | **Metode 1: Parsial / zoom-in** | **Metode 2: Peta utuh** |
|---|---|---|
| Perintah | `python register_partial.py` | `python main.py` |
| Cocok untuk | Peta berlembar banyak (`_1`, `_2`, `_3` ...) yang tiap lembarnya hanya **sebagian** wilayah RT, dengan latar satelit dan garis batas merah | Peta **satu lembar** yang memuat **seluruh** batas SLS di dalam bingkai |
| Contoh | `6474010001000100_3.jpg`, `6474010002000100_1.jpg` | Peta satu lembar per SLS |
| Dari mana skala didapat | **Dicari sendiri** dari kecocokan garis (rentang 0,06–0,9 m/piksel). Tulisan skala di kertas **tidak dipercaya** | Dari tulisan skala cetak standar (1:500–1:10.000), lalu dioptimalkan |
| Yang dicocokkan | Garis merah di scan ↔ batas SLS di GeoJSON. Poligon **tidak harus utuh** | Seluruh poligon SLS ↔ bingkai peta, plus citra satelit Google Hybrid |
| Rotasi | Dianggap sudah **menghadap utara** | Mendeteksi dan memutar otomatis (0°, 90°, 180°, 270°) |
| Perlu internet | Tidak | Ya (mengunduh tile satelit) |
| Kecepatan | ± 40–140 dtk per lembar, bisa paralel | Bergantung pada kecepatan unduhan tile satelit |
| Hasil kalau salah jenis | – | Pada lembar parsial: skala/posisi **meleset jauh** |

**Cara cepat memilih:**

```
Apakah satu lembar peta memuat SELURUH batas SLS-nya?
 ├─ Ya  → Metode 2 (main.py)
 └─ Tidak (lembarnya potongan zoom-in, bernomor _1, _2, ...) → Metode 1 (register_partial.py)
```

> Pada peta Bontang Lestari dan Satimpo yang sudah diuji, semuanya adalah lembar parsial, jadi **pakai Metode 1**.

### Kenapa Metode 2 gagal pada lembar parsial?
- Ia mengira poligon SLS tampil utuh di dalam bingkai. Pada lembar zoom-in hanya sebagian garis yang terlihat.
- Pada sebagian peta atlas, teks skala, skala batang, dan label koordinat tepi bisa **sama di semua lembar** (nilai templat), sehingga tidak bisa dijadikan acuan skala.

---

## 2. Persiapan (sekali saja)

1. Pasang Python 3.9+ (centang *Add Python to PATH* saat instal).
2. Buka PowerShell di folder proyek, lalu buat dan aktifkan lingkungan virtual:
   ```powershell
   python -m venv venv
   Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
   .\venv\Scripts\Activate.ps1
   ```
3. Pasang pustaka yang dipakai:
   ```powershell
   pip install numpy opencv-python geopandas shapely rich
   ```
4. Pastikan file batas SLS ada di `assets\batas-peta\Final_SLS_202516474.geojson` (atau tunjuk file lain dengan `--geojson`).

Setiap membuka PowerShell baru, aktifkan lagi venv (langkah 2, baris `Activate.ps1`). Tanda `(venv)` di awal baris berarti sudah aktif.

> Jika path mengandung spasi (misalnya `D:\BPS Bontang\...`), **apit dengan tanda kutip**.

---

## 3. Metode 1 — Peta parsial / zoom-in (`register_partial.py`)

### Apa yang dilakukan program
1. Mencari **bingkai peta** (area gambar di dalam garis tepi) dan mengambil **garis merah batas wilayah**, termasuk garis putus-putus (batas SLS).
2. Mencari kecocokan garis merah itu dengan batas di GeoJSON: skala (m/piksel) dan posisi dicari bebas, dari kasar (grid 5 m) ke halus (1,5 m).
3. Skala dipilih berdasarkan **keunikan lokasi**, bukan hanya skor terkecil, supaya garis pendek atau lurus tidak "cocok" di mana-mana.
4. **Bertahap:**
   - **Tahap 1:** cocokkan ke poligon SLS sasaran saja. Jika hasilnya PASS, selesai.
   - **Tahap 2** (jika belum PASS): ulangi dengan **batas semua RT di kelurahan yang sama** ikut dihitung. Ini perlu karena garis merah di lembar sering memuat batas RT tetangga, bukan hanya batas RT sasaran. Hasil yang lebih baik dipakai.
5. Menulis worldfile, `.prj`, salinan citra, gambar preview, dan ringkasan CSV. **File asli tidak diubah.**

### Aturan nama file
Nama file harus diawali **ID SLS 16 digit** diikuti `_`:

```
6474010002000100_1.jpg     ← ID 6474010002000100, lembar ke-1
```

### Contoh perintah

```powershell
# 1) Satu lembar
python register_partial.py --input "D:\peta\6474010002000100_1.jpg" --output output\

# 2) Beberapa lembar tertentu
python register_partial.py --input "D:\peta\6474010002000100_1.jpg" "D:\peta\6474010002000100_2.jpg" --output output\

# 3) Satu folder penuh (otomatis paralel), lewati yang sudah selesai
python register_partial.py --input "D:\peta\010002 - Satimpo" --output output\ --skip-existing

# 4) Satu folder, tapi hanya lembar yang namanya memuat teks tertentu
python register_partial.py --input "D:\peta\010002 - Satimpo" --only 6474010002000100_1 --output output\

# 5) Hasil salah tempat? Beri perkiraan lokasi tengah lembar (lintang,bujur dari QGIS)
python register_partial.py --input "D:\peta\6474010001000200_2.jpg" --center 0.0975,117.4235 --radius 600 --output output\
```

### Semua opsi

| Opsi | Singkat | Fungsi | Bawaan |
| :--- | :--- | :--- | :--- |
| `--input` | `-i` | Satu/banyak file citra dan/atau folder (dicari sampai subfolder) | wajib |
| `--output` | `-o` | Folder hasil | `output` |
| `--geojson` | | File batas SLS (properti `idsubsls`) | `assets/batas-peta/Final_SLS_202516474.geojson` |
| `--only` | | Hanya proses file yang namanya memuat salah satu teks ini | semua |
| `--center` | | Perkiraan titik **tengah** lembar, format `lintang,bujur` | tidak dipakai |
| `--radius` | | Radius pencarian (meter) di sekitar `--center` | `1500` |
| `--workers` | `-w` | Jumlah proses paralel (0 = otomatis, maks. 6; 1 = berurutan) | `0` |
| `--steps` | | Langkah pencarian skala kasar (90 = lebih teliti, lebih lambat) | `60` |
| `--gsd-min` / `--gsd-max` | | Rentang skala yang dicari (m/piksel) | `0.06` / `0.9` |
| `--skip-existing` | | Lewati lembar yang worldfile-nya sudah ada di output | mati |

Format citra yang dibaca: `.jpg`, `.jpeg`, `.png`, `.tif`, `.tiff`.

### Hasil uji (dibanding georeferensi manual QGIS)

| Lembar | Skala hasil / manual (m/px) | Selisih pusat | Status |
| :--- | :--- | :--- | :--- |
| Bontang Lestari `_1` | 0,409 / 0,401 | 12 m | PASS |
| Bontang Lestari `_2` | 0,404 / 0,416 | 4 m | REVIEW |
| Bontang Lestari `_3` | 0,102 / 0,102 | 1 m | PASS |
| Bontang Lestari `_4` | 0,102 / 0,104 | 0,7 m | PASS |
| Satimpo RT 001 `_1` (1:2426) | 0,209 / 0,210 | 1,5 m | PASS |
| Satimpo RT 001 `_2` (1:1418) | 0,123 / 0,126 | 5 m | PASS |

Georeferensi manual sendiri hanya akurat sekitar 1–4% pada skala, jadi selisih beberapa meter belum tentu galat program.

---

## 4. Metode 2 — Peta utuh (`main.py`)

Pipeline asli proyek ini. Cocok bila satu lembar memuat seluruh poligon SLS dengan skala cetak yang benar.

### Apa yang dilakukan program
1. Mendeteksi arah utara (templat panah) dan **memutar peta** agar menghadap utara.
2. Mendeteksi bingkai peta (*neatline*).
3. Mencari kombinasi rotasi, skala, dan geseran terbaik antara garis batas pada scan dan poligon SLS (*Closed-Loop Multi-Candidate Optimizer*, distance transform).
4. Menyempurnakan posisi dengan **citra satelit Google Hybrid** (zoom 18).
5. Menilai kualitas (Quality Gate: Chamfer Error dan Containment Ratio) lalu menulis worldfile.

### Contoh perintah

```powershell
# Satu file
python main.py --input "D:\peta\peta_scan.jpg" --output output\

# Seluruh folder, simpan juga worldfile di samping citra asal
python main.py --input assets\ --output output\ --update-assets

# GeoJSON kustom
python main.py --input assets\ --geojson "D:\data\batas_sls_2025.geojson"

# Skala cetak diketahui dan benar → kunci pencarian skala
python main.py --input "peta.jpg" --scale 13962 --dpi 300
```

> Nama file harus **di dalam `--input`**. Contoh keliru: `python main.py --input a.jpg --output output\ b.jpg` (nama kedua file tidak boleh ditaruh di belakang).

### Opsi `main.py`

| Opsi | Singkat | Fungsi | Bawaan |
| :--- | :--- | :--- | :--- |
| `--input` | `-i` | File citra tunggal atau folder | `assets/` |
| `--output` | `-o` | Folder hasil | `output/` |
| `--boundary` | `-b`, `--geojson`, `-g` | File batas SLS (`.geojson`, `.gpkg`, `.shp`) | dari `.env` / bawaan |
| `--layer` | `-l` | Nama layer jika GeoPackage berlayer banyak | tidak ada |
| `--update-assets` | | Salin citra tegak dan worldfile ke folder asal | mati |
| `--skip-existing` | | Lewati peta yang sudah punya worldfile | mati |
| `--scale` | | Skala cetak (N dari 1:N); mengunci pencarian skala | tidak dipakai |
| `--scales-csv` | | CSV 2 kolom: nama file/ID SLS, skala cetak | tidak dipakai |
| `--scale-tol` | | Toleransi pencarian di sekitar skala cetak | `0.05` |
| `--dpi` | | DPI scan (A3 300 DPI = 4960×3507 px) | `300` |
| `--zoom` | `-z` | Zoom citra satelit Google Hybrid | `18` |
| `--no-clean-aux` | | Jangan hapus file pendamping lama (`.prj`, `.qpj`, `.aux.xml`) | dibersihkan |

Alternatif: `python -m core.runner --help`.

### Catatan Metode 2
- Hasil berstatus FAIL **tidak** ditulis sebagai worldfile (hanya preview untuk diagnosis).
- Jika ada tile satelit yang gagal diunduh, program mencetak peringatan dan mozaik tidak disimpan di cache. Jalankan ulang nanti.
- Unduhan tile mengikuti ketentuan layanan Google; pastikan penggunaannya sesuai kebijakan instansi.
- **Tidak cocok untuk lembar parsial** (lihat bagian 1).

---

## 5. Membaca hasil dan status

### File keluaran per lembar (di folder `output\`)

| File | Isi | Dipakai untuk |
| :--- | :--- | :--- |
| `<nama>.jgw` / `.pgw` / `.tfw` | Worldfile 6 baris (WGS84) | Otomatis dibaca QGIS bersama citra |
| `<nama>.prj` | Sistem koordinat WGS84 | Pendamping (Metode 1) |
| `<nama>.jpg` / `.png` / `.tif` | Salinan citra | **Ini yang dimasukkan ke QGIS** |
| `preview_<nama>.png` | Scan + garis hijau batas SLS hasil penyelarasan | Hanya untuk memeriksa. **Bukan** untuk QGIS |
| `hasil_register.csv` (Metode 1) | Ringkasan semua lembar: status, catatan, skala, skor, keunikan | Dibuka di Excel |

Hasil FAIL tidak menghasilkan worldfile.

### Arti status

| Status | Arti | Tindakan |
| :--- | :--- | :--- |
| **PASS** | Kecocokan rapat dan lokasinya unik | Sangat mungkin benar. Tetap lihat preview sekilas |
| **REVIEW** | Mungkin benar, tapi kurang yakin (garis pendek/lurus, kecocokan kurang rapat) | Periksa preview dan bandingkan dengan citra satelit di QGIS |
| **FAIL** | Tidak cocok / ambigu / garis merah tidak terdeteksi / ID tidak ada di GeoJSON | Georeferensi manual di QGIS, atau ulangi dengan `--center` |

Ambang Metode 1: PASS bila skor ≤ 4 m dan keunikan ≥ 4. REVIEW bila skor ≤ 10 m dan keunikan ≥ 2,5.

### Cara membaca preview
Garis **hijau** adalah batas SLS dari GeoJSON yang digambar di atas scan. Kalau garis hijau menimpa garis merah pada scan, penempatannya benar. Kalau menjauh atau bentuknya berbeda, hasilnya salah.

---

## 6. Memakai hasil di QGIS

1. *Layer → Add Layer → Add Raster Layer*, pilih **file citra** (`.jpg`/`.png`) dari folder `output\`. Worldfile dibaca otomatis.
2. **Jangan** membuka `.jgw` / `.pgw` sebagai raster (muncul "Unsupported Data Source") dan jangan memasukkan `preview_*.png` (tidak punya koordinat).
3. Atur CRS proyek ke **EPSG:4326**, lalu kurangi opasitas layer untuk membandingkan dengan citra satelit.
4. Keterangan "96 dpi" pada properti file scan bisa diabaikan. Skala tidak ditentukan dari DPI.

**Untuk lembar FAIL**, georeferensi manual: *Layer → Georeferencer*, minimal 4 titik kontrol, transformasi Polynomial 1, CRS EPSG:4326.

---

## 7. Masalah umum

| Gejala | Penyebab / solusi |
| :--- | :--- |
| `Tidak ada file citra ditemukan` | Path salah atau tidak ada file `.jpg/.png/.tif` di sana. Cek dengan `dir "path"`. Apit path dengan kutip |
| `ID tidak ada di GeoJSON` | Bagian nama file sebelum `_` tidak ada pada `idsubsls` di GeoJSON |
| FAIL: garis merah tidak terdeteksi | Lembar tidak punya garis batas merah di dalam bingkai. Kerjakan manual |
| PASS tapi posisinya salah (biasanya lembar dengan satu garis lengkung/lurus) | Lembar kurang informasi sehingga ambigu. Ulangi dengan `--center lintang,bujur --radius 600` |
| Proses terasa lama | Normal: ± 40–140 detik per lembar. Gunakan folder penuh (paralel), `--workers 4`, dan `--skip-existing` |
| `venv\Scripts\Activate.ps1` diblokir | Jalankan `Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned` terlebih dulu |
| Jalur dengan spasi gagal di `cd` | Gunakan `Set-Location -LiteralPath "D:\BPS Bontang\..."` atau apit dengan kutip |

---

## 8. Batasan

- **Asumsi menghadap utara** (Metode 1): peta yang terputar atau miring tidak ditangani.
- Metode 1 membutuhkan **garis batas merah** di dalam bingkai. Lembar tanpa garis itu (misalnya hanya hutan) ditolak.
- Lembar yang garisnya **pendek atau lurus** bisa ambigu. Status PASS pada kasus ini belum menjamin benar, jadi **selalu lihat preview**.
- Metode 2 hanya cocok untuk peta utuh dengan skala cetak yang benar, dan butuh internet.
- Konstanta meter/derajat memakai nilai khatulistiwa (cukup akurat pada lintang ≈ 0,1° seperti Bontang).
- Akurasi hasil manual QGIS yang dipakai sebagai pembanding hanya ± 1–4% pada skala.

---

## 9. Struktur proyek

```
auto-georeferencer/
├── main.py                      # Metode 2: peta utuh
├── register_partial.py          # Metode 1: peta parsial / zoom-in
├── config.py                    # Konfigurasi bawaan & ambang Quality Gate (Metode 2)
├── core/
│   ├── partial_register.py      # Algoritma Metode 1
│   ├── runner.py                # Alur dan dashboard CLI Metode 2
│   ├── viewport.py              # Deteksi bingkai peta & rotasi
│   ├── boundary.py              # Ekstraksi garis batas & Chamfer error
│   ├── optimizer.py             # Optimasi rotasi/skala/posisi (Metode 2)
│   ├── hybrid_refiner.py        # Unduh tile Google Hybrid & penyempurnaan posisi
│   ├── worldfile.py             # Penulisan worldfile
│   ├── visualizer.py            # Preview Metode 2
│   ├── loader.py                # Pemuat batas SLS (GeoPackage/GeoJSON/SHP)
│   └── template_north_arrow.png # Templat deteksi arah utara
├── assets/
│   ├── batas-peta/              # Batas SLS referensi (.geojson)
│   └── peta/                    # Peta scan per kelurahan
├── docs/
│   ├── TEORI.md                 # Landasan matematika & metodologi (Metode 2)
│   └── images/
└── output/                      # Hasil
```

---

## Lampiran — Contoh keluaran Metode 2

Metode 2 menampilkan dashboard terminal (`rich`) dan membuat preview diagnostik (peta tegak, satelit Hybrid 35%, garis hijau target, garis cyan tetangga, inset zoom 2,5×, dan lencana PASS/REVIEW/FAIL beserta Chamfer Error dan skor CAS):

```text
                 Rekapitulasi Optimasi Georeferensi Wilkerstat
┌──────┬────────────────────────┬──────────┬─────────┬───────────┬──────────────┬───────────────┬───────────┬────────┐
│  No  │ File Peta              │ Nama SLS │ Rotasi  │ Skala 1:N │ Chamfer (px) │ Err Fisik (m) │  Skor CAS │ Status │
├──────┼────────────────────────┼──────────┼─────────┼───────────┼──────────────┼───────────────┼───────────┼────────┤
│  1   │ 6474020001000100_1_... │ RT 01    │   0 deg │   1:1613  │      0.00 px │        0.00 m │      1.00 │  PASS  │
└──────┴────────────────────────┴──────────┴─────────┴───────────┴──────────────┴───────────────┴───────────┴────────┘
```

Format worldfile (6 baris: A, D, B, E, C, F; C dan F = pusat piksel kiri-atas):

```text
0.00000412351234     ← A: lebar piksel (derajat)
0.00000000000000     ← D
0.00000000000000     ← B
-0.00000412351234    ← E: tinggi piksel (negatif)
117.48912345678901   ← C: bujur piksel kiri-atas
0.13456789012345     ← F: lintang piksel kiri-atas
```

Teori lengkap (transformasi affine, distance transform, rumus Slippy Map, segmentasi warna) ada di [docs/TEORI.md](docs/TEORI.md).
