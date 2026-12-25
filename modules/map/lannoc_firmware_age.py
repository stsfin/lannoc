"""Devices whose system no longer gets updates (/api/noc/firmware-eol)."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from lannoc_common import first_node_ip

# Operating systems whose makers have stopped updating them for everybody (extended, paid support not counted).
_OLD_SYSTEMS = re.compile(
    r"windows (xp|vista|7|8|8\.1|10)\b|(windows )?server (2003|2008|2012)\b|centos( linux)?( release)? [5-8]\b"
    r"|ubuntu 1[0-9]\.|ubuntu 20\.04|debian( gnu/linux)? ([5-9]|1[01])\b")


def analyze_firmware_eol(data_dir: Path, topo: dict[str, Any]) -> dict[str, Any]:
    nodes = [n for n in (topo.get("nodes") or []) if isinstance(n, dict)]
    rows = []
    for n in nodes:
        fw = str(
            n.get("firmware")
            or n.get("fwVersion")
            or n.get("osVersion")
            or n.get("swVersion")
            or ""
        ).strip()
        model = str(n.get("model") or n.get("hardware") or "").strip()
        vendor = str(n.get("vendor") or "").strip()
        if not fw and not model and n.get("category") not in ("router", "switch", "ap", "server", "nas", "ups"):
            continue
        status = "unknown"
        note = ""
        if fw:
            status = "unlisted"  # says nothing about the version: Z9 only knows a short list of old ones
            fw_l = fw.lower()
            # Flag common legacy/EOL patterns
            if re.match(r"^6\.\d+", fw_l) and ("mikrotik" in vendor.lower() or "routeros" in model.lower() or "rb" in model.lower()):
                status = "outdated"
                note = "fwOldRouterOs"
            elif _OLD_SYSTEMS.search(fw_l):
                status = "outdated"
                note = "fwOldSystem"
        rows.append({
            "nodeId": n.get("id"),
            "label": n.get("label") or n.get("id"),
            "ip": first_node_ip(n),
            "vendor": vendor,
            "model": model,
            "firmware": fw,
            "status": status,
            "note": note,
        })
    return {"ok": True, "items": rows}


def _route_firmware_eol(req: Any) -> None:
    req.send(200, analyze_firmware_eol(req.data_dir, req.topology()))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET",  "/api/noc/firmware-eol",     _route_firmware_eol,     None),
]
