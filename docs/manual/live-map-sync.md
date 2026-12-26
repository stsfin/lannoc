# Live map sync and conflict protection

Open browser tabs automatically follow server-side map updates (scans, site agents, network probes, or edits from another browser) even without Business Mode's database, and stale tabs cannot silently overwrite a newer map.

## Where in the UI

- Automatic on the main **Map** page (`network-map.html`), no extra toggle required.

## What it does

- **Follows the server**: while the page is visible, it asks every 15 seconds whether there is a newer map (`GET /api/topology/version`).
  - Without unsaved changes, the page shows the new map.
  - With unsaved changes, it takes over what changed on the server and keeps yours. When the same detail of a device was changed in both places, yours stays.
  - It waits while you drag a device or type in the panel of a device.
- **Saves both**: *Save* sends the version the page is based on. When the server has a newer one, it refuses (HTTP `409`). The page then takes over the newer changes, saves again, and says so.

A script that saves the map with `POST /api/save-topology` can send `expectedVersion` too. Without it, the map is replaced, as before.

## Where it is kept

| What | Where in the data folder |
|---|---|
| Map nodes, links, and monotonic `meta.version` | `topology.json` |

## What is not supported

- Changes made elsewhere don't appear at once, but within 15 seconds or when you save.
- After the page is loaded again, it no longer knows which of its unsaved changes are its own. New devices are still taken over, but an older value of an existing device can win.
