# Third-Party App Auto-Patching

Keep built-in and custom third-party applications installed and up to date across Windows, Linux, and macOS endpoints on a schedule or on demand.

## Where it is in the UI

- *Settings → MSP & RMM → Third-Party App Auto-Patching (winget / apt / brew)*
- Per-endpoint opt-out: *RMM → Endpoints → (select endpoint) → Installed apps* (*No app auto-updates on this endpoint*).

## What it does

- **Built-in & custom applications**:
  - Starts with 8 built-in apps (Google Chrome, Mozilla Firefox, 7-Zip, Visual Studio Code, Zoom Workplace, VLC Media Player, Git, Notepad++).
  - Expand *Add custom application* to add your own apps with package IDs for `winget` (Windows), `apt` (Debian/Ubuntu), `dnf` (Fedora/RHEL), `zypper` (openSUSE), and `brew` (macOS). Package IDs are validated before saving, and custom apps can be removed with `✕`.
- **Mode per application**:
  - *Update only (if installed)* (default): updates the application only on endpoints where it is already installed; never installs missing apps.
  - *Install & keep updated*: installs the application if it is not yet present and upgrades it when newer versions are available.
- **Platform, role & asset-group targeting**:
  - Click `⚙` on any application to restrict it to specific operating systems (Windows, Linux, macOS), endpoint roles (Workstations, Servers), and/or RMM Asset Groups (created under *RMM → Asset Groups & Scheduled Runs*).
  - Leaving a target category unticked applies the app to all endpoints in that category.
- **Schedule, preview & live run**:
  - *Run on schedule* runs once per daily or weekly maintenance window (server local time) on every online endpoint that has remote execution enabled and is not opted out.
  - *Preview scripts* shows the exact PowerShell / bash script generated for Windows, macOS, and Linux from your current ticks and targets without sending anything.
  - *Update now* asks for confirmation and Step-Up authentication, then dispatches each matching endpoint's tailored script immediately.

## Where the data is kept

- `v62_app_patching.json` in the data folder — stores `enabled`, `cadence`, `maintenance_window`, `apps` (including custom apps, modes, and targets), and `last_run_at` / `last_run_result`.
- `rmm_agents.json` — stores per-endpoint `app_patch_skip` and RMM asset groups (`asset_groups`).

## Limits and what is not supported

- Offline endpoints are skipped during scheduled and on-demand runs so installs do not queue up unexpectedly outside maintenance windows.
- Package IDs are run via the endpoint's native package manager (`winget`/`choco`, `brew`, `apt-get`, `dnf`/`yum`, `zypper`, `pacman`, `apk`, `flatpak`, `snap`); endpoints without a matching package manager report an error or skip cleanly.
- Verified with synthetic end-to-end tests and mock package managers; real Homebrew (`brew`), `dnf`, and `zypper` runs remain listed under real-hardware testing.

## Program files

- `modules/rmm/z9_app_patching.py`: Updates of third-party apps on the endpoints: which apps, when, and the run itself
- `modules/rmm/z9_rmm_package_tools.py`: What every script that installs apps needs: safe package names, finding winget, and Homebrew as its owner
