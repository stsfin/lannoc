/* Z9 Control Center — Language, time zone, clock and date style, also as a signed-in user's own choice. */
(() => {
  "use strict";

  const { esc } = window.Z9Core;
  const P = window.Z9Page;
  const {
    S, isReadOnly, renderCustomIconsGallery, syncIsolateUi, refreshRoomFilter, updateStats, render, renderInspector,
    renderTable, tellTab, switchTab,
  } = P;

  const LANG_KEY = "z9_lang_v1";
  function applyUiLang(lang) {
    window.Z9I18n?.apply?.(lang, { hasSelection: Boolean(S.selected) });
    const saveEl = document.getElementById("btn-save-server");
    if (saveEl) {
      saveEl.textContent = saveEl.classList.contains("dirty")
        ? (window.Z9I18n?.t?.("ui.saveDirty", "💾 Save*") || "💾 Save*")
        : (window.Z9I18n?.t?.("ui.commonSaved", "Saved") ? `💾 ${window.Z9I18n.t("ui.commonSaved", "Saved")}` : "💾 Saved");
    }
    syncIsolateUi();
    refreshRoomFilter();
    updateStats();
    window.Z9Bookmarks.draw();
    window.Z9LiveHud.render();
    window.Z9Merge?.refreshSettingsMergeList?.();
    renderCustomIconsGallery();
    render();
    renderInspector();
    window.Z9ViewLock?.redraw(); // the button that signs in and locks
    if (S.activeTab === "table") renderTable();
    else if (S.activeTab === "zigbee") P.renderZigbeeTab?.();
    else if (S.activeTab === "ipam") P.renderIpam?.();
    else if (S.activeTab === "rack") P.renderRack?.();
  }
  // Language, date style, clock and time zone. A signed-in user (Business Mode / SSO) keeps their own, which
  // follow them to every browser; without a user account they are this server's defaults.
  let applyingUserPrefs = false;
  const prefsForUser = () => Boolean(window.Z9Business?.getMe?.()?.user);
  function saveDisplayPref(partial) {
    if (applyingUserPrefs) return Promise.resolve();
    if (prefsForUser()) {
      return window.Z9Business.saveMyPrefs(partial).catch((e) => window.Z9UI?.toast?.(e.message, "err"));
    } else if (!isReadOnly()) {
      return window.Z9UiPreferences.save(partial);
    }
    return Promise.resolve();
  }
  function refreshDisplayPrefsHint() {
    const el = document.getElementById("display-prefs-hint");
    if (!el) return;
    const tt = (k, fb) => (window.Z9I18n?.t?.(`ui.${k}`, fb) || fb);
    const u = window.Z9Business?.getMe?.()?.user;
    el.textContent = u
      ? tt("displayUser", "Saved for your account ({user}) and used in every browser you sign in to. Other users keep their own.").replace("{user}", u.displayName || u.username || "")
      : tt("displayServer", "Saved in this browser and as this server's default. Users who sign in with their own account can choose their own language, date style and time zone.");
  }
  const tzSel = document.getElementById("time-zone-select");
  function fillTimeZones() {
    if (!tzSel) return;
    const tt = (k, fb) => (window.Z9I18n?.t?.(`ui.${k}`, fb) || fb);
    let zones = [];
    try { zones = Intl.supportedValuesOf("timeZone"); } catch (_) {}
    if (!zones.length) zones = ["UTC", "Europe/London", "Europe/Berlin", "Europe/Helsinki", "Europe/Stockholm", "America/New_York", "America/Chicago", "America/Los_Angeles", "Asia/Kolkata", "Asia/Shanghai", "Asia/Tokyo", "Australia/Sydney"];
    if (!zones.includes("UTC")) zones = ["UTC", ...zones];
    const cur = window.Z9I18n?.getTimeZone?.() || "";
    if (cur && !zones.includes(cur)) zones = [cur, ...zones];
    const browserTz = window.Z9I18n?.browserTimeZone?.() || "";
    tzSel.innerHTML = `<option value="">🌐 ${tt("displayTzBrowser", "This browser's time zone")} (${esc(browserTz)})</option>` + zones.map((z) => `<option value="${esc(z)}">🌐 ${esc(z.replace(/_/g, " "))}</option>`).join("");
    tzSel.value = cur;
  }
  fillTimeZones();
  function refreshDates() {
    window.Z9LiveHud.render();
    renderInspector();
    if (S.activeTab === "stats" || S.activeTab === "audit") tellTab();
    else if (S.activeTab === "table") renderTable();
  }
  if (tzSel) {
    tzSel.addEventListener("change", () => {
      if (!window.Z9I18n?.setTimeZone?.(tzSel.value)) return;
      saveDisplayPref({ timeZone: tzSel.value });
      refreshDates();
    });
  }
  // Called with the signed-in user's stored preferences: drives the same selectors, so everything re-renders
  // exactly as when the user picks a value by hand, without saving it straight back.
  window.Z9DisplayPrefs = {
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
  window.addEventListener("z9:langchange", () => { refreshDisplayPrefsHint(); fillTimeZones(); if (S.activeTab === "table") renderTable(); });
  if (window.__z9PendingUserPrefs) {
    const pend = window.__z9PendingUserPrefs;
    delete window.__z9PendingUserPrefs;
    setTimeout(() => window.Z9DisplayPrefs.apply(pend), 0); // after the selectors below have their handlers
  }
  const langSel = document.getElementById("lang-select");
  if (langSel) {
    const savedLang = window.Z9I18n?.getLang?.() || localStorage.getItem(LANG_KEY) || "en";
    langSel.value = savedLang;
    if (savedLang !== "en") applyUiLang(savedLang);
    // Many cards write their text once when they are built and do not redraw on a language change, so after
    // a change (picked here, or the signed-in user's stored language arriving) the page reloads on the same tab.
    const reloadInLanguage = (l) => {
      try {
        localStorage.setItem(LANG_KEY, l);
        if (sessionStorage.getItem("z9_lang_reloaded") === l) return; // never loop
        sessionStorage.setItem("z9_lang_reloaded", l);
        sessionStorage.setItem("z9_reload_tab", S.activeTab || "map");
      } catch (_) { return; }
      location.reload();
    };
    langSel.addEventListener("change", async (e) => {
      const l = e.target.value || "en";
      const fromUserPrefs = applyingUserPrefs;
      window.Z9I18n?.setLang?.(l, { hasSelection: Boolean(S.selected) });
      refreshDisplayPrefsHint();
      fillTimeZones();
      syncIsolateUi();
      refreshRoomFilter();
      if (!fromUserPrefs) await saveDisplayPref({ lang: l });
      reloadInLanguage(l);
    });
    let reloadTab = "";
    try {
      reloadTab = sessionStorage.getItem("z9_reload_tab") || "";
      sessionStorage.removeItem("z9_reload_tab");
      if (!reloadTab) sessionStorage.removeItem("z9_lang_reloaded");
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
    tfSel.value = window.Z9I18n?.getTimeFormat?.() || "24h";
    tfSel.addEventListener("change", (e) => {
      const tf = e.target.value === "12h" ? "12h" : "24h";
      window.Z9I18n?.setTimeFormat?.(tf);
      saveDisplayPref({ timeFormat: tf });
      window.Z9LiveHud.render();
      renderInspector();
      if (S.activeTab === "stats" || S.activeTab === "audit") tellTab();
    });
  }
  const dfSel = document.getElementById("date-format-select");
  if (dfSel) {
    dfSel.value = window.Z9I18n?.getDateFormat?.() || "dmy";
    dfSel.addEventListener("change", (e) => {
      const df = e.target.value === "mdy" || e.target.value === "ymd" ? e.target.value : "dmy";
      window.Z9I18n?.setDateFormat?.(df);
      saveDisplayPref({ dateFormat: df });
      renderInspector();
      if (S.activeTab === "stats" || S.activeTab === "audit") tellTab();
    });
  }
})();
