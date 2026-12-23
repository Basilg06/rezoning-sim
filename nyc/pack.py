"""Cut the city into square blocks the page can load on its own -> site/t/LEVEL/X_Y.bin (buildings), site/l/X_Y.bin (lots), site/index.json.   python pack.py

Levels: 0 = 2,048 ft blocks with everything, 1 = 4,096, 2 = 8,192, 3 = 16,384 ft; each step up drops walls and roofs too small to see from that far.
Two passes, each one small job per block so memory stays low: first every 2,048 ft block of lots and buildings is colored and thinned for each level (cache/pack), then each level's blocks are put together from those.
Wall colors are estimates: the map's tags, then the material filed with the city (landmark reports, facade inspections), then what is usual for the building's class, age and kind.
.bin files are gzipped. Buildings: uint32 header length, JSON header, then arrays (see `arr`), each starting on a multiple of 4; coordinates are half feet from the block's centre. Lots: JSON."""
import colorsys, json, os, re, time, collections, shutil, gzip, pickle
import numpy as np, shapely, pyarrow.parquet as pq
from base import *
SIZE = [2048, 4096, 8192, 16384]; WALL = [0, 130, 700, 2400]; ROOF = [0, 90, 550, 1800]; SMALL = [(0, 0), (0, 0), (38, 1500), (60, 12000)]; TMP = os.path.join(C, "pack"); ALL = [b for b in os.environ.get("ONLY", "MN,BX,BK,QN,SI,LQ").split(",") if cells("l", b)]; INFO = {}
P = dict(red="8f5140 96604a 7f4a3c a0614c 874f40", brown="6b4a3c 75523f 6e5145 7a5647", stone="cbbfa6 bdb29c c7bda9 b5aa96 c2b59b", buff="b99b74 c2a67e b08f69 ab8c6b", white="d3ccbc c9c1b0 cfc6b4", iron="d6d0c2 c3bcae bfb8a6 a19a8c", glass="7f9aa8 8ea6b0 6f8794 5f7480 86a3a8", concrete="a8a49b b4aea2 99968e", metal="8d9294 7b8184 a3a7a7",
    new="b9b2a6 8f5b47 a7a9a8 6f7376 c9c2b4 7a5a4c b39a7c 56585b", mid="a8674f c9bfae 9d5f4b b89f80 c4b8a4 8d5a48", old="96604a a9825f 8a6b54 b39f84 7f5444 a86f52", side="dcd9cf e4e1d8 cfd3d3 b9c3c8 c9c2ae d8cba6 a9b5a5 bcae9b 9fa9b0 e9e6de c4b79c d3d6d0", house="96604a a86f52 b08a6a 8f5b47 a4775c c2a67e 9d5f4b 8a6b54", work="a3917a 9a9a96 8d6652 b8b1a3 7d8184"); P = {k: v.split() for k, v in P.items()}
def mat(m):
    m = m.lower()
    for keys, k in ((("glass",), "glass"), (("brownstone",), "brown"), (("buff", "tan ", "yellow", "beige", "light brick", "roman"), "buff"), (("white", "stucco", "terra cotta"), "white"), (("cast iron", "iron"), "iron"), (("limestone", "marble", "granite", "stone"), "stone"), (("brick",), "red"), (("concrete",), "concrete"), (("steel", "metal"), "metal")):
        if any(q in m for q in keys) and "iron-spot" not in m: return k
def css(c):
    c = (c or "").strip().lower(); n = dict(brown="8a5a3c", red="9c4a38", white="dddad2", gray="9a9a98", grey="9a9a98", beige="d6c7a6", tan="c8ae86", black="38383a", yellow="d9b85c", blue="6d8fae", green="6f8f70", silver="b9bdc0", brick="9c5a42"); c = n.get(c, c.lstrip("#")); 
    if len(c) != 6 or any(q not in "0123456789abcdef" for q in c): return None
    h, s, v = colorsys.rgb_to_hsv(*(k / 255 for k in bytes.fromhex(c))); return "%02x%02x%02x" % tuple(round(k * 255) for k in colorsys.hsv_to_rgb(h, min(s, .42), min(max(v, .2), .88)))      # tags like "red" or "yellow" are names, not paint samples
