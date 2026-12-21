# Z9 Control Center — Module & File Sorting Guide

To keep the repository root readable and reflect Z9 Control Center's modular architecture, all backend (`.py`) and frontend (`.js`) program modules are organized into top-level folders by **module / main menu area** — the same way translation packs live under `lang/`.

---

## 1. Repository Root (Keep It Clean)

Only **entrypoints, HTML/PWA/brand assets, sample data, and top-level project configs** belong in the repository root:

- **Server entrypoint:** `serve_map.py` (the **only** `.py` file at root — enforced by `tests/test_lannoc_core.py`)
- **Web entrypoints & PWA:** `network-map.html`, `mobile.html`, `setup.html`, `sw.js`, `manifest.json`, `lannoc-extras.css`
- **Icons & brand assets:** `favicon.ico`, `lannoc-agent.ico`, `lannoc-icon.png` (SVG assets live under `svg/`)
- **Sample map:** `topology.json` (RFC 5737 / `192.168.50.0/24` only). It stays at root because a checkout uses the repo root as its data folder.
- **Project & deployment files:** `Dockerfile`, `docker-compose.yml`, `README.md`, `LICENSE`, `CHANGELOG.md`, `SECURITY.md`, etc.

Do **not** drop new `.py` or `lannoc-*.js` files into the root directory.

---

## 2. Where Does a New File Go?

Match the file to the main menu area or subsystem it serves:

| Folder | Main Menu / Subsystem | What Belongs Here | Examples |
|---|---|---|---|
| `core/` | **Shell, Auth, Settings, DB, Updates** | Shared runtime helpers, module registry, UI shell, icons, i18n loader, onboarding, WebSocket relay, TLS, self-update, backups, mailers, database drivers (`sqlite`/`pg`/`mysql`/`mssql`). | `core/lannoc_modules.py`, `core/lannoc_auth.py`, `core/lannoc_ws.py`, `core/lannoc-modules.js`, `core/lannoc-core.js`, `core/lannoc-shell.js`, `core/lannoc-i18n.js` |
| `map/` | **Map, Devices, Rack, IPAM, Services** | Topology visualization, live canvas, rack/IPAM views, 3D flyby, time-travel replay, device merge, service monitors, telemetry, visibility, guest Wi-Fi. | `map/lannoc_visibility.py`, `map/lannoc_services.py`, `map/lannoc-viz.js`, `map/lannoc-rack.js`, `map/lannoc-live.js` |
| `iot/` | **IoT & Smart Home** | Smart-home hubs, bridges, media players, and their UI tabs (IKEA Dirigera/Zigbee, Philips Hue, Home Assistant, Homey). | `iot/dirigera_client.py`, `iot/hue_client.py`, `iot/ha_client.py`, `iot/lannoc-hue.js`, `iot/lannoc-media.js` |
| `integrations/` | **Network, Cloud & Monitoring Vendors** | Vendor/cloud/hardware API & SNMP clients (Aruba, Asus, Azure, GCP, CheckMK, Fiber ONT, iLO, Nebula, Nokia SR OS, RouterOS, Sagemcom, SwOS, generic router/FW) and their vendor UI panels. | `integrations/routeros_client.py`, `integrations/snmp_client.py`, `integrations/azure_client.py`, `integrations/lannoc-azure.js` |
| `automation/` | **Automation, Flows, Stats & NOC Ops** | Visual Flow Builder, Ansible runner, NOC operations, WAN speedtest, AI/Copilot & Insights dashboards, NOC+ command palette/tools. | `automation/lannoc_automation.py`, `automation/lannoc_ansible.py`, `automation/lannoc-automation.js`, `automation/lannoc-insights.js` |
| `security/` | **Audit & Security** | Security Ops, Ed25519 signing, WebAuthn/Passkeys, CVE Radar & LAPS, TLS Certificate Radar, domain/cert tracking. | `security/lannoc_webauthn.py`, `security/lannoc_cve_laps.py`, `security/lannoc_ed25519.py`, `security/lannoc-security.js` |
| `rmm/` | **RMM, Remote Desktop, Patching & MSP** | RMM agent server/DB/routes/fleet/scripts/services, Remote Desktop, virtual display, Windows PTY, file relay, session log, maintenance windows, patch rings, policies, PSA, MSP/enterprise ops, ComStore, and Python agents (`lannoc-agent.py`, `lannoc-rmm-agent.py`). | `rmm/lannoc_rmm_agent.py`, `rmm/lannoc_policies.py`, `rmm/lannoc_noc_pro.py`, `rmm/lannoc-rmm-console.js`, `rmm/lannoc-rmm-noc-pro.js`, `rmm/lannoc-msp.js`, `rmm/lannoc-rmm-agent.py` |
| `lang/` | **Translations (31 Languages)** | Standalone UI language packs only (`lannoc-i18n-<iso>.js`). | `lang/lannoc-i18n-en.js`, `lang/lannoc-i18n-fi.js` |
| `svg/` | **SVG Brand & UI Assets** | Vector logos, favicons, wordmarks, and standalone SVG graphics served by the app (`serve_map.py` allowlists `svg/*.svg` automatically). | `svg/z9-logo.svg`, `svg/z9-favicon.svg`, `svg/z9-wordmark.svg` |

