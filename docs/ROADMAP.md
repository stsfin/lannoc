# Roadmap

Work that is planned but not built yet, grouped by the module folder it belongs in (see [MODULE-LAYOUT.md](MODULE-LAYOUT.md)). An item moves to the CHANGELOG when it ships; its UI text and manual page change in the same commit.

Where part of an item already exists, the entry says what exists and what is left. The number in brackets is the item's number in the old phase roadmap, for reference.

## map: topology, rack and telemetry

- **NetFlow v9, IPFIX and sFlow decoding**: today the collector decodes only NetFlow v5 (see [the NetFlow manual page](manual/netflow.md)). Datagrams in the other formats are counted as "other packets" and their flows are dropped.
  - NetFlow v9 and IPFIX on UDP 2055: read template records, keep the templates per exporter and observation domain, decode data records with them, and map the fields the cards use (addresses, ports, protocol, bytes, packets, VLAN) into the same conversation store as v5. Handle data that arrives before its template.
  - sFlow v5 on UDP 6343 (the port is already opened): decode flow samples (raw Ethernet, VLAN, IPv4/IPv6, TCP/UDP headers) and counter samples, and scale bytes and packets by the sampling rate.
  - Tests with generated datagrams for each format.
  - When it ships, put the format names back in the card titles ("NetFlow / sFlow / IPFIX Traffic Matrix") in all 31 language packs, and update the manual page.
- **Blast radius: services, VLANs and customers** [31.4]: *exists*: the map's **💥 Blast Radius** mode shows the downstream devices and links behind a chosen node. *To do*: open it from the node's right-click menu ("Simulate outage"), and list the affected VLANs, services and customers as well as devices.
- **Switch front-panel faceplate in Rack view** [32.1]: *exists*: the switch patch panel notes the VLAN and label of a port on the map and in the change log. Nothing is sent to the switch. *To do*: change the VLAN, label and PoE on the switch itself, starting with the makes Z9 already signs in to, and draw the switch front panel in Rack view with live port LEDs (link up, alerting, off) and per-port PoE watts, with **Bounce PoE** on each port.
- **Multi-WAN checks through each line**: *exists*: every line has its own address to check, but all checks leave by the server's current route. *To do*: send each check from the address or interface of its line, so that any address can be used.
- **A smart plug belongs to a device**: *exists*: a war room lock stops the power buttons, endpoint restarts, flows and self-healing. *To do*: link a smart plug to the device it powers, so that a lock on the device covers its plug everywhere. Today only self-healing rules and flows started by the device know which one it is. Scheduled patches that restart an endpoint do not look at locks yet either.
- **One Google Drive backup**: *exists*: two, *TrueNAS & Google Drive Backups* and the older Drive backup, each with its own settings. *To do*: make them one.
- **Map backups that last**: *exists*: every save makes a map backup and the newest 10 are kept. *To do*: also keep one per day for a while, so that many saves in a row do not push out all older ones.
- **Clean up unused pictures**: *exists*: a removed photo or floor plan keeps its file, because undo and map backups may need it. *To do*: delete files that neither the map nor any backup refers to.
- **Scan networks larger than /24**: *exists*: a scan covers the first 254 addresses. *To do*: scan larger networks in parts, without holding up the map.
- **Offsite copy with everything in it**: *exists*: the encrypted copy holds the map, the settings and the endpoints. *To do*: add tickets, racks, images and history, and remove old uploads from Google Drive.
- **Alerts that survive a restart**: *exists*: an alert that cannot be delivered is tried again for some hours. *To do*: keep the waiting ones on disk, and do the same for the *Alert Routing* channel.
- **VPN mesh as a map layer** [32.2]: *exists*: the Remote Edge ring on the map (WireGuard / Tailscale / WARP / ZeroTier clients with handshake freshness), and the VPN overlay and VPN Mesh cards ([manual](manual/vpn.md)). *To do*: a toggleable map layer that draws the tunnels between sites, with peer latency and handshake age, including IPsec.
- **Federation master wallboard with sign-in jump** [32.8]: *exists*: multi-site federation (remote sites added and polled). *To do*: one wallboard that combines all linked Z9 Control Center servers, and a single sign-on jump into any of them.
- **Floor plan walls**: *exists*: *Draw Wall* on the map saves walls with the map. `/api/v60/walls` keeps a second list with a loss per material that no page uses. *To do*: choose the material when drawing, and remove the second list.
- **Mark a device as "mobile" (it can leave the premises)**: a switch on the device for laptops, phones and tablets that people take with them. It has nothing to do with the device type "mobile phone": any device can be marked.
  - A marked device that drops off the Wi-Fi or the network counts as *away*, not as a fault: no offline alarm (alert routing, push, flows, self-healing), no incident in the log, and it doesn't lower the health score or the uptime figures.
  - The map, the device card and the lists show it as "away" with the time it was last seen, and the switch can be set for several devices at once.
  - Suggest the mark for devices that come and go often, but never set it without asking.
  - An endpoint with the RMM agent that is away but still checks in over the internet stays online in RMM.
