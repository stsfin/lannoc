# Features List — LAN NOC

All features listed below are implemented across [`network-map.html`](network-map.html), [`serve_map.py`](serve_map.py), [`serve-map.ps1`](serve-map.ps1), and supporting modules.

---

## 1. Topology Mapping, Discovery & Editing

- **Interactive Canvas Editor**: Drag nodes with 10px grid snapping, zoom/pan with mouse wheel or floating `+` / `−` buttons, `Fit View`, clean **2-tier non-scrolling topbar** (`Sync ▾`, `Edit ▾`, `View ▾`, `Export ▾` dropdown menus + context-sensitive filter sub-bar), Search (`IP`, `MAC`, `vendor`, `name`, `notes`, `online`/`offline`), Room filter with **`🎯 Only Room` isolation mode** (hides all other rooms instead of just dimming), Category filter, Online/Offline status filter, `Hide Wi-Fi/Unconfirmed` links toggle, and `Hide Zigbee` smart-home sub-device toggle.
- **Smart Device Merge & Unmerge**: Automatically detects close/similar device names (e.g., randomized-MAC phone duplicates) with a **"Do you want to merge these devices?"** comparison popup (`⇄ Swap Primary`, `🔀 Merge`, `✕ Ignore`), plus a **🔀 Device Merging & Duplicates** Settings card and Inspector box supporting manual merge and full reversible **`↩ Unmerge`**.
- **Fast Quick-Scan Discovery**: Parallel ICMP ping sweep + ARP / `ip neigh` table inspection (with dual-NIC multi-MAC merging and numerical IP sorting) plus a floating **🆕 New Unmapped Devices** tray showing hostname, vendor, `[country]`, MAC, IP, and one-click **＋ Add to Map**.
- **Interactive Wiring**: Click-to-connect mode, connection type selector (`1GbE Ethernet`, `PoE`, `2.5GbE`, `10GbE Copper / DAC`, `10G Optical / SFP+`, `Mesh Backhaul`, `VM / Virtual Bridge`, `Wi-Fi`, `Zigbee / Matter`, `WAN`, `Inferred`), and one-click **🔀 Insert Unmanaged Switch Here** splitting any link cleanly.
- **Undo / Redo (`Ctrl+Z` / `Ctrl+Y` / `Ctrl+Shift+Z`)**: 35-step in-memory snapshot stack covering node moves, edits, deletions, connections, photo changes, and auto-layout runs.
- **Box Multi-Select & Align Tools**: Toggle **⬚ Select** or hold `Shift + Drag` to marquee-select multiple devices, drag them together as a group, and align left/top or distribute horizontally/vertically via the floating `#multi-select-bar`.
- **Saved Camera Bookmarks, Non-Overlapping Legend & Auto-Layout**: Docked bottom-left view pills (`Full Map`, `Rack / 10G Lab`, `Office`, `Living Room`, **`🎯 Only Room` toggle**, plus user-saved custom views in `localStorage`) stacked cleanly above a collapsible Legend (`Legend ▾`), and one-click **Hierarchy Tree** / **Room Grid** auto-arrangement.
- **Inventory Table View (`Inventory Table` tab)**: Sortable tabular inventory with device icons, room, IP(s), MAC, uplink & Wi-Fi RSSI badge, Online/Offline pill, clickable service URLs, and clickable `📷` hardware photo lightbox triggers.

