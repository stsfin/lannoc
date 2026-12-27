/* Z9 Control Center — The card BGP / OSPF & Multi-Cloud Tunnels on the Stats page. */
(() => {
  "use strict";

  const { t, esc, fetchJson } = window.LanMapCore;

  let _routingData = null;
  let _routingErr = "";

  function renderRoutingCard(d) {
    const grid = document.getElementById("stats-grid");
    if (!grid) return;
    let card = document.getElementById("v39-routing-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v39-routing-card";
      card.className = "stats-chart-card";
      grid.appendChild(card);
    }
    const list = d?.tunnels || [];
    const rows = list.map((x) => `
      <div style="display:flex;justify-content:space-between;align-items:center;font-size:11.5px;padding:3px 0;border-bottom:1px solid var(--border)">
        <span><span class="badge ${x.state === "up" ? "ok" : x.state === "down" ? "warn" : ""}" style="font-size:10px">${esc(x.provider)}</span> <b>${esc(x.name)}</b></span>
        <span class="hint">${esc(x.detail || x.state)}</span>
      </div>
    `).join("");
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>🗺️ ${esc(t("v39RoutingTitle", "BGP / OSPF & Multi-Cloud Tunnels"))}</h3>
        <button type="button" class="btn xs" id="v39-rt-ref">🔄</button>
      </div>
      ${_routingErr ? `<div class="hint">${esc(_routingErr)}</div>` : rows || `<div class="hint">${esc(t("v39RoutingNone", "No BGP/OSPF gateways or cloud VPN tunnels configured yet."))}</div>`}
    `;
    card.querySelector("#v39-rt-ref")?.addEventListener("click", refreshRouting);
  }

  async function refreshRouting() {
    try {
      _routingData = await fetchJson("/api/v39/routing-tunnels");
      _routingErr = "";
    } catch (e) { _routingErr = "❌ " + e.message; }
    renderRoutingCard(_routingData);
  }

  function boot() {
    refreshRouting();
    document.getElementById("tab-stats")?.addEventListener("click", refreshRouting);
    window.addEventListener("lanmap:signed-in", refreshRouting);
    window.addEventListener("lanmap:langchange", () => { if (_routingData) renderRoutingCard(_routingData); });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
