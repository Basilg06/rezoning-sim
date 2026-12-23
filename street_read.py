"""Trace street-photo pixels to the walls they show and read each building's color -> cache/real/street_PART.json
[[building index, photo id, loss, r, g, b, share, glassiness, pixels, year]]      python street_read.py PART OF      python street_read.py sheet out.jpg START"""
from pose import *
import glob
from PIL import ImageDraw
from sklearn.cluster import KMeans
from tax_read import lab

def poses():
    """tight = the skyline matched. loose = it didn't (trees, signs), so take heading and tilt from the same drive's tight photos and keep a wide margin"""
    P = [p for f in sorted(glob.glob(os.path.join(RL, "pose_[0-9]*.json"))) for p in json.load(open(f))]; seq = collections.defaultdict(list); cam = collections.defaultdict(list); out = []
    for p in P:
        p["tight"] = p["loss"] < .36 and p["hit"] > .55 and p["var"] > .035 and abs(p["dh"]) < 13
        if p["tight"]: seq[p["s"]].append((p["dh"], p["hor"], p["fov"])); cam[p["cam"]].append((p["dh"], p["hor"], p["fov"]))
    for p in P:
        if not p["tight"]:
            m = seq[p["s"]] if len(seq[p["s"]]) >= 3 else cam[p["cam"]]
            if len(m) < 3 or p["cov"] < .55: continue
            dh, hor, fov = np.median(np.array(m), 0); near = p["loss"] < .5 and abs(p["dh"] - dh) < 5 and abs(p["hor"] - hor) < .04
            if not near: p.update(a=0, sd=0, dh=float(dh), hor=float(hor), fov=float(fov))
        out.append(p)
    return out

def trace(W, p, step=4, n=320):
    """for each of n columns: visible stretches of wall as (wall number, distance, bottom row, top row, spot along the wall 0..1)"""
    h = math.radians(p["h"]); X = p["x"] + math.sin(h) * p["a"] + math.cos(h) * p["sd"]; Y = p["y"] + math.cos(h) * p["a"] - math.sin(h) * p["sd"]
    f = .5 / math.tan(math.radians(p["fov"]) / 2); xs = (np.arange(n) + .5) / n - .5; off = np.arctan(xs / f); az = h + math.radians(p["dh"]) + off
    d = np.hypot((W[:, 0] + W[:, 2]) / 2 - X, (W[:, 1] + W[:, 3]) / 2 - Y); ids = np.where(d < 700)[0]; w = W[ids]
    dx, dy = np.sin(az)[:, None], np.cos(az)[:, None]; ax, ay, ex, ey = w[:, 0] - X, w[:, 1] - Y, w[:, 2] - w[:, 0], w[:, 3] - w[:, 1]
    den = dx * ey - dy * ex; den = np.where(np.abs(den) < 1e-6, 1e-6, den); t = (ax * ey - ay * ex) / den; u = (ax * dy - ay * dx) / den; ok = (t > 4) & (u >= 0) & (u <= 1); out = []
    row = lambda z, t, c: p["hor"] - f * ((z - CAM) / t) / math.cos(off[c]) / p["asp"]
    for c in range(n):
        k = np.where(ok[c])[0]; k = k[np.argsort(t[c, k])]; seen = -9.
        for i in k[:14]:
            T = t[c, i]; lo = max((w[i, 4] - CAM) / T, seen); hi = (w[i, 5] - CAM) / T
            if hi > lo + .01:
                L = math.hypot(ex[i], ey[i]); cosi = abs(dx[c, 0] * ey[i] - dy[c, 0] * ex[i]) / L; e = min(u[c, i], 1 - u[c, i]) * L
                if w[i, 6] >= 0 and 14 < T < 300 and cosi > .22 and ((e > 3 + T * .035 / max(cosi, .3) or e > .35 * L > 8) if p["tight"] else (e > 12 + T * .07 / max(cosi, .3) and T < 160)):
                    zl, zh = max(lo * T + CAM, 11 + T * .02), hi * T + CAM - 2 - T * .02
                    if zh - zl > 5: out.append((int(ids[i]), T, row(zl, T, c), row(zh, T, c), c / n))
            seen = max(seen, hi)
    return out

