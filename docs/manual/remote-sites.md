# Other sites: push agent and audit bundles

Bring devices of another site to your map with a small script, or carry the state of a site without internet to your server as a file.

## Where in the UI

- *Settings → Discovery & Networks → Remote Site Push Agent (z9-site-agent.py)*
- *Settings → Alerts, Backups & Reports → Audit Bundles from Sites Without Internet*

## What it does

### Push agent

The agent is a script for a Linux computer at the other site. It reports the devices that this computer has seen on its network.

1. Make an API key in *Settings → Security & API*.
2. Enter a *Site name* and press *Download Agent*. The file holds the address of your server and the name of the site, but not the key.
3. Copy the file to the Linux computer. It needs Python 3.8 or newer.
4. Start it with the key:

```
Z9_API_KEY=<your key> python3 z9-site-agent.py
```

- New devices are put on the map, in a room with the name of the site. Known devices are found by their MAC address first.
- A device that is no longer reported is shown as offline.
- The card lists the agents with the number of their devices and the time of the last report. An agent counts as online for 5 minutes after a report.

These settings are optional. Put them in front of the command, like the key:

| Setting | Meaning |
|---|---|
| `Z9_URL` | Another address of your Z9 server |
| `Z9_SITE` | Another name of the site |
| `Z9_INTERVAL` | Seconds between two reports: 60 if you change nothing, 15 at least |
| `Z9_CA` | File with the certificate authority of your server, if it is your own |
| `Z9_INSECURE=1` | Does not check the certificate of the server. Use it only for a test |

An agent from before 5.41 is called `lannoc-agent.py`, and its settings begin with `LANNOC_`. It goes on working, and a new one [understands these names too](old-names.md).

### Audit bundles

For a site whose Z9 server has no connection to yours.

1. On the server of the site, enter a *Site tag* and press *Export USB Audit Bundle (.json)*.
2. Carry the file to your own server and press *Import USB Audit Bundle*.
3. *View* shows the open tickets, the audit log and the devices of that site. ✕ deletes the bundle.

- A bundle holds the newest 500 lines of the RMM audit log, up to 500 devices, up to 200 open tickets, and the numbers of the dashboard.
- A newer bundle with the same tag replaces the older one. An older one is refused.
- A checksum shows whether the file arrived whole. It does not prove who made the file. The file is **not encrypted**, so keep the USB stick safe.

## Where it is kept

| What | Where |
|---|---|
| Devices from an agent | `topology.json` in the data folder |
| The list of agents | In memory. After a restart it is empty until the next report |
| Imported bundles | The folder `airgap_sites` in the data folder |

## Who can use it

An administrator: an account with the right to change settings. RMM roles that are limited to some customers can't open or make bundles.

## What is not supported

- The agent does not scan; for that, see [Network probes and the scan by a server](network-probes.md). It sees only devices that its computer has exchanged data with a short time ago.
- The agent does not run on Windows, and does not start by itself after a restart of the computer. Set that up in Linux.
- Bundles are only for looking at. Their devices and tickets are not added to yours.

## Program files

- `modules/automation/z9_site_agents.py`: Site agents: a script at another site reports the devices it sees there
- `modules/core/z9_airgap_bundle.py`: Audit bundle of a site without internet: exported there to a USB stick, imported here
