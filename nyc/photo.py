"""Aerial photo -> site/p/LEVEL/X_Y.webp, 1024 px squares at 1, 4 and 16 ft per pixel, and p/all.webp, the whole city in one picture. Manhattan and Long Island City use the photo at 0.74 ft per pixel, everywhere else at 1.5, which is a quarter of the download. Shadows the shapes predict are lifted, as in ../tiles.py, since the page casts its own.   python photo.py [level ...] [whole: only the one big picture] [all: also make the sharpest squares again that are already there]"""
import os, sys, json, math, time
import numpy as np, shapely
from PIL import Image, ImageDraw
from pyproj import Transformer
from scipy.ndimage import gaussian_filter, maximum_filter, distance_transform_edt, zoom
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
def roofs(x0, y0, x1, y1, low):
    """roof outlines whose shadows can reach a square: they fall north, so look further south"""
    a, b = cell(x0 - 200, y0 - 1160), cell(x1 + 200, y1); m = 2 if low < 40 else 1; out = []
    for X in range(a[0] - m, b[0] + m + 1):
        for Y in range(a[1] - m, b[1] + m + 1):
            for k in [*CODES, "LQ"]:
                for z, r in get_("r", (X, Y), k):
                    if z > low and r[:, 0].max() > x0 - 200 and r[:, 0].min() < x1 + 200 and r[:, 1].max() > y0 - 1160 and r[:, 1].min() < y1: out.append((z, r))
    return out
def job(t):
    lv, i, j, sharp = t; ft = FT[lv]; side = 1024 * ft; x0, y1 = i * side, (j + 1) * side; O = K = None
    for z in ([19, 18, 17] if sharp else [18, 17]) if lv == 0 else [Z[lv]]:      # gaps in the sharper photo are filled from the next
        if O is not None and K.min() >= 255: break
        B, Q = sample(z, x0, y1, ft, 1024, 1024)
        if B is None: continue
        if O is None: O, K = B, Q; continue
        v = np.clip((gaussian_filter(K, 6) - 200) / 55, 0, 1)[..., None]; O = O * v + B * (1 - v); K = np.maximum(K, Q)
    if O is None or lv < 2 and (K > 127).mean() < .01: return None
    if lv == 2: os.makedirs(os.path.join(C, 'mask'), exist_ok=True); K = 255. * (gaussian_filter(K, 2) > 170); Image.fromarray(K.astype(np.uint8)).resize((410, 410), Image.BILINEAR).save(os.path.join(C, 'mask', f'{i}_{j}.png'))
    if K.min() < 128 and lv: q = distance_transform_edt(K < 128, return_distances=False, return_indices=True); F = O[q[0], q[1]]; b = np.stack([gaussian_filter(F[..., c], 40) for c in range(3)], -1); k = gaussian_filter((K > 127).astype(np.float32), 3)[..., None]; O = O * k + (b * .6 + np.array([150., 158, 160]) * .4) * (1 - k)
    rings = roofs(x0, y1 - side, x0 + side, y1, [4, 15, 60][lv]); m = np.asarray(Image.fromarray(shade(rings, x0, y1, side, G[lv])).resize((1024, 1024), Image.BILINEAR)) if rings else np.zeros((1024, 1024), np.float32); O = relight(O, m, ft); p = os.path.join(OUT, str(lv), f"{i}_{j}.webp"); Image.fromarray(O.astype(np.uint8)).save(p, quality=62 if sharp or lv else 58, method=4); return [lv, i, j, os.path.getsize(p)]
