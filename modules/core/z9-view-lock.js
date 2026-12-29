/* Z9 Control Center — The sign-in with each request, and read-only mode. */
(() => {
  "use strict";

  const { t, fetchJson, errorFrom, serverText, showBoxMsg, onSettings, postSettings } = window.Z9Core;
  const byId = (id) => document.getElementById(id);

  const AUTH_TOKEN_KEY = "z9_auth_token_v1";

  let syncingToken = false;

  const authState = {
    moveRequired: false, // a server from before accounts: its Admin PIN is only good for making the first one
    readOnlyDefault: false,
    unlocked: true,
    serverReachable: true
  };

  const RO_SESSION_KEY = "z9_ro_override_v1";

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
      const bizTok = localStorage.getItem("z9_admin_token_v1");
      if (bizTok) return bizTok;
    } catch (_) {}
    if (window.Z9App && typeof window.Z9App.getAuthToken === "function") {
      try {
        return String(window.Z9App.getAuthToken() || "");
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
      if (clean) localStorage.setItem("z9_admin_token_v1", clean);
      else localStorage.removeItem("z9_admin_token_v1");
    } catch (_) {}
    if (!syncingToken && window.Z9App && typeof window.Z9App.setAuthToken === "function") {
      syncingToken = true;
      try {
        window.Z9App.setAuthToken(clean);
      } finally {
        syncingToken = false;
      }
    }
    if (isNew) window.dispatchEvent(new CustomEvent("z9:signed-in"));
  }

  function isLocked() {
    return !authState.unlocked;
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
      if (authState.unlocked && sessionStorage.getItem("z9_unlocked_admin_v1") === "1") {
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
    if (window.__z9FetchWrapped || typeof window.fetch !== "function") return;
    window.__z9FetchWrapped = true;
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
        if (tok && !headers.has("X-Z9-Token")) {
          headers.set("X-Z9-Token", tok);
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
          if (payload?.requireLogin) window.dispatchEvent(new CustomEvent("z9:login-required"));
          const isAuthLock = Boolean(payload && payload.locked);
          if (isAuthLock) {
            setAuthToken("");
            try { sessionStorage.removeItem("z9_unlocked_admin_v1"); } catch (_) {}
            authState.unlocked = false;
            localReadOnlyOverride = null;
            applyAuthState();
            const why = serverText(payload.error_key, payload.error, payload.error_params);
            signIn(why);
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

    window.Z9UserMenu?.draw();

    const roChk = byId("set-readonly-default");
    if (roChk) roChk.checked = Boolean(authState.readOnlyDefault);

    if (window.Z9App && typeof window.Z9App.applyAuthUi === "function") {
      try {
        window.Z9App.applyAuthUi({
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
        // The server stays locked until its first account is made.
        window.location.replace("/setup.html");
        return { ...authState, locked: true, readOnly: true };
      }
      authState.serverReachable = true;
      authState.moveRequired = Boolean(res.moveRequired);
      authState.readOnlyDefault = Boolean(res.readOnlyDefault);
      authState.unlocked = Boolean(res.unlocked);
      if (authState.unlocked && localReadOnlyOverride === null) {
        setLocalReadOnlyOverride(false);
      }
    } catch (err) {
      if (!err.status) authState.serverReachable = false; // a failed request changes nothing about who is signed in
    }
    applyAuthState();
    return { ...authState, locked: isLocked(), readOnly: isReadOnly() };
  }

  // The window to sign in. why: what the page was asked for.
  function signIn(why = "") {
    if (authState.moveRequired) window.location.assign("/setup.html");
    else window.Z9Business?.openSignIn(why);
  }

  async function signOut() {
    try {
      await fetch("/api/auth/lock", { method: "POST" });
    } catch {
      // Ignore network errors while locking locally
    }
    setAuthToken("");
    authState.unlocked = false;
    setLocalReadOnlyOverride(null);
    applyAuthState();
    window.dispatchEvent(new CustomEvent("z9:login-required"));  // the sign-in page at once, if the server asks for one
    window.Z9App?.flashBanner?.(t("ui.adminLockedBanner", "🔒 Admin session locked (Read-Only mode)"), 4000);
  }

  function toggleReadOnly() {
    const nextRo = !isReadOnly();
    setLocalReadOnlyOverride(nextRo);
    applyAuthState();
    window.Z9App?.flashBanner?.(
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
    showBoxMsg("set-apikey-msg", "", "");
    try {
      localReadOnlyOverride = null;
      await postSettings({ security: { readOnlyDefault: nextVal } });
      showBoxMsg("set-apikey-msg", "ok", serverText("commonSavedTick", "✓ Saved."));
    } catch (err) {
      chk.checked = Boolean(authState.readOnlyDefault);
      showBoxMsg("set-apikey-msg", "err", `⚠ ${err.message}`);
    }
  }

  onSettings((res) => {
    if (res.security && typeof res.security === "object") {
      authState.serverReachable = true;
      authState.readOnlyDefault = Boolean(res.security.readOnlyDefault);
      if (!getAuthToken()) authState.unlocked = false;
      applyAuthState();
    }
  });

  function bindButtons() {
    const roDefaultChk = byId("set-readonly-default");
    if (roDefaultChk) roDefaultChk.addEventListener("change", saveReadOnlyDefault);

  }

  // Called first: every later request carries the sign-in.
  function init() {
    installFetchWrapper();
    bindButtons();
    refreshAuthStatus();
  }

  window.addEventListener("z9:tab", (e) => { if (e.detail === "settings") refreshAuthStatus(); });

  window.Z9ViewLock = { init, redraw: applyAuthState, isLocked, isReadOnly, setViewReadOnly, signIn, signOut, toggleReadOnly };
})();
