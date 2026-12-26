# Power cost of servers and racks

What each server and rack costs a month in electricity, on *Stats → Electricity Spot-Price Rack Cost*.

## What it does

- For each device it takes the first of these it finds:
  1. the last reading of the smart plug that is linked to the device ([watts and kWh of smart plugs](smart-plug-meters.md))
  2. the watts that an HPE iLO or Dell iDRAC (Redfish) reported at its last sync
  3. the watts typed for the device in the rack
- For a UPS/NUT device that reports real power (`ups.realpower` or `ups.realpower.nominal × ups.load`), Z9 attaches its live watts to the UPS map node and adds only the **unaccounted remainder** (`UPS watts − already counted watts of devices mapped behind that UPS`) so devices behind a UPS are never counted twice.
- The price is the average of today's spot prices, with your margin and transfer fee.

## What it stores

- Region, margin and transfer fee: `v49SpotPrice` and `v41PowerCfg` in the settings
- Watts typed in a rack: with the racks
- Readings of the plugs: `smart_plug_meters.json`
- UPS-to-protected-device mappings: `ups_mappings.json`

## Limits

- Spot prices work only in euros, and only for the Nordic and Baltic countries.
- Dell iDRAC Redfish and UPS/NUT watt accounting have been tested against synthetic devices only.
