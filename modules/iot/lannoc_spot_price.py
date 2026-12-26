"""The electricity spot price (/api/v49/spot-price*)."""
from __future__ import annotations

import datetime as _dt
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from lannoc_common import number_between, to_float
from lannoc_external_lookups import lookup_allowed

_SPOT_CACHE: dict[str, Any] = {"ts": 0.0, "region": "", "hours": []}


def get_spot_price_config(saved: dict[str, Any]) -> dict[str, Any]:
    raw = (saved or {}).get("v49SpotPrice")
    cfg = raw if isinstance(raw, dict) else {}
    return {
        "enabled": bool(cfg.get("enabled", True)),
        "region": str(cfg.get("region") or "FI"),
        "marginCents": float(cfg.get("marginCents") if cfg.get("marginCents") is not None else 0.5),
        "transferCents": float(cfg.get("transferCents") if cfg.get("transferCents") is not None else 6.5),
        "spikeThresholdCents": float(cfg.get("spikeThresholdCents") if cfg.get("spikeThresholdCents") is not None else 25.0),
    }


def save_spot_price_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    cur = (saved or {}).get("v49SpotPrice")
    cfg = dict(cur) if isinstance(cur, dict) else {}
    cfg["enabled"] = bool(body.get("enabled", cfg.get("enabled", True)))
    cfg["region"] = str(body.get("region") or cfg.get("region") or "FI").upper()[:6]
    for k in ("marginCents", "transferCents", "spikeThresholdCents"):
        if k in body:
            cfg[k] = number_between(k, body[k], 0, 1000)
    saved["v49SpotPrice"] = cfg
    _SPOT_CACHE["ts"] = 0.0
    return get_spot_price_config(saved)


def _fetch_spot_hinta_hours(region: str) -> list[dict[str, Any]]:
    now = time.time()
    today = time.strftime("%Y-%m-%d")
    if _SPOT_CACHE["hours"] and _SPOT_CACHE["region"] == region and _SPOT_CACHE.get("day") == today and (now - _SPOT_CACHE["ts"]) < 1800:
        return _SPOT_CACHE["hours"]
    url = f"https://api.spot-hinta.fi/Today?region={region}"
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "Z9-Control-Center"})
    with urllib.request.urlopen(req, timeout=6) as resp:
        raw = json.loads(resp.read().decode("utf-8", errors="replace"))
    by_hour: dict[int, list[float]] = {}  # the market sells quarter hours: an hour's price is the mean of its parts
    for item in raw if isinstance(raw, list) else []:
        try:
            hr = _dt.datetime.fromisoformat(str(item.get("DateTime") or "").replace("Z", "+00:00")).astimezone().hour
        except ValueError:
            continue
        eur = to_float(item.get("PriceWithTax") if item.get("PriceWithTax") is not None else item.get("PriceNoTax"))
        if eur is not None:
            by_hour.setdefault(hr, []).append(eur * 100.0)
    hours = [{"hour": h, "centsKwh": round(sum(v) / len(v), 2)} for h, v in sorted(by_hour.items())]
    if not hours:
        raise ValueError("No prices in the answer")
    _SPOT_CACHE.update({"ts": now, "region": region, "hours": hours, "day": today})
    return hours


def _measured_node_watts(node: dict[str, Any], plug_by_node: dict[str, dict[str, Any]] | None = None) -> tuple[float, str]:
    """The measured watts of a device and where they are from: smart plug, Dell iDRAC, or HPE iLO.
    UPS load is handled separately so devices behind a UPS are never double-counted."""
    watts = to_float(((plug_by_node or {}).get(str(node.get("id") or "")) or {}).get("watts")) or 0.0
    if watts > 0:
        return watts, "smart_plug"
    idrac = node.get("idrac")
    if isinstance(idrac, dict):
        w = to_float(idrac.get("powerWatts")) or 0.0
        if w > 0:
            return w, "idrac"
    ilo = node.get("ilo")
    if isinstance(ilo, dict):
        w = to_float(ilo.get("powerWatts")) or 0.0
        if w > 0:
            src = "idrac" if str(ilo.get("bmcKind") or "").lower() == "idrac" or "dell" in str(ilo.get("manufacturer") or "").lower() else "ilo"
            return w, src
    return 0.0, ""


