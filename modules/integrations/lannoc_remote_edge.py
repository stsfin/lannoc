"""The remote edge ring (/api/v53/remote-edge*): peers typed by hand, VPN devices found on the map, and the peers of the VPN mesh set up in Settings."""
from __future__ import annotations

import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from lannoc_common import node_ips, now_iso as _now_iso, read_json as _read_json, to_float, write_json as _write_json


def _remote_edge_file(data_dir: Path) -> Path:
    return data_dir / "v53_remote_edge.json"


_MESH_KEEP_SEC = 120
_mesh_cache: Dict[str, Any] = {"at": 0.0, "for": None, "peers": []}


def _mesh_peers(saved: Dict[str, Any]) -> List[Dict[str, Any]]:
    """The devices of the VPN mesh set up in Settings, asked at most every two minutes."""
    cfg = saved.get("vpnMesh")
    if _mesh_cache["for"] != cfg or time.monotonic() - _mesh_cache["at"] > _MESH_KEEP_SEC:
        from lannoc_vpn_peers import fetch_vpn_mesh_peers
        try:
            peers = fetch_vpn_mesh_peers(saved).get("peers") or []
        except Exception:
            peers = []  # the VPN Mesh card shows why
        _mesh_cache.update({"at": time.monotonic(), "for": cfg, "peers": peers})
    return _mesh_cache["peers"]


def get_remote_edge_peers(data_dir: Path, saved: Optional[Dict[str, Any]] = None, topology: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """online, latencyMs and handshakeSec are None when nothing has measured them."""
    raw = _read_json(_remote_edge_file(data_dir), {})
    raw = raw if isinstance(raw, dict) else {}
    s = saved if isinstance(saved, dict) else {}
    vpn_cfg = s.get("vpnMesh") if isinstance(s.get("vpnMesh"), dict) else {}
    cf_cfg = s.get("cloudflare") if isinstance(s.get("cloudflare"), dict) else {}
    vpn_enabled = bool(vpn_cfg.get("enabled") and vpn_cfg.get("apiToken"))
    cf_enabled = bool(cf_cfg.get("enabled") and cf_cfg.get("apiToken"))
    nodes = [n for n in (topology or {}).get("nodes") or [] if isinstance(n, dict)]
    by_ip = {ip: n for n in nodes for ip in node_ips(n)}

    def on_map(node: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        m = (node or {}).get("metrics") or {}
        online = (node or {}).get("online")
        return {"online": online if isinstance(online, bool) else None, "handshakeSec": to_float(m.get("handshakeSec")),
                "latencyMs": to_float(m.get("latencyMs")) or to_float((node or {}).get("latencyMs"))}

    found: List[Dict[str, Any]] = [
        {"id": f"mesh-{p.get('id')}", "name": str(p.get("name") or p.get("ip"))[:64], "provider": str(p.get("kind") or vpn_cfg.get("provider") or ""),
         "tunnelIp": str(p.get("ip") or ""), "online": bool(p.get("online")), "latencyMs": None, "handshakeSec": None, "auto": True}
        for p in (_mesh_peers(s) if vpn_enabled else [])]
    for p in raw.get("peers") or []:
        seen = on_map(by_ip.get(str(p.get("tunnelIp") or "")))
        found.append({**p, "online": seen["online"], "handshakeSec": seen["handshakeSec"], "latencyMs": seen["latencyMs"]})
    for n in nodes:
        txt = f"{n.get('label', '')} {n.get('vendor', '')} {n.get('notes', '')} {n.get('category', '')}".lower()
        prov = "wireguard" if "wireguard" in txt or "wg0" in txt else "tailscale" if "tailscale" in txt else \
            "warp" if "cloudflare" in txt and ("warp" in txt or "tunnel" in txt) else "zerotier" if "zerotier" in txt else ""
        if prov:
            found.append({"id": f"auto-{n.get('id')}", "name": str(n.get("label") or n.get("id") or "")[:64], "provider": prov,
                          "tunnelIp": next(iter(node_ips(n)), ""), **on_map(n), "auto": True})
    peers: Dict[str, Dict[str, Any]] = {}
    for p in found:  # the first source that knows an address wins: the mesh, then typed by hand, then the map
        key = str(p.get("tunnelIp") or p.get("name") or "").lower()
        if key:
            peers.setdefault(key, p)
    chosen = raw.get("enabled")  # None: never switched here, so it shows as soon as there is something to show
    return {
        "ok": True,
        "enabled": bool(chosen),
        "active": bool(chosen) if chosen is not None else bool(vpn_enabled or cf_enabled or peers),
        "integrations": {"vpnMesh": vpn_enabled, "cloudflare": cf_enabled},
        "peers": list(peers.values())[:50],
        "onlineCount": sum(p.get("online") is True for p in peers.values()),
        "totalCount": len(peers),
    }


def save_remote_edge_peer(data_dir: Path, body: Dict[str, Any]) -> Dict[str, Any]:
    raw = _read_json(_remote_edge_file(data_dir), {})
    raw = raw if isinstance(raw, dict) else {}
    name, address = str(body.get("name") or "").strip()[:64], str(body.get("tunnelIp") or "").strip()[:64]
    if "enabled" in body and not name:
        raw["enabled"] = bool(body.get("enabled"))
    elif not name or not address:
        return {"ok": False, "error": "Enter the peer's name and its VPN address.", "error_key": "reErrFields"}
    else:
        prov = str(body.get("provider") or "").strip().lower()
        item = {"id": str(body.get("id") or f"re-{uuid.uuid4().hex[:12]}").strip(), "name": name, "tunnelIp": address,
                "provider": prov if prov in ("wireguard", "tailscale", "warp", "zerotier") else "wireguard",
                "auto": False, "updatedAt": _now_iso()}
        raw["peers"] = [*(p for p in raw.get("peers") or [] if p.get("id") != item["id"]), item][-50:]
        raw["enabled"] = True
    _write_json(_remote_edge_file(data_dir), raw)
    return get_remote_edge_peers(data_dir)


def delete_remote_edge_peer(data_dir: Path, peer_id: str) -> Dict[str, Any]:
    raw = _read_json(_remote_edge_file(data_dir), {})
    raw["peers"] = [p for p in (raw.get("peers") or []) if p.get("id") != peer_id]
    _write_json(_remote_edge_file(data_dir), raw)
    return get_remote_edge_peers(data_dir)


def route_v53_remote_edge_get(req: Any) -> None:
    req.send(200, get_remote_edge_peers(req.data_dir, saved=req.settings(), topology=req.topology()))


def route_v53_remote_edge_save(req: Any) -> None:
    req.send_result(save_remote_edge_peer(req.data_dir, req.body()))


def route_v53_remote_edge_delete(req: Any) -> None:
    req.send(200, delete_remote_edge_peer(req.data_dir, str(req.body().get("id") or "")))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET", "/api/v53/remote-edge", route_v53_remote_edge_get, None),
    ("POST", "/api/v53/remote-edge", route_v53_remote_edge_save, None),
    ("POST", "/api/v53/remote-edge/delete", route_v53_remote_edge_delete, None),
]
