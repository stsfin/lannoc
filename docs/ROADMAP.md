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
- **SFTP backup: check the server's key**: *exists*: the offsite backup can send its ZIP over SFTP, but it does not check who answers. *To do*: show the key on the first run, save it, and refuse another one.
- **One Google Drive backup**: *exists*: two, *TrueNAS & Google Drive Backups* and the older Drive backup, each with its own settings. *To do*: make them one.
- **VPN mesh as a map layer** [32.2]: *exists*: the Remote Edge ring on the map (WireGuard / Tailscale / WARP / ZeroTier clients with handshake freshness), and the VPN overlay and VPN Mesh cards ([manual](manual/vpn.md)). *To do*: a toggleable map layer that draws the tunnels between sites, with peer latency and handshake age, including IPsec.
- **Federation master wallboard with sign-in jump** [32.8]: *exists*: multi-site federation (remote sites added and polled). *To do*: one wallboard that combines all linked Z9 Control Center servers, and a single sign-on jump into any of them.
- **Floor plan walls**: *exists*: walls and their signal loss can be saved through the API. *To do*: drawing them on the floor plan.
- **Mark a device as "mobile" (it can leave the premises)**: a switch on the device for laptops, phones and tablets that people take with them. It has nothing to do with the device type "mobile phone": any device can be marked.
  - A marked device that drops off the Wi-Fi or the network counts as *away*, not as a fault: no offline alarm (alert routing, push, flows, self-healing), no incident in the log, and it doesn't lower the health score or the uptime figures.
  - The map, the device card and the lists show it as "away" with the time it was last seen, and the switch can be set for several devices at once.
  - Suggest the mark for devices that come and go often, but never set it without asking.
  - An endpoint with the RMM agent that is away but still checks in over the internet stays online in RMM.
- **Ask My Network in other languages**: *exists*: it looks for English keywords. *To do*: understand questions in the language of the page.

## core: platform

- **Full dual-stack IPv6** [31.9]: IPv6 is supported only in parts today; audit what exists first. Then: listen on `::` as well, NDP neighbour discovery and IPv6 ping, IPv6 SNMP / TCP / HTTP / TLS probes, `[IPv6]:port` handling everywhere (URLs, reverse proxies, WebAuthn, isolation firewall rules with `ip6tables` and the Windows IPv6 firewall), IPv6 check-in for the Rust and Python agents, and IPv6 hosts and prefixes on the map and in IPAM.
- **"Ask Z9" command bar** [32.3]: *exists*: the Ctrl+K command palette, the "Ask My Network" plain-language device filter, and the local AI Copilot. Check what those already cover before starting. Planned, in three tiers, each working with a local or OpenAI-compatible model and falling back to keyword filters without one:
  - *Tier 1, read-only questions*: turn plain questions ("Windows servers under 15 % disk or waiting for a reboot", "endpoints without BitLocker") into filters on live map and RMM data.
  - *Tier 2, read-only summaries*: combine stopped services, event log errors, pending patches and audit diffs into a short troubleshooting summary.
  - *Tier 3, previewed actions*: suggest only allow-listed actions (restart a service, add a maintenance window, isolate a host, open a ticket) as a preview card the user confirms, behind RBAC and step-up auth. Never runs destructive actions by itself, and never sends AI-written scripts without a person reviewing them.
- **API reference page in the manual**: a page under `docs/manual/` listing every `/api/...` route with its method, what it does, who may call it (sign-in, Admin PIN, Business Mode permission, or its own token such as webhooks and probes) and the module that owns it. Generate the list from each module's `ROUTES` (see [MODULE-SPLIT-PLAN.md](MODULE-SPLIT-PLAN.md)) plus a short description per route, and add a test that fails when a route has no description. Start once Step 4 of the split is done, so the paths stop moving.
- **Each module brings its own help (?)**: the context-aware help is one central table today. Split it so that every module registers its own topic (planned in [MODULE-SPLIT-PLAN.md](MODULE-SPLIT-PLAN.md)). Topics to write then:
  - *Private CA*: the cloud backup does not include the root key, so copy `private_ca/root.key.pem` from the data folder to a safe place yourself. Without it a restored server has no CA, and a new root has to be installed on every computer. Also: revoking a certificate only marks it in the list, and devices accept it until it expires. Update both notes once the revocation list and the root key backup (under *security*) exist.
