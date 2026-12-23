"""Building shapes on many cores -> BORO/s, one file per block.   BORO=BK python shapes.py
 Same order of preference as ../shapes.py: the city's 2014 3D model, the map's parts for newer towers, else the footprint raised to its height.
Newer towers left with one outline that can't fit their recorded floor area get a base and a slimmer tower by formula, since nobody can trace a whole city by eye (source t).
Each building: b BIN, l its lot's place in the block's list of lots (-1: none), h height, y year, s source, g footprint, w int32 [n,7] walls in half feet (x0,y0,x1,y1,z0,z1,blank), r flat roofs [(z, polygon wkb)], t sloped triangles [n,3,3] feet"""
import json, os, time, collections, math
import numpy as np, geopandas as gpd, shapely, pyarrow as pa, pyarrow.parquet as pq
from shapely.geometry import shape
from shapely.strtree import STRtree
from base import *
R = lambda v: round(float(v) * 2) / 2
def merge_walls(W):
    """join end-to-end walls that run the same way at the same heights"""
    by = collections.defaultdict(list); out = []
    for w in W: by[(w[4], w[5])].append(w)
    for (z0, z1), ws in by.items():
        ends = collections.defaultdict(list); live = {}
        def put(k, w): live[k] = w; ends[w[:2]].append(k); ends[w[2:4]].append(k)
        for k, w in enumerate(ws): put(k, w)
        n = len(ws); todo = list(live)
        while todo:
            k = todo.pop()
            if k not in live: continue
            a = live[k]; hit = None
            for end in (a[2:4], a[:2]):
                o = a[:2] if end == a[2:4] else a[2:4]; d = (end[0] - o[0], end[1] - o[1]); L = math.hypot(*d) or 1
                for j in ends[end]:
                    if j == k or j not in live: continue
                    b = live[j]; f = b[2:4] if b[:2] == end else b[:2]; e = (f[0] - end[0], f[1] - end[1]); M = math.hypot(*e) or 1
                    if d[0] * e[0] + d[1] * e[1] > .9995 * L * M: hit = (j, (*o, *f, z0, z1) if end == a[2:4] else (*f, *o, z0, z1)); break
                if hit: break
            if hit: del live[k], live[hit[0]]; put(n, hit[1]); todo.append(n); n += 1
        out += live.values()
    return out
def tri(q, plane=None):
    return [np.array(t.exterior.coords)[:3] for t in shapely.get_parts(shapely.constrained_delaunay_triangles(q))]
def from_model(gs):
    P = [shapely.get_coordinates(f, include_z=True) for g in gs for f in shapely.get_parts(g)]; base = min(p[:, 2].min() for p in P); roofs, walls, slope = [], [], []
    for g in gs:
        for f in shapely.get_parts(g):
            p = shapely.get_coordinates(shapely.get_exterior_ring(f), include_z=True)[:-1]; z = p[:, 2] - base; hi, lo = z.max(), z.min()
            if hi - lo < .3:
                if hi > 3: roofs += [(R(hi), k) for k in shapely.get_parts(shapely.force_2d(f).buffer(0).simplify(.4)) if k.area > 6]
                continue
            q = np.roll(p, -1, 0); n = np.array([((p[:, 1] - q[:, 1]) * (p[:, 2] + q[:, 2])).sum(), ((p[:, 2] - q[:, 2]) * (p[:, 0] + q[:, 0])).sum(), ((p[:, 0] - q[:, 0]) * (p[:, 1] + q[:, 1])).sum()]) / 2; A = np.linalg.norm(n)
            if A < 1: continue
            if abs(n[2]) > .12 * A:                              # a sloped roof
                if A < 12 or hi < 3: continue
                c = p.mean(0); s = shapely.Polygon(p[:, :2]).buffer(0)
                if s.is_empty or s.area < 2: continue
                for t in tri(s) if len(p) > 3 else [p[:, :2]]:
                    t = np.asarray(t)[:, :2]; slope.append(np.c_[t, c[2] - ((t[:, 0] - c[0]) * n[0] + (t[:, 1] - c[1]) * n[1]) / n[2] - base])
                continue
            d = np.array([-n[1], n[0]]) / math.hypot(n[0], n[1]); s = p[:, :2] @ d; i, j = s.argmin(), s.argmax(); a, b = p[i, :2], p[j, :2]; wd = s[j] - s[i]
            if wd < .5 or hi - lo < .5: continue
            if A > .97 * wd * (hi - lo) or A < 60: walls.append((R(a[0]), R(a[1]), R(b[0]), R(b[1]), R(lo), R(hi))); continue
            pg = shapely.Polygon(np.c_[s - s[i], z]).buffer(0); cut = np.unique(np.round(s - s[i], 1))          # stepped wall: one rectangle per step
            for u, v in zip(cut, cut[1:]):
                if v - u < .5: continue
                for k in shapely.get_parts(pg.intersection(shapely.box(u, -1, v, 5000))):
                    if k.area > 2: zz = k.bounds[1]; walls.append((R(a[0] + d[0] * u), R(a[1] + d[1] * u), R(a[0] + d[0] * v), R(a[1] + d[1] * v), R(zz), R(min(k.bounds[3], zz + k.area / (v - u) + .3))))
    return roofs, merge_walls(walls), slope
