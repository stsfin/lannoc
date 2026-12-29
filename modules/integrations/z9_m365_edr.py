"""Microsoft 365 tenants and antivirus services of the customers: users, two-factor sign-in, licences and open alerts. Only reading.

The settings are in z9_phase27_ext.json (z9_msp_store.py), what was read in cloud_security.json."""
from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable

import z9_edr_services as edr
import z9_m365_reader as m365
from z9_common import KeyedError, now_iso, read_json, secret_for, write_json
from z9_msp_store import _LOCK, _load, _now_iso, _save

READ_EVERY_SEC = 3600.0
_HIDDEN = "••••••••"
_READ_LOCK = threading.Lock()  # one reading at a time


def _read_path(data_dir: Path) -> Path:
    return Path(data_dir) / "cloud_security.json"


def _readings(data_dir: Path) -> dict[str, Any]:
    return read_json(_read_path(data_dir), {}, dict)


def _keep(data_dir: Path, key: str, row: dict[str, Any] | None) -> None:
    with _LOCK:
        got = _readings(data_dir)
        got.pop(key, None)
        if row is not None:
            got[key] = row
        write_json(_read_path(data_dir), got)


def save_m365_tenant(data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    cid = str(body.get("customer_id") or "").strip()[:64]
    if body.get("remove") is True:
        return _remove(data_dir, "m365_tenants", cid, f"m365:{cid}")
    tid = str(body.get("tenant_id") or "").strip()[:80]
    client_id = str(body.get("client_id") or "").strip()[:80]
    if not cid or not tid:
        raise KeyedError("m365ErrFields", "Choose a customer and enter the tenant ID.")
    with _LOCK:
        st = _load(data_dir)
        prev = st["m365_tenants"].get(cid, {})
        sec = str(body.get("client_secret") or "").strip()
        rec = {"customer_id": cid, "tenant_id": tid, "client_id": client_id or str(prev.get("client_id") or ""),
               "client_secret": str(prev.get("client_secret") or "") if sec in ("", "__KEEP__") else sec, "updated_at": _now_iso()}
        st["m365_tenants"][cid] = rec
        _save(data_dir, st)
    if prev.get("tenant_id") != tid:
        _keep(data_dir, f"m365:{cid}", None)
    return {"ok": True, "tenant": _shown(rec)}


def save_edr_connector(data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    vendor = str(body.get("vendor") or "").strip().lower()
    if body.get("remove") is True:
        return _remove(data_dir, "edr_connectors", vendor, f"edr:{vendor}")
    if vendor not in edr.SERVICES:
        raise KeyedError("errUnknownAction", f"Unknown service: {vendor[:40]}")
    with _LOCK:
        st = _load(data_dir)
        prev = st["edr_connectors"].get(vendor, {})
        url = str(body.get("api_url") or prev.get("api_url") or edr.SERVICES[vendor].url).strip()[:240]
        key = str(body.get("api_key") or "").strip()
        rec = {"vendor": vendor, "enabled": body.get("enabled", True) is True, "api_url": edr.address(url),
               "api_key": secret_for("" if key == "__KEEP__" else key, prev.get("api_key"), url, prev.get("api_url") or url), "updated_at": _now_iso()}
        st["edr_connectors"][vendor] = rec
        _save(data_dir, st)
    return {"ok": True, "connector": _shown(rec)}


def _remove(data_dir: Path, kind: str, name: str, key: str) -> dict[str, Any]:
    with _LOCK:
        st = _load(data_dir)
        st[kind].pop(name, None)
        _save(data_dir, st)
    _keep(data_dir, key, None)
    return {"ok": True}


def _shown(rec: dict[str, Any]) -> dict[str, Any]:
    return {k: (_HIDDEN if k in ("client_secret", "api_key") and v else v) for k, v in rec.items()}


def get_integrations_summary(data_dir: Path) -> dict[str, Any]:
    with _LOCK:
        st, got = _load(data_dir), _readings(data_dir)
    tenants = [{**_shown(t), "reading": got.get(f"m365:{cid}")} for cid, t in st["m365_tenants"].items()]
    services = [{**_shown(c), "reading": got.get(f"edr:{v}")} for v, c in st["edr_connectors"].items()]
    return {"ok": True, "m365_tenants": tenants, "edr_connectors": services}


def _jobs(st: dict[str, Any]) -> dict[str, tuple[str, Callable[[], dict[str, Any]]]]:
    """{key: (name, what reads it)} of everything that has its settings"""
    jobs: dict[str, tuple[str, Callable[[], dict[str, Any]]]] = {}
    for cid, t in st["m365_tenants"].items():
        if t.get("client_id") and t.get("client_secret"):
            jobs[f"m365:{cid}"] = ("Microsoft 365", lambda t=t: m365.read_tenant(t["tenant_id"], t["client_id"], t["client_secret"]))
    for vendor, c in st["edr_connectors"].items():
        if vendor in edr.SERVICES and c.get("enabled") and c.get("api_key"):
            jobs[f"edr:{vendor}"] = (edr.SERVICES[vendor].name, lambda v=vendor, c=c: {"alerts": edr.open_alerts(v, c["api_url"], c["api_key"])})
    return jobs


def read_now(data_dir: Path, only: str = "", *, due_before: float | None = None, notify_fn: Callable[..., Any] | None = None) -> int:
    """Reads the services, or only the one with this key. Returns how many were asked. An error is kept beside the last good reading."""
    with _READ_LOCK:
        with _LOCK:
            jobs, had = _jobs(_load(data_dir)), _readings(data_dir)
        if only and only not in jobs:
            raise KeyedError("m365ErrNotSet", "Save all the settings of this service first.")
        todo = [k for k in jobs if (not only or k == only)
                and (due_before is None or float((had.get(k) or {}).get("tried_ts") or 0) <= due_before)]

        def one(key: str) -> tuple[str, dict[str, Any], list[dict[str, Any]]]:
            old = had.get(key) or {}
            try:
                row = {**jobs[key][1](), "read_at": now_iso(), "error": None}
            except KeyedError as exc:
                why = exc.refusal()
                return key, {**old, "tried_ts": time.time(), "error": {k: why[k] for k in ("error", "error_key", "error_params")}}, []
            known = {a["id"] for a in old.get("alerts") or []}
            # The first reading says what is open already; only what comes later is news.
            news = [a for a in row.get("alerts") or [] if a["id"] not in known and a["severity"] in ("high", "critical")] if old.get("read_at") else []
            return key, {**row, "tried_ts": time.time()}, news
        with ThreadPoolExecutor(max_workers=6) as pool:
            for key, row, news in pool.map(one, todo):
                with _LOCK:
                    still = key in _jobs(_load(data_dir))
                if not still:  # removed while it was read
                    continue
                _keep(data_dir, key, row)
                for a in news[:10] if notify_fn else []:
                    notify_fn("edr_alert", f"{key}:{a['id']}", f"{jobs[key][0]}: {a['title']}", " · ".join(x for x in (a["severity"], a["device"], a["url"]) if x))
    return len(todo)


def read_due(data_dir: Path, notify_fn: Callable[..., Any] | None = None) -> int:
    return read_now(data_dir, due_before=time.time() - READ_EVERY_SEC, notify_fn=notify_fn)


def _route_integrations_summary(req: Any) -> None:
    from z9_rmm_scope_gate import own_rows
    from z9_rmm_agent import rmm_group_customer_scope
    res = get_integrations_summary(req.data_dir)
    if rmm_group_customer_scope(req.data_dir, req.group()) is not None:  # one connector serves every customer
        res["edr_connectors"] = []
    req.send(200, {**res, "m365_tenants": own_rows(req, res["m365_tenants"])})


def _route_m365_save(req: Any) -> None:
    from z9_rmm_scope_gate import own_customers_only
    body = req.body()
    if own_customers_only(req, body.get("customer_id")):
        req.send_result(save_m365_tenant(req.data_dir, body))


def _route_edr_save(req: Any) -> None:
    from z9_rmm_scope_gate import own_customers_only
    if own_customers_only(req, ""):  # one connector for every customer
        req.send_result(save_edr_connector(req.data_dir, req.body()))


def _route_read(req: Any) -> None:
    from z9_rmm_scope_gate import own_customers_only
    kind, _, name = str(req.body().get("key") or "").partition(":")
    if own_customers_only(req, name if kind == "m365" else ""):
        read_now(req.data_dir, f"{kind}:{name}", notify_fn=req.service("alerts").notify)
        req.send(200, {"ok": True, "reading": _readings(req.data_dir).get(f"{kind}:{name}")})


ROUTES = [
    ("GET",  "/api/v56/integrations/summary",      _route_integrations_summary, "integrations"),
    ("POST", "/api/v56/integrations/m365/save",    _route_m365_save,            "integrations"),
    ("POST", "/api/v56/integrations/edr/save",     _route_edr_save,             "integrations"),
    ("POST", "/api/v56/integrations/read",         _route_read,                 "integrations"),
]
