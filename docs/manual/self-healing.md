# Self-healing rules

A rule repairs one thing when a device stays offline: "if the modem is offline for 5 minutes, switch its plug off and on". For more than one step, use the [flow builder](flow-builder.md).

## Where

- **⚡ Automation → Self-Healing Automation Rules**.

## Add a rule

1. Click the first field. It lists the devices of the map, and typing a name, address, room, vendor or serial number narrows the list down. Pick one with the mouse, or with the arrow keys and Enter. If two devices have the same name, Z9 writes the address instead. A device that is not on the map is refused, and [mobile devices](mobile-devices.md) are not in the list.
2. Say how many minutes it has to be offline (1 to 120).
3. Pick the action and what it acts on, then press **＋ Add Rule**.

| Action | What to write next to it |
|---|---|
| Ansible Playbook | The file name of the playbook. It runs for this device only |
| Semaphore / AWX | The ID of the template |
| Smart Plug Cycle | The IP address of a Shelly plug, or a Home Assistant switch such as `switch.modem_plug`. The plug is off for 10 seconds |
| Docker Restart | `container`, or `container@host:port` for another Docker host (port 2375 if you leave it out) |
| Proxmox Reboot | `node/vmid`, or `node/lxc/vmid` for a container |
| Routed Alert | Nothing |

**▶** runs a rule at once, to try it.

## When it runs

- Z9 looks at the state of the devices in the background. The minutes count from when it first sees the device offline, and start over when Z9 is restarted.
- After a run, the same rule waits 15 minutes before it can run again.
- **Mobile devices** never start a rule: they are away often.
- A device that somebody has locked in the War Room is left alone. The rule runs when the lock is gone, if the device is still offline.

## Where it is kept

- `settings.json` in the data folder: `v40SelfHeal`.

## Limits

- 30 rules. A 31st pushes out the oldest.
- A rule can't be edited or paused on the page. Delete it and add it again.
- Z9 has to reach the smart plug while the device is offline. A plug whose Wi-Fi comes from the router that is down can't help.

## Program files

- `modules/automation/z9_self_healing.py`: Self-healing rules: when a device stays offline, restart its container or VM, switch its plug or send an alert
- `modules/automation/z9_automation_locks.py`: War room locks for flows and self-healing: nobody is there to answer a question, so a locked device is left alone
