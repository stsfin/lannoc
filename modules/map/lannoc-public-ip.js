/* Z9 Control Center — The card with the public IP address, its network and its changes on the Stats page. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson, toast } = window.LanMapCore;

  let _pubIpData = null;

  function renderPublicIpCard(data) {
    const grid = document.getElementById("stats-grid") || document.querySelector("#stats-view .stats-grid") || document.getElementById("stats-view");
    if (!grid || !data || !(data.ok || data.disabled)) return;
    let card = document.getElementById("stats-v33-pubip-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "stats-chart-card";
      card.id = "stats-v33-pubip-card";
      card.dataset.statsId = "v33-pubip";
      grid.appendChild(card);
    }
    const hist = (data.history || []).slice(0, 5);
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h2 style="margin:0">🌍 ${esc(t("v33PubIpTitle", "Public IP, ASN & ISP History"))}</h2>
        <button type="button" class="btn xs" id="v33-pubip-refresh">🔄</button>
      </div>
      ${data.disabled ? `<p class="hint">${esc(t("cliErrOff", "{name} is switched off in Settings.").replace("{name}", t("extLkPublicIp", "Public IP, ASN & Geolocation")))}</p>` : ""}
      <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:6px">
        ${data.ipv4 ? `<span class="badge ok">IPv4: <b>${esc(data.ipv4)}</b></span>` : ""}
        ${data.ipv6 ? `<span class="badge">IPv6: <b>${esc(data.ipv6)}</b></span>` : ""}
        ${data.org ? `<span class="badge">${esc(data.org)}</span>` : ""}
        ${data.location ? `<span class="badge" style="display:inline-flex;align-items:center;gap:4px">${window.LanMapIcons?.svg?.("pin", 12) || ""} ${esc(data.location)}</span>` : ""}
      </div>
      ${data.rdns ? `<div class="hint" style="margin-bottom:4px">rDNS: <code>${esc(data.rdns)}</code></div>` : ""}
      ${hist.length > 1 ? `<div class="hint" style="font-weight:700;margin-top:4px">${esc(t("v33PubIpHist", "Recent IP Changes"))}:</div>` + hist.map((h) => `<div class="hint" style="font-size:11px">${esc(h.ts)} · <b>${esc(h.ipv4 || "")}</b> ${esc(h.org || "")}</div>`).join("") : ""}
    `;
    card.querySelector("#v33-pubip-refresh")?.addEventListener("click", () => refreshPublicIp(true));
  }

  async function refreshPublicIp(asked) {
    try {
      const d = await fetchJson("/api/v33/public-ip", { headers: authHeaders() });
      _pubIpData = d;
      renderPublicIpCard(d);
    } catch (e) {
      if (asked === true) toast(e.message, "err");
    }
  }

  function boot() {
    refreshPublicIp();
    document.getElementById("tab-stats")?.addEventListener("click", () => refreshPublicIp());
    window.addEventListener("lanmap:signed-in", () => refreshPublicIp());
    window.addEventListener("lanmap:langchange", () => { if (_pubIpData) renderPublicIpCard(_pubIpData); });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
