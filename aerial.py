"""Download the city's 2024 aerial photo (true ortho) tiles for the study area into cache/real/aerial. python aerial.py 19|17"""
import sys, os, math, time, urllib.request, geopandas as gpd, shapely
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); Z = int(sys.argv[1]); OUT = os.path.join(HERE, "cache", "real", "aerial", str(Z)); os.makedirs(OUT, exist_ok=True)
U = "https://tiles.arcgis.com/tiles/yG5s3afENB5iO9fj/arcgis/rest/services/NYC_Orthos_2024/MapServer/tile/{}/{}/{}"
area = gpd.read_file(os.path.join(HERE, "cache", "area.geojson")).set_crs(2263, allow_override=True)
g = area.geometry.buffer(330) if Z == 19 else area.envelope.buffer(1300, join_style=2)
m = g.to_crs(3857).geometry[0]; R = 20037508.342787; s = 2 * R / 2 ** Z; b = m.bounds
todo = [(x, y) for x in range(int((b[0] + R) / s), int((b[2] + R) / s) + 1) for y in range(int((R - b[3]) / s), int((R - b[1]) / s) + 1)
        if m.intersects(shapely.box(x * s - R, R - (y + 1) * s, (x + 1) * s - R, R - y * s))]
def one(t):
    p = os.path.join(OUT, f"{t[0]}_{t[1]}.jpg")
    if os.path.exists(p): return 0
    for k in range(4):
        try: d = urllib.request.urlopen(U.format(Z, t[1], t[0]), timeout=20).read(); open(p, "wb").write(d); return len(d)
        except Exception as e: err = e; time.sleep(.5 * (k + 1))
    print("missing", t, err); return 0
t0 = time.time()
with ThreadPoolExecutor(16) as ex: n = sum(ex.map(one, todo))
print(Z, len(todo), "tiles", round(n / 1e6, 1), "MB", round(time.time() - t0), "s")
