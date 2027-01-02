# Local & Offsite Backups, Migration Bundle & Standby Server (HA)

Back up and restore your map, settings, endpoints, and secrets locally, to Git, or to encrypted offsite storage (folder, WebDAV, or S3), move installations with a Migration Bundle, and sync state to a Standby Server. (For TrueNAS and Google Drive backup setup, see [TrueNAS and Google Drive backups](cloud-backups.md).)

## Where it is in the UI

The cards are under *Settings → Alerts, Backups & Reports*, the Map Bundle is on the map:
- **Topology Backups** — local snapshots, by hand or on a schedule (*Local Auto*), retention count, one-click download/restore, and JSON map import.
- **Encrypted Offsite Backup (Local/SMB · WebDAV · S3/MinIO)** — encrypted full backup & selective restore.
- **Migration Bundle (Export / Import All)** — one JSON file for another Z9 server.
- **Map Bundle (ZIP)** — *Map → Export ▾ → Export Bundle (.zip)* and *Map → Edit ▾ → Import Bundle (.zip)*.
- **Git-Backed Topology & Config History** — push `topology.json` and `switch-configs.json` to GitHub, Gitea/Forgejo, or GitLab.
- **Active-Passive HA Failover** — standby server URLs and encrypted snapshot push.

## What it does

- **Local Map Snapshots**:
  - Automatically saves timestamped snapshots (`topology-v<N>-<timestamp>.json`) before topology changes, imports, setup wizard, or resets, and every 24 hours or 7 days with *Local Auto*. It keeps the newest ones, as many as you set (10 at first), and one a day for up to 14 earlier days. Restoring backs up the current map first.
- **Encrypted Offsite Backup & Restore**:
  - Bundles map, settings, racks, the cable book (`v45_cable_book.json`), what was added in the CMDB (from its database, as `cmdb_items.json`, and `device-history.json`), history, RMM endpoints (`rmm_agents.json`), tickets (`v57_enterprise.json`), PSA (`z9_psa_ext.json`), wiki (`runbook_wiki.json`), LAPS (`laps_escrow_v30.json`), and FileVault (`rmm_filevault_escrow.json`), and with a passphrase the [accounts](accounts.md#backups-and-the-standby-server), into one encrypted archive (`LNOCBK1`) synced to a local/SMB folder, WebDAV, or S3/MinIO.
  - Runs automatically every 24 hours when enabled, or every 7 days if *Local Auto* is set to 7 days (retries after 1 hour on failure and alerts).
  - Restore previews archive contents and lets you selectively restore the map, settings, and/or endpoints + tickets + wiki.
- **Migration Bundle (JSON) & Map Bundle (ZIP)**:
  - **JSON Migration Bundle**: exports/imports the map, settings, racks and Wake-on-LAN schedules. Bundles made with 6.0.0 or older lack the racks and the schedules. Without secrets (`secrets=0`), strips passwords, tokens, keys, webhooks, and URL credentials and merges cleanly without wiping existing secrets on the target server.
  - **ZIP Map Bundle**: bundles `topology.json`, `history.json`, `mac-cache.json`, and uploaded images. The accounts of the target server stay as they are.
- **Git Backup**:
  - Pushes `topology.json` and `switch-configs.json` to GitHub, Gitea/Forgejo, or GitLab on demand or automatically (25-second debounce), with diff and restore.
- **Standby Server (HA) & Encrypted State Sync**:
  - Stores a primary URL and up to 6 standby server URLs with reachability probing. Newly installed RMM agents receive the standby URL list when failover is enabled.
  - Pushes zlib-compressed, PBKDF2-SHA256 + Encrypt-then-HMAC-SHA256 authenticated snapshots (`topology.json`, `rmm_agents.json`, `v57_enterprise.json`, `golden_templates.json`, what was added in the [CMDB](cmdb.md), and the [accounts](accounts.md#backups-and-the-standby-server)) to the standby server on schedule (every 15 minutes at first) or on demand. The settings are not in the copy. There is also a manual snapshot export/import and database health check.

## Where the data is kept

- `backups/` in the data folder — local topology snapshots.
- `backup_offsite.json` — encrypted offsite backup config and sync status (passwords/keys masked as `__KEEP__` on read).
- `ha_sync_config.json` and `ha_sync_state.json` — encrypted HA snapshot push config and sync status.
- `v57_enterprise.json` (`ha_config` key) — standby server URL list and failover toggle.
- `settings.json` — `gitBackup` (Git backup config).

## Permissions

- All backup, restore, export, import, Git, and HA configuration actions require an administrator (an account with the right `settings:write`).
- **Fresh Step-Up confirmation is required** for exporting a Migration Bundle with secrets, importing a Migration Bundle with settings, restoring an Encrypted Offsite Backup, and configuring or pushing/importing HA sync snapshots.
- Receiving an automated HA push (`/api/v63/ha/push-receive`) authenticates via the shared HMAC-SHA256 secret envelope.

## Limits and what is not supported

- **Offsite archive size cap**: Unpacked archive size is capped at 200 MB.
- **Standby URLs and existing agents**: Up to 6 standby URLs are supported. RMM agents installed *before* failover was enabled do not automatically receive the standby list — reinstall those agents to include it.
- **Migration bundle secret gaps**: When exporting without secrets (`secrets=0`), secrets typed inside free-text notes, custom scripts, or URL paths are not detected automatically. The usual webhook addresses of Discord, Slack and Telegram are.
- **Untested on live external servers**: Live WebDAV, S3/MinIO, Git server, and multi-server HA failover have been verified with synthetic data only.

## Program files

- `modules/map/z9_backup.py`: Backups of the map on the server, and putting one back
- `modules/map/z9_backup_routes.py`: The addresses of the map backups (`/api/backups/*`)
- `modules/core/z9_backup_offsite.py`: The encrypted offsite backup: the map, the settings and the endpoints in one file, in a folder, on WebDAV or in S3
- `modules/core/z9_offsite_restore.py`: Putting an offsite backup back: the file and its passphrase in, a look at what is in it, then the map, and if wanted the settings and the endpoints
- `modules/core/z9_bundle_routes.py`: Moving an installation in and out as one file
- `modules/core/z9_settings_bundle.py`: The bundle that moves the map and the settings to another server: what counts as a secret, and how a file without them is merged
- `modules/core/z9_ha_snapshot.py`: Keeps a standby server up to date
- `modules/core/z9_standby_servers.py`: Standby servers: their addresses, whether they answer, and which ones a new agent gets
- `modules/core/z9_git_backup.py`: Saves the map and switch configurations to GitHub, Gitea, Forgejo or GitLab
