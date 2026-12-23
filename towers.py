"""Turn towers that were drawn as one straight block into a base plus the real tower.

shapes.py often has only one outline and one height for a newer building, so its whole base would rise to the top.
  python towers.py OUTDIR    sheets of aerial crops, turned square to the building, with a 20 ft grid, the footprint (red), the tower (cyan) and the way shadows fall
  python towers.py           cache/real/shapes_plain.json -> shapes.json
Tower outlines: cache/real/tower_outlines.json, read off the sheets by eye, by lot number (BBL), else the map's building parts. In that file:
rectangles [u0, v0, u1, v1] or longer polygons in feet on that grid, or {"cut": [...]} for the footprint minus courtyards. Neither: the footprint shrunk evenly.
The base gets the floors that make the total match the floor area on record.
"""
import json, os, sys, math, collections, numpy as np, shapely
from PIL import Image, ImageDraw, ImageFont
import tiles
HERE = os.path.dirname(os.path.abspath(__file__)); RL = os.path.join(HERE, "cache", "real")
def frame(o):
    """origin and direction of the building's longest-side frame: local = O + u*U + v*V"""
    g = shapely.union_all([shapely.Polygon(np.reshape(r[1], (-1, 2))).buffer(0) for r in o["r"] if len(r[1]) > 5]); c = np.array(shapely.minimum_rotated_rectangle(g).exterior.coords)[:4]
    a, b = c[1] - c[0], c[2] - c[1]; d = a if np.hypot(*a) >= np.hypot(*b) else b; d = d / np.hypot(*d); d = -d if d[0] < 0 else d; n = np.array([-d[1], d[0]]); uv = c @ np.array([d, n]).T; return uv.min(0), d, n, uv.max(0) - uv.min(0), g
def oversized(S, L, hmin=100, k=1.3):
    by = collections.defaultdict(list); out = []
    for i, o in enumerate(S):
        if o["l"] >= 0 and o["r"]: by[o["l"]].append(i)
    for l, ix in by.items():
        x = L[l]; top = max(ix, key=lambda i: S[i]["h"]); h = S[top]["h"]
        if h < hmin or S[top]["s"] not in "fe" or not x["ba"] or x["f"] < 6: continue
        f = lambda i: S[i]["g"] * max(1, S[i]["h"] / (h / x["f"])); q = sum(map(f, ix)) / x["ba"]
        if q > k: out.append((round(q, 2), top))
    return sorted(out, reverse=True)
def parts_index():
    import geopandas as gpd, pyarrow.parquet as pq
    b = gpd.read_file(os.path.join(HERE, "cache", "area.geojson")).geometry[0].bounds; cx, cy = round((b[0] + b[2]) / 2), round((b[1] + b[3]) / 2)
    P = pq.read_table(os.path.join(RL, "ov_building_part.parquet")).to_pylist(); G = gpd.GeoSeries(shapely.from_wkb([p["geometry"] for p in P]), crs=4326).to_crs(2263).buffer(0).translate(-cx, -cy); return P, list(G)
