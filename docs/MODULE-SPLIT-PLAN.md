# Z9 Control Center — Module Split Plan

How we turn the grab-bag files into feature blocks that line up with the module switches, so a switched-off module is really off and its code is never loaded. The rules every step follows are in [MODULE-LAYOUT.md](MODULE-LAYOUT.md), section 5. This file is the order of work.

Written 2026-12-21. Numbers are from that day; re-measure before starting a step.

---

## Progress

| Step | Status |
|---|---|
| 0 Safety net | Done: `tests/test_inventory.py` (976 routes in `tests/route_inventory.txt`, page assets, every project import). |
| 1 Router + pilots | Done: `modules/core/lannoc_router.py`; DNS Zones (11 routes, switch `dns_zones`) and Guest Wi-Fi (7 routes, always on) moved. |
| 2 Merge duplicates | Done. Config backup done (`modules/automation/lannoc_config_backup.py`, 10 routes on router). Speedtest done (`modules/automation/lannoc_wan_speedtest.py`, 9 routes on router; one-time move of `isp-speed.json` and `v42SpeedHistory`). NetFlow done (`modules/map/lannoc_netflow.py`, 9 routes on router). Docker socket helper done (`lannoc_common`). Maintenance windows done (NOC card, RMM calendar, Ops Advisor card and RMM agent windows in one store, `modules/rmm/lannoc_maintenance.py`). VPN done (key store on `vpnMesh`, one peer lookup in `modules/integrations/lannoc_vpn_peers.py`). Incident timeline done (runbook card incidents moved into `incidents.json`). Time travel done (`modules/map/lannoc_time_travel.py`, one diff over snapshots, Git backup commits and the live map, 4 routes on router). |
| 3 Split grab bags | **Done (9/9).** All 9 Python grab bags split into 55 dedicated feature modules (<1,000 lines each) with full compatibility re-exports. |
| 4 Empty `serve_map.py` | **Moved, audit next** (Batches 36–39 shipped in v5.26.0). Every `/api/...` route lives on `ROUTER`: **167 feature modules / 953 routes** (882 moved in Step 4 Batches 1–39), and the second if-chain, `modules/rmm/lannoc_rmm_routes.py`, is deleted. `serve_map.py` is 6,660 lines; the only exact `if path == "/api/..."` check left is a permission gate (`map:write` for saving the map). |
| 5–6 | Not started. |

**Module switches on routes.** A `ROUTES` entry may name its switch, but the router only enforces the switches listed in `ENFORCED_MODULE_SWITCHES` in `serve_map.py` (today `dns_zones`). Add a switch there only when every card and panel that calls its routes hides with it: on `home_lite`, enforcing all switches refused seven cards that stay on screen (cable book, IPv6, PoE planner, shutdown sequences, post-mortems, war room, enterprise overview).

**Broken imports found by step 0.** Fixed: `resolve_secret` (secret references now resolve through `lannoc_automation.resolve_secret`), `add_change_request` (switch-port actions reach the change log) and `query_ollama_copilot` (post-mortems use `chat_ai_copilot`). Still open, listed in `KNOWN_BROKEN_IMPORTS` in `tests/test_inventory.py`:
- `run_remote_console` from `lannoc_automation` (`lannoc_visibility.py`): never defined, so the shutdown sequencer's SSH steps always fail. The NOC config backup already runs commands over SSH (`backup_device_config`), so a fix can reuse that code.

## 1. Where we are

**The server is one file.** `serve_map.py` is 16,270 lines. `do_GET` and `do_POST` together are about 10,000 of them, with 820 `if path == …` checks. Only one sub-router exists (`handle_v59_v60_get/post` in `modules/rmm/lannoc_rmm_routes.py`). Every feature's routes live in this one chain, so no feature can be switched off on the server side.

**The big modules are sorted by release, not by feature.** Their sections are headed "v2.3.0 Extended Features", "Phase 19.2 to 19.8", "v4.0 …", each holding unrelated things (syslog, rack power, DNS explorer and EOL tracking in one section).

| File | Lines | Holds |
|---|---|---|
| `modules/rmm/lannoc_rmm_agent.py` | 7,410 | RMM server core (agents, jobs, groups, permissions) |
| `modules/rmm/lannoc_rmm_features.py` | 3,931 | ~35 features: file browser, registry editor, app catalog, USB guard, FileVault escrow, DNSBL, rogue DHCP, SNMP traps, NetFlow, VLAN audit, portal, SSO/passkeys, warranty, runbooks, floorplan, push, Intune… |
| `modules/rmm/lannoc_msp.py` | 3,823 | Branding, ticketing integrations, IT Glue, probe hub, plugin SDK, war room, edge ring, PSA webhooks, config backup, status pages, AI correlator, HA failover, reports, omni-search, billing, power scheduler, offline updater… |
| `modules/automation/lannoc_automation.py` | 3,298 | Flow builder (mostly one feature, fine to keep large for now) |
| `modules/map/lannoc_visibility.py` | 3,221 | ~30 features: TLS watchtower, rogue DHCP, speedtest, Docker ports, time travel, chaos sim, compliance pack, DNSBL, config drift, reverse-proxy map, shutdown sequencer, endpoint watchdog, patch panel, Ollama copilot, firewall matrix, canary ports, CVE radar, federation, cameras, SMART, IPv6, ITIL log, PoE planner… |
| `modules/core/lannoc_core_features.py` | 2,632 | ~25 features: vendor polling, syslog, cable tracer, DHCP/DNS explorer, config backups, EOL, Docker/K8s, rack designer, WoL groups, iPerf, expiry calendar, VPN overlay, ISP SLA, VLAN audit, NetFlow, update checker, health score, change history, migration bundle, AdGuard/Pi-hole, incident timeline, TrueNAS… |
| `modules/automation/lannoc_ops_features.py` | 2,333 | AWS/Cloudflare, public IP monitor, smart plugs, Tailscale mesh, OIDC helper, TOTP, Docker/Proxmox actions, site agent receiver, alert routing, LLDP, status page, config diff, BGP overlay, health advisor, CIDR planner, maintenance windows, asset register, self-healing rules… |
| `modules/automation/lannoc_ops.py` | 2,291 | Image store, WAN latency monitor and shared helpers (auth already moved to `core/lannoc_auth.py`) |
| `modules/map/lannoc_telemetry.py` | 2,068 | NetFlow, switch port control, rack sensors, ISP evidence pack, PSU planner, cloud backup, multi-WAN, replay clips, demo builder, packet capture, private CA, app patching, traceroute, speedtest, IPAM |
| `modules/map/lannoc_services.py` | 1,444 | Backups, history store, alert dispatcher, MAC lookup |
| `modules/map/lannoc_guest_wifi.py` | 1,390 | Guest Wi-Fi (one feature, fine) |
| `modules/core/lannoc_tls.py` | 1,195 | TLS (one feature, fine) |
| `modules/automation/lannoc_noc_features.py` | 1,017 | Port scanner, latency history, rogue MAC, SNMP counters, Slack/Pushover, maintenance windows, UPS-MIB, Proxmox, config backups, saved views |

**The same feature is often built more than once.** Matching on function names finds these overlaps (to be confirmed by reading, step 2):

| Feature | Found in |
|---|---|
| NetFlow / top talkers | `security/lannoc_net_audit` (v25), `map/lannoc_netflow_switch` (v52), `security/lannoc_net_sensors` (v59). **Merged** into `map/lannoc_netflow.py`: one collector, three views, flows saved to `netflow_talkers.json`, 9 routes on router. |
| Speedtest | `automation/lannoc_wan_speedtest` (canonical), `automation/lannoc_ops` (`/api/isp-speedtest` + Speedtest Tracker), `map/lannoc_visibility` (`/api/v42/speedtest`). **Merged.** Not a duplicate: `map/lannoc_telemetry` (`v52_isp_sla.json` is ISP outage evidence / Multi-WAN probes / traceroute). |
| Config backup | `noc_features` + `core_features` (scheduler), `ops_features` (v39 panel), `msp` (v57 API). **Merged.** Not duplicates after all: `visibility` config drift (watches device details on the map), `rmm_features` golden templates and `rmm_fleet` admin drift (RMM agents). |
| Maintenance windows | `automation/lannoc_incidents` (NOC card, `/api/noc/maintenance`) and `rmm/lannoc_maintenance` (v56 calendar) shared `maintenance_windows.json` in two formats. **Merged** onto the v56 format in `rmm/lannoc_maintenance.py`: device scope (IP / ID / CIDR) and local-time windows added, old NOC rows converted on first read, both cards edit the same windows. The Ops Advisor's windows (`v40Maintenance` in settings, new **name** scope) and the RMM agent's weekly windows (RMM state) moved in too, once at startup; automation flows, config drift, status pages and the agent schedule read the one store. |
| Time travel / topology diff | `security/lannoc_watchtower_arp` (v42, Git backup commits vs live) and `rmm/lannoc_warranty_wiki` (v60, saved snapshots; split up in Batch 36). **Merged** into `map/lannoc_time_travel.py`: both stores kept, one diff engine, one picker over live map, snapshots and Git commits; both entry points render the same view. |
| VPN overlay (WireGuard / Tailscale) | `security/lannoc_net_audit` (overlay card) and `integrations/lannoc_mesh_actions` (VPN Mesh) each kept a Tailscale API key. **Merged** onto `vpnMesh` in settings (`lannoc_mesh_actions.vpn_overlay_tailscale_config` / `save_vpn_overlay_config`); the old `vpnOverlay` key moves once at startup, except when VPN Mesh is set up for Headscale/NetBird. Peer discovery is **merged** too: one lookup in `integrations/lannoc_vpn_peers` with one online rule, used by the overlay card, VPN Mesh, the map's VPN sync and the VPN inventory (3 routes on router). |
| Incident timeline | `automation/lannoc_incident_log` (v28 card, `incidents.json`), `security/lannoc_watchtower_arp` (v42 runbook incidents, `v42Incidents` in settings). **Merged**: the runbook card's incidents moved once into `incidents.json` at startup; the card reads and writes the incident log. Not duplicates: `automation/lannoc_incidents` (NOC up/down events, `node_state_events.json`), `map/lannoc_visibility` (v49 post-mortem generator). |
| `_UnixHTTPConnection` (Docker socket) | `integrations/lannoc_containers`, `integrations/lannoc_mesh_actions`. **Merged** into `core/lannoc_common.UnixHTTPConnection`. |

**The UI has the same shape.** `network-map.html` holds about 270 KB of inline JavaScript and 26 KB of inline CSS. The largest scripts are `rmm/lannoc-rmm-console.js` (7,833 lines), `map/lannoc-infra.js` (6,401), `map/lannoc-live.js` (4,682), `automation/lannoc-automation.js` (3,705) and `map/lannoc-pro.js` (2,711). Every script loads on every page view, whatever the module switches say.

---

## 2. Where we are going

