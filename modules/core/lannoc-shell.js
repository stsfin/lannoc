/* Z9 Control Center — App shell: shared helpers (window.LanMapCore), Tools tab & guided tour, omni-search, MSP command dashboard. Loads before the MSP and RMM modules, which use window.LanMapCore.
 *
 * Merged from the release-numbered modules lannoc-v47.js, lannoc-v61.js.
 * Each section below is one self-contained module (its own scope), kept in its original load order. */

/* ═══ formerly lannoc-v47.js ═══ */
/* Z9 Control Center v4.7 — Phase 'Later' & 'Later Later':
 * 1. Shared window.LanMapCore helpers (esc, adminHeaders, t); fetchJson comes from lannoc-core.js
 * 2. Dedicated 🧰 Tools Top-Level Tab & Utility Launcher (consolidating non-Stats/Audit tools)
 * 3. Unified QR Code & Cable Tag Print Studio (with live visual previews)
 * 4. Daily Guest-Network Login & Auto-Rotating QR Generator (OpenWrt uBUS, ASUSWRT, UniFi, Omada, MikroTik, Fritz!Box, Zyxel)
 * 5. Interactive New-User Spotlight Onboarding Tour (auto-offered once + Replay Tour in Help & Tools)
 */
(() => {
  "use strict";

  const { t, esc, fetchJson, trMsg } = window.LanMapCore;

  function adminHeaders() {
    const h = { "Content-Type": "application/json" };
    try {
      const tok = (sessionStorage.getItem("lanmap_auth_token_v1") || localStorage.getItem("lanmap_admin_token_v1")) || sessionStorage.getItem("lanmap_admin_token");
      if (tok) h["X-LanMap-Token"] = tok;
    } catch (_) {}
    return h;
  }

  // Add, never replace: what lannoc-core.js already exports stays as it is.
  Object.assign(window.LanMapCore, { adminHeaders });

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

  // For the "?" help window: open Tools → Help & Setup Guides, and the guides as plain text for its search.
  window.LanMapHelpGuides = {
    open() {
      _toolsSub = "help";
      document.getElementById("tab-tools")?.click();
      setTimeout(renderToolsView, 60);
    },
    sections() {
      const tmp = document.createElement("div");
      renderHelpGuidesSubtab(tmp);
      return [...tmp.querySelectorAll(".kv-box")].map((box) => {
        const head = box.firstElementChild;
        const title = (head?.textContent || "").trim();
        const items = [...box.children].slice(1).map((c) => c.textContent.replace(/\s+/g, " ").trim()).filter(Boolean);
        return { title, items };
      });
    },
  };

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
          <pre style="margin:6px 0 0;padding:8px;background:var(--surface);border:1px solid var(--border);border-radius:6px;overflow:auto;font-size:10.5px">curl -s -H "X-Api-Key: lm_xxx" http://&lt;host&gt;:8765/api/v1/summary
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
      { id: "pt", icon: "📡", title: t("v42PathTracer", "Visual Path & Hop Tracer"), desc: t("v47UtilPtDesc", "Trace L2/L3 hops between any two devices on your topology."), deps: [{ key: "v42DepDiscNet", label: "Discovery & Networks", cat: "discovery" }, { key: "v42DepSnmpSw", label: "SNMP & Switches", cat: "network" }], btnLabel: `▶ ${t("v56BtnOpenModal", "Open Modal")}`, run: () => window.LanMapPathTrace.open() },
      { id: "suite", icon: "🛠", title: t("nocSuiteTitle", "Z9 Control Center Operations Suite"), desc: t("v47UtilSuiteDesc", "Port Scanner, Ping/Traceroute, Subnet/CIDR Planner & DNS Lookup."), deps: [{ key: "v42DepDiscNet", label: "Discovery & Networks", cat: "discovery" }], btnLabel: `▶ ${t("v56BtnOpenSuite", "Open Suite")}`, run: () => (window.LanMapNocPlus?.openNocSuite ? window.LanMapNocPlus.openNocSuite("ports") : document.getElementById("btn-noc-suite")?.click()) },
      { id: "ai", icon: "🤖", title: t("v45AiModalTitle", "Local AI / Ollama Z9 Copilot"), desc: t("v47UtilAiDesc", "Query live topology, open ports, and events using your 100% local Ollama model."), deps: [{ key: "v45CatAi", label: "Local AI & Copilot", cat: "ai" }], btnLabel: `▶ ${t("v56BtnOpenCopilot", "Open Copilot")}`, run: () => window.LanMapCopilot.open() },
      { id: "chaos", icon: "✂️", title: t("v44ChaosTitle", "Chaos / Failover Simulator"), desc: t("v47UtilChaosDesc", "Simulate unplugging routers, switches, or uplinks to test failover."), deps: [{ key: "v42DepFlowsTab", label: "⚡ Flows Tab", tab: "tab-flows" }], btnLabel: `▶ ${t("v56BtnOpenSim", "Open Simulator")}`, run: () => window.LanMapFailoverSim.open() },
      { id: "risers", icon: "🏢", title: t("v43RisersTitle", "Multi-Floor & Building Risers"), desc: t("v47UtilRisersDesc", "Link switches vertically across floors or buildings with jump portals."), deps: [{ key: "v26CatAppearance", label: "Appearance & Map", cat: "appearance" }], btnLabel: `▶ ${t("v56BtnOpenModal", "Open Modal")}`, run: () => window.LanMapRisers.open() },
      { id: "cmd", icon: "🔍", title: t("cmdPaletteTitle", "Command Palette (Ctrl+K / ⌘K)"), desc: t("v47UtilCmdDesc", "Instant fuzzy search across devices, IPs, MACs, tabs, and NOC actions."), deps: [], btnLabel: `▶ ${t("v56BtnOpenPalette", "Open Palette")}`, run: () => (window.LanMapNocPlus?.openCommandPalette ? window.LanMapNocPlus.openCommandPalette() : document.getElementById("btn-noc-cmd")?.click()) },
      { id: "mobile", icon: "📱", title: t("v43OpenMobile", "Open Mobile View"), desc: t("v47UtilMobileDesc", "Open /mobile for 1-tap WoL, Smart Plug cycle, and outage checks."), deps: [{ key: "v26CatBackups", label: "Alerts, Backups & Reports", cat: "backups" }], btnLabel: `↗ ${t("v56BtnOpenMobile", "Open /mobile")}`, run: () => window.open("/mobile", "_blank", "noopener") },
      { id: "comp", icon: "📦", title: t("v44CompPackBtn", "Compliance & MSP Audit Pack"), desc: t("v47UtilCompDesc", "Download a single ISO 27001 / NIS2 client handoff ZIP bundle."), deps: [{ key: "v33CatRmm", label: "MSP & RMM", cat: "rmm" }, { key: "v26CatBackups", label: "Alerts, Backups & Reports", cat: "backups" }], btnLabel: `⬇ ${t("v47DownloadZipBtn", "Download ZIP")}`, run: () => { window.location.href = "/api/v44/compliance-pack"; } },
      { id: "iso", icon: "🧊", title: t("v50IsoTitle", "Isometric 3D-Style Wallboard View"), desc: t("v50IsoDesc", "Launch a sleek isometric room & device status view for Wallboard TV & client demos."), deps: [{ key: "v26CatAppearance", label: "Appearance & Map", cat: "appearance" }], btnLabel: `▶ ${t("v56BtnOpenWallboard", "Open Wallboard")}`, run: () => window.LanMapRoomView.open() },
      { id: "status", icon: "🟢", title: t("v50StatusTitle", "White-Label Public / Internal Status Page"), desc: t("v50StatusDesc", "Read-only Uptime-Kuma-style status page at /status using your Company White-Label Branding, 30-day device uptime bars, and planned maintenance windows."), deps: [{ key: "v26CatBackups", label: "Alerts, Backups & Reports", cat: "backups" }], btnLabel: `↗ ${t("v50StatusOpen", "Open /status")}`, run: () => window.open("/status", "_blank", "noopener") },
      { id: "fuzzy", icon: "🔀", title: t("v51FuzzyTitle", "Match a List Against the Map"), desc: t("v51FuzzyHint", "Paste rows as CSV or JSON, for example from IT Glue, NetBox, Snipe-IT or a spreadsheet. Z9 finds out what each column holds and which device on the map each row is. Nothing is changed."), deps: [{ key: "v45CatAi", label: "Local AI & Copilot", cat: "ai" }], btnLabel: `▶ ${t("v56BtnOpenImporter", "Open Importer")}`, run: () => window.LanMapImportMatch.open() },
      { id: "nlq", icon: "🧠", title: t("v51NlqTitle", "Natural-Language Map Filter"), desc: t("v51NlqPh", "e.g. Show offline devices, Highlight VLAN 20, Find all switches…"), deps: [{ key: "v45CatAi", label: "Local AI & Copilot", cat: "ai" }], btnLabel: `▶ ${t("v56BtnOpenFilter", "Open Filter")}`, run: () => window.LanMapMapQuery.open() },
      { id: "netflow", icon: "🌊", title: t("v52NfTitle", "NetFlow / sFlow / IPFIX Traffic Matrix"), desc: t("v52NfHint", "Zero-dependency UDP collector for router/switch NetFlow v5/v9, IPFIX (:2055) & sFlow (:6343) exports. Highlights top talkers, destination ports, and cross-VLAN conversations."), deps: [{ key: "v34CatTelemetry", label: "Telemetry & Metrics", cat: "telemetry" }], btnLabel: `↗ ${t("v56BtnOpenStats", "Open Stats")}`, run: () => { document.getElementById("tab-stats")?.click(); setTimeout(() => document.getElementById("v52-netflow-card")?.scrollIntoView({ behavior: "smooth", block: "center" }), 180); } },
      { id: "dualpsu", icon: "⚡", title: t("v52RedundToolTitle", "Dual-PSU & UPS A/B Redundancy Planner"), desc: t("v52RedundToolDesc", "Map Rack Designer servers across PDU-A (UPS 1) and PDU-B (UPS 2) and simulate losing a UPS or breaker to catch single-corded SPOFs."), deps: [{ key: "v33CatAutomation", label: "Automation & Power", cat: "automation" }], btnLabel: `↗ ${t("v56BtnOpenRack", "Open Rack")}`, run: () => { document.getElementById("tab-rack")?.click(); setTimeout(() => document.querySelector('[data-rack-tab="designer"]')?.click(), 140); } },
      { id: "ispsla", icon: "📡", title: t("v52IspTitle", "ISP Outage & SLA Dispute Evidence Pack"), desc: t("v52IspHint", "Compile timestamped WAN ping-loss, latency, DOCSIS SNR / Fiber ONT optical dBm, and contracted-vs-actual speed proof ready to attach to ISP support tickets."), deps: [{ key: "v26CatNetwork", label: "Hardware", cat: "network" }], btnLabel: `↗ ${t("v56BtnOpenAudit", "Open Audit")}`, run: () => { document.getElementById("tab-audit")?.click(); setTimeout(() => document.getElementById("v52-isp-sla-card")?.scrollIntoView({ behavior: "smooth", block: "center" }), 180); } },
      { id: "pluginsdk", icon: "🧩", title: t("v53PlugTitle", "Z9 Control Center Plugin SDK (/data/plugins/)"), desc: t("v53PlugHint", "Drop Python plugins into /data/plugins/*.py to add custom vendor pollers, Stats cards, and Visual Flow Builder blocks without modifying core files."), deps: [{ key: "v33CatAutomation", label: "Automation & Power", cat: "automation" }, { key: "v42DepFlowsTab", label: "⚡ Flows Tab", tab: "tab-flows" }], btnLabel: `▶ ${t("v56BtnOpenStudio", "Open SDK Studio")}`, run: () => window.LanMapPlugins.openGuide() },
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
            <input id="v47-ps-qr" type="text" value="${esc(window.location.origin)}/" placeholder="${esc(t("v47PsQrPh", "QR Payload (URL / WIFI:... / Asset ID)"))}" />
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
      en: ["Guest Wi-Fi", "Z9 Control Center Asset", "WALL JACK / RACK PORT", "WRAP-AROUND"],
      fi: ["Vieras-Wi-Fi", "Z9 Control Center -laite", "SEINÄRASIA / RÄKKIPORTTI", "KIERTOTARRA"],
      sv: ["Gäst-Wi-Fi", "Z9 Control Center-enhet", "VÄGGUTTAG / RACKPORT", "KABELETIKETT"],
      de: ["Gäste-WLAN", "Z9 Control Center Gerät", "WANDDOSE / RACK-PORT", "KABELFAHNE"],
      fr: ["Wi-Fi Invité", "Équipement Z9 Control Center", "PRISE MURALE / PORT BAIE", "ÉTIQUETTE CÂBLE"],
      es: ["Wi-Fi Invitados", "Activo Z9 Control Center", "TOMA PARED / PUERTO RACK", "ETIQUETA CABLE"],
      it: ["Wi-Fi Ospiti", "Asset Z9 Control Center", "PRESA MURO / PORTA RACK", "ETICHETTA CAVO"],
      pt: ["Wi-Fi Convidados", "Ativo Z9 Control Center", "TOMADA / PORTA RACK", "ETIQUETA CABO"],
      nl: ["Gast-Wi-Fi", "Z9 Control Center Apparaat", "WANDDOOS / RACKPOORT", "KABELLABEL"],
      pl: ["Wi-Fi dla Gości", "Zasób Z9 Control Center", "GNIAZDO / PORT RACK", "ETYKIETA KABLA"],
      ja: ["ゲスト Wi-Fi", "Z9 Control Center 資産", "壁コンセント / ラックポート", "ケーブルタグ"],
      ko: ["게스트 Wi-Fi", "Z9 Control Center 자산", "벽면 잭 / 랙 포트", "케이블 태그"],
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
      const qrImg = `<div style="flex-shrink:0;line-height:0;border-radius:6px;border:1px solid #cbd5e1;background:#fff;padding:4px">${window.LanMapCore.qrSvg(qr, qrSz) || `<span style="display:block;width:${qrSz}px;line-height:1.3;font-size:10px;color:#b91c1c">${esc(t("qrTooLong", "Too long for a QR code"))}</span>`}</div>`;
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
    body.querySelector("#v47-ps-assets")?.addEventListener("click", () => window.LanMapStickers.print());
    body.querySelector("#v47-ps-print")?.addEventListener("click", () => {
      const html = body.querySelector("#v47-ps-preview")?.innerHTML || "";
      const w = window.open("", "_blank", "width=760,height=600");
      if (!w) return window.LanMapCore.toast(window.LanMapCore.t("popupBlocked", "The browser blocked the new window. Allow pop-ups for this page and try again."), "warn");
      w.document.write(`<!doctype html><html><head><title>Z9 Control Center Print Studio</title><style>body{font-family:system-ui,sans-serif;padding:24px;display:flex;flex-wrap:wrap;gap:16px}</style></head><body>${html}<script>setTimeout(()=>window.print(),400)<\/script></body></html>`);
      w.document.close();
    });
    updatePreview();
    wireDepJumps(body);
    window.LanMapCableBook?.mount?.();
  }

  // ── Sub-View 3: Daily Guest-Network Login & Auto-Rotating QR (Router APIs) ─
  async function renderGuestWifiStudio(body) {
    let brands = [];  // the routers whose password can be changed: {id, name, tested}
    let limited = false;  // without administrator rights the server sends only the guest login
    body.innerHTML = `<div class="hint" style="padding:20px">${esc(t("v24Loading", "Loading…"))}</div>`;
    try {
      const r = await fetchJson("/api/v47/guest-wifi");
      _guestCfg = r.config || {};
      brands = r.brands || [];
      limited = !!r.limited;
    } catch (_) {
      _guestCfg = { ssid: "Guest-WiFi", password: "", routerType: "manual", rotation: "manual" };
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
    const told = (d) => (d.ok ? "✅ " : "❌ ") + window.LanMapCore.serverText(d.key, d.text, d.params);  // how a message, a printing or an upload went
    const when = (at) => window.LanMapI18n?.formatTs?.(at) ?? String(at).slice(0, 16).replace("T", " ");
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
          ${renderDepBarHtml([{ key: "v26CatNetwork", label: "Hardware", cat: "network" }, { key: "v26CatBackups", label: "Alerts, Backups & Reports", cat: "backups" }])}
          <p class="hint">${esc(t("v47GuestHint", "Changes the guest Wi-Fi password on the router and shows it as a QR code on the card, the posters and the info screen. It can also be sent to Home Assistant, Telegram or Discord."))}</p>
          <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
            <input id="v47-gw-ssid" type="text" value="${esc(c.ssid || "Guest-WiFi")}" placeholder="Guest-WiFi" style="flex:1;min-width:140px" />
            <select id="v47-gw-rot" class="btn xs">${[["daily", t("v47GwDaily", "Daily")], ["weekly", t("v47GwWeekly", "Weekly")], ["schedule", t("guestRotSchedule", "By the schedule below")], ["manual", t("v47GwManual", "Manual")]].map(([id, name]) => `<option value="${id}" ${c.rotation === id ? "selected" : ""}>${esc(name)}</option>`).join("")}</select>
            <select id="v47-gw-rday" class="btn xs" title="${esc(t("guestRotAtTitle", "When the password changes"))}">${[1, 2, 3, 4, 5, 6, 7].map((d) => `<option value="${d}" ${Number(c.rotationDay || 1) === d ? "selected" : ""}>${esc(new Date(2024, 0, d).toLocaleDateString(window.LanMapI18n?.getLang?.() || "en", { weekday: "long" }))}</option>`).join("")}</select>
            <input id="v47-gw-rat" type="time" value="${esc((c.rotationAt || "06:00").padStart(5, "0"))}" title="${esc(t("guestRotAtTitle", "When the password changes"))}" style="width:104px" />
            <select id="v47-gw-style" class="btn xs"><option value="readable" ${c.wordStyle !== "strong" ? "selected" : ""}>${esc(t("v47GwReadable", "Readable (Word-Word-123)"))}</option><option value="strong" ${c.wordStyle === "strong" ? "selected" : ""}>${esc(t("v47GwStrong", "Strong 14-char"))}</option></select>
          </div>
          <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
            <select id="v47-gw-rtype" class="btn xs" style="min-width:190px">
              <option value="manual" ${c.routerType === "manual" ? "selected" : ""}>${esc(t("v47GwManualOnly", "Manual / Local QR Only"))}</option>
              ${brands.map((b) => `<option value="${esc(b.id)}" ${c.routerType === b.id ? "selected" : ""}>${esc(b.name)}</option>`).join("")}
            </select>
            <input id="v47-gw-rurl" type="text" value="${esc(c.routerUrl || "")}" placeholder="${esc(t("guestRouterUrlPh", "Router address (empty: the device from Settings)"))}" style="flex:1;min-width:200px" />
          </div>
          <div class="v24-row" id="v47-gw-login-row" style="margin-bottom:6px;flex-wrap:wrap">
            <input id="v47-gw-ruser" type="text" value="${esc(c.routerUser || "")}" placeholder="${esc(t("v52GwUserPh", "Username"))}" autocomplete="off" style="width:150px" />
            <input id="v47-gw-rpass" type="password" value="${esc(c.routerPass || "")}" placeholder="${esc(t("v52GwPassPh", "Password"))}" autocomplete="new-password" style="flex:1;min-width:140px" />
          </div>
          <p class="hint" id="v47-gw-untested" style="margin:0 0 6px">${esc(t("guestUntested", "Not tested against real hardware yet and may have bugs. If something does not work, please report it on"))} <a href="https://github.com/stsfin/lannoc/issues" target="_blank" rel="noopener">GitHub</a></p>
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
              <input id="v52-gw-refresh" type="number" min="30" max="3600" value="${Number(c.infoscreenRefreshSec || 300)}" title="${esc(t("guestRefreshTitle", "How often the info screen refreshes, in seconds"))}" style="width:76px" />
              <span class="hint" style="font-size:11px;margin:0">${esc(t("guestSecUnit", "sec"))}</span>
            </div>
            <div style="display:flex;flex-direction:column;gap:5px;font-size:11.5px;margin-top:auto">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:6px">
                <a href="${screenPath}" target="_blank" style="color:var(--accent);text-decoration:none;overflow:hidden;text-overflow:ellipsis"><code>/guest-wifi/screen</code></a>
                <button type="button" class="btn xs v52-copy-url" data-url="${esc(origin + screenPath)}" title="${esc(t("v43WhCopyUrl", "Copy URL"))}">${svgI("copy", 12)}</button>
              </div>
              <div style="display:flex;justify-content:space-between;align-items:center;gap:6px">
                <a href="${svgPath}" target="_blank" style="color:var(--accent);text-decoration:none"><code>/guest-wifi/qr.svg</code></a>
                <button type="button" class="btn xs v52-copy-url" data-url="${esc(origin + svgPath)}" title="${esc(t("v43WhCopyUrl", "Copy URL"))}">${svgI("copy", 12)}</button>
              </div>
              <div style="display:flex;justify-content:space-between;align-items:center;gap:6px">
                <a href="${pngPath}" target="_blank" style="color:var(--accent);text-decoration:none"><code>/guest-wifi/qr.png</code></a>
                <button type="button" class="btn xs v52-copy-url" data-url="${esc(origin + pngPath)}" title="${esc(t("v43WhCopyUrl", "Copy URL"))}">${svgI("copy", 12)}</button>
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
              <input id="v52-gw-cron" type="text" value="${esc(c.autoScheduleCron || "06:00")}" placeholder="06:00 / 0 6 * * 1-5" style="flex:1;min-width:110px" />
            </div>
            <div style="display:flex;gap:12px;flex-wrap:wrap;font-size:11.5px">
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
            <input id="v52-gw-ptarget" type="text" value="${esc(c.printTarget || "")}" placeholder="http://192.168.1.50:631/ipp/print / 192.168.1.50:9100" style="width:100%;margin-bottom:4px" />
            <div class="hint" style="font-size:10.5px">${c.lastPrint ? esc(told(c.lastPrint)) + " · " + esc(when(c.lastPrint.at)) : c.lastPrintStatus ? esc(c.lastPrintStatus) + (c.lastPrintAt ? " · " + esc(when(c.lastPrintAt)) : "") : esc(t("v52GwNoPrintYet", "No print job sent yet."))}</div>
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
            <div class="hint" style="font-size:10.5px">${c.lastFtp ? esc(told(c.lastFtp)) + " · " + esc(when(c.lastFtp.at)) : c.lastFtpStatus ? esc(c.lastFtpStatus) + (c.lastFtpAt ? " · " + esc(when(c.lastFtpAt)) : "") : esc(t("v52GwNoFtpYet", "No signage push sent yet."))}</div>
          </div>
        </div>
        <div id="v52-gw-deliv-msg" class="hint" style="margin-top:8px"></div>
      </div>
    `;

    const msg = body.querySelector("#v47-gw-msg");
    wireDepJumps(body);
    const showRouterFields = () => {
      const id = body.querySelector("#v47-gw-rtype")?.value || "manual";
      const typed = id !== "manual" && id !== "zyxel";  // Nebula has its sign-in on its own card
      const show = (sel, on, how) => { const el = body.querySelector(sel); if (el) el.style.display = on ? how : "none"; };
      show("#v47-gw-rurl", typed, "");
      show("#v47-gw-login-row", typed, "flex");
      show("#v47-gw-untested", brands.some((b) => b.id === id && !b.tested), "");
    };
    body.querySelector("#v47-gw-rtype")?.addEventListener("change", showRouterFields);
    showRouterFields();
    const showRotation = () => {
      const how = body.querySelector("#v47-gw-rot").value;
      body.querySelector("#v47-gw-rday").style.display = how === "weekly" ? "" : "none";
      body.querySelector("#v47-gw-rat").style.display = how === "weekly" || how === "daily" ? "" : "none";
      const sched = body.querySelector("#v52-gw-sched-en");
      sched.disabled = how === "schedule";  // the password follows it
      if (how === "schedule") sched.checked = true;
    };
    body.querySelector("#v47-gw-rot").addEventListener("change", showRotation);
    showRotation();
    body.querySelector("#v52-gw-fproto").addEventListener("change", (e) => {
      const port = body.querySelector("#v52-gw-fport");
      if (["", "21", "22"].includes(port.value)) port.value = e.target.value === "sftp" ? 22 : 21;
    });
    if (msg && c.lastFailure) {
      const f = c.lastFailure;
      msg.textContent = "❌ " + window.LanMapCore.serverText("guestLastFailed", "Last change failed {when}: {reason}",
        { when: window.LanMapI18n?.formatTs?.(f.at) ?? f.at, reason: window.LanMapCore.errorText(f) });
    }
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
    if (limited) {
      if (msg) msg.textContent = t("errSettingsLimited", "Sign in as an administrator to see and change these settings.");
      ["#v47-gw-rotate", "#v47-gw-save", "#v52-gw-save2", "#v52-gw-test-print", "#v52-gw-test-ftp"].forEach((sel) => {
        const btn = body.querySelector(sel);
        if (btn) btn.disabled = true;
      });
    }
    ["#v47-gw-rpass", "#v52-gw-fpass"].forEach((sel) => {
      const inp = body.querySelector(sel);
      inp?.addEventListener("focus", () => inp.select());  // a saved password shows as dots: typing replaces them
    });
    const collect = () => ({
      ssid: body.querySelector("#v47-gw-ssid")?.value?.trim(),
      rotation: body.querySelector("#v47-gw-rot")?.value,
      rotationAt: body.querySelector("#v47-gw-rat")?.value || "06:00",
      rotationDay: Number(body.querySelector("#v47-gw-rday")?.value || 1),
      wordStyle: body.querySelector("#v47-gw-style")?.value,
      posterLang: body.querySelector("#v47-gw-plang")?.value || "en",
      routerType: body.querySelector("#v47-gw-rtype")?.value,
      routerUrl: body.querySelector("#v47-gw-rurl")?.value?.trim(),
      routerUser: body.querySelector("#v47-gw-ruser")?.value?.trim(),
      routerPass: body.querySelector("#v47-gw-rpass")?.value,
      notifyWebhook: body.querySelector("#v47-gw-wh")?.value?.trim(),
      publicInfoscreen: !!body.querySelector("#v52-gw-pub")?.checked,
      infoscreenTheme: body.querySelector("#v52-gw-theme")?.value || "dark",
      infoscreenRefreshSec: Number(body.querySelector("#v52-gw-refresh")?.value || 300),
      autoScheduleEnabled: !!body.querySelector("#v52-gw-sched-en")?.checked,
      autoScheduleCron: body.querySelector("#v52-gw-cron")?.value?.trim() || "06:00",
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
        await renderGuestWifiStudio(body);
        body.querySelector("#v52-gw-deliv-msg").textContent = "✅ " + window.LanMapCore.serverText(r.message_key, r.message, r.message_params);
      } catch (e) { if (dm) dm.textContent = "❌ " + trMsg(e.message); }
    });
    body.querySelector("#v52-gw-test-ftp")?.addEventListener("click", async () => {
      const dm = body.querySelector("#v52-gw-deliv-msg");
      if (dm) dm.textContent = "📤 …";
      try {
        await fetchJson("/api/v47/guest-wifi", { method: "POST", headers: adminHeaders(), body: JSON.stringify(collect()) });
        const r = await fetchJson("/api/v47/guest-wifi/ftp-push", { method: "POST", headers: adminHeaders(), body: "{}" });
        await renderGuestWifiStudio(body);
        body.querySelector("#v52-gw-deliv-msg").textContent = "✅ " + window.LanMapCore.serverText(r.message_key, r.message, r.message_params);
      } catch (e) { if (dm) dm.textContent = "❌ " + trMsg(e.message); }
    });
    body.querySelector("#v47-gw-rotate")?.addEventListener("click", async (e) => {
      const btn = e.currentTarget;
      btn.disabled = true;  // the router can take half a minute
      if (msg) msg.textContent = "…";
      try {
        await fetchJson("/api/v47/guest-wifi", { method: "POST", headers: adminHeaders(), body: JSON.stringify(collect()) });
        const r = await fetchJson("/api/v47/guest-wifi/rotate", { method: "POST", headers: adminHeaders(), body: "{}" });
        await renderGuestWifiStudio(body);
        const said = !r.router ? t("guestLocalDone", "The card has a new password. Change it on the router too.")
          : window.LanMapCore.serverText(...(r.router.checked ? ["guestRouterDone", "{vendor} now has the new password."]
            : ["guestRouterTold", "{vendor} accepted the new password, but does not show it for checking."]), r.router);
        const m2 = body.querySelector("#v47-gw-msg");
        if (m2) m2.textContent = `✅ ${[said, ...(r.delivery || []).map(told)].join(" · ")}`;
      } catch (err) {
        btn.disabled = false;
        if (msg) msg.textContent = "❌ " + trMsg(err.message);
      }
    });
  }

  // ── Phase "Later Later": Interactive New-User Spotlight Onboarding Tour ───
  const TOUR_KEY = "lanmap_tour_done_v1";
  const TOUR_STEPS = [
    { sel: "#tab-map", titleKey: "v47TourS1Title", titleFb: "🗺️ Interactive Topology Map", bodyKey: "v47TourS1Body", bodyFb: "Drag devices, inspect links, view live Wi-Fi heatmaps, and click any device to open the Inspector." },
    { sel: "#tab-table", titleKey: "v76TourDevTitle", titleFb: "📋 Devices", bodyKey: "v76TourDevBody", bodyFb: "Every device on the map as a sortable table, with site, building, room and floor columns. Choose the columns with the Columns button." },
    { sel: "#v61-omni-btn", titleKey: "v47TourS2Title", titleFb: "🔍 Command Palette (Ctrl+K / ⌘K)", bodyKey: "v47TourS2Body", bodyFb: "Press Ctrl+K, ⌘K, or / anywhere to instantly jump to any IP, MAC, tab, setting, or NOC action." },
    { sel: "#tab-audit", titleKey: "v47TourS4Title", titleFb: "🛡️ Audit, Security & Compliance", bodyKey: "v47TourS4Body", bodyFb: "Review the Network Event Timeline, Firewall VLAN Matrix, Canary Port Trap, CVE Radar, and Cable Book." },
    { sel: "#tab-flows", titleKey: "v47TourS5Title", titleFb: "⚡ Visual Automation & Flows", bodyKey: "v47TourS5Body", bodyFb: "Build drag-and-drop self-healing workflows, Wake-on-LAN boot sequences, and SSH Key Vault scripts." },
    { sel: "#tab-rmm", titleKey: "v76TourRmmTitle", titleFb: "🖥️ RMM Endpoints", bodyKey: "v76TourRmmBody", bodyFb: "Install the Z9 Control Center agent on Windows, macOS and Linux computers to see their health, software and updates, and to open a remote terminal or desktop." },
    { sel: "#tab-tools", titleKey: "v47TourS3Title", titleFb: "🧰 Dedicated Tools & Print Studio", bodyKey: "v47TourS3Body", bodyFb: "Access NOC utilities, the live QR & Cable Label Print Studio, Daily Guest Wi-Fi QR rotation, and Local AI Copilot." },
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

    const onKey = (e) => { if (e.key === "Escape") { e.stopPropagation(); finish(); } };
    const finish = () => {
      try { localStorage.setItem(TOUR_KEY, "1"); } catch (_) {}
      window.removeEventListener("keydown", onKey, true);
      ov.remove();
    };
    window.addEventListener("keydown", onKey, true);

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
        pop.style.transform = "";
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
    // The setup wizard reloads the page when it finishes; it leaves this flag so the tour runs once after that.
    let pending = false;
    try { pending = sessionStorage.getItem("lanmap_tour_pending_v1") === "1"; sessionStorage.removeItem("lanmap_tour_pending_v1"); } catch (_) {}
    if (pending) setTimeout(() => startOnboardingTour(false), 1500);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();;

/* ═══ formerly lannoc-v61.js ═══ */
/* Z9 Control Center Phase 20 (v61) UI Module:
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
  const toast = (msg, ms = 2600) => (C.toast ? C.toast(msg, ms) : (window.showToast ? window.showToast(msg) : console.log("[Z9 Control Center]", msg)));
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
    ["warranties", "v61OmniGrpWar", "Warranties", "shield"],
    ["wiki", "v61OmniGrpWiki", "Runbook Wiki", "book"],
    ["flows", "v61OmniGrpFlows", "Automation Flows", "zap"],
    ["alerts", "v61OmniGrpAlerts", "Alerts & Events", "bell"],
    ["customers", "v61OmniGrpCust", "Customers & Sites", "building"],
    ["settings", "v61OmniGrpSet", "Settings Cards", "settings"],
  ];

  const showCard = (id) => {
    const card = document.getElementById(id);
    if (!card) return;
    card.scrollIntoView({ behavior: "smooth", block: "center" });
    card.style.outline = "2px solid var(--accent, #0ea5e9)";
    setTimeout(() => { card.style.outline = ""; }, 1800);
  };

  function openSettingsCard(id, cat) {
    document.getElementById("tab-settings")?.click();
    setTimeout(() => {
      const target = document.getElementById(id);
      // Open the category the card is really in; "all" if it has none, so it is never hidden.
      window._openSettingsCategory?.((target && (target.dataset.settingsCat || target.dataset.v26Cat)) || cat || "all");
      setTimeout(() => showCard(id), 200);
    }, 120);
  }

  function jumpToOmniItem(item) {
    if (!item || !item.action) return;
    closeOmniModal();
    hideMspView();
    const open = {
      focus_device: () => window.LanMapJump.toDevice(item.id),
      open_rmm_agent: () => window.LanMapRmmConsole?.openAgent(item.id),
      open_customer: () => window.LanMapRmmConsole?.openCustomer(item.id),
      open_wiki: () => window.LanMapV60?.openEnterpriseOpsModal("wiki", item.id),
      open_ticket: () => window.LanMapV60?.openEnterpriseOpsModal("tickets", item.id),
      open_flow: () => { document.getElementById("tab-flows")?.click(); setTimeout(() => window.LanMapFlowBuilder.open(item.id), 150); },
      open_audit_card: () => { document.getElementById("tab-audit")?.click(); setTimeout(() => showCard(item.id), 600); },
      open_settings_card: () => openSettingsCard(item.id, item.cat),
    }[item.action];
    open?.();
  }

  // The states the server names; others (written by hand, or by another system) are shown as they are.
  const omniStatus = (s) => ({
    online: () => t("v61Online", "online"), offline: () => t("v61Offline", "offline"), open: () => t("v61Open", "open"),
    in_progress: () => t("v47StInProgress", "In Progress"), pending: () => t("v87StPending", "Pending"),
    resolved: () => t("v61StResolved", "resolved"), closed: () => t("v61StClosed", "closed"), completed: () => t("v61StClosed", "closed"),
    critical: () => t("v61Critical", "critical"), warning: () => t("v83SevWarn", "warning"), info: () => t("v83SevInfo", "info"),
    enabled: () => t("v37TotpOn", "Enabled"), disabled: () => t("v37TotpOff", "Disabled"),
    expired: () => t("v83SevExpired", "expired"), expiring_soon: () => t("v61StExpiring", "expires soon"),
    compliant: () => t("v61StCompliant", "compliant"), noncompliant: () => t("v61StNoncompliant", "not compliant"),
  }[s]?.() ?? s);
  const fill = (text, params) => String(text).replace(/\{(\w+)\}/g, (m, k) => (k in params ? params[k] : m));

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
      if (card.dataset.settingsCat === "retired") return; // its devices are in the Network devices card
      const head = card.querySelector(".settings-card-head h2, .settings-card-head h3") || card.querySelector("h2, h3");
      let title = "";
      if (head) { const c = head.cloneNode(true); c.querySelectorAll("svg").forEach((x) => x.remove()); title = c.textContent; }
      title = title.replace(/\s+/g, " ").trim().slice(0, 90);
      if (!title) return;
      const extra = [...card.querySelectorAll("input[placeholder], option")].map((e) => e.placeholder || e.textContent).join(" ");
      // data-search-words: extra words a card can be found by that are not written on it.
      const hay = (card.textContent + " " + extra + " " + card.id + " " + (card.dataset.searchWords || "")).toLowerCase();
      // A card that has every word comes first; with three or more words, one that misses a single word still
      // shows, lower down ("dns zones gemini" still finds the DNS Zones card).
      const missing = toks.filter((tk) => !hay.includes(tk)).length;
      if (missing > (toks.length >= 3 ? 1 : 0)) return;
      const tl = title.toLowerCase();
      const score = missing * 3 + (toks.every((tk) => tl.includes(tk)) ? 0 : (toks.some((tk) => tl.includes(tk)) ? 1 : 2));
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
  let _omniSeq = 0;
  async function runOmniQuery(q) {
    const out = document.getElementById("v61-omni-results");
    if (!out) return;
    const seq = ++_omniSeq; // an answer to an earlier text may come after the one to the last text
    out.innerHTML = `<div class="hint" style="padding:14px;text-align:center">${esc(t("v61OmniSearching", "Searching across Z9 Control Center..."))}</div>`;
    try {
      const res = await fetchJson("/api/v61/omni-search?limit=8&q=" + encodeURIComponent(q || ""), { headers: C.rmmHeaders() });
      if (seq !== _omniSeq) return;
      const groups = res.groups || {};
      (groups.devices || []).forEach((it) => {
        if (it.category) it.subtitle = [it.subtitle, window.LanMapApp?.categoryLabel?.(it.category) || it.category].filter(Boolean).join(" · ");
      });
      const local = searchSettingsCards(q, 10);
      const audit = (groups.settings || []).filter((it) => it.action === "open_audit_card")
        .map((it) => ({ ...it, title: it.id === "v59-dnsbl-audit-card" ? t("v59DnsblTitle", it.title) : it.title }));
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
                <button type="button" class="v61-omni-item" data-grp="${esc(key)}" data-idx="${idx}" ${it.action ? "" : "disabled"}
                  style="display:flex;justify-content:space-between;align-items:center;gap:10px;width:100%;text-align:left;padding:8px 10px;border-radius:8px;border:1px solid var(--border,#334155);background:var(--panel-2,#111827);color:var(--text,#e2e8f0);cursor:${it.action ? "pointer" : "default"}">
                  <div style="min-width:0">
                    <div style="font-weight:600;font-size:12.5px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(it.title)}</div>
                    ${it.subtitle ? `<div class="hint" style="font-size:11px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(it.subtitle)}</div>` : ""}
                  </div>
                  ${it.status ? `<span class="badge ${["online", "compliant"].includes(it.status) ? "ok" : (["offline", "critical", "expired", "noncompliant"].includes(it.status) ? "err" : "")}" style="font-size:10px;flex-shrink:0">${esc(omniStatus(it.status))}</span>` : ""}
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
      if (seq !== _omniSeq) return;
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

  // atStart: opened as the start page. Somebody who may not see it gets the map instead.
  async function openMspDashboard({ atStart = false } = {}) {
    // Hide all other standard views cleanly
    ["map-subbar", "map-view", "table-view", "rack-view", "ipam-view", "zigbee-view", "services-view",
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
      const mQ = window._mspBillingMonth ? `?month=${encodeURIComponent(window._mspBillingMonth)}` : "";
      const [dash, billing] = await Promise.all([
        fetchJson("/api/v61/msp-dashboard", { headers: C.rmmHeaders() }),
        // The billing module can be switched off on its own; the rest of the page doesn't need it.
        fetchJson(`/api/v61/msp-billing/summary${mQ}`, { headers: C.rmmHeaders() }).catch((e) => { window._mspBillingMonth = ""; return { failed: e.message }; }),
      ]);
      const fl = dash.fleet || {};
      const pa = dash.patching || {};
      const se = dash.security || {};
      const op = dash.operations || {};
      const custs = dash.customers || [];
      const bRows = billing.customers || [];
      // null: no endpoint has reported it yet
      const pct = (v) => (v == null ? "—" : `${v}%`);
      const custName = (c, name) => name || (c.customer_id === "default" ? t("v61NoCustomer", "No customer") : c.customer_id);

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
            pct(pa.patch_compliance_pct),
            `${pa.agents_needing_updates ?? 0} ${t("v61NeedUpdates", "need updates")}`,
            pa.patch_compliance_pct == null ? "#94a3b8" : (pa.not_updated_pct || 0) > 20 ? "#ef4444" : ((pa.not_updated_pct || 0) > 0 ? "#f59e0b" : "#22c55e")
          )}
          ${kpiCard(
            t("v61KpiFleet", "Managed Endpoints"),
            `${fl.online_agents ?? 0} / ${fl.total_agents ?? 0}`,
            `${fl.offline_agents ?? 0} ${t("v61Offline", "offline")} · ${fl.stale_agents_7d ?? 0} ${t("v61Stale7d", "stale (>7d)")} · ${fl.mdm_devices ?? 0} MDM`,
            "#0ea5e9"
          )}
          ${kpiCard(
            t("v61KpiSec", "AV & Disk Encryption"),
            pct(se.encryption_compliant_pct),
            `AV ${pct(se.av_protected_pct)} · ${se.active_critical_alerts ?? 0} ${t("v61CritAlerts", "critical alerts")}`,
            se.encryption_compliant_pct == null ? "#94a3b8" : se.encryption_compliant_pct < 80 ? "#f59e0b" : "#22c55e"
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
                  <strong style="font-size:13px">${esc(custName(c, c.name))}</strong>
                  <span class="badge ${c.status === "healthy" ? "ok" : (c.status === "critical" ? "err" : "")}">${pct(c.health_score)}</span>
                </div>
                <div class="hint" style="font-size:11.5px;margin-top:6px">
                  ${c.online}/${c.agents} ${esc(t("v61Online", "online"))} · ${esc(t("v61PatchShort", "Patches"))} ${pct(c.patch_compliance_pct)} · ${c.open_tickets} ${esc(t("v61TicketsShort", "tickets"))}
                </div>
              </div>`).join("") : `<div class="hint">${esc(t("v61NoCustomers", "No customers or enrolled RMM agents yet. Enroll an endpoint in RMM to populate live fleet health."))}</div>`}
          </div>
        </div>

        ${billing.failed ? `<div class="hint">${esc(t("v61BillTitle", "Multi-Tenant MSP Billing & Asset Seat Summary"))}: ${esc(billing.failed)}</div>` : `
        <div style="background:var(--panel,#0f172a);border:1px solid var(--border,#334155);border-radius:12px;padding:14px">
          <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px">
            <div>
              <strong style="font-size:13.5px">${ico("file", 15)} ${esc(t("v61BillTitle", "Multi-Tenant MSP Billing & Asset Seat Summary"))} (${esc(billing.month || "")})</strong>
              <div class="hint" style="font-size:11.5px">${billing.total_seats || 0} ${esc(t("v61TotalSeats", "billable seats"))} · ${esc(t("v61EstMonthly", "Est. Monthly Total"))}: <strong>${Number(billing.grand_total || 0).toFixed(2)} ${esc(billing.currency || "EUR")}</strong></div>
            </div>
            <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
              ${Array.isArray(billing.available_months) && billing.available_months.length > 1 ? `
                <select id="v61-bill-month" class="btn xs" style="width:auto" aria-label="${esc(t("v61BillTitle", "Multi-Tenant MSP Billing & Asset Seat Summary"))}">
                  ${billing.available_months.map((m) => `<option value="${esc(m)}" ${m === billing.month ? "selected" : ""}>${esc(m)}</option>`).join("")}
                </select>` : ""}
              ${billing.is_snapshot ? "" /* the prices of that month: saving them would change today's */ : `<button type="button" class="btn xs" id="v61-bill-rates-tog">${ico("settings", 12)} ${esc(t("v62BillRatesBtn", "Billing Rates"))}</button>`}
              <button type="button" class="btn xs primary" id="v61-bill-csv">${esc(t("v61BillExportCsv", "Export Billing CSV"))}</button>
              <button type="button" class="btn xs" id="v61-bill-print">${esc(t("v61BillPrint", "Print / PDF"))}</button>
            </div>
          </div>
          <div id="v61-bill-rates-box" style="display:none;margin-bottom:12px;padding:10px;border:1px solid var(--border,#334155);border-radius:8px;background:var(--panel-2,#111827)">
            <div style="font-size:11.5px;font-weight:600;margin-bottom:6px">${esc(t("v62BillRatesHead", "Monthly Unit Prices per Seat"))}</div>
            <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:8px;align-items:end;font-size:11.5px">
              <label>${esc(t("v61BrCurrency", "Currency"))}<input id="v61-br-cur" type="text" value="${esc(billing.currency || "EUR")}" style="width:100%" /></label>
              <label>${esc(t("v61BrServer", "Server"))}<input id="v61-br-srv" type="number" step="0.5" min="0" value="${Number(billing.rates?.server ?? 25)}" style="width:100%" /></label>
              <label>${esc(t("v61BrWks", "Workstation"))}<input id="v61-br-wks" type="number" step="0.5" min="0" value="${Number(billing.rates?.workstation ?? 8)}" style="width:100%" /></label>
              <label>${esc(t("v61BillNet", "Network Gear"))}<input id="v61-br-net" type="number" step="0.5" min="0" value="${Number(billing.rates?.network_gear ?? 12)}" style="width:100%" /></label>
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
                  <th style="padding:6px 8px">MDM</th>
                  <th style="padding:6px 8px">${esc(t("v61BillSeats", "Seats"))}</th>
                  <th style="padding:6px 8px;text-align:right">${esc(t("v61BillTotal", "Monthly"))} (${esc(billing.currency || "EUR")})</th>
                </tr>
              </thead>
              <tbody>
                ${bRows.length ? bRows.map((r) => `
                  <tr style="border-bottom:1px solid rgba(148,163,184,0.12)">
                    <td style="padding:6px 8px;font-weight:600">${esc(custName(r, r.customer_name))}</td>
                    <td style="padding:6px 8px">${r.servers}</td>
                    <td style="padding:6px 8px">${r.workstations}</td>
                    <td style="padding:6px 8px">${r.network_gear}</td>
                    <td style="padding:6px 8px">${r.mdm_devices}</td>
                    <td style="padding:6px 8px"><strong>${r.total_seats}</strong></td>
                    <td style="padding:6px 8px;text-align:right;font-weight:700">${Number(r.monthly_total || 0).toFixed(2)}</td>
                  </tr>`).join("") : `<tr><td colspan="7" class="hint" style="padding:10px">${esc(t("v61BillEmpty", "No billable assets recorded yet."))}</td></tr>`}
              </tbody>
            </table>
          </div>
        </div>`}
      `;

      view.querySelector("#v61-msp-ref")?.addEventListener("click", () => openMspDashboard());
      view.querySelector("#v61-msp-omni")?.addEventListener("click", () => openOmniModal(""));
      view.querySelector("#v61-msp-go-map")?.addEventListener("click", () => { hideMspView(); document.getElementById("tab-map")?.click(); });
      view.querySelector("#v61-bill-month")?.addEventListener("change", (ev) => {
        window._mspBillingMonth = ev.target.selectedIndex ? ev.target.value : ""; // the first one is this month
        openMspDashboard();
      });
      // Fetched with the picked role, so the file holds the same customers as the table.
      view.querySelector("#v61-bill-csv")?.addEventListener("click", async () => {
        try {
          const mq = billing.month ? `?month=${encodeURIComponent(billing.month)}` : "";
          const r = await fetch(`/api/v61/msp-billing/export.csv${mq}`, { headers: C.rmmHeaders() });
          if (!r.ok) throw C.errorFrom(await r.json().catch(() => null), r.status);
          C.saveFile(`z9-msp-billing-${billing.month}.csv`, await r.blob());
        } catch (e) { toast(e.message, "err"); }
      });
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
              mdm_device: Number(view.querySelector("#v61-br-mdm")?.value || 0),
            }),
          });
          toast(t("v61Saved", "Saved"));
          openMspDashboard();
        } catch (e) { toast(e.message); }
      });
      view.querySelectorAll(".v61-cust-card").forEach((c) => c.addEventListener("click", () => {
        hideMspView();
        window.LanMapRmmConsole?.openCustomer(c.dataset.cid === "default" ? "-" : c.dataset.cid); // "-": without a customer
      }));
      window.dispatchEvent(new Event("lanmap:msp-rendered"));  // other modules add their sections
    } catch (err) {
      if (atStart) {
        hideMspView();
        document.getElementById("tab-map")?.click();
        return;
      }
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
    btn.addEventListener("click", () => openMspDashboard());
    mapTab.parentNode.insertBefore(btn, mapTab.nextSibling);

    // Hide it whenever any other tab is clicked, also one that is added later (RMM)
    document.addEventListener("click", (ev) => {
      const tb = ev.target.closest?.(".tab-btn");
      if (tb && tb.id !== "tab-msp") hideMspView();
    }, true);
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
      card.dataset.v26Cat = "customization";
      card.dataset.settingsCat = "customization";
      grid.appendChild(card);
      window._refreshSettingsHub?.();
    }
    let cfg = { default_home_view: "map" };
    try { cfg = await fetchJson("/api/v61/home-view"); } catch (_) {}
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>${ico("shield", 16)} ${esc(t("v61HomeViewTitle", "Default Home View (LAN Map vs MSP Command Dashboard)"))}</h3>
      </div>
      <div class="hint" style="font-size:12px;margin-bottom:8px">${esc(t("v61HomeViewDesc", "Choose which landing page opens first when launching Z9 Control Center. You can switch anytime using the top Map / MSP tabs."))}</div>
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
    card.querySelector("#v61-hv-open")?.addEventListener("click", () => openMspDashboard());
  }

  const DAY_KEYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];
  const dayName = (d) => new Intl.DateTimeFormat(window.LanMapI18n?.getLang?.() || "en", { weekday: "short", timeZone: "UTC" }).format(new Date(Date.UTC(2024, 0, 1 + DAY_KEYS.indexOf(d))));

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
    const perMonth = (x) => fill(t("v61PerMonth", "{kwh} kWh / {cost} per month"), { kwh: x.monthly_kwh_saved || 0, cost: `${x.monthly_cost_saved || 0} ${tot.currency || "EUR"}` });
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>${ico("zap", 16)} ${esc(t("v61GreenTitle", "Off-Hours Power Savings Calculator"))}</h3>
        <span class="badge ok">${esc(perMonth(tot))}</span>
      </div>
      <div class="hint" style="font-size:12px;margin-bottom:8px">${esc(t("v61GreenDesc", "Works out what switching devices off outside working hours would save in kWh, cost and CO₂. With the box ticked, Z9 also shuts them down through its agent and wakes them with Wake-on-LAN."))}</div>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:6px;margin-bottom:8px">
        <input type="text" id="v61-grn-name" placeholder="${esc(t("v61GreenNamePh", "Schedule name"))}" />
        <input type="text" id="v61-grn-targets" placeholder="${esc(t("v61GreenTargetsPh", "MACs or Hostnames (comma-sep)"))}" />
        <input type="time" id="v61-grn-off" value="20:00" title="${esc(t("v61GreenOff", "Off from"))}" aria-label="${esc(t("v61GreenOff", "Off from"))}" />
        <input type="time" id="v61-grn-on" value="07:00" title="${esc(t("v61GreenOn", "On again from"))}" aria-label="${esc(t("v61GreenOn", "On again from"))}" />
        <input type="number" id="v61-grn-watts" value="65" min="1" title="${esc(t("v61GreenWatts", "Watts per device"))}" aria-label="${esc(t("v61GreenWatts", "Watts per device"))}" />
        <div style="grid-column:1/-1;display:flex;gap:10px;flex-wrap:wrap;font-size:12px" id="v61-grn-days">
          ${DAY_KEYS.map((d, i) => `<label class="check-row" style="margin:0"><input type="checkbox" value="${d}" ${i < 5 ? "checked" : ""} /><span>${esc(dayName(d))}</span></label>`).join("")}
        </div>
        <div style="grid-column:1/-1;display:flex;gap:12px;flex-wrap:wrap;font-size:12px;align-items:center">
          <label class="check-row" style="margin:0"><input type="checkbox" id="v61-grn-exec" /><span>${esc(t("v61GreenExecLbl", "Switch devices automatically (asks confirmation)"))}</span></label>
          <label class="check-row" style="margin:0"><input type="checkbox" id="v61-grn-skip" checked /><span>${esc(t("v61GreenSkipUse", "Skip devices in use"))}</span></label>
        </div>
        <button type="button" class="btn xs primary" id="v61-grn-add">+ ${esc(t("v61GreenAdd", "Add Schedule"))}</button>
      </div>
      <div id="v61-grn-msg" class="hint" style="font-size:11.5px;margin-bottom:6px"></div>
      <div style="display:flex;flex-direction:column;gap:5px">
        ${list.map((s) => `
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 8px;border:1px solid var(--border,#334155);border-radius:8px;font-size:11.5px;flex-wrap:wrap">
            <div>
              <strong>${esc(s.name || (s.targets || []).slice(0, 3).join(", "))}</strong> ${s.execute_enabled ? `<span class="badge" style="background:rgba(34,197,94,.18);color:#86efac">⚡ ${esc(t("v50WsActive", "Active"))}</span>` : ""} · ${esc((s.days || []).map(dayName).join(", "))} · ${esc(s.shutdown_time)} → ${esc(s.wake_time)} · <span title="${esc((s.targets || []).join(", "))}">${esc(fill(t("v61GreenDevs", "Devices: {n}"), { n: (s.targets || []).length }))}</span>
              <span class="badge ok">${esc(perMonth(s.savings || {}))} · ${esc(fill(t("v61PerYearCo2", "{kg} kg CO₂ per year"), { kg: s.savings?.annual_co2_kg_saved || 0 }))}</span>
            </div>
            <div style="display:flex;gap:4px">
              <button type="button" class="btn xs v61-grn-prev" data-id="${esc(s.id)}">${esc(t("gitLibPreviewBtn", "Preview"))}</button>
              <button type="button" class="btn xs v61-grn-del" data-id="${esc(s.id)}" data-name="${esc(s.name || (s.targets || []).slice(0, 3).join(", "))}">✕</button>
            </div>
          </div>`).join("") || `<div class="hint" style="font-size:11.5px">${esc(t("v61GreenEmpty", "No green power schedules yet."))}</div>`}
      </div>`;
    card.querySelector("#v61-grn-add")?.addEventListener("click", async () => {
      const execOn = !!card.querySelector("#v61-grn-exec")?.checked;
      const payload = {
        name: card.querySelector("#v61-grn-name")?.value || "",
        targets: card.querySelector("#v61-grn-targets")?.value || "",
        shutdown_time: card.querySelector("#v61-grn-off")?.value || "20:00",
        wake_time: card.querySelector("#v61-grn-on")?.value || "07:00",
        days: [...card.querySelectorAll("#v61-grn-days input:checked")].map((x) => x.value),
        watts_per_device: Number(card.querySelector("#v61-grn-watts")?.value || 65),
        execute_enabled: execOn,
        skip_in_use: !!card.querySelector("#v61-grn-skip")?.checked,
      };
      try {
        const hdrs = execOn ? await window.LanMapCore.stepUpHeaders(t("v61GreenTitle", "Off-Hours Power Savings Calculator")) : authHeaders();
        if (execOn && !hdrs) return;
        await fetchJson("/api/v61/green-energy/save", { method: "POST", headers: hdrs, body: JSON.stringify(payload) });
        toast(t("v61Saved", "Saved"));
        renderGreenEnergySettingsCard();
      } catch (e) { toast(e.message); }
    });
    card.querySelectorAll(".v61-grn-prev").forEach((b) => b.addEventListener("click", async () => {
      const msg = card.querySelector("#v61-grn-msg");
      try {
        const [rOff, rOn] = await Promise.all([
          fetchJson("/api/v61/green-energy/run", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: b.dataset.id, action: "shutdown", dry_run: true }) }),
          fetchJson("/api/v61/green-energy/run", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: b.dataset.id, action: "wake", dry_run: true }) }),
        ]);
        const how = { wol: "Wake-on-LAN", rmm_shutdown: "✓" };
        const fmt = (arr) => (arr || []).map((x) => `${x.target} (${how[x.method] || window.LanMapCore.serverText(x.detailKey, x.detail, x.detailParams)})`).join(", ");
        if (msg) msg.textContent = `🔍 ${t("v61GreenOff", "Off from")}: ${fmt(rOff.results)} · ${t("v61GreenOn", "On again from")}: ${fmt(rOn.results)}`;
      } catch (e) { if (msg) msg.textContent = "❌ " + e.message; }
    }));
    card.querySelectorAll(".v61-grn-del").forEach((b) => b.addEventListener("click", async () => {
      if (!(await window.LanMapCore.askDelete(b.dataset.name))) return;
      try {
        await fetchJson("/api/v61/green-energy/delete", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: b.dataset.id }) });
        renderGreenEnergySettingsCard();
      } catch (e) { toast(e.message); }
    }));
  }

  const fmtTime = (ts) => window.LanMapI18n?.formatDateTime?.(ts) || String(ts || "").slice(0, 19).replace("T", " ");

  // What came with a bundle: open tickets, devices and the audit log of that site.
  function airgapSiteHtml(r) {
    const list = (title, rows) => (rows.length ? `<div style="font-weight:700;margin-top:6px">${esc(title)} (${rows.length})</div>
      <div style="max-height:220px;overflow:auto;border:1px solid var(--border,#334155);border-radius:6px;padding:4px 8px">${rows.map((x) => `<div>${esc(x.filter(Boolean).join(" · "))}</div>`).join("")}</div>` : "");
    return list(t("v69MobOpenTkts", "Open tickets"), r.tickets.map((x) => [x.title, x.hostname, x.priority]))
      + list(t("v61AirgapLog", "Audit log"), r.audit.map((x) => [fmtTime(x.ts), x.actor, x.action, x.detail || x.name || x.hostname || x.agent_id || x.raw]))
      + list(t("v69MobDevices", "Devices"), r.devices.map((x) => [x.label, x.ip, x.mac, x.category && (window.LanMapApp?.categoryLabel?.(x.category) || x.category)]));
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
    try { sitesData = await fetchJson("/api/v61/airgap/sites", { headers: C.rmmHeaders() }); } catch (e) { sitesData.failed = e.message; }
    const sites = sitesData.sites || [];
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>${ico("hardDrive", 16)} ${esc(t("v61AirgapTitle", "Audit Bundles from Sites Without Internet"))}</h3>
        <span class="badge">${sites.length} ${esc(t("v61AirgapSites", "imported sites"))}</span>
      </div>
      <div class="hint" style="font-size:12px;margin-bottom:8px">${esc(t("v61AirgapDesc", "Export a SHA-256 verifiable USB Audit-Pull bundle from an air-gapped Z9 Control Center instance, or import a bundle here for centralized auditing."))}</div>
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
              <span class="hint">· ${esc(fill(t("v61AirgapCounts", "Devices: {n} · audit entries: {a}"), { n: s.node_count || 0, a: s.audit_entry_count || 0 }))} · v${esc(s.app_version || "")}</span>
            </div>
            <span style="display:inline-flex;gap:4px;align-items:center">
              <span class="hint" style="font-size:10.5px">${esc(fmtTime(s.exported_at))}</span>
              <button type="button" class="btn xs" data-ag-view="${esc(s.site_id)}">${esc(t("v75AttView", "View"))}</button>
              <button type="button" class="btn xs" data-ag-del="${esc(s.site_id)}" data-name="${esc(s.site_tag)}" title="${esc(t("deleteBtn", "Delete"))}" aria-label="${esc(t("deleteBtn", "Delete"))}">✕</button>
            </span>
            <div data-ag-body="${esc(s.site_id)}" hidden style="flex-basis:100%"></div>
          </div>`).join("") || `<div class="hint" style="font-size:11.5px">${esc(sitesData.failed || t("v61AirgapNone", "No air-gapped remote site bundles imported yet."))}</div>`}
      </div>`;
    card.querySelector("#v61-ag-export")?.addEventListener("click", async () => {
      const tag = (card.querySelector("#v61-ag-tag")?.value || "airgap-site").trim();
      try {
        const bundle = await fetchJson("/api/v61/airgap/export-audit?site_tag=" + encodeURIComponent(tag), { headers: C.rmmHeaders() });
        C.saveFile(`z9-usb-audit-${tag.replace(/[^a-z0-9_-]/gi, "_")}.json`, new Blob([JSON.stringify(bundle, null, 2)], { type: "application/json" }));
        toast(t("v61AirgapExported", "SHA-256 verified USB Audit Bundle downloaded"));
      } catch (e) { toast(e.message); }
    });
    card.querySelectorAll("[data-ag-view]").forEach((b) => b.addEventListener("click", async () => {
      const box = [...card.querySelectorAll("[data-ag-body]")].find((x) => x.dataset.agBody === b.dataset.agView);
      if (!box.hidden) { box.hidden = true; return; }
      try {
        box.innerHTML = airgapSiteHtml(await fetchJson("/api/v61/airgap/site?id=" + encodeURIComponent(b.dataset.agView), { headers: C.rmmHeaders() }));
        box.hidden = false;
      } catch (e) { toast(e.message, "err"); }
    }));
    card.querySelectorAll("[data-ag-del]").forEach((b) => b.addEventListener("click", async () => {
      if (!(await window.LanMapUI.confirm(fill(t("v90DelQ", "Delete {name}?"), { name: b.dataset.name }), { danger: true }))) return;
      try {
        await fetchJson("/api/v61/airgap/delete", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: b.dataset.agDel }) });
        renderAirgapSettingsCard();
      } catch (e) { toast(e.message, "err"); }
    }));
    card.querySelector("#v61-ag-file")?.addEventListener("change", async (ev) => {
      const f = ev.target.files?.[0];
      if (!f) return;
      try {
        const txt = await f.text();
        let obj;
        try { obj = JSON.parse(txt); } catch (_) { throw new Error(t("v61AirgapBad", "This is no complete Z9 audit bundle, or it was changed after the export.")); }
        const res = await fetchJson("/api/v61/airgap/import-audit", { method: "POST", headers: authHeaders(), body: JSON.stringify(obj) });
        toast(fill(t("v61AirgapImported", "Imported {site}; the checksum matches"), { site: res.site?.site_tag || "" }));
        renderAirgapSettingsCard();
      } catch (e) { toast(e.message, 6000); }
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
        if (!location.hash.includes("wallboard")) setTimeout(() => openMspDashboard({ atStart: true }), 350);
      }
    } catch (_) {}
  }

  window.LanMapV61 = { openOmniModal, openMspDashboard, openSettingsCard };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(init, 250));
  else setTimeout(init, 250);

  window.LanMapHelp.registerTopic("studio", "v90HelpTStudio", "QR & cable print studio", [["v90HelpStudio1", "Make printable QR labels for devices, racks and cables, with a live preview of the sheet before you print."]]);
  window.LanMapHelp.registerTopic("guestwifi", "v90HelpTGuestWifi", "Guest Wi-Fi & QR", [["v90HelpGuestWifi1", "Create a new guest Wi-Fi password every day or when you want, sent to your router through its API (OpenWrt, ASUSWRT, UniFi, Omada, MikroTik, Fritz!Box, Zyxel)."], ["v90HelpGuestWifi2", "Open Lobby / Print Poster shows the QR code guests scan to join."]]);
})();;
