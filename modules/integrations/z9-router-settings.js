/* Z9 Control Center — The router and the network scanner: their cards in Settings, testing the connection and the sync. */
(() => {
  "use strict";

  const P = window.LanMapPage;
  const {
    S, apiBase, formatScanTime, showBanner, flashBanner, renderCustomIconsGallery, saveData, render, renderNewDevices,
    renderInspector, switchTab, mergeServerSnapshot, checkServerState,
  } = P;

  const btnAsusSync = document.getElementById("btn-asus-sync");
  const btnSettingsAsusSync = document.getElementById("btn-settings-asus-sync");
  const asusHelpModal = document.getElementById("asus-help-modal");

  function showSettingsMsg(elId, kind, text) {
    const el = document.getElementById(elId);
    if (!el) return;
    el.classList.remove("ok", "err", "info", "hidden");
    if (!text) {
      el.textContent = "";
      el.classList.add("hidden");
      return;
    }
    el.classList.add(kind === "ok" || kind === "err" || kind === "info" ? kind : "info");
    el.textContent = window.LanMapI18n?.translateMsg?.(text) ?? text;
  }

  // Router brands of the router card: the names, their usual port and the hint for signing in
  const ROUTER_BRANDS = {
    asus: { name: "ASUS", port: 8443 },
    unifi: { name: "UniFi", port: 443, hint: ["routerHintUnifi", "Use a local UniFi admin without two-factor sign-in. UniFi OS consoles use port 443, the older controller 8443."] },
    omada: { name: "TP-Link Omada", port: 8043, hint: ["routerHintOmada", "Use an account of the Omada Controller. Its usual port is 8043."] },
    fritzbox: { name: "FRITZ!Box", port: 443, hint: ["routerHintFritz", "Use a FRITZ!Box user that may change the settings, and allow access for apps in the FRITZ!Box network settings."] },
    opnsense: { name: "OPNsense", port: 443, hint: ["routerHintOpnsense", "Enter an API key as the username and its secret as the password (OPNsense: System › Access › Users)."] },
    pfsense: { name: "pfSense", port: 443 }
  };
  const routerBrand = () => {
    const v = document.getElementById("set-router-type")?.value || "asus";
    return ROUTER_BRANDS[v] ? v : "asus";
  };
  function updateRouterBrandUi() {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    const brand = routerBrand();
    const hint = ROUTER_BRANDS[brand].hint;
    const hintEl = document.getElementById("set-router-brand-hint");
    if (hintEl) {
      hintEl.textContent = hint ? t(hint[0], hint[1]) : "";
      hintEl.style.display = hint ? "" : "none";
    }
    const roamRow = document.getElementById("set-asus-roam-row");
    if (roamRow) roamRow.style.display = ["asus", "unifi", "omada"].includes(brand) ? "" : "none";
  }
  document.getElementById("set-router-type")?.addEventListener("change", () => {
    const portEl = document.getElementById("set-asus-port");
    const usual = Object.values(ROUTER_BRANDS).map((b) => String(b.port));
    if (portEl && (portEl.value === "80" || usual.includes(portEl.value))) {
      portEl.value = String(ROUTER_BRANDS[routerBrand()].port);
      document.getElementById("set-asus-https").checked = true;
    }
    updateRouterBrandUi();
  });
  window.addEventListener("lanmap:langchange", updateRouterBrandUi);

  // Why the last read of the router failed, in the user's language
  const routerProblem = (asus) => window.LanMapCore.errorText(asus.lastProblems?.[0] || { error: asus.lastError });

  function applySettingsUi(res) {
    const asus = res?.asus || {};
    const passEl = document.getElementById("set-asus-pass");
    const pwHintEl = document.getElementById("set-asus-pw-hint");
    const clearPwBtn = document.getElementById("btn-clear-asus-pw");
    const badgeEl = document.getElementById("set-asus-badge");
    const scanSel = document.getElementById("set-scan-interval");
    const srvInfoEl = document.getElementById("set-server-info");

    const typeEl = document.getElementById("set-router-type");
    if (typeEl) {
      const brand = ROUTER_BRANDS[asus.routerType] ? asus.routerType : "asus";
      if (![...typeEl.options].some((o) => o.value === brand)) typeEl.add(new Option(ROUTER_BRANDS[brand].name, brand)); // set by hand in settings.json
      window.LanMapCore.fillFields({ "set-router-type": brand });
      updateRouterBrandUi();
    }
    const useHttps = asus.https ?? true;
    window.LanMapCore.fillFields({
      "set-asus-enabled": asus.enabled ?? asus.configured,
      "set-asus-host": asus.host,
      "set-asus-https": useHttps,
      "set-asus-port": asus.port || (useHttps ? 8443 : 80),
      "set-asus-verify": asus.verifySsl,
      "set-asus-user": asus.user || "admin",
      "set-asus-roam": asus.autoRoam ?? true,
      "set-asus-pass": "",
    });

    const hasPw = Boolean(asus.hasPassword);
    if (passEl) {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      passEl.placeholder = hasPw
        ? t("ui.macKeySavedPh", "•••••••• (saved — leave blank to keep)")
        : t("routerPassPh", "Router password or API secret");
      passEl.dataset.i18nPhOrig = hasPw ? "•••••••• (saved — leave blank to keep)" : "Router password or API secret";
    }
    if (pwHintEl) {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      pwHintEl.textContent = hasPw
        ? t("ui.asusPassSaved", "Password is saved on server (leave blank to keep existing password, or enter a new one to replace it).")
        : t("ui.noPassSaved", "No password saved yet.");
    }
    if (clearPwBtn) clearPwBtn.disabled = !hasPw;

    if (badgeEl) {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      badgeEl.title = "";
      if (asus.connected) {
        badgeEl.textContent = asus.lastSyncAt ? `● ${t("ui.connectedLabel", "Connected")} · ${formatScanTime(asus.lastSyncAt)}` : `● ${t("ui.connectedLabel", "Connected")}`;
        badgeEl.style.color = "var(--green)";
        badgeEl.style.borderColor = "rgba(52, 211, 153, 0.45)";
        badgeEl.style.background = "";
      } else if (asus.configured && asus.lastError) {
        badgeEl.textContent = t("ui.syncErrorLabel", "⚠ Sync Error");
        badgeEl.title = routerProblem(asus);
        badgeEl.style.color = "var(--danger-text)";
        badgeEl.style.borderColor = "var(--danger-border)";
        badgeEl.style.background = "var(--danger-bg)";
      } else if (asus.configured) {
        badgeEl.textContent = res?.asusSupported === false ? t("ui.configuredDockerLabel", "Configured (Docker sync)") : t("ui.configuredLabel", "Configured");
        if (asus.enabled !== false) {
          badgeEl.style.color = "var(--green)";
          badgeEl.style.borderColor = "rgba(52, 211, 153, 0.45)";
          badgeEl.style.background = "rgba(52, 211, 153, 0.12)";
        } else {
          badgeEl.style.color = "var(--accent)";
          badgeEl.style.borderColor = "var(--badge-border)";
          badgeEl.style.background = "var(--badge-bg)";
        }
      } else {
        badgeEl.textContent = t("ui.notConfiguredLabel", "Not Configured");
        badgeEl.style.color = "var(--muted)";
        badgeEl.style.borderColor = "var(--border)";
        badgeEl.style.background = "var(--surface)";
      }
    }

    if (scanSel && res?.scanIntervalSeconds !== undefined && res?.scanIntervalSeconds !== null) {
      const valStr = String(res.scanIntervalSeconds);
      if (![...scanSel.options].some(o => o.value === valStr)) {
        const opt = document.createElement("option");
        opt.value = valStr;
        opt.textContent = Number(valStr) > 0 ? `Custom (${valStr}s)` : "Off (0s)";
        scanSel.appendChild(opt);
      }
      window.LanMapCore.fillFields({ "set-scan-interval": valStr });
    }

    if (srvInfoEl) {
      const plat = res?.platform === "windows" ? "Windows (PS1 helper)" : (res?.platform || "Server");
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      const mode = (res?.asusSupported && asus.configured)
        ? t("ui.liveAsusEnabled", "Live ASUS API enabled")
        : (res?.asusSupported
            ? t("ui.osScannerActive", "OS Scanner active (Router API not configured)")
            : t("ui.settingsSavedDocker", "Settings saved for Linux/Docker"));
      srvInfoEl.textContent = `${plat} · ${mode}`;
      if (res?.settingsPath) srvInfoEl.title = `Settings file: ${res.settingsPath}`;
    }
    if (btnAsusSync) {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      btnAsusSync.title = asus.configured
        ? `${(ROUTER_BRANDS[asus.routerType] || ROUTER_BRANDS.asus).name}: ${asus.host}${asus.lastSyncAt ? " · " + formatScanTime(asus.lastSyncAt) : ""}`
        : t("ui.routerNotSetUp", "No router is set up yet. Add it in Settings.");
    }
  }
  window.LanMapCore.onSettings(applySettingsUi);

  // The device list saved something: the toolbar, the live figures and the badges follow
  window.addEventListener("lanmap:network-devices-changed", () => { loadSettingsFromServer({ preserveMsg: true }); });

  // Before the sign-in the server leaves out addresses and user names: a form with those blank must not be saved.
  window.addEventListener("lanmap:signed-in", () => { loadSettingsFromServer({ preserveMsg: true }); checkServerState(); });

  async function loadSettingsFromServer(opts = {}) {
    if (!opts.preserveMsg) {
      showSettingsMsg("set-asus-msg", "", "");
      showSettingsMsg("set-scan-msg", "", "");
      showSettingsMsg("set-integrations-msg", "", "");
      showSettingsMsg("set-auth-msg", "", "");
    }
    try {
      const res = await window.LanMapCore.refreshSettings();
      if (!opts.preserveMsg && res.asus?.lastError) {
        showSettingsMsg("set-asus-msg", "err", `${window.LanMapI18n?.t?.("routerLastError", "Last router sync error") || "Last router sync error"}: ${routerProblem(res.asus)}`);
      }
    } catch (err) {
      if (err.status) {
        if (!opts.preserveMsg) showSettingsMsg("set-asus-msg", "err", `⚠ ${err.message}`);
        return;
      }
      const badgeEl = document.getElementById("set-asus-badge");
      if (badgeEl) {
        badgeEl.textContent = window.LanMapI18n?.t?.("ui.statusServerOffline", "Server Offline") || "Server Offline";
        badgeEl.style.color = "var(--muted)";
        badgeEl.style.borderColor = "var(--border)";
        badgeEl.style.background = "var(--surface)";
      }
      const srvInfoEl = document.getElementById("set-server-info");
      if (srvInfoEl) srvInfoEl.textContent = window.LanMapI18n?.t?.("ui.statusServerOffline", "Server Offline") || "Server Offline";
      if (!opts.preserveMsg) {
        showSettingsMsg(
          "set-asus-msg",
          "info",
          (window.LanMapI18n?.t?.("ui.v71SrvOffline", "Server is unreachable. Start Z9 Control Center (the Windows service, Docker or serve_map.py) to load, test, and save server-side settings.") || "Server is unreachable. Start Z9 Control Center (the Windows service, Docker or serve_map.py) to load, test, and save server-side settings.")
        );
      }
    }
  }

  async function performAsusSync(fromSettings = false) {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    btnAsusSync.disabled = true;
    btnAsusSync.textContent = t("ui.syncingBtn", "⏳ Syncing...");
    if (btnSettingsAsusSync) {
      btnSettingsAsusSync.disabled = true;
      btnSettingsAsusSync.textContent = t("ui.syncingBtn", "⏳ Syncing...");
    }
    if (fromSettings) {
      showSettingsMsg("set-asus-msg", "info", t("routerReading", "Reading the router…"));
    } else {
      showBanner(t("routerReading", "Reading the router…"));
    }
    try {
      const resp = await fetch(`${apiBase()}/api/asus-sync`, { method: "POST" });
      const res = await resp.json().catch(() => ({}));
      if (resp.status === 400 && res.configured === false) {
        flashBanner(window.LanMapCore.errorText(res), 6500);
        switchTab("settings");
        setTimeout(() => window._openSettingsCategory?.("network"), 120);
        return;
      }
      if (!resp.ok || !res.ok) throw window.LanMapCore.errorFrom(res, resp.status);

      mergeServerSnapshot(res.topology, {
        scannedAt: res.syncedAt,
        version: res.version,
        router: res.router
      });
      S.discoveredNewMacs = Array.isArray(res.newMacs) ? res.newMacs : [];
      saveData(false);
      renderNewDevices();
      render();
      renderInspector();
      if (S.activeTab === "settings") renderCustomIconsGallery();

      const parts = [`📡 ${t("routerSynced", "{brand} synced").replace("{brand}", () => (ROUTER_BRANDS[res.routerType] || ROUTER_BRANDS.asus).name)} (${(res.durationMs / 1000).toFixed(1)}s): ${res.matchedClients} ${t("ui.clientsLower", "clients")}`];
      if (res.roamed && res.roamed.length) parts.push(`${res.roamed.length} ${t("ui.roamedWord", "roamed")}`);
      if (res.router?.wanRxMbps != null) parts.push(`WAN ↓${res.router.wanRxMbps} ↑${res.router.wanTxMbps ?? "—"} Mbps`);
      const summary = parts.join(" · ");
      if (fromSettings) {
        showSettingsMsg("set-asus-msg", "ok", `✓ ${summary}`);
        await loadSettingsFromServer({ preserveMsg: true });
      } else {
        flashBanner(summary, 6500);
        checkServerState();
      }
    } catch (err) {
      if (fromSettings) {
        showSettingsMsg("set-asus-msg", "err", `${t("routerSyncFailed", "Router sync failed")}: ${err.message}`);
      } else {
        flashBanner(`⚠ ${t("routerSyncFailed", "Router sync failed")}: ${err.message}`, 6500);
      }
    } finally {
      btnAsusSync.disabled = false;
      btnAsusSync.textContent = window.LanMapI18n?.t?.("ids.btn-asus-sync", "📡 Sync Router") || "📡 Sync Router";
      if (btnSettingsAsusSync) {
        btnSettingsAsusSync.disabled = false;
        btnSettingsAsusSync.textContent = window.LanMapI18n?.t?.("ui.syncRouterNow", "📡 Sync Router Now") || "📡 Sync Router Now";
      }
    }
  }

  btnAsusSync.addEventListener("click", () => performAsusSync(false));
  if (btnSettingsAsusSync) {
    btnSettingsAsusSync.addEventListener("click", () => performAsusSync(true));
  }

  function readAsusFormPayload() {
    const enabled = Boolean(document.getElementById("set-asus-enabled")?.checked);
    const host = document.getElementById("set-asus-host").value.trim();
    const port = Number(document.getElementById("set-asus-port").value.trim());
    if (!Number.isInteger(port) || port < 1 || port > 65535) {
      throw new Error("Port must be a whole number between 1 and 65535.");
    }
    const https = document.getElementById("set-asus-https").checked;
    const verifySsl = document.getElementById("set-asus-verify").checked;
    const user = document.getElementById("set-asus-user").value.trim() || "admin";
    const pw = document.getElementById("set-asus-pass").value;
    const autoRoam = document.getElementById("set-asus-roam").checked;
    return {
      enabled,
      routerType: routerBrand(),
      host,
      port,
      https,
      verifySsl,
      user,
      ...(pw ? { password: pw } : {}),
      autoRoam
    };
  }

  const setAsusHttps = document.getElementById("set-asus-https");
  const setAsusPort = document.getElementById("set-asus-port");
  setAsusHttps?.addEventListener("change", () => {
    const curPort = String(setAsusPort.value || "").trim();
    if (setAsusHttps.checked && curPort === "80") setAsusPort.value = "8443";
    else if (!setAsusHttps.checked && curPort === "8443") setAsusPort.value = "80";
  });

  const setAsusPass = document.getElementById("set-asus-pass");
  const btnTogglePw = document.getElementById("btn-toggle-pw");
  btnTogglePw?.addEventListener("click", () => {
    const show = setAsusPass.type === "password";
    setAsusPass.type = show ? "text" : "password";
    btnTogglePw.textContent = show ? "🙈" : "👁";
  });

  const btnSaveSettings = document.getElementById("btn-save-settings");
  if (btnSaveSettings) btnSaveSettings.addEventListener("click", async () => {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    showSettingsMsg("set-asus-msg", "", "");
    let asusPayload;
    try {
      asusPayload = readAsusFormPayload();
    } catch (err) {
      showSettingsMsg("set-asus-msg", "err", err.message);
      return;
    }
    const scanIntervalSeconds = Number(document.getElementById("set-scan-interval").value) || 0;
    const livePollSeconds = Number(document.getElementById("set-live-poll")?.value) || 3;
    btnSaveSettings.disabled = true;
    btnSaveSettings.textContent = t("ui.savingBtn", "⏳ Saving...");
    try {
      const res = await window.LanMapCore.saveSettings("settings-asus-card", { asus: asusPayload, scanIntervalSeconds, livePollSeconds });
      showSettingsMsg(
        "set-asus-msg",
        "ok",
        res.asusSupported
          ? `✓ ${t("routerSaved", "Router and scanner settings saved.")}`
          : t("ui.asusDockerSaved", "✓ Settings saved to settings.json (live ASUS polling runs in Linux/Docker).")
      );
    } catch (err) {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      showSettingsMsg("set-asus-msg", "err", `${t("ui.saveFailed", "Failed to save settings")}: ${err.message}`);
    } finally {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      btnSaveSettings.disabled = false;
      btnSaveSettings.textContent = t("ui.saveSettingsBtn", "💾 Save Settings");
    }
  });

  const btnSaveScan = document.getElementById("btn-save-scan");
  btnSaveScan.addEventListener("click", async () => {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    showSettingsMsg("set-scan-msg", "", "");
    const scanIntervalSeconds = Number(document.getElementById("set-scan-interval").value) || 0;
    const livePollSeconds = Number(document.getElementById("set-live-poll")?.value) || 3;
    btnSaveScan.disabled = true;
    btnSaveScan.textContent = t("ui.savingBtn", "⏳ Saving...");
    try {
      const res = await window.LanMapCore.saveSettings("settings-scanner-card", { scanIntervalSeconds, livePollSeconds });
      const pollTxt = res.livePollSeconds ? ` · ${t("ui.livePollSuffix", "live poll")} ${res.livePollSeconds}s` : "";
      showSettingsMsg(
        "set-scan-msg",
        "ok",
        res.scanIntervalSeconds > 0
          ? `${t("ui.autoScanSaved", "✓ Auto-scan interval saved: every")} ${res.scanIntervalSeconds}s${pollTxt}.`
          : `${t("ui.autoScanDisabled", "✓ Background auto-scan disabled (manual scan only)")}${pollTxt}.`
      );
    } catch (err) {
      showSettingsMsg("set-scan-msg", "err", `${t("ui.saveFailed", "Failed to save scan interval")}: ${err.message}`);
    } finally {
      btnSaveScan.disabled = false;
      btnSaveScan.textContent = t("ui.saveBtn", "💾 Save");
    }
  });

  const btnTestAsus = document.getElementById("btn-test-asus");
  btnTestAsus?.addEventListener("click", async () => {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    showSettingsMsg("set-asus-msg", "", "");
    let asusPayload;
    try {
      asusPayload = readAsusFormPayload();
    } catch (err) {
      showSettingsMsg("set-asus-msg", "err", err.message);
      return;
    }
    btnTestAsus.disabled = true;
    btnTestAsus.textContent = t("ui.testingBtn", "⏳ Testing…");
    try {
      const resp = await fetch(`${apiBase()}/api/asus-test`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ asus: asusPayload })
      });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok) throw window.LanMapCore.errorFrom(res, resp.status);
      const upFmt = res.uptimeHuman ? (window.LanMapI18n?.formatUptime?.(res.uptimeHuman) || res.uptimeHuman) : "";
      const details = [
        res.model || "ASUS Router",
        res.fwver ? `FW ${res.fwver}` : "",
        upFmt ? `${t("ui.uptimeWord", "uptime")} ${upFmt}` : "",
        res.clientCount !== undefined ? `${res.clientCount} ${t("ui.clientsLower", "clients")}` : "",
        res.aimeshTotal ? `AiMesh ${res.aimeshOnline ?? 0}/${res.aimeshTotal} ${t("ui.onlineWord", "online")}` : ""
      ].filter(Boolean).join(" · ");
      showSettingsMsg("set-asus-msg", "ok", `✓ ${t("ui.connectedLabel", "Connected")}: ${details}`);
    } catch (err) {
      showSettingsMsg("set-asus-msg", "err", `${t("ui.connTestFailed", "Connection test failed")}: ${err.message}`);
    } finally {
      btnTestAsus.disabled = false;
      btnTestAsus.textContent = t("ui.testConnBtn", "🔌 Test Connection");
    }
  });

  window.LanMapCore.clearButton("btn-clear-asus-pw", "set-asus-msg", () => window.LanMapCore.fieldLabel("set-asus-pass"), { asus: { clearPassword: true } });

  document.getElementById("btn-show-env-help")?.addEventListener("click", () => asusHelpModal?.classList.add("open"));
  document.getElementById("btn-open-settings-from-modal").addEventListener("click", () => {
    asusHelpModal.classList.remove("open");
    switchTab("settings");
  });

  document.getElementById("btn-close-asus-help").addEventListener("click", () => asusHelpModal.classList.remove("open"));
  document.getElementById("btn-copy-asus-env").addEventListener("click", (e) => {
    const txt = document.getElementById("asus-env-snippet").value;
    window.LanMapCore.copyText(txt);
  });

  Object.assign(P, { btnAsusSync, asusHelpModal, ROUTER_BRANDS, loadSettingsFromServer });
})();