- **A page for saved boards**: *exists*: boards with a name and the order of their widgets (Settings → Appearance). *To do*: a page that shows a board with live widgets, one of them as the start page, and a link for sharing one read-only.
- **Two servers kept in step**: *exists*: agents try the standby servers in turn, and a copy of the map, endpoints, tickets and golden templates can be taken on one server and loaded on the other by hand. *To do*: do it on a schedule over HTTPS, encrypted because the copy holds the command keys, and show on both servers how old the last copy is.

## iot: energy and smart-home hubs

- **Power cost per server and rack** [32.4]: *exists*: the electricity spot-price tracker (spot-hinta.fi) next to the rack power calculator, and power readings from iLO. *To do*: combine UPS/NUT, smart-plug and iDRAC/iLO watts with the spot price into €/month per server and per rack.
- **Homey "remove from map" like the other hubs**: `/api/homey/clear-nodes` always bumps the map version and saves the map, even when nothing was removed, and answers `removed` where DIRIGERA, Hue and Home Assistant answer `removedCount`. Bump and save only when something was removed, and answer `removedCount` (the Homey card reads the old key, so change both together).
- **Baseline drift alert on every hub sync**: only the DIRIGERA sync checks the golden baseline and raises the drift alert. Hue, Homey and Home Assistant syncs change the map too but never check it; give all four the same check.
- **5 GHz in the Wi-Fi channel chart** (small bug): *exists*: the *Wi-Fi Channel Congestion Radar* card on the Stats tab scans both bands, names the best channel of each and lists the networks, and the server already works out the load of every 5 GHz channel. *To do*: the bars only show 2.4 GHz; add a switch between 2.4 and 5 GHz above them, which also picks the networks in the list.

## automation: flows and approvals

- **Approve / Deny from the phone notification** [32.6]: *exists*: alerts on `/mobile`, and browser notifications while a Z9 page is open. Needs *Real push notifications* below first. *To do*: **Approve** and **Deny** buttons in the notification itself for step-up requests and flow approval gates.
- **Real push notifications**: alerts on the phone when Z9 is closed. Browser alerts work only while a Z9 page is open: `sw.js` has a receiver for push messages, but the server does not send any. Needs a key pair for the server (VAPID), saved subscriptions per user and device, encrypted messages (RFC 8291) without outside packages, and HTTPS on the phone.
- **Own security groups in Business Mode**: groups can only be chosen today. A page for making and editing them with their permissions; `/api/v34/business/groups` exists already, but no page uses it.
- **AI Build and the AI helpers on bigger models**: tested only with a 9b model on a small GPU (see [the flow schedules manual page](manual/flow-schedules-and-ai-build.md)). With a larger GPU: rerun the AI Build prompts (times, weekdays, monthly, intervals) and the language checks against bigger models, and see how often the answer is not valid JSON; try Ollama's JSON output mode (`format: "json"`) for AI Build; make the fixed wait limits (12–35 seconds) follow the model or a setting; and let "Ask My Network" use the model to read the question, not only to summarize keyword matches (see "Ask Z9" under core).
- **Git-backed library of flows and rules** [32.5]: subscribe to a public or private Git repository of flows, ComStore components and compliance rules, and keep them in sync.
- **Quarantine that really blocks**: *exists*: a list of devices, which a flow can add to. *To do*: block the device on the router, the switch port or the Wi-Fi, with a preview, a confirmation and a way back, and only call it blocked after checking.
- **Client networks that really switch**: *exists*: a list of networks with their IT Glue IDs. *To do*: a map, devices and settings of its own for each.
- **SSH host keys**: *exists*: flows, the console and shutdown sequences sign in with a key from the vault. *To do*: they accept any host key; remember it at the first connection and refuse when it changes.
- **Flow blocks in every language**: *exists*: the names of the blocks and most settings are translated. *To do*: the names of some settings and the result texts of the blocks are in English.
- **Off-hours power schedules that really switch**: *exists*: the savings calculator with devices, days and times. *To do*: shut the devices down and wake them by the schedule, with a preview, a confirmation when it is switched on, and exceptions for devices in use. Until then a flow with a schedule trigger does it.
- **Proxmox in Settings**: *exists*: the flow block that starts and stops a VM or container. *To do*: it needs the host and an API token, and no settings card asks for them, so the block can't work yet.
- **Alerts over the Mobile Push card**: *exists*: ntfy and Gotify settings with a test message. *To do*: nothing else is sent there; alerts use Alert Routing. Make it one setting, or remove the card.
- **One alert for an outage, not twenty**: *exists*: the card *Outage Cause & Flapping Devices* shows which offline device is the cause, what is cut off behind it, and what keeps going up and down. *To do*: hold back the alerts of the devices behind it and name them in the alert of the cause, send one alert for a flapping device, and pass an alert on when nobody takes it. Never hold one back without showing it.
- **What idle machines cost**: *exists*: a list of idle and switched-off Proxmox machines and idle servers. *To do*: an amount per month, from prices entered per host or from measured power, never from a fixed guess.

