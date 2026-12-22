/* Which offline device is the cause, what is only cut off behind it, and what keeps going up and down (Audit). */
(() => {
  "use strict";
  const { t, esc, ico, rmmHeaders, fetchJson, onTabOpen } = window.LanMapCore;
  const ID = "v63-corr-card";

  async function check(out) {
    try {
      const r = await fetchJson("/api/v63/alert-correlation/evaluate", { headers: rmmHeaders() });
      const behind = Object.fromEntries(r.groups.map((g) => [g.root_node_id, g.downstream]));
      out.innerHTML = `<div style="margin-bottom:4px">${esc(t("corSum", "Offline: {n} · causes: {r} · cut off behind them: {g}", { n: r.offline_count, r: r.root_alert_count, g: r.grouped_count }))}</div>`
        + r.root_alerts.map((a) => `<div style="padding:3px 0"><span class="badge err">${esc(a.label)}</span>${behind[a.node_id] ? ` ${esc(t("corBehind", "Cut off behind it: {names}", { names: behind[a.node_id].map((d) => d.label).join(", ") }))}` : ""}</div>`).join("")
        + r.flapping.map((f) => `<div style="padding:3px 0"><span class="badge warn">${esc(f.label)}</span> ${esc(t("corFlap", "went up or down {n} times in {m} minutes", { n: f.transitions, m: r.config.flapping_window_min }))}</div>`).join("");
    } catch (e) { out.textContent = e.message; }
  }

  function render() {
    const grid = document.getElementById("audit-grid");
    if (!grid) return;
    let c = document.getElementById(ID);
    if (!c) {
      c = document.createElement("div");
      c.id = ID;
      c.className = "stats-chart-card";
      c.innerHTML = `
        <div class="settings-card-head">
          <h3>${ico("activity", 15)} ${esc(t("v63CorrTitle", "Outage Cause & Flapping Devices"))}</h3>
          <button type="button" class="btn xs primary">${esc(t("v63CorrEvalBtn", "Check now"))}</button>
        </div>
        <p class="hint" style="font-size:11.5px;margin:0 0 8px">${esc(t("corHint", "Shows which offline device is the cause and which ones are only cut off behind it. Alerts are still sent for all of them."))}</p>
        <div id="v63-corr-out" style="font-size:11.5px;max-height:260px;overflow:auto"></div>`;
      grid.appendChild(c);
      c.querySelector(".settings-card-head button").addEventListener("click", () => check(c.querySelector("#v63-corr-out")));
    }
    check(c.querySelector("#v63-corr-out"));
  }

  onTabOpen("tab-audit", render);
})();
