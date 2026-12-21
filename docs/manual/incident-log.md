# Incident timeline & post-mortem log

A list of incidents with severity, status, affected devices, and root-cause and fix notes.

## Where

**Audit → Incident Timeline & Post-Mortem Log.**

## How incidents get there

- **Automatically**: device-offline, down and outage events from the event history are grouped into one incident when they are less than 15 minutes apart.
  - The title names the device, or says "WAN / Multi-Device Outage" when the WAN is involved or two or more devices are.
  - Severity is critical for a WAN outage or three or more devices, otherwise warning.
- **By hand**: **＋ Log Incident**, with a title, severity (critical, warning, info) and notes.

## Status

- **Open** → **Resolved** with the **Resolve** button, and back with **Reopen**.
- An automatically grouped outage that was still going on when it was grouped starts **Open**. It resolves itself once the outage has been over for 30 minutes, unless someone set its status by hand.
- **Close resolved (N)** closes every resolved incident at once, after a confirmation. Closed incidents:
  - stay saved with all their notes;
  - are hidden from the list until **Show closed (N)** is ticked;
  - open again with **Reopen**.
- **🗑 Delete** removes an incident for good. A deleted automatic incident stays deleted: the same outage is not grouped again.

## Where it is stored

- `incidents.json` in the data folder: the 150 most recent incidents.
- `incidents_dismissed.json`: the outage windows of deleted automatic incidents (at most 500), so they are not grouped again.
- The public status page shows the 5 most recent incidents from `incidents.json`.

## API

- `GET /api/v28/incidents`: groups new outages, then returns the list (newest first).
- `POST /api/v28/incidents`: create (`title` required), or update by `id` (admin).
- `POST /api/v28/incidents/close-resolved`: close all resolved incidents; answers `{ "closed": N }` (admin).
- `POST /api/v28/incidents/delete` `{ "id": … }` (admin).

## Related, but separate

- **Tools → Operations Suite → Maintenance & Uptime → Incident Timeline** shows raw device up/down changes (`node_state_events.json`). It is not this log.
- **Automated Incident Post-Mortem Generator** (Audit) writes a post-mortem report; it does not add to this log.
- The runbook card keeps its own short manual incident list in settings (`v42Incidents`). Merging it into this log is still open.
