"""Golden endpoint templates: how endpoints should be set up, which are not, and a fix for what Z9 can fix.

What an endpoint is like comes from its last check-in: disk encryption and waiting updates from the telemetry, the USB block
from the policy set in the USB guard, services from the service list. What it has not said is "not known", neither good nor
bad. The fix sends the USB block and the updates to endpoints that are online; encryption and services are for a person.
"""
from __future__ import annotations

import re
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from lannoc_common import NumberError, append_audit, now_iso, number_between, read_json, write_json
from lannoc_msp_fleet_data import customer_scope, fleet_agents
from lannoc_rmm_endpoint_tools import allowed, confirmed_actor
from lannoc_rmm_services import service_key

_LOCK = threading.Lock()
_UP = ("running", "active")
# A grant for 30 minutes locks itself again on the endpoint, so it counts as blocked: fixing it would cut the grant short.
_USB_BLOCKED = ("removable_blocked", "all_usb_disabled_server", "temp_30m_grant")


_LIST_LASTS = timedelta(days=7)  # the service list is read when somebody asks for it; an older one says nothing about today


def _golden_path(data_dir: Path) -> Path:
    return data_dir / "golden_templates.json"


def _load(data_dir: Path) -> list[dict[str, Any]]:
    raw = read_json(_golden_path(data_dir), {})
    rows = raw.get("templates") if isinstance(raw, dict) else None
    return [t for t in rows if isinstance(t, dict)] if isinstance(rows, list) else []


def _gone() -> dict[str, Any]:
    return {"ok": False, "error_key": "v63ErrGone", "error": "Golden template not found"}


def _find(data_dir: Path, tpl_id: str, scope: list[str] | None = None) -> dict[str, Any] | None:
    """A role limited to some customers also uses the templates for everybody."""
    return next((t for t in _load(data_dir) if t.get("id") == tpl_id and (scope is None or not t.get("customer_id") or t["customer_id"] in scope)), None)


def list_golden_templates(data_dir: Path, scope: list[str] | None = None) -> dict[str, Any]:
    return {"ok": True, "templates": [t for t in _load(data_dir) if scope is None or not t.get("customer_id") or t["customer_id"] in scope]}


def save_golden_template(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    """A new template, or with an id the changed fields of one that exists."""
    tid = str(payload.get("id") or "").strip()
    with _LOCK:
        rows = _load(data_dir)
        old = next((t for t in rows if t.get("id") == tid), None)
        if tid and old is None:
            return _gone()
        old = old or {}
        want = old.get("desired") or {}
        name = str(payload.get("name") or old.get("name") or "").strip()[:80]
        if not name:
            return {"ok": False, "error_key": "v63ErrName", "error": "Enter a name."}
        try:
            updates = int(number_between("max_pending_updates", payload.get("max_pending_updates", want.get("max_pending_updates", 5)), 0, 999))
        except NumberError as exc:
            return exc.refusal()
        services = payload.get("required_services", want.get("required_services"))
        tpl = {
            "id": tid or f"gtpl_{secrets.token_hex(4)}",
            "name": name,
            "customer_id": str(payload.get("customer_id", old.get("customer_id")) or "").strip(),
            "desired": {
                "required_services": [str(x).strip()[:120] for x in services if str(x).strip()][:50] if isinstance(services, list) else [],
                "usb_storage_blocked": payload.get("usb_storage_blocked", want.get("usb_storage_blocked")) is True,
                "bitlocker_required": payload.get("bitlocker_required", want.get("bitlocker_required")) is True,
                "max_pending_updates": updates,
            },
            "updated_at": now_iso(),
        }
        write_json(_golden_path(data_dir), {"templates": [t for t in rows if t.get("id") != tid] + [tpl]})
    return {"ok": True, "template": tpl}


def delete_golden_template(data_dir: Path, tpl_id: str) -> dict[str, Any]:
    with _LOCK:
        rows = _load(data_dir)
        left = [t for t in rows if t.get("id") != tpl_id]
        if len(left) == len(rows):
            return _gone()
        write_json(_golden_path(data_dir), {"templates": left})
    return {"ok": True, "deleted": tpl_id}


def _old(value: Any) -> bool:
    try:
        ts = datetime.fromisoformat(str(value or "").replace("Z", "+00:00"))
    except ValueError:
        return False
    return datetime.now(timezone.utc) - (ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)) > _LIST_LASTS


