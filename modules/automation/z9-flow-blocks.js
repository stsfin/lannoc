/* Z9 Control Center — The blocks a flow can be made of: their names, icons and settings. */
(() => {
  "use strict";

  const { t, fetchJson } = window.Z9Core;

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
    { catKey: "flowBlkPalTriggers", cat: "Triggers", color: "var(--accent, #38bdf8)", items: [
      { type: "trigger_offline", icon: "🔴", labelKey: "flowBlkOffline", label: "Device Offline", cfg: { target: "192.168.0.1", offlineMin: 2 } },
      { type: "trigger_latency", icon: "📈", labelKey: "flowBlkLatency", label: "High Latency", cfg: { target: "192.168.0.1", ms: 150 } },
      { type: "trigger_cron", icon: "🕒", labelKey: "flowBlkCron", label: "Schedule (Cron)", cfg: { cron: "0 3 * * *" } },
      { type: "trigger_spot_price", icon: "⚡", labelKey: "flowBlkSpotPrice", label: "Spot-Price Spike", cfg: { centsKwh: 25 } },
      { type: "trigger_presence", icon: "🏠", labelKey: "flowBlkPresence", label: "Presence Event", cfg: { target: "Phone", event: "arrived" } },
      { type: "trigger_ups_battery", icon: "🔋", labelKey: "flowBlkUpsBat", label: "UPS Low Battery", cfg: { thresholdPct: 20 } },
      { type: "trigger_ssl_expiry", icon: "🔐", labelKey: "flowBlkSslExp", label: "SSL / Cipher Alert", cfg: { daysLeft: 14 } },
      { type: "trigger_webhook", icon: "🪝", labelKey: "flowBlkWebhookTrig", label: "Inbound Webhook", cfg: { target: "external" } },
      { type: "trigger_rmm_endpoint", icon: "🖥️", labelKey: "flowBlkRmmTrig", label: "RMM Endpoint Alert", cfg: { agentId: "", condition: "service_down", serviceName: "nginx" } },
      { type: "trigger_snmp_trap", icon: "📡", labelKey: "flowBlkSnmpTrap", label: "SNMP Trap Received", cfg: { oidPrefix: "1.3.6.1.4.1.6527.3.1.3", source: "", minSeverity: "critical", contains: "" } },
      { type: "trigger_win_event", icon: "🪟", labelKey: "flowBlkWinEvt", label: "Windows Event Viewer ID", cfg: { agentId: "", logName: "System", eventId: "7034", level: "Error", contains: "" } },
    ]},
    { catKey: "flowBlkPalIntegrations", cat: "Pull & Pipelines", color: "var(--teal, #06b6d4)", items: [
      { type: "pull_itglue", icon: "📘", labelKey: "flowBlkPullItg", label: "Pull IT Glue", cfg: { resource: "configurations", filter: "expiring<14d" } },
      { type: "pull_cmdb", icon: "🗄️", labelKey: "flowBlkPullCmdb", label: "Pull CMDB / JSM", cfg: { provider: "netbox/jsm" } },
      { type: "pull_rmm", icon: "🖥️", labelKey: "flowBlkPullRmm", label: "Pull RMM Alerts", cfg: { provider: "Syncro/Datto" } },
      { type: "pull_tickets", icon: "🎫", labelKey: "flowBlkPullTk", label: "Pull Open Tickets", cfg: {} },
    ]},
    { catKey: "flowBlkPalLogic", cat: "Logic & Checks", color: "var(--amber, #f59e0b)", items: [
      { type: "logic_if", icon: "⚖️", labelKey: "flowBlkLogicIf", label: "IF / ELSE Condition", cfg: { field: "prev.output", op: "contains", value: "OK", negate: false } },
      { type: "logic_and_or", icon: "🧩", labelKey: "flowBlkLogicAndOr", label: "AND / OR / NOT Gate", cfg: { mode: "AND", negate: false, rules: [{ field: "exit_code", op: "==", value: "0" }, { field: "prev.output", op: "contains", value: "OK" }] } },
      { type: "logic_maint", icon: "🗓️", labelKey: "flowBlkMaint", label: "Maintenance Check", cfg: { target: "" } },
      { type: "logic_time_window", icon: "⏰", labelKey: "flowBlkTimeWin", label: "Time-of-Day Gate", cfg: { startHHMM: "07:00", endHHMM: "22:00" } },
      { type: "logic_delay", icon: "⏱️", labelKey: "flowBlkDelay", label: "Wait / Delay", cfg: { delaySec: 10 } },
      { type: "logic_ping", icon: "📡", labelKey: "flowBlkPing", label: "Ping / Port Check", cfg: { host: "{{node.ip}}", port: "" } },
      { type: "logic_http_check", icon: "🌐", labelKey: "flowBlkHttpChk", label: "HTTP Status Check", cfg: { url: "http://192.168.0.1", expectStatus: 200 } },
      { type: "logic_map_fields", icon: "🔀", labelKey: "flowBlkMapFields", label: "Filter & Map Fields", cfg: { condition: "count>0", mapSubject: "Alert: {{item.name}}", mapBody: "{{item.ip}} — {{prev.output}}" } },
      { type: "logic_circuit_breaker", icon: "🛡️", labelKey: "flowBlkCircuit", label: "Flap Guard (Max/hr)", cfg: { maxPerHour: 3, cooldownSec: 300 } },
      { type: "logic_approval", icon: "✋", labelKey: "flowBlkApproval", label: "Admin Approval Gate", cfg: { prompt: "Approve recovery for {{node.ip}}?" } },
      { type: "logic_rmm_wait", icon: "🩺", labelKey: "flowBlkRmmWait", label: "Wait Until Service Recovers", cfg: { agentId: "", serviceName: "nginx", timeoutSec: 60 } },
    ]},
    { catKey: "flowBlkPalRecovery", cat: "Recovery & Scripts", color: "var(--purple, #a855f7)", items: [
      { type: "act_bash_ssh", icon: "🐚", labelKey: "flowBlkBash", label: "Bash Script (SSH)", cfg: { host: "", user: "root", port: 22, keyId: "", maxRuntimeSec: 180, script: "uptime && df -h" } },
      { type: "act_powershell", icon: "🪟", labelKey: "flowBlkPs", label: "PowerShell Script", cfg: { psMode: "powershell_ssh", host: "", user: "Administrator", port: 22, keyId: "", maxRuntimeSec: 180, script: "Get-Service | Select -First 5" } },
      { type: "act_ansible", icon: "📜", labelKey: "flowBlkAnsible", label: "Ansible Playbook", cfg: { playbook: "ping-all.yml", limit: "", maxRuntimeSec: 180 } },
      { type: "act_rmm_script", icon: "🛡️", labelKey: "flowBlkRmmScript", label: "Run RMM Agent Script", cfg: { agentId: "", shell: "bash", script: "systemctl restart nginx" } },
      { type: "rmm_check_disk", icon: "💾", labelKey: "flowBlkCheckDisk", label: "Check Disk Free %", cfg: { agentId: "", drive: "C:", min_free_pct: 15 } },
      { type: "rmm_clear_temp", icon: "🧹", labelKey: "flowBlkClearTemp", label: "Clear Temp & Cache", cfg: { agentId: "", older_than_days: 7 } },
      { type: "rmm_restart_service", icon: "🔄", labelKey: "flowBlkRestartSvc", label: "Restart OS Service", cfg: { agentId: "", service_name: "Spooler", wait_seconds: 5 } },
      { type: "rmm_branch", icon: "🔀", labelKey: "flowBlkBranch", label: "Endpoint Branch (IF/ELSE)", cfg: { field: "exit_code", op: "==", value: "0" } },
      { type: "rmm_open_ticket", icon: "🎫", labelKey: "flowBlkOpenTicket", label: "Open Remediation Ticket", cfg: { subject: "Auto-Remediation Escalation", priority: "high", checklist: "" } },
      { type: "act_semaphore", icon: "🚀", labelKey: "flowBlkSemaphore", label: "Semaphore / AWX", cfg: { templateId: "1" } },
      { type: "act_plug", icon: "🔌", labelKey: "flowBlkPlug", label: "Smart Plug Cycle", cfg: { plug: "Shelly Plug", offSec: 10 } },
      { type: "act_docker", icon: "🐳", labelKey: "flowBlkDocker", label: "Docker Restart", cfg: { container: "" } },
      { type: "act_proxmox", icon: "🖥️", labelKey: "flowBlkProxmox", label: "Proxmox Reboot", cfg: { vmid: "100" } },
      { type: "act_wol", icon: "⚡", labelKey: "flowBlkWol", label: "Wake-on-LAN", cfg: { mac: "" } },
      { type: "act_http_webhook", icon: "📤", labelKey: "flowBlkHttpAct", label: "HTTP Webhook", cfg: { url: "", method: "POST", body: "{}" } },
      { type: "act_ticket", icon: "🎫", labelKey: "flowBlkTicket", label: "Create Ticket", cfg: { subject: "Z9 Control Center Incident", priority: "high", description: "", checklist: "" } },
      { type: "act_postmortem", icon: "📝", labelKey: "flowBlkPostmortem", label: "Post-Mortem Report", cfg: { title: "Automated Outage Post-Mortem", durationMin: 15 } },
      { type: "act_itglue_sync", icon: "📘", labelKey: "flowBlkItGlue", label: "Sync IT Glue", cfg: {} },
      { type: "act_cmdb_sync", icon: "🗄️", labelKey: "flowBlkCmdb", label: "Compare with NetBox/Snipe-IT", cfg: {} },
      { type: "cmdb_lookup", icon: "🔎", labelKey: "flowBlkCmdbLookup", label: "CMDB Lookup Item", cfg: { query: "{{node.ip}}" } },
      { type: "cmdb_create", icon: "➕", labelKey: "flowBlkCmdbCreate", label: "CMDB Create Item", cfg: { name: "", itemType: "application", owner: "", technical: "", team: "", stage: "in_use", notes: "" } },
      { type: "cmdb_update", icon: "✏️", labelKey: "flowBlkCmdbUpdate", label: "CMDB Update Item", cfg: { key: "{{cmdb.key}}", owner: "", technical: "", team: "", stage: "", notes: "", specName: "", specValue: "", configName: "", configValue: "", needKey: "", needRel: "uses" } },
      { type: "act_jsm_assets_sync", icon: "🔷", labelKey: "flowBlkJsmSync", label: "Compare with JSM Assets", cfg: {} },
      { type: "act_ai_analyze", icon: "🧠", labelKey: "flowBlkAiAnalyze", label: "AI Triage / Summarize", cfg: { mode: "triage", instruction: "Classify severity (critical/warn/ignore) and summarize", input: "{{prev.output}}" } },
      { type: "act_plugin_block", icon: "🧩", labelKey: "flowBlkPlugin", label: "Plugin SDK Block", cfg: { pluginId: "sample_ping_health", blockId: "sample_log_summary", input: "{{prev.output}}" } },
      { type: "act_quarantine", icon: "🚫", labelKey: "flowBlkQuarantine", label: "Add to quarantine list", cfg: { target: "{{node.ip}}", reason: "Automated quarantine", enforce: false } },
      { type: "act_subflow", icon: "🔁", labelKey: "flowBlkSubflow", label: "Call Sub-Flow", cfg: { flowId: "" } },
    ]},
    { catKey: "flowBlkPalNotify", cat: "Notifications", color: "var(--green, #22c55e)", items: [
      { type: "notify_alert", icon: "📣", labelKey: "flowBlkAlert", label: "Routed Alert", cfg: { message: "Recovery complete" } },
      { type: "act_email", icon: "✉️", labelKey: "flowBlkEmail", label: "Send Email (SMTP / Google / M365)", cfg: { to: "", subject: "Z9 Control Center Alert: {{node.label}}", body: "{{prev.output}}" } },
      { type: "notify_audio", icon: "🔊", labelKey: "flowBlkAudio", label: "Audio Chime / TTS", cfg: { kind: "alert", message: "Z9 Control Center alert triggered" } },
    ]},
  ];

  const CFG_LABEL_KEYS = {
    oidPrefix: ["flowBlkCfgOidPrefix", "Trap OID starts with"],
    source: ["flowBlkCfgTrapSource", "From IP (empty = any)"],
    minSeverity: ["flowBlkCfgMinSeverity", "Minimum severity"],
    contains: ["flowBlkCfgContains", "Text contains"],
    target: ["commonCfgTarget", "Target"],
    offlineMin: ["flowBlkCfgOfflineMin", "Offline (min)"],
    plug: ["flowBlkCfgPlug", "Smart Plug"],
    offSec: ["flowBlkCfgOffSec", "Off (sec)"],
    host: ["flowBlkCfgHost", "Host / IP"],
    port: ["flowBlkCfgPort", "Port"],
    delaySec: ["flowBlkCfgDelaySec", "Delay (sec)"],
    message: ["flowBlkCfgMessage", "Message"],
    playbook: ["flowBlkCfgPlaybook", "Playbook"],
    limit: ["flowBlkCfgLimit", "Limit"],
    user: ["flowBlkCfgUser", "User"],
    mac: ["flowBlkCfgMac", "MAC"],
    ms: ["flowBlkCfgMs", "Latency (ms)"],
    cron: ["flowBlkCfgCron", "Cron"],
    container: ["flowBlkCfgContainer", "Container"],
    vmid: ["flowBlkCfgVmid", "VMID"],
    templateId: ["flowBlkCfgTplId", "Template ID"],
    centsKwh: ["flowBlkCfgCents", "Threshold (c/kWh)"],
    thresholdPct: ["flowBlkCfgBatPct", "Battery (%)"],
    daysLeft: ["flowBlkCfgDaysLeft", "Days Left"],
    startHHMM: ["flowBlkCfgStartHm", "Start (HH:MM)"],
    endHHMM: ["flowBlkCfgEndHm", "End (HH:MM)"],
    url: ["flowBlkCfgUrl", "URL"],
    method: ["flowBlkCfgMethod", "HTTP Method"],
    body: ["flowBlkCfgBody", "JSON Body"],
    expectStatus: ["flowBlkCfgStatus", "Expected HTTP"],
    subject: ["flowBlkCfgSubject", "Subject"],
    priority: ["flowBlkCfgPriority", "Priority"],
    checklist: ["flowBlkCfgChecklist", "Checklist template (name)"],
    description: ["flowBlkCfgDesc", "Description"],
    title: ["flowBlkCfgTitle", "Title"],
    durationMin: ["flowBlkCfgDurMin", "Duration (min)"],
    kind: ["flowBlkCfgAudioKind", "Chime (alert/recovery/critical)"],
    event: ["flowBlkCfgEvent", "Event (arrived/departed)"],
    agentId: ["flowBlkCfgAgentId", "Endpoint"],
    blockId: ["flowBlkCfgBlockId", "Block ID"],
    condition: ["flowBlkCfgCond", "Condition"],
    cooldownSec: ["flowBlkCfgCooldown", "Cooldown (s)"],
    drive: ["flowBlkCfgDrive", "Drive"],
    eventId: ["flowBlkCfgEventId", "Event ID"],
    field: ["flowBlkCfgField", "Field"],
    filter: ["flowBlkCfgFilter", "Filter"],
    flowId: ["flowBlkCfgFlowId", "Target flow"],
    input: ["flowBlkCfgInput", "Input"],
    instruction: ["flowBlkCfgInstr", "Instruction"],
    level: ["flowBlkCfgLevel", "Severity level"],
    logName: ["flowBlkCfgLogName", "Event log"],
    mapSubject: ["flowBlkCfgMapSubj", "Mapped subject"],
    mapBody: ["flowBlkCfgMapBody", "Mapped body"],
    maxPerHour: ["flowBlkCfgMaxHr", "Max per hour"],
    min_free_pct: ["flowBlkCfgMinFree", "Min free %"],
    mode: ["flowBlkCfgMode", "Match mode"],
    negate: ["flowBlkCfgNegate", "Invert (NOT)"],
    enforce: ["quarEnforce", "Block on router/Wi-Fi"],
    older_than_days: ["flowBlkCfgOlderDays", "Older than (days)"],
    op: ["flowBlkCfgOp", "Operator"],
    pluginId: ["flowBlkCfgPluginId", "Plugin ID"],
    prompt: ["flowBlkCfgPrompt", "Approval prompt"],
    provider: ["flowBlkCfgProvider", "Provider"],
    resource: ["flowBlkCfgResource", "Resource"],
    rules: ["flowBlkCfgRules", "Rules"],
    serviceName: ["flowBlkCfgService", "Service name"],
    service_name: ["flowBlkCfgService", "Service name"],
    shell: ["flowBlkCfgShell", "Shell"],
    timeoutSec: ["flowBlkCfgTimeout", "Timeout (s)"],
    to: ["flowBlkCfgTo", "Recipient"],
    value: ["flowBlkCfgValue", "Value"],
    wait_seconds: ["flowBlkSdWaitSec", "Wait (s)"],
    query: ["flowBlkCmdbWhich", "Item (name, ID or address)"],
    key: ["flowBlkCmdbWhich", "Item (name, ID or address)"],
    name: ["commonColName", "Name"],
    itemType: ["mobDevType", "Type"],
    owner: ["cmdbOwner", "Owner"],
    technical: ["cmdbTechnical", "Technical contact"],
    team: ["cmdbTeam", "Team"],
    stage: ["cmdbStage", "Lifecycle stage"],
    notes: ["commonProbeNotes", "Notes"],
    needKey: ["cmdbNeeds", "What it needs"],
    needRel: ["cmdbNeedAdd", "Add dependency"],
  };

  const STARTER_LABEL_KEYS = {
    "Fiber ONT Auto-Recovery": "flowBlkExFlowName",
    "Device Offline": "flowBlkOffline",
    "Maintenance Check": "flowBlkMaint",
    "Smart Plug Cycle": "flowBlkPlug",
    "Wait & Ping Check": "flowBlkPing",
    "Recovered Alert": "flowBlkExRecovered",
    "Ansible Failover": "flowBlkExFailover",
    "Fiber ONT recovered automatically!": "flowBlkExRecMsg",
    "Shelly ONT Power": "flowBlkExPlugName",
    // 7 Flow Templates
    "WAN Outage → Plug Reboot → Verify → Ticket": "flowBlkTplWan",
    "Spot-Price Spike → Time Gate → Shed Load": "flowBlkTplSpot",
    "UPS Low Battery → Shutdown → Post-Mortem": "flowBlkTplUps",
    "Presence Arrived → Wake Workstation": "flowBlkTplPres",
    "Nightly Schedule → IT Glue & CMDB Sync": "flowBlkTplNightly",
    "IT Glue Pull → Filter/Map → Push Zendesk/Jira Ticket": "flowBlkTplItgPipe",
    "Honeypot Alert → Circuit-Breaker → Approval → Quarantine": "flowBlkTplHoneypot",
    // Template node labels (reusing existing keys where exact match)
    "WAN Gateway Offline": "flowBlkTplNWanOff",
    "Verify Online": "flowBlkTplNVerify",
    "Recovery Chime": "flowBlkTplNChime",
    "Open Helpdesk Ticket": "flowBlkTplNTicket",
    "Spot Price Spike": "flowBlkSpotPrice",
    "Daytime Window": "flowBlkTplNDayWin",
    "HA Power-Save Hook": "flowBlkTplNHaSave",
    "Spot Spike Alert": "flowBlkTplNSpotAlert",
    "UPS Battery < 20%": "flowBlkUpsBat",
    "Critical Voice Alert": "flowBlkTplNVoice",
    "Shutdown Non-Critical": "flowBlkTplNShut",
    "Generate Post-Mortem": "flowBlkPostmortem",
    "Member Arrived Home": "flowBlkTplNArrived",
    "Active Hours": "flowBlkTplNActiveHrs",
    "Wake Workstation": "flowBlkTplNWakePc",
    "Welcome Alert": "flowBlkTplNWelcome",
    "Nightly 03:00": "flowBlkTplNNightly",
    "Sync IT Glue Docs": "flowBlkItGlue",
    "Sync NetBox/Snipe-IT": "flowBlkCmdb",
    "Sync Complete": "flowBlkTplNSyncDone",
    "Daily 08:00": "flowBlkTplNDaily",
    "Pull IT Glue Assets": "flowBlkPullItg",
    "Filter & Map Fields": "flowBlkMapFields",
    "Push Zendesk / Jira Ticket": "flowBlkTicket",
    "Honeypot / ARP Alert": "flowBlkTplNHoneyTrig",
    "Flap Guard (3/hr)": "flowBlkCircuit",
    "Admin Approval Gate": "flowBlkApproval",
    "Quarantine Host": "flowBlkQuarantine",
    "Open P1 Security Ticket": "flowBlkTplNP1Ticket",
  };

  function trStarter(s) {
    const k = STARTER_LABEL_KEYS[String(s || "")];
    return k ? t(k, String(s)) : String(s ?? "");
  }

  const isYes = (v) => !["", "0", "false", "no", "off", "undefined", "null"].includes(String(v).trim().toLowerCase());  // like the server

  // Fields with a fixed choice: [value, its text]
  const choicesOf = (k) => ({
    stage: () => [["", "—"], ["planned", t("changeLogPlanned", "Planned")], ["ordered", t("cmdbStOrdered", "Ordered")], ["stock", t("cmdbStStock", "In storage")], ["in_use", t("cmdbStInUse", "In use")],
      ["repair", t("cmdbStRepair", "In repair")], ["retired", t("cmdbStRetired", "Retired")], ["disposed", t("cmdbStDisposed", "Disposed of")]],
    needRel: () => [["uses", t("cmdbUses", "Uses")], ["runs_on", t("cmdbRunsOn", "Runs on")]],
  })[k]?.();

  function cfgLabel(k) {
    if (k === "specName") return `${t("cmdbSpecs", "Technical specifications")}: ${t("commonColName", "Name")}`;
    if (k === "specValue") return `${t("cmdbSpecs", "Technical specifications")}: ${t("flowBlkCfgValue", "Value")}`;
    if (k === "configName") return `${t("navConfig", "Configuration")}: ${t("commonColName", "Name")}`;
    if (k === "configValue") return `${t("navConfig", "Configuration")}: ${t("flowBlkCfgValue", "Value")}`;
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
    cmdb_lookup: "search",
    cmdb_create: "database",
    cmdb_update: "database",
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
    if (window.Z9Icons?.svgIcon) {
      return `<span style="color:${nodeColor(ntype)};display:inline-flex;align-items:center;flex-shrink:0">${window.Z9Icons.svgIcon(svgName, size, true)}</span>`;
    }
    for (const g of PALETTE) {
      const f = g.items.find((it) => it.type === ntype);
      if (f) return f.icon;
    }
    return "⚡";
  }

  window.Z9FlowBlocks = { PALETTE_INTEG, PALETTE, trStarter, isYes, cfgLabel, choicesOf, nodeIcon, ensureIntegStatus, integrations, nodeColor };
})();
