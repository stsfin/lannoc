"""Limits of one account: some customers or sites only, or read-only. Kept with the account (business_mode.py), as JSON text.

{"readOnly": bool, "customers": [{"id": "...", "sites": ["..."]}]}. No customers: all of them. No sites: the whole customer.
The groups and the RMM roles of the account still count. A limit only takes away.
"""
from __future__ import annotations

import json
from typing import Any

# What a read-only account may still send: its own sign-in, its own settings and its own phones.
OWN_ACCOUNT_PREFIXES = ("/api/v90/account/", "/api/v37/totp/", "/api/v34/business/login", "/api/auth/")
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
    """What is left of the permissions of the groups. The map, the settings, Ansible and the audit log belong to all customers,
    so an account that is limited to some of them does not get them."""
    if limits.get("customers"):
        return perms & {"map:read"}
    return perms & {"map:read", "audit:read"} if limits.get("readOnly") else perms


def post_refusal(user: dict[str, Any] | None, path: str) -> dict[str, Any] | None:
    """The answer (403) when a read-only account may not send this request, else None."""
    if not user or not (user.get("limits") or {}).get("readOnly"):
        return None
    return None if path in OWN_ACCOUNT_PATHS or path.startswith(OWN_ACCOUNT_PREFIXES) else dict(READ_ONLY)
