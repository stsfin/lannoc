"""Z9 Control Center — VPN peers: one lookup for every VPN card.

Used by the WireGuard & Tailscale VPN Overlay card (Stats), the VPN Mesh card (Tailscale / Headscale /
NetBird, Settings) and the map's VPN sync and VPN inventory. Each card used to find peers its own way and
"online" meant something different in each. Now one rule per source:

- WireGuard (`wg show all dump`): a handshake in the last 210 seconds.
- Tailscale API: connected to Tailscale's control server (`connectedToControl`).
- Tailscale CLI (`tailscale status --json`): Tailscale's own `Online` flag.
- Headscale: its `online` flag. NetBird: its `connected` flag.
"""
from __future__ import annotations

import json
import subprocess
import time
import urllib.parse
import urllib.request
from typing import Any

from lannoc_common import node_ips, node_macs

WG_ONLINE_SEC = 210


# ── WireGuard ────────────────────────────────────────────────────────────────

def parse_wg_dump(raw: str, now: float | None = None) -> list[dict[str, Any]]:
    """Peers from `wg show all dump` (interface lines have fewer fields and are skipped)."""
    ref = int(now if now is not None else time.time())
    peers: list[dict[str, Any]] = []
    for line in str(raw or "").splitlines():
        parts = line.strip().split("\t")
        # interface, public key, preshared key, endpoint, allowed IPs, latest handshake, rx, tx, keepalive
        if len(parts) < 9:
            continue
        iface, pub, _psk, endpoint, allowed_ips, hs_raw, rx_raw, tx_raw, keepalive = parts[:9]
        hs = int(hs_raw) if hs_raw.isdigit() else 0
        age = (ref - hs) if hs > 0 else None
        peers.append({
            "id": f"wg-{pub[:8]}",
            "kind": "wireguard",
            "interface": iface,
            "name": f"{iface}:{pub[:8]}",
            "publicKey": pub[:12] + "…",
            "endpoint": "" if endpoint == "(none)" else endpoint,
            "allowedIps": allowed_ips,
            "lastHandshake": hs,
            "handshakeAgeSec": age,
            "online": age is not None and age < WG_ONLINE_SEC,
            "rxBytes": int(rx_raw) if rx_raw.isdigit() else 0,
            "txBytes": int(tx_raw) if tx_raw.isdigit() else 0,
            "keepalive": keepalive,
        })
    return peers


def _summary(source: str, peers: list[dict[str, Any]]) -> dict[str, Any]:
    return {"ok": True, "source": source, "peers": peers, "online": sum(1 for p in peers if p.get("online")), "total": len(peers)}


def _failed(error: str) -> dict[str, Any]:
    return {"ok": False, "peers": [], "online": 0, "total": 0, "error": error}


def discover_wireguard_peers() -> dict[str, Any]:
    try:
        proc = subprocess.run(["wg", "show", "all", "dump"], capture_output=True, text=True, timeout=3, check=False)
    except FileNotFoundError:
        return _failed("wg CLI not installed")
    except Exception as exc:
        return _failed(str(exc))
    if proc.returncode == 0 and proc.stdout.strip():
        return _summary("wg-cli", parse_wg_dump(proc.stdout))
    return _failed((proc.stderr or "No WireGuard interfaces").strip())


# ── Tailscale ────────────────────────────────────────────────────────────────

def tailscale_api_peer(d: dict[str, Any]) -> dict[str, Any]:
    addrs = d.get("addresses") or []
    return {
        "id": str(d.get("id") or d.get("nodeId") or ""),
        "kind": "tailscale",
        "name": str(d.get("hostname") or d.get("name") or "tailscale-node"),
        "ip": str(addrs[0]) if addrs else "",
        "os": str(d.get("os") or ""),
        "online": bool(d.get("connectedToControl", False)),
        "lastSeen": str(d.get("lastSeen") or "")[:19],
        "clientVersion": str(d.get("clientVersion") or ""),
        "endpoint": "",
        "rxBytes": 0,
        "txBytes": 0,
        "exitNode": bool(d.get("isExitNode") or d.get("advertisedRoutes")),
        "expires": str(d.get("expires") or "")[:10],
    }


def tailscale_cli_peer(key: str, p: dict[str, Any]) -> dict[str, Any]:
    ips = p.get("TailscaleIPs") or []
    return {
        "id": f"ts-{str(key)[:8]}",
        "kind": "tailscale",
        "name": str(p.get("HostName") or p.get("DNSName") or key or "peer").rstrip(".")[:40],
        "ip": str(ips[0]) if ips else "",
        "os": str(p.get("OS") or ""),
        "online": bool(p.get("Online", False)),
        "lastSeen": str(p.get("LastSeen") or "")[:19],
        "endpoint": str(p.get("CurAddr") or p.get("Relay") or ""),
        "rxBytes": int(p.get("RxBytes") or 0),
        "txBytes": int(p.get("TxBytes") or 0),
    }


