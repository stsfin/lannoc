# SNMP traps

Devices such as switches, UPSes and printers can send a message when something happens. Z9 can receive these traps, list them and start flows with them.

## Where in the UI

- *Audit → Network Intelligence: DHCP/ARP, SNMP Traps, NetFlow & VLAN Audit*: **Start Traps** and **Stop Traps**
- In flows: the *SNMP trap* trigger, see [Flow builder](flow-builder.md)

## Set it up

1. Click **Start Traps**. Z9 listens on UDP port 1162. It starts again by itself after a restart of the server, until you click **Stop Traps**.
2. Enter the address of the Z9 server and port 1162 as the trap receiver on your devices. If a device can only send to port 162, forward that port to 1162 on the server.
3. Let UDP port 1162 through the firewall of the Z9 server. With Docker, publish the port too.
4. To receive traps over IPv6, turn on *Enable IPv6 Support*, see [IPv6](ipv6-and-tunnels.md#messages-flows-and-decoy-ports-over-ipv6).

## What it does today

- The card shows how many traps are kept and the newest three.
- **Flows**: every switched-on flow whose trigger matches the trap starts at that trigger. The same flow starts at most once in 60 seconds, so that a burst of traps doesn't start it many times.
- **Rules**: a trap whose text matches a rule opens a ticket or starts a flow, see [Rules for messages](operations-suite.md#rules-for-messages).
- An SNMP v1 trap names the device that sent it. Z9 uses that address, unless it is empty or the device's own local address.

## Where data is stored

- `snmp_traps_v59.json`: the 250 newest traps.
- `snmp_traps_v59_cfg.json`: the port, and whether to listen after a restart.

## Not supported

- Traps aren't checked against a list of allowed senders. Any device that can reach the port can send one, so let only your management network through the firewall.

## Program files

- `modules/security/z9_snmp_trap_receiver.py`: SNMP trap receiver: a UDP listener that keeps the last traps and starts the flows that wait for one
- `modules/security/z9_syslog_rules.py`: Rules for syslog messages and SNMP traps: text that matches opens a ticket or runs a flow
- `modules/core/z9_listen.py`: The ports where Z9 waits for others: syslog, SNMP traps, NetFlow and decoy ports
