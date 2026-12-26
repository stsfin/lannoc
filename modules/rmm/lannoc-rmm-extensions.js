/* ═══ formerly lannoc-v59.js ═══ */
/* Z9 Control Center v5.9 — Phase 19.2-19.8 UI + Dynamic Stats/Audit Header & Card Visibility
 * - Dynamic Stats & Audit Card Visibility (Header button + Settings -> Appearance card)
 * - Matching Audit Header Bar (Columns, Customize Cards, Reset Layout)
 * - 19.2 Agent or network probe: the guide (no agent scans its network yet)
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
    if (window.ensureRmmStepUp && !(await window.ensureRmmStepUp(label, url))) return null;
    const tok = window.getRmmStepUpToken?.() || "";
    return fetchJson(url, { method: "POST", headers: { ...(window.LanMapCore?.rmmHeaders || authHeaders)(), ...(tok ? { "X-LanMap-StepUp-Token": tok } : {}) }, body: JSON.stringify(body) });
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
  const dnsblKind = (kind) => (kind === "domain" ? t("expDomain", "Domain") : kind === "mail" ? t("dnsblMail", "Mail server") : "WAN IP");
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
      const open = (d.results || []).some((r) => dnsblOpen(r));
      const badgeCol = (d.total_listed || 0) > 0 ? "#ef4444" : open || !(d.results || []).length ? "#f59e0b" : "#22c55e";
      const rows = (d.results || []).map((r) => `
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;padding:5px 0;border-bottom:1px solid var(--border);font-size:12px">
          <span><b>${esc(r.target)}</b> ${r.resolved_ip && r.resolved_ip !== r.target ? `<span class="hint">(${esc(r.resolved_ip)})</span>` : ""} <span class="badge" style="font-size:10px">${esc(dnsblKind(r.kind))}</span></span>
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
        <div style="display:grid;grid-template-columns:1fr 1fr auto;gap:6px;margin-bottom:6px">
          <input id="v59-dnsbl-doms" type="text" value="${esc(domStr)}" placeholder="${esc(t("v59DnsblDomPh", "Domains / mailhosts (e.g. mail.example.com, example.org)"))}" />
          <input id="v59-dnsbl-mxt" type="password" value="${cfg.mxtoolbox_configured ? "__KEEP__" : ""}" placeholder="${esc(t("v59DnsblMxtPh", "MXToolbox API Key (optional)"))}" />
          <button type="button" class="btn xs" id="v59-dnsbl-save">${esc(t("saveBtn", "Save"))}</button>
        </div>
        <div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:8px;font-size:12px">
          <label style="display:inline-flex;align-items:center;gap:6px">
            <span class="hint">${esc(t("dnsblSchedLabel", "Auto-check:"))}</span>
            <select id="v59-dnsbl-sched" style="width:auto;padding:2px 6px;font-size:12px">
              <option value="0" ${Number(cfg.schedule_hours || 0) === 0 ? "selected" : ""}>${esc(t("dnsblSchedManual", "Manual only"))}</option>
              <option value="1" ${Number(cfg.schedule_hours) === 1 ? "selected" : ""}>${esc(t("dnsblSched1h", "Every 1 hour"))}</option>
              <option value="6" ${Number(cfg.schedule_hours) === 6 ? "selected" : ""}>${esc(t("dnsblSched6h", "Every 6 hours"))}</option>
              <option value="12" ${Number(cfg.schedule_hours) === 12 ? "selected" : ""}>${esc(t("dnsblSched12h", "Every 12 hours"))}</option>
              <option value="24" ${Number(cfg.schedule_hours) === 24 ? "selected" : ""}>${esc(t("dnsblSched24h", "Every 24 hours"))}</option>
            </select>
          </label>
          <label style="display:inline-flex;align-items:center;gap:6px;cursor:pointer">
            <input id="v59-dnsbl-alert" type="checkbox" ${cfg.alert_on_listed !== false ? "checked" : ""} />
            <span>${esc(t("dnsblAlertOnListed", "Alert when listed"))}</span>
          </label>
        </div>
        <div>${rows}</div>
      `;
      const readDnsblPayload = () => ({
        domains: card.querySelector("#v59-dnsbl-doms")?.value || "",
        mxtoolbox_api_key: card.querySelector("#v59-dnsbl-mxt")?.value || "",
        schedule_hours: Number(card.querySelector("#v59-dnsbl-sched")?.value || 0),
        alert_on_listed: Boolean(card.querySelector("#v59-dnsbl-alert")?.checked),
      });
      card.querySelector("#v59-dnsbl-save")?.addEventListener("click", async () => {
        try {
          await fetchJson("/api/v59/dnsbl-audit/config", {
            method: "POST",
            headers: authHeaders(),
            body: JSON.stringify(readDnsblPayload()),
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
            body: JSON.stringify(readDnsblPayload()),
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
        fetchJson("/api/v59/dhcp-arp").catch((e) => ({ failed: e.message })),
        fetchJson("/api/v59/traps").catch((e) => ({ failed: e.message })),
        fetchJson("/api/v59/netflow/top-talkers?limit=8").catch(() => ({ running: false, talkers: [] })),
        fetchJson("/api/v59/vlan-audit?stale_days=30").catch((e) => ({ failed: e.message })),
      ]);
      const alertCnt = (dhcp.alert_count || 0) + (vlan.mismatch_count || 0);
      const failed = (o) => (o.failed ? `<div style="color:#f87171;margin-top:4px">⚠ ${esc(o.failed)}</div>` : "");
      const badgeCol = alertCnt > 0 || dhcp.failed || vlan.failed ? "#f59e0b" : "#22c55e";
      card.innerHTML = `
        <div class="settings-card-head" style="margin-bottom:6px">
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
            <h3 style="margin:0;display:inline-flex;align-items:center;gap:6px">${ico("activity", 15)} ${esc(t("v59NetIntelTitle", "Network Intelligence: DHCP/ARP, SNMP Traps, NetFlow & VLAN Audit"))}</h3>
            <span class="badge" style="color:${badgeCol};border-color:${badgeCol}">${alertCnt} ${esc(t("v59NiAlerts", "alerts"))} · ${vlan.unused_count || 0} ${esc(t("v59NiUnusedPorts", "unused ports"))}</span>
          </div>
          <div style="display:flex;gap:5px;flex-wrap:wrap">
            <button type="button" class="btn xs" id="v59-trap-toggle">${traps.running ? esc(t("v59StopTraps", "Stop Traps")) : esc(t("v59StartTraps", "Start Traps :1162").replace("1162", traps.port || 1162))}</button>
            <button type="button" class="btn xs" id="v59-nf-toggle">${nf.running ? esc(t("v59StopNetflow", "Stop NetFlow")) : esc(t("v59StartNetflow", "Start NetFlow :2055"))}</button>
            <button type="button" class="btn xs primary" id="v59-ni-refresh">${ico("refresh", 12)} ${esc(t("v61Refresh", "Refresh"))}</button>
          </div>
        </div>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:8px;font-size:11.5px">
          <div style="padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)">
            <b>${esc(t("v59NiDhcpTitle", "DHCP Pools & ARP Guard"))}</b>
            ${failed(dhcp)}
            <div class="hint" style="margin-top:4px">${(dhcp.pools || []).slice(0, 4).map((p) => `${esc(p.cidr)}: ${p.used}/${p.pool_size} (${p.utilization_pct}%)`).join("<br>") || (dhcp.failed ? "" : esc(t("v59NiNoSubnets", "No subnets detected")))}</div>
            ${dhcp.from_map && (dhcp.pools || []).length ? `<div class="hint" style="margin-top:3px">${esc(t("netPoolsFromMap", "Counted from the addresses on the map."))}</div>` : ""}
            ${(dhcp.alerts || []).slice(0, 3).map((a) => `<div style="color:#f87171;margin-top:3px">⚠ ${esc(errText(a, a.detail, "detail"))}${a.type === "arp_spoof_gateway"
              ? ` <button type="button" class="btn xs" data-gw-ip="${esc(a.detail_params.ip)}" data-gw-mac="${esc(a.detail_params.new)}">${esc(t("netGwAccept", "Accept the new address"))}</button>` : ""}</div>`).join("")}
          </div>
          <div style="padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)">
            <b>${esc(t("v59NiTrapsTitle", "SNMP Traps → Flows"))}</b>
            ${failed(traps)}
            <div class="hint" style="margin-top:4px">${esc(t("v59NiListener", "Listener"))}: <b>${esc(traps.running ? t("v59NiRunningOn", "Running (:{port})").replace("{port}", traps.port) : t("v59NiStopped", "Stopped"))}</b> · ${esc(t("v59NiTrapCount", "{n} traps").replace("{n}", traps.count || 0))}</div>
            ${(traps.traps || []).slice(0, 3).map((tr) => `<div style="margin-top:3px"><code>${esc(tr.source_ip)}</code> ${esc(tr.summary)}</div>`).join("")}
          </div>
          <div style="padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)">
            <b>${esc(t("v59NiNfTitle", "NetFlow / sFlow / IPFIX Top Talkers"))}</b>
            <div class="hint" style="margin-top:4px">${esc(t("v59NiCollector", "Collector"))}: <b>${esc(nf.running ? t("v59NiRunningOn", "Running (:{port})").replace("{port}", nf.port) : t("v59NiStopped", "Stopped"))}</b> · ${esc(t("v59NiFlowCount", "{n} flows").replace("{n}", nf.total_flows || 0))}</div>
            ${(nf.talkers || []).slice(0, 3).map((tk) => `<div style="margin-top:3px"><code>${esc(tk.src_ip)} → ${esc(tk.dst_ip)}:${tk.dst_port}</code> (${(tk.bytes / 1048576).toFixed(2)} MB)</div>`).join("")}
          </div>
          <div style="padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)">
            <b>${esc(t("v59NiVlanTitle", "VLAN & Unused Ports >30d"))}</b>
            ${failed(vlan)}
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
          await fetchJson("/api/v59/traps/control", { method: "POST", headers: authHeaders(), body: JSON.stringify({ action: traps.running ? "stop" : "start", port: traps.port }) });
          renderNetIntelAuditCard();
        } catch (e) { toast(e.message, "err"); }
      });
      card.querySelector("#v59-nf-toggle")?.addEventListener("click", async () => {
        try {
          await fetchJson("/api/v59/netflow/control", { method: "POST", headers: authHeaders(), body: JSON.stringify({ action: nf.running ? "stop" : "start", port: nf.port || 2055 }) });
          renderNetIntelAuditCard();
        } catch (e) { toast(e.message, "err"); }
      });
      applyCardVisibility();
    } catch (_) {}
  }

  // ── 3. Phase 19.2–19.7 Deep Endpoint Control & Fleet App Store Modal ──────
  async function openDeepControlModal(initialTab = "files", preselectAgentId = "") {
    let activeTab = initialTab;
    let agents = [];
    let groups = [];
    let loadErr = "";
    const failed = (e) => { loadErr = e.message; return {}; };
    const [ar, gr] = await Promise.all([
      fetchJson("/api/v56/rmm-agent/list", { headers: authHeaders() }).catch(failed),
      fetchJson("/api/v56/rmm-agent/groups", { headers: authHeaders() }).catch(failed),
    ]);
    agents = (ar.agents || []).filter((a) => !a.revoked);
    groups = gr.groups || [];
    let chosen = preselectAgentId; // the endpoint stays chosen from tab to tab
    let target = preselectAgentId || "__all__";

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
    const roleName = (r) => (r === "server" ? t("v75RoleServer", "Server") : t("v75RoleWorkstation", "Workstation"));
    const agentOpt = (a, sel) => { const id = a.agent_id || a.id; return `<option value="${esc(id)}" ${id === sel ? "selected" : ""}>${esc(a.hostname || id)} (${esc(a.os || "OS")} · ${esc(roleName(a.device_role))})</option>`; };
    const agentOf = (id) => agents.find((a) => (a.agent_id || a.id) === id);
    // The search leaves the chosen endpoint in the list: a click must not go to another one.
    const withChosen = (sel) => { const rows = filteredAgents(); const own = agentOf(sel); return own && !rows.includes(own) ? [own, ...rows] : rows; };
    const buildAgentOpts = () => withChosen(chosen).map((a) => agentOpt(a, chosen)).join("") || `<option value="">${esc(loadErr || t("v74DcNoAgents", "No agents"))}</option>`;
    const buildGroupTargetOpts = () => {
      const q = agentFilterQ.trim().toLowerCase();
      const fa = withChosen(target);
      const builtinGrps = [
        ["os:windows", t("v74DcGrpAllWindows", "Group: All Windows")],
        ["os:linux", t("v74DcGrpAllLinux", "Group: All Linux")],
        ["os:macos", t("dcGrpAllMacs", "Group: All macOS")],
        ["role:server", t("v74DcGrpAllServers", "Group: All Servers")],
        ["role:workstation", t("v74DcGrpAllWorkstations", "Group: All Workstations")],
      ].filter(([v, lbl]) => !q || v === target || lbl.toLowerCase().includes(q));
      const customGrps = groups.filter((g) => !q || target === `grp:${g.group_id || g.id}` || String(g.name || g.group_id || "").toLowerCase().includes(q));
      return [
        (!q || target === "__all__" ? `<option value="__all__">${esc(t("v74DcAllEnrolled", "All Enrolled Endpoints ({n})").replace("{n}", agents.length))}</option>` : ""),
        (builtinGrps.length || customGrps.length) ? `<optgroup label="${esc(t("v74DcGroupsOsFilters", "Groups & OS Filters"))}">${
          builtinGrps.map(([v, l]) => `<option value="${v}">${esc(l)}</option>`).join("") +
          customGrps.map((g) => `<option value="grp:${esc(g.group_id || g.id)}">${esc(t("v74DcGroupPrefix", "Group:"))} ${esc(g.name || g.group_id)}</option>`).join("")
        }</optgroup>` : "",
        fa.length ? `<optgroup label="${esc(t("v74DcSpecificEndpoint", "Specific Endpoint ({n})").replace("{n}", fa.length))}">${fa.map((a) => agentOpt(a, target)).join("")}</optgroup>` : "",
      ].filter(Boolean).join("") || `<option value="">${esc(t("v74DcNoMatchEndpoints", "No matching endpoints or groups"))}</option>`;
    };

    const agentSelect = (id) => `<select id="${id}" data-dc-agent style="min-width:220px">${buildAgentOpts()}</select>`;
    const statusLine = '<div class="hint" data-dc-status role="status" aria-live="polite" style="margin:0;font-size:12px;overflow-wrap:anywhere"></div>';

    // Sends a command to the chosen endpoint and waits until it has done it. Resolves to { output, sent }, else to null.
    const runOnAgent = async (box, url, body, label) => {
      const line = box.querySelector("[data-dc-status]");
      const say = (msg, bad) => {
        if (line) { line.textContent = msg; line.style.color = bad ? "var(--danger,#ef4444)" : ""; }
        if (bad && !line?.isConnected) toast(msg, "err"); // another tab is open by now
      };
      const EP = window.LanNocEpTools;
      const busy = [...box.querySelectorAll("button")].filter((b) => !b.disabled);
      busy.forEach((b) => { b.disabled = true; });
      try {
        const sent = await postConfirmed(url, body, label);
        if (!sent) return null;
        say(EP.stageText("queued"));
        const res = await EP.follow(sent.command?.agent_id || body.agent_id, sent.command_id, (s) => say(EP.stageText(s)));
        if (!res || !res.ok) { say(EP.failText(res), true); return null; }
        say(t("v87Done", "Done."));
        return { output: res.output, sent };
      } catch (e) {
        say(e.message, true);
        return null;
      } finally {
        busy.forEach((b) => { b.disabled = false; });
      }
    };

    const renderBody = async () => {
      const tab = activeTab;
      const box = bd.querySelector("#v59-dc-body");
      if (!box) return;
      bd.querySelectorAll("[data-v59-tab]").forEach((b) => b.classList.toggle("primary", b.dataset.v59Tab === tab));
      // What the tab needs first. null: it could not be loaded, or another tab was opened meanwhile.
      const load = async (url) => {
        try {
          const d = await fetchJson(url, { headers: authHeaders() });
          return tab === activeTab && box.isConnected ? d : null;
        } catch (e) {
          if (tab === activeTab) box.innerHTML = `<div class="hint" style="color:var(--danger,#ef4444)">${esc(e.message)}</div>`;
          return null;
        }
      };

      if (tab === "probe") {
        box.innerHTML = `
          <div class="settings-card" style="margin:0;gap:10px;font-size:12.5px">
            <h4 style="margin:0">${ico("radio", 14)} ${esc(t("v74DcProbeGuideTitle", "Probe vs. Server Agent Guide"))}</h4>
            <p style="margin:0">${esc(t("dcProbeNote", "The agent does not scan the network around it yet. To see the devices of another network, install a network probe there. One per network is enough."))}</p>
            <div><button type="button" class="btn xs primary" id="v59-pr-open">${esc(t("v58RmmOpenProbes", "Standalone Remote Probes ↗"))}</button></div>
          </div>
        `;
        box.querySelector("#v59-pr-open").addEventListener("click", () => {
          bd.remove();
          document.getElementById("tab-settings")?.click();
          setTimeout(() => {
            window._openSettingsCategory?.("discovery");
            setTimeout(() => document.getElementById("v54-remote-probes-card")?.scrollIntoView({ behavior: "smooth", block: "center" }), 120);
          }, 80);
        });
      } else if (tab === "files") {
        const startPath = () => (/^win/i.test(agentOf(chosen)?.os || "") ? "C:\\" : "/var/log");
        box.innerHTML = `
          <div class="settings-card" style="margin:0;gap:10px">
            <h4 style="margin:0">${ico("folder", 14)} ${esc(t("v59FilesTitle", "Remote File Browser & Transfer"))}</h4>
            <div style="display:flex;gap:8px;flex-wrap:wrap">
              ${agentSelect("v59-fl-agent")}
              <input id="v59-fl-path" type="text" value="${esc(startPath())}" placeholder="${esc(t("v74DcRemotePathPh", "Remote path (e.g. C:\\Logs or /var/log)"))}" style="flex:1;min-width:200px" />
              <button type="button" class="btn xs primary" id="v59-fl-ls">${esc(t("v74DcListDir", "List Directory"))}</button>
              <button type="button" class="btn xs" id="v59-fl-dl">${esc(t("v74DcDownloadFile", "Download File"))}</button>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
              <input id="v59-fl-up-file" type="file" style="font-size:12px" />
              <button type="button" class="btn xs" id="v59-fl-up">${esc(t("v74DcUploadRemote", "Upload to Remote Path"))}</button>
            </div>
            ${statusLine}
            <pre id="v59-fl-out" style="display:none;margin:0;max-height:300px;overflow:auto;font-size:11.5px;padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)"></pre>
            <div class="hint" style="font-size:12px">${esc(t("dcFilesHint", "The list or the file appears here once the endpoint has answered. Every step is also in its command history."))}</div>
          </div>
        `;
        const pathEl = box.querySelector("#v59-fl-path");
        const out = box.querySelector("#v59-fl-out");
        let typed = false;
        pathEl.addEventListener("input", () => { typed = true; });
        box.firstElementChild.addEventListener("dc-agent", () => { if (!typed) pathEl.value = startPath(); });
        const fileOp = (op, body) => { out.style.display = "none"; return runOnAgent(box, `/api/v59/files/${op}`, { agent_id: chosen, ...body }, t("v59FilesTitle", "Remote File Browser & Transfer")); };
        box.querySelector("#v59-fl-ls").addEventListener("click", async () => {
          const r = await fileOp("list", { path: pathEl.value });
          if (!r) return;
          out.textContent = r.output || t("dcFolderEmpty", "The folder is empty.");
          out.style.display = "";
        });
        box.querySelector("#v59-fl-dl").addEventListener("click", async () => {
          const path = pathEl.value;
          const r = await fileOp("download", { path });
          if (!r) return;
          const bytes = Uint8Array.from(atob(r.output.replace(/\s+/g, "")), (c) => c.charCodeAt(0));
          window.LanMapCore.saveFile(path.split(/[\\/]/).pop() || "file", new Blob([bytes]));
        });
        box.querySelector("#v59-fl-up").addEventListener("click", async () => {
          const f = box.querySelector("#v59-fl-up-file").files?.[0];
          if (!f) { toast(t("v74DcToastSelectFile", "Select a file first"), "warn"); return; }
          let bin = "";
          new Uint8Array(await f.arrayBuffer()).forEach((b) => { bin += String.fromCharCode(b); });
          fileOp("upload", { dest_path: pathEl.value, file_name: f.name, content_b64: btoa(bin) });
        });
      } else if (tab === "config") {
        const snaps = await load("/api/v59/config-snapshots");
        if (!snaps) return;
        const label = t("v59CfgTitle", "Remote Registry / Sysctl / /etc/ Config Editor");
        const snapState = (s) => (s.rolled_back ? t("v47StRolledBack", "Rolled Back") : s.state === "failed" ? t("v87StFailed", "Failed") : s.state === "queued" ? t("v68OpWaiting", "Queued: waiting for the endpoint to pick it up…") : "");
        box.innerHTML = `
          <div class="settings-card" style="margin:0 0 10px;gap:8px">
            <h4 style="margin:0">${ico("wrench", 14)} ${esc(t("v59CfgTitle", "Remote Registry / Sysctl / /etc/ Config Editor"))}</h4>
            <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:8px">
              ${agentSelect("v59-cf-agent")}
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
            ${statusLine}
            <div class="hint" style="font-size:12px">${esc(t("dcCfgHint", "A sysctl value lasts until the endpoint restarts. A file is first copied next to itself as .lannoc.bak."))}</div>
          </div>
          <div class="settings-card" style="margin:0;gap:6px">
            <h4 style="margin:0">${esc(t("v74DcSnapshotsTitle", "Recent Before/After Snapshots & 1-Click Rollback"))}</h4>
            ${(snaps.snapshots || []).slice(0, 8).map((s) => `
              <div style="padding:6px 8px;border:1px solid var(--border);border-radius:8px;font-size:11.5px;display:flex;justify-content:space-between;align-items:center;gap:8px">
                <div style="min-width:0;overflow-wrap:anywhere"><b>${esc(agentOf(s.agent_id)?.hostname || s.agent_id)}</b> <code>${esc(s.key_or_path)}</code> ${s.value_name ? `[${esc(s.value_name)}]` : ""} · <span class="hint">${esc(window.LanNocEpTools.when(s.created_at))}${snapState(s) ? ` · ${esc(snapState(s))}` : ""}</span></div>
                ${snapState(s) ? "" : `<button type="button" class="btn xs" data-v59-rb="${esc(s.id)}" data-aid="${esc(s.agent_id)}">${esc(t("v74DcRollback", "Rollback"))}</button>`}
              </div>
            `).join("") || `<div class="hint">${esc(t("v74DcNoSnapshots", "No config change snapshots yet."))}</div>`}
          </div>
        `;
        const val = (id) => box.querySelector(id).value;
        const kindEl = box.querySelector("#v59-cf-kind");
        const fitKind = () => {
          const win = /^win/i.test(agentOf(chosen)?.os || "");
          [...kindEl.options].forEach((o) => { o.disabled = (o.value === "registry") !== win; });
          if (kindEl.selectedOptions[0]?.disabled) kindEl.value = win ? "registry" : "etc_file";
        };
        fitKind();
        box.firstElementChild.addEventListener("dc-agent", fitKind);
        const what = () => ({ agent_id: chosen, target_kind: kindEl.value, key_or_path: val("#v59-cf-key"), value_name: val("#v59-cf-valname") });
        box.querySelector("#v59-cf-read").addEventListener("click", async () => {
          const r = await runOnAgent(box, "/api/v59/config/read", what(), label);
          if (r) box.querySelector("#v59-cf-old").value = r.output;
        });
        box.querySelector("#v59-cf-write").addEventListener("click", async () => {
          const r = await runOnAgent(box, "/api/v59/config/write", { ...what(), old_value: val("#v59-cf-old"), new_value: val("#v59-cf-new") }, label);
          if (r && tab === activeTab) { toast(t("v87Done", "Done."), "ok"); renderBody(); }
        });
        box.querySelectorAll("[data-v59-rb]").forEach((b) => b.addEventListener("click", async () => {
          const r = await runOnAgent(box, "/api/v59/config/rollback", { snapshot_id: b.dataset.v59Rb, agent_id: b.dataset.aid }, t("v74DcRollback", "Rollback"));
          if (r && tab === activeTab) { toast(t("v87Done", "Done."), "ok"); renderBody(); }
        }));
      } else if (tab === "apps") {
        const cat = await load("/api/v59/software-catalog");
        if (!cat) return;
        const parseTarget = (val) => {
          if (!val) return null;
          if (val === "__all__") return {};
          if (val.startsWith("os:")) return { os_filter: val.slice(3) };
          if (val.startsWith("role:")) return { role_filter: val.slice(5) };
          if (val.startsWith("grp:")) return { group_id: val.slice(4) };
          return { agent_ids: [val] };
        };
        box.innerHTML = `
          <div class="settings-card" style="margin:0;gap:10px">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
              <h4 style="margin:0">${ico("box", 14)} ${esc(t("v59AppsTitle", "Zero-Touch Software Deployment Catalog"))}</h4>
              <select id="v59-app-agent" data-dc-target style="min-width:240px">${buildGroupTargetOpts()}</select>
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
                    ${a.own ? `<button type="button" class="btn xs" data-app-del="${esc(a.id)}" title="${esc(t("v24DelBtn", "Delete"))}" aria-label="${esc(t("v24DelBtn", "Delete"))}" style="margin-left:auto">${ico("trash", 12)}</button>` : ""}
                  </div>
                </div>
              `).join("")}
            </div>
          </div>
        `;
        box.querySelector("#v59-app-agent").value = target; // an endpoint that is gone: nothing is chosen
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
        const appsLabel = t("v59AppsTitle", "Zero-Touch Software Deployment Catalog");
        const deploy = async (btn, body, app, done) => {
          const sel = box.querySelector("#v59-app-agent");
          const tgt = parseTarget(sel.value);
          if (!tgt) { showAppStatus(t("epErrNoTargets", "Pick at least one endpoint."), false); return; }
          if (!tgt.agent_ids && !(await window.LanMapUI.confirm(fill(t("dcAppConfirm", "{act}: {app} → {target}. Continue?"), { act: btn.textContent.trim(), app, target: sel.selectedOptions[0].textContent }), { danger: body.action === "uninstall" }))) return;
          btn.disabled = true;
          try {
            const r = await postConfirmed("/api/v59/software/deploy", { ...body, ...tgt }, appsLabel);
            if (!r) return;
            const rows = r.deployment?.results || [];
            const n = rows.filter((x) => x.status === "queued").length;
            const skipped = rows.filter((x) => x.status === "skipped").length;
            showAppStatus(done(n) + (skipped ? ` · ${fill(t("dcAppSkipped", "{n} skipped: the app has no package for their system."), { n: skipped })}` : ""), n > 0);
          } catch (e) {
            showAppStatus(e.message, false);
          } finally {
            btn.disabled = false;
          }
        };
        box.querySelector("#v59-cust-install").addEventListener("click", (ev) => {
          const mgr = box.querySelector("#v59-cust-mgr").value;
          const pkg = box.querySelector("#v59-cust-pkg").value.trim();
          if (!pkg) { showAppStatus(t("v74DcToastEnterPkg", "Enter a package ID first"), false); return; }
          deploy(ev.currentTarget, { action: "install", custom_pkg: pkg, pkg_manager: mgr }, pkg,
            (n) => fill(t("v74DcToastQueuedPkgInstall", "Queued {mgr} install {pkg} on {n} endpoint(s)"), { mgr, pkg, n }));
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
        const nameOf = (id) => (cat.catalog || []).find((a) => a.id === id)?.name || id;
        box.querySelectorAll("[data-app-act]").forEach((b) => b.addEventListener("click", () => deploy(b, { app_id: b.dataset.appId, action: b.dataset.appAct }, nameOf(b.dataset.appId),
          (n) => fill(t("v74DcToastQueuedAct", "Queued {act} on {n} endpoint(s)"), { act: b.textContent.trim(), n }))));
        box.querySelectorAll("[data-app-del]").forEach((b) => b.addEventListener("click", async () => {
          if (!(await window.LanMapUI.confirm(fill(t("v90DelQ", "Delete {name}?"), { name: nameOf(b.dataset.appDel) }), { danger: true }))) return;
          try {
            await fetchJson("/api/v59/software/remove", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: b.dataset.appDel }) });
            renderBody();
          } catch (e) { toast(e.message, "err"); }
        }));
      } else if (tab === "usb") {
        box.innerHTML = `
          <div class="settings-card" style="margin:0;gap:10px">
            <h4 style="margin:0">${ico("shield", 14)} ${esc(t("v59UsbTitle", "USB & Removable Media Guard + Server Role Control"))}</h4>
            <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
              ${agentSelect("v59-usb-agent")}
              <select id="v59-usb-role">
                <option value="server">${esc(t("v74DcRoleSetServer", "Set Role: Server (Manual Lock)"))}</option>
                <option value="workstation">${esc(t("v74DcRoleSetWorkstation", "Set Role: Workstation (Manual Lock)"))}</option>
                <option value="auto">${esc(t("v74DcRoleAuto", "Role: Auto-Detect"))}</option>
              </select>
              <button type="button" class="btn xs" id="v59-usb-setrole">${esc(t("v74DcApplyRole", "Apply Role"))}</button>
            </div>
            <div id="v59-usb-now" style="font-size:12.5px;font-weight:600"></div>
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
            ${statusLine}
          </div>
        `;
        const usbText = (mode, until) => (mode === "removable_blocked" ? t("dcUsbBlocked", "blocked")
          : mode === "all_usb_disabled_server" ? t("dcUsbAllOff", "all USB ports are off")
            : mode === "temp_30m_grant" && until ? fill(t("dcUsbUntil", "allowed until {time}"), { time: window.LanNocEpTools.when(until) })
              : t("dcUsbAllow", "allowed"));
        const showUsb = async () => {
          const line = box.querySelector("#v59-usb-now");
          const id = chosen;
          if (line) line.textContent = "";
          if (!line || !id) return;
          const roleEl = box.querySelector("#v59-usb-role");
          roleEl.value = agentOf(id)?.device_role === "server" ? "server" : "workstation";
          try {
            const d = await fetchJson(`/api/v59/usb/policy?agent_id=${encodeURIComponent(id)}`, { headers: authHeaders() });
            if (id !== chosen) return;
            line.textContent = fill(t("dcUsbNow", "USB drives now: {state}"), { state: usbText(d.policy?.mode, d.policy?.temp_grant_expires_at) })
              + (d.pending ? ` · ${t("v68OpWaiting", "Queued: waiting for the endpoint to pick it up…")}` : "");
          } catch (e) { line.textContent = e.message; }
        };
        showUsb();
        box.firstElementChild.addEventListener("dc-agent", showUsb);
        box.querySelector("#v59-usb-setrole").addEventListener("click", async () => {
          try {
            const r = await fetchJson("/api/v59/agent/role", { method: "POST", headers: authHeaders(), body: JSON.stringify({ agent_id: chosen, role: box.querySelector("#v59-usb-role").value, locked: true }) });
            const own = agentOf(chosen);
            if (own) own.device_role = r.device_role;
            refreshSelects();
            showUsb();
            toast(`${t("v87Done", "Done.")} ${roleName(r.device_role)}`, "ok");
          } catch (e) { toast(e.message, "err"); }
        });
        const usbAct = async (btn, body) => {
          await runOnAgent(box, "/api/v59/usb/policy", { agent_id: chosen, ...body }, btn.textContent.trim());
          if (tab === activeTab) showUsb();
        };
        box.querySelectorAll("[data-usb-act]").forEach((b) => b.addEventListener("click", () => usbAct(b, { action: b.dataset.usbAct })));
        box.querySelector("#v59-usb-full-off").addEventListener("click", (ev) => usbAct(ev.currentTarget, { action: "disable_all_usb_server", confirm_hid_lockout: box.querySelector("#v59-usb-hid-chk").checked }));
      } else if (tab === "macos") {
        const post = await load("/api/v59/macos/posture");
        if (!post) return;
        // Not reported is neither on nor off.
        const flag = (name, on, off = "warn") => `<span class="badge ${on === true ? "ok" : on === false ? off : ""}">${esc(name)} ${esc(on === true ? t("v74DcOn", "ON") : on === false ? t("v74DcOff", "OFF") : t("unknown", "Unknown"))}</span>`;
        box.innerHTML = `
          <div class="settings-card" style="margin:0;gap:10px">
            <h4 style="margin:0">${ico("key", 14)} ${esc(t("v59MacTitle", "macOS FileVault Escrow & SIP / Gatekeeper / MDM Posture"))}</h4>
            ${(post.items || []).map((m) => `
              <div style="padding:8px 10px;border:1px solid var(--border);border-radius:8px;display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;font-size:12px">
                <div>
                  <b>${esc(m.hostname || m.agent_id)}</b> ·
                  ${flag("FileVault:", m.filevault_enabled, "err")}
                  ${flag("SIP:", m.sip_enabled)}
                  ${flag("Gatekeeper:", m.gatekeeper_enabled)}
                  ${flag(t("v74DcFirewall", "Firewall:"), m.firewall_enabled)}
                  ${m.mdm_enrolled && m.mdm_vendor ? `<span class="badge ok">MDM: ${esc(m.mdm_vendor)}</span>` : flag("MDM:", m.mdm_enrolled, "")}
                </div>
                ${m.has_escrow_key ? `<button type="button" class="btn xs" data-fv-rev="${esc(m.agent_id)}">${esc(t("v74DcRevealPrk", "Reveal PRK ({hint})").replace("{hint}", m.key_hint ?? ""))}</button>` : ""}
              </div>
            `).join("") || `<div class="hint">${esc(t("dcNoMacs", "No Mac has the agent yet."))}</div>`}
          </div>
        `;
        box.querySelectorAll("[data-fv-rev]").forEach((b) => b.addEventListener("click", async () => {
          try {
            const r = await postConfirmed("/api/v59/macos/filevault/reveal", { agent_id: b.dataset.fvRev, reason: "RMM Console Reveal" }, "FileVault");
            if (!r) return;
            (window.LanMapUI?.alert || alert)(`FileVault PRK (${agentOf(r.agent_id)?.hostname || r.agent_id}):\n${r.recovery_key}`);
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
          <button type="button" class="btn xs" data-v59-tab="files">${esc(t("v74DcTabFiles", "File Browser"))}</button>
          <button type="button" class="btn xs" data-v59-tab="config">${esc(t("v74DcTabConfig", "Registry / Config"))}</button>
          <button type="button" class="btn xs" data-v59-tab="apps">${esc(t("v74DcTabApps", "App Store"))}</button>
          <button type="button" class="btn xs" data-v59-tab="usb">${esc(t("v74DcTabUsb", "USB Guard"))}</button>
          <button type="button" class="btn xs" data-v59-tab="macos">macOS FileVault</button>
          <button type="button" class="btn xs" data-v59-tab="probe">${esc(t("v74DcProbeGuideTitle", "Probe vs. Server Agent Guide"))}</button>
          <input id="v59-dc-search" type="search" placeholder="${esc(t("v68MgSearchAgents", "Search endpoints…"))}" style="margin-left:auto;min-width:190px;max-width:260px;font-size:11.5px;padding:3px 8px" />
        </div>
        <div id="v59-dc-body" style="padding:14px;overflow:auto"></div>
      </div>
    `;
    // Only the lists follow the search: what is typed in the tab stays.
    const refreshSelects = () => {
      bd.querySelectorAll("[data-dc-agent]").forEach((sel) => { sel.innerHTML = buildAgentOpts(); });
      bd.querySelectorAll("[data-dc-target]").forEach((sel) => { sel.innerHTML = buildGroupTargetOpts(); sel.value = target; });
    };
    const body = bd.querySelector("#v59-dc-body");
    body.addEventListener("change", (e) => {
      if (e.target.matches("[data-dc-target]")) target = e.target.value;
      if (!e.target.matches("[data-dc-agent]")) return;
      chosen = e.target.value;
      body.firstElementChild?.dispatchEvent(new CustomEvent("dc-agent"));
    });
    bd.onclick = (e) => { if (e.target === bd) bd.remove(); };
    bd.querySelector("#v59-dc-x")?.addEventListener("click", () => bd.remove());
    bd.querySelectorAll("[data-v59-tab]").forEach((b) => b.addEventListener("click", () => { activeTab = b.dataset.v59Tab; renderBody(); }));
    bd.querySelector("#v59-dc-search")?.addEventListener("input", (ev) => { agentFilterQ = ev.target.value || ""; refreshSelects(); });
    if (!agentOf(chosen)) chosen = agents[0]?.agent_id || agents[0]?.id || "";
    if (target !== "__all__" && !agentOf(target)) target = "";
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
      btn.addEventListener("click", () => openDeepControlModal("files"));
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
    if (window.ensureRmmStepUp && !(await window.ensureRmmStepUp(label, url))) return null;
    const tok = window.getRmmStepUpToken?.() || "";
    return fetchJson(url, { method: "POST", headers: { ...(window.LanMapCore?.rmmHeaders || authHeaders)(), ...(tok ? { "X-LanMap-StepUp-Token": tok } : {}) }, body: JSON.stringify(body) });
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
    let failed = "";
    try { st = await fetchJson("/api/v62/ca/status", { headers: authHeaders() }); } catch (e) { failed = e.message; }
    const until = (iso) => esc(fill(t("caUntil", "valid until {date}"), { date: String(iso || "").slice(0, 10) }));
    const title = t("v71CaTitle", "Private CA for Your LAN");
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>${ico("lock", 16)} ${esc(title)}</h3>
        ${failed ? "" : `<span class="badge ${st.expired ? "err" : st.initialized ? "ok" : ""}">${esc(st.expired ? t("v83SevExpired", "expired") : st.initialized ? t("v43WhActive", "Active") : t("caNotSet", "Not set up"))}</span>`}
      </div>
      <div class="hint" style="font-size:12px;margin-bottom:8px">${esc(t("v71CaDesc", "Create your own root certificate and sign HTTPS certificates for switches, NAS and printers with it. Computers that have the root certificate installed trust them."))}</div>
      ${failed ? `<div class="hint" style="color:var(--warn,#f59e0b)">${esc(failed)}</div>` : !st.initialized || st.expired ? `
        ${st.expired ? `<div class="hint" style="margin-bottom:8px;color:var(--warn,#f59e0b)">${esc(t("caErrExpired", "The root certificate has expired. Set up a new root CA."))}</div>` : ""}
        <div style="display:flex;gap:8px;flex-wrap:wrap">
          <input id="v62-ca-cn" type="text" value="Z9 Control Center Internal Root CA" maxlength="64" style="flex:1;min-width:200px" />
          <button type="button" class="btn xs primary" id="v62-ca-init">${esc(t("v71CaInit", "Initialize Root CA"))}</button>
          <button type="button" class="btn xs" id="v62-ca-import-key">${esc(t("caKeyImportBtn", "Restore Root Key"))}</button>
          <input id="v62-ca-import-file" type="file" accept=".enc" style="display:none" />
        </div>
      ` : `
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:8px;font-size:11.5px">
          <span class="hint" style="flex:1;min-width:200px;margin:0"><strong>${esc(st.root_cn)}</strong> · ${until(st.expires_at)}<br><code style="font-size:10px;word-break:break-all">SHA-256 ${esc(st.fingerprint_sha256)}</code></span>
          <button type="button" class="btn xs" id="v62-ca-root">${ico("download", 12)} ${esc(t("caRootDl", "Download root certificate"))}</button>
          <a class="btn xs" href="/api/v62/ca/crl.pem" target="_blank" rel="noopener">${ico("download", 12)} ${esc(t("caCrlDl", "CRL (.pem)"))}</a>
          <button type="button" class="btn xs" id="v62-ca-export-key">${ico("key", 12)} ${esc(t("caKeyExportBtn", "Backup Root Key"))}</button>
          <button type="button" class="btn xs" id="v62-ca-import-key">${esc(t("caKeyImportBtn", "Restore Root Key"))}</button>
          <input id="v62-ca-import-file" type="file" accept=".enc" style="display:none" />
        </div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px">
          <input id="v62-crt-cn" type="text" placeholder="${esc(t("caNamePh", "Name or IP address"))}" aria-label="${esc(t("caNamePh", "Name or IP address"))}" style="flex:1;min-width:170px" />
          <input id="v62-crt-sans" type="text" placeholder="${esc(t("caSansPh", "More names or IP addresses, separated by commas"))}" aria-label="${esc(t("caSansPh", "More names or IP addresses, separated by commas"))}" style="flex:1;min-width:170px" />
          <button type="button" class="btn xs primary" id="v62-crt-issue">${esc(t("v71CaIssue", "Issue Cert"))}</button>
        </div>
        <div style="display:flex;flex-direction:column;gap:4px;max-height:280px;overflow:auto">
          ${(st.certs || []).map((c) => `
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:5px 8px;border:1px solid var(--border);border-radius:7px;font-size:11.5px">
              <div><strong>${esc(c.common_name)}</strong> <span class="badge ${c.status === "active" && c.days_left >= 0 ? "ok" : "err"}">${esc(c.status !== "active" ? t("caRevoked", "revoked") : c.days_left < 0 ? t("v83SevExpired", "expired") : t("v43WhActive", "Active"))}</span> <span class="hint">${until(c.expires_at)}</span>${c.status === "active" && c.days_left >= 0 && c.days_left < 30 ? ` <span class="badge warn">${esc(fill(t("ipamDays", "{n} days"), { n: c.days_left }))}</span>` : ""}</div>
              ${c.status === "active" ? `<button type="button" class="btn xs v62-crt-rev" data-cid="${esc(c.cert_id)}" data-name="${esc(c.common_name)}">${esc(t("caRevokeBtn", "Mark as revoked"))}</button>` : ""}
            </div>`).join("") || `<div class="hint" style="font-size:11.5px">${esc(t("v71CaNone", "No internal certificates issued yet."))}</div>`}
        </div>
      `}
    `;
    const on = (sel, fn) => card.querySelector(sel)?.addEventListener("click", async () => { try { await fn(); } catch (e) { toast(e.message); } });
    on("#v62-ca-init", async () => {
      if (await postConfirmed("/api/v62/ca/init", { root_cn: card.querySelector("#v62-ca-cn")?.value }, title)) renderPrivateCaCard();
    });
    on("#v62-ca-root", () => saveFile("z9-root-ca.crt", st.root_pem));
    on("#v62-ca-export-key", async () => {
      const pw = window.prompt(t("caKeyPassPrompt", "Enter a passphrase (at least 8 characters) to encrypt the root key backup:"));
      if (!pw) return;
      const r = await postConfirmed("/api/v62/ca/export-key", { passphrase: pw }, title);
      if (!r || !r.data_b64) return;
      const bin = Uint8Array.from(atob(r.data_b64), (ch) => ch.charCodeAt(0));
      const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(new Blob([bin], { type: "application/octet-stream" })), download: r.filename || "z9-private-ca-root.enc" });
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 1500);
    });
    const impFile = card.querySelector("#v62-ca-import-file");
    card.querySelector("#v62-ca-import-key")?.addEventListener("click", () => impFile?.click());
    impFile?.addEventListener("change", async () => {
      const f = impFile.files?.[0];
      impFile.value = "";
      if (!f) return;
      if (st.initialized && !(await ask(t("caErrReplace", "This server already has a root certificate. If the backup holds another one, it replaces this one, and the key of this one is gone for good.")))) return;
      const pw = window.prompt(t("caKeyPassPrompt", "Enter the passphrase for this root key backup:"));
      if (!pw) return;
      try {
        const buf = new Uint8Array(await f.arrayBuffer());
        let s = "";
        for (let i = 0; i < buf.length; i++) s += String.fromCharCode(buf[i]);
        if (await postConfirmed("/api/v62/ca/import-key", { data_b64: btoa(s), passphrase: pw, replace: Boolean(st.initialized) }, title)) renderPrivateCaCard();
      } catch (e) { toast(e.message); }
    });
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
    let pol;
    try { pol = await fetchJson("/api/v62/app-patching/policy", { headers: C.rmmHeaders() }); } catch (e) {
      card.innerHTML = `<div class="settings-card-head"><h3>${ico("download", 16)} ${esc(t("v71ApTitle", "Third-Party App Auto-Patching (winget / apt / brew)"))}</h3></div><div class="hint">${esc(e.message)}</div>`;
      return;
    }
    const [, day = "Sun", time = "03:00"] = /^(?:([A-Za-z]{3})[a-z]*\s+)?(\d{1,2}:\d{2})$/.exec(String(pol.maintenance_window || "").trim()) || [];
    const dayName = (i) => new Intl.DateTimeFormat(window.LanMapI18n?.getLang?.() || "en", { weekday: "long", timeZone: "UTC" }).format(new Date(Date.UTC(2024, 0, 1 + i)));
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
          <select id="v62-ap-day" aria-label="${esc(t("v74ApWindow", "Maintenance window (server time)"))}" ${pol.cadence === "daily" ? "hidden" : ""}>${["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((d, i) => `<option value="${d}" ${d.toLowerCase() === day.toLowerCase() ? "selected" : ""}>${esc(dayName(i))}</option>`).join("")}</select>
          <input id="v62-ap-win" type="time" value="${esc(time.padStart(5, "0"))}" required />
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
    // The preview and the run follow the ticks on the screen, saved or not.
    const ticked = () => Object.fromEntries([...card.querySelectorAll(".v62-ap-cb")].map((cb) => [cb.dataset.aid, cb.checked ? "allow" : "block"]));
    card.querySelector("#v62-ap-cad")?.addEventListener("change", (ev) => { card.querySelector("#v62-ap-day").hidden = ev.target.value === "daily"; });
    card.querySelector("#v62-ap-save")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v62/app-patching/policy", { method: "POST", headers: C.rmmHeaders(), body: JSON.stringify({ enabled: Boolean(card.querySelector("#v62-ap-en")?.checked), rules: ticked(), cadence: card.querySelector("#v62-ap-cad")?.value || "weekly", maintenance_window: `${card.querySelector("#v62-ap-day")?.value} ${card.querySelector("#v62-ap-win")?.value}` }) });
        toast(t("v74ApSaved", "App patching policy saved."));
        renderAppPatchingCard();
      } catch (e) { toast(e.message); }
    });
    card.querySelector("#v62-ap-dry")?.addEventListener("click", async () => {
      try {
        const r = await fetchJson("/api/v62/app-patching/run", { method: "POST", headers: C.rmmHeaders(), body: JSON.stringify({ dry_run: true, rules: ticked() }) });
        const out = card.querySelector("#v62-ap-out");
        const sc = r.scripts || {};
        out.textContent = ["windows", "macos", "linux"].map((k) => `# ${k}\n${sc[k] || "–"}`).join("\n\n");
        out.style.display = "block";
      } catch (e) { toast(e.message); }
    });
    card.querySelector("#v62-ap-run")?.addEventListener("click", async () => {
      if (!(await ask(t("v74ApRunQ", "Update the ticked apps now on every online endpoint that allows remote execution?")))) return;
      try {
        const r = await postConfirmed("/api/v62/app-patching/run", { dry_run: false, rules: ticked() }, t("v74ApRunNow", "Update now"));
        if (!r) return;
        toast(fill(t("v90SchedSent", "Sent to {n} endpoint(s), skipped {s}"), { n: r.sent ?? 0, s: r.skipped ?? 0 }));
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
          <button type="button" class="btn xs" data-dns="bind" data-file="lan.zone">BIND</button>
          <button type="button" class="btn xs" data-dns="pihole" data-file="pihole-dnsmasq.conf">Pi-hole / dnsmasq</button>
          <button type="button" class="btn xs" data-dns="adguard" data-file="adguard-rewrites.txt">AdGuard</button>
          <button type="button" class="btn xs" data-dns="csv" data-file="dhcp-dns-export.csv">CSV</button>
        </div>
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
        <input id="v62-cidr-in" type="text" value="192.168.0.0/24" style="width:170px;font-family:monospace" />
        <input id="v62-cidr-split" type="number" min="1" max="128" placeholder="${esc(t("v62IpamSplitPh", "Split /prefix (e.g. 26)"))}" style="width:160px" />
        <button type="button" class="btn xs primary" id="v62-cidr-go">${esc(t("v62IpamCalcBtn", "Calculate"))}</button>
        <button type="button" class="btn xs" id="v62-stale-go">${esc(t("v62IpamStaleBtn", "Find Stale IPs (>60d)"))}</button>
      </div>
      <div id="v62-ipam-out" class="hint" style="margin-top:8px;font-size:12px"></div>
    `;
    view.prepend(box);
    // the zone was always lan.local with a name server that had no address
    const nsIn = box.querySelector("#v62-dns-ns");
    if (nsIn && !nsIn.value) nsIn.value = String(window.LanMapApp?.getData?.()?.meta?.gateway || "");
    box.querySelectorAll("[data-dns]").forEach((b) => b.addEventListener("click", async () => {
      const q = new URLSearchParams({ format: b.dataset.dns, domain: box.querySelector("#v62-dns-dom")?.value.trim() || "lan.local", ns: nsIn?.value.trim() || "" });
      const out = box.querySelector("#v62-ipam-out");
      try {
        const r = await fetch(`/api/v62/ipam/export-dns?${q}`, { headers: authHeaders() });
        if (!r.ok) throw C.errorFrom(await r.json().catch(() => ({})), r.status);
        C.saveFile(b.dataset.file, await r.blob());
        out.textContent = "";
      } catch (e) { out.textContent = e.message; }
    }));
    box.querySelector("#v62-cidr-go")?.addEventListener("click", async () => {
      const cidr = box.querySelector("#v62-cidr-in")?.value || "192.168.0.0/24";
      const sp = box.querySelector("#v62-cidr-split")?.value || "";
      try {
        const r = await fetchJson(`/api/v62/ipam/calc?cidr=${encodeURIComponent(cidr)}&split=${encodeURIComponent(sp)}`, { headers: authHeaders() });
        const splitErr = r.split_error ? fill(t(r.split_error_key, r.split_error), r.split_error_params) : "";
        box.querySelector("#v62-ipam-out").innerHTML = `<strong>${esc(r.cidr)}</strong> · ${esc(fill(t("ipamRange", "Mask {mask} · usable {first} – {last} · {n} hosts"), { mask: r.netmask, first: r.first_usable, last: r.last_usable, n: r.usable_text }))}${splitErr ? `<div style="margin-top:4px;color:var(--warn,#f59e0b)">${esc(splitErr)}</div>` : ""}${r.subnets?.length ? `<div style="margin-top:4px">${esc(fill(t("ipamNets", "Subnets: {n}"), { n: r.subnet_total }))} · <code>${esc(r.subnets.slice(0, 16).join(", "))}${r.subnet_total > 16 ? ", …" : ""}</code></div>` : ""}`;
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
    let agents = [];
    fetchJson("/api/v56/rmm-agent/list", { headers: C.rmmHeaders() }).then((d) => {
      const rows = agents = (d.agents || []).filter((a) => !a.revoked).sort((a, b) => Number(Boolean(b.online)) - Number(Boolean(a.online)) || String(a.hostname).localeCompare(String(b.hostname)));
      pick.innerHTML = rows.map((a) => `<option value="${esc(a.agent_id)}">${esc(a.hostname || a.agent_id)}${a.online ? "" : ` (${esc(t("v61Offline", "offline"))})`}</option>`).join("") || `<option value="">${esc(t("pcapNone", "No endpoints yet."))}</option>`;
    }).catch(() => {});
    const word = { queued: ["v56CmdStQueued", "queued"], running: ["v56CmdStRunning", "running"], done: ["v56CmdStCompleted", "completed"], failed: ["v56CmdStFailed", "failed"], cancelled: ["v64CmdStCancelled", "cancelled"] };
    let timer = 0;
    const showCaptures = async () => {
      clearTimeout(timer);
      const out = wrap.querySelector("#v62-pcap-out");
      let caps = [];
      try { caps = (await fetchJson("/api/v62/pcap/list", { headers: C.rmmHeaders() })).captures || []; } catch (_) { return; }
      out.innerHTML = caps.slice(0, 5).map((c) => `
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:5px 8px;border:1px solid var(--border);border-radius:7px">
          <div style="min-width:0"><strong>${esc(c.hostname)}</strong> <span class="badge ${c.status === "done" ? "ok" : c.status === "failed" ? "err" : ""}">${esc(t(...(word[c.status] || (c.status === "unknown" ? ["v69StUnknown", "Unknown"] : word.running))))}</span> <span class="hint">${esc(window.LanMapI18n?.formatTs?.(c.created_at) || c.created_at)}${c.size_bytes == null ? "" : ` · ${(c.size_bytes / 1024).toFixed(1)} KB`}</span>
            ${c.status === "done" ? `<div><code style="word-break:break-all">${esc(c.path)}</code></div>` : c.error ? `<div class="hint" style="word-break:break-word">${esc(c.error_key ? t(c.error_key, c.error) : c.error)}</div>` : ""}</div>
          ${c.status === "done" ? `<button type="button" class="btn xs v62-pcap-open" data-aid="${esc(c.agent_id)}" data-dir="${esc(c.path.replace(/[\\/][^\\/]*$/, ""))}" style="white-space:nowrap">${ico("folder", 12)} ${esc(t("v69FmTitle", "Files"))}</button>` : ""}
        </div>`).join("");
      out.querySelectorAll(".v62-pcap-open").forEach((b) => b.addEventListener("click", () => {
        window.LanMapUI?.closeModal?.(modal);
        window.LanMapV55?.openRemoteFileManager(agents.find((a) => a.agent_id === b.dataset.aid) || { agent_id: b.dataset.aid }, [], b.dataset.dir);
      }));
      if (caps.some((c) => !["done", "failed", "cancelled", "unknown"].includes(c.status)) && wrap.isConnected) timer = setTimeout(() => { if (wrap.isConnected) showCaptures(); }, 4000);
    };
    showCaptures();
    wrap.querySelector("#v62-pcap-go")?.addEventListener("click", async () => {
      const err = wrap.querySelector("#v62-pcap-err");
      err.textContent = "";
      try {
        if (await postConfirmed("/api/v62/pcap/start", { agent_id: pick.value, bpf_filter: wrap.querySelector("#v62-pcap-bpf")?.value || "", duration_sec: Number(wrap.querySelector("#v62-pcap-dur")?.value || 20) }, t("v71PcapTitle", "Live Packet Capture (PCAP)"))) showCaptures();
      } catch (e) { err.textContent = e.message; }
    });

    // Browser PCAP inspector (HTTP / DNS / TLS handshakes)
    const inspBox = document.createElement("div");
    inspBox.style.cssText = "margin-top:10px;padding-top:10px;border-top:1px solid var(--border);display:flex;flex-direction:column;gap:6px";
    inspBox.innerHTML = `
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap">
        <strong style="font-size:12px">🔍 ${esc(t("pcapInspectTitle", "Inspect Capture in Browser (HTTP / DNS / TLS)"))}</strong>
        <label class="btn xs" style="cursor:pointer">
          <input type="file" id="v62-pcap-file" accept=".pcap,.pcapng,.cap" style="display:none" />
          ${esc(t("pcapInspectPick", "Open .pcap / .pcapng"))}
        </label>
      </div>
      <div id="v62-pcap-insp-out" class="hint" style="font-size:11.5px">${esc(t("pcapInspectHint", "Select a .pcap or .pcapng file to inspect HTTP requests, DNS queries, and TLS SNI handshakes without external tools."))}</div>
    `;
    wrap.appendChild(inspBox);
    inspBox.querySelector("#v62-pcap-file")?.addEventListener("change", async (ev) => {
      const file = ev.target.files?.[0];
      const outEl = inspBox.querySelector("#v62-pcap-insp-out");
      if (!file || !outEl) return;
      outEl.textContent = t("v24Loading", "Loading…");
      try {
        if (file.size > 11 * 1048576) throw C.errorFrom({ error_key: "pcapErrFile", error: "This file can't be read. Choose a .pcap or .pcapng file of up to {mb} MB.", error_params: { mb: 11 } }, 400);
        const buf = await file.arrayBuffer();
        const bytes = new Uint8Array(buf);
        let bin = "";
        for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
        const res = await fetchJson("/api/v62/pcap/inspect", {
          method: "POST",
          headers: { ...C.rmmHeaders(), "Content-Type": "application/json" },
          body: JSON.stringify({ pcap_b64: btoa(bin) }),
        });
        const fmtSec = (title, rows, renderRow) => `
          <div style="margin-top:6px"><strong>${esc(title)} (${rows.length})</strong>
            <div style="max-height:140px;overflow:auto;border:1px solid var(--border);border-radius:6px;padding:4px 6px;margin-top:3px;font-family:monospace;font-size:11px">
              ${rows.length ? rows.slice(0, 80).map(renderRow).join("") : `<div class="hint">—</div>`}
            </div>
          </div>`;
        outEl.innerHTML =
          `<div class="hint">${esc(file.name)} · ${esc(String(res.format || "").toUpperCase())} · ${Number(res.total_packets || 0)} ${esc(t("pcapPacketsWord", "packets"))}</div>` +
          fmtSec("HTTP", res.http || [], (r) => `<div>${esc(r.src)} → ${esc(r.dst)} · <b>${esc(r.summary || "")}</b> ${r.host ? `(${esc(r.host)})` : ""}</div>`) +
          fmtSec("DNS", res.dns || [], (r) => `<div>${esc(r.src)} → ${esc(r.dst)} · ${esc(r.kind)} <b>${esc(r.name)}</b> [${esc(r.qtype)}] ${r.rcode ? esc(r.rcode) : ""}</div>`) +
          fmtSec("TLS", res.tls || [], (r) => `<div>${esc(r.src)} → ${esc(r.dst)} · ${esc(r.kind)} (${esc(r.version)}) ${r.sni ? `SNI: <b>${esc(r.sni)}</b>` : ""}</div>`);
      } catch (e) {
        outEl.textContent = "❌ " + (e.message || String(e));
      }
      ev.target.value = "";
    });
  }

  window.LanMapV62 = { openWanTracePcapModal };

  // Register Private CA help topic via the per-module help registry
  const _pcaTopic = {
    key: "private_ca",
    titleKey: "v90HelpTPrivateCa",
    titleFallback: "Private CA",
    bullets: [
      ["v90HelpPrivateCa1", "Cloud backups do not include the Private CA root key by default. Use Encrypted Key Backup (Step-Up required) to export a passphrase-protected copy of private_ca/root.key.pem so you can restore the CA without reinstalling a new root on every device."],
      ["v90HelpPrivateCa2", "Revoked certificates are published in the signed X.509 v2 Certificate Revocation List at /api/v62/ca/crl.pem and /api/v62/ca/crl.der so clients and proxies checking the CRL reject revoked certificates immediately."],
    ],
    detector: () => {
      const card = document.getElementById("settings-v62-ca-card");
      return Boolean(card && !card.classList.contains("hidden") && card.offsetParent && document.activeElement && card.contains(document.activeElement));
    },
  };
  if (window.LanMapHelp?.registerTopic) window.LanMapHelp.registerTopic(_pcaTopic.key, _pcaTopic.titleKey, _pcaTopic.titleFallback, _pcaTopic.bullets, _pcaTopic.detector);
  else (window.__LanMapHelpQueue = window.__LanMapHelpQueue || []).push(_pcaTopic);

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