def _service_state(agent: dict[str, Any], name: str) -> bool | None:
    """Running or not, None: not known. A service goes by its name or the name shown for it; a watched one is checked every 5 minutes."""
    inv = agent.get("service_inventory") if isinstance(agent.get("service_inventory"), dict) else {}
    rows = [s for s in inv.get("services") or [] if isinstance(s, dict)]
    row = next((s for field in ("name", "display") for s in rows if service_key(s.get(field)) == service_key(name)), {})
    if not rows or _old(row.get("checked_at") or inv.get("scanned_at")):
        return None
    return str(row.get("status") or "").lower() in _UP


def _check(agent: dict[str, Any], want: dict[str, Any]) -> tuple[list[dict[str, Any]], list[str]]:
    """What is not as wanted, and what the endpoint has not reported."""
    drifts: list[dict[str, Any]] = []
    unknown: list[str] = []
    if want.get("bitlocker_required"):
        if agent["bitlocker_active"] is None:
            unknown.append("encryption")
        elif not agent["bitlocker_active"]:
            drifts.append({"field": "encryption", "expected": "on", "actual": "off"})
    most = int(want.get("max_pending_updates", 5))
    if not agent["updates_known"]:
        unknown.append("pending_updates")
    elif agent["pending_updates"] > most:
        drifts.append({"field": "pending_updates", "expected": f"<= {most}", "actual": agent["pending_updates"]})
    if want.get("usb_storage_blocked"):
        mode = str((agent.get("usb_policy") or {}).get("mode") or "allow")
        if mode not in _USB_BLOCKED:
            drifts.append({"field": "usb_storage_blocked", "expected": "removable_blocked", "actual": mode})
    for name in want.get("required_services") or []:
        running = _service_state(agent, name)
        if running is None:
            unknown.append(f"service:{name}")
        elif not running:
            drifts.append({"field": f"service:{name}", "expected": "running", "actual": "stopped/missing"})
    return drifts, unknown


def evaluate_golden_drift(data_dir: Path, tpl_id: str, scope: list[str] | None = None) -> dict[str, Any]:
    tpl = _find(data_dir, tpl_id, scope)
    if tpl is None:
        return _gone()
    results = []
    for a in fleet_agents(data_dir, scope):
        if tpl.get("customer_id") and a.get("customer_id") != tpl["customer_id"]:
            continue
        drifts, unknown = _check(a, tpl.get("desired") or {})
        results.append({"agent_id": a["agent_id"], "hostname": a.get("hostname") or a["agent_id"], "online": a["online"],
                        "compliant": False if drifts else None if unknown else True, "drifts": drifts, "unknown": unknown})
    good, bad = (sum(1 for r in results if r["compliant"] is x) for x in (True, False))
    return {"ok": True, "template_id": tpl_id, "template_name": tpl.get("name", ""), "total_checked": len(results), "compliant_count": good,
            "drift_count": bad, "unknown_count": len(results) - good - bad,
            "compliance_pct": round(good / (good + bad) * 100, 1) if good + bad else None, "results": results}


_SAFE_SVC_RE = re.compile(r"^[A-Za-z0-9_.@-]{1,120}$")
_LAST_GOLDEN_SCHED_TS = 0.0


def _has_escrowed_recovery_key(data_dir: Path, agent: dict[str, Any]) -> bool:
    """True only when a BitLocker or FileVault recovery key is already stored for this endpoint."""
    aid = str(agent.get("agent_id") or "")
    inv = agent.get("inventory") if isinstance(agent.get("inventory"), dict) else {}
    bl = inv.get("bitlocker") if isinstance(inv.get("bitlocker"), dict) else {}
    if agent.get("bitlocker_recovery_key") or bl.get("recovery_key") or bl.get("recovery_key_enc"):
        return True
    try:
        from lannoc_rmm_filevault import list_filevault_keys
        keys = list_filevault_keys(data_dir).get("keys") or []
        if any(str(k.get("agent_id") or "") == aid for k in keys):
            return True
    except Exception:
        pass
    return False


def _start_required_service(data_dir: Path, agent: dict[str, Any], svc_name: str, actor: str, dispatch_fn: Any = None) -> dict[str, Any]:
    if not _SAFE_SVC_RE.match(svc_name):
        return {"ok": False, "error": f"Invalid service name: {svc_name}"}
    from lannoc_rmm_agent import dispatch_signed_command, os_kind
    kind = os_kind(agent.get("os")) or "windows"
    if kind == "windows":
        shell, script = "powershell", f"Start-Service -Name '{svc_name}' -ErrorAction Stop"
    elif kind == "macos":
        shell, script = "bash", f"launchctl kickstart -k system/'{svc_name}'"
    else:
        shell, script = "bash", f"systemctl start '{svc_name}'"
    if dispatch_fn is not None:
        return dispatch_fn(agent["agent_id"], shell, script, f"Golden Template: start service {svc_name}")
    return dispatch_signed_command(data_dir, agent["agent_id"], script, shell=shell, script_name=f"Golden Template: start service {svc_name}", actor=actor)


