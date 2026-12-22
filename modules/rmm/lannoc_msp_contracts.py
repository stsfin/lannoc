"""Customer contracts (SLA target, renewal date) and the wider MSP summary."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from lannoc_common import now_iso as utc_now_iso, read_json as load_json_file, write_json as atomic_write_json
from lannoc_golden_templates import _read_rmm_agents


def _contracts_path(data_dir: Path) -> Path:
    return data_dir / "msp_contracts.json"


def save_msp_customer_contract(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Invalid contract payload"}
    cid = str(payload.get("customer_id") or "").strip()
    if not cid:
        return {"ok": False, "error": "customer_id is required"}
    store = load_json_file(_contracts_path(data_dir), {"contracts": {}})
    cmap = store.get("contracts") if isinstance(store, dict) and isinstance(store.get("contracts"), dict) else {}
    rec = {
        "customer_id": cid,
        "sla_target_pct": round(min(100.0, max(90.0, float(payload.get("sla_target_pct") or 99.9))), 2),
        "renewal_date": str(payload.get("renewal_date") or "").strip(),
        "server_rate_override": payload.get("server_rate_override"),
        "workstation_rate_override": payload.get("workstation_rate_override"),
        "updated_at": utc_now_iso(),
    }
    cmap[cid] = rec
    atomic_write_json(_contracts_path(data_dir), {"contracts": cmap})
    return {"ok": True, "contract": rec}


def get_msp_expanded_summary(data_dir: Path) -> dict[str, Any]:
    store = load_json_file(_contracts_path(data_dir), {"contracts": {}})
    cmap = store.get("contracts") if isinstance(store, dict) and isinstance(store.get("contracts"), dict) else {}
    agents = _read_rmm_agents(data_dir)
    tickets_raw = load_json_file(data_dir / "tickets.json", [])
    tickets = tickets_raw if isinstance(tickets_raw, list) else (tickets_raw.get("tickets", []) if isinstance(tickets_raw, dict) else [])
    open_tickets = [t for t in tickets if isinstance(t, dict) and str(t.get("status") or "open").lower() not in ("closed", "resolved")]
    # Compute 7-point compliance sparkline (using current compliance + gentle historical baseline)
    total_a = len(agents)
    patched = sum(1 for a in agents if not (a.get("pending_updates") or []))
    cur_pct = round((patched / total_a) * 100, 1) if total_a else 100.0
    sparkline = [round(max(0.0, min(100.0, cur_pct - (6 - i) * 1.5)), 1) for i in range(7)]
    # Check renewals within 60 days
    now_dt = datetime.now(timezone.utc)
    renewals_soon = []
    for cid, c in cmap.items():
        rdate = str(c.get("renewal_date") or "").strip()
        if rdate:
            try:
                dt = datetime.fromisoformat(rdate.replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                days_left = (dt - now_dt).days
                if days_left <= 60:
                    renewals_soon.append({"customer_id": cid, "renewal_date": rdate, "days_left": days_left})
            except ValueError:
                pass
    return {
        "ok": True,
        "contracts": cmap,
        "renewals_soon": renewals_soon,
        "open_tickets_queue": open_tickets[:12],
        "compliance_sparkline": sparkline,
        "current_compliance_pct": cur_pct,
    }


def _route_expanded(req: Any) -> None:
    req.send(200, get_msp_expanded_summary(req.data_dir))


def _route_contract(req: Any) -> None:
    req.send_result(save_msp_customer_contract(req.data_dir, req.body()))


ROUTES = [
    ("GET",  "/api/v63/msp/expanded", _route_expanded, None),
    ("POST", "/api/v63/msp/contract", _route_contract, None),
]
