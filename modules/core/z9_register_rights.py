"""Who may read and change the CMDB and ITAM: the permissions cmdb:read, cmdb:write, itam:read and itam:write of the security groups.

Administrators (settings:write) have all four, and who may change one may read it. An account that has nothing but these and passwords:use, and no
RMM role, sees only these pages: the server refuses it everything else (refusal), and the page shows nothing else (page_rights, z9-tab-visibility.js).
"""
from __future__ import annotations

from typing import Any

RIGHTS = ("cmdb:read", "cmdb:write", "itam:read", "itam:write")
# What a route of the two needs: one of these. "register" is for what both use, such as the page of an item.
NEEDS = {**{r: {r} for r in RIGHTS}, "register:read": {"cmdb:read", "itam:read"}, "register:write": {"cmdb:write", "itam:write"}}

# What an account with nothing but these may also ask for: itself, and what every page needs.
_OPEN_GET = frozenset({
    "/api/v57/ui-visibility", "/api/v56/i18n-overrides", "/api/v48/branding", "/api/v90/people", "/api/v34/business/config", "/api/v34/business/me",
    "/api/v34/business/prefs",
})
_OPEN_GET_PREFIXES = ("/api/v90/account", "/api/v37/totp/", "/api/auth/")
_OPEN_POST = frozenset({"/api/v34/business/logout", "/api/v34/business/prefs", "/api/v64/android-companion/revoke"})
_OPEN_POST_PREFIXES = ("/api/v90/account/", "/api/v37/totp/", "/api/v34/business/login", "/api/auth/")
PASSWORDS = "passwords:use"  # everybody may use the password manager but an account with nothing but the four rights above: that one needs this


def uses_only(perms: set[str]) -> bool:
    """Whether the group Passwords only says what the account does with the passwords of teams: use them, not change them."""
    return PASSWORDS in perms and not perms - set(RIGHTS) - {PASSWORDS}


def with_implied(perms: set[str]) -> set[str]:
    """The permissions with what they include."""
    if "settings:write" in perms:
        return perms | set(RIGHTS)
    return perms | {r.replace(":write", ":read") for r in RIGHTS if r in perms and r.endswith(":write")}


def rights_of(http: Any) -> set[str]:
    """Which of the four the request has. An API token is limited by its areas and customers (z9_api_tokens)."""
    if http.is_trusted_caller():
        return set(RIGHTS)
    return set(RIGHTS) & set((http.signed_account() or {}).get("permissions") or [])


def may(req: Any, right: str) -> bool:
    return right in rights_of(req.http)


def has_only_these(http: Any) -> bool:
    """Whether the account is for the CMDB, ITAM and passwords alone. One with an RMM role has more to do here."""
    if http.is_trusted_caller():
        return False
    perms = set((http.signed_account() or {}).get("permissions") or [])
    if not perms or perms - set(RIGHTS) - {PASSWORDS}:
        return False
    from z9_rmm_roles import RMM_NO_ROLE
    return http._rmm_group() == RMM_NO_ROLE


def refusal(http: Any, method: str, path: str, need: str | None, open_to_all: bool) -> tuple[int, dict[str, Any]] | None:
    """The answer when the request may not go on, else None. need: the permission of its route. open_to_all: it needs no sign-in."""
    from z9_common import no_permission
    if need in NEEDS:
        if rights_of(http) & NEEDS[need]:
            return None
        if http.signed_account() is None:
            return 401, {"ok": False, "requireLogin": True, "error_key": "authLoginRequired", "error": "Login required"}
        return 403, no_permission(need if need in RIGHTS else need.replace("register", "itam"))
    if open_to_all:
        return None
    if not has_only_these(http):
        return None
    exact, prefixes = (_OPEN_GET, _OPEN_GET_PREFIXES) if method == "GET" else (_OPEN_POST, _OPEN_POST_PREFIXES)
    if path in exact or path.startswith(prefixes) or (path.startswith("/api/passwords/") and may_use_passwords(http)):
        return None
    return 403, no_permission(PASSWORDS if path.startswith("/api/passwords/") else "map:read")


def may_use_passwords(http: Any) -> bool:
    """Passwords belong to an account: a session of an emergency code has none."""
    account = None if http.is_trusted_caller() else http.signed_account()
    return account is not None and (PASSWORDS in (account.get("permissions") or []) or not has_only_these(http))


def without_items(req: Any, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Tickets or incidents, without the CMDB items in them for somebody who may not see these."""
    return rows if not any("items" in r for r in rows) or may(req, "cmdb:read") else [{k: v for k, v in r.items() if k != "items"} for r in rows]


def customers_of(req: Any) -> list[str] | None:
    """The customers whose items the caller sees, None for all. An account without an RMM role has the right from its group, so only the limits
    of the account count."""
    from z9_rmm_roles import RMM_NO_ROLE, account_scope, rmm_group_customer_scope
    gid = req.group()
    if gid == RMM_NO_ROLE and rights_of(req.http):
        return account_scope((req.http.signed_account() or {}).get("limits") or {})
    return rmm_group_customer_scope(req.data_dir, gid)


def page_rights(req: Any) -> dict[str, Any]:
    """What the page shows: {"cmdb": "write", "read" or "", "itam": the same, "only", "passwords", "admin", "customers"}. customers: for the forms of
    somebody whom the list of RMM is closed to."""
    from z9_modules import is_module_enabled
    have = rights_of(req.http)
    out: dict[str, Any] = {x: "write" if f"{x}:write" in have else "read" if f"{x}:read" in have else "" for x in ("cmdb", "itam")}
    out.update(only=has_only_these(req.http), passwords=is_module_enabled(req.data_dir, "passwords") and may_use_passwords(req.http), admin=req.is_admin())
    if have and not req.http.is_trusted_caller():
        from z9_msp_fleet_data import fleet_customers
        from z9_rmm_roles import RMM_NO_ROLE
        if req.group() == RMM_NO_ROLE:
            out["customers"] = [{"id": c["id"], "name": str(c.get("name") or ""), "sites": list(c.get("sites") or [])} for c in fleet_customers(req.data_dir, customers_of(req))]
    return out
