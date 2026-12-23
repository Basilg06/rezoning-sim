"""Download the indexed KartaView photos (CC BY-SA 4.0) to cache/real/street. Kept locally only to read wall colors from; none go on the page."""
import json, os, glob, time, urllib.request, collections
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); RL = os.path.join(HERE, "cache", "real"); OUT = os.path.join(RL, "street"); os.makedirs(OUT, exist_ok=True)
D = {}
for f in glob.glob(os.path.join(RL, "kv_[0-9].json")):
    for x in json.load(open(f)): D[x["id"]] = x
use = [x for x in D.values() if x["width"] not in ("2592", "1944") and x["heading"]]      # those two sizes come from a camera whose files the server can't return
json.dump(use, open(os.path.join(RL, "kv_use.json"), "w")); print(len(D), "indexed", len(use), "to fetch", collections.Counter(x["width"] + "x" + x["height"] for x in use), flush=True)
def one(x):
    p = os.path.join(OUT, x["id"] + ".jpg")
    if os.path.exists(p): return 1
    for k in range(2):
        try:
            d = urllib.request.urlopen(urllib.request.Request(x["imageLthUrl"], headers={"User-Agent": "building-colour-lookup/1.0"}), timeout=15).read()
            open(p, "wb").write(d); return 1
        except Exception: time.sleep(1)
    return 0
t = time.time(); n = 0
with ThreadPoolExecutor(6) as ex:
    for i, k in enumerate(ex.map(one, use)):
        n += k
        if i % 400 == 0: print(i, n, round(time.time() - t), "s", flush=True)
print("done", n, "of", len(use), round(time.time() - t), "s")
