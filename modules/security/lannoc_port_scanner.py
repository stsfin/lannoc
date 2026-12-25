"""Deep / Slow TCP port scanner (1-65535 with background job tracking)."""
from __future__ import annotations

import concurrent.futures
import secrets
import socket
import threading
import time
from http import HTTPStatus
from typing import Any

from lannoc_common import now_iso as _now_iso
from lannoc_common import validate_ipv4
from lannoc_diagnostics import _scan_tcp_port

_PORT_SCAN_LOCK = threading.Lock()
_PORT_SCAN_JOBS: dict[str, dict[str, Any]] = {}

_COMMON_PORT_NAMES = {
    21: "ftp", 22: "ssh", 23: "telnet", 25: "smtp", 53: "dns", 67: "dhcp",
    80: "http", 110: "pop3", 111: "rpcbind", 123: "ntp", 135: "msrpc",
    139: "netbios", 143: "imap", 161: "snmp", 389: "ldap", 443: "https",
    445: "smb", 514: "syslog", 548: "afp", 554: "rtsp", 631: "ipp",
    993: "imaps", 995: "pop3s", 1433: "mssql", 1883: "mqtt", 2049: "nfs",
    2375: "docker", 2376: "docker-tls", 3000: "web-3000", 3306: "mysql",
    3389: "rdp", 3493: "nut", 5000: "upnp/dsm", 5201: "iperf3", 5432: "postgres",
    5900: "vnc", 6379: "redis", 8000: "http-alt", 8006: "proxmox",
    8080: "http-proxy", 8123: "home-assistant", 8443: "https-alt",
    8883: "mqtts", 9000: "portainer", 9090: "cockpit", 9100: "node-exp/print",
    32400: "plex",
}


def _port_service_name(port: int) -> str:
    if port in _COMMON_PORT_NAMES:
        return _COMMON_PORT_NAMES[port]
    try:
        return socket.getservbyport(port, "tcp")
    except Exception:
        return ""


def start_deep_port_scan(raw_ip: Any, scan_profile: str = "deep") -> dict[str, Any]:
    """Start a background TCP port scan across 1..65535 (deep or slow/throttled)."""
    ip_norm = validate_ipv4(raw_ip)
    profile = str(scan_profile or "deep").strip().lower()
    if profile not in ("deep", "slow"):
        profile = "deep"

    job_id = secrets.token_hex(8)
    job = {
        "jobId": job_id,
        "ip": ip_norm,
        "profile": profile,
        "status": "running",
        "scanned": 0,
        "total": 65535,
        "percent": 0.0,
        "openPorts": [],
        "startedAt": _now_iso(),
        "durationMs": 0,
        "cancelled": False,
        "error": "",
    }
    with _PORT_SCAN_LOCK:
        if len(_PORT_SCAN_JOBS) > 20:
            oldest = sorted(_PORT_SCAN_JOBS.keys(), key=lambda k: _PORT_SCAN_JOBS[k].get("startedAt", ""))[:5]
            for k in oldest:
                _PORT_SCAN_JOBS.pop(k, None)
        _PORT_SCAN_JOBS[job_id] = job

    def _worker() -> None:
        t0 = time.monotonic()
        workers = 24 if profile == "slow" else 160
        timeout = 0.60 if profile == "slow" else 0.30
        batch_size = 512 if profile == "slow" else 2048
        try:
            for start_p in range(1, 65536, batch_size):
                with _PORT_SCAN_LOCK:
                    if job["cancelled"]:
                        job["status"] = "cancelled"
                        job["durationMs"] = int((time.monotonic() - t0) * 1000)
                        return
                end_p = min(65536, start_p + batch_size)
                batch_ports = range(start_p, end_p)
                hits: list[dict[str, Any]] = []
                with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
                    futs = [pool.submit(_scan_tcp_port, ip_norm, p, timeout) for p in batch_ports]
                    for fut in concurrent.futures.as_completed(futs):
                        res = fut.result()
                        if res is not None:
                            hits.append({"port": res, "service": _port_service_name(res)})
                with _PORT_SCAN_LOCK:
                    if hits:
                        job["openPorts"].extend(hits)
                        job["openPorts"].sort(key=lambda x: x["port"])
                    job["scanned"] = end_p - 1
                    job["percent"] = round((job["scanned"] / 65535.0) * 100.0, 1)
                    job["durationMs"] = int((time.monotonic() - t0) * 1000)
                if profile == "slow":
                    time.sleep(0.08)
            with _PORT_SCAN_LOCK:
                if not job["cancelled"]:
                    job["status"] = "done"
                    job["percent"] = 100.0
                    job["durationMs"] = int((time.monotonic() - t0) * 1000)
        except Exception as exc:
            with _PORT_SCAN_LOCK:
                job["status"] = "error"
                job["error"] = str(exc)
                job["durationMs"] = int((time.monotonic() - t0) * 1000)

    threading.Thread(target=_worker, daemon=True, name=f"deep-scan-{ip_norm}").start()
    return dict(job)


def get_deep_port_scan_status(job_id: str) -> dict[str, Any] | None:
    with _PORT_SCAN_LOCK:
        job = _PORT_SCAN_JOBS.get(str(job_id or ""))
        return dict(job) if job else None


def cancel_deep_port_scan(job_id: str) -> bool:
    with _PORT_SCAN_LOCK:
        job = _PORT_SCAN_JOBS.get(str(job_id or ""))
        if not job:
            return False
        job["cancelled"] = True
        if job["status"] == "running":
            job["status"] = "cancelled"
        return True


# ── HTTP routes (served through modules/core/lannoc_router.py) ──────────────

def route_status(req: Any) -> None:
    job = get_deep_port_scan_status(req.query("jobId"))
    if not job:
        req.send(HTTPStatus.NOT_FOUND, {"ok": False, "error": "Scan job not found"})
    else:
        req.send(HTTPStatus.OK, {"ok": True, **job})


def route_post(req: Any) -> None:
    body = req.body(allow_empty=True)
    if body.get("action") == "cancel":
        req.send(HTTPStatus.OK, {"ok": cancel_deep_port_scan(str(body.get("jobId") or ""))})
    else:
        job = start_deep_port_scan(body.get("ip", ""), str(body.get("profile") or "deep"))
        req.send(HTTPStatus.OK, {"ok": True, **job})


ROUTES = [
    ("GET", "/api/noc/deep-ports", route_status, None),
    ("POST", "/api/noc/deep-ports", route_post, None),
]
