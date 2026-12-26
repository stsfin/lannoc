/* Z9 Control Center — The Tools tab: one page per group of tools, and the links from a tool to its settings.
   A page adds itself with LanMapToolsTab.addPage({ id, label, draw }); draw(box) gets the same box each time. */
(() => {
  "use strict";

  const { t, esc } = window.LanMapCore;
  const pages = [];
  let current = "utilities";

  function draw() {
    const host = document.getElementById("tools-view");
    if (!host) return;
    if (!host.querySelector("#v47-tools-body")) {
      host.innerHTML = `
        <div class="v41-bar" style="max-width:1340px;margin:0 auto 14px;display:flex;gap:8px;align-items:center;flex-wrap:wrap"></div>
        <div id="v47-tools-body" style="max-width:1340px;margin:0 auto"></div>`;
    }
    const bar = host.querySelector(".v41-bar");
    const body = host.querySelector("#v47-tools-body");
    bar.innerHTML = pages.map((p) => `<button type="button" class="v41-pill ${p.id === current ? "active" : ""}" data-sub="${p.id}">${esc(p.label())}</button>`).join("")
      + `<button type="button" class="btn xs" id="v47-replay-tour" style="margin-left:auto">🎓 ${esc(t("v47TourReplayBtn", "Interactive Tour"))}</button>`;
    bar.querySelectorAll("[data-sub]").forEach((b) => b.addEventListener("click", () => openPage(b.dataset.sub)));
    bar.querySelector("#v47-replay-tour").addEventListener("click", () => window.LanMapTour.start());
    for (const p of pages) {
      p.box ||= body.appendChild(document.createElement("div"));
      p.box.hidden = p.id !== current;
    }
    const page = pages.find((p) => p.id === current);
    page?.draw(page.box);
  }

  function openPage(id) {
    current = id;
    draw();
  }

  // The settings a tool works with, as small links: [{ key, label, cat }] or [{ key, label, tab }].
  function linksHtml(links) {
    if (!links?.length) return "";
    return `<div class="v42-dep-bar" style="display:flex;align-items:center;gap:5px;flex-wrap:wrap;margin:4px 0 6px;font-size:10.5px;color:var(--muted)">
      <span>🔗 ${esc(t("v42DepsLbl", "Links"))}:</span>
      ${links.map((d) => {
        const label = String(t(d.key, d.label));
        const zap = label.includes("⚡") ? window.LanMapIcons?.svg?.("zap", 11) || "" : "";
        return `<button type="button" class="v42-dep-link v47-dep-jump" data-tab="${esc(d.tab || "")}" data-cat="${esc(d.cat || "")}" style="cursor:pointer;font-size:10px;padding:1px 7px;border-radius:999px;background:rgba(56,189,248,.10);border:1px solid rgba(56,189,248,.38);color:var(--accent,#38bdf8);font-weight:600;display:inline-flex;align-items:center;gap:4px">● ${zap}${esc(label.replace(/⚡\s*/g, "").trim())} ↗</button>`;
      }).join("")}
    </div>`;
  }

  const wireLinks = (box) => box.querySelectorAll(".v47-dep-jump").forEach((btn) => btn.addEventListener("click", () => {
    const { tab, cat } = btn.dataset;
    document.getElementById(tab || "tab-settings")?.click();
    if (!tab) setTimeout(() => window._openSettingsCategory?.(cat), 80);
  }));

  window.LanMapToolsTab = { draw, openPage, linksHtml, wireLinks, addPage: (page) => pages.push(page) };

  window.addEventListener("lanmap:langchange", () => {
    if (document.getElementById("tools-view")?.classList.contains("hidden") === false) draw();
  });
})();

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
      { id: "tt", icon: "🕰️", title: t("v42TimeTravel", "Topology Time-Travel"), desc: t("v47UtilTtDesc", "Scrub historical topology snapshots and compare changes over time."), deps: [{ key: "v26CatBackups", label: "Alerts, Backups & Reports", cat: "backups" }], btnLabel: `▶ ${t("v56BtnOpenModal", "Open Modal")}`, run: () => window.LanMapTimeTravel.open() },
      { id: "pt", icon: "📡", title: t("v42PathTracer", "Visual Path & Hop Tracer"), desc: t("v47UtilPtDesc", "Trace L2/L3 hops between any two devices on your topology."), deps: [{ key: "v42DepDiscNet", label: "Discovery & Networks", cat: "discovery" }, { key: "v42DepSnmpSw", label: "SNMP & Switches", cat: "network" }], btnLabel: `▶ ${t("v56BtnOpenModal", "Open Modal")}`, run: () => window.LanMapPathTrace.open() },
      { id: "suite", icon: "🛠", title: t("nocSuiteTitle", "Z9 Control Center Operations Suite"), desc: t("v47UtilSuiteDesc", "Port Scanner, Ping/Traceroute, Subnet/CIDR Planner & DNS Lookup."), deps: [{ key: "v42DepDiscNet", label: "Discovery & Networks", cat: "discovery" }], btnLabel: `▶ ${t("v56BtnOpenSuite", "Open Suite")}`, run: () => window.LanMapNocSuite.open() },
      { id: "ai", icon: "🤖", title: t("v45AiModalTitle", "Local AI / Ollama Z9 Copilot"), desc: t("v47UtilAiDesc", "Query live topology, open ports, and events using your 100% local Ollama model."), deps: [{ key: "v45CatAi", label: "Local AI & Copilot", cat: "ai" }], btnLabel: `▶ ${t("v56BtnOpenCopilot", "Open Copilot")}`, run: () => window.LanMapCopilot.open() },
      { id: "chaos", icon: "✂️", title: t("v44ChaosTitle", "Chaos / Failover Simulator"), desc: t("v47UtilChaosDesc", "Simulate unplugging routers, switches, or uplinks to test failover."), deps: [{ key: "v42DepFlowsTab", label: "⚡ Flows Tab", tab: "tab-flows" }], btnLabel: `▶ ${t("v56BtnOpenSim", "Open Simulator")}`, run: () => window.LanMapFailoverSim.open() },
      { id: "risers", icon: "🏢", title: t("v43RisersTitle", "Multi-Floor & Building Risers"), desc: t("v47UtilRisersDesc", "Link switches vertically across floors or buildings with jump portals."), deps: [{ key: "v26CatAppearance", label: "Appearance & Map", cat: "appearance" }], btnLabel: `▶ ${t("v56BtnOpenModal", "Open Modal")}`, run: () => window.LanMapRisers.open() },
      { id: "cmd", icon: "🔍", title: t("cmdPaletteTitle", "Command Palette (Ctrl+K / ⌘K)"), desc: t("v47UtilCmdDesc", "Instant fuzzy search across devices, IPs, MACs, tabs, and NOC actions."), deps: [], btnLabel: `▶ ${t("v56BtnOpenPalette", "Open Palette")}`, run: () => window.LanMapCommandPalette.open() },
      { id: "mobile", icon: "📱", title: t("v43OpenMobile", "Open Mobile View"), desc: t("v47UtilMobileDesc", "Open /mobile for 1-tap WoL, Smart Plug cycle, and outage checks."), deps: [{ key: "v26CatBackups", label: "Alerts, Backups & Reports", cat: "backups" }], btnLabel: `↗ ${t("v56BtnOpenMobile", "Open /mobile")}`, run: () => window.open("/mobile", "_blank", "noopener") },
      { id: "comp", icon: "📦", title: t("v44CompPackBtn", "Compliance & MSP Audit Pack"), desc: t("v47UtilCompDesc", "Download a single ISO 27001 / NIS2 client handoff ZIP bundle."), deps: [{ key: "v33CatRmm", label: "MSP & RMM", cat: "rmm" }, { key: "v26CatBackups", label: "Alerts, Backups & Reports", cat: "backups" }], btnLabel: `⬇ ${t("v47DownloadZipBtn", "Download ZIP")}`, run: downloadCompliancePack },
      { id: "iso", icon: "🧊", title: t("v50IsoTitle", "Isometric 3D-Style Wallboard View"), desc: t("v50IsoDesc", "Launch a sleek isometric room & device status view for Wallboard TV & client demos."), deps: [{ key: "v26CatAppearance", label: "Appearance & Map", cat: "appearance" }], btnLabel: `▶ ${t("v56BtnOpenWallboard", "Open Wallboard")}`, run: () => window.LanMapRoomView.open() },
      { id: "status", icon: "🟢", title: t("v50StatusTitle", "White-Label Public / Internal Status Page"), desc: t("v50StatusDesc", "Read-only Uptime-Kuma-style status page at /status using your Company White-Label Branding, 30-day device uptime bars, and planned maintenance windows."), deps: [{ key: "v26CatBackups", label: "Alerts, Backups & Reports", cat: "backups" }], btnLabel: `↗ ${t("v50StatusOpen", "Open /status")}`, run: () => window.open("/status", "_blank", "noopener") },
      { id: "fuzzy", icon: "🔀", title: t("v51FuzzyTitle", "Match a List Against the Map"), desc: t("v51FuzzyHint", "Paste rows as CSV or JSON, for example from IT Glue, NetBox, Snipe-IT or a spreadsheet. Z9 finds out what each column holds and which device on the map each row is. Nothing is changed."), deps: [{ key: "v45CatAi", label: "Local AI & Copilot", cat: "ai" }], btnLabel: `▶ ${t("v56BtnOpenImporter", "Open Importer")}`, run: () => window.LanMapImportMatch.open() },
      { id: "nlq", icon: "🧠", title: t("v51NlqTitle", "Natural-Language Map Filter"), desc: t("v51NlqPh", "e.g. Show offline devices, Highlight VLAN 20, Find all switches…"), deps: [{ key: "v45CatAi", label: "Local AI & Copilot", cat: "ai" }], btnLabel: `▶ ${t("v56BtnOpenFilter", "Open Filter")}`, run: () => window.LanMapMapQuery.open() },
      { id: "netflow", icon: "🌊", title: t("v52NfTitle", "NetFlow / sFlow / IPFIX Traffic Matrix"), desc: t("v52NfHint", "Zero-dependency UDP collector for router/switch NetFlow v5/v9, IPFIX (:2055) & sFlow (:6343) exports. Highlights top talkers, destination ports, and cross-VLAN conversations."), deps: [{ key: "v34CatTelemetry", label: "Telemetry & Metrics", cat: "telemetry" }], btnLabel: `↗ ${t("v56BtnOpenStats", "Open Stats")}`, run: () => goTo("tab-stats", "v52-netflow-card") },
      { id: "dualpsu", icon: "⚡", title: t("v52RedundToolTitle", "Dual-PSU & UPS A/B Redundancy Planner"), desc: t("v52RedundToolDesc", "Map Rack Designer servers across PDU-A (UPS 1) and PDU-B (UPS 2) and simulate losing a UPS or breaker to catch single-corded SPOFs."), deps: [{ key: "v33CatAutomation", label: "Automation & Power", cat: "automation" }], btnLabel: `↗ ${t("v56BtnOpenRack", "Open Rack")}`, run: () => { document.getElementById("tab-rack")?.click(); setTimeout(() => document.querySelector('[data-rack-tab="designer"]')?.click(), 140); } },
      { id: "ispsla", icon: "📡", title: t("v52IspTitle", "ISP Outage & SLA Dispute Evidence Pack"), desc: t("v52IspHint", "Compile timestamped WAN ping-loss, latency, DOCSIS SNR / Fiber ONT optical dBm, and contracted-vs-actual speed proof ready to attach to ISP support tickets."), deps: [{ key: "v26CatNetwork", label: "Hardware", cat: "network" }], btnLabel: `↗ ${t("v56BtnOpenAudit", "Open Audit")}`, run: () => goTo("tab-audit", "v52-isp-sla-card") },
      { id: "pluginsdk", icon: "🧩", title: t("v53PlugTitle", "Z9 Control Center Plugin SDK (/data/plugins/)"), desc: t("v53PlugHint", "Drop Python plugins into /data/plugins/*.py to add custom vendor pollers, Stats cards, and Visual Flow Builder blocks without modifying core files."), deps: [{ key: "v33CatAutomation", label: "Automation & Power", cat: "automation" }, { key: "v42DepFlowsTab", label: "⚡ Flows Tab", tab: "tab-flows" }], btnLabel: `▶ ${t("v56BtnOpenStudio", "Open SDK Studio")}`, run: () => window.LanMapPlugins.openGuide() },
      { id: "warroom", icon: "🚨", title: t("v53WrTitle", "Live Incident War Room (Multi-User)"), desc: t("v53WrHint", "Coordinate active outages across multiple engineers: assign incident ownership, lock switches/routers to prevent simultaneous reboots, and pin live War Room notes directly onto affected Map nodes."), deps: [{ key: "v34CatBusiness", label: "Business Mode (SQL Multi-User)", cat: "business" }], btnLabel: `↗ ${t("v56BtnOpenAudit", "Open Audit")}`, run: () => goTo("tab-audit", "v53-warroom-card") },
      { id: "wantrace_pcap", icon: "📡", title: t("v62WanTracePcapTitle", "Visual WAN Traceroute & Live PCAP"), desc: t("v62WanTracePcapDesc", "Pinpoint ISP hop latency spikes with visual WAN traceroute and trigger time-boxed BPF packet captures on any RMM agent."), deps: [{ key: "v26CatNetwork", label: "Hardware", cat: "network" }, { key: "v33CatRmm", label: "MSP & RMM", cat: "rmm" }], btnLabel: `↗ ${t("v56BtnOpenModal", "Open Modal")}`, run: () => window.LanMapV62?.openWanTracePcapModal?.() },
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

  window.LanMapToolsTab.addPage({ id: "utilities", label: () => `🧭 ${t("v47ToolsUtilTab", "NOC Utilities")}`, draw });
})();

