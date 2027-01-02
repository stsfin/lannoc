"""Limits of one account: some customers or sites only, or read-only. Kept with the account (business_mode.py), as JSON text.

{"readOnly": bool, "customers": [{"id": "...", "sites": ["..."]}]}. No customers: all of them. No sites: the whole customer.
The groups and the RMM roles of the account still count. A limit only takes away.
"""
from __future__ import annotations

import json
from typing import Any

from z9_register_rights import RIGHTS, with_implied

# What a read-only account may still send: its own sign-in, its own settings and its own phones.
OWN_ACCOUNT_PREFIXES = ("/api/v90/account/", "/api/v37/totp/", "/api/v34/business/login", "/api/auth/",
                        "/api/passwords/")  # the own passwords; those of teams it only reads (z9_passwords_store.Person)
OWN_ACCOUNT_PATHS = frozenset({
    "/api/v34/business/logout", "/api/v34/business/prefs", "/api/v64/android-companion/pair-start", "/api/v64/android-companion/revoke",
    "/api/v40/cidr/plan", "/api/v57/reports/generate",  # only calculate
})
READ_ONLY = {"ok": False, "readOnly": True, "error_key": "accErrReadOnly", "error": "Your account is read-only."}


def clean_limits(raw: Any) -> dict[str, Any]:
    """The limits in their stored form, {} without any. Raises ValueError for anything that is none: it must not end up as no limit."""
    if raw in (None, "", {}):
        return {}
    if not isinstance(raw, dict) or not isinstance(raw.get("customers", []), list):
        raise ValueError("These are no limits of an account.")
    customers: dict[str, list[str]] = {}
    for c in raw.get("customers") or []:
        cid = str(c.get("id") or "").strip()[:64] if isinstance(c, dict) else ""
        if not cid or not isinstance(c.get("sites", []), list):
            raise ValueError("These are no limits of an account.")
        customers[cid] = sorted({str(s).strip()[:64] for s in c.get("sites") or [] if str(s).strip()})
    out: dict[str, Any] = {"readOnly": True} if raw.get("readOnly") else {}
    if customers:
        out["customers"] = [{"id": k, "sites": v} for k, v in customers.items()]
    return out


def read_limits(text: Any) -> dict[str, Any]:
    return clean_limits(json.loads(text) if str(text or "").strip() else {})


def write_limits(limits: dict[str, Any]) -> str:
    return json.dumps(limits, ensure_ascii=False) if limits else ""


def limited_permissions(perms: set[str], limits: dict[str, Any]) -> set[str]:
    """The permissions of the groups with what they include, and what the limits leave of them. The map, the settings, Ansible and the audit
    log belong to all customers, so an account that is limited to some of them does not get them. In the CMDB and ITAM it sees what is theirs."""
    perms = with_implied(perms)
    if limits.get("customers"):
        perms &= {"map:read", *RIGHTS}
    return perms & {"map:read", "audit:read", "cmdb:read", "itam:read", "passwords:use"} if limits.get("readOnly") else perms


def customer_of_device(node: dict[str, Any], customers: list[dict[str, Any]]) -> str:
    """The id of the customer that a device of the map belongs to. customers: all of the server. A device without a customer belongs to the one
    that has its site. When two have a site of that name, nobody can tell: ""."""
    cid, site = str(node.get("customerId") or ""), str(node.get("site") or "").strip().casefold()
    having = [] if cid else [str(c.get("id") or "") for c in customers if site and site in {str(s).strip().casefold() for s in c.get("sites") or []}]
    return having[0] if len(having) == 1 else cid


def own_map_device(node: dict[str, Any], limits: dict[str, Any], customers: list[dict[str, Any]]) -> bool:
    """Whether a device of the map belongs to the customers and sites of this account. When nobody can tell whose it is: no."""
    if not limits.get("customers"):
        return True
    cid, site = customer_of_device(node, customers), str(node.get("site") or "").strip().casefold()
    own = next((c for c in limits["customers"] if c["id"] == cid), None)
    return own is not None and (not own["sites"] or site in {s.casefold() for s in own["sites"]})


def post_refusal(user: dict[str, Any] | None, path: str) -> dict[str, Any] | None:
    """The answer (403) when a read-only account may not send this request, else None."""
    if not user or not (user.get("limits") or {}).get("readOnly"):
        return None
    return None if path in OWN_ACCOUNT_PATHS or path.startswith(OWN_ACCOUNT_PREFIXES) else dict(READ_ONLY)
