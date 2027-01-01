# Network devices (Settings → Hardware)

One list for routers, modems, gateways, firewalls and switches. Each device is added once, with its type, address and sign-in. The type decides what Z9 reads from it, and the row shows that.

## Where

**Settings → Hardware → Network devices.** The page replaced *Routers & Modems*, *Switches & Wi-Fi APs*, and the old separate ASUS, Fiber, Firewall, Nokia, Zyxel Nebula, and Aruba Central settings cards. Nokia SR OS services (with a *Services* modal button on SR OS rows), Aruba Central OAuth2 client secret and refresh token fields, and *Auto-sync during status scans* are all configured directly in this list; VPN and WAN remain cards on the same page.

## What each type covers

| Type | Shown as | What Z9 reads |
|---|---|---|
| ASUS (ASUSWRT / AiMesh) | Clients, Wi-Fi mesh, Live figures | Connected clients onto the map, AiMesh roaming, live CPU / memory / WAN figures |
| UniFi, Omada, FRITZ!Box, OPNsense | Clients | Connected clients (and DHCP leases, where the router gives them) onto the map. UniFi and Omada also give signal strength, band and access point. From UniFi also neighbours and nearby Wi-Fi, see below. |
| OpenWrt, pfSense, VyOS | Status, Clients | Version, model, interfaces, and the devices with a DHCP lease. VyOS also gives the devices in its ARP table. |
| Sagemcom | Internet line, Clients | Signal and channels of the modem onto its map device, plus connected hosts (`Device/Hosts/Hosts`) where the modem exposes them |
| Nokia (SR Linux / NSP / SR OS), Zyxel Nebula Cloud, Local Zyxel, HPE Aruba Central | Ports (Zyxel Nebula and Aruba Central also Clients) | Managed switches, APs, ports and device health through the unified list |
| Fiber ONTs and cable / DSL gateways (Inteno, Huawei, Genexis, Technicolor, ARRIS and others) | Internet line | Model, firmware, link state and optical levels, where the device gives them |
| TP-Link Deco, Huawei HiLink (4G / 5G), Huawei K572 and other Huawei Wi-Fi mesh routers, Zyxel EE3110 and relatives | Status, Clients | Model, firmware, state of the line, and connected clients onto the map |
| Inteno | Internet line, Clients | As the fiber gateways, and connected clients onto the map |
| Google Wifi, AirLink OS | Status | Model, firmware and link state. Neither tells other programs who is connected, see [below](#not-supported). |
| MikroTik RouterOS (routers and switches), MikroTik SwOS, HP Aruba | Ports | Ports with state and speed, onto the map device. From HP Aruba also the PoE power of each port. |

*Clients*, *Internet line* of Sagemcom and *Ports* go onto the map. A client that the device lists but that is not connected keeps its name on the map and is not shown as online for it. The other types are read for their status only and never change the map.

## Buttons

- **Test** (in the form) reads the device with what is typed. It does not save and does not touch the map. An empty password field uses the saved password. MikroTik devices can be read without a password, as they come from the factory.
- **Sync** reads the device and updates the map. If nothing answers, the row shows why and the map stays as it is. For fiber devices and gateways (also Deco, Huawei, Inteno and Zyxel gateways) it only reads the status: their clients come onto the map with the status scan. When a switch is not on the map yet, *Add 1 to the map* appears on its row.
- **Pause** keeps the device and its sign-in, but Z9 no longer reads it. **Remove** deletes both.

## TP-Link Deco and Huawei mesh routers

- **Deco**: enter the password of the Deco app's owner account (the one of the Deco's own web page). There is no user name. Its page lets in one person at a time: Z9 signs out after each reading, but if you have the page open during a scan, you may have to sign in again.
- **Huawei mesh** (type *Huawei K572 / Wi-Fi 7 Mesh Router*): enter the password of the router's page. The user name is `admin`.
- **Huawei HiLink**: some pocket models list only the devices on Wi-Fi.

## The modem card on Stats

The first fiber or gateway device in the list also gets a card on *Stats*, named after its model. It shows what the device gives: the state of the line, the received and sent light in dBm, the mobile signal, temperature, voltage, internet address, firmware, uptime and ports.

- Received light is green from -25 to -8 dBm, amber down to -28 dBm, and red below that. Light stronger than -8 dBm is amber too.
- 🔄 reads the device again. **Add to Map** puts it on the map. Save the map afterwards.
- There is no card while the device is paused, or when no such device is in the list.
- Everyone who sees *Stats* sees the card.

## UniFi

**Sign-in with an API key:** leave the username empty and enter the key as the password. The key must be made on the console itself, in *UniFi Network: Settings › Control Plane › Integrations*. A key from Ubiquiti's cloud site (unifi.ui.com) is refused. Without a key, use a local UniFi admin without two-factor sign-in.

