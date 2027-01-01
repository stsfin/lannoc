# Z9 Control Center — Module & File Sorting Guide

To keep the repository root readable and reflect Z9 Control Center's modular architecture, all backend (`.py`) and frontend (`.js`) program modules live under `modules/`, one folder per **module / main menu area**. Only translations (`lang/`) and SVG graphics (`svg/`) sit next to it at the root.

---

## 1. Repository Root (Keep It Clean)

Only **entrypoints, HTML/PWA/brand assets, sample data, and top-level project configs** belong in the repository root:

- **Server entrypoint:** `serve_map.py` (the **only** `.py` file at root — enforced by `tests/test_z9_core.py`)
- **Web entrypoints & PWA:** `network-map.html`, `mobile.html`, `setup.html`, `sw.js`, `manifest.json`
- **Icons & brand assets:** `favicon.ico`, `lannoc-agent.ico`, `lannoc-icon.png` (SVG assets live under `svg/`)
- **Sample map:** `topology.json` (RFC 5737 / `192.168.50.0/24` only). It stays at root because a checkout uses the repo root as its data folder.
- **Project & deployment files:** `Dockerfile`, `docker-compose.yml`, `README.md`, `LICENSE`, `CHANGELOG.md`, `SECURITY.md`, etc.

Do **not** drop new `.py` or `z9-*.js` files into the root directory, and do not add module folders at the root (`tests/test_z9_core.py` fails if `core/`, `rmm/`, `demo/` or the like appear there).

---

## 2. Where Does a New File Go?

Match the file to the main menu area or subsystem it serves:

