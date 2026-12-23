"""Real building shapes for the study area -> cache/real/shapes.json (feet, local origin, ground at 0).

Order of preference: the city's 2014 3D model (setbacks, rooftop structures) where the building still stands and its height still agrees;
OpenStreetMap / Overture building parts for newer towers; otherwise today's footprint raised to its measured height.
Each building: l lot index, h height, s source (m model, p parts, f footprint, e estimated from recorded floors), r [[z, ring, hole...]], w [[x0,y0,x1,y1,z0,z1]].
"""
import json, os, collections
import geopandas as gpd, numpy as np, shapely, pyarrow.parquet as pq
from shapely.geometry import shape, box
from shapely.strtree import STRtree
HERE = os.path.dirname(os.path.abspath(__file__)); C = os.path.join(HERE, "cache"); RL = os.path.join(C, "real")
area = gpd.read_file(os.path.join(C, "area.geojson")).geometry[0]
cx, cy = [round((area.bounds[i] + area.bounds[i + 2]) / 2) for i in (0, 1)]; near = area.buffer(300)
D = json.load(open(os.path.join(HERE, "site", "data.json"))); bbl = {str(l["b"]): i for i, l in enumerate(D["lots"])}
lotpoly = [shapely.Polygon(np.array(l["r"][0]).reshape(-1, 2) / 10 + (cx, cy)).buffer(0) for l in D["lots"]]; lt = STRtree(lotpoly)
raw = json.load(open(os.path.join(C, "buildings.json")))
G = gpd.GeoSeries([shape(b["the_geom"]) for b in raw], crs=4326).to_crs(2263).buffer(0)
mp = gpd.read_parquet(os.path.join(RL, "mp.parquet")); mp = mp[mp.intersects(near)]
model = collections.defaultdict(list)
for b, g in zip(mp.BIN, mp.geometry): model[int(b)].append(g)

def lot_of(b, g):
    i = bbl.get(b.get("mappluto_bbl", "")); p = g.representative_point()
    if i is None: h = lt.query(p, "within"); i = int(h[0]) if len(h) else -1
    return i
R = lambda v: round(float(v) * 2) / 2
def ring(c): 
    o = [(R(x - cx), R(y - cy)) for x, y in c]; o = [p for i, p in enumerate(o) if p != o[i - 1]]
    return [v for p in o for v in p]

def merge_walls(W):
    """join end-to-end walls that run the same way at the same heights"""
    by = collections.defaultdict(list)
    for w in W: by[(w[4], w[5])].append(w)
    out = []
    for (z0, z1), ws in by.items():
        left = ws[:]
        while left:
            a = left.pop(); go = True
            while go:
                go = False
                for i, b in enumerate(left):
                    for q in (b, (b[2], b[3], b[0], b[1])):
                        d = np.array([a[2] - a[0], a[3] - a[1]]); e = np.array([q[2] - q[0], q[3] - q[1]])
                        if abs(q[0] - a[2]) + abs(q[1] - a[3]) < .6 and d @ e > .9995 * np.linalg.norm(d) * np.linalg.norm(e): a = (a[0], a[1], q[2], q[3], z0, z1); left.pop(i); go = True; break
                        if abs(q[2] - a[0]) + abs(q[3] - a[1]) < .6 and d @ e > .9995 * np.linalg.norm(d) * np.linalg.norm(e): a = (q[0], q[1], a[2], a[3], z0, z1); left.pop(i); go = True; break
                    if go: break
            out.append(a)
    return out

def from_model(gs):
    base = min(shapely.get_coordinates(g, include_z=True)[:, 2].min() for g in gs); roofs, walls = [], []
    for g in gs:
        for f in shapely.get_parts(g):
            p = shapely.get_coordinates(f, include_z=True)[:-1]; z = p[:, 2] - base
            if np.ptp(z) < .3:
                if z[0] > 3: 
                    q = shapely.Polygon(p[:, :2]).buffer(0).simplify(.4)
                    for k in shapely.get_parts(q):
                        if k.area > 6: roofs.append([R(z[0]), ring(list(k.exterior.coords)[:-1]), *[ring(list(h.coords)[:-1]) for h in k.interiors if shapely.Polygon(h).area > 20]])
            else:
                lo, hi = z.min(), z.max(); a = p[np.lexsort((p[:, 1], p[:, 0]))]; u, v = a[0], a[-1]
                if np.hypot(*(v - u)[:2]) > .5 and hi - lo > .5: walls.append((R(u[0] - cx), R(u[1] - cy), R(v[0] - cx), R(v[1] - cy), R(lo), R(hi)))
    return roofs, merge_walls(walls)

