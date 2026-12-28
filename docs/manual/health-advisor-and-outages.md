# Health advisor, NetBrain, outage cause and uptime

What on your network needs a look, what an unknown device probably is, which device caused an outage, and how long the important devices were up.

## Where in the UI

- *Audit → Smart Health Advisor & Attack Surface*, with **Power Sim** and **Exec Report**
- *Audit → NetBrain: Device Types & Anomalies*
- *Audit → Outage Cause & Flapping Devices*
- *Stats → Critical Infrastructure Uptime*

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

1. your own Edge NPU sidecar, if you entered its address
2. otherwise your [local AI](local-ai-and-reports.md), if it is on, for up to 12 unknown devices
3. the built-in rules, for the rest or when the others do not answer

The first two get the names, addresses, makers and open ports of devices. If your AI server is not in your own network, this data leaves it.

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
