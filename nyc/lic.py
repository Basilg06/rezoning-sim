"""Bring in the finished Long Island City model (../site/data.json, ../cache/real/shapes.json and colors.json), moved to this map's origin -> cache/lic.pkl (lots, buildings, colors).
Buildings just outside it come along as plain blocks, except where Manhattan's own data covers them (Roosevelt Island)."""
import json, os, pickle, collections
import numpy as np, shapely
from base import *
R = os.path.join(HERE, "..", "cache", "real"); D = json.load(open(os.path.join(HERE, "..", "site", "data.json"))); S = json.load(open(os.path.join(R, "shapes.json"))); K = json.load(open(os.path.join(R, "colors.json"))); B = json.load(open(os.path.join(HERE, "..", "cache", "blds.json")))
A = lic(); b = A.bounds; dx, dy = round((b[0] + b[2]) / 2) - ORIGIN[0], round((b[1] + b[3]) / 2) - ORIGIN[1]; mn = shapely.affinity.translate(area("MN"), -ORIGIN[0], -ORIGIN[1]).buffer(150); near = shapely.affinity.translate(A.buffer(300), -ORIGIN[0], -ORIGIN[1]); shapely.prepare(mn); shapely.prepare(near)
xy = lambda v: np.reshape(v, (-1, 2)).astype(float) + (dx, dy)
def poly(r):
    q = shapely.Polygon(xy(r[0]), [xy(h) for h in r[1:] if len(h) > 5]); return q if q.is_valid else q.buffer(0)
L = [{**l, "r": [[v + (dx, dy)[k % 2] * 10 for k, v in enumerate(r)] for r in l["r"]]} for l in D["lots"]]; O, C2, why = [], [], collections.Counter()
for o, c in zip(S, K):
    r = [(float(q[0]), shapely.to_wkb(p)) for q in o["r"] if len(q[1]) > 5 for p in shapely.get_parts(poly(q[1:])) if p.geom_type == "Polygon" and not p.is_empty]
    if not r: why["replaced"] += 1; continue
    if o["l"] < 0 and mn.contains(shapely.from_wkb(r[0][1]).centroid): why["in Manhattan data"] += 1; continue
    w = np.array(o["w"], float).reshape(-1, 7); w[:, [0, 2]] += dx; w[:, [1, 3]] += dy; O.append(dict(b=o["b"], l=o["l"], h=o["h"], y=o["y"], g=o["g"], s=o["s"], r=r, w=np.c_[np.round(w[:, :6] * 2), w[:, 6]].astype(np.int32), t=np.zeros((0, 3, 3), np.float32))); C2.append(("%02x%02x%02x" % tuple(int(v) for v in c[:3]), c[3])); why["finished"] += 1
rng = np.random.default_rng(4); pal = ["b7a48c", "9a6f57", "a88d72", "8d7d6d", "c1b7a6", "7f6352", "a9a59c"]
for q in B:
    p = poly(q[2:]); m = p.centroid
    if p.is_empty or near.contains(m) or mn.contains(m): continue
    w = [(*u, *v, 0, q[1], 0) for h in [p.exterior, *p.interiors] for u, v in zip(h.coords, h.coords[1:])] if p.geom_type == "Polygon" else []
    if not w: continue
    O.append(dict(b=len(O), l=-1, h=q[1], y=0, g=round(p.area), s="x", r=[(float(q[1]), shapely.to_wkb(p))], w=np.round(np.array(w, float) * [2, 2, 2, 2, 2, 2, 1]).astype(np.int32), t=np.zeros((0, 3, 3), np.float32))); C2.append((pal[rng.integers(len(pal))], 1 if q[1] < 60 else 2)); why["just outside"] += 1
pickle.dump((L, O, C2), open(os.path.join(C, "lic.pkl"), "wb")); print("lots", len(L), dict(why), "moved by", dx, dy)
# the same as block files under cache/LQ, without the buildings on lots outside Long Island City: those boroughs bring their own
import shutil; shutil.rmtree(os.path.join(C, "LQ"), ignore_errors=True); BL, BS, where = collections.defaultdict(list), collections.defaultdict(list), {}
for i, l in enumerate(L): c = shapely.Polygon(np.reshape(l["r"][0], (-1, 2)) / 10).centroid; k = cell(c.x, c.y); where[i] = (k, len(BL[k])); BL[k].append(l)
for o, c in zip(O, C2):
    if o["l"] >= 0: k, n = where[o["l"]]; BS[k].append({**o, "l": n, "c": c})
for k, v in BL.items(): put("l", k, v, "LQ"); put("s", k, BS[k], "LQ"); put("r", k, [(z, np.round(shapely.get_coordinates(shapely.get_exterior_ring(shapely.from_wkb(q)))).astype(np.int32)) for o in BS[k] for z, q in o["r"]], "LQ")
print(len(BL), "blocks,", sum(map(len, BS.values())), "buildings")
