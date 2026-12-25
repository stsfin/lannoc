# Roadmap

Work that is planned but not built yet, grouped by the module folder it belongs in (see [MODULE-LAYOUT.md](MODULE-LAYOUT.md)). An item moves to the CHANGELOG when it ships; its UI text and manual page change in the same commit.

Where part of an item already exists, the entry says what exists and what is left. The number in brackets is the item's number in the old phase roadmap, for reference.

## map: topology, rack and telemetry

- **Change more switches from the rack view** [32.1]: *exists*: the front panel in Rack view with port lights and PoE watts, and VLAN, label and PoE changes on HP Aruba and MikroTik RouterOS switches ([manual](manual/switch-faceplate.md)), tested only with made-up answers. *To do*: try them on real switches, change VLAN, label and PoE on a UniFi switch without losing the settings of its other ports, and change anything at all on MikroTik SwOS.
- **Smart plug links on the page**: *exists*: a smart plug can be linked to the device it powers, so that a war room lock on the device covers its plug, but only through the API (`/api/v53/warroom/plug-links`). *To do*: choose the device on the page of the plug.
- **One Google Drive backup**: *exists*: two, *TrueNAS & Google Drive Backups* and the older Drive backup. A sign-in on the older card now counts for both. *To do*: one card with one set of settings.
- **IPsec tunnels on the map**: *exists*: a layer that draws WireGuard, Tailscale and ZeroTier connections. *To do*: read the state of IPsec tunnels, which nothing reports yet.
- **Sign in once for linked servers** [32.8]: *exists*: a wallboard of all linked servers, with a link to open each. *To do*: open them without a new sign-in. The API key of a site must not become a full sign-in, so this needs a trust between the servers that both sides agree to.
- **Mark several mobile devices at once**: *exists*: the switch on each device. Marking several, and suggestions for devices that come and go often, work only through the API (`/api/map/mobile-devices`). *To do*: both on the page.

## core: platform

- **More modules with their own help (?)**: *exists*: a module can register its own help topic, and the private CA does. *To do*: move the other topics out of the central table (planned in [MODULE-SPLIT-PLAN.md](MODULE-SPLIT-PLAN.md)).
- **Full dual-stack IPv6** [31.9]: IPv6 is supported only in parts today; audit what exists first. Then: listen on `::` as well, NDP neighbour discovery and IPv6 ping, IPv6 SNMP / TCP / HTTP / TLS probes, `[IPv6]:port` handling everywhere (URLs, reverse proxies, WebAuthn, isolation firewall rules with `ip6tables` and the Windows IPv6 firewall), IPv6 check-in for the Rust and Python agents, and IPv6 hosts and prefixes on the map and in IPAM.
- **"Ask Z9" command bar** [32.3]: *exists*: the Ctrl+K command palette, the "Ask My Network" plain-language device filter, and the local AI Copilot. Check what those already cover before starting. Planned, in three tiers, each working with a local or OpenAI-compatible model and falling back to keyword filters without one:
  - *Tier 1, read-only questions*: turn plain questions ("Windows servers under 15 % disk or waiting for a reboot", "endpoints without BitLocker") into filters on live map and RMM data.
  - *Tier 2, read-only summaries*: combine stopped services, event log errors, pending patches and audit diffs into a short troubleshooting summary.
  - *Tier 3, previewed actions*: suggest only allow-listed actions (restart a service, add a maintenance window, isolate a host, open a ticket) as a preview card the user confirms, behind RBAC and step-up auth. Never runs destructive actions by itself, and never sends AI-written scripts without a person reviewing them.
- **API reference page in the manual**: a page under `docs/manual/` listing every `/api/...` route with its method, what it does, who may call it (sign-in, Admin PIN, Business Mode permission, or its own token such as webhooks and probes) and the module that owns it. Generate the list from each module's `ROUTES` (see [MODULE-SPLIT-PLAN.md](MODULE-SPLIT-PLAN.md)) plus a short description per route, and add a test that fails when a route has no description. Start once Step 4 of the split is done, so the paths stop moving.

## iot: energy and smart-home hubs

