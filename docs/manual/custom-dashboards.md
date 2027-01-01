# Your own dashboards

Put together a page with the numbers you want to see, and share it with a link.

## Where in the UI

*Settings → Customization & Modules → Custom Drag-and-Drop Dashboard Builder*

## What it does

- **Make a board**: press *New board*, enter a name, and choose widgets under *Add a widget*. Drag them into the order you want and press *Save*.
- **Widgets**:
  - Online
  - Patch Compliance
  - Open tickets
  - NetFlow / sFlow / IPFIX Top Talkers
  - Warranties
  - Idle Virtual Machines & Servers
  - Avg Latency
  - Outage Cause & Flapping Devices
- **Open Live** opens the board as a page of its own. It loads new numbers every 60 seconds, so it also suits a screen on the wall.
- **Share Link** makes a link that works without signing in. Whoever has the link sees all numbers of the board, but can't change anything.
  - The link works until you delete it. A new link has a new address, and the old one stays dead.
- **Start Page**: the marked board opens at the address `/board/` of your server.

## Where it is kept

`custom_dashboards.json` in the data folder, with the share links.

## Who can use it

- Saving, sharing and deleting are for an administrator: an account with the right to change settings.
- To open a board without a share link, you must be signed in. RMM roles that are limited to some customers see only the numbers of those customers.

## What is not supported

- *Start Page* does not change what opens after you sign in. For that, see *Default Home View* in [Language, colours and branding](language-theme-and-branding.md).
- Each widget can be on a board once. You can have up to 50 boards.
- The order can only be changed with a mouse.
- For the map and rotating pages on a TV, see [Wallboard](wallboard-and-saved-views.md).

## Program files

- `modules/core/z9_custom_dashboards.py`: Saved widget boards with live widget rendering, start-page selection, and read-only share links