def extrude(g, z0, z1, tol=.8):
    roofs, walls = [], []
    for q in shapely.get_parts(g.simplify(tol)):
        if q.geom_type != "Polygon" or q.area < 20: continue
        q = shapely.Polygon(q.exterior, [h for h in q.interiors if shapely.Polygon(h).area > 60]); roofs.append((R(z1), q))
        for r in [q.exterior, *q.interiors]: c = list(r.coords); walls += [(R(a[0]), R(a[1]), R(b[0]), R(b[1]), R(z0), R(z1)) for a, b in zip(c, c[1:]) if math.hypot(b[0] - a[0], b[1] - a[1]) > .5]
    return roofs, walls
def front_block(l, g, cov):
    if cov > .93: return g
    p = np.array(l["r"][0]).reshape(-1, 2) / 10; q = np.roll(p, -1, 0); fr = [shapely.LineString([a, c]) for a, c, k in zip(p, q, l["e"][0]) if k in "wn"]
    if not fr: return g.buffer(-.5 * (1 - cov) * np.sqrt(g.area) / 2, join_style=2)
    f = max(fr, key=lambda s: s.length); lo, hi = 0, 2000
    for _ in range(24): m = (lo + hi) / 2; lo, hi = (m, hi) if g.intersection(f.buffer(m, cap_style=2, join_style=2)).area < cov * g.area else (lo, m)
    return max(shapely.get_parts(g.intersection(f.buffer(hi, cap_style=2, join_style=2))), key=lambda s: s.area).simplify(1)
