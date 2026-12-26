"""A list of mesh peers (WireGuard, Tailscale) that you write down yourself, next to the map devices with a Tailscale address.

"online" and the age of the handshake come from the WireGuard or Tailscale of this server when it knows the address, else
"online" is what the map knows about the device, and None when neither does. The connections this server really has are in lannoc_vpn_peers.py (the WireGuard & Tailscale VPN Overlay card in Stats).
"""
from __future__ import annotations

import ipaddress
import secrets
import threading
from pathlib import Path
from typing import Any

from lannoc_common import node_ips, now_iso, read_json, write_json
from lannoc_msp_fleet_data import map_nodes, node_kind

_LOCK = threading.Lock()
_TAILSCALE = (ipaddress.ip_network("100.64.0.0/10"), ipaddress.ip_network("fd7a:115c:a1e0::/48"))
_MESH_TYPES = ("wireguard", "tailscale", "ipsec", "zerotier")


def _mesh_path(data_dir: Path) -> Path:
    return data_dir / "mesh_overlay.json"


def _load(data_dir: Path) -> list[dict[str, Any]]:
    raw = read_json(_mesh_path(data_dir), {})
    rows = raw.get("peers") if isinstance(raw, dict) else None
    return [p for p in rows if isinstance(p, dict)] if isinstance(rows, list) else []


def _ip(value: Any) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    try:
        return ipaddress.ip_address(str(value or "").strip())
    except ValueError:
        return None


def _online(node: dict[str, Any] | None) -> bool | None:
    return node["online"] if node and isinstance(node.get("online"), bool) else None


def _live_by_ip(live: list[dict[str, Any]] | None) -> dict[Any, dict[str, Any]]:
    """The connections this server really has (lannoc_vpn_peers.py), by the address inside the VPN."""
    out: dict[Any, dict[str, Any]] = {}
    for p in live or []:
        for raw in [p.get("ip"), *str(p.get("allowedIps") or "").split(",")]:
            if ip := _ip(str(raw or "").split("/")[0]):
                out.setdefault(ip, p)
    return out


