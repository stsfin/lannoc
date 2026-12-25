"""The health advisor (/api/v40/advisor): what on the network deserves a look, with a grade for what is exposed."""
from __future__ import annotations

from typing import Any

RISKY_PORTS = {
    23: "Telnet (cleartext)",
    445: "SMB exposed",
    3389: "RDP exposed",
    2375: "Unauthenticated Docker API",
    5900: "VNC exposed",
}


def build_health_advisor(saved: dict[str, Any], topology: dict[str, Any]) -> dict[str, Any]:
    nodes = (topology or {}).get("nodes") or []
    links = (topology or {}).get("links") or []
    findings: list[dict[str, Any]] = []
    risky_nodes: list[dict[str, Any]] = []
    score = 100

    # Link degree map for SPOF detection
    deg: dict[str, int] = {}
    for lk in links:
        a, b = str(lk.get("from") or ""), str(lk.get("to") or "")
        if a:
            deg[a] = deg.get(a, 0) + 1
        if b:
            deg[b] = deg.get(b, 0) + 1

    ip_seen: dict[str, list[str]] = {}
    for n in nodes:
        nid = str(n.get("id") or "")
        lbl = str(n.get("label") or n.get("name") or nid)
        ip_s = str(n.get("ip") or ((n.get("ips") or [""])[0])).strip()
        if ip_s and (n.get("online") or n.get("dhcpStatic")):
            ip_seen.setdefault(ip_s, []).append(lbl)

        node_risks: list[str] = []
        if n.get("unapproved"):
            score -= 6
            node_risks.append("Unapproved MAC")
            findings.append({
                "severity": "warn",
                "category": "Security",
                "title": f"Unapproved device: {lbl}",
                "detail": f"MAC {n.get('mac') or '?'} ({ip_s or 'no IP'}) has not been approved yet.",
                "nodeId": nid,
            })

        if n.get("critical") and n.get("online") is False:  # a device nobody has checked yet is not offline
            score -= 12
            findings.append({
                "severity": "high",
                "category": "Availability",
                "title": f"Critical device offline: {lbl}",
                "detail": f"{ip_s or nid} is marked critical and currently unreachable.",
                "nodeId": nid,
            })

        # Risky open ports
        # Scans store open ports in "ports"; older data used "openPorts".
        ports = sorted({int(p) for p in list(n.get("ports") or []) + list(n.get("openPorts") or []) if str(p).isdigit()})
        for p in ports:
            if p in RISKY_PORTS:
                score -= 5
                node_risks.append(f":{p} {RISKY_PORTS[p]}")
                findings.append({
                    "severity": "high" if p in (23, 2375) else "warn",
                    "category": "Attack Surface",
                    "title": f"Risky port :{p} on {lbl}",
                    "detail": f"{RISKY_PORTS[p]} detected on {ip_s or lbl}.",
                    "nodeId": nid,
                })

        if n.get("portForwards"):
            node_risks.append(f"{len(n['portForwards'])} WAN forward(s)")

        if n.get("category") in ("switch", "router") and deg.get(nid, 0) >= 4:
            # Single uplink heuristic
            findings.append({
                "severity": "info",
                "category": "Resilience (SPOF)",
                "title": f"Potential SPOF: {lbl} ({deg[nid]} links)",
                "detail": "Core switch/router connects 4+ devices; verify redundant uplink or UPS protection.",
                "nodeId": nid,
            })

        if node_risks:
            risky_nodes.append({"id": nid, "label": lbl, "ip": ip_s, "risks": node_risks})

    for ip_s, devs in ip_seen.items():
        if len(devs) > 1:
            score -= 8
            findings.append({
                "severity": "high",
                "category": "IPAM",
                "title": f"Duplicate IP conflict: {ip_s}",
                "detail": f"Assigned to multiple devices: {', '.join(devs[:4])}",
                "nodeId": "",
            })

    sec = (saved or {}).get("security") or {}
    bm = (saved or {}).get("businessMode") or {}
    if bm.get("enabled") and not sec.get("requireLogin", True):  # the login screen is on unless someone turned it off
        score -= 5
        findings.append({
            "severity": "info",
            "category": "Security",
            "title": "Business Mode active without Private Login Gate",
            "detail": "Enable 'Require Login Screen (Private Mode)' in Settings -> Security to block unauthenticated reads.",
            "nodeId": "",
        })

    score = max(0, min(100, score))
    grade = "A+" if score >= 95 else "A" if score >= 88 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 45 else "F"
    sev_order = {"high": 0, "warn": 1, "info": 2}
    findings.sort(key=lambda x: sev_order.get(x["severity"], 3))
    return {
        "ok": True,
        "score": score,
        "grade": grade,
        "findings": findings[:30],
        "findingCount": len(findings),
        "riskyNodes": risky_nodes[:25],
    }


def _route_advisor(req: Any) -> None:
    req.send(200, build_health_advisor(req.settings(), req.topology()))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET",  "/api/v40/advisor",            _route_advisor,            None),
]
