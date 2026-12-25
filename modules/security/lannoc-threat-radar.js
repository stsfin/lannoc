/* DNS & C2 Threat-Feed Radar (Abuse.ch Feodo Tracker & MalwareBazaar) card in Audit tab. */
(() => {
  "use strict";
  const { t, esc, ico, toast, rmmHeaders, fetchJson, postJson, onTabOpen } = window.LanMapCore;
  const ID = "z9-threat-radar-card";

  async function refresh(box) {
    try {
      const d = await fetchJson("/api/security/threat-radar", { headers: rmmHeaders() });
      const hits = (d.hits || []).map((h) => `<div style="padding:4px 0;border-bottom:1px solid var(--border)"><span class="badge err">${esc(h.kind)}</span> <b>${esc(h.host)}</b> → <code>${esc(h.ioc)}</code> <span class="hint">(${esc(h.feed)})</span></div>`).join("");
      box.innerHTML = `<div style="margin-bottom:6px">Feodo C2 IPs: <b>${d.feodo_ip_count || 0}</b> · Malware domains: <b>${d.malware_domain_count || 0}</b> · MalwareBazaar hashes: <b>${d.malware_hash_count || 0}</b></div>`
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
          <h3>${ico("shield", 15)} ${esc(t("thrRadarTitle", "DNS & C2 Threat-Feed Radar (Abuse.ch)"))}</h3>
          <div style="display:flex;gap:5px">
            <button type="button" class="btn xs" id="z9-thr-upd">${esc(t("thrUpdateFeeds", "Update Feeds"))}</button>
            <button type="button" class="btn xs primary" id="z9-thr-scan">${esc(t("v59DnsblRun", "Scan"))}</button>
          </div>
        </div>
        <div id="z9-thr-out" style="font-size:11.5px;max-height:240px;overflow:auto"></div>`;
      grid.appendChild(c);
      const out = c.querySelector("#z9-thr-out");
      c.querySelector("#z9-thr-upd")?.addEventListener("click", async () => {
        try { await postJson("/api/security/threat-radar/refresh", {}); toast(t("v61Saved", "Updated"), "ok"); refresh(out); }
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
