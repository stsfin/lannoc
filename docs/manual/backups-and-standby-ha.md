# Local & Offsite Backups, Migration Bundle & Standby Server (HA)

Back up and restore your map, settings, endpoints, and secrets locally, to Git, or to encrypted offsite storage (folder, WebDAV, or S3), move installations with a Migration Bundle, and sync state to a Standby Server. (For TrueNAS and Google Drive backup setup, see [TrueNAS and Google Drive backups](cloud-backups.md).)

## Where it is in the UI

All cards live under *Settings → Alerts, Backups & Reports*:
- **Topology Backups** — local snapshots, retention count, one-click download/restore, and JSON map import.
- **Encrypted Offsite Backup (Local/SMB · WebDAV · S3/MinIO)** — encrypted full backup & selective restore.
- **Migration Bundle (JSON)** & **Map Bundle (ZIP)** — export/import between Z9 servers.
- **Git-Backed Topology & Config History** — push `topology.json` and `switch-configs.json` to GitHub, Gitea/Forgejo, or GitLab.
- **Active-Passive HA Failover & Encrypted State Sync** — standby server URLs and encrypted snapshot push.

## What it does

- **Local Map Snapshots**:
  - Automatically saves timestamped snapshots (`topology-v<N>-<timestamp>.json`) before topology changes, imports, setup wizard, or resets, pruning old files to your configured retention count. Restoring backs up the current map first.
- **Encrypted Offsite Backup & Restore**:
  - Bundles map, settings, racks, history, RMM endpoints (`rmm_agents.json`), tickets (`v57_enterprise.json`), PSA (`z9_psa_ext.json`), wiki (`runbook_wiki.json`), LAPS (`laps_escrow_v30.json`), and FileVault (`rmm_filevault_escrow.json`), and with a passphrase the [accounts](accounts.md#backups-and-the-standby-server), into one encrypted archive (`LNOCBK1`) synced to a local/SMB folder, WebDAV, or S3/MinIO.
  - Runs automatically every 24 hours when enabled (retries after 1 hour on failure and alerts).
  - Restore previews archive contents and lets you selectively restore the map, settings, and/or endpoints + tickets + wiki.
- **Migration Bundle (JSON) & Map Bundle (ZIP)**:
  - **JSON Migration Bundle**: exports/imports map, settings, racks, and WoL schedules. Without secrets (`secrets=0`), strips passwords, tokens, keys, webhooks, and URL credentials and merges cleanly without wiping existing secrets on the target server.
  - **ZIP Map Bundle**: bundles `topology.json`, `racks.json`, `wol-automation.json`, `history.json`, `mac-cache.json`, and uploaded images. The accounts of the target server stay as they are.
- **Git Backup**:
  - Pushes `topology.json` and `switch-configs.json` to GitHub, Gitea/Forgejo, or GitLab on demand or automatically (25-second debounce), with diff and restore.
- **Standby Server (HA) & Encrypted State Sync**:
  - Stores a primary URL and up to 6 standby server URLs with reachability probing. Newly installed RMM agents receive the standby URL list when failover is enabled.
  - Pushes zlib-compressed, PBKDF2-SHA256 + Encrypt-then-HMAC-SHA256 authenticated snapshots (`topology.json`, `rmm_agents.json`, `v57_enterprise.json`, `golden_templates.json`, and the [accounts](accounts.md#backups-and-the-standby-server)) to the standby server on schedule or on demand, plus manual snapshot export/import and database health check.

## Where the data is kept

- `backups/` in the data folder — local topology snapshots.
- `backup_offsite.json` — encrypted offsite backup config and sync status (passwords/keys masked as `__KEEP__` on read).
- `ha_sync_config.json` and `ha_sync_state.json` — encrypted HA snapshot push config and sync status.
- `v57_enterprise.json` (`ha_config` key) — standby server URL list and failover toggle.
- `settings.json` — `gitBackup` (Git backup config).

## Permissions

- All backup, restore, export, import, Git, and HA configuration actions require an administrator (an account with the right `settings:write`).
- **Fresh Step-Up confirmation is required** for exporting a Migration Bundle with secrets, importing a Migration Bundle, restoring an Encrypted Offsite Backup, and configuring or pushing/importing HA sync snapshots.
- Receiving an automated HA push (`/api/v63/ha/push-receive`) authenticates via the shared HMAC-SHA256 secret envelope.

## Limits and what is not supported

- **Offsite archive size cap**: Unpacked archive size is capped at 200 MB.
- **Standby URLs and existing agents**: Up to 6 standby URLs are supported. RMM agents installed *before* failover was enabled do not automatically receive the standby list — reinstall those agents to include it.
- **Migration bundle secret gaps**: When exporting without secrets (`secrets=0`), secrets typed inside free-text notes, custom scripts, or URL paths (rather than query parameters or secret fields) are not detected automatically.
- **Untested on live external servers**: Live WebDAV, S3/MinIO, Git server, and multi-server HA failover have been verified with synthetic data only.
