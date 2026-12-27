/* Z9 Control Center — The administrator PIN and read-only mode: the lock button, the sign-in with each request, and the PIN settings. */
(() => {
  "use strict";

  const { t, fetchJson, errorFrom, serverText, showBoxMsg, onSettings, postSettings } = window.LanMapCore;
  const byId = (id) => document.getElementById(id);

  const AUTH_TOKEN_KEY = "lanmap_auth_token_v1";

  let syncingToken = false;

  const authState = {
    pinEnabled: false,
    readOnlyDefault: false,
    unlocked: true,
    serverReachable: true
  };

  const RO_SESSION_KEY = "lanmap_ro_override_v1";

  let localReadOnlyOverride = (() => {
    try {
      const v = sessionStorage.getItem(RO_SESSION_KEY);
      return v === "1" ? true : (v === "0" ? false : null);
    } catch { return null; }
  })(); // null | boolean

  function setLocalReadOnlyOverride(val) {
    localReadOnlyOverride = val;
    try {
      if (val === null) sessionStorage.removeItem(RO_SESSION_KEY);
      else sessionStorage.setItem(RO_SESSION_KEY, val ? "1" : "0");
    } catch {}
  }

  function safeSessionGet(key) {
    try {
      return sessionStorage.getItem(key) || "";
    } catch {
      return "";
    }
  }

  function safeSessionSet(key, val) {
    try {
      if (val) sessionStorage.setItem(key, String(val));
      else sessionStorage.removeItem(key);
    } catch {
      // Ignore storage access errors
    }
  }

  function getAuthToken() {
    const localTok = safeSessionGet(AUTH_TOKEN_KEY);
    if (localTok) return localTok;
    try {
      const bizTok = localStorage.getItem("lanmap_admin_token_v1");
      if (bizTok) return bizTok;
    } catch (_) {}
    if (window.LanMapApp && typeof window.LanMapApp.getAuthToken === "function") {
      try {
        return String(window.LanMapApp.getAuthToken() || "");
      } catch {
        return "";
      }
    }
    return "";
  }

  function setAuthToken(tok) {
    const clean = tok ? String(tok) : "";
    const isNew = clean && clean !== getAuthToken();
    safeSessionSet(AUTH_TOKEN_KEY, clean);
    try {
      if (clean) localStorage.setItem("lanmap_admin_token_v1", clean);
      else localStorage.removeItem("lanmap_admin_token_v1");
    } catch (_) {}
    if (!syncingToken && window.LanMapApp && typeof window.LanMapApp.setAuthToken === "function") {
      syncingToken = true;
      try {
        window.LanMapApp.setAuthToken(clean);
      } finally {
        syncingToken = false;
      }
    }
    if (isNew) window.dispatchEvent(new CustomEvent("lanmap:signed-in"));
  }

  function isLocked() {
    return Boolean(authState.pinEnabled && !authState.unlocked);
  }

  // Opened through the link of a read-only profile: it stays read-only as long as the page is open.
  let viewReadOnly = false;

  function setViewReadOnly() {
    viewReadOnly = true;
    applyAuthState();
  }

  function isReadOnly() {
    if (isLocked() || viewReadOnly) return true;
    if (localReadOnlyOverride !== null) return Boolean(localReadOnlyOverride);
    try {
      if (authState.unlocked && sessionStorage.getItem("lanmap_unlocked_admin_v1") === "1") {
        localReadOnlyOverride = false;
        return false;
      }
    } catch (_) {}
    return Boolean(authState.readOnlyDefault);
  }

  function isLocalApiRequest(urlStr) {
    try {
      const parsed = new URL(urlStr, window.location.href);
      if (!parsed.pathname.startsWith("/api/")) return false;
      if (window.location.protocol.startsWith("http")) return parsed.origin === window.location.origin;
      return parsed.hostname === "127.0.0.1" || parsed.hostname === "localhost";  // the page opened as a file
    } catch {
      return /(?:^|\/)api\//.test(String(urlStr || ""));
    }
  }

  function installFetchWrapper() {
    if (window.__lanmapFetchWrapped || typeof window.fetch !== "function") return;
    window.__lanmapFetchWrapped = true;
    const origFetch = window.fetch.bind(window);

    window.fetch = async (input, init) => {
      const urlStr = typeof input === "string"
        ? input
        : (input instanceof URL ? input.toString() : (input && typeof input.url === "string" ? input.url : ""));
      const isApi = isLocalApiRequest(urlStr);

      let resp;
      if (isApi) {
        const tok = getAuthToken();
        const nextInit = init ? { ...init } : {};
        const headers = new Headers(
          nextInit.headers || (typeof Request !== "undefined" && input instanceof Request ? input.headers : undefined)
        );
        if (tok && !headers.has("X-LanMap-Token")) {
          headers.set("X-LanMap-Token", tok);
        }
        nextInit.headers = headers;
        resp = await origFetch(input, nextInit);
      } else {
        resp = await origFetch(input, init);
      }

      if (isApi && resp && resp.status === 401) {
        const isUnlockCall = /\/api\/auth\/unlock(?:[?#]|$)/.test(urlStr);
        if (!isUnlockCall) {
          const payload = await resp.clone().json().catch(() => null);
          if (payload?.requireLogin) window.dispatchEvent(new CustomEvent("lanmap:login-required"));
          const isAuthLock = Boolean(payload && payload.locked);
          if (isAuthLock) {
            setAuthToken("");
            try { sessionStorage.removeItem("lanmap_unlocked_admin_v1"); } catch (_) {}
            authState.pinEnabled = true;
            authState.unlocked = false;
            localReadOnlyOverride = null;
            applyAuthState();
            openPinModal(serverText(payload.error_key, payload.error, payload.error_params));
          }
        }
      }
      return resp;
    };
  }

  let _settingsRoObserver = null;

  function syncSettingsReadOnlyCheckboxes() {
    const sv = byId("settings-view");
    if (!sv) return;
    const ro = isReadOnly();
    sv.querySelectorAll('input[type="checkbox"]').forEach((chk) => {
      if (ro) {
        if (!chk.disabled) {
          chk.dataset.roDisabled = "1";
          chk.disabled = true;
        }
      } else if (chk.dataset.roDisabled === "1") {
        delete chk.dataset.roDisabled;
        chk.disabled = false;
      }
    });
    if (!_settingsRoObserver) {
      sv.addEventListener("click", (e) => {
        if (!isReadOnly()) return;
        const target = e.target;
        if (target?.matches?.('input[type="checkbox"]') || target?.closest?.('label:has(input[type="checkbox"])')) {
          e.preventDefault();
          e.stopPropagation();
        }
      }, true);
      if (typeof MutationObserver !== "undefined") {
        let rafPending = false;
        _settingsRoObserver = new MutationObserver(() => {
          if (rafPending) return;
          rafPending = true;
          requestAnimationFrame(() => {
            rafPending = false;
            syncSettingsReadOnlyCheckboxes();
          });
        });
        _settingsRoObserver.observe(sv, { childList: true, subtree: true });
      }
    }
  }

  function applyAuthState() {
    const locked = isLocked();
    const readOnly = isReadOnly();

    document.body.classList.toggle("readonly-mode", readOnly);
    syncSettingsReadOnlyCheckboxes();

    const lockBtn = byId("btn-auth-lock");
    if (lockBtn) {
      lockBtn.classList.remove("active", "danger");
      if (locked) {
        lockBtn.textContent = t("ui.authBtnLogin", "🔑 Login");
        lockBtn.title = t("ui.authLockedTitle", "Sign in / enter PIN to unlock Admin & User Group tools");
      } else if (readOnly) {
        lockBtn.textContent = t("ui.authBtnReadOnly", "👁 Read-Only");
        lockBtn.title = t("ui.authReadOnlyTitle", "Read-Only viewer mode — click to switch to Admin editing mode");
      } else if (authState.pinEnabled) {
        lockBtn.textContent = t("ui.authBtnAdmin", "🔓 Admin");
        lockBtn.classList.add("active");
        lockBtn.title = t("ui.authAdminPinTitle", "Admin unlocked — click to lock session");
      } else {
        lockBtn.textContent = t("ui.authBtnAdmin", "🔓 Admin");
        lockBtn.title = t("ui.authAdminTitle", "Admin editing active — click to switch to Read-Only viewer mode");
      }
    }

    const badgeEl = byId("auth-status-badge");
    if (badgeEl) {
      badgeEl.style.color = "";
      badgeEl.style.borderColor = "";
      badgeEl.style.background = "";
      if (!authState.serverReachable) {
        badgeEl.textContent = t("ui.pinOffline", "Offline (Local Mode)");
        badgeEl.style.color = "var(--muted)";
      } else if (locked) {
        badgeEl.textContent = t("ui.pinLocked", "🔒 PIN Locked");
        badgeEl.style.color = "var(--danger-text)";
        badgeEl.style.borderColor = "var(--danger-border)";
        badgeEl.style.background = "var(--danger-bg)";
      } else if (authState.pinEnabled) {
        badgeEl.textContent = t("ui.pinUnlocked", "🔓 Unlocked (PIN Active)");
        badgeEl.style.color = "var(--green)";
        badgeEl.style.borderColor = "rgba(52, 211, 153, 0.45)";
      } else if (authState.readOnlyDefault) {
        badgeEl.textContent = t("ui.pinReadOnly", "👁 Read-Only Default");
        badgeEl.style.color = "var(--amber)";
        badgeEl.style.borderColor = "rgba(251, 191, 36, 0.45)";
      } else {
        badgeEl.textContent = t("ui.pinOpen", "🔓 Open (No PIN)");
        badgeEl.style.color = "var(--muted)";
      }
    }

    const roChk = byId("set-readonly-default");
    if (roChk) roChk.checked = Boolean(authState.readOnlyDefault);

    const curPinInp = byId("set-pin-current");
    if (curPinInp) {
      const enPh = authState.pinEnabled
        ? (authState.unlocked ? "Current PIN (optional while unlocked)" : "Current PIN (required when PIN is enabled)")
        : "Not needed (no PIN set)";
      curPinInp.dataset.i18nPhOrig = enPh;
      curPinInp.placeholder = t(`placeholderMap.${enPh}`, enPh);
    }

    if (window.LanMapApp && typeof window.LanMapApp.applyAuthUi === "function") {
      try {
        window.LanMapApp.applyAuthUi({
          pinEnabled: authState.pinEnabled,
          readOnlyDefault: authState.readOnlyDefault,
          unlocked: authState.unlocked,
          locked,
          readOnly
        });
      } catch {
        // Ignore bridge UI callback errors
      }
    }
  }

  async function refreshAuthStatus() {
    try {
      const res = await fetchJson("/api/auth/status");
      if (res.setupRequired) {
        // Admin PIN is mandatory: the server stays locked until it is set.
        window.location.replace("/setup.html");
        return { ...authState, locked: true, readOnly: true };
      }
      authState.serverReachable = true;
      if (Number(res.pinMinLength) > 0) {
        // 4 on dev builds, 6 on releases: the server decides, the label and the check follow it.
        window.__lanmapPinMinLength = Number(res.pinMinLength);
        const lbl = byId("set-pin-new-label");
        if (lbl) lbl.textContent = t("ui.authNewPinLabel", "New Admin PIN (min {n} characters)").replace("{n}", String(res.pinMinLength));
      }
      authState.pinEnabled = Boolean(res.pinEnabled);
      authState.readOnlyDefault = Boolean(res.readOnlyDefault);
      authState.unlocked = res.unlocked !== undefined ? Boolean(res.unlocked) : !authState.pinEnabled;
      if (!authState.pinEnabled && getAuthToken()) {
        setAuthToken("");
      }
      if (authState.pinEnabled && authState.unlocked && localReadOnlyOverride === null) {
        setLocalReadOnlyOverride(false);
      }
    } catch (err) {
      if (!err.status) authState.serverReachable = false; // a failed request changes nothing about who is signed in
    }
    applyAuthState();
    return { ...authState, locked: isLocked(), readOnly: isReadOnly() };
  }

  function openPinModal(infoMsg = "") {
    const modal = byId("pin-modal");
    const inp = byId("pin-modal-input");
    if (!modal) return;
    if (inp) inp.value = "";
    showBoxMsg("pin-modal-msg", infoMsg ? "info" : "", infoMsg);
    modal.classList.add("open");
    if (inp) {
      setTimeout(() => inp.focus(), 20);
    }
  }

  function closePinModal() {
    const modal = byId("pin-modal");
    const inp = byId("pin-modal-input");
    if (inp) inp.value = "";
    showBoxMsg("pin-modal-msg", "", "");
    if (modal) modal.classList.remove("open");
  }

  async function submitPinUnlock() {
    const inp = byId("pin-modal-input");
    const btn = byId("btn-pin-submit");
    const pin = inp?.value || "";
    if (!pin.trim()) {
      showBoxMsg("pin-modal-msg", "err", serverText("authEnterPin", "Enter your Admin PIN"));
      inp?.focus();
      return;
    }
    showBoxMsg("pin-modal-msg", "", "");
    if (btn) btn.disabled = true;
    try {
      const resp = await fetch("/api/auth/unlock", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ pin })
      });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok || !res.token) {
        throw errorFrom(res, resp.status);
      }
      setAuthToken(res.token);
      authState.pinEnabled = true;
      authState.unlocked = true;
      setLocalReadOnlyOverride(false);
      closePinModal();
      applyAuthState();
      window.LanMapI18n?.loadOverrides?.();
      window.LanNocModules?.mountModulesCard?.();  // the module switches could not be read before signing in
      window.LanMapApp?.flashBanner?.(t("ui.adminUnlockedBanner", "🔓 Admin mode unlocked"), 4000);
    } catch (err) {
      const m = String(err?.message || "");
      const msg = /failed to fetch/i.test(m) ? serverText("failedToFetch", m) : m;
      showBoxMsg("pin-modal-msg", "err", msg);
      if (inp) {
        inp.focus();
        inp.select();
      }
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  async function handleLockButtonClick() {
    if (isLocked()) {
      openPinModal();
      return;
    }
    if (authState.pinEnabled && authState.unlocked) {
      try {
        await fetch("/api/auth/lock", { method: "POST" });
      } catch {
        // Ignore network errors while locking locally
      }
      setAuthToken("");
      authState.unlocked = false;
      setLocalReadOnlyOverride(null);
      applyAuthState();
      window.dispatchEvent(new CustomEvent("lanmap:login-required"));  // the sign-in page at once, if the server asks for one
      window.LanMapApp?.flashBanner?.(t("ui.adminLockedBanner", "🔒 Admin session locked (Read-Only mode)"), 4000);
      return;
    }
    const nextRo = !isReadOnly();
    setLocalReadOnlyOverride(nextRo);
    applyAuthState();
    window.LanMapApp?.flashBanner?.(
      nextRo
        ? t("ui.readOnlyEnabledBanner", "👁 Read-Only viewer mode enabled")
        : t("ui.adminEnabledBanner", "🔓 Admin edit mode enabled"),
      3500
    );
  }

  async function saveReadOnlyDefault() {
    const chk = byId("set-readonly-default");
    if (!chk) return;
    const nextVal = Boolean(chk.checked);
    showBoxMsg("set-auth-msg", "", "");
    try {
      localReadOnlyOverride = null;
      await postSettings({ security: { readOnlyDefault: nextVal } });
      showBoxMsg("set-auth-msg", "ok", serverText("v24SavedOk", "✓ Saved."));
    } catch (err) {
      chk.checked = Boolean(authState.readOnlyDefault);
      showBoxMsg("set-auth-msg", "err", `⚠ ${err.message}`);
    }
  }

  async function submitSetPin() {
    const curEl = byId("set-pin-current");
    const newEl = byId("set-pin-new");
    const btn = byId("btn-set-pin");
    const currentPin = curEl?.value || "";
    const newPin = newEl?.value || "";

    showBoxMsg("set-auth-msg", "", "");
    const minLen = Number(window.__lanmapPinMinLength) || 6;
    if (newPin.length < minLen) {
      showBoxMsg("set-auth-msg", "err", t("ui.authPinTooShort", "The Admin PIN must be at least {n} characters.").replace("{n}", String(minLen)));
      newEl?.focus();
      return;
    }

    if (btn) btn.disabled = true;
    try {
      const resp = await fetch("/api/auth/set-pin", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ currentPin, newPin })
      });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok) throw errorFrom(res, resp.status);
      if (res.token) setAuthToken(res.token);
      if (curEl) curEl.value = "";
      if (newEl) newEl.value = "";
      localReadOnlyOverride = false;
      await refreshAuthStatus();
      showBoxMsg("set-auth-msg", "ok", t("ui.pinSavedUnlocked", "✓ Admin PIN saved and session unlocked."));
    } catch (err) {
      showBoxMsg("set-auth-msg", "err", `⚠ ${err.message}`);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  onSettings((res) => {
    if (res.security && typeof res.security === "object") {
      authState.serverReachable = true;
      authState.pinEnabled = Boolean(res.security.pinEnabled);
      authState.readOnlyDefault = Boolean(res.security.readOnlyDefault);
      if (!authState.pinEnabled) authState.unlocked = true;
      else if (!getAuthToken()) authState.unlocked = false;
      applyAuthState();
    }
  });

  function bindButtons() {
    const lockBtn = byId("btn-auth-lock");
    if (lockBtn) lockBtn.addEventListener("click", handleLockButtonClick);

    const pinModal = byId("pin-modal");
    const pinSubmitBtn = byId("btn-pin-submit");
    const pinCancelBtn = byId("btn-pin-cancel");
    const pinInput = byId("pin-modal-input");
    if (pinSubmitBtn) pinSubmitBtn.addEventListener("click", submitPinUnlock);
    if (pinCancelBtn) pinCancelBtn.addEventListener("click", closePinModal);
    if (pinModal) {
      pinModal.addEventListener("click", (e) => {
        if (e.target === pinModal) closePinModal();
      });
    }
    if (pinInput) {
      pinInput.addEventListener("keydown", (e) => {
        if (e.key === "Enter") {
          e.preventDefault();
          submitPinUnlock();
        }
      });
    }

    const roDefaultChk = byId("set-readonly-default");
    if (roDefaultChk) roDefaultChk.addEventListener("change", saveReadOnlyDefault);

    const setPinBtn = byId("btn-set-pin");
    if (setPinBtn) setPinBtn.addEventListener("click", submitSetPin);

    window.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && byId("pin-modal")?.classList.contains("open")) closePinModal();
    });
  }

  // Called first: every later request carries the sign-in.
  function init() {
    installFetchWrapper();
    bindButtons();
    refreshAuthStatus();
  }

  window.addEventListener("lanmap:tab", (e) => { if (e.detail === "settings") refreshAuthStatus(); });

  window.LanMapViewLock = { init, redraw: applyAuthState, isLocked, isReadOnly, setViewReadOnly, openPinModal };
})();
