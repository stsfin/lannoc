/* Z9 Control Center v3.1.0 — Microsoft Azure Hybrid Cloud & Network Integration */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const trMsg = (s) => (window.LanMapI18n?.translateMsg?.(String(s || "")) || String(s || ""));
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  const AZURE_SVG = `<svg viewBox="0 0 24 24" width="16" height="16" style="vertical-align:-3px;color:var(--accent,currentColor)"><path d="M13.05 3.2L6.6 18.8H2.2l6.9-14.3a1.3 1.3 0 0 1 1.18-.75h2.77z" fill="currentColor" opacity=".75"/><path d="M13.55 3.2l6.9 14.3a1.1 1.1 0 0 1-.98 1.6H9.9l4.2-3.4 2.1.4-4.1-9.8 1.45-3.1z" fill="currentColor"/><path d="M9.9 19.1h9.57l-2.6-3.1-7.95-1.15-2.32 4.25z" fill="currentColor" opacity=".55"/></svg>`;

  function adminHeaders() {
    const h = { "Content-Type": "application/json" };
    try {
      const tok = localStorage.getItem("lanmap_admin_token_v1");
      if (tok) h["X-LanMap-Token"] = tok;
    } catch (_) {}
    return h;
  }

  async function fetchJson(url, opts) {
    const r = await fetch(url, opts);
    const txt = await r.text();
    let j = null;
    try { j = txt ? JSON.parse(txt) : {}; } catch (_) {}
    if (!r.ok) throw new Error((j && (j.error || j.message)) || `HTTP ${r.status}`);
    return j || {};
  }

  function fmtBytes(b) {
    const n = Number(b) || 0;
    if (n < 1024) return `${n} B`;
    if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
    if (n < 1024 * 1024 * 1024) return `${(n / (1024 * 1024)).toFixed(1)} MB`;
    return `${(n / (1024 * 1024 * 1024)).toFixed(2)} GB`;
  }

  let _lastAzureData = null;
  let _lastConfig = null;

  function renderSettingsCardHtml() {
    const cfg = _lastConfig || {};
    const active = Boolean(cfg.enabled);
    return `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>${AZURE_SVG} ${esc(t("v31AzureTitle", "Microsoft Azure Hybrid Cloud"))}</h2>
          <span class="badge ${active ? "ok" : ""}" id="v31-az-badge">${esc(active ? t("v37TotpOn", "Enabled") : t("notConfiguredLabel", "Not Configured"))}</span>
        </div>
        <div style="display:flex;gap:6px;align-items:center">
          <button type="button" class="btn xs" id="v31-az-test">🧪 ${esc(t("v31AzureTestBtn", "Test"))}</button>
          <button type="button" class="btn xs primary" id="v31-az-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
      </div>
      <p class="hint">${esc(t("v31AzureHint", "Connect a Microsoft Azure Service Principal (Reader role on Subscription) to monitor VNets & CIDR overlaps, Site-to-Site VPN / ExpressRoute tunnels, Azure VMs, and Azure Arc hybrid servers."))}</p>
      <label class="chk" style="margin:4px 0 8px">
        <input type="checkbox" id="v31-az-enabled" ${cfg.enabled ? "checked" : ""} />
        <span>${esc(t("v31AzureEnable", "Enable Microsoft Azure Integration"))}</span>
      </label>
      <div class="v24-row">
        <input id="v31-az-tenant" type="text" placeholder="${esc(t("v31AzureTenantPh", "Directory (Tenant) ID"))}" value="${esc(cfg.tenantId || "")}" style="flex:1;min-width:170px" />
        <input id="v31-az-client" type="text" placeholder="${esc(t("v31AzureClientPh", "Application (Client) ID"))}" value="${esc(cfg.clientId || "")}" style="flex:1;min-width:170px" />
      </div>
      <div class="v24-row" style="margin-top:6px">
        <input id="v31-az-secret" type="password" placeholder="${esc(cfg.hasSecret ? t("v31AzureSecretSavedPh", "Client Secret (saved — leave blank to keep)") : t("v31AzureSecretPh", "Client Secret Value"))}" style="flex:1;min-width:170px" />
        <input id="v31-az-sub" type="text" placeholder="${esc(t("v31AzureSubPh", "Subscription ID (optional — auto-detect)"))}" value="${esc(cfg.subscriptionId || "")}" style="flex:1;min-width:170px" />
      </div>
      <div class="hint" id="v31-az-msg" style="margin-top:6px"></div>
    `;
  }

  function wireSettingsEvents(card) {
    card.querySelector("#v31-az-test")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v31-az-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v31/azure/test", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            tenantId: card.querySelector("#v31-az-tenant")?.value?.trim() || "",
            clientId: card.querySelector("#v31-az-client")?.value?.trim() || "",
            clientSecret: card.querySelector("#v31-az-secret")?.value?.trim() || "",
            subscriptionId: card.querySelector("#v31-az-sub")?.value?.trim() || "",
          }),
        });
        const subLabel = res.subscriptionName || res.subscriptionId || "";
        if (msg) msg.textContent = `✅ ${t("v31AzureConnected", "Connected")}: ${subLabel}`;
      } catch (e) {
        if (msg) msg.textContent = "❌ " + trMsg(e.message);
      }
    });

    card.querySelector("#v31-az-save")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v31-az-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v31/azure/config", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            enabled: Boolean(card.querySelector("#v31-az-enabled")?.checked),
            tenantId: card.querySelector("#v31-az-tenant")?.value?.trim() || "",
            clientId: card.querySelector("#v31-az-client")?.value?.trim() || "",
            clientSecret: card.querySelector("#v31-az-secret")?.value?.trim() || "",
            subscriptionId: card.querySelector("#v31-az-sub")?.value?.trim() || "",
          }),
        });
        _lastConfig = res.config || _lastConfig;
        if (card.querySelector("#v31-az-secret")) card.querySelector("#v31-az-secret").value = "";
        if (msg) msg.textContent = t("v24SavedOk", "✓ Saved.");
        refreshStats();
      } catch (e) {
        if (msg) msg.textContent = "❌ " + trMsg(e.message);
      }
    });
  }

  function mountSettingsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v31-azure-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v31-azure-card";
      card.dataset.v26Cat = "cloud";
      grid.appendChild(card);
    }
    card.innerHTML = renderSettingsCardHtml();
    wireSettingsEvents(card);
  }

  async function loadConfig() {
    try {
      const j = await fetchJson("/api/v31/azure/config");
      _lastConfig = j.config || {};
      mountSettingsCard();
    } catch (_) {}
  }

  function addAzureToMap() {
    const data = _lastAzureData;
    const app = window.LanMapApp;
    const topo = app?.getData?.() || window.topologyData;
    if (!data || !topo || !Array.isArray(topo.nodes)) return;
    const existing = topo.nodes.find((n) => n.id === "azure-cloud-gw" || n.icon === "azure");
    if (existing) {
      (window.LanMapUI ? window.LanMapUI.alert : alert)(t("v31AzureAlreadyOnMap", "Azure Cloud Gateway node is already on your Topology Map."));
      return;
    }
    const router = topo.nodes.find((n) => n.category === "infra" && /router|gateway|modem|wan/i.test(`${n.name} ${n.role || ""} ${n.icon || ""}`)) || topo.nodes[0];
    const rx = Number(router?.x || 400);
    const ry = Number(router?.y || 160);
    const vnetSummary = (data.vnets || []).map((v) => `${v.name} (${(v.prefixes || []).join(", ")})`).join(" · ");
    const node = {
      id: "azure-cloud-gw",
      name: `Azure Cloud (${data.subscriptionName || "VNet"})`,
      ip: (data.vnets?.[0]?.prefixes?.[0]) || "Azure",
      category: "infra",
      icon: "azure",
      role: "Microsoft Azure Hybrid Cloud",
      notes: vnetSummary || "Microsoft Azure VNet / VPN Gateway",
      status: (data.summary?.connectionsUp > 0 || (data.vnets || []).length > 0) ? "online" : "offline",
      x: rx + 210,
      y: Math.max(40, ry - 90),
    };
    topo.nodes.push(node);
    if (router && Array.isArray(topo.links)) {
      topo.links.push({
        source: router.id,
        target: node.id,
        type: "vpn",
        label: (data.connections?.[0]?.type) || "Azure VPN",
      });
    }
    try { app?.markDirty?.(); } catch (_) {}
    try { app?.render?.(); } catch (_) {}
    (window.LanMapUI ? window.LanMapUI.alert : alert)(t("v31AzureAddedToMap", "Added Microsoft Azure node to your Topology Map! Click 💾 Save in the toolbar to persist."));
  }

  function renderStatsCard(data) {
    const grid = document.getElementById("stats-grid") || document.querySelector("#stats-view .stats-grid") || document.getElementById("stats-view");
    if (!grid) return;
    let card = document.getElementById("stats-v31-azure-card");
    if (!data || !data.enabled || !data.configured) {
      if (card) card.style.display = "none";
      return;
    }
    if (!card) {
      card = document.createElement("div");
      card.className = "stats-chart-card";
      card.id = "stats-v31-azure-card";
      card.dataset.statsId = "v31-azure";
      grid.appendChild(card);
    }
    card.style.display = "";

    const sum = data.summary || {};
    const vnets = data.vnets || [];
    const conns = data.connections || [];
    const vms = data.vms || [];
    const arcs = data.arcMachines || [];

    const overlapPill = sum.overlapWarnings > 0
      ? `<span class="badge" style="background:rgba(248,113,113,.2);color:#f87171;border-color:rgba(248,113,113,.45)">⚠ ${sum.overlapWarnings} ${esc(t("v31AzureOverlapWarn", "CIDR Overlap"))}</span>`
      : "";

    let html = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h2 style="margin:0;display:flex;align-items:center;gap:6px;flex-wrap:wrap">${AZURE_SVG} ${esc(t("v31AzureTitle", "Microsoft Azure Hybrid Cloud"))} ${data.subscriptionName ? `<span class="badge">${esc(data.subscriptionName)}</span>` : ""} ${overlapPill}</h2>
        <div style="display:flex;gap:6px">
          <button type="button" class="btn xs" id="v31-az-add-map">＋ ${esc(t("v31AzureAddMapBtn", "Add to Map"))}</button>
          <button type="button" class="btn xs" id="v31-az-refresh">🔄</button>
        </div>
      </div>
    `;

    if (data.error) {
      html += `<div class="hint" style="color:#f87171">❌ ${esc(trMsg(data.error))}</div>`;
    } else {
      html += `
        <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:8px">
          <span class="badge">🌐 ${esc(t("v31AzureVnets", "VNets"))}: <b>${sum.vnets || 0}</b></span>
          <span class="badge">🛡 ${esc(t("v31AzureVpns", "VPN / ER"))}: <b>${sum.connectionsUp || 0}/${sum.connections || 0}</b></span>
          <span class="badge">🖥 ${esc(t("v31AzureVms", "VMs"))}: <b>${sum.vmsRunning || 0}/${sum.vms || 0}</b></span>
          ${arcs.length ? `<span class="badge">🔗 ${esc(t("v31AzureArc", "Azure Arc"))}: <b>${sum.arcConnected || 0}/${sum.arcMachines || 0}</b></span>` : ""}
        </div>
      `;

      // VPN / ExpressRoute Connections
      if (conns.length) {
        html += `<div style="font-size:11.5px;font-weight:700;margin:6px 0 3px">🛡 ${esc(t("v31AzureVpns", "VPN / ExpressRoute Tunnels"))}</div>`;
        html += `<div style="display:flex;flex-direction:column;gap:4px">`;
        for (const c of conns.slice(0, 12)) {
          const up = String(c.status || "").toLowerCase() === "connected";
          const stColor = up ? "#34d399" : "#f87171";
          html += `
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:4px 8px;border-radius:6px;background:rgba(148,163,184,.08);font-size:11.5px">
              <div style="min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">
                <a href="${esc(c.portalUrl)}" target="_blank" rel="noopener" style="color:inherit;font-weight:600;text-decoration:none">${esc(c.name)} ↗</a>
                <span class="hint" style="margin-left:6px">${esc(c.type)}${c.enableBgp ? " · BGP" : ""} · ↓${fmtBytes(c.ingressBytes)} ↑${fmtBytes(c.egressBytes)}</span>
              </div>
              <span style="color:${stColor};font-weight:700;white-space:nowrap">● ${esc(c.status)}</span>
            </div>`;
        }
        html += `</div>`;
      }

      // VNets
      if (vnets.length) {
        html += `<div style="font-size:11.5px;font-weight:700;margin:8px 0 3px">🌐 ${esc(t("v31AzureVnets", "Virtual Networks"))}</div>`;
        html += `<div style="display:flex;flex-direction:column;gap:4px">`;
        for (const v of vnets.slice(0, 12)) {
          const ov = (v.overlaps || []).length
            ? `<span style="color:#f87171;font-weight:700;margin-left:6px">⚠ ${esc(v.overlaps.join(", "))}</span>`
            : "";
          html += `
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:4px 8px;border-radius:6px;background:rgba(148,163,184,.08);font-size:11.5px">
              <div style="min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">
                <a href="${esc(v.portalUrl)}" target="_blank" rel="noopener" style="color:inherit;font-weight:600;text-decoration:none">${esc(v.name)} ↗</a>
                <span class="hint" style="margin-left:6px">${esc((v.prefixes || []).join(", "))} · ${v.subnets?.length || 0} ${esc(t("v31AzureSubnets", "subnets"))}${v.peerings?.length ? ` · ${v.peerings.length} ${esc(t("v31AzurePeerings", "peerings"))}` : ""}</span>
                ${ov}
              </div>
              <span class="hint" style="white-space:nowrap">${esc(v.location)}</span>
            </div>`;
        }
        html += `</div>`;
      }

      // VMs
      if (vms.length) {
        html += `<div style="font-size:11.5px;font-weight:700;margin:8px 0 3px">🖥 ${esc(t("v31AzureVms", "Virtual Machines"))}</div>`;
        html += `<div style="display:flex;flex-direction:column;gap:4px">`;
        for (const vm of vms.slice(0, 15)) {
          const stColor = vm.running ? "#34d399" : "#94a3b8";
          const ips = [vm.privateIp, vm.publicIp].filter(Boolean).join(" / ");
          html += `
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:4px 8px;border-radius:6px;background:rgba(148,163,184,.08);font-size:11.5px">
              <div style="min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">
                <a href="${esc(vm.portalUrl)}" target="_blank" rel="noopener" style="color:inherit;font-weight:600;text-decoration:none">${esc(vm.name)} ↗</a>
                <span class="hint" style="margin-left:6px">${esc(vm.size)}${vm.os ? ` · ${esc(vm.os)}` : ""}${ips ? ` · ${esc(ips)}` : ""}</span>
              </div>
              <span style="color:${stColor};font-weight:700;white-space:nowrap">● ${esc(vm.powerState)}</span>
            </div>`;
        }
        html += `</div>`;
      }

      // Azure Arc
      if (arcs.length) {
        html += `<div style="font-size:11.5px;font-weight:700;margin:8px 0 3px">🔗 ${esc(t("v31AzureArc", "Azure Arc Hybrid Servers"))}</div>`;
        html += `<div style="display:flex;flex-direction:column;gap:4px">`;
        for (const m of arcs.slice(0, 12)) {
          const stColor = m.connected ? "#34d399" : "#f87171";
          html += `
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:4px 8px;border-radius:6px;background:rgba(148,163,184,.08);font-size:11.5px">
              <div style="min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">
                <a href="${esc(m.portalUrl)}" target="_blank" rel="noopener" style="color:inherit;font-weight:600;text-decoration:none">${esc(m.name)} ↗</a>
                <span class="hint" style="margin-left:6px">${esc(m.os || m.location)}</span>
              </div>
              <span style="color:${stColor};font-weight:700;white-space:nowrap">● ${esc(m.status)}</span>
            </div>`;
        }
        html += `</div>`;
      }

      if (!vnets.length && !conns.length && !vms.length && !arcs.length) {
        html += `<div class="hint">${esc(t("v31AzureEmpty", "Connected, but no VNets, VPN Connections, VMs, or Azure Arc servers were found in this subscription."))}</div>`;
      }

      if ((data.errors || []).length) {
        html += `<div class="hint" style="color:#fbbf24;margin-top:6px">⚠ ${esc(data.errors.join(" · "))}</div>`;
      }
    }

    card.innerHTML = html;
    card.querySelector("#v31-az-refresh")?.addEventListener("click", () => refreshStats());
    card.querySelector("#v31-az-add-map")?.addEventListener("click", () => addAzureToMap());
  }

  async function refreshStats() {
    try {
      const data = await fetchJson("/api/v31/azure");
      _lastAzureData = data;
      renderStatsCard(data);
    } catch (_) {}
  }

  function refreshLanguage() {
    mountSettingsCard();
    if (_lastAzureData) renderStatsCard(_lastAzureData);
  }

  window.LanMapAzure = {
    AZURE_SVG,
    refreshStats,
    refreshLanguage,
  };

  function boot() {
    loadConfig();
    refreshStats();
    document.getElementById("tab-stats")?.addEventListener("click", () => refreshStats());
    document.getElementById("tab-settings")?.addEventListener("click", () => loadConfig());
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
