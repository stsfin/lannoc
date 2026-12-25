"""Z9 Control Center — Phase 29 Enterprise Operations Backend (29.2, 29.3, 29.4, 29.5).

Zero-dependency Python 3.12 stdlib module providing:
- 29.2 Multi-Tier Tenancy (SO -> Customer -> Site) & Co-Managed IT Scoped RBAC
- 29.3 Enterprise Patch Approval Policies & Local LAN Probe Patch Caching
- 29.4 Scheduled Network Device Config Compliance & Drift Alerts
- 29.5 Executive Health Scorecards, Patch Compliance % & SLA Uptime Reports
"""

from __future__ import annotations

import difflib
import html
import json
import re
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from lannoc_common import KeyedError, read_json, write_json as _save_json
from lannoc_page_text import language_script, tx

_LOCK = threading.RLock()

_DEFAULT_PATCH_POLICIES = [
    {
        "id": "pol-security-auto",
        "name": "Auto-Approve Security & Critical Updates",
        "enabled": True,
        "categories": ["security", "critical"],
        "os_filter": "all",
        "action": "approve",
        "delay_days": 1,
        "kb_exclude": [],
        "kb_force": [],
        "auto_reboot": False,
        "created_at": 0,
    },
    {
        "id": "pol-feature-hold",
        "name": "Hold Feature Upgrades for Manual Review",
        "enabled": True,
        "categories": ["feature", "preview"],
        "os_filter": "windows",
        "action": "manual",
        "delay_days": 30,
        "kb_exclude": [],
        "kb_force": [],
        "auto_reboot": False,
        "created_at": 0,
    },
]

_DEFAULT_COMPLIANCE_RULES = [
    {
        "id": "cmp-ssh-no-telnet",
        "name": "Baseline Switch/Router Security (No Telnet, SSHv2 Required)",
        "enabled": True,
        "device_types": ["switch", "router", "firewall"],
        "required_lines": ["ssh"],
        "forbidden_lines": ["telnet", "snmp-server community public", "snmp-server community private"],
        "regex_forbidden": [r"(?i)password\s+0\s+\S+"],
        "schedule": "daily",
        "alert_on_drift": True,
        "golden_baselines": {},
        "last_checked": 0,
    }
]


def _store_path(data_dir: Path, name: str) -> Path:
    return Path(data_dir) / name


def _load_json(path: Path, default: Any) -> Any:
    return read_json(path, json.loads(json.dumps(default)))  # a copy: callers change it


# ─────────────────────────────────────────────────────────────────────────────
# 29.2 Multi-Tier Tenancy (SO -> Customer -> Site) & Co-Managed IT Scoped RBAC
# ─────────────────────────────────────────────────────────────────────────────

def _default_tenancy() -> dict[str, Any]:
    return {
        "service_org": {
            "id": "so-root",
            "name": "Z9 Service Organization",
            "domain": "",
            "enforce_isolation": False,
        },
        "scopes": [],
        "updated_at": 0,
    }


def get_tenancy_config(data_dir: Path) -> dict[str, Any]:
    with _LOCK:
        cfg = _load_json(_store_path(data_dir, "tenancy_v29.json"), _default_tenancy())
        if "service_org" not in cfg or not isinstance(cfg["service_org"], dict):
            cfg["service_org"] = _default_tenancy()["service_org"]
        if "scopes" not in cfg or not isinstance(cfg["scopes"], list):
            cfg["scopes"] = []
        return cfg


def update_service_org(data_dir: Path, patch: dict[str, Any]) -> dict[str, Any]:
    with _LOCK:
        cfg = get_tenancy_config(data_dir)
        so = cfg["service_org"]
        if "name" in patch and str(patch["name"]).strip():
            so["name"] = str(patch["name"]).strip()[:120]
        if "domain" in patch:
            so["domain"] = str(patch["domain"] or "").strip()[:120]
        if "enforce_isolation" in patch:
            so["enforce_isolation"] = bool(patch["enforce_isolation"])
        cfg["updated_at"] = int(time.time())
        _save_json(_store_path(data_dir, "tenancy_v29.json"), cfg)
        return cfg


def upsert_comanaged_scope(data_dir: Path, scope: dict[str, Any]) -> dict[str, Any]:
    with _LOCK:
        cfg = get_tenancy_config(data_dir)
        sid = str(scope.get("id") or "").strip() or f"scope-{uuid.uuid4().hex[:8]}"
        principal = str(scope.get("principal") or "").strip()
        if not principal:
            raise ValueError("principal (username or group) is required")
        customers = sorted({str(c).strip() for c in (scope.get("customer_ids") or []) if str(c).strip()})
        sites = sorted({str(s).strip() for s in (scope.get("site_ids") or []) if str(s).strip()})
        actions = sorted({str(a).strip() for a in (scope.get("allowed_actions") or ["view", "remote_desktop", "scripting", "patching"]) if str(a).strip()})
        entry = {
            "id": sid,
            "principal": principal[:100],
            "principal_type": "group" if str(scope.get("principal_type") or "").lower() == "group" else "user",
            "customer_ids": customers,
            "site_ids": sites,
            "allowed_actions": actions,
            "read_only": bool(scope.get("read_only", False)),
            "can_manage_billing": bool(scope.get("can_manage_billing", False)),
            "updated_at": int(time.time()),
        }
        scopes = [s for s in cfg["scopes"] if s.get("id") != sid]
        scopes.append(entry)
        cfg["scopes"] = scopes
        cfg["updated_at"] = int(time.time())
        _save_json(_store_path(data_dir, "tenancy_v29.json"), cfg)
        return entry


def delete_comanaged_scope(data_dir: Path, scope_id: str) -> bool:
    with _LOCK:
        cfg = get_tenancy_config(data_dir)
        before = len(cfg["scopes"])
        cfg["scopes"] = [s for s in cfg["scopes"] if s.get("id") != scope_id]
        if len(cfg["scopes"]) == before:
            return False
        cfg["updated_at"] = int(time.time())
        _save_json(_store_path(data_dir, "tenancy_v29.json"), cfg)
        return True


def check_tenant_access(
    data_dir: Path,
    principal: str,
    customer_id: str = "",
    site_id: str = "",
    action: str = "view",
    groups: list[str] | None = None,
) -> dict[str, Any]:
    """Evaluate Co-Managed IT tenant isolation for a principal + optional groups."""
    cfg = get_tenancy_config(data_dir)
    if not principal:
        return {"allowed": True, "reason": "no_principal"}
    principals = {principal.lower()} | {g.lower() for g in (groups or []) if g}
    matching = [s for s in cfg.get("scopes", []) if str(s.get("principal") or "").lower() in principals]
    if not matching:
        if cfg.get("service_org", {}).get("enforce_isolation"):
            return {"allowed": False, "reason": "no_tenant_scope_assigned"}
        return {"allowed": True, "reason": "unscoped_so_admin"}

    for sc in matching:
        if sc.get("read_only") and action not in ("view", "read", "report"):
            continue
        allowed_actions = set(sc.get("allowed_actions") or [])
        if allowed_actions and action not in allowed_actions and "*" not in allowed_actions:
            continue
        cids = set(sc.get("customer_ids") or [])
        sids = set(sc.get("site_ids") or [])
        if cids and customer_id and customer_id not in cids:
            continue
        if cids and not customer_id:
            continue
        if sids and site_id and site_id not in sids:
            continue
        return {"allowed": True, "scope_id": sc.get("id"), "read_only": bool(sc.get("read_only"))}

    return {"allowed": False, "reason": "outside_assigned_tenant_or_action"}