- **Sagemcom F-3896 Cable Modem Integration (`sagemcom_client.py`)**: Zero-dependency Sagemcom `/ws` JSON-RPC client (SHA-512 / MD5 challenge-response login) pulling DOCSIS downstream/upstream channels, SNR (dB), power levels (dBmV), uncorrectables, firmware, and uptime onto the modem node and Inspector.
- **UniFi Controller / TP-Link Omada / AVM Fritz!Box Router Adapters**: Extended `#set-router-type` and `fetch_alt_router_test()` in `lanmap_ops.py` alongside MikroTik & OPNsense/pfSense (including UniFi OS `/api/auth/login` + legacy `/api/login` client & PoE draw test).
- **Live Bandwidth Badges & Sparklines on Links**: Renders inline `↓ RX / ↑ TX Mbps` throughput badges and mini 28×10px SVG sparklines on WAN, modem, and host metric links in `network-map.html` via `LanMapLive.getLinkThroughput`.
- **Philips Hue Bridge Integration (`hue_client.py` + `lanmap-hue.js`)**: Zero-dependency local integration with Philips Hue Bridge discovery (`discovery.meethue.com` + SSDP fallback), physical Link-button pairing (`POST /api`), CLIP API v2 device/room/light/connectivity/battery sync, Zigbee Sub-Map & Battery Lens support, and Settings card (`Discover`, `Pair`, `Save`, `Test`, `Sync`, `Remove Synced Sub-Devices`).
- **EN / FI / SV / DE Language Switcher (in ⚙️ Settings)**: Translates main tabs, toolbar menus, filter dropdowns, View menu options, table headers, modals, HUDs, badges, and inspector titles across English, Finnish (`Suomi`), Swedish (`Svenska`), and German (`Deutsch`).
- **First-Run Onboarding Wizard & Demo Mode (`lanmap-onboarding.js`)**: Guided initial setup with language/theme selection, detected subnet preview, **Load Example Network (Demo)**, **Scan My Network Now** (with animated progress bar & OS-tools fallback), or **Start With Blank Map**, plus a persistent topbar **Demo Mode** switcher pill.
- **SNMPv1/v2c Health & Custom Per-Device OID Queries (`snmp_client.py`)**: Zero-dependency BER/UDP SNMP poller fetching `sysName`, `sysDescr`, `sysUpTime`, and `IF-MIB` interface up/total counts, plus a **Settings → 📡 SNMP Health & Custom Queries** builder to add, test, and poll custom OIDs per device (e.g., MikroTik temperatures, switch counters, NAS stats) with live results shown in the Device Inspector.
- **HP iLO RESTful API / Redfish Integration (`ilo_client.py`)**: Zero-dependency HPE iLO 4 / iLO 5 / iLO 6 Redfish client (`/redfish/v1/`) pulling server model, iLO firmware, power state, health, CPU/RAM summary, inlet/max temperatures, fan count, and power draw (W) into Settings test/sync and the Device Inspector.
- **Dedicated Zigbee & Matter Tab (`📡 Zigbee`)**: Lists all Zigbee and Matter devices (`DIRIGERA`, `Hue`, `Home Assistant`) with protocol/hub, room, online/offline status, battery percentage, state/LQI info, and one-click `Inspect` jump to the map.
- **Default View, Save View as Default & Restore Layout**: **`↺ Default View`** restores your saved pan/zoom (plus pre-arrange node positions & floorplan visibility after **Auto-Layout** or **Arrange Rooms + Fit Floorplan**), **`📌 Save View as Default`** saves your custom default with overwrite confirmation and Admin PIN lock protection, and **Hierarchy Tree** auto-layout adapts cleanly between 21:9 ultrawide and 16:9 screens while excluding hidden Zigbee/Matter nodes from both `Fit View` and the **Minimap**.
- **Backup Snapshot Download, Inline JSON Import & Speedtest Tracker Toggle**: Download individual backup snapshots directly from **Settings → Topology Backups** (`GET /api/backups/download`), import `.json` topologies from the same box, and optionally route the Stats **Run Speedtest** button (download + upload) through your **Speedtest Tracker** API.
- **MikroTik SwOS Multi-Switch Integration (`swos_client.py`)**: Zero-dependency HTTP Digest client (`/sys.b` & `/link.b`) supporting multiple SwOS / SwOS Lite switches (CSS326, CRS3xx, RB260GS) with **+ Add Switch**, per-switch Test/Sync, board/version/temperature telemetry, and live port states/speeds rendered directly in the **Switch Patch Panel**.
- **MikroTik RouterOS Integration (`routeros_client.py`)**: Multi-device RouterOS support via both **v7+ REST API** (`/rest/...`) and **classic Binary/TLS API** (`:8728`/`:8729`) pulling identity, board, version, uptime, CPU/RAM, and interface states into the Inspector and Switchpanel.
- **Zyxel Nebula Open API (`nebula_client.py`)**: Connects to `api.nebula.zyxel.com` via `X-ZyxelNebula-APIKey` and Organization/Site IDs to sync Nebula-managed switches, gateways, and APs onto matching topology nodes.
- **HPE ArubaOS-Switch & Aruba Central (`aruba_client.py`, `aruba_central_client.py`)**: Multi-switch **AOS-S REST API** (`/rest/v7/login-sessions`, `/ports`, `/poe/ports`) with live Switchpanel port/PoE rendering, plus **Aruba Central REST API** (`/monitoring/v2/aps`, Bearer token + OAuth2 refresh) for Access Point firmware, site/group, CPU, and client counts.
- **Server-Persisted UI Preferences (`uiPreferences`)**: Saves **Default View**, color theme, and language into `/data/settings.json` alongside integration credentials so preferences survive Docker container updates and work across browsers.

