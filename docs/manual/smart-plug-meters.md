# Watts and kWh of smart plugs

## Where in the UI

*⚡ Automation → WoL & Boot Sequences → Smart Plug Power-Cycle Automation → Powered device links*

## What it does today

- **Read a plug**: enter the address of a TP-Link plug and click *Read Meter*. Older Kasa plugs need nothing else. Newer Kasa and Tapo plugs need the e-mail and password of your TP-Link account; Z9 uses them only to talk to the plug itself, not to the TP-Link cloud.
- **Read by itself**: Z9 reads the linked plugs every five minutes. Change the minutes or untick the box to stop it.
- **History & device panel**: metered plugs show an inline SVG sparkline with min/avg/max watts and sample count in *Powered device links*, and the panel of the linked device on the map shows a *Smart Plug Power* box with its current watts and kWh.
- **IKEA DIRIGERA & Homey**: whenever IKEA DIRIGERA or Homey syncs (manually or during a scan), any plug reporting watts (`currentActivePower` / `measure_power`) or kWh is automatically recorded here and linked to its map device when mapped. The list shows the name and the room that you gave the plug in the app of the hub, sorted by room. A plug without a name of its own shows the name of the product. After you rename or move one in the app, the list follows at the next sync.
- **From another program**: `POST /api/v62/smart-plugs/meter-read` also takes a value from elsewhere, with `kind`, `plugId`, `watts` and `kwhTotal`. `GET /api/v62/smart-plugs/meters` gives the last readings of every plug (up to 48 samples each) and `GET/POST /api/v62/smart-plugs/meter-config` reads/updates the polling schedule and KLAP credentials.

## Where data is stored

- `smart_plug_meters.json` in the data directory: up to 288 readings per plug.
- `smart_plug_meters_config.json` in the data directory: polling interval and encrypted KLAP password (via `.z9_secrets.key`).
- The links between plugs and devices: `plugLinks` in `v53_war_room.json`.

## Limits

- Kasa TCP 9999, Kasa/Tapo KLAP v2, and DIRIGERA/Homey meter recording have been tested against synthetic plugs and hubs, not yet against physical plugs.

## Program files

- `modules/iot/z9_smart_plug_meters.py`: Watts and kWh of smart plugs with a meter, and their history
- `modules/integrations/z9_tplink.py`: TP-Link plugs (Kasa and Tapo) and the TP-Link cloud
