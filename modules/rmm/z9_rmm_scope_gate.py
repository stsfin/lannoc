"""Z9 Control Center: what an RMM role limited to some customers may change and see (/api/v56/rmm-agent/*).

Requests name an endpoint, or something that leads to endpoints: a group, schedule, command, rolling run, enrollment
token or live session. post_refusal() runs in serve_map before the router and looks up whose it is. The lists show only
what belongs to the role's customers. Which permission a route needs is a separate check (RMM_PERMISSION_POST_PATHS).
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import z9_rmm_agent as _rmm
from z9_rmm_roles import in_scope

_A = "/api/v56/rmm-agent/"
LIMITED = {"ok": False, "error_key": "commonErrScope", "error": "Your role is limited to some customers. It can only change what belongs to them."}

# These apply to every customer (or decide who may do what), so a role limited to some customers cannot change them.
FOR_EVERY_CUSTOMER = frozenset({
    "customers/save", "customers/delete", "user-groups/save", "user-groups/delete", "user-groups/signin-map",
    "onboarding/save", "onboarding/delete", "log-alerts/save", "log-alerts/delete", "maintenance-windows/save",
    "maintenance-windows/delete", "update-policy", "update-check-github", "rd/webrtc-config", "rd/recording-config", "sos/config", "sos/look", "sos/start", "scripts/delete", "patch-rings/save",
    "patch-rings/delete", "patch-rings/promote", "patch-rings/halt", "patch-rings/evaluate",
})


def _text(body: dict[str, Any], key: str) -> str:
    return str(body.get(key) or "").strip()


def _named_endpoints(name: str, body: dict[str, Any]) -> list[str]:
    ids: list[Any] = [body.get("agent_id"), body.get("agentId"), body.get("relay_agent_id")]
    for key in ("agent_ids", "target_agent_ids"):
        ids += body[key] if isinstance(body.get(key), list) else []
    ids += [x.get("agent_id") for x in body["links"] if isinstance(x, dict)] if isinstance(body.get("links"), list) else []
    if name == "services/watchlist" and _text(body, "target_type").lower() != "group":
        ids.append(body.get("target_id"))
    return [i for i in ids if isinstance(i, str)]


class _Owned:
    """Whether things of the RMM store belong to these customers. Something that does not exist counts as owned: the
    action itself then answers that it is unknown."""

    def __init__(self, state: dict[str, Any], customers: Any) -> None:
        self.state, self.customers = state, customers

    def _row(self, key: str, rid: str, id_key: str = "id") -> dict[str, Any] | None:
        return next((r for r in self.state.get(key) or [] if str(r.get(id_key) or "") == rid), None)

    def endpoint(self, aid: str) -> bool:
        ag = (self.state.get("agents") or {}).get(aid) or {}
        return in_scope(self.customers, ag.get("customer_id"), ag.get("site"))

    def stays(self, body: dict[str, Any]) -> bool:
        """Whether the endpoints are still theirs after their customer or site was changed."""
        for aid in _named_endpoints("bulk-action", body):
            ag = (self.state.get("agents") or {}).get(aid) or {}
            if not in_scope(self.customers, body.get("customer_id", ag.get("customer_id")), body.get("site", ag.get("site"))):
                return False
        return True

    def group(self, gid: str) -> bool:
        """The group is tied to one of the customers. Members alone are not enough: they can change later."""
        row = self._row("asset_groups", gid)
        return row is None or str(row.get("customer_id") or "") in self.customers

    def target(self, row: dict[str, Any]) -> bool:
        """What a schedule runs on. Automation flows can reach the whole network."""
        if _text(row, "run_type").lower() == "flow":
            return False
        tid = _text(row, "target_id")
        if _text(row, "target_type").lower() == "agent":
            return self.endpoint(tid)
        # Another customer's endpoint can be picked into a customer's group by hand.
        return self.group(tid) and all(self.endpoint(a) for a in _rmm.resolve_group_agent_ids(self.state, self._row("asset_groups", tid) or {}))

    def schedule(self, sid: str) -> bool:
        row = self._row("schedules", sid)
        return row is None or self.target(row)

    def command(self, cid: str) -> bool:
        cmd = (self.state.get("commands") or {}).get(cid)
        return cmd is None or self.endpoint(str(cmd.get("agent_id") or ""))

    def run(self, rid: str) -> bool:
        row = self._row("rolling_runs", rid)
        return row is None or all(self.endpoint(str(s.get("agent_id") or "")) for s in row.get("steps") or [])

    def token(self, tid: str) -> bool:
        row = self._row("enroll_tokens", tid, "token_id")
        return row is None or in_scope(self.customers, row.get("customer_id"), row.get("site"))

    def may(self, name: str, body: dict[str, Any]) -> bool:
        rid, customer = _text(body, "id"), _text(body, "customer_id")
        if name == "groups/save":
            return self.group(rid) and customer in self.customers
        if name == "groups/delete":
            return self.group(rid)
        if name == "schedules/save":
            return self.schedule(rid) and self.target({"target_type": "group", **body})
        if name in ("schedules/delete", "schedules/run-now"):
            return self.schedule(rid)
        if name == "scripts/save":  # a new script is fine; the ones in the library are run on every customer's endpoints
            return not rid
        if name == "commands/cancel":
            return self.command(_text(body, "cmd_id"))
        if name in ("commands/clear", "log-alerts/scan"):  # without an endpoint: all of them
            return bool(_text(body, "agent_id"))
        if name == "rolling-runs/abort":
            return self.run(_text(body, "run_id"))
        if name == "enroll-token":
            return in_scope(self.customers, customer, body.get("site")) and (not _text(body, "group_id") or self.group(_text(body, "group_id")))
        if name == "enroll-tokens/revoke":
            return self.token(_text(body, "token_id"))
        if name == "ops/fim-paths":
            return not _text(body, "group_id") or self.group(_text(body, "group_id"))
        if name == "services/watchlist" and _text(body, "target_type").lower() == "group":
            return self.group(_text(body, "target_id"))
        if name == "bulk-action" and _text(body, "action").lower() == "assign_location":
            return self.stays(body) and ("customer_id" not in body or in_scope(self.customers, customer, body.get("site")))
        return True


def post_refusal(data_dir: Path, group_id: str, path: str, body: dict[str, Any]) -> dict[str, Any] | None:
    """The answer (403) when this role may not send this request because of its customers, else None."""
    name = path[len(_A):]
    why = _rmm.rmm_scope_refusal(data_dir, group_id, _named_endpoints(name, body))
    if why:
        return {"ok": False, "error_key": "epErrScope", "error": why}
    scope = _rmm.rmm_group_customer_scope(data_dir, group_id)
    if scope is None or group_id in (_rmm.RMM_NO_ROLE, _rmm.RMM_UNAUTHENTICATED):  # without a role: the permission check answers
        return None
    if name in FOR_EVERY_CUSTOMER:
        return LIMITED
    with _rmm._STATE_LOCK:
        return None if _Owned(_rmm._load_state_ro(data_dir), scope).may(name, body) else LIMITED


def own_customers_only(req: Any, *customers: Any) -> bool:
    """Answers 403 and returns False when the role is limited to some customers and one of these (or "", everybody) is
    not among them."""
    scope = _rmm.rmm_group_customer_scope(req.data_dir, req.group())
    if scope is None or all(str(c or "").strip() in scope for c in customers):
        return True
    req.send(403, LIMITED)
    return False


def own_rows(req: Any, rows: list[dict[str, Any]], kind: str = "customer") -> list[dict[str, Any]]:
    """The rows that belong to the role's customers. kind: customer (customer_id), schedule, run or group."""
    scope = _rmm.rmm_group_customer_scope(req.data_dir, req.group())
    if scope is None:
        return rows
    with _rmm._STATE_LOCK:
        own = _Owned(_rmm._load_state_ro(req.data_dir), scope)
        if kind == "schedule":
            return [r for r in rows if own.target(r)]
        if kind == "run":
            return [r for r in rows if own.run(str(r.get("id") or ""))]
        if kind == "group":  # also a group without a customer whose members are all theirs: scripts can be sent to it
            return [r for r in rows if str(r.get("customer_id") or "") in own.customers
                    or (r.get("resolved_agent_ids") and all(own.endpoint(a) for a in r["resolved_agent_ids"]))]
        return [r for r in rows if in_scope(scope, r.get("customer_id"), r.get("site"))]


