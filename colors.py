"""Decide each building's wall color and facade style from everything collected -> cache/real/colors.json, one row per building in shapes.json:
[r,g,b, style, source]   source: h read by eye from photos, o OpenStreetMap, t 1980s tax photo, s street photo, n copied from like buildings nearby, m filed material
Checks itself against the materials filed with the city.   python colors.py"""
import json, os, glob, collections, math
import numpy as np, pyarrow.parquet as pq, shapely, geopandas as gpd
from tax_read import lab
HERE = os.path.dirname(os.path.abspath(__file__)); RL = os.path.join(HERE, "cache", "real"); J = lambda f: json.load(open(os.path.join(RL, f), encoding="utf-8"))
S = J("shapes.json"); L = json.load(open(os.path.join(HERE, "site", "data.json")))["lots"]; tax = J("tax_colors.json"); hand = J("hand.json") if os.path.exists(os.path.join(RL, "hand.json")) else {}
def rgb(q):
    q = np.asarray(q, float); fy = (q[..., 0] + 16) / 116; f = np.stack([fy + q[..., 1] / 500, fy, fy - q[..., 2] / 200], -1); X = np.where(f > .2069, f ** 3, (f - 16 / 116) / 7.787) * [.9505, 1, 1.089]
    c = X @ np.array([[3.2406, -.9689, .0557], [-1.5372, 1.8758, -.2040], [-.4986, .0415, 1.0570]]); return np.clip(np.where(c > .0031308, 1.055 * np.clip(c, 0, None) ** (1 / 2.4) - .055, 12.92 * c) * 255, 0, 255)
lot = [L[o["l"]] if o["l"] >= 0 else None for o in S]; bbl = [str(q["b"]) if q else "" for q in lot]; yr = [max(o["y"], q["y"] if q else 0) for o, q in zip(S, lot)]

street = collections.defaultdict(list)
for f in glob.glob(os.path.join(RL, "street_[0-9]*.json")):
    for r in json.load(open(f)): street[r[0]].append(r)
# fall drives leave a blue cast in shade, so keep only readings that aren't sky or glare
SV = {}
for i, rs in street.items():
    q = [(lab(r[3:6]), (1 if r[2] < .5 else .35) * min(1, r[8] / 4000) * r[6]) for r in rs if r[7] < .75]; q = [a for a in q if a[0][0] > 16 and a[0][2] > -14]
    if q: w = np.array([a[1] for a in q]) + 1e-3; v = np.array([a[0] for a in q]); SV[i] = (np.array([np.sort(v[:, k])[np.searchsorted(np.cumsum(w[np.argsort(v[:, k])]) / w.sum(), .5).clip(0, len(q) - 1)] for k in range(3)]), float(w.sum()), len(q))
TV = {b: (lab(r[:3]), r[4]) for b, r in tax.items()}
# the lot's main building is the one in the tax photo; it must have been there
big = {}
for i, o in enumerate(S):
    if o["l"] >= 0 and (o["l"] not in big or o["g"] * o["h"] > S[big[o["l"]]]["g"] * S[big[o["l"]]]["h"]): big[o["l"]] = i
pair = [(TV[bbl[i]][0], SV[i][0], SV[i][1]) for i in SV if bbl[i] in TV and yr[i] < 1985 and SV[i][1] > .25]
A = np.array([p[0] for p in pair]); B = np.array([p[1] for p in pair]); print("buildings read both ways", len(pair)); print("tax median", np.median(A, 0).round(1), "street median", np.median(B, 0).round(1), "corr L a b", [round(float(np.corrcoef(A[:, k], B[:, k])[0, 1]), 2) for k in range(3)])
json.dump(dict(n=len(pair)), open(os.path.join(RL, "pairs.json"), "w"))
F = collections.defaultdict(list)
for x in J("lpc.json"): F[x["bbl"]].append(("lpc", (x.get("mat_prim") or "").lower()))
for x in J("fisp.json"):
    m = (x.get("exterior_wall_material_s_") or "").lower()
    if m: F[f"4{int(x['block']):05d}{int(x['lot']):04d}" if str(x["block"]).isdigit() and str(x["lot"]).isdigit() else ""].append(("fisp", m))
