# Topology time travel

Compare the map at two points in time: what was added or removed, which devices changed IP address or room, which went offline or came online, and which links appeared or disappeared.

## Where

- **Tools → Topology Time-Travel & Visual Diff**.
- **Audit → Ask / Wiki / Storm → Time travel & QR labels**. It is the same view, plus a link to print cable and rack QR labels.

## Points in time you can pick

Both **From** and **To** list:

- **Live map**: the topology as it is now.
- **Saved snapshots**: taken with **📸 Capture snapshot**. The newest 120 are kept.
- **Git topology backup**: every commit of `topology.json` in the Git backup folder, when Git backup is set up (Settings → Alerts, Backups & Reports → Git-Backed Topology & Config History). The newest 25 commits are listed.

The view opens with the newest saved point against the live map. Change either list to compare again.

## What is compared

- **Added / Removed**: by device ID.
- **IP or room changed**: the IP always; the room only when both sides record one (older snapshots and Git backups without rooms are not compared on room).
- **Went offline / Came online**: only when both sides record online status. Git backups do not store it, so the view says so instead of showing an empty list.
- **Links**: links added and removed, counted.

## Where it is stored

- `timemachine_snapshots.json` in the data folder: the saved snapshots (ID, label, devices with IP, online status and room, links).
- `git-backup/` in the data folder: the Git topology backup repository. Time travel only reads it.

## API

- `GET /api/v60/timemachine/snapshots`: saved snapshots (`snapshots`) and Git commits (`git`).
- `GET /api/v60/timemachine/diff?from=…&to=…`: compare two points. A point is `live`, a snapshot ID, or `git:<commit sha>`. Unknown points answer 400.
- `POST /api/v60/timemachine/snapshot` `{ "label": … }`: save the live map as a snapshot (admin).
- `GET /api/v42/timetravel`: Git commits only, and `?sha=…` to compare one with the live map (kept for older clients).

## Not supported

- Restoring the map to an earlier point. Time travel only shows the difference.
- Deleting single snapshots from the UI.

## Program files

- `modules/map/z9_time_travel.py`: Compares the map at two points in time
- `modules/core/z9_git_backup.py`: Saves the map and switch configurations to GitHub, Gitea, Forgejo or GitLab
