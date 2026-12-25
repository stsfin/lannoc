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


def _measured_node_watts(node: dict[str, Any]) -> tuple[float, str]:
    """Return (watts, source) from real telemetry on a topology node, or (0.0, '') when unknown."""
    if not isinstance(node, dict):
        return 0.0, ""
    for section, src in (("ilo", "ilo"), ("idrac", "idrac"), ("redfish", "ilo")):
        sub = node.get(section)
        if isinstance(sub, dict):
            for k in ("powerWatts", "power_watts", "watts", "consumedWatts"):
                w = to_float(sub.get(k))
                if w is not None and w > 0:
                    return w, src
    ups = node.get("ups")
    if isinstance(ups, dict):
        for k in ("loadWatts", "realPowerW", "watts", "powerWatts"):
            w = to_float(ups.get(k))
            if w is not None and w > 0:
                return w, "ups"
    plug = node.get("smartPlug") or node.get("plug")
    if isinstance(plug, dict):
        for k in ("watts", "powerWatts", "power_w"):
            w = to_float(plug.get(k))
            if w is not None and w > 0:
                return w, "plug"
    for k in ("powerWatts", "power_watts", "watts"):
        w = to_float(node.get(k))
        if w is not None and w > 0:
            return w, "plug"
    return 0.0, ""


def compute_rack_and_server_costs(
    saved: dict[str, Any],
    topology: dict[str, Any],
    eur_per_kwh: float,
    cabinets: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Compute €/month per server/device and per rack from real measured watts (iLO/UPS/plug) and rack slot watts."""
    nodes = (topology or {}).get("nodes") if isinstance(topology, dict) else []
    node_map = {str(n.get("id") or ""): n for n in (nodes or []) if isinstance(n, dict) and n.get("id")}
    racks_in = cabinets if isinstance(cabinets, list) else (((saved or {}).get("v24Rack") or {}).get("cabinets") or [])
    cfg = (saved or {}).get("v41PowerCfg") if isinstance((saved or {}).get("v41PowerCfg"), dict) else {}
    include_rack = bool(cfg.get("includeRack", True))
    extra_devices = cfg.get("extraDevices") if isinstance(cfg.get("extraDevices"), list) else []

    seen_node_ids: set[str] = set()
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
                mw, msrc = _measured_node_watts(node) if node else (0.0, "")
                w = mw if mw > 0 else (to_float(sl.get("watts")) or 0.0)
                src = msrc if mw > 0 else "rack"
                if w <= 0:
                    continue
                if nid:
                    seen_node_ids.add(nid)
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
        mw, msrc = _measured_node_watts(node)
        if mw <= 0:
            continue
        kwh, eur = _cost(mw)
        servers.append({"nodeId": nid, "label": str(node.get("label") or nid), "watts": round(mw, 1), "source": msrc, "rackName": "", "kwhMonth": kwh, "eurMonth": eur})
        total_w += mw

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
    from lannoc_external_lookups import lookup_allowed
    if not lookup_allowed(saved, "spotPrice"):
        source = "disabled"
        extra_cents = 0.0
        base_rate = (to_float((saved or {}).get("v41PowerRateEur")) or 0.15) * 100.0
        hours = [{"hour": h, "centsKwh": round(base_rate, 2)} for h in range(24)]
    else:
        try:
            hours = _fetch_spot_hinta_hours(cfg["region"])
        except Exception:
            source = "offline_fallback"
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
    breakdown = compute_rack_and_server_costs(saved, topology, avg_total_cents / 100.0, cabinets=cabs)
    total_watts = float(breakdown["totalWatts"])

    kw = total_watts / 1000.0
    eur_per_hour = round(kw * (cur_total_cents / 100.0), 4)
    eur_today = round(kw * sum((x["centsKwh"] + extra_cents) / 100.0 for x in hours), 2)
    eur_month_est = round(kw * 24.0 * 30.4 * (avg_total_cents / 100.0), 2)
    is_spike = source != "offline_fallback" and cur_total_cents >= cfg["spikeThresholdCents"]  # a fixed rate never spikes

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
