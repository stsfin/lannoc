# Health score and advisor, NetBrain, outage cause and uptime

What on your network needs a look, what an unknown device probably is, which device caused an outage, and how long the important devices were up.

## Where in the UI

- *Audit → Network Health Score*
- *Audit → Smart Health Advisor & Attack Surface*, with **Power Sim** and **Exec Report**
- *Audit → NetBrain: Device Types & Anomalies*
- *Audit → Outage Cause & Flapping Devices*
- *Stats → Critical Infrastructure Uptime*

## Network Health Score

One number from 0 to 100 for the whole network, made of four parts:

| Part | Points | What counts |
|---|---|---|
| Availability | 40 | How many devices are online. If some are marked as critical, 30 of the points are for them |
| Internet connection | 25 | How much of the time it was up. 4 points less if that is below the level you set for your provider |
| Security audit | 20 | Findings of the VLAN and port audit: 4 points less for each serious one, 1 for each medium one |
| Certificates and other dates | 15 | 6 points less for what has expired, 3 for what is about to, 1 for a warning |

- A part that Z9 has no data for is left out, and the others make up the score.
- [Mobile devices](mobile-devices.md) that are away don't count as offline.
- The number is green from 80 points, yellow from 60 and red below that. Click a part to open its settings.

It is not the grade of the health advisor below, which counts findings in another way. The two can differ.

## Health advisor

The grade starts at 100 points, and each finding takes some away:

| Finding | Points |
|---|---|
| A critical device is offline | 12 |
| Two devices use the same IP address | 8 |
| A device that nobody has approved | 6 |
| A risky open port: Telnet (23), SMB (445), RDP (3389), VNC (5900) or Docker without a password (2375) | 5 for each port |
| Business Mode is on, but no sign-in is required | 5 |
| A switch or router with four or more connections, as a possible single point of failure | 0, a hint only |

- The grades are A+ from 95 points, A from 88, B from 75, C from 60, D from 45, and F below that.
- The card shows the 8 most serious findings. 🎯 shows the device on the map.
- **Exec Report** opens a page to print, with the grade, the number of devices online and up to 15 findings.
- **Power Sim** estimates what stays on in a power cut and for how long. Type the capacity of your UPS in Wh.
  - It assumes that routers, modems, switches, UPSes and all devices marked critical are behind the UPS.
  - The watts are those of the [Rack Designer](rack-designer-and-cables.md). Devices without them count as 12 W, or 25 W for a server, and are marked `~`.

## NetBrain

- **Suggestions**: for devices of unknown type, NetBrain suggests one from the open ports, the name, the maker and a random MAC address. The percentage says how sure it is. **Apply** sets the type on the map. A type that you chose is never questioned.
- **Anomalies**: critical devices that are offline, devices that answer much more slowly than the others, a busy processor (MikroTik RouterOS), and heat (MikroTik SwOS and HPE iLO).
- The card shows up to 8 of each.
- **⚙ Settings** opens *Settings → Local AI & Copilot*, where you switch NetBrain on or off and set *Minimum confidence %* (60 at first).

The badge says who made the suggestions:

