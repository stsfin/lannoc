# Z9 Control Center — Module & File Sorting Guide

To keep the repository root readable and reflect Z9 Control Center's modular architecture, all backend (`.py`) and frontend (`.js`) program modules are organized into top-level folders by **module / main menu area** — the same way translation packs live under `lang/`.

---

## 1. Repository Root (Keep It Clean)

Only **entrypoints, HTML/PWA/brand assets, sample data, and top-level project configs** belong in the repository root:

- **Server entrypoint:** `serve_map.py` (the **only** `.py` file at root — enforced by `tests/test_lannoc_core.py`)
- **Web entrypoints & PWA:** `network-map.html`, `mobile.html`, `setup.html`, `sw.js`, `manifest.json`, `lannoc-extras.css`
- **Icons & brand assets:** `favicon.ico`, `lannoc-agent.ico`, `lannoc-icon.png` (SVG assets live under `svg/`)
- **Synthetic demo data:** `demo-topology.json`, `topology.json` (RFC 5737 / `192.168.50.0/24` only)
- **Project & deployment files:** `Dockerfile`, `docker-compose.yml`, `README.md`, `LICENSE`, `CHANGELOG.md`, `SECURITY.md`, etc.

Do **not** drop new `.py` or `lannoc-*.js` files into the root directory.

---

## 2. Where Does a New File Go?

Match the file to the main menu area or subsystem it serves:

| Folder | Main Menu / Subsystem | What Belongs Here | Examples |
|---|---|---|---|
| `core/` | **Shell, Auth, Settings, DB, Updates** | Shared runtime helpers, module registry, UI shell, icons, i18n loader, onboarding, WebSocket relay, TLS, self-update, backups, mailers, database drivers (`sqlite`/`pg`/`mysql`/`mssql`). | `core/lannoc_modules.py`, `core/lannoc_ws.py`, `core/lannoc-core.js`, `core/lannoc-shell.js`, `core/lannoc-i18n.js` |
| `map/` | **Map, Devices, Rack, IPAM, Services** | Topology visualization, live canvas, rack/IPAM views, 3D flyby, time-travel replay, device merge, service monitors, telemetry, visibility, guest Wi-Fi. | `map/lannoc_visibility.py`, `map/lannoc_services.py`, `map/lannoc-viz.js`, `map/lannoc-rack.js`, `map/lannoc-live.js` |
| `iot/` | **IoT & Smart Home** | Smart-home hubs, bridges, media players, and their UI tabs (IKEA Dirigera/Zigbee, Philips Hue, Home Assistant, Homey). | `iot/dirigera_client.py`, `iot/hue_client.py`, `iot/ha_client.py`, `iot/lannoc-hue.js`, `iot/lannoc-media.js` |
| `integrations/` | **Network, Cloud & Monitoring Vendors** | Vendor/cloud/hardware API & SNMP clients (Aruba, Asus, Azure, GCP, CheckMK, Fiber ONT, iLO, Nebula, Nokia SR OS, RouterOS, Sagemcom, SwOS, generic router/FW) and their vendor UI panels. | `integrations/routeros_client.py`, `integrations/snmp_client.py`, `integrations/azure_client.py`, `integrations/lannoc-azure.js` |
| `automation/` | **Automation, Flows, Stats & NOC Ops** | Visual Flow Builder, Ansible runner, NOC operations, WAN speedtest, AI/Copilot & Insights dashboards, NOC+ command palette/tools. | `automation/lannoc_automation.py`, `automation/lannoc_ansible.py`, `automation/lannoc-automation.js`, `automation/lannoc-insights.js` |
| `security/` | **Audit & Security** | Security Ops, Ed25519 signing, WebAuthn/Passkeys, CVE Radar & LAPS, TLS Certificate Radar, domain/cert tracking. | `security/lannoc_webauthn.py`, `security/lannoc_cve_laps.py`, `security/lannoc_ed25519.py`, `security/lannoc-security.js` |
| `rmm/` | **RMM, Remote Desktop, Patching & MSP** | RMM agent server/DB/routes/fleet/scripts/services, Remote Desktop, virtual display, Windows PTY, file relay, session log, maintenance windows, patch rings, policies, PSA, MSP/enterprise ops, ComStore, and Python agents (`lannoc-agent.py`, `lannoc-rmm-agent.py`). | `rmm/lannoc_rmm_agent.py`, `rmm/lannoc_policies.py`, `rmm/lannoc-rmm-console.js`, `rmm/lannoc-msp.js`, `rmm/lannoc-rmm-agent.py` |
| `lang/` | **Translations (31 Languages)** | Standalone UI language packs only (`lannoc-i18n-<iso>.js`). | `lang/lannoc-i18n-en.js`, `lang/lannoc-i18n-fi.js` |
| `svg/` | **SVG Brand & UI Assets** | Vector logos, favicons, wordmarks, and standalone SVG graphics served by the app (`serve_map.py` allowlists `svg/*.svg` automatically). | `svg/z9-logo.svg`, `svg/z9-favicon.svg`, `svg/z9-wordmark.svg` |

