/* Idle virtual machines and servers (Audit). */
(() => {
  "use strict";
  const { t, esc, ico, rmmHeaders, fetchJson, onTabOpen } = window.LanMapCore;
  const ID = "v63-finops-card";

  async function scan(card) {
    const out = card.querySelector("#v63-finops-out");
    try {
      const r = await fetchJson(`/api/v63/finops/radar?cpu_pct=${encodeURIComponent(card.querySelector("#v63-finops-cpu").value)}`, { headers: rmmHeaders() });
      out.innerHTML = r.findings.map((f) => `
        <div style="padding:3px 0"><span class="badge">${esc(f.provider)}</span> <strong>${esc(f.name)}</strong>${f.host ? ` · ${esc(f.host)}` : ""} ·
          ${esc(f.state === "stopped" ? t("idlOff", "switched off") : `CPU ${f.cpu_pct}%`)}${f.hours ? ` · ${esc(t("idlAvg", "average over {h} h", { h: Math.round(f.hours) }))}` : ""}</div>`).join("") || `<div>${esc(t("v74DcMdmNone", "None"))}</div>`;
      out.insertAdjacentHTML("beforeend", `<div class="hint" style="margin:6px 0 0">${esc(t("idlSum", "Checked: {n} · too little data yet: {w}", { n: r.checked, w: r.too_new }))}${r.unread.length ? ` · ${esc(t("idlUnread", "Could not be read: {names}", { names: r.unread.join(", ") }))}` : ""}</div>`);
    } catch (e) { out.textContent = e.message; }
  }

  function render() {
    const grid = document.getElementById("audit-grid");
    if (!grid || document.getElementById(ID)) return;
    const c = document.createElement("div");
    c.id = ID;
    c.className = "stats-chart-card";
    c.innerHTML = `
      <div class="settings-card-head">
        <h3>${ico("zap", 15)} ${esc(t("v63FinopsTitle", "Idle Virtual Machines & Servers"))}</h3>
        <button type="button" class="btn xs primary" id="v63-finops-scan">${esc(t("v63FinopsScanBtn", "Scan Idle Resources"))}</button>
      </div>
      <p class="hint" style="font-size:11.5px;margin:0 0 8px">${esc(t("idlHint", "Finds Proxmox machines that are switched off or hardly use the processor, and servers whose average load was low during the last 14 days."))}</p>
      <label style="font-size:11.5px;display:inline-flex;gap:6px;align-items:center">${esc(t("idlCpu", "Processor load below (%)"))} <input type="number" id="v63-finops-cpu" min="0" max="100" step="0.5" value="2" style="width:70px" /></label>
      <div id="v63-finops-out" style="font-size:11.5px;margin-top:8px;max-height:260px;overflow:auto"></div>`;
    grid.appendChild(c);
    c.querySelector("#v63-finops-scan").addEventListener("click", () => scan(c));
  }

  onTabOpen("tab-audit", render);
})();
