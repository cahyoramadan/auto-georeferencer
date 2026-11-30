# Wilkerstat Autonomous Georeferencing Tool (v1.1.0)

[![Release](https://img.shields.io/badge/Release-v1.1.0-brightgreen.svg)](#)
[![Python](https://img.shields.io/badge/Python-3.9%2B-blue.svg)](#)
[![Format](https://img.shields.io/badge/GIS-ESRI%20Worldfile%20(.jgw)-orange.svg)](#)
[![License](https://img.shields.io/badge/License-GPL%20v3-lightgrey.svg)](#)

Aplikasi Python modular untuk menghasilkan worldfile (`.jgw` / `.pgw` / `.tfw`) secara otomatis dari peta scan Wilkerstat BPS. Terdapat **dua mode**:

| Mode | Perintah | Cocok untuk |
| :--- | :--- | :--- |
| **A. Lembar parsial / zoom-in** (baru) | `register_partial.py` | Peta multi-lembar (`_1`, `_2`, ...) yang hanya menampilkan sebagian wilayah RT dengan garis batas merah, skala cetak tidak bisa dipercaya |
| **B. Lembar utuh** (asli) | `main.py` | Peta yang menampilkan seluruh poligon SLS di dalam bingkai dengan skala cetak yang benar |

> 📖 **Dokumentasi Teori & Matematika**: Penjelasan komprehensif mengenai formulasi transformasi affine, distance transform 2D, formula Slippy Map geodetik, hingga segmentasi warna diferensial dapat dibaca pada [**docs/TEORI.md**](docs/TEORI.md).

---

## 📸 Contoh Hasil & Antarmuka

### 1. Citra Verifikasi Visual Mandiri (`preview_*.png`, Mode B)
Setiap peta scan yang diproses akan menghasilkan citra preview diagnostik komprehensif beresolusi tinggi:
- **Base Map**: Peta scan yang telah ditegakkan (*North-Up*).
- **Google Hybrid Basemap**: Penyelarasan citra satelit resolusi tinggi (Zoom 18) dengan transparansi 35%.
- **Target Boundary**: Garis kontur poligon GeoJSON target (hijau tebal).
- **Neighboring Boundary**: Poligon SLS tetangga (cyan).
- **Inset Zoom 2.5x**: Jendela pembesaran detail tepi batas untuk memvalidasi ketepatan piksel secara langsung.
- **Diagnostic Badge**: Status kepatuhan Quality Gate (*PASS / REVIEW / FAIL*), nilai Chamfer Error, estimasi deviasi fisik dalam meter, dan skor CAS (*Composite Alignment Score*).

<p align="center">
  <img src="docs/images/sample_verification_preview.jpg" alt="Sample Verification Preview" width="850">
</p>

---

### 2. Live Dynamic CLI Terminal Dashboard (Mode B)
Proses eksekusi batch menampilkan dashboard terminal interaktif bertenaga `rich` yang memperbarui progres per peta dan tabel rekapitulasi secara *real-time*:

```text
  Memproses Dataset Peta... ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ 100% 0:00:10
┌───────────────────────────── Status Peta Aktif ─────────────────────────────┐
│ Peta Aktif: [1/1] 6474020001000100_1_georeferenced.png (RT 01)              │
│ Tahapan   : [1. Arah Utara ✓] [2. Satelit Hybrid ✓] [3. Garis Batas SLS ✓] [4. Simpan Worldfile ✓]
│ Detail    : ▶ Seluruh pemrosesan peta selesai 100%!                         │
└─────────────────────────────────────────────────────────────────────────────┘

                 Rekapitulasi Optimasi Georeferensi Wilkerstat                 
┌──────┬────────────────────────┬──────────┬─────────┬───────────┬──────────────┬───────────────┬───────────┬────────┐
│  No  │ File Peta              │ Nama SLS │ Rotasi  │ Skala 1:N │ Chamfer (px) │ Err Fisik (m) │  Skor CAS │ Status │
├──────┼────────────────────────┼──────────┼─────────┼───────────┼──────────────┼───────────────┼───────────┼────────┤
│  1   │ 6474020001000100_1_... │ RT 01    │   0 deg │   1:1613  │      0.00 px │        0.00 m │      1.00 │  PASS  │
└──────┴────────────────────────┴──────────┴─────────┴───────────┴──────────────┴───────────────┴───────────┴────────┘
```

---

### 3. File Keluaran Standar GIS (`.jgw` / `.pgw`)
Menghasilkan worldfile standar ESRI/QGIS 6-baris dengan koordinat geografis WGS84 (EPSG:4326) berpresisi 14 digit desimal:

```text
0.00000412351234
0.00000000000000
0.00000000000000
-0.00000412351234
117.48912345678901
0.13456789012345
```

---

## 🆕 Mode A — Georeferensi Lembar Parsial (`register_partial.py`)

### Masalah yang diselesaikan
Pada peta hasil atlas multi-lembar (mis. `6474010001000100_1` … `_6`), tiap lembar adalah potongan zoom-in dengan latar satelit. Teks skala cetak, skala batang, dan label koordinat tepi **sama di semua lembar** sehingga bukan nilai sebenarnya per lembar, dan poligon RT tidak muat utuh di satu lembar. Mode B gagal pada kasus ini (skala terkunci pada nilai salah, atau poligon tidak utuh).

### Cara kerja
1. Mendeteksi bingkai peta (*neatline*) dan mengekstrak **garis merah batas wilayah** (bagian poligon RT yang masuk lembar).
2. Mencari skala bebas pada rentang 0,06–0,9 m/piksel (tidak memakai teks skala cetak) dengan pencocokan *chamfer* bertingkat (kasar 5 m → halus 1,5 m).
3. Skor simetris: garis scan → poligon dan poligon (hanya bagian di dalam jendela) → garis scan, sehingga poligon tidak perlu utuh.
4. Skala diurutkan dengan **rasio keunikan** (skor terbaik kedua di lokasi lain ÷ skor terbaik), bukan skor mentah, agar garis pendek/lurus tidak "cocok" di mana-mana.
5. Menulis worldfile, `.prj` (WGS84), salinan citra, preview, dan CSV ringkasan. File asli tidak diubah/dihapus.

### Penggunaan
Nama file harus diawali ID SLS 16 digit sebelum `_`, mis. `6474010001000100_3.jpg`.

```powershell
# Satu file
python register_partial.py --input "assets\peta\010001 - Bontang Lestari\6474010001000100_3.jpg" --output output\

# Beberapa file / folder sekaligus
python register_partial.py --input "folderA" "folderB\6474010001000200_6.jpg" --output output\

# Satu folder penuh, paralel, lewati yang sudah selesai
python register_partial.py --input "assets\peta\010001 - Bontang Lestari" --output output\ --skip-existing

# Hanya lembar yang namanya memuat teks tertentu
python register_partial.py --input "assets\peta\010001 - Bontang Lestari" --only 6474010001000200_6 6474010001000200_7 --output output\
```

| Opsi | Alias | Deskripsi | Default |
| :--- | :--- | :--- | :--- |
| `--input` | `-i` | Satu/banyak file citra dan/atau folder (rekursif) | wajib |
| `--output` | `-o` | Direktori hasil | `output` |
| `--geojson` | | File batas SLS (GeoJSON, properti `idsubsls`) | `assets/batas-peta/Final_SLS_202516474.geojson` |
| `--only` | | Hanya proses file yang namanya memuat salah satu teks | semua |
| `--workers` | `-w` | Jumlah proses paralel (0 = otomatis, maks. 6; 1 = berurutan) | `0` |
| `--steps` | | Langkah pencarian skala kasar (90 = lebih teliti, lebih lambat) | `60` |
| `--gsd-min` / `--gsd-max` | | Rentang skala pencarian (m/piksel) | `0.06` / `0.9` |
| `--skip-existing` | | Lewati lembar yang worldfile-nya sudah ada di output | `False` |

### Keluaran (per lembar)
- `<nama>.jgw|.pgw|.tfw` — worldfile (tidak ditulis bila status FAIL)
- `<nama>.prj` — sistem koordinat WGS84
- `<nama>.<jpg|png|tif>` — salinan citra (tambahkan **file citra ini** ke QGIS, bukan worldfile)
- `preview_<nama>.png` — scan + garis hijau batas SLS hasil penyelarasan (hanya untuk dilihat, bukan untuk QGIS)
- `hasil_register.csv` — ringkasan: file, status, catatan, skala (m/px), skor (m), keunikan

### Status
| Status | Arti | Tindakan |
| :--- | :--- | :--- |
| **PASS** | Skor ≤ 4 m dan keunikan ≥ 4 | Sangat mungkin benar; cek preview sekilas |
| **REVIEW** | Skor ≤ 10 m dan keunikan ≥ 2,5 (atau skala menempel di batas pencarian) | Cek preview dan bandingkan dengan citra satelit di QGIS |
| **FAIL** | Di luar ambang, garis merah tidak terdeteksi, atau ID tidak ada di GeoJSON | Georeferensi manual di QGIS |

### Hasil uji (pembanding: georeferensi manual QGIS)
| Lembar | Status | Skala (m/px) hasil / manual | Selisih pusat |
| :--- | :--- | :--- | :--- |
| `_1` | PASS | 0,411 / 0,401 | 12 m |
| `_2` | REVIEW | 0,403 / 0,416 | 5 m |
| `_3` | PASS | 0,102 / 0,102 | 0,6 m |
| `_4` | PASS | 0,104 / 0,104 | 3 m |

Georeferensi manual sendiri hanya akurat ±1–4% pada skala, sehingga selisih pada `_1`/`_2` belum tentu galat program.

### Batasan
- Asumsi **North-Up** (tanpa rotasi/skew) dan piksel persegi.
- Wajib ada garis merah batas wilayah di dalam bingkai; tanpa itu → FAIL.
- Lembar yang garisnya pendek/lurus ambigu → REVIEW/FAIL.
- Waktu proses ± 40–55 detik per lembar per proses (lebih cepat dengan paralel).
- Konstanta meter/derajat memakai nilai khatulistiwa (cukup untuk lintang ≈ 0,1°).

---

## 🌟 Fitur Mode B (`main.py`)

1. **Closed-Loop Multi-Candidate Optimizer**: mengevaluasi rotasi ortogonal (0°, 90°, 180°, 270°), skala standar kartografis dan translasi spasial dengan *Hierarchical 2D Distance Transform Convolution*.
2. **Refinement Google Hybrid**: mengunduh mozaik tile satelit (zoom 18) untuk penyesuaian sub-piksel. Bila ada tile yang gagal diunduh, program mencetak peringatan dan mozaik tidak di-cache.
3. **Quality Gate**: Chamfer Error (≤ 2,5 px atau ≤ 1,0 m) dan Containment Ratio (≥ 85%). Hasil berstatus FAIL tidak ditulis sebagai worldfile.
4. **Format standar GIS**: worldfile 6-baris WGS84; membersihkan file auxiliary usang (`.prj`, `.qpj`, `.aux.xml`) kecuali dengan `--no-clean-aux`.

> ⚠️ Mode B mengasumsikan poligon SLS tampil utuh dalam bingkai. Pada lembar parsial/zoom-in, skor dan skalanya tidak dapat diandalkan; gunakan Mode A.
>
> ℹ️ Catatan Google Hybrid: pengunduhan tile mengikuti ketentuan layanan Google. Pastikan penggunaannya sesuai kebijakan instansi.

---

## 📂 Struktur Direktori

```
wilkerstat/
├── main.py                      # Entry point Mode B
├── register_partial.py          # Entry point Mode A (lembar parsial)  [baru]
├── config.py                    # Konfigurasi default & ambang Quality Gate
├── .env.example                 # Template path referensi SLS
├── core/
│   ├── __init__.py
│   ├── runner.py                # Orkestrator CLI Mode B & Rich Dashboard
│   ├── partial_register.py      # Algoritma Mode A                      [baru]
│   ├── viewport.py              # Deteksi neatline bingkai & rotasi citra
│   ├── boundary.py              # Ekstraksi kontur batas & Chamfer error
│   ├── hybrid_refiner.py        # Unduh Google Hybrid tile & korelasi struktural
│   ├── optimizer.py             # Closed-Loop Multi-Candidate Optimizer
│   ├── worldfile.py             # Penulisan worldfile (.jgw/.pgw/.tfw)
│   ├── visualizer.py            # Preview verifikasi Mode B
│   ├── loader.py                # Pemuat batas SLS (GeoPackage/GeoJSON/SHP)
│   └── template_north_arrow.png
├── assets/
│   ├── batas-peta/              # Batas referensi SLS (.geojson)
│   └── peta/                    # Peta scan per kelurahan (contoh: "010001 - Bontang Lestari")
├── docs/
│   ├── TEORI.md
│   └── images/
└── output/
```

---

## 🚀 Panduan Penggunaan Mode B (`main.py`)

```powershell
# Satu file
python main.py --input "path/to/peta_scan.jpg" --output output/

# Seluruh folder, simpan worldfile di samping citra asal
python main.py --input assets/ --output output/ --update-assets

# GeoJSON kustom
python main.py --input assets/ --geojson "D:/data/batas_sls_2025.geojson"

# Skala cetak diketahui dan benar (mengunci pencarian skala)
python main.py --input "peta.jpg" --scale 13962 --dpi 300
```

### Opsi `main.py`

| Opsi | Alias | Deskripsi | Default |
| :--- | :--- | :--- | :--- |
| `--input` | `-i` | File citra tunggal atau direktori | `assets/` |
| `--output` | `-o` | Direktori hasil | `output/` |
| `--boundary` | `-b`, `--geojson`, `-g` | File batas SLS (`.geojson`, `.gpkg`, `.shp`) | `.env` / default |
| `--layer` | `-l` | Nama layer GeoPackage multi-layer | `None` |
| `--update-assets` | | Salin citra tegak & worldfile ke folder asal | `False` |
| `--skip-existing` | | Lewati peta yang sudah punya worldfile | `False` |
| `--scale` | | Skala cetak (N dari 1:N); mengunci pencarian skala | `None` |
| `--scales-csv` | | CSV 2 kolom: nama file/ID SLS, skala cetak | `None` |
| `--scale-tol` | | Toleransi pencarian di sekitar skala cetak | `0.05` |
| `--dpi` | | DPI scan peta (A3 300 DPI = 4960×3507 px) | `300` |
| `--zoom` | `-z` | Zoom Google Hybrid | `18` |
| `--no-clean-aux` | | Jangan hapus file auxiliary | bersihkan |

Alternatif: `python -m core.runner --help`.

---

## 🧰 Tips QGIS
- Tambahkan hanya file citra (`.jpg`/`.png`) lewat *Layer > Add Layer > Add Raster Layer*; worldfile dibaca otomatis. Jangan membuka `.jgw`/`.pgw` sebagai raster.
- File `preview_*.png` tidak memiliki georeferensi; hanya untuk pemeriksaan visual.
- Metadata "96 dpi" pada properti file scan dapat diabaikan; ukuran fisik tidak dipakai untuk menentukan skala.
- Untuk lembar FAIL: *Layer > Georeferencer*, GCP ≥ 4 titik, transformasi Polynomial 1, EPSG:4326.
