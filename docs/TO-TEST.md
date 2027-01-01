# To test

What is built, but has only run against stand-ins or still has to be tried on real devices, with real customers or with live services. New features are on the [roadmap](ROADMAP.md).

Delete an item when it works. If something does not, please [open an issue](https://github.com/stsfin/lannoc/issues). The number in brackets is the item's number in the old phase roadmap, for reference.

## Tests on a real Mac and Linux

These parts are built, but have only run against stand-ins or still need real-hardware verification. Collected here so that one session on each system covers them all.

**In the browser, with real customers**

- **Limits of one account** ([manual](manual/accounts.md#limits-of-one-account)): a technician with one customer, one with a single site, and a read-only account. Try a script, Remote Desktop and a ticket with each, also as *Network Engineers* and *Operators*.
- **Recording Remote Desktop** ([manual](manual/live-sessions.md#recording-remote-desktop)): turn it on, run a session on a Windows PC and one on a server without consent. Is the user told, is the picture quick enough, and does playback show everything? Note how large an hour gets.
- **Support with a PIN** ([manual](manual/support-with-a-pin.md)): needs agent 6.0.0. Use a Windows PC without an agent, also one outside the network: does Windows or the virus scanner block the program, does the question come, do picture, keyboard and chat work, and is the file gone afterwards?
- **Support with a PIN on a Mac** [31.5] ([manual](manual/support-with-a-pin.md#on-a-mac)): GitHub's Mac checks that the app keeps its signature and finds its server. *To test* on a real Mac, downloaded with Safari: *Open Anyway*, the question for consent, whether *Screen Recording* and *Accessibility* list *Z9 Support*, whether the session goes on after they are switched on, and an Intel Mac.
- **Several technicians in one session** ([manual](manual/live-sessions.md#several-technicians-in-one-session)): join a Remote Desktop and a terminal from a second account. Watch, take turns, send out and leave.
- **Language and users of an endpoint** ([manual](manual/live-sessions.md#another-user-of-the-same-windows)): needs agent 6.0.0. On a Mac with agent 6.0.1, press Enter at the question (nothing may happen), and let it run out once. Ask for consent on a Windows PC and a Mac that use another language than you, and write in the chat. Then pick another signed-in user on a Windows computer and on a terminal server: are they asked, does a *No* leave you where you were, and does the picture move after a *Yes*?
- **Sidebar and customer picker**: use it with the customers, sites and roles of a real server: many customers in the tree, a role limited to some of them, and the queues of *Tickets* ([manual](manual/sidebar.md)).

**On a Mac, with the server running on it**

- **Ping**: the ping matrix cards, the mesh test, the *Ping check* step in flows and the scan. Each has to find devices that answer only pings, and show none for an address without a device. The waiting time was a thousandth of what it should be; the fix has only seen synthetic output.

**On a Mac, with the agent**

- **Installing and removing**: the installer from start to end, and that nothing stays behind after removal.
- **Token in scripts**: with the first agent release after 5.42.0, run an inventory scan, an update scan and a script with `rmm_log` on a Mac; all must reach Z9. GitHub's Mac has checked the inventory scan, and that `curl` does not show the token.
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
- **Names, makers and models from the network scan** ([manual](manual/map-tools.md#what-devices-say-about-themselves)): tried on one network, where 12 devices answered. Scan at home or at a customer with a Chromecast, a Sonos speaker, a printer and an Apple TV: are the names right, and does nothing you wrote change? With the server in Docker it hears nothing unless the container uses the network of the host.
- **MSI of the Windows agent** ([manual](manual/windows-agent-msi.md)): hand it out with real Group Policy, Intune and Configuration Manager, and try the one for Windows on ARM. GitHub's build only runs `msiexec` with the ordinary one.
- **Update Now of the Windows service** ([manual](manual/windows-server.md#update-it)): from one release to the next, with a real agent on the same server.
- **Microsoft Store version, start and network**: turn both switches on under *Settings → Security & API → Microsoft Store App*. Another computer and a phone must open Z9 at the address shown, without a question from Windows. Sign out of Windows and in again: Z9 must answer without a browser window opening. Turn *Z9 Control Center* off in Task Manager: the switch must be greyed out and say why.
- **What's new in the Microsoft Store**: with the next release, the text in the Store must be that of this release. The log of the job *publish-microsoft-store* shows what was sent.
- **Version from the Microsoft Store**: install it on a computer that has the ordinary Windows program with a map. The map must be there after the first start. Change it, uninstall the app and install it again: the change must still be there. *Settings → Software Updates* must point to the Store and offer no installer. Also try *Z9 emergency code* in the start menu and `z9 --break-glass` in a terminal.
- **Proxmox hosts in the endpoint list** ([manual](manual/proxmox-hosts.md)): tried only with a synthetic server. Add a real single host and a cluster with a token that has the role PVEAuditor. Are the nodes, disks, storage and updates right, is *Server (HW)* or *Server (VM)* right, and is a node with the agent listed only once? Pull the network cable of one node: its row must turn offline.
- **Connection for other AIs** ([manual](manual/mcp-server.md)): connect Claude Code and a second program, such as one with a local AI, and ask about devices, tickets and endpoints. Is every question in the audit log?
- **DYMO label printer** ([manual](manual/rack-designer-and-cables.md)): built from DYMO's published browser framework and tried only with a stand-in. With DYMO Connect and a LabelWriter (a 550 is on its way): *Connect DYMO printer*, print an address label, then one with an own `.dymo` file of another size. Is the printer found in Chrome, Edge and Firefox, also when Z9 is open as `http://` with an IP address? Is the picture in the right place and the right way round, and does the phone read the code?
- **3D tags** ([manual](manual/3d-tags.md)): checked as files only. Open the 3MF and the STL in your slicer: does it take them without a repair, and are the tags and the codes two parts, *Plate* and *Code*, in PrusaSlicer? Print one, put a zip tie through it and scan it with the app and the camera of a phone, with squares of 1 mm and of 0.8 mm.
- **Labels with a strap** ([manual](manual/3d-tags.md#labels-with-a-strap)): print one in PETG and one in TPU. Does the strap go through both slots, do the ribs hold it when you pull at the label, and does it bend without breaking? Is the text readable, and with *With QR code*, does the phone read the code?
- **Cable sleeves** ([manual](manual/3d-tags.md#sleeves)): print one with raised and one with engraved text for a cable you have measured, with a 0.4 mm nozzle. Does it stand without a brim, clip on and stay in place, and are the small letters readable?
- **Several filaments in 3D Tags** ([manual](manual/3d-tags.md#several-filaments)): open such a 3MF in PrusaSlicer with an MMU, XL or INDX printer, and in OrcaSlicer or Bambu Studio. Is the text on filament 2 at once? The files follow the source code of the slicers and have not been opened in one.
- **Cable labels with a QR code** ([manual](manual/rack-designer-and-cables.md)): scan one with the camera of a phone and with the Android app. The browser must open the cable, the app the device at its far end.
- **Label of an endpoint that is only in RMM** ([manual](manual/rack-designer-and-cables.md)): print it, scan it with the app and with the camera of the phone.
- **Map and labels on a technician's phone** ([manual](manual/android-companion.md#scan-a-label)): pair the phone of an account that is no administrator, compare a scan, and scan printed labels of both kinds. Then limit the account to one customer: only their devices may appear.
- **New languages** ([manual](manual/languages.md)): let native speakers look at them. In Arabic or Urdu, check the page and the app for things on the wrong side, above all windows, charts and the map.
- **Android app 6.0.4** ([manual](manual/android-companion.md)): without a paired server it opens on *Scan*, with one on *Alerts*. *Settings → Help and about* opens the manual, Discord, GitHub and the privacy policy in the browser. *Mobile* asks for the PIN only, with an account that has one, and for the password after 5 wrong PINs. *Settings → Help and about → Spelling alphabet* lists A to Z and the digits. With the phone in light mode and the app in dark (and the other way round), close the app, open it, scan, and look at every tab: all of it is in the theme of the app. The new look in dark and light on a small and a large phone, also after turning it. The Deep Scan keeps the page still. The traceroute on Wi-Fi, on mobile data and with a VPN. Waking a computer by its MAC address. Another language under *Settings → Language*: the windows, a notification and the app lock use it, also after the phone was restarted, on Android 12 or older as well as on a newer one, and no text is cut off. The icon of speed results on Wi-Fi and on mobile data. A tap on the notification of an alert, an approval and a sign-in opens the app at that entry, also when the app is closed or locked. Tapping the number of a sign-in in *Alerts* still asks for the lock of the phone.
- **Pairing a phone without administrator rights**: sign in with an account that only views, turn on 2FA, pair the real Android app and approve a sign-in. The phone must get no alerts ([manual](manual/android-companion.md)).
- **Accounts without Business Mode**: the first account, sign-in with the email address, 2FA and the paired phone on a server at home, turning Business Mode on and off with a real PostgreSQL server, and the accounts on a real standby server ([manual](manual/accounts.md)).
- **A PIN for each account**: the sign-in with a real phone and Z9 Companion, and the PIN after a single sign-on ([manual](manual/accounts.md#your-pin)).
- **First setup with an account**: a new Docker container, Linux package and Windows program, each with the setup token ([manual](manual/first-setup-and-tour.md#create-your-account)).
- **The way back in without a database**: switch off a real PostgreSQL, MySQL or SQL Server and use an emergency code to correct the address, and once to turn Business Mode off ([manual](manual/business-mode.md#if-the-database-is-down)).
- **Profile picture from a phone**: set a photo from the camera of an iPhone and an Android phone; it must be upright ([manual](manual/my-account.md)).
- **Network scan by a server**: with a released agent build, turn it on for a Windows and a Linux server, compare the finds with the DHCP list of the router, and switch a device off to see it go offline. Try a server on two networks and one with Docker or Hyper-V ([manual](manual/network-probes.md)).
- **Update cache for a site**: with a released agent build, turn it on for a server, let two Windows computers of its site update, and compare what came from the cache. Windows Server 2025 accepted files from a test cache; Windows 10 and 11 are still to be seen ([manual](manual/update-cache.md)). Do the same with two Debian or Ubuntu endpoints, turn the server off and run `apt update` again. Then with two Fedora or Rocky Linux endpoints, one with Docker's `apt` source, one with Flathub and a Mac with Homebrew; turn the cache off and see that every setting is as before. On a real Mac with the role server, see that *Content Caching* goes on with half of the space, serves another Mac and goes off again. New in 6.0 and tried only with the real `zypper` and `pacman` on GitHub's computers: openSUSE and Arch Linux.

**On Linux**

- **Ping**: *done*: works on a real Raspberry Pi with Debian 13 (matrix cards, mesh test, the *Ping check* step, and the ping of the scan). *To do*: the same in the Docker image, and with a system language that writes decimals with a comma.
- **Web terminal latency**: verify typing latency with persistent HTTP keep-alive and `TCP_NODELAY` on real Linux endpoints.
- **Packet capture**: *done*: the capture script works with a real `tcpdump` on the Raspberry Pi: with a filter, without any matching packet, up to the size limit, and with a wrong filter or interface. A capture that reaches the size limit ends in the middle of a packet. *To do*: the same through a real agent.
- **App updates** with `dnf` and `zypper`.
- **USB Guard** ([manual](manual/usb-guard.md)): *done*: blocking, the 30 minutes and allowing tried on a real Ubuntu server, with a card reader (`usb-storage`) and an SSD in an M.2 enclosure (`uas`). *To do*: *Disable ALL* again, now also with devices that are plugged in and after a restart, and the log, through a real agent. Not on a computer that starts from USB (many Raspberry Pis do).
- **Decoy ports on probes & server agents**: test TCP decoy port binding, port-in-use warning, and knock alerts with a deployed `z9-probe.py` probe and a compiled Linux Rust server agent ([manual](manual/decoy-ports.md)).
- **Tech Companion**: verify the shared secret (`--secret-file`, mode `0600`) installer and `X-Z9-Companion-Secret` header on Linux.

## Tests on other devices and live services

These parts are built, but have only run against stand-ins or still need real-hardware verification.

**On a server that is updated**

- **Signing in without the Admin PIN** ([manual](manual/accounts.md), [plan](SIGN-IN-PLAN.md)): tried only with synthetic servers. *To test*:
  - the update of a real server with an Admin PIN, of one with Business Mode, and the way back to the older version with the ZIP
  - PostgreSQL, MySQL and SQL Server, also switched off
  - the first setup in a Docker container and in the installed Windows program
  - a phone with Z9 Companion that was paired with the Admin PIN: it still gets alerts, and confirms again after a new pairing

**On Windows, with the agent**

- **Uninstall PIN of the Windows agent** ([manual](manual/enrolling-endpoints.md#agent-settings)): needs agent 6.0.2. On a PC that had agent 6.0.1 and a PIN, let the agent update and report. `UninstallPinHash` must be gone from `HKLM\SOFTWARE\LAN-NOC\Agent`, and `C:\ProgramData\LAN-NOC-Agent\uninstall-pin.txt` must be there, closed to users. Then remove the agent under *Installed apps*: with a wrong PIN, and with the right one.
- **Web terminal latency**: verify typing latency in Command Prompt and PowerShell with persistent HTTP keep-alive, immediate ConPTY wake, cached agent auth, and `TCP_NODELAY` on real Windows endpoints.
- **Remote Desktop latency & Media Foundation H.264**: measure click-to-frame latency and verify built-in Windows Media Foundation hardware H.264 streaming over LAN WebSocket and WebRTC (without external `ffmpeg`) on real Windows endpoints.
- **Localized Remote Desktop dialogs**: verify consent dialog and Live Support Chat titles/buttons in non-English languages (`Z9_RD_UI_B64`) on a released Windows agent build.
- **Tray support-request handoff**: verify clicking *Request Remote Support…* in the user tray leaves its text in `tray-requests\`, also for somebody who is no administrator, and that the agent's service sends it with its token.
- **Microsoft 365 and antivirus services** ([manual](manual/microsoft-365-and-edr.md)): written from the makers' documentation and tried only with synthetic answers. Read a real tenant, one without Entra ID P1, and a real SentinelOne, Huntress and Bitdefender account.
- **Packet storms** ([manual](manual/packet-storms.md)): tried only with a synthetic switch. Watch a real switch from two makers, make a loop on a test switch, shut the port from Z9 and turn it on again.
- **USB log and USB ports** ([manual](manual/usb-guard.md)): needs agent 6.0.0. Turn on the log and plug in a stick, a mouse and a phone. Turn off all ports of a test server, restart it, and allow them again.
- **Decoy ports on server-role agents**: verify TCP decoy port binding, port-in-use detection, and knock reporting on a compiled Windows Rust server agent ([manual](manual/decoy-ports.md)).
- **Tech Companion**: verify the shared secret (`--secret-file` with user-only ACL) installer and `X-Z9-Companion-Secret` header on Windows.

**On a board with an NPU**

- **NetBrain sidecar on an NPU** ([manual](manual/health-advisor-and-outages.md#the-sidecar)): convert the model with `rknn-toolkit2`, start it on a Rockchip board, and compare its answers with plain Python.

**On a phone (HTTPS)**

- **Your own choice of alerts** ([manual](manual/web-push.md#which-alerts-you-get)): turn one kind off with a real phone and a browser over HTTPS, and see that only the others arrive. Turn the account off: both are disconnected.
- **Web Push notifications & Approve/Deny**: test live VAPID / RFC 8291 delivery through Apple APNs / Google FCM / Mozilla Autopush and tapping *Approve* / *Deny* on both flow approval gates and step-up confirmation notifications ([manual](manual/web-push.md)).

**On network hardware & power devices**

- **Full dual-stack IPv6** [31.9]: *exists*: Z9 listens on IPv4 and IPv6 with `HOST=::`. Address fields, device checks, SNMP, WAN trace, the ping matrix and the agents take IPv6, isolation and quarantine close it, and scans on Linux, macOS and Windows find the IPv6 addresses of devices, also of new ones without IPv4. IPAM sorts them by network. Syslog, SNMP traps, NetFlow and decoy ports are received over IPv6 too. *To do*: try the agents, the receivers and the firewall rules on real IPv6 networks and routers.
- **Switch faceplate port changes**: test live VLAN, port label, PoE toggle, and *Bounce PoE* on real HP Aruba, MikroTik RouterOS and Ubiquiti UniFi switches. On UniFi with a username and password too (new in 6.0.1). VLAN and port label on MikroTik SwOS were tested on a CSS326 (SwOS 2.19); PoE on SwOS is not built, because its values differ by model ([manual](manual/switch-faceplate.md)).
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
- **TrueNAS SCALE hosts in RMM**: test live multi-host polling (system load, pools, apps, disk health, active alerts, snapshots, and replication tasks) against real TrueNAS SCALE hardware ([manual](manual/truenas-rmm.md)). Also the card *VMs & Containers* on a host that has some: are names, state, cores and memory right?

**Against live external services**

- **Tickets by email** ([manual](manual/tickets-by-email.md)): tried only with synthetic mail servers. With a real Gmail, Microsoft 365 and IMAP mailbox: connect the account again, send an e-mail, answer it from the ticket, and reply as the customer. Do an out-of-office reply and a newsletter stay out?
- **AI tools in tickets** ([manual](manual/tickets-by-email.md#ai-help)): use the summary, the writing help and the title on real tickets in your language. Does the AI leave facts out or add some? Tried so far with synthetic tickets and a real local model (9B), which sometimes adds small things.
- **Federation SSO jump**: test mutual-trust SSO jump and single-use ticket redemption between two live Z9 Control Center instances ([manual](manual/federation-sso.md)).
- **CMDB push**: test create, update, per-category mapping, NetBox `mgmt0` IP assignment, and remote-edit protection against live NetBox, Snipe-IT, and Atlassian JSM Assets instances ([manual](manual/cmdb-sync.md)).
- **MDM connectors**: test live Microsoft Intune and Workspace ONE polling.
- **AI Build & AI helpers on larger models**: rerun AI Build prompts (times, weekdays, monthly, intervals) and language checks on larger Ollama/OpenAI-compatible models with a larger GPU to measure JSON validity.
- **"Ask Z9" command bar** [32.3]: *exists*: questions, a troubleshooting summary and four actions that the user confirms, in Ctrl+K and *Ask My Network*, with and without a model ([manual](manual/ask-z9.md)). *To do*: try it with real local and OpenAI-compatible models.
- **Installations from before 5.41** *(packaging)*: update a real Windows server and a real Linux server with the package `lannoc`, and a new installation of each. GitHub's computers do this with every build; what is missing is one with real data and years of updates behind it.
- **Dashboards, playbooks and scripts with old names** *(core)*: a real Grafana dashboard, an Ansible playbook, a site agent and a probe from before 5.41 against the new server.
