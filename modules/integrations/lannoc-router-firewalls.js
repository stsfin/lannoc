/* Z9 Control Center — OpenWrt, OPNsense, pfSense and VyOS: the settings card and the card on the Stats page. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson, errorText, errorFrom } = window.LanMapCore;

  let _fwCfg = null;
  let _fwErr = "";
  let _fwData = null;

  function mountFwSettingsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v38-fw-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v38-fw-card";
      card.dataset.v26Cat = "network";
      grid.appendChild(card);
    }
    const c = _fwCfg || {};
    const active = Boolean(c.enabled);
    const plat = c.platform || "openwrt";
    const portPh = c.https !== false ? "443" : "80";
    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>🛡️ ${esc(t("v38FwTitle", "OpenWrt, OPNsense, pfSense & VyOS API"))}</h2>
          <span class="badge ${active ? "ok" : ""}" id="v38-fw-badge">${esc(active ? t("v37TotpOn", "Enabled") : t("notConfiguredLabel", "Not Configured"))}</span>
        </div>
        <div style="display:flex;gap:6px">
          <button type="button" class="btn xs" id="v38-fw-test" ${_fwCfg ? "" : "disabled"}>🧪 ${esc(t("v31AzureTestBtn", "Test"))}</button>
          <button type="button" class="btn xs primary" id="v38-fw-save" ${_fwCfg ? "" : "disabled"}>💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
      </div>
      <p class="hint">${esc(t("v38FwHint", "Connect directly to OpenWrt (/ubus JSON-RPC), OPNsense (REST API Key/Secret), pfSense (REST API v1/v2), or VyOS (HTTPS /show API) for live version, interface, and gateway telemetry."))}</p>
      <label class="chk" style="margin:4px 0 8px"><input type="checkbox" id="v38-fw-en" ${active ? "checked" : ""} /><span>${esc(t("v38FwEnable", "Enable Router / Firewall API Telemetry"))}</span></label>
      <div class="v24-row">
        <select id="v38-fw-plat" style="width:170px">
          <option value="openwrt" ${plat === "openwrt" ? "selected" : ""}>OpenWrt (ubus)</option>
          <option value="opnsense" ${plat === "opnsense" ? "selected" : ""}>OPNsense (REST)</option>
          <option value="pfsense" ${plat === "pfsense" ? "selected" : ""}>pfSense (REST)</option>
          <option value="vyos" ${plat === "vyos" ? "selected" : ""}>VyOS (HTTPS API)</option>
        </select>
        <input id="v38-fw-host" type="text" placeholder="192.168.1.1" value="${esc(c.host || "")}" style="flex:1;min-width:140px" />
        <input id="v38-fw-port" type="number" min="1" max="65535" placeholder="${portPh}" value="${esc(c.host && c.port ? c.port : "")}" style="width:78px" />
        <label class="chk" style="margin:0"><input type="checkbox" id="v38-fw-https" ${c.https !== false ? "checked" : ""} /><span>HTTPS</span></label>
      </div>
      <div class="v24-row" style="margin-top:6px">
        <input id="v38-fw-user" type="text" placeholder="${esc(t("v38FwUserPh", "Username / API Key"))}" value="${esc(c.username || "")}" style="flex:1;min-width:150px" />
        <input id="v38-fw-sec" type="password" placeholder="${esc(c.hasSecret ? t("v31AzureSecretSavedPh", "Secret / Password (saved)") : t("v38FwSecPh", "Password / API Secret / VyOS Key"))}" style="flex:1.2;min-width:170px" />
      </div>
      <div class="hint" id="v38-fw-msg" style="margin-top:6px">${esc(_fwErr)}</div>
    `;
    card.querySelector("#v38-fw-https")?.addEventListener("change", (ev) => {
      const pEl = card.querySelector("#v38-fw-port");
      if (!pEl) return;
      const on = Boolean(ev.target.checked);
      pEl.placeholder = on ? "443" : "80";
      if (pEl.value === "80" && on) pEl.value = "443";
      else if (pEl.value === "443" && !on) pEl.value = "80";
    });
    const collect = () => {
      const useHttps = Boolean(card.querySelector("#v38-fw-https")?.checked);
      return {
        enabled: Boolean(card.querySelector("#v38-fw-en")?.checked),
        platform: card.querySelector("#v38-fw-plat")?.value || "openwrt",
        host: card.querySelector("#v38-fw-host")?.value?.trim() || "",
        port: Number(card.querySelector("#v38-fw-port")?.value || (useHttps ? 443 : 80)),
        https: useHttps,
        username: card.querySelector("#v38-fw-user")?.value?.trim() || "",
        secret: card.querySelector("#v38-fw-sec")?.value?.trim() || "",
      };
    };
    card.querySelector("#v38-fw-save")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v38-fw-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v38/fw/config", { method: "POST", headers: authHeaders(), body: JSON.stringify(collect()) });
        _fwCfg = res.config || _fwCfg;
        mountFwSettingsCard();
        const m2 = document.querySelector("#settings-v38-fw-card #v38-fw-msg");
        if (m2) m2.textContent = t("v24SavedOk", "✓ Saved.");
        refreshFwStats();
      } catch (e) {
        if (msg) msg.textContent = "❌ " + e.message;
      }
    });
    card.querySelector("#v38-fw-test")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v38-fw-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v38/fw/test", { method: "POST", headers: authHeaders(), body: JSON.stringify(collect()) });
        if (res.error) throw errorFrom(res, "");
        if (msg) msg.textContent = `✅ ${res.hostname || res.platform} (${res.version || "OK"}) · ${t("interfacesLabel", "Interfaces")}: ${(res.interfaces || []).length}`;
      } catch (e) {
        if (msg) msg.textContent = "❌ " + e.message;
      }
    });
  }

  function renderFwStatsCard(data) {
    const grid = document.getElementById("stats-grid");
    if (!grid) return;
    let card = document.getElementById("v38-fw-stats-card");
    if (!data || !data.enabled) {
      if (card) card.remove();
      return;
    }
    if (!card) {
      card = document.createElement("div");
      card.id = "v38-fw-stats-card";
      card.className = "stats-chart-card";
      grid.appendChild(card);
    }
    if (data.error) {
      card.innerHTML = `<div class="settings-card-head"><h3>🛡️ ${esc(t("v38FwTitle", "OpenWrt / OPNsense / pfSense / VyOS"))}</h3></div><p class="hint">❌ ${esc(errorText(data))}</p>`;
      return;
    }
    const ifRows = (data.interfaces || []).slice(0, 8).map((i) =>
      `<div style="display:flex;justify-content:space-between;font-size:11.5px;padding:3px 0;border-bottom:1px solid var(--border)">
        <span>${i.up == null ? "" : i.up ? "🟢" : "⚪"} <b>${esc(i.name)}</b> <span class="hint">${esc(i.proto || "")}</span></span>
        <code>${esc(i.ip || "—")}</code>
      </div>`
    ).join("");
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>🛡️ ${esc(data.hostname || data.platform)} <span class="badge ok">${esc(String(data.platform || "").toUpperCase())}</span></h3>
        <span class="hint">${esc(data.version || "")}</span>
      </div>
      ${data.memPct != null ? `<div class="hint" style="margin-bottom:6px">RAM: <b>${data.memPct}%</b>${data.load?.length ? ` · ${esc(t("loadWord", "Load"))}: <b>${data.load.join(" / ")}</b>` : ""}</div>` : ""}
      ${ifRows || `<div class="hint">—</div>`}
    `;
  }

  async function loadFwConfig() {
    _fwCfg = null;
    try {
      _fwCfg = (await fetchJson("/api/v38/fw/config")).config || {};
      _fwErr = "";
    } catch (e) { _fwErr = "❌ " + e.message; }
    mountFwSettingsCard();
  }

  async function refreshFwStats() {
    try {
      _fwData = await fetchJson("/api/v38/fw/status");
      renderFwStatsCard(_fwData);
    } catch (_) {}
  }

  function boot() {
    loadFwConfig();
    refreshFwStats();
    document.getElementById("tab-settings")?.addEventListener("click", loadFwConfig);
    document.getElementById("tab-stats")?.addEventListener("click", refreshFwStats);
    window.addEventListener("lanmap:signed-in", () => {
      loadFwConfig();
      refreshFwStats();
    });
    window.addEventListener("lanmap:langchange", () => {
      mountFwSettingsCard();
      if (_fwData) renderFwStatsCard(_fwData);
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
