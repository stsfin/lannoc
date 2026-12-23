/**
 * Philips Hue Bridge Integration (`window.LanMapHue`)
 * - Auto-discovery + physical Link-button pairing
 * - CLIP API v2 Zigbee device discovery, reachability, & battery tracking
 * - Map node sync, SVG badges, & Inspector panels
 */
(() => {
  "use strict";

  const SVG_NS = "http://www.w3.org/2000/svg";

  const DEVICE_TYPE_ICON = {
    light: "💡",
    outlet: "🔌",
    controller: "🎛️",
    motionsensor: "👁️",
    environmentsensor: "🌡️",
    openclosesensor: "🚪",
    bridge: "🏠",
    sensor: "📡"
  };

  let app = null;
  let initialized = false;
  let lastHueCfg = null;

  const byId = (id) => document.getElementById(id);

  function esc(s) {
    if (s === null || s === undefined) return "";
    if (app && typeof app.escapeHtml === "function") return app.escapeHtml(String(s));
    return String(s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function apiUrl(path) {
    const base = app && typeof app.apiBase === "function"
      ? app.apiBase()
      : (location.protocol.startsWith("http") ? "" : "http://127.0.0.1:8765");
    return `${base}${path}`;
  }

  function showMsg(kind, text) {
    const el = byId("set-hue-msg");
    if (!el) return;
    el.classList.remove("ok", "err", "info", "hidden");
    if (!text) {
      el.textContent = "";
      el.classList.add("hidden");
      return;
    }
    el.classList.add(kind === "ok" || kind === "err" || kind === "info" ? kind : "info");
    const trText = window.LanMapI18n?.translateMsg?.(text) ?? text;
    el.textContent = trText;
    if (kind === "ok" || kind === "err") {
      app?.flashBanner?.(kind === "err" ? `⚠ ${trText}` : trText, 6000);
    }
    try { el.scrollIntoView({ behavior: "smooth", block: "nearest" }); } catch {}
  }

  function guardAdminWrite(actionLabel) {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    if (app?.isReadOnly?.()) {
      if (window.LanMapPro?.isLocked?.()) {
        window.LanMapPro.openPinModal?.(t("ui.unlockAdminPinTo", "Unlock Admin PIN to {action}.").replace("{action}", actionLabel));
      } else {
        app?.flashBanner?.(t("ui.readOnlySwitchAdminTo", "Read-Only mode active — switch to Admin mode to {action}.").replace("{action}", actionLabel), 3500);
      }
      return false;
    }
    return true;
  }

  function inferBridgeIpFromMap() {
    const nodes = app?.getData?.()?.nodes || [];
    const hueNode = nodes.find(n =>
      n && (n.hue || /hue|signify/i.test(`${n.label || ""} ${n.vendor || ""}`))
    );
    if (hueNode && Array.isArray(hueNode.ips) && hueNode.ips[0]) return String(hueNode.ips[0]);
    return "";
  }

  function deviceEmoji(typeStr, devTypeStr) {
    const keys = [devTypeStr, typeStr].map(v => String(v || "").trim().toLowerCase());
    for (const k of keys) {
      if (DEVICE_TYPE_ICON[k]) return DEVICE_TYPE_ICON[k];
      const flat = k.replace(/[^a-z]/g, "");
      if (DEVICE_TYPE_ICON[flat]) return DEVICE_TYPE_ICON[flat];
    }
    return "💡";
  }

  function updateBadge(h) {
    const badge = byId("set-hue-badge");
    if (!badge) return;
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    badge.className = "badge";
    if (!h) {
      badge.textContent = t("ui.notPaired", "Not Paired");
      return;
    }
    if (!h.enabled) {
      badge.textContent = t("ui.disabled", "Disabled");
      return;
    }
    if (h.connected) {
      badge.classList.add("ok");
      badge.textContent = `${t("ui.connected", "Connected")} (${h.reachableDevices || 0}/${h.totalDevices || 0})`;
    } else if (h.configured) {
      badge.classList.add(h.lastError ? "err" : "ok");
      badge.textContent = h.lastError ? t("ui.errorLabel", "Error") : t("ui.pairedWord", "Paired");
    } else {
      badge.textContent = t("ui.notPaired", "Not Paired");
    }
  }

  function onSettingsLoaded(res) {
    const h = res?.hue;
    lastHueCfg = h || null;
    updateBadge(h);

    const enabledEl = byId("set-hue-enabled");
    const hostEl = byId("set-hue-host");
    const portEl = byId("set-hue-port");
    const keyEl = byId("set-hue-key");
    const keyHint = byId("set-hue-key-hint");
    const clearKeyBtn = byId("btn-hue-clear-key");
    const syncMapEl = byId("set-hue-sync-map");
    const autoScanEl = byId("set-hue-autoscan");

    if (enabledEl) enabledEl.checked = h ? h.enabled !== false : true;
    if (hostEl) {
      hostEl.value = (h && h.host) ? h.host : inferBridgeIpFromMap();
    }
    if (portEl) portEl.value = String((h && h.port) ? h.port : 443);
    if (keyEl) keyEl.value = "";
    if (syncMapEl) syncMapEl.checked = h ? h.syncToMap !== false : true;
    if (autoScanEl) autoScanEl.checked = h ? h.autoSyncOnScan !== false : true;

    const hasKey = Boolean(h && h.hasAppKey);
    if (clearKeyBtn) clearKeyBtn.disabled = !hasKey;
    if (keyHint) {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      if (hasKey) {
        const fw = h.firmwareVersion ? ` · FW ${h.firmwareVersion}` : "";
        const last = h.lastSyncAt ? ` · ${t("ui.lastSyncLabel", "Last sync")} ${String(h.lastSyncAt).slice(11, 19)}` : "";
        keyHint.textContent = `${t("ui.hueKeySavedHint", "Application key saved")} (${h.hubName || "Philips Hue Bridge"}${fw}${last}). ${t("ui.hueLeaveBlankHint", "Leave blank to keep existing key.")}`;
      } else {
        keyHint.textContent = t("ui.hueNoKeyHint", "No Philips Hue application key saved yet — press the round Link button on the Bridge and click Pair.");
      }
    }
  }

  function readFormPayload() {
    const host = (byId("set-hue-host")?.value || "").trim();
    const port = Number(byId("set-hue-port")?.value || 443) || 443;
    const enabled = Boolean(byId("set-hue-enabled")?.checked);
    const syncToMap = Boolean(byId("set-hue-sync-map")?.checked);
    const autoSyncOnScan = Boolean(byId("set-hue-autoscan")?.checked);
    const appKey = (byId("set-hue-key")?.value || "").trim();
    const out = { enabled, host, port, syncToMap, autoSyncOnScan };
    if (appKey) out.appKey = appKey;
    return out;
  }

  async function apiJson(path, method = "GET", bodyObj = undefined) {
    const headers = {};
    if (bodyObj !== undefined) headers["Content-Type"] = "application/json";
    if (window.LanMapPro?.getAuthHeaders) {
      Object.assign(headers, window.LanMapPro.getAuthHeaders());
    }
    const resp = await fetch(apiUrl(path), {
      method,
      headers,
      body: bodyObj !== undefined ? JSON.stringify(bodyObj) : undefined
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok || data.ok === false) {
      throw window.LanMapCore.errorFrom(data, resp.status);
    }
    return data;
  }

  async function handleDiscover() {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    showMsg("info", t("ui.shHueSearch", "Looking for a Hue Bridge…"));
    try {
      const res = await apiJson("/api/hue/discover", "POST", {});
      const bridges = Array.isArray(res.bridges) ? res.bridges : [];
      if (bridges.length > 0 && bridges[0].host) {
        const hostEl = byId("set-hue-host");
        const portEl = byId("set-hue-port");
        if (hostEl) hostEl.value = bridges[0].host;
        if (portEl && bridges[0].port) portEl.value = String(bridges[0].port);
        showMsg("ok", t("ui.shHueFound", "Found a Hue Bridge at {ip}.").replace("{ip}", bridges[0].host));
      } else {
        const inferred = inferBridgeIpFromMap();
        if (inferred) {
          const hostEl = byId("set-hue-host");
          if (hostEl && !hostEl.value.trim()) hostEl.value = inferred;
          showMsg("info", t("ui.shHueGuess", "No Bridge answered. {ip} was filled in from the map.").replace("{ip}", inferred));
        } else {
          showMsg("info", t("ui.shHueNone", "No Hue Bridge was found. Type its IP address."));
        }
      }
    } catch (err) {
      showMsg("err", err.message || String(err));
    }
  }

  async function handlePair() {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    if (!guardAdminWrite(t("ui.hueActionPair", "pair Philips Hue Bridge"))) return;
    const host = (byId("set-hue-host")?.value || "").trim();
    const port = Number(byId("set-hue-port")?.value || 443) || 443;
    if (!host) {
      showMsg("err", t("ui.hueEnterIpFirst", "Enter the Philips Hue Bridge IP address first (or click Discover)."));
      return;
    }
    showMsg("info", t("ui.huePairingMsg", "Pairing with Philips Hue Bridge at {host}:{port}…").replace("{host}", host).replace("{port}", String(port)));
    try {
      const res = await apiJson("/api/hue/pair", "POST", { host, port });
      showMsg("ok", t("ui.huePairedSummary", "Paired with {hub} ({reach}/{tot} reachable).")
        .replace("{hub}", res.hubName || "Philips Hue Bridge")
        .replace("{reach}", String(res.reachableDevices || 0))
        .replace("{tot}", String(res.totalDevices || 0)));
      if (app?.refreshSettings) await app.refreshSettings();
    } catch (err) {
      showMsg("err", err.message || String(err));
    }
  }

  async function handleSave() {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    if (!guardAdminWrite(t("ui.hueActionSave", "save Philips Hue settings"))) return;
    const payload = readFormPayload();
    showMsg("info", t("ui.savingBtn", "Saving Philips Hue settings…"));
    try {
      const res = await apiJson("/api/settings", "POST", { hue: payload });
      onSettingsLoaded(res);
      showMsg("ok", t("ui.hueSaved", "Philips Hue settings saved."));
    } catch (err) {
      showMsg("err", err.message || String(err));
    }
  }

  async function handleClearKey() {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    if (!guardAdminWrite(t("ui.hueActionClearKey", "clear Philips Hue application key"))) return;
    showMsg("info", t("ui.hueClearingKey", "Clearing Philips Hue application key…"));
    try {
      const res = await apiJson("/api/settings", "POST", { hue: { clearAppKey: true } });
      onSettingsLoaded(res);
      showMsg("ok", t("ui.hueKeyCleared", "Philips Hue application key cleared."));
    } catch (err) {
      showMsg("err", err.message || String(err));
    }
  }

  async function handleTest() {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    const payload = readFormPayload();
    showMsg("info", t("ui.testingBtn", "⏳ Testing…"));
    try {
      const res = await apiJson("/api/hue/test", "POST", { hue: payload });
      showMsg("ok", `${t("ui.hueConnected", "Connected to")} ${res.hubName || "Philips Hue Bridge"} (${res.reachableDevices}/${res.totalDevices} ${t("ui.reachableWord", "reachable")}${res.firmwareVersion ? `, FW ${res.firmwareVersion}` : ""}).`);
    } catch (err) {
      showMsg("err", err.message || String(err));
    }
  }

  async function handleSync(fromToolbar = false) {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    if (!guardAdminWrite(t("ui.hueActionSync", "sync Philips Hue devices"))) return;
    if (fromToolbar) app?.flashBanner?.(t("ui.hueSyncingBanner", "💡 Syncing Philips Hue devices…"), 4000);
    else showMsg("info", t("ui.hueSyncingMsg", "Syncing Philips Hue Zigbee devices…"));
    try {
      const res = await apiJson("/api/hue/sync", "POST", {});
      if (res.topology && app?.applyLiveTopology) {
        app.applyLiveTopology(res.topology);
      }
      const msg = t("ui.hueSyncedSummary", "Synced {reach}/{tot} Hue devices (+{added} added, {updated} updated).")
        .replace("{reach}", String(res.reachableDevices))
        .replace("{tot}", String(res.totalDevices))
        .replace("{added}", String(res.addedCount))
        .replace("{updated}", String(res.updatedCount));
      if (fromToolbar) app?.flashBanner?.(`💡 ${msg}`, 5000);
      else showMsg("ok", msg);
      if (app?.refreshSettings) await app.refreshSettings();
    } catch (err) {
      const errMsg = err.message || String(err);
      if (fromToolbar) app?.flashBanner?.(`${t("ui.hueSyncPrefix", "⚠ Hue sync:")} ${errMsg}`, 6000);
      else showMsg("err", errMsg);
    }
  }

  async function handleClearNodes() {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    if (!guardAdminWrite(t("ui.hueActionClearNodes", "remove synced Philips Hue nodes"))) return;
    showMsg("info", t("ui.hueRemovingNodes", "Removing synced Philips Hue sub-devices…"));
    try {
      const res = await apiJson("/api/hue/clear-nodes", "POST", {});
      if (res.topology && app?.applyLiveTopology) {
        app.applyLiveTopology(res.topology);
      }
      showMsg("ok", t("ui.hueRemovedNodes", "Removed {n} synced Philips Hue sub-device(s).").replace("{n}", String(res.removedCount || 0)) + window.LanMapDirigera.syncOffNote(res, "set-hue-sync-map"));
    } catch (err) {
      showMsg("err", err.message || String(err));
    }
  }

  function renderNodeHueBadges(node, gEl, cw, ch) {
    if (!node || !gEl) return;
    if (node.hue && typeof node.hue === "object") {
      const tot = Number(node.hue.totalDevices || 0);
      const reach = Number(node.hue.reachableDevices || 0);
      const pill = document.createElementNS(SVG_NS, "text");
      pill.setAttribute("x", String(cw - 8));
      pill.setAttribute("y", String(ch - 8));
      pill.setAttribute("text-anchor", "end");
      pill.setAttribute("font-size", "9.5");
      pill.setAttribute("fill", "#fbbf24");
      pill.textContent = `💡 ${reach}/${tot}`;
      gEl.appendChild(pill);
    }
  }

  function renderInspectorHueHtml(node) {
    if (!node) return "";
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    if (node.hue && typeof node.hue === "object") {
      const h = node.hue;
      const devs = Array.isArray(h.devices) ? h.devices : [];
      const rows = devs.slice(0, 30).map(d => {
        const ico = deviceEmoji(d.type, d.deviceType);
        const stDot = d.reachable !== false ? "🟢" : "🔴";
        const batt = d.batteryPct !== null && d.batteryPct !== undefined ? ` · 🔋${d.batteryPct}%` : "";
        return `<div style="display:flex;justify-content:space-between;gap:6px;padding:3px 0;border-bottom:1px solid rgba(148,163,184,0.12);font-size:11px">
          <span>${ico} <b>${esc(d.name)}</b>${d.room ? ` <span class="hint">(${esc(d.room)})</span>` : ""}</span>
          <span>${stDot} ${esc(window.LanMapHubState.text(d.stateSummary))}${batt}</span>
        </div>`;
      }).join("");
      const more = devs.length > 30 ? `<div class="hint" style="margin-top:4px">${esc(t("ui.moreDevices", "+{n} more devices").replace("{n}", String(devs.length - 30)))}</div>` : "";
      return `
        <div class="insp-section">
          <h3>${esc(t("ui.hueBridgeTitle", "💡 Philips Hue Bridge"))}</h3>
          <div class="insp-kv">
            <div><span>${esc(t("ui.hubWord", "Hub"))}</span><b>${esc(h.hubName || "Philips Hue Bridge")}</b></div>
            <div><span>${esc(t("ui.modelFwLabel", "Model / FW"))}</span><b>${esc(h.model || "Hue Bridge")}${h.firmwareVersion ? ` · ${esc(h.firmwareVersion)}` : ""}</b></div>
            <div><span>${esc(t("ui.devicesWord", "Devices"))}</span><b>${esc(h.reachableDevices)}/${esc(h.totalDevices)} ${esc(t("ui.reachableWord", "reachable"))}</b></div>
            ${h.syncedAt ? `<div><span>${esc(t("ui.syncedWord", "Synced"))}</span><b>${esc(String(h.syncedAt).slice(11, 19))}</b></div>` : ""}
          </div>
          <div style="margin-top:8px;max-height:200px;overflow:auto">${rows || `<span class="hint">${esc(t("ui.noDevicesReported", "No devices reported."))}</span>`}</div>
          ${more}
        </div>
      `;
    }
    if (node.hueId) {
      const m = node.hueMeta || {};
      return `
        <div class="insp-section">
          <h3>${esc(t("ui.hueDeviceTitle", "💡 Philips Hue Device"))}</h3>
          <div class="insp-kv">
            <div><span>${esc(t("ui.protocolLabel", "Protocol"))}</span><b>Zigbee (Philips Hue)</b></div>
            ${m.deviceType ? `<div><span>${esc(t("ui.productLabel", "Product"))}</span><b>${esc(m.deviceType)}</b></div>` : ""}
            ${m.model ? `<div><span>${esc(t("ui.modelIdLabel", "Model ID"))}</span><b>${esc(m.model)}</b></div>` : ""}
            ${m.stateSummary ? `<div><span>${esc(t("ui.stateLabel", "State"))}</span><b>${esc(window.LanMapHubState.text(m.stateSummary))}</b></div>` : ""}
            ${m.firmwareVersion ? `<div><span>${esc(t("ui.firmwareLabel", "Firmware"))}</span><b>${esc(m.firmwareVersion)}</b></div>` : ""}
            ${node.batteryPct !== undefined && node.batteryPct !== null ? `<div><span>${esc(t("ui.batteryLabel", "Battery"))}</span><b>🔋 ${esc(node.batteryPct)}%</b></div>` : ""}
            ${m.mac ? `<div><span>${esc(t("ui.zigbeeMacLabel", "Zigbee MAC"))}</span><b><code>${esc(m.mac)}</code></b></div>` : ""}
          </div>
        </div>
      `;
    }
    return "";
  }

  function init(appCtx) {
    app = appCtx || null;
    if (initialized) return;
    initialized = true;

    byId("btn-hue-discover")?.addEventListener("click", handleDiscover);
    byId("btn-hue-pair")?.addEventListener("click", handlePair);
    byId("btn-hue-save")?.addEventListener("click", handleSave);
    byId("btn-hue-test")?.addEventListener("click", handleTest);
    byId("btn-hue-sync")?.addEventListener("click", () => handleSync(false));
    byId("btn-hue-toolbar-sync")?.addEventListener("click", () => handleSync(true));
    byId("btn-hue-clear-nodes")?.addEventListener("click", handleClearNodes);
    byId("btn-hue-clear-key")?.addEventListener("click", handleClearKey);
  }

  window.LanMapHue = {
    init,
    onSettingsLoaded,
    refreshBadge: () => { if (lastHueCfg) updateBadge(lastHueCfg); },
    deviceEmoji,
    renderNodeHueBadges,
    renderInspectorHueHtml,
    getConfig: () => lastHueCfg
  };
})();
