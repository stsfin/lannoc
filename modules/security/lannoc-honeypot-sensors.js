/* Decoy ports on servers and probes (Audit). Agents cannot open them yet, so the card says so and shows only what was reported
 * through the API. The trap that works is the canary card (lannoc_canary_ports.py). */
(() => {
  "use strict";
  const { t, esc, ico, rmmHeaders, fetchJson, onTabOpen } = window.LanMapCore;
  const ID = "v63-honeypot-card";

  async function render() {
    const grid = document.getElementById("audit-grid");
    if (!grid) return;
    let c = document.getElementById(ID);
    if (!c) {
      c = document.createElement("div");
      c.id = ID;
      c.className = "stats-chart-card";
      c.innerHTML = `
        <div class="settings-card-head"><h3>${ico("shield", 15)} ${esc(t("v63HoneypotTitle", "LAN Honeypot / Canary Sensors"))}</h3></div>
        <p class="hint" style="font-size:11.5px;margin:0 0 8px">${esc(t("hpNote", "Agents and probes cannot open decoy ports yet, so nothing listens here. The trap that works today is the canary on this server. Hits that your own tools report through the API are listed below."))}</p>
        <div id="v63-hp-out" style="font-size:11.5px"></div>`;
      grid.appendChild(c);
    }
    const out = c.querySelector("#v63-hp-out");
    try {
      const r = await fetchJson("/api/v63/honeypot/events", { headers: rmmHeaders() });
      out.innerHTML = r.events.slice(0, 5).map((e) => `
        <div style="padding:3px 0;border-top:1px solid var(--border)"><span class="hint" style="margin:0">${esc(window.LanMapI18n?.formatTs?.(e.ts) ?? e.ts)}</span>
          <code>${esc(e.src_ip)}</code>${e.matched_node ? ` <strong>${esc(e.matched_node.label)}</strong>` : ""} → ${esc(e.service)} :${esc(e.dst_port)}</div>`).join("") || esc(t("v74DcMdmNone", "None"));
    } catch (e) { out.textContent = e.message; }
  }

  onTabOpen("tab-audit", render);
})();
