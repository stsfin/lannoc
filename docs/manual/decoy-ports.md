# Decoy Ports on Servers & Probes

## Where in the UI

- *Audit → LAN Honeypot / Canary Sensors* (and *Audit → Canary Port Traps* for traps on the Z9 server itself)

## What it does today

- **End-to-end delivery to probes & server agents**:
  - Network probes (`modules/rmm/lannoc-agent.py`) receive their assigned `decoy_ports` on every `POST /api/v52/probe/report` check-in, bind real TCP listeners via `_DecoyPortManager`, detect ports already in use without crashing, and report both `{bound_ports, failed_ports}` and live TCP knocks to `POST /api/v63/honeypot/sensor-report` using their probe token.
  - Server-role Rust RMM agents (`agent-rust/src/main.rs`) receive their assigned `decoy_ports` on every `POST /api/v56/rmm-agent/telemetry` check-in, bind real `TcpListener` sockets via `reconcile_decoy_ports`, record occupied ports in `failed_ports`, and report knocks with their Bearer token.
- **Honest listening status & Audit UI**: `GET /api/v63/honeypot/config` reports `listening: true` only when at least one assigned sensor reports active `bound_ports`, and *Audit → LAN Honeypot / Canary Sensors* shows green `:port` badges for listening ports, amber `⚠ :port` warnings for ports already in use, and every reported knock correlated with the map.

## Switching it on

The page has no form for it yet. An administrator sends the choice to `POST /api/v63/honeypot/config`:

```json
{"enabled": true, "acknowledged_risks": true, "sensor_ids": ["<agent or probe ID>"],
 "decoys": [{"port": 2222, "service": "SSH", "enabled": true}]}
```

- A sensor can be an agent whose role is *Server*, or a network probe. It opens the ports at its next check-in, up to 12 of them.
- A port that another program uses is tried again at every check-in.
- A knock is listed on the card. It does not send an alert yet.

## Where data is stored

- Decoy configuration: `honeypot_config.json` in the data directory.
- Live per-sensor bound/failed port status: `honeypot_sensor_status.json` in the data directory.
- Reported knocks: `honeypot_events.json` in the data directory.
