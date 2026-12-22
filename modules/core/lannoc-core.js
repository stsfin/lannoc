/* Z9 Control Center Shared Core Helpers (Phase 20.2) — Single Source of Truth for UI modules */
(() => {
  "use strict";

  const t = (key, fb, vars) => {
    const full = String(key || "").startsWith("ui.") ? key : `ui.${key}`;
    let s = (window.LanMapI18n && typeof window.LanMapI18n.t === "function")
      ? window.LanMapI18n.t(full, fb)
      : (fb || key);
    if (vars && typeof vars === "object") {
      for (const [k, v] of Object.entries(vars)) s = s.replaceAll(`{${k}}`, String(v));
    }
    return s;
  };

  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  const safeHttpUrl = (u) => {
    const s = String(u ?? "").trim();
    return /^https?:\/\//i.test(s) ? s : "#";
  };

  const ico = (name, sz = 14) => (
    (window.LanMapUI && typeof window.LanMapUI.icon === "function" && window.LanMapUI.icon(name, sz)) ||
    (window.LanMapIcons && typeof window.LanMapIcons.svgIcon === "function" && window.LanMapIcons.svgIcon(name, sz)) ||
    ""
  );

  const toast = (msg, kind = "info") => {
    if (window.LanMapUI && typeof window.LanMapUI.toast === "function") window.LanMapUI.toast(msg, kind);
    else console.log(`[Z9 Control Center ${kind}]`, msg);
  };

  function authHeaders(extra = {}) {
    const h = Object.assign({ "Content-Type": "application/json" }, extra || {});
    try {
      if (window.LanMapAuth && typeof window.LanMapAuth.getHeaders === "function") {
        Object.assign(h, window.LanMapAuth.getHeaders());
      }
      const tok =
        sessionStorage.getItem("lanmap_auth_token_v1") ||
        localStorage.getItem("lanmap_admin_token_v1") ||
        sessionStorage.getItem("lanmap_admin_token") ||
        localStorage.getItem("lanmap_admin_token") ||
        "";
      if (tok) {
        if (!h["X-LanMap-Token"]) h["X-LanMap-Token"] = tok;
        if (!h["X-Admin-Token"]) h["X-Admin-Token"] = tok;
      }
      const guest = new URLSearchParams(window.location.search).get("guest");
      if (guest && !h["X-Guest-Token"]) h["X-Guest-Token"] = guest;
    } catch (_) {}
    return h;
  }

  async function fetchJson(url, opts = {}) {
    const timeoutMs = Number(opts.timeoutMs || 0);  // 0: as long as the server needs
    const ctrl = (timeoutMs && !opts.signal && typeof AbortController !== "undefined") ? new AbortController() : null;
    const timer = ctrl ? setTimeout(() => ctrl.abort(), timeoutMs) : null;
    try {
      const merged = ctrl ? Object.assign({ signal: ctrl.signal }, opts) : opts;
      const r = await fetch(url, merged);
      const txt = await r.text();
      let j = null;
      try { j = txt ? JSON.parse(txt) : {}; } catch (_) {}
      if (!r.ok) {
        let msg = (j && (j.error || j.message)) || `HTTP ${r.status}`;
        if (j && j.error_key && window.LanMapI18n && typeof window.LanMapI18n.t === "function") {
          const tpl = window.LanMapI18n.t(j.error_key, msg);
          const p = j.error_params || {};
          msg = String(tpl).replace(/\{(\w+)\}/g, (m, x) => (Object.prototype.hasOwnProperty.call(p, x) ? String(p[x]) : m));
        }
        throw new Error(msg);
      }
      return j || {};
    } finally {
      if (timer) clearTimeout(timer);
    }
  }

  // authHeaders plus the RMM role picked in the console: the server decides what that role may see and do.
  function rmmHeaders(extra = {}) {
    let role = "ugrp_admins";
    try { role = localStorage.getItem("lanmap_rmm_ugrp_v1") || role; } catch (_) {}
    return authHeaders({ "X-LanMap-Rmm-Group": role, ...extra });
  }

  // For what needs a fresh confirmation (Admin PIN, passkey or SSO, asked once every few minutes). null: the user cancelled.
  async function stepUpHeaders(label) {
    if (window.ensureRmmStepUp && !(await window.ensureRmmStepUp(label))) return null;
    const tok = window.getRmmStepUpToken?.() || "";
    return rmmHeaders(tok ? { "X-LanMap-StepUp-Token": tok } : {});
  }

  const postJson = (url, body, headers) => fetchJson(url, { method: "POST", headers: headers || rmmHeaders(), body: JSON.stringify(body) });

  function saveFile(name, blob) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 10000);
  }

  // Runs fn each time a main tab is opened, after the tab has drawn itself.
  const onTabOpen = (tabId, fn) => document.getElementById(tabId)?.addEventListener("click", () => setTimeout(fn, 180));

  function ensureSettingsCard(id, cat) {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return null;
    let card = document.getElementById(id);
    if (!card) {
      card = document.createElement("div");
      card.id = id;
      card.className = "settings-card";
      if (cat) {
        card.dataset.v26Cat = cat;
        card.dataset.settingsCat = cat;
      }
      grid.appendChild(card);
    }
    return card;
  }

  function nodeIp(n) {
    if (!n || typeof n !== "object") return "";
    if (n.ip && String(n.ip).trim()) return String(n.ip).trim();
    if (Array.isArray(n.ips) && n.ips.length) return String(n.ips[0] || "").trim();
    return "";
  }

  async function copyText(text, successMsg) {
    const str = String(text || "");
    if (!str) return false;
    let ok = false;
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(str);
        ok = true;
      }
    } catch (_) {}
    if (!ok) {
      try {
        const ta = document.createElement("textarea");
        ta.value = str;
        ta.setAttribute("readonly", "");
        ta.style.cssText = "position:fixed;left:-9999px;top:0;opacity:0";
        document.body.appendChild(ta);
        ta.focus();
        ta.select();
        ok = document.execCommand("copy");
        ta.remove();
      } catch (_) {}
    }
    if (ok) toast(successMsg || t("copied", "Copied to clipboard"), "ok");
    else toast(t("copyFailed", "Copy failed — select and press Ctrl+C"), "warn");
    return ok;
  }

  window.LanMapCore = { t, esc, safeHttpUrl, ico, toast, authHeaders, rmmHeaders, stepUpHeaders, fetchJson, postJson, saveFile, onTabOpen, ensureSettingsCard, nodeIp, copyText };
})();
