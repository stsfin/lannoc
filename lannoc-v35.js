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
      <div class="v24-row" style="justify-content:space-between;margin:4px 0 8px">
        <label class="chk"><input type="checkbox" id="v35-oidc-en" ${c.enabled ? "checked" : ""} /><span>${esc(t("v35OidcEnable", "Enable OIDC / SSO Sign-In"))}</span></label>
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
      <p class="hint" style="margin:8px 0 4px">${esc(t("v37OidcGroupsHint", "IdP Group Mapping (optional): Enter the group names from your identity provider (Authentik, Keycloak, Entra ID, etc.) that grant Administrators, Network Engineers, or Operators access in LAN NOC. Leave blank to use defaults or Admin emails above."))}</p>
      <div class="v24-row">
        <input id="v35-oidc-ga" type="text" placeholder="${esc(t("v37OidcAdminGrpPh", "Admin group (default: Administrators)"))}" value="${esc(c.adminGroup || "")}" style="flex:1;min-width:130px" />
        <input id="v35-oidc-ge" type="text" placeholder="${esc(t("v37OidcEngGrpPh", "Engineer group (default: Network Engineers)"))}" value="${esc(c.engineerGroup || "")}" style="flex:1;min-width:130px" />
        <input id="v35-oidc-go" type="text" placeholder="${esc(t("v37OidcOpGrpPh", "Operator group (default: Operators)"))}" value="${esc(c.operatorGroup || "")}" style="flex:1;min-width:130px" />
      </div>
      <div class="hint" id="v35-oidc-msg" style="margin-top:6px"></div>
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
    const vpnActive = Boolean(v.enabled);
    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>${VPN_SVG} ${esc(t("v35VpnTitle", "Tailscale / Headscale / NetBird VPN Mesh"))}</h2>
          <span class="badge ${vpnActive ? "ok" : ""}" id="v35-vpn-badge">${esc(vpnActive ? t("v37TotpOn", "Enabled") : t("notConfiguredLabel", "Not Configured"))}</span>
        </div>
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
            const sha = esc(h.sha || "ok");
            const shaEl = h.url
              ? `<a href="${esc(h.url)}" target="_blank" rel="noopener" style="color:var(--accent);text-decoration:none;font-family:ui-monospace,Consolas,monospace">${sha}</a>`
              : `<span style="font-family:ui-monospace,Consolas,monospace;color:var(--accent)">${sha}</span>`;
            return `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:4px 8px;border:1px solid var(--border);border-radius:6px">
              <span>${shaEl} · ${esc((h.files || []).join(", "))} <span style="color:var(--muted)">(${esc(h.pushedAt || "")})</span></span>
              <span style="display:flex;gap:4px">
                <button type="button" class="btn xs v37-git-diff" data-sha="${esc(h.sha || "")}">🔍 ${esc(t("v37GitDiffBtn", "Diff"))}</button>
                <button type="button" class="btn xs v37-git-restore" data-sha="${esc(h.sha || "")}">↩ ${esc(t("v37GitRestoreBtn", "Restore"))}</button>
              </span>
            </div>`;
          })
          .join("")}</div>`
      : "";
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
      <div class="hint" id="v36-git-msg" style="margin-top:6px">${g.lastStatus === "error" && g.lastError ? "❌ " + esc(g.lastError) : ""}</div>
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
        const res = await fetchJson("/api/v36/git-backup/config", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify(collect()),
        });
        _gitCfg = res.config || _gitCfg;
        mountGitBackupCard();
        const m2 = document.querySelector("#settings-v36-git-backup-card #v36-git-msg");
        if (m2) m2.textContent = t("v24SavedOk", "✓ Saved.");
      } catch (e) {
        if (msg) msg.textContent = "❌ " + trMsg(e.message);
      }
    });
    card.querySelector("#v36-git-test")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v36-git-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v36/git-backup/test", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify(collect()),
        });
        if (msg) msg.textContent = `✅ ${res.repo} (${res.provider}, branch: ${res.defaultBranch})`;
      } catch (e) {
        if (msg) msg.textContent = "❌ " + trMsg(e.message);
      }
    });
    card.querySelector("#v36-git-push")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v36-git-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v36/git-backup/push", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({ reason: "Manual backup from Settings" }),
        });
        if (res.config) _gitCfg = res.config;
        mountGitBackupCard();
        const m2 = document.querySelector("#settings-v36-git-backup-card #v36-git-msg");
        if (m2) m2.textContent = `${t("v36GitPushedOk", "✓ Pushed to Git")} (${res.commitSha || "ok"})`;
      } catch (e) {
        if (msg) msg.textContent = "❌ " + trMsg(e.message);
      }
    });
    card.querySelectorAll(".v37-git-diff").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const msg = card.querySelector("#v36-git-msg");
        const sha = btn.dataset.sha;
        if (!sha) return;
        if (msg) msg.textContent = t("v24Loading", "Loading…");
        try {
          const d = await fetchJson("/api/v36/git-backup/diff", {
            method: "POST",
            headers: adminHeaders(),
            body: JSON.stringify({ sha }),
          });
          if (msg) msg.textContent = `🔍 ${sha}: ${d.commitNodes} → ${d.currentNodes} nodes (+${(d.addedSinceCommit || []).length} / -${(d.removedSinceCommit || []).length} / ~${(d.changedNodes || []).length} changed)`;
        } catch (e) {
          if (msg) msg.textContent = "❌ " + trMsg(e.message);
        }
      });
    });
    card.querySelectorAll(".v37-git-restore").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const msg = card.querySelector("#v36-git-msg");
        const sha = btn.dataset.sha;
        if (!sha) return;
        if (!window.confirm(t("v37GitRestoreConfirm", `Restore topology.json from commit ${sha}? A local safety backup will be created first.`))) return;
        if (msg) msg.textContent = t("v24Loading", "Loading…");
        try {
          const r = await fetchJson("/api/v36/git-backup/restore", {
            method: "POST",
            headers: adminHeaders(),
            body: JSON.stringify({ sha }),
          });
          if (msg) msg.textContent = `✅ Restored ${r.nodes} nodes from ${sha}. Reloading…`;
          setTimeout(() => window.location.reload(), 900);
        } catch (e) {
          if (msg) msg.textContent = "❌ " + trMsg(e.message);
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
      <p class="hint">${esc(t("v37QaHint", "Start, stop, or restart Docker containers (local socket or TCP :2375) and Proxmox VE QEMU VMs / LXC containers directly from LAN NOC (Admin / Engineer only)."))}</p>
      <div class="v24-row">
        <select id="v37-qa-target" style="width:140px">
          <option value="docker">🐳 Docker</option>
          <option value="proxmox">🖥️ Proxmox VE</option>
        </select>
        <input id="v37-qa-a" type="text" placeholder="Container name / ID (or PVE Node)" style="flex:1;min-width:150px" />
        <input id="v37-qa-b" type="text" placeholder="Docker Host (optional) / VMID" style="flex:1;min-width:140px" />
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
    `;
    const tgt = card.querySelector("#v37-qa-target");
    const vt = card.querySelector("#v37-qa-vt");
    tgt?.addEventListener("change", () => {
      if (vt) vt.style.display = tgt.value === "proxmox" ? "" : "none";
    });
    card.querySelectorAll("[data-qa]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const msg = card.querySelector("#v37-qa-msg");
        const target = tgt?.value || "docker";
        const a = card.querySelector("#v37-qa-a")?.value?.trim() || "";
        const b = card.querySelector("#v37-qa-b")?.value?.trim() || "";
        let action = btn.dataset.qa;
        if (target === "proxmox" && action === "restart") action = "reboot";
        if (msg) msg.textContent = t("v24Loading", "Loading…");
        try {
          const body = target === "docker"
            ? { target: "docker", container: a, host: b, action }
            : { target: "proxmox", node: a, vmid: b, vmtype: vt?.value || "qemu", action };
          const res = await fetchJson("/api/v37/quick-action", {
            method: "POST",
            headers: adminHeaders(),
            body: JSON.stringify(body),
          });
          if (msg) msg.textContent = `✅ ${res.target} ${res.action} OK${res.upid ? " · " + res.upid : ""}`;
        } catch (e) {
          if (msg) msg.textContent = "❌ " + trMsg(e.message);
        }
      });
    });
  }

  async function loadConfigs() {
    try {
      const [o, v, g] = await Promise.all([
        fetchJson("/api/v35/oidc/config"),
        fetchJson("/api/v35/vpn-mesh/config"),
        fetchJson("/api/v36/git-backup/config"),
      ]);
      _oidcCfg = o.config || {};
      _vpnCfg = v.config || {};
      _gitCfg = g.config || {};
      mountOidcSettingsCard();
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
})();
