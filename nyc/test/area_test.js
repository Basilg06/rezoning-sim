/* paste into the page: drives area selection with scripted pointer events and checks what the panel says */
(async () => {
  const $ = i => document.getElementById(i), cv = document.querySelector("#view canvas"), wait = ms => new Promise(r => setTimeout(r, ms)), out = [];
  const ev = (t, x, y, o = {}) => { const r = cv.getBoundingClientRect(); cv.dispatchEvent(new PointerEvent(t, { bubbles: true, cancelable: true, clientX: r.left + x, clientY: r.top + y, pointerId: 1, isPrimary: true, pointerType: "mouse", button: 0, buttons: t === "pointerup" ? 0 : 1, ...o })); };
  const drag = async (a, b, o = {}) => { ev("pointerdown", ...a, o); for (let k = 1; k <= 8; k++) { ev("pointermove", a[0] + (b[0] - a[0]) * k / 8, a[1] + (b[1] - a[1]) * k / 8, o); await wait(25); } ev("pointerup", ...b, o); await wait(60); };
  const click = async (x, y, o = {}) => { ev("pointerdown", x, y, o); ev("pointerup", x, y, o); await wait(60); };
  const n = () => { const m = /^([\d,]+) lots? sel/.exec($("addr").textContent); return m ? +m[1].replace(/,/g, "") : 0; }, z = q => { const t = performance.now(); document.querySelector(`[data-z="${q}"]`).click(); return Math.round(performance.now() - t); }, tot = () => $("total").innerText.replace(/\s+/g, " "), ok = (t, c, x = "") => out.push((c ? "ok   " : "FAIL ") + t + (x === "" ? "" : ": " + x));
  const key = k => dispatchEvent(new KeyboardEvent("keydown", { key: k, bubbles: true }));
  if ($("all")) $("all").click(); if ($("vbox").getAttribute("aria-pressed") === "true") $("vbox").click(); if (n()) key("Escape"); $("vbox").click(); await wait(1300);
  await drag([120, 200], [430, 480]); const a = n(); ok("box picks lots", a > 5, a);
  await drag([560, 440], [740, 620], { shiftKey: true }); const b = n(); ok("shift-drag adds", b > a, b);
  await click(600, 560); const c = n(); ok("click removes a lot", c === b - 1, c); await click(600, 560); ok("click adds it back", n() === b, n());
  ok("restore is off before rezoning", $("rest").disabled); const ms = z("R7A"); await wait(100); const t1 = tot(); ok("rezone", t1.startsWith(b + " lots rezoned"), ms + " ms, " + t1); ok("note", true, $("note").textContent);
  $("keep").click(); await wait(100); const t2 = tot(); ok("replace everything", t2 !== t1 && $("note").textContent === "", t2); $("keep").click(); await wait(100); ok("keep again", tot() === t1);
  $("aff").click(); await wait(100); ok("affordable option", tot() !== t1 && $("aff").checked, tot()); z("C6-4"); await wait(100); ok("offices or homes shown", $("uses").children.length === 2); $("use1").click(); await wait(100); ok("switch to homes", $("use1").getAttribute("aria-pressed") === "true", tot());
  $("undo").click(); $("undo").click(); $("undo").click(); await wait(100); ok("three undos", tot() === t1 && n() === b, n());
  key("Escape"); await wait(50); ok("escape clears", n() === 0 && $("vbox").getAttribute("aria-pressed") === "true"); ok("rezoning stays after clearing", tot() === t1);
  await drag([300, 250], [420, 330]); const d = n(); ok("new box over rezoned lots", d > 0, d); const can = $("join").style.display !== "none"; ok("merge offered", true, can + " " + $("join").textContent);
  $("rest").click(); await wait(100); ok("restore only these", tot() !== t1, tot()); $("undo").click(); await wait(100); ok("undo restore", tot() === t1);
  if (can) { const w = tot(); $("join").click(); await wait(100); ok("merge", / and \d+ more/.test($("addr").textContent), $("addr").textContent + " | " + tot()); $("undo").click(); await wait(100); ok("undo merge", tot() === w && n() === d, n()); }
  $("hold").dispatchEvent(new PointerEvent("pointerdown", { bubbles: true })); await wait(80); dispatchEvent(new PointerEvent("pointerup")); await wait(80); ok("hold to see today", tot() === t1);
  $("vbox").click(); await click(300, 300); ok("mode off, click leaves the area", n() === 0, $("addr").textContent + " | " + $("note").textContent);
  $("vtop").click(); await wait(1400); $("vbox").click(); await wait(1300); const s = performance.now(); await drag([5, 5], [cv.clientWidth - 5, cv.clientHeight - 5]); ok("whole view", n() > 1000, n() + " lots, drag " + Math.round(performance.now() - s) + " ms (200 is waiting)");
  const w = performance.now(), nn = n(); z("R6A"); await wait(150); while (/Rezoning/.test($("desc").textContent)) await wait(20); ok("rezone them all", tot().includes("lots rezoned"), nn + " lots, " + Math.round(performance.now() - w - 150) + " ms, " + tot());
  const f = []; let last = performance.now(); for (let k = 0; k < 40; k++) { ev("pointermove", 1, 1, { buttons: 0 }); cv.dispatchEvent(new WheelEvent("wheel", { deltaY: k % 2 ? 4 : -4, bubbles: true, cancelable: true })); await new Promise(requestAnimationFrame); const q = performance.now(); f.push(q - last); last = q; } f.sort((x, y) => x - y); ok("frame time with everything rebuilt", f[20] < 40, f[20].toFixed(1) + " ms median, " + f[37].toFixed(1) + " worst");
  $("undo").click(); await wait(100); ok("undo all", tot() === t1, tot()); $("all").click(); await wait(50); key("Escape"); if ($("vbox").getAttribute("aria-pressed") === "true") $("vbox").click(); return out.join("\n");
})()
