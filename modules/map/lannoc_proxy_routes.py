"""The routes of the reverse proxy (/api/v45/proxy-routes*): which name leads to which device, and whether it answers."""
from __future__ import annotations

import json
import socket
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from lannoc_cert_info import days_left, decode_certificate
from lannoc_common import exact_now_iso, first_node_ip, load_nodes, node_ips, read_json as _read_json, write_json as _write_json


def _proxy_file(data_dir: Path) -> Path:
    return data_dir / "v45_proxy_routes.json"


def _match_node_for_ip(nodes: List[Dict[str, Any]], ip: str) -> Optional[Dict[str, Any]]:
    ip_s = str(ip or "").strip()
    if not ip_s:
        return None
    for n in nodes:
        if ip_s in node_ips(n):
            return n
    return None


def list_proxy_routes(data_dir: Path, topology_path: Path | None = None, nodes: List[Dict[str, Any]] | None = None) -> Dict[str, Any]:
    routes = _read_json(_proxy_file(data_dir), [])
    if not isinstance(routes, list):
        routes = []
    if nodes is None:
        nodes = load_nodes(topology_path) if topology_path else []
    enriched = []
    dangling_count = 0
    for r in routes:
        item = dict(r)
        node = _match_node_for_ip(nodes, item.get("targetIp", ""))
        if node:
            item["nodeId"] = node.get("id", "")
            item["nodeLabel"] = node.get("label") or node.get("name") or first_node_ip(node)
            item["nodeOnline"] = node.get("online", True)
        else:
            item["nodeOnline"] = None
        dangling = bool(
            item.get("portOk") is False
            or item.get("nodeOnline") is False
            or (isinstance(item.get("tlsDaysLeft"), (int, float)) and item["tlsDaysLeft"] < 14)
        )
        item["dangling"] = dangling
        if dangling:
            dangling_count += 1
        enriched.append(item)
    return {"ok": True, "routes": enriched, "total": len(enriched), "dangling": dangling_count}


def save_proxy_route(data_dir: Path, payload: Dict[str, Any]) -> Dict[str, Any]:
    host = str(payload.get("hostname") or "").strip()
    target_ip = str(payload.get("targetIp") or "").strip()
    if not host or not target_ip:
        return {"ok": False, "error_key": "errFillFields", "error": "Hostname and target IP are required"}
    routes = _read_json(_proxy_file(data_dir), [])
    if not isinstance(routes, list):
        routes = []
    rid = str(payload.get("id") or "").strip() or f"pr-{uuid.uuid4().hex[:8]}"
    entry = {
        "id": rid,
        "hostname": host,
        "targetIp": target_ip,
        "targetPort": int(payload.get("targetPort") or 80),
        "provider": str(payload.get("provider") or "manual").strip().lower(),
        "tls": bool(payload.get("tls", True)),
        "note": str(payload.get("note") or "").strip()[:160],
        "portOk": payload.get("portOk"),
        "tlsDaysLeft": payload.get("tlsDaysLeft"),
        "latencyMs": payload.get("latencyMs"),
        "lastCheck": payload.get("lastCheck", ""),
    }
    routes = [r for r in routes if r.get("id") != rid]
    routes.append(entry)
    _write_json(_proxy_file(data_dir), routes)
    return {"ok": True, "route": entry}


def delete_proxy_route(data_dir: Path, route_id: str) -> Dict[str, Any]:
    routes = _read_json(_proxy_file(data_dir), [])
    if not isinstance(routes, list):
        routes = []
    before = len(routes)
    routes = [r for r in routes if r.get("id") != route_id]
    _write_json(_proxy_file(data_dir), routes)
    return {"ok": True, "deleted": before - len(routes)}


def _probe_tcp(ip: str, port: int, timeout: float = 2.0) -> tuple[bool, int]:
    t0 = time.monotonic()
    try:
        with socket.create_connection((ip, int(port)), timeout=timeout):
            return True, int((time.monotonic() - t0) * 1000)
    except Exception:
        return False, int((time.monotonic() - t0) * 1000)


def _probe_tls_days(hostname: str, port: int = 443, timeout: float = 3.0) -> Optional[int]:
    try:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        with socket.create_connection((hostname, port), timeout=timeout) as sock:
            with ctx.wrap_socket(sock, server_hostname=hostname) as ssock:
                return days_left(decode_certificate(ssock.getpeercert(binary_form=True)))
    except Exception:
        return None


def probe_proxy_routes(data_dir: Path, topology_path: Path) -> Dict[str, Any]:
    routes = _read_json(_proxy_file(data_dir), [])
    if not isinstance(routes, list):
        routes = []
    now = exact_now_iso()
    for r in routes:
        ok, ms = _probe_tcp(str(r.get("targetIp") or ""), int(r.get("targetPort") or 80), timeout=2.0)
        r["portOk"] = ok
        r["latencyMs"] = ms
        r["lastCheck"] = now
        if r.get("tls"):
            host = str(r.get("hostname") or "").split("://")[-1].split("/")[0].split(":")[0]
            r["tlsDaysLeft"] = _probe_tls_days(host, 443, timeout=2.5)
    _write_json(_proxy_file(data_dir), routes)
    return list_proxy_routes(data_dir, topology_path)


