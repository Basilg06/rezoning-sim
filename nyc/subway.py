"""Subway lines and stations for the page's Subway overlay -> site/subway.json.   python subway.py [fetch]
 Lines: MTA Subway Service Lines, data.ny.gov s692-irgq, which already draws different colors side by side where they share a street. Stations: MTA Subway Stations, 39hk-dx4f. Colors: MTA Colors, 3uhz-sej2.
 Trains of one color become one line. Where colors run together each gets a slot in the bundle, a sideways direction the page uses to spread them when lines are drawn wider than the street.
 lines: [color, [x, y, slot x, slot y, height, ...]] in feet from ORIGIN, slots in hundredths. Height is 34 on a viaduct, 2 elsewhere.
 stops: [x, y, slot x, slot y, height, color], one dot per color at each station. names: [name, x, y, routes]"""
import json, os, sys, collections, heapq, urllib.request
import numpy as np, geopandas as gpd, shapely, shapely.ops
from shapely.geometry import shape
from base import C, SITE, ORIGIN
D = os.path.join(C, "subway"); os.makedirs(D, exist_ok=True)
for n, i in (("lines", "s692-irgq"), ("stations", "39hk-dx4f"), ("colors", "3uhz-sej2")):
    p = os.path.join(D, n + ".json")
    if "fetch" in sys.argv or not os.path.exists(p):
        b = urllib.request.urlopen(f"https://data.ny.gov/resource/{i}.json?$limit=5000", timeout=120).read(); json.loads(b); open(p, "wb").write(b)
RAW, ST, HEX = (json.load(open(os.path.join(D, n + ".json"), encoding="utf-8")) for n in ("lines", "stations", "colors"))
GROUPS = ["123", "456", "7", "ACE", "BDFM", "G", "JZ", "L", "NQRW", "S", "SIR"]; NAMES = {"SF": "S", "SR": "S", "ST": "S", "SIR": "SIR"}
def group(s): s = s.split()[0]; s = NAMES.get(s, s); return GROUPS.index(s) if s in ("S", "SIR") else next(i for i, g in enumerate(GROUPS[:9]) if s in g)
def color(g):
    want = {"SIR": "Staten Island Railway"}.get(g, ",".join(g)); return next(h["hex_color"] for h in HEX if h["service"] == want)
local = lambda gs: shapely.transform(np.array(gpd.GeoSeries(gs, crs=4326).to_crs(2263).values), lambda c: c - ORIGIN)
geo = local([shape(l["geometry"]) for l in RAW]); by = collections.defaultdict(list)
for l, g in zip(RAW, geo): by[group(l["service"])] += [k for k in shapely.get_parts(shapely.line_merge(g)) if k.length > 20]
assert len(by) == len(GROUPS)

# ---- one line per color: the longest train first, then only the stretches of the others that go somewhere new
NEAR = 95
def join(gs):
    """trains of one color -> a few lines that meet where they branch"""
    net = []
    for g in sorted(gs, key=lambda g: -g.length):
        g = g.simplify(1)
        if not net: net.append(g); continue
        have = shapely.union_all(net)
        for k in shapely.get_parts(shapely.line_merge(g.difference(have.buffer(NEAR)))):
            if k.length < 250: continue
            c = list(k.coords)
            for end in (0, -1):      # carry a branch on to the line it leaves
                q = shapely.Point(c[end]); d = have.distance(q)
                if d < NEAR + 15:
                    # where the train itself first touches the line, so the branch keeps its real curve
                    s = g.project(q); step = -1 if end == 0 else 1; path = [g.interpolate(s + step * t) for t in range(0, 2400, 40) if 0 <= s + step * t <= g.length]; n = int(np.argmin([have.distance(p) for p in path[:61]])) if path else 0
                    first = next((i for i, p in enumerate(path) if have.distance(p) < 6), n); add = [(p.x, p.y) for p in path[1:first + 1]]; m = shapely.ops.nearest_points(have, shapely.Point(add[-1]) if add else q)[0]; add.append((m.x, m.y))
                    c = add[::-1] + c if end == 0 else c + add
            net.append(shapely.LineString(c))
    return net
