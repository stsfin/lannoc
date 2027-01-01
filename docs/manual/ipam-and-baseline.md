# IPAM, Subnet Planner, DNS Export & Golden Baseline

Inspect IPv4 address utilization and conflicts across your subnets, calculate and split CIDR blocks, find stale offline addresses, export DNS zone files, and compare your live map against a pinned Golden Baseline.

## Where it is in the UI

- *IPAM* top-level tab:
  - **CIDR Subnet Calculator, Stale-IP Reclamation & DNS Zone Export** (top tools card).
  - **IPAM Pro — Utilization, Next Free IP & NetBox CSV** (summary bar with one-click Next Free IP copy, CSV export, and CSV import).
  - **IPAM Subnet Map** (`.1`–`.254` color-coded grid with subnet selector and `/24` pager for larger subnets).
  - **IPv6 Addresses**, the last entry of the subnet selector when *Enable IPv6 Support* is on: devices under their IPv6 network, those of *Settings* by name and all others by `/64`. New devices that are not on the map are yellow.
  - **Visual CIDR / VLAN Subnet Planner** (bottom card).
- *Map → Sync ▾ → Baseline Diff* — opens the **Golden Baseline** modal (*Refresh* and *Pin Current as Baseline*).

## What it does

- **IPAM Summary, Conflicts & NetBox CSV**:
  - Groups IPv4 addresses into configured networks (`meta.networks` + `meta.subnet`, `/8`–`/32`; unconfigured IPs default to `/24`).
  - Calculates used/free counts, utilization %, next free IP (skipping used IPs, `.1` gateway, and router DHCP pool), up to 20 IP conflicts (multiple online/static nodes sharing an IP with different MACs), and up to 20 duplicate/flapping MACs.
  - Exports `lannoc-netbox-ipam.csv` (`address,status,dns_name,description`, including IPv6 `/64`) and imports NetBox or spreadsheet CSVs (updating empty labels/notes on matching IPs and adding new nodes for unseen IPs).
- **CIDR Calculator & Visual Subnet Planner**:
  - **CIDR Calculator**: computes IPv4 or IPv6 network, broadcast, netmask, total/usable hosts, first/last usable address, and optional subnet splits (returns up to 256 subnets; UI displays first 16).
  - **Visual Subnet Planner**: splits an IPv4 supernet into smaller subnets (down to `/30`; UI offers `/24`–`/28`, returns up to 32) with suggested VLAN IDs (`10, 20, 30, …`), gateway, DHCP pool, and broadcast.
- **Stale-IP Reclamation Finder**:
  - Lists offline nodes whose `lastSeen` timestamp is older than the threshold (UI queries 60 days and shows the first 10; API accepts 1–3,650 days). Read-only — does not auto-delete nodes.
- **DNS Zone Export**:
  - Exports non-WAN devices with IPs to **BIND** (`lan.zone`, with `$ORIGIN`, SOA, NS, glue, and A/AAAA records), **Pi-hole / dnsmasq** (`pihole-dnsmasq.conf`), **AdGuard Home** (`adguard-rewrites.txt`), or **CSV** (`dhcp-dns-export.csv`).
  - Normalizes Unicode names to valid ASCII DNS labels (max 48 chars) and disambiguates duplicate hostnames with `-2`, `-3`, etc.
- **Golden Baseline & Drift Alerts**:
  - *Pin Current as Baseline* saves a snapshot of nodes (`id`, `label`, `ips`, `mac`, `ports`, `room`, `vlan`) and undirected links to `baseline.json` (asks confirmation before overwriting).
  - *Baseline Diff* lists added/missing/changed nodes and added/missing links. When *Baseline Drift* alerts are enabled in Settings, Z9 automatically checks after quick scans and hub/router syncs and sends an alert when drift is detected.

## Where the data is kept

- `baseline.json` in the data folder — pinned Golden Baseline snapshot.
- `topology.json` — source for IPAM, stale-IP finder, DNS export, and baseline diff; updated by IPAM CSV import.
- `settings.json` — `onBaselineDrift` alert toggle.
- Calculator, Subnet Planner, Stale-IP finder, and DNS Export are stateless.

## Permissions

- Reading IPAM summary, NetBox CSV, CIDR calculator, stale IPs, and DNS export requires sign-in.
- Running the Visual CIDR Planner requires sign-in (`signed_in`).
- Importing IPAM CSV requires an account with the right `map:write`.
- Pinning or diffing the Golden Baseline (`POST /api/baseline`) requires an account with the right `settings:write`. No step-up confirmation is required.

## Limits and what is not supported

- **BIND export needs a Name Server IP**: Fails if `ns` is blank and no device on the map is named `ns1`.
- **IPv4-only summary and planner**: IPAM Pro summary and Visual CIDR Planner are IPv4-only (IPv6 is supported in the CIDR Calculator, NetBox CSV export/import, and DNS zone export).
- **Stale-IP finder is read-only**: It reports stale offline devices (UI fixed at 60 days, first 10 rows) and does not delete them automatically.
- **Baseline Diff requires admin POST**: Because `diff` and `save` share `POST /api/baseline`, read-only users cannot run Baseline Diff.
- **Caps**: 20 IP conflicts, 20 MAC flaps, 256 calculator subnets (16 shown), and 32 visual planner subnets.

## Program files

- `modules/map/z9_ipam.py`: IP address management: how full the subnets are, conflicts, and the CSV files of NetBox
- `modules/map/z9_subnet_planner.py`: Subnet calculator: the size and the addresses of a network, and how it splits into smaller ones
- `modules/map/z9_stale_addresses.py`: Stale addresses: devices on the map that have been gone for long
- `modules/map/z9_dns_zone_export.py`: DNS export of the map: a BIND zone, dnsmasq / Pi-hole, AdGuard Home or CSV
- `modules/map/z9_dhcp_dns_check.py`: Whether the DHCP leases and the names in DNS agree with the map
- `modules/map/z9_baseline.py`: The golden baseline: a snapshot of the devices and links of the map, and what has changed since
- `modules/map/z9_baseline_routes.py`: Saving the map as the baseline, and comparing with it
