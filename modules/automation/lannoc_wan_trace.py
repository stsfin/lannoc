"""Traceroute from the server to an address on the internet, with the hop where the delay jumps."""
from __future__ import annotations

import ipaddress
import platform
import re
import subprocess
from pathlib import Path
from typing import Any

from lannoc_common import now_iso, read_json, write_json


def _classify_hop(idx: int, ip: str, total: int) -> str:
    if not ip or ip == "*":
        return "timeout"
    try:
        addr = ipaddress.ip_address(ip)
        if addr.is_private or addr.is_link_local:
            return "LAN" if idx <= 2 else "ISP-CGNAT"
    except Exception:
        pass
    if idx == total:
        return "Destination"
    if idx <= 3:
        return "ISP First Hop"
    return "IXP / Transit"


def run_wan_traceroute(data_dir: Path, target: str = "1.1.1.1", max_hops: int = 12, synthetic_hops: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    tgt = re.sub(r"[^a-zA-Z0-9.:-]", "", str(target or "1.1.1.1"))[:120] or "1.1.1.1"
    hops: list[dict[str, Any]] = []
    if isinstance(synthetic_hops, list):
        raw_hops = synthetic_hops
        for i, h in enumerate(raw_hops, 1):
            ip = str(h.get("ip") or "*")
            rtt = float(h.get("rtt_ms") or 0.0)
            loss = float(h.get("loss_pct") or 0.0)
            hops.append({
                "hop": i,
                "ip": ip,
                "rtt_ms": round(rtt, 2),
                "loss_pct": round(loss, 1),
                "segment": _classify_hop(i, ip, len(raw_hops)),
                "spike": False,
            })
    else:
        is_win = platform.system().lower().startswith("win")
        cmd = ["tracert", "-d", "-h", str(max(3, min(20, int(max_hops)))), "-w", "800", tgt] if is_win else ["traceroute", "-n", "-m", str(max(3, min(20, int(max_hops)))), "-w", "1", tgt]
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=18)
            for ln in (p.stdout or "").splitlines():
                m = re.match(r"^\s*(\d+)\s+(.*)$", ln)
                if not m:
                    continue
                idx = int(m.group(1))
                rest = m.group(2)
                ip_m = re.search(r"(\d{1,3}(?:\.\d{1,3}){3})", rest)
                rtts = [float(x) for x in re.findall(r"(\d+(?:\.\d+)?)\s*ms", rest)]
                ip = ip_m.group(1) if ip_m else "*"
                rtt = round(sum(rtts) / len(rtts), 2) if rtts else 0.0
                loss = 100.0 if ip == "*" else 0.0
                hops.append({"hop": idx, "ip": ip, "rtt_ms": rtt, "loss_pct": loss, "segment": "", "spike": False})
        except Exception:
            pass
        for h in hops:
            h["segment"] = _classify_hop(h["hop"], h["ip"], len(hops))

    # Flag first hop where latency jumps by >= 30ms
    prev_rtt = 0.0
    bottleneck_hop = None
    for h in hops:
        if h["rtt_ms"] > 0:
            if prev_rtt > 0 and (h["rtt_ms"] - prev_rtt) >= 30.0:
                h["spike"] = True
                if bottleneck_hop is None:
                    bottleneck_hop = h
            prev_rtt = h["rtt_ms"]

    res = {
        "ok": True,
        "target": tgt,
        "traced_at": now_iso(),
        "hop_count": len(hops),
        "bottleneck": bottleneck_hop,
        "hops": hops,
    }
    write_json(data_dir / "v62_wan_trace.json", res)
    return res


def get_last_wan_traceroute(data_dir: Path) -> dict[str, Any]:
    raw = read_json(data_dir / "v62_wan_trace.json", {})
    return raw if isinstance(raw, dict) and raw.get("ok") else {"ok": True, "target": "", "hops": [], "hop_count": 0}


# --- routes --------------------------------------------------------------------------------------------------------

def _route_last(req: Any) -> None:
    req.send(200, get_last_wan_traceroute(req.data_dir))


def _route_run(req: Any) -> None:
    body = req.body()
    req.send_result(run_wan_traceroute(req.data_dir, target=str(body.get("target") or "1.1.1.1"), max_hops=int(body.get("max_hops") or 12)))


ROUTES = [
    ("GET",  "/api/v62/wan-trace/last", _route_last, None),
    ("POST", "/api/v62/wan-trace/run",  _route_run, None),
]