- **Server:** each feature is `modules/<area>/lannoc_<feature>.py` with its logic and a `ROUTES` table. A small router in `modules/core/lannoc_router.py` dispatches requests to the feature and, before calling it, checks the feature's module switch and permission. `serve_map.py` shrinks to boot, HTTP plumbing, auth, static files and the router (target: under 3,000 lines).
- **UI:** each feature is `modules/<area>/lannoc-<feature>.js` that registers itself (`LanNocFeatures.register({id, module, mount})`) instead of running at load. A loader fetches a feature's script the first time its tab or card is opened, and never when its switch is off. `FRONTEND_BUNDLE_MANIFEST` becomes the real list the loader reads.
- **One copy of each feature.** Where two implementations exist, the one the UI uses stays and the other goes. Old Python names stay importable through re-exports until nothing uses them.

### The router contract

```python
# modules/security/lannoc_dns_control.py
ROUTES = [
    # method, path (exact) or prefix ending in "/", handler, module switch, permission
    ("GET",  "/api/v87/dns/state",       get_state,   "dns_zones", "admin"),
    ("POST", "/api/v87/dns/zone/save",   save_zone,   "dns_zones", "admin"),
]
def get_state(ctx, qs): ...        # ctx: data_dir, settings, user, send_json(...)
```

```python
# serve_map.py, first thing in do_GET / do_POST:
if ROUTER.dispatch(self, "GET", path, qs):
    return
# ...legacy if-chain for routes not moved yet...
```

The router gives "off means off" (MODULE-LAYOUT 5.3) to every moved route for free. It answers `403 {"error_key": "moduleDisabled"}` and checks the permission, so features stop repeating those checks.

---

## 3. Order of work

Each step is its own commit (or a few), ships on its own, and leaves the app working. Nothing in step N needs step N+1.

### Step 0 — Safety net (first, before any code moves)
- **Route inventory test:** a test lists every method + path the server answers today (parsed from `serve_map.py` and the sub-routers) and fails if a route disappears or changes method. A split may move a route, never lose one.
- **Asset inventory test:** every `<script src>` in `network-map.html` and `mobile.html` exists on disk and is in the static allowlist.
- **Import surface test:** every name `serve_map.py` imports from a module still resolves.
- Size: small. Unblocks everything.

### Step 1 — Router and pilot
- Add `modules/core/lannoc_router.py` (registry, dispatch, switch + permission check) with unit tests: allowed, switched off → 403 `moduleDisabled`, no permission → 403, unknown route → falls through.
- Pilot on **DNS Zones** (`security/lannoc_dns_control.py`): it is already one feature in one file with its own switch. Move its routes out of `serve_map.py` into a `ROUTES` table. Test in both directions (save → read back, import → export) with synthetic zones, as the DNS tests already do.
- Second pilot on something older and messier, e.g. **Guest Wi-Fi** (one file, many routes), to prove the contract fits the old style too.
- Update MODULE-LAYOUT 5.1 to name `ROUTES` as the route pattern.

### Step 2 — Merge the duplicates
For each row of the overlap table: find which implementation the UI and schedulers actually call, compare behaviour, keep one in `modules/<area>/lannoc_<feature>.py`, re-export the old names from the old files, and move its routes to the router. One feature per commit. Suggested order (most copies first): config backup & drift, speedtest, NetFlow, maintenance windows, time travel, incident timeline, VPN overlay, Docker socket helper.

Where two copies behave differently (different storage files, different API shapes), **stop and ask** rather than pick. Merging may need a data migration, and that is a product decision.

### Step 3 — Split the Python grab bags
One grab bag at a time, one feature (or a small group under one switch) per commit, each moving its routes to the router as it goes. Order, smallest risk first:

1. ~~`automation/lannoc_noc_features.py` (1,017 lines, 7 features): practice run.~~ **Done** (8 single-feature modules + 18 routes on router; compatibility shim kept).
2. ~~`map/lannoc_services.py`: four classes, split into `lannoc_backup.py`, `lannoc_history.py`, `lannoc_alerts.py`, `lannoc_mac_lookup.py`.~~ **Done** (4 dedicated modules + slim service prober & compatibility re-exports in `lannoc_services.py`).
3. ~~`automation/lannoc_ops.py`: `lannoc_image_store.py`, `lannoc_wan_latency.py`; the rest is shared helpers → `core/lannoc_common.py` if truly shared.~~ **Done** (`lannoc_image_store.py`, `lannoc_diagnostics.py`, `lannoc_wan_latency.py`, `lannoc_metrics_probes.py`, `lannoc_gdrive_backup.py`, `lannoc_alt_router.py` + shared HTTP/SSL helpers in `core/lannoc_common.py`; `lannoc_ops.py` slimmed from 2,439 → ~760 lines with full re-exports).
4. ~~`core/lannoc_core_features.py`~~ **Done** (9 modules: `lannoc_device_poll`, `lannoc_syslog_traps`, `lannoc_network_tools`, `lannoc_containers`, `lannoc_rack_wol`, `lannoc_net_audit`, `lannoc_health_history`, `lannoc_dns_ha_truenas`, `lannoc_incident_log`; `lannoc_core_features.py` slimmed 2,939 → 525 lines with full re-exports).
5. ~~`automation/lannoc_ops_features.py`~~ **Done** (7 modules: `lannoc_cloud_hybrid`, `lannoc_sso_totp`, `lannoc_mesh_actions`, `lannoc_site_alerts`, `lannoc_ipam_lldp`, `lannoc_status_page`, `lannoc_ops_advisor`; `lannoc_ops_features.py` slimmed 2,642 → 215 lines with full re-exports).
6. ~~`map/lannoc_telemetry.py`~~ **Done** (7 modules: `lannoc_netflow_switch`, `lannoc_rack_env_power`, `lannoc_isp_multiwan`, `lannoc_cloud_backup`, `lannoc_demo_replay`, `lannoc_pcap_ca`, `lannoc_app_patching`; `lannoc_telemetry.py` slimmed 2,277 → 283 lines with full re-exports). `lannoc_pcap_ca` was split again in Batch 38.
7. ~~`map/lannoc_visibility.py`~~ **Done** (7 modules: `lannoc_watchtower_arp`, `lannoc_chaos_compliance`, `lannoc_proxy_watchdog`, `lannoc_canary_cve`, `lannoc_fed_cam_smart`, `lannoc_wifi_presence_spot`, `lannoc_crypto_cmdb`; `lannoc_visibility.py` slimmed 3,665 → 747 lines with full re-exports).
8. ~~`rmm/lannoc_msp.py`~~ **Done** (6 modules: `lannoc_branding_psa`, `lannoc_probe_netbrain`, `lannoc_plugins_warroom`, `lannoc_msp_ops`, `lannoc_ha_reports`, `lannoc_msp_hub`; `lannoc_msp.py` slimmed 4,293 → 230 lines with full re-exports).
9. ~~`rmm/lannoc_rmm_features.py`~~ **Done** (7 modules: `lannoc_rmm_endpoint_tools`, `lannoc_net_sensors`, `lannoc_portal_passkeys`, `lannoc_warranty_wiki`, `lannoc_floorplan_push_mdm`, `lannoc_fleet_intel`, `lannoc_ha_honeypot_ai`; `lannoc_rmm_features.py` slimmed 4,416 → 305 lines with full re-exports). `lannoc_portal_passkeys`, `lannoc_warranty_wiki` and `lannoc_floorplan_push_mdm` were split again, one feature each, in Batch 36. `lannoc_fleet_intel` and `lannoc_ha_honeypot_ai` were in Batch 39.

Where each section goes, by module switch:

| Switch | Features that belong to it (examples from the grab bags) |
|---|---|
| `map` / `devices` | change history, health score, saved views, discovered-devices inbox, annotations, omni-search |
| `rack_ipam` | rack designer, cable/patch-panel book & labels, PoE & PSU planners, IPAM calculator, CIDR/VLAN planner, IPv6 visualizer |
| `services_view` | endpoint watchdog, reverse-proxy map, Docker/K8s discovery, TLS & domain expiry, status pages |
| `stats` | NetFlow, speedtest, latency history, ISP SLA & evidence pack, SNMP counters, syslog & SNMP traps |
| `audit` | compliance pack, firewall & VLAN matrix, port-exposure drift, canary ports, CVE radar, rogue DHCP/ARP, DNSBL |
| `flows` | flow builder, self-healing rules, alert routing, maintenance windows, shutdown sequencer, power scheduler |
| `rmm` / `remote_desktop` / `patching` | file browser, registry editor, app catalog, USB guard, FileVault escrow, packet capture, app patching |
| `ops_radars` | config backup & drift, time travel, chaos simulator, LLDP auto-wiring, traceroute |
| `psa_billing` / `portal` | ticketing, PSA webhooks, IT Glue, billing, customer portal, war room |
| `integrations` | vendor polling, AWS/Cloudflare, Intune/Workspace ONE, AdGuard/Pi-hole, TrueNAS, Proxmox, smart plugs |
| `dns_zones` | DNS zones & ACME |
| always on (`core`) | branding, SSO/OIDC/TOTP/passkeys, push notifications, update checker, migration bundle, HA failover, plugin SDK |

Some features have no fitting switch yet (cameras, SMART disks, Ollama copilot, federation). Keep them in an always-on area for now and list them as candidates for new switches. **Adding a switch is a product decision**: propose, don't add.

### Step 4 — Empty the `serve_map.py` if-chain
After step 3, most routes live in feature `ROUTES`. Move the rest area by area (settings, scans, topology, auth stay in `core`). Done when `do_GET` and `do_POST` are only static files, auth and the router, and the route inventory test still matches step 0.

Completed batches (each verified with the full test suite and the route inventory, committed on `dev`):
- **Batch 1 (`0a8647a`)**: 15 routes.
  - *CVE radar* `/api/v86/cve/*` (report, scan, patch an app) — `modules/security/lannoc_cve_laps.py`. Compares the programs an endpoint reports with a built-in list of vulnerabilities, and updates an app with winget, Homebrew or the package manager of the system.
  - *LAPS* `/api/v86/laps/*` (state, policy, rotate, reveal) — same module. Gives the local administrator of each endpoint its own password, changes it on a schedule and shows it after a confirmation.
  - *TLS radar* (targets, scan) — `modules/security/lannoc_tls_radar.py`. Reads certificates from map devices and from addresses you add, and warns before they expire.
  - *Maintenance windows* `/api/v56/maintenance-windows` (list, active, save, delete) — `modules/rmm/lannoc_maintenance.py`. One-off, weekly and monthly times when alerts stay quiet. It is the one store behind all three maintenance cards.
  - Tests: `test_cert_info`, `test_maintenance_endpoints`, `test_cve_matching`.
- **Batch 2 (`b464dec`)**: 21 routes.
  - *Policy folders* `/api/v56/policies` (list, save, delete, assign) — `modules/rmm/lannoc_policies.py`. Folders of settings that a customer or endpoint inherits. Only the watched and ignored services have an effect so far.
  - *PSA* `/api/v56/psa/*` (summary, custom fields, time, contracts, invoices, alert tickets) — `modules/rmm/lannoc_psa_ext.py`. Billing data, extra fields per endpoint for use in scripts, and one ticket per repeated alert that closes itself.
  - *Module switches* `/api/v56/modules` — `modules/core/lannoc_modules.py`. Turns features on and off, one by one or with a profile. The router asks it before it runs a route.
  - *Patch rings* `/api/v56/rmm-agent/patch-rings/*` (list, save, delete, evaluate, promote, halt) — `modules/rmm/lannoc_patch_rings.py`. Rollouts with a pilot group. They only change a status and send no updates yet.
  - Tests: `test_invoice_periods`, `test_msp_hub`.