def extrude(g, z0, z1, tol=.8):
    roofs, walls = [], []
    for q in shapely.get_parts(g.simplify(tol)):
        if q.geom_type != "Polygon" or q.area < 20: continue
        hs = [h for h in q.interiors if shapely.Polygon(h).area > 60]; roofs.append([R(z1), ring(list(q.exterior.coords)[:-1]), *[ring(list(h.coords)[:-1]) for h in hs]])
        for r in [q.exterior, *hs]:
            c = list(r.coords); walls += [(R(a[0] - cx), R(a[1] - cy), R(b[0] - cx), R(b[1] - cy), R(z0), R(z1)) for a, b in zip(c, c[1:]) if np.hypot(b[0] - a[0], b[1] - a[1]) > .5]
    return roofs, walls

P = pq.read_table(os.path.join(RL, "ov_building_part.parquet")).to_pylist(); PG = gpd.GeoSeries(shapely.from_wkb([p["geometry"] for p in P]), crs=4326).to_crs(2263).buffer(0)
ok = [i for i, p in enumerate(P) if (p["height"] or 0) > 2 and PG.iloc[i].intersects(near)]; pt = STRtree([PG.iloc[i] for i in ok])

out, done, why = [], set(), collections.Counter()
for b, g in zip(raw, G):
    h = float(b["height_roof"]); B = int(b["bin"]); yr = int(float(b.get("construction_year") or 0))
    if h < 6 or not g.intersects(near) or g.area < 60: continue
    ms = model.get(B)
    if ms and B % 1000000 and yr <= 2014:
        if B in done: continue
        z = np.concatenate([shapely.get_coordinates(m, include_z=True) for m in ms]); mh = np.ptp(z[:, 2])
        foot = shapely.union_all([shapely.force_2d(shapely.convex_hull(m)) for m in ms])
        if abs(mh - h) < max(16, .3 * h) and foot.intersection(g).area > .7 * g.area:
            r, w = from_model(ms)
            if r and w: done.add(B); out.append(dict(b=B, l=lot_of(b, g), h=R(mh), y=yr, s="m", g=round(g.area), r=r, w=w)); why["model"] += 1; continue
        why["model rejected"] += 1
    r, w, src = [], [], "f"
    cand = [ok[i] for i in pt.query(g, "intersects")] if h > 45 else []
    cand = [i for i in cand if PG.iloc[i].intersection(g).area > .5 * PG.iloc[i].area]
    if cand and shapely.union_all([PG.iloc[i] for i in cand]).intersection(g).area > .7 * g.area and abs(max(P[i]["height"] for i in cand) * 3.281 - h) < max(30, .25 * h):
        src = "p"
        for i in cand:
            a, c = extrude(PG.iloc[i], (P[i]["min_height"] or 0) * 3.281, P[i]["height"] * 3.281); r += a; w += c
    else: r, w = extrude(g, 0, h)
    if r: out.append(dict(b=B, l=lot_of(b, g), h=R(h), y=yr, s=src, g=round(g.area), r=r, w=w)); why[src] += 1

# Lots whose recorded floor area cannot fit in the building measured there: it has been replaced or built higher since the footprint was drawn.
# Use the map's outline and height if it has caught up, else a plain block at the recorded floors and coverage (source e, estimated).
OV = pq.read_table(os.path.join(RL, "ov_building.parquet")).to_pylist(); OG = gpd.GeoSeries(shapely.from_wkb([p["geometry"] for p in OV]), crs=4326).to_crs(2263).buffer(0); ot = STRtree(OG.values); on = collections.defaultdict(list)
for i, o in enumerate(out):
    if o["l"] >= 0: on[o["l"]].append(i)
def front_block(l, g, cov):
    """the part of the lot nearest its street that covers this share of it"""
    if cov > .93: return g
    p = np.array(l["r"][0]).reshape(-1, 2) / 10; q = np.roll(p, -1, 0); fr = [shapely.LineString([a + (cx, cy), c + (cx, cy)]) for a, c, k in zip(p, q, l["e"][0]) if k in "wn"]
    if not fr: return g.buffer(-.5 * (1 - cov) * np.sqrt(g.area) / 2, join_style=2)
    f = max(fr, key=lambda s: s.length); lo, hi = 0, 2000
    for _ in range(24):
        m = (lo + hi) / 2; lo, hi = (m, hi) if g.intersection(f.buffer(m, cap_style=2, join_style=2)).area < cov * g.area else (lo, m)
    k = g.intersection(f.buffer(hi, cap_style=2, join_style=2)); return max(shapely.get_parts(k), key=lambda s: s.area).simplify(1)
