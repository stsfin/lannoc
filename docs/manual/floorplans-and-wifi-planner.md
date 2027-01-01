# Floor Plans, Wi-Fi Planner, Multi-Floor & Campus View

Overlay building floor plans behind your network map, draw attenuating walls for Wi-Fi coverage previews, navigate multiple floors with riser links, and group sites and buildings in Campus view.

## Where it is in the UI

- *Settings → Appearance & Map → Floorplan Background Overlay* — upload, show/hide, position, scale, and adjust opacity for the default floor plan or per-floor plans.
- *Map → Edit ▾* — *Draw Wall*, *Clear Walls*, and *Calibrate Scale*.
- *Map → View ▾* — *Arrange Rooms + Fit Floorplan* (under *Layout*), *Restore Layout*, *AP Rings*, and *Wi-Fi Floorplan*.
- *Map sub-bar* — *Building / Floor* filter, floor tabs bar, floating left-edge **Floor Elevator** (appears automatically when ≥ 2 floors exist), and floating bottom-left **Riser Jump Strip** (when risers exist).
- *Map → Map tools → Multi-Floor & Multi-Building Riser Links* (or the button of the same name under *Tools → NOC Utilities*) — manage riser links.
- *Settings → Customization & Modules → Enterprise / Campus Physical View* — enables the top-level **Campus** tab (*Sites & Buildings* and *Risers, Cableways & Trunks*).

## What it does

- **Floor Plans**:
  - Supports one default floor plan and separate per-floor plans. The map shows the active floor's plan if one is uploaded, otherwise the default plan.
  - Accepts PNG, JPG/JPEG, WebP (up to 15 MB, resized client-side to max 2000 px) and SVG (up to 1.5 MB, sanitized client-side and server-side to strip scripts, iframes, and event handlers).
  - Supports *Auto-Arrange by Room + Fit Floorplan*, *Scale Floorplan to Nodes*, *Reset Layout & Scale*, and full Undo (`Ctrl+Z`). Floor plan images are included in SVG and PNG map exports.
- **Walls, Scale Calibration & AP Rings**:
  - *Draw Wall* lets you click two points on the map using 6 materials with fixed ray-attenuation multipliers: Glass (0.90), Drywall (0.82), Wood (0.78), Brick (0.68), Concrete (0.58), and Metal (0.40). Click a wall in Draw Wall mode to delete it.
  - *Calibrate Scale* sets pixels-per-meter (`pxPerMeter`) from two points of known distance.
  - *AP Rings* draws 2.4 GHz (18 m calibrated, or 340 px uncalibrated) and 5 GHz (10 m calibrated, or 200 px uncalibrated) coverage rings around online routers and APs, ray-casting 48 rays through drawn walls.
- **Wi-Fi Floorplan Planner**:
  - Interactive modal to drag routers and APs onto their physical rooms independently of the logical diagram (`fpX`/`fpY`). If the floor plan is visible on the map, dragging also updates the node's map coordinates.
- **Multi-Floor Elevator & Risers**:
  - The floating Floor Elevator lists floors highest-first (recognizing basement prefixes such as `B`, `K`, `UG`, `Basement`, `Kellari`, `Keller` as negative levels) with a red dot on floors that have offline devices.
  - Risers combine up to 60 manual riser records (linking two map nodes with floor, medium, speed, and notes) with auto-detected risers (any topology link between nodes on different floors or buildings). Clicking a riser switches floors and jumps to the target device.
- **Campus View**:
  - *Sites & Buildings* groups devices by `site → building → floor` with online counts and Multi-WAN badges; clicking any site or floor drills straight into the filtered map.
  - *Risers, Cableways & Trunks* lists inter-floor, inter-site, VPN, and optical links alongside manual risers.

## Where the data is kept

- `topology.json` — floor plan metadata (`meta.floorplan`, `meta.floorplans`), drawn walls (`meta.walls`), scale (`meta.pxPerMeter`), and AP planner coordinates (`fpX`/`fpY`).
- `images/` in the data folder — uploaded floor plan image files (removing a plan from the map leaves the file for Undo/backups; unreferenced images are tracked in `images/unused.json` with a 30-day retention window).
- `settings.json` — `uiPreferences.wifiPlannerPositions` (backup of Wi-Fi planner AP positions) and `v43Risers` (manual risers).
- Browser `localStorage` — `z9_campus_mode_v1` (Campus tab toggle), `z9_viz_ap_rings_v1` (AP Rings toggle), and `z9_default_view_v1`.

## Permissions

- Uploading images, saving risers, and saving settings require an administrator (an account with the right `settings:write`).
- Saving floor plan position/scale, walls, and node positions to `topology.json` requires an account with the right `map:write`. In read-only mode, editing controls are disabled. No step-up confirmation is required.

## Limits and what is not supported

- **Must click *Save \***: Uploading a floor plan, adjusting scale/offset, or drawing walls is not persisted to `topology.json` until you click *Save \** in the map toolbar.
- **Walls are not per-floor**: `meta.walls` is stored once per map, so the same drawn walls appear on every floor in a multi-floor topology.
- **2D approximation only**: AP Rings use a 48-ray 2D material-multiplier approximation, not a 3D RF propagation or real dBm simulation, and ignore ceiling/floor attenuation and real AP transmit power. The Wi-Fi Floorplan modal draws simple circles even when walls are visible.
- **Campus toggle is per-browser**: *Enterprise / Campus Physical View* is saved in browser `localStorage`, so it must be turned on in each browser.
- **Riser caps**: Up to 60 manual risers; auto-detected risers cannot be deleted from the Riser modal (edit the underlying link or node floor instead). The floating map strip shows up to 6 risers directly.

## Program files

- `modules/map/z9_image_store.py`: Pictures of devices and floor plans
- `modules/map/z9_risers.py`: Cable links between floors
- `modules/map/z9_map_routes.py`: The map itself: loading it, saving it from the editor (in Business Mode also to the database, which refuses a save over someone else's newer map), and the quick online/offline check
