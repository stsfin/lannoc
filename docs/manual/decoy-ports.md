# Decoy Ports on Servers & Probes

## Where in the UI

- *Audit → Honeypot / Decoy Sensors* (and *Audit → Canary Port Traps* for traps on the Z9 server itself)

## What it does today

- **Sensor & decoy port configuration**: Admins can select server-role RMM agents or network probes as decoy sensors and configure up to 12 TCP decoy ports (`GET` / `POST /api/v63/honeypot/config`) after acknowledging the port-conflict warning.
- **Port-in-use detection & authenticated sensor reporting**: `DecoyPortListener` binds each assigned TCP decoy port, records any already-occupied port in `failed_ports` (without crashing), and accepts incoming knocks. Enrolled server agents and probes report bound ports, port-in-use warnings, and TCP knocks to `POST /api/v63/honeypot/sensor-report` authenticated with their Bearer / `X-Probe-Token` token.
- **Honest listening state**: `GET /api/v63/honeypot/config` reports `listening: true` only when at least one assigned sensor has reported active `bound_ports` in `sensor_status`.
- **Map correlation**: Every reported knock is matched against the Z9 topology by source IP or MAC and stored in the decoy event log (`GET /api/v63/honeypot/events`).

## Where data is stored

- Decoy configuration: `honeypot_config.json` in the data directory.
- Per-sensor live bound/failed port status: `honeypot_sensor_status.json` in the data directory.
- Recorded decoy knocks: `honeypot_events.json` in the data directory.

## Limits & untested paths

- `DecoyPortListener` and `POST /api/v63/honeypot/sensor-report` are verified on real loopback TCP sockets and live HTTP in automated tests; wiring the compiled Rust agent binary and deployed probe script to run `DecoyPortListener` automatically on real hosts remains open.
