"""Shared settings. Local coordinates are feet from ORIGIN (EPSG:2263), one origin for the whole city. BORO picks a borough: BORO=BK python lots.py"""
import json, os, pickle
from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED
import geopandas as gpd, shapely
HERE = os.path.dirname(os.path.abspath(__file__)); C = os.path.join(HERE, "cache"); SITE = os.path.join(HERE, "site")
ORIGIN = (990000, 220000); CODES = dict(MN="1", BX="2", BK="3", QN="4", SI="5"); BORO = os.environ.get("BORO", "MN"); CODE = CODES[BORO]; CB = os.path.join(C, BORO)
LIC = ["QN0201", "QN0105", "QN0161", "QN0261"]
def area(b=BORO):
    """land of one borough, from the neighborhood map"""
    p = os.path.join(C, b, "area.geojson")
    if not os.path.exists(p):
        h = json.load(open(os.path.join(HERE, "..", "..", "hoods.json"))); g = shapely.union_all([shapely.Polygon(r[0], r[1:]).buffer(0) for q in h["hoods"] if q["id"].startswith(b) for r in q["p"]])
        gpd.GeoSeries([g], crs=4326).to_crs(2263).to_file(p, driver="GeoJSON")
    return gpd.read_file(p).set_crs(2263, allow_override=True).geometry[0]
def lic(): return gpd.read_file(os.path.join(HERE, "..", "cache", "area.geojson")).geometry[0]
def city(): return shapely.union_all([area(b) for b in CODES])
CELL = 2048; cell = lambda x, y: (int(x // CELL), int(y // CELL))
"""Work is kept in one small file per 2,048 ft block, so no step ever holds a whole borough: BORO/l lots, BORO/s shapes, BORO/r roof outlines for the photo's shadows"""
def put(kind, c, v, b=None):
    d = os.path.join(C, b or BORO, kind); os.makedirs(d, exist_ok=True); pickle.dump(v, open(os.path.join(d, f"{c[0]}_{c[1]}.pkl"), "wb"), protocol=5)
def get_(kind, c, b=None):
    p = os.path.join(C, b or BORO, kind, f"{c[0]}_{c[1]}.pkl"); return pickle.load(open(p, "rb")) if os.path.exists(p) else []
def cells(kind, b=None):
    d = os.path.join(C, b or BORO, kind); return sorted(tuple(int(v) for v in f[:-4].split("_")) for f in os.listdir(d)) if os.path.isdir(d) else []
def spread(fn, jobs, n=8, init=None, args=()):
    """run fn over a generator of jobs on n cores, making only a few jobs ahead of time so memory stays low"""
    jobs = iter(jobs); live = set()
    with ProcessPoolExecutor(n, initializer=init, initargs=args) as ex:
        while True:
            while len(live) < n * 2:
                j = next(jobs, None)
                if j is None: break
                live.add(ex.submit(fn, j))
            if not live: return
            done, live = wait(live, return_when=FIRST_COMPLETED)
            for f in done: yield f.result()
def lic_lots():
    """tax lots of Long Island City, which keep their finished, hand-checked version"""
    p = os.path.join(C, "lic.pkl"); return {l["b"] for l in pickle.load(open(p, "rb"))[0]}
