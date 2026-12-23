/* fly the island with a small memory limit: old blocks must go, hidden buildings must stay hidden when their block comes back, and the graphics card must really let go */
(async mb => {
  const C = CITY, $ = i => document.getElementById(i), out = [`limit was ${C.stats().limitMB} MB, window ${innerWidth}x${innerHeight}`]; if (mb) C.R.budget = mb;
  const sel = C.L.findIndex(l => l && l.b === (window.HOME_ || 1010570020)), showing = () => { let n = 0, bad = 0; C.R.group.children.forEach(m => { const g = m.geometry.attributes.iId.array; for (let k = 0; k < g.length; k += 4) if ((g[k] << 16 | g[k + 1] << 8 | g[k + 2]) === sel + 1) { n++; if (!g[k + 3]) bad++; } }); return [n, bad]; };
  out.push(await P_("flight")); let s = C.stats(); out.push(`after flight up: ${s.held} blocks, ${s.gpuMB} MB held, ${s.dropped} dropped, ${C.ren.info.memory.geometries} shapes on the card, home pieces ${showing().join(", ")} showing`);
  out.push(await P_("flight")); s = C.stats(); out.push(`after flying it again: ${s.held} blocks, ${s.gpuMB} MB held, ${s.dropped} dropped, ${C.ren.info.memory.geometries} shapes on the card`);
  $("look") ? $("look").click() : C.go(C.V(C.L[sel].at[0] - 700, 700, C.L[sel].at[1] - 800), C.V(C.L[sel].at[0], 50, C.L[sel].at[1])); for (let i = 0, q = 0; i < 200 && q < 8; i++) { C.frame(); await new Promise(r => setTimeout(r, 30)); q = C.stats().waiting || C.flying ? 0 : q + 1; }
  s = C.stats(); out.push(`back home: ${s.gpuMB} MB, home pieces ${showing()[0]}, showing ${showing()[1]} (should be 0)`); return out.join("\n");
})
