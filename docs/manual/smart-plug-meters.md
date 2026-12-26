# Smart Plug Measured Watts & History

## Where in the UI

- *Settings → Automation & Power → Smart Plug Power-Cycle Automation → Powered device links*

## What it does today

- **TP-Link Kasa local meter polling**: Click **Read Kasa Meter** (or call `POST /api/v62/smart-plugs/meter-read` with `kind: "kasa"`) to query a TP-Link Kasa plug on TCP port `9999` (`emeter.get_realtime`), supporting both Kasa v1 (`power` / `total`) and v2 (`power_mw` / `total_wh`) responses.
- **Watts, kWh, and rolling history**: Each reading is persisted with a timestamp (up to 288 samples per plug) and exposed via `GET /api/v62/smart-plugs/meters`, both per plug and indexed by its linked map device (`byNode`).
- **Live badge on linked plugs**: Linked smart plugs in *Powered device links* show their latest measured watts and total kWh.

## Where data is stored

- Smart plug readings and rolling history: `smart_plug_meters.json` in the data directory.
- Plug-to-device links: `v53PlugLinks` in `settings.json`.

## Limits & untested paths

- Newer TP-Link Kasa/Tapo plugs that use the KLAP / Tapo protocol (instead of local TCP `9999` XOR-JSON) are not yet supported.
- Verified with a local TCP mock Kasa plug and live HTTP tests; not yet tested against a physical Kasa HS110/KP115 plug.
