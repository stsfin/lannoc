# Quarantine (Router & Wi-Fi Blocking)

Preview, block, verify, and unblock a device by IP or MAC address on configured UniFi controllers and MikroTik RouterOS firewalls.

## Where in the UI

- *Audit → Quarantine list*
- Automation flow block: *Add to quarantine list* (`act_quarantine`)

## What it does today

- **Preview**: `POST /api/v50/quarantine/preview` resolves the target IP/MAC against the map and lists every configured UniFi controller or MikroTik RouterOS firewall that can block it, without changing anything.
- **Block & Verify**: with *Block on router/Wi-Fi* checked (behind Step-Up confirmation), Z9 sends:
  - **UniFi**: `POST /api/s/{site}/cmd/stamgr` (`block-sta` by MAC), then reads `/api/s/{site}/rest/user` to confirm `blocked: true`.
  - **MikroTik RouterOS**: adds the IP to `/rest/ip/firewall/address-list` (`list=z9-quarantine`), then reads the list back to confirm the entry exists.
- **Honest status**: a device is marked **Blocked** only after at least one enforcer verifies the block; otherwise it is marked **Listed only** (and the flow block takes its `fail` branch).
- **Rollback**: clicking *Unblock* (behind Step-Up confirmation) sends `unblock-sta` on UniFi and deletes the `z9-quarantine` address-list entry on RouterOS, verifying removal.

## Where data is stored

- `v50_quarantine.json` in the data directory (records, verification status, and audit trail in `compliance_audit.jsonl`).

## Limits

- RouterOS requires a firewall filter rule dropping traffic matching `src-address-list=z9-quarantine` (Z9 manages the `z9-quarantine` address list, not your custom filter chain order).
- Tested against synthetic UniFi and RouterOS endpoints, not yet against physical hardware.
