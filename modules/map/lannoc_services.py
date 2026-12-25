#!/usr/bin/env python3
"""
Homelab service health probing for Z9 Control Center (zero-dependency Python 3.12 stdlib).
- probe_topology_services: parallel TCP/HTTP/HTTPS homelab service health probes

Compatibility re-exports (split into dedicated single-feature modules):
- BackupManager, BackupValidationError -> modules/map/lannoc_backup.py
- HistoryStore -> modules/map/lannoc_history.py
- AlertDispatcher, mask_webhook_url, sanitize_alert_error -> modules/map/lannoc_alerts.py
- MacLookupClient, NodeNotFoundError -> modules/map/lannoc_mac_lookup.py
"""

from __future__ import annotations

import concurrent.futures
import datetime
import http.client
import socket
import ssl
import time
from collections.abc import Callable
from typing import Any

from lannoc_cert_info import days_left, decode_certificate

from lannoc_alerts import (  # noqa: F401
    ALERT_KIND_TO_FLAG,
    ALERT_PROVIDERS,
    AlertDispatcher,
    mask_webhook_url,
    sanitize_alert_error,
)
from lannoc_backup import (  # noqa: F401
    BACKUP_NAME_RE,
    BACKUP_VER_RE,
    BackupManager,
    BackupValidationError,
    _atomic_write_json,
    _now_iso,
)
from lannoc_history import HistoryStore  # noqa: F401
from lannoc_common import node_ips
from lannoc_router import error_answer
from lannoc_mac_lookup import (  # noqa: F401
    GENERIC_VENDORS,
    MAC_FULL_HEX_RE,
    MAC_HEX_RE,
    MacLookupClient,
    NodeNotFoundError,
    _extract_node_macs,
    _format_mac_hex,
    _is_rand_hex,
    _parse_iso_datetime,
    _parse_retry_after,
    _redact_api_key,
    _strip_mac_hex,
)

SERVICE_PRIORITY: tuple[tuple[int, str, str], ...] = (
    (8123, "Home Assistant", "http"),
    (32400, "Plex", "http"),
    (80, "HTTP", "http"),
    (443, "HTTPS", "https"),
    (8443, "HTTPS", "https"),
    (9100, "JetDirect / Node Exporter", "tcp"),  # tcp: a printer prints what it is sent there
    (22, "SSH", "tcp"),
    (3389, "RDP", "tcp"),
)
SERVICE_BY_PORT: dict[int, tuple[str, str]] = {
    port: (name, proto) for port, name, proto in SERVICE_PRIORITY
}