print(collections.Counter(m for b in set(bbl) for k, m in F.get(b, [])).most_common(25))
for name, V in (("tax", {b: v[0] for b, v in TV.items()}), ("street", {bbl[i]: v[0] for i, v in SV.items()})):
    g = collections.defaultdict(list)
    for b, v in V.items():
        for k, m in F.get(b, [])[:1]: g[m.split(",")[0][:22]].append(v)
    print(name, {m: (len(v), np.median(v, 0).round(0).tolist()) for m, v in g.items() if len(v) > 2})

# ---- final answer, best source first
fix_tax = lambda q: np.array([12 + .9 * q[0], max(-12, 1 + 2.7 * (q[1] + 2)), .85 * q[2]])          # old video captures lose red: calibrated so filed brick, tan brick and limestone land where those materials sit
fix_st = lambda q: np.array([min(80, q[0] + 9), 1 + 1.7 * q[1], 1.5 + 1.25 * q[2]])                 # dashcam haze and shade
OSM = {}
for f, w in (("ov_building.parquet", 1), ("ov_building_part.parquet", 2)):
    for x in pq.read_table(os.path.join(RL, f), columns=["geometry", "facade_color", "facade_material", "height"]).to_pylist():
        if x["facade_color"] or x["facade_material"]: OSM.setdefault(w, []).append(x)
G = [shapely.union_all([shapely.Polygon(np.reshape(r[1], (-1, 2))).buffer(0) for r in o["r"] if len(r[1]) > 5]) if o["r"] else shapely.Point(1e6, 1e6).buffer(1) for o in S]
from pyproj import Transformer
ar = gpd.read_file(os.path.join(HERE, "cache", "area.geojson")).geometry[0].bounds; cx, cy = round((ar[0] + ar[2]) / 2), round((ar[1] + ar[3]) / 2); T = Transformer.from_crs(4326, 2263, always_xy=True)
tree = shapely.STRtree(G); osm = {}
for w in OSM:
    for x in OSM[w]:
        g = shapely.transform(shapely.from_wkb(x["geometry"]), lambda a: np.c_[T.transform(a[:, 0], a[:, 1])] - [cx, cy]).buffer(0)
        for i in tree.query(g, "intersects"):
            v = G[i].intersection(g).area
            if v > .5 * min(g.area, G[i].area) and v > .25 * G[i].area: osm.setdefault(int(i), []).append((v * (x["height"] or 5), x["facade_color"], x["facade_material"]))
named = dict(brown="#8a5a3c", red="#9c4a38", white="#e8e6e0", gray="#9a9a98", grey="#9a9a98", beige="#d6c7a6", tan="#c8ae86", black="#38383a", yellow="#d9b85c", blue="#6d8fae", green="#6f8f70", silver="#b9bdc0", orange="#c67a45", brick="#9c5a42", maroon="#7a3a34", lightgray="#c4c4c2", darkgray="#6b6b6b")
def css(c):
    c = c.strip().lower().replace(" ", ""); c = named.get(c, c)
    if not c.startswith("#") or len(c) not in (4, 7): return None
    c = "#" + "".join(k * 2 for k in c[1:]) if len(c) == 4 else c; return np.array([int(c[k:k + 2], 16) for k in (1, 3, 5)])

def style(i):
    """how the wall is laid out, from what the city records about the lot"""
    o, q, y = S[i], lot[i], yr[i]; lu = q["lu"] if q else ""; fl = q["f"] if q else 0; small = q and big.get(o["l"]) != i and o["g"] < 900
    if small or (lu in ("10", "11", "09")) and o["h"] < 25: return 4
    if lu in ("06", "07"): return 4 if o["h"] < 24 else 3 if y < 1985 else 7
    if lu == "05": return (4 if o["h"] < 20 and o["g"] > 3000 else 3 if y < 1950 and o["h"] > 35 else 2 if y < 1950 else 8 if y < 2000 else 7) if o["h"] < 260 else 5
    if lu == "08": return 2 if y < 1970 else 7
    if lu == "01": return 0 if y < 1945 or o["g"] < 1100 else 1
    if o["h"] > 150: return 2 if y < 1995 else 6
    if o["h"] > 60: return 2 if y < 2003 else 7
    return 1 if y < 2003 else 7