### Other Top-Level Directories (Non-Module)
- `agent-rust/` — Native Rust RMM agent source, tray app, and Windows installer scripts.
- `tests/` — Automated Python unit/smoke tests and i18n copy checks (`tests/_paths.py` bootstraps `sys.path`).
- `packaging/` — Windows PyInstaller/Inno Setup scripts (`packaging/windows/`) and agent script generator.
- `deploy/` — Linux `.deb`/`.rpm` build scripts, systemd service, Kubernetes/Helm manifests.
- `docs/` — Public documentation (`z9.fi` site + developer guides like this file).
- `release-notes/` — Per-release markdown notes (`vX.Y.Z.md`).
- `demo/` — Synthetic demo data only: `demo-topology.json` (the demo map and the seed for new Docker installs), and later interactive feature demos. Served as `/demo/<name>.json`. Same rule as the sample map: `192.168.50.0/24` and RFC 5737 addresses only, checked by CI.
- `playbooks/` — Example Ansible playbooks (`*.yml`) bundled with the Windows build for the Ansible runner. Data, not code.
- `netbrain/` — `netbrain_sidecar.py`, a separate program that runs on an edge NPU box (Orange Pi / Rockchip) and that Z9 calls over HTTP. It is not imported by the server and is left out of the Docker image (`.dockerignore`).

---

## 3. Naming Rules

1. **Name files by what they do — never by phase or version number.**
   - Good: `security/lannoc_dns_control.py`, `rmm/lannoc-patch-policies.js`, `integrations/unifi_client.py`
   - Bad: `rmm/lannoc_phase32.py`, `rmm/lannoc-rmm-phase33.js`, `core/lannoc_v64.py`, `tests/test_v5221_fixes.py`
   - The same goes for tests, file header comments (no "Phase 25.13" or "v3.8.0" tags) and `window.*` globals (`window.LanNocDnsControl`, not `window.LanNocPhase31`).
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

---

## 5. Keeping Features Modular

Z9 is meant to scale from a Home Lite install to a full Enterprise MSP by switching modules on and off (`core/lannoc_modules.py`). That only works if every feature is a self-contained block that lines up with a module switch. These rules are for everyone who changes this repository, human or AI (Claude, Gemini, …).

### 5.1 One feature, one block, one name
A feature is one thing a user can name ("DNS Zones", "Quick Jobs", "LAPS"). It gets the same name in every layer:

| Layer | File | Example |
|---|---|---|
| Backend logic | `<folder>/lannoc_<feature>.py` | `security/lannoc_dns_control.py` |
| HTTP routes | `handle_<feature>_get/post(handler, path, …) -> bool` in that module (pattern: `rmm/lannoc_rmm_routes.py`) | `handle_dns_control_post(...)` |
| UI | `<folder>/lannoc-<feature>.js` | `security/lannoc-dns-control.js` |
| Tests | `tests/test_<feature>.py` | `tests/test_dns_control.py` |
| Translations | one key prefix per feature, in all 31 packs | `v87Dns…` today; new features use a feature prefix such as `dnsCtl…` |
| Module switch | a key in `MODULE_KEYS` | `dns_zones` |

