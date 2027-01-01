/* Z9 Control Center Shared Core Helpers (Phase 20.2) — Single Source of Truth for UI modules */
(() => {
  "use strict";

  const t = (key, fb, vars) => {
    const full = String(key || "").includes(".") ? key : `ui.${key}`;  // "textMap.Address" names its section itself
    let s = (window.Z9I18n && typeof window.Z9I18n.t === "function")
      ? window.Z9I18n.t(full, fb)
      : (fb || key);
    if (vars && typeof vars === "object") {
      for (const [k, v] of Object.entries(vars)) s = s.replaceAll(`{${k}}`, String(v));
    }
    return s;
  };
  const trMsg = (s) => (window.Z9I18n?.translateMsg?.(String(s || "")) || String(s || ""));

  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  const safeHttpUrl = (u) => {
    const s = String(u ?? "").trim();
    return /^https?:\/\//i.test(s) ? s : "#";
  };

  const ico = (name, sz = 14) => (
    (window.Z9UI && typeof window.Z9UI.icon === "function" && window.Z9UI.icon(name, sz)) ||
    (window.Z9Icons && typeof window.Z9Icons.svgIcon === "function" && window.Z9Icons.svgIcon(name, sz)) ||
    ""
  );

  const toast = (msg, kind = "info") => {
    if (window.Z9UI && typeof window.Z9UI.toast === "function") window.Z9UI.toast(msg, kind);
    else console.log(`[Z9 Control Center ${kind}]`, msg);
  };

  function authHeaders(extra = {}) {
    const h = Object.assign({ "Content-Type": "application/json" }, extra || {});
    try {
      if (window.Z9Auth && typeof window.Z9Auth.getHeaders === "function") {
        Object.assign(h, window.Z9Auth.getHeaders());
      }
      const tok =
        sessionStorage.getItem("z9_auth_token_v1") ||
        localStorage.getItem("z9_admin_token_v1") ||
        sessionStorage.getItem("z9_admin_token") ||
        localStorage.getItem("z9_admin_token") ||
        "";
      if (tok) {
        if (!h["X-Z9-Token"]) h["X-Z9-Token"] = tok;
        if (!h["X-Admin-Token"]) h["X-Admin-Token"] = tok;
      }
      const guest = new URLSearchParams(window.location.search).get("guest");
      if (guest && !h["X-Guest-Token"]) h["X-Guest-Token"] = guest;
    } catch (_) {}
    return h;
  }

  // A text the server sent with a key: in the user's language, with its {name} parts filled in. The key comes with or without "ui.".
  function serverText(key, english, params) {
    const full = String(key || "").includes(".") ? key : `ui.${key}`;  // "textMap.Address" names its section itself
    const text = key && window.Z9I18n?.t ? window.Z9I18n.t(full, english) : english;
    return String(text ?? "").replace(/\{(\w+)\}/g, (m, x) => (Object.prototype.hasOwnProperty.call(params || {}, x) ? String(params[x]) : m));
  }

  // An error answer as an Error with a translated message; .key and .data hold what the server sent.
  function errorFrom(j, status) {
    const err = new Error(serverText(j?.error_key, j?.error || j?.message || `HTTP ${status}`, j?.error_params));
    err.status = status;
    err.key = j?.error_key || "";
    err.data = j || {};
    return err;
  }

  // For what restarts a device or cuts its power. send(extra) makes the request with extra in its body. When somebody
  // else has locked the device in the war room, the user is asked first. null: the user left it.
  async function sendUnlessLocked(send) {
    let engineer = "";
    try { engineer = localStorage.getItem("z9_wr_actor") || ""; } catch (_) {}
    try {
      return await send({ engineer });
    } catch (e) {
      if (e.key !== "wrLocked") throw e;
      const ask = `${e.message} ${t("ui.wrLockAnyway", "Do it anyway?")}`;
      const go = window.Z9UI?.confirm ? await window.Z9UI.confirm(ask, { danger: true }) : window.confirm(ask);
      return go ? send({ engineer, override_lock: true }) : null;
    }
  }

  let asking = 0;
  const isAsking = () => asking > 0;

  async function fetchJson(url, opts = {}) {
    const timeoutMs = Number(opts.timeoutMs || 0);  // 0: as long as the server needs
    const ctrl = (timeoutMs && !opts.signal && typeof AbortController !== "undefined") ? new AbortController() : null;
    const timer = ctrl ? setTimeout(() => ctrl.abort(), timeoutMs) : null;
    asking += 1;
    try {
      const merged = ctrl ? Object.assign({ signal: ctrl.signal }, opts) : opts;
      const r = await fetch(url, merged);
      const txt = await r.text();
      let j = null;
      try { j = txt ? JSON.parse(txt) : {}; } catch (_) {}
      if (!r.ok) throw errorFrom(j, r.status);
      return j || {};
    } finally {
      asking -= 1;
      if (timer) clearTimeout(timer);
    }
  }

  // authHeaders plus the RMM role picked in the console: the server decides what that role may see and do.
  function rmmHeaders(extra = {}) {
    let role = "ugrp_admins";
    try { role = localStorage.getItem("z9_rmm_ugrp_v1") || role; } catch (_) {}
    return authHeaders({ "X-Z9-Rmm-Group": role, ...extra });
  }

  // For what needs a fresh confirmation (PIN, password, passkey or SSO, asked once every few minutes). null: the user cancelled.
  async function stepUpHeaders(label, url = "") {
    if (window.ensureRmmStepUp && !(await window.ensureRmmStepUp(label, url))) return null;
    const tok = window.getRmmStepUpToken?.() || "";
    return rmmHeaders(tok ? { "X-Z9-StepUp-Token": tok } : {});
  }

  const postJson = (url, body, headers) => fetchJson(url, { method: "POST", headers: headers || rmmHeaders(), body: JSON.stringify(body) });

  // postJson for what needs that confirmation. null: the user cancelled.
  async function postConfirmed(url, body, label) {
    const headers = await stepUpHeaders(label, url);
    if (!headers) return null;
    try { return await postJson(url, body, headers); }
    catch (e) {
      if (!e.data?.step_up_required || !window.Z9StepUp) throw e;
    }
    window.Z9StepUp.forget(); // it has run out on the server: ask once more
    const again = await stepUpHeaders(label, url);
    return again && postJson(url, body, again);
  }

  function saveFile(name, blob) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 10000);
  }

  // A window of its own. Call it in the click itself: once something has been loaded, the browser blocks it.
  function openWindow() {
    const w = window.open("", "_blank");
    if (!w) toast(t("popupBlocked", "The browser blocked the new window. Allow pop-ups for this page and try again."), "warn");
    return w;
  }

  function fillWindow(w, html) {
    w.document.write(html || "");
    w.document.close();
  }

  // Shows a finished report in a window of its own and opens the print dialog.
  function printHtml(html) {
    const w = openWindow();
    if (!w) return;
    fillWindow(w, html);
    setTimeout(() => w.print(), 250);
  }

  // A page or file of the server behind a link. The browser sends no sign-in along with a link, so a server that asks
  // for one refused it: with a sign-in at hand it is fetched here instead.
  async function openServerLink(a) {
    const w = a.target === "_blank" ? openWindow() : null;
    if (a.target === "_blank" && !w) return;
    try {
      const r = await fetch(a.href, { headers: rmmHeaders() });
      if (!r.ok) throw errorFrom(await r.json().catch(() => ({})), r.status);
      const name = a.download || (/filename="?([^";]+)/.exec(r.headers.get("Content-Disposition") || "") || [])[1];
      if (w && !name && /text\/html/.test(r.headers.get("Content-Type"))) return fillWindow(w, await r.text());
      w?.close();
      saveFile(name || a.pathname.split("/").pop(), await r.blob());
    } catch (e) {
      w?.close();
      toast(e.message, "err");
    }
  }

  document.addEventListener("click", (e) => {
    const a = e.target.closest?.('a[href^="/api/"]');
    if (!a || e.defaultPrevented || e.ctrlKey || e.metaKey || e.shiftKey || a.pathname.startsWith("/api/v35/oidc/") || !authHeaders()["X-Z9-Token"]) return;
    e.preventDefault();
    openServerLink(a);
  });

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

  // The IPv6 addresses of a device, typed or found by a scan, when IPv6 is switched on in Settings.
  function nodeIpv6(n) {
    if (!window.Z9App?.isIpv6Enabled?.()) return [];
    return [...new Set([...(n.ipv6 || []), ...(n.ipv6Found || [])].map((a) => String(a || "").trim()).filter(Boolean))];
  }

  // An address as it stands in a URL: IPv6 needs [ ] there.
  const urlHost = (ip) => (/^[^[]*:.*:/.test(String(ip || "")) ? `[${ip}]` : String(ip || ""));

  function nodeIp(n) {
    if (!n || typeof n !== "object") return "";
    if (n.ip && String(n.ip).trim()) return String(n.ip).trim();
    if (Array.isArray(n.ips) && n.ips.length) return String(n.ips[0] || "").trim();
    return nodeIpv6(n)[0] || "";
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

  // What a server answer says went wrong, translated.
  const errorText = (j) => errorFrom(j, "").message;

  // Puts a device on the map next to the router and links the two. Undo takes it off again.
  function addMapNode(node, link) {
    const app = window.Z9App;
    const topo = app?.getData?.();
    if (!topo) return false;
    const of = (...cats) => topo.nodes.find((n) => cats.includes(n.category));
    const router = of("router") || of("modem", "wan");
    app.pushUndoState?.(node.label);
    const { dx = 200, dy = -90, ...rest } = node;
    topo.nodes.push({ ips: [], mac: null, vendor: "", ports: [], pingMs: null, room: "", notes: "", online: null, discovered: false, confirmed: true, ...rest,
      x: Number(router?.x ?? 400) + dx, y: Math.max(40, Number(router?.y ?? 160) + dy) });
    if (router) {
      topo.links = topo.links || [];
      topo.links.push({ id: `l-${Date.now()}`, from: router.id, to: node.id, confirmed: true, ...link });
    }
    app.saveData?.(true);
    app.render?.();
    return true;
  }

  function fmtBytes(n) {
    const v = Number(n) || 0;
    if (v >= 1e9) return `${(v / 1e9).toFixed(2)} GB`;
    if (v >= 1e6) return `${(v / 1e6).toFixed(1)} MB`;
    if (v >= 1e3) return `${(v / 1e3).toFixed(1)} KB`;
    return `${v} B`;
  }

  // Draws a list again only when something in it has changed: a redraw under the mouse swallows the click. True when it did.
  function setHtml(el, html) {
    if (!el || el._lastHtml === html) return false;
    el._lastHtml = html;
    el.innerHTML = html;
    return true;
  }

  // The translator remembers the first placeholder of a field and would put it back over a new one.
  const setPlaceholder = (el, text) => { delete el.dataset.i18nPhOrig; el.placeholder = text; };

  // The encryption that a database address asks for by itself ("" when it says nothing): the choice on the page follows it.
  function dbTlsOf(dsn) {
    const q = String(dsn || "").split("?").slice(1).join("?");
    const val = (k) => ((q.match(new RegExp(`(?:^|&)${k}=([^&#]*)`, "i")) || [])[1] || "").toLowerCase();
    const trust = val("trustServerCertificate"), mode = val("sslmode");
    if (trust) return ["1", "true", "yes"].includes(trust) ? "require" : "verify-full";
    return mode === "verify-ca" ? "verify-full" : mode;
  }

  // The pages below a tab, for the sidebar: tab -> { list: () => [{ id, label }], current: () => id, open: (id) => … }. A page that
  // changes them says "z9:subpage".
  const subpages = {};
  const tellSubpage = () => window.dispatchEvent(new CustomEvent("z9:subpage"));

  window.Z9Core = { subpages, tellSubpage, dbTlsOf, fmtBytes, t, trMsg, esc, safeHttpUrl, ico, toast, authHeaders, rmmHeaders, stepUpHeaders, fetchJson, isAsking, postJson, postConfirmed, errorFrom, serverText, sendUnlessLocked, errorText, addMapNode, saveFile, openWindow, printHtml, onTabOpen, ensureSettingsCard, nodeIp, nodeIpv6, urlHost, copyText, setHtml, setPlaceholder };
})();
