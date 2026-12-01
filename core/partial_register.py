#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Georeferensi lembar peta Wilkerstat (termasuk lembar PARSIAL / zoom-in) dengan
mencocokkan garis batas merah pada scan ke batas poligon SLS.

Perbedaan dari optimizer.py:
  * Skala TIDAK diambil dari tulisan skala cetak (pada lembar-lembar hasil atlas, teks skala
    dan koordinat tepi bingkai sama untuk semua lembar sehingga tidak bisa dipercaya).
    Skala dicari bebas pada rentang gsd_min..gsd_max (meter/piksel).
  * Skor simetris: garis scan -> poligon dan poligon (hanya bagian di dalam jendela) -> garis scan,
    sehingga poligon tidak perlu masuk utuh di dalam bingkai.
  * Skala dipilih dengan rasio KEUNIKAN (skor terbaik kedua di lokasi lain / skor terbaik),
    bukan skor mentah, agar garis pendek/lurus tidak 'cocok' di mana-mana pada skala kecil.

Asumsi: peta North-Up (tanpa rotasi/skew), piksel persegi.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence

import cv2
import numpy as np

M_LON = 111319.5   # meter per derajat bujur (khatulistiwa)
M_LAT = 110574.0   # meter per derajat lintang (khatulistiwa)


def _load_detect_map_viewport():
    """Muat detect_map_viewport tanpa memicu import core.runner (menghindari dependensi berat)."""
    try:
        from core.viewport import detect_map_viewport  # type: ignore
        return detect_map_viewport
    except Exception:
        p = Path(__file__).with_name("viewport.py")
        spec = importlib.util.spec_from_file_location("_wk_viewport", p)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod.detect_map_viewport


# ------------------------------------------------------------------ geometri
def rings_from_geometry(geom) -> List[np.ndarray]:
    """Ambil semua cincin (exterior + lubang) dari Polygon/MultiPolygon sebagai array (n,2) lon/lat."""
    if geom is None:
        return []
    gt = getattr(geom, "geom_type", "")
    if gt == "Polygon":
        rings = [geom.exterior] + list(geom.interiors)
        return [np.asarray(r.coords, float)[:, :2] for r in rings]
    if gt in ("MultiPolygon", "GeometryCollection"):
        out: List[np.ndarray] = []
        for g in geom.geoms:
            out.extend(rings_from_geometry(g))
        return out
    return []


# ------------------------------------------------------------------ sisi scan
def extract_red_line(img_bgr: np.ndarray, box, s_min: int = 110, rb_min: int = 45, rg_min: int = 55, join_dashes: bool = False) -> np.ndarray:
    """Masker garis merah batas wilayah di dalam viewport (hasil dipotong ke viewport)."""
    bx, by, bw, bh = box
    hsv = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2HSV)
    b, g, r = [c.astype(np.int16) for c in cv2.split(img_bgr)]
    H, S, V = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
    red = (((H < 12) | (H > 165)) & (S > s_min) & (V > 90) & (r - b > rb_min) & (r - g > rg_min))

    m = np.zeros(red.shape, np.uint8)
    y1, y2, x1, x2 = by + 10, by + bh - 10, bx + 10, bx + bw - 10
    m[y1:y2, x1:x2] = red[y1:y2, x1:x2].astype(np.uint8) * 255

    # buang gumpalan (atap merah, tulisan tangan): simpan komponen yang memanjang
    q = 0.25
    ms = (cv2.resize(m, (0, 0), fx=q, fy=q, interpolation=cv2.INTER_AREA) > (15 if join_dashes else 60)).astype(np.uint8)
    if join_dashes:  # sambungkan garis putus-putus (batas SLS) sebelum disaring panjangnya
        ms = cv2.dilate(ms, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7)))
    n, lab, st, _ = cv2.connectedComponentsWithStats(ms, connectivity=8)
    diag_vp = np.hypot(bw, bh) * q
    keep = np.zeros(n, bool)
    for i in range(1, n):
        _x, _y, w, h, area = st[i]
        if np.hypot(w, h) >= 0.08 * diag_vp and area <= 0.45 * np.hypot(w, h) * (40 if join_dashes else 12):
            keep[i] = True
    full = cv2.resize(keep[lab].astype(np.uint8) * 255, (m.shape[1], m.shape[0]), interpolation=cv2.INTER_NEAREST)
    return cv2.bitwise_and(m, full)[by:by + bh, bx:bx + bw]