def batch(job):
    at, B, model, P, O = job; LT = dict(enumerate(get_("l", at))); un = shapely.from_wkb; mv = lambda g: shapely.transform(un(g), lambda c: c - [*ORIGIN, 0], include_z=True); num = {l["b"]: i for i, l in LT.items()}; B = [(b, num.get(l, -1), *r) for b, l, *r in B]; P = [(un(g).buffer(0), h, m) for g, h, m in P]; O = [(un(g).buffer(0), h) for g, h in O]; pt = STRtree([p[0] for p in P]); ot = STRtree([o[0] for o in O]); out, done, why = [], set(), collections.Counter()
    for b, li, g, h, yr in B:
        g = un(g); ms = model.get(b); new = dict(b=b, l=li, h=R(h), y=yr, g=round(g.area), t=[])
        if ms and b % 1000000 and yr <= 2014:
            if b in done: continue
            ms = [mv(m) for m in ms]; z = np.concatenate([shapely.get_coordinates(m, include_z=True)[:, 2] for m in ms]); mh = np.ptp(z); foot = shapely.union_all([shapely.force_2d(shapely.convex_hull(m)) for m in ms])
            if abs(mh - h) < max(16, .3 * h) and foot.intersection(g).area > .7 * g.area:
                r, w, t = from_model(ms)
                if r and w: done.add(b); out.append({**new, "h": R(mh), "s": "m", "r": r, "w": w, "t": t}); why["model"] += 1; continue
            why["model rejected"] += 1
        c = [P[i] for i in pt.query(g, "intersects")] if h > 45 else []; c = [p for p in c if p[0].intersection(g).area > .5 * p[0].area]
        if c and shapely.union_all([p[0] for p in c]).intersection(g).area > .7 * g.area and abs(max(p[1] for p in c) - h) < max(30, .25 * h):
            r, w, s = [], [], "p"
            for p, hi, lo in c: a, d = extrude(p, lo, hi); r += a; w += d
        else: (r, w), s = extrude(g, 0, h), "f"
        if r: out.append({**new, "s": s, "r": r, "w": w}); why[s] += 1
    on = collections.defaultdict(list); poly = {i: shapely.Polygon(np.array(l["r"][0]).reshape(-1, 2) / 10).buffer(0) for i, l in LT.items()}
    for i, o in enumerate(out): on[o["l"]].append(i)
    for li, l in LT.items():                                   # recorded floor area can't fit in what was measured: replaced or built higher since
        g = poly[li]; ix = on.get(li, []); mh = max([out[i]["h"] for i in ix], default=0); want = l["f"] * (10.2 if l["u"] else 12) + 5
        if l["f"] < 3 or mh > .72 * want or want - mh < 16 or l["ba"] < 1.6 * sum(out[i]["g"] * max(1, round(out[i]["h"] / 11)) for i in ix) or l["ba"] > 45 * g.area: continue
        tw = [P[i] for i in pt.query(g, "intersects") if P[i][0].intersection(g).area > .6 * P[i][0].area and P[i][1] > .6 * want]
        if tw:
            r, w = [], []
            for p, hi, lo in tw: a, c = extrude(p, lo, hi); r += a; w += c
            h = R(max(p[1] for p in tw))
            if ix: j = max(ix, key=lambda i: out[i]["g"]); out[j].update(h=h, s="p", r=out[j]["r"] + r, w=out[j]["w"] + w)
            else: out.append(dict(b=0, l=li, h=h, y=l["y"], s="p", g=round(sum(p[0].area for p in tw)), r=r, w=w, t=[]))
            why["tower added"] += 1; continue
        c = [O[i] for i in ot.query(g, "intersects") if O[i][0].intersection(g).area > .5 * O[i][0].area and .75 * want < O[i][1] < 1.6 * want and O[i][0].area > .25 * g.area]
        k, h, s = (*max(c, key=lambda o: o[0].area), "p") if c else (front_block(l, g, min(1, max(.25, l["ba"] / l["f"] / g.area))), want, "e")
        if k.is_empty: continue
        r, w = extrude(k, 0, h)
        if not r: continue
        for i in ix:
            if out[i]["r"] and shapely.union_all([q for _, q in out[i]["r"]]).intersection(k).area > .2 * out[i]["g"]: out[i]["r"] = []
        out.append(dict(b=0, l=li, h=R(h), y=l["y"], s=s, g=round(k.area), r=r, w=w, t=[])); why["outdated, " + s] += 1
    out = [o for o in out if o["r"]]; on = collections.defaultdict(list)
    for i, o in enumerate(out): on[o["l"]].append(i)
    for li, l in LT.items():                                   # one outline all the way up, far more floor area than recorded: base and slimmer tower
        ix = on.get(li, []); top = max(ix, key=lambda i: out[i]["h"], default=None)
        if top is None or l["f"] < 6 or not l["ba"] or out[top]["h"] < 100 or out[top]["s"] not in "fe": continue
        o = out[top]; fh = o["h"] / l["f"]; rest = sum(out[i]["g"] * max(1, out[i]["h"] / fh) for i in ix if i != top); F = shapely.union_all([q for _, q in o["r"]]); have = F.area * l["f"]
        if (have + rest) / l["ba"] < 1.3: continue
        nb = 6 if l["f"] > 14 else 2; want = max(.22 * F.area, (l["ba"] - min(rest, .6 * l["ba"]) - nb * F.area) / (l["f"] - nb)); lo, hi = 0, 200
        for _ in range(22): m = (lo + hi) / 2; lo, hi = (m, hi) if F.buffer(-m, join_style=2).area > want else (lo, m)
        t = F.buffer(-lo, join_style=2)
        if t.is_empty: continue
        a, b = extrude(F, 0, nb * fh + 4), extrude(t, nb * fh + 4, o["h"]); o.update(r=a[0] + b[0], w=a[1] + b[1], s="t"); why["slimmed"] += 1
    n = 0
    for o in out:                                              # walls on a shared side lot line have no windows
        E = [(*a, *c) for r, e in zip(LT[o["l"]]["r"], LT[o["l"]]["e"]) for a, c, k in zip(np.reshape(r, (-1, 2)) / 10, np.roll(np.reshape(r, (-1, 2)) / 10, -1, 0), e) if k == "s"] if o["l"] in LT else []
        W = np.array(o["w"], float).reshape(-1, 6); f = np.zeros(len(W))
        if E and len(W):
            E = np.array(E); a, v = E[:, :2], E[:, 2:] - E[:, :2]; ll = np.maximum((v ** 2).sum(1), 1e-6); m = (W[:, :2] + W[:, 2:4]) / 2; d = W[:, 2:4] - W[:, :2]; t = np.clip(((m[:, None] - a) * v).sum(-1) / ll, 0, 1); q = np.linalg.norm(m[:, None] - a - v * t[..., None], axis=-1)
            par = np.abs((d[:, None] * v).sum(-1)) > .95 * np.sqrt(ll) * np.linalg.norm(d, axis=1)[:, None]; f = ((q < 2.6) & par).any(1)
        o["w"] = np.c_[np.round(W * 2), f].astype(np.int32); n += len(W); o["r"] = [(z, shapely.to_wkb(q)) for z, q in o["r"]]; o["t"] = np.array(o["t"], np.float32).reshape(-1, 3, 3)
    put("s", at, out); put("r", at, [(z, np.round(shapely.get_coordinates(shapely.get_exterior_ring(un(q)))).astype(np.int32)) for o in out for z, q in o["r"]]); return why, n, len(out), sum(len(o["r"]) for o in out), sum(len(o["t"]) for o in out)
