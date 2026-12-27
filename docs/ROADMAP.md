# Roadmap

Work that is planned but not built yet, grouped by the module folder it belongs in (see [MODULE-LAYOUT.md](MODULE-LAYOUT.md)). An item moves to the CHANGELOG when it ships; its UI text and manual page change in the same commit.

Where part of an item already exists, the entry says what exists and what is left. The number in brackets is the item's number in the old phase roadmap, for reference.

## map: topology, rack and telemetry

*(All open map items are currently completed or moved to real-hardware testing below.)*

## core: platform

- **Full dual-stack IPv6** [31.9]: IPv6 is supported only in parts today; audit what exists first. Then: listen on `::` as well, NDP neighbour discovery and IPv6 ping, IPv6 SNMP / TCP / HTTP / TLS probes, `[IPv6]:port` handling everywhere (URLs, reverse proxies, WebAuthn, isolation firewall rules with `ip6tables` and the Windows IPv6 firewall), IPv6 check-in for the Rust and Python agents, and IPv6 hosts and prefixes on the map and in IPAM.
- **"Ask Z9" command bar** [32.3]: *exists*: the Ctrl+K command palette, the "Ask My Network" plain-language device filter, and the local AI Copilot. Check what those already cover before starting. Planned, in three tiers, each working with a local or OpenAI-compatible model and falling back to keyword filters without one:
  - *Tier 1, read-only questions*: turn plain questions ("Windows servers under 15 % disk or waiting for a reboot", "endpoints without BitLocker") into filters on live map and RMM data.
  - *Tier 2, read-only summaries*: combine stopped services, event log errors, pending patches and audit diffs into a short troubleshooting summary.
  - *Tier 3, previewed actions*: suggest only allow-listed actions (restart a service, add a maintenance window, isolate a host, open a ticket) as a preview card the user confirms, behind RBAC and step-up auth. Never runs destructive actions by itself, and never sends AI-written scripts without a person reviewing them.