DEEP_SCAN_PORTS: tuple[tuple[int, str, str], ...] = (
    # Web, Admin & Reverse Proxies
    (80, "HTTP", "http"),
    (443, "HTTPS", "https"),
    (81, "Nginx Proxy Manager", "http"),
    (8000, "HTTP Alt", "http"),
    (8006, "Proxmox VE", "https"),
    (8080, "HTTP Proxy / Web UI", "http"),
    (8081, "Web UI", "http"),
    (8090, "Web UI", "http"),
    (8181, "Tautulli / Web UI", "http"),
    (8443, "HTTPS Alt", "https"),
    (8765, "Z9 Control Center", "http"),
    (8888, "Web UI", "http"),
    (9000, "Portainer / Web UI", "http"),
    (9090, "Cockpit / Prometheus", "http"),
    (9091, "Transmission", "http"),
    (9443, "Portainer HTTPS", "https"),
    (3000, "Grafana / AdGuard", "http"),
    (3001, "Uptime Kuma", "http"),
    (5000, "Synology / Registry", "http"),
    (5001, "Synology HTTPS", "https"),
    # Smart Home & Media
    (8123, "Home Assistant", "http"),
    (32400, "Plex", "http"),
    (8096, "Jellyfin", "http"),
    (8920, "Jellyfin HTTPS", "https"),
    (7878, "Radarr", "http"),
    (8989, "Sonarr", "http"),
    (9696, "Prowlarr", "http"),
    (5055, "Overseerr", "http"),
    (2283, "Immich", "http"),
    (1883, "MQTT", "tcp"),
    (8883, "MQTTS", "tcp"),
    (554, "RTSP", "tcp"),
    (1400, "Sonos", "http"),
    (8008, "Chromecast", "http"),
    # Remote Access, File Sharing & Network Infra
    (21, "FTP", "tcp"),
    (22, "SSH", "tcp"),
    (23, "Telnet", "tcp"),
    (25, "SMTP", "tcp"),
    (53, "DNS", "tcp"),
    (110, "POP3", "tcp"),
    (143, "IMAP", "tcp"),
    (389, "LDAP", "tcp"),
    (445, "SMB", "tcp"),
    (548, "AFP", "tcp"),
    (631, "IPP / CUPS", "http"),
    (636, "LDAPS", "tcp"),
    (2049, "NFS", "tcp"),
    (3389, "RDP", "tcp"),
    (5900, "VNC", "tcp"),
    (8291, "MikroTik WinBox", "tcp"),
    (8728, "MikroTik API", "tcp"),
    (8729, "MikroTik API-SSL", "tcp"),
    # Containers, Monitoring, Databases & Homelab
    (2375, "Docker API", "http"),
    (2376, "Docker TLS", "https"),
    (6443, "Kubernetes API", "https"),
    (9100, "JetDirect / Node Exporter", "tcp"),
    (9182, "Windows Exporter", "http"),
    (3306, "MySQL / MariaDB", "tcp"),
    (5432, "PostgreSQL", "tcp"),
    (6379, "Redis", "tcp"),
    (27017, "MongoDB", "tcp"),
    (9200, "Elasticsearch", "http"),
    (3493, "NUT UPS", "tcp"),
    (5201, "iPerf3", "tcp"),
    (7125, "Moonraker / Klipper", "http"),
)
DEEP_SCAN_BY_PORT: dict[int, tuple[str, str]] = {
    port: (name, proto) for port, name, proto in DEEP_SCAN_PORTS
}


RETRY_AFTER = 1.5  # seconds before a service that was up is asked again


def _addresses(node: dict[str, Any]) -> list[str]:
    """Where to ask a device: its first three addresses, IPv4 first. One of them may be an old one."""
    return sorted(node_ips(node), key=lambda ip: ":" in ip)[:3]


def _probe_service(node_id: str, ips: list[str], *args: Any) -> tuple[str, dict[str, Any]]:
    """The answer of the first address where the service is up, else that of the first one."""
    first = _probe_single_service(node_id, ips[0], *args)
    if not first[1]["ok"]:
        for ip in ips[1:]:
            other = _probe_single_service(node_id, ip, *args)
            if other[1]["ok"]:
                return other
    return first


def _probe_single_service(
    node_id: str,
    ip: str,
    port: int,
    name: str,
    proto: str,
    timeout_sec: float,
    checked_at: str,
) -> tuple[str, dict[str, Any]]:
    t0 = time.monotonic()
    ok = False
    status_code: int | None = None
    latency_ms: int | None = None
    cert_days_left: int | None = None

    if proto in ("http", "https"):
        conn: http.client.HTTPConnection | None = None
        try:
            if proto == "https":
                ctx = ssl.create_default_context()
                ctx.check_hostname = False
                ctx.verify_mode = ssl.CERT_NONE
                conn = http.client.HTTPSConnection(ip, port, timeout=timeout_sec, context=ctx)
            else:
                conn = http.client.HTTPConnection(ip, port, timeout=timeout_sec)
            if proto == "https":  # before the request: the socket is gone once the answer closes the connection
                conn.connect()
                cert_days_left = days_left(decode_certificate(conn.sock.getpeercert(binary_form=True)))
            conn.request(
                "GET",
                "/",
                headers={"User-Agent": "LanMap-Probe/1.0", "Connection": "close"},
            )
            resp = conn.getresponse()
            status_code = int(resp.status)
            latency_ms = max(1, int(round((time.monotonic() - t0) * 1000)))
            ok = status_code < 500
        except (OSError, TimeoutError, http.client.HTTPException, ssl.SSLError, ValueError):
            ok = False
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
    else:
        try:
            with socket.create_connection((ip, port), timeout=timeout_sec):
                latency_ms = max(1, int(round((time.monotonic() - t0) * 1000)))
                ok = True
        except (OSError, TimeoutError, ValueError):
            ok = False

    return node_id, {
        "name": name,
        "port": port,
        "proto": proto,
        "ok": ok,
        "statusCode": status_code,
        "latencyMs": latency_ms,
        "certDaysLeft": cert_days_left,
        "checkedAt": checked_at,
    }


