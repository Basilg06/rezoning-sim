"""Turn cache/ into site/data.json. Local coordinates: feet east/north of the study-area centre, whole numbers x10 for lots.

Each lot edge gets a class: w = wide street (75 ft or more to the far side), n = narrow street, r = rear lot line, s = side.
Run: python build.py   (after fetch.py)
"""
import json, os, math
import geopandas as gpd, numpy as np, shapely
from shapely.geometry import shape, Point, LineString, box
from shapely.strtree import STRtree
HERE = os.path.dirname(os.path.abspath(__file__)); C = os.path.join(HERE, "cache")
POSTER = os.path.join(HERE, "..", "nyc-zoning-poster", "cache")
area = gpd.read_file(os.path.join(C, "area.geojson")).geometry[0]
cx, cy = [round((area.bounds[i] + area.bounds[i + 2]) / 2) for i in (0, 1)]
frame = box(*area.bounds).buffer(1200, join_style=2)

def polys(g):
    return [p for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon" and p.area > 20]
def ring(r, k=1):
    c = [(round((x - cx) * k), round((y - cy) * k)) for x, y in list(r.coords)[:-1]]
    out = [p for i, p in enumerate(c) if p != c[i - 1]]
    return [v for p in out for v in p]

raw = json.load(open(os.path.join(C, "lots.json")))
geo = [shape(l["geometry"]).buffer(0) if l["geometry"] else None for l in raw]
keep = [i for i, g in enumerate(geo) if g is not None and not g.is_empty]
allg = [geo[i] for i in keep]; tree = STRtree(allg)
roads = gpd.read_parquet(os.path.join(POSTER, "osm_lines.parquet"))
roads = roads[roads.intersects(frame)]
st = roads[roads.cls.isin(["street", "secondary", "primary", "link"]) & ~roads.tun.astype(bool)]
rtree = STRtree(list(st.geometry))

def edge_info(me, a, b, sign):
    """street width beyond this edge, or 0 if it isn't on a street"""
    dx, dy = b[0] - a[0], b[1] - a[1]; L = math.hypot(dx, dy)
    nx, ny = dy / L * sign, -dx / L * sign
    ws = []
    for t in (.25, .5, .75):
        px, py = a[0] + dx * t, a[1] + dy * t
        ray = LineString([(px + nx * 3, py + ny * 3), (px + nx * 220, py + ny * 220)])
        d = min((ray.intersection(allg[j]).distance(Point(px, py)) for j in tree.query(ray, "intersects") if j != me), default=220)
        ws.append(d)
    w = sorted(ws)[1]
    if w < 18: return 0
    probe = LineString([(a[0] + dx / 2, a[1] + dy / 2), (a[0] + dx / 2 + nx * min(w, 90), a[1] + dy / 2 + ny * min(w, 90))])
    return w if len(rtree.query(probe, "intersects")) else 0

lots, edges_n = [], {}
bbls = {}
for k, i in enumerate(keep):
    g, p = geo[i], raw[i]["properties"]
    if not g.centroid.within(area): continue
    g = g.simplify(1.0)
    parts = sorted(polys(g), key=lambda q: -q.area)
    if not parts: continue
    parts = [q for q in parts if q.area > .05 * parts[0].area]
    rings, cls = [], []
    for q in parts:
        q = shapely.geometry.polygon.orient(q, 1)      # exterior counter-clockwise: outward normal is (dy,-dx)
        for r in [q.exterior, *[h for h in q.interiors if shapely.Polygon(h).area > 200]]:
            c = list(r.coords); info = []
            for a, b in zip(c, c[1:]):
                L = math.hypot(b[0] - a[0], b[1] - a[1])
                info.append([a, b, L, edge_info(k, a, b, 1) if L > 4 else -1])
            # short edges copy a neighbour
            for j, e in enumerate(info):
                if e[3] == -1: e[3] = max(info[j - 1][3], 0)
            rings.append(r); cls.append(info)
    fronts = [e for info in cls for e in info if e[3] > 0 and e[2] > 4]
    landlocked = not fronts
    if landlocked:      # no street found: the front is the edge whose outward side is nearest a mapped street
        def reach(e):
            mx, my = (e[0][0] + e[1][0]) / 2, (e[0][1] + e[1][1]) / 2
            q = Point(mx + (e[1][1] - e[0][1]) / e[2] * 5, my - (e[1][0] - e[0][0]) / e[2] * 5)
            return q.distance(st.geometry.values[int(rtree.nearest(q))])
        every = [e for info in cls for e in info]
        e = min([e for e in every if e[2] > 12] or every, key=reach); e[3] = 50; fronts = [e]
    ang = lambda e: math.atan2(e[1][1] - e[0][1], e[1][0] - e[0][0])
    diff = lambda a, b: abs((a - b + math.pi) % (2 * math.pi) - math.pi)
    main = max(fronts, key=lambda e: e[2] * (1.5 if e[3] >= 75 else 1))
    big = [e for e in fronts if e[2] > 12]
    corner = any(math.radians(45) < diff(ang(e), ang(main)) < math.radians(135) for e in big)
    through = any(diff(ang(e), ang(main)) >= math.radians(135) for e in big)
    fl = shapely.union_all([LineString(e[:2]) for e in fronts])
    s = []
    for info in cls:
        t = ""
        for e in info:
            if e[3] > 0: t += "w" if e[3] >= 75 else "n"
            else:
                near = min(fronts, key=lambda f: LineString(f[:2]).distance(LineString(e[:2]).interpolate(.5, normalized=True)))
                mid = LineString(e[:2]).interpolate(.5, normalized=True)
                opp = diff(ang(e), ang(near)) > math.radians(130)
                t += "r" if opp and fl.distance(mid) > (100 if corner else 25) else "s"
        s += [t]
    width = sum(e[2] for e in fronts if diff(ang(e), ang(main)) < math.radians(20))
    R = [ring(r, 10) for r in rings]
    # keep classes aligned after rounding: rebuild if a vertex vanished
    if any(len(a) // 2 != len(b) for a, b in zip(R, s)): continue
    bbls[str(int(p["BBL"]))] = len(lots)
    lots.append(dict(b=int(p["BBL"]), a=(p["Address"] or "").strip().title(), z=p["ZoneDist1"] or "", z2=p["ZoneDist2"] or "", o=p["Overlay1"] or "",
        s=p["SPDist1"] or "", la=round(p["LotArea"] or g.area), ba=round(p["BldgArea"] or 0), u=round(p["UnitsRes"] or 0), f=round(p["NumFloors"] or 0, 1),
        y=round(p["YearBuilt"] or 0), lu=p["LandUse"] or "", **({"x": 1} if (p["BldgClass"] or " ")[0] in "UTY" else {}), rf=p["ResidFAR"] or 0, af=p["AffResFAR"] or 0, cf=max(p["CommFAR"] or 0, p["ManuFAR"] or 0), ff=p["FacilFAR"] or 0,
        lm=1 if p["Landmark"] else 0, hd=1 if p["HistDist"] else 0, t="c" if corner else "t" if through else "i", w=round(width), ll=int(landlocked),
        r=R, e=s, ga=round(g.area)))
print("lots", len(lots), {t: sum(l["t"] == t for l in lots) for t in "cti"}, "landlocked", sum(l["ll"] for l in lots))

# ---- buildings
B = json.load(open(os.path.join(C, "buildings.json")))
geoms = gpd.GeoSeries([shape(b["the_geom"]) for b in B], crs=4326).to_crs(2263)
lotpoly = [shapely.union_all([shapely.Polygon(np.array(l["r"][0]).reshape(-1, 2) / 10 + (cx, cy))]).buffer(0) for l in lots]
lt = STRtree(lotpoly); blds = []; nm = 0
for b, g in zip(B, geoms):
    h = float(b["height_roof"]); g = g.buffer(0)
    if h < 6 or not g.intersects(frame): continue
    li = bbls.get(b.get("mappluto_bbl", "")); pt = g.representative_point()
    if li is None:
        hit = lt.query(pt, "within"); li = int(hit[0]) if len(hit) else -1
    far = not g.within(area.buffer(800))
    if far and (b["feature_code"] == "5110" or g.area < 500): continue
    g = g.simplify(4 if far else 1.2)
    for q in polys(g):
        blds.append([li, round(h), *[ring(r) for r in [q.exterior, *[x for x in q.interiors if shapely.Polygon(x).area > 150]]]])
print("buildings", len(blds), "on lots", sum(b[0] >= 0 for b in blds), "vertices", sum(len(r) // 2 for b in blds for r in b[2:]))

# ---- elevated rail and bridges, street names
br = roads.brg.astype(bool) & ~roads.tun.astype(bool)
def lines(mask, tol=5):
    out = []
    for g in shapely.get_parts(shapely.line_merge(shapely.union_all(roads[mask].geometry.values).intersection(frame))):
        if g.length > 60: out.append([v for x, y in g.simplify(tol).coords for v in (round(x - cx), round(y - cy))])
    return out
names = {}
for n, g in zip(st.name, st.geometry):
    if isinstance(n, str): names.setdefault(n, []).append(g.intersection(area))
streets = []
for n, gs in names.items():
    u = shapely.union_all(gs)
    if u.length < 700: continue
    m = max(shapely.get_parts(shapely.line_merge(u)), key=lambda q: q.length)
    a, b_ = m.interpolate(.45, normalized=True), m.interpolate(.55, normalized=True)
    streets.append([n, round(m.centroid.x - cx) if m.length == 0 else round(m.interpolate(.5, normalized=True).x - cx), round(m.interpolate(.5, normalized=True).y - cy), round(math.degrees(math.atan2(b_.y - a.y, b_.x - a.x))), round(u.length)])
c0, cE, cN = gpd.GeoSeries.from_xy([cx, cx + 1000, cx], [cy, cy, cy + 1000], crs=2263).to_crs(4326)
out = dict(ll=[round(c0.x, 6), round(c0.y, 6), round(1000 / (cE.x - c0.x)), round(1000 / (cN.y - c0.y))], v=str(raw[0]["properties"]["Version"]), lots=lots,
           rail=lines(br & (roads.cls == "rail")), road=lines(br & roads.cls.isin(["primary", "secondary", "motorway", "link"])), streets=streets)
assert len(lots) > 3000
json.dump(blds, open(os.path.join(C, "blds.json"), "w"), separators=(",", ":"))
with open(os.path.join(HERE, "site", "data.json"), "w", encoding="utf-8", newline="") as f:
    f.write("{\n" + ",\n".join(json.dumps(k) + ":" + ("[\n" + ",\n".join(json.dumps(r, separators=(",", ":")) for r in v) + "\n]" if isinstance(v, list) else json.dumps(v)) for k, v in out.items()) + "\n}\n")
print("rail", len(out["rail"]), "road", len(out["road"]), "streets", len(streets), round(os.path.getsize(os.path.join(HERE, "site", "data.json")) / 1e6, 2), "MB")
