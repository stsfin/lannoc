/* Z9 Control Center — Context-aware help: the ? button, its window with a search over all topics, and what the user is
 * looking at. Other files add their own topics with window.Z9Help (registerTopic, registerSettingsTopic, registerLink). */
(() => {
  "use strict";

  const { t, esc } = window.Z9Core;

  // The help follows what is in front of the user: first an open window (Remote Desktop, a map tool, …),
  // then the sub-tab or Settings category, then the main view. Texts live in the language packs; the
  // English fallbacks here are the same as the English pack.
  const HELP_TOPICS = {
    map: ["helpTMap", "Network map", [["helpMap1", "Drag nodes to arrange your LAN; scroll to zoom and drag empty space to pan."], ["helpMap2", "Click a device to open its panel: IP, MAC, ports, uplink, services, data from your integrations, its RMM endpoint and customer, and quick actions."], ["helpMap3", "Use the Replay button to scrub 24h online/offline history, or press Ctrl+K for the Command Palette."]]],
    maptools: ["helpTMapTools", "Map tools", [["helpMapTools1", "Path tracer shows every hop between two devices and the link between each pair."], ["helpMapTools2", "Time travel and Replay step through the online and offline history; close them to go back to the live map."], ["helpMapTools3", "The chaos simulator takes devices offline on paper only, so you can see what would lose its connection. Nothing on the network changes."], ["helpMapTools4", "The discovery inbox lists devices that scans found but that are not on the map yet: add them or ignore them."]]],
    edit: ["helpTEdit", "Edit device", [["helpEdit1", "Name, category, icon, IP and MAC are saved to the map. IP and MAC also help Z9 Control Center recognise the device in the next scan."], ["helpEdit2", "Pick the customer and site from the lists, or create a new one there. Building, room and floor decide where the device appears in the room groups and floor views."]]],
    cmdb: ["cmdbPageTitle", "CMDB: devices, racks and cables", [["cmdbHint", "Devices, endpoints, racks and cables that Z9 knows, and the applications, services and other items that you add. Click one to see its owner, what it needs, what depends on it and its history."], ["cmdbHelp2", "A yellow triangle marks a double ID or serial number, or a link to something that is gone. “To check” lists them all."]]],
    itam: ["itamPage", "Assets", [["itamHint", "What you own: what it cost, what it is worth today, who has it, and when the warranty ends. Click one to hand it out, take it back or dispose of it."], ["itamStockHint", "Things that are only counted, such as patch cords or mice. Below them is the equipment with an entry of its own that is in storage."], ["itamLicHint", "How many you bought, until when, and who has one. Z9 compares that with the programs on the endpoints, and warns before a license ends and when more are in use than you bought."]]],
    omni: ["helpTOmni", "Search All", [["helpOmni1", "Type any hostname, IP, serial number, ticket word, runbook topic, or setting name (like 'smtp' or 'tray') — results group automatically across all modules."], ["helpOmni2", "Click any result to jump directly to that device, endpoint, ticket, wiki page, or Settings card without hunting through menus."]]],
    palette: ["helpTPalette", "Command palette", [["helpPalette1", "Type what you want to do: open a view, start a scan, open a setting or jump to a device. Use the arrow keys and Enter to pick, Esc to close."]]],
    table: ["helpTTable", "Devices", [["helpTable1", "The search box above the table finds devices by name, IP, MAC, site or customer. The filters in the top bar apply too."], ["helpTableColumns", "Click a column header to sort. Columns chooses which columns are shown, such as Customer, Site, Building, Room and Floor."], ["helpTableInspector", "Click any row to open the full Device Inspector sidebar, or use Export in the top bar to save a CSV inventory."]]],
    ipam: ["helpTIpam", "IPAM", [["helpIpam1", "Green squares are active IPs, gray squares are free, and badges show static reservations or DHCP leases — click any square to reserve or inspect it."], ["helpIpam2", "Use this before assigning a new static IP to a server or printer so you never create an accidental IP conflict."]]],
    stats: ["helpTStats", "Stats", [["helpStats1", "Use the buttons at the top to show all cards or one group: health and power, network and diagnostics, or cloud and infrastructure."], ["helpCards", "At the top you choose which cards this page shows. Drag a card by its title to move it, or use ◀ and ▶."], ["helpStats2", "For a TV, open the wallboard with the W key, or from the View menu of the map."]]],
    audit: ["helpTAudit", "Audit & security", [["helpCards", "At the top you choose which cards this page shows. Drag a card by its title to move it, or use ◀ and ▶."], ["helpAudit1", "Review 3-2-1 Backup Health, Config Drift, Canary Port Traps, CVE Radar, and NetBrain anomaly alerts."], ["helpAudit2", "Point NetBrain to an optional Edge NPU sidecar (e.g. Orange Pi 3 TOPS) or use built-in local classification."], ["helpAudit3", "Incidents are handled in the War Room card: claim one so others know you are on it, resolve it when it is fixed, or lock it for five minutes while you work. Ask / Wiki / Storm in the header opens the assistant, the runbook wiki and more tools in one window."]]],
    tools: ["helpTTools", "Tools", [["helpTools1", "The tabs at the top have tools for finding faults, labels for devices and cables, 3D-printed tags, guest Wi-Fi and the spelling alphabet."], ["helpTools2", "The Operations Suite (Tools → Open Suite, or Ctrl+K) has deep port scans, UPS tests, and Syslog and SNMP traps."], ["helpTools3", "Help & Setup Guides has step-by-step setup for integrations such as Windows Server, TrueNAS, IKEA DIRIGERA, Philips Hue, NUT, Pi-hole and AdGuard Home."]]],
    settings: ["helpTSettings", "Settings", [["helpSet1", "Use the category tiles or search box to find Router/Switch/Cloud APIs, Local AI, Remote Probes, and Backups."], ["helpSet2", "Router/Switch/Cloud syncs (Nebula, Aruba, RouterOS, SwOS, Nokia, Sagemcom, iLO) offer 1-click import for unmatched devices."], ["helpSetCat", "Open a category to see help for it. The search box finds a setting by name, such as smtp or VLAN."]]],
  };
  // One topic per Settings category (keys as in SETTINGS_CATS in network-map.html). The title is the
  // category tile's own label, so help and tile always use the same words.
  const SETTINGS_TOPICS = {
    appearance: ["commonCatAppearance", "Appearance & Map", [["helpSetAppearance1", "Floor plans, your own device icons, the currency and the look of the map, for everybody."], ["acctPointer", "Your name, picture, password, two-factor sign-in, language, colours and notifications are in the menu with your name, at the top right."]]],
    customization: ["helpCatCustom", "Customization & Modules", [["helpSetCustom1", "Switch between Home Lite, SMB IT, and Enterprise MSP deployment profiles or toggle individual modules to hide unused tabs and keep the UI lean."], ["helpSetCustom2", "Also holds Top-Bar & Sidebar Feature Visibility, Default Home View, Collapsible Sidebar, Custom Dashboard Builder, White-Label Branding, and Translation / String Overrides."]]],
    discovery: ["helpCatDiscovery", "Discovery & Networks", [["helpSetDiscovery1", "How often Z9 Control Center scans, which subnets and VLANs it scans, and the MAC vendor lookup."], ["helpSetDiscovery2", "The setup wizard and the factory reset are here too."], ["probeHubSub", "Deploy the single-file, read-only z9-probe.py probe on branch offices, Raspberry Pis, or remote subnets behind CGNAT. Outbound-only HTTPS with short-lived enrollment tokens and instant revocation."]]],
    network: ["commonCatNetwork", "Hardware", [["helpSetRouters1", "Connect your router or modem (ASUSWRT, UniFi, Omada, Fritz!Box, OPNsense, MikroTik RouterOS, Sagemcom) to read connected clients, DHCP leases and WAN status."], ["helpSetSwitches1", "Read ports, VLANs and neighbours from managed switches and access points (Nokia, MikroTik SwOS, HPE Aruba, Zyxel Nebula), or from any switch over SNMP v1/v2c."], ["helpSetRouters2", "Most connections need an address and an account or API key: use Test, then Save."]]],
    dns: ["commonCatDns", "DNS & Ad-Blocking", [["helpSetDns1", "Connect Pi-hole or AdGuard Home to see DNS queries, the block rate and the top clients."]]],
    telemetry: ["commonCatTelemetry", "Telemetry & Metrics", [["helpSetTelemetry1", "Prometheus and Grafana export, custom SNMP OIDs, Speedtest Tracker, the WAN monitor and the wallboard presets."]]],
    servers: ["commonCatServers", "Servers, NAS & Homelab", [["helpSetServers1", "TrueNAS, HP iLO (Redfish), Windows Server metrics and PrusaLink 3D printers."]]],
    cloud: ["helpCatCloud", "Cloud & Hybrid", [["helpSetCloud1", "Microsoft Azure, Amazon AWS, Google Cloud and Cloudflare: bring cloud networks, VPNs and machines onto the map."]]],
    rmm: ["commonCatRmm", "MSP & RMM", [["helpSetRmm1", "Settings for the built-in RMM, such as agent updates and patch policies, and connections to Intune, NinjaOne, ConnectWise, HaloPSA, MeshCentral, Syncro and Datto."], ["helpSetRmm2", "Rules for each endpoint (remote access, drives, location) are on the endpoint's own Settings tab in RMM."]]],
    automation: ["commonCatAutomation", "Automation & Power", [["helpSetAutomation1", "Ansible with Semaphore or AWX, Docker and Proxmox, flows from a Git repository, plugins, power cost, and switching devices off outside working hours."]]],
    ai: ["commonCatAi", "Local AI & Copilot", [["helpSetAi1", "Connect Ollama or another OpenAI-compatible model to ask about your network in plain language. Data only leaves your network if you point it at an online service."], ["tktAiOptHint", "The text of the ticket goes to the AI server set up above. Nothing is saved or sent on its own."], ["mcpDesc", "An AI program such as Claude Code can ask Z9 by itself about devices, alerts, outages, tickets and endpoints. It can only read, and every question is in the audit log."], ["mcpCloudWarn", "What an AI reads here is sent to the company that runs it, unless the AI runs on your own computer."]]],
    smarthome: ["helpCatSmarthome", "Smart Home & IoT", [["helpSetSmart1", "IKEA DIRIGERA, Philips Hue, Homey Pro and Home Assistant (Matter and Thread) for the IoT view."]]],
    email: ["setCatEmail", "Email", [["setHubEmailDesc", "The mail account for reports, flows and tickets, and tickets by email."], ["tktMailHint", "Z9 checks the inbox every minute. A new e-mail opens a ticket, a reply becomes a note there. Nothing in the mailbox is changed or deleted."]]],
    backups: ["commonCatBackups", "Alerts, Backups & Reports", [["helpSetAlerts1", "Where alerts go and when they stay quiet, alerts on phones and in browsers, backups, reports, moving to another server, and the standby server."]]],
    security: ["commonCatSecurity", "Security & API", [["helpSetSecurity1", "Who has to sign in, passkeys, single sign-on, API tokens, HTTPS, read-only links, and which outside services Z9 may contact."], ["helpSetSecurity2", "Change these with care. If nobody can sign in any more, run Z9 on the server with --break-glass: it shows an emergency code."]]],
    business: ["commonCatBusiness", "Business Mode (SQL Multi-User)", [["helpSetBusiness1", "Business Mode keeps data in PostgreSQL, MySQL / MariaDB, SQL Server or SQLite, for user accounts, several technicians at once, security groups and the audit log."], ["clientNetDesc", "Each client network has its own map and settings. Switching changes what the whole server shows, for everybody."]]],
    about: ["helpCatAbout", "About & Updates", [["helpSetAbout1", "Check for and install updates from GitHub Releases, and read the changelog, licences and version."]]],
  };

  const MODULE_HELP_DETECTORS = [];

  function registerHelpTopic(key, titleKey, titleFallback, bullets, detector) {
    if (!key) return;
    HELP_TOPICS[String(key)] = [String(titleKey || ""), String(titleFallback || key), Array.isArray(bullets) ? bullets : []];
    if (typeof detector === "function") MODULE_HELP_DETECTORS.push({ key: String(key), fn: detector });
  }
  function registerSettingsHelpTopic(cat, titleKey, titleFallback, bullets) {
    if (!cat) return;
    SETTINGS_TOPICS[String(cat)] = [String(titleKey || ""), String(titleFallback || cat), Array.isArray(bullets) ? bullets : []];
  }
  function registerHelpLink(ctx, link) {
    if (!ctx || !link) return;
    if (!HELP_LINKS[ctx]) HELP_LINKS[ctx] = [];
    HELP_LINKS[ctx].push(link);
  }
  window.Z9Help = {
    registerTopic: registerHelpTopic,
    registerSettingsTopic: registerSettingsHelpTopic,
    registerLink: registerHelpLink,
    listTopics: () => Object.keys(HELP_TOPICS).concat(Object.keys(SETTINGS_TOPICS).map((k) => `set:${k}`)),
    open: openContextHelp,
  };

  // Which topic fits what the user is looking at: an open window first, then the sub-tab or Settings
  // category, then the main view. Returns a HELP_TOPICS key or "set:<category>".
  function detectActiveContext() {
    for (const d of MODULE_HELP_DETECTORS) {
      try { if (d.fn()) return d.key; } catch (_) {}
    }
    const q = (s) => document.querySelector(s);
    const body = document.body;
    const vis = (id) => {
      const el = document.getElementById(id);
      return el && !el.classList.contains("hidden") && el.style.display !== "none";
    };
    // Windows from Z9UI.openModal have random ids: tell them apart by what is inside. Last = on top.
    const lm = [...document.querySelectorAll(".lmui-backdrop")].pop();
    if (lm) {
      if (lm.querySelector("#v56-rd-status, #v56-rd-stage")) {
        const tab = lm.querySelector(".v74-rd-tabs [data-rd-tab].primary")?.dataset.rdTab;
        return tab && tab !== "desktop" ? "term" : "rd";
      }
      if (lm.querySelector("#v56-pty-st")) return "term";
      if (lm.querySelector(".v69fm, #v69fm-rpath")) return "files";
      if (lm.querySelector("#v68-log-list")) return "rmmsessions";
      if (lm.querySelector("#v63-mg-go")) return "rmmmerge";
      if (lm.querySelector(".lmui-dialog-title span")?.textContent === t("sosBtn", "Support with a PIN")) return "sos";
    }
    const deep = q("#v59-rmm-deep-modal");
    if (deep) return { apps: "rmmapps", files: "files", probe: "serverscan", config: "remcfg", usb: "usb", macos: "filevault" }[deep.querySelector("[data-tab-id].primary")?.dataset.tabId] || "rmmdeep";
    const ops = q("#v60-ent-modal");
    if (ops) return { wiki: "wiki", tickets: "tickets", compliance: "cfgrules", status_psa: "statuspages", timemachine: "snapshots", storm: "storm" }[ops.querySelector("[data-tab-id].primary")?.dataset.tabId] || "ask";
    if (q("#account-window.open")) return "account";
    if (q("#z9-nav-window.open")) return "sidebar";
    if (q("#v45-ai-modal.open")) return "aichat";
    if (q("#v61-omni-backdrop.open")) return "omni";
    if (q("#nocp-suite-backdrop.open")) return "nocsuite";
    if (q("#nocp-cmd-backdrop.open")) return "palette";
    if (q("#v42-tt-modal.open, #v42-pt-modal.open, #v42-inbox-modal.open, #v42-tools-modal.open, #v44-chaos-modal, #replay-export-modal")) return "maptools";
    if (body.classList.contains("wallboard-mode") || body.classList.contains("ln-wallboard-active")) return "wallboard";
    if (window.Z9Flyby?.isActive?.()) return "maptools";
    if (body.classList.contains("nocp-readonly") || new URLSearchParams(location.search).get("guest")) return "guest";
    if (vis("v61-msp-view")) return "msp";
    if (vis("settings-view")) {
      if (q("#v26-set-back")) {
        const cats = new Set([...document.querySelectorAll("#settings-view .settings-card[data-settings-cat]:not(.hidden), #settings-view .settings-card[data-v26-cat]:not(.hidden)")]
          .filter((el) => el.offsetParent).map((el) => el.dataset.settingsCat || el.dataset.v26Cat));
        const only = cats.size === 1 ? [...cats][0] : "";
        if (SETTINGS_TOPICS[only]) return `set:${only}`;
      }
      return "settings";
    }
    if (vis("tickets-view")) return "tickets";
    if (vis("kb-view")) return "wiki";
    if (vis("cmdb-view") || q("#z9-cmdb-window")) return "cmdb";
    if (vis("itam-view") || q("#z9-itam-window")) return "itam";
    if (vis("rmm-view")) {
      if (q("#rmm-host-back")) return "rmmhost";
      if (q("#v76-probe-back")) return "rmmprobe";
      if (q("#v74-rmm-back")) return "rmmep";
      const sub = q("#rmm-view [data-rmm-sub].primary")?.dataset.rmmSub;
      if (sub === "ops25") {
        const o25 = q("#v25-ops-hub [data-tab-id].primary")?.dataset.tabId;
        return { maint: "rmm_maint", rings: "rmm_rings", tls: "rmm_tls", containers: "rmm_containers", wan: "rmm_wan", nocpro: "rmm_nocpro" }[o25] || "rmm_maint";
      }
      if (sub === "msp27") {
        const p27 = q("#v27-msp-hub [data-tab-id].primary")?.dataset.tabId;
        return { policies: "rmm_policies", psa: "rmm_psa", portal: "rmm_portal", fields: "rmm_fields", integrations: "rmm_integrations", nocpro: "rmm_nocpro" }[p27] || "rmm_policies";
      }
      return { deploy: "rmmdeploy", groups: "rmmgroups", customers: "rmmcustomers", logalerts: "rmmalerts", rbac: "rmmrbac" }[sub] || "rmm";
    }
    if (vis("campus-view")) return "campus";
    if (vis("flows-view")) {
      const sub = q("#flows-view .v41-pill[data-sub].active")?.dataset.sub;
      return ["selfheal", "ansible", "vault", "console", "wol"].includes(sub) ? sub : "flows";
    }
    if (vis("rack-view")) return "rack";
    if (vis("audit-view")) return "audit";
    if (vis("stats-view")) return "stats";
    if (vis("tools-view")) {
      const sub = q("#tools-view .v41-pill[data-sub].active")?.dataset.sub;
      return ["studio", "tags3d", "guestwifi"].includes(sub) ? sub : "tools";
    }
    if (vis("ipam-view")) return "ipam";
    if (vis("table-view")) return "table";
    if (vis("zigbee-view")) return "zigbee";
    if (vis("services-view")) return "services";
    if (window.Z9App?.getProtocolSubMap?.()) return "zigbee";
    if (window.Z9Replay?.isActive?.()) return "maptools";
    if (window.Z9App?.getSelectedNode?.() && !body.classList.contains("insp-collapsed")) return "edit";
    return "map";
  }

  function getContextHelp(ctx) {
    const st = String(ctx).startsWith("set:") ? SETTINGS_TOPICS[String(ctx).slice(4)] : null;
    const tp = st || HELP_TOPICS[ctx] || HELP_TOPICS.map;
    const title = st ? `${t("helpTSettings", "Settings")}: ${t(st[0], st[1])}` : t(tp[0], tp[1]);
    return [title, tp[2].map(([k, fb]) => t(k, fb, { url: `${location.origin}/sos` })).filter(Boolean)];  // {url}: support with a PIN
  }

  const openSettingsCat = (cat) => { document.getElementById("tab-settings")?.click(); setTimeout(() => window._openSettingsCategory?.(cat), 90); };
  const HELP_LINKS = {
    map: [{ k: "mapFilterBtn", fb: "Filters", fn: () => document.getElementById("v55-map-filter-btn")?.click() }],
    stats: [{ k: "helpWbTitle", fb: "NOC Wallboard", fn: () => window.Z9Features.open("wallboard", () => window.Z9Wallboard.toggle(true)) }],
    audit: [{ k: "commonCatSecurity", fb: "Security & API", fn: () => openSettingsCat("security") }],
    rmm: [{ k: "commonCatRmm", fb: "MSP & RMM Settings", fn: () => openSettingsCat("rmm") }],
    rmmep: [{ k: "commonCatRmm", fb: "MSP & RMM Settings", fn: () => openSettingsCat("rmm") }],
    flows: [{ k: "commonCatAi", fb: "Local AI & Copilot", fn: () => openSettingsCat("ai") }],
    wallboard: [{ k: "helpWbSettings", fb: "Wallboard Presets", fn: () => openSettingsCat("telemetry") }],
  };

  function helpList(items) {
    return `<ul style="margin:0;padding-inline-start:18px;display:flex;flex-direction:column;gap:8px">${items.map((b) => `<li>${esc(b)}</li>`).join("")}</ul>`;
  }

  const manualLinks = (pages) => pages.map((p) => `<a class="btn xs" href="${esc(p.url)}" target="_blank" rel="noopener noreferrer" data-i18n-skip>${esc(p.title)} ↗</a>`).join("");

  let closeOpenHelp = null;
  // Most topics are in files of their own, which are loaded with the first opening. Without them the topics of this file remain.
  function openContextHelp() {
    const ctx = detectActiveContext();
    return window.Z9Features.load("guides").catch(() => {}).then(() => showHelp(ctx));
  }
  function showHelp(ctx) {
    closeOpenHelp?.();
    const [title, bullets] = getContextHelp(ctx);
    const links = (HELP_LINKS[ctx] || []).map((l) => ({ label: t(l.k, l.fb), fn: l.fn }));
    const allTopics = Object.keys(HELP_TOPICS).concat(Object.keys(SETTINGS_TOPICS).map((k) => `set:${k}`)).map((k) => {
      const [tt, bb] = getContextHelp(k);
      return { k, title: tt, bullets: bb };
    });
    const guides = window.Z9HelpGuides?.sections() || [], manual = window.Z9HelpManual;
    const modal = document.createElement("div");
    modal.id = "v54-ctx-help-modal";
    modal.style.cssText = "position:fixed;inset:0;z-index:2147483000;background:rgba(2,6,23,.65);display:flex;align-items:center;justify-content:center;padding:16px";
    modal.innerHTML = `
      <div class="modal-card" style="width:min(620px,95vw);max-height:85vh;display:flex;flex-direction:column;overflow:hidden">
        <div style="display:flex;justify-content:space-between;align-items:center;padding:12px 16px;border-bottom:1px solid var(--border,#334155);background:var(--panel-2,#1e293b)">
          <h3 style="margin:0;font-size:14px;display:inline-flex;align-items:center;gap:6px">${window.Z9Icons?.svgIcon ? window.Z9Icons.svgIcon("help", 16) : "?"}${esc(title)}</h3>
          <button type="button" class="btn xs" id="v54-help-x">✕</button>
        </div>
        <div style="padding:12px 16px;font-size:12.5px;line-height:1.55;overflow:auto;display:flex;flex-direction:column;gap:10px">
          <input type="text" id="v54-help-search" placeholder="${esc(t("helpSearchPh", "Search all help topics & guides…"))}" style="width:100%" />
          <div id="v54-help-body">${helpList(bullets)}</div>
          <div id="v54-help-manual" hidden style="display:flex;flex-wrap:wrap;gap:6px;align-items:center;padding-top:8px;border-top:1px solid var(--border);font-size:11.5px"></div>
          ${links.length ? `<div style="display:flex;flex-wrap:wrap;gap:6px;padding-top:6px;border-top:1px solid var(--border)">
            ${links.map((l, i) => `<button type="button" class="btn xs" data-hq="${i}">${esc(l.label)} ↗</button>`).join("")}
          </div>` : ""}
          <div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center;padding-top:8px;border-top:1px solid var(--border);font-size:11.5px">
            <span class="hint" style="margin:0">${esc(t("helpMore", "More help:"))}</span>
            <button type="button" class="btn xs" id="v90-help-guides">${esc(t("helpGuides", "Help & Setup Guides"))}</button>
            <a class="btn xs" href="https://z9.fi/manual/" target="_blank" rel="noopener noreferrer">${esc(t("helpManualAll", "The whole manual"))} ↗</a>
            <a class="btn xs" href="https://github.com/stsfin/lannoc/blob/main/FEATURES.md" target="_blank" rel="noopener noreferrer">${esc(t("helpFeatures", "Feature list"))} ↗</a>
          </div>
          <div class="hint" style="margin:0;font-size:11px">${esc(t("helpShortcuts", "Shortcuts: Ctrl+K command palette · Ctrl+Shift+F Search All · W wallboard · F 3D flyby · Ctrl+Z / Ctrl+Y undo and redo · Esc close or leave the wallboard"))}</div>
        </div>
      </div>
    `;
    document.body.appendChild(modal);
    const showManual = (pages) => {
      const box = modal.querySelector("#v54-help-manual");
      box.hidden = !pages.length;
      box.style.display = pages.length ? "flex" : "none";
      box.innerHTML = `<span class="hint" style="margin:0">${esc(t("helpManual", "In the manual (in English):"))}</span>${manualLinks(pages)}`;
    };
    showManual(manual?.of(ctx) || []);
    const close = () => { modal.remove(); window.removeEventListener("keydown", onKey, true); closeOpenHelp = null; };
    const onKey = (e) => { if (e.key === "Escape") { e.stopImmediatePropagation(); close(); } };
    closeOpenHelp = close;
    window.addEventListener("keydown", onKey, true);
    modal.querySelector("#v54-help-x")?.addEventListener("click", close);
    modal.addEventListener("click", (e) => { if (e.target === modal) close(); });
    modal.querySelectorAll("[data-hq]").forEach((b) => b.addEventListener("click", () => {
      const item = links[Number(b.dataset.hq)];
      close();
      if (item && item.fn) item.fn();
    }));
    const openGuides = () => { close(); window.Z9Features.open("guides", () => window.Z9HelpGuides.open()); };
    modal.querySelector("#v90-help-guides")?.addEventListener("click", openGuides);
    const search = modal.querySelector("#v54-help-search");
    search?.addEventListener("input", (e) => {
      const q = String(e.target.value || "").trim().toLowerCase();
      const bodyEl = modal.querySelector("#v54-help-body");
      if (!bodyEl) return;
      if (!q) { bodyEl.innerHTML = helpList(bullets); showManual(manual?.of(ctx) || []); return; }
      const hit = (s) => String(s || "").toLowerCase().includes(q);
      const matched = allTopics.filter((tp) => hit(tp.title) || tp.bullets.some(hit));
      const pages = manual?.find(q) || [];
      showManual(pages);
      const gMatched = guides.filter((g) => hit(g.title) || g.items.some(hit));
      const html = matched.map((tp) => `<div style="margin-bottom:8px"><b style="color:var(--accent)">${esc(tp.title)}</b><ul style="margin:4px 0 0;padding-inline-start:18px">${tp.bullets.map((b) => `<li>${esc(b)}</li>`).join("")}</ul></div>`).join("")
        + gMatched.map((g) => `<div style="margin-bottom:8px"><b style="color:var(--accent)">${esc(g.title)}</b> <button type="button" class="btn xs v90-help-guide-open">${esc(t("helpGuides", "Help & Setup Guides"))} ↗</button><ul style="margin:4px 0 0;padding-inline-start:18px">${g.items.filter((it) => hit(it) || hit(g.title)).slice(0, 6).map((it) => `<li>${esc(it)}</li>`).join("")}</ul></div>`).join("");
      bodyEl.innerHTML = html || (pages.length ? "" : `<div class="hint">${esc(t("helpNoMatch", "No matching help topics found."))}</div>`);
      bodyEl.querySelectorAll(".v90-help-guide-open").forEach((b) => b.addEventListener("click", openGuides));
    });
    setTimeout(() => search?.focus(), 30);
  }
  window.Z9OpenContextHelp = openContextHelp;

  function mountFloatingHelpButton() {
    if (document.getElementById("v54-ctx-help-btn")) return;
    const btn = document.createElement("button");
    btn.id = "v54-ctx-help-btn";
    btn.type = "button";
    btn.textContent = "?";
    btn.title = t("helpTip", "Contextual Help for Current View");
    // The button must not take the focus: some topics belong to the card or field the user is in.
    btn.addEventListener("mousedown", (ev) => ev.preventDefault());
    btn.addEventListener("click", (ev) => { ev.stopPropagation(); openContextHelp(); });
    document.body.appendChild(btn);
  }

  function boot() {
    setTimeout(mountFloatingHelpButton, 600);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
