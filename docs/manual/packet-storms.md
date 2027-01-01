# Packet storms

Finds the switch port where a flood of broadcast or multicast packets comes in, and shuts it when you approve. Such a flood usually comes from a loop: a cable with both ends in the same network, or a broken device.

## Where it is

*Audit → Ask / Wiki / Storm → Packet Storm & Exposure*, the lower half of the card. Storms that wait for an answer are also on the [mobile page](mobile-page.md), under *Needs attention*.

## Turn it on

1. Turn on SNMP on your switches, with a community that may only read.
2. Enter that community and the version under *Settings → Telemetry & Metrics → SNMP Health & Custom Queries* ([manual](servers-snmp-and-3d-printer.md#snmp)). The switch *Enable SNMP Health Polling* there does not have to be on.
3. The switches must be on the map, with the type *Switch* and an address.
4. Tick *Watch the switches for storms*.

Z9 then reads up to 100 switches every 30 seconds. The line below the settings says how many answered, and names those that did not.

## When a storm is found

A port counts as stormy when it receives more broadcast and multicast packets per second than the limit, on average over 30 seconds. The limit is 1,000 at first. A large network with much video over multicast needs a higher one.

- The event shows the switch, the port, the rates, and the switch or router behind the port if that one tells its name (LLDP or CDP).
- An alert goes out over your [alert channels](war-room-alerts-and-reports.md).
- More of the same within 10 minutes belongs to the same event.
- Only real Ethernet ports are watched, not VLANs or groups of ports.

One loop can make several switches report a storm, each on the port towards the next switch. Look for the port that has **no** switch behind it: the loop is there.

## Shut the port

Z9 can do it when you enter the *SNMP community that may write*. It is saved encrypted and never shown again. Without it, *Approve isolation* only notes your approval in the audit log, and you shut the port on the switch.

1. Press *Shut the port*, read the question, and confirm with your PIN or password.
2. Z9 checks that the port still has the same name, shuts it, and asks the switch whether it is shut.
3. *Turn the port on again* undoes it.

Z9 never shuts a port by itself.

- **If Z9 reaches the switch through that port**, it can no longer turn it on. You then have to do it at the switch.
- Whether the port stays off after a restart of the switch depends on the switch. Most forget it unless the configuration is saved there.
- SNMP v1 and v2c send the community unencrypted. Let the switch accept it only from the address of your Z9 server, and only in your management network. SNMP v3 is not supported.
- Some switches, such as UniFi, allow no changes over SNMP. Z9 then says that the port was not changed.

## Counters from another program

A program can send the counters of a port to `POST /api/v60/packet-storm/evaluate` with an [API token](api-tokens.md). Z9 can't shut such a port, because it did not read it from the switch itself.

## Permissions

Only administrators see the storms, change the settings and shut ports. The settings are in `packet_storm_watch.json`, the last 100 events in `packet_storm_events.json`.

## Program files

- `modules/security/z9_packet_storm.py`: Recognises broadcast and multicast storms from the counters of switches
- `modules/security/z9_storm_watch.py`: Packet storms: reads the broadcast and multicast counters of the switches on the map over SNMP, and shuts a port after somebody approved it
- `modules/security/z9_port_exposure.py`: Port-exposure drift: high-risk TCP ports that are open now and were not when a device was first checked
