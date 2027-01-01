# VPN overlay & VPN mesh

Two cards show VPN peers, and the map can add them as devices. They share **one Tailscale API key** and **one peer lookup** (`modules/integrations/z9_vpn_peers.py`), so they agree on which peers are online.

## Where

- **Stats → WireGuard & Tailscale VPN Overlay**: WireGuard peers from this server's `wg` command, and Tailscale peers, with an optional Tailscale API key and tailnet.
- **Settings → Hardware → Tailscale / Headscale / NetBird VPN Mesh** (with the **VPN Mesh Peers** card on Stats): peers from the Tailscale, Headscale or NetBird API, including exit nodes and key expiry.

## Where peers come from

| Card | WireGuard | Tailscale |
|---|---|---|
| VPN Overlay | `wg show all dump` on the server, if `wg` is installed | The Tailscale API when a key is set, otherwise `tailscale status --json` on the server |
| VPN Mesh | — | The Tailscale API (or the Headscale / NetBird API) |
| Map VPN sync and VPN inventory | `wg show all dump` on the server | `tailscale status --json` on the server, when there are no WireGuard peers |

## When a peer counts as online

| Source | Online when |
|---|---|
| WireGuard | Its latest handshake was less than 210 seconds ago. A peer that never made a handshake is offline. |
| Tailscale API | Tailscale says it is connected to its control server (`connectedToControl`). |
| Tailscale on the server (`tailscale status`) | Tailscale's own `Online` flag. |
| Headscale | Headscale's `online` flag. |
| NetBird | NetBird's `connected` flag. |
| IPsec (MikroTik RouterOS / OPNsense) | Active peers from RouterOS `/rest/ip/ipsec/active-peers` (`state == established`) or OPNsense `/api/ipsec/sessions/search_phase1` (`connected == true`), drawn in amber on the VPN mesh map layer. |

Before this was one lookup, the overlay card counted a Tailscale peer as online when it was seen in the last 5 minutes, and the map's VPN sync marked every WireGuard peer online.

## The shared key

- The key and tailnet are kept in `settings.json` under `vpnMesh` (`apiToken`, `tailnet`, `provider`).
- Saving a key on either card updates it for both. Saving the overlay card without a key keeps the stored one. Saving a key on the overlay card turns VPN Mesh on, unless it was switched off before.
- The key is never sent back to the browser; the cards only see whether one is set.
- **When VPN Mesh is set up for Headscale or NetBird**, there is no Tailscale key slot. The overlay card then keeps its own Tailscale key under `vpnOverlay` in `settings.json`, as before.

## Upgrading

Older versions kept the overlay card's key separately under `vpnOverlay`. On the first start after the upgrade it is moved into `vpnMesh`:

- If VPN Mesh had no key, the overlay key and tailnet are used, and VPN Mesh is set to Tailscale.
- If VPN Mesh already had a Tailscale key, that one is kept and the old overlay key is dropped.
- If VPN Mesh is set up for Headscale or NetBird, nothing moves.

## API

- `GET /api/v25/vpn`, `POST /api/v25/vpn/config` (`tailscaleTailnet`, `tailscaleApiKey`; admin).
- `POST /api/vpn-peers`: the peers on this server (WireGuard, else Tailscale), for the map's VPN sync. `GET /api/vpn-inventory` matches them to map devices.
- `GET /api/v35/vpn-mesh`, `GET` / `POST /api/v35/vpn-mesh/config` (`enabled`, `provider`, `baseUrl`, `tailnet`, `apiToken`; admin for `POST`).

## Program files

- `modules/integrations/z9_vpn_peers.py`: One lookup of VPN peers for every card
- `modules/integrations/z9_vpn_mesh.py`: Settings of the VPN mesh and of the VPN overlay card, which share one Tailscale key
- `modules/integrations/z9_mesh_overlay.py`: A list of VPN peers that you write down yourself
- `modules/integrations/z9_ipsec_tunnels.py`: The state of IPsec tunnels, from MikroTik and OPNsense
