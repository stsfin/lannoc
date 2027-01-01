# Map tools

Windows that answer questions about the map: how two devices are connected, what stops when one breaks, and which device a row in a list is. None of them changes your devices.

## Where

- **Map tools** in the top bar, or **Tools → NOC Utilities**. The most used ones are also in the command palette.
- [Topology time travel](time-travel.md) and [WAN traceroute and packet capture](packet-capture.md) have pages of their own.

## Command palette

- Open it with **Ctrl+K**, **⌘K** or **/**. Type a device's name, IP or MAC address, a tab, a group of settings or a tool.
- The last line asks your question to Z9, see [Ask Z9](ask-z9.md).
- The arrow keys move, **Enter** opens, **Esc** closes. It shows the first 20 devices that fit.
- To search in tickets, the wiki and settings too, use [Search All](omni-search.md).

## Visual Path & Hop Tracer

- **Trace** shows the shortest way between two devices along the connections on the map. It sends nothing to them.
- **External Trace** runs a traceroute from the Z9 server to an address or a name, up to 10 hops. On Linux it needs `traceroute` on the server.

## Chaos / Failover Simulator

- Pick the devices that fail and press **Simulate Failover**. It is worked out from the map: nothing is switched off.
- You see which devices lose their way to the internet, which still have another way, and which flows would start.
- The result is only as good as the connections on the map. A missing cable looks like a device that is cut off.

## Spelling alphabet

- **Tools → Spelling alphabet (NATO)** lists Alpha to Zulu and the digits, for spelling names and serial numbers on the phone. It is in [Z9 Companion](android-companion.md) too, under *Settings → Help and about*.

## What devices say about themselves

- During **Scan**, the server listens to what TVs, speakers, printers and smart home devices announce over UPnP, Bonjour (AirPlay, Google Cast, printers, HomeKit, file sharing) and Google Cast.
- A new device gets its own name, for example *Living room TV*, with maker, model and category. A device on the map only gets what is empty in *Vendor / Model*. Names, rooms and notes never change.
- Such messages stay in one network. The server hears them only in networks it is in itself, not behind a router or a VPN, and in Docker only with the network of the host (`network_mode: host`).
- Any device can claim any name. The server treats it as text, and reads a description only from the device that offered it.

## Discovered Devices Inbox

- Lists devices that the Z9 server has seen on its own network, but that are not on the map. **Ignore** hides one, **Reset Ignored** brings all back.
- To put them on the map, see [Adding devices](adding-devices.md).
- It reads the server's ARP table, so devices behind another router are not in it.

## Match a List Against the Map

- Paste rows from a spreadsheet, NetBox, Snipe-IT or IT Glue, as CSV with a header row or as JSON. Commas, semicolons, tabs and `|` all work.
- Z9 finds the matching device by MAC address, then by IP address, then by a similar name, and says how sure it is. It shows the first 50 rows.
- Nothing is saved, and the list is not sent to an AI model.

## Natural-Language Map Filter

- Ask for devices, for example *Show offline devices*, *VLAN 20* or *all switches in the office*. The matching devices stay bright on the map until you press **Show All** at the bottom.
- It works by the words in your question: state, VLAN, IP address, kind of device, and what is written on the device. Kinds and states are understood in English and Finnish.
- When no device has everything you asked for, it shows those that have a part of it, and says so.
- With [Local AI](local-ai-and-reports.md) on, the names of the devices found go to your model, which writes one sentence about them.

## Where it is kept

- `settings.json` in the data folder: the devices you ignored (`v42IgnoredDiscovery`, up to 500). The other windows save nothing.

## Program files

- `modules/map/z9_path_trace.py`: The path between two devices along the links of the map
- `modules/map/z9_failover_simulation.py`: What would be cut off if a device or a cable on the map failed
- `modules/map/z9_power_outage.py`: The power outage simulator: what goes dark, and how long the batteries last
- `modules/map/z9_ping_matrix.py`: Response time, jitter and loss: one way to measure, for every card that shows them
