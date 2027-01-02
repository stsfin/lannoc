# CMDB: devices, endpoints, racks and cables

One list of everything that Z9 knows, and a page for each item: what it is, what it is connected to, what depends on it, and what has changed.

## Where it is in the UI

- *CMDB* in the sidebar, under *Views*. With the top bar: *Map tools → CMDB*, or *Tools → NOC Utilities*.
- *Open in CMDB* in the panel of a device and of a cable on the map, on the page of an endpoint in RMM, and in the rack designer.
- The IDs in the cable table on the *Rack* page and in the cable book open the page of the cable.
- *Search All* finds items by their ID, serial number or wall jack.

## What it does

- **The list** shows devices, endpoints, racks and cables. Filter by kind, search for an ID, name, serial number, address or port, and click a heading to sort.
  - An endpoint that is linked to a device on the map is one item with it, not two.
  - Internet connections are not items.
- **To check** lists the items with a yellow triangle:
  - The same ID is on two items.
  - The same serial number is on two items. Placeholders of makers, such as *Default string*, do not count.
  - The map has another serial number than the endpoint reports.
  - Something that it refers to is no longer on the map, such as a device in a rack.
- **Without an ID of their own** lists the items that still have only an automatic ID.
- **The page of an item** has these parts:
  - *Details*, with the ID and a QR code that opens this page, or the cable on the map.
  - *Connected to*: cables with their ports, other connections such as Wi-Fi, the rack and the UPS.
  - *What depends on it*: the devices that lose their connection or their power if it fails. A yellow plug stands for power.
  - *History*: changes of the name, address, serial number, ID and status, cables that were added, moved or removed, moves in the rack, entries of the cable book, change records and tickets.

## IDs

- Every item has an automatic ID that never changes: `DEV-…` for devices, `EP-…` for endpoints, `RACK-…` for racks and `CBL-…` for cables. It stays the same if you rename the item or give it another address.
- Give an item an ID of your own, for example the one on your asset label: open its page and click the pencil. For a cable, click *Edit*. Empty the field to return to the automatic ID.
- Z9 refuses an ID that another item already has. On the map, in the field *Cable ID*, it does not refuse one, but lists both items under *To check*.
- The automatic ID still finds the item after you gave it one of your own, so labels that you printed before keep working.
- The address of an item is `/?item=` with its ID. After a sign-in, Z9 opens the item.

## One list of cables

The cables of the map and the entries of the [cable book](rack-designer-and-cables.md) are one list. If an entry and a connection of the map are the same cable, they are shown as one, with the ports from the map and the wall jack, patch panel and room from the cable book. Z9 recognises the same cable in this order:

1. What you have chosen under *Cable on the map* in the window of the cable.
2. The same ID on both.
3. The same switch and port. `4`, `P4` and `Port 04` are the same port.

If Z9 joins two that do not belong together, choose *Not on the map* in the window of the cable.

## Where the data is kept

There is no separate store. Each part stays where it was:

- `topology.json`: devices and cables, and the IDs that you gave them.
- `v45_cable_book.json`: what is written down about cables.
- `rack_cabinets.json`: racks, with their IDs.
- `rmm_agents.json`: endpoints, with their IDs.
- `device-history.json`: the history, up to 60 changes for each item. A removed cable is forgotten after a year.

## Permissions

- Everybody who may see the map sees the list. Endpoints, and tickets in the history, are limited to the customers of the role.
- Only an administrator changes IDs and cables.
- API: `GET /api/cmdb/items`, `GET /api/cmdb/item?ref=ID` and `POST /api/cmdb/item/id`. An [API token](api-tokens.md) needs the area of the map.

## Limits and what is not supported

- *What depends on it* counts what the map shows. A second way to the network that is not drawn is not known, and neither are services such as a database on a server.
- For racks, it shows what is outside the rack. Everything in it fails with it anyway.
- The history of cables, racks, names, serial numbers and IDs starts with the update that brought the CMDB.
- An item that you delete from the map or from RMM is gone from the list.
- For the comparison with another system, see [CMDB sync](cmdb-sync.md).

## Program files

- `modules/map/z9_cmdb_items.py`: The items, their IDs, and what has to be checked
- `modules/map/z9_cmdb_page.py`: The list and the page of an item, and changing an ID
- `modules/map/z9_cmdb_history.py`: What changed on cables and racks
- `modules/map/z9_cable_register.py`: The cables of the map and of the cable book as one list
- `modules/map/z9_device_history.py`: The history of devices, and the file for all changes
