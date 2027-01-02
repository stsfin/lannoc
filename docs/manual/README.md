# Z9 Control Center manual

One page per feature: where it is in the UI, what it does, what it stores, and the edge cases. These pages describe what the code does today. When a feature changes, change its page in the same commit.

In Z9, the **?** button at the bottom right shows a short guide for what you are looking at, in your language, with links to the pages here. Its search field also finds the pages by name.

**Do you need a signed program for Windows?** Take Z9 Control Center from the Microsoft Store: <https://apps.microsoft.com/detail/9PKNHV8DW20V>. The files on GitHub are not signed. [Which one is right for me?](microsoft-store.md)

**Categories**

- [Start here](#start-here): the first setup, finding things, and how the page itself works.
- [Map](#map): draw your network, look at it, and show it to others.
- [Devices, racks and smart home](#devices-racks-and-smart-home): connect routers, switches, servers and smart home hubs.
- [Networks, DNS and VPN](#networks-dns-and-vpn): addresses, names and connections between places.
- [Monitoring and statistics](#monitoring-and-statistics): what the network does now, and what it did before.
- [Alerts, incidents and reports](#alerts-incidents-and-reports): who is told what, and what is written down.
- [Security and audit](#security-and-audit): find weak spots, and keep people and devices out that don't belong.
- [Sign-in and access](#sign-in-and-access): users, tokens and what to do when nobody can sign in.
- [Automation and power](#automation-and-power): let Z9 do things by itself.
- [RMM: computers and servers](#rmm-computers-and-servers): the agents on Windows, macOS and Linux.
- [Customers and MSP](#customers-and-msp): for those who look after the networks of others.
- [Backups](#backups): keep copies of Z9 and of your devices, and check that they work.
- [For developers](#for-developers): connect other programs to Z9.

## Start here

The first setup, finding things, and how the page itself works.

| Page | Where in the UI |
|---|---|
| [First setup, demo and tour](first-setup-and-tour.md) | After the first sign-in, Settings → Reset All & Start Setup Wizard, and Tools → Interactive Tour |
| [The Settings page](settings-page.md) | Settings |
| [The user menu and My account](my-account.md) | The button with your name, in the top right corner |
| [Sidebar and customer picker](sidebar.md) | The left side of the page, and Your name → Language & display → Main menu |
| [Omni-search](omni-search.md) | The **Search All** button, or Ctrl+Shift+F |
| [Ask Z9](ask-z9.md) | Ctrl+K, and Audit → Ask / Wiki / Storm |
| [Map tools and the command palette](map-tools.md) | Map tools in the top bar, Tools → NOC Utilities, and Ctrl+K |
| [Deployment profiles and module switches](module-switches.md) | Settings → Customization & Modules → Deployment Profile & Modular Features |
| [Updating Z9](updating-z9.md) | Settings → About & Updates, and the 🆕 mark beside the version |
| [Start options and data folder of the server](server-options.md) | Before the start: environment variables in Docker, Linux and Windows |
| [How pages load, and what works offline](loading-and-offline.md) | Automatic on every page |
| [Mobile page (`/mobile`)](mobile-page.md) | `/mobile`, and Settings → Alerts, Backups & Reports → Mobile page & browser alerts |
| [Android Companion app](android-companion.md) | Your name → Sign-in & security, and Settings → Alerts, Backups & Reports → Mobile page & browser alerts |
| [Alerts when Z9 is closed (Web Push)](web-push.md) | Your name → Notifications, and Settings → Alerts, Backups & Reports → Mobile page & browser alerts |
| [Language, colours, branding and device photos](language-theme-and-branding.md) | Your name → Language & display, Settings → Customization & Modules, and Map → a device → Hardware Photo |
| [Languages and language packs](languages.md) | Your name → Language & display, and Android Companion → Settings → Language |
| [Your own dashboards](custom-dashboards.md) | Settings → Customization & Modules → Custom Drag-and-Drop Dashboard Builder |
| [Dashboard profiles](dashboard-profiles.md) | Settings → Security & API → Shareable Dashboard Profiles |

## Map

Draw your network, look at it, and show it to others.

| Page | Where in the UI |
|---|---|
| [Editing and saving the map](map-editing.md) | Map → Edit, Save, Undo, and the side panel of a device |
| [Adding devices and checking what is online](adding-devices.md) | Map → Edit → Add Device, and *Scan* in the top bar |
| [Finding devices: filters, map view and the device list](map-view-and-device-list.md) | Map → the filters and the *View* menu, and Devices |
| [The side panel of a device](device-panel.md) | Map → click a device |
| [Live map sync and conflict protection](live-map-sync.md) | Automatic on the Map page (file mode and Business Mode) |
| [Floor plans, Wi-Fi planner, multi-floor & Campus view](floorplans-and-wifi-planner.md) | Settings → Appearance & Map, Map → Edit / View, and Campus tab |
| [Wallboard, Kiosk mode, saved views & guest links](wallboard-and-saved-views.md) | Map → View → Wallboard, Settings → Telemetry & Metrics, and Tools → Operations Suite → Views / Kiosk / Guest |
| [Replay and 3D Flyby](replay-and-3d-flyby.md) | Map → View → Replay / 3D Flyby |
| [Topology time travel](time-travel.md) | Tools → Topology Time-Travel & Visual Diff, and Audit → Ask / Wiki / Storm → Time travel & QR labels |
| [Exporting and printing the map](map-exports-and-printing.md) | Map → Export |
| [Client networks (isolated maps and settings)](client-networks.md) | Settings → Business Mode → List of client networks |

## Devices, racks and smart home

Connect routers, switches, servers and smart home hubs.

| Page | Where in the UI |
|---|---|
| [Network devices](network-devices.md) | Settings → Hardware |
| [What follows a device's MAC address](mac-address-binding.md) | Automatic on the map, and Settings → Hardware → Network devices |
| [Mobile devices (Away mode)](mobile-devices.md) | Device Inspector, and Settings → Discovery & Networks → Mobile Devices |
| [Switch front-panel faceplate & live port control](switch-faceplate.md) | Rack view → switch front-panel faceplate (VLAN, label, PoE, Bounce PoE) |
| [Rack designer, sensors, cable book & PoE planner](rack-designer-and-cables.md) | Rack → Rack Designer & Power, Tools → QR & Cable Print Studio, and Stats → PoE Budget Planner |
| [CMDB: configuration items](cmdb.md) | CMDB in the sidebar, or Map tools → CMDB |
| [ITAM: assets, stock and software licenses](itam.md) | ITAM in the sidebar, or Tools → NOC Utilities → ITAM |
| [Password Manager](password-manager.md) | Passwords in the sidebar (*Vault*, *One-time links*, *Import*, *Audit log*) |
| [3D-printed tags, strap labels and cable sleeves](3d-tags.md) | Tools → 3D Tags |
| [SSH keys, Remote Console, Wake-on-LAN & secret references](ssh-console-wol-and-secrets.md) | Automation → SSH Key Vault / Quick Remote Console / WoL & Boot Sequences, and Settings → Security & API |
| [Smart home hubs & Zigbee/Matter sub-maps](smart-home-hubs.md) | Settings → Smart Home & IoT, Topbar → Sync, and IoT tab |
| [Guest Wi-Fi & QR posters](guest-wifi.md) | Tools → Daily Guest Wi-Fi & QR |
| [Label printers](label-printers.md) | Settings → Hardware → Label printers, and Tools → QR & Cable Print Studio |
| [Containers, Kubernetes & Services view](containers-and-services.md) | Services tab, Stats → Docker & Kubernetes, and Settings → Automation & Power |
| [TrueNAS SCALE apps](truenas-apps.md) | Stats → TrueNAS SCALE Apps |
| [CMDB sync (NetBox, Snipe-IT and JSM Assets)](cmdb-sync.md) | Settings → MSP & RMM → NetBox / Snipe-IT comparison, and JSM Assets comparison |
| [Wi-Fi channels, who is at home, and cameras](wifi-presence-and-cameras.md) | Stats → Wi-Fi Channel Congestion Radar, Family / Presence & Screen-Time, RTSP / ONVIF Camera & NVR Wall |
| [Server hardware, Windows hosts, SNMP and the 3D printer](servers-snmp-and-3d-printer.md) | Settings → Servers, NAS & Homelab, and Settings → Telemetry & Metrics → SNMP Health & Custom Queries |
| [Hardware warranty](hardware-warranty.md) | Settings → MSP & RMM → Hardware Warranty & Serial Lookup |
| [Asset register and replacement forecast](asset-register.md) | Settings → MSP & RMM → MSP Hardware Asset Register, and Stats → Hardware 3-Year Replacement Forecast |

## Networks, DNS and VPN

Addresses, names and connections between places.

| Page | Where in the UI |
|---|---|
| [IPAM, subnet planner, DNS export & Golden Baseline](ipam-and-baseline.md) | IPAM tab, and Map → Sync → Baseline Diff |
| [DNS zones and Let's Encrypt certificates](dns-zones.md) | Settings → Security & API → Domain & DNS Zones |
| [VPN overlay & VPN mesh](vpn.md) | Stats → WireGuard & Tailscale VPN Overlay, and Settings → VPN Mesh |
| [Remote edge ring](remote-edge.md) | Settings → Hardware → Zero-Trust Remote Edge Ring, and Map → Remote Edge |
| [Federation single sign-on jump](federation-sso.md) | Stats → Multi-Site Federation & `/federation/wallboard` |
| [Ansible automation, hybrid cloud & DNS blockers](ansible-cloud-and-dns-blockers.md) | Settings → Automation & Power / Cloud & Hybrid / DNS & Ad-Blocking, Stats, and Device Inspector |
| [Scan interval, MAC lookup and link discovery](scanner-mac-lookup-and-links.md) | Settings → Discovery & Networks |
| [IPv6 prefixes, and tunnels between sites](ipv6-and-tunnels.md) | Stats → IPv6 Prefix & SLAAC Visualizer and BGP / OSPF & Multi-Cloud Tunnels |
| [Other sites: push agent and audit bundles](remote-sites.md) | Settings → Discovery & Networks → Remote Site Push Agent, and Settings → Alerts, Backups & Reports → Audit Bundles |

## Monitoring and statistics

What the network does now, and what it did before.

| Page | Where in the UI |
|---|---|
| [Arranging the Stats and Audit pages](stats-and-audit-cards.md) | Stats and Audit → **Cards**, columns and ◀ ▶, and Settings → Customization & Modules → Customize Stats & Audit Cards |
| [WAN monitoring, Multi-WAN, speed tests & ISP evidence](wan-and-isp-monitoring.md) | Settings → Hardware, Stats, Audit, Tools, and RMM → Ops & Radars → WAN Speedtest & SLA |
| [Speed and response tests in your own network](network-tests.md) | Stats → iPerf3 LAN Throughput & Mesh Latency Matrix |
| [WAN traceroute and packet capture](packet-capture.md) | Tools → Visual WAN Traceroute & Live PCAP |
| [NetFlow collector](netflow.md) | Stats (Live Top Talkers, Traffic Matrix) and Audit → Network Intelligence |
| [Packet storms](packet-storms.md) | Audit → Ask / Wiki / Storm → Packet Storm & Exposure |
| [SNMP traps](snmp-traps.md) | Audit → Network Intelligence: DHCP/ARP, SNMP Traps, NetFlow & VLAN Audit |
| [HTTPS, certificates & expiry monitoring](https-and-tls-monitoring.md) | Settings → Security & API, Audit → Domain & SSL / Expiry Calendar, and RMM → Ops & Radars → TLS Cert Radar |
| [Prometheus and Grafana](prometheus.md) | Settings → Telemetry & Metrics → Prometheus & Grafana |
| [Checking web pages, proxy routes and DNS answers](web-checks-and-proxy-routes.md) | Stats → Synthetic Endpoint & API Watchdog and Reverse-Proxy Route Map, and Audit → Split-DNS & Resolver Diagnostics |
| [Disk health, idle servers and golden templates](disks-idle-servers-and-templates.md) | Stats → SMART Disk, NVMe Wear & RAID Health, and Audit → Idle Virtual Machines & Servers / Golden Device Templates & Config Drift |
| [Health score and advisor, NetBrain, outage cause and uptime](health-advisor-and-outages.md) | Audit → Network Health Score, Smart Health Advisor & Attack Surface, NetBrain, Outage Cause & Flapping Devices, and Stats → Critical Infrastructure Uptime |

## Alerts, incidents and reports

Who is told what, and what is written down.

| Page | Where in the UI |
|---|---|
| [War Room, alert routing & scheduled reports](war-room-alerts-and-reports.md) | Audit → Live Incident War Room, and Settings → Alerts, Backups & Reports |
| [Incident timeline & post-mortem log](incident-log.md) | Audit → Incident Timeline & Post-Mortem Log |
| [Maintenance windows](maintenance-windows.md) | Tools → Operations Suite → Maintenance & Uptime, and RMM → Ops & Radars → Maintenance Windows |
| [Status pages and customer portal](status-pages-and-portal.md) | Audit → Ask / Wiki / Storm → Status Pages & Helpdesk (`/status/<slug>`), and RMM → Policies & PSA → Customer Portal (`/portal/<slug>`) |
| [Localized reports, alerts, post-mortems and ticket notes](localized-reports.md) | Automatic across Reports, Alerts, Post-Mortems & Helpdesk Tickets |
| [Change log and change feed](change-log-and-change-feed.md) | Audit → Change-Request / ITIL Log and Network Change Feed (30d) |
| [Sounds and voice alerts](sounds-and-voice-alerts.md) | Settings → Alerts, Backups & Reports → NOC Audio / Voice Alerts & Wallboard Chimes |

## Security and audit

Find weak spots, and keep people and devices out that don't belong.

| Page | Where in the UI |
|---|---|
| [Network security audits](security-audits.md) | Audit tab (ARP, DHCP, DNSBL, Port Baseline, VLAN, Crypto, CVE & Firewall Matrix) and Stats |
| [Firewall rule & VLAN matrix](firewall-matrix.md) | Audit → Firewall Rule & VLAN Matrix |
| [CIS Level 1 & NIS2 hardening](cis-benchmark.md) | Audit → CIS Level 1 & NIS2 Hardening Score |
| [Compliance and audit pack](compliance-pack.md) | Tools → NOC Utilities → Compliance & MSP Audit Pack |
| [CVE vulnerability scanner](cve-scanner.md) | Settings → Security & API → CVE Vulnerability Radar, Built-In LAPS & Ed25519 Signing → CVE Radar |
| [Threat lists (IPs, DNS & file hashes)](threat-radar.md) | Audit → Connections to Known Malware Addresses (abuse.ch) |
| [Decoy ports on servers and probes](decoy-ports.md) | Audit → LAN Honeypot / Canary Sensors |
| [Quarantine (router and Wi-Fi blocking)](quarantine.md) | Audit → Quarantine list |
| [Configuration drift](config-drift.md) | Audit → Config drift alerts |
| [Private CA](private-ca.md) | Settings → Security & API → Private CA for Your LAN |

## Sign-in and access

Users, tokens and what to do when nobody can sign in.

| Page | Where in the UI |
|---|---|
| [Accounts](accounts.md) | Settings → Business Mode → Users & Security Groups |
| [Business Mode](business-mode.md) | Settings → Business Mode |
| [Step-Up confirmation and passkeys](step-up-confirmation.md) | Settings → Security & API → Step-Up Confirmation & Passkeys / SSO |
| [Z9 on a Windows server](windows-server.md) | Windows: the installer → *Server for the whole network* |
| [MSI of the Windows agent](windows-agent-msi.md) | Group Policy, Intune, SCCM: `z9-agent-windows-x86_64.msi` |
| [Microsoft Store version](microsoft-store.md) | Windows: the signed download, its data folder and its updates; Settings → Security & API → Microsoft Store App |
| [Break-glass emergency sign-in](break-glass.md) | `--break-glass` on the server, then *Use an emergency code* where Z9 asks you to sign in |
| [Old names that still work](old-names.md) | For scripts, dashboards, playbooks and services from before 5.41 |
| [API tokens & scoped access](api-tokens.md) | Settings → Security & API → API Tokens & Scoped Access |

## Automation and power

Let Z9 do things by itself.

| Page | Where in the UI |
|---|---|
| [Flow builder](flow-builder.md) | ⚡ Automation → Visual Flow Builder |
| [Flow schedules and AI Build](flow-schedules-and-ai-build.md) | ⚡ Automation → Visual Flow Builder (Schedule (Cron) block, 🧠 AI Build) |
| [Self-healing rules](self-healing.md) | ⚡ Automation → Self-Healing Automation Rules |
| [Git-backed library of flows and rules](git-library.md) | Settings → Automation & Power → Git-Backed Library (Flows & Rules) |
| [Plugins](plugins.md) | Settings → Automation & Power → Z9 Control Center Plugin SDK |
| [Graceful shutdown sequences](shutdown-sequences.md) | ⚡ Automation → WoL & Boot Sequences → Graceful Shutdown Sequencer |
| [Off-hours power schedules](power-schedules.md) | Settings → Automation & Power → Off-Hours Power Savings Calculator |
| [Smart plug power-cycle and powered device links](smart-plug-links.md) | ⚡ Automation → WoL & Boot Sequences → Smart Plug Power-Cycle Automation |
| [Watts and kWh of smart plugs](smart-plug-meters.md) | ⚡ Automation → WoL & Boot Sequences → Smart Plug Power-Cycle Automation |
| [Power cost of servers and racks](power-cost.md) | Stats → Electricity Spot-Price Rack Cost |
| [Local AI, Copilot & AI reports](local-ai-and-reports.md) | Settings → Local AI & Copilot, Tools → NOC Utilities, Stats, and Audit |
| [Operations Suite](operations-suite.md) | Tools → Operations Suite |

## RMM: computers and servers

The agents on Windows, macOS and Linux.

| Page | Where in the UI |
|---|---|
| [Enrolling endpoints](enrolling-endpoints.md) | RMM → Deploy / Enroll Agent, and Settings → MSP & RMM → RMM Agent Settings & Auto-Update Policy |
| [Command line of the agent and the probe](agent-command-line.md) | In a terminal: `lannoc-agent` and `z9-probe.py` |
| [The endpoint list, updates and scripts](managing-endpoints.md) | RMM → Endpoints, and an endpoint → Patching and Scripts |
| [Checks and actions on one endpoint](endpoint-checks.md) | RMM → an endpoint → Services, Security, Activity and Software |
| [Remote Desktop, web terminal and files](live-sessions.md) | RMM → an endpoint → Remote Desktop, Web Terminal and Files |
| [Support with a PIN](support-with-a-pin.md) | RMM → Support with a PIN, the page `/sos`, and Settings → MSP & RMM |
| [Tech Companion](tech-companion.md) | RMM → an endpoint → Files, on the side of this computer |
| [Merging duplicate endpoints](merging-endpoints.md) | RMM → Endpoints → Merge / Link Endpoints |
| [Auto-assignment rules, probes and Quick Jobs](rules-probes-and-quick-jobs.md) | RMM → Ops & Radars, and Policies & PSA → Rules, Probes & Quick Jobs |
| [Docker and Podman on endpoints](endpoint-containers.md) | RMM → Ops & Radars → Docker / Podman Fleet |
| [Third-party app auto-patching](app-patching.md) | Settings → MSP & RMM → Third-Party App Auto-Patching |
| [Updates planned by a policy folder](policy-folder-updates.md) | RMM → Policies & PSA → Policy Tree |
| [Network probes and the scan by a server](network-probes.md) | RMM → Deep Control & Apps → Network scan by a server, and Settings → Discovery & Networks → Remote Network Probes |
| [Update cache for a site](update-cache.md) | RMM → an endpoint with the role server → Settings |
| [ComStore software policies](comstore-policies.md) | Settings → MSP & RMM → ComStore → Software Policies |
| [Canary patch rings](patch-rings.md) | RMM → Ops & Radars → Canary Patch Rings |
| [Local admin passwords (LAPS)](laps.md) | Settings → Security & API → Built-In LAPS |
| [Proxmox hosts in RMM](proxmox-hosts.md) | RMM → Endpoints (`Proxmox` tag) and the page of a node |
| [TrueNAS SCALE hosts in RMM](truenas-rmm.md) | RMM → Endpoints (`TrueNAS` tag) and host detail card |
| [MDM connectors (Intune & Workspace ONE)](mdm-connectors.md) | Settings → MSP & RMM → Microsoft Intune & Omnissa Workspace ONE UEM |

## Customers and MSP

For those who look after the networks of others.

| Page | Where in the UI |
|---|---|
| [Customers, groups, schedules, log alerts and roles](rmm-customers-groups-roles.md) | RMM → Customers & Onboarding, Asset Groups & Scheduled Runs, Log & Event Alerts, User Groups (RBAC) |
| [Microsoft 365 and antivirus services](microsoft-365-and-edr.md) | RMM → Policies & PSA → M365 & EDR |
| [USB Guard](usb-guard.md) | RMM → Deep Control & Apps → USB Guard |
| [MSP Dashboard, Enterprise Ops & Deep Control](msp-hub-and-deep-control.md) | MSP tab, RMM → Ops & Radars / Policies & PSA / Deep Control & Apps, and Audit → Ask / Wiki / Storm |
| [Mac security and FileVault](mac-security-and-filevault.md) | RMM → Deep Control & Apps → macOS FileVault |
| [MSP billing & endpoint backups](msp-billing.md) | MSP → Billing, and RMM → an endpoint → Overview → Security |
| [Ticket desk](ticket-desk.md) | Tickets in the sidebar, or Audit → Ask / Wiki / Storm → Ticket Desk |
| [Tickets by email, and AI help in tickets](tickets-by-email.md) | Settings → Email, and Tickets in the sidebar or Audit → Ask / Wiki / Storm → Ticket Desk |
| [Knowledge Base](knowledge-base.md) | Knowledge Base in the sidebar, or Audit → Ask / Wiki / Storm → Knowledge Base; Tickets; Customer Portal (`/portal/<slug>`) |
| [Helpdesk, IT Glue, Checkmk, Syncro and Datto](helpdesk-and-msp-tools.md) | Settings → MSP & RMM, and Settings → Telemetry & Metrics → Checkmk |

## Backups

Keep copies of Z9 and of your devices, and check that they work.

| Page | Where in the UI |
|---|---|
| [Local & offsite backups, migration bundle & Standby Server (HA)](backups-and-standby-ha.md) | Settings → Alerts, Backups & Reports |
| [TrueNAS and Google Drive backups](cloud-backups.md) | Settings → Alerts, Backups & Reports → TrueNAS & Google Drive Full-Bundle Automated Backups |
| [Configuration backups](config-backups.md) | Tools → Operations Suite → UPS / Proxmox / Configs |
| [3-2-1 backup check and restore drill](backup-check.md) | Audit → 3-2-1 Backup Health Auditor and Disaster-Recovery Backup Drill |

## For developers

Connect other programs to Z9.

| Page | Where in the UI |
|---|---|
| [Public API and webhooks](public-api.md) | Settings → Security & API, and ⚡ Automation → Inbound Flow Webhooks |
| [Connecting other AIs (MCP)](mcp-server.md) | Settings → Local AI & Copilot → Connection for other AIs (MCP) |
| [HTTP API reference](api-reference.md) | Generated reference for every `/api/...` route |

## How to write a page

- Name the file after the feature, never after a version or phase.
- Describe behaviour you checked in the code. No claims the code does not back up.
- Say where the data is kept (file in the data folder, or key in `settings.json`), so an admin knows what a backup must include.
- List what is *not* supported as plainly as what is.
- End with a section *Program files*: the `.py` files of the feature with their folder, and what each one does. They belong here and not in the changelog.
- Add the page to its category above.