/* Z9 Control Center — QR & cable print studio (Tools): labels, asset stickers and Wi-Fi cards with a live preview. */
(() => {
  "use strict";

  const { t, esc, toast, drawCard, printHtml, qrSvg, languageOptions } = window.LanMapCore;

  // The words printed on a label, in the language picked for it.
  async function labelWords(code) {
    await window.LanMapI18n.loadLangPack(code);
    const pack = window.LanMapI18n.TRANSLATIONS[code]?.ui || {};
    return {
      wifi: pack.printGuestWifi || "Guest Wi-Fi", asset: pack.printAsset || "Z9 Control Center asset",
      jack: pack.printWallJack || "Wall jack / rack port", wrap: pack.printWrap || "Wrap-around",
    };
  }

  function labelHtml({ type, size, title, sub, qr }, words) {
    const w = { sm: 230, lg: 390 }[size] || 310;
    if (type === "cable") {
      return `<div style="width:${w}px;border:2px dashed #334155;border-radius:8px;padding:10px 14px;background:#fff;font-family:ui-monospace,Consolas,monospace">
        <div style="font-weight:800;font-size:13px;border-bottom:1px solid #cbd5e1;padding-bottom:4px;margin-bottom:4px">🔌 ${esc(title)}</div>
        <div style="font-size:11px;color:#334155">${esc(sub)}</div>
        <div style="font-size:10px;color:#64748b;margin-top:4px;border-top:1px dotted #cbd5e1;padding-top:3px"><span style="text-transform:uppercase">${esc(words.wrap)}</span> · ${esc(title)}</div>
      </div>`;
    }
    if (type === "walljack") {
      return `<div style="width:${w}px;border:2px solid #0f172a;border-radius:6px;padding:12px 16px;background:#fff;text-align:center">
        <div style="font-size:10px;letter-spacing:.1em;text-transform:uppercase;color:#475569">${esc(words.jack)}</div>
        <div style="font-size:20px;font-weight:800;margin:4px 0">${esc(title)}</div>
        <div style="font-family:ui-monospace,Consolas,monospace;font-size:11.5px;color:#334155">${esc(sub)}</div>
      </div>`;
    }
    const px = { sm: 72, lg: 160 }[size] || 105;
    const code = qrSvg(qr || title, px) || `<span style="display:block;width:${px}px;line-height:1.3;font-size:10px;color:#b91c1c">${esc(t("qrTooLong", "Too long for a QR code"))}</span>`;
    return `<div style="width:${w}px;border:2px solid #0ea5e9;border-radius:14px;padding:16px;background:#fff;display:flex;gap:14px;align-items:center;box-shadow:0 8px 24px rgba(15,23,42,.12)">
      <div style="flex-shrink:0;line-height:0;border-radius:6px;border:1px solid #cbd5e1;background:#fff;padding:4px">${code}</div>
      <div style="min-width:0;flex:1">
        <div style="font-size:10px;font-weight:700;text-transform:uppercase;color:#0284c7">${type === "wifi" ? `📶 ${esc(words.wifi)}` : `🏷️ ${esc(words.asset)}`}</div>
        <div style="font-size:15px;font-weight:800;margin:2px 0;word-break:break-word">${esc(title)}</div>
        <div style="font-size:11.5px;color:#475569;word-break:break-word">${esc(sub)}</div>
      </div>
    </div>`;
  }

  const formHtml = () => `
    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(320px,100%),1fr));gap:14px;align-items:start">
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
            <select id="v47-ps-lang" class="btn xs" style="width:100%;margin-top:3px">${languageOptions()}</select>
          </label>
          <input id="v47-ps-title" type="text" value="Core-SW1 · Gi1/0/4" placeholder="${esc(t("v47PsTitlePh", "Primary Title / SSID"))}" />
          <input id="v47-ps-sub" type="text" value="PP-01/P04 → Office LR-01 (Cat6A · VLAN 10)" placeholder="${esc(t("v47PsSubPh", "Subtitle / Password / Port Trace"))}" />
          <input id="v47-ps-qr" type="text" value="${esc(window.location.origin)}/" placeholder="${esc(t("v47PsQrPh", "QR Payload (URL / WIFI:... / Asset ID)"))}" />
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            <button type="button" class="btn xs primary" id="v47-ps-print">🖨️ ${esc(t("v45PrintLabelsBtn", "Print Labels"))}</button>
            <a id="v47-ps-cable-link" href="/api/v45/cable-book/labels" target="_blank" class="btn xs" style="text-decoration:none">🔌 ${esc(t("v47PsCableSheetBtn", "Cable Book Sheet"))}</a>
            <button type="button" class="btn xs" id="v47-ps-legacy">🏷️ ${esc(t("v47PsAllPatchBtn", "All Patch Labels"))}</button>
            <button type="button" class="btn xs" id="v47-ps-assets">📱 ${esc(t("v33QrAssetsBtn", "Print All Device Asset QR Stickers"))}</button>
          </div>
        </div>
      </div>
      <div class="settings-card" style="margin:0">
        <div class="settings-card-head"><h3>👁️ ${esc(t("v47StudioPrevTitle", "Live Print-Sheet Visual Preview"))}</h3></div>
        <div id="v47-ps-preview" style="background:#f8fafc;color:#0f172a;border-radius:10px;padding:24px;min-height:280px;display:flex;align-items:center;justify-content:center"></div>
      </div>
    </div>`;

  let asked = 0;

  function draw(box) {
    if (!box.firstElementChild) box.innerHTML = `<div></div><div id="v47-studio-cable-book-host" style="margin-top:14px"></div>`;
    const form = box.firstElementChild;
    drawCard(form, formHtml());
    const val = (id) => form.querySelector(`#v47-ps-${id}`).value;
    const preview = async () => {
      const mine = ++asked;
      const code = val("lang");
      form.querySelector("#v47-ps-cable-link").href = `/api/v45/cable-book/labels?lang=${encodeURIComponent(code)}`;
      const words = await labelWords(code);
      if (mine !== asked) return; // something was typed meanwhile
      form.querySelector("#v47-ps-preview").innerHTML = labelHtml({ type: val("type"), size: val("size"), title: val("title"), sub: val("sub"), qr: val("qr") }, words);
    };
    form.querySelectorAll("input, select").forEach((el) => el.addEventListener("input", preview));
    form.querySelector("#v47-ps-legacy").addEventListener("click", () => document.getElementById("btn-print-labels")?.click());
    form.querySelector("#v47-ps-assets").addEventListener("click", () => window.LanMapStickers.print());
    form.querySelector("#v47-ps-print").addEventListener("click", () => printHtml(`<!doctype html><html lang="${esc(val("lang"))}"><head><meta charset="utf-8"><title>${esc(val("title"))}</title><style>body{font-family:system-ui,sans-serif;padding:24px;display:flex;flex-wrap:wrap;gap:16px}</style></head><body>${form.querySelector("#v47-ps-preview").innerHTML}</body></html>`));
    preview().catch((e) => toast(e.message, "err"));
    window.LanMapCableBook?.mount?.();
  }

  window.LanMapToolsTab.addPage({ id: "studio", label: () => `🖨️ ${t("v47ToolsStudioTab", "QR & Cable Print Studio")}`, draw });
  window.LanMapHelp.registerTopic("studio", "v90HelpTStudio", "QR & cable print studio", [["v90HelpStudio1", "Make printable QR labels for devices, racks and cables, with a live preview of the sheet before you print."]]);
})();

