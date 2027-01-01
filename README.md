<p align="center"><img src="https://raw.githubusercontent.com/stsfin/lannoc/main/lannoc-icon.png" width="96" alt="Z9 Control Center" /></p>

# Z9 Control Center *(formerly LAN NOC)*

**Official Website:** **[https://z9.fi](https://z9.fi)**

**A self-hosted network map, monitoring dashboard, RMM, and remote control platform in one place — for home labs, small offices, and MSPs.**

Z9 Control Center scans your network and draws it as an editable map. It shows which devices are online, how they are connected, and how your routers, switches, access points, and servers are doing. With its native Rust agents it also manages Windows, Linux, and macOS computers: inventory, updates, Services, WebSocket Remote Desktop, Live Support Chat, FileZilla-style File Manager, Web Terminal, and NOC radars (TLS Certs, Docker/Podman Fleet, Admin Drift, WAN Bufferbloat SLA) — without opening any inbound ports on the computers you manage.

It is free (MIT license) and has zero runtime dependencies: the server is plain Python 3.12 and the web UI is plain HTML and JavaScript in 41 native languages.

> **Seamless Upgrade Compatibility:** Existing LAN NOC installs continue to upgrade with zero breakage — Docker (`ghcr.io/stsfin/lannoc`), Windows service (`LANNOCAgent`), and data/config paths remain unchanged.

- **[z9.fi](https://z9.fi)**: official website & quick-start guide
- **[FEATURES.md](FEATURES.md)**: the full feature list
- **[CHANGELOG.md](CHANGELOG.md)**: what changed in each version
- **[Manual](docs/manual/README.md)** and **[Roadmap](docs/ROADMAP.md)**: one page per feature, and what comes next. **[To test](docs/TO-TEST.md)**: what still has to be tried on real devices
- **[Releases](https://github.com/stsfin/lannoc/releases/latest)**: installers, packages and agents
- **[Microsoft Store](https://apps.microsoft.com/detail/9PKNHV8DW20V)**: the signed version for Windows
- **[Discord](https://discord.gg/Cs68Wfebny)**: questions, ideas and help
- **[Privacy policy](https://z9.fi/privacy.html)** and **[how the files are built](#-how-the-files-are-built)**

> [!WARNING]
> There will be bugs, things may break during updates, and even though the code is actively reviewed and audited, some security bugs might still slip through — it's a one-man project, so you know the drill... yarr there be dragons... you have been warned.
> If you find any bugs or dragons, please raise an issue on GitHub: https://github.com/stsfin/lannoc/issues

**The network map:** devices grouped by room and floor, with live links, status and telemetry.

![Z9 Control Center Topology Map](https://raw.githubusercontent.com/stsfin/lannoc/main/docs/screenshot-map.jpg)

**RMM endpoint page:** one computer at a glance: CPU, memory, disk, pending updates, security status, storage and quick actions (Web Terminal, Files, Restart, Remote Desktop on Windows and macOS).

![Z9 Control Center RMM endpoint page](https://raw.githubusercontent.com/stsfin/lannoc/main/docs/screenshot-rmm-endpoint.jpg)

<details>
<summary>More screenshots: Home Lite, tickets, RMM endpoint list, installed apps, device table, settings</summary>

**Home Lite:** the map of a home network. This version has fewer entries, and the menu is on top.

![Z9 Control Center Home Lite map](https://raw.githubusercontent.com/stsfin/lannoc/main/docs/screenshot-home-map.jpg)

![Z9 Control Center Home Lite device table](https://raw.githubusercontent.com/stsfin/lannoc/main/docs/screenshot-home-devices.jpg)

**Tickets in SMB IT:** the list of the ticket desk, with its queues in the sidebar.

![Z9 Control Center ticket desk](https://raw.githubusercontent.com/stsfin/lannoc/main/docs/screenshot-tickets.jpg)

**RMM endpoint list:** every managed computer with its customer, site, updates, alerts and agent version.

![Z9 Control Center RMM endpoint list](https://raw.githubusercontent.com/stsfin/lannoc/main/docs/screenshot-rmm.jpg)

**Installed apps:** the software inventory of one endpoint, searchable, with uninstall.

![Z9 Control Center RMM installed apps](https://raw.githubusercontent.com/stsfin/lannoc/main/docs/screenshot-rmm-software.jpg)

**Device table:** the whole inventory with customer, site, building, room, floor, IP, MAC and uplink.

![Z9 Control Center Inventory Table](https://raw.githubusercontent.com/stsfin/lannoc/main/docs/screenshot-table.jpg)

**Settings:** all integrations and options, grouped by category.

![Z9 Control Center Settings](https://raw.githubusercontent.com/stsfin/lannoc/main/docs/screenshot-settings.jpg)
</details>

---

## What it does

**Map and inventory**
- Finds devices with a ping sweep and the ARP table, looks up their vendors and draws them on a map you can edit: rooms, floors, buildings, sites, cables, switch ports and racks.
- *Devices* table with search and a column chooser, an IPAM grid per subnet, a rack designer and a services list.
- The front panel of each switch in the *Rack* tab, where you change VLAN, label and PoE on supported HP Aruba, UniFi and MikroTik switches.
- Prints QR labels for any device of the map or endpoint, also straight on a DYMO LabelWriter or as tags for a 3D printer (3MF and STL). Cables get an ID, a QR code, and strap labels or clip-on sleeves from the 3D printer. The Android app reads them.
- Client networks: a map and settings of its own for each, one open at a time.
- IPv6, when you turn it on: scans find the IPv6 addresses of your devices, device checks and address fields take them, and Z9 itself can be opened [over IPv6](docs/manual/ipv6-and-tunnels.md).
- Reads live data from routers, switches and other gear: ASUS / AiMesh, UniFi, Omada, MikroTik, OPNsense, pfSense, Fritz!Box, Zyxel Nebula, Aruba, Nokia (SR OS, SR Linux, NSP), HPE iLO, SNMP, Proxmox, TrueNAS, Docker, Kubernetes, Home Assistant, Philips Hue, IKEA DIRIGERA, ISP modems and fiber ONTs, cloud networks on Azure, AWS and Google Cloud, PrusaLink 3D printers, and more. Routers, modems, gateways, firewalls and switches are set up in one list under *Settings → Hardware*.
- Ask Z9 in plain words, such as *servers under 15 % disk* or *what is wrong with SRV-01*, with or without a [local AI](docs/manual/ask-z9.md).

**Monitoring and alerts**
- Online / offline history, WAN latency and speed tests (Z9's own or your Speedtest Tracker), several internet lines, certificates, UPSes, disks, rack sensors, DNS blockers (AdGuard Home, Pi-hole 6 or newer), SNMP traps and syslog, with rules that open a ticket or run a flow.
- Scheduled configuration backups of switches and routers, with alerts when one fails or a configuration changes.
- Who talks to whom, from the flows your router or switch sends (NetFlow v5 and v9, IPFIX, sFlow v5).
- A check for ports that were opened, on a schedule, with an alert when a new one appears.
- The live firewall rules of OPNsense, pfSense, UniFi and MikroTik side by side in one matrix.
- Quarantine: a device can be blocked on a UniFi controller or MikroTik router, after a fresh confirmation.
- Decoy ports on servers and probes, which send an alert when somebody knocks on them.
- Microsoft 365 tenants, SentinelOne, Huntress and Bitdefender: users, licences and open security alerts of your customers.
- Packet storms: finds the switch port a flood comes from, and shuts it after your approval.
- Alerts about DHCP servers you have not approved and, if you turn it on, about traffic to known bad addresses (lists of abuse.ch).
- One alert for an outage: it names the critical device that went down and what is cut off behind it.
- Guest Wi-Fi password that changes by itself on ASUS, UniFi, OpenWrt and other routers, with posters and QR codes.
- Alerts to Discord, Telegram, Slack, Teams, ntfy, Gotify, Home Assistant or any webhook, to your browser when no Z9 page is open (needs HTTPS) and to an Android app of its own (with an inbox, active hours and an app lock), a status page you can share (also with your Uptime Kuma monitors), scheduled reports and a wallboard / TV mode.

**RMM: managing computers**
- Small agents for Windows, Linux (including Raspberry Pi) and macOS that only make outgoing connections to your Z9 Control Center server.
- Per computer: hardware, disks, installed apps, missing updates, antivirus and disk encryption, with scheduled OS and app updates.
- Remote Desktop for Windows and macOS (optionally over a direct WebRTC connection, off by default), a web terminal (Command Prompt, PowerShell or a Linux / macOS shell), a file manager and a process list. Every session can need the user's consent and a fresh step-up check (your PIN or password, SSO sign-in, a passkey / YubiKey or your phone), and is logged. Sessions can be recorded and played back. A small [Tech Companion](docs/manual/tech-companion.md) shows the drives of your own computer in the file manager.
- Support with a PIN, off by default: help on a Windows computer or a Mac without an agent. The user opens `/sos`, starts a small program and reads out a PIN.
- Signed scripts, scheduled runs, log alerts and onboarding automations.
- Updates planned by policy folders, and a cache on a server of the site, so that the updates of Windows, Linux and Homebrew come from the internet only once.
- Software policies that install apps on a group of computers and keep them up to date.
- A sidebar with a tree of customers and sites: choose one, and the endpoint list and the tickets show only what belongs to it.
- A portal page for each customer, in 41 languages, with their tickets, invoices and a form for new tickets.
- Local admin password rotation (LAPS) with the passwords held on the server, OS patch policies (your rules first, the built-in ones as a fallback) whose automatic installs are off until you turn them on, and **Canary Patch Rings** that roll OS and third-party updates to a pilot group first, judge pilot command results and endpoint health over a soak window, halt with an alert on failure, and promote to production when clean.
- Golden templates: how endpoints should be set up, which ones differ, and a fix for USB storage, updates and services.
- A hardening check of each endpoint against CIS Level 1 rules, with a button for what is safe to change.
- Known vulnerabilities in installed software, from the CISA list of exploited ones and the security trackers of Linux distributions, and alerts for addresses, DNS names and files on malware lists.
- TrueNAS SCALE and [Proxmox](docs/manual/proxmox-hosts.md) hosts in the endpoint list, without an agent: CPU, memory, pools, disks, apps, virtual machines and containers, and alerts.
- A [ticket desk](docs/manual/ticket-desk.md) with a list, a page for each ticket, checklists with templates, tags, merging and splitting, and an overview with your numbers. E-mails to your support address become tickets, and you answer from the ticket with formatting, files and the signature of your company (IMAP, Gmail or Microsoft 365). See [Tickets by email](docs/manual/tickets-by-email.md).
- A [knowledge base](docs/manual/knowledge-base.md) with internal articles for technicians and public ones that customers read in their portal. Markdown files can be pasted in.
- Customers, sites and roles for MSPs, so a technician only sees the customers they work for, with a bill for each month and the measured uptime beside the one in the contract.

**Automation**
- A visual flow builder that reacts to events (a device goes offline, a trap arrives, a webhook is called, a cron schedule) and runs actions (scripts, Ansible, Wake-on-LAN, smart plugs, Docker containers, Proxmox machines, tickets, webhooks). A flow can wait for an administrator's approval, and leaves devices alone that someone has locked.
- Off-hours schedules that shut computers down and wake them again, off until you turn them on.
- Flows, compliance rules and software read from a Git repository, on a schedule or with a preview.
- Optional local AI (Ollama or any OpenAI-compatible server) to explain problems, sum up tickets, help you write answers in the tone of your company, draft articles for the knowledge base, write reports and draft flows from a sentence, in the language you choose.
- An [MCP connection](docs/manual/mcp-server.md), so AI programs such as Claude Code can ask Z9 about devices, alerts and tickets. It can only read, and is off until you turn it on.

**Everything else**
- Devices sent to NetBox, Snipe-IT or JSM Assets, with a preview of what changes there.
- A standby server that gets an encrypted copy on a schedule, and a wallboard for linked Z9 servers.
- Sign-in with an account of your own or SSO (Entra ID, Google, Authentik, Authelia, Keycloak), with TOTP two-factor sign-in. Accounts work without a database to set up. Everybody looks after their own name, picture, password, PIN and phone in a menu. An emergency code from the server lets you in when nobody can sign in any more.
- HTTPS with a self-signed certificate or Let's Encrypt, read-only guest links, backups to disk, Git or Google Drive, and encrypted ones to a folder, WebDAV or S3 that can be restored on the page.
- DNS zones at Cloudflare, Route 53, Hetzner, Azure, Google Cloud and other DNSControl providers, with Let's Encrypt certificates over DNS-01 that renew themselves.
- A private CA for HTTPS certificates on your own network, and short packet captures on an endpoint. The page shows what is in them, and opens your own `.pcap` files too.
- The [security state of Macs](docs/manual/mac-security-and-filevault.md): SIP, Gatekeeper, firewall and MDM. Z9 can turn on FileVault and store the recovery key.
- Switches for the lookups at outside services (public IP address, electricity price, blocklists, updates, makers of network cards, domains), so you decide what Z9 asks on the internet.
- 41 languages, light and dark themes. The search on the map understands them too, without AI.

---

## System requirements

Z9 Control Center itself is light: with a demo network it uses about 80–90 MB of RAM when idle, and the Docker image is about 110 MB.

| | Minimum | Recommended (office / MSP) |
| :--- | :--- | :--- |
| CPU | 1 core (a 64-bit Raspberry Pi 4 or 5 is enough) | 2 cores |
| RAM | 512 MB | 2 GB |
| Disk | 1 GB free | 10 GB free (backups, history, session recordings) |
| Database | None needed: data is kept in files (user accounts in the bundled SQLite) | PostgreSQL or MySQL / MariaDB for Business Mode (several technicians at once, single sign-on); Microsoft SQL Server also works |
| Size | A home lab, up to about 100 devices and a few agents | Several sites, hundreds of devices and agents |

**Server operating system**
- **Docker:** any 64-bit Linux host with Docker (images for `amd64` and `arm64`). Docker Desktop on Windows or macOS runs Z9 Control Center too, but there the container usually cannot see your LAN's devices directly, so scans find less.
- **Linux packages:** Debian, Ubuntu, Raspberry Pi OS (also 32-bit), RHEL, Rocky or Fedora with Python 3.9 or newer (3.12 recommended), `iproute2` and `ping`.
- **Windows:** 64-bit Windows 10 or 11, or Windows Server 2016 or newer. Python is included in the installer.

**In a virtual machine**
- Give the VM a **bridged** network adapter on the LAN you want to map, not NAT. Only then do the ping sweep and the ARP table see the real devices and their MAC addresses.
- To map other subnets or VLANs, put the VM in each of them or install a [network probe](docs/manual/network-probes.md) there. A server with the agent can also scan the networks it is on.
- This works the same on Proxmox, Hyper-V, VMware and VirtualBox.

**Network**
- The web page and the agents use port `8765` (HTTP) and optionally `8443` (HTTPS). Agents only connect to the server; nothing needs to be opened on the computers they run on.
- Optional local AI (Ollama) needs much more memory and usually runs on a separate machine.

**Agents (computers you manage)**
- Windows 10 / 11 and Windows Server 2016 or newer (64-bit).
- Linux on `x86_64`, `aarch64` and 32-bit Raspberry Pi OS (`armv6` / `armv7`). Other Linux devices with Python 3.6 or newer can use the Python agent.
- macOS on Apple Silicon or Intel.

---

## Install

### Docker (recommended on Linux)

The container needs host networking and `NET_RAW` so that its ping sweep and ARP table see the real devices on your network.

```yaml
services:
  lannoc:
    image: stsfin/lannoc:latest        # or ghcr.io/stsfin/lannoc:latest
    container_name: lannoc
    restart: unless-stopped
    network_mode: host
    cap_add: [NET_RAW]
    environment:
      - PORT=8765
      - TZ=Europe/Helsinki
    volumes:
      - ./data:/data
```

Or build from this repository with `docker compose up -d --build`. Open **http://&lt;docker-host&gt;:8765/**. Everything Z9 Control Center saves is in `/data`.

### Debian / Ubuntu / Raspberry Pi OS, RHEL / Fedora

Install the `.deb` or `.rpm` from the [latest release](https://github.com/stsfin/lannoc/releases/latest). Take the file that begins with `z9`. It installs Z9 Control Center in `/opt/z9` as the `z9` systemd service, with its data in `/var/lib/z9`:

```bash
sudo apt install ./z9_X.Y.Z_all.deb          # or: sudo dnf install ./z9-X.Y.Z-1.noarch.rpm
sudo systemctl status z9
```

For everything over SSH and SFTP (scripts, config backups, backups to a NAS), Z9 uses the OpenSSH client. The package installs it when the system offers it. If it is missing:

```bash
sudo apt install openssh-client              # or: sudo dnf install openssh-clients
```

### Windows

Install it from the [Microsoft Store](https://apps.microsoft.com/detail/9PKNHV8DW20V) (signed), or run `Z9-Setup-X.Y.Z.exe` from the [latest release](https://github.com/stsfin/lannoc/releases/latest). Python is included. Z9 Control Center opens in your browser, can start in the background when you sign in, and keeps its data in `%LOCALAPPDATA%\Z9 Control Center` (installations from before 5.41: `%LOCALAPPDATA%\LAN NOC`). The version from the Microsoft Store keeps it in `%USERPROFILE%\Z9 Control Center`, which stays when you uninstall it, and is updated by the Store. For a team or for agents on other computers, choose **Server for the whole network** in the installer: Z9 then runs as a Windows service that other computers can open ([how it works](docs/manual/windows-server.md)). Otherwise it answers only on its own computer. SSH and SFTP use the OpenSSH client of Windows 10 and 11 (Settings → System → Optional features, if it was removed).

### Kubernetes

A Helm chart (`z9-X.Y.Z.tgz`) is attached to every release. If you installed `lannoc-X.Y.Z.tgz` before 6.0, [keep updating with that one](docs/manual/old-names.md#helm-chart). The source is in [`deploy/helm/lannoc`](deploy/helm/lannoc).

---

## First start

1. On first start Z9 Control Center writes a one-time setup token to the server log and to `setup-token.txt` in its data folder. Open the page, enter the token and create your **account**, with a password and a PIN. It becomes the administrator. See [First setup](docs/manual/first-setup-and-tour.md).
2. The setup wizard scans your subnet, or starts an empty map or one of the two demo maps (home lab or enterprise).
3. Connect your router and other gear under **Settings**. Each integration has its own card with a *Test* button.
4. To manage computers, open **RMM → Deploy / Enroll Agent**, pick the customer, site and operating system and run the install command it gives you on the computer (an administrator PowerShell on Windows).

## Updating

- **Docker**: `docker compose pull && docker compose up -d`. Data in `/data` stays.
- **Windows**: **Settings → About & Updates** downloads and checks the new installer. On a [Windows server](docs/manual/windows-server.md), the agent on the same computer installs it, or you run the new installer yourself.
- **Linux packages**: install the new `.deb` / `.rpm` over the old one. If you installed Z9 before 5.41, take the file that begins with `lannoc`: it updates your installation where it is. See [Old names that still work](docs/manual/old-names.md).
- **Agents** update themselves from the server after it is updated. The endpoint page shows each agent's version and has *Force Update Now*.

---

## Security model

- **Sign-in.** Every route that changes something, scans the network or touches an endpoint needs a signed-in user or an API key. With *Require login* on, reading needs it too. Passwords and PINs are stored as salted PBKDF2-SHA256 hashes. Business Mode's first `admin` account gets a random password, shown once, and `admin` is never accepted as its password.
- **No secrets in the browser.** Passwords, tokens and keys stay in `settings.json` on the server (readable only by its owner). The page only learns whether something is set.
- **Agents only connect out.** Commands to agents are signed (HMAC-SHA256, valid for 60 seconds) and agents pin the server's certificate. The native agent also pins the server's Ed25519 key at its first check-in and from then on refuses commands, updates and uninstall orders without a valid Ed25519 signature. Remote access can need the user's consent and a fresh step-up check. Roles can be limited to some customers.
- **RMM roles.** Every RMM action checks the caller's role (*View*, *Remote desktop*, *Scripting*, *Updates*, *Agent admin* and so on, set per user group), and a role limited to some customers only sees and acts on those customers' endpoints, asset-group targets and event logs included. Running scripts, restarting endpoints and remote sessions also need a fresh step-up.
- **Step-up with a passkey or YubiKey.** A passkey or YubiKey registered under *Settings → Security & API* (Step-Up card) can confirm step-up instead of your PIN or password. The server stores the key's public key and checks every signature against it, with a one-time challenge, the page's origin and a sign count. Passkeys need HTTPS (or localhost) and a host name rather than a bare IP address, and work on the address they were registered on.
- **LAPS passwords.** A rotated password replaces the escrowed one only once the endpoint confirms the change, and it is shown as `********` in command lists and logs. Rotate and Reveal need step-up.
- **Remote Desktop on macOS.** macOS only lets the agent see the screen and use the mouse after someone at the Mac turns on *Screen Recording* and *Accessibility* for `lannoc-agent` (System Settings → Privacy & Security). The Remote Desktop window shows the technician these steps. The agent is not signed by Apple, so macOS may ask again after an agent update; organisations can pre-approve it with their own MDM privacy profile (PPPC) or sign their own fork.
- **Limited file access.** Only the app's own files are served (no `settings.json`, `.env` or backups), uploads are checked by content, and SVG images are cleaned.

## 🔒 How the Files Are Built

The programs and installers are built with [GitHub Actions](https://github.com/stsfin/lannoc/actions) directly from this repository ([installer](.github/workflows/windows-installer.yml), [agent](.github/workflows/rust-agent-release.yml)), and uploaded to the [GitHub releases page](https://github.com/stsfin/lannoc/releases).

The Windows programs and installers on GitHub are **not signed**, so Windows may warn about them. Check a download with the SHA-256 checksums of its release.

**Do you need a signed program?** The right download is Z9 Control Center from the [Microsoft Store](https://apps.microsoft.com/detail/9PKNHV8DW20V), which Microsoft checks and signs. It is Z9 Control Center itself; the agent for your endpoints is not signed. [More about the Store version](docs/manual/microsoft-store.md).

## Privacy Policy

Z9 runs on your own computers. There is no Z9 cloud, no telemetry, no analytics and no ads, and the publisher receives no data from your installation. Agents report to your own server only. The server asks some outside services, such as GitHub for updates. Most have a switch under *Settings → Security → Outside Lookups & Privacy*.

The [privacy policy](https://z9.fi/privacy.html) lists what the server, the agents, the Android app and the web site keep and send, to whom, and how to turn it off.

## API

- `GET /api/docs` returns an OpenAPI description of what other systems can call. The [manual](docs/manual/public-api.md) explains it.
- `GET /metrics` serves Prometheus metrics.
- Create API keys under **Settings → Security & API**, each with its own areas, customers, expiry date and allowed addresses, and send them as `X-Api-Key: <key>` or `Authorization: Bearer <key>`.

---

## Project layout

| Path | What is there |
| :--- | :--- |
| [`serve_map.py`](serve_map.py) | The server: web pages, sign-in and permission checks, scans and schedulers. The API routes are listed in their feature module's `ROUTES` table and served by [`modules/core/z9_router.py`](modules/core/z9_router.py). The only Python file at the root. |
| [`network-map.html`](network-map.html), [`mobile.html`](mobile.html), [`setup.html`](setup.html) | The web pages, with [`sw.js`](sw.js) and [`manifest.json`](manifest.json). |
| [`modules/`](modules) | The features, one folder per area: [`core`](modules/core) (shell, auth, settings, database, updates), [`map`](modules/map) (map, devices, rack, IPAM, services), [`iot`](modules/iot), [`integrations`](modules/integrations) (routers, switches, cloud and monitoring vendors), [`automation`](modules/automation), [`security`](modules/security) and [`rmm`](modules/rmm) (agents, remote desktop, patching, MSP). Each holds the server modules (`z9_*.py`, `*_client.py`) and the scripts and styles of the page (`z9-*.js`, `z9-*.css`) for that area. |
| [`modules/demo/`](modules/demo) | Synthetic demo data: the demo map, and later interactive feature demos. |
| [`lang/`](lang) | The 41 language packs. |
| [`svg/`](svg) | Logos and other SVG graphics. |
| [`agent-rust/`](agent-rust) | The native RMM agent for Windows, Linux and macOS. |
| [`modules/rmm/z9-rmm-agent.py`](modules/rmm/z9-rmm-agent.py), [`modules/rmm/z9-probe.py`](modules/rmm/z9-probe.py) | The Python RMM agent for other Linux devices, and the remote network probe. |
| [`packaging/windows/`](packaging/windows), [`deploy/`](deploy) | Windows installer, Linux packages, systemd unit and Helm chart. |
| [`tests/`](tests) | Automated tests, run in CI with a syntax check, `pyflakes` and the language-pack check. |
| [`docs/`](docs) | The feature manual ([`docs/manual/`](docs/manual)), the roadmap, the list of open tests, the module layout guide and the split plan, also published on z9.fi. |
| [`release-notes/`](release-notes) | The text of each GitHub release. |

Where a new file goes, and how to keep features modular: [`docs/MODULE-LAYOUT.md`](docs/MODULE-LAYOUT.md).

## Keyboard shortcuts

| Shortcut | Action |
| :--- | :--- |
| `Ctrl + Z` / `Ctrl + Y` | Undo / redo a map change |
| `Shift + Drag` | Select several devices on the map |
| `Ctrl + Shift + F` | Search everything |
| `Ctrl + K` | Command palette and [Ask Z9](docs/manual/ask-z9.md) |
| `W` | Wallboard / kiosk mode |
| `F` | 3D flyby |
| `Esc` | Close menus and windows |

---

## License

MIT License. All trademarks, logos, and brand names are the property of their respective owners.
