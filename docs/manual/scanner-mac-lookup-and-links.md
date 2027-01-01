# Scan interval, MAC lookup and link discovery

Choose how often Z9 looks at your network, find out who made a device, and let the switches tell what is plugged in where.

## Where in the UI

- *Settings → Discovery & Networks → Scanner Preferences*
- *Settings → Discovery & Networks → MAC Lookup API (maclookup.app v2)*
- *Settings → Discovery & Networks → LLDP / CDP Physical Link Discovery*
- *Map* → a device → *MAC Vendor Lookup* in the side panel

## What it does

### Scanner preferences

- **Server Background Auto-Scan Interval**: how often the server checks which devices are online, from every minute to every 30 minutes. With *Off (manual scan only)*, nothing is checked or synced by itself.
- **Live Telemetry Poll / Stream Interval**: how often the live figures of the router are read, every 2 to 15 seconds.
- Both take effect when you press *Save*, for everybody.
- **Enable IPv6 Support**: shows IPv6 fields for networks and devices, and lets scans [look for IPv6 addresses](ipv6-and-tunnels.md#ipv6-devices-in-a-scan). It is saved at once.

### MAC lookup

- The first digits of a MAC address belong to the maker of the device. Z9 looks them up and writes the maker to the device, if none was entered.
- With *Auto-enrich devices missing MAC vendor info during scans*, this happens by itself for new devices. *Enrich All Devices Now* does it for the whole map.
- *Lookup Test* looks up one address without changing the map.
- In the side panel, *Lookup MAC* looks up one device, and *Set Vendor* takes the found maker as its vendor.
- **Who is asked**: first `api.maclookup.app`, then `www.macvendorlookup.com`. If neither answers, Z9 uses its own small list.
- Phones and laptops often use a random address. Z9 recognises these and does not ask about them, because they have no maker.
- Answers are kept for 30 days, or as long as you set in *Cache TTL*. *Clear MAC Cache* forgets them.
- *Enable automatic MAC vendor lookup* is the same switch as the one in *Settings → Security & API → Outside Lookups & Privacy*. When it is off, no service is asked.

### Link discovery

- Many switches, routers and access points tell their neighbours who they are. This is called LLDP, or CDP on Cisco devices.
- *Discover Links* asks up to 24 of these devices on your map over SNMP, with the community from [SNMP Health & Custom Queries](servers-snmp-and-3d-printer.md). UniFi devices are read through their console, without SNMP.
- The list shows each link with its two devices and ports. New links are ticked. Links you already have are marked as *On the map*.
- *Apply Selected Links* draws the ticked links on the map.

## Where it is kept

| What | Where |
|---|---|
| Intervals and MAC settings, with the optional key as plain text | `settings.json` |
| Answers about makers | `mac-cache.json` in the data folder |
| Makers and links | `topology.json` in the data folder |
| The IPv6 switch | `settings.json`, the same for every browser |

## Who can use it

An administrator: an account with the right to change settings. To add found links in Business Mode, you need the right to change the map.

## What is not supported

- A link can be drawn only when both devices are on the map. Other neighbours are only listed.
- A device that does not answer SNMP, or has LLDP and CDP switched off, gives no links.
- To add devices, see [Adding devices](adding-devices.md).

## Program files

- `modules/map/z9_mac_lookup.py`: Finds the maker of a device by its MAC address
- `modules/integrations/z9_lldp.py`: Links from the LLDP and CDP neighbours of switches
- `modules/map/z9_neighbour_links.py`: Links from LLDP and CDP: who a switch says is plugged in where, as links for the map
- `modules/integrations/z9_mndp.py`: Finds MikroTik devices by what they announce
- `modules/map/z9_ssdp_discovery.py`: Finds devices that announce themselves over UPnP
- `modules/map/z9_device_announcements.py`: What devices say about themselves on the local network: name, maker and model, for the network scan
