# Rack Designer, Sensors, Cable Book & PoE Planner

Plan 10" and 19" equipment racks, monitor environmental and leak sensors, document patch-panel cabling with printable labels, and plan switch PoE budgets.

## Where it is in the UI

- *Rack → Rack Designer & Power* (or *Show Both*) — multi-cabinet elevation editor, power/BTU estimator, and Dual-PSU A/B failover simulation. (For live switch port control, see [Switch front-panel faceplate](switch-faceplate.md).)
- *Rack* (below the rack view) — **Rack Environmental & Leak Sensor Wall** and **Patch-Panel & QR Cable Label Matrix**.
- *Tools → QR & Cable Print Studio* — **Patch-Panel & Wall-Jack Cable Book** and printable labels.
- *Stats* — **PoE Budget Planner**.

## What it does

- **Rack Designer**:
  - Supports multiple 10" and 19" cabinets from 4U to 48U (preventing shrinking below the highest occupied U).
  - Drag and drop devices between U positions and Front/Rear sides, click a linked device to jump to it on the map, or quick-add from *Switch Port Elevation*.
  - Calculates total watts, BTU/h (`watts × 3.412`), monthly kWh, and monthly/yearly electricity cost from your kWh price.
  - Simulates **Dual-PSU & UPS A/B failover**: assign each slot to `Single PDU-A`, `Single PDU-B`, or `Dual-PSU A+B`, then test *Fail UPS-A* or *Fail UPS-B* to highlight single-corded SPOFs.
  - *HA Power* matches Home Assistant power sensor names against mounted slot labels to fill in watts (click *Save* to keep changes).
- **Rack Power, PDU Load & Heat** (at the top of the *Rack* page):
  - Shows for each saved rack the watts and amps, the load of PDU-A and PDU-B, and the heat. A device with two power supplies counts half on each PDU.
  - Each PDU is assumed to have its own circuit. Without other values in the rack, that is 230 V and 16 A.
  - A PDU turns amber at 80 % and red at 95 %. *If one feed fails* shows the load when the other PDU must carry the devices with two power supplies alone.
  - A temperature is shown only when the map device has a measured value (`inlet_temp_c` or `exhaust_temp_c`) in its metadata.
  - The card counts again when you save a rack or press *Recalculate*. It saves nothing and sends no alerts.
- **Rack Environmental & Leak Sensors**:
  - Up to 60 sensors of type `temp` (°C), `humidity` (%), `leak` (wet/dry), or `door` (open/closed).
  - Reads values from `manual`, Home Assistant (`/api/states`), Shelly Gen1/Gen2+ HTTP JSON, or SNMP (`snmp://community@host[:port]/oid[?div=10]`).
  - Background loop polls configured `ha`/`shelly`/`snmp` sensors every 5 minutes and sends alerts on state changes (`warn`, `critical`, `ok`).
