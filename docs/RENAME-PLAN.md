# Rename plan: from `lannoc` to `z9`

The program has been called Z9 Control Center since it stopped being LAN NOC, but its files, and many names inside it, still say `lannoc`. This plan says what gets renamed, in which order, and what keeps its old name because installed servers, agents and people's own scripts depend on it. It also covers the old translation keys such as `v87…`.

Written 2026-12-27 for v5.38.0. The numbers are from that day, without the changelog and the release notes; count again before starting a batch.

## Progress

| Batch | Status |
|---|---|
| 1 Safety net and the script | ✅ Done (2026-12-27). |
| 2 Python modules | ✅ Done (2026-12-27). |
| 3 Scripts, styles and language packs of the page | ✅ Done (2026-12-27). |
| 4 Names inside the page (`LanMap…`, `LanNoc…`) | ✅ Done (2026-12-28). |
| 5 Translation keys | ✅ Done (2026-12-28). |
| 6 Names of agents and scripts, with both names working | ✅ Done (2026-12-28). |
| 7 Names of the installed programs | ✅ Done for new installations (2026-12-28). The rest is on the roadmap, under [Deferred](ROADMAP.md#deferred). |

## 1. What there is

**Group A: only inside Z9.** Nobody outside sees these names. They can change in one go.

| What | How much | Becomes |
|---|---|---|
| Python modules `modules/*/lannoc_*.py` | 389 files | `z9_*.py` |
| Scripts of the page `modules/*/lannoc-*.js` | 431 files | `z9-*.js` |
| Language packs `lang/lannoc-i18n-*.js` | 31 files | `z9-i18n-*.js` |
| Styles `modules/*/lannoc-*.css` | 17 files | `z9-*.css` |
| **All module files** | **868** | |
| Uses of `lannoc_…` in the code and the docs | about 6,200 in 684 files | |
| Names on the page: `LanMap…` | 172 names, about 6,600 uses | `Z9…` |
| Names on the page: `LanNoc…` | 22 names, about 100 uses | `Z9…` |
| Translation keys with a version, `v24…` to `v91…` | 4,374 of 6,851 keys, in 31 packs | a prefix of the feature |

**Group B: other programs and people use these.** The new name comes first and the old one keeps working.

| What | Who depends on it |
|---|---|
| Sign-in headers `X-LanMap-Token`, `X-LanMap-Pin`, `X-LanMap-StepUp-Token`, `X-LanMap-Rmm-Group` | The page itself, and scripts people wrote |
| `LANNOC_URL`, `LANNOC_SITE`, `LANNOC_API_KEY`, `LANNOC_SERVER` and others | Site agents and probes, started by a service or a scheduled task |
| `LANNOC_VAR_…`, `LANNOC_STATUS:DRIFT` | Scripts people wrote for RMM |
| 8 Prometheus values `lanmap_…` | Dashboards and alerts people built |
| The server's own settings `LANMAP_…`, such as `LANMAP_CORS_ORIGINS` and `LANMAP_DATA_DIR` (41 names) | Everybody's compose file, service file or start script |
| Backups `lannoc-backup-*` | Restoring, and cleaning up old ones |
| Settings kept in the browser, `lanmap_…_v1` | Everybody's language, theme, view and sign-in |
| Texts people replaced (*Custom UI String Overrides*) | They are saved under the translation key |

**Group C: installed on computers.** Each needs a move that runs on somebody else's machine.

| What | Where |
|---|---|
| `/opt/lannoc`, `/var/lib/lannoc`, `lannoc.service`, the packages `lannoc` | Linux servers |
| `LAN-NOC.exe`, its start menu entry and start with Windows | Windows servers |
| `LAN-NOC-Setup-*.exe` | Every installed Windows version looks for this name to update itself |
| Service `LANNOCAgent`, `LAN-NOC-Agent` folders, `/etc/lannoc-agent`, `io.lannoc.rmm-agent`, *LAN NOC Agent.app* | Every endpoint |
| `stsfin/lannoc` on Docker Hub and GitHub, the Helm chart, `stsfin.LANNOC` for WinGet | Everybody's update commands |

## 2. What keeps its name

- **Tables in the database** (`lanmap_users` and others) and **data files**. Nobody sees them, and a failed move would cost accounts or a map.
- **Addresses of the API**, also those with a version such as `/api/v56/…` (857 of 1,035). Agents and people's scripts call them.
- **Element IDs with a version** (`v53-plugins-card` and 1,881 others). Hidden cards and card order are saved under them.
- **The changelog, the release notes and the split plans** as far as they tell what happened. Their links to files are updated only where they would break.
- **Old names an update has to find**: the removal scripts must go on deleting `lannoc-agent` files and services.

## 3. Rules for every batch

- **A script does the renaming**, from a list of exact names. No search and replace of `lannoc`: that would also hit addresses, services and folders of groups B and C.
- **Nothing else in the same commit.** No fix, no move, no new text. So Git sees each file as renamed and its history stays readable.
- **Nobody else works on the code meanwhile.** A batch touches hundreds of files, so every open change would collide. Everything is merged first, and work goes on from the renamed state.
- **The old name works for a while in group B**, and the manual says until when. Nothing stops working on the day of the update.
- Full test run, list of routes and list of page parts for each commit. They have to be the same as before, apart from the names.
- Browser check: every tab in English and Finnish, an old browser with saved settings, and one that still has the old page open.

## 4. The batches

- [x] *Batch 1, safety net and the script* (2026-12-27)
  - `scripts/rename_names.py`: renames the files of a group and changes their uses. It stops when a new name is taken. A second run changes nothing.
  - 20 names already exist in both forms, such as `lannoc_modules` (a module) and `z9_modules.json` (a data file). The script changes whole names only, so they stay apart.
  - `tests/old_names.txt` lists every old name that is left, and why it may stay. `tests/test_old_names.py` fails when a new one appears.
  - `.git-blame-ignore-revs` for the renaming commits.
  - *Tried in a throwaway copy*: batches 2 and 3 rename 870 files and change their uses in 7 seconds. The full test run found four places that build a name from parts or sort by it; the script handles them now.
- [x] *Batch 2, the Python modules* (389 files, 1 of the Windows build and 1 test)
  - `serve_map.py`, the tests, the Windows build, the Linux packages and the API reference name modules too.
  - The two agents with a hyphen (`lannoc-agent.py`, `lannoc-rmm-agent.py`) are not part of it: see batch 6.
  - Plugins are Python files that run inside the server, so one that somebody wrote may import a `lannoc_…` module. For plugins the old name keeps working and leads to the new module (`_OldModuleNames` in `z9_plugins.py`).
  - *Result*: 391 files renamed, and their uses in 678 files. The list of routes is the same as before. Plugins got a manual page and tests.
- [x] *Batch 3, scripts, styles and language packs* (479 files)
  - The server finds what it may hand out by the start of the name (`lannoc-*`). That changes with the files, or the page stays empty.
  - The service worker gets a new cache name, so the old files leave the browser.
  - *Result*: 479 files renamed, and their uses in 68 files. The list of page parts is the same as before.
  - *Checked in the browser* with synthetic data: all tabs, the phone page, the first setup and the status page in Finnish, and the page and the phone page in English. No file is asked for under its old name. Clearing the old cache was checked in Edge.
- [x] *Batch 4, names inside the page*
  - `window.LanMapCore` becomes `window.Z9Core`, and so on. `LanNoc…` and `LanMap…` become one family, so each pair is checked for the same new name first.
  - Events such as `lanmap:langchange` change with them.
  - Plugins are Python and don't use these names.
  - *Result*: 173 names in 507 files, 19 events, and the ids and marks that only scripts use. No two names became the same one. The lists of routes and of page parts are the same as before, apart from the names. The service worker has a new cache name again.
  - *Found by the full test run*: the sign-in windows for mail and Google Drive build the name of their message from parts, so the script had missed it. They have the new name too.
  - *What stays*: the file ending `.lanmap`, `lanmap-bundle-*`, the example roles for Kubernetes and the XML root `lanmapReport`. People have files and clusters with these names.
  - *Checked in the browser* with synthetic data: all tabs in English and Finnish, without an error and without a file under an old name.
- [x] *Batch 5, translation keys* (4,374 keys in 31 packs)
  - `v87…` gets the prefix of its feature, by a list that a person reads: `v41…` alone is spread over several features. The same goes for the few keys with a phase, such as `p17TabRack`.
  - First out: 131 keys that the code never names in full. Each is either built from parts or not used any more.
  - Keys in 198 Python files as well: the server sends them as `error_key`.
  - **Saved texts have to move along**: texts people replaced are stored under the old key. A list from old to new stays in the server and is used when they are read.
  - An older phone page or agent may still get or send an old key. The same list answers for it.
  - One feature per commit, with the check that all 31 packs have the same keys.
  - *Result*: 142 of 4,470 keys were not used any more and are gone. The other 4,328 have new names, in ten commits, one per group of features. The code builds no key from parts. `tests/test_old_text_keys.py` and `tests/test_i18n_parity.py` guard them.
  - *The list from old to new* is `modules/core/z9_old_text_keys.py`. It is used when replaced texts are read, saved or imported, for texts in pages that the server writes, for every `…_key` in an answer, and when an alert is cleared by its saved key.
  - *Found on the way*: seven texts that no pack had, so they stayed in English; a heading that began with a number for no reason; and replaced texts that were missing after the browser was opened again. All are fixed.
  - *What a page that is still open sees*: English texts, until it is loaded again.
  - *Checked in the browser* with synthetic data: all tabs in English and Finnish without a raw key, and a text replaced under its old key.
- [x] *Batch 6, agents and scripts, both names working*
  - The server's own settings: at the start, each `LANMAP_…` that is set also counts as `Z9_…`, unless the new name is set too. So no compose file has to change. The examples get the new names.
  - The server takes `X-Z9-Token` and `X-LanMap-Token`, the scripts read `Z9_URL` and then `LANNOC_URL`, and so on for all of group B.
  - Prometheus sends both names of the 8 values for a while, and the manual shows how to change a dashboard.
  - Restoring and cleaning up find `lannoc-backup-*` and `z9-backup-*`.
  - Settings in the browser are read under the old name once and saved under the new one. Nobody loses the theme or has to sign in again.
  - `z9-probe.py` and `z9-rmm-agent.py`: the address they are fetched from stays, because installed ones update from it.
  - *Result*: as planned, for all of group B. `tests/test_old_outside_names.py` checks both names of each, and the manual page [Old names that still work](manual/old-names.md) says until when.
  - *Added to the plan*: the variables for Ansible (`lanmap_mac` and others) are sent under both names too.
  - *What stays*: the sensors in Home Assistant, because a second set would double them in everybody's dashboards; the backup folders `lannoc-backups`, because saved settings name them; and the start `LANNOC_` for secrets, because `Z9_` would open the settings of the server to it.
  - *Corrected*: `LANMAP_ADMIN_PIN` was only a name in the page that nothing set, and `LANMAP_SUBNET` and the database settings of the Helm chart were never read.
  - *Checked in the browser* with synthetic data: a browser with settings and a sign-in under the old names keeps its theme, language and sign-in, on the page, the phone page and the status page.
- [x] *Batch 7, the installed programs* (new installations)
  - *Linux*: two packages from one script. `z9` is for new installations: `/opt/z9`, `/var/lib/z9`, `z9.service`. `lannoc` updates an older one where it is. Neither installs next to the other. A single package would have had to move files of running servers.
  - *Windows*: one installer for both. Where it finds `LAN-NOC.exe`, everything keeps its name; otherwise the folder, the program, the start menu and the start with Windows are called Z9. The data folder of an older installation is found again, also after it was removed.
  - *Tests*: `deploy/linux/test-packages.sh` and `packaging/windows/test-installer.ps1` install, update and remove the packages on GitHub's computers. Each starts from v5.40.0 too.
  - *Added later*, for 6.0: each release has the Windows installer as `Z9-Setup-*` and `LAN-NOC-Setup-*`, each with its checksums, and the Helm chart as `z9` and `lannoc`. A chart refuses to update what the other one installed, because that would delete the data. `deploy/helm/test-charts.sh` tries it on a small cluster in GitHub's build.
  - *What stays*: the image `stsfin/lannoc` and `stsfin.LANNOC` for WinGet, because people's update commands use them.
  - *Not part of it*, now on the roadmap: the move of installed servers and endpoints ([Deferred](ROADMAP.md#deferred)).

## 5. What can go wrong

- *Plugins*: they are not in this repository, so no test sees them. The release notes have to name the change.
- *A name in a text*: a module that is imported by its name in a string is not found by the compiler, only when it is needed. The script lists these.
- *Two versions in one folder*: an update that copies over the old files leaves the old ones next to them. The server must not hand them out.
- *Open pages*: a page that is open during the update asks for files that no longer exist.
- *Git*: a branch from before the renaming is hard to merge. That is why nobody works beside it.

## 6. Decisions

| Question | Proposal |
|---|---|
| When? | **Decided**: batches 1 to 3 before [step 6 of the split plan](MODULE-SPLIT-PLAN.md#step-6--real-lazy-loading): its loader gets a list of all script names, which would otherwise be written twice. |
| `LanMap…` too? | Yes, in batch 4. Otherwise the page keeps two old names. |
| How long do the old names of group B work? | Decided as *until 6.0, and at least 6 months*. 6.0.0 came sooner, so: at least until the end of June 2027. Sign-in headers without an end. |
| Rename the GitHub repository and the Docker image? | Not now. GitHub sends old links on, but Docker Hub does not, so every installation would have to change its image. A second image under the new name could come first. |
| Installed servers and endpoints? | New installations only, until a move is tried on each system. |

## 7. Size

| Batch | Size | Risk |
|---|---|---|
| 1 Safety net and the script | small to medium | none |
| 2 Python modules | medium, done by the script | low |
| 3 Scripts, styles and language packs | medium, done by the script | low |
| 4 Names inside the page | medium | medium |
| 5 Translation keys | large: 4,374 names to choose | medium |
| 6 Agents and scripts | medium | medium |
| 7 Installed programs | large | high |

Batches 1 to 3 do what most people would notice in the code. The rest can wait, or stay undone, without harm.
