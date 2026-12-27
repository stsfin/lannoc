/* Walks through the page and writes down what is there, to compare before and after a change of what loads when.

   1. Start a test server with synthetic data, sign in, and load the page anew. Never do this on a server in real use:
      the check opens the windows under Tools.
   2. Paste this file into the console of the browser. It takes about three minutes.
   3. The result is copied to window.z9PageCheck: one line for each tab, part of a tab and window, with its cards.
      Save it, make the change, load the page anew, run it again, and compare the two texts. "Faults" has to be empty.
*/
(async () => {
  "use strict";
  const LEAVE = ["comp", "mobile", "iso", "status"];  // these download a file or open another browser tab
  const PARTS = "[data-rack-tab], [data-rmm-sub], .v41-pill[data-cat], .v41-pill[data-sub], .v26-cat-bubble[data-cat]";
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  const seen = (el) => el.getClientRects().length > 0;
  const faults = [];
  const lines = [];
  window.addEventListener("error", (e) => faults.push(e.message || `not loaded: ${e.target?.src || e.target?.href}`), true);
  window.addEventListener("unhandledrejection", (e) => faults.push(String(e.reason?.message || e.reason)));

  const cards = () => [...document.querySelectorAll("[id$='-card'], [id$='-view'], .settings-card[id], .stats-card[id]")]
    .filter(seen).map((el) => `${el.id}${el.innerText.trim() ? "" : " (empty)"}`).sort();
  const titles = () => [...document.querySelectorAll("h2, h3, h4, summary")].filter(seen)
    .map((el) => `"${el.innerText.replace(/[\d.,:/-]+/g, "#").replace(/\s+/g, " ").trim().slice(0, 40)}"`).filter((s) => s.length > 3).sort();
  const partKey = (el) => Object.entries(el.dataset).filter(([k]) => /tab|sub|cat/i.test(k)).map((e) => e.join("=")).join(" ");
  const windows = () => [...document.body.querySelectorAll("*")].filter((el) => getComputedStyle(el).position === "fixed" && seen(el) && el.innerText?.trim().length > 20);
  const note = (place, list) => lines.push(`${place}: ${[...new Set(list)].join(", ")}`);
  const find = (sel, key) => [...document.querySelectorAll(sel)].filter(seen).find((el) => partKey(el) === key);
  async function reach(tab, sel, key) {  // some parts hide the row of buttons that leads to the others
    if (!find(sel, key)) { tab.click(); await wait(900); }
    return find(sel, key);
  }

  for (const tab of [...document.querySelectorAll("button.tab-btn")].filter(seen)) {
    tab.click();
    await wait(1800);
    note(tab.id, [...cards(), ...titles()]);
    const keys = [...document.querySelectorAll(PARTS)].filter(seen).map(partKey);
    for (const key of new Set(keys)) {
      const part = await reach(tab, PARTS, key);
      if (!part) { note(`${tab.id} > ${key}`, ["GONE"]); continue; }
      part.click();
      await wait(900);
      note(`${tab.id} > ${key}`, [...cards(), ...titles()]);
    }
  }

  const tools = document.getElementById("tab-tools");
  const openTools = async () => {
    tools.click();
    await wait(900);
    find(PARTS, "sub=utilities")?.click();
    await wait(900);
  };
  await openTools();
  for (const tid of [...document.querySelectorAll(".v47-run-tool[data-tid]")].filter(seen).map((b) => b.dataset.tid).filter((id) => !LEAVE.includes(id))) {
    if (!document.querySelector(`.v47-run-tool[data-tid="${tid}"]`)?.getClientRects().length) await openTools();
    const before = new Set(windows());
    document.querySelector(`.v47-run-tool[data-tid="${tid}"]`)?.click();
    await wait(1500);
    const opened = windows().filter((el) => !before.has(el));
    note(`window ${tid}`, opened.length ? opened.map((el) => el.querySelector("h1, h2, h3, h4")?.innerText.trim() || el.id || "no title") : [`goes to ${document.querySelector(".tab-btn.active")?.id}`]);
    for (const el of opened) {
      (el.querySelector("[id*='close'], [class*='close'], [data-close]") || { click() {} }).click();
      if (seen(el)) window.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
      await wait(300);
      if (seen(el)) { el.classList.add("hidden"); if (seen(el)) el.remove(); }
    }
  }
  document.getElementById("tab-map")?.click();
  window.z9PageCheck = `${lines.join("\n")}\nFaults: ${[...new Set(faults)].join(" | ")}`;
  console.log(window.z9PageCheck);
})();
