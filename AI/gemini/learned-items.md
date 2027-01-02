# Learned Items & Project-Specific Gotchas

Concrete technical lessons discovered while developing, debugging, and testing Z9 Control Center.

## Routing, Auth & Inventories
- **`ROUTE_PERMS` & `api-reference.md` ordering**: Always update `ROUTE_PERMS` / `ADMIN_POST_PATHS` / `SETTINGS_RBAC_POST_PATHS` **before** running `py -3 scripts/generate_api_reference.py`, otherwise `test_api_reference_doc.py` will fail on mismatched permissions.
- **First-setup & unauthenticated POST routes**: Any POST route intentionally reachable before sign-in (like `POST /api/auth/setup` or `POST /api/auth/setup-restore`) must be registered in:
  1. `serve_map.py` (`LOGIN_GATE_EXEMPT_POST` and, for first-start routes, `SETUP_OPEN_POST_PATHS`), and
  2. `tests/test_routed_features_http.py` (`SIGN_IN` allowlist), documenting why in the commit message.
- **Route & page inventories**: After adding/changing routes or UI IDs/API calls, run:
  - `py -3 tests/route_inventory.py --update`
  - `py -3 scripts/generate_api_reference.py`
  - `py -3 tests/page_inventory.py --update`
  and inspect `git diff tests/` to confirm zero unintended removals.

## Backups, Snapshots & Store-to-Server Move
- **Topology schema in snapshot archives**: `open_snapshot_archive()` (`modules/core/z9_backup_offsite.py`) validates that `topology` contains both `nodes` (list) and `links` (list) — not `edges`.
- **`export_local_accounts` reads `os.environ["DATA_DIR"]`**: When constructing synthetic snapshot archives in tests (`build_snapshot_archive(src, topo, passphrase=...)`), `os.environ["DATA_DIR"]` must point to `src` (with `business_mode.forget_local_accounts()` called before/after) so the synthetic SQLite accounts DB is exported into the bundle.
- **Windows data folder locations**:
  - Microsoft Store (MSIX) version: `%USERPROFILE%\Z9 Control Center`
  - Ordinary per-user GitHub installer: `%LOCALAPPDATA%\Z9 Control Center` (legacy `LAN NOC`)
  - Windows Service (`Z9ControlCenter`): `%ProgramData%\Z9 Control Center`
- **Inno Setup UAC elevation**: When `installer.iss` re-launches itself elevated for *Server for the whole network*, per-user paths (`{userprofile}`, `{localappdata}`) would resolve to the elevated admin account unless captured before elevation and forwarded via CLI parameters (`/COPYFROM="..."`, `/STOREDATA="..."`).

## Frontend, Icons & i18n
- **Icon registry**: Always check `modules/core/z9-icons.js` before calling `ico("<name>", size)` — undefined icon names silently break or fail tests (e.g., use `upload`, not `image`).
- **Help manual index**: When adding a new manual page under `docs/manual/`, check `docs/manual/README.md` and `modules/core/z9-help-manual.js` (`PAGES` index) so in-app help links stay in sync.
- **Zero English copies in all 41 packs**: Even short labels with file extensions (e.g., `"Move file (.z9bak)"` in Filipino `lang/z9-i18n-fil.js`) are caught by `tests/i18n_english_copies.js` if left identical to English. Always translate the prose words naturally while keeping file extensions intact.
- **Windows PowerShell 5.1 shell**: Do not use `&&` or `||` chaining in PowerShell 5.1 — use `;` and check `$LASTEXITCODE` or `$?`. Avoid POSIX flags (`head -n`, `rm -rf`, `grep`).

## Agents, Remote Desktop & OS Quirks
- **WebRTC static screen**: On desktops with no motion (such as the Windows lock screen), WebRTC stayed black until the agent sent an initial full keyframe and periodic still-frame refreshes.
- **macOS Screen Recording TCC after agent self-update**: Replacing the binary invalidates macOS's ad-hoc signature match even if System Settings still shows the toggle on; the agent must re-sign its app bundle and reset TCC so macOS prompts cleanly.
- **Windows Firewall & decoy ports**: Decoy ports on server-role Windows agents require an explicit Windows Firewall rule managed alongside the decoy listener (and a clear warning when *Remote Exec* is disabled).
- **Intermittent test flake to watch**: `tests/test_alert_retry_persistence.py` (`test_waiting_alerts_wait_for_the_settings`) can intermittently see `sent.call_count == 2` instead of `1` under heavy parallel CPU load during `run_all.py`.
