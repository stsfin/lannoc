# NetFlow collector

Z9 Control Center can receive flow exports from your router or switch, and show who talks to whom and how much.

## Where

Three cards show the same flows:

- **Stats → Live Top Talkers (NetFlow v5)**: traffic per device over the last 5 minutes, with device names from the map.
- **Stats → NetFlow v5 Traffic Matrix**: conversations, top destination ports and cross-VLAN flows. **Ingest Sample Flows** adds demo flows.
- **Audit → Network Intelligence: DHCP/ARP, SNMP Traps, NetFlow & VLAN Audit**: the flow list, with **Start NetFlow :2055** / **Stop NetFlow**.

There is **one collector**. Starting or stopping it on any card starts or stops it for all three. Flows sent through the API also show on every card.

## What it receives

- **UDP 2055** (the port can be changed on the Top Talkers card, 1024–65535) and **UDP 6343** are opened together.
- **Only NetFlow v5 is decoded.** Other datagrams (NetFlow v9, IPFIX, sFlow) are counted as "other packets" but not decoded. Set your router to export NetFlow **v5**. Decoding the other formats is on the [roadmap](../ROADMAP.md).
- If a port cannot be opened (for example another program already uses it), the card says so.

## What it keeps

- Up to 1,000 conversations (source, destination, port, protocol, bytes, packets, first and last seen). When full, the 100 least recently seen are dropped.
- Saved to `netflow_talkers.json` in the data folder at most every 5 seconds, and loaded again after a restart.
- If the collector was switched on when the server stopped, it starts again on the next start.

## API

- `GET /api/v25/top-talkers`, `POST /api/v25/netflow/config` (start/stop, port).
- `GET /api/v52/netflow/matrix`, `POST /api/v52/netflow/start`, `/stop`, `/ingest` (sample or posted flows).
- `GET /api/v59/netflow/top-talkers`, `POST /api/v59/netflow/control`, `POST /api/v59/netflow/ingest` (a list of flow records, at most 1,000 per call).
