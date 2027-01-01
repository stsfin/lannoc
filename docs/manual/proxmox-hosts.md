# Proxmox hosts in RMM

Shows every node of your Proxmox VE hosts and clusters in the endpoint list, without an agent.

## Where it is in the UI

- *RMM → Endpoints*: each node has a row with the badge **`Proxmox`**, its cluster, and how many of its virtual machines and containers run.
- **`+ Proxmox`** above the list adds a host or a cluster. The button is also there when you have no endpoint yet. If you don't see *RMM* at all, turn its tab on in *Settings → MSP & RMM*.
- A click on a row opens the page of the node.

The host you entered under *Settings → Automation & Power → Docker & Proxmox VE Quick-Actions* is in the list by itself. You change or remove that one there.

## Make the API token in Proxmox

1. *Datacenter → Permissions → API Tokens → Add*: choose a user, for example `z9@pve`, and a name. Copy the secret; Proxmox shows it only once.
2. *Datacenter → Permissions → Add → API Token Permission*: path `/`, your token, role **PVEAuditor**. With *Privilege Separation* on, which is the normal setting, the token needs the role itself. That of its user is not enough.

PVEAuditor can only read. In Z9, enter the address (`pve.example.com:8006`), the token ID (`z9@pve!name`) and the secret. One address is enough for a whole cluster.

Proxmox makes its own certificate when it is installed, and Z9 doesn't trust that one. Untick *Check the TLS certificate* for it, or give Proxmox a certificate that your server trusts.

## What it does

- **Tiles**: CPU with the load, memory, the system disk, alerts, virtual machines and containers, and uptime.
- **VMs & containers**: each with its number, state, use of CPU and memory, and uptime. A template has a badge and isn't counted.
- **Storage pools**: every storage of the node that is turned on, and how full it is.
- **Disk health**: model, serial number, size, what SMART says, and for SSDs how much of their life is left.
- **Updates**: the packages that wait, as of the last time Proxmox looked.
- **Failed tasks**: backups and other tasks that failed in the last 24 hours.
- **Active alerts**: a node that is offline, a cluster without a quorum, a storage that can't be reached or is at least 85 % full, a disk that reports a fault, and an SSD with 10 % of its life or less. Z9 works these out from the answers of Proxmox; they are shown here and sent nowhere.
- **Customer, site and notes**: for each node. New nodes start with the customer and site of their host.
- **Device type**: *Server (HW)* or *Server (VM)*, which the processor tells.
- **Cards** hides the cards you don't need, and lists show 10 rows at a time, as on the page of a [TrueNAS host](truenas-rmm.md).

A node that also has the Z9 agent isn't listed twice. Its endpoint gets the badge **`Proxmox`**, and a click on the badge opens this page. Z9 knows it by its address, or by its name if only one node and one Linux endpoint have that name.

The list asks for storage, disks and updates every ten minutes, and for the rest every minute. The page asks every minute, and *Refresh* asks at once.

## Where the data is kept

- `proxmox_hosts.json` in the data folder (mode `0600`): the added hosts with their tokens, and the customer, site and notes of each node.
- `settings.json`: the host of the quick actions.

The secret is never sent to the browser. If you change the address, enter it again.

## Limits and hardware testing

- Nothing is started, stopped or changed from this page. [Quick actions](containers-and-services.md) do that, with a token that may.
- If the token lacks a right, its card says so, and the others still work.
- A role that is limited to some customers sees only their nodes.
- Built after the [Proxmox VE API](https://pve.proxmox.com/pve-docs/api-viewer/) and tested with a synthetic cluster and a synthetic single host. A real one is in [the list of open tests](../TO-TEST.md).

## Program files

- `modules/integrations/z9_proxmox_hosts.py`: Proxmox VE nodes in the endpoint list: several hosts and clusters, one row for each node, and the page of a node with its load, storage, disks, updates, failed tasks, virtual machines and containers
- `modules/integrations/z9_proxmox.py`: Reads nodes, virtual machines and containers from Proxmox