| Folder | Main Menu / Subsystem | What Belongs Here | Examples |
|---|---|---|---|
| `modules/core/` | **Shell, Auth, Settings, DB, Updates** | Shared runtime helpers, module registry, UI shell, icons, i18n loader, onboarding, WebSocket relay, TLS, self-update, backups, mailers, database drivers (`sqlite`/`pg`/`mysql`/`mssql`). | `modules/core/z9_modules.py`, `modules/core/z9_auth.py`, `modules/core/z9_ws.py`, `modules/core/z9-modules.js`, `modules/core/z9-core.js`, `modules/core/z9-tools-tab.js`, `modules/core/z9-i18n.js` |
| `modules/map/` | **Map, Devices, Rack, IPAM, Services** | Topology visualization, live canvas, rack/IPAM views, 3D flyby, time-travel replay, device merge, service monitors, telemetry, visibility, guest Wi-Fi. | `modules/map/z9_linked_sites.py`, `modules/map/z9_services.py`, `modules/map/z9-floorplan.js`, `modules/map/z9-rack.js`, `modules/map/z9-live-feed.js` |
| `modules/iot/` | **IoT & Smart Home** | Smart-home hubs, bridges, and their UI tabs (IKEA Dirigera/Zigbee, Philips Hue, Home Assistant, Homey). | `modules/iot/dirigera_client.py`, `modules/iot/hue_client.py`, `modules/iot/ha_client.py`, `modules/iot/z9-hue.js`, `modules/iot/z9-dirigera.js` |
| `modules/integrations/` | **Network, Cloud & Monitoring Vendors** | Vendor/cloud/hardware API & SNMP clients (Aruba, Asus, Azure, GCP, CheckMK, Fiber ONT, iLO, Nebula, Nokia SR OS, RouterOS, Sagemcom, SwOS, generic router/FW) and their vendor UI panels. | `modules/integrations/routeros_client.py`, `modules/integrations/snmp_client.py`, `modules/integrations/azure_client.py`, `modules/integrations/z9-azure.js` |
| `modules/automation/` | **Automation, Flows, Stats & NOC Ops** | Visual Flow Builder, Ansible runner, NOC operations, WAN speedtest, AI/Copilot & Insights dashboards, NOC+ command palette/tools. | `modules/automation/z9_flow_engine.py`, `modules/automation/z9_ansible.py`, `modules/automation/z9-flow-builder.js`, `modules/automation/z9-incident-log.js` |
| `modules/security/` | **Audit & Security** | Security Ops, Ed25519 signing, WebAuthn/Passkeys, CVE Radar & LAPS, TLS Certificate Radar, domain/cert tracking. | `modules/security/z9_webauthn.py`, `modules/security/z9_laps.py`, `modules/security/z9_ed25519.py`, `modules/security/z9-canary-ports.js` |
| `modules/rmm/` | **RMM, Remote Desktop, Patching & MSP** | RMM agent server/DB/routes/fleet/scripts/services, Remote Desktop, virtual display, Windows PTY, file relay, end of abandoned live sessions, session log, maintenance windows, patch rings, policies, PSA, MSP/enterprise ops, ComStore, and Python agents (`z9-probe.py`, `z9-rmm-agent.py`). | `modules/rmm/z9_rmm_agent.py`, `modules/rmm/z9_policies.py`, `modules/rmm/z9_quick_jobs.py`, `modules/rmm/z9-rmm-store.js` (what the RMM page knows), `modules/rmm/z9-rmm-page.js` (draws it), `modules/rmm/z9-rmm-endpoint-*.js` (one file per tab of an endpoint), `modules/rmm/z9-rmm-endpoint-tools.js` (follow a command from a card), `modules/rmm/z9-rmm-noc-pro.js`, `modules/rmm/z9-rmm-hubs.js` (tabs of the RMM page), `modules/rmm/z9-rmm-agent.py` |
| `lang/` | **Translations (41 Languages)** | Standalone UI language packs only (`z9-i18n-<iso>.js`). | `lang/z9-i18n-en.js`, `lang/z9-i18n-fi.js` |
| `modules/demo/` | **Demo Data** | Synthetic demo data only: `demo-topology.json` (the demo map and the seed for new Docker installs), and later interactive feature demos. Served as `/modules/demo/<name>.json`. Same rule as the sample map: `192.168.50.0/24` and RFC 5737 addresses only, checked by CI. Data, not code, so it is not in `MODULE_DIRS`. | `modules/demo/demo-topology.json` |
| `svg/` | **SVG Brand & UI Assets** | Vector logos, favicons, wordmarks, and standalone SVG graphics served by the app (`serve_map.py` allowlists `svg/*.svg` automatically). | `svg/z9-logo.svg`, `svg/z9-favicon.svg`, `svg/z9-wordmark.svg` |

### Other Top-Level Directories (Non-Module)
- `agent-rust/` — Native Rust RMM agent source, tray app, and Windows installer scripts (see [agent-rust/MODULE-LAYOUT.md](../agent-rust/MODULE-LAYOUT.md)).
- `android-app/` — Android Companion app (Kotlin, direct SSE, zero FCM; see [android-app/MODULE-LAYOUT.md](../android-app/MODULE-LAYOUT.md)).
- `tests/` — Automated Python unit/smoke tests and i18n copy checks (`tests/_paths.py` bootstraps `sys.path`).
- `packaging/` — Windows PyInstaller/Inno Setup scripts (`packaging/windows/`) and agent script generator.
- `deploy/` — Linux `.deb`/`.rpm` build scripts, systemd service, Kubernetes/Helm manifests.
- `docs/` — Public documentation (`z9.fi` site + developer guides like this file).
- `release-notes/` — Per-release markdown notes (`vX.Y.Z.md`).
- `playbooks/` — Example Ansible playbooks (`*.yml`) bundled with the Windows build for the Ansible runner. Data, not code.
- `netbrain/` — `netbrain_sidecar.py`, a separate program that runs on another computer, for example an NPU box (Orange Pi / Rockchip), and that Z9 calls over HTTP. `z9_device_model.py` is its model for device types, with the weights in `z9-device-types.json`. It is not imported by the server and is left out of the Docker image (`.dockerignore`).

