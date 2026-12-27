/* Z9 Control Center — Language, time zone, clock and date style, also as a signed-in user's own choice. */
(() => {
  "use strict";

  const {
    S, isReadOnly, renderCustomIconsGallery, syncIsolateUi, refreshRoomFilter, updateStats, render, renderInspector,
    renderTable, renderZigbeeTab, tellTab, switchTab,
  } = window.LanMapPage;

  const LANG_KEY = "lanmap_lang_v1";
  function applyUiLang(lang) {
    window.LanMapI18n?.apply?.(lang, { hasSelection: Boolean(S.selected) });
    const saveEl = document.getElementById("btn-save-server");
    if (saveEl) {
      saveEl.textContent = saveEl.classList.contains("dirty")
        ? (window.LanMapI18n?.t?.("ui.saveDirty", "💾 Save*") || "💾 Save*")
        : (window.LanMapI18n?.t?.("ui.v61Saved", "Saved") ? `💾 ${window.LanMapI18n.t("ui.v61Saved", "Saved")}` : "💾 Saved");
    }
    syncIsolateUi();
    refreshRoomFilter();
    updateStats();
    window.LanMapBookmarks.draw();
    window.LanMapLiveHud.render();
    window.LanMapMerge?.refreshSettingsMergeList?.();
    renderCustomIconsGallery();
    render();
    renderInspector();
    const lockBtn = document.getElementById("btn-auth-lock");
    if (lockBtn) {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      if (lockBtn.textContent.includes("Locked") || lockBtn.textContent.includes("Lukittu")) lockBtn.textContent = t("ui.authBtnLocked", "🔒 Locked");
      else if (lockBtn.textContent.includes("Read-Only") || lockBtn.textContent.includes("Vain luku")) lockBtn.textContent = t("ui.authBtnReadOnly", "👁 Read-Only");
      else lockBtn.textContent = t("ui.authBtnAdmin", "🔓 Admin");
    }
    if (S.activeTab === "table") renderTable();
    else if (S.activeTab === "zigbee") renderZigbeeTab();
    else if (S.activeTab === "ipam") window.LanMapIpam.render();
    else if (S.activeTab === "rack") window.LanMapRack?.render?.();
  }
  // Language, date style, clock and time zone. A signed-in user (Business Mode / SSO) keeps their own, which
  // follow them to every browser; without a user account they are this server's defaults.
  let applyingUserPrefs = false;
  const prefsForUser = () => Boolean(window.LanMapBusiness?.getMe?.()?.user);
  function saveDisplayPref(partial) {
    if (applyingUserPrefs) return Promise.resolve();
    if (prefsForUser()) {
      return window.LanMapBusiness.saveMyPrefs(partial).catch((e) => window.LanMapUI?.toast?.(e.message, "err"));
    } else if (!isReadOnly()) {
      return window.LanMapUiPreferences.save(partial);
    }
    return Promise.resolve();
  }
  function refreshDisplayPrefsHint() {
    const el = document.getElementById("display-prefs-hint");
    if (!el) return;
    const tt = (k, fb) => (window.LanMapI18n?.t?.(`ui.${k}`, fb) || fb);
    const u = window.LanMapBusiness?.getMe?.()?.user;
    el.textContent = u
      ? tt("v69PrefsUser", "Saved for your account ({user}) and used in every browser you sign in to. Other users keep their own.").replace("{user}", u.displayName || u.username || "")
      : tt("v69PrefsServer", "Saved in this browser and as this server's default. Users who sign in with their own account can choose their own language, date style and time zone.");
  }
  const tzSel = document.getElementById("time-zone-select");
  function fillTimeZones() {
    if (!tzSel) return;
    const tt = (k, fb) => (window.LanMapI18n?.t?.(`ui.${k}`, fb) || fb);
    let zones = [];
    try { zones = Intl.supportedValuesOf("timeZone"); } catch (_) {}
    if (!zones.length) zones = ["UTC", "Europe/London", "Europe/Berlin", "Europe/Helsinki", "Europe/Stockholm", "America/New_York", "America/Chicago", "America/Los_Angeles", "Asia/Kolkata", "Asia/Shanghai", "Asia/Tokyo", "Australia/Sydney"];
    if (!zones.includes("UTC")) zones = ["UTC", ...zones];
    const cur = window.LanMapI18n?.getTimeZone?.() || "";
    if (cur && !zones.includes(cur)) zones = [cur, ...zones];
    const browserTz = window.LanMapI18n?.browserTimeZone?.() || "";
    tzSel.innerHTML = `<option value="">🌐 ${tt("v69PrefsTzBrowser", "This browser's time zone")} (${browserTz})</option>` + zones.map((z) => `<option value="${z}">🌐 ${z.replace(/_/g, " ")}</option>`).join("");
    tzSel.value = cur;
  }
  fillTimeZones();
  function refreshDates() {
    window.LanMapLiveHud.render();
    renderInspector();
    if (S.activeTab === "stats" || S.activeTab === "audit") tellTab();
    else if (S.activeTab === "table") renderTable();
  }
  if (tzSel) {
    tzSel.addEventListener("change", () => {
      if (!window.LanMapI18n?.setTimeZone?.(tzSel.value)) return;
      saveDisplayPref({ timeZone: tzSel.value });
      refreshDates();
    });
  }
  // Called with the signed-in user's stored preferences: drives the same selectors, so everything re-renders
  // exactly as when the user picks a value by hand, without saving it straight back.
  window.LanMapDisplayPrefs = {
    apply(p) {
      if (!p || typeof p !== "object") return;
      applyingUserPrefs = true;
      try {
        const set = (id, v) => {
          const el = document.getElementById(id);
          if (!el || v === undefined || v === null || el.value === String(v)) return;
          if (![...el.options].some((o) => o.value === String(v))) return;
          el.value = String(v);
          el.dispatchEvent(new Event("change"));
        };
        set("time-zone-select", p.timeZone);
        set("date-format-select", p.dateFormat);
        set("time-format-select", p.timeFormat);
        set("lang-select", p.lang);
      } finally {
        applyingUserPrefs = false;
      }
      refreshDisplayPrefsHint();
    },
    refreshHint: refreshDisplayPrefsHint,
  };
  refreshDisplayPrefsHint();
  window.addEventListener("lanmap:langchange", () => { refreshDisplayPrefsHint(); fillTimeZones(); if (S.activeTab === "table") renderTable(); });
  if (window.__lanmapPendingUserPrefs) {
    const pend = window.__lanmapPendingUserPrefs;
    delete window.__lanmapPendingUserPrefs;
    setTimeout(() => window.LanMapDisplayPrefs.apply(pend), 0); // after the selectors below have their handlers
  }
  const langSel = document.getElementById("lang-select");
  if (langSel) {
    const savedLang = window.LanMapI18n?.getLang?.() || localStorage.getItem(LANG_KEY) || "en";
    langSel.value = savedLang;
    if (savedLang !== "en") applyUiLang(savedLang);
    // Many cards write their text once when they are built and do not redraw on a language change, so after
    // a change (picked here, or the signed-in user's stored language arriving) the page reloads on the same tab.
    const reloadInLanguage = (l) => {
      try {
        localStorage.setItem(LANG_KEY, l);
        if (sessionStorage.getItem("lanmap_lang_reloaded") === l) return; // never loop
        sessionStorage.setItem("lanmap_lang_reloaded", l);
        sessionStorage.setItem("lanmap_reload_tab", S.activeTab || "map");
      } catch (_) { return; }
      location.reload();
    };
    langSel.addEventListener("change", async (e) => {
      const l = e.target.value || "en";
      const fromUserPrefs = applyingUserPrefs;
      window.LanMapI18n?.setLang?.(l, { hasSelection: Boolean(S.selected) });
      refreshDisplayPrefsHint();
      fillTimeZones();
      syncIsolateUi();
      refreshRoomFilter();
      if (!fromUserPrefs) await saveDisplayPref({ lang: l });
      reloadInLanguage(l);
    });
    let reloadTab = "";
    try {
      reloadTab = sessionStorage.getItem("lanmap_reload_tab") || "";
      sessionStorage.removeItem("lanmap_reload_tab");
      if (!reloadTab) sessionStorage.removeItem("lanmap_lang_reloaded");
    } catch (_) {}
    if (reloadTab && reloadTab !== "map") {
      setTimeout(() => {
        const btn = document.getElementById(`tab-${reloadTab}`);
        if (btn) btn.click(); else switchTab(reloadTab);
      }, 400);
    }
  }
  const tfSel = document.getElementById("time-format-select");
  if (tfSel) {
    tfSel.value = window.LanMapI18n?.getTimeFormat?.() || "24h";
    tfSel.addEventListener("change", (e) => {
      const tf = e.target.value === "12h" ? "12h" : "24h";
      window.LanMapI18n?.setTimeFormat?.(tf);
      saveDisplayPref({ timeFormat: tf });
      window.LanMapLiveHud.render();
      renderInspector();
      if (S.activeTab === "stats" || S.activeTab === "audit") tellTab();
    });
  }
  const dfSel = document.getElementById("date-format-select");
  if (dfSel) {
    dfSel.value = window.LanMapI18n?.getDateFormat?.() || "dmy";
    dfSel.addEventListener("change", (e) => {
      const df = e.target.value === "mdy" || e.target.value === "ymd" ? e.target.value : "dmy";
      window.LanMapI18n?.setDateFormat?.(df);
      saveDisplayPref({ dateFormat: df });
      renderInspector();
      if (S.activeTab === "stats" || S.activeTab === "audit") tellTab();
    });
  }
})();
