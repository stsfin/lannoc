"""The ARP guard (/api/v42/arp-guard*): addresses that suddenly answer from another device."""
from __future__ import annotations

import platform
import re
import subprocess
from pathlib import Path
from typing import Any

from lannoc_common import clean_mac, node_ips, node_macs


def _parse_arp(text: str) -> list[dict[str, str]]:
    """The devices in the output of "arp -a" (Windows, Linux, macOS), "ip neigh" or /proc/net/arp; no groups or broadcasts."""
    rows: dict[str, str] = {}
    for line in str(text or "").splitlines():
        ip = re.search(r"\((\d{1,3}(?:\.\d{1,3}){3})\)", line) or re.search(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b", line)
        hw = re.search(r"(?<![\w:-])[0-9a-fA-F]{1,2}(?:[:-][0-9a-fA-F]{1,2}){5}(?![\w:-])", line)
        mac = clean_mac(":".join(x.zfill(2) for x in re.split("[:-]", hw.group(0)))) if hw else ""  # macOS writes 2:0:0:0:0:1
        if ip and mac and not int(mac[:2], 16) & 1:
            rows.setdefault(ip.group(1), mac)
    return [{"ip": ip, "mac": mac} for ip, mac in rows.items()]


def _read_arp_table() -> list[dict[str, str]]:
    cmds = [["arp", "-a"]] if platform.system() == "Windows" else [["ip", "-4", "neigh", "show"], ["arp", "-an"]]
    for cmd in cmds:
        try:
            rows = _parse_arp(subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=4).stdout)
        except (OSError, subprocess.SubprocessError):
            continue
        if rows:
            return rows
    try:
        return _parse_arp(Path("/proc/net/arp").read_text(encoding="utf-8"))
    except OSError:
        return []


def check_arp_dhcp_guard(saved: dict[str, Any], topology: dict[str, Any]) -> dict[str, Any]:
    """Compares the address table of the Z9 server with the approved baseline, or with the map until one is approved."""
    approved = (saved or {}).get("v42ArpBaseline")
    baseline: dict[str, list[str]] = {}
    if isinstance(approved, dict) and approved:
        baseline = {str(ip): [clean_mac(m) for m in str(macs).split(" / ") if clean_mac(m)] for ip, macs in approved.items()}
        baseline = {ip: macs for ip, macs in baseline.items() if macs}
    else:
        for n in (topology or {}).get("nodes") or []:
            for ip in node_ips(n) if node_macs(n) else ():
                baseline.setdefault(ip, []).extend(node_macs(n))

    live = _read_arp_table()
    alerts: list[dict[str, Any]] = []
    owners: dict[str, list[str]] = {}
    for row in live:
        ip, mac = row["ip"], row["mac"]
        owners.setdefault(mac, []).append(ip)
        if ip in baseline and mac not in baseline[ip]:
            alerts.append({"severity": "high", "type": "ARP_FLIP", "ip": ip, "expectedMac": " / ".join(baseline[ip]), "seenMac": mac})
    for mac, ips in owners.items():
        if len(ips) >= 4:
            alerts.append({"severity": "warn", "type": "MULTI_IP_MAC", "mac": mac, "count": len(ips), "ips": sorted(ips)[:6]})
    return {"ok": True, "baselineCount": len(baseline), "liveArpCount": len(live), "alerts": alerts}


def approve_arp_baseline(saved: dict[str, Any], topology: dict[str, Any]) -> dict[str, Any]:
    base = {ip: " / ".join(node_macs(n)) for n in (topology or {}).get("nodes") or [] if node_macs(n) for ip in node_ips(n)}
    base.update({row["ip"]: row["mac"] for row in _read_arp_table() if row["mac"] not in base.get(row["ip"], "")})
    saved["v42ArpBaseline"] = base
    return {"ok": True, "baselineCount": len(base)}


def _route_arp_guard(req: Any) -> None:
    saved = req.settings()
    req.send(200, check_arp_dhcp_guard(saved, req.topology()))


def _route_arp_guard_approve(req: Any) -> None:
    topo = req.topology()
    req.send(200, req.update_settings(lambda cur: approve_arp_baseline(cur, topo)))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET",  "/api/v42/arp-guard",          _route_arp_guard,          None),
    ("POST", "/api/v42/arp-guard/approve",  _route_arp_guard_approve,  None),
]
