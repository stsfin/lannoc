# Z9 Control Center — Module Split Plan

How we turn the grab-bag files into feature blocks that line up with the module switches, so a switched-off module is really off and its code is never loaded. The rules every step follows are in [MODULE-LAYOUT.md](MODULE-LAYOUT.md), section 5. This file is the order of work.

Written 2026-12-21. Numbers are from that day; re-measure before starting a step.

---

## Progress

| Step | Status |
|---|---|
| 0 Safety net ✅ | Done: `tests/test_inventory.py` (976 routes in `tests/route_inventory.txt`, page assets, every project import). |
| 1 Router + pilots ✅ | Done: `modules/core/lannoc_router.py`; DNS Zones (11 routes, switch `dns_zones`) and Guest Wi-Fi (7 routes, always on) moved. |
| 2 Merge duplicates ✅ | Done. Config backup done (`modules/automation/lannoc_config_backup.py`, 10 routes on router). Speedtest done (`modules/automation/lannoc_wan_speedtest.py`, 9 routes on router; one-time move of `isp-speed.json` and `v42SpeedHistory`). NetFlow done (`modules/map/lannoc_netflow.py`, 9 routes on router). Docker socket helper done (`lannoc_common`). Maintenance windows done (NOC card, RMM calendar, Ops Advisor card and RMM agent windows in one store, `modules/rmm/lannoc_maintenance.py`). VPN done (key store on `vpnMesh`, one peer lookup in `modules/integrations/lannoc_vpn_peers.py`). Incident timeline done (runbook card incidents moved into `incidents.json`). Time travel done (`modules/map/lannoc_time_travel.py`, one diff over snapshots, Git backup commits and the live map, 4 routes on router). |
| 3 Split grab bags ✅ | **Done (9/9).** All 9 Python grab bags split into 55 dedicated feature modules (<1,000 lines each) with full compatibility re-exports. |
| 4 Empty `serve_map.py` ✅ | **Done**, moved and read through (Batches 36–39 shipped in v5.26.0). Every `/api/...` route lives on `ROUTER`: **167 feature modules / 953 routes** (882 moved in Step 4 Batches 1–39), and the second if-chain, `modules/rmm/lannoc_rmm_routes.py`, is deleted. `serve_map.py` is 6,660 lines; the only exact `if path == "/api/..."` check left is a permission gate (`map:write` for saving the map). |
| 5 Split the UI ✅ | **Done (17/17)**: the safety net and all 17 batches, see [Step 5](#step-5--split-the-ui). |
| 6 Lazy loading ✅ | Done: all 10 batches. The start went from 443 files and 1,412 KB (compressed) to 181 files and 658 KB. See [Step 6](#step-6--real-lazy-loading). |
| 7 Go through the *Also noticed* lists ✅ | **Done (2026-12-27)**: all 22 *Also noticed* lists audited; security, loop/TLS/router, backend, UI, and i18n bugs fixed with tests in dedicated commits; feature-sized items moved to `ROADMAP.md`. |

**Module switches on routes.** The router enforces every switch that a `ROUTES` entry names. So an entry only names one when every card and panel that calls the route hides with it: the cards outside a module's own tab are listed in `MODULE_CARDS` in `lannoc-modules.js`. A route that several parts of the page use names `None`. When all switches were first enforced, the *SMB IT* profile lost the war room, and with *RMM* off nothing could be confirmed any more.

**Broken imports found by step 0.** Fixed: `resolve_secret` (secret references now resolve through `lannoc_secret_refs.resolve_secret`), `add_change_request` (switch-port actions reach the change log) and `query_ollama_copilot` (post-mortems use `chat_ai_copilot`). Still open, listed in `KNOWN_BROKEN_IMPORTS` in `tests/test_inventory.py`:
- `run_remote_console` from `lannoc_automation` (`lannoc_visibility.py`): never defined, so the shutdown sequencer's SSH steps always fail. The NOC config backup already runs commands over SSH (`backup_device_config`), so a fix can reuse that code.

## 1. Where we are

**The server is one file.** `serve_map.py` is 16,270 lines. `do_GET` and `do_POST` together are about 10,000 of them, with 820 `if path == …` checks. Only one sub-router exists (`handle_v59_v60_get/post` in `modules/rmm/lannoc_rmm_routes.py`). Every feature's routes live in this one chain, so no feature can be switched off on the server side.

**The big modules are sorted by release, not by feature.** Their sections are headed "v2.3.0 Extended Features", "Phase 19.2 to 19.8", "v4.0 …", each holding unrelated things (syslog, rack power, DNS explorer and EOL tracking in one section).

| File | Lines | Holds |
|---|---|---|
| `modules/rmm/lannoc_rmm_agent.py` ✅ | 7,410 | RMM server core (agents, jobs, groups, permissions). **Split** in batch 10, in [nine steps](#read-lannoc_rmm_agentpy). 52 lines are left, which only pass the old names on |
| `modules/rmm/lannoc_rmm_features.py` ✅ | 3,931 | ~35 features: file browser, registry editor, app catalog, USB guard, FileVault escrow, DNSBL, rogue DHCP, SNMP traps, NetFlow, VLAN audit, portal, SSO/passkeys, warranty, runbooks, floorplan, push, Intune… |
| `modules/rmm/lannoc_msp.py` ✅ | 3,823 | Branding, ticketing integrations, IT Glue, probe hub, plugin SDK, war room, edge ring, PSA webhooks, config backup, status pages, AI correlator, HA failover, reports, omni-search, billing, power scheduler, offline updater… |
| `modules/automation/lannoc_automation.py` ✅ | 3,298 | Flow builder (mostly one feature, fine to keep large for now) |
| `modules/map/lannoc_visibility.py` ✅ | 3,221 | ~30 features: TLS watchtower, rogue DHCP, speedtest, Docker ports, time travel, chaos sim, compliance pack, DNSBL, config drift, reverse-proxy map, shutdown sequencer, endpoint watchdog, patch panel, Ollama copilot, firewall matrix, canary ports, CVE radar, federation, cameras, SMART, IPv6, ITIL log, PoE planner… |
| `modules/core/lannoc_core_features.py` ✅ | 2,632 | ~25 features: vendor polling, syslog, cable tracer, DHCP/DNS explorer, config backups, EOL, Docker/K8s, rack designer, WoL groups, iPerf, expiry calendar, VPN overlay, ISP SLA, VLAN audit, NetFlow, update checker, health score, change history, migration bundle, AdGuard/Pi-hole, incident timeline, TrueNAS… |
| `modules/automation/lannoc_ops_features.py` ✅ | 2,333 | AWS/Cloudflare, public IP monitor, smart plugs, Tailscale mesh, OIDC helper, TOTP, Docker/Proxmox actions, site agent receiver, alert routing, LLDP, status page, config diff, BGP overlay, health advisor, CIDR planner, maintenance windows, asset register, self-healing rules… |
| `modules/automation/lannoc_ops.py` ✅ | 2,291 | Image store, WAN latency monitor and shared helpers (auth already moved to `core/lannoc_auth.py`) |
| `modules/map/lannoc_telemetry.py` ✅ | 2,068 | NetFlow, switch port control, rack sensors, ISP evidence pack, PSU planner, cloud backup, multi-WAN, replay clips, demo builder, packet capture, private CA, app patching, traceroute, speedtest, IPAM |
| `modules/map/lannoc_services.py` ✅ | 1,444 | Backups, history store, alert dispatcher, MAC lookup |
| `modules/map/lannoc_guest_wifi.py` ✅ | 1,390 | Guest Wi-Fi (one feature, fine) |
| `modules/core/lannoc_tls.py` ✅ | 1,195 | TLS (one feature, fine) |
| `modules/automation/lannoc_noc_features.py` ✅ | 1,017 | Port scanner, latency history, rogue MAC, SNMP counters, Slack/Pushover, maintenance windows, UPS-MIB, Proxmox, config backups, saved views |

**The same feature is often built more than once.** Matching on function names finds these overlaps (to be confirmed by reading, step 2):

| Feature | Found in |
|---|---|
| NetFlow / top talkers ✅ | `security/lannoc_net_audit` (v25), `map/lannoc_netflow_switch` (v52), `security/lannoc_net_sensors` (v59). **Merged** into `map/lannoc_netflow.py`: one collector, three views, flows saved to `netflow_talkers.json`, 9 routes on router. |
| Speedtest ✅ | `automation/lannoc_wan_speedtest` (canonical), `automation/lannoc_ops` (`/api/isp-speedtest` + Speedtest Tracker), `map/lannoc_visibility` (`/api/v42/speedtest`). **Merged.** Not a duplicate: `map/lannoc_telemetry` (`v52_isp_sla.json` is ISP outage evidence / Multi-WAN probes / traceroute). |
| Config backup ✅ | `noc_features` + `core_features` (scheduler), `ops_features` (v39 panel), `msp` (v57 API). **Merged.** Not duplicates after all: `visibility` config drift (watches device details on the map), `rmm_features` golden templates and `rmm_fleet` admin drift (RMM agents). |
| Maintenance windows ✅ | `automation/lannoc_incidents` (NOC card, now in `rmm/lannoc_maintenance`, `/api/noc/maintenance`) and `rmm/lannoc_maintenance` (v56 calendar) shared `maintenance_windows.json` in two formats. **Merged** onto the v56 format in `rmm/lannoc_maintenance.py`: device scope (IP / ID / CIDR) and local-time windows added, old NOC rows converted on first read, both cards edit the same windows. The Ops Advisor's windows (`v40Maintenance` in settings, new **name** scope) and the RMM agent's weekly windows (RMM state) moved in too, once at startup; automation flows, config drift, status pages and the agent schedule read the one store. |
| Time travel / topology diff ✅ | `security/lannoc_watchtower_arp` (v42, Git backup commits vs live) and `rmm/lannoc_warranty_wiki` (v60, saved snapshots; split up in Batch 36). **Merged** into `map/lannoc_time_travel.py`: both stores kept, one diff engine, one picker over live map, snapshots and Git commits; both entry points render the same view. |
| VPN overlay (WireGuard / Tailscale) ✅ | `security/lannoc_net_audit` (overlay card) and `integrations/lannoc_vpn_mesh` (VPN Mesh) each kept a Tailscale API key. **Merged** onto `vpnMesh` in settings (`lannoc_vpn_mesh.vpn_overlay_tailscale_config` / `save_vpn_overlay_config`); the old `vpnOverlay` key moves once at startup, except when VPN Mesh is set up for Headscale/NetBird. Peer discovery is **merged** too: one lookup in `integrations/lannoc_vpn_peers` with one online rule, used by the overlay card, VPN Mesh, the map's VPN sync and the VPN inventory (3 routes on router). |
| Incident timeline ✅ | `automation/lannoc_incident_log` (v28 card, `incidents.json`), `security/lannoc_watchtower_arp` (v42 runbook incidents, `v42Incidents` in settings). **Merged**: the runbook card's incidents moved once into `incidents.json` at startup; the card reads and writes the incident log. Not duplicates: `map/lannoc_device_uptime` (NOC up/down events, `node_state_events.json`), `map/lannoc_visibility` (v49 post-mortem generator). |
| `_UnixHTTPConnection` (Docker socket) ✅ | `integrations/lannoc_containers`, `integrations/lannoc_docker_actions`. **Merged** into `core/lannoc_common.UnixHTTPConnection`. |

**The UI has the same shape.** `network-map.html` holds about 270 KB of inline JavaScript and 26 KB of inline CSS. The largest scripts are `rmm/lannoc-rmm-console.js` (7,833 lines), `map/lannoc-infra.js` (6,401), `map/lannoc-live.js` (4,682, gone since batch 8), `automation/lannoc-automation.js` (3,705) and `map/lannoc-pro.js` (2,711). Every script loads on every page view, whatever the module switches say.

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

**Before the removals and splits that came out of the audit (decided 2026-12-24)**

1. Finish the *Fix first* points of the files that were read. **Done** on 2026-12-25.
2. Push, merge to `main` and release, so that the fixes are out before any code moves. **Done** on 2026-12-25 (v5.32.0).
3. Then the removals and splits, `telemetry` first and `lannoc_rmm_agent.py` last. **Started**, see the batches below.

**Batches of the removals and splits**

- [x] **Split batch 1: `lannoc_telemetry.py`** (2026-12-25)
  - *Removed*: `map/lannoc_telemetry.py` (89 lines). What imported from it now takes the names from the real modules. `serve_map.py` no longer imports 21 names that it did not use.
  - *Split*: 4 modules into 8.
    - `map/lannoc_netflow_switch.py`: `map/lannoc_switch_port_notes.py`. The six old NetFlow names in it are gone.
    - `map/lannoc_ipam_tools.py`: `map/lannoc_subnet_planner.py` (only the calculator so far), `map/lannoc_stale_addresses.py`, `map/lannoc_dns_zone_export.py`.
    - `map/lannoc_demo_replay.py`: `map/lannoc_replay_clip.py`, `map/lannoc_demo_map.py`.
    - `automation/lannoc_isp_multiwan.py`: `automation/lannoc_isp_evidence.py`, `automation/lannoc_multi_wan.py`. The minute check in the second one also takes the samples of the first.
  - *How it was checked*: every function that moved was compared with the one from before, and all are the same. The list of routes did not change, and all tests pass.
  - *Left*: the background loop in `serve_map.py`. It changes what the program does, so it is not part of a split.
- [x] **Split batch 2: `lannoc_rmm_features.py` and `lannoc_msp.py`** (2026-12-25)
  - *Removed*: both files. What imported from them now takes the names from the real modules. `serve_map.py` no longer imports 50 names that it did not use, and `_queue_agent_cmd()` no longer has a door for a test.
  - *One helper instead of 12 copies*:
    - `_mask()` is now `secret_hint()` in `core/lannoc_common.py`.
    - `_resolve_secret()` is gone. The places that used it call `resolve_secret()` in `automation/lannoc_automation.py`, which does the same.
  - *Split*: 5 modules into 14, plus one that grew.
    - `rmm/lannoc_msp_ops.py` and `core/lannoc_ha_reports.py`: `rmm/lannoc_tickets.py`, `core/lannoc_status_pages.py`, `core/lannoc_standby_servers.py`, `core/lannoc_ui_visibility.py`, `core/lannoc_scheduled_reports.py`. The file and the lock they share are in `core/lannoc_enterprise_store.py`.
    - The baselines and the drift check of config backups went from `rmm/lannoc_msp_ops.py` to `automation/lannoc_config_backup.py`, which no longer calls itself through two other files.
    - `core/lannoc_branding_psa.py`: `core/lannoc_branding.py`, `integrations/lannoc_helpdesk.py`, `integrations/lannoc_itglue.py`.
    - `integrations/lannoc_probe_netbrain.py`: `integrations/lannoc_probe_hub.py`, `integrations/lannoc_netbrain.py`.
    - `core/lannoc_plugins_warroom.py`: `core/lannoc_plugins.py`, `automation/lannoc_warroom.py`, `integrations/lannoc_remote_edge.py`.
  - *How it was checked*: every function that moved was compared with the one from before, and all are the same. The list of routes did not change, and all tests pass.
  - *Security review of the probe tokens*: nothing found. The enrollment token works once, only hashes are kept, the list does not show them, and a revoked probe is refused.
  - *Fixed besides*: two tests of the scheduled report could fail when the server's own minute loop ran at the same moment.
  - *Left*:
    - `lannoc_itglue.py` uses the small HTTP helper of `lannoc_helpdesk.py`, and `lannoc_netbrain.py` the map save of `lannoc_probe_hub.py`.
    - `_queue_agent_cmd()` still answers with the bare English error text.
- [x] **Split batch 3: `lannoc_noc_features.py` and `lannoc_ops_features.py`** (2026-12-25)
  - *Removed*: both files. What imported from them now takes the names from the real modules. `serve_map.py` no longer imports 33 names that it did not use. The Slack and Pushover senders in `lannoc_incidents.py`, which nothing used, are gone too.
  - *Moved*:
    - Fetching a device configuration is in the new `automation/lannoc_config_capture.py`.
    - The list, the comparison and the one-time move of the old file are in `automation/lannoc_config_backup.py`.
  - *Shared helpers*:
    - `_http_json()` of the sign-in module is now `fetch_json()` in `core/lannoc_common.py`, without its door for tests.
    - `_ssl_ctx()` of the cloud module is gone. `make_ssl_ctx()` does the same.
  - *Split*: 9 modules into 28, plus three that grew.
    - `automation/lannoc_ops_advisor.py`: `automation/lannoc_health_advisor.py`, `automation/lannoc_executive_report.py`, `automation/lannoc_self_healing.py`, `map/lannoc_power_outage.py`, `map/lannoc_split_dns.py`, `map/lannoc_asset_register.py`.
    - `map/lannoc_ipam_lldp.py`: `map/lannoc_ipam.py`, `map/lannoc_ping_matrix.py`, `map/lannoc_change_feed.py`, `map/lannoc_neighbour_links.py`, `map/lannoc_routing_tunnels.py`, `map/lannoc_port_matrix.py`, `core/lannoc_qr_code.py`.
    - `core/lannoc_sso_totp.py`: `core/lannoc_sso.py`, `core/lannoc_totp.py`.
    - `integrations/lannoc_cloud_hybrid.py`: `integrations/lannoc_cloud_accounts.py`, `integrations/lannoc_smart_plugs.py`, `map/lannoc_public_ip.py`.
    - `automation/lannoc_site_alerts.py`: `automation/lannoc_site_agents.py`, `automation/lannoc_alert_routing.py`.
    - `integrations/lannoc_mesh_actions.py`: `integrations/lannoc_vpn_mesh.py`, `integrations/lannoc_docker_actions.py`, `automation/lannoc_digest_preview.py`.
    - `map/lannoc_status_page.py`: itself, `integrations/lannoc_uptime_kuma.py`.
    - `automation/lannoc_incidents.py`: `map/lannoc_device_uptime.py`.
    - `map/lannoc_saved_views.py`: itself, `core/lannoc_guest_links.py`.
    - Grown: `rmm/lannoc_maintenance.py` (the two older maintenance APIs), `map/lannoc_subnet_planner.py` (the subnet planner), `integrations/lannoc_proxmox.py` (its settings and actions).
  - *How it was checked*: every function that moved was compared with the one from before. All are the same, except that the maintenance functions now call their own module directly. The list of routes did not change, and all tests pass.
  - *Security review of single sign-on and 2FA*:
    - One weak spot: a step-up through single sign-on was accepted when the provider doesn't say when the user signed in. **Fixed** on 2026-12-25.
    - Nothing else that is new. That an account was found by its name only was on the roadmap already. **Fixed** on 2026-12-25 too (`test_sso_security`).
  - *Left*:
    - The three ways to compare saved configurations are in one module now, but still three functions.
    - `lannoc_public_ip.py` uses the small HTTP helper of `lannoc_cloud_accounts.py`.
    - The guest links moved in the same commit as the other modules, not on their own as planned.
- [x] **Split batch 4: `lannoc_services.py` and `lannoc_core_features.py`** (2026-12-25)
  - *Kept*: `map/lannoc_services.py` is now only the service check. It no longer passes on 23 names of other modules. The text for expiring certificates and domains is in `core/lannoc_cert_info.py`.
  - *Removed*: `core/lannoc_core_features.py`. What imported from it now takes the names from the real modules. The old class `NetFlowCollector` is gone too: the bandwidth card asks `map/lannoc_netflow.py` directly.
  - *Moved*:
    - The backup schedules are in the new `automation/lannoc_config_schedules.py`.
    - The migration bundle, and what counts as a secret in it, is in the new `core/lannoc_settings_bundle.py`.
    - The update check is in `core/lannoc_self_update.py`, beside the other one.
  - *Split*: 5 modules into 16.
    - `integrations/lannoc_dns_ha_truenas.py`: `integrations/lannoc_dns_blockers.py`, `integrations/lannoc_truenas_pools.py`, `integrations/lannoc_ha_power.py`.
    - `map/lannoc_network_tools.py`: `map/lannoc_path_trace.py`, `map/lannoc_dhcp_dns_check.py`, `map/lannoc_firmware_age.py`, `map/lannoc_iperf3.py`, `map/lannoc_expiry_calendar.py`.
    - `security/lannoc_net_audit.py`: `automation/lannoc_isp_uptime.py`, `security/lannoc_vlan_audit.py`, `security/lannoc_port_baseline.py`.
    - `map/lannoc_health_history.py`: `map/lannoc_health_score.py`, `map/lannoc_device_history.py`, `map/lannoc_annotations.py`.
    - `map/lannoc_rack_wol.py`: `map/lannoc_racks.py`, `automation/lannoc_wake_schedules.py`.
  - *How it was checked*: every function that moved was compared with the one from before, and all are the same except for where they import from. The list of routes did not change, all tests pass, and the moved routes were called on a running server with synthetic devices.
  - *Security review of the migration bundle*: nothing new. Passwords leave only after a fresh confirmation, and a saved password never goes to an address that comes from the file. The three gaps [found before](#read-lannoc_core_featurespy) (scripts, notes and web addresses with a secret in their path) are still open.
  - *Left*:
    - The two update checks are in one module now, but still two.
    - The SSDP search still had its route in `lannoc_services.py`. It moved in split batch 6.
    - The other path trace, in `security/lannoc_watchtower_arp.py`, joined `map/lannoc_path_trace.py` in split batch 5.
- [x] **Three ping features become one** (2026-12-25, decided by Jonne; not a split, so it changes what the program does)
  - *Before*: two matrix cards and the mesh test, each with its own way to ping, its own meaning of jitter and its own storage.
  - *Now*: `map/lannoc_ping_matrix.py` measures for all three. The cards, their addresses and the file `v46_ping_matrix.json` stay. The flow step *Ping check* and the scan use the same ping.
  - *Fixed with it*: see the changelog. The two that matter most were in the scan: on Windows "destination unreachable" counted as online, and on macOS the waiting time was a thousandth of what it should be.
  - *How it was checked*: `test_ping_matrix` with stand-ins, all three cards on a real page, and real pings from a Windows computer and a Raspberry Pi with Debian 13. Not tried on macOS or in the Docker image: in TO-TEST.md under [Tests on a real Mac and Linux](TO-TEST.md#tests-on-a-real-mac-and-linux).
  - *Left*: the *Ping 5×* of the device panel (`map/lannoc_diagnostics.py`) still reads the output of ping by itself.

- [x] **Split batch 5: `lannoc_visibility.py`** (2026-12-25)
  - *Removed*: `map/lannoc_visibility.py` and the seven modules that came out of it. What imported from them now takes the names from the real modules. `serve_map.py` no longer imports 74 names that it did not use.
  - *Shared helpers*:
    - The same helpers were copied into six of the files. `load_nodes()` and `exact_now_iso()` are in `core/lannoc_common.py` now, and the copies that nothing used are gone.
    - `exact_now_iso()` is not the same as `now_iso()`: it keeps the microseconds, as these modules always did.
  - *Split*: 8 modules into 27, plus three that grew.
    - `map/lannoc_visibility.py`: `core/lannoc_ai_chat.py`, `automation/lannoc_postmortems.py`.
    - `map/lannoc_fed_cam_smart.py`: `map/lannoc_linked_sites.py`, `map/lannoc_cameras.py`, `map/lannoc_disk_health.py`, `map/lannoc_blame_meter.py`, `map/lannoc_ipv6_view.py`, `map/lannoc_change_log.py`, `map/lannoc_poe_planner.py`.
    - `map/lannoc_proxy_watchdog.py`: `map/lannoc_proxy_routes.py`, `map/lannoc_cable_book.py`, `automation/lannoc_watchdogs.py`.
    - `iot/lannoc_wifi_presence_spot.py`: `iot/lannoc_wifi_radar.py`, `iot/lannoc_presence.py`, `iot/lannoc_spot_price.py`.
    - `security/lannoc_canary_cve.py`: `security/lannoc_canary_ports.py`, `security/lannoc_cve_radar.py`, `security/lannoc_firewall_matrix.py`.
    - `integrations/lannoc_crypto_cmdb.py`: `security/lannoc_crypto_audit.py`, `integrations/lannoc_cmdb.py`, `core/lannoc_audio_alerts.py`.
    - `security/lannoc_watchtower_arp.py`: `security/lannoc_certificate_watch.py`, `security/lannoc_arp_guard.py`, `map/lannoc_discovery_inbox.py`.
    - `security/lannoc_chaos_compliance.py`: `map/lannoc_failover_simulation.py`, `security/lannoc_compliance_pack.py`, `security/lannoc_net_intel.py`.
    - Grown: `core/lannoc_local_ai.py` (the AI settings), `map/lannoc_path_trace.py` (the other path trace), `map/lannoc_device_runbook.py` (the older runbook and incident routes).
  - *Different from the plan*: the check of the public address has a module of its own, `lannoc_net_intel.py`. It has its own list of blocklists, which is not the one in `lannoc_dnsbl_audit.py`.
  - *How it was checked*: every function that moved was compared with the one from before. All are the same, except for where they import from. The list of routes did not change, all tests pass, and the moved routes were called on a running server with synthetic devices.
  - *Left*:
    - The two blocklist checks are still two.
    - `lannoc_poe_planner.py` uses a small helper of `lannoc_disk_health.py`.
    - Whether post-mortems and the AI incident report become one is still to be decided.

- [x] **Split batch 6: `lannoc_ops.py`** (2026-12-25)
  - *Removed*: `automation/lannoc_ops.py`. What imported from it now takes the names from the real modules. `run_isp_speedtest()` is gone: only a test called it.
  - *Shared helpers*: `validate_ipv4()`, `add_reason()` and `plain_reason()` are in `core/lannoc_common.py` now.
  - *Split*: 3 modules into 13, plus three that grew.
    - `automation/lannoc_ops.py`: `integrations/lannoc_integration_test.py`, `integrations/lannoc_prometheus_metrics.py`, `map/lannoc_ssdp_discovery.py` (with its route out of `map/lannoc_services.py`), `automation/lannoc_digest.py` (with its route out of `map/lannoc_alert_routes.py`).
    - `integrations/lannoc_metrics_probes.py`: `integrations/lannoc_node_exporter.py`, `integrations/lannoc_windows_metrics.py`, `integrations/lannoc_truenas_client.py`, `integrations/lannoc_integration_settings.py`. It keeps the choice of what to ask and the saving.
    - `integrations/lannoc_containers.py`: `integrations/lannoc_docker.py`, `integrations/lannoc_truenas_apps.py`, `integrations/lannoc_kubernetes_pods.py`, the first two with their halves out of `lannoc_ops.py`. It keeps the card and the port map.
    - Grown: `integrations/lannoc_ups.py` (UPS over NUT), `automation/lannoc_power_actions.py` (restart and shut down), `iot/lannoc_prusa.py` (the state of the printer for the map).
  - *Different from the plan*: `lannoc_integration_settings.py` is new. It says whether PrusaLink, TrueNAS and Windows are switched on, which device they are and with which sign-in. Without it, two modules would have needed each other.
  - *Renamed*: two different functions were called `fetch_docker_containers()`. The one for a single device is `fetch_device_containers()` now.
  - *How it was checked*: every function that moved was compared with the one from before. All are the same, except for the new names and where they import from. The list of routes did not change, all tests pass, and the 22 routes of these modules were called on a running server with synthetic devices.
  - *Fixed right after the move, in a commit of its own*: Docker and the TrueNAS apps now have one reader each for the containers card and the device panel. This fixed the points about the containers of one device [below](#read-lannoc_opspy). For port 2375, the reason is told when Docker answers with a refusal; when nobody answers, the general message stays.
  - *Not tried*: a real TrueNAS, a real Kubernetes cluster and a real Docker.
  - *Left*: the other points under *Also noticed* [below](#read-lannoc_opspy).

- [x] **Split batch 7: `lannoc_automation.py`** (2026-12-25)
  - *Removed*: `automation/lannoc_automation.py`. What imported from it now takes the names from the real modules.
  - *Split*: 1 module into 20 new ones, plus three that grew.
    - `core/`: `lannoc_secret_refs.py`, `lannoc_client_networks.py`, `lannoc_quick_actions.py`.
    - `automation/`: `lannoc_ssh_keys.py`, `lannoc_remote_console.py`, `lannoc_flows.py`, `lannoc_flow_engine.py`, `lannoc_flow_webhooks.py`, `lannoc_flow_scheduler.py`, `lannoc_flow_approvals.py`, `lannoc_ai_flow_builder.py`, `lannoc_ai_reports.py`, `lannoc_page_alerts.py`, `lannoc_wake_on_lan.py`, `lannoc_replacement_forecast.py`.
    - `map/`: `lannoc_risers.py`, `lannoc_power_cost.py`, `lannoc_import_match.py`, `lannoc_map_query.py`.
    - `security/`: `lannoc_quarantine_list.py`.
    - Grown: `core/lannoc_local_ai.py` (AI settings, answer language, the call to the model), `map/lannoc_status_page.py` (the page `/status`), `map/lannoc_ping_matrix.py` (the check whether a device answers).
  - *Different from the plan*: the check whether a device answers went to the ping matrix. Without that, the flow engine and Wake-on-LAN would have needed each other.
  - *How it was checked*:
    - All 239 functions and values were compared with the ones from before. 237 are the same, and the other two only import from new places.
    - The list of routes did not change, all tests pass, and each new module loads on its own.
    - The 61 routes of these modules were called on a running server with synthetic data.
    - The tests' stand-ins are in the module that uses each function now, so they still replace what they are meant to.
  - *Security review of the SSH keys and the console*:
    - Private keys never leave the server, and only the account of Z9 can read their files.
    - Only administrators can add, make or delete keys, save scripts or run them.
    - A host or user name with odd characters is refused, and the host key is checked on every connection.
    - *Noticed*: a run in the console leaves no entry in a log that shows who ran what, and where.
  - *Not tried*: a real Vault, Bitwarden or 1Password, and a flow against real devices.
  - *One function per flow block* (2026-12-25):
    - `automation/lannoc_flow_blocks.py` has a function for each of the 37 kinds of block. `lannoc_flow_engine.py` only finds the way through the flow: 187 lines instead of 905.
    - `automation/lannoc_flow_conditions.py` has the conditions, which the IF, AND/OR and endpoint blocks share.
    - *How it was checked*: 6,000 synthetic flows with every kind of block ran through the old and the new engine, as a test run and for real, with stand-ins for everything outside. Results, calls, sounds and errors were the same.
  - *Noticed*: when the e-mail check, the ping or the maintenance check of a block fails in a way it does not expect, the whole flow ends without an entry in its history.
  - *Script of the page `/status`* (2026-12-25): in `map/lannoc-status-page.js`, unchanged. Docker, the Linux packages and the Windows build take it along by themselves.
    - *Noticed*: the tooltips of that page (*30-day uptime*, *Last 30 days*, the gear) are only in English.

- [x] **Split batch 8: `lannoc_guest_wifi.py`** (2026-12-25)
  - *Split*: 1 module into 4, plus one that grew. `map/lannoc_guest_wifi.py` stays, with 198 lines instead of 1,613.
    - `map/lannoc_guest_wifi_settings.py`: reading, checking and saving the settings, and what each role gets to see.
    - `map/lannoc_guest_wifi_posters.py`: the web page, SVG, PNG, PDF, PostScript and the page for a screen in the lobby.
    - `map/lannoc_guest_wifi_delivery.py`: printing, and sending the pictures to a signage server.
    - Grown: `core/lannoc_qr_code.py` (the QR encoder, which labels use too).
    - `map/lannoc_guest_wifi.py` keeps the change of the password, the message about it, the schedule and the routes.
  - *Different from the plan*:
    - The password change on the router needed no module. It has been in `integrations/lannoc_guest_password.py` since the fixes.
    - The settings have a module of their own. Without it, the posters and the guest Wi-Fi would have needed each other.
  - *How it was checked*:
    - All 73 functions and values were compared with the ones from before. They are the same, except for where they import from.
    - The old and the new code made 5,412 posters, pictures, QR codes and settings answers from synthetic networks, in every language. All were identical.
    - The list of routes did not change, all tests pass, and each new module loads on its own.
  - *Not tried*: a real printer and a real signage server.
  - *Still to decide*: whether the public pages should be off by default.

- [x] **Split batch 9: `lannoc_tls.py`** (2026-12-25)
  - *Split*: 1 module into 3. `core/lannoc_tls.py` stays, with 806 lines instead of 1,476.
    - `core/lannoc_p256_certs.py`: keys, signatures, DER and PEM, the certificate request, the self-signed certificate and the fingerprint for agents.
    - `core/lannoc_acme.py`: the Let's Encrypt client and its answers on port 80.
    - `core/lannoc_tls.py` keeps the HTTPS server with its settings and renewal, the check of certificates and the routes.
  - *Renamed*: what other files use has lost its underscore, such as `der_seq()` and `OwnPortHTTPServer`.
  - *One arithmetic for P-256*, in a commit of its own: `security/lannoc_webauthn.py` had a copy, and uses `lannoc_p256_certs.py` now. The check that a key is on the curve stays with the passkeys.
  - *How it was checked*:
    - All 62 functions, classes and values were compared with the ones from before. They are the same, except for the new names and where they import from.
    - With the same random numbers and the same clock, the old and the new code made the same keys, certificates and requests.
    - 4,000 passkey signatures got the same answer from both: all correct ones were accepted, and all changed ones, foreign keys and points off the curve were refused.
    - The list of routes did not change, all tests pass, and each new module loads on its own.
  - *Not tried*: a certificate from the real Let's Encrypt, and a real passkey after the change.
  - *Left*: `inspect_cert_file()` and `lannoc_cert_info.py` still read certificates in two places, and the points under *Also noticed* [below](#read-lannoc_tlspy).

- [x] **Split batch 10: `lannoc_rmm_agent.py`** (2026-12-25), in the nine steps of the table [below](#read-lannoc_rmm_agentpy)
  - [x] *Step 1, the base* (2026-12-25)
    - `rmm/lannoc_rmm_store.py`: the RMM file with its one lock, the daily spare copy, what an empty file holds, and the audit log.
    - `rmm/lannoc_rmm_signing.py`: the signatures of commands.
    - `rmm/lannoc_rmm_live_events.py`: live events for open pages.
    - *Different from the plan*: the three signed envelopes (commands, updates, uninstalling) are still three. Making them one changes code, so it is a step of its own.
    - *How it was checked*: all 343 functions and values are the same as before. None of the three modules needs anything from `lannoc_rmm_agent.py`, so there is one lock and one cache. The scripts for the agents did not change, and all tests pass.
    - *Noticed*:
      - When the Ed25519 signature of a command fails, the command goes out with only the HMAC signature, and nothing says so.
      - `verify_command_signature()` is called by nobody. The agents check signatures with their own code.
      - `append_audit()` in `core/lannoc_common.py` writes to the same audit log with its own code.
  - [x] *Step 2, who may do what* (2026-12-25, with a security review)
    - `rmm/lannoc_rmm_roles.py`: the roles, their permissions and customers, and the refusals.
    - `rmm/lannoc_rmm_step_up.py`: the tokens that prove a fresh confirmation.
    - `rmm/lannoc_rmm_enrollment.py`: the enrolment tokens and the sign-in of agents.
    - *Moves later*: `register_rmm_agent()` with step 8, because it starts the rules for new endpoints. `rmm_scope_agent_ids()` and `rmm_scope_refusal()` with step 9, because they read the endpoint list.
    - *Fixed*, in a commit of its own:
      - When only a passkey is set up, the route for the Admin PIN would have confirmed anybody. It could not be reached: without a PIN the server is locked. Now it refuses by itself too.
      - The audit log did not say which sign-in groups get a saved role, and for which customers. Now it does.
    - *Checked and fine*
      - The role inside a step-up token gives no rights. Only the name in it is used, for the log.
      - A signed-in user gets only the roles of their sign-in groups, whatever the request asks for.
      - Roles limited to some customers cannot change roles, or make enrolment tokens for other customers.
      - Tokens are kept as a hash, and the token of a revoked endpoint no longer works.
    - *Noticed*:
      - A step-up token is not tied to the user it was given to. Somebody else who is signed in and gets hold of it could use it for up to 5 minutes.
        - **Fixed** on 2026-12-25: it only works for that user (`test_rmm_enroll_and_dispatch_routes`).
      - A role that may change settings can give itself every permission. That is what the permission means, but the page does not say so.
    - *How it was checked*: all 314 functions and values are the same as before, and all tests pass.
  - [x] *Step 3, commands, scripts and alerts* (2026-12-25)
    - `rmm/lannoc_rmm_command_queue.py`: sending commands, waking agents, cancelling, the history, the results and the live output.
    - `rmm/lannoc_rmm_script_sdk.py`: the helper functions in front of every script, and the custom fields filled into it.
    - `rmm/lannoc_rmm_script_library.py`: built-in and saved scripts, and the repair scripts that run by themselves.
    - `rmm/lannoc_rmm_alerts.py`: alerts, their tickets, and requests for help from the tray icon.
    - `_age_sec()` went into the store, because the queue and the alerts both use it.
    - *For now*: 7 functions that move with steps 4 to 7 are still taken from `lannoc_rmm_agent.py`, inside the functions that need them. Each of those steps changes that line.
    - *Fixed*, in a commit of its own:
      - A typographic apostrophe in a script variable, or in the name of a Windows program that is removed, ended the text early. What followed ran as a command.
      - The description that `rmm_create_ticket` sends was thrown away.
    - *Noticed*:
      - On a Mac the agent's token stands on the command line of `curl` for a moment, whenever a script or a scan reports. Other users of that Mac can see it. The fix needs a test on a real Mac.
      - A script variable called `path` replaces the search path in Bash, so the script no longer finds its commands.
      - When a repair script cannot be sent, nothing says so, and it is tried again after 15 minutes at the earliest.
    - *How it was checked*: all 281 functions and values are the same as before, except for the imports inside 5 functions. All tests pass.
  - [x] *Step 4, Remote Desktop and the web terminal, with a security review* (2026-12-25)
    - `rmm/lannoc_rmm_remote_desktop.py`: consent, starting the helper on the endpoint, pictures, input, clipboard and chat.
    - `rmm/lannoc_rmm_remote_desktop_webrtc.py`: its switch, the servers that help to connect, and the offers and answers.
    - `rmm/lannoc_rmm_web_terminal.py`: starting the shell, its output and input, and what is written down of it.
    - `rmm/lannoc_rmm_live_sessions.py`: what those and the file manager share: the oldest agent that can do it, and how a start command is taken back or fails.
    - *For now*: `os_kind()` and the Python installer for Macs are still taken from `lannoc_rmm_agent.py`, until steps 6 and 8.
    - *Fixed*, in commits of their own:
      - PowerShell ran a `$(…)` in the reason of a session, or in the technician's name, with SYSTEM rights.
      - A reason that ended in a backslash took away the question to the user of the endpoint.
      - After one user agreed, a request could put another Windows user's session on the screen.
      - A request could give any name as the author of a chat message, also in the RMM log.
      - The log did not say who changed whether the user is asked.
      - A typographic apostrophe ended the text early in log alert rules and in the printer name for guest Wi-Fi posters.
    - *Checked and fine*:
      - Every route asks for the permission and the customer, and an agent reaches only its own sessions.
      - Nothing that is sent before the user agrees is carried out later.
      - Another website cannot open a session with the technician's sign-in.
      - A signed-out technician loses the open session, and typed passwords are hidden in the log.
    - *Noticed*:
      - The start of the helper on a Mac is only checked by its command text, not on a real Mac.
      - The Windows agent builds the helper's command line from text as well. The server cleans that text now. The agent itself still trusts it.
    - *How it was checked*: all 228 functions and values are the same as before, except for the imports inside 4 functions. The new tests fail with the old code. A real PowerShell makes the command lines, and Windows takes them apart. All tests pass.
  - [x] *Step 5, updates, agent versions and restarts* (2026-12-25)
    - `rmm/lannoc_rmm_updates.py`: looking for updates, installing them, and leaving out the blocked ones.
    - `rmm/lannoc_rmm_patch_policy.py`: scheduled updates by rules.
    - `rmm/lannoc_rmm_agent_updates.py`: new versions of the agent, the rules for them, and the look of the tray icon.
    - `rmm/lannoc_rmm_power.py`: restart, Safe Mode, Wake-on-LAN and blinking lights.
    - `os_kind()` and `is_agent_online()` went into the store, because nearly every module uses them.
    - *For now*: 5 names that move with step 6 and app patching are still taken from `lannoc_rmm_agent.py`, inside 3 functions.
    - *Fixed*, in a commit of its own:
      - *Shut down* or *sleep* after scheduled updates never happened on Windows and Macs: the lines came after the end of the script.
      - Scheduled updates were stopped after 10 minutes.
      - One-by-one runs did not wake the endpoints first.
      - A wake-up could go through an endpoint of another customer.
      - *Exclude kernel* did nothing on Arch, Alpine and openSUSE.
      - An endpoint that calls itself *Windows 11* got Linux scripts for updates and restarts.
    - *Noticed*:
      - With *sleep*, Windows goes into hibernation instead when that is switched on. Windows offers no other way on the command line.
    - *How it was checked*: all 178 functions and values are the same as before, except for the imports inside 3 functions. The new tests fail with the old code. A real PowerShell and `sh` run the end of the scripts, with stand-ins for shutting down. Not tried on a real endpoint. All tests pass.
  - [x] *Step 6, groups, schedules, one-by-one runs and bulk actions* (2026-12-25)
    - `rmm/lannoc_rmm_asset_groups.py`: groups, who is in one, and sending a script to a group.
    - `rmm/lannoc_rmm_schedules.py`: scripts, flows and updates by a schedule, and what is coming up for an endpoint.
    - `rmm/lannoc_rmm_rolling_runs.py`: one endpoint after the other.
    - `rmm/lannoc_rmm_bulk_actions.py`: one action on many endpoints.
    - *For now*: 1 name that moves with step 7 is still taken from `lannoc_rmm_agent.py`, inside 1 function.
    - *Fixed*, in a commit of its own:
      - *Security*
        - A script by schedule did not ask for the fresh confirmation that every script run by hand needs.
        - A role limited to some customers could reach another customer's endpoint through a schedule, when an administrator had picked that endpoint into the group by hand.
      - Daily and weekly schedules moved by an hour when summer time began or ended.
      - Scheduled scripts were stopped after one minute.
      - One endpoint without Remote Exec stopped a whole one-by-one run.
      - A scheduled one-by-one run could start while the one before was still going on, so two endpoints were updated at the same time.
      - A schedule that failed with an error held up the others that were due.
      - Without a chosen shell, an endpoint that calls itself *Windows 11* got Bash.
    - *Also fixed*: a test of step 5 failed on GitHub, because it ran the end of the script with `sh` instead of `bash`. The script itself was right.
    - *Left*
      - Rules for new endpoints can also run a script, and saving one asks for no confirmation. **Fixed** in step 8.
      - When an endpoint moves to another customer, it stays in the groups it was picked into by hand.
    - *How it was checked*: all 143 functions and values are the same as before, except for the import inside 1 function. The new tests fail with the old code. The confirmation was tried in the page. Nothing was tried on a real endpoint. All tests pass.
  - [x] *Step 7, inventory, processes, log rules, warranties and map links* (2026-12-25)
    - `rmm/lannoc_rmm_inventory.py`: apps and removing them, disks, encryption, and the recovery key.
    - `rmm/lannoc_rmm_processes.py`: the process list, ending a process, and starting or stopping a service.
    - `rmm/lannoc_rmm_log_alerts.py`: rules for the event log, syslog and log files.
    - `rmm/lannoc_rmm_warranty_digest.py`: the weekly lookup and the overview.
    - `rmm/lannoc_rmm_map_links.py`: which device on the map is which endpoint.
    - *For now*: 4 names that move with step 9 and app patching are still taken from `lannoc_rmm_agent.py`, inside 3 functions.
    - *Fixed*, in a commit of its own:
      - *Security*: when an app was removed from a Mac, the ID that the app gives itself went into a command that runs as root.
      - Disk warnings, disk forecasts, changed files and requests for support were the first alerts to be lost.
      - A disk warning stayed after the disk was replaced.
      - Ending a process could hit another one that had got the same number since.
      - Scans of log files pushed other commands out of the history of an endpoint.
      - Log rules did not work for an endpoint that calls itself *Windows 11*.
      - Apps of one Windows user had a button to remove them that never worked.
      - Links to the map came from the old map file in Business Mode, and could suggest a device of another customer.
      - Endpoints with nothing to look up took the places in the weekly warranty lookup.
    - *Left*
      - The weekly warranty lookup starts in a window of 30 seconds each hour. When the server is busy then, it waits for the next hour. That is in `serve_map.py`.
      - A maker that does not answer is asked again after a week.
    - *How it was checked*: all 113 functions and values are the same as before, except for the imports inside 3 functions. The new tests fail with the old code. A real `sh` and PowerShell run the scripts that end a process, and `sh` the one that removes a Mac app, with stand-ins for the Mac's own commands. Nothing was tried on a real endpoint. All tests pass.
  - [x] *Step 8, customers, rules for new endpoints and the installers* (2026-12-25)
    - `rmm/lannoc_rmm_customers.py`: customers, their sites, and which endpoints a role limited to some customers may reach.
    - `rmm/lannoc_rmm_onboarding.py`: the script, updates or apps that run once on a new endpoint.
    - `rmm/lannoc_rmm_installers.py`: the install scripts for Linux, Windows and macOS, with the check of the download.
    - `serve_map.py` now sets the path of the Python agent in `lannoc_rmm_installers.py`. The old file would have kept a copy that nobody updates.
    - *For now*: 4 names that move with step 9 and app patching are still taken from `lannoc_rmm_agent.py`, inside 4 functions.
    - *Fixed*, in a commit of its own:
      - *Security*: a rule that runs a script on every new endpoint asked for no confirmation.
      - A Linux agent installed without Remote Exec could never update itself, because its own program was read-only for it.
      - A rule that was resumed, or changed to other endpoints, also ran on endpoints that were there before.
      - Updates by such a rule were stopped after 5 minutes, apps after 10.
      - Without systemd, the Linux installer used up the enrollment before it failed.
      - After a customer was renamed, older enrollment tokens still gave new endpoints the old name.
    - *Left*
      - A Linux agent that is installed without Remote Exec today needs the install command once more.
      - On Fedora, openSUSE, Arch and Alpine a rule cannot install apps, because it only knows `apt`.
      - The Mac installer replaces the program before the enrollment has worked. The agent that runs goes on, but with the new program after its next start.
    - *How it was checked*: all 70 functions and values are the same as before, except for the imports inside 4 functions. 6 of the 7 new tests fail with the old code. The 7th watches something that had to stay as it was. A real systemd refused to replace the program with the old setting and allowed it with the new one. The confirmation was tried in the page. No installer was run from start to end. All tests pass.
  - [x] *Step 9, registration, check-in, the endpoint list and the rest* (2026-12-25)
    - `rmm/lannoc_rmm_registration.py`: an agent trades its enrollment token for its own token and key.
    - `rmm/lannoc_rmm_checkin.py`: takes in what an endpoint reports, and answers with its signed commands, updates and settings.
    - `rmm/lannoc_rmm_endpoint_settings.py`: remote control on or off, customer and place, and which disks count.
    - `rmm/lannoc_rmm_agent_removal.py`: revoke, delete, or uninstall first.
    - `rmm/lannoc_rmm_endpoint_list.py`: the list for the console, and the same as a CSV file.
    - `rmm/lannoc_rmm_package_tools.py`: safe package names, finding `winget`, and Homebrew as its owner.
    - `rmm/lannoc_rmm_maintenance_windows.py`: the older API for the maintenance windows of endpoints.
    - *Into modules that were there*
      - App updates into `lannoc_app_patching.py`.
      - The watched files into `lannoc_rmm_file_integrity.py`.
      - The search in the event logs into `lannoc_rmm_event_log.py`.
    - The names that steps 5 to 8 still took from `lannoc_rmm_agent.py` for app scripts now come from `lannoc_rmm_package_tools.py`.
    - *Fixed*, in a commit of its own:
      - The limits of a policy folder sent an event at every check-in that no page shows. A crossed limit is now one alert that goes away by itself.
      - The tray name of a policy folder never appeared in the tray.
      - The hint on the policy page still said that neither of them is used.
    - *Security review*
      - The token, the signing key and the recovery key of an endpoint do not reach the list, and the list is limited to the customers of the role.
      - Commands, updates and the uninstall order are signed for one endpoint and valid for a minute.
      - Remote control needs the enrollment token and the computer itself to allow it.
      - Nothing new was found that needs a fix.
    - *Left*
      - The patch schedule of a policy folder is saved, but no agent reads it. On the roadmap.
      - Turning remote control on for an endpoint asks for no confirmation. Every script that is then sent does.
    - *How it was checked*: all 41 functions and values are the same as before, except for the imports inside 3 of them and one shorter name. The scripts for the agents did not change. The new test for the limits uses synthetic check-ins. No real endpoint was used.
- [x] **Split batch 11: enterprise operations and ComStore** (2026-12-25)
  - *Six modules out of two*
    - `rmm/lannoc_patch_approval.py`: the rules for updates, and the job that installs what they approve.
    - `rmm/lannoc_config_rules.py`: the rules for saved switch and router configurations.
    - `rmm/lannoc_fleet_scorecard.py`: the scorecard, and the overview for the settings card.
    - `rmm/lannoc_comstore.py`: the catalogue, installs and software policies.
    - `rmm/lannoc_endpoint_blocks.py`: flow blocks that run on an endpoint.
    - `security/lannoc_compliance_log.py`: the audit log with its chain of hashes.
    - `lannoc_enterprise_ops.py` and `lannoc_comstore_scale.py` are gone; nothing passes their names on.
  - *Removed, because it did nothing* (decided by Jonne)
    - The tab *Tenancy & Co-Managed* with `check_tenant_access()`. RMM user groups limit people to customers. Limits per user are a "maybe" on the roadmap.
    - The tab *Scale & Lazy Load*: lazy loading, database choice, pool size, probe relays. Its savings in KB were made up.
    - The tick box for session recording and the count of update caches. Both are on the roadmap as features to build.
    - 6 routes. The data files stay on the disk: `tenancy_v29.json`, `scale_v29.json` and `rd_recording_v29.json`.
  - *Fixed*, in commits of their own
    - Configuration rules: the tab asked for an address that does not exist, so it was always empty.
    - Configuration rules: saving on the page deleted the search patterns of a rule and set its schedule back.
    - Configuration rules: *Run check now* did nothing unless a check was due. The list repeated a device at every check.
    - Configuration rules: a rule that should not alert did. A search pattern that is wrong or can take for ever is refused.
    - Updates: *Evaluate Now* installed on every endpoint without a confirmation, and so did switching on the automatic installs.
    - Updates and software policies: a fault at one endpoint stopped the others, and what was already sent went out again.
    - ComStore: Chrome, Acrobat Reader and Tailscale were never found as installed, because Windows lists them under another name.
    - ComStore: an install by hand was stopped after 5 minutes, and "nothing newer" counted as a failure.
    - Flow block *Clear Temp & Cache*: it deleted nothing on a Mac and still said it did.
    - Audit log: a name with a rare line separator, or an interrupted write, showed the chain as broken from then on.
    - Audit log: deleted rules were not in it.
    - Scorecard: customers appeared with their ID instead of their name.
  - *Left*
    - A software policy cannot be deleted, only switched off. It comes with its page, see the roadmap.
    - The rules for updates have an *automatic restart* in the API that nothing reads.
    - Once one rule for configurations is due, all of them are checked, so a weekly rule can run every day.
    - The list of updates that Z9 has seen (`patch_auto_dispatch_v30.json`) never gets shorter.
  - *How it was checked*: all 75 functions and values are the same as before the split, except for the shared helpers for JSON files. No real endpoint or switch was used.
- [x] **Split batch 12: billing, custom fields, probes and Quick Jobs** (2026-12-25)
  - *Nine modules out of two*
    - Out of `lannoc_psa_ext.py`, all in `rmm/`:
      - `lannoc_psa_billing.py`: working time, contracts, invoices and the summary.
      - `lannoc_custom_fields.py`: fields of endpoints and customers, and their values in scripts.
      - `lannoc_secret_fields.py`: encrypts the secret ones.
      - `lannoc_alert_tickets.py`: one ticket per repeated alert.
      - `lannoc_psa_store.py`: their shared file and lock.
    - Out of `lannoc_noc_pro.py`, all in `rmm/`:
      - `lannoc_endpoint_rules.py`: rules at check-in.
      - `lannoc_custom_probes.py`: SNMP, TCP and HTTP probes.
      - `lannoc_quick_jobs.py`: one script on several endpoints.
      - `lannoc_noc_store.py`: their shared file and lock.
    - Both old modules are gone. The probes read SNMP with `integrations/snmp_client.py`; their own reader is gone.
  - *Security review*
    - Fixed: a role limited to some customers could set the custom fields of the others by writing `Customer` instead of `customer`.
    - Fixed: a text field that holds <code>{&#123;customer.password}}</code> brought the password into the script, and the console then showed it.
    - Fixed: the SNMP community of a probe went to another device when only the address was changed through the API.
    - Checked: secret fields are encrypted and signed, and their key goes with the backup. The page and the command history only show dots or the script as typed.
    - Left: until an endpoint fetches a script, the filled-in secret stands in `rmm_agents.json` on the server.
  - *Fixed*, in commits of their own
    - Invoices stayed drafts for ever, and the customer portal shows no drafts. They can be marked as sent now.
    - The token portal showed customers the drafts.
    - After 500 invoices the oldest were deleted.
    - A price such as `75,50` was saved as 0.
    - A custom field value over 500 characters was cut off without a word.
    - A Quick Job was lost when sending it to one endpoint failed with an error, although the others ran it.
    - A Quick Job that still waited for an endpoint was dropped after 100 newer ones.
    - An alert that got worse kept its old priority and time limit.
    - The page had no way to close an alert ticket or to end a contract.
    - An SNMP value that is an endless number made the summary unreadable for the page. OIDs that begin with `2.` were sent wrong.
  - *Left*
    - A draft made with a wrong price cannot be deleted. It is not shown to the customer.
    - Quick Jobs stop after one minute, unlike scheduled scripts (ten).
    - Closed alert tickets are never removed from the file.
    - A placeholder without a value on an endpoint stays in the script as it is.
    - The refusals for an unknown rule, probe or invoice are English only.
  - *How it was checked*: all 103 functions and values are the same as before the split. The billing tab was tried in the browser with synthetic customers. No real SNMP device was asked.
- [x] **Split batch 13: app vulnerabilities, LAPS, portal access and the registry editor** (2026-12-25)
  - *Six modules out of two*
    - Out of `lannoc_cve_laps.py`, both in `security/`:
      - `lannoc_app_vulnerabilities.py`: the list of known vulnerabilities, the report and *Patch App*.
      - `lannoc_laps.py`: local admin passwords.
    - Out of `lannoc_reg_portal.py`:
      - `rmm/lannoc_portal_access.py`: portal tokens and what a customer sees with one.
      - `rmm/lannoc_registry_editor.py`: the registry of a Windows endpoint.
      - `integrations/lannoc_m365_edr.py`: the saved Microsoft 365 and EDR settings.
      - `rmm/lannoc_msp_store.py`: the file and lock these three share.
    - Both old modules are gone.
  - *Security review* of LAPS and portal access
    - Fixed: a role limited to some customers saw and could change the Microsoft 365 settings of the others.
    - Fixed: a missing LAPS key was replaced by a new one, so the saved passwords could not be opened even once the old key was back.
    - Checked: passwords are encrypted and signed, hidden in the command history, and shown only after a fresh confirmation, which is logged. The key file can be read by the server's account only.
    - Checked: portal tokens are saved as a hash, and one shows only its own customer. The registry routes check the role and its customers.
  - *Fixed* in LAPS, in a commit of its own
    - A new password was lost when the endpoint did not answer, or answered late. It is kept beside the old one now.
    - It was sent before it was saved: with a damaged key it was on the endpoint and nowhere else.
    - A second rotation while the first still waited threw the first password away.
    - A cancelled rotation waited for ever, and no automatic one came after it.
    - After a change of the account name, the password of the old account was gone.
    - Off-site backups held neither the passwords nor their key. A restore never puts an older password over a newer one.
    - An endpoint that was removed from the list could not be opened any more on the page.
    - A rotation that failed was sent again every hour. It waits a day now.
  - *Fixed* in the rest
    - The vulnerability report was never made anew by itself, and the page showed only 30 lines without a word.
    - Endpoints that had sent no list of apps counted as checked.
    - Revoking a portal token that does not exist said OK.
  - *Left*
    - Portal tokens never expire, and they are not in the backup. The address with `?token=` can end up in the log of a proxy.
    - The standby copy does not hold the LAPS passwords.
    - On a Mac, the new password stands on a command line for a moment, where other users of that Mac could see it.
    - *Patch App* for Python and Node.js only updates the newest line, so it does nothing for an older one.
    - The Microsoft 365 and EDR secrets are saved unencrypted, and nothing uses them. The roadmap says to use them or take the tab out.
  - *How it was checked*: all 81 functions and values are the same as before the split. The split lost one route at first (a customer opening a ticket), and the route list caught it. LAPS was tried in the browser with synthetic endpoints. No password of a real computer was changed.
- [x] **Split batch 14: endpoint logs, administrators, containers and Ansible** (2026-12-25)
  - *Six new modules*
    - Out of `lannoc_rmm_fleet.py`, all in `rmm/`:
      - `lannoc_endpoint_logs.py`: the log of an endpoint and the explanation of a line.
      - `lannoc_local_admins.py`: who is an administrator, and actions on local accounts.
      - `lannoc_endpoint_containers.py`: Docker and Podman containers.
      - `lannoc_endpoint_snapshots.py`: the file and lock these three share.
      - `lannoc_agent_callbacks.py`: how scripts send their result back. Services, watched files and the registry use it too.
    - Out of `lannoc_ansible.py`: `automation/lannoc_ansible_bridge.py` for Semaphore and AWX. The inventory, playbooks and quick actions stayed.
    - `lannoc_rmm_fleet.py` is gone.
  - *Fixed* in Ansible, in a commit of its own
    - Who may only edit the map could get a command into a playbook run, through the address or user name of a device.
    - Ansible did not check whether a device is the same as before.
    - A playbook started from the page was stopped after 5 minutes, also in the middle of an update. It has an hour now.
    - Stopping a run left the processes it had started.
    - With more than 40 runs, one that still ran could fall out of the list, and its flow failed.
    - Saving the SSH user of a device reset a connection of `winrm` or `local`.
    - Only the first 30 templates were shown, and a connection without address or token was "Saved".
  - *Fixed* in the rest
    - Containers from the check-in were never shown: the agent sends them in another form than the server read.
    - Deleting an endpoint left its log lines, containers and administrators in the data folder.
    - *Accept as Baseline* also accepted administrators found after the page was opened.
    - *Pull & Update* on Windows left out the variables file of Docker Compose.
    - A network timeout was explained as a disk error, and a line with "room" as lack of memory.
  - *Left*
    - Semaphore and AWX are read without checking their certificate.
    - Runs, saved playbooks and quick actions leave no entry in the audit log.
    - Playbooks cannot be deleted on the page.
    - *Reboot* over SSH can say that it failed although the device restarts, because the connection ends.
    - On a Mac, *Unlock* also turns on an account that was disabled.
  - *How it was checked*: all 71 functions and values are the same as before the split, and the 1,020 routes too. Ansible itself was not run: a stand-in took its place. No real Semaphore or AWX was used.
- [x] **Split batch 15: DNS zones, certificates over DNS, and the report mailer** (2026-12-25)
  - *Four new modules*
    - Out of `lannoc_dns_control.py`, both in `security/`:
      - `lannoc_dns_certificates.py`: the certificates of Let's Encrypt with the program lego.
      - `lannoc_dns_zone_text.py`: reads records from a zone file.
      - Providers, zones, preview and push stayed.
    - Out of `report_mailer.py`, both in `core/`:
      - `lannoc_report_files.py`: the network report as PDF or XML.
      - `lannoc_mail_sender.py`: sending over SMTP, Gmail and Microsoft 365.
    - `report_mailer.py` is gone.
  - *Fixed* in the certificates, in a commit of its own
    - lego 5 has another command line, so no certificate could be issued with it.
    - lego 4 waits up to 8 minutes before a renewal, and Z9 stopped it after 3.
    - A real certificate never replaced one of the test CA.
    - A renewal that was not needed yet moved the next one past the end of the certificate.
  - *Fixed* in the zones
    - *BIND / RFC 2136* wrote a file on the server and reported a push.
    - Google Cloud needed its key in two forms, PowerDNS its server name, and custom providers their variables for lego.
    - An import lost the Cloudflare proxy setting, the TTL of the zone and long TXT records in brackets.
    - The name servers of a zone file made every later push fail.
    - Two providers whose IDs differ only in `-` and `_` were mixed up.
    - The page had no field for the zone file that it asked for.
  - *Security review of the mail module*: nothing new found. A password only goes over an encrypted connection, a saved one stays with its server, and a sign-in must have been started here.
  - *Left*
    - Saving or deleting a DNS provider or zone leaves no entry in the audit log. A push does.
    - A failed renewal has no alert of its own.
    - Mailbox sign-ins and DNS credentials are kept unencrypted in the data folder, in files that only the server's user can read.
  - *How it was checked*: all functions and values are the same as before the split, and the 1,020 routes too. DNSControl and lego themselves were not run: stand-ins took their place, after their documentation.
- [x] **Split batch 16: the clients of single brands** (2026-12-25)
  - *Eight new modules* in `integrations/`, out of `lannoc_vendor_clients.py`
    - `lannoc_tplink.py`, `lannoc_homekit.py`, `lannoc_netgear.py`, `lannoc_linksys.py`, `lannoc_fortinet.py`, `lannoc_zte.py`, `lannoc_huawei.py`: one per brand.
    - `lannoc_vendor_http.py`: how they call a device, and what they answer when it refuses.
    - `lannoc_vendor_clients.py` keeps the choice of brand.
  - *Fixed*, in a commit of its own
    - The location that a TP-Link plug gives for itself was saved and shown.
    - A redirect took the password or token of a Linksys router or FortiGate along to the other address.
    - A Huawei router that wanted a sign-in was shown as working, without any data.
    - Any web page with a password counted as a HomeKit accessory.
    - The serial number and the version of a FortiGate were missing.
    - The device list of a Netgear router was cut off after 2,000 characters.
    - An address with `http://` or `https://` in front failed for most brands.
    - A device that did not answer gave an English error of Python.
  - *Left*
    - The certificate of a FortiGate and of an `https://` address is not checked. The card has no switch for it.
    - The Archer C6U is only checked for an answer. Newer TP-Link plugs with another protocol are not supported.
  - *How it was checked*: all 20 functions are the same as before the split, and the 1,020 routes too. The brands were tested with synthetic devices, not with real ones.

**No module is left on the list of those that need splitting.** The [points before Step 5](#before-step-5--three-points-left-open-by-the-audit) are done too. Next is [Step 5](#step-5--split-the-ui).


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

1. ~~`automation/lannoc_noc_features.py` (1,017 lines, 7 features): practice run.~~ **Done** (8 modules + 18 routes on router; the compatibility shim was removed in split batch 3).
2. ~~`map/lannoc_services.py`: four classes, split into `lannoc_backup.py`, `lannoc_history.py`, `lannoc_alerts.py`, `lannoc_mac_lookup.py`.~~ **Done** (4 dedicated modules; the service check stays in `lannoc_services.py`, which passes nothing on since split batch 4).
3. ~~`automation/lannoc_ops.py`: `lannoc_image_store.py`, `lannoc_wan_latency.py`; the rest is shared helpers → `core/lannoc_common.py` if truly shared.~~ **Done** (`lannoc_image_store.py`, `lannoc_diagnostics.py`, `lannoc_wan_latency.py`, `lannoc_metrics_probes.py`, `lannoc_gdrive_backup.py`, `lannoc_alt_router.py` + shared HTTP/SSL helpers in `core/lannoc_common.py`; `lannoc_ops.py` slimmed from 2,439 → ~760 lines with full re-exports).
4. ~~`core/lannoc_core_features.py`~~ **Done** (9 modules: `lannoc_device_poll`, `lannoc_syslog_traps`, `lannoc_network_tools`, `lannoc_containers`, `lannoc_rack_wol`, `lannoc_net_audit`, `lannoc_health_history`, `lannoc_dns_ha_truenas`, `lannoc_incident_log`; `lannoc_core_features.py` slimmed 2,939 → 525 lines with full re-exports, and removed in split batch 4, which also split five of the nine again).
5. ~~`automation/lannoc_ops_features.py`~~ **Done** (7 modules: `lannoc_cloud_hybrid`, `lannoc_sso_totp`, `lannoc_mesh_actions`, `lannoc_site_alerts`, `lannoc_ipam_lldp`, `lannoc_status_page`, `lannoc_ops_advisor`; `lannoc_ops_features.py` slimmed 2,642 → 215 lines with full re-exports, and removed in split batch 3, which also split the seven again).
6. ~~`map/lannoc_telemetry.py`~~ **Done** (7 modules: `lannoc_netflow_switch`, `lannoc_rack_env_power`, `lannoc_isp_multiwan`, `lannoc_cloud_backup`, `lannoc_demo_replay`, `lannoc_pcap_ca`, `lannoc_app_patching`; `lannoc_telemetry.py` slimmed 2,277 → 283 lines with full re-exports, and removed in split batch 1). `lannoc_pcap_ca` was split again in Batch 38.
7. ~~`map/lannoc_visibility.py`~~ **Done** (7 modules: `lannoc_watchtower_arp`, `lannoc_chaos_compliance`, `lannoc_proxy_watchdog`, `lannoc_canary_cve`, `lannoc_fed_cam_smart`, `lannoc_wifi_presence_spot`, `lannoc_crypto_cmdb`; `lannoc_visibility.py` slimmed 3,665 → 747 lines with full re-exports, and removed in split batch 5, which also split the seven again).
8. ~~`rmm/lannoc_msp.py`~~ **Done** (6 modules: `lannoc_branding_psa`, `lannoc_probe_netbrain`, `lannoc_plugins_warroom`, `lannoc_msp_ops`, `lannoc_ha_reports`, `lannoc_msp_hub`; `lannoc_msp.py` slimmed 4,293 → 230 lines with full re-exports, and removed in split batch 2, which also split the first five again).
9. ~~`rmm/lannoc_rmm_features.py`~~ **Done** (7 modules: `lannoc_rmm_endpoint_tools`, `lannoc_net_sensors`, `lannoc_portal_passkeys`, `lannoc_warranty_wiki`, `lannoc_floorplan_push_mdm`, `lannoc_fleet_intel`, `lannoc_ha_honeypot_ai`; `lannoc_rmm_features.py` slimmed 4,416 → 305 lines with full re-exports, and removed in split batch 2). `lannoc_portal_passkeys`, `lannoc_warranty_wiki` and `lannoc_floorplan_push_mdm` were split again, one feature each, in Batch 36. `lannoc_fleet_intel` and `lannoc_ha_honeypot_ai` were in Batch 39.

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

Completed batches (each verified with the full test suite and the route inventory, committed on `dev`). Keep the layout: one line per feature, no paragraphs.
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
    - *Ping matrix* (list, save, delete, run), in `modules/map/lannoc_ping_matrix.py` since 2026-12-25: response time and loss to addresses you choose.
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
  - *Switch ports* (action, last actions) — `modules/map/lannoc_switch_port_notes.py`: notes the VLAN or label of a port on the map and in the change log. It does not log in to the switch.
  - *Rack sensors* (list, save, delete, poll) — `modules/map/lannoc_rack_env_power.py`: temperature, humidity, water and door sensors from Home Assistant, Shelly or SNMP, or typed in by hand, with alerts.
  - *Internet line evidence* (settings, sample, HTML and CSV report) — `modules/automation/lannoc_isp_evidence.py`: ping samples and speed tests against what the contract promises. The multi-WAN check (`/api/v55/multi-wan`) is in `lannoc_multi_wan.py`.
  - *Offsite backup* (settings, ZIP, run to TrueNAS or Google Drive) — `modules/integrations/lannoc_cloud_backup.py`: the data folder as a ZIP, sent over WebDAV or SFTP or to Google Drive, by hand or once a day. A second Drive backup, `/api/cloud-backup*`, is in `lannoc_gdrive_backup.py`.
  - Once one module, three since split batch 2:
    - *Plugins* (list, reload, sample, switch, run) — `modules/core/lannoc_plugins.py`: Python files in the `plugins` folder that add flow blocks and Stats cards.
    - *War room* (state, incident, notes, locks) — `modules/automation/lannoc_warroom.py`: who leads an incident, notes on devices, and locks that keep two people from restarting the same device.
    - *Remote edge* (list, save, delete) — `modules/integrations/lannoc_remote_edge.py`: VPN clients drawn around the map, typed in or read from the VPN mesh.
  - The audit removed `/api/v52/rack-redundancy`: no page used it, because the rack view works out the power feeds itself.
  - Tests: `test_netflow_switch_saved`, `test_rack_sensors`, `test_internet_lines`, `test_offsite_backup_routes`, `test_device_locks`.
- **Batch 7 (`aa458b3`)**: 19 routes, `/api/v57/*`. The public status page and the inbound ticket webhook stayed in `serve_map.py` at first and are on the router now.
  - Once one module, two since split batch 2:
    - *Tickets* (list, create, update, delete, helpdesk settings, inbound webhook) — `modules/rmm/lannoc_tickets.py`: Z9's own ticket list with SLA deadlines. A helpdesk can change a ticket through the webhook.
    - *Status pages* (list, save, delete, public page) — `modules/core/lannoc_status_pages.py`: one page per customer, with or without a password. There is no form for them yet, only the API.
  - Once one module, three since split batch 2:
    - *Standby servers* (settings, probe) — `modules/core/lannoc_standby_servers.py`: the addresses that go into the agent installers, so that an agent can move to another server by itself.
    - *Scheduled reports* (list, save, run, delete, make one now) — `modules/core/lannoc_scheduled_reports.py`: fleet, compliance and SLA reports by e-mail or as a file.
    - *Hidden tabs* (get, save) — `modules/core/lannoc_ui_visibility.py`: hides tabs of the page for everyone. It is not an access limit.
  - The audit removed `/api/v57/ai/correlate`: no page used it, and its confidence figures were fixed numbers. Batch 39's alert correlation does that work.
  - Tests: `test_tickets_and_status_pages`.
- **Batch 8 (`57b7827`)**: 31 routes, `/api/v48/*`, `/api/v49/*` and the AI helper at `/api/v45/ai/*`. It also added `req.update_settings()`.
  - Once one module, three since split batch 2:
    - *Branding* (get, save, reset, logo) — `modules/core/lannoc_branding.py`: your own name, colours and logos on the page, in reports and in the browser tab.
    - *Helpdesk tickets* (settings, test, list, create, resolve) — `modules/integrations/lannoc_helpdesk.py`: opens and closes tickets in Zendesk, Jira, Zoho Desk or Zammad, and keeps its own list of them. Outages do it by themselves through `modules/automation/lannoc_alert_followup.py`.
    - *IT Glue* (settings, links, test, sync) — `modules/integrations/lannoc_itglue.py`: sends the devices of the map to one IT Glue organization, by hand or on a schedule. Nothing is read back.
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
  - Once one module, eight since split batch 3:
    - *Health advisor* — `modules/automation/lannoc_health_advisor.py`: a grade with findings, such as critical devices that are offline and single points of failure.
    - *Executive report* — `modules/automation/lannoc_executive_report.py`: a printable summary, in English.
    - *Maintenance windows* (list, add, delete) — `modules/rmm/lannoc_maintenance.py`: the first form of what is now in the maintenance store.
    - *Power cut simulator* — `modules/map/lannoc_power_outage.py`: what the UPS keeps running and for how long. Power readings come from the rack planner; without one the figure is an estimate and is marked so.
    - *Subnet planner* — `modules/map/lannoc_subnet_planner.py`.
    - *Split DNS check* — `modules/map/lannoc_split_dns.py`: compares the local answer with 1.1.1.1 and 8.8.8.8.
    - *Asset register* (list, save, CSV) — `modules/map/lannoc_asset_register.py`: serial numbers, purchase dates, warranty and price per device.
    - *Self-healing* (list, save, delete, run) — `modules/automation/lannoc_self_healing.py`: an action when a device has been offline for a while. It respects device locks.
  - Once one module, two since split batch 3:
    - *Remote site agent* (download, list, report) — `modules/automation/lannoc_site_agents.py`: a small Python script for a Linux box at another site, which reports that site's devices.
    - *Alert Routing* (settings, test) — `modules/automation/lannoc_alert_routing.py`: one extra channel (Slack, Teams, ntfy, Gotify, Discord or JSON) with quiet hours and a switch per kind of alert.
  - Once one module, six since split batch 3, all in `modules/map/`:
    - *IPAM* (summary, NetBox CSV out and in, `lannoc_ipam.py`), *ping matrix* (`lannoc_ping_matrix.py`) and *change feed* (`lannoc_change_feed.py`).
    - *LLDP / CDP* (discover, apply, `lannoc_neighbour_links.py`): asks the switches over SNMP which devices are behind their ports, and puts the links you accept on the map.
    - *Tunnels* (`lannoc_routing_tunnels.py`) and *port matrix* (`lannoc_port_matrix.py`): read from the map.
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
- **Batch 14 (`da3ace8`)**: 17 routes (`/api/v42/*` 12, `/api/v24` 5)
  - In `modules/security/lannoc_watchtower_arp.py`:
    - *SSL watchtower*: watched certificates. The audit removed `/api/v42/ssl` and `/api/v42/ssl/targets`; the certificate tracker does this now.
    - *ARP / DHCP guard* (check, baseline): warns when an important address answers from an unknown device.
    - *Path tracer*: the way between two devices along the links of the map.
    - *Discovery inbox*, *runbooks* and *runbook incidents* (since then part of the incident log).
  - *Racks* — `modules/map/lannoc_racks.py`. *Power groups, wake group* — `modules/automation/lannoc_wake_schedules.py`.
  - *Docker port map*: the audit moved it to the containers card (`build_port_map()` in `lannoc_containers.py`).
  - Router services added: `send_wol`, `wol_subnet_override`.
  - Tests: `test_watchtower_rack_wol_routes`.
- **Batch 15 (`4cef2a1`)**: 15 routes
  - Once one module, two since split batch 2:
    - *Network probe* (list, enrollment token, update, revoke, import, script download) — `modules/integrations/lannoc_probe_hub.py`: a small script that scans another site and reports it. The download answers without sign-in on purpose (`test_routed_features_http` lists it).
    - *NetBrain* (settings, analyze, apply) — `modules/integrations/lannoc_netbrain.py`: suggests device types for devices without one.
  - *Containers* (list, actions) — `modules/integrations/lannoc_containers.py`.
  - *iperf3 and the expiry calendar* — `modules/map/lannoc_iperf3.py` and `lannoc_expiry_calendar.py`. The *mesh ping* is in `lannoc_ping_matrix.py` since 2026-12-25.
  - Router services added: `ping_one`, `is_wan_node`, `scan_lock`, `app_dir`.
  - Probe enrollment and reports came to the router in Batch 31, Nokia SR OS in Batch 28.
  - Tests: `test_probe_container_nettools_routes`.
- **Batch 16 (`4bba3b9`)**: 23 routes
  - *Ansible* (9) — `modules/automation/lannoc_ansible.py`: playbooks through Ansible, Semaphore or AWX. Business Mode asks for `ansible:run`.
  - *Syncro / Datto* (2) — `modules/integrations/rmm_client.py`.
  - *Google Cloud* (4) — `modules/integrations/gcp_client.py`.
  - *Quick action* (1) — `modules/integrations/lannoc_docker_actions.py`: Docker and Proxmox actions from the map.
  - *LLDP, routing tunnels, port matrix* (4) — `lannoc_neighbour_links.py`, `lannoc_routing_tunnels.py` and `lannoc_port_matrix.py` in `modules/map/`.
  - *Status page and Uptime Kuma* (3) — `modules/map/lannoc_status_page.py`, `modules/integrations/lannoc_uptime_kuma.py`.
  - Tests: `test_ansible_rmm_gcp_lldp_status_routes`.
- **Batch 17 (`d85f3de`)**: 27 routes
  - *TrueNAS pools, Home Assistant power* (2) — `modules/integrations/lannoc_truenas_pools.py` and `lannoc_ha_power.py`.
  - *Map notes* (2) — `modules/map/lannoc_annotations.py`.
  - *Port baseline* (2) — `modules/security/lannoc_port_baseline.py`.
  - *VPN mesh settings and digest preview* (3) — `modules/integrations/lannoc_vpn_mesh.py`, `modules/automation/lannoc_digest_preview.py`.
  - *AI cards* (8, `/api/v51/ai/*`) — `modules/automation/lannoc_automation.py`.
  - *Vendor settings, live state, poll* (4) — `modules/integrations/lannoc_device_poll.py`, and the *vendor probe* (1) — `lannoc_vendor_clients.py`.
  - *Syslog and traps* (2) — `modules/security/lannoc_syslog_traps.py`.
  - *Cable trace, DHCP / DNS check, firmware age* (3) — `modules/map/lannoc_path_trace.py`, `lannoc_dhcp_dns_check.py` and `lannoc_firmware_age.py`.
  - Router service added: `topology_loader`, because the syslog listener needs the map as it is now.
  - Tests: `test_noc_v29_v35_v51_routes`.
- **Batch 18 (`766d112`)**: 34 routes
  - *Checkmk* (5) — `modules/integrations/checkmk_client.py`: problems, acknowledge, downtime.
  - *Microsoft Azure* (4) — `modules/integrations/azure_client.py`.
  - *Fibre ONT and gateways* (4) — `modules/integrations/fiber_ont_client.py`.
  - *AWS and Cloudflare* (3) — `modules/integrations/lannoc_cloud_accounts.py`.
  - *Git backup* (6) — `modules/core/lannoc_git_backup.py`: the map and saved switch configurations in a Git repository, with compare and restore.
  - *Incident log* (4) — `modules/automation/lannoc_incident_log.py`.
  - *Configuration drift* (3) — `modules/security/lannoc_config_drift.py` (moved there in the audit).
  - *Multi-WAN* (3) — `modules/automation/lannoc_multi_wan.py`, and the *ISP scorecard* (2) — `modules/automation/lannoc_isp_uptime.py`.
  - Router services added: `history_payload`, `backups`.
  - A Git push wrote back old settings; fixed in its own commit (`c74b4f1`).
  - Tests: `test_cloud_checkmk_gitbackup_drift_routes`.
- **Batch 19 (`cff2343`)**: 23 routes
  - *NOC Pro* (7: auto-assign rules, custom probes, Quick Jobs) — `modules/rmm/lannoc_noc_pro.py`.
  - *Customer portal* (4) and *Microsoft 365 and EDR* (3) — `modules/rmm/lannoc_reg_portal.py`. The portal view answers without sign-in and checks its own token.
  - *Own wordings* (2) — new `modules/core/lannoc_i18n_overrides.py`.
  - *TLS of the server* (7, `/api/tls/*`) — `modules/core/lannoc_tls.py`.
  - Router service added: `tls_manager`. Switches: `rmm`, `portal`, `integrations`.
  - Tests: `test_noc_portal_i18n_tls_routes`.
- **Batch 20 (`f072f6c`)**: 53 routes, RMM settings and fleet admin (`/api/v56/rmm-agent/*`)
  - In the new `modules/rmm/lannoc_rmm_admin_routes.py` (the functions stay in `lannoc_rmm_agent.py` until that is split):
    - *Organising*: asset groups, customers, onboarding rules, user groups with the sign-in group map, topology links, mass enrollment tokens.
    - *Running things*: scripts, schedules with *Run now*, rolling runs, command history (cancel, clear).
    - *Updates*: agent update policy, GitHub check, updates on an endpoint (block, scan, install).
    - *Watching*: log alert rules with *Scan*, maintenance windows, clearing alerts, audit log, compliance CSV, warranty digest, database statistics.
    - *Endpoint settings*: capabilities, disk settings, revoke, signing key, virtual display, fleet containers.
  - New `Request.group()`: the caller's RMM group, for handlers that check a role themselves.
  - Switches: `rmm`, `patching`, `remote_desktop`.
  - Tests: `test_rmm_admin_routes`.
- **Batch 21 (`072b459`)**: 34 routes, work on an endpoint (`/api/v56/rmm-agent/*`)
  - In the new `modules/rmm/lannoc_rmm_ops_routes.py`:
    - *Processes, services and apps*: snapshot, actions, watchlist, auto-update, uninstall.
    - *Information*: agent list, reports, inventory, location, live logs with an AI explanation, session log with an AI summary.
    - *Actions*: local accounts, Windows Registry, containers, Safe Mode, Identify, Wake-on-LAN relay, forced update.
    - *Security*: isolation, ransomware canary, file integrity, BitLocker key, snapshots of logs, admin drift, registry and security.
  - New `Request.step_up_available()` and `Request.check_step_up()`. Router services added: `verify_admin_pin`, `session_summary_ai`.
  - Seven actions had no role check; fixed first in its own commit.
  - Tests: `test_rmm_ops_routes`, `test_rmm_ops_permissions`.
- **Batch 22 (`f8440f8`)**: 29 routes, live sessions (`/api/v56/rmm-agent/*`)
  - In the new `modules/rmm/lannoc_rmm_session_routes.py`:
    - *Remote Desktop* (`rd/*`): start, consent, picture, input, chat, WebRTC, stop.
    - *Web terminal* (`pty/*`): start, output, input, stop, installing Python on a Mac.
    - *File manager* (`fs/*`): start, requests, status, stop.
  - Six handler blocks that could never run were dropped.
  - Switches: `remote_desktop`, `rmm`.
  - Tests: `test_rmm_session_routes`.
- **Batch 23 (`ca20124`)**: 31 routes, the rest of `/api/v56/rmm-agent/*`
  - *Enrollment* — `modules/rmm/lannoc_rmm_enroll_routes.py`: tokens, registration, the agent installers and the Tech Companion installers.
  - *Check-in* — `lannoc_rmm_checkin_routes.py`: what an agent sends in.
  - *Step-up* — `lannoc_rmm_step_up_routes.py`: Admin PIN, passkey and SSO confirmation, my roles.
  - *Dispatch* — `lannoc_rmm_dispatch_routes.py`: sending commands, restart, bulk actions, event log search, upcoming runs.
  - The customer checks moved from `serve_map.py` to `lannoc_rmm_agent.py`.
  - Router services added: `is_pin_enabled`, `oidc_enabled`, `admin_token_valid`, `sso_step_up_result`, `port`. Switch: `rmm`.
  - Tests: `test_rmm_enroll_and_dispatch_routes`.
- **Batch 24 (`274086c`)**: 21 routes, smart-home hubs
  - In the new `modules/iot/lannoc_smart_home_routes.py`:
    - *IKEA DIRIGERA and Philips Hue*: status, pairing, test, sync, remove, finding a Hue bridge. They share one code path.
    - *Homey*: test, sync, remove.
    - *Home Assistant*: status, test, climate sync, publishing sensors, finding Matter devices, remove.
  - The clients stay in `serve_map.py`, because the settings and the scan loop use them too. Router service added: `smart_home`.
  - Switch: `iot`.
  - Tests: `test_smart_home_routes`.
- **Batch 25 (`db5243d`)**: 11 routes, backups
  - *Map backups and the encrypted offsite copy* — new `modules/map/lannoc_backup_routes.py`.
  - *Google Drive* (upload, test, sign-in) — `modules/integrations/lannoc_gdrive_backup.py`.
  - Router services added: `log`, `new_oauth_state`, `take_oauth_state`, `forget_new_macs_on_map`, `save_runtime_settings`.
  - Two bugs fixed first (`504a56a`).
  - Tests: `test_backup_routes`.
- **Batch 26 (`39de25b`)**: 10 routes, reports and alerts
  - *Automated Reports & Email* (settings, download, send now, mailbox) — `modules/core/lannoc_report_mail_routes.py`. *Send now* and the schedule share their code.
  - *Map alerts* (history, acknowledge, test, digest) — `modules/map/lannoc_alert_routes.py`.
  - Router services added: `history`, `alerts`, `wan_latency`.
  - Four bugs fixed first (`bf8247d`).
  - Tests: `test_report_and_alert_routes`.
- **Batch 27 (`307693c`)**: 16 routes, *Test* and *Sync* of switches, routers and servers
  - Sagemcom, SNMP, HP iLO, MikroTik SwOS and RouterOS, Zyxel Nebula, HP Aruba, Aruba Central: each pair in its client file in `modules/integrations/`.
  - The copied sync code is now `sync_one()` and `sync_list()` in `lannoc_client_sync.py`.
  - Router service added: `network_clients`.
  - A sync that nothing answered said "ok"; fixed after the move (`5af1737`).
  - Tests: `test_network_client_routes`, on the new shared `live_server`.
- **Batch 28 (`1800adb`)**: 10 routes, the last router clients
  - *Home / office router* (ASUS, UniFi, OPNsense, pfSense, Omada, FRITZ!Box: status, live, sync, test) — new `modules/integrations/lannoc_asus_sync.py`.
  - *Nokia SR OS* — `modules/integrations/nokia_client.py`.
  - Router services added: `home_router`, `new_macs`, `alert_settings`, `live_poll_seconds`, `stop_event`.
  - Fixed in their own commits: scan and router sync could be started by a plain link (`35927ac`), and other routers answer like an ASUS (`25a8c63`).
  - Tests: `test_router_client_routes`.
- **Batch 29 (`e184224`)**: 17 routes, tools for the devices on the map
  - In `modules/map/`: *MAC lookup* (`lannoc_mac_lookup.py`), *diagnostics* (`lannoc_diagnostics.py`), *service check and SSDP* (`lannoc_services.py`).
  - In `modules/integrations/`: *device metrics* (`lannoc_metrics_probes.py`), *containers of one device* (`lannoc_docker.py`), *UPS status* (`lannoc_ups.py`), *DNS blocker statistics* (`lannoc_dns_blockers.py`), *LLDP / CDP links* (new `lannoc_lldp.py`).
  - *Domain and certificate tracker* — `modules/security/cert_domain_tracker.py`.
  - *Wake-on-LAN, power actions, smart plugs* — new `modules/automation/lannoc_power_actions.py`.
  - Router services added: `mac_lookup`, `node_macs`.
  - The certificate check held the settings lock; fixed first (`1b675fc`).
  - Tests: `test_device_tool_routes`.
- **Batch 30 (`a70ae0e`)**: 11 routes, the map in and out
  - *Migration bundle and map bundle* — `modules/core/lannoc_bundle_routes.py`.
  - *Setup wizard and factory reset* — `modules/core/lannoc_onboarding_routes.py`.
  - *Pictures* — `modules/map/lannoc_image_store.py`.
  - *Golden baseline* — `modules/map/lannoc_baseline_routes.py`.
  - Whatever replaces the map calls `backup_before_replacing()` first.
  - Router services added: `app_version`, `images`, `setup_tools`.
  - Fixed first (`fec03b3`): any signed-in user could export the settings, an import emptied device passwords, and the wizard made no backup. Also: on Windows a save failed while something read the file (`replace_file()`).
  - Tests: `test_setup_and_bundle_routes`, `test_file_replace`.
- **Batch 31 (`9b398cd`)**: 13 routes, what other systems call
  - *Public API* (`/api/v1/*`, `/api/docs`) — new `modules/core/lannoc_public_api.py`.
  - *Flow webhooks* (`lannoc_automation.py`), *site agents* (`lannoc_site_agents.py`), *ticket inbox* (`lannoc_tickets.py`), *custom probe polling* (`lannoc_noc_pro.py`), *probe enrollment and reports* (`lannoc_probe_hub.py`).
  - Several work without sign-in and check their own secret; the login gate lists them.
  - Router service added: `caller`.
  - Fixed first (`592445b`): a one-time token let in several probes, a read-only user could write to the map, a webhook flow held the settings lock, site agents added known devices twice, and waking a device with two MAC addresses failed.
  - Tests: `test_inbound_routes`.
- **Batch 32 (`9c49be6`)**: 21 routes, what Z9 works out from the map
  - In `modules/map/`: *history* (`lannoc_history.py`), *health score* (`lannoc_health_score.py`), *device history* (`lannoc_device_history.py`), *replay clip* (`lannoc_replay_clip.py`), *enterprise demo* (`lannoc_demo_map.py`), *device runbook* (new `lannoc_device_runbook.py`).
  - In `modules/security/`: *VLAN audit* (`lannoc_vlan_audit.py`), *compliance pack, blocklists and what-if simulation* (`lannoc_chaos_compliance.py`).
  - In `modules/integrations/`: *VPN list and overlay*, *new devices*, *public IP*, *DNS blocker*.
  - In `modules/core/`: *dashboard profiles* (new `lannoc_dashboard_profiles.py`), *sites* (new `lannoc_sites.py`).
  - *Status page data* (`lannoc_status_pages.py`) and *Ansible inventory* (`lannoc_ansible.py`).
  - Fixed first (`54812f1`): empty event texts, the enterprise demo replaced the map without a backup, the DNS blocker could not be switched off, a failed IPv6 lookup counted as a change, and the Ansible inventory lost devices with the same name.
  - Tests: `test_insight_routes`.
- **Batch 33 (`59c09cf`)**: 19 routes, the map, settings and updates
  - In `modules/map/`: *load, save and quick scan* (new `lannoc_map_routes.py`), *who is online and the live stream* (new `lannoc_live_presence.py`).
  - In `modules/core/`: *settings* (new `lannoc_settings_routes.py`), *ping* (new `lannoc_ping.py`), *update check and self-update* (`lannoc_self_update.py`).
  - *WAN latency* (`lannoc_wan_latency.py`), *metrics* (`lannoc_prometheus_metrics.py`), *integration test* (`lannoc_integration_test.py`), *guest link check* (`lannoc_guest_links.py`).
  - Router services added: `build`, `shown_settings`.
  - Fixed first (`c3bd588`): Business Mode refused every second save, the live stream never ended, an older tab set the map version back, the self-update ran without its backup and could run twice, and more in the changelog.
  - Tests: `test_map_and_settings_routes`.
- **Batch 34 (`fa52dc1`)**: 18 routes, signing in
  - *Admin PIN, API key, require-login* — new `modules/core/lannoc_admin_pin_routes.py`.
  - *Single sign-on and 2FA* — `modules/core/lannoc_sso.py`, `modules/core/lannoc_totp.py`.
  - *Business Mode login and logout* — `modules/core/business_mode.py`.
  - Sessions and the limit on tries stay in `serve_map.py`, because the gates use them. Router service added: `sign_in`; `sso_step_up_result` is gone.
  - Fixed first (`544f02d`, `9147f3c`): no limit on passwords and codes, the SSO certificate was not checked, the SSO session was in the address, an SSO user named *admin* took over the built-in account, 2FA could be skipped or turned off for others, and more in the changelog.
  - Tests: `test_sign_in_routes`.
- **Batch 35 (`bc5d7f4`)**: 31 routes, `/api/v59/*`
  - *Deep Control window*, new files in `modules/rmm/`: `lannoc_rmm_probe_mode.py`, `lannoc_rmm_remote_files.py`, `lannoc_rmm_config_editor.py`, `lannoc_rmm_app_catalog.py`, `lannoc_rmm_usb_guard.py`, `lannoc_rmm_filevault.py`. `lannoc_rmm_endpoint_tools.py` keeps the shared checks.
  - *Network sensors*, new files in `modules/security/`: `lannoc_dnsbl_audit.py`, `lannoc_dhcp_arp_guard.py`, `lannoc_snmp_trap_receiver.py`, `lannoc_port_vlan_audit.py`.
  - Switches: `rmm`, `audit`.
  - Fixed first (`e93f9c8`): the role check of the whole chain never refused anyone.
  - Fixed after the move (`755354c`): a registry write emptied its key, there was no step-up, and other customers' endpoints were visible.
  - Tests: `test_rmm_endpoint_tools_routes`, `test_net_sensor_routes`. 24 of 26 failed on the old code.
- **Batch 36 (`eed6323`)**: 31 routes, the rest of `/api/v60/*`
  - In `modules/rmm/`: *customer portal* (`lannoc_customer_portal.py`), *warranties* (`lannoc_hardware_warranty.py`), *runbooks* (`lannoc_runbook_wiki.py`).
  - In `modules/security/`: *step-up policy and passkeys* (`lannoc_stepup_policy.py`), *port exposure* (`lannoc_port_exposure.py`), *packet storm* (`lannoc_packet_storm.py`).
  - In `modules/map/`: *cable labels* (`lannoc_cable_labels.py`), *floor plan walls* (`lannoc_floorplan_walls.py`), *Ask My Network* (`lannoc_ask_network.py`).
  - *Mobile push* (`modules/automation/lannoc_mobile_push.py`) and *MDM connectors* (`modules/integrations/lannoc_mdm_connectors.py`).
  - Switches: `portal`, `rmm`, `audit`, `map`; none for mobile push.
  - Fixed after the move (`b84ee5f`): a passkey could be added without a confirmation, other customers' data was visible, and a warranty lookup erased the date.
  - Tests: `test_customer_portal_routes`, `test_passkey_policy_routes`, `test_warranty_routes`, `test_runbook_wiki_routes`, `test_port_exposure_and_storm_routes`, `test_mobile_push_and_mdm_routes`, `test_labels_walls_and_ask_routes`.
- **Batch 37 (`e436a5e`, fixes `307ae36`)**: 16 routes, `/api/v61/*`
  - `modules/rmm/lannoc_msp_hub.py` is gone. Its features are now:
    - In `modules/core/`: `lannoc_omni_search.py`, `lannoc_home_view.py`, `lannoc_airgap_bundle.py`.
    - In `modules/rmm/`: `lannoc_msp_dashboard.py`, `lannoc_msp_billing.py`, and `lannoc_msp_fleet_data.py`, the shared reader with the customer check.
    - In `modules/automation/`: `lannoc_flow_integrations.py`, `lannoc_power_schedule.py`.
  - Fixed after the move: search, dashboard and flow palette read files and fields that nothing writes, and other customers' data was visible.
  - Tests: `test_omni_search_routes`, `test_msp_dashboard_and_billing_routes`, `test_flow_integrations_routes`, `test_power_schedule_routes`, `test_airgap_bundle_routes`.
- **Batch 38 (`a0a8af2`, fixes `678ee91`)**: 16 routes, `/api/v62/*`
  - `modules/security/lannoc_pcap_ca.py` is gone, replaced by `lannoc_private_ca.py` and `lannoc_packet_capture.py`.
  - *Traceroute* — `modules/automation/lannoc_wan_trace.py`. *IPAM tools* — `lannoc_subnet_planner.py`, `lannoc_stale_addresses.py` and `lannoc_dns_zone_export.py` in `modules/map/`.
  - *App updates* stay in `modules/rmm/lannoc_app_patching.py`; *bufferbloat* joined the speed test store in `lannoc_wan_speedtest.py`.
  - Fixed after the move: the CA and the packet capture did nothing real.
  - Tests: `test_private_ca_routes`, `test_packet_capture_routes`, `test_app_patching_routes`, `test_wan_trace_and_bufferbloat_routes`, `test_ipam_tools_routes`. A new test checks that every permission name in the code is one a role can have.
- **Batch 39 (`f9ecf31`, fixes `67475a7`), the last one**: 34 routes, `/api/v63/*`, 13 modules with one feature each
  - In `modules/rmm/`: `lannoc_session_replays`, `lannoc_golden_templates`, `lannoc_endpoint_merge`, `lannoc_msp_contracts`, `lannoc_rmm_ai_script`.
  - In `modules/integrations/`: `lannoc_idle_resources`, `lannoc_mesh_overlay`. In `modules/map/`: `lannoc_rack_power`.
  - In `modules/core/`: `lannoc_custom_dashboards`, `lannoc_ha_snapshot`. In `modules/security/`: `lannoc_honeypot_sensors`.
  - In `modules/automation/`: `lannoc_alert_correlation`, `lannoc_warroom_report`.
  - Gone: `lannoc_rmm_routes.py`, `lannoc_fleet_intel.py`, `lannoc_ha_honeypot_ai.py`. A third of `lannoc-rmm-extensions.js` is now ten scripts, one per feature.
  - Fixed after the move: most of these features showed invented results.
  - Tests: eleven new files with 63 tests, and `test_card_anchors`, because two cards waited for page parts that never existed.

The `/api/*` chain in `serve_map.py` is empty: what remains there are the gates, the pages and static files, the scan loop, the shared settings and the clients.

Nothing is left to move in Step 4. (The earlier 134 routes counted six prefix checks as routes, and counts before Batch 36 only looked at `serve_map.py`.)

Still open, for the audit:
- The old product name is in the User-Agents of the PSA sync (`LAN-NOC-PSA-Sync`) and `lannoc_visibility.py`, and in the default ticket subject *LAN NOC Alert*.
- Scripts look up page parts that nothing creates, so what hangs on them never shows. Some are only fallbacks; check each:
  - `lannoc-room-view.js`: `v50-iso-slide` (not dead after all: the room view makes it itself)
  - `lannoc-printable-binder.js`: `btn-export-json`; `lannoc-device-runbook.js`: `inspector-body`
  - `lannoc-security.js`: `btn-help-menu`, `v42-btn-wifi`, `v42-ssl-card`, `v46-canary-card`, `viz-overlay`
- `LanMapUI.confirm()` says *Confirm* and *Cancel* in English where a caller passes no texts of its own.

**After the last batch: audit of all batches.** Go through the earlier commits once more for what was missed:

- routes that a read-only user, a guest or a plain link can reach, GET routes that change something or show secrets above all
- secrets in answers and exports
- network calls while a lock is held
- settings or fields lost in a move
- answers that say "ok" after a failure
- behaviour that changed without a test

Batches 1–24 come first: from Batch 25 on, tests ran against the old code before each move.

The router (`modules/core/lannoc_router.py`) is audited too, with the gates in front of it in `serve_map.py`:

- path matching against the exact paths in the gate lists: prefix routes, trailing slashes, encoded or doubled characters
- the module switches
- errors that reach the caller
- body size and type
- the step-up and role helpers

Audit progress:
- **Router and gates**
  - *Checked*: every route compared with the gate lists. No GET route writes to the data folder when it is asked without parameters.
  - *Fixed*:
    - The customer check of `/api/v56/rmm-agent/*` depended on the Content-Type (88 routes).
    - `/api/v82` had 13 POST routes without a gate and an install route without a role.
    - Eight lists and exports ignored the customers of the role.
    - Unexpected errors go to the server log; the caller gets `errServerLog` or `errNotANumber` instead of Python's text.
  - *How it works now*: requests that name a session, rule, command, group, schedule, run or token are looked up in `lannoc_rmm_scope_gate.py` before the router. Quick Jobs, LAPS, CVE patches, policies, billing and portal links check their role and customers themselves.
  - *Left*: 164 places in 72 modules catch errors themselves and pass the text on. Look at them in each module's batch and use `lannoc_router.error_answer()` where the text can be Python's own.
  - *Tests*: `test_customer_scope_gates`.
- **Batch 1 (certificates, maintenance windows, CVE scan, LAPS) and patch rings**
  - *Fixed*:
    - Five checkers could not read a self-signed or expired certificate; they share `modules/core/lannoc_cert_info.py` now.
    - Maintenance windows ended early, a group window matched nobody, and none held back endpoint tickets.
    - The CVE list had three wrong entries and matched programs by a part of their name.
    - LAPS refused account names with letters outside A–Z.
  - *Left*: patch rings send nothing. The tab says so, and building them is on the roadmap.
  - *Tests*: `test_cert_info`, `test_maintenance_endpoints`, `test_cve_matching`.
- **Batches 2 and 3 (policies, PSA, module switches, enterprise operations, ComStore)**
  - *Works*: custom fields in scripts, patch policies with *Evaluate Now*, the hash chain of the compliance log.
  - *Fixed*:
    - The scorecard read fields no agent sends, and five flow blocks had no code behind them.
    - ComStore ran Windows commands on Linux and macOS.
    - Invoices could bill a month twice.
    - The configuration rules never saw a backup, and seven module switches hid nothing.
  - *Left*: saved only, and labelled so on the page: tenancy, session recording, patch cache, lazy loading, PostgreSQL, M365 and EDR.
  - *Tests*: `test_executive_scorecard`, `test_flow_endpoint_blocks`, `test_comstore_scripts`, `test_invoice_periods`.
- **Batches 4 and 5 (Audit and Stats cards, shutdown sequences, local AI)**
  - *Result*: of 16 features, 3 worked as described (cable book, change log, ping matrix) and 13 in part.
  - *Fixed*:
    - A live shutdown never ran, and the answer still said "ok".
    - Watchdogs and linked sites were only asked when someone pressed the button.
    - The canary trap stayed closed after a restart.
    - Camera discovery and the traffic list were always empty.
    - The CVE list named devices by a part of their name.
    - SMART, PoE and the firewall matrix showed made-up values.
  - *Not tried*: a real SSH shutdown, UPS or camera.
  - *Tests*: `test_canary_cve`, `test_shutdown_seq`, `test_services_and_sites`.
- **Batches 6 and 7 (NetFlow, switch ports, rack sensors, internet lines, offsite backup, plugins, war room, remote edge, tickets, status pages, standby servers, reports)**
  - *Fixed*:
    - Every signed-in user got the passwords of the offsite backup, and the ZIP that holds them.
    - Locks in the war room stopped nobody. Power buttons, endpoint and bulk restarts, flows and self-healing check them now (`lannoc_automation_locks.py`).
    - The multi-WAN lines were only checked when someone pressed the button.
    - Unknown values showed as 100 %, 0 ms or online.
    - *Bounce PoE* never did anything and is gone.
    - Linux and Windows installers left out the standby servers.
  - *Not tried*: a NAS, SFTP, Google Drive, Shelly and SNMP sensors, an agent changing servers.
  - *Tests*: `test_automation_locks`, `test_offsite_backup_routes`, `test_tickets_and_status_pages`, `test_device_locks`, `test_internet_lines`, `test_rack_sensors`, `test_netflow_switch_saved`.
- **Batches 8 and 9 (branding, helpdesk tickets, IT Glue, Wi-Fi channels, presence, spot price, TLS and SSH check, NetBox / Snipe-IT, sounds, advisor, subnet planner, power cuts, assets, self-healing, site agent, Alert Routing, IPAM, LLDP, change feed)**
  - *Fixed*:
    - The site agent download put the site name into the script unchecked, and the script did not check the server's certificate.
    - *Alert Routing* sent only its test message.
    - *LLDP / CDP* never asked a switch.
    - The CMDB sync wrote nothing anywhere. The card is a comparison now, because that is what it can do.
    - IT Glue counted devices as synced without a key.
    - Outages opened no helpdesk tickets and recoveries closed none.
    - Self-healing said it had worked when it had not.
  - *Not tried*: Zendesk, Jira, Zoho, Zammad, IT Glue, NetBox, Snipe-IT, Home Assistant webhooks, LLDP on real switches, the site agent on a real Linux box.
  - *Tests*: `test_site_alerts`, `test_alert_followup`, `test_ipam_lldp`, `test_ops_advisor`, `test_psa_and_itglue`, `test_crypto_cmdb_audio`, `test_wifi_presence_spot`.
- **Batches 10 and 11 (flow builder and scheduler, approvals, SSH keys, console, Wake-on-LAN, backup check, restore drill, syslog rules, quarantine, client networks, JSM Assets, replacement forecast, power cost, PrusaLink)**
  - *Fixed*:
    - The backup check called a backup good because it was switched on, or because a file was new.
    - *Quarantine* blocked nobody, *workspaces* switched nothing, and *JSM Assets* said devices were ready without settings. They now say what they do and don't do.
    - Syslog and trap rules were never compared with a message.
    - The replacement forecast read a place where nothing is saved.
    - A flow with several triggers ran the branches of all of them, a trigger during a pause was lost, and the 26th flow pushed out the oldest one.
  - *Left*: nothing. SSH host keys are checked since 2026-12-25.
  - *Not tried*: Atlassian, Wake-on-LAN on real devices.
  - *Tests*: `test_flow_engine`, `test_ssh_keys_console`, `test_syslog_rules`, `test_backup_audit`, `test_jsm_assets`, `test_automation_live_routes`.
- **SSH on a real Windows Server 2025**
  - *Tried*, with commands that only read: key vault, console, saved keys, flow blocks, a shutdown step.
  - *Fixed* in `run_remote_script`: long scripts, XML errors, `param` scripts, exit codes. Shutdown steps work without bash.
  - *Not tried*: a real shutdown.
  - *Tests*: `test_ssh_keys_console`.
- **Batches 12 and 13 (Business Mode, flow webhooks, secrets bridge, riser links, mobile page and alerts)**
  - *Result*: of 12 features, 2 worked as described (connection test, own settings), 9 in part, browser alerts not at all.
  - *Fixed*:
    - In Business Mode every map change made by the server itself was lost.
    - Turning Business Mode on too early locked everyone out.
    - Setting the admin password the way the card told took the admin's rights away.
    - Read-only users could read accounts, sessions and webhook secrets.
    - Two of the three alert switches did nothing, and browser alerts were never shown.
  - *Not tried*: PostgreSQL, MySQL and SQL Server, Vault, Bitwarden, 1Password, a notification in a real browser.
  - *Tests*: `test_business_mode_routes`, `test_business_mode_map`, `test_page_alerts`, `test_automation_routes`.
- **Batch 14 (ARP guard, path tracer, inbox, runbooks, Docker port map, racks, Wake-on-LAN schedules)**
  - *Fixed*:
    - The path tracer read `edges` while the map stores `links`. The old test used `edges` too, so it passed.
    - The ARP guard could not read what Linux prints and called that clean.
    - The Docker port map looked for map devices nothing creates.
    - A schedule was missed when the loop was busy during its minute, and one broken entry stopped everything after it.
    - The compliance pack checked github.com and cloudflare.com; it takes the tracked certificates now.
  - *Removed*, because nothing used them: `/api/v42/ssl`, `/api/v42/ssl/targets`, `/api/v42/docker-map`, the old speed test functions.
  - *For developers*: MAC addresses of a map device come from `node_macs()` and `clean_mac()` in `lannoc_common.py`.
  - *Left*: the default rack is called "Main Homelab Rack" in every language, and devices can be dragged on top of each other in the rack.
  - *Not tried*: a real Linux server, a real Docker host, waking a real computer.
  - *Tests*: `test_watchtower_rack_wol_routes`.
- **Batch 15 (network probe, NetBrain, containers, mesh ping, iperf3, expiry calendar)**
  - *Tried*: the real probe script enrolled and reported to a test server over loopback.
  - *Fixed*:
    - Certificate alerts never came: the scan stores `certDaysLeft` and `latencyMs`, but the readers used other names.
    - `build_expiry_calendar()` read two files nothing writes.
    - The NetBrain sidecar claimed an NPU engine but has fixed rules; it says so now.
    - A flow test failed every night between 22:00 and 07:00.
  - *For developers*:
    - A probe's device is found by MAC first, by address only when one of the two has no MAC, and never a device of another probe (`_MapIndex`).
    - `seen_by_agent()` keeps devices behind a probe out of the local scan for three reports.
    - Router service `device_status_changed(node, now)`: history, alert and paging for a device another site reported.
  - *Left*: the reason Docker or Kubernetes gives for an error is in English.
  - *Not tried*: a probe on Linux or a Raspberry Pi, a real Kubernetes cluster, iperf3 or local model.
  - *Tests*: `test_remote_probe`, `test_netbrain`, `test_probe_container_nettools_routes`.
- **Batch 16 (Ansible, Syncro / Datto, Google Cloud, Docker and Proxmox actions, LLDP, status page)**
  - *Result*: of 8 features, 3 mostly worked (Docker actions, tunnels, port matrix), 4 in part (Ansible, Syncro / Datto, Google Cloud, LLDP), Proxmox actions not at all. The Kuma part of the status page showed nothing.
  - *Fixed*:
    - Proxmox read settings nothing saved; `/api/v37/proxmox/config` saves them now, for quick actions, flows and self-healing.
    - Two settings cards opened empty and wiped what was saved.
    - `/status` is made by `build_status_page_html()`; the second page maker was never called and is gone.
  - *For developers*: `Remembered` keeps good answers of an outside service for a while, `LanMapCore.setPlaceholder()` changes a placeholder for good, and `MAP_WRITE_POST_PATHS` holds the routes that need only *map:write*.
  - *Left*: reasons an outside service gives are in its own language. `/status` can be opened without signing in, by design.
  - *Not tried*: a real Ansible, Semaphore, AWX, Syncro, Datto, Google Cloud, Proxmox or Uptime Kuma, and LLDP on a real switch.
  - *Tests*: `test_outside_consoles`, `test_ansible_rmm_gcp_lldp_status_routes`, `test_ipam_lldp`.
- **Batch 17 (TrueNAS pools, port baseline, map notes, VPN mesh, digest, AI cards, vendor integrations, syslog and traps, cable tracer, address conflicts, firmware)**
  - *Result*: of 15 features,
    - 5 mostly worked: TrueNAS pools, Home Assistant power, the VPN card, AI flow building, syslog.
    - 7 in part: port baseline, map notes, executive summary, vendor clients, traps, tracer, address conflicts.
    - Not what they said: map query, import matcher, firmware check, and the incident report without a model.
  - *Fixed and new*:
    - `fetch_truenas_pools()` never falls back to `http://`.
    - `poll_if_due()` in `lannoc_device_poll.py` polls the vendors on a schedule, the Proxmox of the settings included.
    - `/api/v29/annotations` takes `{put}` or `{remove}` for one note, and needs only *map:write*.
    - `_read_trap()` decodes traps of version 1 and 2c.
    - A text without a model holds only recorded facts, and `writtenBy()` tells who wrote it.
  - *For developers*: `LanMapApp.highlight(ids)` dims every other device on the map; `null` ends it.
  - *Left*: the incident report is in English unless a model writes it, version 3 traps cannot be read, and the firmware list is short and kept by hand.
  - *Not tried*: real Netgear, Linksys, ZTE, Huawei, FortiGate, Kasa and HomeKit devices, a real trap sender, a real model.
  - *Tests*: `test_ai_reports_import_and_map_query`, `test_vendor_clients_and_polling`, `test_network_checks_and_traps`, `test_noc_v29_v35_v51_routes`.
- **Batch 18 (Checkmk, Azure, fibre, AWS and Cloudflare, Git backup, incidents, drift, multi-WAN, ISP scorecard)**
  - *Result*: of 9 features,
    - 1 worked: multi-WAN.
    - 5 in part: Checkmk, Azure, fibre, AWS / Cloudflare, Git backup.
    - 3 not what they said: incident log, configuration drift, ISP scorecard.
  - *Fixed*:
    - Restore from Git called a backup method that does not exist and hid the error.
    - Drift hashed the open ports, not the configuration, and had no schedule.
    - The incident log used the time between events as the length of an outage.
    - The ISP scorecard fell back to 100 % and an invented plan.
    - `/metrics` had the same series twice for pools of the same name.
  - *For developers*:
    - `open_url()` in `lannoc_common.py` for requests with a password or token: it follows no redirect.
    - `secret_for()` keeps a saved secret with the server it was saved for.
    - `LanMapCore.addMapNode()` adds a device to the map, `errorText()` gives the translated error of an answer, `LanMapCore.qrSvg()` draws a QR code (up to 134 bytes).
  - *Tried*:
    - Git backup on a real Gitea 1.27: test, push, compare, a map of 2 MB, wrong and read-only tokens.
    - `/metrics` with a real Prometheus 2.53.
    - The cards in a browser with synthetic services.
  - *Left*: a baseline from before this version has to be approved again. Reasons an outside service gives are in its own language.
  - *Not tried*: a real Checkmk, Azure, AWS, Cloudflare, GitHub or GitLab, and a real fibre modem.
  - *Tests*: `test_config_drift`, `test_incident_log`, `test_isp_scorecard`, `test_checkmk_and_safe_requests`, `test_cloud_overviews`, `test_git_backup_repository`, `test_fibre_modem_reading`, `test_prometheus_metrics`.
- **Batch 19 (rules, probes, Quick Jobs, customer portal, M365 / EDR, own wordings, TLS)**
  - *Result*: of 7 features,
    - 0 worked fully.
    - 5 in part: rules, probes, Quick Jobs, own wordings, TLS.
    - 2 not what they said: customer portal (tickets reached nobody), M365 / EDR (saved only, and the card says so).
  - *Fixed*:
    - A private key with a passphrase made OpenSSL ask on the console while the TLS lock was held.
    - Portal tickets were kept in a store of their own, and tokens could not be revoked.
    - Rules ran only by the button.
    - One bad SNMP OID stopped the poll of all probes.
    - Quick Jobs cut long scripts and long endpoint lists.
  - *For developers*:
    - `rule_given` in `z9_noc_pro.json` remembers what a rule gave an endpoint, so changes by hand stay.
    - `TlsServerManager._install()` is the only place that writes the certificate, the key and `key.pass`.
    - Checks of the TLS card carry `detail_key` and `detail_params` for the page.
  - *Tried*: the cards in a browser in Finnish, with synthetic endpoints; HTTPS with an encrypted key over a real connection.
  - *Tried later*: SNMP probes on a real MikroTik switch.
  - *Not tried*: the real Let's Encrypt, a Quick Job on a real endpoint after this change.
  - *Example addresses* in the texts and forms no longer look like a real network.
  - *Tests*: `test_rules_probes_jobs_portal_tls`, `test_noc_portal_i18n_tls_routes`, `test_probe_alert_tickets`, `test_modules_and_noc_pro`.
- **Batch 20 (RMM settings and fleet admin)**
  - *Result*: every part did something, but these only in part: groups, schedules, onboarding, log alerts, maintenance windows, scripts, updates, rolling runs, command history, links to the map.
  - *Fixed*:
    - Deletes left no audit entry, and `actor` was missing from the saves.
    - Rolling runs did not wait for a real restart.
    - Log alerts read the whole file every time.
    - Linux patching covered only apt, dnf and yum.
    - `is_agent_online()` is the one place that says whether an endpoint is online.
    - `pkill -f` in the uninstall scripts found the script itself. `[.]` in the pattern prevents it.
  - *Databases*, found with real servers:
    - MySQL 8 needs TLS for the first sign-in of an account: `caching_sha2_password`.
    - `RETURNING version` was not translated for MySQL and SQL Server.
    - `translate_outside_literals()` in `pg_client.py` keeps texts out of the SQL translation of all engines.
  - *Tried*:
    - The Business Mode tests on real PostgreSQL 17, MySQL 8.4 and MariaDB 11.4.
    - Semaphore 2.10 with a playbook that works and one that fails, and Uptime Kuma 2 with four monitor states.
    - The network probe on a Raspberry Pi: enrol, report, import, update itself, revoke.
    - The Python agent in an Alpine container: install, command, update scan, install with one update blocked, log alert, uninstall.
    - The cards in a browser in Finnish, with synthetic endpoints.
  - *Left*: names of the ready-made scripts are in English.
  - *Tried later*:
    - SQL Server 2022 Express with the Business Mode tests. Each query started a PowerShell of its own (1.1 s); `_ask_worker()` in `mssql_client.py` now keeps one open.
    - The network probe as a systemd service on an x64 Ubuntu server: enrol, restart, update itself, revoke.
    - SQL Server from Linux, with `pymssql` 2.4 on Alpine and 2.3 on Debian. `_freetds()` writes the settings file that makes FreeTDS encrypt and check the certificate.
  - *Not tried*: AWX, a rolling run over real endpoints, the native agent's uninstall after this change.
  - *Tests*: `test_rmm_fleet_admin`, `test_rmm_agent_removal`, `test_database_engines`, `test_probe_alert_tickets`, `test_rmm_admin_routes`.
- **Batch 21 (work on one endpoint)**
  - *Result*: of 14 features,
    - 3 worked: *Identify*, *Report now*, the recovery key.
    - 8 in part: services, watched files, registry, canary, live logs, Task manager, Wake-on-LAN, Safe Mode.
    - 3 not what they said: administrators, isolation, *Pull & Update* of containers.
  - *Fixed*:
    - No agent ever sent the administrators, so the card had nothing to compare.
    - Isolation left incoming traffic, IPv6 and programs with a rule of their own open.
    - The state on the page changed when a command was queued, not when it had run.
    - A search for "win" also found "darwin", so Macs got PowerShell.
    - Watched files sent the text of password files.
  - *For developers*:
    - `effect=` of `dispatch_signed_command()` says what a command changes. `lannoc_rmm_command_effects.py` applies it when the result comes in.
    - `background=True` keeps a repeated check out of the command history. `lannoc_rmm_endpoint_checks.py` sends them.
    - `commands/history?cmd_id=` gives one command. `null` means a background check that worked.
    - `LanNocEpTools.run()` in `lannoc-rmm-endpoint-tools.js` sends a command and follows it.
    - `reloadRmmPage()` fetches and draws. `renderRmmTabView(true)` only draws what the page has.
    - `os_kind()` is the only way to tell systems apart.
  - *New files*:
    - Server: `lannoc_host_isolation`, `lannoc_rmm_command_effects`, `lannoc_rmm_endpoint_checks`, `lannoc_rmm_file_integrity`.
    - Page: `lannoc-rmm-endpoint-tools`, `lannoc-rmm-admin-accounts`, `lannoc-rmm-registry`, `lannoc-rmm-host-isolation`.
  - *Tried*:
    - Windows Server 2025: services, processes, files, logs, accounts, registry, inventory, isolation.
    - A Raspberry Pi (services, processes, files, logs), and Debian and Alpine containers (accounts, administrators, isolation).
    - Containers on a real Docker 28, with and without Compose.
    - The cards in a browser in Finnish, with synthetic endpoints.
  - *Not tried*: a real Mac, Podman, a real Safe Mode restart, isolation through a real agent.
  - *Left*: the start type of a service can only be changed through the API.
  - *Tests*: `test_rmm_endpoint_actions`, `test_rmm_services`, `test_fleet_ops`, `test_rmm_ops_routes`.
- **Batch 22 (live sessions)**
  - *Result*: of 13 features,
    - 3 worked: sessions without consent on servers, the shared clipboard, the chat.
    - 7 in part: picture and input, consent, privacy curtain, *Fix Headless*, web terminal, file manager, session log.
    - 3 did not work: WebRTC, dropping a small file, the shortcuts for the screens.
  - *Fixed*:
    - `stopped` did not exist in `startRdWebRtc()`, and the error was swallowed.
    - `rd_agent_sync()` took a late picture as a sign of life and made an ended session active again.
    - Input was queued before the user had agreed.
    - The command that starts a session stayed in the queue after the window was closed.
    - Nothing ended a session whose browser was gone.
    - The server kept only the last changed parts of the picture.
  - *For developers*:
    - `lannoc_live_session_sweep.py` runs once a minute and ends sessions by `operator_seen_ts` and `agent_seen_ts`. The limits are at its top.
    - A session ends once: `ended_ts` is set, and nothing changes its status afterwards.
    - `tiles` of a Remote Desktop session holds each changed part with its number. A poll gives the last whole picture and what is newer than the page has.
    - `session_refusal()` in `lannoc_rmm_scope_gate.py` asks again whether the caller may see a session. An open WebSocket does so every 20 seconds.
    - `_live_launch_failed()` tells all three kinds of session that their helper did not start.
    - The agent feature `fs-own-config` means that `fs-helper` reads the address and token from the agent's config.
  - *Removed*: the hidden Remote Desktop script for Linux. It was never offered on the page and did not ask for consent.
  - *Tried*:
    - A Raspberry Pi with its own config folder: terminal, file manager, links, owners and rights, a helper that cannot start.
    - Windows Server 2025 with the agent program of v5.28.0: terminal, file manager, Remote Desktop on the sign-in screen, privacy curtain.
    - The page in a browser in Finnish, with a synthetic endpoint. WebRTC with a synthetic partner in the same page.
  - *Not tried*: WebRTC with a real agent, mouse and keyboard in Remote Desktop on a Mac (the picture, the permission question and the ending were tried on a real Mac later, see below), the change to the agent program (built by CI only).
  - *Left*:
    - The consent question and the chat window on the endpoint are in English.
    - The Mac helper still gets the token on its command line, because it runs as the user, who may not read the config.
    - No agent reports the signed-in Windows sessions, so the list to pick one never appears.
  - *Tests*: `test_live_sessions`, `test_rd_webrtc`, `test_rmm_session_routes`, `test_session_replays_routes`, `test_lannoc_core`.
- **A real Mac (after Batch 22)**
  - *Result*: on macOS 13 (Intel), as a normal user with an agent of its own, these worked: enrolment, terminal, file manager, processes, services, logs, inventory, updates, watched files, script alerts.
  - *Fixed*:
    - The agent's config with its token was readable by every user.
    - Root wrote to fixed names in `/tmp` in four scripts and in the installer.
    - `find_bin` took the copy in the app bundle, which an update of the agent does not touch when the service runs `/usr/local/bin/lannoc-agent`.
    - Log times had no time zone.
  - *For developers*:
    - The Remote Desktop helper on a Mac runs as the signed-in user, who may not read the config. The start script gives it the certificate pin.
    - A script for a Mac keeps lists in variables, or uses `mktemp`. `test_mac_agent` checks this.
  - *Tried with root (v5.28.1)*: starting, stopping and restarting a service and its start type, accounts, the alert for a new administrator, owner and rights of a replaced file, the terminal, isolation and restoring, Remote Desktop (consent, picture, end of the session).
  - *Good to know*:
    - A Mac that runs a newer macOS through OpenCore Legacy Patcher (`amfi=0x80`) never asks for *Screen Recording*: the app is not in the list, and has to be added with **+**.
    - macOS holds the program that started the agent responsible for the permissions. An agent started from Terminal needs them for Terminal, so a test starts it through launchd.
  - *Not tried*: the fixes after v5.28.1 on a Mac, mouse and keyboard in Remote Desktop, a Mac without the patcher, Homebrew (tried with a synthetic one), installing and removing the agent.
  - *Fixed after v5.28.1*:
    - The agent's update replaced the link `/usr/local/bin/lannoc-agent` with a file, because macOS names the link and not the program behind it. `program_file()` follows it now.
    - `renew_app_copy()` brings an old program in the app bundle to the version of the agent that starts. It compares versions, because signing the app changes its bytes.
    - *Restore network* on a Mac always reported success.
    - `softwareupdate --no-scan` does use the network. It hung on an isolated Mac, and the check-in with it. `update_cache()` searches in the background on every system now, not only on Windows.
    - The helper opened the *Screen Recording* settings over macOS' question about *Accessibility*. The settings now open after that is answered.
    - The Remote Desktop guide named `/usr/local/bin/lannoc-agent`; macOS wants the app bundle.
    - A helper waiting for permissions ends about a minute after its server is gone.
  - *Tests*: `test_mac_agent`.
- **Batch 23 (RMM: enrollment, check-in, step-up, dispatch)**
  - *Result* (15 features):
    - 6 worked: enrollment tokens, a script on one endpoint, on a target, a single restart, passkeys and single sign-on as confirmation (only synthetic ones).
    - 7 in part: the installers, the Tech Companion, check-in, command results, the event search, support requests, the PIN question.
    - 2 did not work: bulk scripts and restarts from the page, the Windows event log.
  - *Fixed*:
    - `ensureRmmStepUp()` answers yes or no, but the bulk bar sent that answer as the token.
    - The PIN question had no limit on tries. `admin_pin_ok()` in the router now uses the limit of the sign-in.
    - No agent sent `event_logs`. The reader in `win_native.rs` was never called, and is gone.
    - Rows made from the short list of errors had the time of the check-in, so every check-in made them new.
    - The warranty lookup ran while `_STATE_LOCK` was held.
    - `submit_command_result()` took a second result for the same command.
    - `running` commands were never timed out.
    - An uninstalled endpoint left the store before its agent had confirmed anything.
    - The event stream kept its connection open and did not read `Last-Event-ID`.
  - *For developers*:
    - `lannoc_rmm_event_log.py` keeps the event logs in `rmm_event_logs/`, one file per endpoint. In the store they made each check-in three times slower with 200 endpoints. `event_logs_at` in the telemetry says that an agent sends them.
    - The agent reads the event log every 2 minutes and sends it only then. `None` from `read()` means an older agent, an empty list means no events.
    - `rmmHeaders()` holds the role and the confirmation. Use it for every RMM request; `adminHeaders()` leaves the role out.
    - `_body()` in the check-in routes turns NaN and Infinity into nothing. Not in the server for all routes: a wall with a broken end would then start at 0.
    - Installers download next to the final place, enroll, and only then stop the old agent.
  - *Tried*:
    - A throwaway Debian container on a Raspberry Pi: both Linux installers, again over a running agent, with a refused token; the Tech Companion twice.
    - Windows Server 2025: reading the event log (100 events, 0.4 s), the Tech Companion twice.
    - The page in a browser in Finnish: event search, a bulk script with and without skipped endpoints.
  - *Not tried*: the changed agent program (CI builds it), the Windows and Mac installers from start to end, the Tech Companion on a Mac, a real passkey, a real warranty service.
  - *Left*: the same computer enrolled twice, and a sign-in for support requests (both on the roadmap). Windows logs each update of the agent as *terminated unexpectedly*, because the agent ends itself to be started again.
  - *Tests*: `test_rmm_check_in_and_bulk`, `test_rmm_enroll_and_dispatch_routes`, `test_rmm_ops_permissions`.
- **Batch 24 (smart-home hubs: DIRIGERA, Hue, Homey, Home Assistant)**
  - *Result* (16 features):
    - 3 worked: DIRIGERA pairing, finding a Hue Bridge, the Homey test.
    - 12 in part: Hue pairing, all four syncs, the Home Assistant test, pushed sensors, the Matter scan, removing devices, automatic sync, the drift alert, the IoT tab.
    - 1 did not work: *Hide Zigbee*. Its button was gone and its code always said no. Removed; the sub-maps do this now.
  - *Fixed*:
    - The status scan only knew DIRIGERA and Hue. `sync_on_scan()` reads all four.
    - `apply_dirigera_snapshot()` did nothing when the hub was not on the map, and still answered that it went well.
    - An empty or broken device list counted as an answer.
    - Hue: `unidirectional_incoming` counted as unreachable, a failed `zigbee_connectivity` as reachable, and pairing fell back to HTTP.
    - Homey: unknown protocols became `zigbee`, and the hub was found by name before its address.
    - Home Assistant: battery by part of a name, a made-up hub id `gw-1`, no units.
    - A manual sync took an online-to-offline change away from the scan, so the critical alert was missed.
    - Found on the way: `run_quick_scan()` looked up the names of unknown devices one by one while holding `_scan_lock` (220 s with 44 devices). `name_new_devices()` asks for all at once and waits 5 s.
  - *For developers*:
    - `lannoc_hub_map.py` holds what the clients share: the hub node, changes for the history, and errors with a key.
    - A client raises when an answer is not complete. Never return an empty list for a failure.
    - `lannoc-hub-state.js` translates state texts. The server writes them in English, with ` · ` between them.
    - DIRIGERA parts share a `relationId`. `_join_parts()` joins sensors and remotes, not lamps or outlets.
    - Home Assistant counts a refused template as a failed sign-in, so `_areas()` asks once and then not again until the settings change.
  - *Checked against*: [dirigera-openapi](https://github.com/bombsimon/dirigera-openapi), [openhue-api](https://github.com/openhue/openhue-api), the [Homey Web API](https://api.developer.homey.app/) and the [Home Assistant REST API](https://contributors.home-assistant.io/core/internals/rest-api/).
  - *Tried*:
    - A real Home Assistant 2026.4, read only: sign-in, version, units, the room template. It had no thermostats.
    - The Matter and Thread scan in a real network.
    - Synthetic hubs for the rest, and the pages in a browser in Finnish.
    - Jonne's real DIRIGERA with 70 devices on v5.29.0: rooms, batteries and offline states are right.
  - *Not tried*: a real Hue Bridge or Homey, a real thermostat, pushing sensors to a real Home Assistant.
  - *Tests*: `test_smart_home_hubs`, `test_smart_home_routes`, `test_new_device_names`.
- **Batch 25 (backups: map backups, offsite copy, Google Drive)**
  - *Result* (14 features):
    - 4 worked: listing and making map backups, restoring one, the encryption, the Google Drive test.
    - 9 in part: download, *Local Auto*, the offsite copy to a folder, WebDAV and S3, its schedule, Google Drive upload, *Cloud Auto*, the Google sign-in.
    - 1 was missing: opening an offsite copy again.
  - *Fixed*:
    - `POST /api/backups/offsite-restore` reads a copy back in. With `check` it only says what is in it.
    - *Keep Last N* did nothing on WebDAV and S3, and in a folder it also deleted the copies of other servers.
    - WebDAV: a missing folder gave a 409. S3: a prefix with a space or ä broke the signature.
    - The saved password went to a changed address, and any signed-in user could read the settings.
    - Offsite copies ran only together with *Local Auto*, without a retry or an alert.
    - Unreadable `settings.json` or `rmm_agents.json` were left out without a word.
    - *Cloud Auto* ignored *Enable Integration*. Business Mode administrators could not download a map backup.
  - *For developers*:
    - `lannoc_backup_offsite.py` has one class per place, each with `put()` and `delete()`. The config's `uploaded` list says which copies are this server's own.
    - `secret_for()` gives a saved password only for the server it was saved for.
    - Raise `KeyedError`. The status keeps `last_sync_error_key` and `last_sync_error_params`, and the page passes them to `serverText()`.
    - The Google sign-in window hands its result to the page with `postMessage`.
  - *Tried*:
    - A synthetic WebDAV server and an S3 server that checks the signature.
    - In a browser in Finnish: copy to a folder, change the map, restore the copy.
  - *Not tried*: a real Google Drive, Nextcloud, S3 or MinIO, and a mounted SMB folder.
  - *Left*:
    - Every save makes a map backup and only 10 are kept, so many saves in a row push out the older ones.
    - Google Drive keeps every upload.
    - The offsite copy holds the map, settings and endpoints, not tickets, racks, images or history.
  - *Tests*: `test_offsite_backup_targets`, `test_backup_routes`.
- **Batch 26 (reports and alerts: network report by e-mail, webhook alerts, digest)**
  - *Result* (13 features):
    - 2 worked: the alert history and acknowledging an alert.
    - 10 in part: report settings, PDF, XML, *Send Report Now*, the Google / Microsoft mailbox, the daily and weekly report, sending alerts, *Send Test Alert*, the digest, the cooldown.
    - 1 was missing: the alert when the internet is back.
  - *Fixed*:
    - An alert that could not be delivered was lost. It is tried again, and at once when the internet is back.
    - Unknown devices, certificates and drift repeated every 15 minutes. Now once a day.
    - The digest said *sent* without sending, and only Finnish had a translation of it.
    - Saved passwords and tokens went to a changed address, and alerts followed redirects.
    - Microsoft's new refresh token was not saved. Refused recipients were not mentioned.
    - The PDF cut names, IPv6 addresses and long lines. The XML broke on control characters.
    - The report card never showed the last error. Any signed-in user could read the mail settings.
    - From batch 25: every backup alert failed, because it was sent without a time.
  - *For developers*:
    - `_alerts.notify()` sends in the background and tries again. `send_now()` sends one message and returns what happened.
    - A new kind of alert that every scan reports belongs in `STANDING_KINDS`.
    - Report a change of the internet connection with `_wan_changed()` in `serve_map.py`. Scan, latency check and router sync share it.
    - `lannoc_oauth_window.py` makes the page a sign-in at Google or Microsoft ends on. `ask_json()` asks them and turns their errors into a `KeyedError`.
    - The XML root `lanmapReport` and `"source": "lanmap"` in the generic JSON stay, because other programs read them.
  - *Tried*:
    - Synthetic webhooks that fail, come back and redirect, a mail server that refuses some recipients, and synthetic Google and Microsoft.
    - In a browser in Finnish: test alert, digest, report by e-mail, downloads and their errors.
  - *Not tried*: real Discord, Slack, Telegram, Pushover, Gmail or Microsoft 365, and a real loss of the internet connection.
  - *Left*:
    - Alerts that wait for another try are lost when the server restarts, and the *Alert Routing* channel tries only once.
    - Tracked domains and certificates are only checked by hand.
    - Alerts and reports are written in English.
  - *Tests*: `test_report_mail_and_alert_delivery`, `test_report_and_alert_routes`, `test_alert_followup`.
- **Batch 27 (*Test* and *Sync* of switches, routers and servers)**
  - *Result* (17 features: test and sync of eight brands, and reading them in the status scan):
    - 0 worked in every case. 16 worked in part: right with a healthy device, wrong with a refused password, a fault or a stranger at the address.
    - 1 did not work: *Auto-sync during status scans* only read the Sagemcom modem.
  - *Fixed*:
    - HP iLO: a wrong password passed the test, and the health was made up.
    - SwOS: any web page counted as a switch. SwOS Lite and higher speeds were not read.
    - RouterOS: old sign-in, long words of the API, devices without a password.
    - HP Aruba: three tries with a wrong password. MAC address and PoE were never filled.
    - Aruba Central: the new refresh token was lost, only 100 access points, no clients.
    - Zyxel Nebula: faults shown as 0 devices, unknown state as offline, reported neighbours never read.
    - Sagemcom: errors swallowed, never signed out.
    - SNMP: one missing value emptied an SNMPv1 answer.
    - All: redirects followed with the password, a saved password used for another address, devices matched by a part of their name, English errors.
    - Saving settings dropped the translation of every error.
  - *For developers*:
    - `lannoc_client_sync.py` has the shared parts: `ask_device()` for a request, `find_node()` for the map device, `test_secret()` for the saved password, `read_all()` to ask several at once.
    - A client reads before the scan lock and merges inside it.
    - An error is a `KeyedError`. `problem()` turns it into the entry the page shows from `errorList` and `lastProblems`.
    - `lannoc_client_scan.py` reads the clients during a scan. A new client joins through `_network_clients()`.
    - The hidden cards of Sagemcom, SwOS, RouterOS and Aruba are gone. The *Network devices* card is the only place.
  - *Tried*:
    - Synthetic devices of all eight brands: right and wrong passwords, redirects, a stranger, missing values.
    - In a browser in Finnish: iLO, Nebula, Aruba Central, SNMP, the *Network devices* list, import and the inspector.
    - SNMP v1 and v2c on a real MikroTik CSS326 (SwOS 2.19), only reading.
  - *Not tried*: a real Sagemcom, iLO, RouterOS, SwOS sign-in, Nebula, Aruba switch or Aruba Central.
  - *Left*: Nebula's neighbours follow its published description and may be named differently on a real switch.
  - *Tests*: `test_network_client_answers`, `test_network_client_routes`, `test_network_devices`.
- **Batch 28 (*Home / office router* and *Nokia SR OS*)**
  - *Result*, 17 features:
    - 4 worked: ASUS clients, ASUS roaming, the SR OS inventory, the SR OS services.
    - 11 worked in part: UniFi, Omada, FRITZ!Box, OPNsense, the internet state, the list of fixed addresses and port forwards, the live figures, *Test*, Nokia NSP, SR Linux, alerts of SR OS.
    - 2 did not work: the signal history of other brands, and a second ASUS beside the first.
  - *Fixed*:
    - ASUS: a wrong password was repeated until the router locked. Lists with encoded brackets, access point mode and the second internet line were misread.
    - UniFi, Omada, FRITZ!Box, OPNsense: signal, access point and names went to fields nothing reads. Old figures stayed after a change of brand.
    - OPNsense: expired and own addresses as clients, leases only from the oldest DHCP server.
    - Omada: 200 clients, 3 sites, no access points. FRITZ!Box: 256 entries, typed port ignored.
    - Nokia SR OS: no answer emptied the device and raised false alerts.
    - Nokia SR Linux and NSP: errors shown as success, a token that always won.
    - All: a saved password used for another address, redirects followed, reading inside the scan lock, English errors.
  - *For developers*:
    - `as_snapshot()` in `lannoc_alt_router.py` turns every brand's answer into the shape of `AsusClient.fetch_snapshot()`. There is one `run_sync()` and one `apply_asus_snapshot()` for all.
    - `None` means that the router does not tell. It is not the same as `False` or an empty list.
    - `apply_asus_snapshot(main=False)` is for further routers: they do not speak for the internet line.
    - `forget_refusal()` comes before a sign-in that the user asked for. Everything else stops at the first refusal.
    - `poll_sros_services()` lists tables without an answer in `failed`. `record_poll()` keeps their last known rows.
  - *Tried*:
    - Synthetic routers of five brands, Nokia NSP, SR Linux and SR OS: right and wrong passwords, redirects, a stranger, silence.
    - In a browser in Finnish: router sync, inspector, live figures, statistics, the Nokia card and *Services & LSPs*.
  - *Not tried*: a real ASUS, Omada, FRITZ!Box, OPNsense or Nokia device after the change.
  - *Left*: internet traffic of OPNsense. Omada's newer interface and the lease lists of Kea and dnsmasq follow their published descriptions.
  - *Tests*: `test_home_router_answers`, `test_nokia_answers`, `test_router_client_routes`, `test_alt_router_client`, `test_nokia_sros`.
- **Batch 29 (tools for the devices on the map)**
  - *Result*, 18 features:
    - 4 worked: ports and DNS lookup, the certificate of a device, containers, Wake-on-LAN.
    - 12 worked in part: MAC lookup, ping, traceroute, service check, SSDP, metrics, UPS, DNS blocker, LLDP / CDP, the certificate and domain tracker, power actions, Shelly plugs.
    - 2 did not work: the speed test, and plugs through Home Assistant.
  - *Fixed*:
    - Security: a saved Windows password or TrueNAS key went to any address in a request, the key also over HTTP. Keys followed redirects.
    - Diagnostics: ping understood English Windows only, the page read the wrong fields of the speed test, traceroute hid its errors.
    - MAC lookup: small blocks (28 and 36 bits) showed the registry instead of the maker.
    - Services: a stopped one vanished instead of going *down*. SSDP asked on one network.
    - Metrics: `sshpass` and an English Windows needed, new names of `windows_exporter` unknown, silent devices not named.
    - UPS: a NUT name other than `ups`, wrong commands for APC Smart.
    - DNS blocker: Pi-hole 6 with a password.
    - Certificates and domains: never checked by themselves, no date for domains without RDAP.
    - Power: TrueNAS 25.04 wants a reason. Home Assistant plugs read a setting that nothing writes.
    - All: waiting for the network inside the scan lock, English errors.
  - *For developers*:
    - `run_with_password()` in `modules/core/ssh_password.py` signs in to SSH with a password, with `sshpass` or OpenSSH's own `SSH_ASKPASS`. The password never stands on a command line.
    - Metrics, service checks, LLDP and MAC lookup read a copy of the map without the lock, and put the results on the map as it is then.
    - Answers name the devices that did not answer in `silent`, each with an `error_key`.
    - `check_due()` in `cert_domain_tracker.py` runs every ten minutes, and checks what is older than a day, or than an hour after a failure.
  - *Tried*:
    - Synthetic devices: NUT, apcupsd, APC Smart, SNMP UPS, `windows_exporter`, Pi-hole 5 and 6, AdGuard, Shelly, Home Assistant, TrueNAS.
    - Real: ping, traceroute and SSDP on a home network, a MAC lookup, domains over RDAP and WHOIS, OpenSSH on Windows asking the password script, a query of a Windows Server's metrics, a MikroTik switch over SNMP.
    - In a browser in Finnish: the side panel's tools, the certificate card, the DNS blocker card, smart plugs, MAC settings, the UPS test.
  - *Not tried*: a real UPS, Pi-hole, AdGuard, Shelly or TrueNAS, a plug through a real Home Assistant, a whole SSH sign-in with a password.
  - *Left*: some names in lists and tooltips are English (*Shelly Smart Plug*, *Warn Days*).
  - *Tests*: `test_device_probes`, `test_device_services`, `test_device_tool_routes`, `test_automation_locks`.
- **Batch 30 (the map in and out)**
  - *Result*, 8 features:
    - 0 worked as promised in every case.
    - 8 worked in part: migration bundle, map bundle (ZIP), map file, setup wizard, factory reset, pictures and floor plans, golden baseline, drift alerts.
  - *Fixed*:
    - Security: secrets left in a bundle without secrets, a saved password sent to the address a bundle names, no confirmation, limited roles, any file as a picture, networks told to strangers.
    - Bundles: the Admin PIN was replaced, history and MAC addresses did not come back, a bad picture failed after the map was already replaced.
    - Map: damaged maps were accepted, the version went backwards, devices without a position broke the drawing.
    - Wizard: done even when it failed, router address not checked, MAC lookup without the box, 16 million addresses for a /8.
    - Reset: old baseline kept, settings cleared before the backup, no word about the Admin PIN.
    - Pictures: deleted before undo or saving, the wrong floor plan removed.
    - Baseline: rooms and VLANs not compared, changed devices and new links raised no alert, raw errors.
  - *Also changed*: only Pi-hole 6 and newer is supported (asked for by Jonne). Version 5 takes its password only in the web address.
  - *For developers*:
    - `replace_map()` in `lannoc_backup_routes.py` is the one way to put another map in place: backup first, version up, new devices forgotten. `checked_map()` in `lannoc_backup.py` checks a map from a file.
    - `put_settings_back()` in `lannoc_settings_bundle.py` merges settings from a file. The Admin PIN stays, and a saved secret stays only with its own address.
    - `lannoc_baseline.py` holds the comparison (`details` for the page, `changes` for reports) and `alert_on_drift()`, which replaced four copies.
  - *Tried*:
    - Synthetic bundles, damaged files, a full disk, a Pi-hole 5 and 6.
    - In a browser in Finnish: all three imports, export, baseline, floor plans with undo, the wizard with an unreachable database, the reset window up to its confirmation.
  - *Not tried*: moving a real server to another one, a real Pi-hole, a bundle of several hundred MB.
  - *Left*: pictures that nothing uses any more are never deleted, and the scan covers at most 254 addresses (both on the roadmap).
  - *Tests*: `test_setup_and_bundle_routes`, `test_backup_routes`, `test_device_services`.
- **Batch 31 (what other systems call)**
  - *Result*, 12 features:
    - 6 worked as promised: summary, one device, Wake-on-LAN, scan, custom probe polling, network probe (enrolment and reports).
    - 6 worked in part: API description, device list, events from outside, flow webhooks, site agent reports, ticket inbox.
  - *Fixed*:
    - Security: the webhook answers gave away which flows exist, the sender in the log could be faked, site agents could put anything on the map as an address.
    - Ticket inbox: the helpdesk's own number was refused, its status words were ignored, changes went back to it, two at once opened two tickets.
    - Site agents: the map version did not go up, so a browser kept its old copy even after a reload.
    - Webhooks: `"false"` counted as a dry run, a secret with letters outside ASCII raised an error.
    - Events: no length limit, empty ones accepted.
    - API: the description was not valid OpenAPI, some devices had no address in the list.
  - *For developers*:
    - `same_secret()` in `lannoc_common.py` compares a secret from outside. `hmac.compare_digest()` raises on text outside ASCII.
    - `caller_address()` gives the sender for a log. Never log `X-Forwarded-For` alone.
    - A new public call also belongs in `build_openapi_spec()` (`lannoc_public_api.py`).
  - *Tried*: synthetic calls against a real server on this computer, also several at the same moment. In a browser in Finnish: the help page, and a new device from a site agent after loading the page again.
  - *Not tried*: a real helpdesk, a real reverse proxy, the site agent at another site.
  - *Left*: an open page does not notice changes made by the server (on the roadmap), the helpdesk settings have no page (part of the desktop tickets page on the roadmap), one API key with full rights, no limit on how often a call may come.
  - *Tests*: `test_inbound_routes`.
- **Batch 32 (what Z9 works out from the map)**
  - *Result*, 19 features:
    - 5 worked as promised: history, new devices, Ansible inventory, VPN overlay settings, public status page.
    - 14 worked in part: health score, device history, VLAN and port audit, VPN list, sites, public address, blocklists, DNS blocker, what-if simulator, compliance pack, replay clip, enterprise demo, device runbook, dashboard profiles.
  - *Fixed*:
    - Health score: an empty map had 100 points, everything offline 87.
    - Device history: one outage twice, ports kept as objects left out, wrong order across time zones.
    - Runbook: the cable colour was erased, the map version did not go up.
    - What-if: cutting the internet isolated nothing, automations were matched by parts of a name.
    - Audit: ports of services and the inner port of a forwarding were ignored.
    - Replay clip: nothing moved, unreadable times counted as now.
    - Profiles: four tabs dropped without a word, read-only did not last, the last one could not be deleted.
    - Addresses: any text was taken for an IPv4 address, IPv6 skipped the blocklists.
    - VPN list: wrong kind, made-up other end, one end enough for *online*.
    - Demo: own internet lines replaced, failed backup ignored. The standby copy had the same fault.
    - Router outages were kept under a kind no page knows.
  - *For developers*:
    - `node_ports()` and `ip_or_blank()` in `lannoc_common.py`: the open ports of a device, and an address from an outside answer.
    - `leave_demo()` in `lannoc_backup_routes.py` belongs to every way of putting another map in place. `replace_map()` calls it.
    - WAN events of the router are `wan_down` and `wan_up` with the node `wan`.
  - *Tried*: synthetic maps and answers. In a browser in Finnish: scores, runbook, a read-only profile, the replay clip.
  - *Not tried*: a real blocklist entry, a real sign-in page, real Tailscale peers.
  - *Left*: the picture of the replay clip is in English.
  - *Tests*: `test_insight_routes`.
- **WAN speed test (reported by Jonne)**
  - *Cause*: one 8 MB download over one connection, two methods in one curve, and results of the Speedtest Tracker read in no order.
  - *How it works*: `lannoc_wan_speedtest.py` keeps the results. `lannoc_speedtest_tracker.py` starts and reads tests on the Tracker, `lannoc_wan_measure.py` measures without one.
  - *Good to know*: Cloudflare allows each address only so much data per hour. A run moves at most 160 MB each way, and a refusal is said in plain words.
  - *Not tried*: a real Speedtest Tracker.
  - *Tests*: `test_speed_tests`, `test_wan_speedtest_merge`.
- **Batch 33 (the map, settings and updates)**
  - *Result*, 13 features:
    - 2 worked as promised: the live stream, the check of guest links.
    - 11 worked in part: loading the map, saving it, quick scan, who is online, settings, ping, update check, self-update, internet latency, Prometheus metrics, integration test.
  - *Fixed*:
    - Security: saved keys went to a typed address or a new webhook, settings details were shown to every signed-in user, the number of new devices to anyone.
    - Map: devices the server added were lost with the next save, a device without an ID broke every scan, a map without a version number stayed empty on the page.
    - Quick scan: a made-up network, a server error for a wrong one, old ping times on offline devices.
    - Settings: a damaged file was overwritten, extra Windows servers were erased and never read, three switches did nothing, two part-saves erased a password or an address.
    - Internet latency: a made-up router address, 100 % loss without the `ping` program, old values shown as current.
    - Updates: a failed check said *Up to date*, a moved tag stopped every update with Git.
  - *For developers*:
    - Change the settings only through `req.update_settings()` or `_update_settings_under_lock()`. Both read with `_read_settings_for_change()`, which refuses an unreadable file and keeps a damaged one.
    - `windows_logins()` and `switched_on()` in `lannoc_integration_settings.py` say which Windows computers are set up, with which sign-in, and whether a card is on.
    - A new setting that holds an address, a user name or an ID belongs in `_DETAILS` in `lannoc_settings_routes.py`.
    - The page sends `lanmap:signed-in` after a sign-in. A form filled from `/api/settings` must be filled again then.
    - `mergeServerSnapshot()` in `network-map.html` remembers what the server had (`lanmap_server_ids_v1`), so a device deleted on the page does not come back.
  - *Tried*: synthetic settings, maps, a webhook with a redirect and a Git copy with a moved tag. In a browser in Finnish: a device added by the server during a scan, one deleted on the page, the switches, signing in on an open page.
  - *Not tried*: a real TrueNAS, two real Windows servers at once, a real update of an installed server.
  - *Left*: a device removed on one page comes back when another open page saves (on the roadmap with *open pages that follow the map*).
  - *Tests*: `test_map_and_settings_routes`.
- **Batch 34 (signing in)**
  - *Result*, 12 features:
    - 3 worked as promised: the first PIN, unlocking with its limit on tries, signing an account out.
    - 9 worked in part: changing the PIN, the lock button, the API key, the sign-in requirement, signing in with an account, single sign-on, its settings, confirming with it, 2FA.
  - *Fixed*:
    - Single sign-on: unchecked email addresses gave rights, the client secret followed redirects, failures ended on a page of raw code, groups were lost when the provider did not answer.
    - 2FA: codes worked more than once, no code was needed to turn it off, it could be set up without Business Mode, where it protects nothing.
    - Accounts: nobody could sign in with the database down, unknown names were refused faster, the lock left the session open.
    - PIN and API key: spaces were handled in two ways, a wrong current PIN was ignored, an unknown action replaced the key.
    - Page: an ended session gave only errors, English texts.
  - *For developers*:
    - Refuse a missing right with `no_permission(permission)` from `lannoc_common.py`.
    - Check a 2FA code with `use_code()`, never with `verify_totp()` alone: only the first one remembers used codes.
    - A failed single sign-on goes back to `/#sign-in-error=<key>`. The page shows only keys that start with `signInErr`.
    - The page sends `lanmap:login-required` when the server answers 401 because of the sign-in requirement.
  - *Good to know*: an unchecked address is refused only where something depends on it, because Keycloak and newer Authentik mark every address as unchecked by default. The current PIN is optional while the page is unlocked, on purpose.
  - *Tried*: a synthetic sign-in service, accounts in SQLite. In a browser in Finnish: the sign-in page with the PIN button, a failed single sign-on, 2FA on and a used code, turning it off for someone else, an ended session, the settings cards, the lock on the phone page.
  - *Not tried*: a real Google, Entra ID, Authentik, Authelia or Keycloak.
  - *Left*: `engineerEmails` has no field on the page. The rest is on the roadmap.
  - *Tests*: `test_sign_in_routes`.
- **Batch 35 (Deep Control and network sensors)**
  - *Result*, 12 features:
    - 1 worked as promised: the alarm when the gateway's address changes.
    - 10 worked in part: files, registry and config editor, app catalog, USB guard, roles, FileVault and the state of Macs, blocklists, DHCP pools, SNMP traps, VLANs and unused ports.
    - 1 did not work: the network probe built into the server agent. No agent has one.
  - *Fixed*:
    - App catalog: an empty search or an unclear request reached every endpoint, installs stopped after five minutes, Snap and Flatpak were never tried, own apps could not be removed.
    - Files: the window never showed the answer, downloads failed on a Mac, uploads into a folder failed.
    - Config editor: `0` became empty, an empty value emptied a file, `HKCR` and `HKU` did not work, rollbacks counted before they were done.
    - USB guard: UAS drives were not blocked, *Re-enable* was undone after 30 minutes, the state changed before the endpoint did.
    - Roles and Macs: *auto* made every endpoint a workstation, unknown states were shown as on.
    - Blocklists: mail servers were not checked, IPv6 and MXToolbox failures looked clean.
    - Pools, traps, VLANs: addresses counted wrong, saved port forgotten, false VLAN alarms, Nokia ports counted as unused.
  - *For developers*:
    - Get the endpoint with `endpoint()` and put text into a script with `quoted()`, both from `lannoc_rmm_endpoint_tools.py`.
    - What a command changes on the server goes into its `effect` (`usb` and `config` are new), never into the route that queues it.
    - A list of targets that arrives empty or damaged is refused. It never means all endpoints.
  - *Good to know*: on Linux the 30 minutes end at a restart, because the block stays on disk. Config files over 17 KB are not opened: they could not be written back.
  - *Tried*: the USB and registry commands on a real Windows Server 2025, the Linux commands in bash against stand-ins, the file commands in Windows PowerShell. In a browser in Finnish: every tab of the window, an answer, a refusal and no answer, and both cards on the Audit page.
  - *Not tried*: a real USB drive, the USB guard on a real Linux system, real app installs, the new commands on a real Mac (on the roadmap), MXToolbox and the mail server lookup over the internet, a real trap sender.
  - *Left*: DHCP pools and allowed DHCP servers have no form. The rest is on the roadmap.
  - *Tests*: `test_rmm_endpoint_tools_routes`, `test_net_sensor_routes`.
- **Batch 36 (portal, step-up, warranties, runbooks, security checks, MDM)**
  - *Result*, 11 features:
    - 9 worked in part: step-up and passkeys, warranties, runbooks, port exposure, packet storms, QR labels, *Ask My Network*, mobile push, MDM connectors.
    - 2 did not work: the customer portal (customers were asked for a Z9 sign-in), and `/api/v60/walls`, which nothing uses. The map has its own *Draw Wall*.
  - *Fixed*:
    - Step-up: the action list, the PIN and SSO switches and the SSO fields were saved and never used. They are gone.
    - MDM: the switches did nothing, Workspace ONE had no OAuth sign-in, the devices were only counted, and a disconnected service was still billed.
    - Warranties: unknown serial numbers became Lenovo, the last day counted as expired, a status never changed, a Mac wrote its warranty at every check-in over what was typed, nothing could be deleted.
    - Port exposure: a device that was off got an empty baseline, so every port was news later. Only 16 devices were checked.
    - Packet storms: the phone page said it shuts the port. It does not.
    - Runbooks: no way to edit one, and a limited role could change those of other customers.
    - *Ask My Network*: conditions were not combined, *windows* found Macs, unchecked devices were shown as online.
    - Portal: no password was needed, and a new customer could take over the address of another.
  - *For developers*:
    - `with_status()` in `lannoc_hardware_warranty.py` gives the warranty status of today. Never show the stored one.
    - `sync_due_connectors()` is the timer of the MDM connectors. It counts from the last try, so a service that refuses is not asked again for six hours.
    - Requests that carry a secret go through `open_url()`, and a saved secret goes only to the address it was entered for: `secret_for()`.
  - *Good to know*: runbooks without a customer can be read by a limited role, but not changed. Refusals of the customer portal are in English: it has no page yet.
  - *Tried*: synthetic services in both directions, among them one that redirects. In a browser in Finnish: the four cards, the whole *Ask / Wiki / Storm* window, the warranty on the endpoint page, and a storm on the phone page.
  - *Not tried*: real Intune, Workspace ONE, Dell, HP, Lenovo, ntfy and Gotify, a real passkey, a switch that sends its counters, scanning a printed QR label.
  - *Left*: on the roadmap: a page for the customer portal, encrypted runbook secrets, choosing what step-up asks for, reading storm counters from switches.
  - *Tests*: `test_customer_portal_routes`, `test_passkey_policy_routes`, `test_warranty_routes`, `test_runbook_wiki_routes`, `test_port_exposure_and_storm_routes`, `test_mobile_push_and_mdm_routes`, `test_labels_walls_and_ask_routes`.
- **Batch 37 (search, start page, audit bundles, MSP dashboard and billing, flow palette, power calculator)**
  - *Result*, 7 features: all 7 worked in part.
  - *Fixed*:
    - Billing: network gear was always 0, because the code read `type` and the map stores `category`. A past month was billed with the seats of today.
    - Search All: the same field, so devices were not found by their kind. A late answer replaced a newer one, and a runbook opened only the list.
    - Dashboard: empty when the billing module was off, an error as the start page for people without access, and dark, cut-off prints.
    - Audit bundles: any account that sees every customer could download the audit log. An imported bundle could not be read or deleted, and an older one replaced a newer one.
    - Flow palette: it asked only once per page load which integrations are set up. Email was judged by other rules than the mailer uses.
    - Power calculator: it counted Monday to Friday without saying so, and kept the price of the day it was saved.
    - Start page: a setting per role was saved and never read. It is gone.
  - *For developers*:
    - `node_kind()` in `lannoc_msp_fleet_data.py` says what a map device is. Map devices have `category`, not `type`.
    - `mail_ready()` in `report_mailer.py` is the one check whether a mail can be sent.
    - `LanMapApp.categoryLabel()` is translated now.
  - *Good to know*:
    - Devices on the map belong to no customer, so network gear is billed under *No customer*. Unmanaged switches are not billed.
    - Schedules that sent their own price over the API before this follow the power card now, until they are saved again with a price.
  - *Tried*: synthetic customers, endpoints and maps, a bundle out and in again. In a browser in Finnish: the dashboard with and without billing, the CSV, the print rules, the start page, search, both cards and the flow palette.
  - *Not tried*: a bundle carried between two real servers, a printout on paper.
  - *Left*: on the roadmap: network gear per customer, bills for past months.
  - *Tests*: `test_omni_search_routes`, `test_msp_dashboard_and_billing_routes`, `test_flow_integrations_routes`, `test_power_schedule_routes`, `test_airgap_bundle_routes`. The map in `msp_fleet_case.py` had the wrong field too, which hid the fault.
- **Batch 38 (private CA, packet capture, traceroute, IPAM tools, app updates, bufferbloat)**
  - *Result*, 6 features:
    - 1 worked: bufferbloat.
    - 5 worked in part: the private CA, packet capture, traceroute, IPAM tools, app updates.
  - *Fixed*:
    - App updates: `apt-get` got all the names at once and updates nothing when it doesn't know one. The run still ended as done. *Update now* used the saved ticks, and a weekly window without a day ran daily.
    - Packet capture: Windows wrote every packet once per network layer. A command that timed out was shown as running for ever, and a capture became *unknown* when its command left the history.
    - Traceroute: one slow answer was marked as the jump, and private addresses inside your own network as CGNAT.
    - IPAM: the BIND file had no address for its name server, so BIND refused it. Letters like ö cut names apart.
    - Private CA: an expired root blocked everything, and certificates in use fell off the list after 200.
  - *For developers*:
    - `build_app_patch_script()` names only what is installed and exits with 1 when something failed. Add a package manager with its `update()` helper.
    - The result of a capture is copied from its command into `v62_pcap_captures.json` when the list is read.
  - *Good to know*: `pacman` names are not in the built-in list, because updating single packages is not supported on Arch.
  - *Tried*:
    - Packet capture on a real Windows Server 2025, with and without a filter.
    - The update script on a real Raspberry Pi, with a stand-in for `apt-get`, so nothing was updated.
    - In a browser in Finnish: all cards, the DNS export and the traceroute window.
  - *Not tried*: `tcpdump` on a real Linux or Mac, updates with real winget, Homebrew, dnf and zypper, loading the zone into BIND, installing the root certificate on a device.
  - *Left*: on the roadmap: a revocation list, a root key backup, looking inside captures.
  - *Tests*: `test_private_ca_routes`, `test_packet_capture_routes`, `test_wan_trace_and_bufferbloat_routes`, `test_ipam_tools_routes`, `test_app_patching_routes`.
- **Batch 39 (golden templates, merging endpoints, contracts, idle machines, rack power, standby copy, outage cause and more)**
  - *Result*, 13 features:
    - 4 worked: session replays, saved boards, the list of decoy ports, the war room report. The first three have no page or no agent that uses them yet, and say so.
    - 9 worked in part: golden templates, merging endpoints, contracts, the AI script assistant, idle machines, mesh peers, rack power, the standby copy, the outage cause.
  - *Fixed*:
    - Merging: it could retire the record that checks in and keep the old one. The computer was then refused and lost.
    - Golden templates: `nginx` did not match `nginx.service`, nor a service the name shown for it. A service list from months ago counted as today's.
    - AI script: the sentences a model writes around a script went into the script box too. A long script was cut at 4,000 characters without a word.
    - Idle machines: Proxmox templates counted as switched off, a host that did not answer looked like *None*, and machines of a removed connection stayed.
    - Rack power: two feeds were compared with one circuit, so a rack at half load was red.
    - Outage cause: any router on the map could be taken for the start of the network.
    - Mesh peers: an internet line with a shared provider address (CGNAT) was listed as a Tailscale device, and a peer could be there twice.
    - Standby copy and rack temperatures: in Business Mode the map came from the file, not from the database.
    - Contracts of removed customers stayed as overdue.
    - Boards and mesh peers were deleted without asking.
  - *For developers*:
    - Take the map from `req.topology()`. In Business Mode `topology.json` can be older.
    - Compare service names with `service_key()` from `lannoc_rmm_services.py`.
  - *Good to know*:
    - A service list counts for 7 days. A watched service is checked every 5 minutes, so it is always current.
    - The rack card shows how full a feed gets when the other one fails.
  - *Tried*: in a browser in Finnish, with synthetic endpoints, a synthetic Proxmox and a synthetic rack. A standby copy was taken and loaded again.
  - *Not tried*: a real Proxmox, a real Tailscale network, a real AI model, a copy between two servers, Business Mode with a real database.
  - *Left*, on the roadmap: a page for boards, the SLA target of a contract, copies over 16 MB.
  - *Tests*: `test_golden_templates_routes`, `test_endpoint_merge_routes`, `test_msp_contracts_routes`, `test_rmm_ai_script_routes`, `test_idle_resources_and_rack_power_routes`, `test_mesh_overlay_and_dashboards_routes`, `test_ha_snapshot_routes`, `test_alert_correlation_routes`.

**Done between the batches**, not part of any of them:

- **UniFi (sign-in with an API key, neighbours, nearby Wi-Fi)**
  - *How it works*: `lannoc_unifi.py` reads consoles for the router sync, both LLDP routes and the Wi-Fi channel view. An API key is saved as the password with the user name `api-key`, goes only to the console and follows no redirect.
  - *Good to know*: a cloud key from unifi.ui.com gets a 401. An account with two-factor sign-in gets a 499 once the password is right. `rssi` is the distance to the noise, `signal` is in dBm.
  - *Tried* read-only on a real UniFi Express 7 (Network 10.6): sign-in with a key and with a local admin, a refused password, clients, traffic, nearby Wi-Fi, one LLDP neighbour with its port. Its SNMP did not answer.
  - *Not tried*: a console with several switches or sites, the older controller.
  - *Tests*: `test_unifi_console`.
- **Addresses of map devices, everywhere**
  - *Fixed*: maps keep addresses in `ips`, but many places read only `ip` and did not find the device: the *Device Offline* trigger, self-healing, presence, TLS and crypto checks, ARP baseline, rogue devices, DNS check.
  - *For developers*: use `first_node_ip()` and `node_ips()` from `lannoc_common.py`, and `LanMapCore.nodeIp()` on the page.
  - *Tests*: `test_node_addresses`.

The audit also reads these files whole (asked for by Jonne), not only the routes that moved. Most of them now mainly re-export; for those, read the modules that were split out of them as well (listed under step 3):

- [x] `modules/rmm/lannoc_rmm_agent.py` (read whole on 2026-12-24, everything under *Fix first* is fixed, split in split batch 10: see [below](#read-lannoc_rmm_agentpy))
- [x] `modules/rmm/lannoc_rmm_features.py` (read whole on 2026-12-24, removed in split batch 2: see [below](#read-lannoc_rmm_featurespy))
- [x] `modules/rmm/lannoc_msp.py` (read whole on 2026-12-24, removed in split batch 2: see [below](#read-lannoc_msppy))
- [x] `modules/automation/lannoc_automation.py` (read whole on 2026-12-24, removed in split batch 7: see [below](#read-lannoc_automationpy))
- [x] `modules/map/lannoc_visibility.py` (read whole on 2026-12-24, removed in split batch 5: see [below](#read-lannoc_visibilitypy))
- [x] `modules/core/lannoc_core_features.py` (read whole on 2026-12-24, removed in split batch 4: see [below](#read-lannoc_core_featurespy))
- [x] `modules/automation/lannoc_ops_features.py` (read whole on 2026-12-24, removed in split batch 3: see [below](#read-lannoc_ops_featurespy))
- [x] `modules/automation/lannoc_ops.py` (read whole on 2026-12-24, removed in split batch 6: see [below](#read-lannoc_opspy))
- [x] `modules/map/lannoc_telemetry.py` (read whole on 2026-12-24, removed in split batch 1: see [below](#read-lannoc_telemetrypy))
- [x] `modules/map/lannoc_services.py` (read whole on 2026-12-24, passes nothing on since split batch 4: see [below](#read-lannoc_servicespy))
- [x] `modules/map/lannoc_guest_wifi.py` (read whole on 2026-12-24, split in split batch 8: see [below](#read-lannoc_guest_wifipy))
- [x] `modules/core/lannoc_tls.py` (batch 19; read whole again on 2026-12-24, split in split batch 9: see [below](#read-lannoc_tlspy))
- [x] `modules/automation/lannoc_noc_features.py` (read whole on 2026-12-24, removed in split batch 3: see [below](#read-lannoc_noc_featurespy))
- [x] `modules/core/lannoc_router.py`, not one of the 13 (read whole on 2026-12-24, nothing tested or changed yet: see [below](#read-lannoc_routerpy))

**After that audit, a task of its own: do any of these 13 files still need splitting?** (Asked for by Jonne.) Decide it file by file once the file has been read whole, and write the result here, so the splits can be planned as separate batches:

- A file that only re-exports stays as it is, or goes away once nothing imports from it any more.
- A file that still holds several features is split into one module per feature, by the rules in [MODULE-LAYOUT.md](MODULE-LAYOUT.md). List each new module with what moves into it.
- A split moves code only. What the audit finds is fixed in its own commit, before or after the move.

Size on 2026-12-22, before the audit:

| File | Lines | Functions and classes of its own | Split? |
| --- | ---: | ---: | --- |
| `modules/rmm/lannoc_rmm_agent.py` ✅ | 8,108 (8,568 when read) | 201 (232 when read) | **yes**, into about 30 modules, see [below](#read-lannoc_rmm_agentpy) |
| `modules/rmm/lannoc_rmm_features.py` ✅ | 329 (290 when read) | 8 (0 when read) | **Removed** in split batch 2, see [below](#read-lannoc_rmm_featurespy) |
| `modules/rmm/lannoc_msp.py` ✅ | 222 (220 when read) | 2 | **Removed** in split batch 2, and the 5 modules that came out of it are split, see [below](#read-lannoc_msppy) |
| `modules/automation/lannoc_automation.py` ✅ | 4,322 (4,280 when read) | 171 | **Removed** in split batch 7, see [below](#read-lannoc_automationpy) |
| `modules/map/lannoc_visibility.py` ✅ | 820 (685 when read) | 37 (29 when read) | **Removed** in split batch 5, and the 7 modules that came out of it are split, see [below](#read-lannoc_visibilitypy) |
| `modules/core/lannoc_core_features.py` ✅ | 396 (435 when read) | 11 (15 when read) | **Removed** in split batch 4, and the 5 modules out of it that held several features are split, see [below](#read-lannoc_core_featurespy) |
| `modules/automation/lannoc_ops_features.py` ✅ | 215 (212 when read) | 3 | **Removed** in split batch 3, and the 7 modules that came out of it are split, see [below](#read-lannoc_ops_featurespy) |
| `modules/automation/lannoc_ops.py` ✅ | 746 (592 when read) | 17 | **Removed** in split batch 6, and `lannoc_metrics_probes.py` and `lannoc_containers.py` are split, see [below](#read-lannoc_opspy) |
| `modules/map/lannoc_telemetry.py` ✅ | 89 (88 when read) | 0 | **Removed** in split batch 1, and 4 of the 11 modules it named were split, see [below](#read-lannoc_telemetrypy) |
| `modules/map/lannoc_services.py` ✅ | 452 (493 when read) | 9 | **no split**: it stays as the service check, and passes nothing on since split batch 4, see [below](#read-lannoc_servicespy) |
| `modules/map/lannoc_guest_wifi.py` ✅ | 1,609 | 45 | **Split** in split batch 8, see [below](#read-lannoc_guest_wifipy) |
| `modules/core/lannoc_tls.py` ✅ | 1,424 (1,398 when read) | 44 (48 when read) | **Split** in split batch 9, see [below](#read-lannoc_tlspy) |
| `modules/automation/lannoc_noc_features.py` ✅ | 175 | 3 | **Removed** in split batch 3, and the 2 modules out of it that held several features are split, see [below](#read-lannoc_noc_featurespy) |
| `modules/core/lannoc_router.py` (added later) ✅ | 277 when read | 5 | **no split**: it does one thing, see [below](#read-lannoc_routerpy) |

<a id="modules-that-still-need-splitting"></a>
#### Modules that still need splitting

Checked on 2026-12-25 against the files of that day:

- The modules listed under the files below as holding several features are **done**. They need no new audit and no more splitting.
- `lannoc_rmm_agent.py` was split in split batch 10.
- **Eleven other modules need splitting** and were on no list before. The audit tested their routes. All are done (split batches 11 to 16).

| Batch | Module | Lines | Becomes |
| ---: | --- | ---: | --- |
| 11 ✅ | `rmm/lannoc_enterprise_ops.py` | 1,140 | **Done**: `rmm/`: `lannoc_patch_approval.py`, `lannoc_config_rules.py`, `lannoc_fleet_scorecard.py`. The co-managed scopes are removed |
| 11 ✅ | `rmm/lannoc_comstore_scale.py` | 834 (628 when listed) | **Done**: `rmm/lannoc_comstore.py`, `rmm/lannoc_endpoint_blocks.py`, `security/lannoc_compliance_log.py`. The scale and recording settings are removed |
| 12 ✅ | `rmm/lannoc_psa_ext.py` | 655 | **Done**: `rmm/`: `lannoc_psa_billing.py`, `lannoc_custom_fields.py`, `lannoc_secret_fields.py`, `lannoc_alert_tickets.py`, `lannoc_psa_store.py`. Security review done |
| 12 ✅ | `rmm/lannoc_noc_pro.py` | 822 | **Done**: `rmm/`: `lannoc_endpoint_rules.py`, `lannoc_custom_probes.py`, `lannoc_quick_jobs.py`, `lannoc_noc_store.py`. Its own SNMP reader is gone |
| 13 ✅ | `security/lannoc_cve_laps.py` | 751 | **Done**: `security/lannoc_app_vulnerabilities.py`, `security/lannoc_laps.py`. Security review done |
| 13 ✅ | `rmm/lannoc_reg_portal.py` | 410 | **Done**: `rmm/lannoc_portal_access.py`, `rmm/lannoc_registry_editor.py`, `rmm/lannoc_msp_store.py`, `integrations/lannoc_m365_edr.py`. Security review done |
| 14 ✅ | `rmm/lannoc_rmm_fleet.py` | 579 | **Done**: `rmm/lannoc_endpoint_logs.py`, `rmm/lannoc_local_admins.py`, `rmm/lannoc_endpoint_containers.py`, `rmm/lannoc_endpoint_snapshots.py`, `rmm/lannoc_agent_callbacks.py` |
| 14 ✅ | `automation/lannoc_ansible.py` | 673 | **Done**: keeps inventory and playbooks; `automation/lannoc_ansible_bridge.py` for Semaphore and AWX |
| 15 ✅ | `security/lannoc_dns_control.py` | 1,079 | **Done**: keeps providers and zones; `security/lannoc_dns_certificates.py` for the certificates over DNS, `security/lannoc_dns_zone_text.py` for zone files |
| 15 ✅ | `core/report_mailer.py` | 564 | **Done**: `core/lannoc_report_files.py` (PDF and XML), `core/lannoc_mail_sender.py`. Security review done |
| 16 ✅ | `integrations/lannoc_vendor_clients.py` | 538 | **Done**: `integrations/`, one per brand: `lannoc_tplink.py`, `lannoc_homekit.py`, `lannoc_netgear.py`, `lannoc_linksys.py`, `lannoc_fortinet.py`, `lannoc_zte.py`, `lannoc_huawei.py`, and `lannoc_vendor_http.py` for what they share; it keeps the choice of brand |

- *For each batch*:
  1. Read the modules from the first line to the last and write down what is wrong.
  2. Fix what loses data or is unsafe, each with a test, in commits of its own.
  3. Split without changing any behaviour, and compare with the old code.
- *Order*: after split batch 10, because seven of the eleven use `lannoc_rmm_agent.py` or are used by it. Batch 16 depends on nothing and can go at any time.
- *Watch out*
  - Where the new modules share one data file, the file keeps one lock and one place that reads and saves it.
- *Big, but one feature each, so they stay*: the clients for one brand or one protocol (Nokia, Nebula, ASUS, fiber, Sagemcom, DIRIGERA, Hue, Azure, SNMP), Business Mode, NetFlow, maintenance windows, the config backup store, the probe hub, the flow blocks and `lannoc_common.py`.

<a id="read-lannoc_rmm_agentpy"></a>
#### Read: `lannoc_rmm_agent.py`

Read from the first line to the last on 2026-12-24. **Noticed while reading: only what is marked Fixed is proven by a test and changed.**

**Fix first**

- *Data can be lost*
  - When `rmm_agents.json` cannot be read, `_load_state()` goes on with an empty list and says nothing. The next save then writes that empty list over the file: every endpoint, customer, script and role is gone.
    - **Fixed** on 2026-12-24: see `load_json()` under [`lannoc_msp.py`](#read-lannoc_msppy). While the file cannot be opened, agents get an error instead of "revoked" (`test_damaged_data_files`).
  - There is no spare copy of the file.
    - **Fixed** on 2026-12-24: once a day the file is copied to `rmm_agents.spare.json`, never when it has no endpoints (`test_endpoint_commands_and_roles`). It is put back by hand.
- *Rolling runs*: while the next endpoint is being started, its step has no start time yet. A second check in that moment counts from the start of the whole run, finds it too late and stops the run, although the command was sent.
  - **Fixed** on 2026-12-24: the start time is saved together with the step. When the run is stopped in that moment, the command is taken back.
- *Roles*
  - A person with two roles gets the first one in the list. Saving a role moves it to the end, so editing a role can change who gets what.
    - **Fixed** on 2026-12-24: the strongest role counts (administrators, then most permissions, then no customer limit), and a saved role keeps its place.
  - An empty role counts as administrator in `check_rmm_permission()`. It should be refused.
    - **Fixed** on 2026-12-24: it is refused and sees no customers. No caller passes one.
- *Recovery keys*
  - The comment at enrolment says that BitLocker keys are only collected when an administrator asks. The first check-in collects them by itself, and again every 8 hours.
    - **Fixed** on 2026-12-24: the first key is only collected by the scan button. After that the scans keep it up to date.
  - They are stored as plain text, and deleting an endpoint deletes its key too.
    - **Fixed** on 2026-12-24, the second half: the page warns before it deletes the key. *Left*: encrypting the keys (roadmap), because a restored backup must still be able to read them.
- *Uninstall*: a second *Delete & uninstall* removes the record at once, so the agent stays on the computer.
  - **Fixed** on 2026-12-24: it keeps waiting for the agent. *Force delete* still removes the record at once.
- *Commands never expire*: a script or restart for an endpoint that is switched off runs when it comes back, even weeks later. A daily schedule adds one more every day.
  - **Fixed** on 2026-12-24: a command waits 7 days, a restart or Safe Mode 1 hour. Isolation, USB blocking and uninstalling wait as long as it takes. A schedule keeps one waiting run per endpoint.

**Security**

- The installers for Linux, Windows and macOS do not check the SHA-256 of the program they download. The Python one does.
  - **Fixed** on 2026-12-24: they compare it with the list of the release and stop when it differs. The list comes from the same place, so this finds broken downloads, not somebody who can change the release.
- *Check GitHub now* answers with the whole update policy, including the hash of the uninstall PIN. The other two routes hide it.
  - **Fixed** on 2026-12-24.
- Remote Desktop on Windows puts the agent's token on the command line of its helper. The same is on the roadmap for the Mac.
  - *Left*: needs a change in the agent, now on the roadmap for both.
- A search text of a log rule can be written so that it takes for ever. It runs while the whole RMM waits.
  - **Fixed** on 2026-12-24: such a text is refused, and a saved one is skipped and marked in the list. Only the first 4,000 characters of an event are searched.
- The recovery key is left out of the read-only inventory by replacing an exact piece of text. If that text changes, nothing says that it no longer works.
  - **Fixed** on 2026-12-24: the scan stops with an error instead of collecting the key.
- Telemetry lists (services, containers, neighbours) are stored as they come: the number is limited, not the size.
  - **Fixed** on 2026-12-24: each entry is cut at about 4,000 characters.

**Wrong or misleading**

- *Alerts*: most are put first in the list and the end is cut off, but disk health alerts and support requests are put last, so those are lost first. A disk alert also stays after the disk was replaced. **Fixed** in step 7.
- *Results*
  - A command that was sent but whose answer got lost waits until somebody opens the endpoint list.
    - **Fixed** on 2026-12-24: the server ends it by itself.
  - A result that comes after the time limit is still taken in, so what follows a command can happen twice.
- *Updates*
  - Scheduled updates get 10 minutes, the same updates by hand 60. **Fixed** in step 5.
  - After one failed Linux update, the new scan and the planned shutdown are skipped.
  - *Exclude kernel* does not know the kernel packages of Arch, Alpine and openSUSE. **Fixed** in step 5.
  - `win_reboot_defer` and `win_max_snooze` are saved, but nothing uses them.
  - Security updates are always 0 on Fedora, openSUSE and Arch, because the scan does not read it.
  - When a release has no checksum file, the update stops without a word.
- *Windows by its exact name*: updates, restarts, log scans and the default shell expect `windows`, other places also accept `Windows 11`. Such an endpoint would get a Linux script. **Fixed** for updates and restarts in step 5, for the default shell in step 6, for log scans in step 7.
- *Links to the map* are read from `topology.json`, not from `req.topology()`. In Business Mode that file can be older. Two customers with the same address range can also get each other's devices as a suggestion. **Fixed** in step 7.
- *Left behind when something is deleted*: commands, schedules, group members and customer filters. Live sessions end by themselves after some minutes.
- *Custom fields*: when filling them in fails, the script runs with <code>{&#123;asset...}}</code> still in it.
- *WebRTC*: an offer over 16 KB is cut and can then not be read.

**Speed**

- The whole file is read and written for nearly everything: once per agent request, several times per check-in, and for every piece of live command output.
- Reading the endpoint list also changes data (time limits, uninstalled endpoints, looking for a release).
- The audit file is read whole each time and never gets shorter.

**Tidying**

- English-only refusals, skip reasons and output of scripts, some with the old product name. Comments and headings with phase numbers.
- The same thing built twice: comparing versions, warranty at check-in, finding winget and Homebrew, three signed envelopes.
- An `id` from the caller is accepted as it is when scripts, groups, schedules, customers, roles and rules are saved, and a bad number gives a server error.
- Other modules use private names (`_RD_SESSIONS`, `_STATE_LOCK`, `_load_state`).

**Split: yes.** It holds about 30 features. The new modules, all in `modules/rmm/`:

| Step | New module | What moves into it |
| ---: | --- | --- |
| 1 ✅ | `lannoc_rmm_store.py` | Loading and saving the RMM file, its lock, the audit log, translated alert texts |
| 1 ✅ | `lannoc_rmm_signing.py` | Signing of commands, updates and uninstalls: one envelope for all three |
| 1 ✅ | `lannoc_rmm_live_events.py` | Live events for open pages |
| 2 ✅ | `lannoc_rmm_roles.py` | Roles, permissions, customer scope, refusals (security review) |
| 2 ✅ | `lannoc_rmm_step_up.py` | Step-up tokens (security review) |
| 2 ✅ | `lannoc_rmm_enrollment.py` | Enrolment, tokens for many endpoints, agent sign-in (security review) |
| 3 ✅ | `lannoc_rmm_command_queue.py` | Sending, waking, cancelling, history, results, live output |
| 3 ✅ | `lannoc_rmm_script_sdk.py` | The helper functions put in front of scripts, custom fields |
| 3 ✅ | `lannoc_rmm_script_library.py` | Saved scripts, automatic repair scripts |
| 3 ✅ | `lannoc_rmm_alerts.py` | Alerts, messages from scripts, helpdesk tickets, support requests |
| 4 ✅ | `lannoc_rmm_remote_desktop.py` | Remote Desktop sessions, start scripts, consent, chat (security review) |
| 4 ✅ | `lannoc_rmm_remote_desktop_webrtc.py` | WebRTC setting and signalling |
| 4 ✅ | `lannoc_rmm_web_terminal.py` | Web terminal and its relay, Python on a Mac (security review) |
| 5 ✅ | `lannoc_rmm_updates.py` | Scanning, installing and blocking updates |
| 5 ✅ | `lannoc_rmm_patch_policy.py` | Patch policy and its scripts |
| 5 ✅ | `lannoc_rmm_agent_updates.py` | Agent versions, GitHub release, update policy, tray look |
| 5 ✅ | `lannoc_rmm_power.py` | Restart, Safe Mode, Wake-on-LAN, blinking lights |
| 6 ✅ | `lannoc_rmm_asset_groups.py` | Groups and sending to a group |
| 6 ✅ | `lannoc_rmm_schedules.py` | Schedules and coming runs |
| 6 ✅ | `lannoc_rmm_rolling_runs.py` | One endpoint after the other |
| 6 ✅ | `lannoc_rmm_bulk_actions.py` | One action on many endpoints |
| 7 ✅ | `lannoc_rmm_inventory.py` | Inventory, apps and removing them, recovery key |
| 7 ✅ | `lannoc_rmm_processes.py` | Process list, ending a process |
| 7 ✅ | `lannoc_rmm_log_alerts.py` | Rules for events and log files |
| 7 ✅ | `lannoc_rmm_warranty_digest.py` | Weekly warranty lookup and its overview |
| 7 ✅ | `lannoc_rmm_map_links.py` | Links between endpoints and the map |
| 8 ✅ | `lannoc_rmm_customers.py` | Customers, sites |
| 8 ✅ | `lannoc_rmm_onboarding.py` | Rules for new endpoints |
| 8 ✅ | `lannoc_rmm_installers.py` | Installers for Linux, Windows, macOS and Python |
| 9 ✅ | `lannoc_rmm_checkin.py` | The check-in, once everything it calls has its own module |
| 9 ✅ | `lannoc_rmm_endpoint_list.py` | The endpoint list, endpoint settings, removing endpoints, CSV |

- *Into modules that exist*: app patching to `lannoc_app_patching.py`, file integrity to `lannoc_rmm_file_integrity.py`, maintenance windows to `lannoc_maintenance.py`.
- *Order*: by the step in the table, each step a batch of its own. The store comes first, because everything needs it. Steps 2 and 4 are the sensitive ones.
- *What stays*: `lannoc_rmm_agent.py` only re-exports the old names, because over 100 files name it.
- *Watch out*
  - The lock and the caches may exist only once. A second copy would let two saves overwrite each other.
  - Tests that replace a function in `lannoc_rmm_agent` must then replace it in its new module.
  - `packaging/gen_agent_scripts.py` must write the same agent scripts before and after.
- *Before the split*: the points under **Fix first**, each with a test and in commits of their own.

<a id="read-lannoc_rmm_featurespy"></a>
#### Read: `lannoc_rmm_features.py`

Read from the first line to the last on 2026-12-24, together with `lannoc_rmm_endpoint_tools.py`, the helpers that its modules share. **Noticed while reading, nothing changed yet.** The modules that were split out of it were checked in their own batches.

**What it is now**: only a list of imports. It has no function of its own. It passes on 154 names from 37 modules, and the program itself uses 9 of them:

| Used by | Names |
| --- | --- |
| `serve_map.py` | `autostart_snmp_trap_listener`, `passkey_stepup_available` |
| `lannoc_rmm_agent.py` | `detect_warranty_vendor`, `get_warranty_api_config`, `lookup_hardware_warranty`, `save_hardware_warranty`, `list_software_catalog` |
| `lannoc_rmm_step_up_routes.py` | `passkey_stepup_available`, `issue_webauthn_stepup_challenge`, `verify_webauthn_stepup_assertion` |

**Noticed**

- *One for all*: whoever needs one name loads all 37 modules. An error in any of them, for example in the cable labels, would also stop passkeys, warranty lookups and the start of the SNMP trap receiver.
- *A door for one test in the real program*: `_queue_agent_cmd()` first looks here for a replacement of itself. Only `test_lannoc_core` uses that. The replacement does not get the time limit and the effect of the command either.
- *Errors as they are*: `_queue_agent_cmd()` answers with the bare English error text when something goes wrong.
- *Audit*: when the audit log cannot be written, `_audit()` says nothing.
- *Three ways to tell the system of an endpoint*: `_agent_os_kind()` here, `os_kind()` and comparing with `windows` in `lannoc_rmm_agent.py`.
- *Tidying*: 22 unused imports. The comment in `lannoc_rmm_step_up_routes.py` still says that passkeys live here; they are in `lannoc_stepup_policy.py`.

**Split: no. Remove it**, in one commit of its own that changes nothing else. **Done** on 2026-12-25 in split batch 2:

1. The three files above import from the modules that hold the names.
2. The 10 test files that use it do the same. Tests that replace a function must replace it in its own module.
3. The door in `_queue_agent_cmd()` goes, and `test_lannoc_core` no longer expects the file.
4. The file is deleted. `lannoc_rmm_endpoint_tools.py` stays: it holds shared helpers only.

It does not have to wait for the split of `lannoc_rmm_agent.py`, and doing it first makes that split a little smaller.

<a id="read-lannoc_msppy"></a>
#### Read: `lannoc_msp.py`

Read from the first line to the last on 2026-12-24. For the modules that came out of it, only the list of their functions was looked at here; what they do was checked in their own batches. **Noticed while reading: only what is marked Fixed is proven by a test and changed.**

**What it is now**: a list of imports, and two small functions that the program never calls (`_resolve_secret()`, `_mask()`). It passes on 150 names from 12 modules. The program itself uses 16 of them:

| Used by | Names |
| --- | --- |
| `serve_map.py` | `generate_report`, `due_report_schedules`, `mark_report_schedule_run`, `render_status_page_html` |
| `lannoc_automation.py` | `create_ticket`, `list_tickets`, `create_psa_ticket`, `list_psa_tickets`, `run_plugin_action`, `sync_itglue`, `get_branding_config` |
| `lannoc_config_backup.py` | `list_config_backups`, `get_config_diff`, `save_config_snapshot`, `accept_config_baseline` |
| `lannoc_customer_portal.py`, `lannoc_syslog_rules.py` | `create_ticket`, `list_tickets`, and the portal also `create_psa_ticket` |
| `lannoc_guest_wifi.py`, `lannoc_visibility.py` | `get_branding_config`, and guest Wi-Fi also `read_branding_logo` |

**Noticed**

- *Data can be lost*, as in `lannoc_rmm_agent.py`: when `v57_enterprise.json` cannot be read, `_load_state()` in `lannoc_msp_ops.py` goes on with an empty one and says nothing. The next save then wipes tickets, status pages, standby servers and report times.
  - The shared `read_json()` in `lannoc_common.py` does the same, and 84 modules name it. Best fixed there once, for all of them: put the unreadable file aside, say so, and never save over it.
  - **Fixed** on 2026-12-24, for all of them (`test_damaged_data_files`):
    - A damaged file is kept as `<name>.json.damaged-<time>` before anything replaces it. The log, an alert and the 3-2-1 backup card say so.
    - A file that is there but cannot be opened is never saved over: the save is refused with a reason.
    - 32 modules with a reader or writer of their own now use the shared ones.
    - *For developers*: `load_json()` refuses when the file cannot be opened, `read_json()` gives the default instead. `write_json()` refuses if the last read by the same thread failed.
    - *Left*: a list that is read once and then kept in memory (traffic, response times) is only protected against a damaged file.
- *Old imports in `serve_map.py`*: it takes 58 names from here in four blocks and uses 4. The rest are left from before their routes moved out. `import lannoc_msp as _v48f` is not used at all.
- *The same two helpers in 12 files*: `_mask()` and `_resolve_secret()` were copied into every module that was split off. `_mask()` is called in 2 of the 12, `_resolve_secret()` in 4. One copy of each in `lannoc_common.py` is enough.
- *Config backups go in a circle*: the routes in `lannoc_config_backup.py` call this file, which calls `lannoc_msp_ops.py`, which calls `lannoc_config_backup.py`.
- *Tidying*: about 30 unused imports.

**Split: no. Remove it**, but after the splits below. Then everything that uses it has to be changed only once. **Done** on 2026-12-25 in split batch 2, the splits below too.

**The first split stopped halfway**: these five modules each held several features. Their names even said so. **All split since 2026-12-25, nothing left to do here.**

| Module | Lines | Becomes |
| --- | ---: | --- |
| `core/lannoc_branding_psa.py` ✅ | 895 | `core/lannoc_branding.py` (name, logo), `integrations/lannoc_helpdesk.py` (Zendesk, Jira, Zoho Desk, Zammad), `integrations/lannoc_itglue.py` |
| `integrations/lannoc_probe_netbrain.py` ✅ | 986 | `integrations/lannoc_probe_hub.py` (remote probes), `integrations/lannoc_netbrain.py` (device suggestions) |
| `core/lannoc_plugins_warroom.py` ✅ | 719 | `core/lannoc_plugins.py`, `automation/lannoc_warroom.py` (war room and device locks), `integrations/lannoc_remote_edge.py` |
| `rmm/lannoc_msp_ops.py` ✅ | 894 | `rmm/lannoc_tickets.py` (tickets, helpdesk webhooks), `core/lannoc_status_pages.py`; config backups go to `automation/lannoc_config_backup.py`, report times to the reports module |
| `core/lannoc_ha_reports.py` ✅ | 563 | `core/lannoc_standby_servers.py`, `core/lannoc_ui_visibility.py`, `core/lannoc_scheduled_reports.py` |

- *Order*:
  1. `_mask()` and `_resolve_secret()` once, in `lannoc_common.py`.
  2. `lannoc_msp_ops.py` and `lannoc_ha_reports.py` together, because they share the report times and one state file.
  3. The other three, each on its own.
  4. The 7 files above and the 7 test files import from the real modules, the unused imports in `serve_map.py` go, and `lannoc_msp.py` is deleted.
- *Watch out*:
  - Tickets, status pages, standby servers, tab visibility and report times are in one file with one lock. Loading, saving and the lock move to one shared module, `core/lannoc_enterprise_store.py`. `lannoc_ha_snapshot.py` uses them too.
  - The probe store is locked too, and probes sign in with their own token: move that part with a security review.

<a id="read-lannoc_automationpy"></a>
#### Read: `lannoc_automation.py`

Read from the first line to the last on 2026-12-24. **Noticed while reading: only what is marked Fixed is proven by a test and changed.**

**What it is now**: 4,280 lines with about 20 features. Only half of it is the flow builder; the rest is SSH keys, secret references, local AI, the public status page, power cost and more. 27 other program files and 19 test files import from it.

**Fix first**

- *One flow holds up all the others*: the scheduler runs flows one after another in one thread. A wait block can last 10 minutes, and until it ends no other flow starts and no trigger is checked. Flows started by the RMM schedule do the same to scheduled Wake-on-LAN.
  - **Fixed** on 2026-12-24: every flow runs in a thread of its own, one run per flow at a time. So do flows of an RMM schedule and of SNMP traps.
- *A restart of Z9 starts flows again*: which conditions are already on is kept only in memory. A device that was offline before the restart counts as newly offline, so its flow runs a second time, for example a plug restart. The limit of runs per hour is forgotten too.
  - **Fixed** on 2026-12-24: the memory is kept in `flow_trigger_state.json`. It is saved before a flow runs, because the flow may restart this computer.
  - After a start, endpoints get 5 minutes to report before "offline" counts.
  - A schedule that was missed during a restart runs afterwards if it is at most three hours old, as before between two checks.
- *"Any endpoint" triggers miss the second one*: the endpoint trigger without a chosen computer, and the certificate trigger, fire when the first one goes wrong. They stay silent for every other one until all are fine again.
  - **Fixed** on 2026-12-24: one run per endpoint or certificate, one after another as the limits allow.
- *A failed sub-flow counts as done*: it is reported as failed only when every one of its steps failed, and its trigger step nearly always succeeds.
  - **Fixed** on 2026-12-24: a failed step without a red connection fails the block. The same goes for the RMM schedule and the webhook log.
- *The public status page can say too much*:
  - Planned maintenance lists every device window, also for devices that are hidden from the page.
  - "All Systems Operational" also shows when no device has been checked yet.
  - **Fixed** on 2026-12-24, both.

**The flow builder that works from a description**

- Without a model it looks for pieces of words. "When backups fail, open a ticket" gives a UPS battery trigger ("back**ups**") and an AI step ("f**ai**l").
- The finished flow is turned on, with made-up values in it such as the address `192.168.0.1`.
- The model is told of the wrong settings for the plugin block (`plugin`, `action`; the block reads `pluginId`, `blockId`), and not at all of 13 blocks that the page has, among them IF, AND/OR, email and all endpoint blocks.
- Block types that the model makes up are not refused.
- **Fixed** on 2026-12-24, all four. `FLOW_BLOCKS` is the list for the model, and a test compares it with the page.
  - *Tried* with a real 9B model (Ollama), which showed what synthetic answers had hidden, all fixed:
    - One invented block name threw the whole flow away. It is asked once more, told what was wrong.
    - Made-up email addresses, MAC addresses and plug names came through. A name stays only when the description has it.
    - The first answer after a pause took 15 seconds, close to the limit of 20. It is 90 now.
  - *Good to know*: 5 of 6 flows were right. The sixth had a wait in the wrong place, so a draft has to be read.
  - *Good to know*: the blocks that you add by hand on the page still start with sample values such as `192.168.0.1`.

**Smaller things**

- *AI step without a model*: it guesses the severity from words such as "error" and goes on as if it had been analysed. With a model, "not critical" counts as critical.
  - **Fixed** on 2026-12-24.
- *Approvals*: a yes also runs a flow that was turned off meanwhile. The page gets its answer only when the whole flow has ended; the same goes for boot sequences and webhooks.
  - **Fixed** on 2026-12-24: approvals answer after 20 seconds and webhooks after 8, and the flow goes on.
  - *Left*: boot sequences. Their page shows the log only at the end.
- *Smart plug block*: the time off can be set up to a day, but 2 to 30 seconds are used, without a word.
  - **Fixed** on 2026-12-24: Shelly up to 600 seconds. Home Assistant stays at 30, because there Z9 itself has to switch the plug on again, and says so.
- *Windows event trigger*: reads the 20 newest events per round, so more than that at once are missed, and the list of seen events grows until a restart.
  - **Fixed** on 2026-12-24: up to 300 per round, 1,000 are remembered.
- *Map search in Finnish*: "kamera" and "tulostin" are not turned into camera and printer, while "kytkin" and "reititin" are translated.
  - **Fixed** on 2026-12-24.
- *Data loss through `read_json()`*, as in the files above: client networks, quarantine list, approvals and the names of the SSH keys. Client networks have a reader of their own that does the same.
  - **Fixed** on 2026-12-24, client networks too.
- *Secrets*: the Vault token goes along if the Vault server redirects to another address. The secret of a flow webhook may be in the address, where the logs of a proxy keep it.
  - **Fixed** on 2026-12-24: the Vault token.
  - *Left*: `?secret=` still works, because some services can send nothing else. The manual says that a header is better.
- *English only*: what flow steps answer (known), "Now" for running maintenance on the status page, and the reasons Vault, Bitwarden and 1Password give.
  - **Fixed** on 2026-12-24: "Now" on the status page.
  - *Left*: flow steps and the reasons.
- *Tidying*: `serve_map.py` imports 49 names that it doesn't use; the module imports from itself in 6 places; the magic packet is written in three files; the headings still count old phases; 14,000 characters of JavaScript for the status page sit in one Python string.
- *Found while fixing*, all **fixed** on 2026-12-24:
  - A pause between runs longer than an hour ended after an hour.
  - A flow that was turned on again ran at once for a time that had passed meanwhile.
  - A UPS or price service that did not answer counted as fine, so the flow ran again afterwards.
  - After a gap of more than three hours, a schedule looked at the first three hours of it, not the last.
  - An Ansible block without a playbook ran `ping-all.yml`.

**Split: yes.** **Done** on 2026-12-25 in split batch 7. `execute_flow()` is one function of 741 lines with every block in it. Move it first as it is; giving each block its own function is a step of its own.

| New module | What moves into it |
| --- | --- |
| `core/lannoc_secret_refs.py` ✅ | `${ENV:…}`, Vault, Bitwarden and 1Password references |
| `core/lannoc_local_ai.py` ✅ | AI settings, answer language, the call to the model |
| `core/lannoc_client_networks.py` ✅ | list of client networks |
| `core/lannoc_quick_actions.py` ✅ | data for the phone page |
| `automation/lannoc_ssh_keys.py` ✅ | SSH key vault |
| `automation/lannoc_remote_console.py` ✅ | running scripts, saved scripts |
| `automation/lannoc_flows.py` ✅ | saving flows, templates, history |
| `automation/lannoc_flow_engine.py` ✅ | running a flow, conditions |
| `automation/lannoc_flow_blocks.py` ✅ | one function per block (after the move) |
| `automation/lannoc_flow_webhooks.py` ✅ | flow webhooks |
| `automation/lannoc_flow_scheduler.py` ✅ | triggers, cron, limits on runs |
| `automation/lannoc_flow_approvals.py` ✅ | approvals |
| `automation/lannoc_ai_flow_builder.py` ✅ | flow from a description, its layout |
| `automation/lannoc_ai_reports.py` ✅ | summary, incident report, triage, explanations |
| `automation/lannoc_page_alerts.py` ✅ | alerts on the page |
| `automation/lannoc_wake_on_lan.py` ✅ | magic packet, boot sequences |
| `automation/lannoc_replacement_forecast.py` ✅ | replacement forecast |
| `map/lannoc_risers.py` ✅ | links between floors |
| `map/lannoc_power_cost.py` ✅ | power cost |
| `map/lannoc_import_match.py` ✅ | matching imported rows to devices |
| `map/lannoc_map_query.py` ✅ | map search in words |
| `security/lannoc_quarantine_list.py` ✅ | quarantine list |

The page `/status` moves to the existing `map/lannoc_status_page.py`, and its script to a `.js` file.

- *Order*, each step a commit of its own:
  1. Secret references, which 14 program files use. The two helpers from [lannoc_msp.py](#read-lannoc_msppy) are already one (split batch 2).
  2. Local AI and what uses it, except the flow builder.
  3. The small ones that stand alone: risers, power cost, forecast, client networks, quarantine list, page alerts, quick actions, Wake-on-LAN, status page.
  4. SSH keys and the console, with a security review.
  5. The flows: saving, engine, approvals, webhooks, scheduler, builder.
  6. One function per block.
  7. Point the remaining imports at the new modules and delete the old file.
- *Watch out*:
  - The tests replace functions such as `_call_local_llm`, `execute_flow` and `run_remote_script` inside this file. After a move they must do so in the new module, or they would test nothing.
  - The settings reader for secrets, the scheduler's state and the locks may exist only once, each in its own module.

<a id="read-lannoc_visibilitypy"></a>
#### Read: `lannoc_visibility.py`

Read from the first line to the last on 2026-12-24. For the modules that came out of it, only the list of their functions was looked at here; what they do was checked in their own batches. **Noticed while reading: only what is marked Fixed is proven by a test and changed.**

**What it is now**: 685 lines with two features of its own, the local AI (settings, models, chat) and post-mortems. The rest passes on 130 names from 8 modules, of which the program uses 5 through this file.

**Fix first: the local AI is written twice**, here and in `lannoc_automation.py`, and the two differ:

| | Chat, session summaries, scripts (here) | Flow builder, AI step, reports, map search (`lannoc_automation.py`) |
| --- | --- | --- |
| API key saved as `${ENV:…}` or `${VAULT:…}` | works | the text itself is sent as the key, so the server refuses it |
| Server address that ends in `/v1` | asks `/v1/v1/…` and fails; the list of models too | works |
| Ollama model that does not know the `think` setting | asks again without it | fails, and the ready-made answer is used |
| Error | shown | hidden, only `fallback_unreachable` |

**Fixed** on 2026-12-25 (`test_local_ai`), and tried with a real Ollama server:

- `core/lannoc_local_ai.py` exists now, with the one call to the model and the list of models. The chat, summaries, scripts, flows, reports and NetBrain, which had a third copy, all use it.
- Flows and reports still go on without an answer, but say why (`aiError`, and `reason` in the AI step).
- Also found and fixed on the way:
  - *List Models* sent the saved key to any address typed in, and along with a redirect.
  - The chat did not see the ports a scan had found.
  - Reports gave up after 30 to 35 seconds.
  - The page's translator put the first hint of a field back whenever a page changed it.
- Tried on a real Open WebUI with an API key, and fixed: long thinking, the plain address, a refusal that was cut off.
- The role text in the AI settings reached only the chat. Now it goes along with everything the model is asked, and NetBrain also uses servers of the type *OpenAI-Compatible*.
- The standard role text is now a set of basic rules in 31 languages, tried on a real model. Editing it in Settings replaces it.
- Still open:
  - The rule not to repeat passwords does not hold: asked to explain a change in a configuration, the model still wrote the new password. Passwords have to be masked before the text is sent.
  - The chat is told only which devices are offline or have open ports. Asked about any other device on the map, it says that it does not know it.
  - *Explain* for a log entry falls back to the built-in rules without saying why.
  - Map search and NetBrain wait only 12 seconds, so the first question after a pause gets no AI answer.
- For the split: settings and chat still move to `core/lannoc_local_ai.py`.

**Also noticed**

- *Chat*:
  - **Fixed** on 2026-12-25, all three. The map now comes from where it is kept, in Business Mode too.
  - The page sends the question along with the earlier messages, and the server adds it once more, so the model gets it twice. Error messages go to the model as if it had said them.
  - Devices that were never checked count as online in what the model is told.
  - It reads the map from the file, but in Business Mode the database holds the map. To check: can the two differ?
- *Data loss*, as in the files above: when `v45_ai_copilot.json` cannot be read, the next save writes the defaults over the address, model and key. Post-mortems have a reader of their own that does the same. Saving the AI settings has no lock.
  - **Fixed** on 2026-12-24, post-mortems too. The missing lock: **fixed** on 2026-12-25.
- *Post-mortems*:
  - Without a summary the report states that the device was down "before recovery", which nobody has said. Without a device it blames "WAN / Core Gateway". The AI incident report had the same fault, and it was fixed there.
  - Neighbours on the map are listed as affected, whether they went down or not.
  - The report is always in English. The 31st one drops the oldest without a word, and none can be deleted by hand. *(Step 7 audit: report localization ✅ fixed via `resolve_report_lang` / `fmt_text`, except minor fallbacks `"WAN / Core Gateway"` and `"(AI unavailable: ...)"`; 31st-item cap & delete → feature for `ROADMAP.md`.)*
  - A duration that is not a number gives a plain error. *(Step 7 audit: ✅ fixed — router intercepts `ValueError` via `_NOT_A_NUMBER` and returns `errNotANumber`.)*
- *Two features do nearly the same*: post-mortems and the AI incident report. Decide with Jonne if they become one.
- *English only*: "Local AI is switched off", "AI request failed" and the other errors of the AI. They also name the setting in two ways.
  - **Fixed** on 2026-12-25.
- *Tidying*: `serve_map.py` imports 82 names from here and uses 4. 14 of the standard imports and 4 of the helpers here are not used. The same nine or ten helpers were copied into five of the modules below, where most are never called. 

**Split: yes, and then remove it.** **Done** on 2026-12-25 in split batch 5.

- `core/lannoc_local_ai.py`: settings, models and the one call to the model. The chat is in `core/lannoc_ai_chat.py`.
- `automation/lannoc_postmortems.py`: post-mortems.

**Seven of the eight modules that came out of it held several features** (`lannoc_shutdown_seq.py` was fine as it is). **All split since 2026-12-25, nothing left to do here.**

| Module | Lines | Becomes |
| --- | ---: | --- |
| `map/lannoc_fed_cam_smart.py` ✅ | 892 | `map/`: `lannoc_linked_sites.py`, `lannoc_cameras.py`, `lannoc_disk_health.py`, `lannoc_blame_meter.py`, `lannoc_ipv6_view.py`, `lannoc_change_log.py`, `lannoc_poe_planner.py`. The ping matrix has already moved |
| `map/lannoc_proxy_watchdog.py` ✅ | 745 | `map/lannoc_proxy_routes.py`, `map/lannoc_cable_book.py`, `automation/lannoc_watchdogs.py` |
| `iot/lannoc_wifi_presence_spot.py` ✅ | 645 | `iot/`: `lannoc_wifi_radar.py`, `lannoc_presence.py`, `lannoc_spot_price.py` |
| `security/lannoc_canary_cve.py` ✅ | 494 | `security/`: `lannoc_canary_ports.py`, `lannoc_cve_radar.py`, `lannoc_firewall_matrix.py` |
| `integrations/lannoc_crypto_cmdb.py` ✅ | 492 | `security/lannoc_crypto_audit.py`, `integrations/lannoc_cmdb.py`, `core/lannoc_audio_alerts.py` |
| `security/lannoc_watchtower_arp.py` ✅ | 332 | `security/lannoc_certificate_watch.py`, `security/lannoc_arp_guard.py`, `map/lannoc_path_trace.py`, `map/lannoc_discovery_inbox.py`; time travel, runbooks and incidents go to the modules that exist for them |
| `security/lannoc_chaos_compliance.py` ✅ | 329 | `map/lannoc_failover_simulation.py`, `security/lannoc_compliance_pack.py`; the blocklist check has its own `security/lannoc_net_intel.py` |

- *Order*:
  1. The copied helpers once, in `lannoc_common.py`; the unused ones go.
  2. Local AI: settings and chat. The one way to call the model is done.
  3. Post-mortems.
  4. The seven modules, each on its own.
  5. The remaining imports point to the real modules, and `lannoc_visibility.py` is deleted.
- *Watch out*: `tests/test_secret_references.py` checks the helpers in this file by name.

<a id="read-lannoc_core_featurespy"></a>
#### Read: `lannoc_core_features.py`

Read from the first line to the last on 2026-12-24, with the code around the backup schedules (`lannoc_noc_features.py`, the routes and the page). For the modules that came out of it, only the list of their functions was looked at. **Noticed while reading: only what is marked Fixed is proven by a test and changed.**

**What it is now**: 435 lines with three features of its own: scheduled configuration backups, the update check, and the migration bundle. The rest passes on 83 names from 12 modules, of which the program uses 5 through this file.

**Fix first: scheduled configuration backups**

- *They cannot be seen or removed*: the page has a button that adds a schedule, and nothing that lists, changes, turns off or deletes one. Pressing it twice adds the same schedule twice. It also says "scheduled" when the server refused.
  - **Fixed** on 2026-12-24: the card lists them, one per device, with run now, pause, edit and delete.
- *A failed backup is silent*: a wrong password or a device that does not answer is written nowhere, and nobody is alerted. The next try is a full interval later (24 hours from the page).
  - **Fixed** on 2026-12-24: the reason is in the list, and there is an alert.
  - No answer: tried again after 15 minutes and an hour, alerted at the second failure.
  - Refused sign-in: alerted at once and not tried again early, because that could lock the account.
- *Probably a drift alert at every backup of a MikroTik*: its export begins with a comment that holds the current time. The comparison covers the whole text, so it differs every time.
  - **Fixed** on 2026-12-24 (`comparable_lines()`, shared with the drift card).
  - The alert was also sent as `baseline_drift`, whose switch is off by default. It is now `config_changed` and needs only the switch of the schedule.
- *One bad address stops them all*: `validate_ipv4()` raises an error that ends the round before the times are saved. The schedules before it then run again at every scan, and those after it never run. The scan hides the error.
  - **Fixed** on 2026-12-24: a bad address is refused when saving, and an old one fails alone.
- *They run inside the quick scan*: each device can hold it up for half a minute. The schedules are read before the backups and written after, so one that was added meanwhile is lost.
  - **Fixed** on 2026-12-24: a thread of its own, four devices at once. Only the result is written into a schedule.
- *Passwords*:
  - A reference such as `${VAULT:…}` is not looked up; its text is sent as the password.
    - **Fixed** on 2026-12-24 (`require_secret()`), also for *Snapshot Now*.
  - When a MikroTik does not answer over HTTPS, the password goes over plain HTTP, without a word.
    - **Fixed** on 2026-12-24 with the endpoints: SSH is tried instead.
  - The schedules file keeps them as plain text, and a saved one cannot be cleared.
    - **Fixed** on 2026-12-24: a saved one can be cleared.
    - *Left*: plain text in the file, as in `settings.json`. A reference to Vault or an environment variable avoids it.
- *Found while fixing*, both **fixed** on 2026-12-24:
  - The first backups of several devices at once failed on Windows, because a folder's path resolves differently while another thread makes it.
  - An export that RouterOS packs as JSON was saved as it came, and a web page or an empty list counted as a configuration.
- *Not tried*: a real MikroTik or switch.

**Also noticed**

- *Update check is there twice*: here and in `lannoc_self_update.py`, each with its own memory of the last answer. The page asks both.
- *Migration bundle without passwords*:
  - Saved console scripts and the scripts in flows go along whole, and people write passwords in them.
  - So does the map, with its notes, and web addresses that have a secret in their path, as those of Discord and Home Assistant webhooks do.
  - Numbers are kept even under a secret name.
- *Data loss through `read_json()`*, as in the files above: the backup schedules with their passwords.
  - **Fixed** on 2026-12-24.
- *Tidying*: `serve_map.py` imports 34 names and uses 4. 11 standard imports are not used.

**Split: yes, and then remove it.** **Done** on 2026-12-25 in split batch 4, the five modules below too. Making the two update checks one is still to do.

- `automation/lannoc_config_schedules.py`: the backup schedules. The capture itself, `backup_device_config()`, is in `automation/lannoc_config_capture.py` since split batch 3, see [below](#read-lannoc_noc_featurespy).
- `core/lannoc_settings_bundle.py`: the migration bundle, and what counts as a secret.
- The update check goes to `core/lannoc_self_update.py`. Making one of the two is a commit of its own.

**Five of the modules that came out of it held several features.** **All split since 2026-12-25, nothing left to do here.**

| Module | Lines | Becomes |
| --- | ---: | --- |
| `integrations/lannoc_dns_ha_truenas.py` ✅ | 458 | `integrations/`: `lannoc_dns_blockers.py`, `lannoc_truenas_pools.py`, `lannoc_ha_power.py` |
| `map/lannoc_network_tools.py` ✅ | 450 | `map/`: `lannoc_ping_mesh.py`, `lannoc_iperf3.py`, `lannoc_dhcp_dns_check.py`, `lannoc_firmware_age.py`, `lannoc_expiry_calendar.py`; the path between two devices joins the other path trace, see [lannoc_visibility.py](#read-lannoc_visibilitypy) |
| `security/lannoc_net_audit.py` ✅ | 383 | `security/lannoc_vlan_audit.py`, `security/lannoc_port_baseline.py`, `automation/lannoc_isp_uptime.py`; the NetFlow collector goes to `map/lannoc_netflow.py` |
| `map/lannoc_health_history.py` ✅ | 308 | `map/`: `lannoc_health_score.py`, `lannoc_device_history.py`, `lannoc_annotations.py` |
| `map/lannoc_rack_wol.py` ✅ | 274 | `map/lannoc_racks.py`, `automation/lannoc_wake_schedules.py` |

- *Order*:
  1. The bundle, then the schedules, then the update check.
  2. The five modules, each on its own.
  3. The remaining imports point to the real modules (`serve_map.py`, `lannoc_rack_power.py`, `lannoc_rack_env_power.py` and 4 test files), and `lannoc_core_features.py` is deleted.
- *Watch out*: the bundle decides which passwords leave the server and which are kept. Move it with a security review.

<a id="read-lannoc_ops_featurespy"></a>
#### Read: `lannoc_ops_features.py`

Read from the first line to the last on 2026-12-24, with the backup store it uses (`lannoc_config_backup.py`), the card on the page and the rule for who may read. For the modules that came out of it, only the list of their functions was looked at. **Noticed while reading: only what is marked Fixed is proven by a test and changed.**

**What it is now**: 212 lines with one feature of its own, the card *Oxidized-Lite Config Diff Viewer* (paste a configuration, compare the two newest), and the one-time move of its old file into the shared store. The rest passes on 82 names from 7 modules.

**Fix first: everyone who is signed in can read the saved configurations**

- `GET /api/v39/config-diff` has no check of the role. A read-only user, or one limited to some customers, gets the text of any device's configuration, and those often hold password hashes, SNMP names and VPN keys.
  - **Fixed** on 2026-12-24: only administrators (`test_read_only_secrets`).
- `GET /api/v57/config-backup/diff` is the same.
  - **Fixed** on 2026-12-24 the same way.
- With *Require login* turned off, nobody has to sign in for it. It is on by default, and guest links do not reach it.

**Also noticed**

- *The card*:
  - It compares only the two newest. The server can compare any two and sends the list of the newest 20, but the page has nothing to choose them with.
  - A long comparison is cut at 400 lines, and a single configuration at 120, without a word.
  - A snapshot cannot be deleted, neither here nor through the API. Nothing limits how many are kept.
  - If loading fails, the card shows nothing about it. *(Step 7 audit: ✅ fixed in `lannoc-config-changes.js`.)*
- *The one-time move of the old file*: if it is interrupted, the next start moves everything again, and the snapshots are there twice.
- *English only*: "Device name/ID and config text are required" and the two other errors.
- *Three ways to compare*: here, in `lannoc_noc_features.py` and in `get_config_diff()` of `lannoc_config_backup.py`, all over the same store. One function is enough; the three APIs can keep their answers. *(Step 7 audit: no longer true — low-level diff is unified in `unified_diff()` in `lannoc_config_backup.py`.)*
- *Tidying*: `serve_map.py` imports 41 names from here and uses 5. 25 standard imports are not used.

**Split: no. Move and remove.** The three functions go to `automation/lannoc_config_backup.py`, where their routes already are. **Done** on 2026-12-25 in split batch 3, the splits below too.

**All seven modules that came out of it held several features.** **All split since 2026-12-25, nothing left to do here.**

| Module | Lines | Becomes |
| --- | ---: | --- |
| `automation/lannoc_ops_advisor.py` ✅ | 763 | `automation/`: `lannoc_health_advisor.py`, `lannoc_executive_report.py`, `lannoc_self_healing.py`; `map/`: `lannoc_subnet_planner.py`, `lannoc_power_outage.py`, `lannoc_split_dns.py`, `lannoc_asset_register.py`; maintenance windows go to the existing `rmm/lannoc_maintenance.py` |
| `map/lannoc_ipam_lldp.py` ✅ | 700 | `map/`: `lannoc_ipam.py`, `lannoc_neighbour_links.py`, `lannoc_port_matrix.py`, `lannoc_routing_tunnels.py`, `lannoc_change_feed.py`; `core/lannoc_qr_code.py`; for the ping matrix see below |
| `core/lannoc_sso_totp.py` ✅ | 597 | `core/lannoc_sso.py`, `core/lannoc_totp.py` |
| `integrations/lannoc_cloud_hybrid.py` ✅ | 562 | `integrations/lannoc_cloud_accounts.py`, `integrations/lannoc_smart_plugs.py`, `map/lannoc_public_ip.py` |
| `automation/lannoc_site_alerts.py` ✅ | 467 | `automation/lannoc_site_agents.py`, `automation/lannoc_alert_routing.py` |
| `integrations/lannoc_mesh_actions.py` ✅ | 364 | `integrations/lannoc_vpn_mesh.py`, `integrations/lannoc_docker_actions.py`, `automation/lannoc_digest_preview.py`; Proxmox goes to the existing `integrations/lannoc_proxmox.py` |
| `map/lannoc_status_page.py` ✅ | 179 | keeps the status page; `integrations/lannoc_uptime_kuma.py` |

- *Three features ping between devices*: `run_ping_matrix()` in `lannoc_ipam_lldp.py`, another in `lannoc_fed_cam_smart.py`, and `run_mesh_latency()` in `lannoc_network_tools.py`. **Done** on 2026-12-25: all three are one, in `map/lannoc_ping_matrix.py`.
- *Order*:
  1. Who may read the configurations, as a commit of its own.
  2. The three functions move.
  3. The seven modules, each on its own; single sign-on and 2FA last, with a security review.
  4. The remaining imports point to the real modules (`serve_map.py`, `lannoc_automation.py`, `lannoc_ops_advisor.py`, `lannoc_cable_labels.py`, `lannoc_ipam_lldp.py`, `lannoc_chaos_compliance.py` and 4 test files), and `lannoc_ops_features.py` is deleted.
- *Watch out*:
  - The move of the old file is registered when this file is imported. Without that import, old snapshots would never be moved.
  - `_http_json()` in `lannoc_sso_totp.py` looks up this file by name, so that tests can replace it. That goes too.

<a id="read-lannoc_opspy"></a>
#### Read: `lannoc_ops.py`

Read from the first line to the last on 2026-12-24, with the code that calls it and `lannoc_containers.py`, which does nearly the same for containers. For the other modules that came out of it, only the list of their functions was looked at. **Noticed while reading: only what is marked Fixed is proven by a test and changed.**

**What it is now**: 592 lines with seven features of its own:

- the containers of one device (Docker, or the apps of a TrueNAS)
- UPS readings from a NUT server
- the test button of PrusaLink, TrueNAS and Windows Server
- restarting and shutting down Windows and TrueNAS
- `/metrics` for Prometheus
- the SSDP search
- the network digest

The rest passes on 40 names from 10 modules.

**Fix first: the TrueNAS API key can go over plain HTTP**

- The code here never does that: the key could be read on the network, and TrueNAS cancels a key that it gets that way.
- `fetch_truenas_apps()` in `lannoc_containers.py` still does. When the address is saved without `https://` and TrueNAS does not answer over HTTPS, it sends the key to `http://` as well. The containers card asks it, so a TrueNAS that is restarting may be enough.
  - **Fixed** on 2026-12-24: `http://` only when it is typed (`test_vendor_clients_and_polling`).

**Also noticed**

- *Containers of one device* (**Fixed** on 2026-12-25 after split batch 6, `test_device_probes`):
  - A TrueNAS that is saved by its name is never matched to its device on the map, so its apps are not shown there.
  - The published ports of TrueNAS apps are looked for in the wrong place, so they are always empty. `lannoc_containers.py` reads them right.
  - When Docker answers its socket with an error, the card shows "no containers" and not the error.
  - The reason why port 2375 did not answer is not told.
- *Windows saved by its name*: reading and testing it work, but restarting it asks for "the device's host name or IP address", because only an IPv4 address is accepted.
- *SSDP on Linux*: it means to search every network the server is in. Many Linux systems give only `127.0.1.1` for their own name, so just one network is searched.
- *Prometheus and the digest disagree*: a pool with the state `HEALTHY`, or with none, is fine in the digest and unhealthy in `/metrics`.
- *English only*: the reason on the printer card (the translated one is there, but is not passed on) and "Invalid integration kind". The digest that goes to the webhook is on the roadmap with the other alerts.
- *Tidying* (**Done** with the split): `run_isp_speedtest()` is called only by a test. 4 standard imports are not used. The text at the top still lists VPN peers, DNS, Speedtest Tracker and OpenAPI, which are elsewhere.

**Split: yes, and then remove it.** **Done** on 2026-12-25 in split batch 6.

| Feature | Goes to |
| --- | --- |
| Containers of one device ✅ | `integrations/lannoc_docker.py` and `integrations/lannoc_truenas_apps.py`, together with the halves in `lannoc_containers.py` |
| UPS over NUT ✅ | the existing `integrations/lannoc_ups.py` |
| Test button ✅ | `integrations/lannoc_integration_test.py` |
| Restart and shut down ✅ | the existing `automation/lannoc_power_actions.py`, the only one that uses it |
| Prometheus ✅ | `integrations/lannoc_prometheus_metrics.py` |
| SSDP search ✅ | `map/lannoc_ssdp_discovery.py` |
| Network digest ✅ | `automation/lannoc_digest.py` |

**Two of the modules around it held several features.** **All split since 2026-12-25, nothing left to do here.**

| Module | Lines | Becomes |
| --- | ---: | --- |
| `integrations/lannoc_metrics_probes.py` ✅ | 755 | `integrations/`: `lannoc_node_exporter.py`, `lannoc_windows_metrics.py`, `lannoc_truenas_client.py`; PrusaLink goes to the existing `iot/lannoc_prusa.py`; it keeps the choice of what to ask and the saving |
| `integrations/lannoc_containers.py` ✅ | 381 | `integrations/`: `lannoc_docker.py`, `lannoc_truenas_apps.py`, `lannoc_kubernetes_pods.py`; it keeps the card's routes and the port map |

- *Order*:
  1. The key over HTTP, as a commit of its own.
  2. `validate_ipv4()` moves from `lannoc_diagnostics.py` to `lannoc_common.py`: four modules take it from here.
  3. The TrueNAS connection, then the containers from both files. One reader for each is a commit of its own after the move.
  4. The other features, one by one.
  5. The remaining imports point to the real modules (`serve_map.py`, 13 modules and 9 test files), and `lannoc_ops.py` is deleted.
- *Watch out*: several tests replace functions in this file by name. After the move they have to replace them in the new module, or they test the real network.

<a id="read-lannoc_telemetrypy"></a>
#### Read: `lannoc_telemetry.py`

Read from the first line to the last on 2026-12-24. It only passes names on, so four of the modules behind it were read whole too (`lannoc_netflow_switch.py`, `lannoc_rack_env_power.py`, `lannoc_app_patching.py`, `lannoc_isp_multiwan.py`), and the background loop in `serve_map.py` that uses it. For the other seven, only the list of their functions was looked at. **Noticed while reading: only what is marked Fixed is proven by a test and changed.**

**What it is now**: 88 lines without a function of its own. It passes on 63 names from 11 modules. `serve_map.py` imports 27 of them and uses 4; `lannoc_rmm_agent.py` and `lannoc_rmm_dispatch_routes.py` use one each.

**Fix first: checking the internet lines by hand can swallow the alert** (**Fixed** on 2026-12-25)

- The multi-WAN monitor alerts on exactly the second failed check in a row. The check button counts as a check too, but sends no alert.
- If the button makes the second failed check, the next automatic one is the third, and no alert about the outage is ever sent.
- The same goes for the message that a line is back.
- *Now*: each line remembers whether its outage was told. The button only shows the result. The check that runs every minute sends the alerts.
- *Found and fixed at the same time*:
  - An outage within the pause between two equal alerts (15 minutes unless changed) was never told.
  - When the clocks go back, results were lost for an hour, and no outage was noticed.
  - Two checks at the same moment lost one result.
  - The lines were checked one after another, so dead ones held up the rest.
- *Not tried*: two real internet lines.

**Also noticed**

- *The background loop in `serve_map.py`*: one loop does wake schedules, RMM schedules, app updates, ransomware canaries, custom probes, rack sensors, Nokia and self-healing, one after another.
  - Whatever is slow holds up all that comes after it. Rack sensors can take several seconds each, and up to 60 fit in.
  - An error in the RMM schedules ends the whole round. The schedules that were due at the same time are already marked as run, so they are skipped until their next time.
  - Five jobs run only if the loop happens to pass during the first 30 seconds of a period (10, 15 or 60 minutes). A round always takes a little over 30 seconds, so a period is sometimes missed. The job then comes one period late: warranties, password rotation (LAPS), patch approval, MDM, domains and certificates.
- *Rack sensors*:
  - Editing a sensor forgets that it has already alerted, so the same alert comes again.
  - The 61st sensor drops another one without a word.
  - They are read also when the module *Rack & IPAM* is switched off.
  - The SNMP community is in the sensor's address, and everyone who is signed in gets it.
- *Evidence pack for the internet provider*:
  - The speed tests stand under "Timestamp (UTC)", but the times are the server's local time. In a dispute that matters. **Fixed** on 2026-12-25.
  - The list of outages is cut at 200 without a word. **Fixed** on 2026-12-25: the report says so.
  - The report is always in English.
- *App updates*: an endpoint that is offline in the first two hours of the window waits for the next window, a week later. The card should say so.
- *Data loss through `read_json()`*, as in the files above: the rack sensors and the evidence pack with its 30 days of samples.
  - **Fixed** on 2026-12-24.

**Split: no, only remove.** The six files that import from it take the names from the real modules: `serve_map.py`, `lannoc_rmm_agent.py`, `lannoc_rmm_dispatch_routes.py` and 3 test files.

**Four of the 11 modules held several features.** **All split since 2026-12-25, nothing left to do here.**

| Module | Lines | Becomes |
| --- | ---: | --- |
| `map/lannoc_demo_replay.py` ✅ | 542 | `map/lannoc_replay_clip.py`, `map/lannoc_demo_map.py` |
| `automation/lannoc_isp_multiwan.py` ✅ | 466 | `automation/lannoc_isp_evidence.py`, `automation/lannoc_multi_wan.py` |
| `map/lannoc_ipam_tools.py` ✅ | 208 | `map/lannoc_stale_addresses.py`, `map/lannoc_dns_zone_export.py`; the subnet calculator joins `map/lannoc_subnet_planner.py`, see [lannoc_ops_features.py](#read-lannoc_ops_featurespy) |
| `map/lannoc_netflow_switch.py` ✅ | 129 | `map/lannoc_switch_port_notes.py`; the old NetFlow names in it go |

`automation/lannoc_wan_speedtest.py` (625) is one feature. When the pages use one of its three APIs, the other two can go.

- *Order*:
  1. The swallowed alert, as a commit of its own. **Done** on 2026-12-25.
  2. The imports, and `lannoc_telemetry.py` is deleted. **Done** on 2026-12-25.
  3. The four modules, each on its own. **Done** on 2026-12-25.
  4. The background loop: each job with its own due time and its own error handling, and the slow ones in threads of their own. That changes what the program does, so it is not part of a split.
- *Watch out*: `tests/test_lannoc_core.py` has a list of files that must exist. **Done** in split batch 7: `lannoc_automation.py` is off the list.

<a id="read-lannoc_servicespy"></a>
#### Read: `lannoc_services.py`

Read from the first line to the last on 2026-12-24, with `lannoc_alerts.py` behind it and the parts of `serve_map.py`, the switch readers and the map page that touch it. For the backups, the history and the MAC lookup, only the list of their functions was looked at. **Noticed while reading: only what is marked Fixed is proven by a test (`test_open_ports_and_sockets`) and changed.**

**What it is now**: one feature, the service check. It asks the web pages and ports of the devices on the map, during each scan and with the button *Probe Services*. *Deep Scan* also looks for 65 known ports first. The file also passes on 23 names from four modules that were split out of it, and has the route of the SSDP search.

**Fix first**

- *Deep Scan fails when a MikroTik SwOS or Aruba switch is on the map*:
  - Those switches keep the list of their sockets in `ports`, the same field where other devices keep their open port numbers.
  - When the scan finds an open port on such a switch, saving mixes the two lists and stops with an error. The scan of all devices is lost, after minutes of waiting.
  - Checking the ports of one such switch in the diagnostics replaces its list of sockets with numbers, until the switch is read again.
  - The open ports need a field of their own, or the sockets do.
  - **Fixed** on 2026-12-25: the sockets are now in `switchPorts`. `sockets_apart()` puts older maps right when they are loaded or saved. MikroTik RouterOS and Nokia had the same problem.
  - Found while fixing: sockets 21 to 23 counted as open FTP, SSH and Telnet ports in the security checks.
- *Printers may print a page at every scan*:
  - Port 9100 is treated as a page of measurements (Node Exporter) and gets a web request. On most network printers that port prints whatever is sent to it.
  - It starts once 9100 is among the ports of the printer, for example after a Deep Scan.
  - *Node Metrics* and the speed test in the diagnostics send a web request to that port too.
  - **Fixed** on 2026-12-25: nothing is sent to that port any more, except by *Node Metrics* to a device with a sign of being a computer. Tried with a synthetic printer, not with a real one.

**Also noticed**

- *Alerts*:
  - One failed try is enough for "went down". There is no second try. **Fixed** on 2026-12-25.
  - Nothing tells when the service is back. **Fixed** on 2026-12-25.
  - The texts are always in English.
- *A device that goes offline* keeps the last state of its services, so the map can show them green. **Fixed** on 2026-12-25 in the side panel; *Services* already did it right.
- *Deep Scan and other sites*: devices that a site agent reported are asked from this server. If both sites use the same addresses, the answer comes from another device here.
- *Devices with only `ip`* and no `ips` are never checked. `node_ips()` in `lannoc_common.py` reads both. **Fixed** on 2026-12-25.
- *An ordinary check* looks at 8 known ports. Others, such as Grafana, are checked only after a Deep Scan has found them. The page doesn't say so.
- *Certificates*: the warning always comes at 14 days, which can't be changed.
- *The same code twice*: writing the history and sending the alerts is both here and in the scan in `serve_map.py`. **Fixed** on 2026-12-25: both use `tell_changes()`.

**Split: no.** After these moves it holds one feature. **Done** on 2026-12-25 in split batch 4, and the SSDP search in split batch 6:

| What | Goes to |
| --- | --- |
| The 23 names passed on ✅ | nowhere: `serve_map.py` takes its 6 from `lannoc_alerts.py`, `lannoc_backup.py`, `lannoc_history.py` and `lannoc_mac_lookup.py` |
| `/api/discover-services` ✅ | `map/lannoc_ssdp_discovery.py`, see [lannoc_ops.py](#read-lannoc_opspy) |
| `expiry_text()` ✅ | `core/lannoc_cert_info.py`: the check of certificates and domains uses it too |
| The alerts of a check in `serve_map.py` ✅ | here, as one function for the scan and the button |

The four modules behind it hold one feature each and stay.

- *Order*: the two fixes, each as a commit of its own; then the imports; then the moves.
- *Watch out*: `lannoc_rmm_services.py` is something else, the services of Windows and Linux on the endpoints.

<a id="read-lannoc_guest_wifipy"></a>
#### Read: `lannoc_guest_wifi.py`

Read from the first line to the last on 2026-12-24, with its card in `lannoc-shell.js` and its public pages in `serve_map.py`. **Noticed while reading: only what is marked Fixed is proven by a test and changed.**

**What it is now**: the guest Wi-Fi password and its rotation, sending it to the router, posters in five formats, printing, sending pictures to a signage server, a schedule, and a QR code encoder that the IPAM labels use too.

**Fix first**

- *Passwords everyone signed in can read*: `GET /api/v47/guest-wifi` answers any role with the password of the router, the password of the FTP server, the address of the webhook and the last 14 guest passwords.
  - **Fixed** on 2026-12-24: other roles get only the guest login, and administrators a mask (`test_read_only_secrets`). The SNMP community of `/api/network-devices` and `/api/v32/fiber/config` had the same problem.
- *Only OpenWrt really gets the new password*:
  - The card also offers ASUSWRT, UniFi, Omada, MikroTik, Fritz!Box and Zyxel. For those, Z9 sends a message of its own making to the typed address, which no such router understands.
  - If the address answers at all, the card says "Pushed to UNIFI API".
  - FEATURES.md and the hint on the card promise all seven.
  - **Fixed** on 2026-12-25: each brand has its own real password change in `lannoc_guest_password.py`, and Zyxel without the cloud is new (`test_guest_wifi_password`, against synthetic routers).
  - The card says which brands haven't been proven on real hardware.
  - ASUS is proven on a real GT-AX6000 with firmware 3.0.0.6, which keeps guest networks in profiles: a phone joined with the new password. Older ASUS firmware has only been tried against synthetic routers.
  - UniFi is proven on a real Express 7 with a local admin: a phone joined with the new password. An API key has only been tried against a synthetic console.
- *The posters can show a password that doesn't work*: the new one is saved, shown, sent and printed also when the router refused it or didn't answer. For OpenWrt, the answers to the two calls that change the password aren't looked at.
  - **Fixed** on 2026-12-25: the router gets the password first and is read again. After a refusal the old one stays, nothing is sent or printed, and the card shows the reason.
- *The PNG poster shows the password in capitals*: its own font has only capitals, so `Maple-River-123` becomes `MAPLE-RIVER-123`. Characters the font lacks become spaces. The QR code is right. PNG is also the default for the signage server.
  - **Fixed** on 2026-12-25: the font has small letters and every symbol, and a long password gets smaller letters.
- *An unreadable settings file is replaced*: if the file can't be read, opening the card makes a new password and saves the defaults over everything.
  - **Fixed** on 2026-12-24: the card shows the reason, and the password stays (`test_damaged_data_files`).

**Also noticed**

- *Rotation*: the choice Daily / Weekly / Manual does nothing. Only *Schedule* in the lower card rotates, and it is off by default.
  - **Fixed** on 2026-12-25 (`test_guest_wifi_schedule`): Daily and Weekly have a time, Weekly a weekday, and there is a fourth choice, *By the schedule below*.
  - Older settings become *Manual*, or *By the schedule below* where the schedule already changed the password, so that no password changes by surprise.
- *Schedule*:
  - If the server is off at that minute, the day is skipped.
    - **Fixed** on 2026-12-25 for Daily and Weekly. A schedule in the lower card is still skipped.
  - A schedule that can't be understood is saved and never runs, without a word. `1-5/2` and names such as `MON` work in Flows but not here.
    - **Fixed** on 2026-12-25: it is refused, and the reader of Flows is used.
- *Public pages*:
  - They are on by default, so anyone who reaches the server can read the guest password without signing in.
  - When they are switched off, the QR code disappears from the card and the poster for signed-in people too: the pictures come without the sign-in token, and the session cookie isn't accepted there.
- *PostScript* can't print: the line that centres text hands its values over in the wrong order.
  - **Fixed** on 2026-12-25. Not tried on a real printer.
- *PDF*: languages with other letters (Bulgarian, Greek, Ukrainian, Japanese, Korean, Hindi, Thai) become question marks. Letters such as ä and ö are probably missing, because the font has no encoding set.
  - **Fixed** on 2026-12-25: ä and ö. The other alphabets still become question marks.
- *PNG* is always in English, and the web page poster always says "LAN NOC", also with an own brand.
  - **Fixed** on 2026-12-25: the brand. PNG is still in English.
- *What was sent and printed* is told in English on the card.
  - **Fixed** on 2026-12-25.
- *SFTP*:
  - Without the `paramiko` package, the typed password isn't used at all, and only an SSH key works.
  - With it, the server's host key isn't checked.
  - **Fixed** on 2026-12-25: `sftp` signs in with the typed password, `paramiko` is no longer used, and the host key is checked. Tried on a real Windows Server with a key and with a wrong password, not yet with a right one.
- *FTPS*: the certificate of the server isn't checked (noticed on 2026-12-25).
- *Printing on Windows* leaves the file with the password in the temp folder.
  - **Fixed** on 2026-12-25: deleted after five minutes, also what older versions left.
- *Date on the posters* is in UTC, so a rotation just after midnight shows yesterday in Finland.
  - **Fixed** on 2026-12-25.
- *Saving*: two saves at once can lose one, there is no lock.
  - **Fixed** on 2026-12-25.
- *Texts*: the results of sending, printing and uploading are always in English.
  - **Fixed** on 2026-12-25 in all 31 languages. The reason a printer or server gives stays as it came.

**Split: yes.** **Done** on 2026-12-25 in split batch 8.

| Module | Lines (about) | Gets |
| --- | ---: | --- |
| `map/lannoc_guest_wifi.py` (stays) ✅ | 435 | settings, rotation, message, schedule, routes |
| `map/lannoc_guest_wifi_posters.py` ✅ | 590 | web page, SVG, PNG, PDF, PostScript, infoscreen, texts in 31 languages |
| `core/lannoc_qr_code.py` ✅ | 290 | the QR encoder, with `qr_svg()` from [lannoc_ipam_lldp.py](#read-lannoc_ops_featurespy) |
| `map/lannoc_guest_wifi_delivery.py` ✅ | 230 | printers and the signage server |
| `map/lannoc_guest_wifi_router.py` ✅ | 60 | the password to the router (not needed any more, see split batch 8) |

- *Order*:
  1. The passwords in the answer, then the router choices: either real support or only those that work. Each as a commit of its own.
  2. The QR encoder, because others use it.
  3. Posters, delivery and router.
  4. The nine imports of the file from itself go away on the way.
- *Decide with Jonne*: which routers get real support, and whether the public pages should be off by default.
- *Watch out*:
  - `/guest-wifi/...` is served in `serve_map.py` before the sign-in check. Those addresses must stay the same, screens in lobbies point at them.

<a id="read-lannoc_noc_featurespy"></a>
#### Read: `lannoc_noc_features.py`

Read from the first line to the last on 2026-12-24, and so were the eight modules split out of it earlier. **Noticed while reading: only what is marked Fixed is proven by a test and changed.**

**What it is now**: 175 lines. It passes on 34 names from 9 modules, and has three functions of its own: fetching the configuration of a device, the list of saved ones, and the comparison of two. `serve_map.py` imports 26 of the names and uses 6.

**Fix first**

- *Known devices (`lannoc_rogue_mac.py`)*: if the file of known devices can't be read, the next scan starts from nothing and approves every device on the network, without an alert.
  - **Fixed** on 2026-12-24: nothing is saved, and after a damaged list no device is approved by itself (`test_damaged_data_files`).
- *Fetching a configuration*:
  - From MikroTik over REST, the user name and password go over plain `http://` when `https://` doesn't answer.
    - **Fixed** on 2026-12-24: then SSH is tried (`test_config_backup_store`).
  - Over SSH, a typed password is used only where `sshpass` is installed, as in the Docker image. On Windows it is ignored. `core/ssh_password.py` already solves that.
    - **Fixed** on 2026-12-24 with `run_with_password()`.
  - Over SSH, it isn't checked whether the device is the same as before, so the password can go to another one at that address.
    - **Fixed** on 2026-12-25 for everything that uses SSH, in `core/ssh_host_keys.py` (`test_ssh_host_keys`).

**Also noticed**

- *Uptime (`lannoc_incidents.py`)*: **Fixed** on 2026-12-25 (`test_scan_records`). Only time with a record counts.
  - A device whose state isn't known, such as one without an address, counted as down. Now it has no figure.
  - Time before the first record counted as up. Now it is left out.
  - A device that never changed got 100 % or 0 %, from how it is right now. Now it is counted from its first record.
  - The file was read again for every device in each scan. Now it is read once.
- *Speed of a port over SNMP (`lannoc_snmp_bandwidth.py`)*: it used the small counters, which start over after about 34 seconds at 1 Gbit/s.
  - **Fixed** on 2026-12-25 (`test_snmp_ports_and_ups`): the big ones (`ifHCInOctets`) are read when the device has them. When two readings can't tell the speed, none is shown.
  - Also fixed: only the first 64 ports were read, and ports above 4 Gbit/s showed the wrong speed.
- *Known devices*:
  - Two devices at the same address were reported once, and never again after that alert was marked as seen.
    - **Fixed** on 2026-12-25 (`test_scan_records`): a conflict that was gone for an hour and comes back is reported again.
  - *Quarantine* only marks the device; it is on the roadmap.
  - Marking a device while a scan ran could be lost.
    - **Fixed** on 2026-12-25 with a lock.
- *Guest links (`lannoc_saved_views.py`)* never ended, and didn't show when they were last used.
  - **Fixed** on 2026-12-25 (`test_guest_links_and_proxmox`): a new link ends after 30 days unless another time is chosen. Links made before go on without an end.
- *Saved views*: two people saving at the same time overwrote each other's list.
  - **Fixed** on 2026-12-25: a view is added or deleted on its own.
- *Latency history*: addresses that are no longer in use stayed in the file for good.
  - **Fixed** on 2026-12-25: they go a week after their last sample.
- *Proxmox*: the token was sent without checking the certificate, and the card didn't say so.
  - **Fixed** on 2026-12-25: it is checked unless somebody unticks *Check the TLS certificate*. This also goes for Proxmox servers saved through the API.
- *UPS over SNMP*: a silent address took up to 18 seconds.
  - **Fixed** on 2026-12-25: 3 seconds, with all values in one question.
- *The end of a scan in `serve_map.py`*: the latency, uptime and known devices were in one try.
  - **Fixed** on 2026-12-25 in `map/scan_records.py`: each on its own, and the log names the one that failed. The scheduled backups got their own timer on 2026-12-24.
- *Texts*: the refusals of the configuration, Proxmox and SNMP speed were always in English.
  - **Fixed** on 2026-12-25.
- *Still open*: a guest link without a name is called "Read-Only Guest" in every language, and the incident timeline shows "up" and "down" in English. *(Step 7 audit: incident timeline ✅ fixed in `lannoc-device-uptime.js`; `"Read-Only Guest"` default still open in `lannoc_guest_links.py`.)*

**Split: no, only remove.** **Done** on 2026-12-25 in split batch 3, the two splits below too. The one comparison for all three APIs is still to do.

| What | Goes to |
| --- | --- |
| `backup_device_config()` ✅ | `automation/lannoc_config_capture.py` (new) |
| `list_config_backups()`, `diff_config_backups()` ✅ | the existing `automation/lannoc_config_backup.py`, with one comparison for all three APIs |
| The 34 names passed on ✅ | nowhere: `serve_map.py` and `tests/test_lannoc_core.py` take theirs from the real modules |

**Two of the eight modules held several features.** **All split since 2026-12-25, nothing left to do here.**

| Module | Lines | Becomes |
| --- | ---: | --- |
| `automation/lannoc_incidents.py` ✅ | 274 | `map/lannoc_device_uptime.py`; the old maintenance API goes to `rmm/lannoc_maintenance.py`; the Slack and Pushover senders are used nowhere and go |
| `map/lannoc_saved_views.py` ✅ | 103 | itself, and `core/lannoc_guest_links.py` for the links |

The other six are fine: port scanner, latency, known devices, SNMP speed, UPS and Proxmox.

- *Order*: the three fixes, each as a commit of its own; then the three functions and the imports; then the two modules.
- *Watch out*:
  - `is_valid_guest_token()` decides who gets in without signing in. Move it on its own, with its tests.
  - The routes of the configurations import the file inside the functions, so a search at the top of the files doesn't find them.

<a id="read-lannoc_tlspy"></a>
#### Read: `lannoc_tls.py`

Read from the first line to the last on 2026-12-24. Batch 19 had already tested and fixed it. **Noticed while reading: only what is marked Fixed is proven by a test and changed.**

**What it is now**: 1,398 lines with three things in them: keys and certificates made in plain Python, the Let's Encrypt client, and the HTTPS server of Z9 with its settings and 7 routes.

**Fix first**

- *Agents can be cut off by a new certificate*: agents installed with the self-signed certificate accept only its public key.
  - Let's Encrypt and an imported certificate bring another key, so those agents can't connect any more. The card asks before a certificate is removed, but not before one is replaced.
  - Going back to a self-signed certificate makes a new key again, so that doesn't bring them back.
  - The same happens when the saved key can't be read: a new one is made without a word.
  - **Fixed** on 2026-12-25 (`test_tls_agent_trust`). The key of the self-signed certificate stays for good, in `tls/agent_key.pem`:
    - Let's Encrypt signs the same key, so agents accept its certificate too.
    - Next to an imported certificate, Z9 still answers with the self-signed one, by IP address and at every name that the imported one isn't for.
    - It asks before agents are cut off: when an imported certificate is for an address that agents use, when a self-signed one replaces another, and when the key can't be read.
    - The key also stays when the certificate is removed. Who wants a new one deletes the file.
- *A failed Let's Encrypt try changes the address*: the new domain is saved before the certificate is there. With the redirect to HTTPS on, browsers are then sent to a name that the certificate doesn't have.
  - **Fixed** on 2026-12-25: the domain, the e-mail address and the test switch are saved only with the certificate.

**Also noticed**

- *Renewal*:
  - Let's Encrypt renewal turns HTTPS on again when it was turned off by hand.
  - A failed renewal shows only in the log and on the card. Nothing sends an alert, and an imported certificate gets no warning from here either.
  - A certificate file that can't be read counts as present with no date, so it is never renewed.
  - The log says agents must be enrolled again after a self-signed renewal. The key is kept, so that isn't true. **Fixed** on 2026-12-25.
- *Settings*: when `tls_config.json` can't be read, the defaults are used: HTTPS stays off, and the next save writes over the file.
  - **Fixed** on 2026-12-24: the file is no longer lost. HTTPS still stays off until it is back.
- *Let's Encrypt account key*: it is written first and closed to other users after that. The certificate's own key is written the right way.
- *Two requests at once*: nothing stops a second Let's Encrypt request while one is running.
- *Every signed-in role* sees the e-mail address given to Let's Encrypt in `GET /api/tls/status`.
- *Redirect to HTTPS (`serve_map.py`)*:
  - The settings file is read again for every page and API request over HTTP.
  - Without a domain, an address like `[::1]:8765` is cut at the first colon, so the redirect leads nowhere.
- *Texts*: errors of the import, the listener and Let's Encrypt are always in English.

**Split: yes, into 3 modules.** **Done** on 2026-12-25 in split batch 9.

| Module | Lines, about | What moves into it |
| --- | ---: | --- |
| `core/lannoc_p256_certs.py` (new) ✅ | 290 | P-256 keys and signatures, DER and PEM, the certificate request, the self-signed certificate, the public-key pin |
| `core/lannoc_acme.py` (new) ✅ | 370 | the Let's Encrypt client, its answers on port 80, `sanitize_domain_list()`, `_OwnPortHTTPServer` |
| `core/lannoc_tls.py` (stays) ✅ | 760 | `TlsServerManager`, checking and reading certificates, the check before Let's Encrypt, the routes |

Why, when it is one feature on the page:

- `lannoc_private_ca.py` takes 14 names from this file, 10 of them private ones, only to make certificates.
- `lannoc_webauthn.py` has its own copy of the same P-256 arithmetic. It can use the shared one.

`TlsServerManager` is 420 lines, but it is one thing: one lock, one settings file, one listener. It stays whole.

- *Order*: the two fixes, each as a commit of its own; then `lannoc_p256_certs.py` with `lannoc_private_ca.py`; then `lannoc_acme.py`; last the copy in `lannoc_webauthn.py`, on its own.
- *Watch out*:
  - The names that other files use lose their underscore when they move, such as `_der_seq()`.
  - `lannoc_webauthn.py` decides who gets in with a passkey. It also checks that a point is on the curve; keep that check, and run the passkey tests before and after.
  - `inspect_cert_file()` and `lannoc_cert_info.py` read certificates the same way. `days_left()` can serve both.
  - Three test files replace things inside `lannoc_tls`: `test_cert_info`, `test_rules_probes_jobs_portal_tls` and `test_noc_portal_i18n_tls_routes`. The clock in the first one moves with the certificates.
  - `serve_map.py` imports `DEFAULT_HTTPS_PORT` and `run_tls_preflight` without using them.

<a id="read-lannoc_routerpy"></a>
#### Read: `lannoc_router.py`

Read from the first line to the last on 2026-12-24, with the gates in front of it in `serve_map.py`. The audit had already tested both, see *Router and gates* above. **Noticed while reading: nothing here is proven by a test or changed yet.**

**What it is now**: 277 lines. It finds the feature that owns a request, checks the module switch, and gives the feature one object to read the request and answer with. 174 features declare 961 routes for it.

**Fix first**: nothing. No security problem was found in the file itself.

**Also noticed**

- *Module switches close almost nothing*: 433 routes name one of 15 switches, but only `dns_zones` is enforced, with 11 routes. For the other 14, turning a module off hides it on the page while its API still answers. That was a choice, because cards that stay on screen would fail. It needs finishing switch by switch. *(Step 7 audit: ✅ fixed — `ENFORCED_MODULE_SWITCHES` in `serve_map.py` enforces all module switches.)*
- *The plan says more than the router does*: *The router contract* above says that it checks the permission, and shows a fifth field for it. It never did. The permissions are in lists in `serve_map.py`, apart from the routes, so a new route that is not added to them, and doesn't check the role itself, gets only the sign-in check. *(Step 7 audit: no longer true — `Route.perm` and `Router.permission_for()` are enforced in `serve_map.py` alongside legacy lists.)*
- *Errors*:
  - Errors of files and network still reach the caller in the system's own words, sometimes with a path on the server. *(Step 7 audit: ✅ fixed for standard OS paths via `lannoc_router.py` path scrubbing.)*
  - When a feature fails after it has begun to answer, a second answer is sent into the first. *(Step 7 audit: ✅ fixed — router checks `req._sent`.)*
  - A failure of the server counts as a mistake of the caller (400) for POST, but as 500 for GET. *(Step 7 audit: still open in `lannoc_router.py:305-307`.)*
- *Body*: a list or a text where an object is expected is taken as empty, without an error.
- *Past the router*: 29 modules reach through `req.http` to the server's own handler, in 49 places. Most want the address of the caller, the body or the admin check. `body()` and `is_admin()` already do two of them; the address needs a small helper.
- *Services*:
  - A misspelled name gives nothing instead of an error, and fails later somewhere else. All 55 names in use today exist.
  - Two do the same under two names: `apply_settings` and `update_and_apply_settings`.
- *Step-up* ✅: `require_step_up()` and `check_step_up()` read the token in one place now.

**On the roadmap**: the module switches, the permissions next to the routes, and the errors ([ROADMAP.md](ROADMAP.md)). The other points are tidying inside the program and stay here.

**Split: no.** It is short, does one thing, and everything goes through it.

- *Order*, when it is worked on:
  1. Correct *The router contract* in this plan, or build it: the permission next to each route, and a test that every POST route has one.
  2. The error answers.
  3. The address helper, then the 29 modules.
  4. The switches, one at a time, each with its cards.
- *Watch out*: a mistake here reaches every feature. Run all the tests, not only `test_router`.

**After the audit: the API reference page in the manual.** ✅ [Done](manual/api-reference.md). Every `/api/...` route with its method, what it does, who may call it and its module, generated from the `ROUTES` tables, with a test that fails when the page is out of date.

**Also for the manual: how the language rule of the AI works.** ✅ (Asked for by Jonne.) [flow-schedules-and-ai-build.md](manual/flow-schedules-and-ai-build.md) already says which language an answer is in. Added:

- [x] The rule is put together by the program from *AI Response Language* and sent along with every question. It is not in the text under *Role and rules for the AI*, so it stays when that text is changed.
- [x] On *Auto*, everybody gets answers in the language they have the page in.
- [x] Do not write another language into the role text: the two rules would then contradict each other. Wishes such as "keep technical terms in English" are fine.
- [x] The list of features there is short: script help and terminal summaries follow the rule too. NetBrain does not.

### Before Step 5 — Three points left open by the audit
**Done.** They had to be done before the UI is split. (Asked for by Jonne.)

- [x] Automation: *Wait Until Service Recovers* (`logic_rmm_wait`) looked once and did not wait. **Fixed** on 2026-12-25
  - The endpoint itself looks every 3 seconds until the service runs or the time is over, and says when there is no such service.
  - Without Remote Exec it goes by the check-ins. They name only services that failed, so a wrong name is not noticed there.
  - The script was run on Windows and Linux.
- [x] `updates_scanned_at` was not the time of the last scan. **Fixed** on 2026-12-25
  - Older agents kept the date of their first scan, newer ones showed the last check-in.
  - The Rust agent now says how old its scan is. An older scan no longer replaces the list of a newer one.
  - An agent that is not updated yet still shows the last check-in.
- [x] `check_tenant_access()` was only called by tests: the co-managed scopes limited nobody. The tab is removed (split batch 11).

### Step 5 — Split the UI

Measured on 2026-12-25:

- The page is 67 files of its own with about 69,900 lines (3.9 MB), without the language packs and the libraries. All of it is loaded when the page opens.
- A UI file should have at most 600 lines ([MODULE-LAYOUT.md](MODULE-LAYOUT.md)). 21 script files have more, and `network-map.html` has 5,100 lines of script and 930 lines of styles inside it.
- `renderRmmTabView()` in `lannoc-rmm-console.js` is one function of about 3,500 lines. It draws the endpoint list, an endpoint's page and all its tabs.

#### Rules for the UI split

- *Names*
  - A new file takes the name of its Python module where there is one: `lannoc_cable_book.py` and `lannoc-cable-book.js`, in the same folder.
  - Names on `window`, such as `LanMapV26`, stay until nothing uses them any more.
  - No element ID, translation key or saved browser setting is renamed.
- *What files share*
  - Helpers come from `LanMapCore`. A file gets no copy of its own.
  - Two features that share a variable today get one small file that keeps it, not a new name on `window` for each variable.
- *Load order*: the new `<script>` tags stand where the old file stood, helpers first.
- *Order of work*: read, fix what is broken in a commit of its own, then move without any change. The same as for the Python modules.
- *After each batch*
  - The page inventory (batch 0) shows no difference, and every moved function has the same text as before.
  - In the browser: open every card and window that moved, in English and Finnish, in a dark and a light theme, with an empty console.
  - Once more with the feature's module switched off, and as a user who may only read.

#### The batches

The small ones come first. The two files that everything depends on come last. The line counts are those of 2026-12-25.

| Batch | From | Lines | Becomes |
| ---: | --- | ---: | --- |
| 0 ✅ | (new) | | **Safety net**: `tests/test_page_inventory.py`, `page_inventory.py` and `js_names.py` |
| 1 ✅ | `map/lannoc-infra.js` | 310 of 6,938 | **Pilot**: the help (?), `core/lannoc-help.js` |
| 2 ✅ | `map/lannoc-infra.js` | 2,000 | Rack designer, services list, containers and Kubernetes, Nokia, network tests (iperf3, mesh ping), expiry calendar, scheduled Wake-on-LAN, pinch zoom, service worker |
| 3 ✅ | `map/lannoc-infra.js` | 3,180 | One file per card: VPN, VLAN audit, NetFlow, ZFS, firewalls, cloud accounts, LLDP, status page, configuration changes, port matrix, watchdogs, cable book, shutdown order, rack sensors, internet contract, cloud backup, probes, NetBrain |
| 4 ✅ | `map/lannoc-infra.js` | 1,627 | What is left: updates, AI settings and Copilot, notes on the map, print binder, dashboard profiles, QR codes, what the map shows. The file is gone |
| 5 ✅ | `automation/lannoc-insights.js` | 2,731 | Health score, DNS blockers, incidents, hover boxes of the map, advisor, subnet planner, self-healing, Wi-Fi radar and presence, post-mortems, CMDB, sounds, AI reports. The file is gone |
| 6 ✅ | `security/lannoc-security.js` | 2,618 | Single sign-on, VPN, Git backup, quick actions, time travel, wallboard, map tools, heat map, failure simulation, drift, canary ports, linked servers, cameras, IPv6, ping matrix, PoE. The file is gone |
| 7 ✅ | `automation/lannoc-automation.js` | 3,836 | Flow builder, power cost, SSH keys and console, Wake-on-LAN, saved secrets, mobile push, JSM Assets, workspaces, 3D view, war room, remote sites, plug-ins. The file is gone |
| 8 ✅ | `map/lannoc-live.js`, `map/lannoc-pro.js` | 6,633 | HUD and badges, device history and statistics, reports, backups, MAC lookup; PIN window, IPAM, WAN latency, diagnostics, export, and the settings of single integrations. Both files are gone |
| 9 ✅ | `automation/lannoc-noc-plus.js`, `core/lannoc-shell.js`, `core/lannoc-business.js` | 4,155 | Command palette and one file per tab of the NOC window; tools view, print studio, search, MSP dashboard; sign-in and administration of Business Mode. All three files are gone |
| 10 ✅ | `iot/lannoc-media.js`, `map/lannoc-viz.js` | 4,727 | Device photos, undo, multi-select, floor plans, bookmarks, automatic layout; links, device symbols, minimap, wallboard mode. Both files are gone |
| 11 ✅ | `rmm/lannoc-msp.js`, `lannoc-rmm-extensions.js`, `lannoc-rmm-fleet-ops.js`, `lannoc-rmm-msp-hub.js`, `lannoc-rmm-enterprise.js` | 4,824 | Branding, tickets, IT Glue, step-up, MDM, warranty; card visibility, DNSBL, Deep Control, private CA, app updates, packet capture; one file per tab of the MSP windows. All five files are gone |
| 12 ✅ | `rmm/lannoc-rmm-console.js` | 1,950 of 8,356 | What is not RMM: map filters, floor selector, inspector, several internet lines, campus view, HTTPS card, language editor and map bundle |
| 13 ✅ | `rmm/lannoc-rmm-console.js` | 2,550 | Confirmation (step-up), file manager, web terminal, Remote Desktop, process list. **Security review** |
| 14 ✅ | `rmm/lannoc-rmm-console.js` | 4,435 | The long function, cut up first inside the file; then endpoint list, bulk actions, and one file per tab of an endpoint. The file is gone |
| 15 ✅ | `network-map.html` | 5,100 | Its script, now 31 files: map data and saving, device table, inspector, settings, IPAM and network settings, export. The page keeps the HTML. **Security review** of signing in and saving |
| 16 ✅ | `network-map.html`, `lannoc-extras.css` | 3,060 | The styles, now 17 files: the themes, the basic ones, and one file per area. `lannoc-extras.css` is gone, and the page has no styles of its own |
| 17 ✅ | `mobile.html` | 727 | The phone page: signing in and requests, overview, devices with the subnet calculator, endpoints, tickets and alerts. The page keeps the HTML. **Security review** of signing in |

- *Stay as they are*, a bit long but one feature each: `lannoc-i18n.js` (1,225), `lannoc-merge.js` (946), `lannoc-flyby.js` (930), `lannoc-dirigera.js` (802), `lannoc-onboarding.js` (783), `lannoc-term.js` (682).
- The names in the last column are features. Which file each gets is written down when its batch is read.

#### Batch 0: the safety net (done)

- *The test* `tests/test_page_inventory.py` fails when
  - one of the 4,060 element IDs, server addresses, `window` names, saved settings and events of the page is gone;
  - a script uses a name that nothing declares there (`tests/js_names.py`), the usual fault after a move;
  - a file calls something on `window` that no other file has. Eight such calls were there already. They are harmless, stand in the test as known, and go when their file is split.
- *The comparison* `py -3 tests/page_inventory.py --against <commit>` lists what a move lost or added: names, translation keys, lines and functions.
- After removing something on purpose, and before each batch: `py -3 tests/page_inventory.py --update`.

#### Batch 1: the help (?) (done)

- *Moved* to `core/lannoc-help.js` (325 lines), loaded right after the shared helpers. No function changed.
- *The link* to *Map GUI Overlays* in the help of the map is now added by the file that has that window, with `LanMapHelp.registerLink()`.
- *Fixed first*, in a commit of its own
  - The topic of the private CA never opened with a click.
  - Esc did nothing once after the help was opened twice.
  - Two finds of the new test: the device list of the quick console was empty in Business Mode, and errors of the Operations Suite were not translated.
- *Checked in the browser*: every view, sub-tab and Settings category, the search, the links, wallboard and read-only view, English and Finnish, dark and light.
- *Still in one table*: the topics of the features. Each moves to its feature when that feature gets its file.

#### Batch 2: rack, containers, services, Nokia, tests, expiry (done)

- *Moved*: the first section of `lannoc-infra.js`, to 12 files. 4,624 lines are left there.
  - `core/lannoc-cards.js` (104): the styles of the cards, and `addStatsCard()`, which puts a card on the page
  - `core/lannoc-pwa.js` (19): the service worker
  - `map/lannoc-map-touch.js` (44): pinch zoom
  - `map/lannoc-rack-designer.js` (553), with `lannoc-rack-tabs.js` and `lannoc-rack-guide.js`, because one file would have had more than 600 lines
  - `integrations/lannoc-containers.js` (276): Docker, Kubernetes and TrueNAS apps
  - `automation/lannoc-wake-schedules.js` (120)
  - `map/lannoc-network-tests.js` (81): iPerf3 and mesh ping, one card
  - `map/lannoc-expiry-calendar.js` (52)
  - `integrations/lannoc-nokia.js` (369): the settings card and the services window
  - `map/lannoc-services.js` (413)
- *Changed in the move*: only what holds the parts together
  - Each file adds its own cards, and draws them again on a language change by itself. `LanMapV24` is gone.
  - The shared helpers replace the copies of `t`, `esc` and the sign-in header. `trMsg` moved to `lannoc-core.js`.
- *Fixed first*, in a commit of its own
  - A card that could not load its data looked empty, and *Save* then replaced the saved racks, wake groups, container addresses or Nokia address.
  - Rack designer: the first change after *Save* was lost. A smaller rack height moved devices. Unknown devices showed as offline.
  - Nokia: every save switched the certificate check off, and there was no switch for it.
  - Services: only 30 pods per node, a jumping cursor in the search, silence when a scan was refused.
  - Refused requests of iPerf3, mesh ping, the expiry calendar and the Nokia window looked like empty results.
- *Checked in the browser*: every card and window, English and Finnish, dark and light, signed out and signed in. Pinch zoom needs a phone and was not tried.
- *Left open*: the price of electricity is always in euros; the result of the TCP test is not shown when iperf3 is missing; deleting a wake group leaves its schedule.

#### Batch 3: network, cloud and monitoring cards (done)

- *Moved*: 32 files with one card or one topic each. 1,627 lines are left in `lannoc-infra.js`.
  - Internet: `automation/lannoc-isp-uptime.js` (128, uptime and contract), `automation/lannoc-isp-evidence.js` (123, evidence for the provider), `map/lannoc-public-ip.js` (58, public address), `automation/lannoc-speedtest-strip.js` (37, last speed test under the latency chart)
  - Traffic and network: `map/lannoc-netflow.js` (154, top talkers and traffic matrix), `map/lannoc-ping-matrix.js` (61, ping matrix), `map/lannoc-change-feed.js` (91, change feed), `map/lannoc-ipam-bar.js` (93, bar of the IPAM page), `map/lannoc-neighbour-links.js` (91, LLDP / CDP), `map/lannoc-routing-tunnels.js` (54, BGP, OSPF and tunnels), `map/lannoc-proxy-routes.js` (119, reverse proxies)
  - Security: `security/lannoc-vlan-audit.js` (104, VLANs and open ports), `security/lannoc-port-baseline.js` (72, port changes), `security/lannoc-firewall-matrix.js` (99, notes about rules between VLANs)
  - Rack and cables: `map/lannoc-port-matrix.js` (107, table of cables with QR labels), `map/lannoc-cable-book.js` (92, cable book), `map/lannoc-rack-env.js` (99, sensors)
  - Devices and services: `integrations/lannoc-vpn-peers.js` (85, WireGuard and Tailscale), `integrations/lannoc-truenas-pools.js` (99, ZFS pools), `integrations/lannoc-k8s-node-pods.js` (59, pods in the device panel), `integrations/lannoc-cloud-accounts.js` (184, AWS and Cloudflare), `integrations/lannoc-router-firewalls.js` (170, OpenWrt, OPNsense, pfSense, VyOS), `integrations/lannoc-cloud-backup.js` (191, backups to TrueNAS and Google Drive), `integrations/lannoc-probe-hub.js` (176, remote probes), `integrations/lannoc-netbrain.js` (95, NetBrain)
  - Automation: `automation/lannoc-power-cycle.js` (137, smart plugs), `automation/lannoc-site-agents.js` (69, script for other sites), `automation/lannoc-alert-routing.js` (124, alert routing), `automation/lannoc-config-changes.js` (87, configuration changes), `automation/lannoc-watchdogs.js` (96, watchdogs), `automation/lannoc-shutdown-seq.js` (122, shutdown order), `map/lannoc-status-page-settings.js` (139, status page and Uptime Kuma)
- *Changed in the move*: only what holds the parts together
  - Each file loads and draws its own card, also after a language change or a sign-in. `LanMapV38` and `LanMapV52` are gone.
  - The shared helpers replace six copies of the request, sign-in and escape functions. `loadCard`, `onClick`, `fetchOk`, `askDelete` and `ensureCardVisibility` are in `core/lannoc-cards.js`, `fmtBytes` in `core/lannoc-core.js`.
- *Fixed first*, in a commit of its own
  - Seven cards showed empty fields when their settings could not be read, and *Save* then stored the empty fields: VPN, both internet cards, cloud accounts, firewalls, alert routing, status page.
  - One failed request hid up to three other cards.
  - Refused requests looked like empty tables: port matrix, ping matrix, change feed, NetFlow, sensors, IPAM bar, tunnels.
  - Proxy routes, watchdogs, rules, cable entries, shutdown sequences and sensors were deleted without a question.
  - The filter of the port matrix lost the cursor; the form of the shutdown sequences was emptied every two seconds while one ran.
  - A proxy route added by hand was always marked as HTTPS.
  - The notes of a device took over the version of the map even when somebody else had saved in between.
  - Untranslated errors of Uptime Kuma, firewalls, NetFlow and the empty forms.
- *Checked in the browser*: every card, English and Finnish, dark and light, signed out and signed in, and with failing requests. Not tried with real devices.
- *Left open*: the page with the device stickers is in English and stops at 48 devices. Fixed in batch 4.

#### Batch 4: the rest of the file (done)

- *Moved*: 10 files with one topic each. `lannoc-infra.js` is gone.
  - Map: `map/lannoc-map-notes.js` (131), `map/lannoc-map-overlays.js` (160, what lies over the map), `map/lannoc-device-runbook.js` (142, notes and label of a device)
  - Printing: `map/lannoc-printable-binder.js` (77, with the Ansible inventory), `map/lannoc-asset-stickers.js` (21), `core/lannoc-qr-code.js` (175, draws the QR codes)
  - AI: `core/lannoc-ai-chat.js` (103, the window), `core/lannoc-ai-settings.js` (214)
  - Other: `core/lannoc-dashboard-profiles.js` (234), `core/lannoc-self-update.js` (207)
- *Changed in the move*: only what holds the parts together
  - Each file draws its own part again on a language change. `LanMapV25`, `V29`, `V33`, `V39`, `V45` and `V54` are gone.
  - Other files use `LanMapCore.qrSvg()`, `LanMapNotes`, `LanMapBinder`, `LanMapStickers` and `LanMapCopilot`.
- *Fixed first*, in a commit of its own
  - The QR code of a sticker opened the map, not the device. The sticker page was in English and stopped at 48 devices.
  - After an update the page was loaded again while Z9 was still starting.
  - *Save* could store an empty list of profiles or an empty webhook address when the settings had not been loaded.
  - The binder was in English and left out a rack that could not be read. The Ansible inventory did not download when a sign-in was needed.
  - A second question in the AI window, sent before the answer, mixed up the conversation.
  - A second, older update check with its own pill and card is removed.
- *Checked in the browser*: every part, English and Finnish, signed out and signed in, and with failing requests. The restart after a real update was not tried.

#### Batch 5: `lannoc-insights.js` (done)

- *Moved*: 25 files with one topic each, 47 to 305 lines. `lannoc-insights.js` is gone.
  - Map: `map/lannoc-health-score.js` (96), `lannoc-device-history.js` (79), `lannoc-map-hover.js` (305, heat lines and hover boxes), `lannoc-map-query.js` (59), `lannoc-import-match.js` (50), `lannoc-backup-retention.js` (55), `lannoc-asset-register.js` (113)
  - Network: `map/lannoc-subnet-planner.js` (66), `lannoc-split-dns.js` (63), `lannoc-power-outage.js` (50)
  - Automation: `automation/lannoc-incident-log.js` (254), `lannoc-health-advisor.js` (112), `lannoc-self-healing.js` (126), `lannoc-postmortems.js` (73), `lannoc-ai-reports.js` (194)
  - Home: `iot/lannoc-wifi-radar.js` (79), `lannoc-presence.js` (70), `lannoc-spot-price.js` (74)
  - Services: `integrations/lannoc-dns-blockers.js` (235), `lannoc-cmdb.js` (218)
  - RMM: `rmm/lannoc-maintenance.js` (102), `lannoc-rmm-map-links.js` (71)
  - Other: `core/lannoc-settings-bundle.js` (84), `core/lannoc-audio-alerts.js` (160), `security/lannoc-crypto-audit.js` (47)
- *Changed in the move*: only what holds the parts together
  - Each file draws its own part again on a language change. `LanMapV26`, `V28`, `V40`, `V49` and `V51` are gone.
  - Other files use `LanMapHover`, `LanMapInspectorRmm`, `LanMapHealthAdvisor`, `LanMapPowerOutage`, `LanMapDnsBlockers`, `LanMapAudio`, `LanMapImportMatch` and `LanMapMapQuery`.
  - New shared helpers in `core/lannoc-cards.js`: `statsCard()` and `say()`.
- *Fixed first*, in a commit of its own
  - Results, reports and typed text were lost with every click on a tab. Notes of one incident were lost when another one was saved.
  - *Save* could store empty values for the DNS blocker, sounds, AI options, CMDB and number of backups when they had not been loaded.
  - The health advisor showed the grade A+ when nothing could be loaded. Five other cards looked empty.
  - The number of backups to keep was missing from the page.
  - Incidents after the 12th, networks after the 32nd and all but the first problem of the encryption audit were left out without a word.
  - Reports and lists did not download when a sign-in was needed.
- *Checked in the browser*: every card and window, English and Finnish, dark and light, signed out and signed in, and with failing requests. Not tried: real DNS blockers, NetBox and Snipe-IT.
- *Also noticed*, for step 7
  - In English only: the results and refusals of self-healing rules, the problems the encryption audit names, the summary of the CMDB comparison, the text of post-mortems.
  - A self-healing rule is accepted for a device that is not on the map.
  - The prices of assets and electricity are always in euros.
  - Nothing on the page uses `/api/v25/update-check`.
  - An open page can show an alert that also arrives as a notification of the browser.

#### Batch 6: `lannoc-security.js` (done)

- *Moved*: 31 files with one topic each, 27 to 424 lines. `lannoc-security.js` is gone.
  - Core: `core/lannoc-sso.js` (127), `lannoc-external-lookups.js` (70), `lannoc-git-backup.js` (174), `lannoc-feature-links.js` (137)
  - Services: `integrations/lannoc-vpn-mesh.js` (141), `lannoc-docker-actions.js` (125), `lannoc-docker-ports.js` (47)
  - Automation: `automation/lannoc-digest-preview.js` (48), `lannoc-wan-speedtest.js` (73), `lannoc-incident-runbooks.js` (77)
  - Security: `security/lannoc-arp-guard.js` (47), `lannoc-net-intel.js` (54), `lannoc-config-drift.js` (86), `lannoc-canary-ports.js` (86), `lannoc-cve-radar.js` (46)
  - Map: `map/lannoc-wallboard.js` (424), `lannoc-map-tools.js` (55), `lannoc-time-travel.js` (81), `lannoc-path-trace.js` (44), `lannoc-discovery-inbox.js` (27), `lannoc-wifi-rings.js` (34), `lannoc-failover-simulation.js` (115), `lannoc-live-presence.js` (56), `lannoc-change-log.js` (59), `lannoc-linked-sites.js` (77), `lannoc-cameras.js` (66), `lannoc-disk-health.js` (67), `lannoc-blame-meter.js` (37), `lannoc-ipv6-view.js` (62), `lannoc-ping-targets.js` (66), `lannoc-poe-planner.js` (75)
- *Changed in the move*: only what holds the parts together
  - Each file draws its own part again after a sign-in and on a language change. `LanMapV35`, `V42`, `V44` and `V46` are gone.
  - Other files use `LanMapSso`, `LanMapTimeTravel`, `LanMapPathTrace`, `LanMapInbox`, `LanMapWifiRings`, `LanMapWallboard` and `LanMapFailoverSim`.
  - New shared helpers in `core/lannoc-cards.js`: `drawCard()`, `moreRows()`, `cardFail()`, `cardError()`, `loadingCard()`, `loadSettings()`, `secretGone()` and `openModal()`.
- *Fixed first*, in a commit of its own
  - Typed text was lost with every click on a tab.
  - *Save* could store empty values for single sign-on, VPN mesh, Git backup and Proxmox when they had not been loaded.
  - The whole page reloaded when somebody else saved the map.
  - Eight kinds of entries were deleted at the first click, without a question.
  - One failed request left out six settings cards. The Docker port card stayed on *Loading* for ever.
  - The public address and the blocklists were looked up at every visit to *Stats*. The answer is now kept for 10 minutes.
  - *Copy Kiosk URL* said it had worked when nothing was copied. The first site was skipped when sites change by themselves.
  - The Wi-Fi rings were drawn around laptops.
  - The links under the titles of 12 cards never showed, and eight lists were cut without a word.
- *Fixed after the move*: the wallboard raised an error when the browser refused full screen.
- *Checked in the browser*: every card and window, English and Finnish, signed out and signed in, with failing requests and with parts switched off. Not tried: a real sign-in service, VPN mesh, Git server, Docker, Proxmox and cameras.
- *Also noticed*, for step 7
  - The warning that the IPv6 prefix has changed can't be dismissed.
  - A VLAN typed without a subnet on the IPv6 card is ignored without a word.
  - The wallboard recognises some empty cards only in English and Finnish.
  - In English only: the last error of a linked server, and the errors in the history of speed tests.
  - The clock of the wallboard follows the language of the browser, not that of Z9.
  - Nothing on the page uses `/api/v42/incidents/add` and `/api/v42/incidents/resolve`.

#### Batch 7: `lannoc-automation.js` (done)

- *Moved*: 28 files with one topic each, 34 to 539 lines. `lannoc-automation.js` is gone.
  - Automation: `automation/lannoc-automation-tab.js` (185), `lannoc-flow-blocks.js` (321), `lannoc-flow-builder.js` (539), `lannoc-flow-ai-window.js` (78), `lannoc-flow-scheduler.js` (109), `lannoc-flow-webhooks.js` (142), `lannoc-ssh-keys.js` (94), `lannoc-remote-console.js` (119), `lannoc-wake-on-lan.js` (113), `lannoc-backup-audit.js` (51), `lannoc-recovery-drill.js` (43), `lannoc-replacement-forecast.js` (43), `lannoc-page-alerts.js` (134), `lannoc-warroom.js` (189)
  - Map: `map/lannoc-power-cost.js` (126), `lannoc-risers.js` (138), `lannoc-room-view.js` (202), `lannoc-status-page-devices.js` (114)
  - Core: `core/lannoc-page-feedback.js` (82), `lannoc-stats-filter.js` (91), `lannoc-version-badge.js` (34), `lannoc-secret-refs.js` (92), `lannoc-client-networks.js` (119), `lannoc-plugins.js` (277)
  - Services: `integrations/lannoc-jsm-assets.js` (136), `lannoc-remote-edge.js` (161)
  - Security: `security/lannoc-quarantine-list.js` (57), `lannoc-syslog-rules.js` (72)
- *Changed in the move*: only what holds the parts together
  - Each page of the *Automation* tab adds itself to `LanMapAutomationTab`, which holds the data that they share.
  - Each file draws its own part again after a sign-in and on a language change. `LanMapV41`, `V43`, `V50` and `V53` are gone.
  - Other files use `LanMapFlowBuilder`, `LanMapRisers`, `LanMapRoomView` and `LanMapPlugins`.
  - Removed: a report card that was always replaced by the one in `lannoc-msp.js`, and an empty settings search.
- *Fixed first*, in a commit of its own
  - Changes to a flow were lost at every click on the tab, and saving one flow dropped the changes in the others.
  - The word `false` in the *negate* field turned a condition around.
  - *Save* stored empty or default values for power costs, the scheduler, JSM Assets and the status page when they had not been loaded.
  - A boot sequence could hold only one device.
  - Floor links, quarantine entries, war room notes, extra power devices and remote edge peers were deleted at the first click. A webhook secret was replaced without a question.
  - Refresh and copy buttons claimed success when nothing had worked, and lost their icon.
  - The war room showed *STANDBY* after a failed request, its icons never showed, and its text on the map could not be read in light themes.
  - Flows, console scripts and JSM changes could be sent twice.
  - Typed text was lost in 15 cards, pages and windows.
  - The first browser alert ever was never shown.
  - Plug-ins and remote edge said that there was nothing when the request had failed.
- *Checked in the browser*: every card, page and window with synthetic data, English and Finnish, with failing requests. Not tried: a real SSH device, JSM Assets, Vault, Bitwarden, 1Password, and Wake-on-LAN.
- *Also noticed*, for step 7
  - The power cost card counts in euros only.
  - A single step of a boot sequence can't be removed or moved. The whole sequence has to be deleted.
  - The JSM Assets card stays on its error until ↻ is pressed or the page is loaded again.

#### Batch 8: `lannoc-live.js` and `lannoc-pro.js` (done)

- *Moved*: 52 files with one topic each, 21 to 527 lines. Both old files are gone.
  - Map: `map/lannoc-baseline-diff.js` (67), `lannoc-cable-labels.js` (32), `lannoc-card-badges.js` (260), `lannoc-device-diagnostics.js` (231), `lannoc-device-docker.js` (89), `lannoc-device-events.js` (101), `lannoc-device-flags.js` (171), `lannoc-device-panel.js` (21), `lannoc-device-readings.js` (132), `lannoc-device-ups.js` (53), `lannoc-dhcp-forwards.js` (69), `lannoc-health-report.js` (32), `lannoc-host-metrics.js` (224), `lannoc-host-stats.js` (69), `lannoc-ipam.js` (470), `lannoc-jump-to-device.js` (37), `lannoc-live-feed.js` (322), `lannoc-live-hud.js` (145), `lannoc-lldp-discover.js` (33), `lannoc-mac-lookup.js` (379), `lannoc-service-check.js` (204), `lannoc-signal-trend.js` (81), `lannoc-ssdp-scan.js` (22), `lannoc-stats-view.js` (59), `lannoc-traffic-charts.js` (305), `lannoc-uptime-cards.js` (64), `lannoc-wan-latency.js` (200)
  - Core: `core/lannoc-api-key.js` (59), `lannoc-card-order.js` (244), `lannoc-format.js` (47), `lannoc-inventory-export.js` (252), `lannoc-map-backups.js` (212), `lannoc-offsite-backup.js` (130), `lannoc-report-mail.js` (140), `lannoc-sync-menu.js` (21), `lannoc-ui-preferences.js` (62), `lannoc-view-lock.js` (527)
  - Automation: `automation/lannoc-alert-history.js` (71), `lannoc-alert-settings.js` (145), `lannoc-isp-speed-card.js` (53), `lannoc-speedtest-tracker.js` (49)
  - Services: `integrations/lannoc-aruba-central.js` (41), `lannoc-domain-certs.js` (103), `lannoc-host-connections.js` (188), `lannoc-ilo.js` (44), `lannoc-integration-card.js` (71), `lannoc-nebula.js` (45), `lannoc-sagemcom-sync.js` (24), `lannoc-snmp-settings.js` (134), `lannoc-vpn-inventory.js` (75)
  - Smart home: `iot/lannoc-homey.js` (62), `lannoc-plug-meter.js` (45)
- *Changed in the move*: only what holds the parts together
  - The page sends an event when it is ready (`lanmap:ready`) and when a tab opens (`lanmap:tab`). Each feature loads its own data then.
  - A feature adds its box to the side panel of a device with `LanMapDevicePanel.add()`, and its card on *Stats* with `LanMapStatsView.onDraw()`. Kubernetes and Ansible do the same now.
  - `core/lannoc-settings-form.js` shows the loaded settings to every card, also after a language change.
  - `LanMapLive` and `LanMapPro` are gone. Other files use `LanMapViewLock`, `LanMapJump`, `LanMapLiveFeed`, `LanMapUiPreferences` and `LanMapIpam`.
  - Removed: a form for DNS records and an app launcher that nothing on the page opened.
- *Fixed first*, in commits of their own
  - Text typed in Settings was lost whenever the settings were loaded again: by a retry, by saving another card, by a sign-in or by a language change.
  - *Save* could store empty or default values when the settings had not been loaded. Saving PrusaLink, TrueNAS, Windows or the internet monitor also saved what was half typed in the others.
  - The cards on *Stats* were drawn again at every live reading, so clicks and the focus were lost.
  - Watched domains and certificates were deleted at the first click. Saved passwords and keys were removed, and a pinned baseline was replaced, without a question.
  - A failed request looked like an empty list. VPN sync said *0 peers found*.
  - Uptime without any history was shown as 100 %.
  - A report could be sent twice, and secret fields kept their text after saving.
  - Some values from device answers were put into the page unescaped.
  - One failed request for the sign-in state made the page look unlocked.
  - The CSV export did not guard against formulas, and the reports showed a made-up network address.
  - In read-only mode some changes could still be saved.
  - A diagnostics result could land in the panel of another device.
  - Many labels stayed in English.
  - A click in *IPAM* opened the map on the device, but the map zoomed back out at once.
- *Safety net*: `js_names.py` now also finds a bracket without its other half. The browser runs nothing of such a file, and no test noticed it.
- *Checked in the browser*: every tab, card, window and the side panel with synthetic data, English and Finnish, with failing requests, locking and unlocking. Not tried: a real router, iLO, Nebula, Aruba Central, Homey, Speedtest Tracker, SNMP, TrueNAS, Windows Server, UPS and Google Drive.
- *Also noticed*, for step 7
  - A language change still clears typed text in cards of other files, for example those of the NOC tools and Business Mode. *(Step 7 audit: ✅ fixed in Batch 9.)*
  - *Add* without a domain only shows *example.com* as a hint.

#### Batch 9: `lannoc-noc-plus.js`, `lannoc-shell.js` and `lannoc-business.js` (done)

- *Moved*: 39 files with one topic each, 25 to 323 lines. The three old files are gone.
  - Core: `core/lannoc-audit-bundles.js` (98), `lannoc-business-account.js` (193), `lannoc-business-database.js` (201), `lannoc-business-sessions.js` (64), `lannoc-business-users.js` (179), `lannoc-command-palette.js` (130), `lannoc-database-compare.js` (26), `lannoc-guest-links.js` (78), `lannoc-help-guides.js` (71), `lannoc-home-view.js` (58), `lannoc-search-all.js` (227), `lannoc-sign-in-gate.js` (166), `lannoc-text-overrides.js` (37), `lannoc-theme-editor.js` (157), `lannoc-tools-grid.js` (62), `lannoc-tools-tab.js` (61), `lannoc-tour.js` (95), `lannoc-two-factor.js` (101)
  - Map: `map/lannoc-cable-trace.js` (32), `lannoc-device-uptime.js` (37), `lannoc-dhcp-dns-check.js` (33), `lannoc-firmware-age.js` (25), `lannoc-guest-wifi.js` (323), `lannoc-latency.js` (45), `lannoc-print-studio.js` (110), `lannoc-saved-views.js` (102)
  - Services: `integrations/lannoc-proxmox-query.js` (34), `lannoc-snmp-bandwidth.js` (29), `lannoc-ups-probe.js` (66), `lannoc-vendor-apis.js` (89)
  - Security: `security/lannoc-port-scan.js` (127), `lannoc-rogue-mac.js` (43), `lannoc-syslog-traps.js` (44)
  - RMM and MSP: `rmm/lannoc-maintenance-windows.js` (95), `lannoc-msp-billing.js` (111), `lannoc-msp-dashboard.js` (188)
  - Automation: `automation/lannoc-config-backups.js` (147), `lannoc-noc-suite.js` (125), `lannoc-off-hours-power.js` (99)
- *Changed before the move*: only what holds the parts together
  - A page of the Tools tab adds itself with `LanMapToolsTab.addPage()`, and each page keeps its own box.
  - `LanMapV47` and `LanMapV61` are gone. Other files use `LanMapToolsTab`, `LanMapTour`, `LanMapSearchAll`, `LanMapMspDashboard` and `LanMapDatabaseCompare`.
  - `LanMapBusiness` only holds the account and the configuration. The cards of Business Mode listen to it with `onConfig()`.
- *Fixed first*, in commits of their own
  - Typed text was lost at every click on *Tools* or *Settings* and at a language change, a new 2FA secret too.
  - Settings that had not loaded were shown as defaults: *Save* could overwrite the guest Wi-Fi settings or switch Business Mode off.
  - Failed requests looked like empty lists or stayed on *Loading…*, and late answers landed in another tab.
  - *Init Schema & Migrate* and the readiness check ignored the chosen encryption.
  - The sign-in page stayed after unlocking in the PIN window, and never came when its first request failed.
  - Closing the window during a deep scan of all devices started all remaining scans at once.
  - Saving or deleting one vendor device rewrote the whole list.
  - Saved views and the kiosk never filtered the map, and own texts were never shown.
  - Many things were deleted at the first click; *Migrate*, *Rotate* and ending a sign-in did not ask.
  - Two tools in *Tools* led nowhere, and printed labels knew only 12 languages.
- *Checked in the browser* with synthetic data: every tab of the NOC window, all Tools pages, search, tour, MSP dashboard, billing, the three cards, Business Mode with the built-in SQLite, accounts, groups, 2FA and the sign-in page; English and Finnish, with failing requests. Not tried: a real SQL server, single sign-on, a real router or printer for guest Wi-Fi.
- *Also noticed*, for step 7
  - The guides under *Help & Setup Guides* are mostly in English.

#### Batch 10: `lannoc-media.js` and `lannoc-viz.js` (done)

- *Moved*: 18 files with one topic each, 110 to 469 lines, all in `modules/map/`. The two old files are gone.
  - Pictures and plans: `lannoc-map-images.js` (134), `lannoc-device-photo.js` (154), `lannoc-floorplan.js` (110), `lannoc-floorplan-card.js` (165), `lannoc-map-export.js` (122)
  - Editing: `lannoc-undo.js` (151), `lannoc-multi-select.js` (234), `lannoc-layout-shapes.js` (396), `lannoc-auto-layout.js` (117), `lannoc-patch-panel.js` (265)
  - Views: `lannoc-map-bookmarks.js` (141), `lannoc-map-look.js` (307), `lannoc-path-focus.js` (469), `lannoc-minimap.js` (234), `lannoc-wallboard-mode.js` (217), `lannoc-wallboard-views.js` (245)
  - Wi-Fi: `lannoc-wifi-coverage.js` (133), `lannoc-wifi-planner.js` (188)
- *Changed before the move*: only what holds the parts together
  - `LanMapMedia` and `LanMapViz` are gone. Each file has its own name, for example `LanMapUndo`, `LanMapFloorplan` or `LanMapPathFocus`.
  - The page sends `lanmap:map-loaded` when another map takes the place of the one shown. The files listen to it, so the page no longer calls each of them.
- *Fixed first*, in a commit of their own
  - Undo removed devices that the server had added, and could put the map of another client network on the page.
  - *Restore Layout* and *Default View* removed devices added since the layout, and a resized window undid own moves.
  - *Arrange Rooms* had the fixed rooms of one drawing in the code.
  - The floor plan card changed another plan than the one chosen.
  - Exports had no floor plan and no own icons.
  - A photo could go to an old copy of its device, and a server error put it inside the map.
  - Saved views were deleted at the first click, and rooms in other scripts shared one button.
  - The wallboard tour left its room filter behind.
  - The battery view read a field that no device has.
  - The Wi-Fi planner and the port panel ignored read-only mode and undo.
- *Checked in the browser* with synthetic data: layouts, resize, undo and redo, two client networks, plans per floor, uploads with a failing server, SVG and PNG, planner, port panel, colour views, outage simulation, saved views, wallboard, read-only mode; English and Finnish. Not tried: a touch screen, a wallboard left on for hours.
- *Also noticed*, for step 7
  - The messages of *Draw Wall* and *Calibrate Scale* are in English, and the distance is asked in a plain browser window.
  - The order of the wallboard views is saved on the server but never read back, so another browser starts with the default order.

#### Batch 11: MSP, RMM extensions and the RMM hubs (done)

- *Moved*: 45 files with one topic each, 32 to 205 lines. The five old files are gone (5,104 lines before, 4,306 now).
  - `core/`: `lannoc-branding.js` (164), `lannoc-tab-visibility.js` (89), `lannoc-report-library.js` (187), `lannoc-standby-server.js` (122), `lannoc-card-visibility.js` (167)
  - `integrations/`: `lannoc-helpdesk-tickets.js` (112), `lannoc-itglue.js` (72), `lannoc-checkmk.js` (69), `lannoc-mdm.js` (75), `lannoc-m365-edr.js` (57)
  - `security/`: `lannoc-step-up-settings.js` (99), `lannoc-port-exposure.js` (76), `lannoc-dnsbl.js` (131), `lannoc-net-intel-audit.js` (68), `lannoc-private-ca.js` (104), `lannoc-tls-radar.js` (87)
  - `automation/` and `map/`: `lannoc-mobile-push.js` (48), `lannoc-wan-trace.js` (145), `lannoc-wan-speedtest-tab.js` (104), `lannoc-ipam-tools.js` (68)
  - `rmm/`, the *Enterprise Ops* window: `lannoc-ops-window.js` (87), `lannoc-runbook-wiki.js` (78), `lannoc-ticket-desk.js` (71), `lannoc-config-rules.js` (82), `lannoc-status-pages.js` (76)
  - `rmm/`, the *Deep Control* window: `lannoc-deep-control.js` (205), `lannoc-remote-config.js` (70), `lannoc-usb-guard.js` (77), `lannoc-filevault.js` (38), `lannoc-app-store.js` (102)
  - `rmm/`, the two hubs: `lannoc-rmm-hubs.js` (61), `lannoc-fleet-maintenance.js` (141), `lannoc-patch-rings.js` (78), `lannoc-container-fleet.js` (99), `lannoc-policy-folders.js` (101), `lannoc-psa-billing.js` (92), `lannoc-customer-portals.js` (119), `lannoc-custom-fields.js` (90)
  - `rmm/`, the scorecard card: `lannoc-fleet-scorecard.js` (85), `lannoc-update-rules.js` (74), `lannoc-comstore.js` (152)
  - `rmm/`, on their own: `lannoc-hardware-warranty.js` (94), `lannoc-remote-desktop-webrtc.js` (32), `lannoc-app-patching.js` (76), `lannoc-log-tailer.js` (82)
- *Changed before the move*: only what holds the parts together
  - The windows, the hubs and the scorecard card know no features. Each feature adds its own tab with `addTab()`.
  - `LanMapV48`, `LanMapV57`, `LanMapV59`, `LanMapV60`, `LanMapV62`, `LanNocOps25` and `LanNocMspHub` are gone. The new names say what they are, for example `LanMapOpsWindow`, `LanMapDeepControl` and `LanNocRmmHubs`.
- *Fixed first*, in a commit of their own
  - Settings that failed to load looked empty, and *Save* stored that.
  - Typed text was lost whenever a card, window or hub was drawn again.
  - Passphrases of the private CA were shown while typing.
  - Hiding tabs by RMM role never worked.
  - An invoice could go to the first customer in the list.
  - Policy folders could not be edited, and saved custom fields could not be read.
  - Deletes at the first click, lists cut without a word, failed requests shown as empty lists, and English texts.
- *Checked in the browser* with synthetic endpoints and customers: every tab of both hubs, both windows and the scorecard, saving, editing and deleting in the hubs, all settings cards; Finnish and English. Not tried: real endpoints, helpdesks, IT Glue, Checkmk, Intune, a second server, a packet capture.
- *Also noticed*, for step 7
  - A custom field can't be deleted.
  - Patch rings, Microsoft 365 and antivirus consoles are only saved. Nothing uses them yet.
  - The names of the two update rules that Z9 creates itself are in English.

#### Batch 12: what is not RMM in the RMM console (done)

- *Moved*: 9 files with one topic each, 48 to 297 lines. `lannoc-rmm-console.js` went from 8,403 lines to 6,815.
  - `map/`: `lannoc-map-filter.js` (233), `lannoc-floor-elevator.js` (128), `lannoc-campus-view.js` (195), `lannoc-replay-clip.js` (48)
  - `automation/`: `lannoc-internet-lines.js` (168), `lannoc-automation-slide.js` (97)
  - `integrations/`: `lannoc-active-integrations.js` (71)
  - `security/`: `lannoc-https-card.js` (297)
  - `core/`: `lannoc-language-editor.js` (167)
  - The card *Z9 agent* stays in the console until batch 14, because it belongs to the RMM.
- *Changed before the move*: only what holds the parts together
  - Each part draws itself when its tab opens, after signing in and when the language changes. The console no longer draws them.
  - `LanMapV55` holds only the file manager now. The wallboard uses `LanMapAutomationSlide`.
- *Fixed first*, in a commit of their own
  - *Replay clip*: could be switched on, but no report had it.
  - *Map filters*: laptops counted as infrastructure, VLAN 1 found 10, unmanaged switches could not be folded.
  - *Floor buttons*: three letters for every floor, and Finnish floors as basements.
  - *Campus*: invented floors and sites, unchecked lines shown as fine, missing links between buildings.
  - *Cards in Settings*: typed text was lost, and *Save* after a failed load could delete the internet lines.
  - *Automation Monitor*: flows that are off were listed, and most triggers were not.
  - *Packet captures*: the *Files* button did nothing.
  - English texts, also the refusals of the certificate import.
- *Checked in the browser* with a synthetic map, internet lines and flows: all nine parts, saving and loading again, failed requests; Finnish and English. Not tried: a real certificate from Let's Encrypt, a second internet line, a long run on a wallboard.
- *Also noticed*, for step 7
  - On Windows, the name of a network interface as the source of an internet line is ignored without a word. Only its IP address works there.
  - The texts in the picture of the replay clip are in English.

#### Batch 13: confirmation, files, terminal and Remote Desktop (done)

- *Moved*: 15 files with one topic each, 47 to 435 lines. `lannoc-rmm-console.js` went from 6,815 lines to 4,435.
  - `security/`: `lannoc-step-up.js` (152)
  - `rmm/`: `lannoc-tech-companion.js` (47), `lannoc-file-manager.js` (435), `lannoc-web-terminal.js` (204), `lannoc-process-panel.js` (163)
  - `rmm/`, Remote Desktop: `lannoc-remote-desktop.js` (232, the session) and one file per part: `-window.js` (124), `-input.js` (162), `-picture.js` (156), `-live-video.js` (95), `-screens.js` (113), `-chat.js` (97), `-file-drop.js` (69), `-headless-fix.js` (105), `-no-picture.js` (50)
- *Changed before the move*: only what holds the parts together
  - Remote Desktop was one function of 1,250 lines. Its parts now register in `LanMapRemoteDesktopParts`, and the session tells them about new data, a new connection and the end.
  - The terminal in its own window and the one in a tab of Remote Desktop are the same code.
  - `LanMapV55` is gone.
- *Fixed first*, in a commit of their own
  - *Remote Desktop left running*: closing the window while it was reconnecting left the new session open on the endpoint.
  - *Live sessions*: their WebSockets did not check which page opened them.
  - *Confirmation*: after 5 minutes, reconnecting and other steps failed instead of asking again. A phone approval that ran out ended without a word.
  - *Files*: copies went to the folder that was opened meanwhile, and downloads through the companion replaced files without asking.
  - *Tech Companion*: the install commands failed with Z9's own certificate, and a file could be lost when it could not be replaced.
  - *Picture*: full screen and 1:1 for live video, old picture after reconnecting, quality that dropped by itself, no live video over HTTP.
  - *Window*: ended when the mouse was released outside it. *Close* and *Reconnect* of *Fix Headless Display* did nothing.
  - *Chat*: a message that failed was lost, and times were in UTC.
- *Checked in the browser* with a synthetic endpoint, companion and WebRTC partner: confirmation, copying in both directions, terminal over WebSocket and HTTP, reconnecting, live video, screens, privacy, chat, dropped files, the guide for Macs; Finnish and English. Not tried: a session with a real endpoint.
- *Security review*: sessions check the signed-in user, the role and the customer, and again every 20 seconds. The confirmation belongs to one user, and wrong PINs are slowed down. Open: the companion has no password of its own, see the [roadmap](ROADMAP.md).

#### Batch 14: the RMM page (done)

- *Moved*: 27 files with one topic each, 24 to 354 lines. `lannoc-rmm-console.js` (4,435 lines) is gone.
  - *What all share*: `lannoc-rmm-store.js` (165, the data and what is chosen), `-words.js` (55), `-commands.js` (59, follows a command), `-endpoint-facts.js` (197)
  - *The page*: `lannoc-rmm-page.js` (310), `-endpoint-list.js` (260), `-bulk-actions.js` (171), `-probe-page.js` (81), `-link-suggestions.js` (49)
  - *Its tabs*: `lannoc-rmm-deploy.js` (287), `-customers.js` (200), `-groups.js` (321), `-roles.js` (138), `-log-alerts.js` (109)
  - *An endpoint*: `lannoc-rmm-endpoint-page.js` (354) and one file per tab: `-overview.js` (282), `-smart.js` (102), `-services.js` (176), `-security.js` (170), `-settings.js` (147), `-patching.js` (171), `-scripts.js` (172), `-software.js` (178), `-activity.js` (158)
  - *Elsewhere*: `lannoc-rmm-agent-card.js` (288, in Settings), `-inspector-box.js` (74, on the map), `-install-command.js` (24)
- *Cut up first*, in a commit of its own: the function of 3,400 lines became one function per tab for the HTML and one for the buttons. The variables stand in one object, `S`.
- *Fixed first*, in a commit of their own
  - *Security*: the disk use an endpoint reports could carry HTML, which ran in the browser of whoever opened its device on the map.
  - *Typed text*: every new report of an endpoint emptied forms and moved the cursor. `lannoc-rmm-redraw.js` keeps them.
  - *Several endpoints*: updates did not ask first, setting a site removed the customer, and the action went to the endpoints chosen last.
  - *Loading*: errors looked like empty lists, and the page stayed empty after signing in and in the old language after a change.
  - *Texts*: English states, levels and roles, and a made-up agent version.
- *Checked in the browser* with five synthetic endpoints: 61 pages and tabs gave the same HTML before the cut, after it and after the move. That comparison found two slips of the move, both fixed: a wrapper around the list was missing, and the *Deploy* tab did not load. `tests/test_page_inventory.py` now finds the second kind. Not tried: a real endpoint.
- *Manual*: [enrolling](manual/enrolling-endpoints.md), [the list, updates and scripts](manual/managing-endpoints.md), and [customers, groups, schedules, log alerts and roles](manual/rmm-customers-groups-roles.md).
- *Also noticed*
  - Turning on remote execution asks for no confirmation.
  - A disk without a percentage shows 0 % in the list of drives.

#### Batch 15: the script of `network-map.html` (done)

- *Moved*: 31 files with one topic each, 23 to 559 lines. The page went from 8,642 lines to 3,500: the HTML, the styles and the script tags.
  - *What all share*: `map/lannoc-map-state.js` (175)
  - *The map*: `map/lannoc-map-drawing.js` (106), `-map-view.js` (147), `-map-scope.js` (232, search and filters), `-map-zones.js` (106), `-map-connections.js` (174), `-link-lines.js` (107), `-device-cards.js` (226), `-map-legend.js` (23), `-walls-and-scale.js` (115)
  - *Devices*: `map/lannoc-device-inspector.js` (559), `-device-table.js` (214), `-new-devices.js` (198), `-quick-scan.js` (66), `-add-device.js` (102), `-device-icons.js` (312), `-custom-icons.js` (261)
  - *Saving*: `map/lannoc-map-saving.js` (210), `-map-server-sync.js` (265), `-map-files.js` (160), `-network-settings.js` (115), `-map-app.js` (157, `window.LanMapApp` and the start)
  - *Zigbee and Matter*: `iot/lannoc-protocol-boxes.js` (207), `lannoc-zigbee-tab.js` (113)
  - *The page*: `core/lannoc-page-session.js` (52), `-tabs.js` (97), `-toolbar.js` (67), `-display-prefs.js` (185), `-settings-hub.js` (254)
  - *Cards in Settings*: `integrations/lannoc-router-settings.js` (439), `lannoc-prometheus-card.js` (100)
- *Changed in the move*: only what holds the parts together. The shared variables stand in one object, `S`, and `render()` became one function each for links, devices and Zigbee boxes.
- *Fixed first*, in commits of their own (`d8d4cb0b`, `4701f6f1`)
  - *Security*: see the review below.
  - *Saving*: changes made during a save were lost, unsaved changes looked saved after a reload, and an integration sync dropped them.
  - *Other*: old maps after a restore of the server, and *RMM ↗* on the wrong device.
- *Fixed after the release of 5.37.1* (`dcbe3cc3`): *Traffic Flow* made the browser paint the whole map in every frame, which kept the graphics card busy.
- *Security review of signing in and saving*
  - The browser kept a copy of the map after signing out when signing in is required.
  - Another website could read the map without *Require Login Screen*.
  - The administrator's sign-in went along with requests to other programs.
  - Four values of a map were drawn as HTML.
  - Still so: changes that are not saved stay in the browser after signing out, so that they are not lost.
- *Checked in the browser* with a synthetic map: about 130 views and panels in English and Finnish gave the same HTML before and after the move. 149 buttons gave no error. Saving, the page without a sign-in, and the wallboard addresses work. Not tried: a real router, and the page with modules switched off.
- *Manual*: [editing and saving](manual/map-editing.md), [filters, view and device list](manual/map-view-and-device-list.md), and [adding devices](manual/adding-devices.md).
- *Also noticed*, for step 7
  - Some texts are only in English: the legend button, *OFFLINE* and *MANUAL* on the cards, the icon list, and a few tooltips.
  - A dismissed new device comes back with the next scan.

#### Batch 16: the styles (done)

- *Moved*: 17 files, 65 to 599 lines. `network-map.html` went from 3,500 lines to 2,587: HTML and tags only. `lannoc-extras.css` is gone.
  - *For everything*: `core/lannoc-themes.css` (274), `core/lannoc-base.css` (194), `core/lannoc-topbar.css` (186), `core/lannoc-settings.css` (241), `core/lannoc-view-lock.css` (86), `core/lannoc-print.css` (66)
  - *The map*: `map/lannoc-map.css` (189), `map/lannoc-map-panels.css` (599), `map/lannoc-device-inspector.css` (318), `map/lannoc-wallboard.css` (142), `map/lannoc-flyby.css` (86), `map/lannoc-merge.css` (108)
  - *Tabs and features*: `map/lannoc-stats.css` (201), `map/lannoc-ipam.css` (135), `map/lannoc-rack.css` (79), `iot/lannoc-dirigera.css` (65), `rmm/lannoc-rmm-endpoint-page.css` (73)
- *Order*: of two rules with the same weight the later one counts. The tags stand in the order of the list in `network-map.html`: themes first, print last.
- *Changed with the move*: the server and the Windows build take `.css` files of the module folders along, and a style sheet gets the version in its address like a script. The Docker image and the Linux packages no longer look for a style sheet in the main folder.
- *Fixed first*, in commits of their own (`23abaa07`, `84d2c5c5`)
  - *Light themes*: about 200 texts had fixed colours of the dark themes. The port names on the front of a switch were black on black.
  - *Printing*: the tab behind the labels or the health report was printed too, on six tabs.
  - *Narrow screens*: two rules stood above the ones they change, so they never counted.
  - *Scorecard*: the grade was green, also for an F.
  - *Leftovers*: 10 rules that nothing used, and an animation that did not exist.
- *Checked in the browser*: old and new styles one after the other on the same page, 185 properties of every element. 504,428 comparisons without a difference: 12 tabs, 8 themes, all dialogs, the looks of the read-only page and the wallboard, and three widths. Only by reading: the rules for the mouse over a button and for paper.
- *Test*: `tests/test_page_styles.py` checks that every file is loaded, that every theme has every colour, and that no text gets a fixed colour again.
- *Also noticed*, for step 7
  - About 20 scripts still add styles of their own when they start. They belong to one feature each, so they can stay there until step 6.
  - `mobile.html` and `setup.html` have styles of their own and only dark colours.

#### Batch 17: `mobile.html` (done)

- *Moved*: 7 files with one topic each under `modules/core/`, 41 to 192 lines. `mobile.html` went from 727 lines to 174 lines (HTML, CSS, and the 7 script tags).
  - `core/`: `lannoc-mobile-app.js` (176, shared state, helpers, labels, navigation and loader), `lannoc-mobile-auth.js` (192, Admin PIN / Business Mode + 2FA / OIDC sign-in and requests), `lannoc-mobile-overview.js` (91, KPIs, Needs attention, Recent changes, Automation flows, Check now), `lannoc-mobile-devices.js` (65, search, filters, expandable detail, Wake-on-LAN, QR jump), `lannoc-mobile-subnet-calc.js` (59, IPv4 subnet calculator with known-device and free-IP lookup), `lannoc-mobile-fleet.js` (41, RMM endpoints), `lannoc-mobile-tickets.js` (74, ticket creation, open tickets, alert inbox and browser notifications).
- *Changed before the move*: only what holds the parts together
  - All 7 files share one `window.LanMapMobile` object; `mobile.html` ends with `window.LanMapMobile.boot()`.
  - `serve_map.py` now injects `?v=<version>-<sha>` cache-busting on `/mobile` and `/mobile.html` too, just like `network-map.html`.
- *Fixed first*, in a commit of its own (`e88a0676`)
  - *Security (sign-out state leak)*: signing out on a shared phone left the previous user's devices, endpoints, flows, tickets, and alerts visible in memory until a reload. Sign-out now clears all in-memory state immediately.
  - *Security (ended sessions)*: a session that had ended by itself left its token stored. `/mobile` now forgets it on `401`.
  - *Errors & double-taps*: `api()` now translates server `error_key` / `error_params` instead of showing raw English errors, and *Create ticket* and *Send test* disable while in flight.
- *Security review of signing in*: Admin PIN (`/api/auth/unlock`), Business Mode + 2FA (`/api/v34/business/login`), and OIDC/SSO (`/api/v35/oidc/login?next=/mobile`) all pass through the same server-side rate-limiting and session store as the desktop page; all rendered API values are HTML-escaped with `esc()`, and sign-out invalidates the server session and clears client state.
- *Checked*: `page_inventory.py --against HEAD` showed `LOST: 0`; `test_mobile_page` verified `GET /mobile` serves all 7 cache-busted scripts (`200 application/javascript`); `test_page_inventory`, `test_sign_in_routes`, `test_lannoc_core`, and `test_inventory` all pass (111 tests). Not tried interactively on a real phone browser after the split.
- *Fixed after the move*, found when the batch was read again
  - Signing out while the page was loading put the previous user's devices back on the screen: answers of an earlier session are now dropped.
  - A session that had ended by itself left its devices, endpoints and tickets on the screen.
  - Signing out left the search fields and a half-written ticket for the next user.
  - Signing out of an account did not delete the session cookie. `/api/auth/lock` ends both kinds of session and the cookie.
  - The check for sessions that only have a cookie is gone: the server never answered it, and SSO already hands its session to the page.
- *Manual*: [Mobile page (`/mobile`)](manual/mobile-page.md).
- *Also noticed*, for step 7
  - `<head>` still uses `document.write()` to load the non-English language pack synchronously.
  - The *Open printable labels* link (`/api/v60/cable-qr-labels`) opens in a new tab without sending `X-LanMap-Token`, so it relies on cookies or an unlocked server when *Require sign-in* is on.

#### What can go wrong

- *Shared variables*: the big files hold one closure, so their functions reach each other's variables. A missing one shows only when the button is pressed, not when the page loads. This is why every card has to be opened.
- *Drawn twice*: many cards are put on the page by a timer or when a tab opens. A card that moves must not be mounted by both files.
- *Cache*: a browser with the old page and new files. `serve_map.py` adds the version to each address; after each batch the page is opened once over an old one.

### Step 6 — Real lazy loading

The page loaded every script at the start, also for tabs that nobody opens and features that are switched off. Now it loads what the map needs, and the rest when it is opened.

#### Before and after

| What the start loads, in English | Files | Size | Compressed (gzip) |
|---|---|---|---|
| Before (2026-12-27, v5.38.0) | 443 | 4,294 KB | 1,412 KB |
| After batch 10 (2026-12-28) | 181 | 2,058 KB | 658 KB |

276 scripts (779 KB compressed) and 9 style files (7 KB) in 48 features wait until they are opened. On the next visit the browser fetches only what changed.

#### Where we were (measured 2026-12-27, v5.38.0)

| What the page loads | Files | Size | Compressed (gzip) |
|---|---|---|---|
| `network-map.html` | 1 | 156 KB | 30 KB |
| Styles | 17 | 74 KB | 21 KB |
| Scripts | 425 | 4,064 KB | 1,361 KB |
| **All, in English** | **443** | **4,294 KB** | **1,412 KB** |
| One more language pack (Finnish) | 1 | 521 KB | 172 KB |

| Scripts by folder | Files | Size | Compressed |
|---|---|---|---|
| `map/` | 140 | 1,106 KB | 369 KB |
| `rmm/` | 83 | 789 KB | 268 KB |
| `core/` | 68 | 668 KB | 224 KB |
| English texts (`lang/`) | 1 | 416 KB | 138 KB |
| `automation/` | 48 | 381 KB | 130 KB |
| `integrations/` | 44 | 360 KB | 120 KB |
| `security/` | 28 | 201 KB | 70 KB |
| `iot/` | 12 | 119 KB | 37 KB |
| `topology-data.js` | 1 | 21 KB | 2 KB |

- *Not compressed, never kept*: the server sends scripts as they are, with `Cache-Control: no-store`. The browser fetches all of it again on every visit.
- *Switched off is loaded too*: a switch hides the tabs and cards of a feature, but its scripts still load and run.
- *Work at the start*: 149 scripts wait for `DOMContentLoaded`, 23 for the settings, 22 use a timer that repeats, 16 watch the page for changes, and 23 add styles of their own.
- *What ties the folders together*: only 8 names of `rmm/` are used from outside it, by 11 files. So RMM can be cut off cleanly.

#### Rules for every batch

- No button, card, text or route changes. Only the moment a script loads does.
- What has to run while its tab is closed stays in the start: alerts and sounds, badges on tabs, the map, saving and signing in.
- A feature that can't be loaded says so and offers to try again. It never leaves an empty tab.
- Each batch notes the measured size before and after, not an estimate.
- Bug fixes are commits of their own, before the move.
- Browser check: English and Finnish, dark and light, feature switched off, read-only user, a slow connection, and a file that fails to load.

#### The batches

- [x] *Batch 1, safety net* ✅ *(2026-12-27)*
  - `tests/page_load.py`: counts files and bytes of the start, compressed and not. A test fails when the start grows past a set limit.
  - A list of which script needs which other one, and which ones run on a timer or watch the page.
  - A browser check that opens every tab, window and card and records errors, to compare before and after.
  - *Result*:
    - `tests/page_load.py` prints the size of the start by folder. `--needs` lists what each script needs and does by itself, `--folder rmm` what others use from a folder.
    - `tests/test_page_load.py` allows 441 files and 1,400 KB compressed. Each batch lowers the limit.
    - `tests/page_check.js` walks through all tabs, their parts and the windows under Tools, and lists cards and faults.
- [x] *Batch 2, compress and keep* ✅ *(2026-12-27)*
  - The server sends scripts, styles and the page compressed when the browser accepts it.
  - Files with the version in their address may be kept by the browser. `topology-data.js`, the page itself and all of `/api/` stay `no-store`.
  - *Fix first*: `sw.js` keeps the files of every older version forever, because the name of its cache never changes.
  - This batch helps most for the least risk. It is worth doing even if the others wait.
  - *Done differently*: the address holds a fingerprint of the file and not the version. Somebody who edits a script on a test server sees the change at once, and an update fetches only what changed.
  - *Result*, measured in Edge with the sign-in page open:

    | Visit | Scripts and styles sent |
    |---|---|
    | v5.38.0, every visit | 4,138 KB |
    | First visit now | 1,382 KB |
    | Next visit | 0 KB |
    | After one small script changed | 2 KB |

  - *Service worker*, checked in Edge: the update removes the old store, and a changed file takes the place of its old copy.
- [x] *Batch 3, the loader* ✅ *(2026-12-27)*
  - `core/z9-feature-loader.js` and one list: feature, its scripts in order, its switch, and what opens it. A test checks that every script is either in the start or in the list, and only once.
  - A script that arrives late still starts: `DOMContentLoaded` has passed by then, and settings, language and open tab are already known.
  - Two clicks load a feature once. A switched-off feature is never loaded. Switching it on works without a reload, as today.
  - After an update of the server an open page asks to be loaded again, instead of mixing old and new files.
  - *Pilot*: the DNS page (`security/z9-dns-control.js`), one script with a switch of its own.
  - *Result*
    - *The list*: the scripts stay in `network-map.html`, in tags that the browser skips. So the server names their version like for the others. Switch, title and search words of a card are in the loader.
    - *A card* loads when it is first shown: its section, *Show All*, the search in Settings, or *Search All*. Before that it has its title and text, so sections, counts and search know it.
    - *An old page* is noticed by the fingerprint that the server sends with the file. The card then offers *Reload page*.
    - *Measured*: the start went from 1,382 to 1,377 KB compressed. The DNS page is 7 KB and the loader 2 KB, so the gain comes with the next batches.
    - *Checked in the browser*: English and Finnish, dark and light, switched off and on again without a reload, signed out, slow, no connection, a server fault, an old page. Two calls at once load one file.
    - *Not yet*: late styles. No feature has a stylesheet that could wait; add it to the loader with the first one.
  - *Fixed on the way*, in a commit of its own: the button *Update PIN* was in English in every language.
- [x] *Batch 4, remote windows* ✅ *(2026-12-27)*: remote desktop, terminal, files and processes. They open from a button, so nothing else waits for them.
  - *Result*
    - 14 files (146 KB) wait now, in four features: `desktop`, `terminal`, `files`, and `playback` for the recordings in the session log. A script that several of them share is loaded and run once.
    - *What opens them*: the three buttons on the page of an endpoint, a recording in *Session log*, and *Open folder* at a finished packet capture.
    - While a window loads, its button can't be pressed again. When loading fails, a message says why and the button works again.
    - *Measured*: the start went from 1,377 to 1,324 KB compressed, and from 441 to 427 files.
    - *Checked in the browser* with synthetic endpoints, in English and Finnish: each way to open a window, the terminal inside Remote Desktop, no connection, an old page. No endpoint was connected, so a live picture was not tried.
  - *Left for later*: the settings card for WebRTC (batch 8) and the session log itself (batch 5).
- [x] *Batch 5, the RMM tab* ✅ *(2026-12-27)*
  - The other 67 files (639 KB), the endpoint pages last.
  - The 8 names used from outside get a small stand-in in the start that loads the rest: search, home view, the panel of a device, the device list, and the hubs in Tools.
  - *Result*
    - Three features wait now: `rmm` (the RMM page with its hubs and *Deep Control*), `msp` (the MSP dashboard, billing and contracts) and `ops` (*Enterprise Ops*).
    - *In the start*: `z9-rmm-tab.js`, `z9-msp-tab.js` and `z9-ops-button.js` hold the button of the tab and what others call. `z9-rmm-help.js` holds the help topics, so that the search in Help finds them before the page is loaded.
    - *A tab* shows *Loading…* and, when that fails, why and a button to try again: `loadInto()` in the loader.
    - *Measured*: the start went from 1,324 to 1,179 KB compressed, and from 427 to 374 files.
    - *New test*: no script may use a name of a script that may not be loaded yet. It found one mistake of this batch, a tab of the hubs that was added too early.
    - *Checked in the browser* with synthetic endpoints, in English and Finnish, dark and light: every tab and hub, search, home view, the panel of a device, no connection, an old page, RMM switched off, MSP as the start page.
    - *Remote Desktop*, with synthetic pictures in and keys, mouse and text out: screens, Windows sessions, privacy, reconnecting, refused and locked. The user then tried terminals and Remote Desktop on real computers: they work, but slowly (see the roadmap).
  - *Left for later*: the RMM cards in Settings (batch 8). The start still reads 9 lists that only the RMM page needs.
  - *Fixed on the way*, in commits of their own: the help of a hub showed the topic of its first tab, *Open in RMM* and the search did not open the computer.
  - *Manual*: three new pages (merging endpoints, rules with probes and Quick Jobs, containers of endpoints). The page on Remote Desktop covers every button.
- [x] *Batch 6, Automation and Tools* ✅ *(2026-12-27)*
  - *Late now*: the flow builder with keys, console and Wake-on-LAN (`flows`), the Operations Suite with its 17 boxes (`suite`), the four Tools pages (`tools`), and eight windows: time travel, path tracer, failover simulator, Copilot, list match, map filter, WAN traceroute and the inbox.
  - *Result*: the start went from 374 files and 1,179 KB (compressed) to 341 files and 1,091 KB.
  - *Split, because one half is needed at the start*: `z9-kiosk-views.js` (wall screen) from the box *Saved Views*, and `z9-guest-mode.js` (the page of a guest) from the box *Guest links*.
  - *New*: `LanMapFeatures.open(feature, show)` for a button that opens a window. When loading fails, a message says why.
  - *Styles*: those of the Operations Suite are in `modules/automation/z9-noc-suite.css`. The palette, the theme editor and the wall screen use them too.
  - *Not here*: playbooks, self-healing, shutdown sequences and plugs are cards that also belong to Settings (batch 8). The war room is a card in Audit (batch 7).
- [x] *Batch 7, the other tabs* ✅ *(2026-12-28)*: Rack, IPAM, IoT, Services, Stats and Audit.
  - *Result*
    - Six features wait now, one for each tab: `rack`, `ipam`, `iot`, `services`, `stats` and `audit`, together 69 files. `switchTab()` loads them with the new `LanMapFeatures.loadPage(feature, view)`: a line above the page says *Loading…*, or why it failed with a button that tries again.
    - *Measured*: the start went from 339 files and 1,103 KB (compressed) to 271 files and 949 KB.
    - *In the start*: the note over the map about a war room (`z9-warroom-note.js`, its card is on Audit) and the help topics of Rack and Services (`z9-page-help.js`).
    - *Order of the cards*: they arrive one after another now, so `z9-card-order.js` has the order of a page that nobody has sorted. It is the one of before.
    - *Links to a card* use the new `LanMapCore.showCard(tab, card)`, which waits until the card is there. *Cards* (the window that hides them) loads Stats and Audit first.
    - *Scheduled Wake-on-LAN* is a part of *Automation*, so it loads with `flows`.
    - *Left for batch 8*: the 16 scripts that have a card on Stats or Audit and one in Settings.
  - *Way to do it*, looked up on 2026-12-27:
    - One feature for each tab, loaded by `switchTab()`. A script with cards on several pages names them all: `data-feature="stats audit"`. Cards that *Automation* borrows also name `flows`.
    - `onSettings()` and `keepCard()` already work for a script that arrives late. `onTabOpen()` does not: it has to run at once when its tab is open.
    - Links that open a tab and scroll to a card after a fixed wait (`z9-feature-links.js`, `z9-search-all.js`, *Canary*, *DNSBL*) have to wait for the feature.
    - Lists of cards need the cards: *Customization → visible cards* has to load Stats and Audit before it shows its window.
    - Scripts with a timer or an alert of their own have to be read first: they may have to stay in the start.
- [x] *Batch 8, the cards in Settings* ✅ *(2026-12-28)*
  - Most of `integrations/`, `security/` and `core/`: a group of cards loads when its section opens.
  - Search, card order and hiding cards must know a card before its script is there, so titles and sections come from the list.
  - *Result*
    - 13 sections wait now (`set_network`, `set_rmm`, …), together 78 scripts. Some of them also belong to Stats, Audit, Tools or Automation.
    - *Measured*: the start went from 271 files and 949 KB (compressed) to 194 files and 719 KB.
    - *The list*: `modules/core/z9-settings-cards.js` has every card in its place. A card that waits shows its title there, so the counts of the sections and the search know it. *Show All* and the search load all sections.
    - *Parts of the page itself* (the fields for SNMP, TrueNAS, reports, …) can't be used until their scripts have run.
    - *Links under the title of a card* show with a dot whether something in Settings is in use. Once Stats, Audit or Automation is drawn, the sections they need load in the background.
    - *Stay in the start*: what the map, the sign-in, alerts or other pages need, such as merging, *Custom icons*, network settings, Hue, DIRIGERA, Home Assistant, PrusaLink, Ansible and the DNS blockers.
    - *Checked in the browser* against the version of before: the same 104 cards in the same order, in English; the same cards in Finnish in a read-only session with *RMM* and *Audit* switched off. Also a slow connection, a file that does not load, and links and *Search All* to a card.
    - *Not checked*: cards of real devices and services, only empty ones with synthetic data.
  - *Fixed on the way*: in other languages the order of the cards in Settings, Stats and Audit depended on which answer came first. It is always the same now.
- [x] *Batch 9, windows of the map* ✅ *(2026-12-28)*: replay, fly-by, wallboard, floor plans, planners, printing, guest Wi-Fi, first setup and the tour. Wallboard addresses load theirs at once.
  - *Result*
    - The features `export`, `wallboard`, `planner`, `replay`, `flyby`, `setup` and `tour`, and the section `set_appearance` for the floor plan card.
    - *Measured*: the start went from 194 files and 719 KB (compressed) to 180 files and 661 KB.
    - *First click*: `LanMapFeatures.onFirstClick(button, feature)` loads the feature and then passes the click on, so the scripts keep their own buttons.
    - *New in the start*: `modules/map/z9-map-windows.js` has the first clicks, the keys `W` and `F`, and the addresses for wallboard, kiosk and fly-by. `modules/core/z9-setup-check.js` asks whether the first setup is needed and has the note of the demo.
    - *Stay in the start*: drawing the floor plan, risers, Wi-Fi coverage, patch panels, QR codes and the guest view, because the map draws them. Guest Wi-Fi was already part of *Tools*.
    - *Test*: `tests/page_load.py` knows `onFirstClick`, and names that a script uses only if they are there (`?.`).
    - *Checked in the browser*: every window after a first click, both keys, the addresses `?wallboard=1`, `?kiosk=1` and `#flyby`, the first setup on an empty server with demo, note and tour, a file that does not load and the second try, and Finnish.
    - *Not checked*: the scan of the first setup and Business Mode in it, and *Reset All*.
- [x] *Batch 10, offline and the numbers* ✅ *(2026-12-28)*
  - A feature that was opened once also works offline. One that was not says that it needs the server.
  - The 23 scripts with styles of their own get `.css` files that load with them.
  - Final numbers in this plan, the manual and the release notes. Read through once more.
  - *Result*
    - *Styles that wait*: `<link rel="stylesheet" href="…" disabled data-feature="…" />`. The tag keeps the place of the file among the others, and the loader switches it on before the scripts of the feature run. A file that is missing counts as a failed load.
    - *Moved*: the fixed styles of 17 scripts. Those of scripts in the start are in `z9-components.css`, `z9-icons.css` (also for the phone page) and `z9-map-extras.css`, not in a file for each script, because every file of the start is one more request. The others load with their script. The styles of 3D Flyby and of the RMM endpoint page wait too.
    - *Stay in the script*: rules that are made from settings (hidden cards, tabs and modules, columns, profiles), and the styles of pages that open in a window of their own to be printed.
    - *Offline*: the service worker already kept each file that was loaded once. What was never opened says that the connection to the server should be checked.
    - *Measured*: the start stayed at 180 files and went from 661 to 658 KB (compressed), the page itself included in the 658 KB.
    - *Checked in the browser*: the computed styles of 17,411 elements on all 12 pages are the same as before. Also a style file that does not load, and an open page with the server stopped. The service worker was run against the cache of the browser with the network cut off.
    - *Not checked*: opening Z9 with the server switched off in an installed app, because the test browser has no service workers.

#### What can go wrong

- *Order*: today the order of the tags decides what exists when. With the loader only the list does.
- *Texts*: a card that arrives after the page was translated stays English when it does not translate itself.
- *Search and links*: search, guide and links open cards by their name. They have to load the feature first.
- *Old page, new server*: a page left open over an update asks for files of its own version.

#### Decisions before batch 3 (made: both as proposed) ✅

- *Load ahead*: after the start the page could fetch the other scripts quietly, so that the first click has no wait and offline has everything. Proposed: off, because on a home network one feature takes a moment only, and a switched-off feature should not be fetched at all.
- *Language packs*: the English pack loads for everyone, because missing texts fall back to it. Splitting the packs by feature would save more, but touches 31 files at every change. Proposed: not in this step.

### Step 7 — Go through the *Also noticed* lists
The audit left points under *Also noticed* that did not have to be fixed at once. Some are fixed since, others may no longer be true.

- [x] Go through every *Also noticed* list in this plan, and check each point against today's code. *(Done 2026-12-27.)*
- [x] Fix what is still wrong, with a test. Fixes are commits of their own. *(Done 2026-12-27 across 5 focused commits.)*
- [x] Mark each point: ✅ fixed, *no longer true*, or moved to [ROADMAP.md](ROADMAP.md) when it is a feature of its own. *(Done 2026-12-27.)*

#### Step 7 audit & fix results (2026-12-27)

Every open item across all 22 *Also noticed* lists (including Batches 15–16) was checked against `dev`.

- **Already fixed (✅) or no longer true**:
  - Router module switch enforcement (`serve_map.py` `ENFORCED_MODULE_SWITCHES`), router `Route.perm` enforcement, OS path scrubbing in router errors, and `req._sent` guard against double responses (`modules/core/lannoc_router.py`).
  - Post-mortem non-numeric duration error (`errNotANumber` in `lannoc_router.py`) and report localization (`resolve_report_lang` / `fmt_text` in `lannoc_postmortems.py`; minor English fallbacks remain below).
  - Config changes card failed-load error (`lannoc-config-changes.js`) and shared low-level diff (`unified_diff()` in `lannoc_config_backup.py`).
  - Incident timeline `"up"` / `"down"` localization (`lannoc-device-uptime.js`).
  - Typed text preserved across language changes in NOC tools and Business Mode (fixed in Batch 9).

- **Feature-sized items (moved to [ROADMAP.md](ROADMAP.md))**:
  - ✅ *Moved to ROADMAP.md*: Configurable currency beyond EUR in asset register and power cost (`core` — *A currency setting*).
  - ✅ *Moved to ROADMAP.md*: Post-mortem manual deletion and retention notice beyond 30 entries (`automation` — *Post-mortem deletion and retention notice*).
  - ✅ *Moved to ROADMAP.md*: Config backup UI snapshot picker (`a`/`b`), snapshot deletion, and per-device retention limit (`automation` — *Config backup snapshot picker and retention*).
  - ✅ *Moved to ROADMAP.md*: Configurable TLS certificate expiry warning threshold for probed services (`map` — *Configurable certificate warning threshold for probed services*).
  - ✅ *Moved to ROADMAP.md*: Patch rings, Microsoft 365, and EDR/AV consoles execution wiring (`rmm` — *Patch rings that patch*, *Microsoft 365 and EDR connectors*).

- **Still open — Security & Auth** *(✅ all fixed on 2026-12-27, `test_bundle_acme_and_exec_confirmation`)*:
  - ✅ *RMM Remote Execution*: enabling `remote_exec` on an endpoint now requires fresh step-up confirmation (`lannoc-rmm-endpoint-page.js`, `lannoc_rmm_admin_routes.py`).
  - ✅ *Rack sensors SNMP community*: `GET /api/v52/rack-env` masks `snmp://community@` to `snmp://***@` and preserves the saved community on edit (`lannoc_rack_env_power.py`).
  - ✅ *TLS*: `GET /api/tls/status` blanks `acme_email` for non-admins (`lannoc_tls.py`); Let's Encrypt account key is written atomically with `0o600` (`lannoc_acme.py`); `_acme_lock` prevents concurrent Let's Encrypt requests (`lannoc_tls.py`).
  - ✅ *Guest Wi-Fi*: `/guest-wifi/qr.svg` and `qr.png` accept session cookies when `publicInfoscreen` is off (`serve_map.py`); FTPS verifies TLS certificates via `ssl.create_default_context()` (`lannoc_guest_wifi_delivery.py`).
  - ✅ *Migration bundle without secrets*: numeric values under secret keys are emptied, and an import keeps the saved ones and secret-in-path webhook URLs are scrubbed (`lannoc_settings_bundle.py`). *(Free-text console/flow scripts and map notes remain user-authored text.)*
  - ✅ *Mobile printable labels*: `/api/v60/cable-qr-labels` fetches with `M.headers()` (`X-LanMap-Token`) and opens a Blob tab (`lannoc-mobile-app.js`).

- **Still open — Background Loop, TLS & Backend Correctness**:
  - ✅ *Background loop (`serve_map.py`)*: `evaluate_due_rmm_schedules` is now isolated in `try/except`, and the 5 periodic jobs (warranties, MDM, domains/certs, patch approval, LAPS) use `time.monotonic()` intervals instead of `% period < 30`. *(Sequential loop scheduling for remaining fast/slow jobs can be split further if needed.)*
  - ✅ *Rack sensors (`lannoc_rack_env_power.py`, `serve_map.py`)*: editing a sensor preserves `alerted` and `lastError`; the 61st sensor raises `KeyedError("rackEnvFull")` instead of truncating; background poll is skipped when `rack_ipam` is off.
  - ✅ *TLS (`lannoc_tls.py`, `serve_map.py`)*: Let's Encrypt auto-renewal preserves `https_enabled`; unreadable/corrupt cert files trigger renewal; `should_redirect_http()` uses an in-memory cache; HTTP→HTTPS redirect parses IPv6 `[::1]:8765` cleanly.
  - ✅ *Router (`lannoc_router.py`)*: faults of the program answer `500` for GET and POST. A message that a feature raises on purpose, such as a device that refuses the sign-in, stays `400` for POST, and a `ValueError` is `400` for GET too; non-object JSON bodies raise `errJsonObject`; misspelled `req.service()` raises `KeyError`. *(`update_and_apply_settings` kept as alias for `test_router` / existing modules.)*
  - *Other backend bugs* *(✅ all fixed on 2026-12-27, `test_power_discovery_and_backup_fixes`)*:
    - ✅ Windows hosts saved by hostname now work for restart/shutdown via `_validate_host_or_ip()` (`lannoc_power_actions.py`).
    - ✅ SSDP on Linux now enumerates non-loopback IPv4 interfaces via `ip -4 -o addr show` when `gethostbyname_ex` only returns `127.0.1.1` (`lannoc_ssdp_discovery.py`).
    - ✅ Prometheus (`lannoc_prometheus_metrics.py`) and Digest (`lannoc_digest.py`) now agree on pool health (`healthy is not False` and `ONLINE`/`HEALTHY`).
    - ✅ Deep Scan and normal service probing (`lannoc_services.py`) skip remote site-agent devices (`seen_by_agent(node)`).
    - ✅ Config backup one-time migrations deduplicate on `(ts, sha256)`, and diff/config responses include `truncated`/`totalLines` with UI notice (`lannoc_config_backup.py`, `lannoc-config-changes.js`).
    - ✅ Post-mortems (`lannoc_postmortems.py`): neutral fallback `"Unspecified device"`, neutral default summary, and neighbors annotated with actual online/offline status.
    - ✅ Self-healing rules (`lannoc_self_healing.py`) reject targets not on the map (`selfHealErrNoDevice`).
    - ✅ Multi-WAN on Windows (`lannoc_multi_wan.py`) rejects non-IP `sourceBind` with `mwErrWinBindIp` instead of silently ignoring it.
    - ✅ Custom fields (`lannoc_custom_fields.py`, `lannoc-custom-fields.js`) now support deletion (`POST /api/v56/psa/custom-fields/def/delete`) with confirmation.

- **Still open — UI, Localization & Cleanup**:
  - *UI bugs*:
    - ✅ Wallboard view rotation (`wbRotation`) is read back in `lannoc-wallboard-views.js`.
    - ✅ Wallboard clock follows Z9's active language (`lannoc-wallboard.js`).
    - ✅ Wallboard empty-card detection uses structural empty-hint checks across all 31 languages (`lannoc-wallboard.js`).
    - ✅ IPv6 prefix-changed banner can be dismissed (`dismissPrefixChange` in `lannoc_ipv6_view.py` & `lannoc-ipv6-view.js`), and VLAN without subnet shows a warning instead of being ignored.
    - ✅ Boot Sequence individual steps can be moved (`▲`/`▼`) or removed (`✕`) (`lannoc-wake-on-lan.js`).
    - ✅ JSM Assets card reloads on `#tab-settings` click so it recovers from an earlier error (`lannoc-jsm-assets.js`).
    - ✅ Domain/Cert *Add* without a domain shows a translated toast hint (`lannoc-domain-certs.js`).
    - ✅ A browser with Web Push no longer gets the *device offline* alert twice; alerts that Web Push does not send, such as a flow that was started, still come from the open page (`lannoc-page-alerts.js`).
    - ✅ RMM drive without percentage displays `—` instead of `0 %` (`lannoc-rmm-endpoint-overview.js`).
    - ✅ `mobile.html` loads non-English language packs asynchronously via `createElement("script")` instead of `document.write()`.
    - Open (lower priority / Step 6): dismissed new device returns on next scan (Batch 15); ~20 scripts still inject feature-local inline styles at start and `mobile.html`/`setup.html` have dark-only styles (Batch 16).
  - *English-only strings*: ✅ Fixed for `lannoc_prusa.py`, `lannoc_integration_test.py` (`integErrKind`), `lannoc_replay_clip.py` (`replayClipTitle`/`replayClipEmpty`), and all 12 new Step 7 error keys across all 31 packs (`test_i18n_parity`). *(Lower-priority remaining strings: `lannoc_config_backup.py` manual snapshot errors, `lannoc_services.py` alert texts, `lannoc_guest_links.py` default label, `lannoc_self_healing.py` results, `lannoc_crypto_audit.py` descriptions, `lannoc_cmdb.py` summary, `lannoc-walls-and-scale.js` prompts, Batch 15 map badges, and `lannoc_patch_approval.py` built-in names.)*
  - *Legacy unused routes*: `GET /api/v25/update-check` and `POST /api/v42/incidents/add` & `/resolve` kept intentionally for external/backwards-compat API callers (covered by route tests).

---

## 4. Rules for every step

- **No behaviour changes inside a split.** Moving code and changing what it does are separate commits. Bugs found while moving are reported (and fixed in their own commit).
- **No route, setting key, storage file or translation key is renamed** during a split. Old Python names stay importable through re-exports.
- **Tests:** full suite + route inventory every commit; new tests for the moved feature use synthetic data, in both directions for anything that reads and writes.
- **Browser check** for every step that touches UI.
- **One grab bag in flight at a time.** Two people splitting the same file means merge pain; say in the commit or chat which file you are on.
- Update the "known grab bags" list in MODULE-LAYOUT 5.2 as files are finished.

## 5. Not in this plan

- **Done** (split batch 10, shipped in v5.34.0): `modules/rmm/lannoc_rmm_agent.py`, the RMM server core and the most security-sensitive file, was split separately and with a security review. The modules and the order are under [Read: lannoc_rmm_agent.py](#read-lannoc_rmm_agentpy).
- **Done** ✅ (all 9 batches): the downloadable agent scripts (`lannoc-agent.py`, `lannoc-rmm-agent.py`) and the Rust agent. They are separate programs, with a plan of their own: [AGENT-SPLIT-PLAN.md](AGENT-SPLIT-PLAN.md).
- **Done** ✅ (all 6 batches): the Android app, see [ANDROID-SPLIT-PLAN.md](ANDROID-SPLIT-PLAN.md).
- **Done** ✅ (batches 1 to 7, v5.41.0): renaming the old `v87…`-style translation keys, and the files that start with `lannoc`, see [RENAME-PLAN.md](RENAME-PLAN.md). Older installations and the installed agents keep their names; moving them is on the [roadmap](ROADMAP.md#deferred). New features use feature prefixes.

## 6. Rough size

| Step | Size |
|---|---|
| 0 Safety net ✅ | small |
| 1 Router + 2 pilots ✅ | small–medium |
| 2 Merge duplicates (8 features) ✅ | medium; may need decisions |
| 3 Split 9 grab bags ✅ | large; many small commits |
| 4 Empty the if-chain ✅ | large; mechanical |
| 5 Split the UI (safety net and 17 batches) ✅ | large |
| 6 Lazy loading (10 batches) ✅ | medium to large |
| 7 Go through the *Also noticed* lists ✅ | medium to large |

Steps 0–1 are worth doing first and together. They make every later step safer, and they already make DNS Zones a fully switchable module.