## integrations: documentation systems

- **Send devices to NetBox, Snipe-IT and Atlassian JSM Assets**: *exists*: comparisons that list what is missing on which side. *To do*: create and update the chosen devices there, with a preview and one confirmation, and never overwrite a field someone changed there.
- **Reports in your own language**: the executive report, the post-mortems and the notes on helpdesk tickets are always in English. Write them in the language of the user or of the customer.

## security: detection and hardening

- **CIS benchmark and NIS2 hardening score** [31.3]: run CIS Level 1 checks per endpoint (firewall, SMBv1, RDP NLA, BitLocker, UAC, SSH root login, unattended upgrades) with a **Fix all safe items** button.
- **DNS and C2 threat-feed radar** [31.6]: match endpoint DNS queries and open connections against Abuse.ch feeds (Feodo Tracker, MalwareBazaar) to catch infected hosts early.
- **Look inside packet captures in the browser** [31.7]: *exists*: captures of up to a minute with `tcpdump` / `pktmon` on an endpoint; the file stays there and is fetched with the file manager. Not tried on real endpoints yet. *To do*: show the HTTP, DNS and TLS handshakes of a capture in the browser, without downloading it.
- **Private CA: revocation and root key backup**: revoking a certificate only marks it in the list. Publish a revocation list that devices can check. The root key (`private_ca/root.key.pem`) is not in the cloud backup, so a restored server has no CA; offer an encrypted export and import of it.
- **Only trust verified SSO email addresses**: Z9 does not check whether the SSO provider has verified a user's email address (the `email_verified` claim), and administrator rights can depend on that address. Refuse an address the provider marks as unverified, and say so on the sign-in page.
- **Use each 2FA code only once**: a 2FA code can be used again for about 90 seconds, for as long as it is valid. Remember the last code period used per account and refuse it a second time.
- **Ask for a code before turning off 2FA**: a signed-in user can turn off their own 2FA without a code, so an unlocked browser is enough. Ask for a current 2FA code first.
- **Watch for unknown DHCP servers**: the check exists and can raise an alert, but nothing tells it which DHCP servers answer on the network, so it never finds one. Listen for DHCP offers, or ask for them on a schedule.
- **Blocklist check on a schedule**: *alert when listed* is saved, but the check runs only by hand and sends no alert.
- **Encrypt FileVault recovery keys**: they are stored as plain text in the data folder, and no agent sends them yet; they only arrive through the API.
- **Decoy ports on servers and probes**: *exists*: the canary ports on the Z9 server itself, and a route for hits that other tools report. *To do*: let an agent or a probe open decoy ports, with a warning about ports in use, and report who knocked.

## rmm: remote support