/* Z9 Control Center — Guest Wi-Fi (Tools): the password on the router, its QR code, posters, info screen, printing and signage. */
(() => {
  "use strict";

  const { t, esc, trMsg, serverText, errorText, authHeaders, fetchJson, fetchOk, drawCard, copyText, languageOptions, say } = window.LanMapCore;
  const svgI = (name, size = 14) => window.LanMapIcons?.svgIcon?.(name, size, true) || "";
  const when = (at) => (at ? window.LanMapI18n.formatTs(at) : "");
  const told = (d) => (d.ok ? "✅ " : "❌ ") + serverText(d.key, d.text, d.params); // how a message, a printing or an upload went
  const fault = (e) => "❌ " + trMsg(e.message);
  const post = (what, body) => fetchOk(`/api/v47/guest-wifi${what}`, { method: "POST", headers: authHeaders(), body: JSON.stringify(body) });

  function pageHtml(c, brands) {
    const qrUrl = `/guest-wifi/qr.svg?qr_only=1&t=${encodeURIComponent(c.lastRotated || Date.now())}`;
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
        <span class="hint">${esc(when(h.ts))}</span>
      </div>`).join("");
    return `
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(320px,100%),1fr));gap:14px;align-items:stretch">
        <div class="settings-card" style="margin:0;display:flex;flex-direction:column">
          <div class="settings-card-head">
            <h3 style="display:inline-flex;align-items:center;gap:6px">${svgI("wifi", 16)} ${esc(t("v47GuestTitle", "Daily Guest Wi-Fi Login & Auto-Rotating QR"))}</h3>
            <div style="display:flex;gap:6px">
              <button type="button" class="btn xs primary" id="v47-gw-rotate">${svgI("refresh", 12)} ${esc(t("v47GuestRotateBtn", "Rotate Password Now"))}</button>
              <button type="button" class="btn xs" id="v47-gw-save">${svgI("save", 12)} ${esc(t("v24SaveBtn", "Save"))}</button>
            </div>
          </div>
          ${window.LanMapToolsTab.linksHtml([{ key: "v26CatNetwork", label: "Hardware", cat: "network" }, { key: "v26CatBackups", label: "Alerts, Backups & Reports", cat: "backups" }])}
          <p class="hint">${esc(t("v47GuestHint", "Changes the guest Wi-Fi password on the router and shows it as a QR code on the card, the posters and the info screen. It can also be sent to Home Assistant, Telegram or Discord."))}</p>
          <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
            <input id="v47-gw-ssid" type="text" value="${esc(c.ssid || "")}" placeholder="Guest-WiFi" style="flex:1;min-width:140px" />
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
          <h2 style="margin:2px 0">${esc(c.ssid || "—")}</h2>
          <div style="background:#fff;padding:12px;border-radius:12px;width:224px;height:224px;display:flex;align-items:center;justify-content:center;box-sizing:border-box">
            <img src="${qrUrl}" width="200" height="200" alt="${esc(t("v47PsOptWifi", "Guest Wi-Fi QR Card"))}" style="display:block;width:200px;height:200px" />
          </div>
          <div style="width:100%;box-sizing:border-box;font-family:ui-monospace,Consolas,monospace;font-size:17px;font-weight:700;padding:8px 12px;border-radius:8px;background:var(--surface,#0b1120);border:1px solid var(--border)">${esc(c.password || "")}</div>
          <div class="hint" style="font-size:11px;margin:0">${esc(t("v47GwUpdatedLbl", "Updated"))} ${esc(when(c.lastRotated))}</div>
          <div style="display:flex;gap:6px;justify-content:center;align-items:center;flex-wrap:wrap">
            <select id="v47-gw-plang" class="btn xs" title="${esc(t("languageLabel", "Language"))}" aria-label="${esc(t("languageLabel", "Language"))}">
              ${languageOptions(selLang)}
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
  }

  const load = () => fetchOk("/api/v47/guest-wifi", { headers: authHeaders() });

  // What somebody has typed and not saved stays, unless fresh is true. The first time a failed request leaves no form at all:
  // saving an empty one would wipe the settings on the server.
  async function draw(body, fresh) {
    let r;
    if (!body.dataset.loaded) body.innerHTML = `<div class="hint" style="padding:20px">${esc(t("v24Loading", "Loading…"))}</div>`;
    try {
      r = await load();
    } catch (e) {
      if (body.dataset.loaded) return say("v47-gw-msg", fault(e));
      body.innerHTML = `<div class="settings-card" style="margin:0"><div class="hint">${esc(fault(e))}</div><button type="button" class="btn xs" id="v47-gw-again">↻ ${esc(t("v61Refresh", "Refresh"))}</button></div>`;
      body.querySelector("#v47-gw-again").addEventListener("click", () => draw(body));
      return undefined;
    }
    const c = r.config || {};
    const brands = r.brands || []; // the routers whose password can be changed: {id, name, tested}
    body.querySelector(".v42-dep-bar")?.remove();
    drawCard(body, pageHtml(c, brands), fresh);
    body.dataset.loaded = "1";
    wire(body, c, brands, Boolean(r.limited)); // limited: without administrator rights the server sends only the guest login
    return undefined;
  }

  function wire(body, c, brands, limited) {
    const q = (sel) => body.querySelector(sel);
    window.LanMapToolsTab.wireLinks(body);
    const showRouterFields = () => {
      const id = q("#v47-gw-rtype").value;
      const typed = id !== "manual" && id !== "zyxel"; // Nebula has its sign-in on its own card
      const show = (sel, on, how) => { q(sel).style.display = on ? how : "none"; };
      show("#v47-gw-rurl", typed, "");
      show("#v47-gw-login-row", typed, "flex");
      show("#v47-gw-untested", brands.some((b) => b.id === id && !b.tested), "");
    };
    q("#v47-gw-rtype").addEventListener("change", showRouterFields);
    showRouterFields();
    const showRotation = () => {
      const how = q("#v47-gw-rot").value;
      q("#v47-gw-rday").style.display = how === "weekly" ? "" : "none";
      q("#v47-gw-rat").style.display = how === "weekly" || how === "daily" ? "" : "none";
      const sched = q("#v52-gw-sched-en");
      sched.disabled = how === "schedule"; // the password follows it
      if (how === "schedule") sched.checked = true;
    };
    q("#v47-gw-rot").addEventListener("change", showRotation);
    showRotation();
    q("#v52-gw-fproto").addEventListener("change", (e) => {
      const port = q("#v52-gw-fport");
      if (["", "21", "22"].includes(port.value)) port.value = e.target.value === "sftp" ? 22 : 21;
    });
    if (c.lastFailure) {
      say("v47-gw-msg", "❌ " + serverText("guestLastFailed", "Last change failed {when}: {reason}", { when: when(c.lastFailure.at), reason: errorText(c.lastFailure) }));
    }
    const showLinks = () => {
      const lg = encodeURIComponent(q("#v47-gw-plang").value);
      q("#v47-gw-poster-link").href = `/api/v47/guest-wifi/poster?lang=${lg}`;
      q("#v47-gw-pdf-link").href = `/api/v47/guest-wifi/poster.pdf?lang=${lg}`;
      q("#v47-gw-screen-link").href = `/guest-wifi/screen?lang=${lg}&theme=${encodeURIComponent(q("#v52-gw-theme").value)}`;
    };
    q("#v47-gw-plang").addEventListener("change", showLinks);
    q("#v52-gw-theme").addEventListener("change", showLinks);
    showLinks();
    const buttons = ["#v47-gw-rotate", "#v47-gw-save", "#v52-gw-save2", "#v52-gw-test-print", "#v52-gw-test-ftp"].map(q);
    if (limited) {
      say("v47-gw-msg", t("errSettingsLimited", "Sign in as an administrator to see and change these settings."));
      buttons.forEach((b) => { b.disabled = true; });
    }
    for (const inp of [q("#v47-gw-rpass"), q("#v52-gw-fpass")]) inp.addEventListener("focus", () => inp.select()); // a saved password shows as dots: typing replaces them
    body.querySelectorAll(".v52-copy-url").forEach((b) => b.addEventListener("click", () => copyText(b.dataset.url)));

    const collect = () => ({
      ssid: q("#v47-gw-ssid").value.trim(),
      rotation: q("#v47-gw-rot").value,
      rotationAt: q("#v47-gw-rat").value || "06:00",
      rotationDay: Number(q("#v47-gw-rday").value || 1),
      wordStyle: q("#v47-gw-style").value,
      posterLang: q("#v47-gw-plang").value || "en",
      routerType: q("#v47-gw-rtype").value,
      routerUrl: q("#v47-gw-rurl").value.trim(),
      routerUser: q("#v47-gw-ruser").value.trim(),
      routerPass: q("#v47-gw-rpass").value,
      notifyWebhook: q("#v47-gw-wh").value.trim(),
      publicInfoscreen: !!q("#v52-gw-pub").checked,
      infoscreenTheme: q("#v52-gw-theme").value || "dark",
      infoscreenRefreshSec: Number(q("#v52-gw-refresh").value || 300),
      autoScheduleEnabled: !!q("#v52-gw-sched-en").checked,
      autoScheduleCron: q("#v52-gw-cron").value.trim() || "06:00",
      autoPrintOnRotate: !!q("#v52-gw-aprint").checked,
      autoFtpOnRotate: !!q("#v52-gw-aftp").checked,
      printMode: q("#v52-gw-pmode").value || "ipp",
      printFormat: q("#v52-gw-pfmt").value || "pdf",
      printTarget: q("#v52-gw-ptarget").value.trim() || "",
      ftpProtocol: q("#v52-gw-fproto").value || "ftp",
      ftpHost: q("#v52-gw-fhost").value.trim() || "",
      ftpPort: Number(q("#v52-gw-fport").value || 21),
      ftpUser: q("#v52-gw-fuser").value.trim() || "",
      ftpPass: q("#v52-gw-fpass").value || "",
      ftpRemoteDir: q("#v52-gw-fdir").value.trim() || "/",
      ftpFilename: q("#v52-gw-fname").value.trim() || "guest-wifi",
      ftpFormat: q("#v52-gw-ffmt").value || "png",
    });
    // Saves the form, runs what the button does on top, draws the page anew and says how it went.
    const button = (sel, msgId, busy, run, ask) => q(sel).addEventListener("click", async () => {
      if (ask && !(await window.LanMapUI.confirm(ask()))) return;
      buttons.forEach((b) => { b.disabled = true; }); // the router can take half a minute
      say(msgId, busy);
      try {
        await post("", collect());
        const done = await run?.();
        await draw(body, true);
        say(msgId, done || t("v24SavedOk", "✓ Saved."));
      } catch (e) {
        buttons.forEach((b) => { b.disabled = false; });
        say(msgId, fault(e));
      }
    });
    const sent = (r) => "✅ " + serverText(r.message_key, r.message, r.message_params);
    button("#v47-gw-save", "v47-gw-msg", "…");
    button("#v52-gw-save2", "v52-gw-deliv-msg", "…");
    button("#v52-gw-test-print", "v52-gw-deliv-msg", "🖨️ …", async () => sent(await post("/print", {})));
    button("#v52-gw-test-ftp", "v52-gw-deliv-msg", "📤 …", async () => sent(await post("/ftp-push", {})));
    button("#v47-gw-rotate", "v47-gw-msg", "…", async () => {
      const r = await post("/rotate", {});
      const said = !r.router ? t("guestLocalDone", "The card has a new password. Change it on the router too.")
        : serverText(...(r.router.checked ? ["guestRouterDone", "{vendor} now has the new password."]
          : ["guestRouterTold", "{vendor} accepted the new password, but does not show it for checking."]), r.router);
      return `✅ ${[said, ...(r.delivery || []).map(told)].join(" · ")}`;
    }, () => t("guestRotateAsk", "Change the guest Wi-Fi password now? Guests who are connected have to join again with the new one."));
  }

  window.LanMapToolsTab.addPage({ id: "guestwifi", label: () => `📶 ${t("v47ToolsGuestTab", "Daily Guest Wi-Fi & QR")}`, draw: (box) => draw(box) });
  window.LanMapHelp.registerTopic("guestwifi", "v90HelpTGuestWifi", "Guest Wi-Fi & QR", [["v90HelpGuestWifi1", "Create a new guest Wi-Fi password every day or when you want, sent to your router through its API (OpenWrt, ASUSWRT, UniFi, Omada, MikroTik, Fritz!Box, Zyxel)."], ["v90HelpGuestWifi2", "Open Lobby / Print Poster shows the QR code guests scan to join."]]);
})();