def pixels(im, p, tr):
    a = np.asarray(im).astype(np.float32); H, Wd = a.shape[:2]; r, L, cov = skyline(im); top = a[:max(4, int(H * .12))]; sk = np.median(top.reshape(-1, 3), 0); gain = np.ones(3)
    if cov > .6 and sk.min() > 110 and sk.max() - sk.min() < 40: gain = np.clip(sk.mean() / sk, .86, 1.16)
    road = a[int(H * .66):int(H * .8), int(Wd * .4):int(Wd * .6)].reshape(-1, 3); rm = np.median(road, 0); ex = float(np.clip(98 / max(rm.mean(), 30), .8, 1.7)) ** .8
    a = np.clip(a * gain * ex, 0, 255); by = {}
    for w, T, lo, hi, c in tr:
        y0, y1 = int(max(0, hi) * H), int(min(1, lo) * H)
        if y1 - y0 < 8: continue
        x = int(c * Wd); s = a[y0:y1:3, x:x + 4:2].reshape(-1, 3); by.setdefault(w, []).append(s)
    return {w: np.concatenate(v) for w, v in by.items()}

def read(px):
    L = px.mean(1); sat = px.max(1) - px.min(1); green = (px[:, 1] > px[:, 0] + 3) & (px[:, 1] > px[:, 2] + 6); sky = (L > 205) & (sat < 40) | ((px[:, 2] - px[:, 0] > 30) & (L > 130))
    k = ~green & ~sky; n = len(px)
    if k.sum() < 120 or k.mean() < .35: return None
    q = px[k]; q = q[:: max(1, len(q) // 4000)]; P = lab(q); km = KMeans(5, n_init=2, random_state=0, max_iter=50).fit(P); c = km.cluster_centers_; ar = np.bincount(km.labels_, minlength=5) / len(P)
    ch = np.hypot(c[:, 1], c[:, 2]); i = int((ar * np.clip((c[:, 0] - 16) / 16, .1, 1) * (.55 + np.clip(np.where(c[:, 2] > 0, ch, 0), 0, 28) / 22)).argmax()); d = np.sqrt((((c - c[i]) * [.55, 1, 1]) ** 2).sum(1)); g = (d < 11) & (c[:, 0] > 18); rgb = np.median(q[np.isin(km.labels_, np.where(g)[0])], 0)
    if np.isnan(rgb).any(): rgb = np.median(q[km.labels_ == i], 0)
    glass = float(((P[:, 2] < -1) & (P[:, 1] < 2)).mean()); return [*[int(v) for v in rgb], round(float(ar[g].sum()), 2), round(glass, 2)], n

def job(S, W, p, detail=False):
    im = Image.open(os.path.join(RL, "street", p["id"] + ".jpg")).convert("RGB"); tr = trace(W, p); px = pixels(im, p, tr); b = {}
    for w, v in px.items(): b.setdefault(int(W[w, 6]), []).append(v)
    out = []
    for o, v in b.items():
        r = read(np.concatenate(v))
        if r: out.append([o, p["id"], p["loss"] if p["tight"] else .7, *r[0], r[1], int((p["t"] or "0")[:4])])
    return (out, im, tr) if detail else out

if __name__ == "__main__":
    S, W = load_walls(); P = poses(); t = time.time()
    if sys.argv[1] == "sheet":
        c = Image.new("RGB", (1600, 1200)); d = ImageDraw.Draw(c); print(len(P), "aligned photos")
        for n, p in enumerate(P[int(sys.argv[3])::len(P) // 12][:12]):
            out, im, tr = job(S, W, p, True); m = im.resize((400, 225)); X, Y = n % 4 * 400, n // 4 * 400; c.paste(m, (X, Y)); col = {o[0]: tuple(o[3:6]) for o in out}; top = {}
            for w, T, lo, hi, cc in tr:
                o = int(W[w, 6])
                if o in col: d.line((X + cc * 400, Y + max(0, hi) * 225, X + cc * 400, Y + min(1, lo) * 225), fill=col[o]); top.setdefault(o, []).append(cc)
            for k, (o, cs) in enumerate(sorted(top.items(), key=lambda q: -len(q[1]))[:8]): d.rectangle((X + k * 50, Y + 340, X + k * 50 + 46, Y + 390), fill=col[o])
            c.paste(im.resize((200, 112)), (X, Y + 226)); d.text((X + 210, Y + 230), f"{'T' if p['tight'] else 'L'} {p['id']} {p['loss']} dh{p['dh']}", fill="white")
        c.save(sys.argv[2]); sys.exit()
    part, of = int(sys.argv[1]), int(sys.argv[2]); out = []
    for p in P[part::of]: out += job(S, W, p)
    json.dump(out, open(os.path.join(RL, f"street_{part}.json"), "w")); print(part, len(P), len(out), round(time.time() - t), "s")
