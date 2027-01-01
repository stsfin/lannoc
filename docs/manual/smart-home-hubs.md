# Smart Home Hubs & Zigbee/Matter Sub-Maps

Connect IKEA DIRIGERA, Philips Hue Bridge, Athom Homey / Homey Pro, and Home Assistant to sync smart-home hubs and devices onto your map, inspect them in dedicated Zigbee and Matter sub-maps, and publish Z9 status sensors to Home Assistant. (For smart plug power-cycling and watt meters, see [Smart plug power-cycle](smart-plug-links.md) and [Watts and kWh of smart plugs](smart-plug-meters.md).)

## Where it is in the UI

- *Settings → Smart Home & IoT* — cards for **IKEA DIRIGERA**, **Philips Hue Bridge**, **Athom Homey / Homey Pro**, and **Home Assistant**.
- *Topbar → Sync ▾* — *Sync IKEA*, *Sync Hue*, and *Sync Home Assistant* (shown when each integration is configured; Homey syncs from its Settings card or during status scans).
- *IoT* top-level tab — **Zigbee & Matter Devices** table with battery, status, protocol/hub, room, and state summary, plus *Open Zigbee Sub-Map* and *Open Matter Sub-Map* buttons.
- *Rack → Rack Designer & Power* — *HA Power* reads Home Assistant watt/kW sensors to populate rack device wattage.

## What it does

- **Shared Hub Placement & Sync**:
  - Creates the hub node next to the router if missing and syncing to the map is on in its card, then places new child devices room-by-room without overlapping existing cards or moving existing nodes.
  - Sub-devices that disappear from a hub stay on the map and are marked offline (recording history and firing critical-device or baseline-drift alerts if enabled).
  - *Remove Synced Sub-Devices* (*Remove Synced HA Nodes* for Home Assistant) deletes child nodes and links while keeping the hub summary. It also switches off the syncing to the map (for Home Assistant the auto-sync), so the next scan does not immediately re-add them.
  - Enabled hubs with *Auto-sync during status scans* (IKEA and Hue: *Auto-sync during Check Online Status scans*) are polled automatically during status scans.
- **IKEA DIRIGERA**:
  - Local HTTPS (`:8443`) with 2-step OAuth2 PKCE + physical hub button pairing (60 s button window).
  - Joins multi-part sensors/controllers sharing a `relationId` into one node, detects Zigbee/Matter/Wi-Fi, reads battery %, room, firmware, and live state (On/Off, dimming %, °C, % RH, PM2.5, CO₂, lux, W, Open/Closed, Motion, Leak, Blinds, Fan), and records plug watts to `smart_plug_meters.json`.
- **Philips Hue Bridge**:
  - Discovers bridges via `discovery.meethue.com` with local SSDP fallback, pairs via the physical Link button (`POST /api`), and reads CLIP API v2 over HTTPS (`:443`) for devices, rooms, lights, connectivity, battery, motion, contact, and temperature sensors (tagged `zigbee`).
- **Athom Homey / Homey Pro**:
  - Local REST API (Bearer token) reading zones, devices, inferred transport (`matter`, `zigbee`, `zwave`, `thread`), battery %, temperatures, and power/energy meters (recorded to `smart_plug_meters.json`).
- **Home Assistant**:
  - Local REST API (Long-Lived Access Token) syncing `climate.*` thermostat entities and matching `sensor.*` battery entities, reading room names via `/api/template` (stops asking after one refusal and falls back to keyword matching).
  - *Push Z9 Sensors* publishes 5 entities to Home Assistant: `sensor.lanmap_online_nodes`, `sensor.lanmap_offline_nodes`, `sensor.lanmap_total_nodes`, `sensor.lanmap_wan_mbps`, and `binary_sensor.lanmap_wan_connected`.
  - *Matter / Thread mDNS Scan* sends passive UDP multicast PTR queries (`224.0.0.251:5353`, 1.5 s) for `_matter._tcp.local` and `_meshcop._udp.local`.
  - *HA Power Sensors* reads up to 150 `sensor.*` entities in `W`/`kW` (`device_class == "power"`, 0–50,000 W) for the Rack Designer.

## Where the data is kept

- `settings.json` — `dirigera`, `hue`, `homey`, and `homeAssistant` (tokens/app keys stay on the server; read endpoints return only `hasToken`/`hasAppKey`).
- `topology.json` — hub summaries, child nodes (`dirigeraId`, `hueId`, `homeyId`, `haEntityId`, `protocol`, `batteryPct`), and `zigbee`/`matter`/`wifi` links.
- `smart_plug_meters.json` — plug watt/kWh readings recorded during DIRIGERA and Homey syncs.

## Permissions

- All smart-home hub routes are gated by the `iot` module switch (`403` when off).
- Pairing, discovering, testing, syncing, publishing HA sensors, and removing synced sub-devices require an administrator (an account with the right `settings:write`). No step-up confirmation is required.

## Limits and what is not supported

- **Home Assistant syncs `climate.*` only**: *Sync Home Assistant* pulls thermostats and matched battery sensors, not all HA lights, switches, or entities. Reading room areas (`/api/template`) and publishing Z9 sensors require a Home Assistant administrator token.
- **Hue Bridge v1 unsupported**: Requires Hue Bridge v2 with HTTPS CLIP API v2.
- **Homey transport**: Wi-Fi, cloud, and virtual Homey devices have an empty protocol field because Homey's API does not expose their transport.
- **TLS & mDNS**: Hub connections default to `verify_ssl=False` for self-signed local certificates. Matter/Thread mDNS discovery requires host-network access in Docker and does not cross routed VLANs without an mDNS reflector.
- **Real-hardware coverage**: Live hub pairing and sync depend on physical hubs on the LAN; automated tests verify parsers and map placement with synthetic payloads.

## Program files

- `modules/iot/z9_smart_home_routes.py`: The addresses of the smart home hubs (`/api/dirigera`, `/api/hue`, `/api/homey`, `/api/ha`)
- `modules/iot/z9_hub_map.py`: How the smart home hubs put their devices on the map
- `modules/iot/dirigera_client.py`: Talks to the IKEA DIRIGERA hub
- `modules/iot/hue_client.py`: Talks to the Philips Hue Bridge
- `modules/iot/homey_client.py`: Talks to a Homey
- `modules/iot/ha_client.py`: Talks to Home Assistant, and finds Matter and Thread devices
- `modules/integrations/z9_homekit.py`: Apple HomeKit accessories over IP (HAP)
