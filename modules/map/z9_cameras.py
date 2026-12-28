"""Cameras (/api/v46/cameras*): their list, and a still picture fetched through the server."""
from __future__ import annotations

import ssl
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any, Dict, Optional

from z9_common import first_node_ip, kept_url, load_nodes, node_ips, read_json as _read_json, url_without_secrets, write_json as _write_json, url_host


def _cam_file(data_dir: Path) -> Path:
    return data_dir / "v46_cameras.json"


def list_cameras(data_dir: Path, topology_path: Path) -> Dict[str, Any]:
    cams = _read_json(_cam_file(data_dir), [])
    if not isinstance(cams, list):
        cams = []
    nodes = load_nodes(topology_path)
    by_ip = {ip: n for n in nodes for ip in node_ips(n)}
    enriched = []
    for c in cams:
        item = {**c, "snapshotUrl": url_without_secrets(c.get("snapshotUrl")), "rtspUrl": url_without_secrets(c.get("rtspUrl"))}
        nd = by_ip.get(str(item.get("ip") or ""))
        if nd:
            item["online"] = nd.get("online", True)
            item["nodeId"] = nd.get("id", "")
        enriched.append(item)
    return {"ok": True, "cameras": enriched}


def save_camera(data_dir: Path, payload: Dict[str, Any]) -> Dict[str, Any]:
    name = str(payload.get("name") or "").strip()
    if not name:
        return {"ok": False, "error_key": "errEnterName", "error": "Enter a name."}
    cams = _read_json(_cam_file(data_dir), [])
    if not isinstance(cams, list):
        cams = []
    cid = str(payload.get("id") or "").strip() or f"cam-{uuid.uuid4().hex[:8]}"
    prev = next((c for c in cams if c.get("id") == cid), {})
    entry = {
        "id": cid,
        "name": name[:60],
        "ip": str(payload.get("ip") or "").strip(),
        "rtspUrl": kept_url(payload.get("rtspUrl"), prev.get("rtspUrl"))[:400],
        "snapshotUrl": kept_url(payload.get("snapshotUrl"), prev.get("snapshotUrl"))[:400],
        "nvr": str(payload.get("nvr") or "").strip()[:60],
    }
    cams = [c for c in cams if c.get("id") != cid]
    cams.append(entry)
    _write_json(_cam_file(data_dir), cams)
    return {"ok": True, "camera": {**entry, "rtspUrl": url_without_secrets(entry["rtspUrl"]), "snapshotUrl": url_without_secrets(entry["snapshotUrl"])}}


def delete_camera(data_dir: Path, cam_id: str) -> Dict[str, Any]:
    cams = _read_json(_cam_file(data_dir), [])
    cams = [c for c in (cams if isinstance(cams, list) else []) if c.get("id") != cam_id]
    _write_json(_cam_file(data_dir), cams)
    return {"ok": True}


def auto_discover_cameras(data_dir: Path, topology_path: Path) -> Dict[str, Any]:
    nodes = load_nodes(topology_path)
    cams = _read_json(_cam_file(data_dir), [])
    if not isinstance(cams, list):
        cams = []
    seen_ips = {str(c.get("ip") or "") for c in cams}
    added = 0
    for n in nodes:
        ip = first_node_ip(n)
        if not ip or seen_ips.intersection(node_ips(n)):
            continue
        hay = f"{n.get('label', '')} {n.get('category', '')} {n.get('vendor', '')}".lower()
        ports = {int(s.get("port")) for s in (n.get("services") or []) if str(s.get("port") or "").isdigit()}
        if 554 in ports or 8554 in ports or any(k in hay for k in ("camera", "reolink", "hikvision", "dahua", "frigate", "nvr", "unifi protect", "tapo")):
            cams.append({
                "id": f"cam-{uuid.uuid4().hex[:8]}",
                "name": n.get("label") or n.get("name") or ip,
                "ip": ip,
                "rtspUrl": f"rtsp://{url_host(ip)}:554/",
                "snapshotUrl": "",
                "nvr": "Auto-Discovered",
            })
            seen_ips.add(ip)
            added += 1
    _write_json(_cam_file(data_dir), cams)
    res = list_cameras(data_dir, topology_path)
    res["added"] = added
    return res


# What may be shown from this server's address. SVG and HTML could run as a page of Z9.
_SNAPSHOT_TYPES = ("image/jpeg", "image/jpg", "image/png", "image/webp", "image/gif", "image/bmp", "image/avif")


def fetch_camera_snapshot(data_dir: Path, cam_id: str) -> tuple[Optional[bytes], str]:
    """The camera's picture. A user and password in the address are used for Basic and Digest sign-in."""
    cams = _read_json(_cam_file(data_dir), [])
    cam = next((c for c in (cams if isinstance(cams, list) else []) if c.get("id") == cam_id), None)
    url = str((cam or {}).get("snapshotUrl") or "").strip()
    if not url.startswith(("http://", "https://")):
        return None, ""
    try:
        ctx = ssl.create_default_context()  # cameras have self-signed certificates
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        u = urllib.parse.urlsplit(url)
        url = urllib.parse.urlunsplit((u.scheme, u.netloc.rsplit("@", 1)[-1], u.path, u.query, ""))
        pw = urllib.request.HTTPPasswordMgrWithDefaultRealm()
        if u.username:
            pw.add_password(None, url, urllib.parse.unquote(u.username), urllib.parse.unquote(u.password or ""))
        opener = urllib.request.build_opener(urllib.request.HTTPSHandler(context=ctx), urllib.request.HTTPBasicAuthHandler(pw), urllib.request.HTTPDigestAuthHandler(pw))
        with opener.open(urllib.request.Request(url, headers={"User-Agent": "Z9-Camera/1.0"}), timeout=5) as r:
            ctype = str(r.headers.get("Content-Type") or "image/jpeg").split(";")[0].strip().lower()
            if ctype not in _SNAPSHOT_TYPES:
                return None, ""
            return r.read(4 * 1024 * 1024), ctype
    except Exception:
        return None, ""


def route_v46_cameras_list(req: Any) -> None:
    req.send(200, list_cameras(req.data_dir, req.topology_path()))


def route_v46_cameras_snapshot(req: Any) -> None:
    cid = req.query("id", "").strip()
    raw_img, ctype = fetch_camera_snapshot(req.data_dir, cid)
    if not raw_img:
        req.send(404, {"ok": False, "error": "Snapshot unavailable"})
        return
    req.send_bytes(200, ctype, raw_img)


def route_v46_cameras_save(req: Any) -> None:
    req.send(200, save_camera(req.data_dir, req.body()))


def route_v46_cameras_delete(req: Any) -> None:
    req.send(200, delete_camera(req.data_dir, str(req.body().get("id") or "")))


def route_v46_cameras_discover(req: Any) -> None:
    req.body(allow_empty=True)
    req.send(200, auto_discover_cameras(req.data_dir, req.topology_path()))


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("GET", "/api/v46/cameras", route_v46_cameras_list, None),
    ("GET", "/api/v46/cameras/snapshot", route_v46_cameras_snapshot, None),
    ("POST", "/api/v46/cameras", route_v46_cameras_save, None),
    ("POST", "/api/v46/cameras/delete", route_v46_cameras_delete, None),
    ("POST", "/api/v46/cameras/discover", route_v46_cameras_discover, None),
]
