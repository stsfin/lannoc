# Module Layout & RMM Agent Parity

Follow `docs/MODULE-LAYOUT.md` strictly on every change.

## 1. Repository Root & Directory Layout
- **Keep repo root minimal**: Only `serve_map.py` (the sole `.py` file at root), web entrypoints (`network-map.html`, `mobile.html`, `setup.html`, `sw.js`, `manifest.json`, stylesheets), raster/ICO icons, synthetic `topology.json`, and top-level project/Docker/doc files.
- **Feature modules live under `modules/<area>/`** (enforced by `tests/test_z9_core.py`):
  - `modules/core/` — shared runtime, auth, module switches, UI shell, icons, i18n loader, WS, TLS, updates, backups, mailers, DB drivers, Store/server move.
  - `modules/map/` — map canvas, live view, devices, CMDB, rack/IPAM, cable book, services, telemetry, guest Wi-Fi, replay, 3D tags.
  - `modules/iot/` — Dirigera, Hue, Home Assistant, Homey, media, PrusaLink.
  - `modules/integrations/` — router, switch, fiber, SNMP, cloud, monitoring vendor clients.
  - `modules/automation/` — visual flows, Ansible, NOC ops, stats/insights, incident links, WAN speedtest.
  - `modules/security/` — security ops, Ed25519, WebAuthn, CVE Radar, LAPS, TLS Radar, DNSControl/ACME, cert tracker, API tokens.
  - `modules/rmm/` — RMM server/DB/routes/UI, remote desktop, terminal, file relay, patching, policies, tickets, knowledge base, MSP, ComStore, Python agents (`z9-rmm-agent.py`).
  - `modules/demo/` — synthetic demo JSON data (RFC 5737 / `192.168.50.0/24` only).
- **Top-level asset directories**: `lang/` (41 standalone `z9-i18n-*.js` packs) and `svg/` (`z9-*.svg`).
- **`__file__` depth**: Modules in `modules/<area>/` are two levels below repo root — use `Path(__file__).resolve().parents[2]` (or `DATA_DIR` / `APP_DIR`).

## 2. Naming & Single-Feature Discipline
- **Name by feature, never by phase or version**: No `_phaseXX`, `-vXX`, `test_v5221_*`, or phase tags in new files.
- **One feature, one name** across backend (`modules/<area>/z9_<feature>.py`), UI (`modules/<area>/z9-<feature>.js`), tests (`tests/test_<feature>.py`), manual page (`docs/manual/<feature>.md`), and i18n prefix.
- **Avoid grab-bag files**: Keep Python modules focused (~1,000 lines max) and JS modules concise (~600 lines max). Do not tack unrelated features onto existing large files.

## 3. Module Switches & Shared Helpers
- **A switch that is off means off**: Check `is_module_enabled(DATA_DIR, "<key>")` in server routes (returning `403 {"ok": false, "error_key": "moduleDisabled"}`) and background threads, hide UI tabs/cards when off, and register UI files in the frontend manifest.
- **Use shared helpers, never copy or overwrite them**:
  - **Browser**: Use `window.Z9Core` (`t`, `esc`, `ico`, `fetchJson`, `postJson`, `toast`, `safeHttpUrl`, `copyText`, `newSettingsCard`, `redrawCard`, `authHeaders`, `nodeIp`). Never reassign `window.Z9Core = {...}` (use `Object.assign`) and never call `window.showToast` (it does not exist). Mount Settings cards via `newSettingsCard`, call `window._refreshSettingsHub?.()`, and redraw on `z9:langchange`.
  - **Python**: Use `modules/core/z9_common.py` (`read_json`, `write_json`, `append_audit`, `now_iso`, `KeyedError`).

## 4. Rust & Python RMM Agent Parity
- **Check both agents on every agent change**: Whenever updating, fixing, or adding capabilities to the Rust RMM agent (`agent-rust/`), check the Python RMM agent (`modules/rmm/z9-rmm-agent.py` and embedded installer logic) to see if it needs the matching change.
- **Keep behavior & version reporting aligned**: Heartbeat payloads, version strings (`agent-rust/Cargo.toml` = `X.Y.Z`, `modules/rmm/z9-rmm-agent.py` `AGENT_VERSION = "X.Y.Z-py"`, enforced by `tests/test_z9_core.py`), remote exec, self-update, PTY/Remote Desktop/File Manager, and security checks should stay consistent where applicable.
- **Document intentional differences**: If a capability is specific to one runtime or OS, state that explicitly in the manual page and reply.