def filter_agents_for_scope(
    data_dir: Path,
    agents: list[dict[str, Any]],
    principal: str,
    groups: list[str] | None = None,
) -> list[dict[str, Any]]:
    cfg = get_tenancy_config(data_dir)
    if not principal:
        return list(agents)
    principals = {principal.lower()} | {g.lower() for g in (groups or []) if g}
    matching = [s for s in cfg.get("scopes", []) if str(s.get("principal") or "").lower() in principals]
    if not matching:
        return [] if cfg.get("service_org", {}).get("enforce_isolation") else list(agents)
    out = []
    for a in agents:
        cid = str(a.get("customer_id") or a.get("customer") or "").strip()
        sid = str(a.get("site") or a.get("site_id") or "").strip()
        if check_tenant_access(data_dir, principal, customer_id=cid, site_id=sid, action="view", groups=groups)["allowed"]:
            out.append(a)
    return out


# ─────────────────────────────────────────────────────────────────────────────
# 29.3 Enterprise Patch Approval Policies & Local LAN Probe Patch Caching
# ─────────────────────────────────────────────────────────────────────────────

def _default_patch_state() -> dict[str, Any]:
    return {
        "policies": json.loads(json.dumps(_DEFAULT_PATCH_POLICIES)),
        "cache_nodes": [],
        "updated_at": 0,
    }


def get_patch_enterprise_state(data_dir: Path) -> dict[str, Any]:
    with _LOCK:
        st = _load_json(_store_path(data_dir, "patch_enterprise_v29.json"), _default_patch_state())
        if not isinstance(st.get("policies"), list):
            st["policies"] = json.loads(json.dumps(_DEFAULT_PATCH_POLICIES))
        if not isinstance(st.get("cache_nodes"), list):
            st["cache_nodes"] = []
        st["policies"] = _ordered_patch_policies(st)
        return st


def upsert_patch_policy(data_dir: Path, pol: dict[str, Any]) -> dict[str, Any]:
    with _LOCK:
        st = get_patch_enterprise_state(data_dir)
        pid = str(pol.get("id") or "").strip() or f"pol-{uuid.uuid4().hex[:8]}"
        name = str(pol.get("name") or "").strip()
        if not name:
            raise ValueError("Policy name is required")
        action = str(pol.get("action") or "approve").lower()
        if action not in ("approve", "decline", "manual"):
            action = "manual"
        entry = {
            "id": pid,
            "name": name[:120],
            "enabled": bool(pol.get("enabled", True)),
            "categories": [str(c).lower().strip() for c in (pol.get("categories") or ["security"]) if str(c).strip()],
            "os_filter": str(pol.get("os_filter") or "all").lower(),
            "action": action,
            "delay_days": max(0, min(365, int(pol.get("delay_days") or 0))),
            "kb_exclude": [str(k).upper().strip() for k in (pol.get("kb_exclude") or []) if str(k).strip()],
            "kb_force": [str(k).upper().strip() for k in (pol.get("kb_force") or []) if str(k).strip()],
            "auto_reboot": bool(pol.get("auto_reboot", False)),
            "updated_at": int(time.time()),
        }
        pols = list(st["policies"])
        idx = next((i for i, p in enumerate(pols) if p.get("id") == pid), None)
        if idx is not None:
            # Editing a rule keeps its place in the priority order.
            pols[idx] = entry
        else:
            # A new user rule goes above the built-in fallbacks, also after a manual reorder.
            first_builtin = next((i for i, p in enumerate(pols) if str(p.get("id") or "") in _BUILTIN_PATCH_POLICY_IDS), len(pols))
            pols.insert(len(pols) if pid in _BUILTIN_PATCH_POLICY_IDS else first_builtin, entry)
        st["policies"] = pols
        st["updated_at"] = int(time.time())
        _save_json(_store_path(data_dir, "patch_enterprise_v29.json"), st)
        return entry


def delete_patch_policy(data_dir: Path, policy_id: str) -> bool:
    with _LOCK:
        st = get_patch_enterprise_state(data_dir)
        before = len(st["policies"])
        st["policies"] = [p for p in st["policies"] if p.get("id") != policy_id]
        if len(st["policies"]) == before:
            return False
        st["updated_at"] = int(time.time())
        _save_json(_store_path(data_dir, "patch_enterprise_v29.json"), st)
        return True


_BUILTIN_PATCH_POLICY_IDS = frozenset({"pol-security-auto", "pol-feature-hold"})


def _ordered_patch_policies(st: dict[str, Any]) -> list[dict[str, Any]]:
    """Return patch policies in evaluation order: user rules first, built-in defaults last as fallback
    (unless an admin explicitly reordered them)."""
    pols = list(st.get("policies") or [])
    if st.get("custom_order"):
        return pols
    user_pols = [p for p in pols if str(p.get("id") or "") not in _BUILTIN_PATCH_POLICY_IDS]
    builtin_pols = [p for p in pols if str(p.get("id") or "") in _BUILTIN_PATCH_POLICY_IDS]
    return user_pols + builtin_pols


def reorder_patch_policies(data_dir: Path, ordered_ids: list[str]) -> dict[str, Any]:
    """Persist explicit first-match-wins evaluation priority for Enterprise Patch Policies."""
    with _LOCK:
        st = get_patch_enterprise_state(data_dir)
        by_id = {str(p.get("id") or ""): p for p in st.get("policies", [])}
        new_list = [by_id[pid] for pid in (ordered_ids or []) if pid in by_id]
        seen = {str(p.get("id") or "") for p in new_list}
        for p in st.get("policies", []):
            if str(p.get("id") or "") not in seen:
                new_list.append(p)
        st["policies"] = new_list
        st["custom_order"] = True
        st["updated_at"] = int(time.time())
        _save_json(_store_path(data_dir, "patch_enterprise_v29.json"), st)
        return {"ok": True, "policies": new_list}


