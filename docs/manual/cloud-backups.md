# TrueNAS and Google Drive backups

Back up Z9's topology, settings and state automatically or on demand to TrueNAS (WebDAV, SFTP, or HTTP), Google Drive, or a local ZIP download — all from one card and one set of settings.

## Where in the UI

- *Settings → Alerts, Backups & Reports → TrueNAS & Google Drive Full-Bundle Automated Backups*

## What it does

- **Schedule & retention**: choose a daily backup time and how many backups to keep (1 to 90, 14 at first). Older ones are deleted, on Google Drive and on TrueNAS. Z9 deletes only files it uploaded itself.
- **Google Drive target**: enter your OAuth2 Client ID and Client Secret, optionally set a Folder ID, and click **Sign in with Google**, or paste a refresh token or access token. *How to connect Google Drive* on the card tells what to set up at Google and shows the redirect URI. **Test Connection** tries what is typed or saved, and **Clear Credentials** removes the client secret and the tokens.
- **TrueNAS target**: upload backup archives over WebDAV, SFTP, or HTTP. *HTTP / S3* sends the file with `PUT` and the key as a bearer token. For real S3 storage with an access key and a secret key, use the [encrypted offsite backup](backups-and-standby-ha.md).
- **ZIP download**: download a backup archive directly to your browser.
- **Cloud Auto** on the card *Topology Backups* is a second schedule for Google Drive, every 24 hours or 7 days. Its smaller ZIP holds the map, the settings and the history, and the newest 30 stay. It uses the sign-in of this card.

## Where it is kept

| What | Where in the data folder |
|---|---|
| Settings, passwords and tokens for TrueNAS and Google Drive | `v52_cloud_backup.json` |
| Google Drive settings of the card that was removed: taken over once, and used for what is empty in the other file | `settings.json` (`googleDrive`) |

## What is not supported

- The backup ZIP contains saved credentials, keys and the [accounts](accounts.md) with their password hashes; keep the destination folder private.
- The ZIP doesn't hold the pictures of devices, nor the key files of the server (`.z9_secrets.key`, `laps_master.key`). Without them, disk recovery keys and [LAPS](laps.md) passwords in it can't be opened on another server. The [encrypted offsite backup](backups-and-standby-ha.md) with a passphrase holds both.
- Signing in to Google needs an OAuth client ID of your own, of the type Web application.

## Program files

- `modules/integrations/z9_cloud_backup.py`: Automatic backup of all Z9 settings to TrueNAS (WebDAV, SFTP, HTTP) and Google Drive
- `modules/integrations/z9_gdrive_backup.py`: The Google Drive backup: sign-in with Google, a test, and a ZIP of the map, the settings and the history, by hand or on the *Cloud Auto* schedule
- `modules/core/z9_oauth_window.py`: The small window that a provider's sign-in page (Google, Microsoft) sends the browser back to
