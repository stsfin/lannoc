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
})();