---

## 2. Visualization & Map Lenses

- **3 Color Themes**: **🌑 Dark (Charcoal)** (default), **🌌 Dark (Navy)**, and **☀️ Light**, applied seamlessly across the canvas, overlays, tables, charts, and exported SVGs.
- **Room Zone Clustering (`🏠 Zones`)**: Proximity-grouped translucent room bounding boxes around co-located devices.
- **Overlay Lenses (`#viz-lens`)**:
  - **Normal**: Category-colored node cards and link types.
  - **📶 Wi-Fi Heatmap**: Dims wired infrastructure and highlights wireless clients and links scaled by live RSSI (`Excellent` / `Good` / `Weak`).
  - **⚡ Speed Tiers**: Highlights high-speed backbones (`10GbE`/`DAC`, `2.5GbE`, mesh backhaul, Wi-Fi) to expose link bottlenecks.
- **Path & Impact Analysis**:
  - **🧭 Trace to WAN**: Highlights the shortest hop-by-hop uplink path from any device to the router and WAN.
  - **💥 Blast Radius**: Highlights every downstream device that loses connectivity if a selected switch or AP goes down.
- **Cable Routing Styles (`#viz-route`)**: Switch between **Curved (Bezier)**, **90° Ortho**, and **Straight** link paths.
- **Compact Card Mode (`#btn-compact`)**: Condensed `138×34` device cards for zoomed-out whole-house views.
- **Animated Link Flow (`#btn-anim-flow`)**: Subtle moving traffic pulses along active links dynamically scaled to live ASUS WAN throughput.
- **Corner Minimap (`#btn-minimap`)**: Live miniature overview with a draggable viewport rectangle for rapid panning.
- **Wallboard / Kiosk Mode (`#btn-wallboard` / `W` / `#wallboard`)**: Hides toolbars and inspector panels to turn the map into a clean full-screen wall display with an online/offline & WAN status strip. Open directly via `#wallboard` or `?wallboard=1` (e.g. `http://host:8765/#wallboard`).
- **SGI IRIX `fsn`-Style WebGL 3D Flyby (`#btn-flyby-3d` / `F` / `#flyby`)**: Zero-dependency WebGL 3D flythrough rendering rooms as glowing pedestals, devices as height/color-coded 3D towers, and links as elevated beams with animated packets — supports autopilot orbit, `WASD`/mouse free-flight, and click-to-focus.
- **Visual Switch Patch-Panel View**: Selecting any managed or unmanaged switch renders a front-panel port strip (`Port 1..N`) color-coded by connected link speed/PoE with tooltips and interactive physical port assignment (`srcPort` / `dstPort`).
- **Floorplan Background Overlay**: Upload a house floorplan (PNG, JPG, WebP, or sanitized SVG) behind the topology with show/hide, opacity slider, scale, and X/Y offset controls in Settings.

---

## 3. Real-Time Telemetry, IPAM & Diagnostics

- **Live ASUS GT-AX6000 / AiMesh Integration** *(Linux / Docker)*:
  - Floating **Live Telemetry HUD** (`#live-hud`) and **📊 Live Stats** tab powered by Server-Sent Events (`/api/asus-stream`) with automatic `/api/asus-live` fallback and configurable `2`–`30s` polling.
  - Multi-series SVG charts for **WAN Download / Upload Mbps**, **5 GHz / 2.4 GHz / Wired LAN traffic**, per-core CPU bars, RAM gauge, temperature readouts, and AiMesh AP client counts.
  - Automatic Wi-Fi roaming detection (`get_allclientlist` BSSID matching updates Wi-Fi parent AP links automatically) + dual-NIC wired/wireless handling.
