#!/usr/bin/env python3
"""
Network diagnostics helpers for Z9 Control Center:
strict IPv4 validation, ICMP ping burst, parallel TCP port scan, TLS cert inspection,
traceroute, HTTP throughput check, and reverse DNS lookup.
Extracted from modules/automation/lannoc_ops.py (zero-dependency Python 3.12 stdlib).
"""

from __future__ import annotations

import concurrent.futures
import ipaddress
import math
import os
import re
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.request
from typing import Any

DIAG_PORTS: tuple[int, ...] = (
    21, 22, 23, 25, 53, 80, 111, 139, 443, 445, 515, 548, 631,
    1883, 3000, 3389, 5000, 8000, 8008, 8080, 8123, 8443, 9000, 9090, 9100, 32400,
)
DIAG_PORT_SET = frozenset(DIAG_PORTS)
PING_RTT_RE = re.compile(r"time[=<]([0-9.]+)\s*ms", re.IGNORECASE)


def validate_ipv4(raw_ip: Any) -> str:
    """Strictly validate an IPv4 address string and return canonical dotted-quad text."""
    if not isinstance(raw_ip, str):
        raise ValueError("Valid IPv4 address string is required")
    cleaned = raw_ip.strip()
    if not cleaned:
        raise ValueError("Valid IPv4 address string is required")
    addr = ipaddress.IPv4Address(cleaned)
    return str(addr)


def run_ping_burst(
    ip: str,
    *,
    count: int = 5,
    timeout_sec: int = 1,
    interval_sec: float = 0.2,
) -> dict[str, Any]:
    """Run an ICMP ping burst using list-arg subprocess and compute latency + jitter stats."""
    safe_ip = validate_ipv4(ip)
    cmd = [
        "ping",
        "-c", str(max(1, int(count))),
        "-W", str(max(1, int(timeout_sec))),
        "-i", f"{max(0.2, float(interval_sec)):.1f}",
        safe_ip,
    ]
    proc_timeout = max(3.0, count * (timeout_sec + interval_sec) + 2.0)
    stdout_text = ""
    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=proc_timeout,
        )
        stdout_text = proc.stdout or ""
    except subprocess.TimeoutExpired as exc:
        if exc.stdout:
            stdout_text = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else str(exc.stdout)
    except OSError as exc:
        raise RuntimeError(f"Failed to execute ping: {exc}") from exc

    rtts: list[float] = []
    for line in stdout_text.splitlines():
        m = PING_RTT_RE.search(line)
        if m:
            rtts.append(round(float(m.group(1)), 2))

    sent = max(1, int(count))
    received = len(rtts)
    loss_pct = round(max(0.0, ((sent - received) / sent) * 100.0), 1)
    if rtts:
        min_ms: float | None = round(min(rtts), 2)
        max_ms: float | None = round(max(rtts), 2)
        avg_ms: float | None = round(sum(rtts) / len(rtts), 2)
        if len(rtts) >= 2:
            diffs = [abs(rtts[i] - rtts[i - 1]) for i in range(1, len(rtts))]
            jitter_ms: float | None = round(sum(diffs) / len(diffs), 2)
        else:
            jitter_ms = 0.0
    else:
        min_ms = None
        max_ms = None
        avg_ms = None
        jitter_ms = None

    return {
        "ip": safe_ip,
        "sent": sent,
        "received": received,
        "lossPct": loss_pct,
        "minMs": min_ms,
        "avgMs": avg_ms,
        "maxMs": max_ms,
        "jitterMs": jitter_ms,
        "rtts": rtts,
    }


def _scan_tcp_port(ip: str, port: int, timeout_sec: float = 0.45) -> int | None:
    try:
        with socket.create_connection((ip, port), timeout=timeout_sec):
            return port
    except OSError:
        return None


