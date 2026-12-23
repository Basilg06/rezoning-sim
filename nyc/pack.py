"""Cut the city into square blocks the page can load on its own -> site/t/LEVEL/X_Y.bin (buildings), site/l/X_Y.json (lots), site/index.json, site/addr.txt

Levels: 0 = 2,048 ft blocks with everything, 1 = 4,096, 2 = 8,192, 3 = 16,384 ft; each step up drops walls and roofs too small to see from that far.
Wall colors are estimates: the map's tags, then the material filed with the city (landmark reports, facade inspections), then what is usual for the building's age and kind.
.bin: uint32 header length, JSON header, then arrays (see `order`), each starting on a multiple of 4. Coordinates are half feet from the block's centre."""
import colorsys, json, os, re, time, pickle, collections, math, shutil, gzip
from concurrent.futures import ProcessPoolExecutor
import numpy as np, shapely, pyarrow.parquet as pq
from base import *
SIZE = [2048, 4096, 8192, 16384]; WALL = [0, 130, 700, 2400]; ROOF = [0, 90, 550, 1800]
P = dict(red="8f5140 96604a 7f4a3c a0614c 874f40", brown="6b4a3c 75523f 6e5145 7a5647", stone="cbbfa6 bdb29c c7bda9 b5aa96 c2b59b", buff="b99b74 c2a67e b08f69 ab8c6b", white="d3ccbc c9c1b0 cfc6b4", iron="d6d0c2 c3bcae bfb8a6 a19a8c", glass="7f9aa8 8ea6b0 6f8794 5f7480 86a3a8", concrete="a8a49b b4aea2 99968e", metal="8d9294 7b8184 a3a7a7",
    new="b9b2a6 8f5b47 a7a9a8 6f7376 c9c2b4 7a5a4c b39a7c 56585b", mid="a8674f c9bfae 9d5f4b b89f80 c4b8a4 8d5a48", old="96604a a9825f 8a6b54 b39f84 7f5444 a86f52", work="a3917a 9a9a96 8d6652 b8b1a3 7d8184"); P = {k: v.split() for k, v in P.items()}
def mat(m):
    m = m.lower()
    for keys, k in ((("glass",), "glass"), (("brownstone",), "brown"), (("buff", "tan ", "yellow", "beige", "light brick", "roman"), "buff"), (("white", "stucco", "terra cotta"), "white"), (("cast iron", "iron"), "iron"), (("limestone", "marble", "granite", "stone"), "stone"), (("brick",), "red"), (("concrete",), "concrete"), (("steel", "metal"), "metal")):
        if any(q in m for q in keys) and "iron-spot" not in m: return k
def css(c):
    c = (c or "").strip().lower(); n = dict(brown="8a5a3c", red="9c4a38", white="dddad2", gray="9a9a98", grey="9a9a98", beige="d6c7a6", tan="c8ae86", black="38383a", yellow="d9b85c", blue="6d8fae", green="6f8f70", silver="b9bdc0", brick="9c5a42"); c = n.get(c, c.lstrip("#")); 
    if len(c) != 6 or any(q not in "0123456789abcdef" for q in c): return None
    h, s, v = colorsys.rgb_to_hsv(*(k / 255 for k in bytes.fromhex(c))); return "%02x%02x%02x" % tuple(round(k * 255) for k in colorsys.hsv_to_rgb(h, min(s, .42), min(max(v, .2), .88)))      # tags like "red" or "yellow" are names, not paint samples
def style(o, q, y, main):
    lu = q["lu"] if q else ""; h, g = o["h"], o["g"]
    if q and not main and g < 900 or lu in ("10", "11", "09") and h < 25: return 4
    if lu in ("06", "07"): return 4 if h < 24 else 3 if y < 1985 else 7
    if lu == "05": return (4 if h < 20 and g > 3000 else 3 if y < 1950 and h > 35 else 2 if y < 1950 else 8 if y < 2000 else 7) if h < 260 or y < 1950 else 2 if y < 1958 else 7 if y < 1978 else 5
    if lu == "08": return 2 if y < 1970 else 7
    if lu == "01": return 0 if y < 1945 or g < 1100 else 1
    if h > 150: return 2 if y < 1995 else 6
    if h > 60: return 2 if y < 2003 else 7
    return 1 if y < 2003 else 7
