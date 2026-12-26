# Off-Hours Power Schedules

## Where in the UI

- *RMM → Enterprise Ops → Green Energy / Power Schedules* (and `/api/v61/green-energy/*`)

## What it does today

- **Savings calculator**: Calculates off-hours per day, monthly and annual kWh, electricity cost (using either the global power rate or a per-schedule rate), and estimated CO₂ savings for a list of targets, days of the week, and shutdown/wake times.
- **Preview & Step-Up gated switching**:
  - `dry_run: true` previews every target without switching anything.
  - Turning on automatic switching (`auto_switch: true`) or triggering a live run (`dry_run: false`) requires a fresh Step-Up confirmation (`switch_and_power`).
  - **Wake** resolves each target's MAC address (directly or from the topology) and sends a Wake-on-LAN magic packet.
  - **Shutdown** skips targets in `exempt_targets`, targets protected by a War Room lock, and targets marked `inUse` (when `skip_in_use` is on). For eligible targets with an enrolled online RMM agent (`remote_exec` enabled), Z9 queues an OS shutdown command (`shutdown /s /t 30` on Windows, `shutdown -h now` on Linux/macOS); targets without an eligible agent are reported as `skipped_no_method`.
- **Background scheduler**: A background watcher checks armed (`enabled` + `auto_switch`) schedules every 30 seconds and triggers matching weekday `shutdown_time` / `wake_time` windows at most once per minute.

## Where data is stored

- Schedules, exception lists, and last-run results: `v61_green_energy.json` in the data directory.

## Limits & untested paths

- Verified with synthetic Wake-on-LAN and shutdown mocks over live HTTP; not yet tested against live physical hosts on a scheduled overnight cycle.
