"""The settings for Microsoft 365 tenants and EDR services. They are only saved: nothing reads from these services yet."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from lannoc_msp_store import _LOCK, _load, _now_iso, _save


def save_m365_tenant(data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    cid = str(body.get("customer_id") or "").strip()[:64]
    tid = str(body.get("tenant_id") or "").strip()[:80]
    client_id = str(body.get("client_id") or "").strip()[:80]
    if not cid or not tid:
        return {"ok": False, "error": "customer_id and tenant_id are required"}
    with _LOCK:
        st = _load(data_dir)
        prev = st.setdefault("m365_tenants", {}).get(cid, {})
        sec = str(body.get("client_secret") or "")
        if sec == "__KEEP__" or not sec:
            sec = str(prev.get("client_secret") or "")
        rec = {
            "customer_id": cid,
            "tenant_id": tid,
            "client_id": client_id,
            "client_secret": sec,
            "users_count": int(prev.get("users_count") or 0),
            "mfa_enrolled_pct": float(prev.get("mfa_enrolled_pct") or 0.0),
            "licenses_summary": prev.get("licenses_summary") or [],
            "last_synced_at": prev.get("last_synced_at") or "",
            "updated_at": _now_iso(),
        }
        st["m365_tenants"][cid] = rec
        _save(data_dir, st)
    return {"ok": True, "tenant": {k: ("••••••••" if k == "client_secret" and v else v) for k, v in rec.items()}}


def save_edr_connector(data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    vendor = str(body.get("vendor") or "").strip().lower()
    if vendor not in ("defender", "bitdefender", "sentinelone", "huntress"):
        return {"ok": False, "error": "vendor must be defender, bitdefender, sentinelone, or huntress"}
    with _LOCK:
        st = _load(data_dir)
        prev = st.setdefault("edr_connectors", {}).get(vendor, {})
        api_key = str(body.get("api_key") or "")
        if api_key == "__KEEP__" or not api_key:
            api_key = str(prev.get("api_key") or "")
        rec = {
            "vendor": vendor,
            "enabled": bool(body.get("enabled", True)),
            "api_url": str(body.get("api_url") or prev.get("api_url") or "").strip()[:240],
            "api_key": api_key,
            "updated_at": _now_iso(),
        }
        st["edr_connectors"][vendor] = rec
        _save(data_dir, st)
    return {"ok": True, "connector": {k: ("••••••••" if k == "api_key" and v else v) for k, v in rec.items()}}


def get_integrations_summary(data_dir: Path) -> dict[str, Any]:
    with _LOCK:
        st = _load(data_dir)
    tenants = [{k: ("••••••••" if k == "client_secret" and v else v) for k, v in t.items()} for t in (st.get("m365_tenants") or {}).values()]
    edr = [{k: ("••••••••" if k == "api_key" and v else v) for k, v in c.items()} for c in (st.get("edr_connectors") or {}).values()]
    return {"ok": True, "m365_tenants": tenants, "edr_connectors": edr, "edr_alerts": st.get("edr_alerts", [])[:50]}


def _route_integrations_summary(req: Any) -> None:
    from lannoc_rmm_scope_gate import own_rows
    res = get_integrations_summary(req.data_dir)
    req.send(200, {**res, "m365_tenants": own_rows(req, res["m365_tenants"])})


def _route_m365_save(req: Any) -> None:
    from lannoc_rmm_scope_gate import own_customers_only
    body = req.body()
    if own_customers_only(req, body.get("customer_id")):
        req.send_result(save_m365_tenant(req.data_dir, body))


def _route_edr_save(req: Any) -> None:
    from lannoc_rmm_scope_gate import own_customers_only
    if own_customers_only(req, ""):  # one connector for every customer
        req.send_result(save_edr_connector(req.data_dir, req.body()))


ROUTES = [
    ("GET",  "/api/v56/integrations/summary",      _route_integrations_summary, "integrations"),
    ("POST", "/api/v56/integrations/m365/save",    _route_m365_save,            "integrations"),
    ("POST", "/api/v56/integrations/edr/save",     _route_edr_save,             "integrations"),
]