- **Batch 3 (`ffe22bd`)**: 24 routes, `/api/v82/*`.
  - *Enterprise operations* — `modules/rmm/lannoc_enterprise_ops.py`: overview, executive scorecard, patch policies (order, evaluate, install by themselves), rules for saved switch and router configurations, and a compliance log whose entries are chained with hashes so that a change shows.
  - *Flow blocks for endpoints* (list, test) — same module: disk space check, clear temp files, restart a service, branch, open a ticket.
  - *ComStore* — `modules/rmm/lannoc_comstore_scale.py`: ready-made scripts and apps to send to endpoints.
  - Saved but without effect, and labelled so on the page: tenant scopes, session recording, patch cache, scale settings.
  - Tests: `test_executive_scorecard`, `test_flow_endpoint_blocks`, `test_comstore_scripts`.
- **Batch 4 (`8d32898`)**: 28 routes, `/api/v46/*`.
  - In `modules/security/lannoc_canary_cve.py` (*Audit* tab):
    - *Canary port trap* (status, settings, clear): opens unused TCP ports. Nobody has a reason to connect to them, so a connection is recorded, opens a ticket and sends an alert.
    - *Firmware and CVE radar*: compares map devices with a built-in list of vulnerabilities by the kind of device, not by a scan.
  - In `modules/map/lannoc_fed_cam_smart.py` (*Stats* tab, the change log in *Audit*):
    - *Federation* (sites, delete, poll): asks other Z9 servers for their version and device counts.
    - *Cameras* (list, picture, save, delete, discover): still pictures from the snapshot address of a camera. It plays no video.
    - *SMART disks* (list, save, delete): disks reported by RMM agents, and disks added by hand.
    - *Bandwidth top devices*: who used the most in the last five minutes, from the NetFlow collector.
    - *IPv6* (get, save): the prefix of the provider, your /64 plan and the IPv6 addresses on the map.
    - *Change log* (list, save, delete): planned and done changes, with a fingerprint of the map at that time.
    - *Ping matrix* (list, save, delete, run): response time and loss to addresses you choose.
    - *PoE budget* (get, save): adds up the PoE classes of the devices you plan on a switch. It measures nothing.
  - Tests: `test_canary_cve`, `test_services_and_sites`, `test_change_log_and_postmortem`.
- **Batch 5 (`220cce6`)**: 25 routes, `/api/v45/*`.
  - In `modules/map/lannoc_proxy_watchdog.py`:
    - *Reverse proxy routes* (list, save, delete, check, import from NPM, Traefik and Caddy): which host name leads to which device, with a certificate check and a warning when the device is gone.
    - *Watchdogs* (list, save, delete, run): asks a web address every five minutes and compares the status, a keyword or a JSON value.
    - *Cable book* (list, save, delete, printable labels): which wall jack goes to which patch panel and switch port.
  - *Firewall and VLAN matrix* (get, save, delete) — `modules/security/lannoc_canary_cve.py`: your own notes on which network may reach which. It does not read the firewall.
  - *Shutdown sequences* (list, save, delete, run) — `modules/automation/lannoc_shutdown_seq.py` (in `lannoc_visibility.py` until the audit): switches hosts off in order over SSH or a webhook, by hand or when a UPS runs low.
  - *Local AI* (settings, models, chat) — `modules/map/lannoc_visibility.py`: questions to an Ollama or OpenAI-compatible server, with the map and the newest events as context.
  - The audit removed the route `/api/v45/fw-matrix/seed`: it wrote made-up rules.
  - Tests: `test_shutdown_seq`, `test_services_and_sites`, `test_canary_cve`, `test_node_addresses`.
- **Batch 6 (`0fc3514`)**: 35 routes, `/api/v52/*` (telemetry) and `/api/v53/*`.
  - *NetFlow matrix* (matrix, start, stop, ingest) — `modules/map/lannoc_netflow.py` since the three collectors became one: conversations, ports and cross-VLAN traffic from a router's NetFlow v5 export.
  - *Switch ports* (action, last actions) — `modules/map/lannoc_netflow_switch.py`: notes the VLAN or label of a port on the map and in the change log. It does not log in to the switch.
  - *Rack sensors* (list, save, delete, poll) — `modules/map/lannoc_rack_env_power.py`: temperature, humidity, water and door sensors from Home Assistant, Shelly or SNMP, or typed in by hand, with alerts.
  - *Internet line evidence* (settings, sample, HTML and CSV report) — `modules/automation/lannoc_isp_multiwan.py`: ping samples and speed tests against what the contract promises. The multi-WAN check (`/api/v55/multi-wan`) lives in the same file.
  - *Offsite backup* (settings, ZIP, run to TrueNAS or Google Drive) — `modules/integrations/lannoc_cloud_backup.py`: the data folder as a ZIP, sent over WebDAV or SFTP or to Google Drive, by hand or once a day. A second Drive backup, `/api/cloud-backup*`, is in `lannoc_gdrive_backup.py`.
  - In `modules/core/lannoc_plugins_warroom.py`:
    - *Plugins* (list, reload, sample, switch, run): Python files in the `plugins` folder that add flow blocks and Stats cards.
    - *War room* (state, incident, notes, locks): who leads an incident, notes on devices, and locks that keep two people from restarting the same device.
    - *Remote edge* (list, save, delete): VPN clients drawn around the map, typed in or read from the VPN mesh.
  - The audit removed `/api/v52/rack-redundancy`: no page used it, because the rack view works out the power feeds itself.
  - Tests: `test_netflow_switch_saved`, `test_rack_sensors`, `test_internet_lines`, `test_offsite_backup_routes`, `test_device_locks`.
- **Batch 7 (`aa458b3`)**: 19 routes, `/api/v57/*`. The public status page and the inbound ticket webhook stayed in `serve_map.py` at first and are on the router now.
  - In `modules/rmm/lannoc_msp_ops.py`:
    - *Tickets* (list, create, update, delete, helpdesk settings, inbound webhook): Z9's own ticket list with SLA deadlines. A helpdesk can change a ticket through the webhook.
    - *Status pages* (list, save, delete, public page): one page per customer, with or without a password. There is no form for them yet, only the API.
  - In `modules/core/lannoc_ha_reports.py`:
    - *Standby servers* (settings, probe): the addresses that go into the agent installers, so that an agent can move to another server by itself.
    - *Scheduled reports* (list, save, run, delete, make one now): fleet, compliance and SLA reports by e-mail or as a file.
    - *Hidden tabs* (get, save): hides tabs of the page for everyone. It is not an access limit.
  - The audit removed `/api/v57/ai/correlate`: no page used it, and its confidence figures were fixed numbers. Batch 39's alert correlation does that work.
  - Tests: `test_tickets_and_status_pages`.
- **Batch 8 (`57b7827`)**: 31 routes, `/api/v48/*`, `/api/v49/*` and the AI helper at `/api/v45/ai/*`. It also added `req.update_settings()`.
  - In `modules/core/lannoc_branding_psa.py`:
    - *Branding* (get, save, reset, logo): your own name, colours and logos on the page, in reports and in the browser tab.
    - *Helpdesk tickets* (settings, test, list, create, resolve): opens and closes tickets in Zendesk, Jira, Zoho Desk or Zammad, and keeps its own list of them. Outages do it by themselves through `modules/automation/lannoc_alert_followup.py`.
    - *IT Glue* (settings, links, test, sync): sends the devices of the map to one IT Glue organization, by hand or on a schedule. Nothing is read back.
  - In `modules/iot/lannoc_wifi_presence_spot.py`:
    - *Wi-Fi channels*: the access points the server's own Wi-Fi adapter hears and those on the map, and the quietest channel. No adapter and no access points means no advice.
    - *Presence* (dashboard, members, pause): who is home, by the phone's address, with minutes per day and a Home Assistant webhook.
    - *Spot price* (price, settings): the hourly price from spot-hinta.fi and what the racks cost with it. Without a live price it uses the fixed rate and says so.
  - In `modules/integrations/lannoc_crypto_cmdb.py`:
    - *TLS and SSH check*: old protocol versions and weak ciphers on the services of the map.
    - *NetBox / Snipe-IT* (settings, test, compare): lists what is only on the map and what is only there. It changes nothing on either side.
    - *Sounds* (settings, events): what the page plays or says for an outage and a recovery.
  - In `modules/map/lannoc_visibility.py`:
    - *AI helper* (settings, models, chat): questions to your own Ollama or OpenAI-compatible server.
    - *Post-mortems* (list, generate): a report of an incident from the event history. The text is in English.
  - The audit added `GET /api/v49/audio/events`. `/api/v48/itglue/links` has no page yet.
  - Tests: `test_psa_and_itglue`, `test_alert_followup`, `test_crypto_cmdb_audio`, `test_wifi_presence_spot`.
- **Batch 9 (`cd020c1`)**: 29 routes, `/api/v38/*` and `/api/v40/*`; the LLDP, tunnel and port routes at `/api/v39/*` are in the same files. `POST /api/v38/agent/report` needs no sign-in, only an API key; it stayed in `serve_map.py` at first and is on the router now.
  - In `modules/automation/lannoc_ops_advisor.py`:
    - *Health advisor*: a grade with findings, such as critical devices that are offline and single points of failure.
    - *Executive report*: a printable summary, in English.
    - *Maintenance windows* (list, add, delete): the first form of what is now in the maintenance store.
    - *Power cut simulator*: what the UPS keeps running and for how long. Power readings come from the rack planner; without one the figure is an estimate and is marked so.
    - *Subnet planner* and *split DNS check*: the check compares the local answer with 1.1.1.1 and 8.8.8.8.
    - *Asset register* (list, save, CSV): serial numbers, purchase dates, warranty and price per device.
    - *Self-healing* (list, save, delete, run): an action when a device has been offline for a while. It respects device locks.
  - In `modules/automation/lannoc_site_alerts.py`:
    - *Remote site agent* (download, list, report): a small Python script for a Linux box at another site, which reports that site's devices.
    - *Alert Routing* (settings, test): one extra channel (Slack, Teams, ntfy, Gotify, Discord or JSON) with quiet hours and a switch per kind of alert.
  - In `modules/map/lannoc_ipam_lldp.py`:
    - *IPAM* (summary, NetBox CSV out and in), *ping matrix* and *change feed*.
    - *LLDP / CDP* (discover, apply): asks the switches over SNMP which devices are behind their ports, and puts the links you accept on the map.
    - *Tunnels* and *port matrix*: read from the map.
  - *OPNsense / pfSense* (status, settings, test) — `modules/integrations/router_fw_client.py`.
  - Tests: `test_site_alerts`, `test_ops_advisor`, `test_ipam_lldp`, `test_inbound_routes`.
