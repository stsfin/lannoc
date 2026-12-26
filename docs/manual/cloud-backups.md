# TrueNAS and Google Drive backups

Back up Z9's topology, settings and state automatically or on demand to TrueNAS (WebDAV, SFTP, or HTTP/S3), Google Drive, or a local ZIP download — all from one card and one set of settings.

## Where in the UI

- *Settings → Backups & Alerts → TrueNAS & Google Drive Backups*

## What it does

- **Schedule & retention**: choose a daily backup time and how many backups to keep (`retentionCount`). Older Google Drive backups beyond the retention count are pruned automatically.
- **Google Drive target**: enter your OAuth2 Client ID and Client Secret, optionally set a Folder ID, and click **Sign in with Google** (using the shown `/api/cloud-backup/oauth-callback` Redirect URI) or paste a Refresh Token / Access Token directly. One sign-in and one config drive both scheduled and manual uploads.
- **TrueNAS target**: upload backup archives over WebDAV, SFTP, or HTTP/S3.
- **ZIP download**: download a backup archive directly to your browser.

## Where it is kept

| What | Where in the data folder |
|---|---|
| Unified TrueNAS & Google Drive backup settings and tokens | `cloud_backup_v52.json` |
| Legacy Google Drive settings (still read as fallback if present) | `settings.json` (`googleDrive`) |

## What is not supported

- The backup ZIP contains saved credentials and keys; keep the destination folder private.
- Live Google OAuth sign-in requires your own Google Cloud OAuth2 Web Client ID with `/api/cloud-backup/oauth-callback` registered as an authorized redirect URI.