### Other Top-Level Directories (Non-Module)
- `agent-rust/` — Native Rust RMM agent source, tray app, and Windows installer scripts.
- `tests/` — Automated Python unit/smoke tests and i18n copy checks (`tests/_paths.py` bootstraps `sys.path`).
- `packaging/` — Windows PyInstaller/Inno Setup scripts (`packaging/windows/`) and agent script generator.
- `deploy/` — Linux `.deb`/`.rpm` build scripts, systemd service, Kubernetes/Helm manifests.
- `docs/` — Public documentation (`z9.fi` site + developer guides like this file).
- `release-notes/` — Per-release markdown notes (`vX.Y.Z.md`).

---

## 3. Naming Rules

1. **Name files by what they do — never by phase or version number.**
   - Good: `security/lannoc_dns_control.py`, `rmm/lannoc-patch-policies.js`, `integrations/unifi_client.py`
   - Bad: `rmm/lannoc_phase32.py`, `rmm/lannoc-rmm-phase33.js`, `core/lannoc_v64.py`
2. **Keep Python module names valid identifiers** (`snake_case.py`) so `import <name>` and PyInstaller `--hidden-import` discover them automatically.
   - Only standalone downloadable agent scripts use hyphens (`rmm/lannoc-agent.py`, `rmm/lannoc-rmm-agent.py`).
3. **Prefix frontend browser scripts with `lannoc-`** (`kebab-case`, e.g. `security/lannoc-dns-control.js`) so `STATIC_ASSET_ALLOWLIST` in `serve_map.py` and the HTML cache-buster pick them up automatically.

---

## 4. Checklist When Adding a New File

### Adding a new Python module (`<folder>/<module_name>.py`)
1. Place it in one of the 7 module folders (`core/`, `map/`, `iot/`, `integrations/`, `automation/`, `security/`, `rmm/`).
2. Import it normally (`import <module_name>`). `serve_map.py`, `tests/_paths.py`, `packaging/windows/build.ps1`, `Dockerfile`, Linux `.deb`/`.rpm`, and `.github/workflows/ci.yml` all include all 7 folders automatically.
3. **Watch `__file__` paths:** Because your module lives one level below repo root, use `Path(__file__).resolve().parent.parent` (or `DATA_DIR` / `APP_DIR` passed from `serve_map.py`) whenever referencing files at repo root.
4. Keep `tests/test_<feature>.py` starting with `import _paths  # noqa: F401` so `python -m unittest discover -s tests` resolves all module folders.

### Adding a new Frontend JS module (`<folder>/lannoc-<feature>.js`)
1. Place it in the matching module folder with the `lannoc-` prefix.
2. Add `<script src="<folder>/lannoc-<feature>.js"></script>` in `network-map.html` at the right load-order position.
   - `serve_map.py` automatically allowlists `<folder>/lannoc-*.js` and injects `?v=<version>-<sha>` cache-busting on `network-map.html`.
   - `Dockerfile`, `deploy/linux/build-deb.sh`, `deploy/linux/lannoc.spec`, `packaging/windows/build.ps1`, and `.github/workflows/ci.yml` (`node --check`) pick it up automatically.
3. If the module is lazy-loadable, register it in `FRONTEND_BUNDLE_MANIFEST` inside `rmm/lannoc_comstore_scale.py` using its `<folder>/lannoc-<feature>.js` path.

### Adding a brand-new top-level module folder (rare)
Only create a new top-level folder if a major new main-menu pillar doesn't fit any of the 7 existing folders. If you do, add the new folder name to:
1. `MODULE_DIRS` and the cache-buster regex in `serve_map.py`
2. `MODULE_DIRS` in `tests/_paths.py` and `tests/test_lannoc_core.py` (`test_py_compile_all_modules`)
3. `Dockerfile` (`COPY <folder>/ /app/<folder>/`)
4. `deploy/linux/build-deb.sh` and `deploy/linux/lannoc.spec`
5. `$moduleDirs` in `packaging/windows/build.ps1`
6. `.github/workflows/ci.yml` (`py_compile`, `pyflakes`, and `node --check`)
7. This guide (`docs/MODULE-LAYOUT.md`)