def compute_rack_and_server_costs(
    saved: dict[str, Any],
    topology: dict[str, Any],
    eur_per_kwh: float,
    cabinets: list[dict[str, Any]] | None = None,
    data_dir: Path | None = None,
) -> dict[str, Any]:
    """Compute €/month per server/device and per rack from the watts of a smart plug or an iLO, otherwise those typed in the rack."""
    nodes = (topology or {}).get("nodes") if isinstance(topology, dict) else []
    node_map = {str(n.get("id") or ""): n for n in (nodes or []) if isinstance(n, dict) and n.get("id")}
    plug_by_node: dict[str, dict[str, Any]] = {}
    if data_dir is not None:
        from lannoc_smart_plug_meters import list_plug_meters
        plug_by_node = list_plug_meters(data_dir)["byNode"]
    racks_in = cabinets if isinstance(cabinets, list) else (((saved or {}).get("v24Rack") or {}).get("cabinets") or [])
    cfg = (saved or {}).get("v41PowerCfg") if isinstance((saved or {}).get("v41PowerCfg"), dict) else {}
    include_rack = bool(cfg.get("includeRack", True))
    extra_devices = cfg.get("extraDevices") if isinstance(cfg.get("extraDevices"), list) else []

    ups_mappings: dict[str, list[str]] = {}  # without this list of the devices behind a UPS its load would count twice
    if data_dir is not None:
        from lannoc_ups import get_ups_power_mappings
        ups_mappings = get_ups_power_mappings(data_dir)
    seen_node_ids: set[str] = set()
    counted_watts_by_node: dict[str, float] = {}
    servers: list[dict[str, Any]] = []
    racks_out: list[dict[str, Any]] = []
    total_w = 0.0
    hours_month = 24.0 * 30.4

    def _cost(w: float) -> tuple[float, float]:
        kwh = round((w / 1000.0) * hours_month, 1)
        return kwh, round(kwh * eur_per_kwh, 2)

    if include_rack:
        for idx, cab in enumerate(racks_in or []):
            if not isinstance(cab, dict):
                continue
            rname = str(cab.get("name") or cab.get("label") or f"Rack {idx + 1}")
            rid = str(cab.get("id") or f"rack-{idx + 1}")
            rack_w = 0.0
            dev_cnt = 0
            for sl in (cab.get("slots") or []):
                if not isinstance(sl, dict):
                    continue
                nid = str(sl.get("nodeId") or "")
                node = node_map.get(nid)
                if node and ups_mappings.get(nid) and isinstance(node.get("ups"), dict) and (to_float(node["ups"].get("powerWatts")) or 0.0) > 0:
                    continue  # live UPS watts are reconciled below without double-counting protected devices
                mw, msrc = _measured_node_watts(node, plug_by_node) if node else (0.0, "")
                w = mw or to_float(sl.get("watts")) or 0.0
                src = msrc if mw else "rack"
                if w <= 0:
                    continue
                if nid:
                    seen_node_ids.add(nid)
                    counted_watts_by_node[nid] = counted_watts_by_node.get(nid, 0.0) + w
                lbl = str(sl.get("label") or (node or {}).get("label") or nid or "Rack Device")
                kwh, eur = _cost(w)
                servers.append({"nodeId": nid, "label": lbl, "watts": round(w, 1), "source": src, "rackName": rname, "kwhMonth": kwh, "eurMonth": eur})
                rack_w += w
                dev_cnt += 1
            if rack_w > 0:
                rkwh, reur = _cost(rack_w)
                racks_out.append({"id": rid, "name": rname, "watts": round(rack_w, 1), "deviceCount": dev_cnt, "kwhMonth": rkwh, "eurMonth": reur})
                total_w += rack_w

    # Include any measured topology nodes not already placed in a rack
    for nid, node in node_map.items():
        if nid in seen_node_ids:
            continue
        mw, msrc = _measured_node_watts(node, plug_by_node)
        if mw <= 0:
            continue
        seen_node_ids.add(nid)
        counted_watts_by_node[nid] = counted_watts_by_node.get(nid, 0.0) + mw
        kwh, eur = _cost(mw)
        servers.append({"nodeId": nid, "label": str(node.get("label") or nid), "watts": round(mw, 1), "source": msrc, "rackName": "", "kwhMonth": kwh, "eurMonth": eur})
        total_w += mw

    # What a UPS gives out, less the devices behind it that are counted already
    for nid, node in node_map.items():
        ups = node.get("ups")
        if not isinstance(ups, dict) or not ups_mappings.get(nid):
            continue
        ups_w = to_float(ups.get("powerWatts") if ups.get("powerWatts") is not None else ups.get("realPowerW")) or 0.0
        if ups_w <= 0:
            continue
        behind = [str(cid) for cid in (ups_mappings.get(nid) or []) if str(cid) != nid]
        covered_w = sum(counted_watts_by_node.get(cid, 0.0) for cid in behind)
        net_w = round(max(0.0, ups_w - covered_w), 1)
        if net_w <= 0:
            continue
        kwh, eur = _cost(net_w)
        servers.append({
            "nodeId": nid,
            "label": str(node.get("label") or nid),
            "watts": net_w,
            "source": "ups",
            "upsTotalWatts": round(ups_w, 1),
            "upsCoveredWatts": round(covered_w, 1),
            "rackName": "",
            "kwhMonth": kwh,
            "eurMonth": eur,
        })
        total_w += net_w

    for ex in extra_devices:
        if not isinstance(ex, dict):
            continue
        w = to_float(ex.get("watts")) or 0.0
        lbl = str(ex.get("label") or "").strip()
        if lbl and w > 0:
            kwh, eur = _cost(w)
            servers.append({"nodeId": "", "label": lbl, "watts": round(w, 1), "source": "extra", "rackName": "", "kwhMonth": kwh, "eurMonth": eur})
            total_w += w

    servers.sort(key=lambda x: (-x["watts"], x["label"].lower()))
    racks_out.sort(key=lambda x: (-x["watts"], x["name"].lower()))
    return {"totalWatts": round(total_w, 1), "racks": racks_out, "servers": servers[:20]}


