"""A speed test to a device with iperf3 (/api/v24/perf/iperf3)."""
from __future__ import annotations

import json
import os
import re
import shutil
import socket
import subprocess
import time
from typing import Any

from lannoc_common import number_between

_HOST_RE = r"[A-Za-z0-9][A-Za-z0-9.:_-]{0,252}"  # never starts with "-": a program would read that as an option


def run_iperf3_test(target_ip: str, port: int = 5201, duration: int = 5) -> dict[str, Any]:
    """Measures the speed to an iperf3 server and back, one after the other. Without iperf3: only whether the port answers."""
    ip = str(target_ip or "").strip()
    if not ip:
        return {"ok": False, "error": "Target IP is required"}
    if not re.fullmatch(_HOST_RE, ip):
        return {"ok": False, "error": "Invalid target IP or hostname"}
    bin_path = shutil.which("iperf3")
    if bin_path:
        def one_way(*flags: str) -> dict[str, Any]:
            proc = subprocess.run([bin_path, "-c", ip, "-p", str(port), "-t", str(duration), "-J", *flags], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  text=True, timeout=duration + 10, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0)
            data = json.loads(proc.stdout) if proc.stdout.strip() else {}
            if proc.returncode != 0 or data.get("error"):
                raise RuntimeError(data.get("error") or proc.stderr.strip() or f"iperf3 exited {proc.returncode}")
            return data.get("end") or {}

        def mbps(end: dict[str, Any]) -> float:  # what arrived, not what was sent off
            return round(float((end.get("sum_received") or {}).get("bits_per_second") or 0) / 1_000_000, 2)

        try:
            up = one_way()
            down = one_way("-R")  # the other end sends
            return {
                "ok": True,
                "tool": "iperf3",
                "target": ip,
                "port": port,
                "duration": duration,
                "uploadMbps": mbps(up),
                "downloadMbps": mbps(down),
                "retransmits": (up.get("sum_sent") or {}).get("retransmits"),
            }
        except Exception as exc:
            return {"ok": False, "tool": "iperf3", "target": ip, "port": port, "error": str(exc)}

    # Pure-Python TCP probe fallback when iperf3 binary is not installed
    t0 = time.monotonic()
    reachable = False
    rtt_ms = None
    try:
        with socket.create_connection((ip, port), timeout=2.0):
            reachable = True
            rtt_ms = round((time.monotonic() - t0) * 1000, 2)
    except OSError:
        pass
    return {
        "ok": False,
        "tool": "tcp-fallback",
        "target": ip,
        "port": port,
        "tcpReachable": reachable,
        "tcpRttMs": rtt_ms,
        "error": "iperf3 binary not installed on host (install iperf3 for full Mbps throughput tests)",
    }


def _route_iperf3(req: Any) -> None:
    body = req.body(allow_empty=True)
    req.send(200, run_iperf3_test(
        target_ip=str(body.get("target") or ""),
        port=int(number_between("port", body.get("port") or 5201, 1, 65535)),
        duration=int(number_between("duration", body.get("duration") or 5, 1, 15)),
    ))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("POST", "/api/v24/perf/iperf3",      _route_iperf3,           None),
]