- **QR Cable Label Matrix**:
  - Generated live from the cables of the map and of the cable book, as [one list](cmdb.md#one-list-of-cables), without virtual machines, VPNs, Zigbee, Matter, Thread and Bluetooth. A Wi-Fi or mesh connection counts as a cable when it has a port number, or a switch at one end.
  - A printable sheet with 3 columns: the ID of each cable, both ends and a QR code.
- **Cable IDs**:
  - Every cable has one. Z9 makes it from both ends (`CBL-1A2B3C`), or you enter your own, for example `SW123`: click the connection on the map and fill in *Cable ID*. An empty field shows the automatic ID in grey.
  - The ID stays with the cable. If you plug it in elsewhere and move the connection on the map, the label is still right. If you delete the connection and draw a new one, that is a new cable.
  - Entries of the cable book have an ID too (`CB-…` or your own).
  - The code on a label opens the connection on the map. For a cable that is only in the cable book, it opens its page in the [CMDB](cmdb.md). In the Android app it opens the device at the far end.
- **Cable Book**:
  - Shows every cable: those of the map, and those that you write down with *New cable*. Click the pencil to add wall jack, room, patch panel port, type, color and notes, also to a cable of the map.
  - An entry with the same ID or the same switch port as a cable of the map is joined with it. See [One list of cables](cmdb.md#one-list-of-cables).
  - The bin deletes what is written down. A cable of the map stays there.
  - *Print Labels* makes a 3-column sheet in 41 languages, with ID and QR code, for the cables with an entry.
- **Label for one cable** (*Tools → QR & Cable Print Studio*, template *Patch-Cord Wrap Cable Tag*):
  - *Find a cable on the map or in the cable book* searches by cable ID, device, port, wall jack and room, and fills in the label with its QR code. Without a link of its own the label has no code.
  - The same search is in [3D Tags](3d-tags.md), for tags and sleeves from a 3D printer.
- **Label for one asset** (*Tools → QR & Cable Print Studio*, template *Device Asset QR Sticker*):
  - *Find an asset on the map or in RMM* searches by name, IP or MAC address, serial number, maker, model, room, site and customer. Click an asset, or press Enter for the first one. Name, address, room, serial number and QR code are filled in, and you can still change them before you print.
  - An endpoint that is linked to a map device, or has the same name or MAC address, is one entry with the badge *RMM*. The code opens the map device.
  - An endpoint that is not on the map gets a code of its own (`/?node=rmm:<id>`). It opens the endpoint in RMM. If you link it to a map device later, the Android app shows that device. After a new enrollment the endpoint has another id: print a new label.
  - Endpoints are listed only if your RMM role may see them.
  - The code contains the address under which you have opened Z9. Open it under the address that others use too, not as `localhost`.
  - *Print All Device Asset QR Stickers* prints all devices of the map, without endpoints that are only in RMM.
- **DYMO label printer** (*Tools → QR & Cable Print Studio*): a printer in the network, or at a Linux server, prints from any browser: see [Label printers](label-printers.md). For a printer at your own computer there is DYMO Connect:
  - How it works: your browser hands the label to the *DYMO Connect* app on the same computer, and the app prints it. The Z9 server never talks to the printer, so it can run anywhere, also on Linux or in Docker.
  - What you need: a computer with Windows or macOS, the printer connected to it, [DYMO Connect](https://www.dymo.com/support) installed and started there, and Z9 open in a browser on that same computer. Every computer that prints needs this.
  - Press *Connect DYMO printer* once. If the browser asks whether the page may reach devices of your network, allow it. The browser remembers the printer; ↻ searches again, for example for a new printer.
  - *Print on DYMO* prints the label at once, without a print dialog. This goes for all four templates. The picture below the button shows what comes out; the field *Label Size* above is only for the normal *Print Labels*.
  - The default is the address label, 89 × 28 mm. For another size, make an empty label of that size in DYMO Connect, save it as a `.dymo` file and choose *Own label (.dymo file)…*. What is on that label is replaced.
  - *DYMO Connect was not found*, although it runs: open `https://127.0.0.1:41951/DYMO/DLS/Printing/StatusConnected` in the same browser. It has to show `true`. Firefox may not trust the certificate of DYMO Connect; try Chrome or Edge.
- **PoE Budget Planner**:
  - Manual inventory of PoE switches (wattage budget) and connected PoE devices (`802.3af` 15.4 W, `802.3at` 30 W, `802.3bt-60` 60 W, `802.3bt-90` 90 W), flagging switches at ≥ 80% utilization.

## Where the data is kept

- `rack_cabinets.json` — rack cabinets, mounted slots, wattage, and PDU feeds.
- `v52_rack_env.json` — rack sensor definitions and last readings (HA credentials come from `settings.json`).
- `v45_cable_book.json` — what is written down about cables.
- `v46_poe_planner.json` — PoE switches and planned loads.
- The chosen DYMO printer and your own label stay in the browser (`localStorage`, `z9_dymo_v1`), not on the server.
- The QR Cable Label Matrix has no separate file; it is made from `topology.json` and the cable book.

## Permissions

- Saving racks, sensors, cable book entries, and PoE plans requires an administrator (an account with the right `settings:write`). No step-up confirmation is required.
- Rack sensors and the PoE Planner are gated by the `rack_ipam` module switch (returning `403` if turned off).

## Limits and what is not supported

- **Manual save in Rack Designer**: Dragging slots, changing the kWh price, or running *HA Power* stays in browser memory until you click *Save* (only quick-adding from Switch Port Elevation auto-saves).
- **PoE Planner is manual**: It does not poll live PoE draw from switches (use the switch faceplate or network device sync for live switch PoE).
- **Rack sensors**: Capped at 60 sensors. Home Assistant polling skips TLS certificate verification (`insecure=True`), and SNMP community strings are stored in plain text in `v52_rack_env.json` (masked in the UI). Real SNMP/Shelly sensor polling has not been tested on physical hardware.
- **DYMO Connect**: only from a computer with that app (Windows or macOS). From a browser on Linux, a phone or a tablet, print through the server ([Label printers](label-printers.md)). The asset search and the normal *Print Labels* work everywhere. The LabelWriter 550 takes only labels made by DYMO, because it reads a chip in the roll. With a Twin Turbo, DYMO Connect decides which roll is used. Not tried with a real printer yet.
- **Two cables with the same ID**: the field *Cable ID* on the map takes an ID that another cable has. Both are then listed in the [CMDB](cmdb.md) under *To check*.
- **Cable Book labels in the Android app**: a code of the cable book opens a device only when the entry is linked to one. The browser opens the page of the cable.
- **QR Cable Label Matrix**: it caps printable sheets at 1,000 rows and requires browser pop-ups enabled.

## Program files

- `modules/map/z9_racks.py`: The rack cabinets and what stands in them
- `modules/map/z9_rack_power.py`: Power, PDU load and heat per rack, from the racks of the Rack Elevation Designer
- `modules/map/z9_rack_env_power.py`: Rack sensors: temperature, humidity, water leak and cabinet door
- `modules/map/z9_cable_book.py`: The cable book: patch panels and wall jacks, with labels to print
- `modules/map/z9_cable_register.py`: The cables of the map and of the cable book as one list
- `modules/map/z9_cables.py`: What counts as a cable, and the ID on its label
- `modules/map/z9_cable_labels.py`: Printable cable and rack labels: a QR code per device that opens it in the mobile view
- `modules/map/z9_port_matrix.py`: The port matrix: every cable of the map and of the cable book with both of its ends, with QR codes for the labels
- `modules/map/z9_poe_planner.py`: The PoE planner: what the devices on a switch draw beside what it can give
