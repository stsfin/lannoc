/* LAN NOC Phase 15 — Unified Themed Dialog, Toast, Modal Manager & Collapsible Left Sidebar (`window.LanMapUI`)
 * Zero external dependencies. Respects all 5 built-in themes via CSS variables.
 */
(() => {
  "use strict";

  const esc = (s) =>
    String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const ico = (name, size = 15, solo = false) =>
    window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon(name, size, solo) : "";
  const t = (key, fb) => window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb;

  const SIDEBAR_EN_KEY = "lanmap_sidebar_nav_v1";
  const SIDEBAR_COL_KEY = "lanmap_sidebar_collapsed_v1";
  const _modalStack = [];
  let _stylesInjected = false;

  function injectStyles() {
    if (_stylesInjected || document.getElementById("lanmap-ui-phase15-css")) return;
    _stylesInjected = true;
    const st = document.createElement("style");
    st.id = "lanmap-ui-phase15-css";
    st.textContent = `
      #lmui-toast-stack {
        position: fixed; right: 18px; bottom: 22px; z-index: 10050;
        display: flex; flex-direction: column; gap: 8px; pointer-events: none; max-width: 380px;
      }
      .lmui-toast {
        pointer-events: auto; background: var(--panel); color: var(--text);
        border: 1px solid var(--border); border-left: 4px solid var(--accent, #38bdf8);
        padding: 10px 14px; border-radius: 10px; font-size: 12.5px; font-weight: 600;
        box-shadow: 0 12px 32px rgba(0, 0, 0, .38); display: flex; align-items: center; gap: 9px;
        opacity: 0; transform: translateY(8px); transition: opacity .2s ease, transform .2s ease;
      }
      .lmui-toast.show { opacity: 1; transform: translateY(0); }
      .lmui-toast.warn { border-left-color: #f59e0b; }
      .lmui-toast.err  { border-left-color: #ef4444; }
      .lmui-toast.ok   { border-left-color: #22c55e; }

      .lmui-backdrop {
        position: fixed; inset: 0; z-index: 10020; background: rgba(0, 0, 0, .56);
        backdrop-filter: blur(3px); display: flex; align-items: center; justify-content: center;
        padding: 16px; animation: lmuiFadeIn .15s ease;
      }
      .lmui-dialog {
        background: var(--panel); color: var(--text); border: 1px solid var(--border);
        border-radius: 14px; width: 100%; max-width: 480px; max-height: 88vh;
        display: flex; flex-direction: column; overflow: hidden;
        box-shadow: 0 22px 60px rgba(0, 0, 0, .48); animation: lmuiPopIn .16s ease;
      }
      .lmui-dialog-head {
        display: flex; align-items: center; justify-content: space-between; gap: 10px;
        padding: 13px 16px; border-bottom: 1px solid var(--border); background: var(--panel2);
      }
      .lmui-dialog-title {
        margin: 0; font-size: 14.5px; font-weight: 700; display: inline-flex; align-items: center; gap: 8px;
      }
      .lmui-dialog-body {
        padding: 15px 16px; overflow-y: auto; font-size: 13px; line-height: 1.55; white-space: pre-wrap;
      }
      .lmui-dialog-foot {
        display: flex; align-items: center; justify-content: flex-end; gap: 8px;
        padding: 11px 16px; border-top: 1px solid var(--border); background: var(--panel2);
      }
      @keyframes lmuiFadeIn { from { opacity: 0; } to { opacity: 1; } }
      @keyframes lmuiPopIn  { from { opacity: 0; transform: scale(.96); } to { opacity: 1; transform: scale(1); } }

      /* Phase 15: Optional Collapsible Left Sidebar Navigation */
      body.lm-sidebar-nav {
        --lm-sb-w: 196px;
        padding-left: var(--lm-sb-w);
      }
      body.lm-sidebar-nav.lm-sidebar-collapsed {
        --lm-sb-w: 56px;
      }
      body.lm-sidebar-nav .tabs {
        position: fixed !important; left: 0; top: 0; bottom: 0; width: var(--lm-sb-w);
        flex-direction: column !important; align-items: stretch !important; justify-content: flex-start !important;
        gap: 4px !important; padding: 10px 8px 16px !important; margin: 0 !important;
        background: var(--panel) !important; border-right: 1px solid var(--border) !important;
        z-index: 950 !important; overflow-y: auto; overflow-x: hidden;
        transition: width .18s ease;
      }
      body.lm-sidebar-nav .tabs .tab-btn {
        justify-content: flex-start !important; width: 100% !important; text-align: left;
        padding: 8px 10px !important; border-radius: 9px !important; white-space: nowrap;
        overflow: hidden; text-overflow: ellipsis;
      }
      body.lm-sidebar-nav .tabs #tab-settings::before {
        display: none !important;
      }
      body.lm-sidebar-nav .tabs #tab-settings {
        margin-top: 8px !important; border-top: 1px solid var(--border) !important; padding-top: 10px !important;
      }
      body.lm-sidebar-nav.lm-sidebar-collapsed .tabs .tab-btn {
        justify-content: center !important; padding: 9px 6px !important; font-size: 0 !important;
      }
      body.lm-sidebar-nav.lm-sidebar-collapsed .tabs .tab-btn svg {
        margin: 0 !important; width: 18px !important; height: 18px !important;
      }
      #lmui-sb-toggle {
        display: none; align-items: center; justify-content: center; gap: 6px;
        margin-bottom: 6px; padding: 6px 8px; border-radius: 8px;
        border: 1px solid var(--border); background: var(--panel2); color: var(--text);
        cursor: pointer; font-size: 11.5px; font-weight: 600;
      }
      body.lm-sidebar-nav #lmui-sb-toggle { display: flex; }
      body.lm-sidebar-nav.lm-sidebar-collapsed #lmui-sb-toggle span { display: none; }

      @media (max-width: 820px) {
        body.lm-sidebar-nav { padding-left: 0 !important; }
        body.lm-sidebar-nav .tabs {
          transform: translateX(-100%); transition: transform .2s ease;
          width: 220px !important; box-shadow: 12px 0 36px rgba(0, 0, 0, .45);
        }
        body.lm-sidebar-nav.lm-sidebar-drawer-open .tabs { transform: translateX(0); }
        #lmui-mobile-drawer-btn { display: inline-flex !important; }
      }
      #lmui-mobile-drawer-btn {
        display: none; align-items: center; justify-content: center;
      }
    `;
    document.head.appendChild(st);
  }

  // ── 1. Unified Toast System ──────────────────────────────────────────────
  function toast(msg, kind = "ok", durationMs = 3600) {
    injectStyles();
    let stack = document.getElementById("lmui-toast-stack");
    if (!stack) {
      stack = document.createElement("div");
      stack.id = "lmui-toast-stack";
      document.body.appendChild(stack);
    }
    const el = document.createElement("div");
    el.className = `lmui-toast ${kind || "ok"}`;
    const iconName = kind === "err" ? "alert" : kind === "warn" ? "alert" : "check";
    const col = kind === "err" ? "#ef4444" : kind === "warn" ? "#f59e0b" : "#22c55e";
    el.innerHTML = `<span style="color:${col};display:inline-flex;flex-shrink:0">${ico(iconName, 16, true)}</span><span style="flex:1">${esc(msg)}</span>`;
    stack.appendChild(el);
    requestAnimationFrame(() => el.classList.add("show"));
    setTimeout(() => {
      el.classList.remove("show");
      setTimeout(() => el.remove(), 220);
    }, Math.max(1200, Number(durationMs) || 3600));
  }

  // ── 2. Unified Modal Manager ─────────────────────────────────────────────
  function closeModal(id) {
    const idx = id ? _modalStack.findIndex((m) => m.id === id) : _modalStack.length - 1;
    if (idx < 0) return;
    const item = _modalStack.splice(idx, 1)[0];
    item.el?.remove();
    try { item.onClose?.(); } catch (_) {}
    try { item.prevFocus?.focus?.(); } catch (_) {}
  }

  function openModal({
    id = "",
    title = "LAN NOC",
    icon = "info",
    bodyHtml = "",
    content = null,
    footerHtml = "",
    maxWidth = "520px",
    closeOnBackdrop = true,
    onMount = null,
    onClose = null,
  } = {}) {
    injectStyles();
    const mid = id || `lmui-modal-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
    if (id) closeModal(id);
    const prevFocus = document.activeElement;
    const bd = document.createElement("div");
    bd.className = "lmui-backdrop";
    bd.id = mid;
    bd.style.zIndex = String(10020 + _modalStack.length * 5);
    bd.innerHTML = `
      <div class="lmui-dialog" style="max-width:${esc(maxWidth)}" role="dialog" aria-modal="true">
        <div class="lmui-dialog-head">
          <h3 class="lmui-dialog-title">${ico(icon, 16)}<span>${esc(title)}</span></h3>
          <button type="button" class="btn xs lmui-x" aria-label="Close">✕</button>
        </div>
        <div class="lmui-dialog-body">${bodyHtml}</div>
        ${footerHtml ? `<div class="lmui-dialog-foot">${footerHtml}</div>` : ""}
      </div>
    `;
    document.body.appendChild(bd);
    if (content) {
      const bodyHost = bd.querySelector(".lmui-dialog-body");
      if (bodyHost) {
        if (typeof content === "string") bodyHost.innerHTML = content;
        else if (content instanceof Node) bodyHost.appendChild(content);
      }
    }
    const entry = { id: mid, el: bd, prevFocus, onClose };
    _modalStack.push(entry);

    bd.querySelector(".lmui-x")?.addEventListener("click", () => closeModal(mid));
    if (closeOnBackdrop) {
      bd.addEventListener("click", (ev) => {
        if (ev.target === bd) closeModal(mid);
      });
    }
    if (typeof onMount === "function") {
      try { onMount(bd, () => closeModal(mid)); } catch (_) {}
    }
    return mid;
  }

  document.addEventListener("keydown", (ev) => {
    // defaultPrevented: Escape already used inside the dialog (web terminal, remote desktop, a menu)
    if (ev.key === "Escape" && _modalStack.length > 0 && !ev.defaultPrevented) {
      ev.preventDefault();
      closeModal();
    }
  });

  // ── 3. Themed Promise Dialogs (alert / confirm / prompt) ─────────────────
  function alertDialog(message, { title = "LAN NOC", kind = "info" } = {}) {
    return new Promise((resolve) => {
      const icon = kind === "err" ? "alert" : kind === "warn" ? "alert" : "info";
      openModal({
        title,
        icon,
        maxWidth: "440px",
        bodyHtml: esc(message),
        footerHtml: `<button type="button" class="btn xs primary lmui-ok">${esc(t("okBtn", "OK"))}</button>`,
        onClose: () => resolve(),
        onMount: (bd, close) => {
          const btn = bd.querySelector(".lmui-ok");
          btn?.addEventListener("click", () => close());
          setTimeout(() => btn?.focus(), 20);
        },
      });
    });
  }

  function confirmDialog(message, { title = "Confirm", confirmText = "Confirm", cancelText = "Cancel", danger = false } = {}) {
    return new Promise((resolve) => {
      let settled = false;
      const done = (val) => { if (!settled) { settled = true; resolve(val); } };
      openModal({
        title,
        icon: danger ? "alert" : "shield",
        maxWidth: "450px",
        bodyHtml: esc(message),
        footerHtml: `
          <button type="button" class="btn xs lmui-cancel">${esc(cancelText)}</button>
          <button type="button" class="btn xs ${danger ? "danger" : "primary"} lmui-ok" ${danger ? 'style="background:#ef4444;border-color:#ef4444;color:#fff"' : ""}>${esc(confirmText)}</button>
        `,
        onClose: () => done(false),
        onMount: (bd, close) => {
          bd.querySelector(".lmui-cancel")?.addEventListener("click", () => { done(false); close(); });
          const okBtn = bd.querySelector(".lmui-ok");
          okBtn?.addEventListener("click", () => { done(true); close(); });
          setTimeout(() => okBtn?.focus(), 20);
        },
      });
    });
  }

  function promptDialog(message, defaultValue = "", { title = "Input", placeholder = "", type = "text", inputType = "" } = {}) {
    const resolvedType = inputType || type || "text";
    const acAttr = resolvedType === "password" ? ' autocomplete="new-password"' : "";
    return new Promise((resolve) => {
      let settled = false;
      const done = (val) => { if (!settled) { settled = true; resolve(val); } };
      openModal({
        title,
        icon: resolvedType === "password" ? "key" : "edit",
        maxWidth: "460px",
        bodyHtml: `<div style="display:flex;flex-direction:column;gap:8px"><div>${esc(message)}</div><input type="${esc(resolvedType)}"${acAttr} class="lmui-inp" value="${esc(defaultValue)}" placeholder="${esc(placeholder)}" style="width:100%" /></div>`,
        footerHtml: `
          <button type="button" class="btn xs lmui-cancel">${esc(t("cancelBtn", "Cancel"))}</button>
          <button type="button" class="btn xs primary lmui-ok">${esc(t("okBtn", "OK"))}</button>
        `,
        onClose: () => done(null),
        onMount: (bd, close) => {
          const inp = bd.querySelector(".lmui-inp");
          bd.querySelector(".lmui-cancel")?.addEventListener("click", () => { done(null); close(); });
          const submit = () => { done(inp ? inp.value : ""); close(); };
          bd.querySelector(".lmui-ok")?.addEventListener("click", submit);
          inp?.addEventListener("keydown", (ev) => { if (ev.key === "Enter") { ev.preventDefault(); submit(); } });
          setTimeout(() => { inp?.focus(); inp?.select?.(); }, 20);
        },
      });
    });
  }

  // ── 4. Collapsible Left Sidebar Navigation & Mobile Drawer ───────────────
  function isSidebarNavEnabled() {
    try { return localStorage.getItem(SIDEBAR_EN_KEY) === "1"; } catch (_) { return false; }
  }
  function isSidebarCollapsed() {
    try { return localStorage.getItem(SIDEBAR_COL_KEY) === "1"; } catch (_) { return false; }
  }
  function applySidebarState() {
    injectStyles();
    const en = isSidebarNavEnabled();
    const col = isSidebarCollapsed();
    document.body.classList.toggle("lm-sidebar-nav", en);
    document.body.classList.toggle("lm-sidebar-collapsed", en && col);

    const tabs = document.querySelector(".tabs");
    if (tabs && en && !document.getElementById("lmui-sb-toggle")) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.id = "lmui-sb-toggle";
      btn.title = t("v57SidebarToggle", "Collapse / Expand Sidebar");
      btn.innerHTML = `${ico("sidebar", 15, true)}<span>${esc(t("v57SidebarCollapse", "Collapse"))}</span>`;
      btn.addEventListener("click", () => {
        try { localStorage.setItem(SIDEBAR_COL_KEY, isSidebarCollapsed() ? "0" : "1"); } catch (_) {}
        applySidebarState();
      });
      tabs.insertAdjacentElement("afterbegin", btn);
    }

    const topbar = document.querySelector(".topbar") || document.querySelector("header");
    if (topbar && en && !document.getElementById("lmui-mobile-drawer-btn")) {
      const mb = document.createElement("button");
      mb.type = "button";
      mb.id = "lmui-mobile-drawer-btn";
      mb.className = "btn xs";
      mb.innerHTML = ico("menu", 15, true) || "☰";
      mb.title = t("v57MobileMenu", "Navigation Menu");
      mb.addEventListener("click", () => document.body.classList.toggle("lm-sidebar-drawer-open"));
      topbar.insertAdjacentElement("afterbegin", mb);
      tabs?.addEventListener("click", (ev) => {
        if (ev.target.closest(".tab-btn")) document.body.classList.remove("lm-sidebar-drawer-open");
      });
    }
  }

  function setSidebarNavEnabled(v) {
    try { localStorage.setItem(SIDEBAR_EN_KEY, v ? "1" : "0"); } catch (_) {}
    applySidebarState();
  }

  window.LanMapUI = {
    toast,
    alert: alertDialog,
    confirm: confirmDialog,
    prompt: promptDialog,
    openModal,
    closeModal,
    isSidebarNavEnabled,
    setSidebarNavEnabled,
    applySidebarState,
  };

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", applySidebarState);
  else applySidebarState();
})();
