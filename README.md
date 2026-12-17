<p align="center"><img src="https://raw.githubusercontent.com/stsfin/lannoc/main/lannoc-icon.png" width="84" alt="LAN NOC" /></p>

# LAN NOC

Interactive, self-hosted network topology editor, IPAM visualizer, live NOC monitoring dashboard, and **Zero-Trust RMM** (Windows, Linux & macOS native Rust + Python agents, Remote Desktop, Web Terminal, File Manager, Patch Management & Visual Automation) built with **zero external runtime dependencies** (Python 3.12 stdlib on Linux, Docker and Windows, where the installer bundles Python, and vanilla HTML/CSS/SVG/JS in the browser).

See [FEATURES.md](FEATURES.md) for the complete, detailed feature checklist.

> [!WARNING]
> There will be bugs, things will break during updates, and security bugs probably do live in here — it's a one-man project, so you know the drill... yarr there be dragons... you have been warned.
> If you find any bugs or dragons, please raise an issue on GitHub: https://github.com/stsfin/lannoc/issues

![LAN NOC Topology Map](https://raw.githubusercontent.com/stsfin/lannoc/main/docs/screenshot-map.jpg)

![LAN NOC Inventory Table](https://raw.githubusercontent.com/stsfin/lannoc/main/docs/screenshot-table.jpg)

![LAN NOC Settings](https://raw.githubusercontent.com/stsfin/lannoc/main/docs/screenshot-settings.jpg)

---

## Highlights

- **RMM Redesign, Endpoint File Manager, Live Task Manager / `top`, Self-Signed LAN HTTPS, Nokia SR OS Monitoring & Clean Domain Architecture (`v5.11`–`v5.12`)** — Redesigned **RMM Endpoint View** (health strip, tabs, storage, OS logos, installed apps, read-only on-demand inventory & update scans, instant wake-channel command dispatch, **Endpoint File Manager** with chunked copy & audit trail, collapsible **Task Manager / `top`** inside Remote Desktop & Web Terminal, searchable **Session Log & PTY Recordings**, and **macOS + 32-bit Raspberry Pi `armv6` + Python** agents); **Pure-Python Self-Signed LAN HTTPS** with automatic agent certificate pinning alongside ACME v2 Let's Encrypt; **Nokia SR OS (7750 SR / 7450 ESS / 7705 SAR)** TIMETRA VPLS/Epipe/VPRN/SAP/SDP/MPLS/LDP/RSVP monitoring + **SNMPv1/v2c Trap Decoding & Automation Triggers**; **Per-User Localization** (language, date style, clock & timezone); clean **8-module backend + domain frontend modules** (zero build step); **108 automated CI tests + `pyflakes` lint gate**; and **100% 31-Language Native Translation Parity** (`3,700+` `ui.*` keys, CI-verified against English copies).

- **Unified Omni-Search, MSP Command Dashboard, Multi-Tenant Billing, Integration-Sensitive Flows, Green Energy Scheduler & Air-Gap USB Audit Sync** — Instant **`Search All` (`Ctrl+Shift+F`)** searching simultaneously across Devices, RMM Endpoints, MDM, Tickets, Wiki, Flows, Alerts, Customers, and Settings Cards; optional **MSP Command Dashboard** alternative first page (Fleet Patch Compliance %, Online/Offline/Stale >7d, AV & BitLocker/FileVault Posture %, Open Tickets & SLA Breaches, Expiring Warranties, clickable Per-Customer Health Cards & **Multi-Tenant MSP Billing CSV Export**); **Integration-Sensitive Flow Builder Palette** (hides unconfigured blocks by default with 1-click **Show All** + `⚙↗` Settings jump); **Green Energy Power Scheduler** (off-hours shutdown + morning WoL with kWh/cost/CO₂ savings); **SHA-256 Verified Air-Gap USB Audit-Pull Sync**; upgraded **"Explain Like I'm 5" Context-Aware Help (`?`)** across every view; hardened **Windows Service RMM Agent** with bundled **LAN NOC tray icon (`lannoc-agent.ico`)**; and persistent **SHA-256 Admin PIN sessions**.

- **Full-Stack Zero-Trust RMM, Multi-Customer MSP, Interactive Remote Access, Checkmk API & Unified Reports Center** — Dedicated **`RMM`** workspace supporting **Linux (`x86_64`/`aarch64`)**, **Windows (`x86_64`)**, and **macOS (`arm64` Apple Silicon / `x86_64` Intel `launchd`)** native Rust agents with **Active-Passive HA Failover**, **Customers → Sites → Server/Workstation** role-based installers, idempotent **Onboarding Automations**, live **Antivirus & BitLocker** green/red status bubbles on Windows hosts, green/red **Agent Version badges + 1-click `Force Update Now`**, stale command auto-timeout & **Clear History**, **Zero-Trust Outbound Windows Remote Desktop** (User Consent strictly ON by default + Server-only unattended override), **Ephemeral Outbound Agent PTY Web Terminal** for Linux & macOS (zero inbound port 22, zero stored SSH keys, full transcript logging), **Step-Up Admin PIN** verification, **Granular User-Group RBAC & Single-User Top-Bar Feature Visibility** (`Map` & `Settings` locked ON; non-admin `Settings` hidden & `403`-enforced), **Built-In Scripting SDK & Patch Scheduler** (Windows SP/Feature/Driver/Firmware/Preview/KB exclusions + Linux APT/RPM/APK/Zypper + macOS `softwareupdate`/Homebrew), **Live Task Manager**, **BitLocker Recovery Key Escrow**, **Subnet WoL Relay**, **Custom Log & Event Alert Rules**, **Checkmk REST API v1 Integration** (live hosts, `OK`/`WARN`/`CRIT` problems, 1-click Ack & Downtime), **Built-In Ticketing Lite & Two-Way PSA Webhooks**, **Switch/Router Config Backup & Drift Detection**, **Per-Customer & Site-Specific Public / Password-Protected Status Pages**, **Local AI Root-Cause Correlator**, **Flow Builder `IF/ELSE` & `AND/OR/NOT` Scripting Gates**, **6-Floor Architectural CAD Enterprise Demo & Multi-Floor Wi-Fi AP Planner**, and the **Unified Scheduled Reports Center** (Patch Summary, Disk/S.M.A.R.T., Security/Encryption, Software/OS EOL, Monthly MSP Executive Summary & RMM Audit) — all at **100% 31-Language Parity** (`3,309` `ui.*` keys, `79` `ids.*` keys, **0 missing**).

- **Built-In Domain & Let's Encrypt HTTPS, Native Zero-Trust Rust RMM Agents + Auto-Update, Enterprise Campus & Multi-WAN, Hybrid NetBrain AI & Dynamic Language Editor** — Zero-dependency pure-Python **ACME v2 (P-256/ES256) Automatic Let's Encrypt** + **Custom PEM SSL Import** + live hot-reloading **HTTPS listener** (`:8443`/`:443`) with DNS/port pre-flight check & Router NAT/Docker/Firewall guide (**Settings → Security & API**); **Cross-Platform Native Rust RMM Agents (`agent-rust/`)** for Linux `x86_64`/`aarch64` (`systemd`) & Windows Service/GPO with outbound-only Zero-Trust security, single-use enrollment tokens, default `read_only_telemetry` mode, `HMAC-SHA256` `≤60s` anti-replay signed Bash/PowerShell scripting, 8 built-in remediation templates, **signed SHA-256 auto-update** (for both Rust RMM agents & `lannoc-agent.py`), **Windows System Tray branding icon with live green/amber/red status dot** (`HKLM\SOFTWARE\LAN-NOC\Agent`), 3 native Self-Healing RMM Flow Builder blocks, and built-in Setup Manuals; **Enterprise Map Filters**, collapsible Switch/Router endpoint pills, animated hover-expanding **Floors** elevator rail, toggleable **Campus** physical view (Sites/Buildings + Risers/Trunks), **Dual/Multi-ISP Redundant WAN**, **Enterprise Multi-Site Demo**, **Smart Device Inspector** (active integrations only), **Wallboard Automation Monitor**, **3-Tier Hybrid NetBrain AI** (Edge NPU → Ollama → CPU), **`macvendorlookup.com` secondary OUI fallback**, **Dynamic Language String Editor** with custom `.lanmap` export/import, native **`.deb` / `.rpm` / Helm / Windows `.exe`** packages, and a full 48-file / **31-language i18n parity audit** (`2,829` `ui.*` keys, **0 missing**).

- **Remote Network Probes (`lannoc-agent.py`), Client-Side Replay Video Exporter, Unified Wallboard/Kiosk & Unified Device Import** — Single-file outbound-only **Remote Network Probe (`lannoc-agent.py`)** for branch offices & Raspberry Pis behind CGNAT; **Unified One-Click Unmatched Device Import** across Zyxel Nebula, Aruba Central, HP ArubaOS-Switch, MikroTik RouterOS/SwOS, Nokia NSP/SR Linux, Sagemcom & HPE iLO; zero-dependency client-side **Replay Event Animation Exporter** (`WebM`/`MP4`); rebuilt **2.5D/Flat Wallboard & TV Kiosk Mode** with Site/Slide selectors, smooth auto-scroll & full-viewport 16×16 IPAM matrix; **Map GUI Overlay Visibility** toggles; **Live `{ } JSON` Flow Editor**; **Context-Aware Floating `?` Help**; and global light/dark form-control theming.

- **Unified Custom SVG Icon System, Zero-Trust Remote Edge Ring, Plugin SDK Studio, Rack Dual-PSU Guide & UI Polish** — Complete **Lucide-style inline SVG icon library (`lannoc-icons.js`)** replacing OS emojis across tabs, headings, buttons, modals, Command Palette, Rack Designer, Help boxes & Wallboard with zero `Ctrl+R` flash (plus a crisp **LAN NOC 3-node SVG brand logo** and custom **3D-printer gantry/extruder SVG** for PrusaLink), **Zero-Trust Remote Edge Ring** (WireGuard / Tailscale / Cloudflare WARP / ZeroTier radial map overlay), dedicated **Plugin SDK Guide, Live Manager & Hooks Reference** modal (`Tools → LAN NOC Plugin SDK`), **Rack Designer Dual-PSU Power Feed UX & Built-In Guide** (`Single PDU-A` / `Single PDU-B` / `Dual-PSU A+B`), **Wi-Fi Channel Congestion Radar** pulling neighbor APs from **UniFi Controller** & router telemetry, **unified 2-zone card headers** across Stats/Audit/Tools, persistent **`◀ / ▶` & drag-drop reordering** on both **Stats** and **Audit** grids, **collapsible Flow Builder Node Palette** accordions, and **Patch-Panel & QR Cable Label Book** unified inside **Tools → QR & Cable Print Studio**.

- **Deeper Local AI, Automated Guest Wi-Fi QR Printing/Infoscreen, NetFlow/sFlow, Active Switch Control, Plugin SDK & Incident War Room** — **Phase 10 Deeper Local AI / Ollama** (`act_ai_analyze` flow node, Natural-Language **AI Build** Flow generator, Opt-In AI Incident Write-Up & Executive Narrative, AI Config-Drift/CVE Explainer, AI Fuzzy CMDB Matcher, Natural-Language Map Filter), **Phase 11 Deep Telemetry & Ops** (zero-dep pure-Python ISO/IEC 18004 QR encoder, `/guest-wifi/screen` zero-login Infoscreen, IPP/RAW/CUPS/Windows auto-printing, FTP/FTPS/SFTP signage push, **NetFlow / sFlow / IPFIX Traffic Matrix**, **Active Switch Port Control** PoE Bounce & VLAN Swap, **Rack Environmental & Leak Sensor Wall**, **ISP Outage & SLA Dispute Evidence Pack**, **Dual-PSU & UPS A/B Power Bus Redundancy Planner + Failure Simulator**, and automated **TrueNAS & Google Drive ZIP Backups**), plus **Phase 12 Hot-Loadable Plugin SDK (`/data/plugins/`)** and **Multi-User Live Incident War Room** with TTL Device Action Collision Locks (`HTTP 409`).

- **Autonomous 24/7 Flows, Cross-Integration Pipelines, Atlassian JSM Assets, Multi-Tenant Workspaces, Full PrusaLink Control & Automated Smoke Tests** — **⏱️ 24/7 Background Flow Scheduler** with flap-damping circuit-breakers & **Admin Approval Gates**, **🔀 Cross-Integration Flow Pipelines** (`Pull IT Glue / CMDB / RMM / Tickets → Filter & Map Fields → Push Zendesk / Jira / Quarantine / JSM Assets / Sub-Flow` with `{{item.*}}` variables & animated canvas playback), **🔷 Atlassian JSM Assets (Insight) CMDB**, **🏢 Standalone Multi-Tenant MSP Workspaces**, **🟢 White-Label `/status` Page** with 30-day uptime bars & Maintenance Windows, **🖨️ Full PrusaLink 3D Printer Stats Card** (visible only when active — live job filename/progress/elapsed/ETA, **Pause/Resume/Stop**, storage selector, file browser, 1-click Start Print & `.gcode`/`.bgcode` Upload), **🚫 Rogue-Host Quarantine**, **📡 Syslog/SNMP Trap Flow Rules**, **🧪 DR Backup Drill**, **💰 3-Year Hardware TCO Forecast**, **🧊 Isometric 3D-Style Wallboard View**, smart hiding of empty Stats category pills, and zero-dep **`tests/test_api_smoke.py`** — all at **100% 31-Language Parity** (`0` missing keys).

- **White-Label Branding, Ticketing, IT Glue / CMDB, Spectrum/Presence/Spot-Price, Post-Mortems & Expanded Automation Flows** — **🏢 Company White-Label Branding** (3 size-bounded logo slots: Topbar `≤1 MB` with configurable height cap, High-Res Reports/Posters `≤3 MB`, Favicon `≤512 KB` + custom Brand Title/Subtitle overwriting `🗺️ LAN NOC`), **🎫 Ticketing System Integrations** (Zendesk, Jira Service Management, Zoho Desk, Zammad), **📘 IT Glue MSP Documentation Sync**, **🗄️ NetBox / Snipe-IT Two-Way CMDB Sync**, **📡 Wi-Fi Channel Congestion Radar**, **🏠 Family / Presence & Screen-Time Dashboard**, **⚡ Real-Time Electricity Spot-Price Rack Cost Tracker** (Nord Pool / `spot-hinta.fi`), **🔐 SSL/TLS & SSH Weak-Cipher Scanner**, **📝 Automated Incident Post-Mortem Generator** (Markdown + Branded PDF + optional Ollama AI), **🔊 NOC Audio / Voice Alerts & Wallboard Chimes**, and an **Expanded Visual Automation Flow System** (8 triggers, Time-of-Day & HTTP gates, HTTP/Ticket/Post-Mortem/CMDB/Audio actions, 5 ready-to-use templates, JSON import/export & run history) — all at **100% 31-Language Parity** (`0` missing keys).

- **Dedicated `🧰 Tools` Tab, Local AI / Ollama Copilot, Fleet Detection & Multi-DB Business Mode** — New top-level **`🧰 Tools`** workspace featuring the **Unified QR & Cable Print Studio** (live print-sheet preview, 31-language label selector, bulk Device Asset QR stickers, Cable Book & Patch-Cord sheets), **Daily Guest Wi-Fi & Auto-Rotating QR** (OpenWrt uBUS, ASUSWRT, UniFi, Omada, MikroTik, Fritz!Box, Zyxel + 31-language lobby poster & webhook delivery), **Interactive New-User Onboarding Tour**, **🧠 Local AI / Ollama NOC Copilot** (100% local Ollama or OpenAI-compatible endpoint with live topology/event/port context + dedicated Settings category), **Reverse-Proxy Route Map** (NPM/Traefik/Caddy/Cloudflare), **Synthetic HTTP/JSON/Keyword Watchdog**, **Firewall Rule & VLAN Matrix**, **Patch-Panel & Wall-Jack Cable Book**, **UPS Graceful Shutdown Sequencer**, **Canary / Honeypot Port Trap**, **Firmware & CVE Vulnerability Radar**, **Multi-Site Federation ("NOC of NOCs")**, **RTSP / ONVIF Camera & NVR Live Wall**, **SMART Disk / NVMe Wear & RAID Health**, **Bandwidth Blame-O-Meter**, **IPv6 Prefix & SLAAC Visualizer**, **ITIL Change Log**, **Cloud / Game-Server Ping Matrix**, **PoE Budget & Thermal Planner**, **Chaos / Failover Simulator**, **ISO 27001 / NIS2 Compliance Audit Pack (ZIP)**, **Public IP ASN & DNSBL Monitor**, **Live Config Drift Alerting**, **SQL-Backed Multi-User Business Mode** (PostgreSQL, MySQL/MariaDB, MSSQL, Bundled SQLite WAL), **Windows silent `CREATE_NO_WINDOW` subprocesses & Chrome App-Mode tray option**, automatic `?v=` JS cache-busting, read-only Settings checkbox locking, and **100% 31-Language Parity** (`2,079` `ui.*` + `79` `ids.*` keys, **0 missing**).

- **Visual Automation Flows, Inbound Webhooks, SSH Key Vault, Remote Console & External Secrets Bridge** — Dedicated **`⚡ Automation`** tab with a dot-grid **Visual Flow Builder** (Bash via SSH, PowerShell, Ansible, Semaphore/AWX, Smart Plugs, Docker, Proxmox, WoL, Maintenance Checks, Dry-Run & Live Trace), per-flow **Inbound Webhook Trigger Bus** (`/api/v41/flows/webhook/<id>`), **Secure SSH Key Vault** (`/data/ssh_keys/` + auto-discovered `:ro` mounts), **Quick Remote Console & Saved Scripts**, **WoL Dependency Boot Orchestrator**, and **External Secrets Bridge** (`${ENV:VAR}`, HashiCorp Vault, Bitwarden CLI, 1Password CLI).

- **Dedicated `🛡️ Audit` Tab, Unified Report Center, Zero-Config Bundled SQLite (Windows/RDS), Multi-Floor Risers & Mobile PWA (`/mobile`)** — Dedicated **`🛡️ Audit`** tab featuring the **Smart Network Health Advisor & Attack Surface Grade (`A+`–`F`)**, **3-2-1 Backup Health Auditor**, **SSL/TLS Certificate Watchtower**, **Rogue DHCP & ARP Spoof Guard**, **Incident Timeline & Device Runbooks**, **Unified Report & Export Center** (Executive NOC Report, Health Report, Runbook Binder PDF, Asset Register CSV, Scheduled Email/PDF/XML & Digest), **Planned Maintenance Windows**, **UPS Power Outage Simulator**, **Split-DNS Diagnostics**, **Visual CIDR/VLAN Subnet Planner**, **Rack Power Cost & Thermal Calculator**, **Topology Time-Travel Slider**, **Visual Path Tracer**, **Wi-Fi Heatmap**, **🏢 Multi-Floor / Multi-Building Riser Portals**, **📱 PWA Mobile Quick-Actions (`/mobile`) & Web Push Alerts**, **Zero-Config Bundled SQLite (WAL) Business Mode fallback** for single-host Windows/RDS setups (with Onboarding & Settings **❓ PostgreSQL vs. SQLite Pros & Cons** guide and branded Windows startup recovery screen), clickable **`🔗 Links / Requires:`** dependency chips, and **100% 31-Language Parity** (`1,886` `ui.*` + `75` `ids.*` keys).

- **Google SSO, GCP Hybrid Cloud, Private Login Gate, TOTP 2FA, Git Diff/Restore, Quick-Actions & Side-by-Side Rack** — 1-click **Google / Google Workspace**, **Entra ID**, **Authentik**, **Authelia**, and **Keycloak** OIDC presets (with domain filtering, admin email allowlists & branded login buttons), zero-dependency **Google Cloud Platform (GCP)** hybrid cloud monitoring (VPC CIDR overlaps, Cloud VPN, Compute Engine VMs, GKE Clusters + **GCP SVG icon** — **63+ built-in brand icons**), **Require Login Screen (Private Mode)** enforcing auth across UI & `/api/*`, zero-dep **RFC 6238 TOTP 2FA**, 1-click **Git Backup Diff & Restore**, RBAC-gated **Docker & Proxmox VE Quick-Actions**, **Side-by-Side Front + Rear Rack Designer**, unified blue/green integration badges, and paginated Service Latency & VLAN Audit Stats cards.

- **Git-Backed Topology & Switch Config History + `dev` CI Workflow** — Zero-dependency Git backup (`lannoc_git_backup.py`) supporting **GitHub**, **Gitea / Forgejo**, and **GitLab** REST APIs with optional **Auto-push on Topology Save**, switch config snapshot syncing, and clickable commit SHA history under **Alerts, Backups & Reports** — plus a dedicated `dev` branch (`ghcr.io/stsfin/lannoc:dev`) and automated GitHub Actions CI (`py_compile`, `node --check`, 31-language parity audit).

- **OIDC / SSO, Multi-User Presence & SSE Sync, Live VPN Mesh, Digest & UI Polish** — Zero-dependency OpenID Connect PKCE (`Authentik`, `Authelia`, `Keycloak`, `Entra ID`) with automatic IdP-to-RBAC group mapping, real-time **`👥 N online`** presence + SSE `pgVersion` auto-sync, **Tailscale / Headscale / NetBird** live VPN mesh peer monitoring (with **Tailscale** SVG icon — **62+ built-in brand icons**), Speedtest + Fiber ONT + Audit Log digest preview, unified themed inputs & checkbox alignment across every Settings card, and a standalone **Zyxel EE3110 / EE4600 (Local ZyOS DAL)** Settings card.

- **Business Mode — Multi-User PostgreSQL, Security Groups (RBAC), Sessions & Audit Log** — Zero-dependency PostgreSQL v3 wire-protocol backend (SCRAM-SHA-256 / MD5 / TLS) with optimistic `pgVersion` conflict locking, **Users & Security Groups** (`Administrators`, `Network Engineers`, `Operators`, `Viewers`), persistent multi-browser sessions with remote revocation, Audit Log, 1-click JSON → PostgreSQL migration, dedicated **🏢 Business Mode** Settings bubble + standalone Onboarding Wizard bubble, and **PostgreSQL SVG icon**.
- **15-Bubble Settings Hub + Stats Grid Columns (`Auto / 2 / 3 / 4`)** — Cleanly separated **☁️ Cloud & Hybrid**, **🏢 MSP & RMM**, **🤖 Automation & Power**, **📈 Telemetry & Metrics**, **🛡️ DNS & Ad-Blocking**, **🏢 Business Mode (PostgreSQL)**, and **ℹ️ About & Updates** bubbles, plus a live **Columns (`Auto` / `2` / `3` / `4`)** selector in **📊 Stats** with full `◀ / ▶` & drag-and-drop card reordering.
- **AWS (SigV4), Cloudflare Tunnels/DNS, Public IP/ASN History, Smart Plug Power-Cycle & QR Stickers** — Zero-dependency AWS VPC/VPN/EC2 + Cloudflare Zero Trust Tunnels & DNS (with official **AWS** & **Cloudflare** SVG icons — **60+ built-in brand icons**), Public IPv4/IPv6 & ISP rotation tracker, Shelly/Home Assistant safe power-cycle automation, and printable **Guest Wi-Fi QR cards** & **Device Asset QR stickers**.
- **100% Finnish ISP Modem, Fiber ONT & Cellular Coverage** — Zero-dependency telemetry for **Huawei OptiXstar (`HN8012Ts-20` / `HG8012Hv6`)**, **Genexis FiberTwist (`FT-XGS2120`)**, **Inteno (`FG101` / `EG300AC` / `EG400AC` IOPSYS `/ubus`)**, **Alcatel-Lucent / Nokia ONTs**, **TP-Link Deco Mesh**, **Technicolor `CGA2121`**, **ARRIS `TG2492S`**, **Telewell `EAV-510`**, **Huawei `K572` Wi-Fi 7**, **Google / Nest Wifi (`/api/v1/status`)**, **Huawei 4G/5G HiLink** (SHA-256 auth + 4G/5G NR RSRP/SINR/PLMN), **Sierra Wireless AirLink OS (`EX400` / `RX55` / `XR60-90`)**, **Zyxel `EE3110` BE5000 & `EE4600` (ZyOS DAL)**, and **Sagemcom `F-3896` / `F-3890v3` (DOCSIS), `F-266` (VDSL2/DSL) & `F-5670` (Fiber)**.
- **Microsoft Azure Hybrid Cloud Integration** — Zero-dependency Azure Service Principal (OAuth2 + ARM REST API) monitoring **Virtual Networks & Subnets** (with automatic **local LAN CIDR overlap warnings**), **Site-to-Site VPN & ExpressRoute tunnels** (status, BGP, ingress/egress traffic), **Azure Virtual Machines** (power state, size, private/public IPs), **Azure Arc hybrid servers**, official Azure SVG icon, Portal deep-links, and 1-click **＋ Add to Map**.
- **Full Ansible Automation Suite** — Per-device `ansible_user` / `ansible_port` / custom groups in the Inspector, Dynamic Inventory (`/api/v29/ansible/inventory?format=json|ini`), one-click **Ad-Hoc Actions** (`Ping`, `Gather Facts`, `Uptime`, `APT Updates`, `Reboot` with zero-dependency SSH fallback), built-in **YAML Playbook Editor & Runner** (`--check` dry-run + live output), and **Semaphore UI / AWX API Bridge**.
- **Syncro MSP & Datto RMM API v2** — Monitor managed MSP endpoints, online/offline & reboot-required flags, portal deep-links, and active RMM alerts on the Stats dashboard, complete with official **Syncro**, **Datto**, **Ansible**, and **Microsoft Azure** SVG brand icons (**55+ built-in brand icons**).
- **31 Modular Language Packs — 100% Parity** — Every single language (including `en` and `fi`) now lives in its own modular `lannoc-i18n-<code>.js` pack with 100% key parity across **31 languages** (`EN, FI, SV, DE, FR, ES, PT, IT, NL, DA, NB, IS, PL, CS, SK, SL, HU, ET, LV, LT, EL, BG, UK, SR, SQ, GA, MT, HI, TH, KO, JA`) and PIN-free live language/clock/date switching.
- **Homelab & K8s Power Features** — **Kubernetes Node-to-Pod Mini-View** in the Inspector, **TrueNAS SCALE ZFS Pools Health Card** + side-by-side **TrueNAS Apps** card, **Rack Quick-Add & Home Assistant Power Sensor Sync**, **Speedtest Overlay** on WAN Latency, **Draggable Map Notes / Wall-Jack Labels**, **Printable Homelab Runbook Binder (PDF)**, **Port-Change Diff Monitor**, and **Shareable Read-Only Dashboard Profiles (`?profile=id`)**.
- **Unified Rack Studio, DNS Guard, Heat-Lines & Incident Timeline** — Multi-cabinet **10"/19" Drag-and-Drop Rack Designer** + `€/kWh` Power Cost Estimator, **AdGuard Home & Pi-hole (v5/v6)** live DNS stats, **🔥 Heat-Lines** + all-device hover metric tooltips, **Incident Timeline & Post-Mortem Log**, **🔐 SSL/TLS Certificate Inspector**, **Supercharged Command Palette (`Ctrl+K` / `/`)**, and **In-App "What's New" Changelog Modal**.

---

## Key Capabilities

- **Interactive Topology Map & Editor**: Clean 2-tier non-scrolling topbar (`📡 Sync Router`, `Scan`, `Edit ▾`, `View ▾`, `Export ▾`), drag-and-drop nodes with 10px grid snapping, room zones, **`🎯 Only Room` isolation mode**, connection creation/switching (`Insert Unmanaged Switch Here`), undo/redo (`Ctrl+Z` / `Ctrl+Y`), `Shift+Drag` marquee multi-select & align/distribute tools, dynamic topology-driven room view bar + docked camera bookmarks + collapsible legend, **Save View as Default** (PIN-protected) & **Default View / Restore Layout**, smart similar-name device merge popup with reversible **Unmerge** in Settings, and viewport-aware auto-layout (`Hierarchy Tree` adapting between 21:9 ultrawide and 16:9 / `Room Grid`).
- **Visualization Lenses & Floorplan Overlays**: Toggle **3 color themes** (`Charcoal`, `Navy`, `Light`) + **Custom Theme Color Editor**, full **31-Language Switcher (`EN / FI / SV / DE / FR / ES / PT / IT / NL / DA / NB / IS / PL / CS / SK / SL / HU / ET / LV / LT / EL / BG / UK / SR / SQ / GA / MT / HI / TH / KO / JA`)** (`lannoc-i18n.js` engine + 31 standalone `lannoc-i18n-*.js` packs with 100% parity across UI, modals, HUDs, badges, and status messages), **First-Run Onboarding Wizard & Demo Mode** (`lannoc-onboarding.js` — with container/K8s external LAN auto-detection, custom CIDR range, optional slow MAC vendor recognition, and **🔄 Reset & Setup Wizard** factory restore), **12h/24h Clock & Localized EU/US Date Format** settings, **Wi-Fi Signal Heatmap**, **Speed Tiers**, **VLANs**, and **Battery & Mesh** lenses, **Trace-to-WAN** and **Blast Radius** dependency isolation, **Curved / 90° Ortho / Straight** cable routing, **Compact Cards** (`138×34`), live-scaled **Animated Flow**, corner **Minimap** (matching visible Zigbee/filter state), **Wallboard / Kiosk Mode** (`W`, `#wallboard&maps=20`) with **Custom Drag-and-Drop View Rotation** (including **3D Flyby**), collapsible right-hand Inspector/Overview panel, **Visual Switch Patch Panels, PoE Budget & Uplink Oversubscription**, **Wi-Fi AP Coverage Rings** + **📡 Wi-Fi Floorplan Planner** (with persisted AP coordinates in `settings.json`), **Zigbee / Matter Sub-Maps + `📡 IoT` Tab** (or inline toggle), and **Per-Floor Floorplans + Wall-Attenuated Calibration Ruler**.
- **Real-Time Telemetry & Homelab Health**: Stream live **ASUSWRT / AiMesh** WAN bandwidth, 2.4/5 GHz/wired rates, per-core CPU, RAM, RSSI, roaming, static DHCP reservations, and port-forwarding audits via SSE (`/api/asus-stream`, with **UniFi Controller / TP-Link Omada / Fritz!Box / MikroTik / OPNsense** selector) and live **bandwidth badges & mini sparklines** on WAN/host links; connect **MikroTik SwOS** (multi-switch HTTP Digest `/sys.b` & `/link.b`), **MikroTik RouterOS** (v7+ REST & `:8728`/`:8729` Binary API), **Zyxel Nebula Open API**, **HP ArubaOS-Switch REST API**, and **HPE Aruba Central (APs)**; poll **SNMPv1/v2c** system/interface health & **custom per-device OID queries** (`snmp_client.py`); monitor **HP iLO 4/5/6 Redfish** servers (`ilo_client.py` — model, iLO FW, health, CPU/RAM, inlet/max temps, fans, power draw), **Sagemcom F-3896 DOCSIS** modem channels/SNR/power/MAC (Inspector + Stats), **WAN latency/jitter/packet loss**, **DNS timing**, **ISP Speedtest** (with optional Speedtest Tracker API mode), **30-Day Uptime Heatmap**, and **Pi-hole / AdGuard Home** DNS stats; pair directly with **IKEA DIRIGERA** (`:8443`), **Philips Hue Bridge** (CLIP API v2 + Link-button pairing), **Athom Homey Pro** (`homey_client.py`), & **Home Assistant**; probe **HTTP/HTTPS/TLS certs** and **NUT UPS (`:3493`)**; scrape **Linux (`:9100`)**, **Windows Server (SSH `Get-Counter` / `:9182`)**, **PrusaLink**, and **TrueNAS SCALE**; and toggle/reorganize **📊 Stats** cards via **Enable Integration** switches and drag-and-drop.
- **IPAM, Diagnostics & MAC Lookup**: Visual `/24` **Multi-Subnet / VLAN IPAM Grid** with conflict detection, dedicated **`📡 Zigbee` & Matter** inventory tab, live **5× ICMP ping / 26-port TCP scan / reverse DNS / Traceroute / LAN Speed Test / Docker Stack Discovery** drawer, **Baseline Drift Diff**, and automatic cached **MACLookup.app API v2** enrichment with offline OUI fallback.
- **Hardware Media, Alerts, Backups & Security**: Upload **Hardware Device Photos** (1200px JPEG resize + full-screen lightbox) and **Custom Device Icons** (64×64 PNG resize & SVG sanitization) plus **63+ Built-In Brand SVG Icons** (including Google Cloud / GCP, Microsoft Azure, AWS, Cloudflare, Tailscale, PostgreSQL, Syncro, Datto, Ansible, Genexis, Inteno, AirLink, Nokia, MikroTik, HPE Aruba, OPNsense, Linksys, Home Assistant, Pi-hole, AdGuard, Shelly, QNAP, Sonos, NVIDIA, Zyxel, TrueNAS, Homey, Lenovo, Xbox, Steam, HP, Dell, Cisco, LG, ASUS, TP-Link, UniFi, NETGEAR, Fortinet, Huawei, ZTE, Sagemcom, Proxmox, Synology, Raspberry Pi, Google, Apple, Intel, Windows, Android, Linux, Dyson, Roborock, Bosch/BSH, Tuya, Nanoleaf, Philips Hue, IKEA, Samsung, Sony, PlayStation, Nintendo, Prusa, DNA) with automatic vendor-to-icon mapping during onboarding; **Visual 10" Homelab & 19" Standard Rack Elevation Designer (`4U`–`42U`)**, **Docker / Kubernetes / TrueNAS SCALE Apps** live discovery, **Nokia NSP RESTCONF & SR Linux Switch API**, **Scheduled Wake-on-LAN & Power Groups**, **iPerf3 & Mesh Latency Matrix**, **Unified Expiry & Warranty Calendar**, and **Mobile PWA + Touch Pinch-to-Zoom**; configure **Discord / Telegram / Home Assistant / Generic** webhook alerts (including **Golden Baseline Drift**); manage up to 10 automatic/manual **Topology Backups** (with per-snapshot **Download**, **Import JSON**, and **Scheduled Auto-Backup** in Settings) & **Google Drive OAuth2 Cloud Backups** (with 1-click Google Sign-In & setup guide); export **SVG**, **2× PNG**, **JSON**, **CSV**, **Markdown**, **Cable Labels**, and **Health Reports**; browse & launch discovered services per device via the **🧩 Services** tab; automate via **External REST API v1 (`/api/v1/*`, `/metrics`, `/api/docs`)** with **Static API Keys**; and lock admin edits behind a salted **PBKDF2-SHA256 PIN**.

---

## Quick Start

### 1. Docker / Linux (Recommended)

> Runs with `network_mode: host` and `NET_RAW` capability so ICMP ping sweeps and kernel ARP (`ip neigh`) see real LAN MAC addresses on your subnet.

1. Start the container (no `.env` file required — everything is configured live via the built-in Setup Wizard and **⚙️ Settings**):
   ```bash
   docker compose up -d --build
   ```
2. Open **http://localhost:8765/** (or your Docker host's LAN IP on port `8765`). Persistent state (`topology.json`, `settings.json`, `history.json`, `mac-cache.json`, `backups/`, `images/`) is stored in `./data` mounted at `/data`.
3. *(Optional for power users)* Environment variables / `.env` (see [`.env.example`](.env.example)) are still supported if you prefer seeding credentials or referencing `${ENV:VAR}` secrets via the External Secrets Bridge.

### 2. Native Linux (`.deb` / `.rpm` / `systemd`), Kubernetes Helm & Windows `.exe`

- **Debian / Ubuntu / Raspberry Pi (`.deb`)**, **RHEL / Rocky / Fedora (`.rpm`)**, **Kubernetes Helm Chart (`.tgz`)**, **WinGet (`winget install stsfin.LANNOC`)**, and **Windows Standalone Installer (`LAN-NOC-Setup-X.Y.Z.exe`)** are published on [GitHub Releases](https://github.com/stsfin/lannoc/releases/latest).
- Or install manually via `systemd`:

1. Copy all application files to `/opt/lannoc`:
   ```bash
   sudo mkdir -p /opt/lannoc
   sudo cp *.py *.html *.js *.css demo-topology.json manifest.json /opt/lannoc/
   sudo cp deploy/linux/lannoc.service /etc/systemd/system/lannoc.service
   sudo systemctl daemon-reload
   sudo systemctl enable --now lannoc
   ```
2. Check status with `sudo systemctl status lannoc`.

### 3. Windows (Standalone Installer or WinGet)

Install via **`winget install stsfin.LANNOC`** or download and run the latest **`LAN-NOC-Setup-X.Y.Z.exe`** from [GitHub Releases](https://github.com/stsfin/lannoc/releases/latest) — no Python, Docker, or PowerShell setup required:

1. Run `LAN-NOC-Setup-X.Y.Z.exe` and launch **LAN NOC** from the Start Menu or Desktop shortcut.
2. Runs the full `serve_map.py` backend locally with a Windows System Tray icon (supporting WebView2 or Chrome/Edge App-Mode), silent background scans, and zero-config bundled **SQLite (WAL)** Business Mode.
3. All persistent data (`topology.json`, `settings.json`, `backups/`, `images/`) is stored cleanly under `%LOCALAPPDATA%\LAN NOC\data`.

---

## Project Architecture

### Core Application Files

| File | Purpose |
| :--- | :--- |
| [`network-map.html`](network-map.html) | Main single-page UI, canvas SVG renderer, Inspector, Table, Live Stats, IPAM, and Settings views; exposes `window.LanMapApp`. |
| [`lannoc-extras.css`](lannoc-extras.css) | Theme-aware styles (`Charcoal` / `Navy` / `Light`) for the 2-tier topbar & dropdown menus, bottom-left dock, lenses, minimap, wallboard, patch panels, charts, IPAM grid, lightbox, merge modals, and settings cards. |
| [`lannoc-viz.js`](lannoc-viz.js) | `window.LanMapViz` — Overlay lenses, Trace-to-WAN, Blast Radius, cable routing, compact cards, animated flow, minimap, wallboard, patch panel, and 2× PNG export. |
| [`lannoc-live.js`](lannoc-live.js) | `window.LanMapLive` — Live telemetry SSE/polling HUD, Live Stats charts, RSSI sparklines, service probes, webhook alerts, MACLookup UI, and backup snapshots. |
| [`lannoc-pro.js`](lannoc-pro.js) | `window.LanMapPro` — IPAM grid, Ping/Port/DNS diagnostics, WAN latency chart, ASUS DHCP/port-forward badges, node metrics, Admin PIN fetch wrapper, CSV/MD export. |
| [`lannoc-media.js`](lannoc-media.js) | `window.LanMapMedia` — Hardware photo upload/lightbox, 35-step Undo/Redo, box multi-select & align, floorplan overlay, docked camera bookmarks + `Only Room` isolation, and auto-layout. |
| [`lannoc-dirigera.js`](lannoc-dirigera.js) | `window.LanMapDirigera` — IKEA DIRIGERA OAuth2 PKCE button pairing, Zigbee/Matter sub-device & battery badges, room Inspector list, and `Hide Zigbee` toggle. |
| [`lannoc-hue.js`](lannoc-hue.js) | `window.LanMapHue` — Philips Hue Bridge discovery, Link-button pairing UI, CLIP v2 sync, and Settings card management. |
| [`lannoc-i18n.js`](lannoc-i18n.js) | `window.LanMapI18n` — Modular i18n engine (`registerLang()`, DOM/title/placeholder translator, `translateMsg` backend message mapper, and localized 12h/24h clock & EU/US date formatters). |
| `lannoc-i18n-*.js` (**31 standalone packs**) | Modular 100%-parity language packs (`en`, `fi`, `sv`, `de`, `fr`, `es`, `pt`, `it`, `nl`, `da`, `nb`, `is`, `pl`, `cs`, `sk`, `sl`, `hu`, `et`, `lv`, `lt`, `el`, `bg`, `uk`, `sr`, `sq`, `ga`, `mt`, `hi`, `th`, `ko`, `ja` — `2,200+` `ui.*` + `79` `ids.*` keys). |
| `lannoc-ansible.js`, `lannoc_ansible.py`, `lannoc-rmm.js`, `rmm_client.py` | Full Ansible Automation Suite (Dynamic Inventory, Ad-Hoc SSH actions, YAML Playbook Runner, Semaphore/AWX bridge) and Syncro MSP / Datto RMM API v2 monitoring. |
| `lannoc-azure.js`, `azure_client.py`, `lannoc-gcp.js`, `gcp_client.py`, `lannoc-fiber.js`, `fiber_ont_client.py` | Microsoft Azure & Google Cloud Platform (GCP) Hybrid Cloud (VNets/VPCs, CIDR overlap, VPN/ExpressRoute, VMs, Arc/GKE) and Fiber ONT / Cellular / Finnish ISP modems / standalone Zyxel Local ZyOS DAL (`EE3110`/`EE4600`). |
| `lannoc-infra.js`, `lannoc_ops_features.py`, `lannoc-business.js`, `pg_client.py`, `business_mode.py`, `lannoc-security.js`, `lannoc_ops_features.py`, `lannoc_git_backup.py`, `lannoc_ops_features.py` | AWS (SigV4), Cloudflare Tunnels/DNS, Public IP/ASN, Smart Plug Power-Cycle, QR Stickers, Business Mode (zero-dep PostgreSQL v3 wire client, RBAC, Sessions, Audit Log, TOTP 2FA, Private Login Gate), OIDC/SSO PKCE (Google/Entra/Authentik/Authelia/Keycloak), Multi-User Presence & SSE Sync, Tailscale/Headscale/NetBird VPN Mesh, Digest Preview, Git-Backed Topology & Switch Config History (with Diff & Restore), and Docker/Proxmox Quick-Actions. |
| `lannoc-noc-plus.js`, `lannoc_noc_features.py`, `lannoc_core_features.py`, `lannoc_vendor_clients.py` | Extended NOC Suite (`Ctrl+K` Command Palette, Deep/Slow 1–65,535 Port Scanner, Latency Sparklines, Rogue MAC Watchdog, SNMP Bandwidth, Maintenance Windows, Uptime/Incidents, UPS/APC `kirbah/apc-ups`, Proxmox VE, Config Backups/Diffs + Scheduled Drift Alerts, UDP Syslog/SNMP Trap Receiver, Path Tracer & Power Tree, DHCP/DNS Explorer, Firmware/EOL Tracker, Saved Views/Kiosk, Guest Links, Custom Theme Color Editor, Custom UI String Overrides) and TP-Link / Netgear / Linksys / Fortinet / ZTE Goform / Huawei / HomeKit HAP API probes. |
| [`lannoc-onboarding.js`](lannoc-onboarding.js) | `window.LanMapOnboarding` — First-run setup wizard (EN/FI/SV/DE, theme, Demo Mode switcher, live subnet scan with progress bar, or blank map). |
| [`lannoc-ha.js`](lannoc-ha.js) | `window.LanMapHA` — Home Assistant Nedis thermostat sync UI, climate Inspector readouts, and Matter / Thread mDNS discovery. |
| [`lannoc-rack.js`](lannoc-rack.js) | `window.LanMapRack` — Full Rack & Switch Port Elevation tab (`🗄 Rack`) with speed/PoE port LEDs and click-to-jump. |
| [`lannoc-merge.js`](lannoc-merge.js) | `window.LanMapMerge` — Smart similar-name duplicate detector, merge suggestion popup, manual merge selector, and reversible unmerge snapshots. |
| [`lannoc-flyby.js`](lannoc-flyby.js) | `window.LanMapFlyby` — SGI IRIX `fsn`-style zero-dependency WebGL 3D flyby mode with room pedestals, 3D device towers, flying packets, and free-flight controls. |
| [`lannoc-replay.js`](lannoc-replay.js) | `window.LanMapReplay` — 24h time-lapse history replay scrubber reconstructing past online/offline node states from `history.json`. |
| [`manifest.json`](manifest.json) | Installable Progressive Web App (PWA) manifest for desktop and mobile companion use. |
| [`serve_map.py`](serve_map.py) | Linux / Docker HTTP daemon (`ThreadingHTTPServer`) with quick-scan, auto-scan/auto-backup scheduler, ASUS sync/SSE, DIRIGERA sync, static asset allowlist, and API router. |
| [`asus_client.py`](asus_client.py) | Thread-safe ASUSWRT `/login.cgi` & `/appGet.cgi` HTTP client (AiMesh clients, RSSI, WAN/Wi-Fi/CPU/RAM/temps telemetry, DHCP reservations, port forwards). |
| [`sagemcom_client.py`](sagemcom_client.py) | Zero-dependency Sagemcom F-3896 `/ws` JSON-RPC client (DOCSIS downstream/upstream channels, SNR, power levels, MAC & uptime). |
| [`snmp_client.py`](snmp_client.py) | Zero-dependency SNMPv1/v2c BER/UDP client (`GET` / `WALK`) for MIB-II / `IF-MIB` health and custom per-device OID queries. |
| [`ilo_client.py`](ilo_client.py) | Zero-dependency HPE iLO 4/5/6 Redfish RESTful API client (model, firmware, health, CPU/RAM, thermal sensors, fans, power draw). |
| [`swos_client.py`](swos_client.py) | Zero-dependency MikroTik SwOS / SwOS Lite HTTP Digest client (`/sys.b`, `/link.b`) with multi-switch Switchpanel port sync. |
| [`routeros_client.py`](routeros_client.py) | Zero-dependency MikroTik RouterOS client supporting v7+ REST (`/rest/...`) and classic Binary/TLS API (`:8728`/`:8729`). |
| [`nebula_client.py`](nebula_client.py) | Zero-dependency Zyxel Nebula Open API client (`api.nebula.zyxel.com`) syncing org/site switches, gateways, and APs. |
| [`aruba_client.py`](aruba_client.py) | Zero-dependency HPE ArubaOS-Switch (AOS-S) REST API client (`/rest/v7/`) syncing switch ports, speeds, and PoE draw. |
| [`aruba_central_client.py`](aruba_central_client.py) | Zero-dependency HPE Aruba Central API client (`/monitoring/v2/aps`) with Bearer token + OAuth2 refresh support. |
| [`dirigera_client.py`](dirigera_client.py) | Thread-safe IKEA DIRIGERA `:8443` OAuth2 PKCE pairing client & `/v1/devices` Zigbee/Matter topology merger. |
| [`hue_client.py`](hue_client.py) | Zero-dependency Philips Hue Bridge discovery, pairing, and CLIP API v2 Zigbee/light/sensor sync client. |
| [`homey_client.py`](homey_client.py) | Zero-dependency Athom Homey Pro Local API client syncing smart-home devices, zones, and reachability. |
| [`ha_client.py`](ha_client.py) | Zero-dependency Home Assistant `/api/states` Nedis thermostat client & passive UDP `5353` Matter/Thread mDNS browser. |
| [`lannoc_services.py`](lannoc_services.py) | Snapshot `BackupManager`, persistent `HistoryStore`, parallel `probe_topology_services`, cooldown `AlertDispatcher`, and cached `MacLookupClient`. |
| [`lannoc_ops.py`](lannoc_ops.py) | `AuthManager` (PBKDF2-SHA256 PINs), `ImageStore`, IPv4 ping/port/DNS diagnostics, `WanLatencyMonitor`, and `:9100` / PrusaLink / TrueNAS metric probes. |
| [`Dockerfile`](Dockerfile), [`docker-compose.yml`](docker-compose.yml), [`lannoc.service`](deploy/linux/lannoc.service) | Container build, host-network Compose definition, and optional Linux systemd unit. |

### Runtime Data & Persistence (`/data` in Docker)

All mutable files live in `DATA_DIR` (`/data` inside Docker via `./data:/data`) and are excluded from Docker image builds by [`.dockerignore`](.dockerignore):

- `topology.json` — Mapped devices, links, custom icons, coordinates, switch port assignments, reversible `mergedNodes` snapshots/`dismissedMergePairs`, and floorplan metadata (seeded from `topology.seed.json` on first Docker boot).
- `settings.json` — Saved ASUS & IKEA DIRIGERA host/token credentials, scan/live intervals, alert webhooks, MACLookup toggle/key, integration tokens (SNMP, iLO, SwOS, RouterOS, Nebula, Aruba, Sagemcom), `uiPreferences` (Default View, Theme, Language), and PBKDF2 PIN hash (`0600` permissions on POSIX).
- `history.json` — Rolling event log (max `250` events) and per-device Wi-Fi RSSI trends (max `48` samples per node).
- `mac-cache.json` — Persistent exact-MAC + IEEE prefix cache for MACLookup.app responses.
- `backups/` — Up to `10` automatic and manual `topology-v{N}-{timestamp}.json` snapshots.
- `images/` — Uploaded device hardware photos and floorplan images served via `/api/images/<filename>`.

---

## HTTP API Reference

### Read Endpoints (`GET`)

| Endpoint | Description |
| :--- | :--- |
| `/`, `/network-map.html` | Serves the web UI (static files restricted strictly to `STATIC_ASSET_ALLOWLIST`). |
| `/api/ping` | Server health, platform, active capabilities, ASUS status, and unmapped MAC count. |
| `/api/topology`, `/topology.json` | Returns current `topology.json` JSON. |
| `/topology-data.js` | Returns `window.TOPOLOGY_DATA = ...;` JavaScript wrapper. |
| `/api/settings` | Returns sanitized runtime settings (`hasPassword`, `hasWebhookUrl`, `hasApiKey`, `pinEnabled`, etc. — **never** plaintext secrets). |
| `/api/new-devices` | Unmapped MAC addresses discovered since the last scan/save. |
| `/api/asus-status` | ASUS configuration and last sync metadata. |
| `/api/asus-live` | Latest cached (`1.5s`) ASUS throughput, per-core CPU, RAM, uptime, and telemetry history. |
| `/api/asus-stream` | Server-Sent Events (`text/event-stream`) pushing live ASUS stats every `livePollSeconds` (Linux/Docker). |
| `/api/dirigera/status` | IKEA DIRIGERA pairing, connection, and cached synced device counts. |
| `/api/ha/status` | Home Assistant connection status and synced climate device counts. |
| `/api/export-bundle` | Exports portable `.zip` bundle (`topology.json`, `images/`, `mac-cache.json`, `history.json`, `manifest.json`) (`PIN` when locked). |
| `/api/history` | Rolling device/network events, per-node RSSI history, and recent telemetry samples. |
| `/api/wan-latency` | Gateway (`gwIp`), `1.1.1.1`, jitter, packet loss, and DNS resolution latency (`?refresh=true` forces immediate sample). |
| `/api/mac-lookup?mac=...` | Looks up a validated MAC or prefix via cache / `api.maclookup.app/v2` (`&refresh=true` bypasses cache). |
| `/api/backups` | Lists available snapshot files newest first with version, timestamp, size, and counts. |
| `/api/backups/download?name=...` | Downloads a validated `.json` backup snapshot (`PIN` when locked). |
| `/api/images/<filename>` | Serves validated device/floorplan image files from `DATA_DIR/images`. |
| `/api/auth/status` | Checks current `X-LanMap-Token` against Admin PIN & read-only settings. |

### Action Endpoints (`POST`)

> Routes marked **`PIN`** require a valid `X-LanMap-Token` header (`401` if missing/invalid) whenever an Admin PIN is configured.

| Endpoint | PIN | Description |
| :--- | :---: | :--- |
| `/api/quick-scan` | `PIN` | Parallel ICMP + ARP/neighbor scan, MACLookup new-MAC enrichment, ASUS sync, history/alerts, and service probes. |
| `/api/asus-sync` | `PIN` | On-demand full ASUS GT-AX6000 / AiMesh roaming, RSSI, DHCP, and port-forward sync. |
| `/api/asus-test` | `PIN` | Tests ASUS router login & basic telemetry against submitted or saved credentials. |
| `/api/dirigera/pair/start` | `PIN` | Starts OAuth2 PKCE pairing against an IKEA DIRIGERA hub (`https://<host>:8443/v1/oauth/authorize`). |
| `/api/dirigera/pair/complete` | `PIN` | Exchanges PKCE code after physical hub button press and stores the Bearer token in `settings.json`. |
| `/api/dirigera/test` | `PIN` | Tests DIRIGERA `/v1/devices` reachability with submitted or saved token. |
| `/api/dirigera/sync` | `PIN` | Pulls Zigbee/Matter devices, state summaries, and battery levels into `topology.json`. |
| `/api/dirigera/clear-nodes` | `PIN` | Removes synced `dirigeraId` child nodes & links from the map while keeping hub summary metadata. |
| `/api/ha/test` | `PIN` | Tests Home Assistant `/api/config` & `/api/states` reachability. |
| `/api/ha/sync` | `PIN` | Syncs Home Assistant `climate.*` thermostats & battery levels into `topology.json`. |
| `/api/ha/clear-nodes` | `PIN` | Removes synced `haEntityId` thermostat nodes & links from the map. |
| `/api/ha/mdns-discover` | `PIN` | Runs passive UDP `224.0.0.251:5353` mDNS scan for `_matter._tcp` & `_meshcop._udp`. |
| `/api/sagemcom/test` / `sync` | `PIN` | Tests Sagemcom F-3896 `/ws` login or syncs DOCSIS channels, SNR, power & MAC onto the modem node. |
| `/api/snmp/test` / `sync` | `PIN` | Tests a custom/standard SNMP OID query or polls all configured SNMP devices into `topology.json`. |
| `/api/ilo/test` / `sync` | `PIN` | Tests HPE iLO Redfish `/redfish/v1/` or syncs server health/thermals/power onto the host node. |
| `/api/swos/test` / `sync` | `PIN` | Tests MikroTik SwOS HTTP Digest or syncs all configured SwOS switches & Switchpanel ports. |
| `/api/routeros/test` / `sync` | `PIN` | Tests MikroTik RouterOS REST/Binary API or syncs all configured RouterOS devices. |
| `/api/nebula/test` / `sync` | `PIN` | Tests Zyxel Nebula Open API or syncs org/site devices onto matching topology nodes. |
| `/api/aruba/test` / `sync` | `PIN` | Tests HPE ArubaOS-Switch REST API or syncs all configured Aruba switches & ports. |
| `/api/aruba-central/test` / `sync` | `PIN` | Tests HPE Aruba Central API or syncs Access Points (`/monitoring/v2/aps`) onto matching nodes. |
| `/api/import-bundle` | `PIN` | Restores `topology.json` and `images/` from an exported `.zip` bundle (creating a pre-import backup first). |
| `/api/service-check` | `PIN` | Probes open HTTP/HTTPS/TCP services (`8123`, `32400`, `80`, `443`, `8443`, `9100`, `22`, `3389`) on online nodes. |
| `/api/node-metrics` | `PIN` | Scrapes Prometheus Node Exporter (`:9100`) + configured PrusaLink / TrueNAS endpoints. |
| `/api/diagnostics` | `PIN` | Runs IPv4 5× ICMP ping, 26-port TCP scan, or reverse DNS. |
| `/api/mac-enrich` | `PIN` | Batch-enriches all topology nodes (or `{ nodeId, force }`) via cached MACLookup.app v2 without overwriting curated vendors. |
| `/api/save-topology` | `PIN` | Saves edited topology JSON, bumps `meta.version`, and creates a backup snapshot. |
| `/api/settings` | `PIN` | Saves partial runtime settings atomically (`0600` on POSIX). |
| `/api/backups` | `PIN` | Creates a manual snapshot in `backups/`. |
| `/api/backups/restore` | `PIN` | Backs up current topology, validates filename regex, restores chosen snapshot, and bumps version. |
| `/api/alerts/test` | `PIN` | Dispatches a test alert to the configured Discord/Telegram/Home Assistant/Generic webhook. |
| `/api/mac-cache/clear` | `PIN` | Clears persistent `mac-cache.json`. |
| `/api/images` | `PIN` | Validates magic bytes / sanitizes SVG and stores uploaded image up to 2 MB. |
| `/api/images/delete` | `PIN` | Validates filename and removes image from `DATA_DIR/images`. |
| `/api/wol` | `PIN` | Sends 102-byte Wake-on-LAN UDP magic packet on port 9 for a node or MAC. |
| `/api/auth/unlock` | | Verifies PIN against PBKDF2-SHA256 hash and issues a 24-hour session token. |
| `/api/auth/lock` | | Revokes the active session token. |
| `/api/auth/set-pin` | `current/token` | Sets, rotates, or clears the Admin PIN (requires current PIN or valid token when already set). |

---

## Security Model

- **Remote Desktop on macOS**: macOS only lets the agent see the screen and control the mouse after someone at the Mac turns on *Screen Recording* and *Accessibility* for `lannoc-agent` (System Settings → Privacy & Security). The Remote Desktop window shows the technician these steps and continues by itself once they are done. The agent is not signed by Apple, so macOS may ask again after an agent update; organisations can pre-approve Accessibility with their own MDM privacy profile (PPPC) or sign their own fork of the agent.
- **Zero Secrets Returned to Browser**: Passwords, ASUS/DIRIGERA tokens, webhook URLs, bearer/bot tokens, PrusaLink/TrueNAS keys, legacy MACLookup API keys, and PIN hashes are stored only server-side in `settings.json` (`chmod 0600` in Docker). `GET /api/settings` returns only boolean flags (`hasPassword`, `hasToken`, `hasApiKey`, `pinEnabled`) and masked webhook hosts.
- **Static File Allowlist**: Unknown paths under `/` (such as `/settings.json`, `/.env`, `/*.py`, `/*.ps1`, `/backups/*`) return HTTP `404` and symlink traversal is rejected.
- **Admin PIN & First-Run Setup Lock**: First boot generates a one-time setup token (`setup-token.txt`) and locks the server until an Admin PIN is configured (minimum 6 characters on releases, 4 on `dev`), hashed with 200,000-iteration salted PBKDF2-SHA256 (`hmac.compare_digest` constant-time verify). All mutating, scan, and RMM routes require the Admin PIN or API key (`401`), and *Require login* guards both `GET` and `POST` requests.
- **Safe Media Uploads**: Custom icons (`64×64` PNG or sanitized SVG `<= 64 KB`) and hardware/floorplan images are validated with strict filenames, magic-byte header checks, and `<script>` / `on*` / `javascript:` stripping.

---

## Keyboard Shortcuts

| Shortcut | Action |
| :--- | :--- |
| `Ctrl + Z` | Undo last topology/edit/layout change |
| `Ctrl + Y` / `Ctrl + Shift + Z` | Redo undone change |
| `Shift + Drag` | Box marquee multi-select nodes on canvas |
| `W` | Toggle Wallboard / Kiosk full-screen mode (or open directly via `#wallboard` / `?wallboard=1`) |
| `F` | Launch SGI IRIX `fsn`-style WebGL 3D Flyby mode (or open directly via `#flyby`) |
| `Esc` | Cancel connect mode, close toolbar dropdowns / modals / lightbox, or exit Wallboard |

---

## License

MIT License. All trademarks, logos, and brand names are the property of their respective owners.
