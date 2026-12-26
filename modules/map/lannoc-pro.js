/**
 * LanMap Pro Operations Module (`window.LanMapPro`)
 * Implements:
 *   1. IPAM Visual Subnet Grid (`#ipam-view`)
 *   2. Live Device Diagnostics Drawer (Ping / Port Scan / Reverse DNS)
 *   3. WAN Latency & Jitter Monitoring Card (`#stats-view`)
 *   4. ASUS Static DHCP & Port-Forward Audit
 *   5. Live Host Metrics (:9100 Prometheus Node Exporter, PrusaLink, TrueNAS)
 *   6. Settings Integrations & Scheduled Auto-Backup Config
 *   7. Read-Only Viewer Mode & Admin PIN Lock (`window.fetch` wrapper + `#pin-modal`)
 *   8. RFC-4180 CSV & Markdown Inventory Report Exports
 *
 * Shared sessionStorage keys:
 *   AUTH_TOKEN_KEY = "lanmap_auth_token_v1"
 */
(() => {
  "use strict";

  const AUTH_TOKEN_KEY = "lanmap_auth_token_v1";
  const SVG_NS = "http://www.w3.org/2000/svg";
  const WELL_KNOWN_PORTS = {
    21: "FTP",
    22: "SSH",
    23: "Telnet",
    25: "SMTP",
    53: "DNS",
    80: "HTTP",
    111: "RPC",
    139: "NetBIOS",
    443: "HTTPS",
    445: "SMB",
    515: "LPD",
    548: "AFP",
    631: "IPP",
    1883: "MQTT",
    3000: "Web",
    3389: "RDP",
    5000: "HTTP",
    8000: "HTTP",
    8008: "Cast",
    8080: "HTTP-Alt",
    8123: "Home Assistant",
    8443: "HTTPS-Alt",
    9000: "Web",
    9090: "Metrics/Web",
    9100: "Node Exporter",
    32400: "Plex"
  };

  let app = null;
  let initialized = false;
  let syncingToken = false;
  let lastSettings = null;
  let metricsBusy = false;
  let wanLatFetchSeq = 0;
  const wanLatencyState = {
    enabled: true,
    current: null,
    history: [],
    error: ""
  };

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

  const diagCache = new Map(); // nodeId -> { html, mode, ip }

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

  function showBoxMsg(elId, kind, text) {
    const el = byId(elId);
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

  function fmtNum(val, digits = 1) {
    if (val === null || val === undefined || !Number.isFinite(Number(val))) return "—";
    const n = Number(val);
    return Number.isInteger(n) ? String(n) : n.toFixed(digits);
  }

  function fmtMs(val) {
    if (val === null || val === undefined || !Number.isFinite(Number(val))) return "—";
    const n = Number(val);
    return n >= 100 ? n.toFixed(0) : n.toFixed(1);
  }

  function fmtTimeShort(tsOrMs) {
    if (!tsOrMs) return "";
    if (window.LanMapI18n?.formatTime) return window.LanMapI18n.formatTime(tsOrMs);
    const d = new Date(tsOrMs);
    if (isNaN(d.getTime())) return "";
    return d.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false });
  }

  function isValidIpv4(ip) {
    const m = String(ip || "").trim().match(/^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$/);
    if (!m) return false;
    for (let i = 1; i <= 4; i++) {
      const oct = Number(m[i]);
      if (oct < 0 || oct > 255) return false;
    }
    return true;
  }

  function triggerDownload(filename, content, mimeType) {
    const blob = new Blob([content], { type: mimeType });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function getRouterMeta(data) {
    const d = data || app?.getData?.();
    return d?.meta?.router && typeof d.meta.router === "object" ? d.meta.router : {};
  }

  function getNodeMacList(node) {
    const out = [];
    const seen = new Set();
    const pushMac = (m) => {
      const norm = String(m || "").trim().toUpperCase();
      if (norm && !seen.has(norm)) {
        seen.add(norm);
        out.push(norm);
      }
    };
    if (Array.isArray(node?.macs)) node.macs.forEach(pushMac);
    if (node?.mac) {
      String(node.mac).split(/[/,;\s]+/).forEach(pushMac);
    }
    return out;
  }

  function resolveNodeDhcpStatic(node, routerMeta) {
    if (!node) return null;
    if (typeof node.dhcpStatic === "boolean") return node.dhcpStatic;
    const staticMacs = routerMeta?.staticMacs;
    if (staticMacs && typeof staticMacs === "object") {
      const macs = getNodeMacList(node);
      for (const m of macs) {
        if (staticMacs[m]) return true;
      }
      if (macs.length && (node.ips || []).length) return false;
    }
    return null;
  }

  // ==================== 7. Read-Only Viewer Mode & Admin PIN Lock ====================

  function getAuthToken() {
    const localTok = safeSessionGet(AUTH_TOKEN_KEY);
    if (localTok) return localTok;
    try {
      const bizTok = localStorage.getItem("lanmap_admin_token_v1");
      if (bizTok) return bizTok;
    } catch (_) {}
    if (app && typeof app.getAuthToken === "function") {
      try {
        return String(app.getAuthToken() || "");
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
    if (!syncingToken && app && typeof app.setAuthToken === "function") {
      syncingToken = true;
      try {
        app.setAuthToken(clean);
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
      return (
        parsed.origin === window.location.origin ||
        parsed.hostname === "127.0.0.1" ||
        parsed.hostname === "localhost"
      );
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
          const isAuthLock = Boolean(payload && (payload.locked || /Admin PIN|API Key required|Business Mode login/i.test(String(payload.error || ""))));
          if (isAuthLock) {
            setAuthToken("");
            try { sessionStorage.removeItem("lanmap_unlocked_admin_v1"); } catch (_) {}
            authState.pinEnabled = true;
            authState.unlocked = false;
            localReadOnlyOverride = null;
            applyAuthState();
            openPinModal(window.LanMapCore.serverText(payload.error_key, payload.error, payload.error_params));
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

    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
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
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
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
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      const enPh = authState.pinEnabled
        ? (authState.unlocked ? "Current PIN (optional while unlocked)" : "Current PIN (required when PIN is enabled)")
        : "Not needed (no PIN set)";
      curPinInp.dataset.i18nPhOrig = enPh;
      curPinInp.placeholder = t(`placeholderMap.${enPh}`, enPh);
    }

    if (app && typeof app.applyAuthUi === "function") {
      try {
        app.applyAuthUi({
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
      const resp = await fetch(apiUrl("/api/auth/status"));
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const res = await resp.json();
      if (!res || !res.ok) throw new Error(res?.error || "Invalid auth status");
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
        if (lbl) lbl.textContent = (window.LanMapI18n?.t?.("ui.authNewPinLabel", "New Admin PIN (min {n} characters)") || "New Admin PIN (min {n} characters)").replace("{n}", String(res.pinMinLength));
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
    } catch {
      authState.serverReachable = false;
      authState.pinEnabled = false;
      authState.unlocked = true;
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
      showBoxMsg("pin-modal-msg", "err", window.LanMapCore.serverText("authEnterPin", "Enter your Admin PIN"));
      inp?.focus();
      return;
    }
    showBoxMsg("pin-modal-msg", "", "");
    if (btn) btn.disabled = true;
    try {
      const resp = await fetch(apiUrl("/api/auth/unlock"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ pin })
      });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok || !res.token) {
        throw window.LanMapCore.errorFrom(res, resp.status);
      }
      setAuthToken(res.token);
      authState.pinEnabled = true;
      authState.unlocked = true;
      setLocalReadOnlyOverride(false);
      closePinModal();
      applyAuthState();
      window.LanMapI18n?.loadOverrides?.();
      window.LanNocModules?.mountModulesCard?.();  // the module switches could not be read before signing in
      app?.flashBanner?.(window.LanMapI18n?.t?.("ui.adminUnlockedBanner", "🔓 Admin mode unlocked") || "🔓 Admin mode unlocked", 4000);
    } catch (err) {
      const m = String(err?.message || "");
      const msg = /failed to fetch/i.test(m) ? window.LanMapCore.serverText("failedToFetch", m) : m;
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
        await fetch(apiUrl("/api/auth/lock"), { method: "POST" });
      } catch {
        // Ignore network errors while locking locally
      }
      setAuthToken("");
      authState.unlocked = false;
      setLocalReadOnlyOverride(null);
      applyAuthState();
      app?.flashBanner?.(window.LanMapI18n?.t?.("ui.adminLockedBanner", "🔒 Admin session locked (Read-Only mode)") || "🔒 Admin session locked (Read-Only mode)", 4000);
      return;
    }
    const nextRo = !isReadOnly();
    setLocalReadOnlyOverride(nextRo);
    applyAuthState();
    app?.flashBanner?.(
      nextRo
        ? (window.LanMapI18n?.t?.("ui.readOnlyEnabledBanner", "👁 Read-Only viewer mode enabled") || "👁 Read-Only viewer mode enabled")
        : (window.LanMapI18n?.t?.("ui.adminEnabledBanner", "🔓 Admin edit mode enabled") || "🔓 Admin edit mode enabled"),
      3500
    );
  }

  async function saveReadOnlyDefault() {
    const chk = byId("set-readonly-default");
    if (!chk) return;
    const nextVal = Boolean(chk.checked);
    showBoxMsg("set-auth-msg", "", "");
    try {
      const resp = await fetch(apiUrl("/api/settings"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ security: { readOnlyDefault: nextVal } })
      });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok) throw window.LanMapCore.errorFrom(res, resp.status);
      localReadOnlyOverride = null;
      onSettingsLoaded(res);
      showBoxMsg("set-auth-msg", "ok", window.LanMapCore.serverText("v24SavedOk", "✓ Saved."));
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
      showBoxMsg("set-auth-msg", "err", (window.LanMapI18n?.t?.("ui.authPinTooShort", "The Admin PIN must be at least {n} characters.") || "The Admin PIN must be at least {n} characters.").replace("{n}", String(minLen)));
      newEl?.focus();
      return;
    }

    if (btn) btn.disabled = true;
    try {
      const resp = await fetch(apiUrl("/api/auth/set-pin"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ currentPin, newPin })
      });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok) throw window.LanMapCore.errorFrom(res, resp.status);
      if (res.token) setAuthToken(res.token);
      if (curEl) curEl.value = "";
      if (newEl) newEl.value = "";
      localReadOnlyOverride = false;
      await refreshAuthStatus();
      showBoxMsg("set-auth-msg", "ok", window.LanMapI18n?.t?.("ui.pinSavedUnlocked", "✓ Admin PIN saved and session unlocked.") || "✓ Admin PIN saved and session unlocked.");
    } catch (err) {
      showBoxMsg("set-auth-msg", "err", `⚠ ${err.message}`);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  // ==================== 1. IPAM Visual Subnet Grid ====================

  function getSubnetPrefix(data) {
    const raw = String(data?.meta?.subnet || "").trim();
    const m = raw.match(/^(\d{1,3}\.\d{1,3}\.\d{1,3})(?:\.\d{1,3})?(?:\/\d{1,2})?$/);
    if (m) return m[1];
    const gw = String(data?.meta?.gateway || "").trim();
    const gm = gw.match(/^(\d{1,3}\.\d{1,3}\.\d{1,3})\.\d{1,3}$/);
    return gm ? gm[1] : "192.168.0";
  }

  function parseDhcpPool(routerMeta, prefix) {
    const pool = routerMeta?.dhcpPool;
    if (!pool || typeof pool !== "object") return null;
    const parseOctet = (val) => {
      if (typeof val === "number" && val >= 1 && val <= 254) return Math.floor(val);
      const s = String(val || "").trim();
      if (/^\d{1,3}$/.test(s)) {
        const n = Number(s);
        return n >= 1 && n <= 254 ? n : null;
      }
      if (s.startsWith(prefix + ".")) {
        const n = Number(s.slice(prefix.length + 1));
        return Number.isInteger(n) && n >= 1 && n <= 254 ? n : null;
      }
      return null;
    };
    const startOct = parseOctet(pool.start);
    const endOct = parseOctet(pool.end);
    if (!startOct || !endOct) return null;
    return {
      startOctet: Math.min(startOct, endOct),
      endOctet: Math.max(startOct, endOct),
      startIp: `${prefix}.${Math.min(startOct, endOct)}`,
      endIp: `${prefix}.${Math.max(startOct, endOct)}`
    };
  }

  function jumpToNodeOnMap(nodeId, conflictBanner) {
    const node = app?.getNode?.(nodeId);
    if (!node || !app) return;
    app.setSelected?.({ kind: "node", id: nodeId });
    app.switchTab?.("map");
    const wrap = app.getCanvasWrap?.();
    const v = app.getView?.();
    if (wrap && v) {
      const rect = wrap.getBoundingClientRect();
      app.setView?.({
        x: rect.width / 2 - node.x * v.scale,
        y: rect.height / 2 - node.y * v.scale,
        scale: v.scale
      });
      app.applyTransform?.();
    }
    app.render?.();
    app.renderInspector?.();
    if (conflictBanner) {
      app.flashBanner?.(conflictBanner, 6000);
    }
  }

  let ipamSelectedBlock = 0;

  function ipToInt(ip) {
    const p = String(ip || "").trim().split(".");
    if (p.length !== 4) return null;
    let v = 0;
    for (let i = 0; i < 4; i++) {
      const o = Number(p[i]);
      if (!Number.isInteger(o) || o < 0 || o > 255) return null;
      v = ((v << 8) | o) >>> 0;
    }
    return v;
  }

  function intToIp(num) {
    return [
      (num >>> 24) & 255,
      (num >>> 16) & 255,
      (num >>> 8) & 255,
      num & 255
    ].join(".");
  }

  function parseCidr(cidrStr) {
    const m = String(cidrStr || "").trim().match(/^(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})\/(\d{1,2})$/);
    if (!m) return null;
    const rawInt = ipToInt(m[1]);
    const maskLen = Number(m[2]);
    // /8 to /32 (it silently dropped anything shorter than /16 and rejected /31 and /32)
    if (rawInt === null || !Number.isInteger(maskLen) || maskLen < 8 || maskLen > 32) return null;
    const mask = maskLen === 0 ? 0 : (0xffffffff << (32 - maskLen)) >>> 0;
    const netInt = (rawInt & mask) >>> 0;
    const size = Math.pow(2, 32 - maskLen);
    const bcastInt = (netInt + size - 1) >>> 0;
    const p2p = maskLen >= 31; // /31 point-to-point and /32 host routes have no network / broadcast address
    return {
      cidr: `${intToIp(netInt)}/${maskLen}`,
      maskLen,
      netInt,
      bcastInt,
      firstHostInt: p2p ? netInt : (netInt + 1) >>> 0,
      lastHostInt: p2p ? bcastInt : (bcastInt - 1) >>> 0,
      totalHosts: p2p ? size : Math.max(0, size - 2),
      basePrefix: intToIp(netInt).split(".").slice(0, 3).join(".")
    };
  }

  function renderIpamGrid() {
    const gridEl = byId("ipam-grid");
    const summaryEl = byId("ipam-summary");
    if (!gridEl) return;
    const tt = (k, fb) => window.LanMapI18n?.t?.(k, fb) || fb;
    const ipv6On = Boolean(window.LanMapApp?.isIpv6Enabled?.());

    let pagerEl = byId("ipam-block-pager");
    if (!pagerEl && gridEl.parentNode) {
      pagerEl = document.createElement("div");
      pagerEl.id = "ipam-block-pager";
      pagerEl.style.cssText = "display:none;flex-wrap:wrap;gap:6px;margin-bottom:10px";
      gridEl.parentNode.insertBefore(pagerEl, gridEl);
    }

    const data = app?.getData?.() || { meta: {}, nodes: [], links: [] };
    const defaultPrefix = getSubnetPrefix(data);
    const defaultCidr = `${defaultPrefix}.0/24`;
    const configuredNets = Array.isArray(data.meta?.networks) ? data.meta.networks : [];
    const entries = [];
    const seenCidrs = new Set();
    const parsedConfigured = [];

    for (const net of configuredNets) {
      const p = parseCidr(net?.cidr);
      if (!p || seenCidrs.has(p.cidr)) continue;
      seenCidrs.add(p.cidr);
      parsedConfigured.push(p);
      entries.push({
        value: p.cidr,
        label: `${net.name || p.cidr} — ${p.cidr}${net.site ? ` (${net.site})` : ""}`,
        meta: net,
        parsed: p
      });
    }

    const isCoveredByConfigured = (ipInt) => parsedConfigured.some(p => ipInt >= p.netInt && ipInt <= p.bcastInt);
    const autoPrefixes = new Set();
    const defInt = ipToInt(`${defaultPrefix}.1`);
    if (defInt !== null && !isCoveredByConfigured(defInt)) autoPrefixes.add(defaultPrefix);
    for (const n of (data.nodes || [])) {
      for (const rawIp of (n.ips || [])) {
        const ip = String(rawIp || "").trim();
        if (isValidIpv4(ip)) {
          const iv = ipToInt(ip);
          if (iv !== null && !isCoveredByConfigured(iv)) {
            autoPrefixes.add(ip.split(".").slice(0, 3).join("."));
          }
        }
      }
    }
    for (const pfx of [...autoPrefixes].sort()) {
      const cidr = `${pfx}.0/24`;
      if (seenCidrs.has(cidr)) continue;
      seenCidrs.add(cidr);
      const p = parseCidr(cidr);
      entries.push({ value: cidr, label: cidr, meta: null, parsed: p });
    }
    if (!entries.length) {
      const p = parseCidr(defaultCidr);
      entries.push({ value: defaultCidr, label: defaultCidr, meta: null, parsed: p });
    }

    const subnetSel = byId("ipam-subnet-select");
    let selectedVal = entries[0].value;
    if (subnetSel) {
      const prevVal = subnetSel.value;
      const opts = entries.map(e => `<option value="${esc(e.value)}">${esc(e.label)}</option>`);
      if (ipv6On) {
        opts.push(`<option value="__ipv6__">🌐 ${esc(tt("ui.ipv6Addresses", "IPv6 Addresses"))}</option>`);
      }
      subnetSel.innerHTML = opts.join("");
      const validSet = new Set(entries.map(e => e.value));
      if (ipv6On) validSet.add("__ipv6__");
      selectedVal = (prevVal && validSet.has(prevVal)) ? prevVal : entries[0].value;
      subnetSel.value = selectedVal;
      if (!subnetSel.dataset.bound) {
        subnetSel.dataset.bound = "1";
        subnetSel.addEventListener("change", () => { ipamSelectedBlock = 0; renderIpamGrid(); });
      }
    }

    if (selectedVal === "__ipv6__" && ipv6On) {
      if (pagerEl) pagerEl.style.display = "none";
      const v6Rows = [];
      for (const n of (data.nodes || [])) {
        const addrs = new Set();
        for (const a of (n.ipv6 || [])) { if (String(a || "").trim()) addrs.add(String(a).trim()); }
        for (const a of (n.ips || [])) { const s = String(a || "").trim(); if (s.includes(":")) addrs.add(s); }
        if (addrs.size) v6Rows.push({ node: n, addrs: [...addrs] });
      }
      const v6Nets = configuredNets.filter(x => x.ipv6Cidr);
      if (summaryEl) {
        summaryEl.classList.add("ipam-summary");
        summaryEl.innerHTML = [
          `<span><b>IPv6</b></span>`,
          `<span>${esc(tt("ui.devices", "devices"))}: <b>${v6Rows.length}</b></span>`,
          v6Nets.length ? `<span>${esc(tt("ui.configuredLabel", "Configured"))} CIDRs: <b>${v6Nets.map(x => esc(x.ipv6Cidr)).join(", ")}</b></span>` : ""
        ].filter(Boolean).join("");
      }
      gridEl.innerHTML = v6Rows.length
        ? v6Rows.map(({ node, addrs }) => `
            <button type="button" class="ipam-cell ${node.online === false ? "ip-offline" : "ip-online"}" data-nid="${esc(node.id)}" style="grid-column:span 2;text-align:left">
              <div class="ipam-cell-top"><span class="ipam-oct">${esc(node.label || node.id)}</span>${node.site ? `<span class="ipam-badges">${esc(node.site)}</span>` : ""}</div>
              <div class="ipam-cell-lbl" style="font-family:monospace;font-size:10px">${addrs.map(a => esc(a)).join("<br/>")}</div>
            </button>
          `).join("")
        : `<div class="hint" style="grid-column:1/-1;padding:18px;text-align:center">${esc(tt("ui.noIpv6Assigned", "No IPv6 addresses assigned to devices yet. Edit any device in the Inspector to add IPv6 addresses."))}</div>`;
      return;
    }

    const activeEntry = entries.find(e => e.value === selectedVal) || entries[0];
    const cidrObj = activeEntry.parsed;
    const netMeta = activeEntry.meta;
    const prefix = cidrObj.basePrefix;
    const routerMeta = getRouterMeta(data);
    const dhcpPool = cidrObj.maskLen === 24 ? parseDhcpPool(routerMeta, prefix) : null;
    const filterVal = byId("ipam-filter")?.value || "all";

    const nodesByIp = new Map();
    const outOfSubnetNodes = [];
    for (const node of (data.nodes || [])) {
      const seenIpForNode = new Set();
      for (const rawIp of (node.ips || [])) {
        const ip = String(rawIp || "").trim();
        if (!ip || seenIpForNode.has(ip)) continue;
        seenIpForNode.add(ip);
        const iv = ipToInt(ip);
        if (iv !== null && iv >= cidrObj.netInt && iv <= cidrObj.bcastInt) {
          if (!nodesByIp.has(ip)) nodesByIp.set(ip, []);
          nodesByIp.get(ip).push(node);
        } else if (isValidIpv4(ip)) {
          outOfSubnetNodes.push({ ip, node });
        }
      }
    }

    const newMacs = app?.getDiscoveredNewMacs?.() || [];
    const unmappedByIp = new Map();
    for (const dev of newMacs) {
      for (const rawIp of (dev?.ips || [])) {
        const ip = String(rawIp || "").trim();
        const iv = ipToInt(ip);
        if (iv === null || iv < cidrObj.netInt || iv > cidrObj.bcastInt) continue;
        if (!unmappedByIp.has(ip)) unmappedByIp.set(ip, []);
        unmappedByIp.get(ip).push(dev);
      }
    }

    let usedCount = 0;
    let freeCount = 0;
    let offlineCount = 0;
    let conflictCount = 0;
    let unmappedCount = 0;
    let staticCount = 0;

    // Count from the address maps instead of walking every host, so a /16 or larger stays fast.
    const inHosts = (ip) => { const iv = ipToInt(ip); return iv !== null && iv >= cidrObj.firstHostInt && iv <= cidrObj.lastHostInt; };
    for (const [ip, mapped] of nodesByIp) {
      if (!inHosts(ip)) continue;
      usedCount++;
      if (mapped.length >= 2) conflictCount++;
      if (mapped.every(n => n.online === false)) offlineCount++;
      if (mapped.some(n => resolveNodeDhcpStatic(n, routerMeta) === true)) staticCount++;
    }
    for (const ip of unmappedByIp.keys()) {
      if (inHosts(ip) && !nodesByIp.has(ip)) unmappedCount++;
    }
    freeCount = Math.max(0, cidrObj.totalHosts - usedCount - unmappedCount);

    let rangeStart = cidrObj.firstHostInt;
    let rangeEnd = cidrObj.lastHostInt;
    if (pagerEl) {
      if (cidrObj.totalHosts > 254) {
        const numBlocks = Math.ceil((cidrObj.bcastInt - cidrObj.netInt + 1) / 256);
        if (ipamSelectedBlock >= numBlocks) ipamSelectedBlock = 0;
        const blockStart = (cidrObj.netInt + ipamSelectedBlock * 256) >>> 0;
        // whole block (.0–.255 are ordinary hosts inside a /23 or larger); only the network's own first/last are left out
        rangeStart = Math.max(cidrObj.firstHostInt, blockStart);
        rangeEnd = Math.min(cidrObj.lastHostInt, (blockStart + 255) >>> 0);
        const usedPerBlock = new Map();
        for (const ip of nodesByIp.keys()) {
          const iv = ipToInt(ip);
          if (iv === null || iv < cidrObj.netInt || iv > cidrObj.bcastInt) continue;
          const b = Math.floor((iv - cidrObj.netInt) / 256);
          usedPerBlock.set(b, (usedPerBlock.get(b) || 0) + 1);
        }
        const blkLabel = (b) => {
          const bPfx = intToIp((cidrObj.netInt + b * 256) >>> 0).split(".").slice(0, 3).join(".");
          const u = usedPerBlock.get(b) || 0;
          return `${bPfx}.0/24${u ? ` (${u})` : ""}`;
        };
        if (numBlocks <= 32) {
          const pills = [];
          for (let b = 0; b < numBlocks; b++) {
            pills.push(`<button type="button" class="btn xs${b === ipamSelectedBlock ? " primary" : ""}" data-ipam-blk="${b}">${esc(blkLabel(b))}</button>`);
          }
          pagerEl.innerHTML = pills.join("");
        } else {
          // more than 32 blocks used to leave the rest unreachable: step through them, or pick one that is in use
          const usedBlocks = [...usedPerBlock.keys()].sort((a, b) => a - b).slice(0, 2000);
          pagerEl.innerHTML = `
            <button type="button" class="btn xs" data-ipam-blk="${Math.max(0, ipamSelectedBlock - 1)}" ${ipamSelectedBlock <= 0 ? "disabled" : ""}>◀</button>
            <span class="hint" style="margin:0 4px;font-family:ui-monospace,monospace">${esc(blkLabel(ipamSelectedBlock))} · ${ipamSelectedBlock + 1} / ${numBlocks}</span>
            <button type="button" class="btn xs" data-ipam-blk="${Math.min(numBlocks - 1, ipamSelectedBlock + 1)}" ${ipamSelectedBlock >= numBlocks - 1 ? "disabled" : ""}>▶</button>
            ${usedBlocks.length ? `<select class="btn xs" data-ipam-blk-sel aria-label="/24">${usedBlocks.map((b) => `<option value="${b}" ${b === ipamSelectedBlock ? "selected" : ""}>${esc(blkLabel(b))}</option>`).join("")}</select>` : ""}`;
          pagerEl.querySelector("[data-ipam-blk-sel]")?.addEventListener("change", (ev) => {
            ipamSelectedBlock = Number(ev.target.value) || 0;
            renderIpamGrid();
          });
        }
        pagerEl.style.display = "flex";
        pagerEl.querySelectorAll("button[data-ipam-blk]").forEach(btn => {
          btn.addEventListener("click", () => {
            ipamSelectedBlock = Number(btn.dataset.ipamBlk) || 0;
            renderIpamGrid();
          });
        });
      } else {
        pagerEl.style.display = "none";
      }
    }

    const cells = [];
    for (let iv = rangeStart; iv <= rangeEnd; iv++) {
      const fullIp = intToIp(iv);
      const oct = iv & 255;
      const mapped = nodesByIp.get(fullIp) || [];
      const unmapped = unmappedByIp.get(fullIp) || [];
      const inPool = Boolean(dhcpPool && oct >= dhcpPool.startOctet && oct <= dhcpPool.endOctet);
      const hasStatic = mapped.some(n => resolveNodeDhcpStatic(n, routerMeta) === true);
      const hasDynamicFlag = mapped.some(n => resolveNodeDhcpStatic(n, routerMeta) === false);
      const hasPortForward = mapped.some(n => Array.isArray(n.portForwards) && n.portForwards.length > 0);

      let kind = "free";
      if (mapped.length >= 2) {
        kind = "conflict";
      } else if (mapped.length === 1) {
        kind = mapped[0].online === false ? "offline" : "online";
      } else if (unmapped.length > 0) {
        kind = "unmapped";
      }

      let visible = true;
      if (filterVal === "used") visible = mapped.length > 0 || unmapped.length > 0;
      else if (filterVal === "free") visible = kind === "free";
      else if (filterVal === "offline") visible = mapped.some(n => n.online === false);
      else if (filterVal === "conflicts") visible = kind === "conflict";
      else if (filterVal === "dhcp") {
        visible = unmapped.length > 0 || hasDynamicFlag || (inPool && !hasStatic);
      }
      if (!visible) continue;

      const statusCls = kind === "conflict"
        ? "ip-conflict"
        : (kind === "online"
          ? "ip-online"
          : (kind === "offline"
            ? "ip-offline"
            : (kind === "unmapped" ? "ip-unmapped" : "ip-free")));

      let subLabel = window.LanMapI18n?.t?.("ui.free", "Free") || "Free";
      let tipParts = [fullIp];
      let attrs = `data-ip="${esc(fullIp)}" data-octet="${oct}"`;

      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      if (kind === "conflict") {
        const names = mapped.map(n => n.label || n.id);
        subLabel = t("ui.ipamConflictSub", "⚠ {n}x Conflict").replace("{n}", String(mapped.length));
        tipParts.push(`${t("ui.ipamConflictUpper", "CONFLICT:")} ${names.join(" / ")}`);
        attrs += ` data-nid="${esc(mapped[0].id)}" data-conflict="${esc(names.join(", "))}"`;
      } else if (mapped.length === 1) {
        const n = mapped[0];
        subLabel = n.label || n.id;
        tipParts.push(n.label || n.id);
        if (n.vendor) tipParts.push(n.vendor);
        if (n.mac) tipParts.push(n.mac);
        tipParts.push(n.online === false ? t("ui.offlineWord", "Offline") : (n.online === true ? t("ui.onlineWord", "Online") : t("ui.mappedWord", "Mapped")));
        if (hasStatic) tipParts.push(t("ui.staticDhcp", "Static DHCP"));
        else if (hasDynamicFlag) tipParts.push(t("ui.dynamicDhcp", "Dynamic DHCP"));
        if (hasPortForward) tipParts.push(t("ui.portForwardsCount", "{n} port forward(s)").replace("{n}", String(n.portForwards.length)));
        attrs += ` data-nid="${esc(n.id)}"`;
      } else if (unmapped.length > 0) {
        const d = unmapped[0];
        subLabel = d.hostname || d.macInfo?.company || d.vendor || d.mac || t("ui.newMacWord", "New MAC");
        tipParts.push(`${t("ui.unmappedActiveDev", "Unmapped active device:")} ${subLabel}`, d.mac || "");
        attrs += ` data-unmapped-ip="${esc(fullIp)}"`;
      } else {
        tipParts.push(inPool ? t("ui.freeInDhcpPool", "Free (inside DHCP pool)") : t("ui.freeIpClickAdd", "Free IP — click to add device"));
        attrs += ` data-free-ip="${esc(fullIp)}"`;
      }

      if (inPool) tipParts.push(`${t("ui.dhcpPoolLabel", "DHCP Pool")} (${dhcpPool.startIp}–${dhcpPool.endIp})`);

      const badgeIcons = [
        hasStatic ? `<span title="${esc(t("ui.staticDhcpResTitle", "Static DHCP Reservation"))}">📌</span>` : "",
        hasPortForward ? `<span title="${esc(t("ui.hasPortFwdTitle", "Has Port Forwarding Rule"))}">🌍</span>` : ""
      ].filter(Boolean).join("");

      cells.push(`
        <button type="button" class="ipam-cell ${statusCls}${inPool ? " in-pool" : ""}" ${attrs} title="${esc(tipParts.filter(Boolean).join(" · "))}">
          <div class="ipam-cell-top">
            <span class="ipam-oct">.${oct}</span>
            ${badgeIcons ? `<span class="ipam-badges">${badgeIcons}</span>` : ""}
          </div>
          <div class="ipam-cell-lbl">${esc(subLabel)}</div>
        </button>
      `);
    }

    if (summaryEl) {
      const chips = [
        `<span><b>${esc(cidrObj.cidr)}</b>${netMeta?.name ? ` · ${esc(netMeta.name)}` : ""}</span>`,
        netMeta?.site ? `<span>${esc(tt("ui.siteLabel", "Site"))}: <b>${esc(netMeta.site)}</b></span>` : "",
        netMeta?.vlan ? `<span>VLAN: <b>${esc(netMeta.vlan)}</b></span>` : "",
        netMeta?.gateway ? `<span>GW: <b>${esc(netMeta.gateway)}</b></span>` : "",
        `<span>${esc(tt("ui.used", "Used"))}: <b style="color:var(--green)">${usedCount}</b></span>`,
        `<span>${esc(tt("ui.free", "Free"))}: <b>${freeCount}</b></span>`,
        `<span>${esc(tt("ui.offline", "Offline"))}: <b style="color:${offlineCount ? "var(--red)" : "inherit"}">${offlineCount}</b></span>`,
        `<span>${esc(tt("ui.conflicts", "Conflicts"))}: <b style="color:${conflictCount ? "var(--red)" : "inherit"}">${conflictCount}</b></span>`,
        `<span>${esc(tt("ui.unmapped", "Unmapped"))}: <b style="color:${unmappedCount ? "var(--amber)" : "inherit"}">${unmappedCount}</b></span>`,
        `<span>${esc(tt("ui.staticDhcp", "Static DHCP"))}: <b>${staticCount}</b></span>`
      ].filter(Boolean);
      if (dhcpPool) {
        chips.push(`<span>${esc(tt("ui.dhcpPoolLabel", "DHCP Pool"))}: <b>${esc(dhcpPool.startIp)} – ${esc(dhcpPool.endIp)}</b></span>`);
      }
      if (outOfSubnetNodes.length) {
        chips.push(`<span title="${esc(outOfSubnetNodes.map(x => `${x.node.label}: ${x.ip}`).join(", "))}">${esc(tt("ui.otherSubnets", "Other subnets"))}: <b>${outOfSubnetNodes.length}</b></span>`);
      }
      summaryEl.classList.add("ipam-summary");
      summaryEl.innerHTML = chips.join("");
    }

    gridEl.innerHTML = cells.length
      ? cells.join("")
      : `<div class="hint" style="grid-column:1/-1;padding:18px;text-align:center">${esc(tt("ui.noIpamMatch", "No IP addresses match the selected IPAM filter."))}</div>`;
  }

  // ==================== 3. WAN Latency & Jitter Card ====================

  function buildWanLatencyChartSvg(history) {
    const samples = Array.isArray(history) ? history.filter(s => s && typeof s === "object") : [];
    if (samples.length < 2) {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      const note = wanLatencyState.enabled === false
        ? t("ui.wanLatDisabled", "WAN latency monitoring is disabled in Settings.")
        : (samples.length === 1
          ? t("ui.wanLatOneSample", "1 latency sample collected — click Refresh or wait ~60s for trend chart.")
          : t("ui.wanLatNoHistory", "No WAN latency history yet — click Refresh to run a quick burst probe."));
      return `<div class="hint" style="padding:26px 12px;text-align:center">${esc(note)}</div>`;
    }

    const W = 560, H = 172, padL = 42, padR = 12, padT = 14, padB = 24;
    const uW = W - padL - padR;
    const uH = H - padT - padB;

    let maxV = 10;
    for (const s of samples) {
      if (typeof s.gwMs === "number" && Number.isFinite(s.gwMs)) maxV = Math.max(maxV, s.gwMs);
      if (typeof s.wanMs === "number" && Number.isFinite(s.wanMs)) maxV = Math.max(maxV, s.wanMs);
    }
    maxV = Math.ceil(maxV * 1.18);

    const gridYs = [0, 0.5, 1].map(frac => {
      const y = padT + uH * (1 - frac);
      const val = maxV * frac;
      const lbl = val >= 100 ? val.toFixed(0) : val.toFixed(1);
      return `
        <line x1="${padL}" y1="${y.toFixed(1)}" x2="${W - padR}" y2="${y.toFixed(1)}" stroke="var(--border)" stroke-dasharray="${frac === 0 ? "" : "3 3"}" stroke-width="1" />
        <text x="${padL - 6}" y="${(y + 3).toFixed(1)}" text-anchor="end" fill="var(--muted)" font-size="9.5">${esc(lbl)}</text>
      `;
    }).join("");

    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    const seriesDefs = [
      { label: t("ui.wanSeriesLbl", "WAN (1.1.1.1 ms)"), color: "#38bdf8", get: s => s.wanMs },
      { label: t("ui.gwSeriesLbl", "Gateway (ms)"), color: "#34d399", get: s => s.gwMs }
    ];

    const seriesSvg = seriesDefs.map(sd => {
      const segments = [];
      let currentSeg = [];
      const dots = [];
      samples.forEach((s, idx) => {
        const raw = sd.get(s);
        if (raw === null || raw === undefined || !Number.isFinite(Number(raw))) {
          if (currentSeg.length >= 2) segments.push(currentSeg);
          currentSeg = [];
          return;
        }
        const v = Math.max(0, Number(raw));
        const x = padL + (idx / (samples.length - 1)) * uW;
        const y = padT + uH - (v / maxV) * uH;
        currentSeg.push(`${x.toFixed(1)},${y.toFixed(1)}`);
        const tsLbl = fmtTimeShort(s.ts);
        dots.push(
          `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="2.3" fill="${sd.color}" fill-opacity="0.9"><title>${esc(sd.label)}: ${esc(fmtMs(v))} ms${tsLbl ? " (" + esc(tsLbl) + ")" : ""}</title></circle>`
        );
      });
      if (currentSeg.length >= 2) segments.push(currentSeg);

      const polylines = segments.map(seg =>
        `<polyline points="${seg.join(" ")}" fill="none" stroke="${sd.color}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" />`
      ).join("");
      return `${polylines}${dots.join("")}`;
    }).join("");

    const firstT = fmtTimeShort(samples[0].ts);
    const midT = fmtTimeShort(samples[Math.floor(samples.length / 2)].ts);
    const lastT = fmtTimeShort(samples[samples.length - 1].ts);

    const legend = seriesDefs.map(sd =>
      `<span style="display:inline-flex;align-items:center;gap:5px;font-size:11px;color:var(--muted)"><span style="width:10px;height:3px;border-radius:2px;background:${sd.color}"></span>${esc(sd.label)}</span>`
    ).join("");

    return `
      <div style="display:flex;gap:14px;flex-wrap:wrap;margin-bottom:4px">${legend}</div>
      <svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;display:block" aria-label="${esc(t("ui.wanLatChartAria", "WAN latency and gateway latency chart"))}">
        ${gridYs}
        ${seriesSvg}
        <text x="${padL}" y="${H - 6}" text-anchor="start" fill="var(--muted)" font-size="9.5">${esc(firstT)}</text>
        <text x="${padL + uW / 2}" y="${H - 6}" text-anchor="middle" fill="var(--muted)" font-size="9.5">${esc(midT)}</text>
        <text x="${W - padR}" y="${H - 6}" text-anchor="end" fill="var(--muted)" font-size="9.5">${esc(lastT)}</text>
      </svg>
    `;
  }

  function renderWanLatencyDom() {
    const kpiEl = byId("wan-lat-kpi");
    const chartEl = byId("wan-lat-chart");
    const cur = wanLatencyState.current;

    if (kpiEl) {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      const lossVal = cur?.wanLossPct;
      const lossColor = lossVal == null ? "inherit" : (Number(lossVal) > 0 ? "var(--red)" : "var(--green)");
      kpiEl.innerHTML = `
        <div class="hud-stat" title="${esc(cur?.gwIp ? `${t("ui.gatewayWord", "Gateway")} ${cur.gwIp}` : t("ui.gatewayRtt", "Gateway RTT"))}"><span class="hint">${esc(t("textMap.Gateway ms", "Gateway ms"))}</span><strong style="color:#34d399">${esc(fmtMs(cur?.gwMs))} <small>ms</small></strong></div>
        <div class="hud-stat" title="${esc(cur?.wanTarget || "1.1.1.1")}"><span class="hint">${esc(t("ui.wanMsLabel", "WAN 1.1.1.1 ms"))}</span><strong style="color:#38bdf8">${esc(fmtMs(cur?.wanMs))} <small>ms</small></strong></div>
        <div class="hud-stat"><span class="hint">${esc(t("textMap.Jitter ms", "Jitter ms"))}</span><strong>${esc(fmtMs(cur?.wanJitterMs))} <small>ms</small></strong></div>
        <div class="hud-stat"><span class="hint">${esc(t("textMap.Loss %", "Loss %"))}</span><strong style="color:${lossColor}">${lossVal != null ? esc(fmtNum(lossVal, 0) + "%") : "—"}</strong></div>
        <div class="hud-stat"><span class="hint">${esc(t("ui.dnsMsLabel", "DNS ms"))}</span><strong>${esc(fmtMs(cur?.dnsMs))} <small>ms</small></strong></div>
      `;
    }
    if (chartEl) {
      if (wanLatencyState.error) {
        chartEl.innerHTML = `<div class="hint" style="padding:18px 10px;text-align:center">${esc(wanLatencyState.error)}</div>`;
      } else {
        chartEl.innerHTML = buildWanLatencyChartSvg(wanLatencyState.history);
      }
    }
  }

  function syncWanNodesFromLatency(sample) {
    if (!sample || typeof sample !== "object" || !app) return;
    const hasLoss = sample.wanLossPct !== null && sample.wanLossPct !== undefined && Number.isFinite(Number(sample.wanLossPct));
    const hasDns = sample.dnsMs !== null && sample.dnsMs !== undefined && Number.isFinite(Number(sample.dnsMs));
    if (!hasLoss && !hasDns) return;

    const internetOnline = (hasLoss && Number(sample.wanLossPct) < 100) || hasDns;
    const wanRtt = (sample.wanMs !== null && sample.wanMs !== undefined && Number.isFinite(Number(sample.wanMs)))
      ? Math.round(Number(sample.wanMs))
      : null;

    const data = app.getData?.();
    const nodes = data?.nodes || [];
    const isWanCategory = (n) => app.isWanNode
      ? app.isWanNode(n)
      : Boolean(n && (n.category === "wan" || n.category === "modem"));

    let changed = false;
    for (const node of nodes) {
      if (!isWanCategory(node)) continue;
      if (node.online !== internetOnline) {
        node.online = internetOnline;
        changed = true;
      }
      if (internetOnline) {
        if (sample.ts) node.lastSeen = sample.ts;
        if (node.category === "wan" && wanRtt !== null) {
          node.pingMs = wanRtt;
        }
      }
    }

    if (changed) {
      app.saveData?.(false);
      app.render?.();
      app.renderInspector?.();
    }
  }

  async function renderWanLatencyCard(forceRefresh = false) {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    const seq = ++wanLatFetchSeq;
    const btn = byId("btn-refresh-wan-lat");
    const prevText = btn ? btn.textContent : "";
    if (forceRefresh && btn) {
      btn.disabled = true;
      btn.textContent = t("ui.probingBtn", "⏳ Probing…");
    }
    try {
      const path = forceRefresh ? "/api/wan-latency?refresh=true" : "/api/wan-latency";
      const resp = await fetch(apiUrl(path));
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const res = await resp.json();
      if (seq !== wanLatFetchSeq) return;
      if (!res || !res.ok) throw new Error(res?.error || t("ui.wanLatUnavail", "WAN latency unavailable"));
      wanLatencyState.enabled = res.enabled !== false;
      wanLatencyState.current = res.current || null;
      wanLatencyState.history = Array.isArray(res.history) ? res.history : [];
      wanLatencyState.error = "";
      syncWanNodesFromLatency(wanLatencyState.current);
    } catch (err) {
      if (seq !== wanLatFetchSeq) return;
      wanLatencyState.error = `${t("ui.wanLatUnavail", "WAN latency unavailable")} (${err.message}).`;
    } finally {
      if (forceRefresh && btn) {
        btn.disabled = false;
        btn.textContent = prevText || t("ui.refreshBtn", "🔄 Refresh");
      }
      renderWanLatencyDom();
    }
  }

  // ==================== 4 & 5. SVG Pro Badges & Host Metrics ====================

  function createSvgPill(x, y, text, strokeColor, textColor, tooltipText) {
    const g = document.createElementNS(SVG_NS, "g");
    g.style.pointerEvents = "none";
    const width = Math.min(82, Math.max(18, Math.round(text.length * 5.2 + 9)));
    const height = 12;

    const rect = document.createElementNS(SVG_NS, "rect");
    rect.setAttribute("x", x);
    rect.setAttribute("y", y);
    rect.setAttribute("width", width);
    rect.setAttribute("height", height);
    rect.setAttribute("rx", 6);
    rect.setAttribute("fill", "var(--card-fill, #1c1c21)");
    rect.setAttribute("stroke", strokeColor);
    rect.setAttribute("stroke-width", "1");

    const lbl = document.createElementNS(SVG_NS, "text");
    lbl.setAttribute("x", x + width / 2);
    lbl.setAttribute("y", y + 8.8);
    lbl.setAttribute("text-anchor", "middle");
    lbl.setAttribute("font-size", "8");
    lbl.setAttribute("font-weight", "700");
    lbl.setAttribute("fill", textColor);
    lbl.textContent = text;

    if (tooltipText) {
      const tip = document.createElementNS(SVG_NS, "title");
      tip.textContent = tooltipText;
      g.appendChild(tip);
    }
    g.appendChild(rect);
    g.appendChild(lbl);
    return { el: g, width };
  }

  function summarizeNodeMetricsBadge(m) {
    if (!m || typeof m !== "object") return null;
    if (m.printerState) {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      const prog = typeof m.jobProgress === "number" ? `${Math.round(m.jobProgress)}%` : String(m.printerState).slice(0, 8);
      return {
        text: `🖨 ${prog}`,
        stroke: "#38bdf8",
        fill: "#7dd3fc",
        tip: [
          `${t("ui.printerWord", "Printer:")} ${m.printerState}`,
          m.jobProgress != null ? `${t("ui.jobWord", "Job:")} ${fmtNum(m.jobProgress, 1)}%` : "",
          m.nozzleTemp != null ? `${t("ui.nozzleWord", "Nozzle:")} ${fmtNum(m.nozzleTemp, 1)}°C` : "",
          m.bedTemp != null ? `${t("ui.bedWord", "Bed:")} ${fmtNum(m.bedTemp, 1)}°C` : ""
        ].filter(Boolean).join(" · ")
      };
    }
    if (Array.isArray(m.pools) && m.pools.length) {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      const okCount = m.pools.filter(p => p && p.healthy !== false && String(p.status || "").toUpperCase() === "ONLINE").length;
      const allOk = okCount === m.pools.length;
      return {
        text: `💾 ${okCount}/${m.pools.length}`,
        stroke: allOk ? "#22c55e" : "#f59e0b",
        fill: allOk ? "#4ade80" : "#fbbf24",
        tip: m.pools.map(p => `${p.name}: ${p.status || (p.healthy ? t("ui.onlineUpper", "ONLINE") : t("ui.warnUpper", "WARN"))}`).join("\n")
      };
    }
    const parts = [];
    if (typeof m.tempC === "number") parts.push(`${Math.round(m.tempC)}°C`);
    if (typeof m.cpuPct === "number") parts.push(`${Math.round(m.cpuPct)}%`);
    else if (typeof m.cpuLoad1 === "number") parts.push(`L${Number(m.cpuLoad1).toFixed(1)}`);
    else if (typeof m.memPct === "number") parts.push(`${Math.round(m.memPct)}%`);
    if (!parts.length) return null;
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    return {
      text: parts.join(" · "),
      stroke: typeof m.tempC === "number" && m.tempC >= 75 ? "#ef4444" : "#a78bfa",
      fill: typeof m.tempC === "number" && m.tempC >= 75 ? "#fca5a5" : "#c4b5fd",
      tip: [
        m.cpuPct != null ? `CPU: ${fmtNum(m.cpuPct, 0)}%` : "",
        m.cpuLoad1 != null ? `${t("ui.load1mShort", "Load 1m:")} ${fmtNum(m.cpuLoad1, 2)}` : "",
        m.memPct != null ? `${t("ui.ramShort", "RAM:")} ${fmtNum(m.memPct, 0)}%` : "",
        m.diskPct != null ? `${m.osKind === "windows" ? "C:" : t("ui.diskRootShort", "Disk /:")} ${fmtNum(m.diskPct, 0)}%` : "",
        m.tempC != null ? `${t("ui.tempShort", "Temp:")} ${fmtNum(m.tempC, 1)}°C` : ""
      ].filter(Boolean).join(" · ")
    };
  }

  function renderNodeProBadges(node, gEl, cardW, cardH) {
    if (!node || !gEl) return;
    if (window.LanMapViz?.isCompact?.() || Number(cardH) < 44) return;

    const routerMeta = getRouterMeta();
    const isStatic = resolveNodeDhcpStatic(node, routerMeta) === true;
    const pfList = Array.isArray(node.portForwards) ? node.portForwards : [];
    const metricsPill = summarizeNodeMetricsBadge(node.metrics);

    if (!isStatic && !pfList.length && !metricsPill) return;

    const group = document.createElementNS(SVG_NS, "g");
    group.classList.add("pro-badges");
    group.style.pointerEvents = "none";

    // Top-left straddling border (x = 8..66), safely clear of online dot & svc-pill-svg
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    let topX = 8;
    if (isStatic) {
      const p = createSvgPill(topX, -7, "📌", "#34d399", "#6ee7b7", t("ui.staticDhcpResTitle", "Static DHCP reservation"));
      group.appendChild(p.el);
      topX += p.width + 3;
    }
    if (pfList.length > 0 && topX < 52) {
      const label = pfList.length > 1 ? `🌍 ${pfList.length}` : t("ui.fwdBadge", "🌍 FWD");
      const ruleW = t("ui.ruleWord", "Rule");
      const tip = pfList.map(r => `${r.name || ruleW}: :${r.extPort} → :${r.intPort}/${r.proto || "TCP"}`).join("\n");
      const p = createSvgPill(topX, -7, label, "#38bdf8", "#7dd3fc", tip);
      group.appendChild(p.el);
    }

    // Bottom edge below y=50 text baseline (y = cardH - 3), never overlapping portStats or rssi
    if (metricsPill) {
      const h = Number(cardH) || 56;
      const p = createSvgPill(10, h - 3, metricsPill.text, metricsPill.stroke, metricsPill.fill, metricsPill.tip);
      group.appendChild(p.el);
    }

    gEl.appendChild(group);
  }

  function extractHostname(rawHost) {
    const cleaned = String(rawHost || "").trim();
    if (!cleaned) return "";
    try {
      const withScheme = /^https?:\/\//i.test(cleaned) ? cleaned : `http://${cleaned}`;
      return new URL(withScheme).hostname.toLowerCase();
    } catch {
      return cleaned.replace(/^https?:\/\//i, "").split("/")[0].split(":")[0].toLowerCase();
    }
  }

  function isMetricsEligibleNode(node) {
    if (!node) return false;
    const ports = new Set((node.ports || []).map(Number));
    if (ports.has(9100)) return true;
    if (window.LanMapPrusa?.isPrinter?.(node)) return false;  // it has its own box, with live values
    if (node.metrics && typeof node.metrics === "object") return true;

    const ips = new Set((node.ips || []).map(x => String(x).trim().toLowerCase()));
    const prusaHost = extractHostname(lastSettings?.integrations?.prusaHost);
    const truenasHost = extractHostname(lastSettings?.integrations?.truenasHost);
    const winHosts = String(lastSettings?.integrations?.windowsHost || "").toLowerCase().split(/[,;\s]+/).filter(Boolean);
    if (ports.has(9182) || winHosts.some((h) => ips.has(h))) return true;
    if (prusaHost && ips.has(prusaHost)) return true;
    if (truenasHost && ips.has(truenasHost)) return true;
    return /truenas/i.test(`${node.label || ""} ${node.vendor || ""}`);
  }

  function applyTopologyMetrics(srvTopo) {
    if (!srvTopo || !Array.isArray(srvTopo.nodes)) return;
    const curNodes = app?.getData?.()?.nodes || [];
    const freshById = new Map(srvTopo.nodes.map(n => [n.id, n]));
    for (const n of curNodes) {
      const fresh = freshById.get(n.id);
      if (fresh && fresh.metrics && typeof fresh.metrics === "object") {
        n.metrics = fresh.metrics;
      }
    }
  }

  async function fetchNodeMetrics(nodeId, triggerBtn) {
    if (metricsBusy) return;
    metricsBusy = true;
    const toolbarBtn = byId("btn-node-metrics");
    const btns = [toolbarBtn, triggerBtn].filter(Boolean);
    const prevTexts = btns.map(b => b.textContent);
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    btns.forEach(b => {
      b.disabled = true;
      b.textContent = t("ui.metricsFetching", "⏳ Fetching…");
    });
    try {
      const body = nodeId ? { nodeId } : {};
      const resp = await fetch(apiUrl("/api/node-metrics"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body)
      });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok) throw window.LanMapCore.errorFrom(res, resp.status);
      if (res.topology) {
        app?.mergeServerSnapshot?.(res.topology, { version: res.topology.meta?.version });
        applyTopologyMetrics(res.topology);
      }
      app?.saveData?.(false);
      app?.render?.();
      app?.renderInspector?.();
      const dur = ((Number(res.durationMs) || 0) / 1000).toFixed(1);
      const silent = Array.isArray(res.silent) ? res.silent : [];
      const who = silent.slice(0, 4).map((x) => `${x.name} (${window.LanMapCore.errorText(x)})`).join("; ") + (silent.length > 4 ? ` +${silent.length - 4}` : "");
      app?.flashBanner?.(`${t("ui.metricsUpdated", "📈 Updated metrics for")} ${Number(res.updated) || 0} ${t("ui.hostsInWord", "host(s) in")} ${dur}s`
        + (silent.length ? ` · ⚠ ${window.LanMapCore.serverText("noAnswerFrom", "No answer from: {list}", { list: who })}` : ""), silent.length ? 9000 : 4500);
    } catch (err) {
      app?.flashBanner?.(`${t("ui.metricsFailed", "⚠ Host metrics failed:")} ${window.LanMapI18n?.translateMsg?.(err.message) || err.message}`, 5500);
    } finally {
      metricsBusy = false;
      btns.forEach((b, idx) => {
        if (b && b.isConnected) {
          b.disabled = false;
          b.textContent = prevTexts[idx];
        }
      });
    }
  }

  // ==================== 2. Live Device Diagnostics Drawer ====================

  function formatDiagOutputHtml(mode, res) {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    if (mode === "ping") {
      const lossCol = Number(res.lossPct) > 0 ? "var(--red)" : "var(--green)";
      const rtts = Array.isArray(res.rtts) ? res.rtts.map(Number).filter(Number.isFinite) : [];
      const rttsStr = rtts.length ? rtts.map(r => `${fmtMs(r)}ms`).join(", ") : "—";
      let sparkHtml = "";
      if (rtts.length >= 2) {
        const w = 220, h = 34, pad = 4;
        const mn = Math.min(...rtts), mx = Math.max(...rtts);
        const span = Math.max(0.5, mx - mn);
        const pts = rtts.map((v, i) => {
          const x = pad + (i / Math.max(1, rtts.length - 1)) * (w - pad * 2);
          const y = h - pad - ((v - mn) / span) * (h - pad * 2);
          return [x.toFixed(1), y.toFixed(1)];
        });
        const poly = pts.map(p => p.join(",")).join(" ");
        const dots = pts.map((p, i) => `<circle cx="${p[0]}" cy="${p[1]}" r="2.5" fill="#38bdf8"><title>#${i + 1}: ${fmtMs(rtts[i])} ms</title></circle>`).join("");
        sparkHtml = `<svg viewBox="0 0 ${w} ${h}" style="width:100%;max-width:240px;height:36px;display:block;margin:6px 0 2px;background:var(--panel2);border-radius:6px;border:1px solid rgba(148,163,184,0.16)"><polyline fill="none" stroke="#38bdf8" stroke-width="1.8" stroke-linejoin="round" points="${poly}" />${dots}</svg>`;
      }
      const okLoss = t("ui.diagOkLoss", "{rx}/{tx} ok ({loss}% loss)").replace("{rx}", String(res.received ?? 0)).replace("{tx}", String(res.sent ?? 5)).replace("{loss}", String(fmtNum(res.lossPct, 0)));
      return `<div style="display:flex;justify-content:space-between;gap:8px;font-weight:600"><span>${esc(t("ui.pingWord", "Ping"))} ${esc(res.ip)}</span><span style="color:${lossCol}">${esc(okLoss)}</span></div>${sparkHtml}<div class="hint" style="font-family:ui-monospace,Consolas,monospace;font-size:11px;margin-top:3px">min ${esc(fmtMs(res.minMs))} · avg ${esc(fmtMs(res.avgMs))} · max ${esc(fmtMs(res.maxMs))} · jitter ${esc(fmtMs(res.jitterMs))} ms</div><div class="hint" style="font-size:10.5px;margin-top:2px">RTTs: ${esc(rttsStr)}</div>`;
    }
    if (mode === "ssl") {
      if (!res.found) {
        return `<div style="font-weight:600">🔐 ${esc(t("ui.v27SslTitle", "SSL / TLS Certificate"))} (${esc(res.ip)})</div><div class="hint" style="margin-top:4px">${esc(t("ui.v27SslNotFound", "No HTTPS/TLS certificate found on standard ports."))}</div>`;
      }
      const dl = typeof res.daysLeft === "number" ? res.daysLeft : null;
      const dlColor = dl === null ? "var(--muted)" : dl <= 7 ? "var(--red)" : dl <= 30 ? "#fbbf24" : "var(--green)";
      const dlTxt = dl === null ? "—" : dl < 0 ? `${t("ui.v27SslExpired", "Expired")} (${Math.abs(dl)}d)` : `${dl} ${t("ui.v27SslDaysLeft", "days left")}`;
      const sans = Array.isArray(res.sans) && res.sans.length ? `<div class="hint" style="font-size:10.5px;margin-top:4px;word-break:break-all">SANs: ${esc(res.sans.join(", "))}</div>` : "";
      return `
        <div style="display:flex;justify-content:space-between;gap:8px;font-weight:600;align-items:center">
          <span>🔐 :${esc(res.port)} (${esc(res.tlsVersion || "TLS")})</span>
          <span style="color:${dlColor}">${esc(dlTxt)}</span>
        </div>
        <div class="kv-row" style="font-size:11px;margin-top:4px"><span>${esc(t("ui.v27SslSubject", "Subject"))}</span><span style="text-align:right;word-break:break-all">${esc(res.subject || "—")}</span></div>
        <div class="kv-row" style="font-size:11px"><span>${esc(t("ui.v27SslIssuer", "Issuer"))}</span><span style="text-align:right;word-break:break-all">${esc(res.issuer || "—")}${res.selfSigned ? ` <span class="mac-pill warn">${esc(t("ui.v27SslSelfSigned", "Self-Signed"))}</span>` : ""}</span></div>
        <div class="kv-row" style="font-size:11px"><span>${esc(t("ui.v27SslExpires", "Expires"))}</span><span>${esc(res.notAfter || "—")}</span></div>
        ${sans}
      `;
    }
    if (mode === "ports") {
      const open = Array.isArray(res.openPorts) ? res.openPorts : [];
      const dur = fmtMs(res.durationMs);
      const chips = open.length
        ? open.map(p => {
            const name = WELL_KNOWN_PORTS[Number(p)];
            return `<span class="mac-pill ok">${Number(p)}${name ? " · " + esc(name) : ""}</span>`;
          }).join(" ")
        : `<span class="hint">${esc(t("ui.noOpenPorts", "No open ports detected in common scan list."))}</span>`;
      return `<div style="display:flex;justify-content:space-between;gap:8px;font-weight:600"><span>${esc(t("ui.openPortsCount", "Open Ports ({n})").replace("{n}", String(open.length)))}</span><span class="hint">${esc(res.scannedCount || 26)} ${esc(t("ui.scannedWord", "scanned"))} · ${esc(dur)} ms</span></div><div style="display:flex;flex-wrap:wrap;gap:4px;margin-top:5px">${chips}</div>`;
    }
    if (mode === "traceroute") {
      const hops = Array.isArray(res.hops) ? res.hops : [];
      if (!hops.length) {
        return `<div style="font-weight:600">${esc(t("ui.tracerouteWord", "Traceroute"))} (${esc(res.ip)})</div><div class="hint" style="margin-top:3px">${esc(t("ui.noHopsReturned", "No hops returned (target may block ICMP/UDP or traceroute unavailable)."))}</div>`;
      }
      const rows = hops.map(h => {
        const rttVal = h.rttMs !== undefined ? h.rttMs : h.avgMs;
        const msStr = rttVal !== null && rttVal !== undefined ? `${fmtMs(rttVal)} ms` : "*";
        return `<div class="kv-row" style="font-family:ui-monospace,Consolas,monospace;font-size:11px"><span>#${esc(h.hop)} · ${esc(h.ip || "*")}</span><span>${esc(msStr)}</span></div>`;
      }).join("");
      return `<div style="display:flex;justify-content:space-between;gap:8px;font-weight:600"><span>${esc(t("ui.tracerouteWord", "Traceroute"))} (${esc(res.ip)})</span><span class="hint">${hops.length} ${esc(t("ui.hopsWord", "hop(s)"))}</span></div><div style="margin-top:4px">${rows}</div>`;
    }
    if (mode === "speedtest") {
      const mbps = Number(res.mbps) || 0;
      const kb = Math.round((Number(res.bytesRead) || 0) / 1024);
      const how = res.tool === "iperf3" ? `iperf3 · ↓ ${fmtNum(res.downloadMbps, 0)} · ↑ ${fmtNum(res.uploadMbps, 0)} Mbps`
        : res.tool === "http" ? `HTTP :${res.testedPort} (${kb} KB / ${fmtMs(res.durationMs)} ms)`
        : res.testedPort ? window.LanMapCore.serverText("diagSmallPage", "The web page on port {port} is too small to show the speed of the network. Start iperf3 -s on the device for a real result.", { port: res.testedPort })
        : t("ui.noOpenHttpSpeed", "No open HTTP endpoint for throughput sample");
      const iperfNote = res.iperf3Open
        ? `<span class="mac-pill ok" style="margin-top:4px;display:inline-block">${esc(t("ui.iperfOpen", "iperf3 :5201 OPEN"))}</span>`
        : `<span class="hint" style="font-size:10.5px">${esc(t("ui.iperfClosed", "iperf3 (:5201) closed"))}</span>`;
      return `<div style="display:flex;justify-content:space-between;gap:8px;font-weight:600"><span>${esc(t("ui.lanSpeedTest", "LAN Speed Test"))}</span><span style="color:${mbps > 0 ? "var(--green)" : "var(--muted)"}">${mbps > 0 ? esc(fmtNum(mbps, 2)) + " Mbps" : "—"}</span></div><div class="hint" style="font-size:10.5px;margin-top:3px">${esc(how)}</div><div style="margin-top:3px">${iperfNote}</div>`;
    }
    const hostname = res.hostname ? String(res.hostname) : "";
    const aliases = Array.isArray(res.aliases) ? res.aliases.filter(Boolean) : [];
    const aliasHtml = aliases.length ? `<div class="hint" style="font-size:10.5px;margin-top:2px">${esc(t("ui.aliasesLabel", "Aliases:"))} ${esc(aliases.join(", "))}</div>` : "";
    return `<div style="font-weight:600">${esc(t("ui.reverseDns", "Reverse DNS"))} (${esc(res.ip)})</div><div class="hint" style="font-family:ui-monospace,Consolas,monospace;font-size:11.5px;margin-top:2px;color:${hostname ? "var(--text)" : "var(--muted)"}">${hostname ? esc(hostname) : esc(t("ui.noPtrFound", "No PTR hostname record found"))}</div>${aliasHtml}`;
  }

  async function runDeviceDiagnostic(node, mode, ip, triggerBtn) {
    if (!node || !ip) return;
    const outEl = byId("diag-output");
    const btnPing = byId("btn-diag-ping");
    const btnPorts = byId("btn-diag-ports");
    const btnDns = byId("btn-diag-dns");
    const btnTrace = byId("btn-diag-trace");
    const btnSpeed = byId("btn-diag-speed");
    const allBtns = [btnPing, btnPorts, btnDns, btnTrace, byId("btn-diag-ssl"), btnSpeed].filter(Boolean);
    const prevText = triggerBtn ? triggerBtn.textContent : "";

    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    allBtns.forEach(b => { b.disabled = true; });
    if (triggerBtn) triggerBtn.textContent = t("ui.runningBtn", "⏳ Running…");
    if (outEl) {
      outEl.classList.remove("hidden");
      outEl.innerHTML = `<div class="hint">${esc(t("ui.diagRunningOn", "Running {mode} on {ip}…").replace("{mode}", () => prevText || mode).replace("{ip}", ip))}</div>`;
    }

    let reRendered = false;
    try {
      const savePorts = mode === "ports" && !isReadOnly();
      const resp = await fetch(apiUrl("/api/diagnostics"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ip, mode, nodeId: node.id, savePorts })
      });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok) throw window.LanMapCore.errorFrom(res, resp.status);

      const html = formatDiagOutputHtml(mode, res);
      diagCache.set(node.id, { html, mode, ip });
      if (outEl) {
        outEl.classList.remove("hidden");
        outEl.innerHTML = html;
      }

      if (mode === "ports" && Array.isArray(res.openPorts) && !isReadOnly()) {
        node.ports = [...new Set([...(node.ports || []).map(Number), ...res.openPorts])].sort((x, y) => x - y); // one added by hand stays
        if (res.topology) {
          app?.mergeServerSnapshot?.(res.topology, { version: res.topology.meta?.version });
          const fresh = (res.topology.nodes || []).find(n => n.id === node.id);
          if (fresh && Array.isArray(fresh.ports)) node.ports = fresh.ports;
        }
        app?.saveData?.(false);
        reRendered = true;
        app?.render?.();
        app?.renderInspector?.();
      }
    } catch (err) {
      const trErr = window.LanMapI18n?.translateMsg?.(err.message) || err.message;
      const errHtml = `<div style="color:var(--danger-text)">${esc(t("ui.diagFailedPrefix", "Diagnostic failed:"))} ${esc(trErr)}</div>`;
      diagCache.set(node.id, { html: errHtml, mode, ip });
      if (outEl) {
        outEl.classList.remove("hidden");
        outEl.innerHTML = errHtml;
      }
    } finally {
      if (!reRendered) {
        allBtns.forEach(b => { if (b && b.isConnected) b.disabled = false; });
        if (triggerBtn && triggerBtn.isConnected) triggerBtn.textContent = prevText;
      }
    }
  }

  function renderMetricsBoxHtml(node) {
    if (!isMetricsEligibleNode(node)) return "";
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    const m = node.metrics && typeof node.metrics === "object" ? node.metrics : null;

    let bodyHtml = "";
    if (!m) {
      bodyHtml = `<div class="hint" style="font-size:11px">${t("ui.noHostMetricsYet", "No host metrics fetched yet. Click <b>Fetch Metrics</b> to query live data.")}</div>`;
    } else {
      const rows = [];
      if (m.cpuPct !== null && m.cpuPct !== undefined) {
        rows.push(`<div class="kv-row"><span>CPU</span><span>${esc(fmtNum(m.cpuPct, 0))}%</span></div>`);
      }
      if (m.cpuLoad1 !== null && m.cpuLoad1 !== undefined) {
        rows.push(`<div class="kv-row"><span>${esc(t("ui.cpuLoad1m", "CPU Load (1m)"))}</span><span>${esc(fmtNum(m.cpuLoad1, 2))}</span></div>`);
      }
      if (m.memPct !== null && m.memPct !== undefined) {
        rows.push(`<div class="kv-row"><span>${esc(t("ui.memoryUsed", "Memory Used"))}</span><span>${esc(fmtNum(m.memPct, 1))}%</span></div>`);
      }
      if (m.diskPct !== null && m.diskPct !== undefined && !(Array.isArray(m.disks) && m.disks.length)) {
        rows.push(`<div class="kv-row"><span>${esc(t("ui.rootDisk", "Root Disk (/)"))}</span><span>${esc(fmtNum(m.diskPct, 1))}%</span></div>`);
      }
      if (m.tempC !== null && m.tempC !== undefined) {
        rows.push(`<div class="kv-row"><span>${esc(t("ui.temperatureWord", "Temperature"))}</span><span>${esc(fmtNum(m.tempC, 1))} °C</span></div>`);
      }
      if (m.printerState) {
        rows.push(`<div class="kv-row"><span>${esc(t("ui.printerStateLbl", "Printer State"))}</span><span style="color:var(--accent);font-weight:600">${esc(m.printerState)}</span></div>`);
      }
      if (m.jobProgress !== null && m.jobProgress !== undefined) {
        rows.push(`<div class="kv-row"><span>${esc(t("ui.printProgressLbl", "Print Progress"))}</span><span>${esc(fmtNum(m.jobProgress, 1))}%</span></div>`);
      }
      if (m.nozzleTemp != null || m.bedTemp != null) {
        const noz = m.nozzleTemp != null ? `${fmtNum(m.nozzleTemp, 1)}°C` : "—";
        const bed = m.bedTemp != null ? `${fmtNum(m.bedTemp, 1)}°C` : "—";
        rows.push(`<div class="kv-row"><span>${esc(t("ui.nozzleBedLbl", "Nozzle / Bed"))}</span><span>${esc(noz)} / ${esc(bed)}</span></div>`);
      }
      if (Array.isArray(m.pools) && m.pools.length) {
        const fmtBytes = (b) => {
          const n = Number(b);
          if (!Number.isFinite(n) || n < 0) return "";
          const tb = 1024 ** 4;
          const gb = 1024 ** 3;
          return n >= tb ? `${(n / tb).toFixed(2)} TB` : `${(n / gb).toFixed(1)} GB`;
        };
        const freeLower = t("ui.freeLower", "free");
        const errLower = t("ui.errShort", "err");
        const poolWord = t("ui.poolWord", "Pool");
        for (const pool of m.pools) {
          const ok = pool.healthy !== false && String(pool.status || "").toUpperCase() === "ONLINE";
          const szStr = fmtBytes(pool.sizeBytes);
          const freeStr = fmtBytes(pool.freeBytes);
          const capNote = (freeStr && szStr) ? `${freeStr} ${freeLower} / ${szStr} · ` : (szStr ? `${szStr} · ` : "");
          const errNote = Number(pool.scanErrors) > 0 ? ` (${pool.scanErrors} ${errLower})` : "";
          rows.push(`<div class="kv-row"><span>${esc(poolWord)} ${esc(pool.name || "?")}</span><span style="color:${ok ? "var(--green)" : "var(--amber)"};font-weight:600">${esc(capNote)}${esc(pool.status || (ok ? t("ui.onlineUpper", "ONLINE") : t("ui.degradedUpper", "DEGRADED")))}${esc(errNote)}</span></div>`);
        }
      }
      if (m.diskCount != null) {
        rows.push(`<div class="kv-row"><span>${esc(t("ui.physicalDisksLbl", "Physical Disks"))}</span><span>${esc(m.diskCount)}</span></div>`);
      }
      if (Array.isArray(m.disks) && m.disks.length) {
        const driveWord = t("ui.driveWord", "Drive");
        const gbFree = t("ui.gbFreeSlash", "GB free /");
        for (const d of m.disks) {
          rows.push(`<div class="kv-row"><span>${esc(driveWord)} ${esc(d.drive || "?")}</span><span>${esc(d.freeGb)} ${esc(gbFree)} ${esc(d.sizeGb)} GB (${esc(d.usedPct)}%)</span></div>`);
        }
      }
      if (Array.isArray(m.services) && m.services.length) {
        const svcPills = m.services.map(s => {
          const run = String(s.state || "").toLowerCase() === "running";
          return `<span class="mac-pill ${run ? "ok" : "warn"}">${esc(s.name)}: ${esc(s.state)}</span>`;
        }).join(" ");
        rows.push(`<div style="display:flex;flex-wrap:wrap;gap:4px;margin-top:4px">${svcPills}</div>`);
      }
      if (m.error) {
        rows.push(`<div class="hint" style="color:var(--amber);font-size:11px">${esc(t("ui.notePrefix", "Note:"))} ${esc(window.LanMapI18n?.translateMsg?.(m.error) || m.error)}</div>`);
      }
      if (m.updatedAt) {
        const tsStr = app?.formatScanTime ? app.formatScanTime(m.updatedAt) : m.updatedAt;
        rows.push(`<div class="kv-row"><span>${esc(t("ui.updatedWord", "Updated"))}</span><span>${esc(tsStr)}</span></div>`);
      }
      bodyHtml = rows.join("") || `<div class="hint" style="font-size:11px">${esc(t("ui.metricsNoReadings", "Metrics object present (no readings reported)."))}</div>`;
    }

    const powerHtml = (m && (m.osKind === "windows" || m.osKind === "truenas") && !isReadOnly()) ? `
      <div style="display:flex;gap:6px;margin-top:6px">
        <button type="button" class="btn xs" id="btn-power-reboot" data-pkind="${esc(m.osKind)}" style="flex:1">${esc(t("ui.rebootBtn", "🔄 Reboot"))}</button>
        <button type="button" class="btn xs danger" id="btn-power-shutdown" data-pkind="${esc(m.osKind)}" style="flex:1">${esc(t("ui.shutdownBtn", "⏻ Shutdown"))}</button>
      </div>` : "";

    return `
      <div class="kv-box">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px">
          <span style="font-size:11px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:0.4px">${esc(t("ui.hostMetricsTitle", "📊 Host Metrics"))}</span>
          <button type="button" class="btn xs" id="btn-insp-metrics">${esc(t("ui.fetchMetricsBtn", "📊 Fetch Metrics"))}</button>
        </div>
        ${bodyHtml}
        ${powerHtml}
      </div>
    `;
  }

  function renderInspectorProHtml(node) {
    if (!node) return "";
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    // the diagnostics routes are IPv4-only (validate_ipv4): offering an IPv6 address made every button fail
    const ips = Array.isArray(node.ips) ? node.ips.filter((ip) => ip && !String(ip).includes(":")) : [];
    const cachedDiag = diagCache.get(node.id);

    const diagHtml = ips.length ? `
      <div class="kv-box" data-panel="diagnostics">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap">
          <span style="font-size:11px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:0.4px">${esc(t("ui.liveDiagnosticsTitle", "Live Diagnostics"))}</span>
          ${ips.length > 1
            ? `<select id="diag-ip-select" class="btn xs" style="max-width:140px">${ips.map(ip => `<option value="${esc(ip)}">${esc(ip)}</option>`).join("")}</select>`
            : `<span class="hint" style="font-family:ui-monospace,Consolas,monospace">${esc(ips[0])}</span>`}
        </div>
        <div style="display:flex;gap:5px;flex-wrap:wrap">
          <button type="button" class="btn xs" id="btn-diag-ping">${esc(t("ui.diagPingBtn", "📶 Ping 5x"))}</button>
          <button type="button" class="btn xs" id="btn-diag-ports">${esc(t("ui.diagPortsBtn", "🔎 Port Scan"))}</button>
          <button type="button" class="btn xs" id="btn-diag-dns">${esc(t("ui.diagDnsBtn", "🏷 DNS"))}</button>
          <button type="button" class="btn xs" id="btn-diag-trace">${esc(t("ui.diagTraceBtn", "🛣 Traceroute"))}</button>
          <button type="button" class="btn xs" id="btn-diag-ssl">${esc(t("ui.v27DiagSslBtn", "🔐 SSL Cert"))}</button>
          <button type="button" class="btn xs" id="btn-diag-speed">${esc(t("ui.diagSpeedBtn", "⚡ Speed Test"))}</button>
        </div>
        <div class="diag-output${cachedDiag ? "" : " hidden"}" id="diag-output">${cachedDiag ? cachedDiag.html : ""}</div>
      </div>
    ` : "";

    const dockerEligible = ["server", "cluster", "pc", "router"].includes(node.category || "");
    const dockerHtml = dockerEligible ? `
      <div class="kv-box" data-panel="docker">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px">
          <span style="font-size:11px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:0.4px">${esc(t("ui.dockerContainersTitle", "🐳 Docker Containers"))}</span>
          <button type="button" class="btn xs" id="btn-fetch-docker">${esc(t("ui.discoverShortBtn", "🐳 Discover"))}</button>
        </div>
        <div class="diag-output hidden" id="docker-output"></div>
      </div>
    ` : "";

    const upsEligible = ips.length && ["ups", "server", "router", "switch"].includes(node.category || "");
    const upsHtml = upsEligible ? `
      <div class="kv-box" data-panel="ups">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px">
          <span style="font-size:11px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:0.4px">${esc(t("ui.upsPowerTitle", "🔋 UPS / Power (NUT)"))}</span>
          <button type="button" class="btn xs" id="btn-fetch-ups">${esc(t("ui.queryNutBtn", "🔋 Query :3493"))}</button>
        </div>
        <div class="diag-output hidden" id="ups-output"></div>
      </div>
    ` : "";

    const routerMeta = getRouterMeta();
    const dhcpStaticVal = resolveNodeDhcpStatic(node, routerMeta);
    const pfList = Array.isArray(node.portForwards) ? node.portForwards : [];
    const showDhcpAudit = dhcpStaticVal !== null || pfList.length > 0;
    const pfRows = pfList.map(r => `
      <div class="kv-row">
        <span>${esc(r.name || t("ui.forwardWord", "Forward"))}</span>
        <span>${esc(r.extPort)} → ${esc(r.intPort)}/${esc(r.proto || "TCP")}</span>
      </div>
    `).join("");

    const dhcpAuditHtml = showDhcpAudit ? `
      <div class="kv-box">
        <div style="font-size:11px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:0.4px">${esc(t("ui.dhcpPortFwdTitle", "DHCP & Port Forwarding"))}</div>
        ${dhcpStaticVal !== null ? `
          <div class="kv-row">
            <span>${esc(t("ui.dhcpLeaseLbl", "DHCP Lease"))}</span>
            <span style="color:${dhcpStaticVal ? "var(--green)" : "var(--muted)"};font-weight:600">${dhcpStaticVal ? (window.LanMapI18n?.t?.("textMap.📌 Static DHCP", "📌 Static DHCP") || "📌 Static DHCP") : (window.LanMapI18n?.t?.("textMap.Dynamic DHCP", "Dynamic DHCP") || "Dynamic DHCP")}</span>
          </div>` : ""}
        ${pfRows}
      </div>
    ` : "";

    const metricsHtml = renderMetricsBoxHtml(node);
    const k8sHtml = window.LanMapK8sPods?.renderInspectorK8sHtml?.(node) || "";
    const ansHtml = window.LanMapAnsible?.renderInspectorAnsibleHtml?.(node) || "";
    return `${diagHtml}${k8sHtml}${ansHtml}${dockerHtml}${upsHtml}${dhcpAuditHtml}${metricsHtml}`;
  }

  function bindInspectorPro(container, node) {
    if (!node) return;
    const root = container || document;
    const q = (id) => (root.querySelector ? root.querySelector(`#${id}`) : byId(id));

    const getDiagIp = () => {
      const sel = q("diag-ip-select");
      if (sel && sel.value) return sel.value;
      return (node.ips || []).find((ip) => ip && !String(ip).includes(":")) || "";
    };

    const btnPing = q("btn-diag-ping");
    if (btnPing) btnPing.addEventListener("click", () => runDeviceDiagnostic(node, "ping", getDiagIp(), btnPing));

    const btnPorts = q("btn-diag-ports");
    if (btnPorts) btnPorts.addEventListener("click", () => runDeviceDiagnostic(node, "ports", getDiagIp(), btnPorts));

    const btnDns = q("btn-diag-dns");
    if (btnDns) btnDns.addEventListener("click", () => runDeviceDiagnostic(node, "dns", getDiagIp(), btnDns));

    const btnTrace = q("btn-diag-trace");
    if (btnTrace) btnTrace.addEventListener("click", () => runDeviceDiagnostic(node, "traceroute", getDiagIp(), btnTrace));

    const btnSsl = q("btn-diag-ssl");
    if (btnSsl) btnSsl.addEventListener("click", () => runDeviceDiagnostic(node, "ssl", getDiagIp(), btnSsl));

    const btnSpeed = q("btn-diag-speed");
    if (btnSpeed) btnSpeed.addEventListener("click", () => runDeviceDiagnostic(node, "speedtest", getDiagIp(), btnSpeed));
    window.LanMapAnsible?.bindInspectorAnsible?.(root, node);

    const btnDocker = q("btn-fetch-docker");
    if (btnDocker) btnDocker.addEventListener("click", async () => {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      const outEl = q("docker-output");
      const prev = btnDocker.textContent;
      btnDocker.disabled = true;
      btnDocker.textContent = t("ui.queryingBtn", "⏳ Querying…");
      if (outEl) {
        outEl.classList.remove("hidden");
        outEl.innerHTML = `<div class="hint">${esc(t("ui.queryingDockerHint", "Querying Docker socket / :2375…"))}</div>`;
      }
      try {
        const resp = await fetch(apiUrl("/api/docker-containers"), {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ ip: getDiagIp(), nodeId: node.id })
        });
        const res = await resp.json().catch(() => ({}));
        if (!resp.ok || !res.ok) throw window.LanMapCore.errorFrom(res, resp.status);
        const list = Array.isArray(res.containers) ? res.containers : [];
        if (outEl) {
          if (!list.length) {
            outEl.innerHTML = `<div class="hint">${esc(t("ui.dockerConnectedEmpty", "Connected ({src}) — 0 containers found.").replace("{src}", res.source || "docker"))}</div>`;
          } else {
            const byStack = new Map();
            for (const c of list) {
              const sk = String(c.stack || "").trim() || "standalone";
              if (!byStack.has(sk)) byStack.set(sk, []);
              byStack.get(sk).push(c);
            }
            const stackNames = [...byStack.keys()].filter(s => s !== "standalone");
            if (stackNames.length) node.dockerStacks = stackNames;
            node.dockerUrls = list.flatMap(c => (Array.isArray(c.urls) ? c.urls.map(u => ({ name: c.name, url: u })) : []));
            app?.saveData?.(); // stacks / URLs were lost on reload
            const sumTxt = t("ui.dockerCountSummary", "{c} container(s) · {s} stack(s)").replace("{c}", String(list.length)).replace("{s}", String(byStack.size));
            let html = `<div style="font-weight:600;margin-bottom:4px">${esc(sumTxt)} <span class="hint">(${esc(res.source || "")})</span></div>`;
            for (const [stack, items] of byStack.entries()) {
              html += `<div style="font-size:10.5px;font-weight:700;color:var(--accent);margin-top:5px;border-bottom:1px solid var(--border);padding-bottom:2px">📦 ${esc(stack)} (${items.length})</div>`;
              html += items.map(c => {
                const up = String(c.state || "").toLowerCase() === "running";
                const diagIp = getDiagIp();
                const rawUrls = Array.isArray(c.urls) && c.urls.length
                  ? c.urls
                  : (Array.isArray(c.ports) && diagIp ? c.ports.map(p => `http://${diagIp}:${p}`) : []);
                const linksHtml = rawUrls
                  .filter(u => /^https?:\/\//i.test(String(u)))
                  .map(u => `<a href="${esc(u)}" target="_blank" rel="noopener noreferrer" style="color:var(--accent);text-decoration:none;font-size:10.5px;word-break:break-all">${esc(u)}</a>`)
                  .join(" ");
                const updBadge = c.upgradeAvailable === true
                  ? `<span style="color:var(--amber);font-size:10px;font-weight:700">${esc(t("ui.dockerUpdateBadge", "⬆ Update"))}</span>`
                  : (c.upgradeAvailable === false ? `<span style="color:var(--muted);font-size:10px">${esc(t("ui.dockerUpToDateBadge", "✓ Up to date"))}</span>` : "");
                return `<div class="kv-row" style="font-size:11px;gap:8px;align-items:flex-start"><span style="display:flex;flex-direction:column;gap:2px;min-width:0"><b>${esc(c.name || "?")}</b>${linksHtml ? `<span>${linksHtml}</span>` : ""}</span><span style="display:flex;align-items:center;gap:6px;flex-shrink:0;white-space:nowrap">${updBadge}<span style="color:${up ? "var(--green)" : "var(--amber)"};font-weight:600">${esc(c.state || "?")}</span></span></div>`;
              }).join("");
            }
            outEl.innerHTML = html;
          }
        }
      } catch (err) {
        if (outEl) outEl.innerHTML = `<div style="color:var(--amber);font-size:11px">${esc(window.LanMapI18n?.translateMsg?.(err.message) || err.message)}</div>`;
      } finally {
        if (btnDocker.isConnected) {
          btnDocker.disabled = false;
          btnDocker.textContent = prev;
        }
      }
    });

    const btnUps = q("btn-fetch-ups");
    if (btnUps) btnUps.addEventListener("click", async () => {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      const outEl = q("ups-output");
      const prev = btnUps.textContent;
      btnUps.disabled = true;
      btnUps.textContent = t("ui.queryingBtn", "⏳ Querying…");
      if (outEl) { outEl.classList.remove("hidden"); outEl.innerHTML = `<div class="hint">${esc(t("ui.queryingNutHint", "Querying NUT :3493…"))}</div>`; }
      try {
        const resp = await fetch(apiUrl("/api/ups-status"), {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ ip: getDiagIp(), port: 3493, upsName: "ups" })
        });
        const res = await resp.json().catch(() => ({}));
        if (!resp.ok || !res.ok) throw window.LanMapCore.errorFrom(res, resp.status);
        const onBatt = String(res.status || "").split(" ").includes("OB");
        const rtMin = res.runtimeSec != null ? `${Math.round(res.runtimeSec / 60)} min` : "—";
        if (outEl) {
          outEl.innerHTML =
            `<div class="kv-row"><span>${esc(t("ui.statusLabel", "Status"))}</span><span style="color:${onBatt ? "var(--red)" : res.status ? "var(--green)" : "var(--muted)"};font-weight:700">${esc(res.status || "—")}</span></div>` +
            `<div class="kv-row"><span>UPS</span><span>${esc([res.ups, res.model].filter(Boolean).join(" · "))}</span></div>` +
            `<div class="kv-row"><span>${esc(t("ui.batteryLabel", "Battery"))}</span><span>${res.chargePct != null ? esc(res.chargePct) + "%" : "—"} · ${esc(rtMin)}</span></div>` +
            `<div class="kv-row"><span>${esc(t("ui.loadPowerLabel", "Load / Power"))}</span><span>${res.loadPct != null ? esc(res.loadPct) + "%" : "—"}${res.realPowerW != null ? " (" + esc(res.realPowerW) + " W)" : ""}</span></div>`;
        }
      } catch (err) {
        if (outEl) outEl.innerHTML = `<div style="color:var(--amber);font-size:11px">${esc(window.LanMapI18n?.translateMsg?.(err.message) || err.message)}</div>`;
      } finally {
        if (btnUps.isConnected) { btnUps.disabled = false; btnUps.textContent = prev; }
      }
    });

    const btnMetrics = q("btn-insp-metrics");
    if (btnMetrics) btnMetrics.addEventListener("click", () => fetchNodeMetrics(node.id, btnMetrics));

    const runPower = async (action, btnEl) => {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      const pkind = btnEl?.dataset?.pkind;
      const ip = getDiagIp();
      if (!pkind || !ip) return;
      const actLabel = action === "reboot" ? t("ui.rebootVerb", "REBOOT") : t("ui.shutdownVerb", "SHUTDOWN");
      if (!window.confirm(`${actLabel} ${node.label || ip} (${ip})?`)) return;
      if (btnEl) btnEl.disabled = true;
      try {
        const res = await window.LanMapCore.sendUnlessLocked((extra) => window.LanMapCore.postJson(apiUrl("/api/power-action"), { kind: pkind, host: ip, nodeId: node.id, action, ...extra }));
        if (!res) return;
        if (!res.ok) throw new Error(res.error || "");
        app?.flashBanner?.(`⚡ ${t("ui.powerCmdSent", "Power command sent")}`, 4000);
      } catch (err) {
        const trErr = window.LanMapI18n?.translateMsg?.(err.message) || err.message;
        app?.flashBanner?.(`${t("ui.powerActionFailed", "⚠ Power action failed:")} ${trErr}`, 5000);
      } finally {
        if (btnEl && btnEl.isConnected) btnEl.disabled = false;
      }
    };
    q("btn-power-reboot")?.addEventListener("click", (e) => runPower("reboot", e.currentTarget));
    q("btn-power-shutdown")?.addEventListener("click", (e) => runPower("shutdown", e.currentTarget));
  }

  // ==================== 6. Settings Integrations & Auto-Backup ====================

  function onSettingsLoaded(res) {
    if (!res || typeof res !== "object") return;
    lastSettings = res;

    const autoBakSel = byId("set-auto-backup");
    if (autoBakSel && res.autoBackupHours !== undefined && res.autoBackupHours !== null) {
      const valStr = String(res.autoBackupHours);
      if (![...autoBakSel.options].some(o => o.value === valStr)) {
        const opt = document.createElement("option");
        opt.value = valStr;
        opt.textContent = (window.LanMapI18n?.t?.("ui.everyHoursOpt", "Every {h}h") || "Every {h}h").replace("{h}", valStr);
        autoBakSel.appendChild(opt);
      }
      autoBakSel.value = valStr;
    }
    const cloudBakSel = byId("set-cloud-auto-backup");
    if (cloudBakSel && res.cloudAutoBackupHours !== undefined && res.cloudAutoBackupHours !== null) {
      cloudBakSel.value = String(res.cloudAutoBackupHours);
    }
    const cloudLastEl = byId("cloud-auto-last");
    if (cloudLastEl) {
      const last = Number(res.cloudAutoBackupHours) > 0 ? res.cloudAutoBackupLast : null;
      const tr = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      cloudLastEl.style.display = last ? "" : "none";
      cloudLastEl.style.color = last && !last.ok ? "var(--danger, #f87171)" : "";
      cloudLastEl.textContent = !last ? "" : last.ok
        ? tr("gdriveAutoLastOk", "Last scheduled Google Drive backup: {when}").replace("{when}", () => window.LanMapI18n?.formatDateTime?.(last.at) || new Date(last.at).toLocaleString())
        : tr("gdriveAutoLastFail", "The last scheduled Google Drive backup failed: {error}").replace("{error}", () => window.LanMapCore.serverText(last.errorKey, last.error, last.errorParams));
    }

    const wanMonChk = byId("set-wan-monitor");
    if (wanMonChk) {
      wanMonChk.checked = res.wanMonitorEnabled !== undefined ? Boolean(res.wanMonitorEnabled) : true;
    }

    const integ = res.integrations || {};
    if (byId("set-prusa-enabled")) byId("set-prusa-enabled").checked = Boolean(integ.prusaEnabled);
    if (byId("set-truenas-enabled")) byId("set-truenas-enabled").checked = Boolean(integ.truenasEnabled);
    if (byId("set-windows-enabled")) byId("set-windows-enabled").checked = Boolean(integ.windowsEnabled);
    const prusaHostEl = byId("set-prusa-host");
    const prusaKeyEl = byId("set-prusa-key");
    const prusaHintEl = byId("set-prusa-key-hint");
    const clearPrusaBtn = byId("btn-clear-prusa-key");

    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    if (prusaHostEl) prusaHostEl.value = integ.prusaHost || "";
    const hasPrusaKey = Boolean(integ.hasPrusaApiKey);
    if (prusaKeyEl) {
      prusaKeyEl.value = "";
      prusaKeyEl.placeholder = hasPrusaKey
        ? t("ui.savedLeaveBlankPh", "•••••••• (saved — leave blank to keep)")
        : t("ui.prusaKeyPh", "Optional PrusaLink X-Api-Key");
    }
    if (prusaHintEl) {
      prusaHintEl.textContent = hasPrusaKey
        ? t("ui.prusaKeySaved", "PrusaLink API key saved on server (leave blank to keep existing).")
        : t("ui.noPrusaKey", "No PrusaLink API key saved yet.");
    }
    if (clearPrusaBtn) clearPrusaBtn.disabled = !hasPrusaKey;

    const tnHostEl = byId("set-truenas-host");
    const tnKeyEl = byId("set-truenas-key");
    const tnHintEl = byId("set-truenas-key-hint");
    const clearTnBtn = byId("btn-clear-truenas-key");

    if (tnHostEl) tnHostEl.value = integ.truenasHost || "";
    const hasTnKey = Boolean(integ.hasTruenasApiKey);
    if (tnKeyEl) {
      tnKeyEl.value = "";
      tnKeyEl.placeholder = hasTnKey
        ? t("ui.savedLeaveBlankPh", "•••••••• (saved — leave blank to keep)")
        : t("ui.truenasKeyPh", "TrueNAS API Bearer token");
    }
    if (tnHintEl) {
      tnHintEl.textContent = hasTnKey
        ? t("ui.truenasKeySaved", "TrueNAS API token saved on server (leave blank to keep existing).")
        : t("ui.noTruenasKey", "No TrueNAS API token saved yet.");
    }
    if (clearTnBtn) clearTnBtn.disabled = !hasTnKey;

    const winHostEl = byId("set-win-host");
    const winPortEl = byId("set-win-port");
    const winUserEl = byId("set-win-user");
    const winPassEl = byId("set-win-pass");
    const winHintEl = byId("set-win-pass-hint");
    if (winHostEl) winHostEl.value = integ.windowsHost || "";
    if (winPortEl) winPortEl.value = String(integ.windowsPort || 22);
    if (winUserEl) winUserEl.value = integ.windowsUser || "";
    const hasWinPass = Boolean(integ.hasWindowsPass);
    if (winPassEl) {
      winPassEl.value = "";
      winPassEl.placeholder = hasWinPass ? t("ui.savedLeaveBlankPh", "•••••••• (saved — leave blank to keep)") : t("ui.winSshPassPh", "Windows SSH password");
    }
    if (winHintEl) {
      winHintEl.textContent = hasWinPass ? t("ui.winPassSaved", "Windows password saved on server (leave blank to keep).") : t("ui.noWinPass", "No Windows password saved yet.");
    }
    renderExtraWindowsRows(Array.isArray(integ.windowsServers) ? integ.windowsServers : []);

    const setIntegBadge = (id, enabled, configured) => {
      const b = byId(id);
      if (!b) return;
      b.className = "badge";
      if (!enabled) b.textContent = t("ui.disabledLabel", "Disabled");
      else if (configured) { b.classList.add("ok"); b.textContent = t("ui.configuredLabel", "Configured"); }
      else b.textContent = t("ui.notConfiguredLabel", "Not Configured");
    };
    setIntegBadge("set-prusa-badge", Boolean(integ.prusaEnabled), Boolean(integ.prusaHost));
    setIntegBadge("set-truenas-badge", Boolean(integ.truenasEnabled), Boolean(integ.truenasHost));
    setIntegBadge("set-windows-badge", Boolean(integ.windowsEnabled), Boolean(integ.windowsHost || (Array.isArray(integ.windowsServers) && integ.windowsServers.length)));

    if (res.security && typeof res.security === "object") {
      authState.serverReachable = true;
      authState.pinEnabled = Boolean(res.security.pinEnabled);
      authState.readOnlyDefault = Boolean(res.security.readOnlyDefault);
      if (!authState.pinEnabled) authState.unlocked = true;
      else if (!getAuthToken()) authState.unlocked = false;
      applyAuthState();
      const revBtn = byId("btn-revoke-api-key");
      if (revBtn) revBtn.disabled = !res.security.hasApiKey;
      const akMsg = byId("set-apikey-msg");
      if (akMsg && res.security.hasApiKey && akMsg.classList.contains("hidden")) {
        akMsg.classList.remove("hidden");
        const tpl = window.LanMapI18n?.t?.("ui.apiKeyActivePrefix", "🔑 Active API Key prefix: {prefix} (stored hashed on server)") || "🔑 Active API Key prefix: {prefix} (stored hashed on server)";
        akMsg.textContent = tpl.replace("{prefix}", res.security.apiKeyPrefix || "lm_...");
      }
    }
  }

  function appendExtraWinRow(item = {}) {
    const listEl = byId("win-extra-servers-list");
    if (!listEl) return;
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    const row = document.createElement("div");
    row.className = "win-extra-row";
    row.style.cssText = "display:grid;grid-template-columns:1.4fr 80px 1fr 1fr auto;gap:8px;align-items:center;padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--surface)";
    row.innerHTML = `
      <input type="text" class="win-ex-host" placeholder="${esc(t("ui.winExHostPh", "Host / IP (e.g. 192.168.0.51)"))}" value="${esc(item.host || "")}" autocomplete="off" />
      <input type="number" class="win-ex-port" min="1" max="65535" value="${Number(item.port || 22)}" title="${esc(t("ui.winExPortTitle", "SSH / Exporter Port"))}" />
      <input type="text" class="win-ex-user" placeholder="${esc(t("ui.winExUserPh", "Username"))}" value="${esc(item.user || "")}" autocomplete="off" />
      <input type="password" class="win-ex-pass" placeholder="${esc(item.hasPass ? t("ui.winExPassSavedPh", "•••• (saved)") : t("ui.winExPassPh", "Password"))}" autocomplete="new-password" />
      <button type="button" class="btn danger xs win-ex-del" title="${esc(t("ui.winExRemoveTitle", "Remove server"))}">✕</button>
    `;
    row.querySelector(".win-ex-del")?.addEventListener("click", () => row.remove());
    listEl.appendChild(row);
  }

  function renderExtraWindowsRows(items) {
    const listEl = byId("win-extra-servers-list");
    if (!listEl) return;
    listEl.innerHTML = "";
    for (const item of (items || [])) {
      if (item && typeof item === "object") appendExtraWinRow(item);
    }
  }

  function readExtraWindowsRows() {
    const listEl = byId("win-extra-servers-list");
    if (!listEl) return [];
    const out = [];
    listEl.querySelectorAll(".win-extra-row").forEach(row => {
      const host = (row.querySelector(".win-ex-host")?.value || "").trim();
      if (!host) return;
      const port = Math.max(1, Math.min(65535, parseInt(row.querySelector(".win-ex-port")?.value || "22", 10) || 22));
      const user = (row.querySelector(".win-ex-user")?.value || "").trim();
      const pass = (row.querySelector(".win-ex-pass")?.value || "").trim();
      out.push({ host, port, user, pass });
    });
    return out;
  }

  async function saveIntegrationsSettings(evOrMsgId) {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    const msgId = (typeof evOrMsgId === "string"
      ? evOrMsgId
      : evOrMsgId?.currentTarget?.dataset?.msgTarget) || "set-integrations-msg";
    ["set-integrations-msg", "set-prusa-msg", "set-truenas-msg", "set-win-msg"].forEach(id => showBoxMsg(id, "", ""));
    const btn = (evOrMsgId && typeof evOrMsgId === "object" && evOrMsgId.currentTarget) ? evOrMsgId.currentTarget : byId("btn-save-integrations");
    if (btn) btn.disabled = true;
    try {
      const autoBackupHours = Number(byId("set-auto-backup")?.value || 0) || 0;
      const cloudAutoBackupHours = Number(byId("set-cloud-auto-backup")?.value || 0) || 0;
      const wanMonitorEnabled = Boolean(byId("set-wan-monitor")?.checked);
      const prusaHost = (byId("set-prusa-host")?.value || "").trim();
      const prusaApiKey = (byId("set-prusa-key")?.value || "").trim();
      const truenasHost = (byId("set-truenas-host")?.value || "").trim();
      const truenasApiKey = (byId("set-truenas-key")?.value || "").trim();
      const windowsHost = (byId("set-win-host")?.value || "").trim();
      const windowsPort = Math.max(1, Math.min(65535, parseInt(byId("set-win-port")?.value || "22", 10) || 22));
      const windowsUser = (byId("set-win-user")?.value || "").trim();
      const windowsPass = (byId("set-win-pass")?.value || "").trim();

      const windowsServers = readExtraWindowsRows();
      const integrations = {
        prusaEnabled: Boolean(byId("set-prusa-enabled")?.checked),
        truenasEnabled: Boolean(byId("set-truenas-enabled")?.checked),
        windowsEnabled: Boolean(byId("set-windows-enabled")?.checked),
        prusaHost,
        truenasHost,
        windowsHost,
        windowsPort,
        windowsUser,
        windowsServers
      };
      if (windowsPass) integrations.windowsPass = windowsPass;
      if (prusaApiKey) integrations.prusaApiKey = prusaApiKey;
      if (truenasApiKey) integrations.truenasApiKey = truenasApiKey;

      const resp = await fetch(apiUrl("/api/settings"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ autoBackupHours, cloudAutoBackupHours, wanMonitorEnabled, integrations })
      });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok) throw new Error(res.error || `HTTP ${resp.status}`);
      onSettingsLoaded(res);
      const okMsg = msgId === "set-prusa-msg"
        ? t("ui.prusaSaved", "✓ PrusaLink settings saved.")
        : msgId === "set-truenas-msg"
          ? t("ui.truenasSaved", "✓ TrueNAS settings saved.")
          : msgId === "set-win-msg"
            ? t("ui.windowsSaved", "✓ Windows Server settings saved.")
            : t("ui.integSaved", "✓ Integrations & auto-backup settings saved.");
      showBoxMsg(msgId, "ok", okMsg);
    } catch (err) {
      showBoxMsg(msgId, "err", `${t("ui.saveFailed", "Failed to save settings")}: ${err.message}`);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  async function clearIntegrationKey(clearField, label) {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    if (!confirm(t("ui.confirmClearSavedKey", "Clear saved {label} from server settings?").replace("{label}", label))) return;
    const msgId = clearField === "clearPrusaApiKey" ? "set-prusa-msg" : "set-truenas-msg";
    showBoxMsg(msgId, "", "");
    try {
      const resp = await fetch(apiUrl("/api/settings"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ integrations: { [clearField]: true } })
      });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok) throw new Error(res.error || `HTTP ${resp.status}`);
      onSettingsLoaded(res);
      showBoxMsg(msgId, "ok", window.LanMapCore.serverText("alSecretCleared", "✓ {label}: removed from the server.", { label }));
    } catch (err) {
      showBoxMsg(msgId, "err", `${t("ui.saveFailed", "Failed to save settings")}: ${err.message}`);
    }
  }

  // ==================== 8. CSV & Markdown Inventory Export ====================

  function csvCell(val) {
    const s = val === null || val === undefined ? "" : String(val);
    if (/[",\r\n]/.test(s)) {
      return `"${s.replace(/"/g, "\"\"")}"`;
    }
    return s;
  }

  function formatPortForwardsShort(pfList) {
    if (!Array.isArray(pfList) || !pfList.length) return "";
    return pfList.map(r => `${r.name || "Rule"}:${r.extPort}->${r.intPort}/${r.proto || "TCP"}`).join("; ");
  }

  function exportCsv() {
    const data = app?.getData?.() || { meta: {}, nodes: [], links: [] };
    const routerMeta = getRouterMeta(data);
    const headers = [
      "ID",
      "Label",
      "Category",
      "Room",
      "IPs",
      "MAC",
      "Vendor",
      "MAC Company",
      "Online",
      "Ping (ms)",
      "DHCP Type",
      "Ports",
      "Services",
      "Port Forwards",
      "Wi-Fi AP",
      "RSSI (dBm)",
      "Notes"
    ];

    const nodes = [...(data.nodes || [])].sort((a, b) => {
      const ra = a.room || "zzz";
      const rb = b.room || "zzz";
      if (ra !== rb) return ra.localeCompare(rb);
      return (a.label || "").localeCompare(b.label || "");
    });

    const lines = [headers.map(csvCell).join(",")];
    for (const n of nodes) {
      const st = resolveNodeDhcpStatic(n, routerMeta);
      const dhcpText = st === true ? "Static" : (st === false ? "Dynamic" : "");
      const onlineState = app?.getNodeOnlineState ? app.getNodeOnlineState(n) : n.online;
      const statusText = typeof onlineState === "boolean" ? (onlineState ? "Online" : "Offline") : "Layer 2";
      const svcs = Array.isArray(n.services)
        ? n.services.map(s => `${s.name || s.proto}:${s.port}(${s.ok ? "UP" : "DOWN"})`).join("; ")
        : "";
      const row = [
        n.id || "",
        n.label || "",
        n.category || "",
        n.room || "",
        (n.ips || []).join("; "),
        getNodeMacList(n).join("; "),
        n.vendor || "",
        n.macInfo?.company || "",
        statusText,
        n.pingMs !== null && n.pingMs !== undefined ? n.pingMs : "",
        dhcpText,
        (n.ports || []).join("; "),
        svcs,
        formatPortForwardsShort(n.portForwards),
        n.wifi?.apLabel || "",
        n.wifi && typeof n.wifi.rssi === "number" ? n.wifi.rssi : "",
        n.notes || ""
      ];
      lines.push(row.map(csvCell).join(","));
    }

    const csv = lines.join("\r\n");
    triggerDownload("lan-inventory.csv", csv, "text/csv;charset=utf-8");
    app?.flashBanner?.((window.LanMapI18n?.t?.("ui.exportedCsvBanner", "📄 Exported lan-inventory.csv ({n} devices)") || "📄 Exported lan-inventory.csv ({n} devices)").replace("{n}", String(nodes.length)), 3500);
    return csv;
  }

  function mdCell(val) {
    return String(val === null || val === undefined ? "" : val)
      .replace(/\|/g, "\\|")
      .replace(/\r?\n/g, " ")
      .trim();
  }

  function exportMarkdown() {
    const data = app?.getData?.() || { meta: {}, nodes: [], links: [] };
    const nodes = [...(data.nodes || [])];
    const links = [...(data.links || [])];
    const routerMeta = getRouterMeta(data);
    const byIdMap = new Map(nodes.map(n => [n.id, n]));

    const nodeOnlineState = (n) => (app?.getNodeOnlineState ? app.getNodeOnlineState(n) : n.online);
    const onlineCount = nodes.filter(n => nodeOnlineState(n) === true).length;
    const offlineCount = nodes.filter(n => nodeOnlineState(n) === false).length;
    const confirmedLinks = links.filter(l => l.confirmed).length;

    const out = [];
    out.push(`# ${data.meta?.name || "LAN Network Inventory"}`);
    out.push("");
    out.push(`- **Subnet:** \`${data.meta?.subnet || "192.168.0.0/24"}\``);
    out.push(`- **Gateway:** \`${data.meta?.gateway || "192.168.0.1"}\``);
    out.push(`- **Topology Version:** v${data.meta?.version || 1}`);
    out.push(`- **Last Scan:** ${app?.formatScanTime ? app.formatScanTime(data.meta?.scannedAt) : (data.meta?.scannedAt || "N/A")}`);
    out.push(`- **Exported:** ${new Date().toISOString()}`);
    out.push(`- **Summary:** ${nodes.length} devices (${onlineCount} online, ${offlineCount} offline) · ${confirmedLinks}/${links.length} confirmed links`);
    if (routerMeta.model) {
      const poolText = routerMeta.dhcpPool?.start && routerMeta.dhcpPool?.end
        ? ` · DHCP Pool \`${routerMeta.dhcpPool.start}–${routerMeta.dhcpPool.end}\``
        : "";
      out.push(`- **Router:** ${routerMeta.model}${routerMeta.fwver ? ` (FW ${routerMeta.fwver})` : ""}${poolText}`);
    }
    out.push("");

    // Summary Table
    out.push("## Inventory Summary");
    out.push("");
    out.push("| Device | Category | Room | IP(s) | MAC | Vendor / MAC Info | Status | DHCP | Ports |");
    out.push("| --- | --- | --- | --- | --- | --- | --- | --- | --- |");

    const sortedNodes = [...nodes].sort((a, b) => {
      const ra = a.room || "zzz";
      const rb = b.room || "zzz";
      if (ra !== rb) return ra.localeCompare(rb);
      return (a.label || "").localeCompare(b.label || "");
    });

    for (const n of sortedNodes) {
      const macs = getNodeMacList(n).join(", ");
      const macVendor = n.macInfo?.company
        ? `${n.macInfo.company}${n.macInfo.country ? ` [${n.macInfo.country}]` : ""}`
        : "";
      const vendorText = [n.vendor, macVendor && macVendor !== n.vendor ? `(${macVendor})` : ""].filter(Boolean).join(" ");
      const onlineState = nodeOnlineState(n);
      const statusText = typeof onlineState === "boolean"
        ? (onlineState ? `Online${n.pingMs != null ? ` (${n.pingMs}ms)` : ""}` : "Offline")
        : "Layer 2";
      const st = resolveNodeDhcpStatic(n, routerMeta);
      const dhcpText = st === true ? "Static" : (st === false ? "Dynamic" : "—");
      out.push(
        `| ${mdCell(n.label || n.id)} | ${mdCell(n.category || "")} | ${mdCell(n.room || "—")} | ${mdCell((n.ips || []).join(", ") || "—")} | ${mdCell(macs || "—")} | ${mdCell(vendorText || "—")} | ${mdCell(statusText)} | ${mdCell(dhcpText)} | ${mdCell((n.ports || []).join(", ") || "—")} |`
      );
    }
    out.push("");

    // Switch Ports
    const switches = sortedNodes.filter(n => ["switch", "unmanaged_switch"].includes(n.category));
    if (switches.length) {
      out.push("## Switch Ports");
      out.push("");
      for (const sw of switches) {
        const stats = app?.getSwitchPortStats?.(sw);
        const capInfo = stats ? `${stats.used}/${stats.capacity} ports used` : "Switch";
        out.push(`### ${sw.label || sw.id} (${capInfo})`);
        if (sw.room || sw.vendor) {
          out.push(`- Location: ${sw.room || "Unassigned"}${sw.vendor ? ` · Hardware: ${sw.vendor}` : ""}`);
        }
        const swLinks = links.filter(l => l.from === sw.id || l.to === sw.id);
        if (!swLinks.length) {
          out.push("- _No links connected_");
        } else {
          for (const l of swLinks) {
            const isFrom = l.from === sw.id;
            const peer = byIdMap.get(isFrom ? l.to : l.from);
            const swPort = isFrom ? l.srcPort : l.dstPort;
            const portTxt = swPort ? `Port ${swPort}` : "Unassigned port";
            out.push(`- **${portTxt}** → ${peer ? (peer.label || peer.id) : "?"} (\`${l.label || l.type}\`${l.confirmed ? "" : ", unconfirmed"})`);
          }
        }
        out.push("");
      }
    }

    // Room Groups
    out.push("## Devices by Room");
    out.push("");
    const byRoom = new Map();
    for (const n of sortedNodes) {
      const r = n.room || "Unassigned";
      if (!byRoom.has(r)) byRoom.set(r, []);
      byRoom.get(r).push(n);
    }
    for (const [room, roomNodes] of byRoom.entries()) {
      out.push(`### ${room} (${roomNodes.length})`);
      out.push("");
      for (const n of roomNodes) {
        const ips = (n.ips || []).join(", ") || "No IP";
        const macs = getNodeMacList(n).join(", ") || "No MAC";
        const macVendorParts = [];
        if (n.macInfo?.company) macVendorParts.push(n.macInfo.company);
        if (n.macInfo?.country) macVendorParts.push(n.macInfo.country);
        if (n.macInfo?.isRand) macVendorParts.push("Randomized MAC");
        const macDetails = macVendorParts.length ? ` · OUI: ${macVendorParts.join(" / ")}` : "";
        const st = resolveNodeDhcpStatic(n, routerMeta);
        const dhcpNote = st === true ? " · Static DHCP" : (st === false ? " · Dynamic DHCP" : "");
        const pfNote = Array.isArray(n.portForwards) && n.portForwards.length
          ? ` · Port Forwards: ${formatPortForwardsShort(n.portForwards)}`
          : "";
        out.push(`- **${n.label || n.id}** (\`${ips}\` · \`${macs}\`${macDetails}${dhcpNote}${pfNote})`);
        if (n.notes) out.push(`  - Notes: ${n.notes.replace(/\r?\n/g, " ")}`);
      }
      out.push("");
    }

    // Static DHCP & Port-Forward Audit
    const staticNodes = sortedNodes.filter(n => resolveNodeDhcpStatic(n, routerMeta) === true);
    const pfEntries = [];
    for (const n of sortedNodes) {
      for (const r of (n.portForwards || [])) {
        pfEntries.push({
          device: n.label || n.id,
          intIp: r.intIp || (n.ips || [])[0] || "—",
          ...r
        });
      }
    }
    if (staticNodes.length || pfEntries.length) {
      out.push("## Static DHCP & Port-Forward Audit");
      out.push("");
      if (pfEntries.length) {
        out.push("| Rule | External Port | Target Device | Internal IP:Port | Protocol |");
        out.push("| --- | --- | --- | --- | --- |");
        for (const r of pfEntries) {
          out.push(`| ${mdCell(r.name || "Rule")} | ${mdCell(r.extPort)} | ${mdCell(r.device)} | ${mdCell(`${r.intIp}:${r.intPort}`)} | ${mdCell(r.proto || "TCP")} |`);
        }
        out.push("");
      }
      if (staticNodes.length) {
        out.push(`**Static DHCP Reservations (${staticNodes.length}):** ` + staticNodes.map(n => `${n.label} (${(n.ips || [])[0] || n.mac || n.id})`).join(", "));
        out.push("");
      }
    }

    const md = out.join("\n");
    triggerDownload("lan-inventory.md", md, "text/markdown;charset=utf-8");
    app?.flashBanner?.((window.LanMapI18n?.t?.("ui.exportedMdBanner", "📝 Exported lan-inventory.md ({n} devices)") || "📝 Exported lan-inventory.md ({n} devices)").replace("{n}", String(nodes.length)), 3500);
    return md;
  }

  // ==================== Lifecycle & Public API ====================

  function onTabChanged(tab) {
    if (tab === "ipam") {
      renderIpamGrid();
    } else if (tab === "stats") {
      renderWanLatencyCard(false);
    } else if (tab === "settings") {
      refreshAuthStatus();
    }
  }

  function bindStaticDomEvents() {
    const ipamFilter = byId("ipam-filter");
    if (ipamFilter) ipamFilter.addEventListener("change", renderIpamGrid);

    const ipamGrid = byId("ipam-grid");
    if (ipamGrid) {
      ipamGrid.addEventListener("click", (e) => {
        const cell = e.target.closest(".ipam-cell");
        if (!cell) return;
        const nid = cell.dataset.nid;
        if (nid) {
          const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
          const conflictInfo = cell.dataset.conflict;
          const ip = cell.dataset.ip || "";
          const banner = conflictInfo ? t("ui.ipConflictBanner", "⚠ IP Conflict on {ip}: {info}").replace("{ip}", ip).replace("{info}", conflictInfo) : "";
          jumpToNodeOnMap(nid, banner);
          return;
        }
        const freeIp = cell.dataset.freeIp || cell.dataset.unmappedIp || cell.dataset.ip;
        if (freeIp) {
          if (isReadOnly()) {
            const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
            if (isLocked()) openPinModal(t("ui.unlockPinAddDevice", "Unlock Admin PIN to add a device."));
            else app?.flashBanner?.(t("ui.readOnlyAddDevice", "Read-Only mode active — switch to Admin mode to add devices."), 3500);
            return;
          }
          app?.openAddDeviceWithIp?.(freeIp);
        }
      });
    }

    const refWanBtn = byId("btn-refresh-wan-lat");
    if (refWanBtn) refWanBtn.addEventListener("click", () => renderWanLatencyCard(true));

    const nodeMetricsBtn = byId("btn-node-metrics");
    if (nodeMetricsBtn) nodeMetricsBtn.addEventListener("click", () => fetchNodeMetrics(null, nodeMetricsBtn));

    const saveIntegBtn = byId("btn-save-integrations");
    if (saveIntegBtn) saveIntegBtn.addEventListener("click", saveIntegrationsSettings);
    const saveAutoBackupSched = async () => {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      const autoBackupHours = Number(byId("set-auto-backup")?.value || 0) || 0;
      const cloudAutoBackupHours = Number(byId("set-cloud-auto-backup")?.value || 0) || 0;
      try {
        const resp = await fetch(apiUrl("/api/settings"), {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ autoBackupHours, cloudAutoBackupHours })
        });
        const res = await resp.json().catch(() => ({}));
        if (!resp.ok || !res.ok) throw new Error(res.error || `HTTP ${resp.status}`);
        onSettingsLoaded(res);
        showBoxMsg("set-backups-msg", "ok", t("ui.autoBackupSaved", "✓ Auto-backup schedule saved."));
      } catch (err) {
        showBoxMsg("set-backups-msg", "err", `${t("ui.saveFailed", "Failed to save settings")}: ${err.message}`);
      }
    };
    byId("set-auto-backup")?.addEventListener("change", saveAutoBackupSched);
    byId("set-cloud-auto-backup")?.addEventListener("change", saveAutoBackupSched);
    document.querySelectorAll(".btn-save-integ-alias").forEach(b => b.addEventListener("click", saveIntegrationsSettings));
    byId("btn-win-add-extra")?.addEventListener("click", () => appendExtraWinRow({ port: 22 }));

    const clearPrusaBtn = byId("btn-clear-prusa-key");
    if (clearPrusaBtn) clearPrusaBtn.addEventListener("click", () => clearIntegrationKey("clearPrusaApiKey", "PrusaLink API key"));

    const clearTnBtn = byId("btn-clear-truenas-key");
    if (clearTnBtn) clearTnBtn.addEventListener("click", () => clearIntegrationKey("clearTruenasApiKey", "TrueNAS API token"));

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

    const exportCsvBtn = byId("btn-export-csv");
    if (exportCsvBtn) exportCsvBtn.addEventListener("click", exportCsv);

    const exportMdBtn = byId("btn-export-md");
    if (exportMdBtn) exportMdBtn.addEventListener("click", exportMarkdown);

    async function loadBaselineDiff() {
      const bodyEl = byId("baseline-diff-body");
      if (!bodyEl) return;
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      bodyEl.innerHTML = `<div class="hint">${esc(t("ui.baselineComparing", "Comparing current topology against Golden Baseline…"))}</div>`;
      try {
        const resp = await fetch(apiUrl("/api/baseline"), {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ action: "diff" })
        });
        const res = await resp.json().catch(() => ({}));
        if (!res.hasBaseline) {
          bodyEl.innerHTML = `<div class="hint">${esc(window.LanMapCore.errorText(res))}</div>`;
          return;
        }
        const addedN = res.addedNodes || [];
        const missN = res.missingNodes || [];
        const chgN = res.changedNodes || [];
        const addedL = res.addedLinks || [];
        const missL = res.missingLinks || [];
        const clean = !addedN.length && !missN.length && !chgN.length && !addedL.length && !missL.length;
        const tsStr = app?.formatScanTime ? app.formatScanTime(res.savedAt) : (res.savedAt || "");
        if (clean) {
          bodyEl.innerHTML = `<div style="color:var(--green);font-weight:600">${esc(t("ui.baselineZeroDrift", "✅ Zero drift since baseline"))} (${esc(tsStr)})</div>`;
          return;
        }
        const names = { ips: "IP", mac: "MAC", ports: t("ui.v24ColPorts", "Ports"), room: t("ui.roomWord", "Room"), vlan: "VLAN" };
        const change = (c) => `${names[c.what] || c.what}: ${c.from || "—"} → ${c.to || "—"}`;
        const sec = (title, items, col) => items.length
          ? `<div style="margin-top:6px"><b style="color:${col}">${esc(title)} (${items.length})</b><ul style="margin:3px 0 0 16px;padding:0">${items.map(x => `<li>${esc(x)}</li>`).join("")}</ul></div>`
          : "";
        bodyEl.innerHTML = `<div class="hint">${esc(t("ui.baselinePinnedAt", "Baseline pinned:"))} ${esc(tsStr)}</div>` +
          sec(t("ui.baselineMissingDev", "Missing Devices"), missN.map(n => n.label || n.id), "var(--red)") +
          sec(t("ui.baselineAddedDev", "Added Devices"), addedN.map(n => n.label || n.id), "var(--green)") +
          sec(t("ui.baselineChangedDev", "Changed Devices"), chgN.map(n => `${n.label}: ${n.details.map(change).join("; ")}`), "var(--amber)") +
          sec(t("ui.baselineMissingLink", "Missing Links"), missL, "var(--red)") +
          sec(t("ui.baselineAddedLink", "Added Links"), addedL, "var(--accent)");
      } catch (err) {
        bodyEl.innerHTML = `<div style="color:var(--danger-text)">${esc(t("ui.baselineCheckFailed", "Baseline check failed:"))} ${esc(window.LanMapI18n?.translateMsg?.(err.message) || err.message)}</div>`;
      }
    }

    byId("btn-baseline-diff")?.addEventListener("click", () => {
      byId("baseline-modal")?.classList.add("open");
      loadBaselineDiff();
    });
    async function testIntegrationConn(kind, triggerBtn) {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      const msgId = kind === "prusa" ? "set-prusa-msg" : (kind === "truenas" ? "set-truenas-msg" : "set-win-msg");
      const host = (byId(kind === "prusa" ? "set-prusa-host" : (kind === "truenas" ? "set-truenas-host" : "set-win-host"))?.value || "").trim();
      const apiKey = (byId(kind === "prusa" ? "set-prusa-key" : (kind === "truenas" ? "set-truenas-key" : "set-win-pass"))?.value || "").trim();
      const port = kind === "windows" ? (parseInt(byId("set-win-port")?.value || "22", 10) || 22) : undefined;
      const user = kind === "windows" ? (byId("set-win-user")?.value || "").trim() : undefined;
      const prev = triggerBtn ? [...triggerBtn.childNodes] : [];
      if (triggerBtn) { triggerBtn.disabled = true; triggerBtn.textContent = t("ui.testingBtn", "⏳ Testing…"); }
      showBoxMsg(msgId, "", "");
      try {
        const resp = await fetch(apiUrl("/api/integrations/test"), {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ kind, host, apiKey, port, user })
        });
        const res = await resp.json().catch(() => ({}));
        if (!resp.ok || !res.ok) throw window.LanMapCore.errorFrom(res, resp.status);
        showBoxMsg(msgId, "ok", `✓ ${window.LanMapCore.serverText(res.message_key, res.message, res.message_params)}`);
      } catch (err) {
        const rawErr = String(err?.message || "");
        const errTxt = /failed to fetch/i.test(rawErr)
          ? t("ui.failedToFetch", rawErr)
          : rawErr;
        showBoxMsg(msgId, "err", `⚠ ${errTxt}`);
      } finally {
        if (triggerBtn && triggerBtn.isConnected) {
          triggerBtn.disabled = false;
          triggerBtn.replaceChildren(...prev);
        }
      }
    }
    // An address typed into an empty card switches the card on.
    for (const [host, box] of [["set-prusa-host", "set-prusa-enabled"], ["set-truenas-host", "set-truenas-enabled"], ["set-win-host", "set-windows-enabled"]]) {
      byId(host)?.addEventListener("focus", (e) => { e.target.dataset.wasEmpty = e.target.value.trim() ? "" : "1"; });
      byId(host)?.addEventListener("input", (e) => { if (e.target.dataset.wasEmpty && e.target.value.trim() && byId(box)) byId(box).checked = true; });
    }
    byId("btn-test-prusalink")?.addEventListener("click", (e) => testIntegrationConn("prusa", e.currentTarget));
    byId("btn-test-truenas")?.addEventListener("click", (e) => testIntegrationConn("truenas", e.currentTarget));
    byId("btn-test-windows")?.addEventListener("click", (e) => testIntegrationConn("windows", e.currentTarget));
    byId("btn-gen-api-key")?.addEventListener("click", async () => {
      const msgEl = byId("set-apikey-msg");
      if (!byId("btn-revoke-api-key")?.disabled && !(await window.LanMapUI.confirm(window.LanMapCore.serverText("apiKeyNewAsk", "Create a new API key? The current one stops working at once."), { danger: true }))) return;
      try {
        const resp = await fetch(apiUrl("/api/auth/api-key"), {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ action: "generate" })
        });
        const res = await resp.json().catch(() => ({}));
        if (!resp.ok || !res.ok) throw window.LanMapCore.errorFrom(res, resp.status);
        if (msgEl) {
          const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
          msgEl.classList.remove("hidden");
          msgEl.innerHTML = `🔑 <b>${esc(t("ui.apiKeyCopyNow", "Copy your new API Key now (shown once):"))}</b> <code>${esc(res.apiKey)}</code>`;
        }
        const revBtn = byId("btn-revoke-api-key");
        if (revBtn) revBtn.disabled = false;
      } catch (err) {
        if (msgEl) { msgEl.classList.remove("hidden"); msgEl.textContent = `⚠ ${window.LanMapI18n?.translateMsg?.(err.message) ?? err.message}`; }
      }
    });
    byId("btn-revoke-api-key")?.addEventListener("click", async () => {
      const msgEl = byId("set-apikey-msg");
      if (!(await window.LanMapUI.confirm(window.LanMapCore.serverText("apiKeyRevokeAsk", "Revoke the API key? Programs that use it lose access at once."), { danger: true }))) return;
      try {
        const resp = await fetch(apiUrl("/api/auth/api-key"), {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ action: "revoke" })
        });
        const res = await resp.json().catch(() => ({}));
        if (!resp.ok || !res.ok) throw window.LanMapCore.errorFrom(res, resp.status);
        if (msgEl) { msgEl.classList.remove("hidden"); msgEl.textContent = window.LanMapI18n?.t?.("ui.apiKeyRevoked", "🗑 API Key revoked.") || "🗑 API Key revoked."; }
        const revBtn = byId("btn-revoke-api-key");
        if (revBtn) revBtn.disabled = true;
      } catch (err) {
        if (msgEl) { msgEl.classList.remove("hidden"); msgEl.textContent = `⚠ ${window.LanMapI18n?.translateMsg?.(err.message) ?? err.message}`; }
      }
    });
    byId("btn-win-help")?.addEventListener("click", () => byId("win-help-modal")?.classList.add("open"));
    byId("btn-close-win-help")?.addEventListener("click", () => byId("win-help-modal")?.classList.remove("open"));
    byId("btn-discover-ssdp")?.addEventListener("click", async () => {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      try {
        const resp = await fetch(apiUrl("/api/discover-services"), { method: "POST" });
        const res = await resp.json().catch(() => ({}));
        if (!resp.ok || res.ok === false) throw window.LanMapCore.errorFrom(res, resp.status);
        const list = Array.isArray(res.found) ? res.found : [];
        const nodes = app?.getData?.()?.nodes || [];
        const who = list.slice(0, 12).map((x) => {
          const name = nodes.find((n) => (n.ips || []).includes(x.ip))?.label || x.server;
          return name ? `${x.ip} (${name})` : x.ip;
        }).join(", ") + (list.length > 12 ? ` +${list.length - 12}` : "");
        app?.flashBanner?.(`${t("ui.ssdpFound", "🔍 SSDP / UPnP scan found")} ${list.length} ${t("ui.ssdpEndpoints", "responding LAN endpoint(s)")}${who ? `: ${who}` : ""}`, list.length ? 12000 : 4500);
      } catch (err) {
        app?.flashBanner?.(`${t("ui.ssdpFailed", "⚠ SSDP scan failed:")} ${window.LanMapI18n?.translateMsg?.(err.message) || err.message}`, 4500);
      }
    });
    byId("btn-vpn-sync")?.addEventListener("click", async () => {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      try {
        const resp = await fetch(apiUrl("/api/vpn-peers"), { method: "POST" });
        const res = await resp.json().catch(() => ({}));
        const peers = Array.isArray(res.peers) ? res.peers : [];
        if (!peers.length) {
          app?.flashBanner?.(`${t("ui.vpnNonePre", "🛡 VPN scan")} (${res.source || "none"}): ${t("ui.vpnNonePost", "0 active WireGuard/Tailscale peers found")}`, 4000);
          return;
        }
        const d = app?.getData?.();
        const gw = d?.nodes?.find(n => n.category === "router") || d?.nodes?.[0];
        let added = 0;
        for (const p of peers) {
          if (d?.nodes?.some(n => n.id === p.id)) continue;
          d.nodes.push({
            id: p.id, label: p.name || p.id, category: "vpn", room: "Remote / VPN",
            ips: p.ip ? [p.ip] : [], online: p.online !== false, confirmed: true,
            x: (gw?.x || 600) + 240, y: (gw?.y || 300) + added * 80
          });
          if (gw) d.links.push({ id: `lnk-${p.id}`, from: gw.id, to: p.id, type: "virtual", label: p.kind || "VPN", confirmed: true });
          added++;
        }
        if (added) { app?.saveData?.(true); app?.render?.(); }
        app?.flashBanner?.(`🛡 VPN (${res.source}): ${peers.length} ${t("ui.vpnPeersPost", "peer(s)")}, ${added} ${t("ui.addedWord", "added")}`, 4000);
      } catch (err) {
        app?.flashBanner?.(`${t("ui.vpnFailed", "⚠ VPN sync failed:")} ${err.message}`, 4000);
      }
    });
    byId("btn-print-labels")?.addEventListener("click", () => {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      const grid = byId("labels-grid");
      const d = app?.getData?.() || { nodes: [], links: [] };
      const byIdMap = new Map((d.nodes || []).map(n => [n.id, n]));
      const confirmedLinks = (d.links || []).filter(l => l.confirmed);
      if (grid) {
        grid.innerHTML = confirmedLinks.length ? confirmedLinks.map(l => {
          const a = byIdMap.get(l.from);
          const b = byIdMap.get(l.to);
          const aP = l.srcPort ? ` [P${l.srcPort}]` : "";
          const bP = l.dstPort ? ` [P${l.dstPort}]` : "";
          return `<div style="border:1px dashed var(--border);border-radius:6px;padding:8px 10px;background:var(--surface);font-family:ui-monospace,Consolas,monospace;font-size:11px">
            <div style="font-weight:700;color:var(--text)">${esc(a?.label || l.from)}${esc(aP)}</div>
            <div style="color:var(--accent);font-size:10px;margin:2px 0">↕ ${esc(l.label || l.type || t("ui.linkWord", "Link"))}</div>
            <div style="font-weight:700;color:var(--text)">${esc(b?.label || l.to)}${esc(bP)}</div>
          </div>`;
        }).join("") : `<div class="hint">${esc(t("ui.noConfirmedLinksPrint", "No confirmed links to print."))}</div>`;
      }
      byId("labels-modal")?.classList.add("open");
    });
    byId("btn-close-labels")?.addEventListener("click", () => byId("labels-modal")?.classList.remove("open"));
    byId("btn-do-print-labels")?.addEventListener("click", () => window.print());

    byId("btn-apps-menu")?.addEventListener("click", () => {
      const listEl = byId("apps-launcher-list");
      if (!listEl) return;
      const d = app?.getData?.() || { nodes: [] };
      const items = [];
      for (const n of (d.nodes || [])) {
        if (Array.isArray(n.dockerUrls)) {
          for (const du of n.dockerUrls) {
            if (du?.url) items.push({ label: `${du.name} (${n.label})`, url: du.url });
          }
        }
        const ip = (n.ips || [])[0];
        if (ip && Array.isArray(n.ports)) {
          for (const p of n.ports) {
            if ([80, 443, 3000, 8080, 8123, 8443, 9000, 9090, 32400].includes(Number(p))) {
              const sch = (Number(p) === 443 || Number(p) === 8443) ? "https" : "http";
              items.push({ label: `${n.label} :${p}`, url: `${sch}://${ip}:${p}` });
            }
          }
        }
      }
      const seen = new Set();
      const uniq = items.filter(it => !seen.has(it.url) && seen.add(it.url)).slice(0, 35);
      listEl.innerHTML = uniq.length
        ? uniq.map(it => `<a class="btn" href="${esc(window.LanMapCore?.safeHttpUrl?.(it.url) || it.url)}" target="_blank" rel="noopener noreferrer" style="text-decoration:none;justify-content:flex-start">${esc(it.label)}</a>`).join("")
        : `<div class="hint" style="padding:6px 8px;font-size:11px">${esc(window.LanMapI18n?.t?.("ui.appsLauncherEmpty", "Run 🐳 Discover or Port Scan on servers to populate web app links.") || "Run 🐳 Discover or Port Scan on servers to populate web app links.")}</div>`;
    });

    byId("btn-health-report")?.addEventListener("click", () => {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      const bodyEl = byId("health-report-body");
      const d = app?.getData?.() || { nodes: [], links: [] };
      const nodes = d.nodes || [];
      const online = nodes.filter(n => n.online === true).length;
      const offline = nodes.filter(n => n.online === false);
      const pools = nodes.flatMap(n => (n.metrics?.pools || []).map(p => ({ host: n.label, ...p })));
      if (bodyEl) {
        const devSummary = t("ui.healthReportSummary", "{on} online / {off} offline / {tot} total")
          .replace("{on}", String(online))
          .replace("{off}", String(offline.length))
          .replace("{tot}", String(nodes.length));
        bodyEl.innerHTML =
          `<div class="kv-row"><span>${esc(t("ui.generatedWord", "Generated"))}</span><span>${esc(new Date().toLocaleString())}</span></div>` +
          `<div class="kv-row"><span>${esc(t("ui.devicesWord", "Devices"))}</span><span>${esc(devSummary)}</span></div>` +
          (offline.length ? `<div style="margin-top:6px"><b style="color:var(--red)">${esc(t("ui.offlineDevicesWord", "Offline Devices"))}</b><div class="hint">${offline.map(n => esc(n.label)).join(", ")}</div></div>` : "") +
          (pools.length ? `<div style="margin-top:6px"><b>${esc(t("ui.storagePoolsWord", "Storage Pools"))}</b>${pools.map(p => `<div class="kv-row"><span>${esc(p.host)} · ${esc(p.name)}</span><span>${esc(p.status)}</span></div>`).join("")}</div>` : "");
      }
      byId("health-report-modal")?.classList.add("open");
    });
    byId("btn-close-health-report")?.addEventListener("click", () => byId("health-report-modal")?.classList.remove("open"));
    byId("btn-print-health-report")?.addEventListener("click", () => window.print());
    byId("btn-close-baseline")?.addEventListener("click", () => byId("baseline-modal")?.classList.remove("open"));
    byId("btn-refresh-baseline")?.addEventListener("click", loadBaselineDiff);
    byId("btn-pin-baseline")?.addEventListener("click", async () => {
      const btn = byId("btn-pin-baseline");
      if (btn) btn.disabled = true;
      try {
        const resp = await fetch(apiUrl("/api/baseline"), {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ action: "save" })
        });
        const res = await resp.json().catch(() => ({}));
        if (!resp.ok || !res.ok) throw window.LanMapCore.errorFrom(res, resp.status);
        const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
        app?.flashBanner?.(`${t("ui.baselinePinnedBanner", "📌 Pinned Golden Baseline")} (${res.nodeCount || 0} ${t("ui.nodesUnit", "nodes")}, ${res.linkCount || 0} ${t("ui.linksUnit", "links")})`, 3500);
        await loadBaselineDiff();
      } catch (err) {
        const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
        app?.flashBanner?.(`${t("ui.baselineSaveFailed", "⚠ Baseline save failed:")} ${err.message}`, 4500);
      } finally {
        if (btn) btn.disabled = false;
      }
    });

    window.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        byId("baseline-modal")?.classList.remove("open");
        byId("win-help-modal")?.classList.remove("open");
        byId("labels-modal")?.classList.remove("open");
        const modal = byId("pin-modal");
        if (modal && modal.classList.contains("open")) {
          closePinModal();
        }
      }
    });
  }

  async function loadSettingsQuietly() {
    try {
      const resp = await fetch(apiUrl("/api/settings"));
      if (!resp.ok) return;
      const res = await resp.json().catch(() => null);
      if (res && res.ok) onSettingsLoaded(res);
    } catch {
      // Ignore offline errors during background boot
    }
  }

  function init(appBridge) {
    app = appBridge;
    if (!initialized) {
      initialized = true;
      installFetchWrapper();
      bindStaticDomEvents();
    }
    refreshAuthStatus();
    loadSettingsQuietly();
  }

  window.LanMapPro = {
    init,
    onTabChanged,
    onSettingsLoaded,
    refreshBadges: () => { if (lastSettings) onSettingsLoaded(lastSettings); },
    renderIpamGrid,
    renderWanLatencyCard,
    renderNodeProBadges,
    renderInspectorProHtml,
    bindInspectorPro,
    exportCsv,
    exportMarkdown,
    isLocked,
    isReadOnly,
    setViewReadOnly,
    refreshAuthStatus,
    openPinModal,
    getAuthToken,
    setAuthToken
  };

  const _regHelp = (k, tk, tf, b) => window.LanMapHelp ? window.LanMapHelp.registerTopic(k, tk, tf, b) : (window.__LanMapHelpQueue = window.__LanMapHelpQueue || []).push({ key: k, titleKey: tk, titleFallback: tf, bullets: b });
  _regHelp("campus", ...["v90HelpTCampus", "Campus", [["v58HelpCampus1", "Browse Sites, Buildings, and Floors with Dual-ISP WAN status badges and click any floor to jump straight to its architectural blueprint on the LAN Map."], ["v58HelpCampus2", "Switch to Risers, Cableways & Trunks to inspect inter-floor fiber links and vertical risers."]]]);
  _regHelp("studio", ...["v90HelpTStudio", "QR & cable print studio", [["v90HelpStudio1", "Make printable QR labels for devices, racks and cables, with a live preview of the sheet before you print."]]]);
  _regHelp("guestwifi", ...["v90HelpTGuestWifi", "Guest Wi-Fi & QR", [["v90HelpGuestWifi1", "Create a new guest Wi-Fi password every day or when you want, sent to your router through its API (OpenWrt, ASUSWRT, UniFi, Omada, MikroTik, Fritz!Box, Zyxel)."], ["v90HelpGuestWifi2", "Open Lobby / Print Poster shows the QR code guests scan to join."]]]);
  _regHelp("wallboard", ...["v90HelpTWallboard", "Wallboard", [["v54HelpWb1", "Use the Site and Slide dropdowns in the bottom bar to switch locations or jump to Map, 2.5D Rooms, Stats, Audit, Rack, IPAM, or 3D Flyby."], ["v54HelpWb2", "Click Kiosk TV for full-screen auto-rotation with live clock, burn-in shift, tall-view auto-scroll, and customizable slide presets."], ["v54HelpWb3", "Bookmark kiosk URLs like #wallboard&site=HQ, #wallboard&kiosk=1, or ?wallboard=1&interval=20 — press Esc anytime to exit."]]]);
})();
