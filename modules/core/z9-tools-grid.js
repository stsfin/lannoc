/* Z9 Control Center — The first page of the Tools tab: a card with a button for each tool of the other pages. */
(() => {
  "use strict";

  const { t, esc, rmmHeaders, errorFrom, saveFile, press } = window.LanMapCore;
  const { linksHtml, wireLinks } = window.LanMapToolsTab;

  // Opens a tab and scrolls to one of its cards.
  function goTo(tabId, cardId) {
    document.getElementById(tabId)?.click();
    setTimeout(() => document.getElementById(cardId)?.scrollIntoView({ behavior: "smooth", block: "center" }), 180);
  }

  async function downloadCompliancePack() {
    const r = await fetch("/api/v44/compliance-pack", { headers: rmmHeaders() });
    if (!r.ok) throw errorFrom(await r.json().catch(() => null), r.status);
    const name = (/filename="?([^";]+)/.exec(r.headers.get("Content-Disposition") || "") || [])[1];
    saveFile(name || "z9-compliance-pack.zip", await r.blob());
  }

  const tools = () => [
      { id: "tt", icon: "🕰️", title: t("v42TimeTravel", "Topology Time-Travel"), desc: t("v47UtilTtDesc", "Scrub historical topology snapshots and compare changes over time."), deps: [{ key: "v26CatBackups", label: "Alerts, Backups & Reports", cat: "backups" }], btnLabel: `▶ ${t("v56BtnOpenModal", "Open Modal")}`, run: () => window.LanMapFeatures.open("timetravel", () => window.LanMapTimeTravel.open()) },
      { id: "pt", icon: "📡", title: t("v42PathTracer", "Visual Path & Hop Tracer"), desc: t("v47UtilPtDesc", "Trace L2/L3 hops between any two devices on your topology."), deps: [{ key: "v42DepDiscNet", label: "Discovery & Networks", cat: "discovery" }, { key: "v42DepSnmpSw", label: "SNMP & Switches", cat: "network" }], btnLabel: `▶ ${t("v56BtnOpenModal", "Open Modal")}`, run: () => window.LanMapFeatures.open("pathtrace", () => window.LanMapPathTrace.open()) },
      { id: "suite", icon: "🛠", title: t("nocSuiteTitle", "Z9 Control Center Operations Suite"), desc: t("v47UtilSuiteDesc", "Port Scanner, Ping/Traceroute, Subnet/CIDR Planner & DNS Lookup."), deps: [{ key: "v42DepDiscNet", label: "Discovery & Networks", cat: "discovery" }], btnLabel: `▶ ${t("v56BtnOpenSuite", "Open Suite")}`, run: () => window.LanMapFeatures.open("suite", () => window.LanMapNocSuite.open()) },
      { id: "ai", icon: "🤖", title: t("v45AiModalTitle", "Local AI / Ollama Z9 Copilot"), desc: t("v47UtilAiDesc", "Query live topology, open ports, and events using your 100% local Ollama model."), deps: [{ key: "v45CatAi", label: "Local AI & Copilot", cat: "ai" }], btnLabel: `▶ ${t("v56BtnOpenCopilot", "Open Copilot")}`, run: () => window.LanMapFeatures.open("copilot", () => window.LanMapCopilot.open()) },
      { id: "chaos", icon: "✂️", title: t("v44ChaosTitle", "Chaos / Failover Simulator"), desc: t("v47UtilChaosDesc", "Simulate unplugging routers, switches, or uplinks to test failover."), deps: [{ key: "v42DepFlowsTab", label: "⚡ Flows Tab", tab: "tab-flows" }], btnLabel: `▶ ${t("v56BtnOpenSim", "Open Simulator")}`, run: () => window.LanMapFeatures.open("failover", () => window.LanMapFailoverSim.open()) },
      { id: "risers", icon: "🏢", title: t("v43RisersTitle", "Multi-Floor & Building Risers"), desc: t("v47UtilRisersDesc", "Link switches vertically across floors or buildings with jump portals."), deps: [{ key: "v26CatAppearance", label: "Appearance & Map", cat: "appearance" }], btnLabel: `▶ ${t("v56BtnOpenModal", "Open Modal")}`, run: () => window.LanMapRisers.open() },
      { id: "cmd", icon: "🔍", title: t("cmdPaletteTitle", "Command Palette (Ctrl+K / ⌘K)"), desc: t("v47UtilCmdDesc", "Instant fuzzy search across devices, IPs, MACs, tabs, and NOC actions."), deps: [], btnLabel: `▶ ${t("v56BtnOpenPalette", "Open Palette")}`, run: () => window.LanMapCommandPalette.open() },
      { id: "mobile", icon: "📱", title: t("v43OpenMobile", "Open Mobile View"), desc: t("v47UtilMobileDesc", "Open /mobile for 1-tap WoL, Smart Plug cycle, and outage checks."), deps: [{ key: "v26CatBackups", label: "Alerts, Backups & Reports", cat: "backups" }], btnLabel: `↗ ${t("v56BtnOpenMobile", "Open /mobile")}`, run: () => window.open("/mobile", "_blank", "noopener") },
      { id: "comp", icon: "📦", title: t("v44CompPackBtn", "Compliance & MSP Audit Pack"), desc: t("v47UtilCompDesc", "Download a single ISO 27001 / NIS2 client handoff ZIP bundle."), deps: [{ key: "v33CatRmm", label: "MSP & RMM", cat: "rmm" }, { key: "v26CatBackups", label: "Alerts, Backups & Reports", cat: "backups" }], btnLabel: `⬇ ${t("v47DownloadZipBtn", "Download ZIP")}`, run: downloadCompliancePack },
      { id: "iso", icon: "🧊", title: t("v50IsoTitle", "Isometric 3D-Style Wallboard View"), desc: t("v50IsoDesc", "Launch a sleek isometric room & device status view for Wallboard TV & client demos."), deps: [{ key: "v26CatAppearance", label: "Appearance & Map", cat: "appearance" }], btnLabel: `▶ ${t("v56BtnOpenWallboard", "Open Wallboard")}`, run: () => window.LanMapRoomView.open() },
      { id: "status", icon: "🟢", title: t("v50StatusTitle", "White-Label Public / Internal Status Page"), desc: t("v50StatusDesc", "Read-only Uptime-Kuma-style status page at /status using your Company White-Label Branding, 30-day device uptime bars, and planned maintenance windows."), deps: [{ key: "v26CatBackups", label: "Alerts, Backups & Reports", cat: "backups" }], btnLabel: `↗ ${t("v50StatusOpen", "Open /status")}`, run: () => window.open("/status", "_blank", "noopener") },
      { id: "fuzzy", icon: "🔀", title: t("v51FuzzyTitle", "Match a List Against the Map"), desc: t("v51FuzzyHint", "Paste rows as CSV or JSON, for example from IT Glue, NetBox, Snipe-IT or a spreadsheet. Z9 finds out what each column holds and which device on the map each row is. Nothing is changed."), deps: [{ key: "v45CatAi", label: "Local AI & Copilot", cat: "ai" }], btnLabel: `▶ ${t("v56BtnOpenImporter", "Open Importer")}`, run: () => window.LanMapFeatures.open("listmatch", () => window.LanMapImportMatch.open()) },
      { id: "nlq", icon: "🧠", title: t("v51NlqTitle", "Natural-Language Map Filter"), desc: t("v51NlqPh", "e.g. Show offline devices, Highlight VLAN 20, Find all switches…"), deps: [{ key: "v45CatAi", label: "Local AI & Copilot", cat: "ai" }], btnLabel: `▶ ${t("v56BtnOpenFilter", "Open Filter")}`, run: () => window.LanMapFeatures.open("mapquery", () => window.LanMapMapQuery.open()) },
      { id: "netflow", icon: "🌊", title: t("v52NfTitle", "NetFlow / sFlow / IPFIX Traffic Matrix"), desc: t("v52NfHint", "Zero-dependency UDP collector for router/switch NetFlow v5/v9, IPFIX (:2055) & sFlow (:6343) exports. Highlights top talkers, destination ports, and cross-VLAN conversations."), deps: [{ key: "v34CatTelemetry", label: "Telemetry & Metrics", cat: "telemetry" }], btnLabel: `↗ ${t("v56BtnOpenStats", "Open Stats")}`, run: () => goTo("tab-stats", "v52-netflow-card") },
      { id: "dualpsu", icon: "⚡", title: t("v52RedundToolTitle", "Dual-PSU & UPS A/B Redundancy Planner"), desc: t("v52RedundToolDesc", "Map Rack Designer servers across PDU-A (UPS 1) and PDU-B (UPS 2) and simulate losing a UPS or breaker to catch single-corded SPOFs."), deps: [{ key: "v33CatAutomation", label: "Automation & Power", cat: "automation" }], btnLabel: `↗ ${t("v56BtnOpenRack", "Open Rack")}`, run: () => { document.getElementById("tab-rack")?.click(); setTimeout(() => document.querySelector('[data-rack-tab="designer"]')?.click(), 140); } },
      { id: "ispsla", icon: "📡", title: t("v52IspTitle", "ISP Outage & SLA Dispute Evidence Pack"), desc: t("v52IspHint", "Compile timestamped WAN ping-loss, latency, DOCSIS SNR / Fiber ONT optical dBm, and contracted-vs-actual speed proof ready to attach to ISP support tickets."), deps: [{ key: "v26CatNetwork", label: "Hardware", cat: "network" }], btnLabel: `↗ ${t("v56BtnOpenAudit", "Open Audit")}`, run: () => goTo("tab-audit", "v52-isp-sla-card") },
      { id: "pluginsdk", icon: "🧩", title: t("v53PlugTitle", "Z9 Control Center Plugin SDK (/data/plugins/)"), desc: t("v53PlugHint", "Drop Python plugins into /data/plugins/*.py to add custom vendor pollers, Stats cards, and Visual Flow Builder blocks without modifying core files."), deps: [{ key: "v33CatAutomation", label: "Automation & Power", cat: "automation" }, { key: "v42DepFlowsTab", label: "⚡ Flows Tab", tab: "tab-flows" }], btnLabel: `▶ ${t("v56BtnOpenStudio", "Open SDK Studio")}`, run: () => window.LanMapPlugins.openGuide() },
      { id: "warroom", icon: "🚨", title: t("v53WrTitle", "Live Incident War Room (Multi-User)"), desc: t("v53WrHint", "Coordinate active outages across multiple engineers: assign incident ownership, lock switches/routers to prevent simultaneous reboots, and pin live War Room notes directly onto affected Map nodes."), deps: [{ key: "v34CatBusiness", label: "Business Mode (SQL Multi-User)", cat: "business" }], btnLabel: `↗ ${t("v56BtnOpenAudit", "Open Audit")}`, run: () => goTo("tab-audit", "v53-warroom-card") },
      { id: "wantrace_pcap", icon: "📡", title: t("v62WanTracePcapTitle", "Visual WAN Traceroute & Live PCAP"), desc: t("v62WanTracePcapDesc", "Pinpoint ISP hop latency spikes with visual WAN traceroute and trigger time-boxed BPF packet captures on any RMM agent."), deps: [{ key: "v26CatNetwork", label: "Hardware", cat: "network" }, { key: "v33CatRmm", label: "MSP & RMM", cat: "rmm" }], btnLabel: `↗ ${t("v56BtnOpenModal", "Open Modal")}`, run: () => window.LanMapFeatures.open("wantrace", () => window.LanMapWanTrace.open()) },
  ];

  function draw(box) {
    const list = tools();
    box.innerHTML = `
      <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(275px,1fr));gap:12px">
        ${list.map((x) => `
          <div class="settings-card" style="display:flex;flex-direction:column;justify-content:space-between;gap:10px;margin:0">
            <div>
              <h3 style="margin:0 0 4px;font-size:14.5px">${x.icon} ${esc(x.title)}</h3>
              ${linksHtml(x.deps)}
              <div class="hint" style="font-size:12px;line-height:1.45">${esc(x.desc)}</div>
            </div>
            <button type="button" class="btn xs primary v47-run-tool" data-tid="${x.id}" style="align-self:flex-start">${esc(x.btnLabel)}</button>
          </div>`).join("")}
      </div>`;
    wireLinks(box);
    list.forEach((x) => press(box.querySelector(`[data-tid="${x.id}"]`), x.run));
  }

  window.LanMapToolsTab.addPage({ id: "utilities", order: 10, label: () => `🧭 ${t("v47ToolsUtilTab", "NOC Utilities")}`, draw });
})();