- **Ask My Network in other languages**: *exists*: it looks for English keywords. *To do*: understand questions in the language of the page.

## core: platform

- **Switches for outside lookups**: two cards on the Stats page ask ipinfo, ipwho.is and ipify for the public IP address as soon as Z9 is opened, and nothing turns that off. *To do*: one place in Settings that lists what Z9 contacts, with a switch for each, and no request while a switch is off.
- **Full dual-stack IPv6** [31.9]: IPv6 is supported only in parts today; audit what exists first. Then: listen on `::` as well, NDP neighbour discovery and IPv6 ping, IPv6 SNMP / TCP / HTTP / TLS probes, `[IPv6]:port` handling everywhere (URLs, reverse proxies, WebAuthn, isolation firewall rules with `ip6tables` and the Windows IPv6 firewall), IPv6 check-in for the Rust and Python agents, and IPv6 hosts and prefixes on the map and in IPAM.
- **"Ask Z9" command bar** [32.3]: *exists*: the Ctrl+K command palette, the "Ask My Network" plain-language device filter, and the local AI Copilot. Check what those already cover before starting. Planned, in three tiers, each working with a local or OpenAI-compatible model and falling back to keyword filters without one:
  - *Tier 1, read-only questions*: turn plain questions ("Windows servers under 15 % disk or waiting for a reboot", "endpoints without BitLocker") into filters on live map and RMM data.
  - *Tier 2, read-only summaries*: combine stopped services, event log errors, pending patches and audit diffs into a short troubleshooting summary.
  - *Tier 3, previewed actions*: suggest only allow-listed actions (restart a service, add a maintenance window, isolate a host, open a ticket) as a preview card the user confirms, behind RBAC and step-up auth. Never runs destructive actions by itself, and never sends AI-written scripts without a person reviewing them.
- **Database encryption as a setting**: *exists*: the encryption of the Business Mode database is chosen by adding `?sslmode=require`, `verify-full` or `disable` (PostgreSQL, MySQL / MariaDB) or `?trustServerCertificate=false` (SQL Server) to the end of the address, see [the manual](manual/business-mode.md). *To do*: a selection in the setup window and the settings instead: automatic, encrypted, encrypted with the certificate checked, never encrypted. It shows only what the chosen database supports (SQL Server is always encrypted, so only the certificate check), says what each choice means, and picks up what an existing address already has.
- **API reference page in the manual**: a page under `docs/manual/` listing every `/api/...` route with its method, what it does, who may call it (sign-in, Admin PIN, Business Mode permission, or its own token such as webhooks and probes) and the module that owns it. Generate the list from each module's `ROUTES` (see [MODULE-SPLIT-PLAN.md](MODULE-SPLIT-PLAN.md)) plus a short description per route, and add a test that fails when a route has no description. Start once Step 4 of the split is done, so the paths stop moving.
- **Each module brings its own help (?)**: the context-aware help is one central table today. Split it so that every module registers its own topic (planned in [MODULE-SPLIT-PLAN.md](MODULE-SPLIT-PLAN.md)). Topics to write then:
  - *Private CA*: the cloud backup does not include the root key, so copy `private_ca/root.key.pem` from the data folder to a safe place yourself. Without it a restored server has no CA, and a new root has to be installed on every computer. Also: revoking a certificate only marks it in the list, and devices accept it until it expires. Update both notes once the revocation list and the root key backup (under *security*) exist.
