/* LAN NOC Phase 17 UI Module (lanmap-v57.js):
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
    { id: "diagnostics", fb: "Live Diagnostics (Ping/Port/DNS)", sel: "[data-panel='diagnostics'], .insp-diag-card" },
    { id: "ansible",     fb: "Ansible & Ad-Hoc",                 sel: "[data-panel='ansible'], .insp-ansible-card" },
    { id: "docker",      fb: "Docker Containers",                sel: "[data-panel='docker'], .insp-docker-card" },
    { id: "ups",         fb: "UPS / Power (NUT)",                sel: "[data-panel='ups'], .insp-ups-card" },
    { id: "rmm_quick",   fb: "LAN NOC RMM Quick-Actions",        sel: "#insp-rmm-agent-card" },
    { id: "device_edit", fb: "Device Edit & Delete Controls",    sel: "#btn-delete-node, .insp-danger-zone" },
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
          <h2>${esc(t("ui.p17UiVisTitle", "Top-Bar & Sidebar Feature Visibility"))}</h2>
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

    // 2. Unified Scheduled Reports Center (17.8)
    if (!document.getElementById("p17-reports-center-card")) {
      const card = document.createElement("div");
      card.className = "settings-card";
      card.id = "p17-reports-center-card";
      card.dataset.settingsCat = "backups";
      card.dataset.v26Cat = "backups";
      card.innerHTML = `
        <div class="settings-card-head">
          <h2>${esc(t("ui.p17ReportsTitle", "Scheduled Reports Center"))}</h2>
          <span class="badge">${esc(t("ui.p17ReportsBadge", "7 MSP/RMM Reports"))}</span>
        </div>
        <p class="hint" style="margin:0 0 10px">${esc(t("ui.p17ReportsDesc", "Generate or schedule Patch Summary (Missing, Needed, Critical), Disk/S.M.A.R.T., Security & Encryption, Software EOL, Monthly MSP Executive Summary, and RMM Audit reports."))}</p>
        <div style="display:flex;flex-wrap:wrap;gap:6px;margin-bottom:10px;align-items:center">
          <select id="p17-rpt-type" class="btn sm">
            <option value="patch_summary">${esc(t("ui.p17RptPatch", "Patch Summary (Missing / Needed / Critical)"))}</option>
            <option value="disk_smart_health">${esc(t("ui.p17RptDisk", "Disk Space, S.M.A.R.T. & Hardware Health"))}</option>
            <option value="security_encryption">${esc(t("ui.p17RptSec", "Security & Encryption Posture"))}</option>
            <option value="software_eol">${esc(t("ui.p17RptSw", "Software Inventory & OS EOL"))}</option>
            <option value="customer_exec_summary">${esc(t("ui.p17RptExec", "Per-Customer Monthly MSP Executive Summary"))}</option>
            <option value="rmm_audit_activity">${esc(t("ui.p17RptAudit", "RMM Audit & Remote Access Activity"))}</option>
            <option value="terminal_usage">${esc(t("v68RptTerminal", "Web Terminal Usage (last 30 days, with AI summaries)"))}</option>
          </select>
          <button type="button" class="btn primary sm" id="p17-rpt-run-html">${esc(t("ui.p17RptOpenHtml", "Preview / Print PDF"))}</button>
          <button type="button" class="btn sm" id="p17-rpt-run-csv">${esc(t("ui.p17RptCsv", "Export CSV"))}</button>
        </div>
        <div style="display:flex;flex-wrap:wrap;gap:6px;margin-bottom:8px;align-items:center">
          <input id="p17-rpt-name" placeholder="${esc(t("ui.p17RptSchedName", "Schedule name (e.g. Weekly Patch Digest)"))}" style="flex:1;min-width:180px">
          <select id="p17-rpt-freq" class="btn sm">
            <option value="daily">Daily</option>
            <option value="weekly" selected>Weekly</option>
            <option value="monthly">Monthly</option>
          </select>
          <input id="p17-rpt-hour" type="number" min="0" max="23" value="7" style="width:66px" title="Run Hour (UTC)">
          <button type="button" class="btn sm" id="p17-rpt-save-sched">${esc(t("ui.p17RptAddSched", "Add Schedule"))}</button>
        </div>
        <div id="p17-rpt-sched-list" class="hint"></div>`;
      grid.appendChild(card);

      const loadScheds = async () => {
        const res = await apiGet("/api/v57/reports/schedules").catch(() => ({ schedules: [] }));
        const el = document.getElementById("p17-rpt-sched-list");
        if (!el) return;
        const arr = res.schedules || [];
        el.innerHTML = arr.length
          ? arr.map((s) => `<div style="display:flex;justify-content:space-between;padding:4px 0;border-bottom:1px solid var(--border)"><span><b>${esc(s.name)}</b> · ${esc(s.frequency)} @ ${esc(s.run_hour)}:00 UTC (${esc((s.report_types || []).join(", "))})</span><button type="button" class="btn xs" data-del-sched="${esc(s.id)}">✕</button></div>`).join("")
          : esc(t("ui.p17NoScheds", "No report schedules configured yet."));
        el.querySelectorAll("[data-del-sched]").forEach((b) => {
          b.addEventListener("click", async () => {
            await apiPost("/api/v57/reports/schedules/delete", { id: b.getAttribute("data-del-sched") });
            loadScheds();
          });
        });
      };
      loadScheds();

      document.getElementById("p17-rpt-run-html").addEventListener("click", async () => {
        const rt = document.getElementById("p17-rpt-type").value;
        const r = await fetch("/api/v57/reports/generate", {
          method: "POST",
          headers: authHeaders(),
          body: JSON.stringify({ report_type: rt, format: "html" }),
        });
        const html = await r.text();
        const w = window.open("", "_blank");
        if (w) { w.document.write(html); w.document.close(); }
      });
      document.getElementById("p17-rpt-run-csv").addEventListener("click", async () => {
        const rt = document.getElementById("p17-rpt-type").value;
        const r = await fetch("/api/v57/reports/generate", {
          method: "POST",
          headers: authHeaders(),
          body: JSON.stringify({ report_type: rt, format: "csv" }),
        });
        const blob = await r.blob();
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = `lannoc-${rt}.csv`;
        a.click();
      });
      document.getElementById("p17-rpt-save-sched").addEventListener("click", async () => {
        const name = (document.getElementById("p17-rpt-name").value || "").trim() || "Patch Summary";
        const rt = document.getElementById("p17-rpt-type").value;
        const freq = document.getElementById("p17-rpt-freq").value;
        const hr = parseInt(document.getElementById("p17-rpt-hour").value || "7", 10);
        await apiPost("/api/v57/reports/schedules/save", { name, report_types: [rt], frequency: freq, run_hour: hr, enabled: true });
        document.getElementById("p17-rpt-name").value = "";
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
          <h2>${esc(t("ui.p17HaTitle", "Active-Passive HA Failover"))}</h2>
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
          <h2>${esc(t("ui.p19CmkTitle", "Checkmk REST API v1"))}</h2>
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
