# CMDB: configuration items

One list of everything that Z9 knows and of what you add, with a page for each item: what it is, who is responsible, how it is configured, what it needs, what depends on it, its tickets and incidents, and what has changed.

## Where it is in the UI

- *CMDB → Configuration items* in the sidebar, with an entry for each type that has items.
- With the tabs in the top bar, the CMDB is off at first: most homes do not need it. An administrator turns it on under *Settings → Customization & Modules → Top-Bar & Sidebar Feature Visibility* with *Show the CMDB with the top bar too*. Then it is under *Map tools → CMDB* and *Tools → NOC Utilities*, and in the places below. A QR code with an item opens its page in any case.
- *Open in CMDB* in the panel of a device and of a cable on the map, on the page of an endpoint in RMM, and in the rack designer.
- The IDs in the cable table on the *Rack* page and in the cable book open the page of the cable.
- *Configuration items* on a ticket, and on an incident under *Audit → Incident Timeline & Post-Mortem Log*.
- *Search All* finds items by their ID, name, serial number, wall jack, owner or team.

## What it does

- **The list** shows devices, endpoints, racks, cables and the [items that you add](#items-and-types-of-your-own). Filter by type, search for an ID, name, serial number, address, port, owner or stage, and click a heading to sort. The stage and the owner have a column once an item has them.
  - An endpoint that is linked to a device on the map is one item with it, not two.
  - Internet connections are not items.
- **To check** lists the items with a yellow triangle:
  - The same ID is on two items.
  - The same serial number is on two items. Placeholders of makers, such as *Default string*, do not count.
  - The map has another serial number than the endpoint reports.
  - Something that it refers to is no longer there, such as a device in a rack or an item that it needs.
- **Without an ID of their own** lists the items that still have only an automatic ID.
- **The page of an item** has these parts:
  - *Details*, with the ID and a QR code that opens this page, or the cable on the map.
  - *Responsibility and lifecycle*, *Technical specifications* and *Configuration*: see [below](#owner-stage-specifications-and-configuration).
  - *What it needs*: see [Dependencies](#dependencies).
  - *Purchase and handover*: price, value, supplier and who has it. See [ITAM](itam.md).
  - *Connected to*: cables with their ports, other connections such as Wi-Fi, the rack and the UPS.
  - *What depends on it*: what fails with it. A yellow plug stands for power, and a chain for a dependency that somebody wrote down.
  - *Tickets and incidents*: see [below](#tickets-and-incidents).
  - *History*: changes of the owner, stage, specifications, configuration and dependencies, changes of the name, address, serial number, ID and status, cables that were added, moved or removed, moves in the rack, entries of the cable book, change records and tickets.

## Items and types of your own

Devices, endpoints, racks and cables come into the list by themselves. Everything else you add with *New item*:

| Type | For example |
|---|---|
| *Operating system* | The Linux or Windows on a server |
| *Application* | A mail server or a till program |
| *Database* | The database of a shop |
| *Business service* | What people use in the end, such as the online shop |
| *Cloud resource* | A server, a storage or a network at a cloud provider |
| *SaaS* | A service that you only sign in to, such as card payments or office programs on the web |
| *Computer*, *Monitor*, *Docking station*, *Phone or tablet*, *Accessory*, *Spare part* | Equipment that is not on the map. See [ITAM](itam.md) for who has it and what it is worth |

An item has a name, a customer and a location.

**Types of your own**: press the button with this name for what is missing, such as vehicles, contracts or keys. A type has a name, an icon and, if you like, the names of specifications that each new item starts with. A type can be deleted when no item has it any more.

Deleting an item removes its details, its dependencies and its history. It is also taken out of what other items need. Tickets and incidents stay. If you delete a device from the map, the items that need it are listed under *To check*. The device itself [stays in the list](itam.md#what-stays-when-a-device-is-gone) if something was written down about it.

## Owner, stage, specifications and configuration

Every item has these, also devices, endpoints, racks and cables. Press *Edit* on the card.

- **Responsibility and lifecycle**: the owner, the technical contact, the team and notes. Names of Z9 accounts are offered while you type, but any name can be entered.
  - The stages are *Planned*, *Ordered*, *In storage*, *In use*, *In repair*, *Retired* and *Disposed of*. You set them by hand, and [ITAM](itam.md) sets them when equipment is handed out, taken back or disposed of. Z9 keeps the date of each change and shows since when an item has its stage.
- **Technical specifications**: lines with a name and a value, such as the version or the memory.
- **Configuration**: lines for settings that matter, such as a port or a role.

Specifications and configuration can also have links: to an article in the [knowledge base](knowledge-base.md), or to a web address. That suits longer texts, such as how a server is set up. Somebody who may not read the article sees that there is one, but not its title.

Do not write passwords here. Everybody who may see the CMDB can read these fields. Passwords, license keys and private keys belong in the card *Secrets & TLS certificates* on the same page: only people with a right to their folder can open them. See [Password manager](password-manager.md).

## Dependencies

Z9 knows two things by itself from the map: which devices lose their connection, and which lose their power. What runs on a device you write down:

1. Open the item, for example the online shop, and press *Add dependency*.
2. Choose *Runs on* or *Uses*, and click the item that it needs.

*What depends on it* follows the whole chain. If the shop uses a database that runs on a server, the page of the server shows the database and the shop, and the page of the switch in front of the server shows them too.

Removing a dependency is done with the cross in its line.

## Tickets and incidents

- **Tickets**: *New ticket* on the page of an item opens the form for a ticket with the item in it. On a ticket, *Attach item* adds items, and the cross removes them. Items of another customer than that of the ticket are refused. See [Ticket desk](ticket-desk.md#items-of-the-cmdb).
- **Incidents**: an incident belongs to the devices that went offline, and to the items that somebody attached to it. See [Incident log](incident-log.md#devices-items-and-tickets).

The page of an item shows both, also those of the endpoint that belongs to the device. Finished ones are paler.

## IDs

- Every item has an automatic ID that never changes: `DEV-…` for devices, `EP-…` for endpoints, `RACK-…` for racks, `CBL-…` for cables and `CI-…` for the items that you add. It stays the same if you rename the item or give it another address.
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

**What you write in the CMDB is in a database**: your items and types, and the owner, stage, specifications, configuration and dependencies of all items.

- With [Business Mode](business-mode.md), it is in the database that you chose there, in the table `z9_records`.
- Without it, it is in `data.db` in the data folder, an SQLite database that comes with Z9.

**We strongly recommend an external database before you start**: PostgreSQL, MySQL / MariaDB or SQL Server. Such a database can be backed up and copied to a second server while it runs, and it does not depend on one file on the Z9 server. Z9 says so above the list, and before the CMDB is turned on for the top bar. When you turn Business Mode on or off, or choose another database, Z9 takes your data along. If the old database does not answer, Z9 says that it could not copy it.

If you used a development version that still had the file `cmdb_items.json`, Z9 takes it in by itself. A file with this name that you put into the data folder replaces what is in the database, and is gone afterwards. That is how you put back a [ZIP backup](cloud-backups.md).

What Z9 finds by itself stays in its files:

- `topology.json`: devices and cables, and the IDs that you gave them.
- `v45_cable_book.json`: what is written down about cables.
- `rack_cabinets.json`: racks, with their IDs.
- `rmm_agents.json`: endpoints, with their IDs.
- `device-history.json`: the history, up to 60 changes for each item. A removed cable is forgotten after a year.
- `v57_enterprise.json` and `incidents.json`: which items a ticket and an incident have.

The [off-site backup](backups-and-standby-ha.md) contains all of this. The standby server gets the map, the endpoints, the tickets and what you write in the CMDB, but no racks and no cable book.

## Permissions

The [security groups](accounts.md#who-may-use-the-cmdb-and-itam) decide who may use the CMDB:

- `cmdb:read`: see the list and the pages of the items, search for items, and attach them to tickets and incidents.
- `cmdb:write`: also add, change and delete items, types, details, dependencies and IDs.
- Without one of them, somebody sees no CMDB in the menu, no items in tickets, incidents and the search, and the server refuses the data. Administrators have both.
- What was bought, for how much and who has it is part of [ITAM](itam.md#permissions) and needs `itam:read`.
- Somebody whose [role](rmm-customers-groups-roles.md#roles) or account is limited to some customers sees only what belongs to them: their endpoints, the items with their customer, and the devices of the map with their customer or site. A rack or cable is shown if everything at it is theirs. Only somebody without such a limit changes types.
- Only an administrator edits cables, because these are part of the map.
- API: `GET /api/cmdb/items`, `GET /api/cmdb/item?ref=ID`, and `POST` to `/api/cmdb/item/id`, `/api/cmdb/item/save`, `/api/cmdb/item/details`, `/api/cmdb/item/need`, `/api/cmdb/item/delete`, `/api/cmdb/type/save` and `/api/cmdb/type/delete`. An [API token](api-tokens.md) needs the area of the map.

## In flows

Flows can look up, create and change items, for example to open a ticket for the owner of a server. See [Flow builder](flow-builder.md#good-to-know).

## Limits and what is not supported

- *What depends on it* counts what the map shows, and what is written down. A second way to the network that is not drawn is not known. If an item needs two others, it is listed as failing with each of them, even if one can take over from the other.
- Operating systems, applications, databases and cloud resources are not added by themselves, also not from the list of programs on an endpoint.
- For racks, it shows what is outside the rack. Everything in it fails with it anyway.
- The history of cables, racks, names, serial numbers and IDs starts with the update that brought the CMDB.
- A device or endpoint that you delete from the map or from RMM is gone from the list, unless [something was written down about it](itam.md#what-stays-when-a-device-is-gone).
- For the comparison with another system, see [CMDB sync](cmdb-sync.md).

## Program files

- `modules/map/z9_cmdb_items.py`: The items, their IDs, and what has to be checked
- `modules/map/z9_cmdb_page.py`: The list and the page of an item, and changing an ID
- `modules/map/z9_cmdb_store.py`: Items and types that people add, and the owner, stage, specifications, configuration and dependencies of all items
- `modules/core/z9_data_store.py`: The records in the database: reading, saving, and moving them to another database
- `modules/core/z9_ui_visibility.py`: Whether the CMDB is there with the top bar
- `modules/core/z9_register_rights.py`: Who may read and change the CMDB and ITAM, and what an account sees that has nothing else
- `modules/map/z9_cmdb_edit.py`: Adding and changing them
- `modules/map/z9_cmdb_history.py`: What changed on cables and racks
- `modules/map/z9_cable_register.py`: The cables of the map and of the cable book as one list
- `modules/map/z9_device_history.py`: The history of devices, and the file for all changes
- `modules/rmm/z9_ticket_cmdb.py`: The items of a ticket
- `modules/automation/z9_incident_links.py`: The items and tickets of an incident
