"""Rules for syslog messages and SNMP traps: text that matches opens a ticket or runs a flow.

Both receivers call apply_syslog_rules() for every message they store. The rules live in settings["v50SyslogRules"].
"""
from __future__ import annotations

import re
import secrets
import threading
import time
from pathlib import Path
from typing import Any

from lannoc_common import KeyedError, list_full, now_iso

MAX_RULES = 40
_PAUSE_SEC = 60       # the same rule and sender act once a minute at most
_MAX_PER_HOUR = 20    # and one rule this often: the sender of a UDP packet can be made up
_LOCK = threading.Lock()
_LAST: dict[tuple[str, str], float] = {}
_RUNS: dict[str, list[float]] = {}
_HITS: dict[str, dict[str, Any]] = {}  # since the server started
_PRIORITY = {"emerg": "critical", "alert": "critical", "crit": "critical", "critical": "critical", "err": "high", "warn": "medium"}


def get_syslog_rules(saved: dict[str, Any]) -> list[dict[str, Any]]:
    arr = (saved or {}).get("v50SyslogRules")
    return [r for r in arr if isinstance(r, dict)] if isinstance(arr, list) else []


def save_syslog_rule(saved: dict[str, Any], body: dict[str, Any]) -> list[dict[str, Any]]:
    arr = get_syslog_rules(saved)
    if body.get("deleteId"):
        saved["v50SyslogRules"] = [r for r in arr if r.get("id") != str(body.get("deleteId"))]
        return saved["v50SyslogRules"]
    pat = str(body.get("pattern") or "").strip()
    try:
        if not pat or len(pat) > 160:
            raise re.error("1-160")
        re.compile(pat)
    except re.error as exc:
        raise KeyedError("errRegex", f"This search pattern is not valid: {exc}", {"reason": str(exc)}) from exc
    action = "ticket" if str(body.get("action") or "ticket") == "ticket" else "flow"
    flow_id = str(body.get("flowId") or "")
    if action == "flow":
        from lannoc_automation import list_flows
        if flow_id not in [str(f.get("id")) for f in list_flows(saved)]:
            raise ValueError("Flow not found")
    rid = str(body.get("id") or ("sr_" + secrets.token_hex(4)))
    others = [r for r in arr if r.get("id") != rid]
    if len(others) >= MAX_RULES:
        raise list_full(MAX_RULES)
    item = {"id": rid, "name": str(body.get("name") or pat)[:60], "pattern": pat, "action": action,
            "flowId": flow_id if action == "flow" else "", "enabled": bool(body.get("enabled", True))}
    saved["v50SyslogRules"] = [item, *others]
    return saved["v50SyslogRules"]


def _may_run(rule_id: str, source: str, now: float) -> bool:
    with _LOCK:
        runs = [t for t in _RUNS.get(rule_id, []) if now - t < 3600]
        if now - _LAST.get((rule_id, source), 0.0) < _PAUSE_SEC or len(runs) >= _MAX_PER_HOUR:
            return False
        _RUNS[rule_id] = [*runs, now]
        for k in [k for k, t in _LAST.items() if now - t >= _PAUSE_SEC]:
            del _LAST[k]
        _LAST[(rule_id, source)] = now
        return True


def _act(data_dir: Path, saved: dict[str, Any], topology: dict[str, Any], rule: dict[str, Any], event: dict[str, str]) -> None:
    source, message = event["source"], event["message"]
    who = event.get("label") or source
    if rule.get("action") == "ticket":
        from lannoc_tickets import create_ticket, list_tickets
        ref = f"syslog:{rule['id']}:{source}"
        if any(t.get("external_id") == ref and t.get("status") not in ("resolved", "closed") for t in list_tickets(data_dir)["tickets"]):
            return  # the ticket of the first message is still open
        create_ticket(data_dir, {"title": f"{rule.get('name')}: {who}", "description": f"{source}: {message}", "source": "syslog",
                                 "priority": _PRIORITY.get(event.get("severity") or "", "medium"), "external_id": ref}, actor="syslog rule")
        return
    from lannoc_automation import execute_flow
    execute_flow(saved, topology or {"nodes": []}, data_dir, str(rule.get("flowId") or ""), dry_run=False, initial_ctx={
        "trigger.reason": f"Syslog rule {rule.get('name')}: {source}", "node.ip": source, "node.label": who, "prev.output": message,
        "syslog.message": message, "syslog.severity": event.get("severity") or ""})


def apply_syslog_rules(data_dir: Path, saved: dict[str, Any], topology: dict[str, Any], event: dict[str, str], background: bool = True) -> list[str]:
    """Runs the rules this message matches, and returns their ids. event: source, message, severity and label."""
    started = []
    for rule in get_syslog_rules(saved):
        rid = str(rule.get("id") or "")
        try:
            if not rule.get("enabled", True) or not re.search(str(rule.get("pattern") or r"(?!)"), event["message"], re.I):
                continue
        except re.error:
            continue  # saved before patterns were cut to a length and no longer valid
        with _LOCK:
            hit = _HITS.setdefault(rid, {"count": 0, "last": "", "error": ""})
            hit["count"] += 1
            hit["last"] = now_iso()
        if not _may_run(rid, event["source"], time.time()):
            continue
        started.append(rid)

        def _run(rule: dict[str, Any] = rule, rid: str = rid) -> None:
            err = ""
            try:
                _act(data_dir, saved, topology, rule, event)
            except Exception as exc:
                err = str(exc)[:200]
                print(f"[syslog rule {rid}] {exc}", flush=True)
            _HITS[rid]["error"] = err
        if background:  # a flow can wait or call slow services; the receiver must keep reading
            threading.Thread(target=_run, daemon=True, name=f"syslog-rule-{rid}").start()
        else:
            _run()
    return started


def _view(saved: dict[str, Any]) -> dict[str, Any]:
    from lannoc_snmp_trap_receiver import listener_running
    from lannoc_syslog_traps import _SYSLOG_STATE
    return {"ok": True, "rules": [{**r, "hits": dict(_HITS.get(str(r.get("id")), {"count": 0, "last": "", "error": ""}))} for r in get_syslog_rules(saved)],
            "receiverRunning": bool(_SYSLOG_STATE["running"] or listener_running())}


def _route_get(req: Any) -> None:
    req.send(200, _view(req.settings()))


def _route_post(req: Any) -> None:
    body = req.body(allow_empty=False)
    rules = req.update_settings(lambda cur: save_syslog_rule(cur, body))
    req.send(200, _view({"v50SyslogRules": rules}))


ROUTES = [
    ("GET",  "/api/v50/syslog-rules", _route_get,  None),
    ("POST", "/api/v50/syslog-rules", _route_post, None),
]
