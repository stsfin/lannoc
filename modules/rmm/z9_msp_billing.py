"""MSP billing: billable seats per customer, the prices and the CSV export."""
from __future__ import annotations

import csv
import datetime
import io
import re
import threading
import time
from pathlib import Path
from typing import Any

from z9_common import csv_cell, now_iso, read_json, to_float, write_json
from z9_msp_fleet_data import customer_scope, fleet_agents, fleet_customers, fleet_mdm_devices, map_nodes, node_kind

_HIST_LOCK = threading.Lock()
_MAX_MONTHS = 36
_KEEP_EVERY_SEC = 3600
_kept_at = 0.0

# Price per month and seat.
DEFAULT_BILLING_RATES: dict[str, float] = {
    "server": 25.0,
    "workstation": 8.0,
    "network_gear": 12.0,
    "mdm_device": 4.0,
    "backup_agent": 5.0,
}
SEATS = (("servers", "server"), ("workstations", "workstation"), ("network_gear", "network_gear"), ("mdm_devices", "mdm_device"), ("backups", "backup_agent"))
NETWORK_TYPES = {"router", "switch", "firewall", "ap", "access_point", "gateway", "modem", "core_switch"}


def _price(value: Any, fallback: float) -> float:
    num = to_float(value)
    return fallback if num is None else max(0.0, round(num, 2))


def get_msp_billing_rates(data_dir: Path) -> dict[str, Any]:
    raw = read_json(data_dir / "v61_billing_rates.json", {})
    raw = raw if isinstance(raw, dict) else {}
    default_cur = __import__("z9_currency").get_server_currency(data_dir)
    return {"currency": str(raw.get("currency") or default_cur), "rates": {k: _price(raw.get(k), v) for k, v in DEFAULT_BILLING_RATES.items()}}


