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
})();
