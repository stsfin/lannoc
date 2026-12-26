# Power Cost Breakdown (Spot Price & Measured Meters)

## Where in the UI

- *Stats → Power Cost & Spot Price*
- *Settings → Energy / Spot Price*

## What it does today

- **Measured meter priority per device**: Calculates monthly kWh and cost per device and per rack using:
  1. **Smart plug meter** linked to the device (`smart_plug_meters.json` + `v53PlugLinks`),
  2. **HPE iLO** (`node.ilo.powerWatts`),
  3. **Dell iDRAC / Redfish** (`node.idrac.powerWatts` / `node.redfish.powerWatts` / `node.bmc.powerWatts`),
  4. **Rack slot typed watts** (`rack_cabinets.json`), as fallback when no live meter is available.
- **UPS / NUT anti-double-counting**: When a UPS reports `ups.realPowerW`, Z9 subtracts the watts of any already-counted devices behind that UPS (`upsNodeId` or topology links) and adds only the unmetered remainder. If other measured devices exist and none are explicitly linked to the UPS, the UPS load is skipped so it never double-counts.

## Where data is stored

- Spot price region, margin, and transfer fees: `v49SpotPrice` and `v41PowerCfg` in `settings.json`.
- Rack slot rated watts: `rack_cabinets.json` in the data directory.
- Smart plug meter readings: `smart_plug_meters.json` in the data directory.

## Limits & untested paths

- Live Dell iDRAC Redfish watts polling and live map node wattage badges are not yet wired to physical Dell iDRAC hardware; calculation and anti-double-counting are verified with synthetic topologies and unit tests.