/* Z9 Control Center — Help & Setup Guides (Tools): address flags, shortcuts, integrations and the API at a glance. */
(() => {
  "use strict";

  const { t } = window.LanMapCore;

  function draw(box) {
    box.innerHTML = `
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

  // For the "?" help window: opens the guides, and gives them as plain text for its search.
  window.LanMapHelpGuides = {
    open() {
      document.getElementById("tab-tools")?.click();
      window.LanMapToolsTab.openPage("help");
    },
    sections() {
      const tmp = document.createElement("div");
      draw(tmp);
      return [...tmp.querySelectorAll(".kv-box")].map((box) => {
        const [head, ...rest] = box.children;
        return { title: (head?.textContent || "").trim(), items: rest.map((c) => c.textContent.replace(/\s+/g, " ").trim()).filter(Boolean) };
      });
    },
  };

  window.LanMapToolsTab.addPage({ id: "help", label: () => `❓ ${t("v47ToolsHelpTab", "Help & Setup Guides")}`, draw });
})();

/* Z9 Control Center — The interactive tour: points at the main tabs one after the other. */
(() => {
  "use strict";

  const { t, esc } = window.LanMapCore;
  const TOUR_KEY = "lanmap_tour_done_v1";
  const STEPS = [
    { sel: "#tab-map", titleKey: "v47TourS1Title", titleFb: "🗺️ Interactive Topology Map", bodyKey: "v47TourS1Body", bodyFb: "Drag devices, inspect links, view live Wi-Fi heatmaps, and click any device to open the Inspector." },
    { sel: "#tab-table", titleKey: "v76TourDevTitle", titleFb: "📋 Devices", bodyKey: "v76TourDevBody", bodyFb: "Every device on the map as a sortable table, with site, building, room and floor columns. Choose the columns with the Columns button." },
    { sel: "#v61-omni-btn", titleKey: "v47TourS2Title", titleFb: "🔍 Command Palette (Ctrl+K / ⌘K)", bodyKey: "v47TourS2Body", bodyFb: "Press Ctrl+K, ⌘K, or / anywhere to instantly jump to any IP, MAC, tab, setting, or NOC action." },
    { sel: "#tab-audit", titleKey: "v47TourS4Title", titleFb: "🛡️ Audit, Security & Compliance", bodyKey: "v47TourS4Body", bodyFb: "Review the Network Event Timeline, Firewall VLAN Matrix, Canary Port Trap, CVE Radar, and Cable Book." },
    { sel: "#tab-flows", titleKey: "v47TourS5Title", titleFb: "⚡ Visual Automation & Flows", bodyKey: "v47TourS5Body", bodyFb: "Build drag-and-drop self-healing workflows, Wake-on-LAN boot sequences, and SSH Key Vault scripts." },
    { sel: "#tab-rmm", titleKey: "v76TourRmmTitle", titleFb: "🖥️ RMM Endpoints", bodyKey: "v76TourRmmBody", bodyFb: "Install the Z9 Control Center agent on Windows, macOS and Linux computers to see their health, software and updates, and to open a remote terminal or desktop." },
    { sel: "#tab-tools", titleKey: "v47TourS3Title", titleFb: "🧰 Dedicated Tools & Print Studio", bodyKey: "v47TourS3Body", bodyFb: "Access NOC utilities, the live QR & Cable Label Print Studio, Daily Guest Wi-Fi QR rotation, and Local AI Copilot." },
    { sel: "#tab-settings", titleKey: "v47TourS6Title", titleFb: "⚙️ Categorized Settings Hub", bodyKey: "v47TourS6Body", bodyFb: "Configure routers, SQL Business Mode, Local AI / Ollama, integrations, and security — all searchable and protected in Read-Only mode." },
  ];

  function start() {
    let idx = 0;
    if (document.getElementById("v47-tour-overlay")) return;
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
      const st = STEPS[idx];
      const el = document.querySelector(st.sel);
      if (el?.offsetParent) { // a tab can be hidden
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
          <span class="badge">${idx + 1} / ${STEPS.length}</span>
        </div>
        <div style="font-size:12.5px;color:var(--muted);line-height:1.45;margin-bottom:12px">${esc(t(st.bodyKey, st.bodyFb))}</div>
        <div style="display:flex;justify-content:space-between;align-items:center">
          <button type="button" class="btn xs" id="v47-t-skip">${esc(t("v47TourSkipBtn", "Skip"))}</button>
          <div style="display:flex;gap:6px">
            ${idx > 0 ? `<button type="button" class="btn xs" id="v47-t-prev">←</button>` : ""}
            <button type="button" class="btn xs primary" id="v47-t-next">${idx === STEPS.length - 1 ? `✓ ${esc(t("v47TourDoneBtn", "Finish"))}` : `${esc(t("v47TourNextBtn", "Next"))} →`}</button>
          </div>
        </div>
      `;
      pop.querySelector("#v47-t-skip")?.addEventListener("click", finish);
      pop.querySelector("#v47-t-prev")?.addEventListener("click", () => { idx = Math.max(0, idx - 1); showStep(); });
      pop.querySelector("#v47-t-next")?.addEventListener("click", () => {
        if (idx >= STEPS.length - 1) finish();
        else { idx += 1; showStep(); }
      });
      window.LanMapIcons?.applyIcons?.();
    };
    showStep();
  }

  window.LanMapTour = { start };

  // The setup wizard reloads the page when it finishes; it leaves this flag so the tour runs once after that.
  try {
    if (sessionStorage.getItem("lanmap_tour_pending_v1") === "1" && localStorage.getItem(TOUR_KEY) !== "1") setTimeout(start, 1500);
    sessionStorage.removeItem("lanmap_tour_pending_v1");
  } catch (_) { /* no storage: no tour by itself */ }
})();