- **A page for saved boards**: *exists*: boards with a name and the order of their widgets (Settings → Appearance). *To do*: a page that shows a board with live widgets, one of them as the start page, and a link for sharing one read-only.
- **Two servers kept in step**: *exists*: agents try the standby servers in turn, and a copy of the map, endpoints, tickets and golden templates can be taken on one server and loaded on the other by hand. *To do*: do it on a schedule over HTTPS, encrypted because the copy holds the command keys, and show on both servers how old the last copy is. A copy over 16 MB cannot be loaded today.

## iot: energy and smart-home hubs

- **Power cost per server and rack** [32.4]: *exists*: the electricity spot-price tracker (spot-hinta.fi) next to the rack power calculator, and power readings from iLO. *To do*: combine UPS/NUT, smart-plug and iDRAC/iLO watts with the spot price into €/month per server and per rack.
- **5 GHz in the Wi-Fi channel chart** (small bug): *exists*: the *Wi-Fi Channel Congestion Radar* card on the Stats tab scans both bands, names the best channel of each and lists the networks, and the server already works out the load of every 5 GHz channel. *To do*: the bars only show 2.4 GHz; add a switch between 2.4 and 5 GHz above them, which also picks the networks in the list.

- **Hub devices grouped by room**: *exists*: the *Zigbee Devices Sub-Map* draws a frame with the room's name around devices of the same room. *To do*: new devices of a hub are placed in one grid in the order the hub lists them, so with many devices the frames cover each other and the names sit on cards of other rooms; place them room by room.

## automation: flows and approvals

- **Max runtime of a flow block**: *exists*: fixed limits. A script over SSH or in PowerShell and an Ansible playbook are given up after 3 minutes, and a plug in Home Assistant can be off for 30 seconds at most. That is too short for longer scripts, above all on Windows. *To do*: a *Max runtime* field on these blocks, in seconds or minutes, with 3 minutes as the default. A block that runs out of time says so and counts as failed.
- **Approve / Deny from the phone notification** [32.6]: *exists*: alerts on `/mobile`, and browser notifications while a Z9 page is open. Needs *Real push notifications* below first. *To do*: **Approve** and **Deny** buttons in the notification itself for step-up requests and flow approval gates.
- **Real push notifications**: alerts on the phone when Z9 is closed. Browser alerts work only while a Z9 page is open: `sw.js` has a receiver for push messages, but the server does not send any. Needs a key pair for the server (VAPID), saved subscriptions per user and device, encrypted messages (RFC 8291) without outside packages, and HTTPS on the phone.
- **Own security groups in Business Mode**: groups can only be chosen today. A page for making and editing them with their permissions; `/api/v34/business/groups` exists already, but no page uses it.
- **AI Build and the AI helpers on bigger models**: tested only with a 9b model on a small GPU (see [the flow schedules manual page](manual/flow-schedules-and-ai-build.md)). With a larger GPU: rerun the AI Build prompts (times, weekdays, monthly, intervals) and the language checks against bigger models, and see how often the answer is not valid JSON; try Ollama's JSON output mode (`format: "json"`) for AI Build; make the fixed wait limits (12–35 seconds) follow the model or a setting; and let "Ask My Network" use the model to read the question, not only to summarize keyword matches (see "Ask Z9" under core).
- **Git-backed library of flows and rules** [32.5]: subscribe to a public or private Git repository of flows, ComStore components and compliance rules, and keep them in sync.
- **Quarantine that really blocks**: *exists*: a list of devices, which a flow can add to. *To do*: block the device on the router, the switch port or the Wi-Fi, with a preview, a confirmation and a way back, and only call it blocked after checking.
- **Client networks that really switch**: *exists*: a list of networks with their IT Glue IDs. *To do*: a map, devices and settings of its own for each.
- **Flow blocks in every language**: *exists*: the names of the blocks and most settings are translated. *To do*: the names of some settings and the result texts of the blocks are in English.
- **Off-hours power schedules that really switch**: *exists*: the savings calculator with devices, days and times. *To do*: shut the devices down and wake them by the schedule, with a preview, a confirmation when it is switched on, and exceptions for devices in use. Until then a flow with a schedule trigger does it.
- **Alerts over the Mobile Push card**: *exists*: ntfy and Gotify settings with a test message. *To do*: nothing else is sent there; alerts use Alert Routing. Make it one setting, or remove the card.
- **One alert for an outage, not twenty**: *exists*: the card *Outage Cause & Flapping Devices* shows which offline device is the cause, what is cut off behind it, and what keeps going up and down. *To do*: hold back the alerts of the devices behind it and name them in the alert of the cause, send one alert for a flapping device, and pass an alert on when nobody takes it. Never hold one back without showing it.
- **What idle machines cost**: *exists*: a list of idle and switched-off Proxmox machines and idle servers. *To do*: an amount per month, from prices entered per host or from measured power, never from a fixed guess.

