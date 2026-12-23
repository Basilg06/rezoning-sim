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
    return outer.map(o => ({ o, h: holes.filter(h => C.Clipper.PointInPolygon(h[0], o) !== 0) }));
  };

  function site(lot) {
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
    for (const [x, w] of cutup(x0, x1, 260)) for (const [y, d] of cutup(y0, y1, 200)) {
      const C2 = Math.cos(s.ang), N2 = Math.sin(s.ang), r = rect((x * C2 - y * N2) * U, (x * N2 + y * C2) * U, w, d, s.ang);
      if (area(both([r], s.rings)) > 6000) out.push([r]);
    }
    return s.cells = out;
  }
  /* floor plate: the part of the envelope within d feet of a street (or of the edge of each block on a big site) */
  function plate(s, e, d) {
    const k = "p" + e.key + "|" + d; if (s.memo[k]) return s.memo[k];
    let g = e.g; const cs = cells(s);
    if (cs) g = cs.flatMap(c => { const q = both(c, e.g); return d ? cut(q, grow(q, -d)) : q; });
    else if (d) g = both(g, op(C.ClipType.ctUnion, near(s, "w", d).concat(near(s, "n", d)), [[P(0, 0), P(1, 0), P(1, 1)]]));
    g = tidy(open(g, 7)); return s.memo[k] = g;
  }
  function towerPlate(s, e, target) {
    const k = "t" + e.key + "|" + Math.round(target); if (s.memo[k]) return s.memo[k];
    const cs = cells(s), parts = cs ? cs.map(c => both(c, e.g)) : [e.g], out = [];
    for (const g of parts) {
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
      if (area(q) >= 2200) out.push(...q);
    }
    return s.memo[k] = out;
  }
  const coverTower = la => la >= 20000 ? .4 : la <= 10500 ? .5 : .5 - Math.ceil((la - 10500) / 1000) * .01;

  function run(s, z, rule, aff, d, towerOK) {
    const wide = s.main.c === "w" || !rule.baseN, i = aff ? 1 : 0;
    const base = rule.base ? (wide ? rule.base : rule.baseN)[i] : 0; let max = rule.max ? (wide ? rule.max : rule.maxN)[i] : 1400;
    if (/^M.*A$/.test(z) && s.la >= 20000) max *= 1.25;
    const target = rule.far[i] * s.la, isHome = rule.kind === "homes", fh = isHome ? 10 : 13, gf = isHome ? (rule.front ? 10 : 15) : 16;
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
          if (!s.memo[tk]) { const te = env(s, rule, z, tbase + 1, 0, rule.sep ? 2 : 0), tp = towerPlate(s, te, Math.min((rule.sep ? coverTower(s.la) : .65) * s.la / n, cap)); s.memo[tk] = tidy(op(C.ClipType.ctUnion, g, tp.length ? tp : [[P(0, 0), P(1, 0), P(1, 1)]])); }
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

  function build(lot, z, rule, aff) {
    const s = site(lot), isHome = rule.kind === "homes";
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
    const top = best.tiers[best.tiers.length - 1], bulk = best.h > 40 ? towerPlate({ ...s, cells: null, la: 1, memo: {} }, { key: "b", g: top.g }, Math.max(2300, area(top.g) * .3)) : [];
    const out = t => ({ z0: t.z0, z1: t.z1, n: t.n, ground: t.ground, parts: split(t.g) });
    return { floors: best.floors, height: Math.round(best.h), fa: Math.round(best.fa), target: Math.round(best.target), why: best.why, max: best.max, tower: !!best.T, cover: best.cover,
      homes: isHome ? Math.max(1, Math.floor(best.fa / 680 + .25)) : 0, tiers: best.tiers.map(out), shell: shell.map(out),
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
  return { build, area, merge, touch, joined };
};
if (typeof module !== "undefined") module.exports = makeGen;
