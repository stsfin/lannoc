# Watts and kWh of smart plugs

## Where in the UI

*Settings → Automation & Power → Smart Plug Power-Cycle Automation → Powered device links*

## What it does today

- **Read a plug**: enter the address of a TP-Link Kasa plug (TCP 9999) or a newer Kasa/Tapo plug (KLAP over HTTP 80 with TP-Link account credentials) and click *Read Meter*. Z9 reads the watts and energy total directly from the plug without going through the TP-Link cloud.
- **Scheduled polling**: enable *Auto-poll* and choose an interval in minutes (default 5 min) so Z9 automatically polls linked IP plugs in the background and builds history.
- **History & device panel**: metered plugs show an inline SVG sparkline with min/avg/max watts and sample count in *Powered device links*, and the linked map device's own inspector panel shows a *Smart Plug Power* box with its current watts and kWh.
- **IKEA DIRIGERA & Homey**: whenever IKEA DIRIGERA or Homey syncs (manually or during a scan), any plug reporting watts (`currentActivePower` / `measure_power`) or kWh is automatically recorded here and linked to its map device when mapped.
- **From another program**: `POST /api/v62/smart-plugs/meter-read` also takes a value from elsewhere, with `kind`, `plugId`, `watts` and `kwhTotal`. `GET /api/v62/smart-plugs/meters` gives the last readings of every plug (up to 48 samples each) and `GET/POST /api/v62/smart-plugs/meter-config` reads/updates the polling schedule and KLAP credentials.

## Where data is stored

- `smart_plug_meters.json` in the data directory: up to 288 readings per plug.
- `smart_plug_meters_config.json` in the data directory: polling interval and encrypted KLAP password (via `.z9_secrets.key`).
- The links between plugs and devices: `plugLinks` in `v53_war_room.json`.

## Limits

- Kasa TCP 9999, Kasa/Tapo KLAP v2, and DIRIGERA/Homey meter recording have been tested against synthetic plugs and hubs, not yet against physical plugs.
