"""Watts and kWh of smart plugs with a meter (TP-Link Kasa over TCP 9999, or a value sent by another program), and their last readings."""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

from lannoc_common import now_iso, read_json, to_float, write_json

_LOCK = threading.Lock()
_MAX_HISTORY = 288  # a day, if a program reads them every five minutes


def _meters_path(data_dir: Path) -> Path:
    return Path(data_dir) / "smart_plug_meters.json"


def parse_kasa_emeter(emeter: Any) -> tuple[float | None, float | None]:
    """Extract (watts, total_kwh) from TP-Link Kasa emeter.get_realtime (both v1 W/kWh and v2 mW/Wh)."""
    if not isinstance(emeter, dict) or emeter.get("err_code"):
        return None, None
    watts: float | None = None
    if "power_mw" in emeter and emeter["power_mw"] is not None:
        mw = to_float(emeter.get("power_mw"))
        if mw is not None:
            watts = round(max(0.0, mw / 1000.0), 2)
    elif "power" in emeter and emeter["power"] is not None:
        w = to_float(emeter.get("power"))
        if w is not None:
            watts = round(max(0.0, w), 2)

    kwh: float | None = None
    if "total_wh" in emeter and emeter["total_wh"] is not None:
        wh = to_float(emeter.get("total_wh"))
        if wh is not None:
            kwh = round(max(0.0, wh / 1000.0), 3)
    elif "total" in emeter and emeter["total"] is not None:
        tk = to_float(emeter.get("total"))
        if tk is not None:
            kwh = round(max(0.0, tk), 3)
    return watts, kwh


def _load(data_dir: Path) -> dict[str, dict[str, Any]]:
    raw = read_json(_meters_path(data_dir), {})
    return {str(k): v for k, v in raw.items() if isinstance(v, dict)} if isinstance(raw, dict) else {}


def record_plug_reading(
    data_dir: Path,
    plug_id: str,
    watts: float | None,
    *,
    kwh_total: float | None = None,
    label: str = "",
    source: str = "kasa",
    node_id: str = "",
) -> dict[str, Any]:
    pid = str(plug_id or "").strip()
    if not pid:
        raise ValueError("plugId is required")
    ts = now_iso()
    w_val = round(max(0.0, float(watts)), 2) if watts is not None else None
    k_val = round(max(0.0, float(kwh_total)), 3) if kwh_total is not None else None
    with _LOCK:
        store = _load(data_dir)
        rec = dict(store.get(pid) or {"plugId": pid, "history": []})
        rec["plugId"] = pid
        if label:
            rec["label"] = str(label)[:80]
        rec["source"] = str(source or rec.get("source") or "kasa")[:32]
        if node_id:
            rec["nodeId"] = str(node_id)[:80]
        if w_val is not None:
            rec["watts"] = w_val
        if k_val is not None:
            rec["kwhTotal"] = k_val
        rec["updatedAt"] = ts
        hist = [h for h in (rec.get("history") or []) if isinstance(h, dict)]
        if w_val is not None or k_val is not None:
            sample: dict[str, Any] = {"ts": ts}
            if w_val is not None:
                sample["watts"] = w_val
            if k_val is not None:
                sample["kwh"] = k_val
            hist.append(sample)
        rec["history"] = hist[-_MAX_HISTORY:]
        store[pid] = rec
        write_json(_meters_path(data_dir), store)
        return rec


def list_plug_meters(data_dir: Path, plug_links: dict[str, str] | None = None) -> dict[str, Any]:
    store = _load(data_dir)
    links = plug_links if isinstance(plug_links, dict) else {}
    meters: list[dict[str, Any]] = []
    by_node: dict[str, dict[str, Any]] = {}
    for pid, rec in sorted(store.items()):
        nid = str(links.get(pid) or rec.get("nodeId") or "")
        item = {
            "plugId": pid,
            "label": str(rec.get("label") or pid),
            "source": str(rec.get("source") or "kasa"),
            "nodeId": nid,
            "watts": rec.get("watts"),
            "kwhTotal": rec.get("kwhTotal"),
            "updatedAt": str(rec.get("updatedAt") or ""),
            "history": (rec.get("history") or [])[-48:],
            "historyCount": len(rec.get("history") or []),
        }
        meters.append(item)
        if nid and item.get("watts") is not None:
            by_node[nid] = {
                "plugId": pid,
                "watts": item["watts"],
                "kwhTotal": item["kwhTotal"],
                "updatedAt": item["updatedAt"],
                "source": item["source"],
            }
    return {"ok": True, "meters": meters, "byNode": by_node}


def poll_kasa_plug(data_dir: Path, host: str, port: int = 9999, label: str = "", node_id: str = "") -> dict[str, Any]:
    from lannoc_tplink import probe_tplink_smarthome
    res = probe_tplink_smarthome(host, port=port)
    if not res.get("ok"):
        return res
    watts, kwh = parse_kasa_emeter(res.get("emeter"))
    if watts is None and kwh is None:
        return {"ok": False, "error": "This plug has no energy meter.", "error_key": "errPlugNoMeter", "alias": res.get("alias"), "model": res.get("model")}
    rec = record_plug_reading(
        data_dir,
        str(host).strip(),
        watts,
        kwh_total=kwh,
        label=label or str(res.get("alias") or host),
        source="kasa",
        node_id=node_id,
    )
    return {
        "ok": True,
        "plugId": rec["plugId"],
        "label": rec.get("label", ""),
        "model": res.get("model", ""),
        "relayState": res.get("relayState"),
        "watts": rec.get("watts"),
        "kwhTotal": rec.get("kwhTotal"),
        "historyCount": len(rec.get("history") or []),
    }


def _plug_links_from_settings(saved: dict[str, Any]) -> dict[str, str]:
    raw = (saved or {}).get("v53PlugLinks")
    return {str(k): str(v) for k, v in raw.items()} if isinstance(raw, dict) else {}


def _route_meters_list(req: Any) -> None:
    links = _plug_links_from_settings(req.settings())
    req.send(200, list_plug_meters(req.data_dir, plug_links=links))


def _route_meter_read(req: Any) -> None:
    body = req.body(allow_empty=False)
    kind = str(body.get("kind") or "kasa").strip().lower()
    if kind == "kasa":
        host = str(body.get("host") or body.get("target") or "").strip()
        port = int(body.get("port") or 9999)
        res = poll_kasa_plug(
            req.data_dir,
            host,
            port=port,
            label=str(body.get("label") or "").strip(),
            node_id=str(body.get("nodeId") or "").strip(),
        )
        req.send(200 if res.get("ok") else 400, res)
        return
    # Record a meter sample from another source (dirigera / homey / shelly / manual)
    plug_id = str(body.get("plugId") or body.get("target") or "").strip()
    watts = to_float(body.get("watts"))
    kwh = to_float(body.get("kwhTotal"))
    if not plug_id or (watts is None and kwh is None):
        req.send(400, {"ok": False, "error": "plugId and watts or kwhTotal are required"})
        return
    rec = record_plug_reading(
        req.data_dir,
        plug_id,
        watts,
        kwh_total=kwh,
        label=str(body.get("label") or "").strip(),
        source=kind,
        node_id=str(body.get("nodeId") or "").strip(),
    )
    req.send(200, {"ok": True, "meter": rec})


ROUTES = [
    ("GET", "/api/v62/smart-plugs/meters", _route_meters_list, None, "signed_in"),
    ("POST", "/api/v62/smart-plugs/meter-read", _route_meter_read, None, "settings:write"),
]
