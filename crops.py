"""For each tall building with no reading, find the aligned street photos that show the most of it and crop them -> contact sheets to look at. python crops.py OUTDIR"""
from street_read import *
from concurrent.futures import ProcessPoolExecutor
S, W = load_walls(); C = json.load(open(os.path.join(RL, "colors.json"))); LT = json.load(open(os.path.join(HERE, "site", "data.json")))["lots"]
want = {i for i, o in enumerate(S) if o["h"] > 95 and C[i][4] in "gn" and o["l"] >= 0}
def look(p):
    h = math.radians(p["h"] + p["dh"]); X = p["x"] + math.sin(math.radians(p["h"])) * p["a"] + math.cos(math.radians(p["h"])) * p["sd"]; Y = p["y"] + math.cos(math.radians(p["h"])) * p["a"] - math.sin(math.radians(p["h"])) * p["sd"]
    f = .5 / math.tan(math.radians(p["fov"]) / 2); n = 160; xs = (np.arange(n) + .5) / n - .5; off = np.arctan(xs / f); az = h + off; d = np.hypot(W[:, 0] - X, W[:, 1] - Y); w = W[d < 1700]
    dx, dy = np.sin(az)[:, None], np.cos(az)[:, None]; ax, ay, ex, ey = w[:, 0] - X, w[:, 1] - Y, w[:, 2] - w[:, 0], w[:, 3] - w[:, 1]; den = dx * ey - dy * ex; den = np.where(np.abs(den) < 1e-6, 1e-6, den); t = (ax * ey - ay * ex) / den; u = (ax * dy - ay * dx) / den; ok = (t > 4) & (u >= 0) & (u <= 1); got = {}
    for c in range(n):
        k = np.where(ok[c])[0]; k = k[np.argsort(t[c, k])]; seen = -9.
        for i in k[:60]:
            T = t[c, i]; hi = (w[i, 5] - CAM) / T; lo = max(seen, (w[i, 4] - CAM) / T)
            if hi > lo and int(w[i, 6]) in want:
                r0, r1 = p["hor"] - f * hi / math.cos(off[c]) / p["asp"], p["hor"] - f * lo / math.cos(off[c]) / p["asp"]; r0, r1 = max(0, r0), min(1, r1)
                if r1 - r0 > .04: got.setdefault(int(w[i, 6]), []).append((c / n, r0, r1))
            seen = max(seen, hi)
    return [(b, sum(r1 - r0 for _, r0, r1 in v) / n * (1 if p["loss"] < .28 else .6), p["id"], min(c for c, _, _ in v), max(c for c, _, _ in v), min(r for _, r, _ in v), max(r for _, _, r in v), p["t"][:4], p["loss"]) for b, v in got.items()]
if __name__ == "__main__":
    P = [p for p in poses() if p["tight"]]; best = {}
    with ProcessPoolExecutor(14) as ex:
        for r in ex.map(look, P, chunksize=8):
            for q in r:
                if S[q[0]]["y"] <= int(q[7]) or S[q[0]]["y"] < 2018: best.setdefault(q[0], []).append(q)
    best = {b: sorted(v, key=lambda q: -q[1])[0] for b, v in best.items()}; best = {b: v for b, v in best.items() if v[1] > .004}; print(len(P), "photos;", len(best), "of", len(want), "tall buildings seen")
    ids = sorted(best, key=lambda b: -S[b]["h"]); CW, CH = 196, 210
    for s in range(0, len(ids), 40):
        c = Image.new("RGB", (8 * CW, 5 * (CH + 14))); d = ImageDraw.Draw(c)
        for k, b in enumerate(ids[s:s + 40]):
            _, _, pid, x0, x1, y0, y1, yr, loss = best[b]; im = Image.open(os.path.join(RL, "street", pid + ".jpg")).convert("RGB"); w, h = im.size; m = .05; bx = (max(0, x0 - m) * w, max(0, y0 - m) * h, min(1, x1 + m) * w, min(1, y1 + .02) * h); im = im.crop([int(v) for v in bx]); q = ImageDraw.Draw(im); q.rectangle(((x0 - max(0, x0 - m)) * w, (y0 - max(0, y0 - m)) * h, (x1 - max(0, x0 - m)) * w, (y1 - max(0, y0 - m)) * h), outline=(255, 0, 0)); im.thumbnail((CW - 3, CH)); X, Y = k % 8 * CW, k // 8 * (CH + 14); c.paste(im, (X, Y + 13)); d.text((X + 1, Y + 1), f"{b} {S[b]['h']:.0f}ft {LT[S[b]['l']]['a'][:16]}", fill="yellow")
        c.save(os.path.join(sys.argv[1], f"crops{s // 40}.jpg"), quality=88)
