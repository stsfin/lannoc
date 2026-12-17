/* LAN NOC v5.9 — Phase 19.2-19.8 UI + Dynamic Stats/Audit Header & Card Visibility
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
    if (!r.ok) throw new Error((j && (j.error || j.message)) || `HTTP ${r.status}`);
    return j || {};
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
      card.dataset.v26Cat = "appearance";
      card.dataset.settingsCat = "appearance";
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
          <span style="color:${r.listed ? "#ef4444" : "#22c55e"};font-weight:700">${r.listed ? `LISTED (${esc((r.listed_zones || []).join(", "))})` : `Clean (${r.dnsbl_checked || 0} RBLs${r.mxtoolbox?.ok ? " + MXToolbox" : ""})`}</span>
        </div>
      `).join("") || `<div class="hint" style="font-size:12px">${esc(t("v59DnsblEmpty", "Add domains or mailhosts below and click Run Audit to check Spamhaus, SpamCop, Barracuda, SORBS, and MXToolbox."))}</div>`;

      card.innerHTML = `
        <div class="settings-card-head" style="margin-bottom:6px">
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
            <h3 style="margin:0;display:inline-flex;align-items:center;gap:6px">${ico("shield", 15)} ${esc(t("v59DnsblTitle", "BGP / ASN, DNSBL & Mailhost Blacklist Audit"))}</h3>
            <span class="badge" style="color:${badgeCol};border-color:${badgeCol}">${d.total_listed || 0} listed</span>
            ${d.asn_changed ? `<span class="badge warn">ASN Changed!</span>` : ""}
          </div>
          <button type="button" class="btn xs primary" id="v59-dnsbl-run">${ico("search", 12)} ${esc(t("v59RunAuditBtn", "Run Audit"))}</button>
        </div>
        <div class="hint" style="font-size:11.5px;margin-bottom:8px">
          ${d.wan_ip ? `WAN IP: <b>${esc(d.wan_ip)}</b> · ASN: <b>${esc(d.wan_asn || "—")}</b> · ` : ""}
          MXToolbox API: <b>${cfg.mxtoolbox_configured ? "Configured ✓" : "Optional"}</b>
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
          <span class="badge ${cfg.mxtoolbox_configured ? "ok" : ""}">${cfg.mxtoolbox_configured ? "API Key Configured ✓" : "Optional (Free RBLs Active)"}</span>
        </div>
        <div class="hint" style="font-size:12px;margin-bottom:8px">Configure your paid MXToolbox API key (<code>api.mxtoolbox.com/api/v1/Lookup/blacklist</code> &amp; <code>/mx</code>) and custom mailhosts/domains to monitor alongside built-in Spamhaus/RBL checks.</div>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px">
          <label style="display:flex;flex-direction:column;gap:4px;font-size:12px">
            <span>MXToolbox API Key</span>
            <input id="v59-set-mxt-key" type="password" value="${cfg.mxtoolbox_configured ? "__KEEP__" : ""}" placeholder="${esc(t("v59DnsblMxtPh", "MXToolbox API Key (optional)"))}" />
          </label>
          <label style="display:flex;flex-direction:column;gap:4px;font-size:12px">
            <span>Monitored Domains / Mailhosts</span>
            <input id="v59-set-mxt-doms" type="text" value="${esc(domStr)}" placeholder="${esc(t("v59DnsblDomPh", "Domains / mailhosts (e.g. mail.example.com, example.org)"))}" />
          </label>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
          <button type="button" class="btn xs primary" id="v59-set-mxt-save">${esc(t("saveBtn", "Save"))}</button>
          <button type="button" class="btn xs" id="v59-set-mxt-run">${ico("search", 12)} ${esc(t("v59RunAuditBtn", "Run Audit"))}</button>
          <button type="button" class="btn xs" id="v59-set-mxt-audit">Open in Audit ↗</button>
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
            <b>DHCP Pools & ARP Guard (19.9)</b>
            <div class="hint" style="margin-top:4px">${(dhcp.pools || []).slice(0, 4).map((p) => `${esc(p.cidr)}: ${p.used}/${p.pool_size} (${p.utilization_pct}%)`).join("<br>") || "No subnets detected"}</div>
            ${(dhcp.alerts || []).slice(0, 3).map((a) => `<div style="color:#f87171;margin-top:3px">⚠ ${esc(a.detail)}</div>`).join("")}
          </div>
          <div style="padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)">
            <b>SNMP Traps → Flows (19.10)</b>
            <div class="hint" style="margin-top:4px">Listener: <b>${traps.running ? `Running (:${traps.port})` : "Stopped"}</b> · ${traps.count || 0} traps</div>
            ${(traps.traps || []).slice(0, 3).map((tr) => `<div style="margin-top:3px"><code>${esc(tr.source_ip)}</code> ${esc(tr.summary)}</div>`).join("")}
          </div>
          <div style="padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)">
            <b>NetFlow / sFlow Top-Talkers (19.11)</b>
            <div class="hint" style="margin-top:4px">Collector: <b>${nf.running ? `Running (:${nf.port})` : "Stopped"}</b> · ${nf.total_flows || 0} flows</div>
            ${(nf.talkers || []).slice(0, 3).map((tk) => `<div style="margin-top:3px"><code>${esc(tk.src_ip)} → ${esc(tk.dst_ip)}:${tk.dst_port}</code> (${(tk.bytes / 1048576).toFixed(2)} MB)</div>`).join("")}
          </div>
          <div style="padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)">
            <b>VLAN & Unused Ports >30d (19.12)</b>
            <div class="hint" style="margin-top:4px">Unused ports: <b>${vlan.unused_count || 0}</b> · VLAN mismatches: <b>${vlan.mismatch_count || 0}</b></div>
            ${(vlan.vlan_mismatches || []).slice(0, 2).map((m) => `<div style="color:#f59e0b;margin-top:3px">⚠ ${esc(m.source)} (VLAN ${esc(m.source_vlan)}) ↔ ${esc(m.target)} (VLAN ${esc(m.target_vlan)})</div>`).join("")}
          </div>
        </div>
      `;
      card.querySelector("#v59-ni-refresh")?.addEventListener("click", renderNetIntelAuditCard);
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
  async function openDeepControlModal(initialTab = "probe") {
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
            <h4 style="margin:0">${ico("radio", 14)} ${esc(t("v59ProbeToggleTitle", "Server RMM Agent Built-In Network Probe Mode (19.2)"))}</h4>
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
            <h4 style="margin:0">${ico("folder", 14)} ${esc(t("v59FilesTitle", "Remote File Browser & Transfer (19.3)"))}</h4>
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
            const r = await fetchJson(url, { method: "POST", headers: authHeaders(), body: JSON.stringify(body) });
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
            <h4 style="margin:0">${ico("wrench", 14)} ${esc(t("v59CfgTitle", "Remote Registry / Sysctl / /etc/ Config Editor (19.4)"))}</h4>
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
            await fetchJson("/api/v59/config/read", { method: "POST", headers: authHeaders(), body: JSON.stringify({ agent_id: box.querySelector("#v59-cf-agent")?.value, target_kind: box.querySelector("#v59-cf-kind")?.value, key_or_path: box.querySelector("#v59-cf-key")?.value, value_name: box.querySelector("#v59-cf-valname")?.value }) });
            toast(t("v74DcToastCfgRead", "Config read queued"), "ok");
          } catch (e) { toast(e.message, "err"); }
        });
        box.querySelector("#v59-cf-write")?.addEventListener("click", async () => {
          try {
            await fetchJson("/api/v59/config/write", { method: "POST", headers: authHeaders(), body: JSON.stringify({ agent_id: box.querySelector("#v59-cf-agent")?.value, target_kind: box.querySelector("#v59-cf-kind")?.value, key_or_path: box.querySelector("#v59-cf-key")?.value, value_name: box.querySelector("#v59-cf-valname")?.value, old_value: box.querySelector("#v59-cf-old")?.value, new_value: box.querySelector("#v59-cf-new")?.value }) });
            toast(t("v74DcToastCfgWrite", "Config write queued + snapshot saved"), "ok");
            renderBody();
          } catch (e) { toast(e.message, "err"); }
        });
        box.querySelectorAll("[data-v59-rb]").forEach((b) => b.addEventListener("click", async () => {
          try {
            await fetchJson("/api/v59/config/rollback", { method: "POST", headers: authHeaders(), body: JSON.stringify({ snapshot_id: b.dataset.v59Rb }) });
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
              <h4 style="margin:0">${ico("box", 14)} ${esc(t("v59AppsTitle", "Zero-Touch Software Deployment Catalog (19.5)"))}</h4>
              <select id="v59-app-agent" style="min-width:240px">${groupTargetOpts}</select>
            </div>
            <div style="padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--panel2);display:flex;flex-wrap:wrap;gap:6px;align-items:center">
              <select id="v59-cust-mgr" style="width:110px">
                <option value="winget">winget</option>
                <option value="choco">choco</option>
                <option value="apt">apt</option>
                <option value="brew">brew</option>
              </select>
              <input id="v59-cust-pkg" type="text" placeholder="${esc(t("v74DcPkgIdPh", "Package ID (e.g. sysinternals, VideoLAN.VLC, htop)"))}" style="flex:1.4;min-width:190px" />
              <input id="v59-cust-name" type="text" placeholder="${esc(t("v74DcDisplayNamePh", "Display Name (optional)"))}" style="flex:1;min-width:140px" />
              <button type="button" class="btn xs primary" id="v59-cust-install">${esc(t("v74DcInstallNow", "Install Now"))}</button>
              <button type="button" class="btn xs" id="v59-cust-add">${esc(t("v74DcAddToCatalog", "+ Add to Catalog"))}</button>
            </div>
            <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:8px">
              ${(cat.catalog || []).map((a) => `
                <div style="padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--panel2);display:flex;flex-direction:column;gap:6px">
                  <div style="font-weight:700;font-size:12.5px">${esc(a.name)} <span class="badge" style="font-size:10px">${esc(a.category)}</span></div>
                  <div class="hint" style="font-size:10.5px">${[a.winget && `winget:${a.winget}`, a.choco && `choco:${a.choco}`, a.apt && `apt:${a.apt}`, a.brew && `brew:${a.brew}`].filter(Boolean).join(" · ")}</div>
                  <div style="display:flex;gap:6px;margin-top:auto">
                    <button type="button" class="btn xs primary" data-app-act="install" data-app-id="${esc(a.id)}">${esc(t("v74DcInstall", "Install"))}</button>
                    <button type="button" class="btn xs" data-app-act="uninstall" data-app-id="${esc(a.id)}">${esc(t("v74DcUninstall", "Uninstall"))}</button>
                  </div>
                </div>
              `).join("")}
            </div>
          </div>
        `;
        box.querySelector("#v59-cust-install")?.addEventListener("click", async () => {
          const mgr = box.querySelector("#v59-cust-mgr")?.value || "winget";
          const pkg = (box.querySelector("#v59-cust-pkg")?.value || "").trim();
          if (!pkg) { toast(t("v74DcToastEnterPkg", "Enter a package ID first"), "err"); return; }
          const tgt = parseTarget(box.querySelector("#v59-app-agent")?.value);
          try {
            const r = await fetchJson("/api/v59/software/deploy", {
              method: "POST", headers: authHeaders(),
              body: JSON.stringify(Object.assign({ action: "install", custom_pkg: pkg, pkg_manager: mgr }, tgt)),
            });
            toast(t("v74DcToastQueuedPkgInstall", "Queued {mgr} install {pkg} on {n} endpoint(s)").replace("{mgr}", mgr).replace("{pkg}", pkg).replace("{n}", (r.deployment?.results || []).length), "ok");
          } catch (e) { toast(e.message, "err"); }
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
          try {
            const r = await fetchJson("/api/v59/software/deploy", {
              method: "POST", headers: authHeaders(),
              body: JSON.stringify(Object.assign({ app_id: b.dataset.appId, action: b.dataset.appAct }, tgt)),
            });
            toast(t("v74DcToastQueuedAct", "Queued {act} on {n} endpoint(s)").replace("{act}", b.dataset.appAct).replace("{n}", (r.deployment?.results || []).length), "ok");
          } catch (e) { toast(e.message, "err"); }
        }));
      } else if (activeTab === "usb") {
        box.innerHTML = `
          <div class="settings-card" style="margin:0;gap:10px">
            <h4 style="margin:0">${ico("shield", 14)} ${esc(t("v59UsbTitle", "USB & Removable Media Guard + Server Role Control (19.6)"))}</h4>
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
            await fetchJson("/api/v59/usb/policy", { method: "POST", headers: authHeaders(), body: JSON.stringify({ agent_id: box.querySelector("#v59-usb-agent")?.value, action: b.dataset.usbAct }) });
            toast(t("v74DcToastUsbQueued", "USB policy queued: {act}").replace("{act}", b.dataset.usbAct), "ok");
          } catch (e) { toast(e.message, "err"); }
        }));
        box.querySelector("#v59-usb-full-off")?.addEventListener("click", async () => {
          const ok = Boolean(box.querySelector("#v59-usb-hid-chk")?.checked);
          try {
            await fetchJson("/api/v59/usb/policy", { method: "POST", headers: authHeaders(), body: JSON.stringify({ agent_id: box.querySelector("#v59-usb-agent")?.value, action: "disable_all_usb_server", confirm_hid_lockout: ok }) });
            toast(t("v74DcToastUsbFullQueued", "Server-only full USB disable queued"), "ok");
          } catch (e) { toast(e.message, "err"); }
        });
      } else if (activeTab === "macos") {
        const post = await fetchJson("/api/v59/macos/posture").catch(() => ({ items: [] }));
        box.innerHTML = `
          <div class="settings-card" style="margin:0;gap:10px">
            <h4 style="margin:0">${ico("key", 14)} ${esc(t("v59MacTitle", "macOS FileVault Escrow & SIP / Gatekeeper / MDM Posture (19.7)"))}</h4>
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
            const r = await fetchJson("/api/v59/macos/filevault/reveal", { method: "POST", headers: authHeaders(), body: JSON.stringify({ agent_id: b.dataset.fvRev, reason: "RMM Console Reveal" }) });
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
})();