- **ASUS Static DHCP & Port-Forwarding Security Audit**: Parses `dhcp_staticlist`, DHCP pool bounds, and `vts_rulelist` from the router to badge devices **`📌 Static`** vs **`Dynamic`** and flag WAN-exposed ports (**`🌍 Port Forwarded`**) with rule details in the Inspector.
- **WAN Latency, Jitter & Packet-Loss Monitor**: Tracks periodic gateway (`192.168.0.1`) vs. internet (`1.1.1.1`) RTT/jitter/loss and DNS lookup latency in **📊 Live Stats**.
- **Event Timeline & Per-Device RSSI Sparklines**: Persists up to 250 online/offline, AiMesh roam, unknown MAC, WAN state, and service-down events plus per-device RSSI signal trend sparklines (`history.json`).
- **IPAM Visual Subnet Grid (`🔢 IPAM` tab)**: 254-cell `.1`–`.254` subnet map showing online/offline/free/conflict/unmapped status, static DHCP pins, and ASUS DHCP pool boundaries, with one-click jump or **Add Device** at any free IP.
- **Live Device Diagnostics Drawer**: Run validated IPv4 **📶 Ping 5×** (min/avg/max/jitter/loss), **🔎 26-Port TCP Scan** (with save-to-node for Quick Access links), and **🏷 Reverse DNS** right inside any Device Inspector.
- **Homelab Service Health Probes (`🩺 Probe Services`)**: Parallel HTTP/HTTPS/TCP checks across priority ports (`8123` Home Assistant, `32400` Plex, `80`, `443`, `8443`, `9100`, `22`, `3389`), surfacing card health pills and Inspector latency rows.
- **Live Homelab Node Metrics (`📈 Node Metrics`)**: Zero-dependency Prometheus Node Exporter (`:9100`) scraper (CPU load, RAM, `/` disk %, hardware temp) plus optional **PrusaLink** print job/nozzle/bed temps and **TrueNAS SCALE** pool health (`ONLINE`/`DEGRADED`).
- **IKEA DIRIGERA Smart Home Hub Integration (`🏠 Sync IKEA`)**:
  - Zero-dependency local HTTPS (`:8443`) integration with 2-step **OAuth2 PKCE + physical hub button pairing** inside **⚙️ Settings** (or optional `DIRIGERA_HOST` / `DIRIGERA_TOKEN` env seeding).
  - Pulls paired Zigbee / Matter devices, room assignments, model/firmware, live reachability, live state summaries, and **🔋 battery percentages** (`>30%` / `16–30%` / `<=15%` card & inspector pills).
  - Syncs sub-devices as toggleable child nodes under the DIRIGERA hub with purple dashed `Zigbee / Matter` links and a toolbar **`Hide Zigbee`** filter (plus native `Zigbee / Matter` link support for manually adding per-room devices like Nedis thermostats).
- **Internet-Aware WAN & Cable Modem Status**: Checks actual public internet reachability (`1.1.1.1` / `8.8.8.8` ICMP/TCP + ASUS WAN state) so ISP/WAN and cable modem nodes only go offline when the internet connection is disconnected.

---

## 4. Device Identification, Custom Icons & Hardware Photos

- **MACLookup.app API v2 Integration (`maclookup.app`)**:
  - Toggleable on/off in **⚙️ Settings** (**ON** by default), with scan auto-enrichment toggle, configurable cache TTL (`1–365` days), optional legacy API key support, manual per-device **🔍 Lookup MAC** / **↩ Set Vendor**, batch **Enrich All Devices Now**, and interactive **Lookup Test**.
  - Persistent exact-MAC + IEEE prefix (`mac-cache.json`) caching, randomized-MAC short-circuiting, polite pacing, HTTP `429` `Retry-After` backoff, and offline `OUI_MAP` fallback.
- **Built-in Vector Icons & Custom Icon Upload**:
  - Per-device **Device Icon** selector (and Add Device picker) with 15 custom vector icons (ASUS, IKEA DIRIGERA, Switch/RJ45, Raspberry Pi, Tux, Windows, Apple, Android, Google, Prusa, 3D Printer, PlayStation, Nintendo, DNA), category emojis, and **⬆ Upload Custom Icon**.
  - Automatically resizes uploaded PNG/JPG/WebP/GIF files to `64×64` PNG and strips `<script>` / `foreignObject` / event handlers from uploaded SVGs before embedding in `topology.json`, plus a **Custom Device Icons Library** manager in Settings.
- **Upload Device Photo / Hardware Image**:
  - Upload real hardware photos from any Device Inspector (client-side resized to max `1200px` JPEG and stored under `/data/images` with offline fallback) to easily identify switches, patch panels, and IoT hardware, complete with a full-screen **Photo Lightbox** from both the Inspector and Inventory Table (`📷`).

---

## 5. Operations, Alerts, Backups & Security

