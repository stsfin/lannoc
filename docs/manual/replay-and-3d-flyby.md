# Replay and 3D Flyby

Play back the last 24 hours on the map, save them as a video, or fly through the network in 3D.

## Where in the UI

- *Map → View ▾ → Replay*
- *Map → View ▾ → 3D Flyby*, the key `F`, or the address of Z9 with `#flyby` at the end.

## What it does

- **Replay** shows the map as it was: each device online or offline at the time under the slider.
  - *Play* goes forward 10 minutes at a time. The speed button changes between 1×, 4× and 12×.
  - A device without an event before that time is shown as it is now.
- **Export video** in the replay bar draws the last 1, 6, 12 or 24 hours into a video of 6 to 30 seconds.
  - It can show the time, the number of devices online and offline, and the outages of the hour before.
  - Your browser makes the video. Keep the tab open until the download starts. The file is WebM or MP4, whichever the browser can record.
- **3D Flyby** shows rooms as platforms and devices as blocks. It flies by itself until you take over.

| Key or mouse | What it does |
|---|---|
| `W` `A` `S` `D` or the arrow keys | Fly. `Shift` is faster |
| `E` or `Space`, `Q` or `C` | Up and down |
| Drag, wheel | Look around, move closer or back |
| Click a device | Fly to it and show its details |
| `Esc` | Back to the map |

## Where it is kept

The replay reads the event history of the server, which holds the last 250 events. Nothing you do here is saved.

## Who can use it

Everyone who sees the map.

## What is not supported

- In a busy network 250 events can be less than 24 hours. The start of the replay is then not complete.
- Devices are drawn where they are now. A device that was moved or deleted is not shown in its old place.
- 3D Flyby needs a browser with WebGL. Without it, Z9 says so.

## Program files

- `modules/map/z9_history.py`: The log of events, and the measurements over time
- `modules/map/z9_replay_clip.py`: Replay clip: an animated picture of the outages and recoveries of the last hours
