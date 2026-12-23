
/* part 1 rezones lots in two far-apart neighborhoods and merges two; part 2, after a reload, compares */
(async part => {
  const $ = i => document.getElementById(i), C = CITY, wait = ms => new Promise(r => setTimeout(r, ms)), tot = () => $("total").innerText.replace(/\s+/g, " ");
  const find = async a => { $("hits").innerHTML = ""; $("q").value = a; $("q").dispatchEvent(new Event("input")); $("q").dispatchEvent(new KeyboardEvent("keydown", { key: "Enter" })); for (let i = 0; i < 80 && !$("addr").textContent.toLowerCase().startsWith(a); i++) await wait(50); await wait(1300); return $("addr").textContent; };
  if (part === 1) { if ($("all")) $("all").click(); const a = await find("200 east 82 street"); document.querySelector('[data-z="R10"]').click(); await wait(150); const b = await find("427 west 47 street"); document.querySelector('[data-z="C6-4"]').click(); await wait(150);
    const i = C.L.findIndex(l => l && l.a === b); let n = -1; C.L.forEach((l, k) => { if (n < 0 && k !== i && l.a.includes("West 47") && Math.hypot(l.at[0] - C.L[i].at[0], l.at[1] - C.L[i].at[1]) < 32) n = k; });
    sessionStorage.setItem("was", tot()); return [a, b, tot(), "neighbor " + (n >= 0 ? C.L[n].a : "none"), localStorage.getItem("rezone-nyc-1")].join("\n"); }
  await wait(500); const was = sessionStorage.getItem("was"); return (was === tot() ? "ok   same after reload: " : "FAIL was " + was + " now ") + tot() + "\nlots loaded near them: " + C.stats().lots;
})