- **UI-Driven Settings Tab (`⚙️ Settings`)**: Manage ASUS router host/port/HTTPS/TLS/password, live test (`/api/asus-test`), auto-scan interval, live telemetry poll rate, MACLookup config, integrations, webhooks, floorplan overlay, snapshots, custom icons, and Admin PIN live without editing files or rebuilding Docker.
- **Webhook Notifications**: Cooldown-aware alerts via **Discord**, **Telegram**, **Home Assistant**, or **Generic JSON** triggered on unknown MACs, **Critical Device (`node.critical`)** outages, WAN drops, AiMesh roaming, or service failures, with an inline **Send Test Alert** button.
- **Topology Snapshots & Scheduled Auto-Backups**: Rotates up to `10` snapshots in `/data/backups/` automatically on topology saves (and optional `24h` / `7d` schedules), with safe one-click restore (automatically backing up current state first).
- **Rich Export & Actions**: Export the map/inventory as **🖼 SVG**, **📸 2× Hi-DPI PNG**, **⬇ JSON**, **📄 CSV**, or **📝 Markdown** documentation, copy SSH/RDP commands, open Quick Access web UIs, and send **⚡ Wake-on-LAN** UDP magic packets.
- **Read-Only Viewer Mode & Admin PIN Lock**: Salted 200k-iteration `PBKDF2-SHA256` PIN in `settings.json`, `24h` `X-LanMap-Token` session auth enforcing `401` on mutating admin routes, strict `STATIC_ASSET_ALLOWLIST` blocking access to server scripts/configs/secrets, and a one-click lock/viewer toggle (`#btn-auth-lock`).

---

