# Configuration drift

Tells you when a router, firewall, switch, access point or modem no longer is as you approved it.

## Where

**Audit → Config drift alerts.**

## How to use it

1. Schedule a [configuration backup](config-backups.md) for the devices whose configuration you want to watch.
2. Press **Approve Baseline**. The state of now is the approved one.
3. When a device is **Drifted**, the row says what changed. If the change was yours, approve the baseline again.

## What is compared

- the newest saved configuration, without the lines a device writes anew into every export (time of the export)
- the firmware version
- the addresses and the VLAN
- the port forwards

Open ports are not compared: a scan sees them come and go. The *Port-Change & New-Service Diff* card shows those.

## When

- Every 15 minutes, once a baseline is approved, and with **Check**.
- Each change is alerted once. Another change of the same device is alerted again.
- During a maintenance window the alert waits. It follows if the change is still there afterwards.
- A value that becomes known later, such as the first saved configuration, is added to the baseline and is not a change.

## After an update from 5.27.0 or older

The old baseline compared other things and is not used. Approve it again.

## Program files

- `modules/security/z9_config_drift.py`: Config drift: compares routers, firewalls, switches and access points with the state an administrator approved
- `modules/automation/z9_config_backup.py`: The store for saved configurations of devices
