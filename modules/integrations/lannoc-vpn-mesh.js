/* Z9 Control Center — Tailscale, Headscale and NetBird: the settings card, and the card with their devices on Stats. */
(() => {
  "use strict";

  const { t, esc, ico, trMsg, authHeaders, fetchJson, drawCard, moreRows, say, loadSettings, secretGone } = window.LanMapCore;

  const VPN_SVG = `<svg viewBox="0 0 24 24" width="16" height="16" style="vertical-align:-3px"><rect x="2" y="2" width="20" height="20" rx="5" fill="#1E293B" stroke="#60A5FA" stroke-width="1.4"/><circle cx="7.5" cy="8.5" r="1.6" fill="#94A3B8"/><circle cx="12" cy="8.5" r="1.6" fill="#fff"/><circle cx="16.5" cy="8.5" r="1.6" fill="#94A3B8"/><circle cx="7.5" cy="13" r="1.6" fill="#fff"/><circle cx="12" cy="13" r="1.6" fill="#60A5FA"/><circle cx="16.5" cy="13" r="1.6" fill="#fff"/><circle cx="12" cy="17.5" r="1.6" fill="#fff"/></svg>`;

  let _vpnCfg = null;
  let _vpnData = null;

  function mountVpnSettingsCard(fresh) {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v35-vpn-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v35-vpn-card";
      card.dataset.v26Cat = "network";
      grid.appendChild(card);
    }
    const v = _vpnCfg || {};
    const vpnActive = Boolean(v.enabled);
    drawCard(card, `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>${VPN_SVG} ${esc(t("v35VpnTitle", "Tailscale / Headscale / NetBird VPN Mesh"))}</h2>
          <span class="badge ${vpnActive ? "ok" : ""}" id="v35-vpn-badge">${esc(vpnActive ? t("v37TotpOn", "Enabled") : t("notConfiguredLabel", "Not Configured"))}</span>
        </div>
        <button type="button" class="btn xs primary" id="v35-vpn-save" ${_vpnCfg ? "" : "disabled"}>${ico("save", 12)} ${esc(t("v24SaveBtn", "Save"))}</button>
      </div>
      <p class="hint">${esc(t("v35VpnHint", "Monitor live VPN mesh peers, exit nodes, and key-expiry dates on the Stats dashboard and add remote peers to your Topology Map."))}</p>
      <label class="chk" style="margin:4px 0 8px"><input type="checkbox" id="v35-vpn-en" ${v.enabled ? "checked" : ""} /><span>${esc(t("v35VpnEnable", "Enable Live VPN Mesh Integration"))}</span></label>
      <div class="v24-row">
        <select id="v35-vpn-prov" style="width:130px">
          <option value="tailscale" ${v.provider === "tailscale" ? "selected" : ""}>Tailscale</option>
          <option value="headscale" ${v.provider === "headscale" ? "selected" : ""}>Headscale</option>
          <option value="netbird" ${v.provider === "netbird" ? "selected" : ""}>NetBird</option>
        </select>
        <input id="v35-vpn-url" type="text" placeholder="${esc(t("vpnUrlPh", "Address of your own Headscale or NetBird server"))}" value="${esc(v.baseUrl || "")}" style="flex:1;min-width:170px" />
      </div>
      <div class="v24-row" style="margin-top:6px">
        <input id="v35-vpn-tn" type="text" placeholder="Tailnet" value="${esc(v.tailnet || "-")}" style="width:130px" />
        <input id="v35-vpn-tok" type="password" placeholder="${esc(v.hasToken ? t("v31AzureSecretSavedPh", "API Token (saved)") : t("v33CfTokPh", "API Bearer Token"))}" style="flex:1;min-width:170px" />
      </div>
      <div class="hint" id="v35-vpn-msg" style="margin-top:6px"></div>
    `, fresh);
    card.querySelector("#v35-vpn-save")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v35-vpn-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v35/vpn-mesh/config", {
          method: "POST",
          headers: authHeaders(),
          body: JSON.stringify({
            enabled: Boolean(card.querySelector("#v35-vpn-en")?.checked),
            provider: card.querySelector("#v35-vpn-prov")?.value || "tailscale",
            baseUrl: card.querySelector("#v35-vpn-url")?.value?.trim() || "",
            tailnet: card.querySelector("#v35-vpn-tn")?.value?.trim() || "-",
            apiToken: card.querySelector("#v35-vpn-tok")?.value?.trim() || "",
          }),
        });
        const gone = secretGone(_vpnCfg, res.config, "hasToken");
        _vpnCfg = res.config || _vpnCfg;
        mountVpnSettingsCard(true);
        say("v35-vpn-msg", t("v24SavedOk", "✓ Saved.") + gone);
        refreshVpnStats();
      } catch (e) {
        if (msg) msg.textContent = "❌ " + trMsg(e.message);
      }
    });
  }

  function renderVpnStatsCard(data) {
    const grid = document.getElementById("stats-grid") || document.querySelector("#stats-view .stats-grid") || document.getElementById("stats-view");
    if (!grid) return;
    let card = document.getElementById("stats-v35-vpn-card");
    if (!data || !data.enabled || !data.configured) {
      if (card) card.style.display = "none";
      return;
    }
    if (!card) {
      card = document.createElement("div");
      card.className = "stats-chart-card";
      card.id = "stats-v35-vpn-card";
      card.dataset.statsId = "v35-vpn";
      grid.appendChild(card);
    }
    card.style.display = "";
    const peers = data.peers || [];
    let html = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h2 style="margin:0;display:flex;align-items:center;gap:6px">${VPN_SVG} ${esc(t("v35VpnCardTitle", "VPN Mesh Peers"))} <span class="badge">${esc(data.provider || "")}</span> <span class="badge ok">${data.onlineCount || 0}/${data.total || 0}</span></h2>
        <button type="button" class="btn xs" id="v35-vpn-refresh" title="${esc(t("v24RefreshBtn", "Refresh"))}">${ico("refresh", 12)}</button>
      </div>
    `;
    if (data.error) {
      html += `<div class="hint" style="color:#f87171">❌ ${esc(trMsg(data.error))}</div>`;
    } else {
      html += `<div style="display:flex;flex-direction:column;gap:4px;max-height:220px;overflow:auto">`;
      for (const p of peers.slice(0, 20)) {
        html += `<div style="display:flex;justify-content:space-between;align-items:center;padding:4px 8px;border-radius:6px;background:rgba(148,163,184,.08);font-size:11.5px">
          <span><b>${esc(p.name)}</b> <span class="hint">${esc(p.ip)} ${p.os ? "· " + esc(p.os) : ""}${p.exitNode ? " · " + esc(t("vpnExitNode", "exit node")) : ""}</span></span>
          <span style="color:${p.online ? "#34d399" : "#94a3b8"};font-weight:700">● ${esc(p.online ? t("onlineLower", "online") : t("offlineLower", "offline"))}</span>
        </div>`;
      }
      html += `${moreRows(peers.length, 20)}</div>`;
    }
    card.innerHTML = html;
    card.querySelector("#v35-vpn-refresh")?.addEventListener("click", refreshVpnStats);
  }

  async function refreshVpnStats() {
    try {
      const d = await fetchJson("/api/v35/vpn-mesh");
      _vpnData = d;
      renderVpnStatsCard(d);
    } catch (_) {}
  }

  const load = () => loadSettings("/api/v35/vpn-mesh/config", "v35-vpn-msg", (c) => { _vpnCfg = c; }, mountVpnSettingsCard);

  function boot() {
    load();
    refreshVpnStats();
    document.getElementById("tab-settings")?.addEventListener("click", load);
    document.getElementById("tab-stats")?.addEventListener("click", refreshVpnStats);
    window.addEventListener("lanmap:signed-in", () => {
      load();
      refreshVpnStats();
    });
    window.addEventListener("lanmap:langchange", () => {
      mountVpnSettingsCard();
      if (_vpnData) renderVpnStatsCard(_vpnData);
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
