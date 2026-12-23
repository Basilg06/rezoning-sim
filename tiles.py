"""Aerial photo -> site/photo: base.webp (4.2 ft per pixel, everything) and 1 ft per pixel tiles of 1024 px, in local feet.

The photo was taken with the sun at 172 degrees, 41 degrees up (measured from its shadows). Shadows the 3D model predicts are lifted here,
because the page casts its own from the same direction.  python tiles.py
"""
import json, os, math, glob, sys, time
import numpy as np, geopandas as gpd, shapely
from PIL import Image, ImageDraw, ImageFilter
from pyproj import Transformer
from scipy.ndimage import map_coordinates, gaussian_filter, zoom, maximum_filter
from concurrent.futures import ProcessPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); RL = os.path.join(HERE, "cache", "real"); OUT = os.path.join(HERE, "site", "photo")
area = gpd.read_file(os.path.join(HERE, "cache", "area.geojson")).geometry[0]; b = area.bounds; cx, cy = round((b[0] + b[2]) / 2), round((b[1] + b[3]) / 2)
R = 20037508.342787; T = Transformer.from_crs(2263, 3857, always_xy=True); AZ, COT = math.radians(172), 1.15
BW, BH, BP = 4096, 3480, 4.2; G = 3.0; HW, HH = int(BW * BP / G), int(BH * BP / G)       # height grid, 3 ft

def heights():
    im = Image.new("F", (HW, HH), 0); d = ImageDraw.Draw(im); P = lambda r: [((r[i] + BW * BP / 2) / G, (BH * BP / 2 - r[i + 1]) / G) for i in range(0, len(r), 2)]
    todo = [(z, r) for o in json.load(open(os.path.join(RL, "shapes.json"))) for z, r, *_ in o["r"]]
    far = json.load(open(os.path.join(HERE, "cache", "blds.json"))); todo += [(x[1], x[2]) for x in far]
    for z, r in sorted(todo, key=lambda q: q[0]):
        if len(r) >= 6: d.polygon(P(r), fill=float(z))
    return np.asarray(im)
def shadow(H):
    S = np.zeros(H.shape, bool); sx, sy = math.sin(AZ), -math.cos(AZ)      # toward the sun; rows grow southward
    for k in range(1, 170):
        dx, dy = round(sx * k), round(sy * k); up = k * G / COT
        if up > 420: break
        q = np.zeros_like(H); q[:HH - dy or None, max(0, -dx):HW - max(0, dx)] = H[dy:, max(0, dx):HW + min(0, dx)] if dx >= 0 else H[dy:, :dx]
        S |= q > H + up + 1.5
    return S
