/* LAN Map — Home Assistant Nedis Thermostat & Matter/mDNS Discovery
 * Exposes window.LanMapHA and integrates with window.LanMapApp.
 */
(() => {
  "use strict";

  let app = null;
  let initialized = false;
  let lastHaStatus = {};

  const byId = (id) => document.getElementById(id);

  function esc(s) {
    if (s === null || s === undefined) return "";
    if (app && typeof app.escapeHtml === "function") return app.escapeHtml(String(s));
    return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }

  function apiBase() {
    return app?.apiBase ? app.apiBase() : (location.protocol.startsWith("http") ? "" : "http://127.0.0.1:8765");
  }

  function authFetch(url, opts = {}) {
    return app?.authFetch ? app.authFetch(url, opts) : fetch(url, opts);
  }

  function showHaMsg(kind, text) {
    const el = byId("set-ha-msg");
    if (!el) return;
    if (!text) {
      el.className = "settings-msg hidden";
      el.textContent = "";
      return;
    }
    el.className = `settings-msg ${kind}`;
    el.textContent = window.LanMapI18n?.translateMsg?.(text) ?? text;
  }

  function applySettingsUi(settingsPayload) {
    const ha = settingsPayload?.homeAssistant;
    if (!ha || typeof ha !== "object") return;
    lastHaStatus = Object.assign({}, ha);

    const badge = byId("set-ha-badge");
    if (badge) {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      if (ha.connected) {
        badge.textContent = `${ha.locationName || t("ui.connectedLabel", "Connected")} (${ha.climateCount || 0} ${t("ui.climateWord", "climate")})`;
        badge.style.color = "var(--green)";
        badge.style.borderColor = "rgba(34,197,94,0.4)";
      } else if (ha.configured) {
        badge.textContent = t("ui.configuredLabel", "Configured");
        badge.style.color = "var(--green)";
        badge.style.borderColor = "rgba(34,197,94,0.4)";
        badge.style.background = "rgba(34,197,94,0.1)";
      } else {
        badge.textContent = t("ui.notConfiguredLabel", "Not Configured");
        badge.style.color = "var(--muted)";
        badge.style.borderColor = "var(--border)";
      }
    }

    const en = byId("set-ha-enabled");
    if (en) en.checked = Boolean(ha.enabled);
    const hostEl = byId("set-ha-host");
    if (hostEl && document.activeElement !== hostEl) hostEl.value = ha.host || "";
    const portEl = byId("set-ha-port");
    if (portEl && document.activeElement !== portEl) portEl.value = String(ha.port || 8123);
    const httpsEl = byId("set-ha-https");
    if (httpsEl) httpsEl.checked = Boolean(ha.https);
    if (byId("set-ha-autoscan")) byId("set-ha-autoscan").checked = Boolean(ha.autoSyncOnScan);
    const tokHint = byId("set-ha-token-hint");
    if (tokHint) {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      tokHint.textContent = ha.hasToken
        ? t("ui.haTokenSavedHint", "Long-Lived Access Token saved server-side (leave blank to keep).")
        : t("ui.haTokenNoneHint", "Paste a Home Assistant Long-Lived Access Token from your HA Profile page.");
    }
    const clearBtn = byId("btn-ha-clear-token");
    if (clearBtn) clearBtn.disabled = !ha.hasToken;
  }

  function gatherHaPayload(includeToken = true) {
    const p = {
      enabled: Boolean(byId("set-ha-enabled")?.checked),
      host: (byId("set-ha-host")?.value || "").trim(),
      port: Number(byId("set-ha-port")?.value) || 8123,
      https: Boolean(byId("set-ha-https")?.checked),
      autoSyncOnScan: Boolean(byId("set-ha-autoscan")?.checked)
    };
    const tok = (byId("set-ha-token")?.value || "").trim();
    if (includeToken && tok) p.token = tok;
    return p;
  }

  async function saveHaSettings() {
    showHaMsg("", "");
    try {
      const resp = await authFetch(`${apiBase()}/api/settings`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ homeAssistant: gatherHaPayload(true) })
      });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok) throw window.LanMapCore.errorFrom(res, resp.status);
      const tokEl = byId("set-ha-token");
      if (tokEl) tokEl.value = "";
      applySettingsUi(res);
      showHaMsg("ok", window.LanMapI18n?.t?.("ui.haSaved", "✓ Saved Home Assistant settings.") || "✓ Saved Home Assistant settings.");
    } catch (err) {
      showHaMsg("err", `${window.LanMapI18n?.t?.("ui.saveFailed", "Failed to save Home Assistant settings") || "Failed to save Home Assistant settings"}: ${err?.message || err}`);
    }
  }

  async function testHaConnection() {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    const btn = byId("btn-ha-test");
    if (btn) { btn.disabled = true; btn.textContent = t("ui.testingBtn", "⏳ Testing…"); }
    showHaMsg("info", t("ui.testingBtn", "⏳ Testing…"));
    try {
      const resp = await authFetch(`${apiBase()}/api/ha/test`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(gatherHaPayload(true))
      });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok) throw window.LanMapCore.errorFrom(res, resp.status);
      showHaMsg("ok", `✓ ${t("ui.connectedLabel", "Connected")}: ${res.locationName || "Home Assistant"} (v${res.version || "?"}) · ${res.climateCount || 0} ${t("ui.climateWord", "climate")} / ${res.totalEntities || 0} ${t("ui.entitiesWord", "entities")}`);
    } catch (err) {
      showHaMsg("err", `${t("ui.connFailedPrefix", "Connection failed")}: ${err.message}`);
    } finally {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      if (btn) { btn.disabled = false; btn.textContent = t("ui.haTestBtn", "🔌 Test HA"); }
    }
  }

  async function syncHa(fromToolbar = false) {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    const sBtn = byId("btn-ha-sync");
    const tBtn = byId("btn-ha-toolbar-sync");
    if (sBtn) { sBtn.disabled = true; sBtn.textContent = t("ui.syncingShort", "⏳ Syncing..."); }
    if (tBtn) { tBtn.disabled = true; tBtn.textContent = t("ui.haSyncingBtn", "⏳ Syncing HA..."); }
    if (fromToolbar) app?.flashBanner?.(t("ui.haSyncingBanner", "🏡 Syncing Home Assistant thermostats..."), 4000);
    else showHaMsg("info", t("ui.haFetchingClimate", "Fetching climate / thermostat entities from Home Assistant..."));
    try {
      const resp = await authFetch(`${apiBase()}/api/ha/sync`, { method: "POST" });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok) throw window.LanMapCore.errorFrom(res, resp.status);
      if (res.topology) {
        // take over the synced topology (the partial merge kept stale climate setpoints / hvac state)
        if (app?.applyLiveTopology) app.applyLiveTopology(res.topology);
        else app?.mergeServerSnapshot?.(res.topology, { version: res.version });
      }
      if (res.homeAssistant) applySettingsUi({ homeAssistant: res.homeAssistant });
      const sum = res.summary || {};
      const msg = t("ui.haSyncedSummary", "✓ Synced {total} HA climate device(s) (+{added} added, {updated} updated)")
        .replace("{total}", String(sum.total ?? 0))
        .replace("{added}", String(sum.added ?? 0))
        .replace("{updated}", String(sum.updated ?? 0));
      if (fromToolbar) app?.flashBanner?.(msg, 5000);
      else showHaMsg("ok", msg);
    } catch (err) {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      const errTxt = `${t("ui.haSyncFailed", "HA sync failed:")} ${err.message}`;
      if (fromToolbar) app?.flashBanner?.(`⚠ ${errTxt}`, 5000);
      else showHaMsg("err", errTxt);
    } finally {
      if (sBtn) { sBtn.disabled = false; sBtn.textContent = t("ui.haSyncThermostatsBtn", "🌡️ Sync Thermostats"); }
      if (tBtn) { tBtn.disabled = false; tBtn.textContent = t("ui.haSyncToolbarBtn", "🏡 Sync Home Assistant"); }
    }
  }

  async function clearHaNodes() {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    if (!confirm(t("ui.haConfirmClearNodes", "Remove all synced Home Assistant climate child nodes from the map?"))) return;
    try {
      const resp = await authFetch(`${apiBase()}/api/ha/clear-nodes`, { method: "POST" });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok) throw window.LanMapCore.errorFrom(res, resp.status);
      const d = app?.getData?.();
      if (d) {
        const haIds = new Set((d.nodes || []).filter((n) => n.haEntityId).map((n) => n.id));
        d.nodes = (d.nodes || []).filter((n) => !haIds.has(n.id));
        d.links = (d.links || []).filter((l) => !haIds.has(l.from) && !haIds.has(l.to));
        app?.saveData?.(false);
        app?.render?.();
        app?.renderInspector?.();
      }
      showHaMsg("ok", t("ui.haRemovedNodes", "✓ Removed {n} synced Home Assistant node(s).").replace("{n}", String(res.removedCount || 0)) + window.LanMapDirigera.syncOffNote(res, "set-ha-autoscan"));
    } catch (err) {
      showHaMsg("err", `${t("ui.removeNodesFailed", "Failed to remove nodes:")} ${err?.message || err}`);
    }
  }

  async function discoverMatterMdns() {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    const btn = byId("btn-ha-mdns");
    const out = byId("ha-mdns-results");
    if (btn) { btn.disabled = true; btn.textContent = t("ui.haMdnsScanningBtn", "⏳ Scanning mDNS..."); }
    try {
      const resp = await authFetch(`${apiBase()}/api/ha/mdns-discover`, { method: "POST" });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok) throw window.LanMapCore.errorFrom(res, resp.status);
      const devs = res.devices || [];
      if (out) {
        out.innerHTML = devs.length
          ? devs.map((d) => `<div class="merge-item-row"><div><b>${esc(d.kind)}</b> · <code>${esc(d.ip)}</code></div><div class="hint">${esc(d.name || "")}</div></div>`).join("")
          : `<div class="hint">${esc(t("ui.haMdnsEmpty", "No Matter / Thread border-router mDNS responses heard within 1.5s (requires Linux/Docker host network or local subnet multicast)."))}</div>`;
      }
    } catch (err) {
      if (out) out.innerHTML = `<div class="hint" style="color:var(--danger-text)">${esc(window.LanMapI18n?.translateMsg?.(err?.message || String(err)) || err?.message || err)}</div>`;
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = t("ui.haMdnsScanBtn", "📡 Matter / Thread mDNS Scan"); }
    }
  }

  function renderInspectorHaHtml(node) {
    const hc = node?.haClimate;
    if (!hc) return "";
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    return `<div class="kv-box">
      <div class="kv-row"><span>${esc(t("ui.haEntityLabel", "HA Entity"))}</span><span><code>${esc(node.haEntityId || "")}</code></span></div>
      <div class="kv-row"><span>${esc(t("ui.haClimateLabel", "Climate"))}</span><span style="font-weight:600;color:#38bdf8">${esc(window.LanMapHubState.text(hc.summary || hc.state || "—"))}</span></div>
      ${hc.hvacAction ? `<div class="kv-row"><span>${esc(t("ui.haHvacActionLabel", "HVAC Action"))}</span><span>${esc(window.LanMapHubState.text(hc.hvacAction))}</span></div>` : ""}
    </div>`;
  }

  function bindEvents() {
    byId("btn-ha-save")?.addEventListener("click", saveHaSettings);
    byId("btn-ha-test")?.addEventListener("click", testHaConnection);
    byId("btn-ha-sync")?.addEventListener("click", () => syncHa(false));
    byId("btn-ha-toolbar-sync")?.addEventListener("click", () => syncHa(true));
    byId("btn-ha-clear-nodes")?.addEventListener("click", clearHaNodes);
    byId("btn-ha-mdns")?.addEventListener("click", discoverMatterMdns);
    byId("btn-ha-publish")?.addEventListener("click", async () => {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      const btn = byId("btn-ha-publish");
      if (btn) btn.disabled = true;
      showHaMsg("info", t("ui.publishingHaSensors", "📡 Publishing Z9 sensors to Home Assistant…"));
      try {
        const resp = await authFetch(`${apiBase()}/api/ha/publish-sensors`, { method: "POST" });
        const res = await resp.json().catch(() => ({}));
        if (!resp.ok || !res.ok) throw window.LanMapCore.errorFrom(res, resp.status);
        const tpl = t("ui.publishedHaSensors", "📡 Published {n} Z9 sensor(s) to Home Assistant.");
        showHaMsg("ok", tpl.replace("{n}", String(res.published || 0)));
      } catch (err) {
        showHaMsg("err", `⚠ ${t("ui.publishHaFailed", "Publish failed")}: ${err.message}`);
      } finally {
        if (btn) btn.disabled = false;
      }
    });
    byId("btn-ha-clear-token")?.addEventListener("click", async () => {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      if (!confirm(t("ui.haConfirmClearToken", "Clear saved Home Assistant access token?"))) return;
      try {
        const resp = await authFetch(`${apiBase()}/api/settings`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ homeAssistant: { clearToken: true } })
        });
        const res = await resp.json().catch(() => ({}));
        if (!resp.ok || !res.ok) throw window.LanMapCore.errorFrom(res, resp.status);
        applySettingsUi(res);
        showHaMsg("ok", t("ui.shKeyCleared", "The saved key was removed."));
      } catch (err) {
        showHaMsg("err", err.message);
      }
    });
  }

  function init(appBridge) {
    app = appBridge;
    if (!initialized) {
      initialized = true;
      bindEvents();
    }
  }

  window.LanMapHA = {
    init,
    applySettingsUi,
    refreshBadge: () => { if (lastHaStatus) applySettingsUi({ homeAssistant: lastHaStatus }); },
    renderInspectorHaHtml,
    syncNow: () => syncHa(true)
  };
})();
