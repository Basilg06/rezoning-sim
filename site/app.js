{
const $ = id => document.getElementById(id), T = THREE, fmt = n => Math.round(n).toLocaleString("en-US");
const gen = makeGen(ClipperLib), view = $("view"), KEY = "rezone-lic-1", START = 4000420028;
const HOODS = [["Hunters Point", -73.9535, 40.7435], ["Court Square", -73.9445, 40.747], ["Queens Plaza", -73.9385, 40.7505], ["Dutch Kills", -73.9325, 40.7555], ["Ravenswood", -73.938, 40.7615], ["Queensbridge", -73.9455, 40.7555], ["Sunnyside Yards", -73.923, 40.7475]];
/* the city is always lit by day unless Night is switched on, whatever the page theme is, so its colors stay readable */
const PAL = { day: { sky: "#dde5ea", water: "#7f8a8a", steel: "#6f7472", hemi: .62, sun: .68, hs: "#f4f8ff", hg: "#b9b2a4", sc: "#fff3df" },
  night: { sky: "#10161d", water: "#121a20", steel: "#4d5456", hemi: .5, sun: .16, hs: "#93a9c9", hg: "#4a4b52", sc: "#aebfe0" } };
const zoneHue = z => z === "PARK" ? "#9dbb84" : /\//.test(z) ? "#e2a06a" : z[0] === "R" ? "#f1dc7a" : z[0] === "C" ? "#e58578" : z[0] === "M" ? "#b9a0cf" : "#d8d8d4";

const scene = new T.Scene(), cam = new T.PerspectiveCamera(42, 1, 3, 40000), ren = new T.WebGLRenderer({ antialias: true });
ren.setPixelRatio(Math.min(devicePixelRatio, 2)); ren.shadowMap.enabled = true; ren.shadowMap.type = T.PCFSoftShadowMap; ren.shadowMap.autoUpdate = false;
view.prepend(ren.domElement);
const ctl = new T.OrbitControls(cam, ren.domElement); ctl.screenSpacePanning = false; ctl.enableDamping = false; ctl.minDistance = 40; ctl.maxDistance = 16000; ctl.maxPolarAngle = Math.PI * .497;
const hemi = new T.HemisphereLight("#ffffff", "#a5a49c", 1), sun = new T.DirectionalLight("#fff6e6", 1);
sun.castShadow = true; sun.shadow.mapSize.setScalar(Math.min(innerWidth, innerHeight) < 600 ? 2048 : 4096); sun.shadow.bias = -.0006; sun.shadow.normalBias = 2; scene.add(hemi, sun, sun.target);
const R3 = makeCity(T, ren, cam), photoM = R3.ground({}), steelM = new T.MeshLambertMaterial({ side: T.DoubleSide }), waterM = new T.MeshBasicMaterial();
let D, L, dirty = true, sel = -1, hist = [], ch = new Map(), built = new Map(), peek = false;

/* ---- mesh helpers: rings are flat [x,y,...] in feet; y north becomes -z */
const pts = (r, k = 1) => { const o = []; for (let i = 0; i < r.length; i += 2) o.push(new T.Vector2(r[i] / k, r[i + 1] / k)); return o; };
function cap(rs, h, pos) {
  let [o, ...hs] = rs; if (T.ShapeUtils.isClockWise(o)) o = o.slice().reverse(); hs = hs.map(x => T.ShapeUtils.isClockWise(x) ? x : x.slice().reverse());
  const all = o.concat(...hs);
  for (const f of T.ShapeUtils.triangulateShape(o, hs)) for (const i of f) pos.push(all[i].x, h, -all[i].y);
  return [o, ...hs];
}
function walls(rs, z0, z1, pos, uv, bay, fl) {
  for (const r of rs) r.forEach((a, i) => {
    const b = r[(i + 1) % r.length]; pos.push(a.x, z0, -a.y, b.x, z0, -b.y, b.x, z1, -b.y, a.x, z0, -a.y, b.x, z1, -b.y, a.x, z1, -a.y);
    if (uv) { const u = Math.max(1, Math.round(a.distanceTo(b) / bay)); uv.push(0, 0, u, 0, u, fl, 0, 0, u, fl, 0, fl); }
  });
}
const geo = (pos, extra = {}) => { const g = new T.BufferGeometry(); g.setAttribute("position", new T.Float32BufferAttribute(pos, 3)); for (const k in extra) g.setAttribute(k, extra[k]); g.computeVertexNormals(); return g; };
const idc = i => [(i + 1 >> 16 & 255) / 255, (i + 1 >> 8 & 255) / 255, (i + 1 & 255) / 255];
const add = (g, m, o = {}) => { const x = new T.Mesh(g, m); x.receiveShadow = true; Object.assign(x, o); scene.add(x); return x; };
const roofM = R3.plain({ color: "#bdbab1" }), bulkM = R3.plain({ color: "#9b9991" }), paveM = R3.plain({ color: "#aeaa9d", polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -2 }), hitM = new T.MeshLambertMaterial({ color: "#ffe600", side: T.DoubleSide, polygonOffset: true, polygonOffsetFactor: -2 });
const shellM = new T.MeshBasicMaterial({ color: "#ffe600", transparent: true, opacity: .13, side: T.DoubleSide, depthWrite: false }), shellL = new T.LineBasicMaterial({ color: "#b39f00", transparent: true, opacity: .8 });
const areaL = new T.LineBasicMaterial({ color: "#ffe600" }), joinF = new T.MeshBasicMaterial({ color: "#c8371e", transparent: true, opacity: .3, depthTest: false, side: T.DoubleSide }), joinL = new T.LineBasicMaterial({ color: "#c8371e", depthTest: false, transparent: true });
/* what a stand-in is made of: wall layout (see city.js) and color */
const skinOf = (r, u, i) => u.kind === "offices" ? [5, "86a9ba"] : u.kind === "workspace" ? (r.height > 170 ? [7, "8d9798"] : [3, "a99a86"]) : r.height > 230 ? [[6, "a9b4b8"], [6, "c3bcae"]][i % 2] : r.height > 100 ? [[7, "cdbfa6"], [7, "8b9495"], [2, "9a5a43"]][i % 3] : i % 3 ? [1, "a5654b"] : [7, "cfc3ac"];

/* ---- the existing city: one mesh of walls and one of roofs, with a range per building so any of them can be flattened */
let wallMesh, roofMesh, wall0, roof0, ranges = [], tall = [], lotBlds, pickScene = new T.Scene(), pickNew = new T.Group();
const pickM = new T.MeshBasicMaterial({ vertexColors: true, side: T.DoubleSide });
const half = r => { const o = []; for (let i = 0; i < r.length; i += 2) o.push(new T.Vector2(r[i] / 2, r[i + 1] / 2)); return o; };
function buildCity(Q) {
  const raw = Uint8Array.from(atob(Q.w), c => c.charCodeAt(0)), w = new Int16Array(raw.buffer), farN = Q.far.reduce((a, b) => a + b.slice(2).reduce((x, r) => x + r.length / 2, 0), 0), W = new R3.Walls(w.length / 6 + farN), roof = [], rid = [], wid = []; lotBlds = L.map(() => []); let k = 0;
  const top = (rs, h) => { try { cap(rs, h, roof); } catch (e) {} };
  Q.b.forEach(([lot, h, fh, style, col, shop, n, roofs], b) => {
    const o = { fh: fh / 10, style, rgb: R3.hex(col), shop, seed: (b * .6180339) % 1 }, a0 = W.k, r0 = roof.length, id = idc(lot);
    for (let e = k + n; k < e; k++) { const j = k * 6, no = w[j + 4] > 10000; W.add(w[j] / 2, w[j + 1] / 2, w[j + 2] / 2, w[j + 3] / 2, (w[j + 4] - (no ? 20000 : 0)) / 2, w[j + 5] / 2, o, no); for (let v = 0; v < 4; v++) wid.push(...id); }
    for (const r of roofs) top(r.slice(1).map(half), r[0] / 2); for (let i = r0; i < roof.length; i += 3) rid.push(...id);
    ranges.push([a0 * 12, W.k * 12, r0, roof.length]); tall.push(h); if (lot >= 0) lotBlds[lot].push(b);
  });
  Q.far.forEach(([h, col, ...rs], b) => { const o = { fh: 10.5, style: h > 220 ? 6 : h > 60 ? 2 : 1, rgb: R3.hex(col), shop: 0, seed: (b * .6180339) % 1 }; for (const r of rs) for (let i = 0; i < r.length; i += 2) { const j = (i + 2) % r.length; W.add(r[i], r[i + 1], r[j], r[j + 1], 0, h, o, false); wid.push(0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0); } top(rs.map(r => pts(r)), h); });
  while (rid.length < roof.length) rid.push(0);
  const g = W.geometry(), rg = geo(roof); wallMesh = add(g, R3.facade, { castShadow: true, frustumCulled: false }); roofMesh = add(rg, photoM, { castShadow: true, frustumCulled: false }); wall0 = g.attributes.position.array.slice(); roof0 = rg.attributes.position.array.slice();
  for (const [q, id] of [[g, wid], [rg, rid]]) { const p = new T.BufferGeometry(); p.setAttribute("position", q.attributes.position); if (q.index) p.setIndex(q.index); p.setAttribute("color", new T.Float32BufferAttribute(id, 3)); const m = new T.Mesh(p, pickM); m.frustumCulled = false; pickScene.add(m); }
}
function buildLots() {
  const pos = [], ids = []; L.forEach((l, i) => { const p0 = pos.length; l.p0 = p0 / 3; cap(l.r.map(r => pts(r, 10)), .3, pos); l.p1 = pos.length / 3; const c = idc(i); for (let k = p0; k < pos.length; k += 3) ids.push(...c); });
  pickScene.add(new T.Mesh(geo(pos, { color: new T.Float32BufferAttribute(ids, 3) }), pickM)); pickScene.add(pickNew);
}
function hide(i, on) {
  const A = wallMesh.geometry.attributes.position, B = roofMesh.geometry.attributes.position;
  for (const n of lotBlds[i]) { const [a, b, c, d] = ranges[n]; if (on) { A.array.fill(0, a, b); B.array.fill(0, c, d); } else { A.array.set(wall0.subarray(a, b), a); B.array.set(roof0.subarray(c, d), c); } }
  A.needsUpdate = B.needsUpdate = true;
}
let zoneCv = null, pickCv = null;
/* a canvas laid over all the lots, k pixels wide */
function lotCanvas(k, slot) {
  let x0 = 1e9, x1 = -1e9, y0 = 1e9, y1 = -1e9; for (const l of L) for (const r of l.r) for (let k = 0; k < r.length; k += 2) { x0 = Math.min(x0, r[k] / 10); x1 = Math.max(x1, r[k] / 10); y0 = Math.min(y0, r[k + 1] / 10); y1 = Math.max(y1, r[k + 1] / 10); }
  const w = x1 - x0 + 40, h = y1 - y0 + 40, cv = document.createElement("canvas"); cv.width = k; cv.height = Math.round(k * h / w); R3.U.zoneAt.value.set(x0 - 20, -y1 - 20, w, h);
  const t = slot.value = new T.CanvasTexture(cv); t.flipY = false; t.generateMipmaps = false; t.minFilter = T.LinearFilter; return cv;
}
function fillLot(c, l, k) { const at = R3.U.zoneAt.value; c.beginPath(); for (const r of l.r) { for (let e = 0; e < r.length; e += 2) c[e ? "lineTo" : "moveTo"]((r[e] / 10 - at.x) * k, (-r[e + 1] / 10 - at.y) * k); c.closePath(); } c.fill("evenodd"); }
/* turn the chosen lots yellow, with everything standing on them */
function tintPick(lots) {
  dirty = true; R3.U.pickOn.value = lots && lots.size ? 1 : 0; if (!R3.U.pickOn.value) return; if (!pickCv) pickCv = lotCanvas(2048, R3.U.pick);
  const c = pickCv.getContext("2d"), k = pickCv.width / R3.U.zoneAt.value.z; c.clearRect(0, 0, pickCv.width, pickCv.height); c.fillStyle = "#fff"; lots.forEach(i => fillLot(c, L[i], k)); R3.U.pick.value.needsUpdate = true;
}
function tintLots() {
  dirty = true; const on = $("tint").checked; R3.U.zoneOn.value = on ? 1 : 0; if (!on) return;
  if (!zoneCv) zoneCv = lotCanvas(Math.min(innerWidth, innerHeight) < 600 ? 2048 : 4096, R3.U.zone);
  const c = zoneCv.getContext("2d"), k = zoneCv.width / R3.U.zoneAt.value.z; c.clearRect(0, 0, zoneCv.width, zoneCv.height);
  L.forEach((l, i) => { c.fillStyle = zoneHue(!peek && (ch.get(lead(i)) || {}).z || l.z); fillLot(c, l, k); });
  R3.U.zone.value.needsUpdate = true;
}
function theme() {
  const d = $("night").checked, p = PAL[d ? "night" : "day"]; scene.background = new T.Color(p.sky); scene.fog = new T.Fog(p.sky, 12000, 34000); R3.U.sky.value.set(p.sky); R3.U.night.value = d ? 1 : 0;
  steelM.color.set(p.steel); waterM.color.set(p.sky); hemi.color.set(p.hs); hemi.groundColor.set(p.hg); hemi.intensity = p.hemi; sun.color.set(p.sc); sun.intensity = p.sun; dirty = true;
}
/* the sun stands where it stood when the aerial photo was taken: just east of south, 41 degrees up */
let sunAt = new T.Vector3(1e9, 0, 0);
function aimSun(force) {
  const d = cam.position.distanceTo(ctl.target), s = Math.min(6500, Math.max(700, d * 1.1));
  if (!force && sunAt.distanceTo(ctl.target) < s * .2 && Math.abs(s - sun.shadow.camera.right) < s * .3) return;
  sunAt.copy(ctl.target); sun.target.position.copy(ctl.target); sun.position.copy(ctl.target).add(new T.Vector3(590, 3690, 4200)); sun.target.updateMatrixWorld();
  const c = sun.shadow.camera; c.left = c.bottom = -s; c.right = c.top = s; c.near = 100; c.far = 12000; c.updateProjectionMatrix(); ren.shadowMap.needsUpdate = true;
}

/* ---- sites: a rezoned or merged site is kept under its first lot, with any added lots in m */
let owner = new Map(), joinOn = false, msg = "", siteMemo = new Map();
const parts = i => [i, ...((ch.get(i) || {}).m || [])], lead = i => owner.has(i) ? owner.get(i) : i;
const siteOf = i => { const p = parts(i); if (p.length === 1) return L[i]; const k = p.join(); if (!siteMemo.has(k)) siteMemo.set(k, gen.merge(p.map(x => L[x]))); return siteMemo.get(k); };
/* an area is a set of lots picked by dragging; each lot in it is rezoned on its own */
let area = null, boxOn = false, keepOn = true;
const whole = s => new Set([...s].flatMap(x => parts(lead(x)))), leads = () => [...new Set([...area].map(lead))];
const common = () => { const ls = leads(), c = ch.get(ls[0]); return c && c.z && ls.every(i => { const q = ch.get(i); return q && q.z === c.z && (q.u || 0) === (c.u || 0) && !!q.aff === !!c.aff; }) ? c : null; };
const own = () => { owner = new Map(); ch.forEach((c, i) => parts(i).forEach(x => owner.set(x, i))); };
const around = i => { const p = parts(i), S = new Set(p); return L.map((_, k) => k).filter(k => !S.has(k) && p.some(x => gen.touch(L[x], L[k]))); };

/* ---- stand-in buildings */
const useOf = c => { const Z = ZONES.find(z => z.z === c.z); return Z.uses[Math.min(c.u || 0, Z.uses.length - 1)]; };
const ringsOf = q => [q.o, ...q.h].map(r => r.map(p => new T.Vector2(p.X / 10, p.Y / 10)));
/* the building the rules give a site; remembered, since undo and area rezoning ask for the same ones again */
const plans = new Map();
function planOf(i, c) {
  const u = useOf(c), aff = !!c.aff && u.far[0] !== u.far[1], k = [parts(i).join(), c.z, c.u || 0, aff].join("|"); if (plans.has(k)) return plans.get(k);
  if (plans.size > 30000) plans.clear(); const r = gen.build(siteOf(i), c.z, u, aff) || null; plans.set(k, r); return r;
}
function raise(i) {
  const c = ch.get(i), u = useOf(c), S = siteOf(i), ps = parts(i), r = planOf(i, c), b = { r, ps, S, k: JSON.stringify(c) }; built.set(i, b); ps.forEach(x => hide(x, true)); if (!r) return;
  const [style, col6] = skinOf(r, u, i), low = u.front, rgb = R3.hex(col6), roof = [], pave = [], pk = [], bulk = []; b.walls = [];
  r.tiers.forEach(t => t.parts.forEach(q => { const rs = cap(ringsOf(q), t.z1, roof), o = { fh: (t.z1 - t.z0) / Math.max(1, t.n), style: t.ground && !low ? 7 : style, rgb, shop: t.ground && !low, seed: (i * .6180339) % 1, rel: true }; rs.forEach(k => k.forEach((a, n) => { const e = k[(n + 1) % k.length]; b.walls.push([a.x, a.y, e.x, e.y, t.z0, t.z1, o, false]); })); walls(rs, t.z0, t.z1, pk); }));
  ps.forEach(x => cap(L[x].r.map(k => pts(k, 10)), .3, pave)); r.bulk.forEach(q => walls(cap(ringsOf(q), r.height + 14, bulk), r.height, r.height + 14, bulk));
  Object.assign(b, { roof: Float32Array.from(roof), pave: Float32Array.from(pave), bulk: Float32Array.from(bulk), pick: Float32Array.from(pk.concat(roof)) });
}
const free = g => g.traverse(m => m.geometry && m.geometry.dispose());
function drop(i) { const b = built.get(i); if (b) { built.delete(i); b.ps.forEach(x => hide(x, false)); } }
/* all stand-ins are drawn as one set of meshes, so hundreds of them cost no more than one */
const news = new T.Group(); scene.add(news);
function remake() {
  free(news); news.clear(); free(pickNew); pickNew.clear(); const B = [...built].filter(q => q[1].r); if (!B.length) return;
  const all = k => { const o = new Float32Array(B.reduce((a, q) => a + q[1][k].length, 0)); let n = 0; for (const q of B) { o.set(q[1][k], n); n += q[1][k].length; } return o; }, put_ = (g, m, cast) => { const x = new T.Mesh(g, m); x.castShadow = cast; x.receiveShadow = true; news.add(x); };
  const W = new R3.Walls(B.reduce((a, q) => a + q[1].walls.length, 0)); for (const q of B) for (const w of q[1].walls) W.add(...w);
  put_(W.geometry(), R3.facade, true); put_(geo(all("roof")), roofM, true); put_(geo(all("pave")), paveM, false); const top = all("bulk"); if (top.length) put_(geo(top), bulkM, true);
  const p = all("pick"), col = new Float32Array(p.length); let n = 0; for (const [i, b] of B) { const id = idc(i); for (let e = n + b.pick.length; n < e; n += 3) col.set(id, n); }
  const pg = new T.BufferGeometry(); pg.setAttribute("position", new T.BufferAttribute(p, 3)); pg.setAttribute("color", new T.BufferAttribute(col, 3)); pickNew.add(new T.Mesh(pg, pickM));
}
const mark = new T.Group(); scene.add(mark);
function drawMark() {
  free(mark); mark.clear(); if (area) {
    const ln = []; area.forEach(x => L[x].r.forEach(f => { const q = pts(f, 10); q.forEach((a, k) => { const c = q[(k + 1) % q.length]; ln.push(a.x, 2.5, -a.y, c.x, 2.5, -c.y); }); }));
    const lg = new T.BufferGeometry(); lg.setAttribute("position", new T.Float32BufferAttribute(ln, 3)); mark.add(new T.LineSegments(lg, areaL));
  } else if (sel >= 0) {
    const p = []; parts(sel).forEach(x => cap(L[x].r.map(r => pts(r, 10)), 1.6, p)); mark.add(new T.Mesh(geo(p), hitM)); mark.children[0].receiveShadow = true;
    if (joinOn) { const ln = []; around(sel).forEach(x => L[x].r.forEach(f => { const q = pts(f, 10); q.forEach((a, k) => { const c = q[(k + 1) % q.length]; ln.push(a.x, 3, -a.y, c.x, 3, -c.y); }); })); const lg = new T.BufferGeometry(); lg.setAttribute("position", new T.Float32BufferAttribute(ln, 3)); const m = new T.LineSegments(lg, joinL), f = []; m.renderOrder = 6; around(sel).forEach(x => cap(L[x].r.map(r => pts(r, 10)), 2, f)); const q = new T.Mesh(geo(f), joinF); q.renderOrder = 5; mark.add(q, m); }
    const b = built.get(sel); if (b && b.r && $("shell").checked && !peek && !street) {
      const s = [], ln = []; b.r.shell.forEach(t => t.parts.forEach(q => { const rs = cap(ringsOf(q), t.z1 + .7, s); walls(rs, t.z0, t.z1 + .7, s); if (t.z1 - t.z0 > 14 || b.r.shell.length < 6) rs.forEach(r => r.forEach((a, k) => { const c = r[(k + 1) % r.length]; ln.push(a.x, t.z1 + 1, -a.y, c.x, t.z1 + 1, -c.y); })); }));
      mark.add(new T.Mesh(geo(s), shellM)); const lg = new T.BufferGeometry(); lg.setAttribute("position", new T.Float32BufferAttribute(ln, 3)); mark.add(new T.LineSegments(lg, shellL));
    }
  }
  dirty = true;
}
/* bring the scene in line with ch: take down what changed first, then build */
function refresh() {
  own(); if (sel >= 0) sel = lead(sel); if (area) area = whole(area); let n = 0;
  [...built].forEach(([i, b]) => { if (JSON.stringify(ch.get(i)) !== b.k) { drop(i); n++; } }); ch.forEach((c, i) => { if (c.z && !c.k && !built.has(i)) { raise(i); n++; } }); if (n) remake();
  tintLots(); tintPick(area && !common() ? area : null); drawMark(); panel(); ren.shadowMap.needsUpdate = true; save();
}

/* ---- panel */
const LU = { "01": "one or two-family house", "02": "walk-up apartments", "03": "elevator apartments", "04": "homes over shops", "05": "shops or offices", "06": "industrial building", "07": "transport or utility site", "08": "public or institutional building", "09": "open space", "10": "parking", "11": "vacant land" };
const tallest = i => Math.max(0, ...parts(i).flatMap(x => lotBlds[x].map(n => tall[n])));
$("pick").innerHTML = ["Homes", "Commercial", "Workspace"].map(g => `<h3>${g}</h3><div class="chips">${ZONES.filter(z => z.g === g).map(z => `<button data-z="${z.z}" aria-pressed="false">${z.z}<small>${Math.max(...z.uses.map(u => u.far[0]))}x lot</small></button>`).join("")}</div>`).join("");
function panel() {
  $("vlot").textContent = area ? "Look at area" : "Look at lot"; $("vst").disabled = !!area; $("vbox").setAttribute("aria-pressed", boxOn); $("vbox").textContent = boxOn ? "Done selecting" : "Select an area"; $("boxh").hidden = !boxOn; view.classList.toggle("box", boxOn);
  if (area) return panelArea(); $("keepw").style.display = "none"; $("join").style.display = "";
  if (!L[sel]) return; const l = siteOf(sel), ps = parts(sel), many = ps.length > 1, c0 = ch.get(sel), c = c0 && c0.z ? c0 : null, b = built.get(sel), r = b ? b.r : c && c.k ? planOf(sel, c) : null, u = c && useOf(c), lu = k => ps.some(x => L[x].lu === k);
  $("addr").textContent = (l.a || "Lot " + l.b) + (many ? ` and ${ps.length - 1} more` : "");
  $("now").textContent = many ? `${ps.length} lots merged, ${fmt(l.la)} sq ft together. Zoned ${l.z} today.` : `Zoned ${l.z}${l.o ? " with " + l.o + " shops" : ""}${l.s ? ", special district " + l.s : ""}. ${fmt(l.la)} sq ft lot, ${LU[l.lu] || "use not recorded"}${l.y ? ", built " + l.y : ""}.`;
  document.querySelectorAll("[data-z]").forEach(x => x.setAttribute("aria-pressed", !!c && c.z === x.dataset.z));
  $("join").setAttribute("aria-pressed", joinOn); $("join").textContent = joinOn ? "Done adding" : "Add neighboring lots"; $("jm").textContent = msg || (joinOn ? "Click a lot outlined in red to add it. Click an added lot to take it out." : "");
  $("mem").innerHTML = many ? ps.map(x => `<li><span></span><button data-out="${x}">Remove</button></li>`).join("") : ""; if (many) ps.forEach((x, k) => { const li = $("mem").children[k], t = L[x].a || "Lot " + L[x].b; li.firstChild.textContent = t; li.lastChild.setAttribute("aria-label", "Remove " + t); });
  $("th").textContent = many ? "On this site" : "On this lot"; const Z = c && ZONES.find(z => z.z === c.z); $("desc").textContent = Z ? `${Z.t}. Floor area up to ${u.far[c.aff ? 1 : 0]} times the lot.` : `Pick a district to rezone this ${many ? "site" : "lot"}.`;
  $("uses").innerHTML = Z && Z.uses.length > 1 ? Z.uses.map((x, k) => `<button id="use${k}" data-u="${k}" aria-pressed="${(c.u || 0) === k}">${x.kind === "homes" ? "Homes" : "Offices"}</button>`).join("") : "";
  $("affw").style.display = u && u.far[0] !== u.far[1] ? "" : "none"; $("aff").checked = !!(c && c.aff);
  const ex = tallest(sel), dash = "–", rows = [["Floors", l.f ? fmt(l.f) : "0", r ? r.floors : dash], ["Height", fmt(ex) + " ft", r ? fmt(r.height) + " ft" : dash], ["Floor area", fmt(l.ba), r ? fmt(r.fa) : dash], ["Times the lot", (l.ba / l.la).toFixed(1), r ? (r.fa / r.area).toFixed(1) : dash], ["Homes", fmt(l.u), r ? (r.homes ? "about " + fmt(r.homes) : "0") : dash]];
  $("cmp").innerHTML = rows.map(x => `<tr><th>${x[0]}</th><td>${x[1]}</td><td>${x[2]}</td></tr>`).join("");
  let n = ""; if (c) {
    if (c.k && r) n = "The area rezoning left today's building in place, because it probably wouldn't be replaced. Pick the district again to replace it anyway.";
    else if (!r) n = "This site is too small or oddly shaped for a building under these rules.";
    else if (ps.some(x => L[x].z === "PARK") || lu("09")) n = `${many ? "Part of this site" : "This"} is recorded as park or open space. A zoning change alone wouldn't make a public park buildable.`;
    else if (ps.some(x => L[x].x)) n = `${many ? "Part of this site" : "This"} is recorded as a transport or utility site, such as a rail yard or power plant. Zoning isn't what keeps it from being replaced.`;
    else if (l.lm) n = "There is a landmark here, so a replacement would need Landmarks Preservation Commission approval.";
    else if (l.ba >= r.fa) n = "Today's building is already bigger than this district allows, so nobody would replace it.";
    else if (l.ba > r.fa * .6) n = "The gain is small. In practice today's building would probably stay.";
    else if (r.why === "height") n = `The ${fmt(r.max)}-foot height limit stops it at ${Math.round(r.fa / r.target * 100)}% of the floor area allowed.`;
    else if (r.why === "shape") n = `The site's shape and setbacks stop it at ${Math.round(r.fa / r.target * 100)}% of the floor area allowed.`;
    else if (l.la < 3000 && r.floors > 7) n = "On a lot this small, a builder would more likely buy the neighbors first. Try adding neighboring lots.";
  } $("note").textContent = n;
  $("rest").disabled = !c0; $("rest").textContent = many ? "Restore site" : "Restore lot"; foot();
}
function foot() {
  $("undo").disabled = !hist.length; $("hold").disabled = !built.size; let h = 0, f = 0, nb = 0, nl = 0; built.forEach(x => { if (x.r) { nb++; h += x.r.homes - x.S.u; f += x.r.fa - x.S.ba; } }); ch.forEach((c, i) => { if (c.z) nl += parts(i).length; });
  const sg = v => (v < 0 ? "−" : "+") + fmt(Math.abs(v));
  $("total").innerHTML = ch.size ? `<strong>${fmt(nl)} ${nl === 1 ? "lot" : "lots"} rezoned, ${fmt(nb)} new ${nb === 1 ? "building" : "buildings"}</strong><p class="m">${sg(h)} homes and ${sg(f)} sq ft of floor area overall.</p><button id="all" style="margin-top:8px">Restore all lots</button>` : `<p class="m">No lots rezoned yet.</p>`;
}
const list = a => a.length < 2 ? a.join("") : a.slice(0, -1).join(", ") + " and " + a[a.length - 1];
function panelArea() {
  const ls = leads(), A = [...area], n = A.length, c = common(), Z = c && ZONES.find(z => z.z === c.z), u = c && useOf(c), sum = k => A.reduce((a, x) => a + L[x][k], 0), la = sum("la"), ba = sum("ba"), any = ls.some(i => (ch.get(i) || {}).z);
  const by = new Map(); A.forEach(x => by.set(L[x].z, (by.get(L[x].z) || 0) + L[x].la)); const zs = [...by].sort((a, b) => b[1] - a[1]).map(x => x[0] === "PARK" ? "park" : x[0]);
  $("addr").textContent = `${fmt(n)} ${n === 1 ? "lot" : "lots"} selected`; $("now").textContent = `${fmt(la)} sq ft of land. ${zs.length > 3 ? "Mostly zoned " + list(zs.slice(0, 2)) : "Zoned " + list(zs)} today.`;
  document.querySelectorAll("[data-z]").forEach(x => x.setAttribute("aria-pressed", !!c && c.z === x.dataset.z));
  $("join").style.display = ls.length > 1 && n <= 40 && gen.joined(A.map(x => L[x])) ? "" : "none"; $("join").textContent = "Merge into one site"; $("join").setAttribute("aria-pressed", false); $("jm").textContent = ""; $("mem").innerHTML = "";
  $("desc").textContent = Z ? `${Z.t}. Floor area up to ${u.far[c.aff ? 1 : 0]} times the lot. Each lot gets its own building.` : `Pick a district to rezone ${n === 1 ? "this lot" : "all of them"}.`;
  $("uses").innerHTML = Z && Z.uses.length > 1 ? Z.uses.map((x, k) => `<button id="use${k}" data-u="${k}" aria-pressed="${(c.u || 0) === k}">${x.kind === "homes" ? "Homes" : "Offices"}</button>`).join("") : "";
  $("affw").style.display = u && u.far[0] !== u.far[1] ? "" : "none"; $("aff").checked = !!(c && c.aff); $("keepw").style.display = c ? "" : "none"; $("keep").checked = keepOn;
  let nb = 0, hm = 0, fa = 0, tl = 0, t0 = 0, kept = 0; for (const i of ls) { const b = built.get(i), q = tallest(i); t0 = Math.max(t0, q); if ((ch.get(i) || {}).k) kept += parts(i).length; if (b) { if (b.r) { nb++; hm += b.r.homes; fa += b.r.fa; tl = Math.max(tl, b.r.height); } } else { parts(i).forEach(x => { hm += L[x].u; fa += L[x].ba; }); tl = Math.max(tl, q); } }
  const dash = "–", rows = [["New buildings", dash, fmt(nb)], ["Tallest", fmt(t0) + " ft", fmt(tl) + " ft"], ["Floor area", fmt(ba), fmt(fa)], ["Times the lots", (ba / la).toFixed(1), (fa / la).toFixed(1)], ["Homes", fmt(sum("u")), "about " + fmt(hm)]];
  $("th").textContent = "In this area"; $("cmp").innerHTML = rows.map(x => `<tr><th>${x[0]}</th><td>${x[1]}</td><td>${any ? x[2] : dash}</td></tr>`).join("");
  $("note").textContent = !c || !kept ? "" : `${kept === n ? "Every lot here keeps" : fmt(kept) + " of " + fmt(n) + " lots " + (kept === 1 ? "keeps" : "keep")} today's building. ${kept === 1 && n > 1 ? "It's" : "Each is"} a landmark, a park, or a transport or utility site, or wouldn't gain much.`;
  $("rest").disabled = !ls.some(i => ch.has(i)); $("rest").textContent = "Restore lots"; foot();
}
const snap = () => JSON.stringify([...ch]);
function step(fn) { const old = [snap(), sel, area && [...area]]; if (peek) setPeek(false); msg = ""; fn(); if (snap() === old[0]) return; hist.push(old); if (hist.length > 60) hist.shift(); refresh(); }
const pack = () => ({ c: [...ch].map(([i, c]) => [L[i].b, c.m ? { ...c, m: c.m.map(x => L[x].b) } : c]), s: sel >= 0 ? L[sel].b : 0 });
function save() { try { localStorage.setItem(KEY, JSON.stringify(pack())); } catch (e) {} }
const lone = c => { const q = { ...(c || {}) }; delete q.k; return q; };      // k: rezoned with its area, but today's building stays
/* put a site back under a new set of lots, keeping its district */
const put = (from, lots) => { const c = lone(ch.get(from)); ch.delete(from); delete c.m; if (lots.length > 1) c.m = lots.slice(1); if (c.z || c.m) ch.set(lots[0], c); sel = lots[0]; };
function takeOut(x) {
  const left = parts(sel).filter(k => k !== x); if (!left.length) return;
  if (!gen.joined(left.map(k => L[k]))) { msg = "That lot connects the others. Remove an outer one first."; return panel(); }
  step(() => put(sel, left));
}
function joinLot(i) {
  if (parts(sel).includes(i)) return parts(sel).length > 1 && takeOut(i);
  const o = lead(i), more = parts(o); if (!more.some(x => parts(sel).some(k => gen.touch(L[k], L[x])))) { msg = "That lot doesn't touch this site, so it can't be merged."; return panel(); }
  step(() => { const all = [...parts(sel), ...more], z = ch.get(o); if (!(ch.get(sel) || {}).z && z && z.z) ch.set(sel, { ...lone(ch.get(sel)), z: z.z, aff: z.aff, u: z.u }); ch.delete(o); put(sel, all); });
}
function setPeek(on) { if (peek === on) return; peek = on; news.visible = !on; built.forEach(b => b.ps.forEach(x => hide(x, !on))); tintLots(); drawMark(); ren.shadowMap.needsUpdate = true; }
function select(i) { i = lead(i); if (i !== sel || area) joinOn = false; msg = ""; sel = i; area = null; tintPick(null); drawMark(); panel(); save(); }
/* ---- rezoning an area */
function setArea(s) { area = s && s.size ? whole(s) : null; joinOn = false; msg = ""; tintPick(area && !common() ? area : null); drawMark(); panel(); }
/* would today's building survive the rezoning? the same test as the notes for a single lot */
const stays = (i, c) => { const r = planOf(i, c), l = L[i]; return !r || l.lm || l.z === "PARK" || l.lu === "09" || l.x || l.ba > r.fa * .6; };
function rezone(z, u, aff) {
  const run = () => { step(() => leads().forEach(i => { const c = { ...lone(ch.get(i)), z, u, aff }; if (!c.m && keepOn && stays(i, c)) c.k = 1; ch.set(i, c); })); panel(); };
  if (area.size < 500) return run(); $("desc").textContent = `Rezoning ${fmt(area.size)} lots…`; requestAnimationFrame(() => setTimeout(() => area && run()));
}
function mergeArea() {
  step(() => { const ls = leads(), all = ls.flatMap(parts), c = lone(ls.map(i => ch.get(i)).find(q => q && q.z)); ls.forEach(i => ch.delete(i)); ch.set(all[0], { ...c, m: all.slice(1) }); sel = all[0]; area = null; });
}
$("side").addEventListener("click", e => {
  const b = e.target.closest("button"); if (!b) return;
  if (area && b.dataset.z) { const c = common(); rezone(b.dataset.z, 0, !!(c && c.aff)); }
  else if (area && b.dataset.u) { rezone(common().z, +b.dataset.u, !!common().aff); const q = $("use" + b.dataset.u); if (q) q.focus(); }
  else if (area && b.id === "join") mergeArea();
  else if (area && b.id === "rest") step(() => leads().forEach(i => ch.delete(i)));
  else if (b.dataset.z && sel >= 0) step(() => { const c = lone(ch.get(sel)); ch.set(sel, { ...c, z: b.dataset.z, aff: !!c.aff, u: 0 }); });
  else if (b.id === "join") { joinOn = !joinOn; boxOn = false; msg = ""; drawMark(); panel(); }
  else if (b.dataset.out) { takeOut(+b.dataset.out); $("join").focus(); }
  else if (b.dataset.u) { step(() => ch.set(sel, { ...lone(ch.get(sel)), u: +b.dataset.u })); $("use" + b.dataset.u).focus(); }
  else if (b.id === "rest") step(() => ch.delete(sel));
  else if (b.id === "all") step(() => ch.clear());
  else if (b.id === "undo" && hist.length) { const [o, was, ar] = hist.pop(); if (peek) setPeek(false); msg = ""; ch = new Map(JSON.parse(o)); sel = was; area = ar ? new Set(ar) : null; refresh(); }
});
$("aff").onchange = e => { if (area) { const c = common(); return rezone(c.z, c.u || 0, e.target.checked); } step(() => ch.set(sel, { ...lone(ch.get(sel)), aff: e.target.checked })); };
$("keep").onchange = e => { keepOn = e.target.checked; const c = area && common(); if (c) rezone(c.z, c.u || 0, !!c.aff); };
$("hold").onpointerdown = () => setPeek(true); addEventListener("pointerup", () => setPeek(false)); addEventListener("pointercancel", () => setPeek(false)); addEventListener("blur", () => setPeek(false));
$("hold").onkeydown = e => { if (e.key === " " || e.key === "Enter") { e.preventDefault(); setPeek(true); } }; $("hold").onkeyup = () => setPeek(false);
$("shell").onchange = drawMark; $("tint").onchange = tintLots; $("night").onchange = theme;

/* ---- camera */
const mid = i => { const r = parts(i).flatMap(x => L[x].r[0]); let x0 = 1e9, x1 = -1e9, y0 = 1e9, y1 = -1e9; for (let k = 0; k < r.length; k += 2) { x0 = Math.min(x0, r[k]); x1 = Math.max(x1, r[k]); y0 = Math.min(y0, r[k + 1]); y1 = Math.max(y1, r[k + 1]); } return { x: (x0 + x1) / 20, y: (y0 + y1) / 20, s: Math.max(x1 - x0, y1 - y0) / 10 }; };
let fly = null, street = false; const calm = matchMedia("(prefers-reduced-motion: reduce)");
function go(p, t, st) { street = !!st; cam.fov = street ? 68 : 42; cam.updateProjectionMatrix(); drawMark(); ctl.maxPolarAngle = Math.PI * (street ? .9 : .497); ctl.minDistance = street ? 5 : 40; if (calm.matches) { cam.position.copy(p); ctl.target.copy(t); ctl.update(); dirty = true; return; } fly = { p0: cam.position.clone(), t0: ctl.target.clone(), p, t, s: performance.now() }; dirty = true; }
const V = (x, h, y) => new T.Vector3(x, h, -y), hOf = i => { const b = built.get(i); return b && b.r ? b.r.height : tallest(i); };
/* fly to a lot from the side with the clearest view of it, southwest if nothing is in the way */
let spots = null;
function look(i) {
  const m = mid(i), h = hOf(i), d = Math.max(520, m.s * 1.7 + h * 1.6), up = h * .55 + d * .55, own_ = new Set(parts(i).flatMap(x => lotBlds[x]));
  if (!spots) spots = ranges.map(([a, b], n) => { let x0 = 1e9, x1 = -1e9, z0 = 1e9, z1 = -1e9; for (let k = a; k < b; k += 3) { x0 = Math.min(x0, wall0[k]); x1 = Math.max(x1, wall0[k]); z0 = Math.min(z0, wall0[k + 2]); z1 = Math.max(z1, wall0[k + 2]); } return [(x0 + x1) / 2, (z0 + z1) / 2, Math.hypot(x1 - x0, z1 - z0) * .4, tall[n]]; });
  const near_ = spots.filter((q, n) => !own_.has(n) && Math.hypot(q[0] - m.x, q[1] + m.y) < d * 1.1 + q[2]); let best = null;
  for (const k of [0, 1, -1, 2, -2, 3, -3, 4, -4, 5, -5, 6, -6, 7, -7, 8]) {
    const a = Math.atan2(-.72, -.62) + k * Math.PI / 8, px = m.x + Math.cos(a) * d * .95, pz = -(m.y + Math.sin(a) * d * .95), dx = m.x - px, dz = -m.y - pz; let sc = Math.abs(k) * .05;
    for (const [f, wt] of [[.9, .5], [.55, .35], [.2, .15]]) if (near_.some(([x, z, r, top]) => { const t = Math.min(1, Math.max(0, ((x - px) * dx + (z - pz) * dz) / (dx * dx + dz * dz))); return Math.hypot(px + dx * t - x, pz + dz * t - z) < r + Math.min(70, m.s * .3) && up + (h * f - up) * t < top; })) sc += wt;
    if (!best || sc < best.sc - 1e-6) best = { sc, px, pz };
  }
  go(new T.Vector3(best.px, up, best.pz), V(m.x, h * .4, m.y));
}
$("vtop").onclick = () => go(V(-7000, 5000, -8300), V(-1500, 0, -1700)); $("vlot").onclick = () => area ? lookArea() : sel >= 0 && look(sel);
function lookArea() {
  let x0 = 1e9, x1 = -1e9, y0 = 1e9, y1 = -1e9, h = 0; area.forEach(i => { const m = mid(lead(i)); x0 = Math.min(x0, m.x - m.s / 2); x1 = Math.max(x1, m.x + m.s / 2); y0 = Math.min(y0, m.y - m.s / 2); y1 = Math.max(y1, m.y + m.s / 2); h = Math.max(h, hOf(lead(i))); });
  const f = new T.Vector3().subVectors(cam.position, ctl.target); f.y = 0; if (f.length() < 1) f.set(-1, 0, 1); f.normalize(); const d = Math.max(620, Math.hypot(x1 - x0, y1 - y0) * 1.05 + h), t = V((x0 + x1) / 2, h * .2, (y0 + y1) / 2); go(new T.Vector3(t.x + f.x * d * .8, d * .75, t.z + f.z * d * .8), t);
}
$("vst").onclick = () => {
  if (sel < 0) return; const l = siteOf(sel); let best = null;
  l.r.forEach((r, k) => { const n = r.length / 2; for (let i = 0; i < n; i++) { const c = l.e[k][i]; if (c !== "w" && c !== "n") continue; const j = (i + 1) % n, ax = r[2 * i] / 10, ay = r[2 * i + 1] / 10, bx = r[2 * j] / 10, by = r[2 * j + 1] / 10, len = Math.hypot(bx - ax, by - ay), s = len * (c === "w" ? 1.5 : 1); if (!best || s > best.s) best = { s, ax, ay, bx, by, len, c }; } });
  if (!best) return; const { ax, ay, bx, by, len } = best, ux = (bx - ax) / len, uy = (by - ay) / len, w = best.c === "w" ? 62 : 44, back = Math.min(260, 90 + hOf(sel) * .8), mx = (ax + bx) / 2, my = (ay + by) / 2;
  /* stand somewhere on the street, not inside the block opposite: try both directions, stepping closer until the spot is clear */
  let spot = null; for (const k of [1, .8, .6, .4, .2]) for (const o of [w, w * .7, w * .45]) for (const sd of [-1, 1]) { const x = mx + uy * o + ux * back * k * sd, y = my - ux * o + uy * back * k * sd; if (!spot && !L.some(q => inLot(q, x, y))) spot = [x, y]; }
  const [px, py] = spot || [mx + uy * 25, my - ux * 25]; go(V(px, 6, py), V(px + (mx - px) * .3, 6 + Math.min(hOf(sel) * .35, 60) * .3, py + (my - py) * .3), true);
};
const keys = new Set(); view.addEventListener("blur", () => view.classList.remove("byhand")); view.addEventListener("keydown", e => { const k = e.key.toLowerCase(); if (/^(w|a|s|d|q|e|arrow(up|down|left|right))$/.test(k) && !e.ctrlKey && !e.metaKey) { keys.add(k); e.preventDefault(); dirty = true; } }); addEventListener("keyup", e => keys.delete(e.key.toLowerCase())); addEventListener("blur", () => keys.clear());
function drive(dt) {
  if (!keys.size) return; fly = null; const f = new T.Vector3().subVectors(ctl.target, cam.position), dist = f.length(); f.y = 0; f.normalize(); const r = new T.Vector3(-f.z, 0, f.x), v = new T.Vector3(), has = (...a) => a.some(k => keys.has(k));
  if (has("w", "arrowup")) v.add(f); if (has("s", "arrowdown")) v.sub(f); if (has("d", "arrowright")) v.add(r); if (has("a", "arrowleft")) v.sub(r);
  v.multiplyScalar(Math.max(60, Math.min(3000, Math.max(cam.position.y, dist * .5) * .9)) * dt); cam.position.add(v); ctl.target.add(v);
  const q = (has("q") ? 1 : 0) - (has("e") ? 1 : 0); if (q) ctl.target.sub(cam.position).applyAxisAngle(new T.Vector3(0, 1, 0), q * dt).add(cam.position); dirty = true;
}
ctl.addEventListener("change", () => dirty = true); ctl.addEventListener("start", () => fly = null);

/* ---- picking: draw lot numbers as colors into one pixel */
const px1 = new T.WebGLRenderTarget(1, 1), buf = new Uint8Array(4); pickScene.background = new T.Color(0);
function pickAt(x, y) { const w = view.clientWidth, h = view.clientHeight; pickNew.visible = !peek; cam.setViewOffset(w, h, x, y, 1, 1); ren.setRenderTarget(px1); ren.render(pickScene, cam); ren.readRenderTargetPixels(px1, 0, 0, 1, 1, buf); ren.setRenderTarget(null); cam.clearViewOffset(); return (buf[0] << 16 | buf[1] << 8 | buf[2]) - 1; }
/* while adding lots, the red shapes are drawn over everything, so a click on one counts even when another building stands in front */
const inLot = (l, x, y) => { let c = false; for (const r of l.r) for (let i = 0, j = r.length - 2; i < r.length; j = i, i += 2) { const xi = r[i] / 10, yi = r[i + 1] / 10, xj = r[j] / 10, yj = r[j + 1] / 10; if ((yi > y) !== (yj > y) && x < (xj - xi) * (y - yi) / (yj - yi) + xi) c = !c; } return c; };
function pickJoin(x, y) {
  const i = pickAt(x, y), near = around(sel), ps = parts(sel); if (near.includes(i) || ps.includes(i)) return i;
  const v = new T.Vector3(x / view.clientWidth * 2 - 1, 1 - y / view.clientHeight * 2, .5).unproject(cam).sub(cam.position); if (v.y >= 0) return i; const k = (2 - cam.position.y) / v.y, gx = cam.position.x + v.x * k, gy = -(cam.position.z + v.z * k);
  return near.find(n => inLot(L[n], gx, gy)) ?? i;
}
let down = null, hov = 0; const cv = ren.domElement, at = e => { const r = cv.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
cv.addEventListener("pointerdown", e => { down = at(e); $("tip").style.display = "none"; view.classList.add("byhand"); view.focus({ preventScroll: true }); });
/* ---- drag a box to pick an area: with "Select an area" on, or any time with Shift held. Lots count when their middle is inside the box */
let box = null, mids = null; const boxEl = $("box");
function boxed(b) {
  if (!mids) mids = L.map(l => { const r = l.r[0]; let a = 0, x = 0, y = 0; for (let i = 0, j = r.length - 2; i < r.length; j = i, i += 2) { const k = r[j] * r[i + 1] - r[i] * r[j + 1]; a += k; x += (r[j] + r[i]) * k; y += (r[j + 1] + r[i + 1]) * k; } return [x / (3 * a) / 10, y / (3 * a) / 10]; });
  const w = view.clientWidth, h = view.clientHeight, m = new T.Matrix4().multiplyMatrices(cam.projectionMatrix, cam.matrixWorldInverse).elements, out = [], [xa, xb] = [Math.min(b.x0, b.x1), Math.max(b.x0, b.x1)], [ya, yb] = [Math.min(b.y0, b.y1), Math.max(b.y0, b.y1)];
  mids.forEach(([x, y], i) => { const z = -y, q = m[3] * x + m[11] * z + m[15]; if (q <= 0) return; const sx = ((m[0] * x + m[8] * z + m[12]) / q + 1) * w / 2, sy = (1 - (m[1] * x + m[9] * z + m[13]) / q) * h / 2; if (sx >= xa && sx <= xb && sy >= ya && sy <= yb) out.push(i); });
  if (!out.length) { const i = pickAt((xa + xb) / 2, (ya + yb) / 2); if (i >= 0 && i < L.length) out.push(i); } return out;      // a box inside one big lot means that lot
}
function endBox(keep) { if (!box) return; const b = box; box = null; boxEl.style.display = $("tip").style.display = "none"; if (!b.live) return; down = null; if (b.raf) cancelAnimationFrame(b.raf); if (keep) { b.lots = whole(new Set([...b.base, ...boxed(b)])); setArea(b.lots); } else setArea(area); }
view.addEventListener("pointerdown", e => {
  if (e.target !== cv) return; if (!e.isPrimary) return endBox(false); const on = L && !e.button && (boxOn || e.shiftKey && e.pointerType === "mouse"); ctl.mouseButtons.LEFT = on ? -1 : T.MOUSE.ROTATE; ctl.touches.ONE = on ? -1 : T.TOUCH.ROTATE;
  if (on) { const p = at(e); fly = null; box = { x0: p[0], y0: p[1], x1: p[0], y1: p[1], id: e.pointerId, base: e.shiftKey && area ? [...area] : [] }; }
}, true);
cv.addEventListener("pointermove", e => {
  if (!box || e.pointerId !== box.id) return; const p = at(e), b = box; b.x1 = p[0]; b.y1 = p[1]; if (!b.live) { if (Math.hypot(b.x1 - b.x0, b.y1 - b.y0) < 6) return; b.live = true; try { cv.setPointerCapture(b.id); } catch (e) {} boxEl.style.display = "block"; }
  if (!b.raf) b.raf = requestAnimationFrame(() => {
    b.raf = 0; if (box !== b) return; Object.assign(boxEl.style, { left: Math.min(b.x0, b.x1) + "px", top: Math.min(b.y0, b.y1) + "px", width: Math.abs(b.x1 - b.x0) + "px", height: Math.abs(b.y1 - b.y0) + "px" });
    const s = whole(new Set([...b.base, ...boxed(b)])), k = [...s].join(), t = $("tip"); if (k !== b.k) { b.k = k; tintPick(s); } t.textContent = `${fmt(s.size)} ${s.size === 1 ? "lot" : "lots"}`; t.style.display = "block"; t.style.left = Math.min(b.x1, view.clientWidth - 90) + "px"; t.style.top = Math.min(b.y1, view.clientHeight - 50) + "px";
  });
});
cv.addEventListener("pointerup", e => { if (box && e.pointerId === box.id) endBox(true); }); cv.addEventListener("pointercancel", () => endBox(false));
$("vbox").onclick = () => {
  boxOn = !boxOn; joinOn = false; msg = ""; drawMark(); panel(); if (!boxOn) return;
  const f = new T.Vector3().subVectors(cam.position, ctl.target), flat = Math.hypot(f.x, f.z); if (Math.atan2(flat, f.y) < .72) return;      // look down first, so towers don't hide the lots behind them
  const d = Math.min(5000, Math.max(1500, f.length())), t = ctl.target.clone().setY(0), k = flat || 1; go(new T.Vector3(t.x + f.x / k * d * .56, d * .83, t.z + f.z / k * d * .56), t);
};
addEventListener("keydown", e => { if (e.key !== "Escape") return; if (box) endBox(false); else if (area) setArea(null); else if (boxOn) $("vbox").onclick(); });
cv.addEventListener("pointerup", e => { if (!down || e.button) return; const p = at(e); if (Math.hypot(p[0] - down[0], p[1] - down[1]) < 5 && (boxOn || area && e.shiftKey)) { const i = pickAt(...p); if (i >= 0 && i < L.length) { const s = new Set(area || []); parts(lead(i)).forEach(x => s.has(x) ? s.delete(x) : s.add(x)); setArea(s); } }
  else if (Math.hypot(p[0] - down[0], p[1] - down[1]) < 5) { const add_ = sel >= 0 && (joinOn || e.shiftKey), i = add_ && joinOn ? pickJoin(...p) : pickAt(...p); if (i >= 0 && i < L.length) { if (add_) joinLot(i); else select(i); } else if (area) setArea(null); } down = null; });
cv.addEventListener("pointermove", e => { if (e.pointerType !== "mouse" || e.buttons || performance.now() - hov < 60 || !L) return; hov = performance.now(); const p = at(e), i = joinOn && sel >= 0 ? pickJoin(...p) : pickAt(...p), t = $("tip"); if (i >= 0 && i < L.length) { t.textContent = `${L[i].a || "Lot " + L[i].b}, ${(ch.get(lead(i)) || {}).z ? ch.get(lead(i)).z + " (was " + L[i].z + ")" : L[i].z}`; t.style.display = "block"; t.style.left = Math.min(p[0], view.clientWidth - 220) + "px"; t.style.top = Math.min(p[1], view.clientHeight - 50) + "px"; } else t.style.display = "none"; });
cv.addEventListener("pointerleave", () => $("tip").style.display = "none");

/* ---- search */
let found = []; const norm = s => s.toLowerCase().replace(/\b(street|st)\b\.?/g, "st").replace(/\b(avenue|ave|av)\b\.?/g, "av").replace(/\b(boulevard|blvd)\b\.?/g, "blvd").replace(/(\d)(st|nd|rd|th)\b/g, "$1").replace(/[^a-z0-9 ]/g, "").trim();
$("q").oninput = e => { const q = norm(e.target.value); found = q.length < 2 ? [] : L.map((l, i) => [l.n || (l.n = norm(l.a)), i]).filter(x => x[0].includes(q)).sort((a, b) => a[0].indexOf(q) - b[0].indexOf(q)).slice(0, 5); $("hits").innerHTML = found.map((x, k) => `<button data-k="${k}"></button>`).join("") || (q.length > 3 ? `<p class="m" style="padding:10px 12px">No lot in this area with that address.</p>` : ""); found.forEach((x, k) => $("hits").children[k].textContent = L[x[1]].a); };
const take = k => { if (!found[k]) return; const i = found[k][1]; $("q").value = L[i].a; $("hits").innerHTML = ""; select(i); look(i); };
$("hits").onclick = e => { const b = e.target.closest("button"); if (b) take(+b.dataset.k); }; $("q").onkeydown = e => { if (e.key === "Enter") take(0); if (e.key === "Escape") $("hits").innerHTML = ""; };

/* ---- labels */
let labs = [];
function makeLabels() {
  const toXY = (a, b) => { const o = D.ll; return [(a - o[0]) * o[2], (b - o[1]) * o[3]]; };
  labs = HOODS.map(([t, a, b]) => { const [x, y] = toXY(a, b); return { t, x, y, far: 1 }; }).concat(D.streets.filter(s => s[4] > 1200).map(s => ({ t: s[0], x: s[1], y: s[2] })));
  labs.forEach(l => { l.el = document.createElement("span"); l.el.textContent = l.t; if (!l.far) l.el.style.cssText = "font-weight:400;font-size:13px"; $("labels").append(l.el); });
}
function place() {
  const w = view.clientWidth, h = view.clientHeight, hi = cam.position.y > 1500, v = new T.Vector3(), used = [];
  for (const l of labs) { v.set(l.x, 12, -l.y); const d = v.distanceTo(cam.position); v.project(cam); let ok = v.z < 1 && (l.far ? hi : !hi && d < 2600 && cam.position.y > 60) && Math.abs(v.x) < .95 && Math.abs(v.y) < .95; const x = (v.x + 1) * w / 2, y = (1 - v.y) * h / 2; if (ok && used.some(u => Math.abs(u[0] - x) < 120 && Math.abs(u[1] - y) < 22)) ok = false; l.el.style.display = ok ? "" : "none"; if (ok) { used.push([x, y]); l.el.style.transform = `translate(${x}px,${y}px) translate(-50%,-50%)`; } }
}

/* ---- run */
function size() { const w = view.clientWidth, h = view.clientHeight; if (!w || !h) return; ren.setSize(w, h); cam.aspect = w / h; cam.updateProjectionMatrix(); dirty = true; }
const viewRO = new ResizeObserver(size); viewRO.observe(view);
let last = performance.now(), first = 3;
function frame(t) {
  requestAnimationFrame(frame); const dt = Math.min(.05, (t - last) / 1000); last = t; drive(dt);
  if (fly) { const k = Math.min(1, (t - fly.s) / 900), e = k < .5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2; cam.position.lerpVectors(fly.p0, fly.p, e); ctl.target.lerpVectors(fly.t0, fly.t, e); if (k >= 1) fly = null; dirty = true; }
  if (first && !--first) $("load").remove(); if (first) { dirty = true; ren.shadowMap.needsUpdate = true; }      // shadows settle over the first frames
  if (!dirty) return; dirty = false; if (cam.position.y < 5) cam.position.y = 5; if (!fly && !keys.size) ctl.update(); else cam.lookAt(ctl.target); aimSun(); { const c = cam.position, g = ctl.target, k = c.distanceTo(g) < 5000 ? .35 : 0; R3.near(g.x + (c.x - g.x) * k, g.z + (c.z - g.z) * k, c.y); } if (R3.tick(t)) dirty = true; ren.render(scene, cam); place();
}
async function start(saved) {
  let got = 0; const pull = async u => { const res = await fetch(u); if (!res.ok) throw Error(u + " " + res.status); const rd = res.body.getReader(), bits = []; for (;;) { const { done, value } = await rd.read(); if (done) break; bits.push(value); got += value.length; $("bar").value = got / 3300000; } return JSON.parse(await new Blob(bits).text()); };
  const photos = R3.start(() => dirty = true).catch(e => console.error("The aerial photo didn't load", e)); let Q; [D, Q] = await Promise.all([pull("data.json"), pull("city.json"), photos]); L = D.lots; $("src").textContent = `Lots are from the city's MapPLUTO ${D.v}, downloaded December 22, 2026.`;
  const sea = new T.Mesh(new T.PlaneGeometry(90000, 90000).rotateX(-Math.PI / 2), waterM); sea.position.y = -9; scene.add(sea); add(new T.PlaneGeometry(...R3.BASE).rotateX(-Math.PI / 2), photoM);
  const ribbon = (list, w, h, th) => { const p = [], q_ = []; for (const r of list) { const a = pts(r); for (let i = 0; i + 1 < a.length; i++) { const d = a[i + 1].clone().sub(a[i]).normalize(), n = new T.Vector2(-d.y, d.x).multiplyScalar(w / 2), q = [a[i].clone().add(n), a[i].clone().sub(n), a[i + 1].clone().sub(n), a[i + 1].clone().add(n)]; walls(cap([q], h, q_), h - th, h, p); } } add(geo(p), steelM, { castShadow: true }); add(geo(q_), photoM, { castShadow: true }); };
  ribbon(D.rail, 14, 32, 4); ribbon(D.road, 30, 26, 4);
  theme(); buildLots(); buildCity(Q); makeLabels();
  const by = new Map(L.map((l, i) => [l.b, i])); let s = saved; if (!s) try { s = JSON.parse(localStorage.getItem(KEY)); } catch (e) {}
  if (s && Array.isArray(s.c)) { for (const [b, c] of s.c) { if (!by.has(b) || !c || (c.z && !ZONES.some(z => z.z === c.z))) continue; const m = (c.m || []).map(x => by.get(x)).filter(x => x !== undefined), n = { ...c }; delete n.m; if (m.length) n.m = m; if (n.z || n.m) ch.set(by.get(b), n); } sel = by.get(s.s) ?? -1; }
  if (sel < 0) sel = by.get(START) ?? 0; if (!s) ch.set(sel, { z: "R9A", aff: true, u: 0 });
  size(); refresh(); const m = mid(sel), h = hOf(sel); cam.position.copy(V(m.x - 760, 620, m.y - 860)); ctl.target.copy(V(m.x, h * .35, m.y)); ctl.update(); aimSun(true); requestAnimationFrame(frame);
}
const hot = window.claude && window.claude.hot; if (hot && hot.snapshot) hot.snapshot(() => L ? pack() : null);
const boot = d => start(d && d.c ? d : null).catch(e => { $("lmsg").textContent = "The model didn't load. Reload the page to try again."; console.error(e); });
if (hot && hot.ready) hot.ready(boot); else boot(hot && hot.data);
}