- **Home Assistant Nedis Thermostat & Matter mDNS Sync (`🏡 Sync Home Assistant`)**: Zero-dependency Home Assistant REST integration (`/api/states`) pulling per-room `climate.*` thermostats (current/target temperatures, HVAC state, battery) into room nodes, plus passive UDP `224.0.0.251:5353` mDNS discovery for `_matter._tcp` and `_meshcop._udp`.
- **Full Rack & Switch Port Elevation (`🗄 Rack` tab)**: Side-by-side 19"-rack chassis view across all routers, managed/unmanaged switches, and patch panels with color-coded port LEDs (`10GbE`, `2.5GbE`, `PoE`, `1GbE`, `Offline`, `Free`) and one-click map jump.
- **Critical Infrastructure Uptime (`24h / 7d`)**: Computes rolling 24-hour and 7-day uptime percentages from `history.json` for WAN, modem, router, and critical homelab servers.
- **Portable `.zip` Backup Bundle (`📦 Export Bundle` / `📥 Import Bundle`)**: One-click `.zip` export & restore bundling `topology.json`, `images/`, `mac-cache.json`, and `history.json`.
- **Multi-Room Wallboard URLs & Auto-Tour**: Launch isolated rooms via `#wallboard&room=Office` or auto-cycle through all rooms via `#wallboard&cycle=20` and the **`🔄 Auto-Tour`** strip button.
- **Wi-Fi AP Coverage Rings (`📶 AP Rings`)**: Toggleable concentric 5 GHz (`200px`) and 2.4 GHz (`340px`) coverage rings around every online router and access point.
- **Docker Container Discovery (`🐳 Discover`)**: Inspect running/stopped containers (`name`, `image`, `state`, published ports) on any server/PC/router node via `/var/run/docker.sock` or TCP `:2375` (`POST /api/docker-containers`).
- **Traceroute & LAN Speed Test**: Hop-by-hop **`🛣 Traceroute`** and HTTP throughput + `iperf3` (`:5201`) **`⚡ Speed Test`** diagnostics directly inside the Node Inspector.
- **24h Time-Lapse Replay Scrubber (`⏮ Replay`)**: Interactive timeline slider (`lanmap-replay.js`) with play/pause and speed controls (`1x`/`2x`/`5x`) reconstructing past online/offline device states from `history.json`.
- **Unknown MAC Watchlist & One-Click Approve**: Clickable `⚠ unapproved` counter in the map stats pill plus an **`UNAPPROVED DEVICE`** banner and **`✅ Approve & Trust`** button in the Inspector.
- **PWA & Mobile Companion Layout**: Installable web app manifest (`manifest.json`) and responsive `<=768px` bottom-sheet Inspector drawer.
- **Multiple Floors & Buildings**: Assign `building` and `floor` metadata per node, filter via `#filter-floor`, and visualize multi-floor rooms at distinct vertical elevations in **🛸 3D Flyby** (`lanmap-flyby.js`).
- **Multi-Subnet / VLAN Tags & Lens**: Tag nodes/links with `vlan`, highlight VLAN topology with the **`🏷 VLANs`** lens (`#viz-lens`), and switch across auto-detected `/24` subnets in **🔢 IPAM**.
- **Interactive Floorplan Walls & Wall-Attenuated AP Rings**: Draw concrete/drywall wall segments (`🧱 Draw Wall`) directly on the canvas so AP coverage rings ray-cast and attenuate realistically through walls.
- **Docker Compose Stack Grouping**: Groups discovered containers by `com.docker.compose.project` stack in the Node Inspector.
- **Golden Baseline & Drift Diff (`📏 Baseline Diff`)**: Pin a Golden Baseline (`baseline.json`) and compare missing/added nodes, IP/MAC/port changes, and link drift.
- **TLS Certificate Expiry & HA Sensor Publishing**: Displays HTTPS certificate days-remaining (`🔒Nd`) on probed services and publishes LanMap online/offline/WAN sensors directly to Home Assistant (`📡 Push LanMap Sensors`).
- **Per-Floor Floorplans & Floor Tabs**: Assign distinct floorplan images per floor (`meta.floorplans[floor]`) and switch floors via quick `#floor-tabs-bar` pills.
- **Concrete / Drywall Material Picker & Click-to-Delete Walls**: Toggle wall attenuation material (`Concrete -42%` vs `Drywall -18%`) and click individual walls in Draw Wall mode to delete them.
- **WireGuard / Tailscale VPN Peers (`🛡 VPN Peers`)**: Discover active WireGuard or Tailscale peers (`POST /api/vpn-peers`) and add remote endpoints to the map.
- **Pi-hole / AdGuard DNS Guard Telemetry**: Configure Pi-hole or AdGuard Home in Settings to display queries, blocked count, and block rate in **📊 Stats**.
- **NUT UPS Monitoring (`🔋 Query :3493`)**: Query Network UPS Tools daemons for battery %, runtime, load %, watt draw, and `OL`/`OB` status.
- **Scheduled Auto-Baseline Drift Alerts**: Optionally fire webhook alerts after quick-scans whenever `topology.json` drifts from `baseline.json`.
- **Printable Patch-Cord Cable Labels (`🏷 Print Cable Labels`)**: Generate a print-ready wrap-around cable label sheet from confirmed links and switch port assignments.
- **Multi-Windows SSH PowerShell Metrics**: Configure one or more Windows Server/PC hosts (`:22` OpenSSH + `Get-Counter`/`Get-CimInstance`, with `:9182`/`8085` fallback) and inspect CPU %, RAM %, all fixed drive letters (`C:`, `D:`, …), and critical Windows services (`sshd`, `LanmanServer`, `docker`, etc.), plus an inline **❓ Windows Setup Guide**.
- **TrueNAS SCALE WebSocket API, App Discovery & Scrub/Disk Health**: Connects via TrueNAS 25.x+ JSON-RPC 2.0 (`/api/current`) or legacy REST to report CPU load, temperature, pool sizes/free space, scrub errors, physical disk count, and installed Docker Applications (`app.query`) with clickable web URLs and update badges.
- **Reorganizable Stats Grid & Host Widgets**: Drag-and-drop or `◀`/`▶` reorder cards in **📊 Stats** (persisted in `localStorage`) including dedicated **🗄️ TrueNAS Pools & Load** and **🪟 Windows Server Hosts** cards.
- **🚀 Apps Launcher, 📄 Health Report & Power Actions**: Topbar **🚀 Apps ▾** quick-launcher for discovered container & service URLs, printable **📄 Health Report**, and PIN-protected **🔄 Reboot / ⏻ Shutdown** controls for Windows & TrueNAS nodes.
- **Zigbee / Matter Sub-Maps & Wallboard Auto-Switch**: Collapses smart-home sub-devices into clickable **`📡 Zigbee Devices`** & **`🌐 Matter Devices`** group boxes on the main map (or show inline via **`📡 Show Zigbee on LAN Map`**), opening dedicated protocol sub-maps (with Wi-Fi circles auto-hidden) and optional Wallboard auto-cycling (`#wallboard&maps=20`).
- **Battery & Mesh Lens, PoE Budget Tracker & Quick Templates**: **`🔋 Battery & Mesh`** lens, switch PoE wattage budget & draw tracking, 1-click **Add Device** templates (`Pi`, `VM`, `Docker Host`, `Smart Plug`), **⚡ ISP Speedtest** history card, **☁ Cloud Backup (Google Drive)**, and a built-in **❓ Help & URL Flags** reference modal.
- **External REST API v1, Prometheus `/metrics` & Static API Keys**: Generate revocable `lm_...` API keys (`X-Api-Key` / `Authorization: Bearer`), scrape Prometheus `/metrics` for Grafana, browse OpenAPI 3.0 `/api/docs`, and automate via `/api/v1/summary`, `/api/v1/devices`, `/api/v1/devices/{id}/wol`, `/api/v1/scan`, and `/api/v1/webhook/event`.
- **Multi-Router Selector, Digest Alerts, SSDP Discovery, Oversubscription & Calibrated Floorplan**: Choose ASUSWRT / MikroTik / OPNsense router adapter (`#set-router-type`), send on-demand homelab digest alerts (`#btn-send-digest`), inspect switch uplink oversubscription ratios, run SSDP/UPnP multicast discovery (`#btn-discover-ssdp`), and calibrate floorplan `pxPerMeter` for real-world 10m / 18m AP coverage rings (`#btn-fp-calibrate`).
- **📡 Wi-Fi Floorplan Planner (`#btn-wifi-planner`)**: Interactive floorplan canvas to drag-and-drop routers and AiMesh APs onto their physical rooms (`fpX`, `fpY`, persisted to `settings.json`) and preview live 5 GHz / 2.4 GHz coverage circles independently of diagram layout.
- **Athom Homey Pro Local API (`homey_client.py`)**: Zero-dependency integration in Settings & Stats (`/api/homey/test`, `/api/homey/sync`) syncing Homey Pro zones, devices, and online state.
- **Categorized Settings & Enable Integration Toggles**: Organized Settings into sub-pages (`General`, `Network & Discovery`, `Smart Home`, `Hardware & Servers`, `Alerts & Backups`, `Security & Access`), added per-integration **Enable Integration** toggles (hiding disabled cards in `📊 Stats`) and **Source Device** badges on Stats cards, plus a collapsible right-hand Inspector/Overview panel.
- **v2.3.0 Extended NOC Suite (`lanmap-noc-plus.js`, `lanmap_noc_features.py`, `lanmap_v23_features.py`, `lanmap_vendor_clients.py`)**: Includes `Ctrl+K` Command Palette, Deep/Slow 1–65,535 Port Scanner, Latency Sparklines, Rogue MAC Watchdog, SNMP Interface Bandwidth, Maintenance Windows, Uptime/Incident Timeline, UPS/Power (`NUT`, `SNMP UPS-MIB`, `APC PowerNet-MIB`, `apcupsd NIS`, `APC Smart Protocol kirbah/apc-ups`), Proxmox VE & Saved Vendor Auto-Polling (`TP-Link`, `Netgear SOAP`, `Linksys JNAP`, `FortiGate`, `ZTE Goform`, `Huawei HiLink`, `HomeKit HAP`), UDP Syslog (`:5140`) & SNMP Trap (`:1620`) Receiver, Cable Path Tracer & Rack Power Tree, DHCP/IP Conflict & DNS Explorer, Scheduled Config Backups + Drift Alerts, Firmware/EOL Tracker, Saved Views/Kiosk, RBAC Read-Only Guest Links, Custom Theme Color Editor, and In-App Custom UI String Overrides.
- **v2.4.0 Homelab & Enterprise Suite (`lanmap_v24_features.py`, `nokia_client.py`, `lanmap-v24.js`, `sw.js`)**: Adds **Visual 10" Homelab Mini-Rack & 19" Standard Rack Elevation Designer (`4U`–`42U`)** with Wattage/BTU rollup, **Docker / Kubernetes / TrueNAS SCALE Apps** live container discovery, **Nokia NSP RESTCONF & SR Linux JSON-RPC Switch API** (`nokia_client.py` + Nokia SVG logo, **55+ built-in brand SVG icons**), **Scheduled Wake-on-LAN & Power Groups**, **iPerf3 LAN Throughput & Multi-Host Mesh Latency Matrix**, **Unified SSL/TLS, Domain, Warranty & Firmware EOL Expiry Calendar**, and **Mobile PWA (`sw.js`) + Pinch-to-Zoom/Pan Touch Gestures & Mobile Bottom Nav**.
- **v2.7 – v2.9 Unified Rack Studio, DNS Guard, Heat-Lines & Homelab Runbook Suite (`lanmap_v28_features.py`, `lanmap_v29_features.py`, `lanmap-v28.js`, `lanmap-v29.js`)**:
  - **Unified `🗄 Rack` Studio**: Switch Port Elevation (default) + Multi-Cabinet 10"/19" Drag-and-Drop Rack Designer + `€/kWh` Power Cost Estimator + **`＋ Add to Rack`** & expandable **`▾ Devices`** + **⚡ Home Assistant Power Sensor Sync**.
  - **AdGuard Home & Pi-hole (v5/v6) Live DNS**: Real-time queries, block %, top blocked domains, top clients, and per-device DNS stats in hover tooltips.
  - **🔥 Heat-Lines & All-Device Hover Metric Tooltips**: Live link latency/throughput coloring + instant CPU/RAM/Disk/Temp/Ping/DNS hover cards.
  - **Incident Timeline & Post-Mortem Log**, **🔐 SSL/TLS Certificate Inspector**, **Ping Latency Sparkline**, **In-App "What's New" Changelog Modal**, and **Max Auto-Backup Retention**.
  - **Kubernetes Node-to-Pod Mini-View**, **TrueNAS ZFS Storage Pools Health Card** + side-by-side **TrueNAS Apps** card, **Speedtest Overlay on WAN Latency**, **Draggable Map Notes / Wall-Jack Labels**, **Printable Homelab Runbook Binder (PDF)**, **Port-Change Diff Monitor**, and **Shareable Read-Only Dashboard Profiles (`?profile=<id>`)**.
