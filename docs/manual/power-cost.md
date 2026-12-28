# Power cost of servers and racks

What each server and rack costs a month in electricity, on *Stats → Electricity Spot-Price Rack Cost*.

## What it does

- For each device it takes the first of these it finds:
  1. the last reading of the smart plug that is linked to the device ([watts and kWh of smart plugs](smart-plug-meters.md))
  2. the watts that an HPE iLO or Dell iDRAC (Redfish) reported at its last sync
  3. the watts typed for the device in the rack
- For a UPS it adds the watts of its last reading, less the devices behind it that are counted already. It counts a UPS only after you have chosen which devices are behind it; otherwise the same watts would count twice.
- The price is the average of today's spot prices, with your margin and transfer fee.

## What it stores

- Server-wide currency: `currency` in `settings.json` (*Settings → Localization Settings*), used by *Rack Power Cost & Thermal*, *MSP Hardware Asset Register*, *Hardware 3-Year Replacement Forecast*, default rack cabinets, and executive reports, and used as the starting default for new contracts, MSP rates, off-hours power schedules, and idle resource rates
- Region, margin and transfer fee: `v49SpotPrice` and `v41PowerCfg` in the settings
- Watts typed in a rack: with the racks
- Readings of the plugs: `smart_plug_meters.json`
- UPS-to-protected-device mappings: `ups_mappings.json`

## Limits

- Spot prices work only in euros, and only for the Nordic and Baltic countries.
- Dell iDRAC Redfish and UPS/NUT watt accounting have been tested against synthetic devices only.
