# Roadmap

Work that is planned but not built yet. An item moves to the CHANGELOG when it ships, and its UI text and manual page are updated in the same commit.

## Telemetry

### NetFlow v9, IPFIX and sFlow decoding

Today the collector decodes only NetFlow v5 (see [the NetFlow manual page](manual/netflow.md)). Datagrams in the other formats arrive and are counted as "other packets", but their flows are dropped.

To do:

- **NetFlow v9 and IPFIX** on the NetFlow port (UDP 2055): read template records, keep the templates per exporter and observation domain, and decode data records with them. Map the fields the cards use (addresses, ports, protocol, bytes, packets, VLAN) into the same conversation store as v5. Handle data that arrives before its template.
- **sFlow v5** on UDP 6343 (the port is already opened): decode flow samples (raw packet headers for Ethernet, VLAN, IPv4/IPv6, TCP/UDP) and counter samples, and scale bytes and packets by the sampling rate.
- Tests with captured or generated datagrams for each format, in both directions where an API is involved.
- When it ships: put the card titles back to name the formats ("NetFlow / sFlow / IPFIX Traffic Matrix"), in all 31 language packs, and update the manual page.