- **Status pages and helpdesk settings on the page**: *exists*: customer status pages and the helpdesk webhook work through the API. *To do*: a form for both, a password box that does not put the password in the address, and the public page in the visitor's language.
- **Ad-hoc support with a 6-digit PIN at `/sos`** [31.5]: the user opens `/sos`, gets a 6-digit PIN and a one-time session program that needs no install and deletes itself when the session ends.
- **A second technician joins a session** [31.8]: let another technician join an active remote desktop or web terminal session, read-only or with shared control.
- **Support requests need the agent's token**: the route behind the tray icon's *Request Remote Support* (`/api/v56/rmm-agent/support-request`) has no authentication, so anyone who can reach the server can raise a support alert on any endpoint they name by agent id or host name. It can be used to spam alerts, but it cannot run anything. The fix needs the agent to send its token with the request, which means an agent update.
- **A trained model for the NetBrain sidecar**: `netbrain/netbrain_sidecar.py` answers with fixed rules. It needs a small model for device types that can run on an NPU (RKNN-Lite, ONNX Runtime).
- **TrueNAS hosts in the RMM list**: show a TrueNAS SCALE host as an entry of its own with a *TrueNAS* tag, like a network probe has its tag, without installing an agent. Its card shows the load and the pools, the apps, and a site and notes that can be written there. *Exists*: Z9 reads pools, apps and system information over the TrueNAS API with the key from Settings (the map device, Stats → TrueNAS SCALE Apps, and the pool cards), and probes have a page with a site and notes in RMM. *To do*: the entry and its card, more than one TrueNAS host, and first checking what else the API offers for it, such as disk health, alerts, snapshots and replication.
- **Close the event live stream after each batch**: `/api/v56/rmm-agent/events?stream=1` keeps the connection open after it has sent its batch of events. Nothing in the UI uses it (the console uses the plain JSON search), but a client reading it waits until its own timeout.
- **Real sender address in the webhook log**: the log of flow webhooks takes the sender's address from the `X-Forwarded-For` header, which the caller can set to anything, so the logged address can be faked. It is not used for access. Trust the header only when the request comes from a known reverse proxy, else log the address of the connection.
- **Length limit for events from outside**: `/api/v1/webhook/event` stores `title`, `detail`, `kind` and `nodeId` at any length in the history. It needs admin rights or an API key. Cut each text to a sensible length.
- **Probe mode of the agent**: the switch in Deep Control is saved, but no agent reads it, so nothing is scanned. Build it into the agents, or take the switch out. Its guide is in English only.
- **USB guard on macOS, and lasting on Linux**: macOS is refused today. On Linux the 30-minute access does not end if the endpoint restarts in the meantime, and *Disable ALL* affects only devices plugged in later and ends at a restart. No agent reports USB events yet.
- **Patch rings that patch**: *exists*: rollouts with a pilot and a production group, a waiting time, and *Promote* and *Halt*. They only change a status: no update is sent, and nothing checks the pilot group. The tab says so. *To do*: send the updates to the pilot group, judge it from the results of the commands and the state of the endpoints, and only then send them to production, with an alert when a rollout stops.
- **A page for configuration rules**: *exists*: rules for saved switch and router configurations (lines that must or must not be there), checked daily, with the result in the compliance log. *To do*: a page to edit the rules, set a baseline and see the findings, the real device type instead of *switch* for every backup, and an alert.
- **Policy folders that set more than services**: *exists*: folders with inheritance, given to a customer or by an auto-assignment rule. Only the watched and ignored services are used. *To do*: use the alert thresholds, patch schedule and tray name too, and assign a single endpoint from its page.
- **Choose where a ComStore item goes**: *Queue* sends it to every online endpoint that can take it. Let the user pick endpoints, a group or a customer. Software policies (install and keep up to date by policy folder) can only be saved through the API, and nothing uses them.
- **Encrypt secret custom fields**: a custom field of the type *Secret* is hidden in the console but stored as plain text in the data folder.
- **CVE list that stays up to date**: *exists*: a built-in list of 17 well-known vulnerabilities, checked by hand against the CVE registry. *To do*: fetch a public feed on a schedule, match far more programs, and use the security data of the Linux distributions, since a package version alone does not show whether the fix is in.
- **Firewall matrix from the firewall**: *exists*: a matrix of your own notes on which VLAN may reach which. *To do*: read the rules from OPNsense, pfSense, UniFi and MikroTik, and compare them with the notes.
- **Try shutdown sequences on real devices**: *exists*: sequences over SSH, by hand or when a NUT UPS runs low, tested only with made-up hosts. *To do*: try them with a real UPS and hosts, and let the user edit a saved sequence, its commands and waits on the page.
- **Ticket desk page**: *exists*: tickets with priority, SLA and customer (`/api/v57/tickets`), created from the phone page. *To do*: the desktop UI has no page that lists them, so a ticket found with *Search All* opens its endpoint or customer instead.
- **Billing for backups**: MSP billing counts servers, workstations, network gear and MDM devices. Nothing tells Z9 which endpoints are backed up, so the *Backup* column was always 0 and was removed. Bring it back once the backup state of an endpoint is known.
- **Runbook secrets**: *exists*: a runbook can hold a secret. *To do*: it is stored unencrypted and cannot be shown again in the page. Encrypt it, and show it after a Step-Up.
- **MDM connectors**: *exists*: *Sync Now* for Microsoft Intune and Workspace ONE, tested only against made-up answers. *To do*: sync on a schedule, sign in to Workspace ONE with OAuth (it takes a pasted token, which expires), and ask for the token again when the server address changes.
- **Customer portal page**: *exists*: `/api/v60/portal/*` without a page of its own, next to the older `/api/v56/portal/*`. *To do*: merge the two.
- **Fix more with golden templates**: *exists*: *Fix now* blocks USB storage and installs updates. *To do*: start a service that must run, switch on disk encryption (with the recovery key stored first), and check on a schedule with an alert.