/* Z9 Control Center — Search All (Ctrl+Shift+F): devices, endpoints, tickets, runbooks, flows, alerts, customers and settings at once. */
(() => {
  "use strict";

  const { t, esc, ico, trMsg, fetchJson, rmmHeaders, escapeCloses } = window.LanMapCore;
  const ID = "v61-omni-backdrop";
  let last = "";
  let timer = null;
  let asked = 0;

  const GROUPS = [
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

  function showCard(id) {
    const card = document.getElementById(id);
    if (!card) return;
    card.scrollIntoView({ behavior: "smooth", block: "center" });
    card.style.outline = "2px solid var(--accent, #0ea5e9)";
    setTimeout(() => { card.style.outline = ""; }, 1800);
  }

  function openSettingsCard(id, cat) {
    document.getElementById("tab-settings")?.click();
    setTimeout(() => {
      const card = document.getElementById(id);
      // Open the category the card is really in; "all" if it has none, so it is never hidden.
      window._openSettingsCategory?.((card && (card.dataset.settingsCat || card.dataset.v26Cat)) || cat || "all");
      setTimeout(() => showCard(id), 200);
    }, 120);
  }

  function openHit(hit) {
    close();
    window.LanMapMspDashboard?.hide();
    const open = {
      focus_device: () => window.LanMapJump.toDevice(hit.id),
      open_rmm_agent: () => window.LanMapRmmConsole?.openAgent(hit.id),
      open_customer: () => window.LanMapRmmConsole?.openCustomer(hit.id),
      open_wiki: () => window.LanMapV60?.openEnterpriseOpsModal("wiki", hit.id),
      open_ticket: () => window.LanMapV60?.openEnterpriseOpsModal("tickets", hit.id),
      open_flow: () => { document.getElementById("tab-flows")?.click(); setTimeout(() => window.LanMapFlowBuilder.open(hit.id), 150); },
      open_audit_card: () => { document.getElementById("tab-audit")?.click(); setTimeout(() => showCard(hit.id), 600); },
      open_settings_card: () => openSettingsCard(hit.id, hit.cat),
    }[hit.action];
    open?.();
  }

  // The states the server names; others (written by hand, or by another system) are shown as they are.
  const statusText = (s) => ({
    online: () => t("v61Online", "online"), offline: () => t("v61Offline", "offline"), open: () => t("v61Open", "open"),
    in_progress: () => t("v47StInProgress", "In Progress"), pending: () => t("v87StPending", "Pending"),
    resolved: () => t("v61StResolved", "resolved"), closed: () => t("v61StClosed", "closed"), completed: () => t("v61StClosed", "closed"),
    critical: () => t("v61Critical", "critical"), warning: () => t("v83SevWarn", "warning"), info: () => t("v83SevInfo", "info"),
    enabled: () => t("v37TotpOn", "Enabled"), disabled: () => t("v37TotpOff", "Disabled"),
    expired: () => t("v83SevExpired", "expired"), expiring_soon: () => t("v61StExpiring", "expires soon"),
    compliant: () => t("v61StCompliant", "compliant"), noncompliant: () => t("v61StNoncompliant", "not compliant"),
  }[s]?.() ?? s);
  const statusClass = (s) => (["online", "compliant"].includes(s) ? "ok" : ["offline", "critical", "expired", "noncompliant"].includes(s) ? "err" : "");

  // Settings are searched in the page itself: every settings card that exists, by its title first and then by
  // everything written on it (labels, hints, options), the same as the search inside Settings.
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

  const hitHtml = (hit, group, i) => `
    <button type="button" class="v61-omni-item" data-grp="${group}" data-idx="${i}" ${hit.action ? "" : "disabled"}
      style="display:flex;justify-content:space-between;align-items:center;gap:10px;width:100%;text-align:left;padding:8px 10px;border-radius:8px;border:1px solid var(--border,#334155);background:var(--panel-2,#111827);color:var(--text,#e2e8f0);cursor:${hit.action ? "pointer" : "default"}">
      <div style="min-width:0">
        <div style="font-weight:600;font-size:12.5px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(hit.title)}</div>
        ${hit.subtitle ? `<div class="hint" style="font-size:11px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(hit.subtitle)}</div>` : ""}
      </div>
      ${hit.status ? `<span class="badge ${statusClass(hit.status)}" style="font-size:10px;flex-shrink:0">${esc(statusText(hit.status))}</span>` : ""}
    </button>`;

  async function search(q) {
    const out = document.getElementById("v61-omni-results");
    if (!out) return;
    last = q;
    const mine = ++asked; // an answer to an earlier text may come after the one to the last text
    out.innerHTML = `<div class="hint" style="padding:14px;text-align:center">${esc(t("v61OmniSearching", "Searching across Z9 Control Center..."))}</div>`;
    let groups = {};
    let fault = "";
    try {
      groups = (await fetchJson("/api/v61/omni-search?limit=8&q=" + encodeURIComponent(q), { headers: rmmHeaders() })).groups || {};
    } catch (e) {
      fault = `<div class="hint" style="padding:0 0 10px;color:#ef4444">❌ ${esc(trMsg(e.message))}</div>`;
    }
    if (mine !== asked) return;
    for (const hit of groups.devices || []) {
      if (hit.category) hit.subtitle = [hit.subtitle, window.LanMapApp?.categoryLabel?.(hit.category) || hit.category].filter(Boolean).join(" · ");
    }
    const audit = (groups.settings || []).filter((hit) => hit.action === "open_audit_card")
      .map((hit) => ({ ...hit, title: hit.id === "v59-dnsbl-audit-card" ? t("v59DnsblTitle", hit.title) : hit.title }));
    groups.settings = searchSettingsCards(q, 10).concat(audit);
    const html = GROUPS.filter(([key]) => groups[key]?.length).map(([key, tk, fb, icon]) => `
      <div style="margin-bottom:10px">
        <div style="font-size:11px;font-weight:700;text-transform:uppercase;color:var(--muted,#94a3b8);padding:4px 8px;display:flex;align-items:center;gap:6px">
          ${ico(icon, 13)}<span>${esc(t(tk, fb))}</span><span class="badge" style="font-size:10px">${groups[key].length}</span>
        </div>
        <div style="display:flex;flex-direction:column;gap:4px">${groups[key].map((hit, i) => hitHtml(hit, key, i)).join("")}</div>
      </div>`).join("");
    out.innerHTML = fault + (html || (fault ? "" : `<div class="hint" style="padding:18px;text-align:center">${esc(t("v61OmniNoRes", "No matches found. Try an IP, hostname, serial number, ticket keyword, or setting name (e.g. smtp, tray, pin)."))}</div>`));
    out.querySelectorAll(".v61-omni-item").forEach((b) => b.addEventListener("click", () => openHit(groups[b.dataset.grp][Number(b.dataset.idx)])));
  }

  const close = () => {
    clearTimeout(timer);
    asked += 1;
    document.getElementById(ID)?.remove();
  };

  // The arrow keys walk through the results, Enter in the search field opens the first one.
  function onKey(e, bd) {
    const input = bd.querySelector("#v61-omni-input");
    const hits = [...bd.querySelectorAll(".v61-omni-item:not([disabled])")];
    if (e.key === "Enter" && e.target === input) {
      e.preventDefault();
      if (input.value === last) hits[0]?.click();
      return;
    }
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    e.preventDefault();
    const at = hits.indexOf(document.activeElement) + (e.key === "ArrowDown" ? 1 : -1);
    if (at < 0) input.focus();
    else hits[Math.min(at, hits.length - 1)]?.focus();
  }

  function open(text = "") {
    close();
    const bd = document.createElement("div");
    bd.id = ID;
    bd.className = "open";
    bd.style.cssText = "position:fixed;inset:0;z-index:10020;background:rgba(2,6,23,0.72);backdrop-filter:blur(4px);display:flex;align-items:flex-start;justify-content:center;padding:64px 16px 24px";
    bd.innerHTML = `
      <div style="width:min(760px,100%);max-height:80vh;display:flex;flex-direction:column;background:var(--panel,#0f172a);border:1px solid var(--border,#334155);border-radius:14px;box-shadow:0 24px 60px rgba(0,0,0,0.55);overflow:hidden">
        <div style="display:flex;align-items:center;gap:8px;padding:12px 14px;border-bottom:1px solid var(--border,#334155)">
          ${ico("search", 16)}
          <input type="text" id="v61-omni-input" autocomplete="off" value="${esc(text || last)}"
            placeholder="${esc(t("v61OmniPlaceholder", "Search everything: devices, RMM agents, MDM, tickets, wiki, flows, alerts, customers, settings..."))}"
            style="flex:1;background:transparent;border:none;outline:none;color:var(--text,#f8fafc);font-size:14px" />
          <span class="badge" style="font-size:10px">Ctrl+Shift+F</span>
          <button type="button" class="btn xs" id="v61-omni-close">✕</button>
        </div>
        <div id="v61-omni-results" style="padding:12px 14px;overflow-y:auto;flex:1"></div>
      </div>`;
    document.body.appendChild(bd);
    bd.addEventListener("click", (e) => { if (e.target === bd) close(); });
    bd.addEventListener("keydown", (e) => onKey(e, bd));
    bd.querySelector("#v61-omni-close").addEventListener("click", close);
    const input = bd.querySelector("#v61-omni-input");
    input.addEventListener("input", () => {
      clearTimeout(timer);
      timer = setTimeout(() => search(input.value), 160);
    });
    setTimeout(() => { input.focus(); input.select(); }, 30);
    search(input.value);
  }
  escapeCloses(ID, close);

  // The button in the toolbar, next to Admin.
  function mountButton() {
    let btn = document.getElementById("v61-omni-btn");
    if (!btn) {
      const lock = document.getElementById("btn-auth-lock");
      const anchor = lock || document.getElementById("search");
      if (!anchor?.parentNode) return;
      btn = document.createElement("button");
      btn.type = "button";
      btn.id = "v61-omni-btn";
      btn.className = lock ? "btn" : "btn xs";
      btn.style.cssText = "display:inline-flex;align-items:center;gap:5px;white-space:nowrap";
      btn.addEventListener("click", () => open());
      anchor.parentNode.insertBefore(btn, anchor);
    }
    btn.title = t("v61OmniBtnTip", "Search everything across Devices, RMM, MDM, Tickets, Wiki, Flows, Alerts & Settings (Ctrl+Shift+F)");
    btn.innerHTML = `${ico("search", 13)}<span>${esc(t("v61OmniBtn", "Search All"))}</span>`;
  }

  window.LanMapSearchAll = { open, openSettingsCard };
  window.addEventListener("lanmap:langchange", mountButton);
  window.addEventListener("keydown", (e) => {
    if (!(e.ctrlKey || e.metaKey) || !e.shiftKey || e.key.toLowerCase() !== "f") return;
    e.preventDefault();
    open();
  });
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(mountButton, 250));
  else setTimeout(mountButton, 250);
})();

/* Z9 Control Center — The MSP dashboard: its tab, the figures of all customers and their health cards.
   Other parts add their sections after "lanmap:msp-rendered" (billing, contracts). */
(() => {
  "use strict";

  const { t, esc, ico, trMsg, fetchJson, rmmHeaders } = window.LanMapCore;
  const TAB_KEY = "lanmap_show_msp_tab_v1";
  const customerName = (id, name) => name || (id === "default" ? t("v61NoCustomer", "No customer") : id);
  const pct = (v) => (v == null ? "—" : `${v}%`); // null: no endpoint has reported it yet
  let asked = 0;

  const kpiCard = (label, val, sub, color) => `
    <div style="background:var(--panel,#0f172a);border:1px solid var(--border,#334155);border-left:4px solid ${color};border-radius:10px;padding:12px 14px">
      <div style="font-size:11px;color:var(--muted,#94a3b8);font-weight:600;text-transform:uppercase">${esc(label)}</div>
      <div style="font-size:24px;font-weight:800;margin:4px 0;color:${color}">${esc(val)}</div>
      <div class="hint" style="font-size:11.5px">${esc(sub)}</div>
    </div>`;

  function pageHtml(dash) {
    const fl = dash.fleet || {};
    const pa = dash.patching || {};
    const se = dash.security || {};
    const op = dash.operations || {};
    const custs = dash.customers || [];
    return `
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
                <strong style="font-size:13px">${esc(customerName(c.customer_id, c.name))}</strong>
                <span class="badge ${c.status === "healthy" ? "ok" : (c.status === "critical" ? "err" : "")}">${pct(c.health_score)}</span>
              </div>
              <div class="hint" style="font-size:11.5px;margin-top:6px">
                ${c.online}/${c.agents} ${esc(t("v61Online", "online"))} · ${esc(t("v61PatchShort", "Patches"))} ${pct(c.patch_compliance_pct)} · ${c.open_tickets} ${esc(t("v61TicketsShort", "tickets"))}
              </div>
            </div>`).join("") : `<div class="hint">${esc(t("v61NoCustomers", "No customers or enrolled RMM agents yet. Enroll an endpoint in RMM to populate live fleet health."))}</div>`}
        </div>
      </div>

      <div id="v61-msp-billing"></div>`;
  }

  function hide() {
    document.getElementById("v61-msp-view")?.classList.add("hidden");
    document.getElementById("tab-msp")?.classList.remove("active");
  }

  function show() {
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
    return view;
  }

  // atStart: opened as the start page. Somebody who may not see it gets the map instead.
  async function open({ atStart = false } = {}) {
    const view = show();
    const mine = ++asked;
    if (!view.firstElementChild) view.innerHTML = `<div class="hint" style="padding:24px">${esc(t("v61MspLoading", "Loading MSP Command Dashboard..."))}</div>`;
    let dash;
    try {
      dash = await fetchJson("/api/v61/msp-dashboard", { headers: rmmHeaders() });
    } catch (e) {
      if (mine !== asked) return;
      if (atStart) {
        hide();
        document.getElementById("tab-map")?.click();
        return;
      }
      view.innerHTML = `<div class="hint" style="padding:20px;color:#ef4444">❌ ${esc(trMsg(e.message))} <button type="button" class="btn xs" id="v61-msp-ref">↻ ${esc(t("v61Refresh", "Refresh"))}</button></div>`;
      view.querySelector("#v61-msp-ref").addEventListener("click", () => open());
      return;
    }
    if (mine !== asked) return;
    view.innerHTML = pageHtml(dash);
    view.querySelector("#v61-msp-ref").addEventListener("click", () => open());
    view.querySelector("#v61-msp-omni").addEventListener("click", () => window.LanMapSearchAll.open());
    view.querySelector("#v61-msp-go-map").addEventListener("click", () => { hide(); document.getElementById("tab-map")?.click(); });
    view.querySelectorAll(".v61-cust-card").forEach((c) => c.addEventListener("click", () => {
      hide();
      window.LanMapRmmConsole?.openCustomer(c.dataset.cid === "default" ? "-" : c.dataset.cid); // "-": without a customer
    }));
    window.dispatchEvent(new Event("lanmap:msp-rendered"));
  }

  const tabShown = () => { try { return localStorage.getItem(TAB_KEY) === "1"; } catch (_) { return false; } };

  // Shows or hides the tab; keep: also after a reload of the page.
  function showTab(on, keep = true) {
    if (keep) try { localStorage.setItem(TAB_KEY, on ? "1" : "0"); } catch (_) { /* until the next reload */ }
    document.getElementById("tab-msp")?.classList.toggle("hidden", !on);
    for (const id of ["v61-msp-tab-vis", "p17-vis-msp"]) {
      const box = document.getElementById(id);
      if (box) box.checked = on;
    }
  }

  const tabHtml = () => `${ico("shield", 13)}<span>${esc(t("v61TabMsp", "MSP"))}</span>`;

  function mountTab() {
    const mapTab = document.getElementById("tab-map");
    if (!mapTab?.parentNode || document.getElementById("tab-msp")) return;
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "tab-btn" + (tabShown() ? "" : " hidden");
    btn.id = "tab-msp";
    btn.style.cssText = "display:inline-flex;align-items:center;gap:5px";
    btn.innerHTML = tabHtml();
    btn.title = t("v61MspTitle", "MSP Command Dashboard");
    btn.addEventListener("click", () => open());
    mapTab.parentNode.insertBefore(btn, mapTab.nextSibling);
    // Hide the page whenever any other tab is clicked, also one that is added later (RMM)
    document.addEventListener("click", (ev) => {
      const tab = ev.target.closest?.(".tab-btn");
      if (tab && tab.id !== "tab-msp") hide();
    }, true);
  }

  window.LanMapMspDashboard = { open, hide, customerName, tabShown, showTab };

  window.addEventListener("lanmap:langchange", () => {
    const btn = document.getElementById("tab-msp");
    if (btn) {
      btn.innerHTML = tabHtml();
      btn.title = t("v61MspTitle", "MSP Command Dashboard");
    }
    if (document.getElementById("v61-msp-view")?.classList.contains("hidden") === false) open();
  });
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(mountTab, 200));
  else setTimeout(mountTab, 200);
})();

