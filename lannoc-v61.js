/* LAN NOC Phase 20 (v61) UI Module:
 * - 20.3 Unified Front-Page Omni-Search ("Search Everything Everywhere All at Once")
 * - 20.4 Configurable MSP Command Dashboard (Alternative First Page)
 * - 20.6 Multi-Tenant MSP Billing & Asset Seat Summary + CSV Export
 * - 20.7 Green Energy Power Scheduler (Settings + Stats Savings Card)
 * - 20.8 Air-Gapped / Offline Bundle Updater & USB Audit-Pull Sync (Settings → Backup)
 */
(() => {
  "use strict";
  const C = window.LanMapCore || {};
  const t = (k, fb) => (C.t ? C.t(k, fb) : (window.LanMapI18n?.t ? window.LanMapI18n.t(k) || fb : fb));
  const esc = (s) => (C.esc ? C.esc(s) : String(s == null ? "" : s).replace(/[&<>"']/g, (m) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[m])));
  const ico = (n, sz = 14) => (C.ico ? C.ico(n, sz) : (window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon(n, sz, true) : ""));
  const toast = (msg, ms = 2600) => (C.toast ? C.toast(msg, ms) : (window.showToast ? window.showToast(msg) : console.log("[LAN NOC]", msg)));
  const authHeaders = (extra = {}) => (C.authHeaders ? C.authHeaders(extra) : Object.assign({ "Content-Type": "application/json" }, extra));
  const fetchJson = async (url, opts = {}) => {
    if (C.fetchJson) return C.fetchJson(url, opts);
    const r = await fetch(url, opts);
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.error || ("HTTP " + r.status));
    return d;
  };

  // =========================================================================
  // 20.3 Unified Front-Page Omni-Search ("Search Everything Everywhere All at Once")
  // =========================================================================
  const OMNI_GROUPS = [
    ["devices", "v61OmniGrpDev", "Topology Devices", "network"],
    ["rmm_agents", "v61OmniGrpRmm", "RMM Endpoints", "monitor"],
    ["mdm_devices", "v61OmniGrpMdm", "MDM Devices", "smartphone"],
    ["tickets", "v61OmniGrpTkt", "Tickets & Change-Requests", "file"],
    ["wiki", "v61OmniGrpWiki", "Runbook Wiki", "book"],
    ["flows", "v61OmniGrpFlows", "Automation Flows", "zap"],
    ["alerts", "v61OmniGrpAlerts", "Alerts & Events", "bell"],
    ["customers", "v61OmniGrpCust", "Customers & Sites", "building"],
    ["settings", "v61OmniGrpSet", "Settings Cards", "settings"],
  ];

  function jumpToOmniItem(item) {
    closeOmniModal();
    if (!item) return;
    if (item.action === "focus_device") {
      document.getElementById("tab-map")?.click();
      setTimeout(() => {
        if (window.LanMapApp?.focusNode) window.LanMapApp.focusNode(item.id);
        else if (window.selectNodeById) window.selectNodeById(item.id);
      }, 150);
    } else if (item.action === "open_rmm_agent" || item.action === "open_rmm" || item.action === "open_customer") {
      document.getElementById("tab-rmm")?.click();
    } else if (item.action === "open_tickets" || item.action === "open_audit") {
      document.getElementById("tab-audit")?.click();
    } else if (item.action === "open_wiki") {
      document.getElementById("tab-tools")?.click();
    } else if (item.action === "open_flows") {
      document.getElementById("tab-flows")?.click();
    } else if (item.action === "open_audit_card") {
      document.getElementById("tab-audit")?.click();
      setTimeout(() => {
        const card = document.getElementById(item.id);
        if (card) {
          card.scrollIntoView({ behavior: "smooth", block: "center" });
          card.style.outline = "2px solid var(--accent, #0ea5e9)";
          setTimeout(() => { card.style.outline = ""; }, 1800);
        }
      }, 280);
    } else if (item.action === "open_settings_card") {
      document.getElementById("tab-settings")?.click();
      setTimeout(() => {
        const target = document.getElementById(item.id);
        // Open the category the card is really in; "all" if it has none, so it is never hidden.
        window._openSettingsCategory?.((target && (target.dataset.settingsCat || target.dataset.v26Cat)) || item.cat || "all");
        setTimeout(() => {
          const card = document.getElementById(item.id);
          if (card) {
            card.scrollIntoView({ behavior: "smooth", block: "center" });
            card.style.outline = "2px solid var(--accent, #0ea5e9)";
            setTimeout(() => { card.style.outline = ""; }, 1800);
          }
        }, 200);
      }, 120);
    }
  }

  function closeOmniModal() {
    const bd = document.getElementById("v61-omni-backdrop");
    if (bd) { bd.classList.remove("open"); bd.style.display = "none"; }
  }

  // Settings are searched in the page itself: every settings card that exists, by its title first and then by
  // everything written on it (labels, hints, options), the same as the search inside Settings. The server only
  // knew a short fixed list of cards, several of which no longer exist.
  function searchSettingsCards(q, limit) {
    const toks = String(q || "").toLowerCase().split(/\s+/).filter(Boolean);
    if (!toks.length) return [];
    const hits = [];
    document.querySelectorAll("#settings-view .settings-card[id]").forEach((card) => {
      const head = card.querySelector(".settings-card-head h2, .settings-card-head h3") || card.querySelector("h2, h3");
      let title = "";
      if (head) { const c = head.cloneNode(true); c.querySelectorAll("svg").forEach((x) => x.remove()); title = c.textContent; }
      title = title.replace(/\s+/g, " ").trim().slice(0, 90);
      if (!title) return;
      const extra = [...card.querySelectorAll("input[placeholder], option")].map((e) => e.placeholder || e.textContent).join(" ");
      const hay = (card.textContent + " " + extra + " " + card.id).toLowerCase();
      if (!toks.every((tk) => hay.includes(tk))) return;
      const tl = title.toLowerCase();
      const score = toks.every((tk) => tl.includes(tk)) ? 0 : (toks.some((tk) => tl.includes(tk)) ? 1 : 2);
      const hint = card.querySelector(".hint, p");
      hits.push({
        id: card.id, title, score, action: "open_settings_card",
        cat: card.dataset.settingsCat || card.dataset.v26Cat || "all",
        subtitle: (hint ? hint.textContent : "").replace(/\s+/g, " ").trim().slice(0, 120),
        status: t("v69OmniSetting", "setting"),
      });
    });
    hits.sort((a, b) => a.score - b.score || a.title.localeCompare(b.title));
    return hits.slice(0, limit);
  }

  let _omniTimer = null;
  async function runOmniQuery(q) {
    const out = document.getElementById("v61-omni-results");
    if (!out) return;
    out.innerHTML = `<div class="hint" style="padding:14px;text-align:center">${esc(t("v61OmniSearching", "Searching across LAN NOC..."))}</div>`;
    try {
      const res = await fetchJson("/api/v61/omni-search?limit=8&q=" + encodeURIComponent(q || ""));
      const groups = res.groups || {};
      const local = searchSettingsCards(q, 10);
      const audit = (groups.settings || []).filter((it) => it.action === "open_audit_card");
      groups.settings = local.concat(audit);
      res.total = Object.values(groups).reduce((n, arr) => n + (arr || []).length, 0);
      if (!res.total) {
        out.innerHTML = `<div class="hint" style="padding:18px;text-align:center">${esc(t("v61OmniNoRes", "No matches found. Try an IP, hostname, serial number, ticket keyword, or setting name (e.g. smtp, tray, pin)."))}</div>`;
        return;
      }
      const html = OMNI_GROUPS.map(([key, tk, fb, ic]) => {
        const arr = groups[key] || [];
        if (!arr.length) return "";
        return `
          <div style="margin-bottom:10px">
            <div style="font-size:11px;font-weight:700;text-transform:uppercase;color:var(--muted,#94a3b8);padding:4px 8px;display:flex;align-items:center;gap:6px">
              ${ico(ic, 13)}<span>${esc(t(tk, fb))}</span><span class="badge" style="font-size:10px">${arr.length}</span>
            </div>
            <div style="display:flex;flex-direction:column;gap:4px">
              ${arr.map((it, idx) => `
                <button type="button" class="v61-omni-item" data-grp="${esc(key)}" data-idx="${idx}"
                  style="display:flex;justify-content:space-between;align-items:center;gap:10px;width:100%;text-align:left;padding:8px 10px;border-radius:8px;border:1px solid var(--border,#334155);background:var(--panel-2,#111827);color:var(--text,#e2e8f0);cursor:pointer">
                  <div style="min-width:0">
                    <div style="font-weight:600;font-size:12.5px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(it.title)}</div>
                    ${it.subtitle ? `<div class="hint" style="font-size:11px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(it.subtitle)}</div>` : ""}
                  </div>
                  <span class="badge ${it.status === "online" ? "ok" : (it.status === "offline" || it.status === "critical" ? "err" : "")}" style="font-size:10px;flex-shrink:0">${esc(it.status || "")}</span>
                </button>`).join("")}
            </div>
          </div>`;
      }).join("");
      out.innerHTML = html;
      out.querySelectorAll(".v61-omni-item").forEach((btn) => {
        btn.addEventListener("click", () => {
          const grp = btn.dataset.grp;
          const idx = Number(btn.dataset.idx);
          const item = (groups[grp] || [])[idx];
          jumpToOmniItem(item);
        });
      });
    } catch (err) {
      out.innerHTML = `<div class="hint" style="padding:14px;color:#ef4444">${esc(err.message)}</div>`;
    }
  }

  function openOmniModal(initialQuery = "") {
    let bd = document.getElementById("v61-omni-backdrop");
    if (!bd) {
      bd = document.createElement("div");
      bd.id = "v61-omni-backdrop";
      bd.style.cssText = "position:fixed;inset:0;z-index:10020;background:rgba(2,6,23,0.72);backdrop-filter:blur(4px);display:none;align-items:flex-start;justify-content:center;padding:64px 16px 24px";
      bd.innerHTML = `
        <div style="width:min(760px,100%);max-height:80vh;display:flex;flex-direction:column;background:var(--panel,#0f172a);border:1px solid var(--border,#334155);border-radius:14px;box-shadow:0 24px 60px rgba(0,0,0,0.55);overflow:hidden">
          <div style="display:flex;align-items:center;gap:8px;padding:12px 14px;border-bottom:1px solid var(--border,#334155)">
            ${ico("search", 16)}
            <input type="text" id="v61-omni-input" autocomplete="off"
              placeholder="${esc(t("v61OmniPlaceholder", "Search everything: devices, RMM agents, MDM, tickets, wiki, flows, alerts, customers, settings..."))}"
              style="flex:1;background:transparent;border:none;outline:none;color:var(--text,#f8fafc);font-size:14px" />
            <span class="badge" style="font-size:10px">Ctrl+Shift+F</span>
            <button type="button" class="btn xs" id="v61-omni-close">✕</button>
          </div>
          <div id="v61-omni-results" style="padding:12px 14px;overflow-y:auto;flex:1"></div>
        </div>`;
      bd.addEventListener("click", (e) => { if (e.target === bd) closeOmniModal(); });
      document.body.appendChild(bd);
      bd.querySelector("#v61-omni-close")?.addEventListener("click", closeOmniModal);
      const inp = bd.querySelector("#v61-omni-input");
      inp?.addEventListener("input", () => {
        clearTimeout(_omniTimer);
        _omniTimer = setTimeout(() => runOmniQuery(inp.value), 160);
      });
      inp?.addEventListener("keydown", (e) => {
        if (e.key === "Escape") closeOmniModal();
      });
    }
    bd.style.display = "flex";
    bd.classList.add("open");
    const inp = bd.querySelector("#v61-omni-input");
    if (inp) {
      if (initialQuery) inp.value = initialQuery;
      setTimeout(() => { inp.focus(); inp.select(); }, 30);
      runOmniQuery(inp.value);
    }
  }

  function mountOmniSearchButton() {
    let btn = document.getElementById("v61-omni-btn");
    if (btn) {
      btn.title = t("v61OmniBtnTip", "Search everything across Devices, RMM, MDM, Tickets, Wiki, Flows, Alerts & Settings (Ctrl+Shift+F)");
      btn.innerHTML = `${ico("search", 13)}<span>${esc(t("v61OmniBtn", "Search All"))}</span>`;
      return;
    }
    // In the toolbar next to Admin (it used to sit in the tab bar, which made the tabs overflow).
    const lock = document.getElementById("btn-auth-lock");
    const searchEl = document.getElementById("search");
    const anchor = lock || searchEl;
    if (!anchor || !anchor.parentNode) return;
    btn = document.createElement("button");
    btn.type = "button";
    btn.id = "v61-omni-btn";
    btn.className = lock ? "btn" : "btn xs";
    btn.style.cssText = "display:inline-flex;align-items:center;gap:5px;white-space:nowrap";
    btn.title = t("v61OmniBtnTip", "Search everything across Devices, RMM, MDM, Tickets, Wiki, Flows, Alerts & Settings (Ctrl+Shift+F)");
    btn.innerHTML = `${ico("search", 13)}<span>${esc(t("v61OmniBtn", "Search All"))}</span>`;
    btn.addEventListener("click", () => openOmniModal(""));
    anchor.parentNode.insertBefore(btn, anchor);
  }
  window.addEventListener("lanmap:langchange", () => {
    mountOmniSearchButton();
    const mspTab = document.getElementById("tab-msp");
    if (mspTab) mspTab.innerHTML = `${ico("shield", 13)}<span>${esc(t("v61TabMsp", "MSP"))}</span>`;
  });

  window.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.shiftKey && e.key.toLowerCase() === "f") {
      e.preventDefault();
      openOmniModal("");
    }
  });

  // =========================================================================
  // 20.4 Configurable MSP Command Dashboard + 20.6 Multi-Tenant MSP Billing
  // =========================================================================
  function hideMspView() {
    const v = document.getElementById("v61-msp-view");
    if (v) v.classList.add("hidden");
    document.getElementById("tab-msp")?.classList.remove("active");
  }

  async function openMspDashboard() {
    // Hide all other standard views cleanly
    ["map-view", "table-view", "rack-view", "ipam-view", "zigbee-view", "services-view",
      "campus-view", "stats-view", "audit-view", "flows-view", "rmm-view", "tools-view", "settings-view"
    ].forEach((id) => document.getElementById(id)?.classList.add("hidden"));
    document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
    document.getElementById("tab-msp")?.classList.add("active");

    let view = document.getElementById("v61-msp-view");
    if (!view) {
      view = document.createElement("div");
      view.id = "v61-msp-view";
      view.style.cssText = "padding:16px 20px 64px;max-width:1460px;margin:0 auto;overflow-y:auto";
      const mapEl = document.getElementById("map-view");
      if (mapEl && mapEl.parentNode) mapEl.parentNode.insertBefore(view, mapEl);
      else document.body.appendChild(view);
    }
    view.classList.remove("hidden");
    view.innerHTML = `<div class="hint" style="padding:24px">${esc(t("v61MspLoading", "Loading MSP Command Dashboard..."))}</div>`;

    try {
      const [dash, billing] = await Promise.all([
        fetchJson("/api/v61/msp-dashboard"),
        fetchJson("/api/v61/msp-billing/summary"),
      ]);
      const fl = dash.fleet || {};
      const pa = dash.patching || {};
      const se = dash.security || {};
      const op = dash.operations || {};
      const custs = dash.customers || [];
      const bRows = billing.customers || [];

      const kpiCard = (label, val, sub, color) => `
        <div style="background:var(--panel,#0f172a);border:1px solid var(--border,#334155);border-left:4px solid ${color};border-radius:10px;padding:12px 14px">
          <div style="font-size:11px;color:var(--muted,#94a3b8);font-weight:600;text-transform:uppercase">${esc(label)}</div>
          <div style="font-size:24px;font-weight:800;margin:4px 0;color:${color}">${esc(val)}</div>
          <div class="hint" style="font-size:11.5px">${esc(sub)}</div>
        </div>`;

      view.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;margin-bottom:14px">
          <div>
            <h2 style="margin:0;display:flex;align-items:center;gap:8px">${ico("shield", 20)}<span>${esc(t("v61MspTitle", "MSP Command Dashboard"))}</span></h2>
            <div class="hint" style="font-size:12px">${esc(t("v61MspSub", "Fleet-wide patch compliance, security posture, customer health, and monthly billable seats."))}</div>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap">
            <button type="button" class="btn xs" id="v61-msp-omni">${ico("search", 13)} ${esc(t("v61OmniBtn", "Search All"))}</button>
            <button type="button" class="btn xs" id="v61-msp-go-map">${ico("network", 13)} ${esc(t("v61MspOpenMap", "Open LAN Map"))}</button>
            <button type="button" class="btn xs primary" id="v61-msp-ref">↻ ${esc(t("v61Refresh", "Refresh"))}</button>
          </div>
        </div>

        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:12px;margin-bottom:18px">
          ${kpiCard(
            t("v61KpiPatch", "Patch Compliance"),
            `${pa.patch_compliance_pct ?? 100}%`,
            `${pa.not_updated_pct ?? 0}% ${t("v61NeedUpdates", "need updates")} · ${pa.critical_patches_total ?? 0} ${t("v61Critical", "critical")}`,
            (pa.not_updated_pct || 0) > 20 ? "#ef4444" : ((pa.not_updated_pct || 0) > 0 ? "#f59e0b" : "#22c55e")
          )}
          ${kpiCard(
            t("v61KpiFleet", "Managed Endpoints"),
            `${fl.online_agents ?? 0} / ${fl.total_agents ?? 0}`,
            `${fl.offline_agents ?? 0} ${t("v61Offline", "offline")} · ${fl.stale_agents_7d ?? 0} ${t("v61Stale7d", "stale (>7d)")} · ${fl.mdm_devices ?? 0} MDM`,
            "#0ea5e9"
          )}
          ${kpiCard(
            t("v61KpiSec", "AV & Disk Encryption"),
            `${se.encryption_compliant_pct ?? 100}%`,
            `AV ${se.av_protected_pct ?? 100}% · ${se.active_critical_alerts ?? 0} ${t("v61CritAlerts", "critical alerts")}`,
            (se.encryption_compliant_pct || 100) < 80 ? "#f59e0b" : "#22c55e"
          )}
          ${kpiCard(
            t("v61KpiOps", "Tickets & Warranties"),
            `${op.open_tickets ?? 0} ${t("v61Open", "open")}`,
            `${op.sla_breaches ?? 0} ${t("v61SlaBreach", "SLA/critical")} · ${op.expiring_warranties_90d ?? 0} ${t("v61ExpWar", "warranties <90d")}`,
            (op.sla_breaches || 0) > 0 ? "#ef4444" : "#a855f7"
          )}
        </div>

        <div style="margin-bottom:18px">
          <div style="font-weight:700;font-size:13.5px;margin-bottom:8px;display:flex;align-items:center;gap:6px">
            ${ico("building", 15)}<span>${esc(t("v61CustHealthHead", "Per-Customer Health Cards"))}</span>
            <span class="badge">${custs.length}</span>
          </div>
          <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:10px">
            ${custs.length ? custs.map((c) => `
              <div class="v61-cust-card" data-cid="${esc(c.customer_id)}" style="background:var(--panel,#0f172a);border:1px solid var(--border,#334155);border-radius:10px;padding:12px;cursor:pointer">
                <div style="display:flex;justify-content:space-between;align-items:center;gap:6px">
                  <strong style="font-size:13px">${esc(c.name)}</strong>
                  <span class="badge ${c.status === "healthy" ? "ok" : (c.status === "critical" ? "err" : "")}">${c.health_score}%</span>
                </div>
                <div class="hint" style="font-size:11.5px;margin-top:6px">
                  ${c.online}/${c.agents} ${esc(t("v61Online", "online"))} · ${esc(t("v61PatchShort", "Patches"))} ${c.patch_compliance_pct}% · ${c.open_tickets} ${esc(t("v61TicketsShort", "tickets"))}
                </div>
              </div>`).join("") : `<div class="hint">${esc(t("v61NoCustomers", "No customers or enrolled RMM agents yet. Enroll an endpoint in RMM to populate live fleet health."))}</div>`}
          </div>
        </div>

        <div style="background:var(--panel,#0f172a);border:1px solid var(--border,#334155);border-radius:12px;padding:14px">
          <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px">
            <div>
              <strong style="font-size:13.5px">${ico("file", 15)} ${esc(t("v61BillTitle", "Multi-Tenant MSP Billing & Asset Seat Summary"))} (${esc(billing.month || "")})</strong>
              <div class="hint" style="font-size:11.5px">${billing.total_seats || 0} ${esc(t("v61TotalSeats", "billable seats"))} · ${esc(t("v61EstMonthly", "Est. Monthly Total"))}: <strong>${Number(billing.grand_total || 0).toFixed(2)} ${esc(billing.currency || "EUR")}</strong></div>
            </div>
            <div style="display:flex;gap:6px;flex-wrap:wrap">
              <button type="button" class="btn xs" id="v61-bill-rates-tog">${ico("settings", 12)} ${esc(t("v62BillRatesBtn", "Billing Rates"))}</button>
              <a class="btn xs primary" href="/api/v61/msp-billing/export.csv" download>${esc(t("v61BillExportCsv", "Export Billing CSV"))}</a>
              <button type="button" class="btn xs" id="v61-bill-print">${esc(t("v61BillPrint", "Print / PDF"))}</button>
            </div>
          </div>
          <div id="v61-bill-rates-box" style="display:none;margin-bottom:12px;padding:10px;border:1px solid var(--border,#334155);border-radius:8px;background:var(--panel-2,#111827)">
            <div style="font-size:11.5px;font-weight:600;margin-bottom:6px">${esc(t("v62BillRatesHead", "Monthly Unit Prices per Seat"))}</div>
            <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:8px;align-items:end;font-size:11.5px">
              <label>Currency<input id="v61-br-cur" type="text" value="${esc(billing.currency || "EUR")}" style="width:100%" /></label>
              <label>Server<input id="v61-br-srv" type="number" step="0.5" min="0" value="${Number(billing.rates?.server ?? 25)}" style="width:100%" /></label>
              <label>Workstation<input id="v61-br-wks" type="number" step="0.5" min="0" value="${Number(billing.rates?.workstation ?? 8)}" style="width:100%" /></label>
              <label>Network Gear<input id="v61-br-net" type="number" step="0.5" min="0" value="${Number(billing.rates?.network_gear ?? 12)}" style="width:100%" /></label>
              <label>Backup<input id="v61-br-bak" type="number" step="0.5" min="0" value="${Number(billing.rates?.backup_seat ?? 10)}" style="width:100%" /></label>
              <label>MDM<input id="v61-br-mdm" type="number" step="0.5" min="0" value="${Number(billing.rates?.mdm_device ?? 4)}" style="width:100%" /></label>
              <button type="button" class="btn xs primary" id="v61-br-save">${esc(t("v24SaveBtn", "Save"))}</button>
            </div>
          </div>
          <div style="overflow-x:auto">
            <table style="width:100%;border-collapse:collapse;font-size:12px">
              <thead>
                <tr style="border-bottom:1px solid var(--border,#334155);text-align:left;color:var(--muted,#94a3b8)">
                  <th style="padding:6px 8px">${esc(t("v61BillCust", "Customer"))}</th>
                  <th style="padding:6px 8px">${esc(t("v61BillSrv", "Servers"))}</th>
                  <th style="padding:6px 8px">${esc(t("v61BillWks", "Workstations"))}</th>
                  <th style="padding:6px 8px">${esc(t("v61BillNet", "Network Gear"))}</th>
                  <th style="padding:6px 8px">${esc(t("v61BillBak", "Backup"))}</th>
                  <th style="padding:6px 8px">MDM</th>
                  <th style="padding:6px 8px">${esc(t("v61BillSeats", "Seats"))}</th>
                  <th style="padding:6px 8px;text-align:right">${esc(t("v61BillTotal", "Monthly"))} (${esc(billing.currency || "EUR")})</th>
                </tr>
              </thead>
              <tbody>
                ${bRows.length ? bRows.map((r) => `
                  <tr style="border-bottom:1px solid rgba(148,163,184,0.12)">
                    <td style="padding:6px 8px;font-weight:600">${esc(r.customer_name)}</td>
                    <td style="padding:6px 8px">${r.servers}</td>
                    <td style="padding:6px 8px">${r.workstations}</td>
                    <td style="padding:6px 8px">${r.network_gear}</td>
                    <td style="padding:6px 8px">${r.backup_seats}</td>
                    <td style="padding:6px 8px">${r.mdm_devices}</td>
                    <td style="padding:6px 8px"><strong>${r.total_seats}</strong></td>
                    <td style="padding:6px 8px;text-align:right;font-weight:700">${Number(r.monthly_total || 0).toFixed(2)}</td>
                  </tr>`).join("") : `<tr><td colspan="8" class="hint" style="padding:10px">${esc(t("v61BillEmpty", "No billable assets recorded yet."))}</td></tr>`}
              </tbody>
            </table>
          </div>
        </div>
      `;

      view.querySelector("#v61-msp-ref")?.addEventListener("click", openMspDashboard);
      view.querySelector("#v61-msp-omni")?.addEventListener("click", () => openOmniModal(""));
      view.querySelector("#v61-msp-go-map")?.addEventListener("click", () => { hideMspView(); document.getElementById("tab-map")?.click(); });
      view.querySelector("#v61-bill-print")?.addEventListener("click", () => window.print());
      view.querySelector("#v61-bill-rates-tog")?.addEventListener("click", () => {
        const bx = view.querySelector("#v61-bill-rates-box");
        if (bx) bx.style.display = bx.style.display === "none" ? "block" : "none";
      });
      view.querySelector("#v61-br-save")?.addEventListener("click", async () => {
        try {
          await fetchJson("/api/v61/msp-billing/rates", {
            method: "POST",
            headers: authHeaders(),
            body: JSON.stringify({
              currency: view.querySelector("#v61-br-cur")?.value || "EUR",
              server: Number(view.querySelector("#v61-br-srv")?.value || 0),
              workstation: Number(view.querySelector("#v61-br-wks")?.value || 0),
              network_gear: Number(view.querySelector("#v61-br-net")?.value || 0),
              backup_seat: Number(view.querySelector("#v61-br-bak")?.value || 0),
              mdm_device: Number(view.querySelector("#v61-br-mdm")?.value || 0),
            }),
          });
          toast(t("v61Saved", "Saved"));
          openMspDashboard();
        } catch (e) { toast(e.message); }
      });
      view.querySelectorAll(".v61-cust-card").forEach((c) => c.addEventListener("click", () => {
        hideMspView();
        document.getElementById("tab-rmm")?.click();
      }));
    } catch (err) {
      view.innerHTML = `<div class="hint" style="padding:20px;color:#ef4444">${esc(err.message)}</div>`;
    }
  }

  function isMspTabVisible() {
    try { return localStorage.getItem("lanmap_show_msp_tab_v1") === "1"; } catch (_) { return false; }
  }

  function applyMspTabVisibility(forceShow = false) {
    const btn = document.getElementById("tab-msp");
    if (!btn) return;
    const show = forceShow || isMspTabVisible();
    btn.classList.toggle("hidden", !show);
    const cb1 = document.getElementById("v61-msp-tab-vis");
    if (cb1) cb1.checked = show;
    const cb2 = document.getElementById("p17-vis-msp");
    if (cb2) cb2.checked = show;
  }
  window._v61ApplyMspTabVisibility = applyMspTabVisibility;

  function mountMspTab() {
    if (document.getElementById("tab-msp")) return;
    const mapTab = document.getElementById("tab-map");
    if (!mapTab || !mapTab.parentNode) return;
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "tab-btn" + (isMspTabVisible() ? "" : " hidden");
    btn.id = "tab-msp";
    btn.style.cssText = "display:inline-flex;align-items:center;gap:5px";
    btn.innerHTML = `${ico("shield", 13)}<span>${esc(t("v61TabMsp", "MSP"))}</span>`;
    btn.title = t("v61MspTitle", "MSP Command Dashboard");
    btn.addEventListener("click", openMspDashboard);
    mapTab.parentNode.insertBefore(btn, mapTab.nextSibling);

    // Hide MSP view whenever any other tab is clicked
    document.querySelectorAll(".tab-btn").forEach((tb) => {
      if (tb.id !== "tab-msp") tb.addEventListener("click", hideMspView);
    });
  }

  // =========================================================================
  // Settings Cards: Default Home View (20.4), Green Energy (20.7), Air-Gap USB (20.8)
  // =========================================================================
  async function renderHomeViewSettingsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v61-homeview-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "settings-v61-homeview-card";
      card.className = "settings-card hidden";
      card.dataset.v26Cat = "appearance";
      card.dataset.settingsCat = "appearance";
      grid.appendChild(card);
      window._refreshSettingsHub?.();
    }
    let cfg = { default_home_view: "map" };
    try { cfg = await fetchJson("/api/v61/home-view"); } catch (_) {}
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>${ico("shield", 16)} ${esc(t("v61HomeViewTitle", "Default Home View (LAN Map vs MSP Command Dashboard)"))}</h3>
      </div>
      <div class="hint" style="font-size:12px;margin-bottom:8px">${esc(t("v61HomeViewDesc", "Choose which landing page opens first when launching LAN NOC. You can switch anytime using the top Map / MSP tabs."))}</div>
      <div style="display:flex;flex-direction:column;gap:8px">
        <label class="check-row" style="font-size:12px">
          <input type="checkbox" id="v61-msp-tab-vis" ${isMspTabVisible() || cfg.default_home_view === "msp" ? "checked" : ""} />
          <span>${esc(t("v62ShowMspTab", "Show MSP Command Dashboard Tab in Top Bar (off by default)"))}</span>
        </label>
        <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
          <select id="v61-hv-sel" style="min-width:240px">
            <option value="map" ${cfg.default_home_view !== "msp" ? "selected" : ""}>${esc(t("v61HomeOptMap", "LAN Topology Map (Default)"))}</option>
            <option value="msp" ${cfg.default_home_view === "msp" ? "selected" : ""}>${esc(t("v61HomeOptMsp", "MSP Command Dashboard (Fleet KPIs & Billing)"))}</option>
          </select>
          <button type="button" class="btn xs primary" id="v61-hv-save">${esc(t("v24SaveBtn", "Save"))}</button>
          <button type="button" class="btn xs" id="v61-hv-open">${esc(t("v61MspTitle", "MSP Command Dashboard"))} ↗</button>
        </div>
      </div>`;
    card.querySelector("#v61-msp-tab-vis")?.addEventListener("change", (ev) => {
      try { localStorage.setItem("lanmap_show_msp_tab_v1", ev.target.checked ? "1" : "0"); } catch (_) {}
      applyMspTabVisibility(ev.target.checked);
    });
    card.querySelector("#v61-hv-save")?.addEventListener("click", async () => {
      const dv = card.querySelector("#v61-hv-sel")?.value || "map";
      const showTab = Boolean(card.querySelector("#v61-msp-tab-vis")?.checked) || dv === "msp";
      try { localStorage.setItem("lanmap_show_msp_tab_v1", showTab ? "1" : "0"); } catch (_) {}
      applyMspTabVisibility(showTab);
      try {
        await fetchJson("/api/v61/home-view", { method: "POST", headers: authHeaders(), body: JSON.stringify({ default_home_view: dv }) });
        toast(t("v61Saved", "Saved"));
      } catch (e) { toast(e.message); }
    });
    card.querySelector("#v61-hv-open")?.addEventListener("click", openMspDashboard);
  }

  async function renderGreenEnergySettingsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v61-green-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "settings-v61-green-card";
      card.className = "settings-card hidden";
      card.dataset.v26Cat = "automation";
      card.dataset.settingsCat = "automation";
      grid.appendChild(card);
      window._refreshSettingsHub?.();
    }
    let data = { schedules: [], totals: {} };
    try { data = await fetchJson("/api/v61/green-energy/schedules"); } catch (_) {}
    const tot = data.totals || {};
    const list = data.schedules || [];
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>${ico("zap", 16)} ${esc(t("v61GreenTitle", "Green Energy Power Scheduler (Shutdown + Morning WoL)"))}</h3>
        <span class="badge ok">${tot.monthly_kwh_saved || 0} kWh/mo · ${tot.monthly_cost_saved || 0} ${esc(tot.currency || "EUR")}/mo</span>
      </div>
      <div class="hint" style="font-size:12px;margin-bottom:8px">${esc(t("v61GreenDesc", "Schedule off-hours shutdown/sleep and morning Wake-on-LAN for lab servers or workstations with estimated kWh, cost, and CO₂ savings."))}</div>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:6px;margin-bottom:8px">
        <input type="text" id="v61-grn-name" placeholder="${esc(t("v61GreenNamePh", "Schedule name"))}" />
        <input type="text" id="v61-grn-targets" placeholder="${esc(t("v61GreenTargetsPh", "MACs or Hostnames (comma-sep)"))}" />
        <input type="time" id="v61-grn-off" value="20:00" title="Shutdown time" />
        <input type="time" id="v61-grn-on" value="07:00" title="Wake-on-LAN time" />
        <input type="number" id="v61-grn-watts" value="65" min="1" placeholder="Watts/dev" />
        <button type="button" class="btn xs primary" id="v61-grn-add">+ ${esc(t("v61GreenAdd", "Add Schedule"))}</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:5px">
        ${list.map((s) => `
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 8px;border:1px solid var(--border,#334155);border-radius:8px;font-size:11.5px;flex-wrap:wrap">
            <div>
              <strong>${esc(s.name)}</strong> · ${esc(s.shutdown_time)} → ${esc(s.wake_time)} (${(s.targets || []).length} targets)
              <span class="badge ok">${s.savings?.monthly_kwh_saved || 0} kWh/mo · ${s.savings?.annual_co2_kg_saved || 0} kg CO₂/yr</span>
            </div>
            <div style="display:flex;gap:4px">
              <button type="button" class="btn xs v61-grn-dry" data-id="${esc(s.id)}">${esc(t("v61DryRun", "Dry-Run"))}</button>
              <button type="button" class="btn xs v61-grn-del" data-id="${esc(s.id)}">✕</button>
            </div>
          </div>`).join("") || `<div class="hint" style="font-size:11.5px">${esc(t("v61GreenEmpty", "No green power schedules yet."))}</div>`}
      </div>`;
    card.querySelector("#v61-grn-add")?.addEventListener("click", async () => {
      const payload = {
        name: card.querySelector("#v61-grn-name")?.value || "Off-Hours Saver",
        targets: card.querySelector("#v61-grn-targets")?.value || "",
        shutdown_time: card.querySelector("#v61-grn-off")?.value || "20:00",
        wake_time: card.querySelector("#v61-grn-on")?.value || "07:00",
        watts_per_device: Number(card.querySelector("#v61-grn-watts")?.value || 65),
      };
      try {
        await fetchJson("/api/v61/green-energy/save", { method: "POST", headers: authHeaders(), body: JSON.stringify(payload) });
        toast(t("v61Saved", "Saved"));
        renderGreenEnergySettingsCard();
      } catch (e) { toast(e.message); }
    });
    card.querySelectorAll(".v61-grn-dry").forEach((b) => b.addEventListener("click", async () => {
      try {
        const r = await fetchJson("/api/v61/green-energy/run", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: b.dataset.id, action: "wake", dry_run: true }) });
        toast(`Dry-Run OK: ${r.target_count} target(s) simulated`);
      } catch (e) { toast(e.message); }
    }));
    card.querySelectorAll(".v61-grn-del").forEach((b) => b.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v61/green-energy/delete", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: b.dataset.id }) });
        renderGreenEnergySettingsCard();
      } catch (e) { toast(e.message); }
    }));
  }

  async function renderAirgapSettingsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v61-airgap-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "settings-v61-airgap-card";
      card.className = "settings-card hidden";
      card.dataset.v26Cat = "backups";
      card.dataset.settingsCat = "backups";
      grid.appendChild(card);
      window._refreshSettingsHub?.();
    }
    let sitesData = { sites: [] };
    try { sitesData = await fetchJson("/api/v61/airgap/sites"); } catch (_) {}
    const sites = sitesData.sites || [];
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>${ico("hard-drive", 16)} ${esc(t("v61AirgapTitle", "Air-Gapped Offline Bundle & USB Audit-Pull Sync"))}</h3>
        <span class="badge">${sites.length} ${esc(t("v61AirgapSites", "imported sites"))}</span>
      </div>
      <div class="hint" style="font-size:12px;margin-bottom:8px">${esc(t("v61AirgapDesc", "Export a SHA-256 verifiable USB Audit-Pull bundle from an air-gapped LAN NOC instance, or import a bundle here for centralized auditing."))}</div>
      <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:10px">
        <input type="text" id="v61-ag-tag" value="airgap-site-1" placeholder="${esc(t("v61AirgapTagPh", "Site tag (e.g. ot-plant-a)"))}" style="width:180px" />
        <button type="button" class="btn xs primary" id="v61-ag-export">${esc(t("v61AirgapExport", "Export USB Audit Bundle (.json)"))}</button>
        <label class="btn xs" style="cursor:pointer;margin:0">
          ${esc(t("v61AirgapImport", "Import USB Audit Bundle"))}
          <input type="file" id="v61-ag-file" accept=".json,application/json" style="display:none" />
        </label>
      </div>
      <div style="display:flex;flex-direction:column;gap:5px">
        ${sites.map((s) => `
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 8px;border:1px solid var(--border,#334155);border-radius:8px;font-size:11.5px;flex-wrap:wrap">
            <div>
              <strong>${esc(s.site_tag)}</strong> <span class="badge ok">SHA-256 ✓</span>
              <span class="hint">· ${s.node_count || 0} nodes · ${s.audit_entry_count || 0} audit entries · v${esc(s.app_version || "")}</span>
            </div>
            <span class="hint" style="font-size:10.5px">${esc((window.LanMapI18n?.formatTs?.(s.imported_at) ?? (s.imported_at || "").slice(0, 19).replace("T", " ")))}</span>
          </div>`).join("") || `<div class="hint" style="font-size:11.5px">${esc(t("v61AirgapNone", "No air-gapped remote site bundles imported yet."))}</div>`}
      </div>`;
    card.querySelector("#v61-ag-export")?.addEventListener("click", async () => {
      const tag = (card.querySelector("#v61-ag-tag")?.value || "airgap-site").trim();
      try {
        const bundle = await fetchJson("/api/v61/airgap/export-audit?site_tag=" + encodeURIComponent(tag));
        const blob = new Blob([JSON.stringify(bundle, null, 2)], { type: "application/json" });
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = `lannoc-usb-audit-${tag.replace(/[^a-z0-9_-]/gi, "_")}.json`;
        a.click();
        toast(t("v61AirgapExported", "SHA-256 verified USB Audit Bundle downloaded"));
      } catch (e) { toast(e.message); }
    });
    card.querySelector("#v61-ag-file")?.addEventListener("change", async (ev) => {
      const f = ev.target.files?.[0];
      if (!f) return;
      try {
        const txt = await f.text();
        const obj = JSON.parse(txt);
        const res = await fetchJson("/api/v61/airgap/import-audit", { method: "POST", headers: authHeaders(), body: JSON.stringify(obj) });
        toast(`Imported ${res.site?.site_tag || "site"} (SHA-256 verified)`);
        renderAirgapSettingsCard();
      } catch (e) { toast("Import failed: " + e.message); }
      ev.target.value = "";
    });
  }

  // =========================================================================
  // Bootstrap
  // =========================================================================
  async function init() {
    mountOmniSearchButton();
    mountMspTab();
    renderHomeViewSettingsCard();
    renderGreenEnergySettingsCard();
    renderAirgapSettingsCard();
    document.getElementById("tab-settings")?.addEventListener("click", () => {
      setTimeout(() => {
        renderHomeViewSettingsCard();
        renderGreenEnergySettingsCard();
        renderAirgapSettingsCard();
      }, 150);
    });
    // Check Default Home View preference on initial load
    try {
      const hv = await fetchJson("/api/v61/home-view");
      if (hv && hv.default_home_view === "msp") {
        applyMspTabVisibility(true);
        if (!location.hash.includes("wallboard")) setTimeout(openMspDashboard, 350);
      }
    } catch (_) {}
  }

  window.LanMapV61 = { openOmniModal, openMspDashboard };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(init, 250));
  else setTimeout(init, 250);
})();
