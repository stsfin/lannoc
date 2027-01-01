# TrueNAS SCALE apps

The apps installed on a TrueNAS SCALE server, with their state and ports.

## Where

**Stats → TrueNAS SCALE Apps.** **Refresh** reads the list again. Set up the TrueNAS connection (host and API key) under Settings first.

## What each row shows

- **Name**: shortened when long; the full name shows on hover.
- **Version**: the app version TrueNAS reports.
- **State**: RUNNING, DEPLOYING or ACTIVE count as running; anything else (for example STOPPED) shows as a warning.
- **Open ↗**: the app's first web portal, when TrueNAS lists one.
- **Ports**: host port → container port and protocol, for example `30027 → 80/tcp`, or `30024/udp` when both ports are the same. A port bound on both IPv4 and IPv6 is listed once. At most 6 ports per app.

Ten apps per page, with page buttons below.

## Data

Read live from the TrueNAS API on each refresh; nothing is stored. `GET /api/v24/containers` returns the apps under `truenas.apps`, together with Docker and Kubernetes containers.

## Program files

- `modules/integrations/z9_truenas_apps.py`: The apps of a TrueNAS, for the containers card and for the TrueNAS on the map
- `modules/integrations/z9_truenas_client.py`: Talks to a TrueNAS
- `modules/integrations/z9_containers.py`: The containers card: Docker, Kubernetes and TrueNAS apps, and which ports they open
