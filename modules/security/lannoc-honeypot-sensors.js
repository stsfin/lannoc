/* Decoy ports on servers and probes (Audit): shows live bound ports, port-in-use warnings, and reported knocks. */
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
        <div id="v63-hp-status" class="hint" style="font-size:11.5px;margin:0 0 8px"></div>
        <div id="v63-hp-out" style="font-size:11.5px"></div>`;
      grid.appendChild(c);
    }
    const stEl = c.querySelector("#v63-hp-status");
    const out = c.querySelector("#v63-hp-out");
    try {
      const [cfgRes, r] = await Promise.all([
        fetchJson("/api/v63/honeypot/config", { headers: rmmHeaders() }).catch(() => ({ listening: false, sensor_status: {} })),
        fetchJson("/api/v63/honeypot/events", { headers: rmmHeaders() }),
      ]);
      const statusMap = (cfgRes && cfgRes.sensor_status) || {};
      const entries = Object.entries(statusMap);
      if (stEl) {
        if (!entries.length) {
          stEl.textContent = t("hpNote", "Servers and probes can open decoy ports and report here who touched one. So far they can be switched on only through the API (see the manual).");
        } else {
          stEl.innerHTML = entries.map(([sid, st]) => {
            const ok = (st.bound_ports || []).map((p) => `<span class="badge ok">:${esc(p)}</span>`).join(" ");
            const warn = (st.failed_ports || []).map((f) => `<span class="badge warn" title="${esc(f.reason || "")}">⚠ :${esc(f.port)}</span>`).join(" ");
            return `<div style="margin-bottom:3px"><strong>${esc(sid)}</strong> ${ok} ${warn}</div>`;
          }).join("");
        }
      }
      out.innerHTML = (r.events || []).slice(0, 8).map((e) => `
        <div style="padding:3px 0;border-top:1px solid var(--border)"><span class="hint" style="margin:0">${esc(window.LanMapI18n?.formatTs?.(e.ts) ?? e.ts)}</span>
          <code>${esc(e.src_ip)}</code>${e.matched_node ? ` <strong>${esc(e.matched_node.label)}</strong>` : ""} → ${esc(e.service)} :${esc(e.dst_port)}</div>`).join("") || esc(t("v74DcMdmNone", "None"));
    } catch (e) { out.textContent = e.message; }
  }

  onTabOpen("tab-audit", render);
})();
