"""Power, PDU load and heat per rack, from the racks of the Rack Elevation Designer."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from lannoc_common import NumberError, active_map_file, number_between, read_json as load_json_file


def compute_rack_thermal_power(data_dir: Path, rack_id: str = "", voltage: float = 230.0, circuit_amps: float = 16.0,
                               topology: dict[str, Any] | None = None) -> dict[str, Any]:
    """Power and heat per rack, from the racks drawn in the Rack Elevation Designer (rack_cabinets.json).

    Watts are the values set per mounted device (or synced from Home Assistant). Heat is the physical
    conversion of those watts (1 W = 3.412 BTU/h). Temperatures are shown only when a device linked to a map
    node has a measured value in its metadata; nothing is estimated.
    """
    from lannoc_racks import load_rack_cabinets

    topo = topology or load_json_file(active_map_file(data_dir), {})
    nodes = topo.get("nodes") if isinstance(topo, dict) and isinstance(topo.get("nodes"), list) else []
    node_by_id = {str(n.get("id")): n for n in nodes if isinstance(n, dict) and n.get("id")}

    def measured(node: dict[str, Any] | None, *keys: str) -> float | None:
        meta = (node or {}).get("meta") if isinstance((node or {}).get("meta"), dict) else {}
        for k in keys:
            try:
                v = float(meta.get(k))
            except (TypeError, ValueError):
                continue
            if -20.0 < v < 120.0:
                return v
        return None

    racks_out = []
    for cab in load_rack_cabinets(data_dir):
        if not isinstance(cab, dict):
            continue
        rid = str(cab.get("id") or "")
        if rack_id and rid != rack_id:
            continue
        rk_v = float(cab.get("voltage") or voltage or 230.0)
        rk_a = float(cab.get("circuitAmps") or cab.get("circuit_amps") or circuit_amps or 16.0)
        budget_w = round(rk_v * rk_a, 1)
        slots, total_w, feed_w, shared_w = [], 0.0, {"pdu-a": 0.0, "pdu-b": 0.0}, 0.0
        temps: list[float] = []
        for sl in cab.get("slots") or []:
            if not isinstance(sl, dict):
                continue
            w = max(0.0, float(sl.get("watts") or 0))
            total_w += w
            dual = bool(sl.get("dualPsu"))
            psu_a = str(sl.get("psuA") or "pdu-a").lower()
            psu_b = str(sl.get("psuB") or ("pdu-b" if dual else "none")).lower()
            if dual and psu_a != psu_b and psu_b in feed_w:
                feed_w[psu_a if psu_a in feed_w else "pdu-a"] += w / 2
                feed_w[psu_b] += w / 2
                shared_w += w
            else:
                feed_w["pdu-b" if psu_a == "pdu-b" else "pdu-a"] += w
            node = node_by_id.get(str(sl.get("nodeId") or ""))
            inlet = measured(node, "inlet_temp_c", "temp_c")
            exhaust = measured(node, "exhaust_temp_c")
            for v in (inlet, exhaust):
                if v is not None:
                    temps.append(v)
            hot = max([v for v in (inlet, exhaust) if v is not None], default=None)
            slots.append({
                "slot_id": str(sl.get("id") or ""),
                "node_id": str(sl.get("nodeId") or ""),
                "label": str(sl.get("label") or (node or {}).get("label") or "Device"),
                "u": int(sl.get("startU") or 1),
                "height_u": int(sl.get("heightU") or 1),
                "side": str(sl.get("side") or "front"),
                "watts": round(w, 1),
                "amps": round(w / rk_v, 2) if rk_v else 0.0,
                "btu_h": round(w * 3.412),
                "inlet_c": inlet,
                "exhaust_c": exhaust,
                "thermal_state": None if hot is None else ("critical" if hot >= 48 else ("warn" if hot >= 38 else "ok")),
            })
        circuits = max(1, sum(1 for v in feed_w.values() if v > 0))  # each PDU is assumed to be on its own circuit of the same size
        load_pct = round((total_w / (budget_w * circuits)) * 100, 1) if budget_w > 0 else 0.0
        feed_pct = {k: round((v / budget_w) * 100, 1) if budget_w else 0.0 for k, v in feed_w.items()}
        worst = max(feed_pct.values())
        # When one feed fails, the other carries the devices with two power supplies alone.
        failover = round((max(feed_w.values()) + shared_w / 2) / budget_w * 100, 1) if shared_w and budget_w else None
        racks_out.append({
            "rack_id": rid,
            "name": str(cab.get("name") or rid),
            "voltage": rk_v,
            "circuit_amps": rk_a * circuits,
            "budget_watts": round(budget_w * circuits, 1),
            "total_watts": round(total_w, 1),
            "total_amps": round(total_w / rk_v, 2) if rk_v else 0.0,
            "load_pct": load_pct,
            "failover_pct": failover,
            "feeds": {k: {"watts": round(v, 1), "amps": round(v / rk_v, 2) if rk_v else 0.0, "load_pct": feed_pct[k]} for k, v in feed_w.items()},
            "overload_status": "critical" if worst >= 95 else ("warn" if worst >= 80 or (failover or 0) >= 95 else "ok"),
            "heat_btu_h": round(total_w * 3.412),
            "max_temp_c": round(max(temps), 1) if temps else None,
            "temp_sensors": len(temps),
            "slots": slots,
        })
    return {"ok": True, "racks": racks_out}


def _route_power(req: Any) -> None:
    try:
        volts = number_between("voltage", req.query("voltage", "230"), 1, 1000)
        amps = number_between("circuit_amps", req.query("circuit_amps", "16"), 0.1, 1000)
    except NumberError as exc:
        req.send(400, exc.refusal())
        return
    req.send(200, compute_rack_thermal_power(req.data_dir, rack_id=req.query("rack_id"), voltage=volts, circuit_amps=amps, topology=req.topology()))


ROUTES = [
    ("GET", "/api/v63/rack/thermal-power", _route_power, None),
]