def get_mesh_overlay(
    data_dir: Path,
    topology: dict[str, Any] | None = None,
    live: list[dict[str, Any]] | None = None,
    ipsec_peers: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """live: the VPN peers of this server; ipsec_peers: live IPsec tunnels from RouterOS / OPNsense."""
    combined_live = list(live or []) + list(ipsec_peers or [])
    real = _live_by_ip(combined_live)
    nodes = map_nodes(topology)
    by_id = {str(n.get("id")): n for n in nodes}
    by_ip = {ip: n for n in nodes for ip in map(_ip, node_ips(n)) if ip is not None}
    gw_node = next((n for n in nodes if node_kind(n) in ("router", "firewall", "gateway")), None)
    gw_id = str(gw_node.get("id") or "") if gw_node else ""

    peers = []
    for p in _load(data_dir):
        nd = by_id.get(str(p.get("node_id") or "")) or by_ip.get(_ip(p.get("mesh_ip")))
        found = real.get(_ip(p.get("mesh_ip"))) or {}
        peers.append({
            **{k: v for k, v in p.items() if k != "status"},
            "auto": False,
            "online": found["online"] if "online" in found else _online(nd),
            "latency_ms": nd.get("pingMs") if nd else None,
            "handshake_age_sec": found.get("handshakeAgeSec"),
        })
    noted = {_ip(p.get("mesh_ip")) for p in peers}
    for n in nodes:
        # An internet line can have an address of the same range: providers share it between their customers (CGNAT).
        addresses = [] if node_kind(n) in ("wan", "modem") else [ip for ip in map(_ip, node_ips(n)) if ip is not None and any(ip in net for net in _TAILSCALE)]
        tail = addresses[0] if addresses and not noted & set(addresses) else None
        if tail:
            noted.add(tail)
            peers.append({
                "id": f"auto_{n.get('id')}",
                "node_id": str(n.get("id") or ""),
                "label": str(n.get("label") or tail),
                "mesh_type": "tailscale",
                "mesh_ip": str(tail),
                "online": real[tail]["online"] if "online" in real.get(tail, {}) else _online(n),
                "latency_ms": n.get("pingMs"),
                "handshake_age_sec": real.get(tail, {}).get("handshakeAgeSec"),
                "auto": True,
            })
    for idx, ip_p in enumerate(ipsec_peers or []):
        rip = _ip(ip_p.get("ip"))
        if rip is None or rip in noted:
            continue
        noted.add(rip)
        src_nd = by_ip.get(_ip(ip_p.get("sourceHost"))) or gw_node
        dst_nd = by_ip.get(rip)
        peers.append({
            "id": f"auto_ipsec_{idx}_{str(rip).replace(':', '_')}",
            "node_id": str((dst_nd or {}).get("id") or ""),
            "peer_node_id": str((src_nd or {}).get("id") or gw_id),
            "label": str(ip_p.get("label") or f"IPsec {rip}"),
            "mesh_type": "ipsec",
            "mesh_ip": str(rip),
            "source": str(ip_p.get("source") or "ipsec"),
            "online": ip_p.get("online"),
            "latency_ms": dst_nd.get("pingMs") if dst_nd else None,
            "handshake_age_sec": ip_p.get("handshakeAgeSec"),
            "auto": True,
        })

    tunnels = []
    for p in peers:
        src = str(p.get("node_id") or "")
        dst = str(p.get("peer_node_id") or gw_id)
        if not src and dst:
            src = dst
        if src and dst and src != dst:
            tunnels.append({
                "id": f"tun_{p.get('id')}",
                "from_node_id": src,
                "to_node_id": dst,
                "label": str(p.get("label") or p.get("mesh_ip") or ""),
                "mesh_type": str(p.get("mesh_type") or "wireguard"),
                "mesh_ip": str(p.get("mesh_ip") or ""),
                "latency_ms": p.get("latency_ms"),
                "handshake_age_sec": p.get("handshake_age_sec"),
                "online": p.get("online"),
            })
    return {"ok": True, "peers": peers, "peer_count": len(peers), "tunnels": tunnels}


def save_mesh_peer(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    label, ip = str(payload.get("label") or "").strip()[:80], _ip(payload.get("mesh_ip"))
    if not label:
        return {"ok": False, "error_key": "v63ErrName", "error": "Enter a name."}
    if ip is None:
        raw = str(payload.get("mesh_ip") or "")[:60]
        return {"ok": False, "error_key": "v63ErrAddress", "error": f"This is not an IP address: {raw}", "error_params": {"ip": raw}}
    pid = str(payload.get("id") or "").strip()
    raw_type = str(payload.get("mesh_type") or "wireguard").strip().lower()
    mtype = raw_type if raw_type in _MESH_TYPES else "wireguard"
    with _LOCK:
        rows = _load(data_dir)
        if pid and not any(p.get("id") == pid for p in rows):
            return {"ok": False, "error_key": "v63ErrGone", "error": "Peer not found"}
        peer = {
            "id": pid or f"mesh_{secrets.token_hex(4)}",
            "node_id": str(payload.get("node_id") or "").strip(),
            "peer_node_id": str(payload.get("peer_node_id") or "").strip(),
            "label": label,
            "mesh_type": mtype,
            "mesh_ip": str(ip),
            "endpoint": str(payload.get("endpoint") or "").strip()[:120],
            "public_key": str(payload.get("public_key") or "").strip()[:64],
            "updated_at": now_iso(),
        }
        write_json(_mesh_path(data_dir), {"peers": [p for p in rows if p.get("id") != pid] + [peer]})
    return {"ok": True, "peer": peer}


def delete_mesh_peer(data_dir: Path, peer_id: str) -> dict[str, Any]:
    with _LOCK:
        rows = _load(data_dir)
        left = [p for p in rows if p.get("id") != peer_id]
        if len(left) == len(rows):
            return {"ok": False, "error_key": "v63ErrGone", "error": "Peer not found"}
        write_json(_mesh_path(data_dir), {"peers": left})
    return {"ok": True, "deleted": peer_id}


def _route_overlay(req: Any) -> None:
    from lannoc_ipsec_tunnels import discover_ipsec_tunnels
    from lannoc_vpn_peers import fetch_vpn_peers
    req.send(200, get_mesh_overlay(req.data_dir, req.topology(), fetch_vpn_peers()["peers"], ipsec_peers=discover_ipsec_tunnels(req.settings())))


def _route_save(req: Any) -> None:
    req.send_result(save_mesh_peer(req.data_dir, req.body()))


def _route_delete(req: Any) -> None:
    req.send_result(delete_mesh_peer(req.data_dir, str(req.body().get("id") or "")))


ROUTES = [
    ("GET",  "/api/v63/mesh/overlay",     _route_overlay, None),
    ("POST", "/api/v63/mesh/peer/save",   _route_save,    None),
    ("POST", "/api/v63/mesh/peer/delete", _route_delete,  None),
]