def _inspect_tls_cert(ip_norm: str) -> dict[str, Any]:
    """Connect to common HTTPS ports on ip_norm and decode the X.509 certificate (including self-signed)."""
    ports_to_try = (443, 8443, 8006, 9443, 6443, 5001, 3000)
    last_err = ""
    for port in ports_to_try:
        try:
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            with socket.create_connection((ip_norm, port), timeout=2.0) as sock:
                with ctx.wrap_socket(sock, server_hostname=ip_norm) as ssock:
                    der = ssock.getpeercert(binary_form=True)
                    tls_ver = ssock.version() or "TLS"
                    cipher_info = ssock.cipher()
                    cipher = cipher_info[0] if cipher_info else ""
            if not der:
                continue
            cert_dict: dict[str, Any] = {}
            pem = ssl.DER_cert_to_PEM_cert(der)
            tmp_path = ""
            try:
                with tempfile.NamedTemporaryFile("w", suffix=".pem", delete=False, encoding="utf-8") as tf:
                    tf.write(pem)
                    tmp_path = tf.name
                cert_dict = ssl._ssl._test_decode_cert(tmp_path) or {}
            finally:
                if tmp_path:
                    try:
                        os.unlink(tmp_path)
                    except OSError:
                        pass

            def _flat_name(tuples: Any) -> str:
                parts: list[str] = []
                for rdn in (tuples or ()):
                    for k, v in (rdn or ()):
                        if k in ("commonName", "organizationName"):
                            parts.append(str(v))
                return " / ".join(dict.fromkeys(parts)) if parts else ""

            subject = _flat_name(cert_dict.get("subject"))
            issuer = _flat_name(cert_dict.get("issuer"))
            not_before = str(cert_dict.get("notBefore") or "")
            not_after = str(cert_dict.get("notAfter") or "")
            days_left: int | None = None
            if not_after:
                try:
                    exp_ts = ssl.cert_time_to_seconds(not_after)
                    days_left = int(math.floor((exp_ts - time.time()) / 86400.0))
                except Exception:
                    days_left = None
            sans = [str(v) for k, v in (cert_dict.get("subjectAltName") or ()) if k in ("DNS", "IP Address")][:12]
            self_signed = bool(subject and issuer and subject == issuer)
            return {
                "ok": True,
                "mode": "ssl",
                "ip": ip_norm,
                "found": True,
                "port": port,
                "tlsVersion": tls_ver,
                "cipher": cipher,
                "subject": subject or ip_norm,
                "issuer": issuer or "Unknown",
                "notBefore": not_before,
                "notAfter": not_after,
                "daysLeft": days_left,
                "selfSigned": self_signed,
                "sans": sans,
            }
        except Exception as exc:
            last_err = str(exc)
            continue
    return {
        "ok": True,
        "mode": "ssl",
        "ip": ip_norm,
        "found": False,
        "error": last_err or "No HTTPS/TLS service responded on standard ports (443, 8443, 8006, 9443, 6443, 5001)",
    }


