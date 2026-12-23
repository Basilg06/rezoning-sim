"""Download one borough's lots, footprints, 3D model, map parts and material records, or the aerial photo of the whole city.   BORO=BK python fetch.py lots|buildings|model|parts|filed, python fetch.py aerial 16|17|18|19"""
import sys, os, json, time, math, glob, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
import geopandas as gpd, shapely
from base import *
A = area(); W = gpd.GeoSeries([A], crs=2263).to_crs(4326).geometry[0].bounds; t0 = time.time(); k = sys.argv[1]
def get(url, data=None):
    for i in range(6):
        try: return json.load(urllib.request.urlopen(urllib.request.Request(url, data=data), timeout=120))
        except Exception as e: err = e; time.sleep(3 * (i + 1))
    raise SystemExit(f"download failed: {url} {err}")
if k == "lots":
    F = "BBL,Address,ZoneDist1,ZoneDist2,Overlay1,SPDist1,BldgClass,LandUse,LotArea,BldgArea,NumFloors,UnitsRes,ResidFAR,CommFAR,FacilFAR,AffResFAR,ManuFAR,YearBuilt,HistDist,Landmark,Version"
    U = "https://services5.arcgis.com/GfwWNkhOj9bNBqoJ/arcgis/rest/services/MAPPLUTO/FeatureServer/0/query"; w = f"Borough='{BORO}'"
    n = get(U, urllib.parse.urlencode(dict(where=w, returnCountOnly="true", f="json")).encode())["count"]
    def page(o): return get(U, urllib.parse.urlencode(dict(where=w, outSR=2263, outFields=F, orderByFields="BBL", resultOffset=o, resultRecordCount=1000, f="geojson")).encode())["features"]
    with ThreadPoolExecutor(6) as ex: L = [q for p in ex.map(page, range(0, n, 1000)) for q in p]
    assert len(L) == n == len({q["properties"]["BBL"] for q in L}), (n, len(L)); json.dump(L, open(os.path.join(CB, "lots.json"), "w")); print("lots", n, round(time.time() - t0), "s")
elif k == "buildings":
    U = "https://data.cityofnewyork.us/resource/5zhs-2jue.json?"; S = "the_geom,bin,mappluto_bbl,base_bbl,height_roof,ground_elevation,feature_code,construction_year"; w = f"starts_with(base_bbl,'{CODE}')"
    n = int(get(U + urllib.parse.urlencode({"$select": "count(*)", "$where": w}))[0]["count"])
    def page(o): return get(U + urllib.parse.urlencode({"$where": w, "$limit": 5000, "$offset": o, "$order": "objectid", "$select": S}))
    with ThreadPoolExecutor(4) as ex: B = [q for p in ex.map(page, range(0, n, 5000)) for q in p]
    assert len(B) == n; json.dump(B, open(os.path.join(CB, "buildings.json"), "w")); print("buildings", n, round(time.time() - t0), "s")
elif k == "model":
    import zipread, pyogrio, pandas as pd
    Z = "https://maps.nyc.gov/download/3dmodel/DA_WISE_Multipatch.zip"; z = zipread.opn(Z); M = os.path.join(C, "mp"); os.makedirs(M, exist_ok=True)
    def save(z, i):
        q = i.filename.split("/"); p = os.path.join(M, *(q[1:] or q)); assert ".." not in i.filename; os.makedirs(os.path.dirname(p), exist_ok=True)
        if not (os.path.exists(p) and os.path.getsize(p) == i.file_size): open(p, "wb").write(z.read(i))
    for i in z.infolist():
        if "DeliveryArea." in i.filename: save(z, i)
    d = gpd.read_file(os.path.join(M, "DeliveryArea.shp")).to_crs(2263); c = [q for q in d.columns if q != "geometry"]; d = d[d.intersects(A.buffer(-50))]; print(d[c].to_string())
    ids = sorted(int(v) for v in d.DELIVERY_A); print("areas", ids)
    def pull(n):
        z = zipread.opn(Z); [save(z, i) for i in z.infolist() if f"/DA{n}_" in i.filename and not i.is_dir()]; return n
    with ThreadPoolExecutor(5) as ex: list(ex.map(pull, ids))
    g = pd.concat([pyogrio.read_dataframe(glob.glob(os.path.join(M, f"DA{n}_*"))[0], bbox=A.bounds) for n in ids]).drop_duplicates("DOITT_ID"); g = g[g.intersects(A.buffer(300))]
    g.to_parquet(os.path.join(CB, "mp.parquet")); print("model", len(g), "buildings", shapely.get_num_coordinates(g.geometry.values).sum(), "corners", round(time.time() - t0), "s")
