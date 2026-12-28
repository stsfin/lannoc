"""Rules that raise an alert when a text appears in the event log, syslog or a log file of an endpoint."""
from __future__ import annotations

import datetime
import functools
import re
import secrets
import time
from pathlib import Path
from typing import Any

import z9_rmm_event_log as _event_log
from z9_common import ps_literal, to_float
from z9_rmm_alerts import _psa_alert_ticket
from z9_rmm_command_queue import dispatch_signed_command
from z9_rmm_store import _alert_i18n, _append_audit, _load_state, _load_state_ro, _now_iso, _private_copy, _save_state, _sha256_hex, _STATE_LOCK, is_agent_online, os_kind

try:
    from re import _parser as _re_parser  # type: ignore[attr-defined]
except ImportError:  # Python before 3.11
    import sre_parse as _re_parser  # type: ignore[no-redef]

MAX_LOG_LINE_SEARCHED = 4000


@functools.lru_cache(maxsize=512)
def _pattern_too_slow(pattern: str) -> bool:
    """Whether a search text can take for ever on some line: a repeat inside a repeat, like (a+)+, choices inside one, or
    wildcards side by side. The search runs while the whole RMM waits, and Python cannot stop it."""
    try:
        parsed = _re_parser.parse(pattern, re.IGNORECASE)
    except re.error:
        return False
    many = 5

    def parts(av: Any) -> list[Any]:
        if isinstance(av, _re_parser.SubPattern):
            return [av]
        return [p for x in av for p in parts(x)] if isinstance(av, (list, tuple)) else []

    def varies(seq: Any) -> bool:
        return any(str(op) == "BRANCH" or ("REPEAT" in str(op) and av[0] != av[1]) or any(varies(p) for p in parts(av)) for op, av in seq)

    def long_repeat(seq: Any) -> bool:
        return any(("REPEAT" in str(op) and av[1] - av[0] > many) or any(long_repeat(p) for p in parts(av)) for op, av in seq)

    def slow(seq: Any) -> bool:
        side_by_side = wildcards = 0
        for op, av in seq:
            if "REPEAT" in str(op):
                low, high, inner = av
                if (high > many and varies(inner)) or (high > 1 and long_repeat(inner)):
                    return True
                side_by_side += high - low > many
                wildcards += high - low > many and str(inner[0][0]) == "ANY"
                if side_by_side > 3 or wildcards > 1:
                    return True
            else:
                side_by_side = wildcards = 0
            if any(slow(p) for p in parts(av)):
                return True
        return False

    return slow(parsed)


def list_log_alert_rules(data_dir: Path) -> dict[str, Any]:
    with _STATE_LOCK:
        rules = _private_copy(_load_state_ro(data_dir).get("log_alert_rules") or [])
    for r in rules:
        if _pattern_too_slow(str(r.get("pattern") or "")):
            r["too_slow"] = True
    return {"ok": True, "rules": rules}


