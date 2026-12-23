#!/usr/bin/env python3
"""Checkmk REST API client (Raw / Enterprise / Cloud): host and service states, acknowledge, downtime."""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Any

from lannoc_common import KeyedError, number_between, open_url, secret_for, service_refused
from lannoc_router import error_answer

_SERVICE_STATES = {0: "OK", 1: "WARN", 2: "CRIT", 3: "UNKNOWN"}
_HOST_STATES = {0: "UP", 1: "DOWN", 2: "UNREACH"}
_WORST_FIRST = {"DOWN": 0, "CRIT": 1, "UNREACH": 2, "UNKNOWN": 3, "WARN": 4}
_SHOWN = 150
# Up to 2.4 the API is under "1.0", from 2.5 on under "v1". What answered last, by server address.
_api_version: dict[str, str] = {}


def _root(cfg: dict[str, Any]) -> str:
    base = str(cfg.get("url") or "").strip().rstrip("/")
    site = str(cfg.get("site") or "").strip().strip("/")
    if not base:
        raise KeyedError("cmkErrSetup", "Enter the address, the automation user and its secret.")
    if not base.startswith(("http://", "https://")):
        base = "https://" + base
    if "/check_mk" in base:
        return base.split("/check_mk", 1)[0] + "/check_mk/api/"
    return f"{base}/{urllib.parse.quote(site)}/check_mk/api/" if site else f"{base}/check_mk/api/"


def _send(cfg: dict[str, Any], url: str, method: str, body: dict[str, Any] | None, timeout: int) -> tuple[int, Any]:
    user, secret = str(cfg.get("username") or "").strip(), str(cfg.get("secret") or "").strip()
    if not user or not secret:
        raise KeyedError("cmkErrSetup", "Enter the address, the automation user and its secret.")
    headers = {"Authorization": f"Bearer {user} {secret}", "Accept": "application/json", "User-Agent": "Z9-Control-Center"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=None if body is None else json.dumps(body).encode("utf-8"), headers=headers, method=method)
    try:
        with open_url(req, timeout, insecure=bool(cfg.get("insecure"))) as resp:
            status, raw = resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        status, raw = exc.code, exc.read()
    text = raw.decode("utf-8", errors="replace").strip()
    try:
        answer = json.loads(text) if text else {}
    except ValueError:
        answer = None
    if isinstance(answer, dict):
        return status, answer
    if status < 300:  # a sign-in page or another web server
        raise KeyedError("cmkErrNotApi", "No Checkmk API at this address. Check the address and the site name.")
    return status, {"detail": f"HTTP {status}"}


def _cmk_request(cfg: dict[str, Any], method: str, endpoint: str, body: dict[str, Any] | None = None, timeout: int = 12) -> tuple[int, dict[str, Any]]:
    root = _root(cfg)
    first = _api_version.get(root, "1.0")
    status, answer = _send(cfg, f"{root}{first}/{endpoint.lstrip('/')}", method, body, timeout)
    if status == 404 and root not in _api_version:
        other = "v1"
        status2, answer2 = _send(cfg, f"{root}{other}/{endpoint.lstrip('/')}", method, body, timeout)
        if status2 != 404:
            first, status, answer = other, status2, answer2
    if status < 400:
        _api_version[root] = first
    return status, answer


def _refused(status: int, answer: dict[str, Any]) -> KeyedError:
    if status in (401, 403):
        return KeyedError("cmkErrLogin", "Checkmk refused the automation user or its secret.")
    return service_refused("Checkmk", status, answer.get("detail") or answer.get("title"))


