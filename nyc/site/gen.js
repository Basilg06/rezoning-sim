/* Turns a lot and a district into a stand-in building and its legal envelope. Pure geometry, no drawing.
   Lot rings arrive in tenths of a foot; everything here stays in tenths until the answer. */
const makeGen = C => {
  const U = 10, sq = U * U;
  const area = ps => ps.reduce((a, p) => a + C.Clipper.Area(p), 0) / sq;
  const P = (x, y) => ({ X: Math.round(x), Y: Math.round(y) });
  const op = (type, a, b) => {
    if (!a.length) return [];
    if (!b.length) return type === C.ClipType.ctIntersection ? [] : a;
    const c = new C.Clipper(), out = new C.Paths();
    c.AddPaths(a, C.PolyType.ptSubject, true); c.AddPaths(b, C.PolyType.ptClip, true);
    c.Execute(type, out, C.PolyFillType.pftNonZero, C.PolyFillType.pftNonZero);
    return out;
  };
  const cut = (a, b) => op(C.ClipType.ctDifference, a, b), both = (a, b) => op(C.ClipType.ctIntersection, a, b);
  const grow = (paths, ft, open) => {
    if (!paths.length) return [];
    const o = new C.ClipperOffset(2, 4), out = new C.Paths();
    o.AddPaths(paths, open ? C.JoinType.jtRound : C.JoinType.jtMiter, open ? C.EndType.etOpenRound : C.EndType.etClosedPolygon);
    o.Execute(out, ft * U); return out;
  };
  const tidy = ps => C.Clipper.CleanPolygons(C.Clipper.SimplifyPolygons(ps, C.PolyFillType.pftNonZero), 4).filter(p => p.length > 2);
  const open = (ps, ft) => both(grow(grow(ps, -ft), ft + .5), ps);           // drops slivers thinner than 2 ft x ft
  /* polygons with their holes */
  const split = ps => {
    const outer = [], holes = [];
    for (const p of ps) (C.Clipper.Orientation(p) ? outer : holes).push(p);
    const B = outer.map(o => { let a = 1e15, b = 1e15, c = -1e15, d = -1e15; for (const p of o) { if (p.X < a) a = p.X; if (p.Y < b) b = p.Y; if (p.X > c) c = p.X; if (p.Y > d) d = p.Y; } return [a, b, c, d]; });
    return outer.map((o, i) => ({ o, h: holes.filter(h => { const p = h[0], [a, b, c, d] = B[i]; return p.X >= a && p.X <= c && p.Y >= b && p.Y <= d && C.Clipper.PointInPolygon(p, o) !== 0; }) }));
  };

  /* very large sites, mostly shoreline, can have thousands of corners: drop the ones that move the edge by only a few feet. Corners between two kinds of edge stay */
  function smooth(lot, ft) {
    const R = [], E = [], tol = ft * 10;
    lot.r.forEach((r, k) => {
      const n = r.length / 2, e = lot.e[k], keep = new Uint8Array(n), at = i => [r[2 * (i % n)], r[2 * (i % n) + 1]]; let far = 0, q = -1; for (let i = 1; i < n; i++) { const d = Math.hypot(r[2 * i] - r[0], r[2 * i + 1] - r[1]); if (d > q) { q = d; far = i; } }
      const fix = [0, far, n]; for (let i = 1; i < n; i++) if (e[i] !== e[i - 1]) fix.push(i); fix.sort((a, b) => a - b);
      const walk = [], cut_ = (a, b) => walk.push([a, b]); fix.forEach((v, i) => { keep[v % n] = 1; if (i) cut_(fix[i - 1], v); });
      while (walk.length) { const [a, b] = walk.pop(); if (b - a < 2) continue; const [ax, ay] = at(a), [bx, by] = at(b), L = Math.hypot(bx - ax, by - ay); let w = 0, m = -1; for (let i = a + 1; i < b; i++) { const [x, y] = at(i), d = L < 1 ? Math.hypot(x - ax, y - ay) : Math.abs((bx - ax) * (y - ay) - (by - ay) * (x - ax)) / L; if (d > w) { w = d; m = i; } } if (w > tol) { keep[m] = 1; cut_(a, m); cut_(m, b); } }
      const o = [], c = []; for (let i = 0; i < n; i++) if (keep[i]) { o.push(r[2 * i], r[2 * i + 1]); c.push(e[i]); } if (o.length > 5) { R.push(o); E.push(c.join("")); }
    });
    return R.length ? { ...lot, r: R, e: E } : lot;
  }
  function site(lot) {
    if (lot.la > 4e5) lot = smooth(lot, lot.la > 4e6 ? 8 : 3);
    const rings = lot.r.map(r => { const p = []; for (let i = 0; i < r.length; i += 2) p.push(P(r[i], r[i + 1])); return p; });
    const E = { w: [], n: [], r: [], s: [] }; let main = null;
    rings.forEach((p, k) => p.forEach((a, i) => {
      const b = p[(i + 1) % p.length], c = lot.e[k][i], L = Math.hypot(b.X - a.X, b.Y - a.Y);
      E[c].push([a, b]);
      const score = (c === "w" ? 1.5 : c === "n" ? 1 : 0) * L;
      if (score && (!main || score > main.score)) main = { a, b, score, c, L: L / U };
    }));
    const la = area(rings), depth = lot.t === "i" ? la / Math.max(lot.w, 1) : 200;
    return { lot, rings, E, main, ang: Math.atan2(main.b.Y - main.a.Y, main.b.X - main.a.X), la, depth, near: {}, memo: {} };
  }
  const near = (s, cls, ft) => ft <= 0 ? [] : s.near[cls + ft] || (s.near[cls + ft] = grow(s.E[cls], ft, true));

  function rear(s, rule, z, h) {
    const d = s.depth, A = rule.kind !== "homes";
    if (!A) {
      let y = h > 75 || s.lot.w < 40 ? 30 : 20;
      return d < 95 ? Math.max(10, y - (95 - d) / 2) : y;
    }
    if (d < 50) return 0;
    if (/^M.*A$/.test(z)) { const y = h > 125 ? 20 : h > 65 ? 15 : 10; return d < 95 ? Math.max(0, y - (95 - d) / 2) : y; }
    return d < 70 ? 20 - (70 - d) / 2 : 20;
  }
  /* what may be built on at height h */
  function env(s, rule, z, h, base, tower) {
    let w = rule.front || 0, n = w;
    if (tower === 2) { w = 15; n = 20; }
    else if (rule.sep) { const [H, sn, sw] = rule.sep; if (h > H) { w = Math.max(15, (h - H) / sw); n = Math.max(20, (h - H) / sn); } }
    else if (h > base) { w += 10; n += 15; }
    const y = Math.round(rear(s, rule, z, h)); w = Math.round(w * 2) / 2; n = Math.round(n * 2) / 2;
    const key = [w, n, y].join();
    if (!s.memo[key]) { let g = cut(s.rings, near(s, "w", w)); g = cut(g, near(s, "n", n)); g = cut(g, near(s, "r", y)); s.memo[key] = tidy(g); }
    return { key, g: s.memo[key] };
  }
  /* big sites are broken into blocks about 260 by 200 ft with 60 ft between them */
  const rect = (cx, cy, w, d, a) => { const c = Math.cos(a), n = Math.sin(a), f = (x, y) => P(cx + (x * c - y * n) * U, cy + (x * n + y * c) * U); return [f(-w / 2, -d / 2), f(w / 2, -d / 2), f(w / 2, d / 2), f(-w / 2, d / 2)]; };
  function cells(s) {
    if (s.la < 80000) return null;
    if (s.cells) return s.cells;
    const c = Math.cos(-s.ang), n = Math.sin(-s.ang); let x0 = 1e9, x1 = -1e9, y0 = 1e9, y1 = -1e9;
    for (const p of s.rings[0]) { const x = (p.X * c - p.Y * n) / U, y = (p.X * n + p.Y * c) / U; x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); }
    const cutup = (a, b, size) => { const L = b - a, k = Math.max(1, Math.round((L + 60) / (size + 60))), w = (L - 60 * (k - 1)) / k; return Array.from({ length: k }, (_, i) => [a + i * (w + 60) + w / 2, w]); };
    const out = [];
    const C2 = Math.cos(s.ang), N2 = Math.sin(s.ang), at = (x, y, w, d) => rect((x * C2 - y * N2) * U, (x * N2 + y * C2) * U, w, d, s.ang);
    for (const [x, w] of cutup(x0, x1, 260)) {
      const strip = [at(x, (y0 + y1) / 2, w + 2, y1 - y0 + 2)], part = both(strip, s.rings); if (!part.length) continue;
      for (const [y, d] of cutup(y0, y1, 200)) { const r = at(x, y, w, d); if (area(both([r], part)) > 6000) { const c = [r]; c.strip = strip; out.push(c); } }
    }
    return s.cells = out;
  }
  /* the part of the envelope in one block, cut from its strip of blocks rather than from the whole site */
  function inCell(s, e, c) { const m = s.strips || (s.strips = new Map()), k = m.get(c.strip) || m.set(c.strip, {}).get(c.strip); return both(c, k[e.key] || (k[e.key] = both(c.strip, e.g))); }
  /* floor plate: the part of the envelope within d feet of a street (or of the edge of each block on a big site) */
  function plate(s, e, d) {
    const k = "p" + e.key + "|" + d; if (s.memo[k]) return s.memo[k];
    let g = e.g; const cs = cells(s);
    if (cs) { const by = cs.map(c => { const q = inCell(s, e, c); return q.length ? tidy(open(d ? cut(q, grow(q, -d)) : q, 7)) : q; }); g = by.flat(); g.by = by; return s.memo[k] = g; }      // blocks stand 60 ft apart, so each is finished on its own
    else if (d) g = both(g, op(C.ClipType.ctUnion, near(s, "w", d).concat(near(s, "n", d)), [[P(0, 0), P(1, 0), P(1, 1)]]));
    g = tidy(open(g, 7)); return s.memo[k] = g;
  }
  function towerPlate(s, e, target) {
    const k = "t" + e.key + "|" + Math.round(target); if (s.memo[k]) return s.memo[k];
    const cs = cells(s), parts = cs ? cs.map(c => inCell(s, e, c)) : [e.g], out = []; if (cs) out.by = cs.map(() => []);
    for (const [n, g] of parts.entries()) {
      let last = g, step = 6; for (let i = 0; i < 40; i++) { const q = grow(last, -step); if (!q.length || area(q) < 60) break; last = q; }
      if (!last.length) continue;
      const big = last.reduce((a, b) => Math.abs(C.Clipper.Area(b)) > Math.abs(C.Clipper.Area(a)) ? b : a);
      const cx = big.reduce((a, p) => a + p.X, 0) / big.length, cy = big.reduce((a, p) => a + p.Y, 0) / big.length;
      let best = null;
      const per = Math.min(target, area(g));
      for (const asp of [1, 1.35, 1.8, .74, .55]) for (const ox of [-25, 0, 25]) for (const oy of [-15, 0, 15]) {
        const w = Math.sqrt(per * asp), q = both([rect(cx + (ox * Math.cos(s.ang) - oy * Math.sin(s.ang)) * U, cy + (ox * Math.sin(s.ang) + oy * Math.cos(s.ang)) * U, w, per / w, s.ang)], g);
        const v = area(q) - (Math.abs(ox) + Math.abs(oy)) * 2 - Math.abs(Math.log(asp)) * 60;
        if (!best || v > best.v) best = { v, q };
      }
      const q = tidy(open(best.q, 18));
      if (area(q) >= 2200) { out.push(...q); if (cs) out.by[n] = q; }
    }
    return s.memo[k] = out;
  }
  const coverTower = la => la >= 20000 ? .4 : la <= 10500 ? .5 : .5 - Math.ceil((la - 10500) / 1000) * .01;

  function run(s, z, rule, aff, d, towerOK) {
    const onWide = s.main.c === "w", wide = onWide || !rule.baseN, i = aff ? 1 : 0;
    const base = rule.base ? (wide ? rule.base : rule.baseN)[i] : 0; let max = rule.max ? (wide ? rule.max : rule.maxN)[i] : 1400;
    if (/^M.*A$/.test(z) && s.la >= 20000) max *= 1.25;
    const target = (onWide ? rule.far : rule.farN || rule.far)[i] * s.la, isHome = rule.kind === "homes", fh = isHome ? 10 : 13, gf = isHome ? (rule.front ? 10 : 15) : 16;
    const T = rule.tower && towerOK, tbase = T ? Math.min(rule.sep ? rule.sep[0] : base, 85) : 0, cap = isHome ? 12000 : 24000;
    const n = cells(s) ? cells(s).length : 1;
    const tiers = []; let h = 0, fa = 0, floors = 0, why = "far";
    for (;;) {
      const f = floors ? fh : gf, top = h + f; let g, e;
      if (T && top > tbase) {
        const cov = rule.sep ? coverTower(s.la) : top > 300 ? .5 : .65;
        e = env(s, rule, z, top, 0, rule.sep ? 2 : 0); g = towerPlate(s, e, Math.min(cov * s.la / n, cap));
        if (!g.length) return null;
        if (top > 1400) { why = "practical"; break; }
      } else {
        if (top > max) { why = "height"; break; }
        e = env(s, rule, z, top, base); g = plate(s, e, d);
        if (T) {      // the base always carries the tower above it
          const tk = "u" + e.key + "|" + d;
          if (!s.memo[tk]) { const te = env(s, rule, z, tbase + 1, 0, rule.sep ? 2 : 0), tp = towerPlate(s, te, Math.min((rule.sep ? coverTower(s.la) : .65) * s.la / n, cap)); const join = (g, tp) => tidy(op(C.ClipType.ctUnion, g, tp.length ? tp : [[P(0, 0), P(1, 0), P(1, 1)]])); if (g.by && tp.by) { const by = g.by.map((q, i) => tp.by[i].length ? join(q, tp.by[i]) : q); s.memo[tk] = by.flat(); s.memo[tk].by = by; } else s.memo[tk] = join(g, tp); }
          g = s.memo[tk];
        }
      }
      const a = area(g);
      if (a < Math.min(450, s.la * .25) || (rule.sep && !T && floors && a < s.la * .12)) { why = "shape"; break; }
      if (fa + a > target) { if (!floors || target - fa > a * .5) { push(); fa = target; } break; }
      push(); fa += a;
      function push() {
        const t = tiers[tiers.length - 1];
        if (t && t.g === g && floors > 1) { t.z1 = top; t.n++; } else tiers.push({ g, z0: h, z1: top, n: 1, ground: !floors });
        h = top; floors++;
      }
      if (fa >= target) break;
    }
    return { tiers, floors, h, fa, target, why, max, base, T, cover: tiers.length ? area(tiers[0].g) / s.la : 0 };
  }

  /* ---- one- and two-family houses: the lot is divided into house lots along the street, with a second row behind on deep blocks, and each gets the biggest upright box its yards leave */
  const axes = s => { const { a, b } = s.main, L = Math.hypot(b.X - a.X, b.Y - a.Y) || 1, ux = (b.X - a.X) / L, uy = (b.Y - a.Y) / L; return { to: p => [((p.X - a.X) * ux + (p.Y - a.Y) * uy) / U, ((p.Y - a.Y) * ux - (p.X - a.X) * uy) / U], from: (x, y) => P(a.X + (x * ux - y * uy) * U, a.Y + (x * uy + y * ux) * U) }; };
  const box4 = (A, b) => [A.from(b[0], b[1]), A.from(b[2], b[1]), A.from(b[2], b[3]), A.from(b[0], b[3])];
  /* biggest upright box in a shape: start with its bounds and pull in whichever side helps most */
  function fit(A, g) {
    if (!g.length) return null; const q = g.flat().map(A.to), b = [Math.min(...q.map(p => p[0])), Math.min(...q.map(p => p[1])), Math.max(...q.map(p => p[0])), Math.max(...q.map(p => p[1]))];
    const full = b => { const a = (b[2] - b[0]) * (b[3] - b[1]); return a <= 0 ? [0, 0] : [area(both([box4(A, b)], g)) / a, a]; }; let now = full(b);
    for (let k = 0; k < 70 && now[0] < .985; k++) { let best = null; for (let e = 0; e < 4; e++) { const c = b.slice(), len = (e % 2 ? b[3] - b[1] : b[2] - b[0]) * .05 + .4; c[e] += e < 2 ? len : -len; const f = full(c), v = (f[0] - now[0]) / (now[1] - f[1] + .1); if (f[1] > 0 && (!best || v > best.v)) best = { c, f, v }; } if (!best) return null; best.c.forEach((v, i) => b[i] = v); now = best.f; }
    return now[0] < .9 ? null : b;
  }
  function houses(s, z, rule) {
    const A = axes(s), q = s.rings[0].map(A.to), x0 = Math.min(...q.map(p => p[0])), x1 = Math.max(...q.map(p => p[0])), y0 = Math.min(...q.map(p => p[1])), y1 = Math.max(...q.map(p => p[1])), W = x1 - x0, D = y1 - y0, [minA, minW] = rule.lot, semi = rule.house === "semi", want = semi ? 25 : minW;
    const deep = s.lot.t === "i" ? s.la > 60000 : D > 170, cw = Math.max(want, Math.max(minA, semi ? 2200 : 0) / Math.min(100, Math.max(40, D))), cols = Math.max(1, Math.floor(W / cw + .06)), w = W / cols, short = Math.max(0, minW - w), side = Math.max(3, rule.side - short / 3 / (semi ? 1 : 2)), back = semi ? 30 : 20, rows = [];
    if (!deep || D <= 170) rows.push([y0, y1, 1]); else if (D < 260) rows.push([y0, (y0 + y1) / 2, 1], [(y0 + y1) / 2, y1, -1]); else for (let y = y0; y + 80 < y1; y += 250) { rows.push([y, Math.min(y1, y + 100), 1]); if (y + 180 < y1) rows.push([y + 100, y + 200, -1]); }
    const rearFt = d => d < 95 ? Math.max(10, back - (95 - d) / 2) : back; let env = cut(cut(s.rings, near(s, "w", rule.front)), near(s, "n", rule.front)); env = cut(env, near(s, "r", rearFt(s.depth))); if (!semi) env = cut(env, near(s, "s", side)); env = tidy(env);
    const list = [], fam = rule.fam, cap = Math.max(1, Math.floor(s.la / minA + .25));
    const many = rows.length * cols > 40; let row = null, lots_ = s.rings, room = env;
    for (const R of rows) for (let c = 0; c < cols; c++) {
      const [a, b, face] = R; if (many && row !== R) { row = R; const strip = [box4(A, [x0 - 1, a - 1, x1 + 1, b + 1])]; lots_ = both(strip, s.rings); room = both(strip, env); } if (!lots_.length) break;
      const l = x0 + c * w, cell = both([box4(A, [l, a, l + w, b])], lots_), la = area(cell); if (la < (cols * rows.length > 1 ? minA * .8 : 0)) continue;
      const left = semi ? (cols > 1 ? c % 2 === 0 && c + 1 < cols || c === cols - 1 && cols % 2 : s.lot.b % 2) : true, right = semi ? !left || c === cols - 1 && cols % 2 && cols > 1 : true, fr = rows.length > 1 ? rule.front : 0, re = rows.length > 1 ? back : 0;
      const g = both(room, [box4(A, [l + (left ? side : 0), a + (face > 0 ? fr : re), l + w - (right ? side : 0), b - (face > 0 ? re : fr)])]), r = fit(A, g); if (!r) continue;
      const rw = r[2] - r[0], rd = r[3] - r[1]; if (rw < 11 || rd < 16) continue;
      const far = fam === 1 && la >= 4000 ? Math.min(rule.far[0], .6) : rule.far[0], fa = Math.min(far * la, fam === 1 ? 6500 : 7500), cov = Math.min(s.lot.t === "c" ? .8 : 1, rule.cov), foot = Math.min(cov * la, fa / 2.35);
      let hw = Math.min(rw, semi ? 26 : 42), hd = foot / hw; if (hd > rd) hd = rd; if (hd < 24) { hd = Math.min(24, rd); hw = Math.min(rw, Math.max(11, foot / hd)); } if (hw * hd < 220) continue;
      const cx = semi ? (left && !right ? r[2] - hw / 2 : right && !left ? r[0] + hw / 2 : (r[0] + r[2]) / 2) : (r[0] + r[2]) / 2, cy = face > 0 ? r[1] + hd / 2 : r[3] - hd / 2, o = A.from(cx, cy);
      list.push({ x: o.X / U, y: o.Y / U, w: hw, d: hd, face, fa: Math.min(fa, hw * hd * 2.35), join: semi && left !== right ? (left ? 1 : -1) : 0, box: box4(A, [cx - hw / 2, cy - hd / 2, cx + hw / 2, cy + hd / 2]), drive: rw - hw + (left ? side : 0) + (right ? side : 0) > 9 ? 1 : 0 });
    }
    if (!list.length) return null; list.sort((a, b) => b.fa - a.fa); list.length = Math.min(list.length, cap);
    const E = [[0, 25, 0], [25, 30, 4], [30, 35, 8]].map(([a, b, i]) => ({ z0: a, z1: b, n: 1, parts: split(i ? grow(env, -i) : env) })).filter(t => t.parts.length), rise = list.map(h => Math.min(13, Math.max(6, Math.min(h.w, h.d) * .45))), fa = list.reduce((a, h) => a + h.fa, 0), target = rule.far[0] * s.la, cover = list.reduce((a, h) => a + h.w * h.d, 0) / s.la, homes = list.reduce((a, h) => a + Math.min(fam, Math.max(1, Math.floor(h.fa / 680 + .25))), 0), all = list.length;
    if (all > 1500) { const d = h => { const q = A.to(P(h.x * U, h.y * U)); return Math.hypot(...q); }; list.forEach(h => h.far = d(h)); list.sort((a, b) => a.far - b.far); list.length = rise.length = 1500; list.forEach((h, k) => rise[k] = Math.min(13, Math.max(6, Math.min(h.w, h.d) * .45))); }      // all are counted, the nearest 1,500 to the main street are drawn
    list.forEach((h, k) => { h.eave = 21; h.top = 21 + rise[k]; });
    return { floors: 2, height: Math.round(21 + Math.max(...rise)), fa: Math.round(fa), target: Math.round(target), why: fa > target * .9 ? "far" : fam === 1 && s.la >= 4000 ? "house" : "shape", max: 35, tower: false, cover, homes, all,
      tiers: [{ z0: 0, z1: 21, n: 2, ground: true, parts: list.map(h => ({ o: h.box, h: [] })) }], shell: E, bulk: [], area: s.la, front: s.main, plates: [], houses: list, ang: s.ang };
  }

  function build(lot, z, rule, aff) {
    const s = site(lot), isHome = rule.kind === "homes";
    if (rule.house) return houses(s, z, rule);
    if (rule.small && lot.la < 6000 && lot.w < 60) { const r = houses(s, z, rule.small); if (r) return r; }
    const covMax = !isHome || lot.t === "c" ? 1 : Math.min(.9, .8 + Math.max(0, 95 - s.depth) / 500);
    const ds = isHome ? [60, 70, 85, 100, 0] : cells(s) ? [90, 0] : rule.far[0] > 2 ? [90, 120, 0] : [0];
    let best = null;
    for (const tower of rule.tower ? [true, false] : [false]) {
      for (let d of ds) {
        if (lot.t === "t" && isHome && s.la / Math.max(lot.w, 1) < 220) { if (!d || d > 75) continue; }   // through lots keep an open middle
        const r = run(s, z, rule, aff, d, tower);
        if (!r || !r.floors) continue;
        if (r.cover > covMax + .015 && best) continue;
        if (!best || r.fa > best.fa * 1.03) best = r;
        if (r.why === "far") break;
      }
      if (best) break;
    }
    if (!best) return null;
    /* legal envelope: outline of everything allowed, up to the height cap (or to the building's own height where there is none) */
    const H = rule.max && !best.T ? best.max : Math.max(best.h, rule.sep ? 0 : best.base), shell = [];
    for (let h = 0; h < H - .1;) {
      const top = Math.min(H, h + (rule.sep ? 10 : 5)), e = env(s, rule, z, top, best.base, best.T && rule.sep && top > rule.sep[0] ? 2 : 0), t = shell[shell.length - 1];
      if (!e.g.length || area(e.g) < 100) break;
      if (t && t.key === e.key) t.z1 = top; else shell.push({ key: e.key, g: e.g, z0: h, z1: top });
      h = top;
    }
    const top = best.tiers[best.tiers.length - 1], topG = top.g.by ? top.g.by.reduce((a, b) => area(b) > area(a) ? b : a) : top.g, bulk = best.h > 40 ? towerPlate({ ...s, cells: null, la: 1, memo: {} }, { key: "b", g: topG }, Math.max(2300, area(topG) * .3)) : [];
    const out = t => ({ z0: t.z0, z1: t.z1, n: t.n, ground: t.ground, parts: split(t.g) });
    return { floors: best.floors, height: Math.round(best.h), fa: Math.round(best.fa), target: Math.round(best.target), why: best.why, max: best.max, tower: !!best.T, cover: best.cover,
      homes: !isHome ? 0 : Math.max(1, Math.min(Math.floor(best.fa / 680 + .25), rule.fam ? rule.fam * Math.max(1, Math.floor(lot.w / 18)) : 1e9)), ang: s.ang, tiers: best.tiers.map(out), shell: shell.map(out),
      bulk: bulk.length ? split(bulk) : [], area: s.la, front: s.main, plates: best.tiers.map(t => area(t.g)) };
  }
  /* ---- merging: several touching lots become one, and every outside edge is classed again */
  const ringsOf = l => l.r.map(r => { const p = []; for (let i = 0; i < r.length; i += 2) p.push(P(r[i], r[i + 1])); return p; });
  const bounds = l => { if (l.bb) return l.bb; const b = [1e9, 1e9, -1e9, -1e9], r = l.r[0]; for (let i = 0; i < r.length; i += 2) { b[0] = Math.min(b[0], r[i]); b[1] = Math.min(b[1], r[i + 1]); b[2] = Math.max(b[2], r[i]); b[3] = Math.max(b[3], r[i + 1]); } return l.bb = b; };
  /* lots touch when they share roughly 8 ft or more of boundary, not just a corner */
  function touch(a, b) {
    const p = bounds(a), q = bounds(b), g = 30; if (p[0] > q[2] + g || q[0] > p[2] + g || p[1] > q[3] + g || q[1] > p[3] + g) return false;
    return area(both(grow(ringsOf(a), 2), grow(ringsOf(b), 2))) > 38;
  }
  function merge(ls) {
    if (ls.length === 1) return ls[0];
    const anyStreet = ls.some(l => !l.ll), old = [], corners = [];
    for (const l of ls) ringsOf(l).forEach((p, k) => p.forEach((a, i) => { let c = l.e[k][i]; if (l.ll && anyStreet && (c === "n" || c === "w")) c = "s"; old.push([a, p[(i + 1) % p.length], c]); corners.push(a); }));
    let u = op(C.ClipType.ctUnion, ls.flatMap(l => grow(ringsOf(l), 1.5)), [[P(0, 0), P(1, 0), P(1, 1)]]);
    u = C.Clipper.CleanPolygons(grow(u, -1.5), 8).filter(p => p.length > 2 && (C.Clipper.Orientation(p) || -C.Clipper.Area(p) / sq > 200));
    const seg = (p, a, b) => { const dx = b.X - a.X, dy = b.Y - a.Y, t = Math.max(0, Math.min(1, ((p.X - a.X) * dx + (p.Y - a.Y) * dy) / (dx * dx + dy * dy || 1))); return [Math.hypot(p.X - a.X - t * dx, p.Y - a.Y - t * dy), t]; };
    const E = [], ang = e => Math.atan2(e.b.Y - e.a.Y, e.b.X - e.a.X), diff = (x, y) => Math.abs(((x - y) % (2 * Math.PI) + 3 * Math.PI) % (2 * Math.PI) - Math.PI);
    u.forEach((p, k) => p.forEach((a, i) => {
      const b = p[(i + 1) % p.length], L = Math.hypot(b.X - a.X, b.Y - a.Y); let ts = [];      // cut where an old corner sits on this edge
      for (const c of corners) { const [d, t] = seg(c, a, b); if (d < 25 && t * L > 40 && (1 - t) * L > 40) ts.push(t); }
      ts = [0, ...ts.sort((x, y) => x - y).filter((t, j, q) => !j || (t - q[j - 1]) * L > 40), 1];
      for (let j = 0; j + 1 < ts.length; j++) { const at = t => P(a.X + (b.X - a.X) * t, a.Y + (b.Y - a.Y) * t), e = { a: at(ts[j]), b: at(ts[j + 1]), k }; e.L = Math.hypot(e.b.X - e.a.X, e.b.Y - e.a.Y) / U; e.m = P((e.a.X + e.b.X) / 2, (e.a.Y + e.b.Y) / 2); E.push(e); }
    }));
    for (const e of E) { let best = null; for (const [a, b, c] of old) { const s = seg(e.m, a, b)[0] + diff(ang(e), ang({ a, b })) * 60; if (!best || s < best.s) best = { s, c }; } e.c = best.c; }
    const st = E.filter(e => e.c === "w" || e.c === "n"), main = st.reduce((m, e) => !m || e.L * (e.c === "w" ? 1.5 : 1) > m.L * (m.c === "w" ? 1.5 : 1) ? e : m, null), big = st.filter(e => e.L > 12), D = Math.PI / 180;
    const corner = big.some(e => { const d = diff(ang(e), ang(main)); return d > 45 * D && d < 135 * D; }), through = big.some(e => diff(ang(e), ang(main)) >= 135 * D);
    for (const e of E) if (e.c === "r" || e.c === "s") {
      let n = null; for (const f of st) { const d = seg(e.m, f.a, f.b)[0] / U; if (!n || d < n.d) n = { d, f }; }
      e.c = diff(ang(e), ang(n.f)) > 130 * D && n.d > (corner ? 100 : 25) ? "r" : "s";
    }
    const sum = k => ls.reduce((a, l) => a + l[k], 0), zs = [...new Set(ls.map(l => l.z))];
    return { b: ls[0].b, a: ls[0].a, z: zs.join(", "), o: [...new Set(ls.map(l => l.o).filter(Boolean))].join(", "), s: [...new Set(ls.map(l => l.s).filter(Boolean))].join(", "), la: sum("la"), ba: sum("ba"), u: sum("u"), f: Math.max(...ls.map(l => l.f)), y: 0,
      lm: ls.some(l => l.lm) ? 1 : 0, ll: anyStreet ? 0 : 1, t: corner ? "c" : through ? "t" : "i", w: Math.round(st.filter(e => diff(ang(e), ang(main)) < 20 * D).reduce((a, e) => a + e.L, 0)), n: undefined,
      r: u.map((_, k) => E.filter(e => e.k === k).flatMap(e => [e.a.X, e.a.Y])), e: u.map((_, k) => E.filter(e => e.k === k).map(e => e.c).join("")) };
  }
  /* true when every lot can be reached from the first */
  function joined(ls) { const left = new Set(ls.slice(1)), q = [ls[0]]; while (q.length) { const a = q.pop(); for (const b of [...left]) if (touch(a, b)) { left.delete(b); q.push(b); } } return !left.size; }
  /* biggest upright box in one part of a finished building, turned to face its street: { x, y, w, d } in feet */
  const boxIn = (r, part) => { const m = r.front, A = axes({ main: m }), b = fit(A, [part.o, ...part.h]); if (!b) return null; const o = A.from((b[0] + b[2]) / 2, (b[1] + b[3]) / 2); return { x: o.X / U, y: o.Y / U, w: b[2] - b[0], d: b[3] - b[1] }; };
  return { build, area, merge, touch, joined, boxIn };
};
if (typeof module !== "undefined") module.exports = makeGen;
