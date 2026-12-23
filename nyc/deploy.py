"""Upload nyc/site/ to Cloudflare (Worker "basil-rezone", custom domain rezone.basil.place; settings in ../wrangler.jsonc).
Uses the wrangler login from `npx wrangler login`.   python deploy.py "what changed" """
import json, os, shutil, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); SITE = os.path.join(HERE, "site")
n = big = total = 0; odd = []
for d, _, fs in os.walk(SITE):
    for f in fs:
        z = os.path.getsize(os.path.join(d, f)); n += 1; total += z; big = max(big, z)
        if f.startswith("_") or not f.endswith((".html", ".js", ".json", ".bin", ".webp")): odd.append(f)
print(n, "files,", round(total / 1e6), "MB, biggest", round(big / 1e6, 1), "MB")
# Cloudflare's free plan allows 20,000 files of up to 25 MiB each
if n > 20000 or big > 25 * 2 ** 20 or odd: sys.exit(f"not uploaded: {n} files, biggest {big} bytes, unexpected files {odd[:5]}")
I = json.load(open(os.path.join(SITE, "index.json"), encoding="utf-8")); gone = [t[:3] for t in I["tiles"] if not os.path.exists(os.path.join(SITE, "t", str(t[0]), f"{t[1]}_{t[2]}.bin"))] + [b[:2] for b in I["lots"] if not os.path.exists(os.path.join(SITE, "l", f"{b[0]}_{b[1]}.bin"))]
if gone or "@@" in open(os.path.join(SITE, "index.html"), encoding="utf-8").read(): sys.exit(f"not uploaded: missing blocks {gone[:5]} or unfinished text")
if "check" in sys.argv: sys.exit()
r = subprocess.run([shutil.which("npx") or shutil.which("npx.cmd"), "--yes", "wrangler@4", "deploy", "--message", sys.argv[1] if len(sys.argv) > 1 else "Update"], cwd=os.path.dirname(HERE))
if r.returncode: sys.exit(f"upload failed (exit {r.returncode}); if it says you aren't signed in, run: npx wrangler login")
print("live at https://rezone.basil.place")