/* Z9 Control Center — Billing on the MSP dashboard: seats and price per customer and month, the prices and the CSV file. */
(() => {
  "use strict";

  const { t, esc, ico, toast, trMsg, fetchJson, fetchOk, authHeaders, rmmHeaders, errorFrom, saveFile, press } = window.LanMapCore;
  const title = () => t("v61BillTitle", "Multi-Tenant MSP Billing & Asset Seat Summary");
  const money = (n) => Number(n || 0).toFixed(2);
  let month = ""; // "": this month
  let asked = 0;

  const RATES = [
    ["server", "srv", () => t("v61BrServer", "Server")],
    ["workstation", "wks", () => t("v61BrWks", "Workstation")],
    ["network_gear", "net", () => t("v61BillNet", "Network Gear")],
    ["mdm_device", "mdm", () => "MDM"],
  ];

  const ratesHtml = (b) => `
    <div id="v61-bill-rates-box" style="display:none;margin-bottom:12px;padding:10px;border:1px solid var(--border,#334155);border-radius:8px;background:var(--panel-2,#111827)">
      <div style="font-size:11.5px;font-weight:600;margin-bottom:6px">${esc(t("v62BillRatesHead", "Monthly Unit Prices per Seat"))}</div>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:8px;align-items:end;font-size:11.5px">
        <label>${esc(t("v61BrCurrency", "Currency"))}<input id="v61-br-cur" type="text" value="${esc(b.currency)}" style="width:100%" /></label>
        ${RATES.map(([key, id, label]) => `<label>${esc(label())}<input id="v61-br-${id}" type="number" step="0.5" min="0" value="${esc(b.rates?.[key] ?? "")}" style="width:100%" /></label>`).join("")}
        <button type="button" class="btn xs primary" id="v61-br-save">${esc(t("v24SaveBtn", "Save"))}</button>
      </div>
    </div>`;

  const TD = "padding:6px 8px";
  const tableHtml = (b) => `
    <div style="overflow-x:auto">
      <table style="width:100%;border-collapse:collapse;font-size:12px">
        <thead>
          <tr style="border-bottom:1px solid var(--border,#334155);text-align:left;color:var(--muted,#94a3b8)">
            ${[t("v61BillCust", "Customer"), t("v61BillSrv", "Servers"), t("v61BillWks", "Workstations"), t("v61BillNet", "Network Gear"), "MDM", t("v61BillSeats", "Seats")].map((x) => `<th style="${TD}">${esc(x)}</th>`).join("")}
            <th style="${TD};text-align:right">${esc(t("v61BillTotal", "Monthly"))} (${esc(b.currency)})</th>
          </tr>
        </thead>
        <tbody>
          ${(b.customers || []).map((r) => `
            <tr style="border-bottom:1px solid rgba(148,163,184,0.12)">
              <td style="${TD};font-weight:600">${esc(window.LanMapMspDashboard.customerName(r.customer_id, r.customer_name))}</td>
              ${[r.servers, r.workstations, r.network_gear, r.mdm_devices].map((n) => `<td style="${TD}">${esc(n)}</td>`).join("")}
              <td style="${TD}"><strong>${esc(r.total_seats)}</strong></td>
              <td style="${TD};text-align:right;font-weight:700">${money(r.monthly_total)}</td>
            </tr>`).join("") || `<tr><td colspan="7" class="hint" style="padding:10px">${esc(t("v61BillEmpty", "No billable assets recorded yet."))}</td></tr>`}
        </tbody>
      </table>
    </div>`;

  async function draw() {
    const box = document.getElementById("v61-msp-billing");
    if (!box) return;
    const mine = ++asked;
    let b;
    try {
      b = await fetchJson(`/api/v61/msp-billing/summary${month ? `?month=${encodeURIComponent(month)}` : ""}`, { headers: rmmHeaders() });
    } catch (e) {
      if (mine !== asked) return;
      month = "";
      // Billing can be switched off on its own; the rest of the page doesn't need it.
      box.innerHTML = `<div class="hint">${esc(title())}: ${esc(trMsg(e.message))} <button type="button" class="btn xs" id="v61-bill-again" title="${esc(t("v61Refresh", "Refresh"))}">↻</button></div>`;
      box.querySelector("#v61-bill-again").addEventListener("click", draw);
      return;
    }
    if (mine !== asked) return;
    b.currency ||= "EUR";
    const months = b.available_months || [];
    box.innerHTML = `
      <div style="background:var(--panel,#0f172a);border:1px solid var(--border,#334155);border-radius:12px;padding:14px">
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px">
          <div>
            <strong style="font-size:13.5px">${ico("file", 15)} ${esc(title())} (${esc(b.month || "")})</strong>
            <div class="hint" style="font-size:11.5px">${esc(b.total_seats || 0)} ${esc(t("v61TotalSeats", "billable seats"))} · ${esc(t("v61EstMonthly", "Est. Monthly Total"))}: <strong>${money(b.grand_total)} ${esc(b.currency)}</strong></div>
          </div>
          <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
            ${months.length > 1 ? `<select id="v61-bill-month" class="btn xs" style="width:auto" aria-label="${esc(title())}">${months.map((m) => `<option value="${esc(m)}" ${m === b.month ? "selected" : ""}>${esc(m)}</option>`).join("")}</select>` : ""}
            ${b.is_snapshot ? "" /* the prices of that month: saving them would change today's */ : `<button type="button" class="btn xs" id="v61-bill-rates-tog">${ico("settings", 12)} ${esc(t("v62BillRatesBtn", "Billing Rates"))}</button>`}
            <button type="button" class="btn xs primary" id="v61-bill-csv">${esc(t("v61BillExportCsv", "Export Billing CSV"))}</button>
            <button type="button" class="btn xs" id="v61-bill-print">${esc(t("v61BillPrint", "Print / PDF"))}</button>
          </div>
        </div>
        ${b.is_snapshot ? "" : ratesHtml(b)}
        ${tableHtml(b)}
      </div>`;
    const q = (id) => box.querySelector(`#v61-${id}`);
    q("bill-month")?.addEventListener("change", (ev) => {
      month = ev.target.selectedIndex ? ev.target.value : ""; // the first one is this month
      draw();
    });
    // Fetched with the picked role, so the file holds the same customers as the table.
    press(q("bill-csv"), async () => {
      const r = await fetch(`/api/v61/msp-billing/export.csv${b.month ? `?month=${encodeURIComponent(b.month)}` : ""}`, { headers: rmmHeaders() });
      if (!r.ok) throw errorFrom(await r.json().catch(() => null), r.status);
      saveFile(`z9-msp-billing-${b.month}.csv`, await r.blob());
    });
    q("bill-print").addEventListener("click", () => window.print());
    q("bill-rates-tog")?.addEventListener("click", () => {
      const rates = q("bill-rates-box");
      rates.style.display = rates.style.display === "none" ? "block" : "none";
    });
    press(q("br-save"), async () => {
      const body = { currency: q("br-cur").value || "EUR" };
      for (const [key, id] of RATES) body[key] = Number(q(`br-${id}`).value || 0);
      await fetchOk("/api/v61/msp-billing/rates", { method: "POST", headers: authHeaders(), body: JSON.stringify(body) });
      toast(t("v61Saved", "Saved"), "ok");
      await draw();
    });
  }

  window.addEventListener("lanmap:msp-rendered", draw);
})();

