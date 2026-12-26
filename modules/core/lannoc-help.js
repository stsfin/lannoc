/* Z9 Control Center — Context-aware help: the ? button, its window with a search over all topics, and what the user is
 * looking at. Other files add their own topics with window.LanMapHelp (registerTopic, registerSettingsTopic, registerLink). */
(() => {
  "use strict";

  const { t, esc } = window.LanMapCore;

  // The help follows what is in front of the user: first an open window (Remote Desktop, a map tool, …),
  // then the sub-tab or Settings category, then the main view. Texts live in the language packs; the
  // English fallbacks here are the same as the English pack.
  const HELP_TOPICS = {
    map: ["v90HelpTMap", "Network map", [["v54HelpMap1", "Drag nodes to arrange your LAN; scroll to zoom and drag empty space to pan."], ["v90HelpMap2", "Click a device to open its panel: IP, MAC, ports, uplink, services, data from your integrations, its RMM endpoint and customer, and quick actions."], ["v54HelpMap3", "Use the Replay button to scrub 24h online/offline history, or press Ctrl+K for the Command Palette."]]],
    maptools: ["v90HelpTMapTools", "Map tools", [["v90HelpMapTools1", "Path tracer shows every hop between two devices and the link between each pair."], ["v90HelpMapTools2", "Time travel and Replay step through the online and offline history; close them to go back to the live map."], ["v90HelpMapTools3", "The chaos simulator takes devices offline on paper only, so you can see what would lose its connection. Nothing on the network changes."], ["v90HelpMapTools4", "The discovery inbox lists devices that scans found but that are not on the map yet: add them or ignore them."]]],
    edit: ["v90HelpTEdit", "Edit device", [["v90HelpEdit1", "Name, category, icon, IP and MAC are saved to the map. IP and MAC also help Z9 Control Center recognise the device in the next scan."], ["v90HelpEdit2", "Pick the customer and site from the lists, or create a new one there. Building, room and floor decide where the device appears in the room groups and floor views."]]],
    msp: ["v90HelpTMsp", "MSP dashboard", [["v61HelpMsp1", "This is your morning health check: see at a glance what % of endpoints need OS patches, how many are offline/stale (>7 days), and whether Antivirus & BitLocker/FileVault are turned on."], ["v61HelpMsp2", "Click any Customer Health Card to jump straight into that customer's endpoints in RMM, or scroll down to export monthly billable seat counts as CSV."], ["v61HelpMsp3", "Want this as your first page on login? Go to Settings → Appearance & Map → Default Home View and pick MSP Command Dashboard."]]],
    omni: ["v90HelpTOmni", "Search All", [["v61HelpOmni1", "Type any hostname, IP, serial number, ticket word, runbook topic, or setting name (like 'smtp' or 'tray') — results group automatically across all modules."], ["v61HelpOmni2", "Click any result to jump directly to that device, endpoint, ticket, wiki page, or Settings card without hunting through menus."]]],
    palette: ["v90HelpTPalette", "Command palette", [["v90HelpPalette1", "Type what you want to do: open a view, start a scan, open a setting or jump to a device. Use the arrow keys and Enter to pick, Esc to close."]]],
    table: ["v90HelpTTable", "Devices", [["v90HelpTable1", "The search box above the table finds devices by name, IP, MAC, site or customer. The filters in the top bar apply too."], ["v90HelpTable2", "Click a column header to sort. Columns chooses which columns are shown, such as Customer, Site, Building, Room and Floor."], ["v61HelpTable2", "Click any row to open the full Device Inspector sidebar, or use Export in the top bar to save a CSV inventory."]]],
    ipam: ["v90HelpTIpam", "IPAM", [["v61HelpIpam1", "Green squares are active IPs, gray squares are free, and badges show static reservations or DHCP leases — click any square to reserve or inspect it."], ["v61HelpIpam2", "Use this before assigning a new static IP to a server or printer so you never create an accidental IP conflict."]]],
    zigbee: ["v90HelpTIot", "IoT", [["v61HelpZigbee1", "View smart-home sensors and Zigbee/Matter devices synced from IKEA Dirigera, Philips Hue, Homey or Home Assistant."], ["v61HelpZigbee2", "Battery and state come from the last sync; Inspect opens the device on its Zigbee or Matter sub-map."]]],
    services: ["v90HelpTServices", "Services", [["v61HelpSvc1", "See the web interfaces, open ports, Docker containers, TrueNAS apps and Kubernetes pods found on each device."], ["v61HelpSvc2", "Probe Services checks the ports again; 'open at last scan' means the port was open then and has not been checked since."]]],
    rack: ["v90HelpTRack", "Rack", [["v54HelpRack1", "Drag devices into U-slots and choose Single PDU-A, Single PDU-B, or Dual-PSU A+B power feeds."], ["v54HelpRack2", "Simulate UPS-A or UPS-B failure to highlight single-corded SPOFs in your cabinets."]]],
    flows: ["v90HelpTFlows", "Automation: flow builder", [["v54HelpFlows1", "Click blocks in the left palette to add them, drag to arrange, and wire green (OK) or red (Fail) branches."], ["v54HelpFlows2", "Use AI Build to generate workflows from natural language, or click { } JSON to edit the flow JSON directly."], ["v54HelpFlows3", "Use Inbound Flow Webhooks below the canvas to trigger flows from Home Assistant, Grafana, or NUT."]]],
    stats: ["v90HelpTStats", "Stats", [["v90HelpStats1", "Use the buttons at the top to show all cards or one group: health and power, network and diagnostics, or cloud and infrastructure."], ["v54HelpStats2", "Launch NOC Wallboard TV Mode from Tools (or append ?wallboard=1 to the URL) for kiosk displays."]]],
    audit: ["v90HelpTAudit", "Audit & security", [["v54HelpAudit1", "Review 3-2-1 Backup Health, Config Drift, Canary Port Traps, CVE Radar, and NetBrain anomaly alerts."], ["v54HelpAudit2", "Point NetBrain to an optional Edge NPU sidecar (e.g. Orange Pi 3 TOPS) or use built-in local classification."], ["v90HelpAudit3", "Incidents are handled in the War Room card: claim one so others know you are on it, resolve it when it is fixed, or lock it for five minutes while you work. Ask / Wiki / Storm in the header opens the assistant, the runbook wiki and more tools in one window."]]],
    tools: ["v90HelpTTools", "Tools", [["v54HelpTools1", "Run Visual Path Tracer, Bulk CSV/JSON Import, QR & Cable Print Studio, and Plugin SDK Studio."], ["v90HelpTools2", "The Operations Suite (Tools → Open Suite, or Ctrl+K) has deep port scans, UPS tests, and Syslog and SNMP traps."], ["v90HelpTools3", "Help & Setup Guides has step-by-step setup for integrations such as Windows Server, TrueNAS, IKEA DIRIGERA, Philips Hue, NUT, Pi-hole and AdGuard Home."]]],
    settings: ["v90HelpTSettings", "Settings", [["v54HelpSet1", "Use the category tiles or search box to find Router/Switch/Cloud APIs, Local AI, Remote Probes, and Backups."], ["v54HelpSet2", "Router/Switch/Cloud syncs (Nebula, Aruba, RouterOS, SwOS, Nokia, Sagemcom, iLO) offer 1-click import for unmatched devices."], ["v90HelpSetCat", "Open a category to see help for it. The search box finds a setting by name, such as smtp or PIN."]]],
    rmm: ["v90HelpTRmm", "RMM endpoints", [["v90HelpRmm1", "The table lists every managed computer. Search, filter (Online, Offline, Updates, Alerts), sort by a column and choose columns with Columns. Click a row to open the endpoint."], ["v90HelpRmm2", "To add a computer, open Deploy / Enroll Agent, pick the system and run the one-line installer as Administrator or root."], ["v58HelpRmm3", "Manage Customers & Sites, Role-Based Onboarding Automations, Custom Log/Event Alerts, and User-Group RBAC using the sub-tabs at the top."]]],
    rmmep: ["v90HelpTRmmEp", "RMM endpoint page", [["v90HelpRmmEp1", "The cards at the top show CPU, memory, disk, pending updates, services and uptime. The tabs below are Overview, Software, Patching, Scripts, Activity and Settings."], ["v90HelpRmmEp2", "Refresh asks the agent for a new inventory and update scan now. It also works when remote execution is off."], ["v90HelpRmmEp3", "Web Terminal, Files, Restart and Remote Desktop (Windows and macOS) need Allow Remote Exec on the endpoint and may ask for the Admin PIN again. Without it the agent only reports."], ["v90HelpRmmEp4", "The Settings tab has the location (customer, site, building, room, floor) and the drive choice. Delete & Uninstall removes the agent; Revoke cuts it off until it enrolls again."], ["v90HelpRmmEp5", "Use the ‹ › arrows next to All endpoints to go through the endpoints without going back to the list."], ["v90HelpRmmEp6", "Identify Host (Linux, under Software) blinks Raspberry Pi / chassis LEDs and flashes the primary NIC port LED for 30 seconds to locate physical hardware. FIM Check hashes critical config files and alerts with a diff on changes. On Windows, Safe Mode registers LANNOCAgent for Safe Mode with Networking or reboots into / out of Safe Mode for server maintenance."]]],
    rmmprobe: ["v90HelpTRmmProbe", "Network probe", [["v90HelpRmmProbe1", "A probe scans its own network for Z9 Control Center and reports the devices it finds there."], ["v90HelpRmmProbe2", "Use the probe page for notes and to set its customer and site; a site set here overrides the one the probe reports."]]],
    rmmdeploy: ["v90HelpTRmmDeploy", "Deploy / enroll agent", [["v90HelpRmmDeploy1", "Pick Windows, Linux or macOS and Server or Workstation, then copy the one-line installer and run it as Administrator (Windows) or root (Linux, macOS)."], ["v90HelpRmmDeploy2", "A normal token works once. A reusable token enrolls many computers until it expires, and one that never expires is meant for Autopilot or other MDM."], ["v90HelpRmmDeploy3", "Remote control stays off unless you allow remote execution, either here or later on the endpoint."]]],
    rmmgroups: ["v90HelpTRmmGroups", "Asset groups & scheduled runs", [["v90HelpRmmGroups1", "Put endpoints in groups and schedule scripts, patching or app installs for a group. The next runs show on each endpoint's Overview."]]],
    rmmcustomers: ["v90HelpTRmmCustomers", "Customers & onboarding", [["v90HelpRmmCustomers1", "Create customers and their sites. Endpoints, devices and user groups can be limited to a customer."], ["v90HelpRmmCustomers2", "Onboarding automations run scripts or install apps by themselves when a new endpoint of the chosen role enrolls."]]],
    rmmalerts: ["v90HelpTRmmAlerts", "Log & event alerts", [["v90HelpRmmAlerts1", "Get an alert when a line in an endpoint's event log or system log matches a rule, for example repeated failed sign-ins or disk errors."]]],
    rmmrbac: ["v90HelpTRmmRbac", "User groups (RBAC)", [["v90HelpRmmRbac1", "A user group decides what a technician may do in RMM (look, run scripts, remote access, patching) and which customers they see."], ["v90HelpRmmRbac2", "The Role menu at the top right shows RMM the way that group would see it."]]],
    rmmapps: ["v90HelpTRmmApps", "App Store", [["v90HelpRmmApps1", "Install apps on an endpoint or a group with winget, Chocolatey or apt, from the catalogue or by package name."]]],
    rmmdeep: ["v90HelpTRmmDeep", "Deep Control & Apps", [["v90HelpRmmDeep1", "Advanced controls for one endpoint. High-risk actions ask for the Admin PIN again and are written to the RMM audit log."]]],
    rmmmerge: ["v90HelpTRmmMerge", "Merge / link endpoints", [["v90HelpRmmMerge1", "Join two records of the same computer (for example after a reinstall), or link an endpoint to its device on the map so both show the same details."]]],
    rmmsessions: ["v90HelpTRmmSessions", "Session log & recordings", [["v90HelpRmmSessions1", "Every remote session (Remote Desktop, terminal, files) with who, when and for how long, and the recording if recording was on."]]],
    rd: ["v90HelpTRd", "Remote Desktop", [["v90HelpRd1", "The person at the computer is asked to allow the session unless consent is turned off. You may be asked for the Admin PIN first."], ["v90HelpRd2", "The toolbar has the quality setting, Ctrl+Alt+Del, the clipboard and full screen. The side panel with the running processes opens from the toolbar and can refresh by itself."], ["v90HelpRd3", "On a Mac the user has to allow Screen Recording and Accessibility for the Z9 Control Center agent once; the guide on screen shows where. A black screen on a server without a monitor usually needs the virtual display option."], ["v90HelpRd4", "The Command Prompt and PowerShell tabs open an administrator (SYSTEM) shell on the same Windows computer."]]],
    term: ["v90HelpTTerm", "Web Terminal", [["v90HelpTerm1", "A shell on the endpoint through the agent: root on Linux and macOS, and Command Prompt or PowerShell as SYSTEM on Windows. Nothing has to be opened in the endpoint's firewall."], ["v90HelpTerm2", "The process panel (Task Manager or top) shows what is running; tick auto refresh to keep it up to date."]]],
    files: ["v90HelpTFiles", "Files", [["v90HelpFiles1", "Browse the endpoint's drives, download files to your computer and upload files to the endpoint."], ["v90HelpFiles2", "Files go through the Z9 Control Center server over the agent's own outbound connection."]]],
    campus: ["v90HelpTCampus", "Campus", [["v58HelpCampus1", "Browse Sites, Buildings, and Floors with Dual-ISP WAN status badges and click any floor to jump straight to its architectural blueprint on the LAN Map."], ["v58HelpCampus2", "Switch to Risers, Cableways & Trunks to inspect inter-floor fiber links and vertical risers."]]],
    wallboard: ["v90HelpTWallboard", "Wallboard", [["v54HelpWb1", "Use the Site and Slide dropdowns in the bottom bar to switch locations or jump to Map, 2.5D Rooms, Stats, Audit, Rack, IPAM, or 3D Flyby."], ["v54HelpWb2", "Click Kiosk TV for full-screen auto-rotation with live clock, burn-in shift, tall-view auto-scroll, and customizable slide presets."], ["v54HelpWb3", "Bookmark kiosk URLs like #wallboard&site=HQ, #wallboard&kiosk=1, or ?wallboard=1&interval=20 — press Esc anytime to exit."]]],
    nocsuite: ["v90HelpTNocSuite", "Operations Suite", [["v59HelpNocSuite1", "Deep Scan & Latency: Run full 1–65,535 TCP port scans on a device (or all online devices), inspect latency/jitter sparklines, and poll SNMP IF-MIB bandwidth counters."], ["v59HelpNocSuite2", "Rogue MAC, Maintenance & Uptime: Acknowledge or quarantine unknown MACs, schedule alert mute windows, and view 7d/30d uptime percentages."], ["v59HelpNocSuite3", "UPS/Proxmox/Configs, Syslog & Views: Probe UPS units (with explicit APC safety confirmation), pull Proxmox/config diffs, capture Syslog/SNMP traps, and manage Kiosk/Guest links or Custom UI String Overrides."]]],
    guest: ["v90HelpTGuest", "Read-only view", [["v90HelpGuest1", "You opened a read-only link: you can look at the map, its history and the racks, but you cannot change anything."], ["v90HelpGuest2", "Ask whoever runs this Z9 Control Center for an account or the Admin PIN if you need to make changes."]]],
    selfheal: ["v90HelpTSelfHeal", "Self-healing automation", [["v90HelpSelfHeal1", "Rules that bring an offline device back by themselves: run an Ansible playbook or a Semaphore / AWX template, power-cycle a smart plug, restart a Docker container, reboot a Proxmox VM, or send an alert."], ["v90HelpSelfHeal2", "Pick the device to watch, the action and its target (playbook, template, plug or container), then save the rule."]]],
    ansible: ["v90HelpTAnsible", "Ansible", [["v90HelpAnsible1", "Run Ansible playbooks and ad-hoc commands against your devices from the browser. Semaphore and AWX are connected under Settings → Automation & Power."]]],
    vault: ["v90HelpTVault", "SSH key vault", [["v90HelpVault1", "Generate an Ed25519 key pair or import a private key you already have. Private keys are stored on the server with 0600 permissions and are never sent back to the browser."], ["v90HelpVault2", "The quick remote console can use these keys to sign in to your devices."]]],
    console: ["v90HelpTConsole", "Quick remote console", [["v90HelpConsole1", "Run Bash or PowerShell over SSH on a host, or PowerShell on the Z9 Control Center server itself. Presets such as Linux Health fill in common commands."], ["v90HelpConsole2", "For computers with the Z9 Control Center agent, the Web Terminal on the RMM endpoint page needs no open SSH port."]]],
    wol: ["v90HelpTWol", "Wake-on-LAN & boot sequences", [["v90HelpWol1", "Wake a device by its MAC address with Wake."], ["v90HelpWol2", "A boot sequence wakes devices in order, for example the NAS before the hypervisor. A step can wait until an IP answers before the next one starts."]]],
    studio: ["v90HelpTStudio", "QR & cable print studio", [["v90HelpStudio1", "Make printable QR labels for devices, racks and cables, with a live preview of the sheet before you print."]]],
    guestwifi: ["v90HelpTGuestWifi", "Guest Wi-Fi & QR", [["v90HelpGuestWifi1", "Create a new guest Wi-Fi password every day or when you want, sent to your router through its API (OpenWrt, ASUSWRT, UniFi, Omada, MikroTik, Fritz!Box, Zyxel)."], ["v90HelpGuestWifi2", "Open Lobby / Print Poster shows the QR code guests scan to join."]]],
    rmm_maint: ["v259TabMaint", "Maintenance Windows", [["v85HelpMaint1", "Schedule recurring or one-off maintenance windows scoped to All, a Customer, a Site, an Asset Group, or a single endpoint."], ["v85HelpMaint2", "During an active window, outage and reboot alerts are silenced and a maintenance banner appears on public Status Pages."]]],
    rmm_rings: ["v2510TabRings", "Canary Patch Rings", [["v85HelpRings1", "Roll OS and software updates to a Pilot group first, then evaluate Pilot health (stopped watched services, failed installs, crash events) over the soak window."], ["v85HelpRings2", "Promote to Production once the Pilot ring is healthy, or Halt immediately if regressions appear."]]],
    rmm_tls: ["v2513TabTls", "TLS Cert Radar", [["v85HelpTls1", "Probe HTTPS, LDAPS, Proxmox, iDRAC, switch, or custom host:port endpoints to track certificate expiry dates and self-signed chains."], ["v85HelpTls2", "Alerts trigger at 30, 14, and 7 days before expiry so certificates can be renewed before services break."]]],
    rmm_containers: ["v2514TabContainers", "Docker / Podman Fleet", [["v85HelpCont1", "View Docker and Podman containers reported across all RMM hosts in one searchable table, including CPU/RAM and restart-loop warnings."], ["v85HelpCont2", "Use Logs, Restart, or Pull & Update to send a signed command directly to the host running that container."]]],
    rmm_wan: ["v2517TabWan", "WAN Speedtest & SLA", [["v85HelpWan1", "Run on-demand or scheduled WAN throughput and loaded-latency tests to track download/upload Mbps, jitter, and Bufferbloat grade (A+ to F)."], ["v85HelpWan2", "Compare measured speeds against your contracted ISP SLA to spot slowdowns over time."]]],
    rmm_nocpro: ["v28TabNocPro", "Rules, Probes & Quick Jobs", [["v85HelpNocPro1", "Auto-assignment rules give endpoints a policy folder and services to watch, by operating system, host name, software, service or IP prefix. They run when an endpoint checks in. A folder you gave by hand stays."], ["v88ProbeHint", "TCP: host:port. HTTP: the full URL. A probe that stays past a threshold for the sustained minutes, or gets no answer, opens a ticket that closes when it is OK again."], ["v85HelpNocPro3", "Quick Jobs run one script on the endpoints you pick. An endpoint that is offline runs it when it comes back; until then you can cancel it."]]],
    rmm_policies: ["v271TabPol", "Policy Tree", [["v85HelpPol1", "Create parent and child Policy Folders (for example Base → Customer → Servers) so child folders inherit patching, watched services, tray branding, and disk thresholds from their parent."], ["v85HelpPol2", "Use a folder's ID in Auto-Assignment Rules to assign matching endpoints automatically."]]],
    rmm_psa: ["v272TabPsa", "PSA & Invoicing", [["v85HelpPsa1", "Track billable/non-billable time entries on tickets, manage per-customer Recurring Contracts, and generate monthly invoices."], ["v85HelpPsa2", "Repeated RMM alerts are deduplicated into a single open ticket with SLA status tracking."]]],
    rmm_portal: ["v273TabPortal", "Customer Portal", [["v85HelpPortal1", "Generate a customer-scoped portal token so a client can view only their own managed endpoints and invoices via /api/v56/portal/view."], ["v85HelpPortal2", "Copy the token once when created and revoke it anytime if access is no longer needed."]]],
    rmm_fields: ["v275TabFields", "Custom Fields", [["v85HelpFields1", "Define custom Asset or Customer fields (Text, Encrypted secret, Number, Checkbox) to store extra metadata such as rack IDs, warranty dates, or tenant codes."], ["v85HelpFields2", "Custom fields can be referenced as typed runtime variables in RMM scripts."]]],
    rmm_integrations: ["v277TabInt", "M365 & EDR", [["v85HelpInt1", "Store Microsoft 365 / Entra ID tenant credentials and EDR connector settings (Defender, Bitdefender, SentinelOne, Huntress)."], ["v85HelpInt2", "Note: these connectors are currently saved-only (not active yet) and secrets are redacted on read."]]],
  };
  // One topic per Settings category (keys as in SETTINGS_CATS in network-map.html). The title is the
  // category tile's own label, so help and tile always use the same words.
  const SETTINGS_TOPICS = {
    appearance: ["v26CatAppearance", "Appearance & Map", [["v90HelpSetAppearance1", "Language, clock and date format, theme, floor plans, custom device icons, and merging or splitting duplicate devices."], ["v90HelpSetAppearance2", "Default Home View picks the page that opens first, for example the map or the MSP dashboard."]]],
    customization: ["v82CatCustom", "Customization & Modules", [["v85HelpSetCustom1", "Switch between Home Lite, SMB IT, and Enterprise MSP deployment profiles or toggle individual modules to hide unused tabs and keep the UI lean."], ["v85HelpSetCustom2", "Also holds Top-Bar & Sidebar Feature Visibility, Default Home View, Collapsible Sidebar, Custom Dashboard Builder, White-Label Branding, and Translation / String Overrides."]]],
    discovery: ["v26CatDiscovery", "Discovery & Networks", [["v90HelpSetDiscovery1", "How often Z9 Control Center scans, which subnets and VLANs it scans, and the MAC vendor lookup."], ["v90HelpSetDiscovery2", "The setup wizard and the factory reset are here too."]]],
    network: ["v26CatNetwork", "Hardware", [["v90HelpSetRouters1", "Connect your router or modem (ASUSWRT, UniFi, Omada, Fritz!Box, OPNsense, MikroTik RouterOS, Sagemcom) to read connected clients, DHCP leases and WAN status."], ["v90HelpSetSwitches1", "Read ports, VLANs and neighbours from managed switches and access points (Nokia, MikroTik SwOS, HPE Aruba, Zyxel Nebula), or from any switch over SNMP v1/v2c."], ["v90HelpSetRouters2", "Most connections need an address and an account or API key: use Test, then Save."]]],
    dns: ["v34CatDns", "DNS & Ad-Blocking", [["v90HelpSetDns1", "Connect Pi-hole or AdGuard Home to see DNS queries, the block rate and the top clients."]]],
    telemetry: ["v34CatTelemetry", "Telemetry & Metrics", [["v90HelpSetTelemetry1", "Prometheus and Grafana export, custom SNMP OIDs, Speedtest Tracker, the WAN monitor and the wallboard presets."]]],
    servers: ["v26CatServers", "Servers, NAS & Homelab", [["v90HelpSetServers1", "TrueNAS, HP iLO (Redfish), Windows Server metrics and PrusaLink 3D printers."]]],
    cloud: ["v33CatCloud", "Cloud & Hybrid", [["v90HelpSetCloud1", "Microsoft Azure, Amazon AWS and Cloudflare: bring cloud networks, VPNs and machines onto the map."]]],
    rmm: ["v33CatRmm", "MSP & RMM", [["v90HelpSetRmm1", "Settings for the built-in RMM, such as agent updates and patch policies, and connections to Intune, NinjaOne, ConnectWise, HaloPSA, MeshCentral, Syncro and Datto."], ["v90HelpSetRmm2", "Rules for each endpoint (remote access, drives, location) are on the endpoint's own Settings tab in RMM."]]],
    automation: ["v33CatAutomation", "Automation & Power", [["v90HelpSetAutomation1", "Ansible with Semaphore or AWX, power-cycling with smart plugs, and Wi-Fi and asset QR codes."]]],
    ai: ["v45CatAi", "Local AI & Copilot", [["v90HelpSetAi1", "Connect Ollama or another OpenAI-compatible model to ask about your network in plain language. Data only leaves your network if you point it at an online service."]]],
    smarthome: ["v26CatSmarthome", "Smart Home & IoT", [["v90HelpSetSmart1", "IKEA DIRIGERA, Philips Hue, Homey Pro and Home Assistant (Matter and Thread) for the IoT view."]]],
    backups: ["v26CatBackups", "Alerts, Backups & Reports", [["v90HelpSetAlerts1", "Alerts to Discord, Telegram, e-mail or webhooks; scheduled backups, Google Drive backup, e-mail reports and migration bundles."]]],
    security: ["v26CatSecurity", "Security & API", [["v90HelpSetSecurity1", "Admin PIN and step-up, API keys, HTTPS certificates, Require sign-in and read-only guest links."], ["v90HelpSetSecurity2", "These decide who can reach Z9 Control Center. Change them with care, and keep a way back in, such as the PIN."]]],
    business: ["v34CatBusiness", "Business Mode (SQL Multi-User)", [["v90HelpSetBusiness1", "Business Mode keeps data in PostgreSQL, MySQL / MariaDB, SQL Server or SQLite, for user accounts, several technicians at once, security groups and the audit log."]]],
    about: ["v33CatAbout", "About & Updates", [["v90HelpSetAbout1", "Check for and install updates from GitHub Releases, and read the changelog, licences and version."]]],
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
  if (Array.isArray(window.__LanMapHelpQueue)) {
    for (const item of window.__LanMapHelpQueue) {
      if (item && item.kind === "settings") registerSettingsHelpTopic(item.key, item.titleKey, item.titleFallback, item.bullets);
      else if (item && item.key) registerHelpTopic(item.key, item.titleKey, item.titleFallback, item.bullets, item.detector);
    }
    window.__LanMapHelpQueue.length = 0;
  }
  window.LanMapHelp = {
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
    // Windows from LanMapUI.openModal have random ids: tell them apart by what is inside. Last = on top.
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
    }
    const deep = q("#v59-rmm-deep-modal");
    if (deep) return deep.querySelector("[data-v59-tab].primary")?.dataset.v59Tab === "apps" ? "rmmapps" : "rmmdeep";
    if (q("#v61-omni-backdrop.open")) return "omni";
    if (q("#nocp-suite-backdrop.open")) return "nocsuite";
    if (q("#nocp-cmd-backdrop.open")) return "palette";
    if (q("#v42-tt-modal.open, #v42-pt-modal.open, #v42-inbox-modal.open, #v42-tools-modal.open, #v44-chaos-modal, #replay-export-modal")) return "maptools";
    if (body.classList.contains("wallboard-mode") || body.classList.contains("ln-wallboard-active")) return "wallboard";
    if (window.LanMapFlyby?.isActive?.()) return "maptools";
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
    if (vis("rmm-view")) {
      if (q("#v76-probe-back")) return "rmmprobe";
      if (q("#v74-rmm-back")) return "rmmep";
      const sub = q("#rmm-view [data-rmm-sub].primary")?.dataset.rmmSub;
      if (sub === "ops25") {
        const o25 = q("#rmm-view [data-o25].primary")?.dataset.o25;
        return { maint: "rmm_maint", rings: "rmm_rings", tls: "rmm_tls", containers: "rmm_containers", wan: "rmm_wan", nocpro: "rmm_nocpro" }[o25] || "rmm_maint";
      }
      if (sub === "msp27") {
        const p27 = q("#rmm-view [data-p27].primary")?.dataset.p27;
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
      return sub === "studio" || sub === "guestwifi" ? sub : "tools";
    }
    if (vis("ipam-view")) return "ipam";
    if (vis("table-view")) return "table";
    if (vis("zigbee-view")) return "zigbee";
    if (vis("services-view")) return "services";
    if (window.LanMapApp?.getProtocolSubMap?.()) return "zigbee";
    if (window.LanMapReplay?.isActive?.()) return "maptools";
    if (window.LanMapApp?.getSelectedNode?.() && !body.classList.contains("insp-collapsed")) return "edit";
    return "map";
  }

  function getContextHelp(ctx) {
    const st = String(ctx).startsWith("set:") ? SETTINGS_TOPICS[String(ctx).slice(4)] : null;
    const tp = st || HELP_TOPICS[ctx] || HELP_TOPICS.map;
    const title = st ? `${t("v90HelpTSettings", "Settings")}: ${t(st[0], st[1])}` : t(tp[0], tp[1]);
    return [title, tp[2].map(([k, fb]) => t(k, fb)).filter(Boolean)];
  }

  const openSettingsCat = (cat) => { document.getElementById("tab-settings")?.click(); setTimeout(() => window._openSettingsCategory?.(cat), 90); };
  const HELP_LINKS = {
    map: [{ k: "v55FilterBtn", fb: "Filters", fn: () => document.getElementById("v55-map-filter-btn")?.click() }],
    stats: [{ k: "v54WbTitle", fb: "NOC Wallboard", fn: () => window.LanMapV42?.toggleWallboardMode?.(true) }],
    audit: [{ k: "v26CatSecurity", fb: "Security & API", fn: () => openSettingsCat("security") }],
    rmm: [{ k: "v33CatRmm", fb: "MSP & RMM Settings", fn: () => openSettingsCat("rmm") }],
    rmmep: [{ k: "v33CatRmm", fb: "MSP & RMM Settings", fn: () => openSettingsCat("rmm") }],
    flows: [{ k: "v45CatAi", fb: "Local AI & Copilot", fn: () => openSettingsCat("ai") }],
    wallboard: [{ k: "v54WbSettings", fb: "Wallboard Presets", fn: () => openSettingsCat("telemetry") }],
  };

  function helpList(items) {
    return `<ul style="margin:0;padding-left:18px;display:flex;flex-direction:column;gap:8px">${items.map((b) => `<li>${esc(b)}</li>`).join("")}</ul>`;
  }

  let closeOpenHelp = null;
  function openContextHelp() {
    closeOpenHelp?.();
    const ctx = detectActiveContext();
    const [title, bullets] = getContextHelp(ctx);
    const links = (HELP_LINKS[ctx] || []).map((l) => ({ label: t(l.k, l.fb), fn: l.fn }));
    const allTopics = Object.keys(HELP_TOPICS).concat(Object.keys(SETTINGS_TOPICS).map((k) => `set:${k}`)).map((k) => {
      const [tt, bb] = getContextHelp(k);
      return { k, title: tt, bullets: bb };
    });
    let guides = [];
    try { guides = window.LanMapHelpGuides?.sections?.() || []; } catch (_) { guides = []; }
    const modal = document.createElement("div");
    modal.id = "v54-ctx-help-modal";
    modal.style.cssText = "position:fixed;inset:0;z-index:2147483000;background:rgba(2,6,23,.65);display:flex;align-items:center;justify-content:center;padding:16px";
    modal.innerHTML = `
      <div class="modal-card" style="width:min(620px,95vw);max-height:85vh;display:flex;flex-direction:column;overflow:hidden">
        <div style="display:flex;justify-content:space-between;align-items:center;padding:12px 16px;border-bottom:1px solid var(--border,#334155);background:var(--panel-2,#1e293b)">
          <h3 style="margin:0;font-size:14px;display:inline-flex;align-items:center;gap:6px">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("help", 16) : "?"}${esc(title)}</h3>
          <button type="button" class="btn xs" id="v54-help-x">✕</button>
        </div>
        <div style="padding:12px 16px;font-size:12.5px;line-height:1.55;overflow:auto;display:flex;flex-direction:column;gap:10px">
          <input type="text" id="v54-help-search" placeholder="${esc(t("v55HelpSearchPh", "Search all help topics & guides…"))}" style="width:100%" />
          <div id="v54-help-body">${helpList(bullets)}</div>
          ${links.length ? `<div style="display:flex;flex-wrap:wrap;gap:6px;padding-top:6px;border-top:1px solid var(--border)">
            ${links.map((l, i) => `<button type="button" class="btn xs" data-hq="${i}">${esc(l.label)} ↗</button>`).join("")}
          </div>` : ""}
          <div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center;padding-top:8px;border-top:1px solid var(--border);font-size:11.5px">
            <span class="hint" style="margin:0">${esc(t("v90HelpMore", "More help:"))}</span>
            <button type="button" class="btn xs" id="v90-help-guides">${esc(t("v90HelpGuides", "Help & Setup Guides"))}</button>
            <a class="btn xs" href="https://github.com/stsfin/lannoc#readme" target="_blank" rel="noopener noreferrer">${esc(t("v90HelpReadme", "User guide (README)"))} ↗</a>
            <a class="btn xs" href="https://github.com/stsfin/lannoc/blob/main/FEATURES.md" target="_blank" rel="noopener noreferrer">${esc(t("v90HelpFeatures", "Feature list"))} ↗</a>
          </div>
          <div class="hint" style="margin:0;font-size:11px">${esc(t("v90HelpShortcuts", "Shortcuts: Ctrl+K command palette · Ctrl+Shift+F Search All · W wallboard · F 3D flyby · Ctrl+Z / Ctrl+Y undo and redo · Esc close or leave the wallboard"))}</div>
        </div>
      </div>
    `;
    document.body.appendChild(modal);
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
    const openGuides = () => { close(); window.LanMapHelpGuides?.open?.(); };
    modal.querySelector("#v90-help-guides")?.addEventListener("click", openGuides);
    const search = modal.querySelector("#v54-help-search");
    search?.addEventListener("input", (e) => {
      const q = String(e.target.value || "").trim().toLowerCase();
      const bodyEl = modal.querySelector("#v54-help-body");
      if (!bodyEl) return;
      if (!q) { bodyEl.innerHTML = helpList(bullets); return; }
      const hit = (s) => String(s || "").toLowerCase().includes(q);
      const matched = allTopics.filter((tp) => hit(tp.title) || tp.bullets.some(hit));
      const gMatched = guides.filter((g) => hit(g.title) || g.items.some(hit));
      const html = matched.map((tp) => `<div style="margin-bottom:8px"><b style="color:var(--accent)">${esc(tp.title)}</b><ul style="margin:4px 0 0;padding-left:18px">${tp.bullets.map((b) => `<li>${esc(b)}</li>`).join("")}</ul></div>`).join("")
        + gMatched.map((g) => `<div style="margin-bottom:8px"><b style="color:var(--accent)">${esc(g.title)}</b> <button type="button" class="btn xs v90-help-guide-open">${esc(t("v90HelpGuides", "Help & Setup Guides"))} ↗</button><ul style="margin:4px 0 0;padding-left:18px">${g.items.filter((it) => hit(it) || hit(g.title)).slice(0, 6).map((it) => `<li>${esc(it)}</li>`).join("")}</ul></div>`).join("");
      bodyEl.innerHTML = html || `<div class="hint">${esc(t("v55HelpNoMatch", "No matching help topics found."))}</div>`;
      bodyEl.querySelectorAll(".v90-help-guide-open").forEach((b) => b.addEventListener("click", openGuides));
    });
    setTimeout(() => search?.focus(), 30);
  }
  window.LanMapOpenContextHelp = openContextHelp;

  function mountFloatingHelpButton() {
    if (document.getElementById("v54-ctx-help-btn")) return;
    const st = document.createElement("style");
    st.textContent = `
      #v54-ctx-help-btn {
        position: fixed; right: 18px; bottom: 18px; z-index: 2147482000;
        width: 38px; height: 38px; border-radius: 50%;
        border: 1px solid var(--border, #334155);
        background: var(--panel, #111827); color: var(--accent, #38bdf8);
        font-weight: 800; font-size: 16px; cursor: pointer;
        box-shadow: 0 8px 24px rgba(0,0,0,.35);
        display: flex; align-items: center; justify-content: center;
        transition: transform .15s, border-color .15s;
      }
      #v54-ctx-help-btn:hover { transform: scale(1.07); border-color: var(--accent, #38bdf8); }
      /* Not over the wallboard kiosk (it has its own ? in its bar), the first-run wizard or the tour. */
      body.ln-wallboard-active #v54-ctx-help-btn,
      body:has(.ob-backdrop #ob-lang) #v54-ctx-help-btn,
      body:has(#v47-tour-overlay) #v54-ctx-help-btn { display: none !important; }
    `;
    document.head.appendChild(st);
    const btn = document.createElement("button");
    btn.id = "v54-ctx-help-btn";
    btn.type = "button";
    btn.textContent = "?";
    btn.title = t("v54HelpTip", "Contextual Help for Current View");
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
