/* Z9 Control Center — The blocks a flow can be made of: their names, icons and settings. */
(() => {
  "use strict";

  const { t, fetchJson } = window.LanMapCore;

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
  // Which integrations are set up, and the settings card of each. status is null until the server was asked.
  const integrations = { status: null, cards: {} };
  // Something may have been set up since the last visit: ask again.
  document.addEventListener("click", (ev) => { if (ev.target.closest?.("#tab-flows")) integrations.status = null; }, true);
  async function ensureIntegStatus() {
    if (integrations.status) return integrations.status;
    try {
      const r = await fetchJson("/api/v61/integrations/status");
      if (r && r.integrations) {
        integrations.status = r.integrations;
        integrations.cards = r.settings_cards || {};
      }
    } catch (_) {}
    return integrations.status || {};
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
      { type: "act_bash_ssh", icon: "🐚", labelKey: "v41BlkBash", label: "Bash Script (SSH)", cfg: { host: "", user: "root", port: 22, keyId: "", maxRuntimeSec: 180, script: "uptime && df -h" } },
      { type: "act_powershell", icon: "🪟", labelKey: "v41BlkPs", label: "PowerShell Script", cfg: { psMode: "powershell_ssh", host: "", user: "Administrator", port: 22, keyId: "", maxRuntimeSec: 180, script: "Get-Service | Select -First 5" } },
      { type: "act_ansible", icon: "📜", labelKey: "v41BlkAnsible", label: "Ansible Playbook", cfg: { playbook: "ping-all.yml", limit: "", maxRuntimeSec: 180 } },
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
      { type: "act_quarantine", icon: "🚫", labelKey: "v50BlkQuarantine", label: "Add to quarantine list", cfg: { target: "{{node.ip}}", reason: "Automated quarantine", enforce: false } },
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
    agentId: ["v62CfgAgentId", "Endpoint"],
    blockId: ["v62CfgBlockId", "Block ID"],
    condition: ["v62CfgCond", "Condition"],
    cooldownSec: ["v62CfgCooldown", "Cooldown (s)"],
    drive: ["v62CfgDrive", "Drive"],
    eventId: ["v62CfgEventId", "Event ID"],
    field: ["v62CfgField", "Field"],
    filter: ["v62CfgFilter", "Filter"],
    flowId: ["v62CfgFlowId", "Target flow"],
    input: ["v62CfgInput", "Input"],
    instruction: ["v62CfgInstr", "Instruction"],
    level: ["v62CfgLevel", "Severity level"],
    logName: ["v62CfgLogName", "Event log"],
    mapSubject: ["v62CfgMapSubj", "Mapped subject"],
    mapBody: ["v62CfgMapBody", "Mapped body"],
    maxPerHour: ["v62CfgMaxHr", "Max per hour"],
    min_free_pct: ["v62CfgMinFree", "Min free %"],
    mode: ["v62CfgMode", "Match mode"],
    negate: ["v62CfgNegate", "Invert (NOT)"],
    enforce: ["v50QuarEnforce", "Block on router/Wi-Fi"],
    older_than_days: ["v62CfgOlderDays", "Older than (days)"],
    op: ["v62CfgOp", "Operator"],
    pluginId: ["v62CfgPluginId", "Plugin ID"],
    prompt: ["v62CfgPrompt", "Approval prompt"],
    provider: ["v62CfgProvider", "Provider"],
    resource: ["v62CfgResource", "Resource"],
    rules: ["v62CfgRules", "Rules"],
    serviceName: ["v62CfgService", "Service name"],
    service_name: ["v62CfgService", "Service name"],
    shell: ["v62CfgShell", "Shell"],
    timeoutSec: ["v62CfgTimeout", "Timeout (s)"],
    to: ["v62CfgTo", "Recipient"],
    value: ["v62CfgValue", "Value"],
    wait_seconds: ["v45SdWaitSec", "Wait (s)"],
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

  const isYes = (v) => !["", "0", "false", "no", "off", "undefined", "null"].includes(String(v).trim().toLowerCase());  // like the server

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

  window.LanMapFlowBlocks = { PALETTE_INTEG, PALETTE, trStarter, isYes, cfgLabel, nodeIcon, ensureIntegStatus, integrations, nodeColor };
})();
