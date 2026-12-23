"""Line street photos up with the 3D model by matching skylines, so each pixel can be traced to a wall.

For every photo: where does sky stop in each column, and where does the model say it should stop? Search heading, tilt, position and lens angle for the best match.
python pose.py PART OF -> cache/real/pose_PART.json    (python pose.py fov prints the lens angle that fits each camera best)
"""
import json, os, sys, math, time, collections
import numpy as np, geopandas as gpd
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__)); RL = os.path.join(HERE, "cache", "real"); CAM = 5.0
area = gpd.read_file(os.path.join(HERE, "cache", "area.geojson")).geometry[0]; b = area.bounds; cx, cy = round((b[0] + b[2]) / 2), round((b[1] + b[3]) / 2)

def load_walls():
    S = json.load(open(os.path.join(RL, "shapes.json"))); W = [(*w[:6], i, j) for i, o in enumerate(S) for j, w in enumerate(o["w"])]
    near = {tuple(np.round(np.mean(np.reshape(o["r"][0][1], (-1, 2)), 0) / 40)) for o in S}; far = []
    for x in json.load(open(os.path.join(HERE, "cache", "blds.json"))):      # buildings outside the study area still make skyline
        p = np.reshape(x[2], (-1, 2)); m = np.round(p.mean(0) / 40)
        if any((m[0] + dx, m[1] + dy) in near for dx in (-1, 0, 1) for dy in (-1, 0, 1)): continue
        far += [(*a, *c, 0, x[1], -1, -1) for a, c in zip(p, np.roll(p, -1, 0))]
    return S, np.array(W + far, float)

def photo_list():
    K = json.load(open(os.path.join(RL, "kv_use.json"))); from pyproj import Transformer
    T = Transformer.from_crs(4326, 2263, always_xy=True); out = []
    for k in K:
        if not os.path.exists(os.path.join(RL, "street", k["id"] + ".jpg")): continue
        x, y = T.transform(float(k["matchLng"] or k["lng"]), float(k["matchLat"] or k["lat"])); out.append(dict(id=k["id"], x=x - cx, y=y - cy, h=float(k["heading"]), s=k["sequenceId"], cam=k["width"] + "x" + k["height"], t=k["shotDate"]))
    return sorted(out, key=lambda q: (q["s"], q["id"]))

def skyline(im):
    """row (0 top .. 1 bottom) where the sky ends in each of 128 columns, NaN where the top of the picture isn't sky"""
    a = np.asarray(im.resize((128, 96), Image.BILINEAR).convert("RGB")).astype(np.float32); L = a.mean(-1); top = L[:60]
    ref = np.percentile(top, 92); blue = a[..., 2] - a[..., 0]; sky = ((L > .72 * ref) & (blue > -12)) | ((blue > 28) & (L > .42 * ref) & (a[..., 2] > 90))
    gy = np.abs(np.diff(L, axis=0, prepend=L[:1])); r = np.full(128, np.nan)
    for c in range(128):
        k = 0
        while k < 96 and sky[k, c] and gy[k, c] < 34: k += 1
        if k > 2: r[c] = k / 96
    from scipy.ndimage import grey_closing
    f = np.where(np.isnan(r), 0, r); f = grey_closing(f, 9); r = np.where(np.isnan(r), np.nan, f)      # forget light poles and signs
    return r, float(L.mean()), float((~np.isnan(r)).mean())

def horizon(W, x, y, az):
    """tallest elevation (as a tangent) along each azimuth from (x, y)"""
    dx, dy = np.sin(az)[:, None], np.cos(az)[:, None]; ax, ay, ex, ey = W[:, 0] - x, W[:, 1] - y, W[:, 2] - W[:, 0], W[:, 3] - W[:, 1]
    den = dx * ey - dy * ex; den = np.where(np.abs(den) < 1e-6, 1e-6, den); t = (ax * ey - ay * ex) / den; u = (ax * dy - ay * dx) / den
    e = np.where((t > 3) & (u >= -.002) & (u <= 1.002), (W[:, 5] - CAM) / np.maximum(t, 1), 0); return e.max(1)