SIDING = dict(A0=80, A1=72, A2=62, A3=45, A4=5, A5=22, A6=95, A7=20, A8=50, A9=62, B1=6, B2=92, B3=74, B9=55, C0=48, C2=20, C3=25, S0=30, S1=30, S2=25)
def frame(o, q):
    """wood-frame house with siding? From the city's building class, whose names say brick or frame for two-family houses; for the other classes the shares are my guesses"""
    return bool(q) and q.get("bc") in SIDING and o["h"] < 48 and (q["b"] * 7919 + 13) % 100 < SIDING[q["bc"]]
def style(o, q, y, main):
    lu = q["lu"] if q else ""; h, g = o["h"], o["g"]
    if q and not main and g < 900 or lu in ("10", "11", "09") and h < 25: return 4
    if lu in ("06", "07"): return 4 if h < 24 else 3 if y < 1985 else 7
    if lu == "05": return (4 if h < 20 and g > 3000 else 3 if y < 1950 and h > 35 else 2 if y < 1950 else 8 if y < 2000 else 7) if h < 260 or y < 1950 else 2 if y < 1958 else 7 if y < 1978 else 5
    if lu == "08": return 2 if y < 1970 else 7
    if frame(o, q): return 9
    if lu == "01": return 0 if y < 1945 or g < 1100 else 1
    if h > 150: return 2 if y < 1995 else 6
    if h > 60: return 2 if y < 2003 else 7
    return 1 if y < 2003 else 7
