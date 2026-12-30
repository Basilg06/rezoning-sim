/* Moving around, the way Google Maps does it in 3D.
   Mouse: drag slides the city with the spot you grabbed staying under the pointer; Ctrl-drag or right-drag turns and tilts around the middle of the view; the wheel goes toward the pointer.
   Touch: one finger slides, two fingers pinch, twist and slide, and two fingers moving up or down together tilt.
   On the street, dragging looks around instead, and zooming works like a camera lens until you zoom out far enough to leave.
   makeMove(THREE, camera, element, { surface(x, y), start(), changed(), busy(), street(), boxing(), picking(), leave(), calm(), bounds() }) -> { target, update, tick, zoom, orbit, stop, off, maxTilt, gap } */
function makeMove(T, cam, el, o) {
"use strict";
const V3 = T.Vector3, UP = new V3(0, 1, 0), pos = cam.position, lim = (v, a, b) => Math.max(a, Math.min(b, v));
const FLAT = .12, GAP = 30, LOW = 6, TOP = 420000, WIDE = 68;      // FLAT: from here to level and up into the sky, rays stop getting much longer, so the far distance can't fling the view away. GAP: how near a zoom gets to a wall or roof
/* target: a point on the line of sight, about as far away as what is being looked at; shadows, lots and photos are loaded around it. gap: distance to the thing last pointed at */
const ctl = { target: new V3(), maxTilt: Math.PI * .497, off: false, gap: 1e6 }, own = new V3(1e9, 0, 0);
const at = e => { const r = el.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; }, middle = () => [el.clientWidth / 2, el.clientHeight / 2];
const face = () => cam.getWorldDirection(new V3()), ray = (x, y) => new V3(x / el.clientWidth * 2 - 1, 1 - y / el.clientHeight * 2, .5).unproject(cam).sub(pos).normalize();
const reach = () => o.street() ? 150 : Math.max(500, pos.y * 2.5);

ctl.update = () => { cam.lookAt(ctl.target); cam.updateMatrixWorld(); };
/* put the target where the line of sight meets the ground, or part of the way there if that is far off */
function anchor() { const d = face(); ctl.target.copy(pos).addScaledVector(d, lim(d.y < -.001 ? pos.y / -d.y : 1e9, 40, reach())); own.copy(ctl.target); }
/* move without turning */
function slide(v) {
  pos.add(v); pos.y = lim(pos.y, LOW, TOP); cam.updateMatrixWorld(); anchor();
  const b = o.bounds(), t = ctl.target, x = lim(t.x, b[0], b[2]) - t.x, z = lim(t.z, b[1], b[3]) - t.z; if (x || z) { pos.x += x; pos.z += z; t.x += x; t.z += z; own.copy(t); cam.updateMatrixWorld(); } o.changed();
}
/* turn (left is positive) and tilt (toward the horizon is positive) around a point */
function turn(yaw, tilt, p) {
  const pinned = !ctl.target.equals(own), right = new V3().setFromMatrixColumn(cam.matrixWorld, 0), phi = Math.acos(lim(-face().y, -1, 1)), a = pos.clone().sub(p), b = ctl.target.clone().sub(p);
  tilt = lim(phi + tilt, .01, Math.max(ctl.maxTilt, phi)) - phi; const high = t => a.clone().applyAxisAngle(right, t).y + p.y >= LOW - .5;
  if (tilt > 0 && !high(tilt)) { let lo = 0, hi = tilt; for (let k = 0; k < 12; k++) { const m = (lo + hi) / 2; if (high(m)) lo = m; else hi = m; } tilt = lo; }      // stop at the ground
  for (const v of [a, b]) v.applyAxisAngle(right, tilt).applyAxisAngle(UP, yaw); pos.copy(p).add(a); ctl.target.copy(p).add(b); if (!pinned) own.copy(ctl.target); ctl.update(); o.changed();
}
/* the point under the pointer on a level plane at height h */
const steep = s => s > FLAT ? s : FLAT / (1 + (FLAT - s) / (2 * FLAT));
function onPlane(x, y, h) { const r = ray(x, y), k = steep(-r.y); if (r.y > -FLAT) { const f = Math.sqrt(1 - k * k) / (Math.hypot(r.x, r.z) || 1); r.set(r.x * f, -k, r.z * f); } return r.multiplyScalar((pos.y - h) / -r.y).add(pos); }
/* what the pointer took hold of: the point itself, and the height of the plane it slides on. Things level with the camera or above it slide by their distance */
function hold(x, y) {
  const s = o.surface(x, y), d = s ? s.distanceTo(pos) : pos.distanceTo(ctl.target); if (s) ctl.gap = d;
  const h = pos.y - d * steep(s ? (pos.y - s.y) / d : -ray(x, y).y); return { h, p: s || onPlane(x, y, h) };
}
/* turn around what stands in the middle of the view; a lot the page just flew to keeps its own middle */
function pivot() { if (!ctl.target.equals(own)) return ctl.target.clone(); const s = o.surface(...middle()), d = s && s.distanceTo(pos); if (s) ctl.gap = d; return s && d < reach() * 1.1 ? s : ctl.target.clone(); }

/* ---- zoom: a > 0 goes in. Moving along the line to a point keeps that point where it is on the screen */
function dolly(a, p) {
  const r = p.clone().sub(pos), d = r.length(), far = Math.min(d, 7 * Math.max(Math.abs(pos.y - p.y), 120)); if (d < 1) return;
  let m = a > 0 ? Math.min(far * (1 - Math.exp(-a)), d - GAP) : -Math.max(far, 60) * (Math.exp(-a) - 1); if (a > 0 && m <= 0) return; if (a < 0 && r.y < 0) m = Math.max(m, (pos.y - TOP) / (-r.y / d));
  slide(r.multiplyScalar(m / d)); ctl.gap = Math.max(GAP, d - m);
}
let out = 0;
function lens(a, x, y) {
  if (a < 0 && cam.fov > WIDE - .1) { out -= a; if (out > .3) { out = 0; stop(); o.leave(); } return; } out = 0; const r = ray(x, y);
  cam.fov = lim(Math.atan(Math.tan(cam.fov * Math.PI / 360) * Math.exp(-a)) * 360 / Math.PI, 18, WIDE); cam.updateProjectionMatrix(); const q = ray(x, y), w = Math.atan2(r.x, r.z) - Math.atan2(q.x, q.z);
  turn(Math.atan2(Math.sin(w), Math.cos(w)), Math.asin(r.y) - Math.asin(q.y), pos.clone());
}
let left = 0, to = null, tx = 0, ty = 0, tt = 0, drift = null;      // left: zoom still to come; to: where it is heading; drift: a slide that was let go
function stop() { left = 0; to = null; drift = null; }
const begin = () => { stop(); o.start(); };
ctl.stop = () => { stop(); ctl.gap = 1e6; };
ctl.zoom = (a, x, y) => {
  if (o.busy()) return; if (x === undefined) [x, y] = middle(); o.start(); drift = null; const now = performance.now(); if (left * a < 0) left = 0;
  if (!to || now - tt > 500 || Math.hypot(x - tx, y - ty) > 4) { to = o.surface(x, y); if (to) ctl.gap = to.distanceTo(pos); else to = onPlane(x, y, pos.y - pos.distanceTo(ctl.target) * FLAT); tx = x; ty = y; }
  tt = now; left = lim(left + a, -2.5, 2.5); if (o.calm()) { const q = left; left = 0; zoomed(q); } o.changed();
};
const zoomed = q => o.street() ? lens(q, tx, ty) : dolly(q, to);
/* called once a frame */
ctl.tick = dt => {
  if (left) { let q = left * (1 - Math.exp(-dt * 15)); if (Math.abs(left - q) < .003) q = left; left -= q; zoomed(q); }
  if (drift) { slide(drift.clone().multiplyScalar(dt)); drift.multiplyScalar(Math.exp(-dt * 5.5)); if (drift.length() < Math.max(3, pos.y * .01)) drift = null; }
};
ctl.orbit = (yaw, tilt) => { o.start(); turn(yaw, tilt, o.street() ? pos.clone() : ctl.pivot = ctl.pivot || pivot()); };      // for the keyboard; ctl.pivot is cleared when the keys are let go

el.addEventListener("wheel", e => {
  e.preventDefault(); if (!e.deltaY) return; const u = e.deltaMode === 1 ? 33 : e.deltaMode === 2 ? 400 : 1, pinch = e.ctrlKey && Math.abs(e.deltaY) < 50;      // a pinch on a trackpad arrives as a small scroll with Ctrl
  ctl.zoom(lim(-e.deltaY * u * (pinch ? .01 : .0022), -.5, .5), ...at(e));
}, { passive: false });
el.addEventListener("dblclick", e => { if (!e.button && !o.picking()) ctl.zoom(.7, ...at(e)); });
el.addEventListener("contextmenu", e => e.preventDefault());

/* ---- dragging */
const ps = new Map(); let g = null, two = null;
const grip = (id, mode, x, y) => ({ id, mode, x0: x, y0: y, x, y, live: false, trail: [] });
function take() { begin(); g.live = true; if (g.mode === "pan") g.h = hold(g.x0, g.y0).h; else if (g.mode === "turn") g.p = pivot(); }
el.addEventListener("pointerdown", e => {
  if (e.isPrimary) ps.clear(); const p = at(e); ps.set(e.pointerId, p); two = null; if (e.button === 1) e.preventDefault(); if (o.busy()) { g = null; return; }
  if (ps.size > 1) { g = null; if (ps.size === 2) grab2(); return; } drift = null;
  const b = e.pointerType === "touch" ? 0 : e.button, main = o.street() ? "look" : "pan", mode = b === 2 ? (o.boxing() ? "pan" : o.street() ? "look" : "turn") : b === 1 || e.ctrlKey || e.metaKey ? (o.street() ? "look" : "turn") : ctl.off ? null : main;
  g = grip(e.pointerId, mode, ...p); try { if (mode) el.setPointerCapture(e.pointerId); } catch (e) {}
});
el.addEventListener("pointermove", e => {
  if (!ps.has(e.pointerId)) return; const [x, y] = at(e); if (e.pointerType === "mouse" && !e.buttons) return end(e); ps.set(e.pointerId, [x, y]); if (two) return move2();
  if (!g || g.id !== e.pointerId || !g.mode) return; if (!g.live) { if (Math.hypot(x - g.x0, y - g.y0) < 4) return; take(); }
  const dx = x - g.x, dy = y - g.y; if (g.mode === "pan") { const v = onPlane(g.x, g.y, g.h).sub(onPlane(x, y, g.h)); slide(v); const t = performance.now(); g.trail.push([t, v]); while (t - g.trail[0][0] > 90) g.trail.shift(); }
  else if (g.mode === "turn") turn(-dx * .0062, -dy * .0045, g.p); else { const k = cam.fov * Math.PI / 180 / el.clientHeight; turn(dx * k, dy * k, pos.clone()); }
  g.x = x; g.y = y;
});
function end(e) {
  if (!ps.delete(e.pointerId)) return;
  if (two) { two = null; const r = [...ps][0]; if (r && !ctl.off && !o.boxing()) { g = grip(r[0], o.street() ? "look" : "pan", ...r[1]); } return; }
  if (!g || g.id !== e.pointerId) return; const q = g, t = performance.now(); g = null; if (q.mode !== "pan" || !q.live || e.type !== "pointerup" || o.calm() || q.trail.length < 3 || t - q.trail[q.trail.length - 1][0] > 45) return;
  /* let go while moving: glide on for a moment */
  const v = q.trail.slice(1).reduce((a, s) => a.add(s[1]), new V3()).divideScalar(Math.max(16, q.trail[q.trail.length - 1][0] - q.trail[0][0]) / 1000), most = Math.max(200, pos.y * 5); if (v.length() > most) v.setLength(most); if (v.length() > Math.max(20, pos.y * .15)) { drift = v; o.changed(); }
}
for (const t of ["pointerup", "pointercancel", "lostpointercapture"]) el.addEventListener(t, end);

/* ---- two fingers */
const pair = () => { const [a, b] = [...ps.values()]; return { a, b, x: (a[0] + b[0]) / 2, y: (a[1] + b[1]) / 2, d: Math.max(20, Math.hypot(b[0] - a[0], b[1] - a[1])), r: Math.atan2(b[1] - a[1], b[0] - a[0]) }; };
function grab2() { begin(); const s = pair(); two = { s, was: s, mode: null, spin: false }; }
function move2() {
  const n = pair(), { s, was } = two; if (!two.mode) {
    const ma = [n.a[0] - s.a[0], n.a[1] - s.a[1]], mb = [n.b[0] - s.b[0], n.b[1] - s.b[1]], la = Math.hypot(...ma), lb = Math.hypot(...mb); if (Math.max(la, lb) < 8) return; if (Math.min(la, lb) < 3 && Math.max(la, lb) < 16) return;      // wait to see what both fingers do
    const up = m => Math.abs(m[1]) > Math.abs(m[0]) * 1.2; two.mode = !o.street() && up(ma) && up(mb) && ma[1] * mb[1] > 0 && Math.abs(s.a[0] - s.b[0]) > Math.abs(s.a[1] - s.b[1]) * .8 ? "tilt" : "free"; if (two.mode === "tilt") two.p = pivot(); else Object.assign(two, hold(s.x, s.y));
  }
  if (two.mode === "tilt") turn(0, -(n.y - was.y) * .006, two.p);
  else {
    slide(onPlane(was.x, was.y, two.h).sub(onPlane(n.x, n.y, two.h))); const z = Math.log(n.d / was.d); if (z) { if (o.street()) lens(z, n.x, n.y); else dolly(z, two.p); } if (!two) return;
    const w = r => Math.atan2(Math.sin(r), Math.cos(r)); if (two.spin) turn(w(n.r - was.r), 0, o.street() ? pos.clone() : two.p); else if (Math.abs(w(n.r - s.r)) > .14) two.spin = true;
  }
  two.was = n;
}
ctl.hold = hold; ctl.ray = ray; return ctl;
}
if (typeof module !== "undefined") module.exports = { makeMove };
