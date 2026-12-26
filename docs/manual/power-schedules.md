# Off-Hours Power Schedules

Calculate off-hours electricity savings and optionally shut down and wake devices automatically on a weekday/time schedule.

## Where in the UI

- *Settings → Automation & Power → Off-Hours Power Savings Calculator*

## What it does today

- **Savings calculator**: estimates monthly/annual kWh, cost, and CO₂ savings for each schedule.
- **Preview**: clicking *Preview* resolves each target (MAC, hostname, node ID, or RMM agent ID) and shows whether it will use Wake-on-LAN (`wol`), an RMM agent shutdown (`rmm_shutdown`), or be skipped because it is in use — without switching anything.
- **Confirmation to enable**: switching on *Switch devices automatically* (`execute_enabled: true`) or triggering a live run (`dry_run: false`) requires a fresh Step-Up confirmation and writes to the compliance audit log.
- **In-use exceptions**: when *Skip devices in use* is enabled (default), Z9 skips shutting down any device that has an active War Room lock, a signed-in user reported by the RMM agent, or CPU load ≥ 25 %.
- **Background scheduler**: checks active schedules every minute and runs shutdown (via RMM agent `shutdown /s /t 60` on Windows or `shutdown -h +1` on Linux/macOS) at `shutdown_time` and Wake-on-LAN at `wake_time` once per matching weekday.

## Where data is stored

- `v61_green_energy.json` in the data directory.

## Limits

- Scheduled shutdown requires an enrolled Z9 RMM agent on the target; Wake-on-LAN requires a known MAC address and WoL enabled in the target's BIOS/NIC.
- Tested against synthetic agents and WoL packets, not yet against physical endpoints.