def colors(S, L, tags):
    lpc, fisp = INFO["lpc"], INFO["fisp"]; big = {}; tag = {}; F = [shapely.union_all(shapely.from_wkb([q for _, q in o["r"]])) for o in S]; T = shapely.STRtree(F)
    for i, o in enumerate(S):
        if o["l"] >= 0 and (o["l"] not in big or o["g"] * o["h"] > S[big[o["l"]]]["g"] * S[big[o["l"]]]["h"]): big[o["l"]] = i
    for g, h, c, m in tags:
        g = shapely.from_wkb(g)
        for i in T.query(g, "intersects"):
            a = F[i].intersection(g).area * h
            if a > .25 * F[i].area * 5 and F[i].intersection(g).area > .5 * min(g.area, F[i].area) and a > tag.get(int(i), (0,))[0]: tag[int(i)] = (a, c, m)
    src = collections.Counter(); out = []
    for i, o in enumerate(S):
        if "c" in o: out.append(o["c"]); src["Long Island City"] += 1; continue
        q = L[o["l"]] if o["l"] >= 0 else None; y = max(o["y"], q["y"] if q else 0); st = style(o, q, y, not q or big.get(o["l"]) == i); r = np.array(o["w"][0][:2]) if len(o["w"]) else (0, 0); blk = (q["b"] // 10000 if q else int(r[0]) // 400); pick = lambda k, near=3: P[k][(blk * 7 + o["b"] % near * 3 + ((q["b"] if q else 0) // 3)) % len(P[k])]; t = tag.get(i); m = None
        if t and t[1]: c, s = t[1], "map"
        else:
            for v, s in ((t[2] if t else "", "map"), (lpc.get(o["b"], ""), "landmark file"), (fisp.get(o["b"], ""), "facade filing")):
                m = mat(v) if v else None
                if m: break
            if m: c = pick(m)
            elif st == 9: c, s = P["side"][(q["b"] * 31 + q["b"] // 10000) % len(P["side"])], "usual"
            else: k = "work" if q and q["lu"] in ("06", "07", "10") else "glass" if st == 5 else "stone" if o["h"] > 180 and y < 1945 else "house" if st in (0, 1) and q and q.get("bc", "")[:1] in ("A", "B") else "old" if y < 1940 else "mid" if y < 1985 else "new"; c, s = pick(k), "usual"
        if m == "glass" and o["h"] > 60: st = 5 if y > 1950 else st
        if m == "iron" and st < 3: st = 3
        if st == 9 and m in ("red", "buff", "stone", "brown"): st = 0
        src[s] += 1; out.append((c, st))
    return out, src
def h2(v): return np.round(np.asarray(v, float) * 2).astype(int)
def shape(o):
    """triangles for one building: roof corners [x, y, z, normal code] half feet, corner numbers, and the size of the roof piece each belongs to"""
    V, I, A = [], [], []; n = 0
    for z, q in o["r"]:
        q = shapely.from_wkb(q); a = q.area
        if a < 6: continue
        try: t = shapely.get_parts(shapely.constrained_delaunay_triangles(q))
        except shapely.errors.GEOSException: t = np.array([k for k in shapely.get_parts(shapely.delaunay_triangles(q)) if q.buffer(.1).contains(k.centroid)])      # an outline that touches itself
        if not len(t): continue
        c = shapely.get_coordinates(t).reshape(-1, 4, 2)[:, :3].reshape(-1, 2); u, inv = np.unique(h2(c), axis=0, return_inverse=True); inv = inv.reshape(-1, 3); p = u[inv]; cr = (p[:, 1, 0] - p[:, 0, 0]) * (p[:, 2, 1] - p[:, 0, 1]) - (p[:, 1, 1] - p[:, 0, 1]) * (p[:, 2, 0] - p[:, 0, 0]); inv[cr < 0] = inv[cr < 0][:, ::-1]; inv = inv[cr != 0]
        V.append(np.c_[u, np.full(len(u), int(h2(z))), np.zeros(len(u), int)]); I.append(inv + n); n += len(u); A.append((len(u), len(inv), a))
    for t in o["t"]:
        k = np.cross(t[1] - t[0], t[2] - t[0]); a = np.linalg.norm(k)
        if a < 1: continue
        if k[2] < 0: t = t[::-1]; k = -k
        k = k / a; code = (int(round(k[0] * 120)) + 128) * 256 + int(round(k[1] * 120)) + 128 - 32768; V.append(np.c_[h2(t), np.full(3, code)]); I.append(np.array([[0, 1, 2]]) + n); n += 3; A.append((3, 1, a / 2 * 2))
    return (np.concatenate(V), np.concatenate(I), A) if V else (np.zeros((0, 4), int), np.zeros((0, 3), int), [])
def pre(info): INFO.update(info)
def block(job):
    """first pass: one 2,048 ft block of lots -> its lot file, and its buildings thinned for each level"""
    at, i0, tags, skip = job; L, S = [], []
    for b in ALL:
        ls = get_("l", at, b); ix = {}
        for k, l in enumerate(ls):
            if b in ("QN", "BK") and l["b"] in skip: continue
            ix[k] = len(L); L.append(l)
        for o in get_("s", at, b): o["l"] = ix.get(o["l"], -1); S.append(o)
    order = sorted(range(len(L)), key=lambda i: L[i]["b"]); new = {o: n for n, o in enumerate(order)}; L = [L[o] for o in order]; top = collections.Counter()
    for o in S: o["l"] = new.get(o["l"], -1); top[o["l"]] = max(top[o["l"]], round(o["h"]))
    col, src = colors(S, L, tags); lb = 0
    if L:
        out = []
        for i, l in enumerate(L): q = {**l, "h": top[i], "a": re.sub(r"(\d)(St|Nd|Rd|Th)\b", lambda m: m[1] + m[2].lower(), l["a"])}; [q.pop(k, None) for k in ("bc", "ga", "rf", "af", "cf", "ff", "z2")]; out.append(q)
        d = gzip.compress(json.dumps(out, separators=(",", ":")).encode(), 7, mtime=0); lb = len(d); open(os.path.join(SITE, "l", f"{at[0]}_{at[1]}.bin"), "wb").write(d)
    R = [collections.defaultdict(list) for _ in SIZE]
    for o, (c, st) in zip(S, col):
        w = o["w"]; v, idx, A = shape(o); m = np.concatenate([w[:, :2], v[:, :2]]).mean(0) / 2 if len(w) or len(v) else None
        if m is None: continue
        q = L[o["l"]] if o["l"] >= 0 else None; ln = np.hypot(w[:, 2] - w[:, 0], w[:, 3] - w[:, 1]) / 2; w = w.copy(); z0, z1 = w[:, 4] / 2, w[:, 5] / 2; size = ln * (z1 - z0); blank = w[:, 6] > 0
        if o["h"] > 100 and st in (5, 6, 7, 8): blank[:] = False
        blank &= ~((o["h"] > 150) & (z1 > 90)); blank |= ((z1 - z0 < 16) & (z0 > 18)) | (z1 - z0 < 5); w[:, 4] += 20000 * blank; w = w[:, :6]
        fl = q["f"] if q else 0; fh = o["h"] / fl if fl and 8 <= o["h"] / fl <= 22 else (10 if st in (0, 1, 2, 5, 6, 7, 9) else 14); fh = min(max(fh, 8.8), 20)
        if o["h"] < 60 and o["h"] < fh * 1.4: fh = min(max(9, o["h"]), 25)
        prop = [*bytes.fromhex(c), st, round(fh * 10), 1 if q and q["lu"] in ("04", "05") and o["h"] > 14 else 0, (o["b"] * 97 + (q["b"] if q else 0)) % 251, 0]
        for lv in range(4):
            if o["h"] < SMALL[lv][0] and o["g"] < SMALL[lv][1]: continue
            u, t, k = (w, v, idx) if not lv else (w[size >= WALL[lv]], v[:0], idx[:0])
            if lv:
                kv, ki, a0, b0, n = [], [], 0, 0, 0
                for nc, nt, a in A:
                    if a >= ROOF[lv]: ki.append(idx[b0:b0 + nt] - a0 + n); kv.append(v[a0:a0 + nc]); n += nc
                    a0 += nc; b0 += nt
                if kv: t, k = np.concatenate(kv), np.concatenate(ki)
            if len(u) or len(t): R[lv][int(m[0] // SIZE[lv]), int(m[1] // SIZE[lv])].append((u, t, k, i0 + o["l"] + 1 if o["l"] >= 0 else 0, prop, round(o["h"] * 2)))
    for lv, r in enumerate(R):
        if r: pickle.dump({t: (np.concatenate([q[0] for q in b]), np.concatenate([q[1] for q in b]), np.concatenate([q[2] for q in b]), [len(q[0]) for q in b], [len(q[1]) for q in b], [len(q[2]) for q in b], [q[3] for q in b], [q[4] for q in b], [q[5] for q in b]) for t, b in r.items()}, open(os.path.join(TMP, str(lv), f"{at[0]}_{at[1]}.pkl"), "wb"), protocol=5)
    return at, [list(r) for r in R], lb, src
def tile(job):
    """second pass: one block of one level, from the blocks of lots that have a building in it"""
    lv, x, y, src = job; s = SIZE[lv]; O = np.array([(x + .5) * s * 2, (y + .5) * s * 2]).astype(int); W, V, I, nw, nr, lot, prop, H = [], [], [], [], [], [], [], []; nv = 0
    for c in src:
        w, v, i, a, b, t, l, p, h = pickle.load(open(os.path.join(TMP, str(lv), f"{c[0]}_{c[1]}.pkl"), "rb"))[x, y]; off = np.repeat(nv + np.r_[0, np.cumsum(b)[:-1]].astype(int), t); I.append(i + off[:, None]); nv += len(v); W.append(w); V.append(v); nw += a; nr += b; lot += l; prop += p; H += h
    W, V, I = np.concatenate(W), np.concatenate(V), np.concatenate(I); W[:, [0, 2]] -= O[0]; W[:, [1, 3]] -= O[1]; V[:, 0] -= O[0]; V[:, 1] -= O[1]; assert max(np.abs(W[:, :4]).max(initial=0), np.abs(V[:, :2]).max(initial=0)) < 32767, job[:3]
    big = nv > 65535; arr = dict(lot=np.array(lot, "<u4"), prop=np.array(prop, "u1"), h=np.array(H, "<u2"), bw=np.r_[0, np.cumsum(nw)].astype("<u4"), br=np.r_[0, np.cumsum(nr)].astype("<u4"), wall=W.astype("<i2"), vert=V.astype("<i2"), idx=I.astype("<u4" if big else "<u2"))
    lo = [int(min(W[:, [0, 2]].min(initial=0), V[:, 0].min(initial=0))), int(min(W[:, [1, 3]].min(initial=0), V[:, 1].min(initial=0)))]; hi = [int(max(W[:, [0, 2]].max(initial=0), V[:, 0].max(initial=0))), int(max(W[:, [1, 3]].max(initial=0), V[:, 1].max(initial=0))), int(max(H))]
    head = json.dumps(dict(box=lo + hi, n={k: int(a.size) for k, a in arr.items()}, big=int(big)), separators=(",", ":")).encode(); head += b" " * (-len(head) % 4); out = [np.uint32(len(head)).tobytes(), head]
    for a in arr.values(): b = a.tobytes(); out.append(b + b"\0" * (-len(b) % 4))
    d = b"".join(out); z = gzip.compress(d, 7, mtime=0); open(os.path.join(SITE, "t", str(lv), f"{x}_{y}.bin"), "wb").write(z); return [lv, x, y, len(d), len(W), len(I), len(lot), [round(v / 2) for v in lo + hi], len(z)]
def tagged(b):
    """map outlines that carry a facade color or material"""
    from pyproj import Transformer
    tr = Transformer.from_crs(4326, 2263, always_xy=True); out = []
    for f in ("ov_building.parquet", "ov_building_part.parquet"):
        p = os.path.join(C, b, f)
        if not os.path.exists(p): continue
        for x in pq.read_table(p, columns=["geometry", "height", "facade_color", "facade_material"], filters=(pc.field("facade_color").is_valid() | pc.field("facade_material").is_valid())).to_pylist():
            c = css(x["facade_color"])
            if c or x["facade_material"]: out.append((shapely.transform(shapely.from_wkb(x["geometry"]), lambda a: np.c_[tr.transform(a[:, 0], a[:, 1])] - ORIGIN).buffer(0), x["height"] or 5, c, x["facade_material"]))
    return out
def poly(tr):
    """longitude and latitude to feet as a cubic, so the page needs no map library: within a foot anywhere in the city"""
    g = np.array([(a, b) for a in np.linspace(-74.27, -73.69, 24) for b in np.linspace(40.48, 40.93, 24)]); xy = np.c_[tr.transform(g[:, 0], g[:, 1])] - ORIGIN; u, v = g[:, 0] + 74, g[:, 1] - 40.7; M = np.stack([u ** i * v ** j for i in range(4) for j in range(4 - i)], 1); K = np.linalg.lstsq(M, xy, rcond=None)[0]; print("map fit is within", round(float(np.abs(M @ K - xy).max()), 2), "ft"); return [[float("%.9g" % k) for k in c] for c in K.T]
if __name__ == "__main__":
    import pyarrow.compute as pc
    from pyproj import Transformer
    for b in ALL: assert cells("s", b) and set(cells("l", b)) <= set(cells("s", b)), b + " has lots but not all of its buildings: run shapes.py"
    t0 = time.time(); skip = lic_lots(); num = {}; at = sorted({c for b in ALL for k in "ls" for c in cells(k, b)}); lots = []; n = 0; print(ALL, len(at), "blocks", flush=True)
    for c in at:
        k = sum(1 for b in ALL for l in get_("l", c, b) if not (b in ("QN", "BK") and l["b"] in skip)); num[c] = n; n += k
        if k: lots.append([*c, num[c], k])
    lpc, fisp = {}, {}
    for b in ALL:
        if b == "LQ": continue
        lpc |= {int(float(x["bin"])): x.get("mat_prim") or "" for x in json.load(open(os.path.join(C, b, "lpc.json"))) if x.get("bin")}
        for x in sorted(json.load(open(os.path.join(C, b, "fisp.json"))), key=lambda x: x.get("filing_date") or ""):
            m = (x.get("exterior_wall_material_s_") or "").lower()
            if m and str(x.get("bin") or "").isdigit(): fisp[int(x["bin"])] = m
    tg = [t for b in ALL for t in tagged(b)]; tT = shapely.STRtree([t[0] for t in tg]); tW = [(shapely.to_wkb(t[0]), *t[1:]) for t in tg]; print(n, "lots,", len(tg), "outlines with a facade color or material", round(time.time() - t0), "s", flush=True)
    for d in ("t", "l"): shutil.rmtree(os.path.join(SITE, d), ignore_errors=True)
    shutil.rmtree(TMP, ignore_errors=True); [os.makedirs(os.path.join(q, str(k))) for k in range(4) for q in (TMP, os.path.join(SITE, "t"))]; os.makedirs(os.path.join(SITE, "l")); J = collections.defaultdict(list); lb = 0; src = collections.Counter()
    jobs = ((c, num[c], [tW[i] for i in tT.query(shapely.box(c[0] * CELL - 900, c[1] * CELL - 900, (c[0] + 1) * CELL + 900, (c[1] + 1) * CELL + 900))], skip) for c in at)
    for c, R, b, s in spread(block, jobs, 8, pre, (dict(lpc=lpc, fisp=fisp),)):
        lb += b; src += s
        for lv, r in enumerate(R):
            for t in r: J[(lv, *t)].append(c)
    print("colors", dict(src), "lots", round(lb / 1e6, 1), "MB", round(time.time() - t0), "s", flush=True)
    T = sorted(spread(tile, ((*k, sorted(v)) for k, v in sorted(J.items(), key=lambda q: -q[0][0])), 6))
    M = json.load(open(os.path.join(C, "lines.json"))); fwd = Transformer.from_crs(4326, 2263, always_xy=True); hoods = []; whole_ = ("Bedford-Stuyvesant", "Co-op City")
    for q in json.load(open(os.path.join(HERE, "..", "..", "hoods.json")))["hoods"]:
        if q["id"] == "QN0261" or q["id"][:2] not in ALL and q["id"] not in LIC: continue
        g = max((shapely.Polygon(k[0]) for k in q["p"]), key=lambda k: k.area).representative_point(); a = fwd.transform(g.x, g.y); hoods.append([next((w for w in whole_ if q["n"].startswith(w)), q["n"].split("-")[0].split(" (")[0]), round(a[0] - ORIGIN[0]), round(a[1] - ORIGIN[1])])
    names = dict(MN="Manhattan", BX="The Bronx", BK="Brooklyn", QN="Queens", SI="Staten Island"); boros = []
    for b in CODES:
        if b in ALL: q = area(b).buffer(-2500); q = max(shapely.get_parts(q), key=lambda k: k.area).centroid; boros.append([names[b], round(q.x - ORIGIN[0]), round(q.y - ORIGIN[1])])
    json.dump(dict(v="26v3", boros=boros, hoods=hoods, ll=poly(fwd), size=SIZE, tiles=[t[:3] + [t[7], t[3]] for t in T], lots=lots, rail=M["rail"], road=M["road"], streets=M["streets"]), open(os.path.join(SITE, "index.json"), "w", encoding="utf-8"), separators=(",", ":"), ensure_ascii=False)
    for lv in range(4): q = [t for t in T if t[0] == lv]; print("level", lv, len(q), "blocks", round(sum(t[3] for t in q) / 1e6, 1), "MB,", round(sum(t[8] for t in q) / 1e6, 1), "zipped; biggest", round(max(t[3] for t in q) / 1e3), "KB; walls", sum(t[4] for t in q), "triangles", sum(t[5] for t in q), "buildings", sum(t[6] for t in q))
    for f in ("addr.txt", "bbl.txt"):
        if os.path.exists(os.path.join(SITE, f)): os.remove(os.path.join(SITE, f))      # search now asks the city's address service
    shutil.rmtree(TMP); print("index", os.path.getsize(os.path.join(SITE, "index.json")) // 1000, "KB", round(time.time() - t0), "s")
