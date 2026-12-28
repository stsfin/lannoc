"""Quick actions (/api/v37/quick-action): start, stop and restart a Docker container, or a VM or container on Proxmox."""
from __future__ import annotations

import http.client
import json
import socket
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from z9_common import KeyedError, UnixHTTPConnection as _UnixHTTPConnection, url_host
from z9_proxmox import run_proxmox_quick_action


def run_docker_quick_action(
    container_id: str,
    action: str,
    host: str = "",
    port: int = 2375,
    sock_path: str = "/var/run/docker.sock",
) -> dict[str, Any]:
    act = str(action or "").strip().lower()
    if act not in ("start", "stop", "restart"):
        raise ValueError("Action must be start, stop, or restart")
    cid = urllib.parse.quote(str(container_id or "").strip(), safe="")
    if not cid:
        raise KeyedError("qaErrName", "Enter the name or ID of the container.")
    path = f"/containers/{cid}/{act}"
    host = str(host or "").strip()
    if ":" in host:  # typed as host:port, or as Docker writes it: tcp://host:port
        try:
            u = urllib.parse.urlsplit(host if "//" in host else f"//{url_host(host)}")
            host, port = u.hostname or "", u.port or port
        except ValueError:
            raise KeyedError("qaErrHost", "The Docker address is not valid. Use host or host:port.") from None
    if host and host not in ("unix", "local", "localhost-sock"):
        conn: http.client.HTTPConnection = http.client.HTTPConnection(host, int(port or 2375), timeout=15)
    else:
        if not hasattr(socket, "AF_UNIX"):
            raise KeyedError("qaErrNoSocket", "On Windows, enter the Docker address as host:port.")
        conn = _UnixHTTPConnection(sock_path, timeout=15)
    try:
        conn.request("POST", path, headers={"Host": "docker"})
        resp = conn.getresponse()
        body = resp.read().decode("utf-8", errors="replace")
        if resp.status not in (200, 204, 304):
            try:
                body = json.loads(body)["message"]
            except (ValueError, KeyError, TypeError):
                pass
            raise RuntimeError(f"Docker HTTP {resp.status}: {str(body)[:200]}")
        return {"ok": True, "target": "docker", "container": container_id, "action": act, "status": resp.status}
    finally:
        conn.close()


def _route_quick_action(req: Any) -> None:
    body = req.body(allow_empty=False)
    target = str(body.get("target") or "").strip().lower()
    action = str(body.get("action") or "").strip().lower()
    if target == "docker":
        res = run_docker_quick_action(
            str(body.get("container") or ""),
            action,
            host=str(body.get("host") or ""),
            port=int(body.get("port") or 2375),
        )
    elif target == "proxmox":
        res = run_proxmox_quick_action(
            req.settings(),
            str(body.get("node") or ""),
            str(body.get("vmtype") or "qemu"),
            body.get("vmid") or "",
            action,
        )
    else:
        raise ValueError("target must be docker or proxmox")
    req.send(200, res)


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("POST", "/api/v37/quick-action",  _route_quick_action,  None),
]
