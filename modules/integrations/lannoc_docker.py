"""Docker containers: of the hosts set up on the containers card, and of one device on the map (/api/docker-containers)."""
from __future__ import annotations

import json
import os
import re
import socket
import ssl
import urllib.request
from typing import Any

from lannoc_client_sync import refusal
from lannoc_common import build_base_url as _build_base_url, http_get_text as _http_get_text, KeyedError, plain_reason as _why, UnixHTTPConnection as _UnixHTTPConnection, validate_ipv4
from lannoc_truenas_apps import _fetch_truenas_apps


def _is_own_ip(ip: str) -> bool:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.bind((ip, 0))  # the system allows this only for an address of its own
        return True
    except OSError:
        return False


def fetch_device_containers(raw_ip: Any = "", truenas_cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    """Query Docker Engine containers via TCP :2375, TrueNAS SCALE `app.query`, or local `/var/run/docker.sock`."""
    ip_norm = ""
    if raw_ip and str(raw_ip).strip():
        ip_norm = validate_ipv4(raw_ip)

    raw_json = ""
    source = ""
    why: Exception | None = None
    if ip_norm:
        try:
            raw_json = _http_get_text(f"http://{ip_norm}:2375/containers/json?all=1", timeout_sec=2.0)
            source = f"tcp://{ip_norm}:2375"
        except Exception:
            raw_json = ""

    if not raw_json and truenas_cfg and isinstance(truenas_cfg, dict):
        tn_host_raw = str(truenas_cfg.get("truenasHost") or "").strip()
        tn_key = str(truenas_cfg.get("truenasApiKey") or "").strip()
        tn_url, tn_hostname = _build_base_url(tn_host_raw, "https")
        if tn_url and (not ip_norm or ip_norm == tn_hostname):
            # Never http:// on its own: the key would cross the network readable, and TrueNAS cancels a key it gets that way.
            try:
                tn_apps = _fetch_truenas_apps(tn_url, tn_key)
            except Exception as exc:
                tn_apps, why = None, exc
            if tn_apps is not None:
                return {"ok": True, "source": f"truenas://{tn_hostname} (app.query)", "containers": tn_apps}

    # This server's own containers: only when it is the device that was asked about, never as another device's.
    if not raw_json and (not ip_norm or _is_own_ip(ip_norm)) and hasattr(socket, "AF_UNIX") and os.path.exists("/var/run/docker.sock"):
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            sock.settimeout(2.0)
            sock.connect("/var/run/docker.sock")
            sock.sendall(b"GET /containers/json?all=1 HTTP/1.0\r\nHost: localhost\r\n\r\n")
            chunks: list[bytes] = []
            while True:
                buf = sock.recv(65536)
                if not buf:
                    break
                chunks.append(buf)
            resp_raw = b"".join(chunks).decode("utf-8", errors="replace")
            if "\r\n\r\n" in resp_raw:
                raw_json = resp_raw.split("\r\n\r\n", 1)[1]
                source = "unix:///var/run/docker.sock"
        except Exception:
            raw_json = ""
        finally:
            sock.close()

    if not raw_json:
        if why is not None:
            return {"containers": [], "source": "", **refusal(KeyedError("v60WrFailed", f"TrueNAS did not answer: {why}", {"vendor": "TrueNAS", "detail": str(why)}))}
        return {"containers": [], "source": "", **refusal(KeyedError("dockerErrNone", "No Docker answered: neither its network interface (port 2375) nor, for this server itself, /var/run/docker.sock."))}

    parsed = json.loads(raw_json)
    out: list[dict[str, Any]] = []
    for c in (parsed if isinstance(parsed, list) else []):
        if not isinstance(c, dict):
            continue
        names = c.get("Names") or []
        cname = str(names[0]).lstrip("/") if names else str(c.get("Id") or "")[:12]
        labels = c.get("Labels") if isinstance(c.get("Labels"), dict) else {}
        stack = str(labels.get("com.docker.compose.project") or "").strip()
        ports_raw = c.get("Ports") if isinstance(c.get("Ports"), list) else []
        pub_ports = sorted({int(p.get("PublicPort")) for p in ports_raw if isinstance(p, dict) and p.get("PublicPort")})
        out.append({
            "id": str(c.get("Id") or "")[:12],
            "name": cname,
            "image": str(c.get("Image") or ""),
            "state": str(c.get("State") or ""),
            "status": str(c.get("Status") or ""),
            "stack": stack,
            "ports": pub_ports,
        })
    return {"ok": True, "source": source, "containers": out}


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
            norm = f"http://{norm}"
        api_url = norm.rstrip("/") + "/containers/json?all=1"
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        req = urllib.request.Request(api_url, headers={"Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ctx if api_url.startswith("https://") else None) as r:
                raw = json.loads(r.read().decode("utf-8", errors="replace"))
                return (raw if isinstance(raw, list) else []), ""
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


def _route_device_containers(req: Any) -> None:
    req.send(200, fetch_device_containers(req.body(allow_empty=True).get("ip", ""), req.service("raw_integrations")))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("POST", "/api/docker-containers", _route_device_containers, None),
]