- **Power cost from more meters**: *exists*: the monthly cost per rack and per server, from the watts of an HPE iLO or those typed in the rack. *To do*: use measured watts from UPS/NUT, smart plugs and Dell iDRAC too, without counting the load of a UPS on top of the devices behind it. None of them puts its watts on the map yet.

## automation: flows and approvals

- **Approve / Deny from the phone notification** [32.6]: *exists*: alerts on `/mobile`, and browser notifications while a Z9 page is open. Needs *Real push notifications* below first. *To do*: **Approve** and **Deny** buttons in the notification itself for step-up requests and flow approval gates.
- **Real push notifications**: alerts on the phone when Z9 is closed. Browser alerts work only while a Z9 page is open: `sw.js` has a receiver for push messages, but the server does not send any. Needs a key pair for the server (VAPID), saved subscriptions per user and device, encrypted messages (RFC 8291) without outside packages, and HTTPS on the phone.
- **AI Build and the AI helpers on bigger models**: tested only with a 9b model on a small GPU (see [the flow schedules manual page](manual/flow-schedules-and-ai-build.md)). With a larger GPU: rerun the AI Build prompts (times, weekdays, monthly, intervals) and the language checks against bigger models, and see how often the answer is not valid JSON; try Ollama's JSON output mode (`format: "json"`) for AI Build; make the fixed wait limits (12–35 seconds) follow the model or a setting; and let "Ask My Network" use the model to read the question, not only to summarize keyword matches (see "Ask Z9" under core).
- **Git-backed library of flows and rules** [32.5]: subscribe to a public or private Git repository of flows, ComStore components and compliance rules, and keep them in sync.
- **Quarantine that really blocks**: *exists*: a list of devices, which a flow can add to. *To do*: block the device on the router, the switch port or the Wi-Fi, with a preview, a confirmation and a way back, and only call it blocked after checking.
- **Client networks that really switch**: *exists*: a list of networks with their IT Glue IDs. *To do*: a map, devices and settings of its own for each.
- **Flow blocks in every language**: *exists*: the names of the blocks and most settings are translated. *To do*: the names of some settings and the result texts of the blocks are in English.
- **Off-hours power schedules that really switch**: *exists*: the savings calculator with devices, days and times. *To do*: shut the devices down and wake them by the schedule, with a preview, a confirmation when it is switched on, and exceptions for devices in use. Until then a flow with a schedule trigger does it.

## integrations: documentation systems

- **Choose the kind of device for NetBox and Snipe-IT**: *exists*: chosen devices are created and updated in NetBox, Snipe-IT and Atlassian JSM Assets, with a preview. New ones get the first device type and role (NetBox) or model and status (Snipe-IT) on the list there; the preview names them. *To do*: choose them per kind of device, send the IP address to NetBox, and try all three with the real services.
- **Reports in your own language**: alerts, the network report, the executive report, the post-mortems and the notes on helpdesk tickets are always in English. Write them in the language of the user or of the customer.

## security: detection and hardening

