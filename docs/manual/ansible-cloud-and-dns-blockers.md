# Ansible Automation, Hybrid Cloud & DNS Blockers

Run Ansible playbooks and ad-hoc actions against map devices (or trigger Semaphore UI / AWX templates), view read-only cloud inventory from Microsoft Azure, Google Cloud, AWS, and Cloudflare, and monitor Pi-hole v6+ or AdGuard Home DNS statistics.

## Where it is in the UI

- **Ansible Automation**:
  - *Device Inspector* (click an IPv4 device) — **Ansible & Ad-Hoc** panel (per-device `user`, `port`, `groups` and 1-click *Ping*, *Facts*, *Uptime*, *Updates*, *Reboot*).
  - *Automation → Ansible Automation* — dynamic inventory download (`hosts.ini` / `JSON`), Playbook Editor & Runner (with `--check` dry-run and live output), and Semaphore/AWX template launcher.
  - *Settings → Automation & Power → Semaphore UI / AWX Bridge*.
- **Hybrid Cloud**:
  - *Settings → Cloud & Hybrid* — **Microsoft Azure**, **Google Cloud Platform (GCP) Hybrid Cloud** and **Amazon AWS & Cloudflare** cards.
  - *Stats* — overview cards for Microsoft Azure, Google Cloud, and Amazon AWS & Cloudflare.
- **DNS Blockers**:
  - *Settings → DNS & Ad-Blocking* — configure **AdGuard Home** or **Pi-hole v6+**.
  - *Stats* — **DNS Blocker** card (queries, blocked %, average lookup time with AdGuard Home, top blocked domains, and top clients).

## What it does

- **Ansible Automation & Semaphore/AWX**:
  - **Dynamic Inventory**: builds `hosts.ini` or JSON from `topology.json` IPv4/IPv6 nodes, auto-grouping by `cat_<category>`, `room_<room>`, `vlan_<vlan>`, and per-node `ansible.groups`.
  - **Playbooks**: manages `.yml`/`.yaml` files in `playbooks/` (auto-seeding 3 starters: `ping-all.yml`, `system-facts.yml`, `apt-upgrade.yml`), runs `ansible-playbook` asynchronously with `ANSIBLE_HOST_KEY_CHECKING=True` and Z9 known-host options, optional `-l <limit>` and `--check`, 3,600 s timeout, streaming up to 32 KB of output.
  - **Ad-Hoc Actions**: runs `ping`, `facts`, `uptime`, `apt-check`, or `reboot` (with confirmation prompt) via `ansible` CLI (90 s timeout) or falls back to `ssh -o BatchMode=yes` (45 s timeout) when `ansible` is not installed.
  - **Semaphore UI / AWX Bridge**: lists up to 200 templates and 15 recent runs via Bearer token and triggers jobs on demand.
- **Microsoft Azure (Read-Only)**:
  - Zero-dependency OAuth2 Service Principal (`Reader` role) client cached for 60 s (`?fresh=1` refreshes). Lists VNets/subnets/peerings (with local CIDR overlap warnings), Site-to-Site VPN & ExpressRoute connections, VMs with power state, and Azure Arc hybrid servers with Azure Portal links.
- **Google Cloud (Read-Only)**:
  - Signs in with an OAuth2 refresh token, a service account JSON key (needs the `openssl` program on the server), or an access token. Cached for 60 s. Lists VPC subnets (with local CIDR overlap warnings), Cloud VPN tunnels, Compute Engine VMs, and GKE clusters of one project.
- **Amazon AWS & Cloudflare (Read-Only)**:
  - Cached for 60 s (`?fresh=1` refreshes).
  - **AWS**: zero-dependency SigV4 EC2 API listing VPCs (with local CIDR overlap warnings), Site-to-Site VPN tunnels, and EC2 instances in one configured region (default `eu-north-1`).
  - **Cloudflare**: REST API v4 Bearer token listing Cloudflare Tunnels (`cfd_tunnel`, requires `accountId`) and DNS Zones (up to 50 pages).
- **DNS Blockers (Pi-hole v6+ & AdGuard Home)**:
  - Cached for 15 s (`?force=1` refreshes). Reads total/blocked queries, block %, top blocked domains, and top clients from AdGuard Home (`/control/stats`, HTTP Basic) or Pi-hole v6+ (`/api/auth` `X-FTL-SID` session, logged out after each read).

## Where the data is kept

- `playbooks/*.yml` / `*.yaml` in the data folder — Ansible playbooks.
- `topology.json` — per-node `node.ansible` (`user`, `port`, `connection`, `groups`).
- `settings.json` — `ansibleBridge`, `azure`, `gcp`, `aws`, `cloudflare`, and `dnsBlockerProvider` / `dnsBlockerUrl` / `dnsBlockerUser` / `dnsBlockerSecret`.
- Ansible job history is **in memory only** (up to 40 jobs kept, 25 listed) and clears on server restart.

## Permissions

- Running Ansible playbooks, editing playbooks, saving node vars, and triggering Semaphore/AWX require an account with the right `ansible:run` (ad-hoc actions also require RMM role permission `ansible_adhoc`). Configuring the Semaphore/AWX bridge requires `settings:write`.
- Configuring/testing Azure, Google Cloud, AWS, Cloudflare, and DNS Blockers requires an account with the right `settings:write`.
- All cloud and DNS blocker read endpoints redact secrets (`hasSecret`/`hasToken`). No step-up confirmation is required.

## Limits and what is not supported

- **Playbooks require `ansible-playbook` on PATH**: Without it, only ad-hoc SSH fallback works (key-based `BatchMode=yes` only).
- **Semaphore/AWX TLS**: Connects with TLS certificate verification disabled (`insecure=True`).
- **Cloud cards are read-only**: Z9 does not create, start, stop, or modify Azure, Google Cloud, AWS, or Cloudflare resources from these cards. AWS queries a single configured region only (EC2 API first page); Cloudflare Tunnels require `accountId`; Azure/Cloudflare pagination caps at 50 pages.
- **Pi-hole v5 is not supported**: Only Pi-hole v6 or newer works; Pi-hole v5 returns a version error.
- **Untested on live external services**: Live Azure, AWS, Cloudflare, Semaphore/AWX, Pi-hole v6, and AdGuard Home endpoints were verified with synthetic payloads in automated tests.

## Program files

- `modules/automation/z9_ansible.py`: Ansible on this server: the inventory it gets from the map, playbooks, their runs, and quick actions on one device
- `modules/automation/z9_ansible_bridge.py`: Semaphore UI and AWX (Ansible Tower): their templates and last runs, starting a template, and the saved connection
- `modules/integrations/azure_client.py`: Microsoft Azure: networks, VPN connections and virtual machines
- `modules/integrations/gcp_client.py`: Google Cloud: networks, VPN tunnels, virtual machines and Kubernetes clusters
- `modules/integrations/z9_cloud_accounts.py`: AWS and Cloudflare: servers, tunnels and DNS of the own accounts, read only
- `modules/integrations/z9_dns_blockers.py`: AdGuard Home and Pi-hole: how many questions they answered and blocked