# ------------------------------------------------------------------ sisi poligon
def _to_local_m(rings, ref):
    lon0, lat0 = ref
    return [np.column_stack([(r[:, 0] - lon0) * M_LON, (lat0 - r[:, 1]) * M_LAT]) for r in rings]


def _raster_rings(rings_m, xmin, ymin, xmax, ymax, cs):
    W = max(2, int(np.ceil((xmax - xmin) / cs)))
    H = max(2, int(np.ceil((ymax - ymin) / cs)))
    img = np.zeros((H, W), np.uint8)
    for r in rings_m:
        pts = np.round(np.column_stack([(r[:, 0] - xmin) / cs, (r[:, 1] - ymin) / cs]) * 16).astype(np.int32)
        cv2.polylines(img, [pts.reshape(-1, 1, 2)], False, 255, 1, cv2.LINE_8, 4)
    return img


def _dt_cap(binary, cap_cells):
    d = cv2.distanceTransform((binary == 0).astype(np.uint8), cv2.DIST_L2, 3)
    return np.minimum(d, cap_cells).astype(np.float32)


def _kernel_at(mask_full, g, cs):
    f = g / cs
    kw = max(3, int(round(mask_full.shape[1] * f)))
    kh = max(3, int(round(mask_full.shape[0] * f)))
    return cv2.resize(mask_full, (kw, kh), interpolation=cv2.INTER_AREA).astype(np.float32) / 255.0


def _score_map(poly_bin, poly_dt, kern, cs, cap_m, min_len_ratio=0.25):
    """Peta skor (meter) untuk semua posisi kernel; kecil = cocok."""
    cap = cap_m / cs
    kh, kw = kern.shape
    wsum = float(kern.sum())
    if wsum < 3:
        return None
    s1 = cv2.filter2D(poly_dt, -1, (kern / wsum).astype(np.float32), borderType=cv2.BORDER_CONSTANT)
    dtm = np.minimum(cv2.distanceTransform((kern < 0.15).astype(np.uint8), cv2.DIST_L2, 3), cap).astype(np.float32)
    P = (poly_bin > 0).astype(np.float32)
    num = cv2.filter2D(P, -1, dtm, borderType=cv2.BORDER_CONSTANT)
    den = cv2.filter2D(P, -1, np.ones((kh, kw), np.float32), borderType=cv2.BORDER_CONSTANT)
    s2 = np.where(den >= min_len_ratio * wsum, num / np.maximum(den, 1e-6), cap)
    return (s1 + s2) * 0.5 * cs


