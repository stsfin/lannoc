"""Watchdogs (/api/v45/watchdogs*): web pages, ports and JSON answers checked every five minutes, with an alert when one fails."""
from __future__ import annotations

import json
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from lannoc_common import exact_now_iso, kept_url, read_json as _read_json, url_without_secrets, write_json as _write_json


def _watchdog_file(data_dir: Path) -> Path:
    return data_dir / "v45_watchdogs.json"


_WD_LOCK = threading.Lock()  # a round of checks takes seconds; what was saved or removed meanwhile must stay so
_WD_EVERY_SEC = 300
_WD_FAILS_BEFORE_ALERT = 2
_notify: Optional[Callable[..., Any]] = None  # AlertDispatcher.notify(kind, node_id, label, detail, ts)


def list_watchdogs(data_dir: Path) -> Dict[str, Any]:
    wds = _read_json(_watchdog_file(data_dir), [])
    if not isinstance(wds, list):
        wds = []
    passing = sum(1 for w in wds if w.get("lastOk") is True)
    failing = sum(1 for w in wds if w.get("lastOk") is False)
    shown = [{**w, "url": url_without_secrets(w.get("url"))} for w in wds]
    return {"ok": True, "watchdogs": shown, "total": len(wds), "passing": passing, "failing": failing}


def save_watchdog(data_dir: Path, payload: Dict[str, Any]) -> Dict[str, Any]:
    name = str(payload.get("name") or "").strip()
    url = str(payload.get("url") or "").strip()
    if not name or not url:
        return {"ok": False, "error_key": "errFillFields", "error": "Name and URL are required"}
    if not (url.startswith("http://") or url.startswith("https://")):
        url = "http://" + url
    wid = str(payload.get("id") or "").strip() or f"wd-{uuid.uuid4().hex[:8]}"
    with _WD_LOCK:
        entry = _save_watchdog_entry(data_dir, wid, name, url, payload)
    return {"ok": True, "watchdog": {**entry, "url": url_without_secrets(entry["url"])}}


