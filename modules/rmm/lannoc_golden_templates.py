"""Golden endpoint templates: how endpoints should be set up, and which are not."""
from __future__ import annotations

import secrets
from pathlib import Path
from typing import Any

from lannoc_common import now_iso as utc_now_iso, read_json as load_json_file, write_json as atomic_write_json


def _read_rmm_agents(data_dir: Path) -> list[dict[str, Any]]:
    raw = load_json_file(data_dir / "rmm_agents.json", {})
    if isinstance(raw, dict):
        agents = raw.get("agents")
        if isinstance(agents, dict):
            return [dict(v, agent_id=v.get("agent_id") or k) for k, v in agents.items() if isinstance(v, dict)]
        if isinstance(agents, list):
            return [a for a in agents if isinstance(a, dict)]
    return []


def _golden_path(data_dir: Path) -> Path:
    return data_dir / "golden_templates.json"


def list_golden_templates(data_dir: Path) -> dict[str, Any]:
    raw = load_json_file(_golden_path(data_dir), {"templates": []})
    tpls = raw.get("templates", []) if isinstance(raw, dict) else []
    return {"ok": True, "templates": [t for t in tpls if isinstance(t, dict)]}


def save_golden_template(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Invalid template payload"}
    name = str(payload.get("name") or "").strip()
    if not name:
        return {"ok": False, "error": "Template name is required"}
    store = load_json_file(_golden_path(data_dir), {"templates": []})
    tpls = [t for t in (store.get("templates", []) if isinstance(store, dict) else []) if isinstance(t, dict)]
    tid = str(payload.get("id") or "").strip() or f"gtpl_{secrets.token_hex(4)}"
    tpl = {
        "id": tid,
        "name": name,
        "scope": str(payload.get("scope") or "all").strip(),
        "customer_id": str(payload.get("customer_id") or "").strip(),
        "desired": {
            "required_services": [str(x).strip() for x in (payload.get("required_services") or []) if str(x).strip()],
            "dns_servers": [str(x).strip() for x in (payload.get("dns_servers") or []) if str(x).strip()],
            "usb_storage_blocked": bool(payload.get("usb_storage_blocked", False)),
            "bitlocker_required": bool(payload.get("bitlocker_required", False)),
            "max_pending_updates": max(0, int(payload.get("max_pending_updates") or 5)),
            "vlan_id": str(payload.get("vlan_id") or "").strip(),
        },
        "updated_at": utc_now_iso(),
    }
    replaced = False
    for i, existing in enumerate(tpls):
        if existing.get("id") == tid:
            tpls[i] = tpl
            replaced = True
            break
    if not replaced:
        tpls.append(tpl)
    atomic_write_json(_golden_path(data_dir), {"templates": tpls})
    return {"ok": True, "template": tpl}


def delete_golden_template(data_dir: Path, tpl_id: str) -> dict[str, Any]:
    store = load_json_file(_golden_path(data_dir), {"templates": []})
    tpls = [t for t in (store.get("templates", []) if isinstance(store, dict) else []) if isinstance(t, dict) and t.get("id") != tpl_id]
    atomic_write_json(_golden_path(data_dir), {"templates": tpls})
    return {"ok": True, "deleted": tpl_id}


def evaluate_golden_drift(data_dir: Path, tpl_id: str) -> dict[str, Any]:
    tpls = list_golden_templates(data_dir)["templates"]
    tpl = next((t for t in tpls if t.get("id") == tpl_id), None)
    if not tpl:
        return {"ok": False, "error": "Golden template not found"}
    desired = tpl.get("desired") or {}
    agents = _read_rmm_agents(data_dir)
    results = []
    compliant = 0
    for a in agents:
        if tpl.get("customer_id") and a.get("customer_id") != tpl.get("customer_id"):
            continue
        drifts = []
        tel = a.get("telemetry") if isinstance(a.get("telemetry"), dict) else {}
        if desired.get("bitlocker_required"):
            enc = str(tel.get("encryption_status") or a.get("encryption_status") or "").lower()
            if enc not in ("encrypted", "on", "enabled", "active", "protected"):
                drifts.append({"field": "encryption", "expected": "encrypted", "actual": enc or "unknown"})
        max_upd = int(desired.get("max_pending_updates", 5))
        pend = len(a.get("pending_updates") or []) if isinstance(a.get("pending_updates"), list) else int(tel.get("pending_updates") or 0)
        if pend > max_upd:
            drifts.append({"field": "pending_updates", "expected": f"<= {max_upd}", "actual": pend})
        if desired.get("usb_storage_blocked"):
            usb_pol = a.get("usb_policy") if isinstance(a.get("usb_policy"), dict) else {}
            if not usb_pol.get("block_storage"):
                drifts.append({"field": "usb_storage_blocked", "expected": True, "actual": False})
        req_svcs = desired.get("required_services") or []
        if req_svcs:
            svcs = tel.get("services") if isinstance(tel.get("services"), list) else []
            running = {str(s.get("name") or s).lower() for s in svcs if isinstance(s, str) or (isinstance(s, dict) and str(s.get("status", "")).lower() in ("running", "active"))}
            for rs in req_svcs:
                if rs.lower() not in running:
                    drifts.append({"field": f"service:{rs}", "expected": "running", "actual": "stopped/missing"})
        if not drifts:
            compliant += 1
        results.append({
            "agent_id": a.get("agent_id", ""),
            "hostname": a.get("hostname") or a.get("name") or a.get("agent_id", ""),
            "compliant": len(drifts) == 0,
            "drifts": drifts,
        })
    total = len(results)
    return {
        "ok": True,
        "template_id": tpl_id,
        "template_name": tpl.get("name", ""),
        "total_checked": total,
        "compliant_count": compliant,
        "compliance_pct": round((compliant / total) * 100, 1) if total else 100.0,
        "results": results,
    }


def remediate_golden_drift(data_dir: Path, tpl_id: str, agent_ids: list[str] | None = None) -> dict[str, Any]:
    ev = evaluate_golden_drift(data_dir, tpl_id)
    if not ev.get("ok"):
        return ev
    target_set = {str(x) for x in (agent_ids or []) if str(x).strip()}
    queued = []
    for r in ev.get("results", []):
        if r.get("compliant"):
            continue
        aid = r.get("agent_id", "")
        if target_set and aid not in target_set:
            continue
        queued.append({"agent_id": aid, "hostname": r.get("hostname"), "actions": [d["field"] for d in r.get("drifts", [])], "queued_at": utc_now_iso()})
    return {"ok": True, "template_id": tpl_id, "queued_count": len(queued), "queued": queued}


def _route_list(req: Any) -> None:
    req.send(200, list_golden_templates(req.data_dir))


def _route_drift(req: Any) -> None:
    req.send_result(evaluate_golden_drift(req.data_dir, req.query("id")))


def _route_save(req: Any) -> None:
    req.send_result(save_golden_template(req.data_dir, req.body()))


def _route_delete(req: Any) -> None:
    req.send_result(delete_golden_template(req.data_dir, str(req.body().get("id") or "")))


def _route_remediate(req: Any) -> None:
    body = req.body()
    req.send_result(remediate_golden_drift(req.data_dir, str(body.get("id") or ""), agent_ids=body.get("agent_ids") if isinstance(body.get("agent_ids"), list) else None))


ROUTES = [
    ("GET",  "/api/v63/golden-templates",           _route_list,      None),
    ("GET",  "/api/v63/golden-templates/drift",     _route_drift,     None),
    ("POST", "/api/v63/golden-templates/save",      _route_save,      None),
    ("POST", "/api/v63/golden-templates/delete",    _route_delete,    None),
    ("POST", "/api/v63/golden-templates/remediate", _route_remediate, None),
]