def colors(S, L):
    lpc = {int(float(x["bin"])): x.get("mat_prim") or "" for x in json.load(open(os.path.join(C, "lpc.json"))) if x.get("bin")}; fisp = {}
    for x in sorted(json.load(open(os.path.join(C, "fisp.json"))), key=lambda x: x.get("filing_date") or ""):
        m = (x.get("exterior_wall_material_s_") or "").lower()
        if m and str(x.get("bin") or "").isdigit(): fisp[int(x["bin"])] = m
    big = {}; tag = {}; F = [shapely.union_all(shapely.from_wkb([q for _, q in o["r"]])) for o in S]; T = shapely.STRtree(F); from pyproj import Transformer; tr = Transformer.from_crs(4326, 2263, always_xy=True)
    for i, o in enumerate(S):
        if o["l"] >= 0 and (o["l"] not in big or o["g"] * o["h"] > S[big[o["l"]]]["g"] * S[big[o["l"]]]["h"]): big[o["l"]] = i
    for f in ("ov_building.parquet", "ov_building_part.parquet"):
        for x in pq.read_table(os.path.join(C, f)).to_pylist():
            c = css(x["facade_color"]); m = x["facade_material"]
            if not c and not m: continue
            g = shapely.transform(shapely.from_wkb(x["geometry"]), lambda a: np.c_[tr.transform(a[:, 0], a[:, 1])] - ORIGIN).buffer(0)
            for i in T.query(g, "intersects"):
                a = F[i].intersection(g).area * (x["height"] or 5)
                if a > .25 * F[i].area * 5 and F[i].intersection(g).area > .5 * min(g.area, F[i].area) and a > tag.get(int(i), (0,))[0]: tag[int(i)] = (a, c, m)
    src = collections.Counter(); out = []
    for i, o in enumerate(S):
        q = L[o["l"]] if o["l"] >= 0 else None; y = max(o["y"], q["y"] if q else 0); st = style(o, q, y, not q or big.get(o["l"]) == i); r = np.array(o["w"][0][:2]) if len(o["w"]) else (0, 0); blk = (q["b"] // 10000 if q else int(r[0]) // 400); pick = lambda k, near=3: P[k][(blk * 7 + o["b"] % near * 3 + (o["l"] // 3)) % len(P[k])]; t = tag.get(i); m = None
        if t and t[1]: c, s = t[1], "map"
        else:
            for v, s in ((t[2] if t else "", "map"), (lpc.get(o["b"], ""), "landmark file"), (fisp.get(o["b"], ""), "facade filing")):
                m = mat(v) if v else None
                if m: break
            if m: c = pick(m)
            else: k = "work" if q and q["lu"] in ("06", "07", "10") else "glass" if st == 5 else "stone" if o["h"] > 180 and y < 1945 else "old" if y < 1940 else "mid" if y < 1985 else "new"; c, s = pick(k), "usual"
        if m == "glass" and o["h"] > 60: st = 5 if y > 1950 else st
        if m == "iron" and st < 3: st = 3
        src[s] += 1; out.append((c, st))
    print("colors", dict(src)); return out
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
def tile(job):
    lv, x, y, rows = job; s = SIZE[lv]; O = np.array([(x + .5) * s * 2, (y + .5) * s * 2]).astype(int); W, Bw, Br, V, I, lot, prop, H = [], [0], [0], [], [], [], [], []; nv = 0
    for o, col, st, q, sh in rows:
        w = o["w"]; L = np.hypot(w[:, 2] - w[:, 0], w[:, 3] - w[:, 1]) / 2; hh = (w[:, 5] - w[:, 4]) / 2; k = L * hh >= WALL[lv]
        if lv > 1 and o["h"] < (30 if lv == 2 else 55) and o["g"] < (1500 if lv == 2 else 12000): continue
        if lv: w = w[k]
        v, i, A = sh
        if lv:
            kv, ki = [], []; a0 = b0 = 0
            for c, t, a in A:
                if a >= ROOF[lv]: ki.append(i[b0:b0 + t] - a0 + sum(map(len, kv))); kv.append(v[a0:a0 + c])
                a0 += c; b0 += t
            v, i = (np.concatenate(kv), np.concatenate(ki)) if kv else (v[:0], i[:0])
        if not len(w) and not len(v): continue
        w = w.copy(); lo, hi = w[:, 4].copy(), w[:, 5]; z0, z1 = lo / 2, hi / 2; blank = w[:, 6] > 0
        if o["h"] > 100 and st >= 5: blank[:] = False
        blank &= ~((o["h"] > 150) & (z1 > 90)); blank |= ((z1 - z0 < 16) & (z0 > 18)) | (z1 - z0 < 5); w[:, 4] += 20000 * blank; w[:, [0, 2]] -= O[0]; w[:, [1, 3]] -= O[1]; W.append(w[:, :6]); v = v.copy(); v[:, 0] -= O[0]; v[:, 1] -= O[1]; V.append(v); I.append(i + nv); nv += len(v)
        fl = q["f"] if q else 0; fh = o["h"] / fl if fl and 8 <= o["h"] / fl <= 22 else (10 if st in (0, 1, 2, 5, 6, 7) else 14); fh = min(max(fh, 8.8), 20)
        if o["h"] < 60 and o["h"] < fh * 1.4: fh = min(max(9, o["h"]), 25)
        lot.append(o["l"] + 1); prop.append([*bytes.fromhex(col), st, round(fh * 10), 1 if q and q["lu"] in ("04", "05") and o["h"] > 14 else 0, (o["b"] * 97 + o["l"]) % 251, 0]); H.append(round(o["h"] * 2)); Bw.append(Bw[-1] + len(w)); Br.append(nv)
    if not lot: return None
    W = np.concatenate(W); V = np.concatenate(V); I = np.concatenate(I); assert max(np.abs(W[:, :4]).max(), np.abs(V[:, :2]).max()) < 32767
    big = nv > 65535; arr = dict(lot=np.array(lot, "<u4"), prop=np.array(prop, "u1"), h=np.array(H, "<u2"), bw=np.array(Bw, "<u4"), br=np.array(Br, "<u4"), wall=W.astype("<i2"), vert=V.astype("<i2"), idx=I.astype("<u4" if big else "<u2"))
    lo = [int(min(W[:, [0, 2]].min(initial=0), V[:, 0].min(initial=0))), int(min(W[:, [1, 3]].min(initial=0), V[:, 1].min(initial=0)))]; hi = [int(max(W[:, [0, 2]].max(initial=0), V[:, 0].max(initial=0))), int(max(W[:, [1, 3]].max(initial=0), V[:, 1].max(initial=0))), int(max(H))]
    head = json.dumps(dict(box=lo + hi, n={k: int(a.size) for k, a in arr.items()}, big=int(big)), separators=(",", ":")).encode(); head += b" " * (-len(head) % 4); out = [np.uint32(len(head)).tobytes(), head]
    for a in arr.values(): b = a.tobytes(); out.append(b + b"\0" * (-len(b) % 4))
    d = b"".join(out); p = os.path.join(SITE, "t", str(lv), f"{x}_{y}.bin"); open(p, "wb").write(d); return [lv, x, y, len(d), len(W), len(I), len(lot), [round(v / 2) for v in lo + hi], len(gzip.compress(d, 6))]
if __name__ == "__main__":
    t0 = time.time(); L = pickle.load(open(os.path.join(C, "lots.pkl"), "rb")); S = pickle.load(open(os.path.join(C, "shapes.pkl"), "rb")); col = colors(S, L); L2, S2, c2 = pickle.load(open(os.path.join(C, "lic.pkl"), "rb"))
    for o in S2: o["l"] += len(L) if o["l"] >= 0 else 0
    L += L2; S += S2; col += c2; print(round(time.time() - t0), "s", flush=True)
    for k in range(4): shutil.rmtree(os.path.join(SITE, "t", str(k)), ignore_errors=True); os.makedirs(os.path.join(SITE, "t", str(k)))
    shutil.rmtree(os.path.join(SITE, "l"), ignore_errors=True); os.makedirs(os.path.join(SITE, "l"))
    # number lots block by block, so a block's lots are one run of numbers
    at = [tuple(int(v // 2048) for v in shapely.Polygon(np.reshape(l["r"][0], (-1, 2)) / 10).centroid.coords[0]) for l in L]; order = sorted(range(len(L)), key=lambda i: (at[i], L[i]["b"])); new = {o: n for n, o in enumerate(order)}; lots = []; run = collections.OrderedDict()
    for o in order: run.setdefault(at[o], []).append(L[o])
    top = collections.Counter()
    for o in S: top[o["l"]] = max(top[o["l"]], round(o["h"]))
    for i, l in enumerate(L): l["h"] = top[i]; l["a"] = re.sub(r"(\d)(St|Nd|Rd|Th)\b", lambda m: m[1] + m[2].lower(), l["a"]); l.pop("c", None)
    n = lb = 0
    for (x, y), ls in run.items():
        d = json.dumps(ls, separators=(",", ":")).encode(); open(os.path.join(SITE, "l", f"{x}_{y}.json"), "wb").write(d); lots.append([x, y, n, len(ls)]); n += len(ls); lb += len(d)
    with open(os.path.join(SITE, "addr.txt"), "w", encoding="utf-8", newline="") as f: f.write("\n".join(L[o]["a"] for o in order))
    with open(os.path.join(SITE, "bbl.txt"), "w", newline="") as f: f.write("\n".join(str(L[o]["b"]) for o in order))
    for o in S: o["l"] = new[o["l"]] if o["l"] >= 0 else -1
    Lq = [L[o] for o in order]
    with ProcessPoolExecutor(18) as ex:
        sh = list(ex.map(shape, S, chunksize=200)); print("cut roofs", round(time.time() - t0), "s", flush=True); J = collections.defaultdict(list)
        for o, (c, st), k in zip(S, col, sh):
            m = np.concatenate([o["w"][:, :2], k[0][:, :2]]).mean(0) / 2 if len(o["w"]) or len(k[0]) else None
            if m is None: continue
            q = Lq[o["l"]] if o["l"] >= 0 else None; q = dict(f=q["f"], lu=q["lu"]) if q else None
            for lv in range(4): J[lv, int(m[0] // SIZE[lv]), int(m[1] // SIZE[lv])].append((o, c, st, q, k))
        T = [t for t in ex.map(tile, sorted(((*k, v) for k, v in J.items()), key=lambda j: -len(j[3]))) if t]
    M = json.load(open(os.path.join(C, "lines.json"))); b = shapely.affinity.translate(area(), -ORIGIN[0], -ORIGIN[1]).bounds; from pyproj import Transformer; tr = Transformer.from_crs(2263, 4326, always_xy=True); c0, cE, cN = tr.transform(*ORIGIN), tr.transform(ORIGIN[0] + 1000, ORIGIN[1]), tr.transform(ORIGIN[0], ORIGIN[1] + 1000)
    H = json.load(open(os.path.join(HERE, "..", "..", "hoods.json")))["hoods"]; fwd = Transformer.from_crs(4326, 2263, always_xy=True); hoods = []
    for q in H:
        if (q["id"].startswith(BORO) or q["id"] in LIC) and q["id"] != "QN0261": g = max((shapely.Polygon(k[0]) for k in q["p"]), key=lambda k: k.area).representative_point(); a = fwd.transform(g.x, g.y); hoods.append([q["n"].split("-")[0].split(" (")[0], round(a[0] - ORIGIN[0]), round(a[1] - ORIGIN[1])])
    json.dump(dict(v=M["v"], hoods=hoods, ll=[c0[0], c0[1], 1000 / (cE[0] - c0[0]), 1000 / (cN[1] - c0[1])], size=SIZE, box=[round(v) for v in b], tiles=[t[:3] + [t[7], t[3]] for t in sorted(T)], lots=lots, rail=M["rail"], road=M["road"], streets=M["streets"]), open(os.path.join(SITE, "index.json"), "w"), separators=(",", ":"))
    for lv in range(4): q = [t for t in T if t[0] == lv]; print("level", lv, len(q), "blocks", round(sum(t[3] for t in q) / 1e6, 1), "MB,", round(sum(t[8] for t in q) / 1e6, 1), "zipped; biggest", round(max(t[3] for t in q) / 1e3), "KB; walls", sum(t[4] for t in q), "triangles", sum(t[5] for t in q), "buildings", sum(t[6] for t in q))
    print("lots", n, round(lb / 1e6, 1), "MB; index", os.path.getsize(os.path.join(SITE, "index.json")) // 1000, "KB", round(time.time() - t0), "s")
