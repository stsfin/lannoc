/* Z9 Control Center — Security & access: OIDC/SSO, presence & live sync, VPN mesh, TLS watchtower, rogue DHCP/ARP guard, map tools (time travel, path tracer, inbox), chaos simulator, compliance pack, honeypot & CVE radar.
 *
 * Merged from the release-numbered modules lannoc-v35.js, lannoc-v42.js, lannoc-v44.js, lannoc-v46.js.
 * Each section below is one self-contained module (its own scope), kept in its original load order. */

/* ═══ formerly lannoc-v35.js ═══ */
/* Z9 Control Center v3.5.0 — OIDC/SSO, Multi-User Presence & SSE Sync,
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
      const tok = (sessionStorage.getItem("lanmap_auth_token_v1") || localStorage.getItem("lanmap_admin_token_v1"));
      if (tok) h["X-LanMap-Token"] = tok;
    } catch (_) {}
    return h;
  }

  async function fetchJson(url, opts) {
    const r = await fetch(url, opts);
    const txt = await r.text();
    let j = null;
    try { j = txt ? JSON.parse(txt) : {}; } catch (_) {}
    if (!r.ok) throw window.LanMapCore.errorFrom(j, r.status);
    return j || {};
  }

  let _oidcCfg = null;
  let _vpnCfg = null;
  let _vpnData = null;
  let _gitCfg = null;

  // ── 1. OIDC / SSO Settings Card (Business Mode Bubble) ───────────────────
  function mountOidcSettingsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v35-oidc-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v35-oidc-card";
      card.dataset.v26Cat = "security";
      grid.appendChild(card);
    }
    const c = _oidcCfg || {};
    const preset = c.providerPreset || "custom";
    const PRESETS = {
      google:    { iss: "https://accounts.google.com", scopes: "openid profile email" },
      entra:     { iss: "https://login.microsoftonline.com/<TENANT_ID>/v2.0", scopes: "openid profile email" },
      authentik: { iss: "https://auth.example.com/application/o/lannoc/", scopes: "openid profile email groups" },
      authelia:  { iss: "https://auth.example.com", scopes: "openid profile email groups" },
      keycloak:  { iss: "https://keycloak.example.com/realms/master", scopes: "openid profile email groups" },
    };
    const oidcActive = Boolean(c.enabled);
    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>🔑 ${esc(t("v35OidcTitle", "OIDC / SSO Login (Google, Entra ID, Authentik, Authelia, Keycloak)"))}</h2>
          <span class="badge ${oidcActive ? "ok" : ""}" id="v35-oidc-badge">${esc(oidcActive ? t("v37TotpOn", "Enabled") : t("notConfiguredLabel", "Not Configured"))}</span>
        </div>
        <button type="button" class="btn xs primary" id="v35-oidc-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
      </div>
      <p class="hint">${esc(t("v35OidcHint", "Allow users to sign in via Google, Microsoft Entra ID, or any OpenID Connect (PKCE) IdP with domain filtering and automatic RBAC group/email mapping."))}</p>
      <p class="hint" style="margin-top:-2px">${esc(t("v35OidcStepUpNote", "SSO step-up requires the provider to return auth_time in the ID token. Providers that omit it (such as Google) use Admin PIN or a passkey for step-up instead."))}</p>
      <div class="v24-row" style="justify-content:space-between;margin:4px 0 8px">
        <label class="chk"><input type="checkbox" id="v35-oidc-en" ${c.enabled ? "checked" : ""} /><span>${esc(t("v35OidcEnable", "Enable OIDC / SSO Sign-In"))}</span></label>
        <label class="chk"><input type="checkbox" id="v35-oidc-tls" ${c.verifySsl !== false ? "checked" : ""} /><span>${esc(t("hwVerify", "Check the TLS certificate"))}</span></label>
        <select id="v35-oidc-preset" style="width:210px">
          <option value="google" ${preset === "google" ? "selected" : ""}>Google / Google Workspace</option>
          <option value="entra" ${preset === "entra" ? "selected" : ""}>Microsoft Entra ID (Azure AD)</option>
          <option value="authentik" ${preset === "authentik" ? "selected" : ""}>Authentik</option>
          <option value="authelia" ${preset === "authelia" ? "selected" : ""}>Authelia</option>
          <option value="keycloak" ${preset === "keycloak" ? "selected" : ""}>Keycloak</option>
          <option value="custom" ${preset === "custom" ? "selected" : ""}>${esc(t("v37OidcPresetCustom", "Custom OIDC"))}</option>
        </select>
      </div>
      <div class="v24-row">
        <input id="v35-oidc-iss" type="text" placeholder="https://accounts.google.com" value="${esc(c.issuerUrl || "")}" style="flex:1.4;min-width:210px" />
        <input id="v35-oidc-cid" type="text" placeholder="${esc(t("v31AzureClientPh", "Client ID"))}" value="${esc(c.clientId || "")}" style="flex:1;min-width:130px" />
      </div>
      <div class="v24-row" style="margin-top:6px">
        <input id="v35-oidc-sec" type="password" placeholder="${esc(c.hasSecret ? t("v31AzureSecretSavedPh", "Client Secret (saved)") : t("v31AzureSecretPh", "Client Secret (optional for PKCE)"))}" style="flex:1;min-width:140px" />
        <input id="v35-oidc-scopes" type="text" placeholder="${esc(t("v37OidcScopesPh", "Scopes (default: openid profile email groups)"))}" value="${esc(c.scopes || "")}" style="flex:1;min-width:150px" />
      </div>
      <div class="v24-row" style="margin-top:6px">
        <input id="v35-oidc-dom" type="text" placeholder="${esc(t("v37OidcDomainPh", "Allowed domain (e.g. company.com)"))}" value="${esc(c.allowedDomain || "")}" style="flex:1;min-width:160px" />
        <input id="v35-oidc-aem" type="text" placeholder="${esc(t("v37OidcAdminEmailsPh", "Admin emails (comma-separated)"))}" value="${esc(c.adminEmails || "")}" style="flex:1.3;min-width:180px" />
      </div>
      <p class="hint" style="margin:8px 0 4px">${esc(t("v37OidcGroupsHint", "IdP Group Mapping (optional): Enter the group names from your identity provider (Authentik, Keycloak, Entra ID, etc.) that grant Administrators, Network Engineers, or Operators access in Z9 Control Center. Leave blank to use defaults or Admin emails above."))}</p>
      <div class="v24-row">
        <input id="v35-oidc-ga" type="text" placeholder="${esc(t("v37OidcAdminGrpPh", "Admin group (default: Administrators)"))}" value="${esc(c.adminGroup || "")}" style="flex:1;min-width:130px" />
        <input id="v35-oidc-ge" type="text" placeholder="${esc(t("v37OidcEngGrpPh", "Engineer group (default: Network Engineers)"))}" value="${esc(c.engineerGroup || "")}" style="flex:1;min-width:130px" />
        <input id="v35-oidc-go" type="text" placeholder="${esc(t("v37OidcOpGrpPh", "Operator group (default: Operators)"))}" value="${esc(c.operatorGroup || "")}" style="flex:1;min-width:130px" />
      </div>
      <div class="hint" id="v35-oidc-msg" style="margin-top:6px">${c.needsBusinessMode ? `⚠️ ${esc(t("oidcNeedsBm", "Single sign-on needs Business Mode, which is off. Until then nobody sees the sign-in button."))}` : ""}</div>
    `;
    card.querySelector("#v35-oidc-preset")?.addEventListener("change", (ev) => {
      const p = PRESETS[ev.target.value];
      if (!p) return;
      const issEl = card.querySelector("#v35-oidc-iss");
      const scEl = card.querySelector("#v35-oidc-scopes");
      if (issEl) issEl.value = p.iss;
      if (scEl) scEl.value = p.scopes;
    });
    card.querySelector("#v35-oidc-save")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v35-oidc-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v35/oidc/config", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            enabled: Boolean(card.querySelector("#v35-oidc-en")?.checked),
            verifySsl: Boolean(card.querySelector("#v35-oidc-tls")?.checked),
            providerPreset: card.querySelector("#v35-oidc-preset")?.value || "custom",
            issuerUrl: card.querySelector("#v35-oidc-iss")?.value?.trim() || "",
            clientId: card.querySelector("#v35-oidc-cid")?.value?.trim() || "",
            clientSecret: card.querySelector("#v35-oidc-sec")?.value?.trim() || "",
            scopes: card.querySelector("#v35-oidc-scopes")?.value?.trim() || "",
            allowedDomain: card.querySelector("#v35-oidc-dom")?.value?.trim() || "",
            adminEmails: card.querySelector("#v35-oidc-aem")?.value?.trim() || "",
            adminGroup: card.querySelector("#v35-oidc-ga")?.value?.trim() || "",
            engineerGroup: card.querySelector("#v35-oidc-ge")?.value?.trim() || "",
            operatorGroup: card.querySelector("#v35-oidc-go")?.value?.trim() || "",
          }),
        });
        const secretGone = Boolean(_oidcCfg?.hasSecret && !res.config?.hasSecret);
        _oidcCfg = res.config || _oidcCfg;
        mountOidcSettingsCard();
        const done = document.getElementById("v35-oidc-msg");
        done.textContent = [t("v24SavedOk", "✓ Saved."), secretGone ? t("errSecretNewAddress", "The address changed. Enter the password or token again.") : "", done.textContent].filter(Boolean).join(" ");
      } catch (e) {
        if (msg) msg.textContent = "❌ " + trMsg(e.message);
      }
    });
  }

  async function mountExternalLookupsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let data;
    try { data = await fetchJson("/api/external-lookups"); } catch (_) { return; } // without the saved choices a click on Save would turn all of them on
    let card = document.getElementById("settings-external-lookups-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-external-lookups-card";
      card.dataset.v26Cat = "security";
      grid.appendChild(card);
    }
    const lk = data.lookups || {};
    const hostsOf = (id) => (data.services || []).find((x) => x.id === id)?.hosts || "";
    const rows = [
      ["publicIp", t("extLkPublicIp", "Public IP, ASN & Geolocation")],
      ["spotPrice", t("extLkSpotPrice", "Electricity Spot-Price Feed")],
      ["dnsbl", t("extLkDnsbl", "DNS Blocklist Checks")],
      ["updateCheck", t("extLkUpdateCheck", "Z9 Version Update Checks")],
      ["macLookup", t("extLkMacLookup", "MAC Address Vendor Lookup")],
      ["rdap", t("extLkRdap", "Domain Registration (RDAP)")],
      ["threatFeed", t("thrRadarTitle", "Connections to Known Malware Addresses (abuse.ch)")],
    ];
    card.innerHTML = `
      <div class="settings-card-head">
        <h2>🌐 ${esc(t("extLkTitle", "Outside Lookups & Privacy"))}</h2>
        <button type="button" class="btn xs primary" id="ext-lk-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
      </div>
      <p class="hint">${esc(t("extLkHint", "Choose which external services Z9 may contact. When a switch is off, Z9 sends no requests to those addresses."))}</p>
      <div style="display:flex;flex-direction:column;gap:8px;margin-top:6px">
        ${rows.map(([key, lbl]) => `
          <label class="chk" style="align-items:flex-start;gap:8px">
            <input type="checkbox" class="ext-lk-chk" data-k="${key}" ${lk[key] !== false ? "checked" : ""} />
            <span><b>${esc(lbl)}</b><div class="hint" style="font-size:11px;margin-top:1px"><code>${esc(hostsOf(key))}</code></div></span>
          </label>
        `).join("")}
      </div>
      <div class="hint" id="ext-lk-msg" style="margin-top:6px"></div>
    `;
    card.querySelector("#ext-lk-save")?.addEventListener("click", async () => {
      const msg = card.querySelector("#ext-lk-msg");
      const lookups = {};
      card.querySelectorAll(".ext-lk-chk").forEach((c) => { lookups[c.dataset.k] = Boolean(c.checked); });
      try {
        await fetchJson("/api/external-lookups", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ lookups }) });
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
    const vpnActive = Boolean(v.enabled);
    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>${VPN_SVG} ${esc(t("v35VpnTitle", "Tailscale / Headscale / NetBird VPN Mesh"))}</h2>
          <span class="badge ${vpnActive ? "ok" : ""}" id="v35-vpn-badge">${esc(vpnActive ? t("v37TotpOn", "Enabled") : t("notConfiguredLabel", "Not Configured"))}</span>
        </div>
        <button type="button" class="btn xs primary" id="v35-vpn-save">${window.LanMapCore.ico("save", 12)} ${esc(t("v24SaveBtn", "Save"))}</button>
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
        <button type="button" class="btn xs" id="v35-vpn-refresh" title="${esc(t("v24RefreshBtn", "Refresh"))}">${window.LanMapCore.ico("refresh", 12)}</button>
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
        <h2>${window.LanMapCore.ico("barChart", 16)} ${esc(t("v35DigestTitle", "Speedtest, Fiber & Audit Digest Preview"))}</h2>
        <button type="button" class="btn xs primary" id="v35-dig-btn">${esc(t("v35DigestBtn", "Preview Digest"))}</button>
      </div>
      <p class="hint">${esc(t("v35DigestHint", "The latest speed test, the light level of the fibre terminal and the newest audit log entries of Business Mode in one place."))}</p>
      <div id="v35-dig-out" class="hint" style="font-size:11.5px"></div>
    `;
    card.querySelector("#v35-dig-btn")?.addEventListener("click", async () => {
      const out = card.querySelector("#v35-dig-out");
      if (out) out.textContent = t("v24Loading", "Loading…");
      try {
        const d = await fetchJson("/api/v35/digest-preview");
        const parts = [];
        const say = window.LanMapCore.serverText;
        if (d.latestSpeedtest) parts.push(say("digSpeed", "Speed test {ts}: {down} Mbps down, {ping} ms", { ts: window.LanMapI18n.formatDateTime(d.latestSpeedtest.ts), down: d.latestSpeedtest.downMbps, ping: d.latestSpeedtest.pingMs ?? "—" }));
        if (d.fiberOnt && d.fiberOnt.ok) parts.push(say("digFibre", "Fibre: {state}, received light {rx} dBm", { state: d.fiberOnt.linkUp === true ? t("svcUpWord", "up") : d.fiberOnt.linkUp === false ? t("svcDownWord", "down") : d.fiberOnt.ponState || t("v69StUnknown", "Unknown"), rx: d.fiberOnt.rxDbm ?? "—" }));
        if (Array.isArray(d.recentAudit) && d.recentAudit.length) parts.push(say("digAudit", "Audit log entries: {n}", { n: d.recentAudit.length }));
        if (out) out.innerHTML = parts.map((x) => `<div>${esc(x)}</div>`).join("") || esc(t("digNone", "There is no speed test, fibre or audit log data yet."));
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
    const who = (u) => u.displayName || u.username || (u.admin ? t("presenceAdmin", "Administrator") : t("presenceGuest", "Guest"));
    const where = (u) => document.getElementById(`tab-${u.tab}`)?.textContent.trim() || u.tab;
    pill.title = (users || []).map((u) => `${who(u)} (${where(u)})`).join("\n");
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
          // The server names the current version at every connect, so the first event only sets the starting point.
          const ver = Number(d.pgVersion) || 0;
          const known = _lastSeenPgVer === null ? ver : Math.max(_lastSeenPgVer, window.LanMapSavedPgVersion || 0);
          _lastSeenPgVer = Math.max(ver, known);
          if (ver > known && !window.LanMapApp?.isDirty?.()) window.location.reload();
        } catch (_) {}
      });
      es.onerror = () => {
        try { es.close(); } catch (_) {}
        setTimeout(startSseSync, 6000);
      };
    } catch (_) {}
  }

  // ── 5. Git-Backed Topology & Switch Config History (Backups Bubble) ──────
  function mountGitBackupCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v36-git-backup-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v36-git-backup-card";
      card.dataset.v26Cat = "backups";
      grid.appendChild(card);
    }
    const g = _gitCfg || {};
    const prov = g.provider || "github";
    const hist = Array.isArray(g.pushHistory) ? g.pushHistory.slice(0, 5) : [];
    const histHtml = hist.length
      ? `<div style="margin-top:8px;display:flex;flex-direction:column;gap:4px;font-size:11.5px">${hist
          .map((h) => {
            const sha = esc(String(h.sha || "").slice(0, 8));
            const shaEl = h.url
              ? `<a href="${esc(h.url)}" target="_blank" rel="noopener" style="color:var(--accent);text-decoration:none;font-family:ui-monospace,Consolas,monospace">${sha}</a>`
              : `<span style="font-family:ui-monospace,Consolas,monospace;color:var(--accent)">${sha}</span>`;
            return `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:4px 8px;border:1px solid var(--border);border-radius:6px">
              <span>${shaEl} · ${esc((h.files || []).join(", "))} <span style="color:var(--muted)">(${esc(window.LanMapI18n?.formatDateTime?.(h.pushedAt) || h.pushedAt || "")})</span></span>
              <span style="display:flex;gap:4px">
                <button type="button" class="btn xs v37-git-diff" data-sha="${esc(h.sha || "")}">🔍 ${esc(t("v37GitDiffBtn", "Diff"))}</button>
                <button type="button" class="btn xs v37-git-restore" data-sha="${esc(h.sha || "")}">↩ ${esc(t("v37GitRestoreBtn", "Restore"))}</button>
              </span>
            </div>`;
          })
          .join("")}</div>`
      : "";
    const core = window.LanMapCore;
    const noConfigs = () => t("gitNoSwitchConfigs", "The switch configurations could not be read, so only the map was pushed.");
    const call = (what, body) => core.postJson(`/api/v36/git-backup/${what}`, body, core.authHeaders());
    const gitActive = Boolean(g.enabled);
    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>🌿 ${esc(t("v36GitTitle", "Git-Backed Topology & Config History"))}</h2>
          <span class="badge ${gitActive ? "ok" : ""}" id="v36-git-badge">${esc(gitActive ? t("v37TotpOn", "Enabled") : t("notConfiguredLabel", "Not Configured"))}</span>
        </div>
        <div style="display:flex;gap:6px">
          <button type="button" class="btn xs" id="v36-git-test">🧪 ${esc(t("v31AzureTestBtn", "Test"))}</button>
          <button type="button" class="btn xs" id="v36-git-push">⬆️ ${esc(t("v36GitPushBtn", "Push Now"))}</button>
          <button type="button" class="btn xs primary" id="v36-git-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
      </div>
      <p class="hint">${esc(t("v36GitHint", "Auto-commit topology.json and switch config snapshots to a private GitHub, Gitea/Forgejo, or GitLab repository for full line-by-line history and diffs (zero external git binary required)."))}</p>
      <div class="v24-row" style="gap:14px;margin:4px 0 8px">
        <label class="chk"><input type="checkbox" id="v36-git-en" ${g.enabled ? "checked" : ""} /><span>${esc(t("v36GitEnable", "Enable Git Backup"))}</span></label>
        <label class="chk"><input type="checkbox" id="v36-git-auto" ${g.autoPushOnSave ? "checked" : ""} /><span>${esc(t("v36GitAutoPush", "Auto-push on Topology Save"))}</span></label>
        <label class="chk"><input type="checkbox" id="v36-git-sw" ${g.includeSwitchConfigs !== false ? "checked" : ""} /><span>${esc(t("v36GitIncludeSw", "Include Switch Config Snapshots"))}</span></label>
      </div>
      <div class="v24-row">
        <select id="v36-git-prov" style="width:155px">
          <option value="github" ${prov === "github" ? "selected" : ""}>GitHub</option>
          <option value="gitea" ${prov === "gitea" ? "selected" : ""}>Gitea / Forgejo</option>
          <option value="gitlab" ${prov === "gitlab" ? "selected" : ""}>GitLab</option>
        </select>
        <input id="v36-git-repo" type="text" placeholder="${esc(t("v36GitRepoPh", "owner/repo"))}" value="${esc(g.repo || "")}" style="flex:1.2;min-width:150px" />
        <input id="v36-git-branch" type="text" placeholder="main" value="${esc(g.branch || "main")}" style="width:100px" />
        <input id="v36-git-prefix" type="text" placeholder="lannoc-backups" value="${esc(g.pathPrefix ?? "lannoc-backups")}" style="flex:1;min-width:120px" />
      </div>
      <div class="v24-row" style="margin-top:6px">
        <input id="v36-git-base" type="text" placeholder="https://git.example.com (Gitea / GitLab)" value="${esc(g.apiBase || "")}" style="flex:1;min-width:180px" />
        <input id="v36-git-tok" type="password" placeholder="${esc(g.hasToken ? t("v36GitTokenSavedPh", "Personal Access Token (saved)") : t("v36GitTokenPh", "Personal Access Token"))}" style="flex:1;min-width:170px" />
      </div>
      <div class="hint" id="v36-git-msg" style="margin-top:6px">${g.lastStatus === "error" && g.lastError ? "❌ " + esc(core.errorText({ error: g.lastError, error_key: g.lastErrorKey, error_params: g.lastErrorParams })) : g.lastWarning ? "⚠ " + esc(noConfigs()) : ""}</div>
      ${histHtml}
    `;
    const collect = () => ({
      enabled: Boolean(card.querySelector("#v36-git-en")?.checked),
      autoPushOnSave: Boolean(card.querySelector("#v36-git-auto")?.checked),
      includeSwitchConfigs: Boolean(card.querySelector("#v36-git-sw")?.checked),
      provider: card.querySelector("#v36-git-prov")?.value || "github",
      repo: card.querySelector("#v36-git-repo")?.value?.trim() || "",
      branch: card.querySelector("#v36-git-branch")?.value?.trim() || "main",
      pathPrefix: card.querySelector("#v36-git-prefix")?.value?.trim() || "",
      apiBase: card.querySelector("#v36-git-base")?.value?.trim() || "",
      token: card.querySelector("#v36-git-tok")?.value?.trim() || "",
    });
    card.querySelector("#v36-git-save")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v36-git-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await call("config", collect());
        _gitCfg = res.config || _gitCfg;
        mountGitBackupCard();
        const m2 = document.querySelector("#settings-v36-git-backup-card #v36-git-msg");
        if (m2) m2.textContent = t("v24SavedOk", "✓ Saved.");
      } catch (e) {
        if (msg) msg.textContent = "❌ " + e.message;
      }
    });
    card.querySelector("#v36-git-test")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v36-git-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await call("test", collect());
        const notes = [`✅ ${res.repo} (${res.branch})`];
        if (!res.branchFound) notes.push(`⚠ ${core.t("gitNoBranch", "The branch {branch} does not exist yet. Make it in the repository first.", { branch: res.branch })}`);
        if (!res.private) notes.push(`⚠ ${t("gitPublicWarn", "This repository is public: anyone who can open the server can read your map there.")}`);
        if (msg) msg.textContent = notes.join(" ");
      } catch (e) {
        if (msg) msg.textContent = "❌ " + e.message;
      }
    });
    card.querySelector("#v36-git-push")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v36-git-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await call("push", {});
        if (res.config) _gitCfg = res.config;
        mountGitBackupCard();
        const m2 = document.querySelector("#settings-v36-git-backup-card #v36-git-msg");
        if (m2) m2.textContent = (res.unchanged ? t("gitUnchanged", "Nothing has changed since the last push.") : `${t("v36GitPushedOk", "✓ Pushed to Git")} (${res.commitSha.slice(0, 8)})`) + (res.warning ? ` ⚠ ${noConfigs()}` : "");
      } catch (e) {
        if (msg) msg.textContent = "❌ " + e.message;
      }
    });
    card.querySelectorAll(".v37-git-diff").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const msg = card.querySelector("#v36-git-msg");
        const sha = btn.dataset.sha;
        if (!sha) return;
        if (msg) msg.textContent = t("v24Loading", "Loading…");
        try {
          const d = await call("diff", { sha });
          const names = (rows) => (rows.length ? rows.slice(0, 8).join(", ") + (rows.length > 8 ? ` ${core.t("listMore", "+{n} more", { n: rows.length - 8 })}` : "") : "–");
          if (msg) msg.textContent = `🔍 ${core.t("gitDiffLine", "Devices since {sha}: {old} → {now}. Added: {added}. Removed: {removed}. Changed: {changed}.", { sha: sha.slice(0, 8), old: d.commitNodes, now: d.currentNodes, added: names(d.addedSinceCommit), removed: names(d.removedSinceCommit), changed: names(d.changedNodes) })}`;
        } catch (e) {
          if (msg) msg.textContent = "❌ " + e.message;
        }
      });
    });
    card.querySelectorAll(".v37-git-restore").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const msg = card.querySelector("#v36-git-msg");
        const sha = btn.dataset.sha;
        if (!sha) return;
        if (!(await window.LanMapUI.confirm(t("v37GitRestoreConfirm", "Restore topology.json from this Git commit? A local safety backup will be created first."), { danger: true }))) return;
        if (msg) msg.textContent = t("v24Loading", "Loading…");
        try {
          const r = await call("restore", { sha });
          if (msg) msg.textContent = `✅ ${core.t("gitRestored", "The map from {sha} is back (devices: {n}). The page reloads now.", { sha: sha.slice(0, 8), n: r.nodes })}`;
          setTimeout(() => window.location.reload(), 900);
        } catch (e) {
          if (msg) msg.textContent = "❌ " + e.message;
        }
      });
    });
  }

  // ── 6. Docker & Proxmox VE Quick-Actions (Automation Bubble) ──────────────
  function mountQuickActionsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v37-quick-actions-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v37-quick-actions-card";
      card.dataset.v26Cat = "automation";
      grid.appendChild(card);
    }
    card.innerHTML = `
      <div class="settings-card-head">
        <h2>⚡ ${esc(t("v37QaTitle", "Docker & Proxmox VE Quick-Actions"))}</h2>
      </div>
      <p class="hint">${esc(t("v37QaHint", "Start, stop, or restart Docker containers (local socket or TCP :2375) and Proxmox VE QEMU VMs / LXC containers directly from Z9 Control Center (Admin / Engineer only)."))}</p>
      <div class="v24-row">
        <select id="v37-qa-target" style="width:140px">
          <option value="docker">🐳 Docker</option>
          <option value="proxmox">🖥️ Proxmox VE</option>
        </select>
        <input id="v37-qa-a" type="text" placeholder="${esc(t("qaPhContainer", "Container name or ID"))}" style="flex:1;min-width:150px" />
        <input id="v37-qa-b" type="text" placeholder="${esc(t("qaPhHost", "Docker address (optional), host:port"))}" style="flex:1;min-width:140px" />
        <select id="v37-qa-vt" style="width:95px;display:none">
          <option value="qemu">QEMU</option>
          <option value="lxc">LXC</option>
        </select>
      </div>
      <div class="v24-row" style="margin-top:6px">
        <button type="button" class="btn xs" data-qa="start">▶ ${esc(t("v37QaStart", "Start"))}</button>
        <button type="button" class="btn xs" data-qa="restart">🔄 ${esc(t("v37QaRestart", "Restart / Reboot"))}</button>
        <button type="button" class="btn xs danger" data-qa="stop">⏹ ${esc(t("v37QaStop", "Stop"))}</button>
      </div>
      <div class="hint" id="v37-qa-msg" style="margin-top:6px"></div>
      <div id="v37-pve" style="display:none;margin-top:10px;padding-top:8px;border-top:1px solid var(--border)">
        <b style="font-size:12px">${esc(t("pveConn", "Connection to Proxmox"))}</b>
        <p class="hint">${esc(t("pveHint", "The address and an API token that may start and stop machines (VM.PowerMgmt). Flows and automation rules use the same connection."))}</p>
        <div class="v24-row">
          <input id="v37-pve-host" type="text" placeholder="pve.example.com:8006" style="flex:1;min-width:140px" />
          <input id="v37-pve-tid" type="text" placeholder="root@pam!z9" autocomplete="off" style="flex:1;min-width:120px" />
          <input id="v37-pve-sec" type="password" autocomplete="new-password" style="flex:1;min-width:140px" />
          <label class="checkbox-row" style="margin:0;font-size:12px"><input id="v37-pve-tls" type="checkbox" checked /> ${esc(t("hwVerify", "Check the TLS certificate"))}</label>
          <button type="button" class="btn xs primary" id="v37-pve-save">${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
      </div>
    `;
    const tgt = card.querySelector("#v37-qa-target");
    const vt = card.querySelector("#v37-qa-vt");
    const ph = window.LanMapCore.setPlaceholder;
    const fillPve = (c) => {
      card.querySelector("#v37-pve-host").value = c.host ? `${c.host}:${c.port}` : "";
      card.querySelector("#v37-pve-tid").value = c.tokenId || "";
      card.querySelector("#v37-pve-tls").checked = c.verifyTls;
      const sec = card.querySelector("#v37-pve-sec");
      sec.value = "";
      ph(sec, c.hasSecret ? t("savedLeaveBlankPh", "•••••••• (saved — leave blank to keep)") : t("tokenSecretPh", "API Token Secret"));
    };
    tgt?.addEventListener("change", async () => {
      const pve = tgt.value === "proxmox";
      if (vt) vt.style.display = pve ? "" : "none";
      card.querySelector("#v37-pve").style.display = pve ? "" : "none";
      ph(card.querySelector("#v37-qa-a"), pve ? t("qaPhNode", "Proxmox node") : t("qaPhContainer", "Container name or ID"));
      ph(card.querySelector("#v37-qa-b"), pve ? t("qaPhVmid", "Number of the VM or container") : t("qaPhHost", "Docker address (optional), host:port"));
      if (!pve) return;
      try { fillPve((await fetchJson("/api/v37/proxmox/config", { headers: adminHeaders() })).config); } catch (_) {}
    });
    card.querySelector("#v37-pve-save")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v37-qa-msg");
      try {
        const r = await window.LanMapCore.postJson("/api/v37/proxmox/config", {
          host: card.querySelector("#v37-pve-host").value, tokenId: card.querySelector("#v37-pve-tid").value, tokenSecret: card.querySelector("#v37-pve-sec").value,
          verifyTls: card.querySelector("#v37-pve-tls").checked,
        });
        fillPve(r.config);
        if (msg) msg.textContent = t("v24SavedOk", "✓ Saved.");
      } catch (e) {
        if (msg) msg.textContent = "❌ " + trMsg(e.message);
      }
    });
    card.querySelectorAll("[data-qa]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const msg = card.querySelector("#v37-qa-msg");
        const target = tgt?.value || "docker";
        const a = card.querySelector("#v37-qa-a")?.value?.trim() || "";
        const b = card.querySelector("#v37-qa-b")?.value?.trim() || "";
        let action = btn.dataset.qa;
        const kind = action;
        if (target === "proxmox") action = { restart: "reboot", stop: "shutdown" }[action] || action;  // "stop" would cut its power
        if (kind !== "start") {
          const name = target === "proxmox" ? `${a} / ${b}` : a;
          const ask = kind === "stop" ? ["askStop", "Stop {name}?"] : ["askRestart", "Restart {name}?"];
          if (!(await window.LanMapUI.confirm(window.LanMapCore.serverText(ask[0], ask[1], { name }), { danger: true, confirmText: btn.textContent.trim() }))) return;
        }
        if (msg) msg.textContent = t("v24Loading", "Loading…");
        try {
          const body = target === "docker"
            ? { target: "docker", container: a, host: b, action }
            : { target: "proxmox", node: a, vmid: b, vmtype: vt?.value || "qemu", action };
          const res = await window.LanMapCore.postJson("/api/v37/quick-action", body);
          if (msg) msg.textContent = `✅ ${target === "proxmox" ? `${a} / ${b}` : a}: ${btn.textContent.trim()}${res.upid ? " · " + res.upid : ""}`;
        } catch (e) {
          if (msg) msg.textContent = "❌ " + trMsg(e.message);
        }
      });
    });
  }

  async function loadConfigs() {
    try {
      const [o, v, g] = await Promise.all([
        fetchJson("/api/v35/oidc/config", { headers: adminHeaders() }),
        fetchJson("/api/v35/vpn-mesh/config"),
        fetchJson("/api/v36/git-backup/config"),
      ]);
      _oidcCfg = o.config || {};
      _vpnCfg = v.config || {};
      _gitCfg = g.config || {};
      mountOidcSettingsCard();
      mountExternalLookupsCard();
      mountVpnSettingsCard();
      mountDigestCard();
      mountGitBackupCard();
      mountQuickActionsCard();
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
    mountExternalLookupsCard();
    mountVpnSettingsCard();
    mountDigestCard();
    mountGitBackupCard();
    mountQuickActionsCard();
    if (_vpnData) renderVpnStatsCard(_vpnData);
  }

  window.LanMapV35 = {
    refreshLanguage,
    refreshVpnStats,
    getOidcEnabled: () => Boolean(_oidcCfg?.enabled),
    getOidcPreset: () => String(_oidcCfg?.providerPreset || "custom"),
  };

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
})();;

/* ═══ formerly lannoc-v42.js ═══ */
/* Z9 Control Center v4.2 — Phase 2 Visibility, Security & Operations UI:
 * 1. SSL/TLS Certificate Watchtower (Stats)
 * 2. ARP Spoof Guard (Audit)
 * 3. WAN Speedtest Tracker w/ SVG Sparkline (Stats)
 * 4. Docker Compose & Port-Map Visualizer (Stats)
 * 5. Incident Timeline & Device Runbooks (Stats)
 * 6. Topology Time-Travel Slider, Visual Path Tracer, Wi-Fi Heatmap,
 *    Discovered Devices Inbox & NOC Wallboard Mode (Map Tools + Ctrl+K)
 */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const trMsg = (s) => (window.LanMapI18n?.translateMsg?.(String(s || "")) || String(s || ""));
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function adminHeaders() {
    const h = { "Content-Type": "application/json" };
    try {
      const tok = (sessionStorage.getItem("lanmap_auth_token_v1") || localStorage.getItem("lanmap_admin_token_v1")) || sessionStorage.getItem("lanmap_admin_token");
      if (tok) h["X-LanMap-Token"] = tok;
    } catch (_) {}
    return h;
  }

  const fetchJson = (url, opts) => window.LanMapCore.fetchJson(url, opts);
  const fill = (key, en, params) => window.LanMapCore.serverText(key, en, params);

  function openModal(id, title, bodyHtml) {
    let m = document.getElementById(id);
    if (!m) {
      m = document.createElement("div");
      m.id = id;
      m.className = "modal-backdrop";
      document.body.appendChild(m);
      m.addEventListener("click", (e) => { if (e.target === m) m.classList.remove("open"); });
    }
    m.innerHTML = `
      <div class="modal-card" style="max-width:660px;width:94%;max-height:86vh;display:flex;flex-direction:column">
        <div class="modal-head">
          <h3>${title}</h3>
          <button type="button" class="btn xs" id="${id}-close">✕</button>
        </div>
        <div style="padding:14px;overflow:auto;display:flex;flex-direction:column;gap:10px">${bodyHtml}</div>
      </div>
    `;
    m.querySelector(`#${id}-close`)?.addEventListener("click", () => m.classList.remove("open"));
    m.classList.add("open");
    return m;
  }

  function ensureCard(grid, id, titleHtml) {
    let card = document.getElementById(id);
    if (!card) {
      card = document.createElement("div");
      card.id = id;
      card.className = "stats-chart-card";
      card.innerHTML = `<div class="settings-card-head" style="margin-bottom:6px"><h3>${titleHtml}</h3></div><div class="hint">${esc(t("v24Loading", "Loading…"))}</div>`;
      grid.appendChild(card);
    }
    return card;
  }

  function renderCardError(card, titleHtml, err, retryFn) {
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>${titleHtml}</h3>
        <button type="button" class="btn xs v42-retry">↻</button>
      </div>
      <div class="hint" style="color:#f59e0b">⚠️ ${esc(trMsg(err?.message || err || "Error"))}</div>
    `;
    card.querySelector(".v42-retry")?.addEventListener("click", retryFn);
  }

  // ── 1. SSL/TLS Watchtower retired (unified into Audit -> Domains & SSL card) ─
  async function renderSslCard() {
    document.getElementById("v42-ssl-card")?.remove();
  }

  // ── 2. ARP Spoof Guard Card (Audit) ──────────────────────────
  async function renderArpGuardCard() {
    const grid = document.getElementById("audit-grid") || document.getElementById("stats-grid");
    if (!grid) return;
    const titleHtml = `🛡️ ${esc(t("v42ArpTitle", "ARP Spoof Guard"))}`;
    const card = ensureCard(grid, "v42-arp-card", titleHtml);
    try {
      const d = await fetchJson("/api/v42/arp-guard");
      const alerts = d.alerts || [];
      const none = !d.liveArpCount;  // nothing to compare is not "clean"
      const col = alerts.length ? "#ef4444" : none ? "#f59e0b" : "#22c55e";
      const about = (a) => a.type === "ARP_FLIP"
        ? fill("v42ArpFlip", "{ip} answers from {new}, but it should be {old}.", { ip: a.ip, new: a.seenMac, old: a.expectedMac })
        : fill("v42ArpMulti", "{mac} answers for {n} addresses: {ips}. Normal for a router or a server with virtual machines, otherwise suspicious.", { mac: a.mac, n: a.count, ips: (a.ips || []).join(", ") });
      card.innerHTML = `
        <div class="settings-card-head" style="margin-bottom:6px">
          <div style="display:flex;align-items:center;gap:8px">
            <h3>🛡️ ${esc(t("v42ArpTitle", "ARP Spoof Guard"))}</h3>
            <span class="badge" style="color:${col};border-color:${col}">${alerts.length ? `${alerts.length} ${esc(t("v42AlertsWord", "Alerts"))}` : none ? "—" : esc(t("v42CleanWord", "Clean"))}</span>
          </div>
          <button type="button" class="btn xs" id="v42-arp-ok">✓ ${esc(t("v42ArpApprove", "Approve Baseline"))}</button>
        </div>
        <div class="hint" style="font-size:11px;margin-bottom:6px">${esc(t("v42ArpBaseLbl", "Baseline"))}: ${d.baselineCount} · ${esc(t("v42ArpLiveLbl", "Live ARP"))}: ${d.liveArpCount}</div>
        ${alerts.length ? alerts.slice(0, 6).map((a) => `<div style="font-size:11.5px;padding:3px 0;border-bottom:1px solid var(--border);color:#f59e0b">⚠️ ${esc(about(a))}</div>`).join("") : none ? `<div class="hint">⚠️ ${esc(t("v42ArpNone", "The address table of the Z9 server is empty, so nothing was checked."))}</div>` : `<div class="hint">✅ ${esc(t("v42ArpClean", "No MAC flips or suspicious ARP spoofing detected."))}</div>`}
      `;
      card.querySelector("#v42-arp-ok")?.addEventListener("click", async () => {
        try { await fetchJson("/api/v42/arp-guard/approve", { method: "POST", headers: adminHeaders(), body: "{}" }); } catch (e) { window.LanMapCore.toast(e.message, "err"); return; }
        renderArpGuardCard();
      });
      mountDependencyChips(true);
    } catch (e) { renderCardError(card, titleHtml, e, renderArpGuardCard); }
  }

  // ── 3. WAN Speedtest Tracker Card (Stats) ─────────────────────────────────
  window.addEventListener("lanmap:speedtest", (e) => { if (e.detail !== "wan") renderSpeedCard(); });
  async function renderSpeedCard() {
    const grid = document.getElementById("stats-grid");
    if (!grid) return;
    const titleHtml = `📈 ${esc(t("v42SpeedTitle", "WAN Speedtest Tracker"))}`;
    const card = ensureCard(grid, "v42-speed-card", titleHtml);
    try {
      const d = await fetchJson("/api/v42/speedtest");
      const hist = d.history || [];
      const last = hist[hist.length - 1];
      const maxM = Math.max(10, ...hist.map((x) => Number(x.downMbps || 0)));
      const pts = hist.map((x, i) => {
        const px = hist.length > 1 ? Math.round((i / (hist.length - 1)) * 280) : 140;
        const py = Math.round(52 - (Number(x.downMbps || 0) / maxM) * 44);
        return `${px},${py}`;
      }).join(" ");
      card.innerHTML = `
        <div class="settings-card-head" style="margin-bottom:6px">
          <h3>📈 ${esc(t("v42SpeedTitle", "WAN Speedtest Tracker"))}</h3>
          <button type="button" class="btn xs primary" id="v42-sp-run">▶ ${esc(t("v42SpeedRun", "Run Test"))}</button>
        </div>
        <div style="display:flex;gap:12px;align-items:center;margin-bottom:6px;font-size:12px">
          <span>⬇ <b>${last ? `${last.downMbps} Mbps` : "—"}</b></span>
          ${last?.upMbps != null ? `<span>⬆ <b>${last.upMbps} Mbps</b></span>` : ""}
          <span>⏱ <b>${last?.pingMs != null ? `${last.pingMs} ms` : "—"}</b></span>
          <span class="hint">${last ? esc(window.LanMapI18n.formatDateTime(last.ts)) : ""}</span>
        </div>
        ${hist.length ? `<svg viewBox="0 0 280 56" style="width:100%;height:56px"><polyline fill="none" stroke="#38bdf8" stroke-width="2" points="${pts}"/></svg>` : `<div class="hint">${esc(t("v42SpeedEmpty", "Run a WAN benchmark to start plotting historical throughput."))}</div>`}
        <div id="v42-sp-msg" class="hint" style="margin-top:4px;font-size:11px">${last?.error ? `⚠️ ${esc(last.error)}` : ""}</div>
      `;
      card.querySelector("#v42-sp-run")?.addEventListener("click", async (e) => {
        e.preventDefault();
        e.stopPropagation();
        const sv = document.getElementById("stats-view");
        const savedScroll = sv ? sv.scrollTop : 0;
        const btn = e.currentTarget;
        const msg = card.querySelector("#v42-sp-msg");
        btn.disabled = true;
        btn.textContent = "⏳…";
        if (msg) msg.textContent = t("v24Loading", "Loading…");
        try {
          const res = await fetchJson("/api/v42/speedtest/run", { method: "POST", headers: adminHeaders(), body: "{}" });
          window.dispatchEvent(new CustomEvent("lanmap:speedtest", { detail: "wan" }));
          await renderSpeedCard();
          const after = card.querySelector("#v42-sp-msg");
          if (res.ok === false && after) after.textContent = `⚠️ ${window.LanMapCore.errorText(res)}`;
          if (sv) sv.scrollTop = savedScroll;
        } catch (err) {
          btn.disabled = false;
          btn.textContent = `▶ ${t("v42SpeedRun", "Run Test")}`;
          if (msg) msg.textContent = "❌ " + trMsg(err?.message || err);
          if (sv) sv.scrollTop = savedScroll;
        }
      });
    } catch (e) { renderCardError(card, titleHtml, e, renderSpeedCard); }
  }

  // ── 4. Docker Compose & Port-Map Visualizer Card (Stats) ──────────────────
  // Drawn from what the Docker & Kubernetes card fetched, so the hosts are asked once for both.
  let lastContainers = null;
  window.addEventListener("lanmap:containers", (e) => { lastContainers = e.detail; renderDockerMapCard(); });

  function renderDockerMapCard() {
    const grid = document.getElementById("stats-grid");
    if (!grid) return;
    const titleHtml = `🐳 ${esc(t("v42DockerTitle", "Docker Compose & Port-Map"))}`;
    const card = ensureCard(grid, "v42-docker-card", titleHtml);
    if (!lastContainers) return;
    const ports = lastContainers.portMap || [];
    const count = (lastContainers.docker?.containers || []).length + (lastContainers.truenas?.apps || []).length;
    const clashes = ports.filter((p) => p.names.length > 1);
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>${titleHtml}</h3>
        <span class="badge ${clashes.length ? "warn" : "ok"}">${esc(fill("dockerCount", "{n} containers", { n: count }))}</span>
      </div>
      ${clashes.map((c) => `<div style="font-size:11.5px;color:#f59e0b;margin-bottom:4px">⚠️ ${esc(fill("dockerClash", "Port {port} on {host} is used by {names}", { port: `${c.port}/${c.proto}`, host: c.host, names: c.names.join(", ") }))}</div>`).join("")}
      <div style="max-height:230px;overflow:auto">${ports.map((p) => `<div style="display:flex;justify-content:space-between;gap:8px;font-size:11.5px;padding:3px 0;border-bottom:1px solid var(--border)">
        <span style="min-width:0;overflow:hidden;text-overflow:ellipsis"><b>${esc(p.names.join(", "))}</b> <span class="hint">(${esc(p.host)})</span></span>
        <code>${esc(p.port)}/${esc(p.proto)}</code>
      </div>`).join("")}</div>
      ${count ? "" : `<div class="hint">${esc(t("v42DockerEmpty", "No containers found. Enter the Docker address on the Docker & Kubernetes card."))}</div>`}
    `;
  }

  // ── 5. Incident Timeline & Device Runbooks Card (Audit) ───────────────────
  async function renderRunbooksCard() {
    const grid = document.getElementById("audit-grid") || document.getElementById("stats-grid");
    if (!grid) return;
    const titleHtml = `🧾 ${esc(t("v42RunbooksTitle", "Incident Timeline & Runbooks"))}`;
    const card = ensureCard(grid, "v42-runbooks-card", titleHtml);
    try {
      // Incidents come from the incident log (incidents.json), the same list as the Audit incident timeline.
      const [d, il] = await Promise.all([fetchJson("/api/v42/runbooks"), fetchJson("/api/v28/incidents")]);
      const incs = (il.incidents || []).filter((i) => !i.closed);
      const rbs = d.runbooks || {};
      const incTs = (i) => window.LanMapI18n?.formatDateTime?.(i.startedAt) || String(i.startedAt || "").replace("T", " ").slice(0, 16);
      const send = (url, body) => fetchJson(url, { method: "POST", headers: adminHeaders(), body: JSON.stringify(body) }).catch((e) => { window.LanMapCore.toast(e.message, "err"); return null; });
      card.innerHTML = `
        <div class="settings-card-head" style="margin-bottom:6px">
          <h3>🧾 ${esc(t("v42RunbooksTitle", "Incident Timeline & Runbooks"))}</h3>
          <button type="button" class="btn xs" id="v42-rb-open">📖 ${esc(t("v42RunbooksEdit", "Runbooks"))}</button>
        </div>
        <div class="v24-row" style="margin-bottom:6px">
          <input id="v42-inc-t" type="text" placeholder="${esc(t("v42IncPh", "Log incident (e.g. WAN flap on ONT)"))}" style="flex:1;font-size:11.5px" />
          <button type="button" class="btn xs primary" id="v42-inc-add">＋</button>
        </div>
        ${incs.slice(0, 6).map((i) => `<div style="display:flex;justify-content:space-between;align-items:center;font-size:11.5px;padding:3px 0;border-bottom:1px solid var(--border)">
          <span style="${i.status === "resolved" ? "text-decoration:line-through;opacity:.65" : ""}"><b>${esc(window.LanMapCore.serverText(i.titleKey, i.title, i.titleParams))}</b> <span class="hint">${esc(incTs(i))}</span></span>
          <button type="button" class="btn xs v42-inc-res" data-id="${esc(i.id)}" data-status="${i.status === "resolved" ? "open" : "resolved"}">${i.status === "resolved" ? "↺" : "✓"}</button>
        </div>`).join("") || `<div class="hint">${esc(t("v42IncEmpty", "No incidents logged yet."))}</div>`}
      `;
      card.querySelector("#v42-inc-add")?.addEventListener("click", async () => {
        const title = card.querySelector("#v42-inc-t")?.value?.trim();
        if (!title) return;
        if (await send("/api/v28/incidents", { title })) renderRunbooksCard();
      });
      card.querySelectorAll(".v42-inc-res").forEach((b) => b.addEventListener("click", async () => {
        if (await send("/api/v28/incidents", { id: b.dataset.id, status: b.dataset.status })) renderRunbooksCard();
      }));
      card.querySelector("#v42-rb-open")?.addEventListener("click", () => {
        const nodes = [...(window.LanMapApp?.getData?.()?.nodes || [])].sort((a, b) => String(a.label || a.id).localeCompare(String(b.label || b.id)));
        const opts = nodes.map((n) => `<option value="${esc(n.id)}">${esc(n.label || n.id)}</option>`).join("");
        const m = openModal("v42-rb-modal", `📖 ${esc(t("v42RunbooksTitle", "Device Recovery Runbooks"))}`, `
          <div class="v24-row">
            <select id="v42-rb-sel" style="flex:1">${opts}</select>
            <button type="button" class="btn xs primary" id="v42-rb-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
          </div>
          <textarea id="v42-rb-md" rows="10" maxlength="8000" placeholder="${esc(t("v42RbMdPh", "# Recovery Steps\n1. Check power & fiber LED\n2. Run Fiber ONT Auto-Recovery Flow")).replace(/\n/g, "&#10;")}" style="width:100%;font-family:ui-monospace,monospace;font-size:12px;padding:8px"></textarea>
          <div id="v42-rb-msg" class="hint"></div>
        `);
        const sel = m.querySelector("#v42-rb-sel");
        const ta = m.querySelector("#v42-rb-md");
        const loadCur = () => { if (sel && ta) ta.value = rbs[sel.value] || ""; };
        sel?.addEventListener("change", loadCur);
        loadCur();
        m.querySelector("#v42-rb-save")?.addEventListener("click", async () => {
          const nid = sel?.value;
          if (!nid) return;
          const res = await send("/api/v42/runbooks/save", { nodeId: nid, markdown: ta.value });
          if (res) rbs[nid] = ta.value;
          m.querySelector("#v42-rb-msg").textContent = res ? `✓ ${t("v42RbSaved", "Runbook saved.")}` : t("v42RbSaveErr", "Could not save the runbook.");
        });
      });
    } catch (e) { renderCardError(card, titleHtml, e, renderRunbooksCard); }
  }

  // ── 6. Map Tools: Time-Travel, Path Tracer, Wi-Fi Heatmap, Inbox, Wallboard ─
  // One time-travel view for both entry points (Tools palette and the MSP hub's Time-Machine tab):
  // compare the live map, snapshots captured by hand and Git topology backup commits with each other.
  async function renderTimeTravel(box) {
    if (!box) return;
    const fmtTs = (v) => window.LanMapI18n?.formatDateTime?.(v) || String(v || "").replace("T", " ").slice(0, 16);
    let src;
    try {
      src = await fetchJson("/api/v60/timemachine/snapshots");
    } catch (e) {
      box.innerHTML = `<div class="hint">❌ ${esc(trMsg(e.message))}</div>`;
      return;
    }
    const snaps = src.snapshots || [];
    const commits = (src.git && src.git.snapshots) || [];
    const devices = (n) => t("timeTravelDevices", "{n} devices").replace("{n}", n);
    const opt = (v, label) => `<option value="${esc(v)}">${esc(label)}</option>`;
    const options = [
      opt("live", t("timeTravelLive", "Live map")),
      snaps.length ? `<optgroup label="${esc(t("timeTravelSnapshots", "Saved snapshots"))}">${snaps.map((s) => opt(s.id, `${s.label && s.label !== s.ts ? `${s.label} · ` : ""}${fmtTs(s.ts)} (${devices(s.node_count)})`)).join("")}</optgroup>` : "",
      commits.length ? `<optgroup label="${esc(t("timeTravelGit", "Git topology backup"))}">${commits.map((c) => opt(c.ref || `git:${c.fullSha}`, `${c.sha} · ${c.date} · ${c.msg}`)).join("")}</optgroup>` : "",
    ].join("");
    const empty = !snaps.length && !commits.length;
    box.innerHTML = `
      <div class="v24-row" style="flex-wrap:wrap;gap:6px;align-items:center">
        <label style="font-size:12px">${esc(t("timeTravelFrom", "From"))} <select id="tt-from">${options}</select></label>
        <span>→</span>
        <label style="font-size:12px">${esc(t("timeTravelTo", "To"))} <select id="tt-to">${options}</select></label>
        <button type="button" class="btn xs" id="tt-capture">📸 ${esc(t("timeTravelCapture", "Capture snapshot"))}</button>
      </div>
      <div id="tt-out" class="hint" style="font-size:12px;margin-top:8px">${empty ? esc(t("timeTravelEmpty", "No snapshots yet. Capture one, or set up Git topology backup in Settings → Alerts & Backups.")) : ""}</div>
    `;
    const from = box.querySelector("#tt-from");
    const to = box.querySelector("#tt-to");
    const out = box.querySelector("#tt-out");
    // Start with the newest saved point in time against the live map.
    const newest = snaps[0]?.id || (commits[0] && (commits[0].ref || `git:${commits[0].fullSha}`)) || "live";
    if (from) from.value = newest;
    if (to) to.value = "live";
    const names = (rows) => rows.map((x) => esc(x.label || x.id)).join(", ") || "—";
    const run = async () => {
      if (!from || !to || from.value === to.value) { if (!empty) out.textContent = t("timeTravelPickTwo", "Pick two different points in time."); return; }
      out.textContent = t("timeTravelComparing", "Comparing…");
      try {
        const r = await fetchJson(`/api/v60/timemachine/diff?from=${encodeURIComponent(from.value)}&to=${encodeURIComponent(to.value)}`);
        const changed = (r.changed || []).map((x) => `${esc(x.label)} (${x.oldIp !== x.newIp ? `${esc(x.oldIp || "—")}→${esc(x.newIp || "—")}` : ""}${x.oldRoom !== undefined ? `${x.oldIp !== x.newIp ? ", " : ""}${esc(x.oldRoom || "—")}→${esc(x.newRoom || "—")}` : ""})`).join(", ") || "—";
        out.innerHTML = `
          <div style="color:#22c55e"><b>＋ ${esc(t("timeTravelAdded", "Added"))} (${(r.added || []).length}):</b> ${names(r.added || [])}</div>
          <div style="color:#ef4444;margin-top:4px"><b>－ ${esc(t("timeTravelRemoved", "Removed"))} (${(r.removed || []).length}):</b> ${names(r.removed || [])}</div>
          <div style="color:#f59e0b;margin-top:4px"><b>✎ ${esc(t("timeTravelChanged", "IP or room changed"))} (${(r.changed || []).length}):</b> ${changed}</div>
          ${r.status_compared ? `
          <div style="margin-top:4px"><b>⬇ ${esc(t("timeTravelWentOffline", "Went offline"))} (${(r.went_offline || []).length}):</b> ${names(r.went_offline || [])}</div>
          <div style="margin-top:4px"><b>⬆ ${esc(t("timeTravelCameOnline", "Came online"))} (${(r.came_online || []).length}):</b> ${names(r.came_online || [])}</div>` : `<div style="margin-top:4px">${esc(t("timeTravelNoStatus", "Online status is not compared: Git backups do not store it."))}</div>`}
          <div style="margin-top:4px"><b>🔗 ${esc(t("timeTravelLinks", "Links"))}:</b> +${(r.links_added || []).length} / −${(r.links_removed || []).length}</div>
        `;
      } catch (e) { out.textContent = "❌ " + trMsg(e.message); }
    };
    from?.addEventListener("change", run);
    to?.addEventListener("change", run);
    box.querySelector("#tt-capture")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v60/timemachine/snapshot", { method: "POST", headers: adminHeaders(), body: "{}" });
        window.LanMapUI?.toast?.(t("timeTravelCaptured", "Topology snapshot saved."), "ok");
        renderTimeTravel(box);
      } catch (e) { out.textContent = "❌ " + trMsg(e.message); }
    });
    if (!empty) run();
  }

  async function openTimeTravelModal() {
    const m = openModal("v42-tt-modal", `🕰️ ${esc(t("v42TimeTravel", "Topology Time-Travel & Visual Diff"))}`, `<div id="v42-tt-box"></div>`);
    await renderTimeTravel(m.querySelector("#v42-tt-box"));
  }

  function openPathTracerModal() {
    const nodes = window.LanMapApp?.getData?.()?.nodes || [];
    const opts = nodes.map((n) => `<option value="${esc(n.id)}">${esc(n.label || n.id)}${window.LanMapCore.nodeIp(n) ? ` (${esc(window.LanMapCore.nodeIp(n))})` : ""}</option>`).join("");
    const m = openModal("v42-pt-modal", `📡 ${esc(t("v42PathTracer", "Visual Path & Hop Tracer"))}`, `
      <div class="v24-row">
        <select id="v42-pt-a" style="flex:1">${opts}</select>
        <span>→</span>
        <select id="v42-pt-b" style="flex:1">${opts}</select>
        <button type="button" class="btn xs primary" id="v42-pt-go">📡 ${esc(t("v47TraceBtn", "Trace"))}</button>
      </div>
      <div class="v24-row">
        <input id="v42-pt-ext" type="text" placeholder="${esc(t("v47ExtTracePh", "Or external traceroute (e.g. 1.1.1.1)"))}" style="flex:1" />
        <button type="button" class="btn xs" id="v42-pt-ext-go">🌐 ${esc(t("v47ExtTraceBtn", "External Trace"))}</button>
      </div>
      <div id="v42-pt-out" class="hint">${esc(t("v47PtHint", "Pick two topology nodes or enter an external IP/domain."))}</div>
    `);
    const out = m.querySelector("#v42-pt-out");
    const trace = async (body) => {
      try { return await fetchJson("/api/v42/path-trace", { method: "POST", headers: adminHeaders(), body: JSON.stringify(body) }); } catch (e) { out.textContent = `❌ ${trMsg(e.message)}`; return null; }
    };
    m.querySelector("#v42-pt-go")?.addEventListener("click", async () => {
      out.textContent = t("v47TracingMsg", "Tracing…");
      const res = await trace({ fromId: m.querySelector("#v42-pt-a").value, toId: m.querySelector("#v42-pt-b").value });
      if (!res) return;
      out.innerHTML = res.reachable
        ? `<div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center">${(res.hops || []).map((h, i) => `${i ? "<span>→</span>" : ""}<span class="badge ok">${esc(h.label)}</span>`).join("")}</div>`
        : `<div style="color:#f59e0b">${esc(t("v47PtNoPath", "No connected L2/L3 edge path found between those nodes."))}</div>`;
    });
    m.querySelector("#v42-pt-ext-go")?.addEventListener("click", async () => {
      out.textContent = t("v47RunningTraceMsg", "Running traceroute…");
      const res = await trace({ externalHost: m.querySelector("#v42-pt-ext").value.trim() || " " });
      if (!res) return;
      out.innerHTML = (res.hops || []).map((h) => `<div style="font-size:12px">${h.hop}. <code>${esc(h.ip)}</code>${h.ms === "*" ? "" : ` (${esc(h.ms)} ms)`}</div>`).join("") || `<div class="hint">${esc(t("v47PtNoHops", "No hops returned."))}</div>`;
    });
  }

  async function openDiscoveryInboxModal() {
    let d;
    try { d = await fetchJson("/api/v42/inbox"); } catch (e) { window.LanMapCore.toast(e.message, "err"); return; }
    const items = d.items || [];
    const svgI = (n, sz = 14) => (window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon(n, sz, true) : "");
    const m = openModal("v42-inbox-modal", `${svgI("inbox", 15)} ${esc(t("v42InboxTitle", "Discovered Devices Inbox"))} (${d.total || 0})`, (items.length ? items.map((it) => `
      <div style="display:flex;justify-content:space-between;align-items:center;padding:6px 8px;border:1px solid var(--border);border-radius:8px;font-size:12px">
        <span><b>${esc(it.ip)}</b> · <code>${esc(it.mac)}</code></span>
        <button type="button" class="btn xs v42-inb-ign" data-k="${esc(it.mac)}">✕ ${esc(t("v47IgnoreBtn", "Ignore"))}</button>
      </div>
    `).join("") : `<div class="hint" style="display:flex;align-items:center;gap:6px">${svgI("check", 14)}<span>${esc(t("v42InboxEmpty", "No unplaced LAN devices waiting in the inbox!"))}</span></div>`) + (d.ignoredCount ? `<div><button type="button" class="btn xs" id="v42-inb-reset">${esc(t("resetIgnored", "↺ Reset Ignored"))} (${d.ignoredCount})</button></div>` : ""));
    const ignore = async (body) => {
      try { await fetchJson("/api/v42/inbox/ignore", { method: "POST", headers: adminHeaders(), body: JSON.stringify(body) }); } catch (e) { window.LanMapCore.toast(e.message, "err"); return; }
      openDiscoveryInboxModal();
    };
    m.querySelector("#v42-inb-reset")?.addEventListener("click", () => ignore({ reset: true }));
    m.querySelectorAll(".v42-inb-ign").forEach((b) => b.addEventListener("click", () => ignore({ key: b.dataset.k })));
  }

  // Wi-Fi Coverage Heatmap Overlay (SVG rings over AP / router nodes)
  let _wifiHeatOn = false;
  function toggleWifiHeatmap() {
    _wifiHeatOn = !_wifiHeatOn;
    if (_wifiHeatOn && document.getElementById("map-view")?.classList.contains("hidden")) {
      document.getElementById("tab-map")?.click();
    }
    const vizSel = document.getElementById("viz-overlay");
    if (vizSel) {
      vizSel.value = _wifiHeatOn ? "wifi" : "none";
      vizSel.dispatchEvent(new Event("change", { bubbles: true }));
    }
    const svg = document.getElementById("svg") || document.querySelector("#map-wrap svg, svg#canvas, svg#network-svg");
    const old = document.getElementById("v42-wifi-heat-layer");
    if (old) old.remove();
    const btn = document.getElementById("v42-btn-wifi");
    if (btn) btn.classList.toggle("active", _wifiHeatOn);
    if (!_wifiHeatOn || !svg) return;
    const vp = document.getElementById("viewport") || svg.querySelector("g#viewport, g.viewport, g") || svg;
    const g = document.createElementNS("http://www.w3.org/2000/svg", "g");
    g.id = "v42-wifi-heat-layer";
    g.setAttribute("pointer-events", "none");
    const nodes = window.LanMapApp?.getData?.()?.nodes || window.TOPOLOGY_DATA?.nodes || window.__lanmapTopology?.nodes || [];
    nodes.filter((n) => ["ap", "wifi", "router", "mesh"].includes(String(n.category || "").toLowerCase()) || /ap|wifi|unifi|eap|deco|orbi|aimesh/i.test(String(n.label || ""))).forEach((n) => {
      const cx = Number(n.x || 0) + 75, cy = Number(n.y || 0) + 32;
      [[260, "rgba(56,189,248,0.08)", "#38bdf8"], [165, "rgba(34,197,94,0.12)", "#22c55e"], [85, "rgba(34,197,94,0.18)", "#4ade80"]].forEach(([r, fill, stroke]) => {
        const c = document.createElementNS("http://www.w3.org/2000/svg", "circle");
        c.setAttribute("cx", cx); c.setAttribute("cy", cy); c.setAttribute("r", r);
        c.setAttribute("fill", fill); c.setAttribute("stroke", stroke); c.setAttribute("stroke-opacity", "0.35"); c.setAttribute("stroke-dasharray", "5 4");
        g.appendChild(c);
      });
    });
    vp.insertBefore(g, vp.firstChild);
  }

  // NOC Wallboard / TV Kiosk Auto-Rotate Mode (Full Polish)
  const WB_CFG_KEY = "lanmap_wallboard_cfg_v1";
  const WB_ALL_VIEWS = [
    { id: "tab-map", labelKey: "v54WbMap", fb: "Map" },
    { id: "tab-stats", labelKey: "v54WbStats", fb: "Stats" },
    { id: "tab-audit", labelKey: "v54WbAudit", fb: "Audit" },
    { id: "tab-rack", labelKey: "v54WbRack", fb: "Rack" },
    { id: "auto-mon", labelKey: "v55WbAutoTitle", fb: "Automation Monitor" },
    { id: "iso3d", labelKey: "v54WbIso3d", fb: "Isometric 3D" },
  ];
  let _wbTimer = null;
  let _wbClockTimer = null;
  let _wbBurnTimer = null;
  let _wbEscHandler = null;
  let _wbScrollRaf = 0;
  let _wbScrollDelay = 0;

  function stopWbAutoScroll() {
    if (_wbScrollDelay) { clearTimeout(_wbScrollDelay); _wbScrollDelay = 0; }
    if (_wbScrollRaf) { cancelAnimationFrame(_wbScrollRaf); _wbScrollRaf = 0; }
  }

  function startWbAutoScroll(viewId, intervalSec, isPausedFn) {
    stopWbAutoScroll();
    const map = {
      "tab-rack": "rack-view",
      "tab-stats": "stats-view",
      "tab-audit": "audit-view",
      "tab-flows": "flows-view",
    };
    const cid = map[viewId];
    if (!cid) return;
    const el = document.getElementById(cid);
    if (!el) return;
    el.scrollTop = 0;
    let userInterrupted = false;
    const onUserScroll = () => { userInterrupted = true; };
    el.addEventListener("wheel", onUserScroll, { passive: true, once: true });
    el.addEventListener("touchstart", onUserScroll, { passive: true, once: true });

    _wbScrollDelay = setTimeout(() => {
      const maxScroll = Math.max(0, el.scrollHeight - el.clientHeight);
      if (maxScroll < 30 || userInterrupted) return;
      const holdTopMs = 2200;
      const holdBotMs = 2200;
      const scrollMs = Math.max(3500, (intervalSec * 1000) - holdTopMs - holdBotMs);
      let elapsed = 0;
      let lastTs = performance.now();
      const tick = (now) => {
        if (userInterrupted || !document.body.classList.contains("ln-wallboard-active")) {
          _wbScrollRaf = 0;
          return;
        }
        const dt = Math.min(100, now - lastTs);
        lastTs = now;
        if (!isPausedFn()) {
          elapsed += dt;
          if (elapsed > holdTopMs) {
            const p = Math.min(1, (elapsed - holdTopMs) / scrollMs);
            // Smooth ease-in-out
            const eased = p < 0.5 ? 2 * p * p : 1 - Math.pow(-2 * p + 2, 2) / 2;
            el.scrollTop = Math.round(eased * maxScroll);
          }
        }
        if (elapsed < holdTopMs + scrollMs + 200) {
          _wbScrollRaf = requestAnimationFrame(tick);
        } else {
          _wbScrollRaf = 0;
        }
      };
      _wbScrollRaf = requestAnimationFrame(tick);
    }, 900);
  }

  function loadWbCfg() {
    const def = { views: ["tab-map", "iso3d", "tab-stats", "tab-audit", "tab-rack"], intervalSec: 20, burnIn: true, site: "all", cycleSites: false };
    try {
      const saved = JSON.parse(localStorage.getItem(WB_CFG_KEY) || "null");
      if (saved && Array.isArray(saved.views) && saved.views.length) {
        const validIds = new Set(WB_ALL_VIEWS.map((v) => v.id));
        const filtered = saved.views.filter((v) => validIds.has(v));
        return { ...def, ...saved, views: filtered.length ? filtered : def.views, intervalSec: Math.max(5, Math.min(300, Number(saved.intervalSec) || 20)) };
      }
    } catch (_) {}
    return def;
  }

  function saveWbCfg(cfg) {
    try { localStorage.setItem(WB_CFG_KEY, JSON.stringify(cfg)); } catch (_) {}
  }

  function getWbSites() {
    const nodes = window.LanMapApp?.getData?.()?.nodes || [];
    return Array.from(new Set(nodes.map((n) => String(n.site || "").trim()).filter(Boolean))).sort();
  }

  function applyWbSite(siteVal) {
    const s = siteVal || "all";
    const fs = document.getElementById("filter-site");
    if (fs && fs.value !== s && [...fs.options].some((o) => o.value === s)) {
      fs.value = s;
      fs.dispatchEvent(new Event("change"));
    }
    const wbs = document.getElementById("wb-site-select");
    if (wbs && wbs.value !== s && [...wbs.options].some((o) => o.value === s)) wbs.value = s;
  }

  function markUnconfiguredWallboardCards() {
    const isWb = document.body.classList.contains("wallboard-mode") || document.body.classList.contains("ln-wallboard-active");
    ["audit-grid", "stats-grid"].forEach((gid) => {
      const grid = document.getElementById(gid);
      if (!grid) return;
      grid.querySelectorAll(":scope > .stats-chart-card").forEach((card) => {
        if (!isWb) { card.classList.remove("wb-unconfigured-card"); return; }
        const badges = Array.from(card.querySelectorAll(".badge")).map((b) => (b.textContent || "").toLowerCase());
        const notCfgBadge = badges.some((txt) => /not configured|ei määritetty|disabled|pois käytöstä|0\/0|0 rules|0 entries/.test(txt));
        const hasData = card.querySelectorAll("tbody tr, .event-row, .v24-power-stat, .stat-big, svg, canvas, .aimesh-jump").length > 0;
        const hasInputs = card.querySelectorAll("input, select, textarea").length > 0;
        const emptyHint = !hasData && /(no .* recorded|not configured|configure .* in settings|click .* to|arm decoy|no .* yet|ei .* vielä|waiting for)/i.test(card.textContent || "");
        const hide = notCfgBadge || emptyHint || (hasInputs && !hasData);
        card.classList.toggle("wb-unconfigured-card", hide);
      });
    });
  }

  function activateWbView(viewId, siteVal) {
    if (siteVal) applyWbSite(siteVal);
    if (viewId !== "auto-mon") window.LanMapV55?.closeAutoMonitorSlide?.();
    if (viewId === "auto-mon") {
      window.LanMapV50?.closeIsometricSlide?.();
      window.LanMapV55?.openAutoMonitorSlide?.();
      return;
    }
    if (viewId === "iso3d") {
      window.LanMapV50?.openIsometricSlide?.({ site: siteVal || "all" });
      return;
    }
    window.LanMapV50?.closeIsometricSlide?.();
    document.getElementById(viewId)?.click();
    if (viewId === "tab-audit" || viewId === "tab-stats") setTimeout(markUnconfiguredWallboardCards, 350);
  }

  function toggleWallboardMode(forceStart = false) {
    const isActive = Boolean(_wbTimer || document.getElementById("v42-wb-hud"));
    if (isActive && !forceStart) {
      if (_wbTimer) clearInterval(_wbTimer);
      if (_wbClockTimer) clearInterval(_wbClockTimer);
      if (_wbBurnTimer) clearInterval(_wbBurnTimer);
      _wbTimer = _wbClockTimer = _wbBurnTimer = null;
      stopWbAutoScroll();
      if (_wbEscHandler) { document.removeEventListener("keydown", _wbEscHandler); _wbEscHandler = null; }
      window.LanMapV50?.closeIsometricSlide?.();
      window.LanMapV55?.closeAutoMonitorSlide?.();
      document.getElementById("v42-wb-hud")?.remove();
      document.getElementById("v42-wb-prefs")?.remove();
      document.body.classList.remove("ln-wallboard-active");
      try { if (document.fullscreenElement) document.exitFullscreen(); } catch (_) {}
      return;
    }
    if (isActive) return;

    if (!document.getElementById("v42-wb-kiosk-css")) {
      const st = document.createElement("style");
      st.id = "v42-wb-kiosk-css";
      st.textContent = "body.ln-wallboard-active #wallboard-bar{display:none!important}";
      document.head.appendChild(st);
    }

    const cfg = loadWbCfg();
    const qs = new URLSearchParams(window.location.search);
    if (qs.get("interval")) cfg.intervalSec = Math.max(5, Math.min(300, Number(qs.get("interval")) || cfg.intervalSec));
    if (qs.get("site")) cfg.site = qs.get("site");
    if (qs.get("views")) {
      const qv = qs.get("views").split(",").map((s) => s.trim()).filter((v) => WB_ALL_VIEWS.some((x) => x.id === v));
      if (qv.length) cfg.views = qv;
    }

    try { document.documentElement.requestFullscreen?.(); } catch (_) {}
    document.body.classList.add("ln-wallboard-active");

    let idx = 0;
    let siteIdx = 0;
    let paused = false;
    let countdown = cfg.intervalSec;
    const allSites = getWbSites();

    const hud = document.createElement("div");
    hud.id = "v42-wb-hud";
    hud.style.cssText = [
      "position:fixed;bottom:14px;left:50%;transform:translateX(-50%);z-index:9995;",
      "background:var(--panel,#0f172a);border:1px solid var(--accent,#38bdf8);color:var(--text,#e2e8f0);",
      "padding:7px 14px;border-radius:999px;font-size:12px;display:flex;gap:10px;align-items:center;",
      "flex-wrap:wrap;max-width:94vw;box-shadow:0 12px 32px rgba(0,0,0,.45);transition:transform .6s ease",
    ].join("");
    const siteSelectHtml = allSites.length > 0
      ? `<select id="v42-wb-site" class="btn xs" style="max-width:130px;padding:3px 8px;background:var(--surface,#1e293b);color:var(--text,#e2e8f0);border:1px solid var(--border,#334155);border-radius:6px"><option value="all">${esc(t("v54WbSiteAll", "All Sites"))}</option>${allSites.map((s) => `<option value="${esc(s)}" ${cfg.site === s ? "selected" : ""}>${esc(s)}</option>`).join("")}</select>`
      : "";
    hud.innerHTML = `
      <span style="font-weight:700;color:var(--accent,#38bdf8);display:inline-flex;align-items:center">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("monitor", 15) : ""}${esc(t("v54WbTitle", "NOC Wallboard"))}</span>
      ${siteSelectHtml}
      <span id="v42-wb-view" class="badge" style="font-weight:600"></span>
      <span id="v42-wb-health" style="font-size:11.5px;color:var(--muted)"></span>
      <span id="v42-wb-clock" style="font-family:ui-monospace,Consolas,monospace;font-weight:700;font-size:12px"></span>
      <span style="display:inline-flex;gap:4px;align-items:center">
        <button type="button" class="btn xs" id="v42-wb-prev" title="${esc(t("v54WbPrev", "Previous View"))}">◀</button>
        <button type="button" class="btn xs" id="v42-wb-pause" title="${esc(t("v54WbPause", "Pause / Resume"))}">⏸</button>
        <button type="button" class="btn xs" id="v42-wb-next" title="${esc(t("v54WbNext", "Next View"))}">▶</button>
        <button type="button" class="btn xs" id="v42-wb-cfg" title="${esc(t("v54WbSettings", "Wallboard Presets"))}">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("settings", 14, true) : "⚙"}</button>
        <button type="button" class="btn xs" id="v42-wb-link" title="${esc(t("v54WbCopyLink", "Copy Kiosk URL"))}">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("link", 14, true) : "🔗"}</button>
        <button type="button" class="btn xs" id="v42-wb-help" title="${esc(t("v90HelpWbBtn", "Help"))}" style="font-weight:800;color:var(--accent,#38bdf8)">?</button>
        <button type="button" class="btn xs danger" id="v42-wb-stop">✕ ${esc(t("v54WbExit", "Exit"))}</button>
      </span>
    `;
    document.body.appendChild(hud);
    hud.querySelector("#v42-wb-help")?.addEventListener("click", () => window.LanMapOpenContextHelp?.());

    const updateHudStatus = () => {
      const curId = cfg.views[idx % cfg.views.length] || "tab-map";
      const meta = WB_ALL_VIEWS.find((v) => v.id === curId);
      const vEl = hud.querySelector("#v42-wb-view");
      if (vEl) vEl.textContent = `${meta ? t(meta.labelKey, meta.fb) : curId} · ${paused ? "⏸" : `${countdown}s`}`;
      const cEl = hud.querySelector("#v42-wb-clock");
      if (cEl) cEl.textContent = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
      const hEl = hud.querySelector("#v42-wb-health");
      if (hEl) {
        const allNodes = window.LanMapApp?.getData?.()?.nodes || [];
        const nodes = cfg.site && cfg.site !== "all" ? allNodes.filter((n) => String(n.site || "").trim() === cfg.site) : allNodes;
        const up = nodes.filter((n) => n.online === true).length;
        const critDown = nodes.filter((n) => n.critical && n.online === false).length;
        hEl.innerHTML = critDown > 0
          ? `<span style="color:#ef4444;font-weight:700">⚠ ${critDown} ${esc(t("v54WbCritDown", "critical offline"))}</span> · ${up}/${nodes.length}`
          : `<span style="color:#22c55e">●</span> ${up}/${nodes.length} ${esc(t("onlineWord", "online"))}`;
      }
    };

    const stepView = (delta) => {
      const nextIdx = (idx + delta + cfg.views.length) % cfg.views.length;
      if (cfg.cycleSites && allSites.length > 1 && delta > 0 && nextIdx === 0) {
        siteIdx = (siteIdx + 1) % allSites.length;
        cfg.site = allSites[siteIdx];
        const sel = hud.querySelector("#v42-wb-site");
        if (sel) sel.value = cfg.site;
      }
      idx = nextIdx;
      countdown = cfg.intervalSec;
      activateWbView(cfg.views[idx], cfg.site);
      startWbAutoScroll(cfg.views[idx], cfg.intervalSec, () => paused);
      updateHudStatus();
    };

    hud.querySelector("#v42-wb-site")?.addEventListener("change", (ev) => {
      cfg.site = ev.target.value || "all";
      saveWbCfg(cfg);
      activateWbView(cfg.views[idx % cfg.views.length], cfg.site);
      updateHudStatus();
    });
    hud.querySelector("#v42-wb-prev")?.addEventListener("click", () => stepView(-1));
    hud.querySelector("#v42-wb-next")?.addEventListener("click", () => stepView(1));
    hud.querySelector("#v42-wb-pause")?.addEventListener("click", (ev) => {
      paused = !paused;
      ev.currentTarget.textContent = paused ? "▶" : "⏸";
      updateHudStatus();
    });
    hud.querySelector("#v42-wb-stop")?.addEventListener("click", () => toggleWallboardMode(false));
    hud.querySelector("#v42-wb-link")?.addEventListener("click", (ev) => {
      const siteQ = cfg.site && cfg.site !== "all" ? `&site=${encodeURIComponent(cfg.site)}` : "";
      const u = `${window.location.origin}${window.location.pathname}?wallboard=1&interval=${cfg.intervalSec}&views=${encodeURIComponent(cfg.views.join(","))}${siteQ}`;
      navigator.clipboard?.writeText(u).catch(() => {});
      const b = ev.currentTarget;
      const o = b.textContent;
      b.textContent = "✓";
      setTimeout(() => { b.textContent = o; }, 1400);
    });
    hud.querySelector("#v42-wb-cfg")?.addEventListener("click", () => {
      const existing = document.getElementById("v42-wb-prefs");
      if (existing) { existing.remove(); return; }
      const pop = document.createElement("div");
      pop.id = "v42-wb-prefs";
      pop.style.cssText = "position:fixed;bottom:62px;left:50%;transform:translateX(-50%);z-index:9996;background:var(--panel,#0f172a);border:1px solid var(--border,#334155);color:var(--text,#e2e8f0);padding:12px 14px;border-radius:12px;min-width:280px;box-shadow:0 16px 40px rgba(0,0,0,.55);font-size:12px";
      pop.innerHTML = `
        <div style="font-weight:700;margin-bottom:8px;display:flex;align-items:center;gap:6px;color:var(--text,#e2e8f0)">
          <span style="color:var(--accent,#38bdf8);display:inline-flex">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("settings", 15, true) : "⚙"}</span>
          <span>${esc(t("v54WbSettings", "Wallboard Presets"))}</span>
        </div>
        <div style="display:flex;flex-direction:column;gap:6px;margin-bottom:10px">
          ${WB_ALL_VIEWS.map((v) => `<label class="check-row" style="display:flex;align-items:center;gap:8px;cursor:pointer;color:var(--text,#e2e8f0)"><input type="checkbox" class="wb-v-chk" value="${v.id}" ${cfg.views.includes(v.id) ? "checked" : ""} style="accent-color:var(--accent,#38bdf8)"/><span>${esc(t(v.labelKey, v.fb))}</span></label>`).join("")}
        </div>
        ${allSites.length > 1 ? `<label class="check-row" style="display:flex;align-items:center;gap:8px;margin-bottom:10px;cursor:pointer;color:var(--text,#e2e8f0)"><input type="checkbox" id="wb-cycle-sites" ${cfg.cycleSites ? "checked" : ""} style="accent-color:var(--accent,#38bdf8)"/><span>${esc(t("v54WbCycleSites", "Auto-cycle Sites"))}</span></label>` : ""}
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:10px">
          <span style="color:var(--text,#e2e8f0)">${esc(t("v54WbInterval", "Rotate every (sec)"))}</span>
          <select id="wb-int-sel" style="width:92px;padding:4px 8px;border-radius:6px;background:var(--surface,#1e293b);color:var(--text,#e2e8f0);border:1px solid var(--border,#334155);font-size:12px">
            ${[10, 15, 20, 30, 45, 60].map((s) => `<option value="${s}" ${cfg.intervalSec === s ? "selected" : ""}>${s}s</option>`).join("")}
          </select>
        </div>
        <div style="display:flex;justify-content:flex-end;gap:6px">
          <button type="button" class="btn xs primary" id="wb-prefs-save">${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
      `;
      document.body.appendChild(pop);
      pop.querySelector("#wb-prefs-save")?.addEventListener("click", () => {
        const chosen = Array.from(pop.querySelectorAll(".wb-v-chk:checked")).map((c) => c.value);
        if (chosen.length) cfg.views = chosen;
        cfg.intervalSec = Number(pop.querySelector("#wb-int-sel")?.value || 20);
        const csEl = pop.querySelector("#wb-cycle-sites");
        if (csEl) cfg.cycleSites = Boolean(csEl.checked);
        countdown = cfg.intervalSec;
        idx = 0;
        saveWbCfg(cfg);
        pop.remove();
        activateWbView(cfg.views[0], cfg.site);
        updateHudStatus();
      });
    });

    _wbEscHandler = (e) => { if (e.key === "Escape") toggleWallboardMode(false); };
    document.addEventListener("keydown", _wbEscHandler);

    activateWbView(cfg.views[0], cfg.site);
    startWbAutoScroll(cfg.views[0], cfg.intervalSec, () => paused);
    updateHudStatus();
    _wbClockTimer = setInterval(() => {
      if (!paused) {
        countdown -= 1;
        if (countdown <= 0) stepView(1);
      }
      updateHudStatus();
    }, 1000);
    _wbTimer = _wbClockTimer;

    // Subtle OLED burn-in pixel shift every 60s
    let shiftIdx = 0;
    const shifts = [[0, 0], [2, -1], [-2, 1], [1, 2], [-1, -2]];
    _wbBurnTimer = setInterval(() => {
      shiftIdx = (shiftIdx + 1) % shifts.length;
      const [dx, dy] = shifts[shiftIdx];
      hud.style.transform = `translate(calc(-50% + ${dx}px), ${dy}px)`;
    }, 60000);
  }

  function mountKioskSettingsPanel() {
    const card = document.getElementById("settings-wan-wallboard-card");
    if (!card) return;
    let box = document.getElementById("v42-kiosk-settings-box");
    if (!box) {
      box = document.createElement("div");
      box.id = "v42-kiosk-settings-box";
      box.style.cssText = "margin-top:12px;padding-top:12px;border-top:1px solid var(--border,#334155)";
      const saveRow = card.querySelector("#btn-save-integrations")?.parentElement;
      if (saveRow) card.insertBefore(box, saveRow);
      else card.appendChild(box);
    }
    const cfg = loadWbCfg();
    const sites = getWbSites();
    box.innerHTML = `
      <div style="font-weight:700;font-size:13px;margin-bottom:6px;display:flex;align-items:center;gap:6px">
        ${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("monitor", 15) : ""}
        <span>${esc(t("v54WbSettings", "Wallboard Presets"))} (Kiosk TV)</span>
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:10px 16px;margin-bottom:10px">
        ${WB_ALL_VIEWS.map((v) => `<label class="check-row" style="font-size:12.5px"><input type="checkbox" class="v42-set-wb-chk" value="${v.id}" ${cfg.views.includes(v.id) ? "checked" : ""}/> ${esc(t(v.labelKey, v.fb))}</label>`).join("")}
      </div>
      <div class="row-2" style="margin-bottom:8px">
        <div class="field">
          <label>${esc(t("v54WbInterval", "Rotate every (sec)"))}</label>
          <select id="v42-set-wb-int">
            ${[10, 15, 20, 30, 45, 60].map((s) => `<option value="${s}" ${cfg.intervalSec === s ? "selected" : ""}>${s}s</option>`).join("")}
          </select>
        </div>
        <div class="field">
          <label>${esc(t("v50IsoSiteTip", "Filter by Site"))}</label>
          <select id="v42-set-wb-site">
            <option value="all">${esc(t("v54WbSiteAll", "All Sites"))}</option>
            ${sites.map((s) => `<option value="${esc(s)}" ${cfg.site === s ? "selected" : ""}>${esc(s)}</option>`).join("")}
          </select>
        </div>
      </div>
      ${sites.length > 1 ? `<label class="check-row" style="margin-bottom:10px;font-size:12.5px"><input type="checkbox" id="v42-set-wb-cycle-sites" ${cfg.cycleSites ? "checked" : ""}/> ${esc(t("v54WbCycleSites", "Auto-cycle Sites"))}</label>` : ""}
      <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center">
        <button type="button" class="btn xs primary" id="v42-set-wb-launch">📺 ${esc(t("v54WbTitle", "NOC Wallboard"))}</button>
        <button type="button" class="btn xs" id="v42-set-wb-copy">🔗 ${esc(t("v54WbCopyLink", "Copy Kiosk URL"))}</button>
      </div>
    `;
    const persist = () => {
      const c = loadWbCfg();
      const chosen = Array.from(box.querySelectorAll(".v42-set-wb-chk:checked")).map((el) => el.value);
      if (chosen.length) c.views = chosen;
      c.intervalSec = Number(box.querySelector("#v42-set-wb-int")?.value || 20);
      c.site = box.querySelector("#v42-set-wb-site")?.value || "all";
      const cs = box.querySelector("#v42-set-wb-cycle-sites");
      if (cs) c.cycleSites = Boolean(cs.checked);
      saveWbCfg(c);
    };
    box.querySelectorAll("input, select").forEach((el) => el.addEventListener("change", persist));
    box.querySelector("#v42-set-wb-launch")?.addEventListener("click", () => { persist(); toggleWallboardMode(true); });
    box.querySelector("#v42-set-wb-copy")?.addEventListener("click", (ev) => {
      persist();
      const c = loadWbCfg();
      const siteQ = c.site && c.site !== "all" ? `&site=${encodeURIComponent(c.site)}` : "";
      const u = `${window.location.origin}${window.location.pathname}?wallboard=1&interval=${c.intervalSec}&views=${encodeURIComponent(c.views.join(","))}${siteQ}`;
      navigator.clipboard?.writeText(u).catch(() => {});
      const b = ev.currentTarget;
      const o = b.textContent;
      b.textContent = "✓";
      setTimeout(() => { b.textContent = o; }, 1400);
    });
  }

  // Auto-launch Wallboard Kiosk if ?wallboard=1 is in URL
  if (new URLSearchParams(window.location.search).get("wallboard") === "1") {
    setTimeout(() => toggleWallboardMode(true), 1200);
  }

  function mountMapToolsMenu() {
    const existing = document.getElementById("v42-tools-btn");
    if (existing) {
      existing.textContent = "🧭 " + t("v74MapToolsBtn", "Map tools");
      existing.title = t("v74MapToolsTip", "Map tools: time travel, path tracer, discovered devices, risers, chaos simulator, AI copilot");
      return;
    }
    const anchor = document.getElementById("btn-auth-lock") || document.getElementById("btn-help-menu") || document.querySelector(".topbar-actions");
    if (!anchor) return;
    const btn = document.createElement("button");
    btn.id = "v42-tools-btn";
    btn.type = "button";
    btn.className = "btn";
    btn.textContent = "🧭 " + t("v74MapToolsBtn", "Map tools");
    btn.title = t("v74MapToolsTip", "Map tools: time travel, path tracer, discovered devices, risers, chaos simulator, AI copilot");
    btn.addEventListener("click", () => {
      const m = openModal("v42-tools-modal", `🧭 ${esc(t("v42ToolsTitle", "NOC Visibility & Diagnostics Tools"))}`, `
        <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:10px">
          <button type="button" class="btn" id="v42-m-tt" style="justify-content:flex-start;padding:10px">🕰️ ${esc(t("v42TimeTravel", "Topology Time-Travel"))}</button>
          <button type="button" class="btn" id="v42-m-pt" style="justify-content:flex-start;padding:10px">📡 ${esc(t("v42PathTracer", "Visual Path & Hop Tracer"))}</button>
          <button type="button" class="btn" id="v42-m-inb" style="justify-content:flex-start;padding:10px;display:inline-flex;align-items:center;gap:6px">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("inbox", 14, true) : ""}${esc(t("v42InboxTitle", "Discovered Devices Inbox"))}</button>
          <button type="button" class="btn" id="v43-m-risers" style="justify-content:flex-start;padding:10px">🏢 ${esc(t("v43RisersTitle", "Multi-Floor & Multi-Building Riser Links"))}</button>
          <button type="button" class="btn" id="v43-m-mobile" style="justify-content:flex-start;padding:10px">📱 ${esc(t("v43OpenMobile", "Open Mobile View"))}</button>
          <button type="button" class="btn" id="v44-m-chaos" style="justify-content:flex-start;padding:10px">✂️ ${esc(t("v44ChaosTitle", "Chaos / Failover Simulator (Click to Cut Cable)"))}</button>
          <a href="/api/v44/compliance-pack" download class="btn" style="justify-content:flex-start;padding:10px;text-decoration:none">📦 ${esc(t("v44CompPackBtn", "Compliance & MSP Audit Pack (ZIP)"))}</a>
          <button type="button" class="btn" id="v45-m-ai" style="justify-content:flex-start;padding:10px">🤖 ${esc(t("v45AiModalTitle", "Local AI / Ollama Z9 Copilot"))}</button>
        </div>
      `);
      const close = () => m.classList.remove("open");
      m.querySelector("#v42-m-tt")?.addEventListener("click", () => { close(); openTimeTravelModal(); });
      m.querySelector("#v42-m-pt")?.addEventListener("click", () => { close(); openPathTracerModal(); });
      m.querySelector("#v42-m-inb")?.addEventListener("click", () => { close(); openDiscoveryInboxModal(); });
      m.querySelector("#v43-m-risers")?.addEventListener("click", () => { close(); window.LanMapV43?.openRisersModal?.(); });
      m.querySelector("#v43-m-mobile")?.addEventListener("click", () => { close(); window.LanMapV43?.openMobileQuickActions?.(); });
      m.querySelector("#v44-m-chaos")?.addEventListener("click", () => { close(); window.LanMapV44?.openChaosModal?.(); });
      m.querySelector("#v45-m-ai")?.addEventListener("click", () => { close(); window.LanMapCopilot.open(); });
    });
    if (anchor.classList.contains("topbar-actions")) anchor.appendChild(btn);
    else anchor.parentElement.insertBefore(btn, anchor);
  }

  // ── 7. Clickable Module / Feature Dependency Chips & GUI Polish ──────────
  const MODULE_DEPS = {
    "settings-v39-diff-card": [{ key: "v42DepGitCfg", label: "Git Config Backup", cat: "backups", cardId: "settings-v36-git-backup-card" }],
    "settings-v40-selfheal-card": [{ key: "v42DepAnsible", label: "Ansible", cat: "automation", cardId: "settings-v30-ansible-card" }, { key: "v42DepPlugs", label: "Smart Plugs", cat: "smarthome" }],
    "settings-v37-quick-actions-card": [{ key: "v42DepSrvDckPve", label: "Servers / Docker / Proxmox", cat: "servers" }],
    "settings-v35-oidc-card": [{ key: "v42DepLogin2fa", label: "Private Login Gate & 2FA", cat: "security", cardId: "settings-v37-require-login-card" }],
    "settings-v37-totp-card": [{ key: "v42DepLoginGate", label: "Private Login Gate", cat: "security", cardId: "settings-v37-require-login-card" }],
    "settings-v40-maint-card": [{ key: "v42DepAlertSla", label: "Alert Routing & SLA", cat: "backups", cardId: "settings-v38-alerts-card" }],
    "settings-v39-lldp-card": [{ key: "v42DepSnmpSw", label: "SNMP & Switches", cat: "network" }],
    "settings-v38-agent-card": [{ key: "v42DepDiscNet", label: "Discovery & Networks", cat: "discovery" }],
    "v41-backup-audit-card": [{ key: "v42DepGitBkp", label: "Git Backup", cat: "backups", cardId: "settings-v36-git-backup-card" }, { key: "v42DepGdrive", label: "Google Drive", cat: "backups", cardId: "v52-cloud-backup-card" }, { key: "v42DepTruenas", label: "TrueNAS", cat: "servers", cardId: "settings-truenas-card" }],
    "v41-power-cost-card": [{ key: "v42DepRack", label: "Rack Designer", tab: "tab-rack" }, { key: "v42DepPlugs", label: "Smart Plugs", cat: "smarthome" }, { key: "v33CatAutomation", label: "Automation & Power", cat: "automation", cardId: "settings-v41-power-card" }],
    "v42-docker-card": [{ key: "v42DepDckSrv", label: "Docker / Servers", cat: "servers" }],
    "v40-advisor-card": [{ key: "v42DepSsl", label: "SSL Watchtower", tab: "tab-audit", scroll: "domains-certs" }, { key: "v42DepArp", label: "ARP Guard", scroll: "v42-arp-card" }],
    "v25-vpn-card": [{ key: "v26CatNetwork", label: "Hardware", cat: "network", cardId: "settings-v35-vpn-card" }],
    "v24-truenas-apps-card": [{ key: "v42DepTruenas", label: "TrueNAS", cat: "servers", cardId: "settings-truenas-card" }],
    "v29-zfs-card": [{ key: "v42DepTruenas", label: "TrueNAS", cat: "servers", cardId: "settings-truenas-card" }],
    "v24-containers-card": [{ key: "v42DepDckSrv", label: "Docker / Servers", cat: "servers" }],
    "v28-dnsblocker-card": [{ key: "v34CatDns", label: "DNS & Ad-Blocking", cat: "dns", cardId: "settings-dnsblocker-card" }],
    "v30-rmm-card": [{ key: "v33CatRmm", label: "MSP & RMM", cat: "rmm", cardId: "settings-v30-rmm-card" }],
    "v30-ansible-card": [{ key: "v42DepAnsible", label: "Ansible", cat: "automation", cardId: "settings-v30-ansible-card" }],
    "v25-sla-card": [{ key: "v42SpeedTitle", label: "WAN Speedtest", tab: "tab-stats", scroll: "v42-speed-card" }],
    "v24-expiry-card": [{ key: "v40AssetsTitle", label: "MSP Hardware Asset Register", cat: "rmm", cardId: "settings-v40-assets-card" }, { key: "v42DepSsl", label: "Domains & SSL", tab: "tab-audit", scroll: "domains-certs" }],
    "v25-vlan-card": [{ key: "v42DepSnmpSw", label: "SNMP & Switches", cat: "network" }],
    "v29-portdiff-card": [{ key: "v42DepDiscNet", label: "Discovery & Networks", cat: "discovery" }],
    "v42-arp-card": [{ key: "v42DepDiscNet", label: "Discovery & Networks", cat: "discovery" }],
    "v44-net-intel-card": [{ key: "v26CatNetwork", label: "Hardware", cat: "network" }, { key: "v26CatSecurity", label: "Security & API", cat: "security" }],
    "v44-config-drift-card": [{ key: "v42DepSnmpSw", label: "SNMP & Switches", cat: "network" }, { key: "v42DepAlertSla", label: "Alert Routing & SLA", cat: "backups" }],
    "v45-proxy-card": [{ key: "v42DepDckSrv", label: "Docker / Servers", cat: "servers" }],
    "v45-watchdog-card": [{ key: "v42DepFlowsTab", label: "Flows Tab", tab: "tab-flows" }, { key: "v42DepAlertSla", label: "Alert Routing & SLA", cat: "backups" }],
    "v45-shutdown-card": [{ key: "v42DepPlugs", label: "Smart Plugs & UPS", cat: "smarthome" }],
    "v46-cve-card": [{ key: "v42DepDiscNet", label: "Discovery & Networks", cat: "discovery" }, { key: "v26CatSecurity", label: "Security & API", cat: "security" }],
    "v46-canary-card": [{ key: "v26CatSecurity", label: "Security & API", cat: "security" }],
    "v48-tickets-card": [{ key: "v33CatRmm", label: "MSP & RMM", cat: "rmm" }],
    "v49-postmortem-card": [{ key: "v42DepFlowsTab", label: "Flows Tab", tab: "tab-flows" }],
    "v50-prusa-card": [{ key: "v26CatServers", label: "Servers & Printers", cat: "servers" }],
    "v50-cloud-card": [{ key: "v26CatCloud", label: "Cloud & AWS/Azure/GCP", cat: "cloud" }],
    "v51-ai-card": [{ key: "v45CatAi", label: "Local AI & Copilot", cat: "ai" }],
    "v52-isp-sla-card": [{ key: "v26CatNetwork", label: "Hardware", cat: "network" }],
    "v54-netbrain-card": [{ key: "v45CatAi", label: "Local AI & Copilot", cat: "ai" }, { key: "v42DepDiscNet", label: "Discovery & Networks", cat: "discovery" }],
    "v55-multiwan-card": [{ key: "v26CatNetwork", label: "Hardware", cat: "network" }],
    "v59-dnsbl-audit-card": [{ key: "v26CatSecurity", label: "Security & API", cat: "security" }, { key: "v26CatNetwork", label: "Hardware", cat: "network" }],
    "v59-net-intel-audit-card": [{ key: "v42DepSnmpSw", label: "SNMP & Switches", cat: "network" }, { key: "v42DepFlowsTab", label: "Flows Tab", tab: "tab-flows" }],
    "v46-smart-card": [{ key: "v26CatServers", label: "Servers & NAS", cat: "servers" }],
    "v46-cam-card": [{ key: "v26CatServers", label: "Servers & Cameras", cat: "servers" }],
    "v46-ipv6-card": [{ key: "v42DepDiscNet", label: "Discovery & Networks", cat: "discovery" }],
    "v46-fed-card": [{ key: "v26CatSecurity", label: "Multi-Site Federation", cat: "security" }],
    "v47-poe-card": [{ key: "v42DepSnmpSw", label: "SNMP & Switches", cat: "network" }],
    "v47-ping-card": [{ key: "v26CatNetwork", label: "Hardware", cat: "network" }],
    "v47-itil-card": [{ key: "v33CatRmm", label: "MSP & RMM", cat: "rmm" }],
    "v47-blame-card": [{ key: "v42DepSnmpSw", label: "SNMP & Switches", cat: "network" }],
    "v48-presence-card": [{ key: "v42DepDiscNet", label: "Discovery & Networks", cat: "discovery" }],
    "v48-spot-card": [{ key: "v33CatAutomation", label: "Automation & Power", cat: "automation" }],
    "v48-ssl-card": [{ key: "v26CatSecurity", label: "Security & API", cat: "security" }],
    "v48-wifi-card": [{ key: "v26CatSwitches", label: "Hardware", cat: "network" }],
    "v52-netflow-card": [{ key: "v26CatNetwork", label: "Hardware", cat: "network" }],
    "v52-env-card": [{ key: "v26CatServers", label: "Servers & iLO", cat: "servers" }],
    "v52-power-bus-card": [{ key: "v33CatAutomation", label: "Automation & Power", cat: "automation" }],
    "v63-golden-card": [{ key: "v33CatRmm", label: "MSP & RMM", cat: "rmm" }],
    "v63-finops-card": [{ key: "v26CatServers", label: "Servers & NAS", cat: "servers" }, { key: "v33CatRmm", label: "MSP & RMM", cat: "rmm" }],
    "v63-corr-card": [{ key: "v42DepAlertSla", label: "Alert Routing & SLA", cat: "backups" }],
    "v63-honeypot-card": [{ key: "v46CanaryTitle", label: "Canary", scroll: "v46-canary-card" }],
    "v60-storm-card": [{ key: "v42DepSnmpSw", label: "SNMP & Switches", cat: "network" }],
  };

  function isDepActive(d) {
    if (d.tab) return true; // built-in tab (Flows, Rack, Stats) is always available
    if (d.cardId) {
      const target = document.getElementById(d.cardId);
      if (target && target.querySelector(".badge.ok")) return true;
      return false;
    }
    if (d.scroll) {
      const target = document.getElementById(d.scroll) || document.querySelector(`[data-stats-id="${d.scroll}"]`);
      return Boolean(target);
    }
    if (d.cat) {
      const cards = document.querySelectorAll(`#settings-view .settings-card[data-v26-cat="${d.cat}"], #settings-view .settings-card[data-settings-cat="${d.cat}"]`);
      for (const c of cards) {
        if (c.querySelector(".badge.ok")) return true;
      }
    }
    return false;
  }

  function mountDependencyChips(force = false) {
    for (const [cardId, deps] of Object.entries(MODULE_DEPS)) {
      const card = document.getElementById(cardId);
      if (!card) continue;
      const existing = card.querySelector(".v42-dep-bar");
      if (existing) {
        if (!force) continue;
        existing.remove();
      }
      const head = card.querySelector(".settings-card-head, .v24-head");
      if (!head) continue;
      const bar = document.createElement("div");
      bar.className = "v42-dep-bar";
      bar.style.cssText = "display:flex;align-items:center;gap:5px;flex-wrap:wrap;margin:-2px 0 8px;font-size:10.5px;color:var(--muted)";
      const linkIco = window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("link", 12, false) : "";
      const cleanLbl = (raw) => String(raw || "").replace(/^\s*(?:[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}\u{2300}-\u{23FF}\u{2139}][\uFE0F\u200D]?)+\s*/u, "");
      bar.innerHTML = `<span style="display:inline-flex;align-items:center">${linkIco}${esc(t("v42DepsLbl", "Links"))}:</span>` + deps.map((d, i) => {
        const active = isDepActive(d);
        const st = active
          ? "cursor:pointer;font-size:10px;padding:1px 7px;border-radius:999px;background:rgba(34,197,94,.12);border:1px solid rgba(34,197,94,.5);color:#22c55e;font-weight:600;display:inline-flex;align-items:center;gap:3px"
          : "cursor:pointer;font-size:10px;padding:1px 7px;border-radius:999px;background:transparent;border:1px dashed var(--border);color:var(--muted);font-weight:500;display:inline-flex;align-items:center;gap:3px";
        return `<button type="button" class="v42-dep-link" data-idx="${i}" style="${st}">${active ? "●" : "○"} ${esc(cleanLbl(t(d.key, d.label)))} ↗</button>`;
      }).join("");
      bar.querySelectorAll(".v42-dep-link").forEach((btn) => {
        btn.addEventListener("click", () => {
          const d = deps[Number(btn.dataset.idx)];
          const scrollEl = (s) => document.getElementById(s) || document.querySelector(`[data-stats-id="${s}"]`);
          if (d.tab && d.scroll) { document.getElementById(d.tab)?.click(); setTimeout(() => scrollEl(d.scroll)?.scrollIntoView({ behavior: "smooth", block: "center" }), 140); }
          else if (d.tab) document.getElementById(d.tab)?.click();
          else if (d.cat) { document.getElementById("tab-settings")?.click(); setTimeout(() => window._openSettingsCategory?.(d.cat), 60); }
          else if (d.scroll) scrollEl(d.scroll)?.scrollIntoView({ behavior: "smooth", block: "center" });
          else if (d.scroll) (document.getElementById(d.scroll) || document.querySelector(`[data-stats-id="${d.scroll}"]`))?.scrollIntoView({ behavior: "smooth", block: "center" });
        });
      });
      head.insertAdjacentElement("afterend", bar);
    }
  }

  function refreshAll() {
    mountMapToolsMenu();
    renderSslCard();
    renderArpGuardCard();
    renderSpeedCard();
    renderDockerMapCard();
    renderRunbooksCard();
    setTimeout(() => mountDependencyChips(true), 450);
  }

  window.LanMapV42 = {
    refreshLanguage: refreshAll,
    openTimeTravelModal,
    renderTimeTravel,
    openPathTracerModal,
    openDiscoveryInboxModal,
    toggleWifiHeatmap,
    toggleWallboardMode,
    mountDependencyChips,
  };

  function boot() {
    setTimeout(mountMapToolsMenu, 350);
    refreshAll();
    setTimeout(mountDependencyChips, 900);
    setTimeout(mountKioskSettingsPanel, 600);
    document.getElementById("tab-stats")?.addEventListener("click", () => { refreshAll(); setTimeout(markUnconfiguredWallboardCards, 350); });
    document.getElementById("tab-audit")?.addEventListener("click", () => setTimeout(() => { mountDependencyChips(true); markUnconfiguredWallboardCards(); }, 250));
    new MutationObserver(() => markUnconfiguredWallboardCards()).observe(document.body, { attributes: true, attributeFilter: ["class"] });
    document.getElementById("tab-flows")?.addEventListener("click", () => setTimeout(() => mountDependencyChips(true), 250));
    document.getElementById("tab-settings")?.addEventListener("click", () => setTimeout(() => { mountDependencyChips(true); mountKioskSettingsPanel(); }, 250));
    ["stats-grid", "audit-grid"].forEach((gid) => {
      const g = document.getElementById(gid);
      if (g) new MutationObserver(() => mountDependencyChips(false)).observe(g, { childList: true });
    });
    document.addEventListener("keydown", (e) => { if (e.key === "Escape" && _wbTimer) toggleWallboardMode(); });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();;

/* ═══ formerly lannoc-v44.js ═══ */
/* Z9 Control Center v4.4 — Phase 3 Completion UI:
 * 1. Chaos / Failover Simulator ("Click to Cut Cable" — NOC Tools modal)
 * 2. One-Click Compliance & MSP Audit Pack (ISO 27001 / NIS2 ZIP — Report Center & NOC Tools)
 * 3. Public IPv4/IPv6 ASN, Reverse DNS & DNSBL Monitor (Stats tab)
 * 4. Config drift alerts (Audit tab, Maintenance Window aware)
 */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const trMsg = (s) => (window.LanMapI18n?.translateMsg?.(String(s || "")) || String(s || ""));
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function adminHeaders() {
    const h = { "Content-Type": "application/json" };
    try {
      if (window.LanMapAuth && typeof window.LanMapAuth.getHeaders === "function") {
        Object.assign(h, window.LanMapAuth.getHeaders());
      }
      const tok =
        sessionStorage.getItem("lanmap_auth_token_v1") ||
        localStorage.getItem("lanmap_admin_token_v1") ||
        sessionStorage.getItem("lanmap_admin_token") ||
        localStorage.getItem("lanmap_admin_token") ||
        "";
      if (tok) {
        h["X-LanMap-Token"] = tok;
        h["X-Admin-Token"] = tok;
      }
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

  function openModal(id, title, bodyHtml) {
    let m = document.getElementById(id);
    if (!m) {
      m = document.createElement("div");
      m.id = id;
      m.className = "modal-backdrop";
      m.style.cssText = "position:fixed;inset:0;z-index:9992;background:rgba(2,6,23,.74);display:flex;align-items:center;justify-content:center;padding:16px";
      m.addEventListener("click", (e) => { if (e.target === m) m.remove(); });
      document.body.appendChild(m);
    }
    m.innerHTML = `
      <div class="modal-card" style="max-width:820px;width:100%;max-height:88vh;display:flex;flex-direction:column">
        <div class="modal-head">
          <h3>${title}</h3>
          <button type="button" class="btn xs" data-close="1">✕</button>
        </div>
        <div style="padding:14px 16px;overflow:auto">${bodyHtml}</div>
      </div>`;
    m.querySelector("[data-close]")?.addEventListener("click", () => m.remove());
    if (!m._escBound) {
      // Escape closes it like the other dialogs (the Chaos simulator ignored it).
      m._escBound = true;
      const onKey = (e) => {
        if (!document.body.contains(m)) { document.removeEventListener("keydown", onKey); return; }
        if (e.key === "Escape") { e.stopPropagation(); m.remove(); document.removeEventListener("keydown", onKey); }
      };
      document.addEventListener("keydown", onKey);
    }
    return m;
  }

  // ── 1. Chaos / Failover Simulator ("Click to Cut Cable") ─────────────────
  async function openChaosModal() {
    const topo = window.LanMapApp?.getData?.() || { nodes: [], links: [] };
    const infra = (topo.nodes || []).filter((n) => ["router", "firewall", "switch", "ap", "modem", "wan"].includes(String(n.category || "").toLowerCase()));
    const allNodes = infra.length ? infra : (topo.nodes || []).slice(0, 40);
    const cutNodes = new Set();

    const m = openModal("v44-chaos-modal", `✂️ ${esc(t("v44ChaosTitle", "Chaos / Failover Simulator (Click to Cut Cable)"))}`, `
      <div class="hint" style="margin-bottom:10px">${esc(t("v44ChaosSub", "Toggle switches, routers, or uplinks offline to simulate blast radius, verify redundant failover paths, and preview which Visual Flows will trigger."))}</div>
      <div id="v44-chaos-picks" style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:12px">
        ${allNodes.map((n) => `<button type="button" class="btn xs v44-chaos-node" data-nid="${esc(n.id)}">🔌 ${esc(n.label || n.id)}</button>`).join("")}
      </div>
      <div style="display:flex;gap:8px;margin-bottom:12px">
        <button type="button" class="btn xs primary" id="v44-chaos-run">⚡ ${esc(t("v44ChaosRun", "Simulate Failover"))}</button>
        <button type="button" class="btn xs" id="v44-chaos-clear">↺ ${esc(t("v44ChaosReset", "Reset Cuts"))}</button>
      </div>
      <div id="v44-chaos-out" class="hint">${esc(t("v44ChaosPickHint", "Select one or more devices above to unplug, then click Simulate Failover."))}</div>
    `);

    const runSim = async () => {
      const out = m.querySelector("#v44-chaos-out");
      if (!cutNodes.size) {
        if (out) out.innerHTML = `<div class="hint">${esc(t("v44ChaosPickHint", "Select one or more devices above to unplug, then click Simulate Failover."))}</div>`;
        return;
      }
      if (out) out.innerHTML = `<div class="hint">${esc(t("v24Loading", "Loading…"))}</div>`;
      try {
        const r = await fetchJson("/api/v44/chaos/simulate", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({ cutNodeIds: [...cutNodes] }),
        });
        const isoRows = (r.isolated || []).slice(0, 20).map((x) =>
          `<span class="badge" style="color:${x.critical ? "#f87171" : "#fbbf24"};border-color:${x.critical ? "#ef4444" : "#f59e0b"}">${x.critical ? "🔥 " : ""}${esc(x.label)}</span>`
        ).join(" ") || `<span class="hint" style="color:#22c55e">✓ ${esc(t("v44ChaosNoIso", "No downstream devices isolated!"))}</span>`;
        const survRows = (r.failoverSurvived || []).slice(0, 12).map((x) =>
          `<span class="badge ok">🛡️ ${esc(x.label)} (${x.remainingLinks})</span>`
        ).join(" ");
        const flRows = (r.triggeredFlows || []).map((f) =>
          `<span class="badge" style="color:#38bdf8;border-color:#38bdf8">⚡ ${esc(f.name)}</span>`
        ).join(" ") || `<span class="hint">${esc(t("v44ChaosNoFlow", "No matching Visual Flows armed for these targets."))}</span>`;
        out.innerHTML = `
          <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:8px;text-align:center;margin-bottom:12px">
            <div style="padding:8px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v44ChaosReach", "Reachable"))}</div><b style="color:#22c55e;font-size:17px">${r.reachableCount}</b></div>
            <div style="padding:8px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v44ChaosIso", "Isolated"))}</div><b style="color:#ef4444;font-size:17px">${r.isolatedCount}</b></div>
            <div style="padding:8px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v44ChaosCrit", "Critical Dark"))}</div><b style="color:#f59e0b;font-size:17px">${r.criticalIsolated}</b></div>
            <div style="padding:8px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v44ChaosSurv", "Failover OK"))}</div><b style="color:#38bdf8;font-size:17px">${(r.failoverSurvived || []).length}</b></div>
          </div>
          <div style="margin-bottom:8px"><b>🔴 ${esc(t("v44ChaosIsoLbl", "Isolated Downstream Devices"))}:</b><div style="display:flex;gap:5px;flex-wrap:wrap;margin-top:4px">${isoRows}</div></div>
          ${survRows ? `<div style="margin-bottom:8px"><b>🟢 ${esc(t("v44ChaosSurvLbl", "Survived via Redundant Path"))}:</b><div style="display:flex;gap:5px;flex-wrap:wrap;margin-top:4px">${survRows}</div></div>` : ""}
          <div><b>⚡ ${esc(t("v44ChaosFlowsLbl", "Visual Flows Triggered"))}:</b><div style="display:flex;gap:5px;flex-wrap:wrap;margin-top:4px">${flRows}</div></div>
        `;
      } catch (e) { if (out) out.textContent = `⚠ ${trMsg(e.message)}`; }
    };

    m.querySelectorAll(".v44-chaos-node").forEach((b) => {
      b.addEventListener("click", () => {
        const nid = b.dataset.nid;
        if (cutNodes.has(nid)) {
          cutNodes.delete(nid);
          b.style.borderColor = "";
          b.style.color = "";
        } else {
          cutNodes.add(nid);
          b.style.borderColor = "#ef4444";
          b.style.color = "#f87171";
        }
      });
    });
    m.querySelector("#v44-chaos-run")?.addEventListener("click", runSim);
    m.querySelector("#v44-chaos-clear")?.addEventListener("click", () => {
      cutNodes.clear();
      m.querySelectorAll(".v44-chaos-node").forEach((b) => { b.style.borderColor = ""; b.style.color = ""; });
      runSim();
    });
  }

  // ── 2. Public IPv4/IPv6 ASN, Reverse DNS & DNSBL Monitor (Stats) ─────────
  async function renderNetIntelCard() {
    const grid = document.getElementById("stats-grid");
    if (!grid) return;
    let card = document.getElementById("v44-net-intel-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v44-net-intel-card";
      card.className = "stats-chart-card";
      card.dataset.statsId = "v44-net-intel";
      grid.appendChild(card);
    }
    try {
      const d = await fetchJson("/api/v44/net-intel");
      const off = (name) => t("cliErrOff", "{name} is switched off in Settings.").replace("{name}", name);
      const blBadges = (d.dnsbl || []).map((b) =>
        b.checked === false
          ? `<span class="badge" title="${esc(t("dnsblUnchecked", "No answer from: {zones}").replace("{zones}", b.zone))}">? ${esc(b.name)}</span>`
          : `<span class="badge" style="color:${b.listed ? "#f87171" : "#22c55e"};border-color:${b.listed ? "#ef4444" : "#22c55e"}">${b.listed ? "⚠" : "✓"} ${esc(b.name)}</span>`
      ).join(" ") || `<span class="hint">${d.dnsblOff ? esc(off("DNSBL")) : "—"}</span>`;
      card.innerHTML = `
        <div class="settings-card-head" style="margin-bottom:6px">
          <h3>🌍 ${esc(t("v44NetIntelTitle", "Public IP, ASN & DNSBL Monitor"))}</h3>
          <button type="button" class="btn xs" id="v44-ni-ref">↻</button>
        </div>
        ${d.disabled ? `<p class="hint">${esc(off(t("extLkPublicIp", "Public IP, ASN & Geolocation")))}</p>` : ""}
        <div style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px;font-size:11.5px;margin-bottom:8px">
          <div><span class="hint">IPv4:</span> <code>${esc(d.ipv4 || "—")}</code></div>
          <div><span class="hint">IPv6:</span> <code>${esc(d.ipv6 || "—")}</code></div>
          <div><span class="hint">ASN / ISP:</span> <b>${esc([d.asn, d.org, d.country].filter(Boolean).join(" · ") || "—")}</b></div>
          <div><span class="hint">rDNS:</span> <code>${esc(d.rdns || "—")}</code></div>
        </div>
        <div style="display:flex;gap:5px;flex-wrap:wrap;align-items:center">
          <span class="hint" style="font-size:11px">DNSBL:</span> ${blBadges}
        </div>
      `;
      card.querySelector("#v44-ni-ref")?.addEventListener("click", renderNetIntelCard);
    } catch (_) {}
  }

  // ── 3. Config drift alerts Card (Audit Tab) ───────────────────────
  async function renderConfigDriftCard() {
    const grid = document.getElementById("audit-grid") || document.getElementById("stats-grid");
    if (!grid) return;
    let card = document.getElementById("v44-config-drift-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v44-config-drift-card";
      card.className = "stats-chart-card";
      card.style.cssText = "min-width:0;max-width:100%;overflow:hidden;box-sizing:border-box";
      grid.appendChild(card);
    }
    try {
      const d = await fetchJson("/api/v44/config-drift");
      const badgeCol = d.driftedCount > 0 ? "#ef4444" : "#22c55e";
      const parts = { config: t("driftPartConfig", "configuration"), firmware: t("v26FieldFirmware", "Firmware"), address: t("v75Ip", "IP address"), vlan: "VLAN", forwards: t("driftPartForwards", "port forwards") };
      const items = d.items || [];
      const rows = items.slice(0, 8).map((it) => {
        const stCol = it.status === "drifted" ? (it.suppressed ? "#f59e0b" : "#ef4444") : "#22c55e";
        const stTxt = it.status === "drifted"
          ? (it.suppressed ? t("v44DriftMuted", "Muted (Maint)") : t("v44DriftAlert", "Drifted"))
          : (it.status === "clean" ? t("v44DriftClean", "Clean") : t("v44DriftPending", "Pending"));
        const what = it.changed.map((k) => parts[k] || k).join(", ") || (it.hasConfig ? "" : t("driftNoConfig", "no saved configuration"));
        return `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;padding:4px 0;border-bottom:1px solid var(--border);font-size:11.5px;min-width:0">
          <span style="min-width:0;word-break:break-word"><b>${esc(it.label)}</b> <span class="hint">${esc(what)}</span></span>
          <span style="color:${stCol};font-weight:700;white-space:nowrap;flex-shrink:0">${esc(stTxt)}</span>
        </div>`;
      }).join("") || `<div class="hint">${esc(t("v44DriftEmpty", "No router, switch, or firewall nodes tracked yet."))}</div>`;
      const more = items.length > 8 ? `<div class="hint">${esc(window.LanMapCore.t("listMore", "+{n} more", { n: items.length - 8 }))}</div>` : "";
      const about = d.initialized
        ? t("driftHint", "Every 15 minutes Z9 compares the newest saved configuration, the firmware, the addresses, the VLAN and the port forwards with the state you approved. Configurations are saved with Config backup.")
        : t("driftNoBase", "Nothing is approved yet, so nothing is compared. Approve today's state to begin.");

      card.innerHTML = `
        <div class="settings-card-head" style="margin-bottom:6px;display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px;max-width:100%">
          <div style="display:flex;align-items:center;gap:8px;min-width:0;flex:1 1 180px">
            <h3 style="margin:0;white-space:normal;word-break:break-word;line-height:1.25">🧬 ${esc(t("v44DriftTitle", "Config drift alerts"))}</h3>
            <span class="badge" style="color:${badgeCol};border-color:${badgeCol};white-space:nowrap;flex-shrink:0">${d.driftedCount || 0} / ${d.trackedCount || 0}</span>
          </div>
          <div style="display:flex;gap:5px;flex-wrap:wrap;max-width:100%">
            <button type="button" class="btn xs" id="v44-drift-check">🔍 ${esc(t("v44DriftCheckBtn", "Check"))}</button>
            <button type="button" class="btn xs" id="v44-drift-approve">✓ ${esc(t("v44DriftApproveBtn", "Approve Baseline"))}</button>
          </div>
        </div>
        <p class="hint" style="margin:0 0 6px">${esc(about)}</p>
        ${rows}${more}
      `;
      card.querySelector("#v44-drift-check")?.addEventListener("click", async () => {
        try {
          await fetchJson("/api/v44/config-drift/check", { method: "POST", headers: adminHeaders() });
          window.LanMapUI?.toast?.(t("v44DriftCheckedMsg", "Config drift check complete"), "ok");
          renderConfigDriftCard();
        } catch (err) {
          window.LanMapUI?.toast?.(trMsg(err.message || "Drift check failed"), "err");
        }
      });
      card.querySelector("#v44-drift-approve")?.addEventListener("click", async () => {
        try {
          await fetchJson("/api/v44/config-drift/approve", { method: "POST", headers: adminHeaders() });
          window.LanMapUI?.toast?.(t("v44DriftApprovedMsg", "Baseline approved — all tracked devices marked Clean"), "ok");
          renderConfigDriftCard();
        } catch (err) {
          window.LanMapUI?.toast?.(trMsg(err.message || "Approve baseline failed"), "err");
        }
      });
    } catch (err) {
      card.innerHTML = `<h3>🧬 ${esc(t("v44DriftTitle", "Config drift alerts"))}</h3><div class="hint">⚠ ${esc(trMsg(err.message))}</div>`;
    }
  }

  function refreshAll() {
    renderNetIntelCard();
    renderConfigDriftCard();
  }

  window.LanMapV44 = {
    openChaosModal,
    refreshLanguage: refreshAll,
  };

  function boot() {
    setTimeout(refreshAll, 700);
    document.getElementById("tab-stats")?.addEventListener("click", () => setTimeout(renderNetIntelCard, 120));
    document.getElementById("tab-audit")?.addEventListener("click", () => setTimeout(renderConfigDriftCard, 120));
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();;

/* ═══ formerly lannoc-v46.js ═══ */
/* Z9 Control Center v4.6 — Phase 5 Detection, Fleet & Multi-Site Intelligence UI
 * 1. Canary / Honeypot Port Trap (Audit)
 * 2. Firmware & CVE Vulnerability Radar (Audit)
 * 3. Change-Request / Maintenance Ticket Log (Audit)
 * 4. Multi-Site Hub-and-Spoke Federation (Stats)
 * 5. RTSP / ONVIF Camera & NVR Live Wall (Stats)
 * 6. SMART Disk, NVMe Wear & RAID Health (Stats)
 * 7. Bandwidth Blame-O-Meter (Stats)
 * 8. Interactive IPv6 Prefix & SLAAC Visualizer (Stats)
 * 9. Latency & Game-Server / Cloud-Region Ping Matrix (Stats)
 * 10. Interactive PoE Budget & Switch Thermal Planner (Stats)
 */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const trMsg = (s) => (window.LanMapI18n?.translateMsg?.(String(s || "")) || String(s || ""));
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function adminHeaders() {
    const h = { "Content-Type": "application/json" };
    try {
      const tok = (sessionStorage.getItem("lanmap_auth_token_v1") || localStorage.getItem("lanmap_admin_token_v1")) || sessionStorage.getItem("lanmap_admin_token");
      if (tok) h["X-LanMap-Token"] = tok;
    } catch (_) {}
    return h;
  }

  async function fetchJson(url, opts) {
    const r = await fetch(url, opts);
    const txt = await r.text();
    let j = null;
    try { j = txt ? JSON.parse(txt) : {}; } catch { /* not JSON */ }
    if (!r.ok || j?.ok === false) {
      const err = new Error((j?.error_key && t(j.error_key, j.error)) || j?.error || j?.message || `HTTP ${r.status}`);
      err.key = j?.error_key;
      throw err;
    }
    return j || {};
  }

  const tf = (k, fb, vars) => Object.entries(vars).reduce((s, [n, v]) => s.replaceAll(`{${n}}`, String(v ?? "")), t(k, fb));

  function say(card, text) {
    let el = card.querySelector(".v46-say");
    if (!el) { el = document.createElement("div"); el.className = "hint v46-say"; el.style.marginTop = "5px"; card.appendChild(el); }
    el.textContent = text;
  }
  const fail = (card, e) => say(card, "❌ " + trMsg(e.message));

  // A card's data. Switched off: the card goes away (null). Any other failure is shown on the card, not as an empty list.
  async function load(card, url, empty) {
    try { return await fetchJson(url); }
    catch (e) {
      if (e.key === "moduleDisabled") { card.remove(); return null; }
      setTimeout(() => fail(card, e), 0);
      return empty;
    }
  }

  function ensureCard(gridId, cardId) {
    const grid = document.getElementById(gridId);
    if (!grid) return null;
    let card = document.getElementById(cardId);
    if (!card) {
      card = document.createElement("div");
      card.className = "stats-chart-card";
      card.id = cardId;
      grid.appendChild(card);
    }
    return card;
  }

  // ── 1. Canary / Honeypot Port Trap (Audit) ────────────────────────────────
  async function mountCanaryCard() {
    const card = ensureCard("audit-grid", "v46-canary-card");
    if (!card) return;
    let d = { enabled: false, running: false, ports: [2323, 4450, 6379], boundPorts: [], hits: [] };
    d = await load(card, "/api/v46/canary", d);
    if (!d) return;
    const hitsHtml = (d.hits || []).slice(0, 15).map((h) => `
      <div style="display:flex;justify-content:space-between;align-items:center;padding:5px 8px;border:1px solid rgba(239,68,68,.45);border-radius:7px;background:rgba(239,68,68,.10);font-size:11.5px">
        <span>🚨 <b>${esc(h.nodeLabel || h.sourceIp)}</b> (${esc(h.sourceIp)}) → :<b>${esc(h.port)}</b></span>
        <span class="hint">${esc((window.LanMapI18n?.formatTs?.(h.ts, { seconds: true }) ?? (h.ts || "").replace("T", " ").slice(0, 19)))}</span>
      </div>`).join("");
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🍯 ${esc(t("v46CanaryTitle", "Canary / Honeypot Port Trap"))}</h3>
        <div style="display:flex;gap:5px;align-items:center">
          <span class="badge ${d.running ? "ok" : ""}">${d.running ? `${esc(t("v75On", "On"))} (${esc((d.boundPorts || []).join(", "))})` : esc(t("v75Off", "Off"))}</span>
          <button type="button" class="btn xs" id="v46-can-clear">🧹</button>
        </div>
      </div>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v46-can-ports" type="text" value="${esc((d.ports || []).join(", "))}" placeholder="2323, 4450, 6379" style="flex:1;min-width:140px" />
        <button type="button" class="btn xs ${d.running ? "danger" : "primary"}" id="v46-can-toggle">${d.running ? `⏹ ${esc(t("v46StopBtn", "Stop"))}` : `▶ ${esc(t("v46ArmBtn", "Arm Trap"))}`}</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:4px;max-height:170px;overflow:auto">${hitsHtml || `<div class="hint">${esc(t("v46CanaryEmpty", "No intrusion tripwire hits recorded. Arm decoy ports above to detect LAN port scanners."))}</div>`}</div>
      ${(d.failedPorts || []).length ? `<div style="font-size:11.5px;margin-top:5px;color:#fbbf24">⚠️ ${esc(tf("v46CanaryBusy", "Could not open: {ports}. Another program may be using them.", { ports: d.failedPorts.join(", ") }))}</div>` : ""}
      <div id="v46-can-msg" class="hint" style="margin-top:4px"></div>
    `;
    const msg = card.querySelector("#v46-can-msg");
    card.querySelector("#v46-can-toggle")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v46/canary/config", {
          method: "POST", headers: adminHeaders(),
          body: JSON.stringify({ enabled: !d.running, ports: card.querySelector("#v46-can-ports")?.value || "" }),
        });
        mountCanaryCard();
      } catch (e) { if (msg) msg.textContent = "❌ " + trMsg(e.message); }
    });
    card.querySelector("#v46-can-clear")?.addEventListener("click", async () => {
      try { await fetchJson("/api/v46/canary/clear", { method: "POST", headers: adminHeaders(), body: "{}" }); mountCanaryCard(); }
      catch (e) { if (msg) msg.textContent = "❌ " + trMsg(e.message); }
    });
  }

  // ── 2. Firmware & CVE Vulnerability Radar (Audit) ─────────────────────────
  async function mountCveCard() {
    const card = ensureCard("audit-grid", "v46-cve-card");
    if (!card) return;
    let d = { findings: [], total: 0, critical: 0, high: 0 };
    d = await load(card, "/api/v46/cve-radar", d);
    if (!d) return;
    const rows = (d.findings || []).slice(0, 20).map((f) => {
      const col = f.severity === "CRITICAL" ? "rgba(239,68,68,.22);color:#f87171" : (f.severity === "HIGH" ? "rgba(245,158,11,.22);color:#fbbf24" : "rgba(56,189,248,.16);color:#38bdf8");
      return `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 8px;border:1px solid var(--border);border-radius:8px;font-size:11.5px">
        <div style="min-width:0;flex:1">
          <span class="badge" style="background:${col}">${esc(f.severity === "CRITICAL" ? t("v86CveCrit", "Critical") : t("v86CveHigh", "High"))}</span> <b>${esc(f.cve)}</b> · ${esc(f.nodeLabel)} <span class="hint">${f.ip ? `(${esc(f.ip)})` : ""}</span>
          <div class="hint" style="font-size:11px">${esc(tf("v46CveAffects", "Affects {product}, versions {versions}. Check the version on the device.", { product: f.product, versions: f.versions }))}</div>
        </div>
        <a href="${esc(window.LanMapCore?.safeHttpUrl?.(f.url) || f.url)}" target="_blank" rel="noopener noreferrer" class="btn xs" style="text-decoration:none">🔗</a>
      </div>`;
    }).join("");
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🛡️ ${esc(t("v46CveTitle", "Firmware & CVE Vulnerability Radar"))}</h3>
        <div style="display:flex;gap:5px;align-items:center">
          <span class="badge">${esc(t("v86CveCrit", "Critical"))}: ${d.critical || 0} · ${esc(t("v86CveHigh", "High"))}: ${d.high || 0}</span>
          <button type="button" class="btn xs" id="v46-cve-ref">🔄</button>
        </div>
      </div>
      <p class="hint" style="margin:0 0 6px">${esc(tf("v46CveNote", "A built-in list of {n} well-known vulnerabilities, matched by the kind of device. A match does not mean that the device is vulnerable.", { n: d.listed ?? "—" }))}</p>
      <div style="display:flex;flex-direction:column;gap:5px;max-height:240px;overflow:auto">${rows || `<div class="hint">${esc(t("v46CveEmpty", "No known vendor/port advisories matched current topology devices."))}</div>`}</div>
    `;
    card.querySelector("#v46-cve-ref")?.addEventListener("click", mountCveCard);
  }

  // ── 3. Change-Request / Maintenance Ticket Log (Audit) ────────────────────
  async function mountChangesCard() {
    const card = ensureCard("audit-grid", "v46-changes-card");
    if (!card) return;
    let d = { changes: [] };
    d = await load(card, "/api/v46/changes", d);
    if (!d) return;
    const rows = (d.changes || []).slice(0, 20).map((c) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:5px 8px;border:1px solid var(--border);border-radius:7px;font-size:11.5px">
        <div style="min-width:0;flex:1">
          <b>${esc(c.id)}</b> · ${esc(c.title)} <span class="badge">${esc(({ Completed: t("v47StCompleted", "Completed"), Planned: t("v47StPlanned", "Planned"), "In Progress": t("v47StInProgress", "In Progress"), "Rolled Back": t("v47StRolledBack", "Rolled Back") })[c.status] || c.status)}</span> <span class="hint">${esc(c.device)}</span>
          <div class="hint" style="font-size:10.5px">${esc(c.category)} · 🗺 #${esc(c.snapshotHash)} (${esc(c.snapshotNodes)}) · ${esc((window.LanMapI18n?.formatTs?.(c.ts) ?? (c.ts || "").slice(0, 16).replace("T", " ")))}</div>
        </div>
        <button type="button" class="btn xs danger v46-chg-del" data-id="${esc(c.id)}">✕</button>
      </div>`).join("");
    card.innerHTML = `
      <div class="settings-card-head"><h3>📋 ${esc(t("v46ChangesTitle", "Change-Request / ITIL Log"))}</h3></div>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v46-chg-title" type="text" placeholder="${esc(t("v259ColName", "Name"))}" style="flex:1.5;min-width:160px" />
        <input id="v46-chg-dev" type="text" placeholder="${esc(t("v47DeviceLbl", "Device"))}" style="width:105px" />
        <select id="v46-chg-st" class="btn xs"><option value="Completed">${esc(t("v47StCompleted", "Completed"))}</option><option value="Planned">${esc(t("v47StPlanned", "Planned"))}</option><option value="In Progress">${esc(t("v47StInProgress", "In Progress"))}</option><option value="Rolled Back">${esc(t("v47StRolledBack", "Rolled Back"))}</option></select>
        <button type="button" class="btn xs primary" id="v46-chg-add">＋</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:4px;max-height:200px;overflow:auto">${rows || `<div class="hint">${esc(t("v46ChangesEmpty", "No change tickets logged yet."))}</div>`}</div>
    `;
    card.querySelector("#v46-chg-add")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v46/changes", {
          method: "POST", headers: adminHeaders(),
          body: JSON.stringify({
            title: card.querySelector("#v46-chg-title")?.value?.trim(),
            device: card.querySelector("#v46-chg-dev")?.value?.trim(),
            status: card.querySelector("#v46-chg-st")?.value || "Completed",
          }),
        });
        mountChangesCard();
      } catch (e) { fail(card, e); }
    });
    card.querySelectorAll(".v46-chg-del").forEach((b) => b.addEventListener("click", async () => {
      try { await fetchJson("/api/v46/changes/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id }) }); mountChangesCard(); } catch (e) { fail(card, e); }
    }));
  }

  // ── 4. Multi-Site Hub-and-Spoke Federation (Stats) ────────────────────────
  async function mountFederationCard() {
    const card = ensureCard("stats-grid", "v46-fed-card");
    if (!card) return;
    let d = { sites: [] };
    d = await load(card, "/api/v46/federation/sites", d);
    if (!d) return;
    let ssoCfg = { acceptEnabled: false, hasSecret: false };
    try { ssoCfg = await fetchJson("/api/v46/federation/sso-trust", { headers: adminHeaders() }); } catch (_) {}
    const rows = (d.sites || []).map((s) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 8px;border:1px solid var(--border);border-radius:8px;font-size:12px">
        <div style="min-width:0;flex:1">
          <b>🌍 ${esc(s.name)}</b> <a href="${esc(window.LanMapCore?.safeHttpUrl?.(s.url) || s.url)}" target="_blank" rel="noopener noreferrer" class="hint">${esc(s.url)}</a>${s.hasSsoTrust ? ` <a class="btn xs" href="/federation/sso-jump?id=${encodeURIComponent(s.id)}" target="_blank" rel="noopener">SSO ↗</a>` : ""}
          <div class="hint" style="font-size:11px">${s.online ? `✓ ${s.version ? `v${esc(s.version)} · ` : ""}${s.latencyMs} ms · ${s.devicesTotal == null ? esc(s.keyRefused ? t("v46FedKeyErr", "Online, but it refused the device list. Check the API key.") : (s.lastError || "—")) : `${esc(t("v74TabDevices", "Devices"))}: ${s.devicesTotal} · ${esc(t("v47MobOffline", "Offline"))}: ${s.devicesOffline}`}` : (s.lastError ? `✕ ${esc(trMsg(s.lastError))}` : "—")}</div>
        </div>
        ${String(s.url).startsWith("https:") ? `<label class="hint" style="margin:0;display:flex;gap:4px;align-items:center"><input type="checkbox" class="v46-fed-tls" data-id="${esc(s.id)}" ${s.verifyTls ? "checked" : ""} />${esc(t("hwVerify", "Check the TLS certificate"))}</label>` : ""}
        <button type="button" class="btn xs danger v46-fed-del" data-id="${esc(s.id)}">✕</button>
      </div>`).join("");
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🌍 ${esc(t("v46FedTitle", "Multi-Site Federation (NOC of NOCs)"))}</h3>
        <div style="display:flex;gap:5px">
          <a class="btn xs primary" href="/federation/wallboard" target="_blank" rel="noopener">${esc(t("v54WbTitle", "NOC Wallboard"))} ↗</a>
          <button type="button" class="btn xs" id="v46-fed-poll">🔄 ${esc(t("v46PollAllBtn", "Poll Sites"))}</button>
        </div>
      </div>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v46-fed-name" type="text" placeholder="${esc(t("v259ColName", "Name"))}" style="flex:1;min-width:110px" />
        <input id="v46-fed-url" type="text" placeholder="http://10.8.0.2:8765" style="flex:1.2;min-width:130px" />
        <input id="v46-fed-key" type="password" placeholder="${esc(t("v83ApiKeyPh", "API key"))}" style="width:105px" />
        <input id="v46-fed-sso" type="password" placeholder="${esc(t("fedSsoTrustPh", "SSO trust secret"))}" style="width:125px" />
        <button type="button" class="btn xs primary" id="v46-fed-add">＋</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:5px;max-height:200px;overflow:auto">${rows || `<div class="hint">${esc(t("v46FedEmpty", "No remote Z9 Control Center sites linked yet."))}</div>`}</div>
      <div style="margin-top:8px;padding-top:8px;border-top:1px solid var(--border);display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;font-size:11.5px">
        <label style="display:inline-flex;align-items:center;gap:5px"><input type="checkbox" id="v46-fed-sso-accept" ${ssoCfg.acceptEnabled ? "checked" : ""} /> ${esc(t("fedSsoAcceptLbl", "Accept signed SSO jumps from trusted Z9 servers"))}</label>
        <button type="button" class="btn xs" id="v46-fed-sso-gen">${esc(t("fedSsoGenBtn", "Generate Trust Secret"))}</button>
      </div>
      <div id="v46-fed-sso-out" class="hint" style="font-size:11px;margin-top:4px;word-break:break-all"></div>
    `;
    card.querySelector("#v46-fed-add")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v46/federation/sites", {
          method: "POST", headers: adminHeaders(),
          body: JSON.stringify({
            name: card.querySelector("#v46-fed-name")?.value?.trim(),
            url: card.querySelector("#v46-fed-url")?.value?.trim(),
            apiKey: card.querySelector("#v46-fed-key")?.value?.trim(),
            ssoSecret: card.querySelector("#v46-fed-sso")?.value?.trim(),
          }),
        });
        mountFederationCard();
      } catch (e) { fail(card, e); }
    });
    const saveSsoTrust = async (payload) => {
      const out = card.querySelector("#v46-fed-sso-out");
      try {
        const hdrs = await window.LanMapCore.stepUpHeaders(t("fedSsoAcceptLbl", "Federation SSO trust"));
        if (!hdrs) { mountFederationCard(); return; }
        const res = await window.LanMapCore.postJson("/api/v46/federation/sso-trust", payload, hdrs);
        if (res.generatedSecret && out) {
          out.innerHTML = `<code>${esc(res.generatedSecret)}</code>`;
        } else {
          mountFederationCard();
        }
      } catch (e) { if (out) out.textContent = `✕ ${trMsg(e.message)}`; }
    };
    card.querySelector("#v46-fed-sso-accept")?.addEventListener("change", (ev) => saveSsoTrust({ acceptEnabled: !!ev.target.checked }));
    card.querySelector("#v46-fed-sso-gen")?.addEventListener("click", () => saveSsoTrust({ acceptEnabled: true, generate: true }));
    card.querySelector("#v46-fed-poll")?.addEventListener("click", async () => {
      try { await fetchJson("/api/v46/federation/poll", { method: "POST", headers: adminHeaders(), body: "{}" }); mountFederationCard(); } catch (e) { fail(card, e); }
    });
    card.querySelectorAll(".v46-fed-tls").forEach((b) => b.addEventListener("change", async () => {
      const s = (d.sites || []).find((x) => x.id === b.dataset.id);
      try {
        await fetchJson("/api/v46/federation/sites", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: s.id, name: s.name, url: s.url, verifyTls: b.checked }) });
        await fetchJson("/api/v46/federation/poll", { method: "POST", headers: adminHeaders(), body: "{}" });
        mountFederationCard();
      } catch (e) { b.checked = !b.checked; fail(card, e); }
    }));
    card.querySelectorAll(".v46-fed-del").forEach((b) => b.addEventListener("click", async () => {
      try { await fetchJson("/api/v46/federation/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id }) }); mountFederationCard(); } catch (e) { fail(card, e); }
    }));
  }

  // ── 5. RTSP / ONVIF Camera & NVR Live Thumbnail Wall (Stats) ──────────────
  async function mountCamerasCard() {
    const card = ensureCard("stats-grid", "v46-cameras-card");
    if (!card) return;
    let d = { cameras: [] };
    d = await load(card, "/api/v46/cameras", d);
    if (!d) return;
    const ts = Date.now();
    const tiles = (d.cameras || []).map((c) => `
      <div style="border:1px solid var(--border);border-radius:8px;overflow:hidden;background:var(--surface,#0b1120)">
        ${c.snapshotUrl ? `<img src="/api/v46/cameras/snapshot?id=${encodeURIComponent(c.id)}&t=${ts}" alt="${esc(c.name)}" style="width:100%;height:96px;object-fit:cover;display:block;background:#090d16" onerror="this.style.display='none'" />` : `<div style="height:64px;display:flex;align-items:center;justify-content:center;font-size:22px;color:var(--muted)">📹</div>`}
        <div style="padding:6px 8px;display:flex;justify-content:space-between;align-items:center;font-size:11.5px">
          <div style="min-width:0"><b>${esc(c.name)}</b> <span class="hint">${esc(c.ip)}</span></div>
          <button type="button" class="btn xs danger v46-cam-del" data-id="${esc(c.id)}">✕</button>
        </div>
      </div>`).join("");
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>📹 ${esc(t("v46CamerasTitle", "RTSP / ONVIF Camera & NVR Wall"))}</h3>
        <button type="button" class="btn xs" id="v46-cam-disc">🔍 ${esc(t("v46AutoDiscoverBtn", "Auto-Discover"))}</button>
      </div>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v46-cam-name" type="text" placeholder="${esc(t("v259ColName", "Name"))}" style="flex:1;min-width:110px" />
        <input id="v46-cam-ip" type="text" placeholder="192.168.1.43" style="width:110px" />
        <input id="v46-cam-snap" type="text" placeholder="http://user:password@192.168.1.43/snapshot.jpg" style="flex:1.4;min-width:150px" />
        <button type="button" class="btn xs primary" id="v46-cam-add">＋</button>
      </div>
      <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(160px,1fr));gap:8px;max-height:240px;overflow:auto">${tiles || `<div class="hint">${esc(t("v46CamerasEmpty", "No cameras/NVRs added yet. Click Auto-Discover to scan topology for :554 cameras."))}</div>`}</div>
    `;
    card.querySelector("#v46-cam-add")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v46/cameras", {
          method: "POST", headers: adminHeaders(),
          body: JSON.stringify({
            name: card.querySelector("#v46-cam-name")?.value?.trim(),
            ip: card.querySelector("#v46-cam-ip")?.value?.trim(),
            snapshotUrl: card.querySelector("#v46-cam-snap")?.value?.trim(),
          }),
        });
        mountCamerasCard();
      } catch (e) { fail(card, e); }
    });
    card.querySelector("#v46-cam-disc")?.addEventListener("click", async () => {
      try { await fetchJson("/api/v46/cameras/discover", { method: "POST", headers: adminHeaders(), body: "{}" }); mountCamerasCard(); } catch (e) { fail(card, e); }
    });
    card.querySelectorAll(".v46-cam-del").forEach((b) => b.addEventListener("click", async () => {
      try { await fetchJson("/api/v46/cameras/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id }) }); mountCamerasCard(); } catch (e) { fail(card, e); }
    }));
  }

  // ── 6. SMART Disk, NVMe Wear & RAID Health Tracker (Stats) ────────────────
  async function mountSmartCard() {
    const card = ensureCard("stats-grid", "v46-smart-card");
    if (!card) return;
    let d = { disks: [], warnings: 0 };
    d = await load(card, "/api/v46/smart", d);
    if (!d) return;
    const val = (v, unit = "") => (v == null ? "—" : `${esc(v)}${unit}`);  // what nobody has reported is not zero
    const rows = (d.disks || []).map((x) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 8px;border:1px solid ${x.warning ? "rgba(239,68,68,.5)" : "var(--border)"};border-radius:8px;font-size:11.5px">
        <div style="min-width:0;flex:1">
          <b>${esc(x.host)}</b> · <code>${esc(x.device || "—")}</code> ${x.raidStatus ? `<span class="badge ${x.warning ? "" : "ok"}">${esc(x.raidStatus)}</span>` : ""} <span class="badge">${x.source === "agent" ? "RMM" : "✎"}</span>
          <div class="hint" style="font-size:11px">🌡 ${val(x.tempC, " °C")} · ${esc(t("v46Wear", "Wear"))} ${val(x.wearPct, " %")} · ${esc(t("v84LvlError", "Error"))}: ${val(x.reallocated)} · ${val(x.powerOnHours, " h")}</div>
        </div>
        ${x.source === "agent" ? "" : `<button type="button" class="btn xs danger v46-sm-del" data-id="${esc(x.id)}">✕</button>`}
      </div>`).join("");
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>💾 ${esc(t("v46SmartTitle", "SMART Disk, NVMe Wear & RAID Health"))}</h3>
        <span class="badge">⚠️ ${d.warnings || 0}</span>
      </div>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v46-sm-host" type="text" placeholder="${esc(t("v2514ColHost", "Host"))}" style="flex:1;min-width:100px" />
        <input id="v46-sm-dev" type="text" placeholder="/dev/nvme0n1" style="width:105px" />
        <input id="v46-sm-temp" type="number" placeholder="°C" style="width:60px" title="${esc(t("temperatureWord", "Temperature"))} °C" />
        <input id="v46-sm-wear" type="number" placeholder="%" min="0" max="100" style="width:60px" title="${esc(t("v46Wear", "Wear"))} %" />
        <select id="v46-sm-raid" class="btn xs" aria-label="RAID"><option value="">RAID —</option><option>ONLINE</option><option>DEGRADED</option><option>FAILED</option></select>
        <button type="button" class="btn xs primary" id="v46-sm-add">＋</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:4px;max-height:200px;overflow:auto">${rows || `<div class="hint">${esc(t("v46SmartEmpty", "No SMART disks tracked yet."))}</div>`}</div>
    `;
    card.querySelector("#v46-sm-add")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v46/smart", {
          method: "POST", headers: adminHeaders(),
          body: JSON.stringify({
            host: card.querySelector("#v46-sm-host")?.value?.trim(),
            device: card.querySelector("#v46-sm-dev")?.value?.trim(),
            tempC: card.querySelector("#v46-sm-temp")?.value || null,
            wearPct: card.querySelector("#v46-sm-wear")?.value || null,
            raidStatus: card.querySelector("#v46-sm-raid")?.value || "",
          }),
        });
        mountSmartCard();
      } catch (e) { fail(card, e); }
    });
    card.querySelectorAll(".v46-sm-del").forEach((b) => b.addEventListener("click", async () => {
      try { await fetchJson("/api/v46/smart/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id }) }); mountSmartCard(); } catch (e) { fail(card, e); }
    }));
  }

  // ── 7. Live Bandwidth Blame-O-Meter (Stats) ───────────────────────────────
  async function mountBlameCard() {
    const card = ensureCard("stats-grid", "v46-blame-card");
    if (!card) return;
    let d = { consumers: [], totalMbps: 0 };
    d = await load(card, "/api/v46/blame-meter", d);
    if (!d) return;
    const rows = (d.consumers || []).map((c) => `
      <div style="font-size:11.5px">
        <div style="display:flex;justify-content:space-between"><span><b>${esc(c.label)}</b> <span class="hint">(${esc(c.ip)})</span></span><span><b>${Number(c.mbps) || 0} Mbps</b> <span class="hint">[${esc(c.source)}]</span></span></div>
        <div style="height:6px;background:var(--surface,#0b1120);border-radius:99px;overflow:hidden;margin-top:3px"><div style="height:100%;width:${Math.max(0, Math.min(100, Number(c.sharePct) || 0))}%;background:linear-gradient(90deg,#38bdf8,#f97316)"></div></div>
      </div>`).join("");
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🔥 ${esc(t("v46BlameTitle", "Bandwidth Blame-O-Meter (Top Consumers)"))}</h3>
        <button type="button" class="btn xs" id="v46-blame-ref">🔄</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:7px">${rows || `<div class="hint">${esc(t("v46BlameEmpty", "No traffic data. Turn on the NetFlow collector and have your router send NetFlow, sFlow or IPFIX to it."))}</div>`}</div>
    `;
    card.querySelector("#v46-blame-ref")?.addEventListener("click", mountBlameCard);
  }

  // ── 8. Interactive IPv6 Prefix & SLAAC Visualizer (Stats) ─────────────────
  async function mountIpv6Card() {
    const card = ensureCard("stats-grid", "v46-ipv6-card");
    if (!card) return;
    let d = { ispPrefix: "", prefixRotated: false, allocations: [], hosts: [] };
    d = await load(card, "/api/v46/ipv6", d);
    if (!d) return;
    const allocs = (d.allocations || []).map((a) => `
      <div style="display:flex;justify-content:space-between;align-items:center;padding:4px 7px;border:1px solid var(--border);border-radius:6px;font-size:11.5px">
        <span><b>${esc(a.vlan)}</b> · <code>${esc(a.subnet)}</code> <span class="badge">${esc(a.mode)}</span></span>
        <button type="button" class="btn xs danger v46-v6-del" data-id="${esc(a.id)}">✕</button>
      </div>`).join("");
    const hosts = (d.hosts || []).slice(0, 10).map((h) => `<span class="badge" title="${esc(h.ipv6)}">${esc(h.label)}: ${esc(h.mode)}</span>`).join(" ");
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🌐 ${esc(t("v46Ipv6Title", "IPv6 Prefix & SLAAC Visualizer"))}</h3>
        <span class="badge">${d.hostCount || 0} IPv6</span>
      </div>
      ${d.prefixRotated ? `<div style="margin-bottom:6px;padding:6px 8px;border:1px solid #f59e0b;border-radius:6px;background:rgba(245,158,11,.12);color:#fbbf24;font-size:11px">⚠️ ${esc(tf("v46PrefixChanged", "The ISP prefix changed: {a} → {b}", { a: d.prevPrefix, b: d.ispPrefix }))}</div>` : ""}
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v46-v6-isp" type="text" value="${esc(d.ispPrefix || "")}" placeholder="2001:db8:abcd::/56" style="flex:1.4;min-width:170px" />
        <input id="v46-v6-vlan" type="text" placeholder="VLAN" style="width:75px" />
        <input id="v46-v6-sub" type="text" placeholder="::10::/64" style="width:110px" />
        <button type="button" class="btn xs primary" id="v46-v6-save">＋</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:4px;margin-bottom:6px">${allocs || `<div class="hint">${esc(t("v46Ipv6Empty", "No /64 VLAN allocations recorded yet."))}</div>`}</div>
      <div style="display:flex;gap:4px;flex-wrap:wrap">${hosts}</div>
    `;
    card.querySelector("#v46-v6-save")?.addEventListener("click", async () => {
      try {
        const sub = card.querySelector("#v46-v6-sub")?.value?.trim();
        await fetchJson("/api/v46/ipv6", {
          method: "POST", headers: adminHeaders(),
          body: JSON.stringify({
            ispPrefix: card.querySelector("#v46-v6-isp")?.value?.trim(),
            addAllocation: sub ? { vlan: card.querySelector("#v46-v6-vlan")?.value?.trim() || "LAN", subnet: sub, mode: "SLAAC + RDNSS" } : null,
          }),
        });
        mountIpv6Card();
      } catch (e) { fail(card, e); }
    });
    card.querySelectorAll(".v46-v6-del").forEach((b) => b.addEventListener("click", async () => {
      try { await fetchJson("/api/v46/ipv6", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ deleteAllocationId: b.dataset.id }) }); mountIpv6Card(); } catch (e) { fail(card, e); }
    }));
  }

  // ── 9. Latency & Game-Server / Cloud-Region Live Ping Matrix (Stats) ──────
  async function mountPingMatrixCard() {
    const card = ensureCard("stats-grid", "v46-ping-matrix-card");
    if (!card) return;
    let d = { targets: [] };
    d = await load(card, "/api/v46/ping-matrix", d);
    if (!d) return;
    const tiles = (d.targets || []).map((tg) => {
      const ms = tg.ms === null ? null : tg.avgMs;  // null: the newest sample got no answer
      const bg = ms == null ? "var(--surface,#0b1120)" : (ms < 25 ? "rgba(34,197,94,.18)" : (ms < 75 ? "rgba(245,158,11,.18)" : "rgba(239,68,68,.20)"));
      return `<div style="padding:8px;border:1px solid var(--border);border-radius:8px;background:${bg};font-size:11.5px;position:relative">
        <div style="display:flex;justify-content:space-between;align-items:center"><b>${esc(tg.name)}</b><button type="button" class="btn xs danger v46-pm-del" data-id="${esc(tg.id)}" style="padding:1px 5px">✕</button></div>
        <div class="hint" style="font-size:10.5px">${esc([tg.host, tg.region].filter(Boolean).join(" · "))}</div>
        <div style="margin-top:4px;font-weight:700;font-size:13px">${ms != null ? `${ms} ms <span class="hint" style="font-weight:400;font-size:10.5px">${tg.jitterMs == null ? "" : `±${tg.jitterMs}ms · `}${tg.lossPct}% ${esc(t("digestLossWord", "loss"))}</span>` : (tg.lossPct == null ? "—" : `${tg.lossPct}% ${esc(t("digestLossWord", "loss"))}`)}</div>
      </div>`;
    }).join("");
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🎮 ${esc(t("v46PingMatrixTitle", "Latency & Cloud / Game-Server Matrix"))}</h3>
        <button type="button" class="btn xs" id="v46-pm-run">▶ ${esc(t("v46PingRunBtn", "Ping All"))}</button>
      </div>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v46-pm-name" type="text" placeholder="${esc(t("v259ColName", "Name"))}" style="flex:1;min-width:110px" />
        <input id="v46-pm-host" type="text" placeholder="1.1.1.1" style="flex:1;min-width:110px" />
        <input id="v46-pm-reg" type="text" placeholder="${esc(t("v47RegionLbl", "Region"))}" style="width:85px" />
        <button type="button" class="btn xs primary" id="v46-pm-add">＋</button>
      </div>
      <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(165px,1fr));gap:7px">${tiles}</div>
    `;
    card.querySelector("#v46-pm-add")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v46/ping-matrix", {
          method: "POST", headers: adminHeaders(),
          body: JSON.stringify({
            name: card.querySelector("#v46-pm-name")?.value?.trim(),
            host: card.querySelector("#v46-pm-host")?.value?.trim(),
            region: card.querySelector("#v46-pm-reg")?.value?.trim(),
          }),
        });
        mountPingMatrixCard();
      } catch (e) { fail(card, e); }
    });
    card.querySelector("#v46-pm-run")?.addEventListener("click", async () => {
      try { await fetchJson("/api/v46/ping-matrix/run", { method: "POST", headers: adminHeaders(), body: "{}" }); mountPingMatrixCard(); } catch (e) { fail(card, e); }
    });
    card.querySelectorAll(".v46-pm-del").forEach((b) => b.addEventListener("click", async () => {
      try { await fetchJson("/api/v46/ping-matrix/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id }) }); mountPingMatrixCard(); } catch (e) { fail(card, e); }
    }));
  }

  // ── 10. Interactive PoE Budget & Switch Thermal Planner (Stats) ───────────
  async function mountPoeCard() {
    const card = ensureCard("stats-grid", "v46-poe-card");
    if (!card) return;
    let d = { switches: [] };
    d = await load(card, "/api/v46/poe-planner", d);
    if (!d) return;
    const swHtml = (d.switches || []).map((sw) => {
      const devs = (sw.devices || []).map((pd) => `<span class="badge">${esc(pd.name)} (${pd.watts}W) <a href="#" class="v46-poe-ddel" data-sw="${esc(sw.id)}" data-dev="${esc(pd.id)}" style="color:inherit;text-decoration:none;margin-left:3px">×</a></span>`).join(" ");
      return `<div style="padding:8px;border:1px solid ${sw.warning ? "rgba(239,68,68,.55)" : "var(--border)"};border-radius:8px;font-size:12px">
        <div style="display:flex;justify-content:space-between;align-items:center">
          <b>⚡ ${esc(sw.name)}</b>
          <span><b>${sw.usedWatts}W / ${sw.budgetWatts}W</b> (${sw.utilizationPct}%) ${sw.warning ? "⚠️" : ""}
            <button type="button" class="btn xs danger v46-poe-sdel" data-sw="${esc(sw.id)}" style="margin-left:4px">✕</button>
          </span>
        </div>
        <div style="height:6px;background:var(--surface,#0b1120);border-radius:99px;overflow:hidden;margin:5px 0"><div style="height:100%;width:${Math.min(100, sw.utilizationPct)}%;background:${sw.warning ? "#ef4444" : "#22c55e"}"></div></div>
        <div style="display:flex;gap:4px;flex-wrap:wrap;margin-bottom:5px">${devs || `<span class="hint">${esc(t("v47NoPoeLoads", "No PoE loads added"))}</span>`}</div>
        <div class="v24-row" style="gap:4px">
          <input class="v46-poe-dname" data-sw="${esc(sw.id)}" type="text" placeholder="${esc(t("v259ColName", "Name"))}" style="flex:1" />
          <select class="btn xs v46-poe-dcls" data-sw="${esc(sw.id)}"><option value="802.3af">802.3af (15.4W)</option><option value="802.3at">802.3at (30W)</option><option value="802.3bt-60">802.3bt (60W)</option><option value="802.3bt-90">802.3bt (90W)</option></select>
          <button type="button" class="btn xs primary v46-poe-dadd" data-sw="${esc(sw.id)}">＋</button>
        </div>
      </div>`;
    }).join("");
    card.innerHTML = `
      <div class="settings-card-head"><h3>⚡ ${esc(t("v46PoeTitle", "PoE Budget Planner"))}</h3></div>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v46-poe-name" type="text" placeholder="Core-PoE-SW1" style="flex:1.2;min-width:130px" />
        <input id="v46-poe-watts" type="number" min="1" placeholder="PoE W" style="width:80px" />
        <button type="button" class="btn xs primary" id="v46-poe-add">＋ ${esc(t("v46AddSwitchBtn", "Add Switch"))}</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:7px">${swHtml || `<div class="hint">${esc(t("v46PoeEmpty", "Add a PoE switch above to plan its 802.3af/at/bt power draw."))}</div>`}</div>
    `;
    card.querySelector("#v46-poe-add")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v46/poe-planner", {
          method: "POST", headers: adminHeaders(),
          body: JSON.stringify({ name: card.querySelector("#v46-poe-name")?.value?.trim(), budgetWatts: card.querySelector("#v46-poe-watts")?.value || null }),
        });
        mountPoeCard();
      } catch (e) { fail(card, e); }
    });
    card.querySelectorAll(".v46-poe-dadd").forEach((b) => b.addEventListener("click", async () => {
      const sw = b.dataset.sw;
      const cls = card.querySelector(`.v46-poe-dcls[data-sw="${sw}"]`)?.value || "802.3at";
      const nm = card.querySelector(`.v46-poe-dname[data-sw="${sw}"]`)?.value?.trim() || cls;
      try { await fetchJson("/api/v46/poe-planner", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ action: "add_device", switchId: sw, name: nm, poeClass: cls }) }); mountPoeCard(); } catch (e) { fail(card, e); }
    }));
    card.querySelectorAll(".v46-poe-ddel").forEach((a) => a.addEventListener("click", async (e) => {
      e.preventDefault();
      try { await fetchJson("/api/v46/poe-planner", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ action: "del_device", switchId: a.dataset.sw, deviceId: a.dataset.dev }) }); mountPoeCard(); } catch (e) { fail(card, e); }
    }));
    card.querySelectorAll(".v46-poe-sdel").forEach((b) => b.addEventListener("click", async () => {
      try { await fetchJson("/api/v46/poe-planner", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ action: "del_switch", switchId: b.dataset.sw }) }); mountPoeCard(); } catch (e) { fail(card, e); }
    }));
  }

  function refreshStats() {
    mountFederationCard();
    mountCamerasCard();
    mountSmartCard();
    mountBlameCard();
    mountIpv6Card();
    mountPingMatrixCard();
    mountPoeCard();
  }

  function refreshAudit() {
    mountCanaryCard();
    mountCveCard();
    mountChangesCard();
  }

  function refreshAll() { refreshStats(); refreshAudit(); }

  window.LanMapV46 = { refreshAll, refreshStats, refreshAudit, refreshLanguage: refreshAll };

  function mountCanarySettingsShortcut() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid || document.getElementById("settings-v46-canary-card")) return;
    const card = document.createElement("div");
    card.id = "settings-v46-canary-card";
    card.className = "settings-card";
    card.dataset.v26Cat = "security";
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🍯 ${esc(t("v46CanaryTitle", "Canary / Honeypot Port Trap"))}</h3>
        <button type="button" class="btn xs primary" id="v46-canary-jump">🛡️ ${esc(t("v46OpenAuditBtn", "Open in Audit ↗"))}</button>
      </div>
      <p class="hint" style="margin:0">${esc(t("v46CanaryEmpty", "No intrusion tripwire hits recorded. Arm decoy ports above to detect LAN port scanners."))}</p>
    `;
    grid.appendChild(card);
    card.querySelector("#v46-canary-jump")?.addEventListener("click", () => {
      document.getElementById("tab-audit")?.click();
      setTimeout(() => document.getElementById("v46-canary-card")?.scrollIntoView({ behavior: "smooth", block: "center" }), 120);
    });
  }

  function boot() {
    mountCanarySettingsShortcut();
    setTimeout(refreshAll, 650);
    document.getElementById("tab-stats")?.addEventListener("click", refreshStats);
    document.getElementById("tab-audit")?.addEventListener("click", refreshAudit);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();;
