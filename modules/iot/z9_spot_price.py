"""The electricity spot price (/api/v49/spot-price*): spot-hinta.fi, elecz-api (40+ countries), ENTSO-E (Europe), and Octopus Agile (GB)."""
from __future__ import annotations

import datetime as _dt
import json
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as _ET
from pathlib import Path
from typing import Any

from z9_common import number_between, to_float
from z9_external_lookups import lookup_allowed

_SPOT_CACHE: dict[str, Any] = {"ts": 0.0, "key": "", "region": "", "hours": [], "meta": {}}

# Currency -> (symbol, unitLabel, subunitFactor)
_CURRENCY_META: dict[str, tuple[str, str, float]] = {
    "EUR": ("€", "c/kWh", 100.0),
    "GBP": ("£", "p/kWh", 100.0),
    "USD": ("$", "¢/kWh", 100.0),
    "JPY": ("¥", "¥/kWh", 1.0),
    "SEK": ("kr", "öre/kWh", 100.0),
    "NOK": ("kr", "øre/kWh", 100.0),
    "DKK": ("kr", "øre/kWh", 100.0),
    "PLN": ("zł", "gr/kWh", 100.0),
    "CHF": ("CHF ", "Rp/kWh", 100.0),
    "AUD": ("A$", "c/kWh", 100.0),
    "CAD": ("C$", "c/kWh", 100.0),
    "NZD": ("NZ$", "c/kWh", 100.0),
    "CZK": ("Kč", "Kč/kWh", 1.0),
    "HUF": ("Ft", "Ft/kWh", 1.0),
    "RON": ("lei", "bani/kWh", 100.0),
    "BGN": ("лв", "ст/kWh", 100.0),
    "KRW": ("₩", "₩/kWh", 1.0),
}

# ENTSO-E EIC bidding zone codes
_ENTSOE_ZONES: dict[str, str] = {
    "FI": "10YFI-1--------U", "SE1": "10Y1001A1001A44P", "SE2": "10Y1001A1001A45N",
    "SE3": "10Y1001A1001A46L", "SE4": "10Y1001A1001A47J", "NO1": "10YNO-1--------2",
    "NO2": "10YNO-2--------T", "NO3": "10YNO-3--------J", "NO4": "10YNO-4--------9",
    "NO5": "10Y1001A1001A48H", "DK1": "10YDK-1--------W", "DK2": "10YDK-2--------M",
    "DE-LU": "10Y1001A1001A82H", "FR": "10YFR-RTE------C", "NL": "10YNL----------L",
    "BE": "10YBE----------2", "AT": "10YAT-APG------L", "CH": "10YCH-SWISSGRIDZ",
    "PL": "10YPL-AREA-----S", "ES": "10YES-REE------0", "PT": "10YPT-REN------W",
    "IT-N": "10Y1001A1001A73I", "CZ": "10YCZ-CEPS-----N", "SK": "10YSK-SEPS-----K",
    "HU": "10YHU-MAVIR----U", "EE": "10Y1001A1001A39I", "LV": "10YLV-1001A00074",
    "LT": "10YLT-1001A0008Q", "IE": "10Y1001A1001A59C", "GR": "10YGR-HTSO-----Y",
    "BG": "10YCA-BULGARIA-R", "RO": "10YRO-TEL------P", "HR": "10YHR-HEP------M",
    "SI": "10YSI-ELES-----O",
}

_OCTOPUS_REGIONS: list[tuple[str, str]] = [
    ("A", "Eastern England"), ("B", "East Midlands"), ("C", "London"),
    ("D", "Merseyside & N. Wales"), ("E", "West Midlands"), ("F", "North Eastern England"),
    ("G", "North Western England"), ("H", "Southern England"), ("J", "South Eastern England"),
    ("K", "Southern Wales"), ("L", "South Western England"), ("M", "Yorkshire"),
    ("N", "Southern Scotland"), ("P", "Northern Scotland"),
]

_ELECZ_COUNTRIES: list[str] = [
    "FI", "SE", "NO", "DK", "DE", "FR", "GB", "NL", "BE", "AT", "CH", "ES", "PT", "IT",
    "PL", "CZ", "SK", "HU", "EE", "LV", "LT", "IE", "GR", "RO", "BG", "HR", "SI",
    "US", "CA", "JP", "AU", "NZ", "KR", "SG", "IN", "BR", "MX", "ZA", "TR", "IL",
]

