# CMDB Sync (NetBox, Snipe-IT and Atlassian JSM Assets)

## Where in the UI

- *Settings → Integrations → NetBox & Snipe-IT CMDB Sync*
- *Settings → Integrations → Atlassian JSM Assets*

## What it does today

- **Compare**: Fetches devices from NetBox (`/api/dcim/devices/`), Snipe-IT (`/api/v1/hardware`), or Atlassian JSM Assets (`/object/aql`) and compares them against the Z9 map by serial number, IP address, or name, listing devices found in both systems, only on the map, or only in the CMDB.
- **Per-category device type mapping (NetBox & Snipe-IT)**: Click **Load Types** to fetch live device types and roles from NetBox, or asset models and status labels from Snipe-IT, and assign a specific pair to each Z9 device category (`router`, `switch`, `ap`, `server`, `nas`, `workstation`, `printer`, `camera`, `iot`, `ups`, `vm`, `other`). Categories left on *Default* fall back to the first matching entry returned by the remote CMDB.
- **Preview & send chosen devices**: Click **Send Devices…**, tick the map devices to send, and click **Preview** to see which devices will be created, which fields will be updated, and which fields are protected because someone edited them directly in the CMDB since Z9 last pushed them. Click **Confirm & Send** (requires a fresh Step-Up confirmation) to apply.
- **NetBox IP address assignment**: When creating a new device in NetBox that has an IP address on the map, Z9 creates a `mgmt0` interface, creates the `/32` (IPv4) or `/128` (IPv6) address in NetBox IPAM assigned to that interface, and sets `primary_ip4` or `primary_ip6` on the device. If IP creation fails, the device is still created and the warning is reported.
- **Remote-edit protection**: Z9 stores the last-pushed field values per device. On later pushes, if a field (`name`, `serial`, `notes`) was changed directly in the CMDB, Z9 skips that field and never overwrites it.

## Where data is stored

- NetBox / Snipe-IT settings and per-category mappings: `v49Cmdb` in `settings.json` (API token is masked on read).
- Atlassian JSM Assets settings: `v50JsmAssets` in `settings.json`.
- Per-device push baselines (used for remote-edit protection): `cmdb-push-state.json` in the data directory.

## Limits & untested paths

- Push, per-category mapping, and NetBox IP assignment are verified against a local mock HTTP server in automated tests, not yet against live NetBox, Snipe-IT, or Atlassian JSM Assets instances.
- NetBox IP assignment runs on device creation only; it does not update or delete existing IPAM addresses on later updates.