# ------------------------------------------------------------------ rutin utama
def register_sheet(
    img_bgr: np.ndarray,
    rings_lonlat: Sequence[np.ndarray],
    gsd_min: float = 0.06,
    gsd_max: float = 0.9,
    steps: int = 90,
    margin_m: float = 3000.0,
    n_refine: int = 3,
    center_lonlat=None,
    radius_m: float = 1500.0,
    dash_join: bool = True,
    progress: Optional[Callable[[str], None]] = None,
) -> Dict:
    """
    Cari skala (m/piksel) dan posisi lembar. Mengembalikan dict:
    A, E, C, F (worldfile), gsd, score_m, ratio, box, line_pixels, edge_scale (bool).
    """
    say = progress or (lambda s: None)
    detect_map_viewport = _load_detect_map_viewport()
    box = detect_map_viewport(img_bgr)
    bx, by, bw, bh = box
    mask = extract_red_line(img_bgr, box)
    line_px = int((mask > 0).sum())
    min_px = 3000 * (img_bgr.shape[0] * img_bgr.shape[1]) / (4960.0 * 3507.0)
    # Garis putus-putus (batas SLS) / pucat: coba ekstraksi longgar + penyambung putus; pakai bila jauh lebih banyak garis
    mask_b = extract_red_line(img_bgr, box, s_min=70, rb_min=30, rg_min=35, join_dashes=True)
    px_b = int((mask_b > 0).sum())
    if dash_join and px_b > 1.5 * line_px:
        mask, line_px = mask_b, px_b
    out: Dict = dict(box=box, line_pixels=line_px)
    if line_px < min_px:
        out.update(ok=False, reason="garis merah batas tidak terdeteksi di dalam bingkai")
        return out

    ref = (float(min(r[:, 0].min() for r in rings_lonlat)), float(max(r[:, 1].max() for r in rings_lonlat)))
    rm = _to_local_m(rings_lonlat, ref)
    allx = np.concatenate([r[:, 0] for r in rm])
    ally = np.concatenate([r[:, 1] for r in rm])
    xmin, xmax = allx.min() - margin_m, allx.max() + margin_m
    ymin, ymax = ally.min() - margin_m, ally.max() + margin_m

    # ---- tahap 1: kasar
    cs = max(5.0, max(xmax - xmin, ymax - ymin) / 4000.0)
    cap_m = 200.0
    pb = _raster_rings(rm, xmin, ymin, xmax, ymax, cs)
    pdt = _dt_cap(pb, cap_m / cs)
    ys, xs = np.mgrid[0:pb.shape[0], 0:pb.shape[1]]
    allowed = None
    if center_lonlat is not None:  # petunjuk lokasi dari pengguna: batasi pusat lembar ke dalam lingkaran
        hx = (center_lonlat[0] - ref[0]) * M_LON
        hy = (ref[1] - center_lonlat[1]) * M_LAT
        allowed = (xmin + xs * cs - hx) ** 2 + (ymin + ys * cs - hy) ** 2 <= radius_m ** 2
    cands = []
    grid = np.geomspace(gsd_min, gsd_max, steps)
    for i, g in enumerate(grid):
        say(f"pencarian skala kasar {i + 1}/{len(grid)}")
        k = _kernel_at(mask, g, cs)
        sm = _score_map(pb, pdt, k, cs, cap_m)
        if sm is None:
            continue
        if allowed is not None:
            sm = np.where(allowed, sm, 1e9).astype(np.float32)
            if sm.min() >= 1e9:
                continue
        iy, ix = np.unravel_index(np.argmin(sm), sm.shape)
        kh, kw = k.shape
        x0 = xmin + (ix - kw / 2.0 + 0.5) * cs
        y0 = ymin + (iy - kh / 2.0 + 0.5) * cs
        b = float(sm[iy, ix])
        far = (np.hypot(xs - ix, ys - iy) * cs) > max(200.0, 0.25 * bw * g)
        sec = min(float(sm[far].min()), cap_m) if far.any() else cap_m
        cands.append((sec / max(b, 0.5), g, x0, y0, b))
    if not cands:
        out.update(ok=False, reason="tidak ada kandidat skala")
        return out
    cands.sort(key=lambda c: -c[0])

    # ---- tahap 2: halus (cs = 1.5 m) di sekitar kandidat terbaik
    best = None
    cs2, pad = 1.5, 60.0
    for ratio, g0, x0, y0, _b in cands[:n_refine]:
        say(f"penghalusan skala {g0:.3f} m/px")
        cx0, cy0 = x0 - pad, y0 - pad
        cx1, cy1 = x0 + bw * g0 + pad, y0 + bh * g0 + pad
        pb2 = _raster_rings(rm, cx0, cy0, cx1, cy1, cs2)
        pdt2 = _dt_cap(pb2, 100.0 / cs2)
        yy, xx = np.mgrid[0:pb2.shape[0], 0:pb2.shape[1]]
        for gg in np.geomspace(g0 * 0.94, g0 * 1.06, 13):
            k = _kernel_at(mask, gg, cs2)
            sm = _score_map(pb2, pdt2, k, cs2, 100.0)
            if sm is None:
                continue
            kh, kw = k.shape
            cxc = (x0 + bw * g0 / 2 - cx0) / cs2
            cyc = (y0 + bh * g0 / 2 - cy0) / cs2
            r = pad / cs2
            sm = np.where((abs(xx - cxc) <= r) & (abs(yy - cyc) <= r), sm, 1e9)
            iy, ix = np.unravel_index(np.argmin(sm), sm.shape)
            sc = float(sm[iy, ix])
            if best is None or sc < best[0]:
                best = (sc, gg, cx0 + (ix - kw / 2.0 + 0.5) * cs2, cy0 + (iy - kh / 2.0 + 0.5) * cs2, ratio)
    sc, g, X0, Y0, ratio = best
    lon_ref, lat_ref = ref
    out.update(
        ok=True,
        score_m=sc, ratio=float(ratio), gsd=float(g),
        A=g / M_LON, E=-g / M_LAT,
        C=lon_ref + (X0 - bx * g) / M_LON,
        F=lat_ref - (Y0 - by * g) / M_LAT,
        edge_scale=bool(g < gsd_min * 1.04 or g > gsd_max / 1.04),
    )
    return out


