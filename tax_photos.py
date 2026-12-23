"""Download the city's 1980s tax photos (Municipal Archives, via 80s.nyc), one per lot with a building older than the photos, to cache/real/tax.
Kept locally only to read wall colors from (non-commercial use needs no license); none go on the page."""
import json, os, time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(HERE, "cache", "real", "tax"); os.makedirs(OUT, exist_ok=True)
L = [str(l["b"]) for l in json.load(open(os.path.join(HERE, "site", "data.json")))["lots"] if l["y"] and l["y"] < 1988 and l["ba"] > 300]
def one(b):
    p = os.path.join(OUT, b + ".jpg")
    if os.path.exists(p): return 1
    for k in range(3):
        try: d = urllib.request.urlopen(urllib.request.Request(f"https://80snyc.bdon.org/photos/{b[0]}/{b[1:6]}/{b[6:]}.jpg", headers={"User-Agent": "building-colour-lookup/1.0"}), timeout=15).read(); open(p, "wb").write(d); return 1
        except urllib.error.HTTPError as e:
            if e.code == 404: return 0
        except Exception: pass
        time.sleep(1 + k)
    return 0
t = time.time(); n = 0
with ThreadPoolExecutor(6) as ex:
    for i, k in enumerate(ex.map(one, L)):
        n += k
        if i % 500 == 0: print(i, n, round(time.time() - t), "s", flush=True)
print("done", n, "of", len(L), round(time.time() - t), "s")