def run_diagnostics(raw_ip: Any, raw_mode: Any) -> dict[str, Any]:
    """Execute ping, parallel TCP port scan, reverse DNS, traceroute, SSL inspect, or throughput test."""
    ip_norm = validate_ipv4(raw_ip)
    mode = str(raw_mode or "").strip().lower()
    if mode not in ("ping", "ports", "dns", "traceroute", "speedtest", "ssl"):
        raise ValueError("Invalid diagnostics mode (expected 'ping', 'ports', 'dns', 'traceroute', 'speedtest', or 'ssl')")

    if mode == "ssl":
        return _inspect_tls_cert(ip_norm)

    if mode == "ping":
        res = run_ping_burst(ip_norm, count=5, timeout_sec=1, interval_sec=0.2)
        return {"ok": True, "mode": "ping", **res}

    if mode == "ports":
        t0 = time.monotonic()
        open_ports: list[int] = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=len(DIAG_PORTS)) as pool:
            futures = [pool.submit(_scan_tcp_port, ip_norm, p, 0.45) for p in DIAG_PORTS]
            for fut in concurrent.futures.as_completed(futures):
                port_hit = fut.result()
                if port_hit is not None:
                    open_ports.append(port_hit)
        open_ports.sort()
        duration_ms = int((time.monotonic() - t0) * 1000)
        return {
            "ok": True,
            "mode": "ports",
            "ip": ip_norm,
            "openPorts": open_ports,
            "scannedCount": len(DIAG_PORTS),
            "durationMs": duration_ms,
        }

    if mode == "traceroute":
        cmd = ["traceroute", "-n", "-m", "15", "-w", "1", ip_norm] if sys.platform != "win32" else ["tracert", "-d", "-h", "15", "-w", "500", ip_norm]
        hops: list[dict[str, Any]] = []
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=14)
            for line in (proc.stdout or "").splitlines():
                m = re.match(r"^\s*(\d+)\s+(.*)$", line)
                if not m:
                    continue
                hop_num = int(m.group(1))
                rest = m.group(2).strip()
                ip_m = re.search(r"(\d{1,3}(?:\.\d{1,3}){3})", rest)
                rtt_m = re.search(r"(\d+(?:\.\d+)?)\s*ms", rest)
                hops.append({
                    "hop": hop_num,
                    "ip": ip_m.group(1) if ip_m else "*",
                    "rttMs": float(rtt_m.group(1)) if rtt_m else None,
                })
        except Exception:
            pass
        return {"ok": True, "mode": "traceroute", "ip": ip_norm, "hops": hops}

    if mode == "speedtest":
        iperf_open = _scan_tcp_port(ip_norm, 5201, 0.35) is not None
        tested_port = None
        mbps = None
        total_bytes = 0
        elapsed_ms = 0
        for p in (80, 8080, 8123, 9100, 32400, 3000):
            if _scan_tcp_port(ip_norm, p, 0.25) is None:
                continue
            tested_port = p
            t0 = time.monotonic()
            try:
                for _ in range(4):
                    req = urllib.request.Request(f"http://{ip_norm}:{p}/", method="GET")
                    with urllib.request.urlopen(req, timeout=1.5) as resp:
                        chunk = resp.read(262144)
                        total_bytes += len(chunk)
                dt = max(0.005, time.monotonic() - t0)
                elapsed_ms = int(dt * 1000)
                mbps = round((total_bytes * 8) / (dt * 1_000_000), 2)
                break
            except Exception:
                continue
        return {
            "ok": True,
            "mode": "speedtest",
            "ip": ip_norm,
            "testedPort": tested_port,
            "bytesRead": total_bytes,
            "durationMs": elapsed_ms,
            "mbps": mbps,
            "iperf3Open": iperf_open,
        }

    # mode == "dns"
    hostname = ""
    aliases: list[str] = []
    try:
        host, alias_list, _addrs = socket.gethostbyaddr(ip_norm)
        hostname = str(host or "")
        aliases = [str(a) for a in (alias_list or []) if a]
    except OSError:
        hostname = ""
        aliases = []
    return {
        "ok": True,
        "mode": "dns",
        "ip": ip_norm,
        "hostname": hostname,
        "aliases": aliases,
    }


# ── HTTP Router table (modules/core/lannoc_router.py) ────────────────────────
# Sign-in and the admin check of the POST routes run in serve_map before the router.

def _save_ports(req: Any, node_id: str, open_ports: list[int]) -> dict[str, Any] | None:
    """Puts the open ports on a device of the map, keeping the ones added by hand; the map, or None without such a device."""
    with req.service("scan_lock"):
        topo = req.topology()
        node = next((n for n in topo.get("nodes") or [] if isinstance(n, dict) and n.get("id") == node_id), None)
        if node is None:
            return None
        custom: set[int] = set()
        for raw in node.get("ports") or []:
            try:
                custom.add(int(raw))
            except (TypeError, ValueError):
                continue
        node["ports"] = sorted({p for p in custom if p not in DIAG_PORT_SET} | set(open_ports))
        req.service("save_topology")(topo)
        return topo


def _route_diagnostics(req: Any) -> None:
    try:
        body = req.http._read_json_body(allow_empty=False)
        if not isinstance(body, dict):
            req.send(400, {"ok": False, "error": "Invalid JSON body"})
            return
        mode = str(body.get("mode") or "").strip().lower()
        raw_save = body.get("savePorts")
        save_ports = mode == "ports" and (raw_save if isinstance(raw_save, bool) else str(raw_save or "").strip().lower() in ("1", "true", "yes", "on"))
        if save_ports and req.service("is_pin_enabled") and not req.service("admin_token_valid")(req.headers.get("X-LanMap-Token")):
            req.send(401, {"ok": False, "locked": True, "error": "Admin PIN required"})
            return
        res = run_diagnostics(body.get("ip"), mode)
        node_id = str(body.get("nodeId") or "").strip()
        if save_ports and node_id:
            topo = _save_ports(req, node_id, res["openPorts"])
            if topo is not None:
                res["topology"] = topo
        req.send(200, res)
    except ValueError as exc:  # a malformed JSON body too
        req.send(400, {"ok": False, "error": str(exc)})
    except Exception as exc:
        req.service("log")(f"Diagnostics error: {exc}")
        req.send(500, {"ok": False, "error": str(exc)})


ROUTES = [
    ("POST", "/api/diagnostics", _route_diagnostics, None),
]
