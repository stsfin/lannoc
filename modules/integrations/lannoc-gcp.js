/* Z9 Control Center v3.7.0 — Google Cloud Platform (GCP) Hybrid Cloud Integration */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const trMsg = (s) => (window.LanMapI18n?.translateMsg?.(String(s || "")) || String(s || ""));
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  const GCP_SVG = `<svg viewBox="0 0 24 24" width="16" height="16" style="vertical-align:-3px;color:var(--accent,currentColor)"><path d="M12.2 5.2a5.2 5.2 0 0 1 4.9 3.4l2.4-1.4A7.8 7.8 0 0 0 5.4 8.7l2.5 1.4a5.2 5.2 0 0 1 4.3-4.9z" fill="currentColor" opacity=".85"/><path d="M18.6 10.6h-6.4v2.6h3.7a3.6 3.6 0 0 1-3.6 3.1 4 4 0 0 1-3.9-2.8L5.9 15a6.6 6.6 0 0 0 6.4 4.1c3.8 0 6.6-2.6 6.6-6.5 0-.7-.1-1.4-.3-2z" fill="currentColor"/><path d="M8.4 13.5a3.9 3.9 0 0 1 0-2.6L5.9 9.5a6.6 6.6 0 0 0 0 5.5l2.5-1.5z" fill="currentColor" opacity=".6"/><path d="M12.3 16.3a3.8 3.8 0 0 1-3.9-2.8L5.9 15a6.6 6.6 0 0 0 6.4 4.1c1.8 0 3.4-.6 4.6-1.7l-2.3-1.8a4 4 0 0 1-2.3.7z" fill="currentColor" opacity=".75"/></svg>`;

  const core = () => window.LanMapCore;
  const adminHeaders = () => core().authHeaders();
  const fetchJson = (url, opts) => core().fetchJson(url, { headers: adminHeaders(), ...(opts || {}) });
  const says = (r) => core().serverText(r?.error_key, r?.error || "", r?.error_params);

  let _cfg = null;
  let _lastData = null;

  const countsLine = (d) => `${d.counts.subnets} VPC · ${d.counts.vpnTunnels} VPN · ${d.counts.vms} VM · ${d.counts.gkeClusters} GKE`;
  // What Google refused to show is not the same as "there is none".
  const problemsLine = (d) => ((d.problems || []).length
    ? ` — ${core().serverText("gcpParts", "Could not be read: {list}", { list: d.problems.map((p) => `${p.what} (${p.error})`).join("; ") })}` : "");

  function mountSettingsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v37-gcp-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v37-gcp-card";
      card.dataset.v26Cat = "cloud";
      const az = document.getElementById("settings-v31-azure-card");
      if (az && az.parentNode === grid) {
        grid.insertBefore(card, az.nextSibling);
      } else {
        grid.appendChild(card);
      }
    }
    const c = _cfg || {};
    const mode = c.authMode || "oauth";
    const active = Boolean(c.enabled);
    const kept = c.saved || {};
    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>${GCP_SVG} ${esc(t("v37GcpTitle", "Google Cloud Platform (GCP) Hybrid Cloud"))}</h2>
          <span class="badge ${active ? "ok" : ""}" id="v37-gcp-badge">${esc(active ? t("v37TotpOn", "Enabled") : t("notConfiguredLabel", "Not Configured"))}</span>
        </div>
        <div style="display:flex;gap:6px">
          <button type="button" class="btn xs" id="v37-gcp-test">🧪 ${esc(t("v31AzureTestBtn", "Test"))}</button>
          <button type="button" class="btn xs primary" id="v37-gcp-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
      </div>
      <p class="hint">${esc(t("v37GcpHint", "Monitor GCP VPC Subnets (with local LAN CIDR overlap warnings), Cloud VPN Tunnels, Compute Engine VMs, and GKE Clusters directly from Z9 Control Center."))}</p>
      <label class="chk" style="margin:4px 0 8px"><input type="checkbox" id="v37-gcp-en" ${c.enabled ? "checked" : ""} /><span>${esc(t("v37GcpEnable", "Enable Google Cloud Integration"))}</span></label>
      <div class="v24-row">
        <input id="v37-gcp-proj" type="text" placeholder="${esc(t("v37GcpProjPh", "GCP Project ID"))}" value="${esc(c.projectId || "")}" style="flex:1;min-width:150px" />
        <select id="v37-gcp-mode" style="width:210px">
          <option value="oauth" ${mode === "oauth" ? "selected" : ""}>${esc(t("v37GcpModeOauth", "OAuth2 Refresh Token"))}</option>
          <option value="service_account" ${mode === "service_account" ? "selected" : ""}>${esc(t("v37GcpModeSa", "Service Account JSON"))}</option>
          <option value="access_token" ${mode === "access_token" ? "selected" : ""}>${esc(t("v37GcpModeTok", "Direct Access Token"))}</option>
        </select>
      </div>
      <div id="v37-gcp-oauth-box" style="${mode === "oauth" ? "" : "display:none"};margin-top:6px">
        <div class="v24-row">
          <input id="v37-gcp-cid" type="text" placeholder="${esc(t("v31AzureClientPh", "Client ID"))}" value="${esc(c.clientId || "")}" style="flex:1;min-width:150px" />
          <input id="v37-gcp-csec" type="password" placeholder="${esc(kept.clientSecret ? t("v31AzureSecretSavedPh", "Client Secret (saved)") : t("v31AzureSecretPh", "Client Secret"))}" style="flex:1;min-width:150px" />
        </div>
        <div class="v24-row" style="margin-top:6px">
          <input id="v37-gcp-rtok" type="password" placeholder="${esc(kept.refreshToken ? t("v37GcpSecretSavedPh", "Refresh Token (saved)") : t("v37GcpRefreshPh", "OAuth2 Refresh Token"))}" style="flex:1;min-width:200px" />
        </div>
      </div>
      <div id="v37-gcp-sa-box" style="${mode === "service_account" ? "" : "display:none"};margin-top:6px">
        <textarea id="v37-gcp-sa" rows="3" placeholder="${esc(kept.serviceAccountJson ? t("v37GcpSaSavedPh", "Service Account JSON (saved — paste to replace)") : '{"type":"service_account","client_email":"...","private_key":"..."}')}" style="width:100%;font-family:ui-monospace,Consolas,monospace;font-size:11px"></textarea>
      </div>
      <div id="v37-gcp-tok-box" style="${mode === "access_token" ? "" : "display:none"};margin-top:6px">
        <input id="v37-gcp-atok" type="password" placeholder="${esc(kept.accessToken ? t("v37GcpTokSavedPh", "Access Token (saved)") : "ya29.a0...")}" style="width:100%" />
      </div>
      <div class="hint" id="v37-gcp-msg" style="margin-top:6px"></div>
    `;
    const modeSel = card.querySelector("#v37-gcp-mode");
    modeSel?.addEventListener("change", () => {
      const m = modeSel.value;
      card.querySelector("#v37-gcp-oauth-box").style.display = m === "oauth" ? "" : "none";
      card.querySelector("#v37-gcp-sa-box").style.display = m === "service_account" ? "" : "none";
      card.querySelector("#v37-gcp-tok-box").style.display = m === "access_token" ? "" : "none";
    });
    const collect = () => ({
      enabled: Boolean(card.querySelector("#v37-gcp-en")?.checked),
      projectId: card.querySelector("#v37-gcp-proj")?.value?.trim() || "",
      authMode: card.querySelector("#v37-gcp-mode")?.value || "oauth",
      clientId: card.querySelector("#v37-gcp-cid")?.value?.trim() || "",
      clientSecret: card.querySelector("#v37-gcp-csec")?.value?.trim() || "",
      refreshToken: card.querySelector("#v37-gcp-rtok")?.value?.trim() || "",
      serviceAccountJson: card.querySelector("#v37-gcp-sa")?.value?.trim() || "",
      accessToken: card.querySelector("#v37-gcp-atok")?.value?.trim() || "",
    });
    card.querySelector("#v37-gcp-save")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v37-gcp-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v37/gcp/config", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify(collect()),
        });
        _cfg = res.config || _cfg;
        mountSettingsCard();
        const done = document.getElementById("v37-gcp-msg");
        if (done) done.textContent = t("v24SavedOk", "✓ Saved.");
        refreshStats();
      } catch (e) {
        if (msg) msg.textContent = "❌ " + trMsg(e.message);
      }
    });
    card.querySelector("#v37-gcp-test")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v37-gcp-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v37/gcp/test", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify(collect()),
        });
        if (msg) msg.textContent = `${(res.problems || []).length ? "⚠" : "✅"} ${res.projectId}: ${countsLine(res)}${problemsLine(res)}`;
      } catch (e) {
        if (msg) msg.textContent = "❌ " + trMsg(e.message);
      }
    });
  }

  function renderStatsCard(data) {
    const grid = document.getElementById("stats-grid");
    if (!grid) return;
    let card = document.getElementById("v37-gcp-stats-card");
    if (!data || !data.enabled) {
      if (card) card.remove();
      return;
    }
    if (!card) {
      card = document.createElement("div");
      card.id = "v37-gcp-stats-card";
      card.className = "stats-chart-card";
      grid.appendChild(card);
    }
    if (data.error) {
      card.innerHTML = `<div class="settings-card-head" style="margin-bottom:6px"><h3>${GCP_SVG} Google Cloud</h3></div><p class="hint">❌ ${esc(trMsg(says(data)))}</p>`;
      return;
    }
    const vpns = data.vpnTunnels || [];
    const vms = data.vms || [];
    const gkes = data.gkeClusters || [];
    const ov = data.overlaps || [];
    const ovHtml = ov.length
      ? `<div style="margin:6px 0;padding:6px 8px;border-radius:6px;background:rgba(245,158,11,0.14);border:1px solid rgba(245,158,11,0.4);font-size:11.5px;color:var(--amber)">⚠️ ${ov.map((o) => esc(core().serverText("gcpOverlap", "{name} ({cidr}) uses the same addresses as your network {local}", o))).join("<br/>")}</div>`
      : "";
    const vmRows = vms.map((v) => {
      const ok = String(v.status).toUpperCase() === "RUNNING";
      return `<div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:3px 0;border-bottom:1px solid var(--border);font-size:11.5px">
        <span>${ok ? "🟢" : "⚪"} <a href="${esc(v.consoleUrl)}" target="_blank" rel="noopener" style="color:var(--text);text-decoration:none;font-weight:600">${esc(v.name)}</a> <span style="color:var(--muted)">(${esc(v.zone)})</span></span>
        <span style="display:flex;align-items:center;gap:6px"><code style="font-size:10.5px">${esc(v.privateIp || v.publicIp || "")}</code><button type="button" class="btn xs v37-gcp-add" title="${esc(t("v31AzureAddMapBtn", "Add to Map"))}" data-name="${esc(v.name)}" data-ip="${esc(v.privateIp || v.publicIp || "")}">＋</button></span>
      </div>`;
    }).join("");
    const gkeRows = gkes.map((cl) =>
      `<div style="display:flex;justify-content:space-between;font-size:11.5px;padding:2px 0"><span>☸️ <a href="${esc(cl.consoleUrl)}" target="_blank" rel="noopener" style="color:var(--accent);text-decoration:none">${esc(cl.name)}</a> (${esc(cl.location)})</span><span style="color:var(--muted)">${esc(core().serverText("gcpNodes", "Nodes: {n}", { n: cl.nodeCount }))} · v${esc(cl.version)}</span></div>`
    ).join("");
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>${GCP_SVG} Google Cloud · ${esc(data.projectId || "")}</h3>
        <span class="badge">${countsLine(data)}</span>
      </div>
      ${ovHtml}
      ${(data.problems || []).length ? `<p class="hint">⚠${esc(problemsLine(data).replace(" —", ""))}</p>` : ""}
      ${vpns.map((v) => `<div style="font-size:11.5px;padding:2px 0">${v.status === "ESTABLISHED" ? "🟢" : "🔴"} VPN <a href="${esc(v.consoleUrl)}" target="_blank" rel="noopener" style="color:var(--text);text-decoration:none;font-weight:600">${esc(v.name)}</a> <span style="color:var(--muted)">${esc(v.peerIp)} · ${esc(v.status)}</span></div>`).join("")}
      ${vmRows ? `<div style="max-height:300px;overflow:auto">${vmRows}</div>` : (data.problems || []).some((p) => p.what === "VM") ? "" : `<p class="hint">${esc(t("v37GcpNoVms", "No Compute Engine VMs returned."))}</p>`}
      ${gkeRows ? `<div style="margin-top:6px;padding-top:6px;border-top:1px solid var(--border)">${gkeRows}</div>` : ""}
    `;
    card.querySelectorAll(".v37-gcp-add").forEach((btn) => {
      btn.addEventListener("click", () => {
        window.LanMapApp?.openAddDeviceWithIp?.(btn.dataset.ip || "", {
          label: btn.dataset.name || "", category: "server", icon: "gcp", vendor: "Google Cloud", notes: data.projectId || "",
        });
      });
    });
  }

  async function loadConfig() {
    try {
      const r = await fetchJson("/api/v37/gcp/config");
      _cfg = r.config || {};
      mountSettingsCard();
    } catch (_) {}
  }

  async function refreshStats() {
    try {
      const d = await fetchJson("/api/v37/gcp/overview");
      _lastData = d;
      renderStatsCard(d);
    } catch (_) {}
  }

  function refreshLanguage() {
    mountSettingsCard();
    if (_lastData) renderStatsCard(_lastData);
  }

  window.LanMapGcp = { refreshStats, refreshLanguage, GCP_SVG };

  function boot() {
    loadConfig();
    refreshStats();
    document.getElementById("tab-stats")?.addEventListener("click", refreshStats);
    document.getElementById("tab-settings")?.addEventListener("click", loadConfig);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
