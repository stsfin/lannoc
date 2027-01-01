# Hardware warranty

Look up when the warranty of a computer ends, or write the date down yourself.

## Where in the UI

*Settings → MSP & RMM → Hardware Warranty & Serial Lookup (Dell / HP / Lenovo)*

## What it does

- **Look up**: enter the host name and the serial number, choose the maker or *Detect the vendor*, and press *Look up warranty*.
- **By hand**: enter the date the warranty ends and press *Save manual entry*. This works for every maker.
- **Portal ↗** opens the warranty page of the maker. ✕ deletes the entry.
- **Colours**: the list marks warranties that have ended, and those that end within 90 days.
- **Endpoints**: if the serial number belongs to an endpoint in the RMM, the entry is linked to it. The page of the endpoint then shows the warranty.
- **By itself**: endpoints with a known maker and serial number are checked again once a week, if the date is unknown or less than 90 days away.

### Keys of the makers

| Maker | Key |
|---|---|
| Dell | Needed: Client ID and secret of Dell TechDirect |
| HP | Optional: without a key, Z9 tries the public page of HP |
| Lenovo | Optional: without a Client ID, Z9 tries the public page of Lenovo |
| ASUS | None: Z9 tries the public page of ASUS |

The public pages can change at any time, and the look-up then fails. The entry is kept in that case, with the date it had. Enter the date by hand.

## Where it is kept

| What | Where in the data folder |
|---|---|
| Warranties | `hardware_warranties.json` |
| Keys of the makers, as plain text | `warranty_api_config.json` |

A look-up sends the serial number to the maker.

**Turn it off**: *Settings → Security & API → Outside Lookups & Privacy → Hardware Warranty & Serial Lookup*. Z9 then sends no serial number to any maker, neither by itself nor with *Look up warranty*. Dates entered by hand and dates found before stay. It is on at first.

## Who can use it

- An administrator: an account with the right to change settings.
- The RMM role counts too. A role that is limited to some customers sees only their computers.
- The card is hidden when the RMM is off in the [module switches](module-switches.md).

## What is not supported

- *Detect the vendor* guesses from the length of the serial number: 7 characters for Dell, 8 for Lenovo and 10 for HP. If the guess is wrong, choose the maker yourself.

## Program files

- `modules/rmm/z9_hardware_warranty.py`: Hardware warranties: entered by hand or looked up at Dell, HP, Lenovo and ASUS by serial number
- `modules/rmm/z9_rmm_warranty_digest.py`: Warranties of the endpoints: asking the makers, once a week again, and what ends soon
- `modules/map/z9_expiry_calendar.py`: The expiry calendar: certificates, domains, warranties and licences by date