polys = lambda g: [p for p in shapely.get_parts(g) if p.geom_type == "Polygon" and p.area > 60]
def tiers(o, l, others, P, G, eye):
    """[(outline, top in feet)] for the towers, base height, how it was found, floor area drawn / on record"""
    O, d, n, sz, F = frame(o); N, H = l["f"], o["h"]; fh = H / N; T = []; how = "map"
    for p, g in zip(P, G) if str(l["b"]) not in eye else ():
        if not g.intersects(F) or g.intersection(F).area < .5 * g.area or g.area < 1000: continue
        top = (p["height"] or 0) * 3.281 or (H if (p["num_floors"] or 0) > .9 * N else (p["num_floors"] or 0) * fh)
        if top > .3 * H: T.append((g.intersection(F), min(top, H) if top < .94 * H else H))
    if not T:
        e = eye.get(str(l["b"])); how = "eye" if e else "guess"
        def loc(q):
            if len(q) == 4: u0, v0, u1, v1 = [(-3 if v < 5.5 else s + 3 if v > s - 5.5 else v) for v, s in zip(q, [*sz, *sz])]; q = [u0, v0, u1, v0, u1, v1, u0, v1]      # snap to the footprint
            return shapely.Polygon([(O[0] + u) * d + (O[1] + v) * n for u, v in np.reshape(q, (-1, 2))])
        if isinstance(e, dict): t = F.difference(shapely.union_all([loc(q) for q in e["cut"]]))
        elif e: t = shapely.union_all([loc(q).buffer(.05) for q in e]).intersection(F)
        else:
            want = max(.25 * F.area, (l["ba"] - 2 * F.area) / max(N - 2, 1)); lo, hi = 0, 200
            for _ in range(24): m = (lo + hi) / 2; lo, hi = (m, hi) if F.buffer(-m, join_style=2).area > want else (lo, m)
            t = F.buffer(-lo, join_style=2)
        T = [(t, H)]
    T.sort(key=lambda t: -t[1]); out, used = [], shapely.Polygon()
    for t, top in T:                                    # no slivers of base left along the edges
        gap = F.difference(t); t = F.difference(gap.buffer(-2.5, join_style=2).buffer(2.6, join_style=2)).difference(used).buffer(-.6, join_style=2).buffer(.6, join_style=2).simplify(.5); used = used.union(t); out.append((t, top))
    rest = F.area - used.area; tall = sum(t.area * top / fh for t, top in out); b = (l["ba"] - others - tall) / max(rest, 1); lo = 2 if N >= 20 else 1; b = min(max(b, lo), .7 * min(top for _, top in out) / fh)
    return out, max(13, b * fh + (3 if b < 4 else 0)), how, (tall + rest * b + others) / l["ba"], F, used
def solid(g, z0, z1, blanks, r, w, roof=None):
    R = lambda v: round(v * 2) / 2
    for p in polys(g):
        p = shapely.geometry.polygon.orient(p, -1)
        for ring in [p.exterior, *p.interiors]:
            c = [(R(x), R(y)) for x, y in ring.coords]
            for a, b in zip(c, c[1:]):
                if a == b: continue
                m = shapely.Point((a[0] + b[0]) / 2, (a[1] + b[1]) / 2); f = 0
                for s in blanks:
                    u, v = np.subtract(b, a), np.subtract(s.coords[1], s.coords[0]); f |= int(s.distance(m) < 1.5 and abs(u @ v) > .97 * np.hypot(*u) * np.hypot(*v))
                w.append([*a, *b, round(z0, 1), round(z1, 1), f])
    for p in polys(g if roof is None else roof):
        p = shapely.geometry.polygon.orient(p, -1); r.append([round(z1, 1), *[[R(v) for xy in ring.coords[:-1] for v in xy] for ring in [p.exterior, *p.interiors]]])
def load():
    S = json.load(open(os.path.join(RL, "shapes_plain.json"))); L = json.load(open(os.path.join(HERE, "site", "data.json")))["lots"]; eye = json.load(open(os.path.join(RL, "tower_outlines.json"))); T = oversized(S, L); P, G = parts_index(); X = {}
    for q, i in T:
        o, l = S[i], L[S[i]["l"]]; fh = o["h"] / l["f"]; others = sum(x["g"] * max(1, x["h"] / fh) for j, x in enumerate(S) if x["l"] == o["l"] and j != i and x["r"]); X[i] = tiers(o, l, min(others, .6 * l["ba"]), P, G, eye)
    return S, L, T, X
def apply():
    S, L, T, X = load(); how = collections.Counter()
    for q, i in T:
        o = S[i]; tw, bh, h, ratio, F, used = X[i]; blanks = [shapely.LineString([x[:2], x[2:4]]) for x in o["w"] if x[6]]; r, w = [], []
        solid(F, 0, bh, blanks, r, w, F.difference(used.buffer(.01)))
        for t, top in tw: solid(t, bh, top, blanks, r, w)
        o.update(r=r, w=w, s="t"); how[h] += 1; print(f"{i:5} {L[o['l']]['a'][:26]:26} {L[o['l']]['f']:3}fl {q:.2f}x -> {ratio:.2f}x  base {bh:4.0f} ft, tower {'+'.join(f'{t.area:.0f}@{top:.0f}' for t, top in tw)} sq ft, {h}")
    json.dump(S, open(os.path.join(RL, "shapes.json"), "w"), separators=(",", ":")); print(len(T), dict(how))