def evaluate_patch_item(data_dir: Path, patch_item: dict[str, Any]) -> dict[str, Any]:
    """Evaluate a pending update against enabled enterprise patch approval policies (first match wins)."""
    from lannoc_rmm_agent import os_kind
    st = get_patch_enterprise_state(data_dir)
    kb = str(patch_item.get("kb") or patch_item.get("id") or "").upper().strip()
    cat = str(patch_item.get("category") or "other").lower().strip()
    os_name = str(patch_item.get("os") or "windows").lower().strip()
    age_days = int(patch_item.get("age_days") or 0)

    for pol in _ordered_patch_policies(st):
        if not pol.get("enabled"):
            continue
        os_f = str(pol.get("os_filter") or "all").lower()
        if os_f != "all" and os_kind(os_f) != os_kind(os_name):
            continue
        if kb and kb in (pol.get("kb_exclude") or []):
            return {"decision": "decline", "policy_id": pol["id"], "policy_name": pol["name"], "reason": f"kb_excluded:{kb}"}
        if kb and kb in (pol.get("kb_force") or []):
            return {"decision": "approve", "policy_id": pol["id"], "policy_name": pol["name"], "reason": f"kb_forced:{kb}"}
        cats = set(pol.get("categories") or [])
        if "all" in cats or cat in cats:
            delay = int(pol.get("delay_days") or 0)
            if pol.get("action") == "approve" and age_days < delay:
                return {
                    "decision": "defer",
                    "policy_id": pol["id"],
                    "policy_name": pol["name"],
                    "reason": f"delay_window:{age_days}/{delay}d",
                }
            return {
                "decision": pol.get("action", "manual"),
                "policy_id": pol["id"],
                "policy_name": pol["name"],
                "reason": f"category_match:{cat}",
            }
    return {"decision": "manual", "policy_id": None, "policy_name": None, "reason": "no_matching_policy"}


def upsert_patch_cache_node(data_dir: Path, node: dict[str, Any]) -> dict[str, Any]:
    """Register or update a local LAN Probe acting as a LAN Patch Cache peer."""
    with _LOCK:
        st = get_patch_enterprise_state(data_dir)
        nid = str(node.get("probe_id") or node.get("id") or "").strip() or f"cache-{uuid.uuid4().hex[:8]}"
        existing = next((c for c in st["cache_nodes"] if c.get("probe_id") == nid), None)
        entry = {
            "probe_id": nid,
            "name": str(node.get("name") or nid)[:100],
            "site": str(node.get("site") or "Default")[:80],
            "subnet": str(node.get("subnet") or "")[:64],
            "cache_url": str(node.get("cache_url") or "")[:240],
            "max_gb": max(1, min(2000, int(node.get("max_gb") or 20))),
            "used_mb": max(0, int(node.get("used_mb") if node.get("used_mb") is not None else (existing.get("used_mb", 0) if existing else 0))),
            "cached_packages": max(0, int(node.get("cached_packages") if node.get("cached_packages") is not None else (existing.get("cached_packages", 0) if existing else 0))),
            "hit_count": max(0, int(node.get("hit_count") if node.get("hit_count") is not None else (existing.get("hit_count", 0) if existing else 0))),
            "saved_mb": max(0, int(node.get("saved_mb") if node.get("saved_mb") is not None else (existing.get("saved_mb", 0) if existing else 0))),
            "enabled": bool(node.get("enabled", True)),
            "last_seen": int(time.time()),
        }
        st["cache_nodes"] = [c for c in st["cache_nodes"] if c.get("probe_id") != nid] + [entry]
        st["updated_at"] = int(time.time())
        _save_json(_store_path(data_dir, "patch_enterprise_v29.json"), st)
        return entry


# ─────────────────────────────────────────────────────────────────────────────
# 29.4 Scheduled Network Device Config Compliance & Drift Alerts
# ─────────────────────────────────────────────────────────────────────────────

def _default_compliance_state() -> dict[str, Any]:
    return {
        "rules": json.loads(json.dumps(_DEFAULT_COMPLIANCE_RULES)),
        "drift_alerts": [],
        "updated_at": 0,
    }


def get_config_compliance_state(data_dir: Path) -> dict[str, Any]:
    with _LOCK:
        st = _load_json(_store_path(data_dir, "config_compliance_v29.json"), _default_compliance_state())
        if not isinstance(st.get("rules"), list):
            st["rules"] = json.loads(json.dumps(_DEFAULT_COMPLIANCE_RULES))
        if not isinstance(st.get("drift_alerts"), list):
            st["drift_alerts"] = []
        return st


def public_config_compliance_state(data_dir: Path) -> dict[str, Any]:
    """The rules and findings without device configs: those hold password hashes and SNMP communities."""
    st = get_config_compliance_state(data_dir)
    st["rules"] = [{**{k: v for k, v in r.items() if k != "golden_baselines"}, "baseline_count": len(r.get("golden_baselines") or {})}
                   for r in st["rules"]]
    st["drift_alerts"] = [{**a, "drifts": [{k: v for k, v in d.items() if k != "diff_preview"} for d in a.get("drifts") or []]}
                          for a in st["drift_alerts"]]
    return st


def _check_pattern(pattern: str) -> None:
    from lannoc_rmm_log_alerts import _pattern_too_slow
    try:
        re.compile(pattern)
    except re.error as exc:
        raise KeyedError("v90ErrRegex", f"The search text is not a valid pattern: {exc}", {"why": str(exc)}) from exc
    if _pattern_too_slow(pattern):
        raise KeyedError("epErrRegexSlow", "This search text could take for ever on some lines, so it is not used. Leave out repeats inside repeats, such as (a+)+.")


def upsert_compliance_rule(data_dir: Path, rule: dict[str, Any]) -> dict[str, Any]:
    with _LOCK:
        st = get_config_compliance_state(data_dir)
        rid = str(rule.get("id") or "").strip() or f"cmp-{uuid.uuid4().hex[:8]}"
        name = str(rule.get("name") or "").strip()
        if not name:
            raise ValueError("Rule name is required")
        existing = next((r for r in st["rules"] if r.get("id") == rid), {})
        rule = {**existing, **rule}  # the page sends only what it shows: the rest of the rule stays
        patterns = [str(x).strip() for x in (rule.get("regex_forbidden") or []) if str(x).strip()]
        for pat in patterns:
            _check_pattern(pat)
        entry = {
            "id": rid,
            "name": name[:120],
            "enabled": bool(rule.get("enabled", True)),
            "device_types": [str(x).lower().strip() for x in (rule.get("device_types") or ["switch", "router", "firewall"]) if str(x).strip()],
            "required_lines": [str(x).strip() for x in (rule.get("required_lines") or []) if str(x).strip()],
            "forbidden_lines": [str(x).strip() for x in (rule.get("forbidden_lines") or []) if str(x).strip()],
            "regex_forbidden": patterns,
            "schedule": str(rule.get("schedule") or "daily").lower(),
            "alert_on_drift": bool(rule.get("alert_on_drift", True)),
            "golden_baselines": existing.get("golden_baselines", {}),
            "last_checked": int(existing.get("last_checked") or 0),
            "updated_at": int(time.time()),
        }
        st["rules"] = [entry if r.get("id") == rid else r for r in st["rules"]] if existing else [*st["rules"], entry]
        st["updated_at"] = int(time.time())
        _save_json(_store_path(data_dir, "config_compliance_v29.json"), st)
        return {k: v for k, v in entry.items() if k != "golden_baselines"}