SPOT_PROVIDERS: dict[str, dict[str, Any]] = {
    "spot_hinta": {
        "id": "spot_hinta",
        "name": "spot-hinta.fi (Nordic & Baltic)",
        "lookupKey": "spotPrice",
        "regions": ["FI", "SE1", "SE2", "SE3", "SE4", "NO1", "NO2", "DK1", "DK2", "EE", "LV", "LT"],
        "needsToken": False,
    },
    "elecz": {
        "id": "elecz",
        "name": "elecz-api (40+ countries)",
        "lookupKey": "spotElecz",
        "regions": _ELECZ_COUNTRIES,
        "needsToken": False,
    },
    "entsoe": {
        "id": "entsoe",
        "name": "ENTSO-E Transparency (Europe)",
        "lookupKey": "spotEntsoe",
        "regions": list(_ENTSOE_ZONES.keys()),
        "needsToken": True,
    },
    "octopus": {
        "id": "octopus",
        "name": "Octopus Agile (Great Britain)",
        "lookupKey": "spotOctopus",
        "regions": [f"{code}" for code, _ in _OCTOPUS_REGIONS],
        "regionLabels": dict(_OCTOPUS_REGIONS),
        "needsToken": False,
    },
}


def _currency_info(code: str) -> tuple[str, str, str, float]:
    c = str(code or "EUR").strip().upper()[:6] or "EUR"
    sym, unit, factor = _CURRENCY_META.get(c, (f"{c} ", f"{c}/kWh", 1.0))
    return c, sym, unit, factor


def get_spot_price_config(saved: dict[str, Any], redact: bool = True) -> dict[str, Any]:
    raw = (saved or {}).get("v49SpotPrice")
    cfg = raw if isinstance(raw, dict) else {}
    prov = str(cfg.get("provider") or "spot_hinta").strip().lower()
    if prov not in SPOT_PROVIDERS:
        prov = "spot_hinta"
    out = {
        "enabled": bool(cfg.get("enabled", True)),
        "provider": prov,
        "region": str(cfg.get("region") or ("C" if prov == "octopus" else "FI")),
        "marginCents": float(cfg.get("marginCents") if cfg.get("marginCents") is not None else 0.5),
        "transferCents": float(cfg.get("transferCents") if cfg.get("transferCents") is not None else 6.5),
        "spikeThresholdCents": float(cfg.get("spikeThresholdCents") if cfg.get("spikeThresholdCents") is not None else 25.0),
        "entsoeHasToken": bool(cfg.get("entsoeToken")),
    }
    if not redact:
        out["entsoeToken"] = str(cfg.get("entsoeToken") or "")
    return out


def save_spot_price_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    cur = (saved or {}).get("v49SpotPrice")
    cfg = dict(cur) if isinstance(cur, dict) else {}
    cfg["enabled"] = bool(body.get("enabled", cfg.get("enabled", True)))
    if "provider" in body:
        p = str(body.get("provider") or "spot_hinta").strip().lower()
        if p in SPOT_PROVIDERS:
            cfg["provider"] = p
    prov = str(cfg.get("provider") or "spot_hinta")
    default_reg = "C" if prov == "octopus" else "FI"
    cfg["region"] = str(body.get("region") or cfg.get("region") or default_reg).strip().upper()[:12]
    if "entsoeToken" in body and str(body.get("entsoeToken") or "") != "__KEEP__":
        cfg["entsoeToken"] = str(body.get("entsoeToken") or "").strip()[:120]
    for k in ("marginCents", "transferCents", "spikeThresholdCents"):
        if k in body:
            cfg[k] = number_between(k, body[k], 0, 10000)
    saved["v49SpotPrice"] = cfg
    _SPOT_CACHE["ts"] = 0.0
    return get_spot_price_config(saved)


