"""Who may do what in RMM: the roles with their permissions, the customers each role sees, and the refusals."""
from __future__ import annotations

import re
import secrets
from pathlib import Path
from typing import Any

from z9_rmm_store import _append_audit, _load_state, _load_state_ro, _now_iso, _private_copy, _save_state, _STATE_LOCK


RMM_PERMISSIONS = (
    "rmm_view",
    "rmm_remote_desktop",
    "rmm_remote_unattended",
    "rmm_scripting",
    "scheduled_scripts",
    "ansible_adhoc",
    "rmm_updates",
    "rmm_update_scheduler",
    "rmm_agent_admin",
    "settings_access",
)

ALL_UI_TABS = ("map", "table", "rack", "ipam", "zigbee", "services", "campus", "stats", "audit", "rmm", "tools")
ALL_SIDEBAR_PANELS = ("diagnostics", "ansible", "docker", "ups", "rmm_quick", "device_edit")


def _default_user_groups() -> list[dict[str, Any]]:
    return [
        {
            "id": "ugrp_admins",
            "signin_groups": ["Administrators"],
            "name": "Admins",
            "builtin": True,
            "description": "Full RMM, Settings, Remote Desktop (including Unattended Servers), Scripting, Patch Scheduler & Agent Admin.",
            "permissions": {p: True for p in RMM_PERMISSIONS},
            "visible_tabs": list(ALL_UI_TABS),
            "sidebar_panels": list(ALL_SIDEBAR_PANELS),
            "customer_ids": [],
        },
        {
            "id": "ugrp_tech",
            "signin_groups": ["Network Engineers"],
            "name": "Tech",
            "builtin": True,
            "description": "RMM monitoring, consent-based Remote Desktop, Scripting & Endpoint Updates (no Settings, Unattended Server override, or Agent Admin).",
            "permissions": {
                "rmm_view": True,
                "rmm_remote_desktop": True,
                "rmm_remote_unattended": False,
                "rmm_scripting": True,
                "scheduled_scripts": True,
                "ansible_adhoc": True,
                "rmm_updates": True,
                "rmm_update_scheduler": False,
                "rmm_agent_admin": False,
                "settings_access": False,
            },
            "visible_tabs": ["map", "table", "rack", "ipam", "services", "campus", "stats", "audit", "rmm", "tools"],
            "sidebar_panels": ["diagnostics", "ansible", "docker", "ups", "rmm_quick", "device_edit"],
            "customer_ids": [],
        },
        {
            "id": "ugrp_support",
            "signin_groups": ["Operators"],
            "name": "Support",
            "builtin": True,
            "description": "Read-only RMM telemetry and consent-required Remote Access only (no Settings or Script Runner).",
            "permissions": {
                "rmm_view": True,
                "rmm_remote_desktop": True,
                "rmm_remote_unattended": False,
                "rmm_scripting": False,
                "scheduled_scripts": False,
                "ansible_adhoc": False,
                "rmm_updates": False,
                "rmm_update_scheduler": False,
                "rmm_agent_admin": False,
                "settings_access": False,
            },
            "visible_tabs": ["map", "table", "services", "stats", "rmm"],
            "sidebar_panels": ["diagnostics", "rmm_quick"],
            "customer_ids": [],
        },
        {
            "id": "ugrp_viewer",
            "signin_groups": ["Viewers"],
            "name": "Viewer",
            "builtin": True,
            "description": "Read-only topology, stats & RMM telemetry (no Settings, Remote Access, or Scripting).",
            "permissions": {p: (p == "rmm_view") for p in RMM_PERMISSIONS},
            "visible_tabs": ["map", "table", "stats", "rmm"],
            "sidebar_panels": [],
            "customer_ids": [],
        },
    ]


_DEFAULT_SIGNIN_GROUPS = {"ugrp_admins": ["Administrators"], "ugrp_tech": ["Network Engineers"], "ugrp_support": ["Operators"], "ugrp_viewer": ["Viewers"]}