### 5.2 No grab-bag files
- A file holds **one feature**, or several small features under **one module switch**. If the header has to list unrelated things ("maintenance windows, log tail, TLS radar and Docker fleet"), split it.
- Rough size limits: about **1,000 lines** for a Python module and **600 lines** for a UI file. Past that, look for the seam.
- **Never** add a new feature to an existing file because it is "close by" or was made in the same session. Make a new file.
- Known grab bags still waiting to be split (don't add to them): `automation/lannoc_ops.py`, `core/lannoc_core_features.py`, `automation/lannoc_noc_features.py`, `map/lannoc_services.py`, `rmm/lannoc_rmm_features.py`, `rmm/lannoc_msp.py`, `rmm/lannoc-rmm-fleet-ops.js`, `rmm/lannoc-rmm-msp-hub.js`, `rmm/lannoc-rmm-enterprise.js`.

### 5.3 A switch that is off means off
When a feature has a module switch, all of these must respect it:
1. **Server routes** answer `403 {"ok": false, "error_key": "moduleDisabled"}` when `is_module_enabled(DATA_DIR, "<key>")` is false.
2. **Background threads** check the switch on every run (see `start_auto_renew_loop` in `security/lannoc_dns_control.py`).
3. **The UI** does not mount its tab or card (`LanNocModules` hides top-bar tabs; cards check `/api/v56/modules` before they render).
4. **The bundle plan**: register the UI file in `FRONTEND_BUNDLE_MANIFEST` (`rmm/lannoc_comstore_scale.py`) with its switch.

Honest status: today most switches only hide top-bar tabs. The server checks a switch only for the DNS auto-renew loop, and every script is still loaded from `network-map.html`, so `FRONTEND_BUNDLE_MANIFEST` is a plan, not real lazy loading. New features must follow 5.3 anyway; old ones are brought in line when they are split.

Adding a switch: add the key to `MODULE_KEYS` and to **all three** `PROFILES`, add its label to the Settings card in `core/lannoc-modules.js`, and translate the label in all 31 packs.

### 5.4 Use the shared helpers, never copy or replace them
- **Browser:** `window.LanMapCore` (from `core/lannoc-core.js`) has `t`, `esc`, `fetchJson` (adds auth, translates `error_key`), `toast`, `safeHttpUrl`, `copyText`, `ensureSettingsCard(id, category)`, `authHeaders`, `nodeIp`. Use them instead of writing your own copies.
  - **Never assign** `window.LanMapCore = {...}`; add to it with `Object.assign(window.LanMapCore, {...})`. Replacing it once silently removed `toast` and `safeHttpUrl` for every later script.
  - There is no `window.showToast`. Show messages with `LanMapCore.toast(msg, "ok" | "err")`.
- **Settings cards** go in `#settings-view .settings-grid` (use `ensureSettingsCard`), carry `data-settings-cat`, call `window._refreshSettingsHub?.()` after inserting, and redraw on `window` event `lanmap:langchange`.
- **Python:** shared file and JSON helpers live in `core/lannoc_common.py` (`read_json`, `write_json`, `append_audit`, `now_iso`). Audited actions go to `lannoc_comstore_scale.append_compliance_audit(...)`.
- **One global per UI file**, named after the feature (`window.LanNocDnsControl`), exposing only what other files call.

### 5.5 Every feature ships complete
- No hardcoded UI text: everything goes through `t()` and is translated in all 31 packs; server errors carry `error_key` + `error_params`.
- No made-up claims in UI or docs (provider counts, "signed with…", "zero ports"): check the code first.
- Tests with synthetic data only (RFC 5737 addresses, `example.com`), in **both directions** for anything that reads and writes (import → export, save → load).
- One feature per commit, with a CHANGELOG line that names the files.

### 5.6 Splitting an existing grab bag
1. List the features in the file and the module switch each belongs to.
2. Move each feature to its own `lannoc_<feature>.py` / `lannoc-<feature>.js`, keeping function names. In the old Python module, re-export with `from lannoc_<feature> import X  # noqa: F401` so old imports keep working (example: `AuthManager` in `automation/lannoc_ops.py` now comes from `core/lannoc_auth.py`).
3. Update the `<script>` tags, `FRONTEND_BUNDLE_MANIFEST`, tests that name the file, and the list in 5.2.
4. Run the full test suite and open the affected screens in a browser before committing.
