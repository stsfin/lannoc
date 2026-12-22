"""Mesh peers (WireGuard, Tailscale) noted down by hand, and map devices with a Tailscale address."""
from __future__ import annotations

import ipaddress
import secrets
from pathlib import Path
from typing import Any

from lannoc_common import now_iso as utc_now_iso, read_json as load_json_file, write_json as atomic_write_json
from lannoc_idle_resources import _read_data_json


def _mesh_path(data_dir: Path) -> Path:
    return data_dir / "mesh_overlay.json"


def get_mesh_overlay(data_dir: Path) -> dict[str, Any]:
    store = load_json_file(_mesh_path(data_dir), {"peers": []})
    manual_peers = [p for p in (store.get("peers", []) if isinstance(store, dict) else []) if isinstance(p, dict)]
    data = _read_data_json(data_dir)
    nodes = data.get("nodes") if isinstance(data.get("nodes"), list) else []
    discovered = []
    ts_net = ipaddress.ip_network("100.64.0.0/10")
    for n in nodes:
        if not isinstance(n, dict):
            continue
        ip_str = str(n.get("ip") or "").strip()
        meta = n.get("meta") if isinstance(n.get("meta"), dict) else {}
        is_ts = False
        try:
            if ip_str and ipaddress.ip_address(ip_str) in ts_net:
                is_ts = True
        except ValueError:
            pass
        if is_ts or meta.get("tailscale_ip") or meta.get("wireguard_pubkey"):
            discovered.append({
                "id": f"auto_{n.get('id')}",
                "node_id": str(n.get("id") or ""),
                "label": str(n.get("label") or n.get("name") or ip_str),
                "mesh_type": "tailscale" if (is_ts or meta.get("tailscale_ip")) else "wireguard",
                "mesh_ip": str(meta.get("tailscale_ip") or meta.get("wireguard_ip") or ip_str),
                "endpoint": str(meta.get("wireguard_endpoint") or ""),
                "status": str(n.get("status") or "online"),
                "auto": True,
            })
    all_peers = manual_peers + discovered
    tunnels = []
    if len(all_peers) >= 2:
        hub = all_peers[0]
        for p in all_peers[1:]:
            tunnels.append({
                "from": hub.get("node_id") or hub.get("id"),
                "to": p.get("node_id") or p.get("id"),
                "mesh_type": p.get("mesh_type", "wireguard"),
                "encrypted": True,
            })
    return {"ok": True, "peers": all_peers, "tunnels": tunnels, "peer_count": len(all_peers)}


def save_mesh_peer(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Invalid peer payload"}
    label = str(payload.get("label") or "").strip()
    mesh_ip = str(payload.get("mesh_ip") or "").strip()
    if not label or not mesh_ip:
        return {"ok": False, "error": "label and mesh_ip are required"}
    store = load_json_file(_mesh_path(data_dir), {"peers": []})
    peers = [p for p in (store.get("peers", []) if isinstance(store, dict) else []) if isinstance(p, dict)]
    pid = str(payload.get("id") or "").strip() or f"mesh_{secrets.token_hex(4)}"
    peer = {
        "id": pid,
        "node_id": str(payload.get("node_id") or "").strip(),
        "label": label,
        "mesh_type": "tailscale" if str(payload.get("mesh_type") or "").lower() == "tailscale" else "wireguard",
        "mesh_ip": mesh_ip,
        "endpoint": str(payload.get("endpoint") or "").strip(),
        "public_key": str(payload.get("public_key") or "").strip(),
        "status": "online",
        "updated_at": utc_now_iso(),
    }
    peers = [p for p in peers if p.get("id") != pid]
    peers.append(peer)
    atomic_write_json(_mesh_path(data_dir), {"peers": peers})
    return {"ok": True, "peer": peer}


def delete_mesh_peer(data_dir: Path, peer_id: str) -> dict[str, Any]:
    store = load_json_file(_mesh_path(data_dir), {"peers": []})
    peers = [p for p in (store.get("peers", []) if isinstance(store, dict) else []) if isinstance(p, dict) and p.get("id") != peer_id]
    atomic_write_json(_mesh_path(data_dir), {"peers": peers})
    return {"ok": True, "deleted": peer_id}


def _route_overlay(req: Any) -> None:
    req.send(200, get_mesh_overlay(req.data_dir))


def _route_save(req: Any) -> None:
    req.send_result(save_mesh_peer(req.data_dir, req.body()))


def _route_delete(req: Any) -> None:
    req.send_result(delete_mesh_peer(req.data_dir, str(req.body().get("id") or "")))


ROUTES = [
    ("GET",  "/api/v63/mesh/overlay",     _route_overlay, None),
    ("POST", "/api/v63/mesh/peer/save",   _route_save,    None),
    ("POST", "/api/v63/mesh/peer/delete", _route_delete,  None),
]