if __name__ == "__main__":
    t0 = time.time(); mv = lambda g: shapely.affinity.translate(g, -ORIGIN[0], -ORIGIN[1]); want = [int(a) for a in sys.argv[1:] if a.isdigit()] or ([] if "whole" in sys.argv else [0, 1, 2]); hi = mv(shapely.union_all([area("MN"), lic()])); A = mv(city()); shapely.prepare(hi)
    for lv in want:
        d = os.path.join(OUT, str(lv)); os.makedirs(d, exist_ok=True); side = 1024 * FT[lv]; g = A.buffer([60, 4000, 0][lv]) if lv < 2 else A.envelope.buffer(13000, join_style=2); b = g.bounds; shapely.prepare(g); todo, keep = [], set()
        for i in range(int(b[0] // side), int(b[2] // side) + 1):
            for j in range(int(b[1] // side), int(b[3] // side) + 1):
                q = shapely.box(i * side, j * side, (i + 1) * side, (j + 1) * side)
                if not g.intersects(q): continue
                f = f"{i}_{j}.webp"
                if lv == 0 and "all" not in sys.argv and hi.contains(q) and os.path.exists(os.path.join(d, f)): keep.add(f); continue
                todo.append((lv, i, j, bool(lv == 0 and hi.intersects(q))))
        for f in set(os.listdir(d)) - keep: os.remove(os.path.join(d, f))
        L = [q for q in spread(job, todo, [9, 6, 4][lv]) if q]
        json.dump(sorted([int(v) for v in f[:-5].split("_")] for f in os.listdir(d)), open(os.path.join(OUT, f"{lv}.json"), "w"), separators=(",", ":")); print("level", lv, len(L), "of", len(todo), "squares", len(keep), "kept", round(sum(os.path.getsize(os.path.join(d, f)) for f in os.listdir(d)) / 1e6, 1), "MB", round(time.time() - t0), "s", flush=True)
    if 2 in want or "whole" in sys.argv:      # the whole picture, from the 16 ft squares; kept under 4,096 px, the most some phones can show
        q = json.load(open(os.path.join(OUT, "2.json"))); xs, ys = [a for a, _ in q], [b for _, b in q]; x0, y1, nx, ny = min(xs), max(ys), max(xs) - min(xs) + 1, max(ys) - min(ys) + 1; e = min(410, 4096 // max(nx, ny)); im = Image.new("RGB", (nx * e, ny * e), (150, 158, 160)); K = Image.new("L", im.size, 0)
        for a, b in q: at = ((a - x0) * e, (y1 - b) * e); im.paste(Image.open(os.path.join(OUT, "2", f"{a}_{b}.webp")).resize((e, e), Image.LANCZOS), at); K.paste(Image.open(os.path.join(C, "mask", f"{a}_{b}.png")).resize((e, e), Image.BILINEAR), at)
        k = np.pad(np.asarray(K) > 128, 1); edge = np.clip(distance_transform_edt(k)[1:-1, 1:-1] / 45, 0, 1)
        # fade along a smooth line around the city and the water between its boroughs, not along the photo's square tiles
        ft, n = 16384 / e, 4; D = ImageDraw.Draw(M := Image.new("L", (im.width // n, im.height // n), 0)); near = A.buffer(9000).buffer(-9000 + 250)
        for g in shapely.get_parts(near): D.polygon([((x / 16384 - x0) * e / n, (y1 + 1 - y / 16384) * e / n) for x, y in shapely.get_coordinates(g.exterior)], fill=255)
        out = Image.fromarray(gaussian_filter(np.clip(1 - distance_transform_edt(np.asarray(M) < 128) * ft * n / 1500, 0, 1), 3).astype(np.float32)).resize(im.size, Image.BICUBIC); im.putalpha(Image.fromarray((255 * np.clip(np.minimum(edge, np.asarray(out)), 0, 1)).astype(np.uint8))); im.save(os.path.join(OUT, "all.webp"), quality=78, method=4); json.dump([x0 * 16384, -(y1 + 1) * 16384, nx * 16384, ny * 16384], open(os.path.join(OUT, "all.json"), "w")); print("whole", im.size, os.path.getsize(os.path.join(OUT, "all.webp")) // 1000, "KB")