def _http_get_bytes(url: str, timeout: float = 8.0) -> bytes:
    req = urllib.request.Request(url, headers={"Accept": "application/json, application/xml, */*", "User-Agent": "Z9-Control-Center"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _fetch_spot_hinta_hours(region: str) -> list[dict[str, Any]]:
    now = time.time()
    today = time.strftime("%Y-%m-%d")
    if _SPOT_CACHE["hours"] and _SPOT_CACHE["region"] == region and _SPOT_CACHE.get("key") == f"spot_hinta:{region}" and _SPOT_CACHE.get("day") == today and (now - _SPOT_CACHE["ts"]) < 1800:
        return _SPOT_CACHE["hours"]
    url = f"https://api.spot-hinta.fi/Today?region={urllib.parse.quote(region, safe='')}"
    raw = json.loads(_http_get_bytes(url, timeout=6).decode("utf-8", errors="replace"))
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
    _SPOT_CACHE.update({"ts": now, "key": f"spot_hinta:{region}", "region": region, "hours": hours, "day": today})
    return hours


def _parse_elecz_payload(raw: dict[str, Any]) -> dict[str, Any]:
    """Parse an elecz-api response into native-unit hourly prices without guessing missing hours."""
    if not isinstance(raw, dict):
        raise ValueError("Invalid elecz-api payload")
    currency = str(raw.get("currency") or "EUR").strip().upper()[:6]
    cur_code, cur_sym, default_unit, factor = _currency_info(currency)
    unit_raw = str(raw.get("unit") or default_unit).strip()
    unit_low = unit_raw.lower()
    market = str(raw.get("market") or raw.get("source") or "elecz-api").strip()[:80]
    rows = raw.get("prices") or raw.get("hours") or raw.get("data") or []
    by_hour: dict[int, list[float]] = {}
    today = _dt.datetime.now().astimezone().date()
    for it in rows if isinstance(rows, list) else []:
        if not isinstance(it, dict):
            continue
        hr = it.get("hour")
        ts = str(it.get("timestamp") or it.get("datetime") or it.get("start") or it.get("time") or "")
        if hr is None or len(ts) > 9:  # a full date: tomorrow's prices can be in the same answer
            try:
                when = _dt.datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone()
            except ValueError:
                when = None
            if hr is None and when is None or when is not None and when.date() != today:
                continue
            hr = when.hour if hr is None else hr
        try:
            hr_i = int(hr)
        except (TypeError, ValueError):
            continue
        if not (0 <= hr_i <= 23):
            continue
        val = to_float(it.get("price") if it.get("price") is not None else it.get("value"))
        if val is None:
            continue
        # Convert MWh or major-currency/kWh to display subunit
        if "/mwh" in unit_low:
            val = val * (factor / 1000.0)
        elif factor > 1.0 and ("/kwh" in unit_low) and not any(u in unit_low for u in ("c/", "cent", "p/", "pence", "øre", "öre", "gr/", "rp/", "¢/")):
            val = val * factor
        by_hour.setdefault(hr_i, []).append(val)
    hours = [{"hour": h, "centsKwh": round(sum(v) / len(v), 2)} for h, v in sorted(by_hour.items())]
    if not hours:
        raise ValueError("No hourly prices returned by elecz-api")
    return {
        "hours": hours,
        "currency": cur_code,
        "currencySymbol": cur_sym,
        "unitLabel": default_unit,
        "subunitFactor": factor,
        "market": market,
    }


def _today_only(points: list[tuple[_dt.datetime, float]]) -> dict[int, list[float]]:
    """The prices of today by hour, on the clock of this server. An answer can hold two days: their hours must not mix."""
    today = _dt.datetime.now().date()
    out: dict[int, list[float]] = {}
    for at, price in points:
        local = at.astimezone()
        if local.date() == today:
            out.setdefault(local.hour, []).append(price)
    return out


def _utc_span_of_today() -> tuple[_dt.datetime, _dt.datetime]:
    start = _dt.datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    return start.astimezone(_dt.timezone.utc), (start + _dt.timedelta(days=1)).astimezone(_dt.timezone.utc)


def _fetch_elecz_prices(country: str) -> dict[str, Any]:
    now = time.time()
    today = time.strftime("%Y-%m-%d")
    ck = f"elecz:{country}"
    if _SPOT_CACHE.get("key") == ck and _SPOT_CACHE.get("day") == today and (now - _SPOT_CACHE["ts"]) < 1800 and _SPOT_CACHE.get("meta"):
        return _SPOT_CACHE["meta"]
    url = f"https://elecz-api.vercel.app/api/v1/prices?country={urllib.parse.quote(country, safe='')}"
    raw = json.loads(_http_get_bytes(url, timeout=8).decode("utf-8", errors="replace"))
    parsed = _parse_elecz_payload(raw)
    _SPOT_CACHE.update({"ts": now, "key": ck, "region": country, "hours": parsed["hours"], "day": today, "meta": parsed})
    return parsed


def _parse_entsoe_xml(xml_bytes: bytes, zone: str) -> dict[str, Any]:
    """Parse ENTSO-E Publication_MarketDocument (A44 day-ahead prices in EUR/MWh) into EUR c/kWh."""
    root = _ET.fromstring(xml_bytes)
    prices: dict[_dt.datetime, float] = {}
    for ts_el in root.iter():
        if not ts_el.tag.endswith("TimeSeries"):
            continue
        for period in ts_el:
            if not period.tag.endswith("Period"):
                continue
            start_txt = end_txt = ""
            res_txt = "PT60M"
            points: list[tuple[int, float]] = []
            for ch in period:
                if ch.tag.endswith("timeInterval"):
                    for ti in ch:
                        if ti.tag.endswith("start") and ti.text:
                            start_txt = ti.text.strip()
                        elif ti.tag.endswith("end") and ti.text:
                            end_txt = ti.text.strip()
                elif ch.tag.endswith("resolution") and ch.text:
                    res_txt = ch.text.strip().upper()
                elif ch.tag.endswith("Point"):
                    pos, price = None, None
                    for p in ch:
                        if p.tag.endswith("position") and p.text:
                            pos = int(p.text.strip())
                        elif p.tag.endswith("price.amount") and p.text:
                            price = to_float(p.text.strip())
                    if pos is not None and price is not None:
                        points.append((pos, price))
            if not start_txt or not points:
                continue
            try:
                base_dt = _dt.datetime.fromisoformat(start_txt.replace("Z", "+00:00"))
            except ValueError:
                continue
            step_min = 15 if "15M" in res_txt else (30 if "30M" in res_txt else 60)
            # A price that is the same as the one before is left out (curve type A03): it goes on until the next one.
            known, last = dict(points), 0.0
            try:
                count = round((_dt.datetime.fromisoformat(end_txt.replace("Z", "+00:00")) - base_dt).total_seconds() / 60 / step_min)
            except (ValueError, TypeError):
                count = max(known)
            for pos in range(min(known), max(count, max(known)) + 1):
                last = known.get(pos, last)
                prices[base_dt + _dt.timedelta(minutes=(pos - 1) * step_min)] = last / 10.0  # EUR/MWh -> EUR c/kWh
    by_hour = _today_only(list(prices.items()))
    hours = [{"hour": h, "centsKwh": round(sum(v) / len(v), 2)} for h, v in sorted(by_hour.items())]
    if not hours:
        raise ValueError("No ENTSO-E price points found")
    return {
        "hours": hours,
        "currency": "EUR",
        "currencySymbol": "€",
        "unitLabel": "c/kWh",
        "subunitFactor": 100.0,
        "market": f"ENTSO-E ({zone})",
    }


def _fetch_entsoe_prices(zone: str, token: str) -> dict[str, Any]:
    if not token:
        raise ValueError("ENTSO-E security token is required")
    eic = _ENTSOE_ZONES.get(zone.upper())
    if not eic:
        raise ValueError(f"Unsupported ENTSO-E bidding zone: {zone}")
    now = time.time()
    today = time.strftime("%Y-%m-%d")
    ck = f"entsoe:{zone}"
    if _SPOT_CACHE.get("key") == ck and _SPOT_CACHE.get("day") == today and (now - _SPOT_CACHE["ts"]) < 1800 and _SPOT_CACHE.get("meta"):
        return _SPOT_CACHE["meta"]
    p_start, p_end = (d.strftime("%Y%m%d%H00") for d in _utc_span_of_today())
    qs = urllib.parse.urlencode({
        "securityToken": token,
        "documentType": "A44",
        "in_Domain": eic,
        "out_Domain": eic,
        "periodStart": p_start,
        "periodEnd": p_end,
    })
    raw = _http_get_bytes(f"https://web-api.tp.entsoe.eu/api?{qs}", timeout=10)
    parsed = _parse_entsoe_xml(raw, zone.upper())
    _SPOT_CACHE.update({"ts": now, "key": ck, "region": zone, "hours": parsed["hours"], "day": today, "meta": parsed})
    return parsed


def _parse_octopus_payload(raw: dict[str, Any], region: str) -> dict[str, Any]:
    """Parse Octopus Energy Agile standard-unit-rates JSON (30-min slots in GBP p/kWh)."""
    results = raw.get("results") if isinstance(raw, dict) else None
    if not isinstance(results, list):
        raise ValueError("Invalid Octopus Agile payload")
    by_hour: dict[int, list[float]] = {}
    for item in results:
        if not isinstance(item, dict):
            continue
        vf = str(item.get("valid_from") or "")
        val = to_float(item.get("value_inc_vat") if item.get("value_inc_vat") is not None else item.get("value_exc_vat"))
        if not vf or val is None:
            continue
        try:
            hr = _dt.datetime.fromisoformat(vf.replace("Z", "+00:00")).astimezone().hour
        except ValueError:
            continue
        by_hour.setdefault(hr, []).append(val)
    hours = [{"hour": h, "centsKwh": round(sum(v) / len(v), 2)} for h, v in sorted(by_hour.items())]
    if not hours:
        raise ValueError("No Octopus Agile rates found")
    return {
        "hours": hours,
        "currency": "GBP",
        "currencySymbol": "£",
        "unitLabel": "p/kWh",
        "subunitFactor": 100.0,
        "market": f"Octopus Agile ({region})",
    }


def _fetch_octopus_prices(region: str) -> dict[str, Any]:
    reg = str(region or "C").strip().upper()[:1]
    if reg not in dict(_OCTOPUS_REGIONS):
        reg = "C"
    now = time.time()
    today = time.strftime("%Y-%m-%d")
    ck = f"octopus:{reg}"
    if _SPOT_CACHE.get("key") == ck and _SPOT_CACHE.get("day") == today and (now - _SPOT_CACHE["ts"]) < 1800 and _SPOT_CACHE.get("meta"):
        return _SPOT_CACHE["meta"]
    p_from, p_to = (d.strftime("%Y-%m-%dT%H:%M:%SZ") for d in _utc_span_of_today())
    product = "AGILE-24-10-01"
    tariff = f"E-1R-{product}-{reg}"
    url = f"https://api.octopus.energy/v1/products/{product}/electricity-tariffs/{tariff}/standard-unit-rates/?period_from={p_from}&period_to={p_to}"
    raw = json.loads(_http_get_bytes(url, timeout=8).decode("utf-8", errors="replace"))
    parsed = _parse_octopus_payload(raw, reg)
    _SPOT_CACHE.update({"ts": now, "key": ck, "region": reg, "hours": parsed["hours"], "day": today, "meta": parsed})
    return parsed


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
    """Compute monthly cost per server/device and per rack from the watts of a smart plug or an iLO, otherwise those typed in the rack."""
    nodes = (topology or {}).get("nodes") if isinstance(topology, dict) else []
    node_map = {str(n.get("id") or ""): n for n in (nodes or []) if isinstance(n, dict) and n.get("id")}
    plug_by_node: dict[str, dict[str, Any]] = {}
    if data_dir is not None:
        from z9_smart_plug_meters import list_plug_meters
        plug_by_node = list_plug_meters(data_dir)["byNode"]
    racks_in = cabinets if isinstance(cabinets, list) else (((saved or {}).get("v24Rack") or {}).get("cabinets") or [])
    cfg = (saved or {}).get("v41PowerCfg") if isinstance((saved or {}).get("v41PowerCfg"), dict) else {}
    include_rack = bool(cfg.get("includeRack", True))
    extra_devices = cfg.get("extraDevices") if isinstance(cfg.get("extraDevices"), list) else []

    ups_mappings: dict[str, list[str]] = {}  # without this list of the devices behind a UPS its load would count twice
    if data_dir is not None:
        from z9_ups import get_ups_power_mappings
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
    cfg_raw = get_spot_price_config(saved, redact=False)
    cfg = get_spot_price_config(saved, redact=True)
    prov = cfg["provider"]
    pinfo = SPOT_PROVIDERS[prov]
    lookup_key = pinfo["lookupKey"]
    extra_cents = cfg["marginCents"] + cfg["transferCents"]

    hours: list[dict[str, Any]] = []
    currency, cur_sym, unit_lbl, factor = "EUR", "€", "c/kWh", 100.0
    market = ""
    source = "spot-hinta.fi" if prov == "spot_hinta" else prov
    fetch_error = ""

    if not lookup_allowed(saved, lookup_key):
        source = "disabled"
    else:
        try:
            if prov == "spot_hinta":
                hours = _fetch_spot_hinta_hours(cfg["region"])
                market = f"Nord Pool ({cfg['region']})"
            elif prov == "elecz":
                res = _fetch_elecz_prices(cfg["region"])
                hours = res["hours"]
                currency, cur_sym, unit_lbl, factor, market = res["currency"], res["currencySymbol"], res["unitLabel"], res["subunitFactor"], res["market"]
            elif prov == "entsoe":
                res = _fetch_entsoe_prices(cfg["region"], cfg_raw.get("entsoeToken") or "")
                hours = res["hours"]
                currency, cur_sym, unit_lbl, factor, market = res["currency"], res["currencySymbol"], res["unitLabel"], res["subunitFactor"], res["market"]
            elif prov == "octopus":
                res = _fetch_octopus_prices(cfg["region"])
                hours = res["hours"]
                currency, cur_sym, unit_lbl, factor, market = res["currency"], res["currencySymbol"], res["unitLabel"], res["subunitFactor"], res["market"]
        except Exception as exc:
            fetch_error = str(exc)[:180]
            source = "offline_fallback" if prov == "spot_hinta" else "unavailable"

    # For spot_hinta, keep the existing fallback to the user's fixed rate from Power Cost settings.
    # For multi-country providers (elecz, entsoe, octopus), never guess a price that could not be read.
    if not hours and prov == "spot_hinta":
        extra_cents = 0.0  # the fixed rate of the power cost card is the whole price, margin and transfer included
        base_rate = (to_float((saved or {}).get("v41PowerRateEur")) or 0.15) * 100.0
        hours = [{"hour": h, "centsKwh": round(base_rate, 2)} for h in range(24)]

    cur_hour = _dt.datetime.now().hour
    by_hr = {int(x["hour"]): float(x["centsKwh"]) for x in hours}
    cur_spot = by_hr.get(cur_hour)
    cur_available = cur_spot is not None
    cur_total_cents = round(cur_spot + extra_cents, 2) if cur_spot is not None else None
    avg_total_cents = round((sum(by_hr.values()) / len(by_hr)) + extra_cents, 2) if by_hr else None

    cabs = None
    try:
        rp = Path(data_dir) / "rack_cabinets.json"
        if rp.is_file():
            rj = json.loads(rp.read_text(encoding="utf-8"))
            cabs = rj.get("cabinets") if isinstance(rj, dict) else (rj if isinstance(rj, list) else None)
    except Exception:
        pass
    rate_major = (avg_total_cents / factor) if (avg_total_cents is not None and factor > 0) else 0.0
    breakdown = compute_rack_and_server_costs(saved, topology, rate_major, cabinets=cabs, data_dir=data_dir)
    total_watts = float(breakdown["totalWatts"])

    kw = total_watts / 1000.0
    eur_per_hour = round(kw * (cur_total_cents / factor), 4) if (cur_total_cents is not None and factor > 0) else None
    eur_today = round(kw * sum((v + extra_cents) / factor for v in by_hr.values()), 2) if (by_hr and factor > 0) else None
    eur_month_est = round(kw * 24.0 * 30.4 * (avg_total_cents / factor), 2) if (avg_total_cents is not None and factor > 0) else None
    is_live = source not in ("offline_fallback", "disabled", "unavailable")
    is_spike = bool(is_live and cur_total_cents is not None and cur_total_cents >= cfg["spikeThresholdCents"])

    # Always return 24 hourly slots; hours without data carry None (never guessed)
    hours_out = [
        {
            "hour": h,
            "spotCents": by_hr[h] if h in by_hr else None,
            "totalCents": round(by_hr[h] + extra_cents, 2) if h in by_hr else None,
        }
        for h in range(24)
    ]

    return {
        "ok": True,
        "source": source,
        "provider": prov,
        "market": market,
        "currency": currency,
        "currencySymbol": cur_sym,
        "unitLabel": unit_lbl,
        "subunitFactor": factor,
        "lookupKey": lookup_key,
        "fetchError": fetch_error,
        "currentPriceAvailable": cur_available,
        "config": cfg,
        "providers": list(SPOT_PROVIDERS.values()),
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
        "hours": hours_out,
    }


def route_v49_spot_price(req: Any) -> None:
    req.send(200, get_spot_price_summary(req.settings(), req.topology(), req.data_dir))


def route_v49_spot_config_get(req: Any) -> None:
    req.send(200, get_spot_price_config(req.settings()))


def route_v49_spot_config_save(req: Any) -> None:
    body = req.body()
    req.send(200, req.update_settings(lambda cur: save_spot_price_config(cur, body)))


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("GET", "/api/v49/spot-price", route_v49_spot_price, "iot"),
    ("GET", "/api/v49/spot-price/config", route_v49_spot_config_get, "iot"),
    ("POST", "/api/v49/spot-price/config", route_v49_spot_config_save, "iot"),
]
