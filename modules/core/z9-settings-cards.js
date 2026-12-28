/* Z9 Control Center — The cards of Settings: their order, and loading the scripts of a section when it is opened. */
(() => {
  "use strict";

  const { t, esc } = window.LanMapCore;

  // Sections with scripts that wait. In network-map.html they have data-feature="set_<section>".
  const SECTIONS = ["appearance", "customization", "discovery", "network", "telemetry", "servers", "cloud", "rmm", "automation", "ai", "smarthome", "backups", "security", "business"];

  // Every card in its place. [id, section, title key, title, …]: its script waits, and until then the title stands there, so that
  // the counts of the sections and the search know the card. Without brackets: it is there from the start.
  const CARDS = [
    ["settings-network-devices-card", "network", "hwListTitle", "Network devices"],
    "settings-language-card", "settings-reports-card", "settings-networks-card", "settings-scanner-card", "settings-display-card",
    "settings-webhooks-card", "settings-maclookup-card", "settings-topo-backups-card", "settings-custom-icons-card",
    "settings-wan-wallboard-card", "settings-prusa-card", "settings-truenas-card", "settings-windows-card", "settings-dirigera-card",
    "settings-hue-card", "settings-snmp-card", "settings-ilo-card", "settings-homey-card", "settings-speedtest-card", "settings-ha-card",
    "settings-floorplan-card", "v54-map-gui-card", "settings-access-pin-card",
    ["settings-v56-tls-card", "security", "v56TlsTitle", "Domain, HTTPS & SSL/TLS (Let's Encrypt / Custom Keys)"],
    ["settings-ssh-devices-card", "security", "sshDevTitle", "Known SSH Devices"],
    "settings-prometheus-card", "settings-onboarding-card", "settings-merge-card", "settings-mobile-devices-card", "settings-about-card",
    ["settings-v39-lldp-card", "discovery", "v39LldpTitle", "LLDP / CDP Physical Link Discovery"],
    "settings-v39-updater-card",
    ["settings-v40-maint-card", "backups", "v40MaintTitle", "Planned Maintenance Windows"],
    ["settings-v40-assets-card", "rmm", "v40AssetsTitle", "MSP Hardware Asset Register"],
    ["settings-v35-digest-card", "backups", "v35DigestTitle", "Speedtest, Fiber & Audit Digest Preview"],
    ["settings-v37-quick-actions-card", "automation", "v37QaTitle", "Docker & Proxmox VE Quick-Actions"],
    ["settings-v46-canary-card", "security", "v46CanaryTitle", "Canary / Honeypot Port Trap"],
    ["settings-v41-power-card", "automation", "v41PowerTitle", "Power Cost & Thermal"],
    ["settings-v31-azure-card", "cloud", "v31AzureTitle", "Microsoft Azure Hybrid Cloud"],
    ["settings-v37-gcp-card", "cloud", "v37GcpTitle", "Google Cloud Platform (GCP) Hybrid Cloud"],
    ["settings-v34-pg-card", "business", "v34PgTitle", "Business Mode — SQL Multi-User Backend"],
    ["settings-v34-users-card", "business", "v34UsersTitle", "Users & Security Groups (RBAC)"],
    ["settings-v34-audit-card", "business", "v34SessionsTitle", "Active Sessions & Audit Log"],
    "settings-v37-require-login-card",
    ["settings-v37-totp-card", "security", "v37TotpTitle", "Two-Factor Authentication (TOTP 2FA)"],
    ["settings-v33-cloud-card", "cloud", "v33CloudTitle", "AWS & Cloudflare Tunnels / DNS"],
    ["settings-v38-agent-card", "discovery", "v38AgentTitle", "Remote Site Push Agent (lannoc-agent.py)"],
    ["settings-v38-alerts-card", "backups", "v38AlertTitle", "Alert Routing, Quiet Hours & Native Presets"],
    ["settings-v39-status-card", "telemetry", "v39StatusTitle", "Built-in Status Page (/status) & Uptime Kuma"],
    ["settings-v39-diff-card", "network", "v39DiffTitle", "Oxidized-Lite Config Diff Viewer"],
    "settings-v35-oidc-card",
    ["settings-v65-api-tokens-card", "security", "tokCardTitle", "API Tokens & Scoped Access"],
    ["settings-external-lookups-card", "security", "extLkTitle", "Outside Lookups & Privacy"],
    ["settings-v35-vpn-card", "network", "v35VpnTitle", "Tailscale / Headscale / NetBird VPN Mesh"],
    ["settings-v36-git-backup-card", "backups", "v36GitTitle", "Git-Backed Topology & Config History"],
    "settings-v48-branding-card",
    ["settings-v48-ticketing-card", "rmm", "v48TicketTitle", "Ticketing System Integrations (Zendesk / Jira / Zoho / Zammad)"],
    ["settings-v48-itglue-card", "rmm", "v48ItgTitle", "IT Glue MSP Documentation Sync"],
    ["p17-ha-card", "backups", "p17HaTitle", "Active-Passive HA Failover"],
    ["p19-checkmk-card", "telemetry", "p19CmkTitle", "Checkmk REST API v1"],
    ["settings-v60-stepup-card", "security", "v60StepUpTitle", "RMM Destructive-Task Step-Up Confirmation & Passkeys / SSO"],
    ["settings-v60-mdm-card", "rmm", "v60MdmTitle", "Microsoft Intune & Omnissa Workspace ONE UEM"],
    ["settings-v60-warranty-card", "rmm", "v60WarrantyTitle", "Hardware Warranty & Serial Lookup (Dell / HP / Lenovo)"],
    ["settings-v60-push-card", "backups", "v60PushTitle", "Mobile Push Notifications (ntfy / Gotify)"],
    ["v55-multiwan-card", "network", "v55MwTitle", "Dual / Multi-ISP Redundant WAN"],
    ["v55-replay-report-card", "backups", "v55RepClipTitle", "Incident Replay Clip Attachments"],
    "v56-campus-mode-card",
    ["settings-v56-lang-editor-card", "customization", "v56LeTitle", "Dynamic Language String Editor (Custom Translations)"],
    "settings-v59-card-vis",
    ["settings-v59-mxtoolbox-card", "security", "v59DnsblTitle", "BGP / ASN, DNSBL & Mailhost Blacklist Audit"],
    ["settings-v62-ca-card", "security", "v71CaTitle", "Private CA for Your LAN"],
    ["settings-v88-rdwebrtc-card", "rmm", "v88RdRtcTitle", "Remote Desktop: WebRTC"],
    ["settings-v62-apppatch-card", "rmm", "v71ApTitle", "Third-Party App Auto-Patching (winget / apt / brew)"],
    ["z9-phase29-card", "rmm", "v82TabScorecard", "Scorecard", "v82TabPatch", "Patch Policies", "v82TabComStore", "ComStore", "v61AirgapLog", "Audit log"],
    "settings-dnsblocker-card",
    ["settings-v49-cmdb-card", "rmm", "v49CmdbTitle", "NetBox / Snipe-IT comparison"],
    "settings-v49-audio-card", "settings-v29-profiles-card", "settings-v30-ansible-card", "settings-v61-homeview-card",
    ["settings-v61-green-card", "automation", "v61GreenTitle", "Off-Hours Power Savings Calculator"],
    ["settings-v61-airgap-card", "backups", "v61AirgapTitle", "Audit Bundles from Sites Without Internet"],
    ["settings-v50-scheduler-card", "automation", "v50SchedTitle", "24/7 Autonomous Flow Scheduler & Approvals"],
    ["settings-v50-jsm-card", "rmm", "v50JsmTitle", "JSM Assets comparison"],
    ["settings-v50-workspaces-card", "business", "v50WsTitle", "List of client networks"],
    ["settings-v50-status-card", "backups", "v50StatusTitle", "White-Label Public / Internal Status Page"],
    ["settings-v30-rmm-card", "rmm", "", "Syncro MSP & Datto RMM (API v2)"],
    "p17-ui-visibility-card",
    ["settings-v51-ai-opts-card", "ai", "v51AiOptsTitle", "Deeper Local AI Features (Opt-In)"],
    ["v63-dash-builder", "customization", "v63DashTitle", "Custom Drag-and-Drop Dashboard Builder"],
    "dns-control-card", "z9-modules-card",
    ["p30-security-card", "security", "v86TabCve", "CVE Radar", "v86TabLaps", "Built-In LAPS", "v86TabEd25519", "Ed25519 Key"],
    ["settings-git-library-card", "automation", "gitLibTitle", "Git-Backed Library (Flows & Rules)"],
    ["settings-v45-ai-card", "ai", "v45AiCardTitle", "Local AI / Ollama Z9 Copilot"],
    ["v43-secrets-card", "security", "v43SecTitle", "External Secrets Bridge"],
    "v43-push-card",
    ["settings-v26-bundle-card", "backups", "v26BundleTitle", "Migration Bundle (Export / Import All)"],
    ["v54-remote-probes-card", "discovery", "v52ProbeTitle", "Remote Network Probes (Multi-Site / CGNAT)"],
    ["settings-v56-rmm-agent-card", "rmm", "v56RmmSettingsTitle", "RMM Agent Settings & Auto-Update Policy"],
    ["v52-cloud-backup-card", "backups", "v52CbTitle", "TrueNAS & Google Drive Automated Backups"],
    ["v53-plugins-card", "automation", "v53PlugTitle", "Z9 Control Center Plugin SDK (/data/plugins/)"],
    "settings-v53-remote-edge-card",
  ];

  // Parts of the page that are there from the start, but do nothing until the scripts of a section have run.
  const ASLEEP = {
    appearance: "#settings-floorplan-card",
    telemetry: "#settings-snmp-card, #settings-speedtest-card, #settings-prometheus-card, #settings-wan-wallboard-card",
    servers: "#settings-prusa-card, #settings-truenas-card, #settings-windows-card, #settings-ilo-card",
    smarthome: "#settings-homey-card",
    backups: "#settings-webhooks-card, #settings-reports-card",
    security: "#btn-gen-api-key, #btn-revoke-api-key",
  };

  const view = document.getElementById("settings-view");
  const grid = view?.querySelector(".settings-grid");
  if (!grid) return;

  const ids = CARDS.map((c) => (Array.isArray(c) ? c[0] : c));
  const waiting = new Map(); // card id -> what stands in its place
  const feature = (section) => `set_${section}`;

  function drawTitle(box, card) {
    const names = [];
    for (let i = 2; i < card.length; i += 2) names.push(card[i] ? t(card[i], card[i + 1]) : card[i + 1]);
    box.innerHTML = `<div class="settings-card-head"><h2>${esc(names.join(" · "))}</h2></div>`;
  }

  // Before the first card that comes later in the list.
  function place(el, id) {
    const later = ids.slice(ids.indexOf(id) + 1).map((x) => waiting.get(x) || document.getElementById(x)).find((x) => x?.parentElement === grid);
    const isThere = el.parentElement === grid;
    if (later && !(isThere && el.compareDocumentPosition(later) & Node.DOCUMENT_POSITION_FOLLOWING)) grid.insertBefore(el, later);
    else if (!isThere) grid.append(el);
  }

  function takePlace(card) {
    const box = waiting.get(card.id);
    if (!box) return place(card, card.id);
    waiting.delete(card.id);
    card.classList.toggle("hidden", box.classList.contains("hidden"));
    box.replaceWith(card);
    tellSoon();
  }

  // The links under the titles of cards show whether another card is in use.
  let telling = 0;
  function tellSoon() {
    clearTimeout(telling);
    telling = setTimeout(() => window.dispatchEvent(new CustomEvent("lanmap:page-loaded", { detail: "settings" })), 100);
  }

  const sleep = (section, on) => {
    if (ASLEEP[section]) document.querySelectorAll(ASLEEP[section]).forEach((el) => { el.inert = on; el.style.opacity = on ? "0.55" : ""; });
  };

  // The scripts of a section have run. A card that is not there soon after does not exist here, for example without the rights for it.
  function woken(section) {
    sleep(section, false);
    setTimeout(() => {
      for (const [id, box] of waiting) {
        if (box.dataset.settingsCat !== section) continue;
        waiting.delete(id);
        box.remove();
      }
      window._refreshSettingsHub?.();
    }, 10000);
  }

  const loads = new Map();
  function load(section) {
    if (!loads.has(section)) {
      const run = window.LanMapFeatures.load(feature(section));
      loads.set(section, run);
      run.then(() => woken(section), () => loads.delete(section));
    }
    return loads.get(section);
  }

  // Settings shows this section ("hub": the overview, "all": every one). Says so on the page while it loads, or when it could not.
  let shown = "hub";
  function show(section) {
    if (section === shown) return;
    shown = section;
    const now = section === "all" ? SECTIONS : SECTIONS.filter((s) => s === section);
    now.forEach((s) => load(s).catch(() => {})); // loadPage() says what went wrong
    window.LanMapFeatures.loadPage(now.map(feature), "settings-view");
  }

  for (const card of CARDS) {
    if (!Array.isArray(card)) continue;
    const box = document.createElement("div");
    box.className = "settings-card hidden";
    box.dataset.v26Cat = box.dataset.settingsCat = card[1];
    box.dataset.waitsFor = card[0];
    if (card[0] === "settings-network-devices-card") box.style.gridColumn = "1 / -1";
    drawTitle(box, card);
    waiting.set(card[0], box);
  }
  for (const [id, box] of [...waiting].reverse()) {
    if (document.getElementById(id)) waiting.delete(id);
    else place(box, id);
  }
  SECTIONS.forEach((s) => sleep(s, true));

  new MutationObserver((changes) => {
    for (const change of changes) for (const el of change.addedNodes) {
      if (el.parentElement === grid && ids.includes(el.id)) takePlace(el);
    }
  }).observe(grid, { childList: true });

  // Loaded after all, with the button of the message.
  window.addEventListener("lanmap:page-loaded", (e) => SECTIONS.filter((s) => String(e.detail).split(" ").includes(feature(s))).forEach(load));

  window.addEventListener("lanmap:langchange", () => CARDS.forEach((c) => { if (waiting.has(c[0])) drawTitle(waiting.get(c[0]), c); }));

  // Goes to a card of Settings, also from another page. Its script may have to load first.
  function open(id, section) {
    document.getElementById("tab-settings")?.click();
    const jump = (tries) => {
      const card = document.getElementById(id);
      if (card?.offsetParent) {
        card.scrollIntoView({ behavior: "smooth", block: "center" });
        card.style.outline = "2px solid var(--accent, #0ea5e9)";
        setTimeout(() => { card.style.outline = ""; }, 1800);
      } else if (tries) setTimeout(() => jump(tries - 1), 150);
    };
    setTimeout(() => {
      const card = document.getElementById(id) || waiting.get(id);
      // The section the card is really in; "all" if it has none, so it is never hidden.
      window._openSettingsCategory(card?.dataset.settingsCat || card?.dataset.v26Cat || section || "all");
      setTimeout(() => jump(70), 200);
    }, 120);
  }

  window.LanMapSettingsCards = {
    show,
    open,
    // For a page that shows whether something in Settings is in use. When it fails, the section says why once it is opened.
    loadQuietly: (sections) => SECTIONS.filter((s) => sections.includes(s)).forEach((s) => load(s).catch(() => {})),
    // For a search through all that is written on the cards. Done when each section has loaded, or could not.
    loadAll: () => Promise.allSettled(SECTIONS.map(load)),
    isWaiting: () => waiting.size > 0,
  };
  window._refreshSettingsHub?.();
})();
