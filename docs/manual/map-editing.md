# Editing and saving the map

Changes on the map are first only in your browser. *Save* writes them to the server, where everybody else sees them.

## Where in the UI

- **Map**: the *Edit* menu, *Save*, *Undo* and *Redo*, and the [side panel](device-panel.md) of the device or connection you click.
- Only an administrator can change the map. In read-only mode the buttons do nothing or ask you to sign in.

## What it does

- **Unsaved changes**: *Save* is marked while something is not saved. The changes stay in this browser when you load the page again, and Z9 says that they are still there. *Reset Local Edits* drops them and loads the map from the server.
- **Undo and redo**: *Ctrl+Z* and *Ctrl+Y*, up to 35 steps. They hold devices, connections, networks, walls, the scale and your own icons. What scans report, such as online or ping, is not changed by a step back.
- **Icons**: a device gets the line icon of its category, in the colour of that category. In the side panel you can choose another one: a brand, a built-in icon, an emoji, or a picture of your own. Dropdown lists show emoji where the rest of the page shows line icons, because a list of the browser can hold only text.
  - Your own picture can be an SVG of up to 64 KB, or another picture of up to 2 MB, which is made 64 × 64 pixels. *Settings → Appearance* lists them and says how many devices use each.
- **Connections**: *Connect* links two devices you click one after the other. *Esc* cancels. *Insert Unmanaged Switch Here* on a connection puts an unmanaged switch in the middle, and the ports at both ends stay.
- **Walls and scale**: on a floor plan, *Draw Wall* draws walls of the chosen material between two points. Click a wall to remove it. *Calibrate Scale* asks for the distance in metres between two points. Only one of the two is on at a time, and *Esc* ends it.
- **Networks**: Settings → Networks takes IPv4 networks from /16 to /30. They appear in IPAM.
- **Import**: a map from a file is shown first. The server keeps its own until you press *Save*. A bundle replaces the server's map at once, after a backup.

## Signing out

With *Require Login Screen* on, signing out removes the copy of the map from the browser. A copy with unsaved changes is kept, but not shown before the next sign-in. A guest link keeps no copy.

## Where it is kept

| What | Where |
|---|---|
| The saved map | `topology.json` in the data folder, or the Business Mode database |
| Your unsaved changes | This browser only (`z9_topology_v1`, with `z9_unsaved_v1` and `z9_server_map_v1`) |

## What is not supported

- Unsaved changes don't follow you to another browser or computer.
- The steps of *Undo* are gone after a reload.
- Two tabs of one browser share one copy: with unsaved changes in both, the tab changed last is the one that survives a reload.
- On a shared computer, save or reset before you sign out: a copy with unsaved changes stays in the storage of the browser.

## Program files

- `modules/map/z9_map_routes.py`: The map itself: loading it, saving it from the editor (in Business Mode also to the database, which refuses a save over someone else's newer map), and the quick online/offline check
- `modules/map/z9_cables.py`: What counts as a cable, and the ID on its label
- `modules/map/z9_history.py`: The log of events, and the measurements over time
