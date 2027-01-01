# Wi-Fi channels, who is at home, and cameras

Three cards on *Stats*: how busy the Wi-Fi channels are, which family members are at home, and still pictures from your cameras.

## Where in the UI

- *Stats → Wi-Fi Channel Congestion Radar*
- *Stats → Family / Presence & Screen-Time*
- *Stats → RTSP / ONVIF Camera & NVR Wall*

## Wi-Fi channels

- The bars show how busy each channel is. A strong network counts more than a weak one. On 2.4 GHz a network also counts on the channels beside it.
- **Best 2.4 GHz** is the quietest of channels 1, 6 and 11. **Best 5 GHz** is the quietest of 36, 40, 44, 48, 149, 153, 157 and 161. When nothing was heard on a band, there is no advice for it.
- Below the bars are the 12 strongest networks of the chosen band.
- The networks come from up to three places:
  - the Wi-Fi adapter of the computer that runs Z9
  - the access points of your UniFi consoles, see [Network devices](network-devices.md)
  - the channels that routers and access points on the map report about themselves
- The card measures when you open *Stats* and when you press ↻. Z9 changes no channel. Do that on your access point.

## Who is at home

1. Press **＋** and give a name, and the IP address or the MAC address of the phone or laptop that the person carries.
2. If you use Home Assistant, you can also give the address of a webhook. Z9 calls it when the person arrives or leaves.

- A person is at home while the device is online on the map. The device must be on the map.
- Z9 checks this about twice a minute, also when no page is open.
- The number of minutes is the time the device was online today. It starts again at midnight.
- ⏸ stops counting the minutes for a person, and ▶ continues. It does not block the device.
- The card shows the last four arrivals and departures.
- A flow can start when somebody arrives or leaves, see [Flow builder](flow-builder.md).

Use a fixed IP address, or a MAC address that does not change. Many phones use a random MAC address for each network.

## Cameras

- **＋** adds a camera with a name, its IP address and the address of its still picture. If the camera asks for a sign-in, put it in the address: `http://user:password@192.0.2.43/snapshot.jpg`. The page shows the address without the password.
- **Auto-Discover** adds devices from the map that look like a camera or a recorder, by name, type, maker or an open RTSP port. It does not know the address of the picture. To see one, delete the camera and add it again with the address.
- The Z9 server fetches the picture and passes it on, so your browser does not need to reach the camera. The picture is new each time the card is drawn.

## Where it is kept

| What | Where in the data folder |
|---|---|
| Family members and webhook addresses | `v49PresenceMembers` in `settings.json` |
| Minutes of today, arrivals and departures (newest 120) | `v49_presence_log.json` |
| Cameras, with the passwords in their addresses | `v46_cameras.json` |

The Wi-Fi card saves nothing.

## Who can use it

- Everyone who sees *Stats* sees the three cards, **including the camera pictures and who is at home**.
- Only an administrator can add, delete or pause something.

## What is not supported

- **Wi-Fi**
  - The computer's own adapter is read on Windows and on Linux with NetworkManager (`nmcli`), not on macOS. On Windows this works only when Windows is in English or Finnish.
  - 6 GHz networks are listed, but without bars or advice.
  - The width of a channel is not taken into account.
- **Presence**: a phone that sleeps can drop off the Wi-Fi and look as if it left. A member can't be edited: delete it and add it again.
- **Cameras**: no live video, no recording and no search by ONVIF. A picture must arrive within 5 seconds. The certificate of the camera is not checked.

## Program files

- `modules/iot/z9_wifi_radar.py`: The Wi-Fi channel radar: networks heard by the server and the routers, and how busy each channel is
- `modules/iot/z9_presence.py`: Who is at home, told by the devices they carry
- `modules/map/z9_cameras.py`: Cameras: their list, and a still picture fetched through the server