/* Z9 Control Center — Which page opens first: the map or the MSP dashboard (Settings). */
(() => {
  "use strict";

  const { t, esc, ico, toast, authHeaders, fetchJson, fetchOk, newSettingsCard, drawCard, loadOrSay, press, onTabOpen } = window.LanMapCore;
  const ID = "settings-v61-homeview-card";
  const title = () => `${ico("shield", 16)} ${esc(t("v61HomeViewTitle", "Default Home View (LAN Map vs MSP Command Dashboard)"))}`;

  async function mount(fresh) {
    const card = newSettingsCard(ID, "customization");
    if (!card) return;
    const cfg = await loadOrSay(card, title(), "/api/v61/home-view", () => mount());
    if (!cfg) return;
    const msp = cfg.default_home_view === "msp";
    const dashboard = window.LanMapMspDashboard;
    drawCard(card, `
      <div class="settings-card-head"><h3>${title()}</h3></div>
      <div class="hint" style="font-size:12px;margin-bottom:8px">${esc(t("v61HomeViewDesc", "Choose which landing page opens first when launching Z9 Control Center. You can switch anytime using the top Map / MSP tabs."))}</div>
      <div style="display:flex;flex-direction:column;gap:8px">
        <label class="check-row" style="font-size:12px">
          <input type="checkbox" id="v61-msp-tab-vis" ${dashboard.tabShown() || msp ? "checked" : ""} />
          <span>${esc(t("v62ShowMspTab", "Show MSP Command Dashboard Tab in Top Bar (off by default)"))}</span>
        </label>
        <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
          <select id="v61-hv-sel" style="min-width:240px">
            <option value="map" ${msp ? "" : "selected"}>${esc(t("v61HomeOptMap", "LAN Topology Map (Default)"))}</option>
            <option value="msp" ${msp ? "selected" : ""}>${esc(t("v61HomeOptMsp", "MSP Command Dashboard (Fleet KPIs & Billing)"))}</option>
          </select>
          <button type="button" class="btn xs primary" id="v61-hv-save">${esc(t("v24SaveBtn", "Save"))}</button>
          <button type="button" class="btn xs" id="v61-hv-open">${esc(t("v61MspTitle", "MSP Command Dashboard"))} ↗</button>
        </div>
      </div>`, fresh);
    const box = card.querySelector("#v61-msp-tab-vis");
    box.addEventListener("change", () => dashboard.showTab(box.checked));
    press(card.querySelector("#v61-hv-save"), async () => {
      const view = card.querySelector("#v61-hv-sel").value;
      await fetchOk("/api/v61/home-view", { method: "POST", headers: authHeaders(), body: JSON.stringify({ default_home_view: view }) });
      dashboard.showTab(box.checked || view === "msp");
      toast(t("v61Saved", "Saved"), "ok");
      await mount(true);
    });
    card.querySelector("#v61-hv-open").addEventListener("click", () => dashboard.open());
  }

  async function init() {
    mount();
    onTabOpen("tab-settings", () => mount());
    try {
      if ((await fetchJson("/api/v61/home-view")).default_home_view !== "msp") return;
      window.LanMapMspDashboard.showTab(true, false);
      if (!location.hash.includes("wallboard")) setTimeout(() => window.LanMapMspDashboard.open({ atStart: true }), 350);
    } catch (_) { /* the map stays the first page */ }
  }

  window.addEventListener("lanmap:langchange", () => { if (document.getElementById(ID)) mount(); });
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(init, 250));
  else setTimeout(init, 250);
})();

/* Z9 Control Center — Off-hours power (Settings): what switching devices off at night saves, and the schedules that do it. */
(() => {
  "use strict";

  const { t, esc, ico, toast, serverText, authHeaders, stepUpHeaders, fetchOk, newSettingsCard, drawCard, loadOrSay, press, askDelete, onTabOpen, say, trMsg } = window.LanMapCore;
  const ID = "settings-v61-green-card";
  const title = () => t("v61GreenTitle", "Off-Hours Power Savings Calculator");
  const head = () => `${ico("zap", 16)} ${esc(title())}`;
  const DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];
  const dayName = (d) => new Intl.DateTimeFormat(window.LanMapI18n?.getLang?.() || "en", { weekday: "short", timeZone: "UTC" }).format(new Date(Date.UTC(2024, 0, 1 + DAYS.indexOf(d))));
  const nameOf = (s) => s.name || (s.targets || []).slice(0, 3).join(", ");
  const post = (what, body, headers) => fetchOk(`/api/v61/green-energy/${what}`, { method: "POST", headers: headers || authHeaders(), body: JSON.stringify(body) });

  const rowHtml = (s, perMonth) => `
    <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 8px;border:1px solid var(--border,#334155);border-radius:8px;font-size:11.5px;flex-wrap:wrap">
      <div>
        <strong>${esc(nameOf(s))}</strong> ${s.execute_enabled ? `<span class="badge" style="background:rgba(34,197,94,.18);color:#86efac">⚡ ${esc(t("v50WsActive", "Active"))}</span>` : ""} · ${esc((s.days || []).map(dayName).join(", "))} · ${esc(s.shutdown_time)} → ${esc(s.wake_time)} · <span title="${esc((s.targets || []).join(", "))}">${esc(t("v61GreenDevs", "Devices: {n}", { n: (s.targets || []).length }))}</span>
        <span class="badge ok">${esc(perMonth(s.savings || {}))} · ${esc(t("v61PerYearCo2", "{kg} kg CO₂ per year", { kg: s.savings?.annual_co2_kg_saved || 0 }))}</span>
      </div>
      <div style="display:flex;gap:4px">
        <button type="button" class="btn xs v61-grn-prev" data-id="${esc(s.id)}">${esc(t("gitLibPreviewBtn", "Preview"))}</button>
        <button type="button" class="btn xs v61-grn-del" data-id="${esc(s.id)}" data-name="${esc(nameOf(s))}">✕</button>
      </div>
    </div>`;

  async function mount(fresh) {
    const card = newSettingsCard(ID, "automation");
    if (!card) return;
    const data = await loadOrSay(card, head(), "/api/v61/green-energy/schedules", () => mount());
    if (!data) return;
    const totals = data.totals || {};
    const perMonth = (x) => t("v61PerMonth", "{kwh} kWh / {cost} per month", { kwh: x.monthly_kwh_saved || 0, cost: `${x.monthly_cost_saved || 0} ${totals.currency || "EUR"}` });
    const timeField = (id, value, label) => `<input type="time" id="${id}" value="${value}" title="${esc(label)}" aria-label="${esc(label)}" />`;
    drawCard(card, `
      <div class="settings-card-head">
        <h3>${head()}</h3>
        <span class="badge ok">${esc(perMonth(totals))}</span>
      </div>
      <div class="hint" style="font-size:12px;margin-bottom:8px">${esc(t("v61GreenDesc", "Works out what switching devices off outside working hours would save in kWh, cost and CO₂. With the box ticked, Z9 also shuts them down through its agent and wakes them with Wake-on-LAN."))}</div>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:6px;margin-bottom:8px">
        <input type="text" id="v61-grn-name" placeholder="${esc(t("v61GreenNamePh", "Schedule name"))}" />
        <input type="text" id="v61-grn-targets" placeholder="${esc(t("v61GreenTargetsPh", "MACs or Hostnames (comma-sep)"))}" />
        ${timeField("v61-grn-off", "20:00", t("v61GreenOff", "Off from"))}
        ${timeField("v61-grn-on", "07:00", t("v61GreenOn", "On again from"))}
        <input type="number" id="v61-grn-watts" value="65" min="1" title="${esc(t("v61GreenWatts", "Watts per device"))}" aria-label="${esc(t("v61GreenWatts", "Watts per device"))}" />
        <div style="grid-column:1/-1;display:flex;gap:10px;flex-wrap:wrap;font-size:12px" id="v61-grn-days">
          ${DAYS.map((d, i) => `<label class="check-row" style="margin:0"><input type="checkbox" id="v61-grn-day-${d}" value="${d}" ${i < 5 ? "checked" : ""} /><span>${esc(dayName(d))}</span></label>`).join("")}
        </div>
        <div style="grid-column:1/-1;display:flex;gap:12px;flex-wrap:wrap;font-size:12px;align-items:center">
          <label class="check-row" style="margin:0"><input type="checkbox" id="v61-grn-exec" /><span>${esc(t("v61GreenExecLbl", "Switch devices automatically (asks confirmation)"))}</span></label>
          <label class="check-row" style="margin:0"><input type="checkbox" id="v61-grn-skip" checked /><span>${esc(t("v61GreenSkipUse", "Skip devices in use"))}</span></label>
        </div>
        <button type="button" class="btn xs primary" id="v61-grn-add">+ ${esc(t("v61GreenAdd", "Add Schedule"))}</button>
      </div>
      <div id="v61-grn-msg" class="hint" style="font-size:11.5px;margin-bottom:6px"></div>
      <div style="display:flex;flex-direction:column;gap:5px">
        ${(data.schedules || []).map((s) => rowHtml(s, perMonth)).join("") || `<div class="hint" style="font-size:11.5px">${esc(t("v61GreenEmpty", "No green power schedules yet."))}</div>`}
      </div>`, fresh);
    const q = (id) => card.querySelector(`#v61-grn-${id}`);
    press(q("add"), async () => {
      const body = {
        name: q("name").value, targets: q("targets").value,
        shutdown_time: q("off").value || "20:00", wake_time: q("on").value || "07:00",
        days: [...card.querySelectorAll("#v61-grn-days input:checked")].map((x) => x.value),
        watts_per_device: Number(q("watts").value || 65),
        execute_enabled: q("exec").checked, skip_in_use: q("skip").checked,
      };
      const headers = body.execute_enabled ? await stepUpHeaders(title()) : authHeaders();
      if (!headers) return;
      await post("save", body, headers);
      toast(t("v61Saved", "Saved"), "ok");
      await mount(true);
    });
    card.querySelectorAll(".v61-grn-prev").forEach((b) => b.addEventListener("click", async () => {
      b.disabled = true;
      try {
        const [off, on] = await Promise.all(["shutdown", "wake"].map((action) => post("run", { id: b.dataset.id, action, dry_run: true })));
        const how = { wol: "Wake-on-LAN", rmm_shutdown: "✓" };
        const list = (r) => (r.results || []).map((x) => `${x.target} (${how[x.method] || serverText(x.detailKey, x.detail, x.detailParams)})`).join(", ");
        say("v61-grn-msg", `🔍 ${t("v61GreenOff", "Off from")}: ${list(off)} · ${t("v61GreenOn", "On again from")}: ${list(on)}`);
      } catch (e) { say("v61-grn-msg", "❌ " + trMsg(e.message)); }
      b.disabled = false;
    }));
    card.querySelectorAll(".v61-grn-del").forEach((b) => press(b, async () => {
      if (!(await askDelete(b.dataset.name))) return;
      await post("delete", { id: b.dataset.id });
      await mount();
    }));
  }

  function init() {
    mount();
    onTabOpen("tab-settings", () => mount());
  }

  window.addEventListener("lanmap:langchange", () => { if (document.getElementById(ID)) mount(); });
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(init, 250));
  else setTimeout(init, 250);
})();

