"""Tickets in an outside helpdesk (/api/v48/ticketing*): Zendesk, Jira, Zoho and Zammad."""
from __future__ import annotations

import base64
import json
import secrets
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from z9_common import read_json, secret_hint, write_json

TICKETING_PROVIDERS = ("zendesk", "jira", "zoho", "zammad")
_TICKETS_LOCK = threading.RLock()  # held while the ticket file is read, changed and written, never during a call to a helpdesk


def _tickets_path(data_dir: Path) -> Path:
    return Path(data_dir) / "v48_tickets.json"


def _load_tickets(data_dir: Path) -> list[dict[str, Any]]:
    arr = read_json(_tickets_path(data_dir), [])
    return arr if isinstance(arr, list) else []


def _save_tickets(data_dir: Path, items: list[dict[str, Any]]) -> None:
    write_json(_tickets_path(data_dir), items[:300])


def get_ticketing_config(saved: dict[str, Any]) -> dict[str, Any]:
    raw = (saved or {}).get("v48Ticketing")
    cfg = raw if isinstance(raw, dict) else {}
    return {
        "enabled": bool(cfg.get("enabled", False)),
        "provider": str(cfg.get("provider") or "zendesk"),
        "baseUrl": str(cfg.get("baseUrl") or ""),
        "email": str(cfg.get("email") or ""),
        "apiTokenMasked": secret_hint(str(cfg.get("apiToken") or "")),
        "hasToken": bool(cfg.get("apiToken")),
        "projectKey": str(cfg.get("projectKey") or ""),
        "issueType": str(cfg.get("issueType") or "Incident"),
        "defaultPriority": str(cfg.get("defaultPriority") or "high"),
        "autoCreateOnOutage": bool(cfg.get("autoCreateOnOutage", True)),
        "autoResolveOnRecovery": bool(cfg.get("autoResolveOnRecovery", True)),
        "deduplicateOpen": bool(cfg.get("deduplicateOpen", True)),
    }


def save_ticketing_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    cur = (saved or {}).get("v48Ticketing")
    cfg = dict(cur) if isinstance(cur, dict) else {}
    prov = str(body.get("provider") or cfg.get("provider") or "zendesk").strip().lower()
    if prov not in TICKETING_PROVIDERS:
        prov = "zendesk"
    cfg["enabled"] = bool(body.get("enabled", cfg.get("enabled", False)))
    cfg["provider"] = prov
    cfg["baseUrl"] = str(body.get("baseUrl") if "baseUrl" in body else cfg.get("baseUrl", "")).strip().rstrip("/")
    cfg["email"] = str(body.get("email") if "email" in body else cfg.get("email", "")).strip()
    new_tok = str(body.get("apiToken") or "").strip()
    if new_tok and not new_tok.startswith("••"):
        cfg["apiToken"] = new_tok
    cfg["projectKey"] = str(body.get("projectKey") if "projectKey" in body else cfg.get("projectKey", "")).strip()
    cfg["issueType"] = str(body.get("issueType") if "issueType" in body else cfg.get("issueType", "Incident")).strip() or "Incident"
    cfg["defaultPriority"] = str(body.get("defaultPriority") if "defaultPriority" in body else cfg.get("defaultPriority", "high")).strip() or "high"
    cfg["autoCreateOnOutage"] = bool(body.get("autoCreateOnOutage", cfg.get("autoCreateOnOutage", True)))
    cfg["autoResolveOnRecovery"] = bool(body.get("autoResolveOnRecovery", cfg.get("autoResolveOnRecovery", True)))
    cfg["deduplicateOpen"] = bool(body.get("deduplicateOpen", cfg.get("deduplicateOpen", True)))
    saved["v48Ticketing"] = cfg
    return get_ticketing_config(saved)


def _http_json(url: str, method: str = "GET", headers: dict[str, str] | None = None, payload: dict[str, Any] | None = None, timeout: int = 10) -> tuple[int, Any]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Accept", "application/json")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            txt = resp.read().decode("utf-8", errors="replace")
            try:
                return resp.status, json.loads(txt) if txt else {}
            except Exception:
                return resp.status, {"raw": txt[:400]}
    except urllib.error.HTTPError as e:
        body = ""
        try:
            body = e.read().decode("utf-8", errors="replace")[:400]
        except Exception:
            pass
        raise RuntimeError(f"HTTP {e.code}: {body or e.reason}") from e
    except Exception as e:
        raise RuntimeError(str(e)) from e


