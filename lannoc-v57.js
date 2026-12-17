/* LAN NOC Phase 17 UI Module (lannoc-v57.js):
 * - 17.1 Built-In Ticketing Lite & Two-Way PSA Webhooks
 * - 17.2 Network Switch/Router Config Backup & Drift Detection
 * - 17.3 Per-Customer & Site-Specific Public / Password-Protected Status Pages
 * - 17.4 Local AI Root-Cause Correlator
 * - 17.5 Native macOS Rust RMM Agent Installer (launchd)
 * - 17.6 Active-Passive HA Failover Config & Health Probe
 * - 17.7 Single-User Top-Bar Feature Visibility + Dynamic Per-User-Group RBAC (Tabs, Scripts, Sidebar Panels, Settings Lock)
 * - 17.8 Unified Scheduled Reports Center (6 MSP/RMM Reports)
 */
(function () {
  "use strict";
  const ico = (name, sz = 14) => (window.LanMapUI?.icon?.(name, sz) || window.LanMapIcons?.svgIcon?.(name, sz) || "");

  const t = (k, fb) => {
    try {
      const fn = window.LanMapI18n && window.LanMapI18n.t;
      if (fn) {
        const res = fn(k, fb);
        if (res && res !== k) return res;
      }
    } catch (_) {}
    return fb || k;
  };
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  // A schedule's UTC run hour as a clock time in the user's own zone (Settings > My preferences), e.g. "09:00".
  function utcHourLocal(h) {
    const n = new Date();
    const d = new Date(Date.UTC(n.getUTCFullYear(), n.getUTCMonth(), n.getUTCDate(), Number(h) || 0, 0, 0));
    return window.LanMapI18n?.formatTime ? window.LanMapI18n.formatTime(d, { second: undefined }) : d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  }

  function activeGroupId() {
    try { return localStorage.getItem("lanmap_rmm_active_group") || "ugrp_admins"; } catch (_) { return "ugrp_admins"; }
  }

  function authHeaders(extra) {
    const h = Object.assign({ "Content-Type": "application/json", "X-LanMap-Rmm-Group": activeGroupId() }, extra || {});
    try {
      const tok = sessionStorage.getItem("lanmap_auth_token_v1") || localStorage.getItem("lanmap_admin_token_v1") || "";
      if (tok) h["X-LanMap-Token"] = tok;
    } catch (_) {}
    return h;
  }

  async function apiGet(url) {
    const r = await fetch(url, { headers: authHeaders() });
    return await r.json();
  }

  async function apiPost(url, body) {
    const r = await fetch(url, { method: "POST", headers: authHeaders(), body: JSON.stringify(body || {}) });
    const data = await r.json().catch(() => ({ ok: false, error: "HTTP " + r.status }));
    data._status = r.status;
    return data;
  }

  // -------------------------------------------------------------------------
  // 17.7 Top-Bar Visibility + Dynamic Per-Group RBAC Enforcement
  // -------------------------------------------------------------------------
  const TAB_MAP = [
    { id: "table",    el: "tab-table",    labelKey: "ui.p17TabTable",    fb: "Table" },
    { id: "rack",     el: "tab-rack",     labelKey: "ui.p17TabRack",     fb: "Rack" },
    { id: "ipam",     el: "tab-ipam",     labelKey: "ui.p17TabIpam",     fb: "IPAM" },
    { id: "zigbee",   el: "tab-zigbee",   labelKey: "ui.p17TabIot",      fb: "IoT" },
    { id: "services", el: "tab-services", labelKey: "ui.p17TabServices", fb: "Services" },
    { id: "campus",   el: "tab-campus",   labelKey: "ui.p17TabCampus",   fb: "Campus" },
    { id: "stats",    el: "tab-stats",    labelKey: "ui.p17TabStats",    fb: "Stats" },
    { id: "audit",    el: "tab-audit",    labelKey: "ui.p17TabAudit",    fb: "Audit" },
    { id: "rmm",      el: "tab-rmm",      labelKey: "ui.p17TabRmm",      fb: "RMM" },
    { id: "tools",    el: "tab-tools",    labelKey: "ui.p17TabTools",    fb: "Tools" },
  ];

  const SIDEBAR_PANELS = [
    { id: "diagnostics", fb: "Live Diagnostics (Ping/Port/DNS)", sel: "[data-panel='diagnostics']" },
    { id: "ansible",     fb: "Ansible & Ad-Hoc",                 sel: "[data-panel='ansible']" },
    { id: "docker",      fb: "Docker Containers",                sel: "[data-panel='docker']" },
    { id: "ups",         fb: "UPS / Power (NUT)",                sel: "[data-panel='ups']" },
    { id: "rmm_quick",   fb: "LAN NOC RMM Quick-Actions",        sel: "#v56-insp-rmm-box" },
    { id: "device_edit", fb: "Device Edit & Delete Controls",    sel: "#btn-del-node, #btn-rewire-from, [data-panel='device_edit']" },
  ];

  let _cachedVisibility = { hidden_tabs: [] };
  let _cachedGroups = [];

  function getActiveGroupObj() {
    const gid = activeGroupId();
    return _cachedGroups.find((g) => g.id === gid) || null;
  }

  function applyVisibilityAndRbac() {
    const hiddenGlobal = new Set((_cachedVisibility && _cachedVisibility.hidden_tabs) || []);
    const grp = getActiveGroupObj();
    const grpTabs = grp && Array.isArray(grp.visible_tabs) ? new Set(grp.visible_tabs) : null;
    const canSettings = !grp || grp.id === "ugrp_admins" || Boolean(grp.permissions && grp.permissions.settings_access);

    // 1. Apply tab visibility (Map is ALWAYS visible; Settings obeys canSettings only)
    for (const item of TAB_MAP) {
      const hidden = hiddenGlobal.has(item.id) || (grpTabs && !grpTabs.has(item.id));
      const btn = document.getElementById(item.el);
      if (btn) btn.style.display = hidden ? "none" : "";
      document.querySelectorAll(`[data-sidebar-tab="${item.id}"], [data-tab="${item.id}"]`).forEach((el) => {
        if (el.id !== "tab-map" && el.id !== "tab-settings") el.style.display = hidden ? "none" : "";
      });
    }
    const setBtn = document.getElementById("tab-settings");
    if (setBtn) setBtn.style.display = canSettings ? "" : "none";
    document.querySelectorAll('[data-sidebar-tab="settings"], [data-tab="settings"]').forEach((el) => {
      el.style.display = canSettings ? "" : "none";
    });
    // Redirect away from Settings if active group lost settings_access
    const setView = document.getElementById("settings-view");
    if (!canSettings && setView && !setView.classList.contains("hidden")) {
      const mapBtn = document.getElementById("tab-map");
      if (mapBtn) mapBtn.click();
    }

    // 2. Apply Device Inspector sidebar panel visibility per active group
    if (grp && Array.isArray(grp.sidebar_panels) && grp.id !== "ugrp_admins") {
      const allowedPanels = new Set(grp.sidebar_panels);
      for (const sp of SIDEBAR_PANELS) {
        document.querySelectorAll(sp.sel).forEach((el) => {
          el.style.display = allowedPanels.has(sp.id) ? "" : "none";
        });
      }
    }
  }

  async function refreshVisibilityAndGroups() {
    try {
      const [vRes, gRes] = await Promise.all([
        apiGet("/api/v57/ui-visibility").catch(() => ({ hidden_tabs: [] })),
        apiGet("/api/v56/rmm-agent/user-groups").catch(() => ({ groups: [] })),
      ]);
      if (vRes && Array.isArray(vRes.hidden_tabs)) _cachedVisibility = vRes;
      if (gRes && Array.isArray(gRes.groups)) _cachedGroups = gRes.groups;
      applyVisibilityAndRbac();
    } catch (_) {}
  }

  // -------------------------------------------------------------------------
  // Settings Cards: 17.7 Top-Bar Visibility, 17.6 HA Failover, 17.8 Reports Center
  // -------------------------------------------------------------------------
  function renderSettingsCards() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;

    // 1. Top-Bar & Sidebar Feature Visibility (Single-User)
    if (!document.getElementById("p17-ui-visibility-card")) {
      const card = document.createElement("div");
      card.className = "settings-card";
      card.id = "p17-ui-visibility-card";
      card.dataset.settingsCat = "appearance";
      card.dataset.v26Cat = "appearance";
      card.innerHTML = `
        <div class="settings-card-head">
          <h2>${ico("layers", 15)} ${esc(t("ui.p17UiVisTitle", "Top-Bar & Sidebar Feature Visibility"))}</h2>
          <span class="badge ok">${esc(t("ui.p17UiVisBadge", "Map & Settings Locked ON"))}</span>
        </div>
        <p class="hint" style="margin:0 0 10px">${esc(t("ui.p17UiVisDesc", "Hide unused tabs from the top navigation bar and sidebar. Map and Settings always stay accessible in single-user mode."))}</p>
        <div id="p17-vis-checks" style="display:flex;flex-wrap:wrap;gap:8px;margin-bottom:10px"></div>
        <button type="button" class="btn primary sm" id="p17-vis-save">${esc(t("ui.p17SaveVis", "Save Visibility"))}</button>
        <span id="p17-vis-msg" class="hint" style="margin-left:8px"></span>`;
      grid.appendChild(card);

      const populate = () => {
        const box = document.getElementById("p17-vis-checks");
        if (!box) return;
        const hidden = new Set((_cachedVisibility && _cachedVisibility.hidden_tabs) || []);
        let mspOn = false;
        try { mspOn = localStorage.getItem("lanmap_show_msp_tab_v1") === "1"; } catch (_) {}
        box.innerHTML =
          `<label class="badge" style="opacity:.75"><input type="checkbox" checked disabled> ${esc(t("ui.p17MapLocked", "Map (locked)"))}</label>` +
          `<label class="badge" style="opacity:.75"><input type="checkbox" checked disabled> ${esc(t("ui.p17SettingsLocked", "Settings (locked)"))}</label>` +
          `<label class="badge" style="cursor:pointer"><input type="checkbox" id="p17-vis-msp" ${mspOn ? "checked" : ""}> ${esc(t("ui.v61TabMsp", "MSP"))}</label>` +
          TAB_MAP.map((it) =>
            `<label class="badge" style="cursor:pointer"><input type="checkbox" data-vis-tab="${it.id}" ${hidden.has(it.id) ? "" : "checked"}> ${esc(t(it.labelKey, it.fb))}</label>`
          ).join("");
        const mspCb = document.getElementById("p17-vis-msp");
        if (mspCb) {
          mspCb.addEventListener("change", () => {
            try { localStorage.setItem("lanmap_show_msp_tab_v1", mspCb.checked ? "1" : "0"); } catch (_) {}
            window._v61ApplyMspTabVisibility?.(mspCb.checked);
          });
        }
      };
      populate();
      document.getElementById("p17-vis-save").addEventListener("click", async () => {
        const hidden_tabs = [];
        document.querySelectorAll("#p17-vis-checks input[data-vis-tab]").forEach((cb) => {
          if (!cb.checked) hidden_tabs.push(cb.getAttribute("data-vis-tab"));
        });
        const res = await apiPost("/api/v57/ui-visibility", { hidden_tabs });
        const msg = document.getElementById("p17-vis-msg");
        if (res.ok) {
          _cachedVisibility = res;
          applyVisibilityAndRbac();
          if (msg) msg.textContent = t("ui.saved", "Saved!");
        } else if (msg) {
          msg.textContent = res.error || "Error";
        }
      });
    }

    // 2. Report library & schedules, inside "Automated Reports & Email" (one place for every report).
    const repCard = document.getElementById("settings-reports-card");
    if (repCard && !document.getElementById("p17-reports-center")) {
      document.getElementById("p17-reports-center-card")?.remove();
      const box = document.createElement("div");
      box.id = "p17-reports-center";
      box.style.cssText = "margin-top:12px;padding-top:10px;border-top:1px solid var(--border);display:flex;flex-direction:column;gap:8px";
      const groups = [
        [t("v69RptGrpNetwork", "Network (whole network)"), [
          ["network_executive", t("v69RptNetExec", "Network Executive Summary (PDF)")],
          ["network_full", t("v69RptNetFull", "Full Network Report (PDF)")],
          ["network_inventory", t("v69RptNetInv", "Device Inventory (PDF)")],
          ["network_changes", t("v69RptNetChg", "Changes & Drift (PDF)")],
          ["exec_report", t("v69RptExecHtml", "Executive Network Health Report (HTML)")],
          ["assets_csv", t("v43RepAssetsCsv", "Asset Register (CSV)")],
          ["compliance_pack", t("v44CompPackBtn", "Compliance & MSP Audit Pack (ZIP)")],
        ]],
        [t("v69RptGrpRmm", "RMM endpoints (per customer)"), [
          ["patch_summary", t("ui.p17RptPatch", "Patch Summary (Missing / Needed / Critical)")],
          ["disk_smart_health", t("ui.p17RptDisk", "Disk Space, S.M.A.R.T. & Hardware Health")],
          ["security_encryption", t("ui.p17RptSec", "Security & Encryption Posture")],
          ["software_eol", t("ui.p17RptSw", "Software Inventory & OS EOL")],
          ["customer_exec_summary", t("ui.p17RptExec", "Per-Customer Monthly MSP Executive Summary")],
          ["rmm_audit_activity", t("ui.p17RptAudit", "RMM Audit & Remote Access Activity")],
          ["terminal_usage", t("v68RptTerminal", "Web Terminal Usage (last 30 days, with AI summaries)")],
        ]],
        [t("v69RptGrpOpen", "Open in the browser only (not for e-mail)"), [
          ["health_report", t("healthReportBtn", "Health Report")],
          ["binder", t("v43RepBinder", "Runbook Binder (PDF)")],
        ]],
      ];
      const openOnly = (rt) => rt === "health_report" || rt === "binder";
      const labelOf = Object.fromEntries(groups.flatMap(([, items]) => items));
      const isNet = (rt) => rt.startsWith("network_") || ["exec_report", "assets_csv", "compliance_pack"].includes(rt);
      box.innerHTML = `
        <div style="font-size:12.5px;font-weight:700">${esc(t("v69RptLibTitle", "Report library & schedules"))}</div>
        <p class="hint" style="margin:0;font-size:11.5px">${esc(t("v69RptLibHint", "Open any report now, or e-mail a set of reports on a schedule using the mail settings above. RMM reports can be limited to one customer; network reports always cover the whole network."))}</p>
        <div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center">
          <select id="p17-rpt-type" class="btn sm" style="max-width:100%">
            ${groups.map(([g, items]) => `<optgroup label="${esc(g)}">${items.map(([v, l]) => `<option value="${v}">${esc(l)}</option>`).join("")}</optgroup>`).join("")}
          </select>
          <select id="p17-rpt-cust" class="btn sm"><option value="">${esc(t("v56MspAllCusts", "All Customers"))}</option></select>
          <button type="button" class="btn primary sm" id="p17-rpt-run-html">${esc(t("ui.p17RptOpenHtml", "Preview / Print PDF"))}</button>
          <button type="button" class="btn sm" id="p17-rpt-run-csv">${esc(t("ui.p17RptCsv", "Export CSV"))}</button>
        </div>
        <div id="p17-rpt-msg" class="hint" style="margin:0;font-size:11.5px"></div>
        <details id="p17-rpt-new">
          <summary style="cursor:pointer;font-size:12px">${esc(t("v69RptNewSched", "New e-mail schedule"))}</summary>
          <div style="display:flex;flex-direction:column;gap:6px;margin-top:6px">
            <input id="p17-rpt-name" placeholder="${esc(t("ui.p17RptSchedName", "Schedule name (e.g. Weekly Patch Digest)"))}">
            <div id="p17-rpt-types" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:2px 10px;font-size:11.5px">
              ${groups.filter(([, items]) => !openOnly(items[0][0])).map(([g, items]) => `<div style="grid-column:1/-1;font-weight:600;margin-top:4px">${esc(g)}</div>` + items.map(([v, l]) => `<label class="check-row" style="margin:0"><input type="checkbox" value="${v}"> ${esc(l)}</label>`).join("")).join("")}
            </div>
            <div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center">
              <select id="p17-rpt-freq" class="btn sm">
                <option value="daily">${esc(t("v69FreqDaily", "Every day"))}</option>
                <option value="weekly" selected>${esc(t("v69FreqWeekly", "Every week (from Monday)"))}</option>
                <option value="monthly">${esc(t("v69FreqMonthly", "Every month (from the 1st)"))}</option>
              </select>
              <label class="hint" style="margin:0" for="p17-rpt-hour">${esc(t("v69RunHour", "at (UTC hour)"))}</label>
              <input id="p17-rpt-hour" type="number" min="0" max="23" value="7" style="width:66px">
              <span class="hint" id="p17-rpt-hour-local" style="margin:0"></span>
              <select id="p17-rpt-scust" class="btn sm"><option value="">${esc(t("v56MspAllCusts", "All Customers"))}</option></select>
            </div>
            <input id="p17-rpt-to" placeholder="${esc(t("v69RptTo", "Recipients (optional, comma-separated; default: the recipients above)"))}">
            <button type="button" class="btn sm primary" id="p17-rpt-save-sched" style="align-self:flex-start">${esc(t("ui.p17RptAddSched", "Add Schedule"))}</button>
          </div>
        </details>
        <div id="p17-rpt-sched-list" class="hint" style="margin:0"></div>`;
      const anchor = repCard.querySelector("#set-reports-msg");
      if (anchor) repCard.insertBefore(box, anchor); else repCard.appendChild(box);
      const msgEl = box.querySelector("#p17-rpt-msg");
      const say = (txt, bad) => { msgEl.textContent = txt ? (bad ? "❌ " : "✓ ") + txt : ""; };

      apiGet("/api/v56/rmm-agent/customers").then((r) => {
        const opts = (r.customers || []).map((c) => `<option value="${esc(c.id)}">${esc(c.name || c.id)}</option>`).join("");
        box.querySelectorAll("#p17-rpt-cust,#p17-rpt-scust").forEach((sel) => sel.insertAdjacentHTML("beforeend", opts));
      }).catch(() => {});
      const syncCust = () => {
        const rt = box.querySelector("#p17-rpt-type").value;
        box.querySelector("#p17-rpt-cust").disabled = isNet(rt) || openOnly(rt);
        box.querySelector("#p17-rpt-run-csv").disabled = (isNet(rt) && rt !== "assets_csv") || openOnly(rt);
      };
      box.querySelector("#p17-rpt-type").addEventListener("change", syncCust);
      syncCust();

      const loadScheds = async () => {
        const res = await apiGet("/api/v57/reports/schedules").catch(() => ({ schedules: [] }));
        const el = box.querySelector("#p17-rpt-sched-list");
        const arr = res.schedules || [];
        const freqLbl = { daily: t("v69FreqDaily", "Every day"), weekly: t("v69FreqWeekly", "Every week (from Monday)"), monthly: t("v69FreqMonthly", "Every month (from the 1st)") };
        el.innerHTML = arr.length
          ? arr.map((s) => `<div style="display:flex;justify-content:space-between;gap:8px;align-items:flex-start;padding:6px 0;border-bottom:1px solid var(--border);font-size:11.5px">
              <span style="min-width:0"><b>${esc(s.name)}</b> · ${esc(freqLbl[s.frequency] || s.frequency)}, ${esc(String(s.run_hour))}:00 UTC (${esc(utcHourLocal(s.run_hour))} ${esc(t("v74YourTime", "your time"))})${s.customer_id ? ` · ${esc(s.customer_id)}` : ""}${(s.recipients || []).length ? ` · ${esc(s.recipients.join(", "))}` : ""}
                <br><span style="opacity:.8">${esc((s.report_types || []).map((x) => labelOf[x] || x).join(", "))}</span>
                ${s.last_run ? `<br><span class="v24-pill ${s.last_status === "sent" ? "ok" : "err"}" style="font-size:10px">${esc(s.last_status === "sent" ? t("v69LastSent", "Last sent") : t("v69LastFailed", "Last attempt failed"))} ${esc((window.LanMapI18n?.formatTs?.(s.last_run) ?? String(s.last_run).replace("T", " ").slice(0, 16)))}</span>${s.last_error ? ` <span style="opacity:.8">${esc(s.last_error)}</span>` : ""}` : ""}
              </span>
              <span style="display:flex;gap:4px;flex-shrink:0">
                <button type="button" class="btn xs" data-run-sched="${esc(s.id)}">${esc(t("v69SendNow", "Send now"))}</button>
                <button type="button" class="btn xs" data-del-sched="${esc(s.id)}" title="${esc(t("v56RmmDelete", "Delete"))}">✕</button>
              </span></div>`).join("")
          : esc(t("ui.p17NoScheds", "No report schedules configured yet."));
        el.querySelectorAll("[data-del-sched]").forEach((b) => b.addEventListener("click", async () => {
          await apiPost("/api/v57/reports/schedules/delete", { id: b.dataset.delSched });
          loadScheds();
        }));
        el.querySelectorAll("[data-run-sched]").forEach((b) => b.addEventListener("click", async () => {
          b.disabled = true;
          say(t("v69Sending", "Sending…"));
          const r = await apiPost("/api/v57/reports/schedules/run", { id: b.dataset.runSched });
          say(r.ok ? t("v69SentOk", "Sent.") : (r.error || "Error"), !r.ok);
          loadScheds();
        }));
      };
      loadScheds();

      const openNet = (rt) => {
        const map = {
          network_executive: "/api/reports/download?format=pdf&mode=executive", network_full: "/api/reports/download?format=pdf&mode=full",
          network_inventory: "/api/reports/download?format=pdf&mode=inventory", network_changes: "/api/reports/download?format=pdf&mode=changes",
          exec_report: "/api/v40/exec-report", assets_csv: "/api/v40/assets.csv", compliance_pack: "/api/v44/compliance-pack",
        };
        window.open(map[rt], "_blank", "noopener");
      };
      const runReport = async (fmt) => {
        const rt = box.querySelector("#p17-rpt-type").value;
        if (rt === "health_report") { document.getElementById("btn-health-report")?.click(); return; }
        if (rt === "binder") { window.LanMapV29?.openPrintableBinder ? window.LanMapV29.openPrintableBinder() : document.getElementById("btn-v29-binder")?.click(); return; }
        if (isNet(rt)) { openNet(rt); return; }
        say("");
        const r = await fetch("/api/v57/reports/generate", {
          method: "POST", headers: authHeaders(),
          body: JSON.stringify({ report_type: rt, format: fmt, customer_id: box.querySelector("#p17-rpt-cust").value }),
        });
        if (!r.ok) { const j = await r.json().catch(() => ({})); say(j.error || `HTTP ${r.status}`, true); return; }
        if (fmt === "html") {
          const w = window.open("", "_blank");
          if (w) { w.document.write(await r.text()); w.document.close(); }
        } else {
          const a = document.createElement("a");
          a.href = URL.createObjectURL(await r.blob());
          a.download = `lannoc-${rt}.csv`;
          a.click();
        }
      };
      box.querySelector("#p17-rpt-run-html").addEventListener("click", () => runReport("html"));
      box.querySelector("#p17-rpt-run-csv").addEventListener("click", () => runReport("csv"));
      const hourIn = box.querySelector("#p17-rpt-hour");
      const showLocalHour = () => {
        const el = box.querySelector("#p17-rpt-hour-local");
        if (el) el.textContent = `= ${utcHourLocal(hourIn.value)} ${t("v74YourTime", "your time")}`;
      };
      hourIn?.addEventListener("input", showLocalHour);
      showLocalHour();
      box.querySelector("#p17-rpt-save-sched").addEventListener("click", async () => {
        const types = [...box.querySelectorAll("#p17-rpt-types input:checked")].map((c) => c.value);
        if (!types.length) { say(t("v69PickReport", "Pick at least one report."), true); return; }
        const res = await apiPost("/api/v57/reports/schedules/save", {
          name: (box.querySelector("#p17-rpt-name").value || "").trim() || t("v69DefSchedName", "Scheduled reports"),
          report_types: types,
          frequency: box.querySelector("#p17-rpt-freq").value,
          run_hour: parseInt(box.querySelector("#p17-rpt-hour").value || "7", 10),
          customer_id: box.querySelector("#p17-rpt-scust").value,
          recipients: box.querySelector("#p17-rpt-to").value,
          enabled: true,
        });
        if (!res.ok) { say(res.error || "Error", true); return; }
        say(t("v69SchedSaved", "Schedule saved. The first e-mail goes out in the next period; use Send now to try it."));
        box.querySelector("#p17-rpt-name").value = "";
        box.querySelectorAll("#p17-rpt-types input").forEach((c) => { c.checked = false; });
        box.querySelector("#p17-rpt-new").open = false;
        loadScheds();
      });
    }

    // 3. Active-Passive HA Failover Card (17.6)
    if (!document.getElementById("p17-ha-card")) {
      const card = document.createElement("div");
      card.className = "settings-card";
      card.id = "p17-ha-card";
      card.dataset.settingsCat = "backups";
      card.dataset.v26Cat = "backups";
      card.innerHTML = `
        <div class="settings-card-head">
          <h2>${ico("refresh", 15)} ${esc(t("ui.p17HaTitle", "Active-Passive HA Failover"))}</h2>
          <span class="badge">${esc(t("ui.p17HaBadge", "Agent Failover"))}</span>
        </div>
        <p class="hint" style="margin:0 0 8px">${esc(t("ui.p17HaDesc", "Configure Primary and Standby LAN NOC server URLs. Enrolled Rust agents automatically fail over if the Primary server becomes unreachable."))}</p>
        <div class="hint" style="margin:0 0 10px;padding:8px 10px;border-radius:8px;border:1px solid var(--border);background:var(--panel2);font-size:11.5px;line-height:1.45">
          <strong>${esc(t("ui.p17HaSyncNoteTitle", "Real-Time Data Sync Note:"))}</strong> ${esc(t("ui.p17HaSyncNoteBody", "This setting configures agent failover endpoints only. For real-time shared state between Primary and Standby, point both nodes to a shared Business Mode SQL database (external / streaming-replicated PostgreSQL on a dedicated server is recommended so the DB isn't a single point of failure) or shared /data storage (NFS / Longhorn PVC). Standalone local JSON instances do not replicate live data automatically."))}
        </div>
        <div style="display:grid;gap:6px;margin-bottom:8px">
          <input id="p17-ha-primary" placeholder="Primary URL (e.g. https://noc-primary.example.com)">
          <input id="p17-ha-standby" placeholder="Standby URLs (comma-separated, e.g. https://noc-dr.example.com)">
        </div>
        <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
          <button type="button" class="btn primary sm" id="p17-ha-save">${esc(t("ui.save", "Save"))}</button>
          <button type="button" class="btn sm" id="p17-ha-probe">${esc(t("ui.p17HaProbe", "Probe HA Peers"))}</button>
          <a class="btn sm" href="/api/v63/ha/sync-snapshot" download="lannoc-ha-snapshot.json" style="text-decoration:none">${esc(t("ui.p17HaExportSnap", "Export /data Snapshot"))}</a>
          <span id="p17-ha-status" class="hint"></span>
        </div>`;
      grid.appendChild(card);
      apiGet("/api/v57/ha/config").then((res) => {
        if (res && res.ha) {
          document.getElementById("p17-ha-primary").value = res.ha.primary_url || "";
          document.getElementById("p17-ha-standby").value = (res.ha.standby_urls || []).join(", ");
        }
      }).catch(() => {});
      document.getElementById("p17-ha-save").addEventListener("click", async () => {
        const res = await apiPost("/api/v57/ha/config", {
          enabled: true,
          primary_url: document.getElementById("p17-ha-primary").value.trim(),
          standby_urls: document.getElementById("p17-ha-standby").value.trim(),
        });
        document.getElementById("p17-ha-status").textContent = res.ok ? t("ui.saved", "Saved!") : (res.error || "Error");
      });
      document.getElementById("p17-ha-probe").addEventListener("click", async () => {
        const st = document.getElementById("p17-ha-status");
        st.textContent = "Probing...";
        const res = await apiPost("/api/v57/ha/probe", {});
        const peers = res.peers || {};
        st.textContent = Object.keys(peers).map((u) => `${u}: ${peers[u].online ? "ONLINE (" + peers[u].latency_ms + "ms)" : "OFFLINE"}`).join(" | ") || "No peers configured";
      });
    }

    // 4. Checkmk REST API v1 Integration Card (Phase 19.1)
    if (!document.getElementById("p19-checkmk-card")) {
      const card = document.createElement("div");
      card.className = "settings-card";
      card.id = "p19-checkmk-card";
      card.dataset.settingsCat = "telemetry";
      card.dataset.v26Cat = "telemetry";
      card.innerHTML = `
        <div class="settings-card-head">
          <h2>${ico("activity", 15)} ${esc(t("ui.p19CmkTitle", "Checkmk REST API v1"))}</h2>
          <span class="badge" id="p19-cmk-badge">${esc(t("ui.p19CmkBadge", "Monitoring"))}</span>
        </div>
        <p class="hint" style="margin:0 0 8px">${esc(t("ui.p19CmkDesc", "Connect to Checkmk Raw / Enterprise / Cloud using an Automation User to sync hosts, live OK/WARN/CRIT service states, acknowledge problems, and schedule downtimes."))}</p>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px;margin-bottom:8px">
          <input id="p19-cmk-url" placeholder="https://cmk.example.com">
          <input id="p19-cmk-site" placeholder="${esc(t("ui.p19CmkSitePh", "Site name (e.g. prod)"))}">
          <input id="p19-cmk-user" placeholder="${esc(t("ui.p19CmkUserPh", "Automation user (e.g. automation)"))}">
          <input id="p19-cmk-sec" type="password" placeholder="${esc(t("ui.p19CmkSecPh", "Automation secret"))}">
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:8px">
          <label class="badge" style="cursor:pointer"><input type="checkbox" id="p19-cmk-en"> ${esc(t("ui.v48Enabled", "Enabled"))}</label>
          <label class="badge" style="cursor:pointer"><input type="checkbox" id="p19-cmk-insec"> ${esc(t("ui.p19CmkSkipTls", "Skip TLS verify"))}</label>
          <button type="button" class="btn primary sm" id="p19-cmk-save">${esc(t("ui.v24SaveBtn", "Save"))}</button>
          <button type="button" class="btn sm" id="p19-cmk-test">${esc(t("ui.v48TestConn", "Test Connection"))}</button>
          <span id="p19-cmk-msg" class="hint"></span>
        </div>
        <div id="p19-cmk-problems" class="hint"></div>`;
      grid.appendChild(card);

      const loadCmk = async () => {
        const res = await apiGet("/api/v59/checkmk/status").catch(() => null);
        if (!res) return;
        const c = res.config || {};
        document.getElementById("p19-cmk-url").value = c.url || "";
        document.getElementById("p19-cmk-site").value = c.site || "";
        document.getElementById("p19-cmk-user").value = c.username || "";
        document.getElementById("p19-cmk-en").checked = Boolean(c.enabled);
        document.getElementById("p19-cmk-insec").checked = Boolean(c.insecure);
        const cts = res.counts || {};
        const box = document.getElementById("p19-cmk-problems");
        if (res.enabled && res.ok) {
          document.getElementById("p19-cmk-badge").textContent = `${cts.hosts || 0} hosts · ${cts.crit || 0} CRIT / ${cts.warn || 0} WARN`;
          const probs = (res.problems || []).slice(0, 12);
          box.innerHTML = probs.length
            ? probs.map((p) => `<div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:4px 0;border-bottom:1px solid var(--border)">
                <span><b style="color:${p.state === 2 ? "#ef4444" : "#f59e0b"}">${esc(p.state_label)}</b> ${esc(p.host_name)} / ${esc(p.service)}</span>
                <span style="display:flex;gap:4px">
                  <button type="button" class="btn xs" data-cmk-ack="${esc(p.host_name)}" data-cmk-svc="${esc(p.service)}">${esc(t("ui.p19CmkAck", "Ack"))}</button>
                  <button type="button" class="btn xs" data-cmk-dt="${esc(p.host_name)}" data-cmk-svc="${esc(p.service)}">${esc(t("ui.p19CmkDowntime", "1h Downtime"))}</button>
                </span>
              </div>`).join("")
            : esc(t("ui.p19CmkNoProbs", "No active Checkmk problems."));
          box.querySelectorAll("[data-cmk-ack]").forEach((b) => b.addEventListener("click", async () => {
            await apiPost("/api/v59/checkmk/acknowledge", { host_name: b.getAttribute("data-cmk-ack"), service: b.getAttribute("data-cmk-svc") });
            loadCmk();
          }));
          box.querySelectorAll("[data-cmk-dt]").forEach((b) => b.addEventListener("click", async () => {
            await apiPost("/api/v59/checkmk/downtime", { host_name: b.getAttribute("data-cmk-dt"), service: b.getAttribute("data-cmk-svc"), duration_min: 60 });
            loadCmk();
          }));
        }
      };
      loadCmk();
      document.getElementById("p19-cmk-save").addEventListener("click", async () => {
        const res = await apiPost("/api/v59/checkmk/config", {
          enabled: document.getElementById("p19-cmk-en").checked,
          url: document.getElementById("p19-cmk-url").value.trim(),
          site: document.getElementById("p19-cmk-site").value.trim(),
          username: document.getElementById("p19-cmk-user").value.trim(),
          secret: document.getElementById("p19-cmk-sec").value.trim(),
          insecure: document.getElementById("p19-cmk-insec").checked,
        });
        document.getElementById("p19-cmk-msg").textContent = res.ok ? t("ui.saved", "Saved!") : (res.error || "Error");
        if (res.ok) loadCmk();
      });
      document.getElementById("p19-cmk-test").addEventListener("click", async () => {
        const msg = document.getElementById("p19-cmk-msg");
        msg.textContent = "Testing...";
        const res = await apiPost("/api/v59/checkmk/test", {
          url: document.getElementById("p19-cmk-url").value.trim(),
          site: document.getElementById("p19-cmk-site").value.trim(),
          username: document.getElementById("p19-cmk-user").value.trim(),
          secret: document.getElementById("p19-cmk-sec").value.trim(),
          insecure: document.getElementById("p19-cmk-insec").checked,
        });
        msg.textContent = res.ok ? `OK (${res.edition || "Checkmk"} ${res.version || ""} · ${res.host_count} hosts)` : (res.error || "Failed");
      });
    }
  }

  // Expose helper for other modules & dynamic refresh
  window.LanMapV57 = {
    refreshVisibilityAndGroups,
    applyVisibilityAndRbac,
    renderSettingsCards,
  };

  function boot() {
    refreshVisibilityAndGroups();
    renderSettingsCards();
    const obs = new MutationObserver(() => {
      renderSettingsCards();
      applyVisibilityAndRbac();
    });
    const sv = document.getElementById("settings-view");
    if (sv) obs.observe(sv, { attributes: true, attributeFilter: ["class"] });
    const insp = document.getElementById("insp-body");
    if (insp) obs.observe(insp, { childList: true, subtree: true });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
