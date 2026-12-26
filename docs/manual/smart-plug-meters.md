# Watts and kWh of smart plugs

## Where in the UI

*Settings → Automation & Power → Smart Plug Power-Cycle Automation → Powered device links*

## What it does today

- **Read a plug**: enter the address of a TP-Link Kasa plug with a meter and click *Read Kasa Meter*. Z9 reads the watts and the total kWh from the plug itself, without the TP-Link cloud.
- **In the list**: a plug that is linked to a device shows its last reading and when it was made. Z9 reads a plug only when you click, so the number can be old.
- **From another program**: `POST /api/v62/smart-plugs/meter-read` also takes a value from elsewhere, with `kind`, `plugId`, `watts` and `kwhTotal`. `GET /api/v62/smart-plugs/meters` gives the last readings of every plug, up to 48 each.

## Where data is stored

- `smart_plug_meters.json` in the data directory: up to 288 readings per plug.
- The links between plugs and devices: `plugLinks` in `v53_war_room.json`.

## Limits

- The page doesn't show the older readings, and the device's own panel doesn't show the watts.
- Newer Kasa and all Tapo plugs use another protocol (KLAP) and can't be read.
- Plugs behind IKEA DIRIGERA or Homey aren't saved here. Their watts are shown on the cards of those hubs.
- Tested with a made-up plug, not yet with a real one.