elif k == "parts":
    import pyarrow.dataset as ds, pyarrow.fs as fs, pyarrow.compute as pc, pyarrow.parquet as pq
    s = fs.S3FileSystem(anonymous=True, region="us-west-2")
    for n in ("building_part", "building"):
        d = ds.dataset(f"overturemaps-us-west-2/release/2026-12-16.0/theme=buildings/type={n}/", filesystem=s, format="parquet"); f = lambda *q: pc.field("bbox", *q)
        T = d.to_table(filter=(f("xmin") > W[0]) & (f("xmax") < W[2]) & (f("ymin") > W[1]) & (f("ymax") < W[3]), columns=["id", "geometry", "height", "min_height", "num_floors", "facade_color", "facade_material"]); pq.write_table(T, os.path.join(CB, f"ov_{n}.parquet")); print(n, T.num_rows, round(time.time() - t0), "s", flush=True)
elif k == "filed":      # wall materials on record: landmark reports and facade inspections
    for n, u, c in (("lpc", "gpmc-yuvp", "bin,bbl,mat_prim,mat_sec,style_prim,date_low"), ("fisp", "xubg-57si", "bin,block,lot,exterior_wall_material_s_,filing_date")):
        U = f"https://data.cityofnewyork.us/resource/{u}.json?"; w = f"bin >= '{CODE}000001' and bin <= '{CODE}999999'"; Q = []
        while True:
            p = get(U + urllib.parse.urlencode({"$select": c, "$where": w, "$limit": 50000, "$offset": len(Q), "$order": ":id"})); Q += p
            if len(p) < 50000: break
        json.dump(Q, open(os.path.join(CB, n + ".json"), "w")); print(n, len(Q), round(time.time() - t0), "s")
elif k == "aerial":
    z = int(sys.argv[2]); OUT = os.path.join(C, "aerial", str(z)); os.makedirs(OUT, exist_ok=True); U = "https://tiles.arcgis.com/tiles/yG5s3afENB5iO9fj/arcgis/rest/services/NYC_Orthos_2024/MapServer/tile/{}/{}/{}"
    A = city(); g = shapely.union_all([area("MN"), lic()]).buffer(200).simplify(30) if z == 19 else A.buffer(200).simplify(30) if z == 18 else A.buffer(4500).simplify(200) if z >= 17 else A.envelope.buffer(14000, join_style=2)
    m = gpd.GeoSeries([g], crs=2263).to_crs(3857).geometry[0]; R = 20037508.342787; s = 2 * R / 2 ** z; b = m.bounds; shapely.prepare(m)
    todo = [(x, y) for x in range(int((b[0] + R) / s), int((b[2] + R) / s) + 1) for y in range(int((R - b[3]) / s), int((R - b[1]) / s) + 1) if m.intersects(shapely.box(x * s - R, R - (y + 1) * s, (x + 1) * s - R, R - y * s))]
    def one(t):
        p = os.path.join(OUT, f"{t[0]}_{t[1]}.jpg")
        if os.path.exists(p): return os.path.getsize(p)
        for k in range(4):
            try: d = urllib.request.urlopen(U.format(z, t[1], t[0]), timeout=20).read(); open(p, "wb").write(d); return len(d)
            except urllib.error.HTTPError as e:
                if e.code == 404: return 0                      # outside the city's photo
                err = e; time.sleep(k + 1)
            except Exception as e: err = e; time.sleep(k + 1)
        print("missing", t, err); return 0
    with ThreadPoolExecutor(16) as ex: q = list(ex.map(one, todo))
    print("aerial", z, len(todo), "tiles,", sum(v == 0 for v in q), "outside", round(sum(q) / 1e6, 1), "MB", round(time.time() - t0), "s")
