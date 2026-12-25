# Switch Front-Panel Faceplate & Live Port Control

Rack view draws a 1U front-panel faceplate for each switch, router, and patch panel in your topology.

## Live Port LEDs & Per-Port PoE Watts

Each port cell on the faceplate displays:

- **Link Up** (green for 1G/100M, cyan for 2.5G/5G, amber for 10G/40G/SFP)
- **Alerting** (pulsing red when the connected peer is offline, the port reports errors, or a PoE fault is present)
- **Off / Free** (dark gray when link is down or unused)
- **Per-port PoE watts** (`⚡12.4W`) and total switch PoE draw when reported by the switch (`switchPorts[*].poeWatts`)
- **VLAN badge** (`V10` for access, `TRK10` for trunk) and custom port label

## Live Switch Control vs. Map-Only Notes

Clicking any port opens its control drawer:

- **Set VLAN** (`POST /api/v52/switch/port-action`, `action: "set_vlan"`)
- **Set Label** (`action: "set_label"`)
- **PoE On / PoE Off** (`action: "set_poe"`)
- **Bounce PoE** (`action: "poe_bounce"` — power-cycles PoE on that port)

When the switch matches configured credentials under **Settings → Hardware** (`GET /api/v52/switch/capabilities`), Z9 Control Center sends the change directly to the switch before updating the map and Change Log:

| Make | Protocol / Endpoint |
| --- | --- |
| **HP Aruba (ArubaOS-Switch)** | REST API (`/rest/v7/ports/{port}`, `/rest/v7/vlans-ports/{vlan}-{port}`, `/rest/v7/ports/{port}/poe`) |
| **MikroTik RouterOS v7** | REST API (`/rest/interface/ethernet/{if}`, `/rest/interface/bridge/port/{if}`, `/rest/interface/ethernet/poe/{if}`, `/rest/interface/ethernet/poe/power-cycle`) |
| **MikroTik SwOS** | HTTP Digest (`/link.b`, `/vlan.b`, `/poe.b`) |
| **Ubiquiti UniFi** | Controller REST API (`/cmd/devmgr` `power-cycle`, `/rest/device/{id}` `port_overrides`) |

If a switch is not connected in **Settings → Hardware**, the faceplate marks it **Map only**: VLAN and label changes update the map and Change Log only, while PoE On/Off and Bounce PoE refuse cleanly until the switch is connected.
