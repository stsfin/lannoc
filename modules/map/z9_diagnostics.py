#!/usr/bin/env python3
"""
Network diagnostics helpers for Z9 Control Center:
ICMP ping burst, parallel TCP port scan, TLS cert inspection,
traceroute, HTTP throughput check, and reverse DNS lookup.
"""

from __future__ import annotations

import concurrent.futures
import http.client
import math
import re
import socket
import ssl
import subprocess
import sys
import time
import urllib.request
from typing import Any

from business_mode import get_session_user
from z9_cert_info import decode_certificate
from z9_common import KeyedError, no_permission, open_url, validate_ip, url_host
from z9_router import error_answer

DIAG_PORTS: tuple[int, ...] = (
    21, 22, 23, 25, 53, 80, 111, 139, 443, 445, 515, 548, 631,
    1883, 3000, 3389, 5000, 8000, 8008, 8080, 8123, 8443, 9000, 9090, 9100, 32400,
)
DIAG_PORT_SET = frozenset(DIAG_PORTS)
PING_RTT_RE = re.compile(r"time[=<]([0-9.]+)\s*ms", re.IGNORECASE)
# Windows writes the word for "time" and the unit in its own language, but always the time right before TTL.
_WIN_RTT_RE = re.compile(r"[=<]\s*(\d+(?:[.,]\d+)?)\s*[^\d\s=]{1,6}\s+TTL=", re.IGNORECASE)
_WIN_RTT6_RE = re.compile(r"[=<]\s*(\d+(?:[.,]\d+)?)")
_SAMPLE_MIN, _SAMPLE_MAX = 200_000, 16_000_000  # bytes: less says how fast the device answers, not how fast the network is


def run_ping_burst(
    ip: str,
    *,
    count: int = 5,
    timeout_sec: int = 1,
    interval_sec: float = 0.2,
) -> dict[str, Any]:
    """Run an ICMP ping burst using list-arg subprocess and compute latency + jitter stats."""
    safe_ip = validate_ip(ip)
    n, wait = max(1, int(count)), max(1, int(timeout_sec))
    windows = sys.platform == "win32"
    if sys.platform == "darwin" and ":" in safe_ip:  # a program of its own, without an option for the time to wait
        cmd = ["ping6", "-c", str(n), "-i", f"{max(0.2, float(interval_sec)):.1f}", safe_ip]
        proc_timeout = n * (wait + interval_sec) + 2.0
    elif windows:  # it has no option for the pause, which is a second
        cmd = ["ping", "-n", str(n), "-w", str(wait * 1000), safe_ip]
        proc_timeout = n * (wait + 1.0) + 2.0
    else:
        cmd = ["ping", "-c", str(n), "-W", str(wait), "-i", f"{max(0.2, float(interval_sec)):.1f}", safe_ip]
        proc_timeout = max(3.0, n * (wait + interval_sec) + 2.0)
    stdout_text = ""
    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            errors="replace",
            timeout=proc_timeout,
        )
        stdout_text = proc.stdout or ""
    except subprocess.TimeoutExpired as exc:
        if exc.stdout:
            stdout_text = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else str(exc.stdout)
    except OSError as exc:
        raise KeyedError("errNoProgram", "The program ping is not installed on the server that runs Z9 Control Center.", {"program": "ping"}) from exc

    rtts: list[float] = []
    for line in stdout_text.splitlines():
        # Windows shows no TTL for IPv6, but the line with the answer names the address.
        m = (_WIN_RTT6_RE.search(line) if safe_ip in line.lower() else None) if windows and ":" in safe_ip else _WIN_RTT_RE.search(line) if windows else PING_RTT_RE.search(line)
        if m:
            rtts.append(round(float(m.group(1).replace(",", ".")), 2))

    sent = n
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
            cert_dict = decode_certificate(der)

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
                "issuer": issuer,
                "notBefore": not_before,
                "notAfter": not_after,
                "daysLeft": days_left,
                "selfSigned": self_signed,
                "sans": sans,
            }
        except (OSError, ValueError):
            continue
    return {"ok": True, "mode": "ssl", "ip": ip_norm, "found": False}


