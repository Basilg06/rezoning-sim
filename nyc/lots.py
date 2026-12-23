"""Lots with edge classes (same rules as ../build.py, run on many cores) -> BORO/l, one file per block.   BORO=BK python lots.py, then once for the whole city: python lots.py lines (elevated rail, bridges and street names -> cache/lines.json)"""
import json, os, sys, math, time, collections
import numpy as np, geopandas as gpd, shapely
from shapely.geometry import shape, Point, LineString
from shapely.strtree import STRtree
from base import *
cx, cy = ORIGIN
polys = lambda g: [p for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon" and p.area > 20]
def ring(r, k=1):
    c = [(round((x - cx) * k), round((y - cy) * k)) for x, y in list(r.coords)[:-1]]; return [v for i, p in enumerate(c) if p != c[i - 1] for v in p]
def batch(job):
    """job: lots to do [(index, geometry, properties)], every lot nearby, streets nearby"""
    todo, near, st = job; near = [(i, shapely.from_wkb(g)) for i, g in near]; ids = [i for i, _ in near]; allg = [g for _, g in near]; tree = STRtree(allg); st = list(shapely.from_wkb(st)); rtree = STRtree(st); out = []
    def edge(me, a, b):
        dx, dy = b[0] - a[0], b[1] - a[1]; L = math.hypot(dx, dy); nx, ny = dy / L, -dx / L; ws = []
        for t in (.25, .5, .75):
            px, py = a[0] + dx * t, a[1] + dy * t; ray = LineString([(px + nx * 3, py + ny * 3), (px + nx * 220, py + ny * 220)])
            ws.append(min((ray.intersection(allg[j]).distance(Point(px, py)) for j in tree.query(ray, "intersects") if ids[j] != me), default=220))
        w = sorted(ws)[1]
        if w < 18: return 0
        q = LineString([(a[0] + dx / 2, a[1] + dy / 2), (a[0] + dx / 2 + nx * min(w, 90), a[1] + dy / 2 + ny * min(w, 90))]); return w if len(rtree.query(q, "intersects")) else 0
    for i, g, p in todo:
        g = shapely.from_wkb(g).simplify(1.0); parts = sorted(polys(g), key=lambda q: -q.area)
        if not parts: continue
        parts = [q for q in parts if q.area > .05 * parts[0].area]; rings, cls = [], []
        for q in parts:
            q = shapely.geometry.polygon.orient(q, 1)
            for r in [q.exterior, *[h for h in q.interiors if shapely.Polygon(h).area > 200]]:
                c = list(r.coords); info = []
                for a, b in zip(c, c[1:]): L = math.hypot(b[0] - a[0], b[1] - a[1]); info.append([a, b, L, edge(i, a, b) if L > 4 else -1])
                for j, e in enumerate(info):
                    if e[3] == -1: e[3] = max(info[j - 1][3], 0)
                rings.append(r); cls.append(info)
        fronts = [e for info in cls for e in info if e[3] > 0 and e[2] > 4]; land = not fronts
        if land:
            def reach(e):
                L = e[2] or 1; q = Point((e[0][0] + e[1][0]) / 2 + (e[1][1] - e[0][1]) / L * 5, (e[0][1] + e[1][1]) / 2 - (e[1][0] - e[0][0]) / L * 5); return q.distance(st[int(rtree.nearest(q))]) if st else 0
            every = [e for info in cls for e in info]; e = min([e for e in every if e[2] > 12] or every, key=reach); e[3] = 50; fronts = [e]
        ang = lambda e: math.atan2(e[1][1] - e[0][1], e[1][0] - e[0][0]); diff = lambda a, b: abs((a - b + math.pi) % (2 * math.pi) - math.pi)
        main = max(fronts, key=lambda e: e[2] * (1.5 if e[3] >= 75 else 1)); big = [e for e in fronts if e[2] > 12]
        corner = any(math.radians(45) < diff(ang(e), ang(main)) < math.radians(135) for e in big); through = any(diff(ang(e), ang(main)) >= math.radians(135) for e in big)
        fl = shapely.union_all([LineString(e[:2]) for e in fronts]); s = []
        for info in cls:
            t = ""
            for e in info:
                if e[3] > 0: t += "w" if e[3] >= 75 else "n"; continue
                m = LineString(e[:2]).interpolate(.5, normalized=True); near_ = min(fronts, key=lambda f: LineString(f[:2]).distance(m)); t += "r" if diff(ang(e), ang(near_)) > math.radians(130) and fl.distance(m) > (100 if corner else 25) else "s"
            s.append(t)
        R = [ring(r, 10) for r in rings]
        if any(len(a) // 2 != len(b) for a, b in zip(R, s)): continue
        n = lambda k: p[k] or 0
        out.append((i, dict(b=int(p["BBL"]), a=(p["Address"] or "").strip().title(), z=p["ZoneDist1"] or "", z2=p["ZoneDist2"] or "", o=p["Overlay1"] or "", s=p["SPDist1"] or "", la=round(n("LotArea") or g.area), ba=round(n("BldgArea")), u=round(n("UnitsRes")), f=round(n("NumFloors"), 1),
            y=round(n("YearBuilt")), lu=p["LandUse"] or "", bc=p["BldgClass"] or "", **({"x": 1} if (p["BldgClass"] or " ")[0] in "UTY" else {}), rf=n("ResidFAR"), af=n("AffResFAR"), cf=max(n("CommFAR"), n("ManuFAR")), ff=n("FacilFAR"), lm=1 if p["Landmark"] else 0, hd=1 if p["HistDist"] else 0,
            t="c" if corner else "t" if through else "i", w=round(sum(e[2] for e in fronts if diff(ang(e), ang(main)) < math.radians(20))), ll=int(land), r=R, e=s, ga=round(g.area))))
    by = collections.defaultdict(list)
    for i, l in out: c = shapely.Polygon(np.reshape(l["r"][0], (-1, 2)) / 10).centroid; by[cell(c.x, c.y)].append(l)
    return dict(by)
def lines(A):
    ln = gpd.read_parquet(os.path.join(HERE, "..", "..", "nyc-zoning-poster", "cache", "osm_lines.parquet")); return ln[ln.intersects(A.buffer(6000))]
if __name__ == "__main__" and sys.argv[1:] != ["lines"]:
    t0 = time.time(); A = area(); raw = json.load(open(os.path.join(CB, "lots.json"))); PR = [q["properties"] for q in raw]; G = np.array([shape(q.pop("geometry")).buffer(0) for q in raw]); del raw; T = STRtree(G); P = shapely.point_on_surface(G); xy = np.c_[shapely.get_x(P), shapely.get_y(P)]
    st = lines(A); st = st[st.cls.isin(["street", "secondary", "primary", "link"]) & ~st.tun.astype(bool)]; SG = st.geometry.values; S = STRtree(SG); print(BORO, "read", round(time.time() - t0), "s", len(G), "lots", len(st), "streets", flush=True)
    keep = shapely.contains(A.buffer(400), P); by = {}      # the neighborhood map's shoreline cuts off some piers
    for i in np.flatnonzero(keep): by.setdefault((int(xy[i, 0] // 2600), int(xy[i, 1] // 2600)), []).append(int(i))
    W = shapely.to_wkb(G); SW = shapely.to_wkb(SG)
    def jobs():
        for k in sorted(by.values(), key=lambda k: -len(k)):
            b = shapely.box(*shapely.total_bounds(G[k])).buffer(230) if len(k) > 1 else G[k[0]].buffer(230); yield ([(i, W[i], PR[i]) for i in k], [(int(j), W[j]) for j in T.query(b)], [SW[j] for j in S.query(b)])
    L = collections.defaultdict(list)
    for q in spread(batch, jobs()):
        for c, v in q.items(): L[c] += v
    for c in cells("l"): os.remove(os.path.join(CB, "l", f"{c[0]}_{c[1]}.pkl"))
    for c, v in L.items(): put("l", c, sorted(v, key=lambda l: l["b"]))
    A_ = [l for v in L.values() for l in v]; print(BORO, "lots", len(A_), "of", len(G), {t: sum(l["t"] == t for l in A_) for t in "cti"}, "no street", sum(l["ll"] for l in A_), len(L), "blocks", round(time.time() - t0), "s", flush=True)
elif __name__ == "__main__":
    A = city(); ln = lines(A); st = ln[ln.cls.isin(["street", "secondary", "primary", "link"]) & ~ln.tun.astype(bool)]; br = ln.brg.astype(bool) & ~ln.tun.astype(bool); fr = A.buffer(5000)
    def runs(m): return [[v for x, y in g.simplify(5).coords for v in (round(x - cx), round(y - cy))] for g in shapely.get_parts(shapely.line_merge(shapely.union_all(ln[m].geometry.values).intersection(fr))) if g.geom_type == "LineString" and g.length > 60]
    # a long street gets a label every 2,400 ft or so, since only labels near the camera are shown
    names = {}; lab = []; shapely.prepare(A)
    for n, g in zip(st.name, st.geometry):
        if isinstance(n, str) and A.intersects(g): names.setdefault(n, []).append(g)
    for n, gs in names.items():
        for m in shapely.get_parts(shapely.line_merge(shapely.union_all(gs))):
            if m.geom_type != "LineString" or m.length < 500: continue
            c = max(1, round(m.length / 2400)); lab += [[n, round(q.x - cx), round(q.y - cy)] for q in (m.interpolate((j + .5) / c, normalized=True) for j in range(c))]
    json.dump(dict(rail=runs(br & (ln.cls == "rail")), road=runs(br & ln.cls.isin(["primary", "secondary", "motorway", "link"])), streets=lab), open(os.path.join(C, "lines.json"), "w"), separators=(",", ":")); print("labels", len(lab), "lines.json", os.path.getsize(os.path.join(C, "lines.json")) // 1000, "KB")
