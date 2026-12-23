"""Download MapPLUTO lots and city building footprints for the LIC study area into cache/ (EPSG:2263 feet)."""
import json, os, time, urllib.parse, urllib.request
import geopandas as gpd, shapely
from shapely.geometry import Polygon, shape
HERE = os.path.dirname(os.path.abspath(__file__)); C = os.path.join(HERE, "cache")
NTAS = ["QN0201", "QN0105", "QN0161", "QN0261"]
hoods = json.load(open(os.path.join(HERE, "..", "hoods.json")))
area = shapely.union_all([Polygon(r[0], r[1:]) for h in hoods["hoods"] if h["id"] in NTAS for r in h["p"]]).buffer(0)
gpd.GeoSeries([area], crs=4326).to_crs(2263).to_file(os.path.join(C, "area.geojson"), driver="GeoJSON")

def get(url, data=None):
    for i in range(5):
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(url, data=data), timeout=120))
        except Exception as e:
            print("retry", e); time.sleep(3 * (i + 1))
    raise SystemExit("download failed: " + url)

x0, y0, x1, y1 = area.bounds
F = "BBL,Address,ZoneDist1,ZoneDist2,Overlay1,SPDist1,SplitZone,TrnstZone,MIHOption1,BldgClass,LandUse,LotArea,BldgArea,ResArea,NumFloors,UnitsRes,LotFront,LotDepth,BuiltFAR,ResidFAR,CommFAR,FacilFAR,AffResFAR,ManuFAR,YearBuilt,HistDist,Landmark,LotType,OwnerType,Version"
base = "https://services5.arcgis.com/GfwWNkhOj9bNBqoJ/arcgis/rest/services/MAPPLUTO/FeatureServer/0/query"
feats, off = [], 0
while True:
    q = dict(where="1=1", geometry=f"{x0},{y0},{x1},{y1}", geometryType="esriGeometryEnvelope", inSR=4326, outSR=2263,
             spatialRel="esriSpatialRelIntersects", outFields=F, orderByFields="BBL", resultOffset=off, resultRecordCount=1000, f="geojson")
    d = get(base, urllib.parse.urlencode(q).encode())
    if "features" not in d: raise SystemExit(str(d)[:500])
    feats += d["features"]; off += len(d["features"])
    if len(d["features"]) < 1000 and not d.get("exceededTransferLimit") and not d.get("properties", {}).get("exceededTransferLimit"): break
json.dump(feats, open(os.path.join(C, "lots.json"), "w")); print("lots", len(feats))

out, off = [], 0
w = f"within_box(the_geom,{y1},{x0},{y0},{x1})"
while True:
    q = {"$where": w, "$limit": 5000, "$offset": off, "$order": "objectid",
         "$select": "the_geom,bin,mappluto_bbl,base_bbl,height_roof,ground_elevation,feature_code,construction_year,last_status_type"}
    d = get("https://data.cityofnewyork.us/resource/5zhs-2jue.json?" + urllib.parse.urlencode(q))
    out += d; off += len(d)
    if len(d) < 5000: break
json.dump(out, open(os.path.join(C, "buildings.json"), "w")); print("buildings", len(out))
