# Roadmap

Work that is planned but not built yet, grouped by the module folder it belongs in (see [MODULE-LAYOUT.md](MODULE-LAYOUT.md)). An item moves to the CHANGELOG when it ships; its UI text and manual page change in the same commit.

Where part of an item already exists, the entry says what exists and what is left. The number in brackets is the item's number in the old phase roadmap, for reference.

## map: topology, rack and telemetry

*(All open map items are currently completed or moved to real-hardware testing below.)*

## core: platform

- **Accounts for everyone, and the PIN only as a quick unlock**: *exists*: accounts with 2FA, passkeys and phone approval, with or without Business Mode ([manual](manual/accounts.md)), signing in with an email address, a PIN for each account in browsers that know it, the first setup of a new server with an account ([manual](manual/first-setup-and-tour.md)), the shared Admin PIN on servers from before, and the emergency code made on the server. *To do*, in the order of the [sign-in plan](SIGN-IN-PLAN.md): remove the sign-in with the Admin PIN. It is one secret for everybody, 2FA does not protect it, and the log says only "Admin PIN". A release of its own, before the sidebar and *Limits per user*, which need real accounts.
  - **New browser**: username or email and password, and 2FA when it is on. Or username or email, approval on the paired phone, and then the PIN of the account. The sign-in page shows a number that has to be chosen on the phone, so nobody approves a request of somebody else by mistake. The limits on requests stay.
  - **Known browser**: the PIN of the account, or a passkey, opens a locked page and confirms risky actions. The PIN works only in a browser where the account has signed in fully. After 5 wrong PINs, 30 days, a new password or a sign-out everywhere, the full sign-in is needed again.
  - **Update of a server with only an Admin PIN**: the old PIN works once more, only to make the first account, and is then deleted. The data folder is backed up first. *Built, switched off until the Admin PIN goes.* Until then the map, the agents and the alerts go on working.
  - **Update of a server with Business Mode**: the accounts stay, and everyone chooses a PIN at the next sign-in. The Admin PIN is deleted when an administrator has signed in with an account. *Built, switched off until the Admin PIN goes.*
  - **Scripts**: agents, API tokens and the API key go on working. A script that signs in with the PIN needs an API token, and the changelog and the manual say so.
  - **Way back in**: the emergency code replaces the Admin PIN when the database of Business Mode does not answer. *Built* ([manual](manual/business-mode.md#if-the-database-is-down)).
  - **Also to change**: the phone page, the status page, the companion app, the step-up confirmation, the setup of Docker and of the Windows program, the manual pages and all 31 languages.
  - **Tests**: updates from a PIN, from Business Mode and from both, an update that stops halfway, a database that is down, a lost phone, a forgotten PIN and a forgotten password of the only administrator.
- **Phones and browser alerts that belong to a person**: *exists*: everybody pairs their own phone in the menu with their name. An administrator can turn an account off under *Users & Security Groups*, which ends its sessions, and the server then refuses its phones. Deleting an account removes its phones. *To do*:
  - **Turned off or deleted means disconnected**: turning an account off also removes its paired phones for good, so they do not work again when it is turned back on. The browsers that the account registered for alerts go too, in both cases. Today they stay registered and go on getting alerts.
  - **Alerts per person**: the settings on the card *Mobile page & browser alerts* move to *My account → Notifications*. Everybody chooses which alerts reach their own phone and browsers. An administrator still sees all devices and can remove any of them.
- **Collapsible sidebar for SMB, MSP and Enterprise**: *exists*: the tabs and tools in the top bar, and the *What to Show* settings. *To do*: a sidebar on the left with the customer picker on top and Map, Ticketing, RMM and the other parts below it. The parts are grouped under headings that open and close (for example Views, Dashboards, Actions, Reports, Configuration and Administration), with a second level where a part has pages of its own, such as patches. A button next to the page title folds the sidebar to a narrow strip of icons, and the browser remembers it. The name and colour at the top always show whether you look at one customer or at all of them. You choose its entries and their order, and it can show the entries that belong to the open page, such as the ticket queues in Ticketing. What moves to the sidebar leaves the top bar, so that nothing is there twice. The customer picker is a tree of customers and their sites that shows only what the signed-in person may see (see *Limits per user* below), so changing to another site takes one click. Its icons are Lucide style, also in the narrow strip. The Homelab view keeps the top bar.

## iot: energy and smart-home hubs

*(All open iot items are currently completed or moved to real-hardware testing below.)*

## automation: flows and approvals

*(All open automation items are currently completed or moved to [Deferred](#deferred) below.)*

## integrations: documentation systems

*(All open integrations items are currently completed or moved to real-hardware testing below.)*

## security: detection and hardening

*(All open security items are currently completed or moved to real-hardware testing below.)*

## rmm: remote support

- **Limits per user**: *exists*: RMM user groups that are limited to certain customers. *To do*: the same for a single user, also per site or read-only, built on the user groups. Goes together with the site tree of the sidebar (see *core*): the tree shows the sites a person may see, and the server refuses the others. The old *Tenancy & Co-Managed* tab only saved such limits and applied none, so it is gone.
- **Record Remote Desktop sessions**: record a session for the audit log, tell the user at the endpoint about it, and delete old recordings after a chosen number of days. The old tick box for it only saved its own state and is gone.
- **Ad-hoc support with a 6-digit PIN at `/sos`** [31.5]: the user opens `/sos`, gets a 6-digit PIN and a one-time session program that needs no install and deletes itself when the session ends.
- **A second technician joins a session** [31.8]: let another technician join an active remote desktop or web terminal session, read-only or with shared control.
- **Live sessions in the user's language**: *exists*: the consent question and the title of the chat window follow the language of the page that starts the session. *To do*: use the language of the endpoint and translate the buttons of the chat on Windows.
- **Pick a signed-in Windows user**: *exists*: Remote Desktop has a list for the sessions of a terminal server, and the agent can switch to one. *To do*: no agent reports the sessions, so the list never appears. On an endpoint that asks for consent, the server refuses the switch until the other user can be asked as well.
- **Token in scripts on a Mac**: when a script or a scan reports to the server, the agent's token is part of the `curl` command for a moment, where other users of that Mac can see it. The fix needs a [test on a real Mac](#tests-on-a-real-mac-and-linux).
- **A trained model for the NetBrain sidecar**: `netbrain/netbrain_sidecar.py` answers with fixed rules. It needs a small model for device types that can run on an NPU (RKNN-Lite, ONNX Runtime). Once the model exists, it will be tried on a real NPU in a cluster, after the audit.
- **USB guard on macOS, and turning all ports off for good**: macOS is refused today. On Linux *Disable ALL* affects only devices plugged in later and ends at a restart. No agent reports USB events yet.
- **Packet storms from the switches**: *exists*: a storm is noticed when something sends switch counters to `/api/v60/packet-storm/evaluate`, and approving an isolation is only logged. *To do*: read the counters over SNMP, and shut the port after the approval.
- **Microsoft 365 and EDR connectors**: *exists*: the MSP Hub tab saves the settings, and says that nothing uses them. *To do*: read users, licences and alerts from Microsoft 365 and the EDR service, or take the tab out.

## Hardware page


## Packaging

- **Release files under both names** *(packaging, from batch 7 of the [rename plan](RENAME-PLAN.md))*: *exists*: the agents and the Linux packages are published under both names. *To do*: the same for the Windows installer (`Z9-Setup-*.exe` next to `LAN-NOC-Setup-*.exe`, with its checksum file), the Helm chart and WinGet. The old name of the installer has to stay as long as versions look for it to update themselves. `modules/core/z9_self_update.py` has to accept both first.
- **Move installed servers and endpoints to the new names** *(packaging and rmm, from batch 7 of the [rename plan](RENAME-PLAN.md))*: *exists*: new servers get the new folder and service names, older ones keep theirs ([manual](manual/old-names.md)). *To do*: a move of `/opt/lannoc`, `/var/lib/lannoc` and `LAN NOC`, tried on each system. The agents come last: the service `LANNOCAgent`, the folders `LAN-NOC-Agent` and `/etc/lannoc-agent`, and *Name of the Mac app* below. A new endpoint still gets the old names, because the removal, the update and the server look for them.

## Deferred

Items deliberately on hold until a prerequisite, certificate, or user demand arrives.

- **Update cache for zypper, apk and pacman** *(rmm)*: openSUSE, Alpine and Arch still update from the internet. How they go on when the cache is off has not been looked at.
- **Update cache for Snap and RHEL** *(rmm)*: not possible as far as we know. Snap talks only to Canonical's store, which has a proxy of its own, and the packages of RHEL need the certificate of a subscription.
- **Update cache for sites without internet** *(rmm)*: download everything in advance. The cache keeps only what somebody has asked for.
- **Apple updates from a Windows or Linux server** *(rmm)*: not possible as far as Apple documents it. Its devices find a cache through Apple's own servers, where only the *Content Caching* of a Mac registers. A Mac with the role server does it ([manual](manual/update-cache.md)).
- **The same for iPhone** *(automation)*: Apple lets an app wait for alerts in the background only over its own push service, and apps can't simply be installed from a file. To be thought about after the Android app.
- **Stop publishing the agents as `lannoc-agent-*`** *(packaging, deferred until notice)*: *exists*: since v5.33.0 every release has the agents as `z9-agent-*` and, with the same content, as `lannoc-agent-*` (`.github/workflows/rust-agent-release.yml`). Servers and installers since v5.33.0 take the new name; older ones only know the old one. *To do*: drop the old name when no server older than v5.33.0 is left.
- **Signed Windows and macOS agent builds** *(packaging)*: *exists*: the Windows server installer workflow signs the installer and `Z9.exe` with `signtool` when a certificate is set in the repository secrets; the agent builds are not signed. *To do*: buy an Authenticode certificate, sign the Windows agent with it, and sign and notarise macOS agent builds with a Developer ID (`notarytool`), so SmartScreen stops warning and macOS keeps privacy permissions across updates. Waits on buying the certificates.
- **Name of the Mac app** *(rmm, together with signed macOS agent builds)*: rename *LAN NOC Agent* to Z9: the app folder, its question to the user, the lists in the system settings, and the steps in the Remote Desktop guide. Installed Macs need a move from the old folder. macOS may then ask for *Screen Recording* and *Accessibility* again on every Mac, so do it once, best together with a signed agent.

## Tests on a real Mac and Linux

These parts are built, but have only run against stand-ins or still need real-hardware verification. Collected here so that one session on each system covers them all.

**On a Mac, with the server running on it**

- **Ping**: the ping matrix cards, the mesh test, the *Ping check* step in flows and the scan. Each has to find devices that answer only pings, and show none for an address without a device. The waiting time was a thousandth of what it should be; the fix has only seen synthetic output.

**On a Mac, with the agent**

- **Installing and removing**: the installer from start to end, and that nothing stays behind after removal.
- **Update of the agent**: that it restarts and checks in, and whether *Screen Recording* and *Accessibility* are lost.
- **Remote Desktop performance, VideoToolbox H.264 & permissions**: measure click-to-frame latency and verify built-in VideoToolbox H.264 streaming (over LAN WebSocket and WebRTC) on a real Mac (and separate MacBook Air CPU slowness from Z9's own latency); verify mouse/keyboard, localized consent & live chat dialogs (`Z9_RD_UI_B64`), and whether the agent failing to add itself to *Screen Recording* happens only under OpenCore Legacy Patcher or also on an unpatched Mac (`missing_permissions()` in `agent-rust/src/remote_desktop/macos/permissions.rs`).
- **Web terminal latency**: verify typing latency with persistent HTTP keep-alive and out-of-lock session recording on a real Mac.
- **Live sessions**: WebRTC with the real agent.
- **Deep Control**: listing a folder, downloading, uploading, and reading and changing files under `/etc` and sysctl values.
- **Look inside packet captures in the browser** [31.7]: *exists*: captures of up to a minute with `tcpdump` / `pktmon`, and an inspector for HTTP, DNS and TLS that reads the file straight from the endpoint ([manual](manual/packet-capture.md)). Recording was tried on a real Windows Server and its script on a real Linux system. *To do*: record with `tcpdump` on a Mac, and *Inspect* with a real agent on each system.
- **macOS FileVault & posture reporting from the agent**: *exists*: the inventory scan reports SIP, Gatekeeper, firewall and MDM, and Z9 turns on FileVault at the next sign-in and collects the recovery key ([manual](manual/mac-security-and-filevault.md)). *To do*: turn FileVault on with it on a real Mac, with and without *Full Disk Access* for the agent.
- **App updates** with a real Homebrew.
- **Tech Companion**: verify the shared secret (`--secret-file`, mode `0600`) installer and `X-Z9-Companion-Secret` header on macOS.
- **Console window at sign-in**: with a released agent build, sign in on Windows 11 with Windows Terminal as the default: the tray icon appears and no window opens. An installed computer is corrected when its agent has been updated, from the next sign-in on.
- **Updates planned by a policy folder**: let a folder install updates on a real endpoint, once with and once without the restart ([manual](manual/policy-folder-updates.md)).
- **Pairing a phone without administrator rights**: sign in with an account that only views, turn on 2FA, pair the real Android app and approve a sign-in. The phone must get no alerts ([manual](manual/android-companion.md)).
- **Accounts without Business Mode**: the first account, sign-in with the email address, 2FA and the paired phone on a server at home, turning Business Mode on and off with a real PostgreSQL server, and the accounts on a real standby server ([manual](manual/accounts.md)).
- **A PIN for each account**: the sign-in with a real phone and Z9 Companion, and the PIN after a single sign-on ([manual](manual/accounts.md#your-pin)).
- **First setup with an account**: a new Docker container, Linux package and Windows program, each with the setup token ([manual](manual/first-setup-and-tour.md#create-your-account)).
- **The way back in without a database**: switch off a real PostgreSQL, MySQL or SQL Server and use an emergency code to correct the address, and once to turn Business Mode off ([manual](manual/business-mode.md#if-the-database-is-down)).
- **Profile picture from a phone**: set a photo from the camera of an iPhone and an Android phone; it must be upright ([manual](manual/my-account.md)).
- **Network scan by a server**: with a released agent build, turn it on for a Windows and a Linux server, compare the finds with the DHCP list of the router, and switch a device off to see it go offline. Try a server on two networks and one with Docker or Hyper-V ([manual](manual/network-probes.md)).
- **Update cache for a site**: with a released agent build, turn it on for a server, let two Windows computers of its site update, and compare what came from the cache. Windows Server 2025 accepted files from a test cache; Windows 10 and 11 are still to be seen ([manual](manual/update-cache.md)). Do the same with two Debian or Ubuntu endpoints, turn the server off and run `apt update` again. Then with two Fedora or Rocky Linux endpoints, one with Docker's `apt` source, one with Flathub and a Mac with Homebrew; turn the cache off and see that every setting is as before. On a real Mac with the role server, see that *Content Caching* goes on with half of the space, serves another Mac and goes off again.

**On Linux**

- **Ping**: *done*: works on a real Raspberry Pi with Debian 13 (matrix cards, mesh test, the *Ping check* step, and the ping of the scan). *To do*: the same in the Docker image, and with a system language that writes decimals with a comma.
- **Web terminal latency**: verify typing latency with persistent HTTP keep-alive and `TCP_NODELAY` on real Linux endpoints.
- **Packet capture**: *done*: the capture script works with a real `tcpdump` on the Raspberry Pi: with a filter, without any matching packet, up to the size limit, and with a wrong filter or interface. A capture that reaches the size limit ends in the middle of a packet. *To do*: the same through a real agent.
- **App updates** with `dnf` and `zypper`.
- **USB guard**: *done*: all four actions tried on a real Ubuntu server, with a card reader (`usb-storage`) and an SSD in an M.2 enclosure (`uas`). *To do*: the same through a real agent. Not on a computer that starts from USB (many Raspberry Pis do).
- **Decoy ports on probes & server agents**: test TCP decoy port binding, port-in-use warning, and knock alerts with a deployed `z9-probe.py` probe and a compiled Linux Rust server agent ([manual](manual/decoy-ports.md)).
- **Tech Companion**: verify the shared secret (`--secret-file`, mode `0600`) installer and `X-Z9-Companion-Secret` header on Linux.

## Tests on other devices and live services

These parts are built, but have only run against stand-ins or still need real-hardware verification.

**On Windows, with the agent**

- **Web terminal latency**: verify typing latency in Command Prompt and PowerShell with persistent HTTP keep-alive, immediate ConPTY wake, cached agent auth, and `TCP_NODELAY` on real Windows endpoints.
- **Remote Desktop latency & Media Foundation H.264**: measure click-to-frame latency and verify built-in Windows Media Foundation hardware H.264 streaming over LAN WebSocket and WebRTC (without external `ffmpeg`) on real Windows endpoints.
- **Localized Remote Desktop dialogs**: verify consent dialog and Live Support Chat titles/buttons in non-English languages (`Z9_RD_UI_B64`) on a released Windows agent build.
- **Tray support-request handoff**: verify clicking *Request Remote Support…* in the user tray leaves its text in `tray-requests\`, also for somebody who is no administrator, and that the agent's service sends it with its token.
- **Decoy ports on server-role agents**: verify TCP decoy port binding, port-in-use detection, and knock reporting on a compiled Windows Rust server agent ([manual](manual/decoy-ports.md)).
- **Tech Companion**: verify the shared secret (`--secret-file` with user-only ACL) installer and `X-Z9-Companion-Secret` header on Windows.

**On a phone (HTTPS)**

- **Web Push notifications & Approve/Deny**: test live VAPID / RFC 8291 delivery through Apple APNs / Google FCM / Mozilla Autopush and tapping *Approve* / *Deny* on both flow approval gates and step-up confirmation notifications ([manual](manual/web-push.md)).
- **Android Companion APK**: *done*: verified working on a real Android phone (QR pairing, live SSE connection, Alerts inbox, and embedded `/mobile` view). *To do*: verify tapping alert notifications opens the Alerts tab, HTTPS certificate pinning mismatch rejection, multiple paired Z9 instances simultaneously, foreground-service reconnect over VPN, and phone-lock approval prompts for flows and step-up confirmations ([manual](manual/android-companion.md)).

**On network hardware & power devices**

- **Full dual-stack IPv6** [31.9]: *exists*: Z9 listens on IPv4 and IPv6 with `HOST=::`. Address fields, device checks, SNMP, WAN trace, the ping matrix and the agents take IPv6, isolation and quarantine close it, and scans on Linux, macOS and Windows find the IPv6 addresses of devices, also of new ones without IPv4. IPAM sorts them by network. Syslog, SNMP traps, NetFlow and decoy ports are received over IPv6 too. *To do*: try the agents, the receivers and the firewall rules on real IPv6 networks and routers.
- **Switch faceplate port changes**: test live VLAN, port label, PoE toggle, and *Bounce PoE* on real HP Aruba, MikroTik RouterOS and Ubiquiti UniFi switches. VLAN and port label on MikroTik SwOS were tested on a CSS326 (SwOS 2.19); PoE on SwOS is not built, because its values differ by model ([manual](manual/switch-faceplate.md)).
- **Quarantine blocking & rollback**: test live `block-sta`/`unblock-sta` on a real UniFi controller and `z9-quarantine` address-list add/remove on a real MikroTik RouterOS firewall ([manual](manual/quarantine.md)).
- **IPsec tunnels on the VPN map layer**: test live active IPsec peer reading against real MikroTik RouterOS (`/rest/ip/ipsec/active-peers`) and OPNsense (`/api/ipsec/sessions/search_phase1`) firewalls ([manual](manual/vpn.md)).
- **Sagemcom, OpenWrt & pfSense connected clients**: test live client discovery (`Device/Hosts/Hosts` on Sagemcom, `luci-rpc.getDHCPLeases` on OpenWrt, DHCP lease REST API on pfSense) against real hardware ([manual](manual/network-devices.md)).
- **Clients of Deco, Huawei, VyOS, Inteno and Zyxel gateways**: test against real devices, also with a wrong password and with the web page of a Deco open. An Inteno with newer software is read over WebSocket: that was built from the documentation and other people's code, so check that its clients appear. Google Wifi and AirLink OS don't offer a list of clients ([manual](manual/network-devices.md)).
- **Nokia, Zyxel Nebula, local Zyxel & Aruba Central in Network devices**: verify live test/sync through the unified *Network devices* list against real devices and cloud organizations ([manual](manual/network-devices.md)).
- **Alternative routers (Omada, FRITZ!Box, OPNsense & older UniFi controllers)**: test live client and AP sync against real hardware (UniFi Express 7 is already verified on real hardware).
- **Smart plug meters**: test TP-Link Kasa TCP `9999`, newer Kasa/Tapo KLAP v2 (`P110`/`P115`/`KP125M`), IKEA DIRIGERA, and Homey watt polling against physical plugs ([manual](manual/smart-plug-meters.md)).
- **Dell iDRAC & UPS/NUT power meters**: test live Redfish power reading against a physical Dell PowerEdge iDRAC and live `ups.realpower` accounting against a real NUT UPS ([manual](manual/power-cost.md)).
- **Graceful shutdown sequences**: test SSH and webhook shutdown steps and NUT UPS low-battery triggering against a real UPS and hosts ([manual](manual/shutdown-sequences.md)).
- **Off-hours power schedules**: test scheduled RMM shutdown, Wake-on-LAN wake, and in-use skip detection against physical Windows/Linux endpoints ([manual](manual/power-schedules.md)).
- **TrueNAS SCALE hosts in RMM**: test live multi-host polling (system load, pools, apps, disk health, active alerts, snapshots, and replication tasks) against real TrueNAS SCALE hardware ([manual](manual/truenas-rmm.md)).

**Against live external services**

- **Federation SSO jump**: test mutual-trust SSO jump and single-use ticket redemption between two live Z9 Control Center instances ([manual](manual/federation-sso.md)).
- **CMDB push**: test create, update, per-category mapping, NetBox `mgmt0` IP assignment, and remote-edit protection against live NetBox, Snipe-IT, and Atlassian JSM Assets instances ([manual](manual/cmdb-sync.md)).
- **MDM connectors**: test live Microsoft Intune and Workspace ONE polling.
- **AI Build & AI helpers on larger models**: rerun AI Build prompts (times, weekdays, monthly, intervals) and language checks on larger Ollama/OpenAI-compatible models with a larger GPU to measure JSON validity.
- **"Ask Z9" command bar** [32.3]: *exists*: questions, a troubleshooting summary and four actions that the user confirms, in Ctrl+K and *Ask My Network*, with and without a model ([manual](manual/ask-z9.md)). *To do*: try it with real local and OpenAI-compatible models.
- **Installations from before 5.41** *(packaging)*: update a real Windows server and a real Linux server with the package `lannoc`, and a new installation of each. GitHub's computers do this with every build; what is missing is one with real data and years of updates behind it.
- **Dashboards, playbooks and scripts with old names** *(core)*: a real Grafana dashboard, an Ansible playbook, a site agent and a probe from before 5.41 against the new server.