def save_msp_billing_rates(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    cur = get_msp_billing_rates(data_dir)
    sent = payload.get("rates") if isinstance(payload.get("rates"), dict) else payload
    rates = {k: _price(sent.get(k), v) for k, v in cur["rates"].items()}
    currency = str(payload.get("currency") or cur["currency"]).strip().upper()[:6]
    write_json(data_dir / "v61_billing_rates.json", {"currency": currency, **rates, "updated_at": now_iso()})
    return {"ok": True, "currency": currency, "rates": rates}


def _history_path(data_dir: Path) -> Path:
    return data_dir / "msp_billing_history.json"


def _load_snapshots(data_dir: Path) -> dict[str, dict[str, Any]]:
    raw = read_json(_history_path(data_dir), {})
    snaps = raw.get("snapshots") if isinstance(raw, dict) else None
    return {k: v for k, v in snaps.items() if isinstance(k, str) and isinstance(v, dict)} if isinstance(snaps, dict) else {}


def list_billing_months(data_dir: Path) -> list[str]:
    now_m = datetime.date.today().strftime("%Y-%m")
    months = {now_m, *_load_snapshots(data_dir).keys()}
    return sorted(months, reverse=True)


def _compute_live_summary(data_dir: Path, topology: dict[str, Any] | None, month: str, scope: list[str] | None) -> dict[str, Any]:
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

    from z9_rmm_endpoint_settings import endpoint_backup_state
    for a in fleet_agents(data_dir, scope):
        server = str(a.get("device_role") or "").lower() == "server" or "server" in str(a.get("os") or "").lower()
        count(a.get("customer_id"), "servers" if server else "workstations")
        if endpoint_backup_state(a).get("backed_up"):
            count(a.get("customer_id"), "backups")
    for n in map_nodes(topology):
        if node_kind(n) in NETWORK_TYPES:
            count(n.get("customerId") or n.get("customer_id"), "network_gear")
    for m in fleet_mdm_devices(data_dir, scope):
        count(m.get("customer_id"), "mdm_devices")

    out = [{"customer_id": cid or "default", **r, "total_seats": sum(r[seat] for seat, _ in SEATS),
            "monthly_total": round(sum(r[seat] * cfg["rates"][rate] for seat, rate in SEATS), 2)} for cid, r in rows.items()]
    out.sort(key=lambda x: (-x["monthly_total"], x["customer_name"]))
    return {
        "ok": True,
        "month": month,
        **cfg,
        "total_seats": sum(r["total_seats"] for r in out),
        "grand_total": round(sum(r["monthly_total"] for r in out), 2),
        "customers": out,
    }


def snapshot_billing_month(data_dir: Path, topology: dict[str, Any] | None = None, month: str = "") -> dict[str, Any]:
    """Record an unscoped billing snapshot for `month` (defaults to current YYYY-MM) on disk."""
    target_m = month or datetime.date.today().strftime("%Y-%m")
    snap = _compute_live_summary(data_dir, topology, target_m, scope=None)
    snap["captured_at"] = now_iso()
    with _HIST_LOCK:
        snaps = _load_snapshots(data_dir)
        snaps[target_m] = snap
        for stale in sorted(snaps.keys(), reverse=True)[_MAX_MONTHS:]:
            snaps.pop(stale, None)
        write_json(_history_path(data_dir), {"snapshots": snaps})
    return snap


def keep_billing_month(data_dir: Path, topology: dict[str, Any] | None = None) -> bool:
    """Called by the background loop: once an hour this month's bill is saved over the one before, so what stays is how the month
    ended, also when nobody opened the page. Nothing is kept before there is a customer."""
    global _kept_at
    if _kept_at and 0 <= time.time() - _kept_at < _KEEP_EVERY_SEC or not fleet_customers(data_dir):
        return False
    _kept_at = time.time()
    snapshot_billing_month(data_dir, topology)
    return True


def get_msp_billing_summary(data_dir: Path, topology: dict[str, Any] | None = None, month: str = "", scope: list[str] | None = None) -> dict[str, Any]:
    """This month: the seats as they are now. A past month: what keep_billing_month() saved last, for the customers in scope."""
    now_m = datetime.date.today().strftime("%Y-%m")
    target_m = month or now_m
    if target_m != now_m:
        snaps = _load_snapshots(data_dir)
        saved = snaps.get(target_m)
        if not saved:
            raise KeyError(target_m)
        custs = list(saved.get("customers") or [])
        if scope is not None:
            custs = [r for r in custs if str(r.get("customer_id") or "") in scope]
        return {
            **saved,
            "ok": True,
            "month": target_m,
            "is_snapshot": True,
            "available_months": list_billing_months(data_dir),
            "customers": custs,
            "total_seats": sum(int(r.get("total_seats") or 0) for r in custs),
            "grand_total": round(sum(float(r.get("monthly_total") or 0.0) for r in custs), 2),
        }

    live = _compute_live_summary(data_dir, topology, target_m, scope)
    live["is_snapshot"] = False
    live["available_months"] = list_billing_months(data_dir)
    return live


def export_msp_billing_csv(data_dir: Path, topology: dict[str, Any] | None = None, month: str = "", scope: list[str] | None = None) -> str:
    data = get_msp_billing_summary(data_dir, topology, month, scope)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Month", "Customer ID", "Customer Name", "Servers", "Workstations", "Network Gear", "MDM Devices", "Backups", "Total Seats", f"Monthly Total ({data['currency']})"])

    for r in data["customers"]:
        w.writerow([data["month"], csv_cell(r["customer_id"]), csv_cell(r["customer_name"]) or "No customer", *(r.get(seat, 0) for seat, _ in SEATS),
                    r["total_seats"], f"{r['monthly_total']:.2f}"])
    return buf.getvalue()


def _month(req: Any) -> str | None:
    """This month or a saved past month, or None after answering 400."""
    month = req.query("month").strip()
    if month and not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month):
        req.send(400, {"ok": False, "error_key": "v61BillBadMonth", "error": "Give the month as YYYY-MM."})
        return None
    now = datetime.date.today().strftime("%Y-%m")
    if month and month != now and month not in _load_snapshots(req.data_dir):
        req.send(400, {"ok": False, "error_key": "v61BillPast", "error": "No bill was saved for that month."})
        return None
    return month or now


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