def import_proxy_routes(
    data_dir: Path, provider: str, base_url: str, token: str, topology_path: Path
) -> Dict[str, Any]:
    prov = str(provider or "").strip().lower()
    url = str(base_url or "").strip().rstrip("/")
    from lannoc_secret_refs import resolve_secret
    tok = resolve_secret(token)
    if not url:
        return {"ok": False, "error_key": "errFillFields", "error": "Provider API URL is required"}
    headers = {"Accept": "application/json", "User-Agent": "LAN-NOC/4.5"}
    if tok:
        headers["Authorization"] = f"Bearer {tok}"

    discovered: List[Dict[str, Any]] = []
    try:
        if prov == "npm":
            req = urllib.request.Request(f"{url}/api/nginx/proxy-hosts", headers=headers)
            with urllib.request.urlopen(req, timeout=8) as resp:
                items = json.loads(resp.read().decode("utf-8", "ignore"))
            for it in (items if isinstance(items, list) else []):
                for dom in (it.get("domain_names") or []):
                    discovered.append({
                        "hostname": dom,
                        "targetIp": str(it.get("forward_host") or ""),
                        "targetPort": int(it.get("forward_port") or 80),
                        "provider": "npm",
                        "tls": bool(it.get("certificate_id")),
                    })
        elif prov == "traefik":
            req = urllib.request.Request(f"{url}/api/http/routers", headers=headers)
            with urllib.request.urlopen(req, timeout=8) as resp:
                items = json.loads(resp.read().decode("utf-8", "ignore"))
            import re as _re
            for it in (items if isinstance(items, list) else []):
                rule = str(it.get("rule") or "")
                hosts = _re.findall(r"Host\(`([^`]+)`\)", rule)
                for h in hosts:
                    discovered.append({
                        "hostname": h,
                        "targetIp": urllib.parse.urlparse(url).hostname or "127.0.0.1",
                        "targetPort": 443 if it.get("tls") else 80,
                        "provider": "traefik",
                        "tls": bool(it.get("tls")),
                        "note": f"svc: {it.get('service', '')}",
                    })
        elif prov == "caddy":
            req = urllib.request.Request(f"{url}/config/apps/http/servers", headers=headers)
            with urllib.request.urlopen(req, timeout=8) as resp:
                servers = json.loads(resp.read().decode("utf-8", "ignore"))
            if isinstance(servers, dict):
                for _sname, sdata in servers.items():
                    for rt in (sdata.get("routes") or []):
                        hosts = []
                        for m in (rt.get("match") or []):
                            hosts.extend(m.get("host") or [])
                        dial = ""
                        for hnd in (rt.get("handle") or []):
                            for up in (hnd.get("upstreams") or []):
                                if up.get("dial"):
                                    dial = str(up["dial"])
                                    break
                        ip, port = (dial.split(":")[0], int(dial.split(":")[1])) if ":" in dial else (dial or "127.0.0.1", 80)
                        for h in hosts:
                            discovered.append({
                                "hostname": h, "targetIp": ip, "targetPort": port, "provider": "caddy", "tls": True
                            })
        else:
            return {"ok": False, "error": f"Unsupported auto-import provider: {prov} (use npm, traefik, or caddy)"}
    except Exception as exc:
        return {"ok": False, "error": f"Import failed ({prov}): {exc}"}

    existing = _read_json(_proxy_file(data_dir), [])
    if not isinstance(existing, list):
        existing = []
    by_host = {str(r.get("hostname") or "").lower(): r for r in existing}
    added = 0
    for d in discovered:
        hk = str(d.get("hostname") or "").lower()
        if hk and hk not in by_host and d.get("targetIp"):
            d["id"] = f"pr-{uuid.uuid4().hex[:8]}"
            existing.append(d)
            by_host[hk] = d
            added += 1
    _write_json(_proxy_file(data_dir), existing)
    res = list_proxy_routes(data_dir, topology_path)
    res["imported"] = added
    return res


def route_v45_proxy_list(req: Any) -> None:
    req.send(200, list_proxy_routes(req.data_dir, req.topology_path()))


def route_v45_proxy_save(req: Any) -> None:
    req.send(200, save_proxy_route(req.data_dir, req.body()))


def route_v45_proxy_delete(req: Any) -> None:
    req.send(200, delete_proxy_route(req.data_dir, str(req.body().get("id") or "")))


def route_v45_proxy_probe(req: Any) -> None:
    req.body(allow_empty=True)
    req.send(200, probe_proxy_routes(req.data_dir, req.topology_path()))


def route_v45_proxy_import(req: Any) -> None:
    body = req.body()
    req.send(200, import_proxy_routes(
        req.data_dir,
        str(body.get("provider") or ""),
        str(body.get("baseUrl") or ""),
        str(body.get("token") or ""),
        req.topology_path(),
    ))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET", "/api/v45/proxy-routes", route_v45_proxy_list, "services_view"),
    ("POST", "/api/v45/proxy-routes", route_v45_proxy_save, "services_view"),
    ("POST", "/api/v45/proxy-routes/delete", route_v45_proxy_delete, "services_view"),
    ("POST", "/api/v45/proxy-routes/probe", route_v45_proxy_probe, "services_view"),
    ("POST", "/api/v45/proxy-routes/import", route_v45_proxy_import, "services_view"),
]
