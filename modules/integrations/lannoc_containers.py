"""Docker, Kubernetes, and TrueNAS Apps container discovery.
Extracted from modules/core/lannoc_core_features.py.
"""
from __future__ import annotations

import base64
import collections
import concurrent.futures
import datetime
import http.client
import json
import os
import re
import secrets
import shutil
import socket
import ssl
import struct
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

from lannoc_common import now_iso as _now_iso, read_json as _read_json, write_json as _write_json
from lannoc_metrics_probes import switched_on

# ---------------------------------------------------------------------------
# 1. Docker & Kubernetes Live Container / Pod Discovery
# ---------------------------------------------------------------------------

from lannoc_common import UnixHTTPConnection as _UnixHTTPConnection  # noqa: E402  (shared Docker socket helper)


def _why(exc: Exception) -> str:
    """The reason itself: urllib wraps it as <urlopen error ...>."""
    return str(getattr(exc, "reason", "") or exc) if not hasattr(exc, "code") else str(exc)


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


def fetch_k8s_pods(api_url: str = "", token: str = "", namespace: str = "", verify_ssl: bool = False, timeout: float = 5.0) -> dict[str, Any]:
    """Query Kubernetes API (in-cluster ServiceAccount or explicit URL + Bearer token)."""
    base = (api_url or "").strip().rstrip("/")
    tok = (token or "").strip()
    ca_file = None
    if not base and os.environ.get("KUBERNETES_SERVICE_HOST"):
        kh = os.environ["KUBERNETES_SERVICE_HOST"]
        kp = os.environ.get("KUBERNETES_SERVICE_PORT", "443")
        base = f"https://{kh}:{kp}"
        sa_tok = Path("/var/run/secrets/kubernetes.io/serviceaccount/token")
        if not tok and sa_tok.is_file():
            tok = sa_tok.read_text(encoding="utf-8").strip()
        ca = sa_tok.with_name("ca.crt")  # the cluster gives every pod its own certificate authority
        ca_file = str(ca) if ca.is_file() else None
    if not base:
        return {"ok": False, "source": "kubernetes", "error": "Kubernetes API URL not configured", "pods": []}

    ns = (namespace or "").strip()
    path = f"/api/v1/namespaces/{urllib.parse.quote(ns)}/pods" if ns else "/api/v1/pods"
    url = f"{base}{path}"
    hdrs = {"Accept": "application/json"}
    if tok:
        hdrs["Authorization"] = f"Bearer {tok}"
    ctx = ssl.create_default_context(cafile=ca_file)
    if not verify_ssl and not ca_file:
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    req = urllib.request.Request(url, headers=hdrs)
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx if url.startswith("https://") else None) as r:
            data = json.loads(r.read().decode("utf-8", errors="replace"))
    except Exception as exc:
        return {"ok": False, "source": "kubernetes", "error": _why(exc), "pods": []}

    pods: list[dict[str, Any]] = []
    for item in (data.get("items") or []):
        meta = item.get("metadata") or {}
        spec = item.get("spec") or {}
        st = item.get("status") or {}
        c_statuses = st.get("containerStatuses") or []
        restarts = sum(int(cs.get("restartCount") or 0) for cs in c_statuses)
        ready = sum(1 for cs in c_statuses if cs.get("ready"))
        phase = str(st.get("phase") or "Unknown")
        pods.append({
            "name": str(meta.get("name") or ""),
            "namespace": str(meta.get("namespace") or "default"),
            "nodeName": str(spec.get("nodeName") or ""),
            "podIP": str(st.get("podIP") or ""),
            "hostIP": str(st.get("hostIP") or ""),
            "phase": phase,
            "running": phase.lower() == "running",
            "ready": f"{ready}/{len(c_statuses)}" if c_statuses else phase,
            "restarts": restarts,
            "kind": "k8s",
        })
    return {
        "ok": True,
        "source": "kubernetes",
        "total": len(pods),
        "running": sum(1 for p in pods if p["running"]),
        "pods": pods,
    }


