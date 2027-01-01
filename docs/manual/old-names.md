# Old names that still work

Z9 was called LAN NOC, and some names that other programs and people use still said so. Version 5.41 gave them new ones. The old ones go on working, so nothing has to change on the day of the update.

## What has a new name

| What | Old name | New name | The old one works |
|---|---|---|---|
| Sign-in headers of the API | `X-LanMap-Token`, `X-LanMap-Pin`, `X-LanMap-StepUp-Token`, `X-LanMap-Rmm-Group` | `X-Z9-Token` and so on | Without an end |
| Settings of the server | `LANMAP_…`, such as `LANMAP_CORS_ORIGINS` | `Z9_…` | End of June 2027 |
| Settings of the [site agent](remote-sites.md) and the [network probe](network-probes.md) | `LANNOC_…`, such as `LANNOC_API_KEY` | `Z9_…` | End of June 2027 |
| Variables in RMM scripts | `LANNOC_VAR_…` | `Z9_VAR_…` | End of June 2027 |
| The line with which a script asks for its repair script | `LANNOC_STATUS:DRIFT`, `LANNOC_STATUS:FAIL` | `Z9_STATUS:DRIFT`, `Z9_STATUS:FAIL` | End of June 2027 |
| Values for [Prometheus](prometheus.md) | `lanmap_…` | `z9_…` | End of June 2027 |
| Variables for [Ansible](ansible-cloud-and-dns-blockers.md) | `lanmap_mac`, `lanmap_room` and others | `z9_mac`, `z9_room` | End of June 2027 |
| Choice of Python when the Mac agent is installed | `LANNOC_PYTHON` | `Z9_PYTHON` | End of June 2027 |

The end of June 2027 is the earliest date. Version 6.0 still takes all of these names.

If both names are set, the new one counts.

## What moves by itself

- **Settings in the browser**, such as the theme, the language and the sign-in, get their new names when you open the page. You stay signed in.
- **Texts you have replaced** and older `.lanmap` files are read under the old names of the texts too.
- **Backups** are called `z9-backup-…`. Older `lannoc-backup-…` files can be restored, and are cleaned up with the others.
- **A network probe** that is enrolled keeps its file `~/.lannoc-probe.json`. A new one writes `~/.z9-probe.json`.

## Folders and services

New installations use the new names. An older one keeps everything where it is, and updates do not move it.

| | Installed before 5.41 | New |
|---|---|---|
| Linux package | `lannoc`, updated with `lannoc_X.Y.Z_all.deb` or `lannoc-X.Y.Z-1.noarch.rpm` | `z9`, with `z9_X.Y.Z_all.deb` or `z9-X.Y.Z-1.noarch.rpm` |
| Linux program | `/opt/lannoc` | `/opt/z9` |
| Linux data | `/var/lib/lannoc` | `/var/lib/z9` |
| Linux service | `lannoc` | `z9` |
| Windows program | `LAN NOC\LAN-NOC.exe` | `Z9 Control Center\Z9.exe` |
| Windows data | `%LOCALAPPDATA%\LAN NOC` | `%LOCALAPPDATA%\Z9 Control Center` |

- The `z9` package refuses to install next to `lannoc`, and the other way round, and says which file to take.
- On Windows there is one installer for both. It recognises an older installation. From version 6.0 each release has it as `Z9-Setup-X.Y.Z.exe` and, with the same content, as `LAN-NOC-Setup-X.Y.Z.exe`, because older versions look for that name to update themselves. Take either one.

### Helm chart

From version 6.0 there are two charts, which differ only in their name.

| | Installed before 6.0 | New |
|---|---|---|
| File | `lannoc-X.Y.Z.tgz` | `z9-X.Y.Z.tgz` |
| Names in Kubernetes | `<release>-lannoc`, `<release>-lannoc-data` | `<release>-z9`, `<release>-z9-data` |

**Always update with the chart you installed.** The other one would create an empty volume and delete the one with your data. `helm upgrade` refuses that and says which file to take. Tools that only render the chart, such as Argo CD, can't see what is installed and don't refuse it.

The folder `deploy/helm/lannoc` in the source is the `lannoc` chart.

## What keeps its name

- The Docker image `stsfin/lannoc`, on Docker Hub and on GitHub, and `stsfin.LANNOC` for WinGet: people's update commands use them.
- The addresses of the API.
- The agents on your computers: their folders, services and the name of the Mac app.
- The sensors in Home Assistant, such as `sensor.lanmap_online_nodes`: automations use them.
- The folder `lannoc-backups` that Z9 proposes for backups, and the start `LANNOC_` for secrets such as `${ENV:LANNOC_SWITCH}`.

## Program files

- `modules/core/z9_old_text_keys.py`: The old names of texts, so that own texts saved under them still work