- **Batch 10 (`b1aa9b5`)**: 23 routes (`/api/v50/*`)
  - In `modules/automation/lannoc_automation.py`:
    - *Flow scheduler* (status, settings, evaluate now): starts flows by their triggers, such as a time, an outage or an electricity price. It is off until someone turns it on, limits the runs per hour and waits between them. An outage that comes during the wait runs after it. *Evaluate now* only shows what would start.
    - *Approvals* (list, decide): an *Approval Gate* block stops a flow until an administrator answers. Yes goes on along the green connections, no along the red ones. A question nobody answers in a week goes out of date.
    - *Client networks* (list, save): names and IT Glue IDs. It is only a list; map, devices and settings are the same for all.
    - *Quarantine list* (list, add, remove): devices to keep an eye on. It blocks nobody on a router or switch, and says so. The flow block goes on along its *fail* branch for that reason.
    - *Replacement forecast*: what the devices in the asset register cost to replace, in the year their warranty ends.
  - *Syslog and trap rules* (list, save) — `modules/security/lannoc_syslog_rules.py`, moved there in the audit: text that matches opens a ticket or runs a flow, once a minute per sender and 20 times an hour per rule at most.
  - *Atlassian JSM Assets* (settings, test, compare) — `modules/integrations/lannoc_jsm_assets.py`, moved there in the audit: what is missing on which side. Nothing is written to Atlassian.
  - *Restore drill* — `modules/automation/lannoc_backup_audit.py`, moved there in the audit: opens the map, the settings, the newest snapshot and the databases, and says which can be read. It changes nothing.
  - *PrusaLink* (status, storage, files, job, upload, print) — `modules/iot/lannoc_prusa.py` + `lannoc-prusa.js`: the 3D printer on the Stats tab, in the map's side panel and hover box.
  - *A device got a new address* (asks whether the settings with the old one should follow) — `modules/map/lannoc_moved_device.py` + `lannoc-moved-device.js`, also used by the merge dialog and the merged devices list in `lannoc-merge.js`.
  - Tests: `test_flow_engine`, `test_syslog_rules`, `test_jsm_assets`, `test_backup_audit`, `test_automation_live_routes`.
- **Batch 11 (`c4b8591`)**: 24 routes (`/api/v41/*`)
  - In `modules/automation/lannoc_automation.py`:
    - *SSH key vault* (list, generate, import, delete): private keys stay on the server and only its own account can read them. A key with a passphrase is refused, because nobody is there to type it.
    - *Quick console* (run; saved scripts: list, save, delete): runs Bash or PowerShell over SSH, or PowerShell on the server itself.
    - *Flows* (list, save, delete, run, templates, history): the visual builder and the engine behind it. A dry run changes nothing. A flow that is turned off starts neither by schedule nor by webhook. Someone who is not an administrator gets only names and triggers.
    - *Wake-on-LAN* and *boot sequences* (list, save, delete, run): wake devices in order, and wait for one to answer before the next.
    - *Power cost* (read, save the rate): cost and heat of what is in the racks and on the extra list. `/api/v41/power/cost` is the older address of the same thing.
  - *3-2-1 backup check* — `modules/automation/lannoc_backup_audit.py`, moved there in the audit: reads what each backup recorded about its last run. A backup that is only switched on does not count.
  - The public webhook address `/api/v41/flows/webhook/<id>` came to the router in Batch 31.
  - Tests: `test_automation_routes`, `test_flow_engine`, `test_ssh_keys_console`, `test_backup_audit`, `test_automation_live_routes`.
- **Batch 12 (`91b00bf`)**: 13 routes (`/api/v34/business/*`)
  - In `modules/core/business_mode.py`:
    - *Settings and connection test*: PostgreSQL, MySQL / MariaDB, SQL Server or the bundled SQLite. Business Mode turns on only when the database has its tables and an active administrator.
    - *Migrate*: makes the tables, the first `admin` account with a random password (shown once) and copies the map into the database.
    - *Accounts and groups* (list, save, delete): what is not sent stays as it was, and the last administrator cannot be removed. Groups can only be chosen, not edited.
    - *Sessions and audit log* (list, end a session) and *own settings* of each user (language, date format, panel).
    - *The map in the database*: the editor saves with a version number, and an older copy is refused. What the server changes by itself (scans, syncs) is written over the same version; a restored or imported map becomes a new version. The newest 200 versions are kept.
  - Sign-in and sign-out came to the router in Batch 34.
  - Tests: `test_business_mode_routes`, `test_business_mode_map`, `test_business_mode_admin_password`, `test_map_and_settings_routes`.
- **Batch 13 (`4a03bfb`)**: 14 routes (`/api/v43/*`)
  - In `modules/automation/lannoc_automation.py`:
    - *Flow webhooks* (list, new secret, pause, remove): each flow gets an address and a secret that start it from outside. Only administrators see the secret.
    - *External Secrets Bridge* (settings, test): settings can hold a reference such as `${ENV:NAME}` instead of a password. Reads environment variables, HashiCorp Vault, Bitwarden and 1Password.
    - *Riser links* (list, save, delete): connect devices on different floors or in different buildings.
    - *Quick actions* and *page alerts* (settings, test): what the mobile page shows. Alerts come from scans, flow webhooks and configuration drift.
  - The public webhook address `/api/v41/flows/webhook/<id>` came to the router in Batch 31.
  - Handlers that read the map while they held the settings lock hung the server; fixed first in its own commit (`5361bd2`).
  - Tests: `test_automation_routes`, `test_page_alerts`, `test_secret_references`.
