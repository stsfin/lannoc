"""The CVE radar (/api/v46/cve-radar): devices on the map beside a built-in list of known holes."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List

from lannoc_common import exact_now_iso, first_node_ip, load_nodes

# Numbers, products, versions and severity as the CVE registry (cve.org) and NVD give them, checked 2026-12-22.
# match: words that must stand in the device's name, vendor, model, type or system (any of them); port: or this open port;
# types: only these map categories; without: words that rule it out; fixed: versions from here on are not affected.
_ROUTERS = ("router", "gateway", "firewall", "ap", "mesh", "modem")
_OFFLINE_CVE_DB: List[Dict[str, Any]] = [
    {"cve": "CVE-2024-3080", "severity": "CRITICAL", "match": ("asus",), "types": _ROUTERS,
     "product": "ASUS ZenWiFi XT8, RT-AX88U, RT-AX58U, RT-AX57, RT-AC86U, RT-AC68U", "versions": "≤ 3.0.0.4.388_24609 (XT8), ≤ 3.0.0.4.388_24198 (RT-AX88U)"},
    {"cve": "CVE-2023-30799", "severity": "CRITICAL", "match": ("mikrotik", "routeros"), "without": ("swos",), "fixed": (6, 49, 7),
     "product": "MikroTik RouterOS", "versions": "< 6.49.7"},
    {"cve": "CVE-2024-6387", "severity": "HIGH", "match": ("openssh",), "port": 22, "without": ("mikrotik", "windows"),
     "product": "OpenSSH (Linux, glibc)", "versions": "8.5p1 – 9.7p1"},
    {"cve": "CVE-2024-38077", "severity": "CRITICAL", "match": ("windows server",),
     "product": "Windows Server (Remote Desktop Licensing)", "versions": "2019 < 17763.6054, 2022 < 20348.2582"},
    {"cve": "CVE-2023-28771", "severity": "CRITICAL", "match": ("zyxel",), "types": ("router", "gateway", "firewall"),
     "product": "Zyxel ZyWALL/USG, USG FLEX, ATP, VPN", "versions": "4.60 – 5.35"},
    {"cve": "CVE-2024-7261", "severity": "CRITICAL", "match": ("zyxel",), "types": ("ap", "mesh"),
     "product": "Zyxel NWA, WAC, WAX, WBE", "versions": "≤ 6.70, ≤ 7.00"},
    {"cve": "CVE-2024-11944", "severity": "HIGH", "match": ("truenas",), "without": ("scale",),
     "product": "TrueNAS CORE", "versions": "13.3-RELEASE"},
    {"cve": "CVE-2024-42505", "severity": "CRITICAL", "match": ("aruba",), "types": ("ap", "mesh"),
     "product": "HPE Aruba AOS", "versions": "8.10 ≤ 8.10.0.13, 8.12 ≤ 8.12.0.1, 10.4 ≤ 10.4.1.13, 10.6 ≤ 10.6.0.2"},
    {"cve": "CVE-2024-42028", "severity": "HIGH", "match": ("unifi network", "unifi controller", "unifi server"),
     "product": "UniFi Network Application", "versions": "≤ 8.4.62"},
    {"cve": "CVE-2017-12542", "severity": "CRITICAL", "match": ("ilo", "ilo4"), "without": ("ilo 5", "ilo5", "ilo 6", "ilo6"),
     "product": "HPE iLO 4", "versions": "< 2.53"},
    {"cve": "CVE-2024-21545", "severity": "HIGH", "match": ("proxmox", "pve"),
     "product": "Proxmox VE", "versions": "7 < 7.4-19, 8 < 8.2.7"},
]


def _has_word(hay: str, words: Any) -> bool:
    return any(re.search(rf"(?<![a-z0-9]){re.escape(w)}(?![a-z])", hay) for w in words)


def _advisory_applies(adv: Dict[str, Any], hay: str, category: str, ports: set, firmware: str) -> bool:
    if not (_has_word(hay, adv["match"]) or adv.get("port") in ports):
        return False
    if adv.get("types") and category not in adv["types"]:
        return False
    if _has_word(hay, adv.get("without", ())):
        return False
    have = re.search(r"\d+(?:\.\d+)+", firmware)
    if adv.get("fixed") and have and tuple(int(x) for x in have.group(0).split(".")) >= adv["fixed"]:
        return False  # the map knows the version, and it has the fix
    return True


def scan_cve_radar(topology_path: Path) -> Dict[str, Any]:
    """Advisories worth checking for the kinds of device on the map; a match does not mean the device is vulnerable."""
    nodes = load_nodes(topology_path)
    findings: List[Dict[str, Any]] = []
    for n in nodes:
        category = str(n.get("category") or "").lower()
        hay = " ".join(str(n.get(k) or "") for k in ("label", "vendor", "model", "category", "os")).lower()
        firmware = str(n.get("firmware") or n.get("fwVersion") or n.get("swVersion") or n.get("osVersion") or "")
        ports = {int(s["port"]) for s in (n.get("services") or []) if isinstance(s, dict) and str(s.get("port") or "").isdigit()}
        for adv in _OFFLINE_CVE_DB:
            if _advisory_applies(adv, hay, category, ports, firmware):
                ip = first_node_ip(n)
                findings.append({
                    "nodeId": n.get("id", ""),
                    "nodeLabel": n.get("label") or n.get("name") or ip or n.get("id") or "",
                    "ip": ip,
                    **{k: adv[k] for k in ("cve", "severity", "product", "versions")},
                    "url": f"https://www.cve.org/CVERecord?id={adv['cve']}",
                })
    findings.sort(key=lambda x: (x["severity"] != "CRITICAL", x["nodeLabel"]))
    return {
        "ok": True,
        "findings": findings[:80],
        "total": len(findings),
        "critical": sum(1 for f in findings if f["severity"] == "CRITICAL"),
        "high": sum(1 for f in findings if f["severity"] == "HIGH"),
        "listed": len(_OFFLINE_CVE_DB),
        "scannedNodes": len(nodes),
        "checkedAt": exact_now_iso(),
    }


def query_osv_advisories(
    package_name: str,
    version: str,
    ecosystem: str = "",
    settings: Dict[str, Any] | None = None,
    timeout: float = 6.0,
) -> Dict[str, Any]:
    """Query OSV.dev for known CVEs of a package version, gated by the Settings -> Security cveFeed switch."""
    from lannoc_external_lookups import lookup_allowed
    if not lookup_allowed(settings, "cveFeed"):
        return {"ok": False, "disabled": True, "error_key": "extLkDisabled", "error": "External CVE lookups are turned off in Settings.", "vulns": []}
    import json as _json
    import urllib.request
    pkg: Dict[str, Any] = {"name": str(package_name or "").strip()}
    if ecosystem:
        pkg["ecosystem"] = str(ecosystem).strip()
    payload: Dict[str, Any] = {"package": pkg}
    if version:
        payload["version"] = str(version).strip()
    req = urllib.request.Request(
        "https://api.osv.dev/v1/query",
        data=_json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "Z9-Control-Center"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = _json.loads(resp.read(262_144).decode("utf-8", "replace"))
        vulns = data.get("vulns") if isinstance(data, dict) and isinstance(data.get("vulns"), list) else []
        return {"ok": True, "source": "api.osv.dev", "vulns": vulns}
    except Exception as exc:
        return {"ok": False, "error": str(exc), "vulns": []}


def route_v46_cve_radar_get(req: Any) -> None:
    req.send(200, scan_cve_radar(req.topology_path()))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET", "/api/v46/cve-radar", route_v46_cve_radar_get, "audit"),
]
