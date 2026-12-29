"""Customers and their sites, and which endpoints a role limited to some customers may reach."""
from __future__ import annotations

import re
import secrets
import time
from pathlib import Path
from typing import Any

from z9_rmm_roles import in_scope, rmm_group_customer_scope
from z9_rmm_store import _append_audit, _load_state, _load_state_ro, _now_iso, _private_copy, _save_state, _STATE_LOCK, is_agent_online


def known_rmm_sites(data_dir: Path, scope: list[str] | None = None) -> list[tuple[str, str]]:
    """(site, source) pairs from RMM customers and endpoints, limited to the customers a role may see."""
    with _STATE_LOCK:
        st = _load_state(data_dir)
    out: list[tuple[str, str]] = []
    for c in st.get("customers") or []:
        if not isinstance(c, dict):
            continue
        for s in c.get("sites") or []:
            if in_scope(scope, c.get("id"), s):
                out.append((str(s or ""), "rmm_customer"))
    for ag in (st.get("agents") or {}).values():
        if not isinstance(ag, dict) or not in_scope(scope, ag.get("customer_id"), ag.get("site")):
            continue
        out.append((str(ag.get("site") or ""), "rmm_endpoint"))
    return out


def list_customers(data_dir: Path, scope: list[str] | None = None) -> dict[str, Any]:
    """The customers with their numbers of endpoints. With a scope only what is in it: of some customers perhaps only sites."""
    with _STATE_LOCK:
        st = _load_state_ro(data_dir)
        now = time.time()
        agents = st.get("agents") or {}
        out: list[dict[str, Any]] = []
        for c in st.get("customers") or []:
            cid = str(c.get("id") or "")
            whole = scope is None or cid in scope
            if not whole and cid not in getattr(scope, "sites", {}):
                continue
            c_ags = [a for a in agents.values() if not a.get("revoked") and str(a.get("customer_id") or "") == cid and in_scope(scope, cid, a.get("site"))]
            c_on = sum(1 for a in c_ags if is_agent_online(a, now))
            rec = dict(c) if whole else {"id": cid, "name": c.get("name"), "sites": [s for s in c.get("sites") or [] if in_scope(scope, cid, s)]}
            seen = {str(s).strip().casefold(): str(s).strip() for s in [*(a.get("site") for a in c_ags), *(rec.get("sites") or [])] if str(s or "").strip()}
            rec["all_sites"] = sorted(seen.values(), key=str.casefold)  # also those that only its endpoints name
            rec["agent_count"] = len(c_ags)
            rec["online_count"] = c_on
            out.append(rec)
        out.sort(key=lambda x: str(x.get("name") or "").lower())
        return {"ok": True, "customers": _private_copy(out)}


def save_customer(data_dir: Path, body: dict[str, Any], actor: str = "admin") -> dict[str, Any]:
    name = str(body.get("name") or "").strip()[:100]
    if not name:
        return {"ok": False, "error_key": "commonErrName", "error": "Customer name is required"}
    raw_sites = body.get("sites")
    if isinstance(raw_sites, str):
        sites = [s.strip()[:64] for s in re.split(r"[,\r\n]+", raw_sites) if s.strip()]
    elif isinstance(raw_sites, list):
        sites = [str(s or "").strip()[:64] for s in raw_sites if str(s or "").strip()]
    else:
        sites = []
    sites = list(dict.fromkeys(sites))[:32]
    with _STATE_LOCK:
        st = _load_state(data_dir)
        custs = st.setdefault("customers", [])
        cid = str(body.get("id") or ("cust_" + secrets.token_hex(6))).strip()
        rec = {
            "id": cid,
            "name": name,
            "sites": sites,
            "contact": str(body.get("contact") or "").strip()[:160],
            "notes": str(body.get("notes") or "").strip()[:400],
            "updated_at": _now_iso(),
        }
        custs[:] = [c for c in custs if c.get("id") != cid]
        custs.append(rec)
        # Keep existing agent customer_name in sync on rename
        for ag in (st.get("agents") or {}).values():
            if ag.get("customer_id") == cid:
                ag["customer_name"] = name
        for tok in st.get("enroll_tokens") or []:  # endpoints that enroll later get the name from their token
            if isinstance(tok, dict) and tok.get("customer_id") == cid:
                tok["customer_name"] = name
        _save_state(data_dir, st)
        _append_audit(data_dir, {"actor": actor, "action": "msp_customer_saved", "customer_id": cid, "name": name, "sites": sites})
        return {"ok": True, "customer": rec}


def delete_customer(data_dir: Path, customer_id: str, actor: str = "admin") -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        before = len(st.get("customers") or [])
        st["customers"] = [c for c in (st.get("customers") or []) if c.get("id") != customer_id]
        for ag in (st.get("agents") or {}).values():
            if ag.get("customer_id") == customer_id:
                ag["customer_id"] = ""
                ag["customer_name"] = ""
        # Tokens would keep enrolling new agents into the deleted customer.
        for tok in st.get("enroll_tokens") or []:
            if isinstance(tok, dict) and tok.get("customer_id") == customer_id:
                tok["customer_id"] = ""
                tok["customer_name"] = ""
        # Rules scoped to it are switched off, not unscoped (an empty customer would match every agent).
        # Roles keep the id for the same reason: an empty customer list means "all customers".
        for r in st.get("onboarding_rules") or []:
            if isinstance(r, dict) and r.get("customer_id") == customer_id:
                r["enabled"] = False
        _save_state(data_dir, st)
        _append_audit(data_dir, {"actor": actor, "action": "msp_customer_deleted", "customer_id": customer_id})
        return {"ok": True, "deleted": len(st["customers"]) < before}


def rmm_scope_agent_ids(data_dir: Path, group_id: str) -> set[str] | None:
    """The agent ids a role limited to some customers may see, or None when the role sees every customer."""
    from z9_rmm_agent import list_rmm_agents
    scope = rmm_group_customer_scope(data_dir, group_id)
    if scope is None:
        return None
    return {str(a.get("agent_id") or "") for a in (list_rmm_agents(data_dir).get("agents") or [])
            if in_scope(scope, a.get("customer_id"), a.get("site"))}


def rmm_scope_refusal(data_dir: Path, group_id: str, agent_ids: list[str]) -> str:
    """A role limited to some customers may only act on those customers' agents: the refusal text, or "" to go on.
    Unknown agent ids pass (the action itself then fails)."""
    from z9_rmm_agent import list_rmm_agents
    ids = [str(a).strip() for a in agent_ids if str(a or "").strip()]
    if not ids:
        return ""
    scope = rmm_group_customer_scope(data_dir, group_id)
    if scope is None:
        return ""
    agents = {str(a.get("agent_id") or ""): a for a in (list_rmm_agents(data_dir).get("agents") or [])}
    for aid in ids:
        ag = agents.get(aid)
        if ag is not None and not in_scope(scope, ag.get("customer_id"), ag.get("site")):
            return "Your role cannot manage this customer's endpoints."
    return ""
