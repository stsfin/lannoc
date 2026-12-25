"""The VLAN and NAT check (/api/v25/vlan-audit): port forwards to risky services, and devices in the wrong network."""
from __future__ import annotations

import re
from typing import Any

from lannoc_common import first_node_ip, node_ports

RISKY_PORTS: dict[int, tuple[str, str]] = {
    23: ("Telnet (cleartext)", "high"),
    445: ("SMB file sharing", "high"),
    3389: ("RDP remote desktop", "high"),
    2375: ("Unencrypted Docker API", "high"),
    5900: ("VNC remote desktop", "high"),
    21: ("FTP (cleartext)", "medium"),
    22: ("SSH remote shell", "medium"),
    3306: ("MySQL / MariaDB", "medium"),
    5432: ("PostgreSQL", "medium"),
    6379: ("Redis", "high"),
    27017: ("MongoDB", "high"),
    80: ("HTTP (unencrypted)", "low"),
    8080: ("HTTP Proxy / Admin", "low"),
}


def _port_spans(text: Any) -> list[tuple[int, int]]:
    """The ports of a forwarding rule: "443", "8000:8010", "5000-5010" or "80,443"."""
    spans = []
    for part in str(text or "").split(","):
        nums = [int(x) for x in re.findall(r"\d+", part)[:2]]
        if nums:
            spans.append((min(nums), max(nums)))
    return spans


def compute_vlan_and_nat_audit(topo: dict[str, Any], asus_telemetry: dict[str, Any] | None = None) -> dict[str, Any]:
    nodes = topo.get("nodes") if isinstance(topo.get("nodes"), list) else []
    vlan_groups: dict[str, list[dict[str, Any]]] = {}
    exposures: list[dict[str, Any]] = []

    for n in nodes:
        if not isinstance(n, dict):
            continue
        nid = str(n.get("id") or "")
        label = str(n.get("label") or nid)
        ip = first_node_ip(n)
        vlan = str(n.get("vlan") or "").strip()
        if not vlan:
            if ip and "." in ip:
                vlan = ".".join(ip.split(".")[:3]) + ".0/24"
            else:
                vlan = "Untagged"
        vlan_groups.setdefault(vlan, []).append({
            "id": nid,
            "label": label,
            "ip": ip,
            "category": str(n.get("category") or "unknown"),
            "online": n.get("online") is not False,
        })

        # Check open ports on each device for high/medium risk services
        for p in node_ports(n):
            if p in RISKY_PORTS:
                desc, risk = RISKY_PORTS[p]
                exposures.append({
                    "source": "lan-port",
                    "device": label,
                    "ip": ip,
                    "port": p,
                    "service": desc,
                    "risk": risk,
                })

    # Include router port-forwards if available in telemetry
    pf_list = []
    if isinstance(asus_telemetry, dict):
        pf_list = asus_telemetry.get("portForwards") or asus_telemetry.get("vts_rulelist") or []
    if isinstance(pf_list, list):
        for pf in pf_list:
            if not isinstance(pf, dict):
                continue
            ext_raw = str(pf.get("extPort") or pf.get("port") or "").strip()
            ext_digits = re.match(r"\d+", ext_raw)
            ext_p = int(ext_digits.group(0)) if ext_digits else 0
            int_ip = str(pf.get("intIp") or pf.get("ip") or pf.get("targetIp") or "")
            name = str(pf.get("name") or pf.get("desc") or f"NAT :{ext_p}")
            # What the internet reaches is the port on the device, whatever number it has outside.
            opened = [RISKY_PORTS[p] for p in RISKY_PORTS if any(lo <= p <= hi for lo, hi in _port_spans(pf.get("intPort")) or _port_spans(ext_raw))]
            dangerous = next((what for what, risk in opened if risk == "high"), "")
            exposures.append({
                "source": "nat-forward",
                "device": name,
                "ip": int_ip,
                "port": ext_p,
                "service": f"WAN NAT → :{ext_p}" + (f" · {dangerous}" if dangerous else ""),
                "risk": "high" if dangerous else "medium",
            })

    risk_rank = {"high": 0, "medium": 1, "low": 2}
    exposures.sort(key=lambda x: (risk_rank.get(x["risk"], 3), x["port"]))

    vlans = [
        {
            "name": k,
            "count": len(v),
            "online": sum(1 for d in v if d["online"]),
            "devices": v[:50],
        }
        for k, v in sorted(vlan_groups.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    ]
    return {
        "ok": True,
        "vlans": vlans,
        "exposures": exposures[:80],
        "highRiskCount": sum(1 for e in exposures if e["risk"] == "high"),
        "mediumRiskCount": sum(1 for e in exposures if e["risk"] == "medium"),
    }


def _route_vlan_audit(req: Any) -> None:
    topo = req.topology()
    req.send(200, compute_vlan_and_nat_audit(topo, (topo.get("meta") or {}).get("router")))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET", "/api/v25/vlan-audit", _route_vlan_audit, None),
]