def _tailscale_api(api_key: str, tailnet: str) -> list[dict[str, Any]]:
    from lannoc_sso_totp import _http_json
    tn = urllib.parse.quote(str(tailnet or "-").strip() or "-")
    data = _http_json(f"https://api.tailscale.com/api/v2/tailnet/{tn}/devices",
                      headers={"Authorization": f"Bearer {api_key}", "Accept": "application/json"})
    return [tailscale_api_peer(d) for d in (data.get("devices") or []) if isinstance(d, dict)]


def discover_tailscale_cli_peers() -> dict[str, Any]:
    try:
        proc = subprocess.run(["tailscale", "status", "--json"], capture_output=True, text=True, timeout=4, check=False)
    except FileNotFoundError:
        return _failed("tailscale CLI not installed")
    except Exception as exc:
        return _failed(str(exc))
    if proc.returncode != 0 or not proc.stdout.strip():
        return _failed((proc.stderr or "Tailscale not running").strip())
    try:
        raw = json.loads(proc.stdout)
    except ValueError as exc:
        return _failed(f"tailscale status: {exc}")
    peer_map = raw.get("Peer") if isinstance(raw.get("Peer"), dict) else {}
    return _summary("tailscale-cli", [tailscale_cli_peer(k, p) for k, p in peer_map.items() if isinstance(p, dict)])


