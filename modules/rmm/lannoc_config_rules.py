"""Rules for the saved configurations of network devices: lines that must or must not be there, and changes against the baseline."""
from __future__ import annotations

import difflib
import json
import re
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from lannoc_common import KeyedError, active_map_file, read_json, write_json
from lannoc_compliance_log import append_compliance_audit

_LOCK = threading.RLock()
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


def _default_compliance_state() -> dict[str, Any]:
    return {
        "rules": json.loads(json.dumps(_DEFAULT_COMPLIANCE_RULES)),
        "drift_alerts": [],
        "updated_at": 0,
    }


def get_config_compliance_state(data_dir: Path) -> dict[str, Any]:
    with _LOCK:
        st = read_json(Path(data_dir) / "config_compliance_v29.json", _default_compliance_state())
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
        write_json(Path(data_dir) / "config_compliance_v29.json", st)
        return {k: v for k, v in entry.items() if k != "golden_baselines"}


def delete_compliance_rule(data_dir: Path, rule_id: str) -> bool:
    with _LOCK:
        st = get_config_compliance_state(data_dir)
        before = len(st["rules"])
        st["rules"] = [r for r in st["rules"] if r.get("id") != rule_id]
        if len(st["rules"]) == before:
            return False
        st["updated_at"] = int(time.time())
        write_json(Path(data_dir) / "config_compliance_v29.json", st)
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
        write_json(Path(data_dir) / "config_compliance_v29.json", st)
        return {
            "ok": True,
            "device_id": device_id,
            "compliant": compliant,
            "violations": violations,
            "drifts": drifts,
            "checked_at": now,
        }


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
    topo_raw = topology if topology is not None else read_json(active_map_file(data_dir), {})  # in Business Mode the file can be old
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
        write_json(Path(data_dir) / "config_compliance_v29.json", st2)

    if drift_count > 0:
        try:
            append_compliance_audit(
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


def route_v82_config_compliance(req: Any) -> None:
    req.send(200, {"ok": True, "config_compliance": public_config_compliance_state(req.data_dir)})


def route_v82_config_compliance_save(req: Any) -> None:
    entry = upsert_compliance_rule(req.data_dir, req.body(allow_empty=False))
    append_compliance_audit(req.data_dir, req.actor(), "config_compliance.save_rule", entry["name"])
    req.send(200, {"ok": True, "rule": entry})


def route_v82_config_compliance_delete(req: Any) -> None:
    body = req.body(allow_empty=False)
    ok = delete_compliance_rule(req.data_dir, str(body.get("id") or ""))
    if ok:
        append_compliance_audit(req.data_dir, req.actor(), "config_compliance.delete_rule", str(body.get("id")))
    req.send(200 if ok else 404, {"ok": ok})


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
    ("GET", "/api/v82/config-compliance", route_v82_config_compliance, "audit"),
    ("POST", "/api/v82/config-compliance/save", route_v82_config_compliance_save, "audit"),
    ("POST", "/api/v82/config-compliance/delete", route_v82_config_compliance_delete, "audit"),
    ("POST", "/api/v82/config-compliance/run-scheduled", route_v82_config_compliance_run_scheduled, "audit"),
    ("POST", "/api/v82/config-compliance/check", route_v82_config_compliance_check, "audit"),
]
