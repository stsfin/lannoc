"""The power outage simulator (/api/v40/power-sim): what goes dark, and how long the batteries last."""
from __future__ import annotations

from typing import Any

from lannoc_common import number_between, to_float
from lannoc_rack_wol import load_rack_cabinets


def simulate_power_outage(topology: dict[str, Any], cabinets: list[dict[str, Any]], battery_wh: float = 450.0) -> dict[str, Any]:
    """Who stays on when the power goes, and for how long. The watts are those set in the Rack Designer; a device without
    them counts as a typical 25 W (server, NAS) or 12 W and is marked "estimated"."""
    nodes = (topology or {}).get("nodes") or []
    wh = number_between("wh", battery_wh, 1, 1_000_000)
    watts_by_node: dict[str, float] = {}
    for cab in cabinets or []:
        for sl in cab.get("slots") or []:
            w = to_float(sl.get("watts"))
            if sl.get("nodeId") and w and w > 0:
                watts_by_node[str(sl["nodeId"])] = watts_by_node.get(str(sl["nodeId"]), 0.0) + w

    protected = []
    unprotected = []
    total_ups_watts = 0.0
    for n in nodes:
        nid = str(n.get("id") or "")
        lbl = str(n.get("label") or n.get("name") or nid)
        cat = str(n.get("category") or "")
        on_ups = bool(n.get("upsProtected") or n.get("critical") or cat in ("router", "modem", "switch", "ups"))
        w = watts_by_node.get(nid, 25.0 if cat in ("server", "nas") else 12.0)
        if on_ups:
            total_ups_watts += w
            protected.append({"id": nid, "label": lbl, "watts": round(w, 1), "estimated": nid not in watts_by_node})
        else:
            unprotected.append({"id": nid, "label": lbl, "watts": round(w, 1), "estimated": nid not in watts_by_node})

    est_min = round((wh * 0.85 / max(5.0, total_ups_watts)) * 60.0, 1)
    return {
        "ok": True,
        "batteryWh": wh,
        "protectedLoadW": round(total_ups_watts, 1),
        "estRuntimeMin": est_min,
        "protectedCount": len(protected),
        "unprotectedCount": len(unprotected),
        "protected": protected[:30],
        "unprotected": unprotected[:30],
    }


def _route_power_sim(req: Any) -> None:
    req.send(200, simulate_power_outage(req.topology(), load_rack_cabinets(req.data_dir), battery_wh=req.query("wh", "450") or 450))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET",  "/api/v40/power-sim",          _route_power_sim,          None),
]