def delete_compliance_rule(data_dir: Path, rule_id: str) -> bool:
    with _LOCK:
        st = get_config_compliance_state(data_dir)
        before = len(st["rules"])
        st["rules"] = [r for r in st["rules"] if r.get("id") != rule_id]
        if len(st["rules"]) == before:
            return False
        st["updated_at"] = int(time.time())
        _save_json(_store_path(data_dir, "config_compliance_v29.json"), st)
        return True


def evaluate_config_compliance(
    data_dir: Path,
    device_id: str,
    device_name: str,
    device_type: str,
    config_text: str,
    set_as_golden: bool = False,
    golden_text: str | None = None,
) -> dict[str, Any]:
    """Check running-config against all matching compliance rules & golden baseline.

    golden_text: the baseline kept in the config backup store ("" = the device has none, so nothing to compare).
    None keeps the baseline in the rule itself: the first config seen, or the one sent with set_as_golden."""
    with _LOCK:
        st = get_config_compliance_state(data_dir)
        now = int(time.time())
        dtype = str(device_type or "switch").lower().strip()
        text = str(config_text or "")
        text_lower = text.lower()
        violations: list[dict[str, Any]] = []
        drifts: list[dict[str, Any]] = []

        for rule in st.get("rules", []):
            if not rule.get("enabled"):
                continue
            dtypes = set(rule.get("device_types") or [])
            if dtypes and "all" not in dtypes and dtype not in dtypes:
                continue
            rule["last_checked"] = now

            for req in rule.get("required_lines") or []:
                if req.lower() not in text_lower:
                    violations.append({"rule_id": rule["id"], "rule_name": rule["name"], "kind": "missing_required", "pattern": req})
            for forb in rule.get("forbidden_lines") or []:
                if forb.lower() in text_lower:
                    violations.append({"rule_id": rule["id"], "rule_name": rule["name"], "kind": "forbidden_present", "pattern": forb})
            for pat in rule.get("regex_forbidden") or []:
                try:
                    if re.search(pat, text, flags=re.MULTILINE):
                        violations.append({"rule_id": rule["id"], "rule_name": rule["name"], "kind": "regex_violation", "pattern": pat})
                except re.error:
                    pass

            baselines = rule.setdefault("golden_baselines", {})
            if golden_text is None and (set_as_golden or device_id not in baselines):
                baselines[device_id] = text
            else:
                golden = str(baselines.get(device_id) or "") if golden_text is None else golden_text
                if golden and golden != text:
                    diff_lines = list(
                        difflib.unified_diff(
                            golden.splitlines(),
                            text.splitlines(),
                            fromfile="golden",
                            tofile="running",
                            lineterm="",
                            n=2,
                        )
                    )
                    drifts.append({
                        "rule_id": rule["id"],
                        "rule_name": rule["name"],
                        "changed_lines": len([l for l in diff_lines if l.startswith(("+", "-")) and not l.startswith(("+++", "---"))]),
                        "diff_preview": "\n".join(diff_lines[:40]),
                    })

        compliant = (len(violations) == 0) and (len(drifts) == 0)
        # One row per device: how it stood at its last check.
        st["drift_alerts"] = [a for a in st["drift_alerts"] if a.get("device_id") != device_id]
        if not compliant:
            alert = {
                "id": f"drift-{uuid.uuid4().hex[:8]}",
                "ts": now,
                "device_id": device_id,
                "device_name": device_name or device_id,
                "device_type": dtype,
                "violation_count": len(violations),
                "drift_count": len(drifts),
                "violations": violations[:20],
                "drifts": drifts[:5],
            }
            st["drift_alerts"] = ([alert] + st.get("drift_alerts", []))[:200]

        st["updated_at"] = now
        _save_json(_store_path(data_dir, "config_compliance_v29.json"), st)
        return {
            "ok": True,
            "device_id": device_id,
            "compliant": compliant,
            "violations": violations,
            "drifts": drifts,
            "checked_at": now,
        }


# ─────────────────────────────────────────────────────────────────────────────
# 29.5 Executive Health Scorecards, Patch Compliance % & SLA Uptime Reports
# ─────────────────────────────────────────────────────────────────────────────

def _grade_for_score(score: float | None) -> str:
    if score is None:
        return "—"
    for limit, grade in ((95, "A+"), (90, "A"), (85, "B+"), (80, "B"), (70, "C"), (60, "D")):
        if score >= limit:
            return grade
    return "F"


def _pending_updates(a: dict[str, Any]) -> int | None:
    """Open updates of an endpoint, or None while it has not reported an update scan."""
    tel = a.get("telemetry") if isinstance(a.get("telemetry"), dict) else {}
    if tel.get("updates_scanned_at") or tel.get("available_updates") or tel.get("pending_updates"):
        return int(tel.get("pending_updates") or 0)
    pend = a.get("pending_updates")
    if isinstance(pend, list):
        return len(pend)
    return int(pend) if pend is not None else None


def _disk_encrypted(a: dict[str, Any]) -> bool | None:
    """Whether the system disk is encrypted, or None while the endpoint has not said."""
    tel = a.get("telemetry") if isinstance(a.get("telemetry"), dict) else {}
    if isinstance(tel.get("bitlocker_active"), bool):
        return tel["bitlocker_active"]
    status = str((((a.get("inventory") or {}).get("encryption") or {}).get("status")) or "").strip().lower()
    if status in ("on", "encrypted", "1"):
        return True
    if status in ("off", "unencrypted", "0"):
        return False
    return bool(a["bitlocker_enabled"]) if a.get("bitlocker_enabled") is not None else None


def _hardware_reasons(a: dict[str, Any]) -> list[str] | None:
    """What is wrong with the hardware (empty = nothing), or None while the endpoint has reported none of it."""
    tel = a.get("telemetry") if isinstance(a.get("telemetry"), dict) else {}
    health = (a.get("inventory") or {}).get("hardware_health") or {}
    fill = [float(d["used_pct"]) for d in tel.get("disks") or [] if isinstance(d, dict) and d.get("used_pct") is not None]
    if a.get("disk_pct") is not None:
        fill.append(float(a["disk_pct"]))
    smart = [str(d.get("health") or "") for d in health.get("disks") or [] if isinstance(d, dict) and d.get("health")]
    age = float(a.get("hardware_age_years") or 0)
    if not fill and not smart and not age:
        return None
    out = []
    if fill and max(fill) >= 88:
        out.append(f"Disk {max(fill):.0f}% full")
    if any(re.search(r"unhealthy|warning|degraded|fail|pred|bad|error", h, re.I) for h in smart):
        out.append("Disk health warning")
    if age >= 4.0:
        out.append(f"Hardware age {age:.1f}y")
    return out


