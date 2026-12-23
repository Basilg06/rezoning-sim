"""Read each lot's wall color from its 1980s tax photo -> cache/real/tax_colors.json {bbl: [r,g,b, share, confidence]}
python tax_read.py            python tax_read.py sheet out.jpg START   (contact sheet: photo with the color it read)"""
import json, os, sys, glob, time
import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import label, gaussian_filter
from sklearn.cluster import KMeans
from concurrent.futures import ProcessPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); RL = os.path.join(HERE, "cache", "real")

def lab(rgb):
    c = np.asarray(rgb, float) / 255; c = np.where(c > .04045, ((c + .055) / 1.055) ** 2.4, c / 12.92); X = c @ np.array([[.4124, .2126, .0193], [.3576, .7152, .1192], [.1805, .0722, .9505]]) / np.array([.9505, 1, 1.089])
    f = np.where(X > .008856, np.cbrt(X), 7.787 * X + 16 / 116); return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)

def read(path):
    im = Image.open(path).convert("RGB"); W, H = im.size
    if H < 300: return None
    a = np.asarray(im).astype(np.float32); a = a[:int(H * .70)]; L = a.mean(-1)
    rows = np.where(np.percentile(L, 75, 1) > 48)[0]; cols = np.where(np.percentile(L[rows[0]:] if len(rows) else L, 80, 0) > 48)[0]
    if len(rows) < 60 or len(cols) < 60: return None
    a = a[rows[0] + 12:rows[-1] - 2, cols[0] + 9:cols[-1] - 9]; a = np.stack([gaussian_filter(a[..., k], 1.2) for k in range(3)], -1)[::2, ::2]
    h, w = a.shape[:2]
    if h < 30 or w < 30: return None
    L = a.mean(-1); sat = a.max(-1) - a.min(-1); blue = a[..., 2] - a[..., 0]; T = max(4, h // 14); band = L[:T]
    hi = max(135, np.percentile(band, 80) - 34); sky = ((L > hi) & (sat < 64) & (blue > -24)) | ((blue > 16) & (L > 88) & (a[..., 1] > a[..., 0] - 6))
    lb, n = label(sky); cnt = np.bincount(lb[:T].ravel(), minlength=n + 1); keep = [q for q in range(1, n + 1) if cnt[q] > T * w * .03]; sky = np.isin(lb, keep) if keep else np.zeros_like(sky)
    gain = np.ones(3); s = sky.mean(); near = np.zeros_like(sky)
    if s > .04:
        m = np.median(a[sky], 0)
        if m.min() > 140: gain = np.clip(m[1] * np.array([1., .995, .985]) / m, .8, 1.2)      # an overcast sky is close to neutral, so use it to undo the tint of the film
        near = (np.abs(a - m).max(-1) < 16) & (np.arange(h)[:, None] < h * .6) & (sky.mean(0) > .02)          # bits of sky cut off by wires and trees
        m2 = np.where(sky.any(0), h - 1 - np.argmax(sky[::-1], 0), 0); near &= np.arange(h)[:, None] < m2[None] + 25
    sky = sky | near; a = np.clip(a * gain ** np.clip(a.mean(-1, keepdims=True) / 215, .12, 1), 0, 255); green = (a[..., 1] > a[..., 0] + 4) & (a[..., 1] > a[..., 2] + 4)
    top = np.median(np.where(sky.any(0), h - 1 - np.argmax(sky[::-1], 0), 0)[w // 4:3 * w // 4 + 1]); base = min(h, int(top + (h - top) * .68))      # skip the pavement and parked cars
    below = np.arange(h)[:, None] > base
    x = np.linspace(-1, 1, w)[None]; wide = w > 200; wt = (np.exp(-(x / (.55 if wide else .9)) ** 2) * np.ones((h, 1))) 
    ok = ~sky & ~green & ~below & (L > 24)
    if ok.mean() < .06: return None
    P = lab(a[ok]); w_ = wt[ok]; km = KMeans(6, n_init=2, random_state=0, max_iter=60).fit(P[::3], sample_weight=w_[::3]); c = km.cluster_centers_; k = km.predict(P); ar = np.bincount(k, w_, 6) / w_.sum()
    sc = ar * np.clip((c[:, 0] - 14) / 16, .15, 1)                                  # very dark clusters are windows, shadow and cars
    i = int(sc.argmax()); d = np.sqrt((((c - c[i]) * [.6, 1, 1]) ** 2).sum(1)); g = (d < 13) & (c[:, 0] > 18); rgb = np.median(a[ok][np.isin(k, np.where(g)[0])], 0)
    return [*[int(v) for v in rgb], round(float(ar[g].sum()), 2), round(float(min(1, ok.mean() * 1.6) * ar[g].sum()), 2)]
def job(p):
    try: return os.path.basename(p)[:-4], read(p)
    except Exception as e: return os.path.basename(p)[:-4], None
if __name__ == "__main__":
    F = sorted(glob.glob(os.path.join(RL, "tax", "*.jpg")))
    if len(sys.argv) > 1:
        F = F[int(sys.argv[3])::len(F) // 24][:24]; c = Image.new("RGB", (1600, 1000), "white"); d = ImageDraw.Draw(c)
        with ProcessPoolExecutor(12) as ex:
            for n, (b, r) in enumerate(ex.map(job, F)):
                m = Image.open(F[n]).convert("RGB"); m = m.crop((0, 0, m.size[0], int(m.size[1] * .75))); m.thumbnail((200, 250)); X, Y = n % 8 * 200, n // 8 * 330; c.paste(m, (X, Y))
                if r: d.rectangle((X, Y + 255, X + 195, Y + 320), fill=tuple(r[:3])); d.text((X + 4, Y + 240), f"{b[1:]} {r[3]} {r[4]}", fill="black")
        c.save(sys.argv[2]); sys.exit()
    t = time.time()
    with ProcessPoolExecutor(18) as ex: D = {b: r for b, r in ex.map(job, F, chunksize=20) if r}
    json.dump(D, open(os.path.join(RL, "tax_colors.json"), "w")); print(len(F), "photos", len(D), "read", round(time.time() - t), "s")
