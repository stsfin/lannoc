/* Z9 Control Center — The card WireGuard & Tailscale VPN Overlay on the Stats page. */
(() => {
  "use strict";

  const { t, esc, trMsg, authHeaders, fetchJson, addStatsCard, fmtBytes } = window.Z9Core;

  function mount() {
    addStatsCard("v25-vpn-card", `
      <div class="v24-head">
        <h3>🛡️ ${esc(t("vpnPeerTitle", "WireGuard & Tailscale VPN Overlay"))}</h3>
        <button type="button" class="btn xs" id="v25-refresh-vpn">🔄 ${esc(t("commonRefreshBtn", "Refresh"))}</button>
      </div>
      <div class="v24-row">
        <input id="v25-ts-tailnet" type="text" placeholder="${esc(t("vpnPeerTsTailnetPh", "Tailnet (e.g. example.com or -)"))}" style="width:170px" />
        <input id="v25-ts-key" type="password" placeholder="${esc(t("vpnPeerTsKeyPh", "Tailscale API Key (optional)"))}" style="flex:1;min-width:140px" />
        <button type="button" class="btn xs" id="v25-save-vpn">💾 ${esc(t("commonSave", "Save"))}</button>
      </div>
      <div id="v25-vpn-body" class="hint">${esc(t("vpnPeerNoPeers", "No WireGuard or Tailscale peers detected yet. Install wg/tailscale CLI or add a Tailscale API key above."))}</div>
    `);
    document.getElementById("v25-refresh-vpn")?.addEventListener("click", loadVpnCard);
    document.getElementById("v25-save-vpn")?.addEventListener("click", saveVpnConfig);
    loadVpnCard();
  }

  async function loadVpnCard() {
    const body = document.getElementById("v25-vpn-body");
    if (!body) return;
    const save = document.getElementById("v25-save-vpn");
    save.disabled = true;  // until the saved values are in the fields
    try {
      const j = await fetchJson("/api/v25/vpn");
      save.disabled = false;
      if (j.config?.tailscaleTailnet && document.getElementById("v25-ts-tailnet")) {
        document.getElementById("v25-ts-tailnet").value = j.config.tailscaleTailnet;
      }
      const peers = [
        ...(j.wireguard?.peers || []),
        ...(j.tailscale?.peers || []),
      ];
      if (!peers.length) {
        body.textContent = t("vpnPeerNoPeers", "No WireGuard or Tailscale peers detected yet. Install wg/tailscale CLI or add a Tailscale API key above.");
        return;
      }
      const rows = peers.slice(0, 30).map((p) => `
        <tr>
          <td><b>${esc(p.name)}</b> <span class="v24-pill" style="font-size:10px">${esc(p.kind)}</span></td>
          <td>${esc(p.ip || p.allowedIps || p.endpoint || "—")}</td>
          <td><span class="v24-pill ${p.online ? "ok" : "warn"}">${esc(p.online ? t("svcUpWord", "up") : t("svcDownWord", "down"))}</span></td>
          <td>${p.rxBytes || p.txBytes ? `${fmtBytes(p.rxBytes)} / ${fmtBytes(p.txBytes)}` : esc(p.os || "—")}</td>
        </tr>
      `).join("");
      body.innerHTML = `<table class="v24-table"><thead><tr><th>${esc(t("vpnPeerColPeer", "Peer"))}</th><th>${esc(t("vpnPeerColEndpoint", "IP / Endpoint"))}</th><th>${esc(t("commonStatus", "Status"))}</th><th>${esc(t("netflowColTraffic", "RX / TX"))}</th></tr></thead><tbody>${rows}</tbody></table>`;
    } catch (err) {
      body.textContent = `⚠ ${trMsg(err.message || err)}`;
    }
  }

  async function saveVpnConfig() {
    const tailscaleTailnet = (document.getElementById("v25-ts-tailnet")?.value || "").trim();
    const tailscaleApiKey = (document.getElementById("v25-ts-key")?.value || "").trim();
    try {
      await fetchJson("/api/v25/vpn/config", {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify({ tailscaleTailnet, tailscaleApiKey }),
      });
      window.Z9App?.flashBanner?.(t("commonSavedTick", "✓ Saved."), 3000);
      loadVpnCard();
    } catch (err) {
      window.Z9App?.flashBanner?.(`⚠ ${trMsg(err.message || err)}`, 4000);
    }
  }

  function boot() {
    mount();
    window.addEventListener("z9:signed-in", loadVpnCard);
    window.addEventListener("z9:langchange", () => {
      document.getElementById("v25-vpn-card")?.remove();
      mount();
    });
  }

  boot();
})();
