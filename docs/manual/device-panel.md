# The side panel of a device

Click a device on the map, and everything Z9 knows about it opens beside the map: its details, live tests, what other systems report about it, its notes and its history.

## Where in the UI

*Map* → click a device

## What it does

### Details

Name, category, addresses, MAC, maker, room and the other fields are changed here. They are part of the map, so they reach the others when you press *Save*: see [Editing and saving the map](map-editing.md).

- **Mark as Critical Device**: this device gets louder alerts, and counts more in the [health score](health-advisor-and-outages.md#network-health-score).
- **Mobile device**: it may leave the building without an alarm. See [Mobile devices](mobile-devices.md).

### Live Diagnostics

The tests run on the server, not in your browser. If the device has several addresses, choose one first.

| Button | What it does |
|---|---|
| Ping 5x | Five pings: loss and times |
| Port Scan | Tries a list of common ports and shows the open ones |
| DNS | Looks up the name that belongs to the address |
| Traceroute | The way to the device, up to 15 hops |
| SSL Cert | Subject, issuer and expiry of its certificate |
| Speed Test | Measures what its web page delivers, and says whether an iPerf3 server answers on port 5201 |

For a longer measurement, use the [speed and response tests](network-tests.md).

### Boxes that appear when they have something to show

- **Homelab Service Health**: whether the services on the open ports of the device answer, how fast, and when their certificates expire.
- **Readings** of a system you connected, such as SNMP, HPE iLO, a UPS, a MikroTik switch or a router.
- **Host Metrics**: processor, memory, disks and temperature of a server.
- **DHCP & Port Forwarding**, and the **Wi-Fi RSSI Trend** of a wireless device.
- **Docker Containers**, Kubernetes pods and [Ansible playbooks](ansible-cloud-and-dns-blockers.md).
- **UPS / Power (NUT)**: asks a NUT server on port 3493 of the device for status, battery and load.
- **Smart plug**: watts and kWh of the plug that [feeds the device](smart-plug-links.md).
- **RMM**: a link to the endpoint, if the computer has an agent.

### Runbook, Layer-1 & Quick Launch

- **Quick launch**: buttons that open the device over HTTP, HTTPS, SSH, RDP or VNC, with the program your computer uses for that.
- **Cabling**: cable type, length, wall jack and patch port.
- **Recovery notes**: what to do when the device fails, up to 8,000 characters.
- **QR Label**: a label to print. Its code opens Z9 with this device selected.

*Save* in this box writes to the server at once, without the *Save* of the map.

### Device Change History

Changes of IP address, MAC address, open ports, firmware and status that the scans have seen, newest first. The panel shows the last 15.

## Where it is kept

| What | Where in the data folder |
|---|---|
| Details, cabling and recovery notes | `topology.json`, or the Business Mode database |
| Change history, up to 60 changes for each device | `device-history.json` |

## Who can use it

Whoever sees the map can open the panel. Changing the device needs the right to change the map.

## What is not supported

- The recovery notes are not the runbook of the [incident log](incident-log.md). What you write in one doesn't show in the other.
- The port scan tries common ports only, not all 65,535.
- The history holds what a scan noticed. A change between two scans that was undone again isn't in it.

## Program files

- `modules/map/z9_device_runbook.py`: What people write down about one device: its runbook and its cabling
- `modules/map/z9_device_history.py`: What changed on each device: name, addresses, ports and place
- `modules/map/z9_annotations.py`: Notes on the map
- `modules/integrations/z9_metrics_probes.py`: Load and temperature of the devices on the map: which devices are asked and how, and saving the answers
- `modules/automation/z9_power_actions.py`: Waking and switching devices
- `modules/map/z9_diagnostics.py`: Ping, port scan, certificate check, traceroute and name lookup for one device
