/* ═══ formerly lannoc-v59.js ═══ */
/* Z9 Control Center v5.9 — Phase 19.2-19.8 UI + Dynamic Stats/Audit Header & Card Visibility
 * - Dynamic Stats & Audit Card Visibility (Header button + Settings -> Appearance card)
 * - Matching Audit Header Bar (Columns, Customize Cards, Reset Layout)
 * - 19.2 Server RMM Agent Probe Mode + Probe vs. Agent Guide
 * - 19.3 Remote File Browser & Transfer
 * - 19.4 Remote Registry / Sysctl / Config Editor + Diff & Rollback
 * - 19.5 Zero-Touch Software Deployment Catalog ("App Store")
 * - 19.6 USB & Removable Media Guard + Manual/Auto Server Role + Server-Only Full USB Disable
 * - 19.7 macOS FileVault Escrow & SIP/Gatekeeper/Firewall/MDM Posture
 * - 19.8 BGP / ASN, DNSBL, Custom Domain / Mailhost Audit & MXToolbox API (Audit tab)
 */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const ico = (name, sz = 14) => (window.LanMapUI?.icon?.(name, sz) || window.LanMapIcons?.svgIcon?.(name, sz) || "");
  const toast = (msg, kind = "info") => (window.LanMapUI?.toast ? window.LanMapUI.toast(msg, kind) : console.log(msg));

  function authHeaders() {
    const h = { "Content-Type": "application/json" };
    try {
      if (window.LanMapAuth?.getHeaders) Object.assign(h, window.LanMapAuth.getHeaders());
      const tok =
        sessionStorage.getItem("lanmap_auth_token_v1") ||
        localStorage.getItem("lanmap_admin_token_v1") ||
        sessionStorage.getItem("lanmap_admin_token") ||
        localStorage.getItem("lanmap_admin_token") ||
        "";
      if (tok) {
        h["X-LanMap-Token"] = tok;
        h["X-Admin-Token"] = tok;
      }
    } catch (_) {}
    return h;
  }

  async function fetchJson(url, opts = {}) {
    const r = await fetch(url, opts);
    const txt = await r.text();
    let j = null;
    try { j = txt ? JSON.parse(txt) : {}; } catch (_) {}
    if (!r.ok) throw new Error(errText(j, (j && (j.error || j.message)) || `HTTP ${r.status}`));
    return j || {};
  }

  const fill = (text, params) => String(text).replace(/\{(\w+)\}/g, (m, k) => (params && k in params ? String(params[k]) : m));
  // Server texts come with a key and its values: <name>_key and <name>_params.
  const errText = (o, fb, name = "error") => (o && o[`${name}_key`] ? fill(t(o[`${name}_key`], fb), o[`${name}_params`]) : fb);

  // For what reaches into an endpoint: asks for the Admin PIN, a passkey or SSO first (once every few minutes).
  // null when the user cancels.
  async function postConfirmed(url, body, label) {
    if (window.ensureRmmStepUp && !(await window.ensureRmmStepUp(label))) return null;
    const tok = window.getRmmStepUpToken?.() || "";
    return fetchJson(url, { method: "POST", headers: { ...authHeaders(), ...(tok ? { "X-LanMap-StepUp-Token": tok } : {}) }, body: JSON.stringify(body) });
  }

  // ── 1. Dynamic Stats & Audit Card Visibility + Audit Header Bar ───────────
  const HIDDEN_CARDS_KEY = "lanmap_hidden_cards_v1";
  const AUDIT_COLS_KEY = "lanmap_audit_cols_v1";

  function loadHiddenCards() {
    try {
      const arr = JSON.parse(localStorage.getItem(HIDDEN_CARDS_KEY) || "[]");
      return new Set(Array.isArray(arr) ? arr : []);
    } catch (_) { return new Set(); }
  }

  function saveHiddenCards(setObj) {
    try { localStorage.setItem(HIDDEN_CARDS_KEY, JSON.stringify(Array.from(setObj))); } catch (_) {}
  }

  function cardKey(el) {
    return el.id || el.getAttribute("data-stats-id") || el.getAttribute("data-audit-id") || "";
  }

  function cardTitle(el) {
    const h = el.querySelector("h2, h3, .settings-card-head strong");
    const raw = (h ? h.textContent : "").replace(/\s+/g, " ").trim();
    return raw || cardKey(el) || "Card";
  }

  function discoverGridCards(gridId) {
    const grid = document.getElementById(gridId);
    if (!grid) return [];
    const out = [];
    Array.from(grid.children).forEach((el) => {
      if (!el.classList || !el.classList.contains("stats-chart-card")) return;
      const k = cardKey(el);
      if (!k || k === "header" || k === "v59-audit-header") return;
      out.push({ key: k, title: cardTitle(el), el });
    });
    return out;
  }

  function applyCardVisibility() {
    const hidden = loadHiddenCards();
    ["stats-grid", "audit-grid"].forEach((gid) => {
      discoverGridCards(gid).forEach(({ key, el }) => {
        el.style.display = hidden.has(key) ? "none" : "";
      });
    });
  }

  function applyAuditCols(val) {
    const grid = document.getElementById("audit-grid");
    if (!grid) return;
    const v = String(val || localStorage.getItem(AUDIT_COLS_KEY) || "auto");
    try { localStorage.setItem(AUDIT_COLS_KEY, v); } catch (_) {}
    if (v === "1") grid.style.gridTemplateColumns = "1fr";
    else if (v === "2") grid.style.gridTemplateColumns = "repeat(2, minmax(0, 1fr))";
    else if (v === "3") grid.style.gridTemplateColumns = "repeat(3, minmax(0, 1fr))";
    else grid.style.gridTemplateColumns = "";
  }

  function openCardVisibilityModal(scope = "both") {
    const hidden = loadHiddenCards();
    const renderSection = (gid, title) => {
      const cards = discoverGridCards(gid);
      if (!cards.length) return `<div class="hint">No cards loaded in ${esc(title)} yet. Open the tab once to populate.</div>`;
      return `
        <div style="margin-bottom:10px">
          <div style="font-weight:700;font-size:12px;margin-bottom:6px;color:var(--accent)">${esc(title)} (${cards.length})</div>
          <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:6px">
            ${cards.map((c) => `
              <label style="display:flex;align-items:center;gap:7px;padding:6px 9px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);font-size:12px;cursor:pointer">
                <input type="checkbox" data-vis-card="${esc(c.key)}" ${hidden.has(c.key) ? "" : "checked"} />
                <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="${esc(c.title)}">${esc(c.title)}</span>
              </label>
            `).join("")}
          </div>
        </div>
      `;
    };
    const bodyHtml = `
      <div style="display:flex;flex-direction:column;gap:10px">
        <div class="hint" style="font-size:12px">${esc(t("v59CardVisDesc", "Toggle which cards are shown in Stats and Audit. This list populates dynamically from all active modules."))}</div>
        ${(scope === "both" || scope === "stats") ? renderSection("stats-grid", t("v59StatsCardsLbl", "Stats Cards")) : ""}
        ${(scope === "both" || scope === "audit") ? renderSection("audit-grid", t("v59AuditCardsLbl", "Audit Cards")) : ""}
        <div style="display:flex;justify-content:flex-end;gap:8px;padding-top:6px;border-top:1px solid var(--border)">
          <button type="button" class="btn xs" id="v59-vis-showall">${esc(t("v59ShowAllCards", "Show All"))}</button>
          <button type="button" class="btn xs primary" id="v59-vis-done">${esc(t("closeBtn", "Done"))}</button>
        </div>
      </div>
    `;
    let bd = document.getElementById("v59-vis-modal");
    if (!bd) {
      bd = document.createElement("div");
      bd.id = "v59-vis-modal";
      bd.style.cssText = "position:fixed;inset:0;z-index:10020;background:rgba(2,6,23,.72);display:flex;align-items:center;justify-content:center;padding:16px";
      document.body.appendChild(bd);
    }
    bd.innerHTML = `
      <div class="modal-card" style="max-width:740px;width:100%;max-height:84vh;display:flex;flex-direction:column;overflow:hidden">
        <div class="modal-head">
          <h3 style="margin:0;display:inline-flex;align-items:center;gap:6px">${ico("layers", 15)} ${esc(t("v59CardVisTitle", "Customize Stats & Audit Cards"))}</h3>
          <button type="button" class="btn xs" id="v59-vis-x">✕</button>
        </div>
        <div style="padding:14px 16px;overflow:auto">${bodyHtml}</div>
      </div>
    `;
    const close = () => bd.remove();
    bd.onclick = (e) => { if (e.target === bd) close(); };
    bd.querySelector("#v59-vis-x")?.addEventListener("click", close);
    bd.querySelector("#v59-vis-done")?.addEventListener("click", close);
    bd.querySelector("#v59-vis-showall")?.addEventListener("click", () => {
      saveHiddenCards(new Set());
      applyCardVisibility();
      openCardVisibilityModal(scope);
      renderSettingsCardVisCard();
    });
    bd.querySelectorAll("[data-vis-card]").forEach((cb) => {
      cb.addEventListener("change", () => {
        const cur = loadHiddenCards();
        const k = cb.getAttribute("data-vis-card");
        if (cb.checked) cur.delete(k);
        else cur.add(k);
        saveHiddenCards(cur);
        applyCardVisibility();
        renderSettingsCardVisCard();
      });
    });
  }

  function mountAuditAndStatsHeaders() {
    // 1. Add Customize Cards button to Stats header bar
    const statsColSel = document.getElementById("v33-grid-cols");
    if (statsColSel && !document.getElementById("v59-stats-vis-btn")) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.id = "v59-stats-vis-btn";
      btn.className = "btn xs";
      btn.innerHTML = `${ico("layers", 12)} ${esc(t("v59CustomizeCards", "Cards"))}`;
      btn.title = t("v59CardVisTitle", "Customize Stats & Audit Cards");
      btn.addEventListener("click", () => openCardVisibilityModal("stats"));
      statsColSel.insertAdjacentElement("afterend", btn);
    }

    // 2. Add matching top header bar to Audit view (above #audit-grid so grid reordering never hides it)
    const auditGrid = document.getElementById("audit-grid");
    const auditView = document.getElementById("audit-view");
    if (auditGrid && auditView && !document.getElementById("v59-audit-header")) {
      const curCols = localStorage.getItem(AUDIT_COLS_KEY) || "auto";
      const hdr = document.createElement("div");
      hdr.id = "v59-audit-header";
      hdr.className = "stats-chart-card";
      hdr.style.cssText = "padding:12px 18px;max-width:1180px;margin:0 auto 14px auto";
      hdr.innerHTML = `
        <div class="settings-card-head" style="border-bottom:none;padding-bottom:0;margin-bottom:0">
          <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap">
            <h2 style="margin:0;display:inline-flex;align-items:center;gap:7px">${ico("shield", 16)} ${esc(t("v59AuditHeaderTitle", "Security, Compliance & Infrastructure Audit"))}</h2>
          </div>
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
            <select id="v59-audit-cols" style="background:var(--bg,#0b1120);color:var(--text,#e2e8f0);border:1px solid var(--border,#334155);border-radius:6px;padding:3px 7px;font-size:11.5px">
              <option value="auto" ${curCols === "auto" ? "selected" : ""}>Columns: Auto</option>
              <option value="1" ${curCols === "1" ? "selected" : ""}>1 Column</option>
              <option value="2" ${curCols === "2" ? "selected" : ""}>2 Columns</option>
              <option value="3" ${curCols === "3" ? "selected" : ""}>3 Columns</option>
            </select>
            <button type="button" class="btn xs primary" id="v59-audit-vis-btn">${ico("layers", 12)} ${esc(t("v59CustomizeCards", "Cards"))}</button>
            <button type="button" class="btn xs" id="v59-audit-reset">${ico("refresh", 12)} ${esc(t("v59ResetLayout", "Reset"))}</button>
          </div>
        </div>
      `;
      auditView.insertBefore(hdr, auditGrid);
      hdr.querySelector("#v59-audit-cols")?.addEventListener("change", (ev) => applyAuditCols(ev.target.value));
      hdr.querySelector("#v59-audit-vis-btn")?.addEventListener("click", () => openCardVisibilityModal("audit"));
      hdr.querySelector("#v59-audit-reset")?.addEventListener("click", () => {
        applyAuditCols("auto");
        const sel = hdr.querySelector("#v59-audit-cols");
        if (sel) sel.value = "auto";
        const cur = loadHiddenCards();
        discoverGridCards("audit-grid").forEach((c) => cur.delete(c.key));
        saveHiddenCards(cur);
        applyCardVisibility();
        toast(t("v59LayoutReset", "Audit layout reset"), "ok");
      });
      applyAuditCols(curCols);
    }
  }

  function renderSettingsCardVisCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v59-card-vis");
    if (!card) {
      card = document.createElement("div");
      card.id = "settings-v59-card-vis";
      card.className = "settings-card";
      card.dataset.v26Cat = "customization";
      card.dataset.settingsCat = "customization";
      grid.appendChild(card);
    }
    const sCount = discoverGridCards("stats-grid").length;
    const aCount = discoverGridCards("audit-grid").length;
    const hiddenCount = loadHiddenCards().size;
    card.innerHTML = `
      <div class="settings-card-head">
        <h2 style="display:inline-flex;align-items:center;gap:6px">${ico("layers", 15)} ${esc(t("v59CardVisTitle", "Customize Stats & Audit Cards"))}</h2>
        <span class="badge">${esc(t("ui.cardVisCounts", "{stats} Stats · {audit} Audit · {hidden} hidden").replace("{stats}", sCount).replace("{audit}", aCount).replace("{hidden}", hiddenCount))}</span>
      </div>
      <p class="hint" style="margin:0">${esc(t("v59CardVisDesc", "Toggle which cards are shown in Stats and Audit. This list populates dynamically from all active modules."))}</p>
      <div style="display:flex;gap:8px;flex-wrap:wrap">
        <button type="button" class="btn primary xs" id="v59-set-open-vis">${ico("layers", 12)} ${esc(t("v59ManageCardsBtn", "Manage Visible Cards"))}</button>
        <button type="button" class="btn xs" id="v59-set-show-all">${esc(t("v59ShowAllCards", "Show All"))}</button>
      </div>
    `;
    card.querySelector("#v59-set-open-vis")?.addEventListener("click", () => openCardVisibilityModal("both"));
    card.querySelector("#v59-set-show-all")?.addEventListener("click", () => {
      saveHiddenCards(new Set());
      applyCardVisibility();
      renderSettingsCardVisCard();
      toast(t("v59AllCardsShown", "All Stats & Audit cards restored"), "ok");
    });
  }

  // ── 2. Phase 19.8 — DNSBL, Custom Domain Audit & MXToolbox API (Audit Tab) ─
  // No answer is neither listed nor clean.
  const dnsblOpen = (r) => !r.resolved_ip || (r.unchecked_zones || []).length > 0;
  const dnsblColor = (r) => (r.listed ? "#ef4444" : dnsblOpen(r) ? "#f59e0b" : "#22c55e");
  const dnsblText = (r) => {
    if (r.listed) return fill(t("dnsblListed", "Listed: {zones}"), { zones: (r.listed_zones || []).join(", ") });
    if (!r.resolved_ip) return t("dnsblNoAddress", "The name has no address");
    const parts = [];
    if (r.dnsbl_checked) parts.push(fill(t("dnsblClean", "Not listed ({n} blocklists)"), { n: r.dnsbl_checked }) + (r.mxtoolbox?.ok ? " + MXToolbox" : ""));
    if ((r.unchecked_zones || []).length) parts.push(fill(t("dnsblUnchecked", "No answer from: {zones}"), { zones: r.unchecked_zones.join(", ") }));
    return parts.join(" · ");
  };

  async function renderDnsblAuditCard() {
    const grid = document.getElementById("audit-grid");
    if (!grid) return;
    let card = document.getElementById("v59-dnsbl-audit-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v59-dnsbl-audit-card";
      card.className = "stats-chart-card";
      card.style.cssText = "min-width:0;max-width:100%;overflow:hidden;box-sizing:border-box";
      grid.appendChild(card);
    }
    try {
      const d = await fetchJson("/api/v59/dnsbl-audit");
      const cfg = d.config || {};
      const domStr = (cfg.domains || []).join(", ");
      const badgeCol = (d.total_listed || 0) > 0 ? "#ef4444" : "#22c55e";
      const rows = (d.results || []).map((r) => `
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;padding:5px 0;border-bottom:1px solid var(--border);font-size:12px">
          <span><b>${esc(r.target)}</b> ${r.resolved_ip && r.resolved_ip !== r.target ? `<span class="hint">(${esc(r.resolved_ip)})</span>` : ""} <span class="badge" style="font-size:10px">${esc(r.kind)}</span></span>
          <span style="color:${dnsblColor(r)};font-weight:700">${esc(dnsblText(r))}</span>
        </div>
      `).join("") || `<div class="hint" style="font-size:12px">${esc(t("v59DnsblEmpty", "Add domains or mailhosts below and click Run Audit to check Spamhaus, SpamCop, Barracuda, and MXToolbox."))}</div>`;

      card.innerHTML = `
        <div class="settings-card-head" style="margin-bottom:6px">
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
            <h3 style="margin:0;display:inline-flex;align-items:center;gap:6px">${ico("shield", 15)} ${esc(t("v59DnsblTitle", "BGP / ASN, DNSBL & Mailhost Blacklist Audit"))}</h3>
            <span class="badge" style="color:${badgeCol};border-color:${badgeCol}">${esc(fill(t("dnsblListedCount", "{n} listed"), { n: d.total_listed || 0 }))}</span>
            ${d.asn_changed ? `<span class="badge warn">${esc(t("dnsblAsnChanged", "The provider (ASN) changed"))}</span>` : ""}
          </div>
          <button type="button" class="btn xs primary" id="v59-dnsbl-run">${ico("search", 12)} ${esc(t("v59RunAuditBtn", "Run Audit"))}</button>
        </div>
        <div class="hint" style="font-size:11.5px;margin-bottom:8px">
          ${d.wan_ip ? `WAN IP: <b>${esc(d.wan_ip)}</b> · ASN: <b>${esc(d.wan_asn || "—")}</b> · ` : ""}
          MXToolbox API: <b>${esc(cfg.mxtoolbox_configured ? t("configured", "Configured") : t("optionalLabel", "optional"))}</b>
        </div>
        <div style="display:grid;grid-template-columns:1fr 1fr auto;gap:6px;margin-bottom:8px">
          <input id="v59-dnsbl-doms" type="text" value="${esc(domStr)}" placeholder="${esc(t("v59DnsblDomPh", "Domains / mailhosts (e.g. mail.example.com, example.org)"))}" />
          <input id="v59-dnsbl-mxt" type="password" value="${cfg.mxtoolbox_configured ? "__KEEP__" : ""}" placeholder="${esc(t("v59DnsblMxtPh", "MXToolbox API Key (optional)"))}" />
          <button type="button" class="btn xs" id="v59-dnsbl-save">${esc(t("saveBtn", "Save"))}</button>
        </div>
        <div>${rows}</div>
      `;
      card.querySelector("#v59-dnsbl-save")?.addEventListener("click", async () => {
        try {
          await fetchJson("/api/v59/dnsbl-audit/config", {
            method: "POST",
            headers: authHeaders(),
            body: JSON.stringify({
              domains: card.querySelector("#v59-dnsbl-doms")?.value || "",
              mxtoolbox_api_key: card.querySelector("#v59-dnsbl-mxt")?.value || "",
            }),
          });
          toast(t("saved", "Saved"), "ok");
          renderDnsblAuditCard();
        } catch (err) { toast(err.message || "Save failed", "err"); }
      });
      card.querySelector("#v59-dnsbl-run")?.addEventListener("click", async () => {
        const btn = card.querySelector("#v59-dnsbl-run");
        if (btn) btn.disabled = true;
        try {
          await fetchJson("/api/v59/dnsbl-audit/config", {
            method: "POST",
            headers: authHeaders(),
            body: JSON.stringify({
              domains: card.querySelector("#v59-dnsbl-doms")?.value || "",
              mxtoolbox_api_key: card.querySelector("#v59-dnsbl-mxt")?.value || "",
            }),
          });
          await fetchJson("/api/v59/dnsbl-audit/run", { method: "POST", headers: authHeaders(), body: "{}" });
          toast(t("v59DnsblDone", "DNSBL & Mailhost audit complete"), "ok");
          renderDnsblAuditCard();
        } catch (err) { toast(err.message || "Audit failed", "err"); }
        finally { if (btn) btn.disabled = false; }
      });
      applyCardVisibility();
    } catch (_) {}
  }

  // ── 2a. MXToolbox API & DNSBL Settings Card (Settings -> Security & API) ─
  async function renderMxToolboxSettingsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v59-mxtoolbox-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "settings-v59-mxtoolbox-card";
      card.className = "settings-card hidden";
      card.dataset.v26Cat = "security";
      card.dataset.settingsCat = "security";
      grid.appendChild(card);
      window._refreshSettingsHub?.();
    }
    try {
      const d = await fetchJson("/api/v59/dnsbl-audit");
      const cfg = d.config || {};
      const domStr = (cfg.domains || []).join(", ");
      card.innerHTML = `
        <div class="settings-card-head">
          <h3 style="margin:0;display:inline-flex;align-items:center;gap:6px">${ico("shield", 16)} ${esc(t("v59DnsblTitle", "DNSBL, Custom Domain & MXToolbox API"))}</h3>
          <span class="badge ${cfg.mxtoolbox_configured ? "ok" : ""}">MXToolbox: ${esc(cfg.mxtoolbox_configured ? t("configured", "Configured") : t("optionalLabel", "optional"))}</span>
        </div>
        <div class="hint" style="font-size:12px;margin-bottom:8px">${esc(t("v59DnsblEmpty", "Add domains or mailhosts below and click Run Audit to check Spamhaus, SpamCop, Barracuda, and MXToolbox."))}</div>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px">
          <label style="display:flex;flex-direction:column;gap:4px;font-size:12px">
            <span>${esc(t("v59DnsblMxtPh", "MXToolbox API Key (optional)"))}</span>
            <input id="v59-set-mxt-key" type="password" value="${cfg.mxtoolbox_configured ? "__KEEP__" : ""}" placeholder="${esc(t("v59DnsblMxtPh", "MXToolbox API Key (optional)"))}" />
          </label>
          <label style="display:flex;flex-direction:column;gap:4px;font-size:12px">
            <span>${esc(t("v59DnsblDomPh", "Domains / mailhosts (e.g. mail.example.com, example.org)"))}</span>
            <input id="v59-set-mxt-doms" type="text" value="${esc(domStr)}" placeholder="${esc(t("v59DnsblDomPh", "Domains / mailhosts (e.g. mail.example.com, example.org)"))}" />
          </label>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
          <button type="button" class="btn xs primary" id="v59-set-mxt-save">${esc(t("saveBtn", "Save"))}</button>
          <button type="button" class="btn xs" id="v59-set-mxt-run">${ico("search", 12)} ${esc(t("v59RunAuditBtn", "Run Audit"))}</button>
          <button type="button" class="btn xs" id="v59-set-mxt-audit">${esc(t("v46OpenAuditBtn", "Open in Audit ↗"))}</button>
        </div>
      `;
      card.querySelector("#v59-set-mxt-save")?.addEventListener("click", async () => {
        try {
          await fetchJson("/api/v59/dnsbl-audit/config", {
            method: "POST",
            headers: authHeaders(),
            body: JSON.stringify({
              domains: card.querySelector("#v59-set-mxt-doms")?.value || "",
              mxtoolbox_api_key: card.querySelector("#v59-set-mxt-key")?.value || "",
            }),
          });
          toast(t("saved", "Saved"), "ok");
          renderMxToolboxSettingsCard();
          renderDnsblAuditCard();
        } catch (err) { toast(err.message || "Save failed", "err"); }
      });
      card.querySelector("#v59-set-mxt-run")?.addEventListener("click", async () => {
        try {
          await fetchJson("/api/v59/dnsbl-audit/config", {
            method: "POST",
            headers: authHeaders(),
            body: JSON.stringify({
              domains: card.querySelector("#v59-set-mxt-doms")?.value || "",
              mxtoolbox_api_key: card.querySelector("#v59-set-mxt-key")?.value || "",
            }),
          });
          await fetchJson("/api/v59/dnsbl-audit/run", { method: "POST", headers: authHeaders(), body: "{}" });
          toast(t("v59DnsblDone", "DNSBL & Mailhost audit complete"), "ok");
          renderMxToolboxSettingsCard();
          renderDnsblAuditCard();
        } catch (err) { toast(err.message || "Audit failed", "err"); }
      });
      card.querySelector("#v59-set-mxt-audit")?.addEventListener("click", () => {
        document.getElementById("tab-audit")?.click();
        setTimeout(() => document.getElementById("v59-dnsbl-audit-card")?.scrollIntoView({ behavior: "smooth", block: "center" }), 220);
      });
    } catch (_) {}
  }

  // ── 2b. Phase 19.9–19.12 — Network Intelligence Audit Card (Audit Tab) ────
  async function renderNetIntelAuditCard() {
    const grid = document.getElementById("audit-grid");
    if (!grid) return;
    let card = document.getElementById("v59-net-intel-audit-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v59-net-intel-audit-card";
      card.className = "stats-chart-card";
      card.style.cssText = "min-width:0;max-width:100%;overflow:hidden;box-sizing:border-box";
      grid.appendChild(card);
    }
    try {
      const [dhcp, traps, nf, vlan] = await Promise.all([
        fetchJson("/api/v59/dhcp-arp").catch(() => ({ pools: [], alerts: [] })),
        fetchJson("/api/v59/traps").catch(() => ({ running: false, traps: [] })),
        fetchJson("/api/v59/netflow/top-talkers?limit=8").catch(() => ({ running: false, talkers: [] })),
        fetchJson("/api/v59/vlan-audit?stale_days=30").catch(() => ({ unused_ports: [], vlan_mismatches: [] })),
      ]);
      const alertCnt = (dhcp.alert_count || 0) + (vlan.mismatch_count || 0);
      const badgeCol = alertCnt > 0 ? "#f59e0b" : "#22c55e";
      card.innerHTML = `
        <div class="settings-card-head" style="margin-bottom:6px">
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
            <h3 style="margin:0;display:inline-flex;align-items:center;gap:6px">${ico("activity", 15)} ${esc(t("v59NetIntelTitle", "Network Intelligence: DHCP/ARP, SNMP Traps, NetFlow & VLAN Audit"))}</h3>
            <span class="badge" style="color:${badgeCol};border-color:${badgeCol}">${alertCnt} ${esc(t("v59NiAlerts", "alerts"))} · ${vlan.unused_count || 0} ${esc(t("v59NiUnusedPorts", "unused ports"))}</span>
          </div>
          <div style="display:flex;gap:5px;flex-wrap:wrap">
            <button type="button" class="btn xs" id="v59-trap-toggle">${traps.running ? esc(t("v59StopTraps", "Stop Traps")) : esc(t("v59StartTraps", "Start Traps :1162"))}</button>
            <button type="button" class="btn xs" id="v59-nf-toggle">${nf.running ? esc(t("v59StopNetflow", "Stop NetFlow")) : esc(t("v59StartNetflow", "Start NetFlow :2055"))}</button>
            <button type="button" class="btn xs primary" id="v59-ni-refresh">${ico("refresh", 12)} ${esc(t("v61Refresh", "Refresh"))}</button>
          </div>
        </div>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:8px;font-size:11.5px">
          <div style="padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)">
            <b>${esc(t("v59NiDhcpTitle", "DHCP Pools & ARP Guard"))}</b>
            <div class="hint" style="margin-top:4px">${(dhcp.pools || []).slice(0, 4).map((p) => `${esc(p.cidr)}: ${p.used}/${p.pool_size} (${p.utilization_pct}%)`).join("<br>") || esc(t("v59NiNoSubnets", "No subnets detected"))}</div>
            ${(dhcp.alerts || []).slice(0, 3).map((a) => `<div style="color:#f87171;margin-top:3px">⚠ ${esc(errText(a, a.detail, "detail"))}${a.type === "arp_spoof_gateway"
              ? ` <button type="button" class="btn xs" data-gw-ip="${esc(a.detail_params.ip)}" data-gw-mac="${esc(a.detail_params.new)}">${esc(t("netGwAccept", "Accept the new address"))}</button>` : ""}</div>`).join("")}
          </div>
          <div style="padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)">
            <b>${esc(t("v59NiTrapsTitle", "SNMP Traps → Flows"))}</b>
            <div class="hint" style="margin-top:4px">${esc(t("v59NiListener", "Listener"))}: <b>${esc(traps.running ? t("v59NiRunningOn", "Running (:{port})").replace("{port}", traps.port) : t("v59NiStopped", "Stopped"))}</b> · ${esc(t("v59NiTrapCount", "{n} traps").replace("{n}", traps.count || 0))}</div>
            ${(traps.traps || []).slice(0, 3).map((tr) => `<div style="margin-top:3px"><code>${esc(tr.source_ip)}</code> ${esc(tr.summary)}</div>`).join("")}
          </div>
          <div style="padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)">
            <b>${esc(t("v59NiNfTitle", "NetFlow v5 Top Talkers"))}</b>
            <div class="hint" style="margin-top:4px">${esc(t("v59NiCollector", "Collector"))}: <b>${esc(nf.running ? t("v59NiRunningOn", "Running (:{port})").replace("{port}", nf.port) : t("v59NiStopped", "Stopped"))}</b> · ${esc(t("v59NiFlowCount", "{n} flows").replace("{n}", nf.total_flows || 0))}</div>
            ${(nf.talkers || []).slice(0, 3).map((tk) => `<div style="margin-top:3px"><code>${esc(tk.src_ip)} → ${esc(tk.dst_ip)}:${tk.dst_port}</code> (${(tk.bytes / 1048576).toFixed(2)} MB)</div>`).join("")}
          </div>
          <div style="padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)">
            <b>${esc(t("v59NiVlanTitle", "VLAN & Unused Ports >30d"))}</b>
            <div class="hint" style="margin-top:4px">${esc(t("v59NiUnusedLbl", "Unused ports"))}: <b>${vlan.unused_count || 0}</b> · ${esc(t("v59NiMismatchLbl", "VLAN mismatches"))}: <b>${vlan.mismatch_count || 0}</b></div>
            ${vlan.down_count ? `<div class="hint" style="margin-top:3px">${esc(fill(t("netPortsDownNow", "{n} more ports are down, but for less than {days} days since Z9 first saw it."), { n: vlan.down_count, days: vlan.stale_days }))}</div>` : ""}
            ${(vlan.vlan_mismatches || []).slice(0, 2).map((m) => `<div style="color:#f59e0b;margin-top:3px">⚠ ${esc(m.source)} (VLAN ${esc(m.source_vlan)}) ↔ ${esc(m.target)} (VLAN ${esc(m.target_vlan)})</div>`).join("")}
          </div>
        </div>
      `;
      card.querySelector("#v59-ni-refresh")?.addEventListener("click", renderNetIntelAuditCard);
      card.querySelectorAll("[data-gw-ip]").forEach((b) => b.addEventListener("click", async () => {
        try {
          await fetchJson("/api/v59/dhcp-arp/config", { method: "POST", headers: authHeaders(), body: JSON.stringify({ accept_gateway_macs: { [b.dataset.gwIp]: b.dataset.gwMac } }) });
          renderNetIntelAuditCard();
        } catch (e) { toast(e.message, "err"); }
      }));
      card.querySelector("#v59-trap-toggle")?.addEventListener("click", async () => {
        try {
          await fetchJson("/api/v59/traps/control", { method: "POST", headers: authHeaders(), body: JSON.stringify({ action: traps.running ? "stop" : "start", port: 1162 }) });
          renderNetIntelAuditCard();
        } catch (e) { toast(e.message, "err"); }
      });
      card.querySelector("#v59-nf-toggle")?.addEventListener("click", async () => {
        try {
          await fetchJson("/api/v59/netflow/control", { method: "POST", headers: authHeaders(), body: JSON.stringify({ action: nf.running ? "stop" : "start", port: 2055 }) });
          renderNetIntelAuditCard();
        } catch (e) { toast(e.message, "err"); }
      });
      applyCardVisibility();
    } catch (_) {}
  }

  // ── 3. Phase 19.2–19.7 Deep Endpoint Control & Fleet App Store Modal ──────
  async function openDeepControlModal(initialTab = "probe", preselectAgentId = "") {
    let activeTab = initialTab;
    let agents = [];
    let groups = [];
    try {
      const [ar, gr] = await Promise.all([
        fetchJson("/api/v56/rmm-agent/list", { headers: authHeaders() }).catch(() => ({})),
        fetchJson("/api/v56/rmm-agent/groups", { headers: authHeaders() }).catch(() => ({})),
      ]);
      agents = ar.agents || [];
      groups = gr.groups || [];
    } catch (_) {}

    let bd = document.getElementById("v59-rmm-deep-modal");
    if (!bd) {
      bd = document.createElement("div");
      bd.id = "v59-rmm-deep-modal";
      bd.style.cssText = "position:fixed;inset:0;z-index:10010;background:rgba(2,6,23,.74);display:flex;align-items:center;justify-content:center;padding:16px";
      document.body.appendChild(bd);
    }

    let agentFilterQ = "";
    const filteredAgents = () => {
      const q = agentFilterQ.trim().toLowerCase();
      if (!q) return agents;
      return agents.filter((a) => `${a.hostname || ""} ${a.agent_id || ""} ${a.os || ""} ${a.device_role || ""} ${a.ip || ""}`.toLowerCase().includes(q));
    };
    const buildAgentOpts = () => filteredAgents().map((a) => `<option value="${esc(a.agent_id || a.id)}">${esc(a.hostname || a.agent_id)} (${esc(a.os || "OS")} · ${esc(a.device_role || "workstation")})</option>`).join("");
    const buildGroupTargetOpts = () => {
      const q = agentFilterQ.trim().toLowerCase();
      const fa = filteredAgents();
      const opts = buildAgentOpts();
      const builtinGrps = [
        ["os:windows", t("v74DcGrpAllWindows", "Group: All Windows")],
        ["os:linux", t("v74DcGrpAllLinux", "Group: All Linux")],
        ["role:server", t("v74DcGrpAllServers", "Group: All Servers")],
        ["role:workstation", t("v74DcGrpAllWorkstations", "Group: All Workstations")],
      ].filter(([, lbl]) => !q || lbl.toLowerCase().includes(q));
      const customGrps = groups.filter((g) => !q || String(g.name || g.group_id || "").toLowerCase().includes(q));
      return [
        (!q ? `<option value="__all__">${esc(t("v74DcAllEnrolled", "All Enrolled Endpoints ({n})").replace("{n}", agents.length))}</option>` : ""),
        (builtinGrps.length || customGrps.length) ? `<optgroup label="${esc(t("v74DcGroupsOsFilters", "Groups & OS Filters"))}">${
          builtinGrps.map(([v, l]) => `<option value="${v}">${esc(l)}</option>`).join("") +
          customGrps.map((g) => `<option value="grp:${esc(g.group_id || g.id)}">${esc(t("v74DcGroupPrefix", "Group:"))} ${esc(g.name || g.group_id)}</option>`).join("")
        }</optgroup>` : "",
        fa.length ? `<optgroup label="${esc(t("v74DcSpecificEndpoint", "Specific Endpoint ({n})").replace("{n}", fa.length))}">${opts}</optgroup>` : "",
      ].filter(Boolean).join("") || `<option value="">${esc(t("v74DcNoMatchEndpoints", "No matching endpoints or groups"))}</option>`;
    };

    const renderBody = async () => {
      const agentOpts = buildAgentOpts();
      const groupTargetOpts = buildGroupTargetOpts();
      const box = bd.querySelector("#v59-dc-body");
      if (!box) return;
      bd.querySelectorAll("[data-v59-tab]").forEach((b) => b.classList.toggle("primary", b.dataset.v59Tab === activeTab));

      if (activeTab === "probe") {
        const [guide, disc] = await Promise.all([
          fetchJson("/api/v59/probe-guide").catch(() => ({})),
          fetchJson("/api/v59/probe-discoveries").catch(() => ({ hosts: [] })),
        ]);
        box.innerHTML = `
          <div class="settings-card" style="margin:0 0 10px;gap:8px">
            <h4 style="margin:0">${ico("radio", 14)} ${esc(t("v59ProbeToggleTitle", "Server RMM Agent Built-In Network Probe Mode"))}</h4>
            <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
              <select id="v59-pr-agent" style="min-width:220px">${agentOpts || `<option value="">${esc(t("v74DcNoEnrolledAgents", "No enrolled agents"))}</option>`}</select>
              <input id="v59-pr-cidr" type="text" placeholder="${esc(t("v74DcCidrPh", "Optional subnet CIDR (e.g. 192.168.10.0/24)"))}" style="width:230px" />
              <button type="button" class="btn xs primary" id="v59-pr-on">${esc(t("v74DcEnableProbe", "Enable Probe Mode"))}</button>
              <button type="button" class="btn xs" id="v59-pr-off">${esc(t("v74DcDisable", "Disable"))}</button>
            </div>
            <div class="hint" style="font-size:11.5px">${esc(t("v74DcDiscoveredHosts", "Discovered hosts relayed by Server Agents:"))} <b>${(disc.hosts || []).length}</b></div>
          </div>
          <div class="settings-card" style="margin:0;gap:6px;font-size:12px">
            <h4 style="margin:0">${ico("fileText", 14)} ${esc(guide.title || t("v74DcProbeGuideTitle", "Probe vs. Server Agent Guide"))}</h4>
            <p class="hint" style="margin:0">${esc(guide.summary || "")}</p>
            <div><b>${esc(t("v74DcUseServerProbeWhen", "Use Server RMM Agent Probe Mode when:"))}</b><ul style="margin:4px 0 8px;padding-left:18px;list-style-position:outside">${(guide.when_use_server_agent || []).map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>
            <div><b>${esc(t("v74DcUseStandaloneProbeWhen", "Use Standalone Remote Probe when:"))}</b><ul style="margin:4px 0;padding-left:18px;list-style-position:outside">${(guide.when_use_standalone_probe || []).map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>
          </div>
        `;
        const doToggle = async (en) => {
          try {
            await fetchJson("/api/v59/agent-probe/toggle", {
              method: "POST", headers: authHeaders(),
              body: JSON.stringify({ agent_id: box.querySelector("#v59-pr-agent")?.value, enabled: en, subnet_cidr: box.querySelector("#v59-pr-cidr")?.value || "" }),
            });
            toast(en ? t("v74DcToastProbeOn", "Server Agent Probe Mode enabled") : t("v74DcToastProbeOff", "Probe Mode disabled"), "ok");
            renderBody();
          } catch (e) { toast(e.message, "err"); }
        };
        box.querySelector("#v59-pr-on")?.addEventListener("click", () => doToggle(true));
        box.querySelector("#v59-pr-off")?.addEventListener("click", () => doToggle(false));
      } else if (activeTab === "files") {
        box.innerHTML = `
          <div class="settings-card" style="margin:0;gap:10px">
            <h4 style="margin:0">${ico("folder", 14)} ${esc(t("v59FilesTitle", "Remote File Browser & Transfer"))}</h4>
            <div style="display:flex;gap:8px;flex-wrap:wrap">
              <select id="v59-fl-agent" style="min-width:220px">${agentOpts || `<option value="">${esc(t("v74DcNoAgents", "No agents"))}</option>`}</select>
              <input id="v59-fl-path" type="text" value="/var/log" placeholder="${esc(t("v74DcRemotePathPh", "Remote path (e.g. C:\\Logs or /var/log)"))}" style="flex:1;min-width:200px" />
              <button type="button" class="btn xs primary" id="v59-fl-ls">${esc(t("v74DcListDir", "List Directory"))}</button>
              <button type="button" class="btn xs" id="v59-fl-dl">${esc(t("v74DcDownloadFile", "Download File"))}</button>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
              <input id="v59-fl-up-file" type="file" style="font-size:12px" />
              <button type="button" class="btn xs" id="v59-fl-up">${esc(t("v74DcUploadRemote", "Upload to Remote Path"))}</button>
            </div>
            <div id="v59-fl-out" class="hint" style="font-size:12px">${esc(t("v74DcFilesHint", "Queued file commands appear in the endpoint's Command Execution History with full audit logging."))}</div>
          </div>
        `;
        const runFileOp = async (url, body) => {
          try {
            const r = await postConfirmed(url, body, t("v59FilesTitle", "Remote File Browser & Transfer"));
            if (!r) return;
            box.querySelector("#v59-fl-out").textContent = `✓ ${t("v74DcQueuedOp", "Queued ({op}) — cmd {id}").replace("{op}", r.op || "ok").replace("{id}", r.command_id || t("v74DcDispatched", "dispatched"))}`;
            toast(t("v74DcToastFileQueued", "File operation queued"), "ok");
          } catch (e) { toast(e.message, "err"); }
        };
        box.querySelector("#v59-fl-ls")?.addEventListener("click", () => runFileOp("/api/v59/files/list", { agent_id: box.querySelector("#v59-fl-agent")?.value, path: box.querySelector("#v59-fl-path")?.value }));
        box.querySelector("#v59-fl-dl")?.addEventListener("click", () => runFileOp("/api/v59/files/download", { agent_id: box.querySelector("#v59-fl-agent")?.value, path: box.querySelector("#v59-fl-path")?.value }));
        box.querySelector("#v59-fl-up")?.addEventListener("click", async () => {
          const inp = box.querySelector("#v59-fl-up-file");
          const f = inp?.files?.[0];
          if (!f) { toast(t("v74DcToastSelectFile", "Select a file first"), "warn"); return; }
          const buf = await f.arrayBuffer();
          let bin = "";
          new Uint8Array(buf).forEach((b) => { bin += String.fromCharCode(b); });
          runFileOp("/api/v59/files/upload", { agent_id: box.querySelector("#v59-fl-agent")?.value, dest_path: box.querySelector("#v59-fl-path")?.value, content_b64: btoa(bin) });
        });
      } else if (activeTab === "config") {
        const snaps = await fetchJson("/api/v59/config-snapshots").catch(() => ({ snapshots: [] }));
        box.innerHTML = `
          <div class="settings-card" style="margin:0 0 10px;gap:8px">
            <h4 style="margin:0">${ico("wrench", 14)} ${esc(t("v59CfgTitle", "Remote Registry / Sysctl / /etc/ Config Editor"))}</h4>
            <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:8px">
              <select id="v59-cf-agent">${agentOpts || `<option value="">${esc(t("v74DcNoAgents", "No agents"))}</option>`}</select>
              <select id="v59-cf-kind">
                <option value="registry">${esc(t("v74DcKindRegistry", "Windows Registry (HKLM:\\...)"))}</option>
                <option value="sysctl">Linux/macOS sysctl</option>
                <option value="etc_file">${esc(t("v74DcKindEtcFile", "Linux/macOS /etc/ File"))}</option>
              </select>
              <input id="v59-cf-key" type="text" placeholder="${esc(t("v74DcKeyPathPh", "Key or /etc/ path"))}" />
              <input id="v59-cf-valname" type="text" placeholder="${esc(t("v74DcValNamePh", "Registry Value Name (optional)"))}" />
            </div>
            <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px">
              <textarea id="v59-cf-old" rows="2" placeholder="${esc(t("v74DcOldValPh", "Previous value (for diff & rollback)"))}"></textarea>
              <textarea id="v59-cf-new" rows="2" placeholder="${esc(t("v74DcNewValPh", "New value to apply"))}"></textarea>
            </div>
            <div style="display:flex;gap:8px">
              <button type="button" class="btn xs" id="v59-cf-read">${esc(t("v74DcReadCurrent", "Read Current"))}</button>
              <button type="button" class="btn xs primary" id="v59-cf-write">${esc(t("v74DcApplySnapshot", "Apply + Save Snapshot"))}</button>
            </div>
          </div>
          <div class="settings-card" style="margin:0;gap:6px">
            <h4 style="margin:0">${esc(t("v74DcSnapshotsTitle", "Recent Before/After Snapshots & 1-Click Rollback"))}</h4>
            ${(snaps.snapshots || []).slice(0, 8).map((s) => `
              <div style="padding:6px 8px;border:1px solid var(--border);border-radius:8px;font-size:11.5px;display:flex;justify-content:space-between;align-items:center;gap:8px">
                <div><b>${esc(s.target_kind)}</b> <code>${esc(s.key_or_path)}</code> ${s.value_name ? `[${esc(s.value_name)}]` : ""} · <span class="hint">${esc(s.created_at)}</span></div>
                <button type="button" class="btn xs" data-v59-rb="${esc(s.id)}">${esc(t("v74DcRollback", "Rollback"))}</button>
              </div>
            `).join("") || `<div class="hint">${esc(t("v74DcNoSnapshots", "No config change snapshots yet."))}</div>`}
          </div>
        `;
        box.querySelector("#v59-cf-read")?.addEventListener("click", async () => {
          try {
            const r = await postConfirmed("/api/v59/config/read", { agent_id: box.querySelector("#v59-cf-agent")?.value, target_kind: box.querySelector("#v59-cf-kind")?.value, key_or_path: box.querySelector("#v59-cf-key")?.value, value_name: box.querySelector("#v59-cf-valname")?.value }, t("v59CfgTitle", "Remote Registry / Sysctl / /etc/ Config Editor"));
            if (!r) return;
            toast(t("v74DcToastCfgRead", "Config read queued"), "ok");
          } catch (e) { toast(e.message, "err"); }
        });
        box.querySelector("#v59-cf-write")?.addEventListener("click", async () => {
          try {
            const r = await postConfirmed("/api/v59/config/write", { agent_id: box.querySelector("#v59-cf-agent")?.value, target_kind: box.querySelector("#v59-cf-kind")?.value, key_or_path: box.querySelector("#v59-cf-key")?.value, value_name: box.querySelector("#v59-cf-valname")?.value, old_value: box.querySelector("#v59-cf-old")?.value, new_value: box.querySelector("#v59-cf-new")?.value }, t("v59CfgTitle", "Remote Registry / Sysctl / /etc/ Config Editor"));
            if (!r) return;
            toast(t("v74DcToastCfgWrite", "Config write queued + snapshot saved"), "ok");
            renderBody();
          } catch (e) { toast(e.message, "err"); }
        });
        box.querySelectorAll("[data-v59-rb]").forEach((b) => b.addEventListener("click", async () => {
          try {
            const r = await postConfirmed("/api/v59/config/rollback", { snapshot_id: b.dataset.v59Rb }, t("v74DcRollback", "Rollback"));
            if (!r) return;
            toast(t("v74DcToastRollback", "Rollback queued"), "ok");
            renderBody();
          } catch (e) { toast(e.message, "err"); }
        }));
      } else if (activeTab === "apps") {
        const cat = await fetchJson("/api/v59/software-catalog").catch(() => ({ catalog: [] }));
        const parseTarget = (val) => {
          if (!val || val === "__all__") return {};
          if (val.startsWith("os:")) return { os_filter: val.slice(3) };
          if (val.startsWith("role:")) return { role_filter: val.slice(5) };
          if (val.startsWith("grp:")) return { group_id: val.slice(4) };
          return { agent_ids: [val] };
        };
        box.innerHTML = `
          <div class="settings-card" style="margin:0;gap:10px">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
              <h4 style="margin:0">${ico("box", 14)} ${esc(t("v59AppsTitle", "Zero-Touch Software Deployment Catalog"))}</h4>
              <select id="v59-app-agent" style="min-width:240px">${groupTargetOpts}</select>
            </div>
            <div style="padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--panel2);display:flex;flex-wrap:wrap;gap:6px;align-items:center">
              <select id="v59-cust-mgr" style="width:120px">
                <option value="winget">winget</option>
                <option value="choco">choco</option>
                <option value="apt">apt</option>
                <option value="dnf">dnf</option>
                <option value="pacman">pacman</option>
                <option value="zypper">zypper</option>
                <option value="apk">apk</option>
                <option value="flatpak">flatpak</option>
                <option value="snap">snap</option>
                <option value="brew">brew</option>
              </select>
              <input id="v59-cust-pkg" type="text" placeholder="${esc(t("v74DcPkgIdPh", "Package ID (e.g. sysinternals, VideoLAN.VLC, htop)"))}" style="flex:1.4;min-width:190px" />
              <input id="v59-cust-name" type="text" placeholder="${esc(t("v74DcDisplayNamePh", "Display Name (optional)"))}" style="flex:1;min-width:140px" />
              <button type="button" class="btn xs primary" id="v59-cust-install">${esc(t("v74DcInstallNow", "Install Now"))}</button>
              <button type="button" class="btn xs" id="v59-cust-add">${esc(t("v74DcAddToCatalog", "+ Add to Catalog"))}</button>
            </div>
            <div id="v78-appstore-status" style="display:none;padding:7px 10px;border-radius:8px;font-size:12px;font-weight:600"></div>
            <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:8px">
              ${(cat.catalog || []).map((a) => `
                <div style="padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--panel2);display:flex;flex-direction:column;gap:6px">
                  <div style="font-weight:700;font-size:12.5px">${esc(a.name)} <span class="badge" style="font-size:10px">${esc(a.category)}</span></div>
                  <div class="hint" style="font-size:10.5px">${["winget", "choco", "apt", "dnf", "pacman", "zypper", "apk", "flatpak", "snap", "brew"].map((k) => a[k] && `${k}:${a[k]}`).filter(Boolean).join(" · ")}</div>
                  <div style="display:flex;gap:6px;margin-top:auto">
                    <button type="button" class="btn xs primary" data-app-act="install" data-app-id="${esc(a.id)}">${esc(t("v74DcInstall", "Install"))}</button>
                    <button type="button" class="btn xs" data-app-act="uninstall" data-app-id="${esc(a.id)}">${esc(t("v74DcUninstall", "Uninstall"))}</button>
                  </div>
                </div>
              `).join("")}
            </div>
          </div>
        `;
        if (preselectAgentId) {
          const selEl = box.querySelector("#v59-app-agent");
          if (selEl) selEl.value = preselectAgentId;
        }
        const showAppStatus = (msg, ok = true) => {
          const el = box.querySelector("#v78-appstore-status");
          if (el) {
            el.style.display = "block";
            el.style.background = ok ? "rgba(34,197,94,0.12)" : "rgba(239,68,68,0.12)";
            el.style.border = ok ? "1px solid rgba(34,197,94,0.45)" : "1px solid rgba(239,68,68,0.45)";
            el.style.color = ok ? "#4ade80" : "#f87171";
            el.textContent = (ok ? "✓ " : "✕ ") + msg;
          }
          toast(msg, ok ? "ok" : "err");
        };
        box.querySelector("#v59-cust-install")?.addEventListener("click", async (ev) => {
          const btn = ev.currentTarget;
          const mgr = box.querySelector("#v59-cust-mgr")?.value || "winget";
          const pkg = (box.querySelector("#v59-cust-pkg")?.value || "").trim();
          if (!pkg) { showAppStatus(t("v74DcToastEnterPkg", "Enter a package ID first"), false); return; }
          const tgt = parseTarget(box.querySelector("#v59-app-agent")?.value);
          const origTxt = btn.textContent;
          btn.disabled = true; btn.textContent = "⏳ …";
          try {
            const r = await postConfirmed("/api/v59/software/deploy", Object.assign({ action: "install", custom_pkg: pkg, pkg_manager: mgr }, tgt), t("v59AppsTitle", "Zero-Touch Software Deployment Catalog"));
            if (!r) { btn.textContent = origTxt; btn.disabled = false; return; }
            const n = (r.deployment?.results || []).filter((x) => x.status === "queued").length;
            showAppStatus(t("v74DcToastQueuedPkgInstall", "Queued {mgr} install {pkg} on {n} endpoint(s)").replace("{mgr}", mgr).replace("{pkg}", pkg).replace("{n}", n), true);
            btn.textContent = `✓ (${n})`;
            setTimeout(() => { btn.textContent = origTxt; btn.disabled = false; }, 2500);
          } catch (e) {
            showAppStatus(e.message, false);
            btn.textContent = origTxt; btn.disabled = false;
          }
        });
        box.querySelector("#v59-cust-add")?.addEventListener("click", async () => {
          const mgr = box.querySelector("#v59-cust-mgr")?.value || "winget";
          const pkg = (box.querySelector("#v59-cust-pkg")?.value || "").trim();
          const name = (box.querySelector("#v59-cust-name")?.value || "").trim() || pkg;
          if (!pkg) { toast(t("v74DcToastEnterPkg", "Enter a package ID first"), "err"); return; }
          const payload = { name, category: "Custom", [mgr]: pkg };
          try {
            await fetchJson("/api/v59/software/save", { method: "POST", headers: authHeaders(), body: JSON.stringify(payload) });
            toast(t("v74DcToastAddedCatalog", "Added {name} ({mgr}:{pkg}) to catalog").replace("{name}", name).replace("{mgr}", mgr).replace("{pkg}", pkg), "ok");
            renderBody();
          } catch (e) { toast(e.message, "err"); }
        });
        box.querySelectorAll("[data-app-act]").forEach((b) => b.addEventListener("click", async () => {
          const tgt = parseTarget(box.querySelector("#v59-app-agent")?.value);
          const origTxt = b.textContent;
          b.disabled = true; b.textContent = "⏳ …";
          try {
            const r = await postConfirmed("/api/v59/software/deploy", Object.assign({ app_id: b.dataset.appId, action: b.dataset.appAct }, tgt), t("v59AppsTitle", "Zero-Touch Software Deployment Catalog"));
            if (!r) { b.textContent = origTxt; b.disabled = false; return; }
            const n = (r.deployment?.results || []).filter((x) => x.status === "queued").length;
            showAppStatus(t("v74DcToastQueuedAct", "Queued {act} on {n} endpoint(s)").replace("{act}", origTxt).replace("{n}", n), true);
            b.textContent = `✓ (${n})`;
            setTimeout(() => { b.textContent = origTxt; b.disabled = false; }, 2500);
          } catch (e) {
            showAppStatus(e.message, false);
            b.textContent = origTxt; b.disabled = false;
          }
        }));
      } else if (activeTab === "usb") {
        box.innerHTML = `
          <div class="settings-card" style="margin:0;gap:10px">
            <h4 style="margin:0">${ico("shield", 14)} ${esc(t("v59UsbTitle", "USB & Removable Media Guard + Server Role Control"))}</h4>
            <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
              <select id="v59-usb-agent" style="min-width:220px">${agentOpts || `<option value="">${esc(t("v74DcNoAgents", "No agents"))}</option>`}</select>
              <select id="v59-usb-role">
                <option value="server">${esc(t("v74DcRoleSetServer", "Set Role: Server (Manual Lock)"))}</option>
                <option value="workstation">${esc(t("v74DcRoleSetWorkstation", "Set Role: Workstation (Manual Lock)"))}</option>
                <option value="auto">${esc(t("v74DcRoleAuto", "Role: Auto-Detect"))}</option>
              </select>
              <button type="button" class="btn xs" id="v59-usb-setrole">${esc(t("v74DcApplyRole", "Apply Role"))}</button>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap">
              <button type="button" class="btn xs primary" data-usb-act="disable_removable">${esc(t("v74DcUsbDisableRemovable", "Disable USB Removable Storage"))}</button>
              <button type="button" class="btn xs" data-usb-act="grant_temp_30m">${esc(t("v74DcUsbGrantTemp", "Grant Temp USB Access (30 min)"))}</button>
              <button type="button" class="btn xs" data-usb-act="enable_removable">${esc(t("v74DcUsbReEnable", "Re-Enable USB Storage"))}</button>
            </div>
            <div style="padding:10px;border:1px solid rgba(239,68,68,.5);border-radius:8px;background:rgba(239,68,68,.07);display:flex;flex-direction:column;gap:6px">
              <strong style="font-size:12px;color:#f87171">${esc(t("v74DcUsbFullTitle", "Server-Only Full USB Port Disable (Includes HID)"))}</strong>
              <label style="display:flex;align-items:center;gap:6px;font-size:11.5px;cursor:pointer">
                <input type="checkbox" id="v59-usb-hid-chk" />
                <span>${esc(t("v74DcUsbHidConfirm", "I confirm this endpoint is a Server and disabling all USB ports will lock out local USB keyboards/mice."))}</span>
              </label>
              <div><button type="button" class="btn xs" id="v59-usb-full-off" style="color:#f87171;border-color:#ef4444">${esc(t("v74DcUsbDisableAll", "Disable ALL USB Ports (Server Only)"))}</button></div>
            </div>
          </div>
        `;
        box.querySelector("#v59-usb-setrole")?.addEventListener("click", async () => {
          try {
            const r = await fetchJson("/api/v59/agent/role", { method: "POST", headers: authHeaders(), body: JSON.stringify({ agent_id: box.querySelector("#v59-usb-agent")?.value, role: box.querySelector("#v59-usb-role")?.value, locked: true }) });
            toast(t("v74DcToastRoleUpdated", "Role updated: {role} (locked={locked})").replace("{role}", r.device_role).replace("{locked}", r.role_locked), "ok");
          } catch (e) { toast(e.message, "err"); }
        });
        box.querySelectorAll("[data-usb-act]").forEach((b) => b.addEventListener("click", async () => {
          try {
            const r = await postConfirmed("/api/v59/usb/policy", { agent_id: box.querySelector("#v59-usb-agent")?.value, action: b.dataset.usbAct }, b.textContent.trim());
            if (!r) return;
            toast(t("v74DcToastUsbQueued", "USB policy queued: {act}").replace("{act}", b.textContent.trim()), "ok");
          } catch (e) { toast(e.message, "err"); }
        }));
        box.querySelector("#v59-usb-full-off")?.addEventListener("click", async () => {
          const ok = Boolean(box.querySelector("#v59-usb-hid-chk")?.checked);
          try {
            const r = await postConfirmed("/api/v59/usb/policy", { agent_id: box.querySelector("#v59-usb-agent")?.value, action: "disable_all_usb_server", confirm_hid_lockout: ok }, t("v74DcUsbDisableAll", "Disable ALL USB Ports (Server Only)"));
            if (!r) return;
            toast(t("v74DcToastUsbFullQueued", "Server-only full USB disable queued"), "ok");
          } catch (e) { toast(e.message, "err"); }
        });
      } else if (activeTab === "macos") {
        const post = await fetchJson("/api/v59/macos/posture").catch(() => ({ items: [] }));
        box.innerHTML = `
          <div class="settings-card" style="margin:0;gap:10px">
            <h4 style="margin:0">${ico("key", 14)} ${esc(t("v59MacTitle", "macOS FileVault Escrow & SIP / Gatekeeper / MDM Posture"))}</h4>
            ${(post.items || []).map((m) => `
              <div style="padding:8px 10px;border:1px solid var(--border);border-radius:8px;display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;font-size:12px">
                <div>
                  <b>${esc(m.agent_id)}</b> ·
                  <span class="badge ${m.filevault_enabled ? "ok" : "err"}">FileVault: ${esc(m.filevault_enabled ? t("v74DcOn", "ON") : t("v74DcOff", "OFF"))}</span>
                  <span class="badge ${m.sip_enabled ? "ok" : "warn"}">SIP: ${esc(m.sip_enabled ? t("v74DcOn", "ON") : t("v74DcOff", "OFF"))}</span>
                  <span class="badge ${m.gatekeeper_enabled ? "ok" : "warn"}">Gatekeeper: ${esc(m.gatekeeper_enabled ? t("v74DcOn", "ON") : t("v74DcOff", "OFF"))}</span>
                  <span class="badge ${m.firewall_enabled ? "ok" : "warn"}">${esc(t("v74DcFirewall", "Firewall:"))} ${esc(m.firewall_enabled ? t("v74DcOn", "ON") : t("v74DcOff", "OFF"))}</span>
                  ${m.mdm_enrolled ? `<span class="badge ok">MDM: ${esc(m.mdm_vendor || t("v74DcMdmEnrolled", "Enrolled"))}</span>` : `<span class="badge">MDM: ${esc(t("v74DcMdmNone", "None"))}</span>`}
                </div>
                ${m.has_escrow_key ? `<button type="button" class="btn xs" data-fv-rev="${esc(m.agent_id)}">${esc(t("v74DcRevealPrk", "Reveal PRK ({hint})").replace("{hint}", m.key_hint ?? ""))}</button>` : ""}
              </div>
            `).join("") || `<div class="hint">${esc(t("v74DcNoMacPosture", "No macOS FileVault posture reports escrowed yet."))}</div>`}
          </div>
        `;
        box.querySelectorAll("[data-fv-rev]").forEach((b) => b.addEventListener("click", async () => {
          try {
            const r = await postConfirmed("/api/v59/macos/filevault/reveal", { agent_id: b.dataset.fvRev, reason: "RMM Console Reveal" }, "FileVault");
            if (!r) return;
            (window.LanMapUI?.alert || alert)(`FileVault PRK (${r.agent_id}):\n${r.recovery_key}`);
          } catch (e) { toast(e.message, "err"); }
        }));
      }
    };

    bd.innerHTML = `
      <div class="modal-card" style="max-width:880px;width:100%;max-height:86vh;display:flex;flex-direction:column;overflow:hidden">
        <div class="modal-head">
          <h3 style="margin:0;display:inline-flex;align-items:center;gap:6px">${ico("shield", 16)} ${esc(t("v59DeepControlTitle", "RMM Deep Endpoint Control & Fleet App Store"))}</h3>
          <button type="button" class="btn xs" id="v59-dc-x">✕</button>
        </div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;padding:10px 14px;border-bottom:1px solid var(--border);background:var(--panel2)">
          <button type="button" class="btn xs" data-v59-tab="probe">${esc(t("v74DcTabProbe", "Server Probe Mode"))}</button>
          <button type="button" class="btn xs" data-v59-tab="files">${esc(t("v74DcTabFiles", "File Browser"))}</button>
          <button type="button" class="btn xs" data-v59-tab="config">${esc(t("v74DcTabConfig", "Registry / Config"))}</button>
          <button type="button" class="btn xs" data-v59-tab="apps">${esc(t("v74DcTabApps", "App Store"))}</button>
          <button type="button" class="btn xs" data-v59-tab="usb">${esc(t("v74DcTabUsb", "USB Guard"))}</button>
          <button type="button" class="btn xs" data-v59-tab="macos">macOS FileVault</button>
          <input id="v59-dc-search" type="search" placeholder="${esc(t("searchPlaceholder", "Filter endpoints (host / OS / IP)…"))}" style="margin-left:auto;min-width:190px;max-width:260px;font-size:11.5px;padding:3px 8px" />
        </div>
        <div id="v59-dc-body" style="padding:14px;overflow:auto"></div>
      </div>
    `;
    bd.onclick = (e) => { if (e.target === bd) bd.remove(); };
    bd.querySelector("#v59-dc-x")?.addEventListener("click", () => bd.remove());
    bd.querySelectorAll("[data-v59-tab]").forEach((b) => b.addEventListener("click", () => { activeTab = b.dataset.v59Tab; renderBody(); }));
    bd.querySelector("#v59-dc-search")?.addEventListener("input", (ev) => {
      agentFilterQ = ev.target.value || "";
      renderBody();
    });
    renderBody();
  }

  function injectRmmDeepControlButton() {
    const rmmView = document.getElementById("rmm-view");
    if (!rmmView) return;
    const bar = rmmView.querySelector("[data-rmm-sub]")?.parentElement;
    if (!bar) return;
    const rightGroup = bar.querySelector("div[style*='margin-left:auto']");
    if (!bar.querySelector("#v59-rmm-apps-btn")) {
      const appBtn = document.createElement("button");
      appBtn.type = "button";
      appBtn.id = "v59-rmm-apps-btn";
      appBtn.className = "btn xs primary";
      appBtn.innerHTML = `${ico("box", 13)} ${esc(t("v74DcAppStoreBtn", "App Store (winget / choco / apt)"))}`;
      appBtn.addEventListener("click", () => openDeepControlModal("apps"));
      if (rightGroup) bar.insertBefore(appBtn, rightGroup);
      else bar.appendChild(appBtn);
    }
    if (!bar.querySelector("#v59-rmm-deep-btn")) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.id = "v59-rmm-deep-btn";
      btn.className = "btn xs";
      btn.innerHTML = `${ico("shield", 13)} ${esc(t("v59DeepControlBtn", "Deep Control & Apps"))}`;
      btn.addEventListener("click", () => openDeepControlModal("probe"));
      if (rightGroup) bar.insertBefore(btn, rightGroup);
      else bar.appendChild(btn);
    }
  }

  window.LanMapV59 = { injectRmmDeepControlButton, openDeepControlModal };

  function observeRmmView() {
    const rmmView = document.getElementById("rmm-view");
    if (!rmmView || rmmView.__v59Observed) return;
    rmmView.__v59Observed = true;
    const obs = new MutationObserver(() => injectRmmDeepControlButton());
    obs.observe(rmmView, { childList: true, subtree: true });
    injectRmmDeepControlButton();
  }

  function boot() {
    mountAuditAndStatsHeaders();
    renderDnsblAuditCard();
    renderMxToolboxSettingsCard();
    renderNetIntelAuditCard();
    renderSettingsCardVisCard();
    applyCardVisibility();
    observeRmmView();
    // Re-apply visibility & inject RMM button when tabs switch or dynamic cards finish loading
    ["tab-stats", "tab-audit", "tab-settings", "tab-rmm"].forEach((tid) => {
      document.getElementById(tid)?.addEventListener("click", () => {
        setTimeout(() => {
          mountAuditAndStatsHeaders();
          if (tid === "tab-audit") { renderDnsblAuditCard(); renderNetIntelAuditCard(); }
          if (tid === "tab-settings") { renderSettingsCardVisCard(); renderMxToolboxSettingsCard(); }
          if (tid === "tab-rmm") injectRmmDeepControlButton();
          applyCardVisibility();
        }, 180);
      });
    });
    setTimeout(() => {
      mountAuditAndStatsHeaders();
      applyCardVisibility();
      injectRmmDeepControlButton();
    }, 900);
  }

  window.LanMapV59 = {
    openCardVisibilityModal,
    openDeepControlModal,
    renderDnsblAuditCard,
    applyCardVisibility,
  };

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();;

