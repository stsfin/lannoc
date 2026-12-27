/* Z9 Control Center — The card with the Wi-Fi channels and networks nearby, on Stats. */
(() => {
  "use strict";

  const { t, esc, fetchJson, statsCard } = window.LanMapCore;

  let _wifiRadarBand = "24";

  async function mountWifiRadarCard() {
    const card = statsCard("stats-grid", "v49-wifi-radar-card");
    if (!card) return;
    let d = { aps: [], channels24: [], channels5: [], bestChannel24: null, bestChannel5: null, apCount: 0, source: "" };
    let failed = "";
    try { d = await fetchJson("/api/v49/wifi-radar"); } catch (e) { failed = `⚠ ${e.message}`; }

    const bandOf = (a) => ({ "6 GHz": "6", "5 GHz": "5", "2.4 GHz": "24" }[a.band] || (Number(a.channel || 0) > 14 ? "5" : "24"));
    const has6 = (d.aps || []).some((a) => bandOf(a) === "6");  // no bars for it: the server gives no load per channel
    const renderRadar = () => {
      const band = _wifiRadarBand === "6" && !has6 ? "24" : _wifiRadarBand;
      const chList = (band === "5" ? d.channels5 : band === "24" ? d.channels24 : []) || [];
      const bestCh = band === "5" ? d.bestChannel5 : d.bestChannel24;
      const maxScore = Math.max(100, ...chList.map((c) => Number(c.score || 0)));
      const bars = chList.map((c) => {
        const pct = Math.min(100, Math.round((Number(c.score || 0) / maxScore) * 100));
        const col = c.ch === bestCh ? "#22c55e" : (pct > 65 ? "#ef4444" : (pct > 30 ? "#f59e0b" : "#38bdf8"));
        return `<div style="flex:1;min-width:0;display:flex;flex-direction:column;align-items:center;gap:2px" title="Ch ${c.ch}: ${c.score}">
          <div style="width:100%;height:48px;display:flex;align-items:flex-end;background:rgba(148,163,184,.1);border-radius:4px;overflow:hidden">
            <div style="width:100%;height:${Math.max(4, pct)}%;background:${col}"></div>
          </div>
          <span style="font-size:${band === "5" ? "8px" : "9.5px"};color:${c.ch === bestCh ? "var(--green);font-weight:700" : "var(--muted)"}">${c.ch}</span>
        </div>`;
      }).join("");
      const bandAps = (d.aps || []).filter((a) => bandOf(a) === band);
      const apRows = bandAps.slice(0, 12).map((a) => `
        <div style="display:flex;justify-content:space-between;gap:6px;padding:3px 0;border-bottom:1px solid var(--border);font-size:11px">
          <span><b>${esc(a.ssid)}</b> <span class="hint">(${esc(a.band)} · Ch ${a.channel})</span></span>
          <span class="badge">${a.signalPct == null ? "—" : `${a.signalPct}%`}</span>
        </div>
      `).join("");
      card.innerHTML = `
        <div class="settings-card-head" style="margin-bottom:6px">
          <h3>📡 ${esc(t("v49WifiTitle", "Wi-Fi Channel Congestion Radar"))}</h3>
          <button type="button" class="btn xs" id="v49-wifi-ref">↻</button>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:8px;font-size:11.5px;align-items:center">
          <span class="badge" style="color:var(--green);border-color:var(--green);display:inline-flex;align-items:center;gap:4px">${window.LanMapIcons?.svg?.("wifi", 12) || ""} ${esc(t("v49WifiBest24", "Best 2.4 GHz"))}: ${d.bestChannel24 == null ? "—" : `Ch ${d.bestChannel24}`}</span>
          <span class="badge" style="color:var(--accent);border-color:var(--accent);display:inline-flex;align-items:center;gap:4px">${window.LanMapIcons?.svg?.("wifi", 12) || ""} ${esc(t("v49WifiBest5", "Best 5 GHz"))}: ${d.bestChannel5 == null ? "—" : `Ch ${d.bestChannel5}`}</span>
          ${d.source && d.source !== "no_wifi_nic" ? `<span class="badge" style="font-size:10px">${esc(d.source.replace("host_nic", "NIC").replace("unifi", "UniFi").replace("router_ap", "Router/AP"))}</span>` : ""}
          <div style="display:inline-flex;gap:4px;margin-left:auto;align-items:center">
            <button type="button" class="btn xs ${band === "24" ? "primary" : ""}" data-wifi-band="24">2.4 GHz</button>
            <button type="button" class="btn xs ${band === "5" ? "primary" : ""}" data-wifi-band="5">5 GHz</button>
            ${has6 ? `<button type="button" class="btn xs ${band === "6" ? "primary" : ""}" data-wifi-band="6">6 GHz</button>` : ""}
            <span class="hint">${bandAps.length} / ${d.apCount} APs</span>
          </div>
        </div>
        <div style="display:flex;gap:${band === "5" ? "2px" : "3px"};align-items:flex-end;margin-bottom:8px">${bars}</div>
        <div style="max-height:130px;overflow:auto">${apRows || (d.apCount ? "" : `<div class="hint">${esc(failed || t("v49WifiNoNic", "No local Wi-Fi adapter or UniFi / Router radio telemetry detected yet."))}</div>`)}</div>
      `;
      card.querySelector("#v49-wifi-ref")?.addEventListener("click", mountWifiRadarCard);
      card.querySelectorAll("[data-wifi-band]").forEach((btn) => {
        btn.addEventListener("click", () => {
          _wifiRadarBand = btn.getAttribute("data-wifi-band");
          renderRadar();
        });
      });
    };
    renderRadar();
  }

  function boot() {
    mountWifiRadarCard();
    document.getElementById("tab-stats")?.addEventListener("click", mountWifiRadarCard);
    window.addEventListener("lanmap:signed-in", mountWifiRadarCard);
    window.addEventListener("lanmap:langchange", mountWifiRadarCard);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 220));
  else setTimeout(boot, 220);
})();