/* Z9 Control Center — Audit bundles from sites without internet (Settings): export one to a USB stick, import and read them. */
(() => {
  "use strict";

  const { t, esc, ico, toast, authHeaders, rmmHeaders, fetchJson, fetchOk, newSettingsCard, drawCard, loadOrSay, press, askDelete, onTabOpen, saveFile } = window.LanMapCore;
  const ID = "settings-v61-airgap-card";
  const title = () => `${ico("hardDrive", 16)} ${esc(t("v61AirgapTitle", "Audit Bundles from Sites Without Internet"))}`;
  const when = (ts) => window.LanMapI18n.formatDateTime(ts) || String(ts || "");

  // What came with a bundle: open tickets, devices and the audit log of that site.
  function siteHtml(r) {
    const list = (name, rows) => (rows.length ? `<div style="font-weight:700;margin-top:6px">${esc(name)} (${rows.length})</div>
      <div style="max-height:220px;overflow:auto;border:1px solid var(--border,#334155);border-radius:6px;padding:4px 8px">${rows.map((x) => `<div>${esc(x.filter(Boolean).join(" · "))}</div>`).join("")}</div>` : "");
    return list(t("v69MobOpenTkts", "Open tickets"), r.tickets.map((x) => [x.title, x.hostname, x.priority]))
      + list(t("v61AirgapLog", "Audit log"), r.audit.map((x) => [when(x.ts), x.actor, x.action, x.detail || x.name || x.hostname || x.agent_id || x.raw]))
      + list(t("v69MobDevices", "Devices"), r.devices.map((x) => [x.label, x.ip, x.mac, x.category && (window.LanMapApp?.categoryLabel?.(x.category) || x.category)]));
  }

  const rowHtml = (s) => `
    <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 8px;border:1px solid var(--border,#334155);border-radius:8px;font-size:11.5px;flex-wrap:wrap">
      <div>
        <strong>${esc(s.site_tag)}</strong> <span class="badge ok">SHA-256 ✓</span>
        <span class="hint">· ${esc(t("v61AirgapCounts", "Devices: {n} · audit entries: {a}", { n: s.node_count || 0, a: s.audit_entry_count || 0 }))} · v${esc(s.app_version || "")}</span>
      </div>
      <span style="display:inline-flex;gap:4px;align-items:center">
        <span class="hint" style="font-size:10.5px">${esc(when(s.exported_at))}</span>
        <button type="button" class="btn xs" data-ag-view="${esc(s.site_id)}">${esc(t("v75AttView", "View"))}</button>
        <button type="button" class="btn xs" data-ag-del="${esc(s.site_id)}" data-name="${esc(s.site_tag)}" title="${esc(t("deleteBtn", "Delete"))}" aria-label="${esc(t("deleteBtn", "Delete"))}">✕</button>
      </span>
      <div data-ag-body="${esc(s.site_id)}" hidden style="flex-basis:100%"></div>
    </div>`;

  async function readBundle(file) {
    try { return JSON.parse(await file.text()); }
    catch (_) { throw new Error(t("v61AirgapBad", "This is no complete Z9 audit bundle, or it was changed after the export.")); }
  }

  async function mount() {
    const card = newSettingsCard(ID, "backups");
    if (!card) return;
    const data = await loadOrSay(card, title(), "/api/v61/airgap/sites", mount, rmmHeaders());
    if (!data) return;
    const sites = data.sites || [];
    drawCard(card, `
      <div class="settings-card-head">
        <h3>${title()}</h3>
        <span class="badge">${sites.length} ${esc(t("v61AirgapSites", "imported sites"))}</span>
      </div>
      <div class="hint" style="font-size:12px;margin-bottom:8px">${esc(t("v61AirgapDesc", "Export a SHA-256 verifiable USB Audit-Pull bundle from an air-gapped Z9 Control Center instance, or import a bundle here for centralized auditing."))}</div>
      <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:10px">
        <input type="text" id="v61-ag-tag" value="airgap-site-1" placeholder="${esc(t("v61AirgapTagPh", "Site tag (e.g. ot-plant-a)"))}" style="width:180px" />
        <button type="button" class="btn xs primary" id="v61-ag-export">${esc(t("v61AirgapExport", "Export USB Audit Bundle (.json)"))}</button>
        <button type="button" class="btn xs" id="v61-ag-import">${esc(t("v61AirgapImport", "Import USB Audit Bundle"))}</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:5px">
        ${sites.map(rowHtml).join("") || `<div class="hint" style="font-size:11.5px">${esc(t("v61AirgapNone", "No air-gapped remote site bundles imported yet."))}</div>`}
      </div>`);
    press(card.querySelector("#v61-ag-export"), async () => {
      const tag = card.querySelector("#v61-ag-tag").value.trim() || "airgap-site";
      const bundle = await fetchOk("/api/v61/airgap/export-audit?site_tag=" + encodeURIComponent(tag), { headers: rmmHeaders() });
      saveFile(`z9-usb-audit-${tag.replace(/[^a-z0-9_-]/gi, "_")}.json`, new Blob([JSON.stringify(bundle, null, 2)], { type: "application/json" }));
      toast(t("v61AirgapExported", "SHA-256 verified USB Audit Bundle downloaded"), "ok");
    });
    const importBtn = card.querySelector("#v61-ag-import");
    importBtn.addEventListener("click", () => {
      const pick = Object.assign(document.createElement("input"), { type: "file", accept: ".json,application/json" });
      pick.addEventListener("change", async () => {
        importBtn.disabled = true;
        try {
          const res = await fetchOk("/api/v61/airgap/import-audit", { method: "POST", headers: authHeaders(), body: JSON.stringify(await readBundle(pick.files[0])) });
          toast(t("v61AirgapImported", "Imported {site}; the checksum matches", { site: res.site?.site_tag || "" }), "ok");
          await mount();
        } catch (e) { toast(e.message, "err"); }
        importBtn.disabled = false;
      });
      pick.click();
    });
    card.querySelectorAll("[data-ag-view]").forEach((b) => press(b, async () => {
      const box = [...card.querySelectorAll("[data-ag-body]")].find((x) => x.dataset.agBody === b.dataset.agView);
      if (box.hidden) box.innerHTML = siteHtml(await fetchJson("/api/v61/airgap/site?id=" + encodeURIComponent(b.dataset.agView), { headers: rmmHeaders() }));
      box.hidden = !box.hidden;
    }));
    card.querySelectorAll("[data-ag-del]").forEach((b) => press(b, async () => {
      if (!(await askDelete(b.dataset.name))) return;
      await fetchOk("/api/v61/airgap/delete", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: b.dataset.agDel }) });
      await mount();
    }));
  }

  function init() {
    mount();
    onTabOpen("tab-settings", mount);
  }

  window.addEventListener("lanmap:langchange", () => { if (document.getElementById(ID)) mount(); });
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(init, 250));
  else setTimeout(init, 250);
})();