def get_spot_price_summary(saved: dict[str, Any], topology: dict[str, Any], data_dir: Path) -> dict[str, Any]:
    cfg = get_spot_price_config(saved)
    extra_cents = cfg["marginCents"] + cfg["transferCents"]
    hours: list[dict[str, Any]] = []
    source = "spot-hinta.fi"
    try:
        if not lookup_allowed(saved, "spotPrice"):
            source = "disabled"
        else:
            hours = _fetch_spot_hinta_hours(cfg["region"])
    except Exception:
        source = "offline_fallback"
    if not hours:
        extra_cents = 0.0  # the fixed rate of the power cost card is the whole price, margin and transfer included
        base_rate = (to_float((saved or {}).get("v41PowerRateEur")) or 0.15) * 100.0
        hours = [{"hour": h, "centsKwh": round(base_rate, 2)} for h in range(24)]

    cur_hour = _dt.datetime.now().hour
    cur_item = next((x for x in hours if x["hour"] == cur_hour), hours[0] if hours else {"hour": cur_hour, "centsKwh": 15.0})
    cur_spot = float(cur_item["centsKwh"])
    cur_total_cents = round(cur_spot + extra_cents, 2)
    avg_total_cents = round((sum(x["centsKwh"] for x in hours) / max(1, len(hours))) + extra_cents, 2)

    cabs = None
    try:
        rp = Path(data_dir) / "rack_cabinets.json"
        if rp.is_file():
            rj = json.loads(rp.read_text(encoding="utf-8"))
            cabs = rj.get("cabinets") if isinstance(rj, dict) else (rj if isinstance(rj, list) else None)
    except Exception:
        pass
    breakdown = compute_rack_and_server_costs(saved, topology, avg_total_cents / 100.0, cabinets=cabs, data_dir=data_dir)
    total_watts = float(breakdown["totalWatts"])

    kw = total_watts / 1000.0
    eur_per_hour = round(kw * (cur_total_cents / 100.0), 4)
    eur_today = round(kw * sum((x["centsKwh"] + extra_cents) / 100.0 for x in hours), 2)
    eur_month_est = round(kw * 24.0 * 30.4 * (avg_total_cents / 100.0), 2)
    is_spike = source == "spot-hinta.fi" and cur_total_cents >= cfg["spikeThresholdCents"]  # a fixed rate never spikes

    return {
        "ok": True,
        "source": source,
        "config": cfg,
        "currentHour": cur_hour,
        "currentSpotCents": cur_spot,
        "currentTotalCents": cur_total_cents,
        "avgTotalCents": avg_total_cents,
        "isSpike": is_spike,
        "totalWatts": round(total_watts, 1),
        "eurPerHour": eur_per_hour,
        "eurToday": eur_today,
        "eurMonthEst": eur_month_est,
        "racks": breakdown["racks"],
        "servers": breakdown["servers"],
        "hours": [{"hour": x["hour"], "spotCents": x["centsKwh"], "totalCents": round(x["centsKwh"] + extra_cents, 2)} for x in hours],
    }


def route_v49_spot_price(req: Any) -> None:
    req.send(200, get_spot_price_summary(req.settings(), req.topology(), req.data_dir))


def route_v49_spot_config_get(req: Any) -> None:
    req.send(200, get_spot_price_config(req.settings()))


def route_v49_spot_config_save(req: Any) -> None:
    body = req.body()
    req.send(200, req.update_settings(lambda cur: save_spot_price_config(cur, body)))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET", "/api/v49/spot-price", route_v49_spot_price, "iot"),
    ("GET", "/api/v49/spot-price/config", route_v49_spot_config_get, "iot"),
    ("POST", "/api/v49/spot-price/config", route_v49_spot_config_save, "iot"),
]
