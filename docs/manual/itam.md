# ITAM: assets, stock and software licenses

What you own: what it cost, what it is worth today, who has it, what is on the shelf, and which licenses you bought.

## Where it is in the UI

- *ITAM → Assets* in the sidebar, with *Assets*, *Stock* and *Software licenses*.
- *Purchase and handover* on the page of an item in the [CMDB](cmdb.md).
- With the tabs in the top bar, ITAM is off at first: most homes do not need it. An administrator turns it on under *Settings → Customization & Modules → Top-Bar & Sidebar Feature Visibility* with *Show ITAM with the top bar too*. Then it is under *Tools → NOC Utilities → ITAM*.

## Assets

Every asset is an item of the [CMDB](cmdb.md), so it has an ID, a QR code, tickets, an owner and a history there. The list shows the devices of the map, the endpoints, the racks and the items that you add. Cables, programs, services and cloud resources are left out. Types of your own are in it.

- Buttons above the list show only what is handed out, in storage, overdue, or has a warranty that ends in the next 60 days. A warranty that has ended is red in the list. What is retired or disposed of has a list of its own and is not in *All*.
- The sums at the top are for the rows that you see.
- Click a row to open the page of the item.

### Things without a network address

Press *New item* and choose *Computer*, *Monitor*, *Docking station*, *Phone or tablet*, *Accessory* or *Spare part*. Give each one an entry of its own if you want to know who has it. What you only want to count belongs in the [stock](#stock).

### Purchase

*Edit* on the card *Purchase and handover* has the maker, model, serial number, supplier, invoice number, price, purchase date, end of warranty and years of use.

For a device on the map, the serial number, price and dates are the same as in the [asset register](asset-register.md). You can enter them in either place.

### Hand out, take back and dispose

- **Hand out**: to a person, or to a customer and a place, with the date and, if you like, when it is due back. The stage becomes *In use*. An item that somebody has can be handed straight to the next person. A date that has passed is shown in red in the list. Z9 sends no reminder for it.
- **Take back**: with the date, a note, and the stage it gets: *In storage*, for example, or *In repair*.
- **Dispose of it**: sold, recycled, given away, returned to the supplier, lost or stolen, or destroyed, with the date and a note, such as the number of a receipt. The stage becomes *Disposed of*.

The card lists everybody who had the item, up to 100. The history of the item shows the same with the name of the account that wrote it down.

### What stays when a device is gone

Delete a device from the map or an endpoint from RMM, and its entry stays if something was written down about it. It is then under *To check* in the CMDB until you set its stage to *Retired* or *Disposed of*, or delete it there. If the device comes back, for example from a backup of the map, the entry belongs to it again.

Nothing is kept of devices without a serial number, price, date, stage, owner, specifications or notes.

### Value today

Z9 takes an equal part off the price for every full month since the purchase, until nothing is left after the years of use. These are 3 years. An administrator changes that with *Years of use* above the list, and an item can have a number of its own.

A computer for 1,200 that was bought 12 months ago is worth 800 with 3 years of use. Without a price or a purchase date there is no value. What is retired or disposed of has none either.

Prices are in the currency chosen in *Settings → Appearance & Map → Currency*. This is an estimate, not an entry for your bookkeeping: the rules of your country can differ.

## Stock

For things that are only counted, such as patch cords or mice.

- *New stock item* has a name, a place, a customer, a minimum and a price.
- **−** and **+** take pieces out or put them in, with the date and for whom. You cannot take out more than there are. The clock shows the last bookings.
- The number is red when there are fewer pieces than the minimum.

*Equipment in storage* below it counts the assets with the stage *In storage*, by maker and model.

## Software licenses

- *New license* has the name, the number bought (0 means unlimited), the end date, the price and how often it is paid, the customer and the supplier.
- **Programs**: the names of the programs it is for, one per line, as they are in the list of programs of an endpoint. `*` stands for any text: `Example CAD *` finds *Example CAD 2026*. The field below offers what Z9 found on the endpoints.
- **Who has one**: give a license to a person or to a device.
- **In use** is the larger of two numbers: the endpoints that have the program, and the people and devices that you gave one to. If the license belongs to a customer, only the endpoints of that customer count.

Do not write license keys into the notes. Everybody who may see ITAM can read them.

**Warnings**: once an hour, Z9 checks all licenses. It sends one alert 30 days before a license ends, one 7 days before, and one when it has ended, and one when more are in use than bought. They go out with the switch *Certificates and licenses* of the [alerts](war-room-alerts-and-reports.md), and wait until the quiet hours are over. The end dates are also in the [expiry calendar](https-and-tls-monitoring.md).

## Where the data is kept

In the same database as the CMDB: that of [Business Mode](business-mode.md), or `data.db` in the data folder. **We strongly recommend an external database before you start.** See [where the data of the CMDB is kept](cmdb.md#where-the-data-is-kept). The off-site backup and the standby server get it too.

The serial number, price, purchase date and end of warranty of a device on the map are on the map.

## Permissions

The [security groups](accounts.md#who-may-use-the-cmdb-and-itam) decide who may use ITAM:

- `itam:read`: see the equipment, the stock and the licenses, with prices, suppliers and who has what.
- `itam:write`: also change them, hand out, take back, dispose, book stock, and add or delete equipment.
- Without one of them, somebody sees no ITAM in the menu, and the server refuses the data. Administrators have both.
- **Finance**: put these people in the ready-made group *ITAM*. After the sign-in they see the three pages of ITAM and nothing else of Z9: no map, no endpoints, no settings. On the page of a device they see its purchase, price, who has it, and its history, but no addresses, connections or tickets.
- An account that is limited to some customers sees only their equipment, stock and licenses.
- Only an administrator changes the years of use for all equipment.
- API: `GET /api/itam/assets`, `GET /api/itam/stock` and `GET /api/itam/licenses`, and `POST` as listed in the [API reference](api-reference.md).

## Limits and what is not supported

- Programs are known only for endpoints with the agent, and only by their names. A license that belongs to an account, not to a computer, is counted by whom you gave it to.
- Z9 does not ask a maker or a shop how many licenses you have.
- Only equal parts are taken off the price every month. Other ways of depreciation are not supported.
- There is no import from a spreadsheet, and no signature when something is handed out.

## Program files

- `modules/map/z9_itam_assets.py`: Purchase, value, who has it, and how it was disposed of
- `modules/map/z9_itam_stock.py`: The stock
- `modules/map/z9_itam_licenses.py`: Licenses, what is in use, and the warnings
- `modules/core/z9_data_store.py`: The records in the database
- `modules/core/z9_register_rights.py`: Who may read and change ITAM, and what an account sees that has nothing else
- `modules/core/z9_ui_visibility.py`: Whether ITAM is there with the top bar
