"""Pack shapes + colors into site/city.json for the page.

b: one row per building near the study area [lot, height, floor height x10, style, "rrggbb", flags, walls, [roof rows]] ; flags 1 = shops at street level
w: base64 Int16, six numbers per wall in half feet (x0, y0, x1, y1, z0, z1); z0 carries +20000 when the wall has no windows
r: roofs as [height in half feet, ring, hole...] in half feet ; far: simple blocks outside the study area [height, "rrggbb", ring, hole...] in feet
python pack.py"""
import json, os, base64, collections
import numpy as np, geopandas as gpd, shapely
HERE = os.path.dirname(os.path.abspath(__file__)); RL = os.path.join(HERE, "cache", "real"); D = json.load(open(os.path.join(HERE, "cache", "blds.json")))
S = json.load(open(os.path.join(RL, "shapes.json"))); C = json.load(open(os.path.join(RL, "colors.json"))); L = json.load(open(os.path.join(HERE, "site", "data.json")))["lots"]
area = gpd.read_file(os.path.join(HERE, "cache", "area.geojson")).geometry[0]; b = area.bounds; cx, cy = round((b[0] + b[2]) / 2), round((b[1] + b[3]) / 2); near = shapely.affinity.translate(area.buffer(300), -cx, -cy); shapely.prepare(near)
W, B = [], []; h2 = lambda v: int(round(v * 2))
for o, c in zip(S, C):
    if not o["r"]: continue          # replaced by a newer building
    q = L[o["l"]] if o["l"] >= 0 else None; fl = q["f"] if q else 0; tops = sorted(((r[0], shapely.Polygon(np.reshape(r[1], (-1, 2))).area if len(r[1]) > 5 else 0) for r in o["r"]), key=lambda t: -t[1]); main = tops[0][0]
    fh = o["h"] / fl if fl and 8 <= o["h"] / fl <= 22 else (10 if c[3] in (0, 1, 2, 5, 6, 7) else 14); fh = min(max(fh, 8.8), 20)
    if main < fh * 1.4 and o["h"] < 60: fh = max(9, main)
    n = 0
    for x0, y0, x1, y1, z0, z1, blank in o["w"]:
        if blank and o["h"] > 100 and c[3] >= 5 or o["h"] > 150 and z1 > 90: blank = 0      # towers have windows on every side
        blank = blank or (z1 - z0 < 16 and z0 > 18) or z1 - z0 < 5; W.append((h2(x0), h2(y0), h2(x1), h2(y1), h2(z0) + (20000 if blank else 0), h2(z1))); n += 1
    shop = 1 if q and q["lu"] in ("04", "05") and o["h"] > 14 else 0
    B.append([o["l"], round(o["h"]), round(fh * 10), c[3], "%02x%02x%02x" % tuple(int(v) for v in c[:3]), shop, n, [[h2(r[0]), *[[h2(v) for v in k] for k in r[1:]]] for r in o["r"] if len(r[1]) > 5]])
far = [[x[1], "", *x[2:]] for x in D if not near.contains(shapely.Point(np.reshape(x[2], (-1, 2)).mean(0)))]; rng = np.random.default_rng(4); pal = ["b7a48c", "9a6f57", "a88d72", "8d7d6d", "c1b7a6", "7f6352", "a9a59c"]
for x in far: x[1] = pal[rng.integers(len(pal))] if x[0] < 220 else ["8fa0a8", "b3ab9e", "9b8a7a"][rng.integers(3)]
out = dict(b=B, w=base64.b64encode(np.array(W, "<i2").tobytes()).decode(), far=far)
with open(os.path.join(HERE, "site", "city.json"), "w", encoding="utf-8", newline="") as f: json.dump(out, f, separators=(",", ":"))
print(len(B), "near", len(W), "walls", len(far), "far", round(os.path.getsize(os.path.join(HERE, "site", "city.json")) / 1e6, 2), "MB", collections.Counter(x[3] for x in B))
