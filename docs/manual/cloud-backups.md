# TrueNAS and Google Drive backups

Back up Z9's topology, settings and state automatically or on demand to TrueNAS (WebDAV, SFTP, or HTTP/S3), Google Drive, or a local ZIP download — all from one card and one set of settings.

## Where in the UI

- *Settings → Backups & Alerts → TrueNAS & Google Drive Backups*

## What it does

- **Schedule & retention**: choose a daily backup time and how many backups to keep (`retentionCount`). Older Google Drive backups beyond the retention count are pruned automatically.
- **Google Drive target**: enter your OAuth2 Client ID and Client Secret, optionally set a Folder ID, and click **Sign in with Google**, or paste a refresh token or access token. *How to connect Google Drive* on the card tells what to set up at Google and shows the redirect URI. **Test Connection** tries what is typed or saved, and **Clear Credentials** removes the client secret and the tokens.
- **TrueNAS target**: upload backup archives over WebDAV, SFTP, or HTTP/S3.
- **ZIP download**: download a backup archive directly to your browser.

## Where it is kept

| What | Where in the data folder |
|---|---|
| Settings, passwords and tokens for TrueNAS and Google Drive | `v52_cloud_backup.json` |
| Google Drive settings of the card that was removed: taken over once, and used for what is empty in the other file | `settings.json` (`googleDrive`) |

## What is not supported

- The backup ZIP contains saved credentials, keys and the [accounts](accounts.md) with their password hashes; keep the destination folder private.
- Signing in to Google needs an OAuth client ID of your own, of the type Web application.
