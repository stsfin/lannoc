/**
 * IKEA DIRIGERA Smart Home Hub Integration (`window.LanMapDirigera`)
 * - 2-step OAuth2 PKCE + physical hub button pairing
 * - Zigbee / Matter device discovery, reachability, & battery tracking
 * - Map node sync, Hide Zigbee toggle, SVG badges, & Inspector panels
 */
(() => {
  "use strict";

  const HIDE_ZIGBEE_KEY = "lanmap_hide_zigbee_v1";
  const SVG_NS = "http://www.w3.org/2000/svg";

  const DEVICE_TYPE_ICON = {
    light: "💡",
    outlet: "🔌",
    controller: "🎛️",
    soundcontroller: "🎛️",
    "sound-controller": "🎛️",
    lightcontroller: "🎛️",
    "light-controller": "🎛️",
    shortcutbutton: "🔘",
    motionsensor: "👁️",
    "motion-sensor": "👁️",
    environmentsensor: "🌡️",
    "environment-sensor": "🌡️",
    openclosesensor: "🚪",
    watersensor: "💧",
    blinds: "🪟",
    blind: "🪟",
    airpurifier: "🌬️",
    "air-purifier": "🌬️",
    speaker: "🔊",
    repeater: "📡",
    gateway: "🏠"
  };

  let app = null;
  let initialized = false;
  let lastDirigeraCfg = null;
  let hideZigbee = false;
  try {
    hideZigbee = localStorage.getItem(HIDE_ZIGBEE_KEY) === "true";
  } catch {
    hideZigbee = false;
  }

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
    const el = byId("set-dirigera-msg");
    if (!el) return;
    el.classList.remove("ok", "err", "info", "hidden");
    if (!text) {
      el.textContent = "";
      el.classList.add("hidden");
      return;
    }
    el.classList.add(kind === "ok" || kind === "err" || kind === "info" ? kind : "info");
    el.textContent = text;
    if (kind === "ok" || kind === "err") {
      app?.flashBanner?.(kind === "err" ? `⚠ ${text}` : text, 6000);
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

  function inferHubIpFromMap() {
    const nodes = app?.getData?.()?.nodes || [];
    // (an "iot-174" node id from one demo map used to count as the hub here)
    const byExact = nodes.find(n => n && n.dirigera);
    if (byExact && Array.isArray(byExact.ips) && byExact.ips[0]) return String(byExact.ips[0]);
    const ikeaNode = nodes.find(n =>
      n && n.category === "smarthome" && /ikea|dirigera/i.test(`${n.label || ""} ${n.vendor || ""}`)
    );
    if (ikeaNode && Array.isArray(ikeaNode.ips) && ikeaNode.ips[0]) return String(ikeaNode.ips[0]);
    return "";
  }

  function deviceEmoji(typeStr, devTypeStr) {
    const keys = [devTypeStr, typeStr].map(v => String(v || "").trim().toLowerCase());
    for (const k of keys) {
      if (DEVICE_TYPE_ICON[k]) return DEVICE_TYPE_ICON[k];
      const flat = k.replace(/[^a-z]/g, "");
      if (DEVICE_TYPE_ICON[flat]) return DEVICE_TYPE_ICON[flat];
    }
    return "🧩";
  }

  function isZigbeeHidden() {
    return false;
  }

  function updateZigbeeToggleBtn() {
    const btn = byId("btn-toggle-zigbee");
    if (!btn) return;
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    btn.classList.toggle("active", hideZigbee);
    btn.textContent = hideZigbee ? t("ui.showZigbeeBtn", "Show Zigbee") : t("ui.hideZigbeeBtn", "Hide Zigbee");
  }

  function toggleHideZigbee(force) {
    const next = typeof force === "boolean" ? force : !hideZigbee;
    hideZigbee = Boolean(next);
    try {
      localStorage.setItem(HIDE_ZIGBEE_KEY, hideZigbee ? "true" : "false");
    } catch {
      // Ignore storage errors
    }
    updateZigbeeToggleBtn();
    app?.render?.();
    return hideZigbee;
  }

  function setStatusBadge(cfg) {
    const badge = byId("set-dirigera-badge");
    if (!badge) return;
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    if (!cfg || !cfg.configured) {
      badge.textContent = t("ui.notPaired", "Not Paired");
      badge.style.color = "var(--muted)";
      badge.style.borderColor = "var(--border)";
      badge.style.background = "var(--surface)";
      return;
    }
    if (cfg.connected) {
      const cntTxt = cfg.totalDevices ? ` · ${cfg.reachableDevices ?? 0}/${cfg.totalDevices} ${t("ui.reachableWord", "reachable")}` : "";
      badge.textContent = `${t("ui.connected", "Connected")}${cntTxt}`;
      badge.style.color = "var(--green)";
      badge.style.borderColor = "rgba(34,197,94,0.4)";
      badge.style.background = "rgba(34,197,94,0.1)";
    } else if (cfg.lastError) {
      badge.textContent = t("ui.syncError", "Sync Error");
      badge.style.color = "var(--red)";
      badge.style.borderColor = "rgba(239,68,68,0.4)";
      badge.style.background = "rgba(239,68,68,0.1)";
    } else {
      badge.textContent = t("ui.pairedWord", "Paired");
      badge.style.color = "var(--green)";
      badge.style.borderColor = "rgba(34,197,94,0.4)";
      badge.style.background = "rgba(34,197,94,0.1)";
    }
  }

  function applySettingsToUi(cfg) {
    if (!cfg || typeof cfg !== "object") return;
    lastDirigeraCfg = cfg;
    setStatusBadge(cfg);

    const enChk = byId("set-dirigera-enabled");
    if (enChk) enChk.checked = cfg.enabled !== false;

    const hostEl = byId("set-dirigera-host");
    if (hostEl) {
      hostEl.value = cfg.host || hostEl.value || inferHubIpFromMap();
    }

    const portEl = byId("set-dirigera-port");
    if (portEl) portEl.value = String(cfg.port || 8443);

    const tokEl = byId("set-dirigera-token");
    const clrTokBtn = byId("btn-dirigera-clear-token");
    const tokHint = byId("set-dirigera-token-hint");
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    if (tokEl) {
      tokEl.value = "";
      tokEl.placeholder = cfg.hasToken
        ? t("ui.dirigeraTokenPh", "•••••••• (saved locally; leave blank or pair via button)")
        : t("ui.dirigeraTokenNewPh", "Generated via pairing or paste existing Bearer token");
    }
    if (clrTokBtn) clrTokBtn.disabled = !cfg.hasToken;
    if (tokHint) {
      tokHint.textContent = cfg.hasToken
        ? t("ui.dirigeraTokenSaved", "Access token saved locally on server (hidden). Pair again or paste a token to replace.")
        : t("textMap.No DIRIGERA token saved yet — use Start Pairing or paste an existing token.", "No DIRIGERA token saved yet — use Start Pairing or paste an existing token.");
    }

    const syncMapChk = byId("set-dirigera-sync-map");
    if (syncMapChk) syncMapChk.checked = cfg.syncToMap !== false;

    const autoScanChk = byId("set-dirigera-autoscan");
    if (autoScanChk) autoScanChk.checked = cfg.autoSyncOnScan !== false;

    const toolbarBtn = byId("btn-dirigera-toolbar-sync");
    if (toolbarBtn) {
      toolbarBtn.title = cfg.configured
        ? t("ui.dirigeraToolbarSynced", "Sync IKEA DIRIGERA ({host}{suffix})")
            .replace("{host}", cfg.host || "")
            .replace("{suffix}", cfg.lastSyncAt ? ` · ${t("ui.syncedLower", "synced")}` : "")
        : t("ui.dirigeraToolbarUnconf", "Configure & pair IKEA DIRIGERA hub in Settings");
    }
  }

  function onSettingsLoaded(res) {
    if (res && res.dirigera) {
      applySettingsToUi(res.dirigera);
    } else if (!lastDirigeraCfg) {
      const hostEl = byId("set-dirigera-host");
      if (hostEl && !hostEl.value) hostEl.value = inferHubIpFromMap();
    }
  }

  function readFormConfig(includeToken = true) {
    const enabled = Boolean(byId("set-dirigera-enabled")?.checked);
    const host = (byId("set-dirigera-host")?.value || "").trim();
    const port = parseInt(byId("set-dirigera-port")?.value || "8443", 10) || 8443;
    const syncToMap = Boolean(byId("set-dirigera-sync-map")?.checked);
    const autoSyncOnScan = Boolean(byId("set-dirigera-autoscan")?.checked);
    const token = includeToken ? (byId("set-dirigera-token")?.value || "").trim() : "";

    const out = { enabled, host, port, syncToMap, autoSyncOnScan };
    if (token) out.token = token;
    return out;
  }

  async function refreshSettingsFromServer() {
    try {
      const resp = await fetch(apiUrl("/api/settings"));
      if (!resp.ok) return;
      const res = await resp.json().catch(() => null);
      if (res && res.ok && res.dirigera) applySettingsToUi(res.dirigera);
    } catch {
      // Ignore background refresh failure
    }
  }

  async function startPairing() {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    if (!guardAdminWrite(t("ui.dirigeraActionPair", "pair IKEA DIRIGERA"))) return;
    showMsg("", "");
    const btn = byId("btn-dirigera-pair-start");
    const completeBtn = byId("btn-dirigera-pair-complete");
    const promptBox = byId("dirigera-pair-prompt");
    const host = (byId("set-dirigera-host")?.value || "").trim() || inferHubIpFromMap();
    const port = parseInt(byId("set-dirigera-port")?.value || "8443", 10) || 8443;

    if (btn) {
      btn.disabled = true;
      btn.textContent = t("ui.connectingHubBtn", "⏳ Connecting to Hub…");
    }
    try {
      const resp = await fetch(apiUrl("/api/dirigera/pair/start"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ host, port })
      });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok) throw new Error(res.error || `HTTP ${resp.status}`);

      if (promptBox) promptBox.classList.remove("hidden");
      if (completeBtn) completeBtn.disabled = false;
      showMsg("info", t("ui.dirigeraPairStartOk", "Pairing initiated with {host}:{port} — press the bottom action button on the DIRIGERA hub, then click Complete Pairing.")
        .replace("{host}", String(res.host || host))
        .replace("{port}", String(res.port || port)));
    } catch (err) {
      if (promptBox) promptBox.classList.add("hidden");
      showMsg("err", `${t("ui.dirigeraPairStartErr", "Pairing start failed:")} ${err.message}`);
    } finally {
      if (btn) {
        btn.disabled = false;
        btn.textContent = t("ui.dirigeraStartPairBtn", "🔗 1. Start Pairing");
      }
    }
  }

  async function completePairing() {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    if (!guardAdminWrite(t("ui.dirigeraActionComplete", "complete DIRIGERA pairing"))) return;
    showMsg("", "");
    const btn = byId("btn-dirigera-pair-complete");
    const promptBox = byId("dirigera-pair-prompt");
    if (btn) {
      btn.disabled = true;
      btn.textContent = t("ui.exchangingTokenBtn", "⏳ Exchanging Token…");
    }
    if (promptBox) {
      promptBox.classList.remove("hidden");
      promptBox.innerHTML = `<div><b>${esc(t("ui.dirigeraExchangingBox", "⏳ Exchanging OAuth2 PKCE token with DIRIGERA hub…"))}</b></div>`;
    }
    try {
      const resp = await fetch(apiUrl("/api/dirigera/pair/complete"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: "LanMap" })
      });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok) throw new Error(res.error || `HTTP ${resp.status}`);

      if (promptBox) promptBox.classList.add("hidden");
      await refreshSettingsFromServer();
      const cntTxt = res.totalDevices != null
        ? " " + t("ui.dirigeraFoundCount", "Found {tot} devices ({reach} reachable).").replace("{tot}", String(res.totalDevices)).replace("{reach}", String(res.reachableDevices ?? 0))
        : "";
      showMsg("ok", `${t("ui.dirigeraPairedOk", "✓ Paired with {hub}!").replace("{hub}", res.hubName || "DIRIGERA Hub")}${cntTxt}`);
      if (byId("set-dirigera-sync-map")?.checked) {
        await syncNow(false);
      }
    } catch (err) {
      if (promptBox) {
        promptBox.classList.remove("hidden");
        const step2Fail = t("ui.dirigeraPairStep2Fail", "⚠ Pairing step 2 failed:");
        const step2Hint = t("ui.dirigeraPairStep2Hint", "Press the physical button on the bottom of the DIRIGERA hub (wait for the light ring), then click ✅ 2. Complete Pairing again.");
        const errTr = window.LanMapI18n?.translateMsg?.(err.message) || err.message;
        promptBox.innerHTML = `<div style="color:var(--red)"><b>${esc(step2Fail)}</b> ${esc(errTr)}</div><div class="hint" style="margin-top:4px">${esc(step2Hint)}</div>`;
      }
      showMsg("err", err.message);
    } finally {
      if (btn) {
        btn.disabled = false;
        btn.textContent = t("ui.dirigeraCompletePairBtn", "✅ 2. Complete Pairing");
      }
    }
  }

  async function saveSettings() {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    if (!guardAdminWrite(t("ui.dirigeraActionSave", "save DIRIGERA settings"))) return;
    showMsg("", "");
    const btn = byId("btn-dirigera-save");
    if (btn) {
      btn.disabled = true;
      btn.textContent = t("ui.savingShort", "⏳ Saving…");
    }
    try {
      const dirigera = readFormConfig(true);
      const resp = await fetch(apiUrl("/api/settings"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ dirigera })
      });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok) throw new Error(res.error || `HTTP ${resp.status}`);
      if (res.dirigera) applySettingsToUi(res.dirigera);
      showMsg("ok", t("ui.dirigeraSettingsSaved", "✓ IKEA DIRIGERA settings saved."));
    } catch (err) {
      showMsg("err", `${t("ui.dirigeraSaveFailed", "Failed to save DIRIGERA settings:")} ${err.message}`);
    } finally {
      if (btn) {
        btn.disabled = false;
        btn.textContent = t("ui.saveSettingsBtn", "💾 Save Settings");
      }
    }
  }

  async function clearToken() {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    if (!guardAdminWrite(t("ui.dirigeraActionClearTok", "clear DIRIGERA token"))) return;
    if (!confirm(t("ui.dirigeraConfirmClearTok", "Clear the saved IKEA DIRIGERA access token from server settings?"))) return;
    showMsg("", "");
    try {
      const resp = await fetch(apiUrl("/api/settings"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ dirigera: { clearToken: true } })
      });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok) throw new Error(res.error || `HTTP ${resp.status}`);
      if (res.dirigera) applySettingsToUi(res.dirigera);
      showMsg("ok", t("ui.dirigeraTokCleared", "✓ Saved DIRIGERA access token cleared."));
    } catch (err) {
      showMsg("err", `${t("ui.clearTokenFailed", "Failed to clear token:")} ${err.message}`);
    }
  }

  async function testConnection() {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    if (!guardAdminWrite(t("ui.dirigeraActionTest", "test DIRIGERA connection"))) return;
    showMsg("", "");
    const btn = byId("btn-dirigera-test");
    if (btn) {
      btn.disabled = true;
      btn.textContent = t("ui.testingBtn", "⏳ Testing…");
    }
    try {
      const payload = readFormConfig(true);
      const resp = await fetch(apiUrl("/api/dirigera/test"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ dirigera: payload })
      });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok) throw new Error(res.error || `HTTP ${resp.status}`);
      const fw = res.firmwareVersion ? ` · FW ${res.firmwareVersion}` : "";
      showMsg("ok", `✓ ${t("ui.hueConnected", "Connected to")} ${res.hubName || "DIRIGERA Hub"}${fw}: ${res.reachableDevices}/${res.totalDevices} ${t("ui.reachableWord", "devices reachable")} (${res.lowBatteryCount || 0} ${t("ui.lowBatteryWord", "low battery")}).`);
    } catch (err) {
      showMsg("err", `${t("ui.connTestFailed", "DIRIGERA test failed")}: ${err.message}`);
    } finally {
      if (btn) {
        btn.disabled = false;
        btn.textContent = t("ui.testConnBtn", "🔌 Test Connection");
      }
    }
  }

  async function syncNow(fromSettings = false, syncToMapOverride = null) {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    if (!guardAdminWrite(t("ui.dirigeraActionSync", "sync IKEA DIRIGERA"))) return null;
    if (fromSettings) showMsg("", "");
    const tbBtn = byId("btn-dirigera-toolbar-sync");
    const setBtn = byId("btn-dirigera-sync");
    const inspBtn = byId("btn-insp-dirigera-sync");

    const btns = [tbBtn, setBtn, inspBtn].filter(Boolean);
    const prevTexts = btns.map(b => b.textContent);
    btns.forEach(b => {
      b.disabled = true;
      b.textContent = t("ui.syncingShort", "⏳ Syncing…");
    });

    try {
      const bodyObj = {};
      if (typeof syncToMapOverride === "boolean") {
        bodyObj.syncToMap = syncToMapOverride;
      } else if (fromSettings && byId("set-dirigera-sync-map")) {
        bodyObj.syncToMap = Boolean(byId("set-dirigera-sync-map").checked);
      }

      const resp = await fetch(apiUrl("/api/dirigera/sync"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(bodyObj)
      });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok) throw new Error(res.error || `HTTP ${resp.status}`);

      if (res.topology) {
        if (app?.applyLiveTopology) app.applyLiveTopology(res.topology);
        else {
          app?.mergeServerSnapshot?.(res.topology, { version: res.version });
          app?.saveData?.(false);
          app?.render?.();
          app?.renderInspector?.();
        }
      }

      await refreshSettingsFromServer();
      const dur = ((Number(res.durationMs) || 0) / 1000).toFixed(1);
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      const summary = `${t("ui.dirigeraSynced", "🏠 IKEA DIRIGERA synced")} (${dur}s): ${res.reachableDevices}/${res.totalDevices} ${t("ui.reachableWord", "reachable")} (+${res.addedCount} ${t("ui.addedWord", "added")}, ${res.updatedCount} ${t("ui.updatedWord", "updated")})`;
      if (fromSettings) showMsg("ok", `✓ ${summary}`);
      else app?.flashBanner?.(summary, 6000);
      return res;
    } catch (err) {
      const trErr = window.LanMapI18n?.translateMsg?.(err.message) || err.message;
      if (fromSettings) showMsg("err", `${t("ui.dirigeraSyncFailed", "DIRIGERA sync failed:")} ${trErr}`);
      else app?.flashBanner?.(`⚠ ${t("ui.dirigeraSyncFailed", "DIRIGERA sync failed:")} ${trErr}`, 6000);
      return null;
    } finally {
      btns.forEach((b, idx) => {
        if (b && b.isConnected) {
          b.disabled = false;
          b.textContent = prevTexts[idx];
        }
      });
    }
  }

  async function clearSyncedNodes() {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    if (!guardAdminWrite(t("ui.dirigeraActionClearNodes", "remove synced DIRIGERA nodes"))) return;
    if (!confirm(t("ui.dirigeraConfirmClearNodes", "Remove synced IKEA DIRIGERA sub-devices from the map? (Your hub summary stays and you can re-sync anytime.)"))) {
      return;
    }
    showMsg("", "");
    const btn = byId("btn-dirigera-clear-nodes");
    if (btn) {
      btn.disabled = true;
      btn.textContent = t("ui.removingShort", "⏳ Removing…");
    }
    try {
      const resp = await fetch(apiUrl("/api/dirigera/clear-nodes"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: "{}"
      });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok) throw new Error(res.error || `HTTP ${resp.status}`);
      if (res.topology) {
        app?.setData?.(res.topology);
        app?.setSelected?.(null);
        app?.saveData?.(false);
        app?.render?.();
        app?.renderInspector?.();
      }
      showMsg("ok", t("ui.dirigeraRemovedNodes", "✓ Removed {n} synced DIRIGERA sub-device(s) from map.").replace("{n}", String(res.removedCount || 0)));
    } catch (err) {
      showMsg("err", `${t("ui.removeNodesFailed", "Failed to remove nodes:")} ${err.message}`);
    } finally {
      if (btn) {
        btn.disabled = false;
        btn.textContent = t("ui.dirigeraClearNodesBtn", "🗑 Remove Synced Sub-Devices");
      }
    }
  }

  function createSvgBadgePill(x, y, text, stroke, textFill, tipText) {
    const g = document.createElementNS(SVG_NS, "g");
    g.classList.add("dirigera-pill-svg");
    g.style.pointerEvents = "none";
    const width = Math.min(82, Math.max(28, Math.round(text.length * 5.0 + 10)));
    const height = 12;

    const rect = document.createElementNS(SVG_NS, "rect");
    rect.setAttribute("x", x);
    rect.setAttribute("y", y);
    rect.setAttribute("width", width);
    rect.setAttribute("height", height);
    rect.setAttribute("rx", 6);
    rect.setAttribute("fill", "var(--card-fill, #1c1c21)");
    rect.setAttribute("stroke", stroke);
    rect.setAttribute("stroke-width", "1");

    const lbl = document.createElementNS(SVG_NS, "text");
    lbl.setAttribute("x", x + width / 2);
    lbl.setAttribute("y", y + 8.8);
    lbl.setAttribute("text-anchor", "middle");
    lbl.setAttribute("font-size", "8");
    lbl.setAttribute("font-weight", "700");
    lbl.setAttribute("fill", textFill);
    lbl.textContent = text;

    if (tipText) {
      const tip = document.createElementNS(SVG_NS, "title");
      tip.textContent = tipText;
      g.appendChild(tip);
    }
    g.appendChild(rect);
    g.appendChild(lbl);
    return { el: g, width };
  }

  function renderNodeDirigeraBadges(node, gEl, cardW, cardH) {
    if (!node || !gEl) return;
    if (window.LanMapViz?.isCompact?.() || Number(cardH) < 44) return;
    const w = Number(cardW) || 158;
    const h = Number(cardH) || 56;

    // Hub device count badge on top edge (placed left of services pill to avoid collision)
    if (node.dirigera && typeof node.dirigera.totalDevices === "number") {
      const tot = Number(node.dirigera.totalDevices) || 0;
      const reach = Number(node.dirigera.reachableDevices) || 0;
      const lowBat = Number(node.dirigera.lowBatteryCount) || 0;
      const allOk = tot > 0 && reach === tot;
      const label = `🏠 ${reach}/${tot}${lowBat > 0 ? " 🔋!" : ""}`;
      const stroke = allOk ? "#22c55e" : "#f59e0b";
      const fill = allOk ? "#4ade80" : "#fbbf24";
      const isStatic = node.dhcpStatic === true;
      const startX = isStatic ? 32 : 8;
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      const tip = `IKEA DIRIGERA: ${reach}/${tot} ${t("ui.reachableWord", "reachable")}` + (lowBat > 0 ? ` · ${lowBat} ${t("ui.lowBatteryLower", "low battery")}` : "");
      const pill = createSvgBadgePill(startX, -6.5, label, stroke, fill, tip);
      gEl.appendChild(pill.el);
    }

    // Battery badge on bottom-right edge for Zigbee / Matter battery devices
    if (typeof node.batteryPct === "number" && Number.isFinite(node.batteryPct)) {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      const pct = Math.max(0, Math.min(100, Math.round(node.batteryPct)));
      let stroke = "#22c55e";
      let fill = "#4ade80";
      if (pct <= 15) {
        stroke = "#ef4444";
        fill = "#f87171";
      } else if (pct <= 30) {
        stroke = "#f59e0b";
        fill = "#fbbf24";
      }
      const text = `🔋 ${pct}%`;
      const estW = Math.min(62, Math.max(32, Math.round(text.length * 5.0 + 10)));
      const pill = createSvgBadgePill(Math.max(8, w - estW - 8), h - 3, text, stroke, fill, t("ui.batteryLevelTip", "Battery level: {pct}%").replace("{pct}", String(pct)));
      gEl.appendChild(pill.el);
    }
  }

  function renderInspectorDirigeraHtml(node) {
    if (!node) return "";

    // 1. IKEA DIRIGERA Hub Inspector Panel
    const isIkeaHub = Boolean(node.dirigera) ||
      (node.category === "smarthome" && /ikea|dirigera/i.test(`${node.label || ""} ${node.vendor || ""}`));

    if (isIkeaHub) {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      const dg = node.dirigera;
      if (!dg) {
        const paired = Boolean(lastDirigeraCfg?.configured);
        return `
          <div class="kv-box">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px">
              <span style="font-size:11px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:0.4px">${esc(t("ui.dirigeraHubTitle", "🏠 IKEA DIRIGERA Hub"))}</span>
              ${paired
                ? `<button type="button" class="btn xs" id="btn-insp-dirigera-sync">${esc(t("ui.syncNowBtn", "🔄 Sync Now"))}</button>`
                : `<button type="button" class="btn xs" id="btn-insp-dirigera-open-set">${esc(t("ui.pairHubBtn", "⚙️ Pair Hub"))}</button>`}
            </div>
            <div class="hint" style="font-size:11px">
              ${esc(paired
                ? t("ui.dirigeraClickSyncHint", "Click Sync Now to pull live Zigbee/Matter devices, rooms, reachability, and battery levels.")
                : t("ui.dirigeraPairSettingsHint", "Pair this hub in Settings (1-click PKCE + physical hub button) to list all Zigbee/Matter devices by room."))}
            </div>
          </div>
        `;
      }

      const devs = Array.isArray(dg.devices) ? dg.devices : [];
      const byRoom = new Map();
      for (const d of devs) {
        const rm = (d.room || "").trim() || t("ui.unassignedRoom", "Unassigned Room");
        if (!byRoom.has(rm)) byRoom.set(rm, []);
        byRoom.get(rm).push(d);
      }
      const sortedRooms = [...byRoom.keys()].sort((a, b) => a.localeCompare(b));

      const roomBlocks = sortedRooms.map(roomName => {
        const items = byRoom.get(roomName)
          .slice()
          .sort((a, b) => String(a.name || "").localeCompare(String(b.name || "")))
          .map(d => {
            const on = d.reachable !== false;
            const emo = deviceEmoji(d.type, d.deviceType);
            const batHtml = typeof d.batteryPct === "number"
              ? `<span class="bat-pill ${d.batteryPct <= 15 ? "low" : (d.batteryPct <= 30 ? "warn" : "ok")}">🔋 ${Math.round(d.batteryPct)}%</span>`
              : "";
            const subParts = [d.model || d.deviceType, d.stateSummary].filter(Boolean).join(" · ");
            const nidAttr = d.nodeId ? `data-nid="${esc(d.nodeId)}"` : "";
            return `
              <div class="dirigera-dev-row" ${nidAttr} title="${esc([d.name, subParts, d.protocol].filter(Boolean).join(" — "))}">
                <span class="dot" style="width:7px;height:7px;border-radius:50%;flex-shrink:0;background:${on ? "#22c55e" : "#ef4444"}"></span>
                <span style="flex-shrink:0">${emo}</span>
                <div style="min-width:0;flex:1">
                  <div style="font-size:11.5px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(d.name || d.id)}</div>
                  ${subParts ? `<div class="hint" style="font-size:10px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(subParts)}</div>` : ""}
                </div>
                ${batHtml}
              </div>
            `;
          }).join("");
        return `
          <div class="dirigera-room-head">${esc(roomName)} (${byRoom.get(roomName).length})</div>
          ${items}
        `;
      }).join("");

      const allReach = dg.totalDevices > 0 && dg.reachableDevices === dg.totalDevices;
      return `
        <div class="kv-box">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px">
            <span style="font-size:11px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:0.4px">${esc(t("ui.dirigeraHubTitle", "🏠 IKEA DIRIGERA Hub"))}</span>
            <button type="button" class="btn xs" id="btn-insp-dirigera-sync">${esc(t("ui.syncNowBtn", "🔄 Sync Now"))}</button>
          </div>
          ${dg.firmwareVersion ? `<div class="kv-row"><span>${esc(t("ui.firmwareLabel", "Firmware"))}</span><span>${esc(dg.firmwareVersion)}</span></div>` : ""}
          ${dg.serialNumber ? `<div class="kv-row"><span>${esc(t("ui.serialLabel", "Serial"))}</span><span style="font-family:ui-monospace,Consolas,monospace">${esc(dg.serialNumber)}</span></div>` : ""}
          <div class="kv-row"><span>Zigbee / Matter</span><span style="color:${allReach ? "#34d399" : "#fbbf24"};font-weight:600">${dg.reachableDevices ?? 0}/${dg.totalDevices ?? 0} ${esc(t("ui.reachableWord", "reachable"))}${dg.lowBatteryCount ? ` · 🔋 ${dg.lowBatteryCount} ${esc(t("ui.lowWord", "low"))}` : ""}</span></div>
          ${devs.length ? `<div class="dirigera-dev-list">${roomBlocks}</div>` : `<div class="hint" style="font-size:11px">${esc(t("ui.dirigeraNoPairedDevs", "No paired Zigbee/Matter devices reported yet."))}</div>`}
        </div>
      `;
    }

    // 2. Synced Child Device Inspector Panel
    if (node.dirigeraId || node.dirigeraMeta) {
      const dm = node.dirigeraMeta || {};
      const hubNode = node.hubId ? app?.getNode?.(node.hubId) : null;
      const hasBat = typeof node.batteryPct === "number" && Number.isFinite(node.batteryPct);
      const pct = hasBat ? Math.max(0, Math.min(100, Math.round(node.batteryPct))) : null;
      const batCol = pct !== null ? (pct <= 15 ? "#ef4444" : (pct <= 30 ? "#fbbf24" : "#34d399")) : "#34d399";
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      const stateStr = String(dm.stateSummary || "").replace(/\bOn\b/g, window.LanMapI18n?.getLang?.() === "fi" ? "Päällä" : "On")
        .replace(/\bOff\b/g, window.LanMapI18n?.getLang?.() === "fi" ? "Pois" : "Off")
        .replace(/\bBlinds\b/g, window.LanMapI18n?.getLang?.() === "fi" ? "Kaihtimet" : "Blinds");
      return `
        <div class="kv-box">
          <div style="font-size:11px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:0.4px">${esc(t("textMap.🏠 IKEA DIRIGERA Device", "🏠 IKEA DIRIGERA Device"))}</div>
          ${node.hubId ? `<div class="kv-row"><span>${esc(t("textMap.Hub", "Hub"))}</span><span><a href="#" class="dirigera-hub-jump" data-nid="${esc(node.hubId)}" style="color:var(--accent);text-decoration:none">${esc(hubNode?.label || node.hubId)}</a></span></div>` : ""}
          <div class="kv-row"><span>${esc(t("textMap.Protocol", "Protocol"))}</span><span style="text-transform:uppercase;color:#c084fc;font-weight:600">${esc(node.protocol || "zigbee")}</span></div>
          ${dm.deviceType ? `<div class="kv-row"><span>${esc(t("textMap.Device Type", "Device Type"))}</span><span>${esc(dm.deviceType)}</span></div>` : ""}
          ${dm.model ? `<div class="kv-row"><span>${esc(t("textMap.Model", "Model"))}</span><span>${esc(dm.model)}</span></div>` : ""}
          ${dm.firmwareVersion ? `<div class="kv-row"><span>${esc(t("textMap.Firmware", "Firmware"))}</span><span>${esc(dm.firmwareVersion)}</span></div>` : ""}
          ${dm.stateSummary ? `<div class="kv-row"><span>${esc(t("textMap.Live State", "Live State"))}</span><span style="font-weight:600">${esc(stateStr)}</span></div>` : ""}
          ${pct !== null ? `
            <div class="kv-row"><span>${esc(t("textMap.Battery", "Battery"))}</span><span style="color:${batCol};font-weight:600">🔋 ${pct}%</span></div>
            <div class="port-bar-wrap"><div class="port-bar-fill" style="width:${pct}%;background:${batCol}"></div></div>
          ` : ""}
        </div>
      `;
    }

    return "";
  }

  function jumpToNode(nid) {
    const target = app?.getNode?.(nid);
    if (!target || !app) return;
    // inspectNode opens the Zigbee/Matter sub-map when the device is not drawn on the main map
    if (app.inspectNode) { app.inspectNode(nid); return; }
    app.setSelected?.({ kind: "node", id: nid });
    const wrap = app.getCanvasWrap?.();
    const v = app.getView?.();
    if (wrap && v) {
      const rect = wrap.getBoundingClientRect();
      app.setView?.({
        x: rect.width / 2 - target.x * v.scale,
        y: rect.height / 2 - target.y * v.scale,
        scale: v.scale
      });
      app.applyTransform?.();
    }
    app.render?.();
    app.renderInspector?.();
  }

  function bindInspectorDirigera(container, _node) {
    const root = container || document;
    const syncBtn = root.querySelector("#btn-insp-dirigera-sync");
    if (syncBtn) syncBtn.addEventListener("click", () => syncNow(false));

    const openSetBtn = root.querySelector("#btn-insp-dirigera-open-set");
    if (openSetBtn) {
      openSetBtn.addEventListener("click", () => {
        app?.switchTab?.("settings");
        setTimeout(() => byId("settings-dirigera-card")?.scrollIntoView({ behavior: "smooth", block: "start" }), 60);
      });
    }

    root.querySelectorAll(".dirigera-hub-jump").forEach(a => {
      a.addEventListener("click", (e) => {
        e.preventDefault();
        if (a.dataset.nid) jumpToNode(a.dataset.nid);
      });
    });

    root.querySelectorAll(".dirigera-dev-row").forEach(row => {
      row.addEventListener("click", () => {
        const nid = row.dataset.nid;
        if (nid && app?.getNode?.(nid)) {
          jumpToNode(nid);
        } else {
          app?.flashBanner?.(window.LanMapI18n?.t?.("ui.dirigeraSummaryOnlyBanner", 'Device is currently listed in Hub Summary only (enable "Sync Zigbee/Matter devices as child nodes on map" to place it on canvas).') || 'Device is currently listed in Hub Summary only (enable "Sync Zigbee/Matter devices as child nodes on map" to place it on canvas).', 4500);
        }
      });
    });
  }

  function bindStaticDomEvents() {
    updateZigbeeToggleBtn();

    const pairStartBtn = byId("btn-dirigera-pair-start");
    if (pairStartBtn) pairStartBtn.addEventListener("click", startPairing);

    const pairCompleteBtn = byId("btn-dirigera-pair-complete");
    if (pairCompleteBtn) pairCompleteBtn.addEventListener("click", completePairing);

    const saveBtn = byId("btn-dirigera-save");
    if (saveBtn) saveBtn.addEventListener("click", saveSettings);

    const clearTokBtn = byId("btn-dirigera-clear-token");
    if (clearTokBtn) clearTokBtn.addEventListener("click", clearToken);

    const testBtn = byId("btn-dirigera-test");
    if (testBtn) testBtn.addEventListener("click", testConnection);

    const syncBtn = byId("btn-dirigera-sync");
    if (syncBtn) syncBtn.addEventListener("click", () => syncNow(true));

    const clearNodesBtn = byId("btn-dirigera-clear-nodes");
    if (clearNodesBtn) clearNodesBtn.addEventListener("click", clearSyncedNodes);

    const tbSyncBtn = byId("btn-dirigera-toolbar-sync");
    if (tbSyncBtn) {
      tbSyncBtn.addEventListener("click", async () => {
        if (!lastDirigeraCfg) await refreshSettingsFromServer();
        if (lastDirigeraCfg?.configured) {
          syncNow(false);
        } else {
          app?.switchTab?.("settings");
          setTimeout(() => byId("settings-dirigera-card")?.scrollIntoView({ behavior: "smooth", block: "start" }), 60);
          app?.flashBanner?.(window.LanMapI18n?.t?.("ui.dirigeraPairBelowBanner", "Pair your IKEA DIRIGERA hub below to sync Zigbee & Matter devices.") || "Pair your IKEA DIRIGERA hub below to sync Zigbee & Matter devices.", 4500);
        }
      });
    }

    const zigToggleBtn = byId("btn-toggle-zigbee");
    if (zigToggleBtn) {
      zigToggleBtn.addEventListener("click", () => toggleHideZigbee());
    }
  }

  function init(appBridge) {
    app = appBridge;
    if (!initialized) {
      initialized = true;
      bindStaticDomEvents();
      refreshSettingsFromServer();
    }
  }

  window.LanMapDirigera = {
    init,
    onSettingsLoaded,
    refreshBadge: () => { if (lastDirigeraCfg) setStatusBadge(lastDirigeraCfg); },
    renderNodeDirigeraBadges,
    renderInspectorDirigeraHtml,
    bindInspectorDirigera,
    syncNow,
    isZigbeeHidden,
    toggleHideZigbee,
    deviceEmoji
  };
})();
