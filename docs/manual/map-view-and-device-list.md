# Finding devices: filters, map view and the device list

Narrow the map down to what you look for, set the view it opens with, and list the same devices in a table.

## Where in the UI

- **Map**: the row of filters above the map, the *View* menu, the buttons on the map, and the counters.
- **Devices**: the table of all devices, with its own search field.

## What it does

- **Search and filters**: search, site, room, floor, category and status work together. A device must match all of them.
  - The search looks at the name, addresses, MAC, vendor, site and room, among others.
  - Site and floor hide the other devices. Search, room, category and status fade them, and they stay on the map.
  - Choosing a room also shows the rooms whose names begin with it: *Office* finds *Office 2*.
  - These filters are not saved. They are empty when you load the page again.
- **Filters** button: hides devices on the map.
  - Show only the infrastructure, critical devices, devices that are offline, or devices that are not confirmed.
  - Switch off types of devices, or show only some VLANs.
  - *Fold clients on switches* hides the clients of every switch, router and access point. The small number on such a device folds and unfolds only its own.
  - This browser remembers these choices. *Show All* removes them.
- **Only Room**: hides everything outside the chosen room. This browser remembers the button, not the room.
- **Counters**: a click on *offline* shows only devices that are offline. A click on *unapproved* goes to the next device that a scan found and nobody has confirmed.
- **Floors**: with two or more floors, a row of buttons for them appears.
- **Room Zones**: draws a frame around two or more devices of the same room that stand near each other. A room spread over the map gets several frames.
- **Zigbee and Matter**: these devices are shown as one box per hub. Click a box to open its own map, or show them all on the main map with *Show Zigbee on LAN Map*.
- **Moving around**: drag the background to move, use the wheel to zoom. *Fit View* shows what the filters leave.
- **Legend**: its button opens and closes it. On a small map it is closed. Point at a closed legend to see it for a moment, or press the button to keep it open.
- **Small overview map**: in the corner, with a frame for what you see. Click in it or drag the frame to move the map. It grows and shrinks with the window; very narrow windows do not have it.
- **Default view**: *Save View as Default* keeps the current place and zoom, and whether the floor plan is shown. *Default View* goes back to it.
- **Heat lines**: this button colours the connections by how fast the devices answer, and offline ones are red and dashed. This browser remembers it.

  | Colour | Wired | Wireless |
  |---|---|---|
  | Green | under 5 ms | under 30 ms |
  | Blue | 5–24 ms | 30–149 ms |
  | Amber | 25–79 ms | 150–499 ms |
  | Orange | 80 ms or more | 500 ms or more |

- **Hover boxes**: point at a device or a connection to see its state and load without opening it. Click the device for its [side panel](device-panel.md).
- **Who else is here**: 👥 in the top bar is the number of open Z9 pages. Point at it for the names and the tab each of them is on. It is updated every 15 seconds.
- **The device list**
  - It follows the filters of the map, and its own search on top of them. Several words must all match.
  - *Columns* chooses what is shown. Click a heading to sort, and again to turn the order round. Devices without a value come last.
  - A device without a customer of its own shows the customer of the RMM endpoint with the same address.
  - *RMM ↗* opens the endpoint that belongs to the device. A click on a row shows the device on the map.

## Where it is kept

| What | Where |
|---|---|
| Default view | This browser, and `uiPreferences.defaultView` in `settings.json` for browsers that have none yet |
| Columns, the choices of the *Filters* button, *Room Zones*, *Only Room*, *Show Zigbee on LAN Map*, open or closed legend | This browser only |

## Who can use it

Everyone who sees the map. Only an administrator can save the default view.

## What is not supported

- A new default view does not replace the one another browser already has.
- The room *Mobile* gets no frame.
- To keep a search for later, use [saved views](wallboard-and-saved-views.md).

## Program files

- `modules/map/z9_map_query.py`: Finds devices on the map by a question in words
- `modules/map/z9_saved_views.py`: Saved views of the map
