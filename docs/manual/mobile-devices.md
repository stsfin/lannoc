# Mobile devices (Away mode)

Phones, laptops and tablets that regularly leave the network can be marked as mobile devices so they show as **Away** when offline instead of raising offline alerts, triggering self-healing rules, or lowering the network health score.

## Where in the UI

- **Single device**: click a device on the map → Device Inspector → **Mobile device**.
- **Bulk & suggestions**: *Settings → Discovery & Networks → Mobile Devices*.

## What it does

- **Suggested mobile devices**: Z9 counts online/offline transitions in `history.json` and lists non-infrastructure devices with at least 4 transitions so you can mark them with one click (*Mobile* or *Mark all suggested*). Z9 never auto-marks devices on its own.
- **Bulk selection**: filter devices by name or IP, tick multiple devices, and choose **Mark selected as mobile** or **Unmark selected**. Changes save immediately to `topology.json` and refresh the map.
- **Away behavior**: when a mobile device goes offline, the map shows an **Away** badge with its last-seen time; offline alerts, offline flow triggers, self-healing rules, and health-score/uptime penalties skip it.

## Where it is kept

| What | Where in the data folder |
|---|---|
| `mobileDevice: true` flag on each marked node | `topology.json` |
| Online/offline transition history used for suggestions | `history.json` |

## What is not supported

- Infrastructure categories (`router`, `wan`, `switch`, `firewall`, `ups`, `ap`) are never suggested automatically, though you can still mark them manually from the device list or inspector.

## Program files

- `modules/map/z9_mobile_devices.py`: Mobile device away-mode helpers and bulk/suggestion routes
