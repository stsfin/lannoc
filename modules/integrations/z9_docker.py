"""Docker containers: of the hosts set up on the containers card, and of one device on the map (/api/docker-containers)."""
from __future__ import annotations

import json
import os
import re
import socket
import ssl
import urllib.error
import urllib.request
from typing import Any

from z9_client_sync import refusal
from z9_common import build_base_url as _build_base_url, KeyedError, node_ips, plain_reason as _why, UnixHTTPConnection as _UnixHTTPConnection, validate_ipv4, url_host
from z9_integration_settings import node_of_integration, switched_on
from z9_truenas_apps import truenas_app_containers


def _is_own_ip(ip: str) -> bool:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.bind((ip, 0))  # the system allows this only for an address of its own
        return True
    except OSError:
        return False


def _fetch_single_docker(url: str, timeout: float = 4.0) -> tuple[list[dict[str, Any]], str]:
    """Fetch raw container list from a single Unix socket or HTTP/TCP Docker Engine URL."""
    u = url.strip()
    if u.startswith("unix://") or u.startswith("/"):
        sock_path = u[7:] if u.startswith("unix://") else u
        if not os.path.exists(sock_path):
            return [], f"Docker socket not found: {sock_path}"
        conn = _UnixHTTPConnection(sock_path, timeout=timeout)
        try:
            conn.request("GET", "/containers/json?all=1", headers={"Host": "docker"})
            resp = conn.getresponse()
            body = resp.read().decode("utf-8", errors="replace")
            if resp.status >= 400:
                return [], f"HTTP {resp.status}"
            raw = json.loads(body) if body.strip() else []
            return (raw if isinstance(raw, list) else []), ""
        except Exception as exc:
            return [], _why(exc)
        finally:
            try:
                conn.close()
            except Exception:
                pass
    else:
        norm = u.replace("tcp://", "http://")
        if not norm.startswith(("http://", "https://")):
            norm = f"http://{url_host(norm)}"
        api_url = norm.rstrip("/") + "/containers/json?all=1"
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        req = urllib.request.Request(api_url, headers={"Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ctx if api_url.startswith("https://") else None) as r:
                raw = json.loads(r.read().decode("utf-8", errors="replace"))
                return (raw if isinstance(raw, list) else []), ""
        except urllib.error.HTTPError as exc:
            return [], f"HTTP {exc.code}"
        except Exception as exc:
            return [], _why(exc)


def fetch_docker_containers(docker_url: str = "", timeout: float = 4.0) -> dict[str, Any]:
    """Query one or more Docker Engine APIs via Unix socket (/var/run/docker.sock) or TCP/HTTP URLs."""
    raw_spec = (docker_url or os.environ.get("DOCKER_HOST") or "unix:///var/run/docker.sock").strip()
    endpoints = [p.strip() for p in re.split(r"[,\n;]+", raw_spec) if p.strip()]
    if not endpoints:
        endpoints = ["unix:///var/run/docker.sock"]

    containers: list[dict[str, Any]] = []
    errors: list[str] = []
    any_ok = False
    for ep in endpoints[:12]:
        raw_list, err = _fetch_single_docker(ep, timeout=timeout)
        if err:
            errors.append(f"{ep}: {err}")
            continue
        any_ok = True
        host_lbl = ep.replace("unix://", "").replace("http://", "").replace("https://", "").replace("tcp://", "").split("/")[0] or "local"
        for c in raw_list:
            if not isinstance(c, dict):
                continue
            names = [str(n).lstrip("/") for n in (c.get("Names") or []) if n]
            ports = []
            for p in (c.get("Ports") or []):
                pub = p.get("PublicPort")
                priv = p.get("PrivatePort")
                if pub:
                    ports.append(f"{pub}->{priv}/{p.get('Type', 'tcp')}")
                elif priv:
                    ports.append(f"{priv}/{p.get('Type', 'tcp')}")
            state = str(c.get("State") or "").lower()
            containers.append({
                "id": str(c.get("Id") or "")[:12],
                "name": names[0] if names else str(c.get("Id") or "")[:12],
                "image": str(c.get("Image") or ""),
                "state": state,
                "status": str(c.get("Status") or ""),
                "running": state == "running",
                "ports": ports[:8],
                "host": host_lbl,
                "kind": "docker",
            })

    if not any_ok:
        return {"ok": False, "source": "docker", "error": "; ".join(errors) or "Docker unavailable", "containers": []}
    return {
        "ok": True,
        "source": "docker",
        "total": len(containers),
        "running": sum(1 for c in containers if c["running"]),
        "containers": containers,
        "errors": errors,
    }


def fetch_device_containers(raw_ip: Any = "", cfg: dict[str, Any] | None = None, nodes: Any = None) -> dict[str, Any]:
    """The containers of one device on the map: from its Docker (port 2375), the apps when it is the TrueNAS of Settings, or
    this server's own when it is the one asked about."""
    ip = validate_ipv4(raw_ip) if str(raw_ip or "").strip() else ""
    cfg = cfg if isinstance(cfg, dict) else {}
    why: list[tuple[str, str]] = []  # who said what, when somebody answered but gave no list
    rows: list[dict[str, Any]] | None = None
    source = ""
    if ip:
        source = f"tcp://{url_host(ip)}:2375"
        rows, err = _fetch_single_docker(source, timeout=2.0)
        if err:
            rows = None
            if err.startswith("HTTP "):
                why.append((f"Docker ({ip}:2375)", err))

    url, name = _build_base_url(str(cfg.get("truenasHost") or "") if switched_on(cfg, "truenas") else "", "https")
    if rows is None and url and (not ip or ip == name or _is_node(nodes, ip, node_of_integration(nodes, name, "truenas"))):
        try:
            return {"ok": True, "source": f"truenas://{name} (app.query)", "containers": truenas_app_containers(url, str(cfg.get("truenasApiKey") or "").strip())}
        except Exception as exc:
            why.append(("TrueNAS", str(exc)))

    # This server's own containers: only when it is the device that was asked about, never as another device's.
    if rows is None and (not ip or _is_own_ip(ip)) and hasattr(socket, "AF_UNIX") and os.path.exists("/var/run/docker.sock"):
        source = "unix:///var/run/docker.sock"
        rows, err = _fetch_single_docker(source, timeout=2.0)
        if err:
            rows = None
            why.append(("Docker (/var/run/docker.sock)", err))

    if rows is None:
        if why:
            who, said = why[-1]
            return {"containers": [], "source": "", **refusal(KeyedError("v60WrFailed", f"{who} did not answer: {said}", {"vendor": who, "detail": said}))}
        return {"containers": [], "source": "", **refusal(KeyedError("dockerErrNone", "No Docker answered: neither its network interface (port 2375) nor, for this server itself, /var/run/docker.sock."))}

    out: list[dict[str, Any]] = []
    for c in rows:
        if not isinstance(c, dict):
            continue
        names = c.get("Names") or []
        labels = c.get("Labels") if isinstance(c.get("Labels"), dict) else {}
        ports = c.get("Ports") if isinstance(c.get("Ports"), list) else []
        out.append({
            "id": str(c.get("Id") or "")[:12],
            "name": str(names[0]).lstrip("/") if names else str(c.get("Id") or "")[:12],
            "image": str(c.get("Image") or ""),
            "state": str(c.get("State") or ""),
            "status": str(c.get("Status") or ""),
            "stack": str(labels.get("com.docker.compose.project") or "").strip(),
            "ports": sorted({int(p["PublicPort"]) for p in ports if isinstance(p, dict) and p.get("PublicPort")}),
        })
    return {"ok": True, "source": source, "containers": out}


def _is_node(nodes: Any, ip: str, node_id: str | None) -> bool:
    return node_id is not None and any(isinstance(n, dict) and n.get("id") == node_id and ip in node_ips(n) for n in nodes or [])


def _route_device_containers(req: Any) -> None:
    req.send(200, fetch_device_containers(req.body(allow_empty=True).get("ip", ""), req.service("raw_integrations"), req.topology().get("nodes")))


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("POST", "/api/docker-containers", _route_device_containers, None),
]
