# Power cost of servers and racks

What each server and rack costs a month in electricity, on *Stats → Electricity Spot-Price Rack Cost*.

## What it does

- For each device it takes the first of these it finds:
  1. the last reading of the smart plug that is linked to the device ([watts and kWh of smart plugs](smart-plug-meters.md))
  2. the watts that an HPE iLO reported at its last sync
  3. the watts typed for the device in the rack
- The price is the average of today's spot prices, with your margin and transfer fee.
- The load of a UPS is not added: it is what the devices behind it use, and they would be counted twice.

## What it stores

- Region, margin and transfer fee: `v49SpotPrice` and `v41PowerCfg` in the settings
- Watts typed in a rack: with the racks
- Readings of the plugs: `smart_plug_meters.json`

## Limits

- Spot prices work only in euros, and only for the Nordic and Baltic countries.
- A plug is read only when you click *Read Kasa Meter*. The cost uses that last reading, however old it is.
- The watts of Dell iDRAC and of a UPS are not used yet.
- Tested with made-up devices only.