def fetch_truenas_apps(host: str, api_key: str, timeout: float = 5.0) -> dict[str, Any]:
    """Query TrueNAS SCALE 25.04+ JSON-RPC 2.0 WebSocket (`app.query` on `/api/current`) with legacy REST fallback."""
    h = str(host or "").strip().rstrip("/")
    k = str(api_key or "").strip()
    if not h or not k:
        return {"ok": False, "source": "truenas", "error": "TrueNAS SCALE host or API key not configured", "apps": []}
    bases = [h] if h.startswith(("http://", "https://")) else [f"https://{h}", f"http://{h}"]
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    hdrs = {"Authorization": f"Bearer {k}", "Accept": "application/json"}

    raw_items: list[dict[str, Any]] | None = None
    last_err = ""

    # 1. TrueNAS SCALE 25.04+ JSON-RPC 2.0 over WebSocket (/api/current -> app.query)
    try:
        from lannoc_ops import _truenas_ws_call
    except Exception:
        _truenas_ws_call = None

    if _truenas_ws_call is not None:
        for base in bases:
            try:
                ws_res = _truenas_ws_call(base, k, "app.query", [])
                if isinstance(ws_res, list):
                    raw_items = ws_res
                    break
            except Exception as exc:
                last_err = str(exc)

    # 2. Legacy TrueNAS SCALE 24.x / 23.x REST API fallback
    if raw_items is None:
        for base in bases:
            for ep in ("/api/v2.0/app", "/api/v2.0/chart/release"):
                url = f"{base}{ep}"
                try:
                    req = urllib.request.Request(url, headers=hdrs)
                    with urllib.request.urlopen(req, timeout=timeout, context=ctx if url.startswith("https://") else None) as r:
                        data = json.loads(r.read().decode("utf-8", errors="replace"))
                        if isinstance(data, list):
                            raw_items = data
                            break
                except Exception as exc:
                    last_err = str(exc)
            if raw_items is not None:
                break

    if raw_items is None:
        return {"ok": False, "source": "truenas", "error": last_err or "Failed to query TrueNAS SCALE apps", "apps": []}

    apps: list[dict[str, Any]] = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or item.get("id") or "").strip()
        state = str(item.get("state") or item.get("status") or "UNKNOWN").upper()
        running = state in ("RUNNING", "ACTIVE", "DEPLOYING")
        version = str(item.get("human_version") or item.get("version") or (item.get("metadata") or {}).get("app_version") or "").strip()
        portals: list[str] = []
        raw_portals = item.get("portals") or {}
        if isinstance(raw_portals, dict):
            for _pk, pv in raw_portals.items():
                if isinstance(pv, str) and pv.startswith(("http://", "https://")):
                    portals.append(pv)
                elif isinstance(pv, list):
                    for u in pv:
                        if isinstance(u, str) and u.startswith(("http://", "https://")):
                            portals.append(u)
        ports: list[str] = []
        for wp in (item.get("active_workloads") or {}).get("used_ports") or []:
            if isinstance(wp, dict) and wp.get("host_ports"):
                for hp in wp["host_ports"]:
                    if isinstance(hp, dict) and hp.get("host_port"):
                        entry = f"{hp['host_port']}->{wp.get('container_port', '')}/{wp.get('protocol', 'tcp')}"
                        if entry not in ports:  # IPv4 and IPv6 bindings of the same port
                            ports.append(entry)
        apps.append({
            "name": name,
            "state": state,
            "running": running,
            "version": version,
            "portals": portals[:4],
            "ports": ports[:6],
            "host": h.replace("https://", "").replace("http://", "").split("/")[0],
            "kind": "truenas",
        })
    return {
        "ok": True,
        "source": "truenas",
        "host": h,
        "total": len(apps),
        "running": sum(1 for a in apps if a["running"]),
        "apps": apps,
    }


