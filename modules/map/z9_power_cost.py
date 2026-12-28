"""The power the devices on the map use, and its cost."""
from __future__ import annotations

from typing import Any

from z9_common import number_between, NumberError, to_float
from z9_currency import get_server_currency_info


def build_power_cost_summary(
    saved: dict[str, Any],
    topology: dict[str, Any],
    eur_per_kwh: float | None = None,
    cabinets: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    cfg = (saved or {}).get("v41PowerCfg") or {}
    if not isinstance(cfg, dict):
        cfg = {}
    rate = to_float(eur_per_kwh if eur_per_kwh is not None else (saved or {}).get("v41PowerRateEur")) or 0.15
    rate = max(0.01, min(5.0, rate))
    include_rack = bool(cfg.get("includeRack", True))
    extra_devices = cfg.get("extraDevices") if isinstance(cfg.get("extraDevices"), list) else []

    nodes = (topology or {}).get("nodes") or []
    node_map = {str(n.get("id") or ""): n for n in nodes}
    racks = cabinets if isinstance(cabinets, list) else (((saved or {}).get("v24Rack") or {}).get("cabinets") or [])

    total_w = 0.0
    top_consumers: list[dict[str, Any]] = []
    rack_slot_count = 0

    if include_rack:
        for cab in racks:
            for sl in (cab.get("slots") or []):
                w = to_float(sl.get("watts")) or 0.0
                if w <= 0:
                    continue
                rack_slot_count += 1
                nid = str(sl.get("nodeId") or "")
                lbl = str(sl.get("label") or (node_map.get(nid) or {}).get("label") or nid or "Rack Device")
                total_w += w
                top_consumers.append({"label": lbl, "watts": round(w, 1), "source": "rack"})

    for ex in extra_devices:
        if not isinstance(ex, dict):
            continue
        w = to_float(ex.get("watts")) or 0.0
        lbl = str(ex.get("label") or "").strip()
        if lbl and w > 0:
            total_w += w
            top_consumers.append({"label": lbl, "watts": round(w, 1), "source": "extra"})

    top_consumers.sort(key=lambda x: x["watts"], reverse=True)
    kwh_month = round((total_w / 1000.0) * 24.0 * 30.4, 1)
    eur_month = round(kwh_month * rate, 2)
    eur_year = round(eur_month * 12.0, 2)
    btu_hr = round(total_w * 3.412, 0)
    return {
        "ok": True,
        **get_server_currency_info(saved=saved),
        "rateEurKwh": rate,
        "includeRack": include_rack,
        "extraDevices": extra_devices,
        "rackDeviceCount": rack_slot_count,
        "totalWatts": round(total_w, 1),
        "kwhMonth": kwh_month,
        "eurMonth": eur_month,
        "eurYear": eur_year,
        "btuHr": btu_hr,
        "topConsumers": top_consumers[:6],
    }


def _route_power_cost_get(req: Any) -> None:
    from z9_racks import load_rack_cabinets
    saved = req.settings()
    raw_rate = req.query("rate")
    rate = number_between("rate", raw_rate, 0.01, 5) if raw_rate else None
    req.send(200, build_power_cost_summary(saved, req.topology(), eur_per_kwh=rate, cabinets=load_rack_cabinets(req.data_dir)))


def _route_power_cost_post(req: Any) -> None:
    from z9_racks import load_rack_cabinets
    body = req.body(allow_empty=False)
    raw_r = body.get("rateEurKwh") if body.get("rateEurKwh") is not None else body.get("rate")

    def _mut(cur: dict[str, Any]) -> tuple[float, dict[str, Any]]:
        rate = to_float(raw_r if raw_r is not None else (cur.get("v41PowerRateEur") or 0.15))
        if rate is None:
            raise NumberError("rate", 0.01, 5)
        rate = max(0.01, min(5.0, rate))
        cur["v41PowerRateEur"] = rate
        pcfg = dict(cur.get("v41PowerCfg") or {}) if isinstance(cur.get("v41PowerCfg"), dict) else {}
        if "includeRack" in body:
            pcfg["includeRack"] = bool(body["includeRack"])
        if "extraDevices" in body and isinstance(body["extraDevices"], list):
            pcfg["extraDevices"] = [
                {"label": str(x.get("label") or "").strip()[:60], "watts": round(number_between("watts", x.get("watts"), 0, 1_000_000), 1)}
                for x in body["extraDevices"][:50]
                if isinstance(x, dict) and str(x.get("label") or "").strip() and x.get("watts")
            ]
        cur["v41PowerCfg"] = pcfg
        return rate, dict(cur)
    rate, cur = req.update_settings(_mut)
    req.send(200, build_power_cost_summary(cur, req.topology(), eur_per_kwh=rate, cabinets=load_rack_cabinets(req.data_dir)))


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("GET",  "/api/v41/power-cost",         _route_power_cost_get,        None),
    ("GET",  "/api/v41/power/cost",         _route_power_cost_get,        None),
    ("POST", "/api/v41/power-cost/rate",    _route_power_cost_post,       None),
    ("POST", "/api/v41/power/cost",         _route_power_cost_post,       None),
]
