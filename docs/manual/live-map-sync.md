# Live map sync and conflict protection

Open browser tabs automatically follow server-side map updates (scans, site agents, network probes, or edits from another browser) even without Business Mode's database, and stale tabs cannot silently overwrite a newer map.

## Where in the UI

- Automatic on the main **Map** page (`network-map.html`), no extra toggle required.

## What it does

- **Follows the server**: while the page is visible, it asks every 15 seconds whether there is a newer map (`GET /api/topology/version`).
  - Without unsaved changes, the page shows the new map.
  - With unsaved changes, it takes over what changed on the server and keeps yours. When the same detail of a device was changed in both places, yours stays.
  - It waits while you drag a device or type in the panel of a device.
- **Follows it back too**: when a backup is restored on the server and its map gets an older version number, open pages show that map.
- **Keeps unsaved changes over a reload**: see [Editing and saving the map](map-editing.md).
- **Saves both**: *Save* sends the version the page is based on. When the server has a newer one, it refuses (HTTP `409`). The page then takes over the newer changes, saves again, and says so.

A script that saves the map with `POST /api/save-topology` can send `expectedVersion` too. Without it, the map is replaced, as before.

## Where it is kept

| What | Where in the data folder |
|---|---|
| Map nodes, links, and monotonic `meta.version` | `topology.json` |

## What is not supported

- Changes made elsewhere don't appear at once, but within 15 seconds or when you save.
- When the storage of the browser is full, the page can't keep the server's map beside yours. After a reload with unsaved changes, an older value of a device can then win.

## Program files

- `modules/map/z9_live_presence.py`: Who has Z9 open right now, and the live event stream that tells browsers about a map saved by someone else (Business Mode)
- `modules/map/z9_map_routes.py`: The map itself: loading it, saving it from the editor (in Business Mode also to the database, which refuses a save over someone else's newer map), and the quick online/offline check
- `modules/core/business_mode.py`: Business Mode: accounts, security groups and sessions in a database, and saving the map without overwriting each other
