# Remote edge ring

The computers and sites that reach your network through a VPN, drawn as a ring around the map.

## Where in the UI

- *Settings → Hardware → Zero-Trust Remote Edge Ring*
- *Map* → *Remote Edge* at the bottom left

## What it does

The ring collects VPN peers from three places:

- the VPN connections Z9 already reads, at most every 2 minutes
- peers you type in the card: name, provider (WireGuard, Tailscale, Cloudflare WARP or ZeroTier) and VPN address, up to 50
- devices on the map whose name, maker, notes or category mention one of these VPNs

It shows itself as soon as there is a peer. Untick it in the card to hide it.

| Colour | Meaning |
|---|---|
| Green | reachable |
| Red | not reachable |
| Grey | not measured |

Where Z9 knows them, it shows the time since the last handshake and the latency. The ring draws up to 12 peers, and the list shows up to 50.

## Where it is kept

`v53_remote_edge.json` in the data folder.

## What is not supported

It only shows. Z9 doesn't change anything in the VPN, and it can't connect or disconnect a peer here.

## Program files

- `modules/integrations/z9_remote_edge.py`: The remote edge ring: peers typed by hand, VPN devices found on the map, and the peers of the VPN mesh set up in Settings
- `modules/integrations/z9_vpn_peers.py`: One lookup of VPN peers for every card