---

## 3. Naming Rules

1. **Name files by what they do — never by phase or version number.**
   - Good: `modules/security/z9_dns_control.py`, `modules/rmm/z9-patch-rings.js`, `modules/integrations/unifi_client.py`
   - Bad: `modules/rmm/lannoc_phase32.py`, `modules/rmm/lannoc-rmm-phase33.js`, `modules/core/lannoc_v64.py`, `tests/test_v5221_fixes.py`
   - The same goes for tests, file header comments (no "Phase 25.13" or "v3.8.0" tags) and `window.*` globals (`window.Z9RmmHubs`, not `window.Z9Phase31`).
   - **Texts too**: a translation key starts with its feature (`dnsCtlAcmeRenew`), never with a version (`v87…`). Keys that got a new name are listed in `modules/core/z9_old_text_keys.py`, because people have saved texts under the old ones.
2. **Keep Python module names valid identifiers** (`snake_case.py`) so `import <name>` and PyInstaller `--hidden-import` discover them automatically.
   - Only standalone downloadable agent scripts use hyphens (`modules/rmm/z9-probe.py`, `modules/rmm/z9-rmm-agent.py`).
3. **Prefix frontend browser scripts with `z9-`** (`kebab-case`, e.g. `modules/security/z9-dns-control.js`) so `STATIC_ASSET_ALLOWLIST` in `serve_map.py` and the HTML cache-buster pick them up automatically.

---

## 4. Checklist When Adding a New File

### Adding a new Python module (`modules/<area>/<module_name>.py`)
1. Place it in one of the 7 module folders (`modules/core/`, `modules/map/`, `modules/iot/`, `modules/integrations/`, `modules/automation/`, `modules/security/`, `modules/rmm/`).
2. Import it normally (`import <module_name>`). `serve_map.py` and `tests/_paths.py` put all 7 folders on `sys.path`; `packaging/windows/build.ps1`, the `Dockerfile` (which copies all of `modules/`), Linux `.deb`/`.rpm` and `.github/workflows/ci.yml` (`modules/*/*.py`) pick it up automatically.
3. **Watch `__file__` paths:** Because your module lives two levels below the repo root (`modules/<area>/`), use `Path(__file__).resolve().parents[2]` (or `DATA_DIR` / `APP_DIR` passed from `serve_map.py`) whenever referencing files at repo root.
4. Keep `tests/test_<feature>.py` starting with `import _paths  # noqa: F401` so `python -m unittest discover -s tests` resolves all module folders. How to run and write tests: [TESTING-GUIDE.md](TESTING-GUIDE.md).

