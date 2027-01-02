"""The rack cabinets (/api/v24/racks) and what stands in them."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from z9_common import read_json as _read_json, to_float, write_json as _write_json
from z9_cmdb_history import record_racks
from z9_currency import currency_symbol, get_server_currency


def rack_file(data_dir: Path) -> Path:
    return data_dir / "rack_cabinets.json"


def _default_cabinets(data_dir: Path | None = None) -> list[dict[str, Any]]:
    sym = currency_symbol(get_server_currency(data_dir=data_dir))
    return [
        {
            "id": "rack-main",
            "name": "Main Homelab Rack",
            "width": "10in",   # "10in" (Homelab Mini-Rack) | "19in" (Standard)
            "totalU": 12,
            "kwhPrice": 0.15,
            "currency": sym,
            "slots": [],
        }
    ]


def load_rack_cabinets(data_dir: Path) -> list[dict[str, Any]]:
    raw = _read_json(rack_file(data_dir), None)
    return raw if isinstance(raw, list) and raw else _default_cabinets(data_dir)


def saved_racks(data_dir: Path) -> list[dict[str, Any]]:
    """The racks that somebody has saved, without the empty one that the rack page starts with."""
    return load_rack_cabinets(data_dir) if rack_file(data_dir).is_file() else []


def save_rack_cabinets(data_dir: Path, cabinets: list[dict[str, Any]], actor: str = "") -> list[dict[str, Any]]:
    before = load_rack_cabinets(data_dir)
    clean: list[dict[str, Any]] = []
    for idx, cab in enumerate(cabinets if isinstance(cabinets, list) else []):
        if not isinstance(cab, dict):
            continue
        width = "10in" if str(cab.get("width") or "").strip().lower() in ("10", "10in", "10\"") else "19in"
        try:
            total_u = max(4, min(48, int(cab.get("totalU") or 12)))
        except (TypeError, ValueError):
            total_u = 12
        slots_clean: list[dict[str, Any]] = []
        for s in (cab.get("slots") or []):
            if not isinstance(s, dict):
                continue
            try:
                start_u = max(1, min(total_u, int(s.get("startU") or 1)))
                height_u = max(1, min(total_u - start_u + 1, int(s.get("heightU") or 1)))
            except (TypeError, ValueError):
                continue
            watts = max(0.0, min(100000.0, to_float(s.get("watts")) or 0.0))
            slots_clean.append({
                "id": str(s.get("id") or f"slot-{start_u}"),
                "nodeId": str(s.get("nodeId") or ""),
                "label": str(s.get("label") or "Device")[:80],
                "startU": start_u,
                "heightU": height_u,
                "side": "rear" if str(s.get("side") or "").lower() == "rear" else "front",
                "watts": round(watts, 1),
                "color": str(s.get("color") or "#38bdf8")[:24],
                # Power feed (Rack designer): single PDU-A / PDU-B, or dual PSU on both.
                "dualPsu": bool(s.get("dualPsu")),
                "psuA": "pdu-b" if str(s.get("psuA") or "").lower() == "pdu-b" else "pdu-a",
                "psuB": (lambda v: v if v in ("pdu-a", "pdu-b") else "none")(str(s.get("psuB") or "").lower()),
            })
        default_sym = currency_symbol(get_server_currency(data_dir=data_dir))
        price = to_float(cab.get("kwhPrice"))
        kwh_price = 0.15 if price is None else max(0.0, min(10000.0, price))  # a kWh costs tens of yen or forints
        currency = str(cab.get("currency") or default_sym).strip()[:6] or default_sym
        clean.append({
            "id": str(cab.get("id") or f"rack-{idx + 1}")[:48],
            "name": str(cab.get("name") or f"Rack {idx + 1}")[:80],
            "width": width,
            "totalU": total_u,
            "kwhPrice": round(kwh_price, 4),
            "currency": currency,
            "slots": slots_clean,
            **({"tag": str(cab["tag"]).strip()[:40]} if str(cab.get("tag") or "").strip() else {}),  # its own ID in the CMDB
        })
        # power budget used by the Rack Power / PDU card (was dropped on save, so it was always 230 V / 16 A)
        for key, lo, hi in (("voltage", 90, 480), ("circuitAmps", 1, 125)):
            try:
                if cab.get(key) not in (None, ""):
                    clean[-1][key] = max(lo, min(hi, float(cab.get(key))))
            except (TypeError, ValueError):
                pass
    if not clean:
        clean = _default_cabinets(data_dir)
    _write_json(rack_file(data_dir), clean)
    record_racks(data_dir, before, clean, actor)
    return clean


def set_rack_tag(data_dir: Path, rack_id: str, tag: str, actor: str) -> None:
    save_rack_cabinets(data_dir, [{**r, "tag": tag} if r.get("id") == rack_id else r for r in load_rack_cabinets(data_dir)], actor)


def _route_racks_get(req: Any) -> None:
    req.send(200, {"ok": True, "cabinets": load_rack_cabinets(req.data_dir)})


def _route_racks_post(req: Any) -> None:
    body = req.body(allow_empty=True)
    req.send(200, {"ok": True, "cabinets": save_rack_cabinets(req.data_dir, body.get("cabinets") or [], req.actor())})


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("GET",  "/api/v24/racks",                       _route_racks_get,  None),
    ("POST", "/api/v24/racks",                       _route_racks_post, None),
]
