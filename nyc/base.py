"""Shared settings. Local coordinates are feet from ORIGIN (EPSG:2263), one origin for the whole city."""
import json, os
import geopandas as gpd, shapely
HERE = os.path.dirname(os.path.abspath(__file__)); C = os.path.join(HERE, "cache"); SITE = os.path.join(HERE, "site")
ORIGIN = (990000, 220000); BORO, CODE = "MN", "1"
LIC = ["QN0201", "QN0105", "QN0161", "QN0261"]
def manhattan():
    p = os.path.join(C, "area.geojson")
    if not os.path.exists(p):
        h = json.load(open(os.path.join(HERE, "..", "..", "hoods.json"))); g = shapely.union_all([shapely.Polygon(r[0], r[1:]).buffer(0) for q in h["hoods"] if q["id"].startswith(BORO) for r in q["p"]])
        gpd.GeoSeries([g], crs=4326).to_crs(2263).to_file(p, driver="GeoJSON")
    return gpd.read_file(p).set_crs(2263, allow_override=True).geometry[0]
def lic(): return gpd.read_file(os.path.join(HERE, "..", "cache", "area.geojson")).geometry[0]
def area(): return shapely.union_all([manhattan(), lic()])