**A console with several sites:** enter the site under *UniFi site*, by the name shown in UniFi or the short one in the address of its page. Each entry in the list reads one site, so add the console once for each site you want. The scan, *Sync Router*, neighbours, nearby Wi-Fi and the guest Wi-Fi password all use the site of the entry.

**Reaching the console:** its firewall closes the internet port. If a UniFi gateway hangs behind another router, Z9 must be in the network of the gateway, not on its internet side.

Z9 only reads from the console. Besides the clients it uses:

- **Neighbours (LLDP):** *Settings → Discovery & Networks → LLDP / CDP Physical Link Discovery* lists what is plugged into the ports of the UniFi devices. SNMP is not needed for this. A link can be drawn when both ends are on the map; the others are listed as not on the map.
- **Nearby Wi-Fi:** the networks the access points hear are shown in the Wi-Fi channel view.

If *UniFi site* is empty, the site named `default` is read.

## More than one of a kind

Any number of devices of each type can be added. The first active router (ASUS, UniFi, Omada, FRITZ!Box or OPNsense) is the main one: *Sync Router* in the toolbar uses it, and the live figures do when it is an ASUS. If it is paused or removed, the next active one takes over. The state of the internet line, fixed addresses and port forwards come only from the main router. The status scan syncs every active device in the list (Nokia, Zyxel Nebula, and Aruba Central also have an *Auto-sync during status scans* toggle in their form); pause a device to leave it out. If the scan is switched off (interval 0), nothing syncs by itself.

## When a device gets a new address

SwOS switches, and devices that use HTTPS with *Check the TLS certificate* on, are changed to the new address by themselves. For the others Z9 asks first. See [What follows a device's MAC address](mac-address-binding.md).

## When a router refuses the password

ASUS routers lock their sign-in for some minutes after 5 wrong passwords, and after 10 until a factory reset. Z9 therefore stops after the first refusal, also for the live figures and the scan. It tries again when you press *Test* or *Sync*, or save another password. The scan also leaves out a modem, firewall, Nokia or Zyxel device that refused the sign-in, until you press *Sync* or save it again. An ASUS router lets in one person at a time: while you are signed in to its page, Z9 may have to wait.

## What is stored, and where

In `settings.json`. The first device of a kind is kept in the section the older versions used, so those can still read it:

| Devices | Key |
|---|---|
| The main router | `asus` (with `routerType`) |
| The first OpenWrt / pfSense / VyOS, and the status part of a main OPNsense | `routerFirewall` |
| The first fiber or gateway device | `fiberOnt` |
| The first Sagemcom | `sagemcom` |
| The first Nokia, Zyxel Nebula, local Zyxel and Aruba Central | `nokia`, `nebula`, `zyxel`, `arubaCentral` |
| RouterOS, SwOS and Aruba devices that are active | `routeros.devices`, `swos.switches`, `aruba.switches` |
| Everything else, and paused devices | `networkDevices` |

Devices saved on the old cards appear in the list by themselves. A device set up through environment variables (`ASUS_HOST` and so on) is listed too, and is saved to `settings.json` the first time the list is changed.

How the last sync of each row went is kept in `network_device_status.json` in the data directory.

## Not supported

- **Clients of Google Wifi and Nest Wifi**: their local page only tells the state of the router. The list of devices is only in the Google Home app.
- **Clients of AirLink OS**: the description of its API has no list of connected devices.
- **Clients of Technicolor, ARRIS and Telewell modems and of plain fiber boxes**: they have no interface for it that Z9 knows.
- **Inteno with newer software** often answers only over WebSocket. Z9 tries that by itself when the usual way gets no answer. It has not been tested against a real gateway yet.

- RouterOS before 7.1 has no REST API: choose *API (8728)* for it.
- Omada, FRITZ!Box, OPNsense, client discovery on Sagemcom, OpenWrt, pfSense, VyOS, Deco, Huawei, Inteno and Zyxel gateways, and Nokia / Zyxel Nebula / local Zyxel / Aruba Central through the unified list have been tested against synthetic devices, not against real ones. UniFi has been read on a real UniFi Express 7, with an API key and with a local admin; the older controller only as a synthetic one.

## Program files

- `modules/integrations/z9_network_devices.py`: The list of network devices on the Hardware page
- `modules/integrations/z9_client_sync.py`: Testing a device's sign-in, and syncing it
- `modules/integrations/z9_client_scan.py`: Switches, routers, modems and servers in the status scan
- `modules/integrations/z9_device_poll.py`: Asks Proxmox, FortiGate and several makes of routers on a schedule
- `modules/integrations/z9_vendor_clients.py`: Asks one router, modem or smart-home device of the card *Vendor & IoT APIs*: picks the client of its brand
- `modules/integrations/z9_alt_router.py`: Reads routers of other makes: UniFi, OPNsense, pfSense, Omada and FRITZ!Box
- `modules/integrations/z9_asus_sync.py`: The card for the router at home or in the office
- `modules/integrations/z9_switch_control.py`: Live switch port control for makes Z9 Control Center already signs in to