def _enable_disk_encryption(data_dir: Path, agent: dict[str, Any], actor: str, dispatch_fn: Any = None) -> dict[str, Any]:
    if not _has_escrowed_recovery_key(data_dir, agent):
        return {"ok": False, "error": "Recovery key must be escrowed before enabling disk encryption"}
    from lannoc_rmm_agent import dispatch_signed_command, os_kind
    kind = os_kind(agent.get("os")) or "windows"
    if kind == "windows":
        shell = "powershell"
        script = "Enable-BitLocker -MountPoint $env:SystemDrive -RecoveryPasswordProtector -SkipHardwareTest -ErrorAction Stop"
    elif kind == "macos":
        shell = "bash"
        script = "fdesetup status | grep -q 'FileVault is On' || fdesetup enable -defer /tmp/z9-fv-defer.plist"
    else:
        return {"ok": False, "error": "Automatic disk encryption is supported on Windows and macOS endpoints"}
    if dispatch_fn is not None:
        return dispatch_fn(agent["agent_id"], shell, script, "Golden Template: enable disk encryption")
    return dispatch_signed_command(data_dir, agent["agent_id"], script, shell=shell, script_name="Golden Template: enable disk encryption", actor=actor)


def remediate_golden_drift(data_dir: Path, tpl_id: str, agent_ids: list[str] | None = None, scope: list[str] | None = None,
                           actor: str = "admin", may_update: bool = True, dispatch_fn: Any = None) -> dict[str, Any]:
    """Sends what can be fixed to online endpoints (USB block, updates, required services, and disk encryption when key is escrowed)."""
    from lannoc_rmm_agent import install_agent_updates
    from lannoc_rmm_usb_guard import apply_usb_policy
    ev = evaluate_golden_drift(data_dir, tpl_id, scope)
    if not ev.get("ok"):
        return ev
    agents_by_id = {str(a.get("agent_id") or ""): a for a in fleet_agents(data_dir, scope) if isinstance(a, dict)}
    chosen = {str(x) for x in agent_ids or []}
    queued, manual, failed, offline = [], [], [], 0
    for r in ev["results"]:
        if r["compliant"] is not False or (chosen and r["agent_id"] not in chosen):
            continue
        aid, who = r["agent_id"], {"agent_id": r["agent_id"], "hostname": r["hostname"]}
        ag = agents_by_id.get(aid) or {"agent_id": aid, "os": "windows"}
        fields = [d["field"] for d in r["drifts"]]
        fixes: dict[str, Any] = {
            "usb_storage_blocked": lambda a_id=aid: apply_usb_policy(data_dir, a_id, "disable_removable", actor=actor),
            "encryption": lambda a_obj=ag: _enable_disk_encryption(data_dir, a_obj, actor, dispatch_fn=dispatch_fn),
        }
        if may_update:
            fixes["pending_updates"] = lambda a_id=aid: install_agent_updates(data_dir, a_id, install_all_unblocked=True, actor=actor)
        for f in fields:
            if f.startswith("service:"):
                svc_nm = f.split(":", 1)[1]
                fixes[f] = lambda a_obj=ag, s_nm=svc_nm: _start_required_service(data_dir, a_obj, s_nm, actor, dispatch_fn=dispatch_fn)
        by_hand = [f for f in fields if f not in fixes]
        if by_hand:
            manual.append({**who, "fields": by_hand})
        todo = [f for f in fields if f in fixes]
        if todo and not r["online"]:
            offline += 1
            continue
        done = []
        for f in todo:
            res = fixes[f]()
            if res.get("ok"):
                done.append(f)
            else:
                failed.append({**who, "field": f, **{k: res[k] for k in ("error", "error_key", "error_params") if k in res}})
        if done:
            queued.append({**who, "actions": done})
            append_audit(data_dir, "rmm_golden_fix_sent", actor=actor, agent_id=aid, detail=f"{ev['template_name']}: {', '.join(done)}")
    return {"ok": True, "template_id": tpl_id, "queued_count": len(queued), "queued": queued, "manual": manual, "failed": failed, "skipped_offline": offline}


