# Threat Lists (IPs, DNS Domains & File Hashes)

Z9 Control Center compares NetFlow/sFlow traffic and enrolled RMM endpoint telemetry against public malware indicator lists from abuse.ch (Feodo Tracker, URLhaus, and MalwareBazaar).

## Where It Lives
- **Audit card**: *Audit → Connections to Known Malware Addresses (abuse.ch)*.
- **External lookup switch**: *Settings → Security & API → Outside Lookups & Privacy → Connections to Known Malware Addresses (abuse.ch)* (off by default).

## What It Does
- **Three abuse.ch feeds** (refreshed daily when enabled, or on demand via **Update Feeds**):
  - **Feodo Tracker**: malicious C2 IPv4 addresses (`feodotracker.abuse.ch`).
  - **URLhaus**: malicious IPv4 addresses **and** DNS domain names (`urlhaus.abuse.ch`).
  - **MalwareBazaar**: recent malware SHA-256 file hashes (`bazaar.abuse.ch`).
- **Network & endpoint matching** (every 10 minutes in the background, or on demand via **Scan**):
  - **NetFlow / sFlow flows**: flags conversations involving listed public IPv4 addresses (`Flow IP`).
  - **RMM endpoint open connections**: Rust and Python agents report established public remote connections (cached every 5 minutes), matched against Feodo Tracker and URLhaus IPs (`RMM IP`).
  - **RMM endpoint DNS queries**: Windows Rust agents report cached DNS names from `ipconfig /displaydns`, matched against URLhaus domains (`DNS`).
  - **RMM endpoint file hashes**: Rust and Python agents compute SHA-256 hashes of candidate scripts/executables in temporary folders (< 20 MB, up to 25 files), matched against MalwareBazaar (`SHA-256`).
- **Alerts**: Fires `known_bad_address`, `known_bad_domain`, and `known_bad_file_hash` alerts on matches.

## Where Data Is Stored
- `threat_radar_cache.json` in the data folder: cached IP, domain, and SHA-256 lists, timestamps, and latest matches.
- Per-endpoint `open_connections`, `dns_queries`, and `file_hashes` are stored under `telemetry` in the RMM state store.

## Limitations & Notes
- Disabled by default until enabled under *Settings → Security & API → Outside Lookups & Privacy*.
- Linux and macOS agents do not have a unified OS-wide DNS cache like Windows `ipconfig /displaydns`, so DNS query reporting is currently populated on Windows endpoints (while open connections and temp file hashes are collected across Linux, macOS, and Windows).
- Live fetches against `abuse.ch` and real-endpoint collection have been verified with synthetic payloads and unit tests; live behavior on production endpoints requires updating agents to a build containing `threat_ioc.rs` / updated `z9-rmm-agent.py`.

## Program files

- `modules/security/z9_threat_radar.py`: Compares addresses, names and files with public threat lists
