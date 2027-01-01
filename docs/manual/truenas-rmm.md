# TrueNAS SCALE Hosts in RMM

Monitor one or more TrueNAS SCALE hosts directly inside the *RMM → Endpoints* list without installing an agent.

## Where it is in the UI

- *RMM → Endpoints*: each TrueNAS SCALE host appears with a **`TrueNAS`** badge alongside enrolled endpoints and network probes, showing pool, app, disk, and alert counts. The column *Device type* says *Server (VM)* for a virtual machine and *Server (HW)* for real hardware, by the names TrueNAS reports.
- Click **`+ TrueNAS`** in the RMM list toolbar to add additional TrueNAS SCALE hosts (your primary TrueNAS from *Settings → Servers, NAS & Homelab* is included automatically).
- Click any TrueNAS row to open its full host page.

## What it does

- **No agent required**: connects over TrueNAS SCALE's JSON-RPC 2.0 WebSocket API (`/api/current` on 25.04+) using a single session per refresh, falling back to REST `/api/v2.0/...` on older TrueNAS SCALE releases.
- **Host detail card**:
  - **Tiles**, as on the page of a server or workstation: CPU use (with the load, the cores and the temperature), memory use (with the size of the ZFS cache, *ZFS ARC*, which counts as used), the boot pool of TrueNAS itself (a server that doesn't report it shows its fullest pool), alerts, apps and uptime. CPU and memory use need TrueNAS 25.04 or newer; older versions show "—".
  - **Storage pools**: pool status (`ONLINE` / `DEGRADED`), used/free capacity bar, and last scrub state & errors.
  - **Disk health**: drive name, model, serial number, size, type (`HDD` / `SSD`), pool (`boot-pool` for the system's own disks) and temperature (when reported). Long names end in …, and the tooltip shows them whole. Whether a disk is failing is in the alerts of TrueNAS, on the same page.
  - **TrueNAS apps**: app state (`RUNNING` / `STOPPED`), version, update-available indicator, and clickable web portal links.
  - **VMs & containers**: the virtual machines and containers made in TrueNAS itself, with their state, cores, memory and, for the containers of 25.04 and 25.10, their address. Cores and memory are what they were given, not what they use now: TrueNAS doesn't list that. Containers that belong to an app are under *TrueNAS Apps*. "—" means that TrueNAS gave no answer; the API key needs the right to read them, which a read-only administrator has.
  - **Snapshots & replication**: number of snapshots (it counts up to 2,000), the newest snapshot, and replication tasks with direction, status, and errors.
  - **Active alerts**: non-dismissed TrueNAS alerts with severity badges (`CRITICAL`, `WARNING`, `INFO`).
  - **Customer, site & notes**: assign a customer, pick or create a site, and write freeform notes directly on the host page.
- **Long lists**: pools, apps, virtual machines, alerts, disks and replication tasks show 10 at a time. Turn the page with ◀ and ▶, or press *Show All*.
- **Cards**: with the button *Cards* you choose which cards the page shows. The choice is kept in this browser and holds for every TrueNAS host.
- **Caching & refresh**: telemetry is cached for 60 seconds so navigating RMM stays fast; click **Refresh** on a host page to query the NAS live.
- **Customer scoping**: RMM roles limited to specific customers see only TrueNAS hosts assigned to their customers.

## Where the data is kept

- `truenas_hosts.json` (mode `0600`) in the Z9 data folder — stores additional TrueNAS hosts (including API keys) and customer/site/notes metadata for both the primary TrueNAS (`tn_primary`) and added hosts.
- `settings.json` — stores the primary TrueNAS host and API key under `integrations`.

## Limits and hardware testing

- Read-only monitoring: Z9 does not start or stop TrueNAS apps, virtual machines or containers, trigger scrubs, or modify ZFS pools from this page.
- API keys are never returned by read endpoints and are preserved on edit when left empty. A changed address needs the key again.
- Multi-host TrueNAS RMM cards (virtual machines and containers, disks, alerts, snapshots, replication, and customer scoping) have been verified with synthetic TrueNAS payloads. Alerts were also seen from a real server. Live multi-host testing against real TrueNAS SCALE hardware is tracked in [the list of open tests](../TO-TEST.md).

## Program files

- `modules/integrations/z9_truenas_client.py`: Talks to a TrueNAS
- `modules/integrations/z9_truenas_pools.py`: The storage pools of TrueNAS: how full they are and whether they are healthy
- `modules/integrations/z9_truenas_apps.py`: The apps of a TrueNAS, for the containers card and for the TrueNAS on the map
- `modules/integrations/z9_truenas_rmm.py`: TrueNAS hosts in the endpoint list: load, pools, disks, apps, virtual machines, alerts and notes
