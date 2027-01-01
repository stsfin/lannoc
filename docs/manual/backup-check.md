# 3-2-1 backup check and restore drill

Two cards on *Audit* tell you whether the backups of Z9 itself are good enough, and whether they can be read.

## Where in the UI

- *Audit → 3-2-1 Backup Health Auditor*
- *Audit → Disaster-Recovery Backup Drill & Integrity Verifier*

To set up the backups, see [Local & offsite backups](backups-and-standby-ha.md) and [TrueNAS and Google Drive backups](cloud-backups.md).

## The 3-2-1 check

It checks three rules: at least three copies, in at least two places, one of them off-site. Only a copy that was really made counts, not one that is only switched on.

| Copy | Counts when |
|---|---|
| Map and settings in use | Both files can be read |
| Newest map snapshot | It isn't too old: 8 days, or twice the interval of the automatic snapshots if that is longer |
| Git history | The last push worked. Its age doesn't matter, because Z9 pushes only when something changed |
| Google Drive | *Cloud Auto* on the card *Topology Backups* is on, and its last backup isn't older than twice its interval |
| Encrypted backup to another place | The last one worked and isn't older than 8 days. A local folder or a mounted NAS is another place, but not off-site |

- **Grade**: A+ when all three rules are met, B for two, and C for fewer.
- If Z9 found a damaged data file, the card names the copy that it kept of it.

## The restore drill

**Run DR Drill** opens the files that a restore needs and says for each whether it can be read:

- `topology.json` and `settings.json`
- the newest map snapshot, with its number of devices
- every database in the data folder

The drill changes nothing, and needs an administrator. The result isn't saved.

## Not supported

- Copies of the card [TrueNAS and Google Drive backups](cloud-backups.md), with its *Daily Schedule*, are not counted by the check yet.
- The drill doesn't fetch the copies that are kept elsewhere, and doesn't restore anything. Try a real restore on another computer from time to time.
- Backups of your endpoints aren't part of these cards. See [MSP billing & endpoint backups](msp-billing.md).

## Program files

- `modules/automation/z9_backup_audit.py`: The 3-2-1 backup check and the restore drill