- **v3.0 – v3.1 Ansible Automation, MSP RMM & Microsoft Azure Hybrid Cloud (`lanmap_ansible.py`, `rmm_client.py`, `azure_client.py`, `lanmap-ansible.js`, `lanmap-rmm.js`, `lanmap-azure.js`)**:
  - **Full Ansible Automation Suite**: Per-device `ansible_user`/`ansible_port`/groups, Dynamic Inventory (`/api/v29/ansible/inventory?format=json|ini`), one-click Ad-Hoc Actions (`Ping`, `Gather Facts`, `Uptime`, `APT Updates`, `Reboot` with SSH fallback), built-in YAML Playbook Editor & Runner (`--check` dry-run), and **Semaphore UI / AWX API Bridge**.
  - **Syncro MSP & Datto RMM (API v2)**: Managed endpoints, online/offline & reboot-required flags, portal deep-links, and active RMM alerts on the Stats dashboard with official **Syncro**, **Datto**, and **Ansible** SVG brand icons.
  - **Microsoft Azure Hybrid Cloud (`azure_client.py`, `lanmap-azure.js`)**: Zero-dependency OAuth2 Service Principal + ARM REST API integration monitoring **VNets & Subnets** (with automatic local LAN CIDR overlap warnings), **Site-to-Site VPN & ExpressRoute tunnels** (status, BGP, ingress/egress bytes), **Azure VMs**, **Azure Arc hybrid servers**, official Azure SVG icon, Azure Portal deep-links, and 1-click **＋ Add to Map**.
- **Full 31-Language Modular Localization (`lanmap-i18n.js` + 31 standalone `lanmap-i18n-*.js` packs — 100% Parity)**: Complete English (`en`), Finnish (`fi`), Swedish (`sv`), German (`de`), French (`fr`), Spanish (`es`), Portuguese (`pt`), Italian (`it`), Dutch (`nl`), Danish (`da`), Norwegian (`nb`), Icelandic (`is`), Polish (`pl`), Czech (`cs`), Slovak (`sk`), Slovenian (`sl`), Hungarian (`hu`), Estonian (`et`), Latvian (`lv`), Lithuanian (`lt`), Greek (`el`), Bulgarian (`bg`), Ukrainian (`uk`), Serbian (`sr`), Albanian (`sq`), Irish (`ga`), Maltese (`mt`), Hindi (`hi`), Thai (`th`), Korean (`ko`), and Japanese (`ja`) packs (1,400 `ui.*` keys + 72 `ids.*` keys at 100% parity), PIN-free live language switching, **12h/24h Clock**, **Localized EU/US Date Format**, **Google Drive OAuth2 1-Click Sign-In**, **30-Day Uptime Heatmap**, **Custom Wallboard Rotation**, and **🔄 Reset & Setup Wizard**.
