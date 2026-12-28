# IPv6 prefixes, and tunnels between sites

Open Z9 itself over IPv6, write down how your IPv6 prefix is divided, see which devices have an IPv6 address, and see VPN and WAN connections in one list.

## Where in the UI

- *Stats → IPv6 Prefix & SLAAC Visualizer*
- *Stats → BGP / OSPF & Multi-Cloud Tunnels*
- The environment variable `HOST` of the server, for opening Z9 over IPv6

## Opening Z9 over IPv6

Z9 listens on IPv4 only, unless you say otherwise. Set the environment variable `HOST` and restart Z9:

| `HOST` | Z9 can be reached over |
|---|---|
| `0.0.0.0` | IPv4 |
| `::` | IPv4 and IPv6 |
| one IPv6 address, such as `2001:db8::5` | that address only |

Then open `http://[2001:db8::5]:8765/`, with the square brackets. HTTPS and the port 80 for Let's Encrypt follow the same setting.

**Before you turn it on**: an IPv6 address can often be reached from the internet directly, because no router translates it. Check that the firewall of your router blocks incoming IPv6 connections, and that *Require Login Screen* is on.

After too many wrong passwords or PINs, Z9 makes the whole `/64` network of the visitor wait, not only one address.

## IPv6 devices in a scan

Turn on *Settings → Discovery & Networks → Scanner Preferences → Enable IPv6 Support*. Every scan then also does this:

- It calls all devices of the network at once, and reads from the system which IPv6 address belongs to which MAC address.
- Addresses that answer a ping are shown in the side panel of the device as *Found by the scan*, up to 8 for each device. They are also in *IPAM → IPv6 Addresses*, in the search and on the card below. The addresses you typed stay as they are.
- A device counts as online when it answers over IPv4 or IPv6. A device that has only an IPv6 address is watched too, once it has answered for the first time.

The Z9 server needs an IPv6 address in the same network. On Windows, Z9 can't call all devices. It finds only addresses that the computer has already talked to, and those you typed.

The switch is for the whole server, so it's the same in every browser. When you turn it off, the next scan removes the addresses that scans found. The ones you typed stay. The switch doesn't decide whether Z9 itself can be opened over IPv6: that is `HOST=::`, above.

## IPv6 addresses in address fields

You can always enter an IPv6 address where a device or service asks for its address: smart home hubs, routers, switches, iLO, Proxmox VE, TrueNAS, Docker hosts and printers. Both `2001:db8::10` and `[2001:db8::10]` work. If the field also takes a port, write `[2001:db8::10]:8443`. An address with a network adapter at the end, such as `fe80::1%eth0`, can't be used.

With *Enable IPv6 Support* on, a device without an IPv4 address also gets the *HTTP*, *HTTPS*, *SSH*, *RDP* and *VNC* buttons in its side panel. They use its first IPv6 address.

Passkeys need a host name. Browsers don't allow them on a page that was opened with an IP address, IPv4 or IPv6.

## IPv6 prefix

- The first field is the prefix from your internet provider, for example `2001:db8:abcd::/56`. You type it yourself.
- Give a VLAN and its `/64` subnet, and press **＋** to add it to the list. The same button saves the prefix.
- When you save another prefix than before, the card says that it changed, from what to what. Close the message with ✕ when you have updated your firewall and DNS.
- At the bottom are up to 10 devices from the map with an IPv6 address, and what kind of address it is:

| Shown | Meaning |
|---|---|
| Link-Local | Starts with `fe80:`, works only inside one network |
| SLAAC (EUI-64) | The device made it from its MAC address |
| SLAAC / DHCPv6 | Any other address |

You can enter the IPv6 addresses of a device in its side panel on the map. The field is there when *Enable IPv6 Support* is on in *Settings*.

## Tunnels

The list has two kinds of rows, 30 at most:

- **Cloud and VPN connections that are switched on in Settings**: Azure, Google Cloud, AWS, Cloudflare and the VPN mesh. They are listed as set up. Z9 does not say here whether the tunnel works.
- **Connections on the map** whose type is VPN, WAN, tunnel, BGP or OSPF. A connection is *up* when both devices are online, and *down* when one of them is offline.

For the state of a VPN itself, see [VPN overlay & VPN mesh](vpn.md).

## Where it is kept

- The prefix and the subnets: `v46_ipv6.json` in the data folder.
- The tunnel list is made from `settings.json` and the map. It has no file of its own.

## Who can use it

- Everyone who sees *Stats*. Only an administrator can change the prefix and the subnets.
- The IPv6 card belongs to the *Rack & IPAM* switch in [module switches](module-switches.md).

## What is not supported

- A device that has no IPv4 address and is not on the map is not reported as new. Add it by hand. Addresses that start with `fe80:` are not listed.
- SNMP also asks a device by its IPv6 address, if you enter that. More is on the [roadmap](../ROADMAP.md).
- Z9 does not read the prefix from the router and does not notice by itself that the provider changed it.
- The card is a notebook: it sets nothing on your router and does not check that a subnet lies inside the prefix.
- Z9 does not talk BGP or OSPF here, and shows no routes or neighbours.
