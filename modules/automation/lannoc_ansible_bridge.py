"""Semaphore UI and AWX (Ansible Tower): their templates and last runs, starting a template, and the saved connection."""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from lannoc_ansible import _no_permission
from lannoc_common import KeyedError, open_url, secret_for, service_refused, url_without_secrets


def _bridge_http(url: str, token: str, method: str = "GET", payload: dict[str, Any] | None = None, timeout: float = 6.0) -> Any:
    hdrs = {"Accept": "application/json", "Authorization": f"Bearer {token}"}
    data = None
    if payload is not None:
        hdrs["Content-Type"] = "application/json"
        data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with open_url(req, timeout, insecure=True) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        raise service_refused("AWX" if "/api/v2/" in url else "Semaphore", exc.code, exc.reason) from exc
    return json.loads(raw) if raw.strip() else {}


def fetch_bridge_status(settings: dict[str, Any]) -> dict[str, Any]:
    cfg = settings.get("ansibleBridge") if isinstance(settings.get("ansibleBridge"), dict) else {}
    provider = str(cfg.get("provider") or "none").strip().lower()
    url = str(cfg.get("url") or "").strip().rstrip("/")
    token = str(cfg.get("token") or "").strip()
    project_id = urllib.parse.quote(str(cfg.get("projectId") or "1").strip() or "1", safe="")

    if provider not in ("semaphore", "awx") or not url or not token:
        return {"ok": False, "configured": False, "provider": "none", "templates": [], "runs": []}
    if not url.startswith(("http://", "https://")):
        url = "http://" + url

    try:
        templates: list[dict[str, Any]] = []
        runs: list[dict[str, Any]] = []
        if provider == "semaphore":
            raw_t = _bridge_http(f"{url}/api/project/{project_id}/templates", token)
            if isinstance(raw_t, list):
                for tm in raw_t[:200]:
                    templates.append({
                        "id": tm.get("id"),
                        "name": str(tm.get("name") or f"Template {tm.get('id')}"),
                        "playbook": str(tm.get("playbook") or ""),
                    })
            raw_r = _bridge_http(f"{url}/api/project/{project_id}/tasks/last", token)
            if isinstance(raw_r, list):
                for rn in raw_r[:15]:
                    runs.append({
                        "id": rn.get("id"),
                        "templateId": rn.get("template_id"),
                        "name": str(rn.get("tpl_alias") or f"Task #{rn.get('id')}"),
                        "status": str(rn.get("status") or ""),
                        "created": str(rn.get("created") or ""),
                    })
        else:  # awx
            raw_t = _bridge_http(f"{url}/api/v2/job_templates/?page_size=200", token)
            for tm in (raw_t.get("results") or []):
                templates.append({
                    "id": tm.get("id"),
                    "name": str(tm.get("name") or f"Template {tm.get('id')}"),
                    "playbook": str(tm.get("playbook") or ""),
                })
            raw_r = _bridge_http(f"{url}/api/v2/jobs/?order_by=-id&page_size=15", token)
            for rn in (raw_r.get("results") or []):
                runs.append({
                    "id": rn.get("id"),
                    "templateId": rn.get("job_template"),
                    "name": str(rn.get("name") or f"Job #{rn.get('id')}"),
                    "status": str(rn.get("status") or ""),
                    "created": str(rn.get("created") or ""),
                })
        return {"ok": True, "configured": True, "provider": provider, "url": url_without_secrets(url), "templates": templates, "runs": runs}
    except Exception as exc:
        why = exc.refusal() if isinstance(exc, KeyedError) else {"ok": False, "error": str(exc)}
        return {**why, "configured": True, "provider": provider, "url": url_without_secrets(url), "templates": [], "runs": []}


def trigger_bridge_template(settings: dict[str, Any], template_id: Any) -> dict[str, Any]:
    cfg = settings.get("ansibleBridge") if isinstance(settings.get("ansibleBridge"), dict) else {}
    provider = str(cfg.get("provider") or "none").strip().lower()
    url = str(cfg.get("url") or "").strip().rstrip("/")
    token = str(cfg.get("token") or "").strip()
    project_id = urllib.parse.quote(str(cfg.get("projectId") or "1").strip() or "1", safe="")
    if provider not in ("semaphore", "awx") or not url or not token:
        raise ValueError("Semaphore / AWX bridge is not configured")
    if not url.startswith(("http://", "https://")):
        url = "http://" + url
    tid = int(template_id)
    if provider == "semaphore":
        res = _bridge_http(f"{url}/api/project/{project_id}/tasks", token, method="POST", payload={"template_id": tid})
        return {"ok": True, "provider": "semaphore", "task": res}
    res = _bridge_http(f"{url}/api/v2/job_templates/{tid}/launch/", token, method="POST", payload={})
    return {"ok": True, "provider": "awx", "job": res}


def _bridge_public(saved: dict[str, Any]) -> dict[str, Any]:
    cfg = saved.get("ansibleBridge") if isinstance(saved.get("ansibleBridge"), dict) else {}
    return {"provider": str(cfg.get("provider") or "none"), "url": str(cfg.get("url") or ""),
            "projectId": str(cfg.get("projectId") or "1"), "hasToken": bool(cfg.get("token"))}


def _route_bridge_get(req: Any) -> None:
    saved = req.settings()
    res = fetch_bridge_status(saved)
    if req.is_admin():
        res = {**res, "config": _bridge_public(saved)}
    req.send(200, res)


def _route_bridge_config(req: Any) -> None:
    if not req.is_admin():  # who may only run playbooks could otherwise send the saved token to a server of their own
        _no_permission(req, "settings:write")
        return
    body = req.body(allow_empty=False)
    prov = str(body.get("provider") or "none").strip().lower()
    if prov not in ("none", "semaphore", "awx"):
        raise ValueError("Invalid provider (expected none, semaphore, or awx)")

    def _mut(cur: dict[str, Any]) -> dict[str, Any]:
        prev = cur.get("ansibleBridge") if isinstance(cur.get("ansibleBridge"), dict) else {}
        tok = "" if prov == "none" else secret_for(body.get("token"), prev.get("token"), body.get("url"), prev.get("url"))
        cur["ansibleBridge"] = {
            "provider": prov,
            "url": str(body.get("url") or "").strip()[:240],
            "projectId": str(body.get("projectId") or "1").strip()[:32],
            "token": tok,
        }
        return cur
    cur = req.update_settings(_mut)
    st = fetch_bridge_status(cur) if prov != "none" else {"ok": True, "configured": False, "provider": "none"}
    req.send(200, {"ok": True, "bridge": {**st, "config": _bridge_public(cur)}})


def _route_bridge_trigger(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, trigger_bridge_template(req.settings(), body.get("templateId")))


ROUTES = [
    ("GET",  "/api/v30/ansible/bridge",          _route_bridge_get,      None),
    ("POST", "/api/v30/ansible/bridge/config",   _route_bridge_config,   None),
    ("POST", "/api/v30/ansible/bridge/trigger",  _route_bridge_trigger,  None),
]
