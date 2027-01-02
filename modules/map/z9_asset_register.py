"""The hardware register (/api/v40/assets*): serial numbers, purchase and warranty dates of the devices on the map."""
from __future__ import annotations

import csv
import io
from typing import Any

from z9_backup import map_version
from z9_common import csv_cell, number_between, to_float
from z9_currency import get_server_currency_info


def maker_dates(data_dir: Any) -> dict[str, dict[str, str]]:
    """What the makers said about the endpoints that are linked to a device: {device id: {"purchaseDate", "warrantyEnd", "serial"}}."""
    from z9_cmdb_items import real_serial
    from z9_msp_fleet_data import fleet_agents, fleet_warranties
    looked_up = {str(w.get("device_id") or ""): w for w in fleet_warranties(data_dir)}
    out = {}
    for a in fleet_agents(data_dir):
        w = looked_up.get(a["agent_id"]) or a.get("warranty") or {}
        if a.get("linked_topology_node_id"):
            out.setdefault(str(a["linked_topology_node_id"]), {"purchaseDate": str(w.get("purchase_date") or "")[:10], "warrantyEnd": str(w.get("warranty_end") or "")[:10],
                                                              "serial": real_serial(a.get("serial_number"))})
    return out


def list_assets(topology: dict[str, Any], saved: dict[str, Any] | None = None, dates: dict[str, dict[str, str]] | None = None) -> dict[str, Any]:
    """dates: from maker_dates(), for what nobody has typed. "looked" names those fields."""
    nodes = (topology or {}).get("nodes") or []
    rows = []
    total_cost = 0.0
    for n in nodes:
        meta = n.get("asset") if isinstance(n.get("asset"), dict) else {}
        cost = to_float(meta.get("cost")) or 0.0
        said = (dates or {}).get(str(n.get("id") or "")) or {}
        total_cost += cost
        rows.append({
            "id": str(n.get("id") or ""),
            "label": str(n.get("label") or n.get("name") or n.get("id") or "?"),
            "vendor": str(n.get("vendor") or ""),
            "room": str(n.get("room") or ""),
            "serial": str(meta.get("serial") or said.get("serial") or ""),
            "purchaseDate": str(meta.get("purchaseDate") or said.get("purchaseDate") or ""),
            "warrantyEnd": str(meta.get("warrantyEnd") or said.get("warrantyEnd") or ""),
            "cost": cost,
            "looked": [k for k in said if said[k] and not meta.get(k)],
        })
    return {"ok": True, "totalCost": round(total_cost, 2), **get_server_currency_info(saved=saved), "assets": rows}


def update_node_asset(topology: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    nid = str(body.get("nodeId") or "").strip()
    node = next((n for n in (topology or {}).get("nodes") or [] if str(n.get("id")) == nid), None)
    if not node:
        raise ValueError("Device not found in topology")
    kept = node.get("asset") if isinstance(node.get("asset"), dict) else {}
    node["asset"] = {
        **kept,  # such as its ID in the CMDB
        "serial": str(body.get("serial") or "").strip()[:64],
        "purchaseDate": str(body.get("purchaseDate") or "").strip()[:20],
        "warrantyEnd": str(body.get("warrantyEnd") or "").strip()[:20],
        "cost": number_between("cost", body.get("cost") or 0, 0, 1_000_000_000),
    }
    return {"ok": True, "nodeId": nid, "asset": node["asset"]}


def export_assets_csv(topology: dict[str, Any], saved: dict[str, Any] | None = None, dates: dict[str, dict[str, str]] | None = None) -> str:
    cur = get_server_currency_info(saved=saved)["currency"]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Device", "Vendor", "Location", "Serial", "Purchase Date", "Warranty End", f"Cost ({cur})"])
    for r in list_assets(topology, saved=saved, dates=dates)["assets"]:
        w.writerow([csv_cell(r[k]) for k in ("label", "vendor", "room", "serial", "purchaseDate", "warrantyEnd", "cost")])
    return buf.getvalue()


def _route_assets_get(req: Any) -> None:
    req.send(200, list_assets(req.topology(), saved=req.settings(), dates=maker_dates(req.data_dir)))


def _route_assets_csv(req: Any) -> None:
    csv_bytes = export_assets_csv(req.topology(), saved=req.settings(), dates=maker_dates(req.data_dir)).encode("utf-8")
    req.send_bytes(200, "text/csv; charset=utf-8", csv_bytes,
                   {"Content-Disposition": 'attachment; filename="lannoc-assets.csv"'})


def _route_assets_save(req: Any) -> None:
    try:
        body = req.body(allow_empty=False)
        said = maker_dates(req.data_dir).get(str(body.get("nodeId") or "")) or {}
        with req.service("scan_lock"):  # a scan saving its older copy of the map would undo it
            topo = req.topology()
            node = next((n for n in topo.get("nodes") or [] if str(n.get("id")) == str(body.get("nodeId"))), {})
            kept = node.get("asset") if isinstance(node.get("asset"), dict) else {}
            # A date that was only shown here stays the maker's, so that a later answer of the maker still counts.
            body.update({k: "" for k, v in said.items() if v and str(body.get(k) or "") == v and not kept.get(k)})
            res = update_node_asset(topo, body)
            topo.setdefault("meta", {})["version"] = map_version(topo) + 1  # else a browser with the older map saves that over it
            req.service("save_topology")(topo)
        req.send(200, res)
    except Exception as exc:
        req.send(400, {"ok": False, "error": str(exc)})


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("GET",  "/api/v40/assets",             _route_assets_get,         None),
    ("GET",  "/api/v40/assets.csv",         _route_assets_csv,         None),
    ("POST", "/api/v40/assets/save",        _route_assets_save,        None),
]
