"""Aerial photo -> site/p/LEVEL/X_Y.webp, 1024 px squares at 1, 4 and 16 ft per pixel, and p/all.webp at 40 ft per pixel. Shadows the shapes predict are lifted, as in ../tiles.py, since the page casts its own.   python photo.py [level ...] [lic: only squares touching Long Island City]"""
import os, sys, json, math, time, pickle, shutil
import numpy as np, shapely
from PIL import Image, ImageDraw
from pyproj import Transformer
from scipy.ndimage import gaussian_filter, maximum_filter, distance_transform_edt, zoom
from concurrent.futures import ProcessPoolExecutor
from base import *
R = 20037508.342787; T = Transformer.from_crs(2263, 3857, always_xy=True); FT = [1, 4, 16]; Z = [19, 17, 16]; G = [3, 6, 16]; OUT = os.path.join(SITE, "p"); AZ, COT = math.radians(172), 1.15
SH = np.array([[40., 49., 66.], [18., 13., 12.]]); LT = np.array([[120., 118., 115.], [43., 40., 36.]])
def sample(z, x0, y1, ft, w, h):
    """w x h picture and how much of it is real photo; top left corner at local (x0, y1)"""
    s = 2 * R / 2 ** z; P = np.array([[x0, y1], [x0 + w * ft, y1], [x0, y1 - h * ft], [x0 + w * ft, y1 - h * ft]], float); mx, my = T.transform(P[:, 0] + ORIGIN[0], P[:, 1] + ORIGIN[1]); u, v = (mx + R) / s * 256, (R - my) / s * 256
    X0, X1, Y0, Y1 = int(u.min() // 256), int(u.max() // 256), int(v.min() // 256), int(v.max() // 256); M = np.zeros(((Y1 - Y0 + 1) * 256, (X1 - X0 + 1) * 256, 3), np.uint8); K = np.zeros(M.shape[:2], np.uint8)
    for x in range(X0, X1 + 1):
        for y in range(Y0, Y1 + 1):
            p = os.path.join(C, "aerial", str(z), f"{x}_{y}.jpg")
            if os.path.exists(p): a = np.asarray(Image.open(p).convert("RGB")); q = (slice((y - Y0) * 256, (y - Y0 + 1) * 256), slice((x - X0) * 256, (x - X0 + 1) * 256)); M[q] = a; K[q] = 255 * (a.min(-1) < 252) if z == 16 else 255 * (np.ptp(a) > 0)          # past the city line the photo is plain white
    if not K.any(): return None, None
    A = np.c_[[0, w, 0, w], [0, 0, h, h], np.ones(4)]; cu = np.linalg.lstsq(A, u - X0 * 256, rcond=None)[0]; cv = np.linalg.lstsq(A, v - Y0 * 256, rcond=None)[0]; k = max(1, round(np.hypot(cu[0], cv[0])))
    if k > 1: M = np.asarray(Image.fromarray(M).reduce(k)); K = np.asarray(Image.fromarray(K).reduce(k)); cu, cv = cu / k, cv / k
    t = lambda a, m: np.asarray(Image.fromarray(a).transform((w, h), Image.AFFINE, (*cu, *cv), m)).astype(np.float32); return t(M, Image.BICUBIC if k == 1 else Image.BILINEAR), t(K, Image.NEAREST)
def shade(rings, x0, y1, side, g):
    """share of each cell the shapes say is in shadow, on a g-foot grid"""
    n = round(side / g); s = min(1000, 420 if g < 5 and not rings else 1000); m = int(s * COT / g) + 2; H = Image.new("F", (n + 2 * (m // 6), n + m), 0); d = ImageDraw.Draw(H); e = m // 6
    for z, r in sorted(rings, key=lambda q: q[0]): d.polygon([((a - x0) / g + e, (y1 - b) / g) for a, b in r], fill=float(z))
    H = np.asarray(H); S = np.zeros((n, n), bool); sx, sy = math.sin(AZ), -math.cos(AZ); top = H.max()
    for k in range(1, m - 1):
        up = k * g / COT
        if up > top: break
        dx, dy = round(sx * k), round(sy * k); S |= H[dy:dy + n, e + dx:e + dx + n] > H[:n, e:e + n] + up + 1.5
    return gaussian_filter(maximum_filter(S, 5 if g < 5 else 3).astype(np.float32), 1)
def relight(O, m, ft):
    L = O.mean(-1); Lb = gaussian_filter(L, max(.4, 5 / ft)); f = m * np.clip((95 - Lb) / 34, 0, 1); f = gaussian_filter(f, 1.5 / ft)[..., None]; mu = gaussian_filter(L * m, 45 / ft) / (gaussian_filter(m, 45 / ft) + 1e-3); k = np.clip(mu / 51, .3, 1.1)[..., None]      # canyons in Midtown are far darker than the average shadow
    lit = (O - SH[0] * k) / (SH[1] * np.maximum(k, .5)) * LT[1] * .62 + LT[0] * .74; g = lit.mean(-1, keepdims=True) * np.array([1.02, 1.0, .98])
    lit = np.clip(g + (lit - g) * .35, 14, 235); O = O * (1 - f) + lit * f; return np.clip(255 * (np.clip(O, 0, 255) / 255) ** .92, 0, 255)
def job(t):
    lv, i, j, rings = t; ft = FT[lv]; side = 1024 * ft; x0, y1 = i * side, (j + 1) * side; O, K = sample(Z[lv], x0, y1, ft, 1024, 1024)
    if lv == 0 and O is not None and K.min() < 255: B, _ = sample(17, x0, y1, ft, 1024, 1024); v = np.clip((gaussian_filter(K, 6) - 200) / 55, 0, 1)[..., None]; O = O * v + B * (1 - v)
    if O is None: return None
    if lv == 2: os.makedirs(os.path.join(C, 'mask'), exist_ok=True); K = 255. * (gaussian_filter(K, 2) > 170); Image.fromarray(K.astype(np.uint8)).resize((410, 410), Image.BILINEAR).save(os.path.join(C, 'mask', f'{i}_{j}.png'))
    if K.min() < 128 and lv: q = distance_transform_edt(K < 128, return_distances=False, return_indices=True); F = O[q[0], q[1]]; b = np.stack([gaussian_filter(F[..., c], 40) for c in range(3)], -1); k = gaussian_filter((K > 127).astype(np.float32), 3)[..., None]; O = O * k + (b * .6 + np.array([150., 158, 160]) * .4) * (1 - k)
    m = np.asarray(Image.fromarray(shade(rings, x0, y1, side, G[lv])).resize((1024, 1024), Image.BILINEAR)) if rings else np.zeros((1024, 1024), np.float32); O = relight(O, m, ft); p = os.path.join(OUT, str(lv), f"{i}_{j}.webp"); Image.fromarray(O.astype(np.uint8)).save(p, quality=62, method=4); return [lv, i, j, os.path.getsize(p)]
if __name__ == "__main__":
    t0 = time.time(); near = shapely.affinity.translate(lic(), -ORIGIN[0], -ORIGIN[1]).buffer(400); want = [int(a) for a in sys.argv[1:] if a != "lic"] or [0, 1, 2]; only = "lic" in sys.argv; A = shapely.affinity.translate(area(), -ORIGIN[0], -ORIGIN[1]); r = [(z, shapely.get_coordinates(shapely.get_exterior_ring(shapely.from_wkb(q)))) for o in pickle.load(open(os.path.join(C, "shapes.pkl"), "rb")) + pickle.load(open(os.path.join(C, "lic.pkl"), "rb"))[1] for z, q in o["r"]]; tree = shapely.STRtree([shapely.box(*c.min(0), *c.max(0)) for _, c in r]); print(len(r), "roofs", round(time.time() - t0), "s", flush=True)
    for lv in want:
        d = os.path.join(OUT, str(lv)); only or shutil.rmtree(d, ignore_errors=True); os.makedirs(d, exist_ok=True); side = 1024 * FT[lv]; g = A.buffer([60, 4000, 0][lv]) if lv < 2 else A.envelope.buffer(13000, join_style=2); b = g.bounds; shapely.prepare(g); todo = []
        for i in range(int(b[0] // side), int(b[2] // side) + 1):
            for j in range(int(b[1] // side), int(b[3] // side) + 1):
                q = shapely.box(i * side, j * side, (i + 1) * side, (j + 1) * side)
                if g.intersects(q) and (not only or q.intersects(near)): n = tree.query(shapely.box(i * side - 200, j * side - 1160, (i + 1) * side + 200, (j + 1) * side)); todo.append((lv, i, j, [r[k] for k in n if lv < 2 or r[k][0] > 60]))
        with ProcessPoolExecutor([12, 12, 6][lv]) as ex: L = [q for q in ex.map(job, sorted(todo, key=lambda t: -len(t[3]))) if q]
        json.dump(sorted([int(v) for v in f[:-5].split("_")] for f in os.listdir(d)), open(os.path.join(OUT, f"{lv}.json"), "w"), separators=(",", ":")); print("level", lv, len(L), "of", len(todo), "squares", round(sum(q[3] for q in L) / 1e6, 1), "MB", round(time.time() - t0), "s", flush=True)
    if 2 in want:      # the whole picture, from the 16 ft squares
        q = json.load(open(os.path.join(OUT, "2.json"))); xs, ys = [a for a, _ in q], [b for _, b in q]; x0, y1, nx, ny = min(xs), max(ys), max(xs) - min(xs) + 1, max(ys) - min(ys) + 1; im = Image.new("RGB", (nx * 1024, ny * 1024), (150, 158, 160))
        for a, b in q: im.paste(Image.open(os.path.join(OUT, "2", f"{a}_{b}.webp")), ((a - x0) * 1024, (y1 - b) * 1024))
        im = im.resize((nx * 410, ny * 410), Image.LANCZOS); K = Image.new("L", im.size, 0)
        for a, b in q: K.paste(Image.open(os.path.join(C, "mask", f"{a}_{b}.png")), ((a - x0) * 410, (y1 - b) * 410))
        k = np.pad(np.asarray(K) > 128, 1); im.putalpha(Image.fromarray((255 * np.clip(distance_transform_edt(k)[1:-1, 1:-1] / 60, 0, 1)).astype(np.uint8))); im.save(os.path.join(OUT, "all.webp"), quality=74, method=4); json.dump([x0 * 16384, -(y1 + 1) * 16384, nx * 16384, ny * 16384], open(os.path.join(OUT, "all.json"), "w")); print("whole", im.size, os.path.getsize(os.path.join(OUT, "all.webp")) // 1000, "KB")
