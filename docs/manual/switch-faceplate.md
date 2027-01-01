# Switch front panel in Rack view

Rack view draws the front of each switch, router and patch panel with its ports.

## What the ports show

- **Green, cyan or amber**: the port is connected. The colour stands for the speed.
- **Red**: the device on the port is offline, or the port reports errors.
- **Grey**: nothing is connected.
- **Watts**: what the port supplies over PoE, when the switch reports it. The total is shown for the whole switch.
- **V10 / TRK10**: the VLAN of the port, or that it carries several.

## Changing a port

Click a port to change its VLAN, label or PoE. Z9 asks for your PIN or password, a passkey or single sign-on before it changes anything on a real switch, and writes the change to the change log.

What works depends on the make. The switch has to be set up under **Settings → Hardware** with the same address as on the map. A UniFi switch is found by its MAC address instead: the UniFi console must be the main router in that list. An API key or a local admin with a password both work.

| Make | What Z9 can change |
| --- | --- |
| HP Aruba (ArubaOS-Switch) | VLAN, label, PoE on and off, PoE restart |
| MikroTik RouterOS 7 | VLAN, label, PoE on and off, PoE restart |
| Ubiquiti UniFi | VLAN, label, PoE on and off (reads full `port_overrides` first so other ports keep their settings), PoE restart |
| MikroTik SwOS | VLAN and label. The VLAN must exist on the switch with the port as a member. Not SwOS Lite, and not PoE |

A port of any other switch is marked **Map only**: the VLAN and the label are notes on the map, and nothing is sent to the switch.

> MikroTik SwOS was tried on a CSS326 with SwOS 2.19. The others were written from the makers' documents and have not been tried on real switches yet. Try it first on a port that you can do without, and please open an issue if something does not work.

## Program files

- `modules/map/z9_switch_port_notes.py`: Switch port control & notes: VLAN, label, PoE on/off, and PoE bounce
- `modules/integrations/z9_switch_control.py`: Live switch port control for makes Z9 Control Center already signs in to