def ov(f):
    """map outlines with a height: shapes and (top, bottom) in feet"""
    from pyproj import Transformer
    T = pq.read_table(os.path.join(CB, f), columns=["geometry", "height", "min_height"]); h = T["height"].to_numpy(zero_copy_only=False); m = np.nan_to_num(T["min_height"].to_numpy(zero_copy_only=False).astype(float)); k = np.flatnonzero(np.nan_to_num(h.astype(float)) > 2); tr = Transformer.from_crs(4326, 2263, always_xy=True)
    g = shapely.transform(shapely.from_wkb(np.array(T["geometry"].take(k).to_pylist(), dtype=object)), lambda a: np.c_[tr.transform(a[:, 0], a[:, 1])] - ORIGIN); return g, np.c_[h[k] * 3.281, m[k] * 3.281]
if __name__ == "__main__":
    t0 = time.time(); A = shapely.affinity.translate(area(), -ORIGIN[0], -ORIGIN[1]).buffer(500); shapely.prepare(A); num = lambda v: float(v or 0); skip = lic_lots() if BORO in ("QN", "BK") else set(); licb = {o["b"] for o in __import__("pickle").load(open(os.path.join(C, "lic.pkl"), "rb"))[1] if o["l"] >= 0} if skip else set()
    LB, LC, LP = [], [], []      # every lot: number, block, outline
    for c in cells("l"):
        for l in get_("l", c): LB.append(l["b"]); LC.append(c); LP.append(shapely.Polygon(np.array(l["r"][0]).reshape(-1, 2) / 10).buffer(0))
    by = {b: i for i, b in enumerate(LB)}; LP = np.array(LP); lt = STRtree(LP); print(BORO, len(LB), "lots", round(time.time() - t0), "s", flush=True)
    raw = json.load(open(os.path.join(CB, "buildings.json"))); G = gpd.GeoSeries([shape(b.pop("the_geom")) for b in raw], crs=4326).to_crs(2263).buffer(0).values; G = shapely.transform(np.array(G), lambda c: c - ORIGIN); H = np.array([num(b.get("height_roof")) for b in raw]); ok = np.flatnonzero((H >= 6) & (shapely.area(G) > 60) & shapely.intersects(A, G)); inside = {}
    for i, j in zip(*lt.query(shapely.point_on_surface(G[ok]), "within")): inside[int(ok[i])] = int(j)
    J = collections.defaultdict(list); left = 0
    for i in ok:
        b = raw[i]; bb = [int(v) for v in (b.get("mappluto_bbl"), b.get("base_bbl")) if v and str(v).isdigit()]; li = next((by[v] for v in bb if v in by), inside.get(int(i), -1)); bn = int(b["bin"])
        if skip and (li >= 0 and LB[li] in skip or bn in licb): left += 1; continue
        c = G[i].centroid; J[LC[li] if li >= 0 else cell(c.x, c.y)].append((bn, LB[li] if li >= 0 else -1, shapely.to_wkb(G[i]), H[i], int(num(b.get("construction_year")))))
    n0 = len(ok); del raw, G, inside, lt
    for c in set(LC): J[c]      # blocks with lots but no measured building can still have a newer one
    f = os.path.join(CB, "mp.arrow")      # the 3D model, opened from disk rather than held in memory
    if not os.path.exists(f):
        T = pq.read_table(os.path.join(CB, "mp.parquet"), columns=["BIN", "geometry"])
        with pa.OSFile(f, "wb") as o, pa.ipc.new_file(o, T.schema) as w: w.write_table(T, max_chunksize=4000)
        del T
    M = pa.ipc.open_file(pa.memory_map(f)).read_all(); mg = M["geometry"]; mb = collections.defaultdict(list)
    for i, b in enumerate(M["BIN"].to_numpy()):
        if b == b: mb[int(b)].append(i)
    if M["BIN"].null_count: print(BORO, M["BIN"].null_count, "3D models without a building number, left out")
    PG, PH = ov("ov_building_part.parquet"); OG, OH = ov("ov_building.parquet"); pT, oT = STRtree(PG), STRtree(OG); print(BORO, "read", round(time.time() - t0), "s", n0, "footprints,", left, "left to Long Island City,", len(J), "blocks", flush=True)
    LI = collections.defaultdict(list)
    for i, c in enumerate(LC): LI[c].append(i)
    def jobs():
        for c, B in sorted(J.items(), key=lambda q: -len(q[1])):
            gs = [LP[i] for i in LI.get(c, [])] + [shapely.from_wkb(b[2]) for b in B]
            if not gs: continue
            q = shapely.box(*shapely.total_bounds(gs)); yield (c, B, {b[0]: [mg[i].as_py() for i in mb[b[0]]] for b in B if b[0] in mb}, [(shapely.to_wkb(PG[i]), *PH[i]) for i in pT.query(q)], [(shapely.to_wkb(OG[i]), OH[i][0]) for i in oT.query(q)])
    for k in "sr":
        for c in cells(k): os.remove(os.path.join(CB, k, f"{c[0]}_{c[1]}.pkl"))
    why, t = collections.Counter(), np.zeros(4, int)
    for a, *b in spread(batch, jobs()): why += a; t += b
    print(BORO, t[1], "buildings", dict(why), "walls", t[0], "roofs", t[2], "slope triangles", t[3], round(time.time() - t0), "s")