def save_log_alert_rule(data_dir: Path, body: dict[str, Any], actor: str = "admin") -> dict[str, Any]:
    name = str(body.get("name") or "").strip()[:100]
    source_type = str(body.get("source_type") or "windows_event").strip().lower()
    if not name:
        return {"ok": False, "error_key": "commonErrName", "error": "Alert rule name is required"}
    if source_type not in ("windows_event", "syslog", "custom_file"):
        return {"ok": False, "error": "source_type must be 'windows_event', 'syslog', or 'custom_file'"}
    pattern = str(body.get("pattern") or "").strip()[:240]
    event_id = str(body.get("event_id") or "").strip()[:32]
    log_path = str(body.get("log_path") or "").strip()[:260]
    if source_type == "custom_file" and not log_path:
        return {"ok": False, "error_key": "logAlertErrPath", "error": "Enter the path of the log file."}
    if not pattern and (not event_id or source_type == "custom_file"):  # a log file has no event IDs
        return {"ok": False, "error_key": "logAlertErrPattern", "error": "Enter the text to look for."}
    # Validate regex syntax safely
    if pattern:
        try:
            re.compile(pattern, re.IGNORECASE)
        except re.error as exc:
            return {"ok": False, "error_key": "logAlertErrRegex", "error_params": {"why": str(exc)}, "error": f"The search text is not a valid pattern: {exc}"}
        if _pattern_too_slow(pattern):
            return {"ok": False, "error_key": "epErrRegexSlow", "error": "This search text could take for ever on some lines, so it is not used. Leave out repeats inside repeats, such as (a+)+."}
    sev = str(body.get("severity") or "warn").strip().lower()
    if sev not in ("info", "warn", "critical"):
        sev = "warn"
    with _STATE_LOCK:
        st = _load_state(data_dir)
        rules = st.setdefault("log_alert_rules", [])
        rid = str(body.get("id") or ("lgr_" + secrets.token_hex(6))).strip()
        rec = {
            "id": rid,
            "name": name,
            "enabled": bool(body.get("enabled", True)),
            "source_type": source_type,
            "log_name": str(body.get("log_name") or "").strip()[:64],
            "event_id": event_id,
            "level": str(body.get("level") or "").strip()[:32],
            "log_path": log_path,
            "pattern": pattern,
            "severity": sev,
            "customer_id": str(body.get("customer_id") or "").strip()[:64],
            "role_filter": str(body.get("role_filter") or "").strip().lower()[:24],
            "cooldown_min": max(1, min(int(to_float(body.get("cooldown_min")) or 15), 1440)),
            "updated_at": _now_iso(),
        }
        prev = next((r for r in rules if r.get("id") == rid), None)
        if prev and prev.get("last_scan_at"):
            rec["last_scan_at"], rec["last_scan_sent"] = prev["last_scan_at"], prev.get("last_scan_sent", 0)
        rules[:] = [r for r in rules if r.get("id") != rid]
        rules.append(rec)
        _save_state(data_dir, st)
        _append_audit(data_dir, {"actor": actor, "action": "log_alert_rule_saved", "rule_id": rid, "name": name, "source_type": source_type})
        return {"ok": True, "rule": rec}


def delete_log_alert_rule(data_dir: Path, rule_id: str, actor: str = "admin") -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        before = len(st.get("log_alert_rules") or [])
        st["log_alert_rules"] = [r for r in (st.get("log_alert_rules") or []) if r.get("id") != rule_id]
        gone = len(st["log_alert_rules"]) < before
        if gone:
            _save_state(data_dir, st)
            _append_audit(data_dir, {"action": "log_alert_rule_deleted", "rule_id": rule_id, "actor": actor})
        return {"ok": True, "deleted": gone}