## Hardware page

- **The remaining device cards into the Network devices list**: *exists*: one list for routers, gateways, firewalls, Sagemcom, RouterOS, SwOS and Aruba switches (`modules/integrations/lannoc_network_devices.py`). *To do*: Nokia, Zyxel Nebula, the local Zyxel card and Aruba Central, which still have their own cards on the Hardware page, and then remove the old hidden cards from `network-map.html`.
- **Clients of a Sagemcom and of the status-only gateways on the map**: *exists*: the modem's signal and channels, and the status of Google Wifi, Deco, OpenWrt, pfSense and others. *To do*: read their connected clients, brand by brand, where the device offers them.

## Packaging

- **Transition RMM agent release binaries to `z9-agent-*`**: *exists*: `fetch_github_agent_release()` in `modules/rmm/lannoc_rmm_agent.py`, the 1-line installers, and `.github/workflows/rust-agent-release.yml` look only for `lannoc-agent-*` assets and `lannoc-agent-SHA256SUMS.txt`. *To do*: teach the updater and installers to accept both `z9-agent-*` / `z9-agent-SHA256SUMS.txt` and `lannoc-agent-*` / `lannoc-agent-SHA256SUMS.txt` (preferring `z9-agent-*` when present), then switch the release workflow to publish `z9-agent-*` executables without breaking existing agents.
- **Signed Windows and macOS agent builds** [deferred]: *exists*: the Windows server installer workflow signs the installer and `LAN-NOC.exe` with `signtool` when a certificate is set in the repository secrets; the agent builds are not signed. *To do*: buy an Authenticode certificate, sign the Windows agent with it, and sign and notarise macOS agent builds with a Developer ID (`notarytool`), so SmartScreen stops warning and macOS keeps privacy permissions across updates. Waits on buying the certificates.

## Removed from the old list

- **Hardware warranty lookup from serials** [32.7] was already built as the Hardware Warranty & Lifecycle Tracker (Dell / HP / Lenovo lookup and manual entry, in `rmm/lannoc_hardware_warranty.py`).