- **Threat lists for DNS names, files and endpoints** [31.6]: *exists*: the addresses in NetFlow and sFlow traffic are compared with the lists of abuse.ch. *To do*: compare DNS queries, open connections and file hashes of endpoints too. No agent reports them yet.
- **More CIS checks with a fix** [31.3]: *exists*: Level 1 checks per endpoint, and a button that fixes SMBv1, the Windows firewall, RDP and UAC. *To do*: fixes for the Linux firewall, SSH root login and disk encryption that cannot lock anybody out or lose a recovery key.
- **Encrypt recovery keys and secrets saved earlier**: *exists*: disk recovery keys and runbook secrets are encrypted when they are saved. *To do*: encrypt those from before the update as well. Today they stay readable in the data folder until they are saved again.
- **Look inside packet captures in the browser** [31.7]: *exists*: captures of up to a minute with `tcpdump` / `pktmon` on an endpoint; the file stays there and is fetched with the file manager. Tried on a real Windows Server, and its script on a real Linux system, not yet on [macOS](#tests-on-a-real-mac-and-linux). *To do*: show the HTTP, DNS and TLS handshakes of a capture in the browser, without downloading it.
- **macOS FileVault & posture reporting from the agent**: *exists*: BitLocker and FileVault recovery keys are encrypted at rest on the server. *To do*: have the macOS agent report FileVault recovery keys plus SIP, Gatekeeper, firewall and MDM posture (today it only reports whether FileVault is on).
- **Decoy ports on servers and probes**: *exists*: the canary ports on the Z9 server itself, and a route for hits that other tools report. *To do*: let an agent or a probe open decoy ports, with a warning about ports in use, and report who knocked.
- **Alert when a certificate renewal fails**: *exists*: Z9 renews the Let's Encrypt certificates of the card *Domain & DNS Zones* by itself, and shows a failed try only on that card. *TLS Certificate Expiry Radar* watches the end of the certificate, but not for names with a `*`. *To do*: send an alert when a renewal fails, with the reason and the days that are left, and one when it works again.
- **DNS changes in the audit log**: *exists*: a push to the DNS provider, and issuing or renewing a certificate, are in the audit log with the person who did it. *To do*: log it too when a DNS provider, a zone or a certificate entry is saved, imported or deleted: who, which one and what changed, never the credentials.

## rmm: remote support

- **Status pages and the customer portal in every language**: *exists*: both follow the language of the visitor in 12 languages. The states of services, incidents and tickets are in English. *To do*: all 31 languages, the states too, and a form for a new ticket in the portal.
- **Policy folders that plan the updates**: *exists*: a folder sets the services to watch, the alert limits and the name in the tray. *To do*: its patch schedule. The server sends it, but no agent uses it.
- **ComStore policies on the page**: *exists*: a policy that installs an app and keeps it up to date in a policy folder, only through the API (`/api/v82/comstore/policies`). *To do*: a page for it.
- **Record Remote Desktop sessions**: record a session for the audit log, tell the user at the endpoint about it, and delete old recordings after a chosen number of days. The old tick box for it only saved its own state and is gone.
- **Update cache on the local network**: let a network probe keep downloaded updates, so that the endpoints of a site fetch them only once from the internet. The old counter for it was always 0 and is gone.
- **Maybe: limits per user**: *exists*: RMM user groups that are limited to certain customers. *To do, if someone needs it*: the same for a single user, also per site or read-only, built on the user groups. The old *Tenancy & Co-Managed* tab only saved such limits and applied none, so it is gone.
- **Choose which actions ask for a confirmation**: *exists*: which ways count (Admin PIN, single sign-on, passkey). *To do*: choose the actions. Risky ones always ask today.
- **Ad-hoc support with a 6-digit PIN at `/sos`** [31.5]: the user opens `/sos`, gets a 6-digit PIN and a one-time session program that needs no install and deletes itself when the session ends.
- **A second technician joins a session** [31.8]: let another technician join an active remote desktop or web terminal session, read-only or with shared control.
- **Live sessions in the user's language**: the consent question and the chat window on the endpoint are in English. Send the texts with the session, in the language of the endpoint.
- **Pick a signed-in Windows user**: *exists*: Remote Desktop has a list for the sessions of a terminal server, and the agent can switch to one. *To do*: no agent reports the sessions, so the list never appears. On an endpoint that asks for consent, the server refuses the switch until the other user can be asked as well.
- **Remote Desktop permission on a Mac after an update**: macOS ties *Screen Recording* and *Accessibility* to the exact program file, because the agent is not signed with an Apple Developer ID. Whether the permission is lost when the agent updates itself is on the list of [tests on a real Mac](#tests-on-a-real-mac-and-linux). A signed agent would keep it.
- **Name of the Mac app**: rename *LAN NOC Agent* to Z9: the app folder, its question to the user, the lists in the system settings, and the steps in the Remote Desktop guide. Installed Macs need a move from the old folder. macOS may then ask for *Screen Recording* and *Accessibility* again on every Mac, so do it once, best together with a signed agent.
- **Token of the Remote Desktop helper**: on Windows and on a Mac the helper gets the agent's token on its command line. On a Mac it runs as the signed-in user, who may not read the agent's config. Give it a token that is valid for the one session only.
- **Token in scripts on a Mac**: when a script or a scan reports to the server, the agent's token is part of the `curl` command for a moment, where other users of that Mac can see it. The fix needs a [test on a real Mac](#tests-on-a-real-mac-and-linux).
- **Support requests need the agent's token**: the route behind the tray icon's *Request Remote Support* (`/api/v56/rmm-agent/support-request`) has no authentication, so anyone who can reach the server can raise a support alert on an endpoint they name by agent id or host name. It cannot run anything, and it is limited to 5 in 10 minutes for an endpoint and 40 for all, so somebody could use up the 40. The tray runs as the signed-in user, who may not read the agent's token: let the agent's service send the request.
- **A trained model for the NetBrain sidecar**: `netbrain/netbrain_sidecar.py` answers with fixed rules. It needs a small model for device types that can run on an NPU (RKNN-Lite, ONNX Runtime). Once the model exists, it will be tried on a real NPU in a cluster, after the audit.
- **TrueNAS hosts in the RMM list**: show a TrueNAS SCALE host as an entry of its own with a *TrueNAS* tag, like a network probe has its tag, without installing an agent. Its card shows the load and the pools, the apps, and a site and notes that can be written there. *Exists*: Z9 reads pools, apps and system information over the TrueNAS API with the key from Settings (the map device, Stats → TrueNAS SCALE Apps, and the pool cards), and probes have a page with a site and notes in RMM. *To do*: the entry and its card, more than one TrueNAS host, and first checking what else the API offers for it, such as disk health, alerts, snapshots and replication.
- **Open pages that follow the map**: a page loads the map when it opens. What the server changes later (its own scans, site agents, network probes) shows only after loading the page again, and saving from an old page puts the old state back. *Exists*: with Business Mode's database, a map saved by someone else reloads the page, and a save over a newer map is refused. *To do*: the same without the database, and take over new devices without losing unsaved changes.
- **Network probe built into the server agent**: Deep Control had a switch for it and the install page promised it, but no agent ever scanned anything. The switch and the promise are gone. Build it for real: the agent scans the networks it is on at the interval you choose, and what it finds appears under its site like the finds of a network probe. Bring the switch and the text on the install page back once it works. `/api/v59/agent-probe/*` already stores the switch and the hosts.
- **USB guard on macOS, and turning all ports off for good**: macOS is refused today. On Linux *Disable ALL* affects only devices plugged in later and ends at a restart. No agent reports USB events yet.
- **Patch rings that patch**: *exists*: rollouts with a pilot and a production group, a waiting time, and *Promote* and *Halt*. They only change a status: no update is sent, and nothing checks the pilot group. The tab says so. *To do*: send the updates to the pilot group, judge it from the results of the commands and the state of the endpoints, and only then send them to production, with an alert when a rollout stops. Then put "Canary Patch Rings" back into the feature list at the top of the README; it was taken out in 5.30.0 because the rings do not patch anything yet.
- **Packet storms from the switches**: *exists*: a storm is noticed when something sends switch counters to `/api/v60/packet-storm/evaluate`, and approving an isolation is only logged. *To do*: read the counters over SNMP, and shut the port after the approval.
- **CVE list that stays up to date**: *exists*: a built-in list of 17 well-known vulnerabilities, checked by hand against the CVE registry. *To do*: fetch a public feed on a schedule, match far more programs, and use the security data of the Linux distributions, since a package version alone does not show whether the fix is in.
- **Firewall matrix from the firewall**: *exists*: a matrix of your own notes on which VLAN may reach which. *To do*: read the rules from OPNsense, pfSense, UniFi and MikroTik, and compare them with the notes.
- **Try shutdown sequences on real devices**: *exists*: sequences over SSH, by hand or when a NUT UPS runs low, tested only with made-up hosts. *To do*: try them with a real UPS and hosts, and let the user edit a saved sequence, its commands and waits on the page.
- **Billing for backups**: MSP billing counts servers, workstations, network gear and MDM devices. Nothing tells Z9 which endpoints are backed up, so the *Backup* column was always 0 and was removed. Bring it back once the backup state of an endpoint is known.
- **MDM connectors**: *exists*: Microsoft Intune and Workspace ONE are read every six hours and listed on their card, tested only against made-up answers. *To do*: try both for real, link the devices to endpoints and customers, and bill them per customer.
- **Microsoft 365 and EDR connectors**: *exists*: the MSP Hub tab saves the settings, and says that nothing uses them. *To do*: read users, licences and alerts from Microsoft 365 and the EDR service, or take the tab out.

## Hardware page

- **The remaining device cards into the Network devices list**: *exists*: one list for routers, gateways, firewalls, Sagemcom, RouterOS, SwOS and Aruba switches (`modules/integrations/lannoc_network_devices.py`). *To do*: Nokia, Zyxel Nebula, the local Zyxel card and Aruba Central, which still have their own cards on the Hardware page, and then remove the hidden ASUS, firewall and fiber cards from `network-map.html`.
- **Clients of a Sagemcom and of the status-only gateways on the map**: *exists*: the modem's signal and channels, and the status of Google Wifi, Deco, OpenWrt, pfSense and others. *To do*: read their connected clients, brand by brand, where the device offers them.

## Packaging

- **Stop publishing the agents as `lannoc-agent-*`** [deferred until notice]: *exists*: since v5.33.0 every release has the agents as `z9-agent-*` and, with the same content, as `lannoc-agent-*` (`.github/workflows/rust-agent-release.yml`). Servers and installers since v5.33.0 take the new name; older ones only know the old one. *To do*: drop the old name when no server older than v5.33.0 is left.
- **Signed Windows and macOS agent builds** [deferred]: *exists*: the Windows server installer workflow signs the installer and `LAN-NOC.exe` with `signtool` when a certificate is set in the repository secrets; the agent builds are not signed. *To do*: buy an Authenticode certificate, sign the Windows agent with it, and sign and notarise macOS agent builds with a Developer ID (`notarytool`), so SmartScreen stops warning and macOS keeps privacy permissions across updates. Waits on buying the certificates.

## Tests on a real Mac and Linux

These parts are built, but have only run against stand-ins there. Collected here so that one session on each system covers them all.

**On a Mac, with the server running on it**

- **Ping**: the ping matrix cards, the mesh test, the *Ping check* step in flows and the scan. Each has to find devices that answer only pings, and show none for an address without a device. The waiting time was a thousandth of what it should be; the fix has only seen made-up output.

**On a Mac, with the agent**

- **Installing and removing**: the installer from start to end, and that nothing stays behind after removal.
- **Update of the agent**: that it restarts and checks in, and whether *Screen Recording* and *Accessibility* are lost.
- **Remote Desktop**: mouse and keyboard, and a Mac without OpenCore Legacy Patcher.
- **Live sessions**: WebRTC with the real agent.
- **Deep Control**: listing a folder, downloading, uploading, and reading and changing files under `/etc` and sysctl values.
- **Packet capture** with `tcpdump`.
- **App updates** with a real Homebrew.
- **Tech Companion**.

**On Linux**

- **Ping**: *done*: works on a real Raspberry Pi with Debian 13 (matrix cards, mesh test, the *Ping check* step, and the ping of the scan). *To do*: the same in the Docker image, and with a system language that writes decimals with a comma.
- **Packet capture**: *done*: the capture script works with a real `tcpdump` on the Raspberry Pi: with a filter, without any matching packet, up to the size limit, and with a wrong filter or interface. A capture that reaches the size limit ends in the middle of a packet. *To do*: the same through a real agent.
- **App updates** with dnf and zypper.
- **USB guard**: *done*: all four actions tried on a real Ubuntu server, with a card reader (`usb-storage`) and an SSD in an M.2 enclosure (`uas`). *To do*: the same through a real agent. Not on a computer that starts from USB (many Raspberry Pis do).

## Removed from the old list

- **Hardware warranty lookup from serials** [32.7] was already built as the Hardware Warranty & Lifecycle Tracker (Dell / HP / Lenovo lookup and manual entry, in `rmm/lannoc_hardware_warranty.py`).
