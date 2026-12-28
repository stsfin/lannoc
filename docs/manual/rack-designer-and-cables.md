# Rack Designer, Sensors, Cable Book & PoE Planner

Plan 10" and 19" equipment racks, monitor environmental and leak sensors, document patch-panel cabling with printable labels, and plan switch PoE budgets.

## Where it is in the UI

- *Rack → Rack Designer & Power* (or *Show Both*) — multi-cabinet elevation editor, power/BTU estimator, and Dual-PSU A/B failover simulation. (For live switch port control, see [Switch front-panel faceplate](switch-faceplate.md).)
- *Rack* (below the rack view) — **Rack Environmental & Leak Sensor Wall** and **Patch-Panel & QR Cable Label Matrix**.
- *Tools → QR & Cable Print Studio* — **Patch-Panel & Wall-Jack Cable Book** and printable labels.
- *Stats* — **PoE Budget Planner**.

## What it does

- **Rack Designer**:
  - Supports multiple 10" and 19" cabinets from 4U to 48U (preventing shrinking below the highest occupied U).
  - Drag and drop devices between U positions and Front/Rear sides, click a linked device to jump to it on the map, or quick-add from *Switch Port Elevation*.
  - Calculates total watts, BTU/h (`watts × 3.412`), monthly kWh, and monthly/yearly electricity cost from your kWh price.
  - Simulates **Dual-PSU & UPS A/B failover**: assign each slot to `Single PDU-A`, `Single PDU-B`, or `Dual-PSU A+B`, then test *Fail UPS-A* or *Fail UPS-B* to highlight single-corded SPOFs.
  - *HA Power Sync* matches Home Assistant power sensor names against mounted slot labels to fill in watts (click *Save* to keep changes).
- **Rack Power, PDU Load & Heat** (at the top of the *Rack* page):
  - Shows for each saved rack the watts and amps, the load of PDU-A and PDU-B, and the heat. A device with two power supplies counts half on each PDU.
  - Each PDU is assumed to have its own circuit. Without other values in the rack, that is 230 V and 16 A.
  - A PDU turns amber at 80 % and red at 95 %. *If one feed fails* shows the load when the other PDU must carry the devices with two power supplies alone.
  - A temperature is shown only when the map device has a measured value (`inlet_temp_c` or `exhaust_temp_c`) in its metadata.
  - The card counts again when you save a rack or press *Recalculate*. It saves nothing and sends no alerts.
- **Rack Environmental & Leak Sensors**:
  - Up to 60 sensors of type `temp` (°C), `humidity` (%), `leak` (wet/dry), or `door` (open/closed).
  - Reads values from `manual`, Home Assistant (`/api/states`), Shelly Gen1/Gen2+ HTTP JSON, or SNMP (`snmp://community@host[:port]/oid[?div=10]`).
  - Background loop polls configured `ha`/`shelly`/`snmp` sensors every 5 minutes and sends alerts on state changes (`warn`, `critical`, `ok`).
- **QR Cable Label Matrix**:
  - Generated live from wired links in `topology.json` (excluding Wi-Fi, mesh, virtual, VPN, Zigbee, Matter, Thread, and Bluetooth links).
  - Generates deterministic `CBL-` IDs and a 3-column printable sheet with inline SVG QR codes linking directly to each device (`/?node=<id>`).
- **Cable Book**:
  - Manual table for wall jacks, rooms, patch panel ports, switch ports, cable types (`Cat6A`, `Cat6`, `SFP+ DAC`, `OM4 Fiber`), colors, VLANs, and notes, with a 3-column printable label sheet in 31 languages.
- **PoE Budget Planner**:
  - Manual inventory of PoE switches (wattage budget) and connected PoE devices (`802.3af` 15.4 W, `802.3at` 30 W, `802.3bt-60` 60 W, `802.3bt-90` 90 W), flagging switches at ≥ 80% utilization.

## Where the data is kept

- `rack_cabinets.json` — rack cabinets, mounted slots, wattage, and PDU feeds.
- `v52_rack_env.json` — rack sensor definitions and last readings (HA credentials come from `settings.json`).
- `v45_cable_book.json` — manual cable book entries.
- `v46_poe_planner.json` — PoE switches and planned loads.
- The QR Cable Label Matrix has no separate file; it is derived live from `topology.json`.

## Permissions

- Saving racks, sensors, cable book entries, and PoE plans requires an administrator (Admin PIN or Business Mode `settings:write`). No step-up confirmation is required.
- Rack sensors and the PoE Planner are gated by the `rack_ipam` module switch (returning `403` if turned off).

## Limits and what is not supported

- **Manual save in Rack Designer**: Dragging slots, changing the kWh price, or running *HA Power Sync* stays in browser memory until you click *Save* (only quick-adding from Switch Port Elevation auto-saves).
- **PoE Planner is manual**: It does not poll live PoE draw from switches (use the switch faceplate or network device sync for live switch PoE).
- **Rack sensors**: Capped at 60 sensors. Home Assistant polling skips TLS certificate verification (`insecure=True`), and SNMP community strings are stored in plain text in `v52_rack_env.json` (masked in the UI). Real SNMP/Shelly sensor polling has not been tested on physical hardware.
- **Cable Book labels**: Do not include QR codes (use the QR Cable Label Matrix on the *Rack* tab for QR labels). The QR matrix caps printable sheets at 1,000 rows and requires browser pop-ups enabled.