### Adding a new Frontend JS module (`modules/<area>/z9-<feature>.js`)
1. Place it in the matching module folder with the `z9-` prefix.
2. Add its tag to `network-map.html`. If only one card, tab or window needs the script, let it [load late](#loading-a-script-late). Otherwise add `<script src="modules/<area>/z9-<feature>.js"></script>` at the right load-order position.
   - `tests/test_page_load.py` fails when the start of the page grows, and when no page loads a script.
   - Its help goes in the same file: `window.Z9Help.registerTopic(...)` (`modules/core/z9-help.js`).
   - `tests/test_page_inventory.py` fails when the page loses a card, button or address. If that is on purpose, run `py -3 tests/page_inventory.py --update`.
   - `serve_map.py` automatically allowlists `modules/<area>/z9-*.js` and `.css` and adds `?v=<fingerprint of the file>` to its address, so the browser keeps the file until it changes. A server that is already running has to be restarted to know a new file.
   - `Dockerfile`, `deploy/linux/build-deb.sh`, `deploy/linux/z9.spec`, `packaging/windows/build.ps1`, and `.github/workflows/ci.yml` (`node --check`) pick it up automatically.

### Loading a script late
The page should not load what nobody has opened. `modules/core/z9-feature-loader.js` loads a feature when it is needed, once.

1. Write the tag so that the browser leaves it alone, in the order the scripts of the feature run:
   `<script src="modules/<area>/z9-<feature>.js" type="text/plain" data-feature="<name>"></script>`
   - A script that several features share names them all: `data-feature="files terminal"`. It runs once.
   - Styles that only this feature needs wait too: `<link rel="stylesheet" href="modules/<area>/z9-<feature>.css" disabled data-feature="<name>" />`, before `z9-print.css`. They are there before the scripts run. A script adds a `<style>` of its own only for rules that it works out from settings.
2. Say what opens it:
   - *A card in Settings*: `data-feature="set_<section>"`, and its id, section, title key and title in `CARDS` of `modules/core/z9-settings-cards.js`, in the place where it belongs. The section loads when it is opened. The script makes the card with that id; it then takes the place of the title that waited. A card that is not there 10 seconds later is left out.
   - *A card in Settings that must not load while its module is off* (DNS zones): add it to `CARDS` in the loader, with its id, section, module switch, title, text and search words.
   - *A tab*: `if (await window.Z9Features.loadInto(box, "<name>", again))` and then draw it. It shows *Loading…*, or why it failed with a button that calls `again`. The button of the tab stays in a small file of the start, such as `modules/rmm/z9-rmm-tab.js`.
   - *A tab with content of its own already* (Stats, Rack): `window.Z9Features.loadPage("<name>", "<id of the view>")` (one feature, or a list) in `switchTab()` (`modules/core/z9-tabs.js`). Each script draws its part when it runs, and again when its tab is clicked. A new card of Stats or Audit gets `data-feature="stats"` or `"audit"`, and its place in `DEFAULT_ORDER` of `modules/core/z9-card-order.js`.
   - *A link to a card of another tab*: `window.Z9Core.showCard("tab-audit", "<id of the card>")`. It waits until the card is there.
   - *A window that opens from a button of the map*: `window.Z9Features.onFirstClick(<button>, "<name>")` in `modules/map/z9-map-windows.js`. The first click loads the feature and is then passed on to the script's own listener.
   - *A link to a card of Settings*: `window.Z9SettingsCards.open("<id of the card>")`.
   - *A button that opens a window*: `window.Z9Features.open("<name>", () => window.Z9MyWindow.open())`. When loading fails, a message says why.
   - *Anything else*: `await window.Z9Features.load("<name>")` in the click that opens it, then call the feature. When loading fails, the error has a translated message: show it.
3. Check the script itself:
   - It must start at once. `DOMContentLoaded` and `z9:ready` have passed, and the settings, the language and the open tab are known already.
   - Nothing in the start may need it. See `py -3 tests/page_load.py --needs z9-<feature>`. `tests/test_page_load.py` fails when a script uses a name of one that may not be loaded.
   - Its help topics go in a file of the feature `guides` (such as `modules/rmm/z9-rmm-help.js`), which is loaded when somebody opens Help. Otherwise the search in Help does not know them.
   - Every topic needs a page of the manual: add it to `FOR` in `modules/core/z9-help-manual.js`. `tests/test_help_manual.py` checks this, and that the list of pages there is that of `docs/manual/README.md`.
4. Try it with the browser's network set to offline before the first click: the page must say so and offer to try again.

`py -3 tests/page_load.py --late` lists the features that load late.

### Adding a brand-new module area folder (rare)
Only create a new `modules/<area>/` folder if a major new main-menu pillar doesn't fit any of the 7 existing ones. Never add one at the repo root. Docker, the Linux packages and CI already take all of `modules/`; add the new folder to:
1. `MODULE_DIRS` and the cache-buster regex in `serve_map.py`
2. `MODULE_DIRS` in `tests/_paths.py`, and `module_dirs` in `tests/test_z9_core.py` (`test_py_compile_all_modules`)
3. `$moduleDirs` in `packaging/windows/build.ps1`
4. This guide (`docs/MODULE-LAYOUT.md`)

---

## 5. Keeping Features Modular

Z9 is meant to scale from a Home Lite install to a full Enterprise MSP by switching modules on and off (`modules/core/z9_modules.py`). That only works if every feature is a self-contained block that lines up with a module switch. These rules are for everyone who changes this repository, human or AI (Claude, Gemini, …).

### 5.1 One feature, one block, one name
A feature is one thing a user can name ("DNS Zones", "Quick Jobs", "LAPS"). It gets the same name in every layer:

| Layer | File | Example |
|---|---|---|
| Backend logic | `modules/<area>/z9_<feature>.py` | `modules/security/z9_dns_control.py` |
| HTTP routes | a `ROUTES` table in that module, registered in `ROUTED_FEATURES` in `serve_map.py` (router: `modules/core/z9_router.py`) | `ROUTES` in `modules/security/z9_dns_control.py` |
| UI | `modules/<area>/z9-<feature>.js` | `modules/security/z9-dns-control.js` |
| Tests | `tests/test_<feature>.py` | `tests/test_dns_control.py` |
| Translations | one key prefix per feature, in all 41 packs | `v87Dns…` today; new features use a feature prefix such as `dnsCtl…` |
| Module switch | a key in `MODULE_KEYS` | `dns_zones` |

### 5.2 No grab-bag files
- A file holds **one feature**, or several small features under **one module switch**. If the header has to list unrelated things ("maintenance windows, log tail, TLS radar and Docker fleet"), split it.
- Rough size limits: about **1,000 lines** for a Python module and **600 lines** for a UI file. Past that, look for the seam.
- **Never** add a new feature to an existing file because it is "close by" or was made in the same session. Make a new file.
- The RMM page: a new tab goes into the list `TABS` of `modules/rmm/z9-rmm-page.js`, a new tab of an endpoint into `modules/rmm/z9-rmm-endpoint-page.js`, each with a file of its own. The hubs, *Enterprise Ops*, *Deep Control* and the scorecard card take a new tab with `addTab()` from the feature's own file.

- The map page: its script is one file per feature under `modules/map/`, `modules/core/`, `modules/iot/` and `modules/integrations/`. `modules/map/z9-map-state.js` holds what they share: `Z9Page.S` for the data and what is chosen, `Z9Page` for the functions they hand each other. A new feature gets a file of its own and uses `window.Z9App`.
- Styles: `modules/<area>/z9-<feature>.css`, one file per area, at most 600 lines, with a `<link>` in `network-map.html` before `z9-print.css`. Text takes its colour from the theme, for example `var(--green)`, never a fixed one: a colour picked in a dark theme can't be read in *Light*, *Slate* and *Paper*. All colours stand in `modules/core/z9-themes.css`.

### 5.3 A switch that is off means off
When a feature has a module switch, all of these must respect it:
1. **Server routes** answer `403 {"ok": false, "error_key": "moduleDisabled"}` when the switch is off. Routes in a `ROUTES` table get this from the router automatically: give each route its module key.
2. **Background threads** check the switch on every run (see `start_auto_renew_loop` in `modules/security/z9_dns_certificates.py`).
3. **The UI** does not mount its tab or card (`Z9Modules` hides top-bar tabs; cards check `/api/v56/modules` before they render).

Honest status: the server enforces switches only for routes moved to the router (DNS Zones so far; Guest Wi-Fi is routed but always on) and for the DNS auto-renew loop. Most switches still only hide top-bar tabs, and every script is still loaded from `network-map.html`. New features must follow 5.3 anyway; old ones are brought in line as they move to the router (docs/MODULE-SPLIT-PLAN.md).

Adding a switch: add the key to `MODULE_KEYS` and to **all three** `PROFILES`, add its label to the Settings card in `modules/core/z9-modules.js`, and translate the label in all 41 packs.

### 5.4 Use the shared helpers, never copy or replace them
- **Browser:** `window.Z9Core` (from `modules/core/z9-core.js`) has `t`, `esc`, `fetchJson` (adds auth, translates `error_key`), `toast`, `safeHttpUrl`, `copyText`, `ensureSettingsCard(id, category)`, `authHeaders`, `nodeIp`. Use them instead of writing your own copies.
  - **Never assign** `window.Z9Core = {...}`; add to it with `Object.assign(window.Z9Core, {...})`. Replacing it once silently removed `toast` and `safeHttpUrl` for every later script.
  - There is no `window.showToast`. Show messages with `Z9Core.toast(msg, "ok" | "err")`.
- **Settings cards** go in `#settings-view .settings-grid` (use `ensureSettingsCard`), carry `data-settings-cat`, call `window._refreshSettingsHub?.()` after inserting, and redraw on `window` event `z9:langchange`.
- **Python:** shared file and JSON helpers live in `modules/core/z9_common.py` (`read_json`, `write_json`, `append_audit`, `now_iso`). Audited actions go to `z9_compliance_log.append_compliance_audit(...)`.
- **One global per UI file**, named after the feature (`window.Z9RmmHubs`), exposing only what other files call. A file nobody else calls needs no global at all.

### Icons
- Icons use the [Lucide](https://lucide.dev) style: line icons on a 24×24 grid, in the text colour. Take them from the shared set with `window.Z9Icons.svgIcon("name", size)` (`modules/core/z9-icons.js`). No emoji as icons in new code, and no icons drawn by hand.
- If an icon is missing, pull it from the Lucide library (`https://unpkg.com/lucide-static@<version>/icons/<name>.svg`) and add its paths to `ICONS` in that file, under its Lucide name in camelCase.
- Pick the icon for what the thing is: a network device is `ethernetPort`, not `plug`, which is an electrical plug.
- Brand logos (`svg/`) are not affected.

### 5.5 Every feature ships complete
- No hardcoded UI text: everything goes through `t()` and is translated in all 41 packs; server errors carry `error_key` + `error_params`.
- No made-up claims in UI or docs (provider counts, "signed with…", "zero ports"): check the code first.
- Tests with synthetic data only (RFC 5737 addresses, `example.com`), in **both directions** for anything that reads and writes (import → export, save → load).
- One feature per commit, with a CHANGELOG line that names the files.

### 5.6 Splitting an existing grab bag
1. List the features in the file and the module switch each belongs to.
2. Move each feature to its own `z9_<feature>.py` / `z9-<feature>.js`, keeping function names. In the old Python module, re-export with `from z9_<feature> import X  # noqa: F401` so old imports keep working until nothing uses them. Then point the importers to the new module and delete the old one.
3. Update the `<script>` tags, tests that name the file, and the list in 5.2.
4. Run the full test suite and open the affected screens in a browser before committing.

### 5.7 Moving routes to the router
1. In the feature module, add one `route_<action>(req)` function per route and a `ROUTES` list of `(method, path, handler, module_key_or_None)`. Use the `req` helpers (`body()`, `query()`, `send()`, `send_result()`, `send_bytes()`, `settings()`, `actor()`, `require_step_up()`) instead of touching serve_map.
2. Keep behaviour identical: same status codes, same JSON, same headers. Errors a handler raises become 500 (GET) or 400 (POST), like the legacy chain.
3. Add the module to `ROUTED_FEATURES` in `serve_map.py` and delete its old `if path == ...` blocks.
4. Leave the path in the gate lists (`ADMIN_PROTECTED_POST_PATHS`, `RMM_PERMISSION_POST_PATHS`, ...): the gates run before the router.
5. Run `tests/test_inventory.py` (no route lost, none left in both places) and add an HTTP test that reads back what it saves.
