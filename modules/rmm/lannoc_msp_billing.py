"""MSP billing: billable seats per customer, the prices and the CSV export."""
from __future__ import annotations

import csv
import datetime
import io
import re
from pathlib import Path
from typing import Any

from lannoc_common import csv_cell, now_iso, read_json, to_float, write_json
from lannoc_msp_fleet_data import customer_scope, fleet_agents, fleet_customers, fleet_mdm_devices, map_nodes, node_kind

# Price per month and seat. Z9 can't tell which endpoints are backed up, so backups aren't counted.
DEFAULT_BILLING_RATES: dict[str, float] = {
    "server": 25.0,
    "workstation": 8.0,
    "network_gear": 12.0,
    "mdm_device": 4.0,
}
SEATS = (("servers", "server"), ("workstations", "workstation"), ("network_gear", "network_gear"), ("mdm_devices", "mdm_device"))
NETWORK_TYPES = {"router", "switch", "firewall", "ap", "access_point", "gateway", "modem", "core_switch"}


def _price(value: Any, fallback: float) -> float:
    num = to_float(value)
    return fallback if num is None else max(0.0, round(num, 2))


def get_msp_billing_rates(data_dir: Path) -> dict[str, Any]:
    raw = read_json(data_dir / "v61_billing_rates.json", {})
    raw = raw if isinstance(raw, dict) else {}
    return {"currency": str(raw.get("currency") or "EUR"), "rates": {k: _price(raw.get(k), v) for k, v in DEFAULT_BILLING_RATES.items()}}


def save_msp_billing_rates(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    cur = get_msp_billing_rates(data_dir)
    sent = payload.get("rates") if isinstance(payload.get("rates"), dict) else payload
    rates = {k: _price(sent.get(k), v) for k, v in cur["rates"].items()}
    currency = str(payload.get("currency") or cur["currency"]).strip().upper()[:6]
    write_json(data_dir / "v61_billing_rates.json", {"currency": currency, **rates, "updated_at": now_iso()})
    return {"ok": True, "currency": currency, "rates": rates}


def get_msp_billing_summary(data_dir: Path, topology: dict[str, Any] | None = None, month: str = "", scope: list[str] | None = None) -> dict[str, Any]:
    """The seats as they are now; month is the label on the summary."""
    cfg = get_msp_billing_rates(data_dir)
    rows = {str(c.get("id") or ""): {"customer_name": str(c.get("name") or c.get("id") or ""), **{seat: 0 for seat, _ in SEATS}}
            for c in fleet_customers(data_dir, scope)}

    def count(customer_id: Any, seat: str) -> None:
        cid = str(customer_id or "")
        if cid not in rows:
            if scope is not None:
                return
            # no customer, or one that was deleted
            cid = ""
            rows.setdefault(cid, {"customer_name": "", **{s: 0 for s, _ in SEATS}})
        rows[cid][seat] += 1

    for a in fleet_agents(data_dir, scope):
        server = str(a.get("device_role") or "").lower() == "server" or "server" in str(a.get("os") or "").lower()
        count(a.get("customer_id"), "servers" if server else "workstations")
    for n in map_nodes(topology):
        if node_kind(n) in NETWORK_TYPES:
            count(n.get("customer_id"), "network_gear")
    for m in fleet_mdm_devices(data_dir, scope):
        count(m.get("customer_id"), "mdm_devices")

    out = [{"customer_id": cid or "default", **r, "total_seats": sum(r[seat] for seat, _ in SEATS),
            "monthly_total": round(sum(r[seat] * cfg["rates"][rate] for seat, rate in SEATS), 2)} for cid, r in rows.items()]
    out.sort(key=lambda x: (-x["monthly_total"], x["customer_name"]))
    return {
        "ok": True,
        "month": month or datetime.date.today().strftime("%Y-%m"),
        **cfg,
        "total_seats": sum(r["total_seats"] for r in out),
        "grand_total": round(sum(r["monthly_total"] for r in out), 2),
        "customers": out,
    }


def export_msp_billing_csv(data_dir: Path, topology: dict[str, Any] | None = None, month: str = "", scope: list[str] | None = None) -> str:
    data = get_msp_billing_summary(data_dir, topology, month, scope)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Month", "Customer ID", "Customer Name", "Servers", "Workstations", "Network Gear", "MDM Devices", "Total Seats", f"Monthly Total ({data['currency']})"])

    for r in data["customers"]:
        w.writerow([data["month"], csv_cell(r["customer_id"]), csv_cell(r["customer_name"]) or "No customer", *(r[seat] for seat, _ in SEATS),
                    r["total_seats"], f"{r['monthly_total']:.2f}"])
    return buf.getvalue()


def _month(req: Any) -> str | None:
    """This month, or None after answering 400: the seats are counted as they are now, so another month's would be made up."""
    month = req.query("month").strip()
    if month and not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month):
        req.send(400, {"ok": False, "error_key": "v61BillBadMonth", "error": "Give the month as YYYY-MM."})
        return None
    now = datetime.date.today().strftime("%Y-%m")
    if month and month != now:
        req.send(400, {"ok": False, "error_key": "v61BillPast", "error": "Z9 only knows the seats as they are now, so it can't show another month."})
        return None
    return now


def _route_summary(req: Any) -> None:
    month = _month(req)
    if month is not None:
        req.send(200, get_msp_billing_summary(req.data_dir, req.topology(), month, customer_scope(req)))


def _route_rates(req: Any) -> None:
    req.send(200, {"ok": True, **get_msp_billing_rates(req.data_dir)})


def _route_rates_save(req: Any) -> None:
    req.send_result(save_msp_billing_rates(req.data_dir, req.body()))


def _route_csv(req: Any) -> None:
    month = _month(req)
    if month is not None:
        # With a byte order mark, or a spreadsheet garbles names like "Mäkinen".
        req.send_bytes(200, "text/csv; charset=utf-8", export_msp_billing_csv(req.data_dir, req.topology(), month, customer_scope(req)).encode("utf-8-sig"),
                       {"Content-Disposition": f'attachment; filename="z9-msp-billing-{month}.csv"'})


ROUTES = [
    ("GET",  "/api/v61/msp-billing/summary",    _route_summary,    "psa_billing"),
    ("GET",  "/api/v61/msp-billing/rates",      _route_rates,      "psa_billing"),
    ("POST", "/api/v61/msp-billing/rates",      _route_rates_save, "psa_billing"),
    ("GET",  "/api/v61/msp-billing/export.csv", _route_csv,        "psa_billing"),
]
