# Wallboard, Kiosk Mode, Saved Views & Guest Links

Display Z9 on a NOC TV with rotating slides and room tours, save filtered map views, and share time-limited read-only guest links.

## Where it is in the UI

- **Wallboard Mode**: *Map → View ▾ → Wallboard* (or press `W`; press `Esc` to exit).
- **Kiosk TV Presets & Wallboard Rotation**: *Settings → Telemetry & Metrics → WAN Monitor & Wallboard* (includes *Custom Wallboard View Rotation* and *Wallboard Presets (Kiosk TV)*).
- **Automation Monitor Slide**: Wallboard bottom bar → *Slide* dropdown → *Automation Monitor* (or enabled as a slide in Kiosk TV presets).
- **Saved Views & Read-Only Guest Links**: *Tools → NOC Utilities → Z9 Control Center Operations Suite → Views / Kiosk / Guest* (or `Ctrl+K` → *Saved Views, Kiosk & Guest Links*).

## What it does

- **Wallboard Mode**:
  - Hides toolbars and side panels and shows a compact bottom bar with online/offline counts, WAN throughput, last scan time, site selector, slide selector, *Auto-Tour*, *Rotate Views*, and *Kiosk TV*.
  - *Auto-Tour* cycles through rooms (excluding `Mobile`), isolating and zooming each room every 20 seconds (or `?cycle=5..300`), and restores your previous filter on exit.
  - *Rotate Views* cycles through enabled views (`Main LAN Map`, `Isometric 3D`, `Zigbee`, `Matter`, `Stats`, `Rack`, `IPAM`, `Table`, `IoT`, `3D Flyby`), automatically skipping Zigbee/Matter when empty.
- **Isometric 3D view**:
  - Every room is a card with its devices, and rooms with offline devices come first. It shows how many devices of the room are online.
  - *Tools → NOC Utilities → Isometric 3D-Style Wallboard View* opens it in a window, where you choose a site and switch between 2.5D and flat. It is also one of the slides.
  - Devices without a room are together on a card of their own.
- **Kiosk TV Mode**:
  - Opens browser fullscreen with a floating bottom HUD (site filter, slide countdown, online/critical-offline counter, clock, Prev/Pause/Next, settings popover, and *Copy Kiosk URL*).
  - Rotates selected slides (`Map`, `Isometric 3D`, `Stats`, `Audit`, `Rack`, `Automation Monitor`), smoothly auto-scrolls tall pages, hides unconfigured/empty cards, and shifts the HUD by `±2 px` every 60 seconds to reduce OLED burn-in.
  - Launch directly by URL with `?wallboard=1` (optional `&interval=5..300&views=...&site=...`).
- **Automation Monitor Slide**:
  - Full-screen view refreshing every 60 seconds showing armed flows, up to 14 recent flow runs, and up to 12 live self-heal actions.
- **Saved Map Views**:
  - Stores named map filters (`name`, `search`, and rotation interval) and provides a *Start Kiosk Rotate* bar that cycles through saved views.
- **Read-Only Guest Links**:
  - Generates a one-time URL (`?guest=<token>`) with a label and expiry (7, 30, 90, 365 days, or never; up to 3,650 days via API). Only the SHA-256 hash is saved on the server; the full link is shown once at creation.
  - Tracks when each link was last used (updated at most once every 5 minutes) and can be revoked at any time.
  - Enforced server-side: a guest token can only `GET` a strict read-only allowlist (map topology, history, racks, IPAM summary, branding, language overrides, status page, and images). Every `POST` request returns `403 Read-only guest access`.

## Where the data is kept

- `saved_views.json` — saved map views.
- `guest_tokens.json` — hashed guest link records (`tokenHash`, label, expiry, last-used timestamp).
- `settings.json` — `uiPreferences.wbRotation` (wallboard view rotation list).
- Browser `localStorage` — `z9_wallboard_cfg_v1` (Kiosk TV presets) and `z9_viz_wb_*` (wallboard auto-rotate state).

## Permissions

- Viewing saved views and guest tokens requires sign-in (checking a `?guest=` link does not).
- Creating/deleting saved views and creating/revoking guest links requires an administrator (an account with the right `settings:write`). No step-up confirmation is required.
- The Automation Monitor slide requires the `flows` module to be enabled.

## Limits and what is not supported

- **Kiosk TV presets are per-browser**: `z9_wallboard_cfg_v1` is stored in browser `localStorage`, not on the server. Use *Copy Kiosk URL* to bookmark the exact slides, interval, and site on a TV.
- **Order of the wallboard views**: Saved on the server. A new browser takes the saved order; a browser that already has an order of its own keeps it.
- **`?wallboard=1` and `?kiosk=1`**: `?wallboard=1` opens the wallboard with the Kiosk TV slides. `?kiosk=1` shows the saved views in turn, or the wallboard when there are no saved views.
- **Guest links are map-only**: Guest tokens cannot access Stats, Containers, Flows, Audit, or RMM APIs — only the read-only map/rack/IPAM/status allowlist.
- **Saved Views UI fields**: The UI form only sets `name`, `search`, and rotation seconds (5–300 s); applying a view sets search and category, not room or layout.

## Program files

- `modules/map/z9_saved_views.py`: Saved views of the map
- `modules/core/z9_guest_links.py`: Guest links: somebody opens the map without signing in, to look only
- `modules/core/z9_page_text.py`: The texts of pages and reports that the server writes, in the reader's language