def register_sheet_auto(img_bgr, target_rings, context_rings=None, **kw) -> Dict:
    """
    Bertahap: (1) cocokkan ke poligon target dengan ekstraksi garis ketat; bila PASS selesai.
    (2) Bila belum PASS dan ada konteks (semua SLS sekelurahan): ulangi dengan batas tetangga ikut
        dihitung + penyambung garis putus-putus; ambil hasil dengan status/skor lebih baik.
    Hasil memuat kunci 'mode' ('target' atau 'kelurahan').
    """
    rank = {"PASS": 0, "REVIEW": 1, "FAIL": 2}
    r1 = register_sheet(img_bgr, target_rings, dash_join=False, **kw)
    r1["mode"] = "target"
    s1 = classify(r1)[0]
    if s1 == "PASS" or not context_rings:
        return r1
    r2 = register_sheet(img_bgr, context_rings, dash_join=True, **kw)
    r2["mode"] = "kelurahan"
    s2 = classify(r2)[0]
    if rank[s2] < rank[s1] or (rank[s2] == rank[s1] and r2.get("ok") and
                               (not r1.get("ok") or r2["score_m"] < r1["score_m"])):
        return r2
    return r1


def classify(res: Dict) -> (str, str):
    """Status dan catatan dari hasil register_sheet."""
    if not res.get("ok"):
        return "FAIL", res.get("reason", "gagal")
    s, r = res["score_m"], res["ratio"]
    notes = []
    if res.get("edge_scale"):
        notes.append("skala menempel di batas pencarian")
    if s <= 4.0 and r >= 4.0 and not notes:
        return "PASS", "; ".join(notes)
    if s <= 10.0 and r >= 2.5:
        if r < 4.0:
            notes.append("lokasi kurang unik (garis pendek/lurus)")
        if s > 4.0:
            notes.append("kecocokan garis kurang rapat")
        return "REVIEW", "; ".join(notes)
    return "FAIL", "; ".join(notes) or "kecocokan buruk atau ambigu"


# ------------------------------------------------------------------ preview
def render_preview(img_bgr: np.ndarray, res: Dict, rings_lonlat, label: str, out_path, width: int = 1800) -> None:
    h, w = img_bgr.shape[:2]
    s = width / w
    vis = cv2.resize(img_bgr, (width, int(h * s)), interpolation=cv2.INTER_AREA)
    if res.get("ok"):
        A, E, C, F = res["A"], res["E"], res["C"], res["F"]
        for r in rings_lonlat:
            u = (r[:, 0] - C) / A
            v = (r[:, 1] - F) / E
            pts = np.round(np.column_stack([u * s, v * s]) * 16).astype(np.int32)
            if pts[:, 0].max() < 0 or pts[:, 0].min() > width * 16 or pts[:, 1].max() < 0 or pts[:, 1].min() > vis.shape[0] * 16:
                continue
            cv2.polylines(vis, [pts.reshape(-1, 1, 2)], False, (0, 255, 0), 3, cv2.LINE_AA, 4)
    bx, by, bw, bh = res["box"]
    cv2.rectangle(vis, (int(bx * s), int(by * s)), (int((bx + bw) * s), int((by + bh) * s)), (255, 128, 0), 2)
    cv2.rectangle(vis, (0, 0), (width, 46), (0, 0, 0), -1)
    cv2.putText(vis, label, (10, 32), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 255), 2, cv2.LINE_AA)
    ok, buf = cv2.imencode(".png", vis)
    if ok:
        buf.tofile(str(out_path))