def _http_sample(ip: str, port: int) -> tuple[int, float, bool]:
    """(bytes, seconds, enough) of the web page at a port, asked again and again for about a second. A small page only shows
    how quickly the device answers, so it is not enough to tell the speed of the network."""
    total, first, t0 = 0, 0, time.monotonic()
    while total < _SAMPLE_MAX and time.monotonic() - t0 < 1.2:
        got = 0
        with open_url(urllib.request.Request(f"http://{url_host(ip)}:{port}/", headers={"Accept-Encoding": "identity"}), 2.0) as resp:
            while total + got < _SAMPLE_MAX and (chunk := resp.read(65536)):
                got += len(chunk)
        total, first = total + got, first or got
        if first < _SAMPLE_MIN:
            break
    return total, max(0.0005, time.monotonic() - t0), first >= _SAMPLE_MIN


def _speed(ip: str) -> dict[str, Any]:
    """The speed to a device: with iperf3 when it runs there, else from a web page of it that is big enough."""
    out: dict[str, Any] = {"ok": True, "mode": "speedtest", "ip": ip, "testedPort": None, "bytesRead": 0, "durationMs": 0, "mbps": None,
                           "iperf3Open": _scan_tcp_port(ip, 5201, 0.35) is not None}
    if out["iperf3Open"]:
        from z9_iperf3 import run_iperf3_test
        r = run_iperf3_test(ip, 5201, 3)
        if r.get("ok"):
            return {**out, "tool": "iperf3", "uploadMbps": r["uploadMbps"], "downloadMbps": r["downloadMbps"], "mbps": r["downloadMbps"]}
    for port in (80, 8080, 8123, 32400, 3000):  # not 9100: a printer prints what it is sent there
        if _scan_tcp_port(ip, port, 0.25) is None:
            continue
        try:
            size, secs, enough = _http_sample(ip, port)
        except (OSError, ValueError, http.client.HTTPException):  # an error page, a redirect, no HTTP
            continue
        if enough or out["testedPort"] is None:
            out.update({"testedPort": port, "bytesRead": size, "durationMs": max(1, int(secs * 1000))})
        if enough:
            return {**out, "tool": "http", "mbps": round(size * 8 / (secs * 1_000_000), 2)}
    return out


def run_diagnostics(raw_ip: Any, raw_mode: Any) -> dict[str, Any]:
    """Execute ping, parallel TCP port scan, reverse DNS, traceroute, SSL inspect, or throughput test."""
    ip_norm = validate_ip(raw_ip)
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
        from z9_wan_trace import trace_hops  # here: that area imports from this one
        hops = [{"hop": h["hop"], "ip": h["ip"], "rttMs": h["rtt_ms"] if h["loss_pct"] < 100 else None} for h in trace_hops(ip_norm, 15)[0]]
        return {"ok": True, "mode": "traceroute", "ip": ip_norm, "hops": hops}

    if mode == "speedtest":
        return _speed(ip_norm)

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


# ── HTTP Router table (modules/core/z9_router.py) ────────────────────────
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
        if save_ports and not req.service("admin_token_valid")(req.headers.get("X-Z9-Token")):
            usr = get_session_user(req.settings(), req.headers.get("X-Z9-Token"))
            if usr is None:
                req.send(401, {"ok": False, "locked": True, "error_key": "authLoginRequired", "error": "Sign in first."})
                return
            if "map:write" not in usr["permissions"]:
                req.send(403, no_permission("map:write"))
                return
        res = run_diagnostics(body.get("ip"), mode)
        node_id = str(body.get("nodeId") or "").strip()
        if save_ports and node_id:
            topo = _save_ports(req, node_id, res["openPorts"])
            if topo is not None:
                res["topology"] = topo
        req.send(200, res)
    except ValueError as exc:  # a malformed JSON body too
        req.send(400, error_answer(exc, "diagnostics"))
    except Exception as exc:
        req.service("log")(f"Diagnostics error: {exc}")
        req.send(500, error_answer(exc, "diagnostics"))


ROUTES = [
    ("POST", "/api/diagnostics", _route_diagnostics, None),
]
