/* Auto-generated LAN NOC domain bundle: lannoc-bundle-ops.js (sources: lannoc-v41.js, lannoc-v42.js, lannoc-v43.js, lannoc-v44.js, lannoc-v45.js, lannoc-v46.js, lannoc-v47.js, lannoc-v48.js, lannoc-v49.js, lannoc-v50.js, lannoc-v51.js, lannoc-v52.js, lannoc-v53.js, lannoc-v54.js) */

/* === lannoc-v41.js === */
/* LAN NOC v4.1 — Phase 0 UI Refactor (Settings Search, Stats Category Filter)
 * & Phase 1 Automation/Power Suite:
 * 1. Visual Scripting / Flow Builder (with Bash SSH & PowerShell script blocks)
 * 2. Secure SSH Key Vault (Ed25519 keygen, import, copy .pub, delete)
 * 3. Quick Remote Console (Bash via SSH, PowerShell via SSH / Local)
 * 4. Wake-on-LAN & Dependency Boot Orchestrator
 * 5. 3-2-1 Backup Health Auditor & Rack Power Cost / Thermal Calculator (Stats)
 */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const trMsg = (s) => (window.LanMapI18n?.translateMsg?.(String(s || "")) || String(s || ""));
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function adminHeaders() {
    const h = { "Content-Type": "application/json" };
    try {
      const tok = (sessionStorage.getItem("lanmap_auth_token_v1") || localStorage.getItem("lanmap_admin_token_v1")) || sessionStorage.getItem("lanmap_admin_token");
      if (tok) h["X-LanMap-Token"] = tok;
    } catch (_) {}
    return h;
  }

  async function fetchJson(url, opts) {
    const r = await fetch(url, opts);
    const txt = await r.text();
    let j = null;
    try { j = txt ? JSON.parse(txt) : {}; } catch (_) {}
    if (!r.ok) throw new Error((j && (j.error || j.message)) || `HTTP ${r.status}`);
    return j || {};
  }

  function injectStyles() {
    if (document.getElementById("v41-styles")) return;
    const st = document.createElement("style");
    st.id = "v41-styles";
    st.textContent = `
      .v41-bar{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:0 auto 12px;max-width:1180px}
      #flows-view .v41-bar{max-width:1540px}
      #stats-grid .stats-chart-card .settings-card-head,#audit-grid .stats-chart-card .settings-card-head,#stats-grid .v24-head,#audit-grid .v24-head,#tools-view .settings-card-head{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;max-width:100%}
      .ln-head-left{display:flex;align-items:center;gap:8px;flex-wrap:wrap;min-width:0;flex:1 1 180px}
      .ln-head-right{display:inline-flex;align-items:center;gap:5px;flex-wrap:wrap;flex-shrink:0;margin-left:auto}
      #stats-grid .stats-chart-card .settings-card-head h2,#stats-grid .stats-chart-card .settings-card-head h3,#audit-grid .stats-chart-card .settings-card-head h2,#audit-grid .stats-chart-card .settings-card-head h3,#stats-grid .v24-head h3,#audit-grid .v24-head h3{min-width:0;white-space:normal;word-break:break-word;font-size:14px;font-weight:700;margin:0;line-height:1.25}
      #stats-grid .stats-chart-card .settings-card-head .badge,#audit-grid .stats-chart-card .settings-card-head .badge,#stats-grid .v24-head .badge,#audit-grid .v24-head .badge{white-space:nowrap;flex-shrink:0}
      .v41-pill{padding:5px 12px;border-radius:999px;border:1px solid var(--border);background:var(--panel);color:var(--muted);cursor:pointer;font-size:12px;font-weight:600;transition:all .15s}
      .v41-pill.active,.v41-pill:hover{border-color:var(--accent);color:var(--text);background:rgba(56,189,248,.14)}
      .v41-flow-shell{display:grid;grid-template-columns:215px 1fr 290px;gap:12px;min-height:560px;max-width:1540px;margin:0 auto}
      @media(max-width:1080px){.v41-flow-shell{grid-template-columns:1fr}}
      .v41-panel{background:var(--panel);border:1px solid var(--border);border-radius:12px;padding:12px;display:flex;flex-direction:column;gap:8px;overflow:auto}
      .v41-canvas-wrap{position:relative;background:var(--surface,#0b1120);border:1px solid var(--border);border-radius:12px;overflow:auto;min-height:540px;background-image:radial-gradient(rgba(148,163,184,.22) 1px,transparent 1px);background-size:20px 20px}
      .v41-canvas-inner{position:relative;width:1320px;height:560px}
      .v41-svg{position:absolute;inset:0;width:100%;height:100%;pointer-events:none}
      .v41-node{position:absolute;width:200px;background:var(--panel);border:1.5px solid var(--border);border-radius:10px;box-shadow:0 8px 22px rgba(0,0,0,.35);cursor:grab;user-select:none;overflow:hidden}
      .v41-node.sel{border-color:var(--accent);box-shadow:0 0 0 2px rgba(56,189,248,.3)}
      .v41-node.run-ok{border-color:#22c55e !important;box-shadow:0 0 0 3px rgba(34,197,94,.35) !important;transition:all .2s}
      .v41-node.run-fail{border-color:#ef4444 !important;box-shadow:0 0 0 3px rgba(239,68,68,.38) !important;transition:all .2s}
      .v41-node-head{padding:6px 9px;font-size:11.5px;font-weight:700;display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid var(--border)}
      .v41-node-body{padding:7px 9px;font-size:11px;color:var(--muted);line-height:1.35}
      .v41-pal-btn{width:100%;text-align:left;padding:6px 8px;border-radius:7px;border:1px solid var(--border);background:var(--surface,var(--panel-2));color:var(--text);font-size:11.5px;cursor:pointer;display:flex;align-items:center;gap:6px}
      .v41-pal-btn:hover{border-color:var(--accent)}
      .v41-pal-cat{font-size:10px;text-transform:uppercase;letter-spacing:.06em;color:var(--muted);font-weight:700;margin-top:6px}
      .v41-console-out{background:var(--surface,#090d16);color:var(--text,#e2e8f0);font-family:ui-monospace,Consolas,monospace;font-size:11.5px;padding:10px;border-radius:8px;border:1px solid var(--border);min-height:180px;max-height:360px;overflow:auto;white-space:pre-wrap}
      #flows-view input:not([type="checkbox"]):not([type="radio"]),#flows-view select,#flows-view textarea{background:var(--surface,var(--panel-2,#1e293b));color:var(--text,#e2e8f0);border:1px solid var(--border,#334155);border-radius:7px;padding:6px 8px;font-size:12px;box-sizing:border-box;outline:none}
      #flows-view input:not([type="checkbox"]):not([type="radio"]):focus,#flows-view select:focus,#flows-view textarea:focus{border-color:var(--accent,#38bdf8);box-shadow:0 0 0 2px color-mix(in srgb,var(--accent,#38bdf8) 22%,transparent)}
      #flows-view input::placeholder,#flows-view textarea::placeholder{color:var(--muted,#94a3b8);opacity:.85}
      #flows-view input[type="checkbox"]{accent-color:var(--accent,#38bdf8)}
      .v41-panel-title{font-weight:700;font-size:12.5px;display:flex;align-items:center;gap:6px;color:var(--text)}
      .v41-panel-title .ln-svg-ico{color:var(--accent,#38bdf8);margin-right:0}
      .v41-search-box{display:flex;align-items:center;gap:8px;max-width:520px;margin:0 auto 12px;padding:6px 12px;background:var(--panel);border:1px solid var(--border);border-radius:10px}
      .v41-search-box input{flex:1;background:transparent;border:none;color:var(--text);outline:none;font-size:13px}
      .v41-cat-hidden{display:none !important}
      #stats-grid > .stats-chart-card:empty,#audit-grid > .stats-chart-card:empty{display:none !important}
      #stats-view,#audit-view{overflow-anchor:none}
      .btn:active{filter:brightness(1.18)}
      .v41-btn-busy{border-color:var(--accent,#38bdf8) !important;color:var(--accent,#38bdf8) !important;background:rgba(56,189,248,.14) !important}
      .v41-btn-done{border-color:#22c55e !important;color:#22c55e !important;background:rgba(34,197,94,.14) !important}
      .modal-card{background:var(--panel,#111827);color:var(--text,#e2e8f0);border:1px solid var(--border,#334155);border-radius:12px;box-shadow:0 22px 60px rgba(0,0,0,.68);overflow:hidden}
      .modal-head{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:12px 16px;border-bottom:1px solid var(--border,#334155);background:var(--panel-2,#1e293b)}
      .modal-head h3{margin:0;font-size:15px;font-weight:700}
    `;
    document.head.appendChild(st);
  }

  // Settings Hub already has native #v26-set-search; skip duplicate search bar.
  function mountSettingsSearch() {}

  const STATS_CAT_RULES = {
    health: ["v40-advisor", "v26-health", "v41-backup", "v41-power", "v49-spot-price", "v49-presence", "v50-prusa-stats", "v42-ssl", "v42-arp", "stats-summary", "stats-status", "stats-uptime", "v39-kuma"],
    network: ["v38-ping", "v40-dns", "v42-speed", "v49-wifi-radar", "v29-portdiff", "v39-routing", "v38-fw", "v32-fiber", "v35-vpn", "v28-dnsblocker", "v33-pubip"],
    cloud: ["v31-azure", "v37-gcp", "v33-cloud", "v29-zfs", "v30-rmm", "v42-docker"],
    ops: ["v28-incidents", "v38-changes", "v30-ansible", "v42-runbooks"],
  };

  function classifyStatsCard(card) {
    const id = (card.id || "").toLowerCase();
    for (const [cat, pats] of Object.entries(STATS_CAT_RULES)) {
      if (pats.some((p) => id.includes(p))) return cat;
    }
    return "health";
  }

  function mountStatsFilterBar() {
    const view = document.getElementById("stats-view");
    const grid = document.getElementById("stats-grid");
    if (!view || !grid || document.getElementById("v41-stats-filter-bar")) return;
    let active = "all";
    try { active = localStorage.getItem("lanmap_stats_cat_v1") || "all"; } catch (_) {}
    const bar = document.createElement("div");
    bar.id = "v41-stats-filter-bar";
    bar.className = "v41-bar";
    const getCats = () => [
      ["all", t("v41StatAll", "All Cards")],
      ["health", t("v41StatHealth", "Health & Power")],
      ["network", t("v41StatNet", "Network & Diagnostics")],
      ["cloud", t("v41StatCloud", "Cloud & Infra")],
      ["ops", t("v41StatOps", "Ops & Automation")],
    ];
    let cats = getCats();
    const getCatCounts = () => {
      const counts = { all: 0, health: 0, network: 0, cloud: 0, ops: 0 };
      Array.from(grid.children).forEach((el) => {
        if (!el || el.classList.contains("hidden") || el.style.display === "none") return;
        if (!el.innerHTML || !el.innerHTML.trim()) return;
        const c = classifyStatsCard(el);
        counts.all += 1;
        if (counts[c] != null) counts[c] += 1;
      });
      return counts;
    };
    const renderBar = () => {
      cats = getCats();
      const counts = getCatCounts();
      if (active !== "all" && !counts[active]) {
        active = "all";
        try { localStorage.setItem("lanmap_stats_cat_v1", "all"); } catch (_) {}
      }
      const visibleCats = cats.filter(([k]) => k === "all" || (counts[k] || 0) > 0);
      bar.innerHTML = visibleCats.map(([k, lbl]) =>
        `<button type="button" class="v41-pill ${active === k ? "active" : ""}" data-cat="${k}">${esc(lbl)}${k !== "all" ? ` <span style="opacity:.7">(${counts[k]})</span>` : ""}</button>`
      ).join("");
      bar.querySelectorAll(".v41-pill").forEach((b) => {
        b.addEventListener("click", () => {
          active = b.dataset.cat;
          try { localStorage.setItem("lanmap_stats_cat_v1", active); } catch (_) {}
          renderBar();
    window.addEventListener("lanmap:langchange", renderBar);
          applyFilter();
        });
      });
    };
    const applyFilter = () => {
      Array.from(grid.children).forEach((el) => {
        if (active === "all") el.classList.remove("v41-cat-hidden");
        else el.classList.toggle("v41-cat-hidden", classifyStatsCard(el) !== active);
      });
    };
    view.insertBefore(bar, grid);
    renderBar();
    window.addEventListener("lanmap:langchange", renderBar);
    applyFilter();
    const mo = new MutationObserver(() => { renderBar(); applyFilter(); });
    mo.observe(grid, { childList: true });
  }

  // ── PHASE 1: Stats Cards (Backup Health Auditor + Power Cost Calculator) ──
  async function refreshPhase1Stats() {
    const grid = document.getElementById("stats-grid");
    const auditGrid = document.getElementById("audit-grid") || grid;
    if (!grid) return;
    try {
      const [ba, pc] = await Promise.all([
        fetchJson("/api/v41/backup-audit"),
        fetchJson("/api/v41/power-cost"),
      ]);
      renderBackupAuditCard(auditGrid, ba);
      renderPowerCostCard(grid, pc);
    } catch (_) {}
  }

  function trBaText(s) {
    let str = String(s || "");
    const exact = {
      "Local Topology Store": ["v41BaTopo", "Local Topology Store"],
      "Local Settings Store": ["v41BaSet", "Local Settings Store"],
      "Git Config & Topology History": ["v41BaGit", "Git Config & Topology History"],
      "Google Drive Off-Site Sync": ["v41BaGdrive", "Google Drive Off-Site Sync"],
      "TrueNAS / ZFS Snapshots": ["v41BaTruenas", "TrueNAS / ZFS Snapshots"],
      "Copy 1 (Local)": ["v41BaCopy1", "Copy 1 (Local)"],
      "Copy 2 (Versioned)": ["v41BaCopy2v", "Copy 2 (Versioned)"],
      "Copy 2 (NAS)": ["v41BaCopy2n", "Copy 2 (NAS)"],
      "Copy 3 (Off-Site)": ["v41BaCopy3", "Copy 3 (Off-Site)"],
      "Not found": ["v41BaMissing", "Not found"],
      "Active local Git repo": ["v41BaGitOk", "Active local Git repo"],
      "Not initialized yet": ["v41BaNotInit", "Not initialized yet"],
      "Configured": ["v41BaCfgOk", "Configured"],
      "Off-site cloud backup not enabled": ["v41BaOffsiteOff", "Off-site cloud backup not enabled"],
    };
    if (exact[str]) return t(exact[str][0], exact[str][1]);
    str = str.replace(/^Updated\s+([\d.]+)h\s+ago\s*(\([^)]+\))?/i, (_, h, sz) => `${t("v41BaUpdated", "Updated")} ${h}${t("v41BaHoursAgo", "h ago")}${sz ? " " + sz : ""}`);
    str = str.replace(/^Linked\s*/i, `${t("v41BaLinked", "Linked")} `);
    return str;
  }

  function renderBackupAuditCard(grid, d) {
    let card = document.getElementById("v41-backup-audit-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v41-backup-audit-card";
      card.className = "stats-chart-card";
      grid.appendChild(card);
    }
    const gCol = d.score >= 80 ? "#22c55e" : d.score >= 60 ? "#f59e0b" : "#ef4444";
    const rows = (d.checks || []).map((c) => {
      const col = c.status === "ok" ? "#22c55e" : c.status === "warn" ? "#f59e0b" : "#ef4444";
      return `<div style="display:flex;justify-content:space-between;gap:8px;padding:4px 0;border-bottom:1px solid var(--border);font-size:11.5px">
        <span><b style="color:${col}">●</b> ${esc(trBaText(c.name))} <span class="hint">(${esc(trBaText(c.tier))})</span></span>
        <span class="hint">${esc(trBaText(c.detail))}</span>
      </div>`;
    }).join("");
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <div style="display:flex;align-items:center;gap:8px">
          <h3>📦 ${esc(t("v41BackupTitle", "3-2-1 Backup Health Auditor"))}</h3>
          <span class="badge" style="color:${gCol};border-color:${gCol};font-weight:700">${esc(d.grade)} (${d.score}%)</span>
        </div>
        <button type="button" class="btn xs" id="v41-ba-ref">↻</button>
      </div>
      ${rows}
    `;
    card.querySelector("#v41-ba-ref")?.addEventListener("click", refreshPhase1Stats);
  }

  function renderPowerCostCard(grid, d) {
    let card = document.getElementById("v41-power-cost-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v41-power-cost-card";
      card.className = "stats-chart-card";
      grid.appendChild(card);
    }
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>🌡️ ${esc(t("v41PowerTitle", "Rack Power Cost & Thermal"))}</h3>
        <div style="display:flex;align-items:center;gap:5px">
          <input id="v41-pc-rate" type="number" step="0.01" min="0.01" max="5" value="${esc(d.rateEurKwh)}" style="width:68px;padding:2px 5px;font-size:11.5px" title="€/kWh" />
          <span class="hint">€/kWh</span>
          <button type="button" class="btn xs primary" id="v41-pc-save">✓</button>
        </div>
      </div>
      <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:6px;text-align:center;margin-bottom:8px">
        <div style="padding:6px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v41PwrLoad", "Load"))}</div><b>${d.totalWatts} W</b></div>
        <div style="padding:6px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v41PwrMonth", "Month"))}</div><b style="color:#38bdf8">€${d.eurMonth}</b></div>
        <div style="padding:6px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v41PwrYear", "Year"))}</div><b>€${d.eurYear}</b></div>
        <div style="padding:6px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v41PwrHeat", "Heat"))}</div><b style="color:#f59e0b">${d.btuHr} BTU/h</b></div>
      </div>
      <div class="hint" style="font-size:11px">⚡ ${esc(t("v41PowerTop", "Top draw"))}: ${(d.topConsumers || []).slice(0, 4).map((x) => `${esc(x.label)} (${x.watts}W)`).join(" · ")}</div>
    `;
    card.querySelector("#v41-pc-save")?.addEventListener("click", async () => {
      const rate = Number(card.querySelector("#v41-pc-rate")?.value || 0.15);
      const res = await fetchJson("/api/v41/power-cost/rate", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ rate }) });
      renderPowerCostCard(grid, res);
    });
  }

  // ── PHASE 1: Dedicated ⚡ Flows Tab (Flow Builder + SSH Vault + Console + WoL) ─
  let _flowsSub = "builder"; // builder | vault | console | wol
  let _flows = [];
  let _flowTemplates = [];
  let _flowHistory = [];
  let _curFlowIdx = 0;
  let _selNodeId = null;
  let _connectFrom = null;
  let _jsonMode = false;
  let _traceLog = [];
  let _sshKeys = [];
  let _bootSeqs = [];
  let _savedScripts = [];

  const PALETTE_INTEG = {
    trigger_rmm_endpoint: "rmm",
    trigger_win_event: "rmm",
    pull_itglue: "itglue",
    pull_cmdb: "netbox",
    pull_rmm: "rmm",
    logic_rmm_wait: "rmm",
    act_ansible: "ansible",
    act_rmm_script: "rmm",
    act_semaphore: "semaphore",
    act_plug: "smart_plugs",
    act_proxmox: "proxmox",
    act_itglue_sync: "itglue",
    act_cmdb_sync: "netbox",
    act_jsm_assets_sync: "jsm",
    act_ai_analyze: "ai_triage",
    act_email: "email_relay",
  };
  let _v61IntegStatus = null;
  let _v61IntegHints = {};
  let _v61ShowAllBlocks = false;
  async function ensureIntegStatus() {
    if (_v61IntegStatus) return _v61IntegStatus;
    try {
      const r = await fetchJson("/api/v61/integrations/status");
      if (r && r.integrations) {
        _v61IntegStatus = r.integrations;
        _v61IntegHints = r.settings_hints || {};
      }
    } catch (_) {}
    return _v61IntegStatus || {};
  }

  const PALETTE = [
    { catKey: "v41PalTriggers", cat: "Triggers", color: "var(--accent, #38bdf8)", items: [
      { type: "trigger_offline", icon: "🔴", labelKey: "v41BlkOffline", label: "Device Offline", cfg: { target: "192.168.0.1", offlineMin: 2 } },
      { type: "trigger_latency", icon: "📈", labelKey: "v41BlkLatency", label: "High Latency", cfg: { target: "192.168.0.1", ms: 150 } },
      { type: "trigger_cron", icon: "🕒", labelKey: "v41BlkCron", label: "Schedule (Cron)", cfg: { cron: "0 3 * * *" } },
      { type: "trigger_spot_price", icon: "⚡", labelKey: "v41BlkSpotPrice", label: "Spot-Price Spike", cfg: { centsKwh: 25 } },
      { type: "trigger_presence", icon: "🏠", labelKey: "v41BlkPresence", label: "Presence Event", cfg: { target: "Phone", event: "arrived" } },
      { type: "trigger_ups_battery", icon: "🔋", labelKey: "v41BlkUpsBat", label: "UPS Low Battery", cfg: { thresholdPct: 20 } },
      { type: "trigger_ssl_expiry", icon: "🔐", labelKey: "v41BlkSslExp", label: "SSL / Cipher Alert", cfg: { daysLeft: 14 } },
      { type: "trigger_webhook", icon: "🪝", labelKey: "v41BlkWebhookTrig", label: "Inbound Webhook", cfg: { target: "external" } },
      { type: "trigger_rmm_endpoint", icon: "🖥️", labelKey: "v56BlkRmmTrig", label: "RMM Endpoint Alert", cfg: { agentId: "", condition: "service_down", serviceName: "nginx" } },
      { type: "trigger_snmp_trap", icon: "📡", labelKey: "v73BlkSnmpTrap", label: "SNMP Trap Received", cfg: { oidPrefix: "1.3.6.1.4.1.6527.3.1.3", source: "", minSeverity: "critical", contains: "" } },
      { type: "trigger_win_event", icon: "🪟", labelKey: "v56BlkWinEvt", label: "Windows Event Viewer ID", cfg: { agentId: "", logName: "System", eventId: "7034", level: "Error", contains: "" } },
    ]},
    { catKey: "v41PalIntegrations", cat: "Pull & Pipelines", color: "var(--teal, #06b6d4)", items: [
      { type: "pull_itglue", icon: "📘", labelKey: "v50BlkPullItg", label: "Pull IT Glue", cfg: { resource: "configurations", filter: "expiring<14d" } },
      { type: "pull_cmdb", icon: "🗄️", labelKey: "v50BlkPullCmdb", label: "Pull CMDB / JSM", cfg: { provider: "netbox/jsm" } },
      { type: "pull_rmm", icon: "🖥️", labelKey: "v50BlkPullRmm", label: "Pull RMM Alerts", cfg: { provider: "Syncro/Datto" } },
      { type: "pull_tickets", icon: "🎫", labelKey: "v50BlkPullTk", label: "Pull Open Tickets", cfg: {} },
    ]},
    { catKey: "v41PalLogic", cat: "Logic & Checks", color: "var(--amber, #f59e0b)", items: [
      { type: "logic_if", icon: "⚖️", labelKey: "v58BlkLogicIf", label: "IF / ELSE Condition", cfg: { field: "prev.output", op: "contains", value: "OK", negate: false } },
      { type: "logic_and_or", icon: "🧩", labelKey: "v58BlkLogicAndOr", label: "AND / OR / NOT Gate", cfg: { mode: "AND", negate: false, rules: [{ field: "exit_code", op: "==", value: "0" }, { field: "prev.output", op: "contains", value: "OK" }] } },
      { type: "logic_maint", icon: "🗓️", labelKey: "v41BlkMaint", label: "Maintenance Check", cfg: { target: "" } },
      { type: "logic_time_window", icon: "⏰", labelKey: "v41BlkTimeWin", label: "Time-of-Day Gate", cfg: { startHHMM: "07:00", endHHMM: "22:00" } },
      { type: "logic_delay", icon: "⏱️", labelKey: "v41BlkDelay", label: "Wait / Delay", cfg: { delaySec: 10 } },
      { type: "logic_ping", icon: "📡", labelKey: "v41BlkPing", label: "Ping / Port Check", cfg: { host: "192.168.0.1", port: 80 } },
      { type: "logic_http_check", icon: "🌐", labelKey: "v41BlkHttpChk", label: "HTTP Status Check", cfg: { url: "http://192.168.0.1", expectStatus: 200 } },
      { type: "logic_map_fields", icon: "🔀", labelKey: "v50BlkMapFields", label: "Filter & Map Fields", cfg: { condition: "count>0", mapSubject: "Alert: {{item.name}}", mapBody: "{{item.ip}} — {{prev.output}}" } },
      { type: "logic_circuit_breaker", icon: "🛡️", labelKey: "v50BlkCircuit", label: "Flap Guard (Max/hr)", cfg: { maxPerHour: 3, cooldownSec: 300 } },
      { type: "logic_approval", icon: "✋", labelKey: "v50BlkApproval", label: "Admin Approval Gate", cfg: { prompt: "Approve recovery for {{node.ip}}?" } },
      { type: "logic_rmm_wait", icon: "🩺", labelKey: "v56BlkRmmWait", label: "Wait Until Service Recovers", cfg: { agentId: "", serviceName: "nginx", timeoutSec: 60 } },
    ]},
    { catKey: "v41PalRecovery", cat: "Recovery & Scripts", color: "var(--purple, #a855f7)", items: [
      { type: "act_bash_ssh", icon: "🐚", labelKey: "v41BlkBash", label: "Bash Script (SSH)", cfg: { host: "", user: "root", port: 22, keyId: "", script: "uptime && df -h" } },
      { type: "act_powershell", icon: "🪟", labelKey: "v41BlkPs", label: "PowerShell Script", cfg: { psMode: "powershell_ssh", host: "", user: "Administrator", port: 22, keyId: "", script: "Get-Service | Select -First 5" } },
      { type: "act_ansible", icon: "📜", labelKey: "v41BlkAnsible", label: "Ansible Playbook", cfg: { playbook: "ping-all.yml", limit: "" } },
      { type: "act_rmm_script", icon: "🛡️", labelKey: "v56BlkRmmScript", label: "Run RMM Agent Script", cfg: { agentId: "", shell: "bash", script: "systemctl restart nginx" } },
      { type: "act_semaphore", icon: "🚀", labelKey: "v41BlkSemaphore", label: "Semaphore / AWX", cfg: { templateId: "1" } },
      { type: "act_plug", icon: "🔌", labelKey: "v41BlkPlug", label: "Smart Plug Cycle", cfg: { plug: "Shelly Plug", offSec: 10 } },
      { type: "act_docker", icon: "🐳", labelKey: "v41BlkDocker", label: "Docker Restart", cfg: { container: "" } },
      { type: "act_proxmox", icon: "🖥️", labelKey: "v41BlkProxmox", label: "Proxmox Reboot", cfg: { vmid: "100" } },
      { type: "act_wol", icon: "⚡", labelKey: "v41BlkWol", label: "Wake-on-LAN", cfg: { mac: "" } },
      { type: "act_http_webhook", icon: "📤", labelKey: "v41BlkHttpAct", label: "HTTP Webhook", cfg: { url: "", method: "POST", body: "{}" } },
      { type: "act_ticket", icon: "🎫", labelKey: "v41BlkTicket", label: "Create Ticket", cfg: { subject: "LAN NOC Incident", priority: "high", description: "" } },
      { type: "act_postmortem", icon: "📝", labelKey: "v41BlkPostmortem", label: "Post-Mortem Report", cfg: { title: "Automated Outage Post-Mortem", durationMin: 15 } },
      { type: "act_itglue_sync", icon: "📘", labelKey: "v41BlkItGlue", label: "Sync IT Glue", cfg: {} },
      { type: "act_cmdb_sync", icon: "🗄️", labelKey: "v41BlkCmdb", label: "Sync NetBox/Snipe-IT", cfg: {} },
      { type: "act_jsm_assets_sync", icon: "🔷", labelKey: "v50BlkJsmSync", label: "Sync Atlassian JSM Assets", cfg: {} },
      { type: "act_ai_analyze", icon: "🧠", labelKey: "v51BlkAiAnalyze", label: "AI Triage / Summarize", cfg: { mode: "triage", instruction: "Classify severity (critical/warn/ignore) and summarize", input: "{{prev.output}}" } },
      { type: "act_plugin_block", icon: "🧩", labelKey: "v53BlkPlugin", label: "Plugin SDK Block", cfg: { pluginId: "sample_ping_health", blockId: "sample_log_summary", input: "{{prev.output}}" } },
      { type: "act_quarantine", icon: "🚫", labelKey: "v50BlkQuarantine", label: "Quarantine Rogue Host", cfg: { target: "{{node.ip}}", reason: "Automated quarantine" } },
      { type: "act_subflow", icon: "🔁", labelKey: "v50BlkSubflow", label: "Call Sub-Flow", cfg: { flowId: "" } },
    ]},
    { catKey: "v41PalNotify", cat: "Notifications", color: "var(--green, #22c55e)", items: [
      { type: "notify_alert", icon: "📣", labelKey: "v41BlkAlert", label: "Routed Alert", cfg: { message: "Recovery complete" } },
      { type: "act_email", icon: "✉️", labelKey: "v59BlkEmail", label: "Send Email (SMTP / Google / M365)", cfg: { to: "", subject: "LAN NOC Alert: {{node.label}}", body: "{{prev.output}}" } },
      { type: "notify_audio", icon: "🔊", labelKey: "v41BlkAudio", label: "Audio Chime / TTS", cfg: { kind: "alert", message: "LAN NOC alert triggered" } },
    ]},
  ];

  const CFG_LABEL_KEYS = {
    oidPrefix: ["v73CfgOidPrefix", "Trap OID starts with"],
    source: ["v73CfgTrapSource", "From IP (empty = any)"],
    minSeverity: ["v73CfgMinSeverity", "Minimum severity"],
    contains: ["v73CfgContains", "Text contains"],
    target: ["v41CfgTarget", "Target"],
    offlineMin: ["v41CfgOfflineMin", "Offline (min)"],
    plug: ["v41CfgPlug", "Smart Plug"],
    offSec: ["v41CfgOffSec", "Off (sec)"],
    host: ["v41CfgHost", "Host / IP"],
    port: ["v41CfgPort", "Port"],
    delaySec: ["v41CfgDelaySec", "Delay (sec)"],
    message: ["v41CfgMessage", "Message"],
    playbook: ["v41CfgPlaybook", "Playbook"],
    limit: ["v41CfgLimit", "Limit"],
    user: ["v41CfgUser", "User"],
    mac: ["v41CfgMac", "MAC"],
    ms: ["v41CfgMs", "Latency (ms)"],
    cron: ["v41CfgCron", "Cron"],
    container: ["v41CfgContainer", "Container"],
    vmid: ["v41CfgVmid", "VMID"],
    templateId: ["v41CfgTplId", "Template ID"],
    centsKwh: ["v41CfgCents", "Threshold (c/kWh)"],
    thresholdPct: ["v41CfgBatPct", "Battery (%)"],
    daysLeft: ["v41CfgDaysLeft", "Days Left"],
    startHHMM: ["v41CfgStartHm", "Start (HH:MM)"],
    endHHMM: ["v41CfgEndHm", "End (HH:MM)"],
    url: ["v41CfgUrl", "URL"],
    method: ["v41CfgMethod", "HTTP Method"],
    body: ["v41CfgBody", "JSON Body"],
    expectStatus: ["v41CfgStatus", "Expected HTTP"],
    subject: ["v41CfgSubject", "Subject"],
    priority: ["v41CfgPriority", "Priority"],
    description: ["v41CfgDesc", "Description"],
    title: ["v41CfgTitle", "Title"],
    durationMin: ["v41CfgDurMin", "Duration (min)"],
    kind: ["v41CfgAudioKind", "Chime (alert/recovery/critical)"],
    event: ["v41CfgEvent", "Event (arrived/departed)"],
  };

  const STARTER_LABEL_KEYS = {
    "Fiber ONT Auto-Recovery": "v41ExFlowName",
    "Device Offline": "v41BlkOffline",
    "Maintenance Check": "v41BlkMaint",
    "Smart Plug Cycle": "v41BlkPlug",
    "Wait & Ping Check": "v41BlkPing",
    "Recovered Alert": "v41ExRecovered",
    "Ansible Failover": "v41ExFailover",
    "Fiber ONT recovered automatically!": "v41ExRecMsg",
    "Shelly ONT Power": "v41ExPlugName",
    // 7 Flow Templates
    "WAN Outage → Plug Reboot → Verify → Ticket": "v41TplWan",
    "Spot-Price Spike → Time Gate → Shed Load": "v41TplSpot",
    "UPS Low Battery → Shutdown → Post-Mortem": "v41TplUps",
    "Presence Arrived → Wake Workstation": "v41TplPres",
    "Nightly Schedule → IT Glue & CMDB Sync": "v41TplNightly",
    "IT Glue Pull → Filter/Map → Push Zendesk/Jira Ticket": "v41TplItgPipe",
    "Honeypot Alert → Circuit-Breaker → Approval → Quarantine": "v41TplHoneypot",
    // Template node labels (reusing existing keys where exact match)
    "WAN Gateway Offline": "v41TplNWanOff",
    "Verify Online": "v41TplNVerify",
    "Recovery Chime": "v41TplNChime",
    "Open Helpdesk Ticket": "v41TplNTicket",
    "Spot Price Spike": "v41BlkSpotPrice",
    "Daytime Window": "v41TplNDayWin",
    "HA Power-Save Hook": "v41TplNHaSave",
    "Spot Spike Alert": "v41TplNSpotAlert",
    "UPS Battery < 20%": "v41BlkUpsBat",
    "Critical Voice Alert": "v41TplNVoice",
    "Shutdown Non-Critical": "v41TplNShut",
    "Generate Post-Mortem": "v41BlkPostmortem",
    "Member Arrived Home": "v41TplNArrived",
    "Active Hours": "v41TplNActiveHrs",
    "Wake Workstation": "v41TplNWakePc",
    "Welcome Alert": "v41TplNWelcome",
    "Nightly 03:00": "v41TplNNightly",
    "Sync IT Glue Docs": "v41BlkItGlue",
    "Sync NetBox/Snipe-IT": "v41BlkCmdb",
    "Sync Complete": "v41TplNSyncDone",
    "Daily 08:00": "v41TplNDaily",
    "Pull IT Glue Assets": "v50BlkPullItg",
    "Filter & Map Fields": "v50BlkMapFields",
    "Push Zendesk / Jira Ticket": "v41BlkTicket",
    "Honeypot / ARP Alert": "v41TplNHoneyTrig",
    "Flap Guard (3/hr)": "v50BlkCircuit",
    "Admin Approval Gate": "v50BlkApproval",
    "Quarantine Host": "v50BlkQuarantine",
    "Open P1 Security Ticket": "v41TplNP1Ticket",
  };

  function trStarter(s) {
    const k = STARTER_LABEL_KEYS[String(s || "")];
    return k ? t(k, String(s)) : String(s ?? "");
  }

  function cfgLabel(k) {
    const pair = CFG_LABEL_KEYS[k];
    return pair ? t(pair[0], pair[1]) : k;
  }

  function nodeColor(ntype) {
    for (const g of PALETTE) {
      if (g.items.some((it) => it.type === ntype)) return g.color;
    }
    return "#38bdf8";
  }

  const NODE_SVG_MAP = {
    trigger_offline: "alert",
    trigger_latency: "barChart",
    trigger_cron: "clock",
    trigger_spot_price: "zap",
    trigger_presence: "home",
    trigger_ups_battery: "battery",
    trigger_ssl_expiry: "lock",
    trigger_webhook: "link",
    trigger_rmm_endpoint: "monitor",
    trigger_win_event: "alert",
    trigger_snmp_trap: "radio",
    pull_itglue: "fileText",
    pull_cmdb: "server",
    pull_rmm: "monitor",
    pull_tickets: "tag",
    logic_maint: "clock",
    logic_time_window: "clock",
    logic_delay: "clock",
    logic_ping: "radio",
    logic_http_check: "globe",
    logic_map_fields: "shuffle",
    logic_circuit_breaker: "shield",
    logic_approval: "shield",
    logic_rmm_wait: "activity",
    act_bash_ssh: "tools",
    act_powershell: "monitor",
    act_ansible: "fileText",
    act_rmm_script: "shield",
    act_semaphore: "rocket",
    act_plug: "plug",
    act_docker: "box",
    act_proxmox: "server",
    act_wol: "zap",
    act_http_webhook: "send",
    act_ticket: "tag",
    act_postmortem: "fileText",
    act_itglue_sync: "fileText",
    act_cmdb_sync: "server",
    act_jsm_assets_sync: "box",
    act_ai_analyze: "brain",
    act_plugin_block: "services",
    act_quarantine: "shield",
    act_subflow: "refresh",
    notify_alert: "bell",
    act_email: "mail",
    notify_audio: "bell",
  };

  function nodeIcon(ntype, size = 14) {
    const svgName = NODE_SVG_MAP[ntype] || "zap";
    if (window.LanMapIcons?.svgIcon) {
      return `<span style="color:${nodeColor(ntype)};display:inline-flex;align-items:center;flex-shrink:0">${window.LanMapIcons.svgIcon(svgName, size, true)}</span>`;
    }
    for (const g of PALETTE) {
      const f = g.items.find((it) => it.type === ntype);
      if (f) return f.icon;
    }
    return "⚡";
  }

  async function loadFlowsData() {
    try {
      const [fl, kk, bs, sc, tp, hi] = await Promise.all([
        fetchJson("/api/v41/flows"),
        fetchJson("/api/v41/ssh-keys"),
        fetchJson("/api/v41/boot-seq"),
        fetchJson("/api/v41/scripts"),
        fetchJson("/api/v41/flows/templates").catch(() => ({ templates: [] })),
        fetchJson("/api/v41/flows/history").catch(() => ({ history: [] })),
      ]);
      _flows = fl.flows || [];
      _sshKeys = kk.keys || [];
      _bootSeqs = bs.sequences || [];
      _savedScripts = sc.scripts || [];
      _flowTemplates = tp.templates || [];
      _flowHistory = hi.history || [];
    } catch (_) {}
  }

  function stashMountedAutoCards() {
    let stash = document.getElementById("v41-auto-stash");
    if (!stash) {
      stash = document.createElement("div");
      stash.id = "v41-auto-stash";
      stash.className = "hidden";
      document.body.appendChild(stash);
    }
    ["v30-ansible-card", "v24-wol-card", "settings-v40-selfheal-card", "settings-v45-shutdown-card", "settings-v33-power-card"].forEach((cid) => {
      const c = document.getElementById(cid);
      if (c && c.parentElement && c.parentElement.id !== "v41-auto-stash") {
        stash.appendChild(c);
      }
    });
  }

  async function renderFlowsView(reload = true) {
    const view = document.getElementById("flows-view");
    if (!view) return;
    stashMountedAutoCards();
    if (reload) await loadFlowsData();
    const tabs = [
      ["builder", `🧩 ${t("v41SubBuilder", "Visual Flow Builder")}`],
      ["selfheal", `🩹 ${t("v40HealTitle", "Self-Healing Automation Rules")}`],
      ["ansible", `📜 ${t("v41SubAnsible", "Ansible Automation")}`],
      ["vault", `🔑 ${t("v41SubVault", "SSH Key Vault")} (${_sshKeys.length})`],
      ["console", `🖥️ ${t("v41SubConsole", "Quick Remote Console")}`],
      ["wol", `⚡ ${t("v41SubWol", "WoL & Boot Sequences")}`],
    ];
    const barMax = _flowsSub === "builder" ? "1540px" : "1180px";
    view.innerHTML = `
      <div class="v41-bar" style="justify-content:space-between;max-width:${barMax}">
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
          ${tabs.map(([k, lbl]) => `<button type="button" class="v41-pill ${_flowsSub === k ? "active" : ""}" data-sub="${k}">${esc(lbl)}</button>`).join("")}
        </div>
        <div id="v41-top-actions" style="display:flex;gap:6px;flex-wrap:wrap"></div>
      </div>
      <div id="v41-sub-host"></div>
    `;
    view.querySelectorAll(".v41-pill[data-sub]").forEach((b) => {
      b.addEventListener("click", () => { _flowsSub = b.dataset.sub; renderFlowsView(false); });
    });
    const host = view.querySelector("#v41-sub-host");
    const acts = view.querySelector("#v41-top-actions");
    if (_flowsSub === "builder") renderFlowBuilder(host, acts);
    else if (_flowsSub === "selfheal") renderSelfHealSubView(host);
    else if (_flowsSub === "ansible") renderAnsibleSubView(host);
    else if (_flowsSub === "vault") renderSshVault(host);
    else if (_flowsSub === "console") renderQuickConsole(host);
    else renderWolOrchestrator(host);
  }

  function renderSelfHealSubView(host) {
    host.innerHTML = `<div id="v41-selfheal-mount" style="max-width:1180px;margin:0 auto"></div>`;
    const mount = host.querySelector("#v41-selfheal-mount");
    const card = document.getElementById("settings-v40-selfheal-card");
    if (card && mount) {
      card.classList.remove("hidden", "v41-cat-hidden");
      card.style.display = "";
      mount.appendChild(card);
    } else if (mount) {
      mount.innerHTML = `<div class="settings-card"><p class="hint">${esc(t("v24Loading", "Loading…"))}</p></div>`;
    }
  }

  function renderAnsibleSubView(host) {
    host.innerHTML = `<div id="v41-ansible-mount" style="max-width:1180px;margin:0 auto"></div>`;
    const mount = host.querySelector("#v41-ansible-mount");
    const card = document.getElementById("v30-ansible-card");
    if (card && mount) {
      card.classList.remove("hidden", "v41-cat-hidden");
      card.style.display = "";
      mount.appendChild(card);
    } else if (mount) {
      mount.innerHTML = `<div class="settings-card"><p class="hint">Ansible Automation module loading…</p></div>`;
    }
  }

  function relocateAuditAndAutoCards() {
    const auditGrid = document.getElementById("audit-grid");
    if (auditGrid) {
      ["domains-certs", "vpn-inventory", "alert-history", "events"].forEach((sid) => {
        const el = document.querySelector(`#stats-grid > [data-stats-id="${sid}"]`);
        if (el) auditGrid.appendChild(el);
      });
    }
    // Keep Ansible & Scheduled WoL out of Stats (hosted in Automation tab)
    let stash = document.getElementById("v41-auto-stash");
    if (!stash) {
      stash = document.createElement("div");
      stash.id = "v41-auto-stash";
      stash.className = "hidden";
      document.body.appendChild(stash);
    }
    ["v30-ansible-card", "v24-wol-card"].forEach((cid) => {
      const c = document.getElementById(cid);
      if (c && c.parentElement && c.parentElement.id === "stats-grid") {
        stash.appendChild(c);
      }
    });
    ["settings-v40-selfheal-card", "settings-v45-shutdown-card", "settings-v33-power-card"].forEach((cid) => {
      const c = document.getElementById(cid);
      if (c && c.parentElement && c.parentElement.classList.contains("settings-grid")) {
        stash.appendChild(c);
      }
    });
  }

  function makeEmptyFlow() {
    return { id: "flow_" + Date.now().toString(36), name: t("v41FlowDefaultName", "New Recovery Flow"), enabled: true, nodes: [], edges: [] };
  }

  function renderFlowBuilder(host, acts) {
    if (!_flows.length) {
      _flows = [makeEmptyFlow()];
      _curFlowIdx = 0;
    }
    const flow = _flows[_curFlowIdx] || _flows[0];
    if (!flow) return;
    acts.innerHTML = `
      <select id="v41-fl-sel" style="padding:4px 8px;border-radius:7px;background:var(--panel);color:var(--text);border:1px solid var(--border);font-size:12px">
        ${_flows.map((f, i) => `<option value="${i}" ${i === _curFlowIdx ? "selected" : ""}>${esc(trStarter(f.name))}</option>`).join("")}
        <option value="__new__">＋ ${esc(t("v41FlowNew", "New Flow"))} (Empty)</option>
      </select>
      ${_flowTemplates.length ? `<select id="v41-fl-tpl" style="padding:4px 8px;border-radius:7px;background:var(--panel);color:var(--text);border:1px solid var(--border);font-size:12px" title="${esc(t("v41FlowTemplates", "Load Flow Template"))}">
        <option value="">📚 ${esc(t("v41FlowTemplates", "Templates…"))}</option>
        ${_flowTemplates.map((tp, i) => `<option value="${i}">${esc(trStarter(tp.name))}</option>`).join("")}
      </select>` : ""}
      <button type="button" class="btn xs" id="v41-fl-new">＋ ${esc(t("v41FlowNew", "New Flow"))}</button>
      <button type="button" class="btn xs" id="v41-fl-ai" disabled style="border-color:#a855f7;color:#c084fc;opacity:0.45;cursor:not-allowed" title="${esc(t("v51AiNotConfiguredTip", "Enable Local AI in Settings → Local AI & Copilot to use AI Build"))}">🧠 ${esc(t("v51AiBuildFlow", "AI Build"))}</button>
      <button type="button" class="btn xs" id="v41-fl-dup" title="${esc(t("v41FlowDup", "Duplicate Flow"))}">⎘</button>
      <button type="button" class="btn xs ${_jsonMode ? "primary" : ""}" id="v41-fl-json" title="${esc(t("v54FlowJsonTip", "Toggle Live JSON Editor"))}">{ } ${esc(t("v54FlowJsonBtn", "JSON"))}</button>
      <button type="button" class="btn xs" id="v41-fl-exp" title="${esc(t("v41FlowExport", "Export JSON"))}">⬇</button>
      <button type="button" class="btn xs" id="v41-fl-imp" title="${esc(t("v41FlowImport", "Import JSON"))}">⬆</button>
      <button type="button" class="btn xs" id="v41-fl-del" title="${esc(t("v41FlowDel", "Delete Flow"))}">🗑</button>
      <button type="button" class="btn xs" id="v41-fl-dry">▶ ${esc(t("v41FlowDry", "Dry-Run"))}</button>
      <button type="button" class="btn xs" id="v41-fl-run" style="border-color:#22c55e;color:#22c55e">🚀 ${esc(t("v41FlowLive", "Live Run"))}</button>
      <button type="button" class="btn xs primary" id="v41-fl-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
    `;
    acts.querySelector("#v41-fl-sel")?.addEventListener("change", (e) => {
      if (e.target.value === "__new__") {
        _flows.unshift(makeEmptyFlow());
        _curFlowIdx = 0; _selNodeId = null; _traceLog = [];
        renderFlowBuilder(host, acts);
        return;
      }
      _curFlowIdx = Number(e.target.value || 0); _selNodeId = null; renderFlowBuilder(host, acts);
    });
    acts.querySelector("#v41-fl-tpl")?.addEventListener("change", (e) => {
      const idx = e.target.value;
      if (idx === "") return;
      const tp = _flowTemplates[Number(idx)];
      if (!tp) return;
      const cloned = JSON.parse(JSON.stringify(tp));
      cloned.id = "flow_" + Date.now().toString(36);
      cloned.enabled = true;
      _flows.unshift(cloned);
      _curFlowIdx = 0; _selNodeId = null; _traceLog = [];
      renderFlowBuilder(host, acts);
    });
    acts.querySelector("#v41-fl-new")?.addEventListener("click", () => {
      _flows.unshift(makeEmptyFlow());
      _curFlowIdx = 0; _selNodeId = null; _traceLog = [];
      renderFlowBuilder(host, acts);
    });
    const aiBtn = acts.querySelector("#v41-fl-ai");
    if (aiBtn) {
      fetchJson("/api/v51/ai/options").then((opts) => {
        if (opts && opts.aiConfigured) {
          aiBtn.disabled = false;
          aiBtn.style.opacity = "1";
          aiBtn.style.cursor = "pointer";
          aiBtn.title = t("v51AiBuildFlow", "AI Build");
        }
      }).catch(() => {});
    }
    aiBtn?.addEventListener("click", () => {
      if (aiBtn.disabled) return;
      document.getElementById("v41-ai-build-modal")?.remove();
      const modal = document.createElement("div");
      modal.id = "v41-ai-build-modal";
      modal.className = "modal-backdrop open";
      modal.innerHTML = `
        <div class="modal-card" style="max-width:560px;width:95vw">
          <div class="modal-head">
            <h3>🧠 ${esc(t("v51AiBuildFlow", "AI Build"))}</h3>
            <button type="button" class="btn xs" id="v41-aib-x">✕</button>
          </div>
          <div style="padding:14px;display:flex;flex-direction:column;gap:10px">
            <div class="hint" style="font-size:12px;line-height:1.45">${esc(t("v51AiBuildPrompt", "Describe the automation flow in plain language (e.g. 'Daily pull IT Glue expiring items, AI triage, and open Zendesk ticket'):"))}</div>
            <textarea id="v41-aib-txt" rows="4" style="width:100%;padding:9px 11px;font-size:12.5px;line-height:1.45;background:var(--surface);color:var(--text);border:1px solid var(--border);border-radius:8px;resize:vertical" placeholder="${esc(t("v51AiBuildPrompt", "Describe the automation flow in plain language..."))}"></textarea>
            <div id="v41-aib-status" class="hint" style="min-height:18px;font-size:12px"></div>
            <div style="display:flex;justify-content:flex-end;gap:8px">
              <button type="button" class="btn xs" id="v41-aib-cancel">${esc(t("cancelBtn", "Cancel"))}</button>
              <button type="button" class="btn xs primary" id="v41-aib-go" style="border-color:#a855f7">🧠 ${esc(t("v51AiBuildFlow", "AI Build"))}</button>
            </div>
          </div>
        </div>
      `;
      document.body.appendChild(modal);
      window.LanMapIcons?.applyIcons?.();
      const close = () => modal.remove();
      const txtEl = modal.querySelector("#v41-aib-txt");
      const stEl = modal.querySelector("#v41-aib-status");
      const goBtn = modal.querySelector("#v41-aib-go");
      const runBuild = async () => {
        const prompt = (txtEl?.value || "").trim();
        if (!prompt) { txtEl?.focus(); return; }
        if (goBtn) goBtn.disabled = true;
        if (txtEl) txtEl.disabled = true;
        const t0 = Date.now();
        const thinkTxt = t("v45AiThinking", "Thinking locally...").replace(/^⏳\s*/, "");
        if (stEl) {
          stEl.innerHTML = `<span style="display:inline-flex;align-items:center;gap:6px"><svg class="ln-spin" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="var(--accent,#38bdf8)" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a9 9 0 1 1-6.219-8.56"/></svg>${esc(thinkTxt)} <b id="v41-aib-sec">(0s)</b></span>`;
        }
        const progTimer = setInterval(() => {
          const secEl = modal.querySelector("#v41-aib-sec");
          if (secEl) secEl.textContent = `(${Math.floor((Date.now() - t0) / 1000)}s)`;
        }, 1000);
        try {
          const curLang = window.LanMapI18n?.getLang?.() || "en";
          const res = await fetchJson("/api/v51/ai/build-flow", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ prompt, lang: curLang }) });
          clearInterval(progTimer);
          if (res.flow && Array.isArray(res.flow.nodes)) {
            _flows.unshift(res.flow);
            _curFlowIdx = 0; _selNodeId = null;
            _traceLog = [{ ts: new Date().toTimeString().slice(0, 8), label: res.flow.name, branch: "ok", detail: `Generated via ${res.source || "AI"} (${res.flow.nodes.length} nodes)` }];
            if (stEl) stEl.innerHTML = `<span style="color:var(--green,#22c55e);font-weight:600">✓ ${esc(res.flow.name)} (${res.flow.nodes.length} · ${esc(res.source || "AI")})</span>`;
            renderFlowBuilder(host, acts);
            setTimeout(close, 900);
          } else {
            throw new Error(res.error || "No flow returned");
          }
        } catch (err) {
          clearInterval(progTimer);
          if (goBtn) goBtn.disabled = false;
          if (txtEl) txtEl.disabled = false;
          if (stEl) stEl.innerHTML = `<span style="color:var(--danger-text,#f87171)">✕ ${esc(trMsg(err.message || String(err)))}</span>`;
        }
      };
      modal.querySelector("#v41-aib-x")?.addEventListener("click", close);
      modal.querySelector("#v41-aib-cancel")?.addEventListener("click", close);
      modal.querySelector("#v41-aib-go")?.addEventListener("click", runBuild);
      modal.addEventListener("click", (e) => { if (e.target === modal) close(); });
      txtEl?.addEventListener("keydown", (e) => { if ((e.ctrlKey || e.metaKey) && e.key === "Enter") runBuild(); });
      setTimeout(() => txtEl?.focus(), 40);
    });
    acts.querySelector("#v41-fl-dup")?.addEventListener("click", () => {
      const copy = JSON.parse(JSON.stringify(flow));
      copy.id = "flow_" + Date.now().toString(36);
      copy.name = `${flow.name} (Copy)`;
      _flows.unshift(copy);
      _curFlowIdx = 0; _selNodeId = null;
      renderFlowBuilder(host, acts);
    });
    acts.querySelector("#v41-fl-json")?.addEventListener("click", () => {
      _jsonMode = !_jsonMode;
      renderFlowBuilder(host, acts);
    });
    acts.querySelector("#v41-fl-exp")?.addEventListener("click", () => {
      const blob = new Blob([JSON.stringify(flow, null, 2)], { type: "application/json" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = `${flow.id || "flow"}.json`;
      a.click();
    });
    acts.querySelector("#v41-fl-imp")?.addEventListener("click", () => {
      const txt = window.prompt(t("v41FlowImportPrompt", "Paste exported Flow JSON:"), "");
      if (!txt) return;
      try {
        const obj = JSON.parse(txt);
        if (!Array.isArray(obj.nodes)) throw new Error("Invalid flow JSON");
        obj.id = "flow_" + Date.now().toString(36);
        _flows.unshift(obj);
        _curFlowIdx = 0; _selNodeId = null;
        renderFlowBuilder(host, acts);
      } catch (err) { window.alert(err.message); }
    });
    acts.querySelector("#v41-fl-del")?.addEventListener("click", async () => {
      if (!window.confirm(`${t("v41FlowDelConfirm", "Delete flow")} "${flow.name}"?`)) return;
      const res = await fetchJson("/api/v41/flows/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: flow.id }) });
      const nextFlows = Array.isArray(res.flows) ? res.flows : _flows.filter((x) => x.id !== flow.id);
      _flows = nextFlows.length ? nextFlows : [makeEmptyFlow()];
      _curFlowIdx = 0; _selNodeId = null; _traceLog = [];
      renderFlowBuilder(host, acts);
    });
    const saveCur = async () => {
      const res = await fetchJson("/api/v41/flows", { method: "POST", headers: adminHeaders(), body: JSON.stringify(flow) });
      _flows = res.flows || _flows;
      _curFlowIdx = Math.max(0, _flows.findIndex((x) => x.id === flow.id));
    };
    acts.querySelector("#v41-fl-save")?.addEventListener("click", async () => {
      await saveCur();
      _traceLog = [{ ts: new Date().toTimeString().slice(0, 8), label: flow.name, branch: "ok", detail: t("v41FlowSaved", "Flow saved ✓") }];
      renderFlowBuilder(host, acts);
    });
    const runFlow = async (dryRun) => {
      await saveCur();
      const res = await fetchJson("/api/v41/flows/run", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: flow.id, dryRun }) });
      _traceLog = res.trace || [];
      if (!dryRun) {
        _traceLog.forEach((tr) => {
          if (tr.audioEvent) {
            window.LanMapV49?.playChime?.(tr.audioEvent.kind || "alert");
            if (tr.audioEvent.message) window.LanMapV49?.speakAlert?.(tr.audioEvent.message);
          }
        });
      }
      fetchJson("/api/v41/flows/history").then((h) => { _flowHistory = h.history || []; }).catch(() => {});
      renderFlowBuilder(host, acts);
      // Animate live canvas node execution trace sequentially
      _traceLog.forEach((tr, i) => {
        setTimeout(() => {
          const el = host.querySelector(`.v41-node[data-nid="${tr.nodeId}"]`);
          if (el) el.classList.add(tr.branch === "fail" ? "run-fail" : "run-ok");
        }, i * 160);
      });
    };
    acts.querySelector("#v41-fl-dry")?.addEventListener("click", () => runFlow(true));
    acts.querySelector("#v41-fl-run")?.addEventListener("click", () => runFlow(false));

    if (!_v61IntegStatus) {
      ensureIntegStatus().then(() => { if (_v61IntegStatus) renderFlowsView(true); });
    }
    const integMap = _v61IntegStatus || {};
    let _hiddenBlkCount = 0;
    const palHtml = PALETTE.map((g, idx) => {
      if (!window._v41OpenPalGroups) window._v41OpenPalGroups = new Set([PALETTE[0]?.catKey || "v41PalTrig"]);
      const isOpen = window._v41OpenPalGroups.has(g.catKey);
      const visibleItems = g.items.filter((it) => {
        const req = PALETTE_INTEG[it.type];
        if (!req || integMap[req] === undefined || integMap[req]) return true;
        _hiddenBlkCount++;
        return _v61ShowAllBlocks;
      });
      if (!visibleItems.length) return "";
      return `
      <details class="v41-pal-group" data-pcat="${esc(g.catKey)}" ${isOpen ? "open" : ""} style="border:1px solid var(--border);border-radius:8px;padding:4px 6px;background:var(--panel-2)">
        <summary class="v41-pal-cat" style="color:${g.color};cursor:pointer;list-style:none;display:flex;align-items:center;justify-content:space-between;padding:4px 3px;margin:0;user-select:none">
          <span>▸ ${esc(t(g.catKey, g.cat))}</span>
          <span class="badge" style="font-size:10px;padding:0 5px">${visibleItems.length}</span>
        </summary>
        <div style="display:flex;flex-direction:column;gap:4px;margin-top:5px">
          ${visibleItems.map((it) => {
            const req = PALETTE_INTEG[it.type];
            const uncfg = req && integMap[req] === false;
            const hint = _v61IntegHints[req] || {};
            if (uncfg) {
              return `<div style="display:flex;align-items:center;gap:4px;opacity:0.55">
                <button type="button" class="v41-pal-btn" data-add="${esc(it.type)}" style="flex:1" title="${esc(t("v61FlowNotCfg", "Integration not configured yet"))}">${nodeIcon(it.type, 14)}<span>${esc(t(it.labelKey, it.label))}</span></button>
                <button type="button" class="btn xs v61-cfg-jump" data-cat="${esc(hint.cat || "integrations")}" title="${esc(hint.label || "Configure")}" style="padding:2px 6px;font-size:10px">⚙↗</button>
              </div>`;
            }
            return `<button type="button" class="v41-pal-btn" data-add="${esc(it.type)}">${nodeIcon(it.type, 14)}<span>${esc(t(it.labelKey, it.label))}</span></button>`;
          }).join("")}
        </div>
      </details>`;
    }).join("");

    if (_jsonMode) {
      host.innerHTML = `
        <div style="max-width:1540px;margin:0 auto;background:var(--panel);border:1px solid var(--border);border-radius:12px;padding:12px;display:flex;flex-direction:column;gap:8px">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
            <div style="display:flex;align-items:center;gap:8px">
              <strong style="font-size:13px">{ } ${esc(t("v54FlowJsonTitle", "Live Flow JSON Editor"))}</strong>
              <span id="v41-json-status" class="badge ok" style="font-size:11px">✓ ${esc(t("v54JsonValid", "Valid JSON"))} (${(flow.nodes || []).length} / ${(flow.edges || []).length})</span>
            </div>
            <div style="display:flex;gap:6px;flex-wrap:wrap">
              <button type="button" class="btn xs" id="v41-json-fmt">${esc(t("v54JsonFormat", "Format"))}</button>
              <button type="button" class="btn xs" id="v41-json-copy">${esc(t("v43WhCopyUrl", "Copy"))}</button>
              <button type="button" class="btn xs primary" id="v41-json-apply">${esc(t("v54JsonApply", "Apply to Canvas"))}</button>
              <button type="button" class="btn xs" id="v41-json-visual">${esc(t("v54JsonVisual", "Visual View"))}</button>
            </div>
          </div>
          <textarea id="v41-json-ed" spellcheck="false" style="width:100%;min-height:480px;font-family:ui-monospace,Consolas,monospace;font-size:12px;line-height:1.45;padding:10px;border-radius:8px;border:1px solid var(--border);background:var(--surface,#0b1120);color:var(--text,#e2e8f0);resize:vertical;box-sizing:border-box">${esc(JSON.stringify(flow, null, 2))}</textarea>
        </div>
      `;
      const ed = host.querySelector("#v41-json-ed");
      const st = host.querySelector("#v41-json-status");
      const validate = () => {
        try {
          const parsed = JSON.parse(ed.value);
          if (!parsed || typeof parsed !== "object") throw new Error("Root must be a JSON object");
          if (!Array.isArray(parsed.nodes)) throw new Error("Missing 'nodes' array");
          if (parsed.edges && !Array.isArray(parsed.edges)) throw new Error("'edges' must be an array");
          const ids = new Set(parsed.nodes.map((n) => n?.id).filter(Boolean));
          if (ids.size !== parsed.nodes.length) throw new Error("Every node must have a unique 'id'");
          for (const e of (parsed.edges || [])) {
            if (!ids.has(e?.from) || !ids.has(e?.to)) throw new Error(`Edge references unknown node (${e?.from} -> ${e?.to})`);
          }
          if (st) {
            st.className = "badge ok";
            st.style.color = "";
            st.textContent = `✓ ${t("v54JsonValid", "Valid JSON")} (${parsed.nodes.length} / ${(parsed.edges || []).length})`;
          }
          return parsed;
        } catch (err) {
          if (st) {
            st.className = "badge";
            st.style.color = "var(--danger-text,#f87171)";
            st.textContent = `✕ ${err.message}`;
          }
          return null;
        }
      };
      ed?.addEventListener("input", validate);
      host.querySelector("#v41-json-fmt")?.addEventListener("click", () => {
        const p = validate();
        if (p && ed) ed.value = JSON.stringify(p, null, 2);
      });
      host.querySelector("#v41-json-copy")?.addEventListener("click", (ev) => {
        navigator.clipboard?.writeText(ed?.value || "").catch(() => {});
        const b = ev.currentTarget;
        const orig = b.textContent;
        b.textContent = "✓";
        setTimeout(() => { b.textContent = orig; }, 1200);
      });
      host.querySelector("#v41-json-apply")?.addEventListener("click", () => {
        const p = validate();
        if (!p) return;
        p.id = flow.id || p.id || ("flow_" + Date.now().toString(36));
        _flows[_curFlowIdx] = p;
        _selNodeId = null;
        _jsonMode = false;
        renderFlowBuilder(host, acts);
      });
      host.querySelector("#v41-json-visual")?.addEventListener("click", () => {
        _jsonMode = false;
        renderFlowBuilder(host, acts);
      });
      window.LanMapV43?.renderFlowWebhooksCard?.();
      return;
    }

    const selNode = (flow.nodes || []).find((n) => n.id === _selNodeId) || null;
    host.innerHTML = `
      <div class="v41-flow-shell">
        <div class="v41-panel">
          <div class="v41-panel-title" style="display:flex;align-items:center;justify-content:space-between;gap:6px">
            <span style="display:inline-flex;align-items:center;gap:5px">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("box", 15, true) : ""}<span>${esc(t("v41PaletteTitle", "Node Palette"))}</span></span>
            <button type="button" class="btn xs" id="v61-pal-toggle" style="font-size:10px;padding:2px 7px" title="${esc(t("v61PalToggleTip", "Show only blocks for configured integrations, or show all blocks"))}">${_v61ShowAllBlocks ? esc(t("v61PalReadyOnly", "Ready Only")) : esc(t("v61PalShowAll", "Show All")) + (_hiddenBlkCount ? ` (+${_hiddenBlkCount})` : "")}</button>
          </div>
          <div class="hint" style="font-size:11px">${esc(t("v41PaletteHint", "Click a block to add it to the canvas, drag to position, and click 🔗 to wire branches."))}</div>
          ${palHtml}
        </div>
        <div class="v41-canvas-wrap">
          <div class="v41-canvas-inner" id="v41-canvas">
            <svg class="v41-svg" id="v41-wires"></svg>
          </div>
        </div>
        <div class="v41-panel">
          <div class="v41-panel-title">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("settings", 15, true) : ""}<span>${esc(t("v41InspectorTitle", "Inspector & Live Trace"))}</span></div>
          <label class="hint" style="font-size:11px">${esc(t("v41FlowNameLbl", "Flow Name"))}</label>
          <input id="v41-fl-name" type="text" value="${esc(trStarter(flow.name))}" />
          <div id="v41-node-insp" style="border-top:1px solid var(--border);padding-top:8px"></div>
          <div style="border-top:1px solid var(--border);padding-top:8px;margin-top:auto">
            <div class="v41-panel-title" style="font-size:11.5px;margin-bottom:4px">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("fileText", 13, true) : ""}<span>${esc(t("v41TraceTitle", "Execution Trace"))}</span></div>
            <div id="v41-trace-box" style="max-height:190px;overflow:auto;display:flex;flex-direction:column;gap:4px;font-size:11px">
              ${_traceLog.length ? _traceLog.map((tr) => `
                <div style="padding:4px 6px;border-radius:6px;border:1px solid var(--border);background:var(--surface,var(--panel-2))">
                  <span style="color:${tr.branch === "fail" ? "#ef4444" : "#22c55e"};font-weight:700">${tr.branch === "fail" ? "✕" : "✓"}</span>
                  <b>${esc(tr.label)}</b> <span class="hint">${esc(tr.ts || "")}</span><br/>
                  <span class="hint">${esc(tr.detail)}</span>
                </div>`).join("") : `<div class="hint">${esc(t("v41TraceEmpty", "Click ▶ Dry-Run or 🚀 Live Run to trace execution."))}</div>`}
            </div>
            ${_flowHistory.length ? `<div style="border-top:1px solid var(--border);margin-top:8px;padding-top:6px">
              <div class="v41-panel-title" style="font-size:11px;margin-bottom:4px">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("clock", 13, true) : ""}<span>${esc(t("v41HistoryTitle", "Recent Runs"))} (${_flowHistory.length})</span></div>
              <div style="max-height:110px;overflow:auto;display:flex;flex-direction:column;gap:3px;font-size:10.5px">
                ${_flowHistory.slice(0, 8).map((h) => `<div style="display:flex;justify-content:space-between;gap:4px"><span style="color:${h.status === "ok" ? "#22c55e" : "#f59e0b"}">●</span><span style="flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(h.flowName)} ${h.dryRun ? "(dry)" : ""}</span><span class="hint">${h.durationMs || 0}ms</span></div>`).join("")}
              </div>
            </div>` : ""}
          </div>
        </div>
      </div>
    `;

    host.querySelector("#v41-fl-name")?.addEventListener("input", (e) => { flow.name = e.target.value; });
    host.querySelector("#v61-pal-toggle")?.addEventListener("click", () => {
      _v61ShowAllBlocks = !_v61ShowAllBlocks;
      renderFlowsView(true);
    });
    host.querySelectorAll(".v61-cfg-jump").forEach((b) => {
      b.addEventListener("click", (ev) => {
        ev.stopPropagation();
        const cat = b.dataset.cat || "integrations";
        document.getElementById("tab-settings")?.click();
        setTimeout(() => window._openSettingsCategory?.(cat), 130);
      });
    });
    host.querySelectorAll(".v41-pal-group").forEach((det) => {
      det.addEventListener("toggle", () => {
        if (!window._v41OpenPalGroups) window._v41OpenPalGroups = new Set();
        if (det.open) window._v41OpenPalGroups.add(det.dataset.pcat);
        else window._v41OpenPalGroups.delete(det.dataset.pcat);
      });
    });
    host.querySelectorAll("[data-add]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const typ = btn.dataset.add;
        let tmpl = null;
        for (const g of PALETTE) { const f = g.items.find((x) => x.type === typ); if (f) tmpl = f; }
        if (!tmpl) return;
        const idx = (flow.nodes || []).length;
        const nid = "n" + Date.now().toString(36).slice(-4) + idx;
        const node = { id: nid, type: typ, label: t(tmpl.labelKey, tmpl.label), x: 40 + (idx % 4) * 240, y: 40 + Math.floor(idx / 4) * 140, cfg: JSON.parse(JSON.stringify(tmpl.cfg)) };
        flow.nodes.push(node);
        _selNodeId = nid;
        renderFlowBuilder(host, acts);
      });
    });

    const canvas = host.querySelector("#v41-canvas");
    const svg = host.querySelector("#v41-wires");
    const maxX = Math.max(1320, ...(flow.nodes || []).map((n) => (Number(n.x) || 0) + 280));
    const maxY = Math.max(560, ...(flow.nodes || []).map((n) => (Number(n.y) || 0) + 180));
    canvas.style.width = `${maxX}px`;
    canvas.style.height = `${maxY}px`;

    const drawWires = () => {
      const nm = Object.fromEntries((flow.nodes || []).map((n) => [n.id, n]));
      svg.innerHTML = (flow.edges || []).map((e) => {
        const a = nm[e.from], b = nm[e.to];
        if (!a || !b) return "";
        const x1 = (a.x || 0) + 200, y1 = (a.y || 0) + (e.branch === "fail" ? 64 : 36);
        const x2 = (b.x || 0), y2 = (b.y || 0) + 42;
        const dx = Math.max(40, Math.abs(x2 - x1) * 0.5);
        const col = e.branch === "fail" ? "#ef4444" : "#22c55e";
        return `<path d="M ${x1} ${y1} C ${x1 + dx} ${y1}, ${x2 - dx} ${y2}, ${x2} ${y2}" fill="none" stroke="${col}" stroke-width="2.4" opacity="0.85"/>`;
      }).join("");
    };

    (flow.nodes || []).forEach((n) => {
      const el = document.createElement("div");
      el.className = "v41-node" + (n.id === _selNodeId ? " sel" : "");
      el.dataset.nid = n.id;
      el.style.left = (n.x || 20) + "px";
      el.style.top = (n.y || 20) + "px";
      const col = nodeColor(n.type);
      const summary = Object.entries(n.cfg || {}).filter(([k]) => k !== "script").slice(0, 2).map(([k, v]) => `${cfgLabel(k)}: ${trStarter(v)}`).join(" · ") || (n.cfg?.script ? `${n.cfg.script.slice(0, 34)}…` : "—");
      el.innerHTML = `
        <div class="v41-node-head" style="border-left:4px solid ${col}">
          <span style="display:inline-flex;align-items:center;gap:5px;min-width:0">${nodeIcon(n.type, 13)}<span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(trStarter(n.label))}</span></span>
          <span style="display:flex;gap:3px">
            <button type="button" class="btn xs v41-wire-ok" title="${esc(t("v41WireOkTip", "Wire Success (OK) branch"))}" style="padding:1px 4px;font-size:10px;color:#22c55e">🔗</button>
            <button type="button" class="btn xs v41-wire-fail" title="${esc(t("v41WireFailTip", "Wire Failure branch"))}" style="padding:1px 4px;font-size:10px;color:#ef4444">✕→</button>
          </span>
        </div>
        <div class="v41-node-body">${esc(summary)}</div>
      `;
      el.addEventListener("mousedown", (ev) => {
        if (ev.target.closest("button")) return;
        if (_connectFrom && _connectFrom.id !== n.id) {
          flow.edges.push({ from: _connectFrom.id, to: n.id, branch: _connectFrom.branch });
          _connectFrom = null;
          renderFlowBuilder(host, acts);
          return;
        }
        _selNodeId = n.id;
        const sx = ev.clientX, sy = ev.clientY, ox = n.x || 0, oy = n.y || 0;
        const onMove = (m) => {
          n.x = Math.max(8, ox + (m.clientX - sx));
          n.y = Math.max(8, oy + (m.clientY - sy));
          el.style.left = n.x + "px";
          el.style.top = n.y + "px";
          drawWires();
        };
        const onUp = () => {
          window.removeEventListener("mousemove", onMove);
          window.removeEventListener("mouseup", onUp);
          renderFlowBuilder(host, acts);
        };
        window.addEventListener("mousemove", onMove);
        window.addEventListener("mouseup", onUp);
      });
      el.querySelector(".v41-wire-ok")?.addEventListener("click", (e) => { e.stopPropagation(); _connectFrom = { id: n.id, branch: "ok" }; });
      el.querySelector(".v41-wire-fail")?.addEventListener("click", (e) => { e.stopPropagation(); _connectFrom = { id: n.id, branch: "fail" }; });
      canvas.appendChild(el);
    });
    drawWires();

    // Node Inspector
    const insp = host.querySelector("#v41-node-insp");
    if (!selNode) {
      insp.innerHTML = `<div class="hint" style="font-size:11.5px">${esc(t("v41SelectNodeHint", "Click a node on the canvas to configure its target, script, SSH key, or delete it."))}</div>`;
    } else {
      const cfg = selNode.cfg || (selNode.cfg = {});
      const isScript = selNode.type === "act_bash_ssh" || selNode.type === "act_powershell";
      const keyOpts = `<option value="">${esc(t("v41DefSshKey", "(Default SSH key / agent)"))}</option>` + _sshKeys.map((k) => `<option value="${esc(k.id)}" ${cfg.keyId === k.id ? "selected" : ""}>🔑 ${esc(k.name)} (${esc(k.keyType)})</option>`).join("");
      insp.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px">
          <b style="display:inline-flex;align-items:center;gap:6px">${nodeIcon(selNode.type, 15)}<span>${esc(trStarter(selNode.label))}</span></b>
          <button type="button" class="btn xs danger" id="v41-n-del">🗑</button>
        </div>
        <div style="display:flex;flex-direction:column;gap:6px;font-size:11.5px">
          <input id="v41-ni-lbl" type="text" value="${esc(trStarter(selNode.label))}" placeholder="${esc(t("v41NodeLabelPh", "Label"))}" style="width:100%" />
          ${Object.keys(cfg).filter((k) => k !== "script" && k !== "keyId" && k !== "psMode").map((k) =>
            `<label class="hint" style="font-size:10.5px">${esc(cfgLabel(k))}<input class="v41-ni-cfg" data-k="${esc(k)}" type="text" value="${esc(trStarter(cfg[k]))}" style="width:100%;margin-top:2px" /></label>`
          ).join("")}
          ${selNode.type === "act_powershell" ? `
            <label class="hint" style="font-size:10.5px">${esc(t("v41ModeLbl", "Mode"))}
              <select id="v41-ni-psmode" style="width:100%;margin-top:2px">
                <option value="powershell_ssh" ${cfg.psMode !== "powershell_local" ? "selected" : ""}>${esc(t("v41PsSshOpt", "PowerShell over SSH (Windows OpenSSH)"))}</option>
                <option value="powershell_local" ${cfg.psMode === "powershell_local" ? "selected" : ""}>${esc(t("v41PsLocalOpt", "Local PowerShell (Windows Host)"))}</option>
              </select>
            </label>` : ""}
          ${isScript ? `
            <label class="hint" style="font-size:10.5px">${esc(t("v41SshKeyLbl", "SSH Vault Key"))}<select id="v41-ni-key" style="width:100%;margin-top:2px">${keyOpts}</select></label>
            <label class="hint" style="font-size:10.5px">${esc(t("v41ScriptLbl", "Script"))} (${selNode.type === "act_bash_ssh" ? "Bash" : "PowerShell"})
              <textarea id="v41-ni-scr" rows="5" style="width:100%;margin-top:2px;font-family:ui-monospace,monospace;font-size:11px">${esc(cfg.script || "")}</textarea>
            </label>` : ""}
        </div>
      `;
      insp.querySelector("#v41-ni-lbl")?.addEventListener("input", (e) => { selNode.label = e.target.value; });
      insp.querySelectorAll(".v41-ni-cfg").forEach((inp) => inp.addEventListener("input", () => { cfg[inp.dataset.k] = inp.value; }));
      insp.querySelector("#v41-ni-key")?.addEventListener("change", (e) => { cfg.keyId = e.target.value; });
      insp.querySelector("#v41-ni-psmode")?.addEventListener("change", (e) => { cfg.psMode = e.target.value; });
      insp.querySelector("#v41-ni-scr")?.addEventListener("input", (e) => { cfg.script = e.target.value; });
      insp.querySelector("#v41-n-del")?.addEventListener("click", () => {
        flow.nodes = flow.nodes.filter((x) => x.id !== selNode.id);
        flow.edges = flow.edges.filter((e) => e.from !== selNode.id && e.to !== selNode.id);
        _selNodeId = null;
        renderFlowBuilder(host, acts);
      });
    }
    window.LanMapV43?.renderFlowWebhooksCard?.();
  }

  // ── SSH Key Vault Sub-View ────────────────────────────────────────────────
  function renderSshVault(host) {
    const rows = _sshKeys.map((k) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:8px 10px;border:1px solid var(--border);border-radius:8px;font-size:12px">
        <div style="min-width:0">
          <b>🔑 ${esc(k.name)}</b> <span class="badge ok">${esc(k.keyType)}</span>
          <div class="hint" style="font-size:11px"><code>${esc(k.fingerprint)}</code> · ${esc((k.createdAt || "").slice(0, 10))}</div>
        </div>
        <div style="display:flex;gap:5px">
          ${k.publicKey ? `<button type="button" class="btn xs v41-k-copy" data-pub="${esc(k.publicKey)}">📋 ${esc(t("v41CopyPub", "Copy .pub"))}</button>` : ""}
          ${k.manual ? `<span class="badge" title="Mounted on disk">🔒 ro</span>` : `<button type="button" class="btn xs danger v41-k-del" data-id="${esc(k.id)}">✕</button>`}
        </div>
      </div>
    `).join("");
    host.innerHTML = `
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:14px;max-width:1180px;margin:0 auto">
        <div class="settings-card">
          <div class="settings-card-head"><h2>🔑 ${esc(t("v41VaultGenTitle", "Generate Ed25519 Keypair"))}</h2></div>
          <p class="hint">${esc(t("v41VaultHint", "Private keys are saved server-side with 0600 permissions and are never sent back to the browser."))}</p>
          <div class="v24-row">
            <input id="v41-kg-name" type="text" placeholder="${esc(t("v41VaultNamePh", "Key name (e.g. homelab-root)"))}" style="flex:1" />
            <button type="button" class="btn xs primary" id="v41-kg-btn">⚡ ${esc(t("v41VaultGenBtn", "Generate Key"))}</button>
          </div>
          <div id="v41-kg-msg" class="hint" style="margin-top:6px"></div>
          <div style="margin-top:12px;display:flex;flex-direction:column;gap:6px">${rows || `<div class="hint">${esc(t("v41VaultEmpty", "No SSH keys stored in vault yet."))}</div>`}</div>
        </div>
        <div class="settings-card">
          <div class="settings-card-head"><h2>📥 ${esc(t("v41VaultImpTitle", "Import Existing Private Key"))}</h2></div>
          <input id="v41-ki-name" type="text" placeholder="${esc(t("v41VaultNamePh", "Key name (e.g. proxmox-admin)"))}" style="width:100%;margin-bottom:8px" />
          <textarea id="v41-ki-pem" rows="8" placeholder="-----BEGIN OPENSSH PRIVATE KEY-----&#10;...&#10;-----END OPENSSH PRIVATE KEY-----" style="width:100%;font-family:ui-monospace,monospace;font-size:11px;padding:8px"></textarea>
          <div class="v24-row" style="margin-top:8px">
            <button type="button" class="btn xs primary" id="v41-ki-btn">💾 ${esc(t("v41VaultImpBtn", "Save to Vault"))}</button>
            <span id="v41-ki-msg" class="hint"></span>
          </div>
        </div>
        <div class="settings-card" style="grid-column:1 / -1">
          <div class="settings-card-head"><h2>🛡️ ${esc(t("v41VaultManualTitle", "Manual / Read-Only File Mount Guide (Zero Browser Exposure)"))}</h2></div>
          <p class="hint">${esc(t("v41VaultManualHint", "Prefer never pasting a private key into a browser? Place or read-only mount your key directly into /data/ssh_keys/ (*.key, *.pem, or id_*) with 0600 permissions — LAN NOC auto-discovers it on reload."))}</p>
          <pre style="background:#090d16;color:#e2e8f0;border:1px solid var(--border);border-radius:8px;padding:10px;font-size:11.5px;overflow:auto;margin:6px 0 0"><code># 1) Linux / Host filesystem (0600 permissions):
cp ~/.ssh/id_ed25519 /path/to/lannoc/data/ssh_keys/homelab.key
cp ~/.ssh/id_ed25519.pub /path/to/lannoc/data/ssh_keys/homelab.key.pub
chmod 600 /path/to/lannoc/data/ssh_keys/homelab.key

# 2) Docker Compose (read-only bind mount — container cannot modify key):
volumes:
  - ./data:/data
  - ~/.ssh/id_ed25519:/data/ssh_keys/homelab.key:ro
  - ~/.ssh/id_ed25519.pub:/data/ssh_keys/homelab.key.pub:ro

# 3) Kubernetes Secret mount:
# Mount Secret key as /data/ssh_keys/homelab.key with defaultMode: 0400 (readOnly: true)</code></pre>
        </div>
      </div>
    `;
    host.querySelector("#v41-kg-btn")?.addEventListener("click", async () => {
      const msg = host.querySelector("#v41-kg-msg");
      try {
        const res = await fetchJson("/api/v41/ssh-keys/generate", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ name: host.querySelector("#v41-kg-name")?.value?.trim() }) });
        _sshKeys = res.keys || [];
        renderFlowsView(false);
      } catch (e) { if (msg) msg.textContent = "❌ " + trMsg(e.message); }
    });
    host.querySelector("#v41-ki-btn")?.addEventListener("click", async () => {
      const msg = host.querySelector("#v41-ki-msg");
      try {
        const res = await fetchJson("/api/v41/ssh-keys/import", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ name: host.querySelector("#v41-ki-name")?.value?.trim(), privateKey: host.querySelector("#v41-ki-pem")?.value }) });
        _sshKeys = res.keys || [];
        renderFlowsView(false);
      } catch (e) { if (msg) msg.textContent = "❌ " + trMsg(e.message); }
    });
    host.querySelectorAll(".v41-k-copy").forEach((b) => b.addEventListener("click", () => {
      navigator.clipboard?.writeText(b.dataset.pub || "");
      b.textContent = `✓ ${t("v41Copied", "Copied")}`;
      setTimeout(() => { b.textContent = `📋 ${t("v41CopyPub", "Copy .pub")}`; }, 1400);
    }));
    host.querySelectorAll(".v41-k-del").forEach((b) => b.addEventListener("click", async () => {
      const res = await fetchJson("/api/v41/ssh-keys/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id }) });
      _sshKeys = res.keys || [];
      renderFlowsView(false);
    }));
  }

  // ── Quick Remote Console Sub-View (Bash SSH + PowerShell) ─────────────────
  function renderQuickConsole(host) {
    const topoNodes = (window.TOPOLOGY_DATA?.nodes || window.__lanmapTopology?.nodes || []).filter((n) => n.ip);
    host.innerHTML = `
      <div class="settings-card" style="max-width:1180px;margin:0 auto">
        <div class="settings-card-head">
          <h2>🖥️ ${esc(t("v41ConsoleTitle", "Quick Remote Console (Bash SSH & PowerShell)"))}</h2>
          <button type="button" class="btn xs primary" id="v41-con-run">▶ ${esc(t("v41ConsoleRun", "Run Script"))}</button>
        </div>
        <div class="v24-row" style="margin-bottom:8px">
          <select id="v41-con-mode" style="width:190px">
            <option value="bash_ssh">🐚 ${esc(t("v41ConBashOpt", "Bash via SSH"))}</option>
            <option value="powershell_ssh">🪟 ${esc(t("v41ConPsSshOpt", "PowerShell via SSH"))}</option>
            <option value="powershell_local">💻 ${esc(t("v41ConPsLocOpt", "Local PowerShell"))}</option>
          </select>
          <input id="v41-con-host" list="v41-host-dl" type="text" placeholder="${esc(t("v41ConHostPh", "Host / IP (e.g. 192.168.0.101)"))}" style="flex:1;min-width:150px" />
          <datalist id="v41-host-dl">${topoNodes.map((n) => `<option value="${esc(n.ip)}">${esc(n.label || n.id)}</option>`).join("")}</datalist>
          <input id="v41-con-user" type="text" value="root" placeholder="${esc(t("v41ConUserPh", "User"))}" style="width:110px" />
          <input id="v41-con-port" type="number" value="22" style="width:68px" />
          <select id="v41-con-key" style="width:185px">
            <option value="">${esc(t("v41DefSshKey", "(Default SSH key / agent)"))}</option>
            ${_sshKeys.map((k) => `<option value="${esc(k.id)}">🔑 ${esc(k.name)}</option>`).join("")}
          </select>
        </div>
        <div style="display:flex;gap:5px;flex-wrap:wrap;margin-bottom:6px">
          <button type="button" class="btn xs v41-preset" data-cmd="uptime && uname -a && df -h /">${esc(t("v41PreLinux", "Linux Health"))}</button>
          <button type="button" class="btn xs v41-preset" data-cmd="ip -br a">ip -br a</button>
          <button type="button" class="btn xs v41-preset" data-cmd="docker ps --format 'table {{.Names}}\t{{.Status}}'">docker ps</button>
          <button type="button" class="btn xs v41-preset" data-cmd="Get-ComputerInfo | Select CsName,OsName,OsUptime">${esc(t("v41PreWinInfo", "Win Info"))}</button>
          <button type="button" class="btn xs v41-preset" data-cmd="Get-Service | Where-Object Status -eq Running | Select -First 12">${esc(t("v41PreWinSvc", "Win Services"))}</button>
        </div>
        <div class="v24-row" style="margin-bottom:6px">
          <input id="v41-con-sname" type="text" placeholder="${esc(t("v41ConScriptNamePh", "Save script as (e.g. Restart Nginx)…"))}" style="flex:1;min-width:180px" />
          <button type="button" class="btn xs" id="v41-con-save">💾 ${esc(t("v41ConSaveScript", "Save Script"))}</button>
        </div>
        ${_savedScripts.length ? `<div style="display:flex;gap:5px;flex-wrap:wrap;align-items:center;margin-bottom:8px">
          <span class="hint" style="font-size:11px">📚 ${esc(t("v41ConSavedTitle", "Saved"))}:</span>
          ${_savedScripts.map((s) => `<span style="display:inline-flex;align-items:center;gap:2px"><button type="button" class="btn xs v41-sscr-load" data-id="${esc(s.id)}">📜 ${esc(s.name)}</button><button type="button" class="btn xs danger v41-sscr-del" data-id="${esc(s.id)}" style="padding:1px 4px">✕</button></span>`).join("")}
        </div>` : ""}
        <textarea id="v41-con-scr" rows="4" placeholder="${esc(t("v41ConCmdPh", "Enter Bash or PowerShell commands…"))}" style="width:100%;font-family:ui-monospace,monospace;font-size:12px;padding:8px;margin-bottom:8px">uptime</textarea>
        <div class="v41-console-out" id="v41-con-out">${esc(t("v41ConReady", "Ready. Select a host & SSH key, then click ▶ Run Script."))}</div>
      </div>
    `;
    host.querySelectorAll(".v41-preset").forEach((b) => b.addEventListener("click", () => { host.querySelector("#v41-con-scr").value = b.dataset.cmd; }));
    host.querySelector("#v41-con-save")?.addEventListener("click", async () => {
      const name = host.querySelector("#v41-con-sname")?.value?.trim();
      const script = host.querySelector("#v41-con-scr")?.value?.trim();
      const out = host.querySelector("#v41-con-out");
      if (!name || !script) { if (out) out.textContent = "⚠️ " + t("v41ConScriptNamePh", "Enter a script name and commands."); return; }
      try {
        const res = await fetchJson("/api/v41/scripts", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            name,
            script,
            mode: host.querySelector("#v41-con-mode")?.value || "bash_ssh",
            host: host.querySelector("#v41-con-host")?.value?.trim() || "",
            user: host.querySelector("#v41-con-user")?.value?.trim() || "root",
            port: Number(host.querySelector("#v41-con-port")?.value || 22),
            keyId: host.querySelector("#v41-con-key")?.value || "",
          }),
        });
        _savedScripts = res.scripts || [];
        renderQuickConsole(host);
      } catch (e) { if (out) out.textContent = "❌ " + trMsg(e.message); }
    });
    host.querySelectorAll(".v41-sscr-load").forEach((b) => b.addEventListener("click", () => {
      const s = _savedScripts.find((x) => x.id === b.dataset.id);
      if (!s) return;
      host.querySelector("#v41-con-sname").value = s.name || "";
      host.querySelector("#v41-con-scr").value = s.script || "";
      if (s.mode) host.querySelector("#v41-con-mode").value = s.mode;
      if (s.host) host.querySelector("#v41-con-host").value = s.host;
      if (s.user) host.querySelector("#v41-con-user").value = s.user;
      if (s.port) host.querySelector("#v41-con-port").value = s.port;
      if (s.keyId !== undefined) host.querySelector("#v41-con-key").value = s.keyId;
    }));
    host.querySelectorAll(".v41-sscr-del").forEach((b) => b.addEventListener("click", async () => {
      const res = await fetchJson("/api/v41/scripts/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id }) });
      _savedScripts = res.scripts || [];
      renderQuickConsole(host);
    }));
    host.querySelector("#v41-con-run")?.addEventListener("click", async () => {
      const out = host.querySelector("#v41-con-out");
      out.textContent = t("v41ConRunning", "Running…");
      try {
        const res = await fetchJson("/api/v41/console/run", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            mode: host.querySelector("#v41-con-mode")?.value,
            host: host.querySelector("#v41-con-host")?.value?.trim(),
            user: host.querySelector("#v41-con-user")?.value?.trim(),
            port: Number(host.querySelector("#v41-con-port")?.value || 22),
            keyId: host.querySelector("#v41-con-key")?.value || "",
            script: host.querySelector("#v41-con-scr")?.value || "",
          }),
        });
        out.textContent = `[Exit ${res.exitCode} · ${res.durationMs}ms · ${res.mode} @ ${res.host}]\n` + (res.stdout || "") + (res.stderr ? `\n--- STDERR ---\n${res.stderr}` : "");
      } catch (e) {
        out.textContent = "❌ " + trMsg(e.message);
      }
    });
  }

  // ── WoL & Dependency Boot Orchestrator Sub-View ───────────────────────────
  function renderWolOrchestrator(host) {
    const seqRows = _bootSeqs.map((s) => `
      <div style="display:flex;justify-content:space-between;align-items:center;padding:6px 9px;border:1px solid var(--border);border-radius:8px;font-size:12px">
        <span><b>⚡ ${esc(s.name)}</b> <span class="hint">(${(s.steps || []).length} ${esc(t("v41WolSteps", "steps"))}: ${(s.steps || []).map((x) => esc(x.label || x.mac)).join(" → ")})</span></span>
        <span style="display:flex;gap:5px">
          <button type="button" class="btn xs primary v41-bs-run" data-id="${esc(s.id)}">▶ ${esc(t("v41WolBootBtn", "Boot"))}</button>
          <button type="button" class="btn xs danger v41-bs-del" data-id="${esc(s.id)}">✕</button>
        </span>
      </div>
    `).join("");
    host.innerHTML = `
      <div style="display:grid;grid-template-columns:1fr 1.4fr;gap:14px;max-width:1180px;margin:0 auto">
        <div class="settings-card">
          <div class="settings-card-head"><h2>⚡ ${esc(t("v41WolTitle", "Instant Wake-on-LAN"))}</h2></div>
          <div class="v24-row">
            <input id="v41-wol-mac" type="text" placeholder="AA:BB:CC:DD:EE:FF" style="flex:1" />
            <button type="button" class="btn xs primary" id="v41-wol-send">⚡ ${esc(t("v41WolBtn", "Wake"))}</button>
          </div>
          <div id="v41-wol-msg" class="hint" style="margin-top:6px"></div>
        </div>
        <div class="settings-card">
          <div class="settings-card-head">
            <h2>🪜 ${esc(t("v41BootSeqTitle", "Dependency Boot Sequences"))}</h2>
            <button type="button" class="btn xs primary" id="v41-bs-add">＋ ${esc(t("v24SaveBtn", "Save"))}</button>
          </div>
          <div class="v24-row" style="margin-bottom:6px">
            <input id="v41-bs-name" type="text" placeholder="${esc(t("v41BsNamePh", "Sequence (e.g. Homelab Cold Boot)"))}" style="flex:1" />
            <input id="v41-bs-mac" type="text" placeholder="MAC (AA:BB:CC:DD:EE:FF)" style="flex:1" />
            <input id="v41-bs-ip" type="text" placeholder="${esc(t("v41BsIpPh", "Wait IP (optional)"))}" style="width:130px" />
          </div>
          <div style="display:flex;flex-direction:column;gap:6px">${seqRows || `<div class="hint">${esc(t("v41BootSeqEmpty", "No boot sequences saved yet."))}</div>`}</div>
          <div id="v41-bs-msg" class="hint" style="margin-top:6px"></div>
        </div>
        <div id="v41-wol-sched-mount" style="grid-column:1 / -1"></div>
        <div id="v41-shutdown-mount" style="grid-column:1 / -1"></div>
        <div id="v41-power-plug-mount" style="grid-column:1 / -1"></div>
      </div>
    `;
    const schedMount = host.querySelector("#v41-wol-sched-mount");
    const wolCard = document.getElementById("v24-wol-card");
    if (schedMount && wolCard) {
      wolCard.classList.remove("hidden", "v41-cat-hidden");
      wolCard.style.display = "";
      schedMount.appendChild(wolCard);
    }
    const sdMount = host.querySelector("#v41-shutdown-mount");
    const sdCard = document.getElementById("settings-v45-shutdown-card");
    if (sdMount && sdCard) {
      sdCard.classList.remove("hidden", "v41-cat-hidden");
      sdCard.style.display = "";
      sdMount.appendChild(sdCard);
    }
    const ppMount = host.querySelector("#v41-power-plug-mount");
    const ppCard = document.getElementById("settings-v33-power-card");
    if (ppMount && ppCard) {
      ppCard.classList.remove("hidden", "v41-cat-hidden");
      ppCard.style.display = "";
      ppMount.appendChild(ppCard);
    }
    host.querySelector("#v41-wol-send")?.addEventListener("click", async () => {
      const m = host.querySelector("#v41-wol-msg");
      const macEl = host.querySelector("#v41-wol-mac");
      const mac = (macEl?.value || "").trim();
      if (!mac) {
        if (m) { m.style.color = "#f59e0b"; m.textContent = "⚠️ " + t("v41WolMacReq", "Please enter a MAC address (e.g. AA:BB:CC:DD:EE:FF)."); }
        macEl?.focus?.();
        return;
      }
      try {
        const res = await fetchJson("/api/v41/wol/send", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ mac }) });
        if (m) { m.style.color = "#22c55e"; m.textContent = `✅ ${t("v41WolSent", "Magic Packet sent to")} ${res.mac}`; }
      } catch (e) { if (m) { m.style.color = "#ef4444"; m.textContent = "❌ " + trMsg(e.message); } }
    });
    host.querySelector("#v41-bs-add")?.addEventListener("click", async () => {
      const name = host.querySelector("#v41-bs-name")?.value?.trim();
      const mac = host.querySelector("#v41-bs-mac")?.value?.trim();
      const waitIp = host.querySelector("#v41-bs-ip")?.value?.trim();
      if (!name || !mac) return;
      const res = await fetchJson("/api/v41/boot-seq", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ name, steps: [{ label: name, mac, waitIp, waitPort: 22 }] }) });
      _bootSeqs = res.sequences || [];
      renderFlowsView(false);
    });
    host.querySelectorAll(".v41-bs-run").forEach((b) => b.addEventListener("click", async () => {
      const m = host.querySelector("#v41-bs-msg");
      if (m) m.textContent = "⏳ …";
      try {
        const res = await fetchJson("/api/v41/boot-seq/run", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id }) });
        if (m) m.textContent = (res.ok === false ? "❌ " : "✅ ") + (res.log || []).map((x) => `${x.label}: ${x.detail}`).join(" · ");
      } catch (e) { if (m) m.textContent = "❌ " + trMsg(e.message); }
    }));
    host.querySelectorAll(".v41-bs-del").forEach((b) => b.addEventListener("click", async () => {
      const res = await fetchJson("/api/v41/boot-seq/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id }) });
      _bootSeqs = res.sequences || [];
      renderFlowsView(false);
    }));
  }

  function refreshLanguage() {
    const tab = document.getElementById("tab-flows");
    if (tab) tab.textContent = `⚡ ${t("v41AutoTabShort", "Automation")}`;
    const fv = document.getElementById("flows-view");
    if (fv && !fv.classList.contains("hidden")) renderFlowsView(false);
    refreshPhase1Stats();
  }

  window.LanMapV41 = { renderFlowsView, refreshLanguage, refreshPhase1Stats, relocateAuditAndAutoCards };

  function installScrollJumpGuard() {
    ["stats-view", "audit-view"].forEach((vid) => {
      const view = document.getElementById(vid);
      if (!view || view.dataset.v41ScrollGuard) return;
      view.dataset.v41ScrollGuard = "1";
      view.addEventListener("click", (e) => {
        const btn = e.target?.closest?.("button");
        if (!btn || btn.classList.contains("v42-dep-link") || btn.classList.contains("v40-jump")) return;
        const y = view.scrollTop;
        if (y <= 10) return;
        const restore = () => { if (view.scrollTop < 10 && y > 10) view.scrollTop = y; };
        requestAnimationFrame(restore);
        setTimeout(restore, 60);
        setTimeout(restore, 220);
      }, true);
    });
  }

  function normalizeRefreshButtons() {
    document.querySelectorAll('#stats-grid button.primary, #audit-grid button.primary').forEach((btn) => {
      const id = (btn.id || "").toLowerCase();
      const txt = btn.textContent || "";
      if (/[🔄↻]/u.test(txt) || /refresh|ref\b|ref-|sync|check/.test(id)) {
        btn.classList.remove("primary");
      }
    });
  }

  function installRefreshButtonFeedback() {
    if (document.body.dataset.v41RefFb) return;
    document.body.dataset.v41RefFb = "1";
    normalizeRefreshButtons();
    setTimeout(normalizeRefreshButtons, 900);
    setTimeout(normalizeRefreshButtons, 2200);
    const timersByKey = new Map();
    document.addEventListener("click", (e) => {
      const btn = e.target?.closest?.("button");
      if (!btn || btn.disabled) return;
      const txt = btn.textContent || "";
      const id = (btn.id || "").toLowerCase();
      if (/[🔄↻]/u.test(txt) || /refresh|ref\b|ref-|sync|check/.test(id)) {
        const key = btn.id || btn;
        const prev = timersByKey.get(key);
        if (prev) { clearTimeout(prev.t1); clearTimeout(prev.t2); }
        const orig = btn.dataset.v41OrigTxt || txt;
        btn.dataset.v41OrigTxt = orig;
        const getEl = () => (btn.id ? (document.getElementById(btn.id) || btn) : btn);
        const setBusy = () => {
          const el = getEl();
          if (!el) return;
          el.classList.remove("v41-btn-done");
          el.classList.add("v41-btn-busy");
          el.textContent = /[🔄↻]/u.test(orig) ? orig.replace(/[🔄↻]/gu, "⏳") : `⏳ ${orig}`;
        };
        setBusy();
        const t1 = setTimeout(() => {
          const el = getEl();
          if (!el) return;
          el.classList.remove("v41-btn-busy");
          el.classList.add("v41-btn-done");
          el.textContent = /[🔄↻]/u.test(orig) ? orig.replace(/[🔄↻]/gu, "✓") : `✓ ${orig}`;
        }, 550);
        const t2 = setTimeout(() => {
          const el = getEl();
          if (el) {
            el.classList.remove("v41-btn-busy", "v41-btn-done");
            el.textContent = orig;
            delete el.dataset.v41OrigTxt;
          }
          timersByKey.delete(key);
        }, 1250);
        timersByKey.set(key, { t1, t2 });
      }
    }, true);
  }

  async function mountPowerSettingsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v41-power-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v41-power-card";
      card.dataset.v26Cat = "automation";
      grid.appendChild(card);
    }
    let data = { rateEurKwh: 0.15, includeRack: true, extraDevices: [], rackDeviceCount: 0, totalWatts: 0 };
    try { data = await fetchJson("/api/v41/power/cost"); } catch (_) {}
    let extras = Array.isArray(data.extraDevices) ? data.extraDevices.map((x) => ({ ...x })) : [];

    const renderCard = () => {
      const rows = extras.map((x, i) => `
        <div style="display:flex;justify-content:space-between;align-items:center;padding:5px 8px;border:1px solid var(--border);border-radius:7px;font-size:12px">
          <span>⚡ <b>${esc(x.label)}</b> — ${esc(x.watts)} W</span>
          <button type="button" class="btn xs danger v41-pe-del" data-i="${i}">✕</button>
        </div>`).join("");
      card.innerHTML = `
        <div class="settings-card-head">
          <h2>🌡️ ${esc(t("v41PowerTitle", "Power Cost & Thermal"))}</h2>
          <button type="button" class="btn xs primary" id="v41-pwr-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
        <label class="chk" style="margin:4px 0 8px">
          <input type="checkbox" id="v41-pwr-inc-rack" ${data.includeRack !== false ? "checked" : ""} />
          <span>${esc(t("v47PwrIncRack", "Include Rack Designer racks"))} (${data.rackDeviceCount || 0})</span>
        </label>
        <div class="v24-row" style="margin-bottom:8px;align-items:center">
          <input id="v41-pwr-rate" type="number" step="0.01" min="0.01" max="5" value="${esc(data.rateEurKwh ?? 0.15)}" style="width:90px" />
          <span class="hint">€/kWh · <b>${esc(data.totalWatts || 0)} W</b></span>
        </div>
        <div style="font-size:11.5px;font-weight:700;color:var(--muted);margin-bottom:4px">${esc(t("v47PwrExtraTitle", "Additional Non-Rack Devices"))}</div>
        <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
          <input id="v41-pe-name" type="text" placeholder="${esc(t("v47PwrAddExtraPh", "Device name (e.g. Floor UPS / NAS)"))}" style="flex:1.4;min-width:150px" />
          <input id="v41-pe-watts" type="number" min="1" max="5000" value="35" style="width:76px" title="Watts (W)" />
          <button type="button" class="btn xs primary" id="v41-pe-add">＋</button>
        </div>
        <div style="display:flex;flex-direction:column;gap:4px;margin-bottom:6px">${rows || `<div class="hint">${esc(t("v47PwrNoExtra", "No additional non-rack devices added."))}</div>`}</div>
        <div id="v41-pwr-msg" class="hint"></div>
      `;
      const persist = async () => {
        const msg = card.querySelector("#v41-pwr-msg");
        try {
          const res = await fetchJson("/api/v41/power/cost", {
            method: "POST",
            headers: adminHeaders(),
            body: JSON.stringify({
              rateEurKwh: Number(card.querySelector("#v41-pwr-rate")?.value || 0.15),
              includeRack: Boolean(card.querySelector("#v41-pwr-inc-rack")?.checked),
              extraDevices: extras,
            }),
          });
          data = res;
          extras = Array.isArray(res.extraDevices) ? res.extraDevices.map((x) => ({ ...x })) : extras;
          renderCard();
          const m2 = card.querySelector("#v41-pwr-msg");
          if (m2) m2.textContent = t("v24SavedOk", "✓ Saved.");
          refreshPhase1Stats();
        } catch (e) { if (msg) msg.textContent = "❌ " + trMsg(e.message); }
      };
      card.querySelector("#v41-pwr-save")?.addEventListener("click", persist);
      card.querySelector("#v41-pe-add")?.addEventListener("click", () => {
        const lbl = card.querySelector("#v41-pe-name")?.value?.trim();
        const w = Number(card.querySelector("#v41-pe-watts")?.value || 0);
        if (!lbl || w <= 0) return;
        extras.push({ label: lbl, watts: w });
        persist();
      });
      card.querySelectorAll(".v41-pe-del").forEach((b) => b.addEventListener("click", () => {
        extras.splice(Number(b.dataset.i), 1);
        persist();
      }));
    };
    renderCard();
  }

  function boot() {
    injectStyles();
    installScrollJumpGuard();
    installRefreshButtonFeedback();
    mountSettingsSearch();
    mountStatsFilterBar();
    mountPowerSettingsCard();
    relocateAuditAndAutoCards();
    setTimeout(relocateAuditAndAutoCards, 800);
    refreshLanguage();
    document.getElementById("tab-stats")?.addEventListener("click", () => { relocateAuditAndAutoCards(); mountStatsFilterBar(); refreshPhase1Stats(); });
    document.getElementById("tab-audit")?.addEventListener("click", relocateAuditAndAutoCards);
    document.getElementById("tab-settings")?.addEventListener("click", () => { mountSettingsSearch(); mountPowerSettingsCard(); setTimeout(relocateAuditAndAutoCards, 180); });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();;

/* === lannoc-v42.js === */
/* LAN NOC v4.2 — Phase 2 Visibility, Security & Operations UI:
 * 1. SSL/TLS Certificate Watchtower (Stats)
 * 2. Rogue DHCP & ARP Spoof Guard (Stats)
 * 3. WAN Speedtest Tracker w/ SVG Sparkline (Stats)
 * 4. Docker Compose & Port-Map Visualizer (Stats)
 * 5. Incident Timeline & Device Runbooks (Stats)
 * 6. Topology Time-Travel Slider, Visual Path Tracer, Wi-Fi Heatmap,
 *    Discovered Devices Inbox & NOC Wallboard Mode (Map Tools + Ctrl+K)
 */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const trMsg = (s) => (window.LanMapI18n?.translateMsg?.(String(s || "")) || String(s || ""));
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function adminHeaders() {
    const h = { "Content-Type": "application/json" };
    try {
      const tok = (sessionStorage.getItem("lanmap_auth_token_v1") || localStorage.getItem("lanmap_admin_token_v1")) || sessionStorage.getItem("lanmap_admin_token");
      if (tok) h["X-LanMap-Token"] = tok;
    } catch (_) {}
    return h;
  }

  async function fetchJson(url, opts) {
    const r = await fetch(url, opts);
    const txt = await r.text();
    let j = null;
    try { j = txt ? JSON.parse(txt) : {}; } catch (_) {}
    if (!r.ok) throw new Error((j && (j.error || j.message)) || `HTTP ${r.status}`);
    return j || {};
  }

  function openModal(id, title, bodyHtml) {
    let m = document.getElementById(id);
    if (!m) {
      m = document.createElement("div");
      m.id = id;
      m.className = "modal-backdrop";
      document.body.appendChild(m);
      m.addEventListener("click", (e) => { if (e.target === m) m.classList.remove("open"); });
    }
    m.innerHTML = `
      <div class="modal-card" style="max-width:660px;width:94%;max-height:86vh;display:flex;flex-direction:column">
        <div class="modal-head">
          <h3>${title}</h3>
          <button type="button" class="btn xs" id="${id}-close">✕</button>
        </div>
        <div style="padding:14px;overflow:auto;display:flex;flex-direction:column;gap:10px">${bodyHtml}</div>
      </div>
    `;
    m.querySelector(`#${id}-close`)?.addEventListener("click", () => m.classList.remove("open"));
    m.classList.add("open");
    return m;
  }

  function ensureCard(grid, id, titleHtml) {
    let card = document.getElementById(id);
    if (!card) {
      card = document.createElement("div");
      card.id = id;
      card.className = "stats-chart-card";
      card.innerHTML = `<div class="settings-card-head" style="margin-bottom:6px"><h3>${titleHtml}</h3></div><div class="hint">${esc(t("v24Loading", "Loading…"))}</div>`;
      grid.appendChild(card);
    }
    return card;
  }

  function renderCardError(card, titleHtml, err, retryFn) {
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>${titleHtml}</h3>
        <button type="button" class="btn xs v42-retry">↻</button>
      </div>
      <div class="hint" style="color:#f59e0b">⚠️ ${esc(trMsg(err?.message || err || "Error"))}</div>
    `;
    card.querySelector(".v42-retry")?.addEventListener("click", retryFn);
  }

  // ── 1. SSL/TLS Watchtower retired (unified into Audit -> Domains & SSL card) ─
  async function renderSslCard() {
    document.getElementById("v42-ssl-card")?.remove();
  }

  // ── 2. Rogue DHCP & ARP Spoof Guard Card (Audit) ──────────────────────────
  async function renderArpGuardCard() {
    const grid = document.getElementById("audit-grid") || document.getElementById("stats-grid");
    if (!grid) return;
    const titleHtml = `🛡️ ${esc(t("v42ArpTitle", "Rogue DHCP & ARP Spoof Guard"))}`;
    const card = ensureCard(grid, "v42-arp-card", titleHtml);
    try {
      const d = await fetchJson("/api/v42/arp-guard");
      const alerts = d.alerts || [];
      const col = alerts.length ? "#ef4444" : "#22c55e";
      card.innerHTML = `
        <div class="settings-card-head" style="margin-bottom:6px">
          <div style="display:flex;align-items:center;gap:8px">
            <h3>🛡️ ${esc(t("v42ArpTitle", "Rogue DHCP & ARP Spoof Guard"))}</h3>
            <span class="badge" style="color:${col};border-color:${col}">${alerts.length ? `${alerts.length} ${esc(t("v42AlertsWord", "Alerts"))}` : esc(t("v42CleanWord", "Clean"))}</span>
          </div>
          <button type="button" class="btn xs" id="v42-arp-ok">✓ ${esc(t("v42ArpApprove", "Approve Baseline"))}</button>
        </div>
        <div class="hint" style="font-size:11px;margin-bottom:6px">${esc(t("v42ArpBaseLbl", "Baseline"))}: ${d.baselineCount} · ${esc(t("v42ArpLiveLbl", "Live ARP"))}: ${d.liveArpCount}</div>
        ${alerts.length ? alerts.slice(0, 6).map((a) => `<div style="font-size:11.5px;padding:3px 0;border-bottom:1px solid var(--border);color:#f59e0b">⚠️ ${esc(a.detail)}</div>`).join("") : `<div class="hint">✅ ${esc(t("v42ArpClean", "No MAC flips or suspicious ARP spoofing detected."))}</div>`}
      `;
      card.querySelector("#v42-arp-ok")?.addEventListener("click", async () => {
        await fetchJson("/api/v42/arp-guard/approve", { method: "POST", headers: adminHeaders(), body: "{}" });
        renderArpGuardCard();
      });
      mountDependencyChips(true);
    } catch (e) { renderCardError(card, titleHtml, e, renderArpGuardCard); }
  }

  // ── 3. WAN Speedtest Tracker Card (Stats) ─────────────────────────────────
  async function renderSpeedCard() {
    const grid = document.getElementById("stats-grid");
    if (!grid) return;
    const titleHtml = `📈 ${esc(t("v42SpeedTitle", "WAN Speedtest Tracker"))}`;
    const card = ensureCard(grid, "v42-speed-card", titleHtml);
    try {
      const d = await fetchJson("/api/v42/speedtest");
      const hist = d.history || [];
      const last = hist[hist.length - 1];
      const maxM = Math.max(10, ...hist.map((x) => Number(x.downMbps || 0)));
      const pts = hist.map((x, i) => {
        const px = hist.length > 1 ? Math.round((i / (hist.length - 1)) * 280) : 140;
        const py = Math.round(52 - (Number(x.downMbps || 0) / maxM) * 44);
        return `${px},${py}`;
      }).join(" ");
      card.innerHTML = `
        <div class="settings-card-head" style="margin-bottom:6px">
          <h3>📈 ${esc(t("v42SpeedTitle", "WAN Speedtest Tracker"))}</h3>
          <button type="button" class="btn xs primary" id="v42-sp-run">▶ ${esc(t("v42SpeedRun", "Run Test"))}</button>
        </div>
        <div style="display:flex;gap:12px;align-items:center;margin-bottom:6px;font-size:12px">
          <span>⬇ <b>${last ? `${last.downMbps} Mbps` : "—"}</b></span>
          <span>⏱ <b>${last ? `${last.pingMs} ms` : "—"}</b></span>
          <span class="hint">${last ? esc(last.ts) : ""}</span>
        </div>
        ${hist.length ? `<svg viewBox="0 0 280 56" style="width:100%;height:56px"><polyline fill="none" stroke="#38bdf8" stroke-width="2" points="${pts}"/></svg>` : `<div class="hint">${esc(t("v42SpeedEmpty", "Run a WAN benchmark to start plotting historical throughput."))}</div>`}
        <div id="v42-sp-msg" class="hint" style="margin-top:4px;font-size:11px">${last?.error ? `⚠️ ${esc(last.error)}` : ""}</div>
      `;
      card.querySelector("#v42-sp-run")?.addEventListener("click", async (e) => {
        e.preventDefault();
        e.stopPropagation();
        const sv = document.getElementById("stats-view");
        const savedScroll = sv ? sv.scrollTop : 0;
        const btn = e.currentTarget;
        const msg = card.querySelector("#v42-sp-msg");
        btn.disabled = true;
        btn.textContent = "⏳…";
        if (msg) msg.textContent = t("v24Loading", "Loading…");
        try {
          await fetchJson("/api/v42/speedtest/run", { method: "POST", headers: adminHeaders(), body: "{}" });
          await renderSpeedCard();
          if (sv) sv.scrollTop = savedScroll;
        } catch (err) {
          btn.disabled = false;
          btn.textContent = `▶ ${t("v42SpeedRun", "Run Test")}`;
          if (msg) msg.textContent = "❌ " + trMsg(err?.message || err);
          if (sv) sv.scrollTop = savedScroll;
        }
      });
    } catch (e) { renderCardError(card, titleHtml, e, renderSpeedCard); }
  }

  // ── 4. Docker Compose & Port-Map Visualizer Card (Stats) ──────────────────
  async function renderDockerMapCard() {
    const grid = document.getElementById("stats-grid");
    if (!grid) return;
    const titleHtml = `🐳 ${esc(t("v42DockerTitle", "Docker Compose & Port-Map"))}`;
    const card = ensureCard(grid, "v42-docker-card", titleHtml);
    try {
      const d = await fetchJson("/api/v42/docker-map");
      const cols = d.collisions || [];
      const cs = d.containers || [];
      card.innerHTML = `
        <div class="settings-card-head" style="margin-bottom:6px">
          <h3>🐳 ${esc(t("v42DockerTitle", "Docker Compose & Port-Map"))}</h3>
          <span class="badge ${cols.length ? "warn" : "ok"}">${cs.length} containers${cols.length ? ` · ${cols.length} collisions` : ""}</span>
        </div>
        ${cols.map((c) => `<div style="font-size:11.5px;color:#f59e0b;margin-bottom:4px">⚠️ Port ${esc(c.port)} shared by ${esc(c.containers.join(", "))}</div>`).join("")}
        ${cs.slice(0, 8).map((c) => `<div style="display:flex;justify-content:space-between;font-size:11.5px;padding:3px 0;border-bottom:1px solid var(--border)">
          <span><b>${esc(c.name)}</b> <span class="hint">(${esc(c.network)})</span></span>
          <code>${esc((c.ports || []).slice(0, 4).join(", ") || c.ip || "internal")}</code>
        </div>`).join("") || `<div class="hint">${esc(t("v42DockerEmpty", "No Docker containers synced into topology yet."))}</div>`}
      `;
    } catch (e) { renderCardError(card, titleHtml, e, renderDockerMapCard); }
  }

  // ── 5. Incident Timeline & Device Runbooks Card (Audit) ───────────────────
  async function renderRunbooksCard() {
    const grid = document.getElementById("audit-grid") || document.getElementById("stats-grid");
    if (!grid) return;
    const titleHtml = `🧾 ${esc(t("v42RunbooksTitle", "Incident Timeline & Runbooks"))}`;
    const card = ensureCard(grid, "v42-runbooks-card", titleHtml);
    try {
      const d = await fetchJson("/api/v42/runbooks");
      const incs = d.incidents || [];
      const rbs = d.runbooks || {};
      const nodes = window.TOPOLOGY_DATA?.nodes || window.__lanmapTopology?.nodes || [];
      card.innerHTML = `
        <div class="settings-card-head" style="margin-bottom:6px">
          <h3>🧾 ${esc(t("v42RunbooksTitle", "Incident Timeline & Runbooks"))}</h3>
          <button type="button" class="btn xs" id="v42-rb-open">📖 ${esc(t("v42RunbooksEdit", "Runbooks"))}</button>
        </div>
        <div class="v24-row" style="margin-bottom:6px">
          <input id="v42-inc-t" type="text" placeholder="${esc(t("v42IncPh", "Log incident (e.g. WAN flap on ONT)"))}" style="flex:1;font-size:11.5px" />
          <button type="button" class="btn xs primary" id="v42-inc-add">＋</button>
        </div>
        ${incs.slice(0, 6).map((i) => `<div style="display:flex;justify-content:space-between;align-items:center;font-size:11.5px;padding:3px 0;border-bottom:1px solid var(--border)">
          <span style="${i.resolved ? "text-decoration:line-through;opacity:.65" : ""}"><b>${esc(i.title)}</b> <span class="hint">${esc(i.ts)}</span></span>
          <button type="button" class="btn xs v42-inc-res" data-id="${esc(i.id)}">${i.resolved ? "↺" : "✓"}</button>
        </div>`).join("") || `<div class="hint">${esc(t("v42IncEmpty", "No incidents logged yet."))}</div>`}
      `;
      card.querySelector("#v42-inc-add")?.addEventListener("click", async () => {
        const title = card.querySelector("#v42-inc-t")?.value?.trim();
        if (!title) return;
        await fetchJson("/api/v42/incidents/add", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ title }) });
        renderRunbooksCard();
      });
      card.querySelectorAll(".v42-inc-res").forEach((b) => b.addEventListener("click", async () => {
        await fetchJson("/api/v42/incidents/resolve", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id }) });
        renderRunbooksCard();
      }));
      card.querySelector("#v42-rb-open")?.addEventListener("click", () => {
        const opts = nodes.map((n) => `<option value="${esc(n.id)}">${esc(n.label || n.id)}</option>`).join("");
        const m = openModal("v42-rb-modal", `📖 ${esc(t("v42RunbooksTitle", "Device Recovery Runbooks"))}`, `
          <div class="v24-row">
            <select id="v42-rb-sel" style="flex:1">${opts}</select>
            <button type="button" class="btn xs primary" id="v42-rb-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
          </div>
          <textarea id="v42-rb-md" rows="10" placeholder="# Recovery Steps&#10;1. Check power & fiber LED&#10;2. Run Fiber ONT Auto-Recovery Flow" style="width:100%;font-family:ui-monospace,monospace;font-size:12px;padding:8px"></textarea>
          <div id="v42-rb-msg" class="hint"></div>
        `);
        const sel = m.querySelector("#v42-rb-sel");
        const ta = m.querySelector("#v42-rb-md");
        const loadCur = () => { if (sel && ta) ta.value = rbs[sel.value] || ""; };
        sel?.addEventListener("change", loadCur);
        loadCur();
        m.querySelector("#v42-rb-save")?.addEventListener("click", async () => {
          const nid = sel?.value;
          if (!nid) return;
          const res = await fetchJson("/api/v42/runbooks/save", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ nodeId: nid, markdown: ta.value }) });
          rbs[nid] = ta.value;
          m.querySelector("#v42-rb-msg").textContent = res.ok ? "✓ Saved runbook." : "Error";
        });
      });
    } catch (e) { renderCardError(card, titleHtml, e, renderRunbooksCard); }
  }

  // ── 6. Map Tools: Time-Travel, Path Tracer, Wi-Fi Heatmap, Inbox, Wallboard ─
  async function openTimeTravelModal() {
    const d = await fetchJson("/api/v42/timetravel");
    const snaps = d.snapshots || [];
    const m = openModal("v42-tt-modal", `🕰️ ${esc(t("v42TimeTravel", "Topology Time-Travel & Visual Diff"))}`, snaps.length ? `
      <input id="v42-tt-rng" type="range" min="0" max="${snaps.length - 1}" value="0" style="width:100%" />
      <div id="v42-tt-lbl" style="font-size:12px;font-weight:700"></div>
      <div id="v42-tt-out" class="hint">Slide to compare any Git snapshot against live topology.</div>
    ` : `<div class="hint">${esc(t("v42TimeTravelEmpty", "Initialize Git Topology Backup in Settings → Alerts & Backups to enable Time-Travel snapshots."))}</div>`);
    const rng = m.querySelector("#v42-tt-rng");
    const lbl = m.querySelector("#v42-tt-lbl");
    const out = m.querySelector("#v42-tt-out");
    const loadSnap = async () => {
      if (!rng) return;
      const s = snaps[Number(rng.value)];
      if (!s) return;
      lbl.textContent = `${s.sha} · ${s.date} — ${s.msg}`;
      out.textContent = "Comparing…";
      try {
        const diff = await fetchJson(`/api/v42/timetravel?sha=${encodeURIComponent(s.fullSha)}`);
        out.innerHTML = `
          <div style="color:#22c55e"><b>＋ Added (${(diff.added || []).length}):</b> ${(diff.added || []).map((x) => esc(x.label)).join(", ") || "—"}</div>
          <div style="color:#ef4444;margin-top:4px"><b>－ Removed (${(diff.removed || []).length}):</b> ${(diff.removed || []).map((x) => esc(x.label)).join(", ") || "—"}</div>
          <div style="color:#f59e0b;margin-top:4px"><b>✎ Changed (${(diff.changed || []).length}):</b> ${(diff.changed || []).map((x) => `${esc(x.label)} (${esc(x.oldIp)}→${esc(x.newIp)})`).join(", ") || "—"}</div>
        `;
      } catch (e) { out.textContent = "❌ " + trMsg(e.message); }
    };
    rng?.addEventListener("input", loadSnap);
    if (snaps.length) loadSnap();
  }

  function openPathTracerModal() {
    const nodes = window.LanMapApp?.getData?.()?.nodes || window.TOPOLOGY_DATA?.nodes || window.__lanmapTopology?.nodes || [];
    const opts = nodes.map((n) => `<option value="${esc(n.id)}">${esc(n.label || n.id)}${n.ip ? ` (${esc(n.ip)})` : ""}</option>`).join("");
    const m = openModal("v42-pt-modal", `📡 ${esc(t("v42PathTracer", "Visual Path & Hop Tracer"))}`, `
      <div class="v24-row">
        <select id="v42-pt-a" style="flex:1">${opts}</select>
        <span>→</span>
        <select id="v42-pt-b" style="flex:1">${opts}</select>
        <button type="button" class="btn xs primary" id="v42-pt-go">📡 ${esc(t("v47TraceBtn", "Trace"))}</button>
      </div>
      <div class="v24-row">
        <input id="v42-pt-ext" type="text" placeholder="${esc(t("v47ExtTracePh", "Or external traceroute (e.g. 1.1.1.1)"))}" style="flex:1" />
        <button type="button" class="btn xs" id="v42-pt-ext-go">🌐 ${esc(t("v47ExtTraceBtn", "External Trace"))}</button>
      </div>
      <div id="v42-pt-out" class="hint">${esc(t("v47PtHint", "Pick two topology nodes or enter an external IP/domain."))}</div>
    `);
    const out = m.querySelector("#v42-pt-out");
    m.querySelector("#v42-pt-go")?.addEventListener("click", async () => {
      out.textContent = t("v47TracingMsg", "Tracing…");
      const res = await fetchJson("/api/v42/path-trace", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ fromId: m.querySelector("#v42-pt-a").value, toId: m.querySelector("#v42-pt-b").value }) });
      out.innerHTML = res.reachable
        ? `<div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center">${(res.hops || []).map((h, i) => `${i ? "<span>→</span>" : ""}<span class="badge ok">${esc(h.label)}</span>`).join("")}</div>`
        : `<div style="color:#f59e0b">${esc(t("v47PtNoPath", "No connected L2/L3 edge path found between those nodes."))}</div>`;
    });
    m.querySelector("#v42-pt-ext-go")?.addEventListener("click", async () => {
      out.textContent = t("v47RunningTraceMsg", "Running traceroute…");
      const res = await fetchJson("/api/v42/path-trace", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ externalHost: m.querySelector("#v42-pt-ext").value.trim() }) });
      out.innerHTML = (res.hops || []).map((h) => `<div style="font-size:12px">Hop ${h.hop}: <code>${esc(h.ip)}</code> (${esc(h.ms)} ms)</div>`).join("") || `<div class="hint">${esc(res.error || t("v47PtNoHops", "No hops returned."))}</div>`;
    });
  }

  async function openDiscoveryInboxModal() {
    const d = await fetchJson("/api/v42/inbox");
    const items = d.items || [];
    const svgI = (n, sz = 14) => (window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon(n, sz, true) : "");
    const m = openModal("v42-inbox-modal", `${svgI("inbox", 15)} ${esc(t("v42InboxTitle", "Discovered Devices Inbox"))} (${items.length})`, items.length ? items.map((it) => `
      <div style="display:flex;justify-content:space-between;align-items:center;padding:6px 8px;border:1px solid var(--border);border-radius:8px;font-size:12px">
        <span><b>${esc(it.ip)}</b> · <code>${esc(it.mac)}</code></span>
        <button type="button" class="btn xs v42-inb-ign" data-k="${esc(it.mac)}">✕ ${esc(t("v47IgnoreBtn", "Ignore"))}</button>
      </div>
    `).join("") : `<div class="hint" style="display:flex;align-items:center;gap:6px">${svgI("check", 14)}<span>${esc(t("v42InboxEmpty", "No unplaced LAN devices waiting in the inbox!"))}</span></div>`);
    m.querySelectorAll(".v42-inb-ign").forEach((b) => b.addEventListener("click", async () => {
      await fetchJson("/api/v42/inbox/ignore", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ key: b.dataset.k }) });
      openDiscoveryInboxModal();
    }));
  }

  // Wi-Fi Coverage Heatmap Overlay (SVG rings over AP / router nodes)
  let _wifiHeatOn = false;
  function toggleWifiHeatmap() {
    _wifiHeatOn = !_wifiHeatOn;
    if (_wifiHeatOn && document.getElementById("map-view")?.classList.contains("hidden")) {
      document.getElementById("tab-map")?.click();
    }
    const vizSel = document.getElementById("viz-overlay");
    if (vizSel) {
      vizSel.value = _wifiHeatOn ? "wifi" : "none";
      vizSel.dispatchEvent(new Event("change", { bubbles: true }));
    }
    const svg = document.getElementById("svg") || document.querySelector("#map-wrap svg, svg#canvas, svg#network-svg");
    const old = document.getElementById("v42-wifi-heat-layer");
    if (old) old.remove();
    const btn = document.getElementById("v42-btn-wifi");
    if (btn) btn.classList.toggle("active", _wifiHeatOn);
    if (!_wifiHeatOn || !svg) return;
    const vp = document.getElementById("viewport") || svg.querySelector("g#viewport, g.viewport, g") || svg;
    const g = document.createElementNS("http://www.w3.org/2000/svg", "g");
    g.id = "v42-wifi-heat-layer";
    g.setAttribute("pointer-events", "none");
    const nodes = window.LanMapApp?.getData?.()?.nodes || window.TOPOLOGY_DATA?.nodes || window.__lanmapTopology?.nodes || [];
    nodes.filter((n) => ["ap", "wifi", "router", "mesh"].includes(String(n.category || "").toLowerCase()) || /ap|wifi|unifi|eap|deco|orbi|aimesh/i.test(String(n.label || ""))).forEach((n) => {
      const cx = Number(n.x || 0) + 75, cy = Number(n.y || 0) + 32;
      [[260, "rgba(56,189,248,0.08)", "#38bdf8"], [165, "rgba(34,197,94,0.12)", "#22c55e"], [85, "rgba(34,197,94,0.18)", "#4ade80"]].forEach(([r, fill, stroke]) => {
        const c = document.createElementNS("http://www.w3.org/2000/svg", "circle");
        c.setAttribute("cx", cx); c.setAttribute("cy", cy); c.setAttribute("r", r);
        c.setAttribute("fill", fill); c.setAttribute("stroke", stroke); c.setAttribute("stroke-opacity", "0.35"); c.setAttribute("stroke-dasharray", "5 4");
        g.appendChild(c);
      });
    });
    vp.insertBefore(g, vp.firstChild);
  }

  // NOC Wallboard / TV Kiosk Auto-Rotate Mode (Full Polish)
  const WB_CFG_KEY = "lanmap_wallboard_cfg_v1";
  const WB_ALL_VIEWS = [
    { id: "tab-map", labelKey: "v54WbMap", fb: "Map" },
    { id: "tab-stats", labelKey: "v54WbStats", fb: "Stats" },
    { id: "tab-audit", labelKey: "v54WbAudit", fb: "Audit" },
    { id: "tab-rack", labelKey: "v54WbRack", fb: "Rack" },
    { id: "auto-mon", labelKey: "v55WbAutoTitle", fb: "Automation Monitor" },
    { id: "iso3d", labelKey: "v54WbIso3d", fb: "Isometric 3D" },
  ];
  let _wbTimer = null;
  let _wbClockTimer = null;
  let _wbBurnTimer = null;
  let _wbEscHandler = null;
  let _wbScrollRaf = 0;
  let _wbScrollDelay = 0;

  function stopWbAutoScroll() {
    if (_wbScrollDelay) { clearTimeout(_wbScrollDelay); _wbScrollDelay = 0; }
    if (_wbScrollRaf) { cancelAnimationFrame(_wbScrollRaf); _wbScrollRaf = 0; }
  }

  function startWbAutoScroll(viewId, intervalSec, isPausedFn) {
    stopWbAutoScroll();
    const map = {
      "tab-rack": "rack-view",
      "tab-stats": "stats-view",
      "tab-audit": "audit-view",
      "tab-flows": "flows-view",
    };
    const cid = map[viewId];
    if (!cid) return;
    const el = document.getElementById(cid);
    if (!el) return;
    el.scrollTop = 0;
    let userInterrupted = false;
    const onUserScroll = () => { userInterrupted = true; };
    el.addEventListener("wheel", onUserScroll, { passive: true, once: true });
    el.addEventListener("touchstart", onUserScroll, { passive: true, once: true });

    _wbScrollDelay = setTimeout(() => {
      const maxScroll = Math.max(0, el.scrollHeight - el.clientHeight);
      if (maxScroll < 30 || userInterrupted) return;
      const holdTopMs = 2200;
      const holdBotMs = 2200;
      const scrollMs = Math.max(3500, (intervalSec * 1000) - holdTopMs - holdBotMs);
      let elapsed = 0;
      let lastTs = performance.now();
      const tick = (now) => {
        if (userInterrupted || !document.body.classList.contains("ln-wallboard-active")) {
          _wbScrollRaf = 0;
          return;
        }
        const dt = Math.min(100, now - lastTs);
        lastTs = now;
        if (!isPausedFn()) {
          elapsed += dt;
          if (elapsed > holdTopMs) {
            const p = Math.min(1, (elapsed - holdTopMs) / scrollMs);
            // Smooth ease-in-out
            const eased = p < 0.5 ? 2 * p * p : 1 - Math.pow(-2 * p + 2, 2) / 2;
            el.scrollTop = Math.round(eased * maxScroll);
          }
        }
        if (elapsed < holdTopMs + scrollMs + 200) {
          _wbScrollRaf = requestAnimationFrame(tick);
        } else {
          _wbScrollRaf = 0;
        }
      };
      _wbScrollRaf = requestAnimationFrame(tick);
    }, 900);
  }

  function loadWbCfg() {
    const def = { views: ["tab-map", "iso3d", "tab-stats", "tab-audit", "tab-rack"], intervalSec: 20, burnIn: true, site: "all", cycleSites: false };
    try {
      const saved = JSON.parse(localStorage.getItem(WB_CFG_KEY) || "null");
      if (saved && Array.isArray(saved.views) && saved.views.length) {
        const validIds = new Set(WB_ALL_VIEWS.map((v) => v.id));
        const filtered = saved.views.filter((v) => validIds.has(v));
        return { ...def, ...saved, views: filtered.length ? filtered : def.views, intervalSec: Math.max(5, Math.min(300, Number(saved.intervalSec) || 20)) };
      }
    } catch (_) {}
    return def;
  }

  function saveWbCfg(cfg) {
    try { localStorage.setItem(WB_CFG_KEY, JSON.stringify(cfg)); } catch (_) {}
  }

  function getWbSites() {
    const nodes = window.LanMapApp?.getData?.()?.nodes || [];
    return Array.from(new Set(nodes.map((n) => String(n.site || "").trim()).filter(Boolean))).sort();
  }

  function applyWbSite(siteVal) {
    const s = siteVal || "all";
    const fs = document.getElementById("filter-site");
    if (fs && fs.value !== s && [...fs.options].some((o) => o.value === s)) {
      fs.value = s;
      fs.dispatchEvent(new Event("change"));
    }
    const wbs = document.getElementById("wb-site-select");
    if (wbs && wbs.value !== s && [...wbs.options].some((o) => o.value === s)) wbs.value = s;
  }

  function markUnconfiguredWallboardCards() {
    const isWb = document.body.classList.contains("wallboard-mode") || document.body.classList.contains("ln-wallboard-active");
    ["audit-grid", "stats-grid"].forEach((gid) => {
      const grid = document.getElementById(gid);
      if (!grid) return;
      grid.querySelectorAll(":scope > .stats-chart-card").forEach((card) => {
        if (!isWb) { card.classList.remove("wb-unconfigured-card"); return; }
        const badges = Array.from(card.querySelectorAll(".badge")).map((b) => (b.textContent || "").toLowerCase());
        const notCfgBadge = badges.some((txt) => /not configured|ei määritetty|disabled|pois käytöstä|0\/0|0 rules|0 entries/.test(txt));
        const hasData = card.querySelectorAll("tbody tr, .event-row, .v24-power-stat, .stat-big, svg, canvas, .aimesh-jump").length > 0;
        const hasInputs = card.querySelectorAll("input, select, textarea").length > 0;
        const emptyHint = !hasData && /(no .* recorded|not configured|configure .* in settings|click .* to|arm decoy|no .* yet|ei .* vielä|waiting for)/i.test(card.textContent || "");
        const hide = notCfgBadge || emptyHint || (hasInputs && !hasData);
        card.classList.toggle("wb-unconfigured-card", hide);
      });
    });
  }

  function activateWbView(viewId, siteVal) {
    if (siteVal) applyWbSite(siteVal);
    if (viewId !== "auto-mon") window.LanMapV55?.closeAutoMonitorSlide?.();
    if (viewId === "auto-mon") {
      window.LanMapV50?.closeIsometricSlide?.();
      window.LanMapV55?.openAutoMonitorSlide?.();
      return;
    }
    if (viewId === "iso3d") {
      window.LanMapV50?.openIsometricSlide?.({ site: siteVal || "all" });
      return;
    }
    window.LanMapV50?.closeIsometricSlide?.();
    document.getElementById(viewId)?.click();
    if (viewId === "tab-audit" || viewId === "tab-stats") setTimeout(markUnconfiguredWallboardCards, 350);
  }

  function toggleWallboardMode(forceStart = false) {
    const isActive = Boolean(_wbTimer || document.getElementById("v42-wb-hud"));
    if (isActive && !forceStart) {
      if (_wbTimer) clearInterval(_wbTimer);
      if (_wbClockTimer) clearInterval(_wbClockTimer);
      if (_wbBurnTimer) clearInterval(_wbBurnTimer);
      _wbTimer = _wbClockTimer = _wbBurnTimer = null;
      stopWbAutoScroll();
      if (_wbEscHandler) { document.removeEventListener("keydown", _wbEscHandler); _wbEscHandler = null; }
      window.LanMapV50?.closeIsometricSlide?.();
      window.LanMapV55?.closeAutoMonitorSlide?.();
      document.getElementById("v42-wb-hud")?.remove();
      document.getElementById("v42-wb-prefs")?.remove();
      document.body.classList.remove("ln-wallboard-active");
      try { if (document.fullscreenElement) document.exitFullscreen(); } catch (_) {}
      return;
    }
    if (isActive) return;

    if (!document.getElementById("v42-wb-kiosk-css")) {
      const st = document.createElement("style");
      st.id = "v42-wb-kiosk-css";
      st.textContent = "body.ln-wallboard-active #wallboard-bar{display:none!important}";
      document.head.appendChild(st);
    }

    const cfg = loadWbCfg();
    const qs = new URLSearchParams(window.location.search);
    if (qs.get("interval")) cfg.intervalSec = Math.max(5, Math.min(300, Number(qs.get("interval")) || cfg.intervalSec));
    if (qs.get("site")) cfg.site = qs.get("site");
    if (qs.get("views")) {
      const qv = qs.get("views").split(",").map((s) => s.trim()).filter((v) => WB_ALL_VIEWS.some((x) => x.id === v));
      if (qv.length) cfg.views = qv;
    }

    try { document.documentElement.requestFullscreen?.(); } catch (_) {}
    document.body.classList.add("ln-wallboard-active");

    let idx = 0;
    let siteIdx = 0;
    let paused = false;
    let countdown = cfg.intervalSec;
    const allSites = getWbSites();

    const hud = document.createElement("div");
    hud.id = "v42-wb-hud";
    hud.style.cssText = [
      "position:fixed;bottom:14px;left:50%;transform:translateX(-50%);z-index:9995;",
      "background:var(--panel,#0f172a);border:1px solid var(--accent,#38bdf8);color:var(--text,#e2e8f0);",
      "padding:7px 14px;border-radius:999px;font-size:12px;display:flex;gap:10px;align-items:center;",
      "flex-wrap:wrap;max-width:94vw;box-shadow:0 12px 32px rgba(0,0,0,.45);transition:transform .6s ease",
    ].join("");
    const siteSelectHtml = allSites.length > 0
      ? `<select id="v42-wb-site" class="btn xs" style="max-width:130px;padding:3px 8px;background:var(--surface,#1e293b);color:var(--text,#e2e8f0);border:1px solid var(--border,#334155);border-radius:6px"><option value="all">${esc(t("v54WbSiteAll", "All Sites"))}</option>${allSites.map((s) => `<option value="${esc(s)}" ${cfg.site === s ? "selected" : ""}>${esc(s)}</option>`).join("")}</select>`
      : "";
    hud.innerHTML = `
      <span style="font-weight:700;color:var(--accent,#38bdf8);display:inline-flex;align-items:center">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("monitor", 15) : ""}${esc(t("v54WbTitle", "NOC Wallboard"))}</span>
      ${siteSelectHtml}
      <span id="v42-wb-view" class="badge" style="font-weight:600"></span>
      <span id="v42-wb-health" style="font-size:11.5px;color:var(--muted)"></span>
      <span id="v42-wb-clock" style="font-family:ui-monospace,Consolas,monospace;font-weight:700;font-size:12px"></span>
      <span style="display:inline-flex;gap:4px;align-items:center">
        <button type="button" class="btn xs" id="v42-wb-prev" title="${esc(t("v54WbPrev", "Previous View"))}">◀</button>
        <button type="button" class="btn xs" id="v42-wb-pause" title="${esc(t("v54WbPause", "Pause / Resume"))}">⏸</button>
        <button type="button" class="btn xs" id="v42-wb-next" title="${esc(t("v54WbNext", "Next View"))}">▶</button>
        <button type="button" class="btn xs" id="v42-wb-cfg" title="${esc(t("v54WbSettings", "Wallboard Presets"))}">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("settings", 14, true) : "⚙"}</button>
        <button type="button" class="btn xs" id="v42-wb-link" title="${esc(t("v54WbCopyLink", "Copy Kiosk URL"))}">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("link", 14, true) : "🔗"}</button>
        <button type="button" class="btn xs danger" id="v42-wb-stop">✕ ${esc(t("v54WbExit", "Exit"))}</button>
      </span>
    `;
    document.body.appendChild(hud);

    const updateHudStatus = () => {
      const curId = cfg.views[idx % cfg.views.length] || "tab-map";
      const meta = WB_ALL_VIEWS.find((v) => v.id === curId);
      const vEl = hud.querySelector("#v42-wb-view");
      if (vEl) vEl.textContent = `${meta ? t(meta.labelKey, meta.fb) : curId} · ${paused ? "⏸" : `${countdown}s`}`;
      const cEl = hud.querySelector("#v42-wb-clock");
      if (cEl) cEl.textContent = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
      const hEl = hud.querySelector("#v42-wb-health");
      if (hEl) {
        const allNodes = window.LanMapApp?.getData?.()?.nodes || [];
        const nodes = cfg.site && cfg.site !== "all" ? allNodes.filter((n) => String(n.site || "").trim() === cfg.site) : allNodes;
        const up = nodes.filter((n) => n.online === true).length;
        const critDown = nodes.filter((n) => n.critical && n.online === false).length;
        hEl.innerHTML = critDown > 0
          ? `<span style="color:#ef4444;font-weight:700">⚠ ${critDown} ${esc(t("v54WbCritDown", "critical offline"))}</span> · ${up}/${nodes.length}`
          : `<span style="color:#22c55e">●</span> ${up}/${nodes.length} ${esc(t("onlineWord", "online"))}`;
      }
    };

    const stepView = (delta) => {
      const nextIdx = (idx + delta + cfg.views.length) % cfg.views.length;
      if (cfg.cycleSites && allSites.length > 1 && delta > 0 && nextIdx === 0) {
        siteIdx = (siteIdx + 1) % allSites.length;
        cfg.site = allSites[siteIdx];
        const sel = hud.querySelector("#v42-wb-site");
        if (sel) sel.value = cfg.site;
      }
      idx = nextIdx;
      countdown = cfg.intervalSec;
      activateWbView(cfg.views[idx], cfg.site);
      startWbAutoScroll(cfg.views[idx], cfg.intervalSec, () => paused);
      updateHudStatus();
    };

    hud.querySelector("#v42-wb-site")?.addEventListener("change", (ev) => {
      cfg.site = ev.target.value || "all";
      saveWbCfg(cfg);
      activateWbView(cfg.views[idx % cfg.views.length], cfg.site);
      updateHudStatus();
    });
    hud.querySelector("#v42-wb-prev")?.addEventListener("click", () => stepView(-1));
    hud.querySelector("#v42-wb-next")?.addEventListener("click", () => stepView(1));
    hud.querySelector("#v42-wb-pause")?.addEventListener("click", (ev) => {
      paused = !paused;
      ev.currentTarget.textContent = paused ? "▶" : "⏸";
      updateHudStatus();
    });
    hud.querySelector("#v42-wb-stop")?.addEventListener("click", () => toggleWallboardMode(false));
    hud.querySelector("#v42-wb-link")?.addEventListener("click", (ev) => {
      const siteQ = cfg.site && cfg.site !== "all" ? `&site=${encodeURIComponent(cfg.site)}` : "";
      const u = `${window.location.origin}${window.location.pathname}?wallboard=1&interval=${cfg.intervalSec}&views=${encodeURIComponent(cfg.views.join(","))}${siteQ}`;
      navigator.clipboard?.writeText(u).catch(() => {});
      const b = ev.currentTarget;
      const o = b.textContent;
      b.textContent = "✓";
      setTimeout(() => { b.textContent = o; }, 1400);
    });
    hud.querySelector("#v42-wb-cfg")?.addEventListener("click", () => {
      const existing = document.getElementById("v42-wb-prefs");
      if (existing) { existing.remove(); return; }
      const pop = document.createElement("div");
      pop.id = "v42-wb-prefs";
      pop.style.cssText = "position:fixed;bottom:62px;left:50%;transform:translateX(-50%);z-index:9996;background:var(--panel,#0f172a);border:1px solid var(--border,#334155);color:var(--text,#e2e8f0);padding:12px 14px;border-radius:12px;min-width:280px;box-shadow:0 16px 40px rgba(0,0,0,.55);font-size:12px";
      pop.innerHTML = `
        <div style="font-weight:700;margin-bottom:8px;display:flex;align-items:center;gap:6px;color:var(--text,#e2e8f0)">
          <span style="color:var(--accent,#38bdf8);display:inline-flex">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("settings", 15, true) : "⚙"}</span>
          <span>${esc(t("v54WbSettings", "Wallboard Presets"))}</span>
        </div>
        <div style="display:flex;flex-direction:column;gap:6px;margin-bottom:10px">
          ${WB_ALL_VIEWS.map((v) => `<label class="check-row" style="display:flex;align-items:center;gap:8px;cursor:pointer;color:var(--text,#e2e8f0)"><input type="checkbox" class="wb-v-chk" value="${v.id}" ${cfg.views.includes(v.id) ? "checked" : ""} style="accent-color:var(--accent,#38bdf8)"/><span>${esc(t(v.labelKey, v.fb))}</span></label>`).join("")}
        </div>
        ${allSites.length > 1 ? `<label class="check-row" style="display:flex;align-items:center;gap:8px;margin-bottom:10px;cursor:pointer;color:var(--text,#e2e8f0)"><input type="checkbox" id="wb-cycle-sites" ${cfg.cycleSites ? "checked" : ""} style="accent-color:var(--accent,#38bdf8)"/><span>${esc(t("v54WbCycleSites", "Auto-cycle Sites"))}</span></label>` : ""}
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:10px">
          <span style="color:var(--text,#e2e8f0)">${esc(t("v54WbInterval", "Rotate every (sec)"))}</span>
          <select id="wb-int-sel" style="width:92px;padding:4px 8px;border-radius:6px;background:var(--surface,#1e293b);color:var(--text,#e2e8f0);border:1px solid var(--border,#334155);font-size:12px">
            ${[10, 15, 20, 30, 45, 60].map((s) => `<option value="${s}" ${cfg.intervalSec === s ? "selected" : ""}>${s}s</option>`).join("")}
          </select>
        </div>
        <div style="display:flex;justify-content:flex-end;gap:6px">
          <button type="button" class="btn xs primary" id="wb-prefs-save">${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
      `;
      document.body.appendChild(pop);
      pop.querySelector("#wb-prefs-save")?.addEventListener("click", () => {
        const chosen = Array.from(pop.querySelectorAll(".wb-v-chk:checked")).map((c) => c.value);
        if (chosen.length) cfg.views = chosen;
        cfg.intervalSec = Number(pop.querySelector("#wb-int-sel")?.value || 20);
        const csEl = pop.querySelector("#wb-cycle-sites");
        if (csEl) cfg.cycleSites = Boolean(csEl.checked);
        countdown = cfg.intervalSec;
        idx = 0;
        saveWbCfg(cfg);
        pop.remove();
        activateWbView(cfg.views[0], cfg.site);
        updateHudStatus();
      });
    });

    _wbEscHandler = (e) => { if (e.key === "Escape") toggleWallboardMode(false); };
    document.addEventListener("keydown", _wbEscHandler);

    activateWbView(cfg.views[0], cfg.site);
    startWbAutoScroll(cfg.views[0], cfg.intervalSec, () => paused);
    updateHudStatus();
    _wbClockTimer = setInterval(() => {
      if (!paused) {
        countdown -= 1;
        if (countdown <= 0) stepView(1);
      }
      updateHudStatus();
    }, 1000);
    _wbTimer = _wbClockTimer;

    // Subtle OLED burn-in pixel shift every 60s
    let shiftIdx = 0;
    const shifts = [[0, 0], [2, -1], [-2, 1], [1, 2], [-1, -2]];
    _wbBurnTimer = setInterval(() => {
      shiftIdx = (shiftIdx + 1) % shifts.length;
      const [dx, dy] = shifts[shiftIdx];
      hud.style.transform = `translate(calc(-50% + ${dx}px), ${dy}px)`;
    }, 60000);
  }

  function mountKioskSettingsPanel() {
    const card = document.getElementById("settings-wan-wallboard-card");
    if (!card) return;
    let box = document.getElementById("v42-kiosk-settings-box");
    if (!box) {
      box = document.createElement("div");
      box.id = "v42-kiosk-settings-box";
      box.style.cssText = "margin-top:12px;padding-top:12px;border-top:1px solid var(--border,#334155)";
      const saveRow = card.querySelector("#btn-save-integrations")?.parentElement;
      if (saveRow) card.insertBefore(box, saveRow);
      else card.appendChild(box);
    }
    const cfg = loadWbCfg();
    const sites = getWbSites();
    box.innerHTML = `
      <div style="font-weight:700;font-size:13px;margin-bottom:6px;display:flex;align-items:center;gap:6px">
        ${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("monitor", 15) : ""}
        <span>${esc(t("v54WbSettings", "Wallboard Presets"))} (Kiosk TV)</span>
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:10px 16px;margin-bottom:10px">
        ${WB_ALL_VIEWS.map((v) => `<label class="check-row" style="font-size:12.5px"><input type="checkbox" class="v42-set-wb-chk" value="${v.id}" ${cfg.views.includes(v.id) ? "checked" : ""}/> ${esc(t(v.labelKey, v.fb))}</label>`).join("")}
      </div>
      <div class="row-2" style="margin-bottom:8px">
        <div class="field">
          <label>${esc(t("v54WbInterval", "Rotate every (sec)"))}</label>
          <select id="v42-set-wb-int">
            ${[10, 15, 20, 30, 45, 60].map((s) => `<option value="${s}" ${cfg.intervalSec === s ? "selected" : ""}>${s}s</option>`).join("")}
          </select>
        </div>
        <div class="field">
          <label>${esc(t("v50IsoSiteTip", "Filter by Site"))}</label>
          <select id="v42-set-wb-site">
            <option value="all">${esc(t("v54WbSiteAll", "All Sites"))}</option>
            ${sites.map((s) => `<option value="${esc(s)}" ${cfg.site === s ? "selected" : ""}>${esc(s)}</option>`).join("")}
          </select>
        </div>
      </div>
      ${sites.length > 1 ? `<label class="check-row" style="margin-bottom:10px;font-size:12.5px"><input type="checkbox" id="v42-set-wb-cycle-sites" ${cfg.cycleSites ? "checked" : ""}/> ${esc(t("v54WbCycleSites", "Auto-cycle Sites"))}</label>` : ""}
      <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center">
        <button type="button" class="btn xs primary" id="v42-set-wb-launch">📺 ${esc(t("v54WbTitle", "NOC Wallboard"))}</button>
        <button type="button" class="btn xs" id="v42-set-wb-copy">🔗 ${esc(t("v54WbCopyLink", "Copy Kiosk URL"))}</button>
      </div>
    `;
    const persist = () => {
      const c = loadWbCfg();
      const chosen = Array.from(box.querySelectorAll(".v42-set-wb-chk:checked")).map((el) => el.value);
      if (chosen.length) c.views = chosen;
      c.intervalSec = Number(box.querySelector("#v42-set-wb-int")?.value || 20);
      c.site = box.querySelector("#v42-set-wb-site")?.value || "all";
      const cs = box.querySelector("#v42-set-wb-cycle-sites");
      if (cs) c.cycleSites = Boolean(cs.checked);
      saveWbCfg(c);
    };
    box.querySelectorAll("input, select").forEach((el) => el.addEventListener("change", persist));
    box.querySelector("#v42-set-wb-launch")?.addEventListener("click", () => { persist(); toggleWallboardMode(true); });
    box.querySelector("#v42-set-wb-copy")?.addEventListener("click", (ev) => {
      persist();
      const c = loadWbCfg();
      const siteQ = c.site && c.site !== "all" ? `&site=${encodeURIComponent(c.site)}` : "";
      const u = `${window.location.origin}${window.location.pathname}?wallboard=1&interval=${c.intervalSec}&views=${encodeURIComponent(c.views.join(","))}${siteQ}`;
      navigator.clipboard?.writeText(u).catch(() => {});
      const b = ev.currentTarget;
      const o = b.textContent;
      b.textContent = "✓";
      setTimeout(() => { b.textContent = o; }, 1400);
    });
  }

  // Auto-launch Wallboard Kiosk if ?wallboard=1 is in URL
  if (new URLSearchParams(window.location.search).get("wallboard") === "1") {
    setTimeout(() => toggleWallboardMode(true), 1200);
  }

  function mountMapToolsMenu() {
    const existing = document.getElementById("v42-tools-btn");
    if (existing) {
      existing.textContent = "🧭 " + t("v74MapToolsBtn", "Map tools");
      existing.title = t("v74MapToolsTip", "Map tools: time travel, path tracer, discovered devices, risers, chaos simulator, AI copilot");
      return;
    }
    const anchor = document.getElementById("btn-auth-lock") || document.getElementById("btn-help-menu") || document.querySelector(".topbar-actions");
    if (!anchor) return;
    const btn = document.createElement("button");
    btn.id = "v42-tools-btn";
    btn.type = "button";
    btn.className = "btn";
    btn.textContent = "🧭 " + t("v74MapToolsBtn", "Map tools");
    btn.title = t("v74MapToolsTip", "Map tools: time travel, path tracer, discovered devices, risers, chaos simulator, AI copilot");
    btn.addEventListener("click", () => {
      const m = openModal("v42-tools-modal", `🧭 ${esc(t("v42ToolsTitle", "NOC Visibility & Diagnostics Tools"))}`, `
        <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:10px">
          <button type="button" class="btn" id="v42-m-tt" style="justify-content:flex-start;padding:10px">🕰️ ${esc(t("v42TimeTravel", "Topology Time-Travel"))}</button>
          <button type="button" class="btn" id="v42-m-pt" style="justify-content:flex-start;padding:10px">📡 ${esc(t("v42PathTracer", "Visual Path & Hop Tracer"))}</button>
          <button type="button" class="btn" id="v42-m-inb" style="justify-content:flex-start;padding:10px;display:inline-flex;align-items:center;gap:6px">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("inbox", 14, true) : ""}${esc(t("v42InboxTitle", "Discovered Devices Inbox"))}</button>
          <button type="button" class="btn" id="v43-m-risers" style="justify-content:flex-start;padding:10px">🏢 ${esc(t("v43RisersTitle", "Multi-Floor & Multi-Building Riser Links"))}</button>
          <button type="button" class="btn" id="v43-m-mobile" style="justify-content:flex-start;padding:10px">📱 ${esc(t("v43OpenMobile", "Open Mobile View"))}</button>
          <button type="button" class="btn" id="v44-m-chaos" style="justify-content:flex-start;padding:10px">✂️ ${esc(t("v44ChaosTitle", "Chaos / Failover Simulator (Click to Cut Cable)"))}</button>
          <a href="/api/v44/compliance-pack" download class="btn" style="justify-content:flex-start;padding:10px;text-decoration:none">📦 ${esc(t("v44CompPackBtn", "Compliance & MSP Audit Pack (ZIP)"))}</a>
          <button type="button" class="btn" id="v45-m-ai" style="justify-content:flex-start;padding:10px">🤖 ${esc(t("v45AiModalTitle", "Local AI / Ollama NOC Copilot"))}</button>
        </div>
      `);
      const close = () => m.classList.remove("open");
      m.querySelector("#v42-m-tt")?.addEventListener("click", () => { close(); openTimeTravelModal(); });
      m.querySelector("#v42-m-pt")?.addEventListener("click", () => { close(); openPathTracerModal(); });
      m.querySelector("#v42-m-inb")?.addEventListener("click", () => { close(); openDiscoveryInboxModal(); });
      m.querySelector("#v43-m-risers")?.addEventListener("click", () => { close(); window.LanMapV43?.openRisersModal?.(); });
      m.querySelector("#v43-m-mobile")?.addEventListener("click", () => { close(); window.LanMapV43?.openMobileQuickActions?.(); });
      m.querySelector("#v44-m-chaos")?.addEventListener("click", () => { close(); window.LanMapV44?.openChaosModal?.(); });
      m.querySelector("#v45-m-ai")?.addEventListener("click", () => { close(); window.LanMapV45?.openAiCopilotModal?.(); });
    });
    if (anchor.classList.contains("topbar-actions")) anchor.appendChild(btn);
    else anchor.parentElement.insertBefore(btn, anchor);
  }

  // ── 7. Clickable Module / Feature Dependency Chips & GUI Polish ──────────
  const MODULE_DEPS = {
    "settings-v39-diff-card": [{ key: "v42DepGitCfg", label: "Git Config Backup", cat: "backups", cardId: "settings-v36-git-backup-card" }],
    "settings-v40-selfheal-card": [{ key: "v42DepAnsible", label: "Ansible", cat: "automation", cardId: "settings-v30-ansible-card" }, { key: "v42DepPlugs", label: "Smart Plugs", cat: "smarthome" }],
    "settings-v37-quick-actions-card": [{ key: "v42DepSrvDckPve", label: "Servers / Docker / Proxmox", cat: "servers" }],
    "settings-v35-oidc-card": [{ key: "v42DepLogin2fa", label: "Private Login Gate & 2FA", cat: "security", cardId: "settings-v37-require-login-card" }],
    "settings-v37-totp-card": [{ key: "v42DepLoginGate", label: "Private Login Gate", cat: "security", cardId: "settings-v37-require-login-card" }],
    "settings-v40-maint-card": [{ key: "v42DepAlertSla", label: "Alert Routing & SLA", cat: "backups", cardId: "settings-v38-alerts-card" }],
    "settings-v39-lldp-card": [{ key: "v42DepSnmpSw", label: "SNMP & Switches", cat: "switches" }],
    "settings-v38-agent-card": [{ key: "v42DepDiscNet", label: "Discovery & Networks", cat: "discovery" }],
    "v41-backup-audit-card": [{ key: "v42DepGitBkp", label: "Git Backup", cat: "backups", cardId: "settings-v36-git-backup-card" }, { key: "v42DepGdrive", label: "Google Drive", cat: "backups", cardId: "settings-gdrive-card" }, { key: "v42DepTruenas", label: "TrueNAS", cat: "servers", cardId: "settings-truenas-card" }],
    "v41-power-cost-card": [{ key: "v42DepRack", label: "Rack Designer", tab: "tab-rack" }, { key: "v42DepPlugs", label: "Smart Plugs", cat: "smarthome" }, { key: "v33CatAutomation", label: "Automation & Power", cat: "automation", cardId: "settings-v41-power-card" }],
    "v42-docker-card": [{ key: "v42DepDckSrv", label: "Docker / Servers", cat: "servers" }],
    "v40-advisor-card": [{ key: "v42DepSsl", label: "SSL Watchtower", tab: "tab-audit", scroll: "domains-certs" }, { key: "v42DepArp", label: "ARP Guard", scroll: "v42-arp-card" }],
    "v25-vpn-card": [{ key: "v26CatNetwork", label: "Routers & Modems", cat: "network", cardId: "settings-v35-vpn-card" }],
    "v24-truenas-apps-card": [{ key: "v42DepTruenas", label: "TrueNAS", cat: "servers", cardId: "settings-truenas-card" }],
    "v29-zfs-card": [{ key: "v42DepTruenas", label: "TrueNAS", cat: "servers", cardId: "settings-truenas-card" }],
    "v24-containers-card": [{ key: "v42DepDckSrv", label: "Docker / Servers", cat: "servers" }],
    "v28-dnsblocker-card": [{ key: "v34CatDns", label: "DNS & Ad-Blocking", cat: "dns", cardId: "settings-dnsblocker-card" }],
    "v30-rmm-card": [{ key: "v33CatRmm", label: "MSP & RMM", cat: "rmm", cardId: "settings-v30-rmm-card" }],
    "v30-ansible-card": [{ key: "v42DepAnsible", label: "Ansible", cat: "automation", cardId: "settings-v30-ansible-card" }],
    "v25-sla-card": [{ key: "v42SpeedTitle", label: "WAN Speedtest", tab: "tab-stats", scroll: "v42-speed-card" }],
    "v24-expiry-card": [{ key: "v40AssetsTitle", label: "MSP Hardware Asset Register", cat: "rmm", cardId: "settings-v40-assets-card" }, { key: "v42DepSsl", label: "Domains & SSL", tab: "tab-audit", scroll: "domains-certs" }],
    "v25-vlan-card": [{ key: "v42DepSnmpSw", label: "SNMP & Switches", cat: "switches" }],
    "v29-portdiff-card": [{ key: "v42DepDiscNet", label: "Discovery & Networks", cat: "discovery" }],
    "v42-arp-card": [{ key: "v42DepDiscNet", label: "Discovery & Networks", cat: "discovery" }],
    "v44-net-intel-card": [{ key: "v26CatNetwork", label: "Routers & Modems", cat: "network" }, { key: "v26CatSecurity", label: "Security & API", cat: "security" }],
    "v44-config-drift-card": [{ key: "v42DepSnmpSw", label: "SNMP & Switches", cat: "switches" }, { key: "v42DepAlertSla", label: "Alert Routing & SLA", cat: "backups" }],
    "v45-proxy-card": [{ key: "v42DepDckSrv", label: "Docker / Servers", cat: "servers" }],
    "v45-watchdog-card": [{ key: "v42DepFlowsTab", label: "Flows Tab", tab: "tab-flows" }, { key: "v42DepAlertSla", label: "Alert Routing & SLA", cat: "backups" }],
    "v45-shutdown-card": [{ key: "v42DepPlugs", label: "Smart Plugs & UPS", cat: "smarthome" }],
    "v46-cve-card": [{ key: "v42DepDiscNet", label: "Discovery & Networks", cat: "discovery" }, { key: "v26CatSecurity", label: "Security & API", cat: "security" }],
    "v46-canary-card": [{ key: "v26CatSecurity", label: "Security & API", cat: "security" }],
    "v48-tickets-card": [{ key: "v33CatRmm", label: "MSP & RMM", cat: "rmm" }],
    "v49-postmortem-card": [{ key: "v42DepFlowsTab", label: "Flows Tab", tab: "tab-flows" }],
    "v50-prusa-card": [{ key: "v26CatServers", label: "Servers & Printers", cat: "servers" }],
    "v50-cloud-card": [{ key: "v26CatCloud", label: "Cloud & AWS/Azure/GCP", cat: "cloud" }],
    "v51-ai-card": [{ key: "v45CatAi", label: "Local AI & Copilot", cat: "ai" }],
    "v52-isp-sla-card": [{ key: "v26CatNetwork", label: "Routers & Modems", cat: "network" }],
    "v54-netbrain-card": [{ key: "v45CatAi", label: "Local AI & Copilot", cat: "ai" }, { key: "v42DepDiscNet", label: "Discovery & Networks", cat: "discovery" }],
    "v55-multiwan-card": [{ key: "v26CatNetwork", label: "Routers & Modems", cat: "network" }],
    "v59-dnsbl-audit-card": [{ key: "v26CatSecurity", label: "Security & API", cat: "security" }, { key: "v26CatNetwork", label: "Routers & Modems", cat: "network" }],
    "v59-net-intel-audit-card": [{ key: "v42DepSnmpSw", label: "SNMP & Switches", cat: "switches" }, { key: "v42DepFlowsTab", label: "Flows Tab", tab: "tab-flows" }],
    "v46-smart-card": [{ key: "v26CatServers", label: "Servers & NAS", cat: "servers" }],
    "v46-cam-card": [{ key: "v26CatServers", label: "Servers & Cameras", cat: "servers" }],
    "v46-ipv6-card": [{ key: "v42DepDiscNet", label: "Discovery & Networks", cat: "discovery" }],
    "v46-fed-card": [{ key: "v26CatSecurity", label: "Multi-Site Federation", cat: "security" }],
    "v47-poe-card": [{ key: "v42DepSnmpSw", label: "SNMP & Switches", cat: "switches" }],
    "v47-ping-card": [{ key: "v26CatNetwork", label: "Routers & Modems", cat: "network" }],
    "v47-itil-card": [{ key: "v33CatRmm", label: "MSP & RMM", cat: "rmm" }],
    "v47-blame-card": [{ key: "v42DepSnmpSw", label: "SNMP & Switches", cat: "switches" }],
    "v48-presence-card": [{ key: "v42DepDiscNet", label: "Discovery & Networks", cat: "discovery" }],
    "v48-spot-card": [{ key: "v33CatAutomation", label: "Automation & Power", cat: "automation" }],
    "v48-ssl-card": [{ key: "v26CatSecurity", label: "Security & API", cat: "security" }],
    "v48-wifi-card": [{ key: "v26CatSwitches", label: "Switches & Wi-Fi APs", cat: "switches" }],
    "v52-netflow-card": [{ key: "v26CatNetwork", label: "Routers & Modems", cat: "network" }],
    "v52-env-card": [{ key: "v26CatServers", label: "Servers & iLO", cat: "servers" }],
    "v52-power-bus-card": [{ key: "v33CatAutomation", label: "Automation & Power", cat: "automation" }],
    "v60-storm-card": [{ key: "v42DepSnmpSw", label: "SNMP & Switches", cat: "switches" }],
  };

  function isDepActive(d) {
    if (d.tab) return true; // built-in tab (Flows, Rack, Stats) is always available
    if (d.cardId) {
      const target = document.getElementById(d.cardId);
      if (target && target.querySelector(".badge.ok")) return true;
      return false;
    }
    if (d.scroll) {
      const target = document.getElementById(d.scroll) || document.querySelector(`[data-stats-id="${d.scroll}"]`);
      return Boolean(target);
    }
    if (d.cat) {
      const cards = document.querySelectorAll(`#settings-view .settings-card[data-v26-cat="${d.cat}"], #settings-view .settings-card[data-settings-cat="${d.cat}"]`);
      for (const c of cards) {
        if (c.querySelector(".badge.ok")) return true;
      }
    }
    return false;
  }

  function mountDependencyChips(force = false) {
    for (const [cardId, deps] of Object.entries(MODULE_DEPS)) {
      const card = document.getElementById(cardId);
      if (!card) continue;
      const existing = card.querySelector(".v42-dep-bar");
      if (existing) {
        if (!force) continue;
        existing.remove();
      }
      const head = card.querySelector(".settings-card-head, .v24-head");
      if (!head) continue;
      const bar = document.createElement("div");
      bar.className = "v42-dep-bar";
      bar.style.cssText = "display:flex;align-items:center;gap:5px;flex-wrap:wrap;margin:-2px 0 8px;font-size:10.5px;color:var(--muted)";
      const linkIco = window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("link", 12, false) : "";
      const cleanLbl = (raw) => String(raw || "").replace(/^\s*(?:[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}\u{2300}-\u{23FF}\u{2139}][\uFE0F\u200D]?)+\s*/u, "");
      bar.innerHTML = `<span style="display:inline-flex;align-items:center">${linkIco}${esc(t("v42DepsLbl", "Links"))}:</span>` + deps.map((d, i) => {
        const active = isDepActive(d);
        const st = active
          ? "cursor:pointer;font-size:10px;padding:1px 7px;border-radius:999px;background:rgba(34,197,94,.12);border:1px solid rgba(34,197,94,.5);color:#22c55e;font-weight:600;display:inline-flex;align-items:center;gap:3px"
          : "cursor:pointer;font-size:10px;padding:1px 7px;border-radius:999px;background:transparent;border:1px dashed var(--border);color:var(--muted);font-weight:500;display:inline-flex;align-items:center;gap:3px";
        return `<button type="button" class="v42-dep-link" data-idx="${i}" style="${st}">${active ? "●" : "○"} ${esc(cleanLbl(t(d.key, d.label)))} ↗</button>`;
      }).join("");
      bar.querySelectorAll(".v42-dep-link").forEach((btn) => {
        btn.addEventListener("click", () => {
          const d = deps[Number(btn.dataset.idx)];
          const scrollEl = (s) => document.getElementById(s) || document.querySelector(`[data-stats-id="${s}"]`);
          if (d.tab && d.scroll) { document.getElementById(d.tab)?.click(); setTimeout(() => scrollEl(d.scroll)?.scrollIntoView({ behavior: "smooth", block: "center" }), 140); }
          else if (d.tab) document.getElementById(d.tab)?.click();
          else if (d.cat) { document.getElementById("tab-settings")?.click(); setTimeout(() => window._openSettingsCategory?.(d.cat), 60); }
          else if (d.scroll) scrollEl(d.scroll)?.scrollIntoView({ behavior: "smooth", block: "center" });
          else if (d.scroll) (document.getElementById(d.scroll) || document.querySelector(`[data-stats-id="${d.scroll}"]`))?.scrollIntoView({ behavior: "smooth", block: "center" });
        });
      });
      head.insertAdjacentElement("afterend", bar);
    }
  }

  function refreshAll() {
    mountMapToolsMenu();
    renderSslCard();
    renderArpGuardCard();
    renderSpeedCard();
    renderDockerMapCard();
    renderRunbooksCard();
    setTimeout(() => mountDependencyChips(true), 450);
  }

  window.LanMapV42 = {
    refreshLanguage: refreshAll,
    openTimeTravelModal,
    openPathTracerModal,
    openDiscoveryInboxModal,
    toggleWifiHeatmap,
    toggleWallboardMode,
    mountDependencyChips,
  };

  function boot() {
    setTimeout(mountMapToolsMenu, 350);
    refreshAll();
    setTimeout(mountDependencyChips, 900);
    setTimeout(mountKioskSettingsPanel, 600);
    document.getElementById("tab-stats")?.addEventListener("click", () => { refreshAll(); setTimeout(markUnconfiguredWallboardCards, 350); });
    document.getElementById("tab-audit")?.addEventListener("click", () => setTimeout(() => { mountDependencyChips(true); markUnconfiguredWallboardCards(); }, 250));
    new MutationObserver(() => markUnconfiguredWallboardCards()).observe(document.body, { attributes: true, attributeFilter: ["class"] });
    document.getElementById("tab-flows")?.addEventListener("click", () => setTimeout(() => mountDependencyChips(true), 250));
    document.getElementById("tab-settings")?.addEventListener("click", () => setTimeout(() => { mountDependencyChips(true); mountKioskSettingsPanel(); }, 250));
    ["stats-grid", "audit-grid"].forEach((gid) => {
      const g = document.getElementById(gid);
      if (g) new MutationObserver(() => mountDependencyChips(false)).observe(g, { childList: true });
    });
    document.addEventListener("keydown", (e) => { if (e.key === "Escape" && _wbTimer) toggleWallboardMode(); });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();;

/* === lannoc-v43.js === */
/* LAN NOC v4.3 — Phase 3 Features:
 * 1. Inbound Webhook & Event Trigger Bus for Visual Flows (Automation tab)
 * 2. External Secrets Bridge (Env / HashiCorp Vault / Bitwarden / 1Password — Settings > Security)
 * 3. Multi-Floor / Multi-Building Riser Links (Map Tools modal + Map Riser Portal bar)
 * 4. PWA Mobile Quick-Actions & Web Push Alerts (Settings > Alerts + /mobile launcher)
 */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const trMsg = (s) => (window.LanMapI18n?.translateMsg?.(String(s || "")) || String(s || ""));
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function adminHeaders() {
    const h = { "Content-Type": "application/json" };
    try {
      const tok = (sessionStorage.getItem("lanmap_auth_token_v1") || localStorage.getItem("lanmap_admin_token_v1")) || sessionStorage.getItem("lanmap_admin_token");
      if (tok) h["X-LanMap-Token"] = tok;
    } catch (_) {}
    return h;
  }

  async function fetchJson(url, opts) {
    const r = await fetch(url, opts);
    const txt = await r.text();
    let j = null;
    try { j = txt ? JSON.parse(txt) : {}; } catch (_) {}
    if (!r.ok) throw new Error((j && (j.error || j.message)) || `HTTP ${r.status}`);
    return j || {};
  }

  function openModal(id, title, bodyHtml) {
    let m = document.getElementById(id);
    if (!m) {
      m = document.createElement("div");
      m.id = id;
      m.className = "modal-backdrop";
      m.style.cssText = "position:fixed;inset:0;z-index:9990;background:rgba(2,6,23,.74);display:flex;align-items:center;justify-content:center;padding:16px";
      m.addEventListener("click", (e) => { if (e.target === m) m.remove(); });
      document.body.appendChild(m);
    }
    m.innerHTML = `
      <div class="modal-card" style="max-width:780px;width:100%;max-height:88vh;display:flex;flex-direction:column">
        <div class="modal-head">
          <h3>${title}</h3>
          <button type="button" class="btn xs" data-close="1">✕</button>
        </div>
        <div style="padding:14px 16px;overflow:auto">${bodyHtml}</div>
      </div>`;
    m.querySelector("[data-close]")?.addEventListener("click", () => m.remove());
    return m;
  }

  function copyText(txt, btn) {
    navigator.clipboard?.writeText(txt).then(() => {
      if (!btn) return;
      const prev = btn.textContent;
      btn.textContent = "✓";
      setTimeout(() => { btn.textContent = prev; }, 1100);
    }).catch(() => {});
  }

  // ── 1. Inbound Webhook & Event Trigger Bus for Flows (Automation > Flow Builder only) ────
  let _whRenderSeq = 0;
  async function renderFlowWebhooksCard() {
    const view = document.getElementById("flows-view");
    const host = document.getElementById("v41-sub-host");
    // Only render on the Visual Flow Builder sub-tab (never on Self-Heal, Ansible, Vault, Console, WoL)
    if (!view || !host || !document.getElementById("v41-canvas")) {
      document.getElementById("v43-flow-webhooks-card")?.remove();
      return;
    }
    const seq = ++_whRenderSeq;
    const ensureCard = () => {
      if (!document.getElementById("v41-canvas")) return null;
      const h = document.getElementById("v41-sub-host");
      if (!h) return null;
      let c = document.getElementById("v43-flow-webhooks-card");
      if (!c) {
        c = document.createElement("div");
        c.id = "v43-flow-webhooks-card";
        c.className = "stats-chart-card";
        c.style.cssText = "max-width:1540px;margin:14px auto 0";
      }
      if (!c.isConnected || c.parentElement !== h) {
        h.appendChild(c);
      }
      return c;
    };
    let card = ensureCard();
    if (!card) return;
    try {
      const d = await fetchJson("/api/v43/flow-webhooks");
      if (seq !== _whRenderSeq) return;
      card = ensureCard();
      if (!card) return;
      const origin = window.location.origin;
      const rows = (d.webhooks || []).map((w) => {
        const fullUrl = `${origin}${w.endpoint}`;
        const curlCmd = `curl -X POST "${fullUrl}" -H "X-Webhook-Secret: ${w.secret}" -H "Content-Type: application/json" -d '{"source":"homeassistant","event":"trigger"}'`;
        return `
          <div style="padding:8px 10px;border:1px solid var(--border);border-radius:8px;margin-bottom:8px;background:var(--surface,var(--panel-2))">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:5px">
              <div style="display:flex;align-items:center;gap:8px">
                <b style="font-size:12.5px">⚡ ${esc(w.flowName)}</b>
                <span class="badge" style="color:${w.webhookEnabled ? "#22c55e" : "#94a3b8"};border-color:${w.webhookEnabled ? "#22c55e" : "var(--border)"}">${w.webhookEnabled ? esc(t("v43WhActive", "Active")) : esc(t("v43WhPaused", "Paused"))}</span>
              </div>
              <div style="display:flex;gap:5px;flex-wrap:wrap">
                <button type="button" class="btn xs v43-wh-copy-url" data-val="${esc(fullUrl)}">📋 ${esc(t("v43WhCopyUrl", "Copy URL"))}</button>
                <button type="button" class="btn xs v43-wh-copy-curl" data-val="${esc(curlCmd)}">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("terminal", 13, false) : ""}${esc(t("v43WhCopyCurl", "Copy cURL"))}</button>
                <button type="button" class="btn xs v43-wh-test" data-fid="${esc(w.flowId)}" data-sec="${esc(w.secret)}">▶ ${esc(t("v43WhTest", "Test"))}</button>
                <button type="button" class="btn xs v43-wh-toggle" data-fid="${esc(w.flowId)}" data-en="${w.webhookEnabled ? "0" : "1"}">${w.webhookEnabled ? "⏸" : "▶"}</button>
                <button type="button" class="btn xs v43-wh-rotate" data-fid="${esc(w.flowId)}" title="${esc(t("v43WhRotate", "Rotate Secret"))}">🔑</button>
                <button type="button" class="btn xs danger v43-wh-del" data-fid="${esc(w.flowId)}" title="${esc(t("v24DelBtn", "Delete"))}">🗑</button>
              </div>
            </div>
            <div style="font-family:ui-monospace,Consolas,monospace;font-size:11px;color:var(--muted);word-break:break-all">
              POST ${esc(fullUrl)} · <span style="color:var(--accent)">X-Webhook-Secret:</span> ${esc(w.secret.slice(0, 8))}••••••••
            </div>
          </div>`;
      }).join("") || `<div class="hint">${esc(t("v43WhEmpty", "Create a Visual Flow above to generate its inbound webhook trigger URL."))}</div>`;

      const logRows = (d.log || []).slice(0, 6).map((l) => `
        <div style="display:flex;justify-content:space-between;gap:8px;padding:3px 0;border-bottom:1px solid var(--border);font-size:11px">
          <span><b>${esc(l.flowName)}</b> · <span class="hint">${esc(l.event)} (${esc(l.sourceIp || "local")})</span>${l.dryRun ? ` <span class="badge">${esc(t("v45DryRunBtn", "Dry-Run"))}</span>` : ""}</span>
          <span class="hint">${l.steps} steps · ${esc((window.LanMapI18n?.formatTs?.(l.ts, { seconds: true }) ?? (l.ts || "").replace("T", " ").slice(0, 19)))}</span>
        </div>`).join("");

      card.innerHTML = `
        <div class="settings-card-head" style="margin-bottom:6px">
          <h3>🪝 ${esc(t("v43WhTitle", "Inbound Flow Webhooks & Event Trigger Bus"))}</h3>
          <button type="button" class="btn xs" id="v43-wh-ref">↻</button>
        </div>
        <div class="hint" style="font-size:11.5px;margin-bottom:8px">${esc(t("v43WhSub", "Trigger LAN NOC Visual Flows automatically from Home Assistant, UPS NUT, Grafana Alerts, Zabbix, or Uptime Kuma using per-flow secret tokens."))}</div>
        ${rows}
        <div id="v43-wh-msg" class="hint" style="font-size:11.5px;margin:4px 0"></div>
        ${logRows ? `<div style="margin-top:8px"><div class="hint" style="font-weight:700;margin-bottom:4px">📜 ${esc(t("v43WhRecent", "Recent Inbound Triggers"))}</div>${logRows}</div>` : ""}
      `;
      card.querySelector("#v43-wh-ref")?.addEventListener("click", renderFlowWebhooksCard);
      card.querySelectorAll(".v43-wh-copy-url,.v43-wh-copy-curl").forEach((b) => b.addEventListener("click", () => copyText(b.dataset.val, b)));
      card.querySelectorAll(".v43-wh-rotate").forEach((b) => b.addEventListener("click", async () => {
        await fetchJson("/api/v43/flow-webhooks/rotate", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ flowId: b.dataset.fid }) });
        renderFlowWebhooksCard();
      }));
      card.querySelectorAll(".v43-wh-toggle").forEach((b) => b.addEventListener("click", async () => {
        await fetchJson("/api/v43/flow-webhooks/toggle", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ flowId: b.dataset.fid, enabled: b.dataset.en === "1" }) });
        renderFlowWebhooksCard();
      }));
      card.querySelectorAll(".v43-wh-del").forEach((b) => b.addEventListener("click", async () => {
        if (!window.confirm(t("v43WhDelConfirm", "Remove this inbound webhook trigger? (The Visual Flow itself is kept.)"))) return;
        await fetchJson("/api/v43/flow-webhooks/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ flowId: b.dataset.fid }) });
        renderFlowWebhooksCard();
      }));
      card.querySelectorAll(".v43-wh-test").forEach((b) => b.addEventListener("click", async () => {
        const msg = card.querySelector("#v43-wh-msg");
        try {
          const r = await fetchJson(`/api/v41/flows/webhook/${encodeURIComponent(b.dataset.fid)}`, {
            method: "POST",
            headers: { "Content-Type": "application/json", "X-Webhook-Secret": b.dataset.sec },
            body: JSON.stringify({ source: "ui-test", event: "dry-run-test", dryRun: true }),
          });
          if (msg) msg.textContent = `✓ ${r.flowName}: ${(r.trace || []).length} steps traced`;
          renderFlowWebhooksCard();
        } catch (e) {
          if (msg) msg.textContent = `⚠ ${trMsg(e.message)}`;
        }
      }));
    } catch (err) {
      if (seq !== _whRenderSeq) return;
      card = ensureCard();
      if (!card) return;
      card.innerHTML = `
        <div class="settings-card-head" style="margin-bottom:6px">
          <h3>🪝 ${esc(t("v43WhTitle", "Inbound Flow Webhooks & Event Trigger Bus"))}</h3>
          <button type="button" class="btn xs" id="v43-wh-ref">↻</button>
        </div>
        <div class="hint" style="font-size:11.5px;color:var(--danger-text,#f87171)">⚠ ${esc(trMsg(err?.message || "Failed to load flow webhooks"))}</div>
      `;
      card.querySelector("#v43-wh-ref")?.addEventListener("click", renderFlowWebhooksCard);
    }
  }

  function ensureCardVisibility(card) {
    if (!card) return;
    let cur = "hub";
    try { cur = localStorage.getItem("lanmap_settings_subtab_v1") || "hub"; } catch (_) {}
    const cat = card.dataset.settingsCat || card.dataset.v26Cat || "";
    if (cur !== "all" && cur !== cat) card.classList.add("hidden");
  }

  // ── 2. External Secrets Bridge (Settings > Security) ─────────────────────
  async function renderSecretsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("v43-secrets-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v43-secrets-card";
      card.className = "settings-card";
      card.dataset.settingsCat = "security";
      card.dataset.v26Cat = "security";
      ensureCardVisibility(card);
      grid.appendChild(card);
    }
    try {
      const d = await fetchJson("/api/v43/secrets/config");
      card.innerHTML = `
        <div class="settings-card-head">
          <h2>🔐 ${esc(t("v43SecTitle", "External Secrets Bridge"))}</h2>
          <span class="badge">${d.activeRefCount || 0} ${esc(t("v43SecRefs", "refs"))}</span>
        </div>
        <div class="hint" style="margin-bottom:8px">${esc(t("v43SecSub", "Reference secrets dynamically via ${ENV:VAR}, ${VAULT:path#key}, ${BW:item#field}, or ${OP:op://vault/item/field} so plaintext tokens never sit in settings.json."))}</div>
        <div style="display:grid;gap:8px;font-size:12px">
          <label style="display:flex;align-items:center;gap:8px"><input type="checkbox" id="v43-sec-env" ${d.envEnabled ? "checked" : ""} /> <b>ENV</b> <input id="v43-sec-prefix" type="text" value="${esc(d.envPrefix || "LANNOC_")}" placeholder="LANNOC_" style="width:120px;padding:3px 6px;font-size:11.5px" /> <span class="hint">${(d.matchingEnvVars || []).length} ${esc(t("v43SecVarsFound", "vars"))}</span></label>
          <label style="display:flex;align-items:center;gap:8px"><input type="checkbox" id="v43-sec-vault" ${d.vaultEnabled ? "checked" : ""} /> <b>HashiCorp Vault</b> ${d.hasVaultToken ? `<span class="badge" style="color:#22c55e;border-color:#22c55e">Token OK</span>` : ""}</label>
          <div style="display:grid;grid-template-columns:1fr 90px 100px;gap:6px">
            <input id="v43-sec-vurl" type="text" value="${esc(d.vaultUrl || "")}" placeholder="https://vault.lan:8200" style="padding:4px 7px;font-size:11.5px" />
            <input id="v43-sec-vmount" type="text" value="${esc(d.vaultMount || "secret")}" placeholder="secret" style="padding:4px 7px;font-size:11.5px" />
            <input id="v43-sec-vns" type="text" value="${esc(d.vaultNamespace || "")}" placeholder="namespace" style="padding:4px 7px;font-size:11.5px" />
          </div>
          <input id="v43-sec-vtok" type="password" placeholder="${d.hasVaultToken ? "•••••••• (saved — leave blank to keep)" : "hvs.•••••••• (Vault Token or VAULT_TOKEN env)"}" style="padding:4px 7px;font-size:11.5px" />
          <div style="display:flex;gap:14px;flex-wrap:wrap">
            <label style="display:flex;align-items:center;gap:6px"><input type="checkbox" id="v43-sec-bw" ${d.bwEnabled ? "checked" : ""} /> Bitwarden CLI (<code>bw</code>: ${d.bwCliAvailable ? "✓" : "–"})</label>
            <label style="display:flex;align-items:center;gap:6px"><input type="checkbox" id="v43-sec-op" ${d.opEnabled ? "checked" : ""} /> 1Password CLI (<code>op</code>: ${d.opCliAvailable ? "✓" : "–"})</label>
          </div>
          <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap">
            <button type="button" class="btn xs primary" id="v43-sec-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
            <input id="v43-sec-test-in" type="text" placeholder="\${ENV:LANNOC_API_KEY}" style="flex:1;min-width:160px;padding:4px 7px;font-size:11.5px;font-family:ui-monospace,Consolas,monospace" />
            <button type="button" class="btn xs" id="v43-sec-test-btn">🧪 ${esc(t("v43SecTest", "Test Ref"))}</button>
          </div>
          <div id="v43-sec-msg" class="hint" style="font-size:11.5px"></div>
        </div>
      `;
      card.querySelector("#v43-sec-save")?.addEventListener("click", async () => {
        const msg = card.querySelector("#v43-sec-msg");
        try {
          await fetchJson("/api/v43/secrets/config", {
            method: "POST",
            headers: adminHeaders(),
            body: JSON.stringify({
              envEnabled: card.querySelector("#v43-sec-env")?.checked,
              envPrefix: card.querySelector("#v43-sec-prefix")?.value || "",
              vaultEnabled: card.querySelector("#v43-sec-vault")?.checked,
              vaultUrl: card.querySelector("#v43-sec-vurl")?.value || "",
              vaultMount: card.querySelector("#v43-sec-vmount")?.value || "secret",
              vaultNamespace: card.querySelector("#v43-sec-vns")?.value || "",
              vaultToken: card.querySelector("#v43-sec-vtok")?.value || "",
              bwEnabled: card.querySelector("#v43-sec-bw")?.checked,
              opEnabled: card.querySelector("#v43-sec-op")?.checked,
            }),
          });
          if (msg) msg.textContent = "✓ " + t("v43SecSaved", "Secrets Bridge configuration saved");
        } catch (e) { if (msg) msg.textContent = `⚠ ${trMsg(e.message)}`; }
      });
      card.querySelector("#v43-sec-test-btn")?.addEventListener("click", async () => {
        const msg = card.querySelector("#v43-sec-msg");
        const ref = card.querySelector("#v43-sec-test-in")?.value?.trim() || "";
        try {
          const r = await fetchJson("/api/v43/secrets/test", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ ref }) });
          if (msg) msg.textContent = r.ok ? `✓ [${r.provider}] ${r.masked} (${r.length} chars)` : `⚠ [${r.provider}] ${r.error}`;
        } catch (e) { if (msg) msg.textContent = `⚠ ${trMsg(e.message)}`; }
      });
    } catch (_) {}
  }

  // ── 3. Multi-Floor / Multi-Building Riser Links ──────────────────────────
  function jumpToFloorNode(floor, nodeId) {
    document.getElementById("tab-map")?.click();
    if (floor) {
      const pill = Array.from(document.querySelectorAll("#floor-tabs-bar .floor-tab-pill"))
        .find((b) => b.dataset.floor === floor);
      if (pill) pill.click();
    }
    setTimeout(() => {
      if (window.LanMapLive?.jumpToDeviceOnMap) {
        window.LanMapLive.jumpToDeviceOnMap(nodeId);
      } else if (window.LanMapApp?.setSelected) {
        window.LanMapApp.setSelected({ kind: "node", id: nodeId });
        window.LanMapApp.render?.();
        window.LanMapApp.renderInspector?.();
      }
    }, 120);
  }

  async function renderMapRiserStrip() {
    const mapView = document.getElementById("map-view");
    if (!mapView) return;
    try {
      const d = await fetchJson("/api/v43/risers");
      const risers = d.risers || [];
      let strip = document.getElementById("v43-riser-strip");
      if (!risers.length) {
        if (strip) strip.remove();
        return;
      }
      if (!strip) {
        strip = document.createElement("div");
        strip.id = "v43-riser-strip";
        strip.style.cssText = "position:absolute;left:14px;bottom:14px;z-index:25;display:flex;gap:6px;flex-wrap:wrap;max-width:64vw;pointer-events:auto";
        mapView.appendChild(strip);
      }
      strip.innerHTML = risers.slice(0, 6).map((r) => `
        <button type="button" class="btn xs v43-riser-jump" data-floor="${esc(r.toFloor)}" data-nid="${esc(r.toNodeId)}" title="${esc(r.medium)} ${esc(r.speed)}" style="background:var(--panel);border-color:var(--accent)">
          🏢 ${esc(r.fromFloor)} → ${esc(r.toFloor)}: <b>${esc(r.toLabel)}</b> ↗
        </button>`).join("");
      strip.querySelectorAll(".v43-riser-jump").forEach((b) => {
        b.addEventListener("click", () => jumpToFloorNode(b.dataset.floor, b.dataset.nid));
      });
    } catch (_) {}
  }

  async function openRisersModal() {
    const m = openModal("v43-risers-modal", `🏢 ${esc(t("v43RisersTitle", "Multi-Floor & Multi-Building Riser Links"))}`, `<div class="hint">${esc(t("v24Loading", "Loading…"))}</div>`);
    const body = m.querySelector(".modal-card > div:last-child");
    const refresh = async () => {
      try {
        const d = await fetchJson("/api/v43/risers");
        const nodeOpts = (d.nodes || []).map((n) => `<option value="${esc(n.id)}">${esc(n.label)}${n.floor ? ` (${esc(n.floor)})` : ""}</option>`).join("");
        const rows = (d.risers || []).map((r) => `
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;padding:8px 10px;border:1px solid var(--border);border-radius:8px;margin-bottom:6px;background:var(--surface,var(--panel-2))">
            <div style="font-size:12px">
              <b>${esc(r.label || `${r.fromFloor} ↔ ${r.toFloor}`)}</b>
              ${r.auto ? `<span class="badge">Auto</span>` : ""}
              <div class="hint" style="font-size:11px">${esc(r.fromLabel)} (${esc(r.fromFloor)}) ⇄ ${esc(r.toLabel)} (${esc(r.toFloor)}) · ${esc(r.medium)} ${esc(r.speed)}</div>
            </div>
            <div style="display:flex;gap:5px">
              <button type="button" class="btn xs v43-r-go" data-floor="${esc(r.fromFloor)}" data-nid="${esc(r.fromNodeId)}">↗ ${esc(r.fromFloor)}</button>
              <button type="button" class="btn xs v43-r-go" data-floor="${esc(r.toFloor)}" data-nid="${esc(r.toNodeId)}">↗ ${esc(r.toFloor)}</button>
              ${r.auto ? "" : `<button type="button" class="btn xs danger v43-r-del" data-id="${esc(r.id)}">✕</button>`}
            </div>
          </div>`).join("") || `<div class="hint">${esc(t("v43RisersEmpty", "No vertical riser links defined yet. Add a riser below to jump between floors or buildings."))}</div>`;

        body.innerHTML = `
          <div class="hint" style="margin-bottom:10px">${esc(t("v43RisersSub", "Connect core switches and routers across floors or buildings with 1-click vertical riser portal jumps."))}</div>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:10px;padding:10px;border:1px solid var(--border);border-radius:8px">
            <select id="v43-r-from" style="padding:5px">${nodeOpts}</select>
            <select id="v43-r-to" style="padding:5px">${nodeOpts}</select>
            <input id="v43-r-ff" type="text" placeholder="${esc(t("v43RiserFromFl", "From Floor / Building (e.g. Floor 1)"))}" style="padding:5px" />
            <input id="v43-r-tf" type="text" placeholder="${esc(t("v43RiserToFl", "To Floor / Building (e.g. Floor 2)"))}" style="padding:5px" />
            <input id="v43-r-med" type="text" value="10G SFP+ Fiber" placeholder="Medium" style="padding:5px" />
            <div style="display:flex;gap:6px">
              <input id="v43-r-spd" type="text" value="10 Gbps" placeholder="Speed" style="flex:1;padding:5px" />
              <button type="button" class="btn xs primary" id="v43-r-add">＋ ${esc(t("v43RiserAdd", "Add Riser"))}</button>
            </div>
          </div>
          <div id="v43-r-msg" class="hint" style="margin-bottom:6px"></div>
          ${rows}
        `;
        body.querySelector("#v43-r-add")?.addEventListener("click", async () => {
          const msg = body.querySelector("#v43-r-msg");
          try {
            await fetchJson("/api/v43/risers", {
              method: "POST",
              headers: adminHeaders(),
              body: JSON.stringify({
                fromNodeId: body.querySelector("#v43-r-from")?.value,
                toNodeId: body.querySelector("#v43-r-to")?.value,
                fromFloor: body.querySelector("#v43-r-ff")?.value || "Floor 1",
                toFloor: body.querySelector("#v43-r-tf")?.value || "Floor 2",
                medium: body.querySelector("#v43-r-med")?.value || "10G SFP+ Fiber",
                speed: body.querySelector("#v43-r-spd")?.value || "10 Gbps",
              }),
            });
            refresh();
            renderMapRiserStrip();
          } catch (e) { if (msg) msg.textContent = `⚠ ${trMsg(e.message)}`; }
        });
        body.querySelectorAll(".v43-r-del").forEach((b) => b.addEventListener("click", async () => {
          await fetchJson("/api/v43/risers/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id }) });
          refresh();
          renderMapRiserStrip();
        }));
        body.querySelectorAll(".v43-r-go").forEach((b) => b.addEventListener("click", () => {
          m.remove();
          jumpToFloorNode(b.dataset.floor, b.dataset.nid);
        }));
      } catch (e) { body.innerHTML = `<div class="hint">⚠ ${esc(trMsg(e.message))}</div>`; }
    };
    refresh();
  }

  // ── 4. PWA Mobile Quick-Actions & Web Push Card (Settings > Alerts/Backups)
  async function renderPushCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("v43-push-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v43-push-card";
      card.className = "settings-card";
      card.dataset.settingsCat = "backups";
      card.dataset.v26Cat = "backups";
      ensureCardVisibility(card);
      grid.appendChild(card);
    }
    try {
      const d = await fetchJson("/api/v43/push/config");
      const mobileUrl = `${window.location.origin}/mobile`;
      card.innerHTML = `
        <div class="settings-card-head">
          <h2>📱 ${esc(t("v43PushTitle", "PWA Mobile Quick-Actions & Web Push"))}</h2>
          <a href="/mobile" target="_blank" rel="noopener" class="btn xs">📱 ${esc(t("v43OpenMobile", "Open /mobile"))} ↗</a>
        </div>
        <div class="hint" style="margin-bottom:8px">${esc(t("v43PushSub", "Install LAN NOC on your phone home screen for 1-tap WoL, Smart Plugs, Flows & instant browser push alerts."))}</div>
        <div style="display:grid;gap:7px;font-size:12px">
          <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap">
            <code style="font-size:11px;padding:3px 7px;border-radius:6px;background:var(--surface,var(--panel-2))">${esc(mobileUrl)}</code>
            <button type="button" class="btn xs" id="v43-push-copy">📋</button>
          </div>
          <label style="display:flex;align-items:center;gap:7px"><input type="checkbox" id="v43-p-crit" ${d.notifyCriticalOffline ? "checked" : ""} /> ${esc(t("v43PushCrit", "Push on Critical Device Offline"))}</label>
          <label style="display:flex;align-items:center;gap:7px"><input type="checkbox" id="v43-p-flow" ${d.notifyFlowTrigger ? "checked" : ""} /> ${esc(t("v43PushFlow", "Push on Inbound Flow Webhook Trigger"))}</label>
          <label style="display:flex;align-items:center;gap:7px"><input type="checkbox" id="v43-p-arp" ${d.notifyRogueArp ? "checked" : ""} /> ${esc(t("v43PushArp", "Push on Rogue ARP / MAC Flap"))}</label>
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            <button type="button" class="btn xs primary" id="v43-p-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
            <button type="button" class="btn xs" id="v43-p-perm">🔔 ${esc(t("v43PushEnable", "Enable Browser Alerts"))}</button>
            <button type="button" class="btn xs" id="v43-p-test">🧪 ${esc(t("v43PushTest", "Send Test Push"))}</button>
          </div>
          <div id="v43-p-msg" class="hint" style="font-size:11.5px"></div>
        </div>
      `;
      card.querySelector("#v43-push-copy")?.addEventListener("click", (e) => copyText(mobileUrl, e.currentTarget));
      card.querySelector("#v43-p-save")?.addEventListener("click", async () => {
        const msg = card.querySelector("#v43-p-msg");
        try {
          await fetchJson("/api/v43/push/config", {
            method: "POST",
            headers: adminHeaders(),
            body: JSON.stringify({
              notifyCriticalOffline: card.querySelector("#v43-p-crit")?.checked,
              notifyFlowTrigger: card.querySelector("#v43-p-flow")?.checked,
              notifyRogueArp: card.querySelector("#v43-p-arp")?.checked,
            }),
          });
          if (msg) msg.textContent = "✓ " + t("v43PushSaved", "Push alert preferences saved");
        } catch (e) { if (msg) msg.textContent = `⚠ ${trMsg(e.message)}`; }
      });
      card.querySelector("#v43-p-perm")?.addEventListener("click", async () => {
        const msg = card.querySelector("#v43-p-msg");
        if (!("Notification" in window)) { if (msg) msg.textContent = "Browser notifications not supported"; return; }
        const perm = await Notification.requestPermission();
        if (perm === "granted") {
          await fetchJson("/api/v43/push/config", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ enabled: true, subscription: { endpoint: "browser://" + (navigator.userAgent || "desktop").slice(0, 48) }, ua: navigator.userAgent }) }).catch(() => {});
          if (msg) msg.textContent = "✓ " + t("v43PushPermOk", "Browser push alerts enabled");
        } else if (msg) {
          msg.textContent = `Permission: ${perm}`;
        }
      });
      card.querySelector("#v43-p-test")?.addEventListener("click", async () => {
        const msg = card.querySelector("#v43-p-msg");
        try {
          const r = await fetchJson("/api/v43/push/test", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ title: "LAN NOC Alert", message: "Web Push & Mobile Quick-Actions test OK!" }) });
          if (window.Notification && Notification.permission === "granted") {
            try { new Notification(r.event.title, { body: r.event.message }); } catch (_) {}
          }
          if (msg) msg.textContent = "✓ " + t("v43PushTestSent", "Test push alert recorded");
        } catch (e) { if (msg) msg.textContent = `⚠ ${trMsg(e.message)}`; }
      });
    } catch (_) {}
  }

  function openMobileQuickActions() {
    window.open("/mobile", "_blank", "noopener");
  }

  // ── 5. Unified Report Center inside Settings > Alerts, Backups & Reports ─
  function mountUnifiedReportCenter() {
    // Replaced by the report library in the same card (lannoc-v57.js), which has every report plus schedules.
    if (document.getElementById("p17-reports-center") || window.LanMapV57) { document.getElementById("v43-report-center")?.remove(); return; }
    const repCard = document.getElementById("btn-send-report-now")?.closest?.(".settings-card");
    if (!repCard || document.getElementById("v43-report-center")) return;
    const box = document.createElement("div");
    box.id = "v43-report-center";
    box.style.cssText = "margin-top:12px;padding-top:10px;border-top:1px solid var(--border)";
    box.innerHTML = `
      <div style="font-size:12px;font-weight:700;margin-bottom:6px;display:inline-flex;align-items:center">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("barChart", 14, false) : ""}${esc(t("v43RepCenterTitle", "Unified Report & Export Center"))}</div>
      <div style="display:flex;gap:6px;flex-wrap:wrap">
        <a href="/api/v40/exec-report" target="_blank" rel="noopener" class="btn xs" style="text-decoration:none">📄 ${esc(t("v40ExecRepBtn", "Exec Report"))}</a>
        <button type="button" class="btn xs" id="v43-rep-health">🩺 ${esc(t("healthReportBtn", "Health Report"))}</button>
        <button type="button" class="btn xs" id="v43-rep-binder">📘 ${esc(t("v43RepBinder", "Runbook Binder (PDF)"))}</button>
        <a href="/api/v40/assets.csv" download class="btn xs" style="text-decoration:none">📋 ${esc(t("v43RepAssetsCsv", "Asset Register (CSV)"))}</a>
        <a href="/api/v44/compliance-pack" download class="btn xs" style="text-decoration:none">📦 ${esc(t("v44CompPackBtn", "Compliance & MSP Audit Pack (ZIP)"))}</a>
      </div>
    `;
    const msg = repCard.querySelector("#set-reports-msg");
    if (msg) repCard.insertBefore(box, msg);
    else repCard.appendChild(box);
    box.querySelector("#v43-rep-health")?.addEventListener("click", () => document.getElementById("btn-health-report")?.click());
    box.querySelector("#v43-rep-binder")?.addEventListener("click", () => (window.LanMapV29?.openPrintableBinder ? window.LanMapV29.openPrintableBinder() : document.getElementById("btn-v29-binder")?.click()));
  }

  function refreshAll() {
    renderFlowWebhooksCard();
    renderSecretsCard();
    renderPushCard();
    renderMapRiserStrip();
    mountUnifiedReportCenter();
  }

  window.LanMapV43 = {
    openRisersModal,
    openMobileQuickActions,
    renderFlowWebhooksCard,
    refreshLanguage: refreshAll,
  };

  async function updateDevVersionBadge() {
    try {
      const h = await fetchJson("/api/ping");
      const branch = String(h.buildBranch || "").trim();
      const sha = String(h.buildSha || "").trim();
      const ver = String(h.version || "3.7.0").trim();
      const isDev = branch === "dev" || (branch && branch !== "main" && branch !== "master" && !/^v?\d+\.\d+/.test(branch) && branch !== "HEAD");
      const badge = document.getElementById("app-version-badge");
      if (badge && isDev) {
        badge.textContent = sha ? `v${ver} ${branch} · ${sha}` : `v${ver} ${branch}`;
        badge.title = `LAN NOC v${ver} (${branch}${sha ? ` @ ${sha}` : ""})`;
        badge.style.borderColor = "var(--amber, #f59e0b)";
        badge.style.color = "var(--amber, #fbbf24)";
        badge.style.background = "rgba(217, 119, 6, 0.14)";
        badge.style.fontWeight = "700";
        badge.style.opacity = "1";
      }
    } catch (_) {}
  }

  function boot() {
    updateDevVersionBadge();
    setTimeout(refreshAll, 500);
    document.getElementById("tab-settings")?.addEventListener("click", () => setTimeout(() => { renderSecretsCard(); renderPushCard(); mountUnifiedReportCenter(); }, 120));
    document.getElementById("tab-map")?.addEventListener("click", () => setTimeout(renderMapRiserStrip, 120));
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();;

/* === lannoc-v44.js === */
/* LAN NOC v4.4 — Phase 3 Completion UI:
 * 1. Chaos / Failover Simulator ("Click to Cut Cable" — NOC Tools modal)
 * 2. One-Click Compliance & MSP Audit Pack (ISO 27001 / NIS2 ZIP — Report Center & NOC Tools)
 * 3. Public IPv4/IPv6 ASN, Reverse DNS & DNSBL Monitor (Stats tab)
 * 4. Live Config Drift Alerting (Audit tab, Maintenance Window aware)
 */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const trMsg = (s) => (window.LanMapI18n?.translateMsg?.(String(s || "")) || String(s || ""));
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function adminHeaders() {
    const h = { "Content-Type": "application/json" };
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
        h["X-LanMap-Token"] = tok;
        h["X-Admin-Token"] = tok;
      }
    } catch (_) {}
    return h;
  }

  async function fetchJson(url, opts) {
    const r = await fetch(url, opts);
    const txt = await r.text();
    let j = null;
    try { j = txt ? JSON.parse(txt) : {}; } catch (_) {}
    if (!r.ok) throw new Error((j && (j.error || j.message)) || `HTTP ${r.status}`);
    return j || {};
  }

  function openModal(id, title, bodyHtml) {
    let m = document.getElementById(id);
    if (!m) {
      m = document.createElement("div");
      m.id = id;
      m.className = "modal-backdrop";
      m.style.cssText = "position:fixed;inset:0;z-index:9992;background:rgba(2,6,23,.74);display:flex;align-items:center;justify-content:center;padding:16px";
      m.addEventListener("click", (e) => { if (e.target === m) m.remove(); });
      document.body.appendChild(m);
    }
    m.innerHTML = `
      <div class="modal-card" style="max-width:820px;width:100%;max-height:88vh;display:flex;flex-direction:column">
        <div class="modal-head">
          <h3>${title}</h3>
          <button type="button" class="btn xs" data-close="1">✕</button>
        </div>
        <div style="padding:14px 16px;overflow:auto">${bodyHtml}</div>
      </div>`;
    m.querySelector("[data-close]")?.addEventListener("click", () => m.remove());
    if (!m._escBound) {
      // Escape closes it like the other dialogs (the Chaos simulator ignored it).
      m._escBound = true;
      const onKey = (e) => {
        if (!document.body.contains(m)) { document.removeEventListener("keydown", onKey); return; }
        if (e.key === "Escape") { e.stopPropagation(); m.remove(); document.removeEventListener("keydown", onKey); }
      };
      document.addEventListener("keydown", onKey);
    }
    return m;
  }

  // ── 1. Chaos / Failover Simulator ("Click to Cut Cable") ─────────────────
  async function openChaosModal() {
    const topo = window.LanMapApp?.getData?.() || { nodes: [], links: [] };
    const infra = (topo.nodes || []).filter((n) => ["router", "firewall", "switch", "ap", "modem", "wan"].includes(String(n.category || "").toLowerCase()));
    const allNodes = infra.length ? infra : (topo.nodes || []).slice(0, 40);
    const cutNodes = new Set();

    const m = openModal("v44-chaos-modal", `✂️ ${esc(t("v44ChaosTitle", "Chaos / Failover Simulator (Click to Cut Cable)"))}`, `
      <div class="hint" style="margin-bottom:10px">${esc(t("v44ChaosSub", "Toggle switches, routers, or uplinks offline to simulate blast radius, verify redundant failover paths, and preview which Visual Flows will trigger."))}</div>
      <div id="v44-chaos-picks" style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:12px">
        ${allNodes.map((n) => `<button type="button" class="btn xs v44-chaos-node" data-nid="${esc(n.id)}">🔌 ${esc(n.label || n.id)}</button>`).join("")}
      </div>
      <div style="display:flex;gap:8px;margin-bottom:12px">
        <button type="button" class="btn xs primary" id="v44-chaos-run">⚡ ${esc(t("v44ChaosRun", "Simulate Failover"))}</button>
        <button type="button" class="btn xs" id="v44-chaos-clear">↺ ${esc(t("v44ChaosReset", "Reset Cuts"))}</button>
      </div>
      <div id="v44-chaos-out" class="hint">${esc(t("v44ChaosPickHint", "Select one or more devices above to unplug, then click Simulate Failover."))}</div>
    `);

    const runSim = async () => {
      const out = m.querySelector("#v44-chaos-out");
      if (!cutNodes.size) {
        if (out) out.innerHTML = `<div class="hint">${esc(t("v44ChaosPickHint", "Select one or more devices above to unplug, then click Simulate Failover."))}</div>`;
        return;
      }
      if (out) out.innerHTML = `<div class="hint">${esc(t("v24Loading", "Loading…"))}</div>`;
      try {
        const r = await fetchJson("/api/v44/chaos/simulate", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({ cutNodeIds: [...cutNodes] }),
        });
        const isoRows = (r.isolated || []).slice(0, 20).map((x) =>
          `<span class="badge" style="color:${x.critical ? "#f87171" : "#fbbf24"};border-color:${x.critical ? "#ef4444" : "#f59e0b"}">${x.critical ? "🔥 " : ""}${esc(x.label)}</span>`
        ).join(" ") || `<span class="hint" style="color:#22c55e">✓ ${esc(t("v44ChaosNoIso", "No downstream devices isolated!"))}</span>`;
        const survRows = (r.failoverSurvived || []).slice(0, 12).map((x) =>
          `<span class="badge ok">🛡️ ${esc(x.label)} (${x.remainingLinks})</span>`
        ).join(" ");
        const flRows = (r.triggeredFlows || []).map((f) =>
          `<span class="badge" style="color:#38bdf8;border-color:#38bdf8">⚡ ${esc(f.name)}</span>`
        ).join(" ") || `<span class="hint">${esc(t("v44ChaosNoFlow", "No matching Visual Flows armed for these targets."))}</span>`;
        out.innerHTML = `
          <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:8px;text-align:center;margin-bottom:12px">
            <div style="padding:8px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v44ChaosReach", "Reachable"))}</div><b style="color:#22c55e;font-size:17px">${r.reachableCount}</b></div>
            <div style="padding:8px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v44ChaosIso", "Isolated"))}</div><b style="color:#ef4444;font-size:17px">${r.isolatedCount}</b></div>
            <div style="padding:8px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v44ChaosCrit", "Critical Dark"))}</div><b style="color:#f59e0b;font-size:17px">${r.criticalIsolated}</b></div>
            <div style="padding:8px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v44ChaosSurv", "Failover OK"))}</div><b style="color:#38bdf8;font-size:17px">${(r.failoverSurvived || []).length}</b></div>
          </div>
          <div style="margin-bottom:8px"><b>🔴 ${esc(t("v44ChaosIsoLbl", "Isolated Downstream Devices"))}:</b><div style="display:flex;gap:5px;flex-wrap:wrap;margin-top:4px">${isoRows}</div></div>
          ${survRows ? `<div style="margin-bottom:8px"><b>🟢 ${esc(t("v44ChaosSurvLbl", "Survived via Redundant Path"))}:</b><div style="display:flex;gap:5px;flex-wrap:wrap;margin-top:4px">${survRows}</div></div>` : ""}
          <div><b>⚡ ${esc(t("v44ChaosFlowsLbl", "Visual Flows Triggered"))}:</b><div style="display:flex;gap:5px;flex-wrap:wrap;margin-top:4px">${flRows}</div></div>
        `;
      } catch (e) { if (out) out.textContent = `⚠ ${trMsg(e.message)}`; }
    };

    m.querySelectorAll(".v44-chaos-node").forEach((b) => {
      b.addEventListener("click", () => {
        const nid = b.dataset.nid;
        if (cutNodes.has(nid)) {
          cutNodes.delete(nid);
          b.style.borderColor = "";
          b.style.color = "";
        } else {
          cutNodes.add(nid);
          b.style.borderColor = "#ef4444";
          b.style.color = "#f87171";
        }
      });
    });
    m.querySelector("#v44-chaos-run")?.addEventListener("click", runSim);
    m.querySelector("#v44-chaos-clear")?.addEventListener("click", () => {
      cutNodes.clear();
      m.querySelectorAll(".v44-chaos-node").forEach((b) => { b.style.borderColor = ""; b.style.color = ""; });
      runSim();
    });
  }

  // ── 2. Public IPv4/IPv6 ASN, Reverse DNS & DNSBL Monitor (Stats) ─────────
  async function renderNetIntelCard() {
    const grid = document.getElementById("stats-grid");
    if (!grid) return;
    let card = document.getElementById("v44-net-intel-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v44-net-intel-card";
      card.className = "stats-chart-card";
      card.dataset.statsId = "v44-net-intel";
      grid.appendChild(card);
    }
    try {
      const d = await fetchJson("/api/v44/net-intel");
      const blBadges = (d.dnsbl || []).map((b) =>
        `<span class="badge" style="color:${b.listed ? "#f87171" : "#22c55e"};border-color:${b.listed ? "#ef4444" : "#22c55e"}">${b.listed ? "⚠" : "✓"} ${esc(b.name)}</span>`
      ).join(" ") || `<span class="hint">—</span>`;
      card.innerHTML = `
        <div class="settings-card-head" style="margin-bottom:6px">
          <h3>🌍 ${esc(t("v44NetIntelTitle", "Public IP, ASN & DNSBL Monitor"))}</h3>
          <button type="button" class="btn xs" id="v44-ni-ref">↻</button>
        </div>
        <div style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px;font-size:11.5px;margin-bottom:8px">
          <div><span class="hint">IPv4:</span> <code>${esc(d.ipv4 || "—")}</code></div>
          <div><span class="hint">IPv6:</span> <code>${esc(d.ipv6 || "—")}</code></div>
          <div><span class="hint">ASN / ISP:</span> <b>${esc([d.asn, d.org, d.country].filter(Boolean).join(" · ") || "—")}</b></div>
          <div><span class="hint">rDNS:</span> <code>${esc(d.rdns || "—")}</code></div>
        </div>
        <div style="display:flex;gap:5px;flex-wrap:wrap;align-items:center">
          <span class="hint" style="font-size:11px">DNSBL:</span> ${blBadges}
        </div>
      `;
      card.querySelector("#v44-ni-ref")?.addEventListener("click", renderNetIntelCard);
    } catch (_) {}
  }

  // ── 3. Live Config Drift Alerting Card (Audit Tab) ───────────────────────
  async function renderConfigDriftCard() {
    const grid = document.getElementById("audit-grid") || document.getElementById("stats-grid");
    if (!grid) return;
    let card = document.getElementById("v44-config-drift-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v44-config-drift-card";
      card.className = "stats-chart-card";
      card.style.cssText = "min-width:0;max-width:100%;overflow:hidden;box-sizing:border-box";
      grid.appendChild(card);
    }
    try {
      const d = await fetchJson("/api/v44/config-drift");
      const badgeCol = d.driftedCount > 0 ? "#ef4444" : "#22c55e";
      const rows = (d.items || []).slice(0, 8).map((it) => {
        const stCol = it.status === "drifted" ? (it.suppressed ? "#f59e0b" : "#ef4444") : "#22c55e";
        const stTxt = it.status === "drifted"
          ? (it.suppressed ? t("v44DriftMuted", "Muted (Maint)") : t("v44DriftAlert", "Drifted"))
          : (it.status === "clean" ? t("v44DriftClean", "Clean") : t("v44DriftPending", "Pending"));
        return `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;padding:4px 0;border-bottom:1px solid var(--border);font-size:11.5px;min-width:0">
          <span style="min-width:0;word-break:break-word"><b>${esc(it.label)}</b> <span class="hint">(${esc(it.category)})</span></span>
          <span style="color:${stCol};font-weight:700;white-space:nowrap;flex-shrink:0">${esc(stTxt)} <code class="hint">${esc(it.hash)}</code></span>
        </div>`;
      }).join("") || `<div class="hint">${esc(t("v44DriftEmpty", "No router, switch, or firewall nodes tracked yet."))}</div>`;

      card.innerHTML = `
        <div class="settings-card-head" style="margin-bottom:6px;display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px;max-width:100%">
          <div style="display:flex;align-items:center;gap:8px;min-width:0;flex:1 1 180px">
            <h3 style="margin:0;white-space:normal;word-break:break-word;line-height:1.25">🧬 ${esc(t("v44DriftTitle", "Live Config Drift Alerting"))}</h3>
            <span class="badge" style="color:${badgeCol};border-color:${badgeCol};white-space:nowrap;flex-shrink:0">${d.driftedCount || 0} / ${d.trackedCount || 0}</span>
          </div>
          <div style="display:flex;gap:5px;flex-wrap:wrap;max-width:100%">
            <button type="button" class="btn xs" id="v44-drift-check">🔍 ${esc(t("v44DriftCheckBtn", "Check"))}</button>
            <button type="button" class="btn xs" id="v44-drift-approve">✓ ${esc(t("v44DriftApproveBtn", "Approve Baseline"))}</button>
          </div>
        </div>
        ${rows}
      `;
      card.querySelector("#v44-drift-check")?.addEventListener("click", async () => {
        try {
          await fetchJson("/api/v44/config-drift/check", { method: "POST", headers: adminHeaders() });
          window.LanMapUI?.toast?.(t("v44DriftCheckedMsg", "Config drift check complete"), "ok");
          renderConfigDriftCard();
        } catch (err) {
          window.LanMapUI?.toast?.(trMsg(err.message || "Drift check failed"), "err");
        }
      });
      card.querySelector("#v44-drift-approve")?.addEventListener("click", async () => {
        try {
          await fetchJson("/api/v44/config-drift/approve", { method: "POST", headers: adminHeaders() });
          window.LanMapUI?.toast?.(t("v44DriftApprovedMsg", "Baseline approved — all tracked devices marked Clean"), "ok");
          renderConfigDriftCard();
        } catch (err) {
          window.LanMapUI?.toast?.(trMsg(err.message || "Approve baseline failed"), "err");
        }
      });
    } catch (_) {}
  }

  function refreshAll() {
    renderNetIntelCard();
    renderConfigDriftCard();
  }

  window.LanMapV44 = {
    openChaosModal,
    refreshLanguage: refreshAll,
  };

  function boot() {
    setTimeout(refreshAll, 700);
    document.getElementById("tab-stats")?.addEventListener("click", () => setTimeout(renderNetIntelCard, 120));
    document.getElementById("tab-audit")?.addEventListener("click", () => setTimeout(renderConfigDriftCard, 120));
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();;

/* === lannoc-v45.js === */
/* LAN NOC v4.5 — Phase 4 Next-Wave NOC & Homelab UI
 * 1. Local DNS / Reverse-Proxy Route Map (NPM, Traefik, Caddy, Cloudflare, Manual)
 * 2. Smart Power-Off / Graceful Shutdown Sequencer (UPS Low-Battery Playbook)
 * 3. Synthetic Endpoint & API Watchdog (HTTP + JSON + Keyword Assertions)
 * 4. Interactive Physical Patch-Panel & Wall-Jack Cable Book (+ Printable Labels)
 * 5. Local AI / Ollama NOC Copilot (100% Local + Dedicated Settings Box)
 * 6. Firewall Rule & VLAN Matrix Visualizer
 */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const trMsg = (s) => (window.LanMapI18n?.translateMsg?.(String(s || "")) || String(s || ""));
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function adminHeaders() {
    const h = { "Content-Type": "application/json" };
    try {
      const tok = localStorage.getItem("lanmap_admin_token_v1")
        || sessionStorage.getItem("lanmap_auth_token_v1")
        || (window.LanMapApp?.getAuthToken?.() || "")
        || sessionStorage.getItem("lanmap_admin_token");
      if (tok) h["X-LanMap-Token"] = tok;
    } catch (_) {}
    return h;
  }

  async function fetchJson(url, opts) {
    const r = await fetch(url, opts);
    const txt = await r.text();
    let j = null;
    try { j = txt ? JSON.parse(txt) : {}; } catch (_) {}
    if (!r.ok) throw new Error((j && (j.error || j.message)) || `HTTP ${r.status}`);
    return j || {};
  }

  function openModal(id, titleHtml, bodyHtml, maxW = "760px") {
    let m = document.getElementById(id);
    if (!m) {
      m = document.createElement("div");
      m.id = id;
      m.className = "modal-backdrop";
      document.body.appendChild(m);
    }
    m.innerHTML = `<div class="modal-card" style="max-width:${maxW};width:95vw;max-height:88vh;display:flex;flex-direction:column">
      <div class="modal-head"><h3>${titleHtml}</h3><button type="button" class="btn xs" data-close="1">✕</button></div>
      <div style="padding:14px;overflow:auto;flex:1">${bodyHtml}</div></div>`;
    m.classList.add("open");
    m.querySelector("[data-close]")?.addEventListener("click", () => m.classList.remove("open"));
    m.addEventListener("click", (e) => { if (e.target === m) m.classList.remove("open"); });
    return m;
  }

  // ── 1. Local AI / Ollama NOC Copilot — Settings Box & Chat Modal ──────────
  let _aiChatHistory = [];

  async function openAiCopilotModal() {
    const m = openModal("v45-ai-modal", `🤖 ${esc(t("v45AiModalTitle", "Local AI / Ollama NOC Copilot"))}`, `
      <div class="hint" style="margin-bottom:8px">${esc(t("v45AiModalHint", "100% local AI assistant powered by your Ollama or OpenAI-compatible endpoint with live topology, events, and monitor context."))}</div>
      <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px">
        <button type="button" class="btn xs v45-ai-chip" data-q="Which devices are currently offline or have failing watchdogs/dangling routes?">🔴 ${esc(t("v45AiChipOffline", "Offline & Alerts"))}</button>
        <button type="button" class="btn xs v45-ai-chip" data-q="Summarize exposed open ports and highlight any potential security risks.">🛡️ ${esc(t("v45AiChipPorts", "Open Ports Audit"))}</button>
        <button type="button" class="btn xs v45-ai-chip" data-q="Explain the most recent network events and suggest next steps.">📜 ${esc(t("v45AiChipEvents", "Recent Events"))}</button>
      </div>
      <div id="v45-ai-chat-log" style="background:var(--surface,#0b1120);border:1px solid var(--border);border-radius:10px;padding:10px;min-height:220px;max-height:380px;overflow:auto;display:flex;flex-direction:column;gap:8px;margin-bottom:10px"></div>
      <div style="display:flex;gap:8px">
        <input id="v45-ai-input" type="text" placeholder="${esc(t("v45AiInputPh", "Ask about your LAN topology, offline hosts, open ports, or events..."))}" style="flex:1" />
        <button type="button" class="btn primary" id="v45-ai-send">➤ ${esc(t("v45AiSendBtn", "Ask"))}</button>
      </div>
      <div id="v45-ai-meta" class="hint" style="margin-top:6px"></div>
    `, "820px");

    const logEl = m.querySelector("#v45-ai-chat-log");
    const inpEl = m.querySelector("#v45-ai-input");
    const metaEl = m.querySelector("#v45-ai-meta");

    const renderLog = () => {
      if (!_aiChatHistory.length) {
        logEl.innerHTML = `<div class="hint" style="padding:16px;text-align:center">${esc(t("v45AiEmpty", "Ask a question or click a quick prompt above to query your live NOC state."))}</div>`;
        return;
      }
      logEl.innerHTML = _aiChatHistory.map((msg) => {
        const isUser = msg.role === "user";
        const botBadge = `<span style="display:inline-flex;align-items:center;gap:4px"><svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="var(--accent,#38bdf8)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><line x1="7.5" y1="9" x2="16.5" y2="9"/><line x1="6.8" y1="10.8" x2="11" y2="17.2"/><line x1="17.2" y1="10.8" x2="13" y2="17.2"/><circle cx="6" cy="9" r="2.3"/><circle cx="18" cy="9" r="2.3"/><circle cx="12" cy="18.5" r="2.3"/></svg>NOC Copilot</span>`;
        return `<div style="align-self:${isUser ? "flex-end" : "flex-start"};max-width:88%;padding:8px 11px;border-radius:10px;font-size:12.5px;line-height:1.45;background:${isUser ? "rgba(56,189,248,.18)" : "var(--panel)"};border:1px solid ${isUser ? "rgba(56,189,248,.4)" : "var(--border)"}"><div style="font-size:10px;font-weight:700;color:var(--muted);margin-bottom:3px">${isUser ? esc(t("v45AiYou", "You")) : botBadge}</div><div style="white-space:pre-wrap">${esc(msg.content)}</div></div>`;
      }).join("");
      logEl.scrollTop = logEl.scrollHeight;
    };
    renderLog();

    const sendPrompt = async (q) => {
      const prompt = String(q || inpEl?.value || "").trim();
      if (!prompt) return;
      if (inpEl) inpEl.value = "";
      _aiChatHistory.push({ role: "user", content: prompt });
      renderLog();
      if (metaEl) {
        const thinkTxt = t("v45AiThinking", "Thinking locally...").replace(/^⏳\s*/, "");
        metaEl.innerHTML = `<span style="display:inline-flex;align-items:center;gap:6px"><svg class="ln-spin" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="var(--accent,#38bdf8)" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a9 9 0 1 1-6.219-8.56"/></svg>${esc(thinkTxt)}</span>`;
      }
      try {
        const res = await fetchJson("/api/v45/ai/chat", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({ prompt, messages: _aiChatHistory.slice(-8), lang: window.LanMapI18n?.getLang?.() || "en" }),
        });
        if (!res.ok) throw new Error(res.error || "AI error");
        _aiChatHistory.push({ role: "assistant", content: res.reply || "" });
        renderLog();
        if (metaEl) metaEl.textContent = `✓ ${res.provider || "ollama"} · ${res.model || ""} · ${res.latencyMs || 0} ms`;
      } catch (e) {
        _aiChatHistory.push({ role: "assistant", content: "❌ " + trMsg(e.message) });
        renderLog();
        if (metaEl) metaEl.textContent = "❌ " + trMsg(e.message);
      }
    };

    m.querySelector("#v45-ai-send")?.addEventListener("click", () => sendPrompt());
    inpEl?.addEventListener("keydown", (e) => { if (e.key === "Enter") sendPrompt(); });
    m.querySelectorAll(".v45-ai-chip").forEach((b) => b.addEventListener("click", () => sendPrompt(b.dataset.q)));
    setTimeout(() => inpEl?.focus(), 40);
  }

  async function mountAiSettingsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v45-ai-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v45-ai-card";
      card.dataset.v26Cat = "ai";
      grid.appendChild(card);
    }
    let cfg = { enabled: false, provider: "ollama", baseUrl: "http://127.0.0.1:11434", model: "llama3.2", includeContext: true, systemPrompt: "" };
    try {
      const r = await fetchJson("/api/v45/ai/config");
      if (r.config) cfg = r.config;
    } catch (_) {}
    let nb = { enabled: true, sidecarUrl: "", minConfidence: 60 };
    try {
      const r = await fetchJson("/api/v52/netbrain/config");
      if (r.config) nb = r.config;
    } catch (_) {}

    const DEFAULT_EN_SYS = "You are LAN NOC Copilot, a concise local network operations assistant. Answer using the provided live LAN topology, events, and monitor context.";
    const locDefaultSys = t("v45AiDefaultSysPrompt", DEFAULT_EN_SYS);
    const displaySys = (!cfg.systemPrompt || cfg.systemPrompt.trim() === DEFAULT_EN_SYS) ? locDefaultSys : cfg.systemPrompt;
    const aiLangOpts = [
      ["auto", `🌐 ${t("v45AiLangAuto", "Auto (Match UI Language)")}`],
      ["en", "🇬🇧 English"], ["fi", "🇫🇮 Suomi"], ["sv", "🇸🇪 Svenska"], ["de", "🇩🇪 Deutsch"],
      ["fr", "🇫🇷 Français"], ["es", "🇪🇸 Español"], ["pt", "🇵🇹 Português"], ["it", "🇮🇹 Italiano"],
      ["nl", "🇳🇱 Nederlands"], ["da", "🇩🇰 Dansk"], ["nb", "🇳🇴 Norsk"], ["is", "🇮🇸 Íslenska"],
      ["pl", "🇵🇱 Polski"], ["cs", "🇨🇿 Čeština"], ["sk", "🇸🇰 Slovenčina"], ["sl", "🇸🇮 Slovenščina"],
      ["hu", "🇭🇺 Magyar"], ["et", "🇪🇪 Eesti"], ["lv", "🇱🇻 Latviešu"], ["lt", "🇱🇹 Lietuvių"],
      ["el", "🇬🇷 Ελληνικά"], ["bg", "🇧🇬 Български"], ["uk", "🇺🇦 Українська"], ["sr", "🇷🇸 Srpski"],
      ["sq", "🇦🇱 Shqip"], ["ga", "🇮🇪 Gaeilge"], ["mt", "🇲🇹 Malti"], ["hi", "🇮🇳 हिन्दी"],
      ["th", "🇹🇭 ไทย"], ["ko", "🇰🇷 한국어"], ["ja", "🇯🇵 日本語"],
    ];
    const curAiLang = cfg.responseLanguage || "auto";
    card.innerHTML = `
      <div class="settings-card-head">
        <h2>🤖 ${esc(t("v45AiCardTitle", "Local AI / Ollama NOC Copilot"))}</h2>
        <div style="display:flex;gap:6px">
          <button type="button" class="btn xs" id="v45-ai-open-btn">💬 ${esc(t("v45AiOpenBtn", "Open Copilot"))}</button>
          <button type="button" class="btn xs primary" id="v45-ai-save-btn">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
      </div>
      <p class="hint">${esc(t("v45AiCardHint", "Connect LAN NOC to a local Ollama or OpenAI-compatible server to query live topology, offline hosts, open ports, and network events in plain language. 100% private — no cloud calls unless you configure an external endpoint."))}</p>
      <label class="chk" style="margin:4px 0 8px">
        <input type="checkbox" id="v45-ai-enabled" ${cfg.enabled ? "checked" : ""} />
        <span>${esc(t("v45AiEnableLbl", "Enable Local AI / Ollama NOC Copilot"))}</span>
      </label>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <select id="v45-ai-provider" class="btn xs" style="min-width:190px">
          <option value="ollama" ${cfg.provider === "ollama" ? "selected" : ""}>🦙 Ollama (100% Local)</option>
          <option value="openai" ${cfg.provider === "openai" ? "selected" : ""}>🔌 OpenAI-Compatible API</option>
        </select>
        <input id="v45-ai-url" type="text" value="${esc(cfg.baseUrl || "http://127.0.0.1:11434")}" placeholder="http://127.0.0.1:11434" style="flex:1;min-width:210px" />
      </div>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v45-ai-model" type="text" value="${esc(cfg.model || "llama3.2")}" placeholder="llama3.2 / qwen2.5:7b / mistral" style="flex:1;min-width:160px" />
        <button type="button" class="btn xs" id="v45-ai-list-models">🔍 ${esc(t("v45AiListModelsBtn", "List Models"))}</button>
        <input id="v45-ai-key" type="password" value="" placeholder="${esc(cfg.hasApiKey ? (cfg.apiKeyMasked + " (saved)") : t("v45AiKeyPh", "API Key (optional, or ${ENV:VAR})"))}" style="flex:1;min-width:170px" />
      </div>
      <div id="v45-ai-models-slot" style="display:flex;gap:5px;flex-wrap:wrap;margin-bottom:6px"></div>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap;align-items:center">
        <label for="v45-ai-lang" class="hint" style="margin:0;white-space:nowrap">🌐 ${esc(t("v45AiLangLbl", "AI Response Language"))}</label>
        <select id="v45-ai-lang" style="flex:1;min-width:200px">
          ${aiLangOpts.map(([code, lbl]) => `<option value="${esc(code)}" ${curAiLang === code ? "selected" : ""}>${esc(lbl)}</option>`).join("")}
        </select>
      </div>
      <label class="chk" style="margin:2px 0 8px">
        <input type="checkbox" id="v45-ai-ctx" ${cfg.includeContext !== false ? "checked" : ""} />
        <span>${esc(t("v45AiIncludeCtx", "Attach live topology, open ports & recent events context"))}</span>
      </label>
      <label class="chk" style="margin:2px 0 2px">
        <input type="checkbox" id="v68-ai-sumterm" ${cfg.summarizeTerminalSessions ? "checked" : ""} />
        <span>${esc(t("v68AiSumAutoLbl", "Write an AI summary when a Web Terminal session ends"))}</span>
      </label>
      <p class="hint" style="margin:0 0 8px;font-size:11px">${esc(t("v68AiSumAutoHint", "The summary appears in the RMM session log and the Terminal usage report. The session transcript (typed passwords are masked, but output is not) is sent to the AI server above, so use a local server if sessions may show sensitive data."))}</p>
      <textarea id="v45-ai-sys" rows="2" style="width:100%;font-size:11.5px" placeholder="${esc(t("v45AiSysPromptPh", "System prompt..."))}">${esc(displaySys)}</textarea>
      <div id="v45-ai-msg" class="hint" style="margin-top:6px"></div>
      <div id="v68-nb-settings" style="margin-top:12px;padding-top:10px;border-top:1px solid var(--border);display:flex;flex-direction:column;gap:6px">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap">
          <h3 class="settings-subhead" style="margin:0;font-size:13px">🧠 ${esc(t("v68NbSecTitle", "Edge NPU sidecar (NetBrain on the Audit tab)"))}</h3>
          <button type="button" class="btn xs primary" id="v68-nb-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
        <p class="hint" style="margin:0">${esc(t("v68NbSecHint", "Suggests a type for unknown and randomised-MAC devices and flags latency and availability anomalies on the Audit tab. Uses an Edge NPU sidecar if you run one, else the Local AI server above (when enabled), else built-in rules."))}</p>
        <label class="chk" style="margin:0">
          <input type="checkbox" id="v68-nb-enabled" ${nb.enabled ? "checked" : ""} />
          <span>${esc(t("v68NbEnableLbl", "Enable NetBrain on the Audit tab"))}</span>
        </label>
        <div class="v24-row" style="flex-wrap:wrap;align-items:center">
          <input id="v68-nb-url" type="text" value="${esc(nb.sidecarUrl || "")}" placeholder="${esc(t("v54NbUrlPh", "Optional Edge NPU Sidecar URL (e.g. http://192.168.0.50:8090)"))}" style="flex:1;min-width:220px" />
          <label class="hint" for="v68-nb-conf" style="margin:0;white-space:nowrap">${esc(t("v68NbMinConf", "Minimum confidence %"))}</label>
          <input id="v68-nb-conf" type="number" min="30" max="99" value="${esc(String(nb.minConfidence || 60))}" style="width:70px" />
        </div>
        <div id="v68-nb-msg" class="hint" style="margin:0"></div>
      </div>
    `;
    card.querySelector("#v68-nb-save")?.addEventListener("click", async () => {
      const m = card.querySelector("#v68-nb-msg");
      try {
        await fetchJson("/api/v52/netbrain/config", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            enabled: !!card.querySelector("#v68-nb-enabled")?.checked,
            sidecarUrl: (card.querySelector("#v68-nb-url")?.value || "").trim(),
            minConfidence: Number(card.querySelector("#v68-nb-conf")?.value || 60),
          }),
        });
        if (m) m.textContent = "✓ " + t("v68NbSaved", "NetBrain settings saved.");
      } catch (e) {
        if (m) m.textContent = "❌ " + e.message;
      }
    });

    const msgEl = card.querySelector("#v45-ai-msg");
    card.querySelector("#v45-ai-open-btn")?.addEventListener("click", openAiCopilotModal);

    card.querySelector("#v45-ai-list-models")?.addEventListener("click", async () => {
      if (msgEl) msgEl.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v45/ai/models", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            provider: card.querySelector("#v45-ai-provider")?.value,
            baseUrl: card.querySelector("#v45-ai-url")?.value?.trim(),
            apiKey: card.querySelector("#v45-ai-key")?.value?.trim(),
          }),
        });
        if (!res.ok) throw new Error(res.error || "Failed");
        const slot = card.querySelector("#v45-ai-models-slot");
        const list = res.models || [];
        if (slot) {
          slot.innerHTML = list.slice(0, 12).map((m) => `<button type="button" class="btn xs v45-pick-model" data-m="${esc(m)}">${esc(m)}</button>`).join("");
          slot.querySelectorAll(".v45-pick-model").forEach((b) => {
            b.addEventListener("click", () => { const inp = card.querySelector("#v45-ai-model"); if (inp) inp.value = b.dataset.m; });
          });
        }
        if (msgEl) msgEl.textContent = `✅ ${list.length} ${t("v45AiModelsFound", "model(s) found")}`;
      } catch (e) {
        if (msgEl) msgEl.textContent = "❌ " + trMsg(e.message);
      }
    });

    card.querySelector("#v45-ai-save-btn")?.addEventListener("click", async () => {
      if (msgEl) msgEl.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v45/ai/config", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            enabled: Boolean(card.querySelector("#v45-ai-enabled")?.checked),
            provider: card.querySelector("#v45-ai-provider")?.value || "ollama",
            baseUrl: card.querySelector("#v45-ai-url")?.value?.trim() || "http://127.0.0.1:11434",
            model: card.querySelector("#v45-ai-model")?.value?.trim() || "llama3.2",
            apiKey: card.querySelector("#v45-ai-key")?.value?.trim() || "",
            includeContext: Boolean(card.querySelector("#v45-ai-ctx")?.checked),
            summarizeTerminalSessions: Boolean(card.querySelector("#v68-ai-sumterm")?.checked),
            responseLanguage: card.querySelector("#v45-ai-lang")?.value || "auto",
            systemPrompt: card.querySelector("#v45-ai-sys")?.value?.trim() || "",
          }),
        });
        if (!res.ok) throw new Error(res.error || "Save failed");
        if (msgEl) msgEl.textContent = t("v24SavedOk", "✓ Saved.");
      } catch (e) {
        if (msgEl) msgEl.textContent = "❌ " + trMsg(e.message);
      }
    });
  }

  // ── 2. Reverse-Proxy Route Map (Stats Card) ───────────────────────────────
  async function mountProxyRoutesCard() {
    const grid = document.getElementById("stats-grid");
    if (!grid) return;
    let card = document.getElementById("v45-proxy-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "stats-chart-card";
      card.id = "v45-proxy-card";
      grid.appendChild(card);
    }
    let data = { routes: [], total: 0, dangling: 0 };
    try { data = await fetchJson("/api/v45/proxy-routes"); } catch (_) {}
    const rows = (data.routes || []).map((r) => {
      const badge = r.dangling
        ? `<span class="badge" style="background:rgba(239,68,68,.18);color:#f87171">⚠ ${esc(t("v45Dangling", "Dangling"))}</span>`
        : (r.portOk === true ? `<span class="badge ok">✓ ${r.latencyMs ?? 0}ms</span>` : `<span class="badge">•</span>`);
      const tlsTxt = r.tls ? (typeof r.tlsDaysLeft === "number" ? `🔒 ${r.tlsDaysLeft}d` : "🔒 TLS") : "HTTP";
      return `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 8px;border:1px solid ${r.dangling ? "rgba(239,68,68,.45)" : "var(--border)"};border-radius:8px;font-size:12px">
        <div style="min-width:0;flex:1">
          <b>${esc(r.hostname)}</b> <span class="hint">→ ${esc(r.targetIp)}:${esc(r.targetPort)}</span>
          ${r.nodeLabel ? `<span class="badge" style="margin-left:4px">${esc(r.nodeLabel)}</span>` : ""}
          <span class="hint" style="margin-left:4px">[${esc(r.provider || "manual")} · ${tlsTxt}]</span>
        </div>
        <div style="display:flex;gap:5px;align-items:center">${badge}
          <button type="button" class="btn xs danger v45-pr-del" data-id="${esc(r.id)}">✕</button>
        </div>
      </div>`;
    }).join("");

    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🌐 ${esc(t("v45ProxyTitle", "Reverse-Proxy Route Map"))}</h3>
        <div style="display:flex;gap:5px">
          <button type="button" class="btn xs" id="v45-pr-probe">🔄 ${esc(t("v45ProbeAllBtn", "Probe All"))}</button>
        </div>
      </div>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v45-pr-host" type="text" placeholder="ha.lan / app.domain.com" style="flex:1.2;min-width:140px" />
        <input id="v45-pr-ip" type="text" placeholder="192.168.0.50" style="width:115px" />
        <input id="v45-pr-port" type="number" value="8123" style="width:68px" />
        <select id="v45-pr-prov" class="btn xs">
          <option value="npm">NPM</option><option value="traefik">Traefik</option><option value="caddy">Caddy</option><option value="cloudflare">Cloudflare</option><option value="manual">Manual</option>
        </select>
        <button type="button" class="btn xs primary" id="v45-pr-add">＋</button>
      </div>
      <details style="margin-bottom:6px"><summary class="hint" style="cursor:pointer;display:inline-flex;align-items:center;gap:5px">${window.LanMapIcons?.svg?.("download", 12) || ""} ${esc(t("v45ProxyImportSum", "Auto-Import from NPM / Traefik / Caddy API"))}</summary>
        <div class="v24-row" style="margin-top:5px;flex-wrap:wrap">
          <select id="v45-pri-prov" class="btn xs"><option value="npm">NPM</option><option value="traefik">Traefik</option><option value="caddy">Caddy</option></select>
          <input id="v45-pri-url" type="text" placeholder="http://192.168.0.10:81" style="flex:1;min-width:140px" />
          <input id="v45-pri-tok" type="password" placeholder="Bearer token (optional)" style="flex:1;min-width:120px" />
          <button type="button" class="btn xs primary" id="v45-pri-go">⬇ ${esc(t("v45ImportBtn", "Import"))}</button>
        </div>
      </details>
      <div style="display:flex;flex-direction:column;gap:5px;max-height:240px;overflow:auto">${rows || `<div class="hint">${esc(t("v45ProxyEmpty", "No reverse-proxy routes mapped yet."))}</div>`}</div>
      <div id="v45-pr-msg" class="hint" style="margin-top:5px"></div>
    `;

    const msg = card.querySelector("#v45-pr-msg");
    card.querySelector("#v45-pr-add")?.addEventListener("click", async () => {
      try {
        const res = await fetchJson("/api/v45/proxy-routes", {
          method: "POST", headers: adminHeaders(),
          body: JSON.stringify({
            hostname: card.querySelector("#v45-pr-host")?.value?.trim(),
            targetIp: card.querySelector("#v45-pr-ip")?.value?.trim(),
            targetPort: Number(card.querySelector("#v45-pr-port")?.value || 80),
            provider: card.querySelector("#v45-pr-prov")?.value || "manual",
            tls: true,
          }),
        });
        if (!res.ok) throw new Error(res.error);
        mountProxyRoutesCard();
      } catch (e) { if (msg) msg.textContent = "❌ " + trMsg(e.message); }
    });
    card.querySelector("#v45-pr-probe")?.addEventListener("click", async () => {
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try { await fetchJson("/api/v45/proxy-routes/probe", { method: "POST", headers: adminHeaders(), body: "{}" }); mountProxyRoutesCard(); }
      catch (e) { if (msg) msg.textContent = "❌ " + trMsg(e.message); }
    });
    card.querySelector("#v45-pri-go")?.addEventListener("click", async () => {
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v45/proxy-routes/import", {
          method: "POST", headers: adminHeaders(),
          body: JSON.stringify({
            provider: card.querySelector("#v45-pri-prov")?.value,
            baseUrl: card.querySelector("#v45-pri-url")?.value?.trim(),
            token: card.querySelector("#v45-pri-tok")?.value?.trim(),
          }),
        });
        if (!res.ok) throw new Error(res.error);
        mountProxyRoutesCard();
      } catch (e) { if (msg) msg.textContent = "❌ " + trMsg(e.message); }
    });
    card.querySelectorAll(".v45-pr-del").forEach((b) => b.addEventListener("click", async () => {
      try { await fetchJson("/api/v45/proxy-routes/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id }) }); mountProxyRoutesCard(); }
      catch (e) { if (msg) msg.textContent = "❌ " + trMsg(e.message); }
    }));
  }

  // ── 3. Synthetic Endpoint & API Watchdog (Stats Card) ─────────────────────
  async function mountWatchdogCard() {
    const grid = document.getElementById("stats-grid");
    if (!grid) return;
    let card = document.getElementById("v45-watchdog-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "stats-chart-card";
      card.id = "v45-watchdog-card";
      grid.appendChild(card);
    }
    let data = { watchdogs: [] };
    try { data = await fetchJson("/api/v45/watchdogs"); } catch (_) {}
    const rows = (data.watchdogs || []).map((w) => {
      const spark = (w.history || []).slice(-12).map((h) =>
        `<span title="${h.ms}ms (${h.status})" style="display:inline-block;width:5px;height:${Math.max(4, Math.min(18, Math.round((h.ms || 10) / 25)))}px;border-radius:2px;background:${h.ok ? "#22c55e" : "#ef4444"}"></span>`
      ).join("");
      const st = w.lastOk === true
        ? `<span class="badge ok">✓ ${w.lastStatus} · ${w.lastLatencyMs}ms</span>`
        : (w.lastOk === false ? `<span class="badge" style="background:rgba(239,68,68,.18);color:#f87171">✕ ${esc(w.lastError || w.lastStatus)}</span>` : `<span class="badge">•</span>`);
      return `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 8px;border:1px solid var(--border);border-radius:8px;font-size:12px">
        <div style="min-width:0;flex:1">
          <b>${esc(w.name)}</b> <span class="hint">${esc(w.url)}</span>
          ${w.keyword ? `<span class="badge" style="margin-left:4px">kw:${esc(w.keyword)}</span>` : ""}
          ${w.jsonPath ? `<span class="badge" style="margin-left:4px">json:${esc(w.jsonPath)}</span>` : ""}
        </div>
        <div style="display:flex;gap:4px;align-items:flex-end">${spark}</div>
        <div style="display:flex;gap:5px;align-items:center">${st}
          <button type="button" class="btn xs danger v45-wd-del" data-id="${esc(w.id)}">✕</button>
        </div>
      </div>`;
    }).join("");

    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🩺 ${esc(t("v45WatchdogTitle", "Synthetic Endpoint & API Watchdog"))}</h3>
        <button type="button" class="btn xs" id="v45-wd-run">▶ ${esc(t("v45RunChecksBtn", "Run Checks"))}</button>
      </div>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v45-wd-name" type="text" placeholder="Home Assistant / Grafana" style="flex:1;min-width:120px" />
        <input id="v45-wd-url" type="text" placeholder="http://192.168.0.50:8123/api/" style="flex:1.4;min-width:160px" />
        <input id="v45-wd-status" type="number" value="200" style="width:62px" title="Expected HTTP Status" />
        <input id="v45-wd-kw" type="text" placeholder="${esc(t("v45WdKwPh", "Keyword (opt)"))}" style="width:110px" />
        <input id="v45-wd-json" type="text" placeholder="json.key=ok" style="width:105px" />
        <button type="button" class="btn xs primary" id="v45-wd-add">＋</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:5px;max-height:240px;overflow:auto">${rows || `<div class="hint">${esc(t("v45WatchdogEmpty", "No synthetic HTTP/JSON watchdogs configured yet."))}</div>`}</div>
      <div id="v45-wd-msg" class="hint" style="margin-top:5px"></div>
    `;

    const msg = card.querySelector("#v45-wd-msg");
    card.querySelector("#v45-wd-add")?.addEventListener("click", async () => {
      try {
        const res = await fetchJson("/api/v45/watchdogs", {
          method: "POST", headers: adminHeaders(),
          body: JSON.stringify({
            name: card.querySelector("#v45-wd-name")?.value?.trim(),
            url: card.querySelector("#v45-wd-url")?.value?.trim(),
            expectedStatus: Number(card.querySelector("#v45-wd-status")?.value || 200),
            keyword: card.querySelector("#v45-wd-kw")?.value?.trim(),
            jsonPath: card.querySelector("#v45-wd-json")?.value?.trim(),
          }),
        });
        if (!res.ok) throw new Error(res.error);
        mountWatchdogCard();
      } catch (e) { if (msg) msg.textContent = "❌ " + trMsg(e.message); }
    });
    card.querySelector("#v45-wd-run")?.addEventListener("click", async () => {
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try { await fetchJson("/api/v45/watchdogs/run", { method: "POST", headers: adminHeaders(), body: "{}" }); mountWatchdogCard(); }
      catch (e) { if (msg) msg.textContent = "❌ " + trMsg(e.message); }
    });
    card.querySelectorAll(".v45-wd-del").forEach((b) => b.addEventListener("click", async () => {
      try { await fetchJson("/api/v45/watchdogs/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id }) }); mountWatchdogCard(); }
      catch (e) { if (msg) msg.textContent = "❌ " + trMsg(e.message); }
    }));
  }

  // ── 4. Firewall Rule & VLAN Matrix Visualizer (Audit Card) ────────────────
  async function mountFwMatrixCard() {
    const grid = document.getElementById("audit-grid");
    if (!grid) return;
    let card = document.getElementById("v45-fw-matrix-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "stats-chart-card";
      card.id = "v45-fw-matrix-card";
      grid.appendChild(card);
    }
    let data = { vlans: [], rules: [], warnings: [] };
    try { data = await fetchJson("/api/v45/fw-matrix"); } catch (_) {}
    const vlans = data.vlans || [];
    const rules = data.rules || [];
    const ruleMap = new Map();
    rules.forEach((r) => ruleMap.set(`${r.srcVlan}|||${r.dstVlan}`, r));

    const headerCells = vlans.map((v) => `<th style="padding:5px;border:1px solid var(--border);font-size:11px">${esc(v)}</th>`).join("");
    const matrixRows = vlans.map((src) => {
      const cells = vlans.map((dst) => {
        if (src === dst) return `<td style="padding:5px;border:1px solid var(--border);text-align:center;color:var(--muted);font-size:11px">—</td>`;
        const r = ruleMap.get(`${src}|||${dst}`) || ruleMap.get(`ANY|||${dst}`) || ruleMap.get(`${src}|||ANY`) || ruleMap.get("ANY|||ANY");
        if (!r) return `<td style="padding:5px;border:1px solid var(--border);text-align:center;font-size:10.5px;color:var(--muted)">·</td>`;
        const col = r.action === "allow" ? "rgba(34,197,94,.22);color:#4ade80" : (r.action === "limited" ? "rgba(245,158,11,.22);color:#fbbf24" : "rgba(239,68,68,.20);color:#f87171");
        return `<td title="${esc(r.ports || "")} ${esc(r.note || "")}" style="padding:5px;border:1px solid var(--border);text-align:center;font-size:10.5px;font-weight:700;background:${col}">${esc(r.action.toUpperCase())}${r.ports && r.ports !== "ANY" && r.ports !== "ALL" ? `<div style="font-weight:400;font-size:9.5px">${esc(r.ports)}</div>` : ""}</td>`;
      }).join("");
      return `<tr><th style="padding:5px;border:1px solid var(--border);text-align:left;font-size:11px">${esc(src)}</th>${cells}</tr>`;
    }).join("");

    const warnHtml = (data.warnings || []).length
      ? `<div style="margin-bottom:8px;padding:7px 10px;border:1px solid #ef4444;border-radius:8px;background:rgba(239,68,68,.12);color:#fca5a5;font-size:11.5px">⚠️ ${(data.warnings || []).map(esc).join(" · ")}</div>`
      : "";
    const ruleList = rules.map((r) => `
      <div style="display:flex;justify-content:space-between;align-items:center;font-size:11.5px;padding:4px 7px;border:1px solid var(--border);border-radius:6px">
        <span><b>${esc(r.srcVlan)}</b> → <b>${esc(r.dstVlan)}</b> · <span class="badge">${esc(r.action.toUpperCase())}</span> ${esc(r.ports || "")} <span class="hint">${esc(r.note || "")}</span></span>
        <button type="button" class="btn xs danger v45-fw-del" data-id="${esc(r.id)}">✕</button>
      </div>`).join("");

    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🧱 ${esc(t("v45FwMatrixTitle", "Firewall Rule & VLAN Matrix"))}</h3>
        <button type="button" class="btn xs" id="v45-fw-seed">⚡ ${esc(t("v45FwSeedBtn", "Auto-Seed VLANs"))}</button>
      </div>
      ${warnHtml}
      <div style="overflow:auto;margin-bottom:8px">
        <table style="width:100%;border-collapse:collapse"><thead><tr><th style="padding:5px;border:1px solid var(--border);font-size:10.5px;color:var(--muted)">SRC ↓ / DST →</th>${headerCells}</tr></thead><tbody>${matrixRows}</tbody></table>
      </div>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v45-fw-src" type="text" placeholder="Source VLAN / ANY" style="flex:1;min-width:110px" />
        <input id="v45-fw-dst" type="text" placeholder="Dest VLAN / ANY" style="flex:1;min-width:110px" />
        <select id="v45-fw-act" class="btn xs"><option value="allow">ALLOW</option><option value="limited">LIMITED</option><option value="block">BLOCK</option></select>
        <input id="v45-fw-ports" type="text" placeholder="TCP 443 / ANY" style="width:110px" />
        <button type="button" class="btn xs primary" id="v45-fw-add">＋</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:4px;max-height:150px;overflow:auto">${ruleList || `<div class="hint">${esc(t("v45FwEmpty", "No inter-VLAN rules defined yet. Click Auto-Seed VLANs or add a rule above."))}</div>`}</div>
      <div id="v45-fw-msg" class="hint" style="margin-top:4px"></div>
    `;

    const msg = card.querySelector("#v45-fw-msg");
    card.querySelector("#v45-fw-seed")?.addEventListener("click", async () => {
      try { await fetchJson("/api/v45/fw-matrix/seed", { method: "POST", headers: adminHeaders(), body: "{}" }); mountFwMatrixCard(); }
      catch (e) { if (msg) msg.textContent = "❌ " + trMsg(e.message); }
    });
    card.querySelector("#v45-fw-add")?.addEventListener("click", async () => {
      try {
        const res = await fetchJson("/api/v45/fw-matrix", {
          method: "POST", headers: adminHeaders(),
          body: JSON.stringify({
            srcVlan: card.querySelector("#v45-fw-src")?.value?.trim(),
            dstVlan: card.querySelector("#v45-fw-dst")?.value?.trim(),
            action: card.querySelector("#v45-fw-act")?.value,
            ports: card.querySelector("#v45-fw-ports")?.value?.trim(),
          }),
        });
        if (!res.ok) throw new Error(res.error);
        mountFwMatrixCard();
      } catch (e) { if (msg) msg.textContent = "❌ " + trMsg(e.message); }
    });
    card.querySelectorAll(".v45-fw-del").forEach((b) => b.addEventListener("click", async () => {
      try { await fetchJson("/api/v45/fw-matrix/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id }) }); mountFwMatrixCard(); }
      catch (e) { if (msg) msg.textContent = "❌ " + trMsg(e.message); }
    }));
  }

  // ── 5. Physical Patch-Panel & Wall-Jack Cable Book (Tools -> QR & Cable Print Studio)
  async function mountCableBookCard() {
    const grid = document.getElementById("v47-studio-cable-book-host");
    if (!grid) return;
    let card = document.getElementById("v45-cable-book-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.style.margin = "0";
      card.id = "v45-cable-book-card";
      grid.appendChild(card);
    }
    let data = { entries: [] };
    try { data = await fetchJson("/api/v45/cable-book"); } catch (_) {}
    const rows = (data.entries || []).map((e) => `
      <tr>
        <td style="padding:5px;border-bottom:1px solid var(--border)"><b>${esc(e.wallJack)}</b> <span class="hint">${esc(e.room)}</span></td>
        <td style="padding:5px;border-bottom:1px solid var(--border);font-family:ui-monospace,Consolas,monospace;font-size:11px">${esc(e.patchPanel)} / ${esc(e.patchPort)}</td>
        <td style="padding:5px;border-bottom:1px solid var(--border);font-family:ui-monospace,Consolas,monospace;font-size:11px">${esc(e.switchName)} ${esc(e.switchPort)}</td>
        <td style="padding:5px;border-bottom:1px solid var(--border)">${esc(e.deviceLabel || "—")} <span class="badge">${esc(e.cableType)}</span></td>
        <td style="padding:5px;border-bottom:1px solid var(--border);text-align:right"><button type="button" class="btn xs danger v45-cb-del" data-id="${esc(e.id)}">✕</button></td>
      </tr>`).join("");

    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🔌 ${esc(t("v45CableBookTitle", "Patch-Panel & Wall-Jack Cable Book"))}</h3>
        <a href="/api/v45/cable-book/labels?lang=${encodeURIComponent(window.LanMapI18n?.getLang?.() || "en")}" target="_blank" class="btn xs" style="text-decoration:none">🖨️ ${esc(t("v45PrintLabelsBtn", "Print Labels"))}</a>
      </div>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v45-cb-jack" type="text" placeholder="Wall Jack (LR-01)" style="width:110px" />
        <input id="v45-cb-room" type="text" placeholder="${esc(t("v47RoomLbl", "Room"))}" style="width:90px" />
        <input id="v45-cb-pp" type="text" placeholder="PP-01 / P04" style="width:100px" />
        <input id="v45-cb-sw" type="text" placeholder="Switch / Gi1/0/4" style="flex:1;min-width:120px" />
        <input id="v45-cb-dev" type="text" placeholder="${esc(t("v47DeviceLbl", "Device"))}" style="width:110px" />
        <select id="v45-cb-type" class="btn xs"><option>Cat6A</option><option>Cat6</option><option>SFP+ DAC</option><option>OM4 Fiber</option></select>
        <button type="button" class="btn xs primary" id="v45-cb-add">＋</button>
      </div>
      <div style="overflow:auto;max-height:220px">
        <table style="width:100%;border-collapse:collapse;font-size:11.5px">
          <thead><tr style="color:var(--muted);text-align:left"><th style="padding:4px">${esc(t("v47WallJackLbl", "Wall Jack"))}</th><th style="padding:4px">${esc(t("v47PatchPanelLbl", "Patch Panel"))}</th><th style="padding:4px">${esc(t("v47SwitchPortLbl", "Switch Port"))}</th><th style="padding:4px">${esc(t("v47DeviceLbl", "Device"))}</th><th></th></tr></thead>
          <tbody>${rows || `<tr><td colspan="5" class="hint" style="padding:8px">${esc(t("v45CableBookEmpty", "No physical cable traces recorded yet."))}</td></tr>`}</tbody>
        </table>
      </div>
      <div id="v45-cb-msg" class="hint" style="margin-top:4px"></div>
    `;

    const msg = card.querySelector("#v45-cb-msg");
    card.querySelector("#v45-cb-add")?.addEventListener("click", async () => {
      try {
        const ppRaw = (card.querySelector("#v45-cb-pp")?.value || "").trim();
        const [pp, pport] = ppRaw.includes("/") ? ppRaw.split("/").map((s) => s.trim()) : ["PP-01", ppRaw];
        const swRaw = (card.querySelector("#v45-cb-sw")?.value || "").trim();
        const [sw, swp] = swRaw.includes("/") ? swRaw.split("/").map((s) => s.trim()) : [swRaw, ""];
        const res = await fetchJson("/api/v45/cable-book", {
          method: "POST", headers: adminHeaders(),
          body: JSON.stringify({
            wallJack: card.querySelector("#v45-cb-jack")?.value?.trim(),
            room: card.querySelector("#v45-cb-room")?.value?.trim(),
            patchPanel: pp, patchPort: pport, switchName: sw, switchPort: swp,
            deviceLabel: card.querySelector("#v45-cb-dev")?.value?.trim(),
            cableType: card.querySelector("#v45-cb-type")?.value || "Cat6A",
          }),
        });
        if (!res.ok) throw new Error(res.error);
        mountCableBookCard();
      } catch (e) { if (msg) msg.textContent = "❌ " + trMsg(e.message); }
    });
    card.querySelectorAll(".v45-cb-del").forEach((b) => b.addEventListener("click", async () => {
      try { await fetchJson("/api/v45/cable-book/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id }) }); mountCableBookCard(); }
      catch (e) { if (msg) msg.textContent = "❌ " + trMsg(e.message); }
    }));
  }

  // ── 6. Smart Power-Off / Graceful Shutdown Sequencer (Settings Automation) ─
  async function mountShutdownSeqCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v45-shutdown-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v45-shutdown-card";
      card.dataset.v26Cat = "automation";
      grid.appendChild(card);
    }
    let data = { sequences: [] };
    try { data = await fetchJson("/api/v45/shutdown-seqs"); } catch (_) {}
    const rows = (data.sequences || []).map((s) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:7px 9px;border:1px solid var(--border);border-radius:8px;font-size:12px">
        <div><b>🔋 ${esc(s.name)}</b> <span class="badge">&lt; ${esc(s.upsThresholdPct)}% UPS</span>
          <div class="hint" style="font-size:11px">${(s.steps || []).map((x) => esc(`${x.label} (${x.method})`)).join(" → ")}</div>
        </div>
        <div style="display:flex;gap:5px">
          <button type="button" class="btn xs v45-sd-dry" data-id="${esc(s.id)}">🧪 ${esc(t("v45DryRunBtn", "Dry-Run"))}</button>
          <button type="button" class="btn xs danger v45-sd-live" data-id="${esc(s.id)}" data-name="${esc(s.name)}">⏻</button>
          <button type="button" class="btn xs danger v45-sd-del" data-id="${esc(s.id)}">✕</button>
        </div>
      </div>`).join("");

    card.innerHTML = `
      <div class="settings-card-head">
        <h2>🔋 ${esc(t("v45ShutdownTitle", "Graceful Shutdown Sequencer (UPS Playbook)"))}</h2>
      </div>
      <p class="hint">${esc(t("v45ShutdownHint", "Order dependency power-off steps (e.g. Proxmox VMs → TrueNAS → Core Switches) for UPS low-battery events. Test safely with Dry-Run before executing live."))}</p>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v45-sd-name" type="text" placeholder="UPS Critical Shutdown" style="flex:1;min-width:150px" />
        <input id="v45-sd-pct" type="number" min="5" max="90" value="20" style="width:68px" title="UPS Threshold %" />
        <input id="v45-sd-hosts" type="text" placeholder="192.168.0.10, 192.168.0.20 (ordered hosts)" style="flex:1.5;min-width:190px" />
        <button type="button" class="btn xs primary" id="v45-sd-add">＋ ${esc(t("v24SaveBtn", "Save"))}</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:6px">${rows || `<div class="hint">${esc(t("v45ShutdownEmpty", "No graceful shutdown playbooks saved yet."))}</div>`}</div>
      <pre id="v45-sd-out" class="hint" style="margin-top:6px;white-space:pre-wrap;font-size:11px"></pre>
    `;

    const out = card.querySelector("#v45-sd-out");
    card.querySelector("#v45-sd-add")?.addEventListener("click", async () => {
      try {
        const hosts = (card.querySelector("#v45-sd-hosts")?.value || "").split(",").map((s) => s.trim()).filter(Boolean);
        const steps = hosts.map((h, i) => ({ label: h, method: "ssh", host: h, delaySec: i === 0 ? 0 : 10, command: "sudo shutdown -h now" }));
        const res = await fetchJson("/api/v45/shutdown-seqs", {
          method: "POST", headers: adminHeaders(),
          body: JSON.stringify({
            name: card.querySelector("#v45-sd-name")?.value?.trim(),
            upsThresholdPct: Number(card.querySelector("#v45-sd-pct")?.value || 20),
            steps,
          }),
        });
        if (!res.ok) throw new Error(res.error);
        mountShutdownSeqCard();
      } catch (e) { if (out) out.textContent = "❌ " + trMsg(e.message); }
    });
    card.querySelectorAll(".v45-sd-dry").forEach((b) => b.addEventListener("click", async () => {
      try {
        const res = await fetchJson("/api/v45/shutdown-seqs/run", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id, dryRun: true }) });
        if (out) out.textContent = (res.steps || []).map((s) => `#${s.step} [${s.status}] ${s.detail}`).join("\n");
      } catch (e) { if (out) out.textContent = "❌ " + trMsg(e.message); }
    }));
    card.querySelectorAll(".v45-sd-live").forEach((b) => b.addEventListener("click", async () => {
      if (!confirm(`Execute LIVE shutdown sequence "${b.dataset.name}"?`)) return;
      try {
        const res = await fetchJson("/api/v45/shutdown-seqs/run", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id, dryRun: false }) });
        if (out) out.textContent = (res.steps || []).map((s) => `#${s.step} [${s.status}] ${s.label}: ${s.detail}`).join("\n");
      } catch (e) { if (out) out.textContent = "❌ " + trMsg(e.message); }
    }));
    card.querySelectorAll(".v45-sd-del").forEach((b) => b.addEventListener("click", async () => {
      try { await fetchJson("/api/v45/shutdown-seqs/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id }) }); mountShutdownSeqCard(); }
      catch (e) { if (out) out.textContent = "❌ " + trMsg(e.message); }
    }));
  }

  function refreshAll() {
    mountAiSettingsCard();
    mountShutdownSeqCard();
    mountProxyRoutesCard();
    mountWatchdogCard();
    mountFwMatrixCard();
    mountCableBookCard();
  }

  window.LanMapV45 = { openAiCopilotModal, mountCableBookCard, refreshAll, refreshLanguage: refreshAll };

  function boot() {
    setTimeout(refreshAll, 500);
    document.getElementById("tab-settings")?.addEventListener("click", () => { mountAiSettingsCard(); mountShutdownSeqCard(); });
    document.getElementById("tab-stats")?.addEventListener("click", () => { mountProxyRoutesCard(); mountWatchdogCard(); });
    document.getElementById("tab-audit")?.addEventListener("click", () => { mountFwMatrixCard(); });
    document.getElementById("tab-tools")?.addEventListener("click", () => setTimeout(mountCableBookCard, 120));
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();;

/* === lannoc-v46.js === */
/* LAN NOC v4.6 — Phase 5 Detection, Fleet & Multi-Site Intelligence UI
 * 1. Canary / Honeypot Port Trap (Audit)
 * 2. Firmware & CVE Vulnerability Radar (Audit)
 * 3. Change-Request / Maintenance Ticket Log (Audit)
 * 4. Multi-Site Hub-and-Spoke Federation (Stats)
 * 5. RTSP / ONVIF Camera & NVR Live Wall (Stats)
 * 6. SMART Disk, NVMe Wear & RAID Health (Stats)
 * 7. Bandwidth Blame-O-Meter (Stats)
 * 8. Interactive IPv6 Prefix & SLAAC Visualizer (Stats)
 * 9. Latency & Game-Server / Cloud-Region Ping Matrix (Stats)
 * 10. Interactive PoE Budget & Switch Thermal Planner (Stats)
 */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const trMsg = (s) => (window.LanMapI18n?.translateMsg?.(String(s || "")) || String(s || ""));
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function adminHeaders() {
    const h = { "Content-Type": "application/json" };
    try {
      const tok = (sessionStorage.getItem("lanmap_auth_token_v1") || localStorage.getItem("lanmap_admin_token_v1")) || sessionStorage.getItem("lanmap_admin_token");
      if (tok) h["X-LanMap-Token"] = tok;
    } catch (_) {}
    return h;
  }

  async function fetchJson(url, opts) {
    const r = await fetch(url, opts);
    const txt = await r.text();
    let j = null;
    try { j = txt ? JSON.parse(txt) : {}; } catch (_) {}
    if (!r.ok) throw new Error((j && (j.error || j.message)) || `HTTP ${r.status}`);
    return j || {};
  }

  function ensureCard(gridId, cardId) {
    const grid = document.getElementById(gridId);
    if (!grid) return null;
    let card = document.getElementById(cardId);
    if (!card) {
      card = document.createElement("div");
      card.className = "stats-chart-card";
      card.id = cardId;
      grid.appendChild(card);
    }
    return card;
  }

  // ── 1. Canary / Honeypot Port Trap (Audit) ────────────────────────────────
  async function mountCanaryCard() {
    const card = ensureCard("audit-grid", "v46-canary-card");
    if (!card) return;
    let d = { enabled: false, running: false, ports: [2323, 4450, 6379], boundPorts: [], hits: [] };
    try { d = await fetchJson("/api/v46/canary"); } catch (_) {}
    const hitsHtml = (d.hits || []).slice(0, 15).map((h) => `
      <div style="display:flex;justify-content:space-between;align-items:center;padding:5px 8px;border:1px solid rgba(239,68,68,.45);border-radius:7px;background:rgba(239,68,68,.10);font-size:11.5px">
        <span>🚨 <b>${esc(h.nodeLabel || h.sourceIp)}</b> (${esc(h.sourceIp)}) → :<b>${esc(h.port)}</b></span>
        <span class="hint">${esc((window.LanMapI18n?.formatTs?.(h.ts, { seconds: true }) ?? (h.ts || "").replace("T", " ").slice(0, 19)))}</span>
      </div>`).join("");
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🍯 ${esc(t("v46CanaryTitle", "Canary / Honeypot Port Trap"))}</h3>
        <div style="display:flex;gap:5px;align-items:center">
          <span class="badge ${d.running ? "ok" : ""}">${d.running ? `ACTIVE (${(d.boundPorts || []).join(",")})` : "OFF"}</span>
          <button type="button" class="btn xs" id="v46-can-clear">🧹</button>
        </div>
      </div>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v46-can-ports" type="text" value="${esc((d.ports || []).join(", "))}" placeholder="2323, 4450, 6379" style="flex:1;min-width:140px" />
        <button type="button" class="btn xs ${d.running ? "danger" : "primary"}" id="v46-can-toggle">${d.running ? `⏹ ${esc(t("v46StopBtn", "Stop"))}` : `▶ ${esc(t("v46ArmBtn", "Arm Trap"))}`}</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:4px;max-height:170px;overflow:auto">${hitsHtml || `<div class="hint">${esc(t("v46CanaryEmpty", "No intrusion tripwire hits recorded. Arm decoy ports above to detect LAN port scanners."))}</div>`}</div>
      <div id="v46-can-msg" class="hint" style="margin-top:4px"></div>
    `;
    const msg = card.querySelector("#v46-can-msg");
    card.querySelector("#v46-can-toggle")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v46/canary/config", {
          method: "POST", headers: adminHeaders(),
          body: JSON.stringify({ enabled: !d.running, ports: card.querySelector("#v46-can-ports")?.value || "2323,4450" }),
        });
        mountCanaryCard();
      } catch (e) { if (msg) msg.textContent = "❌ " + trMsg(e.message); }
    });
    card.querySelector("#v46-can-clear")?.addEventListener("click", async () => {
      try { await fetchJson("/api/v46/canary/clear", { method: "POST", headers: adminHeaders(), body: "{}" }); mountCanaryCard(); }
      catch (e) { if (msg) msg.textContent = "❌ " + trMsg(e.message); }
    });
  }

  // ── 2. Firmware & CVE Vulnerability Radar (Audit) ─────────────────────────
  async function mountCveCard() {
    const card = ensureCard("audit-grid", "v46-cve-card");
    if (!card) return;
    let d = { findings: [], total: 0, critical: 0, high: 0 };
    try { d = await fetchJson("/api/v46/cve-radar"); } catch (_) {}
    const rows = (d.findings || []).slice(0, 20).map((f) => {
      const col = f.severity === "CRITICAL" ? "rgba(239,68,68,.22);color:#f87171" : (f.severity === "HIGH" ? "rgba(245,158,11,.22);color:#fbbf24" : "rgba(56,189,248,.16);color:#38bdf8");
      return `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 8px;border:1px solid var(--border);border-radius:8px;font-size:11.5px">
        <div style="min-width:0;flex:1">
          <span class="badge" style="background:${col}">${esc(f.severity)}</span> <b>${esc(f.cve)}</b> · ${esc(f.nodeLabel)} <span class="hint">(${esc(f.ip)})</span>
          <div class="hint" style="font-size:11px">${esc(f.title)} — ${esc(f.advice)}</div>
        </div>
        <a href="${esc(f.url)}" target="_blank" rel="noopener" class="btn xs" style="text-decoration:none">🔗</a>
      </div>`;
    }).join("");
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🛡️ ${esc(t("v46CveTitle", "Firmware & CVE Vulnerability Radar"))}</h3>
        <div style="display:flex;gap:5px;align-items:center">
          <span class="badge">${d.critical || 0} CRIT · ${d.high || 0} HIGH</span>
          <button type="button" class="btn xs" id="v46-cve-ref">🔄</button>
        </div>
      </div>
      <div style="display:flex;flex-direction:column;gap:5px;max-height:240px;overflow:auto">${rows || `<div class="hint">${esc(t("v46CveEmpty", "No known vendor/port advisories matched current topology devices."))}</div>`}</div>
    `;
    card.querySelector("#v46-cve-ref")?.addEventListener("click", mountCveCard);
  }

  // ── 3. Change-Request / Maintenance Ticket Log (Audit) ────────────────────
  async function mountChangesCard() {
    const card = ensureCard("audit-grid", "v46-changes-card");
    if (!card) return;
    let d = { changes: [] };
    try { d = await fetchJson("/api/v46/changes"); } catch (_) {}
    const rows = (d.changes || []).slice(0, 20).map((c) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:5px 8px;border:1px solid var(--border);border-radius:7px;font-size:11.5px">
        <div style="min-width:0;flex:1">
          <b>${esc(c.id)}</b> · ${esc(c.title)} <span class="badge">${esc(c.status)}</span> <span class="hint">${esc(c.device)}</span>
          <div class="hint" style="font-size:10.5px">${esc(c.category)} · snap #${esc(c.snapshotHash)} (${esc(c.snapshotNodes)} nodes) · ${esc((window.LanMapI18n?.formatTs?.(c.ts) ?? (c.ts || "").slice(0, 16).replace("T", " ")))}</div>
        </div>
        <button type="button" class="btn xs danger v46-chg-del" data-id="${esc(c.id)}">✕</button>
      </div>`).join("");
    card.innerHTML = `
      <div class="settings-card-head"><h3>📋 ${esc(t("v46ChangesTitle", "Change-Request / ITIL Log"))}</h3></div>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v46-chg-title" type="text" placeholder="Upgraded Core-SW1 FW / Swapped SFP+ DAC" style="flex:1.5;min-width:160px" />
        <input id="v46-chg-dev" type="text" placeholder="${esc(t("v47DeviceLbl", "Device"))}" style="width:105px" />
        <select id="v46-chg-st" class="btn xs"><option value="Completed">${esc(t("v47StCompleted", "Completed"))}</option><option value="Planned">${esc(t("v47StPlanned", "Planned"))}</option><option value="In Progress">${esc(t("v47StInProgress", "In Progress"))}</option><option value="Rolled Back">${esc(t("v47StRolledBack", "Rolled Back"))}</option></select>
        <button type="button" class="btn xs primary" id="v46-chg-add">＋</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:4px;max-height:200px;overflow:auto">${rows || `<div class="hint">${esc(t("v46ChangesEmpty", "No change tickets logged yet."))}</div>`}</div>
    `;
    card.querySelector("#v46-chg-add")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v46/changes", {
          method: "POST", headers: adminHeaders(),
          body: JSON.stringify({
            title: card.querySelector("#v46-chg-title")?.value?.trim(),
            device: card.querySelector("#v46-chg-dev")?.value?.trim(),
            status: card.querySelector("#v46-chg-st")?.value || "Completed",
          }),
        });
        mountChangesCard();
      } catch (_) {}
    });
    card.querySelectorAll(".v46-chg-del").forEach((b) => b.addEventListener("click", async () => {
      try { await fetchJson("/api/v46/changes/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id }) }); mountChangesCard(); } catch (_) {}
    }));
  }

  // ── 4. Multi-Site Hub-and-Spoke Federation (Stats) ────────────────────────
  async function mountFederationCard() {
    const card = ensureCard("stats-grid", "v46-fed-card");
    if (!card) return;
    let d = { sites: [] };
    try { d = await fetchJson("/api/v46/federation/sites"); } catch (_) {}
    const rows = (d.sites || []).map((s) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 8px;border:1px solid var(--border);border-radius:8px;font-size:12px">
        <div style="min-width:0;flex:1">
          <b>🌍 ${esc(s.name)}</b> <a href="${esc(s.url)}" target="_blank" rel="noopener" class="hint">${esc(s.url)}</a>
          <div class="hint" style="font-size:11px">${s.online ? `✓ v${esc(s.version)} · ${s.devicesTotal || 0} devices (${s.devicesOffline || 0} offline) · ${s.latencyMs}ms` : (s.lastError ? `✕ ${esc(s.lastError)}` : "Not polled yet")}</div>
        </div>
        <button type="button" class="btn xs danger v46-fed-del" data-id="${esc(s.id)}">✕</button>
      </div>`).join("");
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🌍 ${esc(t("v46FedTitle", "Multi-Site Federation (NOC of NOCs)"))}</h3>
        <button type="button" class="btn xs" id="v46-fed-poll">🔄 ${esc(t("v46PollAllBtn", "Poll Sites"))}</button>
      </div>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v46-fed-name" type="text" placeholder="Office / Parents' House" style="flex:1;min-width:120px" />
        <input id="v46-fed-url" type="text" placeholder="http://10.8.0.2:8765" style="flex:1.2;min-width:140px" />
        <input id="v46-fed-key" type="password" placeholder="API Key (opt)" style="width:110px" />
        <button type="button" class="btn xs primary" id="v46-fed-add">＋</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:5px;max-height:200px;overflow:auto">${rows || `<div class="hint">${esc(t("v46FedEmpty", "No remote LAN NOC sites linked yet."))}</div>`}</div>
    `;
    card.querySelector("#v46-fed-add")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v46/federation/sites", {
          method: "POST", headers: adminHeaders(),
          body: JSON.stringify({
            name: card.querySelector("#v46-fed-name")?.value?.trim(),
            url: card.querySelector("#v46-fed-url")?.value?.trim(),
            apiKey: card.querySelector("#v46-fed-key")?.value?.trim(),
          }),
        });
        mountFederationCard();
      } catch (_) {}
    });
    card.querySelector("#v46-fed-poll")?.addEventListener("click", async () => {
      try { await fetchJson("/api/v46/federation/poll", { method: "POST", headers: adminHeaders(), body: "{}" }); mountFederationCard(); } catch (_) {}
    });
    card.querySelectorAll(".v46-fed-del").forEach((b) => b.addEventListener("click", async () => {
      try { await fetchJson("/api/v46/federation/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id }) }); mountFederationCard(); } catch (_) {}
    }));
  }

  // ── 5. RTSP / ONVIF Camera & NVR Live Thumbnail Wall (Stats) ──────────────
  async function mountCamerasCard() {
    const card = ensureCard("stats-grid", "v46-cameras-card");
    if (!card) return;
    let d = { cameras: [] };
    try { d = await fetchJson("/api/v46/cameras"); } catch (_) {}
    const ts = Date.now();
    const tiles = (d.cameras || []).map((c) => `
      <div style="border:1px solid var(--border);border-radius:8px;overflow:hidden;background:var(--surface,#0b1120)">
        ${c.snapshotUrl ? `<img src="/api/v46/cameras/snapshot?id=${encodeURIComponent(c.id)}&t=${ts}" alt="${esc(c.name)}" style="width:100%;height:96px;object-fit:cover;display:block;background:#090d16" onerror="this.style.display='none'" />` : `<div style="height:64px;display:flex;align-items:center;justify-content:center;font-size:22px;color:var(--muted)">📹</div>`}
        <div style="padding:6px 8px;display:flex;justify-content:space-between;align-items:center;font-size:11.5px">
          <div style="min-width:0"><b>${esc(c.name)}</b> <span class="hint">${esc(c.ip)}</span></div>
          <button type="button" class="btn xs danger v46-cam-del" data-id="${esc(c.id)}">✕</button>
        </div>
      </div>`).join("");
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>📹 ${esc(t("v46CamerasTitle", "RTSP / ONVIF Camera & NVR Wall"))}</h3>
        <button type="button" class="btn xs" id="v46-cam-disc">🔍 ${esc(t("v46AutoDiscoverBtn", "Auto-Discover"))}</button>
      </div>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v46-cam-name" type="text" placeholder="Front Door / Frigate" style="flex:1;min-width:110px" />
        <input id="v46-cam-ip" type="text" placeholder="192.168.0.80" style="width:110px" />
        <input id="v46-cam-snap" type="text" placeholder="http://nvr/api/cam/latest.jpg (opt)" style="flex:1.4;min-width:150px" />
        <button type="button" class="btn xs primary" id="v46-cam-add">＋</button>
      </div>
      <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(160px,1fr));gap:8px;max-height:240px;overflow:auto">${tiles || `<div class="hint">${esc(t("v46CamerasEmpty", "No cameras/NVRs added yet. Click Auto-Discover to scan topology for :554 cameras."))}</div>`}</div>
    `;
    card.querySelector("#v46-cam-add")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v46/cameras", {
          method: "POST", headers: adminHeaders(),
          body: JSON.stringify({
            name: card.querySelector("#v46-cam-name")?.value?.trim(),
            ip: card.querySelector("#v46-cam-ip")?.value?.trim(),
            snapshotUrl: card.querySelector("#v46-cam-snap")?.value?.trim(),
          }),
        });
        mountCamerasCard();
      } catch (_) {}
    });
    card.querySelector("#v46-cam-disc")?.addEventListener("click", async () => {
      try { await fetchJson("/api/v46/cameras/discover", { method: "POST", headers: adminHeaders(), body: "{}" }); mountCamerasCard(); } catch (_) {}
    });
    card.querySelectorAll(".v46-cam-del").forEach((b) => b.addEventListener("click", async () => {
      try { await fetchJson("/api/v46/cameras/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id }) }); mountCamerasCard(); } catch (_) {}
    }));
  }

  // ── 6. SMART Disk, NVMe Wear & RAID Health Tracker (Stats) ────────────────
  async function mountSmartCard() {
    const card = ensureCard("stats-grid", "v46-smart-card");
    if (!card) return;
    let d = { disks: [], warnings: 0 };
    try { d = await fetchJson("/api/v46/smart"); } catch (_) {}
    const rows = (d.disks || []).map((x) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 8px;border:1px solid ${x.warning ? "rgba(239,68,68,.5)" : "var(--border)"};border-radius:8px;font-size:11.5px">
        <div style="min-width:0;flex:1">
          <b>${esc(x.host)}</b> · <code>${esc(x.device)}</code> <span class="badge ${x.warning ? "" : "ok"}">${esc(x.raidStatus)}</span>
          <div class="hint" style="font-size:11px">🌡 ${x.tempC}°C · Wear ${x.wearPct}% · Realloc ${x.reallocated} · ${x.powerOnHours}h</div>
        </div>
        <button type="button" class="btn xs danger v46-sm-del" data-id="${esc(x.id)}">✕</button>
      </div>`).join("");
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>💾 ${esc(t("v46SmartTitle", "SMART Disk, NVMe Wear & RAID Health"))}</h3>
        <span class="badge">${d.warnings || 0} warn</span>
      </div>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v46-sm-host" type="text" placeholder="TrueNAS / PVE1" style="flex:1;min-width:100px" />
        <input id="v46-sm-dev" type="text" placeholder="/dev/nvme0n1" style="width:105px" />
        <input id="v46-sm-temp" type="number" value="38" style="width:55px" title="Temp °C" />
        <input id="v46-sm-wear" type="number" value="5" style="width:55px" title="NVMe Wear %" />
        <select id="v46-sm-raid" class="btn xs"><option>ONLINE</option><option>DEGRADED</option><option>FAILED</option></select>
        <button type="button" class="btn xs primary" id="v46-sm-add">＋</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:4px;max-height:200px;overflow:auto">${rows || `<div class="hint">${esc(t("v46SmartEmpty", "No SMART disks tracked yet."))}</div>`}</div>
    `;
    card.querySelector("#v46-sm-add")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v46/smart", {
          method: "POST", headers: adminHeaders(),
          body: JSON.stringify({
            host: card.querySelector("#v46-sm-host")?.value?.trim(),
            device: card.querySelector("#v46-sm-dev")?.value?.trim(),
            tempC: Number(card.querySelector("#v46-sm-temp")?.value || 36),
            wearPct: Number(card.querySelector("#v46-sm-wear")?.value || 0),
            raidStatus: card.querySelector("#v46-sm-raid")?.value || "ONLINE",
          }),
        });
        mountSmartCard();
      } catch (_) {}
    });
    card.querySelectorAll(".v46-sm-del").forEach((b) => b.addEventListener("click", async () => {
      try { await fetchJson("/api/v46/smart/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id }) }); mountSmartCard(); } catch (_) {}
    }));
  }

  // ── 7. Live Bandwidth Blame-O-Meter (Stats) ───────────────────────────────
  async function mountBlameCard() {
    const card = ensureCard("stats-grid", "v46-blame-card");
    if (!card) return;
    let d = { consumers: [], totalMbps: 0 };
    try { d = await fetchJson("/api/v46/blame-meter"); } catch (_) {}
    const rows = (d.consumers || []).map((c) => `
      <div style="font-size:11.5px">
        <div style="display:flex;justify-content:space-between"><span><b>${esc(c.label)}</b> <span class="hint">(${esc(c.ip)})</span></span><span><b>${c.mbps} Mbps</b> <span class="hint">[${esc(c.source)}]</span></span></div>
        <div style="height:6px;background:var(--surface,#0b1120);border-radius:99px;overflow:hidden;margin-top:3px"><div style="height:100%;width:${c.sharePct}%;background:linear-gradient(90deg,#38bdf8,#f97316)"></div></div>
      </div>`).join("");
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🔥 ${esc(t("v46BlameTitle", "Bandwidth Blame-O-Meter (Top Consumers)"))}</h3>
        <button type="button" class="btn xs" id="v46-blame-ref">🔄</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:7px">${rows || `<div class="hint">${esc(t("v46BlameEmpty", "Waiting for active NetFlow or router client traffic telemetry."))}</div>`}</div>
    `;
    card.querySelector("#v46-blame-ref")?.addEventListener("click", mountBlameCard);
  }

  // ── 8. Interactive IPv6 Prefix & SLAAC Visualizer (Stats) ─────────────────
  async function mountIpv6Card() {
    const card = ensureCard("stats-grid", "v46-ipv6-card");
    if (!card) return;
    let d = { ispPrefix: "", prefixRotated: false, allocations: [], hosts: [] };
    try { d = await fetchJson("/api/v46/ipv6"); } catch (_) {}
    const allocs = (d.allocations || []).map((a) => `
      <div style="display:flex;justify-content:space-between;align-items:center;padding:4px 7px;border:1px solid var(--border);border-radius:6px;font-size:11.5px">
        <span><b>${esc(a.vlan)}</b> · <code>${esc(a.subnet)}</code> <span class="badge">${esc(a.mode)}</span></span>
        <button type="button" class="btn xs danger v46-v6-del" data-id="${esc(a.id)}">✕</button>
      </div>`).join("");
    const hosts = (d.hosts || []).slice(0, 10).map((h) => `<span class="badge" title="${esc(h.ipv6)}">${esc(h.label)}: ${esc(h.mode)}</span>`).join(" ");
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🌐 ${esc(t("v46Ipv6Title", "IPv6 Prefix & SLAAC Visualizer"))}</h3>
        <span class="badge">${d.hostCount || 0} IPv6</span>
      </div>
      ${d.prefixRotated ? `<div style="margin-bottom:6px;padding:6px 8px;border:1px solid #f59e0b;border-radius:6px;background:rgba(245,158,11,.12);color:#fbbf24;font-size:11px">⚠️ ISP Prefix Rotated: ${esc(d.prevPrefix)} → ${esc(d.ispPrefix)}</div>` : ""}
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v46-v6-isp" type="text" value="${esc(d.ispPrefix || "")}" placeholder="ISP Prefix (e.g. 2001:db8:abcd::/56)" style="flex:1.4;min-width:170px" />
        <input id="v46-v6-vlan" type="text" placeholder="VLAN" style="width:75px" />
        <input id="v46-v6-sub" type="text" placeholder="::10::/64" style="width:110px" />
        <button type="button" class="btn xs primary" id="v46-v6-save">＋</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:4px;margin-bottom:6px">${allocs || `<div class="hint">${esc(t("v46Ipv6Empty", "No /64 VLAN allocations recorded yet."))}</div>`}</div>
      <div style="display:flex;gap:4px;flex-wrap:wrap">${hosts}</div>
    `;
    card.querySelector("#v46-v6-save")?.addEventListener("click", async () => {
      try {
        const sub = card.querySelector("#v46-v6-sub")?.value?.trim();
        await fetchJson("/api/v46/ipv6", {
          method: "POST", headers: adminHeaders(),
          body: JSON.stringify({
            ispPrefix: card.querySelector("#v46-v6-isp")?.value?.trim(),
            addAllocation: sub ? { vlan: card.querySelector("#v46-v6-vlan")?.value?.trim() || "LAN", subnet: sub, mode: "SLAAC + RDNSS" } : null,
          }),
        });
        mountIpv6Card();
      } catch (_) {}
    });
    card.querySelectorAll(".v46-v6-del").forEach((b) => b.addEventListener("click", async () => {
      try { await fetchJson("/api/v46/ipv6", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ deleteAllocationId: b.dataset.id }) }); mountIpv6Card(); } catch (_) {}
    }));
  }

  // ── 9. Latency & Game-Server / Cloud-Region Live Ping Matrix (Stats) ──────
  async function mountPingMatrixCard() {
    const card = ensureCard("stats-grid", "v46-ping-matrix-card");
    if (!card) return;
    let d = { targets: [] };
    try { d = await fetchJson("/api/v46/ping-matrix"); } catch (_) {}
    const tiles = (d.targets || []).map((tg) => {
      const ms = tg.avgMs;
      const bg = ms == null ? "var(--surface,#0b1120)" : (ms < 25 ? "rgba(34,197,94,.18)" : (ms < 75 ? "rgba(245,158,11,.18)" : "rgba(239,68,68,.20)"));
      return `<div style="padding:8px;border:1px solid var(--border);border-radius:8px;background:${bg};font-size:11.5px;position:relative">
        <div style="display:flex;justify-content:space-between;align-items:center"><b>${esc(tg.name)}</b><button type="button" class="btn xs danger v46-pm-del" data-id="${esc(tg.id)}" style="padding:1px 5px">✕</button></div>
        <div class="hint" style="font-size:10.5px">${esc(tg.host)} · ${esc(tg.region)}</div>
        <div style="margin-top:4px;font-weight:700;font-size:13px">${ms != null ? `${ms} ms <span class="hint" style="font-weight:400;font-size:10.5px">±${tg.jitterMs}ms · ${tg.lossPct}% loss</span>` : "—"}</div>
      </div>`;
    }).join("");
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🎮 ${esc(t("v46PingMatrixTitle", "Latency & Cloud / Game-Server Matrix"))}</h3>
        <button type="button" class="btn xs" id="v46-pm-run">▶ ${esc(t("v46PingRunBtn", "Ping All"))}</button>
      </div>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v46-pm-name" type="text" placeholder="Work VPN / Steam EU" style="flex:1;min-width:110px" />
        <input id="v46-pm-host" type="text" placeholder="1.1.1.1" style="flex:1;min-width:110px" />
        <input id="v46-pm-reg" type="text" placeholder="${esc(t("v47RegionLbl", "Region"))}" style="width:85px" />
        <button type="button" class="btn xs primary" id="v46-pm-add">＋</button>
      </div>
      <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(165px,1fr));gap:7px">${tiles}</div>
    `;
    card.querySelector("#v46-pm-add")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v46/ping-matrix", {
          method: "POST", headers: adminHeaders(),
          body: JSON.stringify({
            name: card.querySelector("#v46-pm-name")?.value?.trim(),
            host: card.querySelector("#v46-pm-host")?.value?.trim(),
            region: card.querySelector("#v46-pm-reg")?.value?.trim() || "Custom",
          }),
        });
        mountPingMatrixCard();
      } catch (_) {}
    });
    card.querySelector("#v46-pm-run")?.addEventListener("click", async () => {
      try { await fetchJson("/api/v46/ping-matrix/run", { method: "POST", headers: adminHeaders(), body: "{}" }); mountPingMatrixCard(); } catch (_) {}
    });
    card.querySelectorAll(".v46-pm-del").forEach((b) => b.addEventListener("click", async () => {
      try { await fetchJson("/api/v46/ping-matrix/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id }) }); mountPingMatrixCard(); } catch (_) {}
    }));
  }

  // ── 10. Interactive PoE Budget & Switch Thermal Planner (Stats) ───────────
  async function mountPoeCard() {
    const card = ensureCard("stats-grid", "v46-poe-card");
    if (!card) return;
    let d = { switches: [] };
    try { d = await fetchJson("/api/v46/poe-planner"); } catch (_) {}
    const swHtml = (d.switches || []).map((sw) => {
      const devs = (sw.devices || []).map((pd) => `<span class="badge">${esc(pd.name)} (${pd.watts}W) <a href="#" class="v46-poe-ddel" data-sw="${esc(sw.id)}" data-dev="${esc(pd.id)}" style="color:inherit;text-decoration:none;margin-left:3px">×</a></span>`).join(" ");
      return `<div style="padding:8px;border:1px solid ${sw.warning ? "rgba(239,68,68,.55)" : "var(--border)"};border-radius:8px;font-size:12px">
        <div style="display:flex;justify-content:space-between;align-items:center">
          <b>⚡ ${esc(sw.name)}</b>
          <span><b>${sw.usedWatts}W / ${sw.budgetWatts}W</b> (${sw.utilizationPct}%) · 🌡 ${sw.projectedTempC}°C ${sw.warning ? "⚠️" : ""}
            <button type="button" class="btn xs danger v46-poe-sdel" data-sw="${esc(sw.id)}" style="margin-left:4px">✕</button>
          </span>
        </div>
        <div style="height:6px;background:var(--surface,#0b1120);border-radius:99px;overflow:hidden;margin:5px 0"><div style="height:100%;width:${Math.min(100, sw.utilizationPct)}%;background:${sw.warning ? "#ef4444" : "#22c55e"}"></div></div>
        <div style="display:flex;gap:4px;flex-wrap:wrap;margin-bottom:5px">${devs || `<span class="hint">${esc(t("v47NoPoeLoads", "No PoE loads added"))}</span>`}</div>
        <div class="v24-row" style="gap:4px">
          <input class="v46-poe-dname" data-sw="${esc(sw.id)}" type="text" placeholder="AP / Camera" style="flex:1" />
          <select class="btn xs v46-poe-dcls" data-sw="${esc(sw.id)}"><option value="802.3af">802.3af (15.4W)</option><option value="802.3at">802.3at (30W)</option><option value="802.3bt-60">802.3bt (60W)</option><option value="802.3bt-90">802.3bt (90W)</option></select>
          <button type="button" class="btn xs primary v46-poe-dadd" data-sw="${esc(sw.id)}">＋</button>
        </div>
      </div>`;
    }).join("");
    card.innerHTML = `
      <div class="settings-card-head"><h3>⚡ ${esc(t("v46PoeTitle", "PoE Budget & Switch Thermal Planner"))}</h3></div>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v46-poe-name" type="text" placeholder="Core-PoE-SW1" style="flex:1.2;min-width:130px" />
        <input id="v46-poe-watts" type="number" value="180" style="width:75px" title="PoE Budget (W)" />
        <button type="button" class="btn xs primary" id="v46-poe-add">＋ ${esc(t("v46AddSwitchBtn", "Add Switch"))}</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:7px">${swHtml || `<div class="hint">${esc(t("v46PoeEmpty", "Add a PoE switch above to plan 802.3af/at/bt power draw and thermal headroom."))}</div>`}</div>
    `;
    card.querySelector("#v46-poe-add")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v46/poe-planner", {
          method: "POST", headers: adminHeaders(),
          body: JSON.stringify({ name: card.querySelector("#v46-poe-name")?.value?.trim(), budgetWatts: Number(card.querySelector("#v46-poe-watts")?.value || 120) }),
        });
        mountPoeCard();
      } catch (_) {}
    });
    card.querySelectorAll(".v46-poe-dadd").forEach((b) => b.addEventListener("click", async () => {
      const sw = b.dataset.sw;
      const nm = card.querySelector(`.v46-poe-dname[data-sw="${sw}"]`)?.value?.trim() || "PoE Device";
      const cls = card.querySelector(`.v46-poe-dcls[data-sw="${sw}"]`)?.value || "802.3at";
      try { await fetchJson("/api/v46/poe-planner", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ action: "add_device", switchId: sw, name: nm, poeClass: cls }) }); mountPoeCard(); } catch (_) {}
    }));
    card.querySelectorAll(".v46-poe-ddel").forEach((a) => a.addEventListener("click", async (e) => {
      e.preventDefault();
      try { await fetchJson("/api/v46/poe-planner", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ action: "del_device", switchId: a.dataset.sw, deviceId: a.dataset.dev }) }); mountPoeCard(); } catch (_) {}
    }));
    card.querySelectorAll(".v46-poe-sdel").forEach((b) => b.addEventListener("click", async () => {
      try { await fetchJson("/api/v46/poe-planner", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ action: "del_switch", switchId: b.dataset.sw }) }); mountPoeCard(); } catch (_) {}
    }));
  }

  function refreshStats() {
    mountFederationCard();
    mountCamerasCard();
    mountSmartCard();
    mountBlameCard();
    mountIpv6Card();
    mountPingMatrixCard();
    mountPoeCard();
  }

  function refreshAudit() {
    mountCanaryCard();
    mountCveCard();
    mountChangesCard();
  }

  function refreshAll() { refreshStats(); refreshAudit(); }

  window.LanMapV46 = { refreshAll, refreshStats, refreshAudit, refreshLanguage: refreshAll };

  function mountCanarySettingsShortcut() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid || document.getElementById("settings-v46-canary-card")) return;
    const card = document.createElement("div");
    card.id = "settings-v46-canary-card";
    card.className = "settings-card";
    card.dataset.v26Cat = "security";
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🍯 ${esc(t("v46CanaryTitle", "Canary / Honeypot Port Trap"))}</h3>
        <button type="button" class="btn xs primary" id="v46-canary-jump">🛡️ ${esc(t("v46OpenAuditBtn", "Open in Audit ↗"))}</button>
      </div>
      <p class="hint" style="margin:0">${esc(t("v46CanaryEmpty", "No intrusion tripwire hits recorded. Arm decoy ports above to detect LAN port scanners."))}</p>
    `;
    grid.appendChild(card);
    card.querySelector("#v46-canary-jump")?.addEventListener("click", () => {
      document.getElementById("tab-audit")?.click();
      setTimeout(() => document.getElementById("v46-canary-card")?.scrollIntoView({ behavior: "smooth", block: "center" }), 120);
    });
  }

  function boot() {
    mountCanarySettingsShortcut();
    setTimeout(refreshAll, 650);
    document.getElementById("tab-stats")?.addEventListener("click", refreshStats);
    document.getElementById("tab-audit")?.addEventListener("click", refreshAudit);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();;

/* === lannoc-v47.js === */
/* LAN NOC v4.7 — Phase 'Later' & 'Later Later':
 * 1. Shared window.LanMapCore helpers (fetchJson, esc, adminHeaders, t)
 * 2. Dedicated 🧰 Tools Top-Level Tab & Utility Launcher (consolidating non-Stats/Audit tools)
 * 3. Unified QR Code & Cable Tag Print Studio (with live visual previews)
 * 4. Daily Guest-Network Login & Auto-Rotating QR Generator (OpenWrt uBUS, ASUSWRT, UniFi, Omada, MikroTik, Fritz!Box, Zyxel)
 * 5. Interactive New-User Spotlight Onboarding Tour (auto-offered once + Replay Tour in Help & Tools)
 */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const trMsg = (s) => (window.LanMapI18n?.translateMsg?.(String(s || "")) || String(s || ""));
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function adminHeaders() {
    const h = { "Content-Type": "application/json" };
    try {
      const tok = (sessionStorage.getItem("lanmap_auth_token_v1") || localStorage.getItem("lanmap_admin_token_v1")) || sessionStorage.getItem("lanmap_admin_token");
      if (tok) h["X-LanMap-Token"] = tok;
    } catch (_) {}
    return h;
  }

  async function fetchJson(url, opts) {
    const r = await fetch(url, opts);
    const txt = await r.text();
    let j = null;
    try { j = txt ? JSON.parse(txt) : {}; } catch (_) {}
    if (!r.ok) throw new Error((j && (j.error || j.message)) || `HTTP ${r.status}`);
    return j || {};
  }

  // Expose shared core helpers for consolidation across modules
  window.LanMapCore = { t, trMsg, esc, adminHeaders, fetchJson };

  let _toolsSub = "utilities";
  let _guestCfg = null;

  function renderToolsView() {
    const host = document.getElementById("tools-view");
    if (!host) return;
    host.innerHTML = `
      <div class="v41-bar" style="max-width:1340px;margin:0 auto 14px;display:flex;gap:8px;align-items:center;flex-wrap:wrap">
        <button type="button" class="v41-pill ${_toolsSub === "utilities" ? "active" : ""}" data-sub="utilities">🧭 ${esc(t("v47ToolsUtilTab", "NOC Utilities"))}</button>
        <button type="button" class="v41-pill ${_toolsSub === "studio" ? "active" : ""}" data-sub="studio">🖨️ ${esc(t("v47ToolsStudioTab", "QR & Cable Print Studio"))}</button>
        <button type="button" class="v41-pill ${_toolsSub === "guestwifi" ? "active" : ""}" data-sub="guestwifi">📶 ${esc(t("v47ToolsGuestTab", "Daily Guest Wi-Fi & QR"))}</button>
        <button type="button" class="v41-pill ${_toolsSub === "help" ? "active" : ""}" data-sub="help">❓ ${esc(t("v47ToolsHelpTab", "Help & Setup Guides"))}</button>
        <button type="button" class="btn xs" id="v47-replay-tour" style="margin-left:auto">🎓 ${esc(t("v47TourReplayBtn", "Interactive Tour"))}</button>
      </div>
      <div id="v47-tools-body" style="max-width:1340px;margin:0 auto"></div>
    `;
    host.querySelectorAll(".v41-pill[data-sub]").forEach((b) => {
      b.addEventListener("click", () => {
        _toolsSub = b.dataset.sub;
        renderToolsView();
      });
    });
    host.querySelector("#v47-replay-tour")?.addEventListener("click", () => startOnboardingTour(true));
    const body = host.querySelector("#v47-tools-body");
    if (_toolsSub === "utilities") renderUtilitiesGrid(body);
    else if (_toolsSub === "studio") renderPrintStudio(body);
    else if (_toolsSub === "help") renderHelpGuidesSubtab(body);
    else renderGuestWifiStudio(body);
  }

  function renderHelpGuidesSubtab(body) {
    body.innerHTML = `
      <div id="v47-help-guide-body" style="display:flex;flex-direction:column;gap:12px;font-size:12.5px">
        <div class="kv-box">
          <div style="font-weight:700;color:var(--accent);margin-bottom:4px">🔗 URL Hash Flags &amp; Wallboard Kiosk URLs</div>
          <div class="kv-row"><code>#wallboard</code><span>Open directly in full-screen Wallboard / Kiosk mode</span></div>
          <div class="kv-row"><code>#wallboard&amp;room=Office</code><span>Wallboard locked &amp; isolated to a specific room</span></div>
          <div class="kv-row"><code>#wallboard&amp;cycle=20</code><span>Wallboard auto-tour cycling rooms every 20s</span></div>
          <div class="kv-row"><code>#wallboard&amp;maps=20</code><span>Wallboard auto-switching LAN ↔ Zigbee ↔ Matter maps every 20s</span></div>
          <div class="kv-row"><code>#flyby</code><span>Launch directly into SGI IRIX WebGL 3D Flyby mode</span></div>
        </div>
        <div class="kv-box">
          <div style="font-weight:700;color:var(--accent);margin-bottom:4px">⌨️ Keyboard Shortcuts</div>
          <div class="kv-row"><code>W</code><span>Toggle Wallboard / Kiosk mode</span></div>
          <div class="kv-row"><code>F</code><span>Toggle 3D WebGL Flyby mode (WASD/Arrows + Mouse to fly)</span></div>
          <div class="kv-row"><code>Ctrl+Z / Ctrl+Y</code><span>Undo / Redo topology edits (35-step stack)</span></div>
          <div class="kv-row"><code>Shift + Drag</code><span>Box multi-select &amp; align/distribute devices</span></div>
          <div class="kv-row"><code>Esc</code><span>Exit Wallboard, Sub-Map, Focus, or open modals</span></div>
        </div>
        <div class="kv-box">
          <div style="font-weight:700;color:var(--accent);margin-bottom:4px">🔌 Homelab Integration Guides</div>
          <div><b>Windows Server (SSH Get-Counter):</b> Enable OpenSSH Server (<code>Add-WindowsCapability -Online -Name OpenSSH.Server~~~~0.0.1.0</code>, <code>Start-Service sshd</code>), open TCP <code>22</code>, and enter Username/Password in Settings.</div>
          <div style="margin-top:4px"><b>TrueNAS SCALE (24.x / 25.x+):</b> Create an API Key in <i>Credentials → API Keys</i>, enter IP in Settings, and click <b>🔌 Test TrueNAS</b>. Supports REST &amp; WebSocket JSON-RPC 2.0 (<code>pool.query</code>, <code>app.query</code>).</div>
          <div style="margin-top:4px"><b>IKEA DIRIGERA:</b> Enter Hub IP, click <b>1. Start Pairing</b>, short-press the bottom hub button, then click <b>2. Complete Pairing</b>.</div>
          <div style="margin-top:4px"><b>Philips Hue Bridge:</b> Click <b>Discover Bridge</b> (or enter IP), press the round <b>Link</b> button on top of the Bridge, then click <b>🔗 Pair</b> within 30s.</div>
          <div style="margin-top:4px"><b>NUT UPS / Pi-hole / AdGuard:</b> Query NUT on TCP <code>:3493</code> in Node Inspector, or configure Pi-hole/AdGuard URL in Settings for live DNS Stats.</div>
        </div>
        <div class="kv-box">
          <div style="font-weight:700;color:var(--accent);margin-bottom:4px">🌐 External REST API, Prometheus &amp; Webhooks</div>
          <div class="hint" style="margin-bottom:4px">Generate a static API key in <b>⚙️ Settings → Admin PIN</b> and pass it as <code>X-Api-Key: lm_...</code> or <code>Authorization: Bearer lm_...</code>.</div>
          <div class="kv-row"><code>GET /api/docs</code><span>OpenAPI 3.0.3 JSON specification</span></div>
          <div class="kv-row"><code>GET /metrics</code><span>Prometheus scrape endpoint (Grafana)</span></div>
          <div class="kv-row"><code>GET /api/v1/summary</code><span>Compact online/offline/WAN summary JSON</span></div>
          <div class="kv-row"><code>GET /api/v1/devices</code><span>List all devices (or <code>/api/v1/devices/{id}</code>)</span></div>
          <div class="kv-row"><code>POST /api/v1/devices/{id}/wol</code><span>Send Wake-on-LAN packet by ID or name</span></div>
          <div class="kv-row"><code>POST /api/v1/scan</code><span>Trigger an immediate LAN quick-scan</span></div>
          <div class="kv-row"><code>POST /api/v1/webhook/event</code><span>Push event <code>{"nodeId","title","detail","kind"}</code></span></div>
          <pre style="margin:6px 0 0;padding:8px;background:var(--surface);border:1px solid var(--border);border-radius:6px;overflow:auto;font-size:10.5px">curl -s http://&lt;host&gt;:8765/api/v1/summary
curl -X POST -H "X-Api-Key: lm_xxx" http://&lt;host&gt;:8765/api/v1/devices/srv-nas/wol
curl -X POST -H "X-Api-Key: lm_xxx" -H "Content-Type: application/json" -d '{"title":"Backup OK","detail":"TrueNAS snapshot done"}' http://&lt;host&gt;:8765/api/v1/webhook/event</pre>
        </div>
      </div>
    `;
    try { window.LanMapI18n?.apply?.(); } catch (_) {}
    try { window.LanMapIcons?.applyIcons?.(); } catch (_) {}
  }

  function renderDepBarHtml(deps) {
    if (!deps || !deps.length) return "";
    return `<div class="v42-dep-bar" style="display:flex;align-items:center;gap:5px;flex-wrap:wrap;margin:4px 0 6px;font-size:10.5px;color:var(--muted)">
      <span>🔗 ${esc(t("v42DepsLbl", "Links"))}:</span>
      ${deps.map((d, i) => {
        const rawLbl = String(t(d.key, d.label) || "");
        const hasZap = rawLbl.includes("⚡");
        const cleanLbl = rawLbl.replace(/⚡\s*/g, "").trim();
        return `<button type="button" class="v42-dep-link v47-dep-jump" data-didx="${i}" data-tab="${esc(d.tab || "")}" data-cat="${esc(d.cat || "")}" data-scroll="${esc(d.scroll || "")}" style="cursor:pointer;font-size:10px;padding:1px 7px;border-radius:999px;background:rgba(56,189,248,.10);border:1px solid rgba(56,189,248,.38);color:var(--accent,#38bdf8);font-weight:600;display:inline-flex;align-items:center;gap:4px">● ${hasZap ? (window.LanMapIcons?.svg?.("zap", 11) || "") : ""}${esc(cleanLbl)} ↗</button>`;
      }).join("")}
    </div>`;
  }

  function wireDepJumps(root) {
    root.querySelectorAll(".v47-dep-jump").forEach((btn) => {
      btn.addEventListener("click", () => {
        const tab = btn.dataset.tab;
        const cat = btn.dataset.cat;
        const scroll = btn.dataset.scroll;
        if (tab && scroll) {
          document.getElementById(tab)?.click();
          setTimeout(() => document.getElementById(scroll)?.scrollIntoView({ behavior: "smooth", block: "center" }), 140);
        } else if (tab) {
          document.getElementById(tab)?.click();
        } else if (cat) {
          document.getElementById("tab-settings")?.click();
          setTimeout(() => window._openSettingsCategory?.(cat), 80);
        }
      });
    });
  }

  // ── Sub-View 1: Unified NOC Utilities Launcher ────────────────────────────
  function renderUtilitiesGrid(body) {
    const tools = [
      { id: "tt", icon: "🕰️", title: t("v42TimeTravel", "Topology Time-Travel"), desc: t("v47UtilTtDesc", "Scrub historical topology snapshots and compare changes over time."), deps: [{ key: "v26CatBackups", label: "Alerts, Backups & Reports", cat: "backups" }], btnLabel: `▶ ${t("v56BtnOpenModal", "Open Modal")}`, run: () => document.getElementById("v42-tools-btn")?.click() },
      { id: "pt", icon: "📡", title: t("v42PathTracer", "Visual Path & Hop Tracer"), desc: t("v47UtilPtDesc", "Trace L2/L3 hops between any two devices on your topology."), deps: [{ key: "v42DepDiscNet", label: "Discovery & Networks", cat: "discovery" }, { key: "v42DepSnmpSw", label: "SNMP & Switches", cat: "switches" }], btnLabel: `▶ ${t("v56BtnOpenModal", "Open Modal")}`, run: () => window.LanMapV42?.openPathTracerModal?.() },
      { id: "suite", icon: "🛠", title: t("nocSuiteTitle", "LAN NOC Operations Suite"), desc: t("v47UtilSuiteDesc", "Port Scanner, Ping/Traceroute, Subnet/CIDR Planner & DNS Lookup."), deps: [{ key: "v42DepDiscNet", label: "Discovery & Networks", cat: "discovery" }], btnLabel: `▶ ${t("v56BtnOpenSuite", "Open Suite")}`, run: () => (window.LanMapNocPlus?.openNocSuite ? window.LanMapNocPlus.openNocSuite("ports") : document.getElementById("btn-noc-suite")?.click()) },
      { id: "ai", icon: "🤖", title: t("v45AiModalTitle", "Local AI / Ollama NOC Copilot"), desc: t("v47UtilAiDesc", "Query live topology, open ports, and events using your 100% local Ollama model."), deps: [{ key: "v45CatAi", label: "Local AI & Copilot", cat: "ai" }], btnLabel: `▶ ${t("v56BtnOpenCopilot", "Open Copilot")}`, run: () => window.LanMapV45?.openAiCopilotModal?.() },
      { id: "chaos", icon: "✂️", title: t("v44ChaosTitle", "Chaos / Failover Simulator"), desc: t("v47UtilChaosDesc", "Simulate unplugging routers, switches, or uplinks to test failover."), deps: [{ key: "v42DepFlowsTab", label: "⚡ Flows Tab", tab: "tab-flows" }], btnLabel: `▶ ${t("v56BtnOpenSim", "Open Simulator")}`, run: () => window.LanMapV44?.openChaosModal?.() },
      { id: "risers", icon: "🏢", title: t("v43RisersTitle", "Multi-Floor & Building Risers"), desc: t("v47UtilRisersDesc", "Link switches vertically across floors or buildings with jump portals."), deps: [{ key: "v26CatAppearance", label: "Appearance & Map", cat: "appearance" }], btnLabel: `▶ ${t("v56BtnOpenModal", "Open Modal")}`, run: () => window.LanMapV43?.openRisersModal?.() },
      { id: "cmd", icon: "🔍", title: t("cmdPaletteTitle", "Command Palette (Ctrl+K / ⌘K)"), desc: t("v47UtilCmdDesc", "Instant fuzzy search across devices, IPs, MACs, tabs, and NOC actions."), deps: [], btnLabel: `▶ ${t("v56BtnOpenPalette", "Open Palette")}`, run: () => (window.LanMapNocPlus?.openCommandPalette ? window.LanMapNocPlus.openCommandPalette() : document.getElementById("btn-noc-cmd")?.click()) },
      { id: "mobile", icon: "📱", title: t("v43OpenMobile", "Open Mobile View"), desc: t("v47UtilMobileDesc", "Open /mobile for 1-tap WoL, Smart Plug cycle, and outage checks."), deps: [{ key: "v26CatBackups", label: "Alerts, Backups & Reports", cat: "backups" }], btnLabel: `↗ ${t("v56BtnOpenMobile", "Open /mobile")}`, run: () => window.LanMapV43?.openMobileQuickActions?.() },
      { id: "comp", icon: "📦", title: t("v44CompPackBtn", "Compliance & MSP Audit Pack"), desc: t("v47UtilCompDesc", "Download a single ISO 27001 / NIS2 client handoff ZIP bundle."), deps: [{ key: "v33CatRmm", label: "MSP & RMM", cat: "rmm" }, { key: "v26CatBackups", label: "Alerts, Backups & Reports", cat: "backups" }], btnLabel: `⬇ ${t("v47DownloadZipBtn", "Download ZIP")}`, run: () => { window.location.href = "/api/v44/compliance-pack"; } },
      { id: "iso", icon: "🧊", title: t("v50IsoTitle", "Isometric 3D-Style Wallboard View"), desc: t("v50IsoDesc", "Launch a sleek isometric room & device status view for Wallboard TV & client demos."), deps: [{ key: "v26CatAppearance", label: "Appearance & Map", cat: "appearance" }], btnLabel: `▶ ${t("v56BtnOpenWallboard", "Open Wallboard")}`, run: () => window.LanMapV50?.openIsometricModal?.() },
      { id: "status", icon: "🟢", title: t("v50StatusTitle", "White-Label Public / Internal Status Page"), desc: t("v50StatusDesc", "Read-only Uptime-Kuma-style status page at /status using your Company White-Label Branding, 30-day device uptime bars, and planned maintenance windows."), deps: [{ key: "v26CatBackups", label: "Alerts, Backups & Reports", cat: "backups" }], btnLabel: `↗ ${t("v50StatusOpen", "Open /status")}`, run: () => window.open("/status", "_blank", "noopener") },
      { id: "fuzzy", icon: "🔀", title: t("v51FuzzyTitle", "AI-Assisted Import Mapper & Fuzzy CMDB Matcher"), desc: t("v51FuzzyHint", "Paste CSV or JSON rows (e.g. from IT Glue, NetBox, Snipe-IT, or spreadsheets) to auto-map columns and fuzzy-match against live LAN NOC devices."), deps: [{ key: "v45CatAi", label: "Local AI & Copilot", cat: "ai" }], btnLabel: `▶ ${t("v56BtnOpenImporter", "Open Importer")}`, run: () => window.LanMapV51?.openFuzzyImportModal?.() },
      { id: "nlq", icon: "🧠", title: t("v51NlqTitle", "Natural-Language Map Filter"), desc: t("v51NlqPh", "e.g. Show offline devices, Highlight VLAN 20, Find all switches…"), deps: [{ key: "v45CatAi", label: "Local AI & Copilot", cat: "ai" }], btnLabel: `▶ ${t("v56BtnOpenFilter", "Open Filter")}`, run: () => window.LanMapV51?.openNlMapQueryModal?.() },
      { id: "netflow", icon: "🌊", title: t("v52NfTitle", "NetFlow / sFlow / IPFIX Traffic Matrix"), desc: t("v52NfHint", "Zero-dependency UDP collector for router/switch NetFlow v5/v9, IPFIX (:2055) & sFlow (:6343) exports. Highlights top talkers, destination ports, and cross-VLAN conversations."), deps: [{ key: "v34CatTelemetry", label: "Telemetry & Metrics", cat: "telemetry" }], btnLabel: `↗ ${t("v56BtnOpenStats", "Open Stats")}`, run: () => { document.getElementById("tab-stats")?.click(); setTimeout(() => document.getElementById("v52-netflow-card")?.scrollIntoView({ behavior: "smooth", block: "center" }), 180); } },
      { id: "dualpsu", icon: "⚡", title: t("v52RedundToolTitle", "Dual-PSU & UPS A/B Redundancy Planner"), desc: t("v52RedundToolDesc", "Map Rack Designer servers across PDU-A (UPS 1) and PDU-B (UPS 2) and simulate losing a UPS or breaker to catch single-corded SPOFs."), deps: [{ key: "v33CatAutomation", label: "Automation & Power", cat: "automation" }], btnLabel: `↗ ${t("v56BtnOpenRack", "Open Rack")}`, run: () => { document.getElementById("tab-rack")?.click(); setTimeout(() => document.querySelector('[data-rack-tab="designer"]')?.click(), 140); } },
      { id: "ispsla", icon: "📡", title: t("v52IspTitle", "ISP Outage & SLA Dispute Evidence Pack"), desc: t("v52IspHint", "Compile timestamped WAN ping-loss, latency, DOCSIS SNR / Fiber ONT optical dBm, and contracted-vs-actual speed proof ready to attach to ISP support tickets."), deps: [{ key: "v26CatNetwork", label: "Routers & Modems", cat: "network" }], btnLabel: `↗ ${t("v56BtnOpenAudit", "Open Audit")}`, run: () => { document.getElementById("tab-audit")?.click(); setTimeout(() => document.getElementById("v52-isp-sla-card")?.scrollIntoView({ behavior: "smooth", block: "center" }), 180); } },
      { id: "pluginsdk", icon: "🧩", title: t("v53PlugTitle", "LAN NOC Plugin SDK (/data/plugins/)"), desc: t("v53PlugHint", "Drop Python plugins into /data/plugins/*.py to add custom vendor pollers, Stats cards, and Visual Flow Builder blocks without modifying core files."), deps: [{ key: "v33CatAutomation", label: "Automation & Power", cat: "automation" }, { key: "v42DepFlowsTab", label: "⚡ Flows Tab", tab: "tab-flows" }], btnLabel: `▶ ${t("v56BtnOpenStudio", "Open SDK Studio")}`, run: () => window.LanMapV53?.openPluginSdkModal?.() },
      { id: "warroom", icon: "🚨", title: t("v53WrTitle", "Live Incident War Room (Multi-User)"), desc: t("v53WrHint", "Coordinate active outages across multiple engineers: assign incident ownership, lock switches/routers to prevent simultaneous reboots, and pin live War Room notes directly onto affected Map nodes."), deps: [{ key: "v34CatBusiness", label: "Business Mode (SQL Multi-User)", cat: "business" }], btnLabel: `↗ ${t("v56BtnOpenAudit", "Open Audit")}`, run: () => { document.getElementById("tab-audit")?.click(); setTimeout(() => document.getElementById("v53-warroom-card")?.scrollIntoView({ behavior: "smooth", block: "center" }), 180); } },
      { id: "wantrace_pcap", icon: "📡", title: t("v62WanTracePcapTitle", "Visual WAN Traceroute & Live PCAP"), desc: t("v62WanTracePcapDesc", "Pinpoint ISP hop latency spikes with visual WAN traceroute and trigger time-boxed BPF packet captures on any RMM agent."), deps: [{ key: "v34CatNetwork", label: "Routers, Modems & DNS", cat: "network" }, { key: "v34CatRmm", label: "MSP & RMM", cat: "rmm" }], btnLabel: `↗ ${t("v56BtnOpenModal", "Open Modal")}`, run: () => window.LanMapV62?.openWanTracePcapModal?.() },
    ];
    body.innerHTML = `
      <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(275px,1fr));gap:12px">
        ${tools.map((x) => `
          <div class="settings-card" style="display:flex;flex-direction:column;justify-content:space-between;gap:10px;margin:0">
            <div>
              <h3 style="margin:0 0 4px;font-size:14.5px">${x.icon} ${esc(x.title)}</h3>
              ${renderDepBarHtml(x.deps)}
              <div class="hint" style="font-size:12px;line-height:1.45">${esc(x.desc)}</div>
            </div>
            <button type="button" class="btn xs primary v47-run-tool" data-tid="${x.id}" style="align-self:flex-start">${esc(x.btnLabel || `▶ ${t("v47LaunchBtn", "Open Tool")}`)}</button>
          </div>`).join("")}
      </div>
    `;
    wireDepJumps(body);
    tools.forEach((x) => {
      body.querySelector(`.v47-run-tool[data-tid="${x.id}"]`)?.addEventListener("click", x.run);
    });
  }

  // ── Sub-View 2: Unified QR Code & Cable Tag Print Studio (Live Preview) ───
  function renderPrintStudio(body) {
    body.innerHTML = `
      <div style="display:grid;grid-template-columns:340px 1fr;gap:14px;align-items:start">
        <div class="settings-card" style="margin:0">
          <div class="settings-card-head"><h3>🖨️ ${esc(t("v47StudioCfgTitle", "QR & Label Designer"))}</h3></div>
          <div style="display:flex;flex-direction:column;gap:8px">
            <label class="hint">${esc(t("v47StudioTypeLbl", "Template Type"))}
              <select id="v47-ps-type" class="btn xs" style="width:100%;margin-top:3px">
                <option value="wifi">📶 ${esc(t("v47PsOptWifi", "Guest Wi-Fi QR Card"))}</option>
                <option value="asset">🏷️ ${esc(t("v47PsOptAsset", "Device Asset QR Sticker"))}</option>
                <option value="cable">🔌 ${esc(t("v47PsOptCable", "Patch-Cord Wrap Cable Tag"))}</option>
                <option value="walljack">🧱 ${esc(t("v47PsOptJack", "Wall-Jack / Rack Port Label"))}</option>
              </select>
            </label>
            <label class="hint">${esc(t("v47StudioSizeLbl", "Label Size"))}
              <select id="v47-ps-size" class="btn xs" style="width:100%;margin-top:3px">
                <option value="sm">${esc(t("v47PsSizeSm", "Compact (50 × 25 mm)"))}</option>
                <option value="md" selected>${esc(t("v47PsSizeMd", "Standard (90 × 55 mm)"))}</option>
                <option value="lg">${esc(t("v47PsSizeLg", "Poster / Lobby Card (A5)"))}</option>
              </select>
            </label>
            <label class="hint">🌐 ${esc(t("languageLabel", "Language"))}
              <select id="v47-ps-lang" class="btn xs" style="width:100%;margin-top:3px">
                ${[["en","🇬🇧 English"],["fi","🇫🇮 Suomi"],["sv","🇸🇪 Svenska"],["de","🇩🇪 Deutsch"],["fr","🇫🇷 Français"],["es","🇪🇸 Español"],["it","🇮🇹 Italiano"],["pt","🇵🇹 Português"],["nl","🇳🇱 Nederlands"],["pl","🇵🇱 Polski"],["cs","🇨🇿 Čeština"],["da","🇩🇰 Dansk"],["nb","🇳🇴 Norsk"],["et","🇪🇪 Eesti"],["lv","🇱🇻 Latviešu"],["lt","🇱🇹 Lietuvių"],["hu","🇭🇺 Magyar"],["sk","🇸🇰 Slovenčina"],["sl","🇸🇮 Slovenščina"],["bg","🇧🇬 Български"],["el","🇬🇷 Ελληνικά"],["uk","🇺🇦 Українська"],["sr","🇷🇸 Srpski"],["sq","🇦🇱 Shqip"],["is","🇮🇸 Íslenska"],["ga","🇮🇪 Gaeilge"],["mt","🇲🇹 Malti"],["ja","🇯🇵 日本語"],["ko","🇰🇷 한국어"],["hi","🇮🇳 हिन्दी"],["th","🇹🇭 ไทย"]].map(([code, nm]) => `<option value="${code}" ${(window.LanMapI18n?.getLang?.() || "en") === code ? "selected" : ""}>${nm}</option>`).join("")}
              </select>
            </label>
            <input id="v47-ps-title" type="text" value="Core-SW1 · Gi1/0/4" placeholder="${esc(t("v47PsTitlePh", "Primary Title / SSID"))}" />
            <input id="v47-ps-sub" type="text" value="PP-01/P04 → Office LR-01 (Cat6A · VLAN 10)" placeholder="${esc(t("v47PsSubPh", "Subtitle / Password / Port Trace"))}" />
            <input id="v47-ps-qr" type="text" value="http://192.168.0.101:30027/" placeholder="${esc(t("v47PsQrPh", "QR Payload (URL / WIFI:... / Asset ID)"))}" />
            <div style="display:flex;gap:6px;flex-wrap:wrap">
              <button type="button" class="btn xs primary" id="v47-ps-print">🖨️ ${esc(t("v45PrintLabelsBtn", "Print Labels"))}</button>
              <a id="v47-ps-cable-link" href="/api/v45/cable-book/labels?lang=${encodeURIComponent(window.LanMapI18n?.getLang?.() || "en")}" target="_blank" class="btn xs" style="text-decoration:none">🔌 ${esc(t("v47PsCableSheetBtn", "Cable Book Sheet"))}</a>
              <button type="button" class="btn xs" id="v47-ps-legacy">🏷️ ${esc(t("v47PsAllPatchBtn", "All Patch Labels"))}</button>
              <button type="button" class="btn xs" id="v47-ps-assets">📱 ${esc(t("v33QrAssetsBtn", "Print All Device Asset QR Stickers"))}</button>
            </div>
          </div>
        </div>
        <div class="settings-card" style="margin:0">
          <div class="settings-card-head"><h3>👁️ ${esc(t("v47StudioPrevTitle", "Live Print-Sheet Visual Preview"))}</h3></div>
          <div id="v47-ps-preview" style="background:#f8fafc;color:#0f172a;border-radius:10px;padding:24px;min-height:280px;display:flex;align-items:center;justify-content:center"></div>
        </div>
      </div>
      <div id="v47-studio-cable-book-host" style="margin-top:14px"></div>
    `;

    const PS_LBL_I18N = {
      en: ["Guest Wi-Fi", "LAN NOC Asset", "WALL JACK / RACK PORT", "WRAP-AROUND"],
      fi: ["Vieras-Wi-Fi", "LAN NOC -laite", "SEINÄRASIA / RÄKKIPORTTI", "KIERTOTARRA"],
      sv: ["Gäst-Wi-Fi", "LAN NOC-enhet", "VÄGGUTTAG / RACKPORT", "KABELETIKETT"],
      de: ["Gäste-WLAN", "LAN NOC Gerät", "WANDDOSE / RACK-PORT", "KABELFAHNE"],
      fr: ["Wi-Fi Invité", "Équipement LAN NOC", "PRISE MURALE / PORT BAIE", "ÉTIQUETTE CÂBLE"],
      es: ["Wi-Fi Invitados", "Activo LAN NOC", "TOMA PARED / PUERTO RACK", "ETIQUETA CABLE"],
      it: ["Wi-Fi Ospiti", "Asset LAN NOC", "PRESA MURO / PORTA RACK", "ETICHETTA CAVO"],
      pt: ["Wi-Fi Convidados", "Ativo LAN NOC", "TOMADA / PORTA RACK", "ETIQUETA CABO"],
      nl: ["Gast-Wi-Fi", "LAN NOC Apparaat", "WANDDOOS / RACKPOORT", "KABELLABEL"],
      pl: ["Wi-Fi dla Gości", "Zasób LAN NOC", "GNIAZDO / PORT RACK", "ETYKIETA KABLA"],
      ja: ["ゲスト Wi-Fi", "LAN NOC 資産", "壁コンセント / ラックポート", "ケーブルタグ"],
      ko: ["게스트 Wi-Fi", "LAN NOC 자산", "벽면 잭 / 랙 포트", "케이블 태그"],
    };

    const updatePreview = () => {
      const typ = body.querySelector("#v47-ps-type")?.value || "wifi";
      const sz = body.querySelector("#v47-ps-size")?.value || "md";
      const plang = body.querySelector("#v47-ps-lang")?.value || "en";
      const cbLink = body.querySelector("#v47-ps-cable-link");
      if (cbLink) cbLink.href = `/api/v45/cable-book/labels?lang=${encodeURIComponent(plang)}`;
      const [wifiHdr, assetHdr, jackHdr, wrapHdr] = PS_LBL_I18N[plang] || PS_LBL_I18N.en;
      const title = body.querySelector("#v47-ps-title")?.value || "";
      const sub = body.querySelector("#v47-ps-sub")?.value || "";
      const qr = body.querySelector("#v47-ps-qr")?.value || title;
      const w = sz === "sm" ? 230 : (sz === "lg" ? 390 : 310);
      const qrSz = sz === "sm" ? 72 : (sz === "lg" ? 160 : 105);
      const qrImg = `<img src="https://api.qrserver.com/v1/create-qr-code/?size=${qrSz}x${qrSz}&data=${encodeURIComponent(qr)}" width="${qrSz}" height="${qrSz}" alt="QR" style="border-radius:6px;border:1px solid #cbd5e1;background:#fff;padding:4px" />`;
      const prev = body.querySelector("#v47-ps-preview");
      if (!prev) return;
      if (typ === "cable") {
        prev.innerHTML = `<div style="width:${w}px;border:2px dashed #334155;border-radius:8px;padding:10px 14px;background:#fff;font-family:ui-monospace,Consolas,monospace">
          <div style="font-weight:800;font-size:13px;border-bottom:1px solid #cbd5e1;padding-bottom:4px;margin-bottom:4px">🔌 ${esc(title)}</div>
          <div style="font-size:11px;color:#334155">${esc(sub)}</div>
          <div style="font-size:10px;color:#64748b;margin-top:4px;border-top:1px dotted #cbd5e1;padding-top:3px">${esc(wrapHdr)} · ${esc(title)}</div>
        </div>`;
      } else if (typ === "walljack") {
        prev.innerHTML = `<div style="width:${w}px;border:2px solid #0f172a;border-radius:6px;padding:12px 16px;background:#fff;text-align:center">
          <div style="font-size:10px;letter-spacing:.1em;text-transform:uppercase;color:#475569">${esc(jackHdr)}</div>
          <div style="font-size:20px;font-weight:800;margin:4px 0">${esc(title)}</div>
          <div style="font-family:ui-monospace,Consolas,monospace;font-size:11.5px;color:#334155">${esc(sub)}</div>
        </div>`;
      } else {
        prev.innerHTML = `<div style="width:${w}px;border:2px solid #0ea5e9;border-radius:14px;padding:16px;background:#fff;display:flex;gap:14px;align-items:center;box-shadow:0 8px 24px rgba(15,23,42,.12)">
          ${qrImg}
          <div style="min-width:0;flex:1">
            <div style="font-size:10px;font-weight:700;text-transform:uppercase;color:#0284c7">${typ === "wifi" ? `📶 ${esc(wifiHdr)}` : `🏷️ ${esc(assetHdr)}`}</div>
            <div style="font-size:15px;font-weight:800;margin:2px 0;word-break:break-word">${esc(title)}</div>
            <div style="font-size:11.5px;color:#475569;word-break:break-word">${esc(sub)}</div>
          </div>
        </div>`;
      }
    };

    ["#v47-ps-type", "#v47-ps-size", "#v47-ps-lang", "#v47-ps-title", "#v47-ps-sub", "#v47-ps-qr"].forEach((sel) => {
      body.querySelector(sel)?.addEventListener("input", updatePreview);
      body.querySelector(sel)?.addEventListener("change", updatePreview);
    });
    body.querySelector("#v47-ps-legacy")?.addEventListener("click", () => document.getElementById("btn-print-labels")?.click());
    body.querySelector("#v47-ps-assets")?.addEventListener("click", () => window.LanMapV33?.printAllAssetStickers?.());
    body.querySelector("#v47-ps-print")?.addEventListener("click", () => {
      const html = body.querySelector("#v47-ps-preview")?.innerHTML || "";
      const w = window.open("", "_blank", "width=760,height=600");
      if (!w) return;
      w.document.write(`<!doctype html><html><head><title>LAN NOC Print Studio</title><style>body{font-family:system-ui,sans-serif;padding:24px;display:flex;flex-wrap:wrap;gap:16px}</style></head><body>${html}<script>setTimeout(()=>window.print(),400)<\/script></body></html>`);
      w.document.close();
    });
    updatePreview();
    wireDepJumps(body);
    window.LanMapV45?.mountCableBookCard?.();
  }

  // ── Sub-View 3: Daily Guest-Network Login & Auto-Rotating QR (Router APIs) ─
  async function renderGuestWifiStudio(body) {
    body.innerHTML = `<div class="hint" style="padding:20px">${esc(t("v24Loading", "Loading…"))}</div>`;
    try {
      const r = await fetchJson("/api/v47/guest-wifi");
      _guestCfg = r.config || {};
    } catch (_) {
      _guestCfg = { ssid: "Guest-WiFi", password: "", routerType: "manual", rotation: "daily" };
    }
    const c = _guestCfg;
    const cacheBust = encodeURIComponent(c.lastRotated || Date.now());
    const qrUrl = `/guest-wifi/qr.svg?qr_only=1&t=${cacheBust}`;
    const selLang = c.posterLang || window.LanMapI18n?.getLang?.() || "en";
    const selTheme = c.infoscreenTheme === "light" ? "light" : "dark";
    const origin = window.location.origin || "";
    const screenPath = `/guest-wifi/screen?lang=${encodeURIComponent(selLang)}&theme=${selTheme}`;
    const svgPath = `/guest-wifi/qr.svg?lang=${encodeURIComponent(selLang)}&theme=${selTheme}`;
    const pngPath = `/guest-wifi/qr.png?theme=${selTheme}`;
    const pdfPath = `/api/v47/guest-wifi/poster.pdf?lang=${encodeURIComponent(selLang)}`;
    const histRows = (c.history || []).slice(0, 6).map((h) => `
      <div style="display:flex;justify-content:space-between;font-size:11.5px;padding:4px 7px;border:1px solid var(--border);border-radius:6px">
        <span><b>${esc(h.ssid)}</b> · <code>${esc(h.password)}</code></span>
        <span class="hint">${esc((window.LanMapI18n?.formatTs?.(h.ts) ?? (h.ts || "").slice(0, 16).replace("T", " ")))}</span>
      </div>`).join("");

    const svgI = (n, sz = 14) => (window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon(n, sz, true) : "");
    body.innerHTML = `
      <div style="display:grid;grid-template-columns:minmax(0,1fr) 360px;gap:14px;align-items:stretch">
        <div class="settings-card" style="margin:0;display:flex;flex-direction:column">
          <div class="settings-card-head">
            <h3 style="display:inline-flex;align-items:center;gap:6px">${svgI("wifi", 16)} ${esc(t("v47GuestTitle", "Daily Guest Wi-Fi Login & Auto-Rotating QR"))}</h3>
            <div style="display:flex;gap:6px">
              <button type="button" class="btn xs primary" id="v47-gw-rotate">${svgI("refresh", 12)} ${esc(t("v47GuestRotateBtn", "Rotate Password Now"))}</button>
              <button type="button" class="btn xs" id="v47-gw-save">${svgI("save", 12)} ${esc(t("v24SaveBtn", "Save"))}</button>
            </div>
          </div>
          ${renderDepBarHtml([{ key: "v26CatNetwork", label: "Routers & Modems", cat: "network" }, { key: "v26CatBackups", label: "Alerts, Backups & Reports", cat: "backups" }])}
          <p class="hint">${esc(t("v47GuestHint", "Generate daily or on-demand Guest Wi-Fi passwords pushed via Router APIs (OpenWrt uBUS, ASUSWRT, UniFi, Omada, MikroTik, Fritz!Box, Zyxel) with live QR poster & optional Home Assistant / Telegram / Discord delivery."))}</p>
          <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
            <input id="v47-gw-ssid" type="text" value="${esc(c.ssid || "Guest-WiFi")}" placeholder="Guest SSID" style="flex:1;min-width:140px" />
            <select id="v47-gw-rot" class="btn xs"><option value="daily" ${c.rotation === "daily" ? "selected" : ""}>${esc(t("v47GwDaily", "Daily"))}</option><option value="weekly" ${c.rotation === "weekly" ? "selected" : ""}>${esc(t("v47GwWeekly", "Weekly"))}</option><option value="manual" ${c.rotation === "manual" ? "selected" : ""}>${esc(t("v47GwManual", "Manual"))}</option></select>
            <select id="v47-gw-style" class="btn xs"><option value="readable" ${c.wordStyle !== "strong" ? "selected" : ""}>${esc(t("v47GwReadable", "Readable (Word-Word-123)"))}</option><option value="strong" ${c.wordStyle === "strong" ? "selected" : ""}>${esc(t("v47GwStrong", "Strong 14-char"))}</option></select>
          </div>
          <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
            <select id="v47-gw-rtype" class="btn xs" style="min-width:190px">
              <option value="manual" ${c.routerType === "manual" ? "selected" : ""}>${esc(t("v47GwManualOnly", "Manual / Local QR Only"))}</option>
              <option value="openwrt" ${c.routerType === "openwrt" ? "selected" : ""}>🌐 OpenWrt (LuCI / uBUS RPC)</option>
              <option value="asuswrt" ${c.routerType === "asuswrt" ? "selected" : ""}>📡 ASUSWRT Router API</option>
              <option value="unifi" ${c.routerType === "unifi" ? "selected" : ""}>🔷 Ubiquiti UniFi API</option>
              <option value="omada" ${c.routerType === "omada" ? "selected" : ""}>☁️ TP-Link Omada API</option>
              <option value="mikrotik" ${c.routerType === "mikrotik" ? "selected" : ""}>🛰 MikroTik RouterOS API</option>
              <option value="fritzbox" ${c.routerType === "fritzbox" ? "selected" : ""}>🇩🇪 AVM Fritz!Box TR-064</option>
              <option value="zyxel" ${c.routerType === "zyxel" ? "selected" : ""}>⚡ Zyxel Nebula / Local API</option>
            </select>
            <input id="v47-gw-rurl" type="text" value="${esc(c.routerUrl || "")}" placeholder="http://192.168.1.1/ubus" style="flex:1;min-width:200px" />
          </div>
          <div class="v24-row" id="v47-gw-owrt-row" style="margin-bottom:6px;flex-wrap:wrap;display:${c.routerType === "openwrt" ? "flex" : "none"}">
            <input id="v47-gw-ruser" type="text" value="${esc(c.routerUser || "root")}" placeholder="OpenWrt User (root)" style="width:120px" />
            <input id="v47-gw-rpass" type="password" value="${esc(c.routerPass || "")}" placeholder="OpenWrt Password" style="flex:1;min-width:140px" />
            <input id="v47-gw-oif" type="text" value="${esc(c.openwrtIface || "wifinet_guest")}" placeholder="UCI wireless section (wifinet_guest)" style="flex:1;min-width:160px" />
          </div>
          <div class="v24-row" style="margin-bottom:8px">
            <input id="v47-gw-wh" type="text" value="${esc(c.notifyWebhook || "")}" placeholder="${esc(t("v47GwWebhookPh", "Optional Discord / Telegram / Home Assistant Webhook URL"))}" style="flex:1" />
          </div>
          <div id="v47-gw-msg" class="hint" style="margin-bottom:8px"></div>
          <div style="font-size:11.5px;font-weight:700;margin-bottom:4px;color:var(--muted)">${esc(t("v47GwRecentLbl", "Recent Rotations"))}</div>
          <div style="display:flex;flex-direction:column;gap:4px">${histRows || `<div class="hint">${esc(t("v47GwNoHist", "No rotation history yet."))}</div>`}</div>
        </div>
        <div class="settings-card" style="margin:0;text-align:center;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:8px">
          <div style="font-size:11px;letter-spacing:.1em;text-transform:uppercase;color:var(--accent);font-weight:700;display:inline-flex;align-items:center;gap:5px">${svgI("wifi", 13)} ${esc(t("v47GwLiveCardLbl", "Live Guest Wi-Fi Card"))}</div>
          <h2 style="margin:2px 0">${esc(c.ssid || "Guest-WiFi")}</h2>
          <div style="background:#fff;padding:12px;border-radius:12px;width:224px;height:224px;display:flex;align-items:center;justify-content:center;box-sizing:border-box">
            <img src="${qrUrl}" width="200" height="200" alt="Guest Wi-Fi QR" style="display:block;width:200px;height:200px" />
          </div>
          <div style="width:100%;box-sizing:border-box;font-family:ui-monospace,Consolas,monospace;font-size:17px;font-weight:700;padding:8px 12px;border-radius:8px;background:var(--surface,#0b1120);border:1px solid var(--border)">${esc(c.password || "")}</div>
          <div class="hint" style="font-size:11px;margin:0">${esc(t("v47GwUpdatedLbl", "Updated"))} ${esc((window.LanMapI18n?.formatTs?.(c.lastRotated) ?? (c.lastRotated || "").slice(0, 16).replace("T", " ")))}</div>
          <div style="display:flex;gap:6px;justify-content:center;align-items:center;flex-wrap:wrap">
            <select id="v47-gw-plang" class="btn xs" title="Poster Language">
              ${[["en","English"],["fi","Suomi"],["sv","Svenska"],["de","Deutsch"],["fr","Français"],["es","Español"],["it","Italiano"],["pt","Português"],["nl","Nederlands"],["pl","Polski"],["cs","Čeština"],["da","Dansk"],["nb","Norsk"],["et","Eesti"],["lv","Latviešu"],["lt","Lietuvių"],["hu","Magyar"],["sk","Slovenčina"],["sl","Slovenščina"],["bg","Български"],["el","Ελληνικά"],["uk","Українська"],["sr","Srpski"],["sq","Shqip"],["is","Íslenska"],["ga","Gaeilge"],["mt","Malti"],["ja","日本語"],["ko","한국어"],["hi","हिन्दी"],["th","ไทย"]].map(([code, nm]) => `<option value="${code}" ${selLang === code ? "selected" : ""}>${nm}</option>`).join("")}
            </select>
            <a id="v47-gw-poster-link" href="/api/v47/guest-wifi/poster?lang=${encodeURIComponent(selLang)}" target="_blank" class="btn xs primary" style="text-decoration:none;display:inline-flex;align-items:center;gap:4px">${svgI("printer", 12)} ${esc(t("v47GuestPosterBtn", "Open Lobby / Print Poster"))}</a>
            <a id="v47-gw-pdf-link" href="${pdfPath}" target="_blank" class="btn xs" style="text-decoration:none;display:inline-flex;align-items:center;gap:4px">${svgI("fileText", 12)} ${esc(t("v52GwPdfBtn", "A4 PDF"))}</a>
            <a id="v47-gw-screen-link" href="${screenPath}" target="_blank" class="btn xs" style="text-decoration:none;display:inline-flex;align-items:center;gap:4px">${svgI("monitor", 12)} ${esc(t("v52GwScreenBtn", "Infoscreen"))}</a>
          </div>
        </div>
      </div>

      <div class="settings-card" style="margin:14px 0 0">
        <div class="settings-card-head">
          <h3 style="display:inline-flex;align-items:center;gap:6px">${svgI("monitor", 16)} ${esc(t("v52GwDeliveryTitle", "Automated Printing, Signage FTP/SFTP Push & Public Infoscreen"))}</h3>
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            <button type="button" class="btn xs" id="v52-gw-test-print">${svgI("printer", 12)} ${esc(t("v52GwTestPrintBtn", "Test Print Now"))}</button>
            <button type="button" class="btn xs" id="v52-gw-test-ftp">${svgI("upload", 12)} ${esc(t("v52GwTestFtpBtn", "Push Signage Now"))}</button>
            <button type="button" class="btn xs primary" id="v52-gw-save2">${svgI("save", 12)} ${esc(t("v24SaveBtn", "Save"))}</button>
          </div>
        </div>
        <p class="hint" style="margin-bottom:10px">${esc(t("v52GwDeliveryHint", "Expose zero-login white-label lobby TV / infoscreen endpoints, schedule morning QR sheet auto-printing (IPP :631, RAW :9100, CUPS, Windows), and push fresh PNG/SVG posters to external digital signage via FTP/FTPS/SFTP."))}</p>

        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:12px;align-items:stretch">
          <!-- Public Infoscreen -->
          <div style="padding:12px;border:1px solid var(--border);border-radius:10px;background:var(--surface,#0b1120);display:flex;flex-direction:column;gap:8px">
            <div style="font-size:12px;font-weight:700;display:inline-flex;align-items:center;gap:6px">${svgI("monitor", 13)} ${esc(t("v52GwInfoHdr", "Public Infoscreen & Image Endpoints"))}</div>
            <label class="check-row" style="font-size:12px">
              <input id="v52-gw-pub" type="checkbox" ${c.publicInfoscreen !== false ? "checked" : ""} />
              <span>${esc(t("v52GwPubLbl", "Allow public zero-login access (/guest-wifi/*)"))}</span>
            </label>
            <div class="v24-row" style="gap:6px;align-items:center">
              <select id="v52-gw-theme" class="btn xs" style="flex:1">
                <option value="dark" ${selTheme === "dark" ? "selected" : ""}>${esc(t("v52GwThemeDark", "Dark Theme"))}</option>
                <option value="light" ${selTheme === "light" ? "selected" : ""}>${esc(t("v52GwThemeLight", "Light Theme"))}</option>
              </select>
              <input id="v52-gw-refresh" type="number" min="30" max="3600" value="${Number(c.infoscreenRefreshSec || 300)}" title="Auto-refresh (sec)" style="width:76px" />
              <span class="hint" style="font-size:11px;margin:0">sec</span>
            </div>
            <div style="display:flex;flex-direction:column;gap:5px;font-size:11.5px;margin-top:auto">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:6px">
                <a href="${screenPath}" target="_blank" style="color:var(--accent);text-decoration:none;overflow:hidden;text-overflow:ellipsis"><code>/guest-wifi/screen</code></a>
                <button type="button" class="btn xs v52-copy-url" data-url="${esc(origin + screenPath)}" title="Copy URL">${svgI("copy", 12)}</button>
              </div>
              <div style="display:flex;justify-content:space-between;align-items:center;gap:6px">
                <a href="${svgPath}" target="_blank" style="color:var(--accent);text-decoration:none"><code>/guest-wifi/qr.svg</code></a>
                <button type="button" class="btn xs v52-copy-url" data-url="${esc(origin + svgPath)}" title="Copy URL">${svgI("copy", 12)}</button>
              </div>
              <div style="display:flex;justify-content:space-between;align-items:center;gap:6px">
                <a href="${pngPath}" target="_blank" style="color:var(--accent);text-decoration:none"><code>/guest-wifi/qr.png</code></a>
                <button type="button" class="btn xs v52-copy-url" data-url="${esc(origin + pngPath)}" title="Copy URL">${svgI("copy", 12)}</button>
              </div>
            </div>
          </div>

          <!-- Cron Schedule & Auto-Print -->
          <div style="padding:12px;border:1px solid var(--border);border-radius:10px;background:var(--surface,#0b1120);display:flex;flex-direction:column;gap:8px">
            <div style="font-size:12px;font-weight:700;display:inline-flex;align-items:center;gap:6px">${svgI("printer", 13)} ${esc(t("v52GwPrintHdr", "Cron Schedule & Auto-Print"))}</div>
            <div class="v24-row" style="gap:8px;align-items:center">
              <label class="check-row" style="font-size:12px;white-space:nowrap">
                <input id="v52-gw-sched-en" type="checkbox" ${c.autoScheduleEnabled ? "checked" : ""} />
                <span>${esc(t("v52GwCronLbl", "Schedule"))}</span>
              </label>
              <input id="v52-gw-cron" type="text" value="${esc(c.autoScheduleCron || "06:00")}" placeholder="06:00 or 0 6 * * 1-5" style="flex:1;min-width:110px" />
            </div>
            <div style="display:flex;gap:12px;flex-wrap:wrap;font-size:11.5px">
              <label class="check-row"><input id="v52-gw-arot" type="checkbox" ${c.autoRotateOnSchedule !== false ? "checked" : ""} /><span>${esc(t("v52GwAutoRot", "Rotate"))}</span></label>
              <label class="check-row"><input id="v52-gw-aprint" type="checkbox" ${c.autoPrintOnRotate ? "checked" : ""} /><span>${esc(t("v52GwAutoPrint", "Auto-Print"))}</span></label>
              <label class="check-row"><input id="v52-gw-aftp" type="checkbox" ${c.autoFtpOnRotate ? "checked" : ""} /><span>${esc(t("v52GwAutoFtp", "Auto-FTP"))}</span></label>
            </div>
            <div class="v24-row" style="margin-bottom:6px;gap:6px">
              <select id="v52-gw-pmode" class="btn xs" style="flex:1">
                <option value="ipp" ${c.printMode === "ipp" ? "selected" : ""}>IPP (:631) / CUPS</option>
                <option value="raw9100" ${c.printMode === "raw9100" ? "selected" : ""}>RAW TCP (:9100)</option>
                <option value="cups_lp" ${c.printMode === "cups_lp" ? "selected" : ""}>Linux CUPS (lp)</option>
                <option value="windows" ${c.printMode === "windows" ? "selected" : ""}>Windows Printer</option>
              </select>
              <select id="v52-gw-pfmt" class="btn xs" style="width:92px">
                <option value="pdf" ${c.printFormat !== "ps" && c.printFormat !== "png" ? "selected" : ""}>PDF</option>
                <option value="ps" ${c.printFormat === "ps" ? "selected" : ""}>PostScript</option>
                <option value="png" ${c.printFormat === "png" ? "selected" : ""}>PNG</option>
              </select>
            </div>
            <input id="v52-gw-ptarget" type="text" value="${esc(c.printTarget || "")}" placeholder="http://192.168.1.50:631/ipp/print or 192.168.1.50:9100" style="width:100%;margin-bottom:4px" />
            <div class="hint" style="font-size:10.5px">${c.lastPrintStatus ? esc(c.lastPrintStatus) + (c.lastPrintAt ? " · " + esc((window.LanMapI18n?.formatTs?.(c.lastPrintAt) ?? c.lastPrintAt.slice(0, 16).replace("T", " "))) : "") : esc(t("v52GwNoPrintYet", "No print job sent yet."))}</div>
          </div>

          <!-- FTP / FTPS / SFTP Push -->
          <div style="padding:12px;border:1px solid var(--border);border-radius:10px;background:var(--surface,#0b1120);display:flex;flex-direction:column;gap:8px">
            <div style="font-size:12px;font-weight:700;display:inline-flex;align-items:center;gap:6px">${svgI("upload", 13)} ${esc(t("v52GwFtpHdr", "Digital Signage FTP / FTPS / SFTP Push"))}</div>
            <div class="v24-row" style="gap:6px">
              <select id="v52-gw-fproto" class="btn xs" style="width:78px">
                <option value="ftp" ${c.ftpProtocol === "ftp" ? "selected" : ""}>FTP</option>
                <option value="ftps" ${c.ftpProtocol === "ftps" ? "selected" : ""}>FTPS</option>
                <option value="sftp" ${c.ftpProtocol === "sftp" ? "selected" : ""}>SFTP</option>
              </select>
              <input id="v52-gw-fhost" type="text" value="${esc(c.ftpHost || "")}" placeholder="signage.lan" style="flex:1;min-width:110px" />
              <input id="v52-gw-fport" type="number" value="${Number(c.ftpPort || 21)}" style="width:66px" />
            </div>
            <div class="v24-row" style="margin-bottom:6px;gap:6px">
              <input id="v52-gw-fuser" type="text" value="${esc(c.ftpUser || "")}" placeholder="${esc(t("v52GwUserPh", "Username"))}" style="flex:1" />
              <input id="v52-gw-fpass" type="password" value="${esc(c.ftpPass || "")}" placeholder="${esc(t("v52GwPassPh", "Password"))}" style="flex:1" />
            </div>
            <div class="v24-row" style="margin-bottom:4px;gap:6px">
              <input id="v52-gw-fdir" type="text" value="${esc(c.ftpRemoteDir || "/")}" placeholder="/signage" style="flex:1" />
              <input id="v52-gw-fname" type="text" value="${esc(c.ftpFilename || "guest-wifi")}" placeholder="guest-wifi" style="width:94px" />
              <select id="v52-gw-ffmt" class="btn xs" style="width:76px">
                <option value="png" ${c.ftpFormat === "png" ? "selected" : ""}>PNG</option>
                <option value="svg" ${c.ftpFormat === "svg" ? "selected" : ""}>SVG</option>
                <option value="both" ${c.ftpFormat === "both" ? "selected" : ""}>PNG+SVG</option>
              </select>
            </div>
            <div class="hint" style="font-size:10.5px">${c.lastFtpStatus ? esc(c.lastFtpStatus) + (c.lastFtpAt ? " · " + esc((window.LanMapI18n?.formatTs?.(c.lastFtpAt) ?? c.lastFtpAt.slice(0, 16).replace("T", " "))) : "") : esc(t("v52GwNoFtpYet", "No signage push sent yet."))}</div>
          </div>
        </div>
        <div id="v52-gw-deliv-msg" class="hint" style="margin-top:8px"></div>
      </div>
    `;

    const msg = body.querySelector("#v47-gw-msg");
    wireDepJumps(body);
    body.querySelector("#v47-gw-rtype")?.addEventListener("change", (e) => {
      const row = body.querySelector("#v47-gw-owrt-row");
      if (row) row.style.display = e.target.value === "openwrt" ? "flex" : "none";
    });
    body.querySelector("#v47-gw-plang")?.addEventListener("change", (e) => {
      const lg = encodeURIComponent(e.target.value);
      const th = encodeURIComponent(body.querySelector("#v52-gw-theme")?.value || "dark");
      const a = body.querySelector("#v47-gw-poster-link");
      if (a) a.href = `/api/v47/guest-wifi/poster?lang=${lg}`;
      const p = body.querySelector("#v47-gw-pdf-link");
      if (p) p.href = `/api/v47/guest-wifi/poster.pdf?lang=${lg}`;
      const s = body.querySelector("#v47-gw-screen-link");
      if (s) s.href = `/guest-wifi/screen?lang=${lg}&theme=${th}`;
    });
    const collect = () => ({
      ssid: body.querySelector("#v47-gw-ssid")?.value?.trim(),
      rotation: body.querySelector("#v47-gw-rot")?.value,
      wordStyle: body.querySelector("#v47-gw-style")?.value,
      posterLang: body.querySelector("#v47-gw-plang")?.value || "en",
      routerType: body.querySelector("#v47-gw-rtype")?.value,
      routerUrl: body.querySelector("#v47-gw-rurl")?.value?.trim(),
      routerUser: body.querySelector("#v47-gw-ruser")?.value?.trim(),
      routerPass: body.querySelector("#v47-gw-rpass")?.value,
      openwrtIface: body.querySelector("#v47-gw-oif")?.value?.trim(),
      notifyWebhook: body.querySelector("#v47-gw-wh")?.value?.trim(),
      publicInfoscreen: !!body.querySelector("#v52-gw-pub")?.checked,
      infoscreenTheme: body.querySelector("#v52-gw-theme")?.value || "dark",
      infoscreenRefreshSec: Number(body.querySelector("#v52-gw-refresh")?.value || 300),
      autoScheduleEnabled: !!body.querySelector("#v52-gw-sched-en")?.checked,
      autoScheduleCron: body.querySelector("#v52-gw-cron")?.value?.trim() || "06:00",
      autoRotateOnSchedule: !!body.querySelector("#v52-gw-arot")?.checked,
      autoPrintOnRotate: !!body.querySelector("#v52-gw-aprint")?.checked,
      autoFtpOnRotate: !!body.querySelector("#v52-gw-aftp")?.checked,
      printMode: body.querySelector("#v52-gw-pmode")?.value || "ipp",
      printFormat: body.querySelector("#v52-gw-pfmt")?.value || "pdf",
      printTarget: body.querySelector("#v52-gw-ptarget")?.value?.trim() || "",
      ftpProtocol: body.querySelector("#v52-gw-fproto")?.value || "ftp",
      ftpHost: body.querySelector("#v52-gw-fhost")?.value?.trim() || "",
      ftpPort: Number(body.querySelector("#v52-gw-fport")?.value || 21),
      ftpUser: body.querySelector("#v52-gw-fuser")?.value?.trim() || "",
      ftpPass: body.querySelector("#v52-gw-fpass")?.value || "",
      ftpRemoteDir: body.querySelector("#v52-gw-fdir")?.value?.trim() || "/",
      ftpFilename: body.querySelector("#v52-gw-fname")?.value?.trim() || "guest-wifi",
      ftpFormat: body.querySelector("#v52-gw-ffmt")?.value || "png",
    });
    const doSave = async () => {
      try {
        await fetchJson("/api/v47/guest-wifi", { method: "POST", headers: adminHeaders(), body: JSON.stringify(collect()) });
        if (msg) msg.textContent = t("v24SavedOk", "✓ Saved.");
        renderGuestWifiStudio(body);
      } catch (e) { if (msg) msg.textContent = "❌ " + trMsg(e.message); }
    };
    body.querySelector("#v47-gw-save")?.addEventListener("click", doSave);
    body.querySelector("#v52-gw-save2")?.addEventListener("click", doSave);
    body.querySelectorAll(".v52-copy-url").forEach((btn) => {
      btn.addEventListener("click", () => {
        const u = btn.dataset.url || "";
        if (navigator.clipboard && u) navigator.clipboard.writeText(u).catch(() => {});
        const dm = body.querySelector("#v52-gw-deliv-msg");
        if (dm) dm.textContent = `📋 ${u}`;
      });
    });
    body.querySelector("#v52-gw-test-print")?.addEventListener("click", async () => {
      const dm = body.querySelector("#v52-gw-deliv-msg");
      if (dm) dm.textContent = "🖨️ …";
      try {
        await fetchJson("/api/v47/guest-wifi", { method: "POST", headers: adminHeaders(), body: JSON.stringify(collect()) });
        const r = await fetchJson("/api/v47/guest-wifi/print", { method: "POST", headers: adminHeaders(), body: "{}" });
        if (dm) dm.textContent = `✅ ${r.message || "Printed"}`;
        renderGuestWifiStudio(body);
      } catch (e) { if (dm) dm.textContent = "❌ " + trMsg(e.message); }
    });
    body.querySelector("#v52-gw-test-ftp")?.addEventListener("click", async () => {
      const dm = body.querySelector("#v52-gw-deliv-msg");
      if (dm) dm.textContent = "📤 …";
      try {
        await fetchJson("/api/v47/guest-wifi", { method: "POST", headers: adminHeaders(), body: JSON.stringify(collect()) });
        const r = await fetchJson("/api/v47/guest-wifi/ftp-push", { method: "POST", headers: adminHeaders(), body: "{}" });
        if (dm) dm.textContent = `✅ ${r.message || "Pushed"}`;
        renderGuestWifiStudio(body);
      } catch (e) { if (dm) dm.textContent = "❌ " + trMsg(e.message); }
    });
    body.querySelector("#v47-gw-rotate")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v47/guest-wifi", { method: "POST", headers: adminHeaders(), body: JSON.stringify(collect()) });
        const r = await fetchJson("/api/v47/guest-wifi/rotate", { method: "POST", headers: adminHeaders(), body: "{}" });
        renderGuestWifiStudio(body);
        setTimeout(() => {
          const m2 = body.querySelector("#v47-gw-msg");
          const parts = [r.routerStatus || "Rotated", r.notifyStatus, r.printStatus, r.ftpStatus].filter(Boolean);
          if (m2) m2.textContent = `✅ ${parts.join(" · ")}`;
        }, 120);
      } catch (e) { if (msg) msg.textContent = "❌ " + trMsg(e.message); }
    });
  }

  // ── Phase "Later Later": Interactive New-User Spotlight Onboarding Tour ───
  const TOUR_KEY = "lanmap_tour_done_v1";
  const TOUR_STEPS = [
    { sel: "#tab-map", titleKey: "v47TourS1Title", titleFb: "🗺️ Interactive Topology Map", bodyKey: "v47TourS1Body", bodyFb: "Drag devices, inspect links, view live Wi-Fi heatmaps, and click any device to open the Inspector." },
    { sel: "#v61-omni-btn", titleKey: "v47TourS2Title", titleFb: "🔍 Command Palette (Ctrl+K / ⌘K)", bodyKey: "v47TourS2Body", bodyFb: "Press Ctrl+K, ⌘K, or / anywhere to instantly jump to any IP, MAC, tab, setting, or NOC action." },
    { sel: "#tab-tools", titleKey: "v47TourS3Title", titleFb: "🧰 Dedicated Tools & Print Studio", bodyKey: "v47TourS3Body", bodyFb: "Access NOC utilities, the live QR & Cable Label Print Studio, Daily Guest Wi-Fi QR rotation, and Local AI Copilot." },
    { sel: "#tab-audit", titleKey: "v47TourS4Title", titleFb: "🛡️ Audit, Security & Compliance", bodyKey: "v47TourS4Body", bodyFb: "Review the Network Event Timeline, Firewall VLAN Matrix, Canary Port Trap, CVE Radar, and Cable Book." },
    { sel: "#tab-flows", titleKey: "v47TourS5Title", titleFb: "⚡ Visual Automation & Flows", bodyKey: "v47TourS5Body", bodyFb: "Build drag-and-drop self-healing workflows, Wake-on-LAN boot sequences, and SSH Key Vault scripts." },
    { sel: "#tab-settings", titleKey: "v47TourS6Title", titleFb: "⚙️ Categorized Settings Hub", bodyKey: "v47TourS6Body", bodyFb: "Configure routers, SQL Business Mode, Local AI / Ollama, integrations, and security — all searchable and protected in Read-Only mode." },
  ];

  function startOnboardingTour(force = false) {
    if (!force && localStorage.getItem(TOUR_KEY) === "1") return;
    let idx = 0;
    document.getElementById("v47-tour-overlay")?.remove();
    const ov = document.createElement("div");
    ov.id = "v47-tour-overlay";
    ov.style.cssText = "position:fixed;inset:0;z-index:99990;background:rgba(2,6,23,.62);pointer-events:auto";
    document.body.appendChild(ov);

    const ring = document.createElement("div");
    ring.style.cssText = "position:fixed;z-index:99991;border:2px solid #38bdf8;border-radius:10px;box-shadow:0 0 0 4px rgba(56,189,248,.28);pointer-events:none;transition:all .2s ease";
    ov.appendChild(ring);

    const pop = document.createElement("div");
    pop.style.cssText = "position:fixed;z-index:99992;width:min(360px,90vw);background:var(--panel,#111827);color:var(--text,#f8fafc);border:1px solid #38bdf8;border-radius:12px;padding:14px 16px;box-shadow:0 18px 50px rgba(0,0,0,.6)";
    ov.appendChild(pop);

    const finish = () => {
      try { localStorage.setItem(TOUR_KEY, "1"); } catch (_) {}
      ov.remove();
    };

    const showStep = () => {
      const st = TOUR_STEPS[idx];
      const el = document.querySelector(st.sel);
      if (el) {
        const r = el.getBoundingClientRect();
        ring.style.display = "block";
        ring.style.left = `${Math.max(4, r.left - 4)}px`;
        ring.style.top = `${Math.max(4, r.top - 4)}px`;
        ring.style.width = `${r.width + 8}px`;
        ring.style.height = `${r.height + 8}px`;
        const px = Math.min(window.innerWidth - 375, Math.max(12, r.left));
        const py = Math.min(window.innerHeight - 190, r.bottom + 14);
        pop.style.left = `${px}px`;
        pop.style.top = `${py}px`;
      } else {
        ring.style.display = "none";
        pop.style.left = "50%";
        pop.style.top = "30%";
        pop.style.transform = "translateX(-50%)";
      }
      pop.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px">
          <h3 style="margin:0;font-size:14px;font-weight:700;display:inline-flex;align-items:center">${esc(t(st.titleKey, st.titleFb))}</h3>
          <span class="badge">${idx + 1} / ${TOUR_STEPS.length}</span>
        </div>
        <div style="font-size:12.5px;color:var(--muted);line-height:1.45;margin-bottom:12px">${esc(t(st.bodyKey, st.bodyFb))}</div>
        <div style="display:flex;justify-content:space-between;align-items:center">
          <button type="button" class="btn xs" id="v47-t-skip">${esc(t("v47TourSkipBtn", "Skip"))}</button>
          <div style="display:flex;gap:6px">
            ${idx > 0 ? `<button type="button" class="btn xs" id="v47-t-prev">←</button>` : ""}
            <button type="button" class="btn xs primary" id="v47-t-next">${idx === TOUR_STEPS.length - 1 ? `✓ ${esc(t("v47TourDoneBtn", "Finish"))}` : `${esc(t("v47TourNextBtn", "Next"))} →`}</button>
          </div>
        </div>
      `;
      pop.querySelector("#v47-t-skip")?.addEventListener("click", finish);
      pop.querySelector("#v47-t-prev")?.addEventListener("click", () => { idx = Math.max(0, idx - 1); showStep(); });
      pop.querySelector("#v47-t-next")?.addEventListener("click", () => {
        if (idx >= TOUR_STEPS.length - 1) finish();
        else { idx += 1; showStep(); }
      });
      window.LanMapIcons?.applyIcons?.();
    };
    showStep();
  }

  function refreshLanguage() {
    const tab = document.getElementById("tab-tools");
    if (tab) tab.textContent = window.LanMapI18n?.t?.("ids.tab-tools", "🧰 Tools") || "🧰 Tools";
    const tv = document.getElementById("tools-view");
    if (tv && !tv.classList.contains("hidden")) renderToolsView();
  }

  window.LanMapV47 = { renderToolsView, startOnboardingTour, refreshLanguage };

  function boot() {
    refreshLanguage();
    document.getElementById("tab-tools")?.addEventListener("click", renderToolsView);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();;

/* === lannoc-v48.js === */
/* LAN NOC v4.8 — Phase 7 Enterprise Ticketing, White-Label Branding & MSP Documentation Bridges:
 * 1. Company White-Label Branding (custom logo PNG/SVG/WebP/ICO + brand title/subtitle overwrite)
 * 2. Ticketing System API Integrations (Zendesk, Jira Service Management, Zoho Desk, Zammad)
 * 3. IT Glue MSP Documentation Integration (two-way sync + Device Inspector deep links)
 */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function adminHeaders() {
    const h = { "Content-Type": "application/json" };
    try {
      const tok = (sessionStorage.getItem("lanmap_auth_token_v1") || localStorage.getItem("lanmap_admin_token_v1")) || sessionStorage.getItem("lanmap_admin_token");
      if (tok) h["X-LanMap-Token"] = tok;
    } catch (_) {}
    return h;
  }

  async function fetchJson(url, opts) {
    const r = await fetch(url, opts);
    const txt = await r.text();
    let j = null;
    try { j = txt ? JSON.parse(txt) : {}; } catch (_) {}
    if (!r.ok) throw new Error((j && (j.error || j.message)) || `HTTP ${r.status}`);
    return j || {};
  }

  let _branding = null;
  let _itglueLinks = {};
  let _tickets = [];

  // ── 1. Apply Company White-Label Branding across UI ───────────────────────

  const DEFAULT_LOGO_SVG = '<svg width="22" height="22" viewBox="0 0 256 256" style="flex-shrink:0" aria-hidden="true"><rect x="12" y="12" width="232" height="232" rx="52" fill="#0f172a" stroke="#38bdf8" stroke-width="12"/><polygon points="76,88 180,88 128,178" fill="none" stroke="#38bdf8" stroke-width="12" stroke-linejoin="round"/><circle cx="76" cy="88" r="24" fill="#34d399" stroke="#0f172a" stroke-width="4"/><circle cx="180" cy="88" r="24" fill="#38bdf8" stroke="#0f172a" stroke-width="4"/><circle cx="128" cy="178" r="24" fill="#c084fc" stroke="#0f172a" stroke-width="4"/></svg>';

  function applyBrandingToDom(cfg) {
    _branding = cfg || null;
    const h1 = document.querySelector(".topbar h1, header h1");
    if (h1) {
      let slot = document.getElementById("lanmap-brand-slot");
      if (!slot) {
        slot = document.createElement("span");
        slot.id = "lanmap-brand-slot";
        slot.style.cssText = "display:inline-flex;align-items:center;gap:6px;vertical-align:middle";
        const first = h1.firstChild;
        if (first && first.nodeType === Node.TEXT_NODE) {
          slot.innerHTML = `${DEFAULT_LOGO_SVG}<span>LAN NOC</span>`;
          h1.replaceChild(slot, first);
          h1.insertBefore(document.createTextNode(" "), slot.nextSibling);
        } else {
          slot.innerHTML = `${DEFAULT_LOGO_SVG}<span>LAN NOC</span>`;
          h1.prepend(slot);
        }
      }
      if (cfg && cfg.enabled && (cfg.hasTopbarLogo || cfg.hasLogo || cfg.brandName)) {
        const name = cfg.brandName || "LAN NOC";
        const maxH = Math.max(16, Math.min(36, Number(cfg.topbarMaxHeightPx || 24)));
        const topUrl = cfg.topbarLogoUrl || cfg.logoUrl || "";
        const imgHtml = topUrl
          ? `<img src="${esc(topUrl)}" alt="${esc(name)}" style="max-height:${maxH}px;max-width:140px;width:auto;height:auto;object-fit:contain;border-radius:4px;vertical-align:middle;flex-shrink:0" />`
          : (cfg.hideDefaultIcon ? "" : DEFAULT_LOGO_SVG);
        slot.innerHTML = `${imgHtml}<span>${esc(name)}</span>`;
        document.title = cfg.brandSubtitle ? `${name} — ${cfg.brandSubtitle}` : `${name} — Network Operations`;
        const favUrl = cfg.faviconLogoUrl || topUrl;
        if (favUrl) {
          let fav = document.querySelector("link[rel='icon'], link[rel='shortcut icon']");
          if (!fav) {
            fav = document.createElement("link");
            fav.rel = "icon";
            document.head.appendChild(fav);
          }
          fav.href = favUrl;
        }
      } else {
        slot.innerHTML = `${DEFAULT_LOGO_SVG}<span>LAN NOC</span>`;
        document.title = "LAN NOC — Interactive Network Operations & Topology";
      }
    }
  }

  async function loadBranding() {
    try {
      const cfg = await fetchJson("/api/v48/branding");
      applyBrandingToDom(cfg);
      return cfg;
    } catch (_) {
      return null;
    }
  }

  function mountBrandingCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid || document.getElementById("settings-v48-branding-card")) return;
    const card = document.createElement("div");
    card.id = "settings-v48-branding-card";
    card.className = "settings-card";
    card.dataset.v26Cat = "appearance";
    const MINI_LOGO_SVG = `<svg width="14" height="14" viewBox="0 0 256 256" style="vertical-align:-2px;margin:0 2px;display:inline-block" aria-hidden="true"><rect x="12" y="12" width="232" height="232" rx="52" fill="#0f172a" stroke="#38bdf8" stroke-width="14"/><polygon points="76,88 180,88 128,178" fill="none" stroke="#38bdf8" stroke-width="14" stroke-linejoin="round"/><circle cx="76" cy="88" r="24" fill="#34d399" stroke="#0f172a" stroke-width="4"/><circle cx="180" cy="88" r="24" fill="#38bdf8" stroke="#0f172a" stroke-width="4"/><circle cx="128" cy="178" r="24" fill="#c084fc" stroke="#0f172a" stroke-width="4"/></svg>`;
    const swapLogo = (s) => esc(s).replace(/🗺️?/g, MINI_LOGO_SVG);
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🏢 ${esc(t("v48BrandTitle", "Company White-Label Branding"))}</h3>
        <div style="display:flex;gap:6px;flex-wrap:wrap">
          <button type="button" class="btn xs" id="v48-br-reset">↺ ${esc(t("v48BrandReset", "Reset to Default"))}</button>
          <button type="button" class="btn xs primary" id="v48-br-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
      </div>
      <p class="hint" style="margin:0 0 8px">${swapLogo(t("v48BrandDesc", "Upload your company logo (PNG, SVG, WebP, JPG, or ICO) and set a custom brand title to overwrite the default 🗺️ LAN NOC logo text, browser tab, reports, QR posters, and Wallboard TV header."))}</p>
      <div style="display:flex;align-items:center;gap:10px;margin-bottom:8px;padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--surface,var(--panel-2))">
        <div id="v48-br-preview" style="display:inline-flex;align-items:center;gap:6px;font-weight:700;font-size:14px">${DEFAULT_LOGO_SVG}<span>LAN NOC</span></div>
        <span class="hint" id="v48-br-status" style="margin-left:auto;font-size:11px"></span>
      </div>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px">
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px">
          <span>${esc(t("v48BrandNameLbl", "Custom Brand Title"))}</span>
          <input id="v48-br-name" type="text" placeholder="e.g. Acme Corp NOC" />
        </label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px">
          <span>${esc(t("v48BrandSubLbl", "Subtitle (Tab & Reports)"))}</span>
          <input id="v48-br-sub" type="text" placeholder="e.g. Managed Network Operations" />
        </label>
      </div>
      <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin-bottom:8px">
        <div style="padding:8px;border:1px solid var(--border);border-radius:8px;display:flex;flex-direction:column;gap:5px">
          <div style="font-size:11.5px;font-weight:700">1. ${esc(t("v48BrandSlotTop", "Topbar Logo"))}</div>
          <div class="hint" style="font-size:10.5px">${esc(t("v48BrandSlotTopHint", "Max 1 MB · ≤ 320×64 px (auto-capped at 140×36 px)"))}</div>
          <div id="v48-br-prev-top" style="min-height:28px;display:flex;align-items:center"></div>
          <div style="display:flex;gap:4px;flex-wrap:wrap">
            <label class="btn xs" style="cursor:pointer;display:inline-flex;align-items:center;gap:4px"><svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/></svg>${esc(t("v48BrandUploadShort", "Upload"))}<input id="v48-br-file-top" type="file" accept=".png,.svg,.webp,.jpg,.jpeg,image/*" style="display:none" /></label>
            <button type="button" class="btn xs" id="v48-br-rm-top" style="display:inline-flex;align-items:center"><svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6"/><path d="M14 11v6"/><path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/></svg></button>
          </div>
        </div>
        <div style="padding:8px;border:1px solid var(--border);border-radius:8px;display:flex;flex-direction:column;gap:5px">
          <div style="font-size:11.5px;font-weight:700">2. ${esc(t("v48BrandSlotRep", "Reports & Posters"))}</div>
          <div class="hint" style="font-size:10.5px">${esc(t("v48BrandSlotRepHint", "Max 3 MB · High-res PDF, Post-Mortem & QR Poster"))}</div>
          <div id="v48-br-prev-rep" style="min-height:28px;display:flex;align-items:center"></div>
          <div style="display:flex;gap:4px;flex-wrap:wrap">
            <label class="btn xs" style="cursor:pointer;display:inline-flex;align-items:center;gap:4px"><svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/></svg>${esc(t("v48BrandUploadShort", "Upload"))}<input id="v48-br-file-rep" type="file" accept=".png,.svg,.webp,.jpg,.jpeg,image/*" style="display:none" /></label>
            <button type="button" class="btn xs" id="v48-br-rm-rep" style="display:inline-flex;align-items:center"><svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6"/><path d="M14 11v6"/><path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/></svg></button>
          </div>
        </div>
        <div style="padding:8px;border:1px solid var(--border);border-radius:8px;display:flex;flex-direction:column;gap:5px">
          <div style="font-size:11.5px;font-weight:700">3. ${esc(t("v48BrandSlotFav", "Favicon / Icon"))}</div>
          <div class="hint" style="font-size:10.5px">${esc(t("v48BrandSlotFavHint", "Max 512 KB · Square 32×32–192×192 PNG/ICO/SVG"))}</div>
          <div id="v48-br-prev-fav" style="min-height:28px;display:flex;align-items:center"></div>
          <div style="display:flex;gap:4px;flex-wrap:wrap">
            <label class="btn xs" style="cursor:pointer;display:inline-flex;align-items:center;gap:4px"><svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/></svg>${esc(t("v48BrandUploadShort", "Upload"))}<input id="v48-br-file-fav" type="file" accept=".png,.svg,.ico,.webp,image/*" style="display:none" /></label>
            <button type="button" class="btn xs" id="v48-br-rm-fav" style="display:inline-flex;align-items:center"><svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6"/><path d="M14 11v6"/><path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/></svg></button>
          </div>
        </div>
      </div>
      <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:8px;font-size:11.5px">
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v48-br-en" /> ${esc(t("v48BrandEnable", "Enable White-Label"))}</label>
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v48-br-hideicon" checked /> ${swapLogo(t("v48BrandHideIcon", "Replace 🗺️ icon"))}</label>
        <label style="display:inline-flex;align-items:center;gap:6px">${esc(t("v48BrandMaxH", "Topbar Height"))}: <input id="v48-br-maxh" type="range" min="16" max="36" value="24" style="width:76px" /> <span id="v48-br-maxh-val">24px</span></label>
      </div>
      <div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:10px;font-size:11.5px">
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v48-br-rep" checked /> ${esc(t("v48BrandReports", "Executive & Post-Mortem Reports"))}</label>
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v48-br-pos" checked /> ${esc(t("v48BrandPosters", "Guest Wi-Fi QR Posters"))}</label>
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v48-br-tv" checked /> ${esc(t("v48BrandWallboard", "Wallboard TV Header"))}</label>
      </div>
    `;
    grid.appendChild(card);

    const pending = { topbar: "", report: "", favicon: "" };
    const updatePreview = (cfg) => {
      const prev = card.querySelector("#v48-br-preview");
      if (!prev) return;
      const en = card.querySelector("#v48-br-en")?.checked;
      const name = (card.querySelector("#v48-br-name")?.value || "").trim() || "LAN NOC";
      const sub = (card.querySelector("#v48-br-sub")?.value || "").trim();
      const hideIcon = card.querySelector("#v48-br-hideicon")?.checked;
      const maxH = Math.max(16, Math.min(36, Number(card.querySelector("#v48-br-maxh")?.value || 24)));
      const maxHLbl = card.querySelector("#v48-br-maxh-val");
      if (maxHLbl) maxHLbl.textContent = `${maxH}px`;
      const topSrc = pending.topbar || (cfg && cfg.hasTopbarLogo ? cfg.topbarLogoUrl : "");
      const repSrc = pending.report || (cfg && cfg.hasReportLogo ? cfg.reportLogoUrl : "");
      const favSrc = pending.favicon || (cfg && cfg.hasFaviconLogo ? cfg.faviconLogoUrl : "");
      if (topSrc || name !== "LAN NOC" || sub) {
        const icoHtml = topSrc
          ? `<img src="${esc(topSrc)}" style="max-height:${maxH}px;max-width:140px;object-fit:contain;border-radius:4px"/>`
          : (hideIcon ? "" : DEFAULT_LOGO_SVG);
        const subHtml = sub ? `<span class="hint" style="font-weight:400;font-size:11.5px;margin-left:4px">— ${esc(sub)}</span>` : "";
        prev.innerHTML = `${icoHtml}<span>${esc(name)}</span>${subHtml}`;
      } else {
        prev.innerHTML = `${DEFAULT_LOGO_SVG}<span>LAN NOC</span>`;
      }
      const pTop = card.querySelector("#v48-br-prev-top");
      const pRep = card.querySelector("#v48-br-prev-rep");
      const pFav = card.querySelector("#v48-br-prev-fav");
      if (pTop) pTop.innerHTML = topSrc ? `<img src="${esc(topSrc)}" style="max-height:24px;max-width:120px;object-fit:contain"/>` : `<span class="hint">—</span>`;
      if (pRep) pRep.innerHTML = repSrc ? `<img src="${esc(repSrc)}" style="max-height:32px;max-width:140px;object-fit:contain"/>` : `<span class="hint">${esc(t("v48BrandFallbackTop", "Uses Topbar Logo"))}</span>`;
      if (pFav) pFav.innerHTML = favSrc ? `<img src="${esc(favSrc)}" style="width:24px;height:24px;object-fit:contain"/>` : `<span class="hint">${esc(t("v48BrandFallbackTop", "Uses Topbar Logo"))}</span>`;
    };

    const hydrate = (cfg) => {
      if (!cfg) return;
      card.querySelector("#v48-br-en").checked = !!cfg.enabled;
      card.querySelector("#v48-br-name").value = cfg.brandName || "";
      card.querySelector("#v48-br-sub").value = cfg.brandSubtitle || "";
      card.querySelector("#v48-br-hideicon").checked = cfg.hideDefaultIcon !== false;
      card.querySelector("#v48-br-maxh").value = String(cfg.topbarMaxHeightPx || 24);
      card.querySelector("#v48-br-rep").checked = cfg.applyToReports !== false;
      card.querySelector("#v48-br-pos").checked = cfg.applyToPosters !== false;
      card.querySelector("#v48-br-tv").checked = cfg.applyToWallboard !== false;
      updatePreview(cfg);
    };

    loadBranding().then(hydrate);

    ["v48-br-name", "v48-br-sub", "v48-br-en", "v48-br-hideicon", "v48-br-maxh"].forEach((id) => {
      card.querySelector("#" + id)?.addEventListener("input", () => updatePreview(_branding));
      card.querySelector("#" + id)?.addEventListener("change", () => updatePreview(_branding));
    });

    const wireSlotUpload = (inputId, slot, maxBytes) => {
      card.querySelector("#" + inputId)?.addEventListener("change", (e) => {
        const file = e.target.files?.[0];
        if (!file) return;
        const st = card.querySelector("#v48-br-status");
        if (file.size > maxBytes) {
          st.textContent = `${slot}: max ${Math.round(maxBytes / 1024)} KB`;
          return;
        }
        const fr = new FileReader();
        fr.onload = () => {
          pending[slot] = String(fr.result || "");
          card.querySelector("#v48-br-en").checked = true;
          st.textContent = `${slot}: ${file.name} (${Math.round(file.size / 1024)} KB)`;
          updatePreview(_branding);
        };
        fr.readAsDataURL(file);
      });
    };
    wireSlotUpload("v48-br-file-top", "topbar", 1 * 1024 * 1024);
    wireSlotUpload("v48-br-file-rep", "report", 3 * 1024 * 1024);
    wireSlotUpload("v48-br-file-fav", "favicon", 512 * 1024);

    card.querySelector("#v48-br-save")?.addEventListener("click", async () => {
      const st = card.querySelector("#v48-br-status");
      st.textContent = t("v24Saving", "Saving…");
      try {
        const payload = {
          enabled: card.querySelector("#v48-br-en").checked,
          brandName: card.querySelector("#v48-br-name").value,
          brandSubtitle: card.querySelector("#v48-br-sub").value,
          hideDefaultIcon: card.querySelector("#v48-br-hideicon").checked,
          topbarMaxHeightPx: Number(card.querySelector("#v48-br-maxh").value || 24),
          applyToReports: card.querySelector("#v48-br-rep").checked,
          applyToPosters: card.querySelector("#v48-br-pos").checked,
          applyToWallboard: card.querySelector("#v48-br-tv").checked,
        };
        if (pending.topbar) payload.topbarLogoDataUrl = pending.topbar;
        if (pending.report) payload.reportLogoDataUrl = pending.report;
        if (pending.favicon) payload.faviconLogoDataUrl = pending.favicon;
        const res = await fetchJson("/api/v48/branding", { method: "POST", headers: adminHeaders(), body: JSON.stringify(payload) });
        pending.topbar = pending.report = pending.favicon = "";
        applyBrandingToDom(res);
        hydrate(res);
        st.textContent = t("v48SavedOk", "Saved ✓");
      } catch (err) {
        st.textContent = err.message;
      }
    });

    const wireSlotRm = (btnId, slot, key) => {
      card.querySelector("#" + btnId)?.addEventListener("click", async () => {
        pending[slot] = "";
        const res = await fetchJson("/api/v48/branding", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ [key]: true }) });
        applyBrandingToDom(res);
        hydrate(res);
      });
    };
    wireSlotRm("v48-br-rm-top", "topbar", "removeTopbarLogo");
    wireSlotRm("v48-br-rm-rep", "report", "removeReportLogo");
    wireSlotRm("v48-br-rm-fav", "favicon", "removeFaviconLogo");

    card.querySelector("#v48-br-reset")?.addEventListener("click", async () => {
      pending.topbar = pending.report = pending.favicon = "";
      const res = await fetchJson("/api/v48/branding/reset", { method: "POST", headers: adminHeaders(), body: "{}" });
      applyBrandingToDom(res);
      hydrate(res);
      card.querySelector("#v48-br-status").textContent = t("v48BrandResetDone", "Reset to default ✓");
    });
  }

  // ── 2. Ticketing System API Integrations (Zendesk, Jira, Zoho, Zammad) ────

  function mountTicketingCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid || document.getElementById("settings-v48-ticketing-card")) return;
    const card = document.createElement("div");
    card.id = "settings-v48-ticketing-card";
    card.className = "settings-card";
    card.dataset.v26Cat = "rmm";
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🎫 ${esc(t("v48TicketTitle", "Ticketing System Integrations (Zendesk / Jira / Zoho / Zammad)"))}</h3>
        <button type="button" class="btn xs" id="v48-tk-test">🔌 ${esc(t("v48TestConn", "Test Connection"))}</button>
      </div>
      <p class="hint" style="margin:0 0 8px">${esc(t("v48TicketDesc", "Auto-create, deduplicate, and auto-resolve helpdesk tickets from critical outages, SSL/Config Drift findings, and Automation Flows. Supports \${ENV:VAR} secrets."))}</p>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px">
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px">
          <span>${esc(t("v48TkProv", "Provider"))}</span>
          <select id="v48-tk-prov">
            <option value="zendesk">Zendesk</option>
            <option value="jira">Jira Service Management</option>
            <option value="zoho">Zoho Desk</option>
            <option value="zammad">Zammad</option>
          </select>
        </label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px">
          <span>${esc(t("v48TkUrl", "Base URL"))}</span>
          <input id="v48-tk-url" type="text" placeholder="https://company.zendesk.com" />
        </label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px">
          <span>${esc(t("v48TkEmail", "Agent Email / User"))}</span>
          <input id="v48-tk-email" type="text" placeholder="noc@company.com" />
        </label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px">
          <span>${esc(t("v48TkToken", "API Token"))}</span>
          <input id="v48-tk-tok" type="password" placeholder="••••••••" />
        </label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px">
          <span>${esc(t("v48TkProj", "Project Key / Dept / Group"))}</span>
          <input id="v48-tk-proj" type="text" placeholder="NOC / Users / OrgID" />
        </label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px">
          <span>${esc(t("v48TkPrio", "Default Priority"))}</span>
          <select id="v48-tk-prio">
            <option value="urgent">Urgent</option>
            <option value="high">High</option>
            <option value="normal">Normal</option>
            <option value="low">Low</option>
          </select>
        </label>
      </div>
      <div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:8px;font-size:11.5px">
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v48-tk-en" /> ${esc(t("v48Enabled", "Enabled"))}</label>
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v48-tk-auto" checked /> ${esc(t("v48TkAutoCreate", "Auto-create on outage"))}</label>
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v48-tk-res" checked /> ${esc(t("v48TkAutoResolve", "Auto-resolve on recovery"))}</label>
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v48-tk-dedup" checked /> ${esc(t("v48TkDedup", "Deduplicate open tickets"))}</label>
      </div>
      <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin-bottom:8px">
        <button type="button" class="btn xs primary" id="v48-tk-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        <button type="button" class="btn xs" id="v48-tk-new">＋ ${esc(t("v48TkCreateManual", "Create Ticket"))}</button>
        <span class="hint" id="v48-tk-status" style="font-size:11px"></span>
      </div>
      <div id="v48-tk-list" style="max-height:190px;overflow:auto;font-size:11.5px;border-top:1px solid var(--border);padding-top:6px"></div>
    `;
    grid.appendChild(card);

    const renderList = () => {
      const box = card.querySelector("#v48-tk-list");
      if (!box) return;
      if (!_tickets.length) {
        box.innerHTML = `<div class="hint">${esc(t("v48TkEmpty", "No tickets logged yet."))}</div>`;
        return;
      }
      box.innerHTML = _tickets.slice(0, 15).map((tk) => `
        <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:4px 0;border-bottom:1px solid var(--border)">
          <div style="min-width:0">
            <span class="badge" style="color:${tk.status === "open" ? "#f59e0b" : "#22c55e"}">${esc(tk.status)}</span>
            <b>${esc(tk.subject)}</b> ${tk.remoteId ? `<span class="hint">#${esc(tk.remoteId)}</span>` : ""}
            <div class="hint" style="font-size:10.5px">${esc(tk.provider)} · ${esc(tk.nodeIp || tk.source)} · ${esc(tk.note || "")}</div>
          </div>
          <div style="display:flex;gap:4px;flex-shrink:0">
            ${tk.remoteUrl ? `<a class="btn xs" href="${esc(tk.remoteUrl)}" target="_blank" rel="noopener">↗</a>` : ""}
            ${tk.status === "open" ? `<button type="button" class="btn xs v48-tk-resbtn" data-id="${esc(tk.id)}">✓</button>` : ""}
          </div>
        </div>
      `).join("");
      box.querySelectorAll(".v48-tk-resbtn").forEach((b) => {
        b.addEventListener("click", async () => {
          await fetchJson("/api/v48/ticketing/resolve", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id }) });
          await loadTickets();
        });
      });
    };

    const loadTickets = async () => {
      try {
        const res = await fetchJson("/api/v48/ticketing/tickets");
        _tickets = res.tickets || [];
        renderList();
      } catch (_) {}
    };

    fetchJson("/api/v48/ticketing/config").then((c) => {
      card.querySelector("#v48-tk-en").checked = !!c.enabled;
      card.querySelector("#v48-tk-prov").value = c.provider || "zendesk";
      card.querySelector("#v48-tk-url").value = c.baseUrl || "";
      card.querySelector("#v48-tk-email").value = c.email || "";
      card.querySelector("#v48-tk-tok").placeholder = c.apiTokenMasked || "API Token";
      card.querySelector("#v48-tk-proj").value = c.projectKey || "";
      card.querySelector("#v48-tk-prio").value = c.defaultPriority || "high";
      card.querySelector("#v48-tk-auto").checked = c.autoCreateOnOutage !== false;
      card.querySelector("#v48-tk-res").checked = c.autoResolveOnRecovery !== false;
      card.querySelector("#v48-tk-dedup").checked = c.deduplicateOpen !== false;
    }).catch(() => {});
    loadTickets();

    card.querySelector("#v48-tk-save")?.addEventListener("click", async () => {
      const st = card.querySelector("#v48-tk-status");
      try {
        await fetchJson("/api/v48/ticketing/config", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            enabled: card.querySelector("#v48-tk-en").checked,
            provider: card.querySelector("#v48-tk-prov").value,
            baseUrl: card.querySelector("#v48-tk-url").value,
            email: card.querySelector("#v48-tk-email").value,
            apiToken: card.querySelector("#v48-tk-tok").value,
            projectKey: card.querySelector("#v48-tk-proj").value,
            defaultPriority: card.querySelector("#v48-tk-prio").value,
            autoCreateOnOutage: card.querySelector("#v48-tk-auto").checked,
            autoResolveOnRecovery: card.querySelector("#v48-tk-res").checked,
            deduplicateOpen: card.querySelector("#v48-tk-dedup").checked,
          }),
        });
        st.textContent = t("v48SavedOk", "Saved ✓");
      } catch (e) { st.textContent = e.message; }
    });

    card.querySelector("#v48-tk-test")?.addEventListener("click", async () => {
      const st = card.querySelector("#v48-tk-status");
      st.textContent = "Testing…";
      try {
        const r = await fetchJson("/api/v48/ticketing/test", { method: "POST", headers: adminHeaders(), body: "{}" });
        st.textContent = `✓ ${r.provider}: ${r.identity}`;
      } catch (e) { st.textContent = `✕ ${e.message}`; }
    });

    card.querySelector("#v48-tk-new")?.addEventListener("click", async () => {
      const subj = window.prompt(t("v48TkPromptSubj", "Ticket subject:"), "LAN NOC Manual Incident");
      if (!subj) return;
      const desc = window.prompt(t("v48TkPromptDesc", "Description:"), "Created from LAN NOC Ticketing integration.") || "";
      await fetchJson("/api/v48/ticketing/create", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ subject: subj, description: desc, source: "manual" }) });
      await loadTickets();
    });
  }

  // ── 3. IT Glue MSP Documentation Integration ──────────────────────────────

  function mountItGlueCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid || document.getElementById("settings-v48-itglue-card")) return;
    const card = document.createElement("div");
    card.id = "settings-v48-itglue-card";
    card.className = "settings-card";
    card.dataset.v26Cat = "rmm";
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>📘 ${esc(t("v48ItgTitle", "IT Glue MSP Documentation Sync"))}</h3>
        <button type="button" class="btn xs" id="v48-itg-test">🔌 ${esc(t("v48TestConn", "Test Connection"))}</button>
      </div>
      <p class="hint" style="margin:0 0 8px">${esc(t("v48ItgDesc", "Two-way / scheduled sync of discovered devices, IPs, MACs, serials, VLANs, SSL certificates, and topology snapshots into IT Glue Organizations & Flexible Assets with 1-click Device Inspector deep links."))}</p>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px">
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px">
          <span>${esc(t("v48ItgRegion", "IT Glue Region"))}</span>
          <select id="v48-itg-reg">
            <option value="eu">EU (api.eu.itglue.com)</option>
            <option value="us">US (api.itglue.com)</option>
            <option value="au">AU (api.au.itglue.com)</option>
          </select>
        </label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px">
          <span>${esc(t("v48ItgKey", "API Key"))}</span>
          <input id="v48-itg-key" type="password" placeholder="ITG.••••••••" />
        </label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px">
          <span>${esc(t("v48ItgOrgId", "Organization ID"))}</span>
          <input id="v48-itg-org" type="text" placeholder="e.g. 1234567" />
        </label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px">
          <span>${esc(t("v48ItgInterval", "Sync Interval (min)"))}</span>
          <input id="v48-itg-int" type="number" min="5" max="1440" value="60" />
        </label>
      </div>
      <div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:8px;font-size:11.5px">
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v48-itg-en" /> ${esc(t("v48Enabled", "Enabled"))}</label>
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v48-itg-dev" checked /> ${esc(t("v48ItgDevices", "Devices"))}</label>
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v48-itg-vlan" checked /> VLANs</label>
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v48-itg-ssl" checked /> SSL</label>
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v48-itg-svg" checked /> Topology SVG</label>
      </div>
      <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap">
        <button type="button" class="btn xs primary" id="v48-itg-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        <button type="button" class="btn xs" id="v48-itg-dry">👁️ ${esc(t("v48DryPreview", "Preview Sync"))}</button>
        <button type="button" class="btn xs" id="v48-itg-sync">🔄 ${esc(t("v48SyncNow", "Sync Now"))}</button>
        <span class="hint" id="v48-itg-status" style="font-size:11px"></span>
      </div>
    `;
    grid.appendChild(card);

    fetchJson("/api/v48/itglue/config").then((c) => {
      card.querySelector("#v48-itg-en").checked = !!c.enabled;
      card.querySelector("#v48-itg-reg").value = c.region || "eu";
      card.querySelector("#v48-itg-key").placeholder = c.apiKeyMasked || "ITG.••••••••";
      card.querySelector("#v48-itg-org").value = c.organizationId || "";
      card.querySelector("#v48-itg-int").value = c.syncIntervalMin || 60;
      card.querySelector("#v48-itg-dev").checked = c.syncDevices !== false;
      card.querySelector("#v48-itg-vlan").checked = c.syncVlans !== false;
      card.querySelector("#v48-itg-ssl").checked = c.syncSsl !== false;
      card.querySelector("#v48-itg-svg").checked = c.syncTopologySvg !== false;
      if (c.lastSyncSummary) card.querySelector("#v48-itg-status").textContent = `${c.lastSyncSummary} (${c.linkedCount} linked)`;
    }).catch(() => {});

    fetchJson("/api/v48/itglue/links").then((r) => { _itglueLinks = r.links || {}; }).catch(() => {});

    card.querySelector("#v48-itg-save")?.addEventListener("click", async () => {
      const st = card.querySelector("#v48-itg-status");
      try {
        await fetchJson("/api/v48/itglue/config", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            enabled: card.querySelector("#v48-itg-en").checked,
            region: card.querySelector("#v48-itg-reg").value,
            apiKey: card.querySelector("#v48-itg-key").value,
            organizationId: card.querySelector("#v48-itg-org").value,
            syncIntervalMin: Number(card.querySelector("#v48-itg-int").value || 60),
            syncDevices: card.querySelector("#v48-itg-dev").checked,
            syncVlans: card.querySelector("#v48-itg-vlan").checked,
            syncSsl: card.querySelector("#v48-itg-ssl").checked,
            syncTopologySvg: card.querySelector("#v48-itg-svg").checked,
          }),
        });
        st.textContent = t("v48SavedOk", "Saved ✓");
      } catch (e) { st.textContent = e.message; }
    });

    card.querySelector("#v48-itg-test")?.addEventListener("click", async () => {
      const st = card.querySelector("#v48-itg-status");
      st.textContent = "Testing…";
      try {
        const r = await fetchJson("/api/v48/itglue/test", { method: "POST", headers: adminHeaders(), body: "{}" });
        st.textContent = `✓ Connected (${(r.organizations || []).length} orgs)`;
      } catch (e) { st.textContent = `✕ ${e.message}`; }
    });

    const doSync = async (dryRun) => {
      const st = card.querySelector("#v48-itg-status");
      st.textContent = dryRun ? "Previewing…" : "Syncing…";
      try {
        const r = await fetchJson("/api/v48/itglue/sync", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ dryRun }) });
        _itglueLinks = r.links || _itglueLinks;
        st.textContent = dryRun
          ? `Preview: ${r.deviceCount} devices · ${r.vlanCount} VLANs · ${r.sslCount} SSL`
          : `Synced ${r.syncedCount}/${r.deviceCount} devices${r.errors?.length ? ` (${r.errors.length} err)` : " ✓"}`;
      } catch (e) { st.textContent = `✕ ${e.message}`; }
    };
    card.querySelector("#v48-itg-dry")?.addEventListener("click", () => doSync(true));
    card.querySelector("#v48-itg-sync")?.addEventListener("click", () => doSync(false));
  }

  function boot() {
    loadBranding();
    mountBrandingCard();
    mountTicketingCard();
    mountItGlueCard();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 180));
  } else {
    setTimeout(boot, 180);
  }

  window.LanMapV48 = {
    getBranding: () => _branding,
    loadBranding,
    getItGlueLink: (nodeId) => _itglueLinks[nodeId] || null,
    getOpenTicketsForNode: (nodeId, nodeIp) => _tickets.filter((tk) => tk.status === "open" && ((nodeId && tk.nodeId === nodeId) || (nodeIp && tk.nodeIp === nodeIp))),
  };
})();;

/* === lannoc-v49.js === */
/* LAN NOC v4.9 — Phase 8 Spectrum, Presence, Energy, Crypto, CMDB, Post-Mortem & Audio Intelligence:
 * 1. Wi-Fi Channel Congestion & Neighbor AP Radar (Stats / Tools)
 * 2. Family / Presence & Screen-Time Dashboard (Tools / Stats)
 * 3. Real-Time Electricity Spot-Price Rack Cost Tracker (Stats)
 * 4. SSL/TLS & SSH Weak-Cipher / Expired-Key Scanner (Audit)
 * 5. NetBox / Snipe-IT Two-Way CMDB Sync (Settings → MSP & RMM)
 * 6. Automated Incident Post-Mortem Generator (Audit & Tools)
 * 7. NOC Audio / Voice Alerts & Wallboard Kiosk Chimes (Settings → Alerts & Wallboard)
 */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function adminHeaders() {
    const h = { "Content-Type": "application/json" };
    try {
      const tok = (sessionStorage.getItem("lanmap_auth_token_v1") || localStorage.getItem("lanmap_admin_token_v1")) || sessionStorage.getItem("lanmap_admin_token");
      if (tok) h["X-LanMap-Token"] = tok;
    } catch (_) {}
    return h;
  }

  async function fetchJson(url, opts) {
    const r = await fetch(url, opts);
    const txt = await r.text();
    let j = null;
    try { j = txt ? JSON.parse(txt) : {}; } catch (_) {}
    if (!r.ok) throw new Error((j && (j.error || j.message)) || `HTTP ${r.status}`);
    return j || {};
  }

  function ensureCard(gridId, cardId) {
    const grid = document.getElementById(gridId);
    if (!grid) return null;
    let card = document.getElementById(cardId);
    if (!card) {
      card = document.createElement("div");
      card.id = cardId;
      card.className = "stats-chart-card";
      grid.appendChild(card);
    }
    return card;
  }

  // ── 7. Web Audio API Synthesized Chimes + TTS Voice Alerts ────────────────

  let _audioCfg = null;

  function isQuietNow(cfg) {
    if (!cfg || !cfg.quietStart || !cfg.quietEnd) return false;
    const now = new Date();
    const cur = now.getHours() * 60 + now.getMinutes();
    const [sh, sm] = String(cfg.quietStart).split(":").map(Number);
    const [eh, em] = String(cfg.quietEnd).split(":").map(Number);
    const s = (sh || 0) * 60 + (sm || 0);
    const e = (eh || 0) * 60 + (em || 0);
    return s <= e ? (cur >= s && cur < e) : (cur >= s || cur < e);
  }

  function playChime(kind = "alert", force = false) {
    const cfg = _audioCfg || { enabled: true, chimesEnabled: true, volume: 0.6 };
    if (!force && (!cfg.enabled || !cfg.chimesEnabled || isQuietNow(cfg))) return;
    try {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return;
      const ctx = new AC();
      const gain = ctx.createGain();
      gain.gain.value = Math.max(0.05, Math.min(1, Number(cfg.volume ?? 0.6))) * 0.25;
      gain.connect(ctx.destination);
      const seq = kind === "critical" ? [880, 660, 880] : (kind === "recovery" ? [523, 659, 784] : [660, 880]);
      seq.forEach((freq, i) => {
        const osc = ctx.createOscillator();
        osc.type = kind === "critical" ? "sawtooth" : "sine";
        osc.frequency.value = freq;
        osc.connect(gain);
        const t0 = ctx.currentTime + i * 0.16;
        osc.start(t0);
        osc.stop(t0 + 0.14);
      });
    } catch (_) {}
  }

  function speakAlert(text, force = false) {
    const cfg = _audioCfg || {};
    if (!force && (!cfg.enabled || !cfg.ttsEnabled || isQuietNow(cfg))) return;
    try {
      if (!("speechSynthesis" in window)) return;
      const u = new SpeechSynthesisUtterance(String(text || "LAN NOC alert"));
      u.volume = Math.max(0.1, Math.min(1, Number(cfg.volume ?? 0.6)));
      window.speechSynthesis.cancel();
      window.speechSynthesis.speak(u);
    } catch (_) {}
  }

  // ── 1. Wi-Fi Channel Congestion & Neighbor AP Radar (Stats) ───────────────

  async function mountWifiRadarCard() {
    const card = ensureCard("stats-grid", "v49-wifi-radar-card");
    if (!card) return;
    let d = { aps: [], channels24: [], channels5: [], bestChannel24: 1, bestChannel5: 36, apCount: 0, source: "" };
    try { d = await fetchJson("/api/v49/wifi-radar"); } catch (_) {}
    const max24 = Math.max(100, ...(d.channels24 || []).map((c) => Number(c.score || 0)));
    const bars24 = (d.channels24 || []).map((c) => {
      const pct = Math.min(100, Math.round((Number(c.score || 0) / max24) * 100));
      const col = c.ch === d.bestChannel24 ? "#22c55e" : (pct > 65 ? "#ef4444" : (pct > 30 ? "#f59e0b" : "#38bdf8"));
      return `<div style="flex:1;display:flex;flex-direction:column;align-items:center;gap:2px" title="Ch ${c.ch}: ${c.score}">
        <div style="width:100%;height:48px;display:flex;align-items:flex-end;background:rgba(148,163,184,.1);border-radius:4px;overflow:hidden">
          <div style="width:100%;height:${Math.max(4, pct)}%;background:${col}"></div>
        </div>
        <span style="font-size:9.5px;color:${c.ch === d.bestChannel24 ? "#22c55e;font-weight:700" : "var(--muted)"}">${c.ch}</span>
      </div>`;
    }).join("");
    const apRows = (d.aps || []).slice(0, 8).map((a) => `
      <div style="display:flex;justify-content:space-between;gap:6px;padding:3px 0;border-bottom:1px solid var(--border);font-size:11px">
        <span><b>${esc(a.ssid)}</b> <span class="hint">(${esc(a.band)} · Ch ${a.channel})</span></span>
        <span class="badge">${a.signalPct}%</span>
      </div>
    `).join("");
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>📡 ${esc(t("v49WifiTitle", "Wi-Fi Channel Congestion Radar"))}</h3>
        <button type="button" class="btn xs" id="v49-wifi-ref">↻</button>
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:8px;font-size:11.5px;align-items:center">
        <span class="badge" style="color:#22c55e;border-color:#22c55e;display:inline-flex;align-items:center;gap:4px">${window.LanMapIcons?.svg?.("wifi", 12) || ""} ${esc(t("v49WifiBest24", "Best 2.4 GHz"))}: Ch ${d.bestChannel24}</span>
        <span class="badge" style="color:#38bdf8;border-color:#38bdf8;display:inline-flex;align-items:center;gap:4px">${window.LanMapIcons?.svg?.("wifi", 12) || ""} ${esc(t("v49WifiBest5", "Best 5 GHz"))}: Ch ${d.bestChannel5}</span>
        ${d.source && d.source !== "no_wifi_nic" ? `<span class="badge" style="font-size:10px">${esc(d.source.replace("host_nic", "NIC").replace("unifi", "UniFi").replace("router_ap", "Router/AP"))}</span>` : ""}
        <span class="hint" style="margin-left:auto">${d.apCount} APs</span>
      </div>
      <div style="display:flex;gap:3px;align-items:flex-end;margin-bottom:8px">${bars24}</div>
      <div style="max-height:130px;overflow:auto">${apRows || `<div class="hint">${esc(t("v49WifiNoNic", "No local Wi-Fi adapter or UniFi / Router radio telemetry detected yet."))}</div>`}</div>
    `;
    card.querySelector("#v49-wifi-ref")?.addEventListener("click", mountWifiRadarCard);
  }

  // ── 2. Family / Presence & Screen-Time Dashboard (Stats) ──────────────────

  async function mountPresenceCard() {
    const card = ensureCard("stats-grid", "v49-presence-card");
    if (!card) return;
    let d = { homeCount: 0, totalCount: 0, members: [], events: [] };
    try { d = await fetchJson("/api/v49/presence"); } catch (_) {}
    const rows = (d.members || []).map((m) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:4px 0;border-bottom:1px solid var(--border);font-size:11.5px">
        <span>
          <b style="color:${m.isHome ? "#22c55e" : "#94a3b8"}">●</b>
          <b>${esc(m.name)}</b> <span class="hint">${esc(m.device)} (${esc(m.ip || m.mac)})</span>
        </span>
        <div style="display:flex;align-items:center;gap:5px">
          <span class="badge">${m.minutesToday || 0}m</span>
          <button type="button" class="btn xs v49-pr-pause" data-id="${esc(m.id)}" data-paused="${m.paused ? "1" : "0"}">${m.paused ? "▶" : "⏸"}</button>
          <button type="button" class="btn xs v49-pr-del" data-id="${esc(m.id)}">✕</button>
        </div>
      </div>
    `).join("");
    const evs = (d.events || []).slice(0, 4).map((e) => `<div class="hint" style="font-size:10.5px">${esc(e.ts)} · ${esc(e.name)} ${e.event === "arrived" ? "🏠 arrived" : "🚪 departed"}</div>`).join("");
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>🏠 ${esc(t("v49PresTitle", "Family / Presence & Screen-Time"))} <span class="badge">${d.homeCount}/${d.totalCount}</span></h3>
        <div style="display:flex;gap:4px">
          <button type="button" class="btn xs primary" id="v49-pr-add">＋</button>
          <button type="button" class="btn xs" id="v49-pr-ref">↻</button>
        </div>
      </div>
      <div style="max-height:140px;overflow:auto;margin-bottom:6px">${rows || `<div class="hint">${esc(t("v49PresEmpty", "Add a phone/laptop IP or MAC to track arrival, departure, screen-time & parental pause."))}</div>`}</div>
      ${evs}
    `;
    card.querySelector("#v49-pr-ref")?.addEventListener("click", mountPresenceCard);
    card.querySelector("#v49-pr-add")?.addEventListener("click", async () => {
      const name = window.prompt(t("v49PresPromptName", "Person / Member name:"), "");
      if (!name) return;
      const ip = window.prompt(t("v49PresPromptIp", "Device IP (optional if MAC set):"), "") || "";
      const mac = window.prompt(t("v49PresPromptMac", "Device MAC (optional if IP set):"), "") || "";
      const haWebhookUrl = window.prompt(t("v49PresPromptHa", "Home Assistant Webhook URL (optional):"), "") || "";
      await fetchJson("/api/v49/presence/members", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ name, device: "Phone", ip, mac, haWebhookUrl }) });
      mountPresenceCard();
    });
    card.querySelectorAll(".v49-pr-pause").forEach((b) => {
      b.addEventListener("click", async () => {
        await fetchJson("/api/v49/presence/pause", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id, paused: b.dataset.paused !== "1" }) });
        mountPresenceCard();
      });
    });
    card.querySelectorAll(".v49-pr-del").forEach((b) => {
      b.addEventListener("click", async () => {
        await fetchJson("/api/v49/presence/members", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ deleteId: b.dataset.id }) });
        mountPresenceCard();
      });
    });
  }

  // ── 3. Real-Time Electricity Spot-Price Rack Cost Tracker (Stats) ─────────

  async function mountSpotPriceCard() {
    const card = ensureCard("stats-grid", "v49-spot-price-card");
    if (!card) return;
    let d = null;
    try { d = await fetchJson("/api/v49/spot-price"); } catch (_) { return; }
    const hours = d.hours || [];
    const maxC = Math.max(15, ...hours.map((h) => Number(h.totalCents || 0)));
    const bars = hours.map((h) => {
      const pct = Math.min(100, Math.round((Number(h.totalCents || 0) / maxC) * 100));
      const isNow = h.hour === d.currentHour;
      const col = isNow ? "#38bdf8" : (h.totalCents >= (d.config?.spikeThresholdCents || 25) ? "#ef4444" : "#22c55e");
      return `<div style="flex:1;height:44px;display:flex;align-items:flex-end;background:rgba(148,163,184,.08);border-radius:2px" title="${String(h.hour).padStart(2, "0")}:00 — ${h.totalCents} c/kWh">
        <div style="width:100%;height:${Math.max(4, pct)}%;background:${col};opacity:${isNow ? "1" : "0.75"}"></div>
      </div>`;
    }).join("");
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>⚡ ${esc(t("v49SpotTitle", "Electricity Spot-Price Rack Cost"))}</h3>
        <div style="display:flex;align-items:center;gap:4px">
          <select id="v49-sp-reg" style="padding:2px 5px;font-size:11px">
            ${["FI", "SE1", "SE2", "SE3", "SE4", "NO1", "NO2", "DK1", "DK2", "EE", "LV", "LT"].map((r) => `<option value="${r}" ${d.config?.region === r ? "selected" : ""}>${r}</option>`).join("")}
          </select>
          <button type="button" class="btn xs" id="v49-sp-ref">↻</button>
        </div>
      </div>
      <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:6px;text-align:center;margin-bottom:8px">
        <div style="padding:5px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v49SpotNow", "Now"))}</div><b style="color:${d.isSpike ? "#ef4444" : "#22c55e"}">${d.currentTotalCents} c</b></div>
        <div style="padding:5px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v49SpotToday", "Today"))}</div><b>€${d.eurToday}</b></div>
        <div style="padding:5px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v49SpotMonth", "Est/Mo"))}</div><b style="color:#38bdf8">€${d.eurMonthEst}</b></div>
        <div style="padding:5px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v41PwrLoad", "Load"))}</div><b>${d.totalWatts}W</b></div>
      </div>
      <div style="display:flex;gap:2px;align-items:flex-end;margin-bottom:4px">${bars}</div>
      <div class="hint" style="font-size:10.5px">${esc(d.source)} · ${esc(t("v49SpotSpike", "Spike alert"))} ≥ ${d.config?.spikeThresholdCents || 25} c/kWh ${d.isSpike ? "🚨" : "✓"}</div>
    `;
    card.querySelector("#v49-sp-ref")?.addEventListener("click", mountSpotPriceCard);
    card.querySelector("#v49-sp-reg")?.addEventListener("change", async (e) => {
      await fetchJson("/api/v49/spot-price/config", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ region: e.target.value }) });
      mountSpotPriceCard();
    });
  }

  // ── 4. SSL/TLS & SSH Weak-Cipher / Expired-Key Scanner (Audit) ────────────

  async function mountCryptoAuditCard() {
    const card = ensureCard("audit-grid", "v49-crypto-audit-card");
    if (!card) return;
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>🔐 ${esc(t("v49CryptoTitle", "SSL/TLS & SSH Weak-Cipher Scanner"))}</h3>
        <button type="button" class="btn xs primary" id="v49-cr-scan">🔍 ${esc(t("v49CryptoScanBtn", "Scan Now"))}</button>
      </div>
      <div id="v49-cr-body" class="hint" style="font-size:11.5px">${esc(t("v49CryptoHint", "Inspect HTTPS & SSH endpoints for TLS 1.0/1.1, weak ciphers, and deprecated ssh-rsa / KEX algorithms."))}</div>
    `;
    const runScan = async () => {
      const body = card.querySelector("#v49-cr-body");
      body.textContent = "Scanning TLS & SSH endpoints…";
      try {
        const d = await fetchJson("/api/v49/crypto-audit");
        const gCol = d.weakCount === 0 ? "#22c55e" : "#f59e0b";
        const rows = (d.findings || []).map((f) => `
          <div style="display:flex;justify-content:space-between;gap:6px;padding:4px 0;border-bottom:1px solid var(--border);font-size:11px">
            <span><b>${esc(f.host)}</b> <span class="badge">${esc(f.proto)}</span> <span class="hint">${esc(f.version)}</span></span>
            <span style="color:${f.ok ? "#22c55e" : "#ef4444"};font-weight:700">${esc(f.grade)} ${f.issues?.length ? `· ${esc(f.issues[0])}` : "✓"}</span>
          </div>
        `).join("");
        body.innerHTML = `
          <div style="margin-bottom:6px"><span class="badge" style="color:${gCol};border-color:${gCol};font-weight:700">Grade ${esc(d.grade)}</span> <span class="hint">${d.checkedCount} endpoints · ${d.weakCount} weak</span></div>
          <div style="max-height:170px;overflow:auto">${rows || `<div class="hint">No reachable TLS/SSH endpoints discovered yet.</div>`}</div>
        `;
      } catch (e) { body.textContent = e.message; }
    };
    card.querySelector("#v49-cr-scan")?.addEventListener("click", runScan);
  }

  // ── 6. Automated Incident Post-Mortem Generator (Audit) ───────────────────

  async function mountPostMortemCard() {
    const card = ensureCard("audit-grid", "v49-postmortem-card");
    if (!card) return;
    let list = [];
    try { const r = await fetchJson("/api/v49/postmortem/list"); list = r.postmortems || []; } catch (_) {}
    const rows = list.slice(0, 6).map((pm, idx) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:4px 0;border-bottom:1px solid var(--border);font-size:11.5px">
        <span><b>${esc(pm.title)}</b> <span class="hint">(${esc(pm.device)} · ${pm.durationMin}m · SLA -${pm.slaImpactPct}%)</span></span>
        <div style="display:flex;gap:4px">
          <button type="button" class="btn xs v49-pm-md" data-idx="${idx}">⬇ MD</button>
          <button type="button" class="btn xs v49-pm-html" data-idx="${idx}">🖨️ PDF</button>
        </div>
      </div>
    `).join("");
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>📝 ${esc(t("v49PmTitle", "Automated Incident Post-Mortem Generator"))}</h3>
        <button type="button" class="btn xs primary" id="v49-pm-gen">✨ ${esc(t("v49PmGenBtn", "Generate"))}</button>
      </div>
      <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:6px">
        <input id="v49-pm-title" type="text" placeholder="${esc(t("v49PmTitlePh", "Incident title (e.g. WAN Outage)"))}" style="flex:1;min-width:140px;font-size:11.5px" />
        <input id="v49-pm-node" type="text" placeholder="${esc(t("v49PmNodePh", "Device / IP"))}" style="width:110px;font-size:11.5px" />
        <input id="v49-pm-dur" type="number" min="1" value="15" style="width:62px;font-size:11.5px" title="Duration (min)" />
        <label style="font-size:11px;display:inline-flex;align-items:center;gap:3px"><input type="checkbox" id="v49-pm-ai" /> Ollama AI</label>
      </div>
      <div style="max-height:150px;overflow:auto">${rows || `<div class="hint">${esc(t("v49PmEmpty", "Generate a Markdown or printable PDF post-mortem with timeline, blast radius, and SLA impact."))}</div>`}</div>
    `;
    card.querySelector("#v49-pm-gen")?.addEventListener("click", async () => {
      await fetchJson("/api/v49/postmortem/generate", {
        method: "POST",
        headers: adminHeaders(),
        body: JSON.stringify({
          title: card.querySelector("#v49-pm-title").value || "Network Outage Post-Mortem",
          nodeId: card.querySelector("#v49-pm-node").value || "",
          durationMin: Number(card.querySelector("#v49-pm-dur").value || 15),
          useOllama: card.querySelector("#v49-pm-ai").checked,
        }),
      });
      mountPostMortemCard();
    });
    card.querySelectorAll(".v49-pm-md").forEach((b) => {
      b.addEventListener("click", () => {
        const pm = list[Number(b.dataset.idx)];
        if (!pm) return;
        const blob = new Blob([pm.markdown || ""], { type: "text/markdown;charset=utf-8" });
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = `${pm.id || "postmortem"}.md`;
        a.click();
      });
    });
    card.querySelectorAll(".v49-pm-html").forEach((b) => {
      b.addEventListener("click", () => {
        const pm = list[Number(b.dataset.idx)];
        if (!pm) return;
        const w = window.open("", "_blank");
        if (w) { w.document.write(pm.html || ""); w.document.close(); setTimeout(() => w.print(), 250); }
      });
    });
  }

  // ── 5. NetBox / Snipe-IT Two-Way CMDB Sync (Settings → rmm) ──────────────

  function mountCmdbCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid || document.getElementById("settings-v49-cmdb-card")) return;
    const card = document.createElement("div");
    card.id = "settings-v49-cmdb-card";
    card.className = "settings-card";
    card.dataset.v26Cat = "rmm";
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🗄️ ${esc(t("v49CmdbTitle", "NetBox / Snipe-IT Two-Way CMDB Sync"))}</h3>
        <button type="button" class="btn xs" id="v49-cm-test">🔌 ${esc(t("v48TestConn", "Test Connection"))}</button>
      </div>
      <p class="hint" style="margin:0 0 8px">${esc(t("v49CmdbDesc", "Sync racks, devices, IPAM prefixes, VLANs, and cable book traces with NetBox or Snipe-IT."))}</p>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px">
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px">
          <span>CMDB</span>
          <select id="v49-cm-prov"><option value="netbox">NetBox</option><option value="snipeit">Snipe-IT</option></select>
        </label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px">
          <span>Base URL</span>
          <input id="v49-cm-url" type="text" placeholder="https://netbox.local" />
        </label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px">
          <span>API Token</span>
          <input id="v49-cm-tok" type="password" placeholder="••••••••" />
        </label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px">
          <span>Site Slug</span>
          <input id="v49-cm-site" type="text" placeholder="default" />
        </label>
      </div>
      <div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:8px;font-size:11.5px">
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v49-cm-en" /> ${esc(t("v48Enabled", "Enabled"))}</label>
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v49-cm-racks" checked /> Racks</label>
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v49-cm-dev" checked /> Devices</label>
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v49-cm-ipam" checked /> IPAM/VLAN</label>
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v49-cm-cab" checked /> Cables</label>
      </div>
      <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap">
        <button type="button" class="btn xs primary" id="v49-cm-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        <button type="button" class="btn xs" id="v49-cm-dry">👁️ ${esc(t("v48DryPreview", "Preview Sync"))}</button>
        <button type="button" class="btn xs" id="v49-cm-sync">🔄 ${esc(t("v48SyncNow", "Sync Now"))}</button>
        <span class="hint" id="v49-cm-status" style="font-size:11px"></span>
      </div>
    `;
    grid.appendChild(card);

    fetchJson("/api/v49/cmdb/config").then((c) => {
      card.querySelector("#v49-cm-en").checked = !!c.enabled;
      card.querySelector("#v49-cm-prov").value = c.provider || "netbox";
      card.querySelector("#v49-cm-url").value = c.baseUrl || "";
      card.querySelector("#v49-cm-tok").placeholder = c.apiTokenMasked || "API Token";
      card.querySelector("#v49-cm-site").value = c.siteSlug || "default";
      card.querySelector("#v49-cm-racks").checked = c.syncRacks !== false;
      card.querySelector("#v49-cm-dev").checked = c.syncDevices !== false;
      card.querySelector("#v49-cm-ipam").checked = c.syncIpam !== false;
      card.querySelector("#v49-cm-cab").checked = c.syncCables !== false;
      if (c.lastSyncSummary) card.querySelector("#v49-cm-status").textContent = c.lastSyncSummary;
    }).catch(() => {});

    card.querySelector("#v49-cm-save")?.addEventListener("click", async () => {
      const st = card.querySelector("#v49-cm-status");
      await fetchJson("/api/v49/cmdb/config", {
        method: "POST", headers: adminHeaders(),
        body: JSON.stringify({
          enabled: card.querySelector("#v49-cm-en").checked,
          provider: card.querySelector("#v49-cm-prov").value,
          baseUrl: card.querySelector("#v49-cm-url").value,
          apiToken: card.querySelector("#v49-cm-tok").value,
          siteSlug: card.querySelector("#v49-cm-site").value,
          syncRacks: card.querySelector("#v49-cm-racks").checked,
          syncDevices: card.querySelector("#v49-cm-dev").checked,
          syncIpam: card.querySelector("#v49-cm-ipam").checked,
          syncCables: card.querySelector("#v49-cm-cab").checked,
        }),
      });
      st.textContent = t("v48SavedOk", "Saved ✓");
    });
    card.querySelector("#v49-cm-test")?.addEventListener("click", async () => {
      const st = card.querySelector("#v49-cm-status");
      try { const r = await fetchJson("/api/v49/cmdb/test", { method: "POST", headers: adminHeaders(), body: "{}" }); st.textContent = `✓ ${r.provider} (${r.version})`; }
      catch (e) { st.textContent = `✕ ${e.message}`; }
    });
    const doSync = async (dryRun) => {
      const st = card.querySelector("#v49-cm-status");
      try { const r = await fetchJson("/api/v49/cmdb/sync", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ dryRun }) }); st.textContent = (dryRun ? "Preview: " : "✓ ") + r.summary; }
      catch (e) { st.textContent = `✕ ${e.message}`; }
    };
    card.querySelector("#v49-cm-dry")?.addEventListener("click", () => doSync(true));
    card.querySelector("#v49-cm-sync")?.addEventListener("click", () => doSync(false));
  }

  // ── 7. NOC Audio / Voice Alerts & Wallboard Chimes (Settings → backups) ──

  function mountAudioCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid || document.getElementById("settings-v49-audio-card")) return;
    const card = document.createElement("div");
    card.id = "settings-v49-audio-card";
    card.className = "settings-card";
    card.dataset.v26Cat = "backups";
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🔊 ${esc(t("v49AudioTitle", "NOC Audio / Voice Alerts & Wallboard Chimes"))}</h3>
        <div style="display:flex;gap:4px">
          <button type="button" class="btn xs" id="v49-au-chime">🔔 ${esc(t("v49AudioTestChime", "Test Chime"))}</button>
          <button type="button" class="btn xs" id="v49-au-tts">🗣️ ${esc(t("v49AudioTestTts", "Test Voice"))}</button>
        </div>
      </div>
      <p class="hint" style="margin:0 0 8px">${esc(t("v49AudioDesc", "Subtle Web Audio chimes and optional Text-to-Speech announcements for outages, recoveries, and Wallboard TV mode with quiet-hours support."))}</p>
      <div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:8px;font-size:11.5px">
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v49-au-en" /> ${esc(t("v48Enabled", "Enabled"))}</label>
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v49-au-ch" checked /> ${esc(t("v49AudioChimes", "Chimes"))}</label>
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v49-au-tt" /> ${esc(t("v49AudioTts", "Voice TTS"))}</label>
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v49-au-wb" /> ${esc(t("v49AudioWbOnly", "Wallboard TV only"))}</label>
      </div>
      <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:8px;margin-bottom:8px">
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px"><span>${esc(t("v49AudioVol", "Volume"))}</span><input id="v49-au-vol" type="range" min="0" max="1" step="0.05" value="0.6" /></label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px"><span>${esc(t("v49AudioQuietFrom", "Quiet From"))}</span><input id="v49-au-qs" type="time" value="22:00" /></label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px"><span>${esc(t("v49AudioQuietTo", "Quiet Until"))}</span><input id="v49-au-qe" type="time" value="07:00" /></label>
      </div>
      <div style="display:flex;gap:6px;align-items:center">
        <button type="button" class="btn xs primary" id="v49-au-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        <span class="hint" id="v49-au-status" style="font-size:11px"></span>
      </div>
    `;
    grid.appendChild(card);

    fetchJson("/api/v49/audio/config").then((c) => {
      _audioCfg = c;
      card.querySelector("#v49-au-en").checked = !!c.enabled;
      card.querySelector("#v49-au-ch").checked = c.chimesEnabled !== false;
      card.querySelector("#v49-au-tt").checked = !!c.ttsEnabled;
      card.querySelector("#v49-au-wb").checked = !!c.wallboardOnly;
      card.querySelector("#v49-au-vol").value = String(c.volume ?? 0.6);
      card.querySelector("#v49-au-qs").value = c.quietStart || "22:00";
      card.querySelector("#v49-au-qe").value = c.quietEnd || "07:00";
    }).catch(() => {});

    card.querySelector("#v49-au-chime")?.addEventListener("click", () => playChime("alert", true));
    card.querySelector("#v49-au-tts")?.addEventListener("click", () => speakAlert("LAN NOC audio alerts are online.", true));
    card.querySelector("#v49-au-save")?.addEventListener("click", async () => {
      const res = await fetchJson("/api/v49/audio/config", {
        method: "POST", headers: adminHeaders(),
        body: JSON.stringify({
          enabled: card.querySelector("#v49-au-en").checked,
          chimesEnabled: card.querySelector("#v49-au-ch").checked,
          ttsEnabled: card.querySelector("#v49-au-tt").checked,
          wallboardOnly: card.querySelector("#v49-au-wb").checked,
          volume: Number(card.querySelector("#v49-au-vol").value || 0.6),
          quietStart: card.querySelector("#v49-au-qs").value || "22:00",
          quietEnd: card.querySelector("#v49-au-qe").value || "07:00",
        }),
      });
      _audioCfg = res;
      card.querySelector("#v49-au-status").textContent = t("v48SavedOk", "Saved ✓");
    });
  }

  function boot() {
    mountCmdbCard();
    mountAudioCard();
    mountWifiRadarCard();
    mountPresenceCard();
    mountSpotPriceCard();
    mountCryptoAuditCard();
    mountPostMortemCard();
    document.getElementById("tab-stats")?.addEventListener("click", () => {
      mountWifiRadarCard();
      mountPresenceCard();
      mountSpotPriceCard();
    });
    document.getElementById("tab-audit")?.addEventListener("click", () => {
      mountCryptoAuditCard();
      mountPostMortemCard();
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 220));
  } else {
    setTimeout(boot, 220);
  }

  window.LanMapV49 = {
    playChime,
    speakAlert,
    refreshStats: () => { mountWifiRadarCard(); mountPresenceCard(); mountSpotPriceCard(); },
    refreshAudit: () => { mountCryptoAuditCard(); mountPostMortemCard(); },
    refreshLanguage: () => { mountWifiRadarCard(); mountPresenceCard(); mountSpotPriceCard(); mountCryptoAuditCard(); mountPostMortemCard(); },
  };
})();;

/* === lannoc-v50.js === */
/* LAN NOC v5.0 — Phase 9 UI:
 * 1. 24/7 Background Flow Scheduler & Human-in-the-Loop Approval Queue (Settings → automation)
 * 2. Atlassian JSM Assets (Insight) CMDB Integration (Settings → rmm)
 * 3. Multi-Tenant / Client Workspace Switcher (Settings → business)
 * 4. White-Label Public / Internal Status Page (/status) Launcher (Settings → backups)
 * 5. Automated Rogue-Host Quarantine (Audit)
 * 6. Live Syslog / SNMP Trap Regex Trigger Rules (Audit)
 * 7. Hardware Lifecycle & 3-Year Replacement / TCO Forecast (Stats)
 * 8. Disaster-Recovery Backup Drill & Integrity Verifier (Audit)
 * 9. Isometric / 3D-Style Wallboard View (Modal / Tools)
 */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function adminHeaders() {
    const h = { "Content-Type": "application/json" };
    try {
      const tok = (sessionStorage.getItem("lanmap_auth_token_v1") || localStorage.getItem("lanmap_admin_token_v1")) || sessionStorage.getItem("lanmap_admin_token");
      if (tok) h["X-LanMap-Token"] = tok;
    } catch (_) {}
    return h;
  }

  async function fetchJson(url, opts) {
    const r = await fetch(url, opts);
    const txt = await r.text();
    let j = null;
    try { j = txt ? JSON.parse(txt) : {}; } catch (_) {}
    if (!r.ok) throw new Error((j && (j.error || j.message)) || `HTTP ${r.status}`);
    return j || {};
  }

  function ensureCard(gridId, cardId) {
    const grid = document.getElementById(gridId);
    if (!grid) return null;
    let card = document.getElementById(cardId);
    if (!card) {
      card = document.createElement("div");
      card.id = cardId;
      card.className = "stats-chart-card";
      grid.appendChild(card);
    }
    return card;
  }

  // ── 1. 24/7 Background Flow Scheduler & Approvals (Settings → automation) ──

  function mountSchedulerCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid || document.getElementById("settings-v50-scheduler-card")) return;
    const card = document.createElement("div");
    card.id = "settings-v50-scheduler-card";
    card.className = "settings-card";
    card.dataset.v26Cat = "automation";
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>⏱️ ${esc(t("v50SchedTitle", "24/7 Autonomous Flow Scheduler & Approvals"))}</h3>
        <button type="button" class="btn xs" id="v50-sc-eval">▶ ${esc(t("v50SchedEval", "Evaluate Now"))}</button>
      </div>
      <p class="hint" style="margin:0 0 8px">${esc(t("v50SchedDesc", "Continuously evaluates enabled Visual Flows (Cron, Offline, Spot-Price) with per-flow flap-damping circuit-breakers and Admin Approval Gates."))}</p>
      <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin-bottom:8px">
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px"><span>${esc(t("v50SchedInt", "Interval (sec)"))}</span><input id="v50-sc-int" type="number" min="30" max="3600" value="60" /></label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px"><span>${esc(t("v50SchedMaxHr", "Max Runs / hr"))}</span><input id="v50-sc-max" type="number" min="1" max="60" value="3" /></label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px"><span>${esc(t("v50SchedCool", "Cooldown (sec)"))}</span><input id="v50-sc-cool" type="number" min="60" max="86400" value="300" /></label>
      </div>
      <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:8px;font-size:11.5px">
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v50-sc-en" /> ${esc(t("v48Enabled", "Enabled"))}</label>
        <button type="button" class="btn xs primary" id="v50-sc-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        <span class="hint" id="v50-sc-status"></span>
      </div>
      <div id="v50-approvals-box" style="border-top:1px solid var(--border);padding-top:6px;font-size:11.5px"></div>
    `;
    grid.appendChild(card);

    const loadApprovals = async () => {
      const box = card.querySelector("#v50-approvals-box");
      if (!box) return;
      try {
        const r = await fetchJson("/api/v50/approvals");
        const pend = (r.approvals || []).filter((a) => a.status === "pending");
        if (!pend.length) {
          const handIco = window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("hand", 13, false) : "";
          box.innerHTML = `<span class="hint" style="display:inline-flex;align-items:center">${handIco}${esc(t("v50ApprNone", "No pending Flow Approval Gates."))}</span>`;
          return;
        }
        box.innerHTML = pend.map((a) => `
          <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:4px 0;border-bottom:1px solid var(--border)">
            <span><b>${esc(a.flowName)}</b>: ${esc(a.prompt)}</span>
            <div style="display:flex;gap:4px">
              <button type="button" class="btn xs primary v50-apr-btn" data-id="${esc(a.id)}" data-dec="approve">✓</button>
              <button type="button" class="btn xs v50-apr-btn" data-id="${esc(a.id)}" data-dec="deny">✕</button>
            </div>
          </div>
        `).join("");
        box.querySelectorAll(".v50-apr-btn").forEach((b) => b.addEventListener("click", async () => {
          await fetchJson("/api/v50/approvals/decide", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id, decision: b.dataset.dec }) });
          loadApprovals();
        }));
      } catch (_) {}
    };

    const loadSched = async () => {
      try {
        const c = await fetchJson("/api/v50/scheduler/status");
        card.querySelector("#v50-sc-en").checked = !!c.enabled;
        card.querySelector("#v50-sc-int").value = String(c.intervalSec || 60);
        card.querySelector("#v50-sc-max").value = String(c.maxRunsPerHour || 3);
        card.querySelector("#v50-sc-cool").value = String(c.cooldownSec || 300);
        card.querySelector("#v50-sc-status").textContent = `Ticks: ${c.state?.ticks || 0} · Auto-runs: ${c.state?.autoRuns || 0}`;
      } catch (_) {}
      loadApprovals();
    };
    loadSched();

    card.querySelector("#v50-sc-save")?.addEventListener("click", async () => {
      await fetchJson("/api/v50/scheduler/config", {
        method: "POST", headers: adminHeaders(),
        body: JSON.stringify({
          enabled: card.querySelector("#v50-sc-en").checked,
          intervalSec: Number(card.querySelector("#v50-sc-int").value || 60),
          maxRunsPerHour: Number(card.querySelector("#v50-sc-max").value || 3),
          cooldownSec: Number(card.querySelector("#v50-sc-cool").value || 300),
        }),
      });
      card.querySelector("#v50-sc-status").textContent = t("v48SavedOk", "Saved ✓");
    });
    card.querySelector("#v50-sc-eval")?.addEventListener("click", async () => {
      const r = await fetchJson("/api/v50/scheduler/evaluate", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ dryRun: true }) });
      card.querySelector("#v50-sc-status").textContent = `Evaluated ✓ (${(r.triggered || []).length} matched)`;
      loadApprovals();
    });
  }

  // ── 2. Atlassian JSM Assets (Insight) CMDB (Settings → rmm) ──────────────

  function mountJsmAssetsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid || document.getElementById("settings-v50-jsm-card")) return;
    const card = document.createElement("div");
    card.id = "settings-v50-jsm-card";
    card.className = "settings-card";
    card.dataset.v26Cat = "rmm";
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🔷 ${esc(t("v50JsmTitle", "Atlassian JSM Assets (Insight) CMDB"))}</h3>
        <button type="button" class="btn xs" id="v50-jsm-test">🔌 ${esc(t("v48TestConn", "Test Connection"))}</button>
      </div>
      <p class="hint" style="margin:0 0 8px">${esc(t("v50JsmDesc", "Sync LAN NOC devices, IPs, MACs, serials, racks, and VLANs into Atlassian Jira Service Management Assets Object Schemas and auto-link affected Assets on Jira tickets."))}</p>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px">
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px"><span>API Base URL</span><input id="v50-jsm-url" type="text" placeholder="https://api.atlassian.com" /></label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px"><span>Workspace ID</span><input id="v50-jsm-ws" type="text" placeholder="xxxxxxxx-xxxx-xxxx" /></label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px"><span>Object Schema ID</span><input id="v50-jsm-sch" type="text" placeholder="1" /></label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px"><span>Atlassian Email</span><input id="v50-jsm-email" type="text" placeholder="noc@company.com" /></label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px"><span>API Token</span><input id="v50-jsm-tok" type="password" placeholder="••••••••" /></label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px"><span>Object Type ID (opt)</span><input id="v50-jsm-ot" type="text" placeholder="e.g. 12" /></label>
      </div>
      <div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:8px;font-size:11.5px">
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v50-jsm-en" /> ${esc(t("v48Enabled", "Enabled"))}</label>
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v50-jsm-link" checked /> ${esc(t("v50JsmLink", "Auto-link Assets on Jira tickets"))}</label>
      </div>
      <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap">
        <button type="button" class="btn xs primary" id="v50-jsm-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        <button type="button" class="btn xs" id="v50-jsm-dry">👁️ ${esc(t("v48DryPreview", "Preview Sync"))}</button>
        <button type="button" class="btn xs" id="v50-jsm-sync">🔄 ${esc(t("v48SyncNow", "Sync Now"))}</button>
        <span class="hint" id="v50-jsm-status" style="font-size:11px"></span>
      </div>
    `;
    grid.appendChild(card);

    fetchJson("/api/v50/jsm-assets/config").then((c) => {
      card.querySelector("#v50-jsm-en").checked = !!c.enabled;
      card.querySelector("#v50-jsm-url").value = c.baseUrl || "https://api.atlassian.com";
      card.querySelector("#v50-jsm-ws").value = c.workspaceId || "";
      card.querySelector("#v50-jsm-sch").value = c.schemaId || "1";
      card.querySelector("#v50-jsm-ot").value = c.objectTypeId || "";
      card.querySelector("#v50-jsm-email").value = c.email || "";
      card.querySelector("#v50-jsm-tok").placeholder = c.apiTokenMasked || "API Token";
      card.querySelector("#v50-jsm-link").checked = c.autoLinkTickets !== false;
      if (c.lastSyncSummary) card.querySelector("#v50-jsm-status").textContent = c.lastSyncSummary;
    }).catch(() => {});

    card.querySelector("#v50-jsm-save")?.addEventListener("click", async () => {
      await fetchJson("/api/v50/jsm-assets/config", {
        method: "POST", headers: adminHeaders(),
        body: JSON.stringify({
          enabled: card.querySelector("#v50-jsm-en").checked,
          baseUrl: card.querySelector("#v50-jsm-url").value,
          workspaceId: card.querySelector("#v50-jsm-ws").value,
          schemaId: card.querySelector("#v50-jsm-sch").value,
          objectTypeId: card.querySelector("#v50-jsm-ot").value,
          email: card.querySelector("#v50-jsm-email").value,
          apiToken: card.querySelector("#v50-jsm-tok").value,
          autoLinkTickets: card.querySelector("#v50-jsm-link").checked,
        }),
      });
      card.querySelector("#v50-jsm-status").textContent = t("v48SavedOk", "Saved ✓");
    });
    card.querySelector("#v50-jsm-test")?.addEventListener("click", async () => {
      const st = card.querySelector("#v50-jsm-status");
      try { const r = await fetchJson("/api/v50/jsm-assets/test", { method: "POST", headers: adminHeaders(), body: "{}" }); st.textContent = `✓ Connected (${r.schemaCount} schemas)`; }
      catch (e) { st.textContent = `✕ ${e.message}`; }
    });
    const doSync = async (dryRun) => {
      const st = card.querySelector("#v50-jsm-status");
      try { const r = await fetchJson("/api/v50/jsm-assets/sync", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ dryRun }) }); st.textContent = (dryRun ? "Preview: " : "✓ ") + r.summary; }
      catch (e) { st.textContent = `✕ ${e.message}`; }
    };
    card.querySelector("#v50-jsm-dry")?.addEventListener("click", () => doSync(true));
    card.querySelector("#v50-jsm-sync")?.addEventListener("click", () => doSync(false));
  }

  // ── 3. Multi-Tenant / Client Workspace Switcher (Settings → business) ────

  function mountWorkspacesCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid || document.getElementById("settings-v50-workspaces-card")) return;
    const card = document.createElement("div");
    card.id = "settings-v50-workspaces-card";
    card.className = "settings-card";
    card.dataset.v26Cat = "business";
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🏢 ${esc(t("v50WsTitle", "Multi-Tenant / Client Workspaces (MSP Mode)"))}</h3>
        <button type="button" class="btn xs primary" id="v50-ws-add">＋ ${esc(t("v50WsAddBtn", "New Workspace"))}</button>
      </div>
      <p class="hint" style="margin:0 0 8px">${esc(t("v50WsDesc", "Manage multiple isolated client networks (Client A, Client B, Homelab) from one LAN NOC server with dedicated IT Glue Org IDs."))}</p>
      <div id="v50-ws-list" style="display:flex;flex-direction:column;gap:4px;font-size:11.5px"></div>
    `;
    grid.appendChild(card);

    const openWorkspaceModal = (existing) => {
      document.getElementById("v50-ws-modal")?.remove();
      const isEdit = Boolean(existing);
      const modal = document.createElement("div");
      modal.id = "v50-ws-modal";
      modal.className = "modal-backdrop open";
      modal.innerHTML = `
        <div class="modal-card" style="max-width:420px;width:95vw">
          <div class="modal-head">
            <h3>🏢 ${esc(isEdit ? t("v50WsRename", "Rename") : t("v50WsAddBtn", "New Workspace"))}</h3>
            <button type="button" class="btn xs" id="v50-wm-x">✕</button>
          </div>
          <div style="padding:14px;display:flex;flex-direction:column;gap:10px">
            <label style="display:flex;flex-direction:column;gap:4px;font-size:12px">
              <span style="font-weight:600">${esc(t("v50WsPrompt", "Client / Workspace name:"))}</span>
              <input id="v50-wm-name" type="text" value="${esc(existing?.dispName || "")}" placeholder="${esc(t("v50WsPrimaryNet", "Primary Network"))}" style="width:100%;padding:7px 10px;background:var(--surface);color:var(--text);border:1px solid var(--border);border-radius:7px" />
            </label>
            <label style="display:flex;flex-direction:column;gap:4px;font-size:12px">
              <span style="font-weight:600">IT Glue Org ID <span class="hint">(${esc(t("optionalLabel", "optional"))})</span></span>
              <input id="v50-wm-itg" type="text" value="${esc(existing?.itglueOrgId || "")}" placeholder="esim. 123456" style="width:100%;padding:7px 10px;background:var(--surface);color:var(--text);border:1px solid var(--border);border-radius:7px" />
            </label>
            <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:4px">
              <button type="button" class="btn xs" id="v50-wm-cancel">${esc(t("cancelBtn", "Cancel"))}</button>
              <button type="button" class="btn xs primary" id="v50-wm-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
            </div>
          </div>
        </div>
      `;
      document.body.appendChild(modal);
      const close = () => modal.remove();
      const inpName = modal.querySelector("#v50-wm-name");
      const inpItg = modal.querySelector("#v50-wm-itg");
      const submit = async () => {
        const name = (inpName?.value || "").trim().slice(0, 60);
        if (!name) { inpName?.focus(); return; }
        const itglueOrgId = (inpItg?.value || "").trim();
        close();
        if (isEdit) {
          await fetchJson("/api/v50/workspaces", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ renameId: existing.id, newName: name, itglueOrgId }) });
        } else {
          await fetchJson("/api/v50/workspaces", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ name, itglueOrgId }) });
        }
        loadWs();
      };
      modal.querySelector("#v50-wm-x")?.addEventListener("click", close);
      modal.querySelector("#v50-wm-cancel")?.addEventListener("click", close);
      modal.querySelector("#v50-wm-save")?.addEventListener("click", submit);
      modal.addEventListener("click", (e) => { if (e.target === modal) close(); });
      inpName?.addEventListener("keydown", (e) => { if (e.key === "Enter") submit(); });
      setTimeout(() => { inpName?.focus(); inpName?.select(); }, 40);
    };

    const loadWs = async () => {
      const list = card.querySelector("#v50-ws-list");
      try {
        const r = await fetchJson("/api/v50/workspaces");
        list.innerHTML = (r.workspaces || []).map((w) => {
          const dispName = (w.id === "default" && (!w.name || w.name === "Primary Network"))
            ? t("v50WsPrimaryNet", "Primary Network")
            : w.name;
          const dispId = w.id === "default" ? t("v50WsDefaultTag", "default") : w.id;
          return `
          <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:5px 8px;border:1px solid ${w.id === r.activeId ? "var(--accent)" : "var(--border)"};border-radius:7px">
            <span><b>${esc(dispName)}</b> <span class="hint">(${esc(dispId)}${w.itglueOrgId ? ` · ITG:${esc(w.itglueOrgId)}` : ""})</span></span>
            <div style="display:flex;gap:4px;align-items:center">
              ${w.id === r.activeId ? `<span class="badge" style="color:#22c55e">${esc(t("v50WsActive", "Active"))}</span>` : `<button type="button" class="btn xs v50-ws-act" data-id="${esc(w.id)}">${esc(t("v50WsSwitch", "Switch"))}</button>`}
              <button type="button" class="btn xs v50-ws-ren" data-id="${esc(w.id)}" data-name="${esc(dispName)}" data-itg="${esc(w.itglueOrgId || "")}" title="${esc(t("v50WsRename", "Rename"))}">✏️</button>
              ${w.id !== "default" ? `<button type="button" class="btn xs v50-ws-del" data-id="${esc(w.id)}">✕</button>` : ""}
            </div>
          </div>`;
        }).join("");
        list.querySelectorAll(".v50-ws-act").forEach((b) => b.addEventListener("click", async () => {
          await fetchJson("/api/v50/workspaces", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ activateId: b.dataset.id }) });
          loadWs();
        }));
        list.querySelectorAll(".v50-ws-ren").forEach((b) => b.addEventListener("click", () => {
          openWorkspaceModal({ id: b.dataset.id, dispName: b.dataset.name || "", itglueOrgId: b.dataset.itg || "" });
        }));
        list.querySelectorAll(".v50-ws-del").forEach((b) => b.addEventListener("click", async () => {
          await fetchJson("/api/v50/workspaces", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ deleteId: b.dataset.id }) });
          loadWs();
        }));
      } catch (_) {}
    };
    loadWs();

    card.querySelector("#v50-ws-add")?.addEventListener("click", () => openWorkspaceModal(null));
  }

  // ── 4. White-Label Status Page Launcher (Settings → backups) ─────────────

  function mountStatusPageCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid || document.getElementById("settings-v50-status-card")) return;
    const card = document.createElement("div");
    card.id = "settings-v50-status-card";
    card.className = "settings-card";
    card.dataset.v26Cat = "backups";
    card.dataset.settingsCat = "backups";
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🟢 ${esc(t("v50StatusTitle", "White-Label Public / Internal Status Page"))}</h3>
        <a class="btn xs primary" href="/status" target="_blank" rel="noopener">↗ ${esc(t("v50StatusOpen", "Open /status"))}</a>
      </div>
      <p class="hint" style="margin:0 0 10px">${esc(t("v50StatusDesc", "Read-only Uptime-Kuma-style status page at /status using your Company White-Label Branding, 30-day device uptime bars, and planned maintenance windows."))}</p>
      <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-bottom:8px;font-size:12px">
        <select id="v50-st-mode" style="min-width:210px">
          <option value="all">${esc(t("v50StModeAll", "All Devices (Online & Offline)"))}</option>
          <option value="online_only">${esc(t("v50StModeOnline", "Online Devices Only"))}</option>
          <option value="offline_only">${esc(t("v50StModeOffline", "Offline Devices Only"))}</option>
          <option value="critical_only">${esc(t("v50StModeCrit", "Critical / Core Infrastructure Only"))}</option>
          <option value="custom">${esc(t("v50StModeCustom", "Custom Device Selection"))}</option>
        </select>
        <label class="badge" style="cursor:pointer"><input type="checkbox" id="v50-st-on" checked> ${esc(t("v50StShowOn", "Show Online"))}</label>
        <label class="badge" style="cursor:pointer"><input type="checkbox" id="v50-st-off" checked> ${esc(t("v50StShowOff", "Show Offline"))}</label>
        <label style="display:inline-flex;align-items:center;gap:4px;font-size:11.5px;color:var(--muted)">${esc(t("v50StMaxLbl", "Max"))}:<input type="number" id="v50-st-max" min="1" max="500" value="100" style="width:66px;padding:3px 6px"></label>
        <button type="button" class="btn xs primary" id="v50-st-save">${esc(t("v24SaveBtn", "Save"))}</button>
        <span id="v50-st-msg" class="hint" style="margin:0"></span>
      </div>
      <details id="v50-st-pick-det" style="border:1px solid var(--border);border-radius:8px;padding:6px 10px;background:rgba(15,23,42,.35)">
        <summary style="cursor:pointer;font-size:12px;font-weight:600;display:flex;align-items:center;justify-content:space-between">
          <span>${esc(t("v50StFilterList", "Filter Individual Devices (Include / Hide)"))}</span>
          <span class="hint" style="margin:0;font-size:11px">${esc(t("v62ClickExpand", "Click to expand"))} ▾</span>
        </summary>
        <div style="margin-top:8px">
          <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:6px">
            <input type="text" id="v50-st-search" placeholder="${esc(t("searchPlaceholder", "Search…"))}" style="flex:1;min-width:140px;font-size:11.5px;padding:4px 8px">
            <button type="button" class="btn xs" id="v50-st-sel-all">${esc(t("v50StSelAll", "Select All"))}</button>
            <button type="button" class="btn xs" id="v50-st-sel-none">${esc(t("v50StSelNone", "Clear"))}</button>
          </div>
          <div id="v50-st-dev-list" style="display:grid;grid-template-columns:repeat(auto-fill,minmax(190px,1fr));gap:4px;max-height:175px;overflow:auto;font-size:11.5px"></div>
        </div>
      </details>
    `;
    grid.appendChild(card);

    (async () => {
      let cfg = { filterMode: "all", showOnline: true, showOffline: true, maxDevices: 100, includeIds: [], excludeIds: [] };
      let nodes = [];
      try {
        const [rCfg, rTop] = await Promise.all([
          fetchJson("/api/v39/status-page/config").catch(() => ({})),
          fetchJson("/api/topology").catch(() => ({})),
        ]);
        cfg = Object.assign(cfg, rCfg.config || rCfg || {});
        nodes = (rTop && rTop.nodes) || [];
      } catch (_) {}
      const modeSel = card.querySelector("#v50-st-mode");
      const onCb = card.querySelector("#v50-st-on");
      const offCb = card.querySelector("#v50-st-off");
      const maxInp = card.querySelector("#v50-st-max");
      const listEl = card.querySelector("#v50-st-dev-list");
      const srchInp = card.querySelector("#v50-st-search");
      const detEl = card.querySelector("#v50-st-pick-det");
      if (modeSel) modeSel.value = cfg.filterMode || "all";
      if (onCb) onCb.checked = cfg.showOnline !== false;
      if (offCb) offCb.checked = cfg.showOffline !== false;
      if (maxInp) maxInp.value = cfg.maxDevices || 100;

      const incSet = new Set(cfg.includeIds || []);
      const excSet = new Set(cfg.excludeIds || []);
      const checkedMap = new Map();
      nodes.forEach((n) => {
        const isInc = cfg.filterMode === "custom" ? incSet.has(n.id) : !excSet.has(n.id);
        checkedMap.set(n.id, isInc);
      });

      const drawList = () => {
        const q = (srchInp?.value || "").trim().toLowerCase();
        const sorted = [...nodes].sort((a, b) => String(a.label || a.id).localeCompare(String(b.label || b.id)));
        listEl.innerHTML = sorted
          .filter((n) => !q || `${n.label || ""} ${n.ip || ""} ${n.type || ""}`.toLowerCase().includes(q))
          .map((n) => {
            const up = n.online !== false && String(n.status || "").toLowerCase() !== "offline";
            const ck = checkedMap.get(n.id) !== false ? "checked" : "";
            return `<label style="display:flex;align-items:center;gap:5px;padding:3px 6px;border:1px solid var(--border);border-radius:6px;cursor:pointer;white-space:nowrap;overflow:hidden;text-overflow:ellipsis"><input type="checkbox" data-st-nid="${esc(n.id)}" ${ck}><span style="color:${up ? "#22c55e" : "#ef4444"}">●</span><span style="overflow:hidden;text-overflow:ellipsis">${esc(n.label || n.id)}</span></label>`;
          }).join("") || `<span class="hint">${esc(t("v50StNoDev", "No devices discovered yet."))}</span>`;
        listEl.querySelectorAll("input[data-st-nid]").forEach((cb) => {
          cb.addEventListener("change", () => checkedMap.set(cb.dataset.stNid, cb.checked));
        });
      };
      drawList();
      srchInp?.addEventListener("input", drawList);
      modeSel?.addEventListener("change", () => {
        if (modeSel.value === "custom" && detEl) detEl.open = true;
      });
      card.querySelector("#v50-st-sel-all")?.addEventListener("click", () => {
        nodes.forEach((n) => checkedMap.set(n.id, true));
        drawList();
      });
      card.querySelector("#v50-st-sel-none")?.addEventListener("click", () => {
        nodes.forEach((n) => checkedMap.set(n.id, false));
        drawList();
      });
      card.querySelector("#v50-st-save")?.addEventListener("click", async () => {
        const fm = modeSel?.value || "all";
        const includeIds = [];
        const excludeIds = [];
        checkedMap.forEach((isChecked, nid) => {
          if (isChecked) includeIds.push(nid);
          else excludeIds.push(nid);
        });
        const msg = card.querySelector("#v50-st-msg");
        try {
          await fetchJson("/api/v39/status-page/config", {
            method: "POST",
            headers: adminHeaders(),
            body: JSON.stringify({
              filterMode: fm,
              showOnline: Boolean(onCb?.checked),
              showOffline: Boolean(offCb?.checked),
              maxDevices: Number(maxInp?.value || 100),
              includeIds,
              excludeIds,
            }),
          });
          if (msg) msg.textContent = t("v61Saved", "Saved");
        } catch (err) {
          if (msg) msg.textContent = err?.message || "Error";
        }
      });
    })();
  }

  // ── 5, 6, 8. Audit Cards: Quarantine, Syslog Rules, DR Backup Drill ──────

  async function mountQuarantineCard() {
    const card = ensureCard("audit-grid", "v50-quarantine-card");
    if (!card) return;
    let items = [];
    try { const r = await fetchJson("/api/v50/quarantine"); items = r.quarantined || []; } catch (_) {}
    const rows = items.map((q) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:4px 0;border-bottom:1px solid var(--border);font-size:11.5px">
        <span><b style="color:#ef4444">🚫 ${esc(q.ip || q.mac)}</b> <span class="hint">${esc(q.reason)} · ${esc(q.createdAt)}</span></span>
        <button type="button" class="btn xs v50-q-rel" data-ip="${esc(q.ip)}" data-mac="${esc(q.mac)}">${esc(t("v50QuarRelease", "Release"))}</button>
      </div>
    `).join("");
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>🚫 ${esc(t("v50QuarTitle", "Automated Rogue-Host Quarantine"))} <span class="badge">${items.length}</span></h3>
        <button type="button" class="btn xs" id="v50-q-add">＋ ${esc(t("v50QuarAdd", "Quarantine Host"))}</button>
      </div>
      <div style="max-height:140px;overflow:auto">${rows || `<div class="hint">${esc(t("v50QuarEmpty", "No hosts currently quarantined."))}</div>`}</div>
    `;
    card.querySelector("#v50-q-add")?.addEventListener("click", async () => {
      const target = window.prompt("Host IP or MAC to quarantine:", "");
      if (!target) return;
      const reason = window.prompt("Reason:", "Manual quarantine") || "Manual quarantine";
      await fetchJson("/api/v50/quarantine", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ ip: target.includes(".") ? target : "", mac: target.includes(":") ? target : "", reason }) });
      mountQuarantineCard();
    });
    card.querySelectorAll(".v50-q-rel").forEach((b) => b.addEventListener("click", async () => {
      await fetchJson("/api/v50/quarantine", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ ip: b.dataset.ip, mac: b.dataset.mac, release: true }) });
      mountQuarantineCard();
    }));
  }

  async function mountSyslogRulesCard() {
    const card = ensureCard("audit-grid", "v50-syslog-rules-card");
    if (!card) return;
    let rules = [];
    try { const r = await fetchJson("/api/v50/syslog-rules"); rules = r.rules || []; } catch (_) {}
    const rows = rules.map((r) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:4px 0;border-bottom:1px solid var(--border);font-size:11.5px">
        <span><b>${esc(r.name)}</b> <code style="font-size:10.5px">${esc(r.pattern)}</code> → <span class="badge">${esc(r.action)}</span></span>
        <button type="button" class="btn xs v50-sr-del" data-id="${esc(r.id)}">✕</button>
      </div>
    `).join("");
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>📡 ${esc(t("v50SyslogRulesTitle", "Syslog / SNMP Trap Flow Trigger Rules"))}</h3>
        <button type="button" class="btn xs primary" id="v50-sr-add">＋</button>
      </div>
      <div style="max-height:140px;overflow:auto">${rows || `<div class="hint">${esc(t("v50SyslogRulesEmpty", "Add regex rules to auto-trigger Visual Flows or open tickets from Syslog / SNMP traps."))}</div>`}</div>
    `;
    card.querySelector("#v50-sr-add")?.addEventListener("click", async () => {
      const name = window.prompt("Rule name:", "Link Down Alert");
      if (!name) return;
      const pattern = window.prompt("Regex pattern (e.g. LINK-3-UPDOWN|auth fail):", "LINK-3-UPDOWN");
      if (!pattern) return;
      await fetchJson("/api/v50/syslog-rules", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ name, pattern, action: "ticket" }) });
      mountSyslogRulesCard();
    });
    card.querySelectorAll(".v50-sr-del").forEach((b) => b.addEventListener("click", async () => {
      await fetchJson("/api/v50/syslog-rules", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ deleteId: b.dataset.id }) });
      mountSyslogRulesCard();
    }));
  }

  function mountDrDrillCard() {
    const card = ensureCard("audit-grid", "v50-dr-drill-card");
    if (!card) return;
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>🧪 ${esc(t("v50DrTitle", "Disaster-Recovery Backup Drill & Integrity Verifier"))}</h3>
        <button type="button" class="btn xs primary" id="v50-dr-run">▶ ${esc(t("v50DrRunBtn", "Run DR Drill"))}</button>
      </div>
      <div id="v50-dr-body" class="hint" style="font-size:11.5px">${esc(t("v50DrHint", "Verify topology.json, settings.json, latest backup snapshot, and SQLite DB integrity without touching live data."))}</div>
    `;
    card.querySelector("#v50-dr-run")?.addEventListener("click", async () => {
      const body = card.querySelector("#v50-dr-body");
      body.textContent = "Running DR integrity checks…";
      try {
        const d = await fetchJson("/api/v50/dr-drill", { method: "POST", headers: adminHeaders(), body: "{}" });
        const col = d.ok ? "#22c55e" : "#f59e0b";
        body.innerHTML = `
          <div style="margin-bottom:6px"><span class="badge" style="color:${col};border-color:${col};font-weight:700">${esc(d.grade)} (${d.score}%)</span> <span class="hint">${esc(d.checkedAt)}</span></div>
          ${(d.checks || []).map((c) => `<div style="padding:3px 0;border-bottom:1px solid var(--border);font-size:11px"><b style="color:${c.ok ? "#22c55e" : "#ef4444"}">${c.ok ? "✓" : "✕"}</b> <b>${esc(c.name)}</b>: <span class="hint">${esc(c.detail)}</span></div>`).join("")}
        `;
      } catch (e) { body.textContent = e.message; }
    });
  }

  // ── 7. Hardware Lifecycle & 3-Year Replacement Forecast (Stats) ──────────

  async function mountTcoCard() {
    const card = ensureCard("stats-grid", "v50-tco-card");
    if (!card) return;
    let d = { total3YearEur: 0, assetCount: 0, byYear: [], items: [] };
    try { d = await fetchJson("/api/v50/tco-forecast"); } catch (_) {}
    const maxV = Math.max(100, ...(d.byYear || []).map((y) => Number(y.eur || 0)));
    const bars = (d.byYear || []).map((y) => {
      const pct = Math.min(100, Math.round((Number(y.eur || 0) / maxV) * 100));
      return `<div style="flex:1;text-align:center">
        <div style="height:46px;display:flex;align-items:flex-end;background:rgba(148,163,184,.1);border-radius:6px;overflow:hidden;margin-bottom:3px">
          <div style="width:100%;height:${Math.max(6, pct)}%;background:#38bdf8"></div>
        </div>
        <div style="font-size:11px;font-weight:700">${y.year}</div>
        <div class="hint" style="font-size:10.5px">€${y.eur}</div>
      </div>`;
    }).join("");
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>💰 ${esc(t("v50TcoTitle", "Hardware 3-Year Replacement Forecast"))}</h3>
        <span class="badge" style="color:#38bdf8">3Y: €${d.total3YearEur}</span>
      </div>
      <div style="display:flex;gap:10px;margin-bottom:8px">${bars}</div>
      <div class="hint" style="font-size:11px">${d.assetCount ? `${d.assetCount} tracked asset(s)` : esc(t("v50TcoEmpty", "Add hardware costs & warranty dates in MSP Asset Register to populate 3-year budget."))}</div>
    `;
  }

  // ── 9. 2.5D / Flat Room & Site Wallboard View (Modal + Full-Screen Wallboard Slide) ──

  let _isoMode = "tilt"; // "tilt" (2.5D) | "flat"

  function injectIsoStyles() {
    if (document.getElementById("v50-iso-styles")) return;
    const st = document.createElement("style");
    st.id = "v50-iso-styles";
    st.textContent = `
      .v50-iso-viewport{flex:1;overflow:hidden;position:relative;background:radial-gradient(circle at 50% 18%,color-mix(in srgb,var(--accent,#38bdf8) 14%,transparent),var(--bg,#060b16) 74%);display:flex;align-items:flex-start;justify-content:center;padding:18px 20px}
      .v50-iso-viewport.is-slide{padding-bottom:74px}
      .v50-iso-fit-wrap{transform-origin:top center;will-change:transform;transition:transform .25s ease;width:100%;max-width:1460px}
      .v50-iso-stage{width:100%;perspective:1400px;perspective-origin:50% 18%}
      .v50-iso-plane{width:100%;display:grid;grid-template-columns:repeat(auto-fill,minmax(275px,1fr));gap:20px;transform-style:preserve-3d;transition:transform .35s cubic-bezier(.22,1,.36,1);padding:20px;border-radius:16px;background-image:linear-gradient(color-mix(in srgb,var(--accent,#38bdf8) 8%,transparent) 1px,transparent 1px),linear-gradient(90deg,color-mix(in srgb,var(--accent,#38bdf8) 8%,transparent) 1px,transparent 1px);background-size:32px 32px;border:1px solid color-mix(in srgb,var(--accent,#38bdf8) 22%,transparent)}
      .v50-iso-plane.mode-tilt{transform:rotateX(14deg);transform-origin:center top}
      .v50-iso-plane.mode-flat{transform:none}
      .v50-iso-slab{position:relative;transform-style:preserve-3d;background:var(--panel,#0f172a);border:1px solid color-mix(in srgb,var(--accent,#38bdf8) 42%,var(--border,#334155));border-radius:12px;padding:12px 14px;box-shadow:0 14px 26px rgba(0,0,0,.45);transition:transform .2s ease,border-color .2s ease}
      .v50-iso-slab.has-offline{border-color:rgba(239,68,68,.75)}
      .v50-iso-plane.mode-tilt .v50-iso-slab::before{content:"";position:absolute;left:4px;right:4px;bottom:-9px;height:9px;background:linear-gradient(180deg,color-mix(in srgb,var(--accent,#38bdf8) 45%,var(--panel,#0f172a)),var(--bg,#060b16));transform-origin:top;transform:rotateX(-75deg);border-radius:0 0 8px 8px;border:1px solid color-mix(in srgb,var(--accent,#38bdf8) 28%,transparent);border-top:none;pointer-events:none}
      .v50-iso-plane.mode-tilt .v50-iso-slab.has-offline::before{background:linear-gradient(180deg,rgba(185,28,28,.55),var(--bg,#060b16));border-color:rgba(239,68,68,.38)}
      .v50-iso-chip{display:inline-flex;align-items:center;gap:5px;padding:3px 8px;border-radius:6px;font-size:10.5px;color:var(--text,#e2e8f0);box-shadow:0 2px 6px rgba(0,0,0,.28)}
      .v50-iso-chip.up{background:rgba(34,197,94,.16);border:1px solid rgba(34,197,94,.75)}
      .v50-iso-chip.down{background:rgba(239,68,68,.24);border:1px solid rgba(239,68,68,.9);font-weight:600}
      #v50-iso-slide h3 .ln-svg-ico,#v50-iso-modal h3 .ln-svg-ico,.v50-iso-slab .ln-svg-ico{color:var(--accent,#38bdf8)}
      #wallboard-bar{z-index:9992!important}
    `;
    document.head.appendChild(st);
  }

  function fitIsoToViewport(vp, isSlide) {
    if (!vp) return;
    const wrap = vp.querySelector(".v50-iso-fit-wrap");
    if (!wrap) return;
    wrap.style.transform = "scale(1)";
    const cs = getComputedStyle(vp);
    const padX = (parseFloat(cs.paddingLeft) || 0) + (parseFloat(cs.paddingRight) || 0);
    const padY = (parseFloat(cs.paddingTop) || 0) + (parseFloat(cs.paddingBottom) || 0);
    const availW = Math.max(200, vp.clientWidth - padX);
    const availH = Math.max(160, vp.clientHeight - padY - (isSlide ? 8 : 0));
    const rect = wrap.getBoundingClientRect();
    const contentW = Math.max(1, wrap.scrollWidth, rect.width);
    const contentH = Math.max(1, wrap.scrollHeight, rect.height);
    const scale = Math.min(1, availW / contentW, availH / contentH);
    wrap.style.transform = scale < 0.995 ? `scale(${scale.toFixed(4)})` : "scale(1)";
  }

  function renderIsoBody(container, nodes, siteFilter, mode, isSlide) {
    const filtered = (siteFilter && siteFilter !== "all")
      ? nodes.filter((n) => String(n.site || "").trim() === siteFilter)
      : nodes;
    const rooms = {};
    filtered.forEach((n) => {
      const rm = String(n.room || "Network").trim() || "Network";
      (rooms[rm] = rooms[rm] || []).push(n);
    });
    const entries = Object.entries(rooms).sort((a, b) => {
      const aDown = a[1].filter((n) => n.online === false || String(n.status || "").toLowerCase() === "offline").length;
      const bDown = b[1].filter((n) => n.online === false || String(n.status || "").toLowerCase() === "offline").length;
      if (bDown !== aDown) return bDown - aDown;
      return b[1].length - a[1].length;
    });
    const roomCards = entries.map(([rm, arr]) => {
      const upCount = arr.filter((n) => n.online !== false && String(n.status || "").toLowerCase() !== "offline").length;
      const downCount = arr.length - upCount;
      const chips = arr.map((n) => {
        const up = n.online !== false && String(n.status || "").toLowerCase() !== "offline";
        return `<span class="v50-iso-chip ${up ? "up" : "down"}" title="${esc(n.ip || n.id || "")}">${up ? "●" : "✕"} ${esc(n.label || n.id)}</span>`;
      }).join("");
      return `
        <div class="v50-iso-slab ${downCount > 0 ? "has-offline" : ""}">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:8px">
            <div style="font-weight:700;font-size:12.5px;color:var(--accent,#38bdf8)">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("building", 14) : ""}${esc(rm)}</div>
            <span style="font-size:10.5px;padding:1px 7px;border-radius:999px;background:${downCount > 0 ? "rgba(239,68,68,.2)" : "rgba(34,197,94,.16)"};color:${downCount > 0 ? "#fca5a5" : "#86efac"};font-weight:700">${upCount}/${arr.length}</span>
          </div>
          <div style="display:flex;flex-wrap:wrap;gap:5px">${chips}</div>
        </div>
      `;
    }).join("");
    const safeMode = mode === "flat" ? "flat" : "tilt";
    container.innerHTML = `
      <div class="v50-iso-fit-wrap">
        <div class="v50-iso-stage">
          <div class="v50-iso-plane mode-${safeMode}">
            ${roomCards || `<div class="hint" style="padding:24px">${esc(t("v50IsoNoNodes", "No devices found for this site."))}</div>`}
          </div>
        </div>
      </div>
    `;
    requestAnimationFrame(() => fitIsoToViewport(container, isSlide));
  }

  let _isoResizeHandler = null;

  async function buildIsometricView(opts = {}) {
    injectIsoStyles();
    const isSlide = Boolean(opts.slide);
    let nodes = [];
    try {
      const appNodes = window.LanMapApp?.getData?.()?.nodes;
      if (Array.isArray(appNodes) && appNodes.length) {
        nodes = appNodes;
      } else {
        const topo = await fetchJson("/api/topology");
        nodes = topo.nodes || [];
      }
    } catch (_) {}

    const sites = Array.from(new Set(nodes.map((n) => String(n.site || "").trim()).filter(Boolean))).sort();
    let activeSite = opts.site && opts.site !== "all" ? opts.site : (document.getElementById("filter-site")?.value || "all");
    if (activeSite !== "all" && !sites.includes(activeSite)) activeSite = "all";
    if (_isoMode !== "flat") _isoMode = "tilt";

    const id = isSlide ? "v50-iso-slide" : "v50-iso-modal";
    document.getElementById(id)?.remove();
    const root = document.createElement("div");
    root.id = id;
    if (isSlide) {
      root.style.cssText = "position:fixed;inset:0;z-index:9900;background:#060b16;display:flex;flex-direction:column";
    } else {
      root.style.cssText = "position:fixed;inset:0;z-index:9980;background:rgba(5,10,20,.88);display:flex;align-items:center;justify-content:center;padding:16px";
    }

    const siteOpts = `<option value="all">${esc(t("v50IsoAllSites", "All Sites"))}</option>` +
      sites.map((s) => `<option value="${esc(s)}" ${s === activeSite ? "selected" : ""}>${esc(s)}</option>`).join("");

    const headerHtml = `
      <div class="modal-head" style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;padding:10px 16px;background:var(--panel,#0f172a);border-bottom:1px solid var(--border,#334155)">
        <h3 style="margin:0;display:inline-flex;align-items:center;font-size:14px">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("box", 16) : ""}${esc(t("v50IsoTitle", "Isometric 3D Wallboard View"))}</h3>
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          ${sites.length > 0 ? `<select id="${id}-site" class="btn xs" style="min-width:120px" title="${esc(t("v50IsoSiteTip", "Filter by Site"))}">${siteOpts}</select>` : ""}
          <div style="display:inline-flex;gap:3px">
            <button type="button" class="btn xs ${_isoMode === "tilt" ? "primary" : ""}" data-iso-mode="tilt">${esc(t("v50IsoModeTilt", "2.5D"))}</button>
            <button type="button" class="btn xs ${_isoMode === "flat" ? "primary" : ""}" data-iso-mode="flat">${esc(t("v50IsoModeFlat", "Flat"))}</button>
          </div>
          <button type="button" class="btn xs" id="${id}-close" title="${esc(t("v54WbExit", "Exit"))}">✕</button>
        </div>
      </div>
    `;

    const vpClass = `v50-iso-viewport${isSlide ? " is-slide" : ""}`;
    if (isSlide) {
      root.innerHTML = `${headerHtml}<div class="${vpClass}" id="${id}-vp"></div>`;
    } else {
      root.innerHTML = `<div class="modal-card" style="width:min(1320px,96vw);height:min(90vh,880px);display:flex;flex-direction:column;overflow:hidden">${headerHtml}<div class="${vpClass}" id="${id}-vp"></div></div>`;
    }
    document.body.appendChild(root);

    const vp = root.querySelector(`#${id}-vp`);
    const repaint = () => renderIsoBody(vp, nodes, activeSite, _isoMode, isSlide);
    repaint();

    if (_isoResizeHandler) window.removeEventListener("resize", _isoResizeHandler);
    _isoResizeHandler = () => fitIsoToViewport(vp, isSlide);
    window.addEventListener("resize", _isoResizeHandler);

    root.querySelector(`#${id}-site`)?.addEventListener("change", (e) => {
      activeSite = e.target.value || "all";
      repaint();
      if (isSlide) {
        const fs = document.getElementById("filter-site");
        if (fs && fs.value !== activeSite) {
          fs.value = activeSite;
          fs.dispatchEvent(new Event("change"));
        }
      }
    });
    root.querySelectorAll("[data-iso-mode]").forEach((btn) => {
      btn.addEventListener("click", () => {
        _isoMode = btn.dataset.isoMode === "flat" ? "flat" : "tilt";
        root.querySelectorAll("[data-iso-mode]").forEach((b) => b.classList.toggle("primary", b.dataset.isoMode === _isoMode));
        const plane = vp.querySelector(".v50-iso-plane");
        if (plane) plane.className = `v50-iso-plane mode-${_isoMode}`;
        requestAnimationFrame(() => fitIsoToViewport(vp, isSlide));
      });
    });
    const cleanup = () => {
      if (_isoResizeHandler) { window.removeEventListener("resize", _isoResizeHandler); _isoResizeHandler = null; }
      root.remove();
      if (isSlide) {
        const vs = document.getElementById("wb-view-select");
        if (vs && vs.value === "iso3d") vs.value = "lan";
      }
    };
    root.querySelector(`#${id}-close`)?.addEventListener("click", cleanup);
    if (!isSlide) {
      root.addEventListener("click", (e) => { if (e.target === root) cleanup(); });
    }
  }

  function openIsometricModal(opts) { return buildIsometricView({ ...(opts || {}), slide: false }); }
  function openIsometricSlide(opts) { return buildIsometricView({ ...(opts || {}), slide: true }); }
  function closeIsometricSlide() {
    if (_isoResizeHandler) { window.removeEventListener("resize", _isoResizeHandler); _isoResizeHandler = null; }
    document.getElementById("v50-iso-slide")?.remove();
  }

  // ── 10. Conditional PrusaLink 3D Printer Stats Card (only when active) ───

  function fmtSec(sec) {
    const s = Math.max(0, Math.round(Number(sec || 0)));
    if (!s) return "—";
    const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60);
    return h ? `${h}h ${m}m` : `${m}m`;
  }

  async function mountPrusaStatsCard() {
    let d = null;
    try { d = await fetchJson("/api/v50/prusa/status"); } catch (_) { return; }
    const existing = document.getElementById("v50-prusa-stats-card");
    if (!d || !d.active) {
      if (existing) existing.remove();
      return;
    }
    const card = ensureCard("stats-grid", "v50-prusa-stats-card");
    if (!card) return;
    const pr = (d.details && d.details.printer) || d.details || {};
    const jSt = (d.details && d.details.job) || {};
    const jInfo = d.jobInfo || {};
    const hasJob = Boolean(jInfo.fileName || jInfo.progress != null || jSt.progress != null);
    const state = d.ok ? String(pr.state || jInfo.state || "ONLINE") : "OFFLINE";
    const stCol = state === "PRINTING" ? "#38bdf8" : (d.ok ? "#22c55e" : "#ef4444");
    const noz = pr.temp_nozzle != null ? `${Math.round(pr.temp_nozzle)}° / ${Math.round(pr.target_nozzle || 0)}°C` : "—";
    const bed = pr.temp_bed != null ? `${Math.round(pr.temp_bed)}° / ${Math.round(pr.target_bed || 0)}°C` : "—";
    const spd = pr.speed != null ? `${pr.speed}% / ${pr.flow ?? 100}%` : "—";
    const zVal = pr.axis_z != null ? `${Number(pr.axis_z).toFixed(1)} mm` : "—";
    const rawProg = jInfo.progress != null ? jInfo.progress : jSt.progress;
    const prog = rawProg != null ? Math.max(0, Math.min(100, Number(rawProg))) : null;
    const remSec = jInfo.timeRemaining != null ? jInfo.timeRemaining : jSt.time_remaining;
    const elapSec = jInfo.timePrinting != null ? jInfo.timePrinting : jSt.time_printing;
    const etaStr = remSec ? new Date(Date.now() + Number(remSec) * 1000).toTimeString().slice(0, 5) : "—";
    const jobId = jInfo.id != null ? jInfo.id : jSt.id;
    const isPaused = state.toUpperCase() === "PAUSED";
    const isPrinting = state.toUpperCase() === "PRINTING";
    const sizeStr = jInfo.fileSize ? (jInfo.fileSize > 1048576 ? `${(jInfo.fileSize / 1048576).toFixed(1)} MB` : `${Math.round(jInfo.fileSize / 1024)} KB`) : "";
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <div style="display:flex;align-items:center;gap:6px;min-width:0">
          <h3>🖨️ ${esc(t("v50PrusaTitle", "PrusaLink 3D Printer"))}</h3>
          <span class="badge" style="color:${stCol};border-color:${stCol};font-weight:700">${esc(state)}</span>
        </div>
        <div style="display:flex;gap:4px">
          ${d.ok ? `<button type="button" class="btn xs" id="v50-prusa-files-btn">📂 ${esc(t("v50PrusaFilesBtn", "Files"))}</button>` : ""}
          ${d.url ? `<a class="btn xs" href="${esc(d.url)}" target="_blank" rel="noopener" title="${esc(d.host)}">↗</a>` : ""}
          <button type="button" class="btn xs" id="v50-prusa-ref">↻</button>
        </div>
      </div>
      ${d.ok ? `
        <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:6px;text-align:center;margin-bottom:8px">
          <div style="padding:5px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v50PrusaNozzle", "Nozzle"))}</div><b>${esc(noz)}</b></div>
          <div style="padding:5px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v50PrusaBed", "Bed"))}</div><b>${esc(bed)}</b></div>
          <div style="padding:5px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v50PrusaSpeed", "Speed/Flow"))}</div><b>${esc(spd)}</b></div>
          <div style="padding:5px;border:1px solid var(--border);border-radius:8px"><div class="hint">Z</div><b>${esc(zVal)}</b></div>
        </div>
        ${hasJob ? `
          ${jInfo.fileName ? `<div style="font-size:12px;font-weight:700;margin-bottom:4px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="${esc(jInfo.fileName)}">📄 ${esc(jInfo.fileName)} ${sizeStr ? `<span class="hint">(${esc(sizeStr)})</span>` : ""}</div>` : ""}
          <div style="margin-bottom:4px;display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;font-size:11.5px">
            <span><b>${prog != null ? prog.toFixed(1) + "%" : "—"}</b> ${esc(t("v50PrusaProgress", "Print Progress"))}</span>
            <span class="hint">⏳ ${esc(t("v50PrusaElapsed", "Elapsed"))}: ${esc(fmtSec(elapSec))} · ⏱ ${esc(fmtSec(remSec))} ${esc(t("v50PrusaLeft", "left"))} · ${esc(t("v50PrusaEta", "ETA"))} ${esc(etaStr)}</span>
          </div>
          ${prog != null ? `<div style="height:8px;background:rgba(148,163,184,.16);border-radius:999px;overflow:hidden;margin-bottom:8px"><div style="height:100%;width:${prog}%;background:#38bdf8;transition:width .3s"></div></div>` : ""}
          ${jobId != null ? `
            <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap">
              ${!isPaused ? `<button type="button" class="btn xs v50-pr-act" data-act="pause" title="${esc(t("v50PrusaPauseTip", "Pause running job (can be resumed later)"))}">⏸ ${esc(t("v50PrusaPause", "Pause"))}</button>` : ""}
              ${(isPaused || !isPrinting) ? `<button type="button" class="btn xs primary v50-pr-act" data-act="resume" title="${esc(t("v50PrusaResumeTip", "Resume paused job"))}">▶ ${esc(t("v50PrusaResume", "Resume"))}</button>` : ""}
              <button type="button" class="btn xs v50-pr-act" data-act="stop" style="border-color:#ef4444;color:#ef4444" title="${esc(t("v50PrusaStopTip", "Stop job permanently (cannot be resumed)"))}">⏹ ${esc(t("v50PrusaStop", "Stop"))}</button>
              <span class="hint" id="v50-pr-msg" style="font-size:11px"></span>
            </div>
          ` : ""}
        ` : `<div class="hint" style="font-size:11.5px">${esc(d.host)} · ${esc(t("v50PrusaIdle", "No active print job."))}</div>`}
        <div id="v50-prusa-files-drawer" style="display:none;margin-top:8px;padding-top:8px;border-top:1px solid var(--border)"></div>
      ` : `<div class="hint" style="color:#ef4444;font-size:11.5px">✕ ${esc(d.error || "Unreachable")}</div>`}
    `;
    card.querySelector("#v50-prusa-ref")?.addEventListener("click", mountPrusaStatsCard);
    card.querySelector("#v50-prusa-files-btn")?.addEventListener("click", () => {
      const dr = card.querySelector("#v50-prusa-files-drawer");
      if (!dr) return;
      if (dr.style.display === "block") { dr.style.display = "none"; return; }
      dr.style.display = "block";
      let curStorage = "usb";
      let curPath = "";
      const renderDrawer = async () => {
        dr.innerHTML = `<div class="hint" style="font-size:11px">Loading PrusaLink storage & files…</div>`;
        const stRes = await fetchJson("/api/v50/prusa/storage").catch(() => ({ storage_list: [] }));
        const storages = stRes.storage_list || [];
        if (storages.length && !storages.some((s) => (s.path || "").replace(/^\//, "") === curStorage)) {
          curStorage = (storages[0].path || "usb").replace(/^\//, "") || "usb";
        }
        const fRes = await fetchJson(`/api/v50/prusa/files?storage=${encodeURIComponent(curStorage)}&path=${encodeURIComponent(curPath)}`).catch(() => ({ children: [] }));
        const items = fRes.children || [];
        const fmtB = (b) => b > 1073741824 ? `${(b / 1073741824).toFixed(1)} GB` : (b > 1048576 ? `${(b / 1048576).toFixed(1)} MB` : `${Math.round((b || 0) / 1024)} KB`);
        dr.innerHTML = `
          <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin-bottom:6px">
            <select id="v50-pr-stor" style="padding:2px 6px;font-size:11px">
              ${(storages.length ? storages : [{ path: "/usb", name: "USB" }]).map((s) => {
                const sid = (s.path || "usb").replace(/^\//, "") || "usb";
                const freeTxt = s.free_space != null ? ` (${fmtB(s.free_space)} free)` : "";
                return `<option value="${esc(sid)}" ${sid === curStorage ? "selected" : ""}>💾 ${esc(s.name || sid)}${esc(freeTxt)}</option>`;
              }).join("")}
            </select>
            ${curPath ? `<button type="button" class="btn xs" id="v50-pr-up">⬆ ..</button>` : ""}
            <label class="btn xs primary" style="cursor:pointer;margin-left:auto">📤 ${esc(t("v50PrusaUploadBtn", "Upload G-Code"))}<input id="v50-pr-upfile" type="file" accept=".gcode,.bgcode,.gco" style="display:none" /></label>
            <label style="font-size:11px;display:inline-flex;align-items:center;gap:3px"><input type="checkbox" id="v50-pr-pau" /> ${esc(t("v50PrusaPrintAfter", "Auto-print"))}</label>
          </div>
          <div id="v50-pr-upmsg" class="hint" style="font-size:11px;margin-bottom:4px">${curPath ? `/${esc(curStorage)}/${esc(curPath)}` : `/${esc(curStorage)}/`}</div>
          <div style="max-height:160px;overflow:auto;display:flex;flex-direction:column;gap:3px;font-size:11.5px">
            ${items.length ? items.map((it) => {
              const isDir = String(it.type || "").toUpperCase() === "FOLDER";
              const name = it.display_name || it.name || "";
              const fullP = curPath ? `${curPath}/${it.name}` : it.name;
              return `<div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:3px 0;border-bottom:1px solid var(--border)">
                <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${isDir ? "📁" : "📄"} ${isDir ? `<a href="#" class="v50-pr-dir" data-p="${esc(fullP)}" style="color:var(--accent)">${esc(name)}</a>` : esc(name)} ${it.size ? `<span class="hint">(${fmtB(it.size)})</span>` : ""}</span>
                ${!isDir ? `<button type="button" class="btn xs v50-pr-print" data-p="${esc(fullP)}">▶</button>` : ""}
              </div>`;
            }).join("") : `<div class="hint">${esc(fRes.error || t("v50PrusaNoFiles", "No files in this folder."))}</div>`}
          </div>
        `;
        dr.querySelector("#v50-pr-stor")?.addEventListener("change", (e) => { curStorage = e.target.value; curPath = ""; renderDrawer(); });
        dr.querySelector("#v50-pr-up")?.addEventListener("click", () => { curPath = curPath.split("/").slice(0, -1).join("/"); renderDrawer(); });
        dr.querySelectorAll(".v50-pr-dir").forEach((a) => a.addEventListener("click", (e) => { e.preventDefault(); curPath = a.dataset.p; renderDrawer(); }));
        dr.querySelectorAll(".v50-pr-print").forEach((b) => b.addEventListener("click", async () => {
          if (!window.confirm(`Start printing ${b.dataset.p}?`)) return;
          await fetchJson("/api/v50/prusa/start-print", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ storage: curStorage, path: b.dataset.p }) });
          setTimeout(mountPrusaStatsCard, 700);
        }));
        dr.querySelector("#v50-pr-upfile")?.addEventListener("change", (e) => {
          const file = e.target.files?.[0];
          if (!file) return;
          const upmsg = dr.querySelector("#v50-pr-upmsg");
          if (upmsg) upmsg.textContent = `Uploading ${file.name}…`;
          const fr = new FileReader();
          fr.onload = async () => {
            try {
              const b64 = String(fr.result || "").split(",")[1] || "";
              const targetPath = curPath ? `${curPath}/${file.name}` : file.name;
              await fetchJson("/api/v50/prusa/upload", {
                method: "POST", headers: adminHeaders(),
                body: JSON.stringify({ storage: curStorage, path: targetPath, contentBase64: b64, printAfterUpload: Boolean(dr.querySelector("#v50-pr-pau")?.checked) }),
              });
              if (upmsg) upmsg.textContent = `✓ Uploaded ${file.name}`;
              renderDrawer();
            } catch (err) {
              if (upmsg) upmsg.textContent = `✕ ${err.message}`;
            }
          };
          fr.readAsDataURL(file);
        });
      };
      renderDrawer();
    });
    card.querySelectorAll(".v50-pr-act").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const act = btn.dataset.act;
        if (act === "stop" && !window.confirm(t("v50PrusaStopConfirm", "Stop this print job permanently? It cannot be resumed."))) return;
        const msg = card.querySelector("#v50-pr-msg");
        if (msg) msg.textContent = "…";
        try {
          await fetchJson("/api/v50/prusa/job-action", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ action: act, jobId }) });
          if (msg) msg.textContent = "✓";
          setTimeout(mountPrusaStatsCard, 600);
        } catch (err) {
          if (msg) msg.textContent = `✕ ${err.message}`;
        }
      });
    });
  }

  function boot() {
    mountSchedulerCard();
    mountJsmAssetsCard();
    mountWorkspacesCard();
    mountStatusPageCard();
    mountQuarantineCard();
    mountSyslogRulesCard();
    mountDrDrillCard();
    mountTcoCard();
    mountPrusaStatsCard();
    setTimeout(mountPrusaStatsCard, 1200);
    document.getElementById("tab-audit")?.addEventListener("click", () => {
      mountQuarantineCard();
      mountSyslogRulesCard();
      mountDrDrillCard();
    });
    document.getElementById("tab-stats")?.addEventListener("click", () => {
      mountTcoCard();
      mountPrusaStatsCard();
      setTimeout(mountPrusaStatsCard, 450);
    });
    document.querySelectorAll(".btn-save-integ-alias").forEach((b) => {
      b.addEventListener("click", () => setTimeout(mountPrusaStatsCard, 800));
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 260));
  else setTimeout(boot, 260);

  window.LanMapV50 = {
    openIsometricModal,
    openIsometricSlide,
    closeIsometricSlide,
    refreshPrusa: mountPrusaStatsCard,
    refreshLanguage: () => { mountQuarantineCard(); mountSyslogRulesCard(); mountDrDrillCard(); mountTcoCard(); mountPrusaStatsCard(); },
  };
})();;

/* === lannoc-v51.js === */
/* LAN NOC v5.1 — Phase 10 Deeper Local AI / Self-Hosted Ollama Integration UI:
 * 1. Opt-In AI Automation & Reporting Preferences (Settings → ai)
 * 2. AI Incident Write-Up & Full Client-Ready Report Author (Audit — MD / Branded PDF / Ticket Push)
 * 3. AI Config-Drift Diff & CVE Remediation Explainer (Audit)
 * 4. AI Executive NOC Narrative (Stats)
 * 5. AI-Assisted CSV/JSON Import & Fuzzy CMDB Device Matcher Modal (Tools)
 * 6. Natural-Language Topology Map Query & Highlighting Modal (Tools)
 */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const curLang = () => (window.LanMapI18n?.getLang?.() || "en");

  function adminHeaders() {
    const h = { "Content-Type": "application/json" };
    try {
      const tok = (sessionStorage.getItem("lanmap_auth_token_v1") || localStorage.getItem("lanmap_admin_token_v1")) || sessionStorage.getItem("lanmap_admin_token");
      if (tok) h["X-LanMap-Token"] = tok;
    } catch (_) {}
    return h;
  }

  async function fetchJson(url, opts) {
    const r = await fetch(url, opts);
    const txt = await r.text();
    let j = null;
    try { j = txt ? JSON.parse(txt) : {}; } catch (_) {}
    if (!r.ok) throw new Error((j && (j.error || j.message)) || `HTTP ${r.status}`);
    return j || {};
  }

  function ensureCard(gridId, cardId) {
    const grid = document.getElementById(gridId);
    if (!grid) return null;
    let card = document.getElementById(cardId);
    if (!card) {
      card = document.createElement("div");
      card.id = cardId;
      card.className = "stats-chart-card";
      grid.appendChild(card);
    }
    return card;
  }

  // ── 1. Opt-In AI Preferences (Settings → ai) ─────────────────────────────

  function mountAiOptsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid || document.getElementById("settings-v51-ai-opts-card")) return;
    const card = document.createElement("div");
    card.id = "settings-v51-ai-opts-card";
    card.className = "settings-card";
    card.dataset.v26Cat = "ai";
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🧠 ${esc(t("v51AiOptsTitle", "Deeper Local AI Features (Opt-In)"))}</h3>
        <span class="badge" id="v51-ai-badge">Local Ollama</span>
      </div>
      <p class="hint" style="margin:0 0 8px">${esc(t("v51AiOptsDesc", "100% optional, local-only AI capabilities using your configured Ollama / OpenAI-compatible server for Flows, Executive Reports, Incident Write-Ups, and Fuzzy Import Matching."))}</p>
      <div style="display:flex;flex-direction:column;gap:6px;margin-bottom:10px;font-size:12px">
        <label class="chk"><input type="checkbox" id="v51-opt-inc" /><span>${esc(t("v51OptInc", "Auto-offer AI Incident Write-Ups & Client-Ready Reports"))}</span></label>
        <label class="chk"><input type="checkbox" id="v51-opt-exec" checked /><span>${esc(t("v51OptExec", "Include AI Narrative in Executive NOC Reports"))}</span></label>
        <label class="chk"><input type="checkbox" id="v51-opt-flow" checked /><span>${esc(t("v51OptFlow", "Enable AI Triage / Decision Node in Visual Flows"))}</span></label>
      </div>
      <div style="display:flex;gap:8px;align-items:center">
        <button type="button" class="btn xs primary" id="v51-opt-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        <span class="hint" id="v51-opt-st" style="font-size:11px"></span>
      </div>
    `;
    grid.appendChild(card);

    fetchJson("/api/v51/ai/options").then((c) => {
      card.querySelector("#v51-opt-inc").checked = !!c.autoDraftIncidents;
      card.querySelector("#v51-opt-exec").checked = c.includeInExecReports !== false;
      card.querySelector("#v51-opt-flow").checked = c.enableFlowTriage !== false;
      const b = card.querySelector("#v51-ai-badge");
      if (b) b.textContent = c.aiConfigured ? `✓ ${c.model}` : t("v51AiFallback", "Heuristic Fallback");
    }).catch(() => {});

    card.querySelector("#v51-opt-save")?.addEventListener("click", async () => {
      await fetchJson("/api/v51/ai/options", {
        method: "POST", headers: adminHeaders(),
        body: JSON.stringify({
          autoDraftIncidents: card.querySelector("#v51-opt-inc").checked,
          includeInExecReports: card.querySelector("#v51-opt-exec").checked,
          enableFlowTriage: card.querySelector("#v51-opt-flow").checked,
          defaultLang: curLang(),
        }),
      });
      card.querySelector("#v51-opt-st").textContent = t("v48SavedOk", "Saved ✓");
    });
  }

  // ── 2. AI Incident Write-Up & Full Client-Ready Report Author (Audit) ────

  function mountAiIncidentCard() {
    const card = ensureCard("audit-grid", "v51-ai-incident-card");
    if (!card) return;
    let lastReport = null;
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>🧠 ${esc(t("v51IncTitle", "AI Incident Write-Up & Report Author"))}</h3>
        <button type="button" class="btn xs primary" id="v51-inc-draft">✨ ${esc(t("v51IncDraftBtn", "Draft Incident Report"))}</button>
      </div>
      <div style="display:grid;grid-template-columns:1.3fr 1fr 72px;gap:6px;margin-bottom:6px">
        <input id="v51-inc-t" type="text" placeholder="${esc(t("v51IncTitlePh", "Incident title (e.g. Core Switch Outage)"))}" style="font-size:11.5px" />
        <input id="v51-inc-dev" type="text" placeholder="${esc(t("v49PmNodePh", "Device / IP"))}" style="font-size:11.5px" />
        <input id="v51-inc-dur" type="number" min="1" value="15" style="font-size:11.5px" title="Duration (min)" />
      </div>
      <textarea id="v51-inc-notes" rows="2" placeholder="${esc(t("v51IncNotesPh", "Optional operator notes, symptoms, or root-cause clues…"))}" style="width:100%;box-sizing:border-box;font-size:11.5px;margin-bottom:6px"></textarea>
      <div id="v51-inc-actions" style="display:none;gap:6px;flex-wrap:wrap;margin-bottom:6px">
        <button type="button" class="btn xs" id="v51-inc-md">⬇ MD</button>
        <button type="button" class="btn xs" id="v51-inc-pdf">🖨️ PDF</button>
        <button type="button" class="btn xs primary" id="v51-inc-tk">🎫 ${esc(t("v51IncPushTk", "Push to Ticket"))}</button>
        <span class="hint" id="v51-inc-src" style="font-size:10.5px;margin-left:auto"></span>
      </div>
      <pre id="v51-inc-out" style="display:none;max-height:200px;overflow:auto;white-space:pre-wrap;font-size:11px;padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--surface,var(--panel-2));margin:0"></pre>
    `;
    card.querySelector("#v51-inc-draft")?.addEventListener("click", async () => {
      const out = card.querySelector("#v51-inc-out");
      const acts = card.querySelector("#v51-inc-actions");
      out.style.display = "block";
      out.textContent = "Drafting incident report…";
      try {
        lastReport = await fetchJson("/api/v51/ai/incident-report", {
          method: "POST", headers: adminHeaders(),
          body: JSON.stringify({
            title: card.querySelector("#v51-inc-t").value || "Network Incident Report",
            device: card.querySelector("#v51-inc-dev").value || "Core Gateway",
            durationMin: Number(card.querySelector("#v51-inc-dur").value || 15),
            notes: card.querySelector("#v51-inc-notes").value || "",
            lang: curLang(),
          }),
        });
        out.textContent = lastReport.markdown || "";
        acts.style.display = "flex";
        card.querySelector("#v51-inc-src").textContent = `${lastReport.source} · SLA -${lastReport.slaImpactPct}%`;
      } catch (e) { out.textContent = `✕ ${e.message}`; }
    });
    card.querySelector("#v51-inc-md")?.addEventListener("click", () => {
      if (!lastReport) return;
      const a = document.createElement("a");
      a.href = URL.createObjectURL(new Blob([lastReport.markdown || ""], { type: "text/markdown;charset=utf-8" }));
      a.download = `${lastReport.id || "incident-report"}.md`;
      a.click();
    });
    card.querySelector("#v51-inc-pdf")?.addEventListener("click", () => {
      if (!lastReport) return;
      const w = window.open("", "_blank");
      if (w) { w.document.write(lastReport.html || ""); w.document.close(); setTimeout(() => w.print(), 250); }
    });
    card.querySelector("#v51-inc-tk")?.addEventListener("click", async () => {
      if (!lastReport) return;
      const r = await fetchJson("/api/v48/ticketing/create", {
        method: "POST", headers: adminHeaders(),
        body: JSON.stringify({ subject: lastReport.title, description: lastReport.markdown, nodeIp: lastReport.ip, source: "ai_incident" }),
      });
      card.querySelector("#v51-inc-src").textContent = `🎫 ${r.ticket?.id || "Created"} ✓`;
    });
  }

  // ── 3. AI Config-Drift Diff & CVE Remediation Explainer (Audit) ──────────

  function mountAiExplainerCard() {
    const card = ensureCard("audit-grid", "v51-ai-explainer-card");
    if (!card) return;
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>🛡️ ${esc(t("v51ExpTitle", "AI Config-Drift & CVE Explainer"))}</h3>
        <div style="display:flex;gap:4px">
          <select id="v51-exp-kind" style="font-size:11px;padding:2px 5px"><option value="diff">Config Diff</option><option value="cve">CVE / Advisory</option></select>
          <button type="button" class="btn xs primary" id="v51-exp-go">🧠 ${esc(t("v51ExpBtn", "Explain & Draft Fix"))}</button>
        </div>
      </div>
      <textarea id="v51-exp-in" rows="2" placeholder="${esc(t("v51ExpPh", "Paste a router/switch config diff or CVE advisory…"))}" style="width:100%;box-sizing:border-box;font-size:11.5px;margin-bottom:6px"></textarea>
      <pre id="v51-exp-out" style="display:none;max-height:180px;overflow:auto;white-space:pre-wrap;font-size:11px;padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--surface,var(--panel-2));margin:0"></pre>
    `;
    card.querySelector("#v51-exp-go")?.addEventListener("click", async () => {
      const out = card.querySelector("#v51-exp-out");
      out.style.display = "block";
      out.textContent = "Analyzing…";
      try {
        const r = await fetchJson("/api/v51/ai/explain", {
          method: "POST", headers: adminHeaders(),
          body: JSON.stringify({ kind: card.querySelector("#v51-exp-kind").value, content: card.querySelector("#v51-exp-in").value, lang: curLang() }),
        });
        out.textContent = r.explanation || "";
      } catch (e) { out.textContent = `✕ ${e.message}`; }
    });
  }

  // ── 4. AI Executive NOC Narrative (Stats) ────────────────────────────────

  function mountAiExecCard() {
    const card = ensureCard("stats-grid", "v51-ai-exec-card");
    if (!card) return;
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>📊 ${esc(t("v51ExecTitle", "AI Executive NOC Narrative"))}</h3>
        <button type="button" class="btn xs primary" id="v51-exec-go">✨ ${esc(t("v51ExecBtn", "Generate Summary"))}</button>
      </div>
      <div id="v51-exec-out" class="hint" style="font-size:11.5px;white-space:pre-wrap">${esc(t("v51ExecHint", "Generate a concise executive health, risk, and action summary in your active UI language using Local Ollama."))}</div>
    `;
    card.querySelector("#v51-exec-go")?.addEventListener("click", async () => {
      const out = card.querySelector("#v51-exec-out");
      out.textContent = "Generating executive narrative…";
      try {
        const r = await fetchJson("/api/v51/ai/exec-summary", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ lang: curLang() }) });
        out.textContent = r.narrative || "";
      } catch (e) { out.textContent = `✕ ${e.message}`; }
    });
  }

  // ── 5. AI Fuzzy Data Import & CMDB Matcher Modal ─────────────────────────

  function openFuzzyImportModal() {
    document.getElementById("v51-fuzzy-modal")?.remove();
    const bd = document.createElement("div");
    bd.id = "v51-fuzzy-modal";
    bd.style.cssText = "position:fixed;inset:0;z-index:9980;background:rgba(5,10,20,.82);display:flex;align-items:center;justify-content:center;padding:16px";
    bd.innerHTML = `
      <div class="modal-card" style="width:min(820px,95vw);max-height:88vh;display:flex;flex-direction:column">
        <div class="modal-head">
          <h3>🔀 ${esc(t("v51FuzzyTitle", "AI-Assisted Import Mapper & Fuzzy CMDB Matcher"))}</h3>
          <button type="button" class="btn xs" id="v51-fz-x">✕</button>
        </div>
        <div style="padding:14px;overflow:auto;display:flex;flex-direction:column;gap:8px">
          <div class="hint" style="font-size:11.5px">${esc(t("v51FuzzyHint", "Paste CSV or JSON rows (e.g. from IT Glue, NetBox, Snipe-IT, or spreadsheets) to auto-map columns and fuzzy-match against live LAN NOC devices."))}</div>
          <textarea id="v51-fz-in" rows="5" placeholder="Host,IPAddr,SerialNo&#10;Core-SW1,192.168.0.2,SN12345" style="width:100%;box-sizing:border-box;font-family:monospace;font-size:11.5px"></textarea>
          <button type="button" class="btn xs primary" id="v51-fz-run" style="align-self:flex-start">🧠 ${esc(t("v51FuzzyRun", "Map & Match Devices"))}</button>
          <div id="v51-fz-out" style="font-size:11.5px"></div>
        </div>
      </div>
    `;
    document.body.appendChild(bd);
    bd.querySelector("#v51-fz-x")?.addEventListener("click", () => bd.remove());
    bd.addEventListener("click", (e) => { if (e.target === bd) bd.remove(); });
    bd.querySelector("#v51-fz-run")?.addEventListener("click", async () => {
      const out = bd.querySelector("#v51-fz-out");
      out.textContent = "Matching…";
      try {
        const r = await fetchJson("/api/v51/ai/fuzzy-match", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ rawText: bd.querySelector("#v51-fz-in").value }) });
        const cmap = Object.entries(r.columnMap || {}).map(([k, v]) => `<code>${esc(k)}</code> → <b>${esc(v)}</b>`).join(" · ");
        const rows = (r.matches || []).map((m) => `
          <div style="display:flex;justify-content:space-between;gap:8px;padding:5px 0;border-bottom:1px solid var(--border)">
            <span><b>${esc(m.imported.name || m.imported.ip || "Row")}</b> <span class="hint">${esc(m.imported.ip || "")}</span></span>
            <span>${m.matchedNodeId ? `→ <b>${esc(m.matchedLabel)}</b> <span class="badge" style="color:#22c55e">${m.confidencePct}%</span>` : `<span class="badge">New</span>`} <span class="hint">${esc(m.reason)}</span></span>
          </div>
        `).join("");
        out.innerHTML = `<div style="margin-bottom:6px">Columns: ${cmap || "default"}</div>${rows}`;
      } catch (e) { out.textContent = `✕ ${e.message}`; }
    });
  }

  // ── 6. Natural-Language Map Filter & Search Modal ────────────────────────

  function openNlMapQueryModal() {
    document.getElementById("v51-nlq-modal")?.remove();
    const bd = document.createElement("div");
    bd.id = "v51-nlq-modal";
    bd.style.cssText = "position:fixed;inset:0;z-index:9980;background:rgba(5,10,20,.82);display:flex;align-items:center;justify-content:center;padding:16px";
    bd.innerHTML = `
      <div class="modal-card" style="width:min(640px,94vw)">
        <div class="modal-head">
          <h3>🔍 ${esc(t("v51NlqTitle", "Natural-Language Map Filter"))}</h3>
          <button type="button" class="btn xs" id="v51-nlq-x">✕</button>
        </div>
        <div style="padding:14px;display:flex;flex-direction:column;gap:8px">
          <input id="v51-nlq-in" type="text" placeholder="${esc(t("v51NlqPh", "e.g. Show offline devices, Highlight VLAN 20, Find all switches…"))}" style="width:100%;box-sizing:border-box" />
          <button type="button" class="btn xs primary" id="v51-nlq-go" style="align-self:flex-start">🧠 ${esc(t("v51NlqBtn", "Query & Highlight on Map"))}</button>
          <div id="v51-nlq-out" class="hint" style="font-size:12px"></div>
        </div>
      </div>
    `;
    document.body.appendChild(bd);
    bd.querySelector("#v51-nlq-x")?.addEventListener("click", () => bd.remove());
    bd.addEventListener("click", (e) => { if (e.target === bd) bd.remove(); });
    bd.querySelector("#v51-nlq-go")?.addEventListener("click", async () => {
      const out = bd.querySelector("#v51-nlq-out");
      out.textContent = "Querying topology…";
      try {
        const r = await fetchJson("/api/v51/ai/map-query", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ query: bd.querySelector("#v51-nlq-in").value }) });
        out.innerHTML = `<b>${esc(r.summary)}</b><br/>${(r.matchedIds || []).slice(0, 15).map((id) => `<span class="badge" style="margin:2px">${esc(id)}</span>`).join("")}`;
        if ((r.matchedIds || []).length) {
          document.getElementById("tab-map")?.click();
          const set = new Set(r.matchedIds);
          document.querySelectorAll("[data-node-id]").forEach((el) => {
            el.style.opacity = set.has(el.getAttribute("data-node-id")) ? "1" : "0.22";
          });
        }
      } catch (e) { out.textContent = `✕ ${e.message}`; }
    });
  }

  function boot() {
    mountAiOptsCard();
    mountAiIncidentCard();
    mountAiExplainerCard();
    mountAiExecCard();
    document.getElementById("tab-audit")?.addEventListener("click", () => {
      mountAiIncidentCard();
      mountAiExplainerCard();
    });
    document.getElementById("tab-stats")?.addEventListener("click", mountAiExecCard);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 290));
  else setTimeout(boot, 290);

  window.LanMapV51 = {
    openFuzzyImportModal,
    openNlMapQueryModal,
    refreshLanguage: () => { mountAiIncidentCard(); mountAiExplainerCard(); mountAiExecCard(); },
  };
})();;

/* === lannoc-v52.js === */
/* LAN NOC v5.2 — Phase 11 UI:
 * 1. NetFlow / sFlow / IPFIX Traffic Collector & Conversation Matrix (Stats)
 * 2. Rack Environmental & Leak Sensor Wall (Rack tab)
 * 3. ISP Outage & SLA Dispute Evidence Pack (Audit)
 * 4. Automated Settings & Snapshot Backup to TrueNAS & Google Drive (Settings -> Backups)
 */
(() => {
  "use strict";

  const t = (k, fb) => (window.LanMapI18n?.t?.(`ui.${k}`, fb) || fb);
  const trMsg = (s) => (window.LanMapI18n?.translateMsg?.(String(s || "")) || String(s || ""));
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function adminHeaders() {
    if (window.LanMapCore?.adminHeaders) return window.LanMapCore.adminHeaders();
    const h = { "Content-Type": "application/json" };
    try {
      const tok = (sessionStorage.getItem("lanmap_auth_token_v1") || localStorage.getItem("lanmap_admin_token_v1")) || sessionStorage.getItem("lanmap_admin_token");
      if (tok) h["X-LanMap-Token"] = tok;
    } catch (_) {}
    return h;
  }

  async function fetchJson(url, opts) {
    const r = await fetch(url, opts);
    const txt = await r.text();
    let j = null;
    try { j = txt ? JSON.parse(txt) : {}; } catch (_) {}
    if (!r.ok) throw new Error((j && (j.error || j.message)) || `HTTP ${r.status}`);
    return j || {};
  }

  // ── 1. NetFlow / sFlow / IPFIX Collector & Conversation Matrix (Stats) ────
  async function mountNetflowCard() {
    const grid = document.getElementById("stats-grid");
    if (!grid) return;
    let card = document.getElementById("v52-netflow-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v52-netflow-card";
      card.className = "stats-chart-card full-span";
      card.dataset.statsId = "v52-netflow-card";
      grid.appendChild(card);
    }
    await refreshNetflowCard(card);
  }

  async function refreshNetflowCard(card) {
    if (!card) return;
    let d = {};
    try { d = await fetchJson("/api/v52/netflow/matrix"); } catch (_) {}
    const rows = (d.conversations || []).slice(0, 15).map((c) => `
      <tr>
        <td><b>${esc(c.srcName)}</b> <small class="hint">${esc(c.src)}</small></td>
        <td>→ <b>${esc(c.dstName)}</b> <small class="hint">${esc(c.dst)}</small></td>
        <td><code>${esc(c.proto)}/${esc(c.dstPort)}</code></td>
        <td><b>${esc(c.mb)} MB</b></td>
        <td>${esc(c.packets)}</td>
        <td>${c.crossVlan ? `<span class="badge" style="background:#f59e0b;color:#0f172a">${esc(t("v52NfCross", "Cross-VLAN"))}</span>` : `<span class="hint">${esc(t("v52NfSameLan", "Same-LAN"))}</span>`}</td>
      </tr>`).join("");
    card.innerHTML = `
      <div class="v24-head" style="margin-bottom:6px">
        <h3>🌊 ${esc(t("v52NfTitle", "NetFlow / sFlow / IPFIX Traffic Matrix"))} <span class="badge" style="background:${d.running ? "#16a34a" : "#475569"};color:#fff">${d.running ? `LIVE :${d.netflowPort}/:${d.sflowPort}` : esc(t("v52NfStopped", "STOPPED"))}</span></h3>
        <div style="display:flex;gap:6px;flex-wrap:wrap">
          <button type="button" class="btn xs ${d.running ? "danger" : "primary"}" id="v52-nf-toggle">${d.running ? `⏹ ${esc(t("v52NfStop", "Stop Collector"))}` : `▶ ${esc(t("v52NfStart", "Start UDP :2055 / :6343"))}`}</button>
          <button type="button" class="btn xs" id="v52-nf-sample">🧪 ${esc(t("v52NfSample", "Ingest Sample Flows"))}</button>
          <button type="button" class="btn xs" id="v52-nf-refresh">🔄</button>
        </div>
      </div>
      <p class="hint" style="margin-bottom:8px">${esc(t("v52NfHint", "Zero-dependency UDP collector for router/switch NetFlow v5/v9, IPFIX (:2055) & sFlow (:6343) exports. Highlights top talkers, destination ports, and cross-VLAN conversations."))}</p>
      <div style="display:flex;gap:14px;flex-wrap:wrap;font-size:12px;margin-bottom:8px;align-items:center">
        <span style="display:inline-flex;align-items:center;gap:4px"><span style="color:var(--accent,#38bdf8);display:inline-flex">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("box", 14, true) : ""}</span>${esc(t("v52NfFlows", "Flows"))}: <b>${d.flowsIngested || 0}</b></span>
        <span style="display:inline-flex;align-items:center;gap:4px"><span style="color:var(--accent,#38bdf8);display:inline-flex">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("barChart", 14, true) : ""}</span>${esc(t("v52NfTotal", "Volume"))}: <b>${d.totalMb || 0} MB</b></span>
        <span style="display:inline-flex;align-items:center;gap:4px"><span style="color:var(--accent,#38bdf8);display:inline-flex">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("shuffle", 14, true) : ""}</span>${esc(t("v52NfCross", "Cross-VLAN"))}: <b>${d.crossVlanCount || 0}</b></span>
        ${d.error ? `<span style="color:#f87171;display:inline-flex;align-items:center;gap:4px">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("alert", 14, true) : "⚠"}${esc(d.error)}</span>` : ""}
      </div>
      ${rows ? `<div style="overflow-x:auto"><table class="v24-table"><thead><tr><th>${esc(t("v52ColSrc", "Source"))}</th><th>${esc(t("v52ColDst", "Destination"))}</th><th>${esc(t("v52ColPort", "Port"))}</th><th>${esc(t("v52NfTotal", "Volume"))}</th><th>${esc(t("v52ColPkts", "Packets"))}</th><th>${esc(t("v52ColScope", "Scope"))}</th></tr></thead><tbody>${rows}</tbody></table></div>`
        : `<div class="hint">${esc(t("v52NfEmpty", "No flows recorded yet. Start the UDP collector and point your router's NetFlow/sFlow export to this host, or click Ingest Sample Flows."))}</div>`}
    `;
    card.querySelector("#v52-nf-toggle")?.addEventListener("click", async () => {
      try {
        await fetchJson(d.running ? "/api/v52/netflow/stop" : "/api/v52/netflow/start", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ netflowPort: 2055, sflowPort: 6343 }) });
        await refreshNetflowCard(card);
      } catch (_) {}
    });
    card.querySelector("#v52-nf-sample")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v52/netflow/ingest", { method: "POST", headers: adminHeaders(), body: "{}" });
        await refreshNetflowCard(card);
      } catch (_) {}
    });
    card.querySelector("#v52-nf-refresh")?.addEventListener("click", () => refreshNetflowCard(card));
  }

  // ── 2. Rack Environmental & Leak Sensor Wall (Rack tab) ───────────────────
  async function mountRackEnvCard() {
    const rackView = document.getElementById("rack-view");
    if (!rackView) return;
    let card = document.getElementById("v52-rack-env-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v52-rack-env-card";
      card.className = "v24-card";
      card.style.maxWidth = "1280px";
      card.style.margin = "14px auto 0";
      rackView.appendChild(card);
    }
    await refreshRackEnvCard(card);
  }

  async function refreshRackEnvCard(card) {
    if (!card) return;
    let d = { sensors: [] };
    try { d = await fetchJson("/api/v52/rack-env"); } catch (_) {}
    const icons = { temp: "🌡️", humidity: "💧", leak: "🌊", door: "🚪" };
    const cardsHtml = (d.sensors || []).map((s) => {
      const col = s.status === "critical" ? "#ef4444" : (s.status === "warn" ? "#f59e0b" : "#22c55e");
      return `<div style="padding:10px;border:1px solid ${col};border-radius:10px;background:var(--panel2);display:flex;flex-direction:column;gap:4px">
        <div style="display:flex;justify-content:space-between;align-items:center">
          <span style="font-weight:700;font-size:12.5px">${icons[s.type] || "📡"} ${esc(s.name)}</span>
          <button type="button" class="btn xs" data-del-env="${esc(s.id)}">✕</button>
        </div>
        <div style="font-size:20px;font-weight:800;color:${col}">${esc(String(s.value))}${esc(s.unit || "")}</div>
        <div class="hint" style="font-size:11px">${esc(s.rack)} · ${esc(String(s.source || "manual").toUpperCase())}${s.entityId ? ` · ${esc(s.entityId)}` : ""}</div>
      </div>`;
    }).join("");
    card.innerHTML = `
      <div class="v24-head" style="margin-bottom:6px">
        <h3>🌡️ ${esc(t("v52EnvTitle", "Rack Environmental & Leak Sensor Wall"))} ${d.alertCount ? `<span class="badge" style="background:#ef4444;color:#fff">${d.alertCount} Alert(s)</span>` : ""}</h3>
        <button type="button" class="btn xs" id="v52-env-poll">🔄 ${esc(t("v52EnvPollBtn", "Poll HA / Shelly"))}</button>
      </div>
      <p class="hint" style="margin-bottom:8px">${esc(t("v52EnvHint", "Track rack temperature, humidity, water-leak, and cabinet door sensors from Home Assistant, Shelly H&T or SNMP."))}</p>
      <div class="v24-row" style="margin-bottom:10px;flex-wrap:wrap">
        <input id="v52-env-name" type="text" placeholder="${esc(t("v52EnvNamePh", "Sensor name (e.g. Top-of-Rack Temp)"))}" style="flex:1;min-width:150px" />
        <input id="v52-env-rack" type="text" value="Main Rack" placeholder="${esc(t("v52EnvRackPh", "Rack"))}" style="width:110px" />
        <select id="v52-env-type" class="btn xs"><option value="temp">🌡️ ${esc(t("v52EnvTempOpt", "Temp (°C)"))}</option><option value="humidity">💧 ${esc(t("v52EnvHumOpt", "Humidity (%)"))}</option><option value="leak">🌊 ${esc(t("v52EnvLeakOpt", "Water Leak"))}</option><option value="door">🚪 ${esc(t("v52EnvDoorOpt", "Cabinet Door"))}</option></select>
        <select id="v52-env-src" class="btn xs"><option value="ha">Home Assistant</option><option value="shelly">Shelly HTTP</option><option value="snmp">SNMP</option><option value="manual">${esc(t("v47GwManual", "Manual"))}</option></select>
        <input id="v52-env-eid" type="text" placeholder="sensor.rack_temp · http://shelly/status · snmp://public@10.0.0.5/1.3.6.1…?div=10" style="flex:1;min-width:150px" />
        <input id="v52-env-val" type="text" value="" placeholder="${esc(t("v52EnvValPh", "Value"))}" style="width:68px" />
        <button type="button" class="btn xs primary" id="v52-env-add">＋ ${esc(t("v24AddBtn", "Add"))}</button>
      </div>
      <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:10px">${cardsHtml || `<div class="hint">${esc(t("v52EnvEmpty", "No environmental sensors added yet."))}</div>`}</div>
    `;
    card.querySelector("#v52-env-add")?.addEventListener("click", async () => {
      const tp = card.querySelector("#v52-env-type")?.value || "temp";
      await fetchJson("/api/v52/rack-env", {
        method: "POST", headers: adminHeaders(),
        body: JSON.stringify({
          name: card.querySelector("#v52-env-name")?.value?.trim() || "Rack Sensor",
          rack: card.querySelector("#v52-env-rack")?.value?.trim() || "Main Rack",
          type: tp,
          source: card.querySelector("#v52-env-src")?.value || "manual",
          entityId: card.querySelector("#v52-env-eid")?.value?.trim() || "",
          // no made-up reading: a polled sensor starts empty, a leak / door sensor starts dry / closed
          value: card.querySelector("#v52-env-val")?.value?.trim() || (tp === "leak" || tp === "door" ? "off" : ""),
        }),
      });
      await refreshRackEnvCard(card);
    });
    card.querySelector("#v52-env-poll")?.addEventListener("click", async () => {
      await fetchJson("/api/v52/rack-env/poll", { method: "POST", headers: adminHeaders(), body: "{}" });
      await refreshRackEnvCard(card);
    });
    card.querySelectorAll("[data-del-env]").forEach((b) => {
      b.addEventListener("click", async () => {
        await fetchJson("/api/v52/rack-env/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.delEnv }) });
        await refreshRackEnvCard(card);
      });
    });
  }

  // ── 3. ISP Outage & SLA Dispute Evidence Pack (Audit) ─────────────────────
  async function mountIspSlaCard() {
    const grid = document.getElementById("audit-grid");
    if (!grid) return;
    let card = document.getElementById("v52-isp-sla-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v52-isp-sla-card";
      card.className = "stats-chart-card full-span";
      grid.appendChild(card);
    }
    await refreshIspSlaCard(card);
  }

  async function refreshIspSlaCard(card) {
    if (!card) return;
    let d = { config: {}, summary: {} };
    try { d = await fetchJson("/api/v52/isp-sla"); } catch (_) {}
    const c = d.config || {};
    const s = d.summary || {};
    card.innerHTML = `
      <div class="v24-head" style="margin-bottom:6px">
        <h3>📡 ${esc(t("v52IspTitle", "ISP Outage & SLA Dispute Evidence Pack"))} <span class="badge" style="background:${s.slaMet !== false ? "#16a34a" : "#dc2626"};color:#fff">${s.uptimePct ?? 100}% SLA</span></h3>
        <div style="display:flex;gap:6px;flex-wrap:wrap">
          <button type="button" class="btn xs primary" id="v52-isp-probe">⚡ ${esc(t("v52IspProbeBtn", "Capture WAN Probe"))}</button>
          <a href="/api/v52/isp-sla/report.html" target="_blank" class="btn xs" style="text-decoration:none">🖨️ ${esc(t("v52IspPdfBtn", "Evidence PDF"))}</a>
          <a href="/api/v52/isp-sla/report.csv" class="btn xs" style="text-decoration:none">⬇ CSV</a>
          <button type="button" class="btn xs" id="v52-isp-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
      </div>
      <p class="hint" style="margin-bottom:8px">${esc(t("v52IspHint", "Compile timestamped WAN ping-loss, latency, DOCSIS SNR / Fiber ONT optical dBm, and contracted-vs-actual speed proof ready to attach to ISP support tickets."))}</p>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v52-isp-name" type="text" value="${esc(c.ispName === "Primary Fiber / Cable ISP" ? "" : (c.ispName || ""))}" placeholder="${esc(t("v52IspNamePh", "ISP Name (e.g. Primary Fiber / Cable ISP)"))}" style="flex:1;min-width:140px" />
        <input id="v52-isp-cid" type="text" value="${esc(c.circuitId || "")}" placeholder="${esc(t("v52IspCidPh", "Circuit / Account ID"))}" style="width:155px" />
        <input id="v52-isp-gw" type="text" value="${esc(c.wanGateway || "1.1.1.1")}" placeholder="${esc(t("v52IspGwPh", "WAN Probe Target (1.1.1.1)"))}" style="width:130px" />
        <input id="v52-isp-down" type="number" value="${Number(c.contractDownMbps || 1000)}" title="${esc(t("v52IspDownTip", "Contracted Down Mbps"))}" style="width:82px" />
        <input id="v52-isp-up" type="number" value="${Number(c.contractUpMbps || 500)}" title="${esc(t("v52IspUpTip", "Contracted Up Mbps"))}" style="width:76px" />
        <input id="v52-isp-sla" type="number" step="0.01" value="${Number(c.slaTargetPct || 99.9)}" title="SLA %" style="width:74px" />
        <input id="v52-isp-dbm" type="text" value="${esc(c.opticalDbm || "")}" placeholder="ONT dBm (-18.2)" style="width:110px" />
        <input id="v52-isp-snr" type="text" value="${esc(c.docsisSnrDb || "")}" placeholder="SNR dB (39.5)" style="width:105px" />
      </div>
      <div class="hint" id="v52-isp-msg" style="font-size:11.5px">${esc(t("v52IspSumm", "Samples"))}: <b>${s.sampleCount || 0}</b> · ${esc(t("v52IspLat", "Avg Latency"))}: <b>${s.avgLatencyMs || 0} ms</b> · ${esc(t("v52IspOut", "Outages"))}: <b>${s.outageSamples || 0}</b></div>
    `;
    const collect = () => ({
      ispName: card.querySelector("#v52-isp-name")?.value?.trim(),
      circuitId: card.querySelector("#v52-isp-cid")?.value?.trim(),
      wanGateway: card.querySelector("#v52-isp-gw")?.value?.trim() || "1.1.1.1",
      contractDownMbps: Number(card.querySelector("#v52-isp-down")?.value || 1000),
      contractUpMbps: Number(card.querySelector("#v52-isp-up")?.value || 500),
      slaTargetPct: Number(card.querySelector("#v52-isp-sla")?.value || 99.9),
      opticalDbm: card.querySelector("#v52-isp-dbm")?.value?.trim(),
      docsisSnrDb: card.querySelector("#v52-isp-snr")?.value?.trim(),
    });
    card.querySelector("#v52-isp-save")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v52/isp-sla", { method: "POST", headers: adminHeaders(), body: JSON.stringify(collect()) });
        window.LanMapUI?.toast?.(t("saved", "Saved"), "ok");
        await refreshIspSlaCard(card);
      } catch (err) {
        const m = card.querySelector("#v52-isp-msg");
        if (m) m.textContent = `❌ ${err.message || err}`;
      }
    });
    card.querySelector("#v52-isp-probe")?.addEventListener("click", async () => {
      const btn = card.querySelector("#v52-isp-probe");
      const m = card.querySelector("#v52-isp-msg");
      if (btn) btn.disabled = true;
      let pct = 12;
      const setProg = (p, label) => {
        if (!m) return;
        m.innerHTML = `<div style="display:flex;align-items:center;gap:8px;width:100%">
          <span>${esc(label)} (${p}%)</span>
          <div style="flex:1;max-width:220px;height:6px;background:var(--panel2,#1e293b);border-radius:999px;overflow:hidden;border:1px solid var(--border,#334155)">
            <div style="width:${p}%;height:100%;background:var(--accent,#38bdf8);transition:width .25s ease"></div>
          </div>
        </div>`;
      };
      setProg(12, t("v52IspSaving", "Saving WAN probe target…"));
      const progTimer = setInterval(() => {
        pct = Math.min(92, pct + 9);
        setProg(pct, t("v52IspProbing", "Probing WAN gateway & measuring latency…"));
      }, 450);
      try {
        const ctrl = typeof AbortController !== "undefined" ? new AbortController() : null;
        const kill = ctrl ? setTimeout(() => ctrl.abort(), 15000) : null;
        try {
          await fetchJson("/api/v52/isp-sla", { method: "POST", headers: adminHeaders(), body: JSON.stringify(collect()), signal: ctrl?.signal });
          setProg(40, t("v52IspProbing", "Probing WAN gateway & measuring latency…"));
          await fetchJson("/api/v52/isp-sla/probe", { method: "POST", headers: adminHeaders(), body: "{}", signal: ctrl?.signal });
        } finally {
          if (kill) clearTimeout(kill);
        }
        clearInterval(progTimer);
        setProg(100, t("v52IspProbeDone", "WAN probe complete"));
        await refreshIspSlaCard(card);
      } catch (err) {
        clearInterval(progTimer);
        const msg = err?.name === "AbortError" ? t("v52IspProbeTimeout", "WAN probe timed out (15s)") : (err?.message || String(err));
        if (m) m.innerHTML = `<span style="color:var(--red,#ef4444)">❌ ${esc(msg)}</span>`;
      } finally {
        if (btn) btn.disabled = false;
      }
    });
  }

  // ── 4. TrueNAS & Google Drive Cloud Backup Card (Settings -> Backups) ─────
  async function mountCloudBackupCard() {
    const view = document.getElementById("settings-view");
    if (!view) return;
    let card = document.getElementById("v52-cloud-backup-card");
    if (!card) {
      const anchor = view.querySelector(".settings-grid") || view.querySelector("#settings-gdrive-card")?.parentNode || view;
      card = document.createElement("div");
      card.id = "v52-cloud-backup-card";
      card.className = "settings-card";
      card.dataset.v26Cat = "backups";
      card.dataset.settingsCat = "backups";
      anchor.appendChild(card);
    }
    await refreshCloudBackupCard(card);
    window._refreshSettingsHub?.();
  }

  async function refreshCloudBackupCard(card) {
    if (!card) return;
    let d = { config: {} };
    try { d = await fetchJson("/api/v52/cloud-backup/config"); } catch (_) {}
    const c = d.config || {};
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>☁️ ${esc(t("v52CbTitle", "TrueNAS & Google Drive Automated Backups"))}</h3>
        <div style="display:flex;gap:6px;flex-wrap:wrap">
          <a href="/api/v52/cloud-backup/download.zip" class="btn xs" style="text-decoration:none">⬇ ${esc(t("v52CbZipBtn", "Download ZIP"))}</a>
          <button type="button" class="btn xs" id="v52-cb-run-tn">🗄️ ${esc(t("v52CbRunTn", "Backup to TrueNAS"))}</button>
          <button type="button" class="btn xs" id="v52-cb-run-gd">📁 ${esc(t("v52CbRunGd", "Backup to Google Drive"))}</button>
          <button type="button" class="btn xs primary" id="v52-cb-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
      </div>
      <p class="hint" style="margin-bottom:10px">${esc(t("v52CbHint", "Automatically archive settings.json, topology.json, rack layouts, branding logos, and state snapshots into a ZIP bundle pushed to TrueNAS (WebDAV / SFTP / API) and/or Google Drive."))}</p>
      <div class="v24-row" style="margin-bottom:10px;gap:10px;align-items:center">
        <label style="cursor:pointer;font-size:12px"><input id="v52-cb-sched" type="checkbox" ${c.scheduleEnabled ? "checked" : ""} /> ${esc(t("v52CbSchedLbl", "Daily Schedule"))}</label>
        <input id="v52-cb-time" type="text" value="${esc(c.scheduleTime || "03:00")}" placeholder="03:00" style="width:76px" />
        <span class="hint" style="font-size:11.5px">${esc(t("v52CbRetLbl", "Retention"))}:</span>
        <input id="v52-cb-ret" type="number" min="1" max="90" value="${Number(c.retentionCount || 14)}" style="width:62px" />
      </div>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:12px">
        <div style="padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--surface,#0b1120)">
          <label style="display:flex;align-items:center;gap:6px;font-weight:700;font-size:12.5px;margin-bottom:6px;cursor:pointer">
            <input id="v52-tn-en" type="checkbox" ${c.truenasEnabled ? "checked" : ""} /> <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="var(--accent,currentColor)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="22" y1="12" x2="2" y2="12"/><path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/><line x1="6" y1="16" x2="6.01" y2="16"/><line x1="10" y1="16" x2="10.01" y2="16"/></svg> ${esc(t("v52CbTnTarget", "TrueNAS Target"))}
          </label>
          <div class="v24-row" style="margin-bottom:6px;gap:6px">
            <select id="v52-tn-mode" class="btn xs"><option value="webdav" ${c.truenasMode === "webdav" ? "selected" : ""}>WebDAV</option><option value="sftp" ${c.truenasMode === "sftp" ? "selected" : ""}>SFTP</option><option value="api" ${c.truenasMode === "api" ? "selected" : ""}>HTTP / S3</option></select>
            <input id="v52-tn-url" type="text" value="${esc(c.truenasUrl || "")}" placeholder="https://truenas.lan:8081/backups" style="flex:1" />
          </div>
          <div class="v24-row" style="margin-bottom:6px;gap:6px">
            <input id="v52-tn-host" type="text" value="${esc(c.truenasHost || "")}" placeholder="SFTP Host (truenas.lan)" style="flex:1" />
            <input id="v52-tn-path" type="text" value="${esc(c.truenasPath || "/lannoc-backups")}" placeholder="/mnt/pool/backups" style="flex:1" />
          </div>
          <div class="v24-row" style="margin-bottom:4px;gap:6px">
            <input id="v52-tn-user" type="text" value="${esc(c.truenasUser || "")}" placeholder="${esc(t("v52GwUserPh", "Username"))}" style="flex:1" />
            <input id="v52-tn-pass" type="password" value="${esc(c.truenasPass || "")}" placeholder="${esc(t("v52CbPassKeyPh", "Password / API Key"))}" style="flex:1" />
          </div>
          <div class="hint" style="font-size:10.5px">${c.lastTruenasStatus ? esc(c.lastTruenasStatus) : esc(t("v52CbNotRun", "Not run yet."))}</div>
        </div>
        <div style="padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--surface,#0b1120)">
          <label style="display:flex;align-items:center;gap:6px;font-weight:700;font-size:12.5px;margin-bottom:6px;cursor:pointer">
            <input id="v52-gd-en" type="checkbox" ${c.gdriveEnabled ? "checked" : ""} /> <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="var(--accent,currentColor)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/></svg> ${esc(t("v52CbGdTarget", "Google Drive Target"))}
          </label>
          <div class="v24-row" style="margin-bottom:6px;gap:6px">
            <input id="v52-gd-fid" type="text" value="${esc(c.gdriveFolderId || "")}" placeholder="${esc(t("v52CbGdFidPh", "Google Drive Folder ID (optional)"))}" style="flex:1" />
          </div>
          <div class="v24-row" style="margin-bottom:6px;gap:6px">
            <input id="v52-gd-at" type="password" value="${esc(c.gdriveAccessToken || "")}" placeholder="${esc(t("v52CbGdAtPh", "OAuth2 Access Token"))}" style="flex:1" />
          </div>
          <div class="v24-row" style="margin-bottom:4px;gap:6px">
            <input id="v52-gd-cid" type="text" value="${esc(c.gdriveClientId || "")}" placeholder="${esc(t("v52CbGdCidPh", "Client ID (for auto-refresh)"))}" style="flex:1" />
            <input id="v52-gd-csec" type="password" value="${esc(c.gdriveClientSecret || "")}" placeholder="${esc(t("v52CbGdCsecPh", "Client Secret"))}" style="flex:1" />
            <input id="v52-gd-rt" type="password" value="${esc(c.gdriveRefreshToken || "")}" placeholder="${esc(t("v52CbGdRtPh", "Refresh Token"))}" style="flex:1" />
          </div>
          <div class="hint" style="font-size:10.5px">${c.lastGdriveStatus ? esc(c.lastGdriveStatus) : esc(t("v52CbNotRun", "Not run yet."))}</div>
        </div>
      </div>
      <div id="v52-cb-msg" class="hint" style="margin-top:8px"></div>
    `;
    const collect = () => ({
      scheduleEnabled: !!card.querySelector("#v52-cb-sched")?.checked,
      scheduleTime: card.querySelector("#v52-cb-time")?.value?.trim() || "03:00",
      retentionCount: Number(card.querySelector("#v52-cb-ret")?.value || 14),
      truenasEnabled: !!card.querySelector("#v52-tn-en")?.checked,
      truenasMode: card.querySelector("#v52-tn-mode")?.value || "webdav",
      truenasUrl: card.querySelector("#v52-tn-url")?.value?.trim() || "",
      truenasHost: card.querySelector("#v52-tn-host")?.value?.trim() || "",
      truenasPath: card.querySelector("#v52-tn-path")?.value?.trim() || "/lannoc-backups",
      truenasUser: card.querySelector("#v52-tn-user")?.value?.trim() || "",
      truenasPass: card.querySelector("#v52-tn-pass")?.value || "",
      gdriveEnabled: !!card.querySelector("#v52-gd-en")?.checked,
      gdriveFolderId: card.querySelector("#v52-gd-fid")?.value?.trim() || "",
      gdriveAccessToken: card.querySelector("#v52-gd-at")?.value?.trim() || "",
      gdriveClientId: card.querySelector("#v52-gd-cid")?.value?.trim() || "",
      gdriveClientSecret: card.querySelector("#v52-gd-csec")?.value || "",
      gdriveRefreshToken: card.querySelector("#v52-gd-rt")?.value || "",
    });
    const m = card.querySelector("#v52-cb-msg");
    card.querySelector("#v52-cb-save")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v52/cloud-backup/config", { method: "POST", headers: adminHeaders(), body: JSON.stringify(collect()) });
        if (m) m.textContent = t("v24SavedOk", "✓ Saved.");
      } catch (e) { if (m) m.textContent = "❌ " + trMsg(e.message); }
    });
    card.querySelector("#v52-cb-run-tn")?.addEventListener("click", async () => {
      if (m) m.textContent = "⏳ Uploading to TrueNAS…";
      try {
        await fetchJson("/api/v52/cloud-backup/config", { method: "POST", headers: adminHeaders(), body: JSON.stringify(collect()) });
        const r = await fetchJson("/api/v52/cloud-backup/run-truenas", { method: "POST", headers: adminHeaders(), body: "{}" });
        if (m) m.textContent = `✅ ${r.message}`;
        await refreshCloudBackupCard(card);
      } catch (e) { if (m) m.textContent = "❌ " + trMsg(e.message); }
    });
    card.querySelector("#v52-cb-run-gd")?.addEventListener("click", async () => {
      if (m) m.textContent = "⏳ Uploading to Google Drive…";
      try {
        await fetchJson("/api/v52/cloud-backup/config", { method: "POST", headers: adminHeaders(), body: JSON.stringify(collect()) });
        const r = await fetchJson("/api/v52/cloud-backup/run-gdrive", { method: "POST", headers: adminHeaders(), body: "{}" });
        if (m) m.textContent = `✅ ${r.message}`;
        await refreshCloudBackupCard(card);
      } catch (e) { if (m) m.textContent = "❌ " + trMsg(e.message); }
    });
  }

  function init() {
    document.getElementById("tab-stats")?.addEventListener("click", () => setTimeout(mountNetflowCard, 120));
    document.getElementById("tab-rack")?.addEventListener("click", () => setTimeout(mountRackEnvCard, 120));
    document.getElementById("tab-audit")?.addEventListener("click", () => setTimeout(mountIspSlaCard, 140));
    document.getElementById("tab-settings")?.addEventListener("click", () => setTimeout(mountCloudBackupCard, 120));
    document.getElementById("lang-select")?.addEventListener("change", () => setTimeout(() => { mountNetflowCard(); mountRackEnvCard(); mountIspSlaCard(); mountCloudBackupCard(); }, 220));
    setTimeout(() => {
      mountNetflowCard();
      mountRackEnvCard();
      mountIspSlaCard();
      mountCloudBackupCard();
    }, 800);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();

  window.LanMapV52 = { mountNetflowCard, mountRackEnvCard, mountIspSlaCard, mountCloudBackupCard };
})();;

/* === lannoc-v53.js === */
/* LAN NOC v5.3 — Phase 12 UI:
 * 1. LAN NOC Plugin SDK (/data/plugins/) Manager (Settings -> Automation) + Dynamic Plugin Stats Cards (Stats)
 * 2. Live Incident War Room (Audit) + Floating Active War Room Map Overlay (Map)
 */
(() => {
  "use strict";

  const t = (k, fb) => (window.LanMapI18n?.t?.(`ui.${k}`, fb) || fb);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const ico = (name, size = 13) => (window.LanMapIcons?.svg ? window.LanMapIcons.svg(name, size) : "");

  function adminHeaders() {
    if (window.LanMapCore?.adminHeaders) return window.LanMapCore.adminHeaders();
    const h = { "Content-Type": "application/json" };
    try {
      const tok = (sessionStorage.getItem("lanmap_auth_token_v1") || localStorage.getItem("lanmap_admin_token_v1")) || sessionStorage.getItem("lanmap_admin_token");
      if (tok) h["X-LanMap-Token"] = tok;
    } catch (_) {}
    return h;
  }

  async function fetchJson(url, opts) {
    const r = await fetch(url, opts);
    const txt = await r.text();
    let j = null;
    try { j = txt ? JSON.parse(txt) : {}; } catch (_) {}
    if (!r.ok) throw new Error((j && (j.error || j.message)) || `HTTP ${r.status}`);
    return j || {};
  }

  // ── 1. LAN NOC Plugin SDK Manager (Settings -> Automation) ────────────────
  async function mountPluginSdkCard() {
    const view = document.getElementById("settings-view");
    if (!view) return;
    let card = document.getElementById("v53-plugins-card");
    if (!card) {
      const anchor = view.querySelector(".settings-grid") || view;
      card = document.createElement("div");
      card.id = "v53-plugins-card";
      card.className = "settings-card";
      card.dataset.v26Cat = "automation";
      card.dataset.settingsCat = "automation";
      anchor.appendChild(card);
    }
    await refreshPluginSdkCard(card);
    window._refreshSettingsHub?.();
  }

  function trCap(c) {
    if (c === "poller") return t("v53CapPoller", "Poller");
    if (c === "stats_card") return t("v53CapStatsCard", "Stats Card");
    if (c === "flow_block") return t("v53CapFlowBlock", "Flow Block");
    return c;
  }

  function trPlugName(p) {
    return p && p.id === "sample_ping_health" ? t("v53SamplePlugName", p.name) : (p?.name || "");
  }

  function trPlugDesc(p) {
    return p && p.id === "sample_ping_health" ? t("v53SamplePlugDesc", p.description) : (p?.description || "");
  }

  const HIDE_SAMPLE_STATS_KEY = "lanmap_hide_sample_sdk_stats_v1";
  function isHideSampleStats() {
    try { return localStorage.getItem(HIDE_SAMPLE_STATS_KEY) === "1"; } catch (_) { return false; }
  }
  function setHideSampleStats(v) {
    try { localStorage.setItem(HIDE_SAMPLE_STATS_KEY, v ? "1" : "0"); } catch (_) {}
  }

  async function refreshPluginSdkCard(card) {
    if (!card) return;
    let d = { plugins: [], flowBlocks: [], statsCards: [], pluginsDir: "/data/plugins" };
    try { d = await fetchJson("/api/v53/plugins"); } catch (_) {}
    const rows = (d.plugins || []).map((p) => {
      const caps = (p.capabilities || []).map((c) => `<span class="badge" style="font-size:10px">${esc(trCap(c))}</span>`).join(" ");
      const desc = trPlugDesc(p);
      return `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:7px 9px;border:1px solid var(--border);border-radius:8px;flex-wrap:wrap">
        <div>
          <b>${esc(trPlugName(p))}</b> <small class="hint">v${esc(p.version)} · ${esc(p.file)}</small> ${caps}
          ${desc ? `<div class="hint" style="font-size:11px">${esc(desc)}</div>` : ""}
          ${p.error ? `<div style="color:#f87171;font-size:11px">⚠ ${esc(p.error)}</div>` : ""}
        </div>
        <div style="display:flex;gap:5px;align-items:center">
          ${p.loaded && (p.capabilities || []).includes("poller") ? `<button type="button" class="btn xs" data-plug-run="${esc(p.id)}">▶ ${esc(t("v53PlugRunBtn", "Run"))}</button>` : ""}
          <button type="button" class="btn xs ${p.enabled ? "" : "primary"}" data-plug-tog="${esc(p.id)}" data-plug-en="${p.enabled ? "0" : "1"}">${p.enabled ? esc(t("v53PlugDisable", "Disable")) : esc(t("v53PlugEnable", "Enable"))}</button>
        </div>
      </div>`;
    }).join("");
    const fbTxt = (d.flowBlocks || []).map((b) => `<code>${esc(b.pluginId)}:${esc(b.id)}</code>`).join(", ");
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🧩 ${esc(t("v53PlugTitle", "LAN NOC Plugin SDK (/data/plugins/)"))} <span class="badge">${(d.plugins || []).length}</span></h3>
        <div style="display:flex;gap:6px;flex-wrap:wrap">
          <button type="button" class="btn xs" id="v53-plug-guide">📖 ${esc(t("v53PlugGuideBtn", "SDK Guide & Example"))}</button>
          <button type="button" class="btn xs primary" id="v53-plug-scaffold">✨ ${esc(t("v53PlugScaffoldBtn", "Create Sample Plugin"))}</button>
          <button type="button" class="btn xs" id="v53-plug-reload">🔄 ${esc(t("v53PlugReloadBtn", "Hot-Reload"))}</button>
        </div>
      </div>
      <p class="hint" style="margin-bottom:8px">${esc(t("v53PlugHint", "Drop Python plugins into /data/plugins/*.py to add custom vendor pollers, Stats cards, and Visual Flow Builder blocks (use the 🧩 Plugin SDK Block node in Flows) without modifying core files."))}</p>
      <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;margin-bottom:8px">
        <div class="hint" style="font-size:11px;display:inline-flex;align-items:center;gap:5px;flex-wrap:wrap"><span style="color:var(--accent,#38bdf8);display:inline-flex">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("box", 13, true) : ""}</span><code>${esc(d.pluginsDir || "/data/plugins")}</code>${fbTxt ? ` · <span style="color:var(--accent,#38bdf8);display:inline-flex">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("zap", 13, true) : ""}</span>Flow Blocks: ${fbTxt}` : ""}</div>
        <label class="check-row" style="font-size:12px"><input type="checkbox" id="v53-hide-sample-stats" ${isHideSampleStats() ? "checked" : ""}/> ${esc(t("v53HideSampleStats", "Hide sample SDK card from Stats"))}</label>
      </div>
      <div style="display:flex;flex-direction:column;gap:6px">${rows || `<div class="hint">${esc(t("v53PlugEmpty", "No drop-in plugins found yet. Click Create Sample Plugin to scaffold a working starter plugin."))}</div>`}</div>
      <div id="v53-plug-msg" class="hint" style="margin-top:6px;font-size:11.5px"></div>
    `;
    const msg = card.querySelector("#v53-plug-msg");
    card.querySelector("#v53-hide-sample-stats")?.addEventListener("change", (ev) => {
      setHideSampleStats(Boolean(ev.target.checked));
      mountPluginStatsCards();
    });
    card.querySelector("#v53-plug-guide")?.addEventListener("click", () => openPluginSdkModal());
    card.querySelector("#v53-plug-reload")?.addEventListener("click", async () => {
      await fetchJson("/api/v53/plugins/reload", { method: "POST", headers: adminHeaders(), body: "{}" });
      await refreshPluginSdkCard(card);
      mountPluginStatsCards();
    });
    card.querySelector("#v53-plug-scaffold")?.addEventListener("click", async () => {
      const r = await fetchJson("/api/v53/plugins/scaffold", { method: "POST", headers: adminHeaders(), body: "{}" });
      await refreshPluginSdkCard(card);
      mountPluginStatsCards();
      const m2 = card.querySelector("#v53-plug-msg");
      if (m2) m2.textContent = `✅ Created ${r.created || "sample_ping_health.py"} & hot-loaded.`;
    });
    card.querySelectorAll("[data-plug-tog]").forEach((b) => {
      b.addEventListener("click", async () => {
        await fetchJson("/api/v53/plugins/toggle", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.plugTog, enabled: b.dataset.plugEn === "1" }) });
        await refreshPluginSdkCard(card);
        mountPluginStatsCards();
      });
    });
    card.querySelectorAll("[data-plug-run]").forEach((b) => {
      b.addEventListener("click", async () => {
        try {
          const r = await fetchJson("/api/v53/plugins/run", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.plugRun, action: "poll" }) });
          if (msg) msg.textContent = `✅ ${b.dataset.plugRun}: ${JSON.stringify(r.result)}`;
        } catch (e) { if (msg) msg.textContent = `❌ ${e.message}`; }
      });
    });
  }

  // ── 2. Dynamic Plugin Stats Cards (Stats) ─────────────────────────────────
  async function mountPluginStatsCards() {
    const grid = document.getElementById("stats-grid");
    if (!grid) return;
    let d = { statsCards: [] };
    try { d = await fetchJson("/api/v53/plugins"); } catch (_) { return; }
    let host = document.getElementById("v53-plugin-stats-card");
    const cards = (d.statsCards || []).filter((c) => !(isHideSampleStats() && c.pluginId === "sample_ping_health"));
    if (!cards.length) {
      if (host) host.remove();
      return;
    }
    if (!host) {
      host = document.createElement("div");
      host.id = "v53-plugin-stats-card";
      host.className = "stats-chart-card full-span";
      grid.appendChild(host);
    }
    host.innerHTML = `
      <div class="v24-head" style="margin-bottom:8px"><h3>🧩 ${esc(t("v53PlugStatsTitle", "Plugin SDK Telemetry Cards"))}</h3></div>
      <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:10px">
        ${cards.map((c) => `
          <div style="padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--surface,rgba(15,23,42,.55))">
            <div style="font-size:12px;font-weight:700;color:var(--accent)">${esc(c.pluginId === "sample_ping_health" ? t("v53SamplePlugCardTitle", c.title) : c.title)}</div>
            <div style="font-size:20px;font-weight:800;margin:4px 0">${esc(c.value)}</div>
            <div class="hint" style="font-size:11px;margin-bottom:6px">${esc(c.subtitle)}</div>
            ${(c.rows || []).map((r) => `<div style="display:flex;justify-content:space-between;font-size:11px;border-top:1px solid rgba(148,163,184,.14);padding-top:3px"><span>${esc(r.label)}</span><b>${esc(r.value)}</b></div>`).join("")}
          </div>`).join("")}
      </div>
    `;
  }

  // ── 3. Live Incident War Room (Audit + Map Overlay) ───────────────────────
  async function mountWarRoomCard() {
    const grid = document.getElementById("audit-grid");
    if (!grid) return;
    let card = document.getElementById("v53-warroom-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v53-warroom-card";
      card.className = "stats-chart-card full-span";
      grid.prepend(card);
    }
    await refreshWarRoomCard(card);
  }

  function renderMapWarRoomOverlay(d) {
    const mapView = document.getElementById("map-view");
    if (!mapView) return;
    let bar = document.getElementById("v53-map-warroom-overlay");
    const hasStuff = d.active || (d.locks || []).length > 0 || (d.notes || []).length > 0;
    if (!hasStuff) {
      if (bar) bar.remove();
      return;
    }
    if (!bar) {
      bar = document.createElement("div");
      bar.id = "v53-map-warroom-overlay";
      bar.style.cssText = "position:absolute;top:12px;right:14px;z-index:30;max-width:340px;background:var(--panel2);border:1.5px solid #ef4444;border-radius:12px;padding:10px 12px;box-shadow:0 12px 32px rgba(0,0,0,.45);font-size:12px;color:#f8fafc";
      mapView.appendChild(bar);
    }
    const inc = d.incident;
    const lockHtml = (d.locks || []).map((l) => `<div style="font-size:11px;color:#fbbf24">🔒 <b>${esc(l.nodeLabel)}</b> locked by ${esc(l.owner)} (${l.remainingSec}s)</div>`).join("");
    const noteHtml = (d.notes || []).slice(0, 4).map((n) => `<div style="font-size:11px;margin-top:3px;cursor:pointer" data-wr-jump="${esc(n.nodeId)}">📌 <b>${esc(n.nodeLabel)}</b>: ${esc(n.text)} <span class="hint">(${esc(n.author)})</span></div>`).join("");
    bar.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:4px">
        <b style="color:#f87171">🚨 ${inc ? esc(inc.title) : esc(t("v53WrTitle", "Live Incident War Room"))}</b>
        ${inc ? `<span class="badge" style="background:#dc2626;color:#fff;font-size:10px">${esc(inc.owner)}</span>` : ""}
      </div>
      ${lockHtml}
      ${noteHtml}
    `;
    bar.querySelectorAll("[data-wr-jump]").forEach((el) => {
      el.addEventListener("click", () => {
        const nid = el.dataset.wrJump;
        if (nid && window.LanMapApp?.setSelected) {
          window.LanMapApp.setSelected({ kind: "node", id: nid });
          window.LanMapApp.render?.();
          window.LanMapApp.renderInspector?.();
        }
      });
    });
  }

  async function refreshWarRoomCard(card) {
    if (!card) return;
    let d = { active: false, incident: null, notes: [], locks: [], engineers: [] };
    try { d = await fetchJson("/api/v53/warroom"); } catch (_) {}
    renderMapWarRoomOverlay(d);

    const nodes = window.LanMapApp?.getData?.()?.nodes || [];
    const nodeOpts = nodes.map((n) => `<option value="${esc(n.id)}" data-lbl="${esc(n.label || n.id)}">${esc(n.label || n.id)}</option>`).join("");
    const inc = d.incident;
    const locksHtml = (d.locks || []).map((l) => `
      <div style="display:flex;justify-content:space-between;align-items:center;padding:5px 8px;border:1px solid #f59e0b;border-radius:7px;font-size:11.5px">
        <span>🔒 <b>${esc(l.nodeLabel)}</b> — ${esc(l.owner)} (${esc(l.action)}, ${l.remainingSec}s)</span>
        <button type="button" class="btn xs" data-wr-unlock="${esc(l.nodeId)}">🔓 ${esc(t("v53WrUnlock", "Unlock"))}</button>
      </div>`).join("");
    const notesHtml = (d.notes || []).slice(0, 8).map((n) => `
      <div style="display:flex;justify-content:space-between;align-items:center;padding:5px 8px;border:1px solid var(--border);border-radius:7px;font-size:11.5px;gap:8px">
        <span>📌 <b>${esc(n.nodeLabel)}</b>: ${esc(n.text)} <small class="hint">· ${esc(n.author)} ${(n.ts || "").slice(11, 16)}</small></span>
        <button type="button" class="btn xs" data-wr-delnote="${esc(n.id)}">✕</button>
      </div>`).join("");

    card.innerHTML = `
      <div class="v24-head" style="margin-bottom:6px">
        <h3 style="display:inline-flex;align-items:center;gap:6px">${ico("alert", 15)} ${esc(t("v53WrTitle", "Live Incident War Room (Multi-User)"))} ${d.active ? `<span class="badge" style="background:#dc2626;color:#fff">${esc(t("v53WrActive", "ACTIVE"))} · ${esc(inc?.owner || "Admin")}</span>` : `<span class="badge">${esc(t("v53WrStandby", "STANDBY"))}</span>`}</h3>
        <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
          <label style="display:inline-flex;align-items:center;gap:5px;font-size:11.5px;color:var(--muted)" title="${esc(t("v53WrEngineerTip", "Your name shown on incident ownership, device locks, and pinned War Room notes"))}">
            <span style="display:inline-flex;align-items:center;gap:4px">${ico("user", 13)} ${esc(t("v53WrEngineerLbl", "Engineer"))}:</span>
            <input id="v53-wr-actor" type="text" value="${esc(localStorage.getItem("lannoc_wr_actor") || "Admin")}" placeholder="${esc(t("v53WrEngineerPh", "Your name"))}" style="width:120px" />
          </label>
          ${d.active
            ? `<button type="button" class="btn xs" id="v53-wr-claim" style="display:inline-flex;align-items:center;gap:4px">${ico("user", 12)} ${esc(t("v53WrClaimBtn", "Claim Ownership"))}</button>
               <button type="button" class="btn xs primary" id="v53-wr-resolve" style="display:inline-flex;align-items:center;gap:4px">${ico("check", 12)} ${esc(t("v53WrResolveBtn", "Resolve Incident"))}</button>`
            : `<input id="v53-wr-title" type="text" placeholder="${esc(t("v53WrTitlePh", "Outage title (e.g. Core Switch Down)"))}" style="width:210px" />
               <button type="button" class="btn xs danger" id="v53-wr-open" style="display:inline-flex;align-items:center;gap:4px">${ico("alert", 12)} ${esc(t("v53WrOpenBtn", "Open War Room"))}</button>`}
          <a class="btn xs" href="/api/v63/warroom/postmortem?format=md" download="lannoc-incident-postmortem.md" style="text-decoration:none;display:inline-flex;align-items:center;gap:4px" title="Export Incident Post-Mortem Markdown">${ico("fileText", 12)} MD</a>
          <a class="btn xs" href="/api/v63/warroom/postmortem?format=html" target="_blank" style="text-decoration:none;display:inline-flex;align-items:center;gap:4px" title="Open Printable Incident Post-Mortem PDF">${ico("printer", 12)} Print-PDF</a>
        </div>
      </div>
      <p class="hint" style="margin-bottom:8px">${esc(t("v53WrHint", "Coordinate active outages across multiple engineers: assign incident ownership, lock switches/routers to prevent simultaneous reboots, and pin live War Room notes directly onto affected Map nodes."))}</p>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:10px">
        <div style="padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--panel2)">
          <div style="font-size:12px;font-weight:700;margin-bottom:6px;display:inline-flex;align-items:center;gap:6px">${ico("lock", 13)} ${esc(t("v53WrLocksHdr", "Device Action Collision Locks (Anti-Double-Reboot)"))}</div>
          <div class="v24-row" style="margin-bottom:6px;gap:6px">
            <select id="v53-wr-lock-node" class="btn xs" style="flex:1">${nodeOpts || `<option value="core-sw1">Core Switch</option>`}</select>
            <input id="v53-wr-lock-act" type="text" value="${esc(t("v53WrDefaultAct", "Reboot / Maintenance"))}" style="width:135px" />
            <button type="button" class="btn xs danger" id="v53-wr-lock-btn" style="display:inline-flex;align-items:center;gap:4px">${ico("lock", 12)} ${esc(t("v53WrLockBtn", "Lock (5m)"))}</button>
          </div>
          <div style="display:flex;flex-direction:column;gap:4px">${locksHtml || `<div class="hint" style="font-size:11px">${esc(t("v53WrNoLocks", "No devices currently locked."))}</div>`}</div>
        </div>
        <div style="padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--panel2)">
          <div style="font-size:12px;font-weight:700;margin-bottom:6px;display:inline-flex;align-items:center;gap:6px">${ico("pin", 13)} ${esc(t("v53WrNotesHdr", "Pinned Map-Node War Room Notes"))}</div>
          <div class="v24-row" style="margin-bottom:6px;gap:6px">
            <select id="v53-wr-note-node" class="btn xs" style="width:140px">${nodeOpts || `<option value="general">General</option>`}</select>
            <input id="v53-wr-note-txt" type="text" placeholder="${esc(t("v53WrNotePh", "Pin live status note onto node…"))}" style="flex:1" />
            <button type="button" class="btn xs primary" id="v53-wr-note-btn" style="display:inline-flex;align-items:center;gap:4px">${ico("pin", 12)} ${esc(t("v53WrPinBtn", "Pin"))}</button>
          </div>
          <div style="display:flex;flex-direction:column;gap:4px">${notesHtml || `<div class="hint" style="font-size:11px">${esc(t("v53WrNoNotes", "No War Room notes pinned yet."))}</div>`}</div>
        </div>
      </div>
      <div id="v53-wr-msg" class="hint" style="margin-top:6px;font-size:11.5px"></div>
    `;

    const getActor = () => {
      const a = card.querySelector("#v53-wr-actor")?.value?.trim() || "Admin";
      try { localStorage.setItem("lannoc_wr_actor", a); } catch (_) {}
      return a;
    };
    const msg = card.querySelector("#v53-wr-msg");
    card.querySelector("#v53-wr-open")?.addEventListener("click", async () => {
      await fetchJson("/api/v53/warroom/incident", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ action: "open", owner: getActor(), title: card.querySelector("#v53-wr-title")?.value?.trim() || "Active Network Outage" }) });
      await refreshWarRoomCard(card);
    });
    card.querySelector("#v53-wr-claim")?.addEventListener("click", async () => {
      await fetchJson("/api/v53/warroom/incident", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ action: "claim", owner: getActor() }) });
      await refreshWarRoomCard(card);
    });
    card.querySelector("#v53-wr-resolve")?.addEventListener("click", async () => {
      await fetchJson("/api/v53/warroom/incident", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ action: "resolve", owner: getActor() }) });
      await refreshWarRoomCard(card);
    });
    card.querySelector("#v53-wr-lock-btn")?.addEventListener("click", async () => {
      const sel = card.querySelector("#v53-wr-lock-node");
      const opt = sel?.selectedOptions?.[0];
      try {
        await fetchJson("/api/v53/warroom/lock", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ nodeId: sel?.value, nodeLabel: opt?.dataset?.lbl || sel?.value, owner: getActor(), action: card.querySelector("#v53-wr-lock-act")?.value?.trim() || "Maintenance", ttlSec: 300 }) });
        await refreshWarRoomCard(card);
      } catch (e) { if (msg) msg.textContent = `⚠️ ${e.message}`; }
    });
    card.querySelectorAll("[data-wr-unlock]").forEach((b) => {
      b.addEventListener("click", async () => {
        await fetchJson("/api/v53/warroom/unlock", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ nodeId: b.dataset.wrUnlock, owner: getActor(), force: true }) });
        await refreshWarRoomCard(card);
      });
    });
    card.querySelector("#v53-wr-note-btn")?.addEventListener("click", async () => {
      const sel = card.querySelector("#v53-wr-note-node");
      const opt = sel?.selectedOptions?.[0];
      const txt = card.querySelector("#v53-wr-note-txt")?.value?.trim();
      if (!txt) return;
      await fetchJson("/api/v53/warroom/note", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ nodeId: sel?.value, nodeLabel: opt?.dataset?.lbl || sel?.value, author: getActor(), text: txt }) });
      await refreshWarRoomCard(card);
    });
    card.querySelectorAll("[data-wr-delnote]").forEach((b) => {
      b.addEventListener("click", async () => {
        await fetchJson("/api/v53/warroom/note/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.wrDelnote }) });
        await refreshWarRoomCard(card);
      });
    });
  }

  // ── 4. Zero-Trust Remote Edge Ring (Settings Card + Conditional Map Viewer) ──
  let _reExpanded = false;

  async function mountRemoteEdgeSettingsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v53-remote-edge-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v53-remote-edge-card";
      card.dataset.v26Cat = "network";
      grid.appendChild(card);
    }
    let d = { enabled: false, active: false, peers: [], onlineCount: 0, totalCount: 0 };
    try { d = await fetchJson("/api/v53/remote-edge"); } catch (_) {}
    const isAct = Boolean(d.active);
    const provCol = { wireguard: "#38bdf8", tailscale: "#a78bfa", warp: "#fb923c", zerotier: "#facc15" };
    const peerRows = (d.peers || []).map((p) => {
      const col = provCol[p.provider] || "#38bdf8";
      return `<div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:4px 6px;border:1px solid var(--border);border-radius:6px;font-size:11.5px;margin-bottom:4px">
        <span><b style="color:${p.online === false ? "#ef4444" : "#22c55e"}">●</b> <b>${esc(p.name)}</b> <span class="badge" style="font-size:9.5px;border-color:${col};color:${col}">${esc(p.provider)}</span></span>
        <span class="hint">${esc(p.tunnelIp)} · ${p.latencyMs}ms ${!p.auto ? `<button type="button" class="btn xs danger" data-sre-del="${esc(p.id)}" style="padding:1px 5px">✕</button>` : ""}</span>
      </div>`;
    }).join("");

    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>🛡️ ${esc(t("v53ReTitle", "Zero-Trust Remote Edge Ring"))}</h2>
          <span class="badge ${isAct ? "ok" : ""}">${esc(isAct ? t("v37TotpOn", "Enabled") : t("notConfiguredLabel", "Not Configured"))}</span>
        </div>
      </div>
      <p class="hint">${esc(t("v53ReSettingsHint", "Display a WireGuard, Tailscale, Cloudflare WARP, or ZeroTier Remote Edge Ring on the Map. Auto-activates when VPN Mesh or Cloudflare is enabled, or manage manual edge peers below."))}</p>
      <label class="chk" style="margin:6px 0 10px"><input type="checkbox" id="v53-sre-en" ${d.enabled ? "checked" : ""} /><span>${esc(t("v53ReEnable", "Show Remote Edge Ring on Map"))}</span></label>
      <div class="v24-row" style="gap:6px;flex-wrap:wrap;margin-bottom:8px">
        <input id="v53-sre-name" type="text" placeholder="${esc(t("v53ReNamePh", "Peer name"))}" style="flex:1;min-width:110px" />
        <select id="v53-sre-prov" style="width:115px"><option value="wireguard">WireGuard</option><option value="tailscale">Tailscale</option><option value="warp">WARP</option><option value="zerotier">ZeroTier</option></select>
        <input id="v53-sre-ip" type="text" placeholder="${esc(t("v53ReIpPh", "10.8.0.2"))}" style="width:105px" />
        <button type="button" class="btn xs primary" id="v53-sre-add">＋</button>
      </div>
      <div style="max-height:150px;overflow:auto">${peerRows || `<div class="hint" style="font-size:11px">${esc(t("v53ReEmpty", "No WireGuard, Tailscale, WARP, or ZeroTier peers yet."))}</div>`}</div>
    `;
    card.querySelector("#v53-sre-en")?.addEventListener("change", async (e) => {
      await fetchJson("/api/v53/remote-edge", {
        method: "POST", headers: adminHeaders(),
        body: JSON.stringify({ enabled: Boolean(e.target.checked) }),
      });
      await mountRemoteEdgeSettingsCard();
      await mountRemoteEdgeRing();
    });
    card.querySelector("#v53-sre-add")?.addEventListener("click", async () => {
      await fetchJson("/api/v53/remote-edge", {
        method: "POST", headers: adminHeaders(),
        body: JSON.stringify({
          name: card.querySelector("#v53-sre-name")?.value?.trim() || "Remote Laptop",
          provider: card.querySelector("#v53-sre-prov")?.value || "wireguard",
          tunnelIp: card.querySelector("#v53-sre-ip")?.value?.trim() || "10.8.0.2",
        }),
      });
      await mountRemoteEdgeSettingsCard();
      await mountRemoteEdgeRing();
    });
    card.querySelectorAll("[data-sre-del]").forEach((b) => {
      b.addEventListener("click", async () => {
        await fetchJson("/api/v53/remote-edge/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.sreDel }) });
        await mountRemoteEdgeSettingsCard();
        await mountRemoteEdgeRing();
      });
    });
  }

  async function mountRemoteEdgeRing() {
    const dock = document.getElementById("bottom-left-dock");
    const mapView = document.getElementById("map-view");
    if (!dock && !mapView) return;
    let d = { enabled: false, active: false, peers: [], onlineCount: 0, totalCount: 0 };
    try { d = await fetchJson("/api/v53/remote-edge"); } catch (_) {}
    let host = document.getElementById("v53-remote-edge-widget");
    if (!d.active) {
      if (host) host.remove();
      _reExpanded = false;
      return;
    }
    if (!host) {
      host = document.createElement("div");
      host.id = "v53-remote-edge-widget";
      if (dock) {
        host.style.cssText = "pointer-events:auto;align-self:flex-start;font-size:12px;color:var(--text)";
        dock.insertBefore(host, dock.firstChild);
      } else {
        host.style.cssText = "position:absolute;left:14px;bottom:112px;z-index:28;font-size:12px;color:var(--text)";
        mapView.appendChild(host);
      }
    }
    if (!_reExpanded) {
      host.innerHTML = `<button type="button" id="v53-re-toggle" class="btn xs" style="background:var(--overlay-bg,var(--panel));border:1px solid var(--accent,#38bdf8);color:var(--text);box-shadow:0 4px 14px rgba(0,0,0,.22)">🛡️ ${esc(t("v53RePill", "Remote Edge"))} <span class="badge" style="margin-left:4px;background:${d.onlineCount ? "#16a34a" : "#64748b"};color:#fff">${d.onlineCount}/${d.totalCount}</span></button>`;
      host.querySelector("#v53-re-toggle")?.addEventListener("click", () => { _reExpanded = true; mountRemoteEdgeRing(); });
      return;
    }
    const provCol = { wireguard: "#38bdf8", tailscale: "#a78bfa", warp: "#fb923c", zerotier: "#facc15" };
    const peers = d.peers || [];
    const cx = 110, cy = 82, rad = 58;
    const svgNodes = peers.slice(0, 12).map((p, idx) => {
      const ang = (idx / Math.max(1, Math.min(12, peers.length))) * Math.PI * 2 - Math.PI / 2;
      const x = cx + Math.cos(ang) * rad;
      const y = cy + Math.sin(ang) * rad;
      const col = p.online === false ? "#ef4444" : (provCol[p.provider] || "#38bdf8");
      return `<line x1="${cx}" y1="${cy}" x2="${x.toFixed(1)}" y2="${y.toFixed(1)}" stroke="${col}" stroke-opacity="0.45" stroke-dasharray="3 3"/>
        <circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="6" fill="${col}"/>
        <title>${esc(p.name)} (${esc(p.provider)} · ${esc(p.tunnelIp)} · ${p.latencyMs}ms)</title>`;
    }).join("");
    const rows = peers.map((p) => {
      const col = provCol[p.provider] || "#38bdf8";
      return `<div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:3px 0;border-bottom:1px solid rgba(148,163,184,.15);font-size:11px">
        <span><b style="color:${p.online === false ? "#ef4444" : "#22c55e"}">●</b> <b>${esc(p.name)}</b> <span class="badge" style="font-size:9px;border-color:${col};color:${col}">${esc(p.provider)}</span></span>
        <span class="hint">${esc(p.tunnelIp)} · ${p.handshakeSec}s · ${p.latencyMs}ms</span>
      </div>`;
    }).join("");

    host.innerHTML = `
      <div style="width:310px;max-width:90vw;background:var(--overlay-bg,var(--panel));color:var(--text);border:1.5px solid var(--accent,#38bdf8);border-radius:12px;padding:10px 12px;box-shadow:0 16px 40px rgba(0,0,0,.35)">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px">
          <h3 style="margin:0;font-size:13px;font-weight:700;display:inline-flex;align-items:center">🛡️ ${esc(t("v53ReTitle", "Zero-Trust Remote Edge Ring"))}</h3>
          <button type="button" class="btn xs" id="v53-re-close" title="${esc(t("close", "Close"))}">✕</button>
        </div>
        <div style="text-align:center;margin-bottom:6px">
          <svg width="220" height="164" viewBox="0 0 220 164">
            <circle cx="${cx}" cy="${cy}" r="${rad}" fill="none" stroke="var(--accent,#38bdf8)" stroke-opacity="0.32" stroke-dasharray="4 4"/>
            ${svgNodes}
            <circle cx="${cx}" cy="${cy}" r="18" fill="var(--panel-2,#0f172a)" stroke="var(--accent,#38bdf8)" stroke-width="2"/>
            <text x="${cx}" y="${cy + 4}" text-anchor="middle" fill="var(--text,#e0f2fe)" font-size="9" font-weight="700">LAN</text>
          </svg>
        </div>
        <div style="max-height:130px;overflow:auto;margin-bottom:6px">${rows || `<div class="hint" style="font-size:11px">${esc(t("v53ReEmpty", "No WireGuard, Tailscale, WARP, or ZeroTier peers yet."))}</div>`}</div>
        <div style="display:flex;justify-content:flex-end">
          <button type="button" class="btn xs" id="v53-re-cfg">⚙️ ${esc(t("v53ReConfigBtn", "Configure in Settings"))}</button>
        </div>
      </div>`;
    host.querySelector("#v53-re-close")?.addEventListener("click", () => { _reExpanded = false; mountRemoteEdgeRing(); });
    host.querySelector("#v53-re-cfg")?.addEventListener("click", () => {
      document.getElementById("tab-settings")?.click();
      setTimeout(() => {
        document.querySelector('#settings-jump-bar [data-cat="network"], .v26-cat-bubble[data-cat="network"]')?.click();
        setTimeout(() => document.getElementById("settings-v53-remote-edge-card")?.scrollIntoView({ behavior: "smooth", block: "center" }), 180);
      }, 150);
    });
  }

  function init() {
    document.getElementById("tab-settings")?.addEventListener("click", () => setTimeout(() => { mountPluginSdkCard(); mountRemoteEdgeSettingsCard(); }, 120));
    document.getElementById("tab-stats")?.addEventListener("click", () => setTimeout(mountPluginStatsCards, 140));
    document.getElementById("tab-audit")?.addEventListener("click", () => setTimeout(mountWarRoomCard, 140));
    document.getElementById("tab-map")?.addEventListener("click", () => {
      fetchJson("/api/v53/warroom").then(renderMapWarRoomOverlay).catch(() => {});
      mountRemoteEdgeRing();
    });
    document.getElementById("lang-select")?.addEventListener("change", () => setTimeout(() => { mountPluginSdkCard(); mountRemoteEdgeSettingsCard(); mountPluginStatsCards(); mountWarRoomCard(); mountRemoteEdgeRing(); }, 220));
    setTimeout(() => {
      mountPluginSdkCard();
      mountRemoteEdgeSettingsCard();
      mountPluginStatsCards();
      mountWarRoomCard();
      mountRemoteEdgeRing();
      fetchJson("/api/v53/warroom").then(renderMapWarRoomOverlay).catch(() => {});
    }, 900);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();

  const SAMPLE_SDK_CODE = `"""Custom LAN NOC Drop-In Plugin — Save to /data/plugins/my_plugin.py"""

PLUGIN_META = {
    "id": "my_custom_plugin",
    "name": "My Custom Poller & Flow Block",
    "version": "1.0.0",
    "author": "Your Name",
    "description": "Adds a custom poller, Stats telemetry card, and Flow Builder action block.",
}

def poll(ctx):
    """Called via API or Flow poller. ctx = {'data_dir', 'topology', 'ts'}."""
    nodes = (ctx.get("topology") or {}).get("nodes") or []
    online = sum(1 for n in nodes if n.get("online") is not False)
    return {"online": online, "total": len(nodes), "ts": ctx.get("ts")}

def get_stats_card(ctx):
    """Optional: renders a live card inside the Stats tab."""
    res = poll(ctx)
    return {
        "title": "My Custom Plugin",
        "value": f"{res['online']}/{res['total']} Online",
        "subtitle": "Live from /data/plugins/my_custom_plugin.py",
        "status": "ok" if res["online"] == res["total"] else "warn",
        "rows": [{"label": "Total Devices", "value": str(res["total"])}],
    }

def get_flow_blocks():
    """Optional: registers callable blocks for the Visual Flow Builder (act_plugin_block)."""
    return [{"id": "check_health", "label": "Check Custom Health", "category": "action"}]

def run_flow_block(block_id, params, ctx):
    """Executed when a Flow reaches a Plugin SDK Block. Return value becomes {{prev.output}}."""
    return {"block": block_id, "input": params.get("input", ""), **poll(ctx)}
`;

  async function openPluginSdkModal() {
    let modal = document.getElementById("v53-sdk-modal");
    if (!modal) {
      modal = document.createElement("div");
      modal.id = "v53-sdk-modal";
      modal.className = "modal-backdrop";
      modal.style.cssText = "position:fixed;inset:0;z-index:9990;background:rgba(2,6,23,.72);display:flex;align-items:center;justify-content:center;padding:16px";
      document.body.appendChild(modal);
    }
    let d = { plugins: [], flowBlocks: [], pluginsDir: "/data/plugins" };
    try { d = await fetchJson("/api/v53/plugins"); } catch (_) {}

    const plugRows = (d.plugins || []).map((p) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 8px;border:1px solid var(--border);border-radius:8px;font-size:12px;flex-wrap:wrap">
        <span><b>${esc(trPlugName(p))}</b> <small class="hint">v${esc(p.version)} · ${esc(p.file)}</small> ${(p.capabilities || []).map((c) => `<span class="badge" style="font-size:10px">${esc(trCap(c))}</span>`).join(" ")}</span>
        <div style="display:flex;gap:5px">
          ${p.loaded && (p.capabilities || []).includes("poller") ? `<button type="button" class="btn xs" data-msdk-run="${esc(p.id)}">▶ ${esc(t("v53PlugRunBtn", "Run"))}</button>` : ""}
          <button type="button" class="btn xs" data-msdk-tog="${esc(p.id)}" data-msdk-en="${p.enabled ? "0" : "1"}">${p.enabled ? esc(t("v53PlugDisable", "Disable")) : esc(t("v53PlugEnable", "Enable"))}</button>
        </div>
      </div>`).join("");

    modal.style.display = "flex";
    modal.innerHTML = `
      <div style="background:var(--panel,#0f172a);border:1px solid var(--border,#334155);border-radius:14px;max-width:860px;width:100%;max-height:88vh;overflow:auto;padding:18px 20px;box-shadow:0 24px 60px rgba(0,0,0,.55)">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;border-bottom:1px solid var(--border);padding-bottom:10px;margin-bottom:12px;flex-wrap:wrap">
          <h3 style="margin:0;font-size:16px">🧩 ${esc(t("v53SdkModalTitle", "LAN NOC Plugin SDK — Guide, Examples & Live Manager"))}</h3>
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            <button type="button" class="btn xs primary" id="v53-msdk-scaffold">✨ ${esc(t("v53PlugScaffoldBtn", "Create Sample Plugin"))}</button>
            <button type="button" class="btn xs" id="v53-msdk-reload">🔄 ${esc(t("v53PlugReloadBtn", "Hot-Reload"))}</button>
            <button type="button" class="btn xs" id="v53-msdk-close">✕</button>
          </div>
        </div>

        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:10px;margin-bottom:12px;font-size:12px">
          <div style="padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--panel2)">
            <b>1. ${esc(t("v53SdkStep1Title", "Drop Plugin File"))}</b>
            <div class="hint" style="margin-top:4px">${esc(t("v53SdkStep1Desc", "Save any .py file into your plugins directory and click Hot-Reload — zero restart needed:"))}</div>
            <code style="display:block;margin-top:5px;font-size:11px;word-break:break-all">${esc(d.pluginsDir || "/data/plugins")}</code>
          </div>
          <div style="padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--panel2)">
            <b>2. ${esc(t("v53SdkStep2Title", "Export SDK Hooks"))}</b>
            <div class="hint" style="margin-top:4px">${esc(t("v53SdkStep2Desc", "Define PLUGIN_META plus any optional hook: poll(ctx), get_stats_card(ctx), or get_flow_blocks() + run_flow_block()."))}</div>
          </div>
          <div style="padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--panel2)">
            <b>3. ${esc(t("v53SdkStep3Title", "Connect to Visual Flows"))}</b>
            <div class="hint" style="margin-top:4px">${esc(t("v53SdkStep3Desc", "In ⚡ Flows, drag the 🧩 Plugin SDK Block node onto the canvas, set pluginId & blockId, and pass output to downstream nodes via {{prev.output}}."))}</div>
          </div>
        </div>

        <div style="margin-bottom:12px">
          <div style="font-size:12px;font-weight:700;margin-bottom:6px">🪝 ${esc(t("v53SdkHooksTitle", "Available Plugin SDK Hooks"))}</div>
          <div style="overflow-x:auto">
            <table class="v24-table" style="font-size:11.5px;width:100%">
              <thead><tr><th>${esc(t("v53SdkColHook", "Hook / Export"))}</th><th>${esc(t("v53SdkColWhen", "When Called"))}</th><th>${esc(t("v53SdkColRet", "Returns / Effect"))}</th></tr></thead>
              <tbody>
                <tr><td><code>PLUGIN_META</code></td><td>${esc(t("v53SdkHookMetaWhen", "On plugin load / Hot-Reload"))}</td><td>${esc(t("v53SdkHookMetaRet", "Dict: id, name, version, author, description"))}</td></tr>
                <tr><td><code>poll(ctx)</code></td><td>${esc(t("v53SdkHookPollWhen", "Manual Run, API, or Flow poller"))}</td><td>${esc(t("v53SdkHookPollRet", "JSON dict of custom vendor/device telemetry (ctx: data_dir, topology, ts)"))}</td></tr>
                <tr><td><code>get_stats_card(ctx)</code></td><td>${esc(t("v53SdkHookStatsWhen", "When Stats tab loads"))}</td><td>${esc(t("v53SdkHookStatsRet", "Dict {title, value, subtitle, status, rows[]} rendered in Stats"))}</td></tr>
                <tr><td><code>get_flow_blocks()</code></td><td>${esc(t("v53SdkHookFbWhen", "On plugin load / Hot-Reload"))}</td><td>${esc(t("v53SdkHookFbRet", "List of [{id, label, category, description}] for Visual Flows"))}</td></tr>
                <tr><td><code>run_flow_block(block_id, params, ctx)</code></td><td>${esc(t("v53SdkHookRunFbWhen", "When a Flow runs a Plugin SDK Block"))}</td><td>${esc(t("v53SdkHookRunFbRet", "JSON output passed to downstream nodes via {{prev.output}} & {{plugin.output}}"))}</td></tr>
              </tbody>
            </table>
          </div>
        </div>

        <div style="margin-bottom:12px">
          <div style="font-size:12px;font-weight:700;margin-bottom:6px">📦 ${esc(t("v53SdkInstalledLbl", "Installed Plugins"))} (${(d.plugins || []).length})</div>
          <div style="display:flex;flex-direction:column;gap:5px">${plugRows || `<div class="hint" style="font-size:12px">${esc(t("v53PlugEmpty", "No drop-in plugins found yet. Click Create Sample Plugin to scaffold a working starter plugin."))}</div>`}</div>
          <div id="v53-msdk-msg" class="hint" style="margin-top:6px;font-size:11.5px"></div>
        </div>

        <div>
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;gap:8px;flex-wrap:wrap">
            <span style="font-size:12px;font-weight:700">📄 ${esc(t("v53SdkExampleLbl", "Example Starter Plugin (my_plugin.py)"))}</span>
            <div style="display:flex;gap:6px">
              <button type="button" class="btn xs" id="v53-msdk-copy">📋 ${esc(t("v53SdkCopyBtn", "Copy Code"))}</button>
              <button type="button" class="btn xs" id="v53-msdk-dl">⬇ ${esc(t("v53SdkDlBtn", "Download .py"))}</button>
            </div>
          </div>
          <pre style="margin:0;padding:12px;border-radius:10px;background:#020617;border:1px solid var(--border);font-size:11.5px;line-height:1.45;overflow-x:auto;color:#e2e8f0"><code>${esc(SAMPLE_SDK_CODE)}</code></pre>
        </div>
      </div>
    `;

    const msg = modal.querySelector("#v53-msdk-msg");
    modal.querySelector("#v53-msdk-close")?.addEventListener("click", () => { modal.style.display = "none"; });
    modal.addEventListener("click", (e) => { if (e.target === modal) modal.style.display = "none"; });
    modal.querySelector("#v53-msdk-copy")?.addEventListener("click", () => {
      navigator.clipboard?.writeText(SAMPLE_SDK_CODE).catch(() => {});
      if (msg) msg.textContent = `📋 ${t("v53SdkCopied", "Copied example plugin code to clipboard.")}`;
    });
    modal.querySelector("#v53-msdk-dl")?.addEventListener("click", () => {
      const blob = new Blob([SAMPLE_SDK_CODE], { type: "text/x-python" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = "my_custom_plugin.py";
      a.click();
      URL.revokeObjectURL(a.href);
    });
    modal.querySelector("#v53-msdk-scaffold")?.addEventListener("click", async () => {
      const r = await fetchJson("/api/v53/plugins/scaffold", { method: "POST", headers: adminHeaders(), body: "{}" });
      mountPluginSdkCard();
      mountPluginStatsCards();
      await openPluginSdkModal();
      const m2 = modal.querySelector("#v53-msdk-msg");
      if (m2) m2.textContent = `✅ Created ${r.created || "sample_ping_health.py"} & hot-loaded.`;
    });
    modal.querySelector("#v53-msdk-reload")?.addEventListener("click", async () => {
      await fetchJson("/api/v53/plugins/reload", { method: "POST", headers: adminHeaders(), body: "{}" });
      mountPluginSdkCard();
      mountPluginStatsCards();
      await openPluginSdkModal();
    });
    modal.querySelectorAll("[data-msdk-tog]").forEach((b) => {
      b.addEventListener("click", async () => {
        await fetchJson("/api/v53/plugins/toggle", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.msdkTog, enabled: b.dataset.msdkEn === "1" }) });
        mountPluginSdkCard();
        mountPluginStatsCards();
        await openPluginSdkModal();
      });
    });
    modal.querySelectorAll("[data-msdk-run]").forEach((b) => {
      b.addEventListener("click", async () => {
        try {
          const r = await fetchJson("/api/v53/plugins/run", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.msdkRun, action: "poll" }) });
          if (msg) msg.textContent = `✅ ${b.dataset.msdkRun}: ${JSON.stringify(r.result)}`;
        } catch (e) { if (msg) msg.textContent = `❌ ${e.message}`; }
      });
    });
  }

  window.LanMapV53 = { mountPluginSdkCard, mountPluginStatsCards, mountWarRoomCard, openPluginSdkModal, mountRemoteEdgeRing };
})();;

/* === lannoc-v54.js === */
(() => {
  "use strict";

  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const t = (k, fb) => window.LanMapI18n?.t?.("ui." + k, fb) || fb;
  const adminHeaders = () => {
    const h = { "Content-Type": "application/json" };
    try {
      const tok = sessionStorage.getItem("lanmap_auth_token_v1") || localStorage.getItem("lanmap_admin_token_v1") || "";
      if (tok) h["X-LanMap-Token"] = tok;
    } catch (_) {}
    return h;
  };
  const fetchJson = async (url, opts) => {
    const r = await fetch(url, opts);
    const d = await r.json().catch(() => ({}));
    if (!r.ok || d.ok === false) throw new Error(d.error || `HTTP ${r.status}`);
    return d;
  };

  function ensureCardVisibility(card) {
    if (!card) return;
    let cur = "hub";
    try { cur = localStorage.getItem("lanmap_settings_subtab_v1") || "hub"; } catch (_) {}
    const cat = card.dataset.settingsCat || card.dataset.v26Cat || "";
    if (cur !== "all" && cur !== cat) card.classList.add("hidden");
  }

  let _lastTokenInfo = null;

  async function renderRemoteProbesCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("v54-remote-probes-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v54-remote-probes-card";
      card.className = "settings-card";
      card.dataset.settingsCat = "discovery";
      card.dataset.v26Cat = "discovery";
      ensureCardVisibility(card);
      grid.appendChild(card);
    }

    let data = { probes: [], activeEnrollTokens: [] };
    try {
      data = await fetchJson("/api/v52/probe/list");
    } catch (_) {}

    const origin = window.location.origin;
    const probes = data.probes || [];
    const onlineCount = probes.filter((p) => p.online).length;

    const tokenBox = _lastTokenInfo ? (() => {
      const siteArg = _lastTokenInfo.siteName ? ` --site "${_lastTokenInfo.siteName}"` : "";
      const subArg = _lastTokenInfo.subnet ? ` --subnet "${_lastTokenInfo.subnet}"` : "";
      const cmd = `curl -fsSL "${origin}/api/v52/probe/script" -o lannoc-agent.py && python3 lannoc-agent.py --server "${origin}" --enroll "${_lastTokenInfo.enrollToken}"${siteArg}${subArg}`;
      return `
        <div style="margin:10px 0;padding:10px;border:1px solid var(--accent,#38bdf8);border-radius:8px;background:rgba(56,189,248,.07)">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:6px">
            <strong style="font-size:12px">${esc(t("v52EnrollReady", "One-Time Enrollment Command (valid 15 min)"))}</strong>
            <button type="button" class="btn xs primary" id="v54-copy-cmd">${esc(t("v52CopyCmd", "Copy Command"))}</button>
          </div>
          <code id="v54-cmd-text" style="display:block;font-size:11px;word-break:break-all;padding:6px 8px;border-radius:6px;background:var(--surface,#0b1120);border:1px solid var(--border)">${esc(cmd)}</code>
        </div>
      `;
    })() : "";

    const probeRows = probes.length ? probes.map((p) => {
      const stCol = p.revoked ? "#ef4444" : (p.online ? "#22c55e" : "#94a3b8");
      const stTxt = p.revoked ? t("v52Revoked", "Revoked") : (p.online ? t("onlineWord", "online") : t("offlineWord", "offline"));
      const unm = Number(p.unmatchedCount || 0);
      return `
        <div style="padding:8px 10px;border:1px solid var(--border);border-radius:8px;margin-top:8px;background:var(--surface,var(--panel-2))">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
              <strong style="font-size:12.5px">${esc(p.name)}</strong>
              <span class="badge">${esc(p.siteName || "Remote Site")}</span>
              ${p.subnet ? `<span class="badge">${esc(p.subnet)}</span>` : ""}
              <span class="badge" style="color:${stCol};border-color:${stCol}">${esc(stTxt)}</span>
            </div>
            <div style="display:flex;gap:6px;flex-wrap:wrap">
              ${unm > 0 ? `<button type="button" class="btn xs primary v54-probe-import" data-pid="${esc(p.id)}">${esc(t("nebulaImportBtn", "Import {n} device(s)").replace("{n}", unm))}</button>` : ""}
              ${!p.revoked ? `<button type="button" class="btn xs danger v54-probe-revoke" data-pid="${esc(p.id)}">${esc(t("v52RevokeBtn", "Revoke"))}</button>` : ""}
              <button type="button" class="btn xs v54-probe-del" data-pid="${esc(p.id)}">${esc(t("deleteBtn", "Delete"))}</button>
            </div>
          </div>
          <div class="hint" style="font-size:11px;margin-top:4px">
            ${esc(t("v52HostsSummary", "{online}/{total} hosts online · {matched} matched · {unmatched} new").replace("{online}", p.onlineCount).replace("{total}", p.hostCount).replace("{matched}", p.matchedCount).replace("{unmatched}", unm))}
            ${p.lastSeen ? ` · ${esc((window.LanMapI18n?.formatTs?.(p.lastSeen, { seconds: true }) ?? (p.lastSeen || "").replace("T", " ").slice(0, 19)))}` : ""}
          </div>
        </div>
      `;
    }).join("") : `<div class="hint" style="margin-top:8px">${esc(t("v52NoProbes", "No remote probes enrolled yet. Generate a one-time enrollment token above and run lannoc-agent.py on any Linux/Pi/Windows host."))}</div>`;

    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>📡 ${esc(t("v52ProbeTitle", "Remote Network Probes (Multi-Site / CGNAT)"))}</h2>
          <span class="badge ${onlineCount ? "ok" : ""}">${onlineCount}/${probes.length} ${esc(t("onlineWord", "online"))}</span>
        </div>
        <button type="button" class="btn xs" id="v54-probe-ref">↻</button>
      </div>
      <p class="hint">${esc(t("v52ProbeSub", "Deploy the single-file, read-only lannoc-agent.py probe on branch offices, Raspberry Pis, or remote subnets behind CGNAT. Outbound-only HTTPS with short-lived enrollment tokens and instant revocation."))}</p>
      <div class="settings-grid-2" style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:8px 0">
        <div class="field">
          <label>${esc(t("v52SiteLabel", "Remote Site Name"))}</label>
          <input type="text" id="v54-site-in" placeholder="${esc(t("v52SitePh", "e.g. Branch Office"))}" />
        </div>
        <div class="field">
          <label>${esc(t("v52SubnetLabel", "Subnet CIDR (optional)"))}</label>
          <input type="text" id="v54-subnet-in" placeholder="${esc(t("v52SubnetPh", "Auto-detect if blank (e.g. 192.168.10.0/24)"))}" />
        </div>
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center">
        <button type="button" class="btn primary" id="v54-gen-tok">🔑 ${esc(t("v52GenTokBtn", "Generate Enrollment Token"))}</button>
        <a class="btn" href="/api/v52/probe/script" download="lannoc-agent.py" style="text-decoration:none">⬇ ${esc(t("v52DownloadBtn", "Download lannoc-agent.py"))}</a>
      </div>
      ${tokenBox}
      <div id="v54-probe-msg" class="hint" style="margin-top:6px;font-size:11.5px"></div>
      ${probeRows}
      <details style="margin-top:10px;border:1px solid var(--border);border-radius:10px;padding:8px 12px;background:var(--panel2)">
        <summary style="cursor:pointer;font-weight:600;font-size:12.5px">${esc(t("v56ProbeGuideTitle", "Remote Probe Install & Usage Manual (Linux, Raspberry Pi & Windows)"))}</summary>
        <div style="margin-top:8px;display:flex;flex-direction:column;gap:6px;font-size:12px;line-height:1.5">
          <div><strong>1. ${esc(t("v56ProbeGuideS1", "Quick Enroll & First Run"))}:</strong> ${esc(t("v56ProbeGuideS1D", "Enter a Site name above, click Generate Enrollment Token, and run the copied command on any Python 3.8+ host in the remote subnet. The single-use token automatically saves permanent credentials to ~/.lannoc-probe.json."))}</div>
          <div><strong>2. ${esc(t("v56ProbeGuideS2", "Run Permanently (Linux systemd / cron)"))}:</strong>
            <div style="font-family:monospace;font-size:11px;padding:6px 8px;border-radius:6px;background:var(--panel);border:1px solid var(--border);margin-top:4px">
              python3 /opt/lannoc-agent.py --server https://noc.example.com --interval 60 --state /etc/lannoc-probe.json
            </div>
          </div>
          <div><strong>3. ${esc(t("v56ProbeGuideS3", "Useful CLI Flags"))}:</strong> <code>--subnet 10.20.0.0/24</code> (${esc(t("v56ProbeGuideF1", "override auto-detected CIDR"))}), <code>--no-ports</code> (${esc(t("v56ProbeGuideF2", "ARP/ping only"))}), <code>--tls-pin SHA256</code> (${esc(t("v56ProbeGuideF3", "pin server certificate"))}), <code>--once</code> (${esc(t("v56ProbeGuideF4", "single scan for cron/Task Scheduler"))}).</div>
          <div><strong>4. ${esc(t("v56ProbeGuideS4", "Import Remote Devices"))}:</strong> ${esc(t("v56ProbeGuideS4D", "Once the probe reports in, click Import N device(s) above to add discovered remote hosts under their Site hub node on the Map."))}</div>
        </div>
      </details>
    `;

    card.querySelector("#v54-probe-ref")?.addEventListener("click", renderRemoteProbesCard);
    card.querySelector("#v54-gen-tok")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v54-probe-msg");
      try {
        const siteName = (card.querySelector("#v54-site-in")?.value || "").trim();
        const subnet = (card.querySelector("#v54-subnet-in")?.value || "").trim();
        _lastTokenInfo = await fetchJson("/api/v52/probe/enroll-token", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({ siteName, subnet }),
        });
        renderRemoteProbesCard();
      } catch (err) {
        if (msg) msg.textContent = `⚠ ${err.message || String(err)}`;
      }
    });
    card.querySelector("#v54-copy-cmd")?.addEventListener("click", (ev) => {
      const txt = card.querySelector("#v54-cmd-text")?.textContent || "";
      if (!txt) return;
      navigator.clipboard?.writeText(txt).catch(() => {});
      const b = ev.currentTarget;
      const orig = b.textContent;
      b.textContent = "✓";
      setTimeout(() => { b.textContent = orig; }, 1400);
    });
    card.querySelectorAll(".v54-probe-import").forEach((b) => b.addEventListener("click", async () => {
      const msg = card.querySelector("#v54-probe-msg");
      try {
        const res = await fetchJson("/api/v52/probe/import", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({ probeId: b.dataset.pid }),
        });
        if (res.topology && window.LanMapApp?.applyLiveTopology) window.LanMapApp.applyLiveTopology(res.topology);
        if (msg) msg.textContent = `✓ ${t("v52ImportedOk", "Imported {n} remote device(s) onto the map.").replace("{n}", res.imported || 0)}`;
        renderRemoteProbesCard();
      } catch (err) {
        if (msg) msg.textContent = `⚠ ${err.message || String(err)}`;
      }
    }));
    card.querySelectorAll(".v54-probe-revoke").forEach((b) => b.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v52/probe/revoke", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ probeId: b.dataset.pid, delete: false }) });
        renderRemoteProbesCard();
      } catch (_) {}
    }));
    card.querySelectorAll(".v54-probe-del").forEach((b) => b.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v52/probe/revoke", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ probeId: b.dataset.pid, delete: true }) });
        renderRemoteProbesCard();
      } catch (_) {}
    }));
  }

  // ── 2. LAN NOC "NetBrain" (Disabled until Phase 14 polish & reactivation) ──
  const NETBRAIN_UI_ENABLED = true;
  async function renderNetBrainCard() {
    if (!NETBRAIN_UI_ENABLED) {
      document.getElementById("v54-netbrain-card")?.remove();
      return;
    }
    const grid = document.getElementById("audit-grid");
    if (!grid) return;
    let card = document.getElementById("v54-netbrain-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v54-netbrain-card";
      card.className = "stats-chart-card";
      grid.appendChild(card);
    }
    let d = null;
    try {
      d = await fetchJson("/api/v52/netbrain/analyze");
    } catch (err) {
      card.innerHTML = `<div class="settings-card-head"><h3>🧠 ${esc(t("v54NbTitle", "NetBrain — Edge NPU Fingerprinter & Anomaly Radar"))}</h3><button type="button" class="btn xs" id="v54-nb-ref">↻</button></div><div class="hint">⚠ ${esc(err.message)}</div>`;
      card.querySelector("#v54-nb-ref")?.addEventListener("click", renderNetBrainCard);
      return;
    }
    if (d && d.disabled) { card.remove(); return; }
    const sugs = d.suggestions || [];
    const anoms = d.anomalies || [];

    const sugRows = sugs.length ? sugs.slice(0, 8).map((s) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 8px;border:1px solid var(--border);border-radius:7px;margin-top:5px;font-size:11.5px;flex-wrap:wrap">
        <div>
          <strong>${esc(s.label)}</strong> ${s.ip ? `<span class="hint">(${esc(s.ip)})</span>` : ""}
          → <span class="badge ok">${esc(s.suggestedCategory)}</span>
          <span class="badge">${s.confidence}%</span>
          <div class="hint" style="font-size:10.5px">${esc((s.reasons || []).join(" · "))}</div>
        </div>
        <button type="button" class="btn xs primary v54-nb-apply" data-nid="${esc(s.nodeId)}" data-cat="${esc(s.suggestedCategory)}">${esc(t("v54NbApply", "Apply"))}</button>
      </div>
    `).join("") : `<div class="hint" style="font-size:11.5px">${esc(t("v54NbNoSug", "All devices are already classified or below confidence threshold."))}</div>`;

    const anomRows = anoms.length ? anoms.slice(0, 8).map((a) => `
      <div style="display:flex;justify-content:space-between;gap:8px;padding:5px 8px;border-left:3px solid ${a.severity === "crit" ? "#ef4444" : "#f59e0b"};background:var(--surface,var(--panel-2));border-radius:6px;margin-top:5px;font-size:11.5px">
        <span><strong>${esc(a.label)}</strong> · ${esc(a.detail)}</span>
        <span class="badge" style="color:${a.severity === "crit" ? "#ef4444" : "#f59e0b"}">${esc(a.metric)}</span>
      </div>
    `).join("") : `<div class="hint" style="font-size:11.5px;color:#22c55e">✓ ${esc(t("v54NbNoAnom", "No abnormal latency, CPU, thermal, or availability anomalies detected."))}</div>`;

    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <div class="ln-head-left">
          <h3>🧠 ${esc(t("v54NbTitle", "NetBrain — Edge NPU Fingerprinter & Anomaly Radar"))}</h3>
          <span class="badge">${esc(d.engine || "local")}</span>
          <span class="badge">${sugs.length} ${esc(t("v54NbSuggestions", "suggestions"))} · ${anoms.length} ${esc(t("v54NbAnomalies", "anomalies"))}</span>
        </div>
        <div class="ln-head-right">
          <button type="button" class="btn xs" id="v54-nb-cfg" title="${esc(t("v68NbSettingsTip", "Edge NPU and AI settings"))}">⚙ ${esc(t("v68NbSettingsBtn", "Settings"))}</button>
          <button type="button" class="btn xs" id="v54-nb-ref">↻</button>
        </div>
      </div>
      <div style="font-weight:700;font-size:11.5px;margin-top:6px">${esc(t("v54NbSugHead", "Unknown / Randomized-MAC Device Suggestions"))}</div>
      ${sugRows}
      <div style="font-weight:700;font-size:11.5px;margin-top:10px">${esc(t("v54NbAnomHead", "Cluster & Telemetry Anomaly Radar"))}</div>
      ${anomRows}
    `;
    card.querySelector("#v54-nb-ref")?.addEventListener("click", renderNetBrainCard);
    card.querySelector("#v54-nb-cfg")?.addEventListener("click", () => {
      window._openSettingsCategory?.("ai");
      setTimeout(() => document.getElementById("v68-nb-settings")?.scrollIntoView({ behavior: "smooth", block: "center" }), 150);
    });
    card.querySelectorAll(".v54-nb-apply").forEach((b) => b.addEventListener("click", async () => {
      const res = await fetchJson("/api/v52/netbrain/apply", {
        method: "POST",
        headers: adminHeaders(),
        body: JSON.stringify({ nodeId: b.dataset.nid, category: b.dataset.cat }),
      }).catch(() => null);
      if (res?.topology && window.LanMapApp?.applyLiveTopology) window.LanMapApp.applyLiveTopology(res.topology);
      renderNetBrainCard();
    }));
  }

  // ── 3. Context-Aware Floating Help Button (?) — Phase 20.9 ELI5 Practical Guides ──
  function detectActiveContext() {
    const vis = (id) => {
      const el = document.getElementById(id);
      return el && !el.classList.contains("hidden") && el.style.display !== "none";
    };
    if (document.getElementById("v61-omni-backdrop")?.classList.contains("open")) return "omni";
    if (document.getElementById("nocp-suite-backdrop")?.classList.contains("open")) return "nocsuite";
    if (document.body.classList.contains("wallboard-mode") || document.body.classList.contains("ln-wallboard-active")) return "wallboard";
    if (vis("v61-msp-view")) return "msp";
    if (vis("settings-view")) return "settings";
    if (vis("rmm-view")) return "rmm";
    if (vis("campus-view")) return "campus";
    if (vis("flows-view")) return "flows";
    if (vis("rack-view")) return "rack";
    if (vis("audit-view")) return "audit";
    if (vis("stats-view")) return "stats";
    if (vis("tools-view")) return "tools";
    if (vis("ipam-view")) return "ipam";
    if (vis("table-view")) return "table";
    if (vis("zigbee-view")) return "zigbee";
    if (vis("services-view")) return "services";
    return "map";
  }

  function getContextHelp(ctx) {
    const map = {
      map: [t("v54HelpMapT", "Topology Map — Quick Practical Guide"), [
        t("v54HelpMap1", "Think of this as your live network whiteboard: drag devices to group them by room or rack, scroll to zoom, and drag empty space to pan."),
        t("v54HelpMap2", "Click any device to see its IP, MAC, live ports, switch uplink, and 1-click actions (Ping, Wake-on-LAN, Remote Desktop, or Edit)."),
        t("v54HelpMap3", "Use the top Filter box to narrow devices currently on this map, or click Omni-Search (Ctrl+Shift+F) to search everything across LAN NOC at once."),
      ]],
      msp: [t("v61HelpMspT", "MSP Command Dashboard — Quick Practical Guide"), [
        t("v61HelpMsp1", "This is your morning health check: see at a glance what % of endpoints need OS patches, how many are offline/stale (>7 days), and whether Antivirus & BitLocker/FileVault are turned on."),
        t("v61HelpMsp2", "Click any Customer Health Card to jump straight into that customer's endpoints in RMM, or scroll down to export monthly billable seat counts as CSV."),
        t("v61HelpMsp3", "Want this as your first page on login? Go to Settings → Appearance & Map → Default Home View and pick MSP Command Dashboard."),
      ]],
      omni: [t("v61HelpOmniT", "Omni-Search — Search Everything Everywhere"), [
        t("v61HelpOmni1", "Type any hostname, IP, serial number, ticket word, runbook topic, or setting name (like 'smtp' or 'tray') — results group automatically across all modules."),
        t("v61HelpOmni2", "Click any result to jump directly to that device, endpoint, ticket, wiki page, or Settings card without hunting through menus."),
      ]],
      table: [t("v61HelpTableT", "Device Table — Quick Practical Guide"), [
        t("v61HelpTable1", "Use this list to filter by site, room, category or status and to spot offline hosts fast."),
        t("v61HelpTable2", "Click any row to open the full Device Inspector sidebar, or use Export in the top bar to save a CSV inventory."),
      ]],
      ipam: [t("v61HelpIpamT", "IPAM & Subnet Map — Quick Practical Guide"), [
        t("v61HelpIpam1", "Green squares are active IPs, gray squares are free, and badges show static reservations or DHCP leases — click any square to reserve or inspect it."),
        t("v61HelpIpam2", "Use this before assigning a new static IP to a server or printer so you never create an accidental IP conflict."),
      ]],
      zigbee: [t("v61HelpZigbeeT", "IoT / Zigbee & Matter Mesh — Quick Practical Guide"), [
        t("v61HelpZigbee1", "View smart-home sensors and Zigbee/Matter devices synced from IKEA Dirigera, Philips Hue, Homey or Home Assistant."),
        t("v61HelpZigbee2", "Battery and state come from the last sync; Inspect opens the device on its Zigbee or Matter sub-map."),
      ]],
      services: [t("v61HelpSvcT", "Services & Uptime Monitors — Quick Practical Guide"), [
        t("v61HelpSvc1", "See the web interfaces, open ports, Docker containers, TrueNAS apps and Kubernetes pods found on each device."),
        t("v61HelpSvc2", "Probe Services checks the ports again; 'open at last scan' means the port was open then and has not been checked since."),
      ]],
      rack: [t("v54HelpRackT", "Rack Designer & Dual-PSU — Quick Practical Guide"), [
        t("v54HelpRack1", "Drag servers and switches into U-slots and pick whether each device plugs into PDU-A, PDU-B, or both (Dual-PSU)."),
        t("v54HelpRack2", "Click 'Simulate UPS-A / UPS-B Failure' to instantly highlight any single-corded device that would lose power during an outage."),
      ]],
      flows: [t("v54HelpFlowsT", "Visual Flow Builder — Quick Practical Guide"), [
        t("v54HelpFlows1", "1) Pick a Trigger (like 'Device Offline'), 2) add Checks/Logic (like IF/ELSE or Ping), 3) connect an Action (Reboot, RMM Script, Ticket, or Email)."),
        t("v54HelpFlows2", "The left palette hides unconfigured integrations by default to stay clean — click 'Show All' to see every block and jump to Settings to enable it."),
        t("v54HelpFlows3", "Always click 'Dry-Run' first to test your flow safely without rebooting anything, then click Save."),
      ]],
      stats: [t("v54HelpStatsT", "Stats & Telemetry — Quick Practical Guide"), [
        t("v54HelpStats1", "Use the top category pills (Health, Network, Power, Ops) to focus on one area, or customize which cards appear via Settings."),
        t("v54HelpStats2", "Check estimated Green Energy kWh/cost savings and launch Wallboard TV Mode from Tools for a live NOC monitor screen."),
      ]],
      audit: [t("v54HelpAuditT", "Audit & Security — Quick Practical Guide"), [
        t("v54HelpAudit1", "Start here for security hygiene: check 3-2-1 Backups, DNSBL/Mailhost blacklists, Rogue DHCP/ARP spoofing, and exposed WAN ports."),
        t("v54HelpAudit2", "Use the header bar to filter or hide audit cards you don't need, and click 'Approve Baseline' once your normal devices are verified."),
      ]],
      tools: [t("v54HelpToolsT", "Tools & Utilities — Quick Practical Guide"), [
        t("v54HelpTools1", "Run Visual Path Tracer to see every hop between two devices, print QR Rack/Cable Labels for your server room, or bulk-import CSV devices."),
        t("v54HelpTools2", "Use the Operations Suite button ('NOC' in the top bar) for deep port scans, UPS tests, and Syslog/SNMP traps."),
      ]],
      settings: [t("v54HelpSetT", "Settings Hub — Quick Practical Guide"), [
        t("v54HelpSet1", "Pick a category tile (or type in the Settings search bar) to configure Routers, Cloud APIs, RMM Agents, Email Relay, or Air-Gapped USB Sync."),
        t("v54HelpSet2", "Most integrations only need a URL + API key — click 'Test' to verify the connection, then 'Save'."),
      ]],
      rmm: [t("v58HelpRmmT", "RMM Fleet & Endpoint Management — Quick Practical Guide"), [
        t("v58HelpRmm1", "Click any Windows, Linux, or macOS computer on the left to inspect live CPU/RAM/disk health, Antivirus, BitLocker/FileVault, and pending updates."),
        t("v58HelpRmm2", "Need to enroll a new machine? Click the 'Deploy / Enroll Agent' tab, pick the OS, and copy-paste the 1-line installer as Administrator/root."),
        t("v58HelpRmm3", "High-risk actions (scripts, USB lockdown, BitLocker key reveal, remote shell) are protected by your Admin PIN / Step-Up policy and logged in RMM Audit."),
      ]],
      campus: [t("v58HelpCampusT", "Enterprise Campus & Multi-Floor — Quick Practical Guide"), [
        t("v58HelpCampus1", "Organize multiple offices, buildings, and floors with Dual-ISP WAN status badges; click any floor to open its blueprint on the LAN Map."),
        t("v58HelpCampus2", "Switch to Risers & Trunks to verify which fiber/uplink cables connect switches between floors."),
      ]],
      wallboard: [t("v54HelpWbT", "Wallboard & TV Kiosk — Quick Practical Guide"), [
        t("v54HelpWb1", "Use the bottom bar to pick a Site or switch slides (Map, Stats, Audit, Rack, IPAM, 3D Flyby)."),
        t("v54HelpWb2", "Click Kiosk TV for hands-free auto-rotation on a wall monitor — press Esc anytime to return to normal view."),
      ]],
      nocsuite: [t("v59HelpNocSuiteT", "LAN NOC Operations Suite — Quick Practical Guide"), [
        t("v59HelpNocSuite1", "Pick a single device (or 'All Devices') to run deep TCP port scans, latency sparklines, and SNMP bandwidth polls."),
        t("v59HelpNocSuite2", "Quarantine rogue MACs, set Maintenance mute windows, probe UPS units (APC requires an extra safety checkbox), and inspect live Syslog/SNMP traps."),
      ]],
    };
    return map[ctx] || map.map;
  }

  function mountFloatingHelpButton() {
    if (document.getElementById("v54-ctx-help-btn")) return;
    const st = document.createElement("style");
    st.textContent = `
      body.ln-wallboard-active #v54-ctx-help-btn { display: none !important; }
      #v54-ctx-help-btn {
        position: fixed; right: 18px; bottom: 18px; z-index: 10050;
        width: 38px; height: 38px; border-radius: 50%;
        border: 1px solid var(--border, #334155);
        background: var(--panel, #111827); color: var(--accent, #38bdf8);
        font-weight: 800; font-size: 16px; cursor: pointer;
        box-shadow: 0 8px 24px rgba(0,0,0,.35);
        display: flex; align-items: center; justify-content: center;
        transition: transform .15s, border-color .15s;
      }
      #v54-ctx-help-btn:hover { transform: scale(1.07); border-color: var(--accent, #38bdf8); }
    `;
    document.head.appendChild(st);
    const btn = document.createElement("button");
    btn.id = "v54-ctx-help-btn";
    btn.type = "button";
    btn.textContent = "?";
    btn.title = t("v54HelpTip", "Contextual Help for Current View");
    btn.addEventListener("click", (ev) => {
      ev.stopPropagation();
      document.getElementById("v54-ctx-help-modal")?.remove();
      const ctx = detectActiveContext();
      const [title, bullets] = getContextHelp(ctx);
      const quickLinks = {
        map: [{ label: t("v55FilterBtn", "Filters"), fn: () => document.getElementById("v55-map-filter-btn")?.click() }, { label: t("v54GuiCardTitle", "Map GUI Overlays"), fn: () => openMapGuiModal() }],
        stats: [{ label: t("v54WbTitle", "NOC Wallboard"), fn: () => window.LanMapV42?.toggleWallboardMode?.(true) }],
        audit: [{ label: t("v26CatSecurity", "Security & API"), fn: () => { document.getElementById("tab-settings")?.click(); setTimeout(() => window._openSettingsCategory?.("security"), 90); } }],
        settings: [{ label: t("v55MwTitle", "Dual / Multi-ISP Redundant WAN"), fn: () => window._openSettingsCategory?.("network") }, { label: t("v47ToolsHelpTab", "Help & Setup Guides"), fn: () => document.getElementById("tab-tools")?.click() }],
        rmm: [{ label: t("v33CatRmm", "MSP & RMM Settings"), fn: () => { document.getElementById("tab-settings")?.click(); setTimeout(() => window._openSettingsCategory?.("rmm"), 90); } }],
        flows: [{ label: t("v45CatAi", "Local AI & Copilot"), fn: () => { document.getElementById("tab-settings")?.click(); setTimeout(() => window._openSettingsCategory?.("ai"), 90); } }],
        wallboard: [{ label: t("v54WbSettings", "Wallboard Presets"), fn: () => { document.getElementById("tab-settings")?.click(); setTimeout(() => window._openSettingsCategory?.("telemetry"), 90); } }],
      };
      const links = quickLinks[ctx] || [];
      const allTopics = ["map", "rack", "flows", "stats", "audit", "tools", "settings", "rmm", "campus", "nocsuite", "wallboard"].map((k) => {
        const [tt, bb] = getContextHelp(k);
        return { k, title: tt, bullets: bb };
      });
      const modal = document.createElement("div");
      modal.id = "v54-ctx-help-modal";
      modal.style.cssText = "position:fixed;inset:0;z-index:10060;background:rgba(2,6,23,.65);display:flex;align-items:center;justify-content:center;padding:16px";
      modal.innerHTML = `
        <div class="modal-card" style="width:min(560px,95vw);max-height:85vh;display:flex;flex-direction:column;overflow:hidden">
          <div style="display:flex;justify-content:space-between;align-items:center;padding:12px 16px;border-bottom:1px solid var(--border,#334155);background:var(--panel-2,#1e293b)">
            <h3 style="margin:0;font-size:14px;display:inline-flex;align-items:center">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("help", 16) : "?"}${esc(title)}</h3>
            <button type="button" class="btn xs" id="v54-help-x">✕</button>
          </div>
          <div style="padding:12px 16px;font-size:12.5px;line-height:1.55;overflow:auto;display:flex;flex-direction:column;gap:10px">
            <input type="text" id="v54-help-search" placeholder="${esc(t("v55HelpSearchPh", "Search all help topics & guides…"))}" style="width:100%" />
            <div id="v54-help-body">
              <ul style="margin:0;padding-left:18px;display:flex;flex-direction:column;gap:8px">
                ${bullets.map((b) => `<li>${esc(b)}</li>`).join("")}
              </ul>
            </div>
            ${links.length ? `<div style="display:flex;flex-wrap:wrap;gap:6px;padding-top:6px;border-top:1px solid var(--border)">
              ${links.map((l, i) => `<button type="button" class="btn xs" data-hq="${i}">${esc(l.label)} ↗</button>`).join("")}
            </div>` : ""}
            <div class="hint" style="padding-top:8px;border-top:1px solid var(--border);font-size:11px">
              ${esc(t("v54HelpShortcuts", "Shortcuts: Ctrl+K (Command Palette) · Esc (Close Modal / Exit Wallboard)"))}
            </div>
          </div>
        </div>
      `;
      document.body.appendChild(modal);
      const close = () => modal.remove();
      modal.querySelector("#v54-help-x")?.addEventListener("click", close);
      modal.addEventListener("click", (e) => { if (e.target === modal) close(); });
      modal.querySelectorAll("[data-hq]").forEach((b) => {
        b.addEventListener("click", () => {
          const item = links[Number(b.dataset.hq)];
          close();
          if (item && item.fn) item.fn();
        });
      });
      modal.querySelector("#v54-help-search")?.addEventListener("input", (e) => {
        const q = String(e.target.value || "").trim().toLowerCase();
        const bodyEl = modal.querySelector("#v54-help-body");
        if (!bodyEl) return;
        if (!q) {
          bodyEl.innerHTML = `<ul style="margin:0;padding-left:18px;display:flex;flex-direction:column;gap:8px">${bullets.map((b) => `<li>${esc(b)}</li>`).join("")}</ul>`;
          return;
        }
        const matched = allTopics.filter((tp) => tp.title.toLowerCase().includes(q) || tp.bullets.some((b) => b.toLowerCase().includes(q)));
        bodyEl.innerHTML = matched.length
          ? matched.map((tp) => `<div style="margin-bottom:8px"><b style="color:var(--accent)">${esc(tp.title)}</b><ul style="margin:4px 0 0;padding-left:18px">${tp.bullets.map((b) => `<li>${esc(b)}</li>`).join("")}</ul></div>`).join("")
          : `<div class="hint">${esc(t("v55HelpNoMatch", "No matching help topics found."))}</div>`;
      });
    });
    document.body.appendChild(btn);
  }

  // ── 4. Map GUI Visibility Settings (Hide Overlays Not Needed) ─────────────
  const MAP_GUI_PREFS_KEY = "lanmap_map_gui_prefs_v1";
  const MAP_GUI_ITEMS = [
    { key: "hideRooms", cls: "ln-hide-rooms", labelKey: "v54GuiHideRooms", fb: "Hide Room Selector / Bookmarks bar" },
    { key: "hideLegend", cls: "ln-hide-legend", labelKey: "v54GuiHideLegend", fb: "Hide Map Legend" },
    { key: "hideHud", cls: "ln-hide-hud", labelKey: "v54GuiHideHud", fb: "Hide Live Telemetry HUD" },
    { key: "hideMinimap", cls: "ln-hide-minimap", labelKey: "v54GuiHideMinimap", fb: "Hide Minimap" },
    { key: "hideZoom", cls: "ln-hide-zoom", labelKey: "v54GuiHideZoom", fb: "Hide Zoom Controls (+ / −)" },
    { key: "hideHelpBtn", cls: "ln-hide-help-btn", labelKey: "v54GuiHideHelp", fb: "Hide Floating Help (?) Button" },
  ];

  function loadMapGuiPrefs() {
    try { return JSON.parse(localStorage.getItem(MAP_GUI_PREFS_KEY) || "{}") || {}; } catch (_) { return {}; }
  }
  function saveMapGuiPrefs(p) {
    try { localStorage.setItem(MAP_GUI_PREFS_KEY, JSON.stringify(p || {})); } catch (_) {}
  }
  function applyMapGuiPrefs() {
    if (!document.getElementById("v54-map-gui-styles")) {
      const st = document.createElement("style");
      st.id = "v54-map-gui-styles";
      st.textContent = `
        body.ln-hide-rooms #bookmarks-bar { display: none !important; }
        body.ln-hide-legend #map-legend { display: none !important; }
        body.ln-hide-hud #live-hud { display: none !important; }
        body.ln-hide-minimap #minimap-box { display: none !important; }
        body.ln-hide-zoom .zoom-controls { display: none !important; }
        body.ln-hide-help-btn #v54-ctx-help-btn { display: none !important; }
      `;
      document.head.appendChild(st);
    }
    const p = loadMapGuiPrefs();
    MAP_GUI_ITEMS.forEach((it) => {
      document.body.classList.toggle(it.cls, Boolean(p[it.key]));
    });
  }

  function renderMapGuiCheckboxes(container, onToggle) {
    const p = loadMapGuiPrefs();
    container.innerHTML = MAP_GUI_ITEMS.map((it) => `
      <label class="check-row" style="font-size:12.5px">
        <input type="checkbox" data-gui-k="${it.key}" ${p[it.key] ? "checked" : ""} />
        <span>${esc(t(it.labelKey, it.fb))}</span>
      </label>
    `).join("");
    container.querySelectorAll("input[data-gui-k]").forEach((inp) => {
      inp.addEventListener("change", () => {
        const cur = loadMapGuiPrefs();
        cur[inp.dataset.guiK] = Boolean(inp.checked);
        saveMapGuiPrefs(cur);
        applyMapGuiPrefs();
        if (onToggle) onToggle();
      });
    });
  }

  function renderMapGuiSettingsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("v54-map-gui-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v54-map-gui-card";
      card.className = "settings-card";
      card.dataset.v26Cat = "appearance";
      const anchor = document.getElementById("settings-floorplan-card") || document.getElementById("settings-custom-icons-card");
      if (anchor && anchor.parentElement === grid) anchor.insertAdjacentElement("afterend", card);
      else grid.appendChild(card);
    }
    card.innerHTML = `
      <div class="settings-card-head">
        <h3 style="margin:0;display:inline-flex;align-items:center">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("layers", 16) : ""}${esc(t("v54GuiCardTitle", "Map GUI Overlays"))}</h3>
        <button type="button" class="btn xs" id="v54-gui-reset">${esc(t("v54GuiShowAll", "Show All"))}</button>
      </div>
      <p class="hint" style="margin-bottom:8px">${esc(t("v54GuiCardHint", "Hide map overlay widgets you don't need for a cleaner topology canvas."))}</p>
      <div id="v54-gui-list" style="display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:8px 14px"></div>
    `;
    const listEl = card.querySelector("#v54-gui-list");
    renderMapGuiCheckboxes(listEl);
    card.querySelector("#v54-gui-reset")?.addEventListener("click", () => {
      saveMapGuiPrefs({});
      applyMapGuiPrefs();
      renderMapGuiCheckboxes(listEl);
    });
  }

  function openMapGuiModal() {
    document.getElementById("v54-map-gui-modal")?.remove();
    const modal = document.createElement("div");
    modal.id = "v54-map-gui-modal";
    modal.style.cssText = "position:fixed;inset:0;z-index:9990;background:rgba(2,6,23,.65);display:flex;align-items:center;justify-content:center;padding:16px";
    modal.innerHTML = `
      <div class="modal-card" style="width:min(420px,94vw)">
        <div class="modal-head">
          <h3 style="margin:0;display:inline-flex;align-items:center;font-size:14px">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("layers", 16) : ""}${esc(t("v54GuiCardTitle", "Map GUI Overlays"))}</h3>
          <button type="button" class="btn xs" id="v54-gui-mx">✕</button>
        </div>
        <div style="padding:14px 16px;display:flex;flex-direction:column;gap:10px">
          <div class="hint" style="font-size:12px">${esc(t("v54GuiCardHint", "Hide map overlay widgets you don't need for a cleaner topology canvas."))}</div>
          <div id="v54-gui-mlist" style="display:flex;flex-direction:column;gap:8px"></div>
          <div style="display:flex;justify-content:space-between;gap:8px;padding-top:8px;border-top:1px solid var(--border)">
            <button type="button" class="btn xs" id="v54-gui-mreset">${esc(t("v54GuiShowAll", "Show All"))}</button>
            <button type="button" class="btn xs primary" id="v54-gui-mdone">${esc(t("v24CloseBtn", "Close"))}</button>
          </div>
        </div>
      </div>
    `;
    document.body.appendChild(modal);
    const mlist = modal.querySelector("#v54-gui-mlist");
    renderMapGuiCheckboxes(mlist, () => renderMapGuiSettingsCard());
    modal.querySelector("#v54-gui-mreset")?.addEventListener("click", () => {
      saveMapGuiPrefs({});
      applyMapGuiPrefs();
      renderMapGuiCheckboxes(mlist, () => renderMapGuiSettingsCard());
      renderMapGuiSettingsCard();
    });
    const close = () => modal.remove();
    modal.querySelector("#v54-gui-mx")?.addEventListener("click", close);
    modal.querySelector("#v54-gui-mdone")?.addEventListener("click", close);
    modal.addEventListener("click", (e) => { if (e.target === modal) close(); });
  }

  function mountMapViewGuiButton() {
    const minimapBtn = document.getElementById("btn-minimap");
    if (!minimapBtn || !minimapBtn.parentElement) return;
    let btn = document.getElementById("v54-btn-map-gui");
    if (!btn) {
      btn = document.createElement("button");
      btn.type = "button";
      btn.className = "btn";
      btn.id = "v54-btn-map-gui";
      btn.addEventListener("click", openMapGuiModal);
      minimapBtn.insertAdjacentElement("afterend", btn);
    }
    btn.innerHTML = `${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("layers", 14) : ""}${esc(t("v54GuiCardTitle", "Map GUI Overlays"))}`;
  }

  function refreshAll() {
    applyMapGuiPrefs();
    renderRemoteProbesCard();
    renderNetBrainCard();
    renderMapGuiSettingsCard();
    mountMapViewGuiButton();
    mountFloatingHelpButton();
  }

  window.LanMapV54 = { renderRemoteProbesCard, renderNetBrainCard, renderMapGuiSettingsCard, openMapGuiModal, refreshLanguage: refreshAll };

  function boot() {
    applyMapGuiPrefs();
    setTimeout(refreshAll, 600);
    document.getElementById("tab-settings")?.addEventListener("click", () => setTimeout(() => { renderRemoteProbesCard(); renderMapGuiSettingsCard(); }, 150));
    document.getElementById("tab-audit")?.addEventListener("click", () => setTimeout(renderNetBrainCard, 150));
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();;