def _tcp_port_open(ip: str, port: int, timeout_sec: float = 0.45) -> bool:
    try:
        with socket.create_connection((ip, port), timeout=timeout_sec):
            return True
    except (OSError, TimeoutError, ValueError):
        return False


def probe_topology_services(
    topo: dict[str, Any],
    timeout_sec: float = 1.2,
    deep: bool = False,
    node_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Probe priority HTTP/HTTPS/TCP services on online nodes in parallel.

    When deep=True, performs a parallel TCP sweep across DEEP_SCAN_PORTS (65+ common
    homelab/network ports) on every online node, merges newly found open ports into
    node['ports'], and probes all open services.
    """
    t0 = time.monotonic()
    checked_at = _now_iso()
    nodes = topo.get("nodes") if isinstance(topo.get("nodes"), list) else []
    if node_ids:
        # The side panel probes one device only, not the whole map.
        wanted = {str(x) for x in node_ids}
        nodes = [n for n in nodes if isinstance(n, dict) and str(n.get("id") or "") in wanted]

    prev_state: dict[tuple[str, int], bool] = {}
    node_by_id: dict[str, dict[str, Any]] = {}
    tasks: list[tuple[str, list[str], int, str, str]] = []

    if deep:
        # Step 1: fast parallel TCP sweep across all DEEP_SCAN_PORTS on online nodes
        sweep_jobs: list[tuple[str, str, int]] = []
        known_ports_by_node: dict[str, set[int]] = {}
        online_ips: dict[str, list[str]] = {}
        for node in nodes:
            if not isinstance(node, dict):
                continue
            nid = str(node.get("id") or "")
            if not nid:
                continue
            node_by_id[nid] = node
            for prev_svc in node.get("services") or []:
                if isinstance(prev_svc, dict) and isinstance(prev_svc.get("port"), int) and isinstance(prev_svc.get("ok"), bool):
                    prev_state[(nid, prev_svc["port"])] = prev_svc["ok"]
            if node.get("online") is not True:
                continue
            ips = _addresses(node)
            if not ips:
                continue
            online_ips[nid] = ips
            p_set: set[int] = set()
            for raw_p in node.get("ports") or []:
                try:
                    p_set.add(int(raw_p))
                except (TypeError, ValueError):
                    continue
            known_ports_by_node[nid] = p_set
            candidate_ports = sorted(set(DEEP_SCAN_BY_PORT.keys()) | p_set)
            for p in candidate_ports:
                sweep_jobs.extend((nid, ip, p) for ip in ips)

        open_by_node: dict[str, set[int]] = {}
        if sweep_jobs:
            sweep_workers = min(64, max(1, len(sweep_jobs)))
            with concurrent.futures.ThreadPoolExecutor(max_workers=sweep_workers) as pool:
                fut_map = {
                    pool.submit(_tcp_port_open, ip, p, 0.45): (nid, p)
                    for nid, ip, p in sweep_jobs
                }
                for fut in concurrent.futures.as_completed(fut_map):
                    nid, p = fut_map[fut]
                    try:
                        if fut.result():
                            open_by_node.setdefault(nid, set()).add(p)
                    except Exception:
                        pass

        # Step 2: update node['ports'] with newly discovered open ports & queue HTTP/HTTPS/TCP probes
        for nid, ips in online_ips.items():
            node = node_by_id[nid]
            found_open = open_by_node.get(nid, set())
            if found_open:
                merged_ports = sorted(known_ports_by_node.get(nid, set()) | found_open)
                node["ports"] = merged_ports
            # Probe every open port (plus any previously-up priority port so down transitions still trigger)
            prev_up_ports = {p for (n_id, p), was_ok in prev_state.items() if n_id == nid and was_ok}
            probe_ports = sorted(found_open | prev_up_ports)
            if not probe_ports:
                node.pop("services", None)
                continue
            for p in probe_ports:
                name, proto = DEEP_SCAN_BY_PORT.get(p) or SERVICE_BY_PORT.get(p) or (f"TCP :{p}", "tcp")
                tasks.append((nid, ips, p, name, proto))
    else:
        for node in nodes:
            if not isinstance(node, dict):
                continue
            nid = str(node.get("id") or "")
            if not nid:
                continue
            node_by_id[nid] = node

            for prev_svc in node.get("services") or []:
                if isinstance(prev_svc, dict) and isinstance(prev_svc.get("port"), int) and isinstance(prev_svc.get("ok"), bool):
                    prev_state[(nid, prev_svc["port"])] = prev_svc["ok"]

            if node.get("online") is not True:
                continue

            ips = _addresses(node)
            if not ips:
                continue

            raw_ports = node.get("ports") or []
            port_set: set[int] = set()
            for raw_p in raw_ports:
                try:
                    port_set.add(int(raw_p))
                except (TypeError, ValueError):
                    continue

            # Those the last check knew stay in the list, also the ones that only the deep scan looks for. One that was up is
            # asked even when a scan no longer finds its port: that is how a service that stopped gets noticed.
            known = {p for (n_id, p), was_ok in prev_state.items() if n_id == nid and (was_ok or p in port_set)}
            selected = [p for p, _, _ in SERVICE_PRIORITY if p in port_set or p in known]
            selected += sorted(known - set(selected))
            if not selected:
                node.pop("services", None)
                continue

            for port in selected:
                name, proto = SERVICE_BY_PORT.get(port) or DEEP_SCAN_BY_PORT.get(port) or (f"TCP :{port}", "tcp")
                tasks.append((nid, ips, port, name, proto))

    results_by_node: dict[str, list[dict[str, Any]]] = {}

    def ask(some: list[tuple[str, list[str], int, str, str]], wait_sec: float) -> dict[tuple[str, int], dict[str, Any]]:
        found: dict[tuple[str, int], dict[str, Any]] = {}
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(24, len(some))) as pool:
            for fut in concurrent.futures.as_completed([pool.submit(_probe_service, t[0], *t[1:], wait_sec, checked_at) for t in some]):
                try:
                    nid, svc = fut.result()
                    found[(nid, int(svc["port"]))] = svc
                except Exception:
                    pass
        return found

    if tasks:
        found = ask(tasks, timeout_sec)
        # One lost answer is not a service that is down: what was up is asked once more, with more time.
        doubtful = [t for t in tasks if prev_state.get((t[0], t[2])) and not found.get((t[0], t[2]), {"ok": True})["ok"]]
        if doubtful:
            time.sleep(RETRY_AFTER)
            found.update(ask(doubtful, timeout_sec * 2))
        for (nid, _port), svc in found.items():
            results_by_node.setdefault(nid, []).append(svc)

    priority_rank = {port: idx for idx, (port, _, _) in enumerate(SERVICE_PRIORITY)}
    checked = 0
    up = 0
    down = 0
    down_transitions: list[dict[str, Any]] = []
    up_transitions: list[dict[str, Any]] = []

    for nid, svc_list in results_by_node.items():
        svc_list.sort(key=lambda s: priority_rank.get(int(s["port"]), 999))
        node = node_by_id[nid]
        node["services"] = svc_list
        for svc in svc_list:
            checked += 1
            up, down = (up + 1, down) if svc["ok"] else (up, down + 1)
            if prev_state.get((nid, int(svc["port"])), svc["ok"]) is not svc["ok"]:
                (up_transitions if svc["ok"] else down_transitions).append({
                    "nodeId": nid,
                    "label": str(node.get("label") or nid),
                    "name": svc["name"],
                    "port": svc["port"],
                })

    expiring_tls: list[dict[str, Any]] = []
    for nid, node in node_by_id.items():
        for svc in (node.get("services") or []):
            days = svc.get("certDaysLeft")
            if isinstance(days, int) and days < 14:
                expiring_tls.append({
                    "nodeId": nid,
                    "label": str(node.get("label") or nid),
                    "name": str(svc.get("name") or svc.get("port")),
                    "port": int(svc.get("port") or 443),
                    "tlsDaysLeft": days,
                })

    duration_ms = int((time.monotonic() - t0) * 1000)
    return {
        "checked": checked,
        "up": up,
        "down": down,
        "durationMs": duration_ms,
        "downTransitions": down_transitions,
        "upTransitions": up_transitions,
        "expiringTls": expiring_tls,
    }


def expiry_text(what: str, days: int) -> str:
    """The text of an alert about a certificate or a domain."""
    return f"{what} expired {-days}d ago" if days < 0 else f"{what} expires in {days}d"


def tell_changes(res: dict[str, Any], hist: HistoryStore, notify: Callable[..., Any], now_iso: str) -> None:
    """Writes what a check found out in the history and sends the alerts."""
    for kind, key, event, alert in (("service_down", "downTransitions", "unreachable", "went down"), ("service_up", "upTransitions", "answers again", "is back")):
        for tr in res.get(key) or []:
            hist.add_event(kind, tr["nodeId"], tr["label"], f"{tr['name']} (:{tr['port']}) {event}", now_iso, persist=False)
            notify(kind, tr["nodeId"], tr["label"], f"Service {tr['name']} (:{tr['port']}) on {tr['label']} {alert}", now_iso)
    for exp in res.get("expiringTls") or []:
        notify("tls_expiring", exp["nodeId"], exp["label"], expiry_text(f"TLS certificate for {exp['name']} (:{exp['port']})", exp["tlsDaysLeft"]), now_iso)


def _put_services(topo: dict[str, Any], probed: dict[str, Any]) -> None:
    """Puts what a check found on the map as it is now."""
    seen = {str(n.get("id")): n for n in probed.get("nodes") or [] if isinstance(n, dict)}
    for n in topo.get("nodes") or []:
        src = seen.get(str(n.get("id"))) if isinstance(n, dict) else None
        if src is None:
            continue
        if "services" in src:
            n["services"] = src["services"]
        else:
            n.pop("services", None)
        extra = [p for p in src.get("ports") or [] if p not in (n.get("ports") or [])]
        if extra:
            n["ports"] = sorted({*(n.get("ports") or []), *extra}, key=lambda p: int(p) if str(p).isdigit() else 0)


# ── HTTP Router table (modules/core/lannoc_router.py) ────────────────────────
# Sign-in and the admin check of the POST routes run in serve_map before the router.

def _route_service_check(req: Any) -> None:
    log, hist, notify = req.service("log"), req.service("history"), req.service("alerts").notify
    try:
        body = req.body(allow_empty=True)
        only = body.get("nodeIds")
        only = [str(x) for x in only if str(x).strip()] if isinstance(only, list) else None
        with req.service("scan_lock"):
            probed = req.topology()
        res = probe_topology_services(probed, deep=bool(body.get("deep")), node_ids=only)  # without the lock: a deep scan takes minutes
        with req.service("scan_lock"):
            topo = req.topology()
            _put_services(topo, probed)
            now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
            hist.record_service_latency(topo, now_iso)
            tell_changes(res, hist, notify, now_iso)
            if res.get("downTransitions") or res.get("upTransitions"):
                hist.flush()
            req.service("save_topology")(topo)
        log(f"Service check done in {res['durationMs']}ms: {res['checked']} probed ({res['up']} up, {res['down']} down)")
        req.send(200, {"ok": True, **{k: res[k] for k in ("checked", "up", "down", "durationMs")}, "topology": topo})
    except Exception as exc:
        log(f"Service check error: {exc}")
        req.send(500, error_answer(exc, "service-check"))


def _route_discover(req: Any) -> None:
    from lannoc_ops import discover_ssdp_services  # here: lannoc_ops imports from this area
    try:
        req.send(200, {"ok": True, "found": discover_ssdp_services(1.5)})
    except Exception as exc:
        req.send(200, {"found": [], **error_answer(exc, "discover-services")})


ROUTES = [
    ("POST", "/api/service-check", _route_service_check, None),
    ("POST", "/api/discover-services", _route_discover, None),
]