- **Batch 14 (`da3ace8`)**: 17 routes. `/api/v42/*` (12: SSL watchtower, ARP/DHCP guard and baseline, Docker port map, path trace, discovery inbox, runbooks, runbook incidents) — `modules/security/lannoc_watchtower_arp.py`; the rack and Wake-on-LAN part of `/api/v24` (5: racks, power groups, wake group) — `modules/map/lannoc_rack_wol.py`. Both modules are new on the router. Wake group gets `send_wol` and the `SUBNET` override from serve_map as router services (`send_wol`, `wol_subnet_override`). The rest of `/api/v24` (Nokia SR OS, containers, mesh ping / iperf3, expiry calendar) belongs to other modules and moves later. Tests: `tests/test_watchtower_rack_wol_routes.py`.
- **Batch 15 (`4cef2a1`)**: 15 routes. `/api/v52` probes and NetBrain (10: probe list, enrollment token, update, revoke, import, agent script download; NetBrain config, analyze, apply) — `modules/integrations/lannoc_probe_netbrain.py`; `/api/v24/containers` (2) — `modules/integrations/lannoc_containers.py`; `/api/v24` mesh ping, iperf3 and expiry calendar (3) — `modules/map/lannoc_network_tools.py`. All three modules are new on the router. New router services: `ping_one`, `is_wan_node`, `scan_lock` (probe import and NetBrain apply still change the map under it) and `app_dir`. The agent script download answers without sign-in on purpose; `tests/test_routed_features_http.py` now lists it as the one routed exemption. Stay in `serve_map.py` for now: probe register and report (they sign in with the probe's own token and need the client address) and the Nokia SR OS routes (they belong with the switch and router clients). Tests: `tests/test_probe_container_nettools_routes.py`.
- **Batch 16 (`4bba3b9`)**: 23 routes. `/api/v30/ansible/*` (9) — `modules/automation/lannoc_ansible.py` (serve_map's Business Mode gate still asks for `ansible:run`); `/api/v30/rmm` Syncro/Datto (2) — `modules/integrations/rmm_client.py`; `/api/v37/gcp/*` (4) — `modules/integrations/gcp_client.py`; `/api/v37/quick-action` (1) — `modules/integrations/lannoc_mesh_actions.py`; `/api/v39` LLDP discover/apply, routing tunnels, port matrix (4) — `modules/map/lannoc_ipam_lldp.py`; `/api/v39` status page config and Uptime Kuma (3) — `modules/map/lannoc_status_page.py`. The GETs that answered 200 (GCP overview, Uptime Kuma) or 400 (LLDP discover) on errors still do. Stay in `serve_map.py` for a core batch: TOTP and the require-login switch (sign-in) and self-update check/config/apply. Tests: `tests/test_ansible_rmm_gcp_lldp_status_routes.py`.
- **Batch 17 (`d85f3de`)**: 27 routes. `/api/v29` TrueNAS pools and Home Assistant power (2) — `modules/integrations/lannoc_dns_ha_truenas.py`; annotations (2) — `modules/map/lannoc_health_history.py`; port baseline (2) — `modules/security/lannoc_net_audit.py`; `/api/v35` VPN mesh settings and digest preview (3) — `modules/integrations/lannoc_mesh_actions.py`; `/api/v51/ai/*` (8) — `modules/automation/lannoc_automation.py`; `/api/noc` vendor configs, live state and poll (4) — `modules/integrations/lannoc_device_poll.py`; vendor probe (1) — `modules/integrations/lannoc_vendor_clients.py`; syslog and traps (2) — `modules/security/lannoc_syslog_traps.py`; cable trace, DHCP/DNS and firmware EOL (3) — `modules/map/lannoc_network_tools.py`. New service `topology_loader` (the syslog listener keeps the loader, not a snapshot). Stay in `serve_map.py`: OIDC sign-in, presence, the `/api/v35/events` stream and `/api/noc/guest/check` (server-wide sign-in state, for the core batch), and `/api/v29` profiles and Ansible inventory (their code is still in `lannoc_core_features.py`). Tests: `tests/test_noc_v29_v35_v51_routes.py`; the AI routes were also run against a real local Ollama model.
- **Batch 18 (`766d112`)**: 34 routes. `/api/v59/checkmk/*` (5) — `modules/integrations/checkmk_client.py`; `/api/v31/azure*` (4) — `modules/integrations/azure_client.py`; `/api/v32/fiber*` (4) — `modules/integrations/fiber_ont_client.py`; `/api/v33/cloud*` AWS and Cloudflare (3) — `modules/integrations/lannoc_cloud_hybrid.py`; `/api/v36/git-backup/*` (6) — `modules/core/lannoc_git_backup.py`; `/api/v28/incidents*` (4) — `modules/automation/lannoc_incident_log.py`; `/api/v44/config-drift*` (3) — `modules/security/lannoc_chaos_compliance.py`; `/api/v55/multi-wan*` (3) — `modules/automation/lannoc_isp_multiwan.py`; `/api/v25/isp-sla*` (2) — `modules/security/lannoc_net_audit.py`. New services `history_payload` (uptime history) and `backups` (snapshot before a Git restore). The Git backup push still writes back the whole settings copy it read before the push (a lost-update race, reported, fixed on its own in `c74b4f1`). Stay in `serve_map.py`: the DIRIGERA, Hue, Homey and Home Assistant routes (they use the live hub clients and `_apply_runtime_settings_locked`: move with the switch and router clients), reports, Google Drive cloud backup and the config bundle (OAuth state, runtime settings). Tests: `tests/test_cloud_checkmk_gitbackup_drift_routes.py`.
- **Batch 19 (`cff2343`)**: 23 routes. `/api/v56/noc/*` NOC Pro auto-assign rules, custom probes and Quick Jobs (7) — `modules/rmm/lannoc_noc_pro.py`; `/api/v56/portal/*` customer portal view, tokens and tickets (4) and `/api/v56/integrations/*` Microsoft 365 and EDR (3) — `modules/rmm/lannoc_reg_portal.py`; `/api/v56/i18n-overrides` (2) — new `modules/core/lannoc_i18n_overrides.py`; `/api/tls/*` (7) — `modules/core/lannoc_tls.py`. New service `tls_manager` (the server's one `TlsServerManager`). The portal view is the second routed path that answers without sign-in on purpose (it checks its own portal token), so `tests/test_routed_features_http.py` lists it. Switches recorded: `rmm`, `portal`, `integrations` (not enforced yet, so nothing closes). Tests: `tests/test_noc_portal_i18n_tls_routes.py`.
- **Batch 20 (`f072f6c`)**: 53 routes, the RMM settings and fleet admin part of `/api/v56/rmm-agent/*`: scripts, asset groups, customers, onboarding rules, schedules (with *Run now*), user groups (with the sign-in group map), log alert rules (with *Scan*), maintenance windows, the agent update policy and GitHub check, per-endpoint capabilities, disk config, revoke, alert clear and updates (block, scan, install), command history (cancel, clear), rolling runs, topology links, mass enrollment tokens, the audit log, the compliance CSV, warranty digest, database stats, the signing key, the virtual display block and fleet containers. New `modules/rmm/lannoc_rmm_admin_routes.py`: the functions behind them are in `lannoc_rmm_agent.py`, which is split last and separately, so the routes sit in one route file for now and move into the pieces with that split. New `Request.group()` (the caller's RMM user group) for the handlers that check a role themselves (cancel, clear, abort, log scan, sign-in map); the other role checks stay in `serve_map` before the router. Switches recorded: `rmm`, `patching` (updates), `remote_desktop` (virtual display). Tests: `tests/test_rmm_admin_routes.py`.

- **Batch 21 (`072b459`)**: 34 routes, the endpoint operations part of `/api/v56/rmm-agent/*`: the agent list, process snapshot and actions, service operations, the service watchlist and the agent's service inventory callback, app auto-update and uninstall, reports and inventory, location, Wake-on-LAN relay, forced update, live logs and their AI explanation, local account actions, the Windows Registry, host isolation, the ransomware canary, containers, Safe Mode, Identify, file integrity (scan, paths, accept), the BitLocker escrow key, the session log and its AI summary, and the log, admin-drift, registry and security snapshots. New `modules/rmm/lannoc_rmm_ops_routes.py`, beside `lannoc_rmm_admin_routes.py` until `lannoc_rmm_agent.py` is split. New `Request.step_up_available()` and `Request.check_step_up(body, allow_pin)` for handlers whose refusal has its own wording (and the Admin PIN fallback of account actions, registry writes and isolation), and the router services `verify_admin_pin` and `session_summary_ai`. Before the move, a separate fix (`fix(security): RMM role checks on the endpoint ops actions`) gave seven of these actions the role check they lacked. Tests: `tests/test_rmm_ops_routes.py`, `tests/test_rmm_ops_permissions.py`.

- **Batch 22 (`f8440f8`)**: 29 routes, the live sessions of `/api/v56/rmm-agent/*`: Remote Desktop (`rd/*`: start, consent, frames by long-poll and WebSocket, input, chat, WebRTC setting and signalling, stop, and the agent's sync, chat and signalling), the web terminal (`pty/*`: start, output by long-poll and WebSocket, input, stop, installing Python on a Mac, the agent's sync) and the file manager relay (`fs/*`: start, requests, status, stop, the agent's sync). New `modules/rmm/lannoc_rmm_session_routes.py`; the two WebSocket handlers share one relay loop there. Six handler blocks in `serve_map.py` could never run (GET copies of the `rd/webrtc-config`, `rd/rtc/signal` and `rd/rtc/agent-signal` POST handlers, and POST copies of their GET handlers, each after the real one) and were dropped. Switches recorded: `remote_desktop` (`rd/*`), `rmm` (`pty/*`, `fs/*`). Tests: `tests/test_rmm_session_routes.py` (a synthetic endpoint plays the agent's side of each session).

- **Batch 23 (`ca20124`)**: 31 routes, the rest of `/api/v56/rmm-agent/*`, in four modules by feature: `modules/rmm/lannoc_rmm_enroll_routes.py` (enrollment tokens, registration, the agent installers for Linux, Linux Python, macOS and Windows, the Python agent, the Tech Companion installers), `lannoc_rmm_checkin_routes.py` (what an agent sends in: wake, telemetry, command chunks and results, script callbacks, log / container / Registry snapshots, and the tray icon's support request), `lannoc_rmm_step_up_routes.py` (Admin PIN, passkey and SSO step-up, the methods set up, my roles) and `lannoc_rmm_dispatch_routes.py` (dispatch to an agent or a target, restart, bulk actions, the event log search and its live stream, upcoming runs). The customer-scope helpers moved from `serve_map.py` into `lannoc_rmm_agent.py` (`rmm_scope_agent_ids`, `rmm_scope_refusal`), and `_companion_origin` into the enrollment module. The router's `group()` takes the role a step-up asks for, and `admin_pin_ok()` checks an Admin PIN. Services added: `is_pin_enabled`, `oidc_enabled`, `admin_token_valid`, `sso_step_up_result`, `port`. Switch recorded: `rmm`. Tests: `tests/test_rmm_enroll_and_dispatch_routes.py` (a real server and a synthetic endpoint that enrolls and plays the agent's side). `serve_map.py` has no `/api/v56/rmm-agent/*` handler left; the sign-in, endpoint-scope and RMM role gates before the router stay there.

- **Batch 24 (`274086c`)**: 21 routes, the smart-home hubs: IKEA DIRIGERA and Philips Hue (`/api/dirigera/*`, `/api/hue/*`: status, pairing, test, sync, removing the synced map nodes, Hue bridge discovery), Homey (`/api/homey/*`: test, sync, remove) and Home Assistant (`/api/ha/*`: status, test, climate sync, publishing the map's sensors, Matter mDNS discovery, remove). New `modules/iot/lannoc_smart_home_routes.py`; the DIRIGERA and Hue handlers, which were copies of each other, share one code path there. `run_dirigera_sync` / `run_hue_sync` and the two status builders moved with them. The four hub clients and their last-known status stay in `serve_map.py` (Settings and the scan loop's auto-sync use them too) and reach the module through the new `smart_home` service (`_smart_home_runtime`); pairing saves through the new `_update_settings_and_apply`, which applies the settings to the running clients as before. A second, unreachable `_handle_ha_publish_sensors` was dropped. Switch recorded: `iot`. Tests: `tests/test_smart_home_routes.py` (synthetic hubs; the real `apply_*` functions put their devices on the map).

- **Batch 25 (`db5243d`)**: 11 routes, backups: the map backups and the encrypted offsite copy (`/api/backups/*`: list, create, download, restore, offsite settings and sync) in the new `modules/map/lannoc_backup_routes.py`, and Google Drive (`/api/cloud-backup*`: upload, test, OAuth sign-in and callback) in the `ROUTES` table of `modules/integrations/lannoc_gdrive_backup.py`. The one-time OAuth states stay in `serve_map.py`, because the report mailbox uses them too; the new `_new_oauth_state` / `_take_oauth_state` are ready for the reports batch. Services added: `log`, `new_oauth_state`, `take_oauth_state`, `forget_new_macs_on_map`, `save_runtime_settings`. No switch (always on). Two bugs found on the way were fixed first, in their own commit (`504a56a`). Tests: `tests/test_backup_routes.py` (a real server; the same tests passed before and after the move).

- **Batch 26 (`39de25b`)**: 10 routes: the *Automated Reports & Email* card (`/api/reports/*`: settings, PDF / XML download, send now, connecting a Gmail or Microsoft 365 mailbox) in `modules/core/lannoc_report_mail_routes.py`, and the map alerts (`/api/alerts/*`: history, acknowledge, test alert, digest) in `modules/map/lannoc_alert_routes.py`. *Send now* and the scheduled report, which had their own copies, share `attachments()`, `send()` and `remember_result()`; the schedule itself stays in the background monitor. Both mailbox and Google Drive sign-ins use `_new_oauth_state` / `_take_oauth_state`. Services added: `history`, `alerts`, `wan_latency`. No switch (always on). Four bugs found on the way were fixed first, in their own commit (`bf8247d`). Tests: `tests/test_report_and_alert_routes.py` (a real server; the same tests passed before and after the move).

- **Batch 27 (`307693c`)**: 16 routes, *Test* and *Sync* of the switch, router and server clients: Sagemcom modem, SNMP, HP iLO, MikroTik SwOS and RouterOS, Zyxel Nebula, HP Aruba and Aruba Central (`/api/sagemcom`, `/api/snmp`, `/api/ilo`, `/api/swos`, `/api/routeros`, `/api/nebula`, `/api/aruba`, `/api/aruba-central`). Each pair is in the `ROUTES` table of its client file in `modules/integrations/`; the sync code that was copied per vendor is now `sync_one()` and `sync_list()` in `modules/integrations/lannoc_client_sync.py`. The client objects, saved device lists and last-known status stay in `serve_map.py` (Settings and the scan loop use them too) behind the new `network_clients` service. No switch (always on). A sync that nothing answered said "ok"; fixed after the move (`5af1737`). Tests: `tests/test_network_client_routes.py` (the same tests passed before and after the move), on the new shared `tests/live_server.py`.

- **Batch 28 (`1800adb`)**: 10 routes, the last router clients: the home / office router card (`/api/asus-status`, `asus-live`, `asus-stream`, `asus-sync`, `asus-test`) with its sync, live cache and the UniFi, OPNsense, pfSense, Omada and FRITZ!Box variants in the new `modules/integrations/lannoc_asus_sync.py`, and Nokia SR OS (`/api/v24/nokia*`) in the `ROUTES` table of `modules/integrations/nokia_client.py`, whose `config_from()` and `record_sros()` the background worker uses too. `apply_asus_snapshot()` stays in `serve_map.py` for now (the scan uses it). Services added: `home_router`, `new_macs`, `alert_settings`, `live_poll_seconds`, `stop_event`. No switch (always on). Two fixes in their own commits: the GET variants of the scan and the router sync are gone (`35927ac`), and the other router types answer like an ASUS sync (`25a8c63`). Tests: `tests/test_router_client_routes.py` (the same tests passed before and after the move).

- **Batch 29 (`e184224`)**: 17 routes, the tools for the devices on the map, each in the module of its feature: MAC lookup (`modules/map/lannoc_mac_lookup.py`), diagnostics (`modules/map/lannoc_diagnostics.py`), service check and SSDP discovery (`modules/map/lannoc_services.py`), device metrics (`modules/integrations/lannoc_metrics_probes.py`), the domain / certificate tracker (`modules/security/cert_domain_tracker.py`), containers of one device (`lannoc_containers.py`), NUT UPS status (`lannoc_ups.py`) and DNS blocker statistics (`lannoc_dns_ha_truenas.py`), plus two new files: LLDP / CDP links (`modules/integrations/lannoc_lldp.py`) and Wake-on-LAN, power actions and smart plugs (`modules/automation/lannoc_power_actions.py`). The Business Mode permission for power stays in the gate, as `DEVICE_POWER_POST_PATHS`. Services added: `mac_lookup`, `node_macs`. No switch (always on). One fix first, in its own commit: the certificate check held the settings lock (`1b675fc`). Tests: `tests/test_device_tool_routes.py` (the same tests passed before and after the move).

- **Batch 30 (`a70ae0e`)**: 11 routes, the map in and out: the migration bundle and the map bundle (`modules/core/lannoc_bundle_routes.py`), the setup wizard and factory reset (`modules/core/lannoc_onboarding_routes.py`), pictures (`/api/images*`, in `modules/map/lannoc_image_store.py`) and the golden baseline (`modules/map/lannoc_baseline_routes.py`). Whatever replaces the map calls `backup_before_replacing()` in `modules/map/lannoc_backup_routes.py`. Services added: `app_version`, `images`, `setup_tools`. No switch (always on). Fixed first, in their own commit (`fec03b3`): the settings export was open to every signed-in user, an import emptied device passwords, and the wizard made no backup. The same commit as the move holds the shared `replace_file()` / `read_text_file()` in `lannoc_common.py`: on Windows a save failed while something read the file. Tests: `tests/test_setup_and_bundle_routes.py` and `tests/test_file_replace.py`.

- **Batch 31 (`9b398cd`)**: 13 routes, what other systems call: the public API with its description (`/api/v1/*`, `/api/docs`, new `modules/core/lannoc_public_api.py`), flow webhooks (`lannoc_automation.py`), remote site agents (`lannoc_site_alerts.py`), the ticket inbox (`lannoc_msp_ops.py`), custom probe polling (`lannoc_noc_pro.py`) and probe enrollment and reports (`lannoc_probe_netbrain.py`). Several work without sign-in and check their own secret; the paths stay listed in the login gate, flow webhooks as `LOGIN_GATE_EXEMPT_POST_PREFIXES`. Service added: `caller` (who sent a request: admin, user, permissions). No switch (always on). Fixed first, in their own commit (`592445b`): a one-time enrollment token let in several probes at once, a read-only user could write to the map through the site agent report, a flow started by a webhook held the settings lock, site agents added known devices twice, and waking a device with two MAC addresses failed. Tests: `tests/test_inbound_routes.py`.

- **Batch 32 (`9c49be6`)**: 21 routes, what Z9 works out from the map, and the small stores next to it: history (`lannoc_history.py`), health score and device history (`lannoc_health_history.py`), VLAN audit (`lannoc_net_audit.py`), VPN list (`lannoc_vpn_peers.py`) and overlay (`lannoc_mesh_actions.py`), new devices (`lannoc_asus_sync.py`), public IP (`lannoc_cloud_hybrid.py`), DNS blocker (`lannoc_dns_ha_truenas.py`), compliance pack, blocklists and what-if simulation (`lannoc_chaos_compliance.py`), replay clip and enterprise demo (`lannoc_demo_replay.py`), the JSON of the public status page (`lannoc_msp_ops.py`), and the Ansible inventory (`lannoc_ansible.py`, out of `lannoc_core_features.py`). New files: `modules/core/lannoc_dashboard_profiles.py` (also out of `lannoc_core_features.py`), `modules/core/lannoc_sites.py` and `modules/map/lannoc_device_runbook.py`. No switch (always on). Fixed first, in their own commit (`54812f1`): the replay clip and the device history had no event text, the enterprise demo replaced the map without a backup, the DNS blocker could not be switched off after the older card, a failed IPv6 lookup counted as a changed address, and the Ansible inventory left out devices with the same name. Tests: `tests/test_insight_routes.py`.
- **Batch 33 (`59c09cf`)**: 19 routes, the map, settings and updates: loading and saving the map and the quick scan (new `modules/map/lannoc_map_routes.py`), who is online and the live event stream (new `modules/map/lannoc_live_presence.py`), settings (new `modules/core/lannoc_settings_routes.py`; what is shown and how a change is applied stays in `serve_map.py`), ping (new `modules/core/lannoc_ping.py`), the update check and self-update (`lannoc_self_update.py`), WAN latency (`lannoc_wan_latency.py`), metrics and the integration test (`lannoc_ops.py`), and the check of a guest link (`lannoc_saved_views.py`). New router services: `build`, `shown_settings`. No switch (always on). Fixed first, in their own commit (`c3bd588`): Business Mode refused every second save of the map, the live event stream never ended, an older tab set the map version back, a failed backup reported a saved map as failed, broken entries were saved before the error, *What's New* linked the RMM agent as the Windows installer, the self-update ran without its safety backup and could run twice, read-only users saw the update webhook, and the Speedtest Tracker card had a made-up address. Tests: `tests/test_map_and_settings_routes.py`.

- **Batch 34 (`fa52dc1`)**: 18 routes, signing in: Admin PIN, API key and require-login (new `modules/core/lannoc_admin_pin_routes.py`), single sign-on and 2FA (`lannoc_sso_totp.py`, now with the SSO step-up result), Business Mode login and logout (`business_mode.py`). The sessions, the limit on tries, the setup token and the security settings in memory stay in `serve_map.py`, because the gates in front of the router use them; the routes get them as the new router service `sign_in`. `sso_step_up_result` is gone. No switch (always on). Fixed first, in their own commits (`544f02d`, `9147f3c`): no limit on Business Mode passwords and 2FA codes, the SSO provider's certificate was not checked, the SSO session was passed in the address, an SSO user named *admin* took over the built-in account, SSO settings were readable before sign-in, 2FA could be skipped with another spelling of the name or turned off for someone else, only settings administrators could turn on 2FA, map editors were shown as read-only, the settings lock was held during database queries, and sign-in errors were English-only. Tests: `tests/test_sign_in_routes.py`.
- **Batch 35 (`bc5d7f4`)**: 31 routes, all of `/api/v59/*`: the Deep Control window (new `modules/rmm/lannoc_rmm_probe_mode.py`, `lannoc_rmm_remote_files.py`, `lannoc_rmm_config_editor.py`, `lannoc_rmm_app_catalog.py`, `lannoc_rmm_usb_guard.py`, `lannoc_rmm_filevault.py`; `lannoc_rmm_endpoint_tools.py` keeps what they share, with the check of role, customer scope and step-up) and the network sensors (new `modules/security/lannoc_dnsbl_audit.py`, `lannoc_dhcp_arp_guard.py`, `lannoc_snmp_trap_receiver.py`, `lannoc_port_vlan_audit.py`). Switches recorded: `rmm`, `audit`. Fixed first, in its own commit (`e93f9c8`): the role check of the whole chain never refused anyone. Fixed after the move (`755354c`): a registry write emptied its key, no step-up, other customers' endpoints were visible, and the rest in the changelog. Tests: `tests/test_rmm_endpoint_tools_routes.py`, `tests/test_net_sensor_routes.py` (24 of 26 failed on the old code).
- **Batch 36 (`eed6323`)**: 31 routes, all of `/api/v60/*` that was left: customer portal, warranties, runbooks (`modules/rmm/lannoc_customer_portal.py`, `lannoc_hardware_warranty.py`, `lannoc_runbook_wiki.py`), Step-Up policy and passkeys, port exposure, packet storm (`modules/security/lannoc_stepup_policy.py`, `lannoc_port_exposure.py`, `lannoc_packet_storm.py`), cable labels, floor plan walls, Ask My Network (`modules/map/lannoc_cable_labels.py`, `lannoc_floorplan_walls.py`, `lannoc_ask_network.py`), mobile push (`modules/automation/lannoc_mobile_push.py`) and the MDM connectors (`modules/integrations/lannoc_mdm_connectors.py`). Switches recorded: `portal`, `rmm`, `audit`, `map`; none for mobile push. Fixed after the move (`b84ee5f`): a passkey could be added without a confirmation, other customers' data was visible, a warranty lookup erased the date, and the rest in the changelog. Tests: seven new files with 45 tests (`test_customer_portal_routes`, `test_passkey_policy_routes`, `test_warranty_routes`, `test_runbook_wiki_routes`, `test_port_exposure_and_storm_routes`, `test_mobile_push_and_mdm_routes`, `test_labels_walls_and_ask_routes`), most of which failed on the old code.
- **Batch 37 (`e436a5e`, fixes `307ae36`)**: 16 routes, all of `/api/v61/*`. `modules/rmm/lannoc_msp_hub.py` is gone; its features are now `modules/core/lannoc_omni_search.py`, `lannoc_home_view.py`, `lannoc_airgap_bundle.py`, `modules/rmm/lannoc_msp_dashboard.py`, `lannoc_msp_billing.py`, and `modules/automation/lannoc_flow_integrations.py`, `lannoc_power_schedule.py`. `modules/rmm/lannoc_msp_fleet_data.py` is the shared reader for endpoints, customers, tickets, warranties and incidents, with the customer scope. Fixed after the move: search, dashboard and flow palette read files and fields that nothing writes, other customers' data was visible, and the rest in the changelog. Tests: five new files with 30 tests (`test_omni_search_routes`, `test_msp_dashboard_and_billing_routes`, `test_flow_integrations_routes`, `test_power_schedule_routes`, `test_airgap_bundle_routes`), most of which failed on the old code.
- **Batch 38 (`a0a8af2`, fixes `678ee91`)**: 16 routes, all of `/api/v62/*`. `modules/security/lannoc_pcap_ca.py` is gone, replaced by `modules/security/lannoc_private_ca.py` and `lannoc_packet_capture.py`; the traceroute is now `modules/automation/lannoc_wan_trace.py` and the IPAM tools `modules/map/lannoc_ipam_tools.py`. App updates stay in `modules/rmm/lannoc_app_patching.py`, and the bufferbloat routes joined the one speed test store in `modules/automation/lannoc_wan_speedtest.py`. Fixed after the move: the CA and the packet capture did nothing real, and the rest in the changelog. Tests: five new files (`test_private_ca_routes`, `test_packet_capture_routes`, `test_app_patching_routes`, `test_wan_trace_and_bufferbloat_routes`, `test_ipam_tools_routes`), most of which failed on the old code. A new test also checks that every permission name in the code is one a role can have (Batch 36 had used one that does not exist).

The `/api/*` chain in `serve_map.py` is empty: what remains there are the gates, the pages and static files, the scan loop, the shared settings and the clients.

- **Batch 39 (`f9ecf31`, fixes `67475a7`), the last one**: 34 routes, all of `/api/v63/*`, in 13 modules, one feature each: `lannoc_session_replays`, `lannoc_golden_templates`, `lannoc_endpoint_merge`, `lannoc_msp_contracts` and `lannoc_rmm_ai_script` in `modules/rmm/`; `lannoc_idle_resources` and `lannoc_mesh_overlay` in `modules/integrations/`; `lannoc_rack_power` in `modules/map/`; `lannoc_custom_dashboards` and `lannoc_ha_snapshot` in `modules/core/`; `lannoc_alert_correlation` and `lannoc_warroom_report` in `modules/automation/`; `lannoc_honeypot_sensors` in `modules/security/`. `lannoc_rmm_routes.py`, `lannoc_fleet_intel.py` and `lannoc_ha_honeypot_ai.py` are gone. The matching third of `modules/rmm/lannoc-rmm-extensions.js` is now ten scripts, one per feature. Fixed after the move: most of these features showed invented results; see the changelog. Tests: eleven new files with 63 tests, most of which failed on the old code, and `test_card_anchors`, because two of the cards waited for page parts that never existed.

Nothing is left to move in Step 4. (The earlier 134 routes counted six prefix checks as routes, and counts before Batch 36 only looked at `serve_map.py`.)

Still open, for the audit:
- The old product name is in the User-Agents of the PSA sync (`LAN-NOC-PSA-Sync`), `lannoc_incidents.py` and `lannoc_visibility.py`, and in the default ticket subject *LAN NOC Alert*.
- Scripts look up page parts that nothing creates, so what hangs on them never shows: `v50-iso-slide` (`lannoc-automation.js`, `lannoc-viz.js`), `btn-export-json`, `inspector-body` and `settings-v33-qr-card` (`lannoc-infra.js`), `settings-backups-card` and `settings-updates-card` (`lannoc-insights.js`), `p17-reports-center-card` (`lannoc-msp.js`), `filter-category` and `search-input` (`lannoc-noc-plus.js`), `map-wrap` (`lannoc-rmm-console.js`), `btn-help-menu`, `v42-btn-wifi`, `v42-ssl-card`, `v46-canary-card` and `viz-overlay` (`lannoc-security.js`), `btn-noc-cmd` and `btn-noc-suite` (`lannoc-shell.js`). Some are only fallbacks; check each.
- `LanMapUI.confirm()` says *Confirm* and *Cancel* in English where a caller passes no texts of its own.

**After the last batch: audit of all batches.** Go through the earlier commits once more for what was missed: routes that a read-only user, a guest or a plain link can reach (GET routes that change something or show secrets above all), secrets in answers and exports, network calls while a lock is held, settings or fields lost in a move, answers that say "ok" after a failure, and behaviour that changed without a test. Batches 1–24 come first: from Batch 25 on, tests ran against the old code before each move. The router itself (`modules/core/lannoc_router.py`) is audited too, together with the gates in front of it in `serve_map.py`: path matching (prefix routes, trailing slashes, encoded or doubled characters) against the exact paths in the gate lists, the module switches, errors that reach the caller, body size and type, and the step-up and role helpers.

Audit progress:
- **Router and gates**: read, and every route compared with the gate lists. Fixed: the customer check of `/api/v56/rmm-agent/*` depended on the Content-Type (88 routes), `/api/v82` had 13 POST routes without a gate and an install route without a role, and eight lists and exports ignored the customers of the role. `tests/test_customer_scope_gates.py` guards all of it. RMM requests that name a session, rule, command, group, schedule, run or token are looked up in `lannoc_rmm_scope_gate.py`, which runs before the router; Quick Jobs, LAPS, CVE patches, policies, billing and portal links check their role and customers themselves. No GET route writes to the data folder when it is asked without parameters. Unexpected errors go to the server log and the caller gets `errServerLog` or `errNotANumber` instead of Python's text. The router and gate part is done. 164 places in 72 modules still catch errors themselves and pass the text on: look at them in each module's batch and use `lannoc_router.error_answer()` where the text can be Python's own.
- **Batch 1 (certificates, maintenance windows, CVE scan, LAPS) and patch rings**: read and tested with made-up data. Five checkers could not read a certificate that is self-signed or expired; they share `modules/core/lannoc_cert_info.py` now. Maintenance windows ended early, a group window matched nobody, and none of them held back endpoint tickets. The CVE list had three wrong entries and matched programs by a part of their name. LAPS works; it only refused account names with letters outside A–Z. Patch rings send nothing: the tab says so, and building them is on the roadmap. Tests: `test_cert_info`, `test_maintenance_endpoints`, `test_cve_matching`.
- **Batches 2 and 3 (policies, PSA, module switches, enterprise operations, ComStore)**: read, tested with made-up data and tried on the page. The scorecard read fields no agent sends, five flow blocks had no code behind them, ComStore ran Windows commands on Linux and macOS, invoices could bill a month twice, the configuration rules never saw a backup, and seven module switches hid nothing. Custom fields in scripts, patch policies with *Evaluate Now* and the hash chain of the compliance log work. Saved only, and labelled so on the page: tenancy, session recording, patch cache, lazy loading, PostgreSQL, M365 and EDR. Tests: `test_executive_scorecard`, `test_flow_endpoint_blocks`, `test_comstore_scripts`, `test_invoice_periods`.
- **Batches 4 and 5 (Audit and Stats cards, shutdown sequences, local AI)**: read, tested with made-up data and tried on the page. Of the 16 features, 3 worked as described (cable book, change log, ping matrix) and 13 only in part. A live shutdown never ran: it called a function that does not exist, and the answer still said "ok". Watchdogs and linked sites were only asked when someone pressed the button, the canary trap stayed closed after a restart, camera discovery and the traffic list were always empty, and the CVE list named devices by a part of their name. SMART, PoE and the firewall matrix showed made-up values. All fixed. No real SSH shutdown, UPS or camera has been tried. Tests: `test_canary_cve`, `test_shutdown_seq`, `test_services_and_sites`.
- **Batches 6 and 7 (NetFlow, switch ports, rack sensors, internet lines, offsite backup, plugins, war room, remote edge, tickets, status pages, standby servers, reports)**: read, tested with made-up data and tried on the page. The passwords of the offsite backup went to every signed-in user, and so did the ZIP that holds them. Locks in the war room stopped nobody. The multi-WAN lines were only checked when someone pressed the button. Unknown values showed as 100 %, 0 ms or online. *Bounce PoE* never did anything and is gone. Linux and Windows installers left out the standby servers, so those agents had nowhere to move. All fixed. Not tried with real equipment: a NAS, SFTP, Google Drive, Shelly and SNMP sensors, and an agent changing servers. Locks are checked by the power buttons, endpoint restarts and bulk restarts, and by flows and self-healing (`modules/automation/lannoc_automation_locks.py`), which skip a locked device. Test: `test_automation_locks`. Tests: `test_offsite_backup_routes`, `test_tickets_and_status_pages`, `test_device_locks`, `test_internet_lines`, `test_rack_sensors`, `test_netflow_switch_saved`.
- **Batches 8 and 9 (branding, helpdesk tickets, IT Glue, Wi-Fi channels, presence, spot price, TLS and SSH check, NetBox / Snipe-IT, sounds, advisor, subnet planner, power cuts, assets, self-healing, site agent, Alert Routing, IPAM, LLDP, change feed)**: read, tested in both directions against made-up services and tried on the page. The download of the site agent put the site name into the script unchecked, and the script did not check the server's certificate. Three features never did what they said: *Alert Routing* sent only its test message, *LLDP / CDP* never asked a switch, and the CMDB sync wrote nothing anywhere. IT Glue counted devices as synced without a key, helpdesk tickets were neither opened by outages nor closed by recoveries, and self-healing said it had worked when it had not. All fixed. The CMDB card is a comparison now, because that is what it can do. Not tried with the real thing: Zendesk, Jira, Zoho, Zammad, IT Glue, NetBox, Snipe-IT, Home Assistant webhooks, LLDP on real switches, and the site agent on a real Linux box. Tests: `test_site_alerts`, `test_alert_followup`, `test_ipam_lldp`, `test_ops_advisor`, `test_psa_and_itglue`, `test_crypto_cmdb_audio`, `test_wifi_presence_spot`.
- **Batches 10 and 11 (flow builder and scheduler, approvals, SSH keys, console, Wake-on-LAN, backup check, restore drill, syslog rules, quarantine, client networks, JSM Assets, replacement forecast, power cost, PrusaLink)**: read, tested with made-up data and tried on the page. The backup check called a backup good because it was switched on, or because a file was new. *Quarantine* blocked nobody, *workspaces* switched nothing, and *JSM Assets* said devices were ready without settings. Syslog and trap rules were saved but never compared with a message. The replacement forecast read a place where nothing is saved. A flow with several triggers ran the branches of all of them, a trigger during the pause between runs was lost, and the 26th flow pushed the oldest one out without a word. All fixed; the first three now say what they do and don't do. Not tried with the real thing: an SSH server, Atlassian, a 3D printer and Wake-on-LAN on real devices. SSH still accepts a new host key without asking (roadmap). Tests: `test_flow_engine`, `test_ssh_keys_console`, `test_syslog_rules`, `test_backup_audit`, `test_jsm_assets`, `test_automation_live_routes`.
- **SSH on a real Windows Server 2025**: key vault, console, saved keys, flow blocks and a shutdown step were run against one, with commands that only read. Four faults that made-up data had not shown are fixed in `run_remote_script` (long scripts, XML errors, `param` scripts, exit codes), and shutdown steps work without bash. Not tried: a real shutdown. Tests: `test_ssh_keys_console`.
- **Batches 12 and 13 (Business Mode, flow webhooks, secrets bridge, riser links, mobile page and alerts)**: read, tested with made-up data on SQLite and tried on the page. Of the 12 features, 2 worked as described (connection test, own settings), 9 only in part, and browser alerts not at all. In Business Mode every map change made by the server itself was lost, because it went to the file while the map was read from the database. Turning Business Mode on too early locked everyone out, and setting the admin password the way the card told took the admin's rights away. Read-only users could read accounts, sessions and webhook secrets. Two of the three alert switches did nothing, and browser alerts were never shown. Not tried: real PostgreSQL, MySQL and SQL Server, a real Vault, Bitwarden or 1Password, and a notification in a real browser. Tests: `test_business_mode_routes`, `test_business_mode_map`, `test_page_alerts`, `test_automation_routes`.
- **Batch 14 (ARP guard, path tracer, inbox, runbooks, Docker port map, racks, Wake-on-LAN schedules)**: read, tested with made-up data and tried on the page. The path tracer read `edges` while the map stores `links`, and the old test used a map with `edges`, so it passed. The ARP guard could not read what Linux prints and called that clean. The Docker port map looked for map devices nothing creates; it is now `build_port_map()` in `lannoc_containers.py`, from the data of the containers card. A schedule was missed when the scheduler loop was busy during its minute, and one broken entry stopped everything after it in the loop. The compliance pack checked github.com and cloudflare.com; it now takes the tracked certificates. Removed because nothing used them: `/api/v42/ssl`, `/api/v42/ssl/targets`, `/api/v42/docker-map` and the old speed test functions. MAC addresses of a map device: use `node_macs()` and `clean_mac()` from `lannoc_common.py`. Left: the default rack is called "Main Homelab Rack" in every language, and devices can still be dragged on top of each other in the rack. Not tried: a real Linux server, a real Docker host, waking a real computer. Tests: `test_watchtower_rack_wol_routes`.
- **Batch 15 (network probe, NetBrain, containers, mesh ping, iperf3, expiry calendar)**: read, tested with made-up data, tried on the page, and the real probe script enrolled and reported to a test server over loopback. A probe's device is found by MAC first; by address only when one of the two has no MAC, and never a device of another probe (`_MapIndex` in `lannoc_probe_netbrain.py`). Devices behind a probe carry `agentSeen` and `agentEvery`, so `seen_by_agent()` keeps them out of the local scan for three reports. New router service `device_status_changed(node, now)`: history, critical alert and paging for a device another site reported; the site agent uses it too. The scan stores `certDaysLeft` and `latencyMs`; the service check and the history read other names, so certificate alerts never came. `build_expiry_calendar()` read two files nothing writes. NetBrain has one check for the answers of the sidecar and the AI, and suggests only for devices without a type. The sidecar claimed an NPU engine but has fixed rules. Found on the way: a flow test failed every night between 22:00 and 07:00, because it used the default hours of the time window. Left: the reason Docker or Kubernetes gives for an error is in English. Not tried: a probe on Linux or a Raspberry Pi, a real Kubernetes cluster, a real iperf3 run, a real local model. Tests: `test_remote_probe`, `test_netbrain`, `test_probe_container_nettools_routes`.
- **Batch 16 (Ansible, Syncro / Datto, Google Cloud, Docker and Proxmox actions, LLDP, status page)**: read, tested with made-up services, and tried on the page. Of the 8 features, Docker actions, tunnels and the port matrix mostly worked, Ansible, Syncro / Datto, Google Cloud and LLDP in part, Proxmox actions not at all, and the Kuma part of the status page showed nothing. Proxmox read `settings["proxmox"]`, which nothing saved: `/api/v37/proxmox/config` saves it now, for the quick actions, flows and self-healing. Two settings cards opened empty and wiped what was saved. `/status` is made by `build_status_page_html()`; the second page maker in `lannoc_status_page.py` that knew the title and Kuma was never called and is gone. New shared helpers: `Remembered` in `lannoc_common.py` keeps good answers of an outside service for a while, and `LanMapCore.setPlaceholder()` changes a placeholder without the translator putting the old one back. `MAP_WRITE_POST_PATHS` in `serve_map.py` holds the routes that need only *map:write*. Left: reasons an outside service gives are in its own language, and `/status` can be opened without signing in, by design. Not tried: a real Ansible, Semaphore, AWX, Syncro, Datto, Google Cloud, Proxmox or Uptime Kuma, and LLDP on a real switch. Tests: `test_outside_consoles`, `test_ansible_rmm_gcp_lldp_status_routes`, `test_ipam_lldp`.
- **Batch 17 (TrueNAS pools, port baseline, map notes, VPN mesh, digest, AI cards, vendor integrations, syslog and traps, cable tracer, address conflicts, firmware)**: read, tested with made-up devices and data, and tried on the page. Of the 15 features, TrueNAS pools, Home Assistant power, the VPN card, AI flow building and syslog mostly worked; the port baseline, map notes, executive summary, vendor clients, traps, tracer and address conflicts in part; the map query, import matcher, firmware check and the incident report without a model did not do what they said. `fetch_truenas_pools()` never falls back to `http://`. `poll_if_due()` in `lannoc_device_poll.py` runs from the scheduler loop in `serve_map.py`, in its own thread, and polls the Proxmox of the settings as well. `LanMapApp.highlight(ids)` dims every other device on the map; `null` ends it. `/api/v29/annotations` takes `{put}` or `{remove}` for one note besides the whole list, and needs only *map:write*. `_read_trap()` in `lannoc_syslog_traps.py` decodes traps of version 1 and 2c with the decoder of `snmp_client.py`. A text without a model holds only recorded facts; `writtenBy()` on the page tells who wrote it. Left: the incident report is in English unless a model writes it, version 3 traps cannot be read, reasons a device gives for an error are in its own language, and the firmware list is short and kept by hand. Not tried: real Netgear, Linksys, ZTE, Huawei, FortiGate, Kasa and HomeKit devices, a real trap sender, a real model. Tests: `test_ai_reports_import_and_map_query`, `test_vendor_clients_and_polling`, `test_network_checks_and_traps`, `test_noc_v29_v35_v51_routes`.
- **UniFi (sign-in with an API key, neighbours, nearby Wi-Fi)**: `lannoc_unifi.py` reads consoles for the router sync, both LLDP routes and the Wi-Fi channel view. An API key is saved as the password with the user name `api-key`, which the page shows as empty; it is sent only to the console and follows no redirect. A cloud key from unifi.ui.com gets a 401; an account with two-factor sign-in gets a 499 from `/api/auth/login` once the password is right. UniFi's `rssi` is the distance to the noise, `signal` is in dBm. Tried read-only on a real UniFi Express 7 (Network 10.6): sign-in with a key and with a local admin, a refused password, clients, traffic, nearby Wi-Fi and one LLDP neighbour with its port. Its SNMP did not answer. Not tried: a console with several switches or sites, and the older controller. Test: `test_unifi_console`.
- **Addresses of map devices, everywhere**: maps keep addresses in `ips`, but many places read only `ip`, so what looked a device up by address did not find it: the *Device Offline* trigger of flows, self-healing rules, presence, TLS and crypto checks, ARP baseline, rogue devices, DNS check. Use `first_node_ip()` and `node_ips()` from `lannoc_common.py`, and `LanMapCore.nodeIp()` on the page. Test: `test_node_addresses`.
- For the automation batches: *Wait Until Service Recovers* (`logic_rmm_wait`) looks once and does not wait. For `lannoc_rmm_agent.py`: `updates_scanned_at` keeps the time of the first scan when the agent itself reports updates, so *Checked* can show an old date.
- `check_tenant_access()` in `lannoc_enterprise_ops.py` is only called by tests: the co-managed scopes limit nobody. Build it on the RMM roles or remove the tab.

The audit also reads these files whole (asked for by Jonne), not only the routes that moved. Most of them now mainly re-export; for those, read the modules that were split out of them as well (listed under step 3):

- [ ] `modules/rmm/lannoc_rmm_agent.py`
- [ ] `modules/rmm/lannoc_rmm_features.py`
- [ ] `modules/rmm/lannoc_msp.py`
- [ ] `modules/automation/lannoc_automation.py`
- [ ] `modules/map/lannoc_visibility.py`
- [ ] `modules/core/lannoc_core_features.py`
- [ ] `modules/automation/lannoc_ops_features.py`
- [ ] `modules/automation/lannoc_ops.py`
- [ ] `modules/map/lannoc_telemetry.py`
- [ ] `modules/map/lannoc_services.py`
- [ ] `modules/map/lannoc_guest_wifi.py`
- [ ] `modules/core/lannoc_tls.py`
- [ ] `modules/automation/lannoc_noc_features.py`

**After that audit, a task of its own: do any of these 13 files still need splitting?** (Asked for by Jonne.) Decide it file by file once the file has been read whole, and write the result here, so the splits can be planned as separate batches:

- A file that only re-exports stays as it is, or goes away once nothing imports from it any more.
- A file that still holds several features is split into one module per feature, by the rules in [MODULE-LAYOUT.md](MODULE-LAYOUT.md). List each new module with what moves into it.
- A split moves code only. What the audit finds is fixed in its own commit, before or after the move.

Size on 2026-12-22, before the audit:

| File | Lines | Functions and classes of its own | Split? |
| --- | ---: | ---: | --- |
| `modules/rmm/lannoc_rmm_agent.py` | 8,108 | 201 | to decide |
| `modules/rmm/lannoc_rmm_features.py` | 329 | 8 | to decide |
| `modules/rmm/lannoc_msp.py` | 222 | 2 | to decide |
| `modules/automation/lannoc_automation.py` | 4,322 | 171 | to decide |
| `modules/map/lannoc_visibility.py` | 820 | 37 | to decide |
| `modules/core/lannoc_core_features.py` | 396 | 11 | to decide |
| `modules/automation/lannoc_ops_features.py` | 215 | 3 | to decide |
| `modules/automation/lannoc_ops.py` | 746 | 17 | to decide |
| `modules/map/lannoc_telemetry.py` | 89 | 0 | to decide |
| `modules/map/lannoc_services.py` | 452 | 5 | to decide |
| `modules/map/lannoc_guest_wifi.py` | 1,609 | 45 | to decide |
| `modules/core/lannoc_tls.py` | 1,424 | 44 | to decide |
| `modules/automation/lannoc_noc_features.py` | 175 | 3 | to decide |

**After the audit: the API reference page in the manual.** The paths have stopped moving by then, and the audit may still change who can call a route. Every `/api/...` route with its method, what it does, who may call it and its module, generated from the `ROUTES` tables, with a test that fails when a route has no description. Details in [ROADMAP.md](ROADMAP.md).

### Step 5 — Split the UI
First pilot: **context-aware help (?)**. Today the button, modal, guide search, context detection and one central topic table for every feature sit in the middle of `modules/map/lannoc-infra.js` (about 300 lines). Move it to `modules/core/lannoc-help.js` (a shared service like the shell and i18n, so no folder of its own and no module switch) and let each feature register its own topic, e.g. `LanNocHelp.register("dns", {title, bullets, links, isActive})`. Then a switched-off or not-yet-loaded module's help disappears from the modal and the guide search, and a new feature brings its own help. Translation keys stay as they are. Topics to write at the same time are listed in [ROADMAP.md](ROADMAP.md) under *Each module brings its own help*, starting with the Private CA root key backup.

1. Move the inline JavaScript out of `network-map.html` into feature files (the HTML keeps markup only). Same for the inline CSS into `css/` files per area (this is when a `css/` folder starts to make sense).
2. Add `modules/core/lannoc-features.js` (`LanNocFeatures.register`, `ensure(id)`).
3. Split the big UI files by tab or card: `rmm-console`, `infra`, `live`, `automation`, `pro`, `insights`, `security`, `media`, `rmm-extensions`, `msp`, `noc-plus`. Each piece registers instead of mounting at load.
4. Test each tab in the browser after each split (no console errors, cards mount, actions show their messages, language switch re-renders).

### Step 6 — Real lazy loading
- The loader reads `FRONTEND_BUNDLE_MANIFEST`, loads a feature's script on first open, and skips features whose switch is off.
- The service worker caches loaded feature scripts so offline use still works.
- Measure first-load size before and after; put the real numbers (not estimates) in the manifest and the release notes.

---

## 4. Rules for every step

- **No behaviour changes inside a split.** Moving code and changing what it does are separate commits. Bugs found while moving are reported (and fixed in their own commit).
- **No route, setting key, storage file or translation key is renamed** during a split. Old Python names stay importable through re-exports.
- **Tests:** full suite + route inventory every commit; new tests for the moved feature use synthetic data, in both directions for anything that reads and writes.
- **Browser check** for every step that touches UI.
- **One grab bag in flight at a time.** Two people splitting the same file means merge pain; say in the commit or chat which file you are on.
- Update the "known grab bags" list in MODULE-LAYOUT 5.2 as files are finished.

## 5. Not in this plan

- `modules/rmm/lannoc_rmm_agent.py` (7,410 lines) is the RMM server core and the most security-sensitive file. Split it last, separately, after the router has proven itself, with a security review.
- The downloadable agent scripts (`lannoc-agent.py`, `lannoc-rmm-agent.py`) and the Rust agent: they are separate programs.
- Renaming the old `v87…`-style translation keys: 31 packs of churn for no user-visible gain. New features use feature prefixes.

## 6. Rough size

| Step | Size |
|---|---|
| 0 Safety net | small |
| 1 Router + 2 pilots | small–medium |
| 2 Merge duplicates (8 features) | medium; may need decisions |
| 3 Split 9 grab bags | large; many small commits |
| 4 Empty the if-chain | large; mechanical |
| 5 Split the UI | large |
| 6 Lazy loading | medium |

Steps 0–1 are worth doing first and together. They make every later step safer, and they already make DNS Zones a fully switchable module.
