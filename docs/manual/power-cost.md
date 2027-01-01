# Power cost of servers and racks

What each server and rack costs a month in electricity, on *Stats → Electricity Spot-Price Rack Cost*.

## What it does

- For each device it takes the first of these it finds:
  1. the last reading of the smart plug that is linked to the device ([watts and kWh of smart plugs](smart-plug-meters.md))
  2. the watts that an HPE iLO or Dell iDRAC (Redfish) reported at its last sync
  3. the watts typed for the device in the rack
- For a UPS it adds the watts of its last reading, less the devices behind it that are counted already. It counts a UPS only after you have chosen which devices are behind it; otherwise the same watts would count twice.
- The price is the average of today's available spot prices from the selected source, with your margin and transfer fee. Supported sources (each with its own toggle under *Settings → Security & API → Outside Lookups & Privacy*):
  - **spot-hinta.fi** (Nordic & Baltic bidding zones, EUR `c/kWh`)
  - **elecz-api** (40+ countries in native currency and units such as `c/kWh`, `p/kWh`, or `¥/kWh`)
  - **ENTSO-E Transparency** (European bidding zones via XML API with a security token that you have to enter, EUR `c/kWh`)
  - **Octopus Agile** (Great Britain regions A–P, GBP `p/kWh`, averaged from 30-minute slots)
- Hours with no price data from the chosen source are shown as blank (`—`). When spot-hinta.fi gives no live price at all, the card uses the fixed rate from your power cost settings and says so. The other sources then show no price.

## What it stores

- Server-wide currency: `currency` in `settings.json` (*Settings → Appearance & Map → Currency*), used by *Rack Power Cost & Thermal*, *MSP Hardware Asset Register*, *Hardware 3-Year Replacement Forecast*, default rack cabinets, and executive reports, and used as the starting default for new contracts, MSP rates, off-hours power schedules, and idle resource rates
- Region, margin and transfer fee: `v49SpotPrice` in the settings
- Your fixed rate: `v41PowerRateEur` in the settings
- Watts typed in a rack: with the racks
- Readings of the plugs: `smart_plug_meters.json`
- UPS-to-protected-device mappings: `ups_mappings.json`

## Limits

- External electricity price sources (`elecz-api`, ENTSO-E, and Octopus Agile) are switched off by default under *Settings → Security & API → Outside Lookups & Privacy* until enabled.
- Prices are those of today on the server's clock.
- Live fetches against `elecz-api`, ENTSO-E, and Octopus Agile have been verified with synthetic payloads only.
- Dell iDRAC Redfish and UPS/NUT watt accounting have been tested against synthetic devices only.

## Program files

- `modules/map/z9_power_cost.py`: The power the devices on the map use, and its cost
- `modules/iot/z9_spot_price.py`: The electricity spot price: spot-hinta.fi, elecz-api (40+ countries), ENTSO-E (Europe), and Octopus Agile (GB)
- `modules/integrations/z9_ha_power.py`: Power readings from Home Assistant, and the address and token it is reached with
- `modules/map/z9_rack_power.py`: Power, PDU load and heat per rack, from the racks of the Rack Elevation Designer
- `modules/iot/z9_smart_plug_meters.py`: Watts and kWh of smart plugs with a meter, and their history