# Returned for a signed-in user whose account is not mapped to any RMM role: every RMM permission is denied.
RMM_NO_ROLE = "ugrp_none"

# A request with no valid admin token, API key or signed-in user (decided by the server, see _rmm_group).
RMM_UNAUTHENTICATED = "__unauth__"


def _clean_signin_groups(raw: Any) -> list[str]:
    items = raw if isinstance(raw, list) else str(raw or "").split(",")
    out: list[str] = []
    for x in items:
        v = str(x).strip()[:80]
        if v and v.lower() not in [o.lower() for o in out]:
            out.append(v)
    return out[:32]


def _normalize_group(g: dict[str, Any]) -> dict[str, Any]:
    gid = str(g.get("id") or "")
    if "signin_groups" not in g:
        g["signin_groups"] = list(_DEFAULT_SIGNIN_GROUPS.get(gid, []))
    g["signin_groups"] = _clean_signin_groups(g.get("signin_groups"))
    perms = dict(g.get("permissions") or {})
    for p in RMM_PERMISSIONS:
        if p not in perms:
            perms[p] = (gid == "ugrp_admins")
    perms["rmm_view"] = True
    # Hard invariant: Admins group can NEVER disable settings_access
    if gid == "ugrp_admins":
        perms["settings_access"] = True
    g["permissions"] = perms
    vtabs = g.get("visible_tabs")
    if not isinstance(vtabs, list) or not vtabs:
        g["visible_tabs"] = list(ALL_UI_TABS)
    else:
        clean_tabs = [t for t in vtabs if t in ALL_UI_TABS]
        if "map" not in clean_tabs:
            clean_tabs.insert(0, "map")
        g["visible_tabs"] = clean_tabs
    panels = g.get("sidebar_panels")
    if not isinstance(panels, list):
        g["sidebar_panels"] = list(ALL_SIDEBAR_PANELS) if gid in ("ugrp_admins", "ugrp_tech") else []
    else:
        g["sidebar_panels"] = [p for p in panels if p in ALL_SIDEBAR_PANELS]
    return g


def _ensure_user_groups(st: dict[str, Any]) -> list[dict[str, Any]]:
    groups = st.get("user_groups")
    if not isinstance(groups, list) or not groups:
        groups = _default_user_groups()
        st["user_groups"] = groups
    else:
        for g in groups:
            _normalize_group(g)
    return groups


def rmm_role_may_act(data_dir: Path, group_id: str) -> bool:
    """Whether the role may do more than look."""
    return any(check_rmm_permission(data_dir, group_id, p)[0] for p in RMM_PERMISSIONS if p != "rmm_view")


def _read_user_groups(data_dir: Path) -> list[dict[str, Any]]:
    """The user groups with their defaults filled in, as a private copy (call under _STATE_LOCK)."""
    return _ensure_user_groups({"user_groups": _private_copy(_load_state_ro(data_dir).get("user_groups"))})


def list_user_groups(data_dir: Path) -> dict[str, Any]:
    with _STATE_LOCK:
        groups = _read_user_groups(data_dir)
        return {
            "ok": True,
            "groups": groups,
            "permissions": list(RMM_PERMISSIONS),
            "all_tabs": list(ALL_UI_TABS),
            "all_sidebar_panels": list(ALL_SIDEBAR_PANELS),
        }


