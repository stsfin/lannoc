# NetFlow collector

Z9 Control Center can receive flow exports from your router or switch, and show who talks to whom and how much.

## Where

Three cards show the same flows:

- **Stats → Live Top Talkers (NetFlow / sFlow / IPFIX)**: traffic per device over the last 5 minutes, with device names from the map.
- **Stats → NetFlow / sFlow / IPFIX Traffic Matrix**: conversations, top destination ports and cross-VLAN flows.
- **Audit → Network Intelligence: DHCP/ARP, SNMP Traps, NetFlow & VLAN Audit**: the flow list, with **Start NetFlow :2055** / **Stop NetFlow**.

A fourth card, **Stats → Bandwidth Blame-O-Meter (Top Consumers)**, shows the same flows as a short list: the 12 devices that moved the most data in the last 5 minutes, with their average speed. The bars compare each device with the one at the top. This card can't start the collector.

There is **one collector**. Starting or stopping it on any card starts or stops it for all three. Flows sent through the API also show on every card.

## What it receives

- **UDP 2055** (the port can be changed on the Top Talkers card, 1024–65535) and **UDP 6343** are opened together.
- **NetFlow v5** (UDP 2055): standard 24-byte header + 48-byte flow records.
- **NetFlow v9** (RFC 3954, UDP 2055): template flowsets (`id 0`) are cached per exporter and source ID; data flowsets (`id >= 256`) map IPv4/IPv6 addresses, destination port, protocol, bytes, packets and VLAN IDs into the conversation store. Data packets that arrive before their template are buffered briefly (up to 60 seconds) and decoded once the template arrives.
- **IPFIX / NetFlow v10** (RFC 7011, UDP 2055): template sets (`id 2`, including enterprise-specific and variable-length fields, plus template withdrawal) are cached per exporter and observation domain ID; data sets (`id >= 256`) decode the same standard IANA fields and buffer data that arrives before its template.
- **sFlow v5** (UDP 6343): standard and expanded flow samples decode raw Ethernet headers (with optional 802.1Q / QinQ VLAN tags, IPv4/IPv6, TCP/UDP) and extended switch VLAN data, scaling bytes and packets by the sample's sampling rate. Generic interface counter samples are decoded and counted.
- Datagrams that do not match any of these formats are counted as "other packets".
- If a port cannot be opened (for example another program already uses it), the card says so.

## Not covered

- NetFlow v9 / IPFIX options template records are skipped rather than displayed. If your router exports only a sample of its traffic over NetFlow or IPFIX, the figures show that sample and not the whole. sFlow is scaled up by its sampling rate.
- The decoders are tested with generated packets, not yet with exports from real routers or switches.
- sFlow v5 non-Ethernet raw headers are ignored; decoded sFlow interface counters are stored in memory and counted in status, not yet charted on a dedicated card.

## What it keeps

- Up to 1,000 conversations (source, destination, port, protocol, bytes, packets, first and last seen). When full, the 100 least recently seen are dropped.
- Saved to `netflow_talkers.json` in the data folder at most every 5 seconds, and loaded again after a restart.
- If the collector was switched on when the server stopped, it starts again on the next start.

## API

- `GET /api/v25/top-talkers`, `POST /api/v25/netflow/config` (start/stop, port).
- `GET /api/v52/netflow/matrix`, `POST /api/v52/netflow/start`, `/stop`, `/ingest` (a list of flow records; an empty list is refused).
- `GET /api/v59/netflow/top-talkers`, `POST /api/v59/netflow/control`, `POST /api/v59/netflow/ingest` (a list of flow records, at most 1,000 per call).

## Program files

- `modules/map/z9_netflow.py`: NetFlow / sFlow collector: one UDP listener and one flow store for every NetFlow card
- `modules/map/z9_blame_meter.py`: Who uses the connection right now, from the flows of the NetFlow collector