/* ═══ formerly lannoc-v62.js ═══ */
/* Private CA (Settings -> Security), third-party app updates (Settings -> MSP & RMM), WAN traceroute and packet capture (Tools),
 * subnet calculator and DNS export (IPAM tab) */
(() => {
  "use strict";
  const C = window.LanMapCore || {};
  const t = (k, fb) => (C.t ? C.t(k, fb) : (window.LanMapI18n?.t ? window.LanMapI18n.t(k) || fb : fb));
  const esc = (s) => (C.esc ? C.esc(s) : String(s == null ? "" : s).replace(/[&<>"']/g, (m) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[m])));
  const ico = (n, sz = 14) => (C.ico ? C.ico(n, sz) : (window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon(n, sz, true) : ""));
  const toast = (msg) => (C.toast ? C.toast(msg) : window.LanMapUI?.toast?.(msg, "ok"));
  const authHeaders = () => (C.authHeaders ? C.authHeaders() : { "Content-Type": "application/json" });
  const fetchJson = async (url, opts = {}) => {
    if (C.fetchJson) return C.fetchJson(url, opts);
    const r = await fetch(url, opts);
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.error || ("HTTP " + r.status));
    return d;
  };
  const fill = (text, params) => String(text).replace(/\{(\w+)\}/g, (m, k) => (params && k in params ? String(params[k]) : m));
  // For what reaches into an endpoint or signs a certificate: asks for the Admin PIN, a passkey or SSO first. null when the user cancels.
  async function postConfirmed(url, body, label) {
    if (window.ensureRmmStepUp && !(await window.ensureRmmStepUp(label))) return null;
    const tok = window.getRmmStepUpToken?.() || "";
    return fetchJson(url, { method: "POST", headers: { ...authHeaders(), ...(tok ? { "X-LanMap-StepUp-Token": tok } : {}) }, body: JSON.stringify(body) });
  }
  const ask = (text) => (window.LanMapUI?.confirm ? window.LanMapUI.confirm(text) : Promise.resolve(window.confirm(text)));
  const saveFile = (name, text) => {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([text], { type: "application/x-pem-file" }));
    a.download = name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 5000);
  };

  // 20.11 Internal Private CA (Settings -> Security)
  async function renderPrivateCaCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v62-ca-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "settings-v62-ca-card";
      card.className = "settings-card hidden";
      card.dataset.v26Cat = "security";
      card.dataset.settingsCat = "security";
      grid.appendChild(card);
      window._refreshSettingsHub?.();
    }
    let st = { initialized: false, certs: [] };
    try { st = await fetchJson("/api/v62/ca/status", { headers: authHeaders() }); } catch (_) {}
    const until = (iso) => esc(fill(t("caUntil", "valid until {date}"), { date: String(iso || "").slice(0, 10) }));
    const title = t("v71CaTitle", "Private CA for Your LAN");
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>${ico("lock", 16)} ${esc(title)}</h3>
        <span class="badge ${st.initialized ? "ok" : ""}">${esc(st.initialized ? t("v43WhActive", "Active") : t("caNotSet", "Not set up"))}</span>
      </div>
      <div class="hint" style="font-size:12px;margin-bottom:8px">${esc(t("v71CaDesc", "Create your own root certificate and sign HTTPS certificates for switches, NAS and printers with it. Computers that have the root certificate installed trust them."))}</div>
      ${!st.initialized ? `
        <div style="display:flex;gap:8px;flex-wrap:wrap">
          <input id="v62-ca-cn" type="text" value="Z9 Control Center Internal Root CA" maxlength="64" style="flex:1;min-width:200px" />
          <button type="button" class="btn xs primary" id="v62-ca-init">${esc(t("v71CaInit", "Initialize Root CA"))}</button>
        </div>
      ` : `
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:8px;font-size:11.5px">
          <span class="hint" style="flex:1;min-width:200px;margin:0"><strong>${esc(st.root_cn)}</strong> · ${until(st.expires_at)}<br><code style="font-size:10px;word-break:break-all">SHA-256 ${esc(st.fingerprint_sha256)}</code></span>
          <button type="button" class="btn xs" id="v62-ca-root">${ico("download", 12)} ${esc(t("caRootDl", "Download root certificate"))}</button>
        </div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px">
          <input id="v62-crt-cn" type="text" placeholder="${esc(t("caNamePh", "Name or IP address"))}" aria-label="${esc(t("caNamePh", "Name or IP address"))}" style="flex:1;min-width:170px" />
          <input id="v62-crt-sans" type="text" placeholder="${esc(t("caSansPh", "More names or IP addresses, separated by commas"))}" aria-label="${esc(t("caSansPh", "More names or IP addresses, separated by commas"))}" style="flex:1;min-width:170px" />
          <button type="button" class="btn xs primary" id="v62-crt-issue">${esc(t("v71CaIssue", "Issue Cert"))}</button>
        </div>
        <div style="display:flex;flex-direction:column;gap:4px;max-height:280px;overflow:auto">
          ${(st.certs || []).map((c) => `
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:5px 8px;border:1px solid var(--border);border-radius:7px;font-size:11.5px">
              <div><strong>${esc(c.common_name)}</strong> <span class="badge ${c.status === "active" && c.days_left >= 0 ? "ok" : "err"}">${esc(c.status !== "active" ? t("caRevoked", "revoked") : c.days_left < 0 ? t("v83SevExpired", "expired") : t("v43WhActive", "Active"))}</span> <span class="hint">${until(c.expires_at)}</span></div>
              ${c.status === "active" ? `<button type="button" class="btn xs v62-crt-rev" data-cid="${esc(c.cert_id)}" data-name="${esc(c.common_name)}">${esc(t("v34RevokeBtn", "Revoke"))}</button>` : ""}
            </div>`).join("") || `<div class="hint" style="font-size:11.5px">${esc(t("v71CaNone", "No internal certificates issued yet."))}</div>`}
        </div>
      `}
    `;
    const on = (sel, fn) => card.querySelector(sel)?.addEventListener("click", async () => { try { await fn(); } catch (e) { toast(e.message); } });
    on("#v62-ca-init", async () => {
      if (await postConfirmed("/api/v62/ca/init", { root_cn: card.querySelector("#v62-ca-cn")?.value }, title)) renderPrivateCaCard();
    });
    on("#v62-ca-root", () => saveFile("z9-root-ca.crt", st.root_pem));
    on("#v62-crt-issue", async () => {
      const r = await postConfirmed("/api/v62/ca/issue", { common_name: card.querySelector("#v62-crt-cn")?.value, sans: card.querySelector("#v62-crt-sans")?.value }, title);
      if (!r) return;
      const name = r.cert.common_name.replace(/^\*/, "wildcard").replace(/[^\w.-]/g, "_");
      saveFile(`${name}.crt`, r.cert_pem);
      saveFile(`${name}.key`, r.key_pem);
      toast(t("caIssued", "Certificate and key downloaded. The key is not stored here, so keep it safe."));
      renderPrivateCaCard();
    });
    card.querySelectorAll(".v62-crt-rev").forEach((b) => b.addEventListener("click", async () => {
      if (!(await ask(fill(t("caRevokeQ", "Mark {name} as revoked? This is only a note in this list: devices accept the certificate until it expires."), { name: b.dataset.name })))) return;
      try {
        if (await postConfirmed("/api/v62/ca/revoke", { cert_id: b.dataset.cid }, title)) renderPrivateCaCard();
      } catch (e) { toast(e.message); }
    }));
  }

  // 5.22.1 Remote Desktop WebRTC (Settings -> MSP & RMM), off by default
  async function renderRdWebrtcCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v88-rdwebrtc-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "settings-v88-rdwebrtc-card";
      card.className = "settings-card hidden";
      card.dataset.v26Cat = "rmm";
      card.dataset.settingsCat = "rmm";
      grid.appendChild(card);
      window._refreshSettingsHub?.();
    }
    let cfg = { enabled: false };
    try { cfg = await fetchJson("/api/v56/rmm-agent/rd/webrtc-config", { headers: authHeaders() }); } catch (_) {}
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>${ico("monitor", 16)} ${esc(t("v88RdRtcTitle", "Remote Desktop: WebRTC"))}</h3>
        <label class="check-row" style="font-size:12px"><input type="checkbox" id="v88-rtc-en" ${cfg.enabled ? "checked" : ""} /> ${esc(t("v88RdRtcEnable", "Try WebRTC first"))}</label>
      </div>
      <div class="hint" style="font-size:12px;margin-bottom:6px">${esc(t("v88RdRtcDesc", "Off by default. When on, each Remote Desktop session first tries a direct WebRTC connection between your browser and the endpoint before using the normal connection through this server."))}</div>
      <div class="hint" style="font-size:11.5px;margin-bottom:6px">${esc(t("v88RdRtcPrivacy", "To find a direct path, your browser contacts STUN servers (Cloudflare and Google unless you set your own), which see your public IP address. A direct connection can also reveal your IP address to the endpoint's network."))}</div>
      <div class="hint" style="font-size:11.5px;margin-bottom:8px">${esc(t("v88RdRtcAgentNote", "Only agents that report WebRTC support can answer. With other agents, or when no direct connection is made within about 4 seconds, the session uses the normal connection."))}</div>
      <button type="button" class="btn xs primary" id="v88-rtc-save">${esc(t("v82SaveBtn", "Save"))}</button>
    `;
    card.querySelector("#v88-rtc-save")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v56/rmm-agent/rd/webrtc-config", { method: "POST", headers: authHeaders(), body: JSON.stringify({ enabled: Boolean(card.querySelector("#v88-rtc-en")?.checked) }) });
        toast(t("v88RdRtcSaved", "Remote Desktop WebRTC setting saved."));
      } catch (e) { toast(e.message); }
    });
  }

  // 20.12 Third-Party App Auto-Patching (Settings -> MSP & RMM)
  async function renderAppPatchingCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v62-apppatch-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "settings-v62-apppatch-card";
      card.className = "settings-card hidden";
      card.dataset.v26Cat = "rmm";
      card.dataset.settingsCat = "rmm";
      grid.appendChild(card);
      window._refreshSettingsHub?.();
    }
    let pol = { enabled: false, apps: [] };
    try { pol = await fetchJson("/api/v62/app-patching/policy", { headers: authHeaders() }); } catch (_) {}
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>${ico("download", 16)} ${esc(t("v71ApTitle", "Third-Party App Auto-Patching (winget / apt / brew)"))}</h3>
        <label class="check-row" style="font-size:12px"><input type="checkbox" id="v62-ap-en" ${pol.enabled ? "checked" : ""} /> ${esc(t("v74ApEnabled", "Run on schedule"))}</label>
      </div>
      <div class="hint" style="font-size:12px;margin-bottom:8px">${esc(t("v71ApDesc", "Keep common third-party apps up to date on the endpoints, with a rule for each app."))}</div>
      <div class="hint" style="font-size:11.5px;margin:0 0 6px">${esc(t("v74ApPerAppHint", "Per app: ticked = updated automatically, unticked = never updated by Z9 Control Center. A single endpoint can also be left out from its endpoint page (Installed apps)."))}</div>
      <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:6px;margin-bottom:8px">
        ${(pol.apps || []).map((a) => `
          <label class="check-row" style="padding:5px 8px;border:1px solid var(--border);border-radius:7px;font-size:11.5px;justify-content:space-between;${a.rule === "block" ? "opacity:.7" : ""}">
            <span><input type="checkbox" class="v62-ap-cb" data-aid="${esc(a.id)}" ${a.rule !== "block" ? "checked" : ""} /> ${esc(a.name)}</span>
            <span style="display:flex;gap:4px;align-items:center">
              <span class="badge" style="font-size:9.5px">${esc(a.rule === "block" ? t("v74ApNever", "never update") : t("v74ApAuto", "auto-update"))}</span>
            </span>
          </label>`).join("")}
      </div>
      <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-bottom:8px;font-size:12px">
        <label style="display:flex;align-items:center;gap:6px">${esc(t("v74ApCadence", "Schedule"))}
          <select id="v62-ap-cad"><option value="weekly" ${pol.cadence !== "daily" ? "selected" : ""}>${esc(t("v56RmmInt10080", "Weekly"))}</option><option value="daily" ${pol.cadence === "daily" ? "selected" : ""}>${esc(t("v56RmmInt1440", "Daily"))}</option></select>
        </label>
        <label style="display:flex;align-items:center;gap:6px">${esc(t("v74ApWindow", "Maintenance window (server time)"))}
          <input id="v62-ap-win" type="text" value="${esc(pol.maintenance_window || "Sun 03:00")}" placeholder="Sun 03:00" style="width:110px" />
        </label>
      </div>
      <div class="hint" style="font-size:11.5px;margin-bottom:8px">${esc(t("v74ApHow", "Ticked apps are updated where they are installed (winget on Windows, Homebrew on macOS, apt on Linux), on every online endpoint that allows remote execution. Apps that are not installed are never added."))}
        ${pol.last_run_at ? `<br>${esc(t("v74ApLast", "Last run"))}: ${esc(window.LanMapI18n?.formatTs?.(pol.last_run_at) || pol.last_run_at)}${pol.last_run_result && pol.last_run_result.sent != null ? ` · ${esc(t("v74ApSentTo", "sent to {n} endpoint(s)").replace("{n}", pol.last_run_result.sent))}` : ""}` : ""}</div>
      <div style="display:flex;gap:8px;flex-wrap:wrap">
        <button type="button" class="btn xs primary" id="v62-ap-save">${esc(t("v71ApSave", "Save App Policy"))}</button>
        <button type="button" class="btn xs" id="v62-ap-dry">${esc(t("v74ApPreview", "Preview scripts"))}</button>
        <button type="button" class="btn xs" id="v62-ap-run">${ico("play", 12)} ${esc(t("v74ApRunNow", "Update now"))}</button>
      </div>
      <pre id="v62-ap-out" style="display:none;margin:8px 0 0;max-height:260px;overflow:auto;padding:8px;border-radius:8px;background:var(--panel2);border:1px solid var(--border);font-size:11px;white-space:pre-wrap"></pre>
    `;
    card.querySelector("#v62-ap-save")?.addEventListener("click", async () => {
      const rules = {};
      card.querySelectorAll(".v62-ap-cb").forEach((cb) => { rules[cb.dataset.aid] = cb.checked ? "allow" : "block"; });
      try {
        await fetchJson("/api/v62/app-patching/policy", { method: "POST", headers: authHeaders(), body: JSON.stringify({ enabled: Boolean(card.querySelector("#v62-ap-en")?.checked), rules, cadence: card.querySelector("#v62-ap-cad")?.value || "weekly", maintenance_window: card.querySelector("#v62-ap-win")?.value || "Sun 03:00" }) });
        toast(t("v74ApSaved", "App patching policy saved."));
      } catch (e) { toast(e.message); }
    });
    card.querySelector("#v62-ap-dry")?.addEventListener("click", async () => {
      try {
        const r = await fetchJson("/api/v62/app-patching/run", { method: "POST", headers: authHeaders(), body: JSON.stringify({ dry_run: true }) });
        const out = card.querySelector("#v62-ap-out");
        const sc = r.scripts || {};
        out.textContent = ["windows", "macos", "linux"].map((k) => `# ${k}\n${sc[k] || "–"}`).join("\n\n");
        out.style.display = "block";
      } catch (e) { toast(e.message); }
    });
    card.querySelector("#v62-ap-run")?.addEventListener("click", async () => {
      if (!(await ask(t("v74ApRunQ", "Update the ticked apps now on every online endpoint that allows remote execution?")))) return;
      try {
        const r = await postConfirmed("/api/v62/app-patching/run", { dry_run: false }, t("v74ApRunNow", "Update now"));
        if (!r) return;
        toast(t("v74ApSentTo", "sent to {n} endpoint(s)").replace("{n}", r.sent ?? 0));
        renderAppPatchingCard?.();
      } catch (e) { toast(e.message); }
    });
  }

  // 20.15 IPAM Subnet Calculator, Stale-IP Reclamation & DNS Zone Export (IPAM tab)
  function renderIpamToolsPanel() {
    const t = (k, fb) => (window.LanMapCore ? window.LanMapCore.t(k, fb) : (window.LanMapI18n?.t?.(`ui.${k}`, fb) || fb));
    const view = document.getElementById("ipam-view");
    if (!view || document.getElementById("v62-ipam-tools")) return;
    const box = document.createElement("div");
    box.id = "v62-ipam-tools";
    box.className = "ipam-card";
    box.style.cssText = "margin-bottom:14px";
    box.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:8px">
        <h3 style="margin:0;display:inline-flex;align-items:center;gap:6px">${ico("network", 15)} ${esc(t("v62IpamTitle", "CIDR Subnet Calculator, Stale-IP Reclamation & DNS Zone Export"))}</h3>
        <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
          <input id="v62-dns-dom" type="text" value="lan.local" aria-label="${esc(t("ipamDomain", "DNS domain"))}" title="${esc(t("ipamDomain", "DNS domain"))}" style="width:110px;font-family:monospace;font-size:11.5px" />
          <input id="v62-dns-ns" type="text" value="" placeholder="ns1" aria-label="${esc(t("ipamNsIp", "IP address of the name server"))}" title="${esc(t("ipamNsIp", "IP address of the name server"))}" style="width:96px;font-family:monospace;font-size:11.5px" />
          <a class="btn xs" href="/api/v62/ipam/export-dns?format=bind" download="lan.zone">BIND</a>
          <a class="btn xs" href="/api/v62/ipam/export-dns?format=pihole" download="pihole-dnsmasq.conf">Pi-hole / dnsmasq</a>
          <a class="btn xs" href="/api/v62/ipam/export-dns?format=adguard" download="adguard-rewrites.txt">AdGuard</a>
          <a class="btn xs" href="/api/v62/ipam/export-dns?format=csv" download="dhcp-dns-export.csv">CSV</a>
        </div>
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
        <input id="v62-cidr-in" type="text" value="192.168.0.0/24" style="width:170px;font-family:monospace" />
        <input id="v62-cidr-split" type="number" min="8" max="30" placeholder="${esc(t("v62IpamSplitPh", "Split /prefix (e.g. 26)"))}" style="width:160px" />
        <button type="button" class="btn xs primary" id="v62-cidr-go">${esc(t("v62IpamCalcBtn", "Calculate"))}</button>
        <button type="button" class="btn xs" id="v62-stale-go">${esc(t("v62IpamStaleBtn", "Find Stale IPs (>60d)"))}</button>
      </div>
      <div id="v62-ipam-out" class="hint" style="margin-top:8px;font-size:12px"></div>
    `;
    view.prepend(box);
    // the zone was always lan.local with a name server that had no address
    const nsIn = box.querySelector("#v62-dns-ns");
    if (nsIn && !nsIn.value) nsIn.value = String(window.LanMapApp?.getData?.()?.meta?.gateway || "");
    const syncDnsLinks = () => {
      const dom = encodeURIComponent((box.querySelector("#v62-dns-dom")?.value || "lan.local").trim());
      const ns = encodeURIComponent((nsIn?.value || "").trim());
      box.querySelectorAll('a[href^="/api/v62/ipam/export-dns"]').forEach((a) => {
        const fmt = new URL(a.href, location.origin).searchParams.get("format") || "bind";
        a.href = `/api/v62/ipam/export-dns?format=${fmt}&domain=${dom}&ns=${ns}`;
      });
    };
    box.querySelector("#v62-dns-dom")?.addEventListener("input", syncDnsLinks);
    nsIn?.addEventListener("input", syncDnsLinks);
    syncDnsLinks();
    box.querySelector("#v62-cidr-go")?.addEventListener("click", async () => {
      const cidr = box.querySelector("#v62-cidr-in")?.value || "192.168.0.0/24";
      const sp = box.querySelector("#v62-cidr-split")?.value || "";
      try {
        const r = await fetchJson(`/api/v62/ipam/calc?cidr=${encodeURIComponent(cidr)}&split=${encodeURIComponent(sp)}`, { headers: authHeaders() });
        const splitErr = r.split_error ? fill(t(r.split_error_key, r.split_error), r.split_error_params) : "";
        box.querySelector("#v62-ipam-out").innerHTML = `<strong>${esc(r.cidr)}</strong> · ${esc(fill(t("ipamRange", "Mask {mask} · usable {first} – {last} · {n} hosts"), { mask: r.netmask, first: r.first_usable, last: r.last_usable, n: r.usable_hosts }))}${splitErr ? `<div style="margin-top:4px;color:var(--warn,#f59e0b)">${esc(splitErr)}</div>` : ""}${r.subnets?.length ? `<div style="margin-top:4px">${esc(fill(t("ipamNets", "Subnets: {n}"), { n: r.subnet_total }))} · <code>${esc(r.subnets.slice(0, 16).join(", "))}${r.subnet_total > 16 ? ", …" : ""}</code></div>` : ""}`;
      } catch (e) { box.querySelector("#v62-ipam-out").textContent = e.message; }
    });
    box.querySelector("#v62-stale-go")?.addEventListener("click", async () => {
      try {
        const r = await fetchJson("/api/v62/ipam/stale?days=60", { headers: authHeaders() });
        box.querySelector("#v62-ipam-out").innerHTML = r.count
          ? `${esc(fill(t("ipamStale", "Offline for more than 60 days: {n}"), { n: r.count }))} · ${r.items.slice(0, 10).map((x) => `<code>${esc(x.ip)}</code> (${esc(x.label)}, ${esc(fill(t("ipamDays", "{n} days"), { n: x.days_offline }))})`).join(", ")}${r.count > 10 ? ", …" : ""}`
          : esc(t("ipamNoStale", "No address has been offline for more than 60 days."));
      } catch (e) { box.querySelector("#v62-ipam-out").textContent = e.message; }
    });
  }

  // 20.10 Live PCAP + 20.13 WAN Traceroute (Uniform Launcher Card inside Tools -> NOC Utilities grid)
  function openWanTracePcapModal() {
    const t = (k, fb) => (window.LanMapCore ? window.LanMapCore.t(k, fb) : (window.LanMapI18n?.t?.(`ui.${k}`, fb) || fb));
    const wrap = document.createElement("div");
    wrap.style.cssText = "width:100%;max-width:100%;box-sizing:border-box;display:flex;flex-direction:column;gap:14px";
    const secs = t("pcapSecs", "Seconds (10–60)");
    const flt = t("pcapFilter", "Filter, for example tcp port 443");
    wrap.innerHTML = `
      <div style="display:flex;flex-direction:column;gap:8px">
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
          <input id="v62-tr-tgt" type="text" value="1.1.1.1" aria-label="${esc(t("v41CfgTarget", "Target"))}" style="flex:1;min-width:160px;font-family:monospace" />
          <button type="button" class="btn xs primary" id="v62-tr-run" style="white-space:nowrap">${esc(t("traceRun", "Run traceroute"))}</button>
        </div>
        <div id="v62-tr-out" class="hint" style="font-size:11.5px;margin:0">${esc(t("v62WanTracePcapDesc", "Pinpoint ISP hop latency spikes with visual WAN traceroute and trigger time-boxed BPF packet captures on any RMM agent."))}</div>
      </div>
      <div style="border-top:1px solid var(--border);padding-top:12px;display:flex;flex-direction:column;gap:8px">
        <div style="font-size:12.5px;font-weight:700">${esc(t("v71PcapTitle", "Live Packet Capture (PCAP)"))}</div>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:8px">
          <select id="v62-pcap-aid" aria-label="${esc(t("v74RmmColEndpoint", "Endpoint"))}"></select>
          <input id="v62-pcap-bpf" type="text" placeholder="${esc(flt)}" aria-label="${esc(flt)}" title="${esc(flt)}" style="font-family:monospace" />
          <input id="v62-pcap-dur" type="number" value="20" min="10" max="60" title="${esc(secs)}" aria-label="${esc(secs)}" />
        </div>
        <div>
          <button type="button" class="btn xs primary" id="v62-pcap-go">${esc(t("v71PcapGo", "Queue PCAP Capture"))}</button>
        </div>
        <div class="hint" style="font-size:11.5px;margin:0">${esc(t("pcapHint", "The file stays on the endpoint. Fetch it with the endpoint's file manager. Linux and macOS need tcpdump."))}</div>
        <div id="v62-pcap-err" class="hint" style="font-size:11.5px;margin:0;color:var(--warn,#f59e0b)"></div>
        <div id="v62-pcap-out" style="display:flex;flex-direction:column;gap:4px;font-size:11.5px"></div>
      </div>
    `;
    const modal = window.LanMapUI?.openModal?.({ title: t("v62WanTracePcapTitle", "Visual WAN Traceroute & Live PCAP"), icon: "activity", maxWidth: "620px", content: wrap });

    const segment = (s) => ({ timeout: t("v88ProbeNoAnswer", "no answer"), Destination: t("v41CfgTarget", "Target"), "ISP First Hop": t("traceIsp", "Provider"), "IXP / Transit": t("traceTransit", "Internet"), "ISP-CGNAT": "CGNAT" }[s] || s);
    const runBtn = wrap.querySelector("#v62-tr-run");
    runBtn.addEventListener("click", async () => {
      const out = wrap.querySelector("#v62-tr-out");
      out.textContent = `${t("v41ConRunning", "Running…")} ${t("traceSlow", "This can take up to 45 seconds.")}`;
      runBtn.disabled = true;
      try {
        const r = await fetchJson("/api/v62/wan-trace/run", { method: "POST", headers: authHeaders(), timeoutMs: 60000, body: JSON.stringify({ target: wrap.querySelector("#v62-tr-tgt")?.value || "" }) });
        out.innerHTML = r.hops.map((h) => `<div>#${h.hop} <code>${esc(h.ip)}</code> · <span class="badge">${esc(segment(h.segment))}</span>${h.ip === "*" ? "" : ` · ${esc(h.rtt_ms)} ms`}${h.loss_pct > 0 && h.loss_pct < 100 ? ` · ${esc(fill(t("traceLoss", "{n}% loss"), { n: h.loss_pct }))}` : ""} ${h.spike ? `<span class="badge err">${esc(t("traceSpike", "delay jumps here"))}</span>` : ""}</div>`).join("")
          + (r.reached ? "" : `<div style="margin-top:4px">${esc(t("traceNoReach", "The target did not answer. The last hops may simply ignore the test."))}</div>`);
      } catch (e) { out.textContent = e.message; }
      runBtn.disabled = false;
    });

    const pick = wrap.querySelector("#v62-pcap-aid");
    fetchJson("/api/v56/rmm-agent/list", { headers: authHeaders() }).then((d) => {
      const rows = (d.agents || []).filter((a) => !a.revoked).sort((a, b) => Number(Boolean(b.online)) - Number(Boolean(a.online)) || String(a.hostname).localeCompare(String(b.hostname)));
      pick.innerHTML = rows.map((a) => `<option value="${esc(a.agent_id)}">${esc(a.hostname || a.agent_id)}${a.online ? "" : ` (${esc(t("v61Offline", "offline"))})`}</option>`).join("") || `<option value="">${esc(t("pcapNone", "No endpoints yet."))}</option>`;
    }).catch(() => {});
    const word = { queued: ["v56CmdStQueued", "queued"], running: ["v56CmdStRunning", "running"], done: ["v56CmdStCompleted", "completed"], failed: ["v56CmdStFailed", "failed"] };
    let timer = 0;
    const showCaptures = async () => {
      clearTimeout(timer);
      const out = wrap.querySelector("#v62-pcap-out");
      let caps = [];
      try { caps = (await fetchJson("/api/v62/pcap/list", { headers: authHeaders() })).captures || []; } catch (_) { return; }
      out.innerHTML = caps.slice(0, 5).map((c) => `
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:5px 8px;border:1px solid var(--border);border-radius:7px">
          <div style="min-width:0"><strong>${esc(c.hostname)}</strong> <span class="badge ${c.status === "done" ? "ok" : c.status === "failed" ? "err" : ""}">${esc(t(...(word[c.status] || (c.status === "unknown" ? ["v69StUnknown", "Unknown"] : word.running))))}</span> <span class="hint">${esc(window.LanMapI18n?.formatTs?.(c.created_at) || c.created_at)}${c.size_bytes == null ? "" : ` · ${(c.size_bytes / 1024).toFixed(1)} KB`}</span>
            ${c.status === "done" ? `<div><code style="word-break:break-all">${esc(c.path)}</code></div>` : c.error ? `<div class="hint" style="word-break:break-word">${esc(c.error)}</div>` : ""}</div>
          ${c.status === "done" ? `<button type="button" class="btn xs v62-pcap-open" data-aid="${esc(c.agent_id)}" style="white-space:nowrap">${esc(t("pcapOpen", "Open endpoint"))}</button>` : ""}
        </div>`).join("");
      out.querySelectorAll(".v62-pcap-open").forEach((b) => b.addEventListener("click", () => {
        window.LanMapUI?.closeModal?.(modal);
        window.LanMapRmmConsole?.openAgent(b.dataset.aid);
      }));
      if (caps.some((c) => !["done", "failed", "unknown"].includes(c.status)) && wrap.isConnected) timer = setTimeout(() => { if (wrap.isConnected) showCaptures(); }, 4000);
    };
    showCaptures();
    wrap.querySelector("#v62-pcap-go")?.addEventListener("click", async () => {
      const err = wrap.querySelector("#v62-pcap-err");
      err.textContent = "";
      try {
        if (await postConfirmed("/api/v62/pcap/start", { agent_id: pick.value, bpf_filter: wrap.querySelector("#v62-pcap-bpf")?.value || "", duration_sec: Number(wrap.querySelector("#v62-pcap-dur")?.value || 20) }, t("v71PcapTitle", "Live Packet Capture (PCAP)"))) showCaptures();
      } catch (e) { err.textContent = e.message; }
    });
  }

  window.LanMapV62 = { openWanTracePcapModal };

  function init() {
    renderPrivateCaCard();
    renderAppPatchingCard();
    renderRdWebrtcCard();
    document.getElementById("tab-settings")?.addEventListener("click", () => setTimeout(() => { renderPrivateCaCard(); renderAppPatchingCard(); renderRdWebrtcCard(); }, 160));
    document.getElementById("tab-ipam")?.addEventListener("click", () => setTimeout(renderIpamToolsPanel, 150));
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(init, 260));
  else setTimeout(init, 260);
})();;

