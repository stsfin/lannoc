/* LAN NOC v3.5.0 — OIDC/SSO, Multi-User Presence & SSE Sync,
 * Tailscale/Headscale/NetBird VPN Mesh, and Speedtest/Fiber/Audit Digest
 */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const trMsg = (s) => (window.LanMapI18n?.translateMsg?.(String(s || "")) || String(s || ""));
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  const VPN_SVG = `<svg viewBox="0 0 24 24" width="16" height="16" style="vertical-align:-3px"><rect x="2" y="2" width="20" height="20" rx="5" fill="#1E293B" stroke="#60A5FA" stroke-width="1.4"/><circle cx="7.5" cy="8.5" r="1.6" fill="#94A3B8"/><circle cx="12" cy="8.5" r="1.6" fill="#fff"/><circle cx="16.5" cy="8.5" r="1.6" fill="#94A3B8"/><circle cx="7.5" cy="13" r="1.6" fill="#fff"/><circle cx="12" cy="13" r="1.6" fill="#60A5FA"/><circle cx="16.5" cy="13" r="1.6" fill="#fff"/><circle cx="12" cy="17.5" r="1.6" fill="#fff"/></svg>`;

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

  // Handle OIDC callback token (?bm_token=...)
  try {
    const u = new URL(window.location.href);
    const bmTok = u.searchParams.get("bm_token");
    if (bmTok && bmTok.startsWith("lmb_")) {
      localStorage.setItem("lanmap_admin_token_v1", bmTok);
      u.searchParams.delete("bm_token");
      window.history.replaceState({}, "", u.pathname + u.search + u.hash);
    }
  } catch (_) {}

  let _oidcCfg = null;
  let _vpnCfg = null;
  let _vpnData = null;

  // ── 1. OIDC / SSO Settings Card (Business Mode Bubble) ───────────────────
  function mountOidcSettingsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v35-oidc-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v35-oidc-card";
      card.dataset.v26Cat = "business";
      grid.appendChild(card);
    }
    const c = _oidcCfg || {};
    card.innerHTML = `
      <div class="settings-card-head">
        <h2>🔑 ${esc(t("v35OidcTitle", "OIDC / SSO Login (Authentik, Authelia, Keycloak, Entra ID)"))}</h2>
        <button type="button" class="btn xs primary" id="v35-oidc-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
      </div>
      <p class="hint">${esc(t("v35OidcHint", "Allow Business Mode users to sign in via OpenID Connect (PKCE) and automatically map IdP groups to LAN NOC Security Groups."))}</p>
      <label class="chk" style="margin:4px 0 8px"><input type="checkbox" id="v35-oidc-en" ${c.enabled ? "checked" : ""} /><span>${esc(t("v35OidcEnable", "Enable OIDC / SSO Sign-In"))}</span></label>
      <div class="v24-row">
        <input id="v35-oidc-iss" type="text" placeholder="https://auth.example.com/application/o/lannoc/" value="${esc(c.issuerUrl || "")}" style="flex:1.4;min-width:210px" />
        <input id="v35-oidc-cid" type="text" placeholder="${esc(t("v31AzureClientPh", "Client ID"))}" value="${esc(c.clientId || "")}" style="flex:1;min-width:130px" />
      </div>
      <div class="v24-row" style="margin-top:6px">
        <input id="v35-oidc-sec" type="password" placeholder="${esc(c.hasSecret ? t("v31AzureSecretSavedPh", "Client Secret (saved)") : t("v31AzureSecretPh", "Client Secret (optional for PKCE)"))}" style="flex:1;min-width:140px" />
        <input id="v35-oidc-scopes" type="text" placeholder="openid profile email groups" value="${esc(c.scopes || "openid profile email groups")}" style="flex:1;min-width:150px" />
      </div>
      <div class="v24-row" style="margin-top:6px">
        <input id="v35-oidc-ga" type="text" placeholder="Admin Group (Administrators)" value="${esc(c.adminGroup || "Administrators")}" style="flex:1;min-width:110px" />
        <input id="v35-oidc-ge" type="text" placeholder="Engineer Group" value="${esc(c.engineerGroup || "Network Engineers")}" style="flex:1;min-width:110px" />
        <input id="v35-oidc-go" type="text" placeholder="Operator Group" value="${esc(c.operatorGroup || "Operators")}" style="flex:1;min-width:110px" />
      </div>
      <div class="hint" id="v35-oidc-msg" style="margin-top:6px"></div>
    `;
    card.querySelector("#v35-oidc-save")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v35-oidc-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v35/oidc/config", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            enabled: Boolean(card.querySelector("#v35-oidc-en")?.checked),
            issuerUrl: card.querySelector("#v35-oidc-iss")?.value?.trim() || "",
            clientId: card.querySelector("#v35-oidc-cid")?.value?.trim() || "",
            clientSecret: card.querySelector("#v35-oidc-sec")?.value?.trim() || "",
            scopes: card.querySelector("#v35-oidc-scopes")?.value?.trim() || "openid profile email groups",
            adminGroup: card.querySelector("#v35-oidc-ga")?.value?.trim() || "Administrators",
            engineerGroup: card.querySelector("#v35-oidc-ge")?.value?.trim() || "Network Engineers",
            operatorGroup: card.querySelector("#v35-oidc-go")?.value?.trim() || "Operators",
          }),
        });
        _oidcCfg = res.config || _oidcCfg;
        if (msg) msg.textContent = t("v24SavedOk", "✓ Saved.");
      } catch (e) {
        if (msg) msg.textContent = "❌ " + trMsg(e.message);
      }
    });
  }

  // ── 2. Tailscale / Headscale / NetBird Live VPN Mesh ─────────────────────
  function mountVpnSettingsCard() {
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
    card.innerHTML = `
      <div class="settings-card-head">
        <h2>${VPN_SVG} ${esc(t("v35VpnTitle", "Tailscale / Headscale / NetBird VPN Mesh"))}</h2>
        <button type="button" class="btn xs primary" id="v35-vpn-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
      </div>
      <p class="hint">${esc(t("v35VpnHint", "Monitor live VPN mesh peers, exit nodes, and key-expiry dates on the Stats dashboard and add remote peers to your Topology Map."))}</p>
      <label class="chk" style="margin:4px 0 8px"><input type="checkbox" id="v35-vpn-en" ${v.enabled ? "checked" : ""} /><span>${esc(t("v35VpnEnable", "Enable Live VPN Mesh Integration"))}</span></label>
      <div class="v24-row">
        <select id="v35-vpn-prov" style="width:130px">
          <option value="tailscale" ${v.provider === "tailscale" ? "selected" : ""}>Tailscale</option>
          <option value="headscale" ${v.provider === "headscale" ? "selected" : ""}>Headscale</option>
          <option value="netbird" ${v.provider === "netbird" ? "selected" : ""}>NetBird</option>
        </select>
        <input id="v35-vpn-url" type="text" placeholder="Headscale / NetBird URL (if self-hosted)" value="${esc(v.baseUrl || "")}" style="flex:1;min-width:170px" />
      </div>
      <div class="v24-row" style="margin-top:6px">
        <input id="v35-vpn-tn" type="text" placeholder="Tailnet (- for default)" value="${esc(v.tailnet || "-")}" style="width:130px" />
        <input id="v35-vpn-tok" type="password" placeholder="${esc(v.hasToken ? t("v31AzureSecretSavedPh", "API Token (saved)") : t("v33CfTokPh", "API Bearer Token"))}" style="flex:1;min-width:170px" />
      </div>
      <div class="hint" id="v35-vpn-msg" style="margin-top:6px"></div>
    `;
    card.querySelector("#v35-vpn-save")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v35-vpn-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v35/vpn-mesh/config", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            enabled: Boolean(card.querySelector("#v35-vpn-en")?.checked),
            provider: card.querySelector("#v35-vpn-prov")?.value || "tailscale",
            baseUrl: card.querySelector("#v35-vpn-url")?.value?.trim() || "",
            tailnet: card.querySelector("#v35-vpn-tn")?.value?.trim() || "-",
            apiToken: card.querySelector("#v35-vpn-tok")?.value?.trim() || "",
          }),
        });
        _vpnCfg = res.config || _vpnCfg;
        if (msg) msg.textContent = t("v24SavedOk", "✓ Saved.");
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
        <button type="button" class="btn xs" id="v35-vpn-refresh">🔄</button>
      </div>
    `;
    if (data.error) {
      html += `<div class="hint" style="color:#f87171">❌ ${esc(trMsg(data.error))}</div>`;
    } else {
      html += `<div style="display:flex;flex-direction:column;gap:4px;max-height:220px;overflow:auto">`;
      for (const p of peers.slice(0, 20)) {
        html += `<div style="display:flex;justify-content:space-between;align-items:center;padding:4px 8px;border-radius:6px;background:rgba(148,163,184,.08);font-size:11.5px">
          <span><b>${esc(p.name)}</b> <span class="hint">${esc(p.ip)} ${p.os ? "· " + esc(p.os) : ""}${p.exitNode ? " · 🚪 Exit" : ""}</span></span>
          <span style="color:${p.online ? "#34d399" : "#94a3b8"};font-weight:700">● ${p.online ? "Online" : "Offline"}</span>
        </div>`;
      }
      html += `</div>`;
    }
    card.innerHTML = html;
    card.querySelector("#v35-vpn-refresh")?.addEventListener("click", refreshVpnStats);
  }

  // ── 3. Digest Preview Card (Backups & Reports Bubble) ────────────────────
  function mountDigestCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v35-digest-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v35-digest-card";
      card.dataset.v26Cat = "backups";
      grid.appendChild(card);
    }
    card.innerHTML = `
      <div class="settings-card-head">
        <h2>📈 ${esc(t("v35DigestTitle", "Speedtest, Fiber & Audit Digest Preview"))}</h2>
        <button type="button" class="btn xs primary" id="v35-dig-btn">🔍 ${esc(t("v35DigestBtn", "Preview Digest"))}</button>
      </div>
      <p class="hint">${esc(t("v35DigestHint", "Preview latest ISP speedtest stats, Fiber ONT optical Rx/Tx levels, and recent Business Mode Audit Log entries included in reports."))}</p>
      <div id="v35-dig-out" class="hint" style="font-size:11.5px"></div>
    `;
    card.querySelector("#v35-dig-btn")?.addEventListener("click", async () => {
      const out = card.querySelector("#v35-dig-out");
      if (out) out.textContent = t("v24Loading", "Loading…");
      try {
        const d = await fetchJson("/api/v35/digest-preview");
        const parts = [];
        if (d.latestSpeedtest) parts.push(`⚡ Speedtest: ↓${d.latestSpeedtest.downMbps || "?"} / ↑${d.latestSpeedtest.upMbps || "?"} Mbps`);
        if (d.fiberOnt && d.fiberOnt.ok) parts.push(`🌐 Fiber: ${d.fiberOnt.ponState || "OK"} (Rx ${d.fiberOnt.rxDbm ?? "—"} dBm)`);
        if (Array.isArray(d.recentAudit)) parts.push(`🛡️ Audit entries: ${d.recentAudit.length}`);
        if (out) out.innerHTML = parts.map((x) => `<div>${esc(x)}</div>`).join("") || "No speedtest, fiber, or audit data yet.";
      } catch (e) {
        if (out) out.textContent = "❌ " + trMsg(e.message);
      }
    });
  }

  // ── 4. Real-Time Multi-User Presence & Live SSE Auto-Sync ────────────────
  const _clientId = "c_" + Math.random().toString(36).slice(2, 10);
  let _lastSeenPgVer = null;

  function renderPresencePill(count, users) {
    const bar = document.querySelector(".topbar-right") || document.getElementById("btn-auth-lock")?.parentElement;
    if (!bar) return;
    let pill = document.getElementById("v35-presence-pill");
    if (!pill) {
      pill = document.createElement("span");
      pill.id = "v35-presence-pill";
      pill.className = "badge";
      pill.style.cursor = "default";
      bar.prepend(pill);
    }
    pill.textContent = `👥 ${count} ${t("v35OnlineLbl", "online")}`;
    pill.title = (users || []).map((u) => `${u.displayName || u.username} (${u.tab})`).join("\n");
  }

  async function heartbeatPresence() {
    try {
      const tab = document.querySelector(".tab-btn.active")?.id?.replace("tab-", "") || "map";
      const j = await fetchJson(`/api/v35/presence?clientId=${encodeURIComponent(_clientId)}&tab=${encodeURIComponent(tab)}`, {
        headers: adminHeaders(),
      });
      renderPresencePill(j.count || 1, j.users || []);
    } catch (_) {}
  }

  function startSseSync() {
    if (typeof EventSource === "undefined") return;
    try {
      const es = new EventSource("/api/v35/events");
      es.addEventListener("topology_updated", (ev) => {
        try {
          const d = JSON.parse(ev.data || "{}");
          if (d.pgVersion && _lastSeenPgVer !== null && d.pgVersion > _lastSeenPgVer) {
            _lastSeenPgVer = d.pgVersion;
            if (!window.LanMapApp?.isDirty?.()) {
              window.location.reload();
            }
          } else if (d.pgVersion) {
            _lastSeenPgVer = d.pgVersion;
          }
        } catch (_) {}
      });
      es.onerror = () => {
        try { es.close(); } catch (_) {}
        setTimeout(startSseSync, 6000);
      };
    } catch (_) {}
  }

  async function loadConfigs() {
    try {
      const [o, v] = await Promise.all([
        fetchJson("/api/v35/oidc/config"),
        fetchJson("/api/v35/vpn-mesh/config"),
      ]);
      _oidcCfg = o.config || {};
      _vpnCfg = v.config || {};
      mountOidcSettingsCard();
      mountVpnSettingsCard();
      mountDigestCard();
    } catch (_) {}
  }

  async function refreshVpnStats() {
    try {
      const d = await fetchJson("/api/v35/vpn-mesh");
      _vpnData = d;
      renderVpnStatsCard(d);
    } catch (_) {}
  }

  function refreshLanguage() {
    mountOidcSettingsCard();
    mountVpnSettingsCard();
    mountDigestCard();
    if (_vpnData) renderVpnStatsCard(_vpnData);
  }

  window.LanMapV35 = { refreshLanguage, refreshVpnStats, getOidcEnabled: () => Boolean(_oidcCfg?.enabled) };

  function boot() {
    loadConfigs();
    refreshVpnStats();
    heartbeatPresence();
    setInterval(heartbeatPresence, 15000);
    startSseSync();
    document.getElementById("tab-stats")?.addEventListener("click", refreshVpnStats);
    document.getElementById("tab-settings")?.addEventListener("click", loadConfigs);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
