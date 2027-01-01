# Disk health, idle servers and golden templates

See worn or failing disks, find servers that do nothing, and check that your endpoints are set up the way you want.

## Where in the UI

- *Stats → SMART Disk, NVMe Wear & RAID Health*
- *Audit → Idle Virtual Machines & Servers*
- *Audit → Golden Device Templates & Config Drift*

## Disk health

- Disks of endpoints with the RMM agent are listed by themselves, marked *RMM*. You see the temperature, the wear, the errors and the hours in use, as far as the disk reports them. A dash means that it is not known.
- For a disk without an agent, type the host, the disk and what you know, and press **＋**. Such a row is marked ✎ and stays as you typed it.
- The number after ⚠️ counts the disks with a warning. A disk gets one when:
  - the wear is 80 % or more
  - it has errors
  - it is 55 °C or hotter
  - its state is, for example, *DEGRADED* or *FAILED*

## Idle machines

Press **Scan Idle Resources**. The list shows:

- **Proxmox machines** that are switched off, or whose processor load was below the limit at the last reading. Hosts are read every 15 minutes. A host without a reading from the last 2 hours is named as one that could not be read.
- **Servers with the RMM agent** whose average load was below the limit during the last 14 days. A server needs a day of data first.

The limit is 2 %. You can change it in the card for each scan.

**Cost**: type what a machine costs a month in the field on its row. For a running server without a price, Z9 works the cost out from its measured power and your electricity price, when it knows both. It never guesses. Below the list is the sum of the known costs.

The scan only reports. It stops and deletes nothing.

## Golden templates

A template says how endpoints should be set up, for one customer or for all:

- **Disk encryption** is on
- **USB storage blocked**
- **Waiting updates, at most** a number you choose
- **Services that must run**, separated by commas

**Check Drift** lists the endpoints that differ, and those where something is not known. A service is known for 7 days after the service list of the endpoint was read.

**Fix now** asks you to confirm, and then sends commands to the endpoints that differ and are online:

- it blocks USB storage (not on Macs yet)
- it installs the waiting updates
- it starts the services that must run

Disk encryption is left for you to do by hand. Endpoints that are offline are skipped: press the button again later.

Z9 also checks all templates every 6 hours. If endpoints differ, it sends an alert, at most once a day, when *Golden Baseline Drift* is ticked in *Settings → Alerts, Backups & Reports → Webhook Alerts*.

## Where it is kept

| What | File in the data folder |
|---|---|
| Disks typed by hand | `v46_smart_disks.json` |
| Monthly prices of machines | `v63_idle_rates.json` |
| Templates | `golden_templates.json` |

## Who can use it

- **Disks**: everyone who sees *Stats* sees the disks typed by hand. The disks of endpoints need an RMM role that may see endpoints. Only an administrator adds or deletes.
- **Idle machines**: everyone who sees *Audit*. A role limited to some customers sees only their servers, and no Proxmox machines. Only an administrator can set prices.
- **Templates**: seeing them needs an RMM role that may see endpoints. Changing and fixing need an administrator whose role may manage agents. **Fix now** also needs a fresh [confirmation](step-up-confirmation.md), and installs updates only if the role may do that.

## What is not supported

- The disk card sends no alerts.
- Virtual machines are judged by one reading, not by an average. Look again at another time before you remove one.
- Idle machines are found on Proxmox and among RMM servers only, not in a cloud.
- Golden templates are for endpoints with the RMM agent. For routers and switches, see [Configuration drift](config-drift.md). For the map, see [Golden Baseline](ipam-and-baseline.md).

## Program files

- `modules/map/z9_disk_health.py`: The health of disks: what the agents report, and disks entered by hand
- `modules/integrations/z9_idle_resources.py`: Machines that hardly do anything, or are switched off but still take up space
- `modules/rmm/z9_golden_templates.py`: Golden endpoint templates: how endpoints should be set up, which are not, and a fix for what Z9 can fix
