/* Z9 Control Center — Automation: visual flow builder, settings search, webhook event bus, secrets bridge, flow scheduler & approvals, CMDB, plugin SDK, incident war room.
 *
 * Merged from the release-numbered modules lannoc-v41.js, lannoc-v43.js, lannoc-v50.js, lannoc-v53.js.
 * Each section below is one self-contained module (its own scope), kept in its original load order. */

/* ═══ formerly lannoc-v41.js ═══ */
/* Z9 Control Center v4.1 — Phase 0 UI Refactor (Settings Search, Stats Category Filter)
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
    if (!r.ok) throw window.LanMapCore.errorFrom(j, r.status);
    return j || {};
  }

  const core = () => window.LanMapCore;
  const ask = async (msg) => (window.LanMapUI?.confirm ? window.LanMapUI.confirm(msg, { danger: true }) : window.confirm(msg));
  const askDelete = (name) => ask(core().t("askDelete", "Delete “{name}”?", { name }));
  // Runs a button's work and tells the user when it failed.
  const onClick = (el, fn) => el?.addEventListener("click", async (ev) => {
    try { await fn(ev); } catch (e) { core().toast(e.message, "err"); }
  });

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
    const [ba, pc] = await Promise.allSettled([fetchJson("/api/v41/backup-audit"), fetchJson("/api/v41/power-cost")]);
    if (ba.status === "fulfilled") renderBackupAuditCard(auditGrid, ba.value);
    if (pc.status === "fulfilled") renderPowerCostCard(grid, pc.value);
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
        <span><b style="color:${col}">●</b> ${esc(core().serverText(c.nameKey, c.name))} <span class="hint">(${esc(core().serverText(c.tierKey, c.tier))})</span></span>
        <span class="hint" style="text-align:right">${esc(core().serverText(c.detailKey, c.detail, c.detailParams))}</span>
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
    onClick(card.querySelector("#v41-pc-save"), async () => {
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
    pull_cmdb: "cmdb",
    pull_rmm: "rmm",
    logic_rmm_wait: "rmm",
    rmm_check_disk: "rmm",
    rmm_clear_temp: "rmm",
    rmm_restart_service: "rmm",
    rmm_branch: "rmm",
    rmm_open_ticket: "rmm",
    act_ansible: "ansible",
    act_rmm_script: "rmm",
    act_semaphore: "semaphore",
    act_plug: "smart_plugs",
    act_proxmox: "proxmox",
    act_itglue_sync: "itglue",
    act_cmdb_sync: "cmdb",
    act_jsm_assets_sync: "jsm",
    act_ai_analyze: "ai_triage",
    act_email: "email_relay",
  };
  let _v61IntegStatus = null;
  let _v61IntegCards = {};
  let _v61ShowAllBlocks = false;
  async function ensureIntegStatus() {
    if (_v61IntegStatus) return _v61IntegStatus;
    try {
      const r = await fetchJson("/api/v61/integrations/status");
      if (r && r.integrations) {
        _v61IntegStatus = r.integrations;
        _v61IntegCards = r.settings_cards || {};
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
      { type: "logic_ping", icon: "📡", labelKey: "v41BlkPing", label: "Ping / Port Check", cfg: { host: "{{node.ip}}", port: "" } },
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
      { type: "rmm_check_disk", icon: "💾", labelKey: "v82BlkCheckDisk", label: "Check Disk Free %", cfg: { agentId: "", drive: "C:", min_free_pct: 15 } },
      { type: "rmm_clear_temp", icon: "🧹", labelKey: "v82BlkClearTemp", label: "Clear Temp & Cache", cfg: { agentId: "", older_than_days: 7 } },
      { type: "rmm_restart_service", icon: "🔄", labelKey: "v82BlkRestartSvc", label: "Restart OS Service", cfg: { agentId: "", service_name: "Spooler", wait_seconds: 5 } },
      { type: "rmm_branch", icon: "🔀", labelKey: "v82BlkBranch", label: "Endpoint Branch (IF/ELSE)", cfg: { field: "exit_code", op: "==", value: "0" } },
      { type: "rmm_open_ticket", icon: "🎫", labelKey: "v82BlkOpenTicket", label: "Open Remediation Ticket", cfg: { subject: "Auto-Remediation Escalation", priority: "high" } },
      { type: "act_semaphore", icon: "🚀", labelKey: "v41BlkSemaphore", label: "Semaphore / AWX", cfg: { templateId: "1" } },
      { type: "act_plug", icon: "🔌", labelKey: "v41BlkPlug", label: "Smart Plug Cycle", cfg: { plug: "Shelly Plug", offSec: 10 } },
      { type: "act_docker", icon: "🐳", labelKey: "v41BlkDocker", label: "Docker Restart", cfg: { container: "" } },
      { type: "act_proxmox", icon: "🖥️", labelKey: "v41BlkProxmox", label: "Proxmox Reboot", cfg: { vmid: "100" } },
      { type: "act_wol", icon: "⚡", labelKey: "v41BlkWol", label: "Wake-on-LAN", cfg: { mac: "" } },
      { type: "act_http_webhook", icon: "📤", labelKey: "v41BlkHttpAct", label: "HTTP Webhook", cfg: { url: "", method: "POST", body: "{}" } },
      { type: "act_ticket", icon: "🎫", labelKey: "v41BlkTicket", label: "Create Ticket", cfg: { subject: "Z9 Control Center Incident", priority: "high", description: "" } },
      { type: "act_postmortem", icon: "📝", labelKey: "v41BlkPostmortem", label: "Post-Mortem Report", cfg: { title: "Automated Outage Post-Mortem", durationMin: 15 } },
      { type: "act_itglue_sync", icon: "📘", labelKey: "v41BlkItGlue", label: "Sync IT Glue", cfg: {} },
      { type: "act_cmdb_sync", icon: "🗄️", labelKey: "v41BlkCmdb", label: "Compare with NetBox/Snipe-IT", cfg: {} },
      { type: "act_jsm_assets_sync", icon: "🔷", labelKey: "v50BlkJsmSync", label: "Compare with JSM Assets", cfg: {} },
      { type: "act_ai_analyze", icon: "🧠", labelKey: "v51BlkAiAnalyze", label: "AI Triage / Summarize", cfg: { mode: "triage", instruction: "Classify severity (critical/warn/ignore) and summarize", input: "{{prev.output}}" } },
      { type: "act_plugin_block", icon: "🧩", labelKey: "v53BlkPlugin", label: "Plugin SDK Block", cfg: { pluginId: "sample_ping_health", blockId: "sample_log_summary", input: "{{prev.output}}" } },
      { type: "act_quarantine", icon: "🚫", labelKey: "v50BlkQuarantine", label: "Add to quarantine list", cfg: { target: "{{node.ip}}", reason: "Automated quarantine" } },
      { type: "act_subflow", icon: "🔁", labelKey: "v50BlkSubflow", label: "Call Sub-Flow", cfg: { flowId: "" } },
    ]},
    { catKey: "v41PalNotify", cat: "Notifications", color: "var(--green, #22c55e)", items: [
      { type: "notify_alert", icon: "📣", labelKey: "v41BlkAlert", label: "Routed Alert", cfg: { message: "Recovery complete" } },
      { type: "act_email", icon: "✉️", labelKey: "v59BlkEmail", label: "Send Email (SMTP / Google / M365)", cfg: { to: "", subject: "Z9 Control Center Alert: {{node.label}}", body: "{{prev.output}}" } },
      { type: "notify_audio", icon: "🔊", labelKey: "v41BlkAudio", label: "Audio Chime / TTS", cfg: { kind: "alert", message: "Z9 Control Center alert triggered" } },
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
    rmm_check_disk: "hardDrive",
    rmm_clear_temp: "trash",
    rmm_restart_service: "refresh",
    rmm_branch: "shuffle",
    rmm_open_ticket: "tag",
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
      const h = { headers: adminHeaders() };  // without them the server leaves out scripts, addresses and keys
      const [fl, kk, bs, sc, tp, hi] = await Promise.all([
        fetchJson("/api/v41/flows", h),
        fetchJson("/api/v41/ssh-keys", h),
        fetchJson("/api/v41/boot-seq", h),
        fetchJson("/api/v41/scripts", h),
        fetchJson("/api/v41/flows/templates", h).catch(() => ({ templates: [] })),
        fetchJson("/api/v41/flows/history", h).catch(() => ({ history: [] })),
      ]);
      _flows = fl.flows || [];
      _sshKeys = kk.keys || [];
      _bootSeqs = bs.sequences || [];
      _savedScripts = sc.scripts || [];
      _flowTemplates = tp.templates || [];
      _flowHistory = hi.history || [];
    } catch (e) { core().toast(e.message, "err"); }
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
      mount.innerHTML = `<div class="settings-card"><p class="hint">${esc(t("v24Loading", "Loading…"))}</p></div>`;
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

  // Throws when this can't be a flow: every block needs its own id, and connections must lead to blocks.
  function checkFlow(p) {
    const ids = new Set((Array.isArray(p?.nodes) ? p.nodes : []).map((n) => n?.id).filter(Boolean));
    const edges = p?.edges ?? [];
    if (!Array.isArray(p?.nodes) || ids.size !== p.nodes.length || !Array.isArray(edges) || edges.some((e) => !ids.has(e?.from) || !ids.has(e?.to))) {
      throw new Error(t("errFlowJson", "This is not a flow that Z9 can read."));
    }
    p.edges = edges;
    return p;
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
        <option value="__new__">＋ ${esc(t("v41FlowNew", "New Flow"))}</option>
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
            _traceLog = [{ ts: new Date().toTimeString().slice(0, 8), label: res.flow.name, branch: "ok", detail: `${res.source || "AI"} (${res.flow.nodes.length})` }];
            if (stEl) stEl.innerHTML = `<span style="color:var(--green,#22c55e);font-weight:600">✓ ${esc(res.flow.name)} (${res.flow.nodes.length} · ${esc(res.source || "AI")})</span>`;
            renderFlowBuilder(host, acts);
            setTimeout(close, 900);
          } else {
            throw new Error(res.error || t("errFlowJson", "This is not a flow that Z9 can read."));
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
      copy.name = `${trStarter(flow.name)} (2)`;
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
        checkFlow(obj);
        obj.id = "flow_" + Date.now().toString(36);
        _flows.unshift(obj);
        _curFlowIdx = 0; _selNodeId = null;
        renderFlowBuilder(host, acts);
      } catch (err) { core().toast(err instanceof SyntaxError ? t("errFlowJson", "This is not a flow that Z9 can read.") : err.message, "err"); }
    });
    onClick(acts.querySelector("#v41-fl-del"), async () => {
      if (!(await askDelete(trStarter(flow.name)))) return;
      const res = await fetchJson("/api/v41/flows/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: flow.id }) });
      const nextFlows = Array.isArray(res.flows) ? res.flows : _flows.filter((x) => x.id !== flow.id);
      _flows = nextFlows.length ? nextFlows : [makeEmptyFlow()];
      _curFlowIdx = 0; _selNodeId = null; _traceLog = [];
      renderFlowBuilder(host, acts);
    });
    const saveCur = async () => {
      if (flow.limited) throw new Error(t("errFlowLimited", "Sign in as an administrator to see and change flows."));
      const res = await fetchJson("/api/v41/flows", { method: "POST", headers: adminHeaders(), body: JSON.stringify(flow) });
      _flows = res.flows || _flows;
      _curFlowIdx = Math.max(0, _flows.findIndex((x) => x.id === flow.id));
    };
    onClick(acts.querySelector("#v41-fl-save"), async () => {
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
          if (el && tr.branch !== "paused") el.classList.add(tr.branch === "fail" ? "run-fail" : "run-ok");
        }, i * 160);
      });
    };
    onClick(acts.querySelector("#v41-fl-dry"), () => runFlow(true));
    onClick(acts.querySelector("#v41-fl-run"), async () => {
      if (await ask(t("v41LiveConfirm", "Run this flow for real? Its blocks act on your devices."))) await runFlow(false);
    });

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
            if (uncfg) {
              return `<div style="display:flex;align-items:center;gap:4px;opacity:0.55">
                <button type="button" class="v41-pal-btn" data-add="${esc(it.type)}" style="flex:1" title="${esc(t("v61FlowNotCfg", "Integration not configured yet"))}">${nodeIcon(it.type, 14)}<span>${esc(t(it.labelKey, it.label))}</span></button>
                ${_v61IntegCards[req] ? `<button type="button" class="btn xs v61-cfg-jump" data-card="${esc(_v61IntegCards[req])}" title="${esc(t("v61PalCfg", "Set this up"))}" aria-label="${esc(t("v61PalCfg", "Set this up"))}" style="padding:2px 6px;font-size:10px">⚙↗</button>` : ""}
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
          const parsed = checkFlow(JSON.parse(ed.value));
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
            st.textContent = `✕ ${err instanceof SyntaxError ? err.message : trMsg(err.message)}`;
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
          <label style="display:inline-flex;align-items:center;gap:6px;font-size:12px"><input id="v41-fl-en" type="checkbox" ${flow.enabled === false ? "" : "checked"} /> ${esc(t("v48Enabled", "Enabled"))}</label>
          <div id="v41-node-insp" style="border-top:1px solid var(--border);padding-top:8px"></div>
          <div style="border-top:1px solid var(--border);padding-top:8px;margin-top:auto">
            <div class="v41-panel-title" style="font-size:11.5px;margin-bottom:4px">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("fileText", 13, true) : ""}<span>${esc(t("v41TraceTitle", "Execution Trace"))}</span></div>
            <div id="v41-trace-box" style="max-height:190px;overflow:auto;display:flex;flex-direction:column;gap:4px;font-size:11px">
              ${_traceLog.length ? _traceLog.map((tr) => `
                <div style="padding:4px 6px;border-radius:6px;border:1px solid var(--border);background:var(--surface,var(--panel-2))">
                  <span style="color:${tr.branch === "fail" ? "#ef4444" : (tr.branch === "paused" ? "#f59e0b" : "#22c55e")};font-weight:700">${tr.branch === "fail" ? "✕" : (tr.branch === "paused" ? "⏸" : "✓")}</span>
                  <b>${esc(tr.label)}</b> <span class="hint">${esc(tr.ts || "")}</span><br/>
                  <span class="hint">${esc(tr.detail)}</span>
                </div>`).join("") : `<div class="hint">${esc(t("v41TraceEmpty", "Click ▶ Dry-Run or 🚀 Live Run to trace execution."))}</div>`}
            </div>
            ${_flowHistory.length ? `<div style="border-top:1px solid var(--border);margin-top:8px;padding-top:6px">
              <div class="v41-panel-title" style="font-size:11px;margin-bottom:4px">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("clock", 13, true) : ""}<span>${esc(t("v41HistoryTitle", "Recent Runs"))} (${_flowHistory.length})</span></div>
              <div style="max-height:110px;overflow:auto;display:flex;flex-direction:column;gap:3px;font-size:10.5px">
                ${_flowHistory.slice(0, 8).map((h) => `<div style="display:flex;justify-content:space-between;gap:4px"><span style="color:${h.status === "ok" ? "#22c55e" : "#f59e0b"}">●</span><span style="flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="${esc(h.failed || "")}">${esc(trStarter(h.flowName))} ${h.dryRun ? `(${esc(t("v41FlowDry", "Dry-Run"))})` : ""}</span><span class="hint">${h.durationMs || 0}ms</span></div>`).join("")}
              </div>
            </div>` : ""}
          </div>
        </div>
      </div>
    `;

    host.querySelector("#v41-fl-name")?.addEventListener("input", (e) => { flow.name = e.target.value; });
    host.querySelector("#v41-fl-en")?.addEventListener("change", (e) => { flow.enabled = e.target.checked; });
    host.querySelector("#v61-pal-toggle")?.addEventListener("click", () => {
      _v61ShowAllBlocks = !_v61ShowAllBlocks;
      renderFlowsView(true);
    });
    host.querySelectorAll(".v61-cfg-jump").forEach((b) => {
      b.addEventListener("click", (ev) => {
        ev.stopPropagation();
        window.LanMapV61?.openSettingsCard?.(b.dataset.card);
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
      svg.innerHTML = (flow.edges || []).map((e, i) => {
        const a = nm[e.from], b = nm[e.to];
        if (!a || !b) return "";
        const x1 = (a.x || 0) + 200, y1 = (a.y || 0) + (e.branch === "fail" ? 64 : 36);
        const x2 = (b.x || 0), y2 = (b.y || 0) + 42;
        const dx = Math.max(40, Math.abs(x2 - x1) * 0.5);
        const col = e.branch === "fail" ? "#ef4444" : "#22c55e";
        const d = `M ${x1} ${y1} C ${x1 + dx} ${y1}, ${x2 - dx} ${y2}, ${x2} ${y2}`;
        return `<path d="${d}" fill="none" stroke="${col}" stroke-width="2.4" opacity="0.85"/>
          <path class="v41-wire-hit" data-e="${i}" d="${d}" fill="none" stroke="transparent" stroke-width="14" style="pointer-events:stroke;cursor:pointer"><title>${esc(t("v41WireDel", "Click to remove this connection"))}</title></path>`;
      }).join("");
      svg.querySelectorAll(".v41-wire-hit").forEach((p) => p.addEventListener("click", () => {
        flow.edges.splice(Number(p.dataset.e), 1);
        drawWires();
      }));
    };

    (flow.nodes || []).forEach((n) => {
      const el = document.createElement("div");
      el.className = "v41-node" + (n.id === _selNodeId ? " sel" : "");
      el.dataset.nid = n.id;
      el.style.left = (n.x || 20) + "px";
      el.style.top = (n.y || 20) + "px";
      const col = nodeColor(n.type);
      const summary = Object.entries(n.cfg || {}).filter(([k]) => k !== "script").slice(0, 2).map(([k, v]) => `${cfgLabel(k)}: ${v && typeof v === "object" ? JSON.stringify(v) : trStarter(v)}`).join(" · ") || (n.cfg?.script ? `${n.cfg.script.slice(0, 34)}…` : "—");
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
          const { id: from, branch } = _connectFrom;
          if (!flow.edges.some((e) => e.from === from && e.to === n.id && e.branch === branch)) flow.edges.push({ from, to: n.id, branch });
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
            `<label class="hint" style="font-size:10.5px">${esc(cfgLabel(k))}${cfg[k] && typeof cfg[k] === "object"
              ? `<textarea class="v41-ni-json" data-k="${esc(k)}" rows="6" spellcheck="false" style="width:100%;margin-top:2px;font-family:ui-monospace,monospace;font-size:11px">${esc(JSON.stringify(cfg[k], null, 1))}</textarea>`
              : `<input class="v41-ni-cfg" data-k="${esc(k)}" type="text" value="${esc(cfg[k])}" style="width:100%;margin-top:2px" />`}</label>`
          ).join("")}
          ${selNode.type === "act_subflow" ? `<div class="hint" style="font-size:10.5px">${esc(t("v85SubflowDepthHint", "Maximum 5 nested sub-flow calls per run; cycles (e.g. A → B → A) are blocked automatically."))}</div>` : ""}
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
      insp.querySelectorAll(".v41-ni-json").forEach((ta) => ta.addEventListener("input", () => {
        try { cfg[ta.dataset.k] = JSON.parse(ta.value); ta.style.borderColor = ""; } catch (_) { ta.style.borderColor = "#ef4444"; }  // red: not taken into use
      }));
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
          <div class="hint" style="font-size:11px">${k.fingerprint ? `<code>${esc(k.fingerprint)}</code>` : `⚠️ ${esc(t("errSshKeyBad", "This isn't a private key that ssh can read."))}`} · ${esc((k.createdAt || "").slice(0, 10))}</div>
        </div>
        <div style="display:flex;gap:5px">
          ${k.publicKey ? `<button type="button" class="btn xs v41-k-copy" data-pub="${esc(k.publicKey)}">📋 ${esc(t("v41CopyPub", "Copy .pub"))}</button>` : ""}
          ${k.manual ? `<span class="badge" title="${esc(t("errSshKeyMounted", "This key was put on the server as a file. Remove the file there."))}">🔒</span>` : `<button type="button" class="btn xs danger v41-k-del" data-id="${esc(k.id)}" data-name="${esc(k.name)}">✕</button>`}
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
          <p class="hint">${esc(t("v41VaultManualHint", "Prefer never pasting a private key into a browser? Place or read-only mount your key directly into /data/ssh_keys/ (*.key, *.pem, or id_*) with 0600 permissions — Z9 Control Center auto-discovers it on reload."))}</p>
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
    host.querySelectorAll(".v41-k-del").forEach((b) => onClick(b, async () => {
      if (!(await askDelete(b.dataset.name))) return;
      const res = await fetchJson("/api/v41/ssh-keys/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id }) });
      _sshKeys = res.keys || [];
      renderFlowsView(false);
    }));
  }

  // ── Quick Remote Console Sub-View (Bash SSH + PowerShell) ─────────────────
  function renderQuickConsole(host) {
    const topoNodes = (window.TOPOLOGY_DATA?.nodes || window.__lanmapTopology?.nodes || []).map((n) => ({ ...n, ip: window.LanMapCore.nodeIp(n) })).filter((n) => n.ip);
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
    host.querySelectorAll(".v41-sscr-del").forEach((b) => onClick(b, async () => {
      if (!(await askDelete(_savedScripts.find((x) => x.id === b.dataset.id)?.name || ""))) return;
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
    onClick(host.querySelector("#v41-bs-add"), async () => {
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
    host.querySelectorAll(".v41-bs-del").forEach((b) => onClick(b, async () => {
      if (!(await askDelete(_bootSeqs.find((x) => x.id === b.dataset.id)?.name || ""))) return;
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

  async function openFlow(id) {
    const find = () => _flows.findIndex((f) => f.id === id);
    if (find() < 0) await loadFlowsData();
    if (find() >= 0) { _curFlowIdx = find(); _selNodeId = null; _traceLog = []; }
    _flowsSub = "builder";
    renderFlowsView(false);
  }

  window.LanMapV41 = { openFlow, renderFlowsView, refreshLanguage, refreshPhase1Stats, relocateAuditAndAutoCards };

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

/* ═══ formerly lannoc-v43.js ═══ */
/* Z9 Control Center v4.3 — Phase 3 Features:
 * 1. Inbound Webhook & Event Trigger Bus for Visual Flows (Automation tab)
 * 2. External Secrets Bridge (Env / HashiCorp Vault / Bitwarden / 1Password — Settings > Security)
 * 3. Multi-Floor / Multi-Building Riser Links (Map Tools modal + Map Riser Portal bar)
 * 4. Mobile page & browser alerts (Settings > Alerts + /mobile launcher)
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
    if (!r.ok) throw window.LanMapCore.errorFrom(j, r.status);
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

  const core = () => window.LanMapCore;
  const guard = (fn) => async (ev) => { try { await fn(ev); } catch (e) { core().toast(e.message, "err"); } };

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
      const d = await fetchJson("/api/v43/flow-webhooks", { headers: adminHeaders() });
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
              <div style="display:${w.secret ? "flex" : "none"};gap:5px;flex-wrap:wrap">
                <button type="button" class="btn xs v43-wh-copy-url" data-val="${esc(fullUrl)}">📋 ${esc(t("v43WhCopyUrl", "Copy URL"))}</button>
                <button type="button" class="btn xs v43-wh-copy-curl" data-val="${esc(curlCmd)}">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("terminal", 13, false) : ""}${esc(t("v43WhCopyCurl", "Copy cURL"))}</button>
                <button type="button" class="btn xs v43-wh-test" data-fid="${esc(w.flowId)}" data-sec="${esc(w.secret)}">▶ ${esc(t("v43WhTest", "Test"))}</button>
                <button type="button" class="btn xs v43-wh-toggle" data-fid="${esc(w.flowId)}" data-en="${w.webhookEnabled ? "0" : "1"}">${w.webhookEnabled ? "⏸" : "▶"}</button>
                <button type="button" class="btn xs v43-wh-rotate" data-fid="${esc(w.flowId)}" title="${esc(t("v43WhRotate", "Rotate Secret"))}">🔑</button>
                <button type="button" class="btn xs danger v43-wh-del" data-fid="${esc(w.flowId)}" title="${esc(t("v24DelBtn", "Delete"))}">🗑</button>
              </div>
            </div>
            <div style="font-family:ui-monospace,Consolas,monospace;font-size:11px;color:var(--muted);word-break:break-all">
              POST ${esc(fullUrl)} · <span style="color:var(--accent)">X-Webhook-Secret:</span> ${esc((w.secret || "").slice(0, 8))}••••••••
            </div>
          </div>`;
      }).join("") || `<div class="hint">${esc(t("v43WhEmpty", "Create a Visual Flow above to generate its inbound webhook trigger URL."))}</div>`;

      const removed = (d.removed || []).map((w) => `
        <div style="display:flex;align-items:center;gap:8px;margin-bottom:6px;font-size:12px"><span class="hint">${esc(w.flowName)}</span>
          <button type="button" class="btn xs v43-wh-toggle" data-fid="${esc(w.flowId)}" data-en="1">＋ ${esc(t("v43WhRestore", "Create webhook"))}</button></div>`).join("");
      const logRows = (d.log || []).slice(0, 6).map((l) => `
        <div style="display:flex;justify-content:space-between;gap:8px;padding:3px 0;border-bottom:1px solid var(--border);font-size:11px">
          <span><b>${esc(l.flowName)}</b> · <span class="hint">${esc(l.event)} (${esc(l.sourceIp || "local")})</span>${l.dryRun ? ` <span class="badge">${esc(t("v45DryRunBtn", "Dry-Run"))}</span>` : ""}</span>
          <span class="hint">${esc(core().serverText("v43WhSteps", "Steps: {n}", { n: l.steps }))} · ${esc((window.LanMapI18n?.formatTs?.(l.ts, { seconds: true }) ?? (l.ts || "").replace("T", " ").slice(0, 19)))}</span>
        </div>`).join("");

      card.innerHTML = `
        <div class="settings-card-head" style="margin-bottom:6px">
          <h3>🪝 ${esc(t("v43WhTitle", "Inbound Flow Webhooks & Event Trigger Bus"))}</h3>
          <button type="button" class="btn xs" id="v43-wh-ref">↻</button>
        </div>
        <div class="hint" style="font-size:11.5px;margin-bottom:8px">${esc(t("v43WhSub", "Trigger Z9 Control Center Visual Flows automatically from Home Assistant, UPS NUT, Grafana Alerts, Zabbix, or Uptime Kuma using per-flow secret tokens."))}</div>
        ${removed && !(d.webhooks || []).length ? "" : rows}${removed}
        <div id="v43-wh-msg" class="hint" style="font-size:11.5px;margin:4px 0"></div>
        ${logRows ? `<div style="margin-top:8px"><div class="hint" style="font-weight:700;margin-bottom:4px">📜 ${esc(t("v43WhRecent", "Recent Inbound Triggers"))}</div>${logRows}</div>` : ""}
      `;
      card.querySelector("#v43-wh-ref")?.addEventListener("click", renderFlowWebhooksCard);
      card.querySelectorAll(".v43-wh-copy-url,.v43-wh-copy-curl").forEach((b) => b.addEventListener("click", () => copyText(b.dataset.val, b)));
      card.querySelectorAll(".v43-wh-rotate").forEach((b) => b.addEventListener("click", guard(async () => {
        await fetchJson("/api/v43/flow-webhooks/rotate", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ flowId: b.dataset.fid }) });
        renderFlowWebhooksCard();
      })));
      card.querySelectorAll(".v43-wh-toggle").forEach((b) => b.addEventListener("click", guard(async () => {
        await fetchJson("/api/v43/flow-webhooks/toggle", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ flowId: b.dataset.fid, enabled: b.dataset.en === "1" }) });
        renderFlowWebhooksCard();
      })));
      card.querySelectorAll(".v43-wh-del").forEach((b) => b.addEventListener("click", guard(async () => {
        if (!(await window.LanMapUI.confirm(t("v43WhDelConfirm", "Remove this inbound webhook trigger? (The Visual Flow itself is kept.)"), { danger: true }))) return;
        await fetchJson("/api/v43/flow-webhooks/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ flowId: b.dataset.fid }) });
        renderFlowWebhooksCard();
      })));
      card.querySelectorAll(".v43-wh-test").forEach((b) => b.addEventListener("click", async () => {
        const msg = card.querySelector("#v43-wh-msg");
        try {
          const r = await fetchJson(`/api/v41/flows/webhook/${encodeURIComponent(b.dataset.fid)}`, {
            method: "POST",
            headers: { "Content-Type": "application/json", "X-Webhook-Secret": b.dataset.sec },
            body: JSON.stringify({ source: "ui-test", event: "dry-run-test", dryRun: true }),
          });
          await renderFlowWebhooksCard();  // draws the message line again too
          const line = document.getElementById("v43-wh-msg");
          if (line) line.textContent = `✓ ${r.flowName}: ${core().serverText("v43WhSteps", "Steps: {n}", { n: (r.trace || []).length })}`;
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
        <div class="hint" style="font-size:11.5px;color:var(--danger-text,#f87171)">⚠ ${esc(trMsg(err?.message || ""))}</div>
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
      const d = await fetchJson("/api/v43/secrets/config", { headers: adminHeaders() });
      card.innerHTML = `
        <div class="settings-card-head">
          <h2>🔐 ${esc(t("v43SecTitle", "External Secrets Bridge"))}</h2>
          <span class="badge">${d.activeRefCount || 0} ${esc(t("v43SecRefs", "refs"))}</span>
        </div>
        <div class="hint" style="margin-bottom:8px">${esc(t("v43SecSub", "Reference secrets dynamically via ${ENV:VAR}, ${VAULT:path#key}, ${BW:item#field}, or ${OP:op://vault/item/field} so plaintext tokens never sit in settings.json."))}</div>
        <div style="display:grid;gap:8px;font-size:12px">
          <label style="display:flex;align-items:center;gap:8px"><input type="checkbox" id="v43-sec-env" ${d.envEnabled ? "checked" : ""} /> <b>ENV</b> <input id="v43-sec-prefix" type="text" value="${esc(d.envPrefix ?? "LANNOC_")}" placeholder="LANNOC_" style="width:120px;padding:3px 6px;font-size:11.5px" /> <span class="hint">${(d.matchingEnvVars || []).length} ${esc(t("v43SecVarsFound", "vars"))}</span></label>
          <label style="display:flex;align-items:center;gap:8px"><input type="checkbox" id="v43-sec-vault" ${d.vaultEnabled ? "checked" : ""} /> <b>HashiCorp Vault</b> ${d.hasVaultToken ? `<span class="badge" style="color:#22c55e;border-color:#22c55e">${esc(t("v61Saved", "Saved"))}</span>` : ""}</label>
          <div style="display:grid;grid-template-columns:1fr 90px 100px;gap:6px">
            <input id="v43-sec-vurl" type="text" value="${esc(d.vaultUrl || "")}" placeholder="https://vault.lan:8200" style="padding:4px 7px;font-size:11.5px" />
            <input id="v43-sec-vmount" type="text" value="${esc(d.vaultMount || "secret")}" placeholder="secret" style="padding:4px 7px;font-size:11.5px" />
            <input id="v43-sec-vns" type="text" value="${esc(d.vaultNamespace || "")}" placeholder="namespace" style="padding:4px 7px;font-size:11.5px" />
          </div>
          <input id="v43-sec-vtok" type="password" placeholder="${d.hasVaultToken ? "•••••••• · " + esc(t("v43SecTokSavedPh", "saved, leave empty to keep it")) : "hvs.•••••••• / VAULT_TOKEN"}" style="padding:4px 7px;font-size:11.5px" />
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
          if (msg) msg.textContent = r.ok ? `✓ [${r.provider}] ${core().serverText("v43SecTestOk", "{masked} (characters: {n})", { masked: r.masked, n: r.length })}`
            : `⚠ ${r.error_key ? core().serverText(r.error_key, r.error, r.error_params || {}) : trMsg(r.error)}`;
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
          🏢 ${esc(r.fromFloor || r.fromLabel)} → ${esc(r.toFloor || "")}: <b>${esc(r.toLabel)}</b> ↗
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
              ${r.auto ? `<span class="badge">${esc(t("autoWord", "Auto"))}</span>` : ""}
              <div class="hint" style="font-size:11px">${esc(r.fromLabel)} (${esc(r.fromFloor || "–")}) ⇄ ${esc(r.toLabel)} (${esc(r.toFloor || "–")}) · ${esc(r.medium)} ${esc(r.speed)}</div>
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
            <input id="v43-r-med" type="text" placeholder="10G SFP+ Fiber" style="padding:5px" />
            <div style="display:flex;gap:6px">
              <input id="v43-r-spd" type="text" placeholder="10 Gbps" style="flex:1;padding:5px" />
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
                fromFloor: body.querySelector("#v43-r-ff")?.value || "",
                toFloor: body.querySelector("#v43-r-tf")?.value || "",
                medium: body.querySelector("#v43-r-med")?.value || "",
                speed: body.querySelector("#v43-r-spd")?.value || "",
              }),
            });
            refresh();
            renderMapRiserStrip();
          } catch (e) { if (msg) msg.textContent = `⚠ ${trMsg(e.message)}`; }
        });
        body.querySelectorAll(".v43-r-del").forEach((b) => b.addEventListener("click", guard(async () => {
          await fetchJson("/api/v43/risers/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id }) });
          refresh();
          renderMapRiserStrip();
        })));
        body.querySelectorAll(".v43-r-go").forEach((b) => b.addEventListener("click", () => {
          m.remove();
          jumpToFloorNode(b.dataset.floor, b.dataset.nid);
        }));
      } catch (e) { body.innerHTML = `<div class="hint">⚠ ${esc(trMsg(e.message))}</div>`; }
    };
    refresh();
  }

  // ── 4. Mobile page and browser alerts (Settings > Alerts/Backups)
  // The text of an alert, in the user's language: {titleKey, messageKey, params} next to the English text.
  function alertText(ev) {
    const say = (key, english) => (key ? core().serverText(key, english, ev.params || {}) : english || "");
    return { title: say(ev.titleKey, ev.title), message: say(ev.messageKey, ev.message) };
  }

  // Browser alerts work while a Z9 page is open: the page looks for new alerts and shows them.
  const ALERTS_ON = "z9_browser_alerts", ALERTS_SEEN = "z9_browser_alerts_seen";
  let alertTimer = null;
  async function showNewAlerts() {
    if (!("Notification" in window) || Notification.permission !== "granted" || localStorage.getItem(ALERTS_ON) !== "1") return;
    try {
      const inbox = (await fetchJson("/api/v43/push/config", { headers: adminHeaders() })).inbox || [];
      const seen = localStorage.getItem(ALERTS_SEEN);
      if (inbox.length) localStorage.setItem(ALERTS_SEEN, inbox[0].id);
      if (seen === null) return;  // the first look: what is there already is not new
      const at = inbox.findIndex((ev) => ev.id === seen);
      inbox.slice(0, at < 0 ? 5 : at).reverse().forEach((ev) => {
        const txt = alertText(ev);
        new Notification(txt.title, { body: txt.message, tag: ev.id, icon: "/svg/z9-logo.svg" });
      });
    } catch (_) {}
  }
  function watchAlerts() {
    if (alertTimer) return;
    alertTimer = setInterval(showNewAlerts, 30000);
    showNewAlerts();
  }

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
          <h2>📱 ${esc(t("v43PushTitle", "Mobile page & browser alerts"))}</h2>
          <a href="/mobile" target="_blank" rel="noopener" class="btn xs">📱 ${esc(t("v43OpenMobile", "Open /mobile"))} ↗</a>
        </div>
        <div class="hint" style="margin-bottom:8px">${esc(t("v43PushSub", "Add the mobile page to your phone's home screen: Wake-on-LAN, flows and alerts. Browser alerts appear while a Z9 page is open."))}</div>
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
        if (!("Notification" in window)) { if (msg) msg.textContent = t("v43NoNotif", "This browser cannot show notifications here. They need an HTTPS address."); return; }
        const perm = await Notification.requestPermission();
        if (perm === "granted") {
          localStorage.setItem(ALERTS_ON, "1");
          watchAlerts();
          if (msg) msg.textContent = "✓ " + t("v43PushPermOk", "Browser alerts are on while Z9 is open");
        } else if (msg) {
          msg.textContent = t("v43NotifDenied", "The browser blocks notifications from this page. Allow them in its site settings.");
        }
      });
      card.querySelector("#v43-p-test")?.addEventListener("click", async () => {
        const msg = card.querySelector("#v43-p-msg");
        try {
          await fetchJson("/api/v43/push/test", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ title: "Z9 Control Center", message: t("v69MobTestMsg", "Test alert from the mobile view.") }) });
          showNewAlerts();
          if (msg) msg.textContent = "✓ " + t("v43PushTestSent", "Test alert sent");
        } catch (e) { if (msg) msg.textContent = `⚠ ${trMsg(e.message)}`; }
      });
    } catch (_) {}
  }

  function openMobileQuickActions() {
    window.open("/mobile", "_blank", "noopener");
  }

  // ── 5. Unified Report Center inside Settings > Alerts, Backups & Reports ─
  function mountUnifiedReportCenter() {
    // Replaced by the report library in the same card (lannoc-msp.js), which has every report plus schedules.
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
        badge.title = `Z9 Control Center v${ver} (${branch}${sha ? ` @ ${sha}` : ""})`;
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
    watchAlerts();
    document.getElementById("tab-settings")?.addEventListener("click", () => setTimeout(() => { renderSecretsCard(); renderPushCard(); mountUnifiedReportCenter(); }, 120));
    document.getElementById("tab-map")?.addEventListener("click", () => setTimeout(renderMapRiserStrip, 120));
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();;

/* ═══ formerly lannoc-v50.js ═══ */
/* Z9 Control Center v5.0 — Phase 9 UI:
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
    if (!r.ok) throw window.LanMapCore.errorFrom(j, r.status);
    return j || {};
  }

  const core = () => window.LanMapCore;
  const ask = async (msg) => (window.LanMapUI?.confirm ? window.LanMapUI.confirm(msg, { danger: true }) : window.confirm(msg));
  const askDelete = (name) => ask(core().t("askDelete", "Delete “{name}”?", { name }));
  // Runs a button's work and tells the user when it failed.
  const onClick = (el, fn) => el?.addEventListener("click", async (ev) => {
    try { await fn(ev); } catch (e) { core().toast(e.message, "err"); }
  });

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
            <span><b>${esc(a.flowName)}</b>: ${esc(a.prompt)} <span class="hint">${esc(a.createdAt || "")}</span></span>
            <div style="display:flex;gap:4px">
              <button type="button" class="btn xs primary v50-apr-btn" data-id="${esc(a.id)}" data-dec="approve">✓ ${esc(t("v50ApprYes", "Approve"))}</button>
              <button type="button" class="btn xs v50-apr-btn" data-id="${esc(a.id)}" data-dec="deny">✕ ${esc(t("v83PpDecline", "Decline"))}</button>
            </div>
          </div>
        `).join("");
        box.querySelectorAll(".v50-apr-btn").forEach((b) => onClick(b, async () => {
          box.querySelectorAll("button").forEach((x) => { x.disabled = true; });  // the rest of the flow can take a while
          try {
            const r2 = await fetchJson("/api/v50/approvals/decide", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id, decision: b.dataset.dec }) });
            const bad = (r2.resumed?.trace || []).filter((x) => x.branch === "fail").map((x) => `${x.label}: ${x.detail}`);
            if (r2.resumed?.ok === false || bad.length) core().toast(r2.resumed.error || bad.join(" · "), "warn");
          } finally { loadApprovals(); }
        }));
      } catch (e) { box.innerHTML = `<span class="hint">✕ ${esc(e.message)}</span>`; }
    };

    const loadSched = async () => {
      try {
        const c = await fetchJson("/api/v50/scheduler/status");
        card.querySelector("#v50-sc-en").checked = !!c.enabled;
        card.querySelector("#v50-sc-int").value = String(c.intervalSec || 60);
        card.querySelector("#v50-sc-max").value = String(c.maxRunsPerHour || 3);
        card.querySelector("#v50-sc-cool").value = String(c.cooldownSec || 300);
        card.querySelector("#v50-sc-status").textContent = core().t("v50SchedState", "Checks: {ticks} · Flows started: {runs}", { ticks: c.state?.ticks || 0, runs: c.state?.autoRuns || 0 })
          + (c.state?.lastError ? ` · ⚠️ ${c.state.lastError}` : "");
      } catch (e) { card.querySelector("#v50-sc-status").textContent = `✕ ${e.message}`; }
      loadApprovals();
    };
    loadSched();

    onClick(card.querySelector("#v50-sc-save"), async () => {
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
    onClick(card.querySelector("#v50-sc-eval"), async () => {
      const r = await fetchJson("/api/v50/scheduler/evaluate", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ dryRun: true }) });
      const names = (r.triggered || []).map((x) => x.flowName).join(", ");
      card.querySelector("#v50-sc-status").textContent = (names ? core().t("v50SchedMatched", "Would start now: {names}", { names }) : t("v50SchedNone", "No flow would start now"))
        + ((r.errors || []).length ? ` · ⚠️ ${r.errors.join("; ")}` : "");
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
        <h3>🔷 ${esc(t("v50JsmTitle", "JSM Assets comparison"))}</h3>
        <button type="button" class="btn xs" id="v50-jsm-test">🔌 ${esc(t("v48TestConn", "Test Connection"))}</button>
      </div>
      <p class="hint" style="margin:0 0 8px">${esc(t("v50JsmDesc", "Shows which devices on the map are missing from JSM Assets, and the other way round. Nothing is changed in either place."))}</p>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px">
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px"><span>API Base URL</span><input id="v50-jsm-url" type="text" placeholder="https://api.atlassian.com" /></label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px"><span>Workspace ID</span><input id="v50-jsm-ws" type="text" placeholder="xxxxxxxx-xxxx-xxxx" /></label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px"><span>Object Schema ID</span><input id="v50-jsm-sch" type="text" placeholder="1" /></label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px"><span>Atlassian Email</span><input id="v50-jsm-email" type="text" placeholder="noc@company.com" /></label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px"><span>API Token</span><input id="v50-jsm-tok" type="password" placeholder="••••••••" /></label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px"><span>Object Type ID (opt)</span><input id="v50-jsm-ot" type="text" placeholder="12" /></label>
      </div>
      <div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:8px;font-size:11.5px">
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v50-jsm-en" /> ${esc(t("v48Enabled", "Enabled"))}</label>
      </div>
      <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap">
        <button type="button" class="btn xs primary" id="v50-jsm-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        <button type="button" class="btn xs" id="v50-jsm-sync">🔄 ${esc(t("v40DnsCheckBtn", "Compare"))}</button>
        <span class="hint" id="v50-jsm-status" style="font-size:11px"></span>
      </div>
      <div class="hint" id="v50-jsm-result" style="font-size:11.5px;margin-top:6px;max-height:180px;overflow:auto"></div>
    `;
    grid.appendChild(card);

    fetchJson("/api/v50/jsm-assets/config", { headers: adminHeaders() }).then((c) => {
      card.querySelector("#v50-jsm-en").checked = !!c.enabled;
      card.querySelector("#v50-jsm-url").value = c.baseUrl || "https://api.atlassian.com";
      card.querySelector("#v50-jsm-ws").value = c.workspaceId || "";
      card.querySelector("#v50-jsm-sch").value = c.schemaId || "1";
      card.querySelector("#v50-jsm-ot").value = c.objectTypeId || "";
      card.querySelector("#v50-jsm-email").value = c.email || "";
      card.querySelector("#v50-jsm-tok").placeholder = c.apiTokenMasked || "API Token";
    }).catch((e) => { card.querySelector("#v50-jsm-status").textContent = `✕ ${e.message}`; });

    onClick(card.querySelector("#v50-jsm-save"), async () => {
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
        }),
      });
      card.querySelector("#v50-jsm-status").textContent = t("v48SavedOk", "Saved ✓");
    });
    card.querySelector("#v50-jsm-test")?.addEventListener("click", async () => {
      const st = card.querySelector("#v50-jsm-status");
      try { const r = await fetchJson("/api/v50/jsm-assets/test", { method: "POST", headers: adminHeaders(), body: "{}" }); st.textContent = `✓ ${(r.schemas || []).map((s) => `${s.id}: ${s.name}`).join(" · ") || r.schemaCount}`; }
      catch (e) { st.textContent = `✕ ${e.message}`; }
    });
    card.querySelector("#v50-jsm-sync")?.addEventListener("click", async () => {
      const st = card.querySelector("#v50-jsm-status");
      const out = card.querySelector("#v50-jsm-result");
      st.textContent = t("v24Loading", "Loading…");
      out.textContent = "";
      try {
        const r = await fetchJson("/api/v50/jsm-assets/sync", { method: "POST", headers: adminHeaders(), body: "{}" });
        const list = (title, names, count) => (count ? `<div style="margin-top:4px"><b>${esc(title)} (${count}):</b> ${names.map(esc).join(", ")}${count > names.length ? " …" : ""}</div>` : "");
        st.textContent = `✓ ${t("v49CmdbBoth", "In both")}: ${r.matchCount}`;
        out.innerHTML = list(t("v49CmdbOnlyMap", "Only on the map"), r.onlyOnMap || [], r.onlyOnMapCount)
          + list(t("v49CmdbOnlyThere", "Only in {system}").replace("{system}", "JSM Assets"), r.onlyThere || [], r.onlyThereCount);
      } catch (e) { st.textContent = `✕ ${e.message}`; }
    });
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
        <h3>🏢 ${esc(t("v50WsTitle", "List of client networks"))}</h3>
        <button type="button" class="btn xs primary" id="v50-ws-add">＋ ${esc(t("addBtn", "Add"))}</button>
      </div>
      <p class="hint" style="margin:0 0 8px">${esc(t("v50WsDesc", "The networks you look after and their IT Glue organization IDs. This is only a list: the map, devices and settings are the same for all of them."))}</p>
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
            <h3>🏢 ${esc(isEdit ? t("v50WsRename", "Rename") : t("addBtn", "Add"))}</h3>
            <button type="button" class="btn xs" id="v50-wm-x">✕</button>
          </div>
          <div style="padding:14px;display:flex;flex-direction:column;gap:10px">
            <label style="display:flex;flex-direction:column;gap:4px;font-size:12px">
              <span style="font-weight:600">${esc(t("v50WsPrompt", "Client / Workspace name:"))}</span>
              <input id="v50-wm-name" type="text" value="${esc(existing?.dispName || "")}" placeholder="${esc(t("v50WsPrimaryNet", "Primary Network"))}" style="width:100%;padding:7px 10px;background:var(--surface);color:var(--text);border:1px solid var(--border);border-radius:7px" />
            </label>
            <label style="display:flex;flex-direction:column;gap:4px;font-size:12px">
              <span style="font-weight:600">IT Glue Org ID <span class="hint">(${esc(t("optionalLabel", "optional"))})</span></span>
              <input id="v50-wm-itg" type="text" value="${esc(existing?.itglueOrgId || "")}" placeholder="123456" style="width:100%;padding:7px 10px;background:var(--surface);color:var(--text);border:1px solid var(--border);border-radius:7px" />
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
        try {
          await fetchJson("/api/v50/workspaces", { method: "POST", headers: adminHeaders(), body: JSON.stringify(isEdit ? { renameId: existing.id, newName: name, itglueOrgId } : { name, itglueOrgId }) });
          close();
          loadWs();
        } catch (e) { core().toast(e.message, "err"); }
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
          <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:5px 8px;border:1px solid var(--border);border-radius:7px">
            <span><b>${esc(dispName)}</b> <span class="hint">(${esc(dispId)}${w.itglueOrgId ? ` · ITG:${esc(w.itglueOrgId)}` : ""})</span></span>
            <div style="display:flex;gap:4px;align-items:center">
              <button type="button" class="btn xs v50-ws-ren" data-id="${esc(w.id)}" data-name="${esc(dispName)}" data-itg="${esc(w.itglueOrgId || "")}" title="${esc(t("v50WsRename", "Rename"))}">✏️</button>
              ${w.id !== "default" ? `<button type="button" class="btn xs v50-ws-del" data-id="${esc(w.id)}" data-name="${esc(dispName)}">✕</button>` : ""}
            </div>
          </div>`;
        }).join("");
        list.querySelectorAll(".v50-ws-ren").forEach((b) => b.addEventListener("click", () => {
          openWorkspaceModal({ id: b.dataset.id, dispName: b.dataset.name || "", itglueOrgId: b.dataset.itg || "" });
        }));
        list.querySelectorAll(".v50-ws-del").forEach((b) => onClick(b, async () => {
          if (!(await askDelete(b.dataset.name))) return;
          await fetchJson("/api/v50/workspaces", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ deleteId: b.dataset.id }) });
          loadWs();
        }));
      } catch (e) { list.innerHTML = `<span class="hint">✕ ${esc(e.message)}</span>`; }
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
          .filter((n) => !q || `${n.label || ""} ${window.LanMapCore.nodeIp(n)} ${n.type || ""}`.toLowerCase().includes(q))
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

  const FIELD = "padding:4px 8px;font-size:11.5px;background:var(--surface);color:var(--text);border:1px solid var(--border);border-radius:7px";

  async function mountQuarantineCard() {
    const card = ensureCard("audit-grid", "v50-quarantine-card");
    if (!card) return;
    let items = [], problem = "";
    try { items = (await fetchJson("/api/v50/quarantine")).quarantined || []; } catch (e) { problem = e.message; }
    const when = (ts) => window.LanMapI18n?.formatTs?.(ts) || ts || "";
    const rows = items.map((q) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:4px 0;border-bottom:1px solid var(--border);font-size:11.5px">
        <span><b>${esc(q.ip || q.mac)}</b> <span class="hint">${esc([q.reason, when(q.createdAt)].filter(Boolean).join(" · "))}</span></span>
        <button type="button" class="btn xs v50-q-rel" data-t="${esc(q.ip || q.mac)}">${esc(t("v50QuarRelease", "Remove"))}</button>
      </div>
    `).join("");
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>${core().ico("shield", 15)} ${esc(t("v50QuarTitle", "Quarantine list"))} <span class="badge">${items.length}</span></h3>
      </div>
      <p class="hint" style="margin:0 0 6px;font-size:11.5px">${esc(t("v50QuarHint", "Devices to keep an eye on. This is only a list: Z9 does not block them on the router or the switch yet."))}</p>
      <form id="v50-q-form" style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:6px">
        <input name="target" type="text" required placeholder="${esc(t("v50QuarTarget", "IP or MAC address"))}" aria-label="${esc(t("v50QuarTarget", "IP or MAC address"))}" style="flex:1;min-width:130px;${FIELD}" />
        <input name="reason" type="text" maxlength="160" placeholder="${esc(t("v68LogReason", "Reason"))}" aria-label="${esc(t("v68LogReason", "Reason"))}" style="flex:1;min-width:130px;${FIELD}" />
        <button type="submit" class="btn xs primary">＋ ${esc(t("v50QuarAdd", "Add to the list"))}</button>
      </form>
      <div style="max-height:140px;overflow:auto">${problem ? `<div class="hint">✕ ${esc(problem)}</div>` : (rows || `<div class="hint">${esc(t("v50QuarEmpty", "The list is empty."))}</div>`)}</div>
    `;
    const send = async (body) => {
      try {
        await fetchJson("/api/v50/quarantine", { method: "POST", headers: adminHeaders(), body: JSON.stringify(body) });
        mountQuarantineCard();
      } catch (e) { core().toast(e.message, "err"); }
    };
    card.querySelector("#v50-q-form").addEventListener("submit", (ev) => {
      ev.preventDefault();
      send(Object.fromEntries(new FormData(ev.target)));
    });
    card.querySelectorAll(".v50-q-rel").forEach((b) => b.addEventListener("click", () => send({ target: b.dataset.t, release: true })));
  }

  async function mountSyslogRulesCard() {
    const card = ensureCard("audit-grid", "v50-syslog-rules-card");
    if (!card) return;
    let d = {}, flows = [], problem = "";
    try {
      [d, flows] = await Promise.all([fetchJson("/api/v50/syslog-rules"), fetchJson("/api/v41/flows").then((r) => r.flows || [])]);
    } catch (e) { problem = e.message; }
    const rules = d.rules || [];
    const flowName = (id) => flows.find((f) => f.id === id)?.name || id;
    const when = (ts) => window.LanMapI18n?.formatTs?.(ts) || ts || "";
    const ticket = t("v41BlkTicket", "Create Ticket");
    const rows = rules.map((r) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:4px 0;border-bottom:1px solid var(--border);font-size:11.5px">
        <label style="min-width:0;display:inline-flex;gap:6px;align-items:flex-start"><input type="checkbox" class="v50-sr-on" data-id="${esc(r.id)}" ${r.enabled === false ? "" : "checked"} />
          <span><b>${esc(r.name)}</b> <code style="font-size:10.5px;overflow-wrap:anywhere">${esc(r.pattern)}</code> → <span class="badge">${esc(r.action === "ticket" ? ticket : flowName(r.flowId))}</span>
          ${r.hits?.count ? `<br/><span class="hint">${esc(core().t("v50SrHits", "Matched {count}×, last {time}", { count: r.hits.count, time: when(r.hits.last) }))}</span>` : ""}
          ${r.hits?.error ? `<br/><span class="hint">⚠️ ${esc(r.hits.error)}</span>` : ""}</span></label>
        <button type="button" class="btn xs v50-sr-del" data-id="${esc(r.id)}" data-name="${esc(r.name)}">✕</button>
      </div>
    `).join("");
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>${core().ico("radio", 15)} ${esc(t("v50SyslogRulesTitle", "Syslog / SNMP Trap Flow Trigger Rules"))}</h3>
      </div>
      ${rules.length && d.receiverRunning === false ? `<p class="hint" style="margin:0 0 6px;font-size:11.5px">⚠️ ${esc(t("v50SrStopped", "The syslog and SNMP trap receivers are off, so no rule can run."))}</p>` : ""}
      <form id="v50-sr-form" style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:6px">
        <input name="name" type="text" maxlength="60" placeholder="${esc(t("v74AppsColName", "Name"))}" aria-label="${esc(t("v74AppsColName", "Name"))}" style="flex:1;min-width:110px;${FIELD}" />
        <input name="pattern" type="text" required maxlength="160" placeholder="${esc(t("v50SrPattern", "Search text (regex)"))}: LINK-3-UPDOWN" aria-label="${esc(t("v50SrPattern", "Search text (regex)"))}" style="flex:2;min-width:150px;${FIELD}" />
        <select name="flowId" style="${FIELD};max-width:190px"><option value="">${esc(ticket)}</option>${flows.map((f) => `<option value="${esc(f.id)}">⚡ ${esc(f.name)}</option>`).join("")}</select>
        <button type="submit" class="btn xs primary">＋ ${esc(t("addBtn", "Add"))}</button>
      </form>
      <div style="max-height:180px;overflow:auto">${problem ? `<div class="hint">✕ ${esc(problem)}</div>` : (rows || `<div class="hint">${esc(t("v50SyslogRulesEmpty", "Add regex rules to auto-trigger Visual Flows or open tickets from Syslog / SNMP traps."))}</div>`)}</div>
    `;
    const send = async (body) => {
      try {
        await fetchJson("/api/v50/syslog-rules", { method: "POST", headers: adminHeaders(), body: JSON.stringify(body) });
      } catch (e) { core().toast(e.message, "err"); return; }
      mountSyslogRulesCard();
    };
    card.querySelector("#v50-sr-form").addEventListener("submit", (ev) => {
      ev.preventDefault();
      const f = Object.fromEntries(new FormData(ev.target));
      send({ ...f, action: f.flowId ? "flow" : "ticket" });
    });
    card.querySelectorAll(".v50-sr-on").forEach((c) => c.addEventListener("change", () => {
      const { hits, ...rule } = rules.find((r) => r.id === c.dataset.id);
      send({ ...rule, enabled: c.checked });
    }));
    card.querySelectorAll(".v50-sr-del").forEach((b) => b.addEventListener("click", async () => {
      if (await askDelete(b.dataset.name)) send({ deleteId: b.dataset.id });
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
      body.textContent = t("v24Loading", "Loading…");
      try {
        const d = await fetchJson("/api/v50/dr-drill", { method: "POST", headers: adminHeaders(), body: "{}" });
        const col = d.ok ? "#22c55e" : "#f59e0b";
        body.innerHTML = `
          <div style="margin-bottom:6px"><span class="badge" style="color:${col};border-color:${col};font-weight:700">${esc(d.grade)} (${d.score}%)</span> <span class="hint">${esc(window.LanMapI18n?.formatTs?.(d.checkedAt) || d.checkedAt)}</span></div>
          ${(d.checks || []).map((c) => `<div style="padding:3px 0;border-bottom:1px solid var(--border);font-size:11px"><b style="color:${c.ok ? "#22c55e" : "#ef4444"}">${c.ok ? "✓" : "✕"}</b> <b>${esc(core().serverText(c.nameKey, c.name))}</b>: <span class="hint">${esc(core().serverText(c.detailKey, c.detail, c.detailParams))}</span></div>`).join("")}
        `;
      } catch (e) { body.textContent = `✕ ${e.message}`; }
    });
  }

  // ── 7. Hardware Lifecycle & 3-Year Replacement Forecast (Stats) ──────────

  async function mountTcoCard() {
    const card = ensureCard("stats-grid", "v50-tco-card");
    if (!card) return;
    let d = { total3YearEur: 0, assetCount: 0, byYear: [], items: [] };
    try { d = await fetchJson("/api/v50/tco-forecast"); } catch (_) { return; }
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
        <span class="badge" style="color:#38bdf8">€${d.total3YearEur}</span>
      </div>
      <div style="display:flex;gap:10px;margin-bottom:8px">${bars}</div>
      <div class="hint" style="font-size:11px">${d.assetCount ? esc(core().t("v50TcoCount", "Devices with a cost or a warranty date: {count}", { count: d.assetCount }))
        + (d.undatedCount ? ` · ${esc(core().t("v50TcoUndated", "Without a warranty date, so not in any year: {count} (€{eur})", { count: d.undatedCount, eur: d.undatedEur }))}` : "") : esc(t("v50TcoEmpty", "Add hardware costs & warranty dates in MSP Asset Register to populate 3-year budget."))}</div>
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
        return `<span class="v50-iso-chip ${up ? "up" : "down"}" title="${esc(window.LanMapCore.nodeIp(n) || n.id || "")}">${up ? "●" : "✕"} ${esc(n.label || n.id)}</span>`;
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
              ${isPrinting ? `<button type="button" class="btn xs v50-pr-act" data-act="pause" title="${esc(t("v50PrusaPauseTip", "Pause running job (can be resumed later)"))}">⏸ ${esc(t("v50PrusaPause", "Pause"))}</button>` : ""}
              ${isPaused ? `<button type="button" class="btn xs primary v50-pr-act" data-act="resume" title="${esc(t("v50PrusaResumeTip", "Resume paused job"))}">▶ ${esc(t("v50PrusaResume", "Resume"))}</button>` : ""}
              <button type="button" class="btn xs v50-pr-act" data-act="stop" style="border-color:#ef4444;color:#ef4444" title="${esc(t("v50PrusaStopTip", "Stop job permanently (cannot be resumed)"))}">⏹ ${esc(t("v50PrusaStop", "Stop"))}</button>
              <span class="hint" id="v50-pr-msg" style="font-size:11px"></span>
            </div>
          ` : ""}
        ` : `<div class="hint" style="font-size:11.5px">${esc(d.host)} · ${esc(t("v50PrusaIdle", "No active print job."))}</div>`}
        <div id="v50-prusa-files-drawer" style="display:none;margin-top:8px;padding-top:8px;border-top:1px solid var(--border)"></div>
      ` : `<div class="hint" style="color:#ef4444;font-size:11.5px">✕ ${esc(d.error || "")}</div>`}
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
        dr.innerHTML = `<div class="hint" style="font-size:11px">${esc(t("v24Loading", "Loading…"))}</div>`;
        const stRes = await fetchJson("/api/v50/prusa/storage").catch((e) => ({ error: e.message }));
        const storages = stRes.storage_list || [];
        if (storages.length && !storages.some((s) => (s.path || "").replace(/^\/+|\/+$/g, "") === curStorage)) {
          curStorage = (storages[0].path || "usb").replace(/^\/+|\/+$/g, "") || "usb";
        }
        const fRes = await fetchJson(`/api/v50/prusa/files?storage=${encodeURIComponent(curStorage)}&path=${encodeURIComponent(curPath)}`).catch((e) => ({ error: e.message }));
        const items = fRes.children || [];
        const fmtB = (b) => b > 1073741824 ? `${(b / 1073741824).toFixed(1)} GB` : (b > 1048576 ? `${(b / 1048576).toFixed(1)} MB` : `${Math.round((b || 0) / 1024)} KB`);
        dr.innerHTML = `
          <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin-bottom:6px">
            <select id="v50-pr-stor" style="padding:2px 6px;font-size:11px">
              ${(storages.length ? storages : [{ path: "/usb", name: "USB" }]).map((s) => {
                const sid = (s.path || "usb").replace(/^\/+|\/+$/g, "") || "usb";
                const freeTxt = s.free_space != null ? ` (${core().t("v50PrusaFree", "{size} free", { size: fmtB(s.free_space) })})` : "";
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
            }).join("") : `<div class="hint">${esc(fRes.error ? core().serverText(fRes.error_key, fRes.error, fRes.error_params) : t("v50PrusaNoFiles", "No files in this folder."))}</div>`}
          </div>
        `;
        dr.querySelector("#v50-pr-stor")?.addEventListener("change", (e) => { curStorage = e.target.value; curPath = ""; renderDrawer(); });
        dr.querySelector("#v50-pr-up")?.addEventListener("click", () => { curPath = curPath.split("/").slice(0, -1).join("/"); renderDrawer(); });
        dr.querySelectorAll(".v50-pr-dir").forEach((a) => a.addEventListener("click", (e) => { e.preventDefault(); curPath = a.dataset.p; renderDrawer(); }));
        dr.querySelectorAll(".v50-pr-print").forEach((b) => onClick(b, async () => {
          if (!(await ask(core().t("v50PrusaAskStart", "Start printing {name}?", { name: b.dataset.p })))) return;
          await fetchJson("/api/v50/prusa/start-print", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ storage: curStorage, path: b.dataset.p }) });
          setTimeout(mountPrusaStatsCard, 700);
        }));
        dr.querySelector("#v50-pr-upfile")?.addEventListener("change", (e) => {
          const file = e.target.files?.[0];
          if (!file) return;
          const upmsg = dr.querySelector("#v50-pr-upmsg");
          const maxMb = 11;  // the server takes 16 MB, and a file grows by a third on the way
          if (file.size > maxMb * 1048576) {
            if (upmsg) upmsg.textContent = `✕ ${core().t("v50PrusaTooBig", "The file is too large: {max} MB at most.", { max: maxMb })}`;
            return;
          }
          if (upmsg) upmsg.textContent = `⏳ ${file.name}`;
          const fr = new FileReader();
          fr.onload = async () => {
            try {
              const b64 = String(fr.result || "").split(",")[1] || "";
              const targetPath = curPath ? `${curPath}/${file.name}` : file.name;
              await fetchJson("/api/v50/prusa/upload", {
                method: "POST", headers: adminHeaders(),
                body: JSON.stringify({ storage: curStorage, path: targetPath, contentBase64: b64, printAfterUpload: Boolean(dr.querySelector("#v50-pr-pau")?.checked) }),
              });
              core().toast(`✓ ${file.name}`, "ok");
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

/* ═══ formerly lannoc-v53.js ═══ */
/* Z9 Control Center v5.3 — Phase 12 UI:
 * 1. Z9 Control Center Plugin SDK (/data/plugins/) Manager (Settings -> Automation) + Dynamic Plugin Stats Cards (Stats)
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
    if (!r.ok) throw window.LanMapCore.errorFrom(j, r.status);
    return j || {};
  }

  const post = (url, body) => fetchJson(url, { method: "POST", headers: adminHeaders(), body: JSON.stringify(body || {}) });
  // Runs a button's work and shows on the card what went wrong.
  const onClick = (card, el, msgSel, fn) => el?.addEventListener("click", async () => {
    try { await fn(); } catch (e) { const m = card.querySelector(msgSel); if (m) m.textContent = `❌ ${e.message}`; }
  });

  // ── 1. Z9 Control Center Plugin SDK Manager (Settings -> Automation) ────────────────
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
        <h3>🧩 ${esc(t("v53PlugTitle", "Z9 Control Center Plugin SDK (/data/plugins/)"))} <span class="badge">${(d.plugins || []).length}</span></h3>
        <div style="display:flex;gap:6px;flex-wrap:wrap">
          <button type="button" class="btn xs" id="v53-plug-guide">📖 ${esc(t("v53PlugGuideBtn", "SDK Guide & Example"))}</button>
          <button type="button" class="btn xs primary" id="v53-plug-scaffold">✨ ${esc(t("v53PlugScaffoldBtn", "Create Sample Plugin"))}</button>
          <button type="button" class="btn xs" id="v53-plug-reload">🔄 ${esc(t("v53PlugReloadBtn", "Hot-Reload"))}</button>
        </div>
      </div>
      <p class="hint" style="margin-bottom:8px">${esc(t("v53PlugHint", "Drop Python plugins into /data/plugins/*.py to add custom vendor pollers, Stats cards, and Visual Flow Builder blocks (use the 🧩 Plugin SDK Block node in Flows) without modifying core files."))}</p>
      <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;margin-bottom:8px">
        <div class="hint" style="font-size:11px;display:inline-flex;align-items:center;gap:5px;flex-wrap:wrap"><span style="color:var(--accent,#38bdf8);display:inline-flex">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("box", 13, true) : ""}</span><code>${esc(d.pluginsDir || "plugins/")}</code>${fbTxt ? ` · <span style="color:var(--accent,#38bdf8);display:inline-flex">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("zap", 13, true) : ""}</span>${esc(t("v53CapFlowBlock", "Flow Block"))}: ${fbTxt}` : ""}</div>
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
    const PM = "#v53-plug-msg";
    const again = async () => { await refreshPluginSdkCard(card); mountPluginStatsCards(); };
    onClick(card, card.querySelector("#v53-plug-reload"), PM, async () => { await post("/api/v53/plugins/reload"); await again(); });
    onClick(card, card.querySelector("#v53-plug-scaffold"), PM, async () => {
      const r = await post("/api/v53/plugins/scaffold");
      await again();
      const text = r.kept ? t("plKept", "{file} is already there and was not changed.") : t("plCreated", "{file} was created and loaded.");
      card.querySelector(PM).textContent = `✅ ${text.replace("{file}", r.created)}`;
    });
    card.querySelectorAll("[data-plug-tog]").forEach((b) => onClick(card, b, PM, async () => {
      await post("/api/v53/plugins/toggle", { id: b.dataset.plugTog, enabled: b.dataset.plugEn === "1" });
      await again();
    }));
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
    const hasStuff = d.active || (d.locks || []).length > 0;  // old notes stay on the card, not over the map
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
    const lockHtml = (d.locks || []).map((l) => `<div style="font-size:11px;color:#fbbf24">🔒 ${esc(window.LanMapCore.serverText("wrLocked", "{device} is locked by {owner} ({min} min left).", { device: l.nodeLabel, owner: l.owner, min: Math.max(1, Math.round(l.remainingSec / 60)) }))}</div>`).join("");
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
          ${d.active || (d.history || []).length ? `<button type="button" class="btn xs" data-wr-report="md" title="${esc(t("v41BlkPostmortem", "Post-Mortem Report"))}" style="display:inline-flex;align-items:center;gap:4px">${ico("fileText", 12)} Markdown</button>
          <button type="button" class="btn xs" data-wr-report="html" title="${esc(t("v41BlkPostmortem", "Post-Mortem Report"))}" style="display:inline-flex;align-items:center;gap:4px">${ico("printer", 12)} ${esc(t("v61BillPrint", "Print / PDF"))}</button>` : ""}
        </div>
      </div>
      <p class="hint" style="margin-bottom:8px">${esc(t("v53WrHint", "Coordinate active outages across multiple engineers: assign incident ownership, lock switches/routers to prevent simultaneous reboots, and pin live War Room notes directly onto affected Map nodes."))}</p>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:10px">
        <div style="padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--panel2)">
          <div style="font-size:12px;font-weight:700;margin-bottom:6px;display:inline-flex;align-items:center;gap:6px">${ico("lock", 13)} ${esc(t("v53WrLocksHdr", "Device Action Collision Locks (Anti-Double-Reboot)"))}</div>
          <div class="v24-row" style="margin-bottom:6px;gap:6px">
            <select id="v53-wr-lock-node" class="btn xs" style="flex:1">${nodeOpts}</select>
            <input id="v53-wr-lock-act" type="text" value="${esc(t("v53WrDefaultAct", "Reboot / Maintenance"))}" style="width:135px" />
            <button type="button" class="btn xs danger" id="v53-wr-lock-btn" style="display:inline-flex;align-items:center;gap:4px">${ico("lock", 12)} ${esc(t("v53WrLockBtn", "Lock (5m)"))}</button>
          </div>
          <div style="display:flex;flex-direction:column;gap:4px">${locksHtml || `<div class="hint" style="font-size:11px">${esc(t("v53WrNoLocks", "No devices currently locked."))}</div>`}</div>
        </div>
        <div style="padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--panel2)">
          <div style="font-size:12px;font-weight:700;margin-bottom:6px;display:inline-flex;align-items:center;gap:6px">${ico("pin", 13)} ${esc(t("v53WrNotesHdr", "Pinned Map-Node War Room Notes"))}</div>
          <div class="v24-row" style="margin-bottom:6px;gap:6px">
            <select id="v53-wr-note-node" class="btn xs" style="width:140px"><option value="">—</option>${nodeOpts}</select>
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
    const WM = "#v53-wr-msg";
    const incident = (action, more) => async () => {
      await post("/api/v53/warroom/incident", { action, owner: getActor(), ...(more ? more() : {}) });
      await refreshWarRoomCard(card);
    };
    onClick(card, card.querySelector("#v53-wr-open"), WM, incident("open", () => ({ title: card.querySelector("#v53-wr-title")?.value?.trim() || t("wrOutage", "Network outage") })));
    onClick(card, card.querySelector("#v53-wr-claim"), WM, incident("claim"));
    onClick(card, card.querySelector("#v53-wr-resolve"), WM, incident("resolve"));
    const picked = (sel) => { const el = card.querySelector(sel); return { nodeId: el?.value || "", nodeLabel: el?.selectedOptions?.[0]?.dataset?.lbl || el?.value || "" }; };
    onClick(card, card.querySelector("#v53-wr-lock-btn"), WM, async () => {
      await post("/api/v53/warroom/lock", { ...picked("#v53-wr-lock-node"), owner: getActor(), action: card.querySelector("#v53-wr-lock-act")?.value?.trim(), ttlSec: 300 });
      await refreshWarRoomCard(card);
    });
    card.querySelectorAll("[data-wr-unlock]").forEach((b) => onClick(card, b, WM, async () => {
      const unlock = (force) => post("/api/v53/warroom/unlock", { nodeId: b.dataset.wrUnlock, owner: getActor(), force });
      try { await unlock(false); } catch (e) {
        if (e.key !== "wrLocked") throw e;
        const ask = `${e.message} ${t("wrLockAnyway", "Do it anyway?")}`;
        if (!(window.LanMapUI?.confirm ? await window.LanMapUI.confirm(ask, { danger: true }) : window.confirm(ask))) return;
        await unlock(true);
      }
      await refreshWarRoomCard(card);
    }));
    onClick(card, card.querySelector("#v53-wr-note-btn"), WM, async () => {
      await post("/api/v53/warroom/note", { ...picked("#v53-wr-note-node"), author: getActor(), text: card.querySelector("#v53-wr-note-txt")?.value?.trim() || "" });
      await refreshWarRoomCard(card);
    });
    card.querySelectorAll("[data-wr-report]").forEach((b) => {
      b.addEventListener("click", async () => {
        const fmt = b.dataset.wrReport;
        const page = fmt === "html" ? window.open("", "_blank") : null;  // before the wait, or the browser blocks it
        try {
          const r = await fetch(`/api/v63/warroom/postmortem?format=${fmt}`, { headers: adminHeaders() });
          if (!r.ok) throw new Error(`HTTP ${r.status}`);
          const blob = await r.blob();
          if (page) page.location = URL.createObjectURL(blob);
          else window.LanMapCore.saveFile("z9-incident-postmortem.md", blob);
        } catch (e) { page?.close(); if (msg) msg.textContent = e.message; }
      });
    });
    card.querySelectorAll("[data-wr-delnote]").forEach((b) => onClick(card, b, WM, async () => {
      await post("/api/v53/warroom/note/delete", { id: b.dataset.wrDelnote });
      await refreshWarRoomCard(card);
    }));
  }

  // ── 4. Zero-Trust Remote Edge Ring (Settings Card + Conditional Map Viewer) ──
  let _reExpanded = false;
  const RE_COLOR = { wireguard: "#38bdf8", tailscale: "#a78bfa", headscale: "#a78bfa", netbird: "#fb7185", warp: "#fb923c", zerotier: "#facc15" };
  const reDot = (p) => (p.online == null ? "#94a3b8" : p.online ? "#22c55e" : "#ef4444");  // grey: nobody has measured it
  const reFacts = (p) => [p.tunnelIp, p.handshakeSec == null ? "" : `${p.handshakeSec} s`, p.latencyMs == null ? "" : `${p.latencyMs} ms`].filter(Boolean).join(" · ") || "—";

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
    const peerRows = (d.peers || []).map((p) => {
      const col = RE_COLOR[p.provider] || "#38bdf8";
      return `<div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:4px 6px;border:1px solid var(--border);border-radius:6px;font-size:11.5px;margin-bottom:4px">
        <span><b style="color:${reDot(p)}">●</b> <b>${esc(p.name)}</b> <span class="badge" style="font-size:9.5px;border-color:${col};color:${col}">${esc(p.provider)}</span></span>
        <span class="hint">${esc(reFacts(p))} ${!p.auto ? `<button type="button" class="btn xs danger" data-sre-del="${esc(p.id)}" style="padding:1px 5px">✕</button>` : ""}</span>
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
      <label class="chk" style="margin:6px 0 10px"><input type="checkbox" id="v53-sre-en" ${isAct ? "checked" : ""} /><span>${esc(t("v53ReEnable", "Show Remote Edge Ring on Map"))}</span></label>
      <div class="v24-row" style="gap:6px;flex-wrap:wrap;margin-bottom:8px">
        <input id="v53-sre-name" type="text" placeholder="${esc(t("v53ReNamePh", "Peer name"))}" style="flex:1;min-width:110px" />
        <select id="v53-sre-prov" style="width:115px"><option value="wireguard">WireGuard</option><option value="tailscale">Tailscale</option><option value="warp">WARP</option><option value="zerotier">ZeroTier</option></select>
        <input id="v53-sre-ip" type="text" placeholder="${esc(t("v53ReIpPh", "10.8.0.2"))}" style="width:105px" />
        <button type="button" class="btn xs primary" id="v53-sre-add">＋</button>
      </div>
      <div style="max-height:150px;overflow:auto">${peerRows || `<div class="hint" style="font-size:11px">${esc(t("v53ReEmpty", "No WireGuard, Tailscale, WARP, or ZeroTier peers yet."))}</div>`}</div>
      <div class="hint" id="v53-sre-msg"></div>
    `;
    const RM = "#v53-sre-msg";
    const again = async () => { await mountRemoteEdgeSettingsCard(); await mountRemoteEdgeRing(); };
    card.querySelector("#v53-sre-en")?.addEventListener("change", async (e) => {
      try { await post("/api/v53/remote-edge", { enabled: Boolean(e.target.checked) }); await again(); } catch (err) { card.querySelector(RM).textContent = `❌ ${err.message}`; }
    });
    onClick(card, card.querySelector("#v53-sre-add"), RM, async () => {
      await post("/api/v53/remote-edge", {
        name: card.querySelector("#v53-sre-name")?.value?.trim(),
        provider: card.querySelector("#v53-sre-prov")?.value,
        tunnelIp: card.querySelector("#v53-sre-ip")?.value?.trim(),
      });
      await again();
    });
    card.querySelectorAll("[data-sre-del]").forEach((b) => onClick(card, b, RM, async () => {
      await post("/api/v53/remote-edge/delete", { id: b.dataset.sreDel });
      await again();
    }));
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
    const peers = d.peers || [];
    const cx = 110, cy = 82, rad = 58;
    const svgNodes = peers.slice(0, 12).map((p, idx) => {
      const ang = (idx / Math.max(1, Math.min(12, peers.length))) * Math.PI * 2 - Math.PI / 2;
      const x = cx + Math.cos(ang) * rad;
      const y = cy + Math.sin(ang) * rad;
      const col = p.online ? (RE_COLOR[p.provider] || "#38bdf8") : reDot(p);
      return `<line x1="${cx}" y1="${cy}" x2="${x.toFixed(1)}" y2="${y.toFixed(1)}" stroke="${col}" stroke-opacity="0.45" stroke-dasharray="3 3"/>
        <circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="6" fill="${col}"/>
        <title>${esc(p.name)} (${esc(p.provider)} · ${esc(reFacts(p))})</title>`;
    }).join("");
    const rows = peers.map((p) => {
      const col = RE_COLOR[p.provider] || "#38bdf8";
      return `<div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:3px 0;border-bottom:1px solid rgba(148,163,184,.15);font-size:11px">
        <span><b style="color:${reDot(p)}">●</b> <b>${esc(p.name)}</b> <span class="badge" style="font-size:9px;border-color:${col};color:${col}">${esc(p.provider)}</span></span>
        <span class="hint">${esc(reFacts(p))}</span>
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

  const SAMPLE_SDK_CODE = `"""Custom Z9 Control Center Drop-In Plugin — Save to /data/plugins/my_plugin.py"""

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
          <h3 style="margin:0;font-size:16px">🧩 ${esc(t("v53SdkModalTitle", "Z9 Control Center Plugin SDK — Guide, Examples & Live Manager"))}</h3>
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
            <code style="display:block;margin-top:5px;font-size:11px;word-break:break-all">${esc(d.pluginsDir || "plugins/")}</code>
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