def _states(cfg: dict[str, Any], kind: str, columns: list[str]) -> list[dict[str, Any]]:
    """The live state of every host or service. Checkmk 2.5 replaced the GET query with a POST one; older ones only know GET."""
    path = f"/domain-types/{kind}/collections/all"
    status, answer = _cmk_request(cfg, "POST", path, {"columns": columns})
    if status != 200:
        status_get, answer_get = _cmk_request(cfg, "GET", f"{path}?{urllib.parse.urlencode([('columns', c) for c in columns])}")
        if status_get == 200 or status in (404, 405):
            status, answer = status_get, answer_get
    if status != 200:
        raise _refused(status, answer)
    return [dict(row.get("extensions") or {}, _id=str(row.get("id") or row.get("title") or ""))
            for row in answer.get("value") or [] if isinstance(row, dict)]


def _problem(host: str, service: str, state: int, label: str, row: dict[str, Any]) -> dict[str, Any]:
    return {"host_name": host, "service": service, "state": state, "state_label": label,
            "output": str(row.get("plugin_output") or "")[:300], "acknowledged": bool(row.get("acknowledged")),
            "in_downtime": int(row.get("scheduled_downtime_depth") or 0) > 0}


def _live(cfg: dict[str, Any]) -> dict[str, Any]:
    more = ["state", "plugin_output", "acknowledged", "scheduled_downtime_depth"]
    hosts = _states(cfg, "host", ["name", *more])
    services = _states(cfg, "service", ["host_name", "description", *more])
    counts = {"hosts": len(hosts), "down": 0, "ok": 0, "warn": 0, "crit": 0, "unknown": 0, "downtime": 0}
    problems = []
    for row in hosts:
        label = _HOST_STATES.get(int(row.get("state") or 0), "UNREACH")
        if label != "UP":
            counts["down"] += 1
            problems.append(_problem(str(row.get("name") or row["_id"]), "", int(row["state"]), label, row))
    for row in services:
        label = _SERVICE_STATES.get(int(row.get("state") or 0), "UNKNOWN")
        counts[label.lower()] += 1
        if label != "OK":
            problems.append(_problem(str(row.get("host_name") or ""), str(row.get("description") or ""), int(row["state"]), label, row))
    counts["downtime"] = sum(int(row.get("scheduled_downtime_depth") or 0) > 0 for row in (*hosts, *services))
    # Those nobody has taken care of come first, then the worst.
    problems.sort(key=lambda p: (p["acknowledged"] or p["in_downtime"], _WORST_FIRST[p["state_label"]], p["host_name"].lower(), p["service"].lower()))
    return {"counts": counts, "problems": problems[:_SHOWN], "problem_total": len(problems)}


def test_checkmk_connection(cfg: dict[str, Any]) -> dict[str, Any]:
    """Reads what the card shows, so that a passed test means that the card works."""
    status, version = _cmk_request(cfg, "GET", "/version", timeout=8)
    if status != 200:
        raise _refused(status, version)
    return {"ok": True, "edition": version.get("edition") or "",
            "version": (version.get("versions") or {}).get("checkmk") or version.get("version") or "",
            "host_count": _live(cfg)["counts"]["hosts"]}


def fetch_checkmk_summary(cfg: dict[str, Any]) -> dict[str, Any]:
    if not cfg.get("enabled"):
        return {"ok": True, "enabled": False, "counts": {}, "problems": [], "problem_total": 0}
    return {"ok": True, "enabled": True, "fetched_at": datetime.now(timezone.utc).isoformat(), **_live(cfg)}


def acknowledge_checkmk_problem(cfg: dict[str, Any], host_name: str, service_description: str = "", comment: str = "",
                                sticky: bool = True) -> dict[str, Any]:
    host, service = _host(host_name), str(service_description or "").strip()
    kind = "service" if service else "host"
    body = {"acknowledge_type": kind, "host_name": host, "comment": (comment or "Acknowledged via Z9 Control Center")[:240],
            "sticky": bool(sticky), "persistent": False, "notify": False}
    if service:
        body["service_description"] = service
    status, answer = _cmk_request(cfg, "POST", f"/domain-types/acknowledge/collections/{kind}", body)
    if status not in (200, 201, 204):
        raise _refused(status, answer)
    return {"ok": True, "acknowledged": True, "host_name": host, "service": service}


