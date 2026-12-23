"""List KartaView street photos (CC BY-SA 4.0) along every street in the study area. python street_index.py PART OF -> cache/real/kv_PART.json"""
import json, os, sys, time, collections, urllib.request, urllib.parse, geopandas as gpd, shapely, numpy as np
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); part, of = int(sys.argv[1]), int(sys.argv[2])
area = gpd.read_file(os.path.join(HERE, "cache", "area.geojson")).geometry[0]
r = gpd.read_parquet(os.path.join(HERE, "..", "nyc-zoning-poster", "cache", "osm_lines.parquet"))
r = r[r.cls.isin(["street", "secondary", "primary", "link"]) & ~r.tun.astype(bool) & r.intersects(area)]
cells = {}
for g in r.geometry.intersection(area.buffer(100)):
    for q in shapely.get_parts(g):
        if q.geom_type != "LineString": continue
        for d in np.arange(0, q.length + 1, 60): p = q.interpolate(d); cells.setdefault((round(p.x / 165), round(p.y / 165)), p)
pts = gpd.GeoSeries(list(cells.values()), crs=2263).to_crs(4326); mine = list(pts)[part::of]
def one(p):
    u = "https://api.kartaview.org/2.0/photo/?" + urllib.parse.urlencode(dict(lat=round(p.y, 6), lng=round(p.x, 6), radius=32, itemsPerPage=100, zoomLevel=18))
    for k in range(3):
        try: return json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "building-colour-lookup/1.0"}), timeout=20))["result"]["data"]
        except Exception: time.sleep(1)
    return []
t = time.time(); D = {}
with ThreadPoolExecutor(5) as ex:
    for d in ex.map(one, mine):
        for x in d: D[x["id"]] = {k: x.get(k) for k in ("id", "lat", "lng", "matchLat", "matchLng", "heading", "shotDate", "width", "height", "sequenceId", "sequenceIndex", "imageLthUrl", "gpsAccuracy", "wayId")}
json.dump(list(D.values()), open(os.path.join(HERE, "cache", "real", f"kv_{part}.json"), "w"))
print(part, len(pts), "points", len(D), "photos", collections.Counter(x["width"] for x in D.values()), collections.Counter(x["shotDate"][:4] for x in D.values() if x["shotDate"]), round(time.time() - t), "s")
