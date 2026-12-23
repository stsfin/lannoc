#!/usr/bin/env python3
"""Z9 Control Center Phase 27.3 / 27.4 / 27.7 — Branded Customer Self-Service Portal,
Live Remote Windows Registry Editor (Silent Background Tools), and Microsoft 365 / EDR Sync.
"""
from __future__ import annotations

import hashlib
import json
import re
import secrets
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_LOCK = threading.RLock()
_VALID_HIVES = ("HKLM", "HKCU", "HKU", "HKCR", "HKCC")
_HIVE_ROOTS = {
    "HKLM": "HKEY_LOCAL_MACHINE",
    "HKCU": "HKEY_CURRENT_USER",
    "HKU": "HKEY_USERS",
    "HKCR": "HKEY_CLASSES_ROOT",
    "HKCC": "HKEY_CURRENT_CONFIG",
}
_SAFE_REG_PATH_RE = re.compile(r"^[A-Za-z0-9_\\.\-\s(){}:/+]{0,240}$")
_SAFE_REG_NAME_RE = re.compile(r"^[A-Za-z0-9_.\-\s@]{0,128}$")


def _store_path(data_dir: Path) -> Path:
    return Path(data_dir) / "z9_phase27_ext.json"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _sha256(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def _load(data_dir: Path) -> dict[str, Any]:
    p = _store_path(data_dir)
    base: dict[str, Any] = {
        "portal_tokens": [],
        "portal_tickets": [],
        "registry_snapshots": {},
        "m365_tenants": {},
        "edr_connectors": {},
        "edr_alerts": [],
    }
    if p.exists():
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                base.update(raw)
        except Exception:
            pass
    return base


def _save(data_dir: Path, st: dict[str, Any]) -> None:
    p = _store_path(data_dir)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


# ── 27.3 Branded Customer Self-Service Portal ────────────────────────────────
def create_portal_token(data_dir: Path, customer_id: str, label: str = "Primary Contact") -> dict[str, Any]:
    cid = str(customer_id or "").strip()[:64]
    if not cid:
        return {"ok": False, "error": "customer_id is required"}
    raw_tok = f"z9p_{secrets.token_urlsafe(24)}"
    rec = {
        "id": f"pt_{secrets.token_hex(5)}",
        "customer_id": cid,
        "label": str(label or "Customer Contact").strip()[:64],
        "token_hash": _sha256(raw_tok),
        "token_hint": raw_tok[:10] + "…",
        "created_at": _now_iso(),
        "revoked": False,
    }
    with _LOCK:
        st = _load(data_dir)
        st.setdefault("portal_tokens", []).append(rec)
        _save(data_dir, st)
    return {"ok": True, "token": raw_tok, "record": {k: v for k, v in rec.items() if k != "token_hash"}}


def authenticate_portal_token(data_dir: Path, raw_token: str) -> dict[str, Any] | None:
    tok = str(raw_token or "").strip()
    if tok.lower().startswith("bearer "):
        tok = tok[7:].strip()
    if not tok:
        return None
    h = _sha256(tok)
    with _LOCK:
        st = _load(data_dir)
        for rec in st.get("portal_tokens", []):
            if not rec.get("revoked") and rec.get("token_hash") == h:
                return {"id": rec["id"], "customer_id": rec["customer_id"], "label": rec["label"]}
    return None


def _ticket_shown(t: dict[str, Any]) -> dict[str, Any]:
    """What the customer sees of a ticket: the notes the technicians write are their own."""
    own = [{"author": n["author"][7:], "text": n.get("text"), "ts": n.get("at")} for n in t.get("notes") or [] if str(n.get("author") or "").startswith("portal:")]
    first = {"author": t.get("customer_name") or "", "text": t.get("description"), "ts": t.get("created_at")}
    return {"id": t.get("id"), "customer_id": t.get("customer_id"), "subject": t.get("title"), "status": t.get("status"),
            "created_at": t.get("created_at"), "messages": [first, *own]}


def portal_create_ticket(data_dir: Path, customer_id: str, author: str, subject: str, body: str) -> dict[str, Any]:
    """The ticket goes to the ticket desk, like one from a portal page or a phone."""
    from lannoc_msp_ops import create_ticket
    res = create_ticket(data_dir, {"title": subject, "description": body, "customer_id": customer_id, "customer_name": author,
                                   "source": "customer_portal"}, actor=f"portal:{author}")
    return {"ok": True, "ticket": _ticket_shown(res["ticket"])} if res.get("ok") else res


def portal_reply_ticket(data_dir: Path, customer_id: str, ticket_id: str, author: str, text: str) -> dict[str, Any]:
    from lannoc_msp_ops import list_tickets, update_ticket
    if not str(text or "").strip():
        return {"ok": False, "error": "Reply text is required"}
    tkt = next((t for t in list_tickets(data_dir)["tickets"] if t.get("id") == ticket_id and t.get("customer_id") == customer_id), None)
    if not tkt:
        return {"ok": False, "error": "Ticket not found"}
    reopen = {"status": "open"} if tkt.get("status") in ("resolved", "closed") else {}
    res = update_ticket(data_dir, {"id": ticket_id, "note": text, **reopen}, actor=f"portal:{author}")
    return {"ok": True, "ticket": _ticket_shown(res["ticket"])} if res.get("ok") else res


def move_old_portal_tickets(data_dir: Path) -> int:
    """Tickets used to be kept here, where no technician saw them. They join the ticket desk once."""
    from lannoc_msp_ops import create_ticket, update_ticket
    with _LOCK:
        st = _load(data_dir)
        old = [t for t in st.get("portal_tickets") or [] if isinstance(t, dict)]
        for t in reversed(old):
            first, *more = [m for m in t.get("messages") or [] if isinstance(m, dict)] or [{}]
            who = str(first.get("author") or "Customer")
            new = create_ticket(data_dir, {"title": t.get("subject") or t.get("id"), "description": first.get("text"), "customer_id": t.get("customer_id"),
                                           "customer_name": who, "source": "customer_portal"}, actor=f"portal:{who}")
            for m in more:
                update_ticket(data_dir, {"id": new["ticket"]["id"], "note": m.get("text")}, actor=f"portal:{m.get('author') or who}")
        if old:
            st["portal_tickets"] = []
            _save(data_dir, st)
    return len(old)


def list_portal_tokens(data_dir: Path) -> list[dict[str, Any]]:
    with _LOCK:
        return [{k: v for k, v in r.items() if k != "token_hash"} for r in _load(data_dir)["portal_tokens"] if not r.get("revoked")]


def revoke_portal_token(data_dir: Path, token_id: str) -> dict[str, Any]:
    with _LOCK:
        st = _load(data_dir)
        rec = next((r for r in st["portal_tokens"] if r.get("id") == token_id), None)
        if rec:
            rec["revoked"] = True
            _save(data_dir, st)
    return {"ok": True, "revoked": token_id}


def get_portal_view(data_dir: Path, customer_id: str, agents: list[dict[str, Any]], invoices: list[dict[str, Any]]) -> dict[str, Any]:
    cid = str(customer_id or "").strip()
    from lannoc_msp_ops import list_tickets
    tkts = [_ticket_shown(t) for t in list_tickets(data_dir)["tickets"] if cid and t.get("customer_id") == cid]
    my_assets = [
        {
            "agent_id": a.get("agent_id"),
            "hostname": a.get("hostname"),
            "os": a.get("os"),
            "online": bool(a.get("online")),
            "ip": a.get("ip") or a.get("source_ip") or "",
        }
        for a in (agents or [])
        if str(a.get("customer_id") or a.get("customer") or "").strip() == cid and not a.get("revoked")
    ]
    my_invs = [inv for inv in (invoices or []) if inv.get("customer_id") == cid]
    return {"ok": True, "customer_id": cid, "tickets": tkts, "assets": my_assets, "invoices": my_invs}


# ── 27.4 Live Remote Windows Registry Editor (Silent Background Tools) ───────
def build_registry_op_script(action: str, hive: str, subkey: str, name: str = "", value: str = "", reg_type: str = "String") -> tuple[str | None, str]:
    act = str(action or "list").strip().lower()
    if act not in ("list", "set", "delete_value"):
        return None, f"Unsupported registry action '{act}'"
    hv = str(hive or "HKLM").strip().upper()
    if hv not in _VALID_HIVES:
        return None, f"Invalid registry hive '{hv}'"
    sk = str(subkey or "").strip().lstrip("\\")
    if not _SAFE_REG_PATH_RE.match(sk):
        return None, "Invalid registry subkey path"
    nm = str(name or "").strip()
    if not _SAFE_REG_NAME_RE.match(nm):
        return None, "Invalid registry value name"
    # Only HKLM: and HKCU: exist as PowerShell drives by default, so address every hive through the Registry
    # provider. HKCU is the hive of the account the agent runs as (SYSTEM), not the signed-in user's.
    ps_path = f"Registry::{_HIVE_ROOTS[hv]}\\{sk}" if sk else f"Registry::{_HIVE_ROOTS[hv]}"
    p_esc = ps_path.replace("'", "''")
    n_esc = nm.replace("'", "''")

    if act == "list":
        ps = (
            "$ErrorActionPreference='SilentlyContinue'\n"
            f"$p = '{p_esc}'\n"
            "$subkeys = @(Get-ChildItem -LiteralPath $p | Select-Object -First 120 -ExpandProperty PSChildName)\n"
            "$vals = @()\n"
            "$item = Get-Item -LiteralPath $p\n"
            "if ($item) {\n"
            "  foreach ($vn in $item.GetValueNames()) {\n"
            "    $vals += @{ name=$vn; kind=([string]$item.GetValueKind($vn)); value=([string]$item.GetValue($vn)).Substring(0,[Math]::Min(400,([string]$item.GetValue($vn)).Length)) }\n"
            "  }\n"
            "}\n"
            "if (-not $item) { Write-Error ('Registry key not found: ' + $p); exit 1 }\n"
            # Posted through the RMM Scripting SDK that dispatch injects (agent config, `server` key, TLS pin).
            "$ErrorActionPreference='Stop'\n"
            "if (-not $script:_lmCfg) { throw 'Agent config not found' }\n"
            f"Invoke-RmmCallback @{{ hive='{hv}'; subkey='{sk.replace(chr(39), chr(39)*2)}'; subkeys=$subkeys; values=$vals }} '/api/v56/rmm-agent/registry/callback'\n"
            "Write-Output ('OK:' + $subkeys.Count + ':' + $vals.Count)\n"
        )
        return "powershell", ps

    if act == "set":
        if not nm:
            return None, "Value name is required"
        rt = reg_type if reg_type in ("String", "ExpandString", "DWord", "QWord") else "String"
        v_esc = str(value or "").replace("'", "''")
        # New-Item -Force on an existing registry key recreates it and drops its other values: only create a missing key.
        return "powershell", f"$ErrorActionPreference='Stop'; if (-not (Test-Path -LiteralPath '{p_esc}')) {{ New-Item -Path '{p_esc}' -Force | Out-Null }}; New-ItemProperty -LiteralPath '{p_esc}' -Name '{n_esc}' -Value '{v_esc}' -PropertyType {rt} -Force | Out-Null; Write-Output 'OK:set'"

    if not nm:
        return None, "Value name is required"
    return "powershell", f"$ErrorActionPreference='Stop'; Remove-ItemProperty -LiteralPath '{p_esc}' -Name '{n_esc}' -Force; Write-Output 'OK:deleted'"


def store_registry_snapshot(data_dir: Path, agent_id: str, body: dict[str, Any]) -> dict[str, Any]:
    snap = {
        "hive": str(body.get("hive") or "HKLM")[:8],
        "subkey": str(body.get("subkey") or "")[:240],
        "subkeys": [str(x)[:160] for x in (body.get("subkeys") or [])[:200]],
        "values": [
            {"name": str(v.get("name") or "")[:128], "kind": str(v.get("kind") or "String")[:24], "value": str(v.get("value") or "")[:500]}
            for v in (body.get("values") or [])[:200]
            if isinstance(v, dict)
        ],
        "updated_at": _now_iso(),
    }
    with _LOCK:
        st = _load(data_dir)
        st.setdefault("registry_snapshots", {})[agent_id] = snap
        _save(data_dir, st)
    return {"ok": True, "snapshot": snap}


def get_registry_snapshot(data_dir: Path, agent_id: str) -> dict[str, Any]:
    with _LOCK:
        st = _load(data_dir)
        snap = st.get("registry_snapshots", {}).get(agent_id) or {"hive": "HKLM", "subkey": "", "subkeys": [], "values": [], "updated_at": ""}
    return {"ok": True, "snapshot": snap}


# ── 27.7 Microsoft 365 / Entra ID Tenant Sync & EDR/AV Integrations ──────────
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


# ---------------------------------------------------------------------------
# API routes (served by modules/core/lannoc_router.py)
# ---------------------------------------------------------------------------

def _route_portal_view(req: Any) -> None:
    import lannoc_psa_ext as _psa
    from lannoc_rmm_agent import list_rmm_agents
    tok = str(req.headers.get("Authorization") or req.query("token"))
    pt = authenticate_portal_token(req.data_dir, tok)
    if not pt:
        req.send(401, {"ok": False, "error": "Invalid portal token", "error_key": "v84ErrInvalidPortalTok"})
        return
    ags = list_rmm_agents(req.data_dir).get("agents") or []
    invs = _psa.get_psa_summary(req.data_dir).get("invoices") or []
    req.send(200, get_portal_view(req.data_dir, pt["customer_id"], ags, invs))


def _route_portal_tokens_create(req: Any) -> None:
    from lannoc_rmm_scope_gate import own_customers_only
    body = req.body()
    if not own_customers_only(req, body.get("customer_id")):
        return
    req.send_result(create_portal_token(req.data_dir, str(body.get("customer_id") or ""), str(body.get("label") or "Primary Contact")))


def _route_portal_tokens(req: Any) -> None:
    from lannoc_rmm_agent import rmm_group_customer_scope
    scope = rmm_group_customer_scope(req.data_dir, req.group())
    req.send(200, {"ok": True, "tokens": [r for r in list_portal_tokens(req.data_dir) if scope is None or r.get("customer_id") in scope]})


def _route_portal_tokens_revoke(req: Any) -> None:
    from lannoc_rmm_scope_gate import own_customers_only
    tid = str(req.body().get("id") or "")
    if own_customers_only(req, *[r.get("customer_id") for r in list_portal_tokens(req.data_dir) if r.get("id") == tid]):
        req.send_result(revoke_portal_token(req.data_dir, tid))


def _route_portal_tickets(req: Any) -> None:
    body = req.body()
    pt = authenticate_portal_token(req.data_dir, str(req.headers.get("Authorization") or body.get("token") or ""))
    if not pt:
        req.send(401, {"ok": False, "error": "Invalid portal token"})
        return
    if req.path.endswith("/create"):
        res = portal_create_ticket(req.data_dir, pt["customer_id"], pt["label"], str(body.get("subject") or ""), str(body.get("body") or ""))
    else:
        res = portal_reply_ticket(req.data_dir, pt["customer_id"], str(body.get("ticket_id") or ""), pt["label"], str(body.get("text") or ""))
    req.send_result(res)


def _route_integrations_summary(req: Any) -> None:
    req.send(200, get_integrations_summary(req.data_dir))


def _route_m365_save(req: Any) -> None:
    req.send_result(save_m365_tenant(req.data_dir, req.body()))


def _route_edr_save(req: Any) -> None:
    req.send_result(save_edr_connector(req.data_dir, req.body()))


ROUTES = [
    ("GET",  "/api/v56/portal/view",               _route_portal_view,          "portal"),
    ("POST", "/api/v56/portal/tokens/create",      _route_portal_tokens_create, "portal"),
    ("GET",  "/api/v56/portal/tokens",             _route_portal_tokens,        "portal"),
    ("POST", "/api/v56/portal/tokens/revoke",      _route_portal_tokens_revoke, "portal"),
    ("POST", "/api/v56/portal/tickets/create",     _route_portal_tickets,       "portal"),
    ("POST", "/api/v56/portal/tickets/reply",      _route_portal_tickets,       "portal"),
    ("GET",  "/api/v56/integrations/summary",      _route_integrations_summary, "integrations"),
    ("POST", "/api/v56/integrations/m365/save",    _route_m365_save,            "integrations"),
    ("POST", "/api/v56/integrations/edr/save",     _route_edr_save,             "integrations"),
]