def chain(gs, a, b):
    """Staten Island comes as over a hundred short pieces of both tracks: the shortest way along them from one end station to the other"""
    G = collections.defaultdict(dict); P = []
    for i, g in enumerate(gs): c = list(g.coords); P += [c[0], c[-1]]; G[2 * i][2 * i + 1] = G[2 * i + 1][2 * i] = (g.length, i)
    T = shapely.STRtree(shapely.points(P))
    for i, p in enumerate(P):
        for j in T.query(shapely.Point(p), "dwithin", 400):
            if j != i and int(j) not in G[i]: G[i][int(j)] = (1 + 3 * np.hypot(p[0] - P[j][0], p[1] - P[j][1]), None)
    near = lambda q: int(np.hypot(*(np.array(P) - q).T).argmin()); s, e = near(a), near(b); todo, best = [(0, s, None)], {}
    while e not in best:
        d, u, was = heapq.heappop(todo)
        if u in best: continue
        best[u] = was
        for v, (w, _) in G[u].items(): heapq.heappush(todo, (d + w, v, u))
    way = [e]; c = []
    while best[way[-1]] is not None: way.append(best[way[-1]])
    for u, v in zip(way, way[1:]): i = G[u][v][1]; c += [P[u], P[v]] if i is None else (lambda q: q if q[0] == P[u] else q[::-1])(list(gs[i].coords))
    return [shapely.LineString(c).simplify(1)]
AT = {s["stop_name"]: p for s, p in zip(ST, shapely.get_coordinates(local(shapely.points([[float(s["gtfs_longitude"]), float(s["gtfs_latitude"])] for s in ST])))) if s["daytime_routes"] == "SIR"}
nets = {k: chain(v, AT["St George"], AT["Tottenville"]) if GROUPS[k] == "SIR" else join(v) for k, v in sorted(by.items())}

# ---- where lines run on a viaduct
rail = gpd.read_parquet(os.path.join(C, "..", "..", "..", "nyc-zoning-poster", "cache", "osm_lines.parquet")); rail = rail[(rail.cls == "rail") & rail.brg.astype(bool) & ~rail.tun.astype(bool)]
rail = shapely.transform(np.array(rail.geometry.values), lambda c: c - ORIGIN); RT = shapely.STRtree(rail)

