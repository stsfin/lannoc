"""MSP billing: billable seats per customer, the prices and the CSV export."""
from __future__ import annotations

import csv
import datetime
import io
from pathlib import Path
from typing import Any

from lannoc_common import now_iso, read_json as load_json_file, write_json as save_json_file
from lannoc_msp_fleet_data import _safe_list_agents, _safe_list_customers, _safe_list_mdm


DEFAULT_BILLING_RATES: dict[str, float] = {
    "server": 25.0,
    "workstation": 8.0,
    "network_gear": 12.0,
    "backup_seat": 10.0,
    "mdm_device": 4.0,
}


def get_msp_billing_rates(data_dir: Path) -> dict[str, Any]:
    raw = load_json_file(data_dir / "v61_billing_rates.json", {})
    if not isinstance(raw, dict):
        raw = {}
    rates = {k: float(raw.get(k, v)) for k, v in DEFAULT_BILLING_RATES.items()}
    return {
        "currency": str(raw.get("currency") or "EUR"),
        "rates": rates,
    }


def save_msp_billing_rates(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    cur = get_msp_billing_rates(data_dir)
    rates = dict(cur["rates"])
    in_rates = payload.get("rates") if isinstance(payload.get("rates"), dict) else payload
    for k in DEFAULT_BILLING_RATES:
        if k in in_rates:
            try:
                rates[k] = max(0.0, round(float(in_rates[k]), 2))
            except Exception:
                pass
    currency = str(payload.get("currency") or cur["currency"]).upper()[:6]
    saved = {"currency": currency, **rates, "updated_at": now_iso()}
    save_json_file(data_dir / "v61_billing_rates.json", saved)
    return {"ok": True, "currency": currency, "rates": rates}


def get_msp_billing_summary(data_dir: Path, topology: dict[str, Any] | None = None, month: str = "") -> dict[str, Any]:
    """Auto-count billable Servers, Workstations, Network Gear, Backup & MDM seats per Customer."""
    billing_month = (month or datetime.date.today().strftime("%Y-%m"))[:7]
    rate_cfg = get_msp_billing_rates(data_dir)
    rates = rate_cfg["rates"]
    currency = rate_cfg["currency"]

    agents = _safe_list_agents(data_dir)
    customers = _safe_list_customers(data_dir)
    mdm_devices = _safe_list_mdm(data_dir)
    nodes = (topology or {}).get("nodes") if isinstance(topology, dict) else []
    if not isinstance(nodes, list):
        nodes = []

    rows: dict[str, dict[str, Any]] = {}

    def _ensure(cid: str, name: str = "") -> dict[str, Any]:
        key = cid or "default"
        if key not in rows:
            rows[key] = {
                "customer_id": key,
                "customer_name": name or ("Default / Internal" if key == "default" else key),
                "servers": 0,
                "workstations": 0,
                "network_gear": 0,
                "backup_seats": 0,
                "mdm_devices": 0,
            }
        return rows[key]

    for c in customers:
        _ensure(str(c.get("id") or c.get("name") or "default"), str(c.get("name") or ""))

    for ag in agents:
        cid = str(ag.get("customer_id") or ag.get("site") or "default")
        r = _ensure(cid)
        role = str(ag.get("device_role") or "").lower()
        os_str = str(ag.get("os") or "").lower()
        if role == "server" or "server" in os_str or "linux" in os_str:
            r["servers"] += 1
        else:
            r["workstations"] += 1
        if ag.get("backup_enabled") or ag.get("has_backup"):
            r["backup_seats"] += 1

    net_types = {"router", "switch", "firewall", "ap", "access_point", "gateway", "modem", "core_switch"}
    for n in nodes:
        if not isinstance(n, dict):
            continue
        ntype = str(n.get("type") or "").lower()
        if ntype in net_types:
            cid = str(n.get("customer_id") or n.get("site") or "default")
            _ensure(cid)["network_gear"] += 1

    for m in mdm_devices:
        cid = str(m.get("customer_id") or m.get("tenant") or "default")
        _ensure(cid)["mdm_devices"] += 1

    summary_rows: list[dict[str, Any]] = []
    grand_total = 0.0
    total_seats = 0
    for r in rows.values():
        seats = r["servers"] + r["workstations"] + r["network_gear"] + r["backup_seats"] + r["mdm_devices"]
        amount = round(
            r["servers"] * rates["server"]
            + r["workstations"] * rates["workstation"]
            + r["network_gear"] * rates["network_gear"]
            + r["backup_seats"] * rates["backup_seat"]
            + r["mdm_devices"] * rates["mdm_device"],
            2,
        )
        grand_total = round(grand_total + amount, 2)
        total_seats += seats
        summary_rows.append({**r, "total_seats": seats, "monthly_total": amount})

    summary_rows.sort(key=lambda x: (-x["monthly_total"], x["customer_name"]))
    return {
        "ok": True,
        "month": billing_month,
        "currency": currency,
        "rates": rates,
        "total_seats": total_seats,
        "grand_total": grand_total,
        "customers": summary_rows,
    }


def export_msp_billing_csv(data_dir: Path, topology: dict[str, Any] | None = None, month: str = "") -> str:
    data = get_msp_billing_summary(data_dir, topology, month)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Month", "Customer ID", "Customer Name", "Servers", "Workstations", "Network Gear", "Backup Seats", "MDM Devices", "Total Seats", f"Monthly Total ({data['currency']})"])
    def _csv_safe(v: Any) -> str:
        s = str(v if v is not None else "")
        return ("'" + s) if s and s[0] in ("=", "+", "-", "@", "\t", "\r") else s

    for r in data["customers"]:
        w.writerow([
            _csv_safe(data["month"]), _csv_safe(r["customer_id"]), _csv_safe(r["customer_name"]),
            r["servers"], r["workstations"], r["network_gear"], r["backup_seats"], r["mdm_devices"],
            r["total_seats"], f"{r['monthly_total']:.2f}",
        ])
    return buf.getvalue()


def _route_summary(req: Any) -> None:
    req.send(200, get_msp_billing_summary(req.data_dir, req.topology(), month=req.query("month")))


def _route_rates(req: Any) -> None:
    req.send(200, {"ok": True, **get_msp_billing_rates(req.data_dir)})


def _route_rates_save(req: Any) -> None:
    req.send_result(save_msp_billing_rates(req.data_dir, req.body()))


def _route_csv(req: Any) -> None:
    month = req.query("month")
    req.send_bytes(200, "text/csv; charset=utf-8", export_msp_billing_csv(req.data_dir, req.topology(), month=month).encode("utf-8"),
                   {"Content-Disposition": f'attachment; filename="lannoc-msp-billing-{month or "current"}.csv"'})


ROUTES = [
    ("GET",  "/api/v61/msp-billing/summary",    _route_summary,    "psa_billing"),
    ("GET",  "/api/v61/msp-billing/rates",      _route_rates,      "psa_billing"),
    ("POST", "/api/v61/msp-billing/rates",      _route_rates_save, "psa_billing"),
    ("GET",  "/api/v61/msp-billing/export.csv", _route_csv,        "psa_billing"),
]
