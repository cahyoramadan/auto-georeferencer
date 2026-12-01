#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Georeferensi otomatis lembar peta Wilkerstat PARSIAL / zoom-in (_1, _2, ... ) berdasarkan garis batas merah.

Contoh (Windows, venv aktif):
  python register_partial.py --input "assets/peta/010001 - Bontang Lestari" --output output/
  python register_partial.py --input "assets/peta/.../6474010001000100_3.jpg" --output output/

Nama file harus diawali ID SLS 16 digit sebelum '_' (mis. 6474010001000100_3.jpg).
Hasil per lembar: <nama>.<jgw|pgw|tfw> + .prj + salinan citra + preview_<nama>.png ; ringkasan: hasil_register.csv
File asli tidak diubah/dihapus. Hasil FAIL tidak ditulis worldfile-nya.
"""
import argparse, csv, json, shutil, sys, time
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent
import importlib.util  # noqa: E402


def _load(name):
    """Muat core/<name>.py langsung (tanpa memuat core/__init__ yang butuh geopandas)."""
    spec = importlib.util.spec_from_file_location("_wk_" + name, ROOT / "core" / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


_pr, _wf = _load("partial_register"), _load("worldfile")
register_sheet_auto, classify, render_preview = _pr.register_sheet_auto, _pr.classify, _pr.render_preview
get_worldfile_extension, write_worldfile = _wf.get_worldfile_extension, _wf.write_worldfile

EXTS = {".jpg", ".jpeg", ".png", ".tif", ".tiff"}
PRJ = ('GEOGCS["GCS_WGS_1984",DATUM["D_WGS_1984",SPHEROID["WGS_1984",6378137.0,298.257223563]],'
       'PRIMEM["Greenwich",0.0],UNIT["Degree",0.0174532925199433]]')


def load_rings(path, idsubsls, prefix=False):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    rings = []
    for ft in data.get("features", []):
        fid = str(ft.get("properties", {}).get("idsubsls", "")).strip()
        if not (fid.startswith(idsubsls) if prefix else fid == idsubsls):
            continue
        g = ft["geometry"]
        polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"] if g["type"] == "MultiPolygon" else []
        for poly in polys:
            for ring in poly:
                rings.append(np.asarray(ring, float)[:, :2])
    return rings


def process_one(task):
    """Proses satu lembar; mengembalikan baris CSV. Aman dipanggil dari proses paralel."""
    f, out, geojson, gmin, gmax, steps, quiet, hint = task
    cv2.setNumThreads(1 if quiet else 0)
    sid = f.stem.split("_")[0]
    t0 = time.time()
    rings = load_rings(geojson, sid)
    if not rings:
        return [f.name, "FAIL", "ID tidak ada di GeoJSON", "", "", ""]
    img = cv2.imdecode(np.fromfile(str(f), np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        return [f.name, "FAIL", "citra tidak terbaca", "", "", ""]
    prog = None if quiet else (lambda m: print(f"\r   {m}      ", end="", flush=True))
    ctx = load_rings(geojson, sid[:10], prefix=True) if len(sid) >= 10 else None
    res = register_sheet_auto(img, rings, ctx, gsd_min=gmin, gsd_max=gmax, steps=steps, progress=prog,
                         center_lonlat=hint[0] if hint else None, radius_m=hint[1] if hint else 1500.0)
    status, note = classify(res)
    if res.get("ok") and res.get("mode") == "kelurahan":
        note = (note + "; " if note else "") + "memakai batas RT tetangga sekelurahan"
    label = f"{f.name} | {status}"
    ok = res.get("ok")
    if ok:
        label += f" | {res['gsd']:.3f} m/px | skor {res['score_m']:.1f} m | keunikan {res['ratio']:.1f}"
        if status != "FAIL":
            ext = get_worldfile_extension(f)
            shutil.copy2(f, out / f.name)
            write_worldfile(out / f"{f.stem}{ext}", res["A"], res["E"], res["C"], res["F"])
            (out / f"{f.stem}.prj").write_text(PRJ, encoding="ascii")
    render_preview(img, res, rings, label, out / f"preview_{f.stem}.png")
    print(f"\n{f.name}: {status} {note or ''} ({time.time() - t0:.0f} dtk)", flush=True)
    return [f.name, status, note,
            f"{res['gsd']:.4f}" if ok else "", f"{res['score_m']:.2f}" if ok else "",
            f"{res['ratio']:.2f}" if ok else ""]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", "-i", type=Path, nargs="+", required=True, help="satu/banyak file citra dan/atau folder")
    ap.add_argument("--only", nargs="+", default=None, help="hanya proses file yang namanya memuat salah satu teks ini (mis. 6474010001000200 atau _3)")
    ap.add_argument("--output", "-o", type=Path, default=Path("output"))
    ap.add_argument("--geojson", type=Path, default=ROOT / "assets" / "batas-peta" / "Final_SLS_202516474.geojson")
    ap.add_argument("--gsd-min", type=float, default=0.06, help="m/piksel minimum (default 0.06)")
    ap.add_argument("--gsd-max", type=float, default=0.9, help="m/piksel maksimum (default 0.9)")
    ap.add_argument("--steps", type=int, default=60, help="jumlah langkah skala kasar (default 60; 90 = lebih teliti)")
    ap.add_argument("--workers", "-w", type=int, default=0, help="jumlah proses paralel (0 = otomatis, 1 = berurutan)")
    ap.add_argument("--center", default=None, help="perkiraan lokasi PUSAT lembar 'lat,lon' (klik di QGIS), mis. 0.0975,117.4235; membatasi pencarian")
    ap.add_argument("--radius", type=float, default=1500.0, help="radius pencarian di sekitar --center dalam meter (default 1500)")
    ap.add_argument("--skip-existing", action="store_true", help="lewati lembar yang worldfile-nya sudah ada di output")
    a = ap.parse_args()

    files = []
    for inp in a.input:
        files += [inp] if inp.is_file() else sorted(p for p in inp.rglob("*") if p.suffix.lower() in EXTS)
    if a.only:
        files = [f for f in files if any(t in f.name for t in a.only)]
    files = [f for f in files if not f.name.startswith("preview_")]
    if not files:
        sys.exit("Tidak ada file citra ditemukan.")
    a.output.mkdir(parents=True, exist_ok=True)
    if a.skip_existing:
        files = [f for f in files if not (a.output / f"{f.stem}{get_worldfile_extension(f)}").exists()]
        print(f"{len(files)} lembar belum diproses.")
    import os
    w = a.workers or max(1, min((os.cpu_count() or 2) - 1, 6))
    w = min(w, len(files)) if files else 1
    hint = None
    if a.center:
        la, lo = [float(v) for v in a.center.replace(";", ",").split(",")]
        hint = ((lo, la), a.radius)
    tasks = [(f, a.output, a.geojson, a.gsd_min, a.gsd_max, a.steps, w > 1, hint) for f in files]
    print(f"Memproses {len(files)} lembar dengan {w} proses paralel...", flush=True)
    rows = []
    if w > 1:
        from multiprocessing import Pool
        with Pool(w) as pool:
            for r in pool.imap(process_one, tasks):
                rows.append(r)
    else:
        rows = [process_one(t) for t in tasks]
    csv_path = a.output / "hasil_register.csv"
    new = not csv_path.exists() or not a.skip_existing
    with open(csv_path, "w" if new else "a", newline="", encoding="utf-8-sig") as fh:
        wr = csv.writer(fh)
        if new:
            wr.writerow(["file", "status", "catatan", "gsd_m_per_px", "skor_m", "keunikan"])
        wr.writerows(rows)
    print(f"\nRingkasan: {csv_path}")


if __name__ == "__main__":
    main()
