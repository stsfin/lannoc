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
- Addresses that answer a ping are shown in the side panel of the device as *Found by the scan*, up to 8 for each device. They are also in *IPAM → IPv6 Addresses*, sorted by network, in the search and on the card below. The addresses you typed stay as they are.
- A device counts as online when it answers over IPv4 or IPv6. A device that has only an IPv6 address is watched too, once it has answered for the first time.
- A device that is not on the map is reported as new, also when it has no IPv4 address. *＋ Add to Map* takes its IPv6 addresses along.

The Z9 server needs an IPv6 address in the same network, one that doesn't start with `fe80:`.

The switch is for the whole server, so it's the same in every browser. When you turn it off, the next scan removes the addresses that scans found. The ones you typed stay. The switch doesn't decide whether Z9 itself can be opened over IPv6: that is `HOST=::`, above.

## IPv6 addresses in address fields

You can always enter an IPv6 address where a device or service asks for its address: smart home hubs, routers, switches, iLO, Proxmox VE, TrueNAS, Docker hosts and printers. Both `2001:db8::10` and `[2001:db8::10]` work. If the field also takes a port, write `[2001:db8::10]:8443`. An address with a network adapter at the end, such as `fe80::1%eth0`, can't be used.

With *Enable IPv6 Support* on, a device without an IPv4 address also gets the *HTTP*, *HTTPS*, *SSH*, *RDP* and *VNC* buttons in its side panel. They use its first IPv6 address.

## Device checks over IPv6

- *Live Diagnostics* in the side panel lists the IPv6 addresses of the device after the IPv4 ones: ping, ports, route and the other checks run against the one you choose.
- The port check, service checks, UPS, Docker, switch port speed, power actions, configuration backups, Ansible and SNMP use IPv6 when a device has no IPv4 address.

## Messages, flows and decoy ports over IPv6

With *Enable IPv6 Support* on, Z9 also listens on IPv6 for [syslog](operations-suite.md#syslog--traps), [SNMP traps](snmp-traps.md), [NetFlow, IPFIX and sFlow](netflow.md) and on its [decoy ports](decoy-ports.md), on the same port numbers as for IPv4. This doesn't depend on `HOST`. When you change the switch, what is running follows at once. Network probes and servers with an agent follow at their next check-in, and need a version newer than 5.40.0.

**Before you turn it on**: check that your router's firewall blocks incoming IPv6 connections to the Z9 server, or anyone on the internet could send it messages.

One computer can use very many IPv6 addresses. So Z9 sends alerts for at most 20 different IPv6 senders on decoy ports in a minute. The list shows all knocks, up to its usual length.

## Computers with an agent

The agents can check in over IPv6. Open Z9 by its IPv6 address, such as `https://[2001:db8::5]:8443`, before you copy the install command, or by a host name that has an IPv6 address. *RMM* then shows the address that the computer uses towards the server.

A server address without a port, such as `https://[2001:db8::5]`, needs an agent newer than 5.40.0 to report the computer's own address.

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

- Scans leave out addresses that start with `fe80:`.
- Scans don't find IPv6 devices behind a router. Enter their addresses by hand.
- Z9 does not read the prefix from the router and does not notice by itself that the provider changed it.
- The card is a notebook: it sets nothing on your router and does not check that a subnet lies inside the prefix.
- Z9 does not talk BGP or OSPF here, and shows no routes or neighbours.

## Program files

- `modules/map/z9_ipv6_view.py`: The IPv6 view: the prefixes in use and the devices in them
- `modules/map/z9_ipv6_scan.py`: IPv6 in a scan: which devices of the map answer over IPv6, and which addresses they have
- `modules/map/z9_routing_tunnels.py`: Routing and tunnels: BGP, OSPF and cloud tunnels in one overview
- `modules/integrations/z9_ipsec_tunnels.py`: The state of IPsec tunnels, from MikroTik and OPNsense