drop = set()
for li, l in enumerate(D["lots"]):
    g = lotpoly[li]; mh = max([out[i]["h"] for i in on[li]], default=0); want = l["f"] * (10.2 if l["u"] else 12) + 5; near_ = [ok[i] for i in pt.query(g, "intersects")]
    if l["f"] < 3 or mh > .72 * want or want - mh < 16 or l["ba"] < 1.6 * sum(out[i]["g"] * max(1, round(out[i]["h"] / 11)) for i in on[li]): continue
    tw = [i for i in near_ if PG.iloc[i].intersection(g).area > .6 * PG.iloc[i].area and P[i]["height"] * 3.281 > .6 * want]
    if tw:                                               # a tower the map has as a part, on the measured base
        r, w = [], []
        for i in tw: a, c = extrude(PG.iloc[i], (P[i]["min_height"] or 0) * 3.281, P[i]["height"] * 3.281); r += a; w += c
        h = max(P[i]["height"] for i in tw) * 3.281
        if on[li]: j = max(on[li], key=lambda i: out[i]["g"]); out[j].update(h=R(h), s="p", r=out[j]["r"] + r, w=out[j]["w"] + w)
        else: out.append(dict(b=0, l=li, h=R(h), y=l["y"], s="p", g=round(sum(PG.iloc[i].area for i in tw)), r=r, w=w))
        why["tower added"] += 1; continue
    c = [i for i in ot.query(g, "intersects") if OG.iloc[i].intersection(g).area > .5 * OG.iloc[i].area and .75 * want < (OV[i]["height"] or 0) * 3.281 < 1.6 * want and OG.iloc[i].area > .25 * g.area]
    if c: i = max(c, key=lambda i: OG.iloc[i].area); k, h, s_ = OG.iloc[i], OV[i]["height"] * 3.281, "p"
    else: k, h, s_ = front_block(l, g, min(1, max(.25, l["ba"] / l["f"] / g.area))), want, "e"
    if k.is_empty: continue
    r, w = extrude(k, 0, h)
    if not r: continue
    new = dict(b=0, l=li, h=R(h), y=l["y"], s=s_, g=round(k.area), r=r, w=w); old = [i for i in on[li] if out[i]["g"] and shapely.Polygon(np.array(out[i]["r"][0][1]).reshape(-1, 2) + (cx, cy)).buffer(0).intersection(k).area > .2 * out[i]["g"]]
    if old: new["b"] = out[old[0]]["b"]; out[old[0]] = new; drop |= set(old[1:])
    else: out.append(new)
    why["outdated, " + s_] += 1
for i in drop: out[i].update(r=[], w=[], h=0)          # keep the numbering

# walls that sit on a shared side lot line have no windows
cls = collections.defaultdict(list)
for i, l in enumerate(D["lots"]):
    for r, e in zip(l["r"], l["e"]):
        p = np.array(r).reshape(-1, 2) / 10; q = np.roll(p, -1, 0)
        for a, c, k in zip(p, q, e): cls[i].append((*a, *c, k))
n = blank = 0
for o in out:
    E = np.array([e[:4] for e in cls.get(o["l"], [])]) if o["l"] >= 0 else np.zeros((0, 4)); K = [e[4] for e in cls.get(o["l"], [])]
    for j, w in enumerate(o["w"]):
        f = 0; m = np.array([(w[0] + w[2]) / 2, (w[1] + w[3]) / 2]); d = np.array([w[2] - w[0], w[3] - w[1]]); L = np.hypot(*d)
        if len(E):
            a, c = E[:, :2], E[:, 2:]; v = c - a; ll = np.maximum((v ** 2).sum(1), 1e-6); t = np.clip(((m - a) * v).sum(1) / ll, 0, 1); dist = np.hypot(*(m - a - v * t[:, None]).T); i = int(dist.argmin())
            if dist[i] < 2.6 and K[i] == "s" and abs(v[i] @ d) > .95 * np.sqrt(ll[i]) * L: f = 1
        n += 1; blank += f; o["w"][j] = [*w, f]
json.dump(out, open(os.path.join(RL, "shapes_plain.json"), "w"), separators=(",", ":"))
print(len(out), dict(why), "walls", n, "on side lot lines", blank, "roof pieces", sum(len(o["r"]) for o in out), round(os.path.getsize(os.path.join(RL, "shapes_plain.json")) / 1e6, 2), "MB")