def _save_watchdog_entry(data_dir: Path, wid: str, name: str, url: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    wds = _read_json(_watchdog_file(data_dir), [])
    if not isinstance(wds, list):
        wds = []
    prev = next((w for w in wds if w.get("id") == wid), {})
    entry = {
        "id": wid,
        "name": name[:80],
        "url": kept_url(url, prev.get("url"))[:600],
        "expectedStatus": int(payload.get("expectedStatus") or 200),
        "keyword": str(payload.get("keyword") or "").strip()[:120],
        "jsonPath": str(payload.get("jsonPath") or "").strip()[:120],
        "timeoutSec": max(2, min(30, int(payload.get("timeoutSec") or 6))),
        "verifyTls": bool(payload.get("verifyTls", False)),
        "lastOk": prev.get("lastOk"),
        "lastStatus": prev.get("lastStatus"),
        "lastLatencyMs": prev.get("lastLatencyMs"),
        "lastError": prev.get("lastError", ""),
        "lastCheck": prev.get("lastCheck", ""),
        "history": prev.get("history", [])[-20:],
        "fails": prev.get("fails", 0),
        "alerted": prev.get("alerted", False),
    }
    wds = [w for w in wds if w.get("id") != wid]
    wds.append(entry)
    _write_json(_watchdog_file(data_dir), wds)
    return entry


def delete_watchdog(data_dir: Path, wd_id: str) -> Dict[str, Any]:
    with _WD_LOCK:
        wds = _read_json(_watchdog_file(data_dir), [])
        if not isinstance(wds, list):
            wds = []
        before = len(wds)
        wds = [w for w in wds if w.get("id") != wd_id]
        _write_json(_watchdog_file(data_dir), wds)
    if len(wds) < before:
        _close_ticket(data_dir, wd_id)
    return {"ok": True, "deleted": before - len(wds)}


def _eval_json_path(obj: Any, expr: str) -> tuple[bool, str]:
    expr = expr.strip()
    if not expr:
        return True, ""
    if "=" in expr:
        path_part, expected = expr.split("=", 1)
        has_eq = True
    else:
        path_part, expected = expr, ""
        has_eq = False
    cur = obj
    for seg in path_part.strip().split("."):
        if isinstance(cur, dict) and seg in cur:
            cur = cur[seg]
        elif isinstance(cur, list) and seg.isdigit() and int(seg) < len(cur):
            cur = cur[int(seg)]
        else:
            return False, f"JSON key '{path_part}' missing"
    if has_eq and str(cur).lower() != expected.strip().lower():
        return False, f"JSON '{path_part}'={cur!r} != {expected.strip()!r}"
    return True, ""


def _check(w: Dict[str, Any]) -> Dict[str, Any]:
    """One request, judged by status, keyword and JSON path."""
    t0 = time.monotonic()
    ok, status_code, err = False, 0, ""
    try:
        ctx = None
        if str(w.get("url", "")).startswith("https://") and not w.get("verifyTls"):
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
        req = urllib.request.Request(w["url"], headers={"User-Agent": "Z9-Watchdog/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=int(w.get("timeoutSec") or 6), context=ctx) as resp:
                status_code = resp.status
                body = resp.read(262144).decode("utf-8", "ignore")
        except urllib.error.HTTPError as he:
            status_code = he.code
            body = he.read(65536).decode("utf-8", "ignore")
        exp_status = int(w.get("expectedStatus") or 200)
        if status_code != exp_status:
            err = f"HTTP {status_code} (expected {exp_status})"
        elif w.get("keyword") and w["keyword"] not in body:
            err = f"Keyword '{w['keyword']}' not found"
        elif w.get("jsonPath"):
            try:
                ok, err = _eval_json_path(json.loads(body), w["jsonPath"])
            except ValueError as je:
                err = f"Invalid JSON: {je}"
        else:
            ok = True
    except Exception as exc:
        err = str(exc)[:160]
    return {"ok": ok, "status": status_code, "ms": int((time.monotonic() - t0) * 1000), "err": err}


def _close_ticket(data_dir: Path, wd_id: str) -> None:
    from lannoc_alert_tickets import resolve_alert_autoclose
    resolve_alert_autoclose(data_dir, f"watchdog:{wd_id}")


def run_watchdogs(data_dir: Path, wd_id: Optional[str] = None) -> Dict[str, Any]:
    """Runs the checks. Two failures in a row open a ticket and send an alert; the ticket closes when the check passes."""
    wds = _read_json(_watchdog_file(data_dir), [])
    wds = [w for w in wds if isinstance(w, dict) and (not wd_id or w.get("id") == wd_id)] if isinstance(wds, list) else []
    if not wds:
        return list_watchdogs(data_dir)
    with ThreadPoolExecutor(max_workers=min(8, len(wds))) as pool:
        got = {(w.get("id"), w.get("url")): res for w, res in zip(wds, pool.map(_check, wds))}
    now = exact_now_iso()
    failed: List[Dict[str, Any]] = []
    recovered: List[str] = []
    with _WD_LOCK:
        cur = _read_json(_watchdog_file(data_dir), [])
        for w in cur:
            res = got.get((w.get("id"), w.get("url")))
            if res is None:
                continue
            w.update(lastOk=res["ok"], lastStatus=res["status"], lastLatencyMs=res["ms"], lastError=res["err"], lastCheck=now)
            w["history"] = [*(w.get("history") or []), {"ts": now, "ok": res["ok"], "ms": res["ms"], "status": res["status"]}][-20:]
            w["fails"] = 0 if res["ok"] else int(w.get("fails") or 0) + 1
            if res["ok"] and w.get("alerted"):
                w["alerted"] = False
                recovered.append(str(w["id"]))
            elif w["fails"] >= _WD_FAILS_BEFORE_ALERT and not w.get("alerted"):
                w["alerted"] = True
                failed.append(dict(w))
        _write_json(_watchdog_file(data_dir), cur)
    for w in failed:
        from lannoc_alert_tickets import ingest_alert_dedup
        text = f"Watchdog {w['name']} is failing: {w['lastError']}"
        ingest_alert_dedup(data_dir, f"watchdog:{w['id']}", text, "high",
                           i18n={"title_key": "v45TkWatchdog", "title_params": {"name": w["name"], "error": w["lastError"]}})
        if _notify:
            _notify("service_down", str(w["id"]), w["name"], text, now)
    for rid in recovered:
        _close_ticket(data_dir, rid)
    return list_watchdogs(data_dir)


def start_watchdog_checks(data_dir: Path, stop_event: threading.Event, notify: Optional[Callable[..., Any]] = None, log: Callable[[str], None] = print) -> None:
    """Runs the watchdogs every five minutes; before, only the button did."""
    global _notify
    _notify = notify

    def loop() -> None:
        from lannoc_modules import is_module_enabled
        while not stop_event.wait(_WD_EVERY_SEC):
            try:
                if is_module_enabled(data_dir, "services_view"):
                    run_watchdogs(data_dir)
            except Exception as exc:
                log(f"Watchdog check failed: {exc}")
    threading.Thread(target=loop, daemon=True, name="watchdogs").start()


def route_v45_watchdogs_list(req: Any) -> None:
    req.send(200, list_watchdogs(req.data_dir))


def route_v45_watchdogs_save(req: Any) -> None:
    req.send(200, save_watchdog(req.data_dir, req.body()))


def route_v45_watchdogs_delete(req: Any) -> None:
    req.send(200, delete_watchdog(req.data_dir, str(req.body().get("id") or "")))


def route_v45_watchdogs_run(req: Any) -> None:
    body = req.body(allow_empty=True)
    req.send(200, run_watchdogs(req.data_dir, body.get("id")))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET", "/api/v45/watchdogs", route_v45_watchdogs_list, "services_view"),
    ("POST", "/api/v45/watchdogs", route_v45_watchdogs_save, "services_view"),
    ("POST", "/api/v45/watchdogs/delete", route_v45_watchdogs_delete, "services_view"),
    ("POST", "/api/v45/watchdogs/run", route_v45_watchdogs_run, "services_view"),
]
