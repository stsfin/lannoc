# Z9 Control Center manual

One page per feature: where it is in the UI, what it does, what it stores, and the edge cases. These pages describe what the code does today. When a feature changes, change its page in the same commit.

| Page | Where in the UI |
|---|---|
| [Business Mode](business-mode.md) | Settings → Business Mode |
| [Maintenance windows](maintenance-windows.md) | Tools → Operations Suite → Maintenance & Uptime, and RMM → Ops & Radars → Maintenance Windows |
| [Configuration backups](config-backups.md) | Tools → Operations Suite → UPS / Proxmox / Configs |
| [Configuration drift](config-drift.md) | Audit → Config drift alerts |
| [Enrolling endpoints](enrolling-endpoints.md) | RMM → Deploy / Enroll Agent, and Settings → RMM Agent Settings & Auto-Update Policy |
| [The endpoint list, updates and scripts](managing-endpoints.md) | RMM → Endpoints, and an endpoint → Patching and Scripts |
| [Customers, groups, schedules, log alerts and roles](rmm-customers-groups-roles.md) | RMM → Customers & Onboarding, Asset Groups & Scheduled Runs, Log & Event Alerts, User Groups (RBAC) |
| [Checks and actions on one endpoint](endpoint-checks.md) | RMM → an endpoint → Services, Security, Activity and Software |
| [Local admin passwords (LAPS)](laps.md) | Settings → Security → Built-In LAPS |
| [CVE vulnerability scanner](cve-scanner.md) | Settings → Security → CVE Vulnerability Radar, Built-In LAPS & Ed25519 Signing → CVE Radar |
| [Firewall rule & VLAN matrix](firewall-matrix.md) | Audit → Firewall Rule & VLAN Matrix |
| [CIS Level 1 & NIS2 hardening](cis-benchmark.md) | Audit → CIS Level 1 & NIS2 Hardening Score |
| [Threat lists (IPs, DNS & file hashes)](threat-radar.md) | Audit → Connections to Known Malware Addresses (abuse.ch) |
| [Remote Desktop, web terminal and files](live-sessions.md) | RMM → an endpoint → Remote Desktop, Web Terminal and Files |
| [Merging duplicate endpoints](merging-endpoints.md) | RMM → Endpoints → Merge / Link Endpoints |
| [Auto-assignment rules, probes and Quick Jobs](rules-probes-and-quick-jobs.md) | RMM → Ops & Radars, and Policies & PSA → Rules, Probes & Quick Jobs |
| [Docker and Podman on endpoints](endpoint-containers.md) | RMM → Ops & Radars → Docker / Podman Fleet |
| [Tech Companion](tech-companion.md) | RMM → an endpoint → Files, on the side of this computer |
| [Public API and webhooks](public-api.md) | Settings → Security & API, and ⚡ Automation → Inbound Flow Webhooks |
| [Prometheus and Grafana](prometheus.md) | Settings → Telemetry & Metrics → Prometheus & Grafana |
| [Incident timeline & post-mortem log](incident-log.md) | Audit → Incident Timeline & Post-Mortem Log |
| [NetFlow collector](netflow.md) | Stats (Live Top Talkers, Traffic Matrix) and Audit → Network Intelligence |
| [Network devices](network-devices.md) | Settings → Hardware |
| [VPN overlay & VPN mesh](vpn.md) | Stats → WireGuard & Tailscale VPN Overlay, and Settings → VPN Mesh |
| [What follows a device's MAC address](mac-address-binding.md) | Automatic on the map, and Settings → Hardware → Network devices |
| [Topology time travel](time-travel.md) | Tools → Topology Time-Travel & Visual Diff, and RMM → Enterprise Ops → Time travel & QR labels |
| [The Settings page](settings-page.md) | Settings |
| [Omni-search](omni-search.md) | The **Search All** button, or Ctrl+Shift+F |
| [Private CA](private-ca.md) | Settings → Security → Private CA for Your LAN |
| [WAN traceroute and packet capture](packet-capture.md) | Tools → Visual WAN Traceroute & Live PCAP |
| [TrueNAS SCALE apps](truenas-apps.md) | Stats → TrueNAS SCALE Apps |
| [Flow builder](flow-builder.md) | ⚡ Automation → Visual Flow Builder |
| [Self-healing rules](self-healing.md) | ⚡ Automation → Self-Healing Automation Rules |
| [Operations Suite](operations-suite.md) | Tools → Operations Suite |
| [Map tools and the command palette](map-tools.md) | Map tools in the top bar, Tools → NOC Utilities, and Ctrl+K |
| [Flow schedules and AI Build](flow-schedules-and-ai-build.md) | ⚡ Automation → Flows & Automation (Schedule (Cron) block, 🧠 AI Build) |
| [Break-glass emergency sign-in](break-glass.md) | `--break-glass` on the server, then *Use an emergency code* where Z9 asks you to sign in |
| [DNS zones and Let's Encrypt certificates](dns-zones.md) | Settings → Security → Domain & DNS Zones |
| [Switch front-panel faceplate & live port control](switch-faceplate.md) | Rack view → switch front-panel faceplate (VLAN, label, PoE, Bounce PoE) |
| [Mobile devices (Away mode)](mobile-devices.md) | Device Inspector, and Settings → Discovery & Topology → Mobile Devices |
| [Smart plug power-cycle and powered device links](smart-plug-links.md) | Settings → Automation & Workflows → Smart Plug Power-Cycle Automation |
| [ComStore software policies](comstore-policies.md) | Settings → RMM → ComStore → Software Policies |
| [Third-party app auto-patching](app-patching.md) | Settings → RMM → Third-Party App Auto-Patching |
| [Canary patch rings](patch-rings.md) | RMM → Ops & Radars → Canary Patch Rings |
| [Status pages and customer portal](status-pages-and-portal.md) | Services → Status Pages (`/status/<slug>`) and Customer Portals (`/portal/<slug>`) |
| [TrueNAS and Google Drive backups](cloud-backups.md) | Settings → Backups & Alerts → TrueNAS & Google Drive Backups |
| [HTTP API reference](api-reference.md) | Generated reference for every `/api/...` route |
| [API tokens & scoped access](api-tokens.md) | Settings → Security & API → API Tokens & Scoped Access |
| [TrueNAS SCALE hosts in RMM](truenas-rmm.md) | RMM → Endpoints (`TrueNAS` tag) and host detail card |
| [MDM connectors (Intune & Workspace ONE)](mdm-connectors.md) | Settings → RMM → Microsoft Intune & Omnissa Workspace ONE UEM |
| [MSP billing & endpoint backups](msp-billing.md) | MSP → Billing, and RMM → an endpoint → Overview → Security |
| [Editing and saving the map](map-editing.md) | Map → Edit, Save, Undo, and the side panel of a device |
| [Finding devices: filters, map view and the device list](map-view-and-device-list.md) | Map → the filters and the *View* menu, and Devices |
| [First setup, demo and tour](first-setup-and-tour.md) | After the first sign-in, Settings → Reset All & Start Setup Wizard, and Tools → Interactive Tour |
| [Exporting and printing the map](map-exports-and-printing.md) | Map → Export |
| [Replay and 3D Flyby](replay-and-3d-flyby.md) | Map → View → Replay / 3D Flyby |
| [Adding devices and checking what is online](adding-devices.md) | Map → Edit → Add Device, and *Scan* in the top bar |
| [Live map sync and conflict protection](live-map-sync.md) | Automatic on the Map page (file mode and Business Mode) |
| [Step-Up confirmation and passkeys](step-up-confirmation.md) | Settings → Security → Step-Up Confirmation & Passkeys / SSO |
| [Deployment profiles and module switches](module-switches.md) | Settings → Customization & Modules → Deployment Profiles & Modules |
| [Git-backed library of flows and rules](git-library.md) | Settings → Automation & Power → Git-Backed Library (Flows & Rules) |
| [CMDB sync (NetBox, Snipe-IT and JSM Assets)](cmdb-sync.md) | Settings → Integrations → NetBox & Snipe-IT CMDB Sync / Atlassian JSM Assets |
| [Graceful shutdown sequences](shutdown-sequences.md) | Settings → Automation & Power → Graceful Shutdown Sequencer (UPS Playbook) |
| [Alerts when Z9 is closed (Web Push)](web-push.md) | Settings → Alerts, Backups & Reports → Mobile page & browser alerts |
| [Watts and kWh of smart plugs](smart-plug-meters.md) | Settings → Automation & Power → Smart Plug Power-Cycle Automation |
| [Power cost of servers and racks](power-cost.md) | Stats → Electricity Spot-Price Rack Cost |
| [Federation single sign-on jump](federation-sso.md) | Stats → Multi-Site Federation & `/federation/wallboard` |
| [Decoy ports on servers and probes](decoy-ports.md) | Audit → LAN Honeypot / Canary Sensors |
| [Quarantine (router and Wi-Fi blocking)](quarantine.md) | Audit → Quarantine list |
| [Client networks (isolated maps and settings)](client-networks.md) | Settings → Customization & Modules → Client Networks / Workspaces |
| [Off-hours power schedules](power-schedules.md) | Settings → Automation & Power → Off-Hours Power Savings Calculator |
| [Plugins](plugins.md) | Settings → Automation & Power → Z9 Control Center Plugin SDK |
| [Localized reports, alerts, post-mortems and ticket notes](localized-reports.md) | Automatic across Reports, Alerts, Post-Mortems & Helpdesk Tickets |
| [Android Companion app](android-companion.md) | Settings → Alerts, Backups & Reports → Mobile page & browser alerts |
| [Mobile page (`/mobile`)](mobile-page.md) | `/mobile`, and Settings → Alerts, Backups & Reports → Mobile page & browser alerts |
| [Guest Wi-Fi & QR posters](guest-wifi.md) | Tools → Daily Guest Wi-Fi & QR |
| [Rack designer, sensors, cable book & PoE planner](rack-designer-and-cables.md) | Rack → Rack Designer & Power, Tools → QR & Cable Print Studio, and Stats → PoE Budget Planner |
| [Floor plans, Wi-Fi planner, multi-floor & Campus view](floorplans-and-wifi-planner.md) | Settings → Appearance & Map, Map → Edit / View, and Campus tab |
| [Wallboard, Kiosk mode, saved views & guest links](wallboard-and-saved-views.md) | Map → View → Wallboard, Settings → Telemetry & Metrics, and Tools → Operations Suite → Views / Kiosk / Guest |
| [Local AI, Copilot, Ask My Network & AI reports](local-ai-and-reports.md) | Settings → Local AI & Copilot, Tools → NOC Utilities, Stats, and Audit |
| [Containers, Kubernetes & Services view](containers-and-services.md) | Services tab, Stats → Docker & Kubernetes, and Settings → Automation & Power |
| [SSH keys, Remote Console, Wake-on-LAN & secret references](ssh-console-wol-and-secrets.md) | Automation → SSH Key Vault / Quick Remote Console / WoL & Boot Sequences, and Settings → Security & API |
| [War Room, alert routing & scheduled reports](war-room-alerts-and-reports.md) | Audit → Live Incident War Room, and Settings → Alerts, Backups & Reports |
| [HTTPS, certificates & expiry monitoring](https-and-tls-monitoring.md) | Settings → Security & API, Audit → Domain & SSL / Expiry Calendar, and RMM → Ops & Radars → TLS Cert Radar |
| [WAN monitoring, Multi-WAN, speed tests & ISP evidence](wan-and-isp-monitoring.md) | Settings → Hardware, Stats, Audit, Tools, and RMM → Ops & Radars → WAN Speedtest & SLA |
| [MSP Dashboard, Enterprise Ops & Deep Control](msp-hub-and-deep-control.md) | MSP tab, RMM → Ops & Radars / Policies & PSA / Deep Control & Apps, and Audit → Ask / Wiki / Storm |
| [Local & offsite backups, migration bundle & Standby Server (HA)](backups-and-standby-ha.md) | Settings → Alerts, Backups & Reports |
| [Arranging the Stats and Audit pages](stats-and-audit-cards.md) | Stats and Audit → **Cards**, columns and ◀ ▶, and Settings → Customization & Modules → Customize Stats & Audit Cards |
| [Speed and response tests in your own network](network-tests.md) | Stats → iPerf3 LAN Throughput & Mesh Latency Matrix |
| [SNMP traps](snmp-traps.md) | Audit → Network Intelligence: DHCP/ARP, SNMP Traps, NetFlow & VLAN Audit |
| [3-2-1 backup check and restore drill](backup-check.md) | Audit → the 3-2-1 backup card and Disaster-Recovery Backup Drill |
| [Network security audits](security-audits.md) | Audit tab (ARP, DHCP, DNSBL, Port Baseline, VLAN, Crypto, CVE & Firewall Matrix) and Stats |
| [Smart home hubs & Zigbee/Matter sub-maps](smart-home-hubs.md) | Settings → Smart Home & IoT, Topbar → Sync, and IoT tab |
| [IPAM, subnet planner, DNS export & Golden Baseline](ipam-and-baseline.md) | IPAM tab, and Map → Sync → Baseline Diff |
| [Ansible automation, hybrid cloud & DNS blockers](ansible-cloud-and-dns-blockers.md) | Settings → Automation & Power / Cloud & Hybrid / DNS & Ad-Blocking, Stats, and Device Inspector |

How to write a page:

- Name the file after the feature, never after a version or phase.
- Describe behaviour you checked in the code. No claims the code does not back up.
- Say where the data is kept (file in the data folder, or key in `settings.json`), so an admin knows what a backup must include.
- List what is *not* supported as plainly as what is.