def session_refusal(req: Any, session: dict[str, Any] | None, permission: str) -> dict[str, Any] | None:
    """The answer (403) when the caller's role could not have started this live session, else None: it needs the same
    permission and customer. A WebSocket cannot send the role header, so the address carries it (?role=); the server
    still decides which roles the caller has."""
    if not session:
        return None
    role = req.group(str(req.query("role")).strip() or None)
    ok, err = _rmm.check_rmm_permission(req.data_dir, role, permission)
    if not ok:
        return _rmm.rmm_permission_error(err)
    if session.get("sos") and _rmm.rmm_group_customer_scope(req.data_dir, role) is not None:  # a computer of no customer
        return {"ok": False, "error_key": "sosErrScope", "error": "Your role or account is limited to some customers. A computer without an agent belongs to none, so you cannot use a PIN."}
    why = _rmm.rmm_scope_refusal(req.data_dir, role, [str(session.get("agent_id") or "")])
    return {"ok": False, "error_key": "epErrScope", "error": why} if why else None


def session_allowed(req: Any, session: dict[str, Any] | None, permission: str) -> bool:
    """Answers 403 and returns False when session_refusal has something against it."""
    refusal = session_refusal(req, session, permission)
    if refusal:
        req.send(403, refusal)
        return False
    return True
