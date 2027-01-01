# Incident timeline & post-mortem log

A list of incidents with severity, status, affected devices, and root-cause and fix notes.

## Where

**Audit → Incident Timeline & Post-Mortem Log.**

## How incidents get there

- **Automatically**: device-offline, down and outage events from the event history are grouped into one incident when they are less than 15 minutes apart.
  - The title names the device, or says how many devices went offline, or that the internet connection was down. It is shown in your language until you change it.
  - Severity is critical for a WAN outage or three or more devices, otherwise warning.
- **By hand**: **＋ Log Incident**, with a title, severity (critical, warning, info) and notes.
- **From the Incident Timeline & Runbooks card** (Audit): the ＋ button logs an incident with only a title. The card lists the incidents of this log that are not closed, and its ✓ / ↺ button resolves and reopens them.

## Recovery steps for a device

**📖 Runbooks** on the *Incident Timeline & Runbooks* card opens a window where you write down how to get a device working again. Choose the device, write the steps (up to 8,000 characters) and click **Save**. Save an empty text to remove them.

- They are kept in `settings.json` (`v42Runbooks`).
- The runbook field in the side panel of a device on the map is a separate text, kept with the device in the map. What you write in one doesn't show in the other.

## Status

- **Open** → **Resolved** with the **Resolve** button, and back with **Reopen**.
- An automatic incident stays **Open** as long as one of its devices is offline, and shows for how long. It resolves itself when the last one is back, with the real length of the outage, unless someone set its status by hand.
- A title, severity or status that you set stays. On the page you can change the status and the notes; title and severity of an existing incident only through the [API](#api).
- **Close resolved (N)** closes every resolved incident at once, after a confirmation. Closed incidents:
  - stay saved with all their notes;
  - are hidden from the list until **Show closed (N)** is ticked;
  - open again with **Reopen**.
- **🗑 Delete** removes an incident for good. A deleted automatic incident stays deleted: the same outage is not grouped again.

## Where it is stored

- `incidents.json` in the data folder: the 150 most recent incidents.
- `incidents_dismissed.json`: the outage windows of deleted automatic incidents (at most 500), so they are not grouped again.
- The public status page does not show this log.

## API

- `GET /api/v28/incidents`: groups new outages, then returns the list (newest first).
- `POST /api/v28/incidents`: create (`title` required), or update by `id` (admin).
- `POST /api/v28/incidents/close-resolved`: close all resolved incidents; answers `{ "closed": N }` (admin).
- `POST /api/v28/incidents/delete` `{ "id": … }` (admin).
- `POST /api/v42/incidents/add` and `/api/v42/incidents/resolve` (admin): the runbook card's older routes. They write to this log too.

## Moved from older versions

Older versions kept the runbook card's incidents in `settings.json` (`v42Incidents`). At startup they are moved into `incidents.json` once, with their IDs, times, notes and resolved state, and the key is removed from the settings. The log keeps its newest 150 incidents, so if the log is already full, the oldest moved incidents may not be kept.

## Related, but separate

- **Tools → Operations Suite → Maintenance & Uptime → Incident Timeline** shows raw device up/down changes (`node_state_events.json`). It is not this log.
- **Automated Incident Post-Mortem Generator** (Audit) writes a post-mortem report; it does not add to this log.

## Program files

- `modules/automation/z9_incident_log.py`: The log of incidents
- `modules/automation/z9_postmortems.py`: Post-mortems: a report about an outage that is over