def _ticketing_auth_headers(cfg: dict[str, Any]) -> dict[str, str]:
    prov = str(cfg.get("provider") or "zendesk").lower()
    email = str(cfg.get("email") or "").strip()
    from z9_secret_refs import resolve_secret
    token = resolve_secret(str(cfg.get("apiToken") or ""))
    if prov == "zendesk":
        b64 = base64.b64encode(f"{email}/token:{token}".encode("utf-8")).decode("ascii")
        return {"Authorization": f"Basic {b64}"}
    if prov == "jira":
        b64 = base64.b64encode(f"{email}:{token}".encode("utf-8")).decode("ascii")
        return {"Authorization": f"Basic {b64}"}
    if prov == "zoho":
        hdr = {"Authorization": f"Zoho-oauthtoken {token}"}
        if cfg.get("projectKey"):
            hdr["orgId"] = str(cfg.get("projectKey"))
        return hdr
    # zammad
    return {"Authorization": f"Token token={token}"}


def test_ticketing_connection(saved: dict[str, Any]) -> dict[str, Any]:
    cfg = (saved or {}).get("v48Ticketing") or {}
    base = str(cfg.get("baseUrl") or "").rstrip("/")
    prov = str(cfg.get("provider") or "zendesk").lower()
    if not base:
        raise ValueError("Ticketing Base URL is required")
    hdrs = _ticketing_auth_headers(cfg)
    if prov == "zendesk":
        url = f"{base}/api/v2/users/me.json"
    elif prov == "jira":
        url = f"{base}/rest/api/3/myself"
    elif prov == "zoho":
        url = f"{base}/api/v1/departments"
    else:
        url = f"{base}/api/v1/users/me"
    status, data = _http_json(url, "GET", hdrs)
    who = ""
    if isinstance(data, dict):
        who = str(
            (data.get("user") or {}).get("email")
            or data.get("displayName")
            or data.get("email")
            or data.get("login")
            or "Connected"
        )
    return {"ok": True, "provider": prov, "status": status, "identity": who}


def list_psa_tickets(data_dir: Path) -> list[dict[str, Any]]:
    return _load_tickets(data_dir)


