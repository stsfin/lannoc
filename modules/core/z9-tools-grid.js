/* Z9 Control Center — The first page of the Tools tab: a card with a button for each tool of the other pages. */
(() => {
  "use strict";

  const { t, esc, rmmHeaders, errorFrom, saveFile, press, showCard } = window.Z9Core;
  const { linksHtml, wireLinks } = window.Z9ToolsTab;

  async function downloadCompliancePack() {
    const r = await fetch("/api/v44/compliance-pack", { headers: rmmHeaders() });
    if (!r.ok) throw errorFrom(await r.json().catch(() => null), r.status);
    const name = (/filename="?([^";]+)/.exec(r.headers.get("Content-Disposition") || "") || [])[1];
    saveFile(name || "z9-compliance-pack.zip", await r.blob());
  }

  const tools = () => [
      { id: "tt", icon: "🕰️", title: t("commonTimeTravel", "Topology Time-Travel"), desc: t("toolsUtilTtDesc", "Scrub historical topology snapshots and compare changes over time."), deps: [{ key: "commonCatBackups", label: "Alerts, Backups & Reports", cat: "backups" }], btnLabel: `▶ ${t("toolsBtnOpenModal", "Open Modal")}`, run: () => window.Z9Features.open("timetravel", () => window.Z9TimeTravel.open()) },
      { id: "pt", icon: "📡", title: t("commonPathTracer", "Visual Path & Hop Tracer"), desc: t("toolsUtilPtDesc", "Trace L2/L3 hops between any two devices on your topology."), deps: [{ key: "toolsDepDiscNet", label: "Discovery & Networks", cat: "discovery" }, { key: "toolsDepSnmpSw", label: "SNMP & Switches", cat: "network" }], btnLabel: `▶ ${t("toolsBtnOpenModal", "Open Modal")}`, run: () => window.Z9Features.open("pathtrace", () => window.Z9PathTrace.open()) },
      { id: "suite", icon: "🛠", title: t("nocSuiteTitle", "Z9 Control Center Operations Suite"), desc: t("toolsUtilSuiteDesc", "Port Scanner, Ping/Traceroute, Subnet/CIDR Planner & DNS Lookup."), deps: [{ key: "toolsDepDiscNet", label: "Discovery & Networks", cat: "discovery" }], btnLabel: `▶ ${t("toolsBtnOpenSuite", "Open Suite")}`, run: () => window.Z9Features.open("suite", () => window.Z9NocSuite.open()) },
      { id: "ai", icon: "🤖", title: t("toolsAiModalTitle", "Local AI / Ollama Z9 Copilot"), desc: t("toolsUtilAiDesc", "Query live topology, open ports, and events using your 100% local Ollama model."), deps: [{ key: "commonCatAi", label: "Local AI & Copilot", cat: "ai" }], btnLabel: `▶ ${t("toolsBtnOpenCopilot", "Open Copilot")}`, run: () => window.Z9Features.open("copilot", () => window.Z9Copilot.open()) },
      { id: "chaos", icon: "✂️", title: t("toolsChaosTitle", "Chaos / Failover Simulator"), desc: t("toolsUtilChaosDesc", "Simulate unplugging routers, switches, or uplinks to test failover."), deps: [{ key: "toolsDepFlowsTab", label: "⚡ Flows Tab", tab: "tab-flows" }], btnLabel: `▶ ${t("toolsBtnOpenSim", "Open Simulator")}`, run: () => window.Z9Features.open("failover", () => window.Z9FailoverSim.open()) },
      { id: "cmdb", icon: "🗄️", title: "CMDB", desc: t("cmdbHint", "Devices, endpoints, racks and cables that Z9 knows, and the applications, services and other items that you add. Click one to see its owner, what it needs, what depends on it and its history."), deps: [], btnLabel: `▶ ${t("toolsBtnOpenModal", "Open Modal")}`, run: () => window.Z9CmdbLink.go("") },
      { id: "itam", icon: "📦", title: "ITAM", desc: t("itamHint", "What you own: what it cost, what it is worth today, who has it, and when the warranty ends. Click one to hand it out, take it back or dispose of it."), deps: [], btnLabel: `▶ ${t("toolsBtnOpenModal", "Open Modal")}`, run: () => window.Z9Features.open("sidebar", () => window.Z9ItamPage.open()) },
      { id: "passwords", icon: "🔑", title: t("pwTeam", "Team passwords"), desc: t("pwTeamHint", "Passwords and certificates that several people use, encrypted in the browser. Your own ones are in the menu with your name."), deps: [], btnLabel: `▶ ${t("commonOpenLinkBtn", "Open")}`, run: () => window.Z9Features.open("sidebar", () => window.Z9PasswordsPage.open()) },
      { id: "risers", icon: "🏢", title: t("commonRisersTitle", "Multi-Floor & Building Risers"), desc: t("toolsUtilRisersDesc", "Link switches vertically across floors or buildings with jump portals."), deps: [{ key: "commonCatAppearance", label: "Appearance & Map", cat: "appearance" }], btnLabel: `▶ ${t("toolsBtnOpenModal", "Open Modal")}`, run: () => window.Z9Risers.open() },
      { id: "cmd", icon: "🔍", title: t("cmdPaletteTitle", "Command Palette (Ctrl+K / ⌘K)"), desc: t("toolsUtilCmdDesc", "Instant fuzzy search across devices, IPs, MACs, tabs, and NOC actions."), deps: [], btnLabel: `▶ ${t("toolsBtnOpenPalette", "Open Palette")}`, run: () => window.Z9CommandPalette.open() },
      { id: "mobile", icon: "📱", title: t("toolsOpenMobile", "Open Mobile View"), desc: t("toolsUtilMobileDesc", "Open /mobile for 1-tap WoL, Smart Plug cycle, and outage checks."), deps: [{ key: "commonCatBackups", label: "Alerts, Backups & Reports", cat: "backups" }], btnLabel: `↗ ${t("toolsBtnOpenMobile", "Open /mobile")}`, run: () => window.open("/mobile", "_blank", "noopener") },
      { id: "comp", icon: "📦", title: t("reportCompPackBtn", "Compliance & MSP Audit Pack"), desc: t("toolsUtilCompDesc", "Download a single ISO 27001 / NIS2 client handoff ZIP bundle."), deps: [{ key: "commonCatRmm", label: "MSP & RMM", cat: "rmm" }, { key: "commonCatBackups", label: "Alerts, Backups & Reports", cat: "backups" }], btnLabel: `⬇ ${t("toolsDownloadZipBtn", "Download ZIP")}`, run: downloadCompliancePack },
      { id: "iso", icon: "🧊", title: t("toolsIsoTitle", "Isometric 3D-Style Wallboard View"), desc: t("toolsIsoDesc", "Launch a sleek isometric room & device status view for Wallboard TV & client demos."), deps: [{ key: "commonCatAppearance", label: "Appearance & Map", cat: "appearance" }], btnLabel: `▶ ${t("toolsBtnOpenWallboard", "Open Wallboard")}`, run: () => window.Z9RoomView.open() },
      { id: "status", icon: "🟢", title: t("stPageDevTitle", "White-Label Public / Internal Status Page"), desc: t("stPageDevDesc", "Read-only Uptime-Kuma-style status page at /status using your Company White-Label Branding, 30-day device uptime bars, and planned maintenance windows."), deps: [{ key: "commonCatBackups", label: "Alerts, Backups & Reports", cat: "backups" }], btnLabel: `↗ ${t("stPageDevOpen", "Open /status")}`, run: () => window.open("/status", "_blank", "noopener") },
      { id: "fuzzy", icon: "🔀", title: t("toolsFuzzyTitle", "Match a List Against the Map"), desc: t("toolsFuzzyHint", "Paste rows as CSV or JSON, for example from IT Glue, NetBox, Snipe-IT or a spreadsheet. Z9 finds out what each column holds and which device on the map each row is. Nothing is changed."), deps: [{ key: "commonCatAi", label: "Local AI & Copilot", cat: "ai" }], btnLabel: `▶ ${t("toolsBtnOpenImporter", "Open Importer")}`, run: () => window.Z9Features.open("listmatch", () => window.Z9ImportMatch.open()) },
      { id: "nlq", icon: "🧠", title: t("toolsNlqTitle", "Natural-Language Map Filter"), desc: t("toolsNlqPh", "e.g. Show offline devices, Highlight VLAN 20, Find all switches…"), deps: [{ key: "commonCatAi", label: "Local AI & Copilot", cat: "ai" }], btnLabel: `▶ ${t("toolsBtnOpenFilter", "Open Filter")}`, run: () => window.Z9Features.open("mapquery", () => window.Z9MapQuery.open()) },
      { id: "netflow", icon: "🌊", title: t("toolsNfTitle", "NetFlow / sFlow / IPFIX Traffic Matrix"), desc: t("toolsNfHint", "Zero-dependency UDP collector for router/switch NetFlow v5/v9, IPFIX (:2055) & sFlow (:6343) exports. Highlights top talkers, destination ports, and cross-VLAN conversations."), deps: [{ key: "commonCatTelemetry", label: "Telemetry & Metrics", cat: "telemetry" }], btnLabel: `↗ ${t("toolsBtnOpenStats", "Open Stats")}`, run: () => showCard("tab-stats", "v52-netflow-card") },
      { id: "dualpsu", icon: "⚡", title: t("toolsRedundToolTitle", "Dual-PSU & UPS A/B Redundancy Planner"), desc: t("toolsRedundToolDesc", "Map Rack Designer servers across PDU-A (UPS 1) and PDU-B (UPS 2) and simulate losing a UPS or breaker to catch single-corded SPOFs."), deps: [{ key: "commonCatAutomation", label: "Automation & Power", cat: "automation" }], btnLabel: `↗ ${t("toolsBtnOpenRack", "Open Rack")}`, run: () => { document.getElementById("tab-rack")?.click(); setTimeout(() => document.querySelector('[data-rack-tab="designer"]')?.click(), 140); } },
      { id: "ispsla", icon: "📡", title: t("ispProofTitle", "ISP Outage & SLA Dispute Evidence Pack"), desc: t("ispProofHint", "Compile timestamped WAN ping-loss, latency, DOCSIS SNR / Fiber ONT optical dBm, and contracted-vs-actual speed proof ready to attach to ISP support tickets."), deps: [{ key: "commonCatNetwork", label: "Hardware", cat: "network" }], btnLabel: `↗ ${t("toolsBtnOpenAudit", "Open Audit")}`, run: () => showCard("tab-audit", "v52-isp-sla-card") },
      { id: "pluginsdk", icon: "🧩", title: t("pluginPlugTitle", "Z9 Control Center Plugin SDK (/data/plugins/)"), desc: t("pluginPlugHint", "Drop Python plugins into /data/plugins/*.py to add custom vendor pollers, Stats cards, and Visual Flow Builder blocks without modifying core files."), deps: [{ key: "commonCatAutomation", label: "Automation & Power", cat: "automation" }, { key: "toolsDepFlowsTab", label: "⚡ Flows Tab", tab: "tab-flows" }], btnLabel: `▶ ${t("toolsBtnOpenStudio", "Open SDK Studio")}`, run: () => window.Z9Plugins.openGuide() },
      { id: "warroom", icon: "🚨", title: t("toolsWrTitle", "Live Incident War Room (Multi-User)"), desc: t("toolsWrHint", "Coordinate active outages across multiple engineers: assign incident ownership, lock switches/routers to prevent simultaneous reboots, and pin live War Room notes directly onto affected Map nodes."), deps: [{ key: "commonCatBusiness", label: "Business Mode (SQL Multi-User)", cat: "business" }], btnLabel: `↗ ${t("toolsBtnOpenAudit", "Open Audit")}`, run: () => showCard("tab-audit", "v53-warroom-card") },
      { id: "wantrace_pcap", icon: "📡", title: t("wanTraceWanTracePcapTitle", "Visual WAN Traceroute & Live PCAP"), desc: t("wanTracePcapDesc", "Pinpoint ISP hop latency spikes with visual WAN traceroute and trigger time-boxed BPF packet captures on any RMM agent."), deps: [{ key: "commonCatNetwork", label: "Hardware", cat: "network" }, { key: "commonCatRmm", label: "MSP & RMM", cat: "rmm" }], btnLabel: `↗ ${t("toolsBtnOpenModal", "Open Modal")}`, run: () => window.Z9Features.open("wantrace", () => window.Z9WanTrace.open()) },
  ];

  function draw(box) {
    const list = tools().filter((x) => (x.id !== "cmdb" || window.Z9CmdbLink.shown()) && (x.id !== "itam" || !document.body.classList.contains("z9-no-itam")) && (x.id !== "passwords" || window.Z9PageRights().passwords));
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

  window.Z9ToolsTab.addPage({ id: "utilities", order: 10, label: () => `🧭 ${t("toolsUtilTab", "NOC Utilities")}`, draw });
})();