def fit(W, p, r, fovs, asp=.5625):
    d = np.hypot((W[:, 0] + W[:, 2]) / 2 - p["x"], (W[:, 1] + W[:, 3]) / 2 - p["y"]); w = W[(d < 900) | ((W[:, 5] > 120) & (d < 3500))]
    h = math.radians(p["h"]); AZ = np.radians(np.arange(-75, 75.1, .75)); ok = ~np.isnan(r); xs = (np.arange(128)[ok] + .5) / 128 - .5; rr = r[ok]; best = (9,)
    if ok.sum() < 40 or len(w) < 30: return None
    rel = np.degrees(np.arctan2((w[:, 0] + w[:, 2]) / 2 - p["x"], (w[:, 1] + w[:, 3]) / 2 - p["y"])) - p["h"]; w = w[(np.abs((rel + 180) % 360 - 180) < 85) | (np.hypot(w[:, 0] - p["x"], w[:, 1] - p["y"]) < 150)].astype(np.float32)
    if len(w) < 10: return None
    fx, fy = math.sin(h), math.cos(h)
    def tryat(a, s, heads, fov, best):
        X, Y = p["x"] + fx * a + fy * s, p["y"] + fy * a - fx * s; H = horizon(w, X, Y, h + AZ)
        for fv in fov:
            f = .5 / math.tan(math.radians(fv) / 2); off = np.arctan(xs / f)
            for dh in heads:
                el = np.interp(off + math.radians(dh), AZ, H); row = -f * el / np.cos(off) / asp      # up from the horizon, in picture heights
                q = rr - row; m = np.median(q); 
                if not .3 < m < .72: continue
                e = np.minimum(np.abs(q - m), .12); lo = e.mean() / .12 + .0025 * abs(dh) + .0012 * (abs(a) + abs(s))
                if lo < best[0]: best = (lo, a, s, dh, fv, m, float((e < .035).mean()), float(np.std(row)))
        return best
    for a in (-30, 0, 30):
        for s in (-14, 0, 14): best = tryat(a, s, np.arange(-20, 20.1, 2), fovs, best)
    if best[0] > 2: return None
    for a in (-10, 0, 10):
        for s in (-7, 0, 7): best = tryat(best[1] + a, best[2] + s, best[3] + np.arange(-2, 2.1, .5), [best[4]], best)
    return best

if __name__ == "__main__":
    S, W = load_walls(); P = photo_list(); t0 = time.time()
    def prep(p):
        im = Image.open(os.path.join(RL, "street", p["id"] + ".jpg")); im.draft("RGB", (320, 180)); return skyline(im), im.size[1] / im.size[0]
    if sys.argv[1] == "fov":
        by = collections.defaultdict(list)
        for p in P: by[p["cam"]].append(p)
        for c, q in by.items():
            if len(sys.argv) > 2 and c != sys.argv[2]: continue
            q = q[int(sys.argv[3])::int(sys.argv[4])] if len(sys.argv) > 4 else q
            tot = collections.defaultdict(list)
            for p in q[:: max(1, len(q) // 40)][:40]:
                (r, L, cov), asp = prep(p)
                if cov < .5 or L < 60: continue
                for fv in (45, 50, 55, 60, 65, 70, 75, 80, 90):
                    b_ = fit(W, p, r, [fv], asp); 
                    if b_ and b_[7] > .04: tot[fv].append(b_[0])
            print(c, len(q), "best third" , {k: (round(float(np.mean(np.sort(v)[:len(v) // 3 + 1])), 3), len(v)) for k, v in tot.items() if len(v) > 3}, round(time.time() - t0), "s", flush=True)
        sys.exit()
    part, of = int(sys.argv[1]), int(sys.argv[2]); FOV = json.load(open(os.path.join(RL, "fov.json"))); out = []
    for p in P[part::of]:
        try: (r, L, cov), asp = prep(p)
        except Exception: continue
        if cov < .4 or L < 55 or p["cam"] not in FOV: continue
        q = fit(W, p, r, FOV[p["cam"]], asp)
        if q: out.append({**p, "loss": round(q[0], 3), "a": q[1], "sd": q[2], "dh": q[3], "fov": q[4], "hor": round(q[5], 4), "hit": round(q[6], 3), "var": round(q[7], 3), "asp": asp, "cov": round(cov, 2)})
    json.dump(out, open(os.path.join(RL, f"pose_{part}.json"), "w")); print(part, len(out), round(time.time() - t0), "s")