- **A currency setting**: prices in the rack designer, the asset register and for electricity are always shown in euros. *Exists*: customer contracts, MSP rates, off-hours schedules and the idle machine check each keep a currency of their own. *To do*: one setting for the currency of the whole server, which those prices use and which the others start from. Existing contracts and invoices keep theirs. Spot prices stay in euros until there are [more sources for them](#iot-energy-and-smart-home-hubs).

## iot: energy and smart-home hubs

- **Electricity prices for more countries**: *exists*: spot prices in euros for the Nordic and Baltic countries from [spot-hinta.fi](https://spot-hinta.fi), and a note about that on the card. *To do*: a choice of price source, with prices in the currency of the country. [elecz-api](https://github.com/zemloai-ctrl/elecz-api) is a basis for it: one address without a sign-in for over 40 countries, which names the market each price is from. Its units differ (cents, pence, whole yen), and not every country has prices for each hour. It is run by one company, so also read the markets themselves where that is possible: ENTSO-E for Europe, Octopus Agile for Great Britain. Each source gets its own switch under the lookups at outside services, and a price that can't be read is never guessed.

## automation: flows and approvals

- **The same for iPhone** [deferred]: Apple lets an app wait for alerts in the background only over its own push service, and apps can't simply be installed from a file. To be thought about after the Android app.

## integrations: documentation systems

*(All open integrations items are currently completed or moved to real-hardware testing below.)*

## security: detection and hardening

- **Password for the Tech Companion**: *exists*: it runs as your own user, listens only on that computer and answers only the pages of its own Z9. *To do*: a secret that Z9 and the companion agree on at installation, so other programs and users of a shared computer can't use it.
- **API tokens with their own rights**: *exists*: one API key (*Settings → Security & API*). It always has full administrator rights, never expires, and a new one replaces it. *To do*: a page for tokens.
  - Several tokens, each with a name and a note about what uses it. Made, renewed and revoked one by one, shown once, kept only as a hash.
  - Rights per token: read only, or chosen areas (map, waking and power, scans, RMM, flows, settings), and for RMM only certain customers. A token never has more rights than the person who made it.
  - An expiry date with a warning before it, and limits on the addresses a token works from and on calls per minute.
  - Last used: when, from where, for which route. Making, changing and revoking a token, and what was changed with it, stand in the audit log with its name.
  - What asks for a fresh confirmation stays closed for a token unless an administrator allows it for that token.
  - Tokens for the customer portal, which never expire today, get an expiry date too.
  - The key in use today goes on working as the first token, so nothing breaks with the update.
  - The API page lists the right that each route needs.
- **Threat lists for DNS names, files and endpoints** [31.6]: *exists*: the addresses in NetFlow and sFlow traffic are compared with the lists of abuse.ch. *To do*: compare DNS queries, open connections and file hashes of endpoints too. No agent reports them yet.
- **More CIS checks with a fix** [31.3]: *exists*: Level 1 checks per endpoint, and a button that fixes SMBv1, the Windows firewall, RDP and UAC. *To do*: fixes for the Linux firewall, SSH root login and disk encryption that cannot lock anybody out or lose a recovery key.
- **Look inside packet captures in the browser** [31.7]: *exists*: captures of up to a minute with `tcpdump` / `pktmon` on an endpoint, plus a built-in browser `.pcap` / `.pcapng` inspector showing HTTP, DNS, and TLS SNI handshakes without external tools. Tried on a real Windows Server, and its script on a real Linux system, not yet on [macOS](#tests-on-a-real-mac-and-linux). *To do*: stream a capture directly from the endpoint into the inspector without fetching it via the file manager first.
- **macOS FileVault & posture reporting from the agent**: *exists*: BitLocker and FileVault recovery keys are encrypted at rest on the server. *To do*: have the macOS agent report FileVault recovery keys plus SIP, Gatekeeper, firewall and MDM posture (today it only reports whether FileVault is on).

## rmm: remote support

- **Slow web terminal**: *exists*: Linux, macOS and Windows terminal relays now reuse persistent HTTP keep-alive connections, Windows ConPTY wakes immediately on output instead of sleeping 25 ms, and session recording writes outside the server lock. *To do*: verify typing latency on real Windows, macOS and Linux endpoints.
- **Laggy Remote Desktop**: *exists*: Windows and macOS helpers now wake immediately on mouse/keyboard input (instead of sleeping up to 250 ms while idle), allow up to 30 FPS for tile/JPEG frames, and smoke-test `ffmpeg` hardware encoders (`h264_nvenc`, `h264_qsv`, `h264_amf`, `h264_mf`, `h264_videotoolbox`, `h264_vaapi`) before selecting one so non-working compiled-in encoders fall back cleanly. *To do*: build native hardware H.264 encoding directly into the Rust agent (Windows Media Foundation + macOS VideoToolbox, with optional BSD software fallback) so endpoints need neither external `ffmpeg` nor WebRTC for smooth persistent 30–60 FPS video over LAN WebSocket, and measure click-to-frame latency on real Windows and macOS endpoints.
- **Laggy Remote Desktop on a Mac**: *seen on a real MacBook Air, which is slow in itself*. The session works. *To do*: measure on it after the fixes above, to tell the Mac's own slowness from Z9's.
- **The agent for Mac no longer adds itself to the *Screen Recording* list**: *seen on a real Mac*. The permission has to be given by adding the app with **+**. *To do*: find out whether this is a fault or the known behaviour of a Mac with OpenCore Legacy Patcher, where macOS never asks. If it also happens on a Mac without the patcher, start with `missing_permissions()` in `agent-rust/src/remote_desktop/macos/permissions.rs`. The guide in the Remote Desktop window already says how to add the app by hand.
- **A console window opens on the Windows desktop during Remote Desktop**: it was fixed before and is back. *To do*: find out which program the window belongs to, hide it, and check it on Windows 11 with Windows Terminal as the default.
- **Policy folders that plan the updates**: *exists*: a folder sets the services to watch, the alert limits and the name in the tray. *To do*: its patch schedule. The server sends it, but no agent uses it.
- **"Check now" button for RMM agent releases**: *exists*: the server checks GitHub for new agent releases once every 6 hours, and `POST /api/v56/rmm/agent-update/fetch-github` triggers an immediate check. *To do*: add a *Check for updates now* button on the *RMM Agent Settings & Auto-Update Policy* card so admins don't have to wait up to 6 hours after a release is published.
- **Clean up old mislabeled & duplicate warranty entries**: *exists*: `detect_warranty_vendor()` no longer falls back to `"Lenovo"` for arbitrary serial numbers when `manufacturer` is empty. *To do*: prune or repair legacy bogus `"Lenovo"` (`Unknown`) records already saved in `hardware_warranties.json` (and on enrolled agents) for non-Lenovo devices (e.g. Raspberry Pis, Macs), and remove or deduplicate orphaned warranty entries left behind when an endpoint is deleted or re-enrolled with a new `agent_id`.
- **Custom apps & OS/group targeting in Third-Party App Auto-Patching**: *exists*: *Settings → RMM → Third-Party App Auto-Patching* tracks 8 built-in apps (`DEFAULT_THIRD_PARTY_APPS`) with one global allow/block tick per app and only updates already-installed apps across all online endpoints (with per-endpoint opt-out on the endpoint's *Installed apps* tab). *To do*: let admins add and remove custom applications (with their `winget` / `apt` / `dnf` / `zypper` / `brew` package IDs) directly on the card, and target which apps are installed or updated per platform (Windows, Linux, macOS, servers) or device group / policy folder.
- **Record Remote Desktop sessions**: record a session for the audit log, tell the user at the endpoint about it, and delete old recordings after a chosen number of days. The old tick box for it only saved its own state and is gone.
- **Update cache on the local network**: let a network probe keep downloaded updates, so that the endpoints of a site fetch them only once from the internet. The old counter for it was always 0 and is gone.
- **Maybe: limits per user**: *exists*: RMM user groups that are limited to certain customers. *To do, if someone needs it*: the same for a single user, also per site or read-only, built on the user groups. The old *Tenancy & Co-Managed* tab only saved such limits and applied none, so it is gone.
- **Ad-hoc support with a 6-digit PIN at `/sos`** [31.5]: the user opens `/sos`, gets a 6-digit PIN and a one-time session program that needs no install and deletes itself when the session ends.
- **A second technician joins a session** [31.8]: let another technician join an active remote desktop or web terminal session, read-only or with shared control.
- **Live sessions in the user's language**: *exists*: the consent question and the title of the chat window follow the language of the page that starts the session. *To do*: use the language of the endpoint and translate the buttons of the chat on Windows.
- **Pick a signed-in Windows user**: *exists*: Remote Desktop has a list for the sessions of a terminal server, and the agent can switch to one. *To do*: no agent reports the sessions, so the list never appears. On an endpoint that asks for consent, the server refuses the switch until the other user can be asked as well.
- **Name of the Mac app**: rename *LAN NOC Agent* to Z9: the app folder, its question to the user, the lists in the system settings, and the steps in the Remote Desktop guide. Installed Macs need a move from the old folder. macOS may then ask for *Screen Recording* and *Accessibility* again on every Mac, so do it once, best together with a signed agent.
- **Token of the Remote Desktop helper**: on Windows and on a Mac the helper gets the agent's token on its command line. On a Mac it runs as the signed-in user, who may not read the agent's config. Give it a token that is valid for the one session only.
- **Token in scripts on a Mac**: when a script or a scan reports to the server, the agent's token is part of the `curl` command for a moment, where other users of that Mac can see it. The fix needs a [test on a real Mac](#tests-on-a-real-mac-and-linux).
- **A trained model for the NetBrain sidecar**: `netbrain/netbrain_sidecar.py` answers with fixed rules. It needs a small model for device types that can run on an NPU (RKNN-Lite, ONNX Runtime). Once the model exists, it will be tried on a real NPU in a cluster, after the audit.
- **Finished Kubernetes jobs look like a fault**: *seen on a real cluster*. A pod with the state *Succeeded* (an installation job that is done) is yellow and lowers the count, such as 13/16. *To do*: show it in grey as finished and leave it out of the count, in the panel of the device and on the container card.
- **TrueNAS hosts in the RMM list**: show a TrueNAS SCALE host as an entry of its own with a *TrueNAS* tag, like a network probe has its tag, without installing an agent. Its card shows the load and the pools, the apps, and a site and notes that can be written there. *Exists*: Z9 reads pools, apps and system information over the TrueNAS API with the key from Settings (the map device, Stats → TrueNAS SCALE Apps, and the pool cards), and probes have a page with a site and notes in RMM. *To do*: the entry and its card, more than one TrueNAS host, and first checking what else the API offers for it, such as disk health, alerts, snapshots and replication.
- **Network probe built into the server agent**: Deep Control had a switch for it and the install page promised it, but no agent ever scanned anything. The switch and the promise are gone. Build it for real: the agent scans the networks it is on at the interval you choose, and what it finds appears under its site like the finds of a network probe. Bring the switch and the text on the install page back once it works. `/api/v59/agent-probe/*` already stores the switch and the hosts.
- **USB guard on macOS, and turning all ports off for good**: macOS is refused today. On Linux *Disable ALL* affects only devices plugged in later and ends at a restart. No agent reports USB events yet.
- **Patch rings that patch**: *exists*: rollouts with a pilot and a production group, a waiting time, and *Promote* and *Halt*. They only change a status: no update is sent, and nothing checks the pilot group. The tab says so. *To do*: send the updates to the pilot group, judge it from the results of the commands and the state of the endpoints, and only then send them to production, with an alert when a rollout stops. Then put "Canary Patch Rings" back into the feature list at the top of the README; it was taken out in 5.30.0 because the rings do not patch anything yet.
- **Packet storms from the switches**: *exists*: a storm is noticed when something sends switch counters to `/api/v60/packet-storm/evaluate`, and approving an isolation is only logged. *To do*: read the counters over SNMP, and shut the port after the approval.
- **CVE list that stays up to date**: *exists*: a built-in list of 17 well-known vulnerabilities, checked by hand against the CVE registry. *To do*: fetch a public feed on a schedule, match far more programs, and use the security data of the Linux distributions, since a package version alone does not show whether the fix is in.
- **Firewall matrix from the firewall**: *exists*: a matrix of your own notes on which VLAN may reach which. *To do*: read the rules from OPNsense, pfSense, UniFi and MikroTik, and compare them with the notes.
- **Billing for backups**: MSP billing counts servers, workstations, network gear and MDM devices. Nothing tells Z9 which endpoints are backed up, so the *Backup* column was always 0 and was removed. Bring it back once the backup state of an endpoint is known.
- **MDM connectors**: *exists*: Microsoft Intune and Workspace ONE are read every six hours and listed on their card. *To do*: link the devices to endpoints and customers, and bill them per customer.
- **Microsoft 365 and EDR connectors**: *exists*: the MSP Hub tab saves the settings, and says that nothing uses them. *To do*: read users, licences and alerts from Microsoft 365 and the EDR service, or take the tab out.

## Hardware page

- **Remove hidden legacy hardware cards from `network-map.html`**: *exists*: Nokia, Zyxel Nebula, local Zyxel, and Aruba Central are now in the unified *Network devices* list (`modules/integrations/z9_network_devices.py`). The cards of Nokia, Nebula and Aruba Central still show, because the list lacks the SR OS services, the refresh token of Central and the automatic scan; add these to the list first. *To do*: remove the remaining retired hidden card markup (`settings-asus-card`, `settings-v38-fw-card`, `settings-v32-fiber-card`, `settings-nokia-card`, `settings-nebula-card`, `settings-aruba-central-card`) and their legacy inline handlers from `network-map.html`.
- **Clients of the remaining status-only gateways on the map**: *exists*: Sagemcom (`Device/Hosts/Hosts`), OpenWrt (`luci-rpc.getDHCPLeases`), and pfSense DHCP leases now feed connected clients onto the map, alongside the modem's signal/channels and the status of Google Wifi, Deco, VyOS and others. *To do*: read connected clients from the remaining gateways (Google Wifi, Deco, VyOS, etc.) where the device offers them.

## Packaging

- **Stop publishing the agents as `lannoc-agent-*`** [deferred until notice]: *exists*: since v5.33.0 every release has the agents as `z9-agent-*` and, with the same content, as `lannoc-agent-*` (`.github/workflows/rust-agent-release.yml`). Servers and installers since v5.33.0 take the new name; older ones only know the old one. *To do*: drop the old name when no server older than v5.33.0 is left.
- **Signed Windows and macOS agent builds** [deferred]: *exists*: the Windows server installer workflow signs the installer and `LAN-NOC.exe` with `signtool` when a certificate is set in the repository secrets; the agent builds are not signed. *To do*: buy an Authenticode certificate, sign the Windows agent with it, and sign and notarise macOS agent builds with a Developer ID (`notarytool`), so SmartScreen stops warning and macOS keeps privacy permissions across updates. Waits on buying the certificates.

## Tests on a real Mac and Linux

These parts are built, but have only run against stand-ins there. Collected here so that one session on each system covers them all.

**On a Mac, with the server running on it**

- **Ping**: the ping matrix cards, the mesh test, the *Ping check* step in flows and the scan. Each has to find devices that answer only pings, and show none for an address without a device. The waiting time was a thousandth of what it should be; the fix has only seen synthetic output.

**On a Mac, with the agent**

- **Installing and removing**: the installer from start to end, and that nothing stays behind after removal.
- **Update of the agent**: that it restarts and checks in, and whether *Screen Recording* and *Accessibility* are lost.
- **Remote Desktop**: mouse and keyboard, localized consent & live chat dialogs (`Z9_RD_UI_B64`), and a Mac without OpenCore Legacy Patcher.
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
- **Decoy ports on probes & server agents**: test TCP decoy port binding, port-in-use warning, and knock alerts with a deployed `lannoc-agent.py` probe and a compiled Linux Rust server agent ([manual](manual/decoy-ports.md)).

## Tests on other devices and live services

These parts are built, but have only run against stand-ins.

**On Windows, with the agent**

- **Localized Remote Desktop dialogs**: verify consent dialog and Live Support Chat titles/buttons in non-English languages (`Z9_RD_UI_B64`) on a released Windows agent build.
- **Tray support-request handoff**: verify clicking *Request Remote Support…* in the user tray leaves its text in `tray-requests\`, also for somebody who is no administrator, and that the agent's service sends it with its token.
- **Decoy ports on server-role agents**: verify TCP decoy port binding, port-in-use detection, and knock reporting on a compiled Windows Rust server agent ([manual](manual/decoy-ports.md)).

**On a phone (HTTPS)**

- **Web Push notifications & Approve/Deny**: test live VAPID / RFC 8291 delivery through Apple APNs / Google FCM / Mozilla Autopush and tapping *Approve* / *Deny* on both flow approval gates and step-up confirmation notifications ([manual](manual/web-push.md)).
- **Android Companion APK**: *done*: QR pairing and live test alerts over SSE verified on a real Android phone. *To do*: test TLS certificate pinning (and mismatch rejection) over HTTPS, multiple paired Z9 instances, foreground-service reconnect over VPN, and phone-lock approval for flows and step-up confirmations ([manual](manual/android-companion.md)).

**On network hardware & power devices**

- **Switch faceplate port changes**: test live VLAN, port label, PoE toggle, and *Bounce PoE* on real HP Aruba, MikroTik RouterOS and Ubiquiti UniFi switches. VLAN and port label on MikroTik SwOS were tested on a CSS326 (SwOS 2.19); PoE on SwOS is not built, because its values differ by model ([manual](manual/switch-faceplate.md)).
- **Quarantine blocking & rollback**: test live `block-sta`/`unblock-sta` on a real UniFi controller and `z9-quarantine` address-list add/remove on a real MikroTik RouterOS firewall ([manual](manual/quarantine.md)).
- **IPsec tunnels on the VPN map layer**: test live active IPsec peer reading against real MikroTik RouterOS (`/rest/ip/ipsec/active-peers`) and OPNsense (`/api/ipsec/sessions/search_phase1`) firewalls ([manual](manual/vpn.md)).
- **Sagemcom, OpenWrt & pfSense connected clients**: test live client discovery (`Device/Hosts/Hosts` on Sagemcom, `luci-rpc.getDHCPLeases` on OpenWrt, DHCP lease REST API on pfSense) against real hardware ([manual](manual/network-devices.md)).
- **Nokia, Zyxel Nebula, local Zyxel & Aruba Central in Network devices**: verify live test/sync through the unified *Network devices* list against real devices and cloud organizations ([manual](manual/network-devices.md)).
- **Alternative routers (Omada, FRITZ!Box, OPNsense & older UniFi controllers)**: test live client and AP sync against real hardware (UniFi Express 7 is already verified on real hardware).
- **Smart plug meters**: test TP-Link Kasa TCP `9999`, newer Kasa/Tapo KLAP v2 (`P110`/`P115`/`KP125M`), IKEA DIRIGERA, and Homey watt polling against physical plugs ([manual](manual/smart-plug-meters.md)).
- **Dell iDRAC & UPS/NUT power meters**: test live Redfish power reading against a physical Dell PowerEdge iDRAC and live `ups.realpower` accounting against a real NUT UPS ([manual](manual/power-cost.md)).
- **Graceful shutdown sequences**: test SSH and webhook shutdown steps and NUT UPS low-battery triggering against a real UPS and hosts ([manual](manual/shutdown-sequences.md)).
- **Off-hours power schedules**: test scheduled RMM shutdown, Wake-on-LAN wake, and in-use skip detection against physical Windows/Linux endpoints ([manual](manual/power-schedules.md)).

**Against live external services**

- **Federation SSO jump**: test mutual-trust SSO jump and single-use ticket redemption between two live Z9 Control Center instances ([manual](manual/federation-sso.md)).
- **CMDB push**: test create, update, per-category mapping, NetBox `mgmt0` IP assignment, and remote-edit protection against live NetBox, Snipe-IT, and Atlassian JSM Assets instances ([manual](manual/cmdb-sync.md)).
- **MDM connectors**: test live Microsoft Intune and Workspace ONE polling.
- **AI Build & AI helpers on larger models**: rerun AI Build prompts (times, weekdays, monthly, intervals) and language checks on larger Ollama/OpenAI-compatible models with a larger GPU to measure JSON validity.