def run_scheduled_golden_checks(data_dir: Path, settings: dict[str, Any] | None = None, alert_fn: Any = None) -> dict[str, Any]:
    """Evaluate all golden templates and send an alert for any template with drifted endpoints."""
    templates = _load(data_dir)
    reports: list[dict[str, Any]] = []
    alerted = 0
    for tpl in templates:
        tid = str(tpl.get("id") or "")
        if not tid:
            continue
        ev = evaluate_golden_drift(data_dir, tid)
        if not ev.get("ok"):
            continue
        reports.append({"template_id": tid, "template_name": ev["template_name"], "drift_count": ev["drift_count"], "total_checked": ev["total_checked"]})
        if ev["drift_count"] > 0:
            drifted_hosts = [r["hostname"] for r in ev["results"] if r["compliant"] is False][:10]
            msg = f"Golden template '{ev['template_name']}' drift on {ev['drift_count']} endpoint(s): {', '.join(drifted_hosts)}"
            if alert_fn is not None:
                alert_fn("golden_template_drift", tid, ev["template_name"], msg)
            else:
                try:
                    from lannoc_alert_followup import follow_up
                    follow_up(data_dir, settings or {}, "drift", f"Golden Template Drift: {ev['template_name']}", msg, severity="warning")
                except Exception:
                    pass
            alerted += 1
    return {"ok": True, "checked": len(reports), "alerted": alerted, "reports": reports}


def maybe_run_scheduled_golden_checks(data_dir: Path, settings_loader: Any) -> bool:
    global _LAST_GOLDEN_SCHED_TS
    now = time.time()
    if (now - _LAST_GOLDEN_SCHED_TS) < 21600:
        return False
    _LAST_GOLDEN_SCHED_TS = now
    res = run_scheduled_golden_checks(data_dir, settings=settings_loader() if callable(settings_loader) else {})
    return bool(res.get("ok"))


# --- routes --------------------------------------------------------------------------------------------------------

def _may_change(req: Any, *customers: Any) -> bool:
    """Answers 403 when the role is limited to some customers and one of these (or "", everybody) is not among them."""
    scope = customer_scope(req)
    if scope is None or all(str(c or "") in scope for c in customers):
        return True
    req.send(403, {"ok": False, "error_key": "v63ErrScope", "error": "Your role is limited to some customers. It can only change what belongs to them."})
    return False


def _route_list(req: Any) -> None:
    if allowed(req, "rmm_view"):
        req.send(200, list_golden_templates(req.data_dir, customer_scope(req)))


def _route_drift(req: Any) -> None:
    if allowed(req, "rmm_view"):
        req.send_result(evaluate_golden_drift(req.data_dir, req.query("id"), customer_scope(req)))


def _route_save(req: Any) -> None:
    body = req.body()
    if not allowed(req, "rmm_agent_admin"):
        return
    old = _find(req.data_dir, str(body.get("id") or ""))
    owners = [body.get("customer_id", (old or {}).get("customer_id"))] + ([old.get("customer_id")] if old else [])
    if _may_change(req, *owners):
        req.send_result(save_golden_template(req.data_dir, body))


def _route_delete(req: Any) -> None:
    tid = str(req.body().get("id") or "")
    if not allowed(req, "rmm_agent_admin"):
        return
    old = _find(req.data_dir, tid)
    if old is None or _may_change(req, old.get("customer_id")):
        req.send_result(delete_golden_template(req.data_dir, tid))


def _route_remediate(req: Any) -> None:
    from lannoc_rmm_agent import check_rmm_permission
    body = req.body()
    ids = body.get("agent_ids") if isinstance(body.get("agent_ids"), list) else None
    if not allowed(req, "rmm_agent_admin", ids or ()):
        return
    actor = confirmed_actor(req, body)
    if actor:
        req.send_result(remediate_golden_drift(req.data_dir, str(body.get("id") or ""), agent_ids=ids, scope=customer_scope(req), actor=actor,
                                               may_update=check_rmm_permission(req.data_dir, req.group(), "rmm_updates")[0]))


ROUTES = [
    ("GET",  "/api/v63/golden-templates",           _route_list,      None),
    ("GET",  "/api/v63/golden-templates/drift",     _route_drift,     None),
    ("POST", "/api/v63/golden-templates/save",      _route_save,      None),
    ("POST", "/api/v63/golden-templates/delete",    _route_delete,    None),
    ("POST", "/api/v63/golden-templates/remediate", _route_remediate, None),
]
