# Live map sync and conflict protection

Open browser tabs automatically follow server-side map updates (scans, site agents, network probes, or edits from another browser) even without Business Mode's database, and stale tabs cannot silently overwrite a newer map.

## Where in the UI

- Automatic on the main **Map** page (`network-map.html`), no extra toggle required.

## What it does

- **Background version check**: every 15 seconds while the tab is visible, the page checks `GET /api/topology/version`.
  - If you have no unsaved edits, a newer server version reloads smoothly into the map.
  - If you have unsaved edits, newly discovered devices and links from the server are merged into your view without wiping your local changes.
- **Conflict protection on save**: `POST /api/save-topology` sends `expectedVersion`. If another scan or browser saved a newer version first, the server returns HTTP `409 Conflict` instead of overwriting it; the page merges the newer server updates into your canvas so you can review and save again cleanly.

## Where it is kept

| What | Where in the data folder |
|---|---|
| Map nodes, links, and monotonic `meta.version` | `topology.json` |

## What is not supported

- Real-time sub-second push (WebSocket/SSE) is not used in file mode; updates appear on the next 15-second poll or immediately on Save.