def save_user_group(data_dir: Path, body: dict[str, Any], actor: str = "admin") -> dict[str, Any]:
    name = str(body.get("name") or "").strip()[:80]
    if not name:
        return {"ok": False, "error_key": "commonErrName", "error": "User group name is required"}
    gid = str(body.get("id") or ("ugrp_" + secrets.token_hex(5))).strip()
    raw_perms = body.get("permissions") if isinstance(body.get("permissions"), dict) else {}
    perms = {p: bool(raw_perms.get(p, False)) for p in RMM_PERMISSIONS}
    perms["rmm_view"] = True  # All RMM groups can at least view
    # Hard security/anti-lockout guard: Admins group can NEVER disable settings_access
    if gid == "ugrp_admins":
        perms["settings_access"] = True
    raw_cids = body.get("customer_ids")
    cids = [str(x).strip()[:64] for x in (raw_cids if isinstance(raw_cids, list) else []) if str(x).strip()][:64]
    raw_tabs = body.get("visible_tabs")
    vtabs = [str(t).strip() for t in (raw_tabs if isinstance(raw_tabs, list) else list(ALL_UI_TABS)) if str(t).strip() in ALL_UI_TABS]
    if "map" not in vtabs:
        vtabs.insert(0, "map")
    raw_panels = body.get("sidebar_panels")
    spanels = [str(p).strip() for p in (raw_panels if isinstance(raw_panels, list) else list(ALL_SIDEBAR_PANELS)) if str(p).strip() in ALL_SIDEBAR_PANELS]
    with _STATE_LOCK:
        st = _load_state(data_dir)
        groups = _ensure_user_groups(st)
        existing = next((g for g in groups if g.get("id") == gid), None)
        rec = {
            "id": gid,
            "name": name,
            "builtin": bool(existing.get("builtin")) if existing else False,
            "description": str(body.get("description") or (existing.get("description") if existing else "") or "").strip()[:240],
            "permissions": perms,
            "visible_tabs": vtabs,
            "sidebar_panels": spanels,
            "customer_ids": cids,
            "signin_groups": _clean_signin_groups(body["signin_groups"]) if "signin_groups" in body else list((existing or {}).get("signin_groups") or []),
            "updated_at": _now_iso(),
        }
        if existing:
            groups[groups.index(existing)] = rec
        else:
            groups.append(rec)
        _save_state(data_dir, st)
        _append_audit(data_dir, {"actor": actor, "action": "rmm_user_group_saved", "group_id": gid, "name": name, "permissions": perms,
                                 "signin_groups": rec["signin_groups"], "customer_ids": cids})
        return {"ok": True, "group": rec}


def set_group_signin_groups(data_dir: Path, group_id: str, signin_groups: Any, actor: str = "admin") -> dict[str, Any]:
    """Which Business Mode / SSO groups may use this RMM role (only these signed-in users get it)."""
    with _STATE_LOCK:
        st = _load_state(data_dir)
        groups = _ensure_user_groups(st)
        g = next((x for x in groups if x.get("id") == group_id), None)
        if not g:
            return {"ok": False, "error_key": "commonErrGone", "error": "User group not found"}
        g["signin_groups"] = _clean_signin_groups(signin_groups)
        g["updated_at"] = _now_iso()
        _save_state(data_dir, st)
    _append_audit(data_dir, {"actor": actor, "action": "rmm_user_group_signin_mapped", "group_id": group_id, "signin_groups": g["signin_groups"]})
    return {"ok": True, "group": g}


def resolve_rmm_group_for_user(data_dir: Path, user_groups: list[str], requested: str = "") -> tuple[str, list[str]]:
    """The RMM role a signed-in user acts as, and the roles open to them. A requested role is used only if the
    user's sign-in groups are mapped to it; otherwise the strongest role they are mapped to, or RMM_NO_ROLE."""
    mine = {str(x).strip().lower() for x in (user_groups or []) if str(x).strip()}
    with _STATE_LOCK:
        st = _load_state(data_dir)
        groups = _ensure_user_groups(st)
        mapped = [g for g in groups if mine & {x.lower() for x in (g.get("signin_groups") or [])}]
    # Administrators, then who may do most; of two alike the one that sees every customer. Not the order of the list.
    mapped.sort(key=lambda g: (g["id"] != "ugrp_admins", -sum(map(bool, (g.get("permissions") or {}).values())), bool(g.get("customer_ids"))))
    allowed = [g["id"] for g in mapped]
    req = str(requested or "").strip()
    if req in allowed:
        return req, allowed
    return (allowed[0] if allowed else RMM_NO_ROLE), allowed


