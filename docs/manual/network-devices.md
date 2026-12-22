# Network devices (Settings → Hardware)

One list for routers, modems, gateways, firewalls and switches. Each device is added once, with its type, address and sign-in. The type decides what Z9 reads from it, and the row shows that.

## Where

**Settings → Hardware → Network devices.** The page replaced *Routers & Modems* and *Switches & Wi-Fi APs*. Nokia, Zyxel Nebula, Aruba Central, VPN and WAN cards are on the same page as cards of their own.

## What each type covers

| Type | Shown as | What Z9 reads |
|---|---|---|
| ASUS (ASUSWRT / AiMesh) | Clients, Wi-Fi mesh, Live figures | Connected clients onto the map, AiMesh roaming, live CPU / memory / WAN figures |
| UniFi, Omada, FRITZ!Box, OPNsense | Clients | Connected clients (and DHCP leases, where the router gives them) onto the map |
| OpenWrt, pfSense, VyOS | Status | Version, model, interfaces |
| Sagemcom | Internet line | Signal and channels of the modem, onto its map device. Its connected clients are not read. |
| Fiber ONTs and cable / DSL gateways (Inteno, Huawei, Genexis, Technicolor, ARRIS and others) | Internet line | Model, firmware, link state and optical levels, where the device gives them |
| Google Wifi, TP-Link Deco, Huawei HiLink, AirLink OS, Huawei K572 | Status | Model, firmware and link state |
| MikroTik RouterOS (routers and switches), MikroTik SwOS, HP Aruba | Ports | Ports with state and speed, onto the map device |

*Clients*, *Internet line* of Sagemcom and *Ports* go onto the map. The other types are read for their status only and never change the map.

## Buttons

- **Test** (in the form) reads the device with what is typed. It does not save and does not touch the map. An empty password field uses the saved password.
- **Sync** reads the device and updates the map. If nothing answers, the row shows why and the map stays as it is. When a switch is not on the map yet, *Add 1 to the map* appears on its row.
- **Pause** keeps the device and its sign-in, but Z9 no longer reads it. **Remove** deletes both.

## More than one of a kind

Any number of devices of each type can be added. The first active router (ASUS, UniFi, Omada, FRITZ!Box or OPNsense) is the main one: *Sync Router* in the toolbar uses it, and the live figures do when it is an ASUS. If it is paused or removed, the next active one takes over. The scan reads all active routers and Sagemcom modems.

## What is stored, and where

In `settings.json`. The first device of a kind is kept in the section the older versions used, so those can still read it:

| Devices | Key |
|---|---|
| The main router | `asus` (with `routerType`) |
| The first OpenWrt / pfSense / VyOS, and the status part of a main OPNsense | `routerFirewall` |
| The first fiber or gateway device | `fiberOnt` |
| The first Sagemcom | `sagemcom` |
| RouterOS, SwOS and Aruba devices that are active | `routeros.devices`, `swos.switches`, `aruba.switches` |
| Everything else, and paused devices | `networkDevices` |

Devices saved on the old cards appear in the list by themselves. A device set up through environment variables (`ASUS_HOST` and so on) is listed too, and is saved to `settings.json` the first time the list is changed.

How the last test or sync of a row went is kept in memory only, and is empty after a restart until the next sync or scan.

## Not supported

- MikroTik, SwOS and Aruba switches are read by *Sync*, not by the scan.
- UniFi, Omada, FRITZ!Box and OPNsense have been tested against synthetic devices, not against real ones.
