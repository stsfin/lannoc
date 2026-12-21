# Maintenance windows

A maintenance window is a time span when outage and reboot alerts are muted, for planned reboots, firmware updates or patch nights.

## Where

There are two cards, and they edit **the same windows**:

- **Tools → Z9 Control Center Operations Suite → Maintenance & Uptime → Maintenance Windows / Mute Schedules**: a quick form for map devices (name, target, daily or one-time, start, end).
- **RMM → Ops & Radars → Maintenance Windows** (the Maintenance Windows & Alert Silencing Calendar): the full form (scope, recurrence, duration, status-page banner).

A window added or deleted on one card shows on the other.

## What a window has

| Field | Values |
|---|---|
| Scope | **All**, **Customer**, **Site**, **Asset Group**, **Endpoint ID** (RMM endpoints), or **Map device**: an IP address, a map device ID, or a CIDR such as `192.168.50.0/24` |
| Recurrence | **One-off** (start and end time), **Daily**, **Weekly** (weekdays), **Monthly** (day of month) |
| Start time and duration | For recurring windows: a clock time (HH:MM) and a length in minutes (5 to 10,080). A window can run past midnight. |
| Time zone | Recurring windows run on **UTC**, or on the server's **local time**. The quick form in the Operations Suite always uses local time. One-off times without a zone are read as UTC. |
| Mute alerts | On by default. |
| Status-page banner | When on, an active window shows a "Scheduled Maintenance" banner on the public status page. The Operations Suite's quick form leaves it off. |

## What gets muted

- **Map device alerts** (device offline, reboot): muted while an active window with **Mute alerts** on has scope **All**, or scope **Map device** matching the device's IP, its map ID, or a CIDR that contains its IP.
- A window scoped to a **Customer**, **Site**, **Asset Group** or **Endpoint ID** is about RMM endpoints, and does not mute map device alerts.

## Where it is stored

`maintenance_windows.json` in the data folder.

Before this was one store, the Operations Suite card saved its own format (`target`, `mode`, `start`, `end`) into the same file, and every save from it wiped the RMM windows' scope and schedule. Old rows in that format are converted the first time the file is read. They keep their behaviour: daily windows in local time, one-time windows as before, muting on, no banner.

## API

- `GET /api/v56/maintenance-windows`: all windows, each with `active_now`.
- `GET /api/v56/maintenance-windows/active`: the windows active right now.
- `POST /api/v56/maintenance-windows/save`: add, or replace by `id` (admin).
- `POST /api/v56/maintenance-windows/delete` `{ "id": … }` (admin).
- `GET` / `POST /api/noc/maintenance`: the old Operations Suite API, kept for scripts. `GET` adds the old fields (`target`, `mode`, `start`, `end`) to each window. `POST { "windows": [...] }` treats the list as the full set of windows that card made: windows made by the RMM calendar are left alone.

## Not covered by this store

Two other maintenance lists still exist and are separate: the v40 list kept in settings (`v40Maintenance`), and the RMM agent patch windows kept in the RMM agent data.