def delete_user_group(data_dir: Path, group_id: str, actor: str = "admin") -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        groups = _ensure_user_groups(st)
        target = next((g for g in groups if g.get("id") == group_id), None)
        if not target:
            return {"ok": False, "error_key": "commonErrGone", "error": "User group not found"}
        if target.get("builtin"):
            return {"ok": False, "error_key": "rmmRoleErrBuiltinRole", "error": "Built-in roles cannot be deleted. Change their permissions instead."}
        st["user_groups"] = [g for g in groups if g.get("id") != group_id]
        _save_state(data_dir, st)
        _append_audit(data_dir, {"action": "rmm_user_group_deleted", "group_id": group_id, "name": target.get("name"), "actor": actor})
        return {"ok": True, "deleted": True}


class CustomerScope(list):
    """The customers that somebody sees whole, as a list of ids, and in .sites the names of single sites of other customers.
    Code that only looks at the list leaves those sites out."""

    def __init__(self, customers: Any = (), sites: dict[str, set[str]] | None = None) -> None:
        super().__init__(customers)
        self.sites = sites or {}


def in_scope(scope: Any, customer_id: Any, site: Any) -> bool:
    """Whether what belongs to this customer and site is in the scope that rmm_group_customer_scope() gave."""
    cid = str(customer_id or "")
    return scope is None or cid in scope or str(site or "").strip().casefold() in getattr(scope, "sites", {}).get(cid, ())


# The role of an account with limits: "usr:<account>:<its role>". The server makes it for each request from the account, so the
# newest limits count. It is not kept: after a restart an old one sees nothing.
USER_PREFIX = "usr:"
_USER_LIMITS: dict[str, dict[str, Any]] = {}


def role_with_limits(user: dict[str, Any], gid: str) -> str:
    """The role id for this account: its role, or one of its own when the account has limits (z9_account_limits)."""
    limits = user.get("limits") or {}
    if not limits or gid == RMM_NO_ROLE:
        return gid
    own = f"{USER_PREFIX}{int(user['id'])}:{gid}"
    _USER_LIMITS[own] = limits
    return own


def limit_role(grp: dict[str, Any], limits: dict[str, Any]) -> dict[str, Any]:
    """A user group with what the limits leave of its permissions."""
    if not limits:
        return grp
    off = set(RMM_PERMISSIONS) - {"rmm_view"} if limits.get("readOnly") else {"settings_access", "ansible_adhoc"}  # both reach every customer
    return {**grp, "limited": True, "permissions": {p: bool(v) and p not in off for p, v in (grp.get("permissions") or {}).items()}}


def user_limits(gid: str) -> dict[str, Any]:
    """The limits behind a role id of role_with_limits(), {} for any other role."""
    return _USER_LIMITS.get(gid, {})


def _limited_scope(base: list[str] | None, limits: dict[str, Any]) -> CustomerScope | None:
    """What both the role and the account may see."""
    if not limits.get("customers"):
        return None if base is None else CustomerScope(base)
    rows = [c for c in limits["customers"] if base is None or c["id"] in base]
    return CustomerScope([c["id"] for c in rows if not c["sites"]], {c["id"]: {s.casefold() for s in c["sites"]} for c in rows if c["sites"]})


def account_scope(limits: dict[str, Any]) -> CustomerScope | None:
    """The customers that the limits of an account leave, without any role. None: all of them."""
    return _limited_scope(None, limits)


