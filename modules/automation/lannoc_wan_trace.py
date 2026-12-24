"""Traceroute from the server to an address on the internet, with the hop where the delay jumps."""
from __future__ import annotations

import ipaddress
import platform
import re
import socket
import subprocess
from pathlib import Path
from typing import Any

from lannoc_common import KeyedError, now_iso, read_json, write_json

_LAN = tuple(ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16", "fc00::/7", "fe80::/10"))
_CGNAT = ipaddress.ip_network("100.64.0.0/10")
_TARGET_RE = re.compile(r"[A-Za-z0-9:][A-Za-z0-9.:-]{0,119}")


def _hop_ip(rest: str) -> str:
    for word in rest.split():
        word = word.strip("()[]").split("%")[0]
        if "." in word or ":" in word:
            try:
                return str(ipaddress.ip_address(word))
            except ValueError:
                pass
    return "*"


def _parse_hops(text: str) -> list[dict[str, Any]]:
    hops = []
    for line in text.splitlines():
        m = re.match(r"^\s*(\d+)\s+(.*)$", line)
        if not m:
            continue
        rtts, lost = [float(x) for x in re.findall(r"(\d+(?:\.\d+)?)\s*ms", m.group(2))], m.group(2).split().count("*")
        hops.append({"hop": int(m.group(1)), "ip": _hop_ip(m.group(2)), "rtt_ms": round(sum(rtts) / len(rtts), 2) if rtts else 0.0,
                     "loss_pct": round(100.0 * lost / (lost + len(rtts)), 1) if lost + len(rtts) else 100.0})
    return hops


def _classify_hop(idx: int, ip: str, target_ip: str, inside: bool = False) -> str:
    """inside: the target has a private address, so the private addresses on the way are your own network."""
    if not ip or ip == "*":
        return "timeout"
    if ip == target_ip:
        return "Destination"
    addr = ipaddress.ip_address(ip)
    if addr in _CGNAT:
        return "ISP-CGNAT"
    if any(addr in net for net in _LAN):
        return "LAN" if inside or idx <= 2 else "ISP-CGNAT"
    return "ISP First Hop" if idx <= 3 else "IXP / Transit"


def _trace(target: str, max_hops: int) -> tuple[str, str]:
    """(output, what went wrong). A trace that takes too long keeps the hops it has."""
    if platform.system().lower().startswith("win"):
        cmd = ["tracert", "-d", "-h", str(max_hops), "-w", "800", target]
    else:
        cmd = ["traceroute", "-n", "-q", "2", "-m", str(max_hops), "-w", "1", target]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=45)
        return p.stdout or "", (p.stderr or "").strip()[-200:]
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout or b""
        return out.decode("utf-8", "replace") if isinstance(out, bytes) else out, "timed out"


def trace_hops(target: str, max_hops: int) -> tuple[list[dict[str, Any]], str]:
    """The hops on the way to an address, and the output they were read from. KeyedError when there are none."""
    try:
        text, problem = _trace(target, max_hops)
    except OSError as exc:
        raise KeyedError("traceErrTool", "The traceroute program is not installed on the server.") from exc
    hops = _parse_hops(text)
    if not hops:
        raise KeyedError("traceErrNoHops", f"The traceroute found no hops. {problem}".strip())
    return hops, text


def run_wan_traceroute(data_dir: Path, target: str = "1.1.1.1", max_hops: int = 12, synthetic_hops: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    tgt = str(target or "").strip()
    if not _TARGET_RE.fullmatch(tgt):
        return {"ok": False, "error_key": "traceErrTarget", "error": "Give a host name or an IP address."}
    if isinstance(synthetic_hops, list):
        hops = [{"hop": i, "ip": str(h.get("ip") or "*"), "rtt_ms": round(float(h.get("rtt_ms") or 0.0), 2), "loss_pct": round(float(h.get("loss_pct") or 0.0), 1)}
                for i, h in enumerate(synthetic_hops, 1)]
        text = ""
    else:
        try:
            socket.getaddrinfo(tgt, None)
        except (OSError, UnicodeError):
            return {"ok": False, "error_key": "traceErrName", "error_params": {"name": tgt}, "error": f"No address was found for {tgt}."}
        hops, text = trace_hops(tgt, max(3, min(20, int(max_hops))))
    try:
        target_ip = str(ipaddress.ip_address(tgt))
    except ValueError:  # a name: the first line of the output says its address
        target_ip = next((ip for ip in (_hop_ip(ln) for ln in text.splitlines()[:3] if not re.match(r"^\s*\d+\s", ln)) if ip != "*"), "")

    inside = bool(target_ip) and any(ipaddress.ip_address(target_ip) in net for net in _LAN)
    # The delay jumps at a hop when it and all the hops after it are slower by 30 ms or more. A single slow hop is a
    # router that takes its time to answer traceroute; the traffic passing through it is not slowed down.
    prev_rtt, bottleneck = 0.0, None
    for i, h in enumerate(hops):
        h["segment"] = _classify_hop(h["hop"], h["ip"], target_ip, inside)
        after = min((x["rtt_ms"] for x in hops[i:] if x["rtt_ms"] > 0), default=0.0)
        h["spike"] = h["rtt_ms"] > 0 and prev_rtt > 0 and after - prev_rtt >= 30.0
        bottleneck = bottleneck or (h if h["spike"] else None)
        prev_rtt = h["rtt_ms"] or prev_rtt
    res = {"ok": True, "target": tgt, "traced_at": now_iso(), "hop_count": len(hops), "reached": any(h["segment"] == "Destination" for h in hops),
           "bottleneck": bottleneck, "hops": hops}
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
    req.send_result(run_wan_traceroute(req.data_dir, target=str(body.get("target", "1.1.1.1") or ""), max_hops=int(body.get("max_hops") or 12)))


ROUTES = [
    ("GET",  "/api/v62/wan-trace/last", _route_last, None),
    ("POST", "/api/v62/wan-trace/run",  _route_run, None),
]
