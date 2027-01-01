# What follows a device's MAC address

A MAC address belongs to the network card, an IP address is only lent to it. Z9 therefore recognises devices by their MAC address, and a device that gets a new IP address stays the same device. This page lists what follows by itself, when Z9 asks first, and what does not follow.

## In short

| What | Tied to | When the IP address changes |
| --- | --- | --- |
| Device on the map | MAC address | Follows by itself at the next scan |
| Integrations and other settings with an address | IP address or name | Z9 asks |
| Entry in *Network devices*: SwOS, or HTTPS with *Check the TLS certificate* on | IP address or name | Follows by itself once the sign-in works at the new address |
| Entry in *Network devices*: the others | IP address or name | Z9 asks |
| RMM endpoint | The ID of its agent | Nothing to change |
| Link between an endpoint and a map device | Their IDs | Nothing to change |
| Wake-on-LAN group of map devices | The device on the map | Uses the MAC addresses the device has now |
| Family member (presence) | The saved IP address or MAC address | Nothing to change with a MAC address. With only an IP address, Z9 asks |

## The map

- A scan and a router sync look for the MAC address first. When a known one is seen at a new IP address, only the address changes. The name, place on the map, links, room, notes and history stay, and the change is written to the history of the device.
- A device can have several MAC addresses, such as cable and Wi-Fi. Each keeps its own IP addresses.
- A device that was saved without a MAC address is found by its IP address, and then gets the MAC address it is seen with.
- Devices of another network, and all devices when Z9 runs in a container without access to your network, are often seen **without** a MAC address. They are found by their IP address only, so a new address looks like a new device.
- An unknown MAC address is listed as a new device. That also happens after you replace a network card or the whole device: combine the old and new entry to keep the history.
- Phones and laptops can use a private MAC address that changes. Z9 marks such addresses, but cannot tell that two of them are the same phone. Turn the private address off for your own network in the settings of the phone.

## Settings that hold an address

Many settings point at a device by its address, for example Home Assistant, TrueNAS, PrusaLink, Hue, iLO, SNMP and the address fields of flow blocks. When a device on the map has moved and one of them still has its old address, Z9 asks under **A device has a new address**.

- *Change the settings* writes the new address into the listed settings.
- *Not now* changes nothing. Z9 asks again after the page has been loaded again.
- Only an administrator is asked, not on a wallboard and not while *Settings* is open. There the question comes only after *Sync* has failed for that device.
- The window that combines two devices has a line for the same change.
- An old address that another device on the map uses now is left alone.

## Network devices

The list in *Settings → Hardware → Network devices* holds an address and a sign-in, so it is handled with more care. **A MAC address can be forged.** Somebody in your network could pretend to be your switch and wait for Z9 to send the password.

- **Changed by itself:** the device answers at the new address, accepts the saved sign-in, and the password itself was never sent. That is so for MikroTik SwOS, which only gets a digest of the password, and for devices that use HTTPS with *Check the TLS certificate* on.
- **Asked first:** all other devices, because trying the sign-in would hand over the password. Check that the device at the new address is yours before you agree.
- A paused device is not changed by itself.

Z9 looks after each scan and after a failed sync. For devices that never should move, a fixed address in your router is still the best choice.

## RMM

- An endpoint is known by the ID of its agent. Neither a new IP address nor another network card changes it.
- The link to a device on the map stays when either one gets a new address.
- For endpoints without a link, Z9 suggests a device: first by MAC address, then by IP address, then by name. The IP address does not count when both have a MAC address and these differ. Somebody has to confirm the suggestion.

## Remote sites

Site agents and network probes report devices with their MAC address, and Z9 matches by that first. Two sites may use the same private addresses: the same IP address with another MAC address is another device.

## Warnings

- **ARP Spoof Guard** (*Audit*) warns when a known IP address answers with another MAC address, and when one MAC address has many IP addresses. A new address from the router can cause the first one too.
- Z9 also warns when the MAC address of the gateway changes. Use *Accept the new address* after you have replaced the router.

## What does not follow

- Maintenance windows set for an IP address. Windows set for a device do.
- Devices in the schedule for configuration backups.
- Watchdogs.
- The *Target* field of flow blocks.
- A family member saved with only an IP address, until you agree to *Change the settings*. Another device that gets the address then counts as that person.
- A network such as `192.168.x.0/24` in a setting is never changed.

## Where it is stored

Devices with their MAC and IP addresses are in the map (`topology.json`), and their changes in the history of the device. The addresses in settings are in `settings.json`. In Business Mode the map is in the database.

## Program files

- `modules/map/z9_moved_device.py`: A device got a new address: which settings still have the old one, and changing them
- `modules/integrations/z9_network_devices.py`: The list of network devices on the Hardware page
- `modules/map/scan_records.py`: What is kept of a scan: latency, up/down states and the known devices