def _evaluate_log_alerts_in_lock(data_dir: Path, st: dict[str, Any], agent_id: str, ag: dict[str, Any]) -> int:
    """Match enabled windows_event / syslog rules against incoming agent telemetry with cooldown dedup."""
    rules = st.get("log_alert_rules") or []
    if not rules or ag.get("revoked"):
        return 0
    tel = ag.get("telemetry") or {}
    ev_logs = _event_log.read(data_dir, agent_id, tel)
    crit_ev = tel.get("critical_events") or []
    if not ev_logs and not crit_ev:
        return 0
    now = time.time()
    ag_cust = str(ag.get("customer_id") or "")
    ag_role = str(ag.get("device_role") or "workstation").lower()
    ag_os = os_kind(ag.get("os"))
    last_fired = ag.setdefault("log_rule_last_fired", {})
    # The agent sends the same recent events at every check-in: each one counts once per rule.
    counted = ag.setdefault("log_rule_seen", {})
    for gone in set(counted) - {str(r.get("id") or "") for r in rules}:
        counted.pop(gone)
    fired = 0

    for r in rules:
        if not r.get("enabled"):
            continue
        stype = str(r.get("source_type") or "")
        if stype == "custom_file" or _pattern_too_slow(str(r.get("pattern") or "")):
            continue  # the list of rules says that it is too slow
        if stype == "windows_event" and ag_os != "windows":
            continue
        if stype == "syslog" and ag_os == "windows":
            continue
        if r.get("customer_id") and str(r["customer_id"]) != ag_cust:
            continue
        if r.get("role_filter") and str(r["role_filter"]).lower() != ag_role:
            continue
        rid = str(r.get("id") or "")
        cd_sec = max(60, int(r.get("cooldown_min") or 15) * 60)
        if (now - float(last_fired.get(rid) or 0)) < cd_sec:
            continue

        pat_re = re.compile(r["pattern"], re.IGNORECASE) if r.get("pattern") else None
        want_eid = str(r.get("event_id") or "").strip()
        want_log = str(r.get("log_name") or "").strip().lower()
        want_lvl = str(r.get("level") or "").strip().lower()

        seen, matches = set(counted.get(rid) or []), []
        for ev in ev_logs or []:
            if want_log and want_log != "all" and str(ev.get("log") or "").lower() != want_log:
                continue
            if want_lvl and want_lvl != "all" and str(ev.get("level") or "").lower() != want_lvl:
                continue
            if want_eid and str(ev.get("event_id") or "") != want_eid:
                continue
            hay = f"{ev.get('event_id', '')} {ev.get('source', '')} {ev.get('message', '')}"
            if pat_re and not pat_re.search(hay[:MAX_LOG_LINE_SEARCHED]):
                continue
            matches.append((_sha256_hex(f"{ev.get('time')}|{ev.get('log')}|{hay}")[:16], f"[{ev.get('log', stype)} ID:{ev.get('event_id', '-')}] {str(ev.get('message') or '')[:220]}"))
        # On Windows the short list holds errors of the System log; it only counts when the agent sends no event log.
        win = stype == "windows_event"
        if ev_logs is None and (not win or (want_log in ("", "all", "system") and want_lvl in ("", "all", "error"))):
            for line in crit_ev:
                s = str(line)
                if want_eid and (s.split(":", 1)[0].strip() != want_eid if win else want_eid not in s):
                    continue
                if pat_re and not pat_re.search(s):
                    continue
                matches.append((_sha256_hex(s)[:16], s[:240]))

        matched_msg = next((msg for key, msg in matches if key not in seen), "")
        if matched_msg:
            alerts = ag.setdefault("alerts", [])
            title = f"[Log Rule] {r['name']}"
            rec = {
                "id": "alrt_" + secrets.token_hex(5),
                "title": title[:140],
                "message": matched_msg[:500],
                "severity": r.get("severity") or "warn",
                **_alert_i18n("logAlertRuleTitle", {"name": str(r["name"])[:120]}),
                "rule_id": rid,
                "created_at": _now_iso(),
            }
            alerts[:] = [a for a in alerts if a.get("title") != rec["title"]]
            alerts.insert(0, rec)
            del alerts[30:]
            _psa_alert_ticket(data_dir, ag, rec["title"], str(rec["severity"]), rec)
            last_fired[rid] = now
            counted[rid] = [key for key, _ in matches]
            fired += 1

    if fired:
        _save_state(data_dir, st)
        _append_audit(data_dir, {"action": "log_alert_rules_triggered", "agent_id": agent_id, "count": fired})
    return fired


