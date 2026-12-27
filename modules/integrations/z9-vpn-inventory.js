/* Z9 Control Center — VPN peers: the list on Stats, and the button that puts them on the map. */
(() => {
  "use strict";

  const { t, esc, setHtml, askServer, emptyHint } = window.LanMapCore;
  const byId = (id) => document.getElementById(id);

  let problem = "";
  let cachedVpnInventory = [];

  async function fetchVpnInventory() {
    try {
      const res = await window.LanMapCore.fetchOk("/api/vpn-inventory");
      cachedVpnInventory = Array.isArray(res.items) ? res.items : [];
      problem = "";
    } catch (err) {
      problem = err.message;
    }
    renderVpnInventoryCard();
  }

  function renderVpnInventoryCard() {
    const el = byId("stats-vpn-inv-list");
    if (!el) return;
    if (!cachedVpnInventory.length) {
      setHtml(el, emptyHint(problem, t("ui.noVpnInventory", "No WireGuard, Tailscale, or Site-to-Site VPN peers detected yet.")));
      return;
    }
    setHtml(el, cachedVpnInventory.map(v => `
      <div class="event-row" style="justify-content:space-between;gap:8px">
        <div style="min-width:0">
          <span style="color:${v.online ? "var(--green)" : "var(--red)"}">●</span>
          <span class="badge">${esc(v.type)}</span>
          <b>${esc(v.name)}</b>
          ${v.tunnelIp ? `<span class="hint">${esc(v.tunnelIp)}</span>` : ""}
          ${v.mac ? `<span class="hint">· ${esc(v.mac)}</span>` : ""}
        </div>
        <div class="hint" style="flex-shrink:0">${esc(v.connectedTo || "")}${v.site ? ` (${esc(v.site)})` : ""}</div>
      </div>
    `).join(""));
  }

  byId("btn-refresh-vpn-inv")?.addEventListener("click", () => fetchVpnInventory());
  window.LanMapStatsView.onDraw(renderVpnInventoryCard);
  window.addEventListener("lanmap:history", () => fetchVpnInventory());

  window.LanMapCore.press(byId("btn-vpn-sync"), async () => {
    try {
      const res = await askServer("/api/vpn-peers", {});
      const peers = Array.isArray(res.peers) ? res.peers : [];
      if (!peers.length) {
        window.LanMapApp?.flashBanner?.(`${t("ui.vpnNonePre", "🛡 VPN scan")}${res.source && res.source !== "none" ? ` (${res.source})` : ""}: ${t("ui.vpnNonePost", "0 active WireGuard/Tailscale peers found")}`, 4000);
        return;
      }
      const d = window.LanMapApp?.getData?.();
      const gw = d?.nodes?.find(n => n.category === "router") || d?.nodes?.[0];
      let added = 0;
      for (const p of peers) {
        if (window.LanMapViewLock.isReadOnly() || d?.nodes?.some(n => n.id === p.id)) continue;
        if (!added) window.LanMapApp?.pushUndoState?.(byId("btn-vpn-sync").textContent.trim());
        d.nodes.push({
          id: p.id, label: p.name || p.id, category: "vpn", room: "VPN",
          ips: p.ip ? [p.ip] : [], online: p.online !== false, confirmed: true,
          x: (gw?.x || 600) + 240, y: (gw?.y || 300) + added * 80
        });
        if (gw) d.links.push({ id: `lnk-${p.id}`, from: gw.id, to: p.id, type: "virtual", label: p.kind || "VPN", confirmed: true });
        added++;
      }
      if (added) { window.LanMapApp?.saveData?.(true); window.LanMapApp?.render?.(); }
      window.LanMapApp?.flashBanner?.(`🛡 VPN (${res.source}): ${peers.length} ${t("ui.vpnPeersPost", "peer(s)")}, ${added} ${t("ui.addedWord", "added")}`, 4000);
    } catch (err) {
      window.LanMapApp?.flashBanner?.(`${t("ui.vpnFailed", "⚠ VPN sync failed:")} ${err.message}`, 4000);
    }
  });
})();
