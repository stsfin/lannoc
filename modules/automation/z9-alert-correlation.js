/* Which offline device is the cause, what is only cut off behind it, and what keeps going up and down (Audit). */
(() => {
  "use strict";
  const { t, esc, ico, rmmHeaders, fetchJson, onTabOpen } = window.LanMapCore;
  const ID = "v63-corr-card";

  async function check(out) {
    try {
      const r = await fetchJson("/api/v63/alert-correlation/evaluate", { headers: rmmHeaders() });
      const behind = Object.fromEntries(r.groups.map((g) => [g.root_node_id, g.downstream]));
      const sup = (r.suppressed || []).slice(0, 10);
      const pend = (r.pending_escalations || []);
      out.innerHTML = `<div style="margin-bottom:4px">${esc(t("corSum", "Offline: {n} · causes: {r} · cut off behind them: {g}", { n: r.offline_count, r: r.root_alert_count, g: r.grouped_count }))}</div>`
        + r.root_alerts.map((a) => `<div style="padding:3px 0"><span class="badge err">${esc(a.label)}</span>${behind[a.node_id] ? ` ${esc(t("corBehind", "Cut off behind it: {names}", { names: behind[a.node_id].map((d) => d.label).join(", ") }))}` : ""}</div>`).join("")
        + r.flapping.map((f) => `<div style="padding:3px 0"><span class="badge warn">${esc(f.label)}</span> ${esc(t("corFlap", "went up or down {n} times in {m} minutes", { n: f.transitions, m: r.config.flapping_window_min }))}</div>`).join("")
        + (pend.length ? `<div style="margin-top:6px;padding-top:6px;border-top:1px solid var(--border)">${pend.map((p) => `<div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:2px 0"><span>${esc(p.label)}${p.escalated_at ? ` <span class="badge warn">${ico("bell", 11)} ${esc(new Date(p.escalated_at).toLocaleTimeString())}</span>` : ""}</span><button type="button" class="btn xs" data-corr-ack="${esc(p.node_id)}" title="${esc(t("corAck", "Seen: do not alert again"))}">${esc(t("corAck", "Seen: do not alert again"))}</button></div>`).join("")}</div>` : "")
        + (sup.length ? `<div style="margin-top:6px;padding-top:6px;border-top:1px solid var(--border)"><div class="hint" style="margin-bottom:3px">${esc(t("corHeld", "Alerts held back: {n}", { n: sup.length }))}</div>${sup.map((s) => `<div class="hint" style="padding:1px 0">${esc(s.label)} — ${esc(s.reason === "downstream_of" ? s.root_label : `${s.transitions || 0}× / ${r.config.flapping_window_min} min`)}</div>`).join("")}</div>` : "");
      out.querySelectorAll("[data-corr-ack]").forEach((btn) => btn.addEventListener("click", async () => {
        try {
          await window.LanMapCore.postJson("/api/v63/alert-correlation/ack", { node_id: btn.dataset.corrAck });
          check(out);
        } catch (e) { window.LanMapCore.toast(e.message, "err"); }
      }));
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
        <p class="hint" style="font-size:11.5px;margin:0 0 8px">${esc(t("corHint", "Shows which offline device is the cause and which ones are only cut off behind it. When the cause is marked critical, you get one alert that names the others."))}</p>
        <div id="v63-corr-out" style="font-size:11.5px;max-height:260px;overflow:auto"></div>`;
      grid.appendChild(c);
      c.querySelector(".settings-card-head button").addEventListener("click", () => check(c.querySelector("#v63-corr-out")));
    }
    check(c.querySelector("#v63-corr-out"));
  }

  render();
  onTabOpen("tab-audit", render);
})();
