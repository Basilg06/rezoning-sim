// node rules_test.cjs : loads rules.js and gen.js as the page does, and tries every district on a few made-up lots
const fs = require("fs"), vm = require("vm"), path = require("path"), S = path.join(__dirname, "..", "site"), rd = f => fs.readFileSync(path.join(S, f), "utf8");
const clip = process.env.CLIPPER || path.join(__dirname, "clipper.js"), ctx = { window: {}, self: {}, console, navigator: { userAgent: "", appName: "" }, document: {} }; vm.createContext(ctx);
vm.runInContext(fs.readFileSync(clip, "utf8"), ctx); vm.runInContext(rd("rules.js") + rd("gen.js") + ";globalThis.Z_ = ZONES; globalThis.G_ = makeGen(globalThis.ClipperLib || self.ClipperLib || window.ClipperLib);", ctx);
const Z = ctx.Z_, G = ctx.G_; module.exports = { Z, G };
const box = (w, d, e, o = {}) => ({ b: 1, r: [[0, 0, w * 10, 0, w * 10, d * 10, 0, d * 10]], e: [e], la: w * d, w: o.t === "c" ? w : w, t: o.t || "i", ...o });
if (require.main === module) {
  const n = {}; Z.forEach(z => n[z.g] = (n[z.g] || 0) + 1); console.log(Z.length, "districts", n, "all different:", new Set(Z.map(z => z.z)).size === Z.length);
  const L = { "20x100": box(20, 100, "nsrs"), "25x100": box(25, 100, "nsrs"), "40x100": box(40, 100, "nsrs"), "60x100 wide corner": box(60, 100, "wnss", { t: "c" }), "100x100 wide": box(100, 100, "wsrs"), "200x200 through": box(200, 200, "nsns", { t: "t" }), "400x500": box(400, 500, "wnnn", { t: "c" }) };
  let bad = 0; const t0 = Date.now(); let k = 0;
  for (const z of Z) { const row = []; for (const nm in L) for (const u of z.uses) { k++; let r; try { r = G.build(L[nm], z.z, u, false); } catch (e) { bad++; row.push(nm + " ERR " + e.message); continue; } if (!r) { row.push("-"); continue; } const cap = u.max ? Math.max(...u.max, ...(u.maxN || [])) : 1400, over = r.fa / r.area > Math.max(...u.far) * 1.01, tall = !r.tower && r.height > cap * (/^M.*A$/.test(z.z) && r.area >= 20000 ? 1.25 : 1) + 1; if (over || tall) { bad++; row.push("!!"); } row.push(`${r.floors}f/${(r.fa / r.area).toFixed(2)}${r.homes ? "/" + r.homes + "h" : ""}`); } if (process.argv[2] === "all" || row.some(x => /ERR|!!/.test(x))) console.log(z.z.padEnd(11), row.join("  ")); }
  console.log(k, "buildings tried,", bad, "broke a rule or failed,", Date.now() - t0, "ms");
}
