# IPv6 prefixes, and tunnels between sites

Write down how your IPv6 prefix is divided, see which devices have an IPv6 address, and see VPN and WAN connections in one list.

## Where in the UI

- *Stats → IPv6 Prefix & SLAAC Visualizer*
- *Stats → BGP / OSPF & Multi-Cloud Tunnels*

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

You enter the IPv6 addresses of a device in its side panel on the map. The field is there when *Enable IPv6 Support (IPAM & Inspector)* is on in *Settings*.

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

- Z9 does not read the prefix from the router and does not notice by itself that the provider changed it.
- The card is a notebook: it sets nothing on your router and does not check that a subnet lies inside the prefix.
- Z9 does not talk BGP or OSPF here, and shows no routes or neighbours.