def schedule_checkmk_downtime(cfg: dict[str, Any], host_name: str, service_description: str = "", duration_min: int = 60,
                              comment: str = "") -> dict[str, Any]:
    host, service = _host(host_name), str(service_description or "").strip()
    kind, start = "service" if service else "host", datetime.now(timezone.utc)
    body: dict[str, Any] = {
        "downtime_type": kind, "host_name": host, "start_time": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "end_time": (start + timedelta(minutes=duration_min)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "comment": (comment or "Scheduled via Z9 Control Center")[:240],
    }
    if service:
        body["service_descriptions"] = [service]
    status, answer = _cmk_request(cfg, "POST", f"/domain-types/downtime/collections/{kind}", body)
    if status not in (200, 201, 204):
        raise _refused(status, answer)
    return {"ok": True, "scheduled": True, "host_name": host, "service": service, "duration_min": duration_min}


def _host(name: Any) -> str:
    host = str(name or "").strip()
    if not host:
        raise KeyedError("cmkErrHost", "Choose a host.")
    return host


# ── Routes (/api/v59/checkmk: status, settings, test, acknowledge, downtime) ──

def _shown(cfg: dict[str, Any]) -> dict[str, Any]:
    return {"enabled": bool(cfg.get("enabled")), "url": str(cfg.get("url") or ""), "site": str(cfg.get("site") or ""),
            "username": str(cfg.get("username") or ""), "insecure": bool(cfg.get("insecure")), "has_secret": bool(cfg.get("secret"))}


def _with(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    """The saved settings with what the form sent."""
    cfg = dict(saved)
    for key, size in (("url", 300), ("site", 80), ("username", 80)):
        if key in body:
            cfg[key] = str(body[key] or "").strip()[:size]
    for key in ("enabled", "insecure"):
        if key in body:
            cfg[key] = bool(body[key])
    cfg["secret"] = secret_for(body.get("secret"), saved.get("secret"), cfg.get("url"), saved.get("url"))[:256]
    return cfg


def _route_checkmk_status(req: Any) -> None:
    cfg = dict(req.settings().get("checkmk") or {})
    try:
        summary = fetch_checkmk_summary(cfg)
    except Exception as exc:  # the form must still get its settings
        summary = {**error_answer(exc, "checkmk"), "enabled": True}
    req.send(200, {**summary, "config": _shown(cfg)})


def _route_checkmk_config(req: Any) -> None:
    body = req.body(allow_empty=False)

    def mutate(cur: dict) -> dict:
        cur["checkmk"] = _with(dict(cur.get("checkmk") or {}), body)
        return cur["checkmk"]
    req.send(200, {"ok": True, "config": _shown(req.update_settings(mutate))})


def _route_checkmk_test(req: Any) -> None:
    req.send(200, test_checkmk_connection(_with(dict(req.settings().get("checkmk") or {}), req.body(allow_empty=True))))


def _route_checkmk_acknowledge(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, acknowledge_checkmk_problem(dict(req.settings().get("checkmk") or {}), body.get("host_name"),
                                              service_description=str(body.get("service") or ""), comment=str(body.get("comment") or "")))


def _route_checkmk_downtime(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, schedule_checkmk_downtime(
        dict(req.settings().get("checkmk") or {}), body.get("host_name"), service_description=str(body.get("service") or ""),
        duration_min=int(number_between("duration_min", body.get("duration_min") or 60, 5, 10080)), comment=str(body.get("comment") or "")))


ROUTES = [
    ("GET",  "/api/v59/checkmk/status",       _route_checkmk_status,       None),
    ("POST", "/api/v59/checkmk/config",       _route_checkmk_config,       None),
    ("POST", "/api/v59/checkmk/test",         _route_checkmk_test,         None),
    ("POST", "/api/v59/checkmk/acknowledge",  _route_checkmk_acknowledge,  None),
    ("POST", "/api/v59/checkmk/downtime",     _route_checkmk_downtime,     None),
]