if __name__ == "__main__":
    if len(sys.argv) < 2: apply(); sys.exit()
    S, L, T, X = load(); print(len(T), "oversized")
    f = ImageFont.truetype("arial.ttf", 15); cells = []
    for q, i in T:
        o = S[i]; O, d, n, sz, g = frame(o); pad = 30; W, H = int(sz[0] + 2 * pad), int(sz[1] + 2 * pad); k = min(2.2, 480 / W, 480 / H)
        x0, y0, x1, y1 = g.buffer(120).bounds; A = tiles.sample(19, x0, y1, .5, int((x1 - x0) * 2), int((y1 - y0) * 2)); im = Image.fromarray(np.clip(A, 0, 255).astype(np.uint8))
        px = lambda u, v: ((O[0] + u) * d + (O[1] + v) * n); o0, ou, ov = px(-pad, sz[1] + pad), d / k, -n / k      # output pixel -> local -> source pixel
        im = im.transform((int(W * k), int(H * k)), Image.AFFINE, (ou[0] * 2, ov[0] * 2, (o0[0] - x0) * 2, -ou[1] * 2, -ov[1] * 2, (y1 - o0[1]) * 2), Image.BICUBIC)
        c = Image.new("RGB", (510, 530)); c.paste(im, (28, 22)); dr = ImageDraw.Draw(c); P = lambda u, v: (28 + (u + pad) * k, 22 + (sz[1] + pad - v) * k)
        for u in range(0, int(sz[0]) + 21, 20): dr.line([P(u, 0), P(u, sz[1])], fill=(255, 255, 0) if u % 100 == 0 else (90, 90, 50), width=1); u % 40 == 0 and dr.text((P(u, 0)[0] - 8, P(0, 0)[1] + 4), str(u), fill=(255, 255, 0), font=f)
        for v in range(0, int(sz[1]) + 21, 20): dr.line([P(0, v), P(sz[0], v)], fill=(255, 255, 0) if v % 100 == 0 else (90, 90, 50), width=1); v % 40 == 0 and dr.text((0, P(0, v)[1] - 8), str(v), fill=(255, 255, 0), font=f)
        for r in o["r"]:
            uv = np.reshape(r[1], (-1, 2)) @ np.array([d, n]).T - O; dr.line([P(*p) for p in [*uv, uv[0]]], fill=(255, 60, 60), width=2)
        for t, top in X[i][0]:
            for p in polys(t):
                for ring in [p.exterior, *p.interiors]: dr.line([P(*(np.array(c) @ np.array([d, n]).T - O)) for c in ring.coords], fill=(0, 255, 255), width=2)
        s_ = np.array([-math.sin(math.radians(8)), math.cos(math.radians(8))]); s_ = np.array([s_ @ d, s_ @ n]) * 40 / k; q0 = P(*(sz - 5)); q1 = (q0[0] + s_[0] * k, q0[1] - s_[1] * k); dr.line([q0, q1], fill=(255, 0, 255), width=3); dr.ellipse([q1[0] - 5, q1[1] - 5, q1[0] + 5, q1[1] + 5], fill=(255, 0, 255))
        x = L[o["l"]]; dr.text((2, 2), f"{i} {x['a']} {x['f']}fl {o['h']:.0f}ft {q}x '{str(x['y'])[2:]} avg {x['ba'] / x['f']:.0f}", fill=(255, 255, 255), font=f); cells.append(c)
    for s in range(0, len(cells), 9):
        im = Image.new("RGB", (1530, 1590))
        for j, c in enumerate(cells[s:s + 9]): im.paste(c, (j % 3 * 510, j // 3 * 530))
        im.save(os.path.join(sys.argv[1], f"tw{s // 9}.jpg"), quality=88)