def create_psa_ticket(
    saved: dict[str, Any],
    data_dir: Path,
    subject: str,
    description: str,
    node_id: str = "",
    node_ip: str = "",
    priority: str = "",
    source: str = "manual",
) -> dict[str, Any]:
    cfg = (saved or {}).get("v48Ticketing") or {}
    subj = (str(subject or "").strip() or "Z9 Control Center Alert")[:160]
    desc = str(description or "").strip()[:4000]
    prio = str(priority or cfg.get("defaultPriority") or "high").strip().lower()
    prov = str(cfg.get("provider") or "zendesk").lower()

    # Deduplicate open ticket for same node + subject
    if cfg.get("deduplicateOpen", True) and (node_id or node_ip):
        with _TICKETS_LOCK:
            tickets = _load_tickets(data_dir)
            for tk in tickets:
                if tk.get("status") == "open" and (
                    (node_id and tk.get("nodeId") == node_id) or (node_ip and tk.get("nodeIp") == node_ip)
                ) and tk.get("subject") == subj:
                    tk["hitCount"] = int(tk.get("hitCount") or 1) + 1
                    tk["updatedAt"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                    _save_tickets(data_dir, tickets)
                    return {"ok": True, "deduplicated": True, "ticket": tk}

    remote_id = ""
    remote_url = ""
    remote_note = "Logged locally (ticketing integration disabled)"

    if cfg.get("enabled") and cfg.get("baseUrl") and cfg.get("apiToken"):
        base = str(cfg.get("baseUrl")).rstrip("/")
        hdrs = _ticketing_auth_headers(cfg)
        try:
            if prov == "zendesk":
                _, res = _http_json(
                    f"{base}/api/v2/tickets.json",
                    "POST",
                    hdrs,
                    {"ticket": {"subject": subj, "comment": {"body": desc}, "priority": prio, "tags": ["lan-noc", source]}},
                )
                tid = str((res.get("ticket") or {}).get("id") or "")
                remote_id = tid
                remote_url = f"{base}/agent/tickets/{tid}" if tid else ""
            elif prov == "jira":
                _, res = _http_json(
                    f"{base}/rest/api/3/issue",
                    "POST",
                    hdrs,
                    {
                        "fields": {
                            "project": {"key": str(cfg.get("projectKey") or "NOC")},
                            "summary": subj,
                            "description": {
                                "type": "doc",
                                "version": 1,
                                "content": [{"type": "paragraph", "content": [{"type": "text", "text": desc or subj}]}],
                            },
                            "issuetype": {"name": str(cfg.get("issueType") or "Incident")},
                        }
                    },
                )
                key = str(res.get("key") or res.get("id") or "")
                remote_id = key
                remote_url = f"{base}/browse/{key}" if key else ""
            elif prov == "zoho":
                _, res = _http_json(
                    f"{base}/api/v1/tickets",
                    "POST",
                    hdrs,
                    {
                        "subject": subj,
                        "description": desc,
                        "departmentId": str(cfg.get("projectKey") or ""),
                        "priority": prio.capitalize(),
                    },
                )
                tid = str(res.get("id") or res.get("ticketNumber") or "")
                remote_id = tid
                remote_url = str(res.get("webUrl") or "")
            else:  # zammad
                _, res = _http_json(
                    f"{base}/api/v1/tickets",
                    "POST",
                    hdrs,
                    {
                        "title": subj,
                        "group": str(cfg.get("projectKey") or "Users"),
                        "customer": str(cfg.get("email") or "noc@local"),
                        "article": {"subject": subj, "body": desc or subj, "type": "note", "internal": False},
                    },
                )
                tid = str(res.get("id") or "")
                remote_id = tid
                remote_url = f"{base}/#ticket/zoom/{tid}" if tid else ""
            remote_note = f"Created in {prov} (#{remote_id})"
        except Exception as exc:
            remote_note = f"Remote API error ({prov}): {exc}"

    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    tk = {
        "id": "tk_" + secrets.token_hex(4),
        "provider": prov,
        "remoteId": remote_id,
        "remoteUrl": remote_url,
        "remoteBase": str(cfg.get("baseUrl") or "").rstrip("/") if remote_id else "",
        "subject": subj,
        "description": desc,
        "nodeId": str(node_id or ""),
        "nodeIp": str(node_ip or ""),
        "priority": prio,
        "source": source,
        "status": "open",
        "hitCount": 1,
        "note": remote_note,
        "createdAt": now_iso,
        "updatedAt": now_iso,
    }
    with _TICKETS_LOCK:
        _save_tickets(data_dir, [tk, *_load_tickets(data_dir)])
    return {"ok": True, "deduplicated": False, "ticket": tk}


def _close_remote(cfg: dict[str, Any], prov: str, base: str, rid: str, note: str) -> None:
    """Closes the ticket in the helpdesk, or raises."""
    hdrs = _ticketing_auth_headers(cfg)
    if prov == "zendesk":
        _http_json(f"{base}/api/v2/tickets/{rid}.json", "PUT", hdrs, {"ticket": {"status": "solved", "comment": {"body": note}}})
    elif prov == "zammad":
        _http_json(f"{base}/api/v1/tickets/{rid}", "PUT", hdrs, {"state": "closed"})
    elif prov == "zoho":
        _http_json(f"{base}/api/v1/tickets/{rid}", "PATCH", hdrs, {"status": "Closed"})
    elif prov == "jira":  # a project names its own steps, so take the one that leads to a "done" status
        _, res = _http_json(f"{base}/rest/api/3/issue/{rid}/transitions", "GET", hdrs)
        step = next((t for t in (res.get("transitions") or []) if (((t.get("to") or {}).get("statusCategory") or {}).get("key")) == "done"), None)
        if not step:
            raise RuntimeError("Jira offers no step to a done status for this issue")
        _http_json(f"{base}/rest/api/3/issue/{rid}/transitions", "POST", hdrs, {"transition": {"id": str(step.get("id"))}})
    else:
        raise RuntimeError(f"Unknown helpdesk: {prov}")


def resolve_ticket(saved: dict[str, Any], data_dir: Path, ticket_id: str, resolution_note: str = "") -> dict[str, Any]:
    """Closes the ticket here and in the helpdesk that it was created in. "remote" says whether the helpdesk was updated
    (None: the ticket was never there)."""
    if not resolution_note:
        from z9_page_text import fmt_text, resolve_report_lang
        resolution_note = fmt_text(resolve_report_lang(saved), "repTicketResolvedBy", "Resolved by Z9 Control Center")
    cfg = (saved or {}).get("v48Ticketing") or {}
    found = next((x for x in _load_tickets(data_dir) if x.get("id") == ticket_id), None)
    if not found:
        raise ValueError("Ticket not found")
    text = str(resolution_note or "Resolved")
    note, remote = "", None
    if found.get("remoteId"):
        prov = str(found.get("provider") or "").lower()
        base = str(cfg.get("baseUrl") or "").rstrip("/")
        remote = False
        if not (cfg.get("enabled") and base and cfg.get("apiToken")):
            note = "Resolved locally only; the ticketing integration is off"
        elif prov != str(cfg.get("provider") or "zendesk").lower() or (found.get("remoteBase") or base) != base:
            note = f"Resolved locally only; the ticket is in another helpdesk ({prov})"  # its number means another ticket here
        else:
            try:
                _close_remote(cfg, prov, base, str(found["remoteId"]), text)
                remote = True
            except Exception as exc:
                note = f"Resolved locally; remote update failed: {exc}"
    with _TICKETS_LOCK:
        tickets = _load_tickets(data_dir)
        target = next((x for x in tickets if x.get("id") == ticket_id), None)
        if not target:
            raise ValueError("Ticket not found")
        target.update({"status": "resolved", "resolvedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "resolutionNote": text})
        if note:
            target["note"] = note
        _save_tickets(data_dir, tickets)
    return {"ok": True, "ticket": target, "remote": remote}


def route_v48_ticketing_get(req: Any) -> None:
    req.send(200, get_ticketing_config(req.settings()))


def route_v48_ticketing_tickets(req: Any) -> None:
    from z9_msp_fleet_data import customer_scope
    # They name no customer, so whoever is limited to some customers does not get them.
    req.send(200, {"ok": True, "tickets": list_psa_tickets(req.data_dir) if customer_scope(req) is None else []})


def route_v48_ticketing_save(req: Any) -> None:
    body = req.body()
    req.send(200, req.update_settings(lambda cur: save_ticketing_config(cur, body)))


def route_v48_ticketing_test(req: Any) -> None:
    req.body(allow_empty=True)
    req.send(200, test_ticketing_connection(req.settings()))


def route_v48_ticketing_create(req: Any) -> None:
    body = req.body()
    req.send(200, create_psa_ticket(
        req.settings(), req.data_dir,
        subject=str(body.get("subject") or "Z9 Control Center Alert"),
        description=str(body.get("description") or ""),
        node_id=str(body.get("nodeId") or ""),
        node_ip=str(body.get("nodeIp") or ""),
        priority=str(body.get("priority") or ""),
        source=str(body.get("source") or "manual"),
    ))


def route_v48_ticketing_resolve(req: Any) -> None:
    body = req.body()
    req.send(200, resolve_ticket(
        req.settings(), req.data_dir,
        str(body.get("id") or ""),
        str(body.get("note") or "Resolved by Z9 Control Center"),
    ))


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("GET", "/api/v48/ticketing/config", route_v48_ticketing_get, None),
    ("GET", "/api/v48/ticketing/tickets", route_v48_ticketing_tickets, None),
    ("POST", "/api/v48/ticketing/config", route_v48_ticketing_save, None),
    ("POST", "/api/v48/ticketing/test", route_v48_ticketing_test, None),
    ("POST", "/api/v48/ticketing/create", route_v48_ticketing_create, None),
    ("POST", "/api/v48/ticketing/resolve", route_v48_ticketing_resolve, None),
]
