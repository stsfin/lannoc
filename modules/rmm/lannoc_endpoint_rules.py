"""Rules that give endpoints a policy folder and services to watch, when they check in."""
from __future__ import annotations

import secrets
import time
from pathlib import Path
from typing import Any

from lannoc_common import KeyedError
from lannoc_noc_store import _LOCK, _agents, _for_everybody, _load, _now_iso, _save


def save_auto_rule(data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    name = str(body.get("name") or "").strip()[:96]
    raw_conds = body.get("conditions") if isinstance(body.get("conditions"), list) else []
    conds = []
    for c in raw_conds[:10]:
        if not isinstance(c, dict):
            continue
        fld = str(c.get("field") or "os").strip().lower()
        op = str(c.get("op") or "contains").strip().lower()
        val = str(c.get("value") or "").strip()[:120]
        if fld in ("os", "hostname", "software", "service", "ip_prefix", "role") and op in ("contains", "equals", "startswith") and val:
            conds.append({"field": fld, "op": op, "value": val})
    folder = str(body.get("target_policy_folder_id") or "").strip()[:48]
    services = [str(x).strip()[:80] for x in (body.get("add_watched_services") or []) if str(x).strip()][:20]
    if not name or not conds or not (folder or services):
        return KeyedError("v89RuleNeeds", "Enter a name, a value and a policy folder or services to watch.").refusal()
    if folder:
        import lannoc_policies as _pol
        if not any(f.get("id") == folder for f in _pol.list_policies(data_dir)["folders"]):
            return KeyedError("v84ErrPolicyNotFound", "Policy folder not found.").refusal()
    rid = str(body.get("id") or "").strip()[:48] or f"ar_{secrets.token_hex(5)}"
    rec = {
        "id": rid,
        "name": name,
        "enabled": bool(body.get("enabled", True)),
        "conditions": conds,
        "target_policy_folder_id": folder,
        "add_watched_services": services,
        "updated_at": _now_iso(),
    }
    with _LOCK:
        st = _load(data_dir)
        items = st.setdefault("auto_rules", [])
        idx = next((i for i, x in enumerate(items) if x.get("id") == rid), -1)
        if idx >= 0:
            items[idx] = rec
        else:
            items.append(rec)
        _save(data_dir, st)
    _RULES_CHECKED.clear()
    return {"ok": True, "rule": rec}


def delete_auto_rule(data_dir: Path, rule_id: str) -> dict[str, Any]:
    rid = str(rule_id or "").strip()
    with _LOCK:
        st = _load(data_dir)
        kept = [x for x in st.get("auto_rules", []) if x.get("id") != rid]
        if len(kept) == len(st.get("auto_rules", [])):
            return {"ok": False, "error": "Rule not found"}
        st["auto_rules"] = kept
        _save(data_dir, st)
    return {"ok": True, "deleted": rid}


def _match_condition(agent: dict[str, Any], cond: dict[str, str]) -> bool:
    fld = cond["field"]
    op = cond["op"]
    want = cond["value"].lower()
    # Agent records keep telemetry under "telemetry", the OS version at the top level, the role as "device_role"
    # and installed software under inventory.software; the old keys are still read for older records.
    tel = agent.get("telemetry") if isinstance(agent.get("telemetry"), dict) else (
        agent.get("last_telemetry") if isinstance(agent.get("last_telemetry"), dict) else {})
    inv = agent.get("inventory") if isinstance(agent.get("inventory"), dict) else {}
    haystacks: list[str] = []
    if fld == "os":
        haystacks = [str(agent.get("os") or ""), str(agent.get("os_version") or ""), str(tel.get("os_version") or ""),
                     str(tel.get("os_pretty") or ""), str(inv.get("os_build") or "")]
    elif fld == "hostname":
        haystacks = [str(agent.get("hostname") or "")]
    elif fld == "role":
        haystacks = [str(agent.get("device_role") or agent.get("role") or "")]
    elif fld == "ip_prefix":
        haystacks = [str(agent.get("ip") or agent.get("source_ip") or tel.get("ip") or "")]
    elif fld == "software":
        sw = inv.get("software") or tel.get("software") or agent.get("installed_software") or []
        haystacks = [str(s.get("name") if isinstance(s, dict) else s) for s in sw]
    elif fld == "service":
        svcs = (agent.get("service_inventory") or {}).get("services") or tel.get("services") or []
        haystacks = [str(s.get("name") if isinstance(s, dict) else s) for s in svcs]

    if fld == "ip_prefix":  # "10.1" is no part of 110.1.0.5
        op = "startswith"
    for h in haystacks:
        hl = h.lower()
        if op == "equals" and hl == want:
            return True
        if op == "startswith" and hl.startswith(want):
            return True
        if op == "contains" and want in hl:
            return True
    return False


def evaluate_auto_rules_for_agent(data_dir: Path, agent: dict[str, Any]) -> dict[str, Any]:
    """Gives the endpoint what the rules say. The last matching rule names the policy folder. A folder somebody gave the
    endpoint by hand stays, and a service somebody took off its watch list does not come back."""
    aid = str(agent.get("agent_id") or "").strip()
    if not aid:
        return {"ok": False, "matched_rules": []}
    import lannoc_policies as _pol
    from lannoc_rmm_agent import _STATE_LOCK, _load_state, _save_state
    with _LOCK:
        st = _load(data_dir)
        matched = [r for r in st["auto_rules"] if r.get("enabled", True) and all(_match_condition(agent, c) for c in r.get("conditions") or [])]
        services = list(dict.fromkeys(s for r in matched for s in r.get("add_watched_services") or []))
        folder = next((r["target_policy_folder_id"] for r in reversed(matched) if r.get("target_policy_folder_id")), "")
        given = dict(st["rule_given"].get(aid) or {})
        now_in = str(_pol._load(data_dir)["agent_assignments"].get(aid) or "")
        if folder and folder != now_in and now_in in ("", given.get("folder")):
            if _pol.assign_agent_policy(data_dir, aid, folder).get("ok"):
                now_in = folder
        if folder and now_in == folder:
            given["folder"] = folder
        new = [s for s in services if s not in (given.get("services") or [])]
        if new:
            with _STATE_LOCK:
                state = _load_state(data_dir)
                ag = (state.get("agents") or {}).get(aid)
                if isinstance(ag, dict):
                    cur = [str(x) for x in ag.get("watched_services") or []]
                    ag["watched_services"] = (cur + [s for s in new if s.lower() not in {c.lower() for c in cur}])[:200]
                    _save_state(data_dir, state)
            given["services"] = [*(given.get("services") or []), *new]
        if given != (st["rule_given"].get(aid) or {}):
            st["rule_given"][aid] = given
            _save(data_dir, st)
    return {"ok": True, "agent_id": aid, "matched_rules": [{"id": r["id"], "name": r["name"]} for r in matched],
            "assigned_policy": now_in if folder else "", "watched_services": services}


_RULES_EVERY_SEC = 300
_RULES_CHECKED: dict[tuple[str, str], float] = {}


def apply_rules_at_check_in(data_dir: Path, agent: dict[str, Any]) -> None:
    """The rules for an endpoint that just checked in, at most every five minutes."""
    key, now = (str(data_dir), str(agent.get("agent_id") or "")), time.time()
    if now - _RULES_CHECKED.get(key, 0.0) < _RULES_EVERY_SEC:
        return
    _RULES_CHECKED[key] = now
    with _LOCK:
        any_rule = bool(_load(data_dir)["auto_rules"])
    if any_rule:
        evaluate_auto_rules_for_agent(data_dir, agent)


def _route_rules_save(req: Any) -> None:
    if not _for_everybody(req):
        return
    req.send_result(save_auto_rule(req.data_dir, req.body()))


def _route_rules_delete(req: Any) -> None:
    if not _for_everybody(req):
        return
    req.send_result(delete_auto_rule(req.data_dir, str(req.body().get("id") or "")), 404)


def _route_rules_evaluate(req: Any) -> None:
    results = [evaluate_auto_rules_for_agent(req.data_dir, a) for a in _agents(req)]
    req.send(200, {"ok": True, "evaluated": len(results), "matched": sum(1 for r in results if r.get("matched_rules"))})


ROUTES = [
    ("POST", "/api/v56/noc/rules/save",        _route_rules_save,        "rmm"),
    ("POST", "/api/v56/noc/rules/delete",      _route_rules_delete,      "rmm"),
    ("POST", "/api/v56/noc/rules/evaluate",    _route_rules_evaluate,    "rmm"),
]