/* ═══ formerly lannoc-v63.js ═══ */
/* Z9 Control Center Phase 20.16–20.28 UI Module (lannoc-rmm-console.js)
 * Covers:
 *   20.16 RMM Session Replay & Audit Playback
 *   20.17 Golden Device Templates & Config Drift Auto-Remediation
 *   20.18 Cloud & Proxmox Idle VM / Container FinOps Radar
 *   20.19 Interactive Rack Thermal & PDU Power-Budget Heatmap
 *   20.20 Zero-Trust WireGuard & Tailscale Mesh Overlay Map
 *   20.21 Custom Drag-and-Drop Dashboard Builder
 *   20.22 Root-Cause Alert Grouping, Flapping Suppression & On-Call Escalation
 *   20.23 Interactive Admin Spotlight Tour & Instant Demo Sandbox Switcher
 *   20.25 Manual RMM Endpoint & Topology Device Merge / Deduplication
 *   20.27 Local-vs-Server Remote Exec Config Mismatch Banner
 *   20.28 MSP Command Dashboard Expansion (SLA, Contracts, Sparkline, Triage, PDF)
 */
(function () {
  if (window.__lanmapV63Loaded) return;
  window.__lanmapV63Loaded = true;

  const esc = (s) => (window.LanMapCore ? window.LanMapCore.esc(s) : String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])));
  const t = (k, fb) => (window.LanMapCore ? window.LanMapCore.t(k, fb) : (window.LanMapI18n?.t?.(`ui.${k}`, fb) || fb));
  const ico = (name, size = 14) => (window.LanMapIcons?.svg ? window.LanMapIcons.svg(name, size) : "");
  const toast = (msg) => window.LanMapUI?.toast?.(msg, { type: "info" }) || console.log("[v63]", msg);

  function authHeaders() {
    const h = { "Content-Type": "application/json" };
    const tok = window.LanMapAuth?.getToken?.() || localStorage.getItem("lanmap_admin_token") || "";
    if (tok) h["X-LanMap-Admin-Token"] = tok;
    return h;
  }

  async function fetchJson(url, opts) {
    const r = await fetch(url, opts);
    const j = await r.json().catch(() => ({}));
    if (!r.ok && !j.ok) throw new Error(j.error || `HTTP ${r.status}`);
    return j;
  }

  // ── 20.17, 20.18, 20.22 Audit Cards (with Relies-On Links) ────────────────
  function renderAuditV63Cards() {
    const grid = document.getElementById("audit-grid");
    if (!grid) return;

    // 20.17 Golden Device Templates & Config Drift
    if (!document.getElementById("v63-golden-card")) {
      const c = document.createElement("div");
      c.id = "v63-golden-card";
      c.className = "stats-chart-card";
      c.innerHTML = `
        <div class="settings-card-head">
          <h3>${ico("shield", 15)} ${esc(t("v63GoldenTitle", "Golden Device Templates & Config Drift"))}</h3>
          <div style="display:flex;gap:6px">
            <button type="button" class="btn xs primary" id="v63-gtpl-add">${esc(t("v63GoldenSaveBtn", "+ Save Template"))}</button>
            <button type="button" class="btn xs" id="v63-gtpl-eval">${esc(t("v63GoldenCheckBtn", "Check Drift"))}</button>
          </div>
        </div>
        <div class="v26-links-row" style="font-size:11px;margin-bottom:8px;color:var(--muted)">
          Links: <a href="#settings-rmm" class="badge" onclick="document.getElementById('tab-settings')?.click();return false">MSP &amp; RMM ↗</a>
        </div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px">
          <input id="v63-gtpl-name" type="text" placeholder="Template Name (e.g. Corp Windows Standard)" style="flex:1;min-width:160px" />
          <label class="check-row" style="font-size:11.5px"><input type="checkbox" id="v63-gtpl-bl" checked /> BitLocker</label>
          <label class="check-row" style="font-size:11.5px"><input type="checkbox" id="v63-gtpl-usb" /> Block USB</label>
        </div>
        <div id="v63-gtpl-out" class="hint" style="font-size:11.5px">Save a desired endpoint baseline and check or auto-remediate fleet drift.</div>
      `;
      grid.appendChild(c);
      let lastTplId = "";
      c.querySelector("#v63-gtpl-add")?.addEventListener("click", async () => {
        try {
          const name = c.querySelector("#v63-gtpl-name")?.value?.trim() || "Standard Fleet Baseline";
          const r = await fetchJson("/api/v63/golden-templates/save", {
            method: "POST", headers: authHeaders(),
            body: JSON.stringify({ name, bitlocker_required: !!c.querySelector("#v63-gtpl-bl")?.checked, usb_storage_blocked: !!c.querySelector("#v63-gtpl-usb")?.checked }),
          });
          lastTplId = r.template?.id || "";
          c.querySelector("#v63-gtpl-out").innerHTML = `Saved template <strong>${esc(r.template?.name)}</strong> (<code>${esc(lastTplId)}</code>).`;
          toast("Golden template saved");
        } catch (e) { toast(e.message); }
      });
      c.querySelector("#v63-gtpl-eval")?.addEventListener("click", async () => {
        try {
          if (!lastTplId) {
            const ls = await fetchJson("/api/v63/golden-templates");
            lastTplId = ls.templates?.[0]?.id || "";
          }
          if (!lastTplId) { c.querySelector("#v63-gtpl-out").textContent = "Create a Golden Template first."; return; }
          const r = await fetchJson(`/api/v63/golden-templates/drift?id=${encodeURIComponent(lastTplId)}`);
          c.querySelector("#v63-gtpl-out").innerHTML = `<strong>${esc(r.template_name)}</strong>: ${r.compliant_count}/${r.total_checked} compliant (${r.compliance_pct}%). ${r.total_checked > r.compliant_count ? `<button type="button" class="btn xs primary" id="v63-gtpl-rem" style="margin-left:6px">Auto-Remediate Drift</button>` : ""}`;
          c.querySelector("#v63-gtpl-rem")?.addEventListener("click", async () => {
            const rem = await fetchJson("/api/v63/golden-templates/remediate", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: lastTplId }) });
            toast(`Queued drift remediation on ${rem.queued_count} endpoint(s)`);
          });
        } catch (e) { c.querySelector("#v63-gtpl-out").textContent = e.message; }
      });
    }

    // 20.18 Cloud & Proxmox Idle VM / Container FinOps Radar
    if (!document.getElementById("v63-finops-card")) {
      const c = document.createElement("div");
      c.id = "v63-finops-card";
      c.className = "stats-chart-card";
      c.innerHTML = `
        <div class="settings-card-head">
          <h3>${ico("zap", 15)} ${esc(t("v63FinopsTitle", "Cloud & Proxmox Idle VM FinOps Radar"))}</h3>
          <button type="button" class="btn xs primary" id="v63-finops-scan">${esc(t("v63FinopsScanBtn", "Scan Idle Resources"))}</button>
        </div>
        <div class="v26-links-row" style="font-size:11px;margin-bottom:8px;color:var(--muted)">
          Links: <a href="#settings-servers" class="badge" onclick="document.getElementById('tab-settings')?.click();return false">Servers &amp; Cloud ↗</a>
        </div>
        <div id="v63-finops-out" class="hint" style="font-size:11.5px">Detect idle VMs (&lt;2% CPU), stopped containers, and orphaned disks with estimated monthly savings.</div>
      `;
      grid.appendChild(c);
      c.querySelector("#v63-finops-scan")?.addEventListener("click", async () => {
        try {
          const r = await fetchJson("/api/v63/finops/radar?cpu_pct=2&days=14");
          c.querySelector("#v63-finops-out").innerHTML = r.finding_count
            ? `<strong>${r.finding_count}</strong> idle resource(s) · Est. savings: <strong>&euro;${r.est_monthly_savings_eur}/mo</strong> (&euro;${r.est_annual_savings_eur}/yr)` +
              `<div style="margin-top:6px;display:flex;flex-direction:column;gap:4px">${r.findings.slice(0, 6).map((f) => `<div style="font-size:11px"><span class="badge">${esc(f.provider)}</span> <strong>${esc(f.name)}</strong> — ${esc(f.reason)} (&euro;${f.est_monthly_eur}/mo)</div>`).join("")}</div>`
            : "No idle VMs, stopped containers, or orphaned disks detected.";
        } catch (e) { c.querySelector("#v63-finops-out").textContent = e.message; }
      });
    }

    // 20.22 Root-Cause Alert Grouping, Flapping Suppression & On-Call Escalation
    if (!document.getElementById("v63-corr-card")) {
      const c = document.createElement("div");
      c.id = "v63-corr-card";
      c.className = "stats-chart-card";
      c.innerHTML = `
        <div class="settings-card-head">
          <h3>${ico("activity", 15)} ${esc(t("v63CorrTitle", "Root-Cause Alert Grouping & Flapping Suppression"))}</h3>
          <button type="button" class="btn xs primary" id="v63-corr-run">${esc(t("v63CorrEvalBtn", "Evaluate Correlation"))}</button>
        </div>
        <div class="v26-links-row" style="font-size:11px;margin-bottom:8px;color:var(--muted)">
          Links: <a href="#settings-backups" class="badge" onclick="document.getElementById('tab-settings')?.click();return false">Alerts &amp; Webhooks ↗</a>
        </div>
        <div id="v63-corr-out" class="hint" style="font-size:11.5px">Automatically mutes downstream offline alerts when an upstream switch/router fails and dampens flapping hosts.</div>
      `;
      grid.appendChild(c);
      c.querySelector("#v63-corr-run")?.addEventListener("click", async () => {
        try {
          const r = await fetchJson("/api/v63/alert-correlation/evaluate");
          c.querySelector("#v63-corr-out").innerHTML = `Root alerts: <strong>${r.root_alert_count}</strong> · Muted downstream: <strong>${r.muted_downstream_count}</strong> · Flapping damped: <strong>${r.flapping_suppressed_count}</strong>` +
            (r.escalation_chain?.length ? `<div style="margin-top:4px;font-size:11px">Escalation: ${r.escalation_chain.map((e) => `T${e.tier} (${e.delay_min}m → ${esc(e.channel)})`).join(" · ")}</div>` : "");
        } catch (e) { c.querySelector("#v63-corr-out").textContent = e.message; }
      });
    }

    // 20.30 Probes & Server RMM Agents as Lightweight LAN Honeypot / Canary Sensors (Admin Opt-In)
    if (!document.getElementById("v63-honeypot-card")) {
      const c = document.createElement("div");
      c.id = "v63-honeypot-card";
      c.className = "stats-chart-card";
      c.innerHTML = `
        <div class="settings-card-head">
          <h3>${ico("shield", 15)} ${esc(t("v63HoneypotTitle", "LAN Honeypot / Canary Sensors"))} <span class="badge">${esc(t("v63AdminOptIn", "Admin Opt-In"))}</span></h3>
          <div style="display:flex;gap:6px;align-items:center">
            <label class="check-row" style="font-size:11.5px"><input type="checkbox" id="v63-hp-en" /> ${esc(t("v63HpEnableLbl", "Enable Decoys (Off by default)"))}</label>
            <button type="button" class="btn xs primary" id="v63-hp-save">${esc(t("save", "Save"))}</button>
          </div>
        </div>
        <div class="v26-links-row" style="font-size:11px;margin-bottom:8px;color:var(--muted)">
          Links: <a href="#settings-rmm" class="badge" onclick="document.getElementById('tab-settings')?.click();return false">MSP &amp; RMM ↗</a>
          <a href="#settings-security" class="badge" onclick="document.getElementById('tab-settings')?.click();return false">Security &amp; API ↗</a>
        </div>
        <div style="padding:8px 10px;margin-bottom:8px;border-radius:8px;border:1px solid rgba(245,158,11,0.45);background:rgba(245,158,11,0.08);font-size:11.5px;line-height:1.45">
          <strong style="color:#f59e0b">Warnings &amp; Caveats (Admin Opt-In Only):</strong>
          <ul style="margin:4px 0 6px 16px;padding:0">
            <li><strong>False Positives:</strong> Authorized vulnerability scanners (Nmap, Nessus, OpenVAS, Z9 Control Center port scans) will trigger critical alerts unless allowlisted.</li>
            <li><strong>Port Conflicts:</strong> Decoy listeners (:2222 SSH, :2323 Telnet, :8088 Admin Trap) must not overlap real services on the selected Probe/Server Agent.</li>
            <li><strong>Isolation Risk:</strong> Keep switch port isolation <em>Approval-Gated</em> so a scanner or admin workstation is never automatically cut off.</li>
            <li><strong>Servers &amp; Dedicated Probes ONLY:</strong> Strictly blocked on Workstations (enforced server-side); deploy only on explicitly chosen Server RMM Agents or dedicated Probes.</li>
            <li><strong>Low-Interaction Only:</strong> Decoys only log connection probes and never emulate a full OS.</li>
          </ul>
          <label class="check-row" style="font-size:11.5px"><input type="checkbox" id="v63-hp-ack" /> <span>I am a Z9 Control Center Admin and understand the false-positive, port-conflict, and isolation caveats above.</span></label>
        </div>
        <div id="v63-hp-out" class="hint" style="font-size:11.5px">Loading honeypot sensor telemetry...</div>
      `;
      grid.appendChild(c);
      const loadHp = async () => {
        try {
          const [cfgR, evR] = await Promise.all([fetchJson("/api/v63/honeypot/config"), fetchJson("/api/v63/honeypot/events")]);
          const en = c.querySelector("#v63-hp-en");
          const ack = c.querySelector("#v63-hp-ack");
          if (en) en.checked = Boolean(cfgR.config?.enabled);
          if (ack) ack.checked = Boolean(cfgR.config?.acknowledged_risks);
          const evs = evR.events || [];
          c.querySelector("#v63-hp-out").innerHTML = evs.length
            ? evs.slice(0, 5).map((e) => `<div style="font-size:11px;padding:3px 0;border-bottom:1px solid var(--border)"><span class="badge err">CANARY HIT</span> <code>${esc(e.src_ip)}</code> → <strong>${esc(e.service)}</strong> (:${e.dst_port}) ${e.matched_node ? `· Node: ${esc(e.matched_node.label)}` : ""}</div>`).join("")
            : "No unauthorized canary probes detected.";
        } catch (e) { c.querySelector("#v63-hp-out").textContent = e.message; }
      };
      c.querySelector("#v63-hp-save")?.addEventListener("click", async () => {
        const enabled = Boolean(c.querySelector("#v63-hp-en")?.checked);
        const ack = Boolean(c.querySelector("#v63-hp-ack")?.checked);
        if (enabled && !ack) {
          toast("Please check the Admin warnings & caveats acknowledgment before enabling Honeypot sensors.");
          return;
        }
        try {
          await fetchJson("/api/v63/honeypot/config", { method: "POST", headers: authHeaders(), body: JSON.stringify({ enabled, acknowledged_risks: ack }) });
          toast("Honeypot sensor policy saved");
          loadHp();
        } catch (e) { toast(e.message); }
      });
      loadHp();
    }
  }

  // ── 20.19 Rack Thermal & PDU Power-Budget Heatmap Bar (Rack tab) ──────────
  function renderRackThermalBar() {
    const view = document.getElementById("rack-view");
    if (!view || document.getElementById("v63-rack-thermal")) return;
    const bar = document.createElement("div");
    bar.id = "v63-rack-thermal";
    bar.className = "rack-card";
    bar.style.cssText = "margin-bottom:12px;padding:12px 16px";
    bar.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3 style="margin:0;display:inline-flex;align-items:center;gap:6px">${ico("zap", 15)} ${esc(t("v70RackPowerTitle", "Rack Power, PDU Load & Heat"))}</h3>
        <button type="button" class="btn xs primary" id="v63-rack-refresh">${esc(t("v70RackRefresh", "Recalculate"))}</button>
      </div>
      <div id="v63-rack-out" class="hint" style="font-size:11.5px">${esc(t("v70RackPowerHint", "Load per rack and per PDU feed, from the devices mounted in the Rack Elevation Designer. Temperatures appear only for devices with a measured value."))}</div>
    `;
    const subtabs = view.querySelector(".v24-rack-subtabs, #v24-rack-subtabs");
    if (subtabs && subtabs.parentNode === view) subtabs.insertAdjacentElement("afterend", bar);
    else view.prepend(bar);
    const load = async () => {
      try {
        const r = await fetchJson("/api/v63/rack/thermal-power");
        const rks = r.racks || [];
        bar.querySelector("#v63-rack-out").innerHTML = rks.map((rk) => {
          const cls = rk.overload_status === "critical" ? "err" : rk.overload_status === "warn" ? "warn" : "ok";
          return `<div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-top:4px">
            <strong>${esc(rk.name)}</strong>
            <span class="badge ${cls}">${rk.total_watts}W / ${rk.budget_watts}W (${rk.load_pct}%)</span>
            <span class="badge">${rk.total_amps}A / ${rk.circuit_amps}A @ ${rk.voltage}V</span>
            ${["pdu-a", "pdu-b"].map((f) => { const fd = (rk.feeds || {})[f]; if (!fd || (!fd.watts && f === "pdu-b")) return ""; const fc = fd.load_pct >= 95 ? "err" : fd.load_pct >= 80 ? "warn" : ""; return `<span class="badge ${fc}" title="${esc(t("v70RackFeedTip", "Each PDU is assumed to be on its own circuit of the size above. Dual-PSU devices count half on each feed."))}">${f === "pdu-a" ? "PDU-A" : "PDU-B"}: ${fd.amps}A (${fd.load_pct}%)</span>`; }).join("")}
            <span class="badge" title="${esc(t("v70RackHeatTip", "Heat the rack gives off: every watt of power becomes 3.412 BTU/h of heat."))}">${esc(t("v70RackHeat", "Heat"))}: ${Number(rk.heat_btu_h || 0).toLocaleString()} BTU/h</span>
            ${rk.max_temp_c != null ? `<span class="badge ${rk.max_temp_c >= 48 ? "err" : rk.max_temp_c >= 38 ? "warn" : ""}">${esc(t("v70RackMaxTemp", "Highest measured"))}: ${rk.max_temp_c}°C</span>` : `<span class="hint" style="font-size:11px" title="${esc(t("v70RackNoTempTip", "Add inlet_temp_c / exhaust_temp_c to a device's metadata on the map (for example from SNMP or Home Assistant) to show temperatures here."))}">${esc(t("v70RackNoTemp", "No temperature sensors"))}</span>`}
            <span class="hint" style="font-size:11px">${rk.slots?.length || 0} ${esc(t("v63RackDevCount", "rack device(s)"))}</span>
          </div>`;
        }).join("") || esc(t("v63RackNone", "No rack devices found."));
      } catch (e) { bar.querySelector("#v63-rack-out").textContent = e.message; }
    };
    bar.querySelector("#v63-rack-refresh")?.addEventListener("click", load);
    window.addEventListener("lanmap:racks-saved", load);
    load();
  }

  // ── 20.20 WireGuard & Tailscale Mesh Overlay + 20.23 Spotlight Tour ───────
  function mountMapV63Controls() {
    const toolbar = document.querySelector(".toolbar-right") || document.querySelector(".top-actions");
    if (!toolbar) return;

    if (!document.getElementById("v63-btn-mesh")) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.id = "v63-btn-mesh";
      btn.className = "btn xs";
      btn.title = "WireGuard & Tailscale Mesh Overlay";
      btn.innerHTML = `${ico("shield", 13)} Mesh`;
      toolbar.prepend(btn);
      btn.addEventListener("click", openMeshOverlayModal);
    }

  }

  async function openMeshOverlayModal() {
    const wrap = document.createElement("div");
    wrap.style.cssText = "min-width:340px;max-width:560px";
    wrap.innerHTML = `
      <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px">
        <input id="v63-m-lbl" placeholder="Peer Label (e.g. Branch-WG)" style="flex:1;min-width:120px" />
        <input id="v63-m-ip" placeholder="100.64.0.10 or 10.8.0.2" style="width:140px;font-family:monospace" />
        <select id="v63-m-type" class="btn xs"><option value="wireguard">WireGuard</option><option value="tailscale">Tailscale</option></select>
        <button type="button" class="btn xs primary" id="v63-m-add">Add Peer</button>
      </div>
      <div id="v63-m-list" class="hint" style="font-size:12px">Loading encrypted mesh peers...</div>
    `;
    window.LanMapUI?.openModal?.({ title: "WireGuard & Tailscale Mesh Overlay", content: wrap });
    const refresh = async () => {
      try {
        const r = await fetchJson("/api/v63/mesh/overlay");
        wrap.querySelector("#v63-m-list").innerHTML = (r.peers || []).length
          ? r.peers.map((p) => `<div style="display:flex;justify-content:space-between;align-items:center;padding:5px 0;border-bottom:1px solid var(--border)">
              <span><span class="badge">${esc(p.mesh_type)}</span> <strong>${esc(p.label)}</strong> <code>${esc(p.mesh_ip)}</code></span>
              ${p.auto ? `<span class="hint">Auto</span>` : `<button type="button" class="btn xs" data-del="${esc(p.id)}">Remove</button>`}
            </div>`).join("") + `<div class="hint" style="margin-top:6px">Active encrypted mesh tunnels: <strong>${(r.tunnels || []).length}</strong></div>`
          : "No WireGuard or Tailscale peers discovered yet. Add a peer above or enroll a 100.64.0.0/10 node.";
        wrap.querySelectorAll("[data-del]").forEach((b) => b.addEventListener("click", async () => {
          await fetchJson("/api/v63/mesh/peer/delete", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: b.dataset.del }) });
          refresh();
        }));
      } catch (e) { wrap.querySelector("#v63-m-list").textContent = e.message; }
    };
    wrap.querySelector("#v63-m-add")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v63/mesh/peer/save", {
          method: "POST", headers: authHeaders(),
          body: JSON.stringify({ label: wrap.querySelector("#v63-m-lbl")?.value, mesh_ip: wrap.querySelector("#v63-m-ip")?.value, mesh_type: wrap.querySelector("#v63-m-type")?.value }),
        });
        refresh();
      } catch (e) { toast(e.message); }
    });
    refresh();
  }

  // ── 20.21 Custom Drag-and-Drop Dashboard Builder (Settings → Appearance) ──
  function renderCustomDashboardBuilder() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid || document.getElementById("v63-dash-builder")) return;
    const card = document.createElement("div");
    card.id = "v63-dash-builder";
    card.className = "settings-card";
    card.dataset.v26Cat = "customization";
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>${ico("grid", 15)} ${esc(t("v63DashTitle", "Custom Drag-and-Drop Dashboard Builder"))}</h3>
        <div style="display:flex;gap:6px;flex-wrap:wrap">
          <input id="v63-db-name" type="text" value="Executive Z9 Board" style="width:170px" />
          <button type="button" class="btn xs primary" id="v63-db-save">${esc(t("v63DashSaveBtn", "Save Dashboard"))}</button>
        </div>
      </div>
      <div class="v26-links-row" style="font-size:11px;margin-bottom:8px;color:var(--muted)">
        Links: <a href="#stats" class="badge" onclick="document.getElementById('tab-stats')?.click();return false">Stats ↗</a>
      </div>
      <div id="v63-db-widgets" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:8px"></div>
      <div id="v63-db-msg" class="hint" style="font-size:11px;margin-top:6px">${esc(t("v63DashHint", "Drag widgets to reorder your custom NOC dashboard."))}</div>
    `;
    grid.appendChild(card);

    let widgets = [
      { type: "kpi_uptime", title: "Fleet Uptime & Online KPI" },
      { type: "rmm_patch_ring", title: "RMM Patch Compliance Ring" },
      { type: "open_tickets", title: "Open Tickets & SLA Queue" },
      { type: "finops_savings", title: "FinOps Idle VM Savings Radar" },
    ];
    let dragIdx = -1;
    const draw = () => {
      const box = card.querySelector("#v63-db-widgets");
      box.innerHTML = widgets.map((w, i) => `
        <div draggable="true" data-widx="${i}" style="padding:10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);cursor:grab;display:flex;justify-content:space-between;align-items:center">
          <span style="font-size:12px;font-weight:600">${ico("menu", 12)} ${esc(w.title)}</span>
          <button type="button" class="btn xs" data-rm="${i}" title="Remove">×</button>
        </div>
      `).join("");
      box.querySelectorAll("[data-widx]").forEach((el) => {
        el.addEventListener("dragstart", () => { dragIdx = Number(el.dataset.widx); });
        el.addEventListener("dragover", (ev) => ev.preventDefault());
        el.addEventListener("drop", (ev) => {
          ev.preventDefault();
          const to = Number(el.dataset.widx);
          if (dragIdx >= 0 && dragIdx !== to) {
            const [moved] = widgets.splice(dragIdx, 1);
            widgets.splice(to, 0, moved);
            draw();
          }
          dragIdx = -1;
        });
      });
      box.querySelectorAll("[data-rm]").forEach((b) => b.addEventListener("click", () => {
        widgets.splice(Number(b.dataset.rm), 1);
        draw();
      }));
    };
    draw();
    card.querySelector("#v63-db-save")?.addEventListener("click", async () => {
      try {
        const r = await fetchJson("/api/v63/dashboards/save", {
          method: "POST", headers: authHeaders(),
          body: JSON.stringify({ name: card.querySelector("#v63-db-name")?.value || "Custom NOC", widgets }),
        });
        card.querySelector("#v63-db-msg").innerHTML = `Saved <strong>${esc(r.dashboard?.name)}</strong> · Share URL: <code>/?dashboard=${esc(r.dashboard?.id)}</code>`;
        toast("Custom dashboard saved");
      } catch (e) { toast(e.message); }
    });
  }

  // ── 20.16 Session Replay & 20.25 Manual Merge buttons (RMM tab) ───────────
  function mountRmmV63Buttons() {
    const rmm = document.getElementById("rmm-view");
    if (!rmm || document.getElementById("v63-rmm-bar")) return;
    const bar = document.createElement("div");
    bar.id = "v63-rmm-bar";
    bar.style.cssText = "display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:0 0 10px;padding:8px 12px;border:1px solid var(--border);border-radius:10px;background:var(--panel2)";
    bar.innerHTML = `
      <span style="font-size:12px;font-weight:700;margin-right:auto">${ico("shield", 14)} Enterprise RMM Operations</span>
      <button type="button" class="btn xs" id="v63-btn-replays">${ico("play", 12)} ${esc(t("v68LogBtn", "Session log & recordings"))}</button>
      <button type="button" class="btn xs" id="v63-btn-merge">${ico("link", 12)} Merge / Link Endpoints</button>
    `;
    rmm.prepend(bar);
    bar.querySelector("#v63-btn-replays")?.addEventListener("click", () => openSessionReplaysModal());
    bar.querySelector("#v63-btn-merge")?.addEventListener("click", openRmmMergeModal);

    // Render "Probe Only" box in RMM view for standalone Remote Probes (non-RMM)
    fetchJson("/api/v52/probe/list").then((r) => {
      const probes = Array.isArray(r.probes) ? r.probes : [];
      if (!probes.length || document.getElementById("v63-probe-only-box")) return;
      const pbox = document.createElement("div");
      pbox.id = "v63-probe-only-box";
      pbox.className = "settings-card";
      pbox.style.cssText = "margin:0 0 10px;padding:10px 14px";
      pbox.innerHTML = `
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:6px">
          <strong style="font-size:12.5px;display:inline-flex;align-items:center;gap:6px">${ico("radio", 14)} ${esc(t("v63ProbeOnlyTitle", "Standalone Network Probes"))} <span class="badge">${esc(t("v63ProbeOnlyBadge", "Probe Only"))}</span></strong>
          <span class="hint" style="font-size:11px;margin:0">${probes.length} probe(s) — network discovery only (no RMM endpoint control)</span>
        </div>
        <div style="display:flex;flex-wrap:wrap;gap:8px">
          ${probes.map((p) => `<div style="padding:6px 10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);font-size:12px;display:inline-flex;align-items:center;gap:6px">
            <strong>${esc(p.name || p.hostname || p.id)}</strong>
            <span class="badge">Probe Only</span>
            ${p.site ? `<span class="hint" style="font-size:11px;margin:0">${esc(p.site)}</span>` : ""}
          </div>`).join("")}
        </div>
      `;
      bar.insertAdjacentElement("afterend", pbox);
    }).catch(() => {});
  }

  // Session log: Web Terminal recordings (playback), manual script runs and Remote Desktop access.
  async function openSessionReplaysModal(opts = {}) {
    const hdrs = () => {
      const h = authHeaders();
      try { h["X-LanMap-Rmm-Group"] = localStorage.getItem("lanmap_rmm_ugrp_v1") || "ugrp_admins"; } catch (_) {}
      return h;
    };
    const kindLbl = { pty: t("v56PtyTitle", "Web Terminal"), script: t("v68LogScripts", "Scripts"), rd: t("v68LogRd", "Remote Desktop"), files: t("v69FmTitle", "Files") };
    const statusCls = (st) => (/completed|ended|active/.test(st) ? "ok" : (/failed|denied|timed_out|locked/.test(st) ? "err" : "warn"));
    const fmtDur = (sec) => {
      if (sec == null) return "";
      const n = Math.round(Number(sec));
      return n >= 3600 ? `${Math.floor(n / 3600)} h ${Math.round((n % 3600) / 60)} min` : (n >= 60 ? `${Math.floor(n / 60)} min ${n % 60} s` : `${n} s`);
    };
    const fmtTs = (iso) => (window.LanMapI18n?.formatTs?.(iso, { seconds: true }) ?? String(iso || "").replace("T", " ").replace("Z", "").slice(0, 19));
    const state = { kind: opts.kind || "", q: "", page: 1, agentId: opts.agentId || "" };
    let player = null;

    const wrap = document.createElement("div");
    wrap.style.cssText = "width:100%;max-width:860px;min-width:0;box-sizing:border-box;white-space:normal";
    wrap.innerHTML = `
      <p class="hint" style="font-size:12px;margin:0 0 8px">${esc(t("v68LogIntro", "Who did what on which endpoint: Web Terminal sessions are recorded and can be played back, manual script runs are kept with their output, and Remote Desktop access is logged with user, time and duration."))}</p>
      <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-bottom:8px">
        ${[["", t("v68LogAll", "All")], ["pty", kindLbl.pty], ["script", kindLbl.script], ["rd", kindLbl.rd], ["files", kindLbl.files]].map(([k, l]) => `<button type="button" class="btn xs" data-kind="${k}">${esc(l)}</button>`).join("")}
        <input type="search" id="v68-log-q" placeholder="${esc(t("v68LogSearch", "Search host, user, script…"))}" style="flex:1;min-width:160px" />
      </div>
      <div id="v68-log-list" class="hint" style="white-space:normal;margin:0">${esc(t("v68LogLoading", "Loading…"))}</div>
      <div id="v68-log-detail" style="display:none;white-space:normal"></div>`;
    window.LanMapUI?.openModal?.({ title: t("v68LogTitle", "Session log & recordings"), content: wrap });
    const listEl = wrap.querySelector("#v68-log-list");
    const detEl = wrap.querySelector("#v68-log-detail");

    const stopPlayer = () => { if (player) { player.stop(); player = null; } };

    async function loadList() {
      stopPlayer();
      detEl.style.display = "none";
      listEl.style.display = "";
      wrap.querySelectorAll("[data-kind]").forEach((b) => b.classList.toggle("primary", b.dataset.kind === state.kind));
      let r;
      try {
        const qs = new URLSearchParams({ kind: state.kind, q: state.q, page: String(state.page), per_page: "15", agent_id: state.agentId });
        r = await fetchJson(`/api/v56/rmm-agent/session-log?${qs}`, { headers: hdrs() });
      } catch (e) { listEl.textContent = e.message; return; }
      if (!r.total) { listEl.innerHTML = `<div class="hint" style="padding:10px 0">${esc(t("v68LogEmpty", "Nothing logged yet. Web Terminal sessions, manual script runs and Remote Desktop sessions appear here."))}</div>`; return; }
      listEl.innerHTML = r.entries.map((e) => `
        <button type="button" data-entry="${esc(e.id)}" style="display:flex;flex-wrap:wrap;justify-content:space-between;gap:4px 10px;align-items:center;width:100%;height:auto;min-height:0;line-height:1.35;margin:0;text-align:left;padding:7px 8px;border:0;border-bottom:1px solid var(--border);border-radius:0;background:transparent;color:inherit;cursor:pointer;font-size:12px;box-shadow:none">
          <span style="display:flex;flex-wrap:wrap;gap:6px;align-items:center">
            <span class="badge" style="font-size:10px">${esc(kindLbl[e.kind] || e.kind)}</span>
            <strong>${esc(e.hostname || e.agent_id)}</strong>
            <span>${esc(e.operator || "")}</span>
            ${e.kind === "script" ? `<span class="hint" style="margin:0">${esc(e.script_name || "")}</span>` : ""}
            ${e.kind === "rd" && e.reason ? `<span class="hint" style="margin:0">${esc(e.reason)}</span>` : ""}
            <span class="v24-pill ${statusCls(e.status || "")}" style="font-size:10px">${esc(e.status || "")}</span>
            ${e.has_recording ? `<span class="badge" style="font-size:10px">${ico("play", 10)} ${esc(t("v68LogRecording", "recording"))}</span>` : ""}
            ${e.has_summary ? `<span class="badge" style="font-size:10px">${esc(t("v68AiSumBadge", "AI summary"))}</span>` : ""}
          </span>
          <span class="hint" style="margin:0;font-size:11px;white-space:nowrap">${esc(fmtTs(e.started_at))}${e.duration_sec != null ? ` · ${esc(fmtDur(e.duration_sec))}` : ""}</span>
        </button>`).join("") + (r.pages > 1 ? `
        <div style="display:flex;justify-content:center;align-items:center;gap:8px;margin-top:8px;font-size:12px">
          <button type="button" class="btn xs" data-pg="${r.page - 1}" ${r.page <= 1 ? "disabled" : ""}>‹ ${esc(t("v68HistNewer", "Newer"))}</button>
          <span class="hint" style="margin:0">${esc(t("v68HistPage", "Page {p} of {n}").replace("{p}", String(r.page)).replace("{n}", String(r.pages)))}</span>
          <button type="button" class="btn xs" data-pg="${r.page + 1}" ${r.page >= r.pages ? "disabled" : ""}>${esc(t("v68HistOlder", "Older"))} ›</button>
        </div>` : "");
      listEl.querySelectorAll("[data-pg]").forEach((b) => b.addEventListener("click", () => { state.page = Number(b.dataset.pg); loadList(); }));
      listEl.querySelectorAll("[data-entry]").forEach((b) => b.addEventListener("click", () => openEntry(b.dataset.entry)));
    }

    async function openEntry(id) {
      let r;
      try { r = await fetchJson(`/api/v56/rmm-agent/session-log/entry?id=${encodeURIComponent(id)}`, { headers: hdrs() }); }
      catch (e) { window.LanMapUI?.toast?.(e.message, "err"); return; }
      const e = r.entry;
      listEl.style.display = "none";
      detEl.style.display = "";
      const row = (k, v) => (v || v === 0) ? `<div><span class="hint" style="margin:0;display:inline-block;min-width:120px">${esc(k)}</span> ${esc(String(v))}</div>` : "";
      const meta = `
        <div style="display:grid;gap:3px;font-size:12px;margin-bottom:8px">
          ${row(t("v68LogEndpoint", "Endpoint"), e.hostname || e.agent_id)}
          ${row(t("v68LogUser", "User"), e.operator)}
          ${row(t("v68LogStarted", "Started"), fmtTs(e.started_at))}
          ${e.kind === "rd" ? row(t("v68LogConnected", "Connected"), fmtTs(e.connected_at)) : ""}
          ${row(t("v68LogEnded", "Ended"), fmtTs(e.ended_at))}
          ${row(t("v68LogDuration", "Duration"), fmtDur(e.duration_sec))}
          ${row(t("v68LogStatus", "Status"), e.status)}
          ${e.kind === "rd" ? row(t("v68LogReason", "Reason"), e.reason) : ""}
          ${e.kind === "rd" ? row(t("v68LogConsent", "User consent asked"), e.require_consent ? t("v68Yes", "yes") : t("v68No", "no (unattended)")) : ""}
          ${e.kind === "script" ? row(t("v68LogScript", "Script"), `${e.script_name || ""} (${e.shell || ""})`) : ""}
          ${e.kind === "script" && e.exit_code != null ? row(t("v68LogExit", "Exit code"), e.exit_code) : ""}
          ${e.kind === "pty" && e.commands != null ? row(t("v68LogCommands", "Commands typed"), e.commands) : ""}
          ${e.kind === "files" ? row(t("v69FmCopies", "Copied"), `⬆ ${e.uploads || 0} · ⬇ ${e.downloads || 0} · ${Math.round((e.bytes || 0) / 1024)} KB`) : ""}
        </div>`;
      const pre = (txt) => `<pre style="margin:4px 0 8px;padding:8px;border-radius:6px;background:var(--panel2);border:1px solid var(--border);overflow:auto;max-height:240px;font-size:11px;white-space:pre-wrap">${esc(txt)}</pre>`;
      let body = "";
      if (e.kind === "files") {
        body = (e.files || []).length ? `<strong style="font-size:12px">${esc(t("v69FmFileList", "Files copied"))}</strong>${pre(e.files.join("\n"))}` : "";
      } else if (e.kind === "script") {
        body = `<strong style="font-size:12px">${esc(t("v68LogScript", "Script"))}</strong>${pre(e.script || "")}`
          + ((e.stdout || e.stderr) ? `<strong style="font-size:12px">${esc(t("v68LogOutput", "Output"))}</strong>${pre((e.stdout || "") + (e.stderr ? `\n[stderr]\n${e.stderr}` : ""))}` : "");
      } else if (e.kind === "pty") {
        const rec = r.recording || [];
        body = rec.length ? `
          <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin-bottom:6px">
            <button type="button" class="btn xs primary" id="v68-pl-play">${ico("play", 11)} ${esc(t("v68PlPlay", "Play"))}</button>
            <select id="v68-pl-speed" class="btn xs"><option value="1">1×</option><option value="4" selected>4×</option><option value="16">16×</option></select>
            <input type="range" id="v68-pl-seek" min="0" max="1000" value="0" style="flex:1;min-width:120px" />
            <span class="hint" id="v68-pl-time" style="margin:0;font-size:11px"></span>
          </div>
          <div id="v68-pl-term" style="height:340px;background:#090d16;border-radius:8px;overflow:hidden"></div>
          ${rec.some((f) => f.i != null) ? `<details style="margin-top:8px;font-size:12px"><summary>${esc(t("v68LogCommands", "Commands typed"))}</summary>${pre(rec.filter((f) => f.i != null).map((f) => `[${fmtDur(f.t)}] ${f.i}`).join("\n"))}</details>` : ""}`
          : `<div class="hint">${esc(t("v68LogNoRecording", "No recording was kept for this session."))}</div>`;
      } else {
        body = `<div class="hint" style="font-size:11.5px">${esc(t("v68LogRdNote", "Remote Desktop screens are not recorded; this entry shows who connected, when and for how long."))}</div>`;
      }
      const canSum = e.kind === "script" || (e.kind === "pty" && (r.recording || []).length);
      const sumHtml = !canSum ? "" : `
        <div style="margin:0 0 10px;padding:8px 10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);font-size:12px">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
            <strong>${esc(t("v68AiSumTitle", "AI summary"))}</strong>
            <button type="button" class="btn xs ${e.ai_summary ? "" : "primary"}" id="v68-sum-btn">${esc(e.ai_summary ? t("v68AiSumRedo", "Write again") : t("v68AiSumBtn", "Summarise with AI"))}</button>
          </div>
          ${e.ai_summary ? `<div style="white-space:pre-wrap;margin-top:6px;line-height:1.45">${esc(e.ai_summary)}</div>
            <div class="hint" style="margin:4px 0 0;font-size:10.5px">${esc(t("v68AiSumMeta", "Written by {m} on {d} ({by}). AI summaries can be wrong: the recording is the record.").replace("{m}", e.ai_summary_model || "AI").replace("{d}", fmtTs(e.ai_summary_at)).replace("{by}", e.ai_summary_by || ""))}</div>`
            : `<div class="hint" style="margin:4px 0 0;font-size:11px">${esc(t("v68AiSumNone", "No summary yet. The transcript is sent to the AI server set in Settings › Local AI & Copilot."))}</div>`}
          <div class="hint" id="v68-sum-msg" style="margin:4px 0 0;font-size:11px"></div>
        </div>`;
      detEl.innerHTML = `<button type="button" class="btn xs" id="v68-log-back" style="margin-bottom:8px">‹ ${esc(t("v68LogBack", "Back to the list"))}</button>${meta}${sumHtml}${body}`;
      detEl.querySelector("#v68-log-back").addEventListener("click", loadList);
      detEl.querySelector("#v68-sum-btn")?.addEventListener("click", async (ev) => {
        const btn = ev.currentTarget;
        const msg = detEl.querySelector("#v68-sum-msg");
        btn.disabled = true;
        if (msg) msg.innerHTML = `<span class="v68-indet" style="display:inline-block;width:120px;vertical-align:middle"></span> ${esc(t("v68AiSumWorking", "Writing the summary… this can take a minute."))}`;
        try {
          await fetchJson("/api/v56/rmm-agent/session-log/summarize", { method: "POST", headers: { ...hdrs(), "Content-Type": "application/json" }, body: JSON.stringify({ id: e.id }) });
          stopPlayer();
          openEntry(e.id);
        } catch (err) {
          btn.disabled = false;
          if (msg) msg.textContent = "❌ " + err.message;
        }
      });
      if (e.kind === "pty" && (r.recording || []).length) player = makePlayer(r.recording);
    }

    function makePlayer(rec) {
      const host = detEl.querySelector("#v68-pl-term");
      const out = rec.filter((f) => f.o != null);
      const total = Math.max(0.1, ...rec.map((f) => Number(f.t) || 0));
      let term = null, idx = 0, pos = 0, timer = null, playing = false;
      const playBtn = detEl.querySelector("#v68-pl-play");
      const seek = detEl.querySelector("#v68-pl-seek");
      const timeEl = detEl.querySelector("#v68-pl-time");
      const reset = () => {
        try { term?.dispose(); } catch (_) {}
        host.innerHTML = "";
        term = window.LanMapTerm?.create(host, { onData: () => {} }) || null;
        try { term?.fit?.(); } catch (_) {}
        idx = 0;
      };
      const renderTo = (tPos) => {
        if (tPos < pos) reset();
        while (idx < out.length && Number(out[idx].t) <= tPos) { term?.write(out[idx].o); idx += 1; }
        pos = tPos;
        seek.value = String(Math.round((pos / total) * 1000));
        timeEl.textContent = `${fmtDur(pos)} / ${fmtDur(total)}`;
      };
      const pause = () => { playing = false; clearInterval(timer); timer = null; playBtn.innerHTML = `${ico("play", 11)} ${esc(t("v68PlPlay", "Play"))}`; };
      const play = () => {
        if (pos >= total) renderTo(0);
        playing = true;
        playBtn.textContent = t("v68PlPause", "Pause");
        let last = performance.now();
        timer = setInterval(() => {
          const now = performance.now();
          const sp = Number(detEl.querySelector("#v68-pl-speed")?.value || 4);
          renderTo(Math.min(total, pos + ((now - last) / 1000) * sp));
          last = now;
          if (pos >= total) pause();
        }, 50);
      };
      playBtn.addEventListener("click", () => (playing ? pause() : play()));
      seek.addEventListener("input", () => { pause(); renderTo((Number(seek.value) / 1000) * total); });
      reset();
      // Let the terminal take its size first, then show the start of the session.
      requestAnimationFrame(() => { try { term?.fit?.(); } catch (_) {} idx = 0; pos = 0; renderTo(0); });
      return { stop: () => { pause(); try { term?.dispose(); } catch (_) {} } };
    }

    wrap.querySelectorAll("[data-kind]").forEach((b) => b.addEventListener("click", () => { state.kind = b.dataset.kind; state.page = 1; loadList(); }));
    let qTimer = null;
    wrap.querySelector("#v68-log-q").addEventListener("input", (ev) => {
      clearTimeout(qTimer);
      qTimer = setTimeout(() => { state.q = ev.target.value; state.page = 1; loadList(); }, 250);
    });
    loadList();
  }

  async function openRmmMergeModal() {
    const wrap = document.createElement("div");
    wrap.style.cssText = "min-width:340px;max-width:620px";
    const pickerHtml = (key, label, ph) => `
      <div data-pick="${key}" style="display:flex;flex-direction:column;gap:4px">
        <label style="font-size:12px;font-weight:600">${esc(label)}</label>
        <div class="v68-pick-sel" style="display:none;align-items:center;justify-content:space-between;gap:8px;padding:6px 10px;border:1px solid var(--accent,#3b82f6);border-radius:8px;font-size:12px"></div>
        <input type="search" class="v68-pick-q" placeholder="${esc(ph)}" autocomplete="off" />
        <div class="v68-pick-list" style="max-height:170px;overflow:auto;border:1px solid var(--border);border-radius:8px;display:none"></div>
      </div>`;
    wrap.innerHTML = `
      <p class="hint" style="font-size:12px;margin:0 0 10px">${esc(t("v68MgIntro", "Combine a re-enrolled endpoint with its old record, or link an endpoint to a device on the LAN map. Search by hostname, IP address, MAC address, customer or ID."))}</p>
      <div style="display:grid;gap:12px;margin-bottom:10px">
        ${pickerHtml("prim", t("v68MgPrimary", "Endpoint to keep"), t("v68MgSearchAgents", "Search endpoints…"))}
        ${pickerHtml("dup", t("v68MgDuplicate", "Duplicate endpoint to retire (optional)"), t("v68MgSearchAgents", "Search endpoints…"))}
        ${pickerHtml("node", t("v68MgNode", "LAN map device to link (optional)"), t("v68MgSearchDevices", "Search devices…"))}
      </div>
      <button type="button" class="btn xs primary" id="v63-mg-go" disabled>${esc(t("v68MgGo", "Merge / Link"))}</button>
      <div id="v63-mg-out" class="hint" style="font-size:11.5px;margin-top:8px"></div>
    `;
    window.LanMapUI?.openModal?.({ title: t("v68MgTitle", "Merge or link endpoints"), content: wrap });

    let agents = [];
    let nodes = [];
    try { agents = (await fetchJson("/api/v56/rmm-agent/list")).agents || []; } catch (_) {}
    try { nodes = ((await fetchJson("/api/topology")).nodes || []).filter((n) => n && n.id); } catch (_) {}
    const sel = { prim: null, dup: null, node: null };
    const norm = (v) => String(v ?? "").toLowerCase();
    const macN = (v) => norm(v).replace(/[^0-9a-f]/g, "");
    const agentText = (a) => [a.hostname, a.ip, a.agent_id, a.customer_name, a.customer_id, a.site, a.os, a.serial, a.manufacturer, a.model, a.form_factor].map(norm).join(" ");
    const nodeText = (n) => [n.label, n.name, n.hostname, n.ip, n.mac, n.id, n.type, n.vendor].map(norm).join(" ");
    const nodeIps = (n) => [n.ip, ...(Array.isArray(n.ips) ? n.ips : [])].map(norm).filter(Boolean);
    // Likely matches for the chosen primary endpoint come first.
    const dupHint = (a) => sel.prim && a.agent_id !== sel.prim.agent_id && norm(a.hostname) && norm(a.hostname) === norm(sel.prim.hostname);
    const nodeHint = (n) => {
      const p = sel.prim;
      if (!p) return false;
      const host = norm(p.hostname);
      return (p.ip && nodeIps(n).includes(norm(p.ip)))
        || (host && (norm(n.hostname) === host || norm(n.label) === host || norm(n.name) === host))
        || (p.mac && macN(n.mac) && macN(n.mac) === macN(p.mac));
    };
    const agentRow = (a) => `<strong>${esc(a.hostname || a.agent_id)}</strong> <span class="hint" style="margin:0">${esc([a.ip, a.customer_name || a.site, a.os].filter(Boolean).join(" · "))}</span>
      <span class="badge" style="font-size:10px">${a.online ? esc(t("v68MgOnline", "online")) : esc(t("v68MgOffline", "offline"))}</span>
      <code style="font-size:10px;opacity:.7">${esc(a.agent_id)}</code>`;
    const nodeRow = (n) => `<strong>${esc(n.label || n.name || n.id)}</strong> <span class="hint" style="margin:0">${esc([n.ip, n.mac, n.type].filter(Boolean).join(" · "))}</span>
      <code style="font-size:10px;opacity:.7">${esc(n.id)}</code>`;
    const cfg = {
      prim: { items: () => agents, text: agentText, row: agentRow, key: (a) => a.agent_id, hint: () => false },
      dup: { items: () => agents.filter((a) => !sel.prim || a.agent_id !== sel.prim.agent_id), text: agentText, row: agentRow, key: (a) => a.agent_id, hint: dupHint },
      node: { items: () => nodes, text: nodeText, row: nodeRow, key: (n) => n.id, hint: nodeHint },
    };
    const syncGo = () => {
      const go = wrap.querySelector("#v63-mg-go");
      if (go) go.disabled = !(sel.prim && (sel.dup || sel.node));
    };
    const renderList = (k) => {
      const box = wrap.querySelector(`[data-pick="${k}"]`);
      const c = cfg[k];
      const q = norm(box.querySelector(".v68-pick-q").value).trim();
      const terms = q.split(/\s+/).filter(Boolean);
      let items = c.items().filter((it) => { const tx = c.text(it); return terms.every((w) => tx.includes(w)); });
      items.sort((x, y) => Number(c.hint(y)) - Number(c.hint(x)));
      const list = box.querySelector(".v68-pick-list");
      const show = !sel[k] && (q || items.some(c.hint) || document.activeElement === box.querySelector(".v68-pick-q"));
      list.style.display = show ? "block" : "none";
      if (!show) return;
      list.innerHTML = items.length
        ? items.slice(0, 50).map((it, i) => `<button type="button" data-i="${i}" style="display:flex;flex-wrap:wrap;gap:6px;align-items:center;width:100%;text-align:left;padding:6px 10px;border:0;border-bottom:1px solid var(--border);background:${c.hint(it) ? "var(--panel2)" : "transparent"};color:inherit;cursor:pointer;font-size:12px">${c.hint(it) ? `<span class="badge" style="font-size:10px">${esc(t("v68MgSuggested", "likely match"))}</span>` : ""}${c.row(it)}</button>`).join("")
          + (items.length > 50 ? `<div class="hint" style="padding:6px 10px;margin:0">${esc(t("v68MgMore", "{n} more: refine the search").replace("{n}", String(items.length - 50)))}</div>` : "")
        : `<div class="hint" style="padding:8px 10px;margin:0">${esc(t("v68MgNone", "Nothing matches."))}</div>`;
      list.querySelectorAll("[data-i]").forEach((btn) => btn.addEventListener("click", () => choose(k, items[Number(btn.dataset.i)])));
    };
    const choose = (k, it) => {
      sel[k] = it;
      const box = wrap.querySelector(`[data-pick="${k}"]`);
      const chip = box.querySelector(".v68-pick-sel");
      const q = box.querySelector(".v68-pick-q");
      if (it) {
        chip.innerHTML = `<span style="display:flex;flex-wrap:wrap;gap:6px;align-items:center">${cfg[k].row(it)}</span><button type="button" class="btn xs">${esc(t("v68MgChange", "Change"))}</button>`;
        chip.style.display = "flex";
        q.style.display = "none";
        chip.querySelector("button").addEventListener("click", () => { choose(k, null); q.focus(); });
      } else {
        chip.style.display = "none";
        q.style.display = "";
      }
      if (k === "prim") {
        if (sel.dup && it && sel.dup.agent_id === it.agent_id) choose("dup", null);
        renderList("dup");
        renderList("node");
      }
      renderList(k);
      syncGo();
    };
    ["prim", "dup", "node"].forEach((k) => {
      const q = wrap.querySelector(`[data-pick="${k}"] .v68-pick-q`);
      q.addEventListener("input", () => renderList(k));
      q.addEventListener("focus", () => renderList(k));
    });
    if (!agents.length) wrap.querySelector("#v63-mg-out").textContent = t("v68MgNoAgents", "No RMM endpoints found.");

    wrap.querySelector("#v63-mg-go")?.addEventListener("click", async () => {
      const go = wrap.querySelector("#v63-mg-go");
      const what = [sel.dup ? `${t("v68MgRetire", "retire")} ${sel.dup.hostname || sel.dup.agent_id}` : "", sel.node ? `${t("v68MgLinkTo", "link to")} ${sel.node.label || sel.node.id}` : ""].filter(Boolean).join(", ");
      const ok = window.LanMapUI?.confirm ? await window.LanMapUI.confirm(`${sel.prim.hostname || sel.prim.agent_id}: ${what}?`) : window.confirm(`${sel.prim.hostname || sel.prim.agent_id}: ${what}?`);
      if (!ok) return;
      go.disabled = true;
      try {
        const r = await fetchJson("/api/v63/rmm/merge", {
          method: "POST", headers: authHeaders(),
          body: JSON.stringify({
            primary_agent_id: sel.prim.agent_id,
            duplicate_agent_id: sel.dup?.agent_id || "",
            topology_node_id: sel.node?.id || "",
            topology_node_label: sel.node ? (sel.node.label || sel.node.name || "") : "",
          }),
        });
        wrap.querySelector("#v63-mg-out").innerHTML = `${esc(t("v68MgDone", "Done."))} <code>${esc(r.merge?.merge_id || "")}</code>`;
        toast(t("v68MgDone", "Done."));
      } catch (e) {
        wrap.querySelector("#v63-mg-out").textContent = e.message;
        go.disabled = false;
      }
    });
  }

  // ── 20.28 MSP Command Dashboard Expansion ─────────────────────────────────
  function enhanceMspDashboard() {
    const view = document.getElementById("msp-dashboard-view");
    if (!view || document.getElementById("v63-msp-exp")) return;
    const sec = document.createElement("div");
    sec.id = "v63-msp-exp";
    sec.className = "stats-chart-card";
    sec.style.marginTop = "14px";
    sec.innerHTML = `
      <div class="settings-card-head">
        <h3>${ico("activity", 15)} SLA Targets, Compliance Trend &amp; Inline Ticket Triage</h3>
        <button type="button" class="btn xs primary" id="v63-msp-pdf">${ico("printer", 12)} Executive Print-PDF</button>
      </div>
      <div id="v63-msp-exp-body" class="hint" style="font-size:12px">Loading expanded MSP telemetry...</div>
    `;
    view.appendChild(sec);
    sec.querySelector("#v63-msp-pdf")?.addEventListener("click", () => window.print());
    fetchJson("/api/v63/msp/expanded").then((r) => {
      const spark = (r.compliance_sparkline || []).map((v) => `<span class="badge">${v}%</span>`).join(" ");
      sec.querySelector("#v63-msp-exp-body").innerHTML = `
        <div style="margin-bottom:8px"><strong>7-Period Patch Compliance Trend:</strong> ${spark}</div>
        <div style="margin-bottom:8px"><strong>Contract Renewals (&lt;60d):</strong> ${(r.renewals_soon || []).length || "None upcoming"}</div>
        <div><strong>Open Ticket Triage Queue:</strong> ${(r.open_tickets_queue || []).length} open ticket(s)</div>
      `;
    }).catch(() => {});
  }

  window.LanMapV63 = Object.assign(window.LanMapV63 || {}, {
    openSessionReplaysModal,
    openRmmMergeModal,
  });

  function init() {
    mountMapV63Controls();
    document.getElementById("tab-audit")?.addEventListener("click", () => setTimeout(renderAuditV63Cards, 180));
    document.getElementById("tab-rack")?.addEventListener("click", () => setTimeout(renderRackThermalBar, 180));
    renderCustomDashboardBuilder();
    document.getElementById("tab-settings")?.addEventListener("click", () => setTimeout(renderCustomDashboardBuilder, 180));
    document.getElementById("tab-msp")?.addEventListener("click", () => setTimeout(enhanceMspDashboard, 250));
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(init, 300));
  else setTimeout(init, 300);
})();;