def _role(data_dir: Path, gid: str) -> dict[str, Any] | None:
    """The user group with this id, or the role of an API token or of an account with limits."""
    if gid.startswith(USER_PREFIX):
        grp = _role(data_dir, gid.split(":", 2)[2]) if gid in _USER_LIMITS else None
        return limit_role(grp, _USER_LIMITS[gid]) if grp else None
    from z9_api_tokens import ROLE_PREFIX, token_role
    if gid.startswith(ROLE_PREFIX):
        return token_role(data_dir, gid)
    with _STATE_LOCK:
        return next((g for g in _read_user_groups(data_dir) if g.get("id") == gid), None)


def rmm_group_customer_scope(data_dir: Path, group_id: str) -> list[str] | None:
    """The customers a role is limited to, or None when it may see every customer."""
    gid = str(group_id or "").strip()
    if gid == "ugrp_admins":
        return None
    if gid in ("", RMM_NO_ROLE, RMM_UNAUTHENTICATED):
        return []
    if gid.startswith(USER_PREFIX):
        limits = _USER_LIMITS.get(gid)
        return [] if limits is None else _limited_scope(rmm_group_customer_scope(data_dir, gid.split(":", 2)[2]), limits)
    grp = _role(data_dir, gid)
    if grp is None:
        # An unknown (e.g. deleted) role sees no customer, not every customer.
        return []
    cids = [str(c) for c in (grp.get("customer_ids") or []) if str(c)]
    return cids or None


# The refusals of check_rmm_permission, by error_key. rmm_permission_error() turns one back into an answer with its
# error_key and error_params, so the screens show it in the user's language (lang/*: same keys).
RMM_PERMISSION_ERRORS: dict[str, str] = {
    "authLoginRequired": "Sign in to use RMM.",
    "rmmErrNoRole": "Your account is not linked to an RMM role. Ask an administrator to map your sign-in group to one under RMM > User Groups.",
    "rmmErrUnknownGroup": "Unknown user group '{group}'",
    "rmmErrNoPermission": "User group '{group}' does not have '{perm}' permission.",
    "rmmErrNotCustomer": "User group '{group}' is not assigned to this customer.",
}


def _rmm_refusal(key: str, **params: str) -> str:
    return RMM_PERMISSION_ERRORS[key].format(**params)


def rmm_permission_error(err: str) -> dict[str, Any]:
    """{"ok": False, "error": err}, plus error_key / error_params when err is one of RMM_PERMISSION_ERRORS."""
    out: dict[str, Any] = {"ok": False, "error": err}
    for key, tpl in RMM_PERMISSION_ERRORS.items():
        parts = re.split(r"\{(\w+)\}", tpl)
        rx = "".join(re.escape(x) if i % 2 == 0 else f"(?P<{x}>.*)" for i, x in enumerate(parts))
        m = re.fullmatch(rx, str(err or ""), re.S)
        if m:
            out["error_key"] = key
            if m.groupdict():
                out["error_params"] = m.groupdict()
            break
    return out


def check_rmm_permission(data_dir: Path, group_id: str, perm: str, customer_id: str = "") -> tuple[bool, str]:
    """Verify whether the active User Group is permitted to execute `perm` (optionally scoped to `customer_id`)."""
    gid = str(group_id or "").strip()
    if gid == RMM_UNAUTHENTICATED:
        return False, _rmm_refusal("authLoginRequired")
    if gid in ("", RMM_NO_ROLE):
        return False, _rmm_refusal("rmmErrNoRole")
    if gid == "ugrp_admins":
        return True, ""
    grp = _role(data_dir, gid)
    if not grp:
        return False, _rmm_refusal("rmmErrUnknownGroup", group=gid)
    if not bool((grp.get("permissions") or {}).get(perm, False)):
        return False, _rmm_refusal("rmmErrNoPermission", group=str(grp.get("name", gid)), perm=perm)
    scope = rmm_group_customer_scope(data_dir, gid)
    if scope is not None and customer_id and customer_id not in scope and customer_id not in getattr(scope, "sites", {}):
        return False, _rmm_refusal("rmmErrNotCustomer", group=str(grp.get("name", gid)))
    return True, ""