def sample(z, x0, y1, ft, w, h):
    """w x h picture whose top left corner is local (x0, y1), ft feet per pixel"""
    s = 2 * R / 2 ** z; P = np.array([[x0, y1], [x0 + w * ft, y1], [x0, y1 - h * ft], [x0 + w * ft, y1 - h * ft]]); mx, my = T.transform(P[:, 0] + cx, P[:, 1] + cy)
    u, v = (mx + R) / s * 256, (R - my) / s * 256; X0, X1, Y0, Y1 = int(u.min() // 256), int(u.max() // 256), int(v.min() // 256), int(v.max() // 256)
    M = np.full(((Y1 - Y0 + 1) * 256, (X1 - X0 + 1) * 256, 3), 128, np.uint8); K = np.zeros(M.shape[:2], np.uint8); have = 0
    for x in range(X0, X1 + 1):
        for y in range(Y0, Y1 + 1):
            p = os.path.join(RL, "aerial", str(z), f"{x}_{y}.jpg")
            if os.path.exists(p): M[(y - Y0) * 256:(y - Y0 + 1) * 256, (x - X0) * 256:(x - X0 + 1) * 256] = np.asarray(Image.open(p).convert("RGB")); K[(y - Y0) * 256:(y - Y0 + 1) * 256, (x - X0) * 256:(x - X0 + 1) * 256] = 255; have += 1
    if not have: return None
    A = np.c_[[0, w, 0, w], [0, 0, h, h], np.ones(4)]; cu = np.linalg.lstsq(A, u - X0 * 256, rcond=None)[0]; cv = np.linalg.lstsq(A, v - Y0 * 256, rcond=None)[0]
    t = lambda a, m: np.asarray(Image.fromarray(a).transform((w, h), Image.AFFINE, (*cu, *cv), m)).astype(np.float32); O = t(M, Image.BICUBIC)
    if z > 17 and K.min() == 0:                          # no close-up here (open water, past the edge): use the wide photo
        v = np.clip((gaussian_filter(t(K, Image.NEAREST), 6) - 200) / 55, 0, 1)[..., None]; O = O * v + sample(17, x0, y1, ft, w, h) * (1 - v)
    return O
SH = np.array([[40., 49., 66.], [18., 13., 12.]]); LT = np.array([[120., 118., 115.], [43., 40., 36.]])      # from "measure"
def relight(O, m, ft):
    """lift what the model says is shaded and the photo says is dark; then even out the overall tone"""
    L = O.mean(-1); Lb = gaussian_filter(L, 5 / ft); f = m * np.clip((95 - Lb) / 34, 0, 1); f = gaussian_filter(f, 1.5 / ft)[..., None]
    # shaded pixels are matched to the spread of sunlit ones, channel by channel (SH and LT are measured in main), then mostly neutral
    lit = (O - SH[0]) / SH[1] * LT[1] * .62 + LT[0] * .74; g = lit.mean(-1, keepdims=True) * np.array([1.02, 1.0, .98]); lit = np.clip(g + (lit - g) * .35, 14, 235)
    O = O * (1 - f) + lit * f
    return np.clip(255 * (np.clip(O, 0, 255) / 255) ** .92, 0, 255)
def mask(S, x0, y1, ft, w, h):
    yy, xx = np.mgrid[0:h, 0:w]; r = (BH * BP / 2 - (y1 - (yy + .5) * ft)) / G - .5; c = ((x0 + (xx + .5) * ft) + BW * BP / 2) / G - .5
    return map_coordinates(S, [r, c], order=1, mode="constant")
def job(t):
    i, j = t; S = np.load(os.path.join(RL, "shade.npy"), mmap_mode="r"); O = sample(19, i * 1024, (j + 1) * 1024, 1.0, 1024, 1024)
    if O is None: return None
    r0, c0 = int((BH * BP / 2 - (j + 1) * 1024) / G) - 4, int((i * 1024 + BW * BP / 2) / G) - 4; O = relight(O, mask(S, i * 1024, (j + 1) * 1024, 1.0, 1024, 1024), 1.0)
    p = os.path.join(OUT, f"{i}_{j}.webp"); Image.fromarray(O.astype(np.uint8)).save(p, quality=62, method=4); return [i, j, os.path.getsize(p)]
if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True); t0 = time.time(); H = heights(); S = maximum_filter(shadow(H), 5).astype(np.float32); S = gaussian_filter(S, 1); np.save(os.path.join(RL, "shade.npy"), S); print("shade", round(S.mean(), 3), round(time.time() - t0), "s")
    if "measure" in sys.argv:
        O = sample(17, -BW * BP / 2, BH * BP / 2, BP, BW, BH); m = mask(S, -BW * BP / 2, BH * BP / 2, BP, BW, BH); L = O.mean(-1); sh, lt = O[(m > .95) & (L < 75)], O[(m < .01) & (L > 60) & (L < 215)]
        print("SH", sh.mean(0).round(), sh.std(0).round(), "LT", lt.mean(0).round(), lt.std(0).round()); sys.exit()
    O = relight(sample(17, -BW * BP / 2, BH * BP / 2, BP, BW, BH), mask(S, -BW * BP / 2, BH * BP / 2, BP, BW, BH), BP); Image.fromarray(O.astype(np.uint8)).save(os.path.join(OUT, "base.webp"), quality=70, method=4)
    loc = shapely.affinity.translate(area.buffer(60), -cx, -cy); todo = [(i, j) for i in range(-9, 9) for j in range(-8, 8) if loc.intersects(shapely.box(i * 1024, j * 1024, (i + 1) * 1024, (j + 1) * 1024))]
    with ProcessPoolExecutor(6) as ex: L = [q for q in ex.map(job, todo) if q]
    json.dump([q[:2] for q in L], open(os.path.join(OUT, "tiles.json"), "w")); print(len(L), "tiles", round(sum(q[2] for q in L) / 1e6, 1), "MB, base", round(os.path.getsize(os.path.join(OUT, "base.webp")) / 1e6, 2), "MB", round(time.time() - t0), "s")
