/* Z9 Control Center — Networks and IPv6 in Settings. */
(() => {
  "use strict";

  const { esc, onSettings } = window.LanMapCore;
  const P = window.LanMapPage;
  const { S, isReadOnly, pushUndoState, saveData, refreshRoomFilter, renderInspector } = P;

  // Theme switcher (persisted in localStorage, synced with Settings tab)
  const IPV6_KEY = "lanmap_ipv6_enabled_v1";
  function isIpv6Enabled() {
    try { return localStorage.getItem(IPV6_KEY) === "true"; } catch { return false; }
  }
  function applyIpv6Enabled(enabled, skipSave) {
    const val = Boolean(enabled);
    try { localStorage.setItem(IPV6_KEY, val ? "true" : "false"); } catch {}
    const chk = document.getElementById("set-ipv6-enabled");
    if (chk) chk.checked = val;
    const v6Row = document.getElementById("set-net-ipv6-row");
    if (v6Row) v6Row.style.display = val ? "" : "none";
    if (!skipSave) window.LanMapUiPreferences.save({ ipv6Enabled: val });
  }
  applyIpv6Enabled(isIpv6Enabled(), true);
  onSettings((res) => {  // scans follow the server's switch, so every browser shows that one
    const now = res?.uiPreferences?.ipv6Enabled;
    if (typeof now !== "boolean" || now === isIpv6Enabled()) return;
    applyIpv6Enabled(now, true);
    P.render?.();  // the map was drawn before the answer came
  });
  document.getElementById("set-ipv6-enabled")?.addEventListener("change", (e) => {
    applyIpv6Enabled(e.target.checked, false);
    renderNetworksSettings();
    renderInspector();
    P.render?.();
    if (S.activeTab === "ipam") window.LanMapPage.renderIpam?.();
  });

  function renderNetworksSettings() {
    const listEl = document.getElementById("set-networks-list");
    if (!listEl) return;
    const nets = Array.isArray(S.data.meta?.networks) ? S.data.meta.networks : [];
    const v6Row = document.getElementById("set-net-ipv6-row");
    if (v6Row) v6Row.style.display = isIpv6Enabled() ? "" : "none";
    if (!nets.length) {
      listEl.innerHTML = `<div class="hint">${esc(window.LanMapI18n?.t?.("ui.noNetworksConfigured", "No custom networks defined yet. Auto-detected /24 subnets still appear in IPAM.") || "No custom networks defined yet. Auto-detected /24 subnets still appear in IPAM.")}</div>`;
      return;
    }
    listEl.innerHTML = nets.map((net, idx) => `
      <div class="kv-row" style="padding:6px 10px;border:1px solid var(--border);border-radius:8px;background:var(--surface)">
        <div>
          <b>${esc(net.name || net.cidr)}</b>
          <span class="badge" style="margin-left:6px">${esc(net.cidr)}</span>
          ${net.site ? `<span class="badge" style="margin-left:4px">📍 ${esc(net.site)}</span>` : ""}
          ${net.vlan ? `<span class="badge" style="margin-left:4px">VLAN ${esc(net.vlan)}</span>` : ""}
          ${net.gateway ? `<span class="hint" style="margin-left:6px">GW ${esc(net.gateway)}</span>` : ""}
          ${(isIpv6Enabled() && net.ipv6Cidr) ? `<span class="badge" style="margin-left:4px">${esc(net.ipv6Cidr)}</span>` : ""}
        </div>
        <button type="button" class="btn xs danger btn-del-network" data-idx="${idx}" title="${esc(window.LanMapCore.t("v24DelBtn", "Delete"))}">🗑</button>
      </div>
    `).join("");
    listEl.querySelectorAll(".btn-del-network").forEach(btn => {
      btn.addEventListener("click", () => {
        if (isReadOnly()) return;
        const at = (S.data.meta?.networks || []).indexOf(nets[Number(btn.dataset.idx)]);
        if (at < 0) return;
        pushUndoState(window.LanMapCore.t("mapNetworks", "Networks"));
        S.data.meta.networks.splice(at, 1);
        saveData(true);
        refreshRoomFilter();
        renderNetworksSettings();
        if (S.activeTab === "ipam") window.LanMapPage.renderIpam?.();
      });
    });
  }
  renderNetworksSettings();
  window.addEventListener("lanmap:map-loaded", renderNetworksSettings);
  window.addEventListener("lanmap:langchange", renderNetworksSettings);

  document.getElementById("btn-add-network")?.addEventListener("click", () => {
    if (isReadOnly()) return;
    const msgEl = document.getElementById("set-networks-msg");
    const showNetMsg = (txt, isErr) => {
      if (!msgEl) return;
      msgEl.textContent = txt;
      msgEl.className = `settings-msg ${isErr ? "err" : "ok"}`;
    };
    const name = String(document.getElementById("set-net-name")?.value || "").trim();
    const cidr = String(document.getElementById("set-net-cidr")?.value || "").trim();
    const site = String(document.getElementById("set-net-site")?.value || "").trim();
    const vlan = String(document.getElementById("set-net-vlan")?.value || "").trim();
    const gateway = String(document.getElementById("set-net-gw")?.value || "").trim();
    const ipv6Cidr = String(document.getElementById("set-net-ipv6")?.value || "").trim();
    const m = cidr.match(/^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})\/(\d{1,2})$/);
    if (!m || [m[1], m[2], m[3], m[4]].some(o => Number(o) > 255) || Number(m[5]) < 16 || Number(m[5]) > 30) {
      showNetMsg(window.LanMapCore.t("mapCidrBad", "Enter an IPv4 network from /16 to /30, for example 10.10.0.0/22."), true);
      return;
    }
    pushUndoState(window.LanMapCore.t("mapNetworks", "Networks"));
    S.data.meta = S.data.meta || {};
    if (!Array.isArray(S.data.meta.networks)) S.data.meta.networks = [];
    S.data.meta.networks.push({
      id: "net-" + Date.now().toString(36),
      name: name || cidr,
      cidr,
      site,
      vlan,
      gateway,
      ipv6Cidr: isIpv6Enabled() ? ipv6Cidr : ""
    });
    saveData(true);
    ["set-net-name", "set-net-cidr", "set-net-site", "set-net-vlan", "set-net-gw", "set-net-ipv6"].forEach(id => {
      const el = document.getElementById(id);
      if (el) el.value = "";
    });
    refreshRoomFilter();
    renderNetworksSettings();
    if (S.activeTab === "ipam") window.LanMapPage.renderIpam?.();
    showNetMsg(window.LanMapCore.t("mapNetAdded", "Network added: {name}", { name: name || cidr }), false);
  });

  Object.assign(P, { isIpv6Enabled, renderNetworksSettings });
})();
