/* Connections to addresses on the malware lists of abuse.ch, seen by the NetFlow / sFlow collector (Audit). */
(() => {
  "use strict";
  const { t, esc, ico, toast, rmmHeaders, fetchJson, postJson, onTabOpen } = window.LanMapCore;
  const ID = "z9-threat-radar-card";

  async function refresh(box) {
    try {
      const d = await fetchJson("/api/security/threat-radar", { headers: rmmHeaders() });
      const hits = (d.hits || []).map((h) => `<div style="padding:4px 0;border-bottom:1px solid var(--border)"><b>${esc(h.host)}</b> <code>${esc(h.ip)}</code> ↔ <span class="badge err">${esc(h.ioc)}</span> <span class="hint">(${esc(h.feed)})</span></div>`).join("");
      box.innerHTML = `<div style="margin-bottom:6px">${esc(`Feodo Tracker + URLhaus: ${d.address_count || 0}`)}${d.refreshed_at ? ` · ${esc(new Date(d.refreshed_at).toLocaleString())}` : ""}</div>`
        + (d.collector_running ? "" : `<div class="hint" style="margin-bottom:6px">${esc(t("v46BlameEmpty", "No traffic data. Turn on the NetFlow collector and have your router send NetFlow, sFlow or IPFIX to it."))}</div>`)
        + (d.errors || []).map((x) => `<div class="hint">❌ ${esc(x)}</div>`).join("")
        + (hits || `<div class="hint">${esc(t("thrNoHits", "No C2 or malware indicator matches detected."))}</div>`);
    } catch (e) { box.textContent = e.message; }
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
          <h3>${ico("shield", 15)} ${esc(t("thrRadarTitle", "Connections to Known Malware Addresses (abuse.ch)"))}</h3>
          <div style="display:flex;gap:5px">
            <button type="button" class="btn xs" id="z9-thr-upd">${esc(t("thrUpdateFeeds", "Update Feeds"))}</button>
            <button type="button" class="btn xs primary" id="z9-thr-scan">${esc(t("v59DnsblRun", "Scan"))}</button>
          </div>
        </div>
        <div id="z9-thr-out" style="font-size:11.5px;max-height:240px;overflow:auto"></div>`;
      grid.appendChild(c);
      const out = c.querySelector("#z9-thr-out");
      c.querySelector("#z9-thr-upd")?.addEventListener("click", async () => {
        try { await postJson("/api/security/threat-radar/refresh", {}); refresh(out); }
        catch (e) { toast(e.message, "err"); }
      });
      c.querySelector("#z9-thr-scan")?.addEventListener("click", async () => {
        try { await postJson("/api/security/threat-radar/scan", {}); refresh(out); }
        catch (e) { toast(e.message, "err"); }
      });
    }
    refresh(c.querySelector("#z9-thr-out"));
  }

  onTabOpen("tab-audit", render);
})();