def run_custom_log_scan_on_agent(data_dir: Path, agent_id: str, rule_id: str, actor: str = "admin", only_new: bool = False) -> dict[str, Any]:
    """Dispatch a signed custom log file tail/pattern scan onto an agent; raises Rmm-Alert if matched. only_new: what was
    written since the last scan (the endpoint remembers how far it got); else the last 400 lines."""
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error_key": "commonErrAgentNotFound", "error": "Unknown or revoked agent"}
        rule = next((r for r in (st.get("log_alert_rules") or []) if r.get("id") == rule_id), None)
        if not rule:
            return {"ok": False, "error_key": "commonErrGone", "error": "Log alert rule not found"}
        os_name = os_kind(ag.get("os"))
    lpath = str(rule.get("log_path") or "").strip()
    pat = str(rule.get("pattern") or "").strip()
    if not lpath or not pat:
        return {"ok": False, "error_key": "logAlertErrPattern", "error": "Enter the text to look for."}
    title = f"[Log Rule] {rule['name']}"
    sev = str(rule.get("severity") or "warn")
    # The scans of the schedule repeat all day: they stay out of the command history unless one fails. Two rules can have
    # the same name, and a scan that still waits is found by its name.
    how: dict[str, Any] = {"script_name": f"[Log Scan] {rule['name']}", "timeout_sec": 60, "actor": actor, "inject_sdk": True}
    if only_new:
        how.update(script_name=f"[Log Scan] {str(rule['name'])[:70]} ({str(rule_id)[-8:]})", background=True)
    mark = "logscan-" + re.sub(r"[^A-Za-z0-9_]", "", str(rule_id))[:40]

    if os_name == "windows":
        scr = (
            f"$p = {ps_literal(lpath)}; $pat = {ps_literal(pat)}\n"
            "if (-not (Test-Path -LiteralPath $p)) { Write-Output \"Log file not found: $p\"; exit 0 }\n"
            f"$mk = 'C:\\ProgramData\\LAN-NOC-Agent\\{mark}'; $onlyNew = {'$true' if only_new else '$false'}\n"
            "New-Item -ItemType Directory -Force (Split-Path $mk) | Out-Null\n"
            "$born = (Get-Item -LiteralPath $p).CreationTimeUtc.Ticks\n"
            "$was = @(); if (Test-Path $mk) { $was = ([string](Get-Content $mk -First 1)).Split(' ') }\n"
            "$fs = [IO.File]::Open($p, 'Open', 'Read', [IO.FileShare]'ReadWrite, Delete')\n"
            "try {\n"
            "  $len = $fs.Length\n"
            "  if ($onlyNew -and $was.Count -eq 2 -and $was[0] -eq [string]$born -and [int64]$was[1] -le $len) {\n"
            "    $enc = [Text.Encoding]::UTF8; if ($fs.ReadByte() -eq 255 -and $fs.ReadByte() -eq 254) { $enc = [Text.Encoding]::Unicode }\n"
            "    $fs.Position = [int64]$was[1]\n"
            "    $lines = (New-Object IO.StreamReader($fs, $enc)).ReadToEnd() -split \"`r?`n\"; $len = $fs.Position\n"
            "  } else { $lines = Get-Content -LiteralPath $p -Tail 400 }\n"
            "} finally { $fs.Close() }\n"
            "Set-Content -Path $mk -Value \"$born $len\" -Encoding ASCII\n"
            "$hits = @($lines | Select-String -Pattern $pat | Select-Object -Last 5)\n"
            "if ($hits) {\n"
            "  $msg = ($hits | ForEach-Object { $_.Line }) -join ' | '\n"
            f"  Rmm-Alert {ps_literal(title)} $msg '{sev}'\n"
            "  Write-Output \"Matched $($hits.Count) line(s) in $p\"\n"
            "} else { Write-Output \"0 matches in $p\" }\n"
        )
        return dispatch_signed_command(data_dir, agent_id, scr, shell="powershell", **how)

    p_esc = lpath.replace("'", "'\"'\"'")
    pat_esc = pat.replace("'", "'\"'\"'")
    t_esc = title.replace("'", "'\"'\"'")
    scr = (
        f"LOGP='{p_esc}'; PAT='{pat_esc}'\n"
        "if [ ! -f \"$LOGP\" ]; then echo \"Log file not found: $LOGP\"; exit 0; fi\n"
        "D=/var/lib/lannoc-agent; [ \"$(uname -s)\" = Darwin ] && D='/Library/Application Support/LAN-NOC'\n"
        f"mkdir -p \"$D\"; MARK=\"$D/{mark}\"; ONLY_NEW={int(only_new)}\n"
        "INODE=$(ls -i \"$LOGP\" | awk '{print $1}'); SIZE=$(wc -c < \"$LOGP\" | tr -d ' '); WAS=$(cat \"$MARK\" 2>/dev/null || true)\n"
        "FROM=${WAS#* }; case \"$FROM\" in ''|*[!0-9]*) FROM=-1 ;; esac\n"
        "if [ \"$ONLY_NEW\" = 1 ] && [ \"${WAS%% *}\" = \"$INODE\" ] && [ \"$FROM\" -ge 0 ] && [ \"$SIZE\" -ge \"$FROM\" ]; then NEW_LINES() { tail -c +$((FROM+1)) \"$LOGP\" | head -c $((SIZE-FROM)); }\n"
        "else NEW_LINES() { tail -n 400 \"$LOGP\"; }; fi\n"
        # -P knows \d and \w like the rule's own check does; some systems only have -E.
        "G=-E; echo x | grep -P x >/dev/null 2>&1 && G=-P\n"
        "HITS=$(NEW_LINES | grep -i $G -e \"$PAT\" | tail -n 5 || true)\n"
        "printf '%s %s\\n' \"$INODE\" \"$SIZE\" > \"$MARK\"\n"
        "if [ -n \"$HITS\" ]; then\n"
        f"  rmm_alert '{t_esc}' \"$(echo \"$HITS\" | tr '\\n' ' ' | cut -c1-450)\" '{sev}'\n"
        "  echo \"Matched lines in $LOGP\"\n"
        "else echo \"0 matches in $LOGP\"; fi\n"
    )
    return dispatch_signed_command(data_dir, agent_id, scr, shell="bash", **how)


