# Features List — Z9 Control Center

All features listed below are implemented across [`network-map.html`](network-map.html), [`serve_map.py`](serve_map.py), and supporting modules.

---

## Latest: A Knowledge Base and Files in Tickets (v6.2.1)

- **Knowledge base** with a page of its own: internal articles for technicians, and public ones that customers read in their portal. Written in an editor with pictures, or pasted from Markdown ([manual](docs/manual/knowledge-base.md)).
- **Articles in tickets**: put a public article into an answer, or link the article that solved the ticket.
- **Files in tickets**: those of customers are saved with the ticket, and you can attach your own to answers, notes and new tickets ([manual](docs/manual/tickets-by-email.md#answering)).
- **Formatted tickets and e-mails**, with one signature and logo for the whole company ([manual](docs/manual/tickets-by-email.md#signature)).
- **Own texts for the e-mails to customers**, also after a phone call, and a checkbox for tickets that send nothing by themselves.
- **Ticket report**: opened and completed tickets, time limits and hours until the first answer, on demand or each day, week or month ([manual](docs/manual/war-room-alerts-and-reports.md#the-ticket-report)).
- **Ticket alerts for every technician** while Z9 is closed, in the browser and on the phone ([manual](docs/manual/web-push.md#which-alerts-you-get)).
- **Move from the Microsoft Store version to a server**, on the same computer or with one encrypted file ([manual](docs/manual/microsoft-store.md#moving-from-the-store-version-to-a-server)).

## A New Ticket Desk, Proxmox Hosts and MCP (v6.2.0)

- **New ticket desk**: a list that you can search, sort and filter, a page for each ticket, a page for new tickets, and several tickets at once. An overview shows your own numbers beside the average ([manual](docs/manual/ticket-desk.md)).
- **Checklists with templates** in tickets, added by hand, for every new ticket or by a flow.
- **Merge, split and link tickets**, tags, a date until which a ticket waits, and `@` to tell a colleague.
- **How a ticket came in**: phone, e-mail, portal, tray icon or alert. A request from the tray icon of the agent now opens a ticket.
- **E-mail signature for tickets**, for each person in their own profile.
- **More help from your local AI**: pages of the Runbook Wiki that fit a ticket, a draft of a page from a solved one, your own writing tools, and rules for how it writes to customers ([manual](docs/manual/tickets-by-email.md#ai-help)).
- **Proxmox hosts in the endpoint list**, without an agent: load, storage, disks, updates, virtual machines and containers ([manual](docs/manual/proxmox-hosts.md)).
- **Connection for other AIs (MCP)**: an AI program such as Claude Code can ask Z9, and can only read. Off until you turn it on ([manual](docs/manual/mcp-server.md)).
- **Microsoft Store version**: can start with Windows and answer other computers, each with a switch that is off at first ([manual](docs/manual/microsoft-store.md#start-with-windows-and-other-computers)).
- **The manual on [z9.fi](https://z9.fi/manual/)**, with a search, and links to it behind every **?** button.

## Tickets by Email, a Windows Server and Labels (v6.1.0)

- **Tickets by email**: a new e-mail opens a ticket, a reply becomes a note, and you answer from the ticket. Over IMAP, Gmail or Microsoft 365 ([manual](docs/manual/tickets-by-email.md)).
- **AI in tickets**: a summary beside the ticket, help with writing, and a better title, each with its own switch. Nothing is sent or saved without you.
- **Z9 as a Windows service** for the whole network, with *Update Now* through the agent on the same computer ([manual](docs/manual/windows-server.md)).
- **MSI of the Windows agent** for Group Policy, Intune and Configuration Manager ([manual](docs/manual/windows-agent-msi.md)).
- **TrueNAS hosts like other servers**: CPU, memory and uptime, pools, disks, apps, virtual machines and containers, and cards that you can hide ([manual](docs/manual/truenas-rmm.md)).
- **Endpoint list and page**: device types such as *Server (VM)*, *Desktop (VM)*, *SBC* and *Probe*, and a field for notes that the search finds ([manual](docs/manual/managing-endpoints.md)).
- **Labels**: for one device or endpoint, straight on a DYMO LabelWriter, or as 3D-printed tags, straps and cable sleeves with a QR code ([labels](docs/manual/rack-designer-and-cables.md), [3D tags](docs/manual/3d-tags.md)).
- **Cable IDs that stay** when you plug the cable in elsewhere, with a QR code that opens the cable.
- **Emergency code in the Microsoft Store version**, from the start menu or a terminal ([manual](docs/manual/microsoft-store.md#an-emergency-code)).

## New Android App and 41 Languages (v6.0.4)

- **New look of Z9 Companion**, with a page for each device, traceroute, Wake on LAN by MAC address and the last 10 speed results.
- **41 languages** on the web and in the app, with Arabic and Urdu from right to left.
- **Printed labels and the map on the phone of a technician**: scan a QR label to see the device, read-only and within the limits of the account.
- **What devices say about themselves**: the network scan of Z9 listens to UPnP, Bonjour and Google Cast and fills in the name, maker, model and category of new devices.
- **Signed version in the [Microsoft Store](https://apps.microsoft.com/detail/9PKNHV8DW20V)** for Windows, updated by the Store. It keeps its data when it is uninstalled ([which one is right for me?](docs/manual/microsoft-store.md)).

## Android Scanner and Speed Test (v6.0.3)

- **Speed test in Z9 Companion**: by the phone with M-Lab, only after you agree, or by your own Z9 server.
- **Network tools in Z9 Companion, without a server**: network scan, Wi-Fi radar and speed test.
- **Network scan of the phone**: icons, makers and models, a card for each device with Deep Scan and Wake on LAN.
- **Dark, light or automatic colours** in the app.

## Security Fixes (v6.0.2)

The uninstall PIN of the Windows agent is no longer readable for every user of the PC, and a scan of the whole code with CodeQL led to smaller fixes: see the [changelog](CHANGELOG.md).

## Fixes for 6.0 (v6.0.1)

Every page of the manual was compared with the program, and the faults found on the way are fixed. The security fixes come first: see the [changelog](CHANGELOG.md).

## The Last Feature Release of 2026 (v6.0.0)

- **A demo that shows the new features**: the enterprise demo now has synthetic customers, endpoints, tickets and logs too. They disappear with the demo map.
- **Update cache for openSUSE and Arch Linux**: `zypper` and `pacman` take packages from the server of the site, and go to the internet when it is off.
- **Switch for warranty look-ups**, so no serial number goes to a computer maker unless you allow it.
- **No shared Admin PIN any more**: everybody signs in with an account of their own. The log names people, and two-factor sign-in protects everyone who turns it on.
- **Your account from the start**: a new server asks for your username, password and PIN. An older server asks once more for its Admin PIN and saves the data folder first.
- **A way back in without the database**: an emergency code made on the server opens the settings of the Business Mode database.
- **Support with a PIN**, off by default: Remote Desktop on a Windows computer or a Mac without an agent. The user opens `/sos`, starts a one-time program and reads out a 6-digit PIN.
- **Record Remote Desktop**, off by default: the picture of every session, played back in the session log. The user is told, and old recordings are deleted.
- **Several technicians in one session**: join a running Remote Desktop or web terminal, watch, and use it when the first technician allows it.
- **Microsoft 365 and antivirus services**: users, two-factor sign-in, licences and open alerts of each customer, with alerts for new serious ones.
- **Packet storms**: Z9 finds the switch port a flood of packets comes from, and shuts it after your approval.
- **USB Guard**: a log of USB devices, also on Macs, and all ports of a Linux server off for good.
- **A trained model for device types** in the NetBrain sidecar: it learns from your own map, and runs on plain Python, ONNX Runtime or a Rockchip NPU.
- **Remote Desktop speaks the user's language**, and asks each signed-in Windows user before their desktop is shown.
- **Limits of one account**: some customers, some of their sites, or read-only, beside the roles of the groups.
- **The phone's scan and the map**: see which found devices the map knows, with their makers, and add the others from the phone.
- **Wi-Fi radar on the phone**: a graph of the networks around you, how busy each channel is, and the quietest one.
- **Scan the network with the phone**: Z9 Companion lists the devices of the Wi-Fi you are in, with names and open ports, also without a server.
- **Alerts of your own choice** on your phone and in your browsers. An account that is turned off is disconnected from both.
- **Role of an endpoint**, server or workstation, in the settings of the endpoint.
- **Sidebar** on the left for *SMB IT* and *Enterprise MSP*, with headings that fold, a narrow strip of icons, and entries and order of your choice.
- **Customer picker** with a tree of customers and sites, for the endpoints, the tickets and the map.
- **Ticket queues** on a page of their own.

---

## Accounts for Everybody, and a PIN of Your Own (v5.42.0)

- **Accounts for everybody**, with a password and two-factor sign-in, also without Business Mode and without a database to set up. The Admin PIN goes on working.
- **Sign in with your email address** or your username, also on the phone page.
- **A PIN of your own** that opens a locked page and confirms risky actions, only in browsers that know you.
- **Lock** in the menu with your name closes the page until you enter your PIN.
- **Phone and PIN**: in a new browser, your username, a tap in Z9 Companion and your PIN are enough.
- **Accounts stay with you**: they move along when Business Mode is turned on or off, and are in the backups and on the standby server.
- **Update cache for more systems**: Fedora and its relatives, `apt` sources with `https`, Flathub and Homebrew, and package servers that you add.
- **Z9 Companion**, the Android app, is in closed testing on Google Play and targets Android 16. The file to install it by hand is still attached to each release.

---

## Ask Z9, IPv6 and One Name (v5.41.0)

- **Ask Z9** with Ctrl+K, in 31 languages: find computers by disk space, memory, updates, services, encryption and more, with or without Local AI.
- **What is wrong with a computer**: its state, errors and latest changes in one list.
- **Actions that you confirm**: restart a service, isolate a computer, start maintenance or open a ticket.
- **Macs**: SIP, Gatekeeper, firewall and MDM at a glance, and FileVault turned on from Z9 with the recovery key stored.
- **Packet captures** open in the inspector straight from the endpoint.
- **A menu with your name** for your profile and picture, password, two-factor sign-in, phone, language, colours and notifications.
- **Tickets** show who opened them and who works on them, with notes.
- **Network scan by a server**: a server with the agent finds the devices of its networks and reports them under its site, without a separate probe.
- **Update cache for a site**: a server keeps the updates its Windows, Debian and Ubuntu computers download, and a Mac those of Apple devices, with a limit for the disk space.
- **Updates planned by policy folders**, every day or on one day of the week.
- **Connected clients** of TP-Link Deco, Huawei, VyOS, Inteno and Zyxel gateways on the map.
- **One name, Z9**, for sign-in headers, settings, scripts, Prometheus and Ansible, for the folders and services of new installations, and for the files of a release. The old names go on working.
- **IPv6 with one switch** for all of Z9: *Settings → Discovery & Networks → Enable IPv6 Support*.
- **Scans** find the IPv6 addresses of the devices on the map, and a device that answers only over IPv6 is shown as online. New devices without IPv4 are reported too.
- **IPAM** sorts IPv6 addresses by network.
- **Agents** can check in over IPv6. **Device checks**, SNMP and the address fields of routers, switches, hubs and services take IPv6 addresses.
- **Syslog, SNMP traps, NetFlow and decoy ports** are received over IPv6 too.
- **Z9 itself** can be opened over IPv4 and IPv6, with `HOST=::`.
- **Security**: isolation and quarantine on a MikroTik router block IPv6 too.

---

## Half the First Load, and Safer Agents, Patches and Sign-Ins (v5.40.0)

- **Faster first page load**: the map loads first, and everything else when you open it. What you have opened once also opens without the server.
- **Security**: API tokens with areas, customers and an expiry date, sign-in approval on your phone, and a token of its own for each Remote Desktop session.
- **Audit**: live firewall rules, CVE feeds, malware lists for DNS names and files, and one-click fixes that keep you from locking yourself out.
- **RMM and MSP**: patch rings that test updates first, TrueNAS hosts without an agent, and backups and MDM devices on the bill of the right customer.
- **Line icons** for devices, and a manual sorted by category.

---

## Faster Terminals and Remote Desktop (v5.39.1)

- **Web terminal**: it keeps its connection open, and *Command Prompt* and *PowerShell* send their output as soon as it arrives.
- **Remote Desktop**: the picture is refreshed as soon as you click or type, with up to 30 pictures a second without a video encoder.
- **Service certificates**: choose how many days before expiry Z9 warns you.

---

## Pages That Open Faster, and Help for Automation and RMM (v5.39.0)

- **Faster page loads**: the page is sent compressed and the browser keeps what has not changed. The RMM page, *Automation*, *Tools* and the remote windows load when you open them.
- **Security**: turning on remote execution asks for a fresh confirmation, and passwords of rack sensors are hidden.
- **RMM**: *Open in RMM* and *Search All* open the computer itself, and custom fields can be deleted.
- **Automation**: the steps of a boot sequence can be moved and removed.
- **Manual**: eight new pages, among them the flow builder, self-healing rules, the Operations Suite and plugins.

---

## A Safer Map That Keeps Your Changes, and Light Themes You Can Read (v5.38.0)

- **Security**: signing out removes the map from the browser, other websites can't read it, and the administrator's sign-in goes only to Z9.
- **Saving the map**: changes made during a save, before a reload or before an integration sync are no longer lost.
- **Traffic Flow** no longer keeps the graphics card busy.
- **Light, Slate and Paper**: states, warnings and figures are readable.
- **Printing** labels or the health report prints only the sheet.
- **Manual**: 20 new pages, among them the map, the phone page, backups, the rack, IPAM and HTTPS.

---

## A Security Fix for the Map, and an RMM Page That Keeps What You Type (v5.37.1)

- **Security**: disk use reported by an endpoint is accepted only as numbers. Before, it could carry HTML into the map.
- **RMM page**: typed text, open parts and the cursor stay when new data comes in.
- **Several endpoints at once**: updates ask first, and *Assign Customer / Site* changes only what you choose.
- **Updates**: the page shows whether a search or an installation is waiting or running until it ends.
- **Manual**: three new pages about enrolling endpoints, the endpoint list, and customers, groups, schedules, log alerts and roles.

---

## Safer Remote Desktop, an Inbox on Android and RMM Cards That Keep Your Work (v5.37.0)

- **Remote Desktop**: a window closed while reconnecting ends its session, live sessions open only from Z9's own pages, and full screen and 1:1 work for live video.
- **Confirmation**: when the 5 minutes are over, Z9 asks again instead of failing.
- **Files**: copies stay in the folder where they began, and nothing is replaced without asking.
- **Android app**: an inbox of the last 100 alerts, active hours, the `/mobile` page and an app lock.
- **Decoy ports** are chosen on the page, and every knock sends an alert.
- **RMM hubs and service provider tabs** keep what you type, ask before deleting and offer lists instead of IDs.
- **Report e-mails** bring the replay clip of an outage along.

---

## An Android App, Client Networks and a Map That Keeps Your Work (v5.36.0)

- **Android app** for alerts and approvals, paired with a QR code and without Google's push service.
- **Client networks**, each with its own map and settings, opened with *Switch*.
- **Port control for UniFi and MikroTik SwOS**, quarantine that blocks a device on UniFi or MikroTik, and IPsec tunnels on the map.
- **Smart plugs read on a schedule**, power use of Dell servers and UPSes, and off-hours schedules that switch computers.
- **Network devices** follow their MAC address, and every device in the list syncs by itself.
- **The map keeps your work**: undo no longer removes what the server added, and exports contain the floor plan.
- **Typed text and saved settings** no longer get lost on many more cards.

---

## Notifications When Z9 Is Closed, a Library From Git and Settings That Stay Saved (v5.35.0)

- **Alerts when no Z9 page is open**, and a flow that waits for approval can be answered from the notification.
- **Flows and compliance rules from a Git repository**, with a preview first.
- **Customer portals and ComStore policies** are managed on the page, and portals and status pages are in all 31 languages.
- **Open pages follow the map**: two people can work on it without undoing each other's changes.
- **Packet captures** can be looked into on the page, and TP-Link Kasa plugs show watts and kWh.
- **Security**: a module that is turned off is closed on the server too, and you choose which actions ask for a confirmation.
- **Cards that fail to load** say so, and can no longer replace saved settings with empty ones.

---

## Working DNS Certificates and an Emergency Sign-In for Windows (v5.34.1)

- **Emergency sign-in** in the Windows program too: `Z9.exe --break-glass`, and a field for the code on the sign-in page.
- **Certificates over DNS** work with today's lego and are renewed in time.
- **DNS zones** can be imported from a pasted zone file, and Hetzner Cloud DNS is a provider of its own.
- **Privacy**: the location that TP-Link plugs report is no longer kept, and passwords do not follow a redirect.
- **Flows** can wait until a service of an endpoint really runs.

---

## Hardening Checks, Outage Alerts and Safer Passwords (v5.34.0)

### Security
- **Hardening check**: each endpoint against CIS Level 1 rules, with a button for what is safe to change.
- **Network watch**: alerts about DHCP servers you have not approved, and about traffic to known bad addresses once you turn it on.
- **Emergency sign-in**: a command on the server gives a code for one administrator sign-in. Not in the Windows program yet.
- **Private CA**: a signed list of revoked certificates, and a backup of the root key.
- **Encrypted at rest**: disk recovery keys and runbook secrets.

### Network
- **One alert for an outage** names the critical device and everything cut off behind it.
- **Switch front panel** in the rack, with VLAN, label and PoE on supported switches.
- **Send devices** to NetBox, Snipe-IT and JSM Assets, with a preview.
- **VPN connections on the map**, mobile devices that may be away, scans of networks up to /20, and MikroTik neighbours.
- **Standby server** with an encrypted copy on a schedule, and a wallboard for linked servers.

### RMM
- **LAPS** keeps every password that may still be valid, and the off-site backup holds them.
- **Schedules** keep their time of day, get enough time and ask for a confirmation.
- **Customer portal page**, ticket desk, configuration rules, and limits for alerts by policy folder.

---

## Safer Remote Desktop and Confirmations (v5.33.1)

- **Remote Desktop**: what a technician types as the reason is only text, and cannot skip the question to the user. One user's consent does not open another user's Windows session.
- **Confirmations** with the Admin PIN, a passkey or single sign-on count only for the user who gave them.
- **RMM log**: it shows who changed the consent setting, and which sign-in groups and customers a role gets.

---

## Alerts on Your Phone, Traffic From Newer Routers and Switches for Outside Lookups (v5.33.0)

### Alerts
- **ntfy and Gotify** get the real alerts: outages, unknown devices, certificates, domains and drift, with your quiet hours.
- **Waiting alerts** survive a restart and are delivered once.
- **Open ports and blocklists** can be checked on a schedule, with an alert when something new turns up.

### Map
- **Simulate outage**: right-click a device to see which devices, networks, services and customers would be cut off.
- **Search in 31 languages**, without AI.
- **Wall materials** on the floor plan, which weaken the Wi-Fi as much as the real ones.
- **NetFlow v9, IPFIX and sFlow v5**, besides NetFlow v5.

### Security & Privacy
- **Switches for outside lookups**, so Z9 only asks the services you allow.
- **Secret custom fields** are encrypted on the disk.
- **Single sign-on** can no longer open a local account of the same name.

### MSP
- **Bills of past months**, up to 36.
- **Measured uptime beside the contract**, with a warning when it is below.

### Agents
- **New file names**: releases have the agents as `z9-agent-*`, and for older servers still as `lannoc-agent-*`.

---

## Guest Wi-Fi That Reaches the Router, SSH Devices That Are Recognised and One Way to Ask the AI (v5.32.0)

### Guest Wi-Fi
- **The new password goes to the router first**, on OpenWrt, ASUS, UniFi, TP-Link Omada, MikroTik, FRITZ!Box, Zyxel Nebula and Zyxel access points. It is shown, sent and printed only when the router kept it.
- **Daily, weekly, by a schedule or by hand**, at the time you choose.

### Security
- **Known SSH devices**: Z9 remembers the key of each device and refuses to sign in when it has changed.
- **Guest links** end after the time you choose and show when they were last used.
- **Certificates**: agents stay connected when the certificate changes, and Z9 asks before any would be cut off.

### Local AI
- **Role and basic rules** that go along with everything the AI does.
- **Open WebUI** and other OpenAI-compatible servers give short answers quickly, and Z9 says why the AI did not answer.

### Monitoring
- **Uptime** counts only the time that Z9 has a record of.
- **Port speed over SNMP** with 64-bit counters, for fast ports and large switches.
- **Internet lines** are checked at the same time, and every outage is reported once.

---

## Data That Survives a Damaged File, Config Backups With a List and Flows Side by Side (v5.31.0)

### Data
- **Damaged files** are kept under another name and reported, instead of being replaced by an empty one.
- **Spare copy** of the list of endpoints, once a day.

### Configuration Backups
- **A list of the schedules** with the last backup, the last change and the next run. Run, pause, change and delete them.
- **Alerts** when a backup fails, and when a configuration really changes.
- **References** to Vault or an environment variable instead of a saved password.

### Automation
- **Flows run side by side**, and a restart of Z9 does not start them again.
- **Any endpoint** triggers run the flow for every endpoint, not only the first.
- **AI Build** makes a draft that is turned off, and leaves empty what you did not say.

### Endpoints
- **Commands expire**: after 7 days, a restart after 1 hour. Isolation, USB blocking and uninstalling wait.
- **Agent installers** check the SHA-256 of the download.

---

## Safer Sign-In, App Updates That Finish and MDM Devices on Their Own (v5.30.0)

### Signing In
- **Single sign-on, 2FA and the PIN**: 2FA codes work once, turning 2FA off needs a code, and *Lock* really signs you out.
- **Lost phone**: the list of accounts shows who uses 2FA, and an administrator can turn it off for someone.
- **Sign in with the PIN** when the database of Business Mode is down.

### Endpoints
- **App updates** on Linux work with `apt`, `dnf` and `zypper`, name only what is installed, and say when something failed.
- **Deep Control** shows folder lists, files, registry and configuration values in its window.
- **USB guard** shows whether USB drives are blocked, allowed, or allowed until a certain time.
- **Packet capture** opens the file manager right at the file.

### MSP
- **MDM devices** from Microsoft Intune and Workspace ONE are read every six hours and listed with user, system and compliance.
- **Warranties** in one list, with links to the makers.
- **Billing** counts routers, switches, access points and modems.
- **Runbooks** can be edited, and *Search All* opens them at the right place.
- **Audit bundles** from sites without internet can be opened and deleted.

### Network
- **Port-exposure check** for up to 256 devices of the map, by hand or on a schedule, with an alert when a new port opens.
- **Blocklists** also check your mail servers.
- **DNS export** for BIND, Pi-hole, AdGuard and CSV, with names that a DNS server accepts.

---

## Right Speed Tests, a Map That Keeps Its Devices and Safer Settings (v5.29.1)

### Internet
- **Speed test**: on your own Speedtest Tracker from every button and schedule, or Z9's own test with eight connections.
- **Internet latency**: only measured values, and never old ones as current.

### Map and Side Panel
- **Scans and syncs** bring devices the server has added to the open page, so the next save keeps them.
- **Connections, devices by room and offline devices** fold up in the side panel.
- **Replay clip** plays outages in the order they happened.
- **What-if simulator** and **health score** follow the real way to the internet and only known states.

### Settings
- **More Windows servers**, each with its own sign-in, and working switches for PrusaLink, TrueNAS and Windows Server.
- **A damaged settings file** is kept instead of overwritten.
- **Dashboard profiles** can show every tab, and read-only ones stay read-only.

### For Other Systems
- **API description** at `/api/docs` in valid OpenAPI, with a page in the manual.
- **Helpdesk tickets** work both ways without going round in circles.

---

## Backups You Can Restore, Alerts That Arrive and Devices That Say What Is Wrong (v5.29.0)

### Backups and Moving
- **Offsite backup**: opens its encrypted copies again on the page, has its own schedule, and a failed one raises an alert.
- **Map bundle and migration bundle**: checked before anything changes, with the history and MAC addresses. The Admin PIN of the server stays.

### Alerts and Reports
- **Alerts** wait while the internet is down and arrive later. *WAN restored* is sent too, and a standing problem is told once a day.
- **Reports** show whole names, and the card says why one was not sent.
- **Golden baseline** also compares rooms and VLANs, after every scan and every hub or router sync.

### Hubs, Switches and Routers
- **Status scan** reads Homey, Home Assistant, MikroTik, Aruba, HP iLO, Nebula and SNMP devices too.
- **UniFi, Omada, FRITZ!Box and OPNsense** give signal strength, access point and roaming like ASUS, as far as they tell them.
- **DNS blocker**: AdGuard Home and **Pi-hole 6 or newer**. Pi-hole 5 is no longer supported.

### RMM
- **Windows event logs**: 50 newest warnings and errors with their times, and failed sign-ins.
- **Bulk actions** for up to 500 endpoints say what they skipped.

---

## Remote Sessions That End, Buttons That Tell the Truth and SQL Server From Docker (v5.28.1)

### Remote Sessions
- **Remote Desktop, web terminal and files**: nothing is typed before the user agrees, a closed window ends the session on the endpoint, and an ended session stays ended.
- **Direct connection (WebRTC)** and **dropping a small file** on the remote screen work now.
- **File manager**: a replaced file keeps its owner and rights on Linux and macOS.
- The **session log** says how each session ended.

### One Endpoint
- **Every button follows its command** and shows the endpoint's own reason when it could not do it.
- **Watched services** are checked every 5 minutes and **watched files** every hour. A new **administrator** gives an alert.
- **Isolation** closes both directions, and undoes itself if the endpoint can no longer reach Z9.
- **Containers**: scan an endpoint, start, stop, update and read logs from the fleet page.

### Business Mode
- **SQL Server** also from Docker and Linux, encrypted, tried on SQL Server 2022 Express.

### Languages
- About 180 older texts that were still English are translated.

---

## UniFi API Keys, Honest Reports and an RMM That Finishes the Job (v5.28.0)

### Map
- **UniFi**: sign in to the console with an API key. Its LLDP neighbours fill the links, and its nearby Wi-Fi shows in the channel view.
- **Map search in plain words** dims every other device, and **map notes** are saved one by one.
- **QR codes** are drawn by Z9 itself, not by a website.

### RMM
- **Rolling runs** wait for the real restart and say why they stopped. Schedules and onboarding rules can be paused.
- **Log alerts** read only the new lines of a file.
- **Patching on Linux** covers apt, dnf, yum, apk, zypper, pacman, Flatpak and Snap, and leaves blocked updates alone.
- **Auto-assignment rules** run by themselves when an endpoint checks in.

### Monitoring
- **Configuration drift** compares the saved configuration, and the **ISP scorecard** uses your own history and speed tests.
- The **incident log** keeps an incident open until the device is back, and the **incident report** holds only what Z9 recorded.
- **Prometheus** names the NAS of every pool. **SNMP traps** are readable.
- Saved vendor integrations are polled every 15 minutes.

### Business Mode
- Works with MySQL 8 and MariaDB, tried on real servers together with PostgreSQL.

---

## 3D Printer on the Map, a Working Proxmox Connection and Devices That Keep Their Settings (v5.27.0)

### Map
- **3D printer**: the hover box and the side panel show the state, temperatures and progress of a PrusaLink printer, with files, upload, pause and stop.
- **New addresses**: when a scan finds a device at a new address, Z9 asks whether the settings should follow it.
- **Network probes**: devices at other sites follow the reports of their probe, and two sites may use the same private addresses.

### Monitoring
- **Certificate alerts** for scanned services, alerts for **critical devices** and **taken addresses**, and browser notifications while Z9 is open.
- The **expiry calendar** lists tracked certificates, domains and RMM warranties. The **path tracer**, **ARP Spoof Guard** and **Docker port map** read real data.
- **`/status`** shows your own title and your Uptime Kuma monitors.

### Automation
- **Docker & Proxmox VE Quick-Actions** have the Proxmox connection that flows and self-healing use, and ask before they stop or restart.
- **Wake-on-LAN schedules** can wake a group. **PowerShell over SSH** takes long scripts and gives real exit codes.

### Business Mode
- Accounts can be edited and turned off, the last administrator is protected, and scans and restores reach the database.

---

## Features That Do What They Say (v5.26.2)

### Security
- **Customer limits, passwords and tokens**: a role limited to some customers stays inside them, and saved passwords, tokens and webhook addresses are no longer sent to users who only read.
- **Live sessions, Quick Jobs, ComStore and LAPS** check the role, its customers and a confirmation.

### Automation
- **Flows** can be turned off one by one, wait for an approval that answers both ways, and name the block that failed. A trigger during the cooldown is not lost.
- **Device locks** are respected by the power buttons, flows and self-healing.
- **Syslog and trap rules** open a ticket or run a flow.

### Monitoring
- **Internet lines, watchdogs and linked sites** are checked by themselves. **Rack sensors** and **canary traps** send alerts.
- **Alert Routing** sends real alerts to Slack, Teams, ntfy, Gotify or Discord.
- **LLDP / CDP** asks the switches over SNMP, and UniFi consoles over their API, which devices are behind their ports.

### Backups
- The **3-2-1 check** counts only backups that were really made, and the **restore drill** opens the files a restore needs.

### Lists and comparisons, not more
- **NetBox, Snipe-IT and Atlassian JSM Assets** are compared with the map; nothing is written there. **Quarantine** can block a device on UniFi and MikroTik, and each **client network** has its own map and settings.

---

## Safer Google Drive Backups (v5.26.1)

- **Google Drive backups** are packed in a private folder on the server, and a manual upload can run at the same time as a scheduled one.
- **Flows and schedules** use the saved AI settings right after a restart, also on a server started without `DATA_DIR`.

---

## Customer Data Kept Apart, a Private CA That Works and Honest Results (v5.26.0)

### Customers and roles
- **A role limited to some customers sees only theirs** in *Search All*, *Ask My Network*, the MSP dashboard, billing, warranties, runbooks, golden templates and merged endpoints.
- **Asks first**: passkey changes, app updates, packet captures, certificates and the copy for a standby server need the Admin PIN, a passkey or single sign-on.

### Security tools
- **Private CA**: a root certificate to install on your computers, and server certificates signed with it ([manual](docs/manual/private-ca.md)). Revoking only marks a certificate in the list for now.
- **Packet capture on an endpoint** for up to a minute, with `tcpdump` or `pktmon` ([manual](docs/manual/packet-capture.md)).

### Endpoints
- **Golden templates** compare disk encryption, USB storage, waiting updates and services with what each endpoint reported.
- **Merging endpoints** can be undone from the same window.

### Overviews
- **Outage cause**: which offline device is the cause, what is cut off behind it, and what keeps going up and down. It does not hold back alerts.
- **Idle machines**: Proxmox machines and servers that are off or hardly used, without a price.
- **MSP dashboard**: contract renewals, open tickets and the patch level of the endpoints that have reported.

---

## One Hardware Page, Safer Sign-In and Deep Control That Asks First (v5.25.0)

### Hardware
- **One Hardware page** (*Settings → Hardware*): one list for routers, modems, gateways, firewalls and switches. Each device is added once with its type; its row shows what Z9 reads from it and how the last sync went, with *Sync* and *Edit*.
- **Router brands**: besides ASUS, the router card works with UniFi (with an API key made on the console, or a local admin), TP-Link Omada, FRITZ!Box, OPNsense and pfSense. Live figures come from ASUS routers only.

### Sign-in
- **Business Mode**: after 5 wrong passwords or 2FA codes an account waits longer each time. Every user can turn on 2FA for their own account.
- **Single sign-on**: the provider's certificate is checked (can be turned off for a self-signed one), a sign-in ends in the browser that started it, and only a user mapped to *Administrators* can use the built-in admin.

### Endpoints (Deep Control)
- **Asks first**: files, registry and config files, app installs, the USB guard and FileVault keys need the Admin PIN, a passkey or single sign-on, follow the RMM role and its customers, and are logged with who did it.
- **Registry / config editor**: changes one value and keeps the rest of the key; a rollback needs the previous value.
- **Files**: the list of a folder or the downloaded file appears in the window.
- **App catalog**: one endpoint, a group or all of them, with a question before more than one. Linux tries the system's own packages, then Snap and Flatpak.
- **USB guard**: Windows and Linux endpoints, with a log of USB devices that also works on Macs. Shows the state the endpoint confirmed.

### Network checks
- **Blocklists** for the public address, your domains and their mail servers: Spamhaus, SpamCop, Barracuda and, with a key, MXToolbox. A list that gives no answer is shown as such, not as clean.
- **Gateway address alarm** with *Accept the new address* for a replaced router, and **unused switch ports**, counted from when Z9 first saw a port without a link.

### Backups and reports
- **Cloud Auto** uploads the map to Google Drive every 24 hours or 7 days. The map is backed up before an import, the setup wizard, a factory reset and the enterprise demo. Without room for that backup nothing is replaced.
- **Scheduled reports** that fail are tried again after an hour, and the card shows the reason.

---

## RMM Role Checks Everywhere, RMM Messages in Every Language and a Repaired Italian Pack (v5.24.1)

### Security
- **RMM roles on every endpoint action**: *Live log tail*, *Registry*, *Isolate host*, *Deploy ransomware canary* and *Containers* need *Scripting*; local account actions need *Agent admin*; the endpoint event log search and its live stream need *View*.
- **Customer-limited roles stay inside their customers**, also for *Run on target* (a single agent or every member of an asset group) and for the event log search.

### Languages
- **RMM refusals in all 31 languages**: a missing role or permission, a customer outside the role, Identify Host on a non-Linux endpoint and the Mac Remote Desktop agent version say why in the screen's language, and name Z9 Control Center.
- **Italian repaired**: the Italian pack shows its accented letters, symbols and icons again, and about 260 icon labels that never matched now show in Italian.

---

## DNS Zones & Certificates, Working Flow Schedules and One Store per Feature (v5.24.0)

### DNS zones and certificates
- **DNS Zones** (*Settings → Security*, module `dns_zones`): manage zones for Cloudflare, Hetzner, AWS Route 53, DigitalOcean, Porkbun, PowerDNS, BIND / RFC 2136, Azure DNS, Google Cloud DNS, Linode / Akamai, OVH and other DNSControl providers. Edit records (SRV with priority, weight and port, CAA with a tag picker), import BIND zone files, preview the diff and push. A push asks first and keeps records Z9 does not list, unless *Full sync* is ticked. Needs `dnscontrol` on the server; not yet tested against real providers.
- **ACME DNS-01 certificates**: Let's Encrypt certificates over DNS-01 with lego and the same provider credentials, after the admin accepts the Let's Encrypt terms. Checked every 12 hours and renewed before they expire; issued names are added to the TLS Radar. Pushes and certificate runs are written to the audit chain.

### Automation
- **Flow schedules**: the *Schedule (Cron)* block takes standard 5-field cron with ranges, lists, steps and day or month names (`30 18 * * 1-5`, `0 9 * * SAT,SUN`). Times are the server's local time. See [the manual page](docs/manual/flow-schedules-and-ai-build.md).
- **AI Build**: describe a flow in a sentence and the Local AI model (or, without one, a built-in keyword builder) draws it. A time stated in the sentence is always the one used. The result says when the built-in builder made it.
- **AI answer language**: AI Build, the executive summary, the incident report and the diff/CVE explainer answer in the *AI Response Language* set in Settings, or on *Auto* in the language the screen shows.

### One store per feature
- **Maintenance windows**: the NOC card, the RMM calendar, *Planned Maintenance Windows* and the agent's weekly windows edit the same windows; a window can target a map device by IP, ID, CIDR, or a device or room by name.
- **NetFlow**: one collector feeds the Infra, Stats and RMM cards and keeps its flows across a restart. It decodes NetFlow v5, v9 and IPFIX (UDP 2055) and sFlow v5 (UDP 6343).
- **VPN**: one peer lookup, one Tailscale key and one "online" rule for the overlay card, VPN Mesh, the map sync and the inventory.
- **Also one store each**: config backups, WAN speedtests, time travel (live map, snapshots and Git backup commits in one view), and runbook incidents in the incident log, which can close every resolved incident at once.

### Security
- **Business Mode's first admin gets a random password**, shown once; `admin` / `admin` is refused.
- **Re-entrant settings lock**: one request to the public flow webhook can no longer hang the server.

---

## Passkey Step-Up, LAPS, Patch Safety, Probe Alerts & WebRTC Remote Desktop (v5.22.0 – v5.23.0)

### Step-up verification
- **Passkey / YubiKey step-up**: register a passkey or YubiKey under *Settings → Security & API* (Step-Up card), then confirm step-up by touching the key: leave the PIN empty when asked. With no Admin PIN or SSO set up, the key alone confirms step-up, and registering a key turns step-up on.
- **Verified signatures**: registration stores the key's public key from the attestation, and every step-up signature is checked against it, together with a one-time challenge, the page's origin, the RP ID of the address in use and a sign count that has to move forward. ES256 (YubiKeys and most passkeys), EdDSA and RS256 (Windows Hello) keys are supported, checked in pure Python (`z9_webauthn.py`).
- **Where it works**: over HTTPS (or on localhost), on a host name rather than a bare IP address, and on the address the key was registered on. Keys registered before 5.22.0 are marked *remove and register again*.

### RMM
- **LAPS escrow waits for the endpoint**: a rotated password replaces the escrowed one only after the endpoint ran the change without error; a failed rotation keeps the old password, and *Reveal* shows both while a rotation is in flight. The new password appears as `********` in command lists, logs and the API answer. Rotate and Reveal need step-up.
- **Patch auto-approval installs only what it approved**: it reads the agent's own update scan, skips blocked updates and counts delay windows from when Z9 first saw an update. Automatic installs run only after an admin ticks *Install approved updates automatically* in Patch Policies (checked every 15 minutes).
- **Your patch rules come first** (v5.23.0): user rules are checked before the built-in *Auto-Approve Security & Critical Updates* and *Hold Feature Updates* rules, which act as a fallback. ▲ / ▼ set the order; the first matching rule wins.
- **Custom probes that alert** (v5.22.1): SNMP OID, TCP port and HTTP(S) URL probes with Warning and Critical thresholds (above or below) and a sustained time. A probe that stays past a threshold, or gets no answer, opens one PSA ticket that closes when it is OK again.
- **ComStore asks first** before *Queue* installs an app on every online endpoint.
- **Remote Desktop file drop**: files up to 12 KB go straight to the remote user's Desktop; larger files (up to 25 MB) open the file manager with the files and the Desktop folder already chosen. Scripts over the server's 24,000-character limit are refused instead of cut off.
- **Remote Desktop frame rate** (v5.22.1): pick 10, 30 or 60 FPS in the toolbar; the status pill shows the measured rate. With a hardware H.264 / VP8 / VP9 encoder (ffmpeg on the endpoint) the agent sends up to the chosen rate.
- **WebRTC Remote Desktop, off by default** (v5.23.0): the native agent can stream H.264 over a direct WebRTC connection. Turn it on in *Settings → MSP & RMM* (*Remote Desktop: WebRTC*); the browser then contacts STUN servers (Cloudflare and Google unless you set your own), which see its public IP address. Without a direct connection within about 4 seconds, the session uses the normal connection. The page part did not work up to v5.28.0. Not yet tested with a real agent.

### Agent security
- **Ed25519 can't be stripped**: once the native agent has pinned the server's Ed25519 key (at its first check-in), it refuses commands, updates and uninstall orders that carry no Ed25519 signature. The server never replaces an unreadable `rmm_ed25519_key.json` with a new key, which would lock out pinned agents, so back that file up.

---

## RMM, Remote Access, Sites & Security (v5.10 – v5.14.2)

### RMM endpoints
- **Endpoint table as the RMM start page**: sortable, with a *Columns* chooser (antivirus, disk encryption, full OS build, customer, site, location and more) and a search box. Network probes are rows in the same list. *Reboot pending* is shown next to the endpoint's name.
- **Endpoint page**: opens full width with back, previous and next. It shows hardware, disks and other mount points with fill bars, installed apps, missing updates, *Upcoming runs* for the next 14 days (scripts, flows, OS and app updates, log scans, maintenance windows), and the command history (10 per page, the last 100 kept per endpoint, queued commands can be cancelled).
- **Installed apps** per endpoint (Windows registry, dpkg/rpm/apk, Homebrew, macOS apps), with silent uninstall after step-up verification. The agent itself is protected.
- **Refresh on every endpoint**, also read-only ones (Remote Exec off): the agents run their own read-only inventory and update scans when the server asks. Missing updates are checked every 4 hours and the software inventory every 8 hours. New endpoints get a first software, disk and encryption scan.
- **Commands start right away**: agents keep a wake connection to the server, so a queued command, restart, Remote Desktop or terminal session starts within a second or two instead of at the next check-in.
- **Restart button** on the endpoint page (60 seconds' delay, so the result is still reported), with fresh step-up verification.
- **Third-party app patching** that updates apps on demand and on schedule, only where they are installed; each app can be set to auto-update or never, and each endpoint can opt out.
- **Custom log-file rules** scan every matching endpoint on their interval, Macs included.
- **Role editor** for existing roles with all 10 permissions and the customer, tab and side-panel pickers. Roles limited to some customers are checked on every request that names an endpoint.

### Remote access
- **Remote Desktop for Windows and macOS**: type straight on the remote screen (Unicode, so the remote keyboard layout does not matter), clipboard both ways, Ctrl+Alt+Del, quality setting (Low, Balanced, High, Full), fullscreen with a hidden top bar. About 8 fps while you work.
- **Mac Remote Desktop** without paid code signing: the Mac user allows the session, the window shows the technician the steps for *Screen Recording* and *Accessibility* under *Privacy & Security* and lists what is still missing, and the session waits at the login window when nobody is signed in.
- **Command Prompt and PowerShell tabs** next to the Windows desktop, running as SYSTEM, and a root *Terminal* tab on Macs.
- **Virtual display option** for Windows computers without a monitor (headless servers, VMs, mini PCs).
- **Web Terminal** for Linux and macOS is a real terminal: colours, full-screen programs (`top`, `htop`, `nano`, `vim`, `tmux`), scrollback and copy and paste. Macs without python3 get an *Install python3 on this Mac* button.
- **Process panel** in Remote Desktop and the Web Terminal, closed by default: Task Manager on Windows, a `top`-style view on Linux and macOS, sortable and filterable, with *End task* and an auto-refresh checkbox.
- **File manager** (*Files* on the endpoint page, in Remote Desktop and in the Web Terminal): copy files both ways between this computer and the endpoint's drives and folders.
- **Golden endpoint templates** (Audit): how endpoints should be set up (disk encryption, USB storage, waiting updates, services that must run), which ones differ, and a fix for USB storage and updates.
- **Merge duplicate endpoints**: combine a re-enrolled endpoint with its old record or link it to a map device, with undo.
- **Copy for a standby server**: the map, endpoints, tickets and golden templates as one file, taken and loaded by hand by an administrator.
- **Session log & recordings**: one searchable log, also per endpoint, of recorded Web Terminal sessions (playable in the browser), manual script runs with their output, and Remote Desktop access (who, when, how long, reason, consent, and the picture when recording is on).
- **SSO as step-up verification**: Remote Desktop, the Web Terminal, scripts and restarts can be confirmed by signing in again at the identity provider instead of with the Admin PIN (since v5.22.0 also with a passkey or YubiKey).

### Agents & deployment
- **Native agents** for Windows (a real Windows service, `LANNOCAgent`), Linux x86_64, aarch64 and 32-bit Raspberry Pi OS (`armv6`, including the Pi Zero), and macOS (Apple Silicon and Intel). For Group Policy, Intune and SCCM there is an [MSI](docs/manual/windows-agent-msi.md).
- **Python agent with a one-line installer** for Linux devices without a native build (MIPS, PowerPC, RISC-V, old distributions, routers with Python 3.6+).
- **Enrollment tokens**: single-use (15 minutes, listed and revocable), mass deployment (1 hour to 1 week, with an enrolled-device count) and without expiry for Autopilot, Intune and Jamf.
- **Installers check their own setup**: the Windows PowerShell installer stops with a clear message when it is not run as administrator, and the agent's data folder is locked to SYSTEM and Administrators. The macOS installer sets up python3 (Command Line Tools or Homebrew).
- **Windows Update search** on the agent right after start and every 6 hours, also without remote script execution.

### Sites, customers & the Devices view
- **One site list for all of LAN NOC**, built from map devices, networks, RMM customers and endpoints, probes and sites created by hand, with *+ Create new site…*. LAN NOC no longer makes up sites such as "HQ".
- **Customer and site as separate fields and columns**, for MSPs: in the RMM endpoint list, in Devices, on the endpoint page and in the map's *Edit Device*.
- **Location for RMM endpoints**: site, building, room / zone and floor / level, set by hand or taken from the linked map device.
- **A page for each network probe** with what it reports (subnet, hosts found and online, matched to the map, last scan) and its customer, site and notes.
- **Devices view** with site, building, room, floor and customer columns, a *Columns* chooser, sorting by column header and its own search box.

### Nokia & SNMP
- **Nokia SR OS / SAS-OS over SNMP** (7210 SAS, 7250 IXR, 7705 SAR, 7750 SR, 7450 ESS): model, release, ports, service monitoring from the TIMETRA MIBs, and every map device linked to the exact port it is plugged into (MAC table, ARP and LLDP).
- **Decoded SNMP traps** (v1 and v2c, informs answered), with Nokia TIMETRA notifications named, and an *SNMP Trap Received* trigger in Automation (OID prefix, source IP, minimum severity and text).

### Users & interface
- **Language, date style, clock and time zone per user** for users with their own account (Business Mode or SSO).
- **Interactive tour** with Devices and RMM steps that follows the tab bar and starts once after the setup wizard.
- **Tidier menus**: the toolbar *Map tools* menu, *Search All* in the toolbar, a grouped Sync menu that only lists integrations that are set up, and a tab bar that scrolls in narrow windows.
- **Context-Aware Help (`?`)**: Plain-language practical guides that automatically follow the active tab, sub-tab, modal, all 16 Settings categories, selected device, and Wallboard, with unified search across every guide.

### Security
- **Admin PIN or sign-in required** on about 40 more routes that change settings, the map or endpoints, and *Require login* covers POST requests too.
- **Read-only guest links** can only read the map, history, racks, branding and the status page; the map opens read-only from the link. A link ends after the time you choose.
- **Security headers** (`nosniff`, `X-Frame-Options`, `Referrer-Policy`, HSTS when HTTPS is on), checked redirects, verified Windows self-updates (SHA-256 sums from trusted GitHub hosts) and TLS handshakes with a timeout.
- **Injection and XSS hardening** across SSH/SCP, `iperf3`, printing, config-backup diffs and the map's links and labels.

---

## 1. Topology Mapping, Discovery & Editing

- **Unified Front-Page Omni-Search (`Ctrl+Shift+F` / `Search All`)**: Searches simultaneously across Topology Devices, RMM Endpoints, MDM Devices, Tickets & Change-Requests, Warranties, Knowledge Base, Automation Flows, Alerts, Customers/Sites, and Settings Cards with instant grouped results and 1-click jump; map toolbar filter clearly labeled **"Filter by IP, MAC, Vendor..."**.

- **Interactive Canvas Editor**: Drag nodes with 10px grid snapping, zoom/pan with mouse wheel or floating `+` / `−` buttons, `Fit View`, clean **2-tier non-scrolling topbar** (`Sync ▾`, `Edit ▾`, `View ▾`, `Export ▾` dropdown menus + context-sensitive filter sub-bar), Search (`IP`, `MAC`, `vendor`, `name`, `notes`, `online`/`offline`), Room filter with **`🎯 Only Room` isolation mode** (hides all other rooms instead of just dimming), Category filter, Online/Offline status filter, and `Hide Wi-Fi/Unconfirmed` links toggle. Smart-home devices sit in their own sub-map unless **`📡 Show Zigbee on LAN Map`** is on.
- **Smart Device Merge & Unmerge**: Automatically detects close/similar device names (e.g., randomized-MAC phone duplicates) with a **"Do you want to merge these devices?"** comparison popup (`⇄ Swap Primary`, `🔀 Merge`, `✕ Ignore`), plus a **🔀 Device Merging & Duplicates** Settings card and Inspector box supporting manual merge and full reversible **`↩ Unmerge`**.
- **Settings follow a device to its new address**: when a device has moved and a setting still has its old address, Z9 asks whether to change the setting too. The [manual](docs/manual/mac-address-binding.md) lists what follows a MAC address (`modules/map/z9_moved_device.py`, `z9-moved-device.js`).
- **Fast Quick-Scan Discovery**: Parallel ICMP ping sweep + ARP / `ip neigh` table inspection (with dual-NIC multi-MAC merging and numerical IP sorting) plus a floating **🆕 New Unmapped Devices** tray showing hostname, vendor, `[country]`, MAC, IP, and one-click **＋ Add to Map**.
- **Interactive Wiring**: Click-to-connect mode, connection type selector (`1GbE Ethernet`, `PoE`, `2.5GbE`, `10GbE Copper / DAC`, `10G Optical / SFP+`, `Mesh Backhaul`, `VM / Virtual Bridge`, `Wi-Fi`, `Zigbee / Matter`, `WAN`, `Inferred`), and one-click **🔀 Insert Unmanaged Switch Here** splitting any link cleanly.
- **Undo / Redo (`Ctrl+Z` / `Ctrl+Y` / `Ctrl+Shift+Z`)**: 35-step in-memory snapshot stack covering node moves, edits, deletions, connections, photo and floor plan changes, walls, and auto-layout runs. What a scan or another person changed in the meantime stays.
- **Box Multi-Select & Align Tools**: Toggle **⬚ Select** or hold `Shift + Drag` to marquee-select multiple devices, drag them together as a group, and align left/top or distribute horizontally/vertically via the floating `#multi-select-bar`.
- **Saved Camera Bookmarks, Non-Overlapping Legend & Auto-Layout**: Docked bottom-left view pills (`Full Map`, `Rack / 10G Lab`, `Office`, `Living Room`, **`🎯 Only Room` toggle**, plus user-saved custom views in `localStorage`) stacked cleanly above a collapsible Legend (`Legend ▾`), and one-click **Hierarchy Tree** / **Room Grid** auto-arrangement.
- **Inventory Table View (`Inventory Table` tab)**: Sortable tabular inventory with device icons, room, IP(s), MAC, uplink & Wi-Fi RSSI badge, Online/Offline pill, clickable service URLs, and clickable `📷` hardware photo lightbox triggers.

- **Sagemcom F-3896 Cable Modem Integration (`sagemcom_client.py`)**: Zero-dependency Sagemcom `/ws` JSON-RPC client (SHA-512 / MD5 challenge-response login) pulling DOCSIS downstream/upstream channels, SNR (dB), power levels (dBmV), uncorrectables, firmware, and uptime onto the modem node and Inspector.
- **UniFi Controller / TP-Link Omada / AVM Fritz!Box Router Adapters**: Extended `#set-router-type` and `fetch_alt_router_test()` in `z9_alt_router.py` alongside MikroTik & OPNsense/pfSense (including UniFi OS `/api/auth/login` + legacy `/api/login` client & PoE draw test).
- **Live Bandwidth Badges & Sparklines on Links**: Renders inline `↓ RX / ↑ TX Mbps` throughput badges and mini 28×10px SVG sparklines on WAN, modem, and host metric links in `network-map.html` via `modules/map/z9-live-feed.js`.
- **Philips Hue Bridge Integration (`hue_client.py` + `z9-hue.js`)**: Zero-dependency local integration with Philips Hue Bridge discovery (`discovery.meethue.com` + SSDP fallback), physical Link-button pairing (`POST /api`), CLIP API v2 device/room/light/connectivity/battery sync with motion, contact and temperature sensors, Zigbee Sub-Map & Battery Lens support, and Settings card (`Discover`, `Pair`, `Save`, `Test`, `Sync`, `Remove Synced Sub-Devices`).
- **41-Language Switcher (in ⚙️ Settings)**: Translates main tabs, toolbar menus, filter dropdowns, View menu options, table headers, modals, HUDs, badges, onboarding wizard, and inspector titles across **41 languages**, each with every text with PIN-free live switching.
- **First-Run Onboarding Wizard & Demo Mode (`z9-onboarding.js`)**: Guided initial setup with language/theme selection, detected subnet preview, **Load Example Network (Demo)**, **Scan My Network Now** (with animated progress bar & OS-tools fallback), or **Start With Blank Map**. Subnet, router and database are checked before anything changes. Plus a persistent topbar **Demo Mode** switcher pill.
- **SNMPv1/v2c Health & Custom Per-Device OID Queries (`snmp_client.py`)**: Zero-dependency BER/UDP SNMP poller fetching `sysName`, `sysDescr`, `sysUpTime`, and `IF-MIB` interface up/total counts, plus a **Settings → 📡 SNMP Health & Custom Queries** builder to add, test, and poll custom OIDs per device (e.g., MikroTik temperatures, switch counters, NAS stats) with live results shown in the Device Inspector.
- **HP iLO RESTful API / Redfish Integration (`ilo_client.py`)**: Zero-dependency HPE iLO 4 / iLO 5 / iLO 6 Redfish client (`/redfish/v1/`) pulling server model, iLO firmware, power state, health, CPU/RAM summary, inlet/max temperatures, fan count, and power draw (W) into Settings test/sync and the Device Inspector.
- **Dedicated Zigbee & Matter Tab (`📡 Zigbee`)**: Lists all Zigbee and Matter devices (`DIRIGERA`, `Hue`, `Homey`, `Home Assistant`) with protocol/hub, room, online/offline status, battery percentage, state/LQI info, and one-click `Inspect` jump to the map.
- **Default View, Save View as Default & Restore Layout**: **`↺ Default View`** restores your saved pan/zoom (plus pre-arrange node positions & floorplan visibility after **Auto-Layout** or **Arrange Rooms + Fit Floorplan**), **`📌 Save View as Default`** saves your custom default with overwrite confirmation and Admin PIN lock protection, and **Hierarchy Tree** auto-layout adapts cleanly between 21:9 ultrawide and 16:9 screens while excluding hidden Zigbee/Matter nodes from both `Fit View` and the **Minimap**.
- **Backup Snapshot Download, Inline JSON Import & Speedtest Tracker Toggle**: Download individual backup snapshots directly from **Settings → Topology Backups** (`GET /api/backups/download`), import `.json` topologies from the same box (checked, and only after a question), and optionally route the Stats **Run Speedtest** button (download + upload) through your **Speedtest Tracker** API.
- **MikroTik SwOS Multi-Switch Integration (`swos_client.py`)**: Zero-dependency HTTP Digest client (`/sys.b` & `/link.b`) supporting multiple SwOS / SwOS Lite switches (CSS326, CRS3xx, RB260GS) with **+ Add Switch**, per-switch Test/Sync, board/version/temperature telemetry, and live port states/speeds rendered directly in the **Switch Patch Panel**.
- **MikroTik RouterOS Integration (`routeros_client.py`)**: Multi-device RouterOS support via both **v7+ REST API** (`/rest/...`) and **classic Binary/TLS API** (`:8728`/`:8729`) pulling identity, board, version, uptime, CPU/RAM, and interface states into the Inspector and Switchpanel.
- **Zyxel Nebula Open API (`nebula_client.py`)**: Connects to `api.nebula.zyxel.com` via `X-ZyxelNebula-API-Key` and Organization/Site IDs to sync Nebula-managed switches, gateways, and APs onto matching topology nodes.
- **HPE ArubaOS-Switch & Aruba Central (`aruba_client.py`, `aruba_central_client.py`)**: Multi-switch **AOS-S REST API** (`/rest/v7/login-sessions`, `/ports`, `/poe/ports`) with live Switchpanel port/PoE rendering, plus **Aruba Central REST API** (`/monitoring/v2/aps`, Bearer token + OAuth2 refresh) for Access Point firmware, site/group, CPU, and client counts.
- **Server-Persisted UI Preferences (`uiPreferences`)**: Saves **Default View**, color theme, and language into `/data/settings.json` alongside integration credentials so preferences survive Docker container updates and work across browsers.

---

## 2. Visualization & Map Lenses

- **8 Color Themes**: **Charcoal** (default), **Navy**, **Nordic**, **Graphite** and **Fjord** are dark; **Light**, **Slate** and **Paper** are light. They are applied seamlessly across the canvas, overlays, tables, charts, and exported SVGs.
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
  - Syncs sub-devices as toggleable child nodes under the DIRIGERA hub with purple dashed `Zigbee / Matter` links (plus native `Zigbee / Matter` link support for manually adding per-room devices like Nedis thermostats).
- **Internet-Aware WAN & Cable Modem Status**: Checks actual public internet reachability (`1.1.1.1` / `8.8.8.8` ICMP/TCP + ASUS WAN state) so ISP/WAN and cable modem nodes only go offline when the internet connection is disconnected.

---

## 4. Device Identification, Custom Icons & Hardware Photos

- **MACLookup.app API v2 Integration (`maclookup.app`)**:
  - Toggleable on/off in **⚙️ Settings** (**ON** by default), with scan auto-enrichment toggle, configurable cache TTL (`1–365` days), optional legacy API key support, manual per-device **🔍 Lookup MAC** / **↩ Set Vendor**, batch **Enrich All Devices Now**, and interactive **Lookup Test**.
  - Persistent exact-MAC + IEEE prefix (`mac-cache.json`) caching, randomized-MAC short-circuiting, polite pacing, HTTP `429` `Retry-After` backoff, and offline `OUI_MAP` fallback.
- **Built-in Vector Icons & Custom Icon Upload**:
  - Per-device **Device Icon** selector (and Add Device picker) with **63+ built-in brand SVG icons** (including Google Cloud / GCP, Azure, AWS, Cloudflare, Tailscale, PostgreSQL, Syncro, Datto, Ansible, Genexis, Inteno, AirLink, ASUS, IKEA DIRIGERA, Switch/RJ45, Raspberry Pi, Tux, Windows, Apple, Android, Google, Prusa, PlayStation, Nintendo, DNA, and more), category emojis, and **⬆ Upload Custom Icon**.
  - Automatically resizes uploaded PNG/JPG/WebP/GIF files to `64×64` PNG and strips `<script>` / `foreignObject` / event handlers from uploaded SVGs before embedding in `topology.json`, plus a **Custom Device Icons Library** manager in Settings.
- **Upload Device Photo / Hardware Image**:
  - Upload real hardware photos from any Device Inspector (client-side resized to max `1200px` JPEG and stored under `/data/images` with offline fallback) to easily identify switches, patch panels, and IoT hardware, complete with a full-screen **Photo Lightbox** from both the Inspector and Inventory Table (`📷`).

---

## 5. Operations, Alerts, Backups & Security

- **UI-Driven Settings Tab (`⚙️ Settings`)**: Manage ASUS router host/port/HTTPS/TLS/password, live test (`/api/asus-test`), auto-scan interval, live telemetry poll rate, MACLookup config, integrations, webhooks, floorplan overlay, snapshots, custom icons, and Admin PIN live without editing files or rebuilding Docker.
- **Webhook Notifications**: Cooldown-aware alerts via **Discord**, **Slack**, **Telegram**, **Pushover**, **Home Assistant**, or **Generic JSON**, tried again while the service cannot be reached, triggered on unknown MACs, **Critical Device (`node.critical`)** outages, WAN down and restored, AiMesh roaming, or service failures, with an inline **Send Test Alert** button.
- **Topology Snapshots & Scheduled Auto-Backups**: Rotates up to `10` snapshots in `/data/backups/` automatically on topology saves (and optional `24h` / `7d` schedules), with safe one-click restore (automatically backing up current state first).
- **Rich Export & Actions**: Export the map/inventory as **🖼 SVG**, **📸 2× Hi-DPI PNG**, **⬇ JSON**, **📄 CSV**, or **📝 Markdown** documentation, copy SSH/RDP commands, open Quick Access web UIs, and send **⚡ Wake-on-LAN** UDP magic packets.
- **Read-Only Viewer Mode & Admin PIN Lock**: Salted 200k-iteration `PBKDF2-SHA256` PIN in `settings.json`, `24h` `X-Z9-Token` session auth enforcing `401` on mutating admin routes, strict `STATIC_ASSET_ALLOWLIST` blocking access to server scripts/configs/secrets, and a one-click lock/viewer toggle (`#btn-auth-lock`).

---

- **Home Assistant Nedis Thermostat & Matter mDNS Sync (`🏡 Sync Home Assistant`)**: Zero-dependency Home Assistant REST integration (`/api/states`) pulling per-room `climate.*` thermostats (current/target temperatures, HVAC state, battery) into room nodes (rooms from Home Assistant's own areas with an administrator's token), by hand or during status scans, plus UDP `224.0.0.251:5353` mDNS discovery for `_matter._tcp` and `_meshcop._udp`.
- **Full Rack & Switch Port Elevation (`🗄 Rack` tab)**: Side-by-side 19"-rack chassis view across all routers, managed/unmanaged switches, and patch panels with color-coded port LEDs (`10GbE`, `2.5GbE`, `PoE`, `1GbE`, `Offline`, `Free`) and one-click map jump.
- **Critical Infrastructure Uptime (`24h / 7d`)**: Computes rolling 24-hour and 7-day uptime percentages from `history.json` for WAN, modem, router, and critical homelab servers.
- **Portable `.zip` Backup Bundle (`📦 Export Bundle` / `📥 Import Bundle`)**: One-click `.zip` export & restore bundling `topology.json`, `images/`, `mac-cache.json`, and `history.json`. The current map is backed up first.
- **Audit Bundles from Sites Without Internet**: Export the audit log, open tickets, devices and key numbers of a site to a file, and read them in your main Z9. A checksum shows that the file arrived whole; it is not a signature.
- **Multi-Room Wallboard URLs & Auto-Tour**: Launch isolated rooms via `#wallboard&room=Office` or auto-cycle through all rooms via `#wallboard&cycle=20` and the **`🔄 Auto-Tour`** strip button.
- **Wi-Fi AP Coverage Rings (`📶 AP Rings`)**: Toggleable concentric 5 GHz (`200px`) and 2.4 GHz (`340px`) coverage rings around every online router and access point.
- **Docker Container Discovery (`🐳 Discover`)**: Inspect running/stopped containers (`name`, `image`, `state`, published ports) on any server/PC/router node via `/var/run/docker.sock` or TCP `:2375` (`POST /api/docker-containers`).
- **Traceroute & LAN Speed Test**: Hop-by-hop **`🛣 Traceroute`** and HTTP throughput + `iperf3` (`:5201`) **`⚡ Speed Test`** diagnostics directly inside the Node Inspector.
- **24h Time-Lapse Replay Scrubber (`⏮ Replay`)**: Interactive timeline slider (`z9-replay.js`) with play/pause and speed controls (`1x`/`2x`/`5x`) reconstructing past online/offline device states from `history.json`.
- **Unknown MAC Watchlist & One-Click Approve**: Clickable `⚠ unapproved` counter in the map stats pill plus an **`UNAPPROVED DEVICE`** banner and **`✅ Approve & Trust`** button in the Inspector.
- **PWA & Mobile Companion Layout**: Installable web app manifest (`manifest.json`) and responsive `<=768px` bottom-sheet Inspector drawer.
- **Multiple Floors & Buildings**: Assign `building` and `floor` metadata per node, filter via `#filter-floor`, and visualize multi-floor rooms at distinct vertical elevations in **🛸 3D Flyby** (`z9-flyby.js`).
- **Multi-Subnet / VLAN Tags & Lens**: Tag nodes/links with `vlan`, highlight VLAN topology with the **`🏷 VLANs`** lens (`#viz-lens`), and switch across auto-detected `/24` subnets in **🔢 IPAM**.
- **Interactive Floorplan Walls & Wall-Attenuated AP Rings**: Draw concrete/drywall wall segments (`🧱 Draw Wall`) directly on the canvas so AP coverage rings ray-cast and attenuate realistically through walls.
- **Docker Compose Stack Grouping**: Groups discovered containers by `com.docker.compose.project` stack in the Node Inspector.
- **Golden Baseline & Drift Diff (`📏 Baseline Diff`)**: Pin a Golden Baseline (`baseline.json`) and compare missing/added nodes, IP, MAC, port, room and VLAN changes, and link drift.
- **TLS Certificate Expiry & HA Sensor Publishing**: Displays HTTPS certificate days-remaining (`🔒Nd`) on probed services and publishes online/offline/WAN sensors to Home Assistant once per click (`📡 Push Z9 Sensors`, needs an administrator's token).
- **Per-Floor Floorplans & Floor Tabs**: Assign distinct floorplan images per floor (`meta.floorplans[floor]`) and switch floors via quick `#floor-tabs-bar` pills.
- **Concrete / Drywall Material Picker & Click-to-Delete Walls**: Toggle wall attenuation material (`Concrete -42%` vs `Drywall -18%`) and click individual walls in Draw Wall mode to delete them.
- **WireGuard / Tailscale VPN Peers (`🛡 VPN Peers`)**: Discover active WireGuard or Tailscale peers (`POST /api/vpn-peers`) and add remote endpoints to the map.
- **Pi-hole / AdGuard DNS Guard Telemetry**: Configure Pi-hole (6 or newer) or AdGuard Home in Settings to display queries, blocked count, and block rate in **📊 Stats**.
- **NUT UPS Monitoring (`🔋 Query :3493`)**: Query Network UPS Tools daemons for battery %, runtime, load %, watt draw, and `OL`/`OB` status.
- **Scheduled Auto-Baseline Drift Alerts**: Optionally fire webhook alerts after quick-scans and hub or router syncs, once a day per drift, whenever `topology.json` drifts from `baseline.json`.
- **Printable Patch-Cord Cable Labels (`🏷 Print Cable Labels`)**: Generate a print-ready wrap-around cable label sheet from confirmed links and switch port assignments, with a lasting cable ID (automatic or your own) and a QR code that opens the cable.
- **Multi-Windows SSH PowerShell Metrics**: Configure one or more Windows Server/PC hosts (`:22` OpenSSH + `Get-Counter`/`Get-CimInstance`, with `:9182`/`8085` fallback) and inspect CPU %, RAM %, all fixed drive letters (`C:`, `D:`, …), and critical Windows services (`sshd`, `LanmanServer`, `docker`, etc.), plus an inline **❓ Windows Setup Guide**.
- **TrueNAS SCALE WebSocket API, App Discovery & Scrub/Disk Health**: Connects via TrueNAS 25.x+ JSON-RPC 2.0 (`/api/current`) or legacy REST to report CPU load, temperature, pool sizes/free space, scrub errors, physical disk count, and installed Docker Applications (`app.query`) with clickable web URLs and update badges.
- **Reorganizable Stats Grid & Host Widgets**: Drag-and-drop or `◀`/`▶` reorder cards in **📊 Stats** (persisted in `localStorage`) including dedicated **🗄️ TrueNAS Pools & Load** and **🪟 Windows Server Hosts** cards.
- **🚀 Apps Launcher, 📄 Health Report & Power Actions**: Topbar **🚀 Apps ▾** quick-launcher for discovered container & service URLs, printable **📄 Health Report**, and PIN-protected **🔄 Reboot / ⏻ Shutdown** controls for Windows & TrueNAS nodes.
- **Zigbee / Matter Sub-Maps & Wallboard Auto-Switch**: Collapses smart-home sub-devices into clickable **`📡 Zigbee Devices`** & **`🌐 Matter Devices`** group boxes on the main map (or show inline via **`📡 Show Zigbee on LAN Map`**), opening dedicated protocol sub-maps (with Wi-Fi circles auto-hidden) and optional Wallboard auto-cycling (`#wallboard&maps=20`).
- **Battery & Mesh Lens, PoE Budget Tracker & Quick Templates**: **`🔋 Battery & Mesh`** lens, switch PoE wattage budget & draw tracking, 1-click **Add Device** templates (`Pi`, `VM`, `Docker Host`, `Smart Plug`), **⚡ ISP Speedtest** history card, **☁ Cloud Backup (Google Drive)**, and a built-in **❓ Help & URL Flags** reference modal.
- **External REST API v1, Prometheus `/metrics` & Static API Keys**: Generate revocable `lm_...` API keys (`X-Api-Key` / `Authorization: Bearer`), scrape Prometheus `/metrics` for Grafana, browse OpenAPI 3.0 `/api/docs`, and automate via `/api/v1/summary`, `/api/v1/devices`, `/api/v1/devices/{id}/wol`, `/api/v1/scan`, and `/api/v1/webhook/event`.
- **Multi-Router Selector, Digest Alerts, SSDP Discovery, Oversubscription & Calibrated Floorplan**: Choose ASUSWRT / MikroTik / OPNsense router adapter (`#set-router-type`), send on-demand homelab digest alerts (`#btn-send-digest`), inspect switch uplink oversubscription ratios, run SSDP/UPnP multicast discovery (`#btn-discover-ssdp`), and calibrate floorplan `pxPerMeter` for real-world 10m / 18m AP coverage rings (`#btn-fp-calibrate`).
- **📡 Wi-Fi Floorplan Planner (`#btn-wifi-planner`)**: Interactive floorplan canvas to drag-and-drop routers and AiMesh APs onto their physical rooms (`fpX`, `fpY`, persisted to `settings.json`) and preview live 5 GHz / 2.4 GHz coverage circles independently of diagram layout.
- **Athom Homey Pro Local API (`homey_client.py`)**: Zero-dependency integration in Settings & Stats (`/api/homey/test`, `/api/homey/sync`) syncing Homey Pro zones, devices, protocol, battery and online state, by hand or during status scans.
- **Categorized Settings & Enable Integration Toggles**: Organized Settings into sub-pages (`General`, `Network & Discovery`, `Smart Home`, `Hardware & Servers`, `Alerts & Backups`, `Security & Access`), added per-integration **Enable Integration** toggles (hiding disabled cards in `📊 Stats`) and **Source Device** badges on Stats cards, plus a collapsible right-hand Inspector/Overview panel.
- **v2.3.0 Extended NOC Suite (`z9-noc-suite.js`, `z9_syslog_traps.py`, `z9_config_schedules.py`, `z9_vendor_clients.py`)**: Includes `Ctrl+K` Command Palette, Deep/Slow 1–65,535 Port Scanner, Latency Sparklines, Rogue MAC Watchdog, SNMP Interface Bandwidth, Maintenance Windows, Uptime/Incident Timeline, UPS/Power (`NUT`, `SNMP UPS-MIB`, `APC PowerNet-MIB`, `apcupsd NIS`, `APC Smart Protocol kirbah/apc-ups`), Proxmox VE & Saved Vendor Auto-Polling every 15 minutes (`TP-Link`, `Netgear SOAP`, `Linksys JNAP`, `FortiGate`, `ZTE Goform`, `Huawei HiLink`, `HomeKit HAP`), UDP Syslog (`:5140`) & SNMP Trap (`:1620`) Receiver, Cable Path Tracer & Rack Power Tree, DHCP/IP Conflict & DNS Explorer, Scheduled Config Backups + Drift Alerts, Firmware check against a short list of old versions, Saved Views/Kiosk, RBAC Read-Only Guest Links, Custom Theme Color Editor, and In-App Custom UI String Overrides.
- **v2.4.0 Homelab & Enterprise Suite (`z9_racks.py`, `z9_containers.py`, `z9_wake_schedules.py`, `nokia_client.py`, `z9-rack-designer.js`, `sw.js`)**: Adds **Visual 10" Homelab Mini-Rack & 19" Standard Rack Elevation Designer (`4U`–`42U`)** with Wattage/BTU rollup, **Docker / Kubernetes / TrueNAS SCALE Apps** live container discovery, **Nokia NSP RESTCONF & SR Linux JSON-RPC Switch API** (`nokia_client.py` + Nokia SVG logo, **55+ built-in brand SVG icons**), **Scheduled Wake-on-LAN & Power Groups**, **iPerf3 LAN Throughput & Multi-Host Mesh Latency Matrix**, **Expiry Calendar for Certificates, Domains & Warranties**, and **Mobile PWA (`sw.js`) + Pinch-to-Zoom/Pan Touch Gestures & Mobile Bottom Nav**.
- **v2.7 – v2.9 Unified Rack Studio, DNS Guard, Heat-Lines & Homelab Runbook Suite (`z9_dns_blockers.py`, `z9_health_score.py`, `z9-dns-blockers.js`, `z9-map-hover.js`, `z9-device-runbook.js`)**:
  - **Unified `🗄 Rack` Studio**: Switch Port Elevation (default) + Multi-Cabinet 10"/19" Drag-and-Drop Rack Designer + `€/kWh` Power Cost Estimator + **`＋ Add to Rack`** & expandable **`▾ Devices`** + **⚡ Home Assistant Power Sensor Sync**.
  - **AdGuard Home & Pi-hole (6 or newer) Live DNS**: Real-time queries, block %, top blocked domains, top clients, and per-device DNS stats in hover tooltips.
  - **🔥 Heat-Lines & All-Device Hover Metric Tooltips**: Live link latency/throughput coloring + instant CPU/RAM/Disk/Temp/Ping/DNS hover cards.
  - **Incident Timeline & Post-Mortem Log**, **🔐 SSL/TLS Certificate Inspector**, **Ping Latency Sparkline**, **In-App "What's New" Changelog Modal**, and **Max Auto-Backup Retention**.
  - **Kubernetes Node-to-Pod Mini-View**, **TrueNAS ZFS Storage Pools Health Card** + side-by-side **TrueNAS Apps** card, **Speedtest Overlay on WAN Latency**, **Draggable Map Notes / Wall-Jack Labels**, **Printable Homelab Runbook Binder (PDF)**, **Port-Change Diff Monitor**, and **Shareable Read-Only Dashboard Profiles (`?profile=<id>`)**.
- **v3.0 – v3.1 Ansible Automation, MSP RMM & Microsoft Azure Hybrid Cloud (`z9_ansible.py`, `rmm_client.py`, `azure_client.py`, `z9-ansible.js`, `z9-rmm.js`, `z9-azure.js`)**:
  - **Full Ansible Automation Suite**: Per-device `ansible_user`/`ansible_port`/groups, Dynamic Inventory (`/api/v29/ansible/inventory?format=json|ini`), one-click Ad-Hoc Actions (`Ping`, `Gather Facts`, `Uptime`, `APT Updates`, `Reboot` with SSH fallback), built-in YAML Playbook Editor & Runner (`--check` dry-run), and **Semaphore UI / AWX API Bridge**.
  - **Syncro MSP & Datto RMM (API v2)**: Managed endpoints, online/offline & reboot-required flags, portal deep-links, and active RMM alerts on the Stats dashboard with official **Syncro**, **Datto**, and **Ansible** SVG brand icons.
  - **Microsoft Azure Hybrid Cloud (`azure_client.py`, `z9-azure.js`)**: Zero-dependency OAuth2 Service Principal + ARM REST API integration monitoring **VNets & Subnets** (with automatic local LAN CIDR overlap warnings), **Site-to-Site VPN & ExpressRoute tunnels** (status, BGP, ingress/egress bytes), **Azure VMs**, **Azure Arc hybrid servers**, official Azure SVG icon, Azure Portal deep-links, and 1-click **＋ Add to Map**.
  - **Fiber ONT, Inteno IOPSYS, Google Wifi, Huawei 4G/5G HiLink, AirLink OS, Zyxel EE3110/EE4600, TP-Link Deco, Technicolor, ARRIS, Telewell, Huawei K572 & Sagemcom F-3896/F-3890v3/F-266/F-5670 (`fiber_ont_client.py`, `z9-fiber.js`, `sagemcom_client.py`, `z9_vendor_clients.py`)**: Full Finnish ISP & enterprise modem/ONT/cellular telemetry with **Genexis**, **Inteno**, **AirLink**, **AWS**, and **Cloudflare** SVG brand icons (**60+ built-in brand icons**).
  - **v3.3.0 Hybrid Cloud, Public IP/ASN, Smart Plug Power-Cycle, QR Stickers & Stats Grid Columns (`z9_cloud_accounts.py`, `z9_public_ip.py`, `z9_smart_plugs.py`, `z9-asset-stickers.js`)**: Adds dedicated **☁️ Cloud & Hybrid**, **🏢 MSP & RMM**, **🤖 Automation & Power**, and **ℹ️ About & Updates** Settings Hub bubbles, live **`⊞ Columns: Auto / 2 / 3 / 4`** selector in **📊 Stats** (keeping Kubernetes & TrueNAS SCALE Apps 50%/50% wide in 3-col/4-col modes), zero-dependency **AWS (SigV4 VPC/VPN/EC2)** & **Cloudflare Tunnels/DNS**, **Public IPv4/IPv6 + ASN + ISP Rotation History**, **Shelly & Home Assistant Smart Plug Power-Cycle**, and printable **Guest Wi-Fi QR cards** & **Device Asset QR stickers**.
  - **v3.4.0 – v3.4.6 Business Mode & 15-Bubble Settings Hub (`pg_client.py`, `business_mode.py`, `z9-business-account.js`)**: Zero-dependency PostgreSQL v3 wire-protocol client (SCRAM-SHA-256/MD5/TLS), optimistic `pgVersion` locking (`HTTP 409 Conflict` protection), **Users & Security Groups (RBAC)**, persistent multi-browser sessions with remote revocation, Audit Log, 1-click JSON → PostgreSQL migration, **15-bubble Settings Hub** (adding **📈 Telemetry & Metrics**, **🛡️ DNS & Ad-Blocking**, and **🏢 Business Mode**), standalone **Business Mode** bubble in the First-Run Onboarding Wizard, and official **PostgreSQL SVG icon**.
  - **v3.5.0 – v3.5.1 OIDC / SSO, Live Presence & SSE Sync, VPN Mesh, Digest & UI Polish (`z9_sso.py`, `z9_vpn_mesh.py`, `z9_digest_preview.py`, `z9-sso.js`, `z9-live-presence.js`, `z9-vpn-mesh.js`)**: Zero-dependency **OIDC / SSO** (Authentik, Authelia, Keycloak, Entra ID) with IdP group mapping, real-time **`👥 N online`** presence + SSE `pgVersion` auto-sync, **Tailscale / Headscale / NetBird** live VPN mesh peers (with **Tailscale** SVG icon — **62+ built-in brand icons**), Speedtest + Fiber ONT + Audit Log digest preview, unified themed inputs & checkbox spacing across all Settings cards, and a standalone **📶 Zyxel EE3110 / EE4600 (Local ZyOS DAL)** Settings card under **Hardware**.
  - **v3.6.0 Git-Backed Topology & Switch Config History (`z9_git_backup.py`)**: Zero-dependency REST integration supporting **GitHub**, **Gitea / Forgejo**, and **GitLab** (no external `git` binary needed) with manual push, debounced **Auto-push on Topology Save**, switch config snapshots, and clickable commit history under **Alerts, Backups & Reports**; paired with a dedicated **`dev` branch** (`ghcr.io/stsfin/lannoc:dev`) and automated GitHub Actions CI (`py_compile`, `node --check`, 31-language parity audit).
  - **v3.7.0 Google SSO, GCP Hybrid Cloud, Private Login Gate, TOTP 2FA, Git Diff/Restore, Quick-Actions & Side-by-Side Rack (`gcp_client.py`, `z9-gcp.js`, `z9_totp.py`, `z9_docker_actions.py`)**: Adds 1-click OIDC Provider Presets (**Google / Google Workspace**, **Microsoft Entra ID**, **Authentik**, **Authelia**, **Keycloak**, **Custom**) with domain filtering, admin email allowlists & branded login buttons; zero-dependency **Google Cloud Platform (GCP)** monitoring (VPC Subnets with CIDR overlap warnings, Cloud VPN Tunnels, Compute Engine VMs, GKE Clusters + **GCP SVG icon** — **63+ built-in brand icons**); **Require Login Screen (Private Mode)** enforcing auth across UI & `/api/*`; zero-dep **RFC 6238 TOTP 2FA**; 1-click **Git Backup Diff & Restore**; RBAC-gated **Docker & Proxmox VE Quick-Actions** (with the Proxmox connection that flows and self-healing use); **Side-by-Side Front + Rear Rack Designer** with cross-side drag-and-drop; unified blue/green integration status badges & `Enable Integration` toggles; and paginated Service Latency & VLAN Audit Stats cards.
  - **v4.0.0 Visual Automation, Dedicated Audit Tab, Security Watchtowers, External Secrets Bridge, Multi-Floor Risers & Mobile Quick-Actions (`z9_flow_engine.py`, `z9_secret_refs.py`, `z9_risers.py`, `z9_quick_actions.py`, `z9_arp_guard.py`, `z9-health-advisor.js`, `z9-flow-builder.js`, `z9-arp-guard.js`, `z9-secret-refs.js`, `z9-risers.js`, `mobile.html`)**:
    - **Dedicated `⚡ Automation` Tab**: Dot-grid **Visual Flow Builder** (Bash via SSH, PowerShell, Ansible, Semaphore/AWX, Smart Plugs, Docker, Proxmox, WoL, Maintenance Check, Dry-Run & Live Trace), **Inbound Flow Webhooks & Event Trigger Bus** (`/api/v41/flows/webhook/<id>`), **Secure SSH Key Vault** (`/data/ssh_keys/` + `:ro` mount auto-discovery), **Quick Remote Console & Saved Scripts Library**, and **WoL & Dependency Boot Orchestrator**.
    - **Dedicated `🛡️ Audit` Tab**: **Smart Network Health Advisor & Attack Surface Grade (`A+`–`F`)**, **3-2-1 Backup Health Auditor** (counts only backups that were really made), **SSL/TLS Certificate Watchtower**, **ARP Spoof Guard** (the address table of the Z9 server against an approved baseline or the map), **Incident Timeline & Device Runbooks**, **Executive NOC Report Builder**, **Planned Maintenance Windows**, **UPS Power Outage Simulator**, **Split-DNS Studio**, and **MSP Hardware Asset Register (CSV)**.
    - **Visibility, Secrets, Business SQLite & Mobile**: **Unified Report & Export Center**, **Visual CIDR / VLAN Subnet Planner**, **Rack Power Cost & Thermal Calculator**, **Stats Category Filter Pills**, **WAN Speedtest Tracker**, **Docker Compose & Port-Map Visualizer**, **Topology Time-Travel Slider**, **Visual Path & Hop Tracer**, **Wi-Fi Coverage Heatmap**, **NOC Wallboard TV Mode**, **Discovered Devices Inbox**, **🏢 Multi-Floor / Multi-Building Riser Links**, **🔐 External Secrets Bridge** (`ENV` / HashiCorp Vault / Bitwarden / 1Password), **Bundled SQLite (WAL) Business Mode Fallback** for single-host Windows/RDS (with Onboarding & Settings **❓ PostgreSQL vs. SQLite Pros & Cons** modal and SQLite 3 Public Domain license notice), **📱 Mobile page (`/mobile`) with quick actions, and browser alerts while Z9 is open**, and clickable **`🔗 Links / Requires:`** dependency chips.
  - **v4.1.0 Tools Workspace, Local AI / Ollama Copilot, Detection & Fleet Intelligence, Multi-DB Business Mode & Guided Onboarding (`z9_local_ai.py`, `z9_ai_chat.py`, `z9_watchdogs.py`, `z9_guest_wifi.py`, `mysql_client.py`, `mssql_client.py`, `sqlite_client.py`, `z9-canary-ports.js`, `z9-linked-sites.js`, `z9-ai-chat.js`, `z9-tools-tab.js`)**:
    - **Dedicated `🧰 Tools` Tab & Print Studio**: Unified NOC utilities hub, **QR & Cable Print Studio** with live visual preview & 41-language selector (Guest Wi-Fi cards, Device Asset QR stickers, Patch-Cord wrap tags, Wall-Jack/Rack labels, bulk Asset QR sheet, search for one asset of the map or RMM, and direct printing on DYMO LabelWriters through DYMO Connect), **3D Tags** (QR tags, labels with a strap and clip-on cable sleeves for a 3D printer, text in a second filament, a whole print bed in one 3MF or STL file), **Daily Guest Wi-Fi Login & Auto-Rotating QR** (changes the password on OpenWrt, ASUS, UniFi, TP-Link Omada, MikroTik, FRITZ!Box and Zyxel, and checks that the router kept it; ASUS and UniFi are tested on real routers, the other brands not yet; every day, every week or by a schedule; 41-language printable lobby poster & Discord/Telegram/HA webhooks), and **Interactive New-User Spotlight Onboarding Tour** (`❓ Help` & `🧰 Tools`).
    - **Local AI / Ollama NOC Copilot & Next-Wave Ops**: Dedicated **🧠 Local AI & Copilot** Settings box (100% local Ollama or OpenAI-compatible API with live topology/events/open-ports context), **Reverse-Proxy Route Map** (NPM, Traefik, Caddy, Cloudflare auto-import + dangling route/TLS checks), **Synthetic HTTP/JSON/Keyword Watchdog** (every 5 minutes, with ticket and alert), **Firewall Rule & VLAN Matrix** (your own notes, with `ANY → ANY` warnings; Z9 does not read the firewall), **Interactive Patch-Panel & Wall-Jack Cable Book** (with printable localized label sheet), and **UPS Graceful Shutdown Sequencer** (by hand, or by itself when a NUT UPS runs low; alongside Self-Healing Rules & Smart Plug Power-Cycle inside **`⚡ Automation`**).
    - **Detection, Fleet & Multi-Site Intelligence**: **🍯 Canary / Honeypot Port Trap** (real decoy TCP listeners, with ticket and alert), **🛡️ Firmware & CVE Radar** (a built-in list of 11 well-known vulnerabilities, matched by the kind of device), **📋 ITIL Change-Request Log** (with topology snapshot hashes), **🌍 Multi-Site Hub-and-Spoke Federation ("NOC of NOCs")**, **📹 Camera & NVR Snapshot Wall**, **💾 SMART Disk, NVMe Wear & RAID Health Tracker** (from RMM agents and by hand), **🔥 Bandwidth Blame-O-Meter** (from NetFlow, sFlow or IPFIX), **🌐 IPv6 Prefix & SLAAC Visualizer**, **🎮 Latency & Cloud/Game-Server Ping Matrix**, and **⚡ PoE Budget Planner**.
    - **Resilience, Compliance, Multi-DB & Platform Polish**: **✂️ Chaos / Failover Simulator ("Click to Cut Cable")**, **📦 One-Click ISO 27001 / NIS2 Compliance & MSP Audit Pack (ZIP)**, **🌐 Public IPv4/IPv6 ASN, Reverse DNS & DNSBL Monitor**, **Config Drift Alerts** (saved configuration, firmware, addresses, VLAN and port forwards, checked every 15 minutes), **SQL-Backed Multi-User Business Mode** (PostgreSQL, MySQL/MariaDB, Microsoft SQL Server, Bundled SQLite WAL), accurate **Power Cost & Thermal** calculator reading mounted `rack_cabinets.json` slots + non-rack devices, universal Read-Only Settings checkbox locking, Windows `CREATE_NO_WINDOW` silent subprocesses + **Chrome / Chromium App-Mode** tray launcher, automatic `?v=<version>-<sha>` cache-busting, and localized `/mobile` PWA.
  - **v4.2.0 White-Label Branding, Enterprise Ticketing, IT Glue / CMDB, Spectrum/Presence/Spot-Price, Post-Mortems, Audio Chimes & Expanded Automation Flows (`z9_branding.py`, `z9_helpdesk.py`, `z9_itglue.py`, `z9_wifi_radar.py`, `z9_presence.py`, `z9_spot_price.py`, `z9_postmortems.py`, `z9_audio_alerts.py`, `z9-branding.js`, `z9-wifi-radar.js`, `z9-audio-alerts.js`)**:
    - **Enterprise & MSP Bridges**: **🏢 Company White-Label Branding** (3 size-bounded upload slots — Topbar `≤1 MB` with configurable `16–36px` height cap, Reports & Posters `≤3 MB`, Favicon `≤512 KB` — replacing the Z9 logo, tab title/favicon, reports, QR posters & Wallboard), **🎫 Ticketing Integrations** (Zendesk, Jira Service Management, Zoho Desk, Zammad with deduplication & auto-resolve), **📘 IT Glue MSP Documentation Sync** (US/EU/AU; one way, by hand or on a schedule), and **🗄️ NetBox / Snipe-IT Comparison** (what is missing on which side; read-only).
    - **Spectrum, Presence, Energy, Crypto, Post-Mortem & Audio**: **📡 Wi-Fi Channel Congestion & Neighbor AP Radar** (2.4/5 GHz best-channel recommendations), **🏠 Family / Presence & Screen-Time Dashboard** (HA webhooks + Parental Pause), **⚡ Real-Time Electricity Spot-Price Rack Cost Tracker** (`spot-hinta.fi` 24h chart + spike alerts), **🔐 SSL/TLS & SSH Weak-Cipher Scanner**, **📝 Automated Incident Post-Mortem Generator** (Markdown + Branded PDF + optional Ollama AI), and **🔊 NOC Audio / Voice Alerts & Wallboard Chimes** (Web Audio + TTS + quiet hours).
    - **Expanded Visual Automation Flow System**: 8 triggers (Spot-Price Spike, Presence Event, UPS Low Battery, SSL/Cipher Alert, Inbound Webhook), Time-of-Day & HTTP Status logic gates, HTTP Webhook / Create Ticket / Post-Mortem / IT Glue / CMDB / Audio actions, 5 ready-to-use Flow Templates, Duplicate, Export/Import JSON, Delete, persistent Execution History, and an **Integration-Sensitive Flow Builder Palette** (defaults to **Ready Only**, hiding unconfigured integration blocks, with a 1-click **Show All** toggle showing dimmed blocks + `⚙↗` jump to Settings).
    - **Off-Hours Power Savings Calculator**: Estimated monthly/annual kWh, cost, and CO₂ kg savings from switching devices off outside working hours, on the weekdays you choose. It switches nothing itself; a flow with a schedule trigger does that.
  - **v4.3.0 Autonomous Flow Scheduler, Cross-Integration Pipelines, CMDB Sync, Client Networks, Full PrusaLink Control & Automated Smoke Tests (`z9_flow_scheduler.py`, `z9_client_networks.py`, `z9-flow-scheduler.js`, `z9-jsm-assets.js`, `tests/test_api_smoke.py`)**:
    - **Autonomous Flows & Pipelines**: 24/7 background Flow Scheduler daemon with flap-damping circuit-breakers & Human-in-the-Loop Admin Approval Queue; Cross-Integration **Pull & Pipelines** blocks (`Pull IT Glue`, `Pull CMDB / JSM`, `Pull RMM`, `Pull Open Tickets`, `Filter & Map Fields`, `Call Sub-Flow`, `Add to quarantine list` (blocks on UniFi or MikroTik only when its box is ticked), `Sync Atlassian JSM Assets` (compares)) with `{{item.*}}`/`{{node.ip}}`/`{{prev.output}}` tokens and live animated canvas playback.
    - **Enterprise, Audit, Lifecycle & Wallboard**: **Atlassian JSM Assets, NetBox and Snipe-IT** (compare, and send chosen devices after a preview), **Client networks** (a map and settings of its own for each), **White-Label `/status` Page** (30-day uptime bars & Maintenance Windows), **Quarantine** (a list, and blocking on UniFi or MikroTik after a fresh confirmation), **Syslog/SNMP Trap Rules** (open a ticket or run a flow), **Disaster-Recovery Backup Drill & Integrity Verifier**, **3-Year Hardware TCO Replacement Forecast**, **Isometric 3D-Style Wallboard View**, and smart hiding of empty Stats category pills.
    - **Full PrusaLink 3D Printer Stats Card (Conditional)**: Shown in **📊 Stats**, in the map's side panel and (state, temperatures, progress) when you hover over the printer on the map, only when PrusaLink is active — live job filename/size/progress/elapsed/ETA, Nozzle/Bed temps, Speed/Flow %, Z-height, Admin-gated **Pause / Resume / Stop** controls, and a collapsible **📂 Files & Storage** drawer (storage free space, folder browsing, 1-click Start Print, and `.gcode`/`.bgcode` Upload with Auto-print).
    - **Area-Based JS Modules & Automated CI Test Gate**: Zero-dependency `tests/test_api_smoke.py` verifying core UI, `/status`, branding, flows, and enterprise endpoints, paired with the `unittest` suite, a `pyflakes` undefined-name check on every push, and modular JS files by area (`z9-incident-log.js`, `z9-sso.js`, `z9-flow-builder.js`, `z9-tools-tab.js`, `z9-ops-window.js`, `z9-rmm-page.js`) loaded directly with no build step.
  - **v4.4.0 Deeper Local AI, Automated Guest Wi-Fi QR Delivery, NetFlow/sFlow, Active Switch Control, Cloud Backups, Plugin SDK & Incident War Room (`z9_local_ai.py`, `z9_ai_reports.py`, `z9_guest_wifi.py`, `z9_netflow.py`, `z9_cloud_backup.py`, `z9_plugins.py`, `z9_warroom.py`, `z9-ai-reports.js`, `z9-ai-settings.js`, `z9-plugins.js`, `z9-warroom.js`)**:
    - **Deeper Local AI / Ollama Integration**: `act_ai_analyze` Flow Node, Natural-Language **AI Build** Flow generator (gated behind Local AI settings), AI Incident Write-Up & Branded PDF/Markdown/Ticket Report Author (without a model it holds only what Z9 recorded), AI Executive NOC Narrative, and AI Config-Drift/CVE Explainer (needs a model). The Import Matcher and the plain-words Map Filter work by fixed rules, without AI.
    - **Automated Daily Guest Wi-Fi QR Printing, FTP/SFTP Push & Public Infoscreen**: Pure-Python ISO/IEC 18004 QR encoder, branded SVG/PNG/A4-PDF/PostScript posters, zero-login `/guest-wifi/screen`, `/guest-wifi/qr.svg`, `/guest-wifi/qr.png`, IPP (`:631`) / RAW (`:9100`) / CUPS / Windows auto-printing, FTP/FTPS/SFTP digital signage push, and a schedule for printing and uploading.
    - **Deep Telemetry, Active Switch Control & Physical Rack Ops**: Zero-dep **NetFlow / sFlow / IPFIX Traffic Matrix** (`:2055`, `:6343`), **Switch Port Control** (VLAN, label and PoE on supported HP Aruba, UniFi and MikroTik switches after a fresh confirmation; on others a note on the map), **Rack Environmental & Leak Sensor Wall** (HA/Shelly/SNMP), **ISP Outage & SLA Dispute Evidence Pack** (HTML/PDF & CSV), **Dual-PSU & UPS A/B Power Bus Redundancy Planner + Failure Simulator**, and automated **TrueNAS & Google Drive ZIP Backups**.
    - **Hot-Loadable Plugin SDK & Multi-User Live Incident War Room**: Drop-in `/data/plugins/` Python plugins for custom vendor pollers, dynamic Stats cards, and Visual Flow Builder blocks (`act_plugin_block`), plus Live Incident War Room (Open/Claim/Resolve ownership, pinned Map-Node notes, and TTL-backed `HTTP 409` Device Action Collision Locks).
  - **v4.5.0 Unified Custom SVG Icon System, Zero-Trust Remote Edge Ring, Plugin SDK Studio, Rack Dual-PSU UX & Layout Unification (`z9-icons.js`, `z9-remote-edge.js`, `z9-plugins.js`, `z9-rack-designer.js`)**:
    - **Unified Custom SVG Icon System (`z9-icons.js`)**: Lucide-style inline SVG library replacing OS emojis globally across tabs, headings, buttons, modals, Command Palette, Rack Designer, Help boxes & Wallboard with synchronous load for zero `Ctrl+R` flash, plus the **Z9 brand logo** (`#z9-brand-slot` & Login screen) and custom **3D-printer gantry/extruder SVG** for PrusaLink.
    - **Zero-Trust Remote Edge Ring on Map (`/api/v53/remote-edge`)**: Radial SVG ring overlay visualizing WireGuard, Tailscale, Cloudflare WARP, and ZeroTier remote edge peers directly around the LAN topology.
    - **Plugin SDK Guide, Live Manager & Hooks Reference Modal**: Dedicated modal launched from **Tools → Plugin SDK** with localized sample plugin scaffolding, capability badges, and Hooks reference table.
    - **Rack Designer Dual-PSU Power Feed UX & Guide**: Explicit **Power Feed** selector (`Single PDU-A` / `Single PDU-B` / `Dual-PSU A+B`), color-coded slot feed badges, and built-in **Guide** modal.
    - **UI, Layout & Telemetry Polish**: Unified 2-zone card headers (`.ln-head-left` title + badges | `.ln-head-right` actions + `◀ ▶` arrows) across Stats/Audit/Tools, persistent `◀ ▶` & drag-drop reordering on both `#stats-grid` and `#audit-grid`, UniFi Controller & router/AP telemetry backend for **Wi-Fi Channel Congestion Radar**, collapsible **Flow Builder Node Palette** accordions with count badges, and **Patch-Panel & QR Cable Label Book** moved into **Tools → QR & Cable Print Studio**.
- **Full 41-Language Modular Localization (`z9-i18n.js` + 41 standalone `z9-i18n-*.js` packs — 100% Parity)**: Complete English (`en`), Finnish (`fi`), Swedish (`sv`), German (`de`), French (`fr`), Spanish (`es`), Portuguese (`pt`), Italian (`it`), Dutch (`nl`), Danish (`da`), Norwegian (`nb`), Icelandic (`is`), Polish (`pl`), Czech (`cs`), Slovak (`sk`), Slovenian (`sl`), Hungarian (`hu`), Estonian (`et`), Latvian (`lv`), Lithuanian (`lt`), Greek (`el`), Bulgarian (`bg`), Ukrainian (`uk`), Serbian (`sr`), Albanian (`sq`), Irish (`ga`), Maltese (`mt`), Hindi (`hi`), Thai (`th`), Korean (`ko`), Japanese (`ja`), Romanian (`ro`), Croatian (`hr`), Turkish (`tr`), Brazilian Portuguese (`pt-br`), Indonesian (`id`), Filipino (`fil`), simplified and traditional Chinese (`zh-cn`, `zh-tw`), Arabic (`ar`) and Urdu (`ur`) packs (`4,362` `ui.*` keys + `79` `ids.*` keys at 100% parity), **Dynamic Language String Editor** with custom `.lanmap` export/import, on-demand lazy pack loading, PIN-free live language switching, **12h/24h Clock**, **Localized EU/US Date Format**, **Google Drive OAuth2 1-Click Sign-In**, **30-Day Uptime Heatmap**, **Custom Wallboard Rotation**, and **🔄 Reset & Setup Wizard**.
- **Native Zero-Trust RMM, Multi-Customer MSP, Interactive Remote Access & Enterprise Ops (`z9_rmm_agent.py`, `z9_tickets.py`, `z9_status_pages.py`, `z9_scheduled_reports.py`, `agent-rust/`, `z9-rmm-page.js`, `z9-rmm-hubs.js`)**:
  - **Cross-Platform Native Rust RMM Agents (`agent-rust/`)**: Outbound-only HTTPS agents for **Linux (`x86_64`/`aarch64`/`armv6` `systemd`)**, **Windows (`x86_64`/`arm64` Service + System Tray + Uninstall PIN)**, and **macOS (`arm64` Apple Silicon / `x86_64` Intel `launchd`)** with **Active-Passive HA Failover**, single-use enrollment tokens, `HMAC-SHA256` `≤60s` anti-replay signed execution, signed SHA-256 auto-update, green/red **Agent Version badges + 1-click `Force Update Now`**, stale command auto-timeout & **Clear History**, and **Windows Antivirus & BitLocker** green/red status bubbles.
  - **Multi-Customer MSP & Role-Based Onboarding**: **Customers → Sites** hierarchy, **Server vs. Workstation** installer generator, dynamic **Asset Groups**, and idempotent first-enrollment **Onboarding Automations**.
  - **Configurable MSP Command Dashboard (Alternative First Page)**: Optional landing view (`MSP` tab + **Settings → Appearance & Map → Default Home View**) with fleet-wide Patch Compliance %, Online/Offline/Stale (>7d), AV & BitLocker/FileVault Posture %, Open Tickets & SLA Breaches, Expiring Warranties (<90d), clickable Per-Customer Health Cards, and **Multi-Tenant MSP Billing & Asset Seat Summary** with 1-click CSV export.
  - **Interactive Remote Access & Zero-Trust Controls**: Outbound browser-embedded **Windows Remote Desktop** (User Consent strictly ON by default + Server-only unattended override), **Ephemeral Outbound Agent PTY Web Terminal** for Linux/macOS (zero inbound port 22, zero stored SSH keys, idle timeout + audit transcript), **Step-Up Admin PIN** verification, **Granular User-Group RBAC** (`Admins`, `Tech`, `Support`, `Viewer` + custom), and **Single-User Top-Bar Feature Visibility** (`Map` & `Settings` locked ON; non-admin `Settings` hidden & `403`-enforced).
  - **Patch Management, Fleet Ops & Custom Log Alerts**: Built-in PowerShell/Bash **Scripting SDK**, Available Updates list with selective/bulk install & blocking, scheduled OS Patch Policies (Windows SP/Feature/Driver/Firmware/Preview/KB exclusions + Linux APT/RPM/APK/Zypper + macOS `softwareupdate`/Homebrew), **Live Task Manager**, **Software/S.M.A.R.T./Battery Inventory**, Step-Up PIN-gated **BitLocker Recovery Key Escrow**, **Subnet WoL Relay**, **Maintenance Windows**, and **Custom Log & Event Alert Rules** (Windows Event Viewer / Syslog / Custom Files).
  - **Ticketing Lite, Checkmk API, Config Drift, Status Pages, Local AI Correlator, Flow Logic Gates & Scheduled Reports Center**: **Checkmk REST API v1 Integration** (`checkmk_client.py` — live host/service `OK`/`WARN`/`CRIT` problems + 1-click Acknowledge & Downtime), built-in **Ticketing Lite** with SLA timers & **Two-Way PSA Webhooks** (Zammad, Jira, Freshdesk, HaloPSA, ServiceNow), **Switch/Router Config Backup & Unified Diff Drift Detection**, **Per-Customer & Site-Specific Public / Password-Protected Status Pages (`/status/<slug>`)**, **Local AI Root-Cause Correlator**, **Flow Builder `IF/ELSE` & `AND/OR/NOT` Scripting Gates**, **6-Floor Architectural CAD Enterprise Demo & Multi-Floor Wi-Fi AP Planner**, and the **Unified Scheduled Reports Center** (Patch Summary, Disk/S.M.A.R.T. Health, Security & Encryption, Software/OS EOL, Monthly White-Label MSP Executive Summary & RMM Audit Activity).
