/* The subway laid over the city: a flat ribbon for each color, and a dot for each color at each station. Drawn twice, faint through whatever stands in front and solid where nothing does.
   Data: subway.json, written by ../subway.py. makeSubway(THREE, data) -> { group, names, size } */
function makeSubway(T, D) {
"use strict";
const hex = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16) / 255), rgb = D.colors.map(c => hex(c[1])), group = new T.Group(), K = { value: .001 };
/* widths are in feet up close and in pixels from far away. Lines that share a street spread apart as they get wider than their real spacing, about 36 ft */
const VS = `attribute vec2 aO; attribute vec2 aS; attribute vec2 aU; attribute vec3 aC; uniform float uK; uniform float uMin; uniform float uPx; uniform float uUp; varying vec2 vU; varying vec3 vC;
#include <fog_pars_vertex>
void main(){ vec3 p = position; float d = distance(cameraPosition, p), w = max(24., 5. * uK * d); vU = aU; vC = aC; p.xz += aS * max(0., w * 1.06 - 36.) + aO * max(uMin, uPx * uK * d); p.y += uUp + d * (.0016 + .0004 * uUp);
 vec4 mvPosition = viewMatrix * vec4(p, 1.); gl_Position = projectionMatrix * mvPosition;
#include <fog_vertex>
}`;
const FS = (dot) => `uniform float uA; varying vec2 vU; varying vec3 vC;
#include <fog_pars_fragment>
void main(){ ${dot ? "float r = length(vU), q = fwidth(r); if (r > 1.) discard; vec3 c = mix(vec3(1.), vec3(.07), smoothstep(.62 - q, .62 + q, r));" : "float r = abs(vU.x), q = fwidth(r); vec3 c = mix(vC, vC * .38, smoothstep(.74 - q, .74 + q, r));"} gl_FragColor = vec4(c, uA);
#include <fog_fragment>
}`;
const mat = (dot, seen) => new T.ShaderMaterial({ vertexShader: VS, fragmentShader: FS(dot), side: T.DoubleSide, transparent: true, depthWrite: false, depthTest: seen, fog: true,
  uniforms: { ...T.UniformsUtils.clone(T.UniformsLib.fog), uK: K, uA: { value: seen ? 1 : dot ? .6 : .58 }, uMin: { value: dot ? 11 : 12 }, uPx: { value: dot ? 2.3 : 2.5 }, uUp: { value: dot ? 1.5 : 1 } },
  ...(seen ? {} : { stencilWrite: true, stencilRef: dot ? 2 : 1, stencilFunc: T.NotEqualStencilFunc, stencilZPass: T.ReplaceStencilOp }) });      // so the faint copy isn't darker where it overlaps itself
const mesh = (a, ix, dot) => {
  const g = new T.BufferGeometry(); for (const [n, v, k] of [["position", a.p, 3], ["aO", a.o, 2], ["aS", a.s, 2], ["aU", a.u, 2], ["aC", a.c, 3]]) g.setAttribute(n, new T.Float32BufferAttribute(v, k)); g.setIndex(ix);
  for (const seen of [false, true]) { const m = new T.Mesh(g, mat(dot, seen)); m.frustumCulled = false; m.renderOrder = 20 + (dot ? 2 : 0) + (seen ? 1 : 0); group.add(m); }
};
{ const a = { p: [], o: [], s: [], u: [], c: [] }, ix = [];
  for (const [k, v] of D.lines) {
    const n = v.length / 5, at = i => [v[i * 5], v[i * 5 + 1]], way = i => { const [ax, ay] = at(i), [bx, by] = at(i + 1), l = Math.hypot(bx - ax, by - ay) || 1; return [(bx - ax) / l, (by - ay) / l]; };
    for (let i = 0; i < n; i++) {
      const [ax, ay] = way(Math.max(0, i - 1)), [bx, by] = way(Math.min(n - 2, i)); let mx = -(ay + by), my = ax + bx; const l = Math.hypot(mx, my) || 1; mx /= l; my /= l; const f = Math.min(2, 1 / Math.max(.3, mx * -ay + my * ax)), b = a.p.length / 3;
      for (const e of [-1, 1]) { a.p.push(v[i * 5], v[i * 5 + 4], -v[i * 5 + 1]); a.o.push(mx * f * e, -my * f * e); a.s.push(v[i * 5 + 2] / 100, -v[i * 5 + 3] / 100); a.u.push(e, 0); a.c.push(...rgb[k]); }
      if (i < n - 1) ix.push(b, b + 1, b + 2, b + 2, b + 1, b + 3);
    }
  }
  mesh(a, ix, false); }
{ const a = { p: [], o: [], s: [], u: [], c: [] }, ix = [];
  for (const [x, y, sx, sy, h, k] of D.stops) { const b = a.p.length / 3; for (const [u, w] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) { a.p.push(x, h, -y); a.o.push(u, w); a.s.push(sx / 100, -sy / 100); a.u.push(u, w); a.c.push(...rgb[k]); } ix.push(b, b + 1, b + 2, b, b + 2, b + 3); }
  mesh(a, ix, true); }
/* the letters and numbers after a station's name */
const colorOf = r => D.colors[r === "SIR" ? 10 : D.colors.findIndex(c => c[0].includes(r))][1];
const names = D.names.map(([t, x, y, r]) => { const R = r.split(" "); return { t, x, y, big: 1 - .05 * Math.min(9, R.length), w: t.length * 7 + R.length * 19 + 6, html: `<b></b>` + R.map(q => `<i style="background:${colorOf(q)}${"NQRW".includes(q) ? ";color:#111" : ""}">${q === "SIR" ? "SIR" : q}</i>`).join("") }; });
return { group, names, size: (fov, h) => { K.value = 2 * Math.tan(fov * Math.PI / 360) / Math.max(1, h); } };
}