1. your own [sidecar](#the-sidecar), if you entered its address
2. otherwise your [local AI](local-ai-and-reports.md), if it is on, for up to 12 unknown devices
3. the built-in rules, for the rest or when the others do not answer

The first two get the names, addresses, makers and open ports of devices. If your AI server is not in your own network, this data leaves it.

### The sidecar

A small server of your own that tells the types with a trained model. Use it when you want better suggestions without an AI server. It runs on any computer with Python 3.8 or newer, also on a small board with an NPU (a chip for such models).

1. Copy the folder `netbrain/` of Z9 to that computer. The Docker image does not have it; take it from GitHub.
2. Start `python3 netbrain_sidecar.py --port 8090` in it, and let it start with the computer.
3. In Z9, open *Settings → Local AI & Copilot → Edge NPU sidecar* and enter `http://<its address>:8090`.

The sidecar has no sign-in. Let only the Z9 server reach its port.

The model learned from typical names, makers and ports of devices, not from anybody's network. On 28 synthetic devices that it had not seen it named 24 right, and the built-in rules 15. When it is not sure enough, the built-in rules answer. It knows these types: router, access point, switch, server, UPS, PC (also phones), smart home, IoT (also cameras and printers) and media.

**Teach it your own devices.** It then knows your names, such as `KASSA-3`:

1. Give the devices on the map their right types, and choose *Export → Download JSON*.
2. Run `python3 z9_device_model.py train --map topology.json` in the folder. It takes less than a minute, and nothing leaves the computer.
3. Start the sidecar again.

The new `z9-device-types.json` holds only numbers, no names. A new copy of the folder replaces it: train again after that.

**On an NPU.** The model is so small that plain Python answers at once. An NPU only makes sense when the board has one anyway.

| Runtime | Make the file | Start |
|---|---|---|
| ONNX Runtime (`pip install onnxruntime numpy`) | `python3 z9_device_model.py export` | `python3 netbrain_sidecar.py --model z9-device-types.onnx` |
| Rockchip NPU (RKNN-Toolkit-Lite2 on the board) | `python3 z9_device_model.py rknn --target rk3588`, on a computer with `rknn-toolkit2` | `python3 netbrain_sidecar.py --model z9-device-types.rknn` |

The badge on the card says what runs the model. The Rockchip way has not been tried on a real board yet.

## Outage cause

When a switch fails, everything behind it goes offline too. This card follows the connections on the map from the router and names the device that is the cause, and those that are only cut off behind it. **Check now** looks again.

It also changes which alerts you get for devices marked **critical**:

- One alert names the cause and what is cut off behind it. Alerts for the devices behind it are held back, if the cause is marked critical too.
- A device that went up or down 4 times in 15 minutes gives one alert in 15 minutes.
- If the device is still offline after 30 minutes, the alert is sent once more. **Seen: do not alert again** prevents that.
- The card lists the alerts that were held back.

## Uptime

- Up to 10 devices: those marked critical first, then the internet connection, modems, routers and servers.
- The figures are for 7 and 30 days. Green is 99.5 % or more, amber 95 % or more, red is less.
- The heatmap has a square for each of the last 30 days, for the first 6 devices. Point at a square to see the percentage.
- Z9 notes every 5 minutes whether a device is online. Time when Z9 was not running does not count.

## Where it is kept

| What | Where in the data folder |
|---|---|
| NetBrain settings | `v52NetBrain` in `settings.json` |
| Alerts held back, and those waiting to be repeated | `alert_correlation_state.json` |
| When devices went up and down | `node_state_events.json` |
| Uptime, 31 days | `status_history.json` |

The grade and the suggestions are worked out each time and not saved.

## Who can use it

Everyone who sees *Audit* and *Stats*. Only an administrator can apply a suggestion, change the NetBrain settings, or mark an outage as seen.

## What is not supported

- The advisor and the outage cause know only what is on the map. A missing connection gives a wrong cause.
- The numbers for alerts (4 times, 15 minutes, 30 minutes) can't be changed on the page.
- An open port is found only by a scan. A good grade does not prove that the network is safe.
- Days in the heatmap are in UTC.

## Program files

- `modules/map/z9_health_score.py`: The health score of the network, with what lowers it
- `modules/automation/z9_health_advisor.py`: The health advisor: what on the network deserves a look, with a grade for what is exposed
- `modules/integrations/z9_netbrain.py`: NetBrain: what an unknown device probably is, and what looks unusual on the map
- `modules/automation/z9_alert_correlation.py`: Finds the one cause behind many alerts, and holds back the rest
- `modules/map/z9_device_uptime.py`: When devices went up and down, and their uptime from that
- `modules/core/z9_status_history.py`: Daily up/down samples per device for the /status page and Live Stats (the 30-day bars and uptime %)
- `modules/map/z9_failover_simulation.py`: What would be cut off if a device or a cable on the map failed
- `modules/map/z9_power_outage.py`: The power outage simulator: what goes dark, and how long the batteries last
