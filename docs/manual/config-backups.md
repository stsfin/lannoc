# Configuration backups

Saves the configuration of switches and routers as text, compares versions, and tells you when one changes.

## Where

- **Tools → Operations Suite → UPS / Proxmox / Configs**, the card *Switch / Router Config Backups & Diffs* (scheduled and on-demand pulls).
- **Settings → Hardware → Oxidized-Lite Config Diff Viewer**: paste manual snapshots, pick any two saved snapshots (*Base* and *Compare*) to diff, delete an individual snapshot, or set the per-device snapshot retention limit (0 = unlimited, up to 500).

## How to use it

1. Choose the device and how it is read:
   - *MikroTik RouterOS (REST)*: over HTTPS. If that does not work, SSH is tried.
   - *MikroTik RouterOS (SSH)*: `/export terse`.
   - *Generic SSH*: `show running-config`.
2. Type the user name and the password, or tick **Sign in with the SSH key of the Z9 server**. An account that may only read is enough for most devices.
3. **Snapshot Now** saves the configuration once. **Save schedule** does it every 6, 12, 24, 72 or 168 hours.

A device has one schedule. Saving another for it changes the first.

## The list of schedules

- It shows the last good backup, the last change, the next run, or why the last one failed.
- **Run Now**, **Pause**, **Edit** and **Delete** work on one schedule. Deleting it keeps the saved configurations.
- Only administrators see it.

## When a backup fails

- *No answer*: Z9 tries again after 15 minutes and after an hour, then at the usual time. The alert comes at the second failure.
- *Sign-in refused*: the alert comes at once. Z9 waits for the usual time, because more tries could lock the account.
- There is one alert until a backup works again. **Run Now** sends none, as you see the result.

## Changes

- The time that a device writes into every export is not a change.
- The alert follows the switch of the schedule. Alerts must be turned on in Settings.

## Passwords

- Instead of a password you can type a reference such as `${VAULT:lan/router#password}` or `${ENV:LANNOC_SWITCH}`. If it cannot be looked up, nothing is sent to the device.
- A password that you type is saved as plain text in `config_schedules.json`, which only the Z9 server can read.
- With another address, the password has to be typed again.
- Z9 remembers the SSH key of a device from the first sign-in and does not sign in when it has changed. After replacing or reinstalling the device, choose *Forget* for it in Settings → Security & API → *Known SSH Devices*.

## Where it is kept

- `config_backups/`: one folder per device, one `.cfg` file per backup, and `retention.json` for the per-device snapshot cap (0 = unlimited by default; setting a lower cap that would remove existing backups shows how many snapshots across how many devices would be deleted and asks for confirmation first, while always keeping any accepted baseline).
- `config_schedules.json`: the schedules.

## Not supported

- Restoring a configuration to a device.

## Program files

- `modules/automation/z9_config_backup.py`: The store for saved configurations of devices
- `modules/automation/z9_config_capture.py`: Fetches the configuration of a device, over SSH or from RouterOS
- `modules/automation/z9_config_schedules.py`: Scheduled configuration backups: a thread of its own runs them, and tells when one fails or finds a change
- `modules/rmm/z9_config_rules.py`: Rules for the saved configurations of network devices: lines that must or must not be there, and changes against the baseline
