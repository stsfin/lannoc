# Network probes and the scan by a server

See the devices of a network that your Z9 server does not reach itself, such as another VLAN or a branch office. Either a server with the agent looks for them, or a small probe script does. Both only send to Z9, so no port has to be opened at the site.

## Where in the UI

- *RMM → Deep Control & Apps → Network scan by a server*
- *Settings → Discovery & Networks → Remote Network Probes*

## Which one to use

| You have at the site | Use |
|---|---|
| A server with the Z9 agent (Windows, Linux or macOS) | The scan by the server. Nothing to install |
| No such server | The probe script on a Raspberry Pi, a Linux or a Windows computer with Python 3.8 or newer |

One server or probe per network is enough.

## Scan by a server

1. The endpoint needs the role *Server* and an agent that supports it. If the page says that the agent is too old, update it.
2. Choose the server, tick *Scan the networks of this server*, and set how often: every 5 to 1,440 minutes, 15 if you change nothing.
3. Optional: enter one network, such as `192.168.10.0/24`, to scan only that. The server has to be on it.
4. Press *Save*. The first scan starts at the next check-in. With one network of 254 addresses it takes about a minute.
5. *Import … device(s)* puts the new devices on the map. Devices that are on the map already are matched by their MAC address first.

What the server does:

- It scans the private IPv4 networks its own network cards are on. Networks inside the computer (Docker, virtual switches) and VPN tunnels are left out.
- It asks every address over ARP, which also finds devices whose firewall drops pings. Then it tries the ports 22, 80, 443, 445, 3389, 8080, 8443 and 9100, and looks up the DNS name.
- In a network with more than 1,024 addresses, it scans the 1,024 around its own address. One report holds up to 512 devices.
- It never knocks on a [decoy port](decoy-ports.md) of another server or probe, so the scan raises no alert there.

Its devices get the customer and the site of the server endpoint. Change them there (*Settings* of the endpoint), and new devices follow.

## Probe script

1. In *Settings → Discovery & Networks → Remote Network Probes*, enter a site name and press *Generate Enrollment Token*.
2. Run the shown command on the computer at the site within 15 minutes. The token works once; after that the probe has a key of its own in `~/.z9-probe.json`.
3. When it has reported, press *Import … device(s)*.

A probe from before 5.41 is called `lannoc-agent.py` and goes on working. Start `python3 z9-probe.py --interval 60` with systemd or cron to keep it running. `--subnet` sets the network, `--no-ports` skips the ports, and `--once` does a single scan ([all options](agent-command-line.md#network-probe)). A probe scans one network of up to 254 addresses, and has a page of its own under *RMM → Endpoints* for its customer, site and notes.

## Online and offline

- A device that is found is online. One that is no longer found is offline after three missed reports: with a scan every 15 minutes, that is after 45 minutes.
- When you turn a scan off or revoke a probe, the devices stay on the map.

## Where it is kept

| What | Where |
|---|---|
| The switch of a server | `rmm_agents.json` in the data folder |
| Probes and what they found | `v52_remote_probes.json` in the data folder |
| Imported devices | `topology.json` in the data folder |

## Who can use it

- The scan by a server: RMM roles with the right to manage agents, only for the endpoints of their customers.
- Probes, and importing devices: an administrator.

## What is not supported

- Devices that have only an IPv6 address are not found.
- The Python agent for other Linux devices can't scan.
- On a Mac, a device that was switched off can still be shown as online for up to 20 minutes longer.

## Program files

- `modules/rmm/z9-probe.py`: The network probe: one file that runs at another site and only makes outgoing connections
- `modules/integrations/z9_probe_hub.py`: Probes at other sites: they report their hosts over an outgoing connection, so the site opens no port
- `modules/rmm/z9_rmm_probe_mode.py`: The network scan by a server with the agent