def _log_rule_targets(st: dict[str, Any], rule: dict[str, Any]) -> list[str]:
    """Online endpoints with remote execution that a custom-file rule applies to (customer / role filters)."""
    out = []
    for aid, ag in (st.get("agents") or {}).items():
        if not is_agent_online(ag) or not (ag.get("capabilities") or {}).get("remote_exec"):
            continue
        if rule.get("customer_id") and str(rule["customer_id"]) != str(ag.get("customer_id") or ""):
            continue
        if rule.get("role_filter") and str(rule["role_filter"]).lower() != str(ag.get("device_role") or "workstation").lower():
            continue
        out.append(str(aid))
    return out


def run_custom_log_scan_all(data_dir: Path, rule_id: str, actor: str = "admin", agent_id: str = "", only_new: bool = False) -> dict[str, Any]:
    """Scan a custom-file rule on one endpoint, or on every endpoint it applies to."""
    if agent_id:
        r = run_custom_log_scan_on_agent(data_dir, agent_id, rule_id, actor=actor)
        return {**r, "sent": 1 if r.get("ok") else 0}
    with _STATE_LOCK:
        st = _load_state(data_dir)
        rule = next((r for r in (st.get("log_alert_rules") or []) if r.get("id") == rule_id), None)
        if not rule:
            return {"ok": False, "error_key": "commonErrGone", "error": "Log alert rule not found"}
        targets = _log_rule_targets(st, rule)
    if not targets:
        return {"ok": False, "error_key": "logAlertErrNoLogTargets", "error": "No endpoint that is online and allows remote control matches this rule."}
    sent = sum(1 for aid in targets if run_custom_log_scan_on_agent(data_dir, aid, rule_id, actor=actor, only_new=only_new).get("ok"))
    with _STATE_LOCK:
        st = _load_state(data_dir)
        for r in st.get("log_alert_rules") or []:
            if r.get("id") == rule_id:
                r["last_scan_at"] = _now_iso()
                r["last_scan_sent"] = sent
        _save_state(data_dir, st)
    return {"ok": True, "sent": sent, "targets": len(targets)}


def evaluate_due_log_file_scans(data_dir: Path) -> int:
    """Scheduler loop: custom-file rules scan their endpoints again once their cooldown has passed."""
    now = datetime.datetime.now(datetime.timezone.utc)
    with _STATE_LOCK:
        rules = [dict(r) for r in (_load_state(data_dir).get("log_alert_rules") or [])
                 if r.get("enabled") and r.get("source_type") == "custom_file"]
    ran = 0
    for r in rules:
        every = datetime.timedelta(minutes=max(5, int(r.get("cooldown_min") or 15)))
        try:
            last = datetime.datetime.fromisoformat(str(r.get("last_scan_at") or "").replace("Z", "+00:00"))
        except ValueError:
            last = None
        if last and now - last < every:
            continue
        res = run_custom_log_scan_all(data_dir, str(r.get("id")), actor="log-alert schedule", only_new=True)
        if not res.get("ok"):
            # Nothing to scan right now: still note the attempt so the loop does not retry every minute.
            with _STATE_LOCK:
                st = _load_state(data_dir)
                for x in st.get("log_alert_rules") or []:
                    if x.get("id") == r.get("id"):
                        x["last_scan_at"] = _now_iso()
                _save_state(data_dir, st)
        ran += 1
    return ran