def _share(values: list[bool | None]) -> float | None:
    """Percentage of True among the known values; None when nothing is known."""
    known = [v for v in values if v is not None]
    return round(100.0 * sum(known) / len(known), 1) if known else None


def _weighted(parts: list[tuple[float, float | None]]) -> float | None:
    """Weighted average over the parts that are known."""
    known = [(w, v) for w, v in parts if v is not None]
    return round(sum(w * v for w, v in known) / sum(w for w, _ in known), 1) if known else None


def _epoch_seconds(value: Any) -> float:
    """Agent ``last_seen`` is an ISO-8601 string (``last_seen_ts`` is epoch seconds); accept either, never raise."""
    if value in (None, ""):
        return 0.0
    try:
        return float(value)
    except (TypeError, ValueError):
        pass
    try:
        from datetime import datetime, timezone

        dt = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except (TypeError, ValueError):
        return 0.0


def compute_executive_scorecard(
    agents: list[dict[str, Any]],
    customer_id: str = "",
    site: str = "",
    incidents: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Executive Health Scorecard: updates, online now, encryption and hardware, from what the endpoints report.

    A value nobody has reported is None and left out of the score, never counted as good or bad."""
    now = int(time.time())
    scoped = []
    for a in (agents or []):
        if a.get("revoked"):
            continue
        if customer_id and str(a.get("customer_id") or a.get("customer") or "").strip() != customer_id:
            continue
        if site and str(a.get("site") or "").strip() != site:
            continue
        scoped.append(a)

    def measure(rows: list[dict[str, Any]]) -> dict[str, float | None]:
        online = []
        for x in rows:
            seen = _epoch_seconds(x.get("last_seen_ts")) or _epoch_seconds(x.get("last_seen"))
            online.append(bool(x.get("online")) or (seen > 0 and (now - seen) < 600))
        pend = [_pending_updates(x) for x in rows]
        hw = [_hardware_reasons(x) for x in rows]
        return {
            "online_n": sum(online),
            "online": _share(online),
            "patch": _share([None if p is None else p == 0 for p in pend]),
            "enc": _share([_disk_encrypted(x) for x in rows]),
            "hw": _share([None if r is None else not r for r in hw]),
        }

    by_cust: dict[str, list[dict[str, Any]]] = {}
    names: dict[str, str] = {}
    lifecycle_flags: list[dict[str, Any]] = []
    for a in scoped:
        cid = str(a.get("customer_id") or a.get("customer") or "")
        by_cust.setdefault(cid, []).append(a)
        names[cid] = str(a.get("customer_name") or names.get(cid) or cid)
        reasons = _hardware_reasons(a)
        if reasons:
            lifecycle_flags.append({
                "agent_id": a.get("id") or a.get("agent_id") or "",
                "hostname": a.get("hostname") or a.get("name") or "unknown",
                "customer": names[cid],
                "reasons": reasons,
            })

    m = measure(scoped)
    # Factor open high/critical incidents gently into the online share.
    open_crit = len([i for i in (incidents or []) if str(i.get("severity") or "").lower() in ("critical", "high") and not i.get("resolved")])
    uptime = None if m["online"] is None else round(max(0.0, m["online"] - min(10.0, open_crit * 0.5)), 2)
    composite = _weighted([(0.35, m["patch"]), (0.30, uptime), (0.20, m["enc"]), (0.15, m["hw"])])
    breakdown = []
    for cid, rows in sorted(by_cust.items(), key=lambda x: (not x[0], names[x[0]].lower())):
        c = measure(rows)
        sc = _weighted([(0.4, c["patch"]), (0.35, c["online"]), (0.25, c["enc"])])
        breakdown.append({
            "customer": names[cid],
            "endpoints": len(rows),
            "online_pct": c["online"],
            "patch_pct": c["patch"],
            "encryption_pct": c["enc"],
            "score": sc,
            "grade": _grade_for_score(sc),
        })

    return {
        "generated_at": now,
        "customer_id": customer_id or "all",
        "site": site or "all",
        "total_endpoints": len(scoped),
        "online_endpoints": m["online_n"],
        "patch_compliance_pct": m["patch"],
        "sla_uptime_pct": uptime,
        "encryption_pct": m["enc"],
        "hardware_health_pct": m["hw"],
        "composite_score": composite,
        "grade": _grade_for_score(composite),
        "lifecycle_flags": lifecycle_flags[:50],
        "customer_breakdown": breakdown,
    }


def render_scorecard_html(sc: dict[str, Any], nonce: str = "") -> str:
    """Printable scorecard. Text is English in the HTML and carries data-i18n keys (ui.<key>, {name} params in
    data-i18n-p); the nonce'd script swaps in the viewer's language from the same packs the console uses."""
    def pct(v: Any) -> str:
        return "—" if v is None else f"{v}%"

    rows = "".join(
        f"<tr><td>{html.escape(str(b['customer'])) or tx('v61NoCustomer', 'No customer')}</td><td>{b['endpoints']}</td>"
        f"<td>{pct(b['online_pct'])}</td><td>{pct(b['patch_pct'])}</td>"
        f"<td>{pct(b['encryption_pct'])}</td><td><b>{html.escape(str(b['grade']))}</b> ({'—' if b['score'] is None else b['score']})</td></tr>"
        for b in sc.get("customer_breakdown", [])
    )
    grade = str(sc.get("grade", ""))
    script = language_script(nonce)
    return (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<title>Z9 Control Center — Executive Health Scorecard</title>"
        "<style>body{font-family:system-ui,sans-serif;background:#0b1220;color:#e5e7eb;padding:24px}"
        ".kpis{display:grid;grid-template-columns:repeat(5,1fr);gap:12px;margin:16px 0}"
        ".kpi{background:#111a2e;border:1px solid #22304d;border-radius:10px;padding:12px;text-align:center}"
        "table{width:100%;border-collapse:collapse;margin-top:16px}th,td{padding:8px 10px;border-bottom:1px solid #22304d;text-align:left}</style>"
        "</head><body>"
        f"<h1>Z9 Control Center — {tx('v83ScTitle', 'Executive Health Scorecard (Grade {grade})', {'grade': grade})}</h1>"
        f"<div class='kpis'>"
        f"<div class='kpi'><div>{tx('v83ScComposite', 'Composite')}</div><h2>{'—' if sc['composite_score'] is None else str(sc['composite_score']) + '/100'}</h2></div>"
        f"<div class='kpi'><div>{tx('v83ScPatch', 'Patch Compliance')}</div><h2>{pct(sc['patch_compliance_pct'])}</h2></div>"
        f"<div class='kpi'><div>{tx('v47MobOnline', 'Online')}</div><h2>{pct(sc['sla_uptime_pct'])}</h2></div>"
        f"<div class='kpi'><div>{tx('v83ScEncryption', 'Encryption')}</div><h2>{pct(sc['encryption_pct'])}</h2></div>"
        f"<div class='kpi'><div>{tx('v83ScHardware', 'Hardware Health')}</div><h2>{pct(sc['hardware_health_pct'])}</h2></div>"
        f"</div>"
        f"<table><thead><tr><th>{tx('v75Customer', 'Customer')}</th><th>{tx('v83ScEndpoints', 'Endpoints')}</th>"
        f"<th>{tx('v47MobOnline', 'Online')}</th><th>{tx('v83ScPatched', 'Patched')}</th>"
        f"<th>{tx('v69MobEnc', 'Encrypted')}</th><th>{tx('v83ScGrade', 'Grade')}</th></tr></thead>"
        f"<tbody>{rows or ('<tr><td colspan=6>' + tx('v83ScNoEndpoints', 'No endpoints in scope') + '</td></tr>')}</tbody></table>"
        f"{script}"
        "</body></html>"
    )


# ─────────────────────────────────────────────────────────────────────────────
# 30.1 Scheduled Network Config Compliance & Auto Patch Approval Evaluation
# ─────────────────────────────────────────────────────────────────────────────

_SCHEDULE_INTERVALS = {"hourly": 3600, "daily": 86400, "weekly": 604800}


def run_scheduled_config_compliance(data_dir: Path, now_epoch: float | None = None, topology: dict[str, Any] | None = None,
                                    alert_fn: Any = None, force: bool = False) -> dict[str, Any]:
    """Checks the saved device configs against the rules once a rule is due. force: now, as the button on the page asks."""
    now = float(now_epoch if now_epoch is not None else time.time())
    st = get_config_compliance_state(data_dir)
    rules = st.get("rules") or []
    due_rules = []
    for r in rules:
        if not r.get("enabled", True):
            continue
        interval = _SCHEDULE_INTERVALS.get(str(r.get("schedule") or "daily").lower(), 86400)
        if force or now - float(r.get("last_checked") or 0) >= interval:
            due_rules.append(r)
    if not due_rules:
        return {"ok": True, "checked": 0, "drift_count": 0, "results": []}

    # The newest saved config of every device in the config backup store, and loose files put in config_backups/ by hand.
    import lannoc_config_backup as _store
    topo_types: dict[str, str] = {}
    topo_raw = topology if topology is not None else _load_json(Path(data_dir) / "topology.json", {})  # in Business Mode the file can be old
    for n in (topo_raw.get("nodes") if isinstance(topo_raw, dict) else None) or []:
        if not isinstance(n, dict):
            continue
        cat = str(n.get("category") or "").strip().lower()
        if not cat:
            continue
        for k in (n.get("id"), n.get("label"), n.get("name")):
            if k:
                topo_types[str(k).strip().lower()] = cat

    def _dev_type(did: str, label: str) -> str:
        return topo_types.get(did.lower()) or topo_types.get(label.lower()) or "switch"

    targets: dict[str, tuple[str, str, str, str | None]] = {}
    for dev in _store.list_devices(data_dir):
        did = dev["deviceId"]
        snaps = _store.list_snapshots(data_dir, did)
        text = _store.read_snapshot(data_dir, did, snaps[0]["id"]) if snaps else None
        if text:
            base = _store.read_snapshot(data_dir, did, dev["baseline"]) if dev["baseline"] else ""
            targets[did] = (dev["label"], _dev_type(did, dev["label"]), text, base or "")
    backup_dir = Path(data_dir) / "config_backups"
    if backup_dir.is_dir():
        for fp in sorted(backup_dir.iterdir()):
            if fp.is_file() and fp.suffix.lower() in (".cfg", ".txt", ".conf") and fp.stat().st_size <= 512_000:
                try:
                    targets.setdefault(fp.stem, (fp.stem, _dev_type(fp.stem, fp.stem), fp.read_text(encoding="utf-8", errors="replace"), None))
                except Exception:
                    pass

    results: list[dict[str, Any]] = []
    bad_names: list[str] = []
    quiet_rules = {r.get("id") for r in rules if r.get("alert_on_drift") is False}
    alert_names: list[str] = []
    for dev_id, (dev_name, dev_type, cfg_txt, base) in targets.items():
        res = evaluate_config_compliance(data_dir, dev_id, dev_name, dev_type, cfg_txt, golden_text=base)
        results.append(res)
        if not res.get("compliant", True):
            bad_names.append(dev_name)
            if any(x["rule_id"] not in quiet_rules for x in res["violations"] + res["drifts"]):
                alert_names.append(dev_name)
    drift_count = len(bad_names)

    with _LOCK:
        st2 = get_config_compliance_state(data_dir)
        due_ids = {r.get("id") for r in due_rules}
        for r in st2.get("rules", []):
            if r.get("id") in due_ids:
                r["last_checked"] = int(now)
        st2["drift_alerts"] = [a for a in st2["drift_alerts"] if a.get("device_id") in targets]  # a device without a saved config any more
        _save_json(_store_path(data_dir, "config_compliance_v29.json"), st2)

    if drift_count > 0:
        try:
            import lannoc_comstore_scale as _csc
            _csc.append_compliance_audit(
                data_dir,
                "z9-compliance-scheduler",
                "config_compliance.drift",
                f"{drift_count}/{len(results)}: {', '.join(bad_names)}",
                outcome="warn",
            )
        except Exception:
            pass
        if alert_fn and alert_names:
            alert_fn("config_compliance_drift", "config-compliance", "Configuration rules",
                     f"{len(alert_names)} device(s) break a rule: {', '.join(sorted(alert_names)[:10])}")
    return {"ok": True, "checked": len(results), "drift_count": drift_count, "results": results}


_SEVERITY_CATEGORY = {"security": "security", "critical": "critical", "important": "security", "moderate": "security"}


def set_patch_auto_install(data_dir: Path, enabled: bool) -> dict[str, Any]:
    """Opt in to (or out of) the scheduler installing policy-approved updates on its own."""
    with _LOCK:
        st = get_patch_enterprise_state(data_dir)
        st["auto_install"] = bool(enabled)
        _save_json(_store_path(data_dir, "patch_enterprise_v29.json"), st)
    return {"ok": True, "auto_install": bool(enabled)}


def run_auto_patch_approval(
    data_dir: Path,
    agents: list[dict[str, Any]] | None = None,
    install_fn: Any = None,
    actor: str = "z9-patch-policy",
    scheduled: bool = False,
) -> dict[str, Any]:
    """Phase 30.1: Evaluate each endpoint's scanned updates against Enterprise Patch Policies and install the approved ones.

    Only the approved updates are installed, through the same installer as the console's Install button
    (install_agent_updates), which also skips updates blocked on the endpoint. The background scheduler
    (scheduled=True) only installs once an admin switched on auto_install; Evaluate Now always runs.
    """
    if scheduled and not get_patch_enterprise_state(data_dir).get("auto_install"):
        return {"ok": True, "evaluated": 0, "dispatched_endpoints": 0, "dispatches": [], "auto_install": False}
    if agents is None:
        try:
            from lannoc_rmm_agent import list_rmm_agents
            agents = list_rmm_agents(data_dir).get("agents") or []
        except Exception:
            agents = []
    if install_fn is None:
        try:
            from lannoc_rmm_agent import install_agent_updates
            install_fn = install_agent_updates
        except Exception:
            install_fn = None

    p_log = _store_path(data_dir, "patch_auto_dispatch_v30.json")
    with _LOCK:
        dispatched_map: dict[str, int] = _load_json(p_log, {})

    now_ts = int(time.time())
    approved_dispatches: list[dict[str, Any]] = []
    failed: list[dict[str, Any]] = []
    evaluated_count = 0
    seen_changed = False

    for ag in (agents or []):
        if not isinstance(ag, dict) or not ag.get("online") or ag.get("revoked"):
            continue
        aid = str(ag.get("agent_id") or "").strip()
        if not aid:
            continue
        os_name = str(ag.get("os") or "windows").lower()
        tel = ag.get("telemetry") if isinstance(ag.get("telemetry"), dict) else {}
        # Agents report their update scan as telemetry.available_updates ({id, kb, severity, ...}).
        pending = tel.get("available_updates") or (ag.get("updates") or {}).get("pending") or []
        if not isinstance(pending, list) or not pending:
            continue
        blocked = set(ag.get("blocked_updates") or [])

        to_install: list[str] = []
        for upd in pending:
            if not isinstance(upd, dict):
                continue
            uid = str(upd.get("id") or upd.get("kb") or "").strip()
            if not uid or uid in blocked:
                continue
            evaluated_count += 1
            sev = str(upd.get("severity") or "").lower()
            # Update scans carry no release date: a policy's delay window counts from when Z9 first saw the update.
            seen_key = f"seen:{aid}:{uid}"
            if not dispatched_map.get(seen_key):
                dispatched_map[seen_key] = now_ts
                seen_changed = True
            age = upd.get("age_days")
            if age is None:
                age = (now_ts - int(dispatched_map[seen_key])) // 86400
            item = {**upd, "os": os_name, "age_days": age,
                    "category": upd.get("category") or _SEVERITY_CATEGORY.get(sev, sev or "other")}
            dec = evaluate_patch_item(data_dir, item)
            if dec.get("decision") != "approve":
                continue
            if now_ts - int(dispatched_map.get(f"{aid}:{uid}") or 0) < 86400:
                continue
            to_install.append(uid)

        if to_install and install_fn is not None:
            try:
                res = install_fn(data_dir, aid, update_ids=to_install, actor=actor)
            except Exception as exc:  # the other endpoints still get theirs, and what was sent is remembered
                res = {"ok": False, "error": str(exc)}
            if not res.get("ok"):
                failed.append({"agent_id": aid, "hostname": str(ag.get("hostname") or aid), **{k: res[k] for k in ("error", "error_key", "error_params") if k in res}})
            else:
                for uid in to_install:
                    dispatched_map[f"{aid}:{uid}"] = now_ts
                approved_dispatches.append({"agent_id": aid, "patches": to_install, "command": res.get("command")})

    if approved_dispatches or seen_changed:
        with _LOCK:
            _save_json(p_log, dispatched_map)
    if approved_dispatches:
        try:
            import lannoc_comstore_scale as _csc
            _csc.append_compliance_audit(
                data_dir,
                actor,
                "patch_policy.auto_dispatch",
                f"{len(approved_dispatches)} endpoint(s)",
            )
        except Exception:
            pass

    return {
        "ok": True,
        "evaluated": evaluated_count,
        "dispatched_endpoints": len(approved_dispatches),
        "dispatches": approved_dispatches,
        "failed": failed,
    }


# ── HTTP Router table (modules/core/lannoc_router.py) ────────────────────────
def route_v82_overview(req: Any) -> None:
    import lannoc_comstore_scale as _csc
    import lannoc_modules as _mods
    from lannoc_msp_fleet_data import customer_scope
    from lannoc_rmm_agent import list_rmm_agents
    from lannoc_rmm_endpoint_tools import scoped_agent_ids, visible
    scope, ids = customer_scope(req), scoped_agent_ids(req)
    ags = visible(req, list_rmm_agents(req.data_dir).get("agents") or [])
    active_mods = _mods.get_modules_config(req.data_dir).get("modules") or {}
    tenancy, comstore = get_tenancy_config(req.data_dir), _csc.get_comstore_state(req.data_dir)
    if scope is not None:  # a role limited to some customers
        tenancy = {**tenancy, "scopes": [s for s in tenancy.get("scopes") or [] if s.get("customer_ids") and set(s["customer_ids"]) <= set(scope)]}
        comstore = {**comstore, "deployments": [d for d in comstore.get("deployments") or [] if d.get("targets") and set(d["targets"]) <= ids]}
    req.send(200, {
        "ok": True,
        "tenancy": tenancy,
        "patch_enterprise": get_patch_enterprise_state(req.data_dir),
        "config_compliance": public_config_compliance_state(req.data_dir),
        "scorecard": compute_executive_scorecard(ags),
        "comstore": comstore,
        "compliance_audit": None if scope is not None else _csc.query_compliance_audit(req.data_dir, limit=25),
        "rd_recording": _csc.get_rd_recording_config(req.data_dir),
        "scale": _csc.get_scale_config(req.data_dir, active_mods),
        "flow_blocks": _csc.get_endpoint_flow_blocks(),
    })


def route_v82_scorecard(req: Any) -> None:
    import secrets as _secrets
    from lannoc_rmm_agent import list_rmm_agents
    from lannoc_rmm_endpoint_tools import visible
    ags = visible(req, list_rmm_agents(req.data_dir).get("agents") or [])
    cid = req.query("customer_id", "").strip()
    site = req.query("site", "").strip()
    fmt = req.query("format", "json").lower()
    sc = compute_executive_scorecard(ags, customer_id=cid, site=site)
    if fmt == "html":
        nonce = _secrets.token_urlsafe(16)
        req.send_bytes(
            200,
            "text/html; charset=utf-8",
            render_scorecard_html(sc, nonce=nonce).encode("utf-8"),
            {"Content-Security-Policy": f"default-src 'none'; style-src 'unsafe-inline'; script-src 'self' 'nonce-{nonce}'; connect-src 'self'"},
        )
    else:
        req.send(200, {"ok": True, "scorecard": sc})


def route_v82_tenancy_so(req: Any) -> None:
    import lannoc_comstore_scale as _csc
    res = update_service_org(req.data_dir, req.body(allow_empty=False))
    _csc.append_compliance_audit(req.data_dir, req.actor(), "tenancy.update_so", res["service_org"]["name"])
    req.send(200, {"ok": True, "tenancy": res})


def route_v82_tenancy_scope_save(req: Any) -> None:
    import lannoc_comstore_scale as _csc
    entry = upsert_comanaged_scope(req.data_dir, req.body(allow_empty=False))
    _csc.append_compliance_audit(req.data_dir, req.actor(), "tenancy.upsert_scope", entry["principal"])
    req.send(200, {"ok": True, "scope": entry})


def route_v82_tenancy_scope_delete(req: Any) -> None:
    body = req.body(allow_empty=False)
    ok = delete_comanaged_scope(req.data_dir, str(body.get("id") or ""))
    req.send(200 if ok else 404, {"ok": ok})


def route_v82_patch_policies_save(req: Any) -> None:
    import lannoc_comstore_scale as _csc
    entry = upsert_patch_policy(req.data_dir, req.body(allow_empty=False))
    _csc.append_compliance_audit(req.data_dir, req.actor(), "patch.upsert_policy", entry["name"])
    req.send(200, {"ok": True, "policy": entry})


def route_v82_patch_policies_reorder(req: Any) -> None:
    import lannoc_comstore_scale as _csc
    body = req.body(allow_empty=False)
    res = reorder_patch_policies(req.data_dir, list(body.get("ordered_ids") or []))
    _csc.append_compliance_audit(req.data_dir, req.actor(), "patch.reorder_policies", ", ".join(str(p.get("name") or "") for p in res["policies"]))
    req.send(200, res)


def route_v82_patch_policies_delete(req: Any) -> None:
    body = req.body(allow_empty=False)
    import lannoc_comstore_scale as _csc
    ok = delete_patch_policy(req.data_dir, str(body.get("id") or ""))
    if ok:
        _csc.append_compliance_audit(req.data_dir, req.actor(), "patch.delete_policy", str(body.get("id")))
    req.send(200 if ok else 404, {"ok": ok})


def route_v82_patch_policies_evaluate(req: Any) -> None:
    res = evaluate_patch_item(req.data_dir, req.body(allow_empty=False))
    req.send(200, {"ok": True, **res})


def route_v82_patch_cache_save(req: Any) -> None:
    entry = upsert_patch_cache_node(req.data_dir, req.body(allow_empty=False))
    req.send(200, {"ok": True, "cache_node": entry})


def route_v82_config_compliance(req: Any) -> None:
    req.send(200, {"ok": True, "config_compliance": public_config_compliance_state(req.data_dir)})


def route_v82_config_compliance_save(req: Any) -> None:
    import lannoc_comstore_scale as _csc
    entry = upsert_compliance_rule(req.data_dir, req.body(allow_empty=False))
    _csc.append_compliance_audit(req.data_dir, req.actor(), "config_compliance.save_rule", entry["name"])
    req.send(200, {"ok": True, "rule": entry})


def route_v82_config_compliance_delete(req: Any) -> None:
    body = req.body(allow_empty=False)
    import lannoc_comstore_scale as _csc
    ok = delete_compliance_rule(req.data_dir, str(body.get("id") or ""))
    if ok:
        _csc.append_compliance_audit(req.data_dir, req.actor(), "config_compliance.delete_rule", str(body.get("id")))
    req.send(200 if ok else 404, {"ok": ok})


def route_v82_patch_evaluate_now(req: Any) -> None:
    from lannoc_rmm_endpoint_tools import allowed, confirmed_actor
    if allowed(req, "rmm_updates") and (who := confirmed_actor(req, req.body(allow_empty=True))):  # installs on the endpoints
        req.send(200, run_auto_patch_approval(req.data_dir, actor=who))


def route_v82_patch_auto_install(req: Any) -> None:
    import lannoc_comstore_scale as _csc
    from lannoc_rmm_endpoint_tools import allowed, confirmed_actor
    body = req.body(allow_empty=False)
    on = body.get("enabled") is True
    if not allowed(req, "rmm_updates") or not (who := confirmed_actor(req, body) if on else req.actor()):  # from then on it installs by itself
        return
    res = set_patch_auto_install(req.data_dir, on)
    _csc.append_compliance_audit(req.data_dir, who, "patch.auto_install", "on" if res["auto_install"] else "off")
    req.send(200, res)


def route_v82_config_compliance_run_scheduled(req: Any) -> None:
    req.send(200, run_scheduled_config_compliance(req.data_dir, topology=req.topology(), alert_fn=req.alert_callback(), force=True))


def route_v82_config_compliance_check(req: Any) -> None:
    body = req.body(allow_empty=False)
    res = evaluate_config_compliance(
        req.data_dir,
        str(body.get("device_id") or "dev-1"),
        str(body.get("device_name") or ""),
        str(body.get("device_type") or "switch"),
        str(body.get("config_text") or ""),
        set_as_golden=bool(body.get("set_as_golden", False)),
    )
    req.send(200, res)


ROUTES = [
    ("GET", "/api/v82/overview", route_v82_overview, "rmm"),
    ("GET", "/api/v82/scorecard", route_v82_scorecard, "rmm"),
    ("POST", "/api/v82/tenancy/so", route_v82_tenancy_so, "rmm"),
    ("POST", "/api/v82/tenancy/scope/save", route_v82_tenancy_scope_save, "rmm"),
    ("POST", "/api/v82/tenancy/scope/delete", route_v82_tenancy_scope_delete, "rmm"),
    ("POST", "/api/v82/patch-policies/save", route_v82_patch_policies_save, "patching"),
    ("POST", "/api/v82/patch-policies/reorder", route_v82_patch_policies_reorder, "patching"),
    ("POST", "/api/v82/patch-policies/delete", route_v82_patch_policies_delete, "patching"),
    ("POST", "/api/v82/patch-policies/evaluate", route_v82_patch_policies_evaluate, "patching"),
    ("POST", "/api/v82/patch-cache/save", route_v82_patch_cache_save, "patching"),
    ("POST", "/api/v82/patch-enterprise/evaluate-now", route_v82_patch_evaluate_now, "patching"),
    ("POST", "/api/v82/patch-enterprise/auto-install", route_v82_patch_auto_install, "patching"),
    ("GET", "/api/v82/config-compliance", route_v82_config_compliance, "audit"),
    ("POST", "/api/v82/config-compliance/save", route_v82_config_compliance_save, "audit"),
    ("POST", "/api/v82/config-compliance/delete", route_v82_config_compliance_delete, "audit"),
    ("POST", "/api/v82/config-compliance/run-scheduled", route_v82_config_compliance_run_scheduled, "audit"),
    ("POST", "/api/v82/config-compliance/check", route_v82_config_compliance_check, "audit"),
]
