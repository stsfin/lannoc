# Decoy Ports on Servers & Probes

## Where in the UI

- *Audit → LAN Honeypot / Canary Sensors* (and *Audit → Canary / Honeypot Port Trap* for traps on the Z9 server itself)

## What it does today

- **Choose sensors and ports on the Audit card**: Under *Audit → LAN Honeypot / Canary Sensors*, administrators can enable decoy ports, confirm the warning, tick any enrolled server-role RMM agent or network probe, toggle or add/remove up to 12 TCP decoy ports, and click **Save**.
- **End-to-end delivery to probes & server agents**:
  - Network probes (`modules/rmm/z9-probe.py`) receive their assigned `decoy_ports` on every `POST /api/v52/probe/report` check-in, bind real TCP listeners via `_DecoyPortManager`, detect ports already in use without crashing, and report both `{bound_ports, failed_ports}` and live TCP knocks to `POST /api/v63/honeypot/sensor-report` using their probe token.
  - Server-role Rust RMM agents (`agent-rust/src/agent/decoys.rs`) receive their assigned `decoy_ports` on every `POST /api/v56/rmm-agent/telemetry` check-in, bind real `TcpListener` sockets via `reconcile_decoy_ports`, record occupied ports in `failed_ports`, and report knocks with their Bearer token.
- **Honest listening status & alerts on knocks**:
  - `GET /api/v63/honeypot/config` reports `listening: true` only when at least one assigned sensor reports active `bound_ports`, and the Audit card shows green `:port` badges for listening ports and amber `:port` warnings for ports already in use.
  - Every knock is correlated with the map, listed under *Recent knocks*, logged as a deduplicated critical alert ticket, and sent through Z9's configured alert channels (Discord, Telegram, email, webhooks, Web Push, and Android Companion).
  - A port that another program uses is retried at every check-in.
- **Windows Firewall**: the agent adds the rule *Z9 decoy ports*. It opens exactly these ports, only for the agent's own program and only for private addresses, and goes away when the last port is off or the agent is removed. The agent does this only on servers where *Remote Exec* is allowed. On others the card says that the firewall may block the ports: allow them there yourself.
- **IPv6**: with *Enable IPv6 Support* on, decoy ports listen on IPv6 too, see [IPv6](ipv6-and-tunnels.md#messages-flows-and-decoy-ports-over-ipv6).

## Where data is stored

- Decoy configuration: `honeypot_config.json` in the data directory.
- Live per-sensor bound/failed port status: `honeypot_sensor_status.json` in the data directory.
- Reported knocks: `honeypot_events.json` in the data directory.

## Hardware testing

- The [scan by a server](network-probes.md) leaves decoy ports alone. The probe script does not: if a decoy uses one of the ports it tries, start the probe with `--no-ports`.
- Backend configuration, probe TCP binding, port-in-use detection, knock reporting, and alert dispatch are verified by `tests/test_honeypot_sensors_routes.py`. Live testing on deployed Linux probes and compiled Windows/Linux Rust server agents is tracked in [the list of open tests](../TO-TEST.md).

## Program files

- `modules/security/z9_honeypot_sensors.py`: Decoy ports on servers and probes: where they are, and who touched them
- `modules/security/z9_canary_ports.py`: Canary ports: traps on the Z9 server that raise an alert when somebody touches them
- `modules/core/z9_listen.py`: The ports where Z9 waits for others: syslog, SNMP traps, NetFlow and decoy ports