PAL = {"new": ["b9b2a6", "8f5b47", "a7a9a8", "6f7376", "c9c2b4", "7a5a4c", "b39a7c", "56585b"], "hotel": ["b8a88f", "a5a7a7", "8c6a55", "c8c0b2", "74797c"], "work": ["a3917a", "9a9a96", "8d6652", "b8b1a3", "7d8184"], "old": ["96604a", "a9825f", "8a6b54", "b39f84", "7f5444", "bdb4a4"]}
H6 = lambda h: np.array([int(h[k:k + 2], 16) for k in (0, 2, 4)]); rng = np.random.default_rng(7); out = [None] * len(S); src = [""] * len(S)
for i, o in enumerate(S):
    h = hand.get(str(o["b"])) or (hand.get(bbl[i]) if big.get(o["l"]) == i or o["h"] > 60 else None)
    if h: out[i] = H6(h[1]); src[i] = "h"; continue
    if i in osm:
        c = [(v, css(k)) for v, k, _ in osm[i] if k]; c = [a for a in c if a[1] is not None]
        if c: out[i] = max(c, key=lambda a: a[0])[1]; src[i] = "o"; continue
    b = bbl[i]
    if b in TV and yr[i] < 1986 and TV[b][1] > .12 and big.get(o["l"]) == i:
        q = fix_tax(TV[b][0]); out[i] = rgb(q); src[i] = "t"; continue
    if i in SV and (SV[i][1] > .3 or SV[i][2] > 1): out[i] = rgb(fix_st(SV[i][0])); src[i] = "s"
    elif b in TV and yr[i] < 1986: out[i] = rgb(fix_tax(TV[b][0])); src[i] = "t"
# the rest copy the most alike building that was read, nearest first; new ones with nothing alike nearby take a common color for their kind
P = np.array([[g.centroid.x, g.centroid.y] for g in G]); known = np.array([i for i in range(len(S)) if out[i] is not None and src[i] in "ts"]); kind = [((lot[i] or {}).get("lu", ""), yr[i] >= 1986) for i in range(len(S))]
for i, o in enumerate(S):
    if out[i] is not None: continue
    d = np.hypot(*(P[known] - P[i]).T) + np.array([0 if kind[k] == kind[i] else 500 for k in known]) + np.abs(np.array([min(60, abs(yr[k] - yr[i])) for k in known])) * 8 + np.abs(np.array([S[k]["h"] - o["h"] for k in known])) * 3; j = int(d.argmin())
    if d[j] < 420 and (yr[i] < 1986 or kind[known[j]][1]): out[i] = out[known[j]]; src[i] = "n"
    else: p = PAL["old" if yr[i] < 1986 else "hotel" if kind[i][0] == "05" else "work" if kind[i][0] in ("06", "07") else "new"]; out[i] = H6(p[int(P[i][0] // 37 + P[i][1] // 53) % len(p)]).astype(float); src[i] = "g"
rows = []
for i, o in enumerate(S):
    h = hand.get(str(o["b"])) or (hand.get(bbl[i]) if big.get(o["l"]) == i or o["h"] > 60 else None); q = lab(out[i]); 
    if src[i] in "tsn":      # keep to colors walls come in: film tints push some brick to pink and some gray to green
        c, hu = np.hypot(q[1], q[2]), math.degrees(math.atan2(q[2], q[1]))
        if -75 < hu < 36: hu = 36 if c > 9 else 60
        elif 100 < hu < 200: c *= .55
        elif hu >= 200 or hu <= -75: c *= .75
        c = min(c, 31); q = np.array([np.clip(q[0], 27, 84), c * math.cos(math.radians(hu)), c * math.sin(math.radians(hu))])
    if src[i] == "o" and np.hypot(q[1], q[2]) > 36 and -75 < math.degrees(math.atan2(q[2], q[1])) < 36: q = np.array([min(q[0], 38), 17., 15.])      # tagged "maroon" or "red", meaning brick
    q[0] = max(q[0], 24)
    rows.append([*[int(v) for v in rgb(q)], h[0] if h else style(i), src[i]])
json.dump(rows, open(os.path.join(RL, "colors.json"), "w"), separators=(",", ":"))
A_ = np.array([o["g"] * o["h"] for o in S]); W_ = np.array([math.sqrt(o["g"]) * o["h"] for o in S]); s_ = np.array(src)
print("source: buildings, share of wall area", {k: (int((s_ == k).sum()), round(float(W_[s_ == k].sum() / W_.sum()), 3)) for k in "hotsng"}); print("styles", collections.Counter(r[3] for r in rows))