## integrations: documentation systems

- **Send devices to NetBox, Snipe-IT and Atlassian JSM Assets**: *exists*: comparisons that list what is missing on which side. *To do*: create and update the chosen devices there, with a preview and one confirmation, and never overwrite a field someone changed there.
- **Reports in your own language**: alerts, the network report, the executive report, the post-mortems and the notes on helpdesk tickets are always in English. Write them in the language of the user or of the customer.

## security: detection and hardening

- **CIS benchmark and NIS2 hardening score** [31.3]: run CIS Level 1 checks per endpoint (firewall, SMBv1, RDP NLA, BitLocker, UAC, SSH root login, unattended upgrades) with a **Fix all safe items** button.
- **DNS and C2 threat-feed radar** [31.6]: match endpoint DNS queries and open connections against Abuse.ch feeds (Feodo Tracker, MalwareBazaar) to catch infected hosts early.
- **Look inside packet captures in the browser** [31.7]: *exists*: captures of up to a minute with `tcpdump` / `pktmon` on an endpoint; the file stays there and is fetched with the file manager. Tried on a real Windows Server, and its script on a real Linux system, not yet on [macOS](#tests-on-a-real-mac-and-linux). *To do*: show the HTTP, DNS and TLS handshakes of a capture in the browser, without downloading it.
- **Private CA: revocation and root key backup**: revoking a certificate only marks it in the list. Publish a revocation list that devices can check. The root key (`private_ca/root.key.pem`) is not in the cloud backup, so a restored server has no CA; offer an encrypted export and import of it.
- **Tie single sign-on accounts to the provider's own ID**: *exists*: an account is found by its username, so someone who signs in with the same name as a local account gets that account. *To do*: remember the provider's ID (`sub`) for each account and refuse a different one.
- **SSO step-up: ask when the sign-in was (to be fixed)**: *exists*: a step-up through single sign-on asks the provider for a fresh sign-in, and refuses one that the provider reports as old. If the provider does not say when the user signed in (`auth_time`), the sign-in is accepted anyway. *To do*: refuse it then. Providers that never send the time, possibly Google, then need the Admin PIN or a passkey for a step-up, and the page has to say so. Test it against both kinds of provider.
- **Break-glass sign-in**: a way back in when single sign-on or the user database is down. *Exists*: the Admin PIN still unlocks the desktop page, but nothing helps when nobody knows it. *To do*: a command, or an entry in the database, that only someone with root access to the server can make. It gives one administrator session, works once, expires after some minutes, and leaves an audit entry and an alert. Nothing about it can be started over the network. With its own manual page.
- **QR code for 2FA**: the settings show the secret as text only. Draw a QR code for the phone, in the browser, so that the secret goes nowhere else.
- **Sign in with an account on the phone page**: it knows only the Admin PIN.
- **Watch for unknown DHCP servers**: the check exists and can raise an alert, but nothing tells it which DHCP servers answer on the network, so it never finds one. Listen for DHCP offers, or ask for them on a schedule.
- **Blocklist check on a schedule**: *alert when listed* is saved, but the check runs only by hand and sends no alert.
- **Encrypt disk recovery keys**: BitLocker and FileVault keys are stored as plain text in the data folder and in its backups. Encrypt them, and keep the key where a restored server can still get it. For FileVault, no agent sends the recovery keys yet; they only arrive through the API. The same goes for the state of SIP, Gatekeeper, the firewall and MDM: the agent reports only whether FileVault is on.
- **Decoy ports on servers and probes**: *exists*: the canary ports on the Z9 server itself, and a route for hits that other tools report. *To do*: let an agent or a probe open decoy ports, with a warning about ports in use, and report who knocked.

## rmm: remote support

- **Status pages and helpdesk settings on the page**: *exists*: customer status pages and the helpdesk webhook work through the API. *To do*: a form for both, a password box that does not put the password in the address, and the public page in the visitor's language.
- **Ad-hoc support with a 6-digit PIN at `/sos`** [31.5]: the user opens `/sos`, gets a 6-digit PIN and a one-time session program that needs no install and deletes itself when the session ends.
- **A second technician joins a session** [31.8]: let another technician join an active remote desktop or web terminal session, read-only or with shared control.
- **Live sessions in the user's language**: the consent question and the chat window on the endpoint are in English. Send the texts with the session, in the language of the endpoint.
- **Pick a signed-in Windows user**: *exists*: Remote Desktop has a list for the sessions of a terminal server, and the agent can switch to one. *To do*: no agent reports the sessions, so the list never appears.
- **Remote Desktop permission on a Mac after an update**: macOS ties *Screen Recording* and *Accessibility* to the exact program file, because the agent is not signed with an Apple Developer ID. Whether the permission is lost when the agent updates itself is on the list of [tests on a real Mac](#tests-on-a-real-mac-and-linux). A signed agent would keep it.
- **Name of the Mac app**: rename *LAN NOC Agent* to Z9: the app folder, its question to the user, the lists in the system settings, and the steps in the Remote Desktop guide. Installed Macs need a move from the old folder. macOS may then ask for *Screen Recording* and *Accessibility* again on every Mac, so do it once, best together with a signed agent.
- **Token of the Remote Desktop helper**: on Windows and on a Mac the helper gets the agent's token on its command line. On a Mac it runs as the signed-in user, who may not read the agent's config. Give it a token that is valid for the one session only.
- **Support requests need the agent's token**: the route behind the tray icon's *Request Remote Support* (`/api/v56/rmm-agent/support-request`) has no authentication, so anyone who can reach the server can raise a support alert on an endpoint they name by agent id or host name. It cannot run anything, and it is limited to 5 in 10 minutes for an endpoint and 40 for all, so somebody could use up the 40. The tray runs as the signed-in user, who may not read the agent's token: let the agent's service send the request.
- **The same computer enrolled twice**: enrolling an endpoint again gives a second entry, and the old one stays offline in the list with its history, notes and customer. Offer to join the two. Not by itself: an enrollment token would then be enough to take over another endpoint's entry.
- **A trained model for the NetBrain sidecar**: `netbrain/netbrain_sidecar.py` answers with fixed rules. It needs a small model for device types that can run on an NPU (RKNN-Lite, ONNX Runtime). Once the model exists, it will be tried on a real NPU in a cluster, after the audit.
- **TrueNAS hosts in the RMM list**: show a TrueNAS SCALE host as an entry of its own with a *TrueNAS* tag, like a network probe has its tag, without installing an agent. Its card shows the load and the pools, the apps, and a site and notes that can be written there. *Exists*: Z9 reads pools, apps and system information over the TrueNAS API with the key from Settings (the map device, Stats → TrueNAS SCALE Apps, and the pool cards), and probes have a page with a site and notes in RMM. *To do*: the entry and its card, more than one TrueNAS host, and first checking what else the API offers for it, such as disk health, alerts, snapshots and replication.
- **Open pages that follow the map**: a page loads the map when it opens. What the server changes later (its own scans, site agents, network probes) shows only after loading the page again, and saving from an old page puts the old state back. *Exists*: with Business Mode's database, a map saved by someone else reloads the page, and a save over a newer map is refused. *To do*: the same without the database, and take over new devices without losing unsaved changes.
- **Network probe built into the server agent**: Deep Control had a switch for it and the install page promised it, but no agent ever scanned anything. The switch and the promise are gone. Build it for real: the agent scans the networks it is on at the interval you choose, and what it finds appears under its site like the finds of a network probe. Bring the switch and the text on the install page back once it works. `/api/v59/agent-probe/*` already stores the switch and the hosts.
- **USB guard on macOS, and turning all ports off for good**: macOS is refused today. On Linux *Disable ALL* affects only devices plugged in later and ends at a restart. No agent reports USB events yet.
- **Patch rings that patch**: *exists*: rollouts with a pilot and a production group, a waiting time, and *Promote* and *Halt*. They only change a status: no update is sent, and nothing checks the pilot group. The tab says so. *To do*: send the updates to the pilot group, judge it from the results of the commands and the state of the endpoints, and only then send them to production, with an alert when a rollout stops. Then put "Canary Patch Rings" back into the feature list at the top of the README; it was taken out in 5.30.0 because the rings do not patch anything yet.
- **A page for configuration rules**: *exists*: rules for saved switch and router configurations (lines that must or must not be there), checked daily, with the result in the compliance log. *To do*: a page to edit the rules, set a baseline and see the findings, the real device type instead of *switch* for every backup, and an alert.
- **Policy folders that set more than services**: *exists*: folders with inheritance, given to a customer or by an auto-assignment rule. Only the watched and ignored services are used. *To do*: use the alert thresholds, patch schedule and tray name too, and assign a single endpoint from its page.
- **Choose where a ComStore item goes**: *Queue* sends it to every online endpoint that can take it. Let the user pick endpoints, a group or a customer. Software policies (install and keep up to date by policy folder) can only be saved through the API, and nothing uses them.
- **Encrypt secret custom fields**: a custom field of the type *Secret* is hidden in the console but stored as plain text in the data folder.
- **Choose what Step-Up asks for**: *exists*: remote sessions, scripts and other risky actions always ask, and the Admin PIN, SSO and passkeys all count. The switches for choosing were removed because nothing read them. *To do*: choose which actions ask and which ways count, without a way to lock yourself out.
- **Packet storms from the switches**: *exists*: a storm is noticed when something sends switch counters to `/api/v60/packet-storm/evaluate`, and approving an isolation is only logged. *To do*: read the counters over SNMP, and shut the port after the approval.
- **Port exposure on a schedule**: *exists*: a check started by hand from *Ask / Wiki / Storm*. *To do*: run it by itself and send an alert when a new port is open.
- **CVE list that stays up to date**: *exists*: a built-in list of 17 well-known vulnerabilities, checked by hand against the CVE registry. *To do*: fetch a public feed on a schedule, match far more programs, and use the security data of the Linux distributions, since a package version alone does not show whether the fix is in.
- **Firewall matrix from the firewall**: *exists*: a matrix of your own notes on which VLAN may reach which. *To do*: read the rules from OPNsense, pfSense, UniFi and MikroTik, and compare them with the notes.
- **Try shutdown sequences on real devices**: *exists*: sequences over SSH, by hand or when a NUT UPS runs low, tested only with made-up hosts. *To do*: try them with a real UPS and hosts, and let the user edit a saved sequence, its commands and waits on the page.
- **Ticket desk page**: *exists*: tickets with priority, SLA and customer (`/api/v57/tickets`), created from the phone page. *To do*: the desktop UI has no page that lists them, so a ticket found with *Search All* opens its endpoint or customer instead.
- **Billing for backups**: MSP billing counts servers, workstations, network gear and MDM devices. Nothing tells Z9 which endpoints are backed up, so the *Backup* column was always 0 and was removed. Bring it back once the backup state of an endpoint is known.
- **Network gear per customer**: *exists*: routers, switches, access points and modems on the map are billed under *No customer*. *To do*: let a map device belong to a customer, and bill it there.
- **Bills for past months**: *exists*: the bill shows the seats as they are now. *To do*: save the seats at the end of each month, so an earlier bill can be shown again.
- **Runbook secrets**: *exists*: a runbook can hold a secret. *To do*: it is stored unencrypted and cannot be shown again in the page. Encrypt it, and show it after a Step-Up.
- **MDM connectors**: *exists*: Microsoft Intune and Workspace ONE are read every six hours and listed on their card, tested only against made-up answers. *To do*: try both for real, link the devices to endpoints and customers, and bill them per customer.
- **Microsoft 365 and EDR connectors**: *exists*: the MSP Hub tab saves the settings, and says that nothing uses them. *To do*: read users, licences and alerts from Microsoft 365 and the EDR service, or take the tab out.
- **HTTP port shared on Windows**: the main web server lets a second program use its port on Windows without an error. The HTTPS listener no longer does; check and change the main one too.
- **SLA target of a contract**: *exists*: a target per customer is saved on the MSP dashboard. *To do*: nothing compares it yet; show the measured uptime of the customer next to it, and warn when it falls below.
- **Customer portal page**: *exists*: `/api/v60/portal/*` without a page of its own, next to the older `/api/v56/portal/*`. *To do*: merge the two, and translate what it answers.
- **Fix more with golden templates**: *exists*: *Fix now* blocks USB storage and installs updates. *To do*: start a service that must run, switch on disk encryption (with the recovery key stored first), and check on a schedule with an alert.

## Hardware page

- **The remaining device cards into the Network devices list**: *exists*: one list for routers, gateways, firewalls, Sagemcom, RouterOS, SwOS and Aruba switches (`modules/integrations/lannoc_network_devices.py`). *To do*: Nokia, Zyxel Nebula, the local Zyxel card and Aruba Central, which still have their own cards on the Hardware page, and then remove the hidden ASUS, firewall and fiber cards from `network-map.html`.
- **UniFi consoles with several sites**: *exists*: clients, neighbours and nearby Wi-Fi of a console, with an API key or a local admin (`modules/integrations/lannoc_unifi.py`). *To do*: only the site named `default` is read; let the user choose others.
- **Neighbours of MikroTik switches with SwOS**: *exists*: *LLDP / CDP Discovery* asks switches over SNMP. *To do*: SwOS offers no neighbour table over SNMP; many models only speak MikroTik's own discovery protocol (MNDP, UDP 5678). Listen for it and offer the found links in the same way.
- **Clients of a Sagemcom and of the status-only gateways on the map**: *exists*: the modem's signal and channels, and the status of Google Wifi, Deco, OpenWrt, pfSense and others. *To do*: read their connected clients, brand by brand, where the device offers them.

## Packaging

- **Transition RMM agent release binaries to `z9-agent-*`**: *exists*: `fetch_github_agent_release()` in `modules/rmm/lannoc_rmm_agent.py`, the 1-line installers, and `.github/workflows/rust-agent-release.yml` look only for `lannoc-agent-*` assets and `lannoc-agent-SHA256SUMS.txt`. *To do*: teach the updater and installers to accept both `z9-agent-*` / `z9-agent-SHA256SUMS.txt` and `lannoc-agent-*` / `lannoc-agent-SHA256SUMS.txt` (preferring `z9-agent-*` when present), then switch the release workflow to publish `z9-agent-*` executables without breaking existing agents.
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
