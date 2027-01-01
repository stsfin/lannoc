# Maintenance windows

A maintenance window is a time span when outage and reboot alerts are muted, for planned reboots, firmware updates or patch nights.

## Where

There are three cards, and they edit **the same windows**:

- **Tools → Z9 Control Center Operations Suite → Maintenance & Uptime → Maintenance Windows / Mute Schedules**: a quick form for map devices (name, target, daily or one-time, start, end).
- **Settings → Alerts, Backups & Reports → Planned Maintenance Windows**: one-time windows for a device or room by name (target, reason, start, end). It lists the one-time windows that cover map devices. An empty start means "from now", an empty end means "until deleted".
- **RMM → Ops & Radars → Maintenance Windows** (the Maintenance Windows & Alert Silencing Calendar): the full form (scope, recurrence, duration, status-page banner).

A window added or deleted on one card shows on the others.

## What a window has

| Field | Values |
|---|---|
| Scope | **All**, **Customer**, **Site**, **Asset Group**, **Endpoint ID** (RMM endpoints), **Map device**: an IP address, a map device ID, or a CIDR such as `192.168.50.0/24`, or **Name** (set by the Planned Maintenance Windows card): a device's name, its room, its IP or its ID, case ignored |
| Recurrence | **One-off** (start and end time), **Daily**, **Weekly** (weekdays), **Monthly** (day of month) |
| Start time and duration | For recurring windows: a clock time (HH:MM) and a length in minutes (5 to 10,080). A window can run past midnight. |
| Time zone | Recurring windows run on **UTC**, or on the server's **local time**. The quick form in the Operations Suite always uses local time. One-off times without a zone are read as UTC. |
| Mute alerts | On by default. |
| Status-page banner | When on, an active window shows a "Scheduled Maintenance" banner on the public status page. The Operations Suite's quick form leaves it off. |

## What gets muted

- **Alerts of the map** (device offline, reboot and the others): muted while an active window with **Mute alerts** on has scope **All**, scope **Map device** matching the device's IP, its map ID, or a CIDR that contains its IP, or scope **Name** matching the device's name, room, IP or ID.
- **Tickets for endpoint alerts**: while a window for the endpoint (**All**, its customer, site or asset group, or the endpoint itself) mutes alerts, Z9 opens no helpdesk ticket for its alerts. If the alert is still there afterwards, the ticket follows. Critical alerts and a user's request for help get their ticket at once.
- Maintenance time still counts toward SLA uptime: no uptime figure leaves it out.

## Who else reads the windows

- **Automation flows**: the **Maintenance Check** step takes its fail branch while a window covering its target is running, muting or not.
- **Config drift** (Audit): a drifted device is marked suppressed while a window covering it is running, and no alert is sent. If the change is still there afterwards, the alert follows. Before, any window ever made for it hid its drift for good.
- **Status pages**: the built-in status page lists one-time map windows that are running or still to come, but only those for all devices or for a device that the page shows. The MSP status pages list windows with the banner on that are running or start within 7 days, filtered by customer.
- **RMM agent schedule**: an agent's upcoming runs list the windows that cover it (by customer, site, group, agent or all) in the next 7 days.
- **Executive report**: counts the windows running now.
- A window scoped to a **Customer**, **Site**, **Asset Group** or **Endpoint ID** is about RMM endpoints, and does not mute map device alerts.

## Where it is stored

`maintenance_windows.json` in the data folder.

Before this was one store, the Operations Suite card saved its own format (`target`, `mode`, `start`, `end`) into the same file, and every save from it wiped the RMM windows' scope and schedule. Old rows in that format are converted the first time the file is read. They keep their behaviour: daily windows in local time, one-time windows as before, muting on, no banner.

## API

- `GET /api/v56/maintenance-windows`: all windows, each with `active_now`.
- `GET /api/v56/maintenance-windows/active`: the windows active right now.
- `POST /api/v56/maintenance-windows/save`: add, or replace by `id` (admin).
- `POST /api/v56/maintenance-windows/delete` `{ "id": … }` (admin).
- `GET /api/v40/maintenance`, `POST /api/v40/maintenance` `{ target, reason, start, end }` and `POST /api/v40/maintenance/delete` (admin): the Planned Maintenance Windows card.
- `GET` / `POST /api/noc/maintenance`: the old Operations Suite API, kept for scripts. `GET` adds the old fields (`target`, `mode`, `start`, `end`) to each window. `POST { "windows": [...] }` treats the list as the full set of windows that card made: windows made by the RMM calendar are left alone.

## Moved from older versions

At startup, two older lists are moved into `maintenance_windows.json` once, keeping their IDs, and removed where they were:

- **Planned Maintenance Windows** from `settings.json` (`v40Maintenance`): one-time windows with scope **Name** (or **All** for `*`), local times converted to UTC. Before the move these never muted alerts, although the card said they did; now they do, unless one was saved with alert muting off.
- **RMM agent weekly windows** from the RMM agent data (`maintenance_windows`): weekly windows on local time, scoped to their customer (or all), with alert muting **off** (they never muted alerts) and the status-page banner on (MSP status pages listed them).

The agent API (`/api/v56/rmm-agent/maintenance-windows`, no screen uses it) keeps its old fields (`days`, `start_hour`, `end_hour`, `customer_id`) and reads and writes this store. A save needs `days` as a list of day names (`Mon` … `Sun`); `start_hour` and `end_hour` are whole hours from 0 to 23 and default to 2 and 5 when left out.

## Program files

- `modules/rmm/z9_maintenance.py`: Maintenance windows, and the alerts they mute
- `modules/rmm/z9_rmm_maintenance_windows.py`: Maintenance windows of endpoints