def build_port_map(containers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The ports open to the network on every host, and who has them. Two names on one port cannot run at the same time."""
    ports: dict[tuple[str, int, str], list[str]] = {}
    for c in containers:
        host = str(c.get("host") or "local")
        host = host.rsplit(":", 1)[0] if re.fullmatch(r"[^:]+:\d+", host) else host
        for p in c.get("ports") or []:
            m = re.fullmatch(r"(\d+)->\d*/(\w+)", str(p))
            if m:
                names = ports.setdefault((host, int(m.group(1)), m.group(2)), [])
                if c.get("name") not in names:
                    names.append(c.get("name"))
    return [{"host": h, "port": p, "proto": proto, "names": names} for (h, p, proto), names in sorted(ports.items())]


# ── Routes (/api/v24/containers: Docker, Kubernetes and TrueNAS apps) ──

def _route_containers(req: Any) -> None:
    saved = req.settings()
    cc = saved.get("containers") if isinstance(saved.get("containers"), dict) else {}
    docker_res = fetch_docker_containers(str(cc.get("dockerUrl") or "")) if cc.get("dockerEnabled", True) else {"ok": False, "source": "docker", "containers": [], "disabled": True}
    k8s_res = fetch_k8s_pods(
        api_url=str(cc.get("k8sUrl") or ""),
        token=str(cc.get("k8sToken") or ""),
        namespace=str(cc.get("k8sNamespace") or ""),
        verify_ssl=bool(cc.get("k8sVerifySsl")),
    ) if cc.get("k8sEnabled", True) else {"ok": False, "source": "kubernetes", "pods": [], "disabled": True}
    raw_int = req.service("raw_integrations") or {}
    tn_host = str(cc.get("truenasHost") or raw_int.get("truenasHost") or "").strip() if switched_on(raw_int, "truenas") else ""
    tn_key = str(raw_int.get("truenasApiKey") or "").strip()
    tn_res = fetch_truenas_apps(tn_host, tn_key) if (cc.get("truenasEnabled", True) and tn_host and tn_key) else {"ok": False, "source": "truenas", "apps": [], "disabled": not (tn_host and tn_key)}
    req.send(200, {
        "ok": True,
        "config": {
            "dockerEnabled": cc.get("dockerEnabled", True),
            "dockerUrl": str(cc.get("dockerUrl") or ""),
            "k8sEnabled": cc.get("k8sEnabled", True),
            "k8sUrl": str(cc.get("k8sUrl") or ""),
            "k8sNamespace": str(cc.get("k8sNamespace") or ""),
            "k8sVerifySsl": bool(cc.get("k8sVerifySsl")),
            "hasK8sToken": bool(cc.get("k8sToken")),
            "truenasEnabled": cc.get("truenasEnabled", True),
            "truenasConfigured": bool(tn_host and tn_key),
            "truenasHost": tn_host,
        },
        "docker": docker_res,
        "kubernetes": k8s_res,
        "truenas": tn_res,
        "portMap": build_port_map((docker_res.get("containers") or []) + (tn_res.get("apps") or [])),
    })


def _route_containers_config(req: Any) -> None:
    body = req.body(allow_empty=True)

    def _mut(saved: dict[str, Any]) -> None:
        cc = dict(saved.get("containers") or {}) if isinstance(saved.get("containers"), dict) else {}
        cc["dockerEnabled"] = bool(body.get("dockerEnabled", True))
        cc["dockerUrl"] = str(body.get("dockerUrl") or "").strip()
        cc["k8sEnabled"] = bool(body.get("k8sEnabled", True))
        url = str(body.get("k8sUrl") or "").strip()
        if url != str(cc.get("k8sUrl") or ""):
            cc.pop("k8sToken", None)  # a token belongs to one cluster: never send it to another address
        cc["k8sUrl"] = url
        if "k8sVerifySsl" in body:
            cc["k8sVerifySsl"] = body["k8sVerifySsl"] is True
        cc["k8sNamespace"] = str(body.get("k8sNamespace") or "").strip()
        cc["truenasEnabled"] = bool(body.get("truenasEnabled", True))
        if str(body.get("k8sToken") or "").strip():
            cc["k8sToken"] = str(body["k8sToken"]).strip()
        saved["containers"] = cc
    req.update_settings(_mut)
    req.send(200, {"ok": True})

def _route_device_containers(req: Any) -> None:
    import lannoc_ops  # its fetch_docker_containers() asks one device; the one in this module lists every host
    req.send(200, lannoc_ops.fetch_docker_containers(req.body(allow_empty=True).get("ip", ""), req.service("raw_integrations")))


ROUTES = [
    ("GET",  "/api/v24/containers",         _route_containers,         None),
    ("POST", "/api/v24/containers/config",  _route_containers_config,  None),
    ("POST", "/api/docker-containers", _route_device_containers, None),
]