def discover_tailscale_peers(cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    """Tailscale API when a key is set, else the local `tailscale` CLI."""
    cfg = cfg or {}
    api_key = str(cfg.get("tailscaleApiKey") or "").strip()
    if api_key:
        try:
            return _summary("tailscale-api", _tailscale_api(api_key, str(cfg.get("tailscaleTailnet") or "-")))
        except Exception as exc:
            return _failed(f"Tailscale API: {exc}")
    return discover_tailscale_cli_peers()


# ── The three views ──────────────────────────────────────────────────────────

def get_vpn_overlay(settings: dict[str, Any]) -> dict[str, Any]:
    """WireGuard & Tailscale VPN Overlay card (Stats)."""
    from lannoc_mesh_actions import vpn_overlay_tailscale_config  # one Tailscale key, shared with VPN Mesh
    vpn_cfg = vpn_overlay_tailscale_config(settings)
    wg = discover_wireguard_peers()
    ts = discover_tailscale_peers(vpn_cfg)
    return {
        "ok": True,
        "wireguard": wg,
        "tailscale": ts,
        "totalPeers": (wg.get("total") or 0) + (ts.get("total") or 0),
        "onlinePeers": (wg.get("online") or 0) + (ts.get("online") or 0),
        "config": {
            "tailscaleTailnet": str(vpn_cfg.get("tailscaleTailnet") or ""),
            "hasTailscaleKey": bool(str(vpn_cfg.get("tailscaleApiKey") or "").strip()),
        },
    }


def fetch_vpn_mesh_peers(saved: dict[str, Any]) -> dict[str, Any]:
    """VPN Mesh card: Tailscale, Headscale or NetBird through their APIs."""
    from lannoc_cloud_hybrid import _ssl_ctx
    from lannoc_sso_totp import _http_json
    v = (saved or {}).get("vpnMesh") or {}
    if not v.get("enabled"):
        return {"enabled": False, "configured": False}
    tok = str(v.get("apiToken") or "").strip()
    prov = str(v.get("provider") or "tailscale").lower()
    if not tok:
        return {"enabled": True, "configured": False, "error": "VPN Mesh API token is required"}

    peers: list[dict[str, Any]] = []
    if prov == "tailscale":
        peers = _tailscale_api(tok, str(v.get("tailnet") or "-"))
    elif prov == "headscale":
        base = str(v.get("baseUrl") or "").rstrip("/")
        if not base:
            raise ValueError("Headscale Base URL is required")
        data = _http_json(f"{base}/api/v1/node", headers={"Authorization": f"Bearer {tok}", "Accept": "application/json"}, verify_ssl=False)
        for d in (data.get("nodes") or data.get("machines") or []):
            ips = d.get("ipAddresses") or []
            peers.append({"id": str(d.get("id") or ""), "kind": "headscale", "name": str(d.get("givenName") or d.get("name") or ""),
                          "ip": str(ips[0]) if ips else "", "os": "", "online": bool(d.get("online", False)), "exitNode": False,
                          "expires": str(d.get("expiry") or "")[:10], "lastSeen": str(d.get("lastSeen") or "")[:19]})
    elif prov == "netbird":
        base = (str(v.get("baseUrl") or "").rstrip("/")) or "https://api.netbird.io"
        req = urllib.request.Request(f"{base}/api/peers", headers={"Authorization": f"Token {tok}", "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=10.0, context=_ssl_ctx(False)) as resp:
            arr = json.loads(resp.read().decode("utf-8", errors="replace"))
        for d in (arr if isinstance(arr, list) else []):
            peers.append({"id": str(d.get("id") or ""), "kind": "netbird", "name": str(d.get("name") or d.get("hostname") or ""),
                          "ip": str(d.get("ip") or ""), "os": str(d.get("os") or ""), "online": bool(d.get("connected", False)),
                          "exitNode": False, "expires": "", "lastSeen": str(d.get("last_seen") or "")[:19]})

    return {
        "ok": True,
        "enabled": True,
        "configured": True,
        "provider": prov,
        "peers": peers[:80],
        "onlineCount": sum(1 for p in peers if p["online"]),
        "total": len(peers),
        "fetchedAt": int(time.time()),
    }


def fetch_vpn_peers() -> dict[str, Any]:
    """The map's VPN sync and the VPN inventory: local WireGuard peers, else local Tailscale peers.
    WireGuard peers used to be marked online whether or not they had a handshake."""
    wg = discover_wireguard_peers()
    if wg.get("ok") and wg.get("peers"):
        # map nodes keep the name they were created with
        peers = [{**p, "name": f"WG {p['interface']} ({p['publicKey'][:6]}…)",
                  "ip": str(p.get("allowedIps") or "").split(",")[0].split("/")[0].strip()} for p in wg["peers"]]
        return {"ok": True, "source": "wireguard", "peers": peers}
    ts = discover_tailscale_cli_peers()
    if ts.get("ok") and ts.get("peers"):
        return {"ok": True, "source": "tailscale", "peers": ts["peers"]}
    return {"ok": True, "source": "none", "peers": []}


# ── HTTP routes (served through modules/core/lannoc_router.py) ──────────────

def _route_overlay(req: Any) -> None:
    req.send(200, get_vpn_overlay(req.settings()))


def _route_mesh(req: Any) -> None:
    try:
        req.send(200, fetch_vpn_mesh_peers(req.settings()))
    except Exception as exc:
        req.send(200, {"ok": False, "enabled": True, "configured": True, "error": str(exc)})


def _route_local_peers(req: Any) -> None:
    req.send(200, fetch_vpn_peers())


_KINDS = {"wireguard": "WireGuard", "tailscale": "Tailscale", "headscale": "Headscale", "netbird": "NetBird", "zerotier": "ZeroTier"}


def _route_vpn_inventory(req: Any) -> None:
    """The VPN peers of this server matched to map devices, and the site-to-site tunnels drawn on the map."""
    topo = req.topology()
    nodes = [n for n in (topo.get("nodes") or []) if isinstance(n, dict)]
    by_id = {n.get("id"): n for n in nodes if n.get("id")}
    by_ip = {ip: n for n in nodes for ip in node_ips(n)}
    inv: list[dict[str, Any]] = []
    for p in (fetch_vpn_peers().get("peers") or []):
        if not isinstance(p, dict):
            continue
        tip = str(p.get("ip") or p.get("tunnelIp") or "").strip()
        matched = by_ip.get(tip) or {}
        inv.append({
            "type": str(p.get("type") or _KINDS.get(str(p.get("kind") or "").lower()) or p.get("kind") or "WireGuard"),
            "name": str(p.get("name") or p.get("id") or tip or "Peer"),
            "tunnelIp": tip,
            "endpoint": str(p.get("endpoint") or ""),
            "mac": next(iter(node_macs(matched)), ""),
            "connectedTo": "",  # the VPN of this server; no device on the map is known to be its other end
            "site": str(matched.get("site") or ""),
            "online": bool(p.get("online", True)),
            "source": "vpn-peers",
        })
    for l in (topo.get("links") or []):
        if not isinstance(l, dict) or l.get("type") != "s2s-vpn":
            continue
        a, b = by_id.get(l.get("from")) or {}, by_id.get(l.get("to")) or {}
        inv.append({
            "type": "Site-to-Site VPN",
            "name": f"{a.get('label', l.get('from'))} ↔ {b.get('label', l.get('to'))}",
            "tunnelIp": next(iter(node_ips(b)), ""),
            "endpoint": str(l.get("label") or "Tunnel"),
            "mac": next(iter(node_macs(b)), ""),
            "connectedTo": str(a.get("label") or ""),
            "site": str(b.get("site") or a.get("site") or ""),
            "online": a.get("online") is not False and b.get("online") is not False,
            "source": "topology",
        })
    req.send(200, {"ok": True, "items": inv})


ROUTES = [
    ("GET", "/api/v25/vpn", _route_overlay, None),
    ("GET", "/api/v35/vpn-mesh", _route_mesh, None),
    ("POST", "/api/vpn-peers", _route_local_peers, None),
    ("GET", "/api/vpn-inventory", _route_vpn_inventory, None),
]
