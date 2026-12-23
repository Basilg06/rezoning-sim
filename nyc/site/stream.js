/* Loads the city block by block around the camera. Big blocks with little detail stand far away; each is swapped for its four smaller, finer ones as the camera comes near.
   makeStream(THREE, city, index, changed) -> { group, picks, update, hide, lots... } */
function makeStream(T, R3, D, changed) {
"use strict";
const REFINE = 1.25, LOADS = 6, group = new T.Group(), picks = new T.Group(), nodes = new Map(), key = (l, x, y) => l + "/" + x + "_" + y, gone = new Set(), st = { bytes: 0, build: 0, worst: 0, made: 0, dropped: 0 }; let busy = 0, frameNo = 0, ready = [], held = 0;
const small = Math.min(innerWidth, innerHeight) < 600, quad = new Float32Array([0, 0, 0, 1, 0, 0, 1, 1, 0, 0, 1, 0]); let BUDGET = (small ? 60 : 220) * 1e6;
for (const [lv, x, y, box, size] of D.tiles) { const s = D.size[lv]; nodes.set(key(lv, x, y), { lv, x, y, s, size, cx: (x + .5) * s, cy: (y + .5) * s, box, state: 0, seen: 0, kids: [] }); }
/* files are gzipped on disk, since not every host squeezes them on the way */
const unzip = r => { if (!r.ok) throw Error(r.status); return new Response(r.body.pipeThrough(new DecompressionStream("gzip"))); };
const roots = []; nodes.forEach(n => { const p = nodes.get(key(n.lv + 1, n.x >> 1, n.y >> 1)); if (p) { p.kids.push(n); n.up = p; } else roots.push(n); });
const far = (n, c) => { const dx = Math.max(n.cx + n.box[0] - c.x, 0, c.x - n.cx - n.box[2]), dy = Math.max(n.cy + n.box[1] + c.z, 0, -c.z - n.cy - n.box[3]), dz = Math.max(0, c.y - n.box[4]); return Math.hypot(dx, dy, dz); };

function build(n, buf) {
  const t0 = performance.now(), hl = new Uint32Array(buf, 0, 1)[0], H = JSON.parse(new TextDecoder().decode(new Uint8Array(buf, 4, hl))); let at = 4 + hl; const take = (A, k) => { const a = new A(buf, at, H.n[k]); at += a.byteLength + (4 - a.byteLength % 4) % 4; return a; };
  const lot = take(Uint32Array, "lot"), prop = take(Uint8Array, "prop"), h = take(Uint16Array, "h"), bw = take(Uint32Array, "bw"), br = take(Uint32Array, "br"), wall = take(Int16Array, "wall"), vert = take(Int16Array, "vert"), idx = take(H.big ? Uint32Array : Uint16Array, "idx");
  const nw = wall.length / 6, nv = vert.length / 4, C = new Uint8Array(nw * 4), P = new Uint8Array(nw * 4), I = new Uint8Array(nw * 4), J = new Uint8Array(nv * 4), byLot = new Map(), u32 = a => new Uint32Array(a.buffer), pu = new Uint32Array(prop.buffer.slice(prop.byteOffset, prop.byteOffset + prop.length)), Cu = u32(C), Pu = u32(P), Iu = u32(I), Ju = u32(J);
  for (let b = 0; b < lot.length; b++) { const i = lot[b], id = (i >> 16 & 255) | (i & 65280) | (i & 255) << 16 | (i && gone.has(i - 1) ? 1 << 24 : 0); Cu.fill(pu[b * 2], bw[b], bw[b + 1]); Pu.fill(pu[b * 2 + 1], bw[b], bw[b + 1]); Iu.fill(id, bw[b], bw[b + 1]); Ju.fill(id, br[b], br[b + 1]); if (i) { const q = byLot.get(i - 1); if (q) q.push(b); else byLot.set(i - 1, [b]); } }
  const wg = new T.InstancedBufferGeometry(), ib = new T.InstancedInterleavedBuffer(wall, 6, 1), inst = a => new T.InstancedBufferAttribute(a, 4); wg.setAttribute("position", new T.BufferAttribute(quad, 3)); wg.setIndex([0, 1, 2, 0, 2, 3]); wg.setAttribute("iA", new T.InterleavedBufferAttribute(ib, 4, 0)); wg.setAttribute("iB", new T.InterleavedBufferAttribute(ib, 2, 4)); wg.setAttribute("iC", inst(C)); wg.setAttribute("iD", inst(P)); wg.setAttribute("iId", inst(I)); wg.instanceCount = nw;
  const rg = new T.BufferGeometry(), vb = new T.InterleavedBuffer(vert, 4); rg.setAttribute("position", new T.InterleavedBufferAttribute(vb, 3, 0)); rg.setAttribute("aN", new T.InterleavedBufferAttribute(vb, 1, 3)); rg.setAttribute("iId", new T.BufferAttribute(J, 4)); rg.setIndex(new T.BufferAttribute(idx, 1));
  const [x0, y0, x1, y1, z1] = n.box, sp = new T.Sphere(new T.Vector3((x0 + x1) / 2, z1 / 2, -(y0 + y1) / 2), Math.hypot(x1 - x0, y1 - y0, z1) / 2); wg.boundingSphere = rg.boundingSphere = sp;
  n.mesh = [[wg, R3.S.wall, R3.S.wallD, R3.S.wallP], [rg, R3.S.roof, R3.S.roofD, R3.S.roofP]].map(([g, m, d, p]) => { const a = new T.Mesh(g, m), b = new T.Mesh(g, p); a.customDepthMaterial = d; a.receiveShadow = true; for (const q of [a, b]) { q.position.set(n.cx, 0, -n.cy); q.updateMatrix(); q.matrixAutoUpdate = false; q.visible = false; } group.add(a); picks.add(b); return [a, b]; });
  Object.assign(n, { state: 2, byLot, bw, br, I, J, tris: nw * 2 + idx.length / 3, walls: nw, gpu: buf.byteLength + nw * 12 + nv * 4 }); held += n.gpu; st.made++; const ms = performance.now() - t0; st.build += ms; st.worst = Math.max(st.worst, ms);
}
function drop(n) { n.mesh.forEach(([a, b]) => { group.remove(a); picks.remove(b); a.geometry.dispose(); }); held -= n.gpu; n.mesh = n.byLot = n.I = n.J = null; n.state = 0; st.dropped++; }
function flag(n, i, on) { const bs = n.byLot.get(i); if (!bs) return; for (const b of bs) { for (let k = n.bw[b]; k < n.bw[b + 1]; k++) n.I[k * 4 + 3] = on; for (let k = n.br[b]; k < n.br[b + 1]; k++) n.J[k * 4 + 3] = on; } for (const [a] of n.mesh) a.geometry.attributes.iId.needsUpdate = true; }
function hide(i, on) { if (on) gone.add(i); else gone.delete(i); nodes.forEach(n => { if (n.state === 2) flag(n, i, on ? 1 : 0); }); }

/* choose what to show from where the camera is, and ask for what is missing; true if the picture changed */
let shown = new Set(), casts = null;
function update(c, shadows, look) {
  frameNo++; let changedNow = false; if (ready.length) { ready.sort((a, b) => a[0].want - b[0].want); const t0 = performance.now(); do build(...ready.shift()); while (ready.length && performance.now() - t0 < 4); changedNow = true; }      // about 4 ms of new blocks per frame
  const show = new Set(), want = [], ask = (n, d) => { n.seen = n.asked = frameNo; const x = n.cx - c.x, z = -n.cy - c.z; n.side = look && d > 0 && x * look.x + z * look.z < .7 * Math.hypot(x, z) - n.s * .7; if (!n.state) want.push([n.side ? d * 2 + 1500 : d, n]); n.want = d; };
  const fine = n => n.kids.length && far(n, c) < REFINE * n.s, whole = n => n.state === 2 || fine(n) && n.kids.every(whole);
  /* a block that should be finer stays up until all four parts can stand in for it; one that isn't loaded shows whatever parts there are */
  (function visit(list) { for (const n of list) { n.seen = frameNo; if (fine(n)) { if (n.state === 2 && !n.kids.every(whole)) { show.add(n); (function kids(m) { for (const k of m.kids) { if (fine(k)) kids(k); else ask(k, far(k, c)); if (k.state === 2) k.seen = frameNo; } })(n); } else visit(n.kids); } else { ask(n, far(n, c)); if (n.state === 2) show.add(n); else (function parts(m) { for (const k of m.kids) if (k.state === 2) { show.add(k); k.seen = frameNo; } else parts(k); })(n); } } })(roots);
  if (want.length && busy < LOADS) { want.sort((a, b) => a[0] - b[0]); for (const [, n] of want.slice(0, LOADS - busy)) { n.state = 1; busy++; fetch(`t/${key(n.lv, n.x, n.y)}.bin`).then(r => unzip(r).arrayBuffer()).then(b => { st.bytes += b.byteLength; ready.push([n, b]); }).catch(e => { n.state = 3; console.error("block didn't load", key(n.lv, n.x, n.y), e); }).finally(() => { busy--; changed(); }); } }
  if (casts !== shadows) { casts = shadows; shown.forEach(n => n.mesh && n.mesh.forEach(([a]) => a.castShadow = casts && n.lv < 2)); changedNow = true; }
  for (const n of shown) if (!show.has(n)) { if (n.mesh) n.mesh.forEach(([a, b]) => a.visible = b.visible = false); changedNow = true; }
  for (const n of show) if (!shown.has(n)) { n.mesh.forEach(([a, b]) => { a.visible = b.visible = true; a.castShadow = casts && n.lv < 2; }); changedNow = true; }
  shown = show; if (held > BUDGET) { const old = [...nodes.values()].filter(n => n.state === 2 && n.seen < frameNo - 30 && n.up).sort((a, b) => a.seen - b.seen); while (held > BUDGET * .85 && old.length) drop(old.shift()); }
  if (ready.length) changed(); return changedNow;
}

/* ---- lots: numbers run block by block, so a lot's number says which file it is in */
const L = []; const blocks = D.lots.map(([x, y, i0, n]) => ({ x, y, i0, n, state: 0 })), at = new Map(blocks.map(b => [b.x + "_" + b.y, b])); const live = []; L.length = blocks.reduce((a, b) => a + b.n, 0); let onLots = () => {};
function loadLots(b) {
  if (!b.p) b.p = fetch(`l/${b.x}_${b.y}.bin`).then(r => unzip(r).json()).then(ls => { ls.forEach((l, k) => { let x0 = 1e9, x1 = -1e9, y0 = 1e9, y1 = -1e9; for (const r of l.r) for (let e = 0; e < r.length; e += 2) { x0 = Math.min(x0, r[e]); x1 = Math.max(x1, r[e]); y0 = Math.min(y0, r[e + 1]); y1 = Math.max(y1, r[e + 1]); } l.at = [(x0 + x1) / 20, (y0 + y1) / 20, Math.hypot(x1 - x0, y1 - y0) / 20]; l.k = b.x + "_" + b.y; L[b.i0 + k] = l; }); b.state = 2; live.push(b); onLots(b); changed(); }).catch(e => { b.p = null; throw e; });
  return b.p;
}
const blockOf = i => { let a = 0, z = blocks.length - 1; while (a < z) { const m = a + z + 1 >> 1; if (blocks[m].i0 <= i) a = m; else z = m - 1; } return blocks[a]; }, need = i => L[i] ? Promise.resolve() : loadLots(blockOf(i));
/* lots within r feet of (x, y) */
function lotsNear(x, y, r) { const s = D.size[0], out = []; for (let i = Math.floor((x - r) / s); i <= Math.floor((x + r) / s); i++) for (let j = Math.floor((y - r) / s); j <= Math.floor((y + r) / s); j++) { const b = at.get(i + "_" + j); if (b && Math.hypot(Math.max(i * s - x, 0, x - (i + 1) * s), Math.max(j * s - y, 0, y - (j + 1) * s)) < r) out.push(b); } return out; }
const wantLots = (x, y, r) => Promise.all(lotsNear(x, y, r).filter(b => b.state < 2).map(loadLots));
/* go through the lots that are loaded; the full list is mostly holes */
const each = f => { for (const b of live) for (let i = b.i0, z = b.i0 + b.n; i < z; i++) f(L[i], i); }, find = f => { for (const b of live) for (let i = b.i0, z = b.i0 + b.n; i < z; i++) if (f(L[i], i)) return i; return -1; };
/* of the blocks in front of the camera within r feet: how many are up, and how many there are */
const nearby = r => { let a = 0, b = 0; nodes.forEach(n => { if (n.asked === frameNo && frameNo && !n.side && n.want < r) { b++; if (n.state >= 2) a++; } }); return [a, b]; };
return { group, picks, nearby, update, hide, L, each, find, need, wantLots, lotsNear, byKey: k => at.has(k) ? loadLots(at.get(k)) : Promise.resolve(), set onLots(f) { onLots = f; }, set budget(mb) { BUDGET = mb * 1e6; }, stats: () => ({ shown: [0, 1, 2, 3].map(l => [...shown].filter(n => n.lv === l).length), walls: [...shown].reduce((a, n) => a + n.walls, 0), triangles: [...shown].reduce((a, n) => a + n.tris, 0), held: [...nodes.values()].filter(n => n.state === 2).length, gpuMB: +(held / 1e6).toFixed(1), limitMB: BUDGET / 1e6, blockMB: +(st.bytes / 1e6).toFixed(1), photoMB: +(R3.bytes() / 1e6).toFixed(1), waiting: busy + ready.length, buildMs: +(st.build / Math.max(1, st.made)).toFixed(2), worstBuildMs: +st.worst.toFixed(1), made: st.made, dropped: st.dropped, lots: blocks.filter(b => b.state === 2).length }) };
}