# ---- slots, heights, fewer corners
STEP = 60; flat = [(k, g) for k, gs in nets.items() for g in gs]; TREE = shapely.STRtree([g for _, g in flat])
def tangent(g, s): a, b = g.interpolate(max(0, s - 40)), g.interpolate(min(g.length, s + 40)); d = np.array([b.x - a.x, b.y - a.y]); return d / (np.hypot(*d) or 1)
def smooth(a, n):
    if len(a) < 3: return a
    n = min(n, len(a) // 2); p = np.pad(a, ((n, n), (0, 0)), mode="edge"); w = np.ones(2 * n + 1) / (2 * n + 1); return np.stack([np.convolve(p[:, i], w, "valid") for i in range(a.shape[1])], 1)
def thin(P, tol):
    """drop points that a straight run between two others already gives"""
    keep = np.zeros(len(P), bool); keep[[0, -1]] = True; todo = [(0, len(P) - 1)]
    while todo:
        i, j = todo.pop()
        if j - i < 2: continue
        d = P[j] - P[i]; q = P[i + 1:j] - P[i]; t = np.clip((q[:, :2] @ d[:2]) / max(1e-6, d[:2] @ d[:2]), 0, 1); e = np.linalg.norm(q - t[:, None] * d, axis=1); m = int(e.argmax())
        if e[m] > tol: keep[i + 1 + m] = True; todo += [(i, i + 1 + m), (i + 1 + m, j)]
    while True:      # and none more than 1,500 ft apart, since width follows the distance to the camera at each point
        i = np.flatnonzero(keep); far = np.flatnonzero((np.hypot(*(P[i[1:]] - P[i[:-1]])[:, :2].T) > 1500) & (np.diff(i) > 1))
        if not len(far): return P[keep]
        keep[(i[far] + i[far + 1]) // 2] = True
out, full, most = [], collections.defaultdict(list), 0
for k, g in flat:
    S = np.linspace(0, g.length, max(2, round(g.length / STEP) + 1)); X = np.array([g.interpolate(s).coords[0] for s in S]); sl, up = np.zeros((len(S), 2)), np.zeros(len(S))
    for i, s in enumerate(S):
        t = tangent(g, s); n = np.array([-t[1], t[0]]); p = shapely.Point(X[i]); probe = shapely.LineString([X[i] - n * 130, X[i] + n * 130]); at = {}
        for j in TREE.query(probe, "intersects"):
            k2, g2 = flat[j]
            if k2 == k: continue
            for q in shapely.get_parts(probe.intersection(g2)):
                q = q.centroid
                if abs(tangent(g2, g2.project(q)) @ t) > .94:
                    o = (np.array(q.coords[0]) - X[i]) @ n
                    if k2 not in at or abs(o) < abs(at[k2]): at[k2] = o
        o = sorted([(0., k)] + [(v, k2) for k2, v in at.items()]); most = max(most, len(o)); sl[i] = n * ([q[1] for q in o].index(k) - (len(o) - 1) / 2)
        up[i] = any(abs(tangent(rail[j], rail[j].project(p)) @ t) > .9 for j in RT.query(p, "dwithin", 48))
    run = np.flatnonzero(np.diff(np.r_[0, up, 0])).reshape(-1, 2)      # a street or railroad bridge the line only crosses isn't its own viaduct; nor does a short gap end one
    for (a, b), (c, _) in zip(run, run[1:]):
        if c - b < 8: up[b:c] = 1
    for a, b in np.flatnonzero(np.diff(np.r_[0, up, 0])).reshape(-1, 2):
        if b - a < 9: up[a:b] = 0
    sl = smooth(sl, 6); h = smooth(up[:, None] * 32., 2) + 2; full[k].append((X, sl, h)); P = thin(np.c_[X, sl * 60, h], 4)      # a slot counts like feet when thinning
    P[:, 2:4] /= 60; out.append([k, [int(v) for v in np.round(P * [1, 1, 100, 100, 1]).ravel()]])

# ---- stations
stops, names, far = set(), collections.defaultdict(list), []
xy = shapely.get_coordinates(local(shapely.points([[float(s["gtfs_longitude"]), float(s["gtfs_latitude"])] for s in ST])))
for s, p in zip(ST, xy):
    R = s["daytime_routes"].split(); names[s["complex_id"], s["stop_name"]].append((p, R))
    for k in sorted({group(r) for r in R}):
        d, q = min(((np.hypot(*(X - p).T).min(), (X, sl, h)) for X, sl, h in full[k]), key=lambda v: v[0]); X, sl, h = q; i = int(np.hypot(*(X - p).T).argmin()); far.append((round(d), s["stop_name"], GROUPS[k])); stops.add((*(int(v) for v in np.round(X[i])), *(int(v) for v in np.round(sl[i] * 100)), round(h[i, 0]), k))
far.sort(reverse=True); print("farthest stations from their line, ft:", far[:8])
order = "1234567ABCDEFGJLMNQRWZS"; N = []
for (_, n), v in names.items():
    x, y = np.mean([p for p, _ in v], 0); r = sorted({r for _, R in v for r in R}, key=lambda r: order.find(r[0])); N.append([n, round(x), round(y), " ".join(r)])
json.dump(dict(colors=[[g, color(g)] for g in GROUPS], lines=out, stops=sorted(stops), names=N), open(os.path.join(SITE, "subway.json"), "w", encoding="utf-8"), separators=(",", ":"), ensure_ascii=False)
print(len(out), "lines", sum(len(q[1]) // 5 for q in out), "corners,", len(ST), "stations,", len(stops), "dots,", len(N), "names, widest bundle", most, os.path.getsize(os.path.join(SITE, "subway.json")) // 1000, "KB")
print({GROUPS[k]: (len(v), round(sum(g.length for g in v) / 5280, 1)) for k, v in nets.items()}, "miles; on viaducts", {GROUPS[k]: round(100 * np.mean(np.concatenate([h[:, 0] for _, _, h in v]) > 20)) for k, v in full.items()}, "%")
