/* How the city is drawn: walls with drawn windows, roofs and ground covered with the aerial photo. Nothing here depends on how big the city is. */
function makeCity(T, ren, cam) {
"use strict";
const small = Math.min(innerWidth, innerHeight) < 600, gl2 = ren.capabilities.isWebGL2, CLIP = [[1024, small ? 2 : 4], [4096, small ? 2 : 4], [16384, 2]];      // photo levels: feet per square, squares kept across. Each is one wrapped texture that follows the camera
const U = { night: { value: 0 }, sky: { value: new T.Color("#dfe6ea") }, base: { value: null }, baseAt: { value: new T.Vector4(0, 0, 1, 1) }, zone: { value: null }, zoneAt: { value: new T.Vector4(0, 0, 1, 1) }, zoneOn: { value: 0 }, pick: { value: null }, pickOn: { value: 0 }, clip: CLIP.map(([ft, n]) => ({ tex: { value: null }, slot: { value: Array.from({ length: n * n }, () => new T.Vector3(1e6, 1e6, 0)) } })) };

const EDGE = `uniform vec3 uSky; uniform vec3 uCam; uniform float uNight; float edge = 1.;`;
/* zoning colors: a flat map of the lots, laid over whatever stands on them */
const ZONE = `uniform sampler2D uZone; uniform sampler2D uPick; uniform vec4 uZoneAt; uniform float uZoneOn; uniform float uPickOn; float picked = 0.;
vec3 zoned(vec3 c, vec2 p, float k){ vec2 q = (p - uZoneAt.xy) / uZoneAt.zw; if (q.x < 0. || q.y < 0. || q.x > 1. || q.y > 1.) return c; float g = dot(c, vec3(.3, .59, .11));
 if (uZoneOn > .5) { vec4 z = texture2D(uZone, q); c = mix(c, z.rgb * (.42 + .72 * g), z.a * k); }
 if (uPickOn > .5) { picked = texture2D(uPick, q).a; c = mix(c, vec3(1., .86, .05) * (.5 + .75 * g), picked * min(1., k + .12)); } return c; }\n`;
const zu = { uZone: U.zone, uZoneAt: U.zoneAt, uZoneOn: U.zoneOn, uPick: U.pick, uPickOn: U.pickOn };
const hook = (m, vs, vb, fs, fb, extra = {}, vn = "", vp = "") => { m.onBeforeCompile = s => {
  Object.assign(s.uniforms, { uSky: U.sky, uNight: U.night, uCam: { value: cam.position } }, zu, extra);      // three.js gives this kind of material no camera position of its own
  s.vertexShader = "varying vec3 vW;\n" + vs + s.vertexShader.replace("#include <begin_vertex>", (vp || "#include <begin_vertex>") + "\nvW = (modelMatrix * vec4(transformed, 1.)).xyz;\n" + vb).replace("#include <beginnormal_vertex>", vn || "#include <beginnormal_vertex>");
  s.fragmentShader = "varying vec3 vW;\n" + EDGE + ZONE + fs + s.fragmentShader.replace("#include <color_fragment>", fb).replace("#include <fog_fragment>", "#include <fog_fragment>\ngl_FragColor.rgb = mix(uSky, gl_FragColor.rgb, edge);");
}; m.customProgramCacheKey = () => vs + vp.length + "|" + fs.length + "|" + fb; return m; };      // or three.js would share one shader between materials that differ only here

/* ---- roofs and ground */
const PHOTO = `uniform sampler2D uBase; uniform vec4 uBaseAt;
${gl2 ? CLIP.map(([, n], k) => `uniform sampler2D uTex${k}; uniform vec3 uSlot${k}[${n * n}];`).join("\n") : ""}
vec3 photo(vec3 w){ vec4 a = texture2D(uBase, (w.xz - uBaseAt.xy) / uBaseAt.zw); vec3 c = a.rgb; edge = a.a;
${gl2 ? CLIP.map(([ft, n], k) => `{ vec2 t = floor(w.xz / ${ft}.); vec2 s = mod(t, ${n}.); vec3 k = uSlot${k}[int(s.y) * ${n} + int(s.x)]; vec2 g = w.xz / ${n * ft}.; vec3 d = textureGrad(uTex${k}, fract(g), dFdx(g), dFdy(g)).rgb; c = mix(c, d, all(lessThan(abs(k.xy - t), vec2(.5))) ? k.z : 0.); }`).reverse().join("\n") : ""} return c; }`;
const pu = { uBase: U.base, uBaseAt: U.baseAt }; U.clip.forEach((c, k) => { pu["uTex" + k] = c.tex; pu["uSlot" + k] = c.slot; });
const PH = "vec3 ph = photo(vW); float gy = dot(ph, vec3(.3, .59, .11)); diffuseColor.rgb *= zoned(mix(vec3(gy), ph, 1.12), vW.xz, .72) * mix(1.07, .5, uNight);", ground = o => hook(new T.MeshLambertMaterial({ side: T.DoubleSide, ...o }), "", "", PHOTO, PH, pu);

const plain = o => hook(new T.MeshLambertMaterial({ side: T.DoubleSide, ...o }), "", "", "", "diffuseColor.rgb = zoned(diffuseColor.rgb, vW.xz, .72);");

const bits = hook(new T.MeshLambertMaterial({ side: T.DoubleSide, vertexColors: true }), "", "", "", "diffuseColor.rgb = zoned(diffuseColor.rgb * vColor, vW.xz, .72);");      // roofs, porches and other solid colored pieces
let have = CLIP.map(() => new Set()), busy = CLIP.map(() => 0), onload = () => {}, bytes = 0;
/* fetch a file piece by piece, so the loading screen can say how far along it is. If nothing comes back for a while, or the connection drops, try again */
const read = async (u, size, on) => {
  for (let n = 1; ; n++) {
    const stop = new AbortController(); let timer = 0; const beat = (ms = 10000) => { clearTimeout(timer); timer = setTimeout(() => stop.abort(), ms); };
    try {
      beat(n > 1 ? 10000 : 5000); const r = await fetch(u, { signal: stop.signal }); if (!r.ok) throw Object.assign(Error(u + " " + r.status), { gone: r.status === 404 }); const got = [], g = r.body.getReader(); let k = 0;
      for (;;) { const { done, value } = await g.read(); if (done) break; beat(); got.push(value); k += value.length; if (on) on(Math.min(.99, k / size)); }
      if (on) on(1); return new Blob(got, { type: r.headers.get("content-type") || "" });
    } catch (e) { if (n > 2 || e.gone) throw e; await new Promise(r => setTimeout(r, 400 * n)); } finally { clearTimeout(timer); }
  }
};
const load = (u, ready) => { const t = new T.Texture(); t.minFilter = T.LinearMipmapLinearFilter; t.anisotropy = Math.min(8, ren.capabilities.getMaxAnisotropy()); t.flipY = false; t.wrapS = t.wrapT = T.ClampToEdgeWrapping; return bitmap(u, ready).then(b => { t.image = b; t.needsUpdate = true; return t; }); };
const bitmap = async (u, ready) => { let b = ready; if (b) b = await b; else b = await read(u); bytes += b.size; try { return await createImageBitmap(b); } catch (e) { return await new Promise((ok, no) => { const i = new Image(); i.onload = () => ok(i); i.onerror = no; i.src = URL.createObjectURL(b); }); } };
async function start(changed, on) {
  onload = changed; const J = async u => JSON.parse(await (await read("p/" + u)).text()), [t, at, ...l] = await Promise.all([load("p/all.webp", read("p/all.webp", 1.4e6, on)), J("all.json"), ...CLIP.map((_, k) => J(k + ".json"))]); U.base.value = t; U.baseAt.value.set(...at);
  if (gl2) CLIP.forEach(([, n], k) => { have[k] = new Set(l[k].map(q => q[0] + "," + (-q[1] - 1))); const s = new T.DataTexture(null, n * 1024, n * 1024, T.RGBAFormat); s.minFilter = T.LinearMipmapLinearFilter; s.magFilter = T.LinearFilter; s.wrapS = s.wrapT = T.RepeatWrapping; s.generateMipmaps = true; s.anisotropy = t.anisotropy; s.needsUpdate = true; U.clip[k].tex.value = s; });
}
/* bring in the squares around (x, z), nearest first; each new one replaces the one a full patch away */
function near(x, z, h) {
  if (!gl2 || !U.clip[0].tex.value) return;
  CLIP.forEach(([ft, n], lv) => {
    if (busy[lv] > 3 || lv === 0 && h > 5200 || lv === 1 && h > 24000) return; const cx = Math.round(x / ft), cz = Math.round(z / ft), want = [], slot = U.clip[lv].slot.value;
    for (let i = cx - n / 2; i < cx + n / 2; i++) for (let j = cz - n / 2; j < cz + n / 2; j++) if (have[lv].has(i + "," + j)) { const s = ((j % n) + n) % n * n + ((i % n) + n) % n, k = slot[s]; if ((k.x !== i || k.y !== j) && (!k.w || k.w !== i + "," + j)) want.push([Math.hypot(i + .5 - x / ft, j + .5 - z / ft), i, j, s]); }
    want.sort((a, b) => a[0] - b[0]);
    for (const [, i, j, s] of want.slice(0, 4 - busy[lv])) {
      const k = slot[s], tag = i + "," + j; k.w = tag; busy[lv]++;
      bitmap(`p/${lv}/${i}_${-j - 1}.webp`).then(b => { if (k.w !== tag) return; const t = new T.Texture(b); t.flipY = false; k.set(1e6, 1e6, 0); ren.copyTextureToTexture(new T.Vector2(s % n * 1024, Math.floor(s / n) * 1024), t, U.clip[lv].tex.value); if (b.close) b.close(); k.set(i, j, 0); k.w = null; k.t = performance.now(); })
        .catch(e => { have[lv].delete(tag); if (k.w === tag) k.w = null; }).finally(() => { busy[lv]--; onload(); });
    }
  });
}
/* fade new tiles in; true while something is still changing */
function tick(now) { let go = false; for (const c of U.clip) for (const k of c.slot.value) if (k.t) { k.z = Math.min(1, (now - k.t) / 350); if (k.z >= 1) k.t = 0; else go = true; } return go; }

/* ---- walls. Per corner: aF = feet along the wall, feet above ground, wall length, wall top; aS = floor height, style, flags, chance */
const FACADE = `varying vec4 vF; varying vec4 vS; varying vec3 vN;
float cover(float x, float p, float a, float b, float w){ w = max(w, 1e-4); float u = x + w * .5, v = x - w * .5; float fu = floor(u / p), fv = floor(v / p); return clamp(((fu - fv) * (b - a) + clamp(u - fu * p - a, 0., b - a) - clamp(v - fv * p - a, 0., b - a)) / w, 0., 1.); }
float hash(vec2 p){ p = fract(p * vec2(.1031, .1030) + 1.7); p += dot(p, p.yx + 33.33); return fract((p.x + p.y) * p.x * 7.3); }
vec3 glow = vec3(0.);                                          /* sky seen in the glass; not dimmed by shade on the wall */
vec3 facade(vec3 wall, out float lit){
  float x = vF.x, y = vF.y, len = vF.z, top = vF.w, fh = vS.x, st = floor(vS.y + .5), fl = floor(vS.z + .5), sd = vS.w; lit = 0.;
  bool blank = mod(fl, 2.) > .5, shop = fl > 1.5; vec2 px = vec2(fwidth(x), fwidth(y)); float grain = hash(floor(vec2(x * 1.4, y * 2.9)));
  float near1 = 1. - smoothstep(.25, .9, max(px.x, px.y)); vec3 c = wall;
  bool side_ = st > 8.5 && st < 9.5, metal = st > 12.5 && st < 13.5, dock = st > 3.5 && st < 4.5 || metal; if (st > 11.5 && st < 12.5) x += mod(floor(y / fh), 2.) * 5.5;      /* staggered windows */
  if (side_) c *= 1. - .17 * cover(y, .5, 0., .09, px.y); if (metal) c *= 1. - .2 * cover(x, 1.1, 0., .3, px.x);
  if (st < 4.5) c *= 1. - .11 * cover(y, .74, 0., .1, px.y) + (grain - .5) * .09 * near1;
  c *= .97 + .06 * hash(floor(vec2(x / 23., y / 17.)) + sd);
  if (blank || len < 5.) return c * .95;
  /* window layout for each style: bay width, opening (left, right) and (bottom, top) inside a bay and floor, glass tone */
  float bay = 9.5, a = .32, b = .68, s0 = .27, s1 = .8, sill = 1.; vec3 gl = vec3(.23, .27, .31), trim = mix(wall, vec3(.86, .84, .79), .6);
  if (st < .5) { bay = 10.; a = .33; b = .67; s0 = .3; s1 = .8; trim = vec3(.9, .9, .88); }
  else if (st < 1.5) { bay = 8.6; a = .3; b = .7; s0 = .24; s1 = .8; }
  else if (st < 2.5) { bay = 13.; a = .22; b = .78; s0 = .28; s1 = .8; trim = mix(wall, vec3(.75), .35); }
  else if (st < 3.5) { bay = 17.; a = .1; b = .9; s0 = .22; s1 = .84; gl = vec3(.30, .35, .37); }
  else if (st < 4.5) { bay = 21.; a = .2; b = .8; s0 = .0; s1 = .68; }
  else if (st < 5.5) { bay = 5.; a = .035; b = .965; s0 = .02; s1 = .985; sill = 0.; }
  else if (st < 6.5) { bay = 14.; a = .06; b = .8; s0 = .06; s1 = .92; sill = 0.; gl = vec3(.30, .38, .43); }
  else if (st < 7.5) { bay = 11.5; a = .16; b = .86; s0 = .12; s1 = .86; sill = 0.; gl = vec3(.26, .32, .36); }
  else if (side_) { bay = 9.8; a = .32; b = .68; s0 = .3; s1 = .82; trim = vec3(.93, .93, .91); }
  else if (st > 9.5 && st < 10.5) { bay = 13.; a = .08; b = .92; s0 = .06; s1 = .9; sill = 0.; gl = vec3(.27, .33, .37); }
  else if (st > 10.5 && st < 11.5) { bay = 8.4; a = .24; b = .76; s0 = .3; s1 = .86; sill = 0.; }
  else if (st > 11.5 && st < 12.5) { bay = 11.; a = .14; b = .62; s0 = .1; s1 = .9; sill = 0.; gl = vec3(.25, .31, .35); }
  else if (metal) { bay = 22.; a = .06; b = .94; s0 = .66; s1 = .88; sill = 0.; gl = vec3(.34, .39, .41); }
  else { bay = 30.; a = .0; b = 1.; s0 = .34; s1 = .84; sill = 0.; gl = vec3(.25, .30, .34); }
  float n = max(1., floor(len / bay + .35)); if (st < 11.5 || metal) bay = len / n; float floors = max(1., floor((top - 1.5) / fh + .25)); float yy = y; float row = floor(y / fh), col = floor(x / bay);
  float in_ = step(y, floors * fh);
  bool low = y < min(fh, 15.) && row < .5; vec3 V = normalize(uCam - vW), Nn = normalize(vN); if (dot(V, Nn) < 0.) Nn = -Nn; vec3 R = reflect(-V, Nn);
  vec3 mirror = mix(vec3(.80, .85, .88), vec3(.42, .58, .74), clamp(R.y * 1.6, 0., 1.)); mirror = mix(mix(vec3(.60, .66, .71), vec3(.43, .44, .44), smoothstep(-.08, -.75, R.y)), mirror, smoothstep(-.10, .08, R.y)); float fr = .1 + .55 * pow(1. - abs(dot(V, Nn)), 3.);
  float cell = max(px.x / bay, px.y / fh), h = mix(hash(vec2(col, row) + sd * 91.), .5, smoothstep(.35, 1.1, cell)), h2 = hash(vec2(row, col) + sd * 47.);
  if (st > 4.5 && st < 5.5) {                                  /* curtain wall: the building's color is its glass */
    float pane = cover(x, bay, a * bay, b * bay, px.x), band = cover(y, fh, fh * .13, fh * .985, px.y); vec3 g = wall * (.8 + .28 * h); g = mix(g, mirror * mix(vec3(1.), wall * 1.5, .55), .34 + fr);
    vec3 sp = mix(wall * .8, mirror, .3 + fr * .6); c = mix(sp, g, band); c = mix(mix(wall, vec3(.75), .35) * .85, c, mix(1., pane, .7)); glow = mirror * mix(vec3(1.), wall * 1.35, .45) * (.6 + .4 * band) * (.13 + .34 * fr) * smoothstep(-1.1, .2, R.y); lit = band * pane * step(.66, h2) * (.5 + .5 * h); if (low && shop) c = mix(c, vec3(.2, .24, .27), .5); return c;
  }
  if (low && (shop || dock)) {                 /* shopfronts, or roll-down doors on garages */
    float ht = min(fh, 15.);
    if (shop) { float g = cover(x, bay, bay * .07, bay * .93, px.x) * cover(y, 99., 1.8, ht * .74, px.y), sign_ = cover(y, 99., ht * .77, ht * .97, px.y); vec3 sg = mix(vec3(.25, .24, .23), .5 + .5 * cos(6.283 * (hash(vec2(floor(x / bay / 2.), sd * 31.)) + vec3(0., .33, .67))), .22) * .8; c = mix(mix(c * .75, sg, sign_ * .7), mix(vec3(.2, .22, .23), mirror, fr), g); lit = g * .7; }
    else { float k = hash(vec2(col, sd * 13.)), g = cover(x, bay, bay * .18, bay * .82, px.x) * cover(y, 99., 0., ht * .72, px.y); vec3 dr = mix(vec3(.62, .63, .62), vec3(.36, .42, .44), k) * (1. - .16 * cover(y, .9, 0., .3, px.y)); c = mix(c, k > .3 ? dr : c * .92, g); }
    return c;
  }
  bool balc = st > 9.5 && st < 10.5 && mod(col, 2.) < .5; if (balc && y < floors * fh) { c = mix(c * .62, vec3(.80, .81, .80), cover(y, fh, 0., .8, px.y)); }      /* recessed balconies in every other bay */
  float wx = cover(x, bay, a * bay, b * bay, px.x), wy = cover(y, fh, s0 * fh, s1 * fh, px.y), w = wx * wy * in_;
  float fx = cover(x, bay, a * bay - .45, b * bay + .45, px.x), fy = cover(y, fh, s0 * fh - .55, s1 * fh + .6, px.y); c = mix(c, trim, sill * clamp(fx * fy * in_ - w, 0., 1.) * .75);
  vec3 g = mix(gl * (.72 + .5 * h), vec3(.72, .70, .64), step(.8, h) * .5 * step(st, 2.5)); g = mix(g, mirror, .16 + fr * .8); glow = mirror * w * (.04 + .3 * fr) * smoothstep(-1.1, .2, R.y);
  float bars = st < 1.5 || side_ ? cover(y, fh, fh * (s0 + s1) * .5 - .14, fh * (s0 + s1) * .5 + .14, px.y) : st < 3.5 ? max(cover(x - a * bay, 4., 0., .28, px.x), st > 2.5 ? cover(y - s0 * fh, 3., 0., .25, px.y) : 0.) : cover(x - a * bay, 5., 0., .25, px.x);
  g = mix(g, st < .5 || side_ ? vec3(.88) : trim * .75, bars * .8); if (st > 5.5) c *= 1. - .12 * cover(y, fh, 0., .5, px.y) * in_; lit = w * step(.7, h2) * (.45 + .55 * h) * (1. - bars * .6);
  if (st > 10.5 && st < 11.5) c = mix(c, wall * vec3(.50, .49, .48), wx * (1. - wy) * in_);      /* dark panels between windows, so the piers read as tall stripes */
  if (balc) { g *= .72; float r = cover(y, fh, .8, 4., px.y) * wx * in_; c = mix(c, g, w); return mix(c, mix(vec3(.62, .66, .68), c, .45), r * (.55 + .45 * cover(x, .5, 0., .12, px.x))); }
  return mix(c, g, w);
}`;
const FB = "float lit; vec3 nq = normalize(vN); if (dot(uCam - vW, nq) < 0.) nq = -nq; diffuseColor.rgb *= zoned(facade(vColor, lit), vW.xz - nq.xz * 6., .55); glow *= 1. - .7 * max(uZoneOn, picked);";
const lit = m => { const f = m.onBeforeCompile; m.onBeforeCompile = s => { f(s); s.fragmentShader = s.fragmentShader.replace("#include <fog_fragment>\n", "gl_FragColor.rgb += uNight * lit * vec3(.86, .64, .36) * .6 + (1. - uNight) * glow;\n#include <fog_fragment>\n"); }; };
const facade = hook(new T.MeshLambertMaterial({ side: T.DoubleSide, vertexColors: true }), "attribute vec4 aF; attribute vec4 aS; varying vec4 vF; varying vec4 vS; varying vec3 vN;\n", "vF = aF; vS = aS; vN = normal;",
  FACADE, FB, {});
lit(facade);

/* ---- streamed blocks: one small record per wall, stretched into a rectangle by the graphics card, and roofs in half feet. A building is hidden by a flag, so nothing is rebuilt */
const WV = "attribute vec4 iA; attribute vec2 iB; attribute vec4 iC; attribute vec4 iD; attribute vec4 iId;\n", WP = `vec2 wd = (iA.zw - iA.xy) * .5; float wl = max(length(wd), .01), nb = step(10000., iB.x), zy = mix((iB.x - 20000. * nb) * .5, iB.y * .5, position.y); vec3 transformed = vec3(iA.x * .5 + wd.x * position.x, zy, -iA.y * .5 - wd.y * position.x); if (iId.w > .5) transformed = vec3(0.);`;
const RV = "attribute float aN; attribute vec4 iId;\n", RP = "vec3 transformed = vec3(position.x * .5, position.z * .5, -position.y * .5); if (iId.w > .5) transformed = vec3(0.);";
const facadeS = hook(new T.MeshLambertMaterial({ side: T.DoubleSide }), WV + "varying vec4 vF; varying vec4 vS; varying vec3 vN; varying vec3 vCol;\n", "vF = vec4(wl * position.x, zy, wl, iB.y * .5); vS = vec4(iD.x * .1, iC.w, nb + 2. * iD.y, iD.z / 251.); vN = objectNormal; vCol = iC.rgb / 255.;", "varying vec3 vCol;\n" + FACADE, FB.replace("vColor", "vCol"), {}, "vec2 wn = iA.zw - iA.xy; float wk = max(length(wn), .01); vec3 objectNormal = vec3(wn.y / wk, 0., wn.x / wk);", WP); lit(facadeS);
const roofS = hook(new T.MeshLambertMaterial({ side: T.DoubleSide }), RV, "", PHOTO, PH, pu, "vec3 objectNormal = vec3(0., 1., 0.); if (abs(aN) > .5) { float q = aN + 32768.; vec2 e = vec2(floor(q / 256.) - 128., mod(q, 256.) - 128.) / 120.; objectNormal = normalize(vec3(e.x, sqrt(max(.01, 1. - dot(e, e))), -e.y)); }", RP);
const depth = (v, p) => { const m = new T.MeshDepthMaterial({ depthPacking: T.RGBADepthPacking, side: T.DoubleSide }); m.onBeforeCompile = s => { s.vertexShader = v + s.vertexShader.replace("#include <begin_vertex>", p); }; m.customProgramCacheKey = () => "d" + v; return m; };
const pick = (v, p) => new T.ShaderMaterial({ side: T.DoubleSide, vertexShader: v + "varying vec3 vId; void main(){ " + p + " vId = iId.xyz / 255.; gl_Position = projectionMatrix * modelViewMatrix * vec4(transformed, 1.); }", fragmentShader: "varying vec3 vId; void main(){ gl_FragColor = vec4(vId, 1.); }" });
const S = { wall: facadeS, roof: roofS, wallD: depth(WV, WP), roofD: depth(RV, RP), wallP: pick(WV, WP), roofP: pick(RV, RP) };

/* collects walls into one mesh; also records which corners belong to what */
class Walls {
  constructor(n) { this.p = new Float32Array(n * 12); this.nr = new Int8Array(n * 12); this.f = new Float32Array(n * 16); this.s = new Float32Array(n * 16); this.c = new Uint8Array(n * 12); this.k = 0; }
  add(x0, y0, x1, y1, z0, z1, o, blank) {
    const k = this.k++, L = Math.hypot(x1 - x0, y1 - y0) || 1, nx = (y1 - y0) / L * 127, nz = (x1 - x0) / L * 127, fl = (blank ? 1 : 0) + (o.shop ? 2 : 0), P = this.p, F = this.f; let i = k * 12, j = k * 16;
    for (const [x, y, z, u] of [[x0, y0, z0, 0], [x1, y1, z0, L], [x1, y1, z1, L], [x0, y0, z1, 0]]) { P[i] = x; P[i + 1] = z; P[i + 2] = -y; this.nr[i] = nx; this.nr[i + 2] = nz; this.c[i] = o.rgb[0]; this.c[i + 1] = o.rgb[1]; this.c[i + 2] = o.rgb[2]; F[j] = u; F[j + 1] = o.rel ? z - z0 : z; F[j + 2] = L; F[j + 3] = o.rel ? z1 - z0 : z1; this.s[j] = o.fh; this.s[j + 1] = o.style; this.s[j + 2] = fl; this.s[j + 3] = o.seed; i += 3; j += 4; }
  }
  geometry() {
    const g = new T.BufferGeometry(), n = this.k, ix = new Uint32Array(n * 6); for (let k = 0; k < n; k++) ix.set([k * 4, k * 4 + 1, k * 4 + 2, k * 4, k * 4 + 2, k * 4 + 3], k * 6);
    g.setIndex(new T.BufferAttribute(ix, 1)); g.setAttribute("position", new T.BufferAttribute(this.p.subarray(0, n * 12), 3)); g.setAttribute("normal", new T.BufferAttribute(this.nr.subarray(0, n * 12), 3, true)); g.setAttribute("color", new T.BufferAttribute(this.c.subarray(0, n * 12), 3, true)); g.setAttribute("aF", new T.BufferAttribute(this.f.subarray(0, n * 16), 4)); g.setAttribute("aS", new T.BufferAttribute(this.s.subarray(0, n * 16), 4)); return g;
  }
}
const hex = h => [parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16)];
return { U, S, read, plain, bits, ground, facade, hook, Walls, hex, start, near, tick, bytes: () => bytes };
}
