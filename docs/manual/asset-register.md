# Asset register and replacement forecast

Serial number, price, purchase date and end of warranty for the devices on the map, and what it costs to replace them in the next three years.

## Where in the UI

- *Settings → MSP & RMM → MSP Hardware Asset Register*
- *Stats → Hardware 3-Year Replacement Forecast*

## Asset register

- Choose a device of the map, enter its serial number, purchase date, end of warranty and price, and press *Save*.
- **Dates from elsewhere**: what you have not entered comes from the endpoint and from the warranty that was [looked up at the maker](hardware-warranty.md), if the device is linked to an endpoint. What you enter counts more.
- The card shows the sum of all prices.
- The CSV export has the device, maker, location, serial number, both dates and the price.
- Prices are in the currency chosen in *Settings → Appearance & Map → Currency*. Changing the currency does not convert them.

## Replacement forecast

- The price of a device counts in the year its warranty ends. The forecast covers this year and the next two.
- A warranty that has already ended counts in this year.
- Devices with a price but no end of warranty are counted separately, and are in none of the years.
- Devices with neither are left out.
- The list shows the 20 devices whose warranty ends first.

## Where it is kept

With the device in the map: `topology.json` in the data folder, or the Business Mode database. If you delete the device from the map, its entry stays in [ITAM](itam.md#what-stays-when-a-device-is-gone).

## What is not supported

- The register has only devices of the map. For monitors, phones and other equipment, and for who has what, see [ITAM](itam.md).
- The forecast uses the price you entered. It doesn't count rising prices. What a device is worth today is in [ITAM](itam.md#value-today).

## Program files

- `modules/map/z9_asset_register.py`: The hardware register: serial numbers, purchase and warranty dates of the devices on the map
- `modules/automation/z9_replacement_forecast.py`: Which devices are due for replacement and what that costs
